"""KPIs of PRD 4.3, computed from the run's task ledger and per-UAV counters.

Definitions used here:
- **PWC** = ``sum(priority * completed) / sum(priority)`` over released, uncancelled tasks.
- **Critical response time** = mean ``start - release`` over priority-5 tasks that started.
  A task starts when its first action begins: a hover, a sweep, or a delivery pickup.
- **Deadline satisfaction** = share of released, uncancelled tasks completed by their soft
  deadline.
- **Battery depletion events** = UAVs whose SoC reached the usable floor in flight.
- **Reserve violations** = times a UAV fell below the reserve threshold while not heading to
  a charger. The threshold is ``EnergyManager.min_soc_wh`` at its position, sampled every
  ``agents.reflex_period_s``.
- **Energy per task** = fleet energy drawn (Wh) / tasks completed.
- **Charging queue wait** = mean wait for a slot (minutes) over all station visits.
- **Fleet utilisation** = seconds airborne in ``TASK`` mode / seconds airborne.
- **Replanning latency** = wall-clock time of each allocation call (``timing`` fields).
- **Survey coverage** = covered area / area over released SURVEY polygons.
  - Covered area = the share of the coverage route flown, times the route's planned
    coverage fraction, times the polygon area.
  - SAR coverage is reported alongside it.
- **Comm connectivity** = share of each live UAV's ticks with a comm path to a station.

Implicit relay tasks (made by the relay planner, Phase 6) are not mission tasks: they are
left out of every task KPI and count, and reported as ``implicit_relays_released`` /
``implicit_relays_completed`` (ADR 0013).
"""

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from uavsim.core.types import Task, TaskType


@dataclass
class TaskRecord:
    """Lifecycle of one task during a run."""

    id: str
    type: str
    priority: int
    release_t: float
    soft_deadline: float
    hard_deadline: float | None
    area_m2: float
    start_t: float | None = None
    complete_t: float | None = None
    status: str = "PENDING"
    uav: str | None = None
    cancelled: bool = False
    expired: bool = False
    progress: float = 0.0
    coverage_plan: float = 1.0
    releases: int = 0
    implicit: bool = False


@dataclass
class TaskLedger:
    """All tasks seen during a run, keyed by id (insertion = release order)."""

    records: dict[str, TaskRecord] = field(default_factory=dict)

    def observe(self, task: Task, implicit: bool = False) -> TaskRecord:
        """Record a released task (idempotent). ``implicit`` marks a planner-made task."""
        rec = self.records.get(task.id)
        if rec is None:
            area = float(task.geometry.area) if task.geometry is not None else 0.0
            rec = TaskRecord(
                task.id,
                str(task.type),
                task.priority,
                task.release_time,
                task.soft_deadline,
                task.hard_deadline,
                area,
            )
            self.records[task.id] = rec
        rec.priority = task.priority
        rec.implicit = rec.implicit or implicit
        return rec


def _mean(xs: list[float]) -> float | None:
    return float(np.mean(xs)) if xs else None


def task_kpis(ledger: TaskLedger) -> dict[str, Any]:
    """Task-based KPIs (PWC, response time, deadlines, coverage) and counts."""
    live = [r for r in ledger.records.values() if not r.cancelled and not r.implicit]
    done = [r for r in live if r.complete_t is not None]
    relays = [r for r in ledger.records.values() if r.implicit and not r.cancelled]
    total_p = sum(r.priority for r in live)
    pwc = sum(r.priority for r in done) / total_p if total_p else None
    crit = [r for r in live if r.priority == 5]
    resp = [r.start_t - r.release_t for r in crit if r.start_t is not None]
    on_time = [
        r for r in done if r.complete_t is not None and r.complete_t <= r.soft_deadline + 1e-9
    ]

    def coverage(kind: str) -> float | None:
        rs = [r for r in live if r.type == kind and r.area_m2 > 0]
        area = sum(r.area_m2 for r in rs)
        if area <= 0:
            return None
        return sum(r.area_m2 * r.progress * r.coverage_plan for r in rs) / area

    by_type: dict[str, dict[str, int]] = {}
    for r in live:
        d = by_type.setdefault(r.type, {"released": 0, "completed": 0})
        d["released"] += 1
        d["completed"] += int(r.complete_t is not None)
    return {
        "pwc": pwc,
        "critical_response_time_s": _mean(resp),
        "critical_response_times_s": resp,
        "critical_started": len(resp),
        "critical_released": len(crit),
        "deadline_satisfaction_rate": len(on_time) / len(live) if live else None,
        "survey_coverage": coverage(str(TaskType.SURVEY)),
        "sar_coverage": coverage(str(TaskType.SAR)),
        "tasks_released": len(live),
        "tasks_completed": len(done),
        "tasks_cancelled": sum(
            1 for r in ledger.records.values() if r.cancelled and not r.implicit
        ),
        "tasks_expired": sum(1 for r in live if r.expired),
        "task_releases": sum(r.releases for r in live),
        "by_type": dict(sorted(by_type.items())),
        "implicit_relays_released": len(relays),
        "implicit_relays_completed": sum(1 for r in relays if r.complete_t is not None),
    }


def pwc_now(ledger: TaskLedger) -> float:
    """Current PWC (0 when nothing has been released)."""
    live = [r for r in ledger.records.values() if not r.cancelled and not r.implicit]
    total = sum(r.priority for r in live)
    return sum(r.priority for r in live if r.complete_t is not None) / total if total else 0.0


def latency_stats(latencies_s: list[float]) -> dict[str, float | int | None]:
    """Mean, p95 and max of allocation wall-clock times (seconds)."""
    if not latencies_s:
        return {"mean": None, "p95": None, "max": None, "n": 0}
    a = np.asarray(latencies_s)
    return {
        "mean": float(a.mean()),
        "p95": float(np.percentile(a, 95)),
        "max": float(np.max(a)),
        "n": len(latencies_s),
    }
