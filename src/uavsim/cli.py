"""Command-line entry point for uavsim."""

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from uavsim import __version__
from uavsim.core.errors import UavsimError

app = typer.Typer(help="Collaborative UAV disaster-response simulator.", no_args_is_help=True)
console = Console()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"uavsim {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_version_callback, is_eager=True, help="Show version and exit."
        ),
    ] = False,
) -> None:
    """Collaborative UAV disaster-response simulator."""


@app.command()
def hello() -> None:
    """Smoke command: confirm the CLI is installed."""
    console.print("uavsim is installed.")


@app.command("plot-world")
def plot_world(
    config: Annotated[Path, typer.Option(help="Run config YAML.")] = Path("configs/default.yaml"),
    scenario: Annotated[
        Path | None, typer.Option(help="Scenario YAML (overrides the config's scenario).")
    ] = None,
    t: Annotated[float, typer.Option("--t", help="Advance the world to this time (s).")] = 0.0,
    seed: Annotated[int | None, typer.Option(help="Override sim.seed.")] = None,
    out: Annotated[Path, typer.Option(help="Output PNG.")] = Path("runs/world.png"),
) -> None:
    """Render a static map of the world (debug view) to a PNG."""
    from uavsim.core.config import load_config
    from uavsim.viz.plots import save_world_plot
    from uavsim.world.world import World

    try:
        cfg = load_config(config)
        if seed is not None:
            cfg = cfg.model_copy(update={"sim": cfg.sim.model_copy(update={"seed": seed})})
        world = World.from_config(cfg, scenario)
        world.run_until(t, world.make_event_engine())
    except UavsimError as exc:
        console.print(str(exc), markup=False)
        raise typer.Exit(code=2) from exc
    save_world_plot(world, out)
    snap = world.snapshot()
    console.print(f"wrote {out}  t={world.t:.0f}s  snapshot={snap.hash()[:16]}", markup=False)


if __name__ == "__main__":  # pragma: no cover
    app()
