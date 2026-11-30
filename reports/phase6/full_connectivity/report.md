# phase6_full_connectivity

Seeds: 30 (1..30)

| metric | eai_central | ea_cbba_decentralized | cbba_decentralized |
|---|---|---|---|
| pwc | 0.586 [0.568, 0.602] | 0.601 [0.583, 0.618] | 0.615 [0.598, 0.630] |
| energy_per_task_wh | 148.894 [144.867, 153.077] | 143.331 [139.011, 147.533] | 135.390 [131.601, 139.124] |
| critical_response_time_s | 375.364 [358.347, 393.420] | 365.170 [351.950, 378.719] | 364.365 [348.198, 381.314] |
| deadline_satisfaction_rate | 0.553 [0.534, 0.571] | 0.564 [0.545, 0.582] | 0.595 [0.578, 0.611] |
| charging_queue_wait_min | 2.435 [1.880, 3.060] | 2.278 [1.820, 2.747] | 2.935 [2.424, 3.451] |
| fleet_utilisation | 0.399 [0.389, 0.410] | 0.398 [0.387, 0.408] | 0.399 [0.389, 0.409] |
| survey_coverage | 0.600 [0.577, 0.624] | 0.671 [0.643, 0.696] | 0.661 [0.637, 0.683] |
| battery_depletion_events | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| reserve_violations | 0.800 [0.533, 1.100] | 1.033 [0.667, 1.433] | 1.200 [0.833, 1.600] |
| comm_connectivity | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| collisions | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| hazard_incursion_ticks | 1.100 [0.000, 2.500] | 4.367 [0.700, 10.433] | 4.367 [0.700, 10.433] |
| invalid_plans | 0.033 [0.000, 0.100] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| tasks_completed | 48.567 [46.633, 50.433] | 49.833 [48.100, 51.633] | 51.633 [50.000, 53.267] |
| allocations | 217.233 [204.833, 231.634] | 227.733 [217.167, 238.967] | 241.200 [222.567, 266.101] |
| decentralized_allocations | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| mode_switches | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| merges | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| implicit_relays | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| implicit_relays_completed | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| duplicate_starts_blocked | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| cbba_rounds_mean | - [-, -] | 25.666 [24.831, 26.445] | 25.453 [24.847, 26.001] |
| cbba_rounds_max | - [-, -] | 35.433 [35.133, 35.767] | 35.200 [34.867, 35.600] |
| cbba_messages | - [-, -] | 314522.933 [276848.925, 352225.778] | 338948.267 [288118.797, 400921.802] |
| cbba_converged_frac | - [-, -] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| cbba_resolutions | - [-, -] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| gcs_latency_max_s | 4.189 [3.906, 4.524] | 4.045 [3.904, 4.194] | 3.836 [3.699, 3.980] |
| decentralized_latency_max_s | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| latency_mean_s | 0.545 [0.516, 0.576] | 0.501 [0.473, 0.529] | 0.494 [0.460, 0.527] |
| wall_s | 140.147 [131.971, 149.302] | 134.838 [129.451, 140.162] | 135.807 [129.558, 141.915] |

Paired Wilcoxon signed-rank vs `eai_central` (Holm over the metrics):

| variant | metric | better if | mean diff | wins/losses | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|
| ea_cbba_decentralized | pwc | higher | 0.015 | 20/8 | 0.0382 | 0.0765 | n.s. |
| ea_cbba_decentralized | energy_per_task_wh | lower | -5.563 | 7/23 | 0.0010 | 0.0031 | better |
| ea_cbba_decentralized | critical_response_time_s | lower | -10.194 | 14/16 | 0.3599 | 0.3599 | n.s. |
| cbba_decentralized | pwc | higher | 0.029 | 24/5 | 0.0006 | 0.0012 | better |
| cbba_decentralized | energy_per_task_wh | lower | -13.504 | 4/26 | 0.0000 | 0.0000 | better |
| cbba_decentralized | critical_response_time_s | lower | -11.000 | 12/18 | 0.1981 | 0.1981 | n.s. |

Ratio of means (paired by seed, bootstrap 95% CI):

| ratio | variants | metric | ratio | 95% CI | n |
|---|---|---|---|---|---|
| ea_cbba_vs_eai | `ea_cbba_decentralized` / `eai_central` | pwc | 1.026 | [1.003, 1.048] | 30 |
| cbba_vs_eai | `cbba_decentralized` / `eai_central` | pwc | 1.050 | [1.026, 1.075] | 30 |
