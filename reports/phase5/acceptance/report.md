# phase5_acceptance

Seeds: 30 (1..30)

| metric | greedy_reactive | eai_queue_aware | alns_queue_aware |
|---|---|---|---|
| pwc | 0.659 [0.645, 0.674] | 0.591 [0.570, 0.610] | 0.614 [0.598, 0.630] |
| energy_per_task_wh | 158.959 [153.869, 164.191] | 148.051 [143.974, 152.318] | 144.467 [140.085, 148.853] |
| critical_response_time_s | 578.492 [535.156, 624.875] | 371.057 [355.959, 386.415] | 375.257 [353.259, 399.106] |
| deadline_satisfaction_rate | 0.566 [0.548, 0.584] | 0.554 [0.532, 0.574] | 0.578 [0.558, 0.597] |
| charging_queue_wait_min | 2.484 [1.906, 3.119] | 2.139 [1.596, 2.755] | 1.976 [1.447, 2.586] |
| fleet_utilisation | 0.501 [0.491, 0.510] | 0.396 [0.387, 0.405] | 0.395 [0.385, 0.406] |
| survey_coverage | 0.851 [0.828, 0.871] | 0.607 [0.582, 0.633] | 0.653 [0.631, 0.675] |
| battery_depletion_events | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| reserve_violations | 1.667 [1.200, 2.200] | 1.100 [0.767, 1.467] | 0.833 [0.467, 1.233] |
| collisions | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| hazard_incursion_ticks | 0.000 [0.000, 0.000] | 1.100 [0.000, 2.500] | 0.867 [0.000, 2.200] |
| invalid_plans | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| tasks_completed | 55.067 [53.667, 56.433] | 49.100 [46.867, 51.067] | 50.933 [49.267, 52.567] |
| allocations | 207.933 [199.333, 217.967] | 216.767 [204.367, 231.134] | 221.233 [208.167, 237.502] |
| latency_mean_s | 0.235 [0.214, 0.257] | 0.550 [0.519, 0.579] | 0.564 [0.535, 0.591] |
| wall_s | 72.482 [68.739, 76.547] | 141.516 [133.841, 150.174] | 146.956 [136.703, 159.694] |

Paired Wilcoxon signed-rank vs `greedy_reactive` (Holm over the metrics):

| variant | metric | better if | mean diff | wins/losses | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|
| eai_queue_aware | energy_per_task_wh | lower | -10.908 | 4/26 | 0.0000 | 0.0000 | better |
| eai_queue_aware | critical_response_time_s | lower | -207.435 | 1/29 | 0.0000 | 0.0000 | better |
| eai_queue_aware | pwc | higher | -0.068 | 3/27 | 0.0000 | 0.0000 | worse |
| alns_queue_aware | energy_per_task_wh | lower | -14.492 | 2/28 | 0.0000 | 0.0000 | better |
| alns_queue_aware | critical_response_time_s | lower | -203.235 | 1/29 | 0.0000 | 0.0000 | better |
| alns_queue_aware | pwc | higher | -0.045 | 3/27 | 0.0000 | 0.0000 | worse |
