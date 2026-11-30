"""Plan merge when UAVs of an isolated group rejoin the GCS group (PRD 9.7, ADR 0013 D8).

The GCS keeps work already under way and re-auctions everything else:

- A rejoining UAV whose current step is a task it has started, or a charge or swap in
  progress, keeps that step: the rest of its plan is cut (``truncate``). A delivery in
  hand (picking up, or payload on board) is kept through its DROP (``keep_through``).
- A rejoining UAV that is only travelling drops its whole plan (``abort``).
- The tasks of the dropped steps are released to PENDING (``release``), and the next
  central allocation re-auctions them.
- A task claimed by several UAVs (two groups planned it during the split) stays with a
  UAV that has it in progress. Among those, the earliest planned start wins, then the
  lower id. ``contested`` records the winner. The losers never execute it, because the
  engine's execution guard refuses a task another UAV has in progress.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from uavsim.core.types import UAVPlan

_TASK_STEPS = ("DO_TASK", "PICKUP", "DROP")


@dataclass(frozen=True)
class AgentView:
    """What the merge needs to know about one UAV."""

    uav_id: str
    plan: UAVPlan | None
    step_idx: int
    in_progress_task: str | None
    """Task of the current step if its work has started, else ``None``."""
    charging: bool
    """At a station for the current CHARGE / SWAP step."""


@dataclass(frozen=True)
class MergeDecision:
    """What to do with the rejoining UAVs' plans."""

    truncate: frozenset[str] = frozenset()
    keep_through: Mapping[str, int] = field(default_factory=dict)
    """Index of the last step each truncated UAV keeps."""
    abort: frozenset[str] = frozenset()
    release: Mapping[str, frozenset[str]] = field(default_factory=dict)
    contested: Mapping[str, str] = field(default_factory=dict)


def _tasks(plan: UAVPlan, start: int) -> list[tuple[str, float]]:
    """``(task, planned start)`` of the task steps from ``start`` on (first occurrence)."""
    seen: dict[str, float] = {}
    for s in plan.steps[start:]:
        if s.kind in _TASK_STEPS and s.target_id and s.target_id not in seen:
            seen[s.target_id] = s.eta_start
    return list(seen.items())


def _in_hand_drop(v: AgentView) -> int | None:
    """Index of the DROP of a delivery this UAV is picking up or carrying, if any."""
    assert v.plan is not None
    steps = v.plan.steps
    for k in range(v.step_idx, len(steps)):
        s = steps[k]
        if s.kind != "DROP" or not s.target_id:
            continue
        tid = s.target_id
        pick = next(
            (i for i in range(k) if steps[i].kind == "PICKUP" and steps[i].target_id == tid), None
        )
        if pick is None:
            continue
        if pick < v.step_idx or (pick == v.step_idx and v.in_progress_task == tid):
            return k
    return None


def merge_plans(rejoining: Sequence[AgentView], others: Sequence[AgentView]) -> MergeDecision:
    """Decide how the rejoining UAVs' plans are merged into the GCS plan."""
    truncate: set[str] = set()
    keep_through: dict[str, int] = {}
    abort: set[str] = set()
    release: dict[str, frozenset[str]] = {}
    for v in sorted(rejoining, key=lambda v: v.uav_id):
        if v.plan is None or v.step_idx >= len(v.plan.steps):
            continue
        drop = _in_hand_drop(v)
        keep = v.in_progress_task is not None or v.charging or drop is not None
        last = max(v.step_idx, drop if drop is not None else v.step_idx)
        kept = {s.target_id for s in v.plan.steps[v.step_idx : last + 1] if s.target_id}
        dropped = {tid for tid, _ in _tasks(v.plan, last + 1 if keep else v.step_idx)}
        if keep:
            dropped -= kept
            truncate.add(v.uav_id)
            keep_through[v.uav_id] = last
        else:
            abort.add(v.uav_id)
        if dropped:
            release[v.uav_id] = frozenset(dropped)
    claims: dict[str, list[tuple[float, str]]] = {}
    for v in [*rejoining, *others]:
        if v.in_progress_task is None or v.plan is None:
            continue
        eta = next(
            (s.eta_start for s in v.plan.steps[v.step_idx :] if s.target_id == v.in_progress_task),
            v.plan.steps[min(v.step_idx, len(v.plan.steps) - 1)].eta_start,
        )
        claims.setdefault(v.in_progress_task, []).append((eta, v.uav_id))
    for v in others:
        if v.plan is None:
            continue
        for tid, _ in _tasks(v.plan, v.step_idx):
            if tid in claims and v.in_progress_task != tid:
                claims[tid].append((float("inf"), v.uav_id))
    contested = {tid: min(c)[1] for tid, c in sorted(claims.items()) if len(c) > 1}
    return MergeDecision(frozenset(truncate), keep_through, frozenset(abort), release, contested)
