"""Phase 5 allocators on small_validation instances: validity, behaviour and optimality."""

import itertools
import math

import pytest
from alloc_helpers import allocate

from uavsim.allocation import available_allocators, validate_plan
from uavsim.allocation.base import capable
from uavsim.allocation.insertion import RouteKit
from uavsim.core.errors import AllocationError

PHASE5 = (
    "hungarian_rolling",
    "sequential_auction",
    "energy_aware_insertion",
    "alns",
)


def _n_tasks(plan) -> dict[str, int]:
    return {u: len(t) if isinstance(t, list) else 1 for u, t in plan.meta["assigned"].items()}


def test_registry():
    assert set(PHASE5) | {"greedy_nearest", "milp_exact"} <= set(available_allocators())


@pytest.mark.parametrize("algorithm", PHASE5)
@pytest.mark.parametrize("policy", ["reactive", "predictive", "queue_aware"])
def test_plans_are_valid(small_engine, algorithm, policy):
    eng = small_engine(algorithm, 1, policy=policy)
    snap, plan = allocate(eng)
    assert plan.algorithm == algorithm
    assert validate_plan(plan, snap, eng.energy, hazards=eng.world.hazards) == []
    assert sum(_n_tasks(plan).values()) > 0
    assert math.isfinite(plan.objective_value)


def test_hungarian_gives_at_most_one_task_per_uav(small_engine):
    eng = small_engine("hungarian_rolling", 0)
    _, plan = allocate(eng)
    counts = _n_tasks(plan)
    assert counts and max(counts.values()) == 1
    assert len(counts) == len(plan.meta["available"])  # 12 tasks, 5 UAVs: everyone gets one


def test_route_length_cap(small_engine):
    for cap in (1, 2):
        eng = small_engine("energy_aware_insertion", 0, max_route_tasks=cap)
        _, plan = allocate(eng)
        assert max(_n_tasks(plan).values()) <= cap


def test_auction_ignores_priorities(small_engine):
    """SSI bids on marginal route time: priorities only break ties."""
    a = small_engine("sequential_auction", 2)
    _, pa = allocate(a)
    b = small_engine("sequential_auction", 2)
    for t in b.world.tasks.values():
        t.priority = 6 - t.priority
    _, pb = allocate(b)
    assert pa.meta["assigned"] == pb.meta["assigned"]


@pytest.mark.parametrize("k", [0, 1, 2])
def test_insertion_beats_the_one_task_baselines(small_engine, k):
    obj = {}
    for alg in ("energy_aware_insertion", "hungarian_rolling", "greedy_nearest"):
        _, plan = allocate(small_engine(alg, k))
        obj[alg] = plan.meta.get("objective_planned", plan.objective_value)
    assert obj["energy_aware_insertion"] >= obj["hungarian_rolling"] - 1e-9
    assert obj["energy_aware_insertion"] >= obj["greedy_nearest"] - 1e-9


@pytest.mark.parametrize("k", [1, 2])
def test_alns_never_worse_than_insertion_and_is_deterministic(small_engine, k):
    _, ins = allocate(small_engine("energy_aware_insertion", k))
    _, a1 = allocate(small_engine("alns", k))
    _, a2 = allocate(small_engine("alns", k))
    assert a1.meta["objective_planned"] >= ins.meta["objective_planned"] - 1e-9
    assert a1.meta["assigned"] == a2.meta["assigned"]
    assert a1.meta["alns_best"] == a2.meta["alns_best"]
    assert a1.meta["alns_iterations"] <= 50


def test_alns_respects_its_budget(small_engine):
    eng = small_engine("alns", 1, alns={"improve_budget_ms": 1.0, "iterations_per_tick": 10_000})
    _, plan = allocate(eng)
    assert plan.meta["alns_budget_hit"] is True
    assert plan.meta["alns_ms"] < 200.0  # one iteration past the 1 ms budget at most


def test_milp_rejects_large_instances(small_engine):
    eng = small_engine("milp_exact", 0, milp={"max_tasks": 3})
    with pytest.raises(AllocationError, match="at most"):
        allocate(eng)


def test_milp_matches_brute_force_on_a_tiny_instance(small_engine):
    """2 UAVs, 4 tasks: the MILP optimum equals exhaustive enumeration of all assignments
    and orders (no charging stops are needed at these SoC levels)."""
    eng = small_engine("milp_exact", 3, milp={"time_limit_s": 30.0})
    keep = ("SCOUT-01", "VTOL-01")
    for uid, u in eng.world.uavs.items():
        if uid not in keep:
            u.mode = "FAILED"
            eng.agents[uid].uav.mode = "FAILED"
        else:
            u.soc_wh = u.spec.battery_wh
            eng.agents[uid].battery.soc_wh = u.spec.battery_wh
    tasks = sorted(eng.world.tasks)
    for tid in tasks[4:]:
        eng.world.cancelled_task_ids.add(tid)
    snap, plan = allocate(eng)
    assert plan.meta["milp_status"] == "OPTIMAL"
    kit = RouteKit(eng.allocator.ctx, snap, eng.oracle, eng.energy, None)
    pool = [snap.tasks[t] for t in tasks[:4]]
    best = -math.inf
    uavs = [snap.uavs[u] for u in keep]
    for owner in itertools.product(range(3), repeat=len(pool)):  # 2 = unassigned
        groups = [[t for t, o in zip(pool, owner, strict=True) if o == i] for i in range(2)]
        total = 0.0
        for u, group in zip(uavs, groups, strict=True):
            items = [kit.task_item(u, t) if capable(u.spec, t) else None for t in group]
            if any(i is None for i in items):
                total = -math.inf
                break
            vals = [
                kit.eval.evaluate(u, list(order), snap.t).value
                for order in itertools.permutations(items)
            ] or [0.0]
            total += max(vals)
        best = max(best, total)
    best -= kit.params.unassigned_penalty(pool)
    assert plan.meta["objective_planned"] >= best - 1e-6 * abs(best) - 1e-6
    assert plan.meta["objective_planned"] <= best + 0.01 * abs(best) + 1e-6
