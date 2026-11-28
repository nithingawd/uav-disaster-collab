"""Shared fixtures."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from uavsim.core.config import Config, load_config, parse_config

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "default.yaml"


@pytest.fixture
def default_cfg() -> Config:
    return load_config(DEFAULT_CONFIG, base_dir=REPO_ROOT)


@pytest.fixture
def raw_cfg() -> dict[str, Any]:
    """Default config as a mutable dict, for negative tests."""
    return yaml.safe_load(DEFAULT_CONFIG.read_text())


@pytest.fixture
def cfg_with() -> Callable[..., Config]:
    """Default config with a seed override and resolved paths."""

    def make(seed: int = 42) -> Config:
        data = yaml.safe_load(DEFAULT_CONFIG.read_text())
        data["sim"]["seed"] = seed
        data["uav_specs_file"] = str(REPO_ROOT / data["uav_specs_file"])
        data["scenario"] = str(REPO_ROOT / data["scenario"])
        return parse_config(data)

    return make
