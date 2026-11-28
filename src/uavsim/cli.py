"""Command-line entry point for uavsim."""

from typing import Annotated

import typer
from rich.console import Console

from uavsim import __version__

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


if __name__ == "__main__":  # pragma: no cover
    app()
