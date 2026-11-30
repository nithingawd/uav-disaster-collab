"""Experiment files: top-level ``overrides`` apply to every variant (ADR 0013)."""

from pathlib import Path

import yaml

from uavsim.experiments.runner import load_experiment, variant_config

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_overrides_apply_to_every_variant(tmp_path: Path) -> None:
    f = tmp_path / "exp.yaml"
    f.write_text(
        yaml.safe_dump(
            {
                "name": "t",
                "base_config": "configs/default.yaml",
                "seeds": [1],
                "overrides": {"coordination": {"mode": "centralized"}},
                "variants": {
                    "a": {},
                    "b": {"coordination": {"mode": "decentralized"}},
                },
            }
        )
    )
    exp = load_experiment(f, REPO_ROOT)
    assert variant_config(exp, "a", 1).coordination.mode == "centralized"
    assert variant_config(exp, "b", 1).coordination.mode == "decentralized"


def test_phase5_experiments_pinned_to_centralized() -> None:
    for name in ("phase5_acceptance", "phase5_tuning"):
        exp = load_experiment(REPO_ROOT / f"configs/experiments/{name}.yaml", REPO_ROOT)
        for v in exp.variants:
            co = variant_config(exp, v, 1).coordination
            assert co.mode == "centralized"
            assert not co.relay_planning and not co.relay_role  # review I7


def test_phase6_experiments_load() -> None:
    bl = load_experiment(REPO_ROOT / "configs/experiments/phase6_comm_blackout.yaml", REPO_ROOT)
    ref = variant_config(bl, "central_noblackout", 1)
    assert not ref.world.comm.blackouts and ref.coordination.mode == "centralized"
    hy = variant_config(bl, "hybrid_blackout", 1)
    assert hy.coordination.relay_planning and hy.coordination.relay_role
    assert hy.scenario.name == "comm_blackout.yaml" and len(bl.seeds) == 30
    assert bl.processes <= 8
    fc = load_experiment(REPO_ROOT / "configs/experiments/phase6_full_connectivity.yaml", REPO_ROOT)
    ea = variant_config(fc, "ea_cbba_decentralized", 1)
    assert ea.world.comm.gcs_range_m == 20000 and ea.coordination.mode == "decentralized"
    assert fc.ratios["ea_cbba_vs_eai"] == ("ea_cbba_decentralized", "eai_central", "pwc")
