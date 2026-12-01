"""Plan stability (PRD 9.8 anti-churn).

- **Switching penalty.** The objective already charges ``switch_penalty`` for every task
  that moves away from its UAV in the previous plan (``allocation/objective.py``). The
  manager passes the executing plans as the previous plan, so it applies to busy UAVs too.
- **Frozen work.** A UAV is not replanned while it works on a task (``IN_PROGRESS``),
  carries a payload, charges or queues (unless that is its plan's last step: then it is
  simply available), or flies a safety reflex (return, landing, escape). A charge or
  queue at a station that went offline is not frozen and skips the dwell (ADR 0021).
- **Minimum dwell.** A busy UAV is not replanned within ``min_dwell_s`` of its last
  dispatch. Idle UAVs are always available.
- **Churn** of one round: the share of the tasks assigned before the round (to a UAV that
  is still alive) that end the round with another UAV or none (ADR 0020).
"""

from collections.abc import Callable, Mapping
from typing import Protocol

from uavsim.core.types import PlanStep, TaskStatus, UAVPlan, UAVState

_TASK_STEPS = ("DO_TASK", "PICKUP", "DROP")


class AgentLike(Protocol):
    """What the stability rules read from a UAV agent."""

    id: str
    uav: UAVState
    plan: UAVPlan | None
    step_idx: int
    rtb: bool

    @property
    def phase(self) -> str:
        """``travel``, ``wait`` or ``act``."""
        ...

    @property
    def alive(self) -> bool:
        """Not failed or depleted."""
        ...

    @property
    def step(self) -> PlanStep | None:
        """The step being executed."""
        ...

    def interruptible(self) -> bool:
        """Idle, or charging as the plan's last step."""
        ...


def frozen(
    a: AgentLike,
    status: Callable[[str], TaskStatus | None],
    reflex: bool,
    station_down: bool = False,
) -> bool:
    """True if ``a``'s current plan must not be replaced (see the module docstring).

    ``station_down``: the station of ``a``'s charge or swap is offline, so waiting there
    protects no work (ADR 0021).
    """
    if not a.alive or a.rtb or reflex:
        return True
    if a.interruptible():
        return False
    if a.uav.payload_kg > 0:
        return True
    s = a.step
    if s is None:
        return False
    if s.kind in ("CHARGE", "SWAP"):
        return a.phase in ("wait", "act") and not station_down
    if s.kind in _TASK_STEPS and s.target_id:
        return status(s.target_id) == TaskStatus.IN_PROGRESS
    return False


def dwell_ok(uid: str, t: float, last_dispatch: Mapping[str, float], min_dwell_s: float) -> bool:
    """``min_dwell_s`` has passed since ``uid``'s last dispatch."""
    last = last_dispatch.get(uid)
    return last is None or t - last >= min_dwell_s - 1e-9


def churn(before: Mapping[str, str], after: Mapping[str, str]) -> tuple[int, int]:
    """``(moved, assigned)``: tasks of ``before`` (task -> UAV) whose UAV differs in
    ``after`` (missing counts as moved), and the size of ``before``."""
    moved = sum(1 for tid, uid in before.items() if after.get(tid) != uid)
    return moved, len(before)
