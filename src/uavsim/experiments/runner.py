"""Experiment runner: seeded comparisons and the optimality-gap study (PRD 16).

An experiment file (``configs/experiments/*.yaml``) has:

- ``name``, ``kind`` (``simulate`` or ``gap``), ``base_config`` (a run config);
- ``seeds``: a list, or ``{start, count}``;
- ``overrides`` (optional): deep-merged into the base config for every variant;
- ``variants``: name -> overrides deep-merged into the base config;
- ``grid``: axis name -> value -> override, expanded across the named variants;
- ``scenario_patch`` inside an override: scenario YAML overrides (optionally replacing
  ``events_by_type`` or generating ``task_count`` assessment tasks for scalability);
- ``simulate`` only: ``baseline`` (a variant name) and ``metrics`` (KPI -> ``higher`` or
  ``lower`` is better);
- ``gap`` only: ``instances`` (count), ``exact`` (the variant used as the optimum);
- ``ratios`` (optional, ``simulate``): name -> ``[numerator, denominator, metric]``; the
  report gives ``mean(numerator) / mean(denominator)`` with a paired bootstrap CI;
- ``processes`` (1-8, default 8), ``figures`` (default off), and ``measure_memory``
  (default off, uses a fresh worker per simulation).

``simulate`` runs every (variant, seed) as a full headless simulation with plan
validation and writes ``results.csv``. ``gap`` runs one allocation round at ``t = 0`` on
each ``small_validation`` instance (``scenario.generator.small_instance``) and writes
``gap.csv``. ``report`` turns either into ``report.md`` (mean and bootstrap 95% CI per
variant; paired Wilcoxon tests against the baseline, Holm-corrected over the metrics).

"""

import csv
import json
import multiprocessing
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from uavsim.core.config import Config, parse_config, read_yaml
from uavsim.core.errors import ConfigError
from uavsim.experiments.report import (
    COORD_COLUMNS as COORD_COLUMNS,
)
from uavsim.experiments.report import (
    COUNT_COLUMNS as COUNT_COLUMNS,
)
from uavsim.experiments.report import (
    KPI_COLUMNS as KPI_COLUMNS,
)
from uavsim.experiments.report import (
    REPLAN_COLUMNS,
    write_report,
)
from uavsim.experiments.report import (
    gap_report as gap_report,
)
from uavsim.experiments.report import (
    simulation_report as simulation_report,
)
from uavsim.experiments.sweep import expand_grid, merge, write_scenario


@dataclass(frozen=True)
class Experiment:
    """A parsed experiment file."""

    name: str
    kind: str
    base: dict[str, Any]
    seeds: tuple[int, ...]
    variants: dict[str, dict[str, Any]]
    baseline: str | None
    metrics: dict[str, str]
    instances: int
    exact: str | None
    processes: int
    root: Path
    ratios: dict[str, tuple[str, str, str]] = field(default_factory=dict)
    coordinates: dict[str, dict[str, Any]] = field(default_factory=dict)
    figures: bool = False
    measure_memory: bool = False
    description: str = ""


def load_experiment(path: str | Path, root: str | Path | None = None) -> Experiment:
    """Parse an experiment file; relative paths resolve against ``root`` (default: cwd)."""
    p = Path(path)
    base_dir = Path(root) if root is not None else Path.cwd()
    data = read_yaml(p)
    if not isinstance(data, dict):
        raise ConfigError(f"{p}: top level must be a mapping")
    try:
        kind = str(data.get("kind", "simulate"))
        if kind not in ("simulate", "gap"):
            raise ConfigError(f"{p}: kind must be 'simulate' or 'gap', got {kind!r}")
        base = read_yaml(base_dir / data["base_config"])
        if not isinstance(base, dict):
            raise ConfigError(f"{p}: base_config is not a mapping")
        base = merge(base, data.get("overrides") or {})
        s = data.get("seeds", [base.get("sim", {}).get("seed", 0)])
        seeds = (
            tuple(range(int(s["start"]), int(s["start"]) + int(s["count"])))
            if isinstance(s, dict)
            else tuple(int(x) for x in s)
        )
        variants = {str(k): dict(v or {}) for k, v in data["variants"].items()}
        variants, coordinates = expand_grid(variants, data.get("grid") or {})
    except KeyError as exc:
        raise ConfigError(f"{p}: missing key {exc}") from None
    baseline = data.get("baseline")
    if baseline is not None and baseline not in variants:
        raise ConfigError(f"{p}: baseline {baseline!r} is not a variant")
    exact = data.get("exact")
    if exact is not None and exact not in variants:
        raise ConfigError(f"{p}: exact {exact!r} is not a variant")
    instances = int(data.get("instances", 20))
    if kind == "gap" and (exact is None or instances < 1):
        raise ConfigError(f"{p}: gap experiments require exact and at least one instance")
    if not variants or any(not re.fullmatch(r"[\w-]+", v) for v in variants):
        raise ConfigError(
            f"{p}: variants require names with letters, digits, underscores or hyphens"
        )
    ratios: dict[str, tuple[str, str, str]] = {}
    for name, spec in (data.get("ratios") or {}).items():
        num, den, metric = (str(x) for x in spec)
        for v in (num, den):
            if v not in variants:
                raise ConfigError(f"{p}: ratio {name!r}: {v!r} is not a variant")
        ratios[str(name)] = (num, den, metric)
    processes = int(data.get("processes", 8))
    if not 1 <= processes <= 8:
        raise ConfigError(f"{p}: processes must be between 1 and 8")
    if not seeds or len(set(seeds)) != len(seeds):
        raise ConfigError(f"{p}: seeds must be nonempty and unique")
    return Experiment(
        name=str(data.get("name", p.stem)),
        kind=kind,
        base=base,
        seeds=seeds,
        variants=variants,
        baseline=baseline,
        metrics={str(k): str(v) for k, v in (data.get("metrics") or {}).items()},
        instances=instances,
        exact=exact,
        processes=processes,
        root=base_dir,
        ratios=ratios,
        coordinates=coordinates,
        figures=bool(data.get("figures", False)),
        measure_memory=bool(data.get("measure_memory", False)),
        description=str(data.get("description", "")),
    )


def variant_config(exp: Experiment, variant: str, seed: int) -> Config:
    """The run config of one (variant, seed)."""
    data = merge(exp.base, exp.variants[variant])
    data = merge(data, {"sim": {"seed": seed}})
    data.pop("scenario_patch", None)
    for key in ("uav_specs_file", "scenario"):
        q = Path(data[key])
        data[key] = str(q if q.is_absolute() else exp.root / q)
    return parse_config(data, f"{exp.name}:{variant}")


# --------------------------------------------------------------------------------------
# simulate
# --------------------------------------------------------------------------------------


def _simulate_one(args: tuple[Experiment, str, int, str]) -> dict[str, Any]:
    exp, variant, seed, out = args
    from uavsim.sim.runner import run

    cfg = variant_config(exp, variant, seed)
    patch = merge(exp.base, exp.variants[variant]).get("scenario_patch")
    if patch:
        cfg = write_scenario(cfg, patch, Path(out) / "runs" / variant / f"scenario-s{seed}.yaml")
    res = run(cfg, out_dir=Path(out) / "runs" / variant, validate_plans=True)
    s = res.summary
    k, c = s["kpis"], s["counts"]
    algorithms = {p["algorithm"] for p in res.engine.rec.plans if p.get("type") == "allocation"}
    row: dict[str, Any] = {
        "variant": variant,
        "seed": seed,
        "algorithms_used": ",".join(sorted(algorithms)),
        **exp.coordinates.get(variant, {}),
        "mtbf_s": res.engine.world.scenario.generators.uav_failures.mtbf_s,
        "arrival_rate_per_min": res.engine.world.scenario.generators.random_tasks.rate_per_min,
        "scripted_outages": sum(
            e.type == "STATION_OFFLINE" for e in res.engine.world.scenario.events
        ),
    }
    row.update({m: k.get(m) for m in KPI_COLUMNS})
    row.update({m: c.get(m) for m in COUNT_COLUMNS})
    lat = k.get("replanning_latency_s") or {}
    row["latency_mean_s"] = lat.get("mean")
    row["latency_p95_s"] = lat.get("p95")
    row["latency_max_s"] = lat.get("max")
    rp = s.get("replanning", {})
    for m in REPLAN_COLUMNS:
        row[f"replan_{m}"] = rp.get(m)
    row["wall_s"] = s["timing"]["wall_s"]
    if exp.measure_memory and sys.platform in {"linux", "darwin"}:
        import resource

        unit = 1024 if sys.platform == "linux" else 1024**2
        row["peak_rss_mib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / unit
    co, cb, tm = s.get("coordination", {}), s.get("cbba", {}), s["timing"]
    for m in COORD_COLUMNS:
        if m.startswith("cbba_"):
            row[m] = cb.get(m[len("cbba_") :])
        elif m.endswith("latency_max_s"):
            row[m] = tm.get(m)
        else:
            row[m] = co.get(m)
    return row


def run_simulations(exp: Experiment, out: Path) -> list[dict[str, Any]]:
    """Every (variant, seed) as a full simulation; writes ``results.csv``."""
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(exp, v, s, str(out)) for s in exp.seeds for v in exp.variants]
    partial = out / "results.partial.csv"
    rows = []
    with ProcessPoolExecutor(
        exp.processes,
        mp_context=multiprocessing.get_context("spawn"),
        max_tasks_per_child=1 if exp.measure_memory else None,
    ) as ex:
        futures = [ex.submit(_simulate_one, job) for job in jobs]
        for future in as_completed(futures):
            rows.append(future.result())
            _write_csv(partial, rows)
    order = {v: i for i, v in enumerate(exp.variants)}
    rows.sort(key=lambda r: (order[r["variant"]], r["seed"]))
    _write_csv(partial, rows)
    partial.replace(out / "results.csv")
    return rows


# --------------------------------------------------------------------------------------
# gap
# --------------------------------------------------------------------------------------


def _gap_one(args: tuple[Experiment, str, int]) -> dict[str, Any]:
    exp, variant, k = args
    import uavsim.energy  # noqa: F401  (registers the energy models)
    from uavsim.allocation import validate_plan
    from uavsim.energy.models import make_energy_model
    from uavsim.scenario.generator import small_instance
    from uavsim.sim.engine import SimEngine
    from uavsim.world.world import World

    cfg = variant_config(exp, variant, exp.seeds[0])
    world = World.from_config(cfg)
    tasks = small_instance(world, k)
    eng = SimEngine(world, cfg.allocation.algorithm, make_energy_model(cfg.energy.model))
    snap = eng.world.snapshot({a.id: a.progress for a in eng._order})
    t0 = time.perf_counter()
    plan = eng.allocator.allocate(snap, eng.current_plan(), eng.oracle, eng.energy)
    wall = time.perf_counter() - t0
    viol = validate_plan(plan, snap, eng.energy, hazards=eng.world.hazards)
    meta = plan.meta
    assigned = meta.get("assigned", {})
    n_assigned = sum(len(v) if isinstance(v, list) else 1 for v in assigned.values())
    return {
        "variant": variant,
        "instance": k,
        "tasks": len(tasks),
        "assigned": n_assigned,
        "objective_planned": meta.get("objective_planned", plan.objective_value),
        "objective_executed": plan.objective_value,
        "wall_s": wall,
        "violations": len(viol),
        "milp_status": meta.get("milp_status"),
        "milp_objective": meta.get("milp_objective"),
        "milp_bound": meta.get("milp_bound"),
        "alns_gain_frac": meta.get("alns_gain_frac"),
    }


def run_gap(exp: Experiment, out: Path) -> list[dict[str, Any]]:
    """One allocation round per (variant, instance); writes ``gap.csv``."""
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(exp, v, k) for v in exp.variants for k in range(exp.instances)]
    with ProcessPoolExecutor(exp.processes, mp_context=multiprocessing.get_context("spawn")) as ex:
        rows = list(ex.map(_gap_one, jobs))
    _write_csv(out / "gap.csv", rows)
    return rows


# --------------------------------------------------------------------------------------
# reports
# --------------------------------------------------------------------------------------


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("")
        return
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def run_experiment(
    path: str | Path,
    out: str | Path,
    root: str | Path | None = None,
    *,
    workers: int | None = None,
    seed_count: int | None = None,
) -> Path:
    """Run an experiment file and write its CSV, ``report.md`` and ``experiment.json``."""
    exp = load_experiment(path, root)
    if workers is not None:
        if not 1 <= workers <= 8:
            raise ConfigError("workers must be between 1 and 8")
        exp = replace(exp, processes=workers)
    if seed_count is not None:
        if not 1 <= seed_count <= len(exp.seeds):
            raise ConfigError(f"seeds must be between 1 and {len(exp.seeds)}")
        exp = replace(exp, seeds=exp.seeds[:seed_count])
    out_dir = Path(out)
    t0 = time.perf_counter()
    rows = run_gap(exp, out_dir) if exp.kind == "gap" else run_simulations(exp, out_dir)
    (out_dir / "experiment.json").write_text(
        json.dumps(
            {
                "name": exp.name,
                "kind": exp.kind,
                "source": str(path),
                "base": exp.base,
                "seeds": list(exp.seeds),
                "variants": exp.variants,
                "coordinates": exp.coordinates,
                "processes": exp.processes,
                "instances": exp.instances if exp.kind == "gap" else None,
                "completed_rows": len(rows),
                "wall_s": time.perf_counter() - t0,
            },
            indent=1,
        )
    )
    return write_report(exp, rows, out_dir)
