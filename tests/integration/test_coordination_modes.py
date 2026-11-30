"""Coordination modes end to end on the comm_blackout scenario (PRD 9.7, 14 Phase 6).

The blackout covers the northern half from t = 900 s. Runs stop at t = 1500 s.
"""

from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest
import yaml

from uavsim.core.config import parse_config
from uavsim.sim.engine import SimEngine
from uavsim.sim.runner import build_engine

REPO_ROOT = Path(__file__).resolve().parents[2]
UNTIL_S = 1500.0


def engine(mode: str, **coord: Any) -> SimEngine:
    data = yaml.safe_load((REPO_ROOT / "configs/default.yaml").read_text())
    data["uav_specs_file"] = str(REPO_ROOT / data["uav_specs_file"])
    data["scenario"] = str(REPO_ROOT / "scenarios/comm_blackout.yaml")
    data["coordination"].update({"mode": mode, **coord})
    return build_engine(parse_config(data), validate_plans=True)


@pytest.fixture(scope="module")
def hybrid() -> SimEngine:
    eng = engine("hybrid", relay_planning=False)
    eng.run(UNTIL_S)
    return eng


@pytest.fixture(scope="module")
def centralized() -> SimEngine:
    eng = engine("centralized", relay_planning=False)
    eng.run(UNTIL_S)
    return eng


def _events(eng: SimEngine, kind: str) -> list[dict[str, Any]]:
    return [e for e in eng.rec.events if e["type"] == kind]


@pytest.mark.slow
def test_hybrid_disconnected_uavs_keep_working(hybrid: SimEngine) -> None:
    assert _events(hybrid, "LOST_LINK") == []
    s = hybrid.summary()
    assert s["coordination"]["mode"] == "hybrid"
    assert s["coordination"]["decentralized_allocations"] > 0
    # some task completes while its UAV has no ground-station link
    ticks = hybrid.rec.ticks
    conn = {
        (round(t), u): c
        for t, u, c in zip(ticks["t"], ticks["uav_id"], ticks["connected"], strict=True)
    }
    done_dark = [
        e for e in _events(hybrid, "TASK_COMPLETE") if conn.get((round(e["t"]), e["uav"])) is False
    ]
    assert done_dark


@pytest.mark.slow
def test_centralized_disconnected_uavs_return(centralized: SimEngine) -> None:
    assert _events(centralized, "LOST_LINK")
    assert centralized.summary()["coordination"]["decentralized_allocations"] == 0


@pytest.mark.slow
@pytest.mark.parametrize("name", ["hybrid", "centralized"])
def test_no_task_executed_by_two_uavs_at_once(name: str, request: pytest.FixtureRequest) -> None:
    eng: SimEngine = request.getfixturevalue(name)
    ticks = eng.rec.ticks
    working: dict[tuple[float, str], set[str]] = defaultdict(set)
    for t, u, m, tid in zip(
        ticks["t"], ticks["uav_id"], ticks["mode"], ticks["current_task_id"], strict=True
    ):
        if m == "TASK" and tid:
            working[(t, tid)].add(u)
    assert all(len(us) == 1 for us in working.values())


@pytest.mark.slow
@pytest.mark.parametrize("name", ["hybrid", "centralized"])
def test_all_group_plans_pass_validator(name: str, request: pytest.FixtureRequest) -> None:
    eng: SimEngine = request.getfixturevalue(name)
    s = eng.summary()
    assert s["counts"]["invalid_plans"] == 0
    assert s["kpis"]["battery_depletion_events"] == 0


@pytest.mark.slow
def test_cbba_metrics_in_summary(hybrid: SimEngine) -> None:
    cb = hybrid.summary()["cbba"]
    assert cb["allocations"] > 0 and cb["rounds_max"] >= 1 and cb["messages"] > 0
    assert 0.0 <= cb["converged_frac"] <= 1.0


@pytest.mark.slow
def test_reconnection_merges_plans(hybrid: SimEngine) -> None:
    merges = _events(hybrid, "PLAN_MERGE")
    assert merges and hybrid.summary()["coordination"]["merges"] == len(merges)
    assert all(m["action"] in ("truncate", "abort") for m in merges)
