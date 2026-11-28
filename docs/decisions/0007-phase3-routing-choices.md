# 0007: Phase 3 routing, deconfliction and Cost Oracle choices

- Status: accepted (D* Lite benchmark amended 2026-11-28, Phase 4; see below)
- Date: 2026-11-28
- PRD sections: §7, §9.4, §9.5, §10.1, §10.7, §11, §12, §14 Phase 3

## Context

PRD §9.4, §9.5, §10.1 and §10.7 specify the planners, coverage, smoothing, deconfliction
and the Cost Oracle. Several details are left open. As in ADR 0004 and ADR 0006, each item
takes the simplest option consistent with the PRD. The algorithms are in
`docs/algorithms.md` §3 (routing) and §4 (Cost Oracle).

## Decision

**Config keys (extend §11; all optional, with defaults)**
- `routing.vertical_res_m` (10): the grid's level spacing. `routing.obstacle_clearance_m`
  (10): horizontal and vertical clearance from buildings. `routing.risk_range_m` (150): the
  risk field falls linearly from 1 at the buffered hazard edge to 0 at this distance.
- `routing.coverage`: `overlap` 0.2, `survey_altitude_m` 90, `survey_speed_mps` (default:
  the class cruise speed), `sar_altitude_m` 60, `sar_speed_mps` 8. The sensor swath scales
  with altitude from `sensor_footprint_m`, which is the swath at the survey altitude.
- `routing.deconfliction`: `slot_s` 2, `wait_step_s` 10, `max_wait_s` 120.
- A new `cost:` section: `fidelity` (`fast`), `cache_size`, `region_size_m`,
  `default_detour`, `calibration_samples` and `min_region_samples`.

**Interfaces (extend §7 and §9.4)**
- `routing/base.py` is an addition to the §12 tree. It holds `PathPlanner`, `Path`,
  `PlanConstraints` and the planner registry, so that every planner module imports one
  base and none imports another.
- `PathPlanner.plan(start, goal, uav_spec, t, constraints)` raises `NoPathError` (a new
  `RoutingError`) when an endpoint is inside a hazard or a building, or when no path exists.
  It does not return an empty path. `DStarLite` adds `replan(start, t)` after `set_grid`.
- `CostOracle.query(uav_id, from, to, t, payload, fidelity)` returns
  `CostEstimate(time_s, energy_wh, risk, path_ref)`, as in §9.5. An unreachable leg returns
  infinite time and energy (`feasible == False`) rather than raising, so allocation loops
  can treat it as a cost. `as_leg_cost()` is the `EnergyManager` hook from ADR 0006.

**Airspace model**
- Planning uses a snapshot `VoxelGrid` (25 m × 25 m × 10 m), built from the world at one
  time. Hazards change by deriving a new grid (`with_hazards`, `with_wind`), so a planner
  never sees a half-updated world. Fire growth between snapshots is handled by replanning
  (Phase 6), not by time-dependent costs.
- A voxel is blocked if its closed box is within `obstacle_clearance_m` of a building, or
  within `hazard_buffer_m + 1 m` of a fire disc or an active NFZ prism. The 1 m margin
  makes "outside the buffer" strict. A segment between neighbouring free voxels therefore
  stays outside every buffered hazard. `segment_free` is stricter still: it also rejects a
  line that only touches a blocked voxel at a corner.
- Floods do not block flight (§8.3 says they affect ground access only). They do not
  appear in the grid key.

**Planners**
- PRM (listed in §9.4 as optional) is deferred. The three required planners are A*,
  Lazy Theta* and D* Lite, all on the same grid and cost.
- Theta* uses the unscaled A* heuristic. On the default map, its paths cost 3.4% less than
  A* grid paths (median), and its median latency equals A*'s.
- Smoothing is greedy shortcutting, which only accepts a shortcut that does not raise
  cost, then a clamped cubic B-spline. Every sampled spline piece must pass `segment_free`,
  otherwise the spline is refined by corner cutting or dropped.

**Coverage**
- Boustrophedon cells with sweep-angle search: polygon edge directions plus a 15° fan. The
  angle with the fewest lane pieces wins, with ties going to the shorter total lane length.
- The k-way split cuts one route at points that give each UAV an equal share of energy
  (length weighted by `1 / energy_per_m`). Each UAV gets one contiguous piece.

**Deconfliction**
- Priority order: the higher priority keeps its path. A lower-priority UAV in conflict
  tries the other altitude bands, nearest first, then waits at its start in
  `wait_step_s` steps up to `max_wait_s`. If neither clears the conflict, the path is
  booked anyway and returned as `unresolved`, so Phase 6 replanning can escalate it.
- Conflicts are found exactly, as the piecewise-linear minimum distance below
  `min_separation_m`. Cells and slots only pre-filter the candidate pairs.

**Cost Oracle**
- Fast mode: straight-line distance × a regional detour factor, with the mean wind along
  the line (5 samples) and a separate vertical term. The detour factor is fitted on the
  energy ratio `(E_exact − E_vertical) / E_horizontal`, so it also absorbs the climbs over
  obstacles that a straight line misses.
- Calibration takes the median ratio per `region_size_m` cell, falls back to the global
  median, and clamps to [0.5, 5]. It is evaluated on held-out pairs drawn from a different
  RNG stream.
- Cache key: fidelity, class, payload (0.01 kg), and both endpoints snapped to the voxel
  lattice. The cache is cleared when the grid key `(hazard_key, wind_epoch)` changes.

**Property test sampling**
- In the 1,000-pair hazard-avoidance test, 10% of endpoints are uniform anywhere on the
  map. The rest are in free voxels, or on open ground below one. 62% of the default map is
  building footprint, so fully uniform endpoints are mostly inside buildings, where
  `NoPathError` is the correct outcome and nothing about path safety is tested. The test
  requires at least 85% of pairs to give a path, so it cannot pass vacuously.

**D* Lite benchmark protocol (pending decision)**
- §14's "D* Lite replanning after a hazard insertion is ≥ 3× faster than full A* (median)"
  does not fix where the hazard appears. The benchmark measures three scenarios on 25
  default-map transits of 2 km or more, with the UAV 20% of the way along:
  - a fire placed on the route (`on_path`);
  - a fire within 1 km of the route (`near_route`);
  - an existing fire growing by 20 m (`growth`).
- D* Lite matches A*'s optimal cost in every case. It is not 3× faster in any scenario
  (ratios 0.4–1.4× across runs). The test records the numbers and marks the gate `xfail`,
  rather than passing silently or redefining the criterion. Whether to accept a different
  benchmark definition or keep optimising is the owner's call.

**Amendment (2026-11-28, Phase 4; owner decision: redefine the benchmark)**
- The §14 gate is measured on `off_route`: a 100-200 m fire centred 1.0-2.5 km from the
  remaining route of the same 25 transits, and at least 1 km from it. The test asserts a
  median speed-up of at least 3× (scaled by `UAVSIM_PERF_SCALE`), with every replan equal to
  A*'s optimal cost.
- Measured: 5.3-5.8× over three runs (D* about 9 ms vs A* about 50 ms). `off_route_growth`
  (that fire grows by 20 m): 7.0-7.2×.
- `on_path`, `near_route` and `growth` are still measured and reported, not gated
  (0.4-1.0×). This matches where incremental search pays off: a change far from the
  search front. A fire on the route is replanned with Theta* or A* (the default
  planner), at no cost in correctness.
- A small fire 300-1000 m from the route gave 3.1-3.3×. It was not chosen: that is too
  close to the threshold for a stable gate on a machine whose timings vary by about 2×.

## Consequences

- The §11 example configs validate unchanged.
- Phase 4 (simulation engine) owns the grid lifecycle: rebuild or derive the grid on
  hazard and wind events, and call `planner.set_grid` / `oracle.set_grid`.
- Phase 5 allocation calls `CostOracle.query` in fast mode, and exact mode for final plans.
- If D* Lite cannot reach the §14 target, Phase 6 can use `astar_3d` or `theta_star_3d`
  for replans at no correctness cost. The default config already uses `theta_star_3d`.
