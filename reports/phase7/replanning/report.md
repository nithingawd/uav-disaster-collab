# phase7_replanning

Seeds: 10 (1..10)

| metric | replanning | idle_only |
|---|---|---|
| pwc | 0.628 [0.596, 0.662] | 0.573 [0.528, 0.619] |
| energy_per_task_wh | 168.287 [157.546, 179.157] | 181.982 [172.535, 190.534] |
| critical_response_time_s | 338.116 [288.534, 396.010] | 946.213 [846.759, 1072.473] |
| deadline_satisfaction_rate | 0.485 [0.435, 0.541] | 0.401 [0.345, 0.457] |
| charging_queue_wait_min | 0.664 [0.388, 0.961] | 0.957 [0.576, 1.472] |
| fleet_utilisation | 0.457 [0.440, 0.480] | 0.481 [0.462, 0.500] |
| survey_coverage | 0.812 [0.768, 0.850] | 0.826 [0.798, 0.854] |
| battery_depletion_events | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| reserve_violations | 0.700 [0.200, 1.300] | 0.400 [0.100, 0.700] |
| comm_connectivity | 0.991 [0.988, 0.994] | 0.996 [0.993, 0.999] |
| collisions | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| hazard_incursion_ticks | 2.200 [0.000, 5.100] | 2.900 [0.000, 7.000] |
| invalid_plans | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| tasks_completed | 49.200 [47.300, 51.100] | 44.800 [41.400, 48.000] |
| allocations | 161.800 [144.298, 177.100] | 122.700 [101.998, 140.802] |
| decentralized_allocations | 1.900 [0.800, 3.200] | 0.700 [0.100, 1.500] |
| mode_switches | 10.200 [7.300, 13.000] | 5.500 [2.400, 8.800] |
| merges | 1.100 [0.400, 2.000] | 0.700 [0.100, 1.500] |
| implicit_relays | 1.700 [1.100, 2.400] | 1.100 [0.300, 2.000] |
| implicit_relays_completed | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| cbba_rounds_mean | 5.500 [2.111, 10.667] | 1.562 [1.000, 2.688] |
| cbba_rounds_max | 8.500 [2.833, 16.833] | 3.250 [1.000, 7.750] |
| cbba_messages | 77.000 [3.000, 214.333] | 5.000 [0.000, 15.000] |
| cbba_converged_frac | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| cbba_resolutions | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| gcs_latency_max_s | 3.943 [3.810, 4.094] | 3.946 [3.793, 4.109] |
| decentralized_latency_max_s | 0.143 [0.055, 0.234] | 0.082 [0.024, 0.154] |
| replan_rounds | 151.900 [135.600, 166.300] | 122.700 [101.998, 140.802] |
| replan_escalations | 11.400 [9.000, 14.200] | 0.000 [0.000, 0.000] |
| replan_churn_mean | 0.027 [0.021, 0.033] | 0.000 [0.000, 0.000] |
| replan_churn_max | 0.439 [0.398, 0.479] | 0.000 [0.000, 0.000] |
| replan_moved_tasks | 62.500 [47.200, 78.000] | 0.000 [0.000, 0.000] |
| latency_mean_s | 0.442 [0.395, 0.493] | 0.336 [0.273, 0.421] |
| latency_p95_s | 1.250 [1.125, 1.385] | 0.724 [0.612, 0.861] |
| latency_max_s | 4.061 [3.919, 4.223] | 4.064 [3.904, 4.235] |
| wall_s | 93.300 [81.447, 105.178] | 62.818 [57.513, 68.517] |

Paired Wilcoxon signed-rank vs `idle_only` (Holm over the metrics):

| variant | metric | better if | mean diff | wins/losses | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|
| replanning | pwc | higher | 0.054 | 8/2 | 0.0098 | 0.0195 | better |
| replanning | critical_response_time_s | lower | -608.097 | 0/10 | 0.0020 | 0.0059 | better |
| replanning | energy_per_task_wh | lower | -13.695 | 2/8 | 0.0195 | 0.0195 | better |
