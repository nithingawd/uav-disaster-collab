"""``Deconfliction``: 4D reservations by cell, altitude and time slot (PRD 9.4).

A ``TimedPath`` is a polyline with an arrival time at each waypoint, and the UAV moves
linearly between waypoints.

- **Candidate pairs.** ``ReservationTable`` books the 3D cells (of ``cell_m``, at least
  ``min_separation_m``) that each path sweeps in each time slot. Two paths that share a cell
  in a slot, or touch neighbouring cells or slots, are candidates.
- **Exact check.** For a candidate pair, the table computes the exact minimum distance over
  the time they overlap. Relative motion is linear between merged breakpoints, so each
  sub-interval has a closed form. A conflict is any approach closer than
  ``min_separation_m``.

``Deconflictor`` resolves requests in priority order: the higher priority keeps its slot.
A lower-priority UAV in conflict first tries the other altitude bands, nearest first,
replanned within that band. If none is clear, it holds at its start for
``wait_step_s, 2 * wait_step_s, ...`` up to ``max_wait_s``. A request that still conflicts
is booked anyway and returned as ``unresolved``, with its conflicts.
"""

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Literal

from uavsim.core.config import RoutingConfig
from uavsim.core.errors import NoPathError
from uavsim.core.types import UAVSpec, Vec3
from uavsim.routing.base import Path, PathPlanner, PlanConstraints

Action = Literal["none", "altitude", "wait", "unresolved"]


@dataclass(frozen=True)
class TimedPath:
    """Waypoints with absolute arrival times (non-decreasing)."""

    uav_id: str
    priority: int
    waypoints: tuple[Vec3, ...]
    times: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.waypoints) != len(self.times) or not self.waypoints:
            raise ValueError("waypoints and times must be non-empty and of equal length")
        if any(b < a - 1e-9 for a, b in pairwise(self.times)):
            raise ValueError("times must be non-decreasing")

    @classmethod
    def from_path(cls, uav_id: str, priority: int, path: Path, t0: float) -> "TimedPath":
        """Timed version of a planned path departing at ``t0``."""
        times = [t0]
        for dt in path.segment_times:
            times.append(times[-1] + dt)
        return cls(uav_id, priority, path.waypoints, tuple(times))

    @property
    def t_start(self) -> float:
        """Departure time."""
        return self.times[0]

    @property
    def t_end(self) -> float:
        """Arrival time."""
        return self.times[-1]

    def position_at(self, t: float) -> Vec3 | None:
        """Position at ``t`` (``None`` outside ``[t_start, t_end]``)."""
        if t < self.t_start - 1e-9 or t > self.t_end + 1e-9:
            return None
        for (a, b), (ta, tb) in zip(pairwise(self.waypoints), pairwise(self.times), strict=True):
            if t <= tb + 1e-9:
                f = 0.0 if tb - ta <= 1e-12 else min(max((t - ta) / (tb - ta), 0.0), 1.0)
                return Vec3(*(a[d] + (b[d] - a[d]) * f for d in range(3)))
        return self.waypoints[-1]

    def delayed(self, delay_s: float) -> "TimedPath":
        """Hold at the start for ``delay_s``, then fly the same path."""
        if delay_s <= 0:
            return self
        wps = (self.waypoints[0], *self.waypoints)
        times = (self.times[0], *(t + delay_s for t in self.times))
        return TimedPath(self.uav_id, self.priority, wps, times)


@dataclass(frozen=True)
class Conflict:
    """Closest approach between two UAVs that breaks the separation minimum."""

    other: str
    t: float
    distance_m: float
    position: Vec3


def min_distance(a: TimedPath, b: TimedPath) -> tuple[float, float]:
    """Exact minimum distance between two timed paths over their common time, and when.

    Returns ``(inf, nan)`` if their time windows do not overlap.
    """
    t0, t1 = max(a.t_start, b.t_start), min(a.t_end, b.t_end)
    if t0 > t1 + 1e-9:
        return math.inf, math.nan
    ts = sorted(
        {t0, t1, *(t for t in a.times if t0 < t < t1), *(t for t in b.times if t0 < t < t1)}
    )
    best, when = math.inf, t0
    for ta, tb in pairwise(ts) if len(ts) > 1 else [(t0, t0)]:
        pa0, pa1 = a.position_at(ta), a.position_at(tb)
        pb0, pb1 = b.position_at(ta), b.position_at(tb)
        assert pa0 and pa1 and pb0 and pb1
        r0 = [pa0[d] - pb0[d] for d in range(3)]
        dr = [(pa1[d] - pb1[d]) - r0[d] for d in range(3)]
        den = sum(x * x for x in dr)
        s = 0.0 if den <= 1e-18 else min(max(-sum(r0[d] * dr[d] for d in range(3)) / den, 0.0), 1.0)
        d = math.sqrt(sum((r0[i] + s * dr[i]) ** 2 for i in range(3)))
        if d < best:
            best, when = d, ta + s * (tb - ta)
    return best, when


class ReservationTable:
    """Time-indexed booking of 3D cells.

    Args:
        min_separation_m: Separation minimum (``routing.min_separation_m``).
        slot_s: Time-slot length (``routing.deconfliction.slot_s``).
        cell_m: Cell edge length; at least ``min_separation_m``.
    """

    def __init__(
        self, min_separation_m: float, slot_s: float = 2.0, cell_m: float | None = None
    ) -> None:
        self.min_sep = min_separation_m
        self.slot_s = slot_s
        self.cell_m = max(cell_m or 0.0, min_separation_m, 1e-6)
        self._cells: dict[tuple[int, int, int, int], set[str]] = defaultdict(set)
        self._paths: dict[str, TimedPath] = {}
        self._keys: dict[str, list[tuple[int, int, int, int]]] = {}

    def __contains__(self, uav_id: str) -> bool:
        return uav_id in self._paths

    def paths(self) -> dict[str, TimedPath]:
        """Booked paths by UAV."""
        return dict(self._paths)

    def _swept(self, tp: TimedPath) -> set[tuple[int, int, int, int]]:
        """``(slot, cx, cy, cz)`` keys of the cells the path occupies in each slot."""
        keys: set[tuple[int, int, int, int]] = set()
        c = self.cell_m
        k0 = math.floor(tp.t_start / self.slot_s)
        k1 = math.floor(tp.t_end / self.slot_s)
        for k in range(k0, k1 + 1):
            lo, hi = k * self.slot_s, (k + 1) * self.slot_s
            pts = [
                p
                for p in (tp.position_at(max(lo, tp.t_start)), tp.position_at(min(hi, tp.t_end)))
                if p
            ]
            pts += [w for w, t in zip(tp.waypoints, tp.times, strict=True) if lo <= t <= hi]
            xs, ys, zs = zip(*pts, strict=True)
            for cx in range(math.floor(min(xs) / c), math.floor(max(xs) / c) + 1):
                for cy in range(math.floor(min(ys) / c), math.floor(max(ys) / c) + 1):
                    for cz in range(math.floor(min(zs) / c), math.floor(max(zs) / c) + 1):
                        keys.add((k, cx, cy, cz))
        return keys

    def reserve(self, tp: TimedPath) -> None:
        """Book ``tp`` (replacing an earlier booking of the same UAV)."""
        self.release(tp.uav_id)
        keys = sorted(self._swept(tp))
        for key in keys:
            self._cells[key].add(tp.uav_id)
        self._paths[tp.uav_id] = tp
        self._keys[tp.uav_id] = keys

    def release(self, uav_id: str) -> None:
        """Remove a UAV's booking (no-op if none)."""
        for key in self._keys.pop(uav_id, []):
            self._cells[key].discard(uav_id)
        self._paths.pop(uav_id, None)

    def conflicts(self, tp: TimedPath) -> list[Conflict]:
        """Booked UAVs that ``tp`` would approach closer than the separation minimum."""
        candidates: set[str] = set()
        for k, cx, cy, cz in self._swept(tp):
            for dk in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for dz in (-1, 0, 1):
                            candidates |= self._cells.get(
                                (k + dk, cx + dx, cy + dy, cz + dz), set()
                            )
        candidates.discard(tp.uav_id)
        out = []
        for other in sorted(candidates):
            d, t = min_distance(tp, self._paths[other])
            if d < self.min_sep - 1e-9:
                pos = tp.position_at(t)
                assert pos is not None
                out.append(Conflict(other, t, d, pos))
        return out


@dataclass(frozen=True)
class DeconflictRequest:
    """One UAV's transit to deconflict."""

    uav_id: str
    priority: int
    start: Vec3
    goal: Vec3
    spec: UAVSpec
    t0: float
    payload_kg: float = 0.0


@dataclass(frozen=True)
class Resolution:
    """Outcome for one request."""

    uav_id: str
    path: TimedPath
    action: Action
    band_m: float | None = None
    delay_s: float = 0.0
    conflicts: tuple[Conflict, ...] = field(default_factory=tuple)


class Deconflictor:
    """Priority-based conflict resolution over a shared ``ReservationTable``.

    Args:
        planner: Planner used for the initial paths and for band changes.
        cfg: ``routing:`` configuration (separation and deconfliction settings).
        bands: Altitude bands a UAV may move to (``world.altitude_bands_m``).
        table: Existing bookings to respect (default: empty).
    """

    def __init__(
        self,
        planner: PathPlanner,
        cfg: RoutingConfig,
        bands: Sequence[float],
        table: ReservationTable | None = None,
    ) -> None:
        self.planner = planner
        self.cfg = cfg
        self.bands = tuple(bands)
        d = cfg.deconfliction
        self.table = table or ReservationTable(cfg.min_separation_m, d.slot_s)

    def resolve(self, requests: Sequence[DeconflictRequest]) -> list[Resolution]:
        """Plan and book every request, highest priority first (ties by UAV id)."""
        out: list[Resolution] = []
        for req in sorted(requests, key=lambda r: (-r.priority, r.uav_id)):
            out.append(self._resolve_one(req))
        return out

    def _timed(self, req: DeconflictRequest, band: float | None = None) -> TimedPath:
        c = PlanConstraints(payload_kg=req.payload_kg, z_min=band, z_max=band)
        path = self.planner.plan(req.start, req.goal, req.spec, req.t0, c)
        return TimedPath.from_path(req.uav_id, req.priority, path, req.t0)

    def _resolve_one(self, req: DeconflictRequest) -> Resolution:
        base = self._timed(req)
        found = self.table.conflicts(base)
        if not found:
            self.table.reserve(base)
            return Resolution(req.uav_id, base, "none")
        cruise = max(p.z for p in base.waypoints)
        for band in sorted(self.bands, key=lambda b: (abs(b - cruise), b)):
            if abs(band - cruise) < 1e-6:
                continue
            try:
                alt = self._timed(req, band)
            except NoPathError:
                continue
            if not self.table.conflicts(alt):
                self.table.reserve(alt)
                return Resolution(req.uav_id, alt, "altitude", band_m=band)
        d = self.cfg.deconfliction
        steps = int(d.max_wait_s // d.wait_step_s)
        for i in range(1, steps + 1):
            delay = i * d.wait_step_s
            held = base.delayed(delay)
            if not self.table.conflicts(held):
                self.table.reserve(held)
                return Resolution(req.uav_id, held, "wait", delay_s=delay)
        self.table.reserve(base)
        return Resolution(req.uav_id, base, "unresolved", conflicts=tuple(found))


def separation_ok(paths: Sequence[TimedPath], min_separation_m: float) -> bool:
    """True if every pair of paths keeps ``min_separation_m`` at all common times."""
    for i, a in enumerate(paths):
        for b in paths[i + 1 :]:
            if min_distance(a, b)[0] < min_separation_m - 1e-9:
                return False
    return True
