"""Figures. Phase 1 has the debug world plot only.

All styling comes from ``uavsim.viz.style``. This module uses Matplotlib's default colour
cycle and markers and sets no colours, sizes or fonts of its own.
"""

from collections.abc import Iterable
from pathlib import Path

import matplotlib as mpl
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.typing import ColorType
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from uavsim.core.geometry import circle
from uavsim.core.types import TaskType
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
