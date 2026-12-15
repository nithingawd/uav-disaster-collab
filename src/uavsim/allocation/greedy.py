"""``GreedyNearest``: the baseline allocator (PRD 9.6).

Each available UAV (in id order) takes the nearest feasible task:

1. Candidates are the ``PENDING`` tasks it is capable of. They are ranked by fast-oracle
   travel time to the task's entry point, then by priority (higher first), then by id.
2. Walking that list, a candidate must pass the fast feasibility pre-check, then an exact
   build: every leg is path-planned and checked against the reserve. At most
   ``allocation.max_exact_tries`` exact builds are tried per UAV per round.
3. A UAV that gets no task heads for a charger.
   - In the air, it goes to the online station that is cheapest to reach.
   - On the ground at an online station, it charges there unless it is already full.
   - At a station that can swap and has a spare pack, it swaps instead of charging.
   - These charge stops are the last step of the plan, so a later round may replace them
     with a task.

The allocator keeps one piece of state across rounds: (UAV, task) pairs whose exact build
failed. A pair is not retried until the UAV's SoC changes by 5% of capacity, the UAV
moves 100 m, or the planning grid changes.

Phase 5 (ADR 0010):
- Candidates are scored with the shared ``RouteKit`` (hazard-aware fast legs) instead of
  the plain fast pre-check.
- The energy policy applies. Under ``reactive``, a UAV below the threshold charges first,
  and a task that does not fit the battery is skipped. Under ``predictive`` /
  ``queue_aware``, charging stops are inserted ahead of a task that needs them.
- ``objective_value`` is the PRD 8.3 objective of the assigned routes.
"""

import math
import time

from uavsim.allocation.base import (
    AllocationContext,
    CoverageCache,
    Draft,
    PlanBuilder,
    TaskAllocator,
    available_uavs,
    capable,
    idle_charge_plan,
    open_tasks,
    planning_reach,
    register_allocator,
)
from uavsim.allocation.insertion import ItemCache, RouteKit
from uavsim.allocation.objective import RouteState, plan_objective
from uavsim.core.types import Plan, Task, TaskType, UAVPlan, UAVState, Vec3
from uavsim.cost.oracle import CostOracle
from uavsim.energy.manager import EnergyManager
from uavsim.world.world import WorldSnapshot

_SOC_BUCKET = 0.05
_POS_BUCKET_M = 100.0
_FULL_FRAC = 0.999


class GreedyNearest(TaskAllocator):
    """Each idle UAV takes the nearest feasible task (baseline)."""

    name = "greedy_nearest"
    candidate_limit: int | None = None

    def __init__(self, ctx: AllocationContext) -> None:
        self.ctx = ctx
        self._rejected: dict[tuple[str, str], tuple[object, ...]] = {}
        self._coverage: CoverageCache = {}
        self._items = ItemCache()

    def allocate(
        self,
        snapshot: WorldSnapshot,
        prev_plan: Plan | None,
        oracle: CostOracle,
        energy: EnergyManager,
    ) -> Plan:
        """One greedy round over the available UAVs."""
        t_start = time.perf_counter()
        kit = RouteKit(self.ctx, snapshot, oracle, energy, prev_plan, self._coverage, self._items)
        builder = kit.builder
        prev: dict[str, UAVPlan] = dict(prev_plan.uav_plans) if prev_plan is not None else {}
        connected = planning_reach(snapshot)
        avail = available_uavs(snapshot, prev_plan, connected)
        pending = open_tasks(snapshot)
        claimed: set[str] = set()
        new: dict[str, UAVPlan] = {}
        assigned: dict[str, str] = {}
        coverage: dict[str, float] = {}
        forced: list[str] = []
        charge_first: list[str] = []
        states: list[RouteState] = []
        exact_builds = 0
        for uid in avail:
            uav = snapshot.uavs[uid]
            if energy.policy.charge_first(energy.battery(uav.spec), uav.soc_wh):
                charge_first.append(uid)
            else:
                draft, n_exact, state = self._best_task(uav, pending, claimed, kit, snapshot.t)
                exact_builds += n_exact
                if draft is not None and state is not None:
                    tid = _first_task(draft.plan)
                    new[uid] = draft.plan
                    claimed.add(tid)
                    assigned[uid] = tid
                    coverage.update(draft.coverage_fraction)
                    states.append(state)
                    continue
            fallback = idle_charge_plan(builder, uav, snapshot)
            if fallback is not None:
                plan, was_forced = fallback
                new[uid] = plan
                kit.book_plan(uav, plan)
                if was_forced:
                    forced.append(uid)
        uav_plans = {**prev, **new}
        unassigned = frozenset(t.id for t in pending if t.id not in claimed)
        return Plan(
            created_at=snapshot.t,
            algorithm=self.name,
            uav_plans=uav_plans,
            unassigned_task_ids=unassigned,
            objective_value=plan_objective(states, kit.params, pending),
            meta={
                "compute_s": time.perf_counter() - t_start,
                "available": avail,
                "assigned": assigned,
                "replanned": sorted(new),
                "forced_charge": forced,
                "charge_first": charge_first,
                "coverage_fraction": coverage,
                "exact_builds": exact_builds,
                "objective": "prd_8_3",
            },
        )

    # --- internals --------------------------------------------------------------------

    def _best_task(
        self,
        uav: UAVState,
        pending: list[Task],
        claimed: set[str],
        kit: RouteKit,
        t: float,
    ) -> tuple[Draft | None, int, RouteState | None]:
        spec = uav.spec
        oracle = kit.builder.oracle
        cands = [k for k in pending if k.id not in claimed and capable(spec, k)]
        ranked = sorted(
            cands,
            key=lambda k: (
                oracle.fast(spec, uav.pos, _entry(k), t, uav.payload_kg).time_s,
                -k.priority,
                k.id,
            ),
        )
        tries = 0
        state = self._state_key(uav, kit.builder)
        for task in ranked[: self.candidate_limit]:
            key = (uav.id, task.id)
            if self._rejected.get(key) == state:
                continue
            item = kit.task_item(uav, task)
            if item is None:
                continue
            route = kit.eval.evaluate(uav, [item], t)
            if not route.feasible:
                charged = kit.charging(route)  # None unless the policy plans stops
                if charged is None:
                    continue
                route = charged
            if tries >= self.ctx.cfg.allocation.max_exact_tries:
                break
            tries += 1
            draft = kit.materialize(route)
            if draft is None:
                self._rejected[key] = state
                continue
            return draft, tries, route
        return None, tries, None

    def _state_key(self, uav: UAVState, builder: PlanBuilder) -> tuple[object, ...]:
        cap = uav.spec.battery_wh
        return (
            math.floor(uav.soc_wh / (cap * _SOC_BUCKET)),
            round(uav.pos.x / _POS_BUCKET_M),
            round(uav.pos.y / _POS_BUCKET_M),
            round(uav.pos.z / _POS_BUCKET_M),
            builder.nav.grid.key,
        )


def _entry(task: Task) -> Vec3:
    if task.type == TaskType.DELIVERY and task.pickup_location is not None:
        return task.pickup_location
    return task.location


def _first_task(plan: UAVPlan) -> str:
    for s in plan.steps:
        if s.kind in ("DO_TASK", "PICKUP", "DROP") and s.target_id:
            return s.target_id
    raise AssertionError("plan has no task step")


register_allocator(GreedyNearest.name, GreedyNearest)


class DecoupledNearest(GreedyNearest):
    """Commit to the nearest candidate before routing and battery checks.

    A rejected choice leaves the UAV idle or charging this round, with the same
    dispatch safeguards as GreedyNearest.
    """

    name = "decoupled_nearest"
    candidate_limit = 1


register_allocator(DecoupledNearest.name, DecoupledNearest)
