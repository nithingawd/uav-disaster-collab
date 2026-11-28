"""Shared fixtures."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from uavsim.core.config import Config, load_config, parse_config
from uavsim.core.types import UAVSpec
from uavsim.energy.models import EnergyModel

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


@pytest.fixture(scope="session")
def specs() -> dict[str, UAVSpec]:
    """Calibrated UAV classes from configs/uav_specs.yaml."""
    from uavsim.core.config import load_uav_specs

    return load_uav_specs(REPO_ROOT / "configs" / "uav_specs.yaml")


@pytest.fixture(scope="session")
def energy_model() -> EnergyModel:
    """The default (``rotary_zeng2019``) fleet energy model."""
    import uavsim.energy  # noqa: F401  (registers models)
    from uavsim.energy.models import make_energy_model

    return make_energy_model("rotary_zeng2019")


# --- routing (Phase 3) -------------------------------------------------------------------


@pytest.fixture(scope="session")
def default_world_t600():
    """Default scenario advanced to T+10 min (fire #2 just ignited)."""
    from uavsim.world.world import World

    w = World.from_config(load_config(DEFAULT_CONFIG, base_dir=REPO_ROOT))
    w.run_until(600, w.make_event_engine())
    return w


@pytest.fixture(scope="session")
def default_world_t2700():
    """Default scenario at T+45 min: both fires, the corridor NFZ active, S1 offline."""
    from uavsim.world.world import World

    w = World.from_config(load_config(DEFAULT_CONFIG, base_dir=REPO_ROOT))
    w.run_until(2700, w.make_event_engine())
    return w


# --- synthetic airspaces (routing, cost and property tests) ------------------------------

from collections.abc import Callable, Sequence  # noqa: E402

import numpy as np  # noqa: E402

from uavsim.core.config import RoutingConfig, WindConfig  # noqa: E402
from uavsim.core.geometry import polygon_from_coords  # noqa: E402
from uavsim.core.rng import make_rng  # noqa: E402
from uavsim.routing.grid import VoxelGrid  # noqa: E402
from uavsim.world.hazards import FireHazard, HazardManager, NoFlyZone  # noqa: E402
from uavsim.world.map_layer import MapLayer  # noqa: E402
from uavsim.world.wind import WindField  # noqa: E402

GridFactory = Callable[..., VoxelGrid]


def build_grid(
    size_m: float = 1000.0,
    res_m: float = 25.0,
    bands: Sequence[float] = (30.0, 60.0),
    buildings: Sequence[tuple[float, float, float, float, float]] = (),
    fires: Sequence[tuple[float, float, float]] = (),
    nfzs: Sequence[tuple[Sequence[Sequence[float]], float, float]] = (),
    wind: tuple[float, float] = (0.0, 0.0),
    sigma: float = 0.0,
    seed: int = 0,
    routing: RoutingConfig | None = None,
) -> VoxelGrid:
    """Grid over a flat square map.

    ``buildings`` are ``(x0, y0, x1, y1, height)``, ``fires`` are ``(cx, cy, radius)`` and
    ``nfzs`` are ``(polygon, z_min, z_max)``.
    """
    n = int(size_m // res_m)
    heights = np.zeros((n, n), dtype=np.float32)
    for x0, y0, x1, y1, h in buildings:
        heights[
            int(y0 // res_m) : int(np.ceil(y1 / res_m)), int(x0 // res_m) : int(np.ceil(x1 / res_m))
        ] = h
    ml = MapLayer(heights, res_m, (size_m, size_m))
    hz = HazardManager()
    for i, (cx, cy, r) in enumerate(fires):
        hz.add_fire(FireHazard(f"F{i}", cx, cy, r))
    for i, (poly, z0, z1) in enumerate(nfzs):
        hz.add_nfz(NoFlyZone(f"N{i}", polygon_from_coords(poly), z0, z1))
    wcfg = WindConfig(mean_mps=wind, turbulence_sigma=sigma, cell_size_m=250.0)
    field = WindField(wcfg, (size_m, size_m), tuple(bands), make_rng(seed, "wind"))
    rcfg = routing or RoutingConfig(
        hazard_buffer_m=25.0, risk_range_m=50.0, obstacle_clearance_m=0.0
    )
    return VoxelGrid.build(ml, hz, field, rcfg, bands)


@pytest.fixture
def make_grid() -> GridFactory:
    return build_grid
