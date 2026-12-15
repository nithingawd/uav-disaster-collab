"""UAV execution agent (PRD 9.9).

An agent follows its ``UAVPlan`` step by step and owns its UAV's physical state (the
``UAVState`` object in the world): position, velocity, SoC, payload and mode.

**Kinematics.** Waypoint segments are flown as straight 3D lines, the same lines the
planner checked against obstacles.
- Horizontal speed follows the wind triangle for the step's commanded airspeed (cruise,
  or the sweep speed of a survey). Changes are limited to ``agents.max_accel_mps2``, and
  the UAV brakes to a stop before a vertical segment or the end of a step.
- Vertical speed is limited to the class climb rate, so a steep segment slows the
  horizontal motion down.
- A collision-avoidance altitude offset (``reflexes``) is added on top of the path at the
  climb rate.

**Energy.** Each piece of motion draws ``battery.draw_wh(P, dt)``, where ``P`` comes from the
energy model at the true air velocity (ground velocity minus the world's current wind) and
the climb rate. Hovering uses rotor-borne power at airspeed ``|wind|``. A UAV on the ground
draws nothing.

**Task semantics** (``task_action``):
- ``SURVEY`` / ``SAR``: fly the coverage route at the sweep speed.
- ``ASSESS`` / ``CONFIRM``: hover ``duration_est`` at the point.
- ``RELAY``: hold from the window start to the window end.
- ``DELIVERY``: ``PICKUP`` loads the payload (half of ``duration_est``, landed at the
  pickup), and ``DROP`` releases it (the other half), which completes the task.

**Charging.** At a station the UAV queues for a slot (``StationRuntime``), then charges with
CC-CV to the step's predicted SoC (or full), or swaps its pack. Losing the slot or the
station ends the step.
"""

import itertools
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from uavsim.agents.fsm import StepPhase, check_transition, mode_for
from uavsim.core.config import Config, CoverageConfig
from uavsim.core.geometry import dist3
from uavsim.core.types import PlanStep, Task, TaskType, UAVMode, UAVPlan, UAVSpec, UAVState, Vec3
from uavsim.energy.battery import BatteryModel, BatteryState
from uavsim.energy.models import EnergyModel, ground_speed
from uavsim.energy.stations import StationRuntime
from uavsim.routing.coverage import coverage_params
from uavsim.routing.navigator import Navigator, on_ground

EventSink = Callable[[float, str, dict[str, Any]], None]
"""``(t, kind, payload)``: receives agent events for the event log."""

_EPS = 1e-9
_MIN_APPROACH_MPS = 1.0
_STATION_MATCH_M = 200.0
_TASK_STEPS = ("DO_TASK", "PICKUP", "DROP")


class TaskBook(Protocol):
    """What an agent needs from the engine's task ledger."""

    def get(self, task_id: str) -> Task | None:
        """The task, or ``None`` if unknown."""
        ...

    def is_open(self, task_id: str) -> bool:
        """False once the task is completed, expired or cancelled."""
        ...

    def start(self, task_id: str, uav_id: str, t: float) -> bool:
        """The UAV started working on the task (``IN_PROGRESS``). False if another UAV
        already has it in progress: the agent then skips the task."""
        ...

    def complete(self, task_id: str, uav_id: str, t: float) -> None:
        """The UAV finished the task (``COMPLETED``)."""
        ...

    def release(self, task_id: str, uav_id: str, t: float, reason: str) -> None:
        """The UAV gives the task up (back to ``PENDING`` if still open)."""
        ...

    def progress(self, task_id: str, uav_id: str, fraction: float) -> None:
        """Share of the task's coverage route flown so far (SURVEY / SAR)."""
        ...


@dataclass
class AgentContext:
    """Services shared by all agents of a run.

    Args:
        cfg: Run configuration.
        model: Energy model.
        wind: True wind at a point (the world's current wind field).
        tasks: Task ledger.
        stations: Station slots, queues and packs.
        navigator: Path planning for reflex returns.
        emit: Event sink.
        usable_fraction: ``energy.usable_fraction``.
        no_takeoff: True for a ground point a UAV must not lift off from (a hazard covers
            it; ADR 0010). The UAV holds on the pad until its plan is changed.
    """

    cfg: Config
    model: EnergyModel
    wind: Callable[[Vec3], Vec3]
    tasks: TaskBook
    stations: StationRuntime
    navigator: Navigator
    emit: EventSink
    usable_fraction: float = 0.9
    no_takeoff: Callable[[Vec3], bool] | None = None


@dataclass(frozen=True)
class TaskAction:
    """How a task step is executed.

    ``airspeed`` set: the step's waypoints are flown as task work at that airspeed.
    ``hold_s``: time spent at the last waypoint. ``not_before`` / ``hold_until``: absolute
    window of a hold (RELAY). ``payload_delta_kg``: payload change when the hold ends.
    """

    airspeed: float | None = None
    hold_s: float = 0.0
    not_before: float | None = None
    hold_until: float | None = None
    payload_delta_kg: float = 0.0


def task_action(task: Task, kind: str, spec: UAVSpec, coverage: CoverageConfig) -> TaskAction:
    """Execution semantics of a task step (shared by the planner and the agent)."""
    if kind == "PICKUP":
        return TaskAction(hold_s=task.duration_est / 2.0, payload_delta_kg=task.payload_kg)
    if kind == "DROP":
        return TaskAction(hold_s=task.duration_est / 2.0, payload_delta_kg=-task.payload_kg)
    if task.type in (TaskType.SURVEY, TaskType.SAR):
        _, speed, _ = coverage_params(task.type, spec, coverage)
        return TaskAction(airspeed=speed)
    if task.type == TaskType.RELAY and task.time_window is not None:
        w0, w1 = task.time_window
        return TaskAction(hold_s=w1 - w0, not_before=w0, hold_until=w1)
    return TaskAction(hold_s=task.duration_est)


@dataclass
class AgentStats:
    """Per-UAV counters for the KPIs."""

    energy_wh: float = 0.0
    airborne_s: float = 0.0
    productive_s: float = 0.0
    queue_waits_s: list[float] = field(default_factory=list)
    soc_dev_frac: list[float] = field(default_factory=list)
    emergency_returns: int = 0
    emergency_landings: int = 0
    lost_link_returns: int = 0
    depleted: bool = False


class UAVAgent:
    """Executes one UAV's plan with kinematic limits, energy use and task semantics.

    Args:
        uav: The world's state object for this UAV (mutated in place).
        ctx: Shared services.
    """

    def __init__(self, uav: UAVState, ctx: AgentContext) -> None:
        self.uav = uav
        self.id = uav.id
        self.spec = uav.spec
        self.ctx = ctx
        self.acfg = ctx.cfg.agents
        self.battery = BatteryState(
            BatteryModel.from_spec(uav.spec, ctx.usable_fraction), uav.soc_wh
        )
        self.plan: UAVPlan | None = None
        self.step_idx = 0
        self.phase: StepPhase = "travel"
        self.route: list[Vec3] = []
        self.speed = 0.0
        self.path_pos = uav.pos
        self.z_off = 0.0
        self.z_off_target = 0.0
        self.avoid_until = -math.inf
        self.vertical_hold_until = -math.inf  # set by the other UAV's conflict (ADR 0017)
        self.hold_left = 0.0
        self.airspeed = uav.spec.cruise_speed
        self.action: TaskAction | None = None
        self.rtb = False
        self.return_after_step = False
        self.disconnected_since: float | None = None
        self.station_id: str | None = None
        self.queue_since: float | None = None
        self.route_total_m = 0.0
        self.route_flown_m = 0.0
        self.last_scan_t = -math.inf
        self.stats = AgentStats()
        self.energy_step_wh = 0.0
        self.deviation = False  # SoC or ETA off the plan (replanning trigger, PRD 9.8)
        self._takeoff_cleared = False

    # --- views ------------------------------------------------------------------------

    @property
    def alive(self) -> bool:
        """False once the UAV has failed (or crashed on depletion)."""
        return self.uav.mode != "FAILED"

    @property
    def airborne(self) -> bool:
        """True if above ground level."""
        return not on_ground(self.uav.pos)

    @property
    def step(self) -> PlanStep | None:
        """The step being executed, or ``None``."""
        if self.plan is None or self.step_idx >= len(self.plan.steps):
            return None
        return self.plan.steps[self.step_idx]

    @property
    def progress(self) -> int:
        """Index of the current step (``len(steps)`` when finished, 0 without a plan)."""
        return self.step_idx

    @property
    def idle(self) -> bool:
        """True if alive and without a step to execute."""
        return self.alive and self.step is None

    def current_task_id(self) -> str | None:
        """Task of the current step, if it is a task step (or travel to one)."""
        s = self.step
        if s is None:
            return None
        if s.kind in _TASK_STEPS:
            return s.target_id
        if s.kind == "GOTO" and self.plan is not None:
            nxt = self.step_idx + 1
            if nxt < len(self.plan.steps) and self.plan.steps[nxt].kind in _TASK_STEPS:
                return self.plan.steps[nxt].target_id
        return None

    def take_deviation(self) -> bool:
        """True once after a step ended off its plan (SoC or task ETA, PRD 9.8)."""
        out, self.deviation = self.deviation and self.alive and self.plan is not None, False
        return out

    def interruptible(self) -> bool:
        """True if a new plan may replace the current one without losing work: idle, or
        charging / queued as the plan's last step (an optional top-up)."""
        if not self.alive or self.rtb:
            return False
        s = self.step
        if s is None:
            return True
        assert self.plan is not None
        last = self.step_idx == len(self.plan.steps) - 1
        return last and s.kind in ("CHARGE", "SWAP") and self.phase in ("wait", "act")

    def heading_to_charge(self) -> bool:
        """True if the UAV is on its way to, or at, a charge or swap with no task before it."""
        if self.plan is None:
            return False
        for s in self.plan.steps[self.step_idx :]:
            if s.kind in ("CHARGE", "SWAP"):
                return True
            if s.kind in _TASK_STEPS:
                return False
        return False

    def sar_task(self) -> str | None:
        """Id of the SAR task being swept, if any."""
        s = self.step
        if s is None or s.kind != "DO_TASK" or s.target_id is None or self.phase != "travel":
            return None
        task = self.ctx.tasks.get(s.target_id)
        return task.id if task is not None and task.type == TaskType.SAR else None

    # --- plan control -----------------------------------------------------------------

    def dispatch(self, plan: UAVPlan, t: float, rtb: bool = False) -> None:
        """Replace the current plan with ``plan`` and start its first step."""
        self.abort_plan(t, "replaced")
        self.plan = plan
        self.step_idx = 0
        self.rtb = rtb
        self.return_after_step = False
        self._begin_step(t)

    def abort_plan(self, t: float, reason: str) -> None:
        """Stop the current plan: release its unfinished tasks and any station slot."""
        if self.plan is not None:
            seen: set[str] = set()
            for s in self.plan.steps[self.step_idx :]:
                if s.kind in _TASK_STEPS and s.target_id and s.target_id not in seen:
                    seen.add(s.target_id)
                    self.ctx.tasks.release(s.target_id, self.id, t, reason)
        self._leave_station()
        self.plan = None
        self.step_idx = 0
        self.phase = "travel"
        self.route = []
        self.action = None
        self.rtb = False
        self._set_mode("IDLE")

    def truncate_after_current(self, t: float, reason: str) -> None:
        """Keep only the current step (see ``truncate_after``)."""
        self.truncate_after(self.step_idx, t, reason)

    def truncate_after(self, last: int, t: float, reason: str) -> None:
        """Keep the plan through step ``last``; release the tasks only the dropped steps
        held (plan merge, ADR 0013 D8)."""
        if self.plan is None or self.step_idx >= len(self.plan.steps):
            return
        last = max(last, self.step_idx)
        keep = self.plan.steps[: last + 1]
        held = {s.target_id for s in keep[self.step_idx :] if s.kind in _TASK_STEPS and s.target_id}
        seen: set[str] = set()
        for s in self.plan.steps[last + 1 :]:
            if s.kind in _TASK_STEPS and s.target_id and s.target_id not in seen:
                seen.add(s.target_id)
                if s.target_id not in held:
                    self.ctx.tasks.release(s.target_id, self.id, t, reason)
        self.plan = UAVPlan(self.plan.uav_id, tuple(keep))

    def fail(self, t: float, cause: str) -> None:
        """The UAV is lost (failure event or depletion): stop everything."""
        if self.plan is not None:
            self.abort_plan(t, cause)
        self.uav.mode = "FAILED"
        self.uav.health = 0.0
        self.uav.vel = Vec3(0.0, 0.0, 0.0)
        self.speed = 0.0

    def set_avoidance(self, offset_m: float, until: float) -> None:
        """Command an altitude offset (collision avoidance) until time ``until``."""
        self.z_off_target = offset_m
        self.avoid_until = until

    def set_vertical_hold(self, until: float) -> None:
        """Hold any vertical leg until time ``until``; ``-inf`` releases it (ADR 0017)."""
        self.vertical_hold_until = until

    def holds_vertical_leg(self) -> bool:
        """True while a vertical leg must not progress.

        Either this UAV is avoiding (ADR 0015: the climb or descent would cancel the
        offset), or it is the other UAV of a conflict and its vertical leg closes on the
        avoiding one (ADR 0017). The reflex releases the hold when the conflict is over.
        """
        return self.z_off_target != 0.0 or self.vertical_hold_until > -math.inf

    def replace_route(self, points: list[Vec3]) -> None:
        """Replace the remaining waypoints of the current step (route repair)."""
        self.route = list(points)

    # --- stepping ---------------------------------------------------------------------

    def step_dt(self, t: float, dt: float) -> None:
        """Advance ``dt`` seconds from time ``t``."""
        self.energy_step_wh = 0.0
        if not self.alive:
            self.uav.vel = Vec3(0.0, 0.0, 0.0)
            return
        start = self.uav.pos
        used = 0.0
        guard = 0
        while used < dt - 1e-9 and guard < 64:
            guard += 1
            s = self.step
            if s is None:
                self._hold_energy(dt - used, t + used)
                used = dt
                break
            if self.phase == "travel":
                if not self._cleared_for_takeoff(t + used):
                    used = dt  # wait on the pad (no energy)
                    break
                used += self._travel(dt - used, t + used)
                if not self.route:
                    self._arrive(t + used)
            elif self.phase == "wait":
                used += self._wait(dt - used, t + used)
            else:
                used += self._act(dt - used, t + used)
        self._apply_offset(dt)
        if not on_ground(self.path_pos):
            self._takeoff_cleared = False
        end = self.uav.pos
        self.uav.vel = Vec3((end.x - start.x) / dt, (end.y - start.y) / dt, (end.z - start.z) / dt)
        self.uav.soc_wh = self.battery.soc_wh
        if self.airborne or not on_ground(start):
            self.stats.airborne_s += dt
            if self.uav.mode == "TASK":
                self.stats.productive_s += dt
        self.stats.energy_wh += self.energy_step_wh
        if self.airborne and self.battery.depleted and not self.stats.depleted:
            self.stats.depleted = True
            self.ctx.emit(t + dt, "BATTERY_DEPLETED", {"uav": self.id, "pos": list(end)})
            self.fail(t + dt, "battery_depleted")

    # --- phases -----------------------------------------------------------------------

    def _begin_step(self, t: float) -> None:
        while True:
            s = self.step
            if s is None:
                self.route = []
                self.phase = "travel"
                self._set_mode("IDLE")
                if self.rtb:
                    self.rtb = False
                return
            if s.kind in _TASK_STEPS and s.target_id and not self.ctx.tasks.is_open(s.target_id):
                self._skip_task_steps(s.target_id)
                continue
            if s.kind == "GOTO" and self._next_task_closed():
                self.step_idx += 1
                continue
            break
        self.phase = "travel"
        self.route = [p for p in s.waypoints]
        while self.route and dist3(self.route[0], self.path_pos) < 1e-6:
            self.route.pop(0)
        self.action = None
        self.airspeed = self.spec.cruise_speed
        if s.kind in _TASK_STEPS and s.target_id:
            task = self.ctx.tasks.get(s.target_id)
            assert task is not None
            self.action = task_action(task, s.kind, self.spec, self.ctx.cfg.routing.coverage)
            if self.action.airspeed is not None:
                if not self.ctx.tasks.start(task.id, self.id, t):
                    self._skip_task_steps(task.id)
                    self._begin_step(t)
                    return
                self.airspeed = self.action.airspeed
                self.route_total_m = _length([self.path_pos, *self.route])
                self.route_flown_m = 0.0
                self.last_scan_t = t
        self._set_mode(mode_for(s.kind, "travel", self.rtb))

    def _skip_task_steps(self, task_id: str) -> None:
        """Skip a closed task's steps (and the GOTO legs between them)."""
        assert self.plan is not None
        steps = self.plan.steps
        i = self.step_idx
        while i < len(steps) and (
            steps[i].target_id == task_id
            or (steps[i].kind == "GOTO" and _goto_to(steps, i, task_id))
        ):
            i += 1
        self.step_idx = max(i, self.step_idx + 1)

    def _next_task_closed(self) -> bool:
        assert self.plan is not None
        nxt = self.step_idx + 1
        if nxt >= len(self.plan.steps):
            return False
        n = self.plan.steps[nxt]
        return (
            n.kind in _TASK_STEPS
            and bool(n.target_id)
            and not self.ctx.tasks.is_open(n.target_id or "")
        )

    def _arrive(self, t: float) -> None:
        """End of the step's waypoints: start its action, or finish the step."""
        s = self.step
        assert s is not None
        self.speed = 0.0
        if s.kind in ("CHARGE", "SWAP"):
            assert s.target_id is not None
            st = self.ctx.stations.station(s.target_id)
            if math.dist(st.pos[:2], self.path_pos[:2]) > _STATION_MATCH_M:
                self.ctx.emit(t, "STEP_FAILED", {"uav": self.id, "step": s.kind, "station": st.id})
                self.abort_plan(t, "station_moved")
                return
            # An offline station is still a safe place to land: wait there for it.
            self.station_id = st.id
            self.queue_since = t
            self.phase = "wait"
            self._unload_if_done()
            self._set_mode(mode_for(s.kind, "wait", self.rtb))
            return
        if s.kind in _TASK_STEPS:
            a = self.action
            assert a is not None and s.target_id is not None
            if a.airspeed is not None:  # sweep finished
                self.ctx.tasks.progress(s.target_id, self.id, 1.0)
                self._finish_step(t)
                return
            if a.not_before is not None and t < a.not_before - _EPS:
                self.phase = "wait"
                self._set_mode(mode_for(s.kind, "act", self.rtb))
                return
            self._start_hold(t)
            return
        if s.kind in ("HOVER", "LOITER"):
            self.hold_left = max(0.0, s.eta_end - s.eta_start)
            self.phase = "act"
            self._set_mode(mode_for(s.kind, "act", self.rtb))
            return
        self._finish_step(t)

    def _start_hold(self, t: float) -> None:
        s = self.step
        a = self.action
        assert s is not None and a is not None and s.target_id is not None
        if s.kind != "DROP" and not self.ctx.tasks.start(s.target_id, self.id, t):
            self.action = None
            self._skip_task_steps(s.target_id)
            self._begin_step(t)
            return
        self.hold_left = a.hold_s if a.hold_until is None else max(0.0, a.hold_until - t)
        self.phase = "act"
        self._set_mode(mode_for(s.kind, "act", self.rtb))

    def _wait(self, dt: float, t: float) -> float:
        s = self.step
        assert s is not None
        if s.kind in _TASK_STEPS:  # holding for a time window (RELAY)
            a = self.action
            assert a is not None and a.not_before is not None
            w = min(dt, max(0.0, a.not_before - t))
            self._hold_energy(w, t)
            if t + w >= a.not_before - _EPS:
                self._start_hold(t + w)
            return max(w, _EPS)
        assert self.station_id is not None
        if self.ctx.stations.request(self.station_id, self.id):
            wait = t - (self.queue_since if self.queue_since is not None else t)
            self.stats.queue_waits_s.append(wait)
            self.queue_since = None
            self._start_charge(t)
            return 0.0 if self.phase == "act" else dt
        self._hold_energy(dt, t)  # zero on the pad; waits out an offline station
        return dt

    def _start_charge(self, t: float) -> None:
        s = self.step
        assert s is not None and self.station_id is not None
        st = self.ctx.stations.station(self.station_id)
        self.phase = "act"
        self.hold_left = 0.0
        if s.kind == "SWAP" and st.swap_time_s is not None:
            recharge = self.battery.model.charge_time_s(
                self.battery.soc_wh, self.battery.model.capacity_wh, st.charge_power_w
            )
            if self.ctx.stations.take_pack(st.id, recharge, t):
                self.hold_left = st.swap_time_s
                self.ctx.emit(t, "SWAP_START", {"uav": self.id, "station": st.id})
            else:
                self.ctx.emit(
                    t, "CHARGE_START", {"uav": self.id, "station": st.id, "fallback": True}
                )
        else:
            self.ctx.emit(t, "CHARGE_START", {"uav": self.id, "station": st.id})
        self._set_mode(mode_for(s.kind, "act", self.rtb))

    def _act(self, dt: float, t: float) -> float:
        s = self.step
        assert s is not None
        if s.kind in ("CHARGE", "SWAP"):
            return self._charge(dt, t)
        w = min(dt, self.hold_left)
        self._hold_energy(w, t)
        self.hold_left -= w
        if self.hold_left <= _EPS:
            a = self.action
            if a is not None and a.payload_delta_kg:
                self.uav.payload_kg = max(0.0, self.uav.payload_kg + a.payload_delta_kg)
            self._finish_step(t + w)
        return w if w > 0 else _EPS

    def _charge(self, dt: float, t: float) -> float:
        s = self.step
        assert s is not None and self.station_id is not None
        if not self.ctx.stations.holds_slot(self.station_id, self.id):
            # Evicted (the station went offline): back to the queue, still landed.
            self.ctx.emit(
                t,
                "CHARGE_INTERRUPTED",
                {"uav": self.id, "step": s.kind, "station": self.station_id},
            )
            self.phase = "wait"
            self.queue_since = t
            self._set_mode(mode_for(s.kind, "wait", self.rtb))
            return 0.0
        st = self.ctx.stations.station(self.station_id)
        if self.hold_left > 0:  # swapping
            w = min(dt, self.hold_left)
            self.hold_left -= w
            if self.hold_left <= _EPS:
                self.battery.swap()
                self.ctx.emit(t + w, "SWAP_END", {"uav": self.id, "station": st.id})
                self._finish_step(t + w)
            return w if w > 0 else _EPS
        cap = self.battery.model.capacity_wh
        goal = cap if s.soc_after_wh <= 0 else min(cap, max(s.soc_after_wh, 0.0))
        need = self.battery.model.charge_time_s(self.battery.soc_wh, goal, st.charge_power_w)
        w = min(dt, need)
        self.battery.charge(w, st.charge_power_w)
        if need <= dt + _EPS:
            self.battery.soc_wh = max(self.battery.soc_wh, goal)
            self.ctx.emit(t + w, "CHARGE_END", {"uav": self.id, "station": st.id})
            self._finish_step(t + w)
        return w if w > 0 else _EPS

    def _finish_step(self, t: float) -> None:
        s = self.step
        assert s is not None and self.plan is not None
        if s.kind in ("DO_TASK", "DROP") and s.target_id:
            self.ctx.tasks.complete(s.target_id, self.id, t)
        if s.kind in ("CHARGE", "SWAP"):
            self._leave_station()
        cap = self.battery.model.capacity_wh
        rcfg = self.ctx.cfg.replanning
        if s.soc_after_wh > 0 and s.kind not in ("CHARGE", "SWAP"):
            dev = abs(self.battery.soc_wh - s.soc_after_wh) / cap
            self.stats.soc_dev_frac.append(dev)
            self.deviation |= dev > rcfg.soc_deviation_threshold
        if s.kind in ("DO_TASK", "DROP") and abs(t - s.eta_end) > rcfg.eta_deviation_s:
            self.deviation = True
        self.step_idx += 1
        self.action = None
        if self.return_after_step and not self.rtb:
            self.return_after_step = False
            self.ctx.emit(t, "STEP_END_RETURN", {"uav": self.id})
            self.abort_plan(t, "lost_link")
            return
        self._begin_step(t)

    def _leave_station(self) -> None:
        if self.station_id is not None:
            self.ctx.stations.release(self.station_id, self.id)
            self.station_id = None
            self.queue_since = None

    def _unload_if_done(self) -> None:
        """Land the payload at a station unless a later step still drops it."""
        if self.uav.payload_kg <= 0 or self.plan is None:
            return
        if not any(s.kind == "DROP" for s in self.plan.steps[self.step_idx :]):
            self.uav.payload_kg = 0.0

    # --- motion and energy ------------------------------------------------------------

    def _travel(self, dt: float, t: float) -> float:
        """Fly the route for up to ``dt``; return the time used."""
        used = 0.0
        acc = self.acfg.max_accel_mps2
        climb = self.spec.climb_rate
        while used < dt - 1e-9 and self.route:
            a, b = self.path_pos, self.route[0]
            dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
            dh = math.hypot(dx, dy)
            if dh < 1e-3 and abs(dz) < 1e-3:
                self.path_pos = self.route.pop(0)
                continue
            rem = dt - used
            if dh < 1e-3:  # vertical segment (take-off, landing, band change)
                if self.holds_vertical_leg():
                    # Hold the path altitude while avoiding (ADR 0015) or while closing
                    # vertically on a UAV that is avoiding this one (ADR 0017).
                    self.speed = 0.0
                    self._hold_energy(rem, t + used)
                    return dt
                need = abs(dz) / climb
                step_t = min(rem, need)
                frac = step_t / need
                w = self.ctx.wind(a)
                p = self.ctx.model.power(
                    self.spec,
                    math.hypot(w.x, w.y),
                    climb if dz > 0 else 0.0,
                    self.uav.payload_kg,
                    True,
                )
                self.speed = 0.0
            else:
                hx, hy = dx / dh, dy / dh
                w = self.ctx.wind(a)
                va = self.airspeed
                target = ground_speed(va, (hx, hy), w)
                if target is None and self.spec.max_speed > va:
                    va = self.spec.max_speed
                    target = ground_speed(va, (hx, hy), w)
                if target is None:  # cannot make headway: hold position
                    self._hold_energy(rem, t + used)
                    return dt
                if abs(dz) > 1e-6:
                    target = min(target, climb * dh / abs(dz))
                if len(self.route) == 1 or _vertical(
                    self.route[0], self.route[1] if len(self.route) > 1 else None
                ):
                    target = min(target, max(_MIN_APPROACH_MPS, math.sqrt(2.0 * acc * dh)))
                v0 = self.speed
                v1 = v0 + max(-acc * rem, min(acc * rem, target - v0))
                vavg = max(0.5 * (v0 + v1), 1e-3)
                if vavg * rem >= dh:
                    step_t, frac = dh / vavg, 1.0
                    # The segment ends early: the speed only changed for that long.
                    v1 = v0 + max(-acc * step_t, min(acc * step_t, target - v0))
                else:
                    step_t, frac = rem, vavg * rem / dh
                self.speed = v1
                vz = dz * frac / step_t if step_t > 0 else 0.0
                air = math.hypot(vavg * hx - w.x, vavg * hy - w.y)
                p = self.ctx.model.power(self.spec, air, max(vz, 0.0), self.uav.payload_kg, False)
                if self.action is not None and self.action.airspeed is not None:
                    self.route_flown_m += math.hypot(dh * frac, dz * frac)
            self._draw(p, step_t)
            if frac >= 1.0 - 1e-9:
                self.path_pos = self.route.pop(0)
            else:
                self.path_pos = Vec3(a.x + dx * frac, a.y + dy * frac, a.z + dz * frac)
            used += step_t
        self._set_pos()
        s = self.step
        if (
            s is not None
            and s.target_id
            and self.action is not None
            and self.action.airspeed is not None
            and self.route_total_m > 0
        ):
            self.ctx.tasks.progress(
                s.target_id, self.id, min(1.0, self.route_flown_m / self.route_total_m)
            )
        return max(used, _EPS) if self.route else used

    def takeoff_blocked(self) -> bool:
        """A live hazard covers the current pad, even if a slot was granted earlier."""
        return (
            on_ground(self.path_pos)
            and self.ctx.no_takeoff is not None
            and self.ctx.no_takeoff(self.path_pos)
        )

    def _cleared_for_takeoff(self, t: float) -> bool:
        """On a pad and about to climb: ask the station for a departure slot."""
        if not self.route or not on_ground(self.path_pos):
            return True
        if self.route[0].z <= self.path_pos.z + 1e-6:
            return True
        if self.takeoff_blocked():
            self._takeoff_cleared = False
            return False
        if self._takeoff_cleared:
            return True
        st = self.ctx.stations
        sid = st.near(self.path_pos, _STATION_MATCH_M)
        interval = self.acfg.departure_interval_s
        if sid is None:  # e.g. the pads of a mobile station that has moved (ADR 0015)
            ok = st.request_departure_at(self.path_pos, t, interval, _STATION_MATCH_M)
        else:
            ok = st.request_departure(sid, t, interval)
        self._takeoff_cleared = ok
        return ok

    def _hold_energy(self, dt: float, t: float) -> None:
        """Energy for holding position for ``dt`` (zero on the ground)."""
        if dt <= 0 or on_ground(self.path_pos):
            return
        w = self.ctx.wind(self.path_pos)
        p = self.ctx.model.power(self.spec, math.hypot(w.x, w.y), 0.0, self.uav.payload_kg, True)
        self._draw(p, dt)

    def _draw(self, power_w: float, dt: float) -> None:
        e = self.battery.model.draw_wh(power_w, dt)
        self.battery.discharge(e)
        self.energy_step_wh += e

    def _apply_offset(self, dt: float) -> None:
        """Move the avoidance offset toward its target at the climb rate."""
        if self.step is None and on_ground(self.path_pos):
            self.z_off_target = 0.0
        diff = self.z_off_target - self.z_off
        if abs(diff) > 1e-9:
            dz = math.copysign(min(abs(diff), self.spec.climb_rate * dt), diff)
            self.z_off += dz
            if dz > 0:
                hover = self.ctx.model.power(self.spec, 0.0, 0.0, self.uav.payload_kg, True)
                up = self.ctx.model.power(self.spec, 0.0, dz / dt, self.uav.payload_kg, True)
                self._draw(max(up - hover, 0.0), dt)
        self._set_pos()

    def _set_pos(self) -> None:
        p = self.path_pos
        z = max(p.z + self.z_off, 0.0) if not on_ground(p) else p.z
        self.uav.pos = Vec3(p.x, p.y, z)

    def _set_mode(self, mode: UAVMode) -> None:
        if self.uav.mode == "FAILED":
            return
        self.uav.mode = check_transition(self.uav.mode, mode)

    def absorb_offset(self) -> None:
        """Make the current position (with its avoidance offset) the path position."""
        self.path_pos = self.uav.pos
        self.z_off = 0.0
        self.z_off_target = 0.0
        self.vertical_hold_until = -math.inf


def _length(points: list[Vec3]) -> float:
    return sum(dist3(a, b) for a, b in itertools.pairwise(points))


def _vertical(a: Vec3, b: Vec3 | None) -> bool:
    """True if the segment ``a -> b`` is vertical (``b is None``: no next segment)."""
    if b is None:
        return True
    return math.hypot(b.x - a.x, b.y - a.y) < 1e-3


def _goto_to(steps: tuple[PlanStep, ...], i: int, task_id: str) -> bool:
    """True if GOTO step ``i`` leads into a step of ``task_id``."""
    return i + 1 < len(steps) and steps[i + 1].target_id == task_id


def plan_task_ids(plan: UAVPlan | None, start: int = 0) -> list[str]:
    """Task ids in ``plan``'s task steps from ``start`` on, in order, without repeats."""
    if plan is None:
        return []
    out: list[str] = []
    for s in plan.steps[start:]:
        if s.kind in _TASK_STEPS and s.target_id and s.target_id not in out:
            out.append(s.target_id)
    return out


def agents_by_id(agents: Mapping[str, UAVAgent]) -> list[UAVAgent]:
    """Agents in id order (the deterministic iteration order of a run)."""
    return [agents[k] for k in sorted(agents)]
