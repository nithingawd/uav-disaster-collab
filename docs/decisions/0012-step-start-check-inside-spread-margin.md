# 0012: Step-start route check inside a fire's spread margin

- Status: accepted
- Date: 2026-11-29
- PRD sections: §9.9, §21.4 (safety), §14 Phase 5
- Amends: ADR 0010, "Engine safety", step-start route check

## Context

ADR 0010 checks each step's route once, when the step starts. The check zone is each fire
grown by `route_check_buffer_frac · hazard_buffer_m`, plus how far the fire can spread
(growth + wind drift) in one `grid_refresh_s`. An airborne UAV already *inside* that zone
was skipped, on the assumption that its route is the way out (the escape reflex).

The zone includes the spread margin, so a UAV can be inside it without being inside the
fire. On tuning seed 104, SCOUT-01 lifted off from station S1:

- It was 926 m from the centre of FIRE-02: outside the live fire (874 m) but inside the
  inflated zone (about 930 m).
- Its route ran within about 796 m of the centre, i.e. through the live fire.
- The check was skipped, and the UAV flew 16 ticks through the fire.
- The periodic check runs only when the planning grid changes, and it did not change in
  time.

## Decision

At step start, for an airborne UAV inside the inflated zone:

- If it is inside a **live** hazard (fire radius plus the check buffer, no spread), it is
  still left to the escape reflex.
- Otherwise its route is checked against the **live** hazards (`_hazard_check(horizon_s=0)`)
  and repaired the same way as any other blocked route.

Regression tests are in `tests/unit/sim/test_step_start_checks.py`.

## Consequences

- The seed-104 incursion is gone: 16 ticks before, 0 after.
- A route that starts inside the spread margin is checked without the spread allowance,
  because otherwise its own starting point would block it. The next periodic check still
  applies the full margin.
- Remaining incursions in the Phase 5 runs:
  - a fire spawning on top of a UAV (the UAV then flies straight out), which no planner
    can avoid;
  - one tick on seed 103, where an NFZ switched on with a UAV inside it. This is an open
    issue in `docs/progress/phase-5.md`.
