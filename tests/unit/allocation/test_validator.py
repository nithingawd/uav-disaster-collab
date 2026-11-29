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


def _task_plan(
    uid: str, tid: str, soc: float, t0=0.0, t1=100.0, kind="DO_TASK", start=250.0
) -> UAVPlan:
    """GOTO then a task step; the SoC chain starts at ``start`` (a full SCOUT)."""
    return UAVPlan(
        uid,
        (
            PlanStep("GOTO", tid, (P,), t0, t0 + 1, start - soc - 1.0, soc + 1.0),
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


# --- Phase 5 rules ---------------------------------------------------------------------


def test_soc_chain(ctx):
    eng, snap = ctx
    up = _task_plan("SCOUT-01", "ASS-01", 200.0)
    broken = UAVPlan("SCOUT-01", (up.steps[0], replace(up.steps[1], soc_after_wh=150.0)))
    assert "soc_chain" in _rules(validate_plan(_plan(broken), snap, eng.energy))


def test_dynamic_reserve_and_terminal(ctx):
    """Far from every station, the fixed floor is not enough: the dynamic reserve (energy
    home x 1.3 + margin) and the terminal check both fail."""
    eng, snap = ctx
    far = Vec3(5500.0, 9800.0, 60.0)
    bm_floor = 250.0 * 0.1 + 0.05 * 250.0  # floor + the reserve's fixed part
    soc = bm_floor + 1.0
    up = UAVPlan(
        "SCOUT-01",
        (PlanStep("GOTO", "ASS-01", (P, far), 0.0, 600.0, 250.0 - soc, soc),),
    )
    rules = _rules(validate_plan(_plan(up), snap, eng.energy))
    assert {"reserve", "terminal"} <= rules and "energy" not in rules


def test_drop_without_pickup(ctx):
    eng, snap = ctx
    up = _task_plan("HEAVY-01", "DEL-01", 900.0, kind="DROP", start=1000.0)
    assert "payload" in _rules(validate_plan(_plan(up), snap, eng.energy))


def _charge_plan(uid: str, sid: str, t0: float, start_soc: float, cap: float, kind="CHARGE"):
    return UAVPlan(
        uid,
        (PlanStep(kind, sid, (P,), t0, t0 + 4000.0, start_soc - cap, cap),),
    )


def test_station_capacity_and_swap_inventory(ctx):
    eng, snap = ctx
    s1 = [_charge_plan(f"SCOUT-0{i}", "S1", 0.0, 250.0, 250.0) for i in range(1, 4)]
    # zero-length charges (already full) take no slot; give them real work instead
    s1 = [
        UAVPlan(u.uav_id, (replace(u.steps[0], energy_wh=-150.0, soc_after_wh=250.0),)) for u in s1
    ]
    plan = _plan(*s1)
    assert "station_capacity" in _rules(validate_plan(plan, snap, eng.energy))  # 3 > 2 slots
    assert "station_capacity" not in _rules(
        validate_plan(plan, snap, eng.energy, check_capacity=False)
    )
    swaps = [
        UAVPlan(uid, (PlanStep("SWAP", "B1", (P,), 0.0, 120.0, 100.0 - 250.0, 250.0),))
        for uid in ("SCOUT-01", "SCOUT-02", "SCOUT-03", "SCOUT-04", "SCOUT-05", "SCOUT-06")
    ] + [UAVPlan("HEAVY-01", (PlanStep("SWAP", "B1", (P,), 0.0, 120.0, -500.0, 1000.0),))]
    assert "swap_inventory" in _rules(validate_plan(_plan(*swaps), snap, eng.energy))  # 7 > 6


def test_charge_time(ctx):
    eng, snap = ctx
    short = UAVPlan("SCOUT-01", (PlanStep("CHARGE", "B1", (P,), 0.0, 60.0, 100.0 - 250.0, 250.0),))
    assert "charge_time" in _rules(validate_plan(_plan(short), snap, eng.energy))


def test_relay_window(ctx):
    eng, snap = ctx
    w0, w1 = snap.tasks["REL-01"].time_window or (0.0, 0.0)
    late = _task_plan("RELAY-01", "REL-01", 400.0, w0 + 300.0, w1 + 300.0, start=500.0)
    assert "relay_window" in _rules(validate_plan(_plan(late), snap, eng.energy))
    on_time = _task_plan("RELAY-01", "REL-01", 400.0, w0 - 1.0, w1, start=500.0)
    assert "relay_window" not in _rules(validate_plan(_plan(on_time), snap, eng.energy))


def test_airspace(ctx):
    eng, snap = ctx
    a, b = Vec3(6000.0, 4000.0, 60.0), Vec3(7000.0, 4000.0, 60.0)  # through NFZ-HOSP
    up = UAVPlan("SCOUT-01", (PlanStep("GOTO", "ASS-01", (P, a, b), 0.0, 300.0, 10.0, 240.0),))
    assert "airspace" in _rules(
        validate_plan(_plan(up), snap, eng.energy, hazards=eng.world.hazards)
    )
    assert "airspace" not in _rules(validate_plan(_plan(up), snap, eng.energy))
