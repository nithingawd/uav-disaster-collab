# 0017: The other UAV of a conflict holds a vertical leg that closes on the avoiding one

- Status: accepted (found while rerunning the reports for ADRs 0014–0016, 2026-11-30)
- Date: 2026-11-30
- PRD sections: §4.3 (zero collisions), §9.9 (reflexes)
- Amends: ADR 0010 (avoidance direction), ADR 0015 (vertical legs while avoiding)

## Context

After ADRs 0014–0016, the reruns of `phase5/acceptance` (`eai_queue_aware`) and
`phase6/comm_blackout` (`central_noblackout`, same configuration) each had one collision:
seed 10, RELAY-02 and VTOL-02 at t = 4523.

Trace (`ticks.parquet` and a replay that logged every `_step_aside` call):

- t = 4513: RELAY-02 has just taken off and is cruising at 60 m. VTOL-02 approaches at
  62 m to land on a pad 50 m away, under RELAY-02's route. RELAY-02 has the lower id and is
  below, so it gets an offset of −20 m (ADR 0010).
- t = 4518: VTOL-02 starts its vertical landing leg, now above RELAY-02 (58.7 m against
  45.7 m).
- t = 4518–4523: the conflict is seen every tick. RELAY-02 is already avoiding, so
  `_step_aside` only extends its hold. Its offset keeps it at about 42 m, which is the
  column VTOL-02 is descending through. VTOL-02 has the higher id and takes no action.
  The two collide at 4.2 m.

The rule "lower id moves vertically away" cannot work when the other UAV climbs or
descends along a column onto it: the vertical step only moves the avoiding UAV within the
other UAV's path. ADR 0015 already holds a vertical leg for the avoiding UAV. Nothing held
it for the other one.

## Decision

In `avoid_collisions` (`agents/reflexes.py`), after the lower-id UAV steps aside: if the
other UAV is following a route and its current leg is vertical (take-off, landing, band
change) **and moves toward the avoiding UAV**, it holds that leg (`UAVAgent.set_vertical_hold`)
until `avoid_hold_s` after the last conflict, the same hysteresis as the offset.

- `UAVAgent.holds_vertical_leg()` is true while the UAV is avoiding (ADR 0015) or is held.
  `_travel` hovers on a held vertical leg, and `predict_track` models the hold.
- A vertical leg that moves away from the avoiding UAV is not held.
- `absorb_offset` (a new return or landing plan) clears the hold.

This is the simplest change that keeps the PRD 9.9 lower-id rule. The higher-id UAV still
never steps aside. It only pauses a climb or descent for a few seconds.

## Consequences

- Seed 10 replays with no collision and no separation loss.
- Tests:
  - `test_landing_uav_holds_its_descent_onto_an_avoiding_uav` (failed before the fix: the
    landing UAV descended 20 m in 5 s);
  - `test_climb_away_from_an_avoiding_uav_is_not_held` (control).
- A landing can now be paused by a conflict for up to `avoid_hold_s` after it ends. This
  costs hover energy. The emergency reflexes still run every tick.
- Engine behaviour changes, so all Phase 5 and Phase 6 reports were rerun.
