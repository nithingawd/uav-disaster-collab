"""PRD 15 key invariant 4: no double assignment after CBBA converges (1,000 instances).

Random connected graphs with lossy links; agents and tasks on a 2D plane. The standard
case uses a time-discounted score; the warped case uses a score with an extra non-DMG
bonus (later tasks worth more, like the energy terms) with bid warping (PRD 10.6).

A time-discounted score with path insertion is not DMG in every instance: a nearby task
already in the path can raise another task's marginal score (seed 409). Unwarped CBBA
has no convergence guarantee there, so the standard case checks the invariant on the
runs that converge, and no double claim after the safety pass on every run (ADR 0023).
Warping guarantees convergence, so the warped case requires it on every instance.
"""

import sys
from pathlib import Path

from hypothesis import example, given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unit" / "allocation"))
from cbba_helpers import DiscountScorer, random_instance

from uavsim.allocation.cbba import run_cbba
from uavsim.core.config import CbbaConfig
from uavsim.core.rng import make_rng

_INSTANCES = 1000


def _check(seed: int, n_agents: int, n_tasks: int, p_loss: float, warp: bool) -> None:
    rng = make_rng(seed, "cbba_instance")
    agents, pos, tasks, g = random_instance(rng, n_agents, n_tasks, p_loss)
    sc = DiscountScorer(pos, tasks, penalty=0.3 if warp else 0.0)
    cfg = CbbaConfig(max_bundle=5, max_rounds=400)
    r = run_cbba(agents, sorted(tasks), sc, g, cfg, make_rng(seed, "cbba_messages"), warp=warp)
    assert r.converged or not warp, (seed, r.rounds)
    if r.converged:
        assert r.resolutions == 0
        assert r.agreed, seed
    claimed = [j for p in r.assignment.values() for j in p]
    assert len(claimed) == len(set(claimed))
    assert all(len(p) <= cfg.max_bundle for p in r.assignment.values())
    assert r.rounds >= 1
    if n_agents >= 2:
        assert r.messages > 0


_case = given(
    seed=st.integers(0, 10**6),
    n_agents=st.integers(2, 8),
    n_tasks=st.integers(1, 20),
    p_loss=st.floats(0.0, 0.3),
)


@settings(max_examples=_INSTANCES, derandomize=True, deadline=None)
@_case
@example(seed=409, n_agents=5, n_tasks=16, p_loss=0.0)  # non-DMG livelock (ADR 0023)
def test_cbba_conflict_free_property(seed: int, n_agents: int, n_tasks: int, p_loss: float) -> None:
    _check(seed, n_agents, n_tasks, p_loss, warp=False)


@settings(max_examples=_INSTANCES, derandomize=True, deadline=None)
@_case
@example(seed=409, n_agents=5, n_tasks=16, p_loss=0.0)  # warping converges here (ADR 0023)
def test_warped_cbba_conflict_free_property(
    seed: int, n_agents: int, n_tasks: int, p_loss: float
) -> None:
    _check(seed, n_agents, n_tasks, p_loss, warp=True)
