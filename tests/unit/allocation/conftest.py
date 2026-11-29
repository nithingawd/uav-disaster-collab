"""Fixtures for allocation tests: engines on small_validation instances (3 km, 5 UAVs)."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from alloc_helpers import with_allocation

import uavsim.allocation
import uavsim.energy  # noqa: F401  (registers the energy models)
from uavsim.core.config import Config, load_config
from uavsim.energy.models import make_energy_model
from uavsim.scenario.generator import small_instance
from uavsim.sim.engine import SimEngine
from uavsim.world.world import World

REPO_ROOT = Path(__file__).resolve().parents[3]
SMALL = REPO_ROOT / "configs/experiments/small_validation_base.yaml"


@pytest.fixture(scope="session")
def small_cfg() -> Config:
    return load_config(SMALL, REPO_ROOT)


@pytest.fixture
def small_engine(small_cfg: Config) -> Callable[..., SimEngine]:
    """``make(algorithm, k, policy=None, **allocation_overrides)`` -> engine on instance k."""

    def make(
        algorithm: str = "energy_aware_insertion",
        k: int = 0,
        policy: str | None = None,
        **upd: Any,
    ) -> SimEngine:
        cfg = with_allocation(small_cfg, algorithm=algorithm, **upd)
        if policy is not None:
            cfg = cfg.model_copy(
                update={"energy": cfg.energy.model_copy(update={"policy": policy})}
            )
        world = World.from_config(cfg)
        small_instance(world, k)
        return SimEngine(world, algorithm, make_energy_model(cfg.energy.model))

    return make
