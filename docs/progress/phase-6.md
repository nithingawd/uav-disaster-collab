# Phase 6: Decentralized Collaboration (CBBA) and Hybrid Coordination

## Historical refresh, 2026-12-16

All original treatments and paired seeds or instances were rerun on `0326eb9`.

Full-connectivity EA-CBBA achieved 99.9% of centralized insertion PWC (95% CI 98.1% to 101.9%). The 90% target was met.

All 90 full-connectivity missions had zero depletions, invalid plans and
collisions.
[Refreshed report](../../reports/phase6/full_connectivity/report.md)

Blackout hybrid with relay planning achieved 93.8% of no-blackout centralized PWC (95% CI 91.8% to 95.8%). The 80% PWC target was met. Relay planning changed mean connectivity by +1.05 percentage points against hybrid with the same relay role (Holm p=0.489).

The hybrid treatment with relay planning had zero depletions. Across the
blackout batch, decentralized seed 12 recorded one depletion and plain
hybrid seed 15 recorded one collision. All 180 missions had zero invalid
plans. The connectivity difference with relay planning did not reach the
0.05 significance threshold.
[Refreshed report](../../reports/phase6/comm_blackout/report.md)

## Original phase record

Date: 2026-11-30

## Integration check, 2026-12-15

The historical CSV files and the tables below disagree. The 180-row blackout
CSV contains one collision (central_noblackout seed 10), two invalid plans
(central_blackout seed 30) and no depletions. The full-connectivity CSV has
one invalid plan each for eai_central seeds 1 and 10. Those two full-connectivity
runs passed on the incoming branch. Seed 30 still reproduced both invalid
plans and one hazard incursion tick. See [ADR 0025](../decisions/0025-blocked-pad-departures.md).

After the fix, full-length, validated reruns of central_blackout seed 30 and
central_noblackout seed 10 had zero collisions, depletions, invalid plans
and incursion ticks. Keep these targeted checks separate from the historical
statistics. Recompute all variants together before using their estimates.

## What was built

Design decisions are in ADR 0013 (D1–D10 plus the changes made during implementation and
acceptance). The algorithms are described in `docs/algorithms.md` §7.

- **`coordination/messaging.py`**: synchronous-round message bus with per-hop latency,
  link-dependent loss plus `cbba.extra_drop`, and message/drop/byte accounting. All live
  ground stations are contracted into one passive `GCS` consensus node.
- **`allocation/cbba.py`**: standard CBBA (`cbba`). It has bundle building, the
  original paper's update table, outbid release and a convergence test that lasts a
  loss-aware streak of quiet rounds. It also has a safety pass if the round budget runs
  out, and `CBBAResult.agreed` checks real consensus. Busy UAVs act as passive relays.
- **`allocation/ea_cbba.py`**: Energy-Aware CBBA (`energy_aware_cbba`, PRD 10.6). It has
  charging-stop insertion in bids, bid warping and station-reservation consensus
  (timestamp priority, tentative `cbba:<id>` bookings, release after a conflicting stop).
- **`coordination/modes.py`**: planning groups (GCS group and isolated components) and
  the `centralized` / `decentralized` / `hybrid` policies. Hybrid has a blackout-based
  task partition, and implicit relays always go to the GCS group. Groups are recomputed
  every tick, and a change of group triggers a replan.
- **`coordination/merge.py`**: plan merge on reconnection (hybrid). Only isolated-group
  plans are merged. A task in progress, a charge in progress or a delivery in hand is
  kept. Plans that are only travelling are aborted, and contested tasks go to the
  earliest start.
- **Execution guard**: `TaskBook.start` refuses a task another UAV has in progress, and
  `TaskBook.assign` keeps an in-progress task's owner.
- **`coordination/relay_planner.py`**: PRD 10.8 relay planning. It predicts positions
  from dispatched plans, tracks disconnected components and runs a Steiner-point search.
  Implicit `IREL-` relay tasks are split into shifts, with a hazard-aware lead time.
  Optional `coordination.relay_role` dedicates `comm_relay` UAVs to relays.
- **Engine and metrics**: per-group snapshots (`planning_reach` replaces `gcs_connected`
  in the allocators), and the `comm_connectivity` KPI. New coordination and CBBA summary
  columns cover rounds, messages, convergence, resolutions, mode switches, merges and
  implicit relays. Implicit relays are excluded from mission KPIs.
- **Experiments**: top-level `overrides:`, `ratios:` (paired-bootstrap ratio of means,
  `metrics.stats.ratio_ci`), and `world.comm.blackouts: false`.
- **Configs**:
  - `scenarios/comm_blackout.yaml`, which blacks out the northern half of the area from
    T+15 to T+60 min;
  - `configs/experiments/phase6_{full_connectivity,comm_blackout}.yaml`;
  - Phase 5 experiment files pinned to centralized mode with no relay features.

## Acceptance criteria

| Criterion | Result | Evidence |
|---|---|---|
| No double assignment after convergence in 1,000 random instances (connected graph) | **Met.** Both property tests pass and also assert full consensus (`agreed`) | `tests/property/test_cbba_conflict_free_property.py::test_cbba_conflict_free_property`, `::test_warped_cbba_conflict_free_property` |
| Full connectivity: EA-CBBA ≥ 90 % of centralized EAI PWC | **Met.** Ratio 1.029 [1.005, 1.053]: 0.606 vs 0.589. 0 collisions and 0 depletions in all 90 runs | `reports/phase6/full_connectivity/report.md` (`ea_cbba_vs_eai`) |
| `comm_blackout`: hybrid ≥ 80 % of no-blackout centralized PWC, zero depletions | **Met.** Ratio 0.960 [0.933, 0.991]: 0.567 vs 0.591. 0 depletion events in every run of every variant | `reports/phase6/comm_blackout/report.md` (`hybrid_vs_central`) |
| Relay planning measurably increases connectivity | **Met.** 0.812 vs 0.791 (+0.021, 20/4 seeds, Holm p = 0.0041) | same report, `hybrid_blackout` vs `hybrid_blackout_norelay` |

### Comm blackout (seeds 1–30, means with 95 % bootstrap CI)

| KPI | central, no blackout | central | decentralized | hybrid + relays | hybrid, role only | hybrid plain |
|---|---|---|---|---|---|---|
| PWC | 0.591 | 0.525 | 0.603 | 0.567 | 0.574 | 0.590 |
| Comm connectivity | 0.998 | 0.745 | 0.759 | 0.812 | 0.791 | 0.808 |
| Energy per task (Wh) | 147.4 | 153.6 | 144.0 | 142.2 | 135.2 | 148.2 |
| Critical response (s) | 371 | 390 | 365 | 389 | 389 | 375 |
| Depletions / invalid plans | 0 / 0 | 0 / 0.07 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Collisions | 0 | **0.07** (2 runs) | 0 | 0 | 0 | 0 |
| Implicit relays released / completed | – | – | – | 5.0 / 0.8 | – | – |

Notes:
- Without decentralized planning, the blackout costs centralized mode 11 % PWC (ratio
  0.888). Hybrid recovers most of it, and hybrid without the relay role recovers all of
  it (0.998).
- **Relay planning only makes up for the relay role.** Dedicating the two RELAY UAVs to
  relays costs about 0.017 connectivity (role only 0.791 vs plain 0.808), and implicit
  relays win back 0.021. The net gain over plain hybrid is +0.004 (n.s.). Only 0.8 of
  about 5 implicit relays per run are flown (see open issue 1).

### CBBA behaviour

| Run | Rounds mean / max | Messages per run | Converged | Safety-pass resolutions | Max decentralized latency |
|---|---|---|---|---|---|
| Full connectivity, EA-CBBA | 24.7 / 35.2 | 268 k | 1.000 | 0 | n/a (GCS group) |
| Blackout, decentralized | 22.8 / 102 | 341 k | 0.999 | 0 | 1.41 s |
| Blackout, hybrid + relays | 9.8 / 49 | 32 k | 1.000 | 0 | 1.16 s |

Latency benchmark (13 UAVs, 60 tasks): warm EA-CBBA round 2.37 s, within the 5 s KPI.
The cold first round is 6.2 s (open issue 3).

## Test results

- `uv run pytest -q`, including slow tests: **597 passed** in 17 min 25 s (8 workers max).
- `ruff check` and `ruff format --check` are clean. `mypy src/uavsim` reports no issues in
  81 files.
- New tests: CBBA rules and allocator, EA-CBBA, planning reach, messaging, modes, merge,
  relay planner, merge in the engine, experiment overrides and ratios, the CBBA
  conflict-free property tests, and the coordination-mode and relay-planning integration
  tests.
- The frontend is unchanged.

## Deviations from the PRD

All are recorded in ADR 0013:
- `allocation.cbba.max_rounds` defaults to 120, not 50. 13 UAVs and 60 tasks need 46–53
  rounds.
- Relay links have no line-of-sight check against buildings, because the comm model has
  no LOS term (§10.8).
- Relay windows are split into ≤ 900 s shifts with a hazard-aware lead time. This lifts
  ADR 0010 Q1 for implicit relays only.
- New option `coordination.relay_role` (default false). It is on in the relay variants.
- The hybrid task partition is based on blackout polygons, and implicit relays always go
  to the GCS group.
- **Information model (assumption, not modelled):** isolated groups see live task status
  and bookings. Hybrid and decentralized PWC are therefore optimistic.
- The default `coordination.mode` is now `hybrid`. Phase 5 experiment files are pinned to
  `centralized` with no relay features.

## Follow-up changes after the Phase 6 commit (ADRs 0014–0018)

Made while rerunning the reports, 2026-11-30 to 2026-12-01. Each has a test that failed
before the fix. All Phase 5 and Phase 6 reports were rerun after the last one, and the
numbers above are from that rerun.

| ADR | Change | Fixes |
|---|---|---|
| 0014 | The reward is discounted from the earliest start `max(release, window start)`, not from release. Only windowed tasks (RELAY) are affected. | Implicit relays were declined (former open issue 1). |
| 0015 | Collision avoidance predicts each UAV along its route. Take-offs away from a station are spaced 10 s apart. An avoiding UAV pauses its climb or descent. | The 2 `central_blackout` collisions (seeds 9, 28; former open issue 2). |
| 0016 | A station is unusable for planning if any of its pads fails the execution route check. | A plan, abort, replan loop that ended in a collision (`hybrid_blackout_plain` seed 1). |
| 0017 | The other UAV of a conflict holds a vertical leg that closes on the avoiding UAV. | A landing UAV descended onto an avoiding one (seed 10, Phase 5 acceptance and `central_noblackout`). |
| 0018 | (a) That hold applies only when the avoider steps away from the other UAV. (b) The hazard escape also fires after a finished plan, not only with no plan. | (a) A collision when the avoider had to step toward the held UAV (full connectivity CBBA seed 9). (b) A UAV left hovering inside a new fire until it depleted (full connectivity CBBA seed 11). |

## Fixes before Phase 7 (2026-12-01)

These fixes change run behaviour. The report numbers above predate them; the Phase 5 and
Phase 6 reports were not rerun (the gates passed with wide margins) and will be refreshed
as the Phase 7 baseline.

After the fixes: `pytest -q` **616 passed** in 16 min 15 s; ruff and mypy clean.


| Issue | Fix | Tests |
|---|---|---|
| 7 Mobile station move | ADR 0019 (user decision): UAVs on the truck's pads are evicted with the charge they have and replanned. DELIVERY pickups at the truck follow it (`Task.pickup_station`), and plans with a pending pickup there are aborted. The item cache keys on the pickup point. | `test_station_move_evicts_uavs_on_its_pads`, `test_station_move_aborts_a_pending_pickup_there`, `test_station_move_leaves_unrelated_plans_alone`, `test_delivery_pickup_follows_a_moved_station` |
| 8 Fire `max_radius_m` | `FireHazard.spread_m` caps growth at the max radius; used by `HazardCheck` and `RouteKit.sweep_clear`. | `test_fire_spread_margin_stops_at_max_radius` |
| 6 Flaky `milp_exact` validator test | Root cause: in the exact build, the reserve's home leg reused the exact planned leg when the next stop was a charge at that station; the validator uses the fast estimate, which is up to 10.6 Wh higher (HEAVY). The MILP packs reserves tightly enough to hit it. The exact build now keeps the planning manager's home legs (`with_leg_cost(..., keep_home_legs=True)`). | `test_exact_legs_keep_the_reserve_home_leg` |
| 5 Minor findings | Groups are re-partitioned right before allocation (IREL and merge-released tasks join the same tick). A losing EA-CBBA agent books only stops with priority over its own (`prior_owners`). `ReservationConsensus.size` counts the agent's own stops. The CBBA drop-stream key separates sub-second rounds. A round with no groups records no latency sample. | `test_loser_books_only_the_stops_with_priority`, `test_reservation_payload_size_counts_own_and_learned_stops` |

## Open issues

1. **Cold EA-CBBA round 6.2 s** exceeds the 5 s latency KPI. The first round builds the
   coverage sweeps (about 2.4 s) and task items; warm rounds take 2.4 s. Moved to Phase 7,
   whose acceptance requires a valid plan within the latency KPI after every scripted
   event.
2. **`relay_role` costs throughput.** Two UAVs stop flying surveys.
3. **Information model (I5).** A frozen per-group task view, as of the last GCS contact,
   would make the duplicate-claim guard and the merge do real work.
4. The seed 30 blocked-pad case is fixed in ADR 0025. Full acceptance reruns remain pending.
5. The Phase 3 4D deconfliction (ADR 0007) is still not used at dispatch. Separation in
   flight relies on the reflexes only (Phase 7 replanning).
6. **A mutual vertical hold only postpones a conflict** (ADR 0018). No unsafe case is known.
7. Carried over from Phase 5: the PWC target of ≥ 0.90 is not met by any allocator, and
   scripted relays longer than endurance are still unserved (ADR 0010 Q1).
