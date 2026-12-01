"""Pydantic models for the run configuration (PRD Section 11).

Every model forbids unknown keys, so a typo fails loudly instead of being ignored.
Algorithm names (``routing.planner``, ``allocation.algorithm``, ``energy.model`` and
``energy.policy``) are plain strings here; they are checked against the strategy
registries when those are built (ADR 0004).
"""

from itertools import pairwise
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from uavsim.core.errors import ConfigError
from uavsim.core.types import (
    Capability,
    EnergyParams,
    FixedWingParams,
    RotorParams,
    UAVSpec,
)

PosFloat = Annotated[float, Field(gt=0)]
NonNegFloat = Annotated[float, Field(ge=0)]
Fraction = Annotated[float, Field(gt=0, le=1)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SimConfig(_Model):
    """``sim:`` section."""

    seed: Annotated[int, Field(ge=0)] = 42
    dt_s: PosFloat = 1.0
    duration_s: PosFloat = 5400.0
    realtime_factor: NonNegFloat = 0.0
    # Extensions (ADR 0009): how often the engine refreshes the planning grid's hazards
    # and wind. Hazard events and no-fly-zone activations also refresh it at once.
    grid_refresh_s: PosFloat = 60.0
    wind_refresh_s: PosFloat = 300.0

    @model_validator(mode="after")
    def _dt_fits(self) -> Self:
        if self.dt_s > self.duration_s:
            raise ValueError(f"dt_s ({self.dt_s}) must not exceed duration_s ({self.duration_s})")
        return self


class CityGenConfig(_Model):
    """``world.city_generator:`` section."""

    block_size_m: PosFloat = 200.0
    street_width_m: PosFloat = 30.0
    max_building_m: PosFloat = 120.0
    park_fraction: Annotated[float, Field(ge=0, lt=1)] = 0.08

    @model_validator(mode="after")
    def _street_fits(self) -> Self:
        if self.street_width_m >= self.block_size_m:
            raise ValueError(
                f"street_width_m ({self.street_width_m}) must be smaller than "
                f"block_size_m ({self.block_size_m})"
            )
        return self


class WindConfig(_Model):
    """``world.wind:`` section."""

    mean_mps: tuple[float, float] = (3.0, 1.0)
    turbulence_sigma: NonNegFloat = 1.0
    update_period_s: PosFloat = 60.0
    correlation_time_s: PosFloat = 600.0
    cell_size_m: PosFloat = 1000.0


class CommConfig(_Model):
    """``world.comm:`` section."""

    model: Literal["log_distance", "unit_disk"] = "log_distance"
    gcs_range_m: PosFloat = 5000.0
    packet_loss_base: Annotated[float, Field(ge=0, lt=1)] = 0.02
    path_loss_exponent: PosFloat = 2.7
    # Extension (ADR 0013): false ignores COMM_BLACKOUT events (no-blackout reference runs).
    blackouts: bool = True


class WorldConfig(_Model):
    """``world:`` section."""

    size_m: tuple[PosFloat, PosFloat] = (10000.0, 10000.0)
    altitude_bands_m: tuple[PosFloat, ...] = (30.0, 60.0, 90.0, 120.0, 150.0)
    grid_res_m: PosFloat = 25.0
    city_generator: CityGenConfig = CityGenConfig()
    wind: WindConfig = WindConfig()
    comm: CommConfig = CommConfig()

    @field_validator("altitude_bands_m")
    @classmethod
    def _bands_increasing(cls, v: tuple[float, ...]) -> tuple[float, ...]:
        if len(v) == 0:
            raise ValueError("at least one altitude band is required")
        if any(b <= a for a, b in pairwise(v)):
            raise ValueError(f"altitude bands must be strictly increasing, got {list(v)}")
        return v

    @model_validator(mode="after")
    def _grid_fits(self) -> Self:
        if self.grid_res_m > min(self.size_m):
            raise ValueError(
                f"grid_res_m ({self.grid_res_m}) must not exceed the world size {self.size_m}"
            )
        return self


class FleetEntry(_Model):
    """One ``fleet:`` item: ``count`` UAVs of class ``cls`` starting at station ``base``."""

    cls: str
    count: Annotated[int, Field(ge=1)]
    base: str


class StationConfig(_Model):
    """One ``stations:`` item."""

    id: str
    pos: tuple[float, float, float]
    slots: Annotated[int, Field(ge=1)]
    charge_power_w: PosFloat
    swap_time_s: PosFloat | None = None
    batteries: Annotated[int, Field(ge=0)] | None = None
    mobile: bool = False

    @model_validator(mode="after")
    def _swap_needs_batteries(self) -> Self:
        if self.batteries is not None and self.swap_time_s is None:
            raise ValueError(
                f"station {self.id}: 'batteries' is set but 'swap_time_s' is null; "
                "set swap_time_s for a swap-capable station or remove batteries"
            )
        return self


class EnergyConfig(_Model):
    """``energy:`` section."""

    model: str = "rotary_zeng2019"
    usable_fraction: Fraction = 0.9
    reserve_policy: Literal["static", "dynamic"] = "dynamic"
    reserve_static_frac: Annotated[float, Field(ge=0, lt=1)] = 0.20
    reserve_safety_factor: Annotated[float, Field(ge=1)] = 1.3
    # Extension (ADR 0006): the "+ margin" of the dynamic reserve, as a fraction of capacity.
    reserve_margin_frac: Annotated[float, Field(ge=0, lt=1)] = 0.05
    policy: str = "queue_aware"
    partial_charging: bool = True
    # Extensions (ADR 0010): the ReactiveThreshold trigger, and the most charging stops the
    # predictive / queue-aware search inserts into one route.
    reactive_threshold_frac: Annotated[float, Field(gt=0, lt=1)] = 0.20
    max_charge_stops: Annotated[int, Field(ge=1, le=3)] = 2


class CostWeights(_Model):
    """``routing.cost_weights:``."""

    time: NonNegFloat = 1.0
    energy: NonNegFloat = 0.5
    risk: NonNegFloat = 2.0


class CoverageConfig(_Model):
    """``routing.coverage:`` (extension, ADR 0007). SAR flies lower and slower (PRD 10.7)."""

    overlap: Annotated[float, Field(ge=0, lt=1)] = 0.2
    survey_altitude_m: PosFloat = 90.0
    survey_speed_mps: PosFloat | None = None  # None = the UAV's cruise speed
    sar_altitude_m: PosFloat = 60.0
    sar_speed_mps: PosFloat = 8.0


class DeconflictionConfig(_Model):
    """``routing.deconfliction:`` (extension, ADR 0007)."""

    slot_s: PosFloat = 2.0
    wait_step_s: PosFloat = 10.0
    max_wait_s: NonNegFloat = 120.0


class RoutingConfig(_Model):
    """``routing:`` section.

    ``vertical_res_m``, ``obstacle_clearance_m``, ``risk_range_m``, ``coverage`` and
    ``deconfliction`` extend PRD 11 (ADR 0007); ``nfz_lookahead_s`` extends it in ADR 0009.
    """

    planner: str = "theta_star_3d"
    # Extension (ADR 0020): planner for in-flight route repair when hazards change (PRD
    # Phase 7 task 2). D* Lite reuses its search tree while the goal stays the same.
    repair_planner: str = "dstar_lite"
    repair_searches: Annotated[int, Field(ge=1)] = 1  # LRU; each pins an old grid (ADR 0020)
    cost_weights: CostWeights = CostWeights()
    hazard_buffer_m: NonNegFloat = 50.0
    min_separation_m: PosFloat = 15.0
    smoothing: bool = True
    vertical_res_m: PosFloat = 10.0
    obstacle_clearance_m: NonNegFloat = 10.0
    risk_range_m: NonNegFloat = 150.0
    nfz_lookahead_s: NonNegFloat = 600.0
    coverage: CoverageConfig = CoverageConfig()
    deconfliction: DeconflictionConfig = DeconflictionConfig()


class CostConfig(_Model):
    """``cost:`` section, the Cost Oracle (extension, ADR 0007)."""

    fidelity: Literal["fast", "exact"] = "fast"
    cache_size: Annotated[int, Field(ge=1)] = 100_000
    region_size_m: PosFloat = 2500.0
    default_detour: Annotated[float, Field(ge=1)] = 1.1
    calibration_samples: Annotated[int, Field(ge=1)] = 200
    min_region_samples: Annotated[int, Field(ge=1)] = 5


class AlnsConfig(_Model):
    """``allocation.alns:``."""

    improve_budget_ms: PosFloat = 500.0
    iterations_per_tick: Annotated[int, Field(ge=1)] = 50
    swap_threshold: NonNegFloat = 0.02
    # Extensions (ADR 0010): destroy size, simulated annealing and operator adaptation.
    destroy_frac: tuple[Fraction, Fraction] = (0.1, 0.3)
    start_temp_frac: NonNegFloat = 0.01
    cooling: Annotated[float, Field(gt=0, le=1)] = 0.95
    scores: tuple[NonNegFloat, NonNegFloat, NonNegFloat] = (33.0, 9.0, 13.0)
    reaction: Fraction = 0.1

    @model_validator(mode="after")
    def _destroy_range(self) -> Self:
        lo, hi = self.destroy_frac
        if lo > hi:
            raise ValueError(f"alns.destroy_frac: {lo} > {hi}")
        return self


class MilpConfig(_Model):
    """``allocation.milp:`` (extension, ADR 0010): CP-SAT validation model."""

    time_limit_s: PosFloat = 60.0
    time_step_s: PosFloat = 10.0
    charge_copies: Annotated[int, Field(ge=0, le=3)] = 2
    workers: Annotated[int, Field(ge=1)] = 8
    max_uavs: Annotated[int, Field(ge=1)] = 5
    max_tasks: Annotated[int, Field(ge=1)] = 12


class CbbaConfig(_Model):
    """``allocation.cbba:``."""

    max_bundle: Annotated[int, Field(ge=1)] = 5
    # ADR 0013: PRD 11 shows 50; CBBA needs up to ~tasks x diameter rounds, and 13 UAVs /
    # 60 tasks took 46-53 rounds, so the budget is 120.
    max_rounds: Annotated[int, Field(ge=1)] = 120
    # Extensions (ADR 0013): message model and the energy-aware CBBA switches.
    round_s: PosFloat = 0.1
    latency_per_hop_s: NonNegFloat = 0.05
    extra_drop: Annotated[float, Field(ge=0, le=1)] = 0.0
    bid_warping: bool = True
    reservation_consensus: bool = True


class ObjectiveWeights(_Model):
    """``allocation.objective_weights:`` (PRD 8.3)."""

    alpha_energy: NonNegFloat = 0.001
    beta_wait: NonNegFloat = 0.01
    gamma_late: NonNegFloat = 0.005
    switch_penalty: NonNegFloat = 0.5
    # Extension (ADR 0010): half-life of a priority-5 task's reward. Lower priorities decay
    # proportionally slower: lambda_p = ln 2 / half_life * w_p / w_max.
    discount_half_life_s: PosFloat = 1800.0
    # Extension (ADR 0010): an unassigned task is charged the lateness it would have if it
    # ended ``horizon_s`` after the planning time, so serving it late beats not serving it.
    horizon_s: PosFloat = 3600.0


class AllocationConfig(_Model):
    """``allocation:`` section."""

    algorithm: str = "energy_aware_insertion"
    regret_k: Annotated[int, Field(ge=1)] = 3
    alns: AlnsConfig = AlnsConfig()
    cbba: CbbaConfig = CbbaConfig()
    objective_weights: ObjectiveWeights = ObjectiveWeights()
    priority_weight_base: Annotated[float, Field(gt=1)] = 2.0
    # Extension (ADR 0009): exact (path-planned) candidate builds per UAV per round.
    max_exact_tries: Annotated[int, Field(ge=1)] = 3
    # Extensions (ADR 0010): most tasks one route may hold, and the MILP model.
    max_route_tasks: Annotated[int, Field(ge=1)] = 3
    milp: MilpConfig = MilpConfig()


class CoordinationConfig(_Model):
    """``coordination:`` section."""

    mode: Literal["centralized", "decentralized", "hybrid"] = "hybrid"
    lost_link_timeout_s: PosFloat = 30.0
    relay_planning: bool = True
    disconnection_threshold_s: PosFloat = 120.0
    # Extensions (ADR 0013): allocator of disconnected groups, and relay planning (PRD 10.8).
    decentralized_algorithm: str = "energy_aware_cbba"
    relay_horizon_s: PosFloat = 600.0
    relay_sample_s: PosFloat = 30.0
    relay_shift_s: PosFloat = 900.0
    relay_priority: Annotated[int, Field(ge=1, le=5)] = 4
    relay_period_s: PosFloat = 60.0
    relay_altitude_m: PosFloat = 120.0
    relay_dedup_m: PosFloat = 500.0
    # Extension (ADR 0013): UAVs with comm_relay are planned for RELAY tasks only, so they
    # are free when a relay is needed (busy plans are never changed, ADR 0010 Q2).
    relay_role: bool = False


class ReplanningConfig(_Model):
    """``replanning:`` section."""

    batch_interval_s: PosFloat = 30.0
    replan_budget_ms: PosFloat = 2000.0
    soc_deviation_threshold: Fraction = 0.10
    min_dwell_s: NonNegFloat = 20.0
    # Extensions (ADR 0020): replanning manager settings the PRD leaves open.
    urgent_priority: Annotated[int, Field(ge=1, le=5)] = 4  # new tasks at or above: now
    eta_deviation_s: PosFloat = 120.0  # a task finished this much early/late: repair
    escalation_threshold: Fraction = 0.10  # unassigned share of at-stake weight: full
    local_insert_uavs: Annotated[int, Field(ge=0)] = 3  # busy UAVs offered a new task
    # False: only idle UAVs are ever replanned (the Phase 4-6 behaviour, ADR 0010 Q2).
    busy_replanning: bool = True


class AgentsConfig(_Model):
    """``agents:`` section: UAV execution and local safety reflexes (extension, ADR 0009).

    PRD 9.9 gives the emergency factor (1.2) and the minimum separation
    (``routing.min_separation_m``); the other values are engineering choices.
    """

    max_accel_mps2: PosFloat = 3.0
    emergency_factor: Annotated[float, Field(ge=1)] = 1.2
    reflex_period_s: PosFloat = 5.0
    collision_distance_m: PosFloat = 5.0
    avoid_lookahead_s: PosFloat = 6.0
    avoid_step_m: PosFloat = 20.0
    avoid_hold_s: NonNegFloat = 15.0
    sar_scan_interval_s: PosFloat = 300.0
    pad_spacing_m: PosFloat = 25.0
    departure_interval_s: NonNegFloat = 10.0
    route_check_buffer_frac: Annotated[float, Field(ge=0, le=1)] = 0.5


class LoggingConfig(_Model):
    """``logging:`` section."""

    out_dir: Path = Path("runs/")
    tick_log_every_s: PosFloat = 1.0
    save_plans: bool = True


class Config(_Model):
    """Root run configuration (``configs/default.yaml``)."""

    sim: SimConfig = SimConfig()
    world: WorldConfig = WorldConfig()
    fleet: tuple[FleetEntry, ...]
    uav_specs_file: Path
    stations: tuple[StationConfig, ...]
    energy: EnergyConfig = EnergyConfig()
    routing: RoutingConfig = RoutingConfig()
    cost: CostConfig = CostConfig()
    allocation: AllocationConfig = AllocationConfig()
    coordination: CoordinationConfig = CoordinationConfig()
    replanning: ReplanningConfig = ReplanningConfig()
    agents: AgentsConfig = AgentsConfig()
    scenario: Path
    logging: LoggingConfig = LoggingConfig()

    @model_validator(mode="after")
    def _cross_refs(self) -> Self:
        ids = [s.id for s in self.stations]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"duplicate station ids: {dupes}")
        if not ids:
            raise ValueError("at least one station is required")
        for entry in self.fleet:
            if entry.base not in ids:
                raise ValueError(
                    f"fleet entry {entry.cls}: base '{entry.base}' is not a station id "
                    f"(known: {ids})"
                )
        sx, sy = self.world.size_m
        for s in self.stations:
            if not (0 <= s.pos[0] <= sx and 0 <= s.pos[1] <= sy):
                raise ValueError(
                    f"station {s.id}: pos {list(s.pos)} is outside the world [0,{sx}]x[0,{sy}]"
                )
        if not self.fleet:
            raise ValueError("fleet must contain at least one entry")
        return self


class RotorParamsConfig(_Model):
    """``energy_params.rotor``: Zeng et al. (2019) rotor parameters."""

    profile_drag_coeff: PosFloat
    solidity: Fraction
    tip_speed_mps: PosFloat
    induced_correction: NonNegFloat
    fuselage_drag_ratio: NonNegFloat

    def to_params(self) -> RotorParams:
        """Convert to the hot-path dataclass."""
        return RotorParams(**self.model_dump())


class FixedWingParamsConfig(_Model):
    """``energy_params.fixed_wing``: wing parameters for fixed-wing cruise."""

    wing_area_m2: PosFloat
    cd0: PosFloat
    oswald_e: Fraction
    aspect_ratio: PosFloat
    cl_max: PosFloat
    prop_efficiency: Fraction

    def to_params(self) -> FixedWingParams:
        """Convert to the hot-path dataclass."""
        return FixedWingParams(**self.model_dump())


class EnergyParamsConfig(_Model):
    """``energy_params`` of a UAV class (ADR 0006; sources in docs/algorithms.md)."""

    rotor: RotorParamsConfig
    drive_efficiency: Fraction
    avionics_w: NonNegFloat
    sensor_power_w: NonNegFloat = 0.0
    peukert_k: Annotated[float, Field(ge=0, lt=0.5)] = 0.0
    max_c_rate: PosFloat = 10.0
    fixed_wing: FixedWingParamsConfig | None = None

    def to_params(self) -> EnergyParams:
        """Convert to the hot-path dataclass."""
        return EnergyParams(
            rotor=self.rotor.to_params(),
            drive_efficiency=self.drive_efficiency,
            avionics_w=self.avionics_w,
            sensor_power_w=self.sensor_power_w,
            peukert_k=self.peukert_k,
            max_c_rate=self.max_c_rate,
            fixed_wing=self.fixed_wing.to_params() if self.fixed_wing else None,
        )


class UAVSpecConfig(_Model):
    """One UAV class in ``configs/uav_specs.yaml``.

    ``energy_params`` is optional here so that a spec can be validated on its own, but the
    energy models raise ``EnergyModelError`` for a class without it.
    """

    mass_empty_kg: PosFloat
    max_payload_kg: NonNegFloat
    battery_wh: PosFloat
    cruise_speed: PosFloat
    max_speed: PosFloat
    climb_rate: PosFloat
    rotor_disc_area_m2: PosFloat
    n_rotors: Annotated[int, Field(ge=1)]
    is_fixed_wing: bool
    capabilities: frozenset[Capability]
    comm_range_m: PosFloat
    sensor_footprint_m: PosFloat
    energy_params: EnergyParamsConfig | None = None

    @model_validator(mode="after")
    def _speeds(self) -> Self:
        if self.cruise_speed > self.max_speed:
            raise ValueError(
                f"cruise_speed ({self.cruise_speed}) must not exceed max_speed ({self.max_speed})"
            )
        return self

    @model_validator(mode="after")
    def _wing_params(self) -> Self:
        ep = self.energy_params
        if ep is not None and self.is_fixed_wing and ep.fixed_wing is None:
            raise ValueError(
                "is_fixed_wing is true, so energy_params.fixed_wing must be given "
                "(wing_area_m2, cd0, oswald_e, aspect_ratio, cl_max, prop_efficiency)"
            )
        if ep is not None and not self.is_fixed_wing and ep.fixed_wing is not None:
            raise ValueError("energy_params.fixed_wing is set but is_fixed_wing is false")
        return self

    def to_spec(self, cls: str) -> UAVSpec:
        """Convert to the hot-path ``UAVSpec`` dataclass."""
        return UAVSpec(
            cls=cls,
            mass_empty_kg=self.mass_empty_kg,
            max_payload_kg=self.max_payload_kg,
            battery_wh=self.battery_wh,
            cruise_speed=self.cruise_speed,
            max_speed=self.max_speed,
            climb_rate=self.climb_rate,
            rotor_disc_area_m2=self.rotor_disc_area_m2,
            n_rotors=self.n_rotors,
            is_fixed_wing=self.is_fixed_wing,
            capabilities=self.capabilities,
            comm_range_m=self.comm_range_m,
            sensor_footprint_m=self.sensor_footprint_m,
            energy_params=self.energy_params.to_params() if self.energy_params else None,
        )


class UAVSpecsFile(_Model):
    """``configs/uav_specs.yaml``: a mapping from class code to spec."""

    classes: dict[str, UAVSpecConfig]

    def specs(self) -> dict[str, UAVSpec]:
        """All classes as ``UAVSpec`` objects keyed by class code."""
        return {cls: c.to_spec(cls) for cls, c in self.classes.items()}


def format_validation_error(err: ValidationError, source: str) -> str:
    """Render a Pydantic error as one actionable line per problem.

    Example: ``world.altitude_bands_m: altitude bands must be strictly increasing, got
    [30.0, 30.0]``.
    """
    lines = [f"{source}: {err.error_count()} problem(s)"]
    for e in err.errors():
        loc = ".".join(str(p) for p in e["loc"]) or "<root>"
        msg = e["msg"].removeprefix("Value error, ")
        if e["type"] == "extra_forbidden":
            msg = "unknown key (check spelling; it is not part of the schema)"
        elif e["type"] == "missing":
            msg = "required key is missing"
        lines.append(f"  {loc}: {msg}")
    return "\n".join(lines)


def read_yaml(path: Path) -> object:
    """Read a YAML file, raising ``ConfigError`` with the path on failure."""
    if not path.is_file():
        raise ConfigError(f"{path}: file not found")
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from exc


def parse_config(data: object, source: str = "<config>") -> Config:
    """Validate a parsed YAML mapping into a ``Config``."""
    if not isinstance(data, dict):
        raise ConfigError(f"{source}: top level must be a mapping, got {type(data).__name__}")
    try:
        return Config.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(format_validation_error(exc, source)) from exc


def load_config(path: str | Path, base_dir: str | Path | None = None) -> Config:
    """Load and validate a run config.

    Relative ``uav_specs_file`` and ``scenario`` paths are resolved against ``base_dir``
    (default: the current working directory, i.e. the repo root).
    """
    p = Path(path)
    cfg = parse_config(read_yaml(p), str(p))
    base = Path(base_dir) if base_dir is not None else Path.cwd()
    return cfg.model_copy(
        update={
            "uav_specs_file": _resolve(cfg.uav_specs_file, base),
            "scenario": _resolve(cfg.scenario, base),
        }
    )


def load_uav_specs(path: str | Path) -> dict[str, UAVSpec]:
    """Load ``uav_specs.yaml`` into ``UAVSpec`` objects keyed by class code."""
    p = Path(path)
    data = read_yaml(p)
    try:
        return UAVSpecsFile.model_validate(data).specs()
    except ValidationError as exc:
        raise ConfigError(format_validation_error(exc, str(p))) from exc


def check_fleet_classes(cfg: Config, specs: dict[str, UAVSpec]) -> None:
    """Raise ``ConfigError`` if a fleet entry names a class missing from the specs file."""
    missing = sorted({e.cls for e in cfg.fleet} - specs.keys())
    if missing:
        raise ConfigError(
            f"fleet uses UAV classes {missing} that are not defined in {cfg.uav_specs_file} "
            f"(defined: {sorted(specs)})"
        )


def _resolve(p: Path, base: Path) -> Path:
    return p if p.is_absolute() else base / p


def fleet_uav_ids(cfg: Config) -> list[tuple[str, str, str]]:
    """Expand ``fleet`` into ``(uav_id, cls, base)`` triples.

    IDs are ``<CLS>-<NN>`` numbered from 01 per class in fleet order, e.g. ``SCOUT-03``.
    """
    counters: dict[str, int] = {}
    out: list[tuple[str, str, str]] = []
    for entry in cfg.fleet:
        for _ in range(entry.count):
            counters[entry.cls] = counters.get(entry.cls, 0) + 1
            out.append((f"{entry.cls}-{counters[entry.cls]:02d}", entry.cls, entry.base))
    return out
