"""Local safety reflexes: emergency return, collision avoidance, lost link (PRD 9.9)."""

import math

import pytest
from agent_helpers import fly, goto, plan

from uavsim.agents.reflexes import (
    avoid_collisions,
    closest_approach,
    emergency_return,
    lost_link,
    needs_emergency_return,
    reserve_floor_wh,
)
from uavsim.core.types import PlanStep, Vec3


def test_closest_approach_head_on_and_parallel():
    d, tc = closest_approach(Vec3(0, 0, 50), Vec3(10, 0, 0), Vec3(100, 0, 50), Vec3(-10, 0, 0), 10)
    assert d == pytest.approx(0.0) and tc == pytest.approx(5.0)
    d, _ = closest_approach(Vec3(0, 0, 50), Vec3(10, 0, 0), Vec3(0, 30, 50), Vec3(10, 0, 0), 10)
    assert d == pytest.approx(30.0)
    d, tc = closest_approach(Vec3(0, 0, 50), Vec3(10, 0, 0), Vec3(500, 0, 50), Vec3(-10, 0, 0), 6)
    assert tc == 6 and d == pytest.approx(380.0)


# --- emergency return (fault injection) ------------------------------------------------------


def _outbound(engine, uid="SCOUT-01", secs=120):
    """UAV flying a long transit away from its base (``secs`` into it, at ``t = secs``)."""
    a = engine.agents[uid]
    a.dispatch(plan(a.id, goto(engine, a, Vec3(4512.5, 4012.5, 90.0))), 0.0)
    fly(a, 0.0, secs, until=lambda _a: False)
    return a


def test_emergency_rule_does_not_fire_with_a_healthy_battery(engine):
    a = _outbound(engine)
    assert not needs_emergency_return(a, engine.rctx, 120.0)
    assert not emergency_return(a, engine.rctx, 120.0)


def test_low_soc_triggers_emergency_return_and_uav_lands_without_depleting(engine):
    """Fault injection (PRD 14 Phase 4 gate): force SoC low mid-flight."""
    a = _outbound(engine)
    floor = a.battery.model.floor_wh
    a.battery.soc_wh = reserve_floor_wh(a, engine.energy) + 0.5 * (a.battery.soc_wh - floor) * 0.15
    assert needs_emergency_return(a, engine.rctx, 120.0)
    assert emergency_return(a, engine.rctx, 120.0)
    assert a.rtb and a.uav.mode == "RTB" and a.stats.emergency_returns == 1
    target = a.plan.steps[-1].target_id
    _, samples = fly(a, 120.0, 3000, until=lambda ag: ag.uav.mode in ("QUEUED", "CHARGING"))
    assert not a.stats.depleted and a.alive
    assert min(s[3] for s in samples) > floor
    assert not a.airborne and a.station_id == target


def test_return_lands_at_offline_station_when_no_online_one_is_reachable(engine):
    a = _outbound(engine, secs=50)  # a few hundred metres out of B1, far from the rest
    floor = a.battery.model.floor_wh
    b1 = engine.world.stations["B1"]
    b1.online = False
    engine.stations.sync(b1)
    e_b1 = engine.oracle.fast(a.spec, a.uav.pos, engine.navigator.pad(a.id, b1)).energy_wh
    e_next = min(
        engine.oracle.fast(a.spec, a.uav.pos, engine.navigator.pad(a.id, st)).energy_wh
        for sid, st in engine.world.stations.items()
        if sid != "B1"
    )
    assert e_next > 2.5 * e_b1
    a.battery.soc_wh = floor + 2.0 * e_b1  # B1 (offline) reachable, no online station is
    assert emergency_return(a, engine.rctx, 50.0)
    assert a.plan.steps[-1].target_id == "B1"
    fly(a, 50.0, 3000, until=lambda ag: ag.uav.mode in ("QUEUED", "CHARGING"))
    assert not a.stats.depleted and not a.airborne and a.uav.mode == "QUEUED"
    soc = a.battery.soc_wh
    fly(a, 3120.0, 60, until=lambda _a: False)
    assert a.battery.soc_wh == soc  # waits on the pad without draining


def test_emergency_landing_when_no_station_is_reachable(engine):
    a = _outbound(engine)
    a.battery.soc_wh = a.battery.model.floor_wh + 8.0  # about a minute of flight
    assert emergency_return(a, engine.rctx, 120.0)
    assert a.stats.emergency_landings == 1 and a.plan.steps[-1].target_id == "LAND"
    fly(a, 120.0, 600)
    assert not a.airborne and not a.stats.depleted and a.alive


# --- collision avoidance ----------------------------------------------------------------


def _set(a, pos, vel):
    a.path_pos = pos
    a.uav.pos = pos
    a.uav.vel = vel


def test_head_on_pair_lower_id_climbs(engine):
    lo, hi = engine.agents["SCOUT-01"], engine.agents["SCOUT-02"]
    _set(lo, Vec3(3000, 3012.5, 90), Vec3(15, 0, 0))
    _set(hi, Vec3(3120, 3012.5, 90), Vec3(-15, 0, 0))
    conflicts = avoid_collisions(engine._order, engine.rctx, 0.0)
    assert conflicts and conflicts[0][0] == "SCOUT-01"
    assert lo.z_off_target == engine.cfg.agents.avoid_step_m
    assert hi.z_off_target == 0.0


def test_avoidance_offset_is_flown_and_removed(engine):
    a = engine.agents["SCOUT-01"]
    p = Vec3(a.uav.pos.x, a.uav.pos.y, 60.0)
    a.dispatch(plan(a.id, goto(engine, a, p), PlanStep("HOVER", None, (p,), 0, 400, 0, 0)), 0.0)
    fly(a, 0.0, 40, until=lambda _a: False)
    a.set_avoidance(20.0, 60.0)
    fly(a, 40.0, 10, until=lambda _a: False)
    assert a.uav.pos.z == pytest.approx(80.0)
    avoid_collisions(engine._order, engine.rctx, 61.0)  # hold expired
    fly(a, 61.0, 10, until=lambda _a: False)
    assert a.uav.pos.z == pytest.approx(60.0)


def test_climb_blocked_by_nfz_descends_instead(engine):
    lo, hi = engine.agents["SCOUT-01"], engine.agents["SCOUT-02"]
    # Under the helicopter corridor (z >= 90) while it is active.
    engine.world.hazards.t = 1500.0
    _set(lo, Vec3(5000, 8812.5, 80), Vec3(15, 0, 0))
    _set(hi, Vec3(5100, 8812.5, 80), Vec3(-15, 0, 0))
    avoid_collisions(engine._order, engine.rctx, 1500.0)
    assert lo.z_off_target == -engine.cfg.agents.avoid_step_m


# --- lost link ------------------------------------------------------------------------------


def test_lost_link_returns_after_timeout_in_transit(engine):
    a = _outbound(engine)
    timeout = engine.cfg.coordination.lost_link_timeout_s
    lost_link(a, False, engine.rctx, 120.0)
    lost_link(a, False, engine.rctx, 120.0 + timeout - 1)
    assert not a.rtb
    lost_link(a, False, engine.rctx, 120.0 + timeout)
    assert a.rtb and a.stats.lost_link_returns == 1


def test_lost_link_finishes_task_step_then_returns(engine):
    a = engine.agents["SCOUT-01"]
    task = engine.world.tasks["ASS-01"]
    p = engine.navigator.task_point(task.location)
    a.dispatch(
        plan(
            a.id, goto(engine, a, p, target=task.id), PlanStep("DO_TASK", task.id, (p,), 0, 0, 0, 0)
        ),
        0.0,
    )
    t, _ = fly(a, 0.0, 2000, until=lambda ag: ag.phase == "act")
    lost_link(a, False, engine.rctx, t)
    lost_link(a, False, engine.rctx, t + 31)
    assert a.return_after_step and not a.rtb
    t2, _ = fly(a, t, 400)
    assert engine.world.tasks["ASS-01"].status == "COMPLETED"
    assert a.idle and a.airborne
    lost_link(a, False, engine.rctx, t2)
    assert a.rtb


def test_link_restored_resets_timer(engine):
    a = _outbound(engine)
    lost_link(a, False, engine.rctx, 120.0)
    lost_link(a, True, engine.rctx, 125.0)
    assert a.disconnected_since is None
    assert math.isinf(a.avoid_until) or a.avoid_until <= 0
