# 0015: Route-aware collision avoidance and off-station take-off spacing

- Status: accepted (human decision to fix before Phase 7, 2026-11-30)
- Date: 2026-11-30
- PRD sections: §4.3 (zero collisions), §7 (airspace safety), §9.9 (reflexes)
- Amends: ADR 0009 (collision avoidance, take-off separation), ADR 0010 (avoidance
  direction)

## Context

The Phase 6 `comm_blackout` acceptance run had 2 collisions in the `central_blackout`
variant (seeds 9 and 28). Execution safety relies on two mechanisms from ADR 0009: the
per-station departure spacing, and the closest-approach avoidance reflex. The Phase 3 4D
deconfliction (ADR 0007) is not wired into dispatch. Traces of both runs showed three
independent gaps:

1. **Avoidance extrapolated last tick's velocity** (seed 9, and the final approach of
   seed 28). SCOUT-05 left a task 35 m from SCOUT-04, which was hovering on its own task.
   SCOUT-05 then turned at a waypoint and flew through SCOUT-04's position. Before the
   turn its velocity pointed away, so the conflict was seen only 1.7 s ahead. SCOUT-04
   could not descend (building) and its 4 m/s climb came too late.
2. **Take-off clearance needed a station within 200 m** (seed 28). Mobile station M1
   moved 1.1 km at t = 2400 while HEAVY-03 and SCOUT-02 were on its pads. They were
   left there, still charging (open issue below). When they took off at t = 2924, no
   station was in range, so both were cleared in the same second from pads 25 m apart,
   onto crossing legs.
3. **The avoidance offset rode on a vertical leg** (seed 28, after fixes 1–2). HEAVY-03
   was landing when told to climb 20 m away. The offset is relative to the path, and the
   landing descent moved the path down at the same rate, so the UAV stayed put. When
   the offset maxed out, it descended into SCOUT-02.

## Decision

1. **Route-aware prediction** (`agents/reflexes.py`: `predict_track`, `track_approach`).
   - Each airborne UAV's track over `avoid_lookahead_s` is predicted in 1 s samples.
   - A UAV flying a route follows its remaining waypoints: airspeed horizontally (slowed
     to the climb rate on steep legs, wind ignored), climb rate vertically, plus its
     current offset.
   - Any other UAV (hovering, working, sweeping) keeps its current velocity, as before.
   - Pairs are compared by the exact closest approach of the piecewise-linear tracks.
     The lower-id rule, direction choice and hold are unchanged.
2. **Off-station take-off spacing** (`StationRuntime.request_departure_at`). A take-off
   with no station within 200 m is cleared only if no other off-station take-off within
   200 m happened in the last `departure_interval_s`. Take-offs at a station keep the
   per-station rule.
3. **Hold vertical legs while avoiding** (`UAVAgent._travel`). A UAV with an avoidance
   offset does not progress along a vertical leg (take-off, landing, band change); it
   hovers until the avoidance ends. The prediction models this.

## Consequences

- Seeds 9 and 28 of `central_blackout` have no collisions. In seed 28 the pair keeps
  separation; seed 9 has one separation loss at 14.5 m.
- Tests (each failed before its fix):
  - `test_avoidance_sees_a_conflict_after_a_route_turn`;
  - `test_avoidance_ignores_a_route_that_turns_away`;
  - `test_take_off_away_from_any_station_is_spaced`;
  - `test_avoiding_uav_holds_its_vertical_leg`.
- Engine behaviour changes for every run, so the Phase 5 and Phase 6 acceptance reports
  were rerun, together with ADR 0014.
- Planning-level 4D deconfliction (PRD 7, ADR 0007) is still not used at dispatch. The
  reflexes remain the only execution-time separation. This is follow-up work for Phase 7
  replanning.
- **Open (not fixed): mobile station moves leave stale positions.**
  - UAVs charging or queued at a mobile station when it moves stay on the old pads and
    keep charging (`SimEngine._sync_stations` skips them).
  - A DELIVERY whose pickup is that station keeps the old pickup point.
  - Both predate Phase 6. They need a human decision on the intended behaviour: does the
    truck evict its UAVs, or carry them?
