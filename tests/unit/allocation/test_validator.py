"""PlanValidator (PRD 8.4, 15): every rule rejects a plan that breaks it."""

from dataclasses import replace
from pathlib import Path

import pytest

from uavsim.allocation import validate_plan
from uavsim.core.config import load_config
from uavsim.core.types import Plan, PlanStep, UAVPlan, Vec3
from uavsim.sim.runner import build_engine, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def ctx():
    cfg = with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), "greedy_nearest"
    )
    eng = build_engine(cfg)
    snap = eng.world.snapshot()
    # DEL-01 is released at T+20 min; include it so the payload and deadline rules apply.
    return eng, replace(snap, tasks={**snap.tasks, "DEL-01": eng.world.tasks["DEL-01"]})


P = Vec3(2000.0, 2000.0, 60.0)


def _plan(*ups: UAVPlan, meta=None) -> Plan:
    return Plan(0.0, "test", {u.uav_id: u for u in ups}, frozenset(), 0.0, meta or {})


def _task_plan(uid: str, tid: str, soc: float, t0=0.0, t1=100.0, kind="DO_TASK") -> UAVPlan:
    return UAVPlan(
        uid,
        (
            PlanStep("GOTO", tid, (P,), t0, t0 + 1, 1.0, soc),
            PlanStep(kind, tid, (P,), t0 + 1, t1, 1.0, soc),
        ),
    )


def _rules(v):
    return {x.rule for x in v}


def test_valid_plan_has_no_violations(ctx):
    eng, snap = ctx
    assert validate_plan(_plan(_task_plan("SCOUT-01", "ASS-01", 200.0)), snap, eng.energy) == []


def test_plan_validator_rejects_infeasible_energy(ctx):
    """Key invariant 3 (PRD 15): a plan predicting SoC below the reserve floor fails."""
    eng, snap = ctx
    v = validate_plan(_plan(_task_plan("SCOUT-01", "ASS-01", 20.0)), snap, eng.energy)
    assert "energy" in _rules(v)
    forced = _plan(_task_plan("SCOUT-01", "ASS-01", 20.0), meta={"forced_charge": ["SCOUT-01"]})
    assert "energy" not in _rules(validate_plan(forced, snap, eng.energy))


def test_capability_and_payload(ctx):
    eng, snap = ctx
    assert "capability" in _rules(
        validate_plan(_plan(_task_plan("SCOUT-01", "REL-01", 200.0)), snap, eng.energy)
    )
    assert "payload" in _rules(
        validate_plan(
            _plan(_task_plan("SCOUT-01", "DEL-01", 200.0, kind="PICKUP")), snap, eng.energy
        )
    )


def test_single_assignment(ctx):
    eng, snap = ctx
    plan = _plan(_task_plan("SCOUT-01", "ASS-01", 200.0), _task_plan("SCOUT-02", "ASS-01", 200.0))
    assert "single_assignment" in _rules(validate_plan(plan, snap, eng.energy))


def test_hard_deadline(ctx):
    eng, snap = ctx
    late = _task_plan("HEAVY-01", "DEL-01", 900.0, 2000.0, 2500.0, kind="DROP")  # hard 2400
    assert "hard_deadline" in _rules(validate_plan(_plan(late), snap, eng.energy))


def test_timing_and_waypoints(ctx):
    eng, snap = ctx
    up = _task_plan("SCOUT-01", "ASS-01", 200.0, 50.0, 10.0)
    assert "timing" in _rules(validate_plan(_plan(up), snap, eng.energy))
    bad = UAVPlan("SCOUT-01", (replace(up.steps[0], waypoints=()),))
    assert "waypoints" in _rules(validate_plan(_plan(bad), snap, eng.energy))


def test_only_limits_the_per_uav_rules(ctx):
    eng, snap = ctx
    plan = _plan(_task_plan("SCOUT-01", "ASS-01", 20.0), _task_plan("SCOUT-02", "ASS-02", 200.0))
    assert validate_plan(plan, snap, eng.energy, only=["SCOUT-02"]) == []
