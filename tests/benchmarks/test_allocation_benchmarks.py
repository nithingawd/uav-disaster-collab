"""Allocation latency (PRD 4.3, 14 Phase 5 acceptance): 13 UAVs and 60 tasks.

The default scenario at T+0 (30 tasks) plus 30 generated tasks. The first round builds the
coverage sweeps and the task items (cached while the planning grid is unchanged, as in a
run); the gated figure is a round with warm caches, and the cold round is reported.
"""

import time
from pathlib import Path

import pytest

import uavsim.energy  # noqa: F401  (registers the energy models)
from uavsim.core.config import load_config
from uavsim.energy.models import make_energy_model
from uavsim.scenario.generator import small_instance
from uavsim.sim.engine import SimEngine
from uavsim.sim.runner import with_overrides
from uavsim.world.world import World

REPO_ROOT = Path(__file__).resolve().parents[2]


def _engine(algorithm: str) -> SimEngine:
    cfg = with_overrides(load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), algorithm)
    world = World.from_config(cfg)
    small_instance(world, 0, n_tasks=(30, 30))
    for u in world.uavs.values():
        u.soc_wh = u.spec.battery_wh
    return SimEngine(world, algorithm, make_energy_model(cfg.energy.model))


def _round(eng: SimEngine) -> tuple[float, dict[str, object]]:
    snap = eng.world.snapshot({a.id: a.progress for a in eng._order})
    t0 = time.perf_counter()
    plan = eng.allocator.allocate(snap, eng.current_plan(), eng.oracle, eng.energy)
    return time.perf_counter() - t0, dict(plan.meta)


@pytest.mark.slow
def test_insertion_latency_13_uavs_60_tasks():
    eng = _engine("energy_aware_insertion")
    snap = eng.world.snapshot()
    assert len(snap.uavs) == 13 and len(snap.tasks) == 60
    cold, _ = _round(eng)
    warm = min(_round(eng)[0] for _ in range(3))
    print(f"\ninsertion: cold {cold:.2f} s, warm {warm:.2f} s")
    assert warm <= 1.0


@pytest.mark.slow
def test_alns_stays_within_its_budget():
    eng = _engine("alns")
    _round(eng)
    _, meta = _round(eng)
    budget = eng.cfg.allocation.alns.improve_budget_ms
    print(f"\nalns: {meta['alns_ms']:.0f} ms of {budget:.0f} ms, {meta['alns_iterations']} it")
    assert float(meta["alns_ms"]) <= 1.1 * budget  # type: ignore[arg-type]


@pytest.mark.slow
def test_cbba_latency_13_uavs_60_tasks():
    """Decentralized replanning latency KPI (PRD 4.3): <= 5 s for 13 UAVs."""
    eng = _engine("energy_aware_cbba")
    cold, meta = _round(eng)
    warm = min(_round(eng)[0] for _ in range(3))
    print(f"\nea-cbba: cold {cold:.2f} s, warm {warm:.2f} s, {meta['cbba_rounds']} rounds")
    assert meta["cbba_converged"] is True
    assert warm <= 5.0
