"""Relay planning end to end on comm_blackout (PRD 10.8, 14 Phase 6)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_coordination_modes import engine


@pytest.mark.slow
def test_relay_planning_creates_tasks_in_blackout() -> None:
    eng = engine("hybrid", relay_planning=True, relay_role=True)
    eng.run(3600.0)
    planned = [e for e in eng.rec.events if e["type"] == "RELAY_PLANNED"]
    assert planned
    s = eng.summary()
    assert s["coordination"]["implicit_relays"] == len(planned)
    ids = {e["task"] for e in planned}
    assigned = {e["task"] for e in eng.rec.events if e["type"] == "TASK_START" and e["task"] in ids}
    assert assigned
    assert s["counts"]["invalid_plans"] == 0 and s["kpis"]["battery_depletion_events"] == 0


@pytest.mark.slow
def test_relay_planning_off_creates_nothing() -> None:
    eng = engine("hybrid", relay_planning=False)
    eng.run(1200.0)
    assert not [e for e in eng.rec.events if e["type"] == "RELAY_PLANNED"]


@pytest.mark.slow
@pytest.mark.parametrize("role", [True, False])
def test_relay_role_keeps_relay_uavs_on_relay_tasks(role: bool) -> None:
    from uavsim.core.types import TaskType

    eng = engine("hybrid", relay_planning=False, relay_role=role)
    eng.run(600.0)
    kinds = {
        eng.world.tasks[e["task"]].type
        for e in eng.rec.events
        if e["type"] == "TASK_START" and e["uav"].startswith("RELAY")
    }
    if role:
        assert kinds <= {TaskType.RELAY}
    else:
        assert kinds - {TaskType.RELAY}  # without the role they take other work too
