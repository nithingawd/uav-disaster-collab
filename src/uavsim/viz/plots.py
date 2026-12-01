"""Figures: the debug world map (Phase 1), energy-model validation (Phase 2) and the
experiment report figures (PRD 9.12, Phase 8A.5).

All styling comes from ``uavsim.viz.style``. This module sets the figure *content* (data,
axes, series, labels) and no colours, sizes or fonts of its own: a series that needs a
fixed meaning asks ``style.semantic_color`` and falls back to Matplotlib's cycle (``Cn``).
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

import matplotlib as mpl
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.typing import ColorType
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from uavsim.core.geometry import circle
from uavsim.core.types import TaskType, UAVSpec
from uavsim.energy.fixed_wing import FixedWingVTOLModel
from uavsim.energy.models import (
    EnergyModel,
    FleetEnergyModel,
    endurance_table,
    hover_endurance_s,
    min_power_speed,
)
from uavsim.metrics.stats import bootstrap_ci
from uavsim.viz import style
from uavsim.world.world import World


def _outline(ax: Axes, geoms: Iterable[BaseGeometry], label: str) -> None:
    """Draw polygon outlines in one cycle colour with a single legend entry."""
    color: ColorType | None = None
    for g in geoms:
        parts = g.geoms if isinstance(g, MultiPolygon) else [g]
        for part in parts:
            if not isinstance(part, Polygon) or part.is_empty:
                continue
            xs, ys = part.exterior.xy
            (line,) = ax.plot(xs, ys, color=color, label=label if color is None else None)
            color = line.get_color()


def plot_world(world: World) -> Figure:
    """Static map of the world at its current time (engineering debug view)."""
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        sx, sy = world.cfg.world.size_m
        img = ax.imshow(world.map.heights, origin="lower", extent=(0, sx, 0, sy))
        fig.colorbar(img, ax=ax, label="building height (m)", shrink=0.8)

        h = world.hazards
        _outline(ax, [z.polygon for z in world.collapsed], "collapsed zone")
        _outline(ax, [f.footprint_at(world.t) for f in h.floods.values()], "flood")
        _outline(
            ax, [n.footprint for n in h.nfzs.values() if n.active(world.t)], "no-fly zone (active)"
        )
        _outline(ax, [circle(f.cx, f.cy, f.radius_m) for f in h.fires.values()], "fire / smoke")
        _outline(
            ax,
            [b.polygon for b in world.comm.blackouts if b.active(world.t)],
            "comm blackout",
        )

        g = world.comm_graph
        edge_color: ColorType | None = None
        pos = {
            **{u.id: u.pos for u in world.uavs.values()},
            **{s.id: s.pos for s in world.stations.values()},
        }
        for a, b in sorted(g.edges()):
            pa, pb = pos[a], pos[b]
            (line,) = ax.plot(
                [pa.x, pb.x],
                [pa.y, pb.y],
                color=edge_color,
                label="comm link" if edge_color is None else None,
            )
            edge_color = line.get_color()

        tasks = world.visible_tasks()
        for ttype in TaskType:
            pts = [t.location for t in tasks.values() if t.type == ttype]
            if pts:
                ax.scatter([p.x for p in pts], [p.y for p in pts], label=f"task {ttype}")

        sts = list(world.stations.values())
        ax.scatter([s.pos.x for s in sts], [s.pos.y for s in sts], label="station")
        for s in sts:
            ax.annotate(s.id + ("" if s.online else " (offline)"), (s.pos.x, s.pos.y))

        live = [u for u in world.uavs.values() if u.mode != "FAILED"]
        if live:
            ax.scatter([u.pos.x for u in live], [u.pos.y for u in live], label="UAV")

        ax.set_xlim(0, sx)
        ax.set_ylim(0, sy)
        ax.set_aspect("equal")
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
        ax.set_title(f"{world.scenario.name}  t = {world.t:.0f} s  seed = {world.cfg.sim.seed}")
        ax.legend()
        fig.tight_layout()
    return fig


def save_world_plot(world: World, out: Path) -> Path:
    """Render ``plot_world`` to ``out`` (parent directories are created)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    fig = plot_world(world)
    fig.savefig(out, bbox_inches="tight")
    return out


# --------------------------------------------------------------------------------------
# Energy-model validation (Phase 2). Matplotlib defaults only, as for the world map.
# --------------------------------------------------------------------------------------


def _min_wing_speed(model: EnergyModel, spec: UAVSpec) -> float | None:
    fw = model.fixed_wing if isinstance(model, FleetEnergyModel) else model
    if spec.is_fixed_wing and isinstance(fw, FixedWingVTOLModel):
        return fw.min_wing_speed(spec)
    return None


def plot_power_vs_speed(model: EnergyModel, specs: Sequence[UAVSpec]) -> Figure:
    """Level-flight bus power against airspeed, one panel per class (the U-curve).

    For a VTOL the rotor-borne curve covers the full range, and the wing-borne curve
    starts at the minimum wing speed.
    """
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        axes = fig.subplots(2, (len(specs) + 1) // 2, squeeze=False).ravel()
        for ax, s in zip(axes, specs, strict=False):
            v = np.linspace(0.0, s.max_speed, 301)
            rotor = [model.power(s, float(x), hover=True) for x in v]
            ax.plot(v, rotor, label="rotor-borne")
            v_wing = _min_wing_speed(model, s)
            if v_wing is not None:
                vw = v[v >= v_wing]
                ax.plot(vw, [model.power(s, float(x)) for x in vw], label="wing-borne")
            v_min, p_min = min_power_speed(model, s)
            ax.scatter([v_min], [p_min], label=f"min power {v_min:.1f} m/s")
            ax.axvline(s.cruise_speed, linestyle="--", label=f"cruise {s.cruise_speed:g} m/s")
            ax.set_title(s.cls)
            ax.set_xlabel("airspeed (m/s)")
            ax.set_ylabel("bus power (W)")
            ax.set_ylim(bottom=0)
            ax.legend()
        for ax in axes[len(specs) :]:
            ax.set_visible(False)
        fig.suptitle("Power vs. airspeed (still air, no payload)")
        fig.tight_layout()
    return fig


def plot_endurance_vs_payload(
    model: EnergyModel, specs: Sequence[UAVSpec], usable_fraction: float = 0.9
) -> Figure:
    """Hover endurance (full pack, no reserve) against payload, up to each class's max."""
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        for s in specs:
            m = np.linspace(0.0, s.max_payload_kg, 41)
            minutes = [hover_endurance_s(model, s, float(x), usable_fraction) / 60 for x in m]
            ax.plot(m, minutes, label=s.cls)
        ax.set_xlabel("payload (kg)")
        ax.set_ylabel("hover endurance (min)")
        ax.set_ylim(bottom=0)
        ax.set_title("Hover endurance vs. payload (usable energy, no reserve)")
        ax.legend()
        fig.tight_layout()
    return fig


def plot_hover_vs_cruise(
    model: EnergyModel, specs: Sequence[UAVSpec], usable_fraction: float = 0.9
) -> Figure:
    """Hover vs. cruise: bus power and endurance per class (grouped bars)."""
    rows = endurance_table(model, specs, usable_fraction)
    x = np.arange(len(rows))
    w = 0.4
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax_p, ax_e = fig.subplots(2, 1)
        ax_p.bar(x - w / 2, [r.hover_w for r in rows], w, label="hover")
        ax_p.bar(x + w / 2, [r.cruise_w for r in rows], w, label="cruise")
        ax_p.set_ylabel("bus power (W)")
        ax_e.bar(x - w / 2, [r.hover_endurance_min for r in rows], w, label="hover")
        ax_e.bar(x + w / 2, [r.cruise_endurance_min for r in rows], w, label="cruise")
        ax_e.set_ylabel("endurance (min)")
        for ax in (ax_p, ax_e):
            ax.set_xticks(x, [r.cls for r in rows])
            ax.legend()
        fig.suptitle("Hover vs. cruise (still air, no payload, no reserve)")
        fig.tight_layout()
    return fig


def save_energy_plots(
    model: EnergyModel, specs: Sequence[UAVSpec], out_dir: Path, usable_fraction: float = 0.9
) -> list[Path]:
    """Write the three Phase 2 validation figures to ``out_dir``; return their paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    figs = {
        "power_vs_speed.png": plot_power_vs_speed(model, specs),
        "endurance_vs_payload.png": plot_endurance_vs_payload(model, specs, usable_fraction),
        "hover_vs_cruise.png": plot_hover_vs_cruise(model, specs, usable_fraction),
    }
    paths = []
    for name, fig in figs.items():
        p = out_dir / name
        fig.savefig(p, bbox_inches="tight")
        paths.append(p)
    return paths


# --------------------------------------------------------------------------------------
# Experiment report figures (PRD 9.12). Content only; style from tokens in Phase 8B.
# --------------------------------------------------------------------------------------

# UAV activity categories of the Gantt chart, from the tick ``mode`` column.
ACTIVITY = {
    "TASK": "task",
    "TRANSIT": "transit",
    "RTB": "transit",
    "CHARGING": "charging",
    "QUEUED": "queue",
}


def _color(meaning: str, i: int) -> ColorType:
    return style.semantic_color(meaning) or f"C{i % 10}"


def _ci(xs: Iterable[float]) -> tuple[float, float, float]:
    m = bootstrap_ci(list(xs))
    return m.mean, m.mean - m.lo, m.hi - m.mean


def plot_kpi_bars(results: pd.DataFrame, metric: str, variant_col: str = "variant") -> Figure:
    """Mean of ``metric`` per variant with its 95 % bootstrap CI (one bar per variant)."""
    variants = list(dict.fromkeys(results[variant_col]))
    stats = [_ci(results.loc[results[variant_col] == v, metric]) for v in variants]
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        ax.bar(
            variants,
            [m for m, _, _ in stats],
            yerr=np.array([[lo for _, lo, _ in stats], [hi for _, _, hi in stats]]),
            capsize=4,
        )
        ax.set_ylabel(metric)
        ax.set_title(f"{metric}: mean and 95% CI over seeds")
        fig.tight_layout()
    return fig


def plot_soc_traces(ticks: pd.DataFrame, reserve_wh: Mapping[str, float] | None = None) -> Figure:
    """State of charge over time per UAV, with each UAV's reserve floor (PRD 21.4 item 4)."""
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        for i, (uid, g) in enumerate(ticks.groupby("uav_id", sort=True)):
            c = _color(f"uav.{uid}", i)
            ax.plot(g["t"], g["soc_wh"], color=c, label=str(uid))
            if reserve_wh and uid in reserve_wh:
                ax.axhline(reserve_wh[str(uid)], color=c, linestyle="--")
        ax.set_xlabel("time (s)")
        ax.set_ylabel("SoC (Wh)")
        ax.set_title("SoC per UAV (dashed: reserve floor)")
        ax.set_ylim(bottom=0)
        ax.legend(ncols=2)
        fig.tight_layout()
    return fig


def activity_segments(ticks: pd.DataFrame) -> dict[str, list[tuple[str, float, float]]]:
    """Per UAV, ``(activity, start_s, duration_s)`` runs of the ``ACTIVITY`` categories."""
    out: dict[str, list[tuple[str, float, float]]] = {}
    for uid, g in ticks.sort_values("t").groupby("uav_id", sort=True):
        t = g["t"].to_numpy()
        act = g["mode"].map(ACTIVITY).to_numpy()
        dt = float(np.median(np.diff(t))) if len(t) > 1 else 1.0
        segs: list[tuple[str, float, float]] = []
        start = 0
        for i in range(1, len(t) + 1):
            if i == len(t) or act[i] != act[start]:
                if isinstance(act[start], str):
                    segs.append((act[start], float(t[start]), float(t[i - 1] - t[start] + dt)))
                start = i
        out[str(uid)] = segs
    return out


def plot_activity_gantt(ticks: pd.DataFrame) -> Figure:
    """UAV activity over time: task, transit, charging and queue (PRD 9.12)."""
    segs = activity_segments(ticks)
    kinds = list(dict.fromkeys(ACTIVITY.values()))
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        uavs = sorted(segs)
        for k_i, kind in enumerate(kinds):
            c = _color(f"activity.{kind}", k_i)
            label: str | None = kind  # legend entry on the first bar of each activity only
            for row, uid in enumerate(uavs):
                bars = [(s, d) for a, s, d in segs[uid] if a == kind]
                if bars:
                    ax.broken_barh(bars, (row - 0.4, 0.8), facecolors=c, label=label)
                    label = None
        ax.set_yticks(range(len(uavs)), uavs)
        ax.set_xlabel("time (s)")
        ax.set_title("UAV activity")
        ax.legend()
        fig.tight_layout()
    return fig


def plot_station_occupancy(stations: pd.DataFrame) -> Figure:
    """Occupied pads and queue length over time, one panel per station."""
    ids = sorted(stations["station_id"].unique())
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        axes = fig.subplots(len(ids), 1, sharex=True, squeeze=False).ravel()
        for ax, sid in zip(axes, ids, strict=True):
            g = stations[stations["station_id"] == sid].sort_values("t")
            ax.step(
                g["t"],
                g["occupancy"],
                where="post",
                color=_color("station.occupancy", 0),
                label="occupied",
            )
            ax.step(
                g["t"],
                g["queue_len"],
                where="post",
                color=_color("station.queue", 1),
                label="queue",
            )
            off = g.loc[~g["online"].astype(bool), "t"]
            if len(off):
                ax.plot(
                    off,
                    np.zeros(len(off)),
                    "|",
                    color=_color("station.offline", 2),
                    label="offline",
                )
            ax.set_ylabel(str(sid))
            ax.legend(loc="upper right")
        axes[-1].set_xlabel("time (s)")
        fig.suptitle("Station occupancy and queue")
        fig.tight_layout()
    return fig


def plot_response_cdf(times: Mapping[str, Sequence[float]]) -> Figure:
    """Empirical CDF of critical-task response times (release to start), per variant."""
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        for i, (name, xs) in enumerate(times.items()):
            x = np.sort(np.asarray(xs, dtype=float))
            if x.size:
                ax.step(
                    x,
                    np.arange(1, x.size + 1) / x.size,
                    where="post",
                    color=_color(f"variant.{name}", i),
                    label=f"{name} (n={x.size})",
                )
        ax.set_xlabel("critical response time (s)")
        ax.set_ylabel("fraction of critical tasks started")
        ax.set_ylim(0, 1)
        ax.set_title("Critical response time CDF")
        ax.legend()
        fig.tight_layout()
    return fig


def pareto_front(points: Mapping[str, tuple[float, float]]) -> list[str]:
    """Names of the points not dominated for (lower x, higher y), sorted by x."""
    front = [
        n
        for n, (x, y) in points.items()
        if not any((x2 <= x and y2 >= y) and (x2, y2) != (x, y) for x2, y2 in points.values())
    ]
    return sorted(front, key=lambda n: points[n][0])


def plot_pareto(
    results: pd.DataFrame,
    x: str = "energy_per_task_wh",
    y: str = "pwc",
    variant_col: str = "variant",
) -> Figure:
    """Mean ``y`` (higher is better) against mean ``x`` (lower is better) per variant, with
    95 % CIs and the Pareto front."""
    variants = list(dict.fromkeys(results[variant_col]))
    sx = {v: _ci(results.loc[results[variant_col] == v, x]) for v in variants}
    sy = {v: _ci(results.loc[results[variant_col] == v, y]) for v in variants}
    front = pareto_front({v: (sx[v][0], sy[v][0]) for v in variants})
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        for i, v in enumerate(variants):
            ax.errorbar(
                sx[v][0],
                sy[v][0],
                xerr=[[sx[v][1]], [sx[v][2]]],
                yerr=[[sy[v][1]], [sy[v][2]]],
                fmt="o",
                color=_color(f"variant.{v}", i),
                label=v,
            )
        ax.plot(
            [sx[v][0] for v in front],
            [sy[v][0] for v in front],
            linestyle="--",
            label="Pareto front",
        )
        ax.set_xlabel(f"{x} (lower is better)")
        ax.set_ylabel(f"{y} (higher is better)")
        ax.set_title(f"{y} vs {x}")
        ax.legend()
        fig.tight_layout()
    return fig


def plot_scalability(results: pd.DataFrame, x: str, y: str, variant_col: str = "variant") -> Figure:
    """Mean ``y`` with 95 % CI against a size parameter ``x``, one curve per variant."""
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        for i, (v, g) in enumerate(results.groupby(variant_col, sort=False)):
            xs = sorted(g[x].unique())
            st = [_ci(g.loc[g[x] == xv, y]) for xv in xs]
            ax.errorbar(
                xs,
                [m for m, _, _ in st],
                yerr=[[lo for _, lo, _ in st], [hi for _, _, hi in st]],
                marker="o",
                capsize=3,
                color=_color(f"variant.{v}", i),
                label=str(v),
            )
        ax.set_xlabel(x)
        ax.set_ylabel(y)
        ax.set_title(f"{y} vs {x}")
        ax.legend()
        fig.tight_layout()
    return fig


REPORT_KPIS = (
    "pwc",
    "energy_per_task_wh",
    "critical_response_time_s",
    "deadline_satisfaction_rate",
)


_SEED = re.compile(r"_s(\d+)_")


def latest_runs(variant_dir: Path) -> dict[int, Path]:
    """Seed -> newest run directory. A rerun of an experiment adds runs next to the old
    ones; run ids start with a UTC timestamp, so the newest sorts last."""
    out: dict[int, Path] = {}
    for d in sorted(variant_dir.iterdir()):
        m = _SEED.search(d.name)
        if m and (d / "summary.json").is_file():
            out[int(m.group(1))] = d
    return out


def save_report_figures(exp_dir: Path, out_dir: Path | None = None, seed: int = 1) -> list[Path]:
    """All report figures for an experiment directory (``results.csv`` and ``runs/``).

    KPI bars, Pareto and the response CDF use every run; SoC traces, the activity Gantt and
    station occupancy use each variant's run of ``seed``. A sweep with an ``n_uavs`` column
    also gets scalability curves.
    """
    out = out_dir or exp_dir / "figures"
    out.mkdir(parents=True, exist_ok=True)
    res = pd.read_csv(exp_dir / "results.csv")
    figs: dict[str, Figure] = {}
    for k in REPORT_KPIS:
        if k in res.columns:
            figs[f"kpi_{k}.png"] = plot_kpi_bars(res, k)
    if {"pwc", "energy_per_task_wh"} <= set(res.columns):
        figs["pareto_pwc_energy.png"] = plot_pareto(res)
    if "n_uavs" in res.columns:
        for k in ("wall_s", "latency_p95_s", "pwc"):
            if k in res.columns:
                figs[f"scalability_{k}.png"] = plot_scalability(res, "n_uavs", k)
    times: dict[str, list[float]] = {}
    for vdir in sorted(p for p in (exp_dir / "runs").glob("*") if p.is_dir()):
        runs = latest_runs(vdir)
        for run in runs.values():
            extra = json.loads((run / "summary.json").read_text()).get("kpi_extras", {})
            times.setdefault(vdir.name, []).extend(extra.get("critical_response_times_s") or [])
        r = runs.get(seed)
        if r is None:
            continue
        ticks = pd.read_parquet(r / "ticks.parquet")
        per_uav = json.loads((r / "summary.json").read_text()).get("per_uav", {})
        floors = {u: d["reserve_floor_wh"] for u, d in per_uav.items() if "reserve_floor_wh" in d}
        figs[f"soc_{vdir.name}_s{seed}.png"] = plot_soc_traces(ticks, floors)
        figs[f"activity_{vdir.name}_s{seed}.png"] = plot_activity_gantt(ticks)
        if (r / "stations.parquet").is_file():
            figs[f"stations_{vdir.name}_s{seed}.png"] = plot_station_occupancy(
                pd.read_parquet(r / "stations.parquet")
            )
    if any(times.values()):
        figs["response_cdf.png"] = plot_response_cdf(times)
    paths = []
    for name, fig in figs.items():
        p = out / name
        fig.savefig(p, bbox_inches="tight")
        paths.append(p)
    return paths
