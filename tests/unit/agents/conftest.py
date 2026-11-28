"""Fixtures for agent tests: a fresh engine (world, navigator, stations, task book)."""

from pathlib import Path

import pytest

from uavsim.core.config import load_config
from uavsim.sim.runner import build_engine, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "default.yaml"


@pytest.fixture
def engine():
    cfg = with_overrides(load_config(DEFAULT_CONFIG, base_dir=REPO_ROOT), "greedy_nearest")
    return build_engine(cfg)
