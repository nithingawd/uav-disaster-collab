"""``CostOracle``: one source of travel time, energy and risk for every module (PRD 9.5).

``query(uav_id, from, to, t, payload) -> CostEstimate(time_s, energy_wh, risk, path_ref)``.

Two fidelities:

**Fast (PRD 10.1).** Used inside allocation loops.
- Straight-line horizontal distance times a calibrated detour factor.
- Mean wind sampled along the line at the cruise altitude, solved with the wind triangle,
  holding cruise airspeed and falling back to ``max_speed`` like the energy model.
- Climb or descent time and energy.
- Risk exposure along the straight line.

**Exact.** Used for final plans and verification. It plans the path with the configured
planner (smoothing included) and integrates the energy model with the grid's wind. The
path is kept and returned through ``path_ref``.

Results go in an LRU cache keyed by fidelity, class, payload (0.01 kg), and both endpoints
snapped to the voxel lattice. ``set_grid`` clears the cache when the grid's
``(hazard_key, wind_epoch)`` changes. ``as_leg_cost`` adapts the oracle to
``EnergyManager``'s ``leg_cost`` hook.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from uavsim.core.config import CostConfig
from uavsim.core.errors import NoPathError, RoutingError
from uavsim.core.types import UAVSpec, Vec3
from uavsim.cost.cache import LRUCache
from uavsim.cost.calibration import DetourCalibration
from uavsim.energy.battery import BatteryModel
from uavsim.energy.manager import LegCostFn
from uavsim.energy.models import EnergyModel, SegmentCost, ground_speed
from uavsim.routing.base import Path, PathPlanner, PlanConstraints
from uavsim.routing.grid import VoxelGrid

Fidelity = Literal["fast", "exact"]
_WIND_SAMPLES = 5


@dataclass(frozen=True)
class CostEstimate:
    """Predicted cost of one leg. ``path_ref`` names the stored path (exact mode only)."""

    time_s: float
    energy_wh: float
    risk: float
    path_ref: str | None = None
    fidelity: Fidelity = "fast"

    @property
    def feasible(self) -> bool:
        """False when the leg cannot be flown (no path, or wind too strong)."""
        return math.isfinite(self.energy_wh) and math.isfinite(self.time_s)


INFEASIBLE_ESTIMATE = CostEstimate(math.inf, math.inf, math.inf)


class CostOracle:
    """Fast and exact leg costs with caching and calibrated detour factors.

    Args:
        planner: Planner for exact queries; its grid is the oracle's airspace snapshot.
        model: Energy model.
        specs: UAV id -> class spec (for ``query`` by UAV id).
        cfg: ``cost:`` configuration.
        calibrations: Per-class detour calibrations (``cost.default_detour`` otherwise).
    """

    def __init__(
        self,
        planner: PathPlanner,
        model: EnergyModel,
        specs: Mapping[str, UAVSpec],
        cfg: CostConfig,
        calibrations: Mapping[str, DetourCalibration] | None = None,
    ) -> None:
        self.planner = planner
        self.model = model
        self.specs = dict(specs)
        self.cfg = cfg
        self.calibrations: dict[str, DetourCalibration] = dict(calibrations or {})
        self.cache: LRUCache[tuple[object, ...], CostEstimate] = LRUCache(cfg.cache_size)
        self._paths: dict[str, Path] = {}
        self._key = planner.grid.key
        self._rates: dict[tuple[str, float], tuple[float, float, float, float]] = {}

    @property
    def grid(self) -> VoxelGrid:
        """Current airspace snapshot."""
        return self.planner.grid

    def set_grid(self, grid: VoxelGrid) -> None:
        """Switch to a new snapshot; invalidates the cache if hazards or wind changed."""
        self.planner.set_grid(grid)
        if grid.key != self._key:
            self.cache.clear()
            self._paths.clear()
            self._key = grid.key

    def path(self, ref: str) -> Path:
        """The path behind an exact estimate's ``path_ref``."""
        try:
            return self._paths[ref]
        except KeyError:
            raise RoutingError(f"unknown or expired path_ref {ref!r}") from None

    # --- queries ----------------------------------------------------------------------

    def query(
        self,
        uav_id: str,
        a: Vec3,
        b: Vec3,
        t: float = 0.0,
        payload_kg: float = 0.0,
        fidelity: Fidelity | None = None,
    ) -> CostEstimate:
        """Cost for UAV ``uav_id`` to fly ``a -> b`` (``cost.fidelity`` by default)."""
        try:
            spec = self.specs[uav_id]
        except KeyError:
            raise RoutingError(f"unknown UAV {uav_id!r}") from None
        return self.query_spec(spec, a, b, t, payload_kg, fidelity)

    def query_spec(
        self,
        spec: UAVSpec,
        a: Vec3,
        b: Vec3,
        t: float = 0.0,
        payload_kg: float = 0.0,
        fidelity: Fidelity | None = None,
    ) -> CostEstimate:
        """Cost for a UAV class (cached)."""
        fid: Fidelity = fidelity or self.cfg.fidelity
        key = (fid, spec.cls, round(payload_kg, 2), self._snap(a), self._snap(b))
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        est = (
            self._fast(spec, a, b, payload_kg)
            if fid == "fast"
            else self._exact(spec, a, b, t, payload_kg)
        )
        self.cache.put(key, est)
        return est

    def fast(
        self, spec: UAVSpec, a: Vec3, b: Vec3, t: float = 0.0, payload_kg: float = 0.0
    ) -> CostEstimate:
        """Fast estimate (cached)."""
        return self.query_spec(spec, a, b, t, payload_kg, "fast")

    def exact(
        self, spec: UAVSpec, a: Vec3, b: Vec3, t: float = 0.0, payload_kg: float = 0.0
    ) -> CostEstimate:
        """Exact estimate (cached)."""
        return self.query_spec(spec, a, b, t, payload_kg, "exact")

    def as_leg_cost(self, fidelity: Fidelity | None = None) -> LegCostFn:
        """``EnergyManager`` leg-cost hook backed by this oracle."""

        def leg(spec: UAVSpec, payload_kg: float, a: Vec3, b: Vec3, t: float) -> SegmentCost:
            est = self.query_spec(spec, a, b, t, payload_kg, fidelity)
            return SegmentCost(est.energy_wh, est.time_s)

        return leg

    # --- internals --------------------------------------------------------------------

    def _snap(self, p: Vec3) -> tuple[int, int, int]:
        g = self.grid
        return (
            math.floor(p.x / g.res_xy),
            math.floor(p.y / g.res_xy),
            round(p.z / g.res_z),
        )

    def _rate(self, spec: UAVSpec, payload_kg: float) -> tuple[float, float, float, float]:
        """Energy rates (Wh/s): cruise, max speed, climb, descent."""
        key = (spec.cls, round(payload_kg, 3))
        hit = self._rates.get(key)
        if hit is None:
            bm = BatteryModel.from_spec(spec)
            m = self.model
            vmax = max(spec.max_speed, spec.cruise_speed)
            hit = (
                bm.draw_wh(m.power(spec, spec.cruise_speed, 0.0, payload_kg), 1.0),
                bm.draw_wh(m.power(spec, vmax, 0.0, payload_kg), 1.0),
                bm.draw_wh(m.power(spec, 0.0, spec.climb_rate, payload_kg, hover=True), 1.0),
                bm.draw_wh(m.power(spec, 0.0, 0.0, payload_kg, hover=True), 1.0),
            )
            self._rates[key] = hit
        return hit

    def _horizontal(
        self, spec: UAVSpec, a: Vec3, b: Vec3, payload_kg: float, factor: float
    ) -> tuple[float, float, float]:
        """``(time_s, energy_wh, risk)`` of the horizontal part at ``factor`` x distance."""
        dh = math.hypot(b.x - a.x, b.y - a.y)
        if dh <= 1e-9:
            return 0.0, 0.0, 0.0
        g = self.grid
        z = min(max(max(a.z, b.z), float(g.z_levels[0])), float(g.z_levels[-1]))
        wx = wy = risk = 0.0
        for i in range(_WIND_SAMPLES):
            f = (i + 0.5) / _WIND_SAMPLES
            p = Vec3(a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f, z)
            w = g.wind_at(p)
            wx += w.x / _WIND_SAMPLES
            wy += w.y / _WIND_SAMPLES
            risk += g.risk_at(p) / _WIND_SAMPLES
        heading = ((b.x - a.x) / dh, (b.y - a.y) / dh)
        e_cruise, e_max, _, _ = self._rate(spec, payload_kg)
        wind = Vec3(wx, wy, 0.0)
        vg, rate = ground_speed(spec.cruise_speed, heading, wind), e_cruise
        if vg is None and spec.max_speed > spec.cruise_speed:
            vg, rate = ground_speed(spec.max_speed, heading, wind), e_max
        if vg is None:
            return math.inf, math.inf, math.inf
        t = dh * factor / vg
        return t, rate * t, risk * t

    def _vertical(self, spec: UAVSpec, a: Vec3, b: Vec3, payload_kg: float) -> tuple[float, float]:
        dz = b.z - a.z
        t = abs(dz) / spec.climb_rate
        _, _, e_up, e_down = self._rate(spec, payload_kg)
        return t, t * (e_up if dz > 0 else e_down)

    def fast_parts(
        self, spec: UAVSpec, a: Vec3, b: Vec3, payload_kg: float = 0.0
    ) -> tuple[float, float]:
        """``(horizontal energy at factor 1, vertical energy)`` of the fast model (calibration)."""
        _, e_h, _ = self._horizontal(spec, a, b, payload_kg, 1.0)
        _, e_v = self._vertical(spec, a, b, payload_kg)
        return e_h, e_v

    def _fast(self, spec: UAVSpec, a: Vec3, b: Vec3, payload_kg: float) -> CostEstimate:
        cal = self.calibrations.get(spec.cls)
        factor = cal.factor(a, b) if cal is not None else self.cfg.default_detour
        th, eh, risk = self._horizontal(spec, a, b, payload_kg, factor)
        tv, ev = self._vertical(spec, a, b, payload_kg)
        return CostEstimate(th + tv, eh + ev, risk, None, "fast")

    def _exact(self, spec: UAVSpec, a: Vec3, b: Vec3, t: float, payload_kg: float) -> CostEstimate:
        try:
            path = self.planner.plan(a, b, spec, t, PlanConstraints(payload_kg=payload_kg))
        except NoPathError:
            return CostEstimate(math.inf, math.inf, math.inf, None, "exact")
        ref = f"{spec.cls}:{len(self._paths)}:{self._snap(a)}->{self._snap(b)}"
        self._paths[ref] = path
        return CostEstimate(path.time_s, path.energy_wh, path.risk, ref, "exact")
