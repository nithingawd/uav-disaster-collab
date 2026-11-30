# Phase 6: Decentralized Collaboration (CBBA) and Hybrid Coordination

Date: 2026-11-30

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
| Full connectivity: EA-CBBA ≥ 90 % of centralized EAI PWC | **Met.** Ratio 1.026 [1.003, 1.048]: 0.601 vs 0.586 | `reports/phase6/full_connectivity/report.md` (`ea_cbba_vs_eai`) |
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
| Full connectivity, EA-CBBA | 25.7 / 35.4 | 315 k | 1.000 | 0 | n/a (GCS group) |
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

## Open issues

1. **Relay reward discount (human decision needed).** The PRD 8.3 reward is discounted
   from `release_time`. An implicit relay cannot start until its window opens 10–20 min
   later, so under the experiment weights a feasible 900 s shift scores below zero and is
   declined (0.8 of 5 relays served). Discounting from `max(release, window start)`
   would fix this. However, it changes the objective for every time-windowed task,
   including the Phase 5 REL-03.
2. **Collisions in `central_blackout` (2 of 30 runs).** These are centralized-mode
   (Phase 3–4) safety mechanisms exposed by the busier blackout scenario, not Phase 6 code.
   - Seed 28: HEAVY-03 and SCOUT-02 take off together 25 m apart onto crossing legs. The
     constant-velocity avoidance look-ahead sees the conflict one tick before contact.
   - Seed 9: SCOUT-04, hovering on a task, is the lower id and should descend, but it
     climbs while SCOUT-05 climbs along its route through it.
   - The 150 other blackout runs, all full-connectivity runs and all Phase 5 runs had no
     collisions. A fix is needed before Phase 7 relies on dense replanning.
3. **Cold EA-CBBA round 6.2 s** exceeds the 5 s latency KPI. The first round of a run
   builds coverage and items; warm rounds take 2.4 s.
4. **`relay_role` costs throughput.** Two UAVs stop flying surveys (hybrid PWC 0.567 vs
   0.590 plain). Revisit once relays are actually served (issue 1).
5. **Information model (I5).** A frozen per-group task view, as of the last GCS contact,
   would make the duplicate-claim guard and the merge do real work.
6. `central_blackout` seed 30 had 2 plans rejected by the validator ("GOTO crosses a
   hazard"). The validator caught them, so they were never flown.
7. Deferred minor findings from the final review:
   - IREL tasks created after the groups are computed can wait up to
     `batch_interval_s`.
   - Tasks released by a merge bypass the partition for one tick.
   - `ReservationConsensus` books all known stops, not only earlier ones.
   - `ReservationConsensus.size` under-counts bytes.
   - The CBBA message RNG key can repeat for two groups that share the same smallest id
     in the same second.
   - An allocation round with no groups records a 0.0 latency sample.
8. Carried over from Phase 5: the PWC target of ≥ 0.90 is not met by any allocator, and
   scripted relays longer than endurance are still unserved (ADR 0010 Q1).
