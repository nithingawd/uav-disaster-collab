"""Replanning triggers (PRD 10.9) and plan stability rules (PRD 9.8)."""

from dataclasses import dataclass, field

import pytest

from uavsim.core.types import PlanStep, TaskStatus, UAVPlan, Vec3
from uavsim.replanning.stability import churn, dwell_ok, frozen
from uavsim.replanning.triggers import ReplanKind, Signals, should_replan


def _decide(sig: Signals, t: float = 100.0, last: float = 90.0) -> ReplanKind:
    return should_replan(sig, t, last, 30.0)


def test_decision_order_follows_prd_10_9():
    assert _decide(Signals()) == ReplanKind.NONE
    assert _decide(Signals(available=True)) == ReplanKind.AVAILABLE
    assert _decide(Signals(mode_switch=True, available=True)) == ReplanKind.MODE_SWITCH
    assert _decide(Signals(low=True)) == ReplanKind.NONE  # batch not due
    assert _decide(Signals(low=True), last=60.0) == ReplanKind.BATCH
    assert _decide(Signals(low=True, repair={"U"})) == ReplanKind.LOCAL_REPAIR
    assert _decide(Signals(repair={"U"}, urgent={"T"})) == ReplanKind.LOCAL_INSERT
    assert _decide(Signals(critical=True, urgent={"T"})) == ReplanKind.FULL_OR_LOCAL


def test_batch_needs_pending_work():
    assert _decide(Signals(), last=0.0) == ReplanKind.NONE


@dataclass
class _Agent:
    id: str = "U1"
    payload: float = 0.0
    plan: UAVPlan | None = None
    step_idx: int = 0
    phase: str = "travel"
    rtb: bool = False
    alive: bool = True
    idle: bool = False
    uav: object = field(init=False)

    def __post_init__(self) -> None:
        self.uav = type("U", (), {"payload_kg": self.payload})()

    @property
    def step(self) -> PlanStep | None:
        if self.plan is None or self.step_idx >= len(self.plan.steps):
            return None
        return self.plan.steps[self.step_idx]

    def interruptible(self) -> bool:
        return self.idle


def _plan(kind: str, target: str | None = "T1") -> UAVPlan:
    step = PlanStep(kind, target, (Vec3(0, 0, 50),), 0.0, 10.0, 100.0, 1.0)  # type: ignore[arg-type]
    return UAVPlan("U1", (step,))


@pytest.mark.parametrize(
    ("agent", "status", "reflex", "expected"),
    [
        (_Agent(plan=_plan("GOTO", None)), None, False, False),
        (_Agent(plan=_plan("DO_TASK")), TaskStatus.ASSIGNED, False, False),
        (_Agent(plan=_plan("DO_TASK")), TaskStatus.IN_PROGRESS, False, True),
        (_Agent(plan=_plan("DROP"), payload=2.0), TaskStatus.IN_PROGRESS, False, True),
        (_Agent(plan=_plan("CHARGE", "S1"), phase="act"), None, False, True),
        (_Agent(plan=_plan("CHARGE", "S1")), None, False, False),
        (_Agent(plan=_plan("GOTO", None), rtb=True), None, False, True),
        (_Agent(plan=_plan("GOTO", None)), None, True, True),
        (_Agent(plan=_plan("CHARGE", "S1"), phase="act", idle=True), None, False, False),
    ],
)
def test_frozen_work(agent, status, reflex, expected):
    assert frozen(agent, lambda _tid: status, reflex) is expected


def test_charge_at_an_offline_station_is_not_frozen():
    a = _Agent(plan=_plan("CHARGE", "S1"), phase="wait")
    assert frozen(a, lambda _tid: None, False)
    assert not frozen(a, lambda _tid: None, False, station_down=True)
    loaded = _Agent(plan=_plan("SWAP", "S1"), phase="wait", payload=2.0)
    assert frozen(loaded, lambda _tid: None, False, station_down=True)


def test_min_dwell():
    assert dwell_ok("U1", 100.0, {}, 20.0)
    assert not dwell_ok("U1", 100.0, {"U1": 90.0}, 20.0)
    assert dwell_ok("U1", 110.0, {"U1": 90.0}, 20.0)


def test_churn_counts_moved_and_dropped_tasks():
    before = {"A": "U1", "B": "U1", "C": "U2", "D": "U3"}
    after = {"A": "U1", "B": "U2", "C": "U2"}  # B moved, D dropped
    assert churn(before, after) == (2, 4)
    assert churn({}, after) == (0, 0)
