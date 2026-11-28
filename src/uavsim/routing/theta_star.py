"""``ThetaStar3D``: any-angle Lazy Theta* on the voxel grid (PRD 9.4; Nash et al. 2010).

A generated voxel inherits its parent's parent when that gives a cheaper estimate. The
estimate is O(1), using the straight-line length and the mean wind and risk of the two
ends. Line of sight and the exact line cost are checked once, when the voxel is expanded.
If the line is blocked, or a closed neighbour is cheaper, the voxel reattaches to its best
closed neighbour, as in Lazy Theta*.

The heuristic is A*'s 2D relaxed bound, unscaled. An any-angle segment can be up to
``1 / cos(22.5 deg)`` (8.2%) cheaper than the 8-connected relaxation, so the heuristic may
overestimate by at most that much. Theta* is near-optimal, not optimal, either way.

On the default map, dividing the bound by 1.082 to make it admissible cost 5.4x more time
(about 87k expansions per query instead of 8.3k). It bought a 0.4% cheaper path:
3.5% instead of 3.1% below optimal A* grid paths (``docs/algorithms.md`` §3.4).
"""

import heapq
import math

from uavsim.routing.astar import BUDGET, FOUND, I32, NO_PATH, AStar3D
from uavsim.routing.base import PlanConstraints, SearchResult, no_path, register_planner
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
    edge_cost,
    ground_speed_k,
    njit,
    vertical_h,
    walk_line,
)


@njit
def centre(i: int, geo: F64, dims: I64) -> tuple[float, float, float]:
    """Centre of padded flat voxel ``i``."""
    sy = dims[3]
    sz = dims[4]
    z = i // sz
    r = i - z * sz
    y = r // sy
    x = r - y * sy
    return (x - 0.5) * geo[0], (y - 0.5) * geo[0], geo[2] + (z - 0.5) * geo[1]


@njit
def estimate_line(
    p: int, j: int, geo: F64, dims: I64, wind_x: F64, wind_y: F64, risk: F64, prof: F64
) -> float:
    """O(1) estimate of the straight-line cost ``p -> j`` (mean end-point wind and risk)."""
    px, py, pz = centre(p, geo, dims)
    jx, jy, jz = centre(j, geo, dims)
    dx = jx - px
    dy = jy - py
    h = math.sqrt(dx * dx + dy * dy)
    t = 0.0
    e = 0.0
    if h > 0.0:
        ax = 0.5 * (wind_x[p] + wind_x[j])
        ay = 0.5 * (wind_y[p] + wind_y[j])
        vg, erate = ground_speed_k(ax, ay, dx / h, dy / h, prof)
        if vg <= 0.0:
            return INF
        t += h / vg
        e += h / vg * erate
    dz = jz - pz
    if dz > 0.0:
        tv = dz * prof[P_INV_CLIMB]
        t += tv
        e += tv * prof[P_E_UP]
    elif dz < 0.0:
        tv = -dz * prof[P_INV_CLIMB]
        t += tv
        e += tv * prof[P_E_DOWN]
    r = 0.5 * (risk[p] + risk[j])
    return float(prof[P_WT] * t + prof[P_WE] * e + prof[P_WR] * r * t)


@njit
def theta_kernel(
    s: int,
    g: int,
    blocked: U8,
    wind_x: F64,
    wind_y: F64,
    risk: F64,
    offs: I64,
    dirs: F64,
    prof: F64,
    h2: F64,
    stop: float,
    up: float,
    down: float,
    geo: F64,
    dims: I64,
    lz_lo: int,
    lz_hi: int,
    max_exp: int,
    hscale: float,
    gval: F64,
    parent: I64,
    stamp: I32,
    closed: I32,
    q: int,
) -> tuple[float, int, int]:
    """Lazy Theta* from ``s`` to ``g``; returns ``(cost, expansions, status)``."""
    sz = dims[4]
    gz = g // sz
    stamp[s] = q
    gval[s] = 0.0
    parent[s] = s
    h0 = min(h2[s % sz], stop) * hscale + vertical_h(s // sz, gz, up, down)
    heap = [(h0, -0.0, s)]
    n = 0
    while len(heap) > 0:
        _f, ng, i = heapq.heappop(heap)
        if closed[i] == q or -ng > gval[i]:
            continue
        p = parent[i]
        if p != i:  # SetVertex: verify the lazily assumed line of sight
            px, py, pz = centre(p, geo, dims)
            ix, iy, iz = centre(i, geo, dims)
            ok, c, _t = walk_line(
                px, py, pz, ix, iy, iz, geo, dims, blocked, wind_x, wind_y, risk, prof
            )
            best = gval[p] + c if ok else INF
            bp = p if ok else -1
            if best > gval[i] * (1.0 + 1e-9):
                # Blocked, or dearer than estimated: try the closed neighbours (path 1).
                for k in range(offs.size):
                    m = i - offs[k]
                    if closed[m] != q or blocked[m]:
                        continue
                    cm = gval[m] + edge_cost(m, i, k, wind_x, wind_y, risk, dirs, prof)
                    if cm < best:
                        best = cm
                        bp = m
            if bp < 0:  # pragma: no cover - i was generated from a closed neighbour
                continue
            gval[i] = best
            parent[i] = bp
        if i == g:
            return gval[i], n, FOUND
        closed[i] = q
        n += 1
        if n > max_exp:
            return INF, n, BUDGET
        pi = parent[i]
        for k in range(offs.size):
            j = i + offs[k]
            if blocked[j] or closed[j] == q:
                continue
            jz = j // sz
            if jz < lz_lo or jz > lz_hi:
                continue
            est = gval[pi] + estimate_line(pi, j, geo, dims, wind_x, wind_y, risk, prof)
            par = pi
            if pi == i:
                est = gval[i] + edge_cost(i, j, k, wind_x, wind_y, risk, dirs, prof)
            if est >= INF:
                continue
            if stamp[j] != q or est < gval[j]:
                stamp[j] = q
                gval[j] = est
                parent[j] = par
                hj = min(h2[j % sz], stop) * hscale + vertical_h(jz, gz, up, down)
                heapq.heappush(heap, (est + hj, -est, j))
    return INF, n, NO_PATH


class ThetaStar3D(AStar3D):
    """Any-angle Lazy Theta*; shorter, smoother paths than ``AStar3D``."""

    name = "theta_star_3d"
    heuristic_scale = 1.0  # see the module docstring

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
        cost, n, status = theta_kernel(
            start, goal, grid.blocked, grid.wind_x, grid.wind_y, grid.risk,
            grid.offsets, grid.dirs, profile.prof, h2, stop, profile.up, profile.down,
            grid.geo, grid.dims, levels[0], levels[1], constraints.max_expansions,
            self.heuristic_scale, ws.gval, ws.parent, ws.stamp, ws.closed, ws.next_query(),
        )  # fmt: skip
        if status != FOUND:
            why = "search budget exceeded" if status == BUDGET else "no path"
            raise no_path(start, goal, grid, why)
        return SearchResult(tuple(ws.chain(start, goal)), float(cost), int(n))


register_planner("theta_star_3d", ThetaStar3D)
