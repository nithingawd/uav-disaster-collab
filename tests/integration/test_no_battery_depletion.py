"""PRD 15 key invariant 1: no battery depletion in the default scenario.

Runs every registered allocator on five seeds (the full 90 minutes each), and also checks
for zero collisions and zero validator violations.
"""

from pathlib import Path

import pytest

import uavsim.allocation
from uavsim.core.config import load_config
from uavsim.sim.runner import run, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.slow
@pytest.mark.parametrize("algorithm", uavsim.allocation.available_allocators())
@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_no_battery_depletion_default_scenario(algorithm, seed):
    cfg = with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), algorithm, seed=seed
    )
    s = run(cfg, write=False, validate_plans=True).summary
    assert s["kpis"]["battery_depletion_events"] == 0
    assert s["counts"]["collisions"] == 0
    assert s["counts"]["invalid_plans"] == 0
