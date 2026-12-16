# comm_degradation_sweep

Seeds (30): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30

E4 crosses blackout area, packet loss and coordination mode. All blackout strips start in the east at T+45 min and last 15 min. Centralized mode preserves the active plan up to the lost-link safety return and plans only connected UAVs.

Cells show mean [95% bootstrap CI] and finite sample count. One seed gives a smoke check.

| variant | pwc | critical_response_time_s | cbba_rounds_mean | cbba_messages | comm_connectivity |
|---|---|---|---|---|---|
| centralized_blackout_fraction-0_packet_loss-0p02 | 0.610 [0.589, 0.630] (n=30) | 340.496 [314.849, 368.468] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.999 [0.999, 1.000] (n=30) |
| centralized_blackout_fraction-0_packet_loss-0p1 | 0.610 [0.589, 0.630] (n=30) | 340.496 [314.849, 368.468] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.999 [0.999, 1.000] (n=30) |
| centralized_blackout_fraction-0_packet_loss-0p3 | 0.610 [0.589, 0.630] (n=30) | 340.496 [314.849, 368.468] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.999 [0.999, 1.000] (n=30) |
| centralized_blackout_fraction-0p25_packet_loss-0p02 | 0.587 [0.565, 0.607] (n=30) | 338.817 [314.015, 365.968] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.949 [0.942, 0.955] (n=30) |
| centralized_blackout_fraction-0p25_packet_loss-0p1 | 0.587 [0.565, 0.607] (n=30) | 338.817 [314.015, 365.968] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.949 [0.942, 0.955] (n=30) |
| centralized_blackout_fraction-0p25_packet_loss-0p3 | 0.587 [0.565, 0.607] (n=30) | 338.817 [314.015, 365.968] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.949 [0.942, 0.955] (n=30) |
| centralized_blackout_fraction-0p5_packet_loss-0p02 | 0.578 [0.553, 0.603] (n=30) | 338.740 [313.937, 365.886] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.933 [0.926, 0.939] (n=30) |
| centralized_blackout_fraction-0p5_packet_loss-0p1 | 0.578 [0.553, 0.603] (n=30) | 338.740 [313.937, 365.886] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.933 [0.926, 0.939] (n=30) |
| centralized_blackout_fraction-0p5_packet_loss-0p3 | 0.578 [0.553, 0.603] (n=30) | 338.740 [313.937, 365.886] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.933 [0.926, 0.939] (n=30) |
| centralized_blackout_fraction-0p75_packet_loss-0p02 | 0.586 [0.562, 0.609] (n=30) | 346.468 [317.908, 377.997] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.874 [0.868, 0.880] (n=30) |
| centralized_blackout_fraction-0p75_packet_loss-0p1 | 0.586 [0.562, 0.609] (n=30) | 346.468 [317.908, 377.997] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.874 [0.868, 0.880] (n=30) |
| centralized_blackout_fraction-0p75_packet_loss-0p3 | 0.586 [0.562, 0.609] (n=30) | 346.468 [317.908, 377.997] (n=30) | - [-, -] (n=0) | - [-, -] (n=0) | 0.874 [0.868, 0.880] (n=30) |
| decentralized_blackout_fraction-0_packet_loss-0p02 | 0.606 [0.582, 0.629] (n=30) | 324.241 [303.058, 346.069] (n=30) | 26.442 [26.070, 26.798] (n=30) | 253466.933 [239461.773, 266705.760] (n=30) | 1.000 [0.999, 1.000] (n=30) |
| decentralized_blackout_fraction-0_packet_loss-0p1 | 0.607 [0.586, 0.627] (n=30) | 324.020 [304.310, 342.629] (n=30) | 29.490 [28.874, 30.013] (n=30) | 285062.000 [268303.513, 301155.482] (n=30) | 1.000 [0.999, 1.000] (n=30) |
| decentralized_blackout_fraction-0_packet_loss-0p3 | 0.614 [0.594, 0.634] (n=30) | 317.918 [299.235, 336.478] (n=30) | 40.542 [39.941, 41.113] (n=30) | 391165.267 [368125.932, 413911.480] (n=30) | 1.000 [0.999, 1.000] (n=30) |
| decentralized_blackout_fraction-0p25_packet_loss-0p02 | 0.609 [0.585, 0.634] (n=30) | 324.185 [303.007, 345.961] (n=30) | 24.726 [23.988, 25.568] (n=30) | 244720.933 [230557.162, 258030.383] (n=30) | 0.949 [0.943, 0.955] (n=30) |
| decentralized_blackout_fraction-0p25_packet_loss-0p1 | 0.607 [0.585, 0.628] (n=30) | 324.020 [304.310, 342.629] (n=30) | 28.135 [27.269, 29.043] (n=30) | 278967.800 [261224.965, 295999.948] (n=30) | 0.950 [0.944, 0.955] (n=30) |
| decentralized_blackout_fraction-0p25_packet_loss-0p3 | 0.609 [0.589, 0.630] (n=30) | 317.316 [298.527, 335.957] (n=30) | 38.146 [37.193, 39.200] (n=30) | 379225.333 [355824.172, 402174.907] (n=30) | 0.949 [0.942, 0.955] (n=30) |
| decentralized_blackout_fraction-0p5_packet_loss-0p02 | 0.608 [0.582, 0.633] (n=30) | 324.175 [303.007, 345.950] (n=30) | 24.489 [23.828, 25.161] (n=30) | 238833.533 [226322.308, 250604.037] (n=30) | 0.931 [0.925, 0.938] (n=30) |
| decentralized_blackout_fraction-0p5_packet_loss-0p1 | 0.609 [0.587, 0.630] (n=30) | 324.020 [304.310, 342.629] (n=30) | 27.820 [26.966, 28.643] (n=30) | 269994.933 [253401.348, 286063.525] (n=30) | 0.931 [0.925, 0.937] (n=30) |
| decentralized_blackout_fraction-0p5_packet_loss-0p3 | 0.611 [0.589, 0.634] (n=30) | 317.218 [298.454, 335.924] (n=30) | 37.338 [36.306, 38.402] (n=30) | 365789.467 [343200.558, 388431.490] (n=30) | 0.930 [0.924, 0.936] (n=30) |
| decentralized_blackout_fraction-0p75_packet_loss-0p02 | 0.610 [0.586, 0.634] (n=30) | 323.701 [302.961, 344.950] (n=30) | 22.699 [22.086, 23.287] (n=30) | 226813.467 [214618.302, 238463.937] (n=30) | 0.877 [0.871, 0.883] (n=30) |
| decentralized_blackout_fraction-0p75_packet_loss-0p1 | 0.603 [0.582, 0.623] (n=30) | 324.020 [304.310, 342.629] (n=30) | 25.727 [24.944, 26.467] (n=30) | 256234.333 [241067.167, 270725.060] (n=30) | 0.873 [0.868, 0.879] (n=30) |
| decentralized_blackout_fraction-0p75_packet_loss-0p3 | 0.608 [0.588, 0.627] (n=30) | 318.023 [299.364, 336.582] (n=30) | 35.142 [34.187, 36.058] (n=30) | 350717.600 [330232.860, 371238.385] (n=30) | 0.874 [0.868, 0.881] (n=30) |
| hybrid_blackout_fraction-0_packet_loss-0p02 | 0.608 [0.587, 0.629] (n=30) | 340.019 [314.524, 367.753] (n=30) | 1.000 [1.000, 1.000] (n=3) | 0.000 [0.000, 0.000] (n=3) | 0.999 [0.999, 1.000] (n=30) |
| hybrid_blackout_fraction-0_packet_loss-0p1 | 0.608 [0.587, 0.629] (n=30) | 340.019 [314.524, 367.753] (n=30) | 1.000 [1.000, 1.000] (n=3) | 0.000 [0.000, 0.000] (n=3) | 0.999 [0.999, 1.000] (n=30) |
| hybrid_blackout_fraction-0_packet_loss-0p3 | 0.608 [0.587, 0.629] (n=30) | 340.019 [314.524, 367.753] (n=30) | 1.000 [1.000, 1.000] (n=3) | 0.000 [0.000, 0.000] (n=3) | 0.999 [0.999, 1.000] (n=30) |
| hybrid_blackout_fraction-0p25_packet_loss-0p02 | 0.596 [0.573, 0.618] (n=30) | 340.028 [314.496, 367.860] (n=30) | 9.215 [7.430, 11.232] (n=30) | 4277.267 [2770.835, 6117.260] (n=30) | 0.951 [0.945, 0.956] (n=30) |
| hybrid_blackout_fraction-0p25_packet_loss-0p1 | 0.596 [0.573, 0.618] (n=30) | 340.028 [314.496, 367.860] (n=30) | 11.269 [9.364, 13.425] (n=30) | 5026.600 [3326.388, 7092.662] (n=30) | 0.951 [0.945, 0.956] (n=30) |
| hybrid_blackout_fraction-0p25_packet_loss-0p3 | 0.596 [0.573, 0.618] (n=30) | 340.028 [314.496, 367.860] (n=30) | 16.150 [13.545, 19.094] (n=30) | 7119.000 [4751.167, 9988.242] (n=30) | 0.951 [0.945, 0.956] (n=30) |
| hybrid_blackout_fraction-0p5_packet_loss-0p02 | 0.602 [0.582, 0.622] (n=30) | 340.027 [314.496, 367.845] (n=30) | 10.375 [8.526, 12.455] (n=30) | 5467.800 [3743.865, 7573.297] (n=30) | 0.932 [0.926, 0.939] (n=30) |
| hybrid_blackout_fraction-0p5_packet_loss-0p1 | 0.602 [0.582, 0.622] (n=30) | 340.027 [314.496, 367.845] (n=30) | 12.380 [10.368, 14.638] (n=30) | 6359.267 [4407.987, 8735.808] (n=30) | 0.932 [0.926, 0.939] (n=30) |
| hybrid_blackout_fraction-0p5_packet_loss-0p3 | 0.602 [0.582, 0.622] (n=30) | 340.027 [314.496, 367.845] (n=30) | 17.491 [14.779, 20.553] (n=30) | 8898.067 [6209.433, 12146.368] (n=30) | 0.932 [0.926, 0.939] (n=30) |
| hybrid_blackout_fraction-0p75_packet_loss-0p02 | 0.605 [0.582, 0.627] (n=30) | 344.275 [317.129, 373.265] (n=30) | 12.510 [11.014, 13.978] (n=30) | 10261.867 [8161.518, 12557.033] (n=30) | 0.875 [0.869, 0.882] (n=30) |
| hybrid_blackout_fraction-0p75_packet_loss-0p1 | 0.605 [0.582, 0.627] (n=30) | 344.275 [317.129, 373.265] (n=30) | 14.563 [12.934, 16.170] (n=30) | 11777.800 [9421.333, 14370.717] (n=30) | 0.875 [0.869, 0.882] (n=30) |
| hybrid_blackout_fraction-0p75_packet_loss-0p3 | 0.605 [0.582, 0.627] (n=30) | 344.275 [317.129, 373.265] (n=30) | 20.319 [18.115, 22.477] (n=30) | 16341.667 [13133.448, 19891.905] (n=30) | 0.875 [0.869, 0.882] (n=30) |
| hybrid_relay_blackout_fraction-0_packet_loss-0p02 | 0.606 [0.585, 0.627] (n=30) | 340.175 [314.675, 367.911] (n=30) | 1.000 [1.000, 1.000] (n=3) | 0.000 [0.000, 0.000] (n=3) | 0.999 [0.999, 1.000] (n=30) |
| hybrid_relay_blackout_fraction-0_packet_loss-0p1 | 0.606 [0.585, 0.627] (n=30) | 340.175 [314.675, 367.911] (n=30) | 1.000 [1.000, 1.000] (n=3) | 0.000 [0.000, 0.000] (n=3) | 0.999 [0.999, 1.000] (n=30) |
| hybrid_relay_blackout_fraction-0_packet_loss-0p3 | 0.606 [0.585, 0.627] (n=30) | 340.175 [314.675, 367.911] (n=30) | 1.000 [1.000, 1.000] (n=3) | 0.000 [0.000, 0.000] (n=3) | 0.999 [0.999, 1.000] (n=30) |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p02 | 0.600 [0.579, 0.620] (n=30) | 340.268 [314.702, 368.045] (n=30) | 9.257 [7.393, 11.281] (n=30) | 3280.200 [2132.258, 4567.388] (n=30) | 0.958 [0.951, 0.964] (n=30) |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p1 | 0.600 [0.579, 0.620] (n=30) | 340.268 [314.702, 368.045] (n=30) | 11.242 [9.233, 13.446] (n=30) | 3870.600 [2558.328, 5335.807] (n=30) | 0.958 [0.951, 0.964] (n=30) |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p3 | 0.600 [0.579, 0.620] (n=30) | 340.268 [314.702, 368.045] (n=30) | 16.083 [13.340, 19.080] (n=30) | 5475.200 [3651.198, 7495.942] (n=30) | 0.958 [0.951, 0.964] (n=30) |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p02 | 0.604 [0.583, 0.625] (n=30) | 339.967 [314.447, 367.770] (n=30) | 10.577 [8.451, 12.880] (n=30) | 4692.800 [3247.493, 6218.945] (n=30) | 0.938 [0.931, 0.944] (n=30) |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p1 | 0.604 [0.583, 0.625] (n=30) | 339.967 [314.447, 367.770] (n=30) | 12.556 [10.283, 15.009] (n=30) | 5475.400 [3853.778, 7190.075] (n=30) | 0.938 [0.931, 0.944] (n=30) |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p3 | 0.604 [0.583, 0.625] (n=30) | 339.967 [314.447, 367.770] (n=30) | 17.725 [14.610, 21.063] (n=30) | 7685.867 [5439.595, 10063.087] (n=30) | 0.938 [0.931, 0.944] (n=30) |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p02 | 0.603 [0.582, 0.624] (n=30) | 344.253 [317.140, 373.143] (n=30) | 13.846 [11.995, 15.780] (n=30) | 11844.533 [9331.248, 14407.970] (n=30) | 0.875 [0.869, 0.881] (n=30) |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p1 | 0.603 [0.582, 0.624] (n=30) | 344.253 [317.140, 373.143] (n=30) | 16.003 [13.937, 18.148] (n=30) | 13527.400 [10707.592, 16396.910] (n=30) | 0.875 [0.869, 0.881] (n=30) |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p3 | 0.603 [0.582, 0.624] (n=30) | 344.253 [317.140, 373.143] (n=30) | 22.146 [19.388, 24.990] (n=30) | 18605.933 [14815.123, 22441.850] (n=30) | 0.875 [0.869, 0.881] (n=30) |

Per-run values for every recorded metric are in [results.csv](results.csv).

Paired Wilcoxon signed-rank vs `centralized_blackout_fraction-0_packet_loss-0p02` (Holm over each variant's metrics).
Rank-biserial effect measures the direction and rank of the variant minus baseline.

| variant | metric | better if | n | mean diff | positive/negative | rank-biserial | p | p (Holm) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| centralized_blackout_fraction-0_packet_loss-0p1 | pwc | higher | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| centralized_blackout_fraction-0_packet_loss-0p1 | critical_response_time_s | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| centralized_blackout_fraction-0_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0_packet_loss-0p1 | comm_connectivity | higher | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| centralized_blackout_fraction-0_packet_loss-0p3 | pwc | higher | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| centralized_blackout_fraction-0_packet_loss-0p3 | critical_response_time_s | lower | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| centralized_blackout_fraction-0_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0_packet_loss-0p3 | comm_connectivity | higher | 30 | 0.000 | 0/0 | 0.000 | 1.0000 | 1.0000 | n.s. |
| centralized_blackout_fraction-0p25_packet_loss-0p02 | pwc | higher | 30 | -0.024 | 7/21 | -0.739 | 0.0006 | 0.0013 | worse |
| centralized_blackout_fraction-0p25_packet_loss-0p02 | critical_response_time_s | lower | 30 | -1.679 | 0/2 | -1.000 | 0.1797 | 0.1797 | n.s. |
| centralized_blackout_fraction-0p25_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p25_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p25_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.051 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| centralized_blackout_fraction-0p25_packet_loss-0p1 | pwc | higher | 30 | -0.024 | 7/21 | -0.739 | 0.0006 | 0.0013 | worse |
| centralized_blackout_fraction-0p25_packet_loss-0p1 | critical_response_time_s | lower | 30 | -1.679 | 0/2 | -1.000 | 0.1797 | 0.1797 | n.s. |
| centralized_blackout_fraction-0p25_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p25_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p25_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.051 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| centralized_blackout_fraction-0p25_packet_loss-0p3 | pwc | higher | 30 | -0.024 | 7/21 | -0.739 | 0.0006 | 0.0013 | worse |
| centralized_blackout_fraction-0p25_packet_loss-0p3 | critical_response_time_s | lower | 30 | -1.679 | 0/2 | -1.000 | 0.1797 | 0.1797 | n.s. |
| centralized_blackout_fraction-0p25_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p25_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p25_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.051 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| centralized_blackout_fraction-0p5_packet_loss-0p02 | pwc | higher | 30 | -0.032 | 6/22 | -0.842 | 0.0001 | 0.0002 | worse |
| centralized_blackout_fraction-0p5_packet_loss-0p02 | critical_response_time_s | lower | 30 | -1.756 | 1/2 | -0.667 | 0.2850 | 0.2850 | n.s. |
| centralized_blackout_fraction-0p5_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p5_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p5_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.067 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| centralized_blackout_fraction-0p5_packet_loss-0p1 | pwc | higher | 30 | -0.032 | 6/22 | -0.842 | 0.0001 | 0.0002 | worse |
| centralized_blackout_fraction-0p5_packet_loss-0p1 | critical_response_time_s | lower | 30 | -1.756 | 1/2 | -0.667 | 0.2850 | 0.2850 | n.s. |
| centralized_blackout_fraction-0p5_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p5_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p5_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.067 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| centralized_blackout_fraction-0p5_packet_loss-0p3 | pwc | higher | 30 | -0.032 | 6/22 | -0.842 | 0.0001 | 0.0002 | worse |
| centralized_blackout_fraction-0p5_packet_loss-0p3 | critical_response_time_s | lower | 30 | -1.756 | 1/2 | -0.667 | 0.2850 | 0.2850 | n.s. |
| centralized_blackout_fraction-0p5_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p5_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p5_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.067 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| centralized_blackout_fraction-0p75_packet_loss-0p02 | pwc | higher | 30 | -0.025 | 8/22 | -0.673 | 0.0008 | 0.0016 | worse |
| centralized_blackout_fraction-0p75_packet_loss-0p02 | critical_response_time_s | lower | 30 | 5.972 | 2/1 | 0.667 | 0.2850 | 0.2850 | n.s. |
| centralized_blackout_fraction-0p75_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p75_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p75_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.126 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| centralized_blackout_fraction-0p75_packet_loss-0p1 | pwc | higher | 30 | -0.025 | 8/22 | -0.673 | 0.0008 | 0.0016 | worse |
| centralized_blackout_fraction-0p75_packet_loss-0p1 | critical_response_time_s | lower | 30 | 5.972 | 2/1 | 0.667 | 0.2850 | 0.2850 | n.s. |
| centralized_blackout_fraction-0p75_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p75_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p75_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.126 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| centralized_blackout_fraction-0p75_packet_loss-0p3 | pwc | higher | 30 | -0.025 | 8/22 | -0.673 | 0.0008 | 0.0016 | worse |
| centralized_blackout_fraction-0p75_packet_loss-0p3 | critical_response_time_s | lower | 30 | 5.972 | 2/1 | 0.667 | 0.2850 | 0.2850 | n.s. |
| centralized_blackout_fraction-0p75_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p75_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| centralized_blackout_fraction-0p75_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.126 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| decentralized_blackout_fraction-0_packet_loss-0p02 | pwc | higher | 30 | -0.005 | 13/16 | -0.108 | 0.6114 | 0.7879 | n.s. |
| decentralized_blackout_fraction-0_packet_loss-0p02 | critical_response_time_s | lower | 30 | -16.255 | 13/17 | -0.200 | 0.3492 | 0.7879 | n.s. |
| decentralized_blackout_fraction-0_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0_packet_loss-0p02 | comm_connectivity | higher | 30 | 0.000 | 5/3 | 0.444 | 0.2626 | 0.7879 | n.s. |
| decentralized_blackout_fraction-0_packet_loss-0p1 | pwc | higher | 30 | -0.004 | 15/14 | -0.002 | 0.9914 | 0.9914 | n.s. |
| decentralized_blackout_fraction-0_packet_loss-0p1 | critical_response_time_s | lower | 30 | -16.475 | 12/18 | -0.230 | 0.2801 | 0.8403 | n.s. |
| decentralized_blackout_fraction-0_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0_packet_loss-0p1 | comm_connectivity | higher | 30 | 0.000 | 5/3 | 0.278 | 0.4838 | 0.9677 | n.s. |
| decentralized_blackout_fraction-0_packet_loss-0p3 | pwc | higher | 30 | 0.004 | 16/13 | 0.085 | 0.6891 | 1.0000 | n.s. |
| decentralized_blackout_fraction-0_packet_loss-0p3 | critical_response_time_s | lower | 30 | -22.577 | 12/18 | -0.295 | 0.1642 | 0.4926 | n.s. |
| decentralized_blackout_fraction-0_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0_packet_loss-0p3 | comm_connectivity | higher | 30 | 0.000 | 5/5 | 0.200 | 0.5751 | 1.0000 | n.s. |
| decentralized_blackout_fraction-0p25_packet_loss-0p02 | pwc | higher | 30 | -0.001 | 15/15 | 0.024 | 0.9193 | 0.9193 | n.s. |
| decentralized_blackout_fraction-0p25_packet_loss-0p02 | critical_response_time_s | lower | 30 | -16.311 | 13/17 | -0.200 | 0.3492 | 0.6984 | n.s. |
| decentralized_blackout_fraction-0p25_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p25_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p25_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.050 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| decentralized_blackout_fraction-0p25_packet_loss-0p1 | pwc | higher | 30 | -0.004 | 16/14 | -0.015 | 0.9515 | 0.9515 | n.s. |
| decentralized_blackout_fraction-0p25_packet_loss-0p1 | critical_response_time_s | lower | 30 | -16.475 | 12/18 | -0.230 | 0.2801 | 0.5602 | n.s. |
| decentralized_blackout_fraction-0p25_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p25_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p25_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.050 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| decentralized_blackout_fraction-0p25_packet_loss-0p3 | pwc | higher | 30 | -0.001 | 16/14 | -0.006 | 0.9838 | 0.9838 | n.s. |
| decentralized_blackout_fraction-0p25_packet_loss-0p3 | critical_response_time_s | lower | 30 | -23.180 | 12/18 | -0.295 | 0.1642 | 0.3284 | n.s. |
| decentralized_blackout_fraction-0p25_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p25_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p25_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.051 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| decentralized_blackout_fraction-0p5_packet_loss-0p02 | pwc | higher | 30 | -0.002 | 15/15 | -0.019 | 0.9354 | 0.9354 | n.s. |
| decentralized_blackout_fraction-0p5_packet_loss-0p02 | critical_response_time_s | lower | 30 | -16.321 | 13/17 | -0.200 | 0.3492 | 0.6984 | n.s. |
| decentralized_blackout_fraction-0p5_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p5_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p5_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.068 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| decentralized_blackout_fraction-0p5_packet_loss-0p1 | pwc | higher | 30 | -0.001 | 16/14 | 0.006 | 0.9838 | 0.9838 | n.s. |
| decentralized_blackout_fraction-0p5_packet_loss-0p1 | critical_response_time_s | lower | 30 | -16.475 | 12/18 | -0.230 | 0.2801 | 0.5602 | n.s. |
| decentralized_blackout_fraction-0p5_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p5_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p5_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.069 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| decentralized_blackout_fraction-0p5_packet_loss-0p3 | pwc | higher | 30 | 0.001 | 17/13 | 0.071 | 0.7457 | 0.7457 | n.s. |
| decentralized_blackout_fraction-0p5_packet_loss-0p3 | critical_response_time_s | lower | 30 | -23.278 | 12/18 | -0.295 | 0.1642 | 0.3284 | n.s. |
| decentralized_blackout_fraction-0p5_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p5_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p5_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.069 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| decentralized_blackout_fraction-0p75_packet_loss-0p02 | pwc | higher | 30 | -0.000 | 15/14 | 0.011 | 0.9569 | 0.9569 | n.s. |
| decentralized_blackout_fraction-0p75_packet_loss-0p02 | critical_response_time_s | lower | 30 | -16.794 | 13/17 | -0.204 | 0.3387 | 0.6775 | n.s. |
| decentralized_blackout_fraction-0p75_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p75_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p75_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.123 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| decentralized_blackout_fraction-0p75_packet_loss-0p1 | pwc | higher | 30 | -0.008 | 14/15 | -0.113 | 0.5963 | 0.5963 | n.s. |
| decentralized_blackout_fraction-0p75_packet_loss-0p1 | critical_response_time_s | lower | 30 | -16.475 | 12/18 | -0.230 | 0.2801 | 0.5602 | n.s. |
| decentralized_blackout_fraction-0p75_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p75_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p75_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.126 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| decentralized_blackout_fraction-0p75_packet_loss-0p3 | pwc | higher | 30 | -0.003 | 13/13 | -0.060 | 0.7897 | 0.7897 | n.s. |
| decentralized_blackout_fraction-0p75_packet_loss-0p3 | critical_response_time_s | lower | 30 | -22.473 | 12/18 | -0.295 | 0.1642 | 0.3284 | n.s. |
| decentralized_blackout_fraction-0p75_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p75_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| decentralized_blackout_fraction-0p75_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.125 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_blackout_fraction-0_packet_loss-0p02 | pwc | higher | 30 | -0.002 | 1/4 | -0.467 | 0.3452 | 0.8200 | n.s. |
| hybrid_blackout_fraction-0_packet_loss-0p02 | critical_response_time_s | lower | 30 | -0.477 | 1/3 | -0.600 | 0.2733 | 0.8200 | n.s. |
| hybrid_blackout_fraction-0_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.000 | 2/2 | -0.200 | 0.7150 | 0.8200 | n.s. |
| hybrid_blackout_fraction-0_packet_loss-0p1 | pwc | higher | 30 | -0.002 | 1/4 | -0.467 | 0.3452 | 0.8200 | n.s. |
| hybrid_blackout_fraction-0_packet_loss-0p1 | critical_response_time_s | lower | 30 | -0.477 | 1/3 | -0.600 | 0.2733 | 0.8200 | n.s. |
| hybrid_blackout_fraction-0_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.000 | 2/2 | -0.200 | 0.7150 | 0.8200 | n.s. |
| hybrid_blackout_fraction-0_packet_loss-0p3 | pwc | higher | 30 | -0.002 | 1/4 | -0.467 | 0.3452 | 0.8200 | n.s. |
| hybrid_blackout_fraction-0_packet_loss-0p3 | critical_response_time_s | lower | 30 | -0.477 | 1/3 | -0.600 | 0.2733 | 0.8200 | n.s. |
| hybrid_blackout_fraction-0_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.000 | 2/2 | -0.200 | 0.7150 | 0.8200 | n.s. |
| hybrid_blackout_fraction-0p25_packet_loss-0p02 | pwc | higher | 30 | -0.014 | 13/16 | -0.490 | 0.0213 | 0.0426 | worse |
| hybrid_blackout_fraction-0p25_packet_loss-0p02 | critical_response_time_s | lower | 30 | -0.468 | 2/5 | -0.357 | 0.3980 | 0.3980 | n.s. |
| hybrid_blackout_fraction-0p25_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p25_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p25_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.049 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_blackout_fraction-0p25_packet_loss-0p1 | pwc | higher | 30 | -0.014 | 13/16 | -0.490 | 0.0213 | 0.0426 | worse |
| hybrid_blackout_fraction-0p25_packet_loss-0p1 | critical_response_time_s | lower | 30 | -0.468 | 2/5 | -0.357 | 0.3980 | 0.3980 | n.s. |
| hybrid_blackout_fraction-0p25_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p25_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p25_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.049 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_blackout_fraction-0p25_packet_loss-0p3 | pwc | higher | 30 | -0.014 | 13/16 | -0.490 | 0.0213 | 0.0426 | worse |
| hybrid_blackout_fraction-0p25_packet_loss-0p3 | critical_response_time_s | lower | 30 | -0.468 | 2/5 | -0.357 | 0.3980 | 0.3980 | n.s. |
| hybrid_blackout_fraction-0p25_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p25_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p25_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.049 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_blackout_fraction-0p5_packet_loss-0p02 | pwc | higher | 30 | -0.008 | 13/16 | -0.434 | 0.0410 | 0.0820 | n.s. |
| hybrid_blackout_fraction-0p5_packet_loss-0p02 | critical_response_time_s | lower | 30 | -0.469 | 2/4 | -0.333 | 0.4631 | 0.4631 | n.s. |
| hybrid_blackout_fraction-0p5_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p5_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p5_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.067 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_blackout_fraction-0p5_packet_loss-0p1 | pwc | higher | 30 | -0.008 | 13/16 | -0.434 | 0.0410 | 0.0820 | n.s. |
| hybrid_blackout_fraction-0p5_packet_loss-0p1 | critical_response_time_s | lower | 30 | -0.469 | 2/4 | -0.333 | 0.4631 | 0.4631 | n.s. |
| hybrid_blackout_fraction-0p5_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p5_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p5_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.067 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_blackout_fraction-0p5_packet_loss-0p3 | pwc | higher | 30 | -0.008 | 13/16 | -0.434 | 0.0410 | 0.0820 | n.s. |
| hybrid_blackout_fraction-0p5_packet_loss-0p3 | critical_response_time_s | lower | 30 | -0.469 | 2/4 | -0.333 | 0.4631 | 0.4631 | n.s. |
| hybrid_blackout_fraction-0p5_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p5_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p5_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.067 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_blackout_fraction-0p75_packet_loss-0p02 | pwc | higher | 30 | -0.006 | 14/13 | -0.206 | 0.3488 | 0.6210 | n.s. |
| hybrid_blackout_fraction-0p75_packet_loss-0p02 | critical_response_time_s | lower | 30 | 3.779 | 4/3 | 0.429 | 0.3105 | 0.6210 | n.s. |
| hybrid_blackout_fraction-0p75_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p75_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p75_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.124 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_blackout_fraction-0p75_packet_loss-0p1 | pwc | higher | 30 | -0.006 | 14/13 | -0.206 | 0.3488 | 0.6210 | n.s. |
| hybrid_blackout_fraction-0p75_packet_loss-0p1 | critical_response_time_s | lower | 30 | 3.779 | 4/3 | 0.429 | 0.3105 | 0.6210 | n.s. |
| hybrid_blackout_fraction-0p75_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p75_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p75_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.124 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_blackout_fraction-0p75_packet_loss-0p3 | pwc | higher | 30 | -0.006 | 14/13 | -0.212 | 0.3366 | 0.6210 | n.s. |
| hybrid_blackout_fraction-0p75_packet_loss-0p3 | critical_response_time_s | lower | 30 | 3.779 | 4/3 | 0.429 | 0.3105 | 0.6210 | n.s. |
| hybrid_blackout_fraction-0p75_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p75_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_blackout_fraction-0p75_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.124 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_relay_blackout_fraction-0_packet_loss-0p02 | pwc | higher | 30 | -0.004 | 2/8 | -0.673 | 0.0593 | 0.1780 | n.s. |
| hybrid_relay_blackout_fraction-0_packet_loss-0p02 | critical_response_time_s | lower | 30 | -0.321 | 2/4 | -0.333 | 0.4631 | 0.9261 | n.s. |
| hybrid_relay_blackout_fraction-0_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.000 | 2/3 | -0.333 | 0.5002 | 0.9261 | n.s. |
| hybrid_relay_blackout_fraction-0_packet_loss-0p1 | pwc | higher | 30 | -0.004 | 2/8 | -0.673 | 0.0593 | 0.1780 | n.s. |
| hybrid_relay_blackout_fraction-0_packet_loss-0p1 | critical_response_time_s | lower | 30 | -0.321 | 2/4 | -0.333 | 0.4631 | 0.9261 | n.s. |
| hybrid_relay_blackout_fraction-0_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.000 | 2/3 | -0.333 | 0.5002 | 0.9261 | n.s. |
| hybrid_relay_blackout_fraction-0_packet_loss-0p3 | pwc | higher | 30 | -0.004 | 2/8 | -0.673 | 0.0593 | 0.1780 | n.s. |
| hybrid_relay_blackout_fraction-0_packet_loss-0p3 | critical_response_time_s | lower | 30 | -0.321 | 2/4 | -0.333 | 0.4631 | 0.9261 | n.s. |
| hybrid_relay_blackout_fraction-0_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.000 | 2/3 | -0.333 | 0.5002 | 0.9261 | n.s. |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p02 | pwc | higher | 30 | -0.010 | 13/16 | -0.393 | 0.0645 | 0.1290 | n.s. |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p02 | critical_response_time_s | lower | 30 | -0.228 | 3/5 | -0.167 | 0.6744 | 0.6744 | n.s. |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.042 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p1 | pwc | higher | 30 | -0.010 | 13/16 | -0.393 | 0.0645 | 0.1290 | n.s. |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p1 | critical_response_time_s | lower | 30 | -0.228 | 3/5 | -0.167 | 0.6744 | 0.6744 | n.s. |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.042 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p3 | pwc | higher | 30 | -0.010 | 13/16 | -0.393 | 0.0645 | 0.1290 | n.s. |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p3 | critical_response_time_s | lower | 30 | -0.228 | 3/5 | -0.167 | 0.6744 | 0.6744 | n.s. |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p25_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.042 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p02 | pwc | higher | 30 | -0.006 | 12/16 | -0.251 | 0.2455 | 0.4910 | n.s. |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p02 | critical_response_time_s | lower | 30 | -0.529 | 3/5 | -0.278 | 0.4838 | 0.4910 | n.s. |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.062 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p1 | pwc | higher | 30 | -0.006 | 12/16 | -0.251 | 0.2455 | 0.4910 | n.s. |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p1 | critical_response_time_s | lower | 30 | -0.529 | 3/5 | -0.278 | 0.4838 | 0.4910 | n.s. |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.062 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p3 | pwc | higher | 30 | -0.006 | 12/16 | -0.251 | 0.2455 | 0.4910 | n.s. |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p3 | critical_response_time_s | lower | 30 | -0.529 | 3/5 | -0.278 | 0.4838 | 0.4910 | n.s. |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p5_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.062 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p02 | pwc | higher | 30 | -0.007 | 13/14 | -0.233 | 0.2904 | 0.5252 | n.s. |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p02 | critical_response_time_s | lower | 30 | 3.757 | 5/3 | 0.444 | 0.2626 | 0.5252 | n.s. |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p02 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p02 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p02 | comm_connectivity | higher | 30 | -0.125 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p1 | pwc | higher | 30 | -0.007 | 13/14 | -0.233 | 0.2904 | 0.5252 | n.s. |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p1 | critical_response_time_s | lower | 30 | 3.757 | 5/3 | 0.444 | 0.2626 | 0.5252 | n.s. |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p1 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p1 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p1 | comm_connectivity | higher | 30 | -0.125 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p3 | pwc | higher | 30 | -0.007 | 13/14 | -0.238 | 0.2796 | 0.5252 | n.s. |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p3 | critical_response_time_s | lower | 30 | 3.757 | 5/3 | 0.444 | 0.2626 | 0.5252 | n.s. |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p3 | cbba_rounds_mean | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p3 | cbba_messages | lower | 0 | - | 0/0 | - | - | - | insufficient pairs |
| hybrid_relay_blackout_fraction-0p75_packet_loss-0p3 | comm_connectivity | higher | 30 | -0.125 | 0/30 | -1.000 | 0.0000 | 0.0000 | worse |

## Figures

- [blackout pwc loss-0.02](figures/blackout_pwc_loss-0.02.pdf)
- [blackout critical response time s loss-0.02](figures/blackout_critical_response_time_s_loss-0.02.pdf)
- [blackout comm connectivity loss-0.02](figures/blackout_comm_connectivity_loss-0.02.pdf)
- [blackout pwc loss-0.1](figures/blackout_pwc_loss-0.1.pdf)
- [blackout critical response time s loss-0.1](figures/blackout_critical_response_time_s_loss-0.1.pdf)
- [blackout comm connectivity loss-0.1](figures/blackout_comm_connectivity_loss-0.1.pdf)
- [blackout pwc loss-0.3](figures/blackout_pwc_loss-0.3.pdf)
- [blackout critical response time s loss-0.3](figures/blackout_critical_response_time_s_loss-0.3.pdf)
- [blackout comm connectivity loss-0.3](figures/blackout_comm_connectivity_loss-0.3.pdf)
- [pareto pwc energy](figures/pareto_pwc_energy.pdf)
- [soc centralized blackout fraction-0p75 packet loss-0p02 s1](figures/soc_centralized_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [activity centralized blackout fraction-0p75 packet loss-0p02 s1](figures/activity_centralized_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [stations centralized blackout fraction-0p75 packet loss-0p02 s1](figures/stations_centralized_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [soc decentralized blackout fraction-0p75 packet loss-0p02 s1](figures/soc_decentralized_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [activity decentralized blackout fraction-0p75 packet loss-0p02 s1](figures/activity_decentralized_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [stations decentralized blackout fraction-0p75 packet loss-0p02 s1](figures/stations_decentralized_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [soc hybrid blackout fraction-0p75 packet loss-0p02 s1](figures/soc_hybrid_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [activity hybrid blackout fraction-0p75 packet loss-0p02 s1](figures/activity_hybrid_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [stations hybrid blackout fraction-0p75 packet loss-0p02 s1](figures/stations_hybrid_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [soc hybrid relay blackout fraction-0p75 packet loss-0p02 s1](figures/soc_hybrid_relay_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [activity hybrid relay blackout fraction-0p75 packet loss-0p02 s1](figures/activity_hybrid_relay_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [stations hybrid relay blackout fraction-0p75 packet loss-0p02 s1](figures/stations_hybrid_relay_blackout_fraction-0p75_packet_loss-0p02_s1.pdf)
- [response cdf](figures/response_cdf.pdf)

## Discussion

The following means use the most severe tested setting, a 75% blackout
with a 0.30 packet-loss floor, paired over 30 seeds.

| Coordination mode | PWC | Connectivity | Critical response |
|---|---:|---:|---:|
| Centralized | 58.6% | 87.4% | 5.77 min |
| Decentralized | 60.8% | 87.4% | 5.30 min |
| Hybrid | 60.5% | 87.5% | 5.74 min |
| Hybrid with relay planning | 60.3% | 87.5% | 5.74 min |

At 75% blackout, increasing the loss floor from 0.02 to 0.30 raised the
decentralized mode's mean rounds per CBBA negotiation from 22.70 to 35.14
and mean per-mission message count from 226,813 to 350,718. Its mean
per-mission maximum planning latency at the severe setting was 6.29 s,
above the 5 s target. Connectivity is measured as reachability from the
station mesh. Packet loss affects consensus messages and can change flight
decisions without changing the reachability of a given graph.

At the severe setting, enabling hybrid relay planning changed mean PWC
by −0.15 percentage points (95% paired bootstrap interval −0.89 to +0.62)
and connectivity by −0.05 points (−0.17 to +0.06). Both intervals include
zero. The enabled arm completed 11 of the 20 implicit relay tasks it created
in those 30 missions.

Across all 1,440 missions, the validator recorded zero invalid plans.
There were 11 depletions, each following an emergency-landing command, and
three collisions. All three collisions were the same HEAVY-01 and SCOUT-04
event at 3,093 s in decentralized seed 11 at the 0.02 loss floor, repeated
across the 0%, 25% and 50% blackout treatments.
