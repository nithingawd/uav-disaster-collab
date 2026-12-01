"""EnergyManager.is_feasible (PRD 10.2) and reserve policies."""

from dataclasses import replace

import pytest

from uavsim.core.config import EnergyConfig
from uavsim.core.errors import ConfigError
from uavsim.core.types import ChargingStation, UAVSpec, UAVState, Vec3
from uavsim.energy.battery import BatteryModel
from uavsim.energy.manager import (
    DynamicReserve,
    EnergyManager,
    SequenceStep,
    StaticReserve,
    make_reserve_policy,
)
from uavsim.energy.models import EnergyModel, SegmentCost
from uavsim.energy.stations import StationScheduler

ALT = 60.0
B1 = Vec3(0, 0, 0)


def stations() -> StationScheduler:
    return StationScheduler(
        [
            ChargingStation(
                "B1", B1, slots=1, charge_power_w=600, swap_time_s=120, mobile=False, batteries=1
            ),
            ChargingStation(
                "B2", Vec3(8000, 0, 0), slots=1, charge_power_w=600, swap_time_s=None, mobile=False
            ),
        ]
    )


def manager(model: EnergyModel, policy: str = "static", **kw: object) -> EnergyManager:
    cfg = EnergyConfig(reserve_policy=policy)  # type: ignore[arg-type]
    return EnergyManager.from_config(cfg, model, kw.pop("sched", None) or stations(), **kw)  # type: ignore[arg-type]


def uav(spec: UAVSpec, soc_frac: float = 1.0, pos: Vec3 = B1, payload: float = 0.0) -> UAVState:
    return UAVState("U1", spec, pos, Vec3(0, 0, 0), soc_frac * spec.battery_wh, payload, "IDLE")


def task(x: float, y: float, dur: float = 60.0, **kw: object) -> SequenceStep:
    return SequenceStep("TASK", Vec3(x, y, ALT), target_id=f"T{x:g}-{y:g}", duration_s=dur, **kw)  # type: ignore[arg-type]


def test_short_sequence_is_feasible(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    m = manager(energy_model)
    rep = m.is_feasible(uav(specs["SCOUT"]), [task(1000, 0), task(1000, 1000)])
    assert rep.feasible and rep.reason == "ok" and rep.failed_step is None
    assert rep.terminal_station == "B1"
    assert len(rep.steps) == 2
    socs = [s.soc_end_wh for s in rep.steps]
    assert socs[0] > socs[1] == rep.final_soc_wh > 0
    assert rep.min_margin_wh > 0
    assert rep.steps[1].arrive_t > rep.steps[0].end_t


def test_reserve_breach_is_rejected_at_the_step(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    m = manager(energy_model)
    long_hover = task(1000, 0, dur=20 * 60)
    rep = m.is_feasible(uav(specs["SCOUT"]), [task(500, 0), long_hover, task(0, 500)])
    assert not rep.feasible
    assert rep.reason == "reserve" and rep.failed_step == 1
    bm = BatteryModel.from_spec(specs["SCOUT"])
    assert rep.final_soc_wh < bm.floor_wh + 0.2 * bm.capacity_wh
    assert rep.min_margin_wh < 0


def test_terminal_check_needs_energy_to_reach_a_station(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    m = manager(energy_model)
    spec = specs["SCOUT"]
    far = task(4000, 3000, dur=0.0)
    full = m.is_feasible(uav(spec), [far])
    assert full.feasible
    # Arrival leaves soc just above reserve: fails only the go-home check.
    need = full.steps[0].soc_arrive_wh
    soc0 = spec.battery_wh - need + full.steps[0].min_soc_end_wh + 1.0
    rep = m.is_feasible(replace(uav(spec), soc_wh=soc0), [far])
    assert rep.reason == "terminal" and rep.failed_step == 1
    assert rep.terminal_station == "B1"


def test_hard_deadline(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    m = manager(energy_model)
    rep = m.is_feasible(uav(specs["SCOUT"]), [task(3000, 0, hard_deadline=100.0)])
    assert rep.reason == "deadline" and rep.failed_step == 0
    ok = m.is_feasible(uav(specs["SCOUT"]), [task(3000, 0, hard_deadline=1000.0)])
    assert ok.feasible


def test_payload_limits(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    m = manager(energy_model)
    heavy = specs["HEAVY"]
    pick = task(500, 0, dur=30, payload_delta_kg=4.0)
    drop = task(2000, 0, dur=30, payload_delta_kg=-4.0)
    assert m.is_feasible(uav(heavy), [pick, drop]).feasible
    too_much = task(500, 0, payload_delta_kg=9.0)
    assert m.is_feasible(uav(heavy), [too_much]).reason == "payload"
    assert m.is_feasible(uav(heavy, payload=9.0), []).reason == "payload"
    assert m.is_feasible(uav(heavy), [drop]).reason == "payload"  # dropping what isn't there


def test_loaded_leg_costs_more(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    m = manager(energy_model)
    heavy = specs["HEAVY"]
    empty = m.is_feasible(uav(heavy), [task(3000, 0, dur=0)])
    loaded = m.is_feasible(uav(heavy, payload=6.0), [task(3000, 0, dur=0)])
    assert loaded.steps[0].soc_arrive_wh < empty.steps[0].soc_arrive_wh


def test_charge_step_restores_soc_and_queues(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    sched = stations()
    m = manager(energy_model, sched=sched)
    spec = specs["SCOUT"]
    seq = [
        task(2000, 0, dur=600),
        SequenceStep("CHARGE", target_id="B1", target_soc_frac=0.9),
        task(2000, 2000, dur=600),
    ]
    rep = m.is_feasible(uav(spec, 0.8), seq)
    assert rep.feasible, rep
    charge = rep.steps[1]
    assert charge.soc_end_wh == pytest.approx(0.9 * spec.battery_wh)
    bm = BatteryModel.from_spec(spec)
    expected_dur = bm.charge_time_s(charge.soc_arrive_wh, 0.9 * spec.battery_wh, 600)
    assert charge.end_t - charge.arrive_t == pytest.approx(expected_dur)
    # Someone else holds the only slot: the charge now waits in the queue.
    sched.reserve("OTHER", "B1", 0.0, 5000.0)
    queued = m.is_feasible(uav(spec, 0.8), seq)
    assert queued.steps[1].end_t == pytest.approx(5000.0 + expected_dur)


def test_swap_step(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    sched = stations()
    m = manager(energy_model, sched=sched)
    spec = specs["SCOUT"]
    rep = m.is_feasible(uav(spec, 0.6), [SequenceStep("SWAP", target_id="B1"), task(3000, 0)])
    assert rep.feasible
    assert rep.steps[0].soc_end_wh == spec.battery_wh
    assert rep.steps[0].end_t - rep.steps[0].arrive_t == pytest.approx(120.0)
    assert m.is_feasible(uav(spec), [SequenceStep("SWAP", target_id="B2")]).reason == "no_swap"
    sched.reserve("OTHER", "B1", 0.0, 120.0, "SWAP", recharge_s=1e5)  # the only pack is out
    waited = m.is_feasible(uav(spec, 0.6), [SequenceStep("SWAP", target_id="B1")])
    assert waited.steps[0].end_t == pytest.approx(120.0 + 1e5 + 120.0)


def test_second_swap_in_a_route_waits_for_the_first_swaps_pack(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    # B1 has one pack. The pack taken out by the route's first swap is on the charger
    # until it is full, so a second swap at B1 cannot start before then.
    m = manager(energy_model)
    spec = specs["SCOUT"]
    swap = SequenceStep("SWAP", target_id="B1")
    rep = m.is_feasible(uav(spec, 0.6), [swap, task(500, 0), swap])
    assert rep.feasible
    first, second = rep.steps[0], rep.steps[2]
    recharge = m.battery(spec).charge_time_s(first.soc_arrive_wh, spec.battery_wh, 600)
    assert second.end_t - 120.0 >= first.end_t + recharge - 1e-6


def test_offline_station_and_no_station(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    sched = stations()
    m = manager(energy_model, sched=sched)
    sched.set_online("B1", False, 0.0)
    rep = m.is_feasible(uav(specs["SCOUT"]), [SequenceStep("CHARGE", target_id="B1")])
    assert rep.reason == "station_offline" and rep.failed_step == 0
    # the terminal check falls back to the other online station
    assert m.is_feasible(uav(specs["SCOUT"]), [task(7000, 0)]).terminal_station == "B2"
    sched.set_online("B2", False, 0.0)
    assert m.is_feasible(uav(specs["SCOUT"]), [task(500, 0)]).reason == "no_station"
    dyn = manager(energy_model, "dynamic", sched=sched)
    assert dyn.is_feasible(uav(specs["SCOUT"]), [task(500, 0)]).reason == "reserve"


def test_unreachable_leg(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    m = manager(energy_model, wind=lambda _p, _t: Vec3(-30, 0, 0))
    rep = m.is_feasible(uav(specs["SCOUT"]), [task(3000, 0)])
    assert rep.reason == "unreachable" and rep.failed_step == 0


def test_time_window_wait_costs_hover_energy(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    m = manager(energy_model)
    spec = specs["RELAY"]
    now = m.is_feasible(uav(spec), [task(1000, 0)])
    later = m.is_feasible(uav(spec), [task(1000, 0, earliest_start=600.0)])
    assert later.steps[0].end_t == pytest.approx(600.0 + 60.0)
    hover_wait = energy_model.hold_cost(
        spec, 0.0, Vec3(1000, 0, ALT), 600.0 - now.steps[0].arrive_t
    )
    assert now.final_soc_wh - later.final_soc_wh == pytest.approx(hover_wait.energy_wh)


def test_dynamic_reserve_scales_with_distance_home(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    spec = specs["SCOUT"]
    dyn = manager(energy_model, "dynamic")
    sta = manager(energy_model, "static")
    near = Vec3(200, 0, ALT)
    far = Vec3(4000, 0, ALT)
    bm = BatteryModel.from_spec(spec)
    assert dyn.min_soc_wh(spec, 0, near, 0) < dyn.min_soc_wh(spec, 0, far, 0)
    assert sta.min_soc_wh(spec, 0, near, 0) == sta.min_soc_wh(spec, 0, far, 0)
    assert sta.min_soc_wh(spec, 0, far, 0) == pytest.approx(bm.floor_wh + 0.2 * bm.capacity_wh)
    _, home = dyn.home_cost(spec, 0, far, 0)
    assert dyn.min_soc_wh(spec, 0, far, 0) == pytest.approx(
        bm.floor_wh + 1.3 * home.energy_wh + 0.05 * bm.capacity_wh
    )


def test_custom_leg_cost_is_used(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    calls: list[tuple[Vec3, Vec3]] = []

    def flat(_s: UAVSpec, _p: float, a: Vec3, b: Vec3, _t: float) -> SegmentCost:
        calls.append((a, b))
        return SegmentCost(1.0, 10.0)

    m = manager(energy_model, leg_cost=flat)
    rep = m.is_feasible(uav(specs["SCOUT"]), [SequenceStep("GOTO", Vec3(10, 0, ALT))])
    assert rep.feasible
    assert rep.steps[0].soc_arrive_wh == pytest.approx(249.0)
    assert (B1, Vec3(10, 0, ALT)) in calls


def test_reserve_policies_from_config() -> None:
    assert isinstance(make_reserve_policy(EnergyConfig(reserve_policy="static")), StaticReserve)
    dyn = make_reserve_policy(EnergyConfig(reserve_policy="dynamic", reserve_margin_frac=0.1))
    assert isinstance(dyn, DynamicReserve) and dyn.margin_frac == 0.1
    bad = EnergyConfig.model_construct(reserve_policy="psychic")
    with pytest.raises(ConfigError, match="psychic"):
        make_reserve_policy(bad)


def test_sequence_step_validation() -> None:
    with pytest.raises(ValueError, match="location"):
        SequenceStep("TASK")
    with pytest.raises(ValueError, match="station"):
        SequenceStep("CHARGE")
    with pytest.raises(ValueError):
        SequenceStep("GOTO", Vec3(0, 0, 0), duration_s=-1)
    with pytest.raises(ValueError, match="target_soc_frac"):
        SequenceStep("CHARGE", target_id="B1", target_soc_frac=0.0)


def test_battery_cache(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    m = manager(energy_model)
    assert m.battery(specs["SCOUT"]) is m.battery(specs["SCOUT"])
    assert m.battery(specs["SCOUT"]).usable_fraction == 0.9


def test_exact_legs_keep_the_reserve_home_leg(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    """An exact build's cheap legs must not lower the dynamic reserve below what the
    validator checks with the manager's own legs (Phase 6 open issue 6)."""
    spec = specs["SCOUT"]
    dyn = manager(energy_model, "dynamic")
    far = Vec3(4000, 0, ALT)

    def cheap(_s: UAVSpec, _p: float, _a: Vec3, _b: Vec3, _t: float) -> SegmentCost:
        return SegmentCost(1.0, 1.0)

    need = dyn.min_soc_wh(spec, 0, far, 0)
    assert dyn.with_leg_cost(cheap, keep_home_legs=True).min_soc_wh(spec, 0, far, 0) == need
    assert dyn.with_leg_cost(cheap).min_soc_wh(spec, 0, far, 0) < need
