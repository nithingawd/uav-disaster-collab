# phase5_acceptance

Refreshed on 2026-12-16 using simulator revision `0326eb9` and the original experiment configuration.

Seeds (30): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| metric | greedy_reactive | eai_queue_aware | alns_queue_aware |
|---|---|---|---|
| pwc | 0.646 [0.624, 0.667] (n=30) | 0.624 [0.607, 0.640] (n=30) | 0.633 [0.619, 0.647] (n=30) |
| energy_per_task_wh | 157.424 [152.736, 162.581] (n=30) | 142.646 [138.639, 146.947] (n=30) | 137.325 [134.124, 140.670] (n=30) |
| critical_response_time_s | 567.676 [529.573, 608.759] (n=30) | 311.718 [296.738, 328.017] (n=30) | 315.427 [294.213, 340.564] (n=30) |
| deadline_satisfaction_rate | 0.566 [0.548, 0.584] (n=30) | 0.598 [0.581, 0.615] (n=30) | 0.613 [0.597, 0.628] (n=30) |
| charging_queue_wait_min | 1.914 [1.487, 2.386] (n=30) | 1.391 [1.078, 1.717] (n=30) | 1.562 [1.192, 1.962] (n=30) |
| fleet_utilisation | 0.500 [0.491, 0.510] (n=30) | 0.385 [0.378, 0.392] (n=30) | 0.391 [0.381, 0.401] (n=30) |
| survey_coverage | 0.868 [0.849, 0.885] (n=30) | 0.639 [0.615, 0.662] (n=30) | 0.666 [0.638, 0.694] (n=30) |
| battery_depletion_events | 0.033 [0.000, 0.100] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| reserve_violations | 2.167 [1.767, 2.567] (n=30) | 0.900 [0.533, 1.333] (n=30) | 0.833 [0.433, 1.300] (n=30) |
| comm_connectivity | 0.998 [0.997, 0.999] (n=30) | 0.996 [0.995, 0.997] (n=30) | 0.997 [0.995, 0.998] (n=30) |
| collisions | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.033 [0.000, 0.100] (n=30) |
| hazard_incursion_ticks | 0.167 [0.000, 0.500] (n=30) | 1.500 [0.200, 3.167] (n=30) | 1.633 [0.433, 3.200] (n=30) |
| invalid_plans | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| tasks_completed | 54.100 [52.267, 55.967] (n=30) | 51.900 [50.299, 53.500] (n=30) | 52.733 [51.033, 54.400] (n=30) |
| allocations | 198.267 [195.133, 201.233] (n=30) | 209.233 [205.300, 213.200] (n=30) | 209.400 [205.500, 213.333] (n=30) |
| critical_released | 12.533 [12.133, 12.933] (n=30) | 12.633 [12.267, 13.000] (n=30) | 12.667 [12.300, 13.067] (n=30) |
| critical_started | 9.233 [8.600, 9.833] (n=30) | 9.133 [8.633, 9.633] (n=30) | 9.067 [8.633, 9.533] (n=30) |
| uav_failures | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) |
| station_visits | 28.367 [27.000, 29.767] (n=30) | 31.233 [30.167, 32.400] (n=30) | 30.800 [29.166, 32.367] (n=30) |
| decentralized_allocations | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| mode_switches | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| merges | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| implicit_relays | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| implicit_relays_completed | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| gcs_latency_max_s | 1.344 [1.251, 1.440] (n=30) | 4.221 [4.013, 4.453] (n=30) | 4.206 [4.030, 4.409] (n=30) |
| decentralized_latency_max_s | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| replan_rounds | 190.200 [187.700, 192.600] (n=30) | 197.667 [193.667, 201.433] (n=30) | 198.133 [194.532, 201.634] (n=30) |
| replan_escalations | 9.433 [8.167, 10.767] (n=30) | 12.000 [10.833, 13.267] (n=30) | 11.733 [10.967, 12.533] (n=30) |
| replan_churn_mean | 0.015 [0.013, 0.018] (n=30) | 0.010 [0.009, 0.012] (n=30) | 0.009 [0.008, 0.010] (n=30) |
| replan_churn_max | 0.633 [0.556, 0.716] (n=30) | 0.404 [0.330, 0.489] (n=30) | 0.341 [0.301, 0.381] (n=30) |
| replan_moved_tasks | 15.167 [12.966, 17.567] (n=30) | 15.000 [13.000, 17.167] (n=30) | 13.733 [12.067, 15.500] (n=30) |
| latency_mean_s | 0.287 [0.267, 0.308] (n=30) | 0.529 [0.483, 0.582] (n=30) | 0.598 [0.562, 0.635] (n=30) |
| latency_p95_s | 0.835 [0.764, 0.911] (n=30) | 1.344 [1.197, 1.510] (n=30) | 1.565 [1.465, 1.668] (n=30) |
| latency_max_s | 1.428 [1.337, 1.522] (n=30) | 4.302 [4.095, 4.533] (n=30) | 4.287 [4.111, 4.492] (n=30) |
| wall_s | 88.478 [84.166, 92.834] (n=30) | 137.779 [127.960, 149.079] (n=30) | 151.322 [143.591, 159.131] (n=30) |

Paired Wilcoxon signed-rank vs `greedy_reactive` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| eai_queue_aware | energy_per_task_wh | lower | 30 | -14.778 | 4/26 | -0.953 | 0.0000 | 0.0000 | better |
| eai_queue_aware | critical_response_time_s | lower | 30 | -255.958 | 0/30 | -1.000 | 0.0000 | 0.0000 | better |
| eai_queue_aware | pwc | higher | 30 | -0.022 | 8/22 | -0.548 | 0.0076 | 0.0076 | worse |
| alns_queue_aware | energy_per_task_wh | lower | 30 | -20.099 | 0/30 | -1.000 | 0.0000 | 0.0000 | better |
| alns_queue_aware | critical_response_time_s | lower | 30 | -252.249 | 0/30 | -1.000 | 0.0000 | 0.0000 | better |
| alns_queue_aware | pwc | higher | 30 | -0.013 | 12/18 | -0.269 | 0.2054 | 0.2054 | n.s. |

## Figures

- [activity alns queue aware s1](figures/activity_alns_queue_aware_s1.pdf)
- [activity eai queue aware s1](figures/activity_eai_queue_aware_s1.pdf)
- [activity greedy reactive s1](figures/activity_greedy_reactive_s1.pdf)
- [kpi critical response time s](figures/kpi_critical_response_time_s.pdf)
- [kpi deadline satisfaction rate](figures/kpi_deadline_satisfaction_rate.pdf)
- [kpi energy per task wh](figures/kpi_energy_per_task_wh.pdf)
- [kpi pwc](figures/kpi_pwc.pdf)
- [pareto pwc energy](figures/pareto_pwc_energy.pdf)
- [response cdf](figures/response_cdf.pdf)
- [soc alns queue aware s1](figures/soc_alns_queue_aware_s1.pdf)
- [soc eai queue aware s1](figures/soc_eai_queue_aware_s1.pdf)
- [soc greedy reactive s1](figures/soc_greedy_reactive_s1.pdf)
- [stations alns queue aware s1](figures/stations_alns_queue_aware_s1.pdf)
- [stations eai queue aware s1](figures/stations_eai_queue_aware_s1.pdf)
- [stations greedy reactive s1](figures/stations_greedy_reactive_s1.pdf)

## Refresh findings

- Insertion + QueueAware met the revised acceptance criterion. Mean differences against Greedy + Reactive were -14.78 Wh/task (Holm p=2.05e-07), -256.0 s critical response (Holm p=5.59e-09), and -2.24 percentage points PWC.
- ALNS + QueueAware met the revised acceptance criterion. Mean differences against Greedy + Reactive were -20.10 Wh/task (Holm p=5.59e-09), -252.2 s critical response (Holm p=5.59e-09), and -1.27 percentage points PWC.

The batch recorded one depletion and one collision, with zero invalid
plans. In Greedy + Reactive seed 28, VTOL-01 reached the battery floor at
T+4,148 s after an emergency-landing command at T+4,080 s. In ALNS +
QueueAware seed 15, SCOUT-02 and SCOUT-05 collided at T+903 s.
