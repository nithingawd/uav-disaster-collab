# phase6_comm_blackout

Refreshed on 2026-12-16 using simulator revision `0326eb9` and the original experiment configuration.

Seeds (30): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| metric | central_noblackout | central_blackout | decentralized_blackout | hybrid_blackout | hybrid_blackout_norelay | hybrid_blackout_plain |
|---|---|---|---|---|---|---|
| pwc | 0.630 [0.614, 0.647] (n=30) | 0.543 [0.525, 0.560] (n=30) | 0.637 [0.623, 0.652] (n=30) | 0.591 [0.575, 0.608] (n=30) | 0.600 [0.584, 0.617] (n=30) | 0.622 [0.603, 0.639] (n=30) |
| energy_per_task_wh | 139.992 [136.087, 144.131] (n=30) | 151.036 [146.396, 155.699] (n=30) | 136.943 [133.614, 140.631] (n=30) | 143.582 [139.354, 147.705] (n=30) | 132.197 [127.730, 136.599] (n=30) | 137.358 [134.242, 140.371] (n=30) |
| critical_response_time_s | 311.718 [296.738, 328.017] (n=30) | 343.511 [316.906, 375.710] (n=30) | 316.787 [297.260, 339.030] (n=30) | 351.230 [326.022, 380.695] (n=30) | 341.693 [321.528, 363.391] (n=30) | 331.680 [309.478, 359.099] (n=30) |
| deadline_satisfaction_rate | 0.604 [0.587, 0.620] (n=30) | 0.504 [0.486, 0.520] (n=30) | 0.606 [0.589, 0.622] (n=30) | 0.557 [0.542, 0.572] (n=30) | 0.564 [0.550, 0.579] (n=30) | 0.594 [0.576, 0.611] (n=30) |
| charging_queue_wait_min | 1.553 [1.175, 1.960] (n=30) | 1.390 [0.990, 1.835] (n=30) | 1.631 [1.227, 2.080] (n=30) | 1.367 [0.953, 1.819] (n=30) | 0.882 [0.619, 1.171] (n=30) | 1.660 [1.277, 2.063] (n=30) |
| fleet_utilisation | 0.392 [0.384, 0.400] (n=30) | 0.375 [0.363, 0.388] (n=30) | 0.368 [0.359, 0.377] (n=30) | 0.400 [0.392, 0.408] (n=30) | 0.389 [0.381, 0.397] (n=30) | 0.401 [0.391, 0.410] (n=30) |
| survey_coverage | 0.647 [0.624, 0.668] (n=30) | 0.492 [0.475, 0.509] (n=30) | 0.665 [0.641, 0.689] (n=30) | 0.565 [0.540, 0.590] (n=30) | 0.571 [0.544, 0.598] (n=30) | 0.637 [0.613, 0.661] (n=30) |
| battery_depletion_events | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.033 [0.000, 0.100] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| reserve_violations | 0.833 [0.500, 1.200] (n=30) | 0.567 [0.333, 0.833] (n=30) | 0.767 [0.400, 1.167] (n=30) | 1.100 [0.800, 1.433] (n=30) | 0.967 [0.667, 1.267] (n=30) | 0.933 [0.567, 1.333] (n=30) |
| comm_connectivity | 0.999 [0.998, 0.999] (n=30) | 0.755 [0.735, 0.775] (n=30) | 0.782 [0.766, 0.799] (n=30) | 0.829 [0.810, 0.847] (n=30) | 0.818 [0.802, 0.835] (n=30) | 0.805 [0.790, 0.820] (n=30) |
| collisions | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.033 [0.000, 0.100] (n=30) |
| hazard_incursion_ticks | 1.500 [0.200, 3.167] (n=30) | 1.500 [0.200, 3.167] (n=30) | 1.733 [0.433, 3.433] (n=30) | 0.400 [0.000, 1.100] (n=30) | 0.400 [0.000, 1.100] (n=30) | 1.500 [0.200, 3.167] (n=30) |
| invalid_plans | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| tasks_completed | 52.467 [50.867, 54.067] (n=30) | 45.267 [43.767, 46.733] (n=30) | 53.133 [51.467, 54.733] (n=30) | 49.000 [47.367, 50.667] (n=30) | 50.067 [48.700, 51.401] (n=30) | 51.800 [50.067, 53.533] (n=30) |
| allocations | 210.100 [206.933, 213.533] (n=30) | 175.000 [168.500, 181.333] (n=30) | 227.867 [224.166, 231.633] (n=30) | 259.867 [250.000, 270.133] (n=30) | 246.000 [243.200, 249.033] (n=30) | 219.900 [216.000, 224.067] (n=30) |
| critical_released | 12.633 [12.267, 13.000] (n=30) | 12.633 [12.267, 13.000] (n=30) | 12.467 [12.100, 12.833] (n=30) | 12.633 [12.267, 13.000] (n=30) | 12.633 [12.267, 13.000] (n=30) | 12.633 [12.267, 13.000] (n=30) |
| critical_started | 9.133 [8.633, 9.633] (n=30) | 8.800 [8.233, 9.367] (n=30) | 8.900 [8.500, 9.300] (n=30) | 9.000 [8.467, 9.533] (n=30) | 8.967 [8.466, 9.500] (n=30) | 9.100 [8.633, 9.600] (n=30) |
| uav_failures | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) | 3.500 [3.000, 4.000] (n=30) |
| station_visits | 31.033 [29.833, 32.300] (n=30) | 30.200 [28.367, 32.000] (n=30) | 30.900 [29.100, 32.767] (n=30) | 30.167 [28.567, 31.800] (n=30) | 30.267 [28.467, 32.100] (n=30) | 30.767 [29.200, 32.434] (n=30) |
| decentralized_allocations | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 100.433 [92.667, 108.034] (n=30) | 79.333 [72.133, 85.633] (n=30) | 86.333 [78.933, 93.933] (n=30) | 97.733 [92.733, 102.967] (n=30) |
| mode_switches | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 24.333 [21.800, 27.033] (n=30) | 28.033 [24.900, 31.433] (n=30) | 23.100 [20.300, 26.033] (n=30) | 22.667 [19.733, 25.667] (n=30) |
| merges | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 12.933 [11.167, 14.667] (n=30) | 12.433 [10.600, 14.333] (n=30) | 13.500 [11.967, 15.100] (n=30) |
| implicit_relays | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 5.200 [4.800, 5.567] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| implicit_relays_completed | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 1.467 [1.167, 1.733] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| cbba_rounds_mean | - [-, -] (n=0) | - [-, -] (n=0) | 27.896 [26.606, 29.230] (n=30) | 14.558 [12.641, 16.546] (n=30) | 12.023 [10.515, 13.623] (n=30) | 14.492 [12.827, 16.373] (n=30) |
| cbba_rounds_max | - [-, -] (n=0) | - [-, -] (n=0) | 103.067 [98.567, 107.333] (n=30) | 47.533 [42.667, 52.133] (n=30) | 44.600 [39.800, 49.467] (n=30) | 46.400 [43.567, 49.100] (n=30) |
| cbba_messages | - [-, -] (n=0) | - [-, -] (n=0) | 316634.800 [288114.562, 346106.177] (n=30) | 26140.200 [18062.753, 34759.447] (n=30) | 15355.133 [11083.272, 19908.902] (n=30) | 28571.333 [21642.992, 36834.180] (n=30) |
| cbba_converged_frac | - [-, -] (n=0) | - [-, -] (n=0) | 1.000 [0.999, 1.000] (n=30) | 1.000 [1.000, 1.000] (n=30) | 1.000 [1.000, 1.000] (n=30) | 1.000 [1.000, 1.000] (n=30) |
| cbba_resolutions | - [-, -] (n=0) | - [-, -] (n=0) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) |
| gcs_latency_max_s | 4.325 [4.080, 4.611] (n=30) | 4.465 [4.151, 4.817] (n=30) | 4.485 [4.216, 4.777] (n=30) | 3.485 [3.300, 3.734] (n=30) | 3.503 [3.276, 3.768] (n=30) | 4.556 [4.175, 4.991] (n=30) |
| decentralized_latency_max_s | 0.000 [0.000, 0.000] (n=30) | 0.000 [0.000, 0.000] (n=30) | 1.152 [1.008, 1.300] (n=30) | 0.940 [0.821, 1.074] (n=30) | 0.890 [0.775, 1.012] (n=30) | 1.118 [0.955, 1.306] (n=30) |
| replan_rounds | 198.900 [195.900, 202.067] (n=30) | 164.733 [158.533, 170.800] (n=30) | 215.700 [212.067, 219.434] (n=30) | 246.633 [237.067, 256.733] (n=30) | 235.233 [232.933, 237.667] (n=30) | 208.200 [204.400, 212.167] (n=30) |
| replan_escalations | 11.600 [10.600, 12.600] (n=30) | 11.300 [10.300, 12.300] (n=30) | 12.633 [11.567, 13.733] (n=30) | 13.400 [12.400, 14.433] (n=30) | 10.767 [9.700, 11.867] (n=30) | 12.033 [10.800, 13.233] (n=30) |
| replan_churn_mean | 0.010 [0.009, 0.011] (n=30) | 0.019 [0.017, 0.021] (n=30) | 0.011 [0.010, 0.013] (n=30) | 0.009 [0.008, 0.011] (n=30) | 0.009 [0.008, 0.010] (n=30) | 0.009 [0.008, 0.011] (n=30) |
| replan_churn_max | 0.406 [0.328, 0.492] (n=30) | 0.577 [0.488, 0.669] (n=30) | 0.471 [0.401, 0.551] (n=30) | 0.435 [0.364, 0.518] (n=30) | 0.377 [0.337, 0.419] (n=30) | 0.409 [0.343, 0.485] (n=30) |
| replan_moved_tasks | 14.500 [12.633, 16.467] (n=30) | 17.233 [15.233, 19.200] (n=30) | 16.467 [14.333, 18.567] (n=30) | 15.000 [13.333, 16.800] (n=30) | 13.433 [12.033, 14.900] (n=30) | 13.933 [12.367, 15.600] (n=30) |
| latency_mean_s | 0.535 [0.492, 0.584] (n=30) | 0.506 [0.470, 0.546] (n=30) | 0.486 [0.448, 0.526] (n=30) | 0.347 [0.327, 0.369] (n=30) | 0.317 [0.297, 0.340] (n=30) | 0.466 [0.429, 0.508] (n=30) |
| latency_p95_s | 1.378 [1.234, 1.540] (n=30) | 1.301 [1.176, 1.441] (n=30) | 1.282 [1.167, 1.403] (n=30) | 1.023 [0.934, 1.122] (n=30) | 0.887 [0.820, 0.961] (n=30) | 1.249 [1.111, 1.409] (n=30) |
| latency_max_s | 4.410 [4.160, 4.701] (n=30) | 4.573 [4.250, 4.935] (n=30) | 4.553 [4.278, 4.850] (n=30) | 3.558 [3.370, 3.811] (n=30) | 3.574 [3.342, 3.847] (n=30) | 4.646 [4.259, 5.090] (n=30) |
| wall_s | 139.521 [130.512, 149.614] (n=30) | 120.162 [113.238, 127.987] (n=30) | 137.254 [129.590, 145.243] (n=30) | 120.605 [114.049, 127.451] (n=30) | 106.110 [101.035, 111.834] (n=30) | 129.333 [121.249, 138.037] (n=30) |

Paired Wilcoxon signed-rank vs `hybrid_blackout_norelay` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| central_noblackout | comm_connectivity | higher | 30 | 0.180 | 30/0 | 1.000 | 0.0000 | 0.0000 | better |
| central_noblackout | pwc | higher | 30 | 0.030 | 22/6 | 0.724 | 0.0008 | 0.0016 | better |
| central_noblackout | battery_depletion_events | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| central_blackout | comm_connectivity | higher | 30 | -0.063 | 3/27 | -0.884 | 0.0000 | 0.0000 | worse |
| central_blackout | pwc | higher | 30 | -0.057 | 2/27 | -0.949 | 0.0000 | 0.0000 | worse |
| central_blackout | battery_depletion_events | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| decentralized_blackout | comm_connectivity | higher | 30 | -0.036 | 9/21 | -0.630 | 0.0019 | 0.0037 | worse |
| decentralized_blackout | pwc | higher | 30 | 0.037 | 22/5 | 0.810 | 0.0002 | 0.0007 | better |
| decentralized_blackout | battery_depletion_events | lower | 30 | 0.033 | 1/0 | 1.000 | 0.3173 | 0.3173 | n.s. |
| hybrid_blackout | comm_connectivity | higher | 30 | 0.010 | 18/11 | 0.297 | 0.1631 | 0.4893 | n.s. |
| hybrid_blackout | pwc | higher | 30 | -0.009 | 12/15 | -0.190 | 0.3871 | 0.7742 | n.s. |
| hybrid_blackout | battery_depletion_events | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| hybrid_blackout_plain | comm_connectivity | higher | 30 | -0.013 | 12/18 | -0.299 | 0.1579 | 0.3159 | n.s. |
| hybrid_blackout_plain | pwc | higher | 30 | 0.022 | 20/8 | 0.493 | 0.0228 | 0.0683 | n.s. |
| hybrid_blackout_plain | battery_depletion_events | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |

Ratio of means (paired by seed, bootstrap 95% CI):

| ratio | variants | metric | ratio | 95% CI | n |
|---|---|---|---|---|---|
| hybrid_vs_central | `hybrid_blackout` / `central_noblackout` | pwc | 0.938 | [0.918, 0.958] | 30 |
| hybrid_plain_vs_central | `hybrid_blackout_plain` / `central_noblackout` | pwc | 0.986 | [0.968, 1.005] | 30 |
| decentralized_vs_central | `decentralized_blackout` / `central_noblackout` | pwc | 1.011 | [0.994, 1.030] | 30 |
| central_blackout_vs_central | `central_blackout` / `central_noblackout` | pwc | 0.861 | [0.841, 0.884] | 30 |

## Figures

- [activity central blackout s1](figures/activity_central_blackout_s1.pdf)
- [activity central noblackout s1](figures/activity_central_noblackout_s1.pdf)
- [activity decentralized blackout s1](figures/activity_decentralized_blackout_s1.pdf)
- [activity hybrid blackout norelay s1](figures/activity_hybrid_blackout_norelay_s1.pdf)
- [activity hybrid blackout plain s1](figures/activity_hybrid_blackout_plain_s1.pdf)
- [activity hybrid blackout s1](figures/activity_hybrid_blackout_s1.pdf)
- [kpi critical response time s](figures/kpi_critical_response_time_s.pdf)
- [kpi deadline satisfaction rate](figures/kpi_deadline_satisfaction_rate.pdf)
- [kpi energy per task wh](figures/kpi_energy_per_task_wh.pdf)
- [kpi pwc](figures/kpi_pwc.pdf)
- [pareto pwc energy](figures/pareto_pwc_energy.pdf)
- [response cdf](figures/response_cdf.pdf)
- [soc central blackout s1](figures/soc_central_blackout_s1.pdf)
- [soc central noblackout s1](figures/soc_central_noblackout_s1.pdf)
- [soc decentralized blackout s1](figures/soc_decentralized_blackout_s1.pdf)
- [soc hybrid blackout norelay s1](figures/soc_hybrid_blackout_norelay_s1.pdf)
- [soc hybrid blackout plain s1](figures/soc_hybrid_blackout_plain_s1.pdf)
- [soc hybrid blackout s1](figures/soc_hybrid_blackout_s1.pdf)
- [stations central blackout s1](figures/stations_central_blackout_s1.pdf)
- [stations central noblackout s1](figures/stations_central_noblackout_s1.pdf)
- [stations decentralized blackout s1](figures/stations_decentralized_blackout_s1.pdf)
- [stations hybrid blackout norelay s1](figures/stations_hybrid_blackout_norelay_s1.pdf)
- [stations hybrid blackout plain s1](figures/stations_hybrid_blackout_plain_s1.pdf)
- [stations hybrid blackout s1](figures/stations_hybrid_blackout_s1.pdf)

## Refresh findings

Blackout hybrid with relay planning achieved 93.8% of no-blackout centralized PWC (95% CI 91.8% to 95.8%). The 80% PWC target was met. Relay planning changed mean connectivity by +1.05 percentage points against hybrid with the same relay role (Holm p=0.489).

The hybrid treatment with relay planning recorded zero depletions. The
relay connectivity difference had a Holm-adjusted p-value above 0.05.

In decentralized seed 12, VTOL-01 depleted at T+4,093 s while descending
toward a planned swap at S1. The last plan projected 80.53 Wh on arrival.
The trace recorded 79.88 Wh at 11.12 m altitude. In plain hybrid seed 15,
SCOUT-02 and SCOUT-05 collided at T+903 s. All 180 missions had zero invalid
plans.
