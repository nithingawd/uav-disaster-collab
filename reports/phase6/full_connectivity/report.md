# phase6_full_connectivity

> Historical results from before the simulator fixes documented in Phase 8.

Seeds: 30 (1..30)

| metric | eai_central | ea_cbba_decentralized | cbba_decentralized |
|---|---|---|---|
| pwc | 0.589 [0.572, 0.605] | 0.606 [0.589, 0.622] | 0.612 [0.595, 0.629] |
| energy_per_task_wh | 149.120 [144.975, 153.373] | 144.446 [139.821, 149.119] | 135.917 [131.778, 140.253] |
| critical_response_time_s | 372.109 [355.250, 389.975] | 365.546 [353.378, 377.820] | 363.395 [347.846, 379.898] |
| deadline_satisfaction_rate | 0.561 [0.545, 0.578] | 0.577 [0.560, 0.595] | 0.595 [0.576, 0.612] |
| charging_queue_wait_min | 2.047 [1.687, 2.406] | 2.011 [1.514, 2.521] | 3.160 [2.555, 3.782] |
| fleet_utilisation | 0.392 [0.383, 0.402] | 0.387 [0.377, 0.397] | 0.398 [0.388, 0.408] |
| survey_coverage | 0.600 [0.574, 0.625] | 0.663 [0.636, 0.687] | 0.659 [0.636, 0.682] |
| battery_depletion_events | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| reserve_violations | 0.867 [0.567, 1.200] | 1.100 [0.800, 1.401] | 1.167 [0.833, 1.567] |
| comm_connectivity | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| collisions | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| hazard_incursion_ticks | 1.100 [0.000, 2.500] | 2.367 [0.700, 4.467] | 2.367 [0.700, 4.467] |
| invalid_plans | 0.067 [0.000, 0.167] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| tasks_completed | 49.000 [47.333, 50.633] | 50.733 [49.000, 52.500] | 51.467 [49.833, 53.100] |
| allocations | 201.467 [195.499, 207.800] | 209.300 [202.700, 216.533] | 210.100 [205.800, 214.600] |
| decentralized_allocations | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| mode_switches | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| merges | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| implicit_relays | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| implicit_relays_completed | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| cbba_rounds_mean | - [-, -] | 24.727 [24.001, 25.455] | 24.119 [23.479, 24.733] |
| cbba_rounds_max | - [-, -] | 35.233 [34.967, 35.533] | 35.133 [34.833, 35.467] |
| cbba_messages | - [-, -] | 267538.867 [242283.988, 293515.698] | 273230.400 [248280.727, 298070.448] |
| cbba_converged_frac | - [-, -] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| cbba_resolutions | - [-, -] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| gcs_latency_max_s | 10.777 [10.369, 11.195] | 10.402 [10.157, 10.665] | 10.280 [10.049, 10.515] |
| decentralized_latency_max_s | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| latency_mean_s | 1.564 [1.469, 1.659] | 1.363 [1.286, 1.442] | 1.362 [1.254, 1.459] |
| wall_s | 391.037 [370.582, 411.888] | 356.135 [341.285, 370.410] | 353.990 [328.689, 375.861] |

Paired Wilcoxon signed-rank vs `eai_central` (Holm over the metrics):

| variant | metric | better if | mean diff | wins/losses | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|
| ea_cbba_decentralized | pwc | higher | 0.017 | 21/7 | 0.0190 | 0.0380 | better |
| ea_cbba_decentralized | energy_per_task_wh | lower | -4.674 | 8/22 | 0.0093 | 0.0279 | better |
| ea_cbba_decentralized | critical_response_time_s | lower | -6.563 | 15/15 | 0.6554 | 0.6554 | n.s. |
| cbba_decentralized | pwc | higher | 0.023 | 21/7 | 0.0031 | 0.0061 | better |
| cbba_decentralized | energy_per_task_wh | lower | -13.202 | 1/29 | 0.0000 | 0.0000 | better |
| cbba_decentralized | critical_response_time_s | lower | -8.715 | 13/17 | 0.3818 | 0.3818 | n.s. |

Ratio of means (paired by seed, bootstrap 95% CI):

| ratio | variants | metric | ratio | 95% CI | n |
|---|---|---|---|---|---|
| ea_cbba_vs_eai | `ea_cbba_decentralized` / `eai_central` | pwc | 1.029 | [1.005, 1.053] | 30 |
| cbba_vs_eai | `cbba_decentralized` / `eai_central` | pwc | 1.040 | [1.017, 1.062] | 30 |
