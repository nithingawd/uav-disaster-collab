"""Markdown tables and figures for completed experiments."""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, Any

from uavsim.metrics.stats import bootstrap_ci, holm, ratio_ci, wilcoxon_paired

if TYPE_CHECKING:
    from uavsim.experiments.runner import Experiment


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
    "critical_released",
    "critical_started",
    "uav_failures",
    "station_visits",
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
    lines = [f"# {exp.name}", "", f"Seeds ({len(exp.seeds)}): {', '.join(map(str, exp.seeds))}", ""]
    if exp.description:
        lines += [exp.description.strip(), ""]
    lines.append(
        "Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check."
    )
    lines.append("")
    replan = [f"replan_{m}" for m in REPLAN_COLUMNS]
    lat = ["latency_mean_s", "latency_p95_s", "latency_max_s"]
    cols = [*KPI_COLUMNS, *COUNT_COLUMNS, *COORD_COLUMNS, *replan, *lat, "wall_s", "peak_rss_mib"]
    estimates = {}
    for c in cols:
        if not any(math.isfinite(_num(r.get(c))) for r in rows):
            continue
        cells = []
        for v in exp.variants:
            ci = bootstrap_ci([_num(r.get(c)) for r in rows if r["variant"] == v])
            cells.append(f"{_fmt(ci.mean)} [{_fmt(ci.lo)}, {_fmt(ci.hi)}] (n={ci.n})")
        estimates[c] = cells
    if len(exp.variants) <= 8:
        lines += [
            "| metric | " + " | ".join(exp.variants) + " |",
            "|---|" + "---|" * len(exp.variants),
        ]
        for c, cells in estimates.items():
            lines.append(f"| {c} | " + " | ".join(cells) + " |")
    else:
        primary = [c for c in exp.metrics if c in estimates] or list(estimates)
        lines += ["| variant | " + " | ".join(primary) + " |", "|---|" + "---|" * len(primary)]
        for i, variant in enumerate(exp.variants):
            lines.append(f"| {variant} | " + " | ".join(estimates[c][i] for c in primary) + " |")
        lines += ["", "Per-run values for every recorded metric are in [results.csv](results.csv)."]
    if exp.baseline is not None and exp.metrics:
        lines += [
            "",
            f"Paired Wilcoxon signed-rank vs `{exp.baseline}` (Holm over each variant's metrics).",
            "Rank-biserial effect measures the direction and rank of the variant minus baseline.",
            "",
        ]
        lines.append(
            "| variant | metric | better if | n | mean diff | positive/negative | "
            "rank-biserial | p | p (Holm) | verdict |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|---|")
        by_seed = {(r["variant"], r["seed"]): r for r in rows}
        for v in exp.variants:
            if v == exp.baseline:
                continue
            tests = []
            for m, direction in exp.metrics.items():
                a = [_num(by_seed.get((v, s), {}).get(m)) for s in exp.seeds]
                b = [_num(by_seed.get((exp.baseline, s), {}).get(m)) for s in exp.seeds]
                tests.append((m, direction, wilcoxon_paired(a, b)))
            adj = holm([t.p_value for _, _, t in tests])
            for (m, direction, t), pa in zip(tests, adj, strict=True):
                good = t.rank_biserial > 0 if direction == "higher" else t.rank_biserial < 0
                verdict = "better" if good and pa < 0.05 else ("worse" if pa < 0.05 else "n.s.")
                if t.n < 2:
                    verdict = "insufficient pairs"
                lines.append(
                    f"| {v} | {m} | {direction} | {t.n} | {_fmt(t.mean_diff)} | "
                    f"{t.wins}/{t.losses} | {_fmt(t.rank_biserial)} | "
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
    """Markdown summary of the objective gap against the reference incumbent."""
    assert exp.exact is not None
    ref = {r["instance"]: r for r in rows if r["variant"] == exp.exact}
    lines = [f"# {exp.name}", "", f"Instances: {exp.instances}. Reference: `{exp.exact}`.", ""]
    if exp.description:
        lines += [exp.description.strip(), ""]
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
        "Gap = (J_incumbent - J_variant) / |J_incumbent| on the PRD 8.3 objective.",
        "FEASIBLE means the solver returned an incumbent within its budget. OPTIMAL certifies "
        "the discretized solver model. A negative gap means the heuristic scored above the "
        "reference under the common evaluator.",
        "`planned`: routes as optimised; `executed`: after the exact path rebuild.",
        "",
        "| variant | gap planned mean [95% CI] | gap executed mean [95% CI] | "
        "assigned | violations | wall s mean [95% CI] |",
        "|---|---|---|---|---|---|",
    ]
    tests = {}
    for v in exp.variants:
        mine = [r for r in rows if r["variant"] == v]
        gp: list[float] = []
        ge: list[float] = []
        planned_a: list[float] = []
        planned_b: list[float] = []
        for r in mine:
            e = ref.get(r["instance"])
            if e is None:
                continue
            for key, acc in (("objective_planned", gp), ("objective_executed", ge)):
                jr, jv = _num(e[key]), _num(r[key])
                acc.append((jr - jv) / max(abs(jr), 1e-9))
            planned_a.append(_num(r["objective_planned"]))
            planned_b.append(_num(e["objective_planned"]))
        ci = bootstrap_ci(gp)
        executed = bootstrap_ci(ge)
        wall = bootstrap_ci([_num(r["wall_s"]) for r in mine])
        lines.append(
            f"| {v} | {100 * ci.mean:.2f}% [{100 * ci.lo:.2f}%, {100 * ci.hi:.2f}%] | "
            f"{100 * executed.mean:.2f}% [{100 * executed.lo:.2f}%, {100 * executed.hi:.2f}%] | "
            f"{sum(int(r['assigned']) for r in mine)}/{sum(int(r['tasks']) for r in mine)} | "
            f"{sum(int(r['violations']) for r in mine)} | "
            f"{_fmt(wall.mean, 2)} [{_fmt(wall.lo, 2)}, {_fmt(wall.hi, 2)}] |"
        )
        if v != exp.exact:
            tests[v] = wilcoxon_paired(planned_a, planned_b)
    lines += [
        "",
        "Paired Wilcoxon tests on planned objective against the MILP incumbent. "
        "Holm correction covers the heuristic comparisons.",
        "",
        "| variant | n | rank-biserial | p | p (Holm) |",
        "|---|---|---|---|---|",
    ]
    adjusted = holm([t.p_value for t in tests.values()])
    for (v, t), p in zip(tests.items(), adjusted, strict=True):
        lines.append(
            f"| {v} | {t.n} | {_fmt(t.rank_biserial)} | {_fmt(t.p_value, 4)} | {_fmt(p, 4)} |"
        )
    return "\n".join(lines) + "\n"


def write_report(exp: Experiment, rows: list[dict[str, Any]], out: Path) -> Path:
    """Write Markdown and, when enabled, figures from the same completed results."""
    body = gap_report(exp, rows) if exp.kind == "gap" else simulation_report(exp, rows)
    path = out / "report.md"
    path.write_text(body)
    if exp.figures:
        import pandas as pd

        from uavsim.viz.plots import save_gap_figures, save_report_figures

        if exp.kind == "gap":
            assert exp.exact is not None
            figures = save_gap_figures(pd.DataFrame(rows), exp.exact, out / "figures")
        else:
            figures = save_report_figures(out, seed=exp.seeds[0])
        links = [
            f"- [{p.stem.replace('_', ' ')}]({p.relative_to(out)})"
            for p in figures
            if p.suffix == ".pdf"
        ]
        if links:
            path.write_text(body + "\n## Figures\n\n" + "\n".join(links) + "\n")
    return path
