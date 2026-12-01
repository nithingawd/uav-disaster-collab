"""Experiment runner: seeded comparisons and the optimality-gap study (PRD 16).

An experiment file (``configs/experiments/*.yaml``) has:

- ``name``, ``kind`` (``simulate`` or ``gap``), ``base_config`` (a run config);
- ``seeds``: a list, or ``{start, count}``;
- ``overrides`` (optional): deep-merged into the base config for every variant;
- ``variants``: name -> overrides deep-merged into the base config;
- ``simulate`` only: ``baseline`` (a variant name) and ``metrics`` (KPI -> ``higher`` or
  ``lower`` is better);
- ``gap`` only: ``instances`` (count), ``exact`` (the variant used as the optimum);
- ``ratios`` (optional, ``simulate``): name -> ``[numerator, denominator, metric]``; the
  report gives ``mean(numerator) / mean(denominator)`` with a paired bootstrap CI;
- ``processes`` (default 8).

``simulate`` runs every (variant, seed) as a full headless simulation with plan
validation and writes ``results.csv``. ``gap`` runs one allocation round at ``t = 0`` on
each ``small_validation`` instance (``scenario.generator.small_instance``) and writes
``gap.csv``. ``report`` turns either into ``report.md`` (mean and bootstrap 95% CI per
variant; paired Wilcoxon tests against the baseline, Holm-corrected over the metrics).

This is the Phase 5 subset of PRD 12's ``experiments/``; Phase 9 adds sweeps and figures.
"""

import copy
import csv
import json
import math
import multiprocessing
import time
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from uavsim.core.config import Config, parse_config, read_yaml
from uavsim.core.errors import ConfigError
from uavsim.metrics.stats import bootstrap_ci, holm, ratio_ci, wilcoxon_paired

KPI_COLUMNS = (
    "pwc",
    "energy_per_task_wh",
    "critical_response_time_s",
    "deadline_satisfaction_rate",
    "charging_queue_wait_min",
    "fleet_utilisation",
    "survey_coverage",
    "battery_depletion_events",
    "reserve_violations",
    "comm_connectivity",
)
COUNT_COLUMNS = (
    "collisions",
    "hazard_incursion_ticks",
    "invalid_plans",
    "tasks_completed",
    "allocations",
)
COORD_COLUMNS = (
    "decentralized_allocations",
    "mode_switches",
    "merges",
    "implicit_relays",
    "implicit_relays_completed",
    "duplicate_starts_blocked",
    "cbba_rounds_mean",
    "cbba_rounds_max",
    "cbba_messages",
    "cbba_converged_frac",
    "cbba_resolutions",
    "gcs_latency_max_s",
    "decentralized_latency_max_s",
)
"""Coordination and CBBA metrics (Phase 6): ``summary["coordination"]``, ``["cbba"]``
(prefixed ``cbba_``) and the per-group latency maxima in ``summary["timing"]``."""
REPLAN_COLUMNS = ("rounds", "escalations", "churn_mean", "churn_max", "moved_tasks")
"""Replanning metrics (Phase 7): ``summary["replanning"]``, prefixed ``replan_``."""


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


def _merge(a: dict[str, Any], b: Mapping[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(a)
    for k, v in b.items():
        if isinstance(v, Mapping) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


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
        base = _merge(base, data.get("overrides") or {})
        s = data.get("seeds", [base.get("sim", {}).get("seed", 0)])
        seeds = (
            tuple(range(int(s["start"]), int(s["start"]) + int(s["count"])))
            if isinstance(s, dict)
            else tuple(int(x) for x in s)
        )
        variants = {str(k): dict(v or {}) for k, v in data["variants"].items()}
    except KeyError as exc:
        raise ConfigError(f"{p}: missing key {exc}") from None
    baseline = data.get("baseline")
    if baseline is not None and baseline not in variants:
        raise ConfigError(f"{p}: baseline {baseline!r} is not a variant")
    exact = data.get("exact")
    if exact is not None and exact not in variants:
        raise ConfigError(f"{p}: exact {exact!r} is not a variant")
    ratios: dict[str, tuple[str, str, str]] = {}
    for name, spec in (data.get("ratios") or {}).items():
        num, den, metric = (str(x) for x in spec)
        for v in (num, den):
            if v not in variants:
                raise ConfigError(f"{p}: ratio {name!r}: {v!r} is not a variant")
        ratios[str(name)] = (num, den, metric)
    return Experiment(
        name=str(data.get("name", p.stem)),
        kind=kind,
        base=base,
        seeds=seeds,
        variants=variants,
        baseline=baseline,
        metrics={str(k): str(v) for k, v in (data.get("metrics") or {}).items()},
        instances=int(data.get("instances", 20)),
        exact=exact,
        processes=int(data.get("processes", 8)),
        root=base_dir,
        ratios=ratios,
    )


def variant_config(exp: Experiment, variant: str, seed: int) -> Config:
    """The run config of one (variant, seed)."""
    data = _merge(exp.base, exp.variants[variant])
    data = _merge(data, {"sim": {"seed": seed}})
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
    res = run(cfg, out_dir=Path(out) / "runs" / variant, validate_plans=True)
    s = res.summary
    k, c = s["kpis"], s["counts"]
    row: dict[str, Any] = {"variant": variant, "seed": seed}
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
    jobs = [(exp, v, s, str(out)) for v in exp.variants for s in exp.seeds]
    with ProcessPoolExecutor(exp.processes, mp_context=multiprocessing.get_context("spawn")) as ex:
        rows = list(ex.map(_simulate_one, jobs))
    _write_csv(out / "results.csv", rows)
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


def _num(v: object) -> float:
    try:
        x = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return math.nan
    return x


def _fmt(x: float, digits: int = 3) -> str:
    return "-" if not math.isfinite(x) else f"{x:.{digits}f}"


def simulation_report(exp: Experiment, rows: list[dict[str, Any]]) -> str:
    """Markdown summary: mean [95% CI] per variant, and tests against the baseline."""
    lines = [f"# {exp.name}", "", f"Seeds: {len(exp.seeds)} ({exp.seeds[0]}..{exp.seeds[-1]})", ""]
    replan = [f"replan_{m}" for m in REPLAN_COLUMNS]
    lat = ["latency_mean_s", "latency_p95_s", "latency_max_s"]
    cols = [*KPI_COLUMNS, *COUNT_COLUMNS, *COORD_COLUMNS, *replan, *lat, "wall_s"]
    lines += ["| metric | " + " | ".join(exp.variants) + " |", "|---|" + "---|" * len(exp.variants)]
    for c in cols:
        cells = []
        for v in exp.variants:
            ci = bootstrap_ci([_num(r.get(c)) for r in rows if r["variant"] == v])
            cells.append(f"{_fmt(ci.mean)} [{_fmt(ci.lo)}, {_fmt(ci.hi)}]")
        lines.append(f"| {c} | " + " | ".join(cells) + " |")
    if exp.baseline is not None and exp.metrics:
        lines += [
            "",
            f"Paired Wilcoxon signed-rank vs `{exp.baseline}` (Holm over the metrics):",
            "",
        ]
        lines.append(
            "| variant | metric | better if | mean diff | wins/losses | p | p (Holm) | verdict |"
        )
        lines.append("|---|---|---|---|---|---|---|---|")
        by_seed = {(r["variant"], r["seed"]): r for r in rows}
        for v in exp.variants:
            if v == exp.baseline:
                continue
            tests = []
            for m, direction in exp.metrics.items():
                a = [_num(by_seed[(v, s)][m]) for s in exp.seeds]
                b = [_num(by_seed[(exp.baseline, s)][m]) for s in exp.seeds]
                tests.append((m, direction, wilcoxon_paired(a, b)))
            adj = holm([t.p_value for _, _, t in tests])
            for (m, direction, t), pa in zip(tests, adj, strict=True):
                good = t.mean_diff > 0 if direction == "higher" else t.mean_diff < 0
                verdict = "better" if good and pa < 0.05 else ("worse" if pa < 0.05 else "n.s.")
                lines.append(
                    f"| {v} | {m} | {direction} | {_fmt(t.mean_diff)} | {t.wins}/{t.losses} | "
                    f"{_fmt(t.p_value, 4)} | {_fmt(pa, 4)} | {verdict} |"
                )
    if exp.ratios:
        by_seed = {(r["variant"], r["seed"]): r for r in rows}
        lines += ["", "Ratio of means (paired by seed, bootstrap 95% CI):", ""]
        lines += ["| ratio | variants | metric | ratio | 95% CI | n |", "|---|---|---|---|---|---|"]
        for name, (num, den, m) in exp.ratios.items():
            a = [_num(by_seed[(num, s)][m]) if (num, s) in by_seed else math.nan for s in exp.seeds]
            b = [_num(by_seed[(den, s)][m]) if (den, s) in by_seed else math.nan for s in exp.seeds]
            ci = ratio_ci(a, b)
            lines.append(
                f"| {name} | `{num}` / `{den}` | {m} | {_fmt(ci.mean)} | "
                f"[{_fmt(ci.lo)}, {_fmt(ci.hi)}] | {ci.n} |"
            )
    return "\n".join(lines) + "\n"


def gap_report(exp: Experiment, rows: list[dict[str, Any]]) -> str:
    """Markdown summary of the optimality gap against ``exp.exact``."""
    assert exp.exact is not None
    ref = {r["instance"]: r for r in rows if r["variant"] == exp.exact}
    lines = [f"# {exp.name}", "", f"Instances: {exp.instances}; optimum: `{exp.exact}`", ""]
    status = [str(r["milp_status"]) for r in ref.values()]
    lines.append(
        "MILP status: "
        + ", ".join(f"{s} x{status.count(s)}" for s in sorted(set(status)))
        + "; mean wall "
        + _fmt(sum(_num(r["wall_s"]) for r in ref.values()) / max(1, len(ref)), 1)
        + " s"
    )
    bounds = [
        (_num(r["milp_bound"]) - _num(r["milp_objective"])) / max(abs(_num(r["milp_bound"])), 1e-9)
        for r in ref.values()
        if r["milp_objective"] not in (None, "")
    ]
    if bounds:
        lines.append(
            f"MILP model gap to its own bound: mean {100 * sum(bounds) / len(bounds):.2f}%"
        )
    lines += [
        "",
        "Gap = (J_exact - J_variant) / |J_exact| on the PRD 8.3 objective (same evaluator).",
        "`planned`: routes as optimised; `executed`: after the exact path rebuild.",
        "",
        "| variant | gap planned (mean) | gap planned [95% CI] | gap executed (mean) | "
        "assigned | violations | wall s |",
        "|---|---|---|---|---|---|---|",
    ]
    for v in exp.variants:
        mine = [r for r in rows if r["variant"] == v]
        gp: list[float] = []
        ge: list[float] = []
        for r in mine:
            e = ref.get(r["instance"])
            if e is None:
                continue
            for key, acc in (("objective_planned", gp), ("objective_executed", ge)):
                jr, jv = _num(e[key]), _num(r[key])
                acc.append((jr - jv) / max(abs(jr), 1e-9))
        ci = bootstrap_ci(gp)
        lines.append(
            f"| {v} | {100 * ci.mean:.2f}% | [{100 * ci.lo:.2f}%, {100 * ci.hi:.2f}%] | "
            f"{100 * (sum(ge) / max(1, len(ge))):.2f}% | "
            f"{sum(int(r['assigned']) for r in mine)}/{sum(int(r['tasks']) for r in mine)} | "
            f"{sum(int(r['violations']) for r in mine)} | "
            f"{_fmt(sum(_num(r['wall_s']) for r in mine) / max(1, len(mine)), 2)} |"
        )
    return "\n".join(lines) + "\n"


def run_experiment(path: str | Path, out: str | Path, root: str | Path | None = None) -> Path:
    """Run an experiment file and write its CSV, ``report.md`` and ``experiment.json``."""
    exp = load_experiment(path, root)
    out_dir = Path(out)
    t0 = time.perf_counter()
    if exp.kind == "gap":
        report = gap_report(exp, run_gap(exp, out_dir))
    else:
        report = simulation_report(exp, run_simulations(exp, out_dir))
    (out_dir / "report.md").write_text(report)
    (out_dir / "experiment.json").write_text(
        json.dumps(
            {
                "name": exp.name,
                "kind": exp.kind,
                "seeds": list(exp.seeds),
                "variants": exp.variants,
                "wall_s": time.perf_counter() - t0,
            },
            indent=1,
        )
    )
    return out_dir / "report.md"
