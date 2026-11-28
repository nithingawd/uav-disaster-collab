from pathlib import Path

from typer.testing import CliRunner

from uavsim.cli import app

REPO_ROOT = Path(__file__).resolve().parents[3]
runner = CliRunner()


def test_plot_energy_writes_figures_and_table(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.chdir(REPO_ROOT)
    result = runner.invoke(app, ["plot-energy", "--out-dir", str(tmp_path)])
    assert result.exit_code == 0, result.stdout
    for name in ("power_vs_speed.png", "endurance_vs_payload.png", "hover_vs_cruise.png"):
        assert (tmp_path / name).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    for cls in ("SCOUT", "HEAVY", "VTOL", "RELAY"):
        assert cls in result.stdout


def test_plot_energy_reports_config_errors(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("sim: {seed: -1}\n")
    result = runner.invoke(app, ["plot-energy", "--config", str(bad)])
    assert result.exit_code == 2
