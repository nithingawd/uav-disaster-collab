"""Dynamic hazards: fire/smoke plumes, flood zones and no-fly zones (PRD 3.2, 9.2).

* Fires are circles that grow at ``growth_mps`` and drift with the local wind scaled by
  ``drift_factor``. Smoke blocks flight at every altitude.
* Floods are polygons that expand outward at ``expansion_mps``. They do not block flight;
  they matter for ground assets (drop points, mobile stations).
* No-fly zones are vertical prisms ``[z_min, z_max]`` active in ``[active_from,
  active_until)``.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from uavsim.core.errors import EventError
from uavsim.core.geometry import (
    buffer_polygon,
    circle,
    point_in_polygon,
    segment_intersects_polygon,
    segment_intersects_prism,
)
from uavsim.core.types import Vec3

HazardKind = Literal["fire", "flood", "nfz"]
WindFn = Callable[[Vec3], Vec3]


@dataclass
class FireHazard:
    """Growing, drifting fire/smoke plume (blocks all altitudes)."""

    id: str
    cx: float
    cy: float
    radius_m: float
    growth_mps: float = 0.0
    drift_factor: float = 0.1
    max_radius_m: float | None = None

    def footprint(self) -> Polygon:
        """Current plume footprint."""
        return circle(self.cx, self.cy, self.radius_m)

    def spread_m(self, dt: float, wind_speed: float) -> float:
        """Upper bound on how far the plume edge moves in ``dt``: growth (stopped at
        ``max_radius_m``) plus wind drift."""
        grow = self.growth_mps * dt
        if self.max_radius_m is not None:
            grow = min(grow, max(0.0, self.max_radius_m - self.radius_m))
        return grow + self.drift_factor * wind_speed * dt

    def step(self, dt: float, wind: Vec3) -> None:
        """Grow and drift by one step."""
        self.radius_m += self.growth_mps * dt
        if self.max_radius_m is not None:
            self.radius_m = min(self.radius_m, self.max_radius_m)
        self.cx += self.drift_factor * wind.x * dt
        self.cy += self.drift_factor * wind.y * dt


@dataclass
class FloodHazard:
    """Flood polygon expanding outward from ``base`` since ``t_ref``."""

    id: str
    base: Polygon
    expansion_mps: float
    t_ref: float = 0.0

    def footprint_at(self, t: float) -> BaseGeometry:
        """Flood extent at time ``t`` (never smaller than ``base``)."""
        grow = self.expansion_mps * max(0.0, t - self.t_ref)
        return buffer_polygon(self.base, grow)


@dataclass
class NoFlyZone:
    """Time-windowed 3D prism."""

    id: str
    footprint: Polygon
    z_min: float = 0.0
    z_max: float = 1e9
    active_from: float = 0.0
    active_until: float | None = None

    def active(self, t: float) -> bool:
        """True if the zone is in force at time ``t``."""
        return self.active_from <= t and (self.active_until is None or t < self.active_until)


class HazardManager:
    """Owns all hazards and answers airspace queries at the current time."""

    def __init__(self) -> None:
        self.t = 0.0
        self.fires: dict[str, FireHazard] = {}
        self.floods: dict[str, FloodHazard] = {}
        self.nfzs: dict[str, NoFlyZone] = {}

    def _check_new(self, hid: str) -> None:
        if hid in self.fires or hid in self.floods or hid in self.nfzs:
            raise EventError(f"hazard id '{hid}' already exists")

    def add_fire(self, fire: FireHazard) -> None:
        """Register a fire plume."""
        self._check_new(fire.id)
        self.fires[fire.id] = fire

    def add_flood(self, flood: FloodHazard) -> None:
        """Register a flood zone."""
        self._check_new(flood.id)
        self.floods[flood.id] = flood

    def add_nfz(self, nfz: NoFlyZone) -> None:
        """Register a no-fly zone."""
        self._check_new(nfz.id)
        self.nfzs[nfz.id] = nfz

    def remove(self, hid: str) -> None:
        """Remove a hazard of any kind."""
        if self.fires.pop(hid, None) or self.floods.pop(hid, None) or self.nfzs.pop(hid, None):
            return
        raise EventError(f"unknown hazard id '{hid}'")

    def update(self, hid: str, changes: dict[str, Any]) -> None:
        """Change parameters of an existing hazard.

        Fires accept ``radius``, ``growth_mps``, ``center``, ``drift_factor``. Floods accept
        ``expansion_mps`` (the current extent becomes the new base, so growth is
        continuous). NFZs accept ``active_until``.
        """
        if hid in self.fires:
            f = self.fires[hid]
            if "radius" in changes:
                f.radius_m = float(changes["radius"])
            if "growth_mps" in changes:
                f.growth_mps = float(changes["growth_mps"])
            if "drift_factor" in changes:
                f.drift_factor = float(changes["drift_factor"])
            if "center" in changes:
                f.cx, f.cy = float(changes["center"][0]), float(changes["center"][1])
        elif hid in self.floods:
            fl = self.floods[hid]
            if "expansion_mps" in changes:
                current = fl.footprint_at(self.t)
                if not isinstance(current, Polygon):
                    current = current.convex_hull
                assert isinstance(current, Polygon)
                fl.base = current
                fl.t_ref = self.t
                fl.expansion_mps = float(changes["expansion_mps"])
        elif hid in self.nfzs:
            if "active_until" in changes:
                v = changes["active_until"]
                self.nfzs[hid].active_until = None if v is None else float(v)
        else:
            raise EventError(f"unknown hazard id '{hid}'")

    def step(self, t: float, dt: float, wind_at: WindFn) -> None:
        """Advance hazards to time ``t`` (``dt`` after the previous step)."""
        for fire in self.fires.values():
            fire.step(dt, wind_at(Vec3(fire.cx, fire.cy, 0.0)))
        self.t = t

    # --- queries ---------------------------------------------------------------------

    def is_blocked(self, p: Vec3, buffer_m: float = 0.0) -> bool:
        """True if ``p`` is inside a fire plume or an active NFZ (grown by ``buffer_m``)."""
        for fire in self.fires.values():
            if (p.x - fire.cx) ** 2 + (p.y - fire.cy) ** 2 <= (fire.radius_m + buffer_m) ** 2:
                return True
        for nfz in self.nfzs.values():
            if (
                nfz.active(self.t)
                and nfz.z_min - buffer_m <= p.z <= nfz.z_max + buffer_m
                and point_in_polygon(p, buffer_polygon(nfz.footprint, buffer_m))
            ):
                return True
        return False

    def segment_blocked(self, a: Vec3, b: Vec3, buffer_m: float = 0.0) -> bool:
        """True if segment ``a -> b`` crosses a fire plume or an active NFZ."""
        for fire in self.fires.values():
            fp = circle(fire.cx, fire.cy, fire.radius_m + buffer_m)
            if segment_intersects_polygon(a, b, fp):
                return True
        for nfz in self.nfzs.values():
            if nfz.active(self.t) and segment_intersects_prism(
                a,
                b,
                buffer_polygon(nfz.footprint, buffer_m),
                nfz.z_min - buffer_m,
                nfz.z_max + buffer_m,
            ):
                return True
        return False

    def is_flooded(self, p: Vec3) -> bool:
        """True if ``p`` (horizontal) lies inside any flood extent."""
        return any(point_in_polygon(p, f.footprint_at(self.t)) for f in self.floods.values())

    def to_record(self) -> dict[str, Any]:
        """Canonical, JSON-serialisable view used by snapshots and hashing."""
        return {
            "fires": [
                {
                    "id": f.id,
                    "center": [f.cx, f.cy],
                    "radius_m": f.radius_m,
                    "growth_mps": f.growth_mps,
                    "drift_factor": f.drift_factor,
                }
                for f in sorted(self.fires.values(), key=lambda h: h.id)
            ],
            "floods": [
                {
                    "id": f.id,
                    "expansion_mps": f.expansion_mps,
                    "t_ref": f.t_ref,
                    "extent_wkt": f.footprint_at(self.t).wkt,
                }
                for f in sorted(self.floods.values(), key=lambda h: h.id)
            ],
            "nfzs": [
                {
                    "id": n.id,
                    "footprint_wkt": n.footprint.wkt,
                    "z": [n.z_min, n.z_max],
                    "active": n.active(self.t),
                }
                for n in sorted(self.nfzs.values(), key=lambda h: h.id)
            ],
        }
