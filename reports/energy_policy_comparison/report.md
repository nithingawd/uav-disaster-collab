# energy_policy_comparison

Seeds (30): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30

E2 crosses the three charging policies with partial charging and swap availability. The baseline uses the fixed 20% reactive trigger, full charging and no swaps.

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| variant | battery_depletion_events | reserve_violations | charging_queue_wait_min | fleet_utilisation | pwc |
|---|---|---|---|---|---|
| reactive_partial-false_swap-false | 0.033 [0.000, 0.100] (n=30) | 3.700 [2.933, 4.500] (n=30) | 3.012 [2.488, 3.536] (n=30) | 0.481 [0.468, 0.494] (n=30) | 0.529 [0.513, 0.544] (n=30) |
| reactive_partial-false_swap-true | 0.033 [0.000, 0.100] (n=30) | 3.200 [2.533, 3.900] (n=30) | 2.169 [1.637, 2.715] (n=30) | 0.473 [0.462, 0.484] (n=30) | 0.612 [0.597, 0.626] (n=30) |
| reactive_partial-true_swap-false | 0.033 [0.000, 0.100] (n=30) | 3.700 [2.933, 4.500] (n=30) | 3.012 [2.488, 3.536] (n=30) | 0.481 [0.468, 0.494] (n=30) | 0.529 [0.513, 0.544] (n=30) |
| reactive_partial-true_swap-true | 0.033 [0.000, 0.100] (n=30) | 3.200 [2.533, 3.900] (n=30) | 2.169 [1.637, 2.715] (n=30) | 0.473 [0.462, 0.484] (n=30) | 0.612 [0.597, 0.626] (n=30) |
| predictive_partial-false_swap-false | 0.067 [0.000, 0.167] (n=30) | 2.867 [2.333, 3.433] (n=30) | 2.305 [2.007, 2.603] (n=30) | 0.529 [0.518, 0.540] (n=30) | 0.482 [0.463, 0.500] (n=30) |
| predictive_partial-false_swap-true | 0.000 [0.000, 0.000] (n=30) | 0.700 [0.433, 1.000] (n=30) | 0.887 [0.550, 1.281] (n=30) | 0.445 [0.434, 0.456] (n=30) | 0.608 [0.587, 0.628] (n=30) |
| predictive_partial-true_swap-false | 0.067 [0.000, 0.167] (n=30) | 2.867 [2.333, 3.433] (n=30) | 2.305 [2.007, 2.603] (n=30) | 0.529 [0.518, 0.540] (n=30) | 0.482 [0.463, 0.500] (n=30) |
| predictive_partial-true_swap-true | 0.000 [0.000, 0.000] (n=30) | 0.700 [0.433, 1.000] (n=30) | 0.887 [0.550, 1.281] (n=30) | 0.445 [0.434, 0.456] (n=30) | 0.608 [0.587, 0.628] (n=30) |
| queue_aware_partial-false_swap-false | 0.067 [0.000, 0.167] (n=30) | 2.967 [2.400, 3.533] (n=30) | 1.625 [1.276, 1.996] (n=30) | 0.526 [0.517, 0.535] (n=30) | 0.482 [0.465, 0.498] (n=30) |
| queue_aware_partial-false_swap-true | 0.000 [0.000, 0.000] (n=30) | 1.267 [0.800, 1.800] (n=30) | 0.518 [0.314, 0.752] (n=30) | 0.443 [0.429, 0.458] (n=30) | 0.617 [0.594, 0.639] (n=30) |
| queue_aware_partial-true_swap-false | 0.033 [0.000, 0.100] (n=30) | 2.833 [2.367, 3.300] (n=30) | 1.656 [1.267, 2.068] (n=30) | 0.519 [0.509, 0.528] (n=30) | 0.486 [0.467, 0.504] (n=30) |
| queue_aware_partial-true_swap-true | 0.000 [0.000, 0.000] (n=30) | 1.467 [1.000, 2.000] (n=30) | 0.469 [0.316, 0.635] (n=30) | 0.448 [0.436, 0.462] (n=30) | 0.611 [0.586, 0.636] (n=30) |

Per-run values for every recorded metric are in [results.csv](results.csv).

Paired Wilcoxon signed-rank vs `reactive_partial-false_swap-false` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| reactive_partial-false_swap-true | battery_depletion_events | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| reactive_partial-false_swap-true | reserve_violations | lower | 30 | -0.500 | 6/17 | -0.413 | 0.0755 | 0.1817 | n.s. |
| reactive_partial-false_swap-true | charging_queue_wait_min | lower | 30 | -0.843 | 4/26 | -0.824 | 0.0000 | 0.0001 | better |
| reactive_partial-false_swap-true | fleet_utilisation | higher | 30 | -0.008 | 10/20 | -0.394 | 0.0606 | 0.1817 | n.s. |
| reactive_partial-false_swap-true | pwc | higher | 30 | 0.083 | 30/0 | 1.000 | 0.0000 | 0.0000 | better |
| reactive_partial-true_swap-false | battery_depletion_events | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| reactive_partial-true_swap-false | reserve_violations | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| reactive_partial-true_swap-false | charging_queue_wait_min | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| reactive_partial-true_swap-false | fleet_utilisation | higher | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| reactive_partial-true_swap-false | pwc | higher | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| reactive_partial-true_swap-true | battery_depletion_events | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| reactive_partial-true_swap-true | reserve_violations | lower | 30 | -0.500 | 6/17 | -0.413 | 0.0755 | 0.1817 | n.s. |
| reactive_partial-true_swap-true | charging_queue_wait_min | lower | 30 | -0.843 | 4/26 | -0.824 | 0.0000 | 0.0001 | better |
| reactive_partial-true_swap-true | fleet_utilisation | higher | 30 | -0.008 | 10/20 | -0.394 | 0.0606 | 0.1817 | n.s. |
| reactive_partial-true_swap-true | pwc | higher | 30 | 0.083 | 30/0 | 1.000 | 0.0000 | 0.0000 | better |
| predictive_partial-false_swap-false | battery_depletion_events | lower | 30 | 0.033 | 2/1 | 0.333 | 0.5637 | 0.5637 | n.s. |
| predictive_partial-false_swap-false | reserve_violations | lower | 30 | -0.833 | 10/15 | -0.486 | 0.0313 | 0.0938 | n.s. |
| predictive_partial-false_swap-false | charging_queue_wait_min | lower | 30 | -0.708 | 11/19 | -0.419 | 0.0449 | 0.0938 | n.s. |
| predictive_partial-false_swap-false | fleet_utilisation | higher | 30 | 0.048 | 27/3 | 0.875 | 0.0000 | 0.0000 | better |
| predictive_partial-false_swap-false | pwc | higher | 30 | -0.047 | 2/25 | -0.926 | 0.0000 | 0.0001 | worse |
| predictive_partial-false_swap-true | battery_depletion_events | lower | 30 | -0.033 | 0/1 | -1.000 | 0.3173 | 0.3173 | n.s. |
| predictive_partial-false_swap-true | reserve_violations | lower | 30 | -3.000 | 3/25 | -0.956 | 0.0000 | 0.0000 | better |
| predictive_partial-false_swap-true | charging_queue_wait_min | lower | 30 | -2.126 | 2/28 | -0.961 | 0.0000 | 0.0000 | better |
| predictive_partial-false_swap-true | fleet_utilisation | higher | 30 | -0.036 | 8/22 | -0.763 | 0.0001 | 0.0002 | worse |
| predictive_partial-false_swap-true | pwc | higher | 30 | 0.079 | 28/2 | 0.953 | 0.0000 | 0.0000 | better |
| predictive_partial-true_swap-false | battery_depletion_events | lower | 30 | 0.033 | 2/1 | 0.333 | 0.5637 | 0.5637 | n.s. |
| predictive_partial-true_swap-false | reserve_violations | lower | 30 | -0.833 | 10/15 | -0.486 | 0.0313 | 0.0938 | n.s. |
| predictive_partial-true_swap-false | charging_queue_wait_min | lower | 30 | -0.708 | 11/19 | -0.419 | 0.0449 | 0.0938 | n.s. |
| predictive_partial-true_swap-false | fleet_utilisation | higher | 30 | 0.048 | 27/3 | 0.875 | 0.0000 | 0.0000 | better |
| predictive_partial-true_swap-false | pwc | higher | 30 | -0.047 | 2/25 | -0.926 | 0.0000 | 0.0001 | worse |
| predictive_partial-true_swap-true | battery_depletion_events | lower | 30 | -0.033 | 0/1 | -1.000 | 0.3173 | 0.3173 | n.s. |
| predictive_partial-true_swap-true | reserve_violations | lower | 30 | -3.000 | 3/25 | -0.956 | 0.0000 | 0.0000 | better |
| predictive_partial-true_swap-true | charging_queue_wait_min | lower | 30 | -2.126 | 2/28 | -0.961 | 0.0000 | 0.0000 | better |
| predictive_partial-true_swap-true | fleet_utilisation | higher | 30 | -0.036 | 8/22 | -0.763 | 0.0001 | 0.0002 | worse |
| predictive_partial-true_swap-true | pwc | higher | 30 | 0.079 | 28/2 | 0.953 | 0.0000 | 0.0000 | better |
| queue_aware_partial-false_swap-false | battery_depletion_events | lower | 30 | 0.033 | 2/1 | 0.333 | 0.5637 | 0.5637 | n.s. |
| queue_aware_partial-false_swap-false | reserve_violations | lower | 30 | -0.733 | 11/14 | -0.375 | 0.0973 | 0.1946 | n.s. |
| queue_aware_partial-false_swap-false | charging_queue_wait_min | lower | 30 | -1.388 | 6/24 | -0.665 | 0.0010 | 0.0029 | better |
| queue_aware_partial-false_swap-false | fleet_utilisation | higher | 30 | 0.045 | 27/3 | 0.897 | 0.0000 | 0.0000 | better |
| queue_aware_partial-false_swap-false | pwc | higher | 30 | -0.047 | 2/27 | -0.949 | 0.0000 | 0.0000 | worse |
| queue_aware_partial-false_swap-true | battery_depletion_events | lower | 30 | -0.033 | 0/1 | -1.000 | 0.3173 | 0.3173 | n.s. |
| queue_aware_partial-false_swap-true | reserve_violations | lower | 30 | -2.433 | 2/24 | -0.846 | 0.0001 | 0.0003 | better |
| queue_aware_partial-false_swap-true | charging_queue_wait_min | lower | 30 | -2.494 | 1/29 | -0.991 | 0.0000 | 0.0000 | better |
| queue_aware_partial-false_swap-true | fleet_utilisation | higher | 30 | -0.038 | 5/25 | -0.768 | 0.0001 | 0.0003 | worse |
| queue_aware_partial-false_swap-true | pwc | higher | 30 | 0.088 | 28/2 | 0.953 | 0.0000 | 0.0000 | better |
| queue_aware_partial-true_swap-false | battery_depletion_events | lower | 30 | 0.000 | 1/1 | 0.000 | 1.0000 | 1.0000 | n.s. |
| queue_aware_partial-true_swap-false | reserve_violations | lower | 30 | -0.867 | 12/15 | -0.402 | 0.0653 | 0.1306 | n.s. |
| queue_aware_partial-true_swap-false | charging_queue_wait_min | lower | 30 | -1.357 | 7/23 | -0.690 | 0.0006 | 0.0017 | better |
| queue_aware_partial-true_swap-false | fleet_utilisation | higher | 30 | 0.037 | 27/3 | 0.772 | 0.0001 | 0.0003 | better |
| queue_aware_partial-true_swap-false | pwc | higher | 30 | -0.042 | 3/27 | -0.892 | 0.0000 | 0.0000 | worse |
| queue_aware_partial-true_swap-true | battery_depletion_events | lower | 30 | -0.033 | 0/1 | -1.000 | 0.3173 | 0.3173 | n.s. |
| queue_aware_partial-true_swap-true | reserve_violations | lower | 30 | -2.233 | 5/23 | -0.828 | 0.0001 | 0.0003 | better |
| queue_aware_partial-true_swap-true | charging_queue_wait_min | lower | 30 | -2.544 | 2/28 | -0.987 | 0.0000 | 0.0000 | better |
| queue_aware_partial-true_swap-true | fleet_utilisation | higher | 30 | -0.033 | 10/20 | -0.609 | 0.0028 | 0.0055 | worse |
| queue_aware_partial-true_swap-true | pwc | higher | 30 | 0.082 | 27/3 | 0.888 | 0.0000 | 0.0000 | better |

Ratio of means (paired by seed, bootstrap 95% CI):

| ratio | variants | metric | ratio | 95% CI | n |
|---|---|---|---|---|---|
| queue_wait_matched | `queue_aware_partial-true_swap-true` / `reactive_partial-true_swap-true` | charging_queue_wait_min | 0.216 | [0.140, 0.326] | 30 |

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
- [response cdf](figures/response_cdf.pdf)

## Discussion

Under matched conditions with swaps and partial charging enabled, QueueAware
reduced mean wait from 2.17 to 0.47 minutes. The 78.4% reduction (95% paired
bootstrap interval 67.4% to 86.0%) met the 30% queue-wait target. Mean station
visits increased from 25.9 to 30.8 per mission, so the lower mean wait
coincided with more charging-station visits. Mean PWC stayed close at 61.2%
and 61.1%, respectively, and productive airborne utilisation fell from
47.3% to 44.8%.

The partial-charge toggle produced the same mean PWC and queue wait under
each matched swap setting for Reactive and Predictive. Under QueueAware,
enabling swaps shortened mean queue wait from 1.66 to 0.47 minutes when
partial charging was enabled.

The 360 missions recorded 11 depletion events, 884 reserve entries, zero
invalid plans and zero collisions. All 11 depletions followed explicit
emergency-landing commands. They occurred in three distinct seed, UAV and
time combinations, repeated across related treatments. The QueueAware
treatment with both features enabled had zero depletions and 44 reserve
entries across its 30 missions. Detailed logs are retained under the
experiment directory's local `runs/` tree.
