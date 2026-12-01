"""Phase 7: every event type of PRD 7.2 is handled end to end by the replanning manager.

Each test runs the default scenario a little, injects one event, and checks the
replanning decision, its effect on the plans, and that every new plan passes the
validator.
"""

from pathlib import Path
from typing import Any

import pytest

from uavsim.agents.uav_agent import plan_task_ids
from uavsim.core.config import load_config
from uavsim.core.geometry import dist3
from uavsim.core.types import Event, EventType, TaskStatus, Vec3
from uavsim.sim.engine import SimEngine
from uavsim.sim.runner import build_engine, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[2]
T0 = 300.0


def _engine(t0: float = T0, seed: int = 1, **kw: Any) -> SimEngine:
    cfg = with_overrides(load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), seed=seed)
    if kw:
        cfg = cfg.model_copy(update=kw)
    eng = build_engine(cfg, validate_plans=True)
    eng.run(t0)
    return eng


def _inject(eng: SimEngine, etype: EventType, **payload: Any) -> None:
    eng.events.push(Event(eng.world.t, etype, payload))
    eng.tick()


def _rounds(eng: SimEngine, since: float) -> list[Any]:
    return [r for r in eng.replanner.rounds if r.t >= since - 1e-9]


def _decided(eng: SimEngine, since: float) -> list[str]:
    return [k for t, k in eng.replanner.decisions if t >= since - 1e-9]


def _ok(eng: SimEngine) -> None:
    assert eng._invalid_plans == 0
    assert eng.rec.collisions == 0
    assert not any(a.stats.depleted for a in eng._order)


def _owner(eng: SimEngine, tid: str) -> str | None:
    return next((a.id for a in eng._order if a.alive and tid in plan_task_ids(a.plan)), None)


def _busy_agent(eng: SimEngine):
    return next(
        a
        for a in eng._order
        if a.alive and a.plan is not None and a.airborne and plan_task_ids(a.plan, a.step_idx)
    )


def _task(tid: str, pos: Vec3, priority: int, t: float) -> dict[str, Any]:
    return {
        "id": tid,
        "type": "ASSESS",
        "priority": priority,
        "pos": [pos.x, pos.y],
        "release": t,
        "soft_deadline": t + 900,
    }


def test_task_arrival_urgent_is_inserted_at_once():
    eng = _engine()
    t = eng.world.t
    p = _busy_agent(eng).uav.pos
    _inject(eng, EventType.TASK_ARRIVAL, task=_task("NEW-1", Vec3(p.x + 300, p.y, 0), 5, t))
    (r,) = _rounds(eng, t)
    assert r.kind == "LOCAL_INSERT" and "TASK_URGENT" in r.reasons
    assert eng.world.tasks["NEW-1"].status == TaskStatus.ASSIGNED
    _ok(eng)


def test_task_arrival_low_priority_waits_for_the_batch():
    eng = _engine()
    t = eng.world.t
    p = _busy_agent(eng).uav.pos
    _inject(eng, EventType.TASK_ARRIVAL, task=_task("NEW-2", Vec3(p.x + 300, p.y, 0), 1, t))
    assert all(r.kind != "LOCAL_INSERT" for r in _rounds(eng, t))
    eng.run(t + eng.cfg.replanning.batch_interval_s + 1)
    assert "BATCH" in _decided(eng, t)
    assert "NEW-2" not in eng.replanner.batched  # inserted by the batch round
    _ok(eng)


def test_task_cancel_stops_work_and_frees_the_uav():
    eng = _engine()
    a = _busy_agent(eng)
    tid = plan_task_ids(a.plan, a.step_idx)[0]
    _inject(eng, EventType.TASK_CANCEL, task=tid)
    assert _owner(eng, tid) is None
    assert eng.ledger.records[tid].cancelled
    _ok(eng)


def test_priority_change_to_urgent_triggers_local_insert():
    eng = _engine()
    t = eng.world.t
    pending = sorted(
        k for k, v in eng.world.visible_tasks().items() if v.status == TaskStatus.PENDING
    )
    if not pending:
        p = _busy_agent(eng).uav.pos
        _inject(eng, EventType.TASK_ARRIVAL, task=_task("NEW-3", Vec3(p.x + 300, p.y, 0), 1, t))
        pending = ["NEW-3"]
        t = eng.world.t
    _inject(eng, EventType.PRIORITY_CHANGE, task=pending[0], priority=5)
    assert eng.world.tasks[pending[0]].priority == 5
    assert any(r.kind == "LOCAL_INSERT" for r in _rounds(eng, t))
    _ok(eng)


def _fire_on_path(eng: SimEngine) -> tuple[str, Vec3]:
    """A UAV and a point 600 m ahead on its planned path."""
    for a in eng._order:
        if not (a.alive and a.airborne and a.route and plan_task_ids(a.plan, a.step_idx)):
            continue
        p, q = a.uav.pos, a.route[-1]
        d = ((q.x - p.x) ** 2 + (q.y - p.y) ** 2) ** 0.5
        if d > 1200:
            f = 600 / d
            return a.id, Vec3(p.x + f * (q.x - p.x), p.y + f * (q.y - p.y), 0)
    pytest.skip("no long leg in flight")


def _no_plan_crosses(eng: SimEngine, fire_id: str) -> None:
    f = eng.world.hazards.fires[fire_id]
    for a in eng._order:
        if not a.alive or a.plan is None or a.rtb:
            continue
        pts = [a.uav.pos, *a.route]
        for i in range(len(pts) - 1):
            p, q = pts[i], pts[i + 1]
            dx, dy = q.x - p.x, q.y - p.y
            len2 = dx * dx + dy * dy or 1e-9
            u = max(0.0, min(1.0, ((f.cx - p.x) * dx + (f.cy - p.y) * dy) / len2))
            cx, cy = p.x + u * dx, p.y + u * dy
            assert (cx - f.cx) ** 2 + (cy - f.cy) ** 2 > f.radius_m**2, a.id


def test_hazard_add_on_a_planned_path_replans_and_repairs():
    eng = _engine()
    t = eng.world.t
    _uid, c = _fire_on_path(eng)
    repairs = eng._repairs
    _inject(eng, EventType.HAZARD_ADD, kind="fire", id="FIRE-T", center=[c.x, c.y], radius=150)
    # the leg being flown is repaired at the grid refresh; later legs are replanned
    assert eng._repairs > repairs or "FULL_OR_LOCAL" in _decided(eng, t)
    _no_plan_crosses(eng, "FIRE-T")
    _ok(eng)


def test_hazard_update_growing_onto_a_path_replans():
    eng = _engine()
    uid, c = _fire_on_path(eng)
    a = eng.agents[uid]
    p = a.uav.pos
    dx, dy = c.x - p.x, c.y - p.y
    n = (dx * dx + dy * dy) ** 0.5
    off = Vec3(c.x - 450 * dy / n, c.y + 450 * dx / n, 0)  # 450 m beside the path
    _inject(eng, EventType.HAZARD_ADD, kind="fire", id="FIRE-U", center=[off.x, off.y], radius=5)
    _inject(eng, EventType.HAZARD_UPDATE, id="FIRE-U", radius=600)
    assert eng.world.hazards.fires["FIRE-U"].radius_m == 600
    # every route clears the grown fire: repaired, replanned or already clear
    _no_plan_crosses(eng, "FIRE-U")
    _ok(eng)


def test_hazard_remove_clears_the_hazard_and_keeps_plans_valid():
    eng = _engine()
    _inject(eng, EventType.HAZARD_ADD, kind="fire", id="FIRE-R", center=[9000, 9000], radius=100)
    _inject(eng, EventType.HAZARD_REMOVE, id="FIRE-R")
    assert "FIRE-R" not in eng.world.hazards.fires
    eng.run(eng.world.t + 60)
    _ok(eng)


def test_uav_failure_tasks_reallocated_within_one_cycle():
    """Phase 7 acceptance: all non-completed tasks of a failed UAV are reallocated within
    one replanning cycle."""
    eng = _engine()
    a = _busy_agent(eng)
    held = [j for j in plan_task_ids(a.plan, a.step_idx) if eng.tasks.is_open(j)]
    t = eng.world.t
    _inject(eng, EventType.UAV_FAILURE, uav=a.id)
    (r,) = _rounds(eng, t)
    assert r.kind == "FULL_OR_LOCAL" and "UAV_FAILURE" in r.reasons
    for j in held:
        owner = _owner(eng, j)
        assert owner is not None and owner != a.id, j
    _ok(eng)


def _booked_at(eng: SimEngine, sid: str) -> list[str]:
    return [
        a.id
        for a in eng._order
        if a.alive
        and a.plan is not None
        and any(
            s.kind in ("CHARGE", "SWAP") and s.target_id == sid for s in a.plan.steps[a.step_idx :]
        )
        and not (a.station_id == sid and a.phase != "travel")
    ]


def test_station_offline_reroutes_every_booked_uav_with_zero_depletion():
    """Phase 7 acceptance: a station outage reroutes all UAVs with reservations there,
    with zero depletion."""
    eng = _engine(t0=900.0)
    sid = max(eng.world.stations, key=lambda s: len(_booked_at(eng, s)))
    booked = _booked_at(eng, sid)
    t = eng.world.t
    _inject(eng, EventType.STATION_OFFLINE, station=sid, duration_s=1200)
    assert _decided(eng, t)[0] == "FULL_OR_LOCAL"
    assert _booked_at(eng, sid) == []
    for uid in booked:
        a = eng.agents[uid]
        assert a.plan is not None or a.rtb or a.idle, uid  # rerouted, or replanned next
    eng.run(t + 900)
    _ok(eng)


def test_station_online_returns_capacity_and_replans():
    eng = _engine()
    _inject(eng, EventType.STATION_OFFLINE, station="S1")
    t = eng.world.t
    _inject(eng, EventType.STATION_ONLINE, station="S1")
    assert eng.scheduler.station("S1").online
    assert "FULL_OR_LOCAL" in _decided(eng, t)
    _ok(eng)


def test_station_move_replans_and_moves_pickups():
    eng = _engine()
    t = eng.world.t
    _inject(eng, EventType.STATION_MOVE, station="M1", to=[3500, 7000, 0])
    assert eng.scheduler.station("M1").pos == Vec3(3500, 7000, 0)
    assert "FULL_OR_LOCAL" in _decided(eng, t)
    assert _booked_at(eng, "M1") == [] or all(
        eng.agents[u].plan is not None for u in _booked_at(eng, "M1")
    )
    _ok(eng)


def test_comm_blackout_splits_groups_and_replans():
    eng = _engine()

    def far(a) -> float:
        return min(dist3(a.uav.pos, st.pos) for st in eng.world.stations.values())

    a = max((x for x in eng._order if x.alive and x.airborne), key=far)
    p = a.uav.pos
    r = 1500.0
    box = [[p.x - r, p.y - r], [p.x + r, p.y - r], [p.x + r, p.y + r], [p.x - r, p.y + r]]
    t = eng.world.t
    _inject(eng, EventType.COMM_BLACKOUT, polygon=box, duration_s=600)
    eng.run(t + 30)
    assert eng._mode_switches >= 1
    assert _decided(eng, t)
    _ok(eng)


def test_wind_change_is_absorbed_by_replanning():
    eng = _engine()
    t = eng.world.t
    _inject(eng, EventType.WIND_CHANGE, mean_mps=[8, 0], turbulence_sigma=1.0)
    assert eng.world.wind.sigma == 1.0
    eng.run(t + 600)
    assert _rounds(eng, t)
    _ok(eng)


def test_route_repair_uses_the_repair_planner():
    """A fire across the leg being flown is repaired with D* Lite (Phase 7 task 2)."""
    eng = _engine()
    _uid, c = _fire_on_path(eng)
    before = eng.navigator.repair_calls
    _inject(eng, EventType.HAZARD_ADD, kind="fire", id="FIRE-D", center=[c.x, c.y], radius=150)
    eng.run(eng.world.t + 30)
    assert eng.cfg.routing.repair_planner == "dstar_lite"
    assert eng.navigator.repair_calls > before
    _no_plan_crosses(eng, "FIRE-D")
    _ok(eng)


@pytest.mark.slow
def test_every_scripted_event_gets_a_valid_plan_within_the_latency_kpi():
    """Phase 7 acceptance on the default scenario (seed 1)."""
    eng = _engine(t0=0.0)
    eng.run()
    _ok(eng)
    kpi = 2.0  # PRD 4.3, centralized
    must = {
        EventType.TASK_ARRIVAL,
        EventType.UAV_FAILURE,
        EventType.STATION_OFFLINE,
        EventType.STATION_MOVE,
    }
    by_t = {r.t: r for r in eng.replanner.rounds}
    for e in eng.world.scenario.events:
        r = by_t.get(float(e.t))
        if e.type in must:
            assert r is not None, f"no replanning cycle for {e.type} at t={e.t}"
        if r is not None:
            assert r.latency_s <= kpi, (e.type, e.t, r.latency_s)
    assert eng.replanner.summary()["churn_mean"] <= 0.20
