# Handoff: Phase 6 follow-up (ADRs 0014–0016)

Date: 2026-11-30. Phase 6 itself is committed (`41561f6`). This commit adds three
follow-up changes made after it. Their code, tests and ADRs are done. **The acceptance
reports still have to be rerun and checked**, then `docs/progress/phase-6.md` updated.
Delete this file when that is done.

Read `CLAUDE.md` first. Two rules matter here: at most 8 worker processes (the
experiment configs already set this), and every PRD ambiguity or change gets an ADR.

## What changed since `41561f6`

| ADR | Change | Main files |
|---|---|---|
| 0014 | The reward is discounted from the earliest start `a_j = max(release, window start)`, not from release. Only windowed (RELAY) tasks are affected. One function, used by every allocator, the MILP and CBBA. | `allocation/objective.py` |
| 0015 | Collision avoidance predicts each UAV along its route, not by its last velocity. Take-offs away from any station are spaced 10 s apart. A UAV that is avoiding pauses its climb or descent. Fixes the 2 `central_blackout` collisions (seeds 9, 28). | `agents/reflexes.py`, `agents/uav_agent.py`, `energy/stations.py` |
| 0016 | A station is unusable for planning if any of its pads fails the execution route check. Fixes an abort loop (plan, abort, replan every tick) that ended in a collision in `hybrid_blackout_plain` seed 1. | `sim/engine.py`, `routing/navigator.py` |

Every fix has a test that failed before it (listed in each ADR). At handoff:
- `ruff check` and `ruff format --check` are clean, and `mypy src/uavsim` reports no issues.
- `pytest -m "not slow"` gives 529 passed.

## State of the reports

| Report | State |
|---|---|
| `reports/phase6/full_connectivity` | **Current** (all three ADRs). EA-CBBA / EAI PWC = 1.029 [1.005, 1.054], 0 collisions, 0 depletions. |
| `reports/phase6/comm_blackout` | **Stale** (from `41561f6`). Rerun. |
| `reports/phase5/acceptance` | **Stale** (from `41561f6`). Rerun. |
| `reports/phase5/gap` | **Stale** (from `41561f6`). Rerun. |

An intermediate run with ADRs 0014 and 0015 but not 0016 gave these results:
- `comm_blackout`: hybrid / central PWC 0.968 [0.940, 0.998] and 0 depletions.
- Relays: comm connectivity 0.825 against 0.791 without relays (Holm p = 0.0002), with
  1.5 of 5.1 planned relays flown (was 0.8).
- Collisions: 1 (the seed-1 loop, fixed by 0016).

Expect similar numbers.

## To do

1. Rerun the stale reports. The times are from the dev machine with 8 workers.
   ```
   uv run uavsim experiment --config configs/experiments/phase6_comm_blackout.yaml --out-dir reports/phase6/comm_blackout   # ~50 min
   uv run uavsim experiment --config configs/experiments/phase5_acceptance.yaml   --out-dir reports/phase5/acceptance      # ~22 min
   uv run uavsim experiment --config configs/experiments/small_validation_gap.yaml --out-dir reports/phase5/gap            # ~5 min
   uv run pytest -q                                                                                                          # ~17 min
   ```
2. Check the gates:
   - Phase 6 `comm_blackout`, ratio `hybrid_vs_central`: 0.80 or more, with 0
     `battery_depletion_events` in every variant.
   - Phase 6 relays: `hybrid_blackout` vs `hybrid_blackout_norelay` on
     `comm_connectivity` must be "better".
   - Phase 5 acceptance: EAI+QA beats greedy+reactive on energy per task and critical
     response (ADR 0011).
   - Phase 5 gap: within 10 %.
   - **`collisions` = 0 in every variant of every report.** Check `results.csv`, not
     only the mean. If a run collides, trace it from `runs/<variant>/*_s<seed>_*/events.jsonl`
     (`COLLISION`, `SEPARATION_LOSS`, `ROUTE_ABORT`) and `ticks.parquet`. ADRs 0015 and
     0016 show how the last ones were found.
   - If a gate fails, find the cause before changing anything. Don't tune on the
     acceptance seeds.
3. Update `docs/progress/phase-6.md`:
   - new numbers in the results tables;
   - mention ADRs 0014–0016;
   - remove open issues 1 (relay reward) and 2 (collisions);
   - add the open issues below;
   - add a short note to `docs/progress/phase-5.md` that its reports were rerun under
     ADR 0014.

## Open issues to record

- **Flaky `milp_exact` validator test.** In the full suite run of 2026-11-30 (602 passed, 1 failed),
  `tests/integration/test_allocators_validator.py::test_plans_pass_the_validator_on_50_instances[milp_exact-queue_aware-...]`
  failed once: instance 13, HEAVY-01, step 27, "reserve: SoC 229.7 < 240.5 Wh". It has
  not recurred: two isolated reruns, 48 runs under 8-process load, and 800 solves over
  instances 0–399 at 0.3 s and 1.0 s limits all passed.
  - Likely the CP-SAT 2 s wall-clock limit returns a different incumbent under load.
    Then the exact build's reserve check and the validator's (`EnergyManager.min_soc_wh`
    at `eta_end`) disagree for that plan.
  - Not yet tried: running the file in one process
    (`uv run pytest -q -p no:xdist tests/integration/test_allocators_validator.py`) to
    rule out state carried over from earlier tests.
- **Mobile station moves leave stale positions** (ADR 0015). UAVs charging at M1 when it
  moves stay on the old pads and keep charging, and a DELIVERY picking up at M1 keeps the
  old pickup point. This needs a product decision: does the truck send its UAVs off or
  carry them? Not decided yet.
- **Fire spread ignores `max_radius_m`** in `HazardCheck` and `RouteKit.sweep_clear`. The
  margin is too large; harmless since ADR 0016.
- The Phase 3 4D deconfliction (ADR 0007) is still not used at dispatch. Separation in
  flight relies on the reflexes only.
- Remaining Phase 6 open issues 3–8 in `docs/progress/phase-6.md` are unchanged.
