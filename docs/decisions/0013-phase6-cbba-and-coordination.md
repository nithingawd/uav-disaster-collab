# 0013: Phase 6 decentralized allocation, coordination modes and relay planning

- Status: accepted
- Date: 2026-11-29
- PRD sections: §4.3, §9.6, §9.7, §10.6, §10.8, §11, §14 Phase 6, §15, §16 E4

## Context

Phase 6 adds:
- CBBA and Energy-Aware CBBA (§9.6, §10.6);
- the coordination layer (§9.7): modes, message model, plan merge and relay planning
  (§10.8).

The PRD gives the algorithm outlines but leaves the following open:
- the message timing;
- the convergence test under message loss;
- how a disconnected group shares tasks with the GCS;
- what a disconnected UAV does;
- how relays are placed and sized.

As in ADRs 0004–0012, each decision below takes the simplest option consistent with the
PRD. The decisions D1–D10 were listed in the Phase 6 plan
(`docs/superpowers/plans/2026-11-29-phase-6-cbba-hybrid.md`), approved by the human. The
rest were made during implementation. The algorithms are in `docs/algorithms.md` §7.

## Decision

**D1. Message model (`coordination/messaging.py`)**
- CBBA runs in synchronous rounds. In each round, every node sends `(y, z, s)` to each
  comm-graph neighbour, together with its known station stops under EA-CBBA.
- A message is lost with probability `p_loss(link) + cbba.extra_drop`. Otherwise it
  arrives `max(1, ceil(latency_per_hop_s / round_s))` rounds later. The defaults are
  0.05 s and 0.1 s, so a message arrives in the next round.
- Every live ground station is contracted into one passive `GCS` node. It runs the update
  rules but never bids, and so forwards consensus like ground infrastructure.
- Messages, drops and bytes are counted. Bytes come from an accounting model:
  16 + 20 per task + 24 per station stop.
- The simulated convergence time is `rounds × round_s`. It is reported, but the plan is
  applied at the allocation tick.

**D2. Convergence (`allocation/cbba.py`)**
- A run has converged when no node's bids, winners or bundle changed for `streak` rounds.
  `streak = D · delay · (1 + ceil(ln 1e-4 / ln p_max))`, with `D` the graph diameter: the
  PRD's "no change for D rounds", lengthened so that a quiet spell caused only by dropped
  messages is unlikely. With total loss the streak is infinite.
- If the budget runs out, a safety pass keeps each contested task with its highest bidder
  only. It is counted as `cbba_resolutions` and was 0 in every run checked.
- `CBBAResult.agreed` checks real consensus: every node holds the same winner table, and
  each raw bundle matches it. The 1,000-instance property tests assert it. The plan's
  first version asserted only that the output paths are disjoint, which is true by
  construction. A mutation that removed the outbid-release still passed it.
- **`allocation.cbba.max_rounds` defaults to 120, not 50 (§11).** For 13 UAVs and 60
  tasks, CBBA took 46–53 rounds (EA-CBBA 53, standard 50). CBBA's bound grows with
  tasks × diameter.

**D3. Scores.**
- `cbba`: `S_i(path)` is the PRD 8.3 value of the UAV's route (`RouteEvaluator`).
  Energy-infeasible candidates get no bid, and no charging stops are inserted.
- `energy_aware_cbba` adds:
  - charging-stop insertion (`RouteKit.options`);
  - bid warping (`y = min(c, y_prev)`; `allocation.cbba.bid_warping`);
  - station-reservation consensus (`allocation.cbba.reservation_consensus`).
- Reservation consensus:
  - Each stop is announced with the round its path was made, and priority goes to the
    earlier stamp, then the lower id.
  - A loser books the winners' stops (as tentative charge slots under `cbba:<id>`) and
    re-plans its route.
  - If that still conflicts or is infeasible, it releases its bundle from the first task
    after the stop.
- An agent's own bookings are taken out of the table while it is scored, as
  `materialize` does, so it never queues behind itself. To allow this, `RouteKit.book`
  was split into `stop_steps` + `book`.

**D4. Who bids.** Only *available* UAVs bid (ADR 0010 Q2: busy plans are never changed).
The group's busy UAVs are passive relay nodes, so a multi-hop chain through them keeps
the bidders connected. CBBA restarts at every allocation, and the warm start is the
switch penalty.

**D5. Planning groups (`coordination/modes.py`)**
- The **GCS group** is the UAVs with a path to any station: stations count as one GCS.
  Every other connected component is an **isolated group**.
- `centralized`: only the GCS group is planned, with `allocation.algorithm`.
- `decentralized`: every group is planned with `coordination.decentralized_algorithm`,
  and every group sees every task.
- `hybrid` (default): the GCS group uses `allocation.algorithm` and isolated groups use
  the decentralized one.
  - While a GCS group exists and some isolated group has a member inside an active
    blackout ("dark group"), a PENDING task inside a blackout is offered only to the dark
    groups, and any other PENDING task only to the GCS group.
  - A group isolated by range alone gets no PENDING tasks. With no dark group, the GCS
    group sees every task (review finding I6).
  - Implicit relays (`IREL-`) always go to the GCS group, wherever they lie. The GCS
    creates them for its own relay UAVs, and under `relay_role` no dark group holds a
    relay-capable UAV. In the first acceptance run, relays inside the blackout were offered
    only to the dark groups, and 155 of 188 expired unstarted.
  - Non-pending tasks are visible to everyone.
- **Information model (review finding I5, an assumption, not modelled).** Each group's
  snapshot is taken from the world, so an isolated group knows the live task statuses and
  station bookings, including what the GCS assigned earlier in the same tick. Task and
  booking state is assumed to reach every group (for example over a satellite or
  low-rate side channel). Only the high-rate consensus traffic follows the mesh.
  - Consequences: duplicate claims across groups are rare, so the execution guard (D7)
    and the merge are seldom exercised in runs. The decentralized and hybrid PWC results
    are optimistic for a fully cut-off group.
  - A frozen per-group view (task state as of the last GCS contact) is follow-up work.
- Groups are recomputed every tick from the live comm graph. `groups()` takes
  `(comm_graph, tasks, dark)` instead of a snapshot, because a deep-copied snapshot every
  tick is too costly.
- Each group gets its own snapshot (`WorldSnapshot.planning_group`, restricted tasks).
  `allocation.base.planning_reach` replaces `gcs_connected` in the allocators.
- Plans are dispatched to the group's members, with or without a GCS link.
- A UAV moving between the GCS and an isolated group is a mode switch and triggers a
  replan, but not in `centralized` mode, which keeps the Phase 5 behaviour.

**D6. Lost link.** The lost-link reflex (return after 30 s) applies only to UAVs outside
every group, which in practice means `centralized` mode.

**D7. Execution guard.**
- `TaskBook.start` refuses a task that another UAV has IN_PROGRESS. The refused agent
  skips that task's steps and goes on with its plan, rather than aborting the whole plan.
- `TaskBook.assign` never moves the owner of an IN_PROGRESS task.
- Refusals are counted (`duplicate_starts_blocked`).

**D8. Merge on reconnection (`coordination/merge.py`, hybrid only)**
- Only plans an isolated group dispatched are merged. A plan the GCS made, for example
  for a UAV that briefly left range, stays as it is (review I4). Safety reflexes (RTB,
  LAND, ESCAPE) are never touched (review I3).
- Each rejoining UAV keeps its current step if that is a task it has started or a charge
  in progress, and the rest is cut (`truncate`). A delivery in hand (picking up, or
  payload on board) is kept through its DROP (`keep_through`; review C2: cutting at the
  PICKUP left the task IN_PROGRESS forever). A UAV that is only travelling drops its plan
  (`abort`).
- The dropped tasks go back to PENDING, and the next central allocation re-auctions them.
- Contested tasks stay with the UAV that has them in progress (earliest start, then the
  lower id). The losers are not edited, because the execution guard stops them.

**D9. Relay planning (`coordination/relay_planner.py`)**
- PRD 10.8 as written: positions predicted from the dispatched plans
  (`relay_horizon_s` 600, `relay_sample_s` 30), the predicted comm graph with the active
  blackouts, tracks of isolated components lasting ≥ `disconnection_threshold_s`, and a
  Steiner-point search on the centroid→anchor segment (50 candidates).
- Implementation decisions:
  - **No line-of-sight check against buildings (deviation from §10.8).** The comm model
    has no line-of-sight term, so the check would reject relays the simulated radio
    accepts. The relay point must only be clear of buildings, hazards (with the planning
    buffer) and active NFZs.
  - **Shifts.** Windows are split into shifts of at most `relay_shift_s` (900 s; a 900 s
    shift 4 km from B2 leaves a RELAY UAV 245 Wh, test
    `test_shift_feasible_for_relay_uav`). This lifts ADR 0010 Q1 for implicit relays.
  - **Lead time.** The first shift opens no earlier than now plus the nearest relay
    UAV's planned flight time (the hazard-aware leg the allocator uses) plus 120 s. A
    relay that arrives after its window opens is infeasible. The first version used the
    straight line at cruise speed. In the acceptance run a 7.3 km straight line (610 s)
    was a 1,050 s leg, so every such shift failed its deadline.
  - **Known end.** A track still running at the horizon, inside a blackout with a known
    end, lasts until that end. Without this the planner made many 60–300 s relays that
    expired unserved.
  - **Cap.** Open implicit-relay positions are capped at the number of live relay UAVs,
    with de-duplication within `relay_dedup_m` (500 m) for overlapping windows.
  - Relay planning runs every `relay_period_s` (60 s), not in `decentralized` mode.
  - **Implicit relays are not mission tasks.** They are left out of PWC, the deadline
    rate, the task counts and energy per task (`TaskRecord.implicit`), and reported as
    `implicit_relays_released` / `implicit_relays_completed`. Otherwise variants with
    relay planning would be scored on a different task set (review C1).
- **`coordination.relay_role` (new, default false).** With it on, UAVs with `comm_relay`
  are planned for RELAY tasks only: their capabilities are masked in the group snapshot,
  and the energy model does not read capabilities.
  - Without it, no implicit relay was ever served. Both RELAY UAVs take surveys at t = 0,
    their plans are never changed (Q2), and they come back drained after the relay
    windows have passed.
  - The Phase 6 experiment runs hybrid with relays, with and without implicit relays
    (both with the role), so the comparison isolates relay planning. A third variant has
    neither.

**D10. Scenario and references.**
- `scenarios/comm_blackout.yaml` is the default scenario with its NE blackout replaced by
  the northern half (50 % of the area), from T+15 min for 45 min.
- `world.comm.blackouts: false` (new) ignores `COMM_BLACKOUT` events. It gives the
  no-blackout reference, and together with `gcs_range_m: 20000` the full-connectivity
  runs.

**Experiments and reporting**
- Experiment files take a top-level `overrides:` that applies to every variant.
- `phase5_acceptance.yaml` and `phase5_tuning.yaml` are pinned to `coordination: {mode:
  centralized, relay_planning: false, relay_role: false}`. Phase 5 ran before these
  features existed, and relay planning also runs in centralized mode (review I7).
- `ratios:` reports `mean(a) / mean(b)` with a paired bootstrap CI (`metrics.stats.ratio_ci`).
- Results gain `comm_connectivity` and the coordination and CBBA columns.
- `replanning_latency_s` keeps one sample per allocation round (the sum of its groups).
  The per-group-kind maxima are in `summary.timing` (`gcs_latency_max_s`,
  `decentralized_latency_max_s`), which determinism comparisons ignore.

## Consequences

- Decentralized and hybrid planning reuse the Phase 5 objective, feasibility walk,
  exact builds and validator, so CBBA plans are checked like every other plan.
- The default run is now `hybrid`. In the default scenario that changes behaviour only
  while some UAV is out of GCS reach: it is planned by EA-CBBA instead of returning on
  lost link.
- The cross-group partition uses the blackout polygons, which the GCS knows. A component
  that is isolated by range only, outside any blackout, gets no new PENDING tasks while a
  GCS group exists; it keeps its plans and charges.
- With `relay_role` on, two UAVs no longer fly surveys, which may lower PWC. The role is
  off by default.
- **Relay reward (open, not changed).** The PRD 8.3 reward is discounted from
  `release_time`. An implicit relay is released when it is planned, but it cannot start
  before its window, which opens 10–20 minutes later. Under the experiment weights a
  feasible 900 s shift therefore scores below zero: reward 0.66 against 363 Wh × 0.003 =
  1.09. It is then declined even by an idle relay UAV. Discounting from
  `max(release, window start)` would fix this, but it changes the objective for every
  time-windowed task, including the scripted REL-03 of the Phase 5 default scenario. It
  is left for a human decision.
- Open items: line-of-sight radio (it would need a comm-model change), relay handover for
  scripted relays longer than endurance (ADR 0010 Q1 still holds for them), and
  coalition tasks (`min_uavs > 1`) and survey splitting across k UAVs (§9.7 stretch, not
  in the Phase 6 task list).
