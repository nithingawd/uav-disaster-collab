# Phase 9 — Experiments, benchmarking and reporting

Phase 9 proceeds from `main` at `f007e40`. Phase 8 automated checks passed,
with human operator testing and full accessibility sign-off deferred per the
handoff. The Phase 5–6 studies were refreshed after Phase 9. The frontend redesign and
Phase 10 remain deferred. [Phase 8 evidence](phase-8.md)

## Implementation

- E1–E7 configurations, including the E2, E4 and E5 parameter grids, are under
  [configs/experiments](../../configs/experiments/). Assumptions about treatment
  definitions, scenario generation and solver bounds are documented in
  [ADR 0027](../decisions/0027-phase9-experiment-design.md).
- The experiment command accepts a positional YAML path and the existing
  `--config` form. `--seeds N` selects the first N configured seeds for smoke
  runs, and `--workers N` caps the pool at eight. Plan validation runs in every
  experiment. CSVs record the allocators observed in actual allocation logs.
- Reports use seeded bootstrap intervals, paired signed-rank tests, Holm
  adjustment and rank-biserial effects. Mann-Whitney U is available for
  independent samples. Report figures reuse the Phase 8 styles.
- [Golden regression](../../tests/regression/test_default_golden.py) covers
  default seeds 1, 2 and 3 for the full 90-minute scenario, with relative
  tolerances of 2% for PWC and 5% for Wh per completed task.

## Default-scenario KPI check

The E6 default arm provides 30 full 90-minute earthquake missions with
energy-aware insertion and hybrid coordination. The matched E1 and E2
contrasts provide the relative energy and queue-wait checks.

| PRD §4.3 KPI | Target | 30-seed default result | Assessment |
|---|---:|---|---|
| Priority-weighted completion | ≥90% | 62.3% mean | Miss |
| Critical response | ≤4 min | 5.70 min mean | Miss |
| Deadline satisfaction | ≥85% | 47.4% mean | Miss |
| Battery depletion | 0 | 0 events | Met in the default arm; other treatments recorded events |
| Reserve violations | 0 | 43 events | Miss |
| Energy per completed task | ≥15% below greedy | 179.57 Wh mean | E1 insertion + ALNS used 8.7% more than matched greedy |
| Charging queue wait | ≥30% below reactive | 0.66 min mean | E2 QueueAware cut wait by 78.4% with matched partial-charge and swap settings |
| Centralized group planning maximum | ≤2 s | 6.16 s worst | Miss |
| Decentralized group planning maximum | ≤5 s | 0.38 s worst in the default isolated groups | E4 decentralized mode exceeded 5 s under severe communication stress |
| Fleet utilisation | ≥70% | 45.6% mean | Miss |
| Survey coverage | ≥95% | 81.6% mean | Miss |
| Connectivity | Reported | 99.2% mean | Reported |

Response time covers priority-5 tasks that started. The default arm started
293 of 389 released priority-5 tasks. In the Phase 8 seed-42 diagnostic,
SAR-01 could not fit the eight eligible UAVs' reserve budgets even on a full
pack from the nearest station. In seed 1, the fleet completed 50 tasks and had
no invalid plans or collisions. HEAVY-03 was inside FIRE-02 when it appeared
at 600 s. Replanning began then, and nine hazard ticks followed before the
random failure at 609 s. HEAVY-01 crossed its reserve at 1,975 s while executing
SUR-10. It released that task and switched to an emergency return at 1,985 s.
Across the three seeds, 13 of 62 delivery tasks and none of the 12 scripted
relay tasks completed. All four scripted relays in seed 1 expired without a
start. The three missions completed 58 of 80 survey tasks. These incomplete
tasks account for much of the gap in PWC, deadline satisfaction and survey
coverage. Transit and nonproductive airborne time reduce utilisation.
Replanning latency reflects runs under concurrent simulation load.

The [three-seed baseline report](../../reports/default_scenario/report.md)
shows the golden calibration runs. The full default KPIs are in the
[E6 robustness report](../../reports/dynamic_robustness/report.md).

## Experiment evidence

See the [experiment summary](../../reports/summary.md) for measured results,
sample sizes and links to the underlying evidence.

## Verification

- `uv run ruff check .` and `uv run ruff format --check .` passed for 166 files.
- `uv run mypy src/uavsim` passed for 91 source files.
- `uv run pytest -q -m "not slow"` passed 653 tests with 84 deselected.
  Starlette emitted one deprecation warning for its existing httpx test
  client.
- All three full-duration golden regressions passed in 208.03 s.
- Frontend TypeScript checks and all 37 frontend unit tests passed locally.
  The [Python and frontend GitHub Actions jobs](https://github.com/nithingawd/uav-disaster-collab/actions/runs/49637508193)
  passed on implementation commit `26686ed`.
- Each full report was checked for all configured treatment and seed or
  instance pairs, along with the file signatures of 128 linked PDF/PNG
  figure pairs across the seven studies.

## E1 results

The [E1 report](../../reports/allocation_comparison/report.md) contains 150
completed runs, paired by seeds 1–30, and 21 PDF/PNG figure pairs. Allocation
logs confirm the configured algorithm in all 150 runs.

| Allocator | Mean PWC | Mean Wh/task | Mean critical response |
|---|---:|---:|---:|
| GreedyNearest | 64.8% | 162.95 | 9.71 min |
| HungarianRolling | 63.6% | 197.09 | 5.83 min |
| SequentialAuction | 64.8% | 148.84 | 11.43 min |
| Insertion + ALNS | 62.8% | 177.18 | 5.63 min |
| EA-CBBA | 62.6% | 175.69 | 5.37 min |

Insertion + ALNS used 8.7% more energy per task than GreedyNearest (paired
95% CI 4.9% to 12.8% more), missing the 15% savings target. Its critical
response improved by 4.08 minutes against that baseline, with all 30
paired differences favoring insertion + ALNS. Its absolute mean still
exceeded the four-minute target.

One depletion occurred in ALNS seed 25. VTOL-01 lost its plan when its tasks
were reassigned at 1,550 s. It began an emergency landing at 1,590 s with
107.26 Wh. The trace shows it climbed from 27.38 m to 69.94 m while approaching
the landing point, then reached its usable battery floor 41 seconds after
the landing command, at 6.94 m altitude near S1. The emergency-landing reflex
dispatches the planner's landing route without first comparing its estimated
draw with the usable charge left. The seed-25 E1 run therefore fails the
zero-depletion requirement.
Greedy seed 7 recorded a projected S1 capacity violation at 1,811 s. Actual S1
occupancy peaked at two and the station was offline by that tick. Hungarian
seed 26 logged one collision between RELAY-01 and RELAY-02 at 435 s. These
events remain recorded in the experiment results.

## Run evidence and open issues

- E1–E6 completed 2,700 full missions, 30 paired seeds per treatment. E7
  completed 80 allocations across 20 paired instances. The study used at
  most eight simulation workers concurrently. The compact CSVs, Markdown
  and PDF/PNG figures are under [reports](../../reports/summary.md).
- Full E2, E4, E5 and E6 took 93.9 min, 5.84 h, 22.8 min and 69.3 min,
  respectively. Local command logs are in `runs/phase9-full-logs/`.
  Each experiment directory retains its raw runs locally under `runs/`.
- The full missions recorded 26 battery depletions, 2,985 reserve events,
  18 collisions and two invalid plans. All 26 depletions followed
  emergency-landing commands. The two invalid plans were projected S1
  capacity violations at T+1,643 s in seed 7 under different treatments.
  The per-study reports identify safety events and the E1 section describes
  the landing-route mechanism observed in an affected run.
- The E7 solver proved its discretized-model optimum on three instances.
  The other 17 comparisons use feasible incumbents with open bounds.
- Figure checks exposed overlapping series labels in communication plots.
  The scalability template now uses the existing frameless legend when
  measured end labels overlap. Both figure formats were regenerated.
