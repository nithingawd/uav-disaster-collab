"""UAV agent: kinematics, energy, task semantics, charging (PRD 9.9)."""

import math

import pytest
from agent_helpers import fly, goto, plan

from uavsim.agents.fsm import ModeTransitionError, check_transition, mode_for
from uavsim.core.types import PlanStep, TaskStatus, Vec3


def _agent(engine, uid="SCOUT-01"):
    return engine.agents[uid]


# --- FSM ---------------------------------------------------------------------------------


def test_mode_for_maps_steps_and_phases():
    assert mode_for(None, "travel") == "IDLE"
    assert mode_for("GOTO", "travel") == "TRANSIT"
    assert mode_for("GOTO", "travel", rtb=True) == "RTB"
    assert mode_for("DO_TASK", "travel") == "TASK"  # survey sweep
    assert mode_for("DO_TASK", "act") == "TASK"
    assert mode_for("CHARGE", "wait") == "QUEUED"
    assert mode_for("SWAP", "act") == "CHARGING"


def test_fsm_rejects_leaving_failed_and_rtb_to_transit():
    with pytest.raises(ModeTransitionError):
        check_transition("FAILED", "IDLE")
    with pytest.raises(ModeTransitionError):
        check_transition("RTB", "TRANSIT")
    assert check_transition("CHARGING", "QUEUED") == "QUEUED"


# --- kinematics and energy -----------------------------------------------------------------


def test_goto_respects_kinematic_limits_and_matches_plan(engine):
    a = _agent(engine)
    goal = Vec3(2512.5, 2512.5, 90.0)
    step = goto(engine, a, goal)
    a.dispatch(plan(a.id, step), 0.0)
    soc0 = a.battery.soc_wh
    t_end, samples = fly(a, 0.0, 2000)
    assert a.idle and math.dist(a.uav.pos, step.waypoints[-1]) < 1e-6
    spec, acc = a.spec, engine.cfg.agents.max_accel_mps2
    prev = 0.0
    for _, _, vel, _, _, speed in samples:
        assert math.hypot(vel.x, vel.y) <= spec.max_speed + 1e-6
        assert abs(vel.z) <= spec.climb_rate + 1e-6
        assert speed - prev <= acc * 1.0 + 1e-6
        prev = speed
    planned_t = step.eta_end - step.eta_start
    used = soc0 - a.battery.soc_wh
    assert abs(t_end - planned_t) <= 0.1 * planned_t
    assert abs(used - step.energy_wh) <= 0.1 * step.energy_wh
    assert a.stats.energy_wh == pytest.approx(used)


def test_ground_hold_draws_no_energy(engine):
    a = _agent(engine)
    soc = a.battery.soc_wh
    fly(a, 0.0, 30, until=lambda _a: False)
    assert a.battery.soc_wh == soc and not a.airborne


def test_hover_draws_energy(engine):
    a = _agent(engine)
    p = Vec3(a.uav.pos.x, a.uav.pos.y, 60.0)
    a.dispatch(plan(a.id, goto(engine, a, p), PlanStep("HOVER", None, (p,), 0, 60, 0, 0)), 0.0)
    _, samples = fly(a, 0.0, 300)
    hover_soc = [s[3] for s in samples if s[4] == "IDLE"]
    assert a.idle and a.battery.soc_wh < a.battery.model.capacity_wh
    assert len(hover_soc) >= 2 and hover_soc[-1] < hover_soc[0]


# --- task semantics -----------------------------------------------------------------------------


def test_assess_hovers_for_duration_and_completes(engine):
    a = _agent(engine)
    task = engine.world.tasks["ASS-01"]
    p = engine.navigator.task_point(task.location)
    a.dispatch(
        plan(
            a.id, goto(engine, a, p, target=task.id), PlanStep("DO_TASK", task.id, (p,), 0, 0, 0, 0)
        ),
        0.0,
    )
    _, samples = fly(a, 0.0, 3000)
    assert task.status == TaskStatus.COMPLETED
    rec = engine.ledger.records[task.id]
    assert rec.complete_t - rec.start_t == pytest.approx(task.duration_est, abs=1.0)
    assert sum(1 for s in samples if s[4] == "TASK") >= task.duration_est - 1


def test_delivery_picks_up_then_drops_payload(engine):
    a = engine.agents["HEAVY-01"]  # landed on its B1 pad, the DEL-01 pickup
    task = engine.world.tasks["DEL-01"]
    pick = engine.navigator.pad(a.id, engine.world.stations["B1"])
    assert a.uav.pos == pick
    drop = engine.navigator.task_point(task.location)
    to_drop = engine.navigator.plan(pick, drop, a.spec, 0.0, task.payload_kg)
    steps = (
        PlanStep("PICKUP", task.id, (pick,), 0, 0, 0, 0),
        PlanStep("GOTO", task.id, to_drop.waypoints, 0, 0, 0, 0),
        PlanStep("DROP", task.id, (drop,), 0, 0, 0, 0),
    )
    a.dispatch(plan(a.id, *steps), 0.0)
    t, _ = fly(a, 0.0, 60, until=lambda ag: ag.uav.payload_kg > 0)
    assert a.uav.payload_kg == pytest.approx(task.payload_kg)
    assert t == pytest.approx(task.duration_est / 2, abs=1.0)
    assert task.status == TaskStatus.IN_PROGRESS
    fly(a, t, 3000)
    assert a.uav.payload_kg == 0.0
    assert task.status == TaskStatus.COMPLETED
    assert math.dist(a.uav.pos, drop) < 1e-6


def test_relay_waits_for_window_then_holds_to_window_end(engine):
    a = engine.agents["RELAY-01"]
    task = engine.world.tasks["REL-03"]  # window [2700, 3600]
    p = engine.navigator.task_point(task.location)
    t0 = 2000.0
    a.dispatch(
        plan(a.id, goto(engine, a, p, t0, task.id), PlanStep("DO_TASK", task.id, (p,), 0, 0, 0, 0)),
        t0,
    )
    fly(a, t0, 2500)
    rec = engine.ledger.records[task.id]
    assert rec.start_t == pytest.approx(2700.0, abs=1.0)
    assert rec.complete_t == pytest.approx(3600.0, abs=1.0)
    assert task.status == TaskStatus.COMPLETED


def test_survey_sweep_flies_route_and_reports_progress(engine):
    from uavsim.allocation.base import AllocationContext, PlanBuilder

    a = _agent(engine)
    task = engine.world.tasks["SUR-01"]
    snap = engine.world.snapshot()
    b = PlanBuilder(
        AllocationContext(engine.cfg, engine.navigator), engine.oracle, engine.energy, snap
    )
    pts, frac = b.coverage_route(a.spec, task)
    assert frac >= 0.95
    a.dispatch(
        plan(
            a.id, goto(engine, a, pts[0], 0, task.id), PlanStep("DO_TASK", task.id, pts, 0, 0, 0, 0)
        ),
        0.0,
    )
    _, samples = fly(a, 0.0, 4000)
    assert task.status == TaskStatus.COMPLETED
    assert engine.ledger.records[task.id].progress == pytest.approx(1.0)
    alt = engine.cfg.routing.coverage.survey_altitude_m
    sweep_z = [s[1].z for s in samples if s[4] == "TASK"]
    assert sweep_z and max(abs(z - alt) for z in sweep_z) < 1e-6


def test_cancelled_task_steps_are_skipped(engine):
    a = _agent(engine)
    task = engine.world.tasks["ASS-01"]
    p = engine.navigator.task_point(task.location)
    engine.world.cancelled_task_ids.add(task.id)
    a.dispatch(
        plan(
            a.id, goto(engine, a, p, target=task.id), PlanStep("DO_TASK", task.id, (p,), 0, 0, 0, 0)
        ),
        0.0,
    )
    assert a.idle and engine.ledger.records[task.id].start_t is None


# --- charging ------------------------------------------------------------------------------------


def _charge_plan(engine, a, sid, kind="CHARGE"):
    st = engine.world.stations[sid]
    pad = engine.navigator.pad(a.id, st)
    return plan(a.id, PlanStep(kind, sid, (pad,), 0, 0, 0, a.battery.model.capacity_wh))


def test_charge_queues_for_a_slot_then_charges_cc_cv(engine):
    a = _agent(engine)
    st = engine.stations
    sid = "B1"
    for i in range(engine.world.stations[sid].slots):  # fill every slot
        assert st.request(sid, f"OTHER-{i}")
    a.battery.soc_wh = 100.0
    a.dispatch(_charge_plan(engine, a, sid), 0.0)
    fly(a, 0.0, 5, until=lambda _a: False)
    assert a.uav.mode == "QUEUED" and st.queue_length(sid) == 1
    st.release(sid, "OTHER-0")
    t, _ = fly(a, 5.0, 4000)
    assert a.battery.soc_wh == pytest.approx(a.battery.model.capacity_wh)
    bm = a.battery.model
    expect = bm.charge_time_s(100.0, bm.capacity_wh, engine.world.stations[sid].charge_power_w)
    assert t - 6.0 == pytest.approx(expect, abs=2.0)
    assert a.stats.queue_waits_s and a.stats.queue_waits_s[0] >= 4.0


def test_swap_takes_swap_time_and_a_spare_pack(engine):
    a = _agent(engine)
    sid = "B1"
    spare = engine.stations.spare_packs(sid)
    a.battery.soc_wh = 80.0
    a.dispatch(_charge_plan(engine, a, sid, "SWAP"), 0.0)
    t, _ = fly(a, 0.0, 600)
    assert t == pytest.approx(engine.world.stations[sid].swap_time_s, abs=1.0)
    assert a.battery.soc_wh == a.battery.model.capacity_wh
    assert engine.stations.spare_packs(sid) == spare - 1


def test_station_outage_mid_charge_keeps_uav_landed_and_resumes(engine):
    a = _agent(engine)
    sid = "B1"
    a.battery.soc_wh = 100.0
    a.dispatch(_charge_plan(engine, a, sid), 0.0)
    fly(a, 0.0, 10, until=lambda _a: False)
    assert a.uav.mode == "CHARGING"
    st = engine.world.stations[sid]
    st.online = False
    engine.stations.sync(st)
    soc = a.battery.soc_wh
    fly(a, 10.0, 100, until=lambda _a: False)
    assert a.uav.mode == "QUEUED" and not a.airborne and a.battery.soc_wh == soc
    st.online = True
    engine.stations.sync(st)
    fly(a, 110.0, 4000)
    assert a.battery.soc_wh == pytest.approx(a.battery.model.capacity_wh)


# --- plan merge (Phase 6) -------------------------------------------------------------------


def _two_task_plan(engine, a):
    t1, t2 = engine.world.tasks["ASS-01"], engine.world.tasks["ASS-02"]
    s1 = goto(engine, a, t1.location, target="ASS-01")
    do1 = PlanStep("DO_TASK", "ASS-01", (t1.location,), s1.eta_end, s1.eta_end + 60, 1.0, 0.0)
    s2 = goto(engine, a, t2.location, t=s1.eta_end + 60, target="ASS-02")
    do2 = PlanStep("DO_TASK", "ASS-02", (t2.location,), s2.eta_end, s2.eta_end + 60, 1.0, 0.0)
    a.dispatch(plan(a.id, s1, do1, s2, do2), 0.0)
    for tid in ("ASS-01", "ASS-02"):
        engine.tasks.assign(tid, a.id)
    assert t2.status == TaskStatus.ASSIGNED
    return t1, t2


def test_truncate_after_current_releases_future_tasks(engine):
    a = _agent(engine)
    t1, t2 = _two_task_plan(engine, a)
    a.truncate_after_current(0.0, "merge")
    assert len(a.plan.steps) == 1 and a.step_idx == 0
    assert t1.status == TaskStatus.PENDING and t2.status == TaskStatus.PENDING


def test_expired_task_not_resurrected_by_merge(engine):
    a = _agent(engine)
    _, t2 = _two_task_plan(engine, a)
    t2.status = TaskStatus.EXPIRED
    a.truncate_after_current(0.0, "merge")
    assert t2.status == TaskStatus.EXPIRED


def test_truncate_after_index_keeps_steps_through_it(engine):
    a = _agent(engine)
    t1, t2 = _two_task_plan(engine, a)
    a.truncate_after(1, 0.0, "merge")  # keep GOTO + DO_TASK of ASS-01
    assert len(a.plan.steps) == 2
    assert t1.status == TaskStatus.ASSIGNED and t2.status == TaskStatus.PENDING


def test_departure_slot_does_not_override_a_new_pad_hazard(engine):
    a = _agent(engine)
    p = a.path_pos
    a.route = [Vec3(p.x, p.y, 90)]
    assert a._cleared_for_takeoff(0)
    engine.actx.no_takeoff = lambda pos: pos == p
    assert not a._cleared_for_takeoff(1)
