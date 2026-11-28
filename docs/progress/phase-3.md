# Phase 3: Routing and the Cost Oracle

Date: 2026-11-28

## What was built

**`routing/`** (strict mypy; the algorithms are in `docs/algorithms.md` §3)
- `grid.py`: `VoxelGrid`, 25 m × 25 m × 10 m with padded flat arrays.
  - Conservative blocking for buildings, fires and NFZs (with clearance or buffer).
  - Wind sampled per voxel, and an EDT-based risk field.
  - Per-class `CostProfile`s with incremental reuse.
  - Numba kernels for edge costs, heuristics and 3D DDA line walks.
  - Vertical take-off and landing connectors.
  - `with_hazards` / `with_wind` snapshots, with region-limited change detection.
- `base.py`: the `PathPlanner` template method (connect → search → smooth → evaluate),
  `Path`, `PlanConstraints` and the planner registry.
- `astar.py` (`astar_3d`): optimal A* with a relaxed-2D heuristic.
- `theta_star.py` (`theta_star_3d`): Lazy Theta*.
- `dstar_lite.py` (`dstar_lite`): optimised D* Lite with an indexed heap, a potential-plus-
  octile heuristic, re-keying and incremental change application. It adds `replan()`.
- `smoother.py`: cost-safe shortcutting plus a clearance-checked cubic B-spline.
- `coverage.py`: boustrophedon coverage with sweep-angle search, obstacles, connector
  transits, an energy-balanced k-way split, `coverage_fraction`, and SURVEY/SAR parameters.
- `deconflict.py`: `TimedPath`, a `ReservationTable` (cell/slot pre-filter plus exact
  piecewise-linear separation) and a priority `Deconflictor` (altitude band, then wait,
  then `unresolved`).

**`cost/`** (§4 of `docs/algorithms.md`)
- `oracle.py`: `CostOracle.query(uav_id, from, to, t, payload, fidelity) -> CostEstimate`.
  - Fast mode: detour, wind triangle, climb and risk.
  - Exact mode: the planned path, kept under `path_ref`.
  - `set_grid` invalidation and `as_leg_cost()` for `EnergyManager`.
- `cache.py`: `LRUCache` with hit and miss counters.
- `calibration.py`: regional detour factors fitted on the energy ratio, with JSON
  save/load and `sample_pairs`.

**Schema and config**
- New keys: `routing.vertical_res_m`, `obstacle_clearance_m`, `risk_range_m`, `coverage`,
  `deconfliction`, and a new `cost:` section.
- New errors: `RoutingError` and `NoPathError`.
- `numba` is now a core dependency (ADR 0008), and `scipy-stubs` a dev dependency.

## Acceptance criteria

Timings are from the final full run of `uv run pytest`. The machine uses the `powersave`
governor, so timings vary by up to about 2× between runs. The JSON report is written to
`build/benchmarks/routing.json`.

| Criterion | Target | Result | Evidence |
|---|---|---|---|
| Paths never intersect buffered NFZ or hazard geometry | 1,000 random pairs, 0 violations | **Met.** 1,000 pairs at T+45 with 1–3 extra random fires per 100 pairs. 935 planned, 0 unsafe segments. 65 rejected correctly (endpoint in a hazard or building, or no path). | `tests/property/test_paths_avoid_hazards_property.py::test_paths_avoid_hazards_property` checks against the exact world geometry, not the grid. `::test_paths_avoid_hazards_random_maps` covers 60 Hypothesis maps × all 3 planners. |
| D* Lite replan ≥ 3× faster than a full A* (median) | ≥ 3.0× | **Not met in Phase 3**; **met after the Phase 4 redefinition** (ADR 0007 amendment). The gate scenario is now `off_route` (a fire ≥ 1 km from the route): 8.7 vs 50.2 ms (**5.8×**). Still reported, not gated: on-path 0.39×, near-route 0.98×, growth 0.83×, off-route growth 7.1×. | `tests/benchmarks/test_routing_benchmarks.py::test_dstar_replan_speedup` checks that every replan equals A*'s optimal cost, then asserts ≥ 3× on `off_route`. |
| Coverage of the free area | ≥ 98% | **Met.** 99.0–100% on 10 shapes with and without holes; 99.7% on a 1.5 × 1.2 km default-map area, k = 3, with buildings. | `tests/unit/routing/test_coverage.py::test_coverage_at_least_98_percent`, `tests/benchmarks/...::test_coverage_on_default_map` |
| k-way split balanced | within ±10% energy | **Met.** 0.0% deviation for k = 2, 3, 5 with mixed classes. | `test_coverage.py::test_k_way_split_balances_energy_within_10_percent` |
| Fast oracle vs exact energy | ±15% for ≥ 90% of samples | **Met** on held-out pairs: SCOUT 100%, HEAVY 99%, RELAY 100%, VTOL 98%. Median error 1.4–2.1%. | `tests/benchmarks/...::test_fast_oracle_accuracy`, `tests/unit/cost/test_oracle.py::test_calibration_fits_and_round_trips` |
| Single A* query | ≤ 100 ms median | **Met.** 87 ms raw, 95 ms with smoothing (p90 about 275 ms). 40 pairs at least 2 km apart. | `tests/benchmarks/...::test_astar_single_query_latency` |

Other numbers:
- **Theta*:** 87 ms median. Its path cost is 0.966× A*'s (median) and at most 0.992×.
- **Fast oracle:** about 85 µs per query.

## Test results

- `uv run pytest -q`: **305 passed, 1 xfailed** (the D* Lite speed gate) in 10 min 8 s.
  The Phase 3 benchmarks and property tests are marked `slow`, and take about 3.5 and
  6.5 min.
- `uv run ruff check .` and `uv run ruff format --check .`: clean.
- `uv run mypy src/uavsim` (strict for core, energy, allocation and routing): no issues
  in 53 files.
- The frontend is unchanged.

New tests:
- `tests/unit/routing/`:
  - `test_grid.py` (22): layout, blocking, wind and risk; edge-cost lower bounds and
    energy-model match; line walks; connectors; incremental deltas and profiles equal to a
    full rebuild.
  - `test_planners.py` (16): registry; A* equals plain Dijkstra; safety for all planners;
    Theta* bound; D* initial and replan costs equal A* for add, grow, remove and wind
    changes; errors; altitude constraints; budget; the smoother never raises cost.
  - `test_coverage.py`
  - `test_deconflict.py`, which includes a 200-case check that the pre-filter never misses
    a conflict.
- `tests/unit/cost/test_oracle.py` (10)
- `tests/property/test_paths_avoid_hazards_property.py` (2)
- `tests/benchmarks/test_routing_benchmarks.py` (5)

## Deviations from the PRD

All are recorded in ADR 0007 or ADR 0008.
- `routing/base.py` is added to the §12 tree. The new config keys are listed above.
- PRM (optional in §9.4) is deferred.
- `plan()` raises `NoPathError`. The oracle returns an infeasible estimate instead.
- Planning uses snapshot grids. Floods do not block flight.
- Numba is required.
- **The D* Lite speed criterion is not met.** The benchmark protocol (three scenarios) is
  defined in ADR 0007, and the gate is reported as XFAIL. The PRD has not been changed.

## Carried over to Phase 4

- **Done in Phase 4:** gated on `off_route` (5.8×); see ADR 0007 amendment.
- **Redefine the D* Lite benchmark (decided by the owner: option (a) below).** Do this in
  the first Phase 4 commit, so it shares one CI run instead of costing an extra 9 minutes.
  - Amend ADR 0007: the §14 gate is measured on small or off-route hazard changes. The
    on-path case is reported but not gated.
  - Change `tests/benchmarks/test_routing_benchmarks.py::test_dstar_replan_speedup` to
    assert on the redefined scenario instead of `xfail`. Re-measure first: no scenario has
    reached 3× so far, so the new scenario must be chosen and checked before the gate goes
    in.
  - Update the acceptance table above.

## Open issues

1. **D* Lite speed-up (needs an owner decision).** D* Lite is correct, but 0.5–1.0× of a
   full A* rather than ≥ 3×. The causes:
   - Each expansion costs about 3× an A* expansion (predecessor scans, heap updates).
   - The grid diff and change application add about 20 ms per replan.
   - For a fire on the route, the repair region grows with the detour. Published 3–10×
     speed-ups come from small changes far from the goal on uniform-cost grids. Here the
     costs are wind- and risk-weighted and A* has a strong heuristic.

   Options:
   - (a) accept a benchmark definition such as small or far-from-route changes;
   - (b) keep optimising, for example with a goal-proximity rule or a smaller-region
     replan;
   - (c) use A* or Theta* for Phase 6 replans. The default config already uses
     `theta_star_3d`.
2. The A* p90 is about 275 ms for long transits around fires. This is within the median
   target, but Phase 6's `replan_budget_ms` (2,000 ms) should allow for it.
3. Coverage lanes are clipped to the free region at the sweep altitude only. Changing
   altitude within a cell is not supported.
4. `with_wind` rebuilds the full cost profile (about 0.3 s per class). Phase 4 should
   batch wind updates (`world.wind.update_period_s`).
