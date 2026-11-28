# Phase 1: Core types, config and world model

Date: 2026-11-28

## What was built

**`core/`**
- `types.py`: all §7.1 entities and the §7.2 `Event` / `EventType`.
- `geometry.py`:
  - 2D and 3D distances, path length.
  - Validated polygons, circles, buffers.
  - Point-in-polygon, segment–polygon and segment–prism intersection.
- `rng.py`: `RNGFactory` with named streams (SeedSequence keyed by the CRC32 of the name). The
  only place a `Generator` is built.
- `clock.py`: tick-based `SimClock`, with no float drift.
- `errors.py`: the `UavsimError` hierarchy.
- `config.py`: Pydantic v2 models for every §11 section, plus `uav_specs.yaml`.
  - Unknown keys are rejected.
  - Cross-field checks: fleet bases, duplicate or out-of-bounds stations, swap inventory,
    altitude bands, street vs. block size.
  - Errors print one line per problem (`world.altitude_bands_m: ...`) with the file name.

**`world/`**
- `city_gen.py`: procedural Manhattan grid. Each block is 1 or 4 lots, or a park. Buildings are
  taller downtown (lognormal, capped at `max_building_m`) and rasterised to the 25 m height
  map. The default city has 5,615 buildings and builds in about 0.1 s.
- `map_layer.py`: height and occupancy queries, and segment clearance.
- `hazards.py`:
  - Fires grow and drift with the wind.
  - Floods expand continuously, and an update rebases them.
  - NFZs are time-windowed prisms.
  - Point and segment blocking checks, with buffers.
- `wind.py`: OU-process grid per altitude band, 1/7 power-law shear, `WIND_CHANGE` support.
- `comm.py`: per-tick `networkx` graph.
  - Range-limited links, with log-distance packet loss on each edge.
  - Blackouts cut infrastructure links but keep the UAV mesh.
- `sensors.py`: SAR detection probability `P_d(alt, speed, thermal, prior)` and false alarms.
  A hit spawns a critical CONFIRM task.
- `world.py`: `World.apply(event)` handles all 12 event types. `step()` advances wind,
  hazards, timers and the comm graph.
  - `snapshot()` returns a deep-copied, read-only `WorldSnapshot`: mapping proxies, a frozen
    graph and a read-only wind grid.
  - `snapshot().to_bytes()` / `.hash()` give the canonical JSON encoding and its SHA-256.

**`scenario/`**
- `loader.py`: scenario schema (zones, tasks, generators, events), per-event-type payload
  validation, `task_from_spec`, and `check_scenario`, which cross-references stations, UAVs,
  tasks, hazards and world bounds.
- `events.py`: `EventEngine`, a stable time-ordered heap. Scripted events are merged with
  seeded Poisson task arrivals and MTBF UAV failures.

**Data**
- `configs/default.yaml`: the §11 example.
- `configs/uav_specs.yaml`: §3.4 classes with placeholder physics.
- `scenarios/earthquake_city_default.yaml`:
  - 30 initial tasks: 16 district surveys, 5 SAR, 4 relays, 5 assessments.
  - 4 medical deliveries at T+20.
  - 5 collapse zones, 2 floods, 2 NFZs (one time-windowed), 1 initial fire.
  - Every §3.5 event: fire #2 at T+10, 3 CONFIRMs at T+15, S1 offline at T+30, SCOUT-03
    failure at T+35, flood expansion and M1 relocation at T+40, NE blackout at T+45.

**CLI and figures**
- `uavsim plot-world [--config] [--scenario] [--t] [--seed] [--out]` renders the debug map and
  prints the snapshot hash. It is unstyled; see ADR 0005.
- Outputs:
  - `runs/phase1_world.png` (t = 0)
  - `runs/phase1_world_t2700.png` (T+45 min: both fires, expanded floods, active corridor NFZ,
    S1 offline, M1 moved, NE blackout)

## Acceptance criteria

| Criterion | Evidence |
|---|---|
| Same seed ⇒ byte-identical world snapshot hash | `test_world.py::test_same_seed_byte_identical_snapshot` compares `to_bytes()` after 3,000 s of events. Also checked across processes: two separate `uavsim plot-world` runs both printed `snapshot=c05ae87b01cdd81b` (t=0) and `38874ced10523d60` (t=2700). `test_different_seed_different_snapshot` covers the converse. |
| Hazards change over time according to config | `test_world.py::test_hazards_change_over_time`: fire radius = r0 + growth·t, drift with wind, fire #2 ignites at exactly t=600, corridor NFZ activates at 1200, flood grows after the T+40 update. Unit tests are in `test_hazards.py` (7). |
| Comm graph changes with distance and blackout | `test_world.py::test_comm_graph_changes_with_distance` and `::test_comm_graph_changes_with_blackout` (infrastructure link cut at T+45, mesh kept, restored after 900 s). Unit tests are in `test_wind_comm_sensors.py`. |
| ≥ 20 geometry + config-validation tests | 21 geometry unit tests + 3 Hypothesis property tests + 28 config tests = 52 |

## Gate results

```
uv run ruff check .            All checks passed!
uv run ruff format --check .   49 files already formatted
uv run mypy src/uavsim         Success: no issues found in 36 source files (strict on core/)
uv run pytest -q               125 passed in 8.19s
coverage                       96% overall (core 94–100%, world 89–100%, scenario 94–100%)
```

The frontend is unchanged in this phase, so frontend lint, tests and `impeccable detect` were
not re-run.

## Deviations from the PRD

All are recorded in ADR 0004 (schema extensions and world simplifications) and ADR 0005
(unstyled debug plot). In short:

- Additions to §7.1: `Task.time_window` and `ChargingStation.batteries`.
- New scenario `zones:` section.
- Pydantic config models live in `core/config.py`.
- Algorithm names are free strings, to be validated by the registries later.
- `configs/uav_specs.yaml` was created in Phase 1, not Phase 2, because the world needs
  `UAVSpec`. Phase 2 calibrates it.
- Dev dependencies added: `types-shapely` and `types-networkx`, for mypy `--strict`.

## Bugs found by tests

- GEOS returns an empty polygon when buffering by a subnormal distance (for example 5e-248),
  which would make a hazard vanish. Hypothesis found it. `geometry.buffer_polygon` now treats
  margins under 1 µm as a no-op, and `hazards.py` routes every buffer through it.

## Open issues

- The debug plot's default colour cycle wraps, so some legend entries share a colour. Impeccable
  restyles it in Phase 8 (ADR 0005).
- The sensor model and the hazard growth have placeholder constants and no growth noise; they
  have no calibration source yet.
- GeoTIFF height-map import (§9.2) is not implemented. The synthetic city is used instead.
- Random UAV failures (MTBF 20,000 s, 13 UAVs, 90 min) produce about 3 extra failures per run on
  top of the scripted SCOUT-03 failure. This follows the PRD, but it makes runs noisier.
  Experiments may want `mtbf_s: null`.
