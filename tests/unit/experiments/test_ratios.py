"""Experiment ratios (``ratios:``) and the Phase 6 result columns."""

from pathlib import Path

import pytest
import yaml

from uavsim.core.errors import ConfigError
from uavsim.experiments.runner import (
    COORD_COLUMNS,
    COUNT_COLUMNS,
    KPI_COLUMNS,
    load_experiment,
    simulation_report,
)
from uavsim.metrics.stats import ratio_ci

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_ratio_ci_constant() -> None:
    r = ratio_ci([2.0, 2.0, 2.0], [1.0, 1.0, 1.0])
    assert (r.mean, r.lo, r.hi, r.n) == (2.0, 2.0, 2.0, 3)


def test_ratio_ci_is_ratio_of_means_and_paired() -> None:
    r = ratio_ci([1.0, 3.0], [2.0, 2.0])
    assert r.mean == pytest.approx(1.0)
    assert r.lo <= r.mean <= r.hi


def test_ratio_ci_drops_nan_pairs() -> None:
    assert ratio_ci([1.0, float("nan")], [2.0, 5.0]).n == 1


def _exp(tmp_path: Path, ratios: dict) -> Path:
    f = tmp_path / "e.yaml"
    f.write_text(
        yaml.safe_dump(
            {
                "name": "t",
                "base_config": "configs/default.yaml",
                "seeds": [1, 2],
                "variants": {"a": {}, "b": {}},
                "ratios": ratios,
            }
        )
    )
    return f


def test_ratios_parsed_and_checked(tmp_path: Path) -> None:
    exp = load_experiment(_exp(tmp_path, {"a_vs_b": ["a", "b", "pwc"]}), REPO_ROOT)
    assert exp.ratios == {"a_vs_b": ("a", "b", "pwc")}
    with pytest.raises(ConfigError, match="ratio"):
        load_experiment(_exp(tmp_path, {"x": ["a", "zz", "pwc"]}), REPO_ROOT)


def test_report_lists_ratio_and_phase6_columns(tmp_path: Path) -> None:
    exp = load_experiment(_exp(tmp_path, {"a_vs_b": ["a", "b", "pwc"]}), REPO_ROOT)
    cols = [*KPI_COLUMNS, *COUNT_COLUMNS, *COORD_COLUMNS, "latency_mean_s", "wall_s"]
    rows = []
    for v, pwc in (("a", 0.4), ("b", 0.5)):
        for s in (1, 2):
            rows.append({"variant": v, "seed": s, **{c: 1.0 for c in cols}, "pwc": pwc})
    md = simulation_report(exp, rows)
    assert "comm_connectivity" in md and "cbba_rounds_mean" in md
    assert "| a_vs_b | `a` / `b` | pwc | 0.800 |" in md
