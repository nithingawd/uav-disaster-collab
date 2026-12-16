"""Cartesian experiment grids and per-variant scenario files."""

from collections.abc import Mapping
from copy import deepcopy
from hashlib import sha256
from itertools import product
from pathlib import Path
from typing import Any

import yaml

from uavsim.core.config import Config, read_yaml
from uavsim.core.errors import ConfigError
from uavsim.core.rng import RNGFactory


def merge(base: dict[str, Any], overrides: Mapping[str, Any]) -> dict[str, Any]:
    out = deepcopy(base)
    for key, value in overrides.items():
        if isinstance(value, Mapping) and isinstance(out.get(key), dict):
            out[key] = merge(out[key], value)
        else:
            out[key] = deepcopy(value)
    return out


def expand_grid(
    variants: dict[str, dict[str, Any]], grid: dict[str, dict[Any, dict[str, Any]]]
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Each axis maps values to config patches, applied in axis order."""
    if not grid:
        return variants, {}
    if any(not levels for levels in grid.values()):
        raise ConfigError("Sweep axes must have at least one level")
    expanded = {}
    coordinates = {}
    for treatment, overrides in variants.items():
        for levels in product(*(axis.items() for axis in grid.values())):
            points = dict(zip(grid, (value for value, _ in levels), strict=True))
            name = treatment + "".join(
                f"_{axis}-{str(value).replace('.', 'p')}" for axis, value in points.items()
            )
            patch = overrides
            for _, level_patch in levels:
                patch = merge(patch, level_patch)
            if name in expanded:
                raise ConfigError(f"Duplicate sweep variant: {name}")
            expanded[name] = patch
            coordinates[name] = {"treatment": treatment, **points}
    return expanded, coordinates


def assessment_tasks(cfg: Config, count: int) -> list[dict[str, Any]]:
    rng = RNGFactory(cfg.sim.seed).stream("scalability.tasks")
    sx, sy = cfg.world.size_m
    mx, my = min(300, sx / 4), min(300, sy / 4)
    return [
        {
            "id": f"ASSESS-{i + 1:03d}",
            "type": "ASSESS",
            "priority": 1 + i % 5,
            "pos": [float(x), float(y), 150.0],
            "soft_deadline": cfg.sim.duration_s,
        }
        for i, (x, y) in enumerate(rng.uniform([mx, my], [sx - mx, sy - my], (count, 2)))
    ]


def write_scenario(cfg: Config, patch: dict[str, Any], out: Path) -> Config:
    """Apply generator patches and replace scripted events by type."""
    source = read_yaml(cfg.scenario)
    if not isinstance(source, dict):
        raise ConfigError(f"{cfg.scenario}: scenario must be a mapping")
    events = patch.get("events_by_type", {})
    scenario = merge(
        source, {k: v for k, v in patch.items() if k not in {"events_by_type", "task_count"}}
    )
    if events:
        scenario["events"] = [e for e in scenario.get("events", []) if e["type"] not in events] + [
            {"type": kind, **event} for kind, group in events.items() for event in group
        ]
    if (count := patch.get("task_count")) is not None:
        scenario["tasks"] = assessment_tasks(cfg, count)
    out.parent.mkdir(parents=True, exist_ok=True)
    content = yaml.safe_dump(scenario, sort_keys=False)
    digest = sha256(content.encode()).hexdigest()[:12]
    scenario_path = out.with_stem(f"{out.stem}-{digest}")
    scenario_path.write_text(content)
    return cfg.model_copy(update={"scenario": scenario_path.resolve()})
