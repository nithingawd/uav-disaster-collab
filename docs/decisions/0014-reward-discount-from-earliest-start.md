# 0014: Discount the reward from the earliest possible start

- Status: accepted (human decision, 2026-11-30)
- Date: 2026-11-30
- PRD sections: §8.3 (objective), §10.8 (relay planning), §14 Phase 6
- Amends: ADR 0010 (reward term), ADR 0013 (open item "relay reward")

## Context

The PRD 8.3 reward is `w_j · exp(−λ_j · (τ_j − release_j))`, where `τ_j` is the start
time. A task with a time window cannot start before its window opens (ADR 0004).
Examples are scripted relays such as REL-03 (released at 0, window from 2,700 s) and the
planned relays of ADR 0013 D9 (released when planned, window 10–20 min later). For these
tasks the discount was charging the plan for a wait no plan can avoid.

In the Phase 6 acceptance run this made planned relays worthless. Under the acceptance
weights (`priority_weight_base` 1.25, half-life 600 s, `alpha_energy` 0.003), a feasible
900 s shift 7 km away scored −0.43 (reward 0.66 against 1.09 for 363 Wh). Idle relay UAVs
therefore declined it, and only 0.8 of about 5 planned relays per run were flown. ADR 0013
left the fix to a human because it changes the objective for every windowed task. The
human chose to fix it and to keep the objective consistent everywhere.

## Decision

The reward is discounted from the task's **earliest start**:

```
a_j    = max(release_j, window_start_j)     (release_j if the task has no window)
R_j(τ) = w_j · exp(−λ_j · max(0, τ_j − a_j))
```

- `a_j` is computed in one place, `allocation.objective.earliest_start`, and
  `ObjectiveParams.reward` is the only reward function. Every user of the objective
  therefore gets the same rule: the route evaluator, all centralized allocators
  (Hungarian, SSI, insertion, ALNS, greedy), the CP-SAT MILP reward buckets, and the CBBA
  and EA-CBBA bids.
- Tasks without a window, which are all types except RELAY, are unchanged.
- The KPIs are unchanged. Response time is still measured from release, as PRD 4.3
  defines it.

## Consequences

- A windowed task that starts as its window opens earns its full weight, so a feasible
  relay shift is worth flying. Test:
  `test_feasible_shift_has_positive_value_under_experiment_weights`, which scored −0.11
  before the change. Unit test: `test_windowed_task_discounted_from_window_start`.
- Scripted relays (REL-01…04) and the generated relay tasks of `small_validation` are
  valued higher than before. Phase 5 and Phase 6 results change, so all four acceptance
  reports were rerun under this rule:
  - `reports/phase5/acceptance`;
  - `reports/phase5/gap`;
  - `reports/phase6/full_connectivity`;
  - `reports/phase6/comm_blackout`.

  The results are in `docs/progress/phase-6.md`. `reports/phase5/` from commit `d360010`
  holds the results under the old rule.
- The Phase 5 tuning (ADR 0010 weights) was done under the old rule and is not redone.
