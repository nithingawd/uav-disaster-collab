"""Phase 9 experiment grids and statistical edge cases."""

import math
from pathlib import Path

import pytest

from uavsim.core.config import fleet_uav_ids
from uavsim.experiments.runner import load_experiment, variant_config
from uavsim.experiments.sweep import write_scenario
from uavsim.metrics.stats import holm, mann_whitney_u, wilcoxon_paired
from uavsim.scenario.loader import check_scenario, load_scenario

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    "name,count",
    [
        ("allocation_comparison", 5),
        ("energy_policy_comparison", 12),
        ("joint_vs_decoupled", 2),
        ("comm_degradation_sweep", 48),
        ("scalability", 16),
        ("dynamic_robustness", 7),
        ("heuristic_optimality_gap", 4),
    ],
)
def test_phase9_variants_resolve(name, count, tmp_path):
    exp = load_experiment(ROOT / "configs" / "experiments" / f"{name}.yaml", ROOT)
    assert len(exp.variants) == count
    if exp.kind == "gap":
        assert exp.instances == 20
    else:
        assert exp.seeds == tuple(range(1, 31))
    for variant, patch in exp.variants.items():
        cfg = variant_config(exp, variant, 1)
        if "scenario_patch" in patch:
            cfg = write_scenario(cfg, patch["scenario_patch"], tmp_path / f"{variant}.yaml")
        scene = load_scenario(cfg.scenario)
        ids = frozenset(u for u, _, _ in fleet_uav_ids(cfg))
        check_scenario(scene, cfg, ids)
        if name == "scalability":
            point = exp.coordinates[variant]
            assert len(ids) == point["n_uavs"]
            assert len(scene.tasks) == point["n_tasks"]
        if name == "comm_degradation_sweep":
            point = exp.coordinates[variant]
            assert cfg.world.comm.packet_loss_base == point["packet_loss"]
            events = [e for e in scene.events if e.type == "COMM_BLACKOUT"]
            if point["blackout_fraction"]:
                (event,) = events
                x = event.payload["polygon"][0][0]
                assert 1 - x / 10_000 == point["blackout_fraction"]
            else:
                assert not events


def test_signed_rank_effect_respects_ties_and_missing_pairs():
    test = wilcoxon_paired([1, -2, 2, 0, math.nan], [0, 0, 0, 0, 0])
    assert test.n == 4
    assert test.rank_biserial == pytest.approx(1 / 6)
    assert wilcoxon_paired([1, 2], [1, 2]).rank_biserial == 0
    missing = wilcoxon_paired([math.nan], [1])
    assert math.isnan(missing.p_value)
    assert holm([missing.p_value, 0.02, 0.01])[1:] == [0.02, 0.02]


def test_mann_whitney_effect_uses_first_sample_direction():
    result = mann_whitney_u([4, 5, 6, math.nan], [1, 2, 3])
    assert (result.n_a, result.n_b, result.statistic, result.rank_biserial) == (3, 3, 9, 1)
    assert mann_whitney_u([1, 2, 3], [4, 5, 6]).rank_biserial == -1
