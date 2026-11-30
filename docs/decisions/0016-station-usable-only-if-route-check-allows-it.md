# 0016: A station is usable for planning only if the route check accepts its pads

- Status: accepted (found while verifying ADR 0015, 2026-11-30)
- Date: 2026-11-30
- PRD sections: §4.3 (zero collisions), §7 (hazards), §9.11 (engine)
- Amends: ADR 0010 (station offline while a hazard covers it; route checks)

## Context

The rerun of the Phase 6 `comm_blackout` report after ADR 0014 and ADR 0015 had one
collision: `hybrid_blackout_plain`, seed 1, SCOUT-01 and VTOL-02 at t = 4705.

The collision was the end of an abort loop that already existed before ADR 0014 and 0015.
The old run of the same seed had the same 61 aborts on VTOL-02 but, by chance, no
collision. Two hazard tests disagreed:

- **Planning** counted a station as usable unless a hazard covered the station point
  within the planning buffer (`hazard_buffer_m`, 50 m): `SimEngine._station_ok`.
- **Execution** (`_repair`, from both `_step_start_checks` and `_validate_routes`) aborts
  any route whose goal lies in `HazardCheck`. That check is the live fire, plus
  `route_check_buffer_frac × hazard_buffer_m`, plus the distance the fire can spread
  (growth and wind drift) before the next grid refresh.

FIRE-01 drifted toward S1. S1's pad at (5000, 5925) was 657 m from the fire centre. That
is outside the live radius plus 50 m (650 m), but inside the route check's 663 m. From
t = 4680 the cycle repeated every tick:
1. The allocator sent VTOL-02 to swap at S1.
2. The step-start check aborted the route.
3. `land_back` did nothing at 80 m.
4. The abort triggered a replan, and the same plan came back.

Each new route began with a waypoint just behind the UAV, so VTOL-02 oscillated in place
about 6 m per tick. Its predicted track (ADR 0015) followed a route it never flew, so
SCOUT-01, climbing toward it, was not warned in time.

## Decision

`_station_ok` also refuses a station if any of its landing pads lies inside the route
check (`HazardCheck.point`, the same check `_repair` applies to a goal). The station point
test within the planning buffer is kept. `Navigator.pads(station)` exposes all of a
station's pads; the planner does not know which pad a UAV will get. The same rule also
applies to the reflexes, which take `_station_ok` through `ReflexContext`.

## Consequences

- Seed 1 of `hybrid_blackout_plain` has 1 route abort (was 67) and no collision or
  separation loss. S1 becomes unusable at t = 4364, as FIRE-01 approaches.
  - Test: `test_station_with_a_pad_inside_the_route_check_is_unusable_for_planning`,
    which failed before the change.
- Stations close to a drifting or growing fire go offline for planning earlier, so some
  charging plans move to other stations.
- Engine behaviour changes, so the four acceptance reports were rerun again.
- **Open:**
  - `HazardCheck` (and `RouteKit.sweep_clear`) add `growth_mps × horizon` even to a fire
    at `max_radius_m`, which cannot grow. This makes the margin too large, but it does
    not cause a loop: planning now uses the same check.
  - More generally, any goal that the planner accepts but the route check refuses can
    still loop, for example a task point inside a spread margin. No such case was seen.
