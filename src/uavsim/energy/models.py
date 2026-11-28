"""Energy-model interface, wind-aware segment integration and the model registry (PRD 9.3).

``EnergyModel.power`` gives the electrical bus power for a flight condition. The base class
turns that into segment energy: it integrates ``P / eta_batt`` along a polyline, using
wind sampled along the path (PRD 8.5, "Energy along a segment").

Kinematics of a leg ``a -> b`` (ADR 0006): a UAV climbs at ``a`` before cruising, and
descends at ``b`` after cruising, at ``spec.climb_rate``. Horizontal flight holds the
commanded airspeed (cruise speed by default) and the ground speed comes from the wind
triangle. If the wind is too strong at cruise speed, the UAV retries at ``max_speed``. If
that also fails, the segment is infeasible (infinite cost). Descent recovers no energy.
"""

import math
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from itertools import pairwise
from typing import NamedTuple, Protocol

import numpy as np

from uavsim.core.errors import ConfigError, EnergyModelError
from uavsim.core.types import EnergyParams, UAVSpec, UAVState, Vec3
from uavsim.energy.battery import BatteryModel

AIR_DENSITY = 1.225  # kg/m^3, ISA sea level (PRD 8.5)
GRAVITY = 9.80665  # m/s^2
_MIN_GROUND_SPEED = 0.5  # m/s; slower than this counts as unable to make headway
_EPS_M = 1e-9

WindFn = Callable[[Vec3, float], Vec3]
"""Horizontal wind (m/s) at a position and time. ``WindField`` adapts via ``wind_fn``."""


class SegmentCost(NamedTuple):
    """Energy drawn from the battery (Wh, cell side) and flight time (s)."""

    energy_wh: float
    time_s: float

    @property
    def feasible(self) -> bool:
        """False when the leg cannot be flown (e.g. headwind above max airspeed)."""
        return math.isfinite(self.energy_wh) and math.isfinite(self.time_s)


INFEASIBLE = SegmentCost(math.inf, math.inf)


def require_params(spec: UAVSpec) -> EnergyParams:
    """``spec.energy_params``, or ``EnergyModelError`` naming the class."""
    if spec.energy_params is None:
        raise EnergyModelError(
            f"UAV class {spec.cls} has no energy_params; add them to uav_specs.yaml"
        )
    return spec.energy_params


def total_mass_kg(spec: UAVSpec, payload_kg: float) -> float:
    """Take-off mass with ``payload_kg`` aboard."""
    if payload_kg < 0:
        raise ValueError(f"payload must be >= 0, got {payload_kg}")
    return spec.mass_empty_kg + payload_kg


def ground_speed(airspeed: float, heading: tuple[float, float], wind: Vec3) -> float | None:
    """Ground speed along unit ``heading`` at ``airspeed`` in ``wind`` (wind triangle).

    Returns ``None`` when the crosswind exceeds the airspeed or the ground speed is below
    ``_MIN_GROUND_SPEED``.
    """
    hx, hy = heading
    along = wind.x * hx + wind.y * hy
    cross = -wind.x * hy + wind.y * hx
    disc = airspeed * airspeed - cross * cross
    if disc < 0:
        return None
    vg = along + math.sqrt(disc)
    return vg if vg >= _MIN_GROUND_SPEED else None


class EnergyModel(ABC):
    """Strategy interface for UAV power and energy (PRD 9.3).

    Args:
        rho: Air density (kg/m^3).
        max_subsegment_m: Longest piece of a leg over which wind is taken as constant.
        hold_chunk_s: Longest interval of a hover or loiter over which wind is constant.
    """

    name: str = "abstract"

    def __init__(
        self,
        rho: float = AIR_DENSITY,
        max_subsegment_m: float = 100.0,
        hold_chunk_s: float = 60.0,
    ) -> None:
        if rho <= 0 or max_subsegment_m <= 0 or hold_chunk_s <= 0:
            raise ValueError("rho, max_subsegment_m and hold_chunk_s must be > 0")
        self.rho = rho
        self.max_subsegment_m = max_subsegment_m
        self.hold_chunk_s = hold_chunk_s

    @abstractmethod
    def power(
        self,
        spec: UAVSpec,
        airspeed: float,
        climb_rate: float = 0.0,
        payload_kg: float = 0.0,
        hover: bool = False,
    ) -> float:
        """Electrical bus power (W) at ``airspeed`` (m/s) and ``climb_rate`` (m/s, > 0 up).

        ``hover`` requests rotor-borne flight; rotary-wing models ignore it, and the VTOL
        model uses its lift rotors.
        """

    # ----------------------------------------------------------------------------------
    # Integration
    # ----------------------------------------------------------------------------------

    def segment_energy(
        self, uav: UAVState, path: Sequence[Vec3], wind: WindFn | None = None, t0: float = 0.0
    ) -> SegmentCost:
        """Energy and time to fly ``path`` (first point = start) with ``uav``'s payload."""
        return self.path_cost(uav.spec, uav.payload_kg, path, wind, t0)

    def path_cost(
        self,
        spec: UAVSpec,
        payload_kg: float,
        path: Sequence[Vec3],
        wind: WindFn | None = None,
        t0: float = 0.0,
        airspeed: float | None = None,
    ) -> SegmentCost:
        """Energy and time along polyline ``path`` at ``airspeed`` (default cruise)."""
        battery = BatteryModel.from_spec(spec)
        va = spec.cruise_speed if airspeed is None else airspeed
        energy, t = 0.0, t0
        for a, b in pairwise(path):
            # Climb at a, cruise at the higher altitude, descend at b.
            zc = max(a.z, b.z)
            top_a, top_b = Vec3(a.x, a.y, zc), Vec3(b.x, b.y, zc)
            e1, dt1 = self._vertical(spec, payload_kg, battery, a, zc, wind, t)
            e2, dt2 = self._horizontal(spec, payload_kg, battery, top_a, top_b, va, wind, t + dt1)
            if not math.isfinite(e2):
                return INFEASIBLE
            e3, dt3 = self._vertical(spec, payload_kg, battery, top_b, b.z, wind, t + dt1 + dt2)
            energy += e1 + e2 + e3
            t += dt1 + dt2 + dt3
        return SegmentCost(energy, t - t0)

    def hold_cost(
        self,
        spec: UAVSpec,
        payload_kg: float,
        pos: Vec3,
        duration_s: float,
        wind: WindFn | None = None,
        t0: float = 0.0,
        airspeed: float = 0.0,
    ) -> SegmentCost:
        """Energy to hover (``airspeed == 0``) or fly at ``airspeed`` near ``pos``.

        Hovering in wind means flying at airspeed ``|wind|`` in rotor-borne mode.
        """
        if duration_s <= 0:
            return SegmentCost(0.0, 0.0)
        battery = BatteryModel.from_spec(spec)
        energy, done = 0.0, 0.0
        while done < duration_s - 1e-12:
            dt = min(self.hold_chunk_s, duration_s - done)
            if airspeed > 0:
                p = self.power(spec, airspeed, 0.0, payload_kg, hover=False)
            else:
                w = wind(pos, t0 + done) if wind else Vec3(0.0, 0.0, 0.0)
                p = self.power(spec, math.hypot(w.x, w.y), 0.0, payload_kg, hover=True)
            energy += battery.draw_wh(p, dt)
            done += dt
        return SegmentCost(energy, duration_s)

    def _horizontal(
        self,
        spec: UAVSpec,
        payload_kg: float,
        battery: BatteryModel,
        a: Vec3,
        b: Vec3,
        airspeed: float,
        wind: WindFn | None,
        t: float,
    ) -> tuple[float, float]:
        dx, dy = b.x - a.x, b.y - a.y
        dist = math.hypot(dx, dy)
        if dist < _EPS_M:
            return 0.0, 0.0
        heading = (dx / dist, dy / dist)
        n = max(1, math.ceil(dist / self.max_subsegment_m))
        piece = dist / n
        energy, t_start = 0.0, t
        for i in range(n):
            f = (i + 0.5) / n
            mid = Vec3(a.x + f * dx, a.y + f * dy, a.z)
            w = wind(mid, t) if wind else Vec3(0.0, 0.0, 0.0)
            va = airspeed
            vg = ground_speed(va, heading, w)
            if vg is None and spec.max_speed > va:
                va = spec.max_speed
                vg = ground_speed(va, heading, w)
            if vg is None:
                return math.inf, math.inf
            dt = piece / vg
            energy += battery.draw_wh(self.power(spec, va, 0.0, payload_kg, hover=False), dt)
            t += dt
        return energy, t - t_start

    def _vertical(
        self,
        spec: UAVSpec,
        payload_kg: float,
        battery: BatteryModel,
        a: Vec3,
        z_to: float,
        wind: WindFn | None,
        t: float,
    ) -> tuple[float, float]:
        dz = z_to - a.z
        if abs(dz) < _EPS_M:
            return 0.0, 0.0
        dt = abs(dz) / spec.climb_rate
        w = wind(Vec3(a.x, a.y, (a.z + z_to) / 2.0), t) if wind else Vec3(0.0, 0.0, 0.0)
        climb = spec.climb_rate if dz > 0 else 0.0  # descent recovers nothing (PRD 8.5)
        p = self.power(spec, math.hypot(w.x, w.y), climb, payload_kg, hover=True)
        return battery.draw_wh(p, dt), dt


class FleetEnergyModel(EnergyModel):
    """Dispatches each UAV class to the rotary or the fixed-wing VTOL model."""

    def __init__(self, rotary: EnergyModel, fixed_wing: EnergyModel, name: str) -> None:
        super().__init__(rotary.rho, rotary.max_subsegment_m, rotary.hold_chunk_s)
        self.rotary = rotary
        self.fixed_wing = fixed_wing
        self.name = name

    def power(
        self,
        spec: UAVSpec,
        airspeed: float,
        climb_rate: float = 0.0,
        payload_kg: float = 0.0,
        hover: bool = False,
    ) -> float:
        """Power from the model that matches ``spec.is_fixed_wing``."""
        model = self.fixed_wing if spec.is_fixed_wing else self.rotary
        return model.power(spec, airspeed, climb_rate, payload_kg, hover)


# --------------------------------------------------------------------------------------
# Registry (strategy pattern; ``energy.model`` in the config names an entry)
# --------------------------------------------------------------------------------------

EnergyModelFactory = Callable[[], EnergyModel]
_REGISTRY: dict[str, EnergyModelFactory] = {}


def register_energy_model(name: str, factory: EnergyModelFactory) -> None:
    """Register ``factory`` under ``name``; names must be unique."""
    if name in _REGISTRY:
        raise ValueError(f"energy model {name!r} is already registered")
    _REGISTRY[name] = factory


def available_energy_models() -> tuple[str, ...]:
    """Registered model names, sorted."""
    return tuple(sorted(_REGISTRY))


def make_energy_model(name: str) -> EnergyModel:
    """Build the registered model ``name`` (``energy.model`` in the config)."""
    try:
        factory = _REGISTRY[name]
    except KeyError:
        raise ConfigError(
            f"energy.model: unknown model {name!r}; available: {list(available_energy_models())}"
        ) from None
    return factory()


class WindLike(Protocol):
    """Anything with ``wind_at(pos) -> Vec3``, such as ``world.wind.WindField``."""

    def wind_at(self, pos: Vec3) -> Vec3:
        """Wind at ``pos``."""
        ...


def wind_fn(field: WindLike) -> WindFn:
    """Adapt a ``WindField`` (current state, no time argument) to ``WindFn``."""
    return lambda pos, _t: field.wind_at(pos)


# --------------------------------------------------------------------------------------
# Characteristic figures (validation plots, endurance checks)
# --------------------------------------------------------------------------------------


def hover_endurance_s(
    model: EnergyModel, spec: UAVSpec, payload_kg: float = 0.0, usable_fraction: float = 0.9
) -> float:
    """Seconds of still-air hover on a full pack's usable energy (no reserve)."""
    battery = BatteryModel.from_spec(spec, usable_fraction)
    p = model.power(spec, 0.0, 0.0, payload_kg, hover=True)
    return battery.usable_wh / battery.draw_wh(p, 1.0)


def cruise_endurance_s(
    model: EnergyModel,
    spec: UAVSpec,
    payload_kg: float = 0.0,
    airspeed: float | None = None,
    usable_fraction: float = 0.9,
) -> float:
    """Seconds of still-air level flight at ``airspeed`` (default cruise), no reserve."""
    battery = BatteryModel.from_spec(spec, usable_fraction)
    va = spec.cruise_speed if airspeed is None else airspeed
    p = model.power(spec, va, 0.0, payload_kg, hover=False)
    return battery.usable_wh / battery.draw_wh(p, 1.0)


def min_power_speed(
    model: EnergyModel,
    spec: UAVSpec,
    payload_kg: float = 0.0,
    hover: bool = False,
    step_mps: float = 0.05,
) -> tuple[float, float]:
    """Airspeed in ``[0, max_speed]`` that minimises level-flight power, and that power."""
    speeds = np.arange(0.0, spec.max_speed + step_mps / 2, step_mps)
    powers = np.array([model.power(spec, float(v), 0.0, payload_kg, hover) for v in speeds])
    i = int(np.argmin(powers))
    return float(speeds[i]), float(powers[i])


class EnduranceRow(NamedTuple):
    """Characteristic figures of one class (still air, full pack, no reserve)."""

    cls: str
    hover_w: float
    cruise_w: float
    min_power_speed_mps: float
    min_power_w: float
    hover_endurance_min: float
    cruise_endurance_min: float


def endurance_table(
    model: EnergyModel, specs: Sequence[UAVSpec], usable_fraction: float = 0.9
) -> list[EnduranceRow]:
    """``EnduranceRow`` per class. For the VTOL the minimum-power speed is wing-borne."""
    rows = []
    for s in specs:
        v, p = min_power_speed(model, s)
        rows.append(
            EnduranceRow(
                cls=s.cls,
                hover_w=model.power(s, 0.0, hover=True),
                cruise_w=model.power(s, s.cruise_speed),
                min_power_speed_mps=v,
                min_power_w=p,
                hover_endurance_min=hover_endurance_s(model, s, 0.0, usable_fraction) / 60,
                cruise_endurance_min=cruise_endurance_s(model, s, 0.0, None, usable_fraction) / 60,
            )
        )
    return rows
