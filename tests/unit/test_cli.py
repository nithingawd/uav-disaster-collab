from typer.testing import CliRunner

from uavsim import __version__
from uavsim.cli import app

runner = CliRunner()


def test_version_prints_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_hello_smoke() -> None:
    result = runner.invoke(app, ["hello"])
    assert result.exit_code == 0
    assert "installed" in result.stdout
