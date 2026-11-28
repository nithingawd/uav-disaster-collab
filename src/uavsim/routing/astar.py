"""``AStar3D``: optimal 26-connected A* on the voxel grid (PRD 9.4).

Edge cost is ``routing.grid.edge_cost`` (time, energy with the local wind, and risk); the
kernel computes it grouped by horizontal direction, with bitwise-identical results.

The heuristic is the cost-to-goal in a 2D relaxed graph, plus a lower bound on the climb
or descent:

- In the 2D graph, each column's move cost in each direction is the cheapest over its free
  levels, and only columns blocked at every level are obstacles.
- The 2D graph is solved by one reverse Dijkstra per goal, which is cached and stopped
  early.

Every 3D path projects onto a 2D path that costs no more, so the heuristic is admissible
and consistent, and A* returns a cost-optimal grid path. It is about 5x tighter than a
straight-line bound under real wind (``docs/algorithms.md`` §3.3), which is what keeps a
city-scale query under the 100 ms budget.
"""

import heapq

import numpy as np
import numpy.typing as npt

from uavsim.routing.base import (
    PathPlanner,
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
    P_E_DOWN,
    P_E_UP,
    P_INV_CLIMB,
    P_WE,
    P_WR,
    P_WT,
    U8,
    CostProfile,
    ground_speed_k,
    njit,
    njit_inline,
    vertical_h,
)

I32 = npt.NDArray[np.int32]

FOUND, NO_PATH, BUDGET = 0, 1, 2


@njit_inline
def relax(
    i: int,
    j: int,
    gi: float,
    t: float,
    e: float,
    risk_i: float,
    risk: F64,
    prof: F64,
    gval: F64,
    parent: I64,
    stamp: I32,
    q: int,
) -> float:
    """Cost of the move ``i -> j`` from its time and energy; ``-1`` if it does not improve j.

    Same arithmetic, in the same order, as ``grid.edge_cost``, so the values are bitwise
    identical.
    """
    r = 0.5 * (risk_i + risk[j])
    c = prof[P_WT] * t + prof[P_WE] * e + prof[P_WR] * r * t
    nj = gi + c
    if stamp[j] != q or nj < gval[j]:
        stamp[j] = q
        gval[j] = nj
        parent[j] = i
        return float(nj)
    return -1.0


@njit
def astar_kernel(
    s: int,
    g: int,
    blocked: U8,
    wind_x: F64,
    wind_y: F64,
    risk: F64,
    groups: I64,
    vgroups: I64,
    offs: I64,
    dirs: F64,
    prof: F64,
    h2: F64,
    stop: float,
    up: float,
    down: float,
    sz: int,
    lz_lo: int,
    lz_hi: int,
    max_exp: int,
    gval: F64,
    parent: I64,
    stamp: I32,
    closed: I32,
    q: int,
) -> tuple[float, int, int]:
    """A* from ``s`` to ``g``; returns ``(cost, expansions, status)``.

    ``stamp`` / ``closed`` hold the query id ``q`` for touched / expanded voxels, so the
    workspace needs no clearing between queries. Ties prefer deeper nodes (larger g). The
    three moves that share a horizontal direction share one wind-triangle solution.
    """
    gz = g // sz
    stamp[s] = q
    gval[s] = 0.0
    parent[s] = s
    h0 = min(h2[s % sz], stop) + vertical_h(s // sz, gz, up, down)
    heap = [(h0, -0.0, s)]
    n = 0
    inv_climb = prof[P_INV_CLIMB]
    e_up = prof[P_E_UP]
    e_down = prof[P_E_DOWN]
    while len(heap) > 0:
        _f, ng, i = heapq.heappop(heap)
        gi = -ng
        if closed[i] == q or gi > gval[i]:
            continue
        if i == g:
            return gi, n, FOUND
        closed[i] = q
        n += 1
        if n > max_exp:
            return INF, n, BUDGET
        risk_i = risk[i]
        for hd in range(groups.shape[0]):
            k0 = groups[hd, 1]
            vg, erate = ground_speed_k(wind_x[i], wind_y[i], dirs[k0, 0], dirs[k0, 1], prof)
            if vg <= 0.0:
                continue
            th = dirs[k0, 2] / vg
            for m in range(3):
                k = groups[hd, m]
                j = i + offs[k]
                if blocked[j] or closed[j] == q:
                    continue
                jz = j // sz
                if jz < lz_lo or jz > lz_hi:
                    continue
                t = 0.0
                e = 0.0
                t += th
                e += th * erate
                vz = dirs[k, 3]
                if vz > 0.0:
                    tv = vz * inv_climb
                    t += tv
                    e += tv * e_up
                elif vz < 0.0:
                    tv = -vz * inv_climb
                    t += tv
                    e += tv * e_down
                nj = relax(i, j, gi, t, e, risk_i, risk, prof, gval, parent, stamp, q)
                if nj >= 0.0:
                    hj = min(h2[j - jz * sz], stop) + vertical_h(jz, gz, up, down)
                    heapq.heappush(heap, (nj + hj, -nj, j))
        for m in range(2):
            k = vgroups[m]
            j = i + offs[k]
            if blocked[j] or closed[j] == q:
                continue
            jz = j // sz
            if jz < lz_lo or jz > lz_hi:
                continue
            vz = dirs[k, 3]
            t = 0.0
            e = 0.0
            if vz > 0.0:
                tv = vz * inv_climb
                t += tv
                e += tv * e_up
            else:
                tv = -vz * inv_climb
                t += tv
                e += tv * e_down
            nj = relax(i, j, gi, t, e, risk_i, risk, prof, gval, parent, stamp, q)
            if nj >= 0.0:
                hj = min(h2[j - jz * sz], stop) + vertical_h(jz, gz, up, down)
                heapq.heappush(heap, (nj + hj, -nj, j))
    return INF, n, NO_PATH


class Workspace:
    """Reusable per-grid-shape search arrays (no clearing between queries)."""

    def __init__(self, size: int) -> None:
        self.size = size
        self.gval: F64 = np.zeros(size)
        self.parent: I64 = np.zeros(size, dtype=np.int64)
        self.stamp: I32 = np.zeros(size, dtype=np.int32)
        self.closed: I32 = np.zeros(size, dtype=np.int32)
        self.q = 0

    def next_query(self) -> int:
        """A fresh query id."""
        self.q += 1
        return self.q

    def chain(self, s: int, g: int) -> list[int]:
        """Voxel chain ``s -> g`` from the parent pointers."""
        out = [g]
        while out[-1] != s:
            out.append(int(self.parent[out[-1]]))
            if len(out) > self.size:  # pragma: no cover - corrupt parents
                raise RuntimeError("parent chain does not reach the start")
        out.reverse()
        return out


class AStar3D(PathPlanner):
    """Cost-optimal A* over the 26-connected voxel grid."""

    name = "astar_3d"
    stop_factor = 1.1

    def _workspace(self) -> Workspace:
        ws: Workspace | None = getattr(self, "_ws", None)
        if ws is None or ws.size != self.grid.size:
            ws = Workspace(self.grid.size)
            self._ws = ws
        return ws

    def _search(
        self,
        start: int,
        goal: int,
        profile: CostProfile,
        levels: tuple[int, int],
        constraints: PlanConstraints,
    ) -> SearchResult:
        grid = self.grid
        ws = self._workspace()
        h2, stop = grid.heuristic_2d(profile, goal, start, self.stop_factor)
        cost, n, status = astar_kernel(
            start, goal, grid.blocked, grid.wind_x, grid.wind_y, grid.risk,
            grid.groups, grid.vgroups, grid.offsets, grid.dirs, profile.prof, h2, stop,
            profile.up, profile.down, grid.sz, levels[0], levels[1], constraints.max_expansions,
            ws.gval, ws.parent, ws.stamp, ws.closed, ws.next_query(),
        )  # fmt: skip
        if status != FOUND:
            why = "search budget exceeded" if status == BUDGET else "no path"
            raise no_path(start, goal, grid, why)
        return SearchResult(compress(ws.chain(start, goal)), float(cost), int(n))


register_planner("astar_3d", AStar3D)
