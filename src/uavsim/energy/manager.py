"""Energy feasibility (PRD 8.4 constraint 4, 10.2) and reserve policies (PRD 9.3).

``EnergyManager.is_feasible`` walks a candidate sequence and tracks time, SoC and payload.
It returns a ``FeasibilityReport`` saying whether the reserve holds:

- on arrival at every step (this catches a UAV that would reach a charger below reserve);
- after every step's action; and
- at the end, after flying to the cheapest online station (the terminal check).

The threshold is ``battery.floor_wh + reserve``. The reserve comes from a pluggable
``ReservePolicy``:

- ``static``: ``reserve_static_frac * capacity``.
- ``dynamic``: ``reserve_safety_factor * E(pos -> nearest online station) +
  reserve_margin_frac * capacity``.

Leg costs come from a ``LegCostFn``. The default flies a straight line using the energy
model and the wind. Phase 3 plugs in the routing-aware Cost Oracle through the same hook.

Charging-stop insertion (PRD 10.4) and the energy policies (``reactive``, ``predictive``,
``queue_aware``) belong to Phase 5. They will build on this module.
"""

import math
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from uavsim.core.config import EnergyConfig
from uavsim.core.errors import ConfigError
from uavsim.core.types import UAVSpec, UAVState, Vec3
from uavsim.energy.battery import BatteryModel
from uavsim.energy.models import INFEASIBLE, EnergyModel, SegmentCost, WindFn
from uavsim.energy.stations import StationScheduler

StepKind = Literal["GOTO", "TASK", "CHARGE", "SWAP"]
FailureReason = Literal[
    "ok",
    "reserve",
    "terminal",
    "deadline",
    "payload",
    "unreachable",
    "station_offline",
    "no_swap",
    "no_station",
]
LegCostFn = Callable[[UAVSpec, float, Vec3, Vec3, float], SegmentCost]
"""``(spec, payload_kg, from, to, t) -> SegmentCost`` for one leg."""

_TOL = 1e-9


@dataclass(frozen=True)
class SequenceStep:
    """One step of a candidate sequence for feasibility checking.

    ``GOTO`` and ``TASK`` need ``location`` (the point flown to). ``CHARGE`` and ``SWAP`` need
    ``target_id`` (a station), whose current position is used. A ``TASK`` hovers for
    ``duration_s`` (``airspeed == 0``) or flies at ``airspeed`` (survey sweeps), then ends at
    ``end_location`` (default ``location``). ``payload_delta_kg`` is added after the task:
    positive for a pickup, negative for a drop.
    """

    kind: StepKind
    location: Vec3 | None = None
    target_id: str | None = None
    end_location: Vec3 | None = None
    duration_s: float = 0.0
    airspeed: float = 0.0
    payload_delta_kg: float = 0.0
    earliest_start: float | None = None
    hard_deadline: float | None = None
    target_soc_frac: float = 1.0

    def __post_init__(self) -> None:
        if self.kind in ("GOTO", "TASK") and self.location is None:
            raise ValueError(f"{self.kind} step needs a location")
        if self.kind in ("CHARGE", "SWAP") and self.target_id is None:
            raise ValueError(f"{self.kind} step needs target_id (a station id)")
        if self.duration_s < 0 or self.airspeed < 0:
            raise ValueError("duration_s and airspeed must be >= 0")
        if not 0 < self.target_soc_frac <= 1:
            raise ValueError(f"target_soc_frac must be in (0, 1], got {self.target_soc_frac}")


@dataclass(frozen=True)
class StepOutcome:
    """Predicted state around one step."""

    index: int
    arrive_t: float
    end_t: float
    soc_arrive_wh: float
    soc_end_wh: float
    min_soc_arrive_wh: float
    min_soc_end_wh: float


@dataclass(frozen=True)
class FeasibilityReport:
    """Result of ``EnergyManager.is_feasible``.

    ``failed_step`` is the index of the offending step, ``len(sequence)`` for the terminal
    check, or ``None`` when feasible. ``min_margin_wh`` is the smallest ``soc - threshold``
    over the checks that ran.
    """

    feasible: bool
    reason: FailureReason
    failed_step: int | None
    steps: tuple[StepOutcome, ...]
    final_t: float
    final_soc_wh: float
    terminal_station: str | None
    min_margin_wh: float


# --------------------------------------------------------------------------------------
# Reserve policies
# --------------------------------------------------------------------------------------


class ReservePolicy(ABC):
    """Energy (Wh above the usable floor) that must remain at a point."""

    name: str = "abstract"
    needs_home_energy: bool = False

    @abstractmethod
    def reserve_wh(self, battery: BatteryModel, home_energy_wh: float) -> float:
        """Reserve for a UAV whose cheapest return to a station costs ``home_energy_wh``."""


class StaticReserve(ReservePolicy):
    """A fixed fraction of capacity (PRD 8.1 default: 20%)."""

    name = "static"

    def __init__(self, frac: float) -> None:
        self.frac = frac

    def reserve_wh(self, battery: BatteryModel, home_energy_wh: float) -> float:
        """``frac * capacity``."""
        return self.frac * battery.capacity_wh


class DynamicReserve(ReservePolicy):
    """Energy to the nearest online station times a safety factor, plus a margin."""

    name = "dynamic"
    needs_home_energy = True

    def __init__(self, safety_factor: float, margin_frac: float) -> None:
        self.safety_factor = safety_factor
        self.margin_frac = margin_frac

    def reserve_wh(self, battery: BatteryModel, home_energy_wh: float) -> float:
        """``safety_factor * home_energy + margin_frac * capacity``."""
        return self.safety_factor * home_energy_wh + self.margin_frac * battery.capacity_wh


RESERVE_POLICIES: dict[str, Callable[[EnergyConfig], ReservePolicy]] = {
    "static": lambda c: StaticReserve(c.reserve_static_frac),
    "dynamic": lambda c: DynamicReserve(c.reserve_safety_factor, c.reserve_margin_frac),
}


def make_reserve_policy(cfg: EnergyConfig) -> ReservePolicy:
    """Build the policy named by ``energy.reserve_policy``."""
    try:
        return RESERVE_POLICIES[cfg.reserve_policy](cfg)
    except KeyError:
        raise ConfigError(
            f"energy.reserve_policy: unknown policy {cfg.reserve_policy!r}; "
            f"available: {sorted(RESERVE_POLICIES)}"
        ) from None


# --------------------------------------------------------------------------------------
# Manager
# --------------------------------------------------------------------------------------


class EnergyManager:
    """Feasibility checks against the reserve, using station state from a scheduler.

    Args:
        model: Energy model (power and segment integration).
        reserve: Reserve policy.
        stations: Station scheduler (positions, online status, queues, inventory).
        usable_fraction: ``energy.usable_fraction``.
        wind: Wind used by the default straight-line leg cost.
        leg_cost: Override for leg costs (the Cost Oracle, from Phase 3).
    """

    def __init__(
        self,
        model: EnergyModel,
        reserve: ReservePolicy,
        stations: StationScheduler,
        usable_fraction: float = 0.9,
        wind: WindFn | None = None,
        leg_cost: LegCostFn | None = None,
    ) -> None:
        self.model = model
        self.reserve = reserve
        self.stations = stations
        self.usable_fraction = usable_fraction
        self.wind = wind
        self.leg_cost: LegCostFn = leg_cost or self._straight_line
        self._batteries: dict[str, BatteryModel] = {}

    @classmethod
    def from_config(
        cls,
        cfg: EnergyConfig,
        model: EnergyModel,
        stations: StationScheduler,
        wind: WindFn | None = None,
        leg_cost: LegCostFn | None = None,
    ) -> "EnergyManager":
        """Manager with the reserve policy and usable fraction from ``energy:``."""
        return cls(model, make_reserve_policy(cfg), stations, cfg.usable_fraction, wind, leg_cost)

    def with_leg_cost(self, leg_cost: LegCostFn) -> "EnergyManager":
        """A manager sharing this one's model, reserve, stations and wind, with other leg
        costs (e.g. exact, path-planned legs for a plan being built)."""
        return EnergyManager(
            self.model, self.reserve, self.stations, self.usable_fraction, self.wind, leg_cost
        )

    def _straight_line(
        self, spec: UAVSpec, payload_kg: float, a: Vec3, b: Vec3, t: float
    ) -> SegmentCost:
        return self.model.path_cost(spec, payload_kg, (a, b), self.wind, t)

    def battery(self, spec: UAVSpec) -> BatteryModel:
        """Battery model of a class (cached)."""
        bm = self._batteries.get(spec.cls)
        if bm is None:
            bm = BatteryModel.from_spec(spec, self.usable_fraction)
            self._batteries[spec.cls] = bm
        return bm

    def home_cost(
        self, spec: UAVSpec, payload_kg: float, pos: Vec3, t: float
    ) -> tuple[str | None, SegmentCost]:
        """Cheapest (by energy) online station from ``pos``, and the cost to reach it."""
        best: tuple[str | None, SegmentCost] = (None, INFEASIBLE)
        for st in self.stations.online_stations():
            c = self.leg_cost(spec, payload_kg, pos, st.pos, t)
            if c.energy_wh < best[1].energy_wh:
                best = (st.id, c)
        return best

    def min_soc_wh(self, spec: UAVSpec, payload_kg: float, pos: Vec3, t: float) -> float:
        """Lowest SoC allowed at ``pos`` (``inf`` if the dynamic policy finds no station)."""
        bm = self.battery(spec)
        home = 0.0
        if self.reserve.needs_home_energy:
            home = self.home_cost(spec, payload_kg, pos, t)[1].energy_wh
        return bm.floor_wh + self.reserve.reserve_wh(bm, home)

    def is_feasible(
        self, uav: UAVState, sequence: Sequence[SequenceStep], t0: float = 0.0
    ) -> FeasibilityReport:
        """Check PRD 8.4 constraint 4 (plus payload, deadlines, stations) for ``sequence``."""
        spec, bm = uav.spec, self.battery(uav.spec)
        soc, t, pos, payload = uav.soc_wh, t0, uav.pos, uav.payload_kg
        outcomes: list[StepOutcome] = []
        margin = math.inf

        def report(
            reason: FailureReason, idx: int | None, station: str | None = None
        ) -> FeasibilityReport:
            return FeasibilityReport(
                feasible=reason == "ok",
                reason=reason,
                failed_step=idx,
                steps=tuple(outcomes),
                final_t=t,
                final_soc_wh=soc,
                terminal_station=station,
                min_margin_wh=margin,
            )

        if not -_TOL <= payload <= spec.max_payload_kg + _TOL:
            return report("payload", 0)

        for i, step in enumerate(sequence):
            st = None
            if step.kind in ("CHARGE", "SWAP"):
                assert step.target_id is not None
                st = self.stations.station(step.target_id)
                if not st.online:
                    return report("station_offline", i)
                target = st.pos
            else:
                assert step.location is not None
                target = step.location

            leg = self.leg_cost(spec, payload, pos, target, t)
            if not leg.feasible:
                return report("unreachable", i)
            soc -= leg.energy_wh
            t += leg.time_s
            arrive_t, soc_arrive = t, soc
            min_arrive = self.min_soc_wh(spec, payload, target, t)
            margin = min(margin, soc - min_arrive)
            if soc < min_arrive - _TOL:
                return report("reserve", i)

            end = target
            if step.kind == "TASK":
                if step.earliest_start is not None and t < step.earliest_start:
                    wait = self.model.hold_cost(
                        spec, payload, target, step.earliest_start - t, self.wind, t
                    )
                    soc -= wait.energy_wh
                    t = step.earliest_start
                work = self.model.hold_cost(
                    spec, payload, target, step.duration_s, self.wind, t, step.airspeed
                )
                soc -= work.energy_wh
                t += step.duration_s
                payload += step.payload_delta_kg
                end = step.end_location or target
                if not -_TOL <= payload <= spec.max_payload_kg + _TOL:
                    return report("payload", i)
            elif step.kind == "CHARGE":
                assert st is not None
                goal = step.target_soc_frac * bm.capacity_wh
                dur = bm.charge_time_s(soc, goal, st.charge_power_w)
                if dur > 0:
                    start = self.stations.earliest_start(st.id, t, dur)
                    if start is None:
                        return report("station_offline", i)
                    t = start + dur
                    soc = max(soc, goal)
            elif step.kind == "SWAP":
                assert st is not None
                if st.swap_time_s is None:
                    return report("no_swap", i)
                recharge = bm.charge_time_s(soc, bm.capacity_wh, st.charge_power_w)
                start = self.stations.earliest_start(st.id, t, st.swap_time_s, "SWAP", recharge)
                if start is None:
                    return report("no_swap", i)
                t = start + st.swap_time_s
                soc = bm.capacity_wh

            min_end = self.min_soc_wh(spec, payload, end, t)
            margin = min(margin, soc - min_end)
            outcomes.append(StepOutcome(i, arrive_t, t, soc_arrive, soc, min_arrive, min_end))
            if soc < min_end - _TOL:
                return report("reserve", i)
            if step.hard_deadline is not None and t > step.hard_deadline + _TOL:
                return report("deadline", i)
            pos = end

        n = len(sequence)
        home_id, home = self.home_cost(spec, payload, pos, t)
        if home_id is None or not home.feasible:
            return report("no_station", n)
        home_station = self.stations.station(home_id)
        floor_at_home = bm.floor_wh + self.reserve.reserve_wh(bm, 0.0)
        left = soc - home.energy_wh
        margin = min(margin, left - floor_at_home)
        if left < floor_at_home - _TOL:
            return report("terminal", n, home_station.id)
        return report("ok", None, home_station.id)
