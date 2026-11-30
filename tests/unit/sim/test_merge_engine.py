"""Engine side of the plan merge (review findings I3, I4)."""

from pathlib import Path

import pytest

from uavsim.core.config import load_config
from uavsim.core.types import PlanStep, UAVPlan, Vec3
from uavsim.sim.runner import build_engine, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def eng():
    cfg = with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), "greedy_nearest"
    )
    return build_engine(cfg)


def _travel_plan(uid: str) -> UAVPlan:
    goto = PlanStep("GOTO", "ASS-01", (Vec3(1800, 2200, 60),), 0.0, 300.0, 5.0, 200.0)
    do = PlanStep("DO_TASK", "ASS-01", (Vec3(1800, 2200, 60),), 300.0, 360.0, 2.0, 198.0)
    return UAVPlan(uid, (goto, do))


def test_merge_never_touches_reflex_returns(eng):
    a = eng.agents["SCOUT-01"]
    a.dispatch(_travel_plan(a.id), 0.0, rtb=True)
    eng._plan_source[a.id] = "isolated"
    eng._merge(0.0, [a.id], {a.id: "gcs"})
    assert a.plan is not None and a.rtb


def test_merge_keeps_plans_the_gcs_made(eng):
    a = eng.agents["SCOUT-01"]
    a.dispatch(_travel_plan(a.id), 0.0)
    eng._plan_source[a.id] = "gcs"
    eng._merge(0.0, [a.id], {a.id: "gcs"})
    assert a.plan is not None and len(a.plan.steps) == 2


def test_merge_aborts_isolated_plan_still_travelling(eng):
    a = eng.agents["SCOUT-01"]
    a.dispatch(_travel_plan(a.id), 0.0)
    eng._plan_source[a.id] = "isolated"
    eng._merge(0.0, [a.id], {a.id: "gcs"})
    assert a.plan is None
