"""``ALNSImprover``: Adaptive Large Neighbourhood Search on top of insertion (PRD 10.5).

It starts from the ``EnergyAwareInsertion`` routes (regret-k) for the available UAVs and
improves them while the budget lasts:

- **Destroy** (remove ``q`` tasks, ``q`` drawn from ``alns.destroy_frac`` of the assigned
  tasks, at least 1):
  - ``random``: uniformly chosen tasks;
  - ``worst``: tasks whose removal costs the objective least (randomised, power 3);
  - ``shaw``: a seed task and the tasks most related to it (distance, then start time);
  - ``station``: tasks in routes that stop at the station with the most charging stops
    (the most congested charging window);
  - ``route``: every task of one route.
  Charging stops of a changed route are dropped and re-planned (``RouteKit.without``).
- **Repair**: regret-2, regret-3, or greedy (regret-1) energy-aware insertion of the
  removed tasks and the tasks still unassigned.
- **Acceptance**: simulated annealing. The start temperature is
  ``alns.start_temp_frac * |J_0|``; it is multiplied by ``alns.cooling`` each iteration.
- **Adaptive weights**: an operator scores ``sigma_1`` for a new best, ``sigma_2`` for an
  improvement over the current solution and ``sigma_3`` for an accepted worse one
  (``alns.scores``, PRD: 33, 9, 13). Every 10 iterations each weight moves towards its
  mean score with ``alns.reaction`` (0.1).
- **Budget and determinism (ADR 0010)**: it runs synchronously inside ``allocate``, for at
  most ``alns.iterations_per_tick`` iterations and at most ``alns.improve_budget_ms`` of
  wall time (an iteration is not started if the mean iteration time so far would overrun
  the budget). The iteration cap alone decides the result when the budget is not hit
  (``meta["alns_budget_hit"]`` says if it was). Randomness comes from the run seed's
  ``alns`` stream.
- **Stability**: PRD 10.5 swaps plans only when the improvement exceeds
  ``alns.swap_threshold``, to keep dispatched plans stable. Only available UAVs are
  planned (ADR 0010), so there is no dispatched plan to protect: the best routes found
  are used whenever they beat insertion. ``meta["alns_gain_frac"]`` reports the gain.
"""

import math
import time
from collections.abc import Callable, Sequence

import numpy as np

from uavsim.allocation.base import AllocationContext, register_allocator
from uavsim.allocation.insertion import (
    EnergyAwareInsertion,
    RoundResult,
    RouteKit,
    regret_insert,
)
from uavsim.allocation.objective import RouteState
from uavsim.core.rng import RNGFactory
from uavsim.core.types import Task

Routes = dict[str, RouteState]
DestroyOp = Callable[[RouteKit, Routes, int, np.random.Generator], tuple[Routes, list[str]]]
_SEGMENT = 10


def total(routes: Routes) -> float:
    """Objective of a set of routes (the open-task constant left out)."""
    return sum(r.value for r in routes.values())


def _assigned(routes: Routes) -> list[tuple[str, str]]:
    """``(uav, task)`` pairs in id order."""
    return [(uid, tid) for uid in sorted(routes) for tid in routes[uid].task_ids()]


def _remove(kit: RouteKit, routes: Routes, pairs: Sequence[tuple[str, str]]) -> Routes:
    by_uav: dict[str, list[str]] = {}
    for uid, tid in pairs:
        by_uav.setdefault(uid, []).append(tid)
    out = dict(routes)
    for uid, tids in by_uav.items():
        out[uid] = kit.without(out[uid], tids)
    return out


def destroy_random(
    kit: RouteKit, routes: Routes, q: int, rng: np.random.Generator
) -> tuple[Routes, list[str]]:
    """Remove ``q`` uniformly chosen tasks."""
    pairs = _assigned(routes)
    idx = rng.choice(len(pairs), size=min(q, len(pairs)), replace=False)
    pick = [pairs[int(i)] for i in sorted(idx)]
    return _remove(kit, routes, pick), [tid for _, tid in pick]


def destroy_worst(
    kit: RouteKit, routes: Routes, q: int, rng: np.random.Generator
) -> tuple[Routes, list[str]]:
    """Remove tasks whose removal loses the least (randomised with power 3)."""
    pairs = _assigned(routes)
    loss = []
    for uid, tid in pairs:
        loss.append((routes[uid].value - kit.without(routes[uid], [tid]).value, uid, tid))
    loss.sort()
    pick: list[tuple[str, str]] = []
    while loss and len(pick) < q:
        k = int(len(loss) * float(rng.random()) ** 3)
        _, uid, tid = loss.pop(k)
        pick.append((uid, tid))
    return _remove(kit, routes, pick), [tid for _, tid in pick]


def destroy_shaw(
    kit: RouteKit, routes: Routes, q: int, rng: np.random.Generator
) -> tuple[Routes, list[str]]:
    """Remove a seed task and the tasks most related to it (space, then start time)."""
    pairs = _assigned(routes)
    _, seed_tid = pairs[int(rng.integers(len(pairs)))]
    tasks = kit.snap.tasks
    s = tasks[seed_tid]
    starts = {
        tid: t.start_t
        for uid in routes
        for it, t in zip(routes[uid].items, routes[uid].terms, strict=False)
        if (tid := it.target_id) and it.kind == "TASK"
    }

    def rel(p: tuple[str, str]) -> tuple[float, float, str]:
        t = tasks[p[1]]
        d = math.dist(t.location[:2], s.location[:2])
        dt = abs((starts.get(p[1]) or 0.0) - (starts.get(seed_tid) or 0.0))
        return (d, dt, p[1])

    pick = sorted(pairs, key=rel)[:q]
    return _remove(kit, routes, pick), [tid for _, tid in pick]


def destroy_station(
    kit: RouteKit, routes: Routes, q: int, rng: np.random.Generator
) -> tuple[Routes, list[str]]:
    """Remove tasks of routes that charge at the most-used station."""
    use: dict[str, int] = {}
    for r in routes.values():
        for it in r.items:
            if it.kind != "TASK":
                use[it.target_id] = use.get(it.target_id, 0) + 1
    if not use:
        return destroy_random(kit, routes, q, rng)
    sid = max(sorted(use), key=lambda k: use[k])
    pick = [
        (uid, tid)
        for uid in sorted(routes)
        if any(it.kind != "TASK" and it.target_id == sid for it in routes[uid].items)
        for tid in routes[uid].task_ids()
    ][:q]
    return _remove(kit, routes, pick), [tid for _, tid in pick]


def destroy_route(
    kit: RouteKit, routes: Routes, q: int, rng: np.random.Generator
) -> tuple[Routes, list[str]]:
    """Remove every task of one randomly chosen non-empty route."""
    busy = [uid for uid in sorted(routes) if routes[uid].n_tasks > 0]
    uid = busy[int(rng.integers(len(busy)))]
    pick = [(uid, tid) for tid in routes[uid].task_ids()]
    return _remove(kit, routes, pick), [tid for _, tid in pick]


DESTROY: tuple[tuple[str, DestroyOp], ...] = (
    ("random", destroy_random),
    ("worst", destroy_worst),
    ("shaw", destroy_shaw),
    ("station", destroy_station),
    ("route", destroy_route),
)
REPAIR_K: tuple[tuple[str, int], ...] = (("regret2", 2), ("regret3", 3), ("greedy", 1))


class ALNSImprover(EnergyAwareInsertion):
    """Insertion followed by an anytime ALNS (PRD 10.5)."""

    name = "alns"

    def __init__(self, ctx: AllocationContext) -> None:
        super().__init__(ctx)
        self.rng = RNGFactory(ctx.cfg.sim.seed).stream("alns")

    def build_routes(
        self, kit: RouteKit, routes: dict[str, RouteState], pool: list[Task]
    ) -> RoundResult:
        """Regret insertion, then ALNS within the budget."""
        init = super().build_routes(kit, routes, pool)
        best, meta = self.improve(kit, init.routes, pool)
        return RoundResult(best, {**init.meta, **meta})

    def improve(
        self, kit: RouteKit, start: Routes, pool: Sequence[Task]
    ) -> tuple[Routes, dict[str, object]]:
        """ALNS from ``start``; returns the routes to use and the run's statistics."""
        acfg = self.ctx.cfg.allocation.alns
        rng = self.rng
        t0 = time.perf_counter()
        init_val = total(start)
        cur, cur_val = dict(start), init_val
        best, best_val = dict(start), init_val
        dw = np.ones(len(DESTROY))
        rw = np.ones(len(REPAIR_K))
        d_score = np.zeros(len(DESTROY))
        r_score = np.zeros(len(REPAIR_K))
        d_use = np.zeros(len(DESTROY))
        r_use = np.zeros(len(REPAIR_K))
        temp = acfg.start_temp_frac * max(abs(init_val), 1.0)
        s1, s2, s3 = acfg.scores
        lo, hi = acfg.destroy_frac
        budget_s = acfg.improve_budget_ms / 1000.0
        iters, accepted, budget_hit = 0, 0, False
        for it in range(acfg.iterations_per_tick):
            elapsed = time.perf_counter() - t0
            # stop before an iteration that would not fit (mean iteration time so far)
            if elapsed + (elapsed / iters if iters else 0.0) > budget_s:
                budget_hit = True
                break
            n = sum(r.n_tasks for r in cur.values())
            if n == 0:
                break
            iters += 1
            d = int(rng.choice(len(DESTROY), p=dw / dw.sum()))
            r = int(rng.choice(len(REPAIR_K), p=rw / rw.sum()))
            q = max(1, round(float(rng.uniform(lo, hi)) * n))
            partial, _ = DESTROY[d][1](kit, cur, q, rng)
            have = {tid for rs in partial.values() for tid in rs.task_ids()}
            pool2 = [t for t in pool if t.id not in have]
            cand, _ = regret_insert(kit, partial, pool2, REPAIR_K[r][1], self.is_rejected)
            val = total(cand)
            d_use[d] += 1
            r_use[r] += 1
            score = 0.0
            if val > best_val + 1e-9:
                best, best_val = dict(cand), val
                score = s1
            if val > cur_val + 1e-9:
                cur, cur_val = cand, val
                score = max(score, s2)
                accepted += 1
            elif temp > 0 and float(rng.random()) < math.exp((val - cur_val) / temp):
                cur, cur_val = cand, val
                score = max(score, s3)
                accepted += 1
            d_score[d] += score
            r_score[r] += score
            temp *= acfg.cooling
            if (it + 1) % _SEGMENT == 0:
                for w, sc, us in ((dw, d_score, d_use), (rw, r_score, r_use)):
                    used = us > 0
                    w[used] = (1 - acfg.reaction) * w[used] + acfg.reaction * sc[used] / us[used]
                    w[:] = np.maximum(w, 1e-3)
                    sc[:] = 0.0
                    us[:] = 0.0
        gain = best_val - init_val
        swapped = gain > 1e-9
        meta: dict[str, object] = {
            "alns_iterations": iters,
            "alns_accepted": accepted,
            "alns_budget_hit": budget_hit,
            "alns_ms": (time.perf_counter() - t0) * 1000.0,
            "alns_initial": init_val,
            "alns_best": best_val,
            "alns_swapped": swapped,
            "alns_gain_frac": gain / max(abs(init_val), 1e-9),
        }
        return (best if swapped else dict(start)), meta


register_allocator(ALNSImprover.name, ALNSImprover)
