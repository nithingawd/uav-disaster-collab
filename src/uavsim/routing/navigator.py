"""``Navigator``: planner wrapper used by the allocator and the UAV agents (ADR 0009).

It adds what a simulation run needs on top of ``PathPlanner.plan``:

- **Landing pads.** Every UAV has its own pad at each station, so UAVs never share a
  take-off or landing column. Pads lie at ``pad_spacing_m`` steps along the street axes
  through the station (stations sit at street crossings), and only pads with a clear
  vertical column are used. UAV ``k`` in fleet order gets pad ``k`` (mod the pad count).
- **Task points.** A ground target inside a building footprint (a delivery drop on a
  roof, for example) becomes a hover point above the roof. An air target inside a blocked
  voxel is raised to the first free level.
- **Escape.** If a UAV's own voxel has become blocked (a growing fire, an NFZ switching
  on), the path starts with a straight hop to the nearest free voxel centre.
- **Path cache (ADR 0010).** A path depends only on the grid snapshot, the endpoints, the
  class and the payload (the planning grid's wind does not vary in time), so ``plan``
  results are kept per grid key in a bounded LRU cache.
"""

import math
from collections import OrderedDict
from collections.abc import Callable, Mapping

import numpy as np

from uavsim.core.errors import NoPathError
from uavsim.core.geometry import dist3
from uavsim.core.types import ChargingStation, UAVSpec, Vec3
from uavsim.routing.base import Path, PathPlanner, PlanConstraints, make_planner
from uavsim.routing.grid import VoxelGrid

GROUND_EPS_M = 0.5
"""A UAV at or below this altitude is on the ground (motors off)."""

_SAME_POINT_M = 1.0
_ESCAPE_RADIUS_M = 400.0
_PATH_CACHE = 4096


def on_ground(p: Vec3) -> bool:
    """True if ``p`` is at ground level."""
    return p.z <= GROUND_EPS_M


class Navigator:
    """Path planning with pads, task-point resolution and escape hops.

    Args:
        planner: Planner whose grid is the current airspace snapshot.
        uav_index: UAV id -> position in fleet order (selects the pad).
        pad_spacing_m: Distance between neighbouring pads.
        max_pads: Pads searched per station.
    """

    def __init__(
        self,
        planner: PathPlanner,
        uav_index: Mapping[str, int],
        pad_spacing_m: float = 25.0,
        max_pads: int = 24,
    ) -> None:
        self.planner = planner
        self.uav_index = dict(uav_index)
        self.pad_spacing_m = pad_spacing_m
        self.max_pads = max_pads
        self._pads: dict[tuple[str, Vec3], tuple[Vec3, ...]] = {}
        self._paths: OrderedDict[tuple[object, ...], Path | None] = OrderedDict()
        self._paths_key: tuple[str, int] | None = None
        self._repairers: OrderedDict[str, PathPlanner] = OrderedDict()
        self.repair_calls = 0

    @property
    def grid(self) -> VoxelGrid:
        """Current planning grid (shared with the planner and the Cost Oracle)."""
        return self.planner.grid

    # --- points -----------------------------------------------------------------------

    def pads(self, station: ChargingStation) -> tuple[Vec3, ...]:
        """All landing pads of ``station`` (the station point if none is clear)."""
        key = (station.id, station.pos)
        pads = self._pads.get(key)
        if pads is None:
            pads = self._find_pads(station.pos)
            self._pads[key] = pads
        return pads or (station.pos,)

    def pad(self, uav_id: str, station: ChargingStation) -> Vec3:
        """Landing pad of ``uav_id`` at ``station`` (the station point if none is clear)."""
        pads = self.pads(station)
        return pads[self.uav_index.get(uav_id, 0) % len(pads)]

    def _find_pads(self, c: Vec3) -> tuple[Vec3, ...]:
        out: list[Vec3] = []
        if self._connectable(c):
            out.append(c)
        k = 1
        while len(out) < self.max_pads and k * self.pad_spacing_m <= 10 * self.pad_spacing_m:
            d = k * self.pad_spacing_m
            for dx, dy in ((d, 0.0), (-d, 0.0), (0.0, d), (0.0, -d)):
                p = Vec3(c.x + dx, c.y + dy, c.z)
                if self._connectable(p):
                    out.append(p)
            k += 1
        return tuple(out[: self.max_pads])

    def _connectable(self, p: Vec3) -> bool:
        g = self.grid
        try:
            g.connect(p, *g.level_range(None, None))
        except NoPathError:
            return False
        return True

    def air_point(self, p: Vec3) -> Vec3 | None:
        """Hover point at or above ``p`` (same x, y) in a free voxel, or ``None``."""
        g = self.grid
        if not g.map.in_bounds(p.x, p.y):
            return None
        lo = g.level_of(max(p.z, float(g.z_levels[0])))
        for lv in range(lo, g.nz):
            q = Vec3(p.x, p.y, float(g.z_levels[lv]))
            if g.is_free(g.voxel_at(q)):
                return q
        return None

    def task_point(self, p: Vec3) -> Vec3 | None:
        """``p`` if the grid can be entered from it, else the hover point above it."""
        if self._connectable(p):
            return p
        return self.air_point(p)

    def nearest_free(self, p: Vec3, radius_m: float = _ESCAPE_RADIUS_M) -> Vec3 | None:
        """Centre of the nearest free voxel within ``radius_m`` (3D), or ``None``."""
        g = self.grid
        r = g.res_xy
        ix, iy = math.floor(p.x / r), math.floor(p.y / r)
        n = math.ceil(radius_m / r)
        y0, y1 = max(iy - n, 0), min(iy + n + 1, g.ny)
        x0, x1 = max(ix - n, 0), min(ix + n + 1, g.nx)
        if y0 >= y1 or x0 >= x1:
            return None
        free = ~g.blocked3[:, y0:y1, x0:x1]
        if not free.any():
            return None
        zz, yy, xx = np.nonzero(free)
        cx = (xx + x0 + 0.5) * r
        cy = (yy + y0 + 0.5) * r
        cz = g.z_levels[zz]
        d2 = (cx - p.x) ** 2 + (cy - p.y) ** 2 + (cz - p.z) ** 2
        k = int(np.argmin(d2))
        if d2[k] > radius_m**2:
            return None
        return Vec3(float(cx[k]), float(cy[k]), float(cz[k]))

    def landing_point(
        self, p: Vec3, unsafe: Callable[[Vec3], bool], radius_m: float = 300.0
    ) -> Vec3 | None:
        """Nearest open ground point (street or park) within ``radius_m`` for an emergency
        landing, with a clear vertical column; ``unsafe`` rejects points (hazards, water)."""
        g = self.grid
        r = g.res_xy
        n = math.ceil(radius_m / r)
        ix0, iy0 = math.floor(p.x / r), math.floor(p.y / r)
        cands: list[tuple[float, int, int]] = []
        for iy in range(max(iy0 - n, 0), min(iy0 + n + 1, g.ny)):
            for ix in range(max(ix0 - n, 0), min(ix0 + n + 1, g.nx)):
                cx, cy = (ix + 0.5) * r, (iy + 0.5) * r
                d2 = (cx - p.x) ** 2 + (cy - p.y) ** 2
                if d2 <= radius_m**2 and g.map.heights[iy, ix] <= 0:
                    cands.append((d2, iy, ix))
        for _, iy, ix in sorted(cands):
            q = Vec3((ix + 0.5) * r, (iy + 0.5) * r, 0.0)
            if not unsafe(q) and self._connectable(q):
                return q
        return None

    # --- planning ---------------------------------------------------------------------

    def plan(
        self, a: Vec3, b: Vec3, spec: UAVSpec, t: float = 0.0, payload_kg: float = 0.0
    ) -> Path | None:
        """Collision-free path ``a -> b``, or ``None`` if there is none.

        Points closer than 1 m give a two-point path. If ``a`` cannot enter the grid, the
        path starts with a straight hop to the nearest free voxel centre.
        """
        gk = self.grid.key
        if gk != self._paths_key:
            self._paths.clear()
            self._paths_key = gk
        key = (a, b, spec.cls, round(payload_kg, 3))
        if key in self._paths:
            self._paths.move_to_end(key)
            return self._paths[key]
        path = self._plan(a, b, spec, t, payload_kg)
        self._paths[key] = path
        if len(self._paths) > _PATH_CACHE:
            self._paths.popitem(last=False)
        return path

    def repair(
        self, uav_id: str, a: Vec3, b: Vec3, spec: UAVSpec, t: float = 0.0, payload_kg: float = 0.0
    ) -> Path | None:
        """Re-plan a blocked leg ``a -> b`` of ``uav_id`` with the repair planner.

        Each UAV keeps its own repair search (``routing.repair_planner``; D* Lite repairs
        its search tree when only the hazards changed and the goal is the same). At most
        ``routing.repair_searches`` are kept. A failed repair falls back to ``plan``.
        """
        if dist3(a, b) < _SAME_POINT_M:
            return self.plan(a, b, spec, t, payload_kg)
        rp = self._repairers.pop(uav_id, None)
        cfg = self.planner.cfg
        if rp is None:
            rp = make_planner(cfg.repair_planner, self.grid, self.planner.model, cfg)
        else:
            rp.set_grid(self.grid)
        self._repairers[uav_id] = rp
        while len(self._repairers) > cfg.repair_searches:
            self._repairers.popitem(last=False)
        self.repair_calls += 1
        try:
            return rp.plan(a, b, spec, t, PlanConstraints(payload_kg=payload_kg))
        except NoPathError:
            return self.plan(a, b, spec, t, payload_kg)

    def _plan(self, a: Vec3, b: Vec3, spec: UAVSpec, t: float, payload_kg: float) -> Path | None:
        c = PlanConstraints(payload_kg=payload_kg)
        if dist3(a, b) < _SAME_POINT_M:
            return self.planner.evaluate([a, b], spec, payload_kg, t)
        try:
            return self.planner.plan(a, b, spec, t, c)
        except NoPathError:
            pass
        e = self.nearest_free(a)
        if e is None or not self.grid.map.segment_clear(a, e):
            return None
        try:
            rest = self.planner.plan(e, b, spec, t, c)
        except NoPathError:
            return None
        return self.planner.evaluate([a, *rest.waypoints], spec, payload_kg, t)
