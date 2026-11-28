"""UAV mode finite-state machine (PRD 9.9).

``IDLE -> TRANSIT -> TASK -> TRANSIT -> QUEUED -> CHARGING -> ...``, plus ``RTB`` (a reflex
return to a station) and ``FAILED`` (terminal). The agent derives its mode from the step it
is executing and that step's phase (``mode_for``). ``check_transition`` rejects any change
the table below does not allow, so a logic error shows up as an exception, not as a
silently wrong log.
"""

from typing import Final, Literal

from uavsim.core.errors import UavsimError
from uavsim.core.types import PlanStepKind, UAVMode

StepPhase = Literal["travel", "wait", "act"]
"""``travel``: flying the step's waypoints. ``wait``: queued for a slot or holding for a
time window. ``act``: doing the step's action (task work, charging, a swap)."""

_ALL: Final[frozenset[UAVMode]] = frozenset(
    {"IDLE", "TRANSIT", "TASK", "CHARGING", "QUEUED", "RTB", "FAILED"}
)

TRANSITIONS: Final[dict[UAVMode, frozenset[UAVMode]]] = {
    "IDLE": _ALL,
    "TRANSIT": _ALL,
    "TASK": _ALL,
    # A UAV leaves the station queue for its slot, or gives up (offline, new plan).
    "QUEUED": frozenset({"QUEUED", "CHARGING", "IDLE", "TRANSIT", "TASK", "RTB", "FAILED"}),
    # Back to the queue when the station goes offline mid-charge.
    "CHARGING": frozenset({"CHARGING", "QUEUED", "IDLE", "TRANSIT", "TASK", "RTB", "FAILED"}),
    # A reflex return ends at the station: queue, charge, or land idle.
    "RTB": frozenset({"RTB", "QUEUED", "CHARGING", "IDLE", "FAILED"}),
    "FAILED": frozenset({"FAILED"}),
}


class ModeTransitionError(UavsimError):
    """An agent tried a mode change that the FSM does not allow."""


def check_transition(old: UAVMode, new: UAVMode) -> UAVMode:
    """Return ``new`` if ``old -> new`` is allowed.

    Raises:
        ModeTransitionError: Otherwise.
    """
    if new not in TRANSITIONS[old]:
        raise ModeTransitionError(f"illegal UAV mode change {old} -> {new}")
    return new


def mode_for(kind: PlanStepKind | None, phase: StepPhase, rtb: bool = False) -> UAVMode:
    """Mode while executing a step of ``kind`` in ``phase`` (``None`` = no step).

    ``rtb`` marks a reflex return (emergency or lost link): its travel is ``RTB``.
    """
    if kind is None:
        return "IDLE"
    if kind in ("CHARGE", "SWAP"):
        if phase == "travel":
            return "RTB" if rtb else "TRANSIT"
        return "QUEUED" if phase == "wait" else "CHARGING"
    if phase == "travel":
        if rtb:
            return "RTB"
        # Survey sweeps and orbits fly their waypoints as part of the task.
        return "TASK" if kind in ("DO_TASK", "PICKUP", "DROP") else "TRANSIT"
    if kind in ("DO_TASK", "PICKUP", "DROP"):
        return "TASK"
    return "IDLE"  # HOVER / LOITER hold
