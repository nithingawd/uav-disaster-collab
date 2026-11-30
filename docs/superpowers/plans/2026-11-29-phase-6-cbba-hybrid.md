# Phase 6: CBBA, Energy-Aware CBBA, Hybrid Coordination, Relay Planning: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add decentralized task allocation (standard CBBA, then Energy-Aware CBBA with bid warping and station-reservation consensus), coordination modes (centralized / decentralized / hybrid) with plan merging on reconnection, and relay planning. Then show the PRD §14 Phase 6 acceptance criteria on a new `comm_blackout` scenario.

**Architecture:** The CBBA core is a pure, world-free module: agents, the bundle phase, the Choi et al. update table and a round loop over a simulated message layer. It takes a pluggable `Scorer`, so the 1,000-instance property tests run on cheap synthetic scorers. A `RouteAllocator` adapter scores bundles with the existing Phase 5 `RouteKit`/`RouteEvaluator`, so CBBA plans use the same objective, feasibility walk and exact builds, and pass the same validator. A coordination-policy registry splits the fleet into planning groups each allocation. The engine runs one allocator per group, merges plans when a group rejoins the GCS, and runs the relay planner, which adds implicit RELAY tasks.

**Tech Stack:** Python 3, networkx, numpy (seeded via `core/rng.py`), pydantic config, pytest + hypothesis, existing experiment runner.

**Spec:** `docs/PRD.md` §9.6, §9.7, §10.6, §10.8, §14 Phase 6, §15, §16 (E4). Read with ADR 0010 (Q1 relays, Q2 busy UAVs untouched) and ADR 0011.

## Global Constraints

- One phase at a time; Phase 7 replanning work is out of scope (the `ReplanTrigger` stand-in stays).
- All randomness via `RNGFactory.stream(name)`; new streams: `"cbba_messages"`. No `random`/`np.random` globals.
- Every algorithm is selected by config through a registry (`register_allocator`, new `register_coordination`).
- Every plan must pass `allocation/validator.py` in tests.
- Type hints everywhere; `mypy --strict` clean for `core/ energy/ allocation/ routing/` (and the whole package must stay clean under `uv run mypy src/uavsim`).
- Worker pools ≤ 8 processes (`processes: 8` in experiment configs).
- Repo layout per PRD §12: `allocation/cbba.py`, `allocation/ea_cbba.py`, `coordination/{modes,messaging,relay_planner,merge}.py`, `scenarios/comm_blackout.yaml`.
- No commits by the agent. At each checkpoint, report; the user commits. Never add Claude attribution.
- No frontend or figure work in this phase (validation output is tables only).

## Decisions taken in this plan (recorded as ADR 0013 in Task 10)

These are ambiguities in the PRD, resolved with the simplest option consistent with it:

- **D1 Message model.** CBBA runs in synchronous rounds. In each round, every node sends its `(y, z, s)` (plus reservations, for EA-CBBA) to each comm-graph neighbour. A message on edge e is dropped with probability `p_loss(e) + cbba.extra_drop`. Otherwise it arrives `max(1, ceil(latency_per_hop_s / round_s))` rounds later. Messages and bytes (`message_bytes(n_tasks)`) are counted. All live, non-dark stations are contracted into one passive **GCS node**: it applies the update rules but never bids, which is how ground infrastructure forwards consensus traffic. The simulated convergence time (`rounds × round_s`) is reported, but the plan is applied at the allocation tick and does not wait for it.
- **D2 Convergence.** A run has converged when no node's `(y, z)` or bundle changed for `D` consecutive rounds, with `D` the diameter of the group's graph. The budget is `cbba.max_rounds`. If the budget runs out unconverged, an in-group safety pass keeps each task only with its highest bidder (ties go to the lower id) and counts `cap_resolutions`. That way a plan never double-assigns, even without convergence.
- **D3 Scores.** For standard CBBA, `S_i(path)` = `RouteEvaluator` value (the PRD 8.3 terms for agent i). An energy-infeasible candidate gets no bid, and charging stops are never inserted. EA-CBBA adds charging-stop insertion (`RouteKit.options`), bid warping (`y = min(c, y_prev)` along the bundle) and station-reservation consensus.
- **D4 Who bids.** Only *available* UAVs bid, the same rule as Phase 5 (ADR 0010 Q2: busy UAVs keep their plans). CBBA restarts from scratch at every allocation call. The warm start is the existing switch penalty.
- **D5 Planning groups.** The registered coordination policies are:
  - `centralized`: one group, the GCS-connected UAVs, planned with `allocation.algorithm`.
  - `decentralized`: every connected component (the GCS node counts as a relay) is planned with `coordination.decentralized_algorithm`.
  - `hybrid` (default): the GCS component uses `allocation.algorithm`, and every other component uses `coordination.decentralized_algorithm` (default `energy_aware_cbba`).
  - **Task partition during a split (hybrid):** a PENDING task inside an active blackout region is offered only to non-GCS groups. Every other PENDING task is offered only to the GCS group. Tasks already in a UAV's plan stay with it. In `decentralized` mode, every group sees every task, and cross-group duplicates are stopped at execution (D7).
- **D6 Lost link.** The lost-link reflex (return after 30 s) applies only to UAVs outside every planning group, which in practice means `centralized` mode. Under hybrid and decentralized, a disconnected UAV keeps executing its group's plan.
- **D7 Execution guard.** `TaskBook.start` refuses a task that another live UAV already has `IN_PROGRESS`. The refused agent aborts that step (`reason="duplicate"`), and the refusal is counted in `duplicate_starts_blocked`.
- **D8 Merge on reconnection.** When UAVs from a non-GCS group rejoin the GCS group, each one keeps its current step if it is a task step already started (IN_PROGRESS) or a charge in progress. Its remaining steps are truncated, which releases their tasks to PENDING. If two UAVs still claim the same task, the IN_PROGRESS one keeps it, otherwise the one with the earliest planned start (ties go to the lower id). The central allocator then re-auctions on the next tick.
- **D9 Relays.**
  - Positions are predicted from dispatched plans every `relay_sample_s` over `relay_horizon_s`, with the blackouts active at each sample time.
  - A component predicted to be disconnected for ≥ `disconnection_threshold_s` consecutively gets a relay point p*. p* is taken on the segment from the component's centroid to the nearest anchor: a live, non-dark station or a predicted-connected UAV. It minimises `max(d(p, centroid), d(p, anchor))`, subject to these link ranges (all four must hold):
    - p* within `min(relay_range, member_range)` of the nearest member;
    - p* within `gcs_range_m` of an anchor station, or within `min(relay_range, anchor_range)` of an anchor UAV;
    - p* outside blackouts when anchoring to a station;
    - p* not inside an NFZ or hazard, with line of sight at `relay_altitude_m` checked against building heights.
  - The relay is an implicit RELAY task `IREL-NNN` with priority `relay_priority`. Its window is the predicted interval, split into shifts of at most `relay_shift_s`, which works around ADR 0010 Q1 for implicit relays.
  - New relays are de-duplicated against existing implicit relays within `relay_dedup_m` whose windows overlap. Relay planning runs at most every `relay_period_s`, only if a `comm_relay` UAV is alive.
- **D10 Scenario + reference.**
  - `scenarios/comm_blackout.yaml` is the default scenario with its NE blackout replaced by a **50 % area** blackout: the north half, `[[0,5000],[10000,5000],[10000,10000],[0,10000]]`, from t = 900 s for 2,700 s.
  - The no-blackout reference uses the same file with the new switch `world.comm.blackouts: false`.
  - Full connectivity means `blackouts: false` plus `gcs_range_m: 20000`, so every UAV links to the GCS and the fleet is one component.

## Review Focus

1. **Every message is dropped, or a group has one UAV.** CBBA must still return a conflict-free plan: a single UAV converges in 1 round, and total loss hits the round cap and goes to the D2 safety pass. Test in Task 3.
2. **A blackout covers every station.** Hybrid has no GCS group, so every UAV is planned by CBBA and none returns because of lost link. Test in Task 6.
3. **Two groups claim the same task during a split, then reconnect.** The task is never executed by two UAVs at once, and after the merge only one keeps it. Tests in Tasks 6 and 7.
4. **No valid relay point** (inside a building or NFZ, out of range, or no RELAY UAV alive). No task is created, and nothing crashes. Test in Task 8.
5. **A task expires or is cancelled while it sits in a disconnected group's plan.** The existing `_drop_task_work` still applies, and the task is not resurrected by a merge. Test in Task 7.

---

### Task 1: Config, snapshot planning group, reach helper

**Files:**
- Modify: `src/uavsim/core/config.py` (`CbbaConfig`, `CoordinationConfig`, `CommConfig`)
- Modify: `src/uavsim/world/world.py` (`WorldSnapshot.planning_group`, `snapshot(...)` arg; ignore `COMM_BLACKOUT` when `blackouts` is false)
- Modify: `src/uavsim/allocation/base.py` (`planning_reach`), `greedy.py:80`, `insertion.py:468`
- Modify: `configs/default.yaml` (new keys with defaults, documented)
- Test: `tests/unit/core/test_config.py`, `tests/unit/allocation/test_planning_reach.py`, `tests/unit/world/test_world.py`

**Interfaces (produces):**
- `CbbaConfig`: `max_bundle=5`, `max_rounds=50`, `round_s=0.1`, `latency_per_hop_s=0.05`, `extra_drop=0.0` (0..1), `bid_warping=True`, `reservation_consensus=True`.
- `CoordinationConfig` additions: `decentralized_algorithm: str = "energy_aware_cbba"`, `relay_horizon_s=600`, `relay_sample_s=30`, `relay_shift_s=900`, `relay_priority=4` (1..5), `relay_period_s=60`, `relay_altitude_m=120`, `relay_dedup_m=500`.
- `CommConfig.blackouts: bool = True`.
- `WorldSnapshot.planning_group: frozenset[str] | None = None`. `World.snapshot(progress, planning_group=None, task_ids=None)` also restricts `tasks` to `task_ids` when given.
- `planning_reach(snapshot) -> frozenset[str]`: returns `planning_group` if set, else `gcs_connected(snapshot)`. It replaces the two `gcs_connected` call sites.

- [ ] Step 1: Tests:
  - `test_cbba_and_coordination_defaults` asserts the values above.
  - `test_planning_reach_uses_group_when_set`: a snapshot with no station links but `planning_group={"U1"}` gives `{"U1"}`, and `None` falls back to `gcs_connected`.
  - `test_blackouts_disabled_ignores_event`: after a `COMM_BLACKOUT` event, the comm graph still has the UAV-station edge.
- [ ] Step 2: `uv run pytest tests/unit/core/test_config.py tests/unit/allocation/test_planning_reach.py tests/unit/world/test_world.py -q`: new tests FAIL.
- [ ] Step 3: Implement.
- [ ] Step 4: Same command: PASS. Then `uv run pytest -q -m "not slow"`: no regressions (behaviour is unchanged when `planning_group` is None).

### Task 2: Message layer (`coordination/messaging.py`)

**Files:** Create `src/uavsim/coordination/messaging.py`; Test `tests/unit/coordination/test_messaging.py`

**Interfaces (produces):**
- `GCS_NODE = "GCS"`.
- `consensus_graph(comm_graph: nx.Graph[str], members: Iterable[str]) -> nx.Graph[str]` contracts station nodes into `GCS_NODE`, keeps `p_loss` (for parallel edges it keeps the minimum) and drops nodes outside `members ∪ {GCS}`.
- `@dataclass(frozen=True) Message(src: str, dst: str, sent_round: int, deliver_round: int, payload: object, size_bytes: int)`.
- `class MessageBus(graph, cfg: CbbaConfig, rng: np.random.Generator)` with:
  - `send(src, dst, payload, size_bytes, round_) -> None`;
  - `deliver(round_) -> list[Message]` (sorted by `(dst, src, sent_round)`);
  - counters `sent`, `dropped`, `delivered`, `bytes`.
- `message_bytes(n_tasks: int, n_reservations: int = 0) -> int` = `16 + n_tasks * 20 + n_reservations * 24`. This is an accounting model: each task entry is a float64 bid, an int32 agent id and a float64 timestamp.

- [ ] Step 1: Tests:
  - `test_stations_contract_to_gcs`: two UAVs linked only via different stations become neighbours through `GCS`.
  - `test_drop_rate_matches_p_loss`: with p_loss 0.3 on one edge over 10,000 sends, the drop fraction is within 0.3 ± 0.02.
  - `test_latency_delays_delivery`: with `latency_per_hop_s=0.25` and `round_s=0.1`, a message sent in round 0 arrives in round 3.
  - `test_same_seed_same_drops`.
- [ ] Step 2: Run, FAIL. Step 3: Implement. Step 4: Run, PASS.

### Task 3: Standard CBBA core (`allocation/cbba.py`, part 1: pure algorithm)

**Files:** Create `src/uavsim/allocation/cbba.py`; Tests `tests/unit/allocation/test_cbba_rules.py`, `tests/property/test_cbba_conflict_free_property.py`

**Interfaces:**
- Consumes: `MessageBus`, `consensus_graph`, `GCS_NODE` (Task 2).
- Produces:
  - `class Scorer(Protocol)`: `def best_insertion(self, agent: str, path: Sequence[str], task: str) -> tuple[float, int] | None` returns the marginal score `c_ij` and the position, or `None` if infeasible.
  - `@dataclass CBBAAgent(id: str, bids: bool = True)`, with fields `bundle: list[str]`, `path: list[str]`, `y: dict[str, float]`, `z: dict[str, str | None]`, `s: dict[str, int]` (last-info round per node).
  - `def build_bundle(agent: CBBAAgent, tasks: Sequence[str], scorer: Scorer, max_bundle: int, warp: bool) -> bool` (True if the bundle changed).
  - `def update(receiver: CBBAAgent, sender_id: str, y_k, z_k, s_k, round_: int) -> set[str]` returns the tasks whose winner changed. It applies the full Choi, Brunet & How (2009) Table 1: update / reset / leave, for each of the sender's beliefs (k, i, m ∉ {i, k}, none) crossed with each of the receiver's beliefs.
  - `def release_outbid(agent: CBBAAgent, changed: set[str]) -> None`: if outbid on `bundle[n]`, it drops `bundle[n:]`, resets `y`/`z` for the tasks after n, and removes them from `path`.
  - `@dataclass(frozen=True) CBBAResult(assignment: dict[str, list[str]], rounds: int, converged: bool, messages: int, dropped: int, bytes: int, cap_resolutions: int, sim_time_s: float)`; `assignment` maps agent → path order.
  - `def run_cbba(agents: Sequence[str], tasks: Sequence[str], scorer: Scorer, graph: nx.Graph[str], cfg: CbbaConfig, rng: np.random.Generator, warp: bool = False, hooks: ConsensusHooks | None = None) -> CBBAResult`. Nodes in `graph` not in `agents` (the GCS node) are passive. Agents are visited in id order. Ties in `c_ij` are broken by the smaller task id; ties in the update rules (equal bids) by the lower agent id.
  - `class ConsensusHooks(Protocol)` (empty default, used by Task 5): `payload(agent) -> object`, `on_receive(agent, sender, payload, round_) -> bool` (True means the agent's path must be rescored), `size(agent) -> int`.

- [ ] Step 1: Unit tests in `test_cbba_rules.py`:
  - one test per Table 1 row group, named `test_update_sender_thinks_k_receiver_thinks_i`, `..._receiver_thinks_k`, `..._receiver_thinks_m_newer`, `..._receiver_thinks_m_older`, `..._receiver_thinks_none`, and the same for a sender that thinks i / m / none. Each asserts the resulting `(y_ij, z_ij)`.
  - `test_outbid_releases_tail`: bundle `[a, b, c]`, outbid on b → bundle `[a]`, y/z reset for c.
  - `test_single_agent_converges_in_one_round` (diameter 0).
  - `test_all_messages_dropped_hits_cap_and_is_conflict_free` (`extra_drop=1.0`, `cap_resolutions ≥ 0`, no task in two paths).
  - `test_two_agents_known_optimum`: a 2-agent, 2-task instance with an obvious split.
- [ ] Step 2: Property test `test_cbba_conflict_free_property` (PRD §15 key invariant 4).
  - 1,000 seeded instances via `hypothesis` (`max_examples=1000`, `derandomize=True`): 2–8 agents, 1–20 tasks, a random **connected** graph (a spanning tree plus extra edges), p_loss ∈ [0, 0.3].
  - Synthetic DMG scorer: time-discounted reward along the 2D path, `λ^(arrival)` with λ ∈ (0, 1). This scorer is DMG.
  - `max_rounds` is set large enough (200) that a run is expected to converge.
  - Assert: `converged`; no task in two agents' paths; every path ≤ `max_bundle`; `rounds ≥ 1`; `messages > 0` when there are ≥ 2 agents.
- [ ] Step 3: Run both test files, FAIL. Step 4: Implement. Step 5: Run, PASS. The property test must finish in under 60 s; otherwise mark it `slow` and note that in the progress file.

### Task 4: CBBA allocator adapter (registered `cbba`)

**Files:** Modify `src/uavsim/allocation/cbba.py` (part 2); Modify `src/uavsim/allocation/__init__.py`; Modify `tests/integration/test_allocators_validator.py`; Test `tests/unit/allocation/test_cbba_allocator.py`

**Interfaces:**
- Consumes: `RouteAllocator`, `RouteKit`, `RouteState`, `RoundResult` (`allocation/insertion.py`), `run_cbba` (Task 3), `consensus_graph` (Task 2), `planning_reach` (Task 1).
- Produces:
  - `class RouteScorer(Scorer)` wraps a `RouteKit` and the current `RouteState` per agent. `best_insertion` uses `kit.eval.insert` over all positions, feasible only, and no charging stops when `charging=False`. It caches by `(agent, path tuple, task)`. It returns `delta(new, base)` and the position, and `None` if the gain is ≤ 0, the UAV is not capable, or `n_tasks ≥ min(max_bundle, max_route_tasks)`.
  - `class CBBAAllocator(RouteAllocator)` with `name = "cbba"`; `build_routes` runs `run_cbba` over the available UAVs on `consensus_graph(snapshot.comm_graph, routes)`. Its RNG is `RNGFactory(cfg.sim.seed).stream(f"cbba_messages:{snapshot.t:.0f}")`, so each round is deterministic and independent. It returns `RoundResult(routes, meta)` with `meta = {"cbba_rounds", "cbba_converged", "cbba_messages", "cbba_dropped", "cbba_bytes", "cbba_cap_resolutions", "cbba_sim_time_s"}`.
  - A class attribute `charging: bool = False` and `warp: bool = False` lets Task 5 subclass.

- [ ] Step 1: Tests:
  - `test_cbba_plan_is_valid_on_small_instance` (validate_plan returns []).
  - `test_cbba_meta_has_rounds_and_messages`.
  - `test_cbba_never_assigns_incapable_uav`.
  - Add `"cbba"` to the allocator list of `test_plans_pass_the_validator_on_50_instances`.
- [ ] Step 2: Run, FAIL. Step 3: Implement and register. Step 4: Run, PASS.
- [ ] **Checkpoint A:** report standard CBBA done (test names plus output). The user may commit.

### Task 5: Energy-Aware CBBA (`allocation/ea_cbba.py`, registered `energy_aware_cbba`)

**Files:** Create `src/uavsim/allocation/ea_cbba.py`; Modify `allocation/__init__.py`, `tests/integration/test_allocators_validator.py`; Tests `tests/unit/allocation/test_ea_cbba.py`, add a case to `tests/property/test_cbba_conflict_free_property.py`

**Interfaces:**
- Consumes: `CBBAAllocator`, `RouteScorer`, `ConsensusHooks`, `RouteKit.options`/`charging`/`book` (Phase 5).
- Produces:
  - `class EnergyAwareCBBA(CBBAAllocator)` with `name = "energy_aware_cbba"`, `charging = True`, and `warp = cfg.allocation.cbba.bid_warping`.
  - `@dataclass(frozen=True) Reservation(station_id: str, start_t: float, end_t: float, agent: str, stamp: int)`.
  - `class ReservationConsensus(ConsensusHooks)`. Each agent holds `known: dict[str, tuple[Reservation, ...]]`, keyed by agent and newest stamp. When received reservations would push a station over its `slots` during an interval, the conflict is resolved by `(stamp, agent id)`: the lower stamp wins, then the lower id. The loser's path is rescored against a station copy with the winners booked (`kit.book`), which re-inserts its charging stop. If the path is then infeasible, the agent drops its bundle from the first infeasible item on (the same tail release as being outbid).
  - Bid warping inside `build_bundle(warp=True)`: `y[b_k] = min(c, y[b_{k-1}])`.

- [ ] Step 1: Tests:
  - `test_warped_bids_non_increasing_along_bundle`.
  - `test_reservation_conflict_lower_id_wins_on_equal_stamp` (2 agents, 1-slot station, overlapping stops: the loser's stop moves later or to another station).
  - `test_ea_cbba_inserts_charging_stop_when_needed`: a low-SoC UAV and a far task. Standard `cbba` leaves the task unassigned. `energy_aware_cbba` assigns it with a CHARGE/SWAP step first, and the plan validates.
  - Property: `test_warped_cbba_conflict_free_property` runs 1,000 instances with a **non-DMG** synthetic scorer (an energy-like penalty that makes later tasks score higher) and `warp=True`. Assert: converged and conflict-free.
  - Add `"energy_aware_cbba"` to the 50-instance validator test.
- [ ] Step 2: Run, FAIL. Step 3: Implement. Step 4: Run, PASS.
- [ ] **Checkpoint B:** report. The user may commit.

### Task 6: Coordination modes and engine integration (`coordination/modes.py`)

**Files:** Create `src/uavsim/coordination/modes.py`; Modify `src/uavsim/sim/engine.py` (`_allocate`, `tick` lost-link call, `TaskBook.start`, `summary`), `src/uavsim/agents/reflexes.py` (none, or `lost_link` gating by caller), `src/uavsim/metrics/recorder.py` if needed; Tests `tests/unit/coordination/test_modes.py`, `tests/integration/test_coordination_modes.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) PlanningGroup(uav_ids: frozenset[str], algorithm: str, gcs: bool, task_ids: frozenset[str] | None)`; `task_ids=None` means every PENDING task.
  - `class CoordinationPolicy(ABC)`: `name: str`; `groups(snapshot: WorldSnapshot, blackout_contains: Callable[[Vec3], bool]) -> list[PlanningGroup]`. Groups are sorted with the GCS group first, then by smallest member id.
  - `register_coordination(name, factory)`, `make_coordination(name, cfg) -> CoordinationPolicy`. Implementations: `centralized`, `decentralized`, `hybrid` (D5).
  - Engine, `_allocate(t, connected)`:
    - for each group, it builds `world.snapshot(progress, planning_group=g.uav_ids, task_ids=…)` and calls the group's allocator. Allocators are built lazily once per algorithm name.
    - it validates each group's changed plans separately;
    - it dispatches to the group's members, whether or not they have a GCS link.
    - Plan records gain `"group"` and `"mode"`.
  - `lost_link` is called only for UAVs in no group (D6).
  - `TaskBook.start` returns `bool`, `False` when another live UAV has the task IN_PROGRESS (D7). The agent then aborts with `"duplicate"` and the refusal is counted.
  - `summary()` adds:
    - `coordination`: `{mode, decentralized_allocations, mode_switches, duplicate_starts_blocked}`;
    - `cbba`: `{rounds_mean, rounds_max, messages, dropped, converged_frac, cap_resolutions}`, aggregated from plan meta.
  - The replan trigger is marked dirty when the group membership set changes (mode switch).

- [ ] Step 1: Unit tests in `test_modes.py`, on hand-built snapshots:
  - `test_centralized_single_gcs_group`.
  - `test_hybrid_splits_gcs_and_isolated_components`.
  - `test_hybrid_task_partition_by_blackout`.
  - `test_decentralized_every_component_gets_cbba`.
  - `test_all_stations_dark_hybrid_has_no_gcs_group` (Review Focus 2).
- [ ] Step 2: Integration tests in `test_coordination_modes.py`: short runs of 900 s on the comm_blackout scenario (Task 9 creates it; until then use a fixture with a blackout at t = 60).
  - `test_hybrid_disconnected_uavs_keep_working`: there is no `LOST_LINK` event for UAVs in a CBBA group, and at least one task is completed by a UAV while it was disconnected.
  - `test_centralized_disconnected_uavs_return`: the lost-link event fires.
  - `test_no_task_executed_by_two_uavs_at_once`: from the tick log, no task id is `current_task_id` of two UAVs while both are in TASK mode at the same tick.
  - `test_all_group_plans_pass_validator` (`validate_plans=True`, `invalid_plans == 0`).
- [ ] Step 3: Run, FAIL. Step 4: Implement. Step 5: Run, PASS. Then `uv run pytest -q -m "not slow"`: centralized-default runs are unchanged (`test_determinism` still passes; the default mode becomes `hybrid`, so check `tests/integration/test_default_scenario.py` still passes).

### Task 7: Plan merge on reconnection (`coordination/merge.py`)

**Files:** Create `src/uavsim/coordination/merge.py`; Modify `src/uavsim/agents/uav_agent.py` (`truncate_after_current`), `src/uavsim/sim/engine.py`; Tests `tests/unit/coordination/test_merge.py`, `tests/unit/agents/test_uav_agent.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) AgentView(uav_id: str, plan: UAVPlan | None, step_idx: int, in_progress_task: str | None, charging: bool)`.
  - `@dataclass(frozen=True) MergeDecision(truncate: frozenset[str], release: Mapping[str, frozenset[str]])`. `truncate` lists the UAVs to cut after their current step; `release` maps a UAV to the task ids it gives up.
  - `def merge_plans(rejoining: Sequence[AgentView], gcs: Sequence[AgentView]) -> MergeDecision` (D8 rules; deterministic).
  - `UAVAgent.truncate_after_current(t: float, reason: str) -> None` keeps `plan.steps[:step_idx+1]` and releases the tasks of the dropped steps via `ctx.tasks.release`.
  - The engine tracks `previous group of each UAV`. When a UAV moves from a non-GCS group into the GCS group, it calls `merge_plans` and applies it, then sets `trigger.dirty`. Events: `PLAN_MERGE {uav, released}`.

- [ ] Step 1: Tests:
  - `test_merge_keeps_in_progress_and_truncates_rest`.
  - `test_merge_duplicate_claim_in_progress_wins`.
  - `test_merge_duplicate_claim_earliest_start_then_lower_id`.
  - `test_truncate_after_current_releases_future_tasks`.
  - `test_expired_task_not_resurrected_by_merge` (Review Focus 5: the released task stays EXPIRED).
- [ ] Step 2: Run, FAIL. Step 3: Implement. Step 4: Run, PASS.

### Task 8: Relay planner (`coordination/relay_planner.py`)

**Files:** Create `src/uavsim/coordination/relay_planner.py`; Modify `src/uavsim/sim/engine.py` (call it before group allocation), `src/uavsim/world/comm.py` (only if a pure `build_graph` helper at given positions is needed: reuse `build_graph` with `UAVState` copies); Tests `tests/unit/coordination/test_relay_planner.py`, `tests/integration/test_relay_planning.py`

**Interfaces:**
- Consumes: `CommModel.build_graph`, `UAVPlan` step ETAs and waypoints, `MapLayer` heights for line of sight, `HazardManager.is_blocked`, NFZ prisms.
- Produces:
  - `def predict_positions(plans: Mapping[str, UAVPlan], uavs: Mapping[str, UAVState], t: float, horizon_s: float, sample_s: float) -> list[tuple[float, dict[str, Vec3]]]`, linear interpolation along waypoints between `eta_start` and `eta_end`, where the last position is held.
  - `@dataclass(frozen=True) RelayNeed(members: frozenset[str], t_start: float, t_end: float, centroid: Vec3, anchor: Vec3, anchor_kind: Literal["station","uav"])`.
  - `def disconnections(samples, comm: CommModel, stations, specs, threshold_s) -> list[RelayNeed]`.
  - `def relay_point(need: RelayNeed, relay_spec: UAVSpec, member_specs, cfg, los: Callable[[Vec3, Vec3], bool], blocked: Callable[[Vec3], bool], dark: Callable[[Vec3, float], bool]) -> Vec3 | None` samples 50 points on the centroid→anchor segment and applies the D9 constraints.
  - `def plan_relays(snapshot, plans, world_ctx, cfg, existing: Sequence[Task], next_id: int) -> list[Task]` returns RELAY tasks (`time_window`, `required_caps={COMM_RELAY}`, `priority=relay_priority`, split into shifts, de-duplicated, sorted by descending component priority sum).
  - Engine: when `coordination.relay_planning` is on, the mode is not `decentralized`, and at least `relay_period_s` has passed since the last run, it adds the tasks with `world.add_task`, emits `RELAY_PLANNED`, and counts `implicit_relays` in `summary()["coordination"]`.

- [ ] Step 1: Unit tests:
  - `test_predict_positions_interpolates_plan`.
  - `test_disconnection_shorter_than_threshold_ignored`.
  - `test_relay_point_bridges_component_and_station`: the returned p* is within range of both, and outside the blackout.
  - `test_no_relay_point_when_unreachable_or_blocked` (Review Focus 4).
  - `test_long_window_split_into_shifts`: a 2,000 s window with `relay_shift_s=900` gives 3 tasks covering the window with no gaps.
  - `test_dedup_overlapping_relay`.
  - `test_shift_feasible_for_relay_uav`: a full-SoC RELAY UAV from B2 passes the energy check for a 900 s shift at a point 4 km away. If it fails, lower the `relay_shift_s` default and record that in the ADR.
- [ ] Step 2: Integration test `test_relay_planning_creates_tasks_in_blackout` (a 1,200 s run on comm_blackout: at least 1 `IREL-` task created and at least 1 assigned).
- [ ] Step 3: Run, FAIL. Step 4: Implement. Step 5: Run, PASS.
- [ ] **Checkpoint C:** report. The user may commit.

### Task 9: Scenario, experiment configs, ratio reporting, latency benchmark

**Files:**
- Create `scenarios/comm_blackout.yaml` (D10).
- Create `configs/experiments/phase6_comm_blackout.yaml` and `configs/experiments/phase6_full_connectivity.yaml`.
- Modify `src/uavsim/experiments/runner.py`: optional `ratios: {name: [numerator_variant, denominator_variant, metric]}`, giving the mean ratio of means with a 95 % bootstrap CI over seeds. Reuse `metrics/stats.py`.
- Modify `tests/benchmarks/test_allocation_benchmarks.py`, `tests/unit/scenario/test_scenario_loader.py`, `tests/integration/test_no_battery_depletion.py`.

**Experiment definitions:**
- Both use seeds 1–30 and `processes: 8`.
- Both use the EAI weights of `phase5_acceptance.yaml` (`max_route_tasks: 1`, `priority_weight_base: 1.25`, `alpha_energy: 0.003`, `gamma_late: 0.0`, `discount_half_life_s: 600`, `energy.policy: queue_aware`) for every variant, so CBBA and EAI use the same objective.
- `phase6_comm_blackout`:
  - base `scenario: scenarios/comm_blackout.yaml`;
  - variants:
    - `central_noblackout`: `mode: centralized`, `world.comm.blackouts: false`;
    - `central_blackout`: `mode: centralized`;
    - `decentralized_blackout`: `mode: decentralized`;
    - `hybrid_blackout`: `mode: hybrid`, `relay_planning: true`;
    - `hybrid_blackout_norelay`: `mode: hybrid`, `relay_planning: false`.
  - `baseline: hybrid_blackout_norelay`;
  - metrics: `{comm_connectivity: higher, pwc: higher, battery_depletion_events: lower}`;
  - ratios: `hybrid_vs_central: [hybrid_blackout, central_noblackout, pwc]`.
- `phase6_full_connectivity`:
  - overrides: `world.comm: {blackouts: false, gcs_range_m: 20000}`;
  - variants:
    - `eai_central`: `allocation.algorithm: energy_aware_insertion`, `mode: centralized`;
    - `ea_cbba_decentralized`: `allocation.algorithm: energy_aware_cbba`, `mode: decentralized`;
    - `cbba_decentralized`: standard CBBA, reported for E1/E7 context;
  - ratios: `ea_cbba_vs_eai: [ea_cbba_decentralized, eai_central, pwc]`.

- [ ] Step 1: Tests:
  - `test_comm_blackout_scenario_loads` (one COMM_BLACKOUT covering 50 % of the area).
  - `test_experiment_ratio_report` (runner unit test on a fake results table).
  - `test_cbba_latency_13_uavs_60_tasks`: `energy_aware_cbba` allocate wall time ≤ 5 s (PRD 4.3 decentralized KPI).
  - Extend `test_no_battery_depletion_default_scenario` to `energy_aware_cbba` and to hybrid on comm_blackout (5 seeds, `slow`).
- [ ] Step 2: Run, FAIL. Step 3: Implement. Step 4: Run, PASS.

### Task 10: Run acceptance, document, Definition of Done

**Files:** Create `docs/decisions/0013-phase6-cbba-and-coordination.md` (D1–D10 plus whatever changed during implementation), `docs/progress/phase-6.md`; Modify `docs/algorithms.md` (new §7: CBBA, EA-CBBA, modes, merge, relays); outputs to `reports/phase6/{comm_blackout,full_connectivity}/`.

- [ ] Step 1: `uv run uavsim experiment --config configs/experiments/phase6_full_connectivity.yaml` and `… phase6_comm_blackout.yaml`. These are about 90 and 150 runs at about 140 s each on 8 workers, roughly 25 + 45 min, so run them in the background.
- [ ] Step 2: Evaluate against the gate:

  | Criterion | Pass condition | Evidence |
  |---|---|---|
  | No double assignment after convergence, 1,000 instances | Both property tests pass | `test_cbba_conflict_free_property`, `test_warped_cbba_conflict_free_property` |
  | Full connectivity: EA-CBBA ≥ 90 % of EAI PWC | `ea_cbba_vs_eai` mean ratio ≥ 0.90 | `reports/phase6/full_connectivity/report.md` |
  | comm_blackout: hybrid ≥ 80 % of no-blackout centralized PWC, 0 depletions | `hybrid_vs_central` ≥ 0.80; `battery_depletion_events` = 0 in all hybrid runs | `reports/phase6/comm_blackout/report.md` |
  | Relay planning increases connectivity | `comm_connectivity` hybrid > hybrid_norelay, paired Wilcoxon (Holm) p < 0.05 | same report |

  Report the convergence rounds, message counts and decentralized latency alongside the gate. If a criterion fails, stop and report the numbers with a diagnosis, and propose options. Do not tune on the acceptance seeds (use seeds 101–110, ≥ 10 per Phase 5 open issue 4), and do not change a criterion without an ADR and the user's decision (as with ADR 0011).
- [ ] Step 3: Definition of Done:
  - `uv run pytest -q` (including slow);
  - `uv run ruff check . && uv run ruff format --check .`;
  - `uv run mypy src/uavsim`.
  - All must be green. The frontend is unchanged, so no frontend checks.
- [ ] Step 4: Write ADR 0013, `docs/algorithms.md` §7 and `docs/progress/phase-6.md` (what was built, test results, deviations, open issues). Give the user a commit message; the user commits and pushes.
