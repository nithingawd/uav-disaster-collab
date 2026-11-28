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

``objective_value`` is the summed weight ``2^(p-1)`` of the tasks assigned this round. The
PRD 8.3 objective arrives with ``allocation/objective.py`` in Phase 5.
"""

import math
import time
from typing import Literal

from uavsim.allocation.base import (
    AllocationContext,
    Draft,
    PlanBuilder,
    TaskAllocator,
    available_uavs,
    capable,
    gcs_connected,
    open_tasks,
    register_allocator,
    station_at,
    task_weight,
)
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

    def __init__(self, ctx: AllocationContext) -> None:
        self.ctx = ctx
        self._rejected: dict[tuple[str, str], tuple[object, ...]] = {}
        self._coverage: dict[tuple[object, ...], tuple[tuple[Vec3, ...], float] | None] = {}

    def allocate(
        self,
        snapshot: WorldSnapshot,
        prev_plan: Plan | None,
        oracle: CostOracle,
        energy: EnergyManager,
    ) -> Plan:
        """One greedy round over the available UAVs."""
        t_start = time.perf_counter()
        builder = PlanBuilder(self.ctx, oracle, energy, snapshot, self._coverage)
        prev: dict[str, UAVPlan] = dict(prev_plan.uav_plans) if prev_plan is not None else {}
        connected = gcs_connected(snapshot)
        avail = available_uavs(snapshot, prev_plan, connected)
        pending = open_tasks(snapshot)
        claimed: set[str] = set()
        new: dict[str, UAVPlan] = {}
        assigned: dict[str, str] = {}
        coverage: dict[str, float] = {}
        forced: list[str] = []
        exact_builds = 0
        base = self.ctx.cfg.allocation.priority_weight_base
        objective = 0.0
        for uid in avail:
            uav = snapshot.uavs[uid]
            draft, n_exact = self._best_task(uav, pending, claimed, builder, oracle, snapshot.t)
            exact_builds += n_exact
            if draft is not None:
                tid = _first_task(draft.plan)
                new[uid] = draft.plan
                claimed.add(tid)
                assigned[uid] = tid
                coverage.update(draft.coverage_fraction)
                objective += task_weight(snapshot.tasks[tid], base)
                continue
            fallback = self._charge_plan(uav, builder, prev.get(uid), snapshot)
            if fallback is not None:
                plan, was_forced = fallback
                new[uid] = plan
                if was_forced:
                    forced.append(uid)
        uav_plans = {**prev, **new}
        unassigned = frozenset(t.id for t in pending if t.id not in claimed)
        return Plan(
            created_at=snapshot.t,
            algorithm=self.name,
            uav_plans=uav_plans,
            unassigned_task_ids=unassigned,
            objective_value=objective,
            meta={
                "compute_s": time.perf_counter() - t_start,
                "available": avail,
                "assigned": assigned,
                "replanned": sorted(new),
                "forced_charge": forced,
                "coverage_fraction": coverage,
                "exact_builds": exact_builds,
                "objective": "assigned_weight",
            },
        )

    # --- internals --------------------------------------------------------------------

    def _best_task(
        self,
        uav: UAVState,
        pending: list[Task],
        claimed: set[str],
        builder: PlanBuilder,
        oracle: CostOracle,
        t: float,
    ) -> tuple[Draft | None, int]:
        spec = uav.spec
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
        state = self._state_key(uav, builder)
        for task in ranked:
            key = (uav.id, task.id)
            if self._rejected.get(key) == state:
                continue
            if not builder.fast_feasible(uav, task):
                continue
            if tries >= self.ctx.cfg.allocation.max_exact_tries:
                break
            tries += 1
            visits = builder.task_visits(uav, task)
            draft = builder.build(uav, visits) if visits is not None else None
            if draft is None:
                self._rejected[key] = state
                continue
            return draft, tries
        return None, tries

    def _state_key(self, uav: UAVState, builder: PlanBuilder) -> tuple[object, ...]:
        cap = uav.spec.battery_wh
        return (
            math.floor(uav.soc_wh / (cap * _SOC_BUCKET)),
            round(uav.pos.x / _POS_BUCKET_M),
            round(uav.pos.y / _POS_BUCKET_M),
            round(uav.pos.z / _POS_BUCKET_M),
            builder.nav.grid.key,
        )

    def _charge_plan(
        self,
        uav: UAVState,
        builder: PlanBuilder,
        prev: UAVPlan | None,
        snapshot: WorldSnapshot,
    ) -> tuple[UAVPlan, bool] | None:
        """Plan for a UAV without a task: charge (or swap), or ``None`` to stay as it is.

        A UAV on the ground only takes off on a plan that passes the energy check; with
        none, it stays landed (it uses no energy there). A UAV in the air that has no
        feasible option is sent anyway (``forced``). It goes to the station whose planned
        path costs the least energy, provided that is within its usable energy (online
        stations first; at an offline one it lands and waits). If no station is in reach,
        no plan is made and the agent's emergency reflexes act.
        """
        cap = uav.spec.battery_wh
        if uav.mode in ("QUEUED", "CHARGING"):
            return None  # keep topping up (or waiting) where it is
        here = station_at(snapshot, builder.nav, uav)
        if here is not None and uav.soc_wh >= _FULL_FRAC * cap:
            return None
        if here is not None and snapshot.stations[here].online:
            kind = _charge_kind(builder, here)
            d = builder.build(uav, [builder.charge_visit(uav, here, kind)], check=False)
            return (d.plan, not d.report.feasible) if d is not None else None
        options: list[tuple[float, bool, str]] = []
        for sid in sorted(snapshot.stations):
            st = snapshot.stations[sid]
            pad = builder.nav.pad(uav.id, st)
            est = builder.oracle.fast(uav.spec, uav.pos, pad, snapshot.t, uav.payload_kg)
            if est.feasible:
                options.append((est.energy_wh, not st.online, sid))
        for _, offline, sid in sorted(options, key=lambda o: (o[1], o[0])):
            if offline:
                continue
            kind = _charge_kind(builder, sid)
            d = builder.build(uav, [builder.charge_visit(uav, sid, kind)])
            if d is not None:
                return d.plan, False
        if here is not None or uav.pos.z <= 0.5:
            return None  # on the ground: wait for a station to come back
        floor = uav.spec.battery_wh * (1.0 - self.ctx.cfg.energy.usable_fraction)
        usable = uav.soc_wh - floor
        best: tuple[bool, float, str, Draft] | None = None
        for _, offline, sid in options:
            kind = _charge_kind(builder, sid)
            d = builder.build(uav, [builder.charge_visit(uav, sid, kind)], check=False)
            if d is None:
                continue
            need = sum(s.energy_wh for s in d.plan.steps if s.kind == "GOTO")
            if need > usable:
                continue
            key = (offline, need, sid)
            if best is None or key < best[:3]:
                best = (offline, need, sid, d)
        if best is None:
            return None  # nothing within reach: the agent's reflexes take over
        return best[3].plan, True


def _charge_kind(builder: PlanBuilder, station_id: str) -> Literal["CHARGE", "SWAP"]:
    st = builder.station(station_id)
    return "SWAP" if st.swap_time_s is not None and (st.batteries or 0) > 0 else "CHARGE"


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
