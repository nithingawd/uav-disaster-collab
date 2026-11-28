"""SAR sensor model (PRD 9.2).

Per-scan detection probability over a collapsed zone::

    P_d = prior * q_sensor * exp(-max(0, alt - alt_ref) / alt_scale) * exp(-speed / speed_scale)

``q_sensor`` is higher for thermal cameras than RGB. Independently, a scan raises a false
alarm with probability ``false_positive_rate``. Either outcome spawns a CRITICAL
``CONFIRM`` task at the scan position (the UAV cannot tell the two apart).
"""

import math
from dataclasses import dataclass

import numpy as np
from shapely.geometry import Polygon

from uavsim.core.geometry import point_in_polygon
from uavsim.core.types import Capability, Task, TaskType, UAVState, Vec3


@dataclass(frozen=True)
class CollapsedZone:
    """Debris area with a prior probability of containing survivors."""

    id: str
    polygon: Polygon
    survivor_prior: float


@dataclass(frozen=True)
class SensorParams:
    """Tunable sensor constants (placeholders until calibrated)."""

    q_thermal: float = 0.9
    q_rgb: float = 0.4
    alt_ref_m: float = 30.0
    alt_scale_m: float = 60.0
    speed_scale_mps: float = 20.0
    false_positive_rate: float = 0.01
    confirm_duration_s: float = 60.0
    confirm_deadline_s: float = 600.0


class SensorModel:
    """Samples detections during SAR scans."""

    def __init__(self, params: SensorParams | None = None) -> None:
        self.params = params or SensorParams()
        self._spawned = 0

    def detection_probability(
        self, altitude_m: float, speed_mps: float, thermal: bool, survivor_prior: float
    ) -> float:
        """Per-scan probability of detecting a survivor."""
        p = self.params
        q = p.q_thermal if thermal else p.q_rgb
        alt_term = math.exp(-max(0.0, altitude_m - p.alt_ref_m) / p.alt_scale_m)
        speed_term = math.exp(-max(0.0, speed_mps) / p.speed_scale_mps)
        return min(1.0, max(0.0, survivor_prior * q * alt_term * speed_term))

    def scan(
        self, uav: UAVState, zone: CollapsedZone, t: float, rng: np.random.Generator
    ) -> Task | None:
        """Scan ``zone`` from ``uav``; return a ``CONFIRM`` task on a (true or false) hit."""
        if not point_in_polygon(uav.pos, zone.polygon):
            return None
        thermal = Capability.CAMERA_THERMAL in uav.spec.capabilities
        speed = math.sqrt(uav.vel.x**2 + uav.vel.y**2 + uav.vel.z**2)
        p_d = self.detection_probability(uav.pos.z, speed, thermal, zone.survivor_prior)
        hit = rng.random() < p_d
        false_alarm = rng.random() < self.params.false_positive_rate
        if not (hit or false_alarm):
            return None
        self._spawned += 1
        return Task(
            id=f"CONF-{zone.id}-{self._spawned:03d}",
            type=TaskType.CONFIRM,
            priority=5,
            location=Vec3(uav.pos.x, uav.pos.y, uav.pos.z),
            geometry=None,
            required_caps=frozenset({Capability.CAMERA_THERMAL}),
            release_time=t,
            soft_deadline=t + self.params.confirm_deadline_s,
            hard_deadline=None,
            duration_est=self.params.confirm_duration_s,
        )
