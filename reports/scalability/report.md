# scalability

Seeds (30): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30

E5 crosses fleet sizes with exact counts of seeded assessment tasks released at T+0. Memory is the per-run process peak RSS, including simulator setup and output writing.

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| variant | latency_p95_s | pwc | peak_rss_mib |
|---|---|---|---|
| insertion_n_uavs-5_n_tasks-20 | 0.581 [0.533, 0.635] (n=30) | 1.000 [1.000, 1.000] (n=30) | 664.944 [660.508, 669.517] (n=30) |
| insertion_n_uavs-5_n_tasks-60 | 0.547 [0.449, 0.650] (n=30) | 0.948 [0.930, 0.964] (n=30) | 694.777 [688.059, 702.313] (n=30) |
| insertion_n_uavs-5_n_tasks-120 | 0.532 [0.463, 0.608] (n=30) | 0.721 [0.693, 0.746] (n=30) | 699.606 [692.847, 706.273] (n=30) |
| insertion_n_uavs-5_n_tasks-200 | 0.718 [0.619, 0.827] (n=30) | 0.514 [0.491, 0.535] (n=30) | 691.237 [685.179, 697.639] (n=30) |
| insertion_n_uavs-13_n_tasks-20 | 0.207 [0.161, 0.259] (n=30) | 1.000 [1.000, 1.000] (n=30) | 676.631 [671.603, 681.771] (n=30) |
| insertion_n_uavs-13_n_tasks-60 | 0.369 [0.307, 0.437] (n=30) | 0.994 [0.991, 0.996] (n=30) | 705.194 [699.418, 711.083] (n=30) |
| insertion_n_uavs-13_n_tasks-120 | 0.317 [0.293, 0.342] (n=30) | 0.983 [0.979, 0.986] (n=30) | 725.274 [719.030, 731.653] (n=30) |
| insertion_n_uavs-13_n_tasks-200 | 0.465 [0.441, 0.491] (n=30) | 0.865 [0.849, 0.880] (n=30) | 743.539 [736.191, 750.368] (n=30) |
| insertion_n_uavs-25_n_tasks-20 | 0.125 [0.104, 0.151] (n=30) | 1.000 [1.000, 1.000] (n=30) | 689.014 [682.621, 695.420] (n=30) |
| insertion_n_uavs-25_n_tasks-60 | 0.160 [0.128, 0.202] (n=30) | 1.000 [1.000, 1.000] (n=30) | 704.548 [697.297, 711.799] (n=30) |
| insertion_n_uavs-25_n_tasks-120 | 0.276 [0.239, 0.317] (n=30) | 0.996 [0.995, 0.997] (n=30) | 730.062 [723.779, 736.698] (n=30) |
| insertion_n_uavs-25_n_tasks-200 | 0.403 [0.373, 0.433] (n=30) | 0.988 [0.986, 0.990] (n=30) | 762.931 [755.640, 770.323] (n=30) |
| insertion_n_uavs-40_n_tasks-20 | 0.117 [0.103, 0.132] (n=30) | 1.000 [1.000, 1.000] (n=30) | 713.600 [704.194, 722.732] (n=30) |
| insertion_n_uavs-40_n_tasks-60 | 0.117 [0.106, 0.131] (n=30) | 1.000 [1.000, 1.000] (n=30) | 728.727 [720.251, 736.956] (n=30) |
| insertion_n_uavs-40_n_tasks-120 | 0.122 [0.107, 0.139] (n=30) | 0.999 [0.999, 1.000] (n=30) | 754.862 [748.086, 761.732] (n=30) |
| insertion_n_uavs-40_n_tasks-200 | 0.264 [0.242, 0.287] (n=30) | 0.993 [0.992, 0.995] (n=30) | 775.563 [768.936, 782.485] (n=30) |

Per-run values for every recorded metric are in [results.csv](results.csv).

Paired Wilcoxon signed-rank vs `insertion_n_uavs-13_n_tasks-60` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| insertion_n_uavs-5_n_tasks-20 | latency_p95_s | lower | 30 | 0.213 | 26/4 | 0.794 | 0.0000 | 0.0001 | worse |
| insertion_n_uavs-5_n_tasks-20 | pwc | higher | 30 | 0.006 | 16/0 | 1.000 | 0.0003 | 0.0003 | better |
| insertion_n_uavs-5_n_tasks-20 | peak_rss_mib | lower | 30 | -40.250 | 0/30 | -1.000 | 0.0000 | 0.0000 | better |
| insertion_n_uavs-5_n_tasks-60 | latency_p95_s | lower | 30 | 0.178 | 21/9 | 0.561 | 0.0062 | 0.0124 | worse |
| insertion_n_uavs-5_n_tasks-60 | pwc | higher | 30 | -0.046 | 2/28 | -0.970 | 0.0000 | 0.0000 | worse |
| insertion_n_uavs-5_n_tasks-60 | peak_rss_mib | lower | 30 | -10.418 | 13/17 | -0.402 | 0.0549 | 0.0549 | n.s. |
| insertion_n_uavs-5_n_tasks-120 | latency_p95_s | lower | 30 | 0.164 | 22/8 | 0.587 | 0.0040 | 0.0081 | worse |
| insertion_n_uavs-5_n_tasks-120 | pwc | higher | 30 | -0.272 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| insertion_n_uavs-5_n_tasks-120 | peak_rss_mib | lower | 30 | -5.588 | 13/17 | -0.239 | 0.2621 | 0.2621 | n.s. |
| insertion_n_uavs-5_n_tasks-200 | latency_p95_s | lower | 30 | 0.349 | 27/3 | 0.897 | 0.0000 | 0.0000 | worse |
| insertion_n_uavs-5_n_tasks-200 | pwc | higher | 30 | -0.479 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| insertion_n_uavs-5_n_tasks-200 | peak_rss_mib | lower | 30 | -13.957 | 7/23 | -0.570 | 0.0054 | 0.0054 | better |
| insertion_n_uavs-13_n_tasks-20 | latency_p95_s | lower | 30 | -0.162 | 5/25 | -0.832 | 0.0000 | 0.0000 | better |
| insertion_n_uavs-13_n_tasks-20 | pwc | higher | 30 | 0.006 | 16/0 | 1.000 | 0.0003 | 0.0003 | better |
| insertion_n_uavs-13_n_tasks-20 | peak_rss_mib | lower | 30 | -28.564 | 2/28 | -0.948 | 0.0000 | 0.0000 | better |
| insertion_n_uavs-13_n_tasks-120 | latency_p95_s | lower | 30 | -0.052 | 17/13 | -0.080 | 0.7151 | 0.7151 | n.s. |
| insertion_n_uavs-13_n_tasks-120 | pwc | higher | 30 | -0.011 | 4/24 | -0.867 | 0.0001 | 0.0001 | worse |
| insertion_n_uavs-13_n_tasks-120 | peak_rss_mib | lower | 30 | 20.080 | 23/7 | 0.828 | 0.0000 | 0.0000 | worse |
| insertion_n_uavs-13_n_tasks-200 | latency_p95_s | lower | 30 | 0.096 | 24/6 | 0.587 | 0.0040 | 0.0040 | worse |
| insertion_n_uavs-13_n_tasks-200 | pwc | higher | 30 | -0.129 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| insertion_n_uavs-13_n_tasks-200 | peak_rss_mib | lower | 30 | 38.345 | 28/2 | 0.966 | 0.0000 | 0.0000 | worse |
| insertion_n_uavs-25_n_tasks-20 | latency_p95_s | lower | 30 | -0.243 | 1/29 | -0.996 | 0.0000 | 0.0000 | better |
| insertion_n_uavs-25_n_tasks-20 | pwc | higher | 30 | 0.006 | 16/0 | 1.000 | 0.0003 | 0.0007 | better |
| insertion_n_uavs-25_n_tasks-20 | peak_rss_mib | lower | 30 | -16.180 | 6/24 | -0.690 | 0.0006 | 0.0007 | better |
| insertion_n_uavs-25_n_tasks-60 | latency_p95_s | lower | 30 | -0.209 | 0/30 | -1.000 | 0.0000 | 0.0000 | better |
| insertion_n_uavs-25_n_tasks-60 | pwc | higher | 30 | 0.006 | 16/0 | 1.000 | 0.0003 | 0.0007 | better |
| insertion_n_uavs-25_n_tasks-60 | peak_rss_mib | lower | 30 | -0.646 | 17/13 | -0.058 | 0.7922 | 0.7922 | n.s. |
| insertion_n_uavs-25_n_tasks-120 | latency_p95_s | lower | 30 | -0.093 | 10/20 | -0.462 | 0.0262 | 0.0525 | n.s. |
| insertion_n_uavs-25_n_tasks-120 | pwc | higher | 30 | 0.002 | 13/11 | 0.360 | 0.1201 | 0.1201 | n.s. |
| insertion_n_uavs-25_n_tasks-120 | peak_rss_mib | lower | 30 | 24.868 | 26/4 | 0.884 | 0.0000 | 0.0000 | worse |
| insertion_n_uavs-25_n_tasks-200 | latency_p95_s | lower | 30 | 0.034 | 19/11 | 0.363 | 0.0841 | 0.0841 | n.s. |
| insertion_n_uavs-25_n_tasks-200 | pwc | higher | 30 | -0.005 | 4/25 | -0.651 | 0.0022 | 0.0044 | worse |
| insertion_n_uavs-25_n_tasks-200 | peak_rss_mib | lower | 30 | 57.737 | 29/1 | 0.996 | 0.0000 | 0.0000 | worse |
| insertion_n_uavs-40_n_tasks-20 | latency_p95_s | lower | 30 | -0.252 | 0/30 | -1.000 | 0.0000 | 0.0000 | better |
| insertion_n_uavs-40_n_tasks-20 | pwc | higher | 30 | 0.006 | 16/0 | 1.000 | 0.0003 | 0.0007 | better |
| insertion_n_uavs-40_n_tasks-20 | peak_rss_mib | lower | 30 | 8.406 | 19/11 | 0.286 | 0.1772 | 0.1772 | n.s. |
| insertion_n_uavs-40_n_tasks-60 | latency_p95_s | lower | 30 | -0.251 | 0/30 | -1.000 | 0.0000 | 0.0000 | better |
| insertion_n_uavs-40_n_tasks-60 | pwc | higher | 30 | 0.006 | 16/0 | 1.000 | 0.0003 | 0.0003 | better |
| insertion_n_uavs-40_n_tasks-60 | peak_rss_mib | lower | 30 | 23.533 | 24/6 | 0.763 | 0.0001 | 0.0002 | worse |
| insertion_n_uavs-40_n_tasks-120 | latency_p95_s | lower | 30 | -0.246 | 0/30 | -1.000 | 0.0000 | 0.0000 | better |
| insertion_n_uavs-40_n_tasks-120 | pwc | higher | 30 | 0.006 | 16/3 | 0.921 | 0.0004 | 0.0004 | better |
| insertion_n_uavs-40_n_tasks-120 | peak_rss_mib | lower | 30 | 49.668 | 29/1 | 0.987 | 0.0000 | 0.0000 | worse |
| insertion_n_uavs-40_n_tasks-200 | latency_p95_s | lower | 30 | -0.105 | 10/20 | -0.510 | 0.0137 | 0.0273 | better |
| insertion_n_uavs-40_n_tasks-200 | pwc | higher | 30 | -0.000 | 12/14 | -0.017 | 0.9392 | 0.9392 | n.s. |
| insertion_n_uavs-40_n_tasks-200 | peak_rss_mib | lower | 30 | 70.368 | 30/0 | 1.000 | 0.0000 | 0.0000 | worse |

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

## Discussion

The 200-task stratum isolates the fleet-size comparison under the same
seeded assessment-task load. Each row reports the mean across 30 runs.

| UAVs | PWC | Planning p95 | Maximum planning time | Peak RSS |
|---|---:|---:|---:|---:|
| 5 | 51.4% | 0.72 s | 1.64 s | 691 MiB |
| 13 | 86.5% | 0.46 s | 3.73 s | 744 MiB |
| 25 | 98.8% | 0.40 s | 6.92 s | 763 MiB |
| 40 | 99.4% | 0.26 s | 10.50 s | 776 MiB |

Completion increased with fleet size in this task stratum. The mean of the
per-run p95 values fell while the mean of the per-run maxima rose, so the
percentile alone understates the tail planning cost. The slowest allocation
in the 40-UAV, 200-task group took 13.24 s. Its highest measured process RSS was
815 MiB. The controlled stress scenario starts all assessment tasks at T+0,
so its completion figures apply to that workload.

The 480 missions recorded zero invalid plans, 59 reserve entries and 12
collisions. The 25-UAV cases accounted for two collisions and the 40-UAV
cases for ten. The 40-UAV, 200-task group recorded two depletions after
emergency-landing commands. They occurred in seed 2 on VTOL-06 and seed 18
on SCOUT-09.
