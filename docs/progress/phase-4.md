# Phase 4: Simulation Engine and UAV Agents

Date: 2026-11-28

## What was built

The design decisions are in ADR 0009; the algorithms are in `docs/algorithms.md` §5.

- **`sim/engine.py`**: the PRD 6.3 tick loop, plus:
  - `TaskBook` (task status transitions mirrored into the KPI ledger);
  - grid lifecycle (hazard and wind refresh, route checks and repair);
  - station sync to the scheduler and the runtime;
  - the `ReplanTrigger` stand-in for Phase 7;
  - plan dispatch and the summary.
- **`sim/runner.py`**: `build_engine`, `run` and CLI overrides.
- **`agents/fsm.py`**: mode table and `mode_for` / `check_transition`.
- **`agents/uav_agent.py`**:
  - straight-3D-line waypoint following with accel, climb and max-speed limits;
  - wind-aware energy integration;
  - per-type task semantics (`task_action`), pickup and drop;
  - CHARGE / SWAP with FIFO slots, and waiting out station outages on the pad.
- **`agents/reflexes.py`**:
  - emergency return (path-energy station choice, offline-station landing, emergency
    landing);
  - a remaining-route energy check;
  - closest-point-of-approach collision avoidance (lower id climbs);
  - lost-link behaviour.
- **`allocation/`**:
  - `base.py`: `TaskAllocator` ABC, registry, snapshot helpers, `PlanBuilder` (exact legs
    fed into `EnergyManager.is_feasible`);
  - `greedy.py`: `GreedyNearest`;
  - `validator.py`: a minimal `validate_plan`, which Phase 5 extends.
- **`routing/navigator.py`** (new file): per-UAV pads, hover points above blocked targets,
  escape hops, emergency landing spots.
- **`energy/stations.py`**: `StationRuntime` (slots, queue, swap-pack bench, take-off
  clearance). **`energy/manager.py`**: `with_leg_cost`.
- **`metrics/kpis.py`**: every PRD 4.3 KPI. **`metrics/recorder.py`**: tick and station
  logs, events, plans, continuous-time collision and separation checks, incursions,
  reserve violations, connectivity.
- **`logging/`**: `schemas.py` (PRD 7.3 tick schema) and `writer.py` (`runs/<run_id>/`).
- **CLI**: `uavsim run --config … --algorithm greedy_nearest [--seed --duration
  --scenario --out-dir --validate-plans]`.
- **Config**: new `agents:` section, `sim.grid_refresh_s` / `wind_refresh_s`,
  `routing.nfz_lookahead_s`, `allocation.max_exact_tries`. All are in
  `configs/default.yaml`.
- **CI**: the CLI smoke step also runs a 5-minute simulation with plan validation.

## Acceptance criteria

| Criterion | Result | Evidence |
|---|---|---|
| 90-min default scenario, greedy, ≤ 5 min wall (headless) | **Met.** 33.7 s (5400 ticks, 188 allocations) | `tests/integration/test_default_scenario.py::test_full_default_scenario_runs_headless_within_budget`; `runs/20261128T084332Z_…_s42_ff39ff9/summary.json` |
| Logs + `summary.json` with all PRD 4.3 KPIs | **Met.** `ticks.parquet` (13 × 5400 rows, PRD 7.3 schema), `stations.parquet`, `events.jsonl`, `plans.jsonl`, `config.yaml`, `summary.json`; all 11 KPIs present and non-null | `::test_full_run_writes_logs_and_every_kpi`, `tests/unit/logging/test_writer.py` |
| Fault injection: low SoC → emergency return, no depletion | **Met.** | `tests/integration/test_default_scenario.py::test_emergency_return_fault_injection` (engine level); `tests/unit/agents/test_reflexes.py::test_low_soc_triggers_emergency_return_and_uav_lands_without_depleting`, `::test_return_lands_at_offline_station_…`, `::test_emergency_landing_…` |
| Zero collisions in the default scenario | **Met.** 0 collisions, 0 separation losses (minimum 19.5 m), 0 hazard-incursion ticks | `::test_zero_collisions_and_no_safety_violations_default_scenario` |

Key invariants from PRD 15 now covered:
- `test_no_battery_depletion_default_scenario`: greedy on seeds 1-5, full scenario. It
  also asserts 0 collisions and 0 validator violations.
- `test_plan_validator_rejects_infeasible_energy`.
- `test_determinism_same_seed_same_summary`.
- `test_station_runtime_props` (slots never exceeded, FIFO).

### Default run (seed 42, greedy baseline)

| KPI | Value |
|---|---|
| PWC | 0.600 |
| Critical response time | 531 s (7 of 11 P5 tasks started) |
| Deadline satisfaction | 0.481 |
| Battery depletions / reserve violations | 0 / 0 |
| Energy per task | 138.6 Wh |
| Charging queue wait | 2.43 min |
| Fleet utilisation | 0.529 |
| Survey coverage | 0.914 (SAR 0.562) |
| Comm connectivity | 0.999 |
| Replanning latency | mean 57 ms, p95 180 ms, max 1.63 s |

Simulated vs predicted SoC at step ends: mean absolute deviation 0.55% of capacity (PRD 15
asks for ≤ 5%). These are baseline numbers. The PRD 4.3 targets are for the Phase 5/6
algorithms.

## Test results

- `uv run pytest -q`: **378 passed, 1 xfailed** in 15 min 13 s. That full run predates the
  gate change; the xfail was the old D* Lite gate.
- After the gate change, `test_dstar_replan_speedup` was re-run alone: **passed**, with
  `off_route` at 5.77×. No other test changed. The new Phase 4 slow tests take about 4 min of that.
- `ruff check`, `ruff format --check`: clean. `mypy src/uavsim`: no issues in 66 files.
- The frontend is unchanged.

## Deviations from the PRD

All are in ADR 0009.
- `routing/navigator.py` and `stations.parquet` are additions to §12 and §9.11.
- `WorldSnapshot.plan_progress` is new.
- Safety reflexes beyond §9.9:
  - a remaining-route energy check;
  - landing at an offline station;
  - an emergency landing (counted in `emergency_landings`; 0 on all tested seeds);
  - take-off clearance and per-UAV pads.
- Lost link falls back to "finish the step, then return" until CBBA arrives in Phase 6.
- A hazard-covered station counts as offline for planning.

## Carried over (D* Lite gate, from Phase 3): done

The owner chose to gate on `off_route` (ADR 0007 amendment). `test_dstar_replan_speedup`
now asserts at least 3× there instead of being marked XFAIL.

| Scenario | D* median | A* median | Speed-up |
|---|---|---|---|
| **`off_route`** (gated: 100-200 m fire, ≥ 1 km from the route) | 8.7 ms | 50.2 ms | **5.8×** |
| `off_route_growth` (that fire grows by 20 m) | 7.2 ms | 51.3 ms | 7.1× |
| `on_path` / `near_route` / `growth` (reported) | — | — | 0.39× / 0.98× / 0.83× |

## Open issues

1. **Relay windows vs endurance.** REL-01, REL-02 and REL-04 run 40-50 min, but a RELAY
   hovers 36.8 min on a full pack. No single UAV can serve them under PRD 8.4 c8. This
   needs a relay handover (Phase 5/6) or a scenario change (owner decision).
2. **Greedy baseline limits.** Deliveries are 1 of 17: greedy does not preempt, and
   heavies on long surveys or charging miss the delivery deadlines. That is what Phase 5
   is meant to beat.
3. The fast oracle ignores the detours hazards force. Calibration (Phase 3) is not
   applied at run time, and fires change. Phase 5 should use exact legs, or hazard-aware
   detours, inside the allocators.
4. Mid-step reserve: the planner checks the dynamic reserve at step boundaries only. A
   transient violation in the middle of a sweep is possible; the reflex covers it.
5. The CI wall time grows by about 4.5 min (the five-seed invariant plus the full run).
