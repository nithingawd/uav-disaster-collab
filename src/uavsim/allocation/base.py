"""Task-allocator interface, registry and the shared plan builder (PRD 9.6).

``TaskAllocator.allocate(snapshot, prev_plan, oracle, energy) -> Plan`` is the strategy
interface. ``allocation.algorithm`` names a registered factory.

``PlanBuilder`` turns "UAV ``u`` does these visits" into a ``UAVPlan`` with waypoints, ETAs
and predicted SoC, and checks it with ``EnergyManager.is_feasible``:
- Every flown leg is planned with the ``Navigator``, and its exact time and energy are fed
  to the feasibility check.
- The reserve's home-energy queries use the fast Cost Oracle.

Task visits follow ``agents.uav_agent.task_action``, the same semantics the agent executes:
- SURVEY and SAR fly a boustrophedon coverage route at the sweep altitude and speed.
- ASSESS, CONFIRM and RELAY hover at their point.
- DELIVERY is a ``PICKUP`` followed by a ``DROP``.
"""

import math
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import networkx as nx

from uavsim.agents.uav_agent import TaskAction, task_action
from uavsim.core.config import Config
from uavsim.core.errors import ConfigError, NoPathError
from uavsim.core.geometry import dist3
from uavsim.core.types import (
    ChargingStation,
    Plan,
    PlanStep,
    PlanStepKind,
    Task,
    TaskStatus,
    TaskType,
    UAVPlan,
    UAVSpec,
    UAVState,
    Vec3,
)
from uavsim.cost.oracle import CostOracle
from uavsim.energy.manager import EnergyManager, FeasibilityReport, SequenceStep
from uavsim.energy.models import SegmentCost
from uavsim.routing.base import Path
from uavsim.routing.coverage import CoveragePlanner, coverage_params
from uavsim.routing.navigator import Navigator
from uavsim.world.world import WorldSnapshot

_NEAR_M = 1.0
_AT_STATION_M = 200.0


@dataclass(frozen=True)
class AllocationContext:
    """What an allocator is built with (besides the per-call arguments)."""

    cfg: Config
    navigator: Navigator


class TaskAllocator(ABC):
    """Strategy interface for task allocation (PRD 9.6)."""

    name: str = "abstract"

    @abstractmethod
    def allocate(
        self,
        snapshot: WorldSnapshot,
        prev_plan: Plan | None,
        oracle: CostOracle,
        energy: EnergyManager,
    ) -> Plan:
        """Return a fleet plan for ``snapshot``, warm-started from ``prev_plan``."""


AllocatorFactory = Callable[[AllocationContext], TaskAllocator]
_REGISTRY: dict[str, AllocatorFactory] = {}


def register_allocator(name: str, factory: AllocatorFactory) -> None:
    """Register ``factory`` under ``name``; names must be unique."""
    if name in _REGISTRY:
        raise ValueError(f"allocator {name!r} is already registered")
    _REGISTRY[name] = factory


def available_allocators() -> tuple[str, ...]:
    """Registered allocator names, sorted."""
    return tuple(sorted(_REGISTRY))


def make_allocator(name: str, ctx: AllocationContext) -> TaskAllocator:
    """Build the registered allocator ``name`` (``allocation.algorithm``)."""
    try:
        factory = _REGISTRY[name]
    except KeyError:
        raise ConfigError(
            f"allocation.algorithm: unknown allocator {name!r}; "
            f"available: {list(available_allocators())}"
        ) from None
    return factory(ctx)


# --------------------------------------------------------------------------------------
# Snapshot helpers
# --------------------------------------------------------------------------------------


def gcs_connected(snapshot: WorldSnapshot) -> frozenset[str]:
    """UAVs with a comm path to at least one ground station (centralized reach)."""
    g = snapshot.comm_graph
    out: set[str] = set()
    for comp in nx.connected_components(g):
        if any(g.nodes[n].get("kind") == "station" for n in comp):
            out.update(n for n in comp if g.nodes[n].get("kind") == "uav")
    return frozenset(out)


def capable(spec: UAVSpec, task: Task) -> bool:
    """Capabilities and payload capacity allow ``spec`` to do ``task``."""
    return task.required_caps <= spec.capabilities and task.payload_kg <= spec.max_payload_kg


def open_tasks(snapshot: WorldSnapshot) -> list[Task]:
    """Released, unassigned tasks (``PENDING``), in id order."""
    return [
        snapshot.tasks[k]
        for k in sorted(snapshot.tasks)
        if snapshot.tasks[k].status == TaskStatus.PENDING
    ]


def available_uavs(
    snapshot: WorldSnapshot, prev_plan: Plan | None, connected: frozenset[str]
) -> list[str]:
    """UAVs a centralized allocator may (re)plan now, in id order.

    A UAV is available if it is alive, linked to a ground station and either has nothing
    left to do or is charging / queued as the last step of its plan (an optional top-up).
    """
    out: list[str] = []
    for uid in sorted(snapshot.uavs):
        u = snapshot.uavs[uid]
        if u.mode in ("FAILED", "RTB") or uid not in connected:
            continue
        up = prev_plan.uav_plans.get(uid) if prev_plan is not None else None
        k = snapshot.plan_progress.get(uid, 0)
        if (
            up is None
            or k >= len(up.steps)
            or (
                k == len(up.steps) - 1
                and up.steps[k].kind in ("CHARGE", "SWAP")
                and u.mode in ("QUEUED", "CHARGING")
            )
        ):
            out.append(uid)
    return out


def task_weight(task: Task, base: float) -> float:
    """``w_j = base^(p_j - 1)`` (PRD 8.1)."""
    return float(base ** (task.priority - 1))


# --------------------------------------------------------------------------------------
# Plan builder
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Visit:
    """One action of a plan: fly to ``at``, then do ``kind`` there.

    ``feas_at`` is where ``EnergyManager`` thinks the visit is (a station's position for
    charge stops; the pad is a few metres away). ``action`` is the task semantics.
    """

    kind: PlanStepKind
    target_id: str
    at: Vec3
    action_waypoints: tuple[Vec3, ...]
    seq: SequenceStep
    feas_at: Vec3
    end: Vec3
    action: TaskAction | None = None


@dataclass(frozen=True)
class Draft:
    """A built plan and its feasibility report."""

    plan: UAVPlan
    report: FeasibilityReport
    coverage_fraction: Mapping[str, float]


class PlanBuilder:
    """Builds and checks ``UAVPlan``s for one allocation round.

    Args:
        ctx: Allocation context (config, navigator).
        oracle: Cost Oracle (fast estimates for the reserve and for pre-checks).
        energy: Energy manager (reserve policy, stations).
        snapshot: The world snapshot being planned for.
        coverage_cache: Optional cache of coverage routes shared across rounds.
    """

    def __init__(
        self,
        ctx: AllocationContext,
        oracle: CostOracle,
        energy: EnergyManager,
        snapshot: WorldSnapshot,
        coverage_cache: dict[tuple[object, ...], tuple[tuple[Vec3, ...], float] | None]
        | None = None,
    ) -> None:
        self.ctx = ctx
        self.cfg = ctx.cfg
        self.nav = ctx.navigator
        self.oracle = oracle
        self.energy = energy
        self.snap = snapshot
        self.t = snapshot.t
        self._coverage = coverage_cache if coverage_cache is not None else {}

    # --- visits -----------------------------------------------------------------------

    def station(self, station_id: str) -> ChargingStation:
        """Station state from the snapshot."""
        return self.snap.stations[station_id]

    def task_visits(self, uav: UAVState, task: Task) -> list[Visit] | None:
        """Visits that do ``task`` with exact task points (``None`` if impossible)."""
        spec = uav.spec
        cov = self.cfg.routing.coverage
        if task.type == TaskType.DELIVERY:
            pick = self._pickup_point(uav, task)
            drop = self.nav.task_point(task.location)
            if pick is None or drop is None:
                return None
            out: list[Visit] = []
            for kind, p in (("PICKUP", pick), ("DROP", drop)):
                a = task_action(task, kind, spec, cov)
                out.append(
                    Visit(
                        kind,  # type: ignore[arg-type]
                        task.id,
                        p,
                        (p,),
                        SequenceStep(
                            "TASK",
                            location=p,
                            duration_s=a.hold_s,
                            payload_delta_kg=a.payload_delta_kg,
                            hard_deadline=task.hard_deadline if kind == "DROP" else None,
                        ),
                        p,
                        p,
                        a,
                    )
                )
            return out
        a = task_action(task, "DO_TASK", spec, cov)
        if task.type in (TaskType.SURVEY, TaskType.SAR):
            route = self.coverage_route(spec, task)
            if route is None:
                return None
            pts, _ = route
            assert a.airspeed is not None
            # Time the sweep with this grid's wind: at a constant airspeed the power is
            # constant, so the energy manager's ``P(airspeed) * duration`` then matches the
            # wind-aware path integral.
            sweep = self.nav.planner.model.path_cost(
                spec, uav.payload_kg, pts, self.nav.grid.wind_fn(), self.t, a.airspeed
            )
            if not sweep.feasible:
                return None
            seq = SequenceStep(
                "TASK",
                location=pts[0],
                end_location=pts[-1],
                duration_s=sweep.time_s,
                airspeed=a.airspeed,
                hard_deadline=task.hard_deadline,
            )
            return [Visit("DO_TASK", task.id, pts[0], pts, seq, pts[0], pts[-1], a)]
        hover = self.nav.task_point(task.location)
        if hover is None:
            return None
        seq = SequenceStep(
            "TASK",
            location=hover,
            duration_s=a.hold_s,
            earliest_start=a.not_before,
            hard_deadline=task.hard_deadline,
        )
        return [Visit("DO_TASK", task.id, hover, (hover,), seq, hover, hover, a)]

    def charge_visit(
        self, uav: UAVState, station_id: str, kind: Literal["CHARGE", "SWAP"]
    ) -> Visit:
        """Charge (to full) or swap at a station, landing on the UAV's pad."""
        st = self.station(station_id)
        pad = self.nav.pad(uav.id, st)
        seq = SequenceStep(kind, target_id=station_id)
        return Visit(kind, station_id, pad, (pad,), seq, st.pos, pad)

    def _pickup_point(self, uav: UAVState, task: Task) -> Vec3 | None:
        p = task.pickup_location
        if p is None:
            return None
        for st in self.snap.stations.values():
            if math.dist(st.pos[:2], p[:2]) < _NEAR_M:
                return self.nav.pad(uav.id, st)
        return self.nav.task_point(p)

    def coverage_route(self, spec: UAVSpec, task: Task) -> tuple[tuple[Vec3, ...], float] | None:
        """Single-UAV coverage route and its coverage fraction (cached per hazard state)."""
        grid = self.nav.grid
        key = (task.id, spec.cls, grid.key)
        if key in self._coverage:
            return self._coverage[key]
        assert task.geometry is not None
        cov = self.cfg.routing.coverage
        alt, _, fp = coverage_params(task.type, spec, cov)
        region = task.geometry.buffer(fp)
        obstacles = grid.blocked_footprint(alt, region)

        def connector(a: Vec3, b: Vec3) -> Sequence[Vec3]:
            path = self.nav.plan(a, b, spec, self.t)
            if path is None:
                raise NoPathError(f"coverage transit {a} -> {b}")
            return path.waypoints

        result: tuple[tuple[Vec3, ...], float] | None
        try:
            plan = CoveragePlanner(cov.overlap).plan(
                task.geometry, fp, alt, k=1, obstacles=obstacles, connector=connector
            )
        except NoPathError:
            result = None
        else:
            pts = plan.routes[0].waypoints
            result = (pts, plan.coverage_fraction()) if len(pts) >= 2 else None
        self._coverage[key] = result
        return result

    # --- checks -----------------------------------------------------------------------

    def fast_feasible(self, uav: UAVState, task: Task) -> bool:
        """Cheap pre-check: fast oracle legs, approximate task points and durations."""
        spec = uav.spec
        a = task_action(task, "DO_TASK", spec, self.cfg.routing.coverage)
        if task.type == TaskType.DELIVERY:
            pick = task.pickup_location or task.location
            ap = task_action(task, "PICKUP", spec, self.cfg.routing.coverage)
            seq = [
                SequenceStep(
                    "TASK", location=pick, duration_s=ap.hold_s, payload_delta_kg=task.payload_kg
                ),
                SequenceStep(
                    "TASK",
                    location=task.location,
                    duration_s=ap.hold_s,
                    payload_delta_kg=-task.payload_kg,
                    hard_deadline=task.hard_deadline,
                ),
            ]
        elif a.airspeed is not None:
            seq = [
                SequenceStep(
                    "TASK",
                    location=task.location,
                    duration_s=task.duration_est,
                    airspeed=a.airspeed,
                )
            ]
        else:
            seq = [
                SequenceStep(
                    "TASK",
                    location=task.location,
                    duration_s=a.hold_s,
                    earliest_start=a.not_before,
                    hard_deadline=task.hard_deadline,
                )
            ]
        return self.energy.is_feasible(uav, seq, self.t).feasible

    def build(self, uav: UAVState, visits: Sequence[Visit], check: bool = True) -> Draft | None:
        """Plan every leg of ``visits`` and return the plan if it is feasible.

        With ``check=False`` an infeasible plan is still returned (used for a forced
        return to a charger); ``None`` then only means a leg has no path.
        """
        spec = uav.spec
        legs: dict[tuple[Vec3, Vec3, float], Path] = {}
        paths: list[Path] = []
        pos, feas_pos, payload = uav.pos, uav.pos, uav.payload_kg
        for v in visits:
            path = self.nav.plan(pos, v.at, spec, self.t, payload)
            if path is None or not path.feasible:
                return None
            legs[(feas_pos, v.feas_at, round(payload, 3))] = path
            paths.append(path)
            pos = v.end
            feas_pos = v.seq.end_location or v.feas_at
            if v.seq.kind == "TASK":
                payload += v.seq.payload_delta_kg

        def leg(s: UAVSpec, p_kg: float, a: Vec3, b: Vec3, t: float) -> SegmentCost:
            hit = legs.get((a, b, round(p_kg, 3)))
            if hit is not None:
                return SegmentCost(hit.energy_wh, hit.time_s)
            est = self.oracle.fast(s, a, b, t, p_kg)
            return SegmentCost(est.energy_wh, est.time_s)

        report = self.energy.with_leg_cost(leg).is_feasible(uav, [v.seq for v in visits], self.t)
        if check and not report.feasible:
            return None
        if len(report.steps) < len(visits):
            if check:
                return None
            return self._forced(uav, visits, paths, report)
        steps: list[PlanStep] = []
        t_prev, soc_prev = self.t, uav.soc_wh
        cov: dict[str, float] = {}
        cap = uav.spec.battery_wh
        for v, path, out in zip(visits, paths, report.steps, strict=True):
            if path.length_m > _NEAR_M:
                steps.append(
                    PlanStep(
                        "GOTO",
                        v.target_id,
                        path.waypoints,
                        t_prev,
                        out.arrive_t,
                        soc_prev - out.soc_arrive_wh,
                        out.soc_arrive_wh,
                    )
                )
            soc_after = cap if v.kind in ("CHARGE", "SWAP") else out.soc_end_wh
            steps.append(
                PlanStep(
                    v.kind,
                    v.target_id,
                    v.action_waypoints,
                    out.arrive_t,
                    out.end_t,
                    out.soc_arrive_wh - out.soc_end_wh,
                    soc_after,
                )
            )
            t_prev, soc_prev = out.end_t, out.soc_end_wh
            if v.action is not None and v.action.airspeed is not None:
                task = self.snap.tasks.get(v.target_id)
                if task is not None:
                    route = self.coverage_route(spec, task)
                    if route is not None:
                        cov[v.target_id] = route[1]
        return Draft(UAVPlan(uav.id, tuple(steps)), report, cov)

    def _forced(
        self,
        uav: UAVState,
        visits: Sequence[Visit],
        paths: Sequence[Path],
        report: FeasibilityReport,
    ) -> Draft:
        """Plan steps from the planned paths alone (the reserve check failed part-way)."""
        steps: list[PlanStep] = []
        t, soc = self.t, uav.soc_wh
        for v, path in zip(visits, paths, strict=True):
            arrive, soc_a = t + path.time_s, soc - path.energy_wh
            if path.length_m > _NEAR_M:
                steps.append(
                    PlanStep("GOTO", v.target_id, path.waypoints, t, arrive, path.energy_wh, soc_a)
                )
            soc_end = uav.spec.battery_wh if v.kind in ("CHARGE", "SWAP") else soc_a
            steps.append(
                PlanStep(v.kind, v.target_id, v.action_waypoints, arrive, arrive, 0.0, soc_end)
            )
            t, soc = arrive, soc_end
        return Draft(UAVPlan(uav.id, tuple(steps)), report, {})


def station_at(snapshot: WorldSnapshot, nav: Navigator, uav: UAVState) -> str | None:
    """Station the UAV is landed at (its pad, or within 200 m of the station), if any."""
    if uav.pos.z > 0.5:
        return None
    best: tuple[float, str] | None = None
    for sid in sorted(snapshot.stations):
        st = snapshot.stations[sid]
        d = min(dist3(uav.pos, nav.pad(uav.id, st)), math.dist(uav.pos[:2], st.pos[:2]))
        if d <= _AT_STATION_M and (best is None or d < best[0]):
            best = (d, sid)
    return best[1] if best else None
