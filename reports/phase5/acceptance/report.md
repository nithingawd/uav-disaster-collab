# phase5_acceptance

> Historical results from before the simulator fixes documented in Phase 8.

Seeds: 30 (1..30)

| metric | greedy_reactive | eai_queue_aware | alns_queue_aware |
|---|---|---|---|
| pwc | 0.651 [0.635, 0.668] | 0.593 [0.574, 0.609] | 0.614 [0.596, 0.631] |
| energy_per_task_wh | 159.532 [154.532, 164.495] | 148.953 [144.879, 153.344] | 145.712 [141.586, 149.638] |
| critical_response_time_s | 605.534 [555.644, 660.840] | 373.649 [356.324, 392.806] | 374.413 [351.488, 399.132] |
| deadline_satisfaction_rate | 0.563 [0.545, 0.582] | 0.557 [0.536, 0.574] | 0.586 [0.567, 0.606] |
| charging_queue_wait_min | 2.644 [2.033, 3.316] | 1.922 [1.461, 2.403] | 1.768 [1.368, 2.186] |
| fleet_utilisation | 0.498 [0.490, 0.507] | 0.390 [0.380, 0.399] | 0.390 [0.380, 0.398] |
| survey_coverage | 0.835 [0.809, 0.859] | 0.605 [0.580, 0.631] | 0.654 [0.630, 0.677] |
| battery_depletion_events | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| reserve_violations | 2.167 [1.600, 2.767] | 1.133 [0.767, 1.533] | 0.900 [0.500, 1.333] |
| comm_connectivity | 0.998 [0.997, 0.998] | 0.997 [0.996, 0.998] | 0.998 [0.997, 0.999] |
| collisions | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| hazard_incursion_ticks | 0.000 [0.000, 0.000] | 1.100 [0.000, 2.500] | 0.867 [0.000, 2.200] |
| invalid_plans | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| tasks_completed | 54.467 [52.967, 55.933] | 49.267 [47.400, 50.967] | 51.100 [49.566, 52.700] |
| allocations | 194.533 [191.433, 197.533] | 199.667 [194.400, 205.567] | 203.500 [198.067, 209.300] |
| decentralized_allocations | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| mode_switches | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| merges | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| implicit_relays | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| implicit_relays_completed | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| cbba_rounds_mean | - [-, -] | - [-, -] | - [-, -] |
| cbba_rounds_max | - [-, -] | - [-, -] | - [-, -] |
| cbba_messages | - [-, -] | - [-, -] | - [-, -] |
| cbba_converged_frac | - [-, -] | - [-, -] | - [-, -] |
| cbba_resolutions | - [-, -] | - [-, -] | - [-, -] |
| gcs_latency_max_s | 3.072 [2.893, 3.264] | 10.565 [10.282, 10.870] | 12.011 [11.667, 12.367] |
| decentralized_latency_max_s | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| latency_mean_s | 0.660 [0.613, 0.708] | 1.540 [1.446, 1.632] | 1.605 [1.477, 1.726] |
| wall_s | 210.549 [202.141, 219.144] | 382.412 [363.255, 401.867] | 406.650 [377.351, 434.119] |

Paired Wilcoxon signed-rank vs `greedy_reactive` (Holm over the metrics):

| variant | metric | better if | mean diff | wins/losses | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|
| eai_queue_aware | energy_per_task_wh | lower | -10.579 | 5/25 | 0.0000 | 0.0000 | better |
| eai_queue_aware | critical_response_time_s | lower | -231.885 | 1/29 | 0.0000 | 0.0000 | better |
| eai_queue_aware | pwc | higher | -0.059 | 4/26 | 0.0000 | 0.0000 | worse |
| alns_queue_aware | energy_per_task_wh | lower | -13.820 | 3/27 | 0.0000 | 0.0000 | better |
| alns_queue_aware | critical_response_time_s | lower | -231.120 | 1/29 | 0.0000 | 0.0000 | better |
| alns_queue_aware | pwc | higher | -0.037 | 4/26 | 0.0001 | 0.0001 | worse |
