"""Every allocator's plans pass the validator on 50 small_validation instances
(PRD 15: "every plan must pass allocation/validator.py"), under each energy policy."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unit" / "allocation"))
from alloc_helpers import allocate, with_allocation

import uavsim.energy  # noqa: F401
from uavsim.allocation import validate_plan
from uavsim.core.config import load_config
from uavsim.energy.models import make_energy_model
from uavsim.scenario.generator import small_instance
from uavsim.sim.engine import SimEngine
from uavsim.world.world import World

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES = [
    ("greedy_nearest", "reactive", {}),
    ("hungarian_rolling", "queue_aware", {}),
    ("sequential_auction", "predictive", {}),
    ("energy_aware_insertion", "queue_aware", {}),
    ("energy_aware_insertion", "predictive", {}),
    ("alns", "queue_aware", {"alns": {"improve_budget_ms": 100.0}}),
    ("milp_exact", "queue_aware", {"milp": {"time_limit_s": 2.0}}),
    ("cbba", "queue_aware", {}),
    ("cbba", "reactive", {}),
    ("energy_aware_cbba", "queue_aware", {}),
    ("energy_aware_cbba", "predictive", {}),
]


@pytest.mark.slow
@pytest.mark.parametrize(("algorithm", "policy", "extra"), CASES, ids=lambda c: str(c))
def test_plans_pass_the_validator_on_50_instances(algorithm, policy, extra):
    base = load_config(REPO_ROOT / "configs/experiments/small_validation_base.yaml", REPO_ROOT)
    cfg = with_allocation(base, algorithm=algorithm, **extra)
    cfg = cfg.model_copy(update={"energy": cfg.energy.model_copy(update={"policy": policy})})
    bad = []
    for k in range(50):
        world = World.from_config(cfg)
        small_instance(world, k)
        eng = SimEngine(world, algorithm, make_energy_model(cfg.energy.model))
        snap, plan = allocate(eng)
        v = validate_plan(plan, snap, eng.energy, hazards=eng.world.hazards)
        if v:
            bad.append((k, v[:2]))
    assert bad == []
