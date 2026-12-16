# small_validation_gap

> Historical results from before the simulator fixes documented in Phase 8.

Instances: 20; optimum: `milp_exact`

MILP status: FEASIBLE x19, OPTIMAL x1; mean wall 51.1 s
MILP model gap to its own bound: mean 14.48%

Gap = (J_exact - J_variant) / |J_exact| on the PRD 8.3 objective (same evaluator).
`planned`: routes as optimised; `executed`: after the exact path rebuild.

| variant | gap planned (mean) | gap planned [95% CI] | gap executed (mean) | assigned | violations | wall s |
|---|---|---|---|---|---|---|
| milp_exact | 0.00% | [0.00%, 0.00%] | 0.00% | 183/191 | 0 | 51.06 |
| energy_aware_insertion | 0.12% | [-0.02%, 0.33%] | -9.88% | 185/191 | 0 | 0.24 |
| alns | 0.09% | [-0.05%, 0.29%] | -11.48% | 186/191 | 0 | 0.25 |
| sequential_auction | 13.11% | [2.71%, 32.98%] | 50.82% | 180/191 | 0 | 0.19 |
| hungarian_rolling | 312.52% | [214.82%, 462.01%] | 297.59% | 99/191 | 0 | 0.15 |
| greedy_nearest | 675.49% | [521.97%, 864.18%] | 668.67% | 99/191 | 0 | 0.08 |
