"""Figures: the debug world map (Phase 1), energy-model validation (Phase 2) and the
experiment report figures (PRD 9.12, Phase 8A.5, styled in 8B.11).

All styling comes from ``uavsim.viz.style``. This module sets the figure *content* (data,
axes, series, labels) and no colours, sizes or fonts of its own: a series that needs a
fixed meaning asks ``style`` and falls back to Matplotlib's cycle (``Cn``). The print rules
(``docs/design/shape/figures.md``): no in-figure titles (captions carry them), sentence-case
axis labels with units, direct labels where they fit, and every series told apart by line
style, marker or fill pattern as well as ink.
"""

import html
import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations
from pathlib import Path
from typing import Any

import matplotlib as mpl
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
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


def _offset() -> float:
    """Gap between a mark and its direct label, in points."""
    return style.size("label_offset_pt") or 0.0


def _panel_label(ax: Axes, text: str, above: bool = False) -> None:
    """Name a small-multiple panel at its top-left corner, inside or just above the axes
    (not a title: captions carry titles)."""
    o = _offset()
    ax.annotate(
        text,
        (0, 1),
        xycoords="axes fraction",
        xytext=(0, o) if above else (o, -o),
        textcoords="offset points",
        ha="left",
        va="bottom" if above else "top",
    )


def _save(figs: Mapping[str, Figure], out_dir: Path) -> list[Path]:
    """Write each figure as vector PDF and PNG; return the paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    # savefig reads dpi, facecolour and the PDF font type (Type 42) at save time.
    with mpl.rc_context(style.rc_params()):
        for stem, fig in figs.items():
            for ext in ("png", "pdf"):
                p = out_dir / f"{stem}.{ext}"
                fig.savefig(p, bbox_inches="tight")
                paths.append(p)
    return paths


def _outline(ax: Axes, geoms: Iterable[BaseGeometry], label: str) -> None:
    """Draw polygon outlines in one cycle style with a single legend entry."""
    kw: dict[str, Any] = {}
    for g in geoms:
        parts = g.geoms if isinstance(g, MultiPolygon) else [g]
        for part in parts:
            if not isinstance(part, Polygon) or part.is_empty:
                continue
            xs, ys = part.exterior.xy
            (line,) = ax.plot(xs, ys, label=None if kw else label, **kw)
            kw = {"color": line.get_color(), "linestyle": line.get_linestyle()}


def plot_world(world: World) -> Figure:
    """Static map of the world at its current time (engineering debug view)."""
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs(kind="map"))
        ax = fig.subplots()
        sx, sy = world.cfg.world.size_m
        img = ax.imshow(world.map.heights, origin="lower", extent=(0, sx, 0, sy))
        fig.colorbar(img, ax=ax, label="Building height (m)", shrink=0.8)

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
        edge_kw: dict[str, Any] = {}
        pos = {
            **{u.id: u.pos for u in world.uavs.values()},
            **{s.id: s.pos for s in world.stations.values()},
        }
        for a, b in sorted(g.edges()):
            pa, pb = pos[a], pos[b]
            (line,) = ax.plot(
                [pa.x, pb.x], [pa.y, pb.y], label=None if edge_kw else "comm link", **edge_kw
            )
            edge_kw = {"color": line.get_color(), "linestyle": line.get_linestyle()}

        # Point layers: each differs by marker as well as ink (grayscale-safe).
        points: list[tuple[str, list[float], list[float]]] = []
        tasks = world.visible_tasks()
        for ttype in TaskType:
            pts = [t.location for t in tasks.values() if t.type == ttype]
            if pts:
                points.append((f"task {ttype}", [p.x for p in pts], [p.y for p in pts]))
        sts = list(world.stations.values())
        points.append(("station", [s.pos.x for s in sts], [s.pos.y for s in sts]))
        live = [u for u in world.uavs.values() if u.mode != "FAILED"]
        if live:
            points.append(("UAV", [u.pos.x for u in live], [u.pos.y for u in live]))
        for i, (label, xs, ys) in enumerate(points):
            st = style.series_style(i)
            # More layers than series styles: the wrapped-around ones are drawn hollow.
            hollow = st in [style.series_style(j) for j in range(i)]
            ax.scatter(
                xs,
                ys,
                marker=st["marker"],
                label=label,
                facecolors="none" if hollow else st["color"],
                edgecolors=st["color"],
            )
        for s in sts:
            ax.annotate(s.id + ("" if s.online else " (offline)"), (s.pos.x, s.pos.y))

        ax.set_xlim(0, sx)
        ax.set_ylim(0, sy)
        ax.set_aspect("equal")
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
        ax.grid(visible=False)
        ax.legend(loc="upper left", bbox_to_anchor=(1.25, 1))
    return fig


def save_world_plot(world: World, out: Path) -> Path:
    """Render ``plot_world`` to ``out`` (parent directories are created)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    fig = plot_world(world)
    with mpl.rc_context(style.rc_params()):
        fig.savefig(out, bbox_inches="tight")
    return out


# --------------------------------------------------------------------------------------
# Energy-model validation (Phase 2), re-rendered in the token style (PRD 8B.11).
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
        fig = Figure(**style.figure_kwargs(kind="wide"))
        axes = fig.subplots(1, len(specs), squeeze=False).ravel()
        for ax, s in zip(axes, specs, strict=True):
            v = np.linspace(0.0, s.max_speed, 301)
            rotor = [model.power(s, float(x), hover=True) for x in v]
            ax.plot(v, rotor, label="rotor-borne")
            v_wing = _min_wing_speed(model, s)
            if v_wing is not None:
                vw = v[v >= v_wing]
                ax.plot(vw, [model.power(s, float(x)) for x in vw], label="wing-borne")
            v_min, p_min = min_power_speed(model, s)
            ax.plot([v_min], [p_min], linestyle="none", label="minimum power", **_marker(2))
            ax.axvline(
                s.cruise_speed,
                linestyle="--",
                color=style.semantic_color("figure.reference"),
                label="cruise speed",
            )
            _panel_label(ax, s.cls, above=True)
            ax.set_xlabel("Airspeed (m/s)")
            ax.set_ylim(bottom=0)
        axes[0].set_ylabel("Bus power (W)")
        handles, labels = [], []
        for ax in axes:  # one shared legend with every series once
            for h, lab in zip(*ax.get_legend_handles_labels(), strict=True):
                if lab not in labels:
                    handles.append(h)
                    labels.append(lab)
        fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(0.5, 1), ncols=4)
        fig.tight_layout()
    return fig


def _marker(i: int) -> dict[str, Any]:
    st = style.series_style(i)
    return {"color": st["color"], "marker": st["marker"]}


def plot_endurance_vs_payload(
    model: EnergyModel, specs: Sequence[UAVSpec], usable_fraction: float = 0.9
) -> Figure:
    """Hover endurance (full pack, no reserve) against payload, up to each class's max."""
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        o = _offset()
        for s in specs:
            m = np.linspace(0.0, s.max_payload_kg, 41)
            minutes = [hover_endurance_s(model, s, float(x), usable_fraction) / 60 for x in m]
            (line,) = ax.plot(m, minutes)
            ax.annotate(
                s.cls,
                (m[-1], minutes[-1]),
                xytext=(o, 0),
                textcoords="offset points",
                va="center",
                color=line.get_color(),
            )
        ax.set_xlabel("Payload (kg)")
        ax.set_ylabel("Hover endurance (min)")
        ax.set_ylim(bottom=0)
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
        ax_p, ax_e = fig.subplots(2, 1, sharex=True)
        ax_p.bar(x - w / 2, [r.hover_w for r in rows], w, label="hover")
        ax_p.bar(x + w / 2, [r.cruise_w for r in rows], w, label="cruise")
        ax_p.set_ylabel("Bus power (W)")
        ax_e.bar(x - w / 2, [r.hover_endurance_min for r in rows], w)
        ax_e.bar(x + w / 2, [r.cruise_endurance_min for r in rows], w)
        ax_e.set_ylabel("Endurance (min)")
        ax_e.set_xticks(x, [r.cls for r in rows])
        for ax in (ax_p, ax_e):
            ax.grid(axis="x", visible=False)
        ax_p.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2)
        fig.tight_layout()
    return fig


def save_energy_plots(
    model: EnergyModel, specs: Sequence[UAVSpec], out_dir: Path, usable_fraction: float = 0.9
) -> list[Path]:
    """Write the three Phase 2 validation figures (PNG and PDF) to ``out_dir``."""
    figs = {
        "power_vs_speed": plot_power_vs_speed(model, specs),
        "endurance_vs_payload": plot_endurance_vs_payload(model, specs, usable_fraction),
        "hover_vs_cruise": plot_hover_vs_cruise(model, specs, usable_fraction),
    }
    return _save(figs, out_dir)


# --------------------------------------------------------------------------------------
# Experiment report figures (PRD 9.12, figures.md section 6).
# --------------------------------------------------------------------------------------

# UAV activity categories of the Gantt chart, from the tick ``mode`` column.
ACTIVITY = {
    "TASK": "task",
    "TRANSIT": "transit",
    "RTB": "transit",
    "CHARGING": "charging",
    "QUEUED": "queue",
}

# Variant names that mark the proposed method (course purple, series style 0).
PROPOSED = ("joint", "replanning", "proposed")

# Rows above which a Gantt goes double-column and SoC traces become small multiples.
MAX_SINGLE_COLUMN_ROWS = 13

# Axis labels: sentence case with units.
LABELS = {
    "pwc": "Priority-weighted completion",
    "energy_per_task_wh": "Energy per task (Wh)",
    "critical_response_time_s": "Critical response time (s)",
    "deadline_satisfaction_rate": "Deadline satisfaction rate",
    "wall_s": "Wall-clock time (s)",
    "latency_p95_s": "Planning latency, 95th percentile (s)",
    "n_uavs": "Fleet size (UAVs)",
    "peak_rss_mib": "Peak resident memory (MiB)",
    "incumbent_gap_pct": "Gap to MILP incumbent (%)",
    "mtbf_s": "Mean time between UAV failures (s)",
    "arrival_rate_per_min": "Task arrivals (per minute)",
    "scripted_outages": "Scripted station outages",
}


def label(column: str) -> str:
    """Axis label for a results column."""
    return LABELS.get(column, column.replace("_", " ").capitalize())


def is_proposed(variant: str) -> bool:
    return any(p in variant for p in PROPOSED)


def variant_styles(variants: Iterable[Any]) -> dict[str, dict[str, Any]]:
    """Variant -> ink, line style and marker. The proposed method comes first (purple),
    the rest by sorted name, so one variant keeps one style in every figure of an
    experiment. A ``color.semantic.variant.<name>`` token overrides the ink."""
    order = sorted({str(v) for v in variants}, key=lambda n: (not is_proposed(n), n))
    out = {}
    for i, n in enumerate(order):
        st = style.series_style(i)
        st.setdefault("marker", "o")  # a dot plot needs a mark even without tokens
        c = style.semantic_color(f"variant.{n}")
        out[n] = {**st, "color": c} if c else st
    return out


def _color(meaning: str, i: int) -> ColorType:
    return style.semantic_color(meaning) or f"C{i % 10}"


def _ci(xs: Iterable[float]) -> tuple[float, float, float]:
    m = bootstrap_ci(list(xs))
    return m.mean, m.mean - m.lo, m.hi - m.mean


def plot_kpi_bars(results: pd.DataFrame, metric: str, variant_col: str = "variant") -> Figure:
    """Mean of ``metric`` per variant as a dot with its 95 % bootstrap CI whisker, each
    seed a faint dot behind it. The proposed method is the top row; the others follow by
    mean, largest first (figures.md section 6: replaces bars)."""
    styles = variant_styles(results[variant_col])
    vals = {
        v: results.loc[results[variant_col].astype(str) == v, metric].astype(float).dropna()
        for v in styles
    }
    stats = {v: _ci(vals[v]) for v in styles}
    rows = [v for v in styles if is_proposed(v)]
    rows += sorted((v for v in styles if not is_proposed(v)), key=lambda v: -stats[v][0])
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        for y, v in enumerate(rows):
            st = styles[v]
            ax.plot(
                vals[v],
                np.full(len(vals[v]), y),
                linestyle="none",
                marker=st["marker"],
                color=st["color"],
                alpha=style.alpha("seed"),
            )
            m, lo, hi = stats[v]
            ax.errorbar(
                m, y, xerr=[[lo], [hi]], linestyle="none", marker=st["marker"], color=st["color"]
            )
        ax.set_yticks(range(len(rows)), [f"{v} (n={len(vals[v])})" for v in rows])
        ax.set_ylim(len(rows) - 0.5, -0.5)  # first row on top
        ax.grid(axis="y", visible=False)
        ax.set_xlabel(f"{label(metric)}: mean and 95 % CI")
        fig.tight_layout()
    return fig


def plot_soc_traces(
    ticks: pd.DataFrame,
    reserve_wh: Mapping[str, float] | None = None,
    classes: Mapping[str, str] | None = None,
) -> Figure:
    """State of charge over time per UAV in neutral ink, the UAV with the least margin
    over its reserve emphasised and labelled. Each UAV's reserve floor is a dashed line
    in the same ink (PRD 21.4 item 4). Above 13 UAVs with ``classes`` given, one panel
    per class."""
    floors = reserve_wh or {}
    groups = {str(u): g for u, g in ticks.groupby("uav_id", sort=True)}
    margin = {u: float((g["soc_wh"] - floors.get(u, 0.0)).min()) for u, g in groups.items()}
    low = min(margin, key=lambda u: margin[u])
    panels: dict[str, list[str]] = {}
    if classes and len(groups) > MAX_SINGLE_COLUMN_ROWS:
        for u in groups:
            panels.setdefault(classes.get(u, "other"), []).append(u)
    else:
        panels[""] = list(groups)
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs(kind="wide" if len(panels) > 1 else "single"))
        axes = fig.subplots(1, len(panels), sharey=True, squeeze=False).ravel()
        for ax, (cls, uids) in zip(axes, panels.items(), strict=True):
            for u in uids:
                g, emph = groups[u], u == low
                (line,) = ax.plot(
                    g["t"],
                    g["soc_wh"],
                    color=style.semantic_color("soc.emphasis" if emph else "soc.trace"),
                    linestyle="-",
                    linewidth=None if emph else style.size("line_width_muted"),
                    zorder=3 if emph else 2,
                )
                if u in floors:
                    ax.axhline(
                        floors[u],
                        color=line.get_color(),
                        linewidth=line.get_linewidth(),
                        linestyle="--",
                        zorder=line.get_zorder(),
                    )
                if emph:
                    ax.annotate(
                        f"{u}, least margin",
                        (float(g["t"].iloc[-1]), float(g["soc_wh"].iloc[-1])),
                        xytext=(_offset(), 0),
                        textcoords="offset points",
                        va="center",
                        color=line.get_color(),
                    )
            if cls:
                _panel_label(ax, cls)
            ax.set_xlabel("Time (s)")
            ax.set_ylim(bottom=0)
        axes[0].set_ylabel("State of charge (Wh)")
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
    """UAV activity over time: task, transit, charging and queue, each an ink plus a fill
    pattern, and each UAV's failure as a thin rule in its row (PRD 9.12)."""
    segs = activity_segments(ticks)
    kinds = list(dict.fromkeys(ACTIVITY.values()))
    uavs = sorted(segs)
    failed = ticks[ticks["mode"] == "FAILED"].groupby("uav_id")["t"].min()
    with mpl.rc_context(style.rc_params()):
        fig = Figure(
            **style.figure_kwargs(kind="wide" if len(uavs) > MAX_SINGLE_COLUMN_ROWS else "single")
        )
        ax = fig.subplots()
        ground = mpl.rcParams["axes.facecolor"]  # pattern lines in paper ink, over the fill
        for k_i, act in enumerate(kinds):
            c = _color(f"activity.{act}", k_i)
            lab: str | None = act  # legend entry on the first bar of each activity only
            for row, uid in enumerate(uavs):
                bars = [(s, d) for a, s, d in segs[uid] if a == act]
                if bars:
                    ax.broken_barh(
                        bars,
                        (row - 0.4, 0.8),
                        facecolors=c,
                        edgecolors=ground,
                        linewidth=0,
                        hatch=style.hatch(f"activity.{act}"),
                        label=lab,
                    )
                    lab = None
        fail_label = "failure"
        for row, uid in enumerate(uavs):
            if uid in failed.index:
                ax.vlines(
                    failed[uid],
                    row - 0.5,
                    row + 0.5,
                    color=style.semantic_color("event.failure"),
                    label=fail_label,
                )
                fail_label = "_nolegend_"
        ax.set_yticks(range(len(uavs)), uavs)
        ax.set_ylim(len(uavs) - 0.5, -0.5)  # first UAV on top
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("Time (s)")
        ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=5, borderaxespad=0)
        fig.tight_layout()
    return fig


def plot_station_occupancy(stations: pd.DataFrame) -> Figure:
    """Occupied pads and queue length over time, one panel per station, with offline
    periods as a hatched band."""
    ids = sorted(stations["station_id"].unique())
    ncols = 1 if len(ids) <= 2 else 2
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs(kind="single" if ncols == 1 else "wide"))
        axes = fig.subplots(
            math.ceil(len(ids) / ncols), ncols, sharex=True, sharey=True, squeeze=False
        )
        for ax, sid in zip(axes.ravel(), ids, strict=False):
            g = stations[stations["station_id"] == sid].sort_values("t")
            t = g["t"].to_numpy(dtype=float)
            ax.step(
                t,
                g["occupancy"],
                where="post",
                color=_color("station.occupancy", 0),
                label="occupied pads",
            )
            ax.step(
                t,
                g["queue_len"],
                where="post",
                color=_color("station.queue", 1),
                linestyle="--",
                label="queue",
            )
            off = ~g["online"].astype(bool).to_numpy()
            dt = float(np.median(np.diff(t))) if len(t) > 1 else 1.0
            edges = np.flatnonzero(np.diff(np.r_[0, off.astype(int), 0]))
            for k, (a, b) in enumerate(zip(edges[::2], edges[1::2], strict=True)):
                ax.axvspan(
                    t[a],
                    t[b - 1] + dt,
                    facecolor="none",
                    edgecolor=_color("station.offline", 2),
                    linewidth=0,
                    hatch=style.hatch("station.offline"),
                    label="offline" if k == 0 else None,
                )
            _panel_label(ax, str(sid))
            ax.set_ylim(bottom=0)
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        for ax in axes.ravel()[len(ids) :]:
            ax.set_visible(False)
        for ax in axes[-1]:
            ax.set_xlabel("Time (s)")
        for ax in axes[:, 0]:
            ax.set_ylabel("UAVs")
        handles: dict[str, Any] = {}
        for ax in axes.ravel():
            for h, lab in zip(*ax.get_legend_handles_labels(), strict=True):
                handles.setdefault(lab, h)
        fig.tight_layout()
        fig.legend(
            list(handles.values()),
            list(handles),
            loc="lower left",
            bbox_to_anchor=(0, 1),
            ncols=3,
            bbox_transform=axes[0, 0].transAxes,
            borderaxespad=0,
        )
    return fig


def plot_response_cdf(times: Mapping[str, Sequence[float]]) -> Figure:
    """Empirical CDF of critical-task response times (release to start), per variant,
    each labelled on its curve with its ``n``."""
    styles = variant_styles(times)
    o = _offset()
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        names = [n for n in times if len(times[n])]
        for i, name in enumerate(names):
            st = styles[str(name)]
            x = np.sort(np.asarray(times[name], dtype=float))
            y = np.arange(1, x.size + 1) / x.size
            ax.step(x, y, where="post", color=st["color"], linestyle=st.get("linestyle"))
            # Labels sit at staggered quantiles so they never share a height.
            q = 0.25 + 0.5 * i / max(len(names) - 1, 1)
            k = min(max(math.ceil(q * x.size) - 1, 0), x.size - 1)
            ax.plot(x[k], y[k], linestyle="none", marker=st["marker"], color=st["color"])
            ax.annotate(
                f"{name} (n={x.size})",
                (x[k], y[k]),
                xytext=(-o, o),
                textcoords="offset points",
                ha="right",
                va="bottom",
                color=st["color"],
            )
        ax.set_xlabel("Critical response time (s)")
        ax.set_ylabel("Critical tasks started (fraction)")
        ax.set_xlim(left=0)
        ax.set_ylim(0, 1)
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
    95 % CI crosses, the Pareto front dashed and variant names beside the points."""
    styles = variant_styles(results[variant_col])
    col = results[variant_col].astype(str)
    sx = {v: _ci(results.loc[col == v, x]) for v in styles}
    sy = {v: _ci(results.loc[col == v, y]) for v in styles}
    front = pareto_front({v: (sx[v][0], sy[v][0]) for v in styles})
    o = _offset()
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        ax.plot(
            [sx[v][0] for v in front],
            [sy[v][0] for v in front],
            linestyle="--",
            color=style.semantic_color("figure.reference"),
            zorder=1,
        )
        for v, st in styles.items():
            ax.errorbar(
                sx[v][0],
                sy[v][0],
                xerr=[[sx[v][1]], [sx[v][2]]],
                yerr=[[sy[v][1]], [sy[v][2]]],
                linestyle="none",
                marker=st["marker"],
                color=st["color"],
            )
            ax.annotate(
                v,
                (sx[v][0], sy[v][0]),
                xytext=(o, o),
                textcoords="offset points",
                color=st["color"],
            )
        ax.set_xlabel(f"{label(x)}, lower is better")
        ax.set_ylabel(f"{label(y)}, higher is better")
        ax.margins(0.2)
        fig.tight_layout()
    return fig


def plot_scalability(results: pd.DataFrame, x: str, y: str, variant_col: str = "variant") -> Figure:
    """Mean ``y`` with 95 % CI against a size parameter ``x``, one labelled curve per
    variant."""
    styles = variant_styles(results[variant_col])
    o = _offset()
    with mpl.rc_context(style.rc_params()):
        fig = Figure(**style.figure_kwargs())
        ax = fig.subplots()
        for v, g in results.groupby(results[variant_col].astype(str), sort=False):
            st = styles[str(v)]
            xs = sorted(g[x].unique())
            means = [_ci(g.loc[g[x] == xv, y]) for xv in xs]
            ax.errorbar(
                xs,
                [m for m, _, _ in means],
                yerr=[[lo for _, lo, _ in means], [hi for _, _, hi in means]],
                elinewidth=style.size("hairline"),
                label=str(v),
                **st,
            )
            ax.annotate(
                str(v),
                (xs[-1], means[-1][0]),
                xytext=(o, 0),
                textcoords="offset points",
                va="center",
                color=st["color"],
            )
        ax.set_xlabel(label(x))
        ax.set_ylabel(label(y))
        fig.tight_layout()
        if len(ax.texts) > 1:
            fig.draw_without_rendering()
            bounds = [text.get_window_extent() for text in ax.texts]
            if any(a.overlaps(b) for a, b in combinations(bounds, 2)):
                for text in list(ax.texts):
                    text.remove()
                ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2)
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


def config_reserve_floors(cfg_path: Path, per_uav: Mapping[str, Any]) -> dict[str, float]:
    """Reserve floors from a run's ``config.yaml``, for runs that predate
    ``per_uav.reserve_floor_wh``: battery floor plus the reserve's fixed part, the formula of
    ``agents.reflexes.reserve_floor_wh``, per UAV class (``per_uav.cls``)."""
    from uavsim.core.config import load_config, load_uav_specs
    from uavsim.energy.battery import BatteryModel
    from uavsim.energy.manager import make_reserve_policy

    cfg = load_config(cfg_path)
    specs = load_uav_specs(cfg.uav_specs_file)
    reserve = make_reserve_policy(cfg.energy)
    out: dict[str, float] = {}
    for uid, d in per_uav.items():
        spec = specs.get(str(d.get("cls")))
        if spec is not None:
            bm = BatteryModel.from_spec(spec, cfg.energy.usable_fraction)
            out[uid] = bm.floor_wh + reserve.reserve_wh(bm, 0.0)
    return out


def save_report_figures(exp_dir: Path, out_dir: Path | None = None, seed: int = 1) -> list[Path]:
    """All report figures for an experiment directory (``results.csv`` and ``runs/``), each
    as vector PDF and 300 dpi PNG.

    KPI dots, Pareto and the response CDF use every run; SoC traces, the activity Gantt and
    station occupancy use each variant's run of ``seed``. A sweep with an ``n_uavs`` column
    also gets scalability curves.
    """
    out = out_dir or exp_dir / "figures"
    res = pd.read_csv(exp_dir / "results.csv")
    figs: dict[str, Figure] = {}
    examples = res
    if {"blackout_fraction", "packet_loss"} <= set(res.columns):
        for loss, subset in res.groupby("packet_loss"):
            for k in ("pwc", "critical_response_time_s", "comm_connectivity"):
                figs[f"blackout_{k}_loss-{loss}"] = plot_scalability(
                    subset, "blackout_fraction", k, "treatment"
                )
        examples = res.loc[
            (res["packet_loss"] == res["packet_loss"].min())
            & (res["blackout_fraction"] == res["blackout_fraction"].max())
        ]
    if "n_uavs" in res.columns:
        for k in ("wall_s", "latency_p95_s", "pwc", "peak_rss_mib"):
            if k in res.columns:
                group = "n_tasks" if "n_tasks" in res.columns else "variant"
                figs[f"scalability_{k}"] = plot_scalability(res, "n_uavs", k, group)
        if "n_tasks" in res.columns and "treatment" in res.columns:
            examples = res.loc[res["n_tasks"] == res["n_tasks"].max()]
    if {"partial", "swap"} <= set(res.columns):
        for (partial, swap), subset in res.groupby(["partial", "swap"]):
            for k in ("pwc", "charging_queue_wait_min", "fleet_utilisation"):
                figs[f"kpi_{k}_partial-{partial}_swap-{swap}"] = plot_kpi_bars(
                    subset, k, "treatment"
                )
        examples = res.loc[
            res["partial"].astype(str).str.lower().eq("true")
            & res["swap"].astype(str).str.lower().eq("true")
        ]
    factors = ("mtbf_s", "arrival_rate_per_min", "scripted_outages")
    if set(factors) <= set(res.columns) and (default := res.loc[res["variant"] == "default"]).size:
        for x in factors:
            subset = res
            for fixed in factors:
                if fixed != x:
                    subset = subset.loc[subset[fixed] == default[fixed].iloc[0]]
            if subset[x].nunique() > 1:
                figs[f"robustness_pwc_by_{x}"] = plot_scalability(
                    subset.assign(condition="Default at other levels"), x, "pwc", "condition"
                )
    if "treatment" not in res.columns:
        for k in REPORT_KPIS:
            if k in res.columns:
                figs[f"kpi_{k}"] = plot_kpi_bars(res, k)
    if {"pwc", "energy_per_task_wh"} <= set(examples.columns):
        figs["pareto_pwc_energy"] = plot_pareto(examples)
    times: dict[str, list[float]] = {}
    selected = set(examples["variant"])
    seeds = set(res["seed"]) if "seed" in res else None
    for vdir in sorted(p for p in (exp_dir / "runs").glob("*") if p.is_dir()):
        if vdir.name not in selected:
            continue
        runs = latest_runs(vdir)
        for run_seed, run in runs.items():
            if seeds is not None and run_seed not in seeds:
                continue
            extra = json.loads((run / "summary.json").read_text()).get("kpi_extras", {})
            times.setdefault(vdir.name, []).extend(extra.get("critical_response_times_s") or [])
        r = runs.get(seed)
        if r is None:
            continue
        ticks = pd.read_parquet(r / "ticks.parquet")
        per_uav = json.loads((r / "summary.json").read_text()).get("per_uav", {})
        floors = {u: d["reserve_floor_wh"] for u, d in per_uav.items() if "reserve_floor_wh" in d}
        if not floors and (r / "config.yaml").is_file():
            floors = config_reserve_floors(r / "config.yaml", per_uav)
        classes = {u: d["cls"] for u, d in per_uav.items() if "cls" in d}
        figs[f"soc_{vdir.name}_s{seed}"] = plot_soc_traces(ticks, floors, classes)
        figs[f"activity_{vdir.name}_s{seed}"] = plot_activity_gantt(ticks)
        if (r / "stations.parquet").is_file():
            figs[f"stations_{vdir.name}_s{seed}"] = plot_station_occupancy(
                pd.read_parquet(r / "stations.parquet")
            )
    if any(times.values()):
        figs["response_cdf"] = plot_response_cdf(times)
    return _save(figs, out)


def save_gap_figures(results: pd.DataFrame, exact: str, out: Path) -> list[Path]:
    """Relative objective difference from the reference incumbent, paired by instance."""
    incumbent = results.loc[results["variant"] == exact].set_index("instance")["objective_planned"]
    ref = results["instance"].map(incumbent)
    results = results.assign(
        incumbent_gap_pct=100 * (ref - results["objective_planned"]) / ref.abs().clip(lower=1e-9)
    )
    return _save({"incumbent_gap": plot_kpi_bars(results, "incumbent_gap_pct")}, out)


def write_contact_sheet(paths: Sequence[Path], out: Path) -> Path:
    """An HTML contact sheet for figure review (PRD 8B.11): every PNG at its print width,
    once in colour and once in grayscale, with a link to its PDF."""
    from PIL import Image

    dpi = style.size("dpi") or mpl.rcParams["savefig.dpi"]
    rows = []
    for p in paths:
        if p.suffix != ".png":
            continue
        src = html.escape(p.relative_to(out.parent).as_posix())
        with Image.open(p) as im:
            width = round(im.size[0] / float(dpi) * 96)  # CSS px per inch: print size
        pdf = p.with_suffix(".pdf")
        link = (
            f' <a href="{html.escape(pdf.relative_to(out.parent).as_posix())}">PDF</a>'
            if pdf.is_file()
            else ""
        )
        rows.append(
            f'<figure><img src="{src}" width="{width}" alt="{html.escape(p.stem)}"> '
            f'<img src="{src}" width="{width}" alt="{html.escape(p.stem)} in grayscale" '
            f'style="filter: grayscale(1)"><figcaption>{html.escape(p.stem)}{link}'
            "</figcaption></figure>"
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        '<!doctype html>\n<html lang="en"><meta charset="utf-8">\n'
        "<title>Report figures</title>\n<h1>Report figures</h1>\n" + "\n".join(rows) + "\n</html>\n"
    )
    return out
