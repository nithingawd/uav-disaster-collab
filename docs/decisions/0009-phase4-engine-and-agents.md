# 0009: Phase 4 simulation engine, agents and greedy baseline

- Status: accepted
- Date: 2026-11-28
- PRD sections: §6.3, §7, §9.3, §9.6, §9.9, §9.11, §11, §12, §14 Phase 4, §15

## Context

PRD §6.3 gives the tick loop and §9.9 the agent FSM and reflexes. §9.11 gives the
artefacts. §14 asks for a trivial `GreedyNearest` so the loop runs end to end. Many
execution details are left open. As in ADRs 0004, 0006 and 0007, each item takes the
simplest option consistent with the PRD. The algorithms are in `docs/algorithms.md` §5.

## Decision

**Config keys (extend §11; all optional, with defaults)**
- `sim.grid_refresh_s` (60) and `sim.wind_refresh_s` (300): how often the engine rebuilds
  the planning grid's hazards and wind. Hazard events and no-fly-zone switches refresh the
  hazards at once.
- `routing.nfz_lookahead_s` (600): planning grids block NFZs that switch on within this
  horizon. This is the existing `VoxelGrid` lookahead, now set from config.
- A new `agents:` section:
  - `max_accel_mps2` (3), `reflex_period_s` (5).
  - `emergency_factor` (1.2, PRD §9.9).
  - `collision_distance_m` (5): closer than this is a collision. Closer than
    `routing.min_separation_m` (15) is a separation loss.
  - `avoid_lookahead_s` (6), `avoid_step_m` (20), `avoid_hold_s` (15).
  - `sar_scan_interval_s` (300), `pad_spacing_m` (25), `departure_interval_s` (10),
    `route_check_buffer_frac` (0.5).
- `allocation.max_exact_tries` (3): exact (path-planned) builds per UAV per greedy round.

**Interfaces (extend §7, §9 and §12)**
- `routing/navigator.py` is an addition to the §12 tree, like `routing/base.py` in ADR 0007.
  `Navigator` wraps the planner with what both the allocator and the agents need:
  - per-UAV landing pads at each station;
  - hover points above blocked task points (a drop on a roof);
  - escape hops when a UAV's own voxel has become blocked;
  - emergency landing spots.
- `WorldSnapshot.plan_progress` (step index per UAV) and `World.add_task` are new.
- `stations.parquet` is a new run artefact: per-station occupancy, queue and packs per
  tick, for the energy view.
- `PlanStep` is unchanged. Task semantics come from the task type (`task_action`).
  - SURVEY and SAR fly the step's coverage waypoints at the sweep speed.
  - ASSESS and CONFIRM hover for `duration_est`.
  - RELAY holds from the window start to the window end.
  - DELIVERY `PICKUP` and `DROP` each take half of `duration_est`.

**Execution model**
- Segments are flown as straight 3D lines, the lines the planner verified. The energy model
  integrates climb-then-cruise. The two differ by under 1% of capacity in SoC: the default
  run measured 0.5% mean deviation between predicted and simulated SoC at step ends.
- A UAV on the ground draws no energy.
- An offline station is still a safe place to land. A UAV queued or charging there stays
  landed and waits.
- Collision avoidance uses the closest point of approach over a lookahead, because
  head-on UAVs close at up to 30 m/s, two separations per tick. A UAV with a lower id
  climbs, or descends if the climb is blocked.
- Collisions are detected on the continuous motion within each tick, not only at tick
  ends.
- Take-off separation:
  - every UAV has its own pad at every station (25 m along the street axes);
  - a station clears at most one departure per `departure_interval_s`.
  Without these, UAVs taking off together from neighbouring pads lost separation within
  the first 20 s (minimum 6.7 m).
- Lost link: after `lost_link_timeout_s`, a UAV working on a task finishes that step, then
  returns. A UAV in transit returns at once. Phase 6 adds local CBBA.
- SAR sensing scans every `sar_scan_interval_s` during a sweep. Scanning every tick would
  spawn hundreds of `CONFIRM` tasks per zone.
- Route checks: at each grid refresh, every remaining route is checked against the current
  hazards. Each fire is grown by half the planning buffer plus the distance it can spread
  before the next refresh (growth plus wind drift). Blocked segments are re-planned.

**Energy safety (beyond PRD §9.9)**
- `E_res` in the emergency rule is the battery floor plus the reserve policy's fixed part
  (`reserve_wh(0)`). Planning keeps `1.3 * E_home` above that and the reflex fires below
  `1.2 * E_home`, so the rule does not fire on a plan that is going as predicted.
- A reflex return picks its station by planned-path energy, not by the straight-line
  estimate. The order is:
  1. a reachable online station;
  2. a reachable offline station (land there and wait);
  3. an emergency landing on the nearest open ground.
  The fast estimate ignores the detours that fires force.
- A UAV already heading to a charger is re-checked against its remaining route. If the
  route needs more than its usable energy, the return is redone.
- A station covered by a buffered hazard counts as offline for planning (the reserve and
  terminal checks).
- Greedy never takes off on a plan that fails the energy check. A UAV in the air with no
  feasible option is sent to the station that is cheapest by path (a "forced" plan,
  exempt from the validator's energy rule). If no station is within reach, the reflexes
  take over.

  All of these came from depletions seen while building this phase:
  - S1 went offline under UAVs that were charging there; they were forced off it.
  - FIRE-02 grew over S1, while the fast oracle still counted S1 as the way home.

**GreedyNearest**
- Each available UAV, in id order, takes the nearest feasible task (fast-oracle time). A
  UAV is available if it is idle, or charging as the last step of its plan.
- A task is assigned only if its exact plan passes `EnergyManager.is_feasible`. Sweeps are
  timed with the wind-aware path integral.
- A UAV with no task charges (or swaps where a pack is in stock).
- `objective_value` is the summed weight of the assigned tasks. Phase 5 adds the §8.3
  objective.
- Only UAVs linked to a ground station are planned (centralized reach).

**Replanning trigger (stand-in until Phase 7)**: allocate when a UAV is available and
something changed (a task, an idle UAV, a station, a failure), or every
`replanning.batch_interval_s`.

**Validator**: Phase 4 checks capability, payload, single assignment, the SoC floor plus
the fixed reserve, hard deadlines, timing and waypoints. Phase 5 extends it with the
dynamic reserve walk, station capacity (c6) and relay windows (c8).

**KPI definitions** are in `metrics/kpis.py`. Choices made there:
- Fleet utilisation counts only time in `TASK` mode (transit is not productive).
- Replanning latency sits under `kpis.replanning_latency_s` and is removed by
  `strip_timing` for determinism checks.

## Consequences

- `uv run uavsim run --algorithm greedy_nearest` runs the 90-minute default scenario in
  about 30 s.
- Seeds 1-5 and 42 give zero depletions, collisions, hazard incursions and invalid plans.
- Phase 5 reuses `PlanBuilder` (exact legs plus the feasibility walk) for insertion and
  ALNS.
- Phase 7 replaces `ReplanTrigger` with the replanning manager.
- Three of the four scripted relay windows (40-50 min) are longer than a RELAY's hover
  endurance on a full pack (36.8 min, ADR 0006). No single UAV can serve them under PRD
  §8.4 c8. This needs a relay handover (Phase 5/6) or a scenario change; it is recorded as
  an open issue, not changed.
