"""Relay planning (PRD 10.8, ADR 0013 D9)."""

import dataclasses
import itertools
import math
from collections.abc import Callable

import pytest
from shapely.geometry import Polygon

from uavsim.coordination.relay_planner import (
    RelayNeed,
    disconnections,
    plan_relays,
    predict_positions,
    relay_point,
    split_window,
)
from uavsim.core.config import Config
from uavsim.core.types import PlanStep, TaskType, UAVPlan, Vec3
from uavsim.world.comm import Blackout
from uavsim.world.world import World

NORTH = Polygon([(0, 5000), (10000, 5000), (10000, 10000), (0, 10000)])


@pytest.fixture
def world(cfg_with: Callable[..., Config]) -> World:
    w = World.from_config(cfg_with(42))
    w.comm.add_blackout(Blackout(NORTH, 0.0, 3000.0))
    return w


def _place(w: World, uid: str, p: Vec3) -> None:
    w.uavs[uid].pos = p


def test_predict_positions_interpolates_plan(world: World) -> None:
    u = world.uavs["SCOUT-01"]
    u.pos = Vec3(0, 0, 60)
    step = PlanStep("GOTO", "X", (Vec3(0, 0, 60), Vec3(1000, 0, 60)), 0.0, 100.0, 1.0, 0.0)
    samples = predict_positions({u.id: UAVPlan(u.id, (step,))}, {u.id: u}, 0.0, 200.0, 50.0)
    assert [t for t, _ in samples] == [0.0, 50.0, 100.0, 150.0, 200.0]
    assert samples[1][1][u.id] == pytest.approx(Vec3(500, 0, 60))
    assert samples[4][1][u.id] == pytest.approx(Vec3(1000, 0, 60))  # held at the end


def test_predict_positions_without_plan_holds_position(world: World) -> None:
    u = world.uavs["SCOUT-01"]
    samples = predict_positions({}, {u.id: u}, 10.0, 30.0, 30.0)
    assert all(pos[u.id] == u.pos for _, pos in samples)


def _alone_in_dark(world: World) -> dict:
    uavs = {u: s for u, s in world.uavs.items() if u in ("SCOUT-01", "SCOUT-02")}
    _place(world, "SCOUT-01", Vec3(5000, 5800, 60))
    _place(world, "SCOUT-02", Vec3(1000, 1200, 60))  # linked to B1
    return uavs


def test_disconnection_detected(world: World) -> None:
    uavs = _alone_in_dark(world)
    samples = predict_positions({}, uavs, 0.0, 600.0, 30.0)
    needs = disconnections(samples, uavs, world.comm, list(world.stations.values()), 120.0)
    assert len(needs) == 1
    n = needs[0]
    assert n.members == {"SCOUT-01"} and n.t_start == 0.0
    assert n.anchor_kind in ("station", "uav")


def test_disconnection_shorter_than_threshold_ignored(world: World) -> None:
    uavs = _alone_in_dark(world)
    out = PlanStep(
        "GOTO", "X", (Vec3(5000, 5800, 60), Vec3(5000, 4000, 60)), 0.0, 60.0, 1.0, 0.0
    )  # leaves the blackout after ~45 s, within reach of B2
    plans = {"SCOUT-01": UAVPlan("SCOUT-01", (out,))}
    samples = predict_positions(plans, uavs, 0.0, 600.0, 30.0)
    assert disconnections(samples, uavs, world.comm, list(world.stations.values()), 120.0) == []


def _need() -> RelayNeed:
    return RelayNeed(
        members=frozenset({"SCOUT-01"}),
        t_start=0.0,
        t_end=600.0,
        centroid=Vec3(5000, 5800, 60),
        anchor=Vec3(9000, 1500, 0),
        anchor_kind="station",
        member_pos={"SCOUT-01": Vec3(5000, 5800, 60)},
        anchor_range_m=0.0,
    )


def test_relay_point_bridges_component_and_station(world: World, default_cfg: Config) -> None:
    specs = {u.id: u.spec for u in world.uavs.values()}
    relay = specs["RELAY-01"]
    p = relay_point(_need(), relay, specs, default_cfg, world.comm, lambda _p: True)
    assert p is not None
    scout = specs["SCOUT-01"]
    assert math.dist(p, Vec3(5000, 5800, 60)) <= min(relay.comm_range_m, scout.comm_range_m)
    assert math.dist(p, Vec3(9000, 1500, 0)) <= default_cfg.world.comm.gcs_range_m
    assert not world.comm.in_blackout(p.x, p.y, p.z, 300.0)
    assert p.z == default_cfg.coordination.relay_altitude_m


def test_no_relay_point_when_unreachable_or_blocked(world: World, default_cfg: Config) -> None:
    specs = {u.id: u.spec for u in world.uavs.values()}
    relay = specs["RELAY-01"]
    far = dataclasses.replace(
        _need(), centroid=Vec3(5000, 9000, 60), member_pos={"SCOUT-01": Vec3(5000, 9000, 60)}
    )
    assert relay_point(far, relay, specs, default_cfg, world.comm, lambda _p: True) is None
    assert relay_point(_need(), relay, specs, default_cfg, world.comm, lambda _p: False) is None


def test_long_window_split_into_shifts() -> None:
    assert split_window(0.0, 2000.0, 900.0) == [(0.0, 900.0), (900.0, 1800.0), (1800.0, 2000.0)]
    assert split_window(0.0, 900.0, 900.0) == [(0.0, 900.0)]
    assert split_window(0.0, 930.0, 900.0) == [(0.0, 930.0)]  # a short tail joins the last shift


def _relays(world: World, cfg: Config, existing: dict, t: float = 0.0) -> list:
    uavs = _alone_in_dark(world)
    uavs["RELAY-01"] = world.uavs["RELAY-01"]
    return plan_relays(
        t, uavs, {}, world.comm, list(world.stations.values()), cfg, existing, 1, lambda _p: True
    )


def test_plan_relays_creates_relay_tasks(world: World, default_cfg: Config) -> None:
    tasks = _relays(world, default_cfg, {})
    assert tasks and all(t.type == TaskType.RELAY and t.id.startswith("IREL-") for t in tasks)
    assert tasks[0].priority == default_cfg.coordination.relay_priority
    assert all(t.time_window is not None for t in tasks)
    w = [t.time_window for t in tasks]
    # the first shift opens once the relay UAV can be there (travel + takeoff margin)
    relay = world.uavs["RELAY-01"]
    lead = math.dist(relay.pos, tasks[0].location) / relay.spec.cruise_speed
    assert w[0][0] == pytest.approx(lead + 120.0)
    assert all(b - a <= 900.0 + 60.0 for a, b in w)
    assert all(b0 == a1 for (_, b0), (a1, _) in itertools.pairwise(w))


def test_dedup_overlapping_relay(world: World, default_cfg: Config) -> None:
    first = _relays(world, default_cfg, {})
    again = _relays(world, default_cfg, {t.id: t for t in first})
    assert again == []


def test_no_relay_without_relay_uav(world: World, default_cfg: Config) -> None:
    uavs = _alone_in_dark(world)
    out = plan_relays(
        0.0,
        uavs,
        {},
        world.comm,
        list(world.stations.values()),
        default_cfg,
        {},
        1,
        lambda _p: True,
    )
    assert out == []


def test_shift_feasible_for_relay_uav(default_cfg: Config) -> None:
    """A full RELAY UAV from B2 can hold one default-length shift 4 km away (ADR 0010 Q1)."""
    from uavsim.allocation.base import AllocationContext
    from uavsim.allocation.insertion import RouteKit
    from uavsim.core.types import Capability, Task
    from uavsim.sim.runner import build_engine

    eng = build_engine(default_cfg)
    shift = default_cfg.coordination.relay_shift_s
    task = Task(
        id="IREL-T",
        type=TaskType.RELAY,
        priority=4,
        location=Vec3(6360.0, 4340.0, default_cfg.coordination.relay_altitude_m),
        geometry=None,
        required_caps=frozenset({Capability.COMM_RELAY}),
        release_time=0.0,
        soft_deadline=900.0 + shift,
        hard_deadline=None,
        duration_est=shift,
        time_window=(900.0, 900.0 + shift),
    )
    eng.world.add_task(task)
    snap = eng.world.snapshot()
    kit = RouteKit(AllocationContext(eng.cfg, eng.navigator), snap, eng.oracle, eng.energy, None)
    uav = snap.uavs["RELAY-01"]
    item = kit.task_item(uav, snap.tasks["IREL-T"])
    assert item is not None
    assert kit.eval.evaluate(uav, [item], 0.0).feasible


def test_feasible_shift_has_positive_value_under_experiment_weights(
    default_cfg: Config,
) -> None:
    """ADR 0014: a planned relay whose window opens later is still worth flying. With
    the discount counted from release, this shift scored -0.11 under the Phase 5/6
    acceptance weights (-0.43 for the 7 km shifts seen in the acceptance run), so idle
    relay UAVs declined it."""
    from uavsim.allocation.base import AllocationContext
    from uavsim.allocation.insertion import RouteKit
    from uavsim.core.types import Capability, Task
    from uavsim.sim.runner import build_engine

    alloc = default_cfg.allocation
    weights = alloc.objective_weights.model_copy(
        update={"alpha_energy": 0.003, "gamma_late": 0.0, "discount_half_life_s": 600.0}
    )
    cfg = default_cfg.model_copy(
        update={
            "allocation": alloc.model_copy(
                update={"objective_weights": weights, "priority_weight_base": 1.25}
            )
        }
    )
    eng = build_engine(cfg)
    co = cfg.coordination
    w0 = 900.0  # opens 15 min after release, as planned relays do
    task = Task(
        id="IREL-T",
        type=TaskType.RELAY,
        priority=co.relay_priority,
        location=Vec3(6360.0, 4340.0, co.relay_altitude_m),
        geometry=None,
        required_caps=frozenset({Capability.COMM_RELAY}),
        release_time=0.0,
        soft_deadline=w0 + co.relay_shift_s,
        hard_deadline=None,
        duration_est=co.relay_shift_s,
        time_window=(w0, w0 + co.relay_shift_s),
    )
    eng.world.add_task(task)
    snap = eng.world.snapshot()
    kit = RouteKit(AllocationContext(eng.cfg, eng.navigator), snap, eng.oracle, eng.energy, None)
    uav = snap.uavs["RELAY-01"]
    item = kit.task_item(uav, snap.tasks["IREL-T"])
    assert item is not None
    state = kit.eval.evaluate(uav, [item], 0.0)
    assert state.feasible
    assert state.value > 0.0


def test_ongoing_disconnection_extends_to_blackout_end(world: World) -> None:
    uavs = _alone_in_dark(world)
    samples = predict_positions({}, uavs, 0.0, 600.0, 30.0)
    needs = disconnections(samples, uavs, world.comm, list(world.stations.values()), 120.0)
    # the track runs to the horizon inside a blackout that ends at t = 3000
    assert needs[0].t_end == 3000.0


def test_open_relays_capped_by_relay_uavs(world: World, default_cfg: Config) -> None:
    first = _relays(world, default_cfg, {})
    assert len({t.location for t in first}) == 1  # one need, several shifts
    # a second cluster elsewhere: with one relay UAV and one open relay position, no more
    _place(world, "SCOUT-02", Vec3(8000, 5600, 60))
    uavs = {u: world.uavs[u] for u in ("SCOUT-01", "SCOUT-02", "RELAY-01")}
    more = plan_relays(
        0.0,
        uavs,
        {},
        world.comm,
        list(world.stations.values()),
        default_cfg,
        {t.id: t for t in first},
        10,
        lambda _p: True,
    )
    assert more == []


def test_lead_uses_planning_travel_time(world: World, default_cfg: Config) -> None:
    """The window opens after the relay UAV's planned travel (hazard-aware legs), not the
    straight line: in the Phase 6 run a 7.3 km straight line (610 s) was a 1,050 s leg,
    the relay arrived after its window opened, and every such shift was infeasible."""
    uavs = _alone_in_dark(world)
    uavs["RELAY-01"] = world.uavs["RELAY-01"]
    tasks = plan_relays(
        0.0,
        uavs,
        {},
        world.comm,
        list(world.stations.values()),
        default_cfg,
        {},
        1,
        lambda _p: True,
        travel_s=lambda _u, _p: 1000.0,
    )
    assert tasks[0].time_window is not None
    assert tasks[0].time_window[0] == pytest.approx(1000.0 + 120.0)
