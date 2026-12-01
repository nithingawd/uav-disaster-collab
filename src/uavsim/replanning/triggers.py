"""Replanning triggers (PRD 9.8, 10.9).

The engine collects what happened during a tick in ``Signals`` and asks
``should_replan`` what to do. The decision follows PRD 10.9, in order:

1. ``UAV_FAILURE``, ``STATION_OFFLINE`` / ``ONLINE`` / ``MOVE`` or a hazard that touches a
   planned path: ``FULL_OR_LOCAL`` (local repair, escalated by the manager).
2. A new (or raised) task at or above ``replanning.urgent_priority``: ``LOCAL_INSERT``.
3. A UAV whose SoC deviates from its plan by more than ``soc_deviation_threshold`` of
   capacity, or that finished a task more than ``eta_deviation_s`` early or late:
   ``LOCAL_REPAIR``.
4. ``batch_interval_s`` since the last batch round and lower-priority work pending:
   ``BATCH`` (PRD: ``LOCAL_INSERT`` of the batched tasks).
5. A comm mode switch: ``MODE_SWITCH``.

Extension (ADR 0020): a UAV that became available (idle, or its plan aborted by a
safety rule) gives ``AVAILABLE``, a round over the available UAVs only. That is the Phase
4-6 behaviour; batching it would leave UAVs idle for up to ``batch_interval_s``.
"""

from dataclasses import dataclass, field
from enum import StrEnum


class ReplanKind(StrEnum):
    """What a replanning round does (PRD 10.9)."""

    NONE = "NONE"
    FULL_OR_LOCAL = "FULL_OR_LOCAL"
    LOCAL_INSERT = "LOCAL_INSERT"
    LOCAL_REPAIR = "LOCAL_REPAIR"
    BATCH = "BATCH"
    MODE_SWITCH = "MODE_SWITCH"
    AVAILABLE = "AVAILABLE"


@dataclass
class Signals:
    """What happened since the last round.

    Attributes:
        critical: A critical event (PRD 10.9 first rule) that affects a plan.
        affected: UAVs whose plans a critical event touches.
        stake: Tasks a critical event put at stake (a failed UAV's tasks, the affected
            UAVs' tasks).
        urgent: New or raised tasks at or above the urgent priority.
        repair: UAVs with a SoC or ETA deviation.
        low: Lower-priority work is pending (served by the batch round).
        new_low: Lower-priority tasks that arrived (inserted by the next batch round).
        mode_switch: The comm mode changed for some UAV.
        available: A UAV became available.
        reasons: Event names, for the log.
    """

    critical: bool = False
    affected: set[str] = field(default_factory=set)
    stake: set[str] = field(default_factory=set)
    urgent: set[str] = field(default_factory=set)
    repair: set[str] = field(default_factory=set)
    low: bool = False
    new_low: set[str] = field(default_factory=set)
    mode_switch: bool = False
    available: bool = False
    reasons: set[str] = field(default_factory=set)

    def any(self) -> bool:
        """True if anything was signalled."""
        return bool(
            self.critical
            or self.urgent
            or self.repair
            or self.low
            or self.mode_switch
            or self.available
        )


def should_replan(
    sig: Signals, t: float, last_batch_t: float, batch_interval_s: float
) -> ReplanKind:
    """PRD 10.9 ``SHOULD_REPLAN`` on the collected signals."""
    if sig.critical:
        return ReplanKind.FULL_OR_LOCAL
    if sig.urgent:
        return ReplanKind.LOCAL_INSERT
    if sig.repair:
        return ReplanKind.LOCAL_REPAIR
    if sig.low and t - last_batch_t >= batch_interval_s - 1e-9:
        return ReplanKind.BATCH
    if sig.mode_switch:
        return ReplanKind.MODE_SWITCH
    if sig.available:
        return ReplanKind.AVAILABLE
    return ReplanKind.NONE
