"""Typed API contract between the simulator and the ops console (PRD 9.12, 9.13).

The console's TypeScript types are generated from the OpenAPI schema these models produce
(``npm --prefix frontend run gen:api``). Positions are local metres (x east, y north, z up),
times are simulation seconds since T0.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from uavsim.core.types import TaskType

Mode = Literal["live", "replay", "fixture"]
StreamStatus = Literal["live", "paused", "ended", "disconnected"]
AlertKind = Literal[
    "uav_failure",
    "reserve_risk",
    "station_offline",
    "comm_blackout",
    "critical_unassigned",
    "replan_failure",
]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Point(_Model):
    x: float
    y: float
    z: float = 0.0


class Building(_Model):
    id: str
    polygon: list[tuple[float, float]]
    height_m: float
    collapsed: bool = False


class WorldStatic(_Model):
    """Data that does not change during a run."""

    size_m: tuple[float, float]
    buildings: list[Building]


class Uav(_Model):
    id: str
    uav_class: str
    pos: Point
    heading_deg: float
    speed_mps: float
    soc_wh: float
    capacity_wh: float
    reserve_wh: float
    soc_end_wh: float | None = Field(description="Predicted SoC at the end of the plan.")
    mode: str
    phase: str
    health: float
    alive: bool
    connected: bool
    grounded: bool
    rtb: bool
    current_task_id: str | None
    next_task_id: str | None
    next_charge_station: str | None
    next_charge_eta_s: float | None
    route: list[Point] = Field(description="Remaining planned path (planned, not flown).")
    track: list[Point] = Field(description="Recently flown positions (executed).")


class Task(_Model):
    id: str
    type: TaskType
    priority: int
    status: str
    pos: Point
    polygon: list[tuple[float, float]] | None
    release_s: float
    soft_deadline_s: float
    hard_deadline_s: float | None
    assigned_uav: str | None
    eta_start_s: float | None
    started_s: float | None = None
    completed_s: float | None = None
    deadline_risk: Literal["none", "at_risk", "late"]
    cancel_pending: bool = False


class Reservation(_Model):
    uav_id: str
    start_s: float
    end_s: float
    kind: str


class Station(_Model):
    id: str
    pos: Point
    online: bool
    usable: bool
    mobile: bool
    slots: int
    occupancy: int
    queue: list[str]
    spare_packs: int | None
    reservations: list[Reservation]


class Hazard(_Model):
    id: str
    kind: Literal["fire", "flood", "nfz"]
    polygon: list[tuple[float, float]]
    active: bool


class Alert(_Model):
    id: str
    kind: AlertKind
    t: float
    subject: str
    message: str
    acked: bool
    resolved: bool | None = None
    occurrences: int | None = None


class LogEvent(_Model):
    t: float
    type: str
    data: dict[str, object]


class PlanChange(_Model):
    task_id: str
    before: str | None
    after: str | None


class ChargeChange(_Model):
    """A UAV's next charge/swap station before and after a replan (None: no stop planned)."""

    uav_id: str
    before: str | None
    after: str | None


class ReplanDiff(_Model):
    """What one replanning cycle changed (plan-diff view)."""

    t: float
    kind: str
    escalated: bool
    latency_s: float
    reasons: list[str]
    changes: list[PlanChange]
    charge_changes: list[ChargeChange] = Field(default_factory=list)


class Group(_Model):
    uav_ids: list[str]
    mode: Literal["centralized", "decentralized"]
    algorithm: str


class SimClock(_Model):
    t: float
    duration_s: float
    playing: bool
    speed: float
    status: StreamStatus


class State(_Model):
    """Full console state at one instant."""

    session_id: str | None = None
    active: bool | None = None
    direct_replay: bool | None = None
    save_error: str | None = None
    initial_plan_s: float | None = None
    first_assignment_s: float | None = None
    mode: Mode
    run_id: str | None
    scenario: str
    algorithm: str
    coordination_mode: str
    research: bool = Field(description="Research/demo mode: algorithm switching allowed.")
    clock: SimClock
    updated_wall_s: float = Field(description="Server wall clock of this state (UNIX s).")
    uavs: list[Uav]
    tasks: list[Task]
    stations: list[Station]
    hazards: list[Hazard]
    comm_links: list[tuple[str, str]]
    groups: list[Group]
    wind_mps: tuple[float, float]
    kpis: dict[str, float | None]
    alerts: list[Alert]
    events: list[LogEvent]
    replans: list[ReplanDiff]


class Delta(_Model):
    """A ``WS /stream`` message: entities changed or removed since the previous message.

    ``kind="full"`` carries a whole state in ``state``.
    """

    kind: Literal["full", "delta"]
    seq: int
    state: State | None = None
    scalars: dict[str, object] = Field(default_factory=dict)
    upserts: dict[str, list[dict[str, object]]] = Field(default_factory=dict)
    removes: dict[str, list[str]] = Field(default_factory=dict)
    order: dict[str, list[str]] = Field(
        default_factory=dict,
        description="A collection's full key order, sent only when it changed "
        "(the server sorts alerts by acknowledgement and time, tasks by id, ...).",
    )


class PlanStep(_Model):
    kind: str
    target_id: str | None
    eta_start_s: float
    eta_end_s: float
    energy_wh: float
    soc_after_wh: float


class UavPlan(_Model):
    uav_id: str
    step_idx: int
    steps: list[PlanStep]


class Plan(_Model):
    session_id: str | None = None
    t: float
    uavs: list[UavPlan]


class RunInfo(_Model):
    id: str
    scenario: str
    algorithm: str
    seed: int
    duration_s: float
    kpis: dict[str, object]
    counts: dict[str, object] = Field(default_factory=dict)
    timing: dict[str, object] = Field(default_factory=dict)
    created_utc: str | None = None
    partial: bool = False
    issue: str | None = None
    revision: str | None = None


class RunDetail(RunInfo):
    events: list[LogEvent]
    outcomes: list[dict[str, object]] = Field(default_factory=list)
    recorded_inputs: bool = False
    world: WorldStatic | None = None


class TaskCreate(_Model):
    """Operator-added task (US-01)."""

    type: TaskType
    priority: int = Field(ge=1, le=5)
    pos: tuple[float, float]
    soft_deadline_s: float | None = Field(
        default=None, gt=0, description="Seconds after now; default from the task type."
    )
    payload_kg: float = Field(default=1.0, gt=0, description="DELIVERY payload.")
    pickup: str | None = Field(default=None, description="Pickup station (DELIVERY).")
    area_m: float = Field(default=200.0, gt=0, le=2000, description="SURVEY/SAR square side.")
    window_s: float = Field(default=600.0, gt=0, description="RELAY hover window from now.")


class TaskPatch(_Model):
    priority: int | None = Field(default=None, ge=1, le=5)
    cancel: bool = False


class ActionResult(_Model):
    """Accepted operator action. ``undo_until_wall_s`` is set for undoable actions."""

    id: str
    action: str
    subject: str
    undo_until_wall_s: float | None


class SimControl(_Model):
    action: Literal["play", "pause", "speed", "seek", "jump", "load", "algorithm"]
    speed: float | None = Field(default=None, gt=0, le=200)
    t: float | None = Field(default=None, ge=0)
    run_id: str | None = None
    algorithm: str | None = None
    replace: Literal["discard", "save"] | None = None
