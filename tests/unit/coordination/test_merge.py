"""Plan merge when an isolated group rejoins the GCS (PRD 9.7, ADR 0013 D8)."""

from uavsim.coordination.merge import AgentView, merge_plans
from uavsim.core.types import PlanStep, UAVPlan


def _step(kind: str, target: str | None, t0: float) -> PlanStep:
    return PlanStep(kind, target, (), t0, t0 + 60.0, 1.0, 100.0)  # type: ignore[arg-type]


def _view(
    uid: str,
    steps: list[PlanStep],
    idx: int = 0,
    working: str | None = None,
    charging: bool = False,
) -> AgentView:
    return AgentView(uid, UAVPlan(uid, tuple(steps)), idx, working, charging)


def test_merge_keeps_in_progress_and_truncates_rest():
    v = _view(
        "U1",
        [_step("DO_TASK", "T1", 0), _step("GOTO", "T2", 60), _step("DO_TASK", "T2", 120)],
        working="T1",
    )
    d = merge_plans([v], [])
    assert d.truncate == {"U1"} and d.abort == frozenset()
    assert d.release["U1"] == {"T2"}


def test_merge_keeps_charge_in_progress():
    v = _view("U1", [_step("CHARGE", "B1", 0), _step("DO_TASK", "T2", 120)], charging=True)
    d = merge_plans([v], [])
    assert d.truncate == {"U1"} and d.release["U1"] == {"T2"}


def test_merge_aborts_uav_still_travelling():
    v = _view("U1", [_step("GOTO", "T1", 0), _step("DO_TASK", "T1", 60)])
    d = merge_plans([v], [])
    assert d.abort == {"U1"} and d.truncate == frozenset()
    assert d.release["U1"] == {"T1"}


def test_merge_ignores_finished_plans():
    v = _view("U1", [_step("DO_TASK", "T1", 0)], idx=1)
    d = merge_plans([v], [])
    assert d.abort == frozenset() and d.truncate == frozenset() and d.release == {}


def test_merge_duplicate_claim_in_progress_wins():
    mine = _view("U2", [_step("DO_TASK", "T1", 0)], working="T1")
    theirs = _view("U1", [_step("GOTO", "T1", 0), _step("DO_TASK", "T1", 30)])
    d = merge_plans([mine], [theirs])
    assert d.contested == {"T1": "U2"}


def test_merge_duplicate_claim_earliest_start_then_lower_id():
    a = _view("U3", [_step("DO_TASK", "T1", 100)], working="T1")
    b = _view("U2", [_step("DO_TASK", "T1", 50)], working="T1")
    assert merge_plans([a, b], []).contested == {"T1": "U2"}  # earlier start
    c = _view("U4", [_step("DO_TASK", "T1", 50)], working="T1")
    assert merge_plans([c, b], []).contested == {"T1": "U2"}  # tie: lower id


def test_merge_keeps_delivery_in_progress_through_its_drop():
    """Review C2: holding at PICKUP must keep the DROP, or the delivery is lost."""
    steps = [
        _step("PICKUP", "D1", 0),
        _step("GOTO", "D1", 60),
        _step("DROP", "D1", 120),
        _step("GOTO", "T2", 180),
        _step("DO_TASK", "T2", 240),
    ]
    d = merge_plans([_view("U1", steps, working="D1")], [])
    assert d.truncate == {"U1"} and d.keep_through["U1"] == 2
    assert d.release["U1"] == {"T2"}


def test_merge_keeps_payload_on_board_until_drop():
    """Review C2: travelling between PICKUP (done) and DROP keeps the DROP (no abort)."""
    steps = [
        _step("PICKUP", "D1", 0),
        _step("GOTO", "D1", 60),
        _step("DROP", "D1", 120),
        _step("DO_TASK", "T2", 240),
    ]
    d = merge_plans([_view("U1", steps, idx=1)], [])
    assert d.abort == frozenset() and d.truncate == {"U1"}
    assert d.keep_through["U1"] == 2 and d.release["U1"] == {"T2"}
