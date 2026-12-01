"""World state container (PRD 6.3, 9.2).

``World`` owns the mutable simulation state: map, hazards, wind, comm graph, stations,
UAVs and tasks. ``apply(event)`` mutates it, ``step(dt)`` advances time, and
``snapshot()`` returns an isolated, read-only copy for planners plus a stable hash.
"""

import copy
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any

import networkx as nx
import numpy as np

from uavsim.core.clock import SimClock
from uavsim.core.config import Config, check_fleet_classes, fleet_uav_ids, load_uav_specs
from uavsim.core.errors import EventError
from uavsim.core.geometry import polygon_from_coords
from uavsim.core.rng import RNGFactory
from uavsim.core.types import (
    ChargingStation,
    Event,
    EventType,
    Task,
    UAVSpec,
    UAVState,
    Vec3,
)
from uavsim.scenario.events import EventEngine
from uavsim.scenario.loader import (
    FireAddPayload,
    FloodAddPayload,
    NfzAddPayload,
    Scenario,
    check_scenario,
    load_scenario,
    parse_payload,
    task_from_spec,
)
from uavsim.world.city_gen import generate_city
from uavsim.world.comm import Blackout, CommModel
from uavsim.world.hazards import FireHazard, FloodHazard, HazardManager, NoFlyZone
from uavsim.world.map_layer import MapLayer
from uavsim.world.sensors import CollapsedZone, SensorModel
from uavsim.world.wind import WindField


@dataclass(frozen=True)
class WorldSnapshot:
    """Immutable view of the world at time ``t``.

    Entity objects are deep copies, so changing them cannot affect the world. The comm
    graph is frozen and the wind grid is read-only.
    """

    t: float
    size_m: tuple[float, float]
    map_hash: str
    uavs: Mapping[str, UAVState]
    stations: Mapping[str, ChargingStation]
    tasks: Mapping[str, Task]
    hazards: Mapping[str, Any]
    wind_epoch: int
    wind_grid: np.ndarray
    comm_graph: "nx.Graph[str]"
    # Extension (ADR 0009): index of the step each UAV is executing in its dispatched
    # plan (``len(steps)`` once finished). Filled by the simulation engine.
    plan_progress: Mapping[str, int] = field(default_factory=dict)
    # Extension (ADR 0013): the UAVs this snapshot is planned for (a coordination group);
    # ``None`` means every UAV with a ground-station link (centralized reach).
    planning_group: frozenset[str] | None = None
    # Extension (ADR 0020): busy UAVs whose remaining plans this round may replace (their
    # unstarted tasks are PENDING in ``tasks``).
    replan_busy: frozenset[str] = frozenset()

    def to_record(self) -> dict[str, Any]:
        """Canonical JSON-serialisable form (sorted, no floating-point formatting)."""
        return {
            "t": self.t,
            "size_m": list(self.size_m),
            "map_hash": self.map_hash,
            "uavs": [_uav_record(self.uavs[k]) for k in sorted(self.uavs)],
            "stations": [_station_record(self.stations[k]) for k in sorted(self.stations)],
            "tasks": [_task_record(self.tasks[k]) for k in sorted(self.tasks)],
            "hazards": dict(self.hazards),
            "wind_epoch": self.wind_epoch,
            "wind_hash": hashlib.sha256(self.wind_grid.tobytes()).hexdigest(),
            "comm_edges": sorted(
                [*sorted((str(a), str(b))), d["distance_m"], d["p_loss"]]
                for a, b, d in self.comm_graph.edges(data=True)
            ),
        }

    def to_bytes(self) -> bytes:
        """Canonical byte encoding of ``to_record()``."""
        return json.dumps(self.to_record(), sort_keys=True, separators=(",", ":")).encode()

    def hash(self) -> str:
        """SHA-256 of ``to_bytes()``; identical for identical seed, config and history."""
        return hashlib.sha256(self.to_bytes()).hexdigest()


class World:
    """Mutable simulation world.

    Build with ``World.from_config`` (loads specs and scenario from disk) or the
    constructor (already-loaded inputs).
    """

    def __init__(
        self,
        cfg: Config,
        scenario: Scenario,
        specs: Mapping[str, UAVSpec],
        rngs: RNGFactory | None = None,
    ) -> None:
        self.cfg = cfg
        self.scenario = scenario
        self.rngs = rngs or RNGFactory(cfg.sim.seed)
        w = cfg.world
        self.clock = SimClock(cfg.sim.dt_s, cfg.sim.duration_s)

        city = generate_city(w.city_generator, w.size_m, w.grid_res_m, self.rngs.stream("city"))
        self.map = MapLayer.from_city(city)
        self.map_hash = hashlib.sha256(city.heights.tobytes()).hexdigest()
        self.wind = WindField(w.wind, w.size_m, w.altitude_bands_m, self.rngs.stream("wind"))
        self.comm = CommModel(w.comm)
        self.sensors = SensorModel()
        self.sensor_rng = self.rngs.stream("sensors")

        self.hazards = HazardManager()
        z = scenario.zones
        self.collapsed = tuple(
            CollapsedZone(c.id, polygon_from_coords(c.polygon), c.survivor_prior)
            for c in z.collapsed
        )
        for fl in z.floods:
            self.hazards.add_flood(
                FloodHazard(fl.id, polygon_from_coords(fl.polygon), fl.expansion_mps)
            )
        for n in z.nfz:
            self.hazards.add_nfz(
                NoFlyZone(
                    n.id,
                    polygon_from_coords(n.polygon),
                    n.z_min,
                    n.z_max,
                    n.active_from,
                    n.active_until,
                )
            )
        for f in z.fires:
            self.hazards.add_fire(
                FireHazard(
                    f.id or self._new_hazard_id("FIRE"),
                    f.center[0],
                    f.center[1],
                    f.radius,
                    f.growth_mps,
                    f.drift_factor,
                    f.max_radius,
                )
            )

        self.stations: dict[str, ChargingStation] = {
            s.id: ChargingStation(
                id=s.id,
                pos=Vec3(*s.pos),
                slots=s.slots,
                charge_power_w=s.charge_power_w,
                swap_time_s=s.swap_time_s,
                mobile=s.mobile,
                batteries=s.batteries,
            )
            for s in cfg.stations
        }
        self.uavs: dict[str, UAVState] = {}
        for uid, cls, base in fleet_uav_ids(cfg):
            spec = specs[cls]
            self.uavs[uid] = UAVState(
                id=uid,
                spec=spec,
                pos=self.stations[base].pos,
                vel=Vec3(0.0, 0.0, 0.0),
                soc_wh=spec.battery_wh,
                payload_kg=0.0,
                mode="IDLE",
            )

        self.tasks: dict[str, Task] = {}
        self.cancelled_task_ids: set[str] = set()
        for ts in scenario.tasks:
            self._add_task(task_from_spec(ts, self._station_positions()))

        self._station_online_at: dict[str, float] = {}
        self.comm_graph = self.comm.build_graph(self.t, self.uavs.values(), self.stations.values())

    @classmethod
    def from_config(cls, cfg: Config, scenario_path: str | Path | None = None) -> "World":
        """Load UAV specs and the scenario named by ``cfg`` (or ``scenario_path``)."""
        specs = load_uav_specs(cfg.uav_specs_file)
        check_fleet_classes(cfg, specs)
        scenario = load_scenario(scenario_path or cfg.scenario)
        check_scenario(scenario, cfg, frozenset(u for u, _, _ in fleet_uav_ids(cfg)))
        return cls(cfg, scenario, specs)

    def make_event_engine(self) -> EventEngine:
        """Event engine for this world's scenario, seeded from the same RNG factory."""
        return EventEngine(
            self.scenario,
            self.cfg.sim.duration_s,
            self.cfg.world.size_m,
            sorted(self.uavs),
            sorted(self.stations),
            self.rngs,
        )

    @property
    def t(self) -> float:
        """Current simulated time (s)."""
        return self.clock.t

    # --- time ------------------------------------------------------------------------

    def step(self) -> None:
        """Advance one tick: wind, hazards, timers, comm graph."""
        dt = self.clock.dt_s
        t = self.clock.advance()
        self.wind.advance_to(t)
        self.hazards.step(t, dt, self.wind.wind_at)
        for sid, t_on in list(self._station_online_at.items()):
            if t >= t_on - 1e-9:
                self.stations[sid].online = True
                del self._station_online_at[sid]
        self.comm.blackouts = [b for b in self.comm.blackouts if b.t_end is None or t < b.t_end]
        self.comm_graph = self.comm.build_graph(t, self.uavs.values(), self.stations.values())

    def run_until(self, t_end: float, engine: EventEngine) -> None:
        """Apply due events and step until ``t >= t_end`` (events at ``t_end`` included)."""
        while True:
            for e in engine.pop_events(self.t):
                self.apply(e)
            if self.t >= t_end - 1e-9:
                break
            self.step()

    # --- events ----------------------------------------------------------------------

    def apply(self, event: Event) -> None:
        """Apply one event at the current time.

        Raises:
            EventError: If the event references an unknown entity or its payload is invalid.
        """
        try:
            p = parse_payload(event.type, event.payload)
        except Exception as exc:
            raise EventError(str(exc)) from exc
        et = event.type
        t = self.t
        if et == EventType.TASK_ARRIVAL:
            self._add_task(task_from_spec(p.task, self._station_positions()))
        elif et == EventType.TASK_CANCEL:
            self._task(p.task)
            self.cancelled_task_ids.add(p.task)
        elif et == EventType.PRIORITY_CHANGE:
            self._task(p.task).priority = p.priority
        elif et == EventType.HAZARD_ADD:
            self._add_hazard(p, t)
        elif et == EventType.HAZARD_UPDATE:
            self.hazards.update(p.id, p.model_dump(exclude={"id"}, exclude_none=True))
        elif et == EventType.HAZARD_REMOVE:
            self.hazards.remove(p.id)
        elif et == EventType.UAV_FAILURE:
            u = self._uav(p.uav)
            u.mode, u.health, u.vel = "FAILED", 0.0, Vec3(0.0, 0.0, 0.0)
        elif et == EventType.STATION_OFFLINE:
            self._station(p.station).online = False
            if p.duration_s is not None:
                self._station_online_at[p.station] = t + p.duration_s
        elif et == EventType.STATION_ONLINE:
            self._station(p.station).online = True
            self._station_online_at.pop(p.station, None)
        elif et == EventType.STATION_MOVE:
            to = p.to
            pos = Vec3(to[0], to[1], to[2] if len(to) == 3 else 0.0)
            self._station(p.station).pos = pos
            for task in self.tasks.values():  # pickups follow the truck (ADR 0019)
                if task.pickup_station == p.station:
                    task.pickup_location = pos
        elif et == EventType.COMM_BLACKOUT:
            if not self.cfg.world.comm.blackouts:
                return
            t_end = None if p.duration_s is None else t + p.duration_s
            self.comm.add_blackout(Blackout(polygon_from_coords(p.polygon), t, t_end))
        elif et == EventType.WIND_CHANGE:
            self.wind.set_mean(p.mean_mps, p.turbulence_sigma)
        else:  # pragma: no cover - EventType is exhaustive
            raise EventError(f"unhandled event type {et}")
        self.comm_graph = self.comm.build_graph(t, self.uavs.values(), self.stations.values())

    def _add_hazard(self, p: FireAddPayload | FloodAddPayload | NfzAddPayload, t: float) -> None:
        if isinstance(p, FireAddPayload):
            self.hazards.add_fire(
                FireHazard(
                    p.id or self._new_hazard_id("FIRE"),
                    p.center[0],
                    p.center[1],
                    p.radius,
                    p.growth_mps,
                    p.drift_factor,
                    p.max_radius,
                )
            )
        elif isinstance(p, FloodAddPayload):
            self.hazards.add_flood(
                FloodHazard(
                    p.id or self._new_hazard_id("FLOOD"),
                    polygon_from_coords(p.polygon),
                    p.expansion_mps,
                    t,
                )
            )
        else:
            until = None if p.duration_s is None else t + p.duration_s
            self.hazards.add_nfz(
                NoFlyZone(
                    p.id or self._new_hazard_id("NFZ"),
                    polygon_from_coords(p.polygon),
                    p.z_min,
                    p.z_max,
                    t,
                    until,
                )
            )

    def _new_hazard_id(self, prefix: str) -> str:
        h = self.hazards
        n = 1
        while f"{prefix}-{n:02d}" in (h.fires.keys() | h.floods.keys() | h.nfzs.keys()):
            n += 1
        return f"{prefix}-{n:02d}"

    def add_task(self, task: Task) -> None:
        """Add a task created during the run (e.g. a sensor-spawned ``CONFIRM``).

        Raises:
            EventError: If a task with the same id exists.
        """
        self._add_task(task)

    def _add_task(self, task: Task) -> None:
        if task.id in self.tasks:
            raise EventError(f"task id '{task.id}' already exists")
        self.tasks[task.id] = task

    def _task(self, tid: str) -> Task:
        if tid not in self.tasks:
            raise EventError(f"unknown task '{tid}'")
        return self.tasks[tid]

    def _uav(self, uid: str) -> UAVState:
        if uid not in self.uavs:
            raise EventError(f"unknown UAV '{uid}'")
        return self.uavs[uid]

    def _station(self, sid: str) -> ChargingStation:
        if sid not in self.stations:
            raise EventError(f"unknown station '{sid}'")
        return self.stations[sid]

    def _station_positions(self) -> dict[str, Vec3]:
        return {sid: s.pos for sid, s in self.stations.items()}

    # --- views -----------------------------------------------------------------------

    def visible_tasks(self) -> dict[str, Task]:
        """Tasks released by now and not cancelled (what a planner may know about)."""
        return {
            tid: t
            for tid, t in self.tasks.items()
            if t.release_time <= self.t + 1e-9 and tid not in self.cancelled_task_ids
        }

    def snapshot(
        self,
        plan_progress: Mapping[str, int] | None = None,
        planning_group: frozenset[str] | None = None,
        task_ids: frozenset[str] | None = None,
        replan_busy: frozenset[str] = frozenset(),
    ) -> WorldSnapshot:
        """Immutable, isolated view of the current state.

        ``plan_progress`` (from the engine) is copied into the snapshot unchanged.
        ``planning_group`` names the UAVs being planned; ``task_ids`` restricts the tasks
        (a coordination group's share, ADR 0013).
        """
        tasks = self.visible_tasks()
        if task_ids is not None:
            tasks = {k: v for k, v in tasks.items() if k in task_ids}
        grid = self.wind.grid.copy()
        grid.flags.writeable = False
        graph = nx.freeze(self.comm_graph.copy())
        return WorldSnapshot(
            t=self.t,
            size_m=self.cfg.world.size_m,
            map_hash=self.map_hash,
            uavs=MappingProxyType(copy.deepcopy(self.uavs)),
            stations=MappingProxyType(copy.deepcopy(self.stations)),
            tasks=MappingProxyType(copy.deepcopy(tasks)),
            hazards=MappingProxyType(self.hazards.to_record()),
            wind_epoch=self.wind.epoch,
            wind_grid=grid,
            comm_graph=graph,
            plan_progress=MappingProxyType(dict(plan_progress or {})),
            planning_group=planning_group,
            replan_busy=replan_busy,
        )


def _vec(v: Vec3) -> list[float]:
    return [v.x, v.y, v.z]


def _uav_record(u: UAVState) -> dict[str, Any]:
    return {
        "id": u.id,
        "cls": u.spec.cls,
        "pos": _vec(u.pos),
        "vel": _vec(u.vel),
        "soc_wh": u.soc_wh,
        "payload_kg": u.payload_kg,
        "mode": u.mode,
        "health": u.health,
    }


def _station_record(s: ChargingStation) -> dict[str, Any]:
    return {
        "id": s.id,
        "pos": _vec(s.pos),
        "slots": s.slots,
        "charge_power_w": s.charge_power_w,
        "swap_time_s": s.swap_time_s,
        "mobile": s.mobile,
        "online": s.online,
        "batteries": s.batteries,
    }


def _task_record(t: Task) -> dict[str, Any]:
    return {
        "id": t.id,
        "type": str(t.type),
        "priority": t.priority,
        "location": _vec(t.location),
        "geometry_wkt": t.geometry.wkt if t.geometry is not None else None,
        "required_caps": sorted(str(c) for c in t.required_caps),
        "release_time": t.release_time,
        "soft_deadline": t.soft_deadline,
        "hard_deadline": t.hard_deadline,
        "duration_est": t.duration_est,
        "payload_kg": t.payload_kg,
        "pickup_location": _vec(t.pickup_location) if t.pickup_location else None,
        "min_uavs": t.min_uavs,
        "status": str(t.status),
        "time_window": list(t.time_window) if t.time_window else None,
    }
