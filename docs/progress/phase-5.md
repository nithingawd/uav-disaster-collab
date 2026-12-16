# Phase 5: Centralized Task Allocation and Energy Integration

## Historical refresh, 2026-12-16

All original treatments and paired seeds or instances were rerun on `0326eb9`.

- Insertion + QueueAware met the revised acceptance criterion. Mean differences against Greedy + Reactive were -14.78 Wh/task (Holm p=2.05e-07), -256.0 s critical response (Holm p=5.59e-09), and -2.24 percentage points PWC.
- ALNS + QueueAware met the revised acceptance criterion. Mean differences against Greedy + Reactive were -20.10 Wh/task (Holm p=5.59e-09), -252.2 s critical response (Holm p=5.59e-09), and -1.27 percentage points PWC.

The batch recorded one depletion and one collision. All 90 missions had
zero invalid plans.
[Refreshed report](../../reports/phase5/acceptance/report.md)

Across 20 gap instances, CP-SAT proved optimality in one case and returned
feasible incumbents in 19. ALNS averaged a 0.11% planned gap to the reference
incumbents (95% CI −0.02% to +0.31%).
[Refreshed report](../../reports/phase5/gap/report.md)

## Original phase record

Date: 2026-11-29

## What was built

Design decisions are in ADRs 0010, 0011 and 0012. The algorithms are described in
`docs/algorithms.md` §6.

- **`allocation/objective.py`**: the PRD 8.3 objective. `RouteEvaluator` keeps prefix
  state (time, SoC, payload, position), so an insertion re-walks only from the insertion
  point.
- **`allocation/validator.py`**: the full PRD 8.4 `validate_plan`:
  - assignment, timing, capability, payload;
  - deadlines and relay windows;
  - the SoC chain and reserves;
  - charge time, station capacity and swap inventory;
  - airspace.
- **Allocators** (all registered, chosen by `allocation.algorithm`):
  - `hungarian.py`: `hungarian_rolling`;
  - `auction.py`: `sequential_auction` (SSI);
  - `insertion.py`: `energy_aware_insertion` (regret-2, charging-stop insertion);
  - `alns.py`: `alns` (anytime budget);
  - `milp.py`: `milp_exact` (OR-Tools CP-SAT, `small_validation` sizes only);
  - `greedy.py` is ported onto the shared `RouteKit`.
- **Energy** (`energy/manager.py`, `energy/stations.py`):
  - `ReactiveThreshold`, `PredictiveInsertion` and `QueueAwareScheduling` policies;
  - charging-stop insertion (PRD 10.4) with partial charging and the swap-vs-charge choice;
  - `StationScheduler` reservations (copy, book, cancel, restore, rebook).
- **Engine safety** (found during Phase 5 runs):
  - vertical collision avoidance;
  - step-start route checks, including the ADR 0012 fix;
  - the `escape_hazard` reflex;
  - NFZ activation windows.
- **Experiments** (`experiments/runner.py`, `metrics/stats.py`,
  `scenario/generator.py`):
  - `uavsim experiment --config …` with `kind: simulate` (bootstrap CIs, paired Wilcoxon
    with Holm correction) or `kind: gap` (one round on `small_validation` against
    CP-SAT);
  - process pools use `spawn` (fork from a threaded process could deadlock, which likely
    caused a 2 h hung test run).
- **Configs**:
  - `configs/experiments/phase5_{acceptance,tuning}.yaml`;
  - `small_validation_{base,gap}.yaml`;
  - `scenarios/small_validation.yaml`.

## Acceptance criteria

| Criterion | Result | Evidence |
|---|---|---|
| `PlanValidator` passes 100% of plans from all allocators | **Met.** 0 invalid plans in all 90 acceptance runs and in the 50-instance test for every allocator/policy pair | `tests/integration/test_allocators_validator.py::test_plans_pass_the_validator_on_50_instances` (7 cases); `reports/phase5/acceptance/report.md` (`invalid_plans` 0) |
| `small_validation`: EAI + ALNS within 10% of the MILP optimum (20 instances) | **Met.** Planned-objective gap: ALNS 0.12% [−0.01%, 0.31%], EAI 0.15%. After the exact path rebuild, both beat the MILP (−16.8% / −14.5%). **Caveat:** CP-SAT proved optimality on only 2 of 20 instances (mean bound gap 13.8% at the 60 s limit), so the reference is the best MILP solution found, not a proven optimum. | `reports/phase5/gap/report.md` |
| Default scenario, 30 seeds: EAI + QueueAware significantly better than Greedy + Reactive (**revised by ADR 0011**: energy per task and critical response time; PWC reported) | **Met.** Energy per task 148.1 vs 159.0 Wh (−6.9%, 26/30 seeds, Holm p < 0.0001). Critical response time 371 vs 578 s (−36%, 29/30 seeds, Holm p < 0.0001). PWC **worse**: 0.591 vs 0.659 (open issue 1). | `reports/phase5/acceptance/report.md` |
| Allocation latency for 13 UAVs / 60 tasks ≤ 1 s (insertion); ALNS within its budget | **Met.** | `tests/benchmarks/test_allocation_benchmarks.py::test_insertion_latency_13_uavs_60_tasks`, `::test_alns_stays_within_its_budget`; mean replanning latency in the default scenario 0.55 s (EAI) and 0.56 s (ALNS) |

ALNS + queue-aware also passes the revised criterion: energy per task −9.1%, critical
response −35%, PWC −0.045.

### Acceptance run (seeds 1–30, means with 95% bootstrap CI)

| KPI | greedy + reactive | EAI + queue-aware | ALNS + queue-aware |
|---|---|---|---|
| PWC | 0.659 [0.645, 0.674] | 0.591 [0.570, 0.610] | 0.614 [0.598, 0.630] |
| Energy per task (Wh) | 159.0 | 148.1 | 144.5 |
| Critical response time (s) | 578 | 371 | 375 |
| Deadline satisfaction | 0.566 | 0.554 | 0.578 |
| Charging queue wait (min) | 2.48 | 2.14 | 1.98 |
| Survey coverage | 0.851 | 0.607 | 0.653 |
| Battery depletions / collisions / invalid plans | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Hazard-incursion ticks | 0 | 1.1 | 0.87 |

All incursion episodes in this run are fires spawning on top of a UAV (5 episodes). The
UAV then flies straight out, and no planner can avoid them.

## Test results

- `uv run pytest -q`: **460 passed** in 12 min 16 s on 20 cores, with no warnings.
  - The earlier `fork()` DeprecationWarning is gone: pools now use `spawn`.
  - Slowest: the no-depletion fixture (195 s), the hazard-path property (187 s) and the
    MILP validator case (109 s).
- CI runs `pytest -m "not slow"`. The slow tests are part of the local Definition of Done
  (ADR 0010).
- New: `tests/unit/sim/test_step_start_checks.py` (2 tests). The spread-margin test
  failed before the ADR 0012 fix and passes after it.
- `ruff check` and `ruff format --check` are clean. `mypy src/uavsim` reports no issues in
  75 files.
- The frontend is unchanged.

## Deviations from the PRD

- **ADR 0011 (human decision):** PWC is removed from the third Phase 5 acceptance
  criterion. It is replaced by critical response time alongside energy per task.
- **ADR 0012:** at step start, a route that begins inside a fire's spread margin is checked
  against the live hazards instead of being skipped.
- **ADR 0010** (unchanged): Q1, relays longer than a UAV's endurance are not served. Q2,
  routes of busy UAVs are never changed. Plus the objective, policy, validator and
  algorithm details listed there.

## Open issues

1. **PWC gap vs greedy** (−0.068 EAI, −0.045 ALNS). The cause is the objective/metric
   mismatch analysed in ADR 0011: EAI under-serves large surveys (coverage 0.61 vs 0.85).
   None of the following closed the gap on tuning seeds 101–110:
   - 11 weight sets;
   - removing the positive-gain-only cutoff;
   - any energy policy;
   - always-partial charging.

   This is a Phase 7 tuning target. No allocator meets the PRD 4.3 PWC target (≥ 0.90).
2. **Planned charging stops cost throughput.** Greedy itself drops 0.631 → 0.595 PWC
   under `queue_aware` on tuning seeds. A mid-plan stop locks the UAV through the charge,
   whereas a final-step charge can be interrupted (`available_uavs`). Revisit with the
   Phase 7 replanning (plan amendment, currently excluded by Q2).
3. **NFZ switching on with a UAV inside:** one tick on tuning seed 103 (VTOL-02, t = 1200),
   not seen in the acceptance runs. The step-start check looks 60 s ahead, but the route
   was not caught. Needs a trace.
4. **Tuned weights:** the ADR 0010 weights were picked on 5 tuning seeds, which turned out
   to be too few (PWC differences were not significant there). Use ≥ 10 seeds for future
   tuning.
5. **MILP reference is not proven optimal** on 18 of 20 instances (see the criterion
   caveat). A longer time limit or a tighter model would make the gap a true bound.
6. Carried over: relay windows longer than endurance (ADR 0010 Q1, Phase 6), and DELIVERY
   completion is low for every allocator (about 16–26%).

## Note (2026-11-30): reports rerun

`reports/phase5/acceptance` and `reports/phase5/gap` were rerun after the Phase 6
follow-up changes, including ADR 0014 (the reward is discounted from the earliest start,
not from release). The numbers in those reports are the current ones. See
`docs/progress/phase-6.md`, "Follow-up changes after the Phase 6 commit".
