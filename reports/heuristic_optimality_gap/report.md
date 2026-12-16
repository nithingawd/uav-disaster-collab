# heuristic_optimality_gap

Instances: 20. Reference: `milp_exact`.

E7 compares insertion, insertion with ALNS and CBBA against the MILP incumbent. CP-SAT status and bounds indicate whether the reference proved model optimality.

MILP status: FEASIBLE x17, OPTIMAL x3; mean wall 56.9 s
MILP model gap to its own bound: mean 14.14%

Gap = (J_incumbent - J_variant) / |J_incumbent| on the PRD 8.3 objective.
FEASIBLE means the solver returned an incumbent within its budget. OPTIMAL certifies the discretized solver model. A negative gap means the heuristic scored above the reference under the common evaluator.
`planned`: routes as optimised; `executed`: after the exact path rebuild.

| variant | gap planned mean [95% CI] | gap executed mean [95% CI] | assigned | violations | wall s mean [95% CI] |
|---|---|---|---|---|---|
| milp_exact | 0.00% [0.00%, 0.00%] | 0.00% [0.00%, 0.00%] | 184/191 | 0 | 56.89 [51.34, 60.29] |
| insertion | -0.12% [-0.36%, 0.15%] | -11.69% [-29.24%, 1.50%] | 185/191 | 0 | 0.21 [0.18, 0.25] |
| insertion_alns | -0.16% [-0.39%, 0.11%] | -13.30% [-30.84%, -0.19%] | 186/191 | 0 | 0.28 [0.24, 0.33] |
| cbba | 11.86% [0.10%, 27.36%] | -1.28% [-23.96%, 20.30%] | 183/191 | 0 | 0.21 [0.19, 0.23] |

Paired Wilcoxon tests on planned objective against the MILP incumbent. Holm correction covers the heuristic comparisons.

| variant | n | rank-biserial | p | p (Holm) |
|---|---|---|---|---|
| insertion | 20 | 0.267 | 0.3118 | 0.8828 |
| insertion_alns | 20 | 0.276 | 0.2943 | 0.8828 |
| cbba | 20 | 0.057 | 0.8408 | 0.8828 |

## Figures

- [incumbent gap](figures/incumbent_gap.pdf)

## Discussion

The CP-SAT reference took 56.89 seconds per instance on average under its
60-second solve budget, with setup and path validation adding to wall time.
Most model solves ended with an incumbent and an open bound. Insertion
and insertion with ALNS scored close to the planned incumbent on average.
The CBBA planned-gap mean was larger, with a wide 95% interval; the three
Holm-adjusted signed-rank tests all exceeded 0.05. Execution objective gaps
also reflect the exact path rebuild and should be read alongside the planned
objective comparisons.
