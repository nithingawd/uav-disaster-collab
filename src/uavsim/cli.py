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
    experiment: Annotated[Path | None, typer.Argument(help="Experiment YAML.")] = None,
    config: Annotated[Path | None, typer.Option(help="Experiment YAML.")] = None,
    out_dir: Annotated[Path | None, typer.Option(help="Output directory.")] = None,
    workers: Annotated[int | None, typer.Option(min=1, max=8)] = None,
    seeds: Annotated[
        int | None, typer.Option(help="Use the first N configured seeds.", min=1)
    ] = None,
) -> None:
    """Run an experiment (seeded comparison or optimality gap) and write its report."""
    from uavsim.experiments.runner import run_experiment

    path = experiment or config
    if path is None or (experiment is not None and config is not None):
        raise typer.BadParameter("Provide one experiment YAML, positionally or via --config.")
    out = out_dir or Path("reports") / path.stem
    try:
        report = run_experiment(path, out, workers=workers, seed_count=seeds)
    except UavsimError as exc:
        console.print(str(exc), markup=False)
        raise typer.Exit(code=2) from exc
    console.print(report.read_text(), markup=False)
    console.print(f"wrote {report}", markup=False)


@app.command("figures")
def figures_cmd(
    exp_dir: Annotated[Path, typer.Argument(help="Experiment directory (results.csv, runs/).")],
    out_dir: Annotated[Path | None, typer.Option(help="Default: <exp_dir>/figures.")] = None,
    seed: Annotated[int, typer.Option(help="Seed of the per-run figures.")] = 1,
    contact_sheet: Annotated[
        bool, typer.Option(help="Also write index.html, a contact sheet for review.")
    ] = False,
) -> None:
    """Write the report figures of an experiment (PDF + PNG, style from the design tokens)."""
    from uavsim.viz.plots import save_report_figures, write_contact_sheet

    if not (exp_dir / "results.csv").is_file():
        console.print(f"{exp_dir}: no results.csv", markup=False)
        raise typer.Exit(code=2)
    paths = save_report_figures(exp_dir, out_dir, seed)
    for p in paths:
        console.print(f"wrote {p}", markup=False)
    if contact_sheet and paths:
        sheet = write_contact_sheet(paths, paths[0].parent / "index.html")
        console.print(f"wrote {sheet}", markup=False)


@app.command("openapi")
def openapi_cmd(
    out: Annotated[Path, typer.Option(help="Output JSON file.")] = Path(
        "frontend/src/api/openapi.json"
    ),
) -> None:
    """Write the API's OpenAPI document (input of ``npm run gen:api``)."""
    import json

    from uavsim.api.fixtures import fixture_world
    from uavsim.api.server import create_app, openapi_schema

    # The schema does not depend on the session; a fixture-only app avoids building a sim.
    doc = openapi_schema(create_app(_FixtureOnly(fixture_world()), start_thread=False))  # type: ignore[arg-type]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    console.print(f"wrote {out}", markup=False)


class _FixtureOnly:
    """Stand-in session for schema generation; never served."""

    def __init__(self, world: object) -> None:
        self.world = world


@app.command("dashboard")
def dashboard_cmd(
    config: Annotated[Path, typer.Option(help="Run config YAML.")] = Path("configs/default.yaml"),
    port: Annotated[int, typer.Option(help="API port.")] = 8000,
    runs_dir: Annotated[
        Path, typer.Option(help="Folder of saved runs offered for replay (one run per subfolder).")
    ] = Path("runs"),
    research: Annotated[
        bool, typer.Option("--research", help="Research/demo mode (algorithm switching).")
    ] = False,
    frontend: Annotated[
        bool, typer.Option("--frontend/--no-frontend", help="Also start the Vite dev server.")
    ] = True,
    open_browser: Annotated[
        bool, typer.Option("--open", help="Open the console when ready.")
    ] = False,
) -> None:
    """Start the ops console API and the frontend dev server."""
    import os
    import subprocess
    import threading
    import time
    import urllib.request
    import webbrowser

    import uvicorn

    from uavsim.api.server import create_app
    from uavsim.api.sim_control import SimSession
    from uavsim.core.config import load_config

    api_url = f"http://127.0.0.1:{port}"
    browser_url = "http://127.0.0.1:5173"

    def responds(url: str) -> bool:
        try:
            with urllib.request.urlopen(url, timeout=0.5):
                return True
        except OSError:
            return False

    if open_browser and responds(f"{api_url}/workspace") and responds(browser_url):
        webbrowser.open(browser_url)
        return
    try:
        session = SimSession(load_config(config), research=research)
        session.active = False
    except UavsimError as exc:
        console.print(str(exc), markup=False)
        raise typer.Exit(code=2) from exc
    vite = None
    if frontend:
        vite = subprocess.Popen(
            [
                "npm",
                "--prefix",
                "frontend",
                "run",
                "dev",
                "--",
                "--host",
                "127.0.0.1",
                "--strictPort",
            ],
            env={**os.environ, "VITE_API_URL": api_url},
        )
    if open_browser and frontend:

        def open_when_ready() -> None:
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                if responds(f"{api_url}/workspace") and responds(browser_url):
                    webbrowser.open(browser_url)
                    return
                if vite is not None and vite.poll() is not None:
                    return
                time.sleep(0.5)

        threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        uvicorn.run(create_app(session, runs_dir=runs_dir), host="127.0.0.1", port=port)
    finally:
        if vite is not None and vite.poll() is None:
            vite.terminate()


@app.command("desktop-shortcut")
def desktop_shortcut_cmd(
    out: Annotated[Path, typer.Option(help="Destination for the Linux launcher.")] = Path(
        "UAV Ops Console.desktop"
    ),
) -> None:
    """Create a Linux desktop shortcut for the local research console."""
    launcher = Path("scripts/launch-console").resolve()
    if not launcher.is_file():
        raise typer.BadParameter("Run this command from the simulator repository.")
    if out.exists():
        raise typer.BadParameter(f"{out} already exists. Choose another output file.")
    escaped = (
        str(launcher)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("`", "\\`")
        .replace("$", "\\$")
    )
    out.write_text(
        "[Desktop Entry]\nType=Application\nName=UAV Ops Console\n"
        f'Exec=/bin/sh "{escaped}"\n'
        "Terminal=false\nCategories=Science;Education;\n",
        encoding="utf-8",
    )
    out.chmod(0o755)
    console.print(f"Created {out}", markup=False)


@app.command("replay")
def replay_cmd(
    run_dir: Annotated[Path, typer.Argument(help="Saved run directory (runs/<run_id>/).")],
    port: Annotated[int, typer.Option(help="API port (when serving the console).")] = 8000,
    export: Annotated[
        str | None, typer.Option(help="Export the replay instead of serving it: 'mp4'.")
    ] = None,
    out: Annotated[Path, typer.Option(help="Output file for --export.")] = Path("replay.mp4"),
    frontend: Annotated[
        bool, typer.Option("--frontend/--no-frontend", help="Also start the Vite dev server.")
    ] = True,
) -> None:
    """Replay a saved run in the console, or export it as an MP4 rendered by the console's
    replay view in headless Chromium (needs node and a built frontend; see docs/replay.md)."""
    import subprocess

    import uvicorn

    from uavsim.api.server import create_app
    from uavsim.api.sim_control import ControlError, SimSession

    if export not in (None, "mp4"):
        console.print(f"unsupported export format {export!r}; supported: mp4", markup=False)
        raise typer.Exit(code=2)
    run_dir = run_dir.resolve()
    try:
        session = SimSession.from_run(run_dir)
        session.direct_replay = True
    except (ControlError, UavsimError) as exc:
        console.print(str(exc), markup=False)
        raise typer.Exit(code=2) from exc
    api = create_app(session, runs_dir=run_dir.parent)
    if export is None:
        vite = subprocess.Popen(["npm", "--prefix", "frontend", "run", "dev"]) if frontend else None
        try:
            uvicorn.run(api, host="127.0.0.1", port=port)
        finally:
            if vite is not None:
                vite.terminate()
        return
    raise typer.Exit(code=_export_mp4(api, out.resolve()))


def _export_mp4(api: object, out: Path) -> int:  # pragma: no cover - needs node + Chromium
    """Serve the API and the built console on free ports; the node driver presses Export MP4."""
    import functools
    import http.server
    import socket
    import subprocess
    import threading
    import time

    import uvicorn

    dist = Path("frontend/dist")
    if not (dist / "index.html").is_file():
        subprocess.run(["npm", "--prefix", "frontend", "run", "build"], check=True)

    def free_port() -> int:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])

    api_port = free_port()
    server = uvicorn.Server(
        uvicorn.Config(api, host="127.0.0.1", port=api_port, log_level="warning")  # type: ignore[arg-type]
    )
    api_thread = threading.Thread(target=server.run, daemon=True)
    api_thread.start()
    while not server.started:
        time.sleep(0.05)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(dist.resolve()))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/?api=http://127.0.0.1:{api_port}"
    try:
        return subprocess.call(["node", "frontend/scripts/export-replay.mjs", url, str(out)])
    finally:
        httpd.shutdown()
        server.should_exit = True
        api_thread.join(timeout=5)


def _fmt(v: object) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.4g}"
    return str(v)


if __name__ == "__main__":  # pragma: no cover
    app()
