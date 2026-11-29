"""PRD 15 key invariant 1: no battery depletion in the default scenario.

Runs every registered allocator that plans a full fleet (``milp_exact`` is a
small-instance validation tool and is excluded) on five seeds, the full 90 minutes each,
and also checks for zero collisions and zero validator violations. The 25 runs share a
process pool (module fixture) so the test takes minutes, not most of an hour.
"""

import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import pytest

import uavsim.allocation
from uavsim.core.config import load_config
from uavsim.sim.runner import run, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[2]
ALGORITHMS = [a for a in uavsim.allocation.available_allocators() if a != "milp_exact"]
SEEDS = [1, 2, 3, 4, 5]


def _run(job: tuple[str, int]) -> dict[str, Any]:
    algorithm, seed = job
    cfg = with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), algorithm, seed=seed
    )
    s = run(cfg, write=False, validate_plans=True).summary
    return {
        "depletions": s["kpis"]["battery_depletion_events"],
        "collisions": s["counts"]["collisions"],
        "invalid_plans": s["counts"]["invalid_plans"],
    }


@pytest.fixture(scope="module")
def results() -> dict[tuple[str, int], dict[str, Any]]:
    jobs = [(a, s) for a in ALGORITHMS for s in SEEDS]
    with ProcessPoolExecutor(10, mp_context=multiprocessing.get_context("spawn")) as ex:
        return dict(zip(jobs, ex.map(_run, jobs), strict=True))


@pytest.mark.slow
@pytest.mark.parametrize("algorithm", ALGORITHMS)
@pytest.mark.parametrize("seed", SEEDS)
def test_no_battery_depletion_default_scenario(results, algorithm, seed):
    r = results[(algorithm, seed)]
    assert r["depletions"] == 0
    assert r["collisions"] == 0
    assert r["invalid_plans"] == 0
