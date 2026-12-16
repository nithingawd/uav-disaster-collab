# joint_vs_decoupled

Seeds (30): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30

E3 tests a 10% relative PWC increase and a 15% reduction in Wh per task. The decoupled baseline selects a task by travel time before routing and battery checks, and uses reactive charging. Both methods retain the same dispatch safeguards.

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| metric | decoupled | joint |
|---|---|---|
| pwc | 0.395 [0.374, 0.417] (n=30) | 0.611 [0.586, 0.636] (n=30) |
| energy_per_task_wh | 187.815 [180.588, 195.587] (n=30) | 185.287 [178.246, 193.294] (n=30) |
| critical_response_time_s | 1267.857 [1067.273, 1484.829] (n=30) | 347.400 [325.059, 370.933] (n=30) |
| deadline_satisfaction_rate | 0.339 [0.321, 0.357] (n=30) | 0.458 [0.431, 0.485] (n=30) |
| charging_queue_wait_min | 0.960 [0.652, 1.296] (n=30) | 0.469 [0.316, 0.635] (n=30) |
| fleet_utilisation | 0.549 [0.531, 0.567] (n=30) | 0.448 [0.436, 0.462] (n=30) |
| survey_coverage | 0.526 [0.505, 0.547] (n=30) | 0.791 [0.767, 0.813] (n=30) |
| battery_depletion_events | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| reserve_violations | 1.000 [0.600, 1.433] (n=30) | 1.467 [1.000, 2.000] (n=30) |
| comm_connectivity | 1.000 [0.999, 1.000] (n=30) | 0.994 [0.993, 0.995] (n=30) |
| collisions | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| hazard_incursion_ticks | 0.000 [0.000, 0.000] (n=30) | 1.600 [0.033, 3.767] (n=30) |
| invalid_plans | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| tasks_completed | 33.333 [31.367, 35.400] (n=30) | 48.033 [46.000, 49.967] (n=30) |
| allocations | 215.833 [213.900, 217.767] (n=30) | 158.567 [147.233, 169.100] (n=30) |
| critical_released | 11.667 [11.367, 12.000] (n=30) | 12.933 [12.533, 13.333] (n=30) |
| critical_started | 4.500 [3.733, 5.367] (n=30) | 9.800 [9.367, 10.267] (n=30) |
| uav_failures | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) |
| station_visits | 20.667 [19.100, 22.400] (n=30) | 30.833 [28.967, 32.700] (n=30) |
| decentralized_allocations | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| mode_switches | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| merges | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| implicit_relays | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| implicit_relays_completed | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| gcs_latency_max_s | 0.605 [0.531, 0.684] (n=30) | 4.758 [4.538, 5.018] (n=30) |
| decentralized_latency_max_s | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| replan_rounds | 211.667 [210.167, 213.133] (n=30) | 149.367 [138.067, 159.933] (n=30) |
| replan_escalations | 4.200 [3.500, 4.900] (n=30) | 10.900 [9.567, 12.267] (n=30) |
| replan_churn_mean | 0.004 [0.003, 0.005] (n=30) | 0.030 [0.025, 0.036] (n=30) |
| replan_churn_max | 0.435 [0.328, 0.550] (n=30) | 0.433 [0.400, 0.466] (n=30) |
| replan_moved_tasks | 2.867 [2.100, 3.733] (n=30) | 68.400 [59.433, 77.834] (n=30) |
| latency_mean_s | 0.081 [0.071, 0.094] (n=30) | 0.552 [0.510, 0.597] (n=30) |
| latency_p95_s | 0.245 [0.208, 0.290] (n=30) | 1.539 [1.419, 1.663] (n=30) |
| latency_max_s | 0.637 [0.566, 0.714] (n=30) | 4.928 [4.697, 5.202] (n=30) |
| wall_s | 42.133 [39.762, 44.917] (n=30) | 112.452 [106.509, 118.286] (n=30) |

Paired Wilcoxon signed-rank vs `decoupled` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| joint | pwc | higher | 30 | 0.216 | 29/1 | 0.996 | 0.0000 | 0.0000 | better |
| joint | energy_per_task_wh | lower | 30 | -2.528 | 11/19 | -0.226 | 0.2894 | 0.2894 | n.s. |

Ratio of means (paired by seed, bootstrap 95% CI):

| ratio | variants | metric | ratio | 95% CI | n |
|---|---|---|---|---|---|
| pwc_joint_over_decoupled | `joint` / `decoupled` | pwc | 1.547 | [1.453, 1.640] | 30 |
| energy_joint_over_decoupled | `joint` / `decoupled` | energy_per_task_wh | 0.987 | [0.936, 1.041] | 30 |

## Figures

- [kpi pwc](figures/kpi_pwc.pdf)
- [kpi energy per task wh](figures/kpi_energy_per_task_wh.pdf)
- [kpi critical response time s](figures/kpi_critical_response_time_s.pdf)
- [kpi deadline satisfaction rate](figures/kpi_deadline_satisfaction_rate.pdf)
- [pareto pwc energy](figures/pareto_pwc_energy.pdf)
- [soc decoupled s1](figures/soc_decoupled_s1.pdf)
- [activity decoupled s1](figures/activity_decoupled_s1.pdf)
- [stations decoupled s1](figures/stations_decoupled_s1.pdf)
- [soc joint s1](figures/soc_joint_s1.pdf)
- [activity joint s1](figures/activity_joint_s1.pdf)
- [stations joint s1](figures/stations_joint_s1.pdf)
- [response cdf](figures/response_cdf.pdf)

## Discussion

The joint treatment improved PWC in 29 paired missions. Its relative gain
of 54.7% exceeded the 10% hypothesis, and the paired interval stayed above
the target. The 1.3% energy saving fell short of the 15% hypothesis. Its
paired interval included equal energy use per task.

Joint planning increased mean completed tasks from 33.3 to 48.0 and mean
priority-5 starts from 4.5 to 9.8, while mean maximum GCS allocation time
rose from 0.61 to 4.76 seconds. The joint treatment also recorded 1.47
reserve violations per mission versus 1.00 in the decoupled treatment.
