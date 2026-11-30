"""``cbba`` allocator on small_validation instances (PRD 9.6, 10.6)."""

import pytest
from alloc_helpers import allocate

from uavsim.allocation import available_allocators, validate_plan
from uavsim.allocation.base import capable


def _assigned(plan) -> dict[str, list[str]]:
    return {u: list(t) for u, t in plan.meta["assigned"].items()}


def test_cbba_registered():
    assert "cbba" in available_allocators()


@pytest.mark.parametrize("k", [0, 1, 2])
def test_cbba_plan_is_valid_on_small_instance(small_engine, k):
    eng = small_engine("cbba", k)
    snap, plan = allocate(eng)
    assert plan.algorithm == "cbba"
    assert validate_plan(plan, snap, eng.energy, hazards=eng.world.hazards) == []
    assert sum(len(t) for t in _assigned(plan).values()) > 0


def test_cbba_meta_has_rounds_and_messages(small_engine):
    _, plan = allocate(small_engine("cbba", 0))
    m = plan.meta
    assert m["cbba_rounds"] >= 1 and m["cbba_messages"] > 0 and m["cbba_bytes"] > 0
    assert m["cbba_converged"] is True and m["cbba_agreed"] is True
    assert m["cbba_resolutions"] == 0
    assert m["cbba_sim_time_s"] == pytest.approx(m["cbba_rounds"] * 0.1)


def test_cbba_never_assigns_incapable_uav(small_engine):
    for k in range(3):
        snap, plan = allocate(small_engine("cbba", k))
        for uid, tids in _assigned(plan).items():
            for tid in tids:
                assert capable(snap.uavs[uid].spec, snap.tasks[tid])


def test_cbba_no_task_twice(small_engine):
    for k in range(3):
        _, plan = allocate(small_engine("cbba", k))
        tids = [t for ts in _assigned(plan).values() for t in ts]
        assert len(tids) == len(set(tids))


def test_cbba_respects_route_cap(small_engine):
    _, plan = allocate(small_engine("cbba", 0, max_route_tasks=1))
    assert max(len(t) for t in _assigned(plan).values()) <= 1


def test_cbba_is_deterministic(small_engine):
    a = allocate(small_engine("cbba", 1))[1]
    b = allocate(small_engine("cbba", 1))[1]
    assert _assigned(a) == _assigned(b) and a.meta["cbba_rounds"] == b.meta["cbba_rounds"]
