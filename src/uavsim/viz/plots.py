"""Engineering figures: the debug world map (Phase 1) and energy-model validation (Phase 2).

All styling comes from ``uavsim.viz.style``. This module uses Matplotlib's default colour
cycle and markers and sets no colours, sizes or fonts of its own.
"""

from collections.abc import Iterable, Sequence
from pathlib import Path

import matplotlib as mpl
import numpy as np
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
