"""KPI definitions (PRD 4.3) and the recorder's safety counters."""

import pytest

from uavsim.core.types import Vec3
from uavsim.metrics.kpis import TaskLedger, TaskRecord, latency_stats, pwc_now, task_kpis
from uavsim.metrics.recorder import Recorder, TickSample


def _rec(tid, prio, start=None, done=None, release=0.0, soft=100.0, kind="ASSESS", area=0.0):
    return TaskRecord(tid, kind, prio, release, soft, None, area, start_t=start, complete_t=done)


def test_task_kpis():
    led = TaskLedger()
    led.records = {
        "A": _rec("A", 5, start=30, done=90),
        "B": _rec("B", 5, start=60, done=200),  # late
        "C": _rec("C", 2),
        "D": _rec("D", 3, kind="SURVEY", area=100.0),
        "X": _rec("X", 4),
    }
    led.records["D"].progress, led.records["D"].coverage_plan = 0.5, 0.9
    led.records["X"].cancelled = True
    k = task_kpis(led)
    assert k["pwc"] == pytest.approx(10 / 15)
    assert k["critical_response_time_s"] == pytest.approx(45.0)
    assert k["deadline_satisfaction_rate"] == pytest.approx(1 / 4)
    assert k["survey_coverage"] == pytest.approx(0.45)
    assert k["tasks_released"] == 4 and k["tasks_cancelled"] == 1
    assert pwc_now(led) == pytest.approx(10 / 15)


def test_latency_stats():
    s = latency_stats([0.1, 0.2, 0.3])
    assert s["mean"] == pytest.approx(0.2) and s["max"] == 0.3 and s["n"] == 3
    assert latency_stats([])["mean"] is None


def _s(uid, pos):
    return TickSample(
        uid, pos, Vec3(0, 0, 0), 100.0, "TRANSIT", None, 0.0, True, 0.1, True, pos.z > 0.5
    )


def test_crossing_within_a_tick_is_a_collision_once():
    rec = Recorder(collision_m=5.0, separation_m=15.0)
    starts = {"A": Vec3(0, 0, 50), "B": Vec3(30, 0, 50)}
    ends = [_s("A", Vec3(30, 0, 50)), _s("B", Vec3(0, 0, 50))]  # swap places: met mid-tick
    rec.record_tick(1.0, 1.0, starts, ends, [], [], 0.0)
    assert rec.collisions == 1 and rec.separation_losses == 1
    starts = {"A": Vec3(30, 0, 50), "B": Vec3(0, 0, 50)}
    rec.record_tick(
        2.0, 1.0, starts, [_s("A", Vec3(31, 0, 50)), _s("B", Vec3(0, 0, 50))], [], [], 0.0
    )
    assert rec.collisions == 1  # no new encounter


def test_ground_pairs_and_far_pairs_do_not_count():
    rec = Recorder()
    starts = {"A": Vec3(0, 0, 0), "B": Vec3(1, 0, 0), "C": Vec3(500, 0, 60)}
    samples = [_s("A", Vec3(0, 0, 0)), _s("B", Vec3(1, 0, 0)), _s("C", Vec3(500, 0, 60))]
    rec.record_tick(1.0, 1.0, starts, samples, [], [], 0.0)
    assert rec.collisions == 0 and rec.separation_losses == 0


def test_reserve_violations_count_entries_and_connectivity():
    rec = Recorder()
    for v in (False, True, True, False, True):
        rec.reserve_state(0.0, "A", v)
    assert rec.reserve_violations == 2
    rec.record_tick(1.0, 1.0, {"A": Vec3(0, 0, 0)}, [_s("A", Vec3(0, 0, 0))], [], [], 0.0)
    assert rec.connectivity() == {"A": 1.0}
