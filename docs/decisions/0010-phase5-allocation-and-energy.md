# 0010: Phase 5 centralized allocation and energy integration

- Status: accepted
- Date: 2026-11-28
- PRD sections: §8.3, §8.4, §9.3, §9.6, §10.3, §10.4, §10.5, §14 Phase 5, §15, §16 E7

## Context

Phase 5 adds the full plan validator and the §9.6 baselines (Hungarian, sequential
auction). It also adds EnergyAwareInsertion, charging-stop insertion with station
reservations, the three §9.3 energy policies, ALNS, and the CP-SAT reference model for
small instances. The PRD fixes the objective (§8.3) and the algorithm outlines (§10.3–10.5).
It leaves many details open. As in ADRs 0004–0009, each item below takes the simplest
option consistent with the PRD. The algorithms are in `docs/algorithms.md` §6.

Two decisions came from the human:
- **Q1.** Relay windows longer than a RELAY UAV's endurance stay unserved in Phase 5.
  Relay handover is designed with Phase 6.
- **Q2.** Routes of busy UAVs are never changed. Every allocator plans only available
  UAVs, as the Phase 4 greedy did. There is no `amend` of dispatched plans.

## Decision

**Objective (§8.3)**
- `w_j = priority_weight_base^(p_j − 1)` and `λ_j = ln2 / discount_half_life_s · w_j / w_max`.
  Critical tasks lose value fastest. Reward is `w_j · exp(−λ_j · max(0, t_start − release))`.
  (Amended by ADR 0014: the discount now runs from `max(release, window start)`.)
- Horizon lateness: an unassigned task is charged `γ · w · max(0, H − d)` with
  `H = t + horizon_s`. An assigned task is charged `late(end) − late(H)`. Serving a late
  task therefore always raises J (test `test_serving_a_late_task_beats_leaving_it`).
- New config keys: `allocation.objective_weights.discount_half_life_s` (1800) and
  `horizon_s` (3600).
- `allocation.max_route_tasks` (3) caps the tasks per route (available UAVs only, Q2).

**Route evaluation (§10.3)**
- `RouteEvaluator` keeps prefix boundaries (time, SoC, payload, position). An insertion
  at position k re-walks from boundary k. Boundaries are kept only up to the failing item.
  Resume equals a full walk (property test `test_resume_equals_full_walk`).
- Insertion search uses `HazardAwareLegs`: the fast oracle, plus a coarse 2D octile A*
  detour ratio for legs whose straight line crosses a hazard column. Chosen routes are
  then built exactly (Navigator paths). An exact build that fails drops the last task and
  retries, up to `max_exact_tries`.
- A coverage sweep follows its polygon, not the planner. It is rejected if it crosses a
  hazard grown by `hazard_buffer_m` plus how far a fire can spread (growth + wind drift)
  until the next grid refresh. Cached sweep items are re-checked each round.

**Energy policies (§9.3) and charging stops (§10.4)**
- `energy.policy` selects `reactive` (`ReactiveThreshold`), `predictive`
  (`PredictiveInsertion`) or `queue_aware` (`QueueAwareScheduling`, default):
  - reactive plans no stops; a UAV below `reactive_threshold_frac` (0.20) of usable SoC
    is sent to charge first;
  - predictive inserts stops but plans against an empty booking table;
  - queue-aware inserts stops against the bookings.
- Stop search: gap by gap before the failing step, at the three nearest online stations
  (plus the nearest that can swap), full charge or swap, up to `energy.max_charge_stops`
  (2). Stops never go next to each other. Partial charging (1% bisection) is tried only
  when the station is congested (a full charge would queue).
- Stops are tried only for energy failures (reserve or terminal) and only with the task
  appended. The stop search itself covers every gap, including "charge first".

**Station reservations**
- `StationScheduler` gains `copy`, `cancel_uav`, `restore`, `prune`, `book_plan`,
  `stop_interval` and `book_step`. A stop occupies `[eta_end − duration, eta_end)`.
  Anything earlier is queueing.
- Planning uses a private copy (`EnergyManager.for_planning`). Tentative bookings made
  during the search are dropped. The chosen plans are then built and booked one by one,
  so each sees the previous ones. A replanned UAV's own bookings are cancelled first and
  restored if no new plan is made. The engine books each dispatched plan.
- After a station outage or move, the engine re-books every live plan's remaining stops
  in order of planned start. A stop already under way is booked for what is left of it.

**Validator (§8.4)**
- `validate_plan(plan, snapshot, energy, only=None, hazards=None, check_capacity=None)`
  checks:
  - single assignment;
  - timing, waypoints, capability and payload;
  - hard deadlines and relay windows;
  - payload carry, and DROP without PICKUP;
  - the SoC chain;
  - the energy floor, the dynamic reserve and the terminal reserve;
  - charge time;
  - station capacity and swap inventory;
  - airspace.
- Capacity is checked only for queue-aware plans: the other policies ignore queues by
  design, and the station runtime queues their UAVs.
- With `only`, kept UAVs count through their station bookings, and an overlap must
  involve a new plan. A kept plan's predicted stop can be stale (it queued), which is not
  the new plan's fault.

**Algorithms**
- `hungarian_rolling`: one task per available UAV, `linear_sum_assignment` on the J gain.
- `sequential_auction`: SSI. Bids are marginal route finish time; priorities only break
  ties (PRD §9.6 makes it priority-unaware).
- `energy_aware_insertion`: regret-k (k = 2). Missing alternatives count as gain 0. The
  score is regret + 0.1·best gain. Only positive gains are inserted. Only the changed
  route's options are recomputed.
- `alns`: EAI start, then destroy (random, worst, related, route, priority) and repair
  (regret-2, regret-3, greedy) with simulated annealing and adaptive weights. The stop is
  deterministic (`iterations_per_tick`) plus a wall budget (`improve_budget_ms`). An
  iteration is not started if the mean iteration time so far would overrun the budget.
  The RNG stream is `alns`. The PRD's swap threshold is not used: there is no dispatched
  plan to protect (Q2).
- `milp_exact` (CP-SAT, `ortools`):
  - per-UAV `add_circuit` with skip self-loops;
  - time in seconds and SoC in mWh;
  - CC-CV charging as G(x) = max(x, 2x − knee);
  - `add_cumulative` for slots;
  - reward as an element table in `milp.time_step_s` buckets;
  - a hint from regret insertion;
  - the decoded solution re-evaluated with the route evaluator.

  New keys: `allocation.milp` (`time_limit_s` 60, `time_step_s` 10, `charge_copies` 2,
  `workers` 8, `max_uavs` 5, `max_tasks` 12). Larger instances raise `AllocationError`.

**Engine safety (found by the Phase 5 runs)**
- Collision avoidance moves away vertically, so it no longer climbs into a UAV above.
- `HazardCheck` uses the NFZ activation window.
- Step-start route check:
  - each step's route is checked once, when the step starts;
  - reflex plans are exempt;
  - a UAV on a pad inside a hazard aborts its plan and stays down (`land_back`, and the
    agent's `no_takeoff` guard);
  - an airborne UAV already inside the check zone is left to the escape reflex.
- New reflex `escape_hazard`: an airborne UAV inside a hazard flies to the nearest clear
  point (16 directions, 25 m rings, up to 1200 m).

**Experiments**
- `uavsim experiment --config configs/experiments/<x>.yaml [--out-dir]`:
  - `kind: simulate` runs seeded variants and writes a bootstrap 95% CI table, plus paired
    Wilcoxon against the baseline with Holm correction over the metrics;
  - `kind: gap` runs one allocation round on `small_validation` instances
    (`scenario/generator.py::small_instance`) and reports the gap to the exact model.
- EAI weights were tuned on seeds 101–105 (`phase5_tuning.yaml`), disjoint from the
  acceptance seeds 1–30. Chosen: `priority_weight_base` 1.25, `alpha_energy` 0.003,
  `gamma_late` 0, `discount_half_life_s` 600, `max_route_tasks` 1. They live in the
  experiment config. `configs/default.yaml` keeps the PRD defaults.

## Consequences

- Every plan passes the validator in tests, for every allocator and policy.
- Plans for busy UAVs are never improved (Q2). A station change still aborts whole plans
  whose stops it invalidates, which costs routes with charging stops.
- The gap study reports the planned objective (fast legs, the models' common ground) and
  the executed objective (exact build) separately.
- CI runs `pytest -m "not slow"`. The slow tests (no depletion over 6 allocators × 5
  seeds of the full scenario, 50 instances × 7 allocator/policy cases, latency
  benchmarks) take about 15 minutes on 20 cores, which is too long for a hosted runner.
  They are part of the local Definition of Done.
