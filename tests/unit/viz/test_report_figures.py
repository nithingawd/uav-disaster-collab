"""Report figure content (PRD 9.12, Phase 8A.5): data selection and that each figure renders."""

import json

import numpy as np
import pandas as pd
import pytest

from uavsim.viz import plots, style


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
    stems = [
        "kpi_pwc",
        "kpi_energy_per_task_wh",
        "kpi_critical_response_time_s",
        "kpi_deadline_satisfaction_rate",
        "pareto_pwc_energy",
        "response_cdf",
        "soc_a_s1",
        "activity_a_s1",
        "stations_a_s1",
        "soc_b_s1",
        "activity_b_s1",
        "stations_b_s1",
    ]
    assert sorted(p.name for p in paths) == sorted(
        f"{s}.{ext}" for s in stems for ext in ("png", "pdf")
    )
    for p in paths:
        assert p.read_bytes()[:4] == (b"%PDF" if p.suffix == ".pdf" else b"\x89PNG")
    # Type 42: the TrueType face embedded as a CID font, not Type 3 glyph procedures.
    pdf = (tmp_path / "figures" / "kpi_pwc.pdf").read_bytes()
    assert b"/CIDFontType2" in pdf and b"/Type3" not in pdf
    assert b"BarlowSemiCondensed" in pdf


def test_scalability_curves_for_a_size_sweep(tmp_path):
    names = {p.name for p in plots.save_report_figures(_experiment(tmp_path, sweep=True))}
    assert {"scalability_wall_s.png", "scalability_pwc.png"} <= names


def test_scalability_uses_legend_when_end_labels_overlap():
    rows = pd.DataFrame(
        {
            "variant": ["hybrid", "hybrid", "hybrid_relay", "hybrid_relay"],
            "x": [0, 1, 0, 1],
            "pwc": [0.5, 0.6, 0.7, 0.6],
        }
    )
    ax = plots.plot_scalability(rows, "x", "pwc").axes[0]
    assert not ax.texts
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["hybrid", "hybrid_relay"]


def test_kpi_bars_show_the_mean_per_variant(tmp_path):
    res = pd.read_csv(_experiment(tmp_path) / "results.csv")
    fig = plots.plot_kpi_bars(res, "pwc")
    dots = [c.lines[0].get_xdata()[0] for c in fig.axes[0].containers]
    assert dots == pytest.approx([0.7, 0.7])
    assert not fig.axes[0].patches  # dots with whiskers, no bars


def test_soc_trace_draws_the_reserve_floor():
    fig = plots.plot_soc_traces(_ticks(), {"U1": 20.0})
    ax = fig.axes[0]
    assert len(ax.get_lines()) == 3  # two traces and U1's reserve line
    assert any(list(line.get_ydata()) == [20.0, 20.0] for line in ax.get_lines())


def test_proposed_variant_comes_first_in_purple():
    styles = plots.variant_styles(["random", "idle_only", "replanning"])
    assert list(styles) == ["replanning", "idle_only", "random"]
    assert styles["replanning"] == style.series_style(0)
    assert style.series_style(0)["color"] == style.load_tokens()["color"]["chart"]["categorical"][0]


def _all_figures(tmp_path):
    res = pd.read_csv(_experiment(tmp_path, sweep=True) / "results.csv")
    stations = pd.read_parquet(next((tmp_path / "runs" / "a").iterdir()) / "stations.parquet")
    return [
        plots.plot_kpi_bars(res, "pwc"),
        plots.plot_pareto(res),
        plots.plot_scalability(res, "n_uavs", "pwc"),
        plots.plot_response_cdf({"a": [1.0, 2.0], "b": [3.0, 4.0]}),
        plots.plot_soc_traces(_ticks(), {"U1": 20.0}),
        plots.plot_activity_gantt(_ticks()),
        plots.plot_station_occupancy(stations),
    ]


def test_report_figures_have_no_titles(tmp_path):
    for fig in _all_figures(tmp_path):
        assert fig._suptitle is None
        for ax in fig.axes:
            assert all(ax.get_title(loc=loc) == "" for loc in ("left", "center", "right"))


def _series_key(line):
    return (line.get_linestyle(), line.get_marker())


def test_variant_series_differ_by_line_style_and_marker(tmp_path):
    res = pd.read_csv(_experiment(tmp_path, sweep=True) / "results.csv")
    for fig in (
        plots.plot_scalability(res, "n_uavs", "pwc"),
        plots.plot_response_cdf({"a": [1.0, 2.0], "b": [3.0, 4.0]}),
    ):
        lines = [ln for ln in fig.axes[0].get_lines() if len(ln.get_xdata()) > 1]
        assert len(lines) == 2
        assert _series_key(lines[0]) != _series_key(lines[1])


def test_gantt_activities_differ_by_fill_pattern():
    fig = plots.plot_activity_gantt(_ticks())
    hatches = {c.get_label(): c.get_hatch() for c in fig.axes[0].collections if c.get_label()}
    acts = ["task", "transit", "charging", "queue"]
    assert len({hatches[a] for a in acts}) == 4


def test_two_series_stay_distinguishable_in_grayscale():
    """Two variants with identical data, each rendered alone and converted to gray: the
    images still differ, so line style and marker carry the variant without colour."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    xs = [1.0, 2.0, 3.0, 4.0]
    fig = plots.plot_response_cdf({"replanning": xs, "idle_only": xs})
    ax = fig.axes[0]
    for t in ax.texts:
        t.set_visible(False)  # direct labels differ by text, not by encoding
    step_a, mark_a, step_b, mark_b = ax.get_lines()
    mark_b.set_data(mark_a.get_data())  # same place, so only the encoding differs

    def gray(visible):
        for ln in ax.get_lines():
            ln.set_visible(ln in visible)
        canvas = FigureCanvasAgg(fig)
        canvas.draw()
        rgb = np.asarray(canvas.buffer_rgba())[..., :3].astype(float)
        return rgb @ [0.299, 0.587, 0.114]

    a, b = gray({step_a, mark_a}), gray({step_b, mark_b})
    assert _series_key(step_a) != _series_key(step_b)
    assert mark_a.get_marker() != mark_b.get_marker()
    assert np.abs(a - b).max() > 100


def test_soc_traces_split_by_class_above_thirteen_uavs():
    rows = [
        {"t": float(t), "uav_id": f"{c}-{i:02d}", "soc_wh": 100.0 - t - i, "mode": "TASK"}
        for c in ("SCOUT", "HEAVY")
        for i in range(7)
        for t in range(3)
    ]
    ticks = pd.DataFrame(rows)
    classes = {u: u.split("-")[0] for u in ticks["uav_id"]}
    assert len(plots.plot_soc_traces(ticks, None, classes).axes) == 2
    assert len(plots.plot_soc_traces(ticks.iloc[:39], None, classes).axes) == 1  # 13 UAVs


def test_reserve_floors_from_config_match_the_engine(tmp_path):
    """Old runs without ``per_uav.reserve_floor_wh`` get the same floors from config.yaml."""
    from pathlib import Path

    from uavsim.core.config import load_config
    from uavsim.sim.runner import run, with_overrides

    root = Path(__file__).resolve().parents[3]
    cfg = with_overrides(
        load_config(root / "configs/default.yaml", root), "greedy_nearest", duration_s=5.0
    )
    res = run(cfg, out_dir=tmp_path)
    per_uav = json.loads((res.run_dir / "summary.json").read_text())["per_uav"]
    floors = plots.config_reserve_floors(res.run_dir / "config.yaml", per_uav)
    assert floors == pytest.approx({u: d["reserve_floor_wh"] for u, d in per_uav.items()})
