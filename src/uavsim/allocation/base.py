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

import heapq
import itertools
import math
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import networkx as nx
import numpy as np
import numpy.typing as npt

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
_FULL_FRAC = 0.999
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
Coverage = tuple[tuple[Vec3, ...], float]
CoverageCache = dict[tuple[str, str], tuple[Coverage | None, tuple[str, int]]]
"""(task id, UAV class) -> (sweep and coverage fraction, grid key it was built on)."""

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


def planning_reach(snapshot: WorldSnapshot) -> frozenset[str]:
    """UAVs an allocator may plan: the snapshot's planning group if set (a coordination
    group, ADR 0013), else the GCS-connected UAVs."""
    if snapshot.planning_group is not None:
        return snapshot.planning_group
    return gcs_connected(snapshot)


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
    left to do, is charging / queued as the last step of its plan (an optional top-up), or
    is one of the snapshot's ``replan_busy`` UAVs (ADR 0020).
    """
    out: list[str] = []
    for uid in sorted(snapshot.uavs):
        u = snapshot.uavs[uid]
        if u.mode in ("FAILED", "RTB") or uid not in connected:
            continue
        up = prev_plan.uav_plans.get(uid) if prev_plan is not None else None
        k = snapshot.plan_progress.get(uid, 0)
        if (
            uid in snapshot.replan_busy
            or up is None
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
        coverage_cache: CoverageCache | None = None,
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

    def sweep_clear(self, pts: Sequence[Vec3]) -> bool:
        """True if a coverage sweep clears the hazards until the next grid refresh.

        A sweep follows its polygon, not the path planner, so it is checked here (ADR
        0010): against this grid's hazard copy, grown by the planning buffer plus how far
        a fire can spread (growth + wind drift) from the copy's time to the next refresh.
        """
        grid = self.nav.grid
        hz = grid.hazards
        ahead = max(0.0, self.t - hz.t) + self.cfg.sim.grid_refresh_s
        spread = 0.0
        for f in hz.fires.values():
            w = grid.wind_at(Vec3(f.cx, f.cy, float(grid.z_levels[0])))
            spread = max(spread, f.spread_m(ahead, math.hypot(w.x, w.y)))
        buf = self.cfg.routing.hazard_buffer_m + spread
        # bounding-box prefilter: the exact (shapely) check runs only near a hazard
        x0, x1 = min(p.x for p in pts) - buf, max(p.x for p in pts) + buf
        y0, y1 = min(p.y for p in pts) - buf, max(p.y for p in pts) + buf
        boxes = [
            (f.cx - f.radius_m, f.cy - f.radius_m, f.cx + f.radius_m, f.cy + f.radius_m)
            for f in hz.fires.values()
        ]
        boxes += [n.footprint.bounds for n in hz.nfzs.values() if n.active(hz.t)]
        if not any(
            bx0 <= x1 and x0 <= bx1 and by0 <= y1 and y0 <= by1 for bx0, by0, bx1, by1 in boxes
        ):
            return True
        return not any(hz.segment_blocked(a, b, buf) for a, b in itertools.pairwise(pts))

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
            if not self.sweep_clear(pts):
                return None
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
        deadline = task.hard_deadline
        if a.hold_until is not None:
            # PRD 8.4 c8: a relay holds its whole window, so it must start by the window
            # start; with a hold of the window's length, that is "end by the window end".
            deadline = a.hold_until if deadline is None else min(deadline, a.hold_until)
        seq = SequenceStep(
            "TASK",
            location=hover,
            duration_s=a.hold_s,
            earliest_start=a.not_before,
            hard_deadline=deadline,
        )
        return [Visit("DO_TASK", task.id, hover, (hover,), seq, hover, hover, a)]

    def charge_visit(
        self,
        uav: UAVState,
        station_id: str,
        kind: Literal["CHARGE", "SWAP"],
        target_soc_frac: float = 1.0,
    ) -> Visit:
        """Charge (to ``target_soc_frac`` of capacity) or swap at a station, landing on the
        UAV's pad."""
        st = self.station(station_id)
        pad = self.nav.pad(uav.id, st)
        frac = 1.0 if kind == "SWAP" else target_soc_frac
        seq = SequenceStep(kind, target_id=station_id, target_soc_frac=frac)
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
        """Single-UAV coverage route and its coverage fraction. Cached per task and class
        while the sweep still clears the live hazards; a failed build is retried once the
        grid has changed (ADR 0020)."""
        grid = self.nav.grid
        key = (task.id, spec.cls)
        hit = self._coverage.get(key)
        if hit is not None:
            res, built_on = hit
            if built_on == grid.key or (res is not None and self.sweep_clear(res[0])):
                return res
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
        self._coverage[key] = (result, grid.key)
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

        report = self.energy.with_leg_cost(leg, keep_home_legs=True).is_feasible(
            uav, [v.seq for v in visits], self.t
        )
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
            soc_after = cap if v.kind == "SWAP" else out.soc_end_wh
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
            end, soc_end = arrive, soc_a
            if v.kind in ("CHARGE", "SWAP"):
                end, soc_end = self._forced_stop(uav, v, arrive, soc_a)
            steps.append(
                PlanStep(
                    v.kind, v.target_id, v.action_waypoints, arrive, end, soc_a - soc_end, soc_end
                )
            )
            t, soc = end, soc_end
        return Draft(UAVPlan(uav.id, tuple(steps)), report, {})

    def _forced_stop(
        self, uav: UAVState, v: Visit, arrive: float, soc: float
    ) -> tuple[float, float]:
        """End time and SoC of a forced charge or swap: full pack, at the first free slot
        (or pack) in the planning bookings, so the step's timing is real (ADR 0010)."""
        st = self.station(v.target_id)
        bm = self.energy.battery(uav.spec)
        soc = max(soc, 0.0)
        if v.kind == "SWAP" and st.swap_time_s is not None:
            dur = st.swap_time_s
            recharge = bm.charge_time_s(soc, bm.capacity_wh, st.charge_power_w)
            start = self.energy.stations.earliest_start(st.id, arrive, dur, "SWAP", recharge)
        else:
            dur = bm.charge_time_s(soc, bm.capacity_wh, st.charge_power_w)
            start = self.energy.stations.earliest_start(st.id, arrive, dur)
        return (start if start is not None else arrive) + dur, bm.capacity_wh


class HazardAwareLegs:
    """Fast-oracle legs that go around buffered hazards and no-fly zones (ADR 0010).

    The fast estimate's detour factor is calibrated on the city, not on the fires that
    appear during a run (Phase 4 open issue 3). For a leg whose straight line crosses a
    hazard column, the horizontal distance is replaced by the length of the shortest
    8-connected path around the hazards on a coarse 2D grid (``coarse`` x the voxel size,
    a cell blocked if any of its columns is). The fast estimate is scaled by that ratio.
    Path planning would be exact but costs ~100 ms per long leg, and every hazard change
    clears the oracle's cache; the final plan is still rebuilt with exact legs.
    """

    def __init__(self, oracle: CostOracle, coarse: int = 4) -> None:
        self.oracle = oracle
        self.coarse = coarse
        self._reset()

    def _reset(self) -> None:
        grid = self.oracle.grid
        self._key = grid.key
        cols = grid.hazard_mask.any(axis=0)
        self._cols = cols
        self._any = bool(cols.any())
        self._res = grid.res_xy
        c = self.coarse
        ny, nx = cols.shape
        pad = np.zeros((-(-ny // c) * c, -(-nx // c) * c), dtype=bool)
        pad[:ny, :nx] = cols
        self._blocked = pad.reshape(pad.shape[0] // c, c, pad.shape[1] // c, c).any(axis=(1, 3))
        self._cres = self._res * c
        self._hit: dict[tuple[int, int, int, int], bool] = {}
        self._ratio: dict[tuple[int, int, int, int], float] = {}
        self._legs: dict[tuple[str, float, Vec3, Vec3], SegmentCost] = {}

    def crosses(self, a: Vec3, b: Vec3) -> bool:
        """True if the horizontal segment ``a -> b`` touches a hazard column."""
        if not self._any:
            return False
        r = self._res
        key = (int(a.x // r), int(a.y // r), int(b.x // r), int(b.y // r))
        hit = self._hit.get(key)
        if hit is None:
            ny, nx = self._cols.shape
            n = max(2, math.ceil(math.hypot(b.x - a.x, b.y - a.y) / (r / 2.0)) + 1)
            hit = False
            for i in range(n):
                f = i / (n - 1)
                ix = int((a.x + (b.x - a.x) * f) // r)
                iy = int((a.y + (b.y - a.y) * f) // r)
                if 0 <= ix < nx and 0 <= iy < ny and self._cols[iy, ix]:
                    hit = True
                    break
            self._hit[key] = hit
        return hit

    def detour_ratio(self, a: Vec3, b: Vec3) -> float:
        """Around-the-hazards distance over straight distance (``inf`` if walled in)."""
        cr = self._cres
        ny, nx = self._blocked.shape
        s = (min(max(int(a.y // cr), 0), ny - 1), min(max(int(a.x // cr), 0), nx - 1))
        g = (min(max(int(b.y // cr), 0), ny - 1), min(max(int(b.x // cr), 0), nx - 1))
        key = (*s, *g)
        hit = self._ratio.get(key)
        if hit is not None:
            return hit
        straight = math.hypot(g[0] - s[0], g[1] - s[1])
        if straight == 0:
            self._ratio[key] = 1.0
            return 1.0
        length = _octile_astar(self._blocked, s, g)
        ratio = max(1.0, length / straight) if math.isfinite(length) else math.inf
        self._ratio[key] = ratio
        return ratio

    def __call__(self, spec: UAVSpec, payload_kg: float, a: Vec3, b: Vec3, t: float) -> SegmentCost:
        """``LegCostFn`` for ``EnergyManager``."""
        if self.oracle.grid.key != self._key:
            self._reset()
        key = (spec.cls, round(payload_kg, 3), a, b)
        hit = self._legs.get(key)
        if hit is not None:
            return hit  # fast legs do not depend on time (the grid's wind is fixed)
        est = self.oracle.fast(spec, a, b, t, payload_kg)
        if not est.feasible or not self.crosses(a, b):
            out = SegmentCost(est.energy_wh, est.time_s)
        else:
            k = self.detour_ratio(a, b)
            out = (
                SegmentCost(est.energy_wh * k, est.time_s * k)
                if math.isfinite(k)
                else SegmentCost(math.inf, math.inf)
            )
        self._legs[key] = out
        return out


def _octile_astar(blocked: npt.NDArray[np.bool_], s: tuple[int, int], g: tuple[int, int]) -> float:
    """Shortest 8-connected path length (cells) on ``blocked``; start and goal are always
    treated as free. ``inf`` if there is none."""
    ny, nx = blocked.shape
    sq2 = math.sqrt(2.0)

    def h(c: tuple[int, int]) -> float:
        dy, dx = abs(c[0] - g[0]), abs(c[1] - g[1])
        return (sq2 - 1.0) * min(dy, dx) + max(dy, dx)

    best: dict[tuple[int, int], float] = {s: 0.0}
    heap: list[tuple[float, float, tuple[int, int]]] = [(h(s), 0.0, s)]
    while heap:
        _, d, c = heapq.heappop(heap)
        if c == g:
            return d
        if d > best.get(c, math.inf):
            continue
        y, x = c
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                n = (y + dy, x + dx)
                if not (0 <= n[0] < ny and 0 <= n[1] < nx):
                    continue
                if blocked[n] and n != g:
                    continue
                nd = d + (sq2 if dy and dx else 1.0)
                if nd < best.get(n, math.inf):
                    best[n] = nd
                    heapq.heappush(heap, (nd + h(n), nd, n))
    return math.inf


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


def idle_charge_plan(
    builder: PlanBuilder,
    uav: UAVState,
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
    if uav.mode in ("QUEUED", "CHARGING"):
        return None  # keep topping up (or waiting) where it is
    # The UAV's own bookings must not queue it behind itself; they come back if it keeps
    # its plan (the engine books a new plan's stops when it is dispatched).
    stations = builder.energy.stations
    own = stations.cancel_uav(uav.id, snapshot.t)
    out = _idle_charge_plan(builder, uav, snapshot)
    if out is None:
        stations.restore(own)
    return out


def _idle_charge_plan(
    builder: PlanBuilder,
    uav: UAVState,
    snapshot: WorldSnapshot,
) -> tuple[UAVPlan, bool] | None:
    cap = uav.spec.battery_wh
    here = station_at(snapshot, builder.nav, uav)
    if here is not None and uav.soc_wh >= _FULL_FRAC * cap:
        return None
    if here is not None and snapshot.stations[here].online:
        kind = charge_kind(builder, here)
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
        kind = charge_kind(builder, sid)
        d = builder.build(uav, [builder.charge_visit(uav, sid, kind)])
        if d is not None:
            return d.plan, False
    if here is not None or uav.pos.z <= 0.5:
        return None  # on the ground: wait for a station to come back
    floor = uav.spec.battery_wh * (1.0 - builder.cfg.energy.usable_fraction)
    usable = uav.soc_wh - floor
    best: tuple[bool, float, str, Draft] | None = None
    for _, offline, sid in options:
        kind = charge_kind(builder, sid)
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


def charge_kind(builder: PlanBuilder, station_id: str) -> Literal["CHARGE", "SWAP"]:
    """Swap where the station can and has a pack in stock, else charge."""
    st = builder.station(station_id)
    return "SWAP" if st.swap_time_s is not None and (st.batteries or 0) > 0 else "CHARGE"
