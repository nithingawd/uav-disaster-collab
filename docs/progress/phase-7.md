# Phase 7: Dynamic Replanning

Date: 2026-12-01 (updated 2026-12-02 after review fixes)

## What was built

Design decisions are in ADR 0020 (triggers, scope, stability, route repair), ADR 0021
(outage of a planning-unusable station) and ADR 0022 (a route's own swaps count against
a station's pack stock). ADR 0023 settles the CBBA property test.

- **`replanning/triggers.py`**: per-tick `Signals` and `should_replan` in the PRD 10.9
  order `FULL_OR_LOCAL` > `LOCAL_INSERT` > `LOCAL_REPAIR` > `BATCH` > `MODE_SWITCH`.
  Critical events: UAV failure, station offline/online/move, and a fire or NFZ whose
  buffered footprint crosses a remaining path. Urgent tasks (priority ≥ 4) are inserted
  at once, lower-priority ones every `batch_interval_s` (30 s). SoC (10 %) and ETA
  (120 s) deviations are checked when a step ends.
- **`replanning/stability.py`**: frozen work (task in progress, payload on board,
  charging or queueing, reflex plans), minimum dwell (20 s), churn per cycle.
- **`replanning/manager.py`**: local scope (the UAVs an event touches plus the 3 nearest
  capable UAVs per task at stake), escalation to a full round in the same tick when more
  than 10 % of the at-stake priority weight is left unassigned, kept and stale plans,
  `REPLAN` event log and the summary (rounds by kind, escalations, churn, moved tasks).
- **Route repair**: `Navigator.repair` keeps a per-UAV D* Lite search
  (`routing.repair_planner`, LRU of `routing.repair_searches`) that repairs its tree when
  only hazards changed. The engine's grid refresh and step-start repair use it.
- **Latency fixes**: task items and coverage sweeps survive grid-key changes and are
  reused while they still clear the live hazards.
- **Option** `replanning.busy_replanning` (default true). False restores the Phase 4–6
  idle-only behaviour.
- **Fixes found in this phase**: ADR 0021 (an outage that evicts UAVs from a station
  already unusable for planning still raises a critical cycle) and ADR 0022 (second swap
  at one station in a route waits for a free pack).
- **Experiment**: `configs/experiments/phase7_replanning.yaml`, report in
  `reports/phase7/replanning/`.
- **Review fixes (2026-12-02)**, each with a test that failed before it:
  - A UAV with a SoC or ETA deviation is released by every kind of round, not only
    `LOCAL_REPAIR`. Before, a deviation in the same tick as a higher-ranked event was
    lost (`test_deviating_uav_is_released_when_a_higher_rule_fires`).
  - The nearest capable UAVs of a task are chosen among the UAVs that may be replanned,
    not among all UAVs (`test_nearest_capable_is_taken_among_replannable_uavs`).
  - The cycle latency also counts choosing the round's scope.
  - UAVs queued or charging at a station that goes offline are no longer frozen and skip
    the dwell. Before, they waited at the dead station for the whole outage (ADR 0021
    amendment, `test_charge_at_an_offline_station_is_not_frozen`).
  - `routing.repair_searches` defaults to 1, not 4. Each cached search pins an old grid,
    and peak memory per run had grown from 790 MB to 1.6–1.9 GB, enough to run 8 test
    workers out of memory. Now about 1.1 GB, with the same results and latency (ADR 0020).

## Acceptance criteria

| Criterion | Result | Evidence |
|---|---|---|
| Every scripted event in the default scenario produces a valid new plan within the latency KPI | **Met** (seed 1, single process: every event cycle ≤ 2 s and passes the validator) | `tests/integration/test_replanning_events.py::test_every_scripted_event_gets_a_valid_plan_within_the_latency_kpi` |
| A UAV failure reallocates all its non-completed tasks within one cycle | **Met** | `::test_uav_failure_tasks_reallocated_within_one_cycle` |
| A station outage reroutes every UAV with a reservation there, zero depletion | **Met**, including UAVs already queued or charging there (ADR 0021 amendment). Also 0 depletions in all 20 experiment runs | `::test_station_offline_reroutes_every_booked_uav_with_zero_depletion`, `reports/phase7/replanning/report.md` |
| Average churn ≤ 20 % | **Met**: 2.7 % [2.1, 3.3] mean per cycle (worst single cycle 44 %) | `reports/phase7/replanning/report.md` (`replan_churn_mean`) |

Every PRD 7.2 event type has its own integration test in
`tests/integration/test_replanning_events.py` (task arrival urgent / batched, cancel,
priority change, hazard add / update / remove, UAV failure, station offline / online /
move, comm blackout, wind change, route repair).

### Replanning vs idle-only (default scenario, seeds 1–10, means with 95 % bootstrap CI)

| KPI | replanning | idle only | Holm verdict |
|---|---|---|---|
| PWC | 0.628 [0.596, 0.662] | 0.573 [0.528, 0.619] | better (8/2, p = 0.020) |
| Critical response (s) | 338 [289, 396] | 946 [847, 1072] | better (10/0, p = 0.006) |
| Energy per task (Wh) | 168.3 [157.5, 179.2] | 182.0 [172.5, 190.5] | better (8/2, p = 0.020) |
| Tasks completed | 49.2 | 44.8 | |
| Replanning cycles / escalations | 151.9 / 11.4 | 122.7 / 0 | |
| Churn mean / max | 0.027 / 0.439 | 0 / 0 | |
| Latency mean / p95 / max (s) | 0.44 / 1.25 / 4.06 | 0.34 / 0.72 / 4.06 | |
| Depletions / collisions / invalid plans | 0 / 0 / 0 (every run) | 0 / 0 / 0 (every run) | |
| Reserve violations | 0.7 | 0.4 | | |

The latency max in the experiment (about 4.1 s in both variants) is the cold initial plan
at t = 0, which builds every coverage sweep, measured with 8 runs in parallel. It is not
an event replan (ADR 0020 consequences). Per-cycle latencies are not persisted in run
outputs (open issue 2), so the per-event KPI check is the acceptance test above.

## Test results

- `pytest -q -p no:xdist` (including slow tests, 2026-12-02): 674 passed, 1 failed in
  23 min 39 s. The failure was `test_cbba_conflict_free_property`: a wrong test premise,
  not a code bug (ADR 0023). After the fix, that file and `tests/unit/allocation` give
  100 passed. Only test files changed after the full run, so all 675 tests pass.
- `ruff check` and `ruff format --check` are clean. `mypy src/uavsim` reports no issues
  in 89 files.
- The frontend is unchanged by this phase.

## Deviations from the PRD

All are in ADR 0020:
- No background anytime improvement between ticks. Allocators bound their own search.
- `eta_deviation_s` (120 s) is a new parameter. The PRD names only the SoC deviation.
- A UAV that becomes idle or has its plan aborted triggers a round at once (extension
  `AVAILABLE`) instead of waiting for the batch.
- `HAZARD_REMOVE` and `WIND_CHANGE` are not critical events.

## Open issues

1. **Cold initial plan latency** (Phase 6 open issue 1): the t = 0 round takes about 3.2 s
   single-process and 4.1 s under 8-process load, above the 2 s centralized KPI. Event
   cycles are within it.
2. **Per-cycle latency is not persisted.** `summary.json` keeps only mean / p95 / max over
   all rounds, including t = 0. Adding the latency to the `REPLAN` event would let the
   experiment check the KPI per event over all seeds.
3. **Resolved: `test_cbba_conflict_free_property`** (was "flaky"). Seed 409 failed on
   every run. The test's time-discounted path score is not DMG there, so unwarped CBBA
   cycles forever, as the theory allows. The test now checks PRD invariant 4 as stated,
   and both property tests pin seed 409 (ADR 0023). No algorithm change.
4. **Idle-charge plan reads the world `online` flag** (ADR 0021), so a UAV can still be
   planned to a station that a hazard covers while it is landing there.
5. **Reserve violations rose** from 0.4 to 0.7 per run with busy replanning (0.9 before the review fixes). There are
   still no depletions. Not yet traced.
6. `_forced` in `allocation/base.py` still times each stop on its own (ADR 0022).
7. The Phase 5/6 reports were not rerun under Phase 7 behaviour
   (`busy_replanning` is on by default).
8. Phase 6 open issues 2–7 are unchanged.
