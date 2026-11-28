from pathlib import Path

from typer.testing import CliRunner

from uavsim.cli import app

REPO_ROOT = Path(__file__).resolve().parents[3]
runner = CliRunner()


def test_plot_world_writes_png(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.chdir(REPO_ROOT)
    out = tmp_path / "world.png"
    result = runner.invoke(app, ["plot-world", "--t", "700", "--out", str(out)])
    assert result.exit_code == 0, result.stdout
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert "snapshot=" in result.stdout


def test_plot_world_reports_config_errors(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("sim: {seed: -1}\n")
    result = runner.invoke(app, ["plot-world", "--config", str(bad)])
    assert result.exit_code == 2
    assert "sim.seed" in result.stdout
