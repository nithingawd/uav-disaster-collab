"""``DStarLite``: incremental replanning on hazard updates (PRD 9.4; Koenig & Likhachev 2002).

The search runs backwards from the goal and keeps ``g`` / ``rhs`` for every voxel it has
touched. When the grid changes (``set_grid``), only the vertices whose outgoing edges
changed are re-evaluated. ``replan(start)`` then repairs the tree from the UAV's *current*
position, reusing everything the change did not affect.

Heuristic, and re-keying instead of ``km``
------------------------------------------
Keys are ``[min(g, rhs) + h_S(s); min(g, rhs)]`` for the current start ``S``, with
``h_S(s) = max(octile_h(S, s), H0(s) - H0(S))``:

- ``octile_h`` is the relaxed-graph distance that uses each direction's cheapest move
  anywhere on the grid.
- ``H0(s) = min(d0(s), stop) + v0(s)`` is a potential. ``d0`` is the forward 2D relaxed
  distance (as in ``AStar3D``) from the *first* start, and ``v0`` is the climb or descent
  bound from that start's level.

Both terms are relaxed-graph distances, so by the triangle inequality each is a consistent
lower bound on ``cost(S -> s)``, and so is their maximum. The potential term is tight
ahead of the UAV. The octile term keeps the voxels behind it (already flown past) out of
the repair.

``S`` changes between replans, so the open list (typically tens of thousands of entries)
is re-keyed and re-heapified at each one. That costs well under a millisecond and replaces
D* Lite's ``km`` term.

Inserting a hazard only raises costs and blocks voxels, so ``H0`` stays valid. Any other
change (a removed hazard, new wind) recomputes ``H0`` from the current position first.

The open list is an indexed binary heap over arrays (decrease and increase key, removal),
so the whole search state lives in NumPy arrays and survives between Numba calls.
"""

import numpy as np

from uavsim.core.config import RoutingConfig
from uavsim.core.errors import RoutingError
from uavsim.core.types import UAVSpec, Vec3
from uavsim.energy.models import EnergyModel
from uavsim.routing.astar import I32
from uavsim.routing.base import (
    Path,
    PathPlanner,
    PathSmootherLike,
    PlanConstraints,
    SearchResult,
    compress,
    no_path,
    register_planner,
)
from uavsim.routing.grid import (
    F64,
    I64,
    INF,
    U8,
    CostProfile,
    VoxelGrid,
    edge_cost,
    forward_dijkstra_2d,
    njit,
    njit_inline,
    octile_delta,
    vertical_h,
)

OK, NO_PATH, BUDGET = 0, 1, 2
KEY_TOL = 1e-9  # relative tolerance on the first key component (see ds_compute)


# --- indexed binary heap, keys stored inline in heap order -----------------------------
#
# ``heap[p]`` is the vertex at position ``p`` and ``key1[p]`` / ``key2[p]`` are its key, so
# sifting walks contiguous memory. ``hpos[u]`` is u's position, or -1 when u is not queued.


@njit_inline
def _sift_up(pos: int, heap: I32, hpos: I32, key1: F64, key2: F64) -> None:
    u = heap[pos]
    a = key1[pos]
    b = key2[pos]
    while pos > 0:
        par = (pos - 1) >> 1
        if not (a < key1[par] or (a == key1[par] and b < key2[par])):
            break
        w = heap[par]
        heap[pos] = w
        hpos[w] = pos
        key1[pos] = key1[par]
        key2[pos] = key2[par]
        pos = par
    heap[pos] = u
    hpos[u] = pos
    key1[pos] = a
    key2[pos] = b


@njit_inline
def _sift_down(pos: int, heap: I32, hpos: I32, size: int, key1: F64, key2: F64) -> None:
    u = heap[pos]
    a = key1[pos]
    b = key2[pos]
    while True:
        c = 2 * pos + 1
        if c >= size:
            break
        if c + 1 < size and (
            key1[c + 1] < key1[c] or (key1[c + 1] == key1[c] and key2[c + 1] < key2[c])
        ):
            c += 1
        if not (key1[c] < a or (key1[c] == a and key2[c] < b)):
            break
        w = heap[c]
        heap[pos] = w
        hpos[w] = pos
        key1[pos] = key1[c]
        key2[pos] = key2[c]
        pos = c
    heap[pos] = u
    hpos[u] = pos
    key1[pos] = a
    key2[pos] = b


@njit_inline
def _heap_set(
    u: int, k1: float, k2: float, heap: I32, hpos: I32, hs: I64, key1: F64, key2: F64
) -> None:
    """Insert ``u`` or change its key (a no-op if the key is unchanged)."""
    p = hpos[u]
    if p >= 0:
        if key1[p] == k1 and key2[p] == k2:
            return
        key1[p] = k1
        key2[p] = k2
        _sift_up(p, heap, hpos, key1, key2)
        _sift_down(hpos[u], heap, hpos, hs[0], key1, key2)
    else:
        p = hs[0]
        hs[0] += 1
        heap[p] = u
        hpos[u] = p
        key1[p] = k1
        key2[p] = k2
        _sift_up(p, heap, hpos, key1, key2)


@njit_inline
def _heap_remove(u: int, heap: I32, hpos: I32, hs: I64, key1: F64, key2: F64) -> None:
    p = hpos[u]
    if p < 0:
        return
    hs[0] -= 1
    last = hs[0]
    hpos[u] = -1
    if p < last:
        w = heap[last]
        heap[p] = w
        hpos[w] = p
        key1[p] = key1[last]
        key2[p] = key2[last]
        _sift_up(p, heap, hpos, key1, key2)
        _sift_down(hpos[w], heap, hpos, hs[0], key1, key2)


# --- D* Lite --------------------------------------------------------------------------


# Heuristic parameters packed into one array (padded coordinates of the start S):
# hp = [stop, z0, up, down, H0(S), sy, x_S, y_S, z_S]
HP_STOP, HP_Z0, HP_UP, HP_DOWN, HP_HS, HP_SY, HP_XS, HP_YS, HP_ZS = range(9)


@njit_inline
def _h(u: int, d0: F64, h8: F64, hp: F64, sz: int) -> float:
    """``max(octile_h(S, u), H0(u) - H0(S))``: a consistent lower bound on ``cost(S -> u)``."""
    z = u // sz
    r = u - z * sz
    sy = int(hp[HP_SY])
    y = r // sy
    x = r - y * sy
    up = hp[HP_UP]
    down = hp[HP_DOWN]
    rel = min(d0[r], hp[HP_STOP]) + vertical_h(int(hp[HP_Z0]), z, up, down) - hp[HP_HS]
    dx = x - int(hp[HP_XS])
    dy = y - int(hp[HP_YS])
    octo = octile_delta(dx, dy, z - int(hp[HP_ZS]), h8, up, down)
    return float(max(octo, rel))


@njit_inline
def _rhs_of(
    u: int,
    g: F64,
    blocked: U8,
    wind_x: F64,
    wind_y: F64,
    risk: F64,
    offs: I64,
    dirs: F64,
    prof: F64,
    sz: int,
    lz_lo: int,
    lz_hi: int,
) -> float:
    """``min over successors (c(u, s') + g(s'))``; ``INF`` for a blocked ``u``."""
    if blocked[u]:
        return INF
    best = INF
    for k in range(offs.size):
        v = u + offs[k]
        if blocked[v] or g[v] >= INF:
            continue
        if lz_lo >= 0:
            vz = v // sz
            if vz < lz_lo or vz > lz_hi:
                continue
        c = edge_cost(u, v, k, wind_x, wind_y, risk, dirs, prof)
        if c >= INF:
            continue
        if c + g[v] < best:
            best = c + g[v]
    return best


@njit_inline
def _update_vertex(
    u: int,
    g: F64,
    rhs: F64,
    key1: F64,
    key2: F64,
    heap: I32,
    hpos: I32,
    hs: I64,
    d0: F64,
    h8: F64,
    hp: F64,
    sz: int,
) -> None:
    if g[u] != rhs[u]:
        m = min(g[u], rhs[u])
        _heap_set(u, m + _h(u, d0, h8, hp, sz), m, heap, hpos, hs, key1, key2)
    elif hpos[u] >= 0:
        _heap_remove(u, heap, hpos, hs, key1, key2)


@njit
def ds_compute(
    s_start: int,
    goal: int,
    blocked: U8,
    wind_x: F64,
    wind_y: F64,
    risk: F64,
    offs: I64,
    dirs: F64,
    prof: F64,
    sz: int,
    lz_lo: int,
    lz_hi: int,
    g: F64,
    rhs: F64,
    key1: F64,
    key2: F64,
    heap: I32,
    hpos: I32,
    hs: I64,
    d0: F64,
    h8: F64,
    hp: F64,
    max_exp: int,
) -> tuple[int, int]:
    """ComputeShortestPath (optimised version, Fig. 4); returns ``(status, expansions)``."""
    n = 0
    while hs[0] > 0:
        u = heap[0]
        ms = min(g[s_start], rhs[s_start])
        ks1 = ms + _h(s_start, d0, h8, hp, sz)
        # Keys that tie mathematically can differ by an ulp (the potential is tight), so
        # keep going through the whole tie band. Extra expansions are always safe.
        top_le = key1[0] <= ks1 + KEY_TOL * max(1.0, abs(ks1))
        if not top_le and rhs[s_start] <= g[s_start]:
            break
        n += 1
        if n > max_exp:
            return BUDGET, n
        mu = min(g[u], rhs[u])
        kn1 = mu + _h(u, d0, h8, hp, sz)
        if key1[0] < kn1 or (key1[0] == kn1 and key2[0] < mu):
            _heap_set(u, kn1, mu, heap, hpos, hs, key1, key2)
        elif g[u] > rhs[u]:
            g[u] = rhs[u]
            _heap_remove(u, heap, hpos, hs, key1, key2)
            for k in range(offs.size):
                m = u - offs[k]
                if blocked[m] or m == goal:
                    continue
                if lz_lo >= 0:
                    mz = m // sz
                    if mz < lz_lo or mz > lz_hi:
                        continue
                c = edge_cost(m, u, k, wind_x, wind_y, risk, dirs, prof)
                # UpdateVertex(m) is a no-op unless rhs(m) changed (g, rhs and key unchanged).
                if c < INF and c + g[u] < rhs[m]:
                    rhs[m] = c + g[u]
                    _update_vertex(m, g, rhs, key1, key2, heap, hpos, hs, d0, h8, hp, sz)
        else:
            g_old = g[u]
            g[u] = INF
            if u != goal:
                rhs[u] = _rhs_of(
                    u, g, blocked, wind_x, wind_y, risk, offs, dirs, prof, sz, lz_lo, lz_hi
                )
            _update_vertex(u, g, rhs, key1, key2, heap, hpos, hs, d0, h8, hp, sz)
            for k in range(offs.size):
                m = u - offs[k]
                if blocked[m] or m == goal:
                    continue
                if lz_lo >= 0:
                    mz = m // sz
                    if mz < lz_lo or mz > lz_hi:
                        continue
                c = edge_cost(m, u, k, wind_x, wind_y, risk, dirs, prof)
                if c < INF and rhs[m] == c + g_old:
                    rhs[m] = _rhs_of(
                        m, g, blocked, wind_x, wind_y, risk, offs, dirs, prof, sz, lz_lo, lz_hi
                    )
                    _update_vertex(m, g, rhs, key1, key2, heap, hpos, hs, d0, h8, hp, sz)
    if rhs[s_start] >= INF and g[s_start] >= INF:
        return NO_PATH, n
    return OK, n


@njit
def ds_apply_changes(
    changed: I64,
    goal: int,
    blocked: U8,
    wind_x: F64,
    wind_y: F64,
    risk: F64,
    offs: I64,
    dirs: F64,
    prof: F64,
    sz: int,
    lz_lo: int,
    lz_hi: int,
    g: F64,
    rhs: F64,
    key1: F64,
    key2: F64,
    heap: I32,
    hpos: I32,
    hs: I64,
    d0: F64,
    h8: F64,
    hp: F64,
    mark: I32,
    stamp: int,
    monotone: bool,
) -> int:
    """Re-evaluate ``rhs`` of every vertex with a changed outgoing edge; returns their count.

    A changed voxel ``v`` changes its own outgoing edges and the edges into it, so the
    affected vertices are ``v`` and its predecessors. Each is processed once (``mark``).
    When no voxel became free (``monotone``), costs only rose, so a vertex whose ``rhs`` is
    already infinite cannot change and is skipped.
    """
    count = 0
    for idx in range(changed.size):
        v = changed[idx]
        for k in range(-1, offs.size):
            u = v if k < 0 else v - offs[k]
            if mark[u] == stamp:
                continue
            mark[u] = stamp
            if u == goal or (monotone and rhs[u] >= INF):
                continue
            if lz_lo >= 0:
                uz = u // sz
                if uz < lz_lo or uz > lz_hi:
                    if g[u] < INF or rhs[u] < INF:
                        rhs[u] = INF
                        g[u] = INF
                        _heap_remove(u, heap, hpos, hs, key1, key2)
                    continue
            count += 1
            rhs[u] = _rhs_of(
                u, g, blocked, wind_x, wind_y, risk, offs, dirs, prof, sz, lz_lo, lz_hi
            )
            _update_vertex(u, g, rhs, key1, key2, heap, hpos, hs, d0, h8, hp, sz)
    return count


@njit
def ds_rekey(
    heap: I32,
    hpos: I32,
    hs: I64,
    g: F64,
    rhs: F64,
    key1: F64,
    key2: F64,
    d0: F64,
    h8: F64,
    hp: F64,
    sz: int,
) -> None:
    """Recompute every queued key for a new start or potential and restore heap order."""
    size = hs[0]
    for p in range(size):
        u = heap[p]
        m = min(g[u], rhs[u])
        key1[p] = m + _h(u, d0, h8, hp, sz)
        key2[p] = m
    for p in range(size // 2 - 1, -1, -1):
        _sift_down(p, heap, hpos, size, key1, key2)


@njit
def ds_extract(
    s_start: int,
    goal: int,
    blocked: U8,
    wind_x: F64,
    wind_y: F64,
    risk: F64,
    offs: I64,
    dirs: F64,
    prof: F64,
    sz: int,
    lz_lo: int,
    lz_hi: int,
    g: F64,
    out: I64,
) -> int:
    """Greedy descent of ``c + g`` from the start; writes the chain, returns its length."""
    s = s_start
    n = 0
    out[n] = s
    n += 1
    while s != goal:
        best = INF
        nxt = -1
        for k in range(offs.size):
            v = s + offs[k]
            if blocked[v] or g[v] >= INF:
                continue
            if lz_lo >= 0:
                vz = v // sz
                if vz < lz_lo or vz > lz_hi:
                    continue
            c = edge_cost(s, v, k, wind_x, wind_y, risk, dirs, prof)
            if c + g[v] < best:
                best = c + g[v]
                nxt = v
        if nxt < 0 or n >= out.size:
            return -1
        s = nxt
        out[n] = s
        n += 1
    return n


_GridArgs = tuple[U8, F64, F64, F64, I64, F64, F64, int, int, int]
"""``(blocked, wind_x, wind_y, risk, offsets, dirs, prof, sz, lz_lo, lz_hi)``."""


class _State:
    """Arrays of one D* Lite search (sized to the grid)."""

    def __init__(self, size: int) -> None:
        self.size = size
        self.g: F64 = np.full(size, INF)
        self.rhs: F64 = np.full(size, INF)
        self.key1: F64 = np.zeros(size)
        self.key2: F64 = np.zeros(size)
        self.heap: I32 = np.zeros(size, dtype=np.int32)
        self.hpos: I32 = np.full(size, -1, dtype=np.int32)
        self.hs: I64 = np.zeros(1, dtype=np.int64)
        self.mark: I32 = np.zeros(size, dtype=np.int32)
        self.stamp = 0
        self.chain: I64 = np.zeros(size, dtype=np.int64)

    def reset(self) -> None:
        self.g.fill(INF)
        self.rhs.fill(INF)
        self.hpos[: self.size] = -1
        self.hs[0] = 0


class DStarLite(PathPlanner):
    """D* Lite: ``plan`` once, then ``set_grid`` + ``replan`` as hazards change.

    ``plan`` with a new goal, class, payload or altitude range starts a fresh search.
    ``replan`` repairs the existing search from a new start position.
    """

    name = "dstar_lite"
    stop_factor = 1.1

    def __init__(
        self,
        grid: VoxelGrid,
        model: EnergyModel,
        cfg: RoutingConfig,
        smoother: PathSmootherLike | None = None,
    ) -> None:
        super().__init__(grid, model, cfg, smoother)
        self._state: _State | None = None
        self._query: tuple[int, tuple[int, int], UAVSpec, PlanConstraints, Vec3] | None = None
        self._pending: list[np.ndarray] = []
        self._rebase = False
        self._d0: F64 = np.zeros(0)
        self._stop = INF
        self._z0 = 0
        self._profile_key: tuple[object, ...] | None = None
        self.last_expansions = 0
        self.last_changed = 0

    # --- grid updates -----------------------------------------------------------------

    def set_grid(self, grid: VoxelGrid) -> None:
        """Switch to ``grid`` and queue its changes for the next ``replan``."""
        old = self.grid
        if grid is old:
            return
        if self._state is not None and grid.size == old.size:
            changed = grid.delta_from(old)
            if changed is None:
                changed = grid.changed_voxels(old)
            self._pending.append(changed)
            freed = bool(np.any(old.blocked[changed] & ~grid.blocked[changed]))
            monotone = grid.same_wind(old) and not freed
            self._rebase = self._rebase or not monotone
        else:
            self._state = None
            self._query = None
        super().set_grid(grid)

    # --- search -----------------------------------------------------------------------

    def _args(self, prof: CostProfile, levels: tuple[int, int]) -> "_GridArgs":
        gr = self.grid
        # An unconstrained range is passed as lz_lo = -1: kernels then skip the level check.
        lo, hi = (-1, -1) if levels == (1, gr.nz) else levels
        return (
            gr.blocked, gr.wind_x, gr.wind_y, gr.risk, gr.offsets, gr.dirs, prof.prof,
            gr.sz, lo, hi,
        )  # fmt: skip

    def _potential(self, prof: CostProfile, start: int, goal: int) -> None:
        gr = self.grid
        d0 = np.full(gr.NY * gr.NX, INF)
        stop = forward_dijkstra_2d(
            start % gr.sz, goal % gr.sz, gr.blocked2, gr.off2, prof.c2, d0, self.stop_factor
        )
        self._d0, self._stop, self._z0 = d0, float(stop), start // gr.sz

    def _hp(self, prof: CostProfile, start: int) -> F64:
        """Packed heuristic parameters for the current start (``HP_*`` layout)."""
        gr = self.grid
        z, r = divmod(start, gr.sz)
        y, x = divmod(r, gr.sy)
        pot = min(float(self._d0[r]), self._stop)
        dz = z - self._z0
        pot += dz * prof.up if dz > 0 else -dz * prof.down
        hp: F64 = np.array(
            [self._stop, self._z0, prof.up, prof.down, pot, gr.sy, x, y, z], dtype=np.float64
        )
        return hp

    def _search(
        self,
        start: int,
        goal: int,
        profile: CostProfile,
        levels: tuple[int, int],
        constraints: PlanConstraints,
    ) -> SearchResult:
        gr = self.grid
        q = self._query
        fresh = (
            q is None
            or self._state is None
            or q[0] != goal
            or q[1] != levels
            or q[3].payload_kg != constraints.payload_kg
            or self._profile_key != profile.key
        )
        if fresh:
            if self._state is None or self._state.size != gr.size:
                self._state = _State(gr.size)
            else:
                self._state.reset()
            self._pending.clear()
            self._rebase = False
            self._potential(profile, start, goal)
            self._profile_key = profile.key
        st = self._state
        assert st is not None
        args = self._args(profile, levels)
        if fresh:
            hp = self._hp(profile, start)
            st.rhs[goal] = 0.0
            k1 = _h(goal, self._d0, profile.h8, hp, gr.sz)
            _heap_set(goal, k1, 0.0, st.heap, st.hpos, st.hs, st.key1, st.key2)
        else:
            monotone = not self._rebase
            if self._rebase:  # costs may have dropped: the old potential is no longer valid
                self._potential(profile, start, goal)
                self._rebase = False
            hp = self._hp(profile, start)
            changed = (
                np.unique(np.concatenate(self._pending)) if self._pending else np.zeros(0, np.int64)
            )
            self._pending.clear()
            st.stamp += 1
            # Keys depend on the start: re-key the open list before repairing it.
            ds_rekey(st.heap, st.hpos, st.hs, st.g, st.rhs, st.key1, st.key2,
                     self._d0, profile.h8, hp, gr.sz)  # fmt: skip
            self.last_changed = int(
                ds_apply_changes(
                    changed.astype(np.int64), goal, *args, st.g, st.rhs, st.key1, st.key2,
                    st.heap, st.hpos, st.hs, self._d0, profile.h8, hp, st.mark, st.stamp,
                    monotone,
                )
            )  # fmt: skip
        status, n = ds_compute(
            start, goal, *args, st.g, st.rhs, st.key1, st.key2, st.heap, st.hpos, st.hs,
            self._d0, profile.h8, hp, constraints.max_expansions,
        )  # fmt: skip
        self.last_expansions = int(n)
        if status != OK:
            why = "search budget exceeded" if status == BUDGET else "no path"
            raise no_path(start, goal, gr, why)
        length = ds_extract(start, goal, *args, st.g, st.chain)
        if length < 0:  # pragma: no cover - g is consistent after ds_compute
            raise no_path(start, goal, gr, "path extraction failed")
        chain = [int(v) for v in st.chain[:length]]
        # The optimised loop may stop with the start still over-consistent (g = inf,
        # rhs = cost), so the path cost is min(g, rhs).
        cost = float(min(st.g[start], st.rhs[start]))
        return SearchResult(compress(chain), cost, int(n))

    def plan(
        self,
        start: Vec3,
        goal: Vec3,
        uav_spec: UAVSpec,
        t: float = 0.0,
        constraints: PlanConstraints | None = None,
    ) -> Path:
        """Plan (or repair, when the goal and options are unchanged) a path."""
        c = constraints or PlanConstraints()
        path = super().plan(start, goal, uav_spec, t, c)
        lz = self.grid.level_range(c.z_min, c.z_max)
        self._query = (self.grid.connect(goal, *lz)[0], lz, uav_spec, c, goal)
        return path

    def replan(self, start: Vec3, t: float = 0.0) -> Path:
        """Repair the last query's path from a new ``start`` after ``set_grid`` changes.

        Raises:
            RoutingError: If ``plan`` has not been called on this grid shape.
            NoPathError: If the goal is no longer reachable.
        """
        if self._query is None:
            raise RoutingError("replan() needs a previous plan() on this grid")
        _, _, spec, c, goal = self._query
        return self.plan(start, goal, spec, t, c)


register_planner("dstar_lite", DStarLite)
