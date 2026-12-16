# small_validation_gap

Refreshed on 2026-12-16 using simulator revision `0326eb9` and the original experiment configuration.

Instances: 20. Reference: `milp_exact`.

MILP status: FEASIBLE x19, OPTIMAL x1; mean wall 60.0 s
MILP model gap to its own bound: mean 13.90%

Gap = (J_incumbent - J_variant) / |J_incumbent| on the PRD 8.3 objective.
FEASIBLE means the solver returned an incumbent within its budget. OPTIMAL certifies the discretized solver model. A negative gap means the heuristic scored above the reference under the common evaluator.
`planned`: routes as optimised; `executed`: after the exact path rebuild.

| variant | gap planned mean [95% CI] | gap executed mean [95% CI] | assigned | violations | wall s mean [95% CI] |
|---|---|---|---|---|---|
| milp_exact | 0.00% [0.00%, 0.00%] | 0.00% [0.00%, 0.00%] | 182/191 | 0 | 59.96 [58.92, 60.53] |
| energy_aware_insertion | 0.15% [0.01%, 0.34%] | -14.59% [-31.76%, -1.65%] | 185/191 | 0 | 0.32 [0.29, 0.36] |
| alns | 0.11% [-0.02%, 0.31%] | -16.90% [-34.20%, -3.81%] | 186/191 | 0 | 0.24 [0.20, 0.31] |
| sequential_auction | 13.13% [2.75%, 32.99%] | 48.86% [-10.08%, 147.22%] | 180/191 | 0 | 0.13 [0.11, 0.15] |
| hungarian_rolling | 312.46% [214.81%, 461.97%] | 306.36% [204.87%, 459.83%] | 99/191 | 0 | 0.10 [0.09, 0.12] |
| greedy_nearest | 675.38% [521.86%, 864.03%] | 714.73% [521.52%, 950.26%] | 99/191 | 0 | 0.04 [0.03, 0.05] |

Paired Wilcoxon tests on planned objective against the MILP incumbent. Holm correction covers the heuristic comparisons.

| variant | n | rank-biserial | p | p (Holm) |
|---|---|---|---|---|
| energy_aware_insertion | 20 | -0.543 | 0.0328 | 0.0655 |
| alns | 20 | -0.371 | 0.1536 | 0.1536 |
| sequential_auction | 20 | -1.000 | 0.0000 | 0.0000 |
| hungarian_rolling | 20 | -1.000 | 0.0000 | 0.0000 |
| greedy_nearest | 20 | -1.000 | 0.0000 | 0.0000 |

## Figures

- [incumbent gap](figures/incumbent_gap.pdf)

## Refresh findings

Across 20 gap instances, CP-SAT proved optimality in one case and returned
feasible incumbents in 19. ALNS averaged a 0.11% planned gap to the reference
incumbents (95% CI −0.02% to +0.31%). All 120 allocation plans passed
validation.
