"""A console session: one simulation (live) or one saved run (replay), driven by a thread.

Live mode runs the engine at ``speed`` times real time and accepts operator actions.
Replay mode re-simulates a saved run from its ``config.yaml``. Runs are deterministic
for a seed, so the replay shows the same mission. Checkpoints taken every
``checkpoint_every_s`` of sim time make backward seeks cheap (ADR 0022).
"""

import copy
import itertools
import json
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from uavsim.api import schemas as sch
from uavsim.core.config import Config, load_config
from uavsim.core.errors import UavsimError
from uavsim.core.types import Event, EventType, TaskStatus, TaskType
from uavsim.sim.engine import SimEngine
from uavsim.sim.runner import build_engine

UNDO_WINDOW_S = 10.0  # PRD 21.4 item 7
TRACK_EVERY_S = 2.0
TRACK_POINTS = 300
EVENT_TAIL = 300
REPLAN_TAIL = 50
CRITICAL = 5
MAX_CHECKPOINTS = 3
"""A late-mission engine copy is ~1 GB (planner caches); 18 of them ran 15 GB out of memory."""
REPLAY_SPEED = 20.0
"""Default replay speed: a 90 min mission plays in ~4.5 min and reads as an animation at 5 Hz."""
_DEFAULT_DEADLINE_S = {TaskType.DELIVERY: 1200.0, TaskType.SAR: 900.0}
_FALLBACK_DEADLINE_S = 1800.0
_OPERATOR_PREFIX = "OP-"

ALERT_TEXT: dict[str, str] = {
    "uav_failure": "Failed at {at}. Its tasks are being reassigned.",
    "reserve_risk": "{state}. {action}",
    "station_offline": "Offline since {at}. Booked UAVs are being rerouted. Check the Replans tab.",
    "comm_blackout": "Blackout from {at}. UAVs in the area plan locally (CBBA).",
    "critical_unassigned": "Released {at}, no UAV is planned for it. "
    "Free or release a UAV, or cancel lower-priority work.",
    "replan_failure": "The last plan could not be built. Check stations and hazards.",
}
"""Alert body copy: what happened and what the operator can do (PRODUCT.md voice). The
console shows the kind title and subject above it, so the body never repeats them."""
RISK_MARGIN = 0.1
"""Reserve risk: SoC within this share of capacity of the reserve (frontend ``reserveRisk``)."""


def met(t: float) -> str:
    """Mission elapsed time, T+hh:mm:ss (frontend ``met``)."""
    s = max(0, int(t))
    return f"T+{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def reserve_text(
    soc: float, reserve: float, soc_end: float | None, station: str | None
) -> tuple[str, str]:
    """``state`` and ``action`` of the ``reserve_risk`` message, with real values."""
    margin = soc - reserve
    if margin < 0:
        state = f"{-margin:.0f} Wh below reserve"
    elif soc_end is not None and soc_end < reserve:
        state = f"Plan ends at {soc_end:.0f} Wh, under the {reserve:.0f} Wh reserve"
    else:
        state = f"Margin {margin:.0f} Wh over reserve"
    action = f"Return planned to {station}." if station else "No charge stop planned. Ground it."
    return state, action


def plan_tail(a: Any) -> tuple[float | None, str | None]:  # noqa: ANN401 - UAVAgent
    """Predicted SoC at the plan end and the next charge/swap station of a UAV's plan."""
    steps = list(a.plan.steps[a.step_idx :]) if a.plan is not None else []
    charge = next((st.target_id for st in steps if st.kind in ("CHARGE", "SWAP")), None)
    return (steps[-1].soc_after_wh if steps else None), charge


class ControlError(ValueError):
    """An operator or control request that cannot be applied (HTTP 409/404)."""


@dataclass
class AlertBook:
    """Alerts persist until acknowledged (PRD 21.4 item 1)."""

    alerts: dict[str, sch.Alert] = field(default_factory=dict)
    _seq: "itertools.count[int]" = field(default_factory=itertools.count)
    _open: dict[tuple[str, str], str] = field(default_factory=dict)
    _active: set[tuple[str, str]] = field(default_factory=set)

    def raise_(
        self, kind: sch.AlertKind, subject: str, t: float, *, dedupe: bool = True, **info: str
    ) -> None:
        """Raise an alert; ``info`` fills the message (``at`` defaults to ``t`` as T+)."""
        key = (kind, subject)
        # Continuous conditions rearm on recovery. Discrete events have no recovery tick.
        if dedupe and kind in ("critical_unassigned", "reserve_risk", "station_offline"):
            if key in self._active:
                return
            self._active.add(key)
        if dedupe and key in self._open and not self.alerts[self._open[key]].acked:
            current = self.alerts[self._open[key]]
            self.alerts[current.id] = current.model_copy(
                update={"occurrences": (current.occurrences or 1) + 1, "resolved": False}
            )
            return
        aid = f"A{next(self._seq):05d}"
        msg = ALERT_TEXT[kind].format(**{"at": met(t), **info})
        self.alerts[aid] = sch.Alert(
            id=aid, kind=kind, t=t, subject=subject, message=msg, acked=False
        )
        self._open[key] = aid

    def clear_condition(self, kind: str, subject: str) -> None:
        """Rearm the condition without dismissing an unacknowledged alert."""
        key = (kind, subject)
        if key in self._active:
            self._active.discard(key)
            current = self.alerts[self._open[key]]
            current.resolved = True

    def ack(self, aid: str) -> sch.Alert:
        a = self.alerts.get(aid)
        if a is None:
            raise KeyError(aid)
        a.acked = True
        return a

    def listing(self) -> list[sch.Alert]:
        return sorted(self.alerts.values(), key=lambda a: (a.acked, -a.t, a.id))


@dataclass
class _Pending:
    id: str
    action: str
    subject: str
    due_wall: float
    apply: Callable[[], None]


class SimSession:
    """Owns one engine and the per-session state the console needs.

    Args:
        cfg: Run configuration.
        mode: ``live`` or ``replay``.
        run_id: The replayed run (replay mode).
        research: Research/demo mode (algorithm switching allowed, PRD 21.4 item 8).
        checkpoint_every_s: Replay checkpoint period in sim seconds.
    """

    def __init__(
        self,
        cfg: Config,
        mode: sch.Mode = "live",
        run_id: str | None = None,
        research: bool = False,
        checkpoint_every_s: float = 300.0,
    ) -> None:
        self.cfg = cfg
        self.mode: sch.Mode = mode
        self.run_id = run_id
        self.session_id = uuid4().hex
        self.active = True
        self.direct_replay = False
        self.revision: str | None = None
        self.managed = False
        self.stopped = False
        self.replay_until: float | None = None
        self.save_error: str | None = None
        self.started_at = time.monotonic()
        self.initial_plan_s: float | None = None
        self.first_assignment_s: float | None = None
        self.compute_s = 0.0
        self.inputs: dict[float, list[dict[str, Any]]] = {}
        self.research = research
        self.lock = threading.RLock()
        self.playing = False
        self.speed = 1.0
        self.checkpoint_every_s = checkpoint_every_s
        self._ids = itertools.count(1)
        self._reset(build_engine(cfg))

    @classmethod
    def from_run(cls, run_dir: Path, research: bool = True) -> "SimSession":
        """Replay ``runs/<id>/`` by re-simulating its saved configuration."""
        cfg_path = run_dir / "config.yaml"
        if not cfg_path.is_file():
            raise ControlError(f"{run_dir.name}: no config.yaml")
        cfg = load_config(cfg_path)
        for name, filename in (("scenario", "scenario.yaml"), ("uav_specs_file", "uav_specs.yaml")):
            if (local := run_dir / filename).is_file():
                cfg = cfg.model_copy(update={name: local})
        s = cls(cfg, mode="replay", run_id=run_dir.name, research=research)
        if (summary_path := run_dir / "summary.json").is_file():
            summary = json.loads(summary_path.read_text())
            if summary.get("run", {}).get("partial"):
                horizon = summary.get("timing", {}).get("sim_s")
                if isinstance(horizon, int | float):
                    s.replay_until = min(horizon, cfg.sim.duration_s)
        if (inputs := run_dir / "inputs.json").is_file():
            s.inputs = {float(t): actions for t, actions in json.loads(inputs.read_text()).items()}
        s.speed = REPLAY_SPEED
        return s

    # --- engine lifecycle ------------------------------------------------------------

    def _reset(self, engine: SimEngine) -> None:
        self.engine = engine
        self.tracks: dict[str, deque[sch.Point]] = {
            a.id: deque(maxlen=TRACK_POINTS) for a in engine._order
        }
        self._last_track_t = -1e18
        self.alerts = AlertBook()
        self.events: deque[sch.LogEvent] = deque(maxlen=EVENT_TAIL)
        self.replans: deque[sch.ReplanDiff] = deque(maxlen=REPLAN_TAIL)
        self._event_idx = 0
        self._round_idx = 0
        self._station_online = {sid: st.online for sid, st in engine.world.stations.items()}
        self._pending: dict[str, _Pending] = {}
        self._cancel_pending: set[str] = set()
        self._checkpoints: dict[float, SimEngine] = {}
        self._kpi_cache: tuple[float, dict[str, float | None]] = (-1e18, {})
        self._reserve_cache: dict[str, tuple[float, float]] = {}
        self._sample_tracks()

    @property
    def t(self) -> float:
        return self.engine.world.t

    @property
    def duration_s(self) -> float:
        return self.cfg.sim.duration_s if self.replay_until is None else self.replay_until

    @property
    def ended(self) -> bool:
        return self.stopped or self.t >= self.duration_s - 1e-9

    def step(self) -> None:
        """One engine tick plus the console bookkeeping."""
        with self.lock:
            if self.ended:
                self.playing = False
                return
            if self.mode == "replay" and self._due_checkpoint():
                self._checkpoints[self.t] = copy.deepcopy(self.engine)
                if len(self._checkpoints) > MAX_CHECKPOINTS:
                    # thin to every other checkpoint and space new ones twice as far apart:
                    # memory stays bounded and backward seeks still find an earlier base
                    keep = sorted(self._checkpoints)[::2]
                    self._checkpoints = {c: self._checkpoints[c] for c in keep}
                    self.checkpoint_every_s *= 2
            owners = self.engine.owners()
            charges = self._charge_stops()
            if self.mode == "replay":
                for action in self.inputs.get(self.t, ()):
                    if action["kind"] == "event":
                        self.engine.events.push(
                            Event(self.t, EventType(action["type"]), action["payload"])
                        )
                    elif action["kind"] == "ground":
                        self.engine.ground(action["uav"])
                    else:
                        self.engine.release(action["uav"])
            tick_start = time.perf_counter()
            self.engine.tick()
            self.compute_s += time.perf_counter() - tick_start
            if self.initial_plan_s is None and self.engine.rec.latencies_s:
                self.initial_plan_s = self.engine.rec.latencies_s[0]
            if self.first_assignment_s is None and any(
                (record := self.engine.ledger.records.get(job_id)) is not None
                and not record.implicit
                for job_id in self.engine.owners()
            ):
                self.first_assignment_s = time.monotonic() - self.started_at
            self._after_tick(owners, charges)
            if self.ended:
                self.playing = False

    def advance_to(self, t: float) -> None:
        while self.t < min(t, self.duration_s) - 1e-9:
            self.step()

    def _due_checkpoint(self) -> bool:
        last = max(self._checkpoints, default=-1e18)
        return self.t - last >= self.checkpoint_every_s - 1e-9

    def seek(self, t: float) -> None:
        """Replay only: jump to sim time ``t`` (backwards via the nearest checkpoint)."""
        if self.mode != "replay":
            raise ControlError("seek is available in replay mode only")
        with self.lock:
            t = min(max(0.0, t), self.duration_s)
            if t < self.t:
                base = max((c for c in self._checkpoints if c <= t), default=None)
                kept = {c: e for c, e in self._checkpoints.items() if c <= t}
                eng = (
                    copy.deepcopy(self._checkpoints[base])
                    if base is not None
                    else build_engine(self.cfg)
                )
                self._reset(eng)
                self._checkpoints = kept
                self._replay_log_until(self.t)
            self.advance_to(t)

    def _replay_log_until(self, t: float) -> None:
        """After a restore, rebuild the log, alerts and plan diffs up to ``t``."""
        self._event_idx = 0
        self._round_idx = len(self.engine.replanner.rounds)
        self._scan_events()

    # --- per-tick bookkeeping --------------------------------------------------------

    def _charge_stops(self) -> dict[str, str | None]:
        return {a.id: plan_tail(a)[1] for a in self.engine._order if a.alive}

    def _after_tick(
        self, owners_before: dict[str, str], charges_before: dict[str, str | None]
    ) -> None:
        eng = self.engine
        t = self.t
        rounds = eng.replanner.rounds
        if len(rounds) > self._round_idx:
            after = eng.owners()
            changes = [
                sch.PlanChange(task_id=j, before=owners_before.get(j), after=after.get(j))
                for j in sorted(set(owners_before) | set(after))
                if owners_before.get(j) != after.get(j)
            ]
            charges = self._charge_stops()
            charge_changes = [
                sch.ChargeChange(uav_id=u, before=charges_before.get(u), after=charges.get(u))
                for u in sorted(set(charges_before) | set(charges))
                if charges_before.get(u) != charges.get(u)
            ]
            for r in rounds[self._round_idx :]:
                self.replans.append(
                    sch.ReplanDiff(
                        t=r.t,
                        kind=r.kind,
                        escalated=r.escalated,
                        latency_s=r.latency_s,
                        reasons=list(r.reasons),
                        changes=changes,
                        charge_changes=charge_changes,
                    )
                )
            self._round_idx = len(rounds)
        self._scan_events()
        for sid, st in eng.world.stations.items():
            was = self._station_online[sid]
            if was and not st.online:
                self.alerts.raise_("station_offline", sid, t)
            elif st.online and not was:
                self.alerts.clear_condition("station_offline", sid)
            self._station_online[sid] = st.online
        for a in eng._order:
            if not a.alive:
                continue
            reserve = self.reserve_wh(a.id)
            soc_end, station = plan_tail(a)
            soc, cap = a.uav.soc_wh, a.uav.spec.battery_wh
            if soc - reserve < RISK_MARGIN * cap or (soc_end is not None and soc_end < reserve):
                state, action = reserve_text(soc, reserve, soc_end, station)
                self.alerts.raise_("reserve_risk", a.id, t, state=state, action=action)
            else:
                self.alerts.clear_condition("reserve_risk", a.id)
        crit_age = self.cfg.replanning.batch_interval_s
        for task in eng.world.visible_tasks().values():
            if (
                task.priority >= CRITICAL
                and task.status == TaskStatus.PENDING
                and t - task.release_time >= crit_age
            ):
                self.alerts.raise_("critical_unassigned", task.id, t, at=met(task.release_time))
            else:
                self.alerts.clear_condition("critical_unassigned", task.id)
        self._run_due_actions()
        self._sample_tracks()

    def _scan_events(self) -> None:
        evs = self.engine.rec.events
        for e in evs[self._event_idx :]:
            kind = str(e.get("type", ""))
            data = {k: v for k, v in e.items() if k not in ("t", "type")}
            t = float(e.get("t", 0.0))
            self.events.append(sch.LogEvent(t=t, type=kind, data=data))
            payload = data.get("payload")
            p: dict[str, Any] = payload if isinstance(payload, dict) else {}
            if kind == "EVENT_UAV_FAILURE":
                self.alerts.raise_("uav_failure", str(p.get("uav", "?")), t, dedupe=False)
            elif kind == "EVENT_COMM_BLACKOUT":
                self.alerts.raise_("comm_blackout", str(p.get("id", "region")), t, dedupe=False)
            elif kind == "PLAN_INVALID":
                self.alerts.raise_("replan_failure", str(data.get("uav", "?")), t)
        self._event_idx = len(evs)

    def _sample_tracks(self) -> None:
        if self.t - self._last_track_t < TRACK_EVERY_S - 1e-9:
            return
        self._last_track_t = self.t
        for a in self.engine._order:
            if a.alive:
                p = a.uav.pos
                self.tracks[a.id].append(sch.Point(x=p.x, y=p.y, z=p.z))

    # --- operator actions (live mode) ------------------------------------------------

    def _live(self) -> None:
        if self.mode != "live" or self.ended:
            raise ControlError("operator actions require an active live mission")

    def _push(self, etype: EventType, payload: dict[str, Any]) -> None:
        self.engine.events.push(Event(self.t, etype, payload))
        self.inputs.setdefault(self.t, []).append(
            {"kind": "event", "type": str(etype), "payload": payload}
        )

    def add_task(self, req: sch.TaskCreate) -> sch.ActionResult:
        """US-01: a new task at a map position, released now."""
        self._live()
        with self.lock:
            tid = f"{_OPERATOR_PREFIX}{next(self._ids):03d}"
            w, h = self.engine.world.map.size_m
            x, y = req.pos
            if not (0 <= x <= w and 0 <= y <= h):
                raise ControlError(f"position {req.pos} is outside the {w:.0f}x{h:.0f} m map")
            dl = req.soft_deadline_s or _DEFAULT_DEADLINE_S.get(req.type, _FALLBACK_DEADLINE_S)
            spec: dict[str, Any] = {
                "id": tid,
                "type": str(req.type),
                "priority": req.priority,
                "release": self.t,
                "soft_deadline": self.t + dl,
            }
            if req.type == TaskType.DELIVERY:
                spec["drop"] = [x, y]
                spec["pickup"] = req.pickup or sorted(self.engine.world.stations)[0]
                if spec["pickup"] not in self.engine.world.stations:
                    raise ControlError(f"Unknown pickup station {spec['pickup']}")
                spec["payload_kg"] = req.payload_kg
            elif req.type in (TaskType.SURVEY, TaskType.SAR):
                r = req.area_m / 2
                x0, x1 = max(0.0, x - r), min(w, x + r)
                y0, y1 = max(0.0, y - r), min(h, y + r)
                spec["polygon"] = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
            elif req.type == TaskType.RELAY:
                spec["pos"] = [x, y]
                spec["window"] = [self.t, self.t + req.window_s]
                spec["soft_deadline"] = self.t + req.window_s
            else:
                spec["pos"] = [x, y]
            try:
                self._push(EventType.TASK_ARRIVAL, {"task": spec})
            except UavsimError as exc:
                raise ControlError(str(exc)) from exc
            return sch.ActionResult(id=tid, action="add_task", subject=tid, undo_until_wall_s=None)

    def patch_task(self, tid: str, req: sch.TaskPatch) -> sch.ActionResult:
        self._live()
        with self.lock:
            if tid not in self.engine.world.tasks:
                raise KeyError(tid)
            if req.priority is not None:
                self._push(EventType.PRIORITY_CHANGE, {"task": tid, "priority": req.priority})
            if not req.cancel:
                return sch.ActionResult(
                    id=f"P{next(self._ids)}", action="priority", subject=tid, undo_until_wall_s=None
                )
            # Cancelling is destructive: it takes effect after the undo window (PRD 21.4 #7).
            aid = f"C{next(self._ids)}"
            due = time.time() + UNDO_WINDOW_S

            def apply() -> None:
                self._cancel_pending.discard(tid)
                self._push(EventType.TASK_CANCEL, {"task": tid})

            self._pending[aid] = _Pending(aid, "cancel", tid, due, apply)
            self._cancel_pending.add(tid)
            return sch.ActionResult(id=aid, action="cancel", subject=tid, undo_until_wall_s=due)

    def ground(self, uid: str) -> sch.ActionResult:
        """US-05: abort the UAV's plan, send it to a station and keep it out of planning.
        Undo releases it back to the planner."""
        self._live()
        with self.lock:
            if uid not in self.engine.agents:
                raise KeyError(uid)
            if not self.engine.ground(uid):
                raise ControlError(f"{uid} cannot be grounded (failed or already grounded)")
            self.inputs.setdefault(self.t, []).append({"kind": "ground", "uav": uid})
            aid = f"G{next(self._ids)}"
            due = time.time() + UNDO_WINDOW_S
            self._pending[aid] = _Pending(aid, "ground", uid, due, lambda: None)
            return sch.ActionResult(id=aid, action="ground", subject=uid, undo_until_wall_s=due)

    def release(self, uid: str) -> sch.ActionResult:
        self._live()
        with self.lock:
            if uid not in self.engine.agents:
                raise KeyError(uid)
            self.engine.release(uid)
            self.inputs.setdefault(self.t, []).append({"kind": "release", "uav": uid})
            return sch.ActionResult(
                id=f"R{next(self._ids)}", action="release", subject=uid, undo_until_wall_s=None
            )

    def undo(self, aid: str) -> sch.ActionResult:
        with self.lock:
            p = self._pending.pop(aid, None)
            if p is None or time.time() > p.due_wall:
                raise ControlError(f"action {aid} can no longer be undone")
            if p.action == "cancel":
                self._cancel_pending.discard(p.subject)
            elif p.action == "ground":
                self.engine.release(p.subject)
                self.inputs.setdefault(self.t, []).append({"kind": "release", "uav": p.subject})
            return sch.ActionResult(
                id=aid, action=f"undo_{p.action}", subject=p.subject, undo_until_wall_s=None
            )

    def _run_due_actions(self) -> None:
        now = time.time()
        for aid, p in list(self._pending.items()):
            if now >= p.due_wall:
                del self._pending[aid]
                p.apply()

    def flush_actions(self) -> None:
        """Apply due actions while paused (the sim thread calls this every loop)."""
        with self.lock:
            self._run_due_actions()

    def ack(self, aid: str) -> sch.Alert:
        with self.lock:
            return self.alerts.ack(aid)

    def set_algorithm(self, name: str) -> None:
        """Research/demo mode: restart the run from T0 with another allocator (ADR 0022)."""
        if not self.research:
            raise ControlError("algorithm switching is available in research mode only")
        from uavsim.allocation.base import available_allocators

        if name not in available_allocators():
            raise ControlError(f"unknown algorithm {name!r}; known: {available_allocators()}")
        with self.lock:
            cfg = self.cfg.model_copy(
                update={"allocation": self.cfg.allocation.model_copy(update={"algorithm": name})}
            )
            engine = build_engine(cfg)
            self.cfg = cfg
            self.session_id = uuid4().hex
            self.run_id = None
            self.stopped = False
            self.active = True
            self.save_error = None
            self.inputs.clear()
            self.initial_plan_s = self.first_assignment_s = None
            self.compute_s = 0.0
            self.started_at = time.monotonic()
            self._reset(engine)

    # --- reads -----------------------------------------------------------------------

    def kpis(self) -> dict[str, float | None]:
        t_wall, cached = self._kpi_cache
        now = time.monotonic()
        if now - t_wall < 2.0:
            return cached
        out: dict[str, float | None] = {}
        for k, v in self.engine.summary()["kpis"].items():
            if isinstance(v, dict):
                for kk, vv in v.items():
                    if isinstance(vv, int | float) or vv is None:
                        out[f"{k}.{kk}"] = None if vv is None else float(vv)
            elif isinstance(v, int | float) or v is None:
                out[k] = None if v is None else float(v)
        self._kpi_cache = (now, out)
        return out

    def reserve_wh(self, uid: str) -> float:
        now = time.monotonic()
        hit = self._reserve_cache.get(uid)
        if hit is not None and now - hit[0] < 2.0:
            return hit[1]
        a = self.engine.agents[uid]
        u = a.uav
        try:
            need = self.engine.energy.min_soc_wh(u.spec, u.payload_kg, u.pos, self.t)
        except Exception:
            need = a.battery.model.floor_wh
        if need == float("inf"):
            need = u.spec.battery_wh
        self._reserve_cache[uid] = (now, need)
        return need

    def cancel_pending(self, tid: str) -> bool:
        return tid in self._cancel_pending


class SimThread:
    """Advances a session at ``speed`` times real time while playing."""

    def __init__(
        self,
        get_session: Callable[[], SimSession],
        period_s: float = 0.05,
        on_end: Callable[[SimSession], None] | None = None,
    ) -> None:
        self._get = get_session
        self._period = period_s
        self._on_end = on_end
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="uavsim-sim", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def _loop(self) -> None:
        last = time.monotonic()
        debt = 0.0
        previous: SimSession | None = None
        while not self._stop.is_set():
            s = self._get()
            now = time.monotonic()
            elapsed, last = now - last, now
            if s is not previous:
                debt, elapsed, previous = 0.0, 0.0, s
            if s.playing and not s.ended:
                debt = min(debt + elapsed * s.speed, 30.0)
                deadline = now + 0.25
                while debt >= s.engine.dt and time.monotonic() < deadline and s.playing:
                    s.step()
                    debt -= s.engine.dt
            else:
                debt = 0.0
                if not s.ended:
                    s.flush_actions()
            if self._on_end and s.managed and s.ended and not (s.run_id or s.save_error):
                self._on_end(s)
            self._stop.wait(self._period)
