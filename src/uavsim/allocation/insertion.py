"""Route-building allocators and ``EnergyAwareInsertion`` (PRD 9.6, 10.3).

**Who is planned.** Like the baselines, the route-building allocators plan only the
*available* UAVs (idle, or charging as the last step of their plan). A busy UAV's route
is never changed (owner decision, ADR 0010). So the PRD 10.3 warm start keeps every busy
UAV's plan as it is. Tasks that were released back to ``PENDING`` carry a switch penalty
if they go to a different UAV than before.

**Shared machinery (``RouteKit``).** Per round:
- Task items are built once per (UAV, task) with the exact task points and sweep routes
  (``PlanBuilder.task_visits``).
- Candidate routes are scored with ``RouteEvaluator`` on hazard-aware fast legs
  (``HazardAwareLegs``), against a private copy of the station table (``for_planning``).
- If no insertion position is feasible, the energy policy may add charging stops
  (``EnergyManager.insert_charging_stops``; PRD 10.4). Stops only go between items, never
  between a delivery's pickup and drop.
- Accepted routes with stops are booked tentatively in the copy, so later candidates see
  the queue (queue-aware policy only; the other policies ignore bookings).
- The chosen routes are rebuilt with exact legs (``PlanBuilder.build``). If that fails, the
  last task is dropped and the route is retried, at most ``max_exact_tries`` times.
- A UAV with no task gets the same charge plan as greedy (``idle_charge_plan``). Under the
  reactive policy, a UAV below the threshold gets it instead of tasks.

**Regret insertion (PRD 10.3).** Every unassigned task gets its best insertion into each
route. ``regret_j`` is the sum, over the 2nd to k-th best routes, of what is lost if task j
cannot have its best route. A missing alternative counts as "not served" (delta 0). The
task with the largest ``regret_j + EPS * delta_1`` is inserted, ties broken by priority
then id. After an insertion, only the options for the changed route are recomputed. A
task is inserted only if it raises the objective (``delta > 0``). A route holds at most
``allocation.max_route_tasks`` tasks.
"""

import math
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from uavsim.allocation.base import (
    AllocationContext,
    CoverageCache,
    Draft,
    HazardAwareLegs,
    PlanBuilder,
    TaskAllocator,
    available_uavs,
    capable,
    idle_charge_plan,
    open_tasks,
    planning_reach,
    register_allocator,
)
from uavsim.allocation.objective import (
    ObjectiveParams,
    RouteEvaluator,
    RouteItem,
    RouteState,
    plan_objective,
)
from uavsim.core.types import Plan, PlanStep, Task, UAVPlan, UAVState
from uavsim.cost.oracle import CostOracle
from uavsim.energy.manager import EnergyManager
from uavsim.world.world import WorldSnapshot

EPS = 0.1
"""Weight of the best delta in the regret score (PRD 10.3 ``epsilon``)."""
_SOC_BUCKET = 0.05
_POS_BUCKET_M = 100.0
_TASK_STEPS = ("DO_TASK", "PICKUP", "DROP")


def prev_owners(prev_plan: Plan | None) -> dict[str, str]:
    """Task id -> UAV id for every task step in ``prev_plan``."""
    out: dict[str, str] = {}
    if prev_plan is None:
        return out
    for uid in sorted(prev_plan.uav_plans):
        for s in prev_plan.uav_plans[uid].steps:
            if s.kind in _TASK_STEPS and s.target_id:
                out.setdefault(s.target_id, uid)
    return out


@dataclass
class ItemCache:
    """Task items kept across rounds, with the planning grid key they were built on.

    Items do not depend on the wind, and a growing fire changes the grid key at every
    refresh, so a key change does not drop them (ADR 0020). A cached item is reused while
    its points and sweeps still clear the live hazards (``RouteKit._still_clear``); an
    unreachable one (``None``) is retried once the grid has changed.
    """

    items: dict[tuple[object, ...], tuple[RouteItem | None, tuple[str, int]]] = field(
        default_factory=dict
    )


class RouteKit:
    """Per-round route toolkit (items, insertion options, charging, exact builds).

    Args:
        ctx: Allocation context.
        snapshot: World state being planned.
        oracle: Cost Oracle.
        energy: The run's energy manager (a private planning copy is made).
        prev_plan: Previous fleet plan (switch penalties).
        coverage_cache: Coverage-route cache shared across rounds.
        item_cache: Task-item cache shared across rounds (``ItemCache``).
    """

    def __init__(
        self,
        ctx: AllocationContext,
        snapshot: WorldSnapshot,
        oracle: CostOracle,
        energy: EnergyManager,
        prev_plan: Plan | None,
        coverage_cache: CoverageCache | None = None,
        item_cache: "ItemCache | None" = None,
    ) -> None:
        self.ctx = ctx
        self.cfg = ctx.cfg
        self.snap = snapshot
        self.t = snapshot.t
        self.energy = energy.for_planning().with_leg_cost(HazardAwareLegs(oracle))
        self.builder = PlanBuilder(ctx, oracle, self.energy, snapshot, coverage_cache)
        self.params = ObjectiveParams.from_config(self.cfg.allocation, snapshot.t)
        self.eval = RouteEvaluator(self.energy, self.params, snapshot.tasks, prev_owners(prev_plan))
        self.max_tasks = self.cfg.allocation.max_route_tasks
        self._items = item_cache if item_cache is not None else ItemCache()
        self._fresh: set[tuple[object, ...]] = set()
        self._chargeable: dict[tuple[str, str], bool] = {}
        self.exact_builds = 0

    # --- items ------------------------------------------------------------------------

    def task_item(self, uav: UAVState, task: Task) -> RouteItem | None:
        """The task block for ``uav`` (``None`` if it has no reachable task point)."""
        key = (
            uav.id,
            round(uav.payload_kg, 3),
            task.id,
            task.location,
            task.pickup_location,
            task.hard_deadline,
            task.time_window,
        )
        grid_key = self.builder.nav.grid.key
        hit = self._items.items.get(key)
        if key in self._fresh and hit is not None:
            return hit[0]
        if (
            hit is None
            or (hit[0] is None and hit[1] != grid_key)
            or (hit[0] is not None and not self._still_clear(hit[0]))
        ):
            visits = self.builder.task_visits(uav, task)
            item = RouteItem("TASK", task.id, tuple(visits)) if visits is not None else None
            hit = (item, grid_key)
            self._items.items[key] = hit
        self._fresh.add(key)  # checked against this round's hazards
        return hit[0]

    def _still_clear(self, item: RouteItem) -> bool:
        """A cached item is reused only if its sweeps and task points still clear the live
        hazards (ADR 0010, ADR 0020)."""
        return all(
            self.builder.sweep_clear(
                v.action_waypoints if len(v.action_waypoints) > 1 else (v.at, v.at)
            )
            for v in item.visits
        )

    def charge_item(
        self, uav: UAVState, station_id: str, kind: Literal["CHARGE", "SWAP"], frac: float = 1.0
    ) -> RouteItem:
        """A charging stop."""
        return RouteItem(
            kind, station_id, (self.builder.charge_visit(uav, station_id, kind, frac),)
        )

    def empty(self, uav: UAVState) -> RouteState:
        """The UAV's empty route."""
        return self.eval.evaluate(uav, [], self.t)

    # --- options ----------------------------------------------------------------------

    def charging(self, state: RouteState) -> RouteState | None:
        """``state`` with charging stops added by the energy policy (or ``None``)."""
        if state.feasible:
            return state
        if not self.energy.policy.plans_stops:
            return None
        have = sum(1 for it in state.items if it.kind != "TASK")
        limit = self.cfg.energy.max_charge_stops - have
        if limit <= 0:
            return None
        seq = [s for it in state.items for s in it.steps]
        bounds = [0]
        for it in state.items:
            bounds.append(bounds[-1] + len(it.visits))
        items_ = state.items
        # A stop goes between items, never next to an existing stop.
        gaps = [
            b
            for k, b in enumerate(bounds)
            if not (k > 0 and items_[k - 1].kind != "TASK")
            and not (k < len(items_) and items_[k].kind != "TASK")
        ]
        ins = self.energy.insert_charging_stops(state.uav, seq, self.t, gaps, limit)
        if ins is None:
            return None
        inserted = set(ins.inserted)
        orig = iter(state.items)
        items: list[RouteItem] = []
        k = 0
        while k < len(ins.sequence):
            if k in inserted:
                st = ins.sequence[k]
                assert st.target_id is not None and st.kind in ("CHARGE", "SWAP")
                kind: Literal["CHARGE", "SWAP"] = "SWAP" if st.kind == "SWAP" else "CHARGE"
                items.append(self.charge_item(state.uav, st.target_id, kind, st.target_soc_frac))
                k += 1
            else:
                it = next(orig)
                items.append(it)
                k += len(it.visits)
        out = self.eval.evaluate(state.uav, items, self.t)
        return out if out.feasible else None

    def options(self, state: RouteState, item: RouteItem) -> list[RouteState]:
        """Feasible routes with ``item`` inserted.

        Charging stops are tried only when no position is feasible without them, only for
        an energy failure (reserve or terminal), only if the item can be done on a full
        pack from the nearest station (``chargeable``), and only with the item appended:
        the stop search itself covers every gap, "charge first" included.
        """
        n = len(state.items)
        cands = [self.eval.insert(state, item, p) for p in range(n + 1)]
        ok = [c for c in cands if c.feasible]
        if ok or not self.energy.policy.plans_stops or not self.chargeable(state.uav, item):
            return ok
        last = cands[n]
        if last.report.reason not in ("reserve", "terminal"):
            return []  # a stop only adds time: it cannot fix a deadline or a path
        r = self.charging(last)
        return [] if r is None else [r]

    def chargeable(self, uav: UAVState, item: RouteItem) -> bool:
        """True if ``item`` alone is feasible on a full pack, starting from the online
        station nearest to it (a necessary condition for a charging stop to help)."""
        key = (uav.id, item.target_id)
        hit = self._chargeable.get(key)
        if hit is None:
            first = item.visits[0].at
            near = min(
                self.energy.stations.online_positions(),
                key=lambda s: math.dist(s[1][:2], first[:2]),
                default=None,
            )
            hit = False
            if near is not None:
                full = replace(uav, pos=near[1], soc_wh=uav.spec.battery_wh)
                hit = self.eval.evaluate(full, [item], self.t).feasible
            self._chargeable[key] = hit
        return hit

    def best_insert(self, state: RouteState, task: Task) -> RouteState | None:
        """Best feasible insertion of ``task`` into ``state`` (``None`` if none)."""
        if state.n_tasks >= self.max_tasks or not capable(state.uav.spec, task):
            return None
        item = self.task_item(state.uav, task)
        if item is None:
            return None
        opts = self.options(state, item)
        if not opts:
            return None
        return max(opts, key=lambda s: s.value)

    def without(self, state: RouteState, task_ids: Iterable[str]) -> RouteState:
        """``state`` minus some tasks; its charging stops are dropped and re-planned."""
        drop = set(task_ids)
        items = [it for it in state.items if it.kind == "TASK" and it.target_id not in drop]
        out = self.eval.evaluate(state.uav, items, self.t)
        if out.feasible:
            return out
        return self.charging(out) or out

    # --- bookings and exact builds -----------------------------------------------------

    def book(self, state: RouteState) -> None:
        """Tentatively book ``state``'s charging stops in the planning station table."""
        bm = self.energy.battery(state.uav.spec)
        self.energy.stations.book_plan(state.uav.id, self.stop_steps(state), bm, self.t)

    def stop_steps(self, state: RouteState) -> list[PlanStep]:
        """``state``'s charge and swap stops as plan steps (predicted times and SoC)."""
        steps: list[PlanStep] = []
        idx = 0
        for it in state.items:
            for v in it.visits:
                if idx >= len(state.report.steps):
                    break
                o = state.report.steps[idx]
                if v.kind in ("CHARGE", "SWAP"):
                    steps.append(
                        PlanStep(
                            v.kind,
                            v.target_id,
                            (),
                            o.arrive_t,
                            o.end_t,
                            o.soc_arrive_wh - o.soc_end_wh,
                            o.soc_end_wh,
                        )
                    )
                idx += 1
        return steps

    def book_plan(self, uav: UAVState, plan: UAVPlan) -> None:
        """Book a plan's charge and swap stops in the planning station table (replacing
        the UAV's own bookings), so later plans this round queue behind them."""
        self.energy.stations.book_plan(uav.id, plan.steps, self.energy.battery(uav.spec), self.t)

    def materialize(self, state: RouteState) -> Draft | None:
        """Exact plan for ``state`` (``None`` if a leg has no path or the check fails).

        A successful plan's charge and swap stops replace the UAV's tentative bookings,
        so the next exact build queues behind the exact times (the order the engine
        commits them in).
        """
        self.exact_builds += 1
        visits = [v for it in state.items for v in it.visits]
        uav = state.uav
        own = self.energy.stations.cancel_uav(uav.id, self.t)
        draft = self.builder.build(uav, visits)
        if draft is None:
            self.energy.stations.restore(own)
        else:
            bm = self.energy.battery(uav.spec)
            self.energy.stations.book_plan(uav.id, draft.plan.steps, bm, self.t)
        return draft


# --------------------------------------------------------------------------------------
# Regret insertion
# --------------------------------------------------------------------------------------


def delta(after: RouteState, before: RouteState) -> float:
    """Objective gain of ``after`` over ``before`` (an infeasible base counts 0)."""
    base = before.value if before.feasible else 0.0
    return after.value - base


Rejected = Callable[[str, str], bool]
"""``(uav_id, task_id) -> True`` to skip a pair (a failed exact build this state)."""


def regret_insert(
    kit: RouteKit,
    routes: dict[str, RouteState],
    pool: Sequence[Task],
    k: int,
    rejected: Rejected | None = None,
) -> tuple[dict[str, RouteState], list[Task]]:
    """Regret-k insertion of ``pool`` into ``routes`` (PRD 10.3). Returns the new routes
    and the tasks left unassigned."""
    routes = dict(routes)
    opts: dict[tuple[str, str], RouteState | None] = {}
    todo = sorted(pool, key=lambda t: (-t.priority, t.id))
    left: list[Task] = []
    skip = rejected or (lambda _u, _t: False)
    while todo:
        best: tuple[tuple[float, int, str], Task, str, RouteState] | None = None
        dead: list[Task] = []
        for task in todo:
            gains: list[tuple[float, str, RouteState]] = []
            for uid in sorted(routes):
                st = routes[uid]
                if skip(uid, task.id):
                    continue
                key = (task.id, uid)
                if key not in opts:
                    opts[key] = kit.best_insert(st, task)
                o = opts[key]
                if o is not None:
                    d = delta(o, st)
                    if d > 0:
                        gains.append((d, uid, o))
            if not gains:
                dead.append(task)
                continue
            gains.sort(key=lambda g: (-g[0], g[1]))
            d1 = gains[0][0]
            regret = sum(d1 - (gains[m][0] if m < len(gains) else 0.0) for m in range(1, k))
            score = (regret + EPS * d1, task.priority, task.id)
            if best is None or _better(score, best[0]):
                best = (score, task, gains[0][1], gains[0][2])
        for task in dead:
            todo.remove(task)
            left.append(task)
        if best is None:
            break
        _, task, uid, new = best
        routes[uid] = new
        todo.remove(task)
        for key in [key for key in opts if key[1] == uid]:
            del opts[key]
        if any(it.kind != "TASK" for it in new.items) and kit.energy.policy.uses_queues:
            kit.book(new)
            for key in [key for key, o in opts.items() if o is not None and _has_stop(o)]:
                del opts[key]
    return routes, left


def _better(a: tuple[float, int, str], b: tuple[float, int, str]) -> bool:
    """Larger score, then higher priority, then smaller id."""
    if a[0] != b[0]:
        return a[0] > b[0]
    if a[1] != b[1]:
        return a[1] > b[1]
    return a[2] < b[2]


def _has_stop(state: RouteState) -> bool:
    return any(it.kind != "TASK" for it in state.items)


# --------------------------------------------------------------------------------------
# Route-building allocator base
# --------------------------------------------------------------------------------------


@dataclass
class RoundResult:
    """Routes chosen by an allocator's ``build_routes`` (before exact builds)."""

    routes: dict[str, RouteState]
    meta: dict[str, object] = field(default_factory=dict)


class RouteAllocator(TaskAllocator):
    """Shared round structure for the route-building allocators.

    Subclasses implement ``build_routes``: given empty routes for the available UAVs and
    the open tasks, return the routes to fly.
    """

    name = "route_abstract"

    def __init__(self, ctx: AllocationContext) -> None:
        self.ctx = ctx
        self._coverage: CoverageCache = {}
        self._items = ItemCache()
        self._rejected: dict[tuple[str, str], tuple[object, ...]] = {}
        self._states: dict[str, tuple[object, ...]] = {}

    def build_routes(
        self, kit: RouteKit, routes: dict[str, RouteState], pool: list[Task]
    ) -> RoundResult:
        """Choose routes for the available UAVs (override)."""
        raise NotImplementedError

    def allocate(
        self,
        snapshot: WorldSnapshot,
        prev_plan: Plan | None,
        oracle: CostOracle,
        energy: EnergyManager,
    ) -> Plan:
        """One round: build routes, rebuild them exactly, and assemble the fleet plan."""
        t_start = time.perf_counter()
        kit = RouteKit(self.ctx, snapshot, oracle, energy, prev_plan, self._coverage, self._items)
        prev: dict[str, UAVPlan] = dict(prev_plan.uav_plans) if prev_plan is not None else {}
        avail = available_uavs(snapshot, prev_plan, planning_reach(snapshot))
        pending = open_tasks(snapshot)
        routes: dict[str, RouteState] = {}
        charge_first: list[str] = []
        busy = snapshot.replan_busy
        for uid in avail:
            uav = snapshot.uavs[uid]
            if uid not in busy and energy.policy.charge_first(energy.battery(uav.spec), uav.soc_wh):
                charge_first.append(uid)
            else:
                routes[uid] = kit.empty(uav)
        self._states = {uid: self._state_key(snapshot.uavs[uid], kit) for uid in routes}
        pool = [t for t in pending if any(capable(r.uav.spec, t) for r in routes.values())]
        committed = kit.energy.stations.copy()
        result = self.build_routes(kit, routes, pool)
        # Tentative bookings made while searching are dropped: the exact builds book the
        # chosen plans (and a UAV that keeps its plan keeps its booking).
        kit.energy.stations = committed
        # A busy UAV given back exactly the tasks it is flying keeps its plan: no exact
        # rebuild and no re-dispatch (ADR 0020).
        kept = {
            uid: r.task_ids()
            for uid, r in result.routes.items()
            if uid in busy
            and r.n_tasks > 0
            and list(r.task_ids()) == _remaining(prev_plan, snapshot, uid)
        }
        drafts, final = self._materialize(
            kit, {k: v for k, v in result.routes.items() if k not in kept}
        )

        new: dict[str, UAVPlan] = {}
        forced: list[str] = []
        coverage: dict[str, float] = {}
        assigned: dict[str, list[str]] = {}
        for uid in avail:
            d = drafts.get(uid)
            if d is not None:
                new[uid] = d.plan
                coverage.update(d.coverage_fraction)
                assigned[uid] = list(final[uid].task_ids())
                continue
            if uid in kept:
                assigned[uid] = list(kept[uid])
                continue
            if uid in busy:
                continue  # keeps its plan; the engine drops it if its tasks went elsewhere
            uav = snapshot.uavs[uid]
            fallback = idle_charge_plan(kit.builder, uav, snapshot)
            if fallback is not None:
                new[uid], was_forced = fallback
                kit.book_plan(uav, new[uid])
                if was_forced:
                    forced.append(uid)
        done = {tid for tids in assigned.values() for tid in tids}
        states = [final[uid] for uid in sorted(final) if uid in drafts]
        objective = plan_objective(states, kit.params, pending)
        return Plan(
            created_at=snapshot.t,
            algorithm=self.name,
            uav_plans={**prev, **new},
            unassigned_task_ids=frozenset(t.id for t in pending if t.id not in done),
            objective_value=objective,
            meta={
                "compute_s": time.perf_counter() - t_start,
                "available": avail,
                "assigned": assigned,
                "replanned": sorted(new),
                "forced_charge": forced,
                "charge_first": charge_first,
                "coverage_fraction": coverage,
                "exact_builds": kit.exact_builds,
                "walks": kit.eval.walks,
                "objective": "prd_8_3",
                # The routes as optimised (before the exact rebuild), same evaluator.
                "objective_planned": plan_objective(
                    [r for r in result.routes.values() if r.n_tasks > 0], kit.params, pending
                ),
                **result.meta,
            },
        )

    # --- internals --------------------------------------------------------------------

    def is_rejected(self, uid: str, tid: str) -> bool:
        """True if ``(uid, tid)`` failed an exact build in the UAV's current state."""
        key = self._rejected.get((uid, tid))
        return key is not None and key == self._states.get(uid)

    def _state_key(self, uav: UAVState, kit: RouteKit) -> tuple[object, ...]:
        cap = uav.spec.battery_wh
        return (
            math.floor(uav.soc_wh / (cap * _SOC_BUCKET)),
            round(uav.pos.x / _POS_BUCKET_M),
            round(uav.pos.y / _POS_BUCKET_M),
            round(uav.pos.z / _POS_BUCKET_M),
            kit.builder.nav.grid.key,
        )

    def _materialize(
        self, kit: RouteKit, routes: Mapping[str, RouteState]
    ) -> tuple[dict[str, Draft], dict[str, RouteState]]:
        """Exact builds; on failure drop the last task and retry (``max_exact_tries``)."""
        drafts: dict[str, Draft] = {}
        final: dict[str, RouteState] = {}
        tries = self.ctx.cfg.allocation.max_exact_tries
        for uid in sorted(routes):
            st = routes[uid]
            for _ in range(tries):
                if st.n_tasks == 0 or not st.feasible:
                    break
                d = kit.materialize(st)
                if d is not None:
                    drafts[uid], final[uid] = d, st
                    break
                last = st.task_ids()[-1]
                self._rejected[(uid, last)] = self._states.get(uid, ())
                st = kit.without(st, [last])
        return drafts, final


def _remaining(prev_plan: Plan | None, snapshot: WorldSnapshot, uid: str) -> list[str]:
    """Task ids still ahead in ``uid``'s previous plan, in order."""
    up = prev_plan.uav_plans.get(uid) if prev_plan is not None else None
    if up is None:
        return []
    out: list[str] = []
    for s in up.steps[snapshot.plan_progress.get(uid, 0) :]:
        if s.kind in _TASK_STEPS and s.target_id and s.target_id not in out:
            out.append(s.target_id)
    return out


class EnergyAwareInsertion(RouteAllocator):
    """Regret-k insertion with energy feasibility and charging-stop insertion."""

    name = "energy_aware_insertion"

    def build_routes(
        self, kit: RouteKit, routes: dict[str, RouteState], pool: list[Task]
    ) -> RoundResult:
        """PRD 10.3 on the available UAVs."""
        k = self.ctx.cfg.allocation.regret_k
        out, left = regret_insert(kit, routes, pool, k, self.is_rejected)
        return RoundResult(out, {"regret_k": k, "left": [t.id for t in left]})


register_allocator(EnergyAwareInsertion.name, EnergyAwareInsertion)
