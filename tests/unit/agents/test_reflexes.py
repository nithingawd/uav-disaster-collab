"""Local safety reflexes: emergency return, collision avoidance, lost link (PRD 9.9)."""

import math

import pytest
from agent_helpers import fly, goto, plan

from uavsim.agents.reflexes import (
    avoid_collisions,
    closest_approach,
    emergency_return,
    escape_hazard,
    land_back,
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


# --- Phase 5 reflex additions (ADR 0010) ----------------------------------------------------


def test_lower_id_below_the_other_descends_away(engine):
    """A UAV climbing out of a pad under a landing one must not climb into it."""
    lo, hi = engine.agents["SCOUT-01"], engine.agents["SCOUT-02"]
    _set(lo, Vec3(3000, 3012.5, 40), Vec3(0, 0, 3))  # climbing
    _set(hi, Vec3(3000, 3012.5, 46), Vec3(0, 0, -1))  # descending above it
    avoid_collisions(engine._order, engine.rctx, 10.0)
    assert lo.z_off_target == -engine.cfg.agents.avoid_step_m
    _set(lo, Vec3(3000, 3012.5, 52), Vec3(0, 0, -3))  # now above
    lo.set_avoidance(0.0, -math.inf)
    avoid_collisions(engine._order, engine.rctx, 11.0)
    assert lo.z_off_target == engine.cfg.agents.avoid_step_m


def test_land_back_after_an_abort_just_after_take_off(engine):
    a = engine.agents["SCOUT-01"]
    pad = a.uav.pos
    _set(a, Vec3(pad.x, pad.y, 6.0), Vec3(0, 0, 3))
    assert land_back(a, engine.rctx, 0.0)
    assert a.plan is not None and a.plan.steps[-1].waypoints[-1].z == 0.0
    fly(a, 0.0, 30)
    assert a.uav.pos.z == pytest.approx(0.0, abs=1e-6)
    _set(a, Vec3(pad.x, pad.y, 40.0), Vec3(0, 0, 0))
    a.abort_plan(30.0, "test")
    assert not land_back(a, engine.rctx, 30.0)  # too high: escape or replanning instead


def test_escape_flies_out_of_a_hazard(engine):
    a = engine.agents["SCOUT-01"]
    fire = next(iter(engine.world.hazards.fires.values()))
    inside = Vec3(fire.cx + 10.0, fire.cy, 90.0)
    _set(a, inside, Vec3(0, 0, 0))
    a.abort_plan(0.0, "test")
    assert engine.world.hazards.is_blocked(inside)
    assert escape_hazard(a, engine.rctx, 0.0)
    goal = a.plan.steps[0].waypoints[-1]
    assert not engine.world.hazards.is_blocked(goal, engine.cfg.routing.hazard_buffer_m)
    assert goal.z == pytest.approx(90.0)
    assert not escape_hazard(a, engine.rctx, 0.0)  # has a plan now


# --- route-aware avoidance and off-station take-off (ADR 0015) ------------------------------


def _flying(a, pos, vel, route):
    """Put ``a`` in the travel phase of a GOTO along ``route`` (path positions)."""
    _set(a, pos, vel)
    a.dispatch(plan(a.id, PlanStep("GOTO", "X", tuple(route), 0, 100, 0, 0)), 0.0)
    _set(a, pos, vel)
    assert a.phase == "travel"
    a.route = list(route)
    a.speed = math.hypot(vel.x, vel.y)


def test_avoidance_sees_a_conflict_after_a_route_turn(engine):
    """Seed 9 of phase6_comm_blackout: the other UAV heads away, then turns at its next
    waypoint and flies through the hovering UAV. Extrapolating its velocity misses that."""
    lo, hi = engine.agents["SCOUT-01"], engine.agents["SCOUT-02"]
    hover = Vec3(3100, 3012.5, 90)
    _set(lo, hover, Vec3(0, 0, 0))
    turn = Vec3(3070, 2972.5, 90)
    _flying(hi, Vec3(3060, 2972.5, 90), Vec3(12, 0, 0), [turn, Vec3(3130, 3052.5, 90)])
    d, _ = closest_approach(lo.uav.pos, lo.uav.vel, hi.uav.pos, hi.uav.vel, 6.0)
    assert d > engine.cfg.routing.min_separation_m  # the old test sees nothing
    conflicts = avoid_collisions(engine._order, engine.rctx, 0.0)
    assert conflicts and conflicts[0][:2] == ("SCOUT-01", "SCOUT-02")
    assert lo.z_off_target != 0.0


def test_avoidance_ignores_a_route_that_turns_away(engine):
    """The converse: velocity points at the hovering UAV, but the route turns away first."""
    lo, hi = engine.agents["SCOUT-01"], engine.agents["SCOUT-02"]
    _set(lo, Vec3(3100, 3012.5, 90), Vec3(0, 0, 0))
    turn = Vec3(3062, 3012.5, 90)
    _flying(hi, Vec3(3050, 3012.5, 90), Vec3(12, 0, 0), [turn, Vec3(3062, 2900, 90)])
    assert avoid_collisions(engine._order, engine.rctx, 0.0) == []


def test_take_off_away_from_any_station_is_spaced(engine):
    """Seed 28: two UAVs on the pads of a station that has since moved away took off in
    the same second. Departures with no station near are spaced by position."""
    a, b = engine.agents["SCOUT-01"], engine.agents["SCOUT-02"]
    far = Vec3(4000, 5000, 0)  # no station within the match radius
    assert engine.stations.near(far, 200.0) is None
    for ag, x in ((a, 0.0), (b, 25.0)):
        ag.path_pos = Vec3(far.x + x, far.y, 0.0)
        ag.uav.pos = ag.path_pos
        ag.route = [Vec3(far.x + x, far.y, 30.0)]
        ag._takeoff_cleared = False
    interval = engine.cfg.agents.departure_interval_s
    assert a._cleared_for_takeoff(100.0)
    assert not b._cleared_for_takeoff(100.0)
    assert not b._cleared_for_takeoff(100.0 + interval - 1)
    assert b._cleared_for_takeoff(100.0 + interval)


def test_avoiding_uav_holds_its_vertical_leg(engine):
    """Seed 28 after the first fix: a landing UAV told to climb away descended anyway,
    because its path kept descending under the offset. While avoiding, a UAV on a
    vertical leg holds its path altitude."""
    a = engine.agents["HEAVY-03"]
    p = Vec3(3000, 8000, 40.0)
    _flying(a, p, Vec3(0, 0, -3), [Vec3(p.x, p.y, 0.0)])
    a.set_avoidance(engine.cfg.agents.avoid_step_m, 20.0)
    fly(a, 0.0, 10, until=lambda _a: False)
    assert a.uav.pos.z == pytest.approx(p.z + engine.cfg.agents.avoid_step_m)
    fly(a, 10.0, 40, until=lambda _a: False)  # avoidance over: it lands
    a.set_avoidance(0.0, -math.inf)
    fly(a, 50.0, 60, until=lambda _a: False)
    assert a.uav.pos.z == pytest.approx(0.0)


# --- the other UAV holds a vertical leg toward the avoiding one (ADR 0017) -----------------


def _avoiding_below(engine, lo):
    """``lo`` cruising east at path altitude 60 m, already 20 m below it (avoiding)."""
    step = engine.cfg.agents.avoid_step_m
    _flying(lo, Vec3(3000, 3012.5, 60), Vec3(9, 0, 0), [Vec3(3100, 3012.5, 60)])
    lo.z_off = lo.z_off_target = -step
    lo.avoid_until = 100.0
    lo.uav.pos = Vec3(3000, 3012.5, 60 - step)


def test_landing_uav_holds_its_descent_onto_an_avoiding_uav(engine):
    """Seed 10 of phase5_acceptance (centralized EAI): RELAY-02 was avoiding 20 m below its
    path when VTOL-02 began landing on a pad under RELAY-02's track. RELAY-02's offset
    could not get away from a UAV descending onto it, and VTOL-02 (higher id) never
    reacted. The UAV that does not avoid holds a vertical leg that closes on the other."""
    lo, hi = engine.agents["SCOUT-01"], engine.agents["SCOUT-02"]
    _avoiding_below(engine, lo)
    top = Vec3(3030, 3012.5, 55)
    _flying(hi, top, Vec3(0, 0, -3), [Vec3(top.x, top.y, 0.0)])
    conflicts = avoid_collisions(engine._order, engine.rctx, 0.0)
    assert conflicts and conflicts[0][:2] == ("SCOUT-01", "SCOUT-02")
    fly(hi, 0.0, 5, until=lambda _a: False)
    assert hi.uav.pos.z == pytest.approx(top.z)
    # The hold ends with the conflict, like the offset: then it lands.
    avoid_collisions(engine._order, engine.rctx, 200.0)
    fly(hi, 200.0, 60, until=lambda _a: False)
    assert hi.uav.pos.z == pytest.approx(0.0)


def test_climb_away_from_an_avoiding_uav_is_not_held(engine):
    """A higher-id UAV whose vertical leg moves away from the avoiding UAV keeps going."""
    lo, hi = engine.agents["SCOUT-01"], engine.agents["SCOUT-02"]
    _avoiding_below(engine, lo)
    start = Vec3(3030, 3012.5, 45)
    _flying(hi, start, Vec3(0, 0, 3), [Vec3(start.x, start.y, 120.0)])
    assert avoid_collisions(engine._order, engine.rctx, 0.0)
    fly(hi, 0.0, 5, until=lambda _a: False)
    assert hi.uav.pos.z > start.z + 10


def test_descent_is_not_held_when_the_avoiding_uav_steps_toward_it(engine):
    """Seed 9 of phase6_full_connectivity (CBBA): SCOUT-01, below, could not step down,
    so it stepped up toward VTOL-01. VTOL-01's landing was held where SCOUT-01's offset
    took it, and they collided. The hold only applies when the avoider steps away."""
    lo, hi = engine.agents["SCOUT-01"], engine.agents["SCOUT-02"]
    step = engine.cfg.agents.avoid_step_m
    _flying(lo, Vec3(3000, 3012.5, 15), Vec3(9, 0, 0), [Vec3(3100, 3012.5, 15)])
    top = Vec3(3030, 3012.5, 35)
    _flying(hi, top, Vec3(0, 0, -3), [Vec3(top.x, top.y, 0.0)])
    conflicts = avoid_collisions(engine._order, engine.rctx, 0.0)
    assert conflicts and conflicts[0][:2] == ("SCOUT-01", "SCOUT-02")
    assert lo.z_off_target == step  # 15 m - 20 m is below ground: it steps up
    assert not hi.holds_vertical_leg()
    fly(hi, 0.0, 5, until=lambda _a: False)
    assert hi.uav.pos.z < top.z - 10


def test_escape_after_the_plan_finished_inside_a_new_hazard(engine):
    """Seed 11 of phase6_full_connectivity (CBBA): a fire appeared around SCOUT-03 as it
    finished its last step. The finished plan stays on the agent, so the escape reflex
    (which required ``plan is None``) never fired and the UAV hovered until it depleted."""
    a = engine.agents["SCOUT-01"]
    fire = next(iter(engine.world.hazards.fires.values()))
    inside = Vec3(fire.cx + 10.0, fire.cy, 90.0)
    _flying(a, inside, Vec3(0, 0, 0), [inside])
    a.step_idx = len(a.plan.steps)  # plan finished, kept on the agent
    assert a.idle and a.plan is not None
    assert escape_hazard(a, engine.rctx, 0.0)
