"""Core domain entities (PRD Section 7).

Hot-path state uses dataclasses; configuration and file I/O use Pydantic (see
``uavsim.core.config``). Positions are metres in a local ENU frame with the origin at the
south-west corner of the world.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal, NamedTuple

from shapely.geometry import Polygon


class Vec3(NamedTuple):
    """Point or vector in metres (local ENU frame)."""

    x: float
    y: float
    z: float


class Capability(StrEnum):
    """Sensor or payload capability a UAV offers and a task may require."""

    CAMERA_RGB = "camera_rgb"
    CAMERA_THERMAL = "camera_thermal"
    PAYLOAD = "payload"
    COMM_RELAY = "comm_relay"


class TaskType(StrEnum):
    """Task types (PRD Section 3.3)."""

    SURVEY = "SURVEY"
    SAR = "SAR"
    DELIVERY = "DELIVERY"
    RELAY = "RELAY"
    ASSESS = "ASSESS"
    CONFIRM = "CONFIRM"


class TaskStatus(StrEnum):
    """Task lifecycle state."""

    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


UAVMode = Literal["IDLE", "TRANSIT", "TASK", "CHARGING", "QUEUED", "RTB", "FAILED"]
PlanStepKind = Literal["GOTO", "DO_TASK", "CHARGE", "SWAP", "PICKUP", "DROP", "HOVER", "LOITER"]


@dataclass
class Task:
    """A unit of work for the fleet.

    ``time_window`` is an extension to PRD 7.1 (ADR 0004): RELAY tasks must hover for the
    whole ``[start, end]`` window.
    """

    id: str
    type: TaskType
    priority: int
    location: Vec3
    geometry: Polygon | None
    required_caps: frozenset[Capability]
    release_time: float
    soft_deadline: float
    hard_deadline: float | None
    duration_est: float
    payload_kg: float = 0.0
    pickup_location: Vec3 | None = None
    pickup_station: str | None = None  # the pickup follows this station when it moves
    min_uavs: int = 1
    status: TaskStatus = TaskStatus.PENDING
    time_window: tuple[float, float] | None = None

    def __post_init__(self) -> None:
        if not 1 <= self.priority <= 5:
            raise ValueError(f"task {self.id}: priority must be in 1..5, got {self.priority}")


@dataclass(frozen=True)
class RotorParams:
    """Rotor aerodynamics for the Zeng et al. (2019) rotary-wing power model (PRD 8.5).

    The disc area is ``UAVSpec.rotor_disc_area_m2`` (all rotors combined).
    """

    profile_drag_coeff: float  # delta: blade profile drag coefficient
    solidity: float  # s: blade area / disc area
    tip_speed_mps: float  # U_tip
    induced_correction: float  # k: induced power correction (P_i = (1 + k) * ideal)
    fuselage_drag_ratio: float  # d0: parasite flat-plate area = d0 * s * A


@dataclass(frozen=True)
class FixedWingParams:
    """Wing aerodynamics for the simplified fixed-wing cruise model (PRD 8.5)."""

    wing_area_m2: float  # S
    cd0: float  # zero-lift drag coefficient
    oswald_e: float  # span efficiency
    aspect_ratio: float  # AR
    cl_max: float  # maximum lift coefficient (sets stall speed)
    prop_efficiency: float  # electrical -> thrust power in wing-borne flight


@dataclass(frozen=True)
class EnergyParams:
    """Energy-model and battery parameters of a UAV class (``energy_params`` in specs).

    An extension to PRD 7.1 (ADR 0006). ``fixed_wing`` is required when the class is
    fixed-wing; ``rotor`` then describes the VTOL lift rotors.
    """

    rotor: RotorParams
    drive_efficiency: float  # electrical -> rotor shaft power (motor + ESC)
    avionics_w: float  # flight controller, radios, GNSS
    sensor_power_w: float  # thermal camera / relay radio / gimbal
    peukert_k: float = 0.0  # eta_batt(P) = 1 - k * P / P_max
    max_c_rate: float = 10.0  # P_max = max_c_rate * battery_wh
    fixed_wing: FixedWingParams | None = None


@dataclass(frozen=True)
class UAVSpec:
    """Static parameters of a UAV class.

    ``mass_empty_kg`` includes the battery. ``energy_params`` is an extension to PRD 7.1
    (ADR 0006); the energy models require it.
    """

    cls: str
    mass_empty_kg: float
    max_payload_kg: float
    battery_wh: float
    cruise_speed: float
    max_speed: float
    climb_rate: float
    rotor_disc_area_m2: float
    n_rotors: int
    is_fixed_wing: bool
    capabilities: frozenset[Capability]
    comm_range_m: float
    sensor_footprint_m: float
    energy_params: EnergyParams | None = None


@dataclass
class UAVState:
    """Dynamic state of one UAV."""

    id: str
    spec: UAVSpec
    pos: Vec3
    vel: Vec3
    soc_wh: float
    payload_kg: float
    mode: UAVMode
    health: float = 1.0


@dataclass
class ChargingStation:
    """Fixed or mobile charging / battery-swap station.

    ``batteries`` (spare battery inventory, PRD 8.5) is an extension to PRD 7.1 (ADR 0004).
    ``None`` means the station cannot swap.
    """

    id: str
    pos: Vec3
    slots: int
    charge_power_w: float
    swap_time_s: float | None
    mobile: bool
    online: bool = True
    batteries: int | None = None


@dataclass(frozen=True)
class PlanStep:
    """One step of a UAV plan."""

    kind: PlanStepKind
    target_id: str | None
    waypoints: tuple[Vec3, ...]
    eta_start: float
    eta_end: float
    energy_wh: float
    soc_after_wh: float


@dataclass(frozen=True)
class UAVPlan:
    """Ordered steps for one UAV."""

    uav_id: str
    steps: tuple[PlanStep, ...]


@dataclass(frozen=True)
class Plan:
    """Fleet-wide plan produced by an allocator."""

    created_at: float
    algorithm: str
    uav_plans: Mapping[str, UAVPlan]
    unassigned_task_ids: frozenset[str]
    objective_value: float
    meta: Mapping[str, Any] = field(default_factory=dict)


class EventType(StrEnum):
    """Dynamic event types (PRD Section 7.2)."""

    TASK_ARRIVAL = "TASK_ARRIVAL"
    TASK_CANCEL = "TASK_CANCEL"
    PRIORITY_CHANGE = "PRIORITY_CHANGE"
    HAZARD_ADD = "HAZARD_ADD"
    HAZARD_UPDATE = "HAZARD_UPDATE"
    HAZARD_REMOVE = "HAZARD_REMOVE"
    UAV_FAILURE = "UAV_FAILURE"
    STATION_OFFLINE = "STATION_OFFLINE"
    STATION_ONLINE = "STATION_ONLINE"
    STATION_MOVE = "STATION_MOVE"
    COMM_BLACKOUT = "COMM_BLACKOUT"
    WIND_CHANGE = "WIND_CHANGE"


@dataclass
class Event:
    """A timestamped change to the world.

    ``payload`` is a plain dict (PRD 7.2); its shape per type is validated by
    ``uavsim.scenario.events``.
    """

    t: float
    type: EventType
    payload: dict[str, Any]
