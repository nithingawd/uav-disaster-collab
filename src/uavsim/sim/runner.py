"""Run one simulation from a config and write its artefacts (PRD 9.11, 9.13)."""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import uavsim.allocation
import uavsim.energy
import uavsim.routing  # noqa: F401  (registers planners, energy models, allocators)
from uavsim.core.config import Config
from uavsim.energy.models import make_energy_model
from uavsim.logging.writer import RunWriter, git_hash, make_run_id
from uavsim.sim.engine import SimEngine
from uavsim.world.world import World


@dataclass
class RunResult:
    """Outcome of ``run``."""

    summary: dict[str, Any]
    engine: SimEngine
    run_dir: Path | None


def with_overrides(
    cfg: Config,
    algorithm: str | None = None,
    seed: int | None = None,
    duration_s: float | None = None,
    scenario: Path | None = None,
    energy_policy: str | None = None,
) -> Config:
    """Copy of ``cfg`` with CLI overrides applied."""
    upd: dict[str, Any] = {}
    if algorithm is not None:
        upd["allocation"] = cfg.allocation.model_copy(update={"algorithm": algorithm})
    if energy_policy is not None:
        upd["energy"] = cfg.energy.model_copy(update={"policy": energy_policy})
    sim: dict[str, Any] = {}
    if seed is not None:
        sim["seed"] = seed
    if duration_s is not None:
        sim["duration_s"] = duration_s
    if sim:
        upd["sim"] = cfg.sim.model_copy(update=sim)
    if scenario is not None:
        upd["scenario"] = scenario
    return cfg.model_copy(update=upd) if upd else cfg


def build_engine(cfg: Config, validate_plans: bool = False) -> SimEngine:
    """World, energy model and engine for ``cfg`` (allocator from ``allocation.algorithm``)."""
    world = World.from_config(cfg)
    model = make_energy_model(cfg.energy.model)
    return SimEngine(world, cfg.allocation.algorithm, model, validate_plans=validate_plans)


def run(
    cfg: Config,
    write: bool = True,
    out_dir: Path | None = None,
    validate_plans: bool = False,
) -> RunResult:
    """Run ``cfg`` to ``sim.duration_s``; write ``runs/<run_id>/`` unless ``write`` is False."""
    engine = build_engine(cfg, validate_plans)
    engine.run()
    commit = git_hash()
    scenario = engine.world.scenario.name
    created = datetime.now(UTC)
    run_id = make_run_id(scenario, cfg.allocation.algorithm, cfg.sim.seed, commit, created)
    summary = engine.summary()
    summary["run"] = {
        "run_id": run_id,
        "created_utc": created.isoformat(),
        "scenario": scenario,
        "algorithm": cfg.allocation.algorithm,
        "seed": cfg.sim.seed,
        "git_hash": commit,
        "duration_s": cfg.sim.duration_s,
        "dt_s": cfg.sim.dt_s,
        "planner": cfg.routing.planner,
        "energy_model": cfg.energy.model,
        "config_sha256": hashlib.sha256(
            cfg.model_dump_json(exclude={"scenario", "uav_specs_file"}).encode()
        ).hexdigest(),
    }
    run_dir: Path | None = None
    if write:
        writer = RunWriter(out_dir or cfg.logging.out_dir, run_id)
        writer.write_config(cfg)
        writer.write_logs(engine.rec, cfg.logging.save_plans)
        writer.write_summary(summary)
        run_dir = writer.dir
        summary["run"]["out_dir"] = str(run_dir)
    return RunResult(summary, engine, run_dir)
