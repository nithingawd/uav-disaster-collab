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

**Energy policies (PRD 9.3, Phase 5)** decide how charging enters a plan
(``energy.policy``):

- ``reactive`` (``ReactiveThreshold``, baseline): no charging stops are planned ahead. A UAV
  whose usable SoC is under ``reactive_threshold_frac`` charges to full before it takes new
  work; otherwise a task that does not fit the battery is rejected.
- ``predictive`` (``PredictiveInsertion``): ``insert_charging_stops`` adds stops where a
  route needs them, assuming no queues (an empty reservation table).
- ``queue_aware`` (``QueueAwareScheduling``): the same search, but waits come from the
  reservation table (committed plans plus this round's tentative bookings).

**Charging-stop insertion (PRD 10.4)** searches stops gap by gap (ADR 0010). For each
allowed gap before the failing step and each of the three online stations nearest to it
(plus the nearest that can swap), it tries a full charge and,
where a pack is in stock, a swap. The candidate that makes the route feasible and finishes
earliest wins; if none does, the one that gets furthest is kept and the search adds
another stop (at most ``max_charge_stops``). With ``partial_charging``, a mid-route charge
at a congested station (a full charge would wait for a slot) is cut to the lowest 1% level
that keeps the route feasible (bisection). Otherwise, and at the end of a route, it
charges to full (PRD 10.4: top up unless the station is congested).
"""

import math
from abc import ABC, abstractmethod
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, replace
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
_STOP_CANDIDATES = 3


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
# Energy policies (PRD 9.3)
# --------------------------------------------------------------------------------------


class EnergyPolicy:
    """How charging enters a plan.

    ``plans_stops``: charging stops may be inserted into routes ahead of need.
    ``uses_queues``: planning reads the reservation table (otherwise it is ignored).
    """

    name: str = "abstract"
    plans_stops: bool = True
    uses_queues: bool = True

    def __init__(self, cfg: EnergyConfig) -> None:
        self.cfg = cfg

    def charge_first(self, battery: BatteryModel, soc_wh: float) -> bool:
        """True if a UAV at ``soc_wh`` must recharge before it takes new work."""
        return False


class ReactiveThreshold(EnergyPolicy):
    """Baseline: charge to full once the usable SoC drops under a threshold."""

    name = "reactive"
    plans_stops = False
    uses_queues = False

    def charge_first(self, battery: BatteryModel, soc_wh: float) -> bool:
        """Usable SoC fraction below ``reactive_threshold_frac``."""
        usable = (soc_wh - battery.floor_wh) / battery.usable_wh
        return usable < self.cfg.reactive_threshold_frac


class PredictiveInsertion(EnergyPolicy):
    """Charging stops inserted where the route needs them; queues ignored."""

    name = "predictive"
    uses_queues = False


class QueueAwareScheduling(EnergyPolicy):
    """Charging stops inserted with waits read from the station reservation table."""

    name = "queue_aware"


ENERGY_POLICIES: dict[str, Callable[[EnergyConfig], EnergyPolicy]] = {
    ReactiveThreshold.name: ReactiveThreshold,
    PredictiveInsertion.name: PredictiveInsertion,
    QueueAwareScheduling.name: QueueAwareScheduling,
}


def make_energy_policy(cfg: EnergyConfig) -> EnergyPolicy:
    """Build the policy named by ``energy.policy``."""
    try:
        return ENERGY_POLICIES[cfg.policy](cfg)
    except KeyError:
        raise ConfigError(
            f"energy.policy: unknown policy {cfg.policy!r}; available: {sorted(ENERGY_POLICIES)}"
        ) from None


@dataclass(frozen=True)
class ChargeInsertion:
    """A sequence with charging stops added. ``inserted`` are the new steps' indices."""

    sequence: tuple[SequenceStep, ...]
    inserted: tuple[int, ...]
    report: FeasibilityReport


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
        policy: Energy policy (default: ``queue_aware`` with default settings).
    """

    def __init__(
        self,
        model: EnergyModel,
        reserve: ReservePolicy,
        stations: StationScheduler,
        usable_fraction: float = 0.9,
        wind: WindFn | None = None,
        leg_cost: LegCostFn | None = None,
        policy: EnergyPolicy | None = None,
    ) -> None:
        self.model = model
        self.reserve = reserve
        self.stations = stations
        self.usable_fraction = usable_fraction
        self.wind = wind
        self.leg_cost: LegCostFn = leg_cost or self._straight_line
        # Leg costs for the reserve's home term (see ``with_leg_cost``).
        self.home_leg_cost: LegCostFn = self.leg_cost
        self.policy = policy or QueueAwareScheduling(EnergyConfig())
        self._batteries: dict[str, BatteryModel] = {}
        # Planning copies (``for_planning``) memoise home costs and hold costs: their wind
        # is a planning grid's (time-invariant) and their leg costs are fixed.
        self._memo: dict[tuple[object, ...], object] | None = None

    @classmethod
    def from_config(
        cls,
        cfg: EnergyConfig,
        model: EnergyModel,
        stations: StationScheduler,
        wind: WindFn | None = None,
        leg_cost: LegCostFn | None = None,
    ) -> "EnergyManager":
        """Manager with the reserve and energy policies and usable fraction from ``energy:``."""
        return cls(
            model,
            make_reserve_policy(cfg),
            stations,
            cfg.usable_fraction,
            wind,
            leg_cost,
            make_energy_policy(cfg),
        )

    def with_leg_cost(self, leg_cost: LegCostFn, keep_home_legs: bool = False) -> "EnergyManager":
        """A manager sharing this one's model, reserve, stations, wind and policy, with
        other leg costs (e.g. exact, path-planned legs for a plan being built).

        With ``keep_home_legs`` the reserve's home term keeps this manager's leg costs. An
        exact build uses it: its flown legs are exact, but a home leg that happens to match
        one (the next stop is a charge there) must not be cheaper than the estimate the
        validator checks the reserve with (Phase 6 open issue 6).
        """
        out = EnergyManager(
            self.model,
            self.reserve,
            self.stations,
            self.usable_fraction,
            self.wind,
            leg_cost,
            self.policy,
        )
        out.home_leg_cost = self.home_leg_cost if keep_home_legs else leg_cost
        if self._memo is not None:
            out._memo = {}
        return out

    def with_stations(self, stations: StationScheduler) -> "EnergyManager":
        """The same manager reading another station scheduler (a planning copy)."""
        out = EnergyManager(
            self.model,
            self.reserve,
            stations,
            self.usable_fraction,
            self.wind,
            self.leg_cost,
            self.policy,
        )
        out.home_leg_cost = self.home_leg_cost
        return out

    def for_planning(self) -> "EnergyManager":
        """A manager on a private copy of the station table, as the policy sees it: with
        the committed bookings (queue-aware) or without them. Tentative bookings made while
        planning go into the copy only."""
        out = self.with_stations(self.stations.copy(bookings=self.policy.uses_queues))
        out._memo = {}
        return out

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
        memo = self._memo
        key: tuple[object, ...] = ()
        if memo is not None:
            key = ("home", spec.cls, round(payload_kg, 3), pos, self.stations.version)
            hit = memo.get(key)
            if hit is not None:
                return hit  # type: ignore[return-value]
        best: tuple[str | None, SegmentCost] = (None, INFEASIBLE)
        for sid, spos in self.stations.online_positions():
            c = self.home_leg_cost(spec, payload_kg, pos, spos, t)
            if c.energy_wh < best[1].energy_wh:
                best = (sid, c)
        if memo is not None:
            memo[key] = best
        return best

    def _hold(
        self,
        spec: UAVSpec,
        payload_kg: float,
        pos: Vec3,
        duration_s: float,
        t: float,
        airspeed: float = 0.0,
    ) -> SegmentCost:
        memo = self._memo
        if memo is None:
            return self.model.hold_cost(spec, payload_kg, pos, duration_s, self.wind, t, airspeed)
        key = ("hold", spec.cls, round(payload_kg, 3), pos, round(duration_s, 3), airspeed)
        hit = memo.get(key)
        if hit is None:
            hit = self.model.hold_cost(spec, payload_kg, pos, duration_s, self.wind, t, airspeed)
            memo[key] = hit
        return hit  # type: ignore[return-value]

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
        packs: dict[str, list[tuple[float, float]]] = {}  # this route's swapped-out packs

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
                    wait = self._hold(spec, payload, target, step.earliest_start - t, t)
                    soc -= wait.energy_wh
                    t = step.earliest_start
                work = self._hold(spec, payload, target, step.duration_s, t, step.airspeed)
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
                held = packs.setdefault(st.id, [])
                start = self.stations.earliest_start(
                    st.id, t, st.swap_time_s, "SWAP", recharge, held
                )
                if start is None:
                    return report("no_swap", i)
                held.append((start, start + st.swap_time_s + recharge))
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

    # ----------------------------------------------------------------------------------
    # Charging-stop insertion (PRD 10.4)
    # ----------------------------------------------------------------------------------

    def insert_charging_stops(
        self,
        uav: UAVState,
        sequence: Sequence[SequenceStep],
        t0: float,
        gaps: Collection[int] | None = None,
        max_stops: int | None = None,
    ) -> ChargeInsertion | None:
        """Add charging stops so ``sequence`` passes ``is_feasible`` (``None`` if no
        stops can, or the policy plans none).

        Args:
            uav: UAV state at ``t0``.
            sequence: Candidate sequence.
            t0: Start time.
            gaps: Gaps where a stop may go (gap ``g`` is before step ``g``; ``len`` is the
                end). Default: all. A stop is never put next to another stop.
            max_stops: Most stops to add (default ``energy.max_charge_stops``).
        """
        seq = list(sequence)
        base = self.is_feasible(uav, seq, t0)
        if base.feasible:
            return ChargeInsertion(tuple(seq), (), base)
        if not self.policy.plans_stops:
            return None
        allowed = set(range(len(seq) + 1)) if gaps is None else set(gaps)
        limit = self.policy.cfg.max_charge_stops if max_stops is None else max_stops
        inserted: list[int] = []
        report = base
        for _ in range(limit):
            best = self._best_stop(uav, seq, t0, allowed, report)
            if best is None:
                return None
            g, stop, report = best
            seq.insert(g, stop)
            inserted = [i + 1 if i >= g else i for i in inserted] + [g]
            allowed = {a + 1 if a > g else a for a in allowed if a not in (g,)}
            allowed -= {g, g + 1}
            if report.feasible:
                return ChargeInsertion(tuple(seq), tuple(sorted(inserted)), report)
        return None

    def stop_options(self, station: str) -> tuple[Literal["CHARGE", "SWAP"], ...]:
        """Kinds of stop possible at ``station`` now (swap only with a pack in stock)."""
        st = self.stations.station(station)
        kinds: list[Literal["CHARGE", "SWAP"]] = ["CHARGE"]
        if st.swap_time_s is not None and (st.batteries or 0) > 0:
            kinds.append("SWAP")
        return tuple(kinds)

    def _best_stop(
        self,
        uav: UAVState,
        seq: list[SequenceStep],
        t0: float,
        allowed: set[int],
        report: FeasibilityReport,
    ) -> tuple[int, SequenceStep, FeasibilityReport] | None:
        """Best single stop to add to ``seq`` (by feasibility, then finish time).

        The walk of the steps before a gap is the same for every stop tried there, so it
        is taken from ``report`` and only the rest is re-walked (``_walk_from``).
        """
        fail = len(seq) if report.failed_step is None else report.failed_step
        n = len(seq)
        cands: list[tuple[tuple[float, float, float], int, SequenceStep, FeasibilityReport]] = []
        for g in sorted(a for a in allowed if a <= fail and a <= len(report.steps)):
            for sid in self._near_stations(uav, seq, g):
                for kind in self.stop_options(sid):
                    stop = SequenceStep(kind, target_id=sid)
                    rep = self._walk_from(uav, seq, t0, report, g, stop)
                    if rep.reason in ("station_offline", "no_swap", "unreachable"):
                        continue
                    if rep.feasible:
                        key = (0.0, rep.final_t, -rep.min_margin_wh)
                    else:
                        reached = n + 1 if rep.failed_step is None else rep.failed_step
                        if reached <= g:
                            continue  # failed on the way to (or at) the stop itself
                        key = (1.0, -float(reached), rep.final_t)
                    cands.append((key, g, stop, rep))
        if not cands:
            return None
        cands.sort(key=lambda c: (c[0], c[1], c[2].target_id or "", c[2].kind))
        if cands[0][0][0] > 0 or not self.policy.cfg.partial_charging:
            _, g, stop, rep = cands[0]
            return g, stop, rep
        best: tuple[tuple[float, float, float], int, SequenceStep, FeasibilityReport] | None = None
        feasible = [c for c in cands if c[0][0] == 0.0]
        for key, g, stop, rep in feasible[:2]:
            if stop.kind == "CHARGE" and g < n and self._congested(uav, stop, rep.steps[g]):
                stop, rep = self._partial(uav, seq, t0, report, g, stop, rep)
                key = (0.0, rep.final_t, -rep.min_margin_wh)
            if best is None or (key, g) < (best[0], best[1]):
                best = (key, g, stop, rep)
        assert best is not None
        return best[1], best[2], best[3]

    def _near_stations(self, uav: UAVState, seq: Sequence[SequenceStep], g: int) -> list[str]:
        """Stations tried at gap ``g``: the ``_STOP_CANDIDATES`` nearest to the point before
        the gap (straight line), plus the nearest one that can swap."""
        here = uav.pos
        if g > 0:
            last = seq[g - 1]
            if last.kind in ("CHARGE", "SWAP"):
                assert last.target_id is not None
                here = self.stations.station(last.target_id).pos
            else:
                assert last.location is not None
                here = last.end_location or last.location
        ranked = sorted(
            self.stations.online_positions(),
            key=lambda s: (math.dist(s[1][:2], here[:2]), s[0]),
        )
        out = [sid for sid, _ in ranked[:_STOP_CANDIDATES]]
        swap = next((sid for sid, _ in ranked if "SWAP" in self.stop_options(sid)), None)
        if swap is not None and swap not in out:
            out.append(swap)
        return out

    def _walk_from(
        self,
        uav: UAVState,
        seq: Sequence[SequenceStep],
        t0: float,
        report: FeasibilityReport,
        g: int,
        stop: SequenceStep,
    ) -> FeasibilityReport:
        """``is_feasible`` of ``seq[:g] + [stop] + seq[g:]``, reusing ``report`` (a walk of
        ``seq``) for the first ``g`` steps. Needs ``g <= len(report.steps)``."""
        if g == 0:
            return self.is_feasible(uav, [stop, *seq], t0)
        prev = report.steps[g - 1]
        last = seq[g - 1]
        if last.kind in ("CHARGE", "SWAP"):
            assert last.target_id is not None
            pos = self.stations.station(last.target_id).pos
        else:
            assert last.location is not None
            pos = last.end_location or last.location
        payload = uav.payload_kg + sum(s.payload_delta_kg for s in seq[:g] if s.kind == "TASK")
        # direct construction: ``dataclasses.replace`` is slow on this hot path
        mid = UAVState(uav.id, uav.spec, pos, uav.vel, prev.soc_end_wh, payload, uav.mode)
        tail = self.is_feasible(mid, [stop, *seq[g:]], prev.end_t)
        steps = report.steps[:g] + tuple(
            StepOutcome(
                o.index + g,
                o.arrive_t,
                o.end_t,
                o.soc_arrive_wh,
                o.soc_end_wh,
                o.min_soc_arrive_wh,
                o.min_soc_end_wh,
            )
            for o in tail.steps
        )
        return replace(
            tail,
            failed_step=None if tail.failed_step is None else tail.failed_step + g,
            steps=steps,
        )

    def _congested(self, uav: UAVState, stop: SequenceStep, out: StepOutcome) -> bool:
        """True if a full charge at ``stop`` would have to wait for a slot (PRD 10.4: top up
        to 100% unless the station is congested)."""
        assert stop.target_id is not None
        st = self.stations.station(stop.target_id)
        bm = self.battery(uav.spec)
        full = bm.charge_time_s(out.soc_arrive_wh, bm.capacity_wh, st.charge_power_w)
        start = self.stations.earliest_start(st.id, out.arrive_t, full)
        return start is None or start > out.arrive_t + 1e-6

    def _partial(
        self,
        uav: UAVState,
        seq: list[SequenceStep],
        t0: float,
        base: FeasibilityReport,
        g: int,
        stop: SequenceStep,
        rep: FeasibilityReport,
    ) -> tuple[SequenceStep, FeasibilityReport]:
        """Lowest 1% charge level at gap ``g`` that keeps the route feasible."""
        cap = self.battery(uav.spec).capacity_wh
        arrive = rep.steps[g].soc_arrive_wh
        lo = max(1, math.ceil(arrive / cap * 100.0))  # below this the stop adds nothing
        hi = 100
        best_stop, best_rep = stop, rep
        while lo < hi:
            mid = (lo + hi) // 2
            cand = replace(stop, target_soc_frac=mid / 100.0)
            r = self._walk_from(uav, seq, t0, base, g, cand)
            if r.feasible:
                best_stop, best_rep, hi = cand, r, mid
            else:
                lo = mid + 1
        return best_stop, best_rep
