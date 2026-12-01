"""Report figure content (PRD 9.12, Phase 8A.5): data selection and that each figure renders."""

import json

import pandas as pd
import pytest

from uavsim.viz import plots


def _ticks():
    rows = []
    modes = ["TRANSIT", "TRANSIT", "TASK", "TASK", "CHARGING", "QUEUED", "IDLE", "TASK"]
    for i, m in enumerate(modes):
        rows.append({"t": float(i), "uav_id": "U1", "soc_wh": 100.0 - i, "mode": m})
        rows.append({"t": float(i), "uav_id": "U2", "soc_wh": 80.0 - i, "mode": "TASK"})
    return pd.DataFrame(rows)


def test_activity_segments_merge_runs_and_skip_idle():
    segs = plots.activity_segments(_ticks())
    assert segs["U1"] == [
        ("transit", 0.0, 2.0),
        ("task", 2.0, 2.0),
        ("charging", 4.0, 1.0),
        ("queue", 5.0, 1.0),
        ("task", 7.0, 1.0),
    ]
    assert segs["U2"] == [("task", 0.0, 8.0)]


def test_pareto_front_keeps_non_dominated_points():
    pts = {"a": (100.0, 0.6), "b": (120.0, 0.7), "c": (130.0, 0.65), "d": (90.0, 0.5)}
    assert plots.pareto_front(pts) == ["d", "a", "b"]


def test_latest_run_per_seed(tmp_path):
    for name in ("20261201T10Z_x_s1_h", "20261202T10Z_x_s1_h", "20261201T10Z_x_s2_h", "junk"):
        d = tmp_path / name
        d.mkdir()
        if name != "junk":
            (d / "summary.json").write_text("{}")
    runs = plots.latest_runs(tmp_path)
    assert {k: v.name for k, v in runs.items()} == {
        1: "20261202T10Z_x_s1_h",
        2: "20261201T10Z_x_s2_h",
    }


def _experiment(tmp_path, sweep=False):
    rows = []
    for v in ("a", "b"):
        for seed in (1, 2, 3):
            r = {
                "variant": v,
                "seed": seed,
                "pwc": 0.5 + 0.1 * seed,
                "energy_per_task_wh": 100.0 + seed,
                "critical_response_time_s": 300.0,
                "deadline_satisfaction_rate": 0.4,
                "wall_s": 10.0 * seed,
            }
            if sweep:
                r["n_uavs"] = 5 * seed
            rows.append(r)
            run = tmp_path / "runs" / v / f"20261202T00000{seed}Z_scn_alg_s{seed}_abc"
            run.mkdir(parents=True)
            summary = {
                "kpi_extras": {"critical_response_times_s": [100.0 * seed, 50.0]},
                "per_uav": {"U1": {"reserve_floor_wh": 20.0}},
            }
            (run / "summary.json").write_text(json.dumps(summary))
            _ticks().to_parquet(run / "ticks.parquet")
            pd.DataFrame(
                {
                    "t": [0.0, 1.0],
                    "station_id": ["S1", "S1"],
                    "online": [True, False],
                    "occupancy": [1, 0],
                    "queue_len": [0, 2],
                    "spare_packs": [3, 3],
                }
            ).to_parquet(run / "stations.parquet")
    pd.DataFrame(rows).to_csv(tmp_path / "results.csv", index=False)
    return tmp_path


def test_save_report_figures_writes_every_figure(tmp_path):
    paths = plots.save_report_figures(_experiment(tmp_path))
    names = sorted(p.name for p in paths)
    assert names == sorted(
        [
            "kpi_pwc.png",
            "kpi_energy_per_task_wh.png",
            "kpi_critical_response_time_s.png",
            "kpi_deadline_satisfaction_rate.png",
            "pareto_pwc_energy.png",
            "response_cdf.png",
            "soc_a_s1.png",
            "activity_a_s1.png",
            "stations_a_s1.png",
            "soc_b_s1.png",
            "activity_b_s1.png",
            "stations_b_s1.png",
        ]
    )
    assert all(p.stat().st_size > 0 for p in paths)


def test_scalability_curves_for_a_size_sweep(tmp_path):
    names = {p.name for p in plots.save_report_figures(_experiment(tmp_path, sweep=True))}
    assert {"scalability_wall_s.png", "scalability_pwc.png"} <= names


def test_kpi_bars_show_the_mean_per_variant(tmp_path):
    res = pd.read_csv(_experiment(tmp_path) / "results.csv")
    fig = plots.plot_kpi_bars(res, "pwc")
    heights = [b.get_height() for b in fig.axes[0].patches]
    assert heights == pytest.approx([0.7, 0.7])


def test_soc_trace_draws_the_reserve_floor():
    fig = plots.plot_soc_traces(_ticks(), {"U1": 20.0})
    ax = fig.axes[0]
    assert len(ax.get_lines()) == 3  # two traces and U1's reserve line
    assert any(list(line.get_ydata()) == [20.0, 20.0] for line in ax.get_lines())
