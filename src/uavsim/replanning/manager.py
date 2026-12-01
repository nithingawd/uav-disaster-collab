"""Dynamic replanning manager (PRD 9.8): local repair first, escalated to a full replan.

Each tick the engine adds what happened to ``manager.signals`` and calls ``step``.

**Scope.** A round replans the available UAVs (idle, or topping up as the plan's last
step) plus a set of busy UAVs whose remaining work is released to the allocator. Their
plans are not frozen (``stability.frozen``) and they are past the minimum dwell:

| Decision | Busy UAVs in the local round |
|---|---|
| ``FULL_OR_LOCAL`` | the UAVs the event touches, and the nearest capable UAVs of its tasks |
| ``LOCAL_INSERT`` | the nearest capable UAVs of each urgent task |
| ``LOCAL_REPAIR`` | the deviating UAVs |
| ``BATCH`` | the nearest capable UAVs of each task batched since the last batch |
| ``MODE_SWITCH``, ``AVAILABLE`` | none |

"Nearest capable" is up to ``local_insert_uavs`` UAVs per task, chosen among the UAVs
that may be replanned. Deviating UAVs are released by every kind of round, so a deviation
that coincides with a higher-ranked event is not lost.

**Escalation.** After a ``FULL_OR_LOCAL``, ``LOCAL_INSERT`` or ``LOCAL_REPAIR`` round,
the tasks at stake are the event's tasks plus everything the local scope held. If more
than ``escalation_threshold`` of their priority weight is open and unassigned, a full
round follows in the same tick: every non-frozen busy UAV past its dwell (ADR 0020:
PRD 9.8 "objective degradation > 10 %", measured on the tasks at stake).

**Anytime.** Allocators already bound their own search (``alns.improve_budget_ms``,
``milp.time_limit_s``); background improvement between ticks is not implemented (ADR
0020).
"""

import time
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Protocol

from uavsim.core.config import ReplanningConfig
from uavsim.replanning.stability import churn
from uavsim.replanning.triggers import ReplanKind, Signals, should_replan


class ReplanHost(Protocol):
    """What the manager needs from the engine."""

    def replannable(self, t: float) -> frozenset[str]:
        """Busy UAVs that may be replanned now (not frozen, dwell passed)."""
        ...

    def nearest_capable(
        self, task_ids: Collection[str], k: int, among: frozenset[str]
    ) -> frozenset[str]:
        """Up to ``k`` nearest capable UAVs of ``among`` for each task."""
        ...

    def held_tasks(self, uav_ids: Collection[str]) -> frozenset[str]:
        """Open tasks in the remaining plans of ``uav_ids``."""
        ...

    def owners(self) -> dict[str, str]:
        """Task -> UAV for every assigned, open task whose UAV is alive."""
        ...

    def task_weight(self, task_id: str) -> float:
        """Priority weight of an open task (0 if it is closed)."""
        ...

    def run_round(self, t: float, busy: frozenset[str], kind: str) -> bool:
        """Allocate with ``busy`` released; False if no UAV could be planned."""
        ...


@dataclass(frozen=True)
class RoundRecord:
    """One replanning cycle (a local round, plus the full round if it escalated)."""

    t: float
    kind: str
    escalated: bool
    busy: int
    latency_s: float
    moved: int
    assigned: int
    reasons: tuple[str, ...]


@dataclass
class ReplanningManager:
    """Decides when and how widely to replan (module docstring)."""

    cfg: ReplanningConfig
    signals: Signals = field(default_factory=Signals)
    last_batch_t: float = -1e18
    rounds: list[RoundRecord] = field(default_factory=list)
    decisions: list[tuple[float, str]] = field(default_factory=list)
    batched: set[str] = field(default_factory=set)

    def step(self, t: float, host: ReplanHost) -> RoundRecord | None:
        """Run at most one replanning cycle at ``t``."""
        sig = self.signals
        self.batched |= sig.new_low
        kind = should_replan(sig, t, self.last_batch_t, self.cfg.batch_interval_s)
        if kind == ReplanKind.NONE:
            self.signals = Signals()
            return None
        self.decisions.append((t, str(kind)))
        busy: frozenset[str] = frozenset()
        stake: set[str] = set()
        t0 = time.perf_counter()
        if self.cfg.busy_replanning:
            free = host.replannable(t)
            k = self.cfg.local_insert_uavs
            if kind == ReplanKind.FULL_OR_LOCAL:
                # The touched UAVs, plus the nearest capable ones for work an event took
                # away from its UAV (a failed UAV's tasks, an evicted charge's tasks).
                near = host.nearest_capable(sig.stake | sig.urgent, k, free)
                busy = (free & frozenset(sig.affected)) | near
                stake = set(sig.stake) | set(sig.urgent)
            elif kind == ReplanKind.LOCAL_INSERT:
                busy = host.nearest_capable(sig.urgent, k, free)
                stake = set(sig.urgent)
            elif kind == ReplanKind.BATCH:
                busy = host.nearest_capable(self.batched, k, free)
            # Deviating UAVs ride along with whatever rule fired; their flag is consumed.
            busy |= free & frozenset(sig.repair)
            stake |= host.held_tasks(busy)
        before = host.owners()
        ran = host.run_round(t, busy, str(kind))
        escalated = False
        if self.cfg.busy_replanning and stake and self._degraded(stake, host):
            full = host.replannable(t)
            if full - busy:
                escalated = True
                ran = host.run_round(t, full, "FULL") or ran
        latency = time.perf_counter() - t0
        reasons = tuple(sorted(sig.reasons))
        if kind == ReplanKind.BATCH or ran:
            self.last_batch_t = t
            self.batched.clear()
        self.signals = Signals()
        if not ran:
            return None
        moved, assigned = churn(before, host.owners())
        rec = RoundRecord(t, str(kind), escalated, len(busy), latency, moved, assigned, reasons)
        self.rounds.append(rec)
        return rec

    def _degraded(self, stake: Collection[str], host: ReplanHost) -> bool:
        owners = host.owners()
        total = sum(host.task_weight(j) for j in stake)
        if total <= 0:
            return False
        lost = sum(host.task_weight(j) for j in stake if j not in owners)
        return lost / total > self.cfg.escalation_threshold

    def summary(self) -> dict[str, object]:
        """Round counts by kind, escalations and churn (PRD 9.8 acceptance)."""
        by_kind: dict[str, int] = {}
        for r in self.rounds:
            by_kind[r.kind] = by_kind.get(r.kind, 0) + 1
        ratios = [r.moved / r.assigned for r in self.rounds if r.assigned > 0]
        return {
            "rounds": len(self.rounds),
            "by_kind": by_kind,
            "escalations": sum(r.escalated for r in self.rounds),
            "churn_mean": sum(ratios) / len(ratios) if ratios else 0.0,
            "churn_max": max(ratios, default=0.0),
            "moved_tasks": sum(r.moved for r in self.rounds),
        }


def weight_of(priority: int, base: float) -> float:
    """``base^(p - 1)`` (PRD 8.1)."""
    return float(base ** (priority - 1))
