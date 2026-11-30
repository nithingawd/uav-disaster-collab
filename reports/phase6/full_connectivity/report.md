# phase6_full_connectivity

Seeds: 30 (1..30)

| metric | eai_central | ea_cbba_decentralized | cbba_decentralized |
|---|---|---|---|
| pwc | 0.588 [0.572, 0.605] | 0.606 [0.589, 0.622] | 0.612 [0.595, 0.629] |
| energy_per_task_wh | 149.322 [145.285, 153.476] | 143.947 [139.241, 148.702] | 135.528 [131.362, 139.903] |
| critical_response_time_s | 372.752 [355.876, 390.754] | 365.181 [353.183, 377.303] | 363.017 [347.574, 379.484] |
| deadline_satisfaction_rate | 0.561 [0.544, 0.577] | 0.574 [0.557, 0.591] | 0.593 [0.575, 0.610] |
| charging_queue_wait_min | 2.059 [1.699, 2.417] | 2.033 [1.535, 2.548] | 3.161 [2.552, 3.785] |
| fleet_utilisation | 0.392 [0.383, 0.402] | 0.390 [0.380, 0.400] | 0.398 [0.388, 0.408] |
| survey_coverage | 0.601 [0.575, 0.626] | 0.666 [0.639, 0.691] | 0.658 [0.634, 0.681] |
| battery_depletion_events | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| reserve_violations | 0.867 [0.567, 1.200] | 1.067 [0.767, 1.400] | 1.200 [0.867, 1.600] |
| comm_connectivity | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| collisions | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| hazard_incursion_ticks | 1.100 [0.000, 2.500] | 4.367 [0.700, 10.433] | 4.367 [0.700, 10.433] |
| invalid_plans | 0.067 [0.000, 0.167] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| tasks_completed | 48.967 [47.267, 50.600] | 50.667 [48.933, 52.467] | 51.500 [49.867, 53.167] |
| allocations | 202.033 [196.533, 208.200] | 209.000 [202.567, 216.067] | 210.000 [205.667, 214.467] |
| decentralized_allocations | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| mode_switches | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| merges | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| implicit_relays | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| implicit_relays_completed | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| cbba_rounds_mean | - [-, -] | 24.668 [24.011, 25.329] | 24.124 [23.492, 24.728] |
| cbba_rounds_max | - [-, -] | 35.200 [34.933, 35.501] | 35.133 [34.833, 35.467] |
| cbba_messages | - [-, -] | 267249.867 [242168.737, 293277.817] | 273466.600 [248255.122, 298516.682] |
| cbba_converged_frac | - [-, -] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| cbba_resolutions | - [-, -] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| gcs_latency_max_s | 9.231 [8.387, 10.124] | 9.914 [9.446, 10.417] | 8.394 [7.417, 9.323] |
| decentralized_latency_max_s | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| latency_mean_s | 1.272 [1.186, 1.362] | 1.233 [1.165, 1.303] | 1.062 [0.929, 1.191] |
| wall_s | 321.945 [301.421, 343.888] | 327.289 [313.850, 340.121] | 280.004 [247.076, 311.620] |

Paired Wilcoxon signed-rank vs `eai_central` (Holm over the metrics):

| variant | metric | better if | mean diff | wins/losses | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|
| ea_cbba_decentralized | pwc | higher | 0.017 | 21/8 | 0.0225 | 0.0451 | better |
| ea_cbba_decentralized | energy_per_task_wh | lower | -5.375 | 8/22 | 0.0028 | 0.0083 | better |
| ea_cbba_decentralized | critical_response_time_s | lower | -7.571 | 15/15 | 0.5561 | 0.5561 | n.s. |
| cbba_decentralized | pwc | higher | 0.024 | 22/6 | 0.0025 | 0.0049 | better |
| cbba_decentralized | energy_per_task_wh | lower | -13.794 | 1/29 | 0.0000 | 0.0000 | better |
| cbba_decentralized | critical_response_time_s | lower | -9.735 | 13/17 | 0.3184 | 0.3184 | n.s. |

Ratio of means (paired by seed, bootstrap 95% CI):

| ratio | variants | metric | ratio | 95% CI | n |
|---|---|---|---|---|---|
| ea_cbba_vs_eai | `ea_cbba_decentralized` / `eai_central` | pwc | 1.029 | [1.005, 1.054] | 30 |
| cbba_vs_eai | `cbba_decentralized` / `eai_central` | pwc | 1.041 | [1.018, 1.064] | 30 |
