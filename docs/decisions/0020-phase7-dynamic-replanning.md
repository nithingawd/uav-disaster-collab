# 0020: Phase 7 dynamic replanning: triggers, scope, stability and route repair

- Status: accepted
- Date: 2026-12-01
- PRD sections: §9.8 (replanning manager), §10.9 (replanning decision), §14 Phase 7, §4.3
  (latency KPI)
- Supersedes: ADR 0009 `ReplanTrigger` stand-in; lifts ADR 0010 Q2 ("routes of busy UAVs
  are never changed")

## Context

Until Phase 6 the engine replanned only idle UAVs, whenever "something changed" or every
`batch_interval_s`. PRD 9.8 asks for event-specific triggers, local repair escalated to a
full replan, anti-churn rules, an anytime budget, and D* Lite route repair. The PRD leaves
several details open.

## Decision

**Package `replanning/`:**
- `triggers.py`: `Signals` collected per tick and `should_replan` in the PRD 10.9 order:
  `FULL_OR_LOCAL` > `LOCAL_INSERT` > `LOCAL_REPAIR` > `BATCH` > `MODE_SWITCH`.
- `stability.py`: frozen work, minimum dwell, churn.
- `manager.py`: scope, escalation and metrics.

**Choices the PRD leaves open:**

1. **Critical events.**
   - `UAV_FAILURE`, station offline, online or move (including a station a hazard
     covers), and a fire `HAZARD_ADD` or `HAZARD_UPDATE` whose buffered footprint
     crosses a remaining planned path.
   - The path check uses `HazardCheck` (fires and active no-fly zones). Floods are
     ground hazards and do not block flight.
   - `HAZARD_REMOVE` and `WIND_CHANGE` are not critical. The wind is caught by the SoC
     deviation trigger, and the grid refresh repairs routes.
2. **Urgent tasks:** new, or raised to, priority ≥ `urgent_priority` (4). That covers
   scripted arrivals, sensor-spawned `CONFIRM` and implicit relays.
3. **Batch:** lower-priority arrivals are inserted every `batch_interval_s` (30 s) by a
   `BATCH` round, a local insert of the tasks batched since the last batch.
4. **Deviation (PRD 9.8):** checked when a step ends.
   - SoC off the plan by more than `soc_deviation_threshold` (10 %) of capacity.
   - A task finished more than `eta_deviation_s` (120 s, new) early or late.
5. **Extension `AVAILABLE`:** a UAV that becomes idle, or whose plan a safety rule
   aborted, triggers a round over the available UAVs at once. This is the Phase 4–6
   behaviour; batching it would leave UAVs idle.
6. **Scope (local repair).** A round plans the available UAVs plus a set of busy UAVs
   whose remaining work is released to the allocator:
   - `FULL_OR_LOCAL`: the UAVs the event touches, plus the `local_insert_uavs` (3)
     nearest capable UAVs of each task at stake (for example a failed UAV's tasks).
   - `LOCAL_INSERT`, `BATCH`: the nearest capable UAVs of the new tasks.
   - `LOCAL_REPAIR`: the deviating UAVs.
   - In the snapshot, a busy UAV's unstarted tasks are `PENDING` and the UAV is in
     `replan_busy`, so `available_uavs` includes it.
7. **Escalation.**
   - "Objective degradation > 10 %" is measured on the tasks at stake: the event's
     tasks plus all tasks the local scope held.
   - If more than `escalation_threshold` (10 %) of their priority weight is open and
     unassigned after the local round, a full round follows in the same tick.
   - The full round covers every non-frozen busy UAV past its dwell.
   - Latency is measured over the whole cycle (local plus full).
8. **Stability.**
   - **Frozen:** a task `IN_PROGRESS`, a payload on board, charging or queueing (unless
     it is the plan's last step), or a reflex plan.
   - **Minimum dwell:** `min_dwell_s` (20 s) after the last dispatch. Idle UAVs are exempt.
   - **Switching penalty:** the existing objective term. The executing plans are the
     previous plan.
   - **Kept plans:** a busy UAV given back exactly its current task sequence keeps its
     plan, with no exact rebuild and no re-dispatch.
   - **Stale plans:** a busy UAV that the allocator left without a plan, but whose tasks
     went to others, has its plan aborted.
9. **Churn per cycle.** The share of tasks assigned before the cycle (to a live UAV)
   whose UAV differs afterwards, or that lost their UAV. The KPI is the mean over cycles
   with at least one assigned task.
10. **Anytime.** Allocators bound their own search (`alns.improve_budget_ms`,
    `milp.time_limit_s`). Background improvement between ticks is not implemented
    (deviation).
11. **Route repair (Phase 7 task 2).**
    - `Navigator.repair` keeps a per-UAV search of `routing.repair_planner` (`dstar_lite`),
      up to `routing.repair_searches` (1, LRU; see the memory note below).
    - D* Lite repairs its search tree when only the hazards changed. It falls back to the
      normal planner.
    - The engine's route repair (grid refresh and step start) uses it.
12. **Latency fixes found while measuring.**
    - Task items and coverage sweeps are no longer dropped when the grid key changes.
      A growing fire changes it at every refresh.
    - A cached item or sweep is reused while it still clears the live hazards.
    - Unreachable items are retried after a grid change.
    - This cut an escalated failure cycle from 3.6 s to under 2 s.
13. **Option** `replanning.busy_replanning` (default true): false restores idle-only
    replanning (the `idle_only` experiment variant).

## Consequences

- The default scenario's event cycles take about 1.5 s at most (seeds 1–3, single
  process). The initial plan at t = 0 builds every sweep cold and takes about 3.2 s. It
  is not an event replan and is reported separately (Phase 6 open issue 1 remains for it).
- Mean churn is about 2 % per cycle (acceptance ≤ 20 %).
- `REPLAN` events log every cycle. `manager.decisions` also keeps decisions that found no
  UAV to plan.
- Tests: `tests/unit/replanning/*` and `tests/integration/test_replanning_events.py`
  (one test per PRD 7.2 event type, plus the Phase 7 acceptance tests).

## Memory note (2026-12-02)

Each cached repair search keeps the grid it last searched, because D* Lite diffs that grid
against the new one. With 4 searches a run kept 5 grids alive (about 200 MB each): peak
memory per simulation rose from 790 MB (Phase 6) to 1.6–1.9 GB, and 8 test workers ran the
14 GB dev machine out of memory. `routing.repair_searches` now defaults to 1. On seed 1
that gives 1,068 MB peak against 1,614 MB, with the same PWC, wall time and replanning
latency (mean 0.31 s, p95 0.74 s against 0.76 s).
