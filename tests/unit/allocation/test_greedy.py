"""GreedyNearest, the allocator registry and the plan builder (PRD 9.6)."""

from dataclasses import replace
from pathlib import Path

import pytest

from uavsim.allocation import AllocationContext, available_allocators, make_allocator, validate_plan
from uavsim.allocation.base import PlanBuilder, capable, open_tasks
from uavsim.allocation.objective import ObjectiveParams
from uavsim.core.config import load_config
from uavsim.core.errors import ConfigError
from uavsim.core.types import TaskStatus
from uavsim.sim.runner import build_engine, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def engine():
    cfg = with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), "greedy_nearest"
    )
    return build_engine(cfg)


def _round(engine, prev=None):
    snap = engine.world.snapshot({a.id: a.progress for a in engine._order})
    plan = engine.allocator.allocate(
        snap, prev or engine.current_plan(), engine.oracle, engine.energy
    )
    return snap, plan


def test_registry(engine):
    assert "greedy_nearest" in available_allocators()
    with pytest.raises(ConfigError, match="unknown allocator"):
        make_allocator("nope", AllocationContext(engine.cfg, engine.navigator))


def test_first_round_assigns_every_uav_a_feasible_task(engine):
    snap, plan = _round(engine)
    assigned = plan.meta["assigned"]
    assert set(assigned) == set(snap.uavs)  # 13 UAVs, plenty of tasks at T+0
    assert len(set(assigned.values())) == len(assigned)  # one UAV per task
    for uid, tid in assigned.items():
        assert capable(snap.uavs[uid].spec, snap.tasks[tid])
    assert validate_plan(plan, snap, engine.energy) == []
    assert plan.algorithm == "greedy_nearest" and plan.meta["objective"] == "prd_8_3"
    # PRD 8.3 with open tasks charged their horizon lateness: better than doing nothing.
    params = ObjectiveParams.from_config(engine.cfg.allocation, snap.t)
    assert plan.objective_value > -params.unassigned_penalty(open_tasks(snap))


def test_each_uav_takes_its_nearest_feasible_task(engine):
    snap, plan = _round(engine)
    b = PlanBuilder(
        AllocationContext(engine.cfg, engine.navigator), engine.oracle, engine.energy, snap
    )
    taken: set[str] = set()
    for uid in sorted(plan.meta["assigned"]):
        u = snap.uavs[uid]
        tid = plan.meta["assigned"][uid]
        t_mine = engine.oracle.fast(u.spec, u.pos, snap.tasks[tid].location).time_s
        for k in snap.tasks.values():
            if k.id in taken or k.id == tid or not capable(u.spec, k) or k.type == "DELIVERY":
                continue
            if engine.oracle.fast(u.spec, u.pos, k.location).time_s < t_mine - 1e-9:
                # a nearer one was skipped, so it must have failed a feasibility check
                visits = b.task_visits(u, k)
                assert not b.fast_feasible(u, k) or visits is None or b.build(u, visits) is None
        taken.add(tid)


def test_busy_uavs_keep_their_plans(engine):
    _, first = _round(engine)
    for uid, up in sorted(first.uav_plans.items()):
        engine._dispatch(engine.agents[uid], up, 0.0, first.algorithm)
    _, second = _round(engine)
    assert second.meta["replanned"] == []
    for uid, up in second.uav_plans.items():
        assert up is engine.agents[uid].plan


def test_low_battery_uav_gets_a_charge_plan(engine):
    a = engine.agents["SCOUT-01"]
    a.battery.soc_wh = a.uav.soc_wh = a.battery.model.floor_wh + 5.0
    _, plan = _round(engine)
    up = plan.uav_plans["SCOUT-01"]
    assert "SCOUT-01" not in plan.meta["assigned"]
    assert up.steps[-1].kind in ("CHARGE", "SWAP")


def test_landed_uav_at_offline_station_stays_put(engine):
    a = engine.agents["SCOUT-01"]
    a.battery.soc_wh = a.uav.soc_wh = a.battery.model.floor_wh + 5.0
    engine.world.stations["B1"].online = False
    _, plan = _round(engine)
    assert "SCOUT-01" not in plan.uav_plans  # no take-off on an infeasible plan


def test_validator_passes_greedy_plans_over_a_run(engine):
    engine.validate_plans = True
    engine.run(900)
    assert engine._allocations > 1 and engine._invalid_plans == 0


def test_disconnected_uav_is_not_planned(engine):
    snap = engine.world.snapshot()
    g = snap.comm_graph.copy()
    g.remove_edges_from(list(g.edges("SCOUT-01")))
    snap = replace(snap, comm_graph=g)
    plan = engine.allocator.allocate(snap, engine.current_plan(), engine.oracle, engine.energy)
    assert "SCOUT-01" not in plan.meta["available"]


def test_assigned_tasks_are_not_offered_again(engine):
    _, first = _round(engine)
    for uid, up in sorted(first.uav_plans.items()):
        engine._dispatch(engine.agents[uid], up, 0.0, first.algorithm)
    for tid in first.meta["assigned"].values():
        assert engine.world.tasks[tid].status in (TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS)
    snap, _ = _round(engine)
    assert not set(first.meta["assigned"].values()) & set(
        k for k, v in snap.tasks.items() if v.status == TaskStatus.PENDING
    )


def test_decoupled_nearest_keeps_dispatch_reserve_checks(engine):
    ctx = AllocationContext(engine.cfg, engine.navigator)
    decoupled = make_allocator("decoupled_nearest", ctx)
    snap, greedy_plan = _round(engine)
    plan = decoupled.allocate(snap, engine.current_plan(), engine.oracle, engine.energy)
    assert plan.algorithm == "decoupled_nearest"
    assert len(plan.meta["assigned"]) < len(greedy_plan.meta["assigned"])
    assert validate_plan(plan, snap, engine.energy) == []
