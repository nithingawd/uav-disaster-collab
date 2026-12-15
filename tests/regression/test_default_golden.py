"""Golden KPIs for three 90-minute default missions (PRD section 15)."""

import json
from pathlib import Path

import pytest

from uavsim.core.config import load_config
from uavsim.sim.runner import run, with_overrides

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = json.loads(Path(__file__).with_name("default_summary.json").read_text())


@pytest.mark.slow
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_default_golden_summary(seed):
    cfg = with_overrides(load_config(ROOT / "configs/default.yaml", ROOT), seed=seed)
    summary = run(cfg, write=False, validate_plans=True).summary
    expected = GOLDEN[str(seed)]
    assert summary["kpis"]["pwc"] == pytest.approx(expected["pwc"], rel=0.02)
    assert summary["kpis"]["energy_per_task_wh"] == pytest.approx(
        expected["energy_per_task_wh"], rel=0.05
    )
    assert summary["kpis"]["battery_depletion_events"] == 0
    assert summary["counts"]["invalid_plans"] == 0
