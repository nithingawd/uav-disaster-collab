"""Energy policies and charging-stop insertion (PRD 9.3, 10.4) and station bookings."""

import pytest

from uavsim.core.config import EnergyConfig
from uavsim.core.errors import ConfigError
from uavsim.core.types import ChargingStation, PlanStep, UAVSpec, UAVState, Vec3
from uavsim.energy.battery import BatteryModel
from uavsim.energy.manager import (
    EnergyManager,
    PredictiveInsertion,
    QueueAwareScheduling,
    ReactiveThreshold,
    SequenceStep,
    make_energy_policy,
)
from uavsim.energy.models import EnergyModel
from uavsim.energy.stations import StationScheduler

ALT = 60.0
B1 = Vec3(0, 0, 0)
FAR = Vec3(4000, 0, 0)


def sched(slots: int = 1, swap: bool = True) -> StationScheduler:
    return StationScheduler(
        [
            ChargingStation(
                "B1",
                B1,
                slots=slots,
                charge_power_w=600,
                swap_time_s=120 if swap else None,
                mobile=False,
                batteries=2 if swap else None,
            ),
            ChargingStation(
                "S1", FAR, slots=slots, charge_power_w=600, swap_time_s=None, mobile=False
            ),
        ]
    )


def manager(
    model: EnergyModel, policy: str, s: StationScheduler | None = None, **kw: object
) -> EnergyManager:
    cfg = EnergyConfig(reserve_policy="static", policy=policy, **kw)  # type: ignore[arg-type]
    return EnergyManager.from_config(cfg, model, s or sched())


def uav(spec: UAVSpec, frac: float, pos: Vec3 = B1) -> UAVState:
    return UAVState("U1", spec, pos, Vec3(0, 0, 0), frac * spec.battery_wh, 0.0, "IDLE")


def hover(x: float, dur: float) -> SequenceStep:
    return SequenceStep("TASK", Vec3(x, 0, ALT), duration_s=dur)


def test_registry_and_flags():
    cfg = EnergyConfig()
    assert isinstance(
        make_energy_policy(cfg.model_copy(update={"policy": "reactive"})), ReactiveThreshold
    )
    assert isinstance(
        make_energy_policy(cfg.model_copy(update={"policy": "predictive"})), PredictiveInsertion
    )
    assert isinstance(make_energy_policy(cfg), QueueAwareScheduling)
    with pytest.raises(ConfigError, match="unknown policy"):
        make_energy_policy(cfg.model_copy(update={"policy": "nope"}))
    assert not ReactiveThreshold.plans_stops and not ReactiveThreshold.uses_queues
    assert PredictiveInsertion.plans_stops and not PredictiveInsertion.uses_queues
    assert QueueAwareScheduling.plans_stops and QueueAwareScheduling.uses_queues


def test_reactive_threshold_on_usable_soc(specs):
    pol = ReactiveThreshold(EnergyConfig(reactive_threshold_frac=0.2))
    bm = BatteryModel.from_spec(specs["SCOUT"], 0.9)
    at = lambda usable: bm.floor_wh + usable * bm.usable_wh  # noqa: E731
    assert pol.charge_first(bm, at(0.19)) and not pol.charge_first(bm, at(0.21))
    assert not QueueAwareScheduling(EnergyConfig()).charge_first(bm, at(0.01))


def test_feasible_sequence_is_returned_unchanged(specs, energy_model):
    m = manager(energy_model, "queue_aware")
    seq = [hover(1000, 60)]
    out = m.insert_charging_stops(uav(specs["SCOUT"], 1.0), seq, 0.0)
    assert out is not None and out.sequence == tuple(seq) and out.inserted == ()


def test_reactive_never_inserts_stops(specs, energy_model):
    m = manager(energy_model, "reactive")
    u = uav(specs["SCOUT"], 0.35)
    seq = [hover(1000, 600)]
    assert not m.is_feasible(u, seq, 0.0).feasible
    assert m.insert_charging_stops(u, seq, 0.0) is None


def test_stop_makes_a_route_feasible(specs, energy_model):
    m = manager(energy_model, "predictive")
    u = uav(specs["SCOUT"], 0.35)
    seq = [hover(1000, 600)]
    out = m.insert_charging_stops(u, seq, 0.0)
    assert out is not None and out.report.feasible
    assert len(out.inserted) == 1
    stop = out.sequence[out.inserted[0]]
    assert stop.kind in ("CHARGE", "SWAP") and stop.target_id == "B1"
    assert m.is_feasible(u, list(out.sequence), 0.0).feasible


def test_swap_wins_over_a_slow_charge(specs, energy_model):
    m = manager(energy_model, "predictive")
    u = uav(specs["HEAVY"], 0.30)
    out = m.insert_charging_stops(u, [hover(1000, 600)], 0.0)
    assert out is not None
    assert out.sequence[out.inserted[0]].kind == "SWAP"  # 120 s vs a long CC-CV charge


def test_partial_charge_only_when_congested(specs, energy_model):
    spec = specs["SCOUT"]
    u = uav(spec, 0.30)
    seq = [hover(1000, 400)]
    free = manager(energy_model, "queue_aware", sched(swap=False))
    full = free.insert_charging_stops(u, seq, 0.0)
    assert full is not None and full.sequence[full.inserted[0]].target_soc_frac == 1.0
    busy = sched(swap=False)
    busy.reserve("OTHER", "B1", 0.0, 3000.0)  # the only slot is taken for 50 min
    q = manager(energy_model, "queue_aware", busy)
    part = q.insert_charging_stops(u, seq, 0.0)
    assert part is not None and part.report.feasible
    assert part.sequence[part.inserted[0]].target_soc_frac < 1.0
    # predictive ignores the queue (its planning copy has no bookings)
    pred = manager(energy_model, "predictive", busy).for_planning()
    assert pred.stations.reservations() == ()


def test_stops_never_go_next_to_each_other_or_in_forbidden_gaps(specs, energy_model):
    m = manager(energy_model, "predictive")
    u = uav(specs["SCOUT"], 0.30)
    seq = [hover(1000, 300), hover(1200, 300)]
    out = m.insert_charging_stops(u, seq, 0.0, gaps=[2])
    assert out is None or all(i == len(out.sequence) - 1 or i >= 2 for i in out.inserted)
    assert m.insert_charging_stops(u, seq, 0.0, gaps=[]) is None


def test_book_plan_replaces_a_uavs_bookings_and_restore():
    s = sched(slots=1, swap=False)
    bm = BatteryModel(250.0)
    dur = bm.charge_time_s(100.0, 250.0, 600.0)
    steps = (
        PlanStep("GOTO", "B1", (B1,), 0.0, 100.0, 10.0, 100.0),
        PlanStep("CHARGE", "B1", (B1,), 100.0, 100.0 + dur, 100.0 - 250.0, 250.0),
    )
    first = s.book_plan("U1", steps, bm, 0.0)
    assert len(first) == 1 and first[0].start == pytest.approx(100.0)
    again = s.book_plan("U1", steps, bm, 0.0)  # replaces, does not add
    assert len(s.reservations("B1")) == 1 and again[0].start == pytest.approx(100.0)
    gone = s.cancel_uav("U1", 0.0)
    assert s.reservations("B1") == ()
    s.restore(gone)
    assert len(s.reservations("B1")) == 1
    cp = s.copy(bookings=False)
    assert cp.reservations() == () and len(s.reservations()) == 1
