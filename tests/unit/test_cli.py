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


def test_run_command_writes_a_run(tmp_path):
    from uavsim.cli import app

    res = CliRunner().invoke(
        app,
        ["run", "--algorithm", "greedy_nearest", "--duration", "60", "--out-dir", str(tmp_path)],
    )
    assert res.exit_code == 0, res.output
    (run_dir,) = list(tmp_path.iterdir())
    assert (run_dir / "summary.json").is_file()
    assert "greedy_nearest" in run_dir.name


def test_run_command_unknown_algorithm_fails_cleanly(tmp_path):
    from uavsim.cli import app

    res = CliRunner().invoke(
        app, ["run", "--algorithm", "nope", "--duration", "10", "--out-dir", str(tmp_path)]
    )
    assert res.exit_code == 2 and "unknown allocator" in res.output


def test_openapi_command_writes_the_schema(tmp_path):
    import json

    out = tmp_path / "openapi.json"
    result = runner.invoke(app, ["openapi", "--out", str(out)])
    assert result.exit_code == 0, result.output
    doc = json.loads(out.read_text())
    assert "/stream" not in doc["paths"] and "/state" in doc["paths"]
    assert {"Delta", "State", "WorldStatic"} <= set(doc["components"]["schemas"])


def test_figures_command_needs_results(tmp_path):
    result = runner.invoke(app, ["figures", str(tmp_path)])
    assert result.exit_code == 2


def test_replay_command_rejects_bad_input(tmp_path):
    res = runner.invoke(app, ["replay", str(tmp_path), "--export", "mp4"])
    assert res.exit_code == 2 and "no config.yaml" in res.output
    res = runner.invoke(app, ["replay", str(tmp_path), "--export", "gif"])
    assert res.exit_code == 2 and "supported: mp4" in res.output


def test_experiment_accepts_both_config_forms(monkeypatch, tmp_path):
    from uavsim.experiments import runner as experiments

    def experiment(config, out, *, workers, seed_count):
        assert config.name == "study.yaml"
        assert workers == 2 and seed_count == 1
        report = out / "report.md"
        report.write_text("# Study\n")
        return report

    monkeypatch.setattr(experiments, "run_experiment", experiment)
    for config in (["study.yaml"], ["--config", "study.yaml"]):
        result = runner.invoke(
            app,
            ["experiment", *config, "--out-dir", str(tmp_path), "--workers", "2", "--seeds", "1"],
        )
        assert result.exit_code == 0, result.output
        assert "# Study" in result.stdout
    result = runner.invoke(app, ["experiment", "study.yaml", "--config", "other.yaml"])
    assert result.exit_code == 2
