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


@app.command("plot-energy")
def plot_energy(
    config: Annotated[Path, typer.Option(help="Run config YAML.")] = Path("configs/default.yaml"),
    out_dir: Annotated[Path, typer.Option(help="Output directory.")] = Path("runs/phase2_energy"),
) -> None:
    """Energy-model validation: write the figures and print the endurance table."""
    from rich.table import Table

    import uavsim.energy  # noqa: F401  (registers the energy models)
    from uavsim.core.config import check_fleet_classes, load_config, load_uav_specs
    from uavsim.energy.models import endurance_table, make_energy_model
    from uavsim.viz.plots import save_energy_plots

    try:
        cfg = load_config(config)
        specs = load_uav_specs(cfg.uav_specs_file)
        check_fleet_classes(cfg, specs)
        model = make_energy_model(cfg.energy.model)
        rows = endurance_table(model, list(specs.values()), cfg.energy.usable_fraction)
    except UavsimError as exc:
        console.print(str(exc), markup=False)
        raise typer.Exit(code=2) from exc
    paths = save_energy_plots(model, list(specs.values()), out_dir, cfg.energy.usable_fraction)
    table = Table(title=f"{cfg.energy.model}: still air, no payload, full pack, no reserve")
    for col in ("class", "hover W", "cruise W", "v_minP m/s", "min P W", "hover min", "cruise min"):
        table.add_column(col, justify="right")
    for r in rows:
        table.add_row(
            r.cls,
            f"{r.hover_w:.0f}",
            f"{r.cruise_w:.0f}",
            f"{r.min_power_speed_mps:.1f}",
            f"{r.min_power_w:.0f}",
            f"{r.hover_endurance_min:.1f}",
            f"{r.cruise_endurance_min:.1f}",
        )
    console.print(table)
    for p in paths:
        console.print(f"wrote {p}", markup=False)


@app.command("run")
def run_cmd(
    config: Annotated[Path, typer.Option(help="Run config YAML.")] = Path("configs/default.yaml"),
    algorithm: Annotated[
        str | None, typer.Option(help="Allocator (overrides allocation.algorithm).")
    ] = None,
    energy_policy: Annotated[
        str | None, typer.Option(help="Energy policy (overrides energy.policy).")
    ] = None,
    seed: Annotated[int | None, typer.Option(help="Override sim.seed.")] = None,
    duration: Annotated[float | None, typer.Option(help="Override sim.duration_s.")] = None,
    scenario: Annotated[Path | None, typer.Option(help="Override the scenario file.")] = None,
    out_dir: Annotated[Path | None, typer.Option(help="Override logging.out_dir.")] = None,
    validate_plans: Annotated[
        bool, typer.Option("--validate-plans", help="Check every new plan with the validator.")
    ] = False,
) -> None:
    """Run a simulation headless and write runs/<run_id>/."""
    from rich.table import Table

    from uavsim.core.config import load_config
    from uavsim.sim.runner import run, with_overrides

    try:
        cfg = with_overrides(
            load_config(config), algorithm, seed, duration, scenario, energy_policy
        )
        result = run(cfg, out_dir=out_dir, validate_plans=validate_plans)
    except UavsimError as exc:
        console.print(str(exc), markup=False)
        raise typer.Exit(code=2) from exc
    s = result.summary
    table = Table(
        title=f"{s['run']['scenario']} / {s['run']['algorithm']} / seed {s['run']['seed']}"
    )
    table.add_column("KPI")
    table.add_column("value", justify="right")
    for k, v in s["kpis"].items():
        if isinstance(v, dict):
            v = ", ".join(f"{kk}={_fmt(vv)}" for kk, vv in v.items())
        table.add_row(k, _fmt(v))
    console.print(table)
    c = s["counts"]
    console.print(
        f"collisions={c['collisions']}  depletions={s['kpis']['battery_depletion_events']}  "
        f"incursion_ticks={c['hazard_incursion_ticks']}  wall={s['timing']['wall_s']:.1f}s",
        markup=False,
    )
    console.print(f"wrote {result.run_dir}", markup=False)


@app.command("experiment")
def experiment_cmd(
    config: Annotated[Path, typer.Option(help="Experiment YAML (configs/experiments/).")],
    out_dir: Annotated[Path | None, typer.Option(help="Output directory.")] = None,
) -> None:
    """Run an experiment (seeded comparison or optimality gap) and write its report."""
    from uavsim.experiments.runner import run_experiment

    out = out_dir or Path("reports") / config.stem
    try:
        report = run_experiment(config, out)
    except UavsimError as exc:
        console.print(str(exc), markup=False)
        raise typer.Exit(code=2) from exc
    console.print(report.read_text(), markup=False)
    console.print(f"wrote {report}", markup=False)


def _fmt(v: object) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.4g}"
    return str(v)


if __name__ == "__main__":  # pragma: no cover
    app()
