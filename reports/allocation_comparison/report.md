# allocation_comparison

Seeds (30): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30

E1 holds QueueAware charging and the GCS planning group constant across all variants. Relays are scripted and no implicit relay tasks are injected. EA-CBBA runs on the same GCS group.

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| metric | greedy_nearest | hungarian_rolling | sequential_auction | insertion_alns | energy_aware_cbba |
|---|---|---|---|---|---|
| pwc | 0.648 [0.632, 0.664] (n=30) | 0.636 [0.615, 0.656] (n=30) | 0.648 [0.627, 0.669] (n=30) | 0.628 [0.608, 0.648] (n=30) | 0.626 [0.604, 0.648] (n=30) |
| energy_per_task_wh | 162.948 [156.676, 169.568] (n=30) | 197.087 [190.113, 204.510] (n=30) | 148.843 [143.563, 154.432] (n=30) | 177.179 [171.251, 183.296] (n=30) | 175.691 [169.322, 182.182] (n=30) |
| critical_response_time_s | 582.800 [539.158, 630.585] (n=30) | 349.590 [332.201, 366.938] (n=30) | 685.941 [599.378, 779.329] (n=30) | 337.728 [313.656, 362.366] (n=30) | 322.093 [298.855, 347.031] (n=30) |
| deadline_satisfaction_rate | 0.536 [0.522, 0.551] (n=30) | 0.444 [0.414, 0.474] (n=30) | 0.551 [0.533, 0.569] (n=30) | 0.476 [0.444, 0.507] (n=30) | 0.488 [0.462, 0.513] (n=30) |
| charging_queue_wait_min | 0.822 [0.555, 1.134] (n=30) | 0.786 [0.514, 1.097] (n=30) | 0.533 [0.335, 0.774] (n=30) | 0.553 [0.361, 0.785] (n=30) | 0.741 [0.498, 1.022] (n=30) |
| fleet_utilisation | 0.494 [0.482, 0.506] (n=30) | 0.434 [0.425, 0.444] (n=30) | 0.400 [0.389, 0.411] (n=30) | 0.455 [0.445, 0.466] (n=30) | 0.436 [0.424, 0.449] (n=30) |
| survey_coverage | 0.858 [0.840, 0.876] (n=30) | 0.822 [0.795, 0.847] (n=30) | 0.783 [0.753, 0.810] (n=30) | 0.788 [0.762, 0.810] (n=30) | 0.781 [0.747, 0.814] (n=30) |
| battery_depletion_events | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.033 [0.000, 0.100] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| reserve_violations | 1.067 [0.667, 1.467] (n=30) | 1.333 [0.933, 1.767] (n=30) | 0.700 [0.433, 0.967] (n=30) | 1.200 [0.867, 1.600] (n=30) | 1.300 [0.900, 1.700] (n=30) |
| comm_connectivity | 0.998 [0.997, 0.999] (n=30) | 0.994 [0.992, 0.995] (n=30) | 0.996 [0.995, 0.997] (n=30) | 0.994 [0.993, 0.995] (n=30) | 0.995 [0.994, 0.996] (n=30) |
| collisions | 0.000 [0.000, 0.000] (n=30) | 0.033 [0.000, 0.100] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| hazard_incursion_ticks | 0.000 [0.000, 0.000] (n=30) | 1.100 [0.000, 2.833] (n=30) | 0.033 [0.000, 0.100] (n=30) | 1.967 [0.400, 4.233] (n=30) | 1.067 [0.000, 2.867] (n=30) |
| invalid_plans | 0.033 [0.000, 0.100] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| tasks_completed | 53.500 [51.800, 55.133] (n=30) | 48.233 [46.000, 50.367] (n=30) | 54.100 [52.000, 56.100] (n=30) | 50.033 [48.200, 51.900] (n=30) | 49.667 [47.500, 51.800] (n=30) |
| allocations | 152.633 [142.567, 162.467] (n=30) | 150.533 [140.933, 160.367] (n=30) | 193.200 [183.132, 202.300] (n=30) | 158.400 [148.167, 167.900] (n=30) | 166.200 [157.967, 173.567] (n=30) |
| critical_released | 12.833 [12.333, 13.400] (n=30) | 12.733 [12.333, 13.167] (n=30) | 12.167 [11.767, 12.600] (n=30) | 13.033 [12.667, 13.433] (n=30) | 12.933 [12.533, 13.333] (n=30) |
| critical_started | 9.667 [9.133, 10.267] (n=30) | 9.933 [9.433, 10.467] (n=30) | 8.833 [8.167, 9.500] (n=30) | 9.800 [9.267, 10.333] (n=30) | 9.767 [9.233, 10.267] (n=30) |
| uav_failures | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.467 [2.967, 3.933] (n=30) | 3.500 [3.000, 4.000] (n=30) |
| station_visits | 27.667 [25.967, 29.367] (n=30) | 29.133 [27.433, 30.867] (n=30) | 34.100 [32.500, 35.767] (n=30) | 31.900 [30.100, 33.700] (n=30) | 31.133 [29.533, 32.733] (n=30) |
| decentralized_allocations | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| mode_switches | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| merges | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| implicit_relays | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| implicit_relays_completed | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| cbba_rounds_mean | - [-, -] (n=0) | - [-, -] (n=0) | - [-, -] (n=0) | - [-, -] (n=0) | 28.388 [27.888, 28.908] (n=30) |
| cbba_rounds_max | - [-, -] (n=0) | - [-, -] (n=0) | - [-, -] (n=0) | - [-, -] (n=0) | 51.967 [50.533, 53.467] (n=30) |
| cbba_messages | - [-, -] (n=0) | - [-, -] (n=0) | - [-, -] (n=0) | - [-, -] (n=0) | 217909.333 [198411.247, 236461.752] (n=30) |
| cbba_converged_frac | - [-, -] (n=0) | - [-, -] (n=0) | - [-, -] (n=0) | - [-, -] (n=0) | 1.000 [1.000, 1.000] (n=30) |
| cbba_resolutions | - [-, -] (n=0) | - [-, -] (n=0) | - [-, -] (n=0) | - [-, -] (n=0) | 0.000 [0.000, 0.000] (n=30) |
| gcs_latency_max_s | 1.711 [1.497, 1.949] (n=30) | 4.609 [4.374, 4.839] (n=30) | 4.474 [4.274, 4.701] (n=30) | 5.636 [5.308, 6.015] (n=30) | 6.851 [6.539, 7.183] (n=30) |
| decentralized_latency_max_s | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| replan_rounds | 143.000 [132.600, 153.101] (n=30) | 137.067 [127.667, 146.567] (n=30) | 185.133 [174.999, 194.167] (n=30) | 149.467 [139.133, 159.000] (n=30) | 156.900 [148.899, 164.233] (n=30) |
| replan_escalations | 11.533 [10.100, 13.000] (n=30) | 16.100 [14.933, 17.267] (n=30) | 8.467 [7.400, 9.500] (n=30) | 10.500 [9.467, 11.600] (n=30) | 10.467 [9.433, 11.600] (n=30) |
| replan_churn_mean | 0.027 [0.024, 0.031] (n=30) | 0.031 [0.027, 0.034] (n=30) | 0.024 [0.021, 0.029] (n=30) | 0.027 [0.022, 0.033] (n=30) | 0.021 [0.018, 0.025] (n=30) |
| replan_churn_max | 0.444 [0.406, 0.485] (n=30) | 0.431 [0.393, 0.470] (n=30) | 0.473 [0.432, 0.518] (n=30) | 0.432 [0.387, 0.479] (n=30) | 0.357 [0.319, 0.397] (n=30) |
| replan_moved_tasks | 35.367 [31.400, 39.700] (n=30) | 40.567 [36.933, 44.167] (n=30) | 65.300 [57.200, 74.100] (n=30) | 59.767 [50.266, 69.867] (n=30) | 50.867 [43.400, 59.733] (n=30) |
| latency_mean_s | 0.318 [0.279, 0.363] (n=30) | 0.464 [0.430, 0.498] (n=30) | 0.475 [0.433, 0.522] (n=30) | 0.689 [0.628, 0.751] (n=30) | 0.550 [0.494, 0.609] (n=30) |
| latency_p95_s | 0.953 [0.847, 1.073] (n=30) | 1.222 [1.137, 1.312] (n=30) | 1.684 [1.541, 1.834] (n=30) | 2.095 [1.913, 2.282] (n=30) | 1.705 [1.531, 1.890] (n=30) |
| latency_max_s | 1.837 [1.612, 2.084] (n=30) | 4.739 [4.489, 4.980] (n=30) | 4.630 [4.420, 4.869] (n=30) | 5.808 [5.476, 6.189] (n=30) | 7.026 [6.705, 7.371] (n=30) |
| wall_s | 82.174 [73.509, 91.791] (n=30) | 100.508 [94.036, 107.970] (n=30) | 121.110 [113.205, 130.387] (n=30) | 138.024 [128.953, 147.115] (n=30) | 120.052 [112.870, 127.600] (n=30) |

Paired Wilcoxon signed-rank vs `greedy_nearest` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| hungarian_rolling | pwc | higher | 30 | -0.012 | 14/14 | -0.202 | 0.3505 | 1.0000 | n.s. |
| hungarian_rolling | energy_per_task_wh | lower | 30 | 34.139 | 30/0 | 1.000 | 0.0000 | 0.0000 | worse |
| hungarian_rolling | critical_response_time_s | lower | 30 | -233.210 | 1/29 | -0.996 | 0.0000 | 0.0000 | better |
| hungarian_rolling | deadline_satisfaction_rate | higher | 30 | -0.092 | 3/26 | -0.922 | 0.0000 | 0.0001 | worse |
| hungarian_rolling | charging_queue_wait_min | lower | 30 | -0.035 | 15/15 | -0.041 | 0.8553 | 1.0000 | n.s. |
| hungarian_rolling | fleet_utilisation | higher | 30 | -0.060 | 2/28 | -0.957 | 0.0000 | 0.0000 | worse |
| hungarian_rolling | survey_coverage | higher | 30 | -0.036 | 9/21 | -0.488 | 0.0185 | 0.0926 | n.s. |
| hungarian_rolling | battery_depletion_events | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| hungarian_rolling | reserve_violations | lower | 30 | 0.267 | 16/9 | 0.225 | 0.3121 | 1.0000 | n.s. |
| hungarian_rolling | comm_connectivity | higher | 30 | -0.004 | 5/25 | -0.858 | 0.0000 | 0.0000 | worse |
| hungarian_rolling | latency_max_s | lower | 30 | 2.901 | 30/0 | 1.000 | 0.0000 | 0.0000 | worse |
| hungarian_rolling | wall_s | lower | 30 | 18.334 | 22/8 | 0.626 | 0.0020 | 0.0121 | worse |
| sequential_auction | pwc | higher | 30 | 0.000 | 14/15 | 0.062 | 0.7704 | 1.0000 | n.s. |
| sequential_auction | energy_per_task_wh | lower | 30 | -14.105 | 7/23 | -0.733 | 0.0002 | 0.0019 | better |
| sequential_auction | critical_response_time_s | lower | 30 | 103.141 | 18/12 | 0.329 | 0.1191 | 0.7145 | n.s. |
| sequential_auction | deadline_satisfaction_rate | higher | 30 | 0.015 | 20/10 | 0.305 | 0.1442 | 0.7145 | n.s. |
| sequential_auction | charging_queue_wait_min | lower | 30 | -0.289 | 10/17 | -0.339 | 0.1241 | 0.7145 | n.s. |
| sequential_auction | fleet_utilisation | higher | 30 | -0.094 | 1/29 | -0.991 | 0.0000 | 0.0000 | worse |
| sequential_auction | survey_coverage | higher | 30 | -0.075 | 7/23 | -0.712 | 0.0003 | 0.0028 | worse |
| sequential_auction | battery_depletion_events | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| sequential_auction | reserve_violations | lower | 30 | -0.367 | 6/12 | -0.357 | 0.1706 | 0.7145 | n.s. |
| sequential_auction | comm_connectivity | higher | 30 | -0.002 | 8/21 | -0.499 | 0.0190 | 0.1328 | n.s. |
| sequential_auction | latency_max_s | lower | 30 | 2.792 | 30/0 | 1.000 | 0.0000 | 0.0000 | worse |
| sequential_auction | wall_s | lower | 30 | 38.935 | 26/4 | 0.875 | 0.0000 | 0.0000 | worse |
| insertion_alns | pwc | higher | 30 | -0.020 | 12/18 | -0.359 | 0.0879 | 0.3518 | n.s. |
| insertion_alns | energy_per_task_wh | lower | 30 | 14.231 | 23/7 | 0.716 | 0.0003 | 0.0019 | worse |
| insertion_alns | critical_response_time_s | lower | 30 | -245.072 | 0/30 | -1.000 | 0.0000 | 0.0000 | better |
| insertion_alns | deadline_satisfaction_rate | higher | 30 | -0.060 | 7/22 | -0.692 | 0.0011 | 0.0057 | worse |
| insertion_alns | charging_queue_wait_min | lower | 30 | -0.268 | 16/14 | -0.243 | 0.2534 | 0.7603 | n.s. |
| insertion_alns | fleet_utilisation | higher | 30 | -0.039 | 4/26 | -0.858 | 0.0000 | 0.0000 | worse |
| insertion_alns | survey_coverage | higher | 30 | -0.070 | 5/25 | -0.802 | 0.0000 | 0.0002 | worse |
| insertion_alns | battery_depletion_events | lower | 30 | 0.033 | 1/0 | 1.000 | 0.3173 | 0.7603 | n.s. |
| insertion_alns | reserve_violations | lower | 30 | 0.133 | 12/9 | 0.177 | 0.4557 | 0.7603 | n.s. |
| insertion_alns | comm_connectivity | higher | 30 | -0.004 | 4/26 | -0.875 | 0.0000 | 0.0000 | worse |
| insertion_alns | latency_max_s | lower | 30 | 3.971 | 30/0 | 1.000 | 0.0000 | 0.0000 | worse |
| insertion_alns | wall_s | lower | 30 | 55.850 | 26/4 | 0.914 | 0.0000 | 0.0000 | worse |
| energy_aware_cbba | pwc | higher | 30 | -0.022 | 13/17 | -0.308 | 0.1460 | 0.5840 | n.s. |
| energy_aware_cbba | energy_per_task_wh | lower | 30 | 12.743 | 24/6 | 0.712 | 0.0003 | 0.0024 | worse |
| energy_aware_cbba | critical_response_time_s | lower | 30 | -260.707 | 0/30 | -1.000 | 0.0000 | 0.0000 | better |
| energy_aware_cbba | deadline_satisfaction_rate | higher | 30 | -0.048 | 8/21 | -0.701 | 0.0010 | 0.0052 | worse |
| energy_aware_cbba | charging_queue_wait_min | lower | 30 | -0.081 | 13/16 | -0.136 | 0.5235 | 1.0000 | n.s. |
| energy_aware_cbba | fleet_utilisation | higher | 30 | -0.058 | 2/28 | -0.957 | 0.0000 | 0.0000 | worse |
| energy_aware_cbba | survey_coverage | higher | 30 | -0.077 | 7/23 | -0.669 | 0.0009 | 0.0052 | worse |
| energy_aware_cbba | battery_depletion_events | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| energy_aware_cbba | reserve_violations | lower | 30 | 0.233 | 11/8 | 0.237 | 0.3551 | 1.0000 | n.s. |
| energy_aware_cbba | comm_connectivity | higher | 30 | -0.004 | 3/27 | -0.854 | 0.0000 | 0.0001 | worse |
| energy_aware_cbba | latency_max_s | lower | 30 | 5.189 | 30/0 | 1.000 | 0.0000 | 0.0000 | worse |
| energy_aware_cbba | wall_s | lower | 30 | 37.878 | 27/3 | 0.845 | 0.0000 | 0.0001 | worse |

Ratio of means (paired by seed, bootstrap 95% CI):

| ratio | variants | metric | ratio | 95% CI | n |
|---|---|---|---|---|---|
| alns_energy_over_greedy | `insertion_alns` / `greedy_nearest` | energy_per_task_wh | 1.087 | [1.049, 1.128] | 30 |
| cbba_energy_over_greedy | `energy_aware_cbba` / `greedy_nearest` | energy_per_task_wh | 1.078 | [1.040, 1.122] | 30 |

## Figures

- [activity energy aware cbba s1](figures/activity_energy_aware_cbba_s1.pdf)
- [activity greedy nearest s1](figures/activity_greedy_nearest_s1.pdf)
- [activity hungarian rolling s1](figures/activity_hungarian_rolling_s1.pdf)
- [activity insertion alns s1](figures/activity_insertion_alns_s1.pdf)
- [activity sequential auction s1](figures/activity_sequential_auction_s1.pdf)
- [kpi critical response time s](figures/kpi_critical_response_time_s.pdf)
- [kpi deadline satisfaction rate](figures/kpi_deadline_satisfaction_rate.pdf)
- [kpi energy per task wh](figures/kpi_energy_per_task_wh.pdf)
- [kpi pwc](figures/kpi_pwc.pdf)
- [pareto pwc energy](figures/pareto_pwc_energy.pdf)
- [response cdf](figures/response_cdf.pdf)
- [soc energy aware cbba s1](figures/soc_energy_aware_cbba_s1.pdf)
- [soc greedy nearest s1](figures/soc_greedy_nearest_s1.pdf)
- [soc hungarian rolling s1](figures/soc_hungarian_rolling_s1.pdf)
- [soc insertion alns s1](figures/soc_insertion_alns_s1.pdf)
- [soc sequential auction s1](figures/soc_sequential_auction_s1.pdf)
- [stations energy aware cbba s1](figures/stations_energy_aware_cbba_s1.pdf)
- [stations greedy nearest s1](figures/stations_greedy_nearest_s1.pdf)
- [stations hungarian rolling s1](figures/stations_hungarian_rolling_s1.pdf)
- [stations insertion alns s1](figures/stations_insertion_alns_s1.pdf)
- [stations sequential auction s1](figures/stations_sequential_auction_s1.pdf)

## Discussion

The fastest mean critical response came from EA-CBBA (5.37 minutes), followed
by insertion with ALNS (5.63 minutes). GreedyNearest and SequentialAuction
had the highest mean PWC (64.8% each, rounded), while SequentialAuction had
the lowest mean energy use per completed task (148.84 Wh). None of the
allocator means reached the 90% PWC or four-minute response target.

Insertion with ALNS traded faster critical response for 8.7% more Wh per
completed task than the queue-aware greedy baseline. One VTOL depleted while
attempting an emergency landing in ALNS seed 25. Hungarian seed 26 recorded
one collision, and Greedy seed 7 recorded one projected station-capacity
violation. Event details and the default-scenario KPI analysis are in the
[Phase 9 progress report](../../docs/progress/phase-9.md).
