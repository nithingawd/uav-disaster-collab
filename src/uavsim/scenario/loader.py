"""Scenario file schema and loader (PRD 9.10, Section 11).

A scenario file has five top-level keys: ``name``, ``zones`` (collapsed areas, floods,
NFZs, initial fires; an extension to the PRD excerpt, see ADR 0004), ``tasks``,
``generators`` and ``events``. Event payloads are validated per event type, so a
malformed script fails at load time rather than mid-run.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)
from shapely.geometry import Polygon

from uavsim.core.config import Config, format_validation_error, read_yaml
from uavsim.core.errors import ScenarioError
from uavsim.core.geometry import polygon_from_coords
from uavsim.core.types import Capability, Event, EventType, Task, TaskType, Vec3

Coord2 = tuple[float, float]
Coord = tuple[float, float] | tuple[float, float, float]
PolygonCoords = Annotated[list[Coord2], Field(min_length=3)]

DEFAULT_TASK_ALT_M = 60.0
DEFAULT_SOFT_DEADLINE_S = 1800.0

# Nominal planning values for duration_est when a task does not give duration_s (ADR 0004).
_SURVEY_SWATH_M, _SURVEY_SPEED_MPS = 60.0, 15.0
_SAR_SWATH_M, _SAR_SPEED_MPS, _SAR_HOVER_S = 40.0, 8.0, 60.0
_FIXED_DURATION_S = {TaskType.DELIVERY: 30.0, TaskType.ASSESS: 120.0, TaskType.CONFIRM: 60.0}

DEFAULT_CAPS: dict[TaskType, frozenset[Capability]] = {
    TaskType.SURVEY: frozenset({Capability.CAMERA_RGB}),
    TaskType.SAR: frozenset({Capability.CAMERA_THERMAL}),
    TaskType.DELIVERY: frozenset({Capability.PAYLOAD}),
    TaskType.RELAY: frozenset({Capability.COMM_RELAY}),
    TaskType.ASSESS: frozenset({Capability.CAMERA_RGB}),
    TaskType.CONFIRM: frozenset({Capability.CAMERA_THERMAL}),
}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _check_polygon(v: list[Coord2]) -> list[Coord2]:
    polygon_from_coords(v)
    return v


# --- zones ---------------------------------------------------------------------------


class CollapsedZoneSpec(_Model):
    """Debris area (``zones.collapsed``)."""

    id: str
    polygon: PolygonCoords
    survivor_prior: Annotated[float, Field(ge=0, le=1)]

    check_polygon = field_validator("polygon")(_check_polygon)


class FloodSpec(_Model):
    """Flood zone (``zones.floods``)."""

    id: str
    polygon: PolygonCoords
    expansion_mps: Annotated[float, Field(ge=0)] = 0.0

    check_polygon = field_validator("polygon")(_check_polygon)


class NfzSpec(_Model):
    """No-fly zone (``zones.nfz``)."""

    id: str
    polygon: PolygonCoords
    z_min: Annotated[float, Field(ge=0)] = 0.0
    z_max: Annotated[float, Field(gt=0)] = 1e9
    active_from: Annotated[float, Field(ge=0)] = 0.0
    active_until: float | None = None

    check_polygon = field_validator("polygon")(_check_polygon)

    @model_validator(mode="after")
    def _ranges(self) -> Self:
        if self.z_min >= self.z_max:
            raise ValueError(f"nfz {self.id}: z_min ({self.z_min}) must be < z_max ({self.z_max})")
        if self.active_until is not None and self.active_until <= self.active_from:
            raise ValueError(f"nfz {self.id}: active_until must be after active_from")
        return self


class FireSpec(_Model):
    """Fire/smoke plume (``zones.fires`` or a ``HAZARD_ADD`` with ``kind: fire``)."""

    id: str | None = None
    center: Coord2
    radius: Annotated[float, Field(gt=0)]
    growth_mps: Annotated[float, Field(ge=0)] = 0.0
    drift_factor: Annotated[float, Field(ge=0)] = 0.1
    max_radius: Annotated[float, Field(gt=0)] | None = None


class Zones(_Model):
    """``zones:`` section."""

    collapsed: tuple[CollapsedZoneSpec, ...] = ()
    floods: tuple[FloodSpec, ...] = ()
    nfz: tuple[NfzSpec, ...] = ()
    fires: tuple[FireSpec, ...] = ()

    def polygon_zones(self) -> list[tuple[str, list[Coord2]]]:
        """``(id, polygon)`` for every collapsed, flood and NFZ zone."""
        out: list[tuple[str, list[Coord2]]] = [(z.id, z.polygon) for z in self.collapsed]
        out += [(z.id, z.polygon) for z in self.floods]
        out += [(z.id, z.polygon) for z in self.nfz]
        return out


# --- tasks ---------------------------------------------------------------------------


class TaskSpec(_Model):
    """One task as written in a scenario (or a ``TASK_ARRIVAL`` payload)."""

    id: str
    type: TaskType
    priority: Annotated[int, Field(ge=1, le=5)]
    pos: Coord | None = None
    polygon: PolygonCoords | None = None
    release: Annotated[float, Field(ge=0)] = 0.0
    soft_deadline: float | None = None
    hard_deadline: float | None = None
    window: tuple[float, float] | None = None
    required_caps: frozenset[Capability] | None = None
    payload_kg: Annotated[float, Field(ge=0)] = 0.0
    pickup: str | Coord | None = None
    drop: Coord | None = None
    duration_s: Annotated[float, Field(gt=0)] | None = None
    min_uavs: Annotated[int, Field(ge=1)] = 1

    @field_validator("polygon")
    @classmethod
    def _poly(cls, v: list[Coord2] | None) -> list[Coord2] | None:
        return None if v is None else _check_polygon(v)

    @model_validator(mode="after")
    def _shape(self) -> Self:
        t = self.type
        if t in (TaskType.SURVEY, TaskType.SAR) and self.polygon is None:
            raise ValueError(f"task {self.id}: {t} tasks need 'polygon'")
        if t == TaskType.DELIVERY:
            if self.drop is None or self.pickup is None:
                raise ValueError(f"task {self.id}: DELIVERY tasks need 'pickup' and 'drop'")
            if self.payload_kg <= 0:
                raise ValueError(f"task {self.id}: DELIVERY tasks need payload_kg > 0")
        if t == TaskType.RELAY:
            if self.pos is None or self.window is None:
                raise ValueError(f"task {self.id}: RELAY tasks need 'pos' and 'window'")
            if self.window[1] <= self.window[0]:
                raise ValueError(f"task {self.id}: window end must be after window start")
        if t in (TaskType.ASSESS, TaskType.CONFIRM) and self.pos is None:
            raise ValueError(f"task {self.id}: {t} tasks need 'pos'")
        soft = self.effective_soft_deadline()
        if soft < self.release:
            raise ValueError(
                f"task {self.id}: soft_deadline ({soft}) is before release ({self.release})"
            )
        if self.hard_deadline is not None and self.hard_deadline < soft:
            raise ValueError(
                f"task {self.id}: hard_deadline ({self.hard_deadline}) is before "
                f"soft_deadline ({soft})"
            )
        return self

    def effective_soft_deadline(self) -> float:
        """Soft deadline, defaulting to the window end (RELAY) or release + 30 min."""
        if self.soft_deadline is not None:
            return self.soft_deadline
        if self.window is not None:
            return self.window[1]
        return self.release + DEFAULT_SOFT_DEADLINE_S


def _vec(c: Coord, default_z: float) -> Vec3:
    return Vec3(float(c[0]), float(c[1]), float(c[2]) if len(c) == 3 else default_z)


def task_from_spec(spec: TaskSpec, station_pos: Mapping[str, Vec3]) -> Task:
    """Turn a validated ``TaskSpec`` into a domain ``Task``.

    Raises:
        ScenarioError: If a DELIVERY ``pickup`` names an unknown station.
    """
    geometry = polygon_from_coords(spec.polygon) if spec.polygon is not None else None
    pickup: Vec3 | None = None
    pickup_station: str | None = None
    if spec.type == TaskType.DELIVERY:
        assert spec.drop is not None
        location = _vec(spec.drop, 0.0)
        if isinstance(spec.pickup, str):
            if spec.pickup not in station_pos:
                raise ScenarioError(
                    f"task {spec.id}: pickup station '{spec.pickup}' does not exist "
                    f"(known: {sorted(station_pos)})"
                )
            pickup = station_pos[spec.pickup]
            pickup_station = spec.pickup
        elif spec.pickup is not None:
            pickup = _vec(spec.pickup, 0.0)
    elif geometry is not None:
        c = geometry.centroid
        location = Vec3(float(c.x), float(c.y), DEFAULT_TASK_ALT_M)
    else:
        assert spec.pos is not None
        location = _vec(spec.pos, DEFAULT_TASK_ALT_M)
    return Task(
        id=spec.id,
        type=spec.type,
        priority=spec.priority,
        location=location,
        geometry=geometry,
        required_caps=spec.required_caps or DEFAULT_CAPS[spec.type],
        release_time=spec.release,
        soft_deadline=spec.effective_soft_deadline(),
        hard_deadline=spec.hard_deadline,
        duration_est=spec.duration_s or _default_duration(spec, geometry),
        payload_kg=spec.payload_kg,
        pickup_location=pickup,
        pickup_station=pickup_station,
        min_uavs=spec.min_uavs,
        time_window=spec.window,
    )


def _default_duration(spec: TaskSpec, geometry: Polygon | None) -> float:
    if spec.type == TaskType.SURVEY:
        assert geometry is not None
        return math.ceil(geometry.area / (_SURVEY_SWATH_M * _SURVEY_SPEED_MPS))
    if spec.type == TaskType.SAR:
        assert geometry is not None
        return math.ceil(geometry.area / (_SAR_SWATH_M * _SAR_SPEED_MPS) + _SAR_HOVER_S)
    if spec.type == TaskType.RELAY:
        assert spec.window is not None
        return spec.window[1] - spec.window[0]
    return _FIXED_DURATION_S[spec.type]


# --- event payloads --------------------------------------------------------------------


class TaskArrivalPayload(_Model):
    task: TaskSpec


class TaskRefPayload(_Model):
    task: str


class PriorityChangePayload(_Model):
    task: str
    priority: Annotated[int, Field(ge=1, le=5)]


class FireAddPayload(FireSpec):
    kind: Literal["fire"]


class FloodAddPayload(_Model):
    kind: Literal["flood"]
    id: str | None = None
    polygon: PolygonCoords
    expansion_mps: Annotated[float, Field(ge=0)] = 0.0

    check_polygon = field_validator("polygon")(_check_polygon)


class NfzAddPayload(_Model):
    kind: Literal["nfz"]
    id: str | None = None
    polygon: PolygonCoords
    z_min: Annotated[float, Field(ge=0)] = 0.0
    z_max: Annotated[float, Field(gt=0)] = 1e9
    duration_s: Annotated[float, Field(gt=0)] | None = None

    check_polygon = field_validator("polygon")(_check_polygon)


HazardAddPayload = Annotated[
    FireAddPayload | FloodAddPayload | NfzAddPayload, Field(discriminator="kind")
]


class HazardUpdatePayload(_Model):
    id: str
    radius: Annotated[float, Field(gt=0)] | None = None
    growth_mps: Annotated[float, Field(ge=0)] | None = None
    center: Coord2 | None = None
    drift_factor: Annotated[float, Field(ge=0)] | None = None
    expansion_mps: Annotated[float, Field(ge=0)] | None = None
    active_until: float | None = None


class HazardRemovePayload(_Model):
    id: str


class UavFailurePayload(_Model):
    uav: str
    cause: str = "scripted"


class StationOfflinePayload(_Model):
    station: str
    duration_s: Annotated[float, Field(gt=0)] | None = None


class StationRefPayload(_Model):
    station: str


class StationMovePayload(_Model):
    station: str
    to: Coord


class CommBlackoutPayload(_Model):
    polygon: PolygonCoords
    duration_s: Annotated[float, Field(gt=0)] | None = None

    check_polygon = field_validator("polygon")(_check_polygon)


class WindChangePayload(_Model):
    mean_mps: Coord2
    turbulence_sigma: Annotated[float, Field(ge=0)] | None = None


PAYLOAD_SCHEMAS: dict[EventType, TypeAdapter[Any]] = {
    EventType.TASK_ARRIVAL: TypeAdapter(TaskArrivalPayload),
    EventType.TASK_CANCEL: TypeAdapter(TaskRefPayload),
    EventType.PRIORITY_CHANGE: TypeAdapter(PriorityChangePayload),
    EventType.HAZARD_ADD: TypeAdapter(HazardAddPayload),
    EventType.HAZARD_UPDATE: TypeAdapter(HazardUpdatePayload),
    EventType.HAZARD_REMOVE: TypeAdapter(HazardRemovePayload),
    EventType.UAV_FAILURE: TypeAdapter(UavFailurePayload),
    EventType.STATION_OFFLINE: TypeAdapter(StationOfflinePayload),
    EventType.STATION_ONLINE: TypeAdapter(StationRefPayload),
    EventType.STATION_MOVE: TypeAdapter(StationMovePayload),
    EventType.COMM_BLACKOUT: TypeAdapter(CommBlackoutPayload),
    EventType.WIND_CHANGE: TypeAdapter(WindChangePayload),
}


def parse_payload(etype: EventType, payload: Mapping[str, Any]) -> Any:  # noqa: ANN401
    """Validate an event payload; returns the typed payload model.

    Raises:
        ScenarioError: With one line per problem.
    """
    try:
        return PAYLOAD_SCHEMAS[etype].validate_python(dict(payload))
    except ValidationError as exc:
        raise ScenarioError(format_validation_error(exc, f"{etype} payload")) from exc


class EventSpec(_Model):
    """One scripted ``events:`` item."""

    t: Annotated[float, Field(ge=0)]
    type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _payload(self) -> Self:
        try:
            PAYLOAD_SCHEMAS[self.type].validate_python(self.payload)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(str(p) for p in e['loc']) or '<root>'}: {e['msg']}"
                for e in exc.errors()
            )
            raise ValueError(f"invalid {self.type} payload at t={self.t}: {problems}") from None
        return self


# --- generators ----------------------------------------------------------------------

GENERATED_TASK_TYPES = (TaskType.ASSESS, TaskType.DELIVERY, TaskType.SURVEY)


class RandomTasksSpec(_Model):
    """Poisson task arrivals."""

    rate_per_min: Annotated[float, Field(ge=0)] = 0.0
    type_mix: dict[TaskType, Annotated[float, Field(ge=0)]] = Field(
        default_factory=lambda: {TaskType.ASSESS: 1.0}
    )

    @field_validator("type_mix")
    @classmethod
    def _mix(cls, v: dict[TaskType, float]) -> dict[TaskType, float]:
        bad = sorted(str(k) for k in v if k not in GENERATED_TASK_TYPES)
        if bad:
            raise ValueError(
                f"type_mix supports {[str(t) for t in GENERATED_TASK_TYPES]}, got {bad}"
            )
        total = sum(v.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"type_mix weights must sum to 1, got {total}")
        return v


class UavFailuresSpec(_Model):
    """Random UAV failures (exponential with mean ``mtbf_s`` per UAV)."""

    mtbf_s: Annotated[float, Field(gt=0)] | None = None


class GeneratorsSpec(_Model):
    """``generators:`` section."""

    random_tasks: RandomTasksSpec = RandomTasksSpec()
    uav_failures: UavFailuresSpec = UavFailuresSpec()


class ScenarioFile(_Model):
    """Root of a scenario YAML file."""

    name: str
    description: str = ""
    zones: Zones = Zones()
    tasks: tuple[TaskSpec, ...] = ()
    generators: GeneratorsSpec = GeneratorsSpec()
    events: tuple[EventSpec, ...] = ()

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        for label, ids in (
            ("task", [t.id for t in self.tasks]),
            (
                "zone",
                [zid for zid, _ in self.zones.polygon_zones()]
                + [f.id for f in self.zones.fires if f.id is not None],
            ),
        ):
            dupes = sorted({i for i in ids if ids.count(i) > 1})
            if dupes:
                raise ValueError(f"duplicate {label} ids: {dupes}")
        return self


@dataclass(frozen=True)
class Scenario:
    """A loaded scenario: validated specs plus events sorted by time (stable)."""

    name: str
    description: str
    zones: Zones
    tasks: tuple[TaskSpec, ...]
    generators: GeneratorsSpec
    events: tuple[Event, ...]
    source: str


def parse_scenario(data: object, source: str = "<scenario>") -> Scenario:
    """Validate a parsed YAML mapping into a ``Scenario``."""
    if not isinstance(data, dict):
        raise ScenarioError(f"{source}: top level must be a mapping, got {type(data).__name__}")
    try:
        f = ScenarioFile.model_validate(data)
    except ValidationError as exc:
        raise ScenarioError(format_validation_error(exc, source)) from exc
    indexed = sorted(enumerate(f.events), key=lambda ie: (ie[1].t, ie[0]))
    events = tuple(Event(t=e.t, type=e.type, payload=dict(e.payload)) for _, e in indexed)
    return Scenario(
        name=f.name,
        description=f.description,
        zones=f.zones,
        tasks=f.tasks,
        generators=f.generators,
        events=events,
        source=source,
    )


def load_scenario(path: str | Path) -> Scenario:
    """Load and validate a scenario file."""
    p = Path(path)
    try:
        data = read_yaml(p)
    except Exception as exc:
        raise ScenarioError(str(exc)) from exc
    return parse_scenario(data, str(p))


def check_scenario(scenario: Scenario, cfg: Config, uav_ids: frozenset[str]) -> None:
    """Cross-check a scenario against the run config.

    Verifies that referenced stations, UAVs, tasks and hazards exist and that geometry
    lies inside the world.

    Raises:
        ScenarioError: Listing every problem found.
    """
    problems: list[str] = []
    stations = {s.id for s in cfg.stations}
    sx, sy = cfg.world.size_m
    task_ids = {t.id for t in scenario.tasks}
    zones = scenario.zones
    hazard_ids = {z.id for z in zones.floods} | {z.id for z in zones.nfz}
    hazard_ids |= {f.id for f in zones.fires if f.id is not None}

    def inside(c: Coord | Coord2, what: str) -> None:
        if not (0 <= c[0] <= sx and 0 <= c[1] <= sy):
            problems.append(f"{what}: point {list(c)} is outside the world [0,{sx}]x[0,{sy}]")

    for t in scenario.tasks:
        pickup = t.pickup if isinstance(t.pickup, tuple) else None
        for c in (t.pos, t.drop, pickup, *(t.polygon or [])):
            if c is not None:
                inside(c, f"task {t.id}")
        if isinstance(t.pickup, str) and t.pickup not in stations:
            problems.append(f"task {t.id}: pickup station '{t.pickup}' does not exist")
    for zid, poly in zones.polygon_zones():
        for c in poly:
            inside(c, f"zone {zid}")

    for e in scenario.events:
        p = e.payload
        where = f"event {e.type} at t={e.t}"
        if "station" in p and p["station"] not in stations:
            problems.append(f"{where}: station '{p['station']}' does not exist")
        if "uav" in p and p["uav"] not in uav_ids:
            problems.append(f"{where}: UAV '{p['uav']}' is not in the fleet")
        for coord in p.get("polygon", ()):
            inside(coord, where)
        for field in ("to", "center"):
            if (coord := p.get(field)) is not None:
                inside(coord, where)
        if e.type == EventType.TASK_ARRIVAL:
            task = TaskSpec.model_validate(p["task"])
            if task.id in task_ids:
                problems.append(f"{where}: job '{task.id}' is already defined")
            task_ids.add(task.id)
            pickup = task.pickup if isinstance(task.pickup, tuple) else None
            for point in (task.pos, task.drop, pickup, *(task.polygon or [])):
                if point is not None:
                    inside(point, where)
            if isinstance(task.pickup, str) and task.pickup not in stations:
                problems.append(f"{where}: pickup station '{task.pickup}' does not exist")
        elif e.type in (EventType.TASK_CANCEL, EventType.PRIORITY_CHANGE):
            if p["task"] not in task_ids:
                problems.append(f"{where}: task '{p['task']}' is not defined before this event")
        elif e.type == EventType.HAZARD_ADD:
            if p.get("id"):
                hazard_ids.add(p["id"])
        elif (
            e.type in (EventType.HAZARD_UPDATE, EventType.HAZARD_REMOVE)
            and p["id"] not in hazard_ids
        ):
            problems.append(f"{where}: hazard '{p['id']}' is not defined before this event")
    if problems:
        raise ScenarioError(
            f"{scenario.source}: inconsistent with the config:\n  " + "\n  ".join(problems)
        )
