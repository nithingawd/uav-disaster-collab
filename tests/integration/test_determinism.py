"""Same config and seed give the same summary (PRD 15 key invariant 6, NFR determinism)."""

from pathlib import Path

from uavsim.core.config import load_config
from uavsim.logging.writer import strip_timing
from uavsim.sim.runner import run, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[2]


def _summary(seed: int) -> dict:
    cfg = with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT),
        "greedy_nearest",
        seed=seed,
        duration_s=1200.0,
    )
    s = run(cfg, write=False).summary
    return strip_timing(s)


def test_determinism_same_seed_same_summary():
    a, b = _summary(42), _summary(42)
    assert a == b
    assert a != _summary(7)
