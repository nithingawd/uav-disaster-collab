# energy_policy_comparison

Seeds (1): 1

Diagnostic smoke run. Seed 1, 180 s simulated horizon.

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| variant | battery_depletion_events | reserve_violations | charging_queue_wait_min | fleet_utilisation | pwc |
|---|---|---|---|---|---|
| reactive_partial-false_swap-false | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.053 [0.053, 0.053] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| reactive_partial-false_swap-true | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.053 [0.053, 0.053] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| reactive_partial-true_swap-false | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.053 [0.053, 0.053] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| reactive_partial-true_swap-true | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.053 [0.053, 0.053] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| predictive_partial-false_swap-false | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.052 [0.052, 0.052] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| predictive_partial-false_swap-true | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.113 [0.113, 0.113] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| predictive_partial-true_swap-false | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.052 [0.052, 0.052] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| predictive_partial-true_swap-true | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.113 [0.113, 0.113] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| queue_aware_partial-false_swap-false | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.052 [0.052, 0.052] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| queue_aware_partial-false_swap-true | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.066 [0.066, 0.066] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| queue_aware_partial-true_swap-false | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.052 [0.052, 0.052] (n=1) | 0.000 [0.000, 0.000] (n=1) |
| queue_aware_partial-true_swap-true | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.000 [0.000, 0.000] (n=1) | 0.066 [0.066, 0.066] (n=1) | 0.000 [0.000, 0.000] (n=1) |

Per-run values for every recorded metric are in [results.csv](results.csv).

Paired Wilcoxon signed-rank vs `reactive_partial-false_swap-false` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| reactive_partial-false_swap-true | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-false_swap-true | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-false_swap-true | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-false_swap-true | fleet_utilisation | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-false_swap-true | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-true_swap-false | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-true_swap-false | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-true_swap-false | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-true_swap-false | fleet_utilisation | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-true_swap-false | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-true_swap-true | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-true_swap-true | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-true_swap-true | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-true_swap-true | fleet_utilisation | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| reactive_partial-true_swap-true | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-false_swap-false | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-false_swap-false | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-false_swap-false | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-false_swap-false | fleet_utilisation | higher | 1 | -0.002 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-false_swap-false | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-false_swap-true | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-false_swap-true | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-false_swap-true | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-false_swap-true | fleet_utilisation | higher | 1 | 0.060 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-false_swap-true | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-true_swap-false | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-true_swap-false | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-true_swap-false | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-true_swap-false | fleet_utilisation | higher | 1 | -0.002 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-true_swap-false | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-true_swap-true | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-true_swap-true | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-true_swap-true | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-true_swap-true | fleet_utilisation | higher | 1 | 0.060 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| predictive_partial-true_swap-true | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-false_swap-false | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-false_swap-false | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-false_swap-false | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-false_swap-false | fleet_utilisation | higher | 1 | -0.002 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-false_swap-false | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-false_swap-true | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-false_swap-true | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-false_swap-true | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-false_swap-true | fleet_utilisation | higher | 1 | 0.013 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-false_swap-true | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-true_swap-false | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-true_swap-false | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-true_swap-false | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-true_swap-false | fleet_utilisation | higher | 1 | -0.002 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-true_swap-false | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-true_swap-true | battery_depletion_events | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-true_swap-true | reserve_violations | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-true_swap-true | charging_queue_wait_min | lower | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-true_swap-true | fleet_utilisation | higher | 1 | 0.013 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| queue_aware_partial-true_swap-true | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |

## Figures

- [kpi pwc partial-False swap-False](figures/kpi_pwc_partial-False_swap-False.pdf)
- [kpi charging queue wait min partial-False swap-False](figures/kpi_charging_queue_wait_min_partial-False_swap-False.pdf)
- [kpi fleet utilisation partial-False swap-False](figures/kpi_fleet_utilisation_partial-False_swap-False.pdf)
- [kpi pwc partial-False swap-True](figures/kpi_pwc_partial-False_swap-True.pdf)
- [kpi charging queue wait min partial-False swap-True](figures/kpi_charging_queue_wait_min_partial-False_swap-True.pdf)
- [kpi fleet utilisation partial-False swap-True](figures/kpi_fleet_utilisation_partial-False_swap-True.pdf)
- [kpi pwc partial-True swap-False](figures/kpi_pwc_partial-True_swap-False.pdf)
- [kpi charging queue wait min partial-True swap-False](figures/kpi_charging_queue_wait_min_partial-True_swap-False.pdf)
- [kpi fleet utilisation partial-True swap-False](figures/kpi_fleet_utilisation_partial-True_swap-False.pdf)
- [kpi pwc partial-True swap-True](figures/kpi_pwc_partial-True_swap-True.pdf)
- [kpi charging queue wait min partial-True swap-True](figures/kpi_charging_queue_wait_min_partial-True_swap-True.pdf)
- [kpi fleet utilisation partial-True swap-True](figures/kpi_fleet_utilisation_partial-True_swap-True.pdf)
- [pareto pwc energy](figures/pareto_pwc_energy.pdf)
- [soc predictive partial-true swap-true s1](figures/soc_predictive_partial-true_swap-true_s1.pdf)
- [activity predictive partial-true swap-true s1](figures/activity_predictive_partial-true_swap-true_s1.pdf)
- [stations predictive partial-true swap-true s1](figures/stations_predictive_partial-true_swap-true_s1.pdf)
- [soc queue aware partial-true swap-true s1](figures/soc_queue_aware_partial-true_swap-true_s1.pdf)
- [activity queue aware partial-true swap-true s1](figures/activity_queue_aware_partial-true_swap-true_s1.pdf)
- [stations queue aware partial-true swap-true s1](figures/stations_queue_aware_partial-true_swap-true_s1.pdf)
- [soc reactive partial-true swap-true s1](figures/soc_reactive_partial-true_swap-true_s1.pdf)
- [activity reactive partial-true swap-true s1](figures/activity_reactive_partial-true_swap-true_s1.pdf)
- [stations reactive partial-true swap-true s1](figures/stations_reactive_partial-true_swap-true_s1.pdf)
