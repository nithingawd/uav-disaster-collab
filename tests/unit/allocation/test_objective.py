"""PRD 8.3 objective terms and the incremental route evaluator."""

import math

import pytest
from alloc_helpers import allocate
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from uavsim.allocation.insertion import RouteKit
from uavsim.allocation.objective import ItemTerms, ObjectiveParams, objective_of
from uavsim.core.types import Task, TaskType, Vec3


def _task(priority: int, release: float = 0.0, soft: float = 1000.0) -> Task:
    return Task(
        "T", TaskType.ASSESS, priority, Vec3(0, 0, 30), None, frozenset(), release, soft, None, 60
    )


def test_weights_rates_and_reward():
    p = ObjectiveParams(weight_base=2.0, half_life_s=1800.0)
    assert [p.weight(_task(k)) for k in range(1, 6)] == [1, 2, 4, 8, 16]
    crit = _task(5, release=100.0)
    # a priority-5 task loses half its value in one half-life; priority 1 decays 16x slower
    assert p.reward(crit, 100.0) == pytest.approx(16.0)
    assert p.reward(crit, 1900.0) == pytest.approx(8.0)
    assert p.rate(_task(1)) == pytest.approx(p.rate(crit) / 16)
    assert p.reward(crit, 0.0) == pytest.approx(16.0)  # before release: full weight


def test_windowed_task_discounted_from_window_start():
    """ADR 0014: a task that cannot start before its window opens is discounted from
    ``max(release, window start)``, not from release."""
    p = ObjectiveParams(weight_base=2.0, half_life_s=1800.0)
    base = _task(5, release=100.0)
    relay = Task(
        "R",
        TaskType.RELAY,
        5,
        Vec3(0, 0, 90),
        None,
        frozenset(),
        100.0,
        5000.0,
        None,
        900,
        time_window=(1300.0, 2200.0),
    )
    assert p.reward(relay, 1300.0) == pytest.approx(16.0)  # starts as its window opens
    assert p.reward(relay, 3100.0) == pytest.approx(8.0)  # one half-life after the window
    assert p.reward(relay, 3100.0) == pytest.approx(p.reward(base, 1900.0))
    early = Task(
        "E",
        TaskType.RELAY,
        5,
        Vec3(0, 0, 90),
        None,
        frozenset(),
        500.0,
        5000.0,
        None,
        900,
        time_window=(200.0, 1100.0),
    )  # a window that opens before release: release still counts
    assert p.reward(early, 500.0) == pytest.approx(16.0)
    assert p.reward(early, 2300.0) == pytest.approx(8.0)


def test_lateness_and_horizon_penalty():
    p = ObjectiveParams(gamma_late=0.005, horizon_t=3600.0)
    t = _task(3, soft=1000.0)  # w = 4
    assert p.lateness(t, 900.0) == 0.0
    assert p.lateness(t, 1500.0) == pytest.approx(4 * 500.0)
    assert p.horizon_lateness(t) == pytest.approx(4 * 2600.0)
    assert p.unassigned_penalty([t, t]) == pytest.approx(0.005 * 2 * 4 * 2600.0)
    assert ObjectiveParams().horizon_lateness(t) == 0.0  # no horizon: no penalty


def test_objective_of_combines_terms():
    p = ObjectiveParams(alpha_energy=0.001, beta_wait=0.01, gamma_late=0.005, switch_penalty=0.5)
    terms = [ItemTerms(reward=10.0, energy_wh=100.0, wait_s=20.0, late=-50.0, switches=1)]
    assert objective_of(terms, p) == pytest.approx(10.0 - 0.1 - 0.2 + 0.25 - 0.5)


def test_serving_a_late_task_beats_leaving_it(small_engine):
    """With the horizon penalty, a feasible late task always raises J (ADR 0010)."""
    eng = small_engine("energy_aware_insertion", 0)
    snap, _ = allocate(eng)
    kit = RouteKit(eng.allocator.ctx, snap, eng.oracle, eng.energy, None)
    uav = snap.uavs["SCOUT-01"]
    late = next(t for t in snap.tasks.values() if t.type == TaskType.ASSESS)
    late = Task(**{**late.__dict__, "soft_deadline": -1000.0})
    kit.eval.tasks = {**kit.eval.tasks, late.id: late}
    item = kit.task_item(uav, late)
    assert item is not None
    st_ = kit.eval.evaluate(uav, [item], snap.t)
    assert st_.feasible and st_.value > 0


@settings(
    max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(data=st.data())
def test_resume_equals_full_walk(small_engine, data):
    """Prefix reuse (PRD 10.3) gives exactly the full walk's result."""
    eng = small_engine("energy_aware_insertion", data.draw(st.integers(0, 4)))
    snap, _ = allocate(eng)
    kit = RouteKit(eng.allocator.ctx, snap, eng.oracle, eng.energy, None)
    uav = snap.uavs[data.draw(st.sampled_from(sorted(snap.uavs)))]
    tasks = [t for t in snap.tasks.values() if t.required_caps <= uav.spec.capabilities]
    items = [i for i in (kit.task_item(uav, t) for t in tasks) if i is not None][:4]
    if not items:
        return
    base = kit.eval.evaluate(uav, items[:-1], snap.t)
    p = data.draw(st.integers(0, len(items) - 1))
    resumed = kit.eval.insert(base, items[-1], p)
    full = kit.eval.evaluate(uav, [*items[:-1][:p], items[-1], *items[:-1][p:]], snap.t)
    assert resumed.feasible == full.feasible
    if full.feasible:
        assert resumed.value == pytest.approx(full.value, rel=1e-9, abs=1e-9)
        assert resumed.report.final_t == pytest.approx(full.report.final_t)
        assert resumed.report.final_soc_wh == pytest.approx(full.report.final_soc_wh)
    else:
        assert math.isinf(resumed.value)
