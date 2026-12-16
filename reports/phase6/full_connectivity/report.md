# phase6_full_connectivity

Refreshed on 2026-12-16 using simulator revision `0326eb9` and the original experiment configuration.

Seeds (30): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| metric | eai_central | ea_cbba_decentralized | cbba_decentralized |
|---|---|---|---|
| pwc | 0.638 [0.621, 0.654] (n=30) | 0.638 [0.624, 0.651] (n=30) | 0.638 [0.623, 0.653] (n=30) |
| energy_per_task_wh | 137.849 [134.177, 141.781] (n=30) | 135.023 [131.295, 138.957] (n=30) | 131.691 [128.720, 134.720] (n=30) |
| critical_response_time_s | 307.671 [292.072, 326.334] (n=30) | 321.192 [301.895, 343.028] (n=30) | 305.552 [289.106, 322.986] (n=30) |
| deadline_satisfaction_rate | 0.615 [0.599, 0.631] (n=30) | 0.611 [0.596, 0.627] (n=30) | 0.622 [0.605, 0.639] (n=30) |
| charging_queue_wait_min | 1.509 [1.122, 1.913] (n=30) | 1.375 [1.118, 1.662] (n=30) | 1.967 [1.602, 2.361] (n=30) |
| fleet_utilisation | 0.396 [0.388, 0.405] (n=30) | 0.376 [0.366, 0.385] (n=30) | 0.378 [0.369, 0.388] (n=30) |
| survey_coverage | 0.666 [0.645, 0.686] (n=30) | 0.654 [0.628, 0.678] (n=30) | 0.652 [0.628, 0.675] (n=30) |
| battery_depletion_events | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| reserve_violations | 0.833 [0.533, 1.167] (n=30) | 0.700 [0.367, 1.067] (n=30) | 1.067 [0.700, 1.433] (n=30) |
| comm_connectivity | 1.000 [1.000, 1.000] (n=30) | 1.000 [1.000, 1.000] (n=30) | 1.000 [1.000, 1.000] (n=30) |
| collisions | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| hazard_incursion_ticks | 1.500 [0.200, 3.167] (n=30) | 1.733 [0.433, 3.433] (n=30) | 1.733 [0.433, 3.433] (n=30) |
| invalid_plans | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| tasks_completed | 53.033 [51.567, 54.567] (n=30) | 53.067 [51.533, 54.667] (n=30) | 53.233 [51.633, 54.867] (n=30) |
| allocations | 212.433 [209.367, 215.667] (n=30) | 218.000 [215.167, 220.733] (n=30) | 221.267 [217.800, 224.867] (n=30) |
| critical_released | 12.667 [12.300, 13.033] (n=30) | 12.467 [12.100, 12.833] (n=30) | 12.433 [12.067, 12.800] (n=30) |
| critical_started | 9.200 [8.700, 9.700] (n=30) | 8.933 [8.500, 9.367] (n=30) | 8.800 [8.400, 9.233] (n=30) |
| uav_failures | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) |
| station_visits | 30.767 [29.733, 31.933] (n=30) | 30.567 [29.167, 32.033] (n=30) | 27.767 [26.367, 29.200] (n=30) |
| decentralized_allocations | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| mode_switches | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| merges | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| implicit_relays | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| implicit_relays_completed | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| cbba_rounds_mean | - [-, -] (n=0) | 25.175 [24.599, 25.733] (n=30) | 24.709 [24.034, 25.367] (n=30) |
| cbba_rounds_max | - [-, -] (n=0) | 38.667 [38.333, 39.033] (n=30) | 37.933 [37.533, 38.333] (n=30) |
| cbba_messages | - [-, -] (n=0) | 286667.667 [265536.248, 308518.900] (n=30) | 291863.733 [269933.413, 313548.955] (n=30) |
| cbba_converged_frac | - [-, -] (n=0) | 1.000 [1.000, 1.000] (n=30) | 1.000 [1.000, 1.000] (n=30) |
| cbba_resolutions | - [-, -] (n=0) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| gcs_latency_max_s | 4.540 [4.173, 4.951] (n=30) | 4.221 [4.005, 4.461] (n=30) | 4.101 [3.891, 4.341] (n=30) |
| decentralized_latency_max_s | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| replan_rounds | 200.567 [197.600, 203.567] (n=30) | 205.400 [202.667, 208.100] (n=30) | 210.333 [207.133, 213.567] (n=30) |
| replan_escalations | 12.167 [11.167, 13.200] (n=30) | 13.000 [11.733, 14.267] (n=30) | 11.333 [10.367, 12.400] (n=30) |
| replan_churn_mean | 0.009 [0.008, 0.010] (n=30) | 0.012 [0.011, 0.014] (n=30) | 0.013 [0.011, 0.015] (n=30) |
| replan_churn_max | 0.366 [0.305, 0.440] (n=30) | 0.440 [0.383, 0.510] (n=30) | 0.591 [0.499, 0.688] (n=30) |
| replan_moved_tasks | 14.367 [12.666, 16.167] (n=30) | 16.467 [14.200, 18.667] (n=30) | 13.700 [11.867, 15.567] (n=30) |
| latency_mean_s | 0.509 [0.473, 0.546] (n=30) | 0.479 [0.446, 0.513] (n=30) | 0.458 [0.430, 0.490] (n=30) |
| latency_p95_s | 1.260 [1.147, 1.379] (n=30) | 1.200 [1.099, 1.302] (n=30) | 1.222 [1.114, 1.341] (n=30) |
| latency_max_s | 4.634 [4.252, 5.059] (n=30) | 4.284 [4.064, 4.532] (n=30) | 4.153 [3.941, 4.398] (n=30) |
| wall_s | 133.928 [126.645, 141.573] (n=30) | 130.161 [123.641, 136.969] (n=30) | 127.976 [121.997, 134.521] (n=30) |

Paired Wilcoxon signed-rank vs `eai_central` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| ea_cbba_decentralized | pwc | higher | 30 | -0.000 | 13/16 | -0.053 | 0.8036 | 0.8036 | n.s. |
| ea_cbba_decentralized | energy_per_task_wh | lower | 30 | -2.826 | 12/18 | -0.346 | 0.1004 | 0.3012 | n.s. |
| ea_cbba_decentralized | critical_response_time_s | lower | 30 | 13.521 | 18/12 | 0.200 | 0.3492 | 0.6984 | n.s. |
| cbba_decentralized | pwc | higher | 30 | 0.000 | 13/17 | 0.024 | 0.9193 | 1.0000 | n.s. |
| cbba_decentralized | energy_per_task_wh | lower | 30 | -6.158 | 7/23 | -0.729 | 0.0002 | 0.0007 | better |
| cbba_decentralized | critical_response_time_s | lower | 30 | -2.119 | 15/15 | -0.028 | 0.9032 | 1.0000 | n.s. |

Ratio of means (paired by seed, bootstrap 95% CI):

| ratio | variants | metric | ratio | 95% CI | n |
|---|---|---|---|---|---|
| ea_cbba_vs_eai | `ea_cbba_decentralized` / `eai_central` | pwc | 0.999 | [0.981, 1.019] | 30 |
| cbba_vs_eai | `cbba_decentralized` / `eai_central` | pwc | 1.000 | [0.985, 1.016] | 30 |

## Figures

- [activity cbba decentralized s1](figures/activity_cbba_decentralized_s1.pdf)
- [activity ea cbba decentralized s1](figures/activity_ea_cbba_decentralized_s1.pdf)
- [activity eai central s1](figures/activity_eai_central_s1.pdf)
- [kpi critical response time s](figures/kpi_critical_response_time_s.pdf)
- [kpi deadline satisfaction rate](figures/kpi_deadline_satisfaction_rate.pdf)
- [kpi energy per task wh](figures/kpi_energy_per_task_wh.pdf)
- [kpi pwc](figures/kpi_pwc.pdf)
- [pareto pwc energy](figures/pareto_pwc_energy.pdf)
- [response cdf](figures/response_cdf.pdf)
- [soc cbba decentralized s1](figures/soc_cbba_decentralized_s1.pdf)
- [soc ea cbba decentralized s1](figures/soc_ea_cbba_decentralized_s1.pdf)
- [soc eai central s1](figures/soc_eai_central_s1.pdf)
- [stations cbba decentralized s1](figures/stations_cbba_decentralized_s1.pdf)
- [stations ea cbba decentralized s1](figures/stations_ea_cbba_decentralized_s1.pdf)
- [stations eai central s1](figures/stations_eai_central_s1.pdf)

## Refresh findings

Full-connectivity EA-CBBA achieved 99.9% of centralized insertion PWC (95% CI 98.1% to 101.9%). The 90% target was met.

The batch recorded 0 depletions, 0 invalid plans, and 0 collisions.
