"""3D voxel grid, composite edge costs and the shared Numba kernels (PRD 9.4).

Layout
------
Voxels are ``world.grid_res_m`` wide (25 m) and ``routing.vertical_res_m`` tall (10 m).
Level centres run from the lowest to the highest altitude band (30..150 m, 13 levels).
Arrays are flat, C-ordered ``(z, y, x)`` and padded with one blocked voxel on every side,
so kernels never bounds-check. Voxel ``(iz, iy, ix)`` has the flat index
``(iz + 1) * sz + (iy + 1) * sy + (ix + 1)``. Neighbours are generated on the fly from 26
offsets; this is the lazily built adjacency.

Safety argument
---------------
A voxel is *blocked* when its closed box comes within ``obstacle_clearance_m`` of a
building, or within ``hazard_buffer_m + 1 m`` of a fire plume or an active no-fly zone.
Every point of a free box is then strictly outside the inflated geometry. A segment between
neighbouring voxel centres lies inside the union of the two closed boxes. ``walk_line``
checks every box a longer segment touches, and it rejects corner-touching. A path made only
of such segments therefore never meets buffered hazard geometry. The property test
``test_paths_avoid_hazards_property`` checks this against the exact Shapely geometry.

Edge cost
---------
``w_t * time + w_e * energy + w_r * risk * time``. Horizontal motion uses the wind triangle
at the source voxel's wind, holding cruise airspeed and falling back to ``max_speed`` against
strong headwinds, as ``EnergyModel.path_cost`` does. Vertical motion is at
``spec.climb_rate``. Energy rates come from the energy model and the battery's discharge
efficiency. Risk density is 1 at the inflated hazard boundary and falls linearly to 0 at
``risk_range_m`` beyond it, averaged over the edge's two voxels.
"""

import copy
import hashlib
import heapq
import json
import math
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING, Any, TypeVar, cast

import numba
import numpy as np
import numpy.typing as npt
import shapely
from scipy import ndimage
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from uavsim.core.config import CostWeights, RoutingConfig
from uavsim.core.errors import NoPathError, RoutingError
from uavsim.core.types import UAVSpec, Vec3
from uavsim.energy.battery import BatteryModel
from uavsim.energy.models import EnergyModel, WindFn
from uavsim.world.hazards import FireHazard, HazardManager, NoFlyZone
from uavsim.world.map_layer import MapLayer
from uavsim.world.wind import WindField

if TYPE_CHECKING:
    from uavsim.world.world import World

F = TypeVar("F", bound=Callable[..., Any])
F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]
U8 = npt.NDArray[np.uint8]


def njit(fn: F) -> F:
    """``numba.njit(cache=True)`` that keeps the function's static type."""
    return cast(F, numba.njit(cache=True)(fn))


def njit_inline(fn: F) -> F:
    """``njit`` inlined into its callers at Numba IR level.

    Hot helpers that take many arrays use it. An ordinary call increments and decrements
    the reference count of every array argument, which costs more than the helper's work.
    """
    return cast(F, numba.njit(cache=True, inline="always")(fn))


def njit_parallel(fn: F) -> F:
    """``numba.njit(cache=True, parallel=True)`` that keeps the function's static type."""
    return cast(F, numba.njit(cache=True, parallel=True)(fn))


INF = 1e18  # "infinite" cost inside kernels (finite, so sums never produce NaN)
HAZARD_EPS_M = 1.0  # extra inflation that makes free boxes *strictly* clear of hazards
ANY_ANGLE_FACTOR = 1.0 / math.cos(math.pi / 8)  # max octile / Euclidean length ratio
_TIE = 1e-12
_MIN_GROUND_SPEED = 0.5  # m/s, as in energy.models

# Profile vector layout (one UAV class + payload + cost weights).
P_VA, P_VMAX, P_E_CRUISE, P_E_MAX, P_INV_CLIMB, P_E_UP, P_E_DOWN, P_WT, P_WE, P_WR = range(10)
N_PROFILE = 10


STEPS = [
    (dz, dy, dx)
    for dz in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dx in (-1, 0, 1)
    if (dz, dy, dx) != (0, 0, 0)
]  # the 26 neighbour steps (dz, dy, dx)
H8_STEPS = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)]


# ======================================================================================
# Numba kernels
# ======================================================================================


@njit_inline
def ground_speed_k(ax: float, ay: float, hx: float, hy: float, prof: F64) -> tuple[float, float]:
    """Ground speed along unit heading ``(hx, hy)`` in wind ``(ax, ay)``, and the energy rate.

    Holds cruise airspeed; retries at ``max_speed`` if cruise cannot make headway. Returns
    ``(-1, 0)`` when neither can.
    """
    along = ax * hx + ay * hy
    cross = -ax * hy + ay * hx
    va = prof[P_VA]
    disc = va * va - cross * cross
    if disc >= 0.0:
        vg = along + math.sqrt(disc)
        if vg >= _MIN_GROUND_SPEED:
            return vg, prof[P_E_CRUISE]
    vm = prof[P_VMAX]
    if vm > va:
        disc = vm * vm - cross * cross
        if disc >= 0.0:
            vg = along + math.sqrt(disc)
            if vg >= _MIN_GROUND_SPEED:
                return vg, prof[P_E_MAX]
    return -1.0, 0.0


@njit_inline
def edge_cost(
    i: int, j: int, k: int, wind_x: F64, wind_y: F64, risk: F64, dirs: F64, prof: F64
) -> float:
    """Composite cost of the move ``i -> j`` along direction ``k`` (``INF`` if unflyable).

    ``dirs[k] = (hx, hy, horizontal_m, vertical_m)``.
    """
    t = 0.0
    e = 0.0
    hlen = dirs[k, 2]
    if hlen > 0.0:
        vg, erate = ground_speed_k(wind_x[i], wind_y[i], dirs[k, 0], dirs[k, 1], prof)
        if vg <= 0.0:
            return INF
        th = hlen / vg
        t += th
        e += th * erate
    vz = dirs[k, 3]
    if vz > 0.0:
        tv = vz * prof[P_INV_CLIMB]
        t += tv
        e += tv * prof[P_E_UP]
    elif vz < 0.0:
        tv = -vz * prof[P_INV_CLIMB]
        t += tv
        e += tv * prof[P_E_DOWN]
    r = 0.5 * (risk[i] + risk[j])
    return float(prof[P_WT] * t + prof[P_WE] * e + prof[P_WR] * r * t)


@njit_inline
def octile_delta(dx: int, dy: int, dz: int, h8: F64, up: float, down: float) -> float:
    """Relaxed-graph distance of a displacement ``(dx, dy, dz)`` in voxels.

    The relaxed graph has one cost per horizontal direction (its minimum over the grid) and
    one per vertical level step. Its exact distance is the cheapest split of the horizontal
    displacement into a diagonal and a straight run, plus the climb or descent.
    """
    sx = 1 if dx > 0 else (-1 if dx < 0 else 0)
    sgy = 1 if dy > 0 else (-1 if dy < 0 else 0)
    ax = abs(dx)
    ay = abs(dy)
    d = min(ax, ay)
    c = 0.0
    if d > 0:
        c += d * h8[sgy + 1, sx + 1]
    if ax > d:
        c += (ax - d) * h8[1, sx + 1]
    if ay > d:
        c += (ay - d) * h8[sgy + 1, 1]
    if dz > 0:
        c += dz * up
    elif dz < 0:
        c -= dz * down
    return c


@njit_inline
def octile_h(a: int, b: int, sz: int, sy: int, h8: F64, up: float, down: float) -> float:
    """Lower bound on the cost of any grid path ``a -> b`` (a quasi-metric)."""
    za = a // sz
    ra = a - za * sz
    ya = ra // sy
    xa = ra - ya * sy
    zb = b // sz
    rb = b - zb * sz
    yb = rb // sy
    xb = rb - yb * sy
    return octile_delta(xb - xa, yb - ya, zb - za, h8, up, down)


@njit_inline
def vertical_h(a_z: int, b_z: int, up: float, down: float) -> float:
    """Lower bound on the vertical part of the cost from level ``a_z`` to ``b_z``."""
    dz = b_z - a_z
    if dz > 0:
        return dz * up
    return -dz * down


@njit
def reverse_dijkstra_2d(
    goal: int, start: int, blocked2: U8, off2: I64, c2: F64, out: F64, stop_factor: float
) -> float:
    """Cost-to-goal in the 2D relaxed graph, written to ``out``; returns the stop distance.

    ``c2[k, u]`` is the cheapest horizontal move from column ``u`` in direction ``k`` over
    all free levels. The search stops once it has passed ``stop_factor`` times the start's
    distance. Columns left at ``INF`` are at least the returned distance from the goal, so
    ``min(out, stop)`` is a valid lower bound everywhere.
    """
    out[goal] = 0.0
    heap = [(0.0, goal)]
    bound = INF
    last = 0.0
    while len(heap) > 0:
        d, v = heapq.heappop(heap)
        if d > out[v]:
            continue
        last = d
        if d > bound:
            break
        if v == start:
            bound = d * stop_factor + 1e-9
        for k in range(off2.size):
            u = v - off2[k]
            if blocked2[u]:
                continue
            nd = d + c2[k, u]
            if nd < out[u]:
                out[u] = nd
                heapq.heappush(heap, (nd, u))
    if len(heap) == 0:
        return INF
    return last


@njit
def forward_dijkstra_2d(
    start: int, goal: int, blocked2: U8, off2: I64, c2: F64, out: F64, stop_factor: float
) -> float:
    """Cost-from-start in the 2D relaxed graph (mirror of ``reverse_dijkstra_2d``)."""
    out[start] = 0.0
    heap = [(0.0, start)]
    bound = INF
    last = 0.0
    while len(heap) > 0:
        d, u = heapq.heappop(heap)
        if d > out[u]:
            continue
        last = d
        if d > bound:
            break
        if u == goal:
            bound = d * stop_factor + 1e-9
        for k in range(off2.size):
            v = u + off2[k]
            if blocked2[v]:
                continue
            nd = d + c2[k, u]
            if nd < out[v]:
                out[v] = nd
                heapq.heappush(heap, (nd, v))
    if len(heap) == 0:
        return INF
    return last


@njit_parallel
def column_costs(
    blocked: U8,
    wind_x: F64,
    wind_y: F64,
    h8_dirs: F64,
    prof: F64,
    nz: int,
    sz: int,
    cols: I64,
    c2: F64,
) -> None:
    """Fill ``c2[k, col]`` with the cheapest risk-free horizontal move over the free levels.

    ``h8_dirs[k] = (hx, hy, length, 0)`` for the 8 horizontal directions. A column with no
    free level gets ``INF``. Same arithmetic as ``edge_cost``, so it is a lower bound on
    every 3D move leaving that column.
    """
    wt = prof[P_WT]
    we = prof[P_WE]
    for idx in numba.prange(cols.size):
        col = cols[idx]
        for k in range(8):
            c2[k, col] = INF
        for z in range(1, nz + 1):
            i = z * sz + col
            if blocked[i]:
                continue
            for k in range(8):
                vg, erate = ground_speed_k(wind_x[i], wind_y[i], h8_dirs[k, 0], h8_dirs[k, 1], prof)
                if vg <= 0.0:
                    continue
                th = h8_dirs[k, 2] / vg
                c = wt * th + we * (th * erate)
                if c < c2[k, col]:
                    c2[k, col] = c


@njit
def walk_line(
    x0: float,
    y0: float,
    z0: float,
    x1: float,
    y1: float,
    z1: float,
    geo: F64,
    dims: I64,
    blocked: U8,
    wind_x: F64,
    wind_y: F64,
    risk: F64,
    prof: F64,
) -> tuple[bool, float, float]:
    """Walk the voxels a straight segment touches; return ``(clear, cost, time)``.

    ``geo = (res_xy, res_z, z_bottom)`` and ``dims = (nx, ny, nz, sy, sz)`` (unpadded sizes,
    padded strides). The walk is a 3D DDA (Amanatides & Woo). When the segment crosses an
    edge or a corner exactly, every voxel meeting there must be free, so corner-touching a
    blocked voxel counts as a collision. With ``prof[P_WT] < 0`` only clearance is checked.
    """
    res = geo[0]
    rz = geo[1]
    zb = geo[2]
    nx = dims[0]
    ny = dims[1]
    nz = dims[2]
    sy = dims[3]
    sz = dims[4]
    u0 = x0 / res
    v0 = y0 / res
    w0 = (z0 - zb) / rz
    u1 = x1 / res
    v1 = y1 / res
    w1 = (z1 - zb) / rz
    if (
        min(u0, u1) < 0.0
        or min(v0, v1) < 0.0
        or min(w0, w1) < 0.0
        or max(u0, u1) >= nx
        or max(v0, v1) >= ny
        or max(w0, w1) >= nz
    ):
        return False, INF, INF
    ix = math.floor(u0)
    iy = math.floor(v0)
    iz = math.floor(w0)
    du = u1 - u0
    dv = v1 - v0
    dw = w1 - w0
    sx = 1 if du > 0 else (-1 if du < 0 else 0)
    syy = 1 if dv > 0 else (-1 if dv < 0 else 0)
    szz = 1 if dw > 0 else (-1 if dw < 0 else 0)
    tdx = abs(1.0 / du) if du != 0 else INF
    tdy = abs(1.0 / dv) if dv != 0 else INF
    tdz = abs(1.0 / dw) if dw != 0 else INF
    tmx = ((ix + 1 - u0) / du if du > 0 else (u0 - ix) / -du) if du != 0 else INF
    tmy = ((iy + 1 - v0) / dv if dv > 0 else (v0 - iy) / -dv) if dv != 0 else INF
    tmz = ((iz + 1 - w0) / dw if dw > 0 else (w0 - iz) / -dw) if dw != 0 else INF

    hx_m = x1 - x0
    hy_m = y1 - y0
    hlen = math.sqrt(hx_m * hx_m + hy_m * hy_m)
    vlen = z1 - z0
    check_only = prof[P_WT] < 0.0
    hx = hx_m / hlen if hlen > 0 else 0.0
    hy = hy_m / hlen if hlen > 0 else 0.0
    cost = 0.0
    time = 0.0
    t = 0.0
    while True:
        idx = (iz + 1) * sz + (iy + 1) * sy + (ix + 1)
        if blocked[idx]:
            return False, INF, INF
        tn = min(tmx, tmy, tmz, 1.0)
        if not check_only:
            frac = tn - t
            if frac > 0.0:
                tt = 0.0
                ee = 0.0
                if hlen > 0.0:
                    vg, erate = ground_speed_k(wind_x[idx], wind_y[idx], hx, hy, prof)
                    if vg <= 0.0:
                        return False, INF, INF
                    th = frac * hlen / vg
                    tt += th
                    ee += th * erate
                if vlen > 0.0:
                    tv = frac * vlen * prof[P_INV_CLIMB]
                    tt += tv
                    ee += tv * prof[P_E_UP]
                elif vlen < 0.0:
                    tv = -frac * vlen * prof[P_INV_CLIMB]
                    tt += tv
                    ee += tv * prof[P_E_DOWN]
                cost += prof[P_WT] * tt + prof[P_WE] * ee + prof[P_WR] * risk[idx] * tt
                time += tt
        if tn >= 1.0:
            break
        mx = tmx - tn <= _TIE
        my = tmy - tn <= _TIE
        mz = tmz - tn <= _TIE
        n_axes = int(mx) + int(my) + int(mz)
        if n_axes > 1:
            # Exact edge/corner crossing: every voxel meeting there must be free.
            for bx in range(2 if mx else 1):
                for by in range(2 if my else 1):
                    for bz in range(2 if mz else 1):
                        jx = ix + bx * sx
                        jy = iy + by * syy
                        jz = iz + bz * szz
                        j = (jz + 1) * sz + (jy + 1) * sy + (jx + 1)
                        if blocked[j]:
                            return False, INF, INF
        if mx:
            ix += sx
            tmx += tdx
        if my:
            iy += syy
            tmy += tdy
        if mz:
            iz += szz
            tmz += tdz
        if ix < 0 or iy < 0 or iz < 0 or ix >= nx or iy >= ny or iz >= nz:
            return False, INF, INF
        t = tn
    return True, cost, time


# ======================================================================================
# Python side
# ======================================================================================


@dataclass(frozen=True)
class CostProfile:
    """Edge-cost constants and heuristic tables for one UAV class, payload and weight set.

    Attributes:
        key: Cache key ``(class, payload, weights)``.
        prof: Scalars read by the kernels (``P_*`` layout).
        h8: Per-move lower bound for each horizontal direction, ``h8[dy + 1, dx + 1]``.
        c2: ``(8, columns)`` cheapest horizontal move from each column, over free levels.
        up: Lower bound on climbing one level.
        down: Lower bound on descending one level.
    """

    key: tuple[Any, ...]
    prof: F64
    h8: F64
    c2: F64
    up: float
    down: float


def profile_scalars(
    spec: UAVSpec, payload_kg: float, model: EnergyModel, weights: CostWeights
) -> F64:
    """Kernel profile vector for a class and payload (energy rates in Wh/s, cell side)."""
    battery = BatteryModel.from_spec(spec)
    va, vmax = spec.cruise_speed, max(spec.max_speed, spec.cruise_speed)

    def rate(airspeed: float, climb: float, hover: bool) -> float:
        return battery.draw_wh(model.power(spec, airspeed, climb, payload_kg, hover), 1.0)

    prof = np.zeros(N_PROFILE)
    prof[P_VA] = va
    prof[P_VMAX] = vmax
    prof[P_E_CRUISE] = rate(va, 0.0, False)
    prof[P_E_MAX] = rate(vmax, 0.0, False)
    prof[P_INV_CLIMB] = 1.0 / spec.climb_rate
    prof[P_E_UP] = rate(0.0, spec.climb_rate, True)
    prof[P_E_DOWN] = rate(0.0, 0.0, True)
    prof[P_WT] = weights.time
    prof[P_WE] = weights.energy
    prof[P_WR] = weights.risk
    return prof


def _wind_arrays(field: WindField, xs: F64, ys: F64, z_levels: F64) -> tuple[F64, F64]:
    """``WindField.wind_at`` at every ``(z, y, x)`` of a lattice, vectorised.

    Bilinear in (x, y) on the coarse wind grid, then linear between altitude bands
    (clamped outside them), exactly as ``wind_at``.
    """
    cs = field.cfg.cell_size_m
    gx = np.clip(xs / cs, 0.0, field.nx - 1.0)
    gy = np.clip(ys / cs, 0.0, field.ny - 1.0)
    ix = np.minimum(gx.astype(np.int64), field.nx - 2)
    iy = np.minimum(gy.astype(np.int64), field.ny - 2)
    fx = (gx - ix)[None, None, :, None]
    fy = (gy - iy)[None, :, None, None]
    g = field.grid  # (bands, gy, gx, 2)
    ixx, iyy = np.meshgrid(ix, iy)
    layer = (
        g[:, iyy, ixx] * (1 - fx) * (1 - fy)
        + g[:, iyy, ixx + 1] * fx * (1 - fy)
        + g[:, iyy + 1, ixx] * (1 - fx) * fy
        + g[:, iyy + 1, ixx + 1] * fx * fy
    )  # (bands, ny, nx, 2)
    bands = field.bands
    shape = (len(z_levels), len(ys), len(xs))
    out_x, out_y = np.empty(shape), np.empty(shape)
    for k, z in enumerate(z_levels):
        if len(bands) == 1:
            lo, hi, t = layer[0], layer[0], 0.0
        else:
            j = int(np.clip(np.searchsorted(bands, z, side="right") - 1, 0, len(bands) - 2))
            span = bands[j + 1] - bands[j]
            t = 0.0 if span <= 0 else float(np.clip((z - bands[j]) / span, 0.0, 1.0))
            lo, hi = layer[j], layer[j + 1]
        out_x[k] = lo[..., 0] * (1 - t) + hi[..., 0] * t
        out_y[k] = lo[..., 1] * (1 - t) + hi[..., 1] * t
    return out_x, out_y


def hazard_key(hazards: HazardManager, lookahead_s: float = 0.0) -> str:
    """Stable hash of the hazard state that affects flight (fires and no-fly zones).

    Floods are left out: they do not block flight, and they grow every tick.
    """
    t, t_end = hazards.t, hazards.t + lookahead_s
    rec = {
        "fires": [
            [f.id, f.cx, f.cy, f.radius_m] for f in sorted(hazards.fires.values(), key=_by_id)
        ],
        "nfzs": [
            [n.id, n.footprint.wkt, n.z_min, n.z_max, _nfz_in_window(n, t, t_end)]
            for n in sorted(hazards.nfzs.values(), key=_by_id)
        ],
    }
    blob = json.dumps(rec, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def _by_id(h: FireHazard | NoFlyZone) -> str:
    return h.id


def _nfz_in_window(nfz: NoFlyZone, t: float, t_end: float) -> bool:
    """True if ``nfz`` is in force at some time in ``[t, t_end]``."""
    return nfz.active_from <= t_end and (nfz.active_until is None or t < nfz.active_until)


class VoxelGrid:
    """Planning grid: blocked voxels, wind and risk per voxel, cost profiles, line checks.

    A grid is an immutable snapshot of the airspace at time ``t``. ``with_hazards`` and
    ``with_wind`` derive a new grid that shares the unchanged parts. Build one with
    ``VoxelGrid.build`` or ``VoxelGrid.from_world``.
    """

    def __init__(
        self,
        *,
        map_layer: MapLayer,
        z_levels: F64,
        res_z: float,
        building_blocked: npt.NDArray[np.bool_],
        hazards: HazardManager,
        wind_x: F64,
        wind_y: F64,
        wind_epoch: int,
        routing: RoutingConfig,
        lookahead_s: float = 0.0,
    ) -> None:
        self.map = map_layer
        self.res_xy = float(map_layer.res_m)
        self.res_z = float(res_z)
        self.z_levels = z_levels
        self.nz = len(z_levels)
        self.ny, self.nx = map_layer.shape
        self.size_m = map_layer.size_m
        self.routing = routing
        self.hazard_buffer_m = routing.hazard_buffer_m
        self.lookahead_s = lookahead_s
        self.hazards = hazards
        self.t = hazards.t
        self.wind_epoch = wind_epoch
        self.hazard_key = hazard_key(hazards, lookahead_s)
        self._building = building_blocked
        self._wind3 = (wind_x, wind_y)
        self.hazard_mask = self._hazard_mask(hazards)
        self.risk3 = self._risk_field(self.hazard_mask)

        self.NX, self.NY, self.NZ = self.nx + 2, self.ny + 2, self.nz + 2
        self.sy = self.NX
        self.sz = self.NX * self.NY
        blocked3 = building_blocked | self.hazard_mask
        self.blocked3 = blocked3
        self.blocked: U8 = np.pad(blocked3, 1, constant_values=True).astype(np.uint8).ravel()
        self.wind_x: F64 = np.pad(wind_x, 1).ravel()
        self.wind_y: F64 = np.pad(wind_y, 1).ravel()
        self.risk: F64 = np.pad(self.risk3, 1, constant_values=1.0).ravel()
        self.size = self.blocked.size
        col_blocked = np.pad(blocked3.all(axis=0), 1, constant_values=True)
        self.blocked2: U8 = col_blocked.astype(np.uint8).ravel()

        res, rz = self.res_xy, self.res_z
        self.offsets: I64 = np.array([dz * self.sz + dy * self.sy + dx for dz, dy, dx in STEPS])
        dirs = np.zeros((len(STEPS), 4))
        for k, (dz, dy, dx) in enumerate(STEPS):
            h = math.hypot(dx, dy) * res
            dirs[k] = (dx * res / h if h else 0.0, dy * res / h if h else 0.0, h, dz * rz)
        self.dirs: F64 = dirs
        # Moves grouped by horizontal direction: groups[h] = (k for dz = -1, 0, +1), in
        # H8_STEPS order; vgroups = (k down, k up). Kernels reuse one wind triangle per group.
        kof = {st: k for k, st in enumerate(STEPS)}
        self.groups: I64 = np.array(
            [[kof[(dz, dy, dx)] for dz in (-1, 0, 1)] for dy, dx in H8_STEPS]
        )
        self.vgroups: I64 = np.array([kof[(-1, 0, 0)], kof[(1, 0, 0)]])
        self.off2: I64 = np.array([dy * self.sy + dx for dy, dx in H8_STEPS])
        self.geo: F64 = np.array([res, rz, float(z_levels[0] - rz / 2)])
        self.dims: I64 = np.array([self.nx, self.ny, self.nz, self.sy, self.sz])
        self._check_prof = np.full(N_PROFILE, -1.0)
        self._profiles: OrderedDict[tuple[Any, ...], CostProfile] = OrderedDict()
        # (parent's profiles, columns to recompute) for grids made by ``with_hazards``.
        self._inherit: tuple[OrderedDict[tuple[Any, ...], CostProfile], I64] | None = None
        # (id of the parent grid, changed voxels) for grids made by ``with_hazards``.
        self._delta: tuple[int, I64] | None = None
        self._h2: OrderedDict[tuple[Any, ...], tuple[F64, float]] = OrderedDict()

    # --- construction ---------------------------------------------------------------

    @classmethod
    def build(
        cls,
        map_layer: MapLayer,
        hazards: HazardManager,
        wind: WindField,
        routing: RoutingConfig,
        altitude_bands_m: Sequence[float],
        lookahead_s: float = 0.0,
    ) -> "VoxelGrid":
        """Grid over ``altitude_bands_m`` from a map, hazards (at ``hazards.t``) and wind.

        ``lookahead_s`` also blocks no-fly zones that become active within that horizon.
        """
        rz = routing.vertical_res_m
        lo, hi = float(min(altitude_bands_m)), float(max(altitude_bands_m))
        z_levels = np.arange(lo, hi + rz / 2, rz)
        building = cls._building_mask(map_layer, z_levels, rz, routing.obstacle_clearance_m)
        wx, wy = cls._wind_arrays(map_layer, z_levels, wind)
        return cls(
            map_layer=map_layer,
            z_levels=z_levels,
            res_z=rz,
            building_blocked=building,
            hazards=copy.deepcopy(hazards),
            wind_x=wx,
            wind_y=wy,
            wind_epoch=wind.epoch,
            routing=routing,
            lookahead_s=lookahead_s,
        )

    @classmethod
    def from_world(cls, world: "World", routing: RoutingConfig | None = None) -> "VoxelGrid":
        """Grid for a ``uavsim.world.World`` at its current time."""
        cfg = world.cfg
        return cls.build(
            world.map,
            world.hazards,
            world.wind,
            routing or cfg.routing,
            cfg.world.altitude_bands_m,
        )

    def with_hazards(self, hazards: HazardManager) -> "VoxelGrid":
        """Same map and wind, new hazard state.

        Cost profiles are derived from this grid's, recomputing only changed columns.
        """
        wx, wy = self._wind3
        child = VoxelGrid(
            map_layer=self.map,
            z_levels=self.z_levels,
            res_z=self.res_z,
            building_blocked=self._building,
            hazards=copy.deepcopy(hazards),
            wind_x=wx,
            wind_y=wy,
            wind_epoch=self.wind_epoch,
            routing=self.routing,
            lookahead_s=self.lookahead_s,
        )
        rows, cols = self._hazard_change_region(self.hazards, child.hazards)
        sub_b = child.blocked3[:, rows, cols] != self.blocked3[:, rows, cols]
        sub_r = child.risk3[:, rows, cols] != self.risk3[:, rows, cols]
        iz, iy, ix = np.nonzero(sub_b | sub_r)
        iy, ix = iy + rows.start, ix + cols.start
        child._delta = (
            id(self),
            ((iz + 1) * self.sz + (iy + 1) * self.sy + ix + 1).astype(np.int64),
        )
        col_changed = np.any(sub_b, axis=0)
        cy, cx = np.nonzero(col_changed)
        cy, cx = cy + rows.start, cx + cols.start
        child._inherit = (self._profiles, ((cy + 1) * self.sy + cx + 1).astype(np.int64))
        return child

    def _hazard_change_region(self, old: HazardManager, new: HazardManager) -> tuple[slice, slice]:
        """Cell rows/columns that can differ between grids built from ``old`` and ``new``.

        The region is the bounding box of every added, removed or modified fire or no-fly
        zone, grown by the hazard buffer and the risk range.
        """
        boxes: list[tuple[float, float, float, float]] = []
        t0, t1 = old.t, new.t
        la = self.lookahead_s
        for fid in old.fires.keys() | new.fires.keys():
            a, b = old.fires.get(fid), new.fires.get(fid)
            ka = None if a is None else (a.cx, a.cy, a.radius_m)
            kb = None if b is None else (b.cx, b.cy, b.radius_m)
            if ka != kb:
                for f in (a, b):
                    if f is not None:
                        boxes.append(
                            (
                                f.cx - f.radius_m,
                                f.cy - f.radius_m,
                                f.cx + f.radius_m,
                                f.cy + f.radius_m,
                            )
                        )
        for nid in old.nfzs.keys() | new.nfzs.keys():
            na, nb = old.nfzs.get(nid), new.nfzs.get(nid)
            ka2 = (
                None
                if na is None
                else (na.footprint.wkt, na.z_min, na.z_max, _nfz_in_window(na, t0, t0 + la))
            )
            kb2 = (
                None
                if nb is None
                else (nb.footprint.wkt, nb.z_min, nb.z_max, _nfz_in_window(nb, t1, t1 + la))
            )
            if ka2 != kb2:
                for n in (na, nb):
                    if n is not None:
                        boxes.append(n.footprint.bounds)
        if not boxes:
            return slice(0, 0), slice(0, 0)
        grow = self.hazard_buffer_m + HAZARD_EPS_M + self.routing.risk_range_m + 2 * self.res_xy
        x0 = min(b[0] for b in boxes) - grow
        y0 = min(b[1] for b in boxes) - grow
        x1 = max(b[2] for b in boxes) + grow
        y1 = max(b[3] for b in boxes) + grow
        return self._cell_bounds(Polygon.from_bounds(x0, y0, x1, y1))

    def delta_from(self, other: "VoxelGrid") -> I64 | None:
        """Changed voxels relative to ``other`` if this grid was made from it by
        ``with_hazards`` (same values as ``changed_voxels``, found without a full scan)."""
        if self._delta is not None and self._delta[0] == id(other):
            return self._delta[1]
        return None

    def interior_columns(self) -> I64:
        """Padded 2D indices of all map columns."""
        iy, ix = np.divmod(np.arange(self.ny * self.nx), self.nx)
        return ((iy + 1) * self.sy + ix + 1).astype(np.int64)

    def with_wind(self, wind: WindField) -> "VoxelGrid":
        """Same map and hazards, new wind state."""
        wx, wy = self._wind_arrays(self.map, self.z_levels, wind)
        return VoxelGrid(
            map_layer=self.map,
            z_levels=self.z_levels,
            res_z=self.res_z,
            building_blocked=self._building,
            hazards=self.hazards,
            wind_x=wx,
            wind_y=wy,
            wind_epoch=wind.epoch,
            routing=self.routing,
            lookahead_s=self.lookahead_s,
        )

    @staticmethod
    def _building_mask(
        map_layer: MapLayer, z_levels: F64, rz: float, clearance: float
    ) -> npt.NDArray[np.bool_]:
        h = map_layer.heights.astype(np.float64)
        if clearance > 0:
            k = math.ceil(clearance / map_layer.res_m)
            h = ndimage.maximum_filter(h, size=2 * k + 1, mode="constant", cval=0.0)
        z_bottom = z_levels - rz / 2
        return np.asarray((h[None] > 0) & (z_bottom[:, None, None] <= h[None] + clearance))

    @staticmethod
    def _wind_arrays(map_layer: MapLayer, z_levels: F64, wind: WindField) -> tuple[F64, F64]:
        ny, nx = map_layer.shape
        r = map_layer.res_m
        xs = (np.arange(nx, dtype=np.float64) + 0.5) * r
        ys = (np.arange(ny, dtype=np.float64) + 0.5) * r
        return _wind_arrays(wind, xs, ys, z_levels)

    def _cell_bounds(self, geom: BaseGeometry) -> tuple[slice, slice]:
        if geom.is_empty:
            return slice(0, 0), slice(0, 0)
        x0, y0, x1, y1 = geom.bounds
        r = self.res_xy
        ix0 = max(0, math.floor(x0 / r) - 1)
        iy0 = max(0, math.floor(y0 / r) - 1)
        ix1 = min(self.nx, math.ceil(x1 / r) + 1)
        iy1 = min(self.ny, math.ceil(y1 / r) + 1)
        return slice(iy0, max(iy0, iy1)), slice(ix0, max(ix0, ix1))

    def _hazard_mask(self, hazards: HazardManager) -> npt.NDArray[np.bool_]:
        mask = np.zeros((self.nz, self.ny, self.nx), dtype=bool)
        r = self.res_xy
        grow = self.hazard_buffer_m + HAZARD_EPS_M
        for fire in hazards.fires.values():
            rad = fire.radius_m + grow
            sy_, sx_ = self._cell_bounds(
                Polygon.from_bounds(fire.cx - rad, fire.cy - rad, fire.cx + rad, fire.cy + rad)
            )
            x0 = np.arange(sx_.start, sx_.stop) * r
            y0 = np.arange(sy_.start, sy_.stop) * r
            dx = np.maximum(np.maximum(x0 - fire.cx, 0.0), fire.cx - (x0 + r))
            dy = np.maximum(np.maximum(y0 - fire.cy, 0.0), fire.cy - (y0 + r))
            hit = dy[:, None] ** 2 + dx[None, :] ** 2 <= rad * rad
            mask[:, sy_, sx_] |= hit[None]
        z_lo = self.z_levels - self.res_z / 2
        z_hi = self.z_levels + self.res_z / 2
        t, t_end = hazards.t, hazards.t + self.lookahead_s
        for nfz in hazards.nfzs.values():
            if not _nfz_in_window(nfz, t, t_end):
                continue
            levels = (z_hi >= nfz.z_min - grow) & (z_lo <= nfz.z_max + grow)
            if not levels.any():
                continue
            poly = nfz.footprint.buffer(grow, quad_segs=16)
            sy_, sx_ = self._cell_bounds(poly)
            xi = np.arange(sx_.start, sx_.stop) * r
            yi = np.arange(sy_.start, sy_.stop) * r
            gx, gy = np.meshgrid(xi, yi)
            boxes = shapely.box(gx, gy, gx + r, gy + r)
            shapely.prepare(poly)
            hit = shapely.intersects(boxes, poly)
            rows = np.arange(sy_.start, sy_.stop)
            cols = np.arange(sx_.start, sx_.stop)
            mask[np.ix_(levels, rows, cols)] |= hit[None]
        return mask

    def _risk_field(self, hazard_mask: npt.NDArray[np.bool_]) -> F64:
        risk = np.zeros(hazard_mask.shape)
        rr = self.routing.risk_range_m
        if rr <= 0 or not hazard_mask.any():
            return risk
        k = math.ceil(rr / self.res_xy) + 1
        cols = hazard_mask.any(axis=0)
        ys, xs = np.nonzero(cols)
        y0, y1 = max(0, int(np.min(ys)) - k), min(self.ny, int(np.max(ys)) + k + 1)
        x0, x1 = max(0, int(np.min(xs)) - k), min(self.nx, int(np.max(xs)) + k + 1)
        sub = hazard_mask[:, y0:y1, x0:x1]
        dist = ndimage.distance_transform_edt(~sub, sampling=(self.res_z, self.res_xy, self.res_xy))
        risk[:, y0:y1, x0:x1] = np.clip(1.0 - np.asarray(dist) / rr, 0.0, 1.0)
        return risk

    # --- identity ---------------------------------------------------------------------

    @property
    def key(self) -> tuple[str, int]:
        """``(hazard_key, wind_epoch)``; cost caches are invalidated when it changes."""
        return self.hazard_key, self.wind_epoch

    def same_wind(self, other: "VoxelGrid") -> bool:
        """True if both grids hold the same wind (shared arrays or equal values)."""
        a, b = self._wind3, other._wind3
        if a[0] is b[0] and a[1] is b[1]:
            return True
        return bool(np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]))

    def changed_voxels(self, other: "VoxelGrid") -> I64:
        """Flat (padded) indices whose blocked state, risk or wind differ from ``other``."""
        if self.size != other.size:
            raise RoutingError("grids have different shapes")
        diff = (self.blocked3 != other.blocked3) | (self.risk3 != other.risk3)
        if not self.same_wind(other):
            diff |= (self._wind3[0] != other._wind3[0]) | (self._wind3[1] != other._wind3[1])
        iz, iy, ix = np.nonzero(diff)
        out: I64 = ((iz + 1) * self.sz + (iy + 1) * self.sy + (ix + 1)).astype(np.int64)
        return out

    # --- indexing ---------------------------------------------------------------------

    def index(self, iz: int, iy: int, ix: int) -> int:
        """Flat (padded) index of voxel ``(iz, iy, ix)``."""
        return (iz + 1) * self.sz + (iy + 1) * self.sy + (ix + 1)

    def unravel(self, i: int) -> tuple[int, int, int]:
        """``(iz, iy, ix)`` of a flat index."""
        z, r = divmod(int(i), self.sz)
        y, x = divmod(r, self.sy)
        return z - 1, y - 1, x - 1

    def center(self, i: int) -> Vec3:
        """Centre of a voxel."""
        iz, iy, ix = self.unravel(i)
        r = self.res_xy
        return Vec3((ix + 0.5) * r, (iy + 0.5) * r, float(self.z_levels[iz]))

    def level_of(self, z: float) -> int:
        """Nearest level index to altitude ``z`` (clamped)."""
        lv = round((z - float(self.z_levels[0])) / self.res_z)
        return min(max(lv, 0), self.nz - 1)

    def voxel_at(self, p: Vec3) -> int:
        """Flat index of the voxel containing ``p``, or ``-1`` outside the grid."""
        r = self.res_xy
        ix, iy = math.floor(p.x / r), math.floor(p.y / r)
        iz = math.floor((p.z - self.geo[2]) / self.res_z)
        if not (0 <= ix < self.nx and 0 <= iy < self.ny and 0 <= iz < self.nz):
            return -1
        return self.index(iz, iy, ix)

    def is_free(self, i: int) -> bool:
        """True if voxel ``i`` is flyable."""
        return not self.blocked[i]

    def level_range(self, z_min: float | None, z_max: float | None) -> tuple[int, int]:
        """Padded z-index range ``[lo, hi]`` for optional altitude limits."""
        lo = 0 if z_min is None else self.level_of(z_min)
        hi = self.nz - 1 if z_max is None else self.level_of(z_max)
        if z_min is not None and self.z_levels[lo] < z_min - 1e-9 and lo < self.nz - 1:
            lo += 1
        if z_max is not None and self.z_levels[hi] > z_max + 1e-9 and hi > 0:
            hi -= 1
        if lo > hi:
            raise RoutingError(f"altitude limits [{z_min}, {z_max}] contain no grid level")
        return lo + 1, hi + 1

    # --- queries ----------------------------------------------------------------------

    def segment_free(self, a: Vec3, b: Vec3) -> bool:
        """True if segment ``a -> b`` touches only free voxels (conservative)."""
        ok, _, _ = walk_line(
            a.x, a.y, a.z, b.x, b.y, b.z, self.geo, self.dims, self.blocked,
            self.wind_x, self.wind_y, self.risk, self._check_prof,
        )  # fmt: skip
        return bool(ok)

    def line_cost(self, a: Vec3, b: Vec3, profile: CostProfile) -> tuple[bool, float, float]:
        """``(clear, composite cost, time)`` of flying straight from ``a`` to ``b``."""
        ok, c, t = walk_line(
            a.x, a.y, a.z, b.x, b.y, b.z, self.geo, self.dims, self.blocked,
            self.wind_x, self.wind_y, self.risk, profile.prof,
        )  # fmt: skip
        return bool(ok), float(c), float(t)

    def wind_at(self, p: Vec3) -> Vec3:
        """Wind at ``p``, trilinear between voxel centres (consistent with this snapshot)."""
        wx, wy = self._wind3
        r = self.res_xy
        fx = min(max(p.x / r - 0.5, 0.0), self.nx - 1.0)
        fy = min(max(p.y / r - 0.5, 0.0), self.ny - 1.0)
        fz = min(max((p.z - float(self.z_levels[0])) / self.res_z, 0.0), self.nz - 1.0)
        x0, y0, z0 = min(int(fx), self.nx - 2), min(int(fy), self.ny - 2), int(fz)
        z0 = min(z0, max(self.nz - 2, 0))
        tx, ty = fx - x0, fy - y0
        tz = fz - z0 if self.nz > 1 else 0.0
        z1 = min(z0 + 1, self.nz - 1)
        out = []
        for arr in (wx, wy):
            c00 = arr[z0, y0, x0] * (1 - tx) + arr[z0, y0, x0 + 1] * tx
            c01 = arr[z0, y0 + 1, x0] * (1 - tx) + arr[z0, y0 + 1, x0 + 1] * tx
            c10 = arr[z1, y0, x0] * (1 - tx) + arr[z1, y0, x0 + 1] * tx
            c11 = arr[z1, y0 + 1, x0] * (1 - tx) + arr[z1, y0 + 1, x0 + 1] * tx
            lo = c00 * (1 - ty) + c01 * ty
            hi = c10 * (1 - ty) + c11 * ty
            out.append(float(lo * (1 - tz) + hi * tz))
        return Vec3(out[0], out[1], 0.0)

    def wind_fn(self) -> WindFn:
        """This snapshot's wind as an energy-model ``WindFn``."""
        return lambda pos, _t: self.wind_at(pos)

    def risk_at(self, p: Vec3) -> float:
        """Risk density of the voxel containing ``p`` (1 outside the grid)."""
        i = self.voxel_at(p)
        if i < 0:
            # Below the lowest level: use the column's lowest voxel.
            j = self.voxel_at(Vec3(p.x, p.y, float(self.z_levels[0])))
            return 1.0 if j < 0 else float(self.risk[j])
        return float(self.risk[i])

    def path_risk(self, points: Sequence[Vec3], seg_times: Sequence[float]) -> float:
        """Risk exposure ``sum(risk * dt)`` along a polyline with known segment times."""
        total = 0.0
        step = self.res_xy / 2
        for (a, b), dt in zip(pairwise(points), seg_times, strict=True):
            n = max(1, math.ceil(math.dist(a, b) / step))
            acc = 0.0
            for s in range(n):
                f = (s + 0.5) / n
                acc += self.risk_at(Vec3(*(a[d] + (b[d] - a[d]) * f for d in range(3))))
            total += acc / n * dt
        return total

    # --- cost profiles and heuristics -----------------------------------------------------

    def profile(
        self, spec: UAVSpec, payload_kg: float, model: EnergyModel, weights: CostWeights
    ) -> CostProfile:
        """Cost profile for a class, payload and weights (cached on this grid)."""
        key = (spec.cls, round(payload_kg, 3), weights.time, weights.energy, weights.risk)
        hit = self._profiles.get(key)
        if hit is not None:
            self._profiles.move_to_end(key)
            return hit
        prof = profile_scalars(spec, payload_kg, model, weights)
        inherited = self._inherit[0].get(key) if self._inherit is not None else None
        if inherited is not None and self._inherit is not None:
            # Same wind as the parent grid: only columns whose free set changed differ.
            c2 = inherited.c2.copy()
            cols = self._inherit[1]
        else:
            c2 = np.full((8, self.NY * self.NX), INF)
            cols = self.interior_columns()
        h8_dirs = self.dirs[self.groups[:, 1]]
        column_costs(
            self.blocked, self.wind_x, self.wind_y, h8_dirs, prof, self.nz, self.sz, cols, c2
        )
        best = c2.min(axis=1)
        h8 = np.zeros((3, 3))
        for k, (dy, dx) in enumerate(H8_STEPS):
            h8[dy + 1, dx + 1] = best[k]
        lv = self.res_z * prof[P_INV_CLIMB]
        up = lv * (prof[P_WT] + prof[P_WE] * prof[P_E_UP])
        down = lv * (prof[P_WT] + prof[P_WE] * prof[P_E_DOWN])
        cp = CostProfile(key, prof, h8, c2, float(up), float(down))
        self._profiles[key] = cp
        if len(self._profiles) > 16:
            self._profiles.popitem(last=False)
        return cp

    def heuristic_2d(
        self, profile: CostProfile, goal: int, start: int, stop_factor: float = 1.5
    ) -> tuple[F64, float]:
        """2D relaxed cost-to-goal table and its stop distance (cached per goal column)."""
        g2 = goal % self.sz
        s2 = start % self.sz
        key = (profile.key, g2)
        hit = self._h2.get(key)
        if hit is not None and hit[0][s2] <= hit[1]:  # the start column was settled
            self._h2.move_to_end(key)
            return hit
        out = np.full(self.NY * self.NX, INF)
        stop = reverse_dijkstra_2d(g2, s2, self.blocked2, self.off2, profile.c2, out, stop_factor)
        self._h2[key] = (out, float(stop))
        if len(self._h2) > 32:
            self._h2.popitem(last=False)
        return out, float(stop)

    # --- start / goal connection ------------------------------------------------------

    def connect(self, p: Vec3, lz_lo: int, lz_hi: int) -> tuple[int, list[Vec3]]:
        """Free voxel to enter the grid from ``p``, and the connector points between them.

        Prefers the voxel containing ``p``, then the levels above it, then those below,
        within the padded level range ``[lz_lo, lz_hi]``. A vertical connector (take-off,
        landing or a band change) is checked exactly against buildings and hazards.

        Raises:
            NoPathError: If ``p`` is outside the map, no level in range is free, or the
                connector crosses a building or a buffered hazard.
        """
        if not self.map.in_bounds(p.x, p.y):
            raise NoPathError(f"{p} is outside the map")
        r = self.res_xy
        ix = min(math.floor(p.x / r), self.nx - 1)
        iy = min(math.floor(p.y / r), self.ny - 1)
        lo, hi = lz_lo - 1, lz_hi - 1
        here = min(max(self.level_of(p.z), lo), hi)
        order = [here, *range(here + 1, hi + 1), *range(here - 1, lo - 1, -1)]
        for lv in order:
            i = self.index(lv, iy, ix)
            if not self.blocked[i]:
                break
        else:
            raise NoPathError(f"no free grid level above or below {p}")
        zc = float(self.z_levels[lv])
        inside_box = abs(p.z - zc) <= self.res_z / 2 and self.voxel_at(p) == i
        if inside_box:
            return i, []
        top = Vec3(p.x, p.y, zc)
        if self.hazards.segment_blocked(p, top, self.hazard_buffer_m) or not self.map.segment_clear(
            p, top
        ):
            raise NoPathError(f"vertical connector from {p} to {zc:.0f} m is blocked")
        return i, [top]

    # --- sampling (tests, calibration, benchmarks) ----------------------------------------

    def free_indices(self, levels: Sequence[int] | None = None) -> I64:
        """Flat indices of free voxels, optionally only on the given (unpadded) levels."""
        idx = np.flatnonzero(self.blocked == 0)
        if levels is not None:
            lz = idx // self.sz - 1
            idx = idx[np.isin(lz, np.asarray(levels))]
        return idx.astype(np.int64)

    def blocked_footprint(self, z: float, region: BaseGeometry | None = None) -> BaseGeometry:
        """Union of blocked cell boxes on the level nearest ``z`` (optionally clipped)."""
        lv = self.level_of(z)
        mask = self.blocked3[lv]
        if region is not None:
            sy_, sx_ = self._cell_bounds(region)
        else:
            sy_, sx_ = slice(0, self.ny), slice(0, self.nx)
        ys, xs = np.nonzero(mask[sy_, sx_])
        if ys.size == 0:
            return Polygon()
        r = self.res_xy
        x0 = (xs + sx_.start) * r
        y0 = (ys + sy_.start) * r
        boxes = shapely.box(x0, y0, x0 + r, y0 + r)
        return shapely.union_all(boxes)
