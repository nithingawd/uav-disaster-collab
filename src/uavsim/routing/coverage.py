"""``CoveragePlanner``: boustrophedon (lawnmower) coverage for SURVEY / SAR (PRD 9.4, 10.7).

1. **Regions.** The target region is the task polygon minus obstacles: buffered hazards,
   plus anything blocked at the sweep altitude (from ``VoxelGrid.blocked_footprint``). The
   flyable region is the polygon grown by half a swath, minus the same obstacles, so a lane
   may run past a slanted edge to finish its swath but never enters an obstacle.
2. **Sweep angle.** Candidates are every polygon edge direction plus a 15-degree fan. The
   planner keeps the angle with the fewest lane pieces (turns), then the shortest total lane
   length.
3. **Lanes.** Lanes are spaced at ``footprint * (1 - overlap)`` or less, the outer two inset
   by half a swath. Each lane runs over the x-extent of its swath strip within the target
   region, clipped to the flyable region.
4. **Cells.** Lane pieces on consecutive offsets that overlap one-to-one form a boustrophedon
   cell. Splits and merges around obstacles start new cells.
5. **Route.** Each cell is flown as a zigzag. The planner orders cells greedily by the
   nearest entry and joins them with straight transits, or with ``connector`` when a
   transit would cross an obstacle.
6. **k-way split.** The single route is cut at points where each UAV's share of length is
   in proportion to ``1 / energy_per_m``, so every part costs the same energy. Each UAV
   flies one contiguous piece of the lawnmower pattern.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

import shapely
from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.geometry.base import BaseGeometry

from uavsim.core.config import CoverageConfig
from uavsim.core.geometry import dist3, path_length
from uavsim.core.types import TaskType, UAVSpec, Vec3
from uavsim.energy.battery import BatteryModel
from uavsim.energy.models import EnergyModel

Connector = Callable[[Vec3, Vec3], Sequence[Vec3]]
"""Collision-free route between two points (e.g. a ``PathPlanner`` wrapper)."""

_EPS = 1e-6


@dataclass(frozen=True)
class CoverageRoute:
    """One UAV's coverage route at a fixed altitude.

    ``sweep_m`` is the length of the sensing lanes; ``waypoints`` also include transits.
    """

    waypoints: tuple[Vec3, ...]
    lanes: tuple[tuple[Vec3, Vec3], ...]
    sweep_m: float

    @property
    def length_m(self) -> float:
        """Total flown length."""
        return path_length(self.waypoints)


@dataclass(frozen=True)
class CoveragePlan:
    """Result of ``CoveragePlanner.plan``."""

    routes: tuple[CoverageRoute, ...]
    angle_rad: float
    spacing_m: float
    footprint_m: float
    altitude_m: float
    target: BaseGeometry = field(repr=False)

    def covered(self) -> BaseGeometry:
        """Area seen by the lanes (each lane buffered by half a swath, flat ends)."""
        lines = [LineString([(a.x, a.y), (b.x, b.y)]) for r in self.routes for a, b in r.lanes]
        if not lines:
            return Polygon()
        return shapely.union_all(
            [ln.buffer(self.footprint_m / 2, cap_style="flat") for ln in lines if ln.length > 0]
        )

    def coverage_fraction(self) -> float:
        """Share of the target region's area that the lanes see (1.0 for an empty target)."""
        area = self.target.area
        if area <= 0:
            return 1.0
        return float(self.covered().intersection(self.target).area / area)


def coverage_params(
    task_type: TaskType, spec: UAVSpec, cfg: CoverageConfig
) -> tuple[float, float, float]:
    """``(altitude_m, speed_mps, footprint_m)`` for a SURVEY or SAR task (PRD 10.7).

    ``spec.sensor_footprint_m`` is the swath at the survey altitude. The swath scales with
    altitude (a fixed field of view), so SAR's lower altitude gives a narrower swath.
    """
    if task_type == TaskType.SAR:
        alt, speed = cfg.sar_altitude_m, cfg.sar_speed_mps
    else:
        alt = cfg.survey_altitude_m
        speed = cfg.survey_speed_mps or spec.cruise_speed
    footprint = spec.sensor_footprint_m * alt / cfg.survey_altitude_m
    return alt, min(speed, spec.max_speed), footprint


def sweep_energy_per_m(
    model: EnergyModel, spec: UAVSpec, speed_mps: float, payload_kg: float = 0.0
) -> float:
    """Still-air energy (Wh) per metre of sweep at ``speed_mps``."""
    battery = BatteryModel.from_spec(spec)
    p = model.power(spec, speed_mps, 0.0, payload_kg, hover=False)
    return battery.draw_wh(p, 1.0) / speed_mps


class CoveragePlanner:
    """Boustrophedon coverage with sweep-angle optimisation and k-way balanced splitting.

    Args:
        overlap: Fraction of the swath shared by neighbouring lanes (``coverage.overlap``).
        angle_step_deg: Spacing of the candidate angle fan (edge directions are always tried).
    """

    def __init__(self, overlap: float = 0.2, angle_step_deg: float = 15.0) -> None:
        if not 0 <= overlap < 1:
            raise ValueError(f"overlap must be in [0, 1), got {overlap}")
        self.overlap = overlap
        self.angle_step_deg = angle_step_deg

    def plan(
        self,
        polygon: Polygon,
        footprint_m: float,
        altitude_m: float,
        k: int = 1,
        obstacles: BaseGeometry | None = None,
        energy_per_m: Sequence[float] | None = None,
        start: Vec3 | None = None,
        connector: Connector | None = None,
    ) -> CoveragePlan:
        """Cover ``polygon`` with ``k`` routes at ``altitude_m``.

        Args:
            polygon: Area to cover.
            footprint_m: Sensor swath width.
            altitude_m: Sweep altitude (all waypoints).
            k: Number of UAVs sharing the area.
            obstacles: Geometry that must not be flown over (buffered hazards, buildings).
            energy_per_m: Per-UAV sweep energy per metre (default: equal).
            start: Where the route should begin (default: the first cell's first lane).
            connector: Router used when a straight transit would cross ``obstacles``.
        """
        if footprint_m <= 0:
            raise ValueError(f"footprint must be > 0, got {footprint_m}")
        if k < 1:
            raise ValueError(f"k must be >= 1, got {k}")
        weights = list(energy_per_m) if energy_per_m is not None else [1.0] * k
        if len(weights) != k or any(w <= 0 for w in weights):
            raise ValueError("energy_per_m needs k positive values")
        obs = obstacles if obstacles is not None and not obstacles.is_empty else None
        target = polygon if obs is None else polygon.difference(obs)
        spacing = footprint_m * (1.0 - self.overlap)
        if target.is_empty or target.area <= _EPS:
            empty = tuple(CoverageRoute((), (), 0.0) for _ in range(k))
            return CoveragePlan(empty, 0.0, spacing, footprint_m, altitude_m, target)
        flyable: BaseGeometry = polygon.buffer(footprint_m / 2)
        if obs is not None:
            flyable = flyable.difference(obs)

        best: tuple[tuple[int, float], float, list[list[tuple[float, float, float]]]] | None = None
        for theta in self._candidate_angles(polygon):
            cells = self._cells(polygon, target, flyable, theta, footprint_m, spacing)
            n_pieces = sum(len(c) for c in cells)
            length = sum(x1 - x0 for c in cells for (_, x0, x1) in c)
            score = (n_pieces, round(length, 6))
            if best is None or score < best[0]:
                best = (score, theta, cells)
        assert best is not None
        _, theta, cells = best
        origin = polygon.centroid
        lanes = self._route_lanes(cells, theta, (origin.x, origin.y), altitude_m, start)
        route = self._connect(lanes, obs, connector)
        routes = self._split(route, lanes, weights)
        return CoveragePlan(tuple(routes), theta, spacing, footprint_m, altitude_m, target)

    # --- geometry -------------------------------------------------------------------

    def _candidate_angles(self, polygon: Polygon) -> list[float]:
        angles = {
            round(i * self.angle_step_deg, 9) % 180.0 for i in range(int(180 / self.angle_step_deg))
        }
        coords = list(polygon.exterior.coords)
        for (x0, y0), (x1, y1) in pairwise(coords):
            if math.hypot(x1 - x0, y1 - y0) > _EPS:
                angles.add(round(math.degrees(math.atan2(y1 - y0, x1 - x0)) % 180.0, 9))
        return sorted(math.radians(a) for a in angles)

    @staticmethod
    def _cells(
        polygon: Polygon,
        target: BaseGeometry,
        flyable: BaseGeometry,
        theta: float,
        w: float,
        spacing: float,
    ) -> list[list[tuple[float, float, float]]]:
        """Boustrophedon cells in the frame rotated by ``-theta``: lists of ``(y, x0, x1)``."""
        origin = polygon.centroid  # same pivot as ``_route_lanes``
        rot_t = affinity.rotate(target, -theta, origin=origin, use_radians=True)
        rot_f = affinity.rotate(flyable, -theta, origin=origin, use_radians=True)
        x_min, y_min, x_max, y_max = rot_t.bounds
        height = y_max - y_min
        if height <= w:
            offsets = [(y_min + y_max) / 2]
        else:
            n = math.ceil((height - w) / spacing - 1e-9) + 1
            step = (height - w) / (n - 1)
            offsets = [y_min + w / 2 + i * step for i in range(n)]
        rows: list[list[tuple[float, float]]] = []
        for y in offsets:
            strip = box(x_min - 1, y - w / 2, x_max + 1, y + w / 2).intersection(rot_t)
            pieces: list[tuple[float, float]] = []
            for comp in _polygons(strip):
                cx0, _, cx1, _ = comp.bounds
                line = LineString([(cx0, y), (cx1, y)]).intersection(rot_f)
                for seg in _lines(line):
                    sx0, _, sx1, _ = seg.bounds
                    if sx1 - sx0 > _EPS:
                        pieces.append((sx0, sx1))
            rows.append(sorted(_merge(pieces)))
        # Group pieces into cells: continue a cell while the overlap is one-to-one.
        cells: list[list[tuple[float, float, float]]] = []
        open_cells: list[tuple[int, tuple[float, float]]] = []  # (cell index, last piece)
        for y, pieces in zip(offsets, rows, strict=True):
            nxt: list[tuple[int, tuple[float, float]]] = []
            for piece in pieces:
                over = [oc for oc in open_cells if _overlaps(oc[1], piece)]
                if len(over) == 1 and sum(_overlaps(over[0][1], p) for p in pieces) == 1:
                    ci = over[0][0]
                else:
                    ci = len(cells)
                    cells.append([])
                cells[ci].append((y, piece[0], piece[1]))
                nxt.append((ci, piece))
            open_cells = nxt
        return cells

    @staticmethod
    def _route_lanes(
        cells: list[list[tuple[float, float, float]]],
        theta: float,
        origin: tuple[float, float],
        z: float,
        start: Vec3 | None,
    ) -> list[tuple[Vec3, Vec3]]:
        """Zigzag each cell, ordering cells greedily by nearest entry; world-frame lanes."""
        c, s = math.cos(theta), math.sin(theta)
        ox, oy = origin

        def world(x: float, y: float) -> Vec3:
            dx, dy = x - ox, y - oy
            return Vec3(ox + c * dx - s * dy, oy + s * dx + c * dy, z)

        def variants(cell: list[tuple[float, float, float]]) -> list[list[tuple[Vec3, Vec3]]]:
            out = []
            for order in (cell, cell[::-1]):
                for flip in (False, True):
                    lanes = []
                    for i, (y, x0, x1) in enumerate(order):
                        a, b = world(x0, y), world(x1, y)
                        if (i % 2 == 1) != flip:
                            a, b = b, a
                        lanes.append((a, b))
                    out.append(lanes)
            return out

        remaining = list(range(len(cells)))
        pos = start
        route: list[tuple[Vec3, Vec3]] = []
        while remaining:
            best: tuple[float, int, list[tuple[Vec3, Vec3]]] | None = None
            for ci in remaining:
                for lanes in variants(cells[ci]):
                    d = 0.0 if pos is None else math.dist(pos[:2], lanes[0][0][:2])
                    if best is None or d < best[0]:
                        best = (d, ci, lanes)
            assert best is not None
            _, ci, lanes = best
            route.extend(lanes)
            pos = lanes[-1][1]
            remaining.remove(ci)
        return route

    @staticmethod
    def _connect(
        lanes: list[tuple[Vec3, Vec3]], obstacles: BaseGeometry | None, connector: Connector | None
    ) -> list[Vec3]:
        pts: list[Vec3] = []
        for a, b in lanes:
            if pts and dist3(pts[-1], a) > _EPS:
                hop = LineString([(pts[-1].x, pts[-1].y), (a.x, a.y)])
                if obstacles is not None and connector is not None and hop.intersects(obstacles):
                    pts.extend(list(connector(pts[-1], a))[1:-1])
            if not pts or dist3(pts[-1], a) > _EPS:
                pts.append(a)
            pts.append(b)
        return pts

    @staticmethod
    def _split(
        route: list[Vec3], lanes: list[tuple[Vec3, Vec3]], weights: list[float]
    ) -> list[CoverageRoute]:
        """Cut ``route`` into ``len(weights)`` contiguous parts of equal energy."""
        k = len(weights)
        lane_set = {(a, b) for a, b in lanes}
        total = path_length(route)
        inv = [1.0 / w for w in weights]
        shares = [total * v / sum(inv) for v in inv]
        cuts = [sum(shares[: i + 1]) for i in range(k - 1)]
        parts: list[list[Vec3]] = [[route[0]]] if route else [[]]
        part_lanes: list[list[tuple[Vec3, Vec3]]] = [[]]
        done = 0.0
        ci = 0
        for a, b in pairwise(route):
            seg = dist3(a, b)
            is_lane = (a, b) in lane_set
            seg_start = done
            cur = a
            while ci < len(cuts) and cuts[ci] < seg_start + seg - _EPS:
                f = (cuts[ci] - seg_start) / seg if seg > 0 else 0.0
                p = Vec3(*(a[d] + (b[d] - a[d]) * f for d in range(3)))
                parts[-1].append(p)
                if is_lane:
                    part_lanes[-1].append((cur, p))
                parts.append([p])
                part_lanes.append([])
                cur = p
                ci += 1
            parts[-1].append(b)
            if is_lane:
                part_lanes[-1].append((cur, b))
            done += seg
        while len(parts) < k:
            parts.append([route[-1]] if route else [])
            part_lanes.append([])
        out = []
        for pts, pl in zip(parts, part_lanes, strict=True):
            sweep = sum(dist3(a, b) for a, b in pl)
            out.append(CoverageRoute(tuple(pts), tuple(pl), sweep))
        return out


def _polygons(geom: BaseGeometry) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]


def _lines(geom: BaseGeometry) -> list[LineString]:
    if geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [geom]
    if isinstance(geom, MultiLineString):
        return list(geom.geoms)
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, LineString)]


def _merge(pieces: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for x0, x1 in sorted(pieces):
        if out and x0 <= out[-1][1] + _EPS:
            out[-1] = (out[-1][0], max(out[-1][1], x1))
        else:
            out.append((x0, x1))
    return out


def _overlaps(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return a[0] < b[1] - _EPS and b[0] < a[1] - _EPS
