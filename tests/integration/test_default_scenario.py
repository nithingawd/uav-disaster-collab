"""Phase 4 gate on the full 90-minute default scenario (PRD 14, Phase 4).

``UAVSIM_PERF_SCALE`` (default 1) multiplies the 5-minute wall-clock budget for slow CI.
"""

import json
import os
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from uavsim.core.config import load_config
from uavsim.sim.runner import build_engine, run, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[2]
PERF_SCALE = float(os.environ.get("UAVSIM_PERF_SCALE", "1"))
KPIS_43 = (
    "pwc",
    "critical_response_time_s",
    "deadline_satisfaction_rate",
    "battery_depletion_events",
    "reserve_violations",
    "energy_per_task_wh",
    "charging_queue_wait_min",
    "fleet_utilisation",
    "replanning_latency_s",
    "survey_coverage",
    "comm_connectivity",
)


def _cfg(**kw):
    return with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), "greedy_nearest", **kw
    )


@pytest.fixture(scope="module")
def full_run(tmp_path_factory):
    return run(_cfg(), out_dir=tmp_path_factory.mktemp("runs"), validate_plans=True)


@pytest.mark.slow
def test_full_default_scenario_runs_headless_within_budget(full_run):
    s = full_run.summary
    assert full_run.engine.world.t == pytest.approx(5400.0)
    assert s["timing"]["wall_s"] <= 300.0 * PERF_SCALE


@pytest.mark.slow
def test_full_run_writes_logs_and_every_kpi(full_run):
    d = full_run.run_dir
    s = json.loads((d / "summary.json").read_text())
    for k in KPIS_43:
        assert s["kpis"][k] is not None, k
    # one latency sample per replanning cycle; an escalated cycle allocates twice (ADR 0020)
    assert s["kpis"]["replanning_latency_s"]["n"] == s["replanning"]["rounds"]
    assert s["counts"]["allocations"] >= s["replanning"]["rounds"]
    ticks = pq.read_table(d / "ticks.parquet")
    assert ticks.num_rows == 13 * 5400
    assert (d / "events.jsonl").stat().st_size > 0 and (d / "plans.jsonl").stat().st_size > 0
    assert (d / "config.yaml").is_file() and (d / "stations.parquet").is_file()


@pytest.mark.slow
def test_zero_collisions_and_no_safety_violations_default_scenario(full_run):
    c = full_run.summary["counts"]
    assert c["collisions"] == 0
    assert c["hazard_incursion_ticks"] == 0
    assert c["invalid_plans"] == 0
    assert full_run.summary["kpis"]["battery_depletion_events"] == 0


def test_emergency_return_fault_injection():
    """A UAV forced to low SoC mid-mission returns to a station and does not deplete."""
    eng = build_engine(_cfg())
    eng.run(400)
    far = [
        a
        for a in eng._order
        if a.alive and a.airborne and a.current_task_id() and a.spec.cls == "SCOUT"
    ]
    a = far[0]
    floor = a.battery.model.floor_wh
    e_home = min(
        eng.oracle.fast(a.spec, a.uav.pos, eng.navigator.pad(a.id, st)).energy_wh
        for st in eng.world.stations.values()
    )
    a.battery.soc_wh = a.uav.soc_wh = floor + 1.5 * e_home  # below 1.2 * E_home + 5% margin
    eng.run(1800)
    ev = [e for e in eng.rec.events if e.get("uav") == a.id]
    kinds = [e["type"] for e in ev]
    assert "EMERGENCY_RETURN" in kinds
    assert "BATTERY_DEPLETED" not in kinds and not a.stats.depleted
    after = kinds[kinds.index("EMERGENCY_RETURN") :]
    assert {"CHARGE_START", "SWAP_START"} & set(after)  # landed at a station and recharged
    socs = [
        v
        for v, u in zip(eng.rec.ticks["soc_wh"], eng.rec.ticks["uav_id"], strict=True)
        if u == a.id
    ]
    assert min(socs) > floor
