# 0004: Phase 1 schema extensions and world-model simplifications

- Status: accepted
- Date: 2026-11-28
- PRD sections: §3, §7.1, §9.2, §9.10, §11, §12

## Context

Phase 1 implements the domain model, config schema and world. The PRD leaves several points
open or only gives excerpts. Each item below takes the simplest option consistent with the PRD.

## Decision

**Where things live**
- Pydantic config models go in `core/config.py`. §12 lists no config module, and `core/` is
  checked with mypy `--strict`.
- Scenario schemas and event-payload models go in `scenario/loader.py`. The event queue and the
  stochastic generators go in `scenario/events.py`.

**Additions to §7.1 entities**
- `Task.time_window: tuple[float, float] | None`. RELAY tasks have a `window` in the §11
  scenario excerpt, but §7.1 has no field for it.
- `ChargingStation.batteries: int | None` is the swap inventory (§8.5 "track inventory"; §11
  `batteries:`).
- `TaskType`, `Capability`, `TaskStatus` and `EventType` are `StrEnum`s. They behave the same as
  §7.1's `(str, Enum)`.

**Config (§11)**
- Algorithm names (`routing.planner`, `allocation.algorithm`, `energy.model`, `energy.policy`)
  are plain strings. They are checked against the strategy registries once those exist, so a new
  algorithm needs no schema change. Fixed vocabularies (`reserve_policy`, `coordination.mode`,
  `comm.model`) are `Literal`s.
- New keys, all with defaults, so the §11 example validates unchanged:
  `city_generator.park_fraction`, `wind.correlation_time_s`, `wind.cell_size_m` and
  `comm.path_loss_exponent`.
- `uav_specs.yaml` has the shape `classes: {CLS: {...UAVSpec fields...}}`. Phase 1 ships PRD §3.4
  values plus placeholder physics, which Phase 2 calibrates.
- Relative paths in the config resolve against the current working directory (the repo root).

**Scenario (§11 excerpt)**
- New top-level `zones:` with `collapsed` (with `survivor_prior`), `floods`, `nfz` and `fires`.
  These are the §3.2 environment elements, which the excerpt does not show.
- Defaults when a task omits them:
  - `required_caps`: taken from the §3.3 table.
  - `soft_deadline`: the window end for RELAY, otherwise release + 30 min.
  - `duration_est`: area ÷ (swath × speed) at nominal 60 m × 15 m/s for SURVEY; 40 m × 8 m/s
    + 60 s for SAR; window length for RELAY; 30 s for DELIVERY, 120 s for ASSESS, 60 s for
    CONFIRM.
- The CONFIRM tasks at T+15 min are scripted `TASK_ARRIVAL` events. The sensor model can also
  spawn them, but in Phase 1 nothing flies yet.
- The narrative's "charging station #2" is `S1`, as in the §11 excerpt.
- The random generator supports ASSESS, DELIVERY and SURVEY, the types in the §11 example.
- Stochastic events are drawn once, at engine start, from named RNG streams. A seed therefore
  fixes the whole timeline.
- `TASK_CANCEL` removes the task from the planner view. `TaskStatus` has no CANCELLED value.

**World model**
- Fires block every altitude, since smoke rises. NFZs are prisms. Floods do not block flight;
  they affect ground assets only.
- Comm links:
  - UAV–UAV: range is the weaker radio, `min(comm_range)`.
  - UAV–station: range is `gcs_range_m`.
  - Station–station: not modelled.
  - A blackout cuts UAV–station links inside its region but keeps the UAV mesh. That is what
    lets decentralized mode take over at T+45.
- Packet loss: `base + (1 − base) / (1 + exp(margin_dB / 3))`, with margin
  `10·n·log10(range / d)`. Packets are not dropped yet; that is Phase 6 messaging.
- Wind: an Ornstein–Uhlenbeck process per 1 km grid cell and altitude band, with a 1/7
  power-law shear.
- Ground elevation is flat (0 m). The height map is buildings only, and GeoTIFF import is
  deferred.

## Consequences

- The §11 examples load unchanged. Every addition is optional, with a default.
- The Phase 5 registries must validate the algorithm-name strings.
- Phase 2 replaces the placeholder UAV physics and documents it in `docs/algorithms.md`.
