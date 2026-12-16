# Phase 9 experiment results

The seven studies completed 2,700 full simulation missions and 80 allocations
across 20 small validation instances. The simulation studies used 30 paired
seeds per treatment. The reports include bootstrap intervals, paired tests
and PDF/PNG figures. [Experiment design](../docs/decisions/0027-phase9-experiment-design.md)

| Study | Runs | Main result | Report |
|---|---:|---|---|
| E1 · Allocation | 150 | Greedy and auction led mean priority-weighted completion at 64.8% each, rounded. Insertion + ALNS responded 4.08 minutes faster than greedy and used 8.7% more Wh per completed task. | [Allocation comparison](allocation_comparison/report.md) |
| E2 · Energy policy | 360 | QueueAware reduced matched mean wait from 2.17 to 0.47 minutes. The 78.4% reduction exceeded the 30% target, with a paired 95% interval of 67.4% to 86.0%. | [Energy ablation](energy_policy_comparison/report.md) |
| E3 · Joint vs. decoupled | 60 | Joint planning raised mean priority-weighted completion from 39.5% to 61.1%. Its 54.7% relative increase met the 10% target. The 1.3% energy saving missed the 15% target. | [Joint comparison](joint_vs_decoupled/report.md) |
| E4 · Communications | 1,440 | At 75% blackout and 0.30 loss floor, decentralized and hybrid averaged 60.8% and 60.5% priority-weighted completion versus 58.6% centralized. At that blackout extent, higher loss raised decentralized CBBA rounds from 22.70 to 35.14 per negotiation. | [Communication sweep](comm_degradation_sweep/report.md) |
| E5 · Scalability | 480 | At 200 tasks, mean priority-weighted completion increased from 51.4% with five UAVs to 99.4% with 40. The largest case reached 815 MiB peak process RSS and 13.24 s for its slowest planning cycle. | [Scalability sweep](scalability/report.md) |
| E6 · Dynamic events | 210 | From a 62.3% default, reducing mean time between UAV failures to 5,000 s lowered completion to 50.5%. Two arrivals per minute lowered it to 38.6% and raised planning p95 from 1.66 to 4.31 s. | [Robustness study](dynamic_robustness/report.md) |
| E7 · Optimality gap | 80 allocations | The MILP proved optimality on 3 of 20 instances. Against the feasible incumbents, planned gaps averaged −0.12% for insertion, −0.16% for insertion + ALNS and +11.86% for CBBA. | [Optimality gap](heuristic_optimality_gap/report.md) |

The full simulation missions recorded 26 battery depletions, 2,985 reserve
entries, 18 collisions and two invalid plans. The zero-depletion target held
for the default arm. All recorded depletions followed emergency-landing
commands in other treatments. The progress report details the individual
KPI comparisons and E1 event timeline.
[Phase 9 progress and acceptance evidence](../docs/progress/phase-9.md)

## Diagnostic runs

The 83 seed-1 diagnostics were separate 180 s runs. E4 moved its blackout
window to 30–150 s and E6 moved the three-outage treatment into that short
horizon. The directories contain the diagnostic configuration, data and
figures. [E2 diagnostic](smoke/energy_policy_comparison/report.md) ·
[E4 diagnostic](smoke/comm_degradation_sweep/report.md) ·
[E5 diagnostic](smoke/scalability/report.md) ·
[E6 diagnostic](smoke/dynamic_robustness/report.md)

The Phase 5 and Phase 6 studies were rerun on 2026-12-16 after the Phase 8 fixes.
[Phase 5 acceptance](phase5/acceptance/report.md) · [Phase 5 gap](phase5/gap/report.md) ·
[Phase 6 full connectivity](phase6/full_connectivity/report.md) ·
[Phase 6 blackout](phase6/comm_blackout/report.md)
