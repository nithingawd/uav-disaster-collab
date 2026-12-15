"""Simulation engine: the per-tick loop of PRD 6.3.

Each tick (``dt = sim.dt_s``), at time ``t``:

1. Pop and apply the due scenario events, then react to them. A failure stops its agent,
   and a cancellation stops the work on that task. Station changes are synced to the
   scheduler and the runtime, and plans that relied on a changed station are dropped.
2. Expire tasks whose hard deadline or relay window has passed.
3. Refresh the planning grid:
   - hazards every ``sim.grid_refresh_s``, and at once on a hazard event or a no-fly-zone
     switch;
   - wind every ``sim.wind_refresh_s``.
   After a refresh, check every UAV's remaining route against the current hazards, and
   repair it where it is blocked.
4. Reflexes: lost link, emergency return (every ``agents.reflex_period_s``), collision
   avoidance.
5. Replan: the replanning manager (PRD 9.8, 10.9, ADR 0020) decides from the tick's
   signals whether to run a cycle and which busy UAVs it may change (local repair,
   escalated to a full replan). Dispatch each changed UAV plan to a UAV in a planning
   group.
6. Step every agent, then run the SAR sensor scans (which may spawn ``CONFIRM`` tasks).
   Then step the station bench chargers and the world (time, wind, hazards, comm graph).
7. Record the tick.

Agents are always visited in id order, and every random draw comes from a named stream of
the world's RNG factory. The same config and seed therefore give the same run.
"""

import dataclasses
import math
import time
from collections.abc import Callable, Collection, Mapping
from types import MappingProxyType
from typing import Any

import networkx as nx

from uavsim.agents.reflexes import (
    LAND_BACK_MAX_ALT_M,
    ReflexContext,
    avoid_collisions,
    emergency_return,
    escape_hazard,
    land_back,
    lost_link,
    reserve_floor_wh,
    return_to_station,
)
from uavsim.agents.uav_agent import (
    AgentContext,
    EventSink,
    UAVAgent,
    agents_by_id,
    plan_task_ids,
)
from uavsim.allocation.base import (
    AllocationContext,
    HazardAwareLegs,
    TaskAllocator,
    capable,
    make_allocator,
)
from uavsim.allocation.validator import validate_plan
from uavsim.coordination.merge import AgentView, merge_plans
from uavsim.coordination.modes import PlanningGroup, make_coordination
from uavsim.coordination.relay_planner import plan_relays
from uavsim.core.config import Config, fleet_uav_ids
from uavsim.core.geometry import (
    buffer_polygon,
    dist3,
    point_in_polygon,
    segment_intersects_prism,
)
from uavsim.core.types import (
    Capability,
    Event,
    EventType,
    Plan,
    PlanStep,
    Task,
    TaskStatus,
    TaskType,
    UAVPlan,
    UAVState,
    Vec3,
)
from uavsim.cost.oracle import CostOracle
from uavsim.energy.manager import EnergyManager
from uavsim.energy.models import EnergyModel
from uavsim.energy.stations import StationRuntime, StationScheduler
from uavsim.logging.schemas import plan_record
from uavsim.metrics.kpis import TaskLedger, latency_stats, pwc_now, task_kpis
from uavsim.metrics.recorder import Recorder, StationSample, TickSample
from uavsim.replanning.manager import ReplanningManager, weight_of
from uavsim.replanning.stability import dwell_ok, frozen
from uavsim.routing.base import make_planner
from uavsim.routing.grid import VoxelGrid, hazard_key, nfz_in_window
from uavsim.routing.navigator import Navigator
from uavsim.world.hazards import HazardManager
from uavsim.world.world import World, WorldSnapshot

_CLOSED = (TaskStatus.COMPLETED, TaskStatus.EXPIRED, TaskStatus.FAILED)


class TaskBook:
    """Task status transitions on the world's tasks, mirrored into the KPI ledger."""

    def __init__(self, world: World, ledger: TaskLedger, emit: EventSink) -> None:
        self.world = world
        self.ledger = ledger
        self.emit = emit
        self.owner: dict[str, str] = {}
        self.duplicates = 0

    def get(self, task_id: str) -> Task | None:
        """The world's task object."""
        return self.world.tasks.get(task_id)

    def is_open(self, task_id: str) -> bool:
        """Released, not cancelled, not completed or expired."""
        task = self.world.tasks.get(task_id)
        return (
            task is not None
            and task_id not in self.world.cancelled_task_ids
            and task.status not in _CLOSED
        )

    def assign(self, task_id: str, uav_id: str) -> None:
        """A plan containing the task was dispatched to ``uav_id``.

        A task another UAV already has in progress keeps its owner (two coordination
        groups can claim the same task; only one executes it, ADR 0013 D7).
        """
        task = self.world.tasks[task_id]
        if task.status == TaskStatus.IN_PROGRESS and self.owner.get(task_id, uav_id) != uav_id:
            return
        if task.status == TaskStatus.PENDING:
            task.status = TaskStatus.ASSIGNED
        if task.status in (TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS):
            self.owner[task_id] = uav_id
            self.ledger.observe(task).uav = uav_id
            self.ledger.records[task_id].status = str(task.status)

    def start(self, task_id: str, uav_id: str, t: float) -> bool:
        """First action on the task began. Returns False (and changes nothing) if another
        UAV already has the task in progress: the execution guard (ADR 0013 D7)."""
        task = self.world.tasks[task_id]
        if task.status in _CLOSED:
            return True
        if task.status == TaskStatus.IN_PROGRESS and self.owner.get(task_id, uav_id) != uav_id:
            self.duplicates += 1
            self.emit(t, "TASK_DUPLICATE", {"task": task_id, "uav": uav_id})
            return False
        task.status = TaskStatus.IN_PROGRESS
        self.owner[task_id] = uav_id
        rec = self.ledger.observe(task)
        rec.status = str(task.status)
        rec.uav = uav_id
        if rec.start_t is None:
            rec.start_t = t
            self.emit(t, "TASK_START", {"task": task_id, "uav": uav_id})
        return True

    def complete(self, task_id: str, uav_id: str, t: float) -> None:
        """The task is done."""
        task = self.world.tasks[task_id]
        if task.status in _CLOSED:
            return
        task.status = TaskStatus.COMPLETED
        rec = self.ledger.observe(task)
        rec.status = str(task.status)
        rec.complete_t = t
        rec.uav = uav_id
        if rec.start_t is None:
            rec.start_t = t
        if task.type in (TaskType.SURVEY, TaskType.SAR):
            rec.progress = max(rec.progress, 1.0)
        self.owner.pop(task_id, None)
        self.emit(t, "TASK_COMPLETE", {"task": task_id, "uav": uav_id})

    def release(self, task_id: str, uav_id: str, t: float, reason: str) -> None:
        """``uav_id`` gives the task up; it returns to ``PENDING`` if still open."""
        task = self.world.tasks.get(task_id)
        if task is None or self.owner.get(task_id) != uav_id:
            return
        self.owner.pop(task_id, None)
        if task.status in (TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS):
            task.status = TaskStatus.PENDING
            rec = self.ledger.observe(task)
            rec.status = str(task.status)
            rec.releases += 1
            self.emit(t, "TASK_RELEASE", {"task": task_id, "uav": uav_id, "reason": reason})

    def progress(self, task_id: str, uav_id: str, fraction: float) -> None:
        """Coverage progress of a SURVEY / SAR attempt (the best attempt counts)."""
        task = self.world.tasks.get(task_id)
        if task is not None:
            rec = self.ledger.observe(task)
            rec.progress = max(rec.progress, min(1.0, fraction))

    def expire(self, t: float) -> list[str]:
        """Expire tasks that can no longer be done; return their ids."""
        out: list[str] = []
        for tid in sorted(self.world.visible_tasks()):
            task = self.world.tasks[tid]
            if task.status in _CLOSED or task.status == TaskStatus.IN_PROGRESS:
                continue
            hd = task.hard_deadline
            w_end = task.time_window[1] if task.time_window is not None else None
            if (hd is not None and t > hd) or (
                task.type == TaskType.RELAY and w_end is not None and t >= w_end
            ):
                task.status = TaskStatus.EXPIRED
                rec = self.ledger.observe(task)
                rec.status = str(task.status)
                rec.expired = True
                out.append(tid)
                self.emit(t, "TASK_EXPIRED", {"task": tid})
        return out


class SimEngine:
    """Runs one simulation.

    Args:
        world: Freshly built world (``t = 0``).
        allocator: Task allocator, or the registered name of one.
        model: Energy model.
        validate_plans: Check every new plan with ``validate_plan`` (violations are logged
            and counted).
        recorder: Recorder (a default one is made from the config).
    """

    def __init__(
        self,
        world: World,
        allocator: TaskAllocator | str,
        model: EnergyModel,
        validate_plans: bool = False,
        recorder: Recorder | None = None,
    ) -> None:
        cfg = world.cfg
        self.world = world
        self.cfg: Config = cfg
        self.model = model
        self.validate_plans = validate_plans
        self.rec = recorder or Recorder(
            collision_m=cfg.agents.collision_distance_m,
            separation_m=cfg.routing.min_separation_m,
            tick_log_every_s=cfg.logging.tick_log_every_s,
        )
        self.dt = cfg.sim.dt_s
        self.events = world.make_event_engine()

        self.grid = VoxelGrid.build(
            world.map,
            world.hazards,
            world.wind,
            cfg.routing,
            cfg.world.altitude_bands_m,
            lookahead_s=cfg.routing.nfz_lookahead_s,
        )
        self._grid_t = 0.0
        self._wind_t = 0.0
        self._nfz_state = self._active_nfzs()
        planner = make_planner(cfg.routing.planner, self.grid, model, cfg.routing)
        self.oracle = CostOracle(
            planner, model, {u.id: u.spec for u in world.uavs.values()}, cfg.cost
        )
        self.scheduler = StationScheduler(list(world.stations.values()))
        self.energy = EnergyManager.from_config(
            cfg.energy, model, self.scheduler, self.grid.wind_fn(), self.oracle.as_leg_cost("fast")
        )
        self.stations = StationRuntime(list(world.stations.values()))
        index = {uid: i for i, uid in enumerate(sorted(world.uavs))}
        self.navigator = Navigator(planner, index, cfg.agents.pad_spacing_m)
        self.allocator: TaskAllocator = (
            allocator
            if isinstance(allocator, TaskAllocator)
            else make_allocator(allocator, AllocationContext(cfg, self.navigator))
        )
        self._allocators: dict[str, TaskAllocator] = {cfg.allocation.algorithm: self.allocator}
        self.coord = make_coordination(cfg.coordination.mode, cfg)
        self._groups: list[PlanningGroup] = []
        self._kind: dict[str, str] = {}
        self._mode_switches = 0
        self._merges = 0
        self._plan_source: dict[str, str] = {}
        self._relay_t = -math.inf
        self._relay_next = 1
        self._implicit_relays = 0
        self._group_allocs = {"gcs": 0, "isolated": 0}
        self._group_lat = {"gcs": 0.0, "isolated": 0.0}
        self._cbba_meta: list[Mapping[str, Any]] = []
        self.ledger = TaskLedger()
        self.tasks = TaskBook(world, self.ledger, self._emit)
        self.replanner = ReplanningManager(cfg.replanning)
        self._last_dispatch: dict[str, float] = {}
        self._round_kind = ""
        self.actx = AgentContext(
            cfg=cfg,
            model=model,
            wind=world.wind.wind_at,
            tasks=self.tasks,
            stations=self.stations,
            navigator=self.navigator,
            emit=self._emit,
            usable_fraction=cfg.energy.usable_fraction,
            no_takeoff=lambda p: self.world.hazards.is_blocked(p, cfg.routing.hazard_buffer_m),
        )
        self.rctx = ReflexContext(
            cfg,
            self.navigator,
            self.oracle,
            self.energy,
            self.stations,
            world.hazards,
            self._emit,
            self._station_ok,
        )
        bases = {uid: base for uid, _, base in fleet_uav_ids(cfg)}
        for uid, u in world.uavs.items():
            u.pos = self.navigator.pad(uid, world.stations[bases[uid]])
        self.agents: dict[str, UAVAgent] = {
            uid: UAVAgent(world.uavs[uid], self.actx) for uid in sorted(world.uavs)
        }
        self._order = agents_by_id(self.agents)
        self._last_reflex = -math.inf
        self._departures: dict[str, tuple[int, int]] = {}
        self._failed: set[str] = set()
        self._allocations = 0
        self._dispatches = 0
        self._invalid_plans = 0
        self._confirm_spawned = 0
        self._repairs = 0
        self._wall_s = 0.0
        self._was_idle = {a.id: a.idle for a in self._order}
        self._last_connected: frozenset[str] = frozenset()
        # Operator-grounded UAVs (US-05, ADR 0022): kept out of planning until released.
        self.grounded: set[str] = set()
        for task in world.visible_tasks().values():
            self.ledger.observe(task)

    # --- run --------------------------------------------------------------------------

    def run(self, until_s: float | None = None) -> None:
        """Run to ``until_s`` (default: ``sim.duration_s``)."""
        end = self.cfg.sim.duration_s if until_s is None else until_s
        t0 = time.perf_counter()
        while self.world.t < end - 1e-9:
            self.tick()
        self._wall_s += time.perf_counter() - t0

    def tick(self) -> None:
        """One simulation step."""
        w = self.world
        t = w.t
        for e in self.events.pop_events(t):
            w.apply(e)
            self._on_event(e, t)
        for task in w.visible_tasks().values():
            if task.id not in self.ledger.records:
                self.ledger.observe(task)
                self._note_task(task)
        self._sync_stations(t)
        for tid in self.tasks.expire(t):
            self._drop_task_work(tid, t, "expired")
        self._refresh_grid(t)
        connected = self._connected()
        self._last_connected = connected
        grouped = self._update_groups(t)
        for a in self._order:
            lost_link(a, a.id in grouped, self.rctx, t)
        if t - self._last_reflex >= self.cfg.agents.reflex_period_s - 1e-9:
            self._last_reflex = t
            for a in self._order:
                if emergency_return(a, self.rctx, t) or escape_hazard(a, self.rctx, t):
                    self.replanner.signals.available = True
            self._reserve_checks(t)
        avoid_collisions(self._order, self.rctx, t)
        self._step_start_checks(t)
        self._plan_relays(t)
        self._replan(t)

        starts = {a.id: a.uav.pos for a in self._order}
        for a in self._order:
            a.step_dt(t, self.dt)
        self._sensors(t)
        self.stations.step(t + self.dt)
        w.step()
        self._record(starts)
        for a in self._order:
            if a.idle and not self._was_idle[a.id]:
                self.replanner.signals.available = True
            self._was_idle[a.id] = a.idle

    # --- events -----------------------------------------------------------------------

    def _emit(self, t: float, kind: str, payload: dict[str, Any]) -> None:
        self.rec.event(t, kind, payload)

    def _on_event(self, e: Event, t: float) -> None:
        self.rec.event(t, f"EVENT_{e.type}", {"payload": _jsonable(e.payload)})
        et = e.type
        if et == EventType.UAV_FAILURE:
            uid = str(e.payload["uav"])
            agent = self.agents[uid]
            if uid not in self._failed and not agent.stats.depleted:
                self._failed.add(uid)
                held = plan_task_ids(agent.plan, agent.step_idx)
                agent.fail(t, str(e.payload.get("cause", "failure")))
                sig = self.replanner.signals
                sig.critical = True
                sig.stake.update(held)
                sig.reasons.add(str(et))
        elif et == EventType.TASK_CANCEL:
            tid = str(e.payload["task"])
            rec = self.ledger.records.get(tid)
            if rec is not None:
                rec.cancelled = True
            self._drop_task_work(tid, t, "cancelled")
        elif et == EventType.PRIORITY_CHANGE:
            task = self.world.tasks.get(str(e.payload["task"]))
            if task is not None:
                self._note_task(task)
        elif et in (EventType.HAZARD_ADD, EventType.HAZARD_UPDATE, EventType.HAZARD_REMOVE):
            self._refresh_grid(t, hazards=True)
            if et != EventType.HAZARD_REMOVE:
                self._note_hazard(t, str(et))
        elif et == EventType.WIND_CHANGE:
            self._refresh_grid(t, wind=True)

    def _drop_task_work(self, task_id: str, t: float, reason: str) -> None:
        """Stop any agent whose current step works on (or flies to) ``task_id``."""
        for a in self._order:
            if a.alive and a.current_task_id() == task_id:
                a.abort_plan(t, reason)
                self.replanner.signals.available = True

    def _station_ok(self, station_id: str, hc: "HazardCheck | None" = None) -> bool:
        """False while a hazard covers the station: the station point within the planning
        buffer, or any of its pads inside the route check (ADR 0016). The route check
        aborts any route that ends there, so planning to it would loop."""
        st = self.world.stations[station_id]
        if self.world.hazards.is_blocked(st.pos, self.cfg.routing.hazard_buffer_m):
            return False
        hc = hc or self._hazard_check()
        return not any(hc.point(p) for p in self.navigator.pads(st))

    def _picks_up_at(self, step: PlanStep, station_id: str) -> bool:
        """``step`` loads a delivery whose pickup is ``station_id``."""
        if step.kind != "PICKUP" or not step.target_id:
            return False
        task = self.world.tasks.get(step.target_id)
        return task is not None and task.pickup_station == station_id

    def _sync_stations(self, t: float) -> None:
        """Copy station changes to the runtime and the planning scheduler.

        For planning, a station counts as offline while a hazard covers it.
        """
        hc = self._hazard_check()
        for sid, st in self.world.stations.items():
            planned = self.scheduler.station(sid)
            usable = st.online and self._station_ok(sid, hc)
            moved = planned.pos != st.pos
            # The outage itself evicts the UAVs on its pads, even if a hazard had already
            # taken the station out of planning (ADR 0021).
            evicted = self.stations.sync(st)
            changed = planned.online != usable or moved or bool(evicted)
            if not changed:
                continue
            if planned.online != usable:
                self.scheduler.set_online(sid, usable, t)
            if moved and planned.mobile:
                self.scheduler.move(sid, st.pos)
            self._emit(
                t,
                "STATION_STATE",
                {"station": sid, "online": st.online, "usable": usable, "pos": list(st.pos)},
            )
            sig = self.replanner.signals
            sig.critical = True
            sig.reasons.add("STATION_MOVE" if moved else "STATION_STATE")
            self._rebook(t)
            if usable and not moved:
                continue
            for a in self._order:
                if not a.alive or a.plan is None:
                    continue
                if a.station_id == sid and a.phase != "travel":
                    if not moved:  # landed at an offline station: replan or wait there
                        sig.affected.add(a.id)
                        continue
                    # The truck leaves: it stops charging and sends its UAVs off with the
                    # charge they have (ADR 0019).
                    self._emit(t, "STATION_EVICT", {"uav": a.id, "station": sid})
                    sig.stake.update(plan_task_ids(a.plan, a.step_idx))
                    a.abort_plan(t, "station_moved")
                    continue
                steps = a.plan.steps[a.step_idx :]
                if any(s.kind in ("CHARGE", "SWAP") and s.target_id == sid for s in steps) or (
                    moved and any(self._picks_up_at(s, sid) for s in steps)
                ):
                    was_rtb = a.rtb
                    sig.stake.update(plan_task_ids(a.plan, a.step_idx))
                    a.abort_plan(t, "station_changed")
                    if was_rtb:
                        return_to_station(a, self.rctx, t, "emergency")

    # --- grid -------------------------------------------------------------------------

    def _active_nfzs(self) -> tuple[str, ...]:
        h = self.world.hazards
        return tuple(sorted(n.id for n in h.nfzs.values() if n.active(h.t)))

    def _refresh_grid(self, t: float, hazards: bool = False, wind: bool = False) -> None:
        nfz = self._active_nfzs()
        hz_due = (
            hazards or nfz != self._nfz_state or t - self._grid_t >= self.cfg.sim.grid_refresh_s
        )
        wind_due = wind or (
            t - self._wind_t >= self.cfg.sim.wind_refresh_s
            and self.world.wind.epoch != self.grid.wind_epoch
        )
        if not (hz_due or wind_due):
            return
        g = self.grid
        if wind_due:
            g = g.with_wind(self.world.wind)
            self._wind_t = t
        if hz_due:
            self._grid_t = t
            self._nfz_state = nfz
            if hazard_key(self.world.hazards, g.lookahead_s) != g.hazard_key:
                g = g.with_hazards(self.world.hazards)
        if g is self.grid:
            return
        self.grid = g
        self.oracle.set_grid(g)
        self.energy.wind = g.wind_fn()
        self._validate_routes(t)

    def _hazard_check(self, horizon_s: float | None = None) -> "HazardCheck":
        """Route check against hazards as they may be at the next refresh (or after
        ``horizon_s``; 0 checks the live hazards plus the buffer)."""
        h = self.world.hazards
        buf = self.cfg.routing.hazard_buffer_m * self.cfg.agents.route_check_buffer_frac
        hor = self.cfg.sim.grid_refresh_s if horizon_s is None else horizon_s
        return HazardCheck(h, buf, hor, self.world.wind.wind_at)

    def _validate_routes(self, t: float) -> None:
        """Repair remaining routes that cross a hazard before the next refresh.

        Each fire is grown by ``route_check_buffer_frac * hazard_buffer_m``, plus the
        distance it can spread (growth plus wind drift) in one ``grid_refresh_s``.
        """
        hc = self._hazard_check()
        if hc.empty:
            return
        for a in self._order:
            if not a.alive or a.step is None or (not a.airborne and not a.route):
                continue
            pos = a.uav.pos
            if a.step.target_id == "LAND" and all(
                abs(q.x - pos.x) < 1e-6 and abs(q.y - pos.y) < 1e-6 for q in a.route
            ):
                continue  # a straight-down landing: the last resort, never aborted
            pts = [pos, *a.route]
            blocked = [i for i in range(len(pts) - 1) if hc.segment(pts[i], pts[i + 1])]
            here_bad = a.airborne and hc.point(a.uav.pos)
            if not blocked and not here_bad:
                continue
            self._repair(a, pts, hc, t)

    def _rebook(self, t: float) -> None:
        """Book every live plan's remaining stops again, in order of their planned start
        (ADR 0010). A station change cancels bookings while the plans still predict their
        stops; booking in planned order puts each back where it was."""
        sched = self.scheduler
        stops: list[tuple[float, str, PlanStep]] = []
        for a in self._order:
            sched.cancel_uav(a.id, t)
            if not a.alive or a.plan is None:
                continue
            bm = self.energy.battery(a.spec)
            for s in a.plan.steps[a.step_idx :]:
                iv = sched.stop_interval(s, bm)
                if iv is not None:
                    stops.append((iv[1], a.id, s))
        for _, uid, s in sorted(stops, key=lambda x: (x[0], x[1])):
            sched.book_step(uid, s, self.energy.battery(self.agents[uid].spec), t)

    def _step_start_checks(self, t: float) -> None:
        """Check each step's route against the hazards once, when the step starts (ADR
        0010). The periodic check at grid refreshes sees only the step being flown, so a
        later step planned before a fire appeared (or reached a station where the UAV was
        charging) would otherwise start on stale waypoints.

        - Reflex plans (returns, landings, escapes) are left alone: they pick their own
          hazard-aware targets.
        - A UAV on (or just above) a pad inside a hazard stays down: the plan is aborted
          and it lands back (taking off would fly through the hazard). No replan is
          triggered for this, so it cannot loop every tick.
        - An airborne UAV inside a live hazard (plus the check buffer) is left to the
          periodic check and the escape reflex: its route is the way out.
        - An airborne UAV outside the live hazards but inside the spread margin (e.g. just
          lifted off a pad next to a fire) has its route checked against the live hazards
          (ADR 0012). Skipping it let a route through the fire go unchecked.
        - Otherwise a blocked route is repaired; if that fails the plan is aborted.
        """
        hc: HazardCheck | None = None
        buf = self.cfg.routing.hazard_buffer_m
        for a in self._order:
            s = a.step
            if not a.alive or not a.route or s is None:
                continue
            key = (id(a.plan), a.step_idx)
            if self._departures.get(a.id) == key:
                continue
            self._departures[a.id] = key
            if a.rtb or s.target_id in _REFLEX_TARGETS:
                continue
            pos = a.uav.pos
            if pos.z <= LAND_BACK_MAX_ALT_M and self.world.hazards.is_blocked(pos, buf):
                self._emit(t, "ROUTE_ABORT", {"uav": a.id, "step": s.kind, "stay": True})
                a.abort_plan(t, "hazard")
                land_back(a, self.rctx, t)
                continue
            if hc is None:
                hc = self._hazard_check()
                if hc.empty:
                    return
            chk = hc
            if a.airborne and hc.point(pos):
                chk = self._hazard_check(horizon_s=0.0)
                if chk.point(pos):
                    continue
            pts = [pos, *a.route]
            if any(chk.segment(pts[i], pts[i + 1]) for i in range(len(pts) - 1)):
                self._repair(a, pts, chk, t)

    def _abort_route(self, a: UAVAgent, step_kind: str, t: float) -> None:
        """Abort a blocked route; a UAV that has just lifted off lands back."""
        self._emit(t, "ROUTE_ABORT", {"uav": a.id, "step": step_kind})
        a.abort_plan(t, "hazard")
        land_back(a, self.rctx, t)
        self.replanner.signals.available = True

    def _repair(self, a: UAVAgent, pts: list[Vec3], hc: "HazardCheck", t: float) -> None:
        self._repairs += 1
        s = a.step
        assert s is not None
        sweeping = a.action is not None and a.action.airspeed is not None
        a.absorb_offset()
        if not sweeping:
            goal = pts[-1] if len(pts) > 1 else None
            if goal is None or hc.point(goal):
                self._abort_route(a, s.kind, t)
                return
            path = self.navigator.repair(a.id, a.uav.pos, goal, a.spec, t, a.uav.payload_kg)
            if path is None:
                self._abort_route(a, s.kind, t)
                return
            a.replace_route(list(path.waypoints[1:]))
            self._emit(t, "ROUTE_REPAIR", {"uav": a.id, "step": s.kind})
            return
        keep = [p for p in pts[1:] if not hc.point(p)]
        new: list[Vec3] = []
        cur = a.uav.pos
        for p in keep:
            if hc.segment(cur, p):
                path = self.navigator.repair(a.id, cur, p, a.spec, t, a.uav.payload_kg)
                if path is None:
                    continue
                new.extend(path.waypoints[1:])
            else:
                new.append(p)
            cur = p
        a.replace_route(new)
        self._emit(t, "ROUTE_REPAIR", {"uav": a.id, "step": s.kind, "sweep": True})

    # --- planning ---------------------------------------------------------------------

    def _connected(self) -> frozenset[str]:
        g = self.world.comm_graph
        out: set[str] = set()
        for comp in nx.connected_components(g):
            if any(g.nodes[n].get("kind") == "station" for n in comp):
                out.update(n for n in comp if g.nodes[n].get("kind") == "uav")
        return frozenset(out)

    def current_plan(self) -> Plan:
        """The plans the agents are executing, as one fleet plan."""
        return Plan(
            created_at=self.world.t,
            algorithm="executing",
            uav_plans={a.id: a.plan for a in self._order if a.plan is not None},
            unassigned_task_ids=frozenset(),
            objective_value=0.0,
        )

    def _dark(self, p: Vec3) -> bool:
        return self.world.comm.in_blackout(p.x, p.y, p.z, self.world.t)

    def _update_groups(self, t: float) -> frozenset[str]:
        """Recompute the planning groups; return every UAV in one.

        Outside centralized mode, a UAV moving between the GCS group and an isolated group
        is a mode switch: it is counted and triggers a replan.
        """
        w = self.world
        pos = {a.id: a.uav.pos for a in self._order if a.alive}
        self._groups = self.coord.groups(w.comm_graph, w.visible_tasks(), self._dark, pos)
        kind: dict[str, str] = {}
        for g in self._groups:
            for uid in g.uav_ids:
                kind[uid] = "gcs" if g.gcs else "isolated"
        if self.coord.name != "centralized":
            moved = sorted(
                uid for uid in kind if uid in self._kind and self._kind[uid] != kind[uid]
            )
            if moved:
                self._mode_switches += 1
                self.replanner.signals.mode_switch = True
                self._emit(t, "MODE_SWITCH", {"uavs": moved})
                back = [u for u in moved if kind[u] == "gcs"]
                if back and self.coord.name == "hybrid":
                    self._merge(t, back, kind)
        self._kind = kind
        return frozenset(kind)

    @staticmethod
    def _reflex_plan(a: UAVAgent) -> bool:
        """The agent is flying a safety reflex (RTB, LAND or ESCAPE)."""
        if a.rtb:
            return True
        return a.plan is not None and any(s.target_id in _REFLEX_TARGETS for s in a.plan.steps)

    def _view(self, a: UAVAgent) -> AgentView:
        s = a.step
        working = None
        tid = a.current_task_id()
        if s is not None and s.kind in ("DO_TASK", "PICKUP", "DROP") and tid is not None:
            task = self.world.tasks.get(tid)
            if (
                task is not None
                and task.status == TaskStatus.IN_PROGRESS
                and self.tasks.owner.get(tid) == a.id
            ):
                working = tid
        charging = s is not None and s.kind in ("CHARGE", "SWAP") and a.station_id is not None
        return AgentView(a.id, a.plan, a.step_idx, working, charging)

    def _merge(self, t: float, back: list[str], kind: Mapping[str, str]) -> None:
        """UAVs rejoined the GCS group: keep work under way, release the rest (D8)."""
        # Only plans an isolated group made are merged: a plan the GCS dispatched stays,
        # and a reflex plan (emergency return, landing, hazard escape) is never touched.
        rejoin = [
            self._view(self.agents[u])
            for u in back
            if self.agents[u].alive
            and self._plan_source.get(u) == "isolated"
            and not self._reflex_plan(self.agents[u])
        ]
        others = [
            self._view(a)
            for a in self._order
            if a.alive and a.id not in back and kind.get(a.id) == "gcs"
        ]
        d = merge_plans(rejoin, others)
        for uid in sorted(d.truncate | d.abort):
            a = self.agents[uid]
            action = "truncate" if uid in d.truncate else "abort"
            if action == "truncate":
                a.truncate_after(d.keep_through[uid], t, "merge")
            else:
                a.abort_plan(t, "merge")
            self._merges += 1
            self._emit(
                t,
                "PLAN_MERGE",
                {"uav": uid, "action": action, "released": sorted(d.release.get(uid, ()))},
            )
        for tid, win in sorted(d.contested.items()):
            self._emit(t, "TASK_CONTESTED", {"task": tid, "keeps": win})
        if d.truncate or d.abort:
            self._rebook(t)

    def _plan_relays(self, t: float) -> None:
        """Add implicit RELAY tasks for predicted disconnections (PRD 10.8), at most every
        ``coordination.relay_period_s``. The GCS plans them, so not in decentralized mode."""
        co = self.cfg.coordination
        if not co.relay_planning or self.coord.name == "decentralized":
            return
        if t - self._relay_t < co.relay_period_s - 1e-9:
            return
        self._relay_t = t
        w = self.world
        live = [a for a in self._order if a.alive]
        uavs = {a.id: a.uav for a in live}
        plans = {
            a.id: UAVPlan(a.id, a.plan.steps[a.step_idx :]) for a in live if a.plan is not None
        }
        buf = self.cfg.routing.hazard_buffer_m

        def free(p: Vec3) -> bool:
            return not w.map.is_occupied(p) and not w.hazards.is_blocked(p, buf)

        legs = self.energy.for_planning().with_leg_cost(HazardAwareLegs(self.oracle))

        def travel_s(u: UAVState, p: Vec3) -> float:
            leg = legs.leg_cost(u.spec, u.payload_kg, u.pos, p, t)
            return leg.time_s if leg.feasible else math.inf

        stations = list(w.stations.values())
        new = plan_relays(
            t, uavs, plans, w.comm, stations, self.cfg, w.tasks, self._relay_next, free, travel_s
        )
        for task in new:
            w.add_task(task)
            self.ledger.observe(task, implicit=True)
            self._implicit_relays += 1
            self._emit(
                t,
                "RELAY_PLANNED",
                {
                    "task": task.id,
                    "pos": list(task.location),
                    "window": list(task.time_window or ()),
                },
            )
        if new:
            self._relay_next += len(new)
            for task in new:
                self._note_task(task)

    def _allocator_for(self, name: str) -> TaskAllocator:
        alloc = self._allocators.get(name)
        if alloc is None:
            alloc = make_allocator(name, AllocationContext(self.cfg, self.navigator))
            self._allocators[name] = alloc
        return alloc

    # --- replanning (PRD 9.8, 10.9; ADR 0020) ------------------------------------------

    def _note_task(self, task: Task) -> None:
        """A task appeared or changed priority: urgent tasks replan now, others batch."""
        if not self.tasks.is_open(task.id):
            return
        sig = self.replanner.signals
        if task.priority >= self.cfg.replanning.urgent_priority:
            sig.urgent.add(task.id)
            sig.reasons.add("TASK_URGENT")
        else:
            sig.low = True
            sig.new_low.add(task.id)

    def _note_hazard(self, t: float, reason: str) -> None:
        """A hazard appeared or changed: a critical event if it touches a planned path."""
        hc = self._hazard_check()
        if hc.empty:
            return
        sig = self.replanner.signals
        for a in self._order:
            if not a.alive or a.plan is None or self._reflex_plan(a):
                continue
            pts = [a.uav.pos, *a.route]
            for st in a.plan.steps[a.step_idx + 1 :]:
                pts.extend(st.waypoints)
            if any(hc.segment(pts[i], pts[i + 1]) for i in range(len(pts) - 1)):
                sig.critical = True
                sig.affected.add(a.id)
                sig.stake.update(plan_task_ids(a.plan, a.step_idx))
                sig.reasons.add(reason)

    def _replan(self, t: float) -> None:
        """Collect the per-UAV signals and let the manager run a cycle."""
        sig = self.replanner.signals
        for a in self._order:
            if a.take_deviation():
                sig.repair.add(a.id)
                sig.reasons.add("DEVIATION")
        sig.low = sig.low or any(
            k.status == TaskStatus.PENDING for k in self.world.visible_tasks().values()
        )
        rec = self.replanner.step(t, self)
        if rec is None:
            return
        self.rec.latency(rec.latency_s)
        self._emit(
            t,
            "REPLAN",
            {
                "kind": rec.kind,
                "escalated": rec.escalated,
                "busy": rec.busy,
                "moved": rec.moved,
                "assigned": rec.assigned,
                "reasons": list(rec.reasons),
            },
        )

    def ground(self, uav_id: str) -> bool:
        """Operator ground/recall (US-05): drop the UAV's plan, fly it to a station and
        keep it out of planning until ``release``. Its tasks are replanned at once.
        False if the UAV is failed or already grounded."""
        a = self.agents[uav_id]
        if not a.alive or uav_id in self.grounded:
            return False
        t = self.world.t
        self.grounded.add(uav_id)
        sig = self.replanner.signals
        sig.critical = True
        sig.reasons.add("OPERATOR_GROUND")
        if a.plan is not None:
            sig.stake.update(plan_task_ids(a.plan, a.step_idx))
        self._emit(t, "UAV_GROUNDED", {"uav": uav_id})
        if a.airborne:
            return_to_station(a, self.rctx, t, "operator")
        elif a.plan is not None:
            a.abort_plan(t, "operator")
        return True

    def release(self, uav_id: str) -> None:
        """Give a grounded UAV back to the planner."""
        if uav_id in self.grounded:
            self.grounded.discard(uav_id)
            self._emit(self.world.t, "UAV_RELEASED", {"uav": uav_id})
            self.replanner.signals.available = True

    def replannable(self, t: float) -> frozenset[str]:
        """Busy UAVs whose plans may be replaced now (``stability``)."""
        grouped = {u for g in self._groups for u in g.uav_ids}
        out = set()
        for a in self._order:
            if a.plan is None or a.interruptible() or a.id not in grouped:
                continue
            if a.id in self.grounded:
                continue
            s = a.step
            down = (
                s is not None
                and s.kind in ("CHARGE", "SWAP")
                and s.target_id in self.world.stations
                and not self.world.stations[s.target_id].online
            )
            if frozen(a, self._task_status, self._reflex_plan(a), down):
                continue
            if down or dwell_ok(a.id, t, self._last_dispatch, self.cfg.replanning.min_dwell_s):
                out.add(a.id)
        return frozenset(out)

    def _task_status(self, task_id: str) -> TaskStatus | None:
        task = self.world.tasks.get(task_id)
        return None if task is None else task.status

    def nearest_capable(
        self, task_ids: Collection[str], k: int, among: frozenset[str]
    ) -> frozenset[str]:
        """Up to ``k`` nearest capable UAVs of ``among`` for each task."""
        out: set[str] = set()
        for tid in sorted(task_ids):
            task = self.world.tasks.get(tid)
            if task is None or k <= 0:
                continue
            cands = sorted(
                (dist3(a.uav.pos, task.location), a.id)
                for a in self._order
                if a.id in among and capable(a.spec, task)
            )
            out.update(uid for _, uid in cands[:k])
        return frozenset(out)

    def held_tasks(self, uav_ids: Collection[str]) -> frozenset[str]:
        """Open tasks in the remaining plans of ``uav_ids``."""
        out: set[str] = set()
        for uid in uav_ids:
            a = self.agents[uid]
            out.update(j for j in plan_task_ids(a.plan, a.step_idx) if self.tasks.is_open(j))
        return frozenset(out)

    def owners(self) -> dict[str, str]:
        """Task -> UAV for every open, assigned task whose UAV is alive."""
        return {
            tid: uid
            for tid, uid in self.tasks.owner.items()
            if self.agents[uid].alive and self.tasks.is_open(tid)
        }

    def task_weight(self, task_id: str) -> float:
        """Priority weight of an open task (0 once closed)."""
        task = self.world.tasks.get(task_id)
        if task is None or not self.tasks.is_open(task_id):
            return 0.0
        return weight_of(task.priority, self.cfg.allocation.priority_weight_base)

    def run_round(self, t: float, busy: frozenset[str], kind: str) -> bool:
        """One allocation per planning group (ADR 0013 D5). The ``busy`` UAVs' remaining
        plans are offered to the allocator (ADR 0020): in the snapshot their unstarted
        tasks are ``PENDING`` and the UAVs are available. False if no UAV could be
        planned."""
        progress = {a.id: a.progress for a in self._order}
        # Re-partition the tasks: implicit relays planned and tasks released by a merge
        # since ``_update_groups`` must be in this round, not wait for the next one.
        pos = {a.id: a.uav.pos for a in self._order if a.alive}
        w = self.world
        self._groups = self.coord.groups(w.comm_graph, w.visible_tasks(), self._dark, pos)
        excluded = self.grounded | {a.id for a in self._order if a.takeoff_blocked()}
        ready = ({a.id for a in self._order if a.interruptible()} | busy) - excluded
        groups = [g for g in self._groups if ready & g.uav_ids]
        if not groups:
            return False
        self._allocations += 1
        self._round_kind = kind
        for g in groups:
            mine = (busy & g.uav_ids) - excluded
            released: set[str] = set()
            for uid in mine:
                a = self.agents[uid]
                released.update(plan_task_ids(a.plan, a.step_idx))
            ids = g.task_ids if g.task_ids is None else g.task_ids | released
            snap = self.world.snapshot(
                progress,
                planning_group=g.uav_ids - excluded,
                task_ids=ids,
                replan_busy=mine,
            )
            for tid in released:
                task = snap.tasks.get(tid)
                if task is not None and task.status == TaskStatus.ASSIGNED:
                    task.status = TaskStatus.PENDING
            if self.cfg.coordination.relay_role:
                snap = _relay_role_view(snap)
            self._allocate_group(t, g, snap, mine)
        return True

    def _allocate_group(
        self, t: float, g: PlanningGroup, snap: WorldSnapshot, busy: frozenset[str]
    ) -> float:
        """Allocate and dispatch one group's plan; return the allocation's wall time.

        A ``busy`` UAV the allocator gave no new plan keeps its plan unless another UAV
        took one of its tasks: then its plan is aborted (it becomes available).
        """
        prev = self.current_plan()
        t0 = time.perf_counter()
        plan = self._allocator_for(g.algorithm).allocate(snap, prev, self.oracle, self.energy)
        lat = time.perf_counter() - t0
        kind = "gcs" if g.gcs else "isolated"
        self._group_allocs[kind] += 1
        self._group_lat[kind] = max(self._group_lat[kind], lat)
        if "cbba_rounds" in plan.meta:
            self._cbba_meta.append(plan.meta)
        changed = [
            uid for uid, up in sorted(plan.uav_plans.items()) if up is not prev.uav_plans.get(uid)
        ]
        taken = {tid for uid in changed for tid in plan_task_ids(plan.uav_plans[uid])}
        stale = sorted(
            uid
            for uid in busy - set(changed)
            if (a := self.agents[uid]).plan is not None
            and taken & set(plan_task_ids(a.plan, a.step_idx))
        )
        if stale:
            plan = dataclasses.replace(
                plan, uav_plans={k: v for k, v in plan.uav_plans.items() if k not in stale}
            )
            for uid in stale:
                self._emit(t, "PLAN_DROPPED", {"uav": uid, "reason": "tasks_reassigned"})
                self.agents[uid].abort_plan(t, "reassigned")
        if self.validate_plans and changed:
            for v in validate_plan(
                plan, snap, self.energy, only=changed, hazards=self.world.hazards
            ):
                self._invalid_plans += 1
                self._emit(
                    t,
                    "PLAN_INVALID",
                    {"uav": v.uav_id, "step": v.step, "rule": v.rule, "detail": v.detail},
                )
        cov = plan.meta.get("coverage_fraction", {})
        for tid, frac in cov.items():
            task = self.world.tasks.get(tid)
            if task is not None:
                self.ledger.observe(task).coverage_plan = float(frac)
        self.rec.plan(
            {
                "t": t,
                "type": "allocation",
                "algorithm": plan.algorithm,
                "replanned": changed,
                "unassigned": sorted(plan.unassigned_task_ids),
                "objective_value": plan.objective_value,
                "mode": self.coord.name,
                "group": sorted(g.uav_ids),
                "gcs": g.gcs,
            }
        )
        for uid in changed:
            a = self.agents[uid]
            if not a.alive or uid not in g.uav_ids:
                continue
            up = plan.uav_plans[uid]
            self._dispatch(a, up, t, plan.algorithm)
            self._plan_source[uid] = kind
        return lat

    def _dispatch(self, a: UAVAgent, up: UAVPlan, t: float, algorithm: str) -> None:
        a.dispatch(up, t)
        self._last_dispatch[a.id] = t
        # Commit the plan's charge and swap stops to the planning reservation table
        # (PRD 10.4); queue-aware planning reads it, the other policies ignore it.
        self.scheduler.book_plan(a.id, up.steps, self.energy.battery(a.spec), t)
        for tid in plan_task_ids(up):
            if self.tasks.is_open(tid):
                self.tasks.assign(tid, a.id)
        self._dispatches += 1
        if self.cfg.logging.save_plans:
            self.rec.plan(plan_record(t, algorithm, up, "allocation"))

    # --- sensing, safety checks, recording ----------------------------------------------

    def _sensors(self, t: float) -> None:
        w = self.world
        every = self.cfg.agents.sar_scan_interval_s
        for a in self._order:
            if a.sar_task() is None or t + self.dt - a.last_scan_t < every - 1e-9:
                continue
            a.last_scan_t = t + self.dt
            for zone in w.collapsed:
                task = w.sensors.scan(a.uav, zone, t + self.dt, w.sensor_rng)
                if task is None or task.id in w.tasks:
                    continue
                w.add_task(task)
                self.ledger.observe(task)
                self._confirm_spawned += 1
                self._note_task(task)
                self._emit(
                    t + self.dt, "TASK_SPAWNED", {"task": task.id, "uav": a.id, "zone": zone.id}
                )

    def _reserve_checks(self, t: float) -> None:
        for a in self._order:
            if not a.alive or not a.airborne:
                self.rec.reserve_state(t, a.id, False)
                continue
            if a.rtb or a.heading_to_charge():
                self.rec.reserve_state(t, a.id, False)
                continue
            u = a.uav
            need = self.energy.min_soc_wh(u.spec, u.payload_kg, u.pos, t)
            self.rec.reserve_state(t, a.id, u.soc_wh < need - 1e-9)

    def _record(self, starts: Mapping[str, Vec3]) -> None:
        w = self.world
        t = w.t
        connected = self._connected()
        samples = [
            TickSample(
                a.id,
                a.uav.pos,
                a.uav.vel,
                a.uav.soc_wh,
                a.uav.mode,
                a.current_task_id(),
                a.uav.payload_kg,
                a.id in connected,
                a.energy_step_wh,
                a.alive,
                a.airborne,
            )
            for a in self._order
        ]
        st = [
            StationSample(
                sid,
                self.stations.station(sid).online,
                self.stations.occupancy(sid),
                self.stations.queue_length(sid),
                self.stations.spare_packs(sid),
            )
            for sid in self.stations.station_ids()
        ]
        bad = [
            a.id for a in self._order if a.alive and a.airborne and w.hazards.is_blocked(a.uav.pos)
        ]
        for uid in bad:
            self._emit(t, "HAZARD_INCURSION", {"uav": uid, "pos": list(self.agents[uid].uav.pos)})
        self.rec.record_tick(t, self.dt, starts, samples, st, bad, pwc_now(self.ledger))

    # --- summary ----------------------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        """KPIs (PRD 4.3), counts, per-UAV figures, series and timing."""
        tk = task_kpis(self.ledger)
        stats = {a.id: a.stats for a in self._order}
        energy = sum(s.energy_wh for s in stats.values())
        airborne = sum(s.airborne_s for s in stats.values())
        productive = sum(s.productive_s for s in stats.values())
        waits = [w for s in stats.values() for w in s.queue_waits_s]
        devs = [d for s in stats.values() for d in s.soc_dev_frac]
        conn = self.rec.connectivity()
        done = tk["tasks_completed"]
        kpis = {
            "pwc": tk["pwc"],
            "critical_response_time_s": tk["critical_response_time_s"],
            "deadline_satisfaction_rate": tk["deadline_satisfaction_rate"],
            "battery_depletion_events": sum(1 for s in stats.values() if s.depleted),
            "reserve_violations": self.rec.reserve_violations,
            "energy_per_task_wh": energy / done if done else None,
            "charging_queue_wait_min": (sum(waits) / len(waits) / 60.0) if waits else 0.0,
            "fleet_utilisation": productive / airborne if airborne > 0 else None,
            "survey_coverage": tk["survey_coverage"],
            "comm_connectivity": sum(conn.values()) / len(conn) if conn else None,
            "replanning_latency_s": latency_stats(self.rec.latencies_s),
        }
        counts = {
            "tasks_released": tk["tasks_released"],
            "tasks_completed": done,
            "tasks_expired": tk["tasks_expired"],
            "tasks_cancelled": tk["tasks_cancelled"],
            "task_releases": tk["task_releases"],
            "critical_released": tk["critical_released"],
            "critical_started": tk["critical_started"],
            "confirm_tasks_spawned": self._confirm_spawned,
            "collisions": self.rec.collisions,
            "separation_losses": self.rec.separation_losses,
            "min_separation_m": None
            if math.isinf(self.rec.min_separation_m)
            else self.rec.min_separation_m,
            "hazard_incursion_ticks": self.rec.incursion_ticks,
            "emergency_returns": sum(s.emergency_returns for s in stats.values()),
            "emergency_landings": sum(s.emergency_landings for s in stats.values()),
            "lost_link_returns": sum(s.lost_link_returns for s in stats.values()),
            "uav_failures": len(self._failed),
            "allocations": self._allocations,
            "plans_dispatched": self._dispatches,
            "invalid_plans": self._invalid_plans,
            "route_repairs": self._repairs,
            "repair_searches": self.navigator.repair_calls,
            "station_visits": len(waits),
            "energy_total_wh": energy,
            "airborne_s": airborne,
            "productive_s": productive,
            "by_type": tk["by_type"],
        }
        extra = {
            "sar_coverage": tk["sar_coverage"],
            "sim_vs_plan_soc_mad": (sum(devs) / len(devs)) if devs else None,
            "critical_response_times_s": tk["critical_response_times_s"],  # response CDF
        }
        per_uav = {
            a.id: {
                "cls": a.spec.cls,
                "energy_wh": stats[a.id].energy_wh,
                "airborne_s": stats[a.id].airborne_s,
                "productive_s": stats[a.id].productive_s,
                "final_soc_wh": a.battery.soc_wh,
                "reserve_floor_wh": reserve_floor_wh(a, self.energy),
                "final_mode": a.uav.mode,
                "connected_frac": conn.get(a.id),
                "emergency_returns": stats[a.id].emergency_returns,
                "depleted": stats[a.id].depleted,
            }
            for a in self._order
        }
        timing = {
            "wall_s": self._wall_s,
            "sim_s": self.world.t,
            # wall-clock maxima of one group's allocation (PRD 4.3 latency KPIs)
            "gcs_latency_max_s": self._group_lat["gcs"],
            "decentralized_latency_max_s": self._group_lat["isolated"],
        }
        coordination = {
            "mode": self.coord.name,
            "gcs_allocations": self._group_allocs["gcs"],
            "decentralized_allocations": self._group_allocs["isolated"],
            "mode_switches": self._mode_switches,
            "merges": self._merges,
            "implicit_relays": self._implicit_relays,
            "implicit_relays_completed": tk["implicit_relays_completed"],
            "duplicate_starts_blocked": self.tasks.duplicates,
        }
        return {
            "kpis": kpis,
            "coordination": coordination,
            "cbba": _cbba_summary(self._cbba_meta),
            "replanning": self.replanner.summary(),
            "kpi_extras": extra,
            "counts": counts,
            "per_uav": per_uav,
            "series": self.rec.series,
            "timing": timing,
        }


_REFLEX_TARGETS = frozenset({"LAND", "ESCAPE"})


def _relay_role_view(snap: WorldSnapshot) -> WorldSnapshot:
    """``snap`` with every relay-capable UAV planned as a relay only: its planning
    capabilities are cut to ``comm_relay`` (``coordination.relay_role``; the energy model
    does not read capabilities)."""
    relay = Capability.COMM_RELAY
    uavs = {
        uid: dataclasses.replace(
            u, spec=dataclasses.replace(u.spec, capabilities=frozenset({relay}))
        )
        if relay in u.spec.capabilities
        else u
        for uid, u in snap.uavs.items()
    }
    return dataclasses.replace(snap, uavs=MappingProxyType(uavs))


def _cbba_summary(metas: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Convergence and message metrics over every CBBA allocation of a run."""
    if not metas:
        return {"allocations": 0}
    rounds = [int(m["cbba_rounds"]) for m in metas]
    return {
        "allocations": len(metas),
        "rounds_mean": sum(rounds) / len(rounds),
        "rounds_max": max(rounds),
        "messages": sum(int(m["cbba_messages"]) for m in metas),
        "dropped": sum(int(m["cbba_dropped"]) for m in metas),
        "bytes": sum(int(m["cbba_bytes"]) for m in metas),
        "converged_frac": sum(1 for m in metas if m["cbba_converged"]) / len(metas),
        "resolutions": sum(int(m["cbba_resolutions"]) for m in metas),
        "station_conflicts": sum(int(m.get("cbba_station_conflicts", 0)) for m in metas),
        "sim_time_s_mean": sum(float(m["cbba_sim_time_s"]) for m in metas) / len(metas),
    }


class HazardCheck:
    """Fires (grown by a buffer and their spread over a horizon) and the NFZs in force at
    some time within the horizon (one switching on before the next check counts: ADR 0010).
    """

    def __init__(
        self,
        hazards: HazardManager,
        buffer_m: float,
        horizon_s: float,
        wind_at: Callable[[Vec3], Vec3],
    ) -> None:
        self.fires: list[tuple[float, float, float]] = []
        for f in hazards.fires.values():
            w = wind_at(Vec3(f.cx, f.cy, 0.0))
            spread = f.spread_m(horizon_s, math.hypot(w.x, w.y))
            self.fires.append((f.cx, f.cy, f.radius_m + buffer_m + spread))
        self.nfzs = [
            (buffer_polygon(n.footprint, buffer_m), n.z_min - buffer_m, n.z_max + buffer_m)
            for n in hazards.nfzs.values()
            if nfz_in_window(n, hazards.t, hazards.t + horizon_s)
        ]
        self.boxes = [(x - r, y - r, x + r, y + r) for x, y, r in self.fires] + [
            g.bounds for g, _, _ in self.nfzs
        ]

    @property
    def empty(self) -> bool:
        """True if there is nothing to check against."""
        return not self.boxes

    def point(self, p: Vec3) -> bool:
        """True if ``p`` is inside a grown fire or an active NFZ."""
        if any((p.x - x) ** 2 + (p.y - y) ** 2 <= r * r for x, y, r in self.fires):
            return True
        return any(z0 <= p.z <= z1 and point_in_polygon(p, g) for g, z0, z1 in self.nfzs)

    def segment(self, a: Vec3, b: Vec3) -> bool:
        """True if segment ``a -> b`` crosses a grown fire or an active NFZ."""
        x0, x1 = min(a.x, b.x), max(a.x, b.x)
        y0, y1 = min(a.y, b.y), max(a.y, b.y)
        if not any(x0 <= c and q <= x1 and y0 <= d and r <= y1 for q, r, c, d in self.boxes):
            return False
        for x, y, rad in self.fires:
            if _seg_point_dist2(a, b, x, y) <= rad * rad:
                return True
        return any(segment_intersects_prism(a, b, g, z0, z1) for g, z0, z1 in self.nfzs)


def _seg_point_dist2(a: Vec3, b: Vec3, x: float, y: float) -> float:
    """Squared horizontal distance from ``(x, y)`` to segment ``a -> b``."""
    dx, dy = b.x - a.x, b.y - a.y
    l2 = dx * dx + dy * dy
    s = 0.0 if l2 <= 0 else min(1.0, max(0.0, ((x - a.x) * dx + (y - a.y) * dy) / l2))
    px, py = a.x + s * dx - x, a.y + s * dy - y
    return px * px + py * py


def _jsonable(v: object) -> object:
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [_jsonable(x) for x in v]
    if isinstance(v, float | int | str | bool) or v is None:
        return v
    return str(v)
