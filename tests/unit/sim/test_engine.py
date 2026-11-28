"""Simulation engine: loop, task ledger, events, artefacts (PRD 6.3, 9.11)."""

from pathlib import Path

import pytest

from uavsim.core.config import load_config
from uavsim.core.types import Event, EventType, TaskStatus
from uavsim.sim.engine import ReplanTrigger
from uavsim.sim.runner import build_engine, run, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[3]


def _cfg(**kw):
    return with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), "greedy_nearest", **kw
    )


def test_trigger():
    tr = ReplanTrigger(30.0)
    assert not tr.should_replan(0.0, any_available=False)
    assert tr.should_replan(0.0, True)
    tr.done(0.0)
    assert not tr.should_replan(10.0, True) and tr.should_replan(30.0, True)
    tr.dirty = True
    assert tr.should_replan(11.0, True)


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
