# small_validation_gap

Instances: 20; optimum: `milp_exact`

MILP status: FEASIBLE x18, OPTIMAL x2; mean wall 57.4 s
MILP model gap to its own bound: mean 13.76%

Gap = (J_exact - J_variant) / |J_exact| on the PRD 8.3 objective (same evaluator).
`planned`: routes as optimised; `executed`: after the exact path rebuild.

| variant | gap planned (mean) | gap planned [95% CI] | gap executed (mean) | assigned | violations | wall s |
|---|---|---|---|---|---|---|
| milp_exact | 0.00% | [0.00%, 0.00%] | 0.00% | 182/191 | 0 | 57.36 |
| energy_aware_insertion | 0.15% | [0.02%, 0.35%] | -14.53% | 185/191 | 0 | 0.30 |
| alns | 0.12% | [-0.01%, 0.31%] | -16.84% | 186/191 | 0 | 0.44 |
| sequential_auction | 13.06% | [2.75%, 32.74%] | 48.52% | 180/191 | 0 | 0.25 |
| hungarian_rolling | 312.13% | [214.93%, 460.61%] | 305.95% | 99/191 | 0 | 0.16 |
| greedy_nearest | 675.43% | [522.11%, 862.44%] | 714.46% | 99/191 | 0 | 0.05 |
