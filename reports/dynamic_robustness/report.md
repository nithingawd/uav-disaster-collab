# dynamic_robustness

Seeds (30): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30

E6 varies one factor at a time from the default earthquake scenario. MTBF is per UAV in seconds and arrival rate is tasks per minute. The extra outages each last 20 minutes and begin at T+15 and T+55 minutes.

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| metric | default | mtbf_10000 | mtbf_5000 | arrivals_1 | arrivals_2 | outages_0 | outages_3 |
|---|---|---|---|---|---|---|---|
| pwc | 0.623 [0.600, 0.645] (n=30) | 0.583 [0.562, 0.605] (n=30) | 0.505 [0.477, 0.533] (n=30) | 0.519 [0.497, 0.539] (n=30) | 0.386 [0.367, 0.406] (n=30) | 0.625 [0.606, 0.642] (n=30) | 0.598 [0.577, 0.620] (n=30) |
| energy_per_task_wh | 179.572 [171.226, 188.543] (n=30) | 181.551 [175.315, 187.978] (n=30) | 183.901 [174.893, 193.786] (n=30) | 161.712 [155.102, 169.146] (n=30) | 144.540 [139.037, 150.079] (n=30) | 178.040 [172.601, 183.515] (n=30) | 193.625 [185.485, 202.313] (n=30) |
| critical_response_time_s | 341.996 [320.314, 364.962] (n=30) | 347.530 [326.898, 368.981] (n=30) | 348.980 [322.949, 375.693] (n=30) | 360.044 [326.848, 395.810] (n=30) | 353.451 [334.527, 373.767] (n=30) | 341.607 [320.057, 364.624] (n=30) | 338.554 [316.152, 362.186] (n=30) |
| deadline_satisfaction_rate | 0.474 [0.443, 0.506] (n=30) | 0.418 [0.387, 0.452] (n=30) | 0.339 [0.311, 0.367] (n=30) | 0.328 [0.305, 0.352] (n=30) | 0.208 [0.196, 0.220] (n=30) | 0.475 [0.446, 0.502] (n=30) | 0.427 [0.402, 0.453] (n=30) |
| charging_queue_wait_min | 0.663 [0.455, 0.900] (n=30) | 0.341 [0.192, 0.529] (n=30) | 0.155 [0.048, 0.283] (n=30) | 0.396 [0.264, 0.539] (n=30) | 0.485 [0.273, 0.729] (n=30) | 0.782 [0.524, 1.059] (n=30) | 0.803 [0.554, 1.090] (n=30) |
| fleet_utilisation | 0.456 [0.444, 0.470] (n=30) | 0.464 [0.454, 0.474] (n=30) | 0.489 [0.477, 0.501] (n=30) | 0.430 [0.419, 0.441] (n=30) | 0.393 [0.380, 0.405] (n=30) | 0.458 [0.446, 0.472] (n=30) | 0.445 [0.433, 0.456] (n=30) |
| survey_coverage | 0.816 [0.797, 0.834] (n=30) | 0.745 [0.707, 0.782] (n=30) | 0.617 [0.560, 0.672] (n=30) | 0.676 [0.640, 0.707] (n=30) | 0.471 [0.434, 0.508] (n=30) | 0.798 [0.778, 0.817] (n=30) | 0.763 [0.730, 0.793] (n=30) |
| battery_depletion_events | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.033 [0.000, 0.100] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| reserve_violations | 1.433 [0.867, 2.100] (n=30) | 1.433 [1.067, 1.867] (n=30) | 0.867 [0.567, 1.200] (n=30) | 1.133 [0.767, 1.533] (n=30) | 1.267 [0.900, 1.667] (n=30) | 1.133 [0.700, 1.633] (n=30) | 1.767 [1.233, 2.333] (n=30) |
| comm_connectivity | 0.992 [0.990, 0.994] (n=30) | 0.991 [0.989, 0.993] (n=30) | 0.994 [0.992, 0.996] (n=30) | 0.993 [0.991, 0.994] (n=30) | 0.991 [0.989, 0.993] (n=30) | 0.992 [0.990, 0.993] (n=30) | 0.994 [0.992, 0.996] (n=30) |
| collisions | 0.000 [0.000, 0.000] (n=30) | 0.033 [0.000, 0.100] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.033 [0.000, 0.100] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| hazard_incursion_ticks | 1.600 [0.033, 3.767] (n=30) | 1.267 [0.000, 3.400] (n=30) | 1.733 [0.000, 3.900] (n=30) | 1.467 [0.000, 3.933] (n=30) | 0.533 [0.000, 1.600] (n=30) | 1.600 [0.033, 3.767] (n=30) | 1.600 [0.067, 3.667] (n=30) |
| invalid_plans | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.033 [0.000, 0.100] (n=30) |
| tasks_completed | 49.600 [47.567, 51.533] (n=30) | 44.933 [43.033, 46.933] (n=30) | 37.200 [34.767, 39.500] (n=30) | 57.633 [54.767, 60.433] (n=30) | 65.333 [61.900, 68.600] (n=30) | 49.467 [47.733, 51.267] (n=30) | 46.633 [44.933, 48.401] (n=30) |
| allocations | 164.333 [153.567, 173.767] (n=30) | 145.567 [133.500, 156.800] (n=30) | 110.967 [97.000, 124.967] (n=30) | 171.167 [161.533, 180.867] (n=30) | 216.933 [207.567, 226.300] (n=30) | 156.200 [142.433, 168.933] (n=30) | 164.467 [155.167, 172.700] (n=30) |
| critical_released | 12.967 [12.567, 13.367] (n=30) | 13.033 [12.633, 13.500] (n=30) | 12.833 [12.433, 13.267] (n=30) | 12.833 [12.433, 13.267] (n=30) | 12.900 [12.467, 13.400] (n=30) | 13.000 [12.600, 13.400] (n=30) | 12.867 [12.500, 13.267] (n=30) |
| critical_started | 9.767 [9.333, 10.233] (n=30) | 9.800 [9.300, 10.333] (n=30) | 9.400 [8.933, 9.900] (n=30) | 9.867 [9.400, 10.367] (n=30) | 9.933 [9.467, 10.400] (n=30) | 9.833 [9.400, 10.300] (n=30) | 9.733 [9.333, 10.133] (n=30) |
| uav_failures | 3.500 [3.000, 4.000] (n=30) | 6.300 [5.633, 6.967] (n=30) | 9.067 [8.433, 9.667] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) |
| station_visits | 30.300 [28.467, 32.133] (n=30) | 26.433 [24.233, 28.667] (n=30) | 18.400 [16.433, 20.400] (n=30) | 27.867 [26.167, 29.600] (n=30) | 28.133 [26.900, 29.367] (n=30) | 28.300 [26.500, 30.067] (n=30) | 28.967 [27.533, 30.433] (n=30) |
| decentralized_allocations | 1.500 [0.933, 2.100] (n=30) | 1.700 [1.167, 2.300] (n=30) | 1.000 [0.567, 1.433] (n=30) | 2.133 [1.333, 3.100] (n=30) | 4.167 [2.867, 5.601] (n=30) | 1.433 [0.900, 2.067] (n=30) | 1.133 [0.567, 1.833] (n=30) |
| mode_switches | 9.200 [7.500, 10.900] (n=30) | 8.967 [7.067, 10.967] (n=30) | 5.000 [3.499, 6.633] (n=30) | 8.733 [6.833, 10.633] (n=30) | 7.567 [6.033, 9.100] (n=30) | 9.267 [7.400, 11.133] (n=30) | 6.600 [4.833, 8.501] (n=30) |
| merges | 0.767 [0.467, 1.100] (n=30) | 0.733 [0.500, 0.967] (n=30) | 0.400 [0.200, 0.633] (n=30) | 0.667 [0.400, 0.933] (n=30) | 1.300 [0.900, 1.700] (n=30) | 0.667 [0.333, 1.067] (n=30) | 0.367 [0.133, 0.667] (n=30) |
| implicit_relays | 2.100 [1.567, 2.700] (n=30) | 1.633 [1.233, 2.067] (n=30) | 0.700 [0.400, 1.033] (n=30) | 1.867 [1.333, 2.467] (n=30) | 2.133 [1.700, 2.600] (n=30) | 1.600 [1.100, 2.133] (n=30) | 4.367 [3.667, 5.133] (n=30) |
| implicit_relays_completed | 0.133 [0.000, 0.367] (n=30) | 0.133 [0.000, 0.367] (n=30) | 0.100 [0.000, 0.233] (n=30) | 0.200 [0.067, 0.400] (n=30) | 0.367 [0.167, 0.567] (n=30) | 0.233 [0.033, 0.500] (n=30) | 0.567 [0.300, 0.833] (n=30) |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| cbba_rounds_mean | 4.648 [2.477, 7.199] (n=18) | 3.641 [2.221, 5.347] (n=21) | 2.190 [1.786, 2.857] (n=14) | 3.573 [1.905, 5.875] (n=20) | 4.935 [3.532, 6.535] (n=23) | 3.974 [2.447, 5.763] (n=19) | 3.704 [1.750, 6.440] (n=12) |
| cbba_rounds_max | 6.333 [3.167, 9.944] (n=18) | 4.667 [2.714, 6.762] (n=21) | 2.214 [1.786, 2.857] (n=14) | 4.550 [1.950, 7.700] (n=20) | 9.870 [6.565, 13.522] (n=23) | 5.158 [3.000, 7.789] (n=19) | 5.750 [1.833, 11.917] (n=12) |
| cbba_messages | 34.222 [4.667, 83.667] (n=18) | 13.143 [3.905, 24.286] (n=21) | 0.857 [0.000, 2.571] (n=14) | 20.200 [0.000, 48.800] (n=20) | 56.435 [23.478, 97.478] (n=23) | 25.368 [4.421, 60.737] (n=19) | 85.167 [0.000, 209.333] (n=12) |
| cbba_converged_frac | 1.000 [1.000, 1.000] (n=18) | 1.000 [1.000, 1.000] (n=21) | 1.000 [1.000, 1.000] (n=14) | 1.000 [1.000, 1.000] (n=20) | 1.000 [1.000, 1.000] (n=23) | 1.000 [1.000, 1.000] (n=19) | 1.000 [1.000, 1.000] (n=12) |
| cbba_resolutions | 0.000 [0.000, 0.000] (n=18) | 0.000 [0.000, 0.000] (n=21) | 0.000 [0.000, 0.000] (n=14) | 0.000 [0.000, 0.000] (n=20) | 0.000 [0.000, 0.000] (n=23) | 0.000 [0.000, 0.000] (n=19) | 0.000 [0.000, 0.000] (n=12) |
| gcs_latency_max_s | 4.863 [4.636, 5.090] (n=30) | 5.308 [5.027, 5.627] (n=30) | 4.992 [4.728, 5.273] (n=30) | 4.825 [4.661, 4.982] (n=30) | 5.253 [5.028, 5.494] (n=30) | 5.040 [4.780, 5.315] (n=30) | 4.834 [4.634, 5.096] (n=30) |
| decentralized_latency_max_s | 0.128 [0.082, 0.175] (n=30) | 0.220 [0.133, 0.322] (n=30) | 0.114 [0.063, 0.170] (n=30) | 0.256 [0.164, 0.353] (n=30) | 0.522 [0.378, 0.667] (n=30) | 0.144 [0.080, 0.223] (n=30) | 0.099 [0.050, 0.158] (n=30) |
| replan_rounds | 154.100 [143.799, 163.367] (n=30) | 135.633 [123.533, 146.901] (n=30) | 102.333 [88.700, 115.901] (n=30) | 151.233 [142.033, 160.333] (n=30) | 170.667 [162.900, 178.633] (n=30) | 145.700 [132.367, 158.167] (n=30) | 152.700 [143.900, 160.433] (n=30) |
| replan_escalations | 12.033 [10.600, 13.567] (n=30) | 11.867 [10.667, 13.200] (n=30) | 11.133 [10.033, 12.300] (n=30) | 22.200 [20.200, 24.133] (n=30) | 49.867 [46.600, 53.034] (n=30) | 12.200 [10.833, 13.700] (n=30) | 14.033 [12.700, 15.433] (n=30) |
| replan_churn_mean | 0.028 [0.023, 0.033] (n=30) | 0.041 [0.033, 0.051] (n=30) | 0.062 [0.053, 0.071] (n=30) | 0.060 [0.054, 0.066] (n=30) | 0.099 [0.091, 0.106] (n=30) | 0.029 [0.024, 0.035] (n=30) | 0.032 [0.029, 0.037] (n=30) |
| replan_churn_max | 0.430 [0.397, 0.462] (n=30) | 0.464 [0.434, 0.495] (n=30) | 0.564 [0.513, 0.622] (n=30) | 0.485 [0.454, 0.517] (n=30) | 0.556 [0.529, 0.582] (n=30) | 0.406 [0.375, 0.438] (n=30) | 0.455 [0.416, 0.496] (n=30) |
| replan_moved_tasks | 66.967 [57.400, 77.100] (n=30) | 75.533 [65.567, 86.133] (n=30) | 78.733 [70.233, 87.733] (n=30) | 184.367 [168.667, 199.600] (n=30) | 407.667 [379.200, 436.635] (n=30) | 64.933 [55.933, 74.533] (n=30) | 78.167 [69.867, 86.833] (n=30) |
| latency_mean_s | 0.565 [0.519, 0.615] (n=30) | 0.568 [0.515, 0.628] (n=30) | 0.650 [0.605, 0.698] (n=30) | 0.927 [0.866, 0.989] (n=30) | 1.736 [1.636, 1.836] (n=30) | 0.505 [0.455, 0.557] (n=30) | 0.607 [0.557, 0.657] (n=30) |
| latency_p95_s | 1.656 [1.520, 1.815] (n=30) | 1.627 [1.485, 1.781] (n=30) | 1.741 [1.626, 1.866] (n=30) | 2.540 [2.366, 2.716] (n=30) | 4.313 [4.071, 4.553] (n=30) | 1.507 [1.381, 1.637] (n=30) | 1.838 [1.697, 1.979] (n=30) |
| latency_max_s | 5.055 [4.816, 5.294] (n=30) | 5.513 [5.218, 5.852] (n=30) | 5.182 [4.891, 5.490] (n=30) | 5.084 [4.917, 5.246] (n=30) | 6.329 [5.901, 6.780] (n=30) | 5.210 [4.935, 5.500] (n=30) | 5.025 [4.805, 5.312] (n=30) |
| wall_s | 122.319 [114.622, 130.170] (n=30) | 108.096 [101.688, 114.620] (n=30) | 95.470 [87.505, 103.775] (n=30) | 176.710 [166.252, 188.433] (n=30) | 334.806 [312.654, 358.106] (n=30) | 107.424 [99.202, 116.262] (n=30) | 128.805 [119.188, 138.321] (n=30) |

Paired Wilcoxon signed-rank vs `default` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| mtbf_10000 | pwc | higher | 30 | -0.040 | 5/22 | -0.683 | 0.0019 | 0.0058 | worse |
| mtbf_10000 | latency_p95_s | lower | 30 | -0.030 | 12/18 | -0.148 | 0.4898 | 0.4898 | n.s. |
| mtbf_10000 | latency_max_s | lower | 30 | 0.458 | 21/9 | 0.428 | 0.0405 | 0.0810 | n.s. |
| mtbf_10000 | replan_churn_mean | lower | 30 | 0.013 | 25/5 | 0.794 | 0.0000 | 0.0002 | worse |
| mtbf_5000 | pwc | higher | 30 | -0.118 | 2/28 | -0.974 | 0.0000 | 0.0000 | worse |
| mtbf_5000 | latency_p95_s | lower | 30 | 0.085 | 18/12 | 0.286 | 0.1772 | 0.3544 | n.s. |
| mtbf_5000 | latency_max_s | lower | 30 | 0.127 | 14/16 | 0.011 | 0.9677 | 0.9677 | n.s. |
| mtbf_5000 | replan_churn_mean | lower | 30 | 0.034 | 29/1 | 0.991 | 0.0000 | 0.0000 | worse |
| arrivals_1 | pwc | higher | 30 | -0.105 | 1/29 | -0.987 | 0.0000 | 0.0000 | worse |
| arrivals_1 | latency_p95_s | lower | 30 | 0.884 | 28/2 | 0.961 | 0.0000 | 0.0000 | worse |
| arrivals_1 | latency_max_s | lower | 30 | 0.029 | 19/11 | 0.196 | 0.3599 | 0.3599 | n.s. |
| arrivals_1 | replan_churn_mean | lower | 30 | 0.032 | 29/1 | 0.940 | 0.0000 | 0.0000 | worse |
| arrivals_2 | pwc | higher | 30 | -0.237 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| arrivals_2 | latency_p95_s | lower | 30 | 2.656 | 30/0 | 1.000 | 0.0000 | 0.0000 | worse |
| arrivals_2 | latency_max_s | lower | 30 | 1.274 | 25/5 | 0.819 | 0.0000 | 0.0000 | worse |
| arrivals_2 | replan_churn_mean | lower | 30 | 0.071 | 30/0 | 1.000 | 0.0000 | 0.0000 | worse |
| outages_0 | pwc | higher | 30 | 0.001 | 15/14 | 0.048 | 0.8204 | 1.0000 | n.s. |
| outages_0 | latency_p95_s | lower | 30 | -0.150 | 12/18 | -0.437 | 0.0364 | 0.1457 | n.s. |
| outages_0 | latency_max_s | lower | 30 | 0.156 | 15/15 | 0.105 | 0.6263 | 1.0000 | n.s. |
| outages_0 | replan_churn_mean | lower | 30 | 0.001 | 14/16 | 0.002 | 1.0000 | 1.0000 | n.s. |
| outages_3 | pwc | higher | 30 | -0.026 | 10/18 | -0.473 | 0.0288 | 0.0864 | n.s. |
| outages_3 | latency_p95_s | lower | 30 | 0.182 | 21/9 | 0.480 | 0.0208 | 0.0834 | n.s. |
| outages_3 | latency_max_s | lower | 30 | -0.029 | 13/17 | -0.183 | 0.3931 | 0.3931 | n.s. |
| outages_3 | replan_churn_mean | lower | 30 | 0.004 | 19/11 | 0.355 | 0.0919 | 0.1839 | n.s. |

## Figures

- [robustness pwc by mtbf s](figures/robustness_pwc_by_mtbf_s.pdf)
- [robustness pwc by arrival rate per min](figures/robustness_pwc_by_arrival_rate_per_min.pdf)
- [robustness pwc by scripted outages](figures/robustness_pwc_by_scripted_outages.pdf)
- [kpi pwc](figures/kpi_pwc.pdf)
- [kpi energy per task wh](figures/kpi_energy_per_task_wh.pdf)
- [kpi critical response time s](figures/kpi_critical_response_time_s.pdf)
- [kpi deadline satisfaction rate](figures/kpi_deadline_satisfaction_rate.pdf)
- [pareto pwc energy](figures/pareto_pwc_energy.pdf)
- [soc arrivals 1 s1](figures/soc_arrivals_1_s1.pdf)
- [activity arrivals 1 s1](figures/activity_arrivals_1_s1.pdf)
- [stations arrivals 1 s1](figures/stations_arrivals_1_s1.pdf)
- [soc arrivals 2 s1](figures/soc_arrivals_2_s1.pdf)
- [activity arrivals 2 s1](figures/activity_arrivals_2_s1.pdf)
- [stations arrivals 2 s1](figures/stations_arrivals_2_s1.pdf)
- [soc default s1](figures/soc_default_s1.pdf)
- [activity default s1](figures/activity_default_s1.pdf)
- [stations default s1](figures/stations_default_s1.pdf)
- [soc mtbf 10000 s1](figures/soc_mtbf_10000_s1.pdf)
- [activity mtbf 10000 s1](figures/activity_mtbf_10000_s1.pdf)
- [stations mtbf 10000 s1](figures/stations_mtbf_10000_s1.pdf)
- [soc mtbf 5000 s1](figures/soc_mtbf_5000_s1.pdf)
- [activity mtbf 5000 s1](figures/activity_mtbf_5000_s1.pdf)
- [stations mtbf 5000 s1](figures/stations_mtbf_5000_s1.pdf)
- [soc outages 0 s1](figures/soc_outages_0_s1.pdf)
- [activity outages 0 s1](figures/activity_outages_0_s1.pdf)
- [stations outages 0 s1](figures/stations_outages_0_s1.pdf)
- [soc outages 3 s1](figures/soc_outages_3_s1.pdf)
- [activity outages 3 s1](figures/activity_outages_3_s1.pdf)
- [stations outages 3 s1](figures/stations_outages_3_s1.pdf)
- [response cdf](figures/response_cdf.pdf)

## Discussion

The mean priority-weighted completion rate in the default setting was 62.3%.
Each row below changes one dynamic-event factor, holding the others at their
default values over the same 30 seeds.

| Condition | Mean PWC | Change from default, percentage points | Paired 95% interval, points |
|---|---:|---:|---:|
| 10,000 s mean time between UAV failures | 58.3% | −4.0 | −6.2 to −1.8 |
| 5,000 s mean time between UAV failures | 50.5% | −11.8 | −14.5 to −9.2 |
| 1 arrival per minute | 51.9% | −10.5 | −12.5 to −8.5 |
| 2 arrivals per minute | 38.6% | −23.7 | −25.9 to −21.4 |
| No station outages | 62.5% | +0.1 | −1.5 to +1.7 |
| Three station outages | 59.8% | −2.6 | −4.5 to −0.8 |

The two-arrivals-per-minute treatment completed more tasks on average
(65.3 versus 49.6) while serving a lower share of the total priority weight.
Its mean planning p95 rose from 1.66 to 4.31 s and mean churn from 2.8% to
9.9%. The 5,000 s failure setting averaged 9.1 UAV failures per mission,
compared with 3.5 in the default setting.

Among the 210 missions, there was one depletion, two collisions, one
invalid plan and 271 reserve entries. The depletion followed a VTOL-02
emergency-landing command in the two-arrivals-per-minute treatment,
seed 5, at T+1,861 s. The invalid plan was a projected third booking at
two-slot S1 in the three-outage treatment, seed 7. It was flagged at
T+1,643 s for a booking at T+1,864 s.
