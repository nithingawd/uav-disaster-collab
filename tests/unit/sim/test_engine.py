"""Simulation engine: loop, task ledger, events, artefacts (PRD 6.3, 9.11)."""

import dataclasses
from pathlib import Path

import pytest

from uavsim.core.config import load_config
from uavsim.core.types import Event, EventType, TaskStatus, TaskType, Vec3
from uavsim.sim.runner import build_engine, run, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[3]


def _cfg(**kw):
    return with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), "greedy_nearest", **kw
    )


def test_uavs_start_on_distinct_pads():
    eng = build_engine(_cfg())
    pos = [a.uav.pos for a in eng._order]
    assert len(set(pos)) == len(pos) and all(p.z == 0 for p in pos)


def test_short_run_moves_fleet_and_tracks_tasks(tmp_path):
    res = run(_cfg(duration_s=600.0), out_dir=tmp_path, validate_plans=True)
    s = res.summary
    eng = res.engine
    assert eng.world.t == pytest.approx(600.0)
    assert s["counts"]["invalid_plans"] == 0 and s["counts"]["collisions"] == 0
    assert s["counts"]["allocations"] >= 1 and s["counts"]["plans_dispatched"] >= 13
    assert any(t.status == TaskStatus.IN_PROGRESS for t in eng.world.tasks.values())
    assert s["counts"]["airborne_s"] > 0
    for k in ("ticks.parquet", "events.jsonl", "plans.jsonl", "summary.json", "config.yaml"):
        assert (res.run_dir / k).is_file()


def test_failure_event_stops_agent_and_releases_its_task():
    eng = build_engine(_cfg())
    eng.run(200)
    a = next(x for x in eng._order if x.current_task_id())
    tid = a.current_task_id()
    eng.events.push(Event(eng.world.t, EventType.UAV_FAILURE, {"uav": a.id}))
    eng.tick()
    assert not a.alive and a.plan is None
    assert eng.world.tasks[tid].status in (
        TaskStatus.PENDING,
        TaskStatus.ASSIGNED,
        TaskStatus.IN_PROGRESS,
    )
    assert eng.tasks.owner.get(tid) != a.id


def test_cancel_event_stops_work_on_task():
    eng = build_engine(_cfg())
    eng.run(200)
    a = next(x for x in eng._order if x.current_task_id())
    tid = a.current_task_id()
    eng.events.push(Event(eng.world.t, EventType.TASK_CANCEL, {"task": tid}))
    eng.tick()
    assert a.current_task_id() != tid
    assert eng.ledger.records[tid].cancelled


def test_station_offline_is_synced_to_scheduler_and_runtime():
    eng = build_engine(_cfg())
    eng.events.push(Event(10.0, EventType.STATION_OFFLINE, {"station": "S1", "duration_s": 50}))
    eng.run(12)
    assert not eng.scheduler.station("S1").online and not eng.stations.station("S1").online
    eng.run(70)
    assert eng.scheduler.station("S1").online and eng.stations.station("S1").online


def _move_m1(eng, to=(3500.0, 7000.0, 0.0)):
    eng.world.stations["M1"].pos = Vec3(*to)
    eng._sync_stations(eng.world.t)


def test_station_move_evicts_uavs_on_its_pads():
    """The truck stops charging and sends its UAVs off when it relocates (ADR 0019)."""
    eng = build_engine(_cfg())
    eng.run(200)
    a = next(x for x in eng._order if x.alive and x.plan is not None)
    a.station_id, a.phase = "M1", "act"
    eng.stations.request("M1", a.id)
    _move_m1(eng)
    assert a.plan is None and a.station_id is None
    assert not eng.stations.holds_slot("M1", a.id)


def test_station_move_aborts_a_pending_pickup_there():
    """A plan that still has to load at the truck is aborted, so it replans to the new
    pickup point (ADR 0019)."""
    eng = build_engine(_cfg())
    eng.run(200)
    a = next(x for x in eng._order if x.alive and x.plan is not None)
    tid = "DEL-M"
    eng.world.tasks[tid] = dataclasses.replace(
        next(t for t in eng.world.tasks.values() if t.type == TaskType.DELIVERY),
        id=tid,
        pickup_station="M1",
        status=TaskStatus.PENDING,
    )
    steps = list(a.plan.steps)
    steps.append(dataclasses.replace(steps[-1], kind="PICKUP", target_id=tid))
    a.plan = dataclasses.replace(a.plan, steps=tuple(steps))
    _move_m1(eng)
    assert a.plan is None


def test_station_move_leaves_unrelated_plans_alone():
    """Only pickups still ahead are affected: a UAV whose plan has no PICKUP at the
    truck keeps flying."""
    eng = build_engine(_cfg())
    eng.run(200)
    flying = [x for x in eng._order if x.alive and x.plan is not None and x.airborne]
    plans = {x.id: x.plan for x in flying}
    _move_m1(eng)
    assert all(
        x.plan is plans[x.id]
        for x in flying
        if not any(s.target_id == "M1" for s in plans[x.id].steps[x.step_idx :])
    )


def test_outage_of_a_station_already_unusable_for_planning_still_triggers_a_replan():
    """A hazard had already taken S1 out of planning, but UAVs landed there are still
    swapping. The real outage evicts them, so it is a critical event (PRD 10.9)."""
    eng = build_engine(_cfg())
    eng.run(200)
    a = next(x for x in eng._order if x.alive and x.plan is not None)
    a.station_id, a.phase = "S1", "act"
    eng.stations.request("S1", a.id)
    eng._station_ok = lambda *_a, **_k: False  # a hazard covers S1
    eng._sync_stations(eng.world.t)
    assert not eng.scheduler.station("S1").online
    eng.replanner.signals = type(eng.replanner.signals)()
    eng.world.stations["S1"].online = False
    eng._sync_stations(eng.world.t)
    sig = eng.replanner.signals
    assert sig.critical
    assert a.id in sig.affected
