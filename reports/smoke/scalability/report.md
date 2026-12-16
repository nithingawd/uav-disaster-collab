# scalability

Seeds (1): 1

Diagnostic smoke run. Seed 1, 180 s simulated horizon.

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| variant | latency_p95_s | pwc | peak_rss_mib |
|---|---|---|---|
| insertion_n_uavs-5_n_tasks-20 | 0.945 [0.945, 0.945] (n=1) | 0.000 [0.000, 0.000] (n=1) | 511.863 [511.863, 511.863] (n=1) |
| insertion_n_uavs-5_n_tasks-60 | 0.940 [0.940, 0.940] (n=1) | 0.000 [0.000, 0.000] (n=1) | 514.793 [514.793, 514.793] (n=1) |
| insertion_n_uavs-5_n_tasks-120 | 1.130 [1.130, 1.130] (n=1) | 0.000 [0.000, 0.000] (n=1) | 548.285 [548.285, 548.285] (n=1) |
| insertion_n_uavs-5_n_tasks-200 | 1.594 [1.594, 1.594] (n=1) | 0.008 [0.008, 0.008] (n=1) | 550.719 [550.719, 550.719] (n=1) |
| insertion_n_uavs-13_n_tasks-20 | 1.567 [1.567, 1.567] (n=1) | 0.000 [0.000, 0.000] (n=1) | 555.035 [555.035, 555.035] (n=1) |
| insertion_n_uavs-13_n_tasks-60 | 2.524 [2.524, 2.524] (n=1) | 0.000 [0.000, 0.000] (n=1) | 576.957 [576.957, 576.957] (n=1) |
| insertion_n_uavs-13_n_tasks-120 | 2.517 [2.517, 2.517] (n=1) | 0.000 [0.000, 0.000] (n=1) | 582.020 [582.020, 582.020] (n=1) |
| insertion_n_uavs-13_n_tasks-200 | 3.238 [3.238, 3.238] (n=1) | 0.008 [0.008, 0.008] (n=1) | 589.152 [589.152, 589.152] (n=1) |
| insertion_n_uavs-25_n_tasks-20 | 1.832 [1.832, 1.832] (n=1) | 0.000 [0.000, 0.000] (n=1) | 550.438 [550.438, 550.438] (n=1) |
| insertion_n_uavs-25_n_tasks-60 | 3.817 [3.817, 3.817] (n=1) | 0.000 [0.000, 0.000] (n=1) | 591.043 [591.043, 591.043] (n=1) |
| insertion_n_uavs-25_n_tasks-120 | 4.543 [4.543, 4.543] (n=1) | 0.011 [0.011, 0.011] (n=1) | 595.656 [595.656, 595.656] (n=1) |
| insertion_n_uavs-25_n_tasks-200 | 7.367 [7.367, 7.367] (n=1) | 0.000 [0.000, 0.000] (n=1) | 605.383 [605.383, 605.383] (n=1) |
| insertion_n_uavs-40_n_tasks-20 | 2.394 [2.394, 2.394] (n=1) | 0.000 [0.000, 0.000] (n=1) | 518.109 [518.109, 518.109] (n=1) |
| insertion_n_uavs-40_n_tasks-60 | 4.104 [4.104, 4.104] (n=1) | 0.000 [0.000, 0.000] (n=1) | 587.066 [587.066, 587.066] (n=1) |
| insertion_n_uavs-40_n_tasks-120 | 7.542 [7.542, 7.542] (n=1) | 0.000 [0.000, 0.000] (n=1) | 601.426 [601.426, 601.426] (n=1) |
| insertion_n_uavs-40_n_tasks-200 | 9.586 [9.586, 9.586] (n=1) | 0.000 [0.000, 0.000] (n=1) | 619.301 [619.301, 619.301] (n=1) |

Per-run values for every recorded metric are in [results.csv](results.csv).

Paired Wilcoxon signed-rank vs `insertion_n_uavs-13_n_tasks-60` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| insertion_n_uavs-5_n_tasks-20 | latency_p95_s | lower | 1 | -1.579 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-20 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-20 | peak_rss_mib | lower | 1 | -65.094 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-60 | latency_p95_s | lower | 1 | -1.584 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-60 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-60 | peak_rss_mib | lower | 1 | -62.164 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-120 | latency_p95_s | lower | 1 | -1.394 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-120 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-120 | peak_rss_mib | lower | 1 | -28.672 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-200 | latency_p95_s | lower | 1 | -0.930 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-200 | pwc | higher | 1 | 0.008 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-5_n_tasks-200 | peak_rss_mib | lower | 1 | -26.238 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-13_n_tasks-20 | latency_p95_s | lower | 1 | -0.957 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-13_n_tasks-20 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-13_n_tasks-20 | peak_rss_mib | lower | 1 | -21.922 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-13_n_tasks-120 | latency_p95_s | lower | 1 | -0.007 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-13_n_tasks-120 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-13_n_tasks-120 | peak_rss_mib | lower | 1 | 5.062 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-13_n_tasks-200 | latency_p95_s | lower | 1 | 0.714 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-13_n_tasks-200 | pwc | higher | 1 | 0.008 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-13_n_tasks-200 | peak_rss_mib | lower | 1 | 12.195 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-20 | latency_p95_s | lower | 1 | -0.693 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-20 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-20 | peak_rss_mib | lower | 1 | -26.520 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-60 | latency_p95_s | lower | 1 | 1.292 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-60 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-60 | peak_rss_mib | lower | 1 | 14.086 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-120 | latency_p95_s | lower | 1 | 2.019 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-120 | pwc | higher | 1 | 0.011 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-120 | peak_rss_mib | lower | 1 | 18.699 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-200 | latency_p95_s | lower | 1 | 4.843 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-200 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-25_n_tasks-200 | peak_rss_mib | lower | 1 | 28.426 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-20 | latency_p95_s | lower | 1 | -0.131 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-20 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-20 | peak_rss_mib | lower | 1 | -58.848 | 0/1 | -1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-60 | latency_p95_s | lower | 1 | 1.580 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-60 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-60 | peak_rss_mib | lower | 1 | 10.109 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-120 | latency_p95_s | lower | 1 | 5.017 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-120 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-120 | peak_rss_mib | lower | 1 | 24.469 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-200 | latency_p95_s | lower | 1 | 7.061 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-200 | pwc | higher | 1 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | insufficient pairs |
| insertion_n_uavs-40_n_tasks-200 | peak_rss_mib | lower | 1 | 42.344 | 1/0 | 1.000 | 1.0000 | 1.0000 | insufficient pairs |

## Figures

- [scalability wall s](figures/scalability_wall_s.pdf)
- [scalability latency p95 s](figures/scalability_latency_p95_s.pdf)
- [scalability pwc](figures/scalability_pwc.pdf)
- [scalability peak rss mib](figures/scalability_peak_rss_mib.pdf)
- [pareto pwc energy](figures/pareto_pwc_energy.pdf)
- [soc insertion n uavs-13 n tasks-200 s1](figures/soc_insertion_n_uavs-13_n_tasks-200_s1.pdf)
- [activity insertion n uavs-13 n tasks-200 s1](figures/activity_insertion_n_uavs-13_n_tasks-200_s1.pdf)
- [stations insertion n uavs-13 n tasks-200 s1](figures/stations_insertion_n_uavs-13_n_tasks-200_s1.pdf)
- [soc insertion n uavs-25 n tasks-200 s1](figures/soc_insertion_n_uavs-25_n_tasks-200_s1.pdf)
- [activity insertion n uavs-25 n tasks-200 s1](figures/activity_insertion_n_uavs-25_n_tasks-200_s1.pdf)
- [stations insertion n uavs-25 n tasks-200 s1](figures/stations_insertion_n_uavs-25_n_tasks-200_s1.pdf)
- [soc insertion n uavs-40 n tasks-200 s1](figures/soc_insertion_n_uavs-40_n_tasks-200_s1.pdf)
- [activity insertion n uavs-40 n tasks-200 s1](figures/activity_insertion_n_uavs-40_n_tasks-200_s1.pdf)
- [stations insertion n uavs-40 n tasks-200 s1](figures/stations_insertion_n_uavs-40_n_tasks-200_s1.pdf)
- [soc insertion n uavs-5 n tasks-200 s1](figures/soc_insertion_n_uavs-5_n_tasks-200_s1.pdf)
- [activity insertion n uavs-5 n tasks-200 s1](figures/activity_insertion_n_uavs-5_n_tasks-200_s1.pdf)
- [stations insertion n uavs-5 n tasks-200 s1](figures/stations_insertion_n_uavs-5_n_tasks-200_s1.pdf)
- [response cdf](figures/response_cdf.pdf)
