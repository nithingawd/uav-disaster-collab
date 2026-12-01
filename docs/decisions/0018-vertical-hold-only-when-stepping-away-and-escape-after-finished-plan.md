# 0018: Hold the other UAV only when the avoider steps away; escape after a finished plan

- Status: accepted (found while rerunning the reports for ADR 0017, 2026-12-01)
- Date: 2026-12-01
- PRD sections: §4.3 (zero collisions, zero depletions), §9.9 (reflexes)
- Amends: ADR 0017 (vertical hold), ADR 0010 (escape reflex)

## Context

After ADR 0017, the rerun of `phase6/full_connectivity` had a collision and a depletion
in both CBBA variants. Before ADR 0017 there were none. The two failures have separate
causes.

**Seed 9: SCOUT-01 and VTOL-01 collide at t = 1311.** Trace (replay that logged every
conflict and each UAV's offset and hold):

- t = 1283: SCOUT-01 is on a survey band change (90 m to 60 m). VTOL-01 starts its
  landing descent 37 m away. SCOUT-01 (lower id) takes −20 m and holds its leg
  (ADR 0015). VTOL-01 is held (ADR 0017). Both freeze, the predicted tracks stop
  conflicting, and both holds expire together at t = 1298.
- t = 1302: the conflict is seen again. SCOUT-01 is now below VTOL-01, but stepping down
  is blocked, so `_step_aside` falls back to +20 m, **toward** VTOL-01. ADR 0017 still
  sees VTOL-01's descent as closing on SCOUT-01 and holds it at 80.7 m. SCOUT-01's offset
  takes it to 60 + 20 = 80 m, and it flies level into VTOL-01.

Without the hold, VTOL-01 would have kept descending and SCOUT-01 would have passed about
20 m above it. ADR 0017's argument ("the vertical step only moves the avoiding UAV within
the other UAV's path") assumes the avoider steps away. When it has to step toward the
other UAV, holding that UAV keeps it in the band the offset leads into.

**Seed 11: SCOUT-03 hovers inside FIRE-02 for 1,256 s and depletes.** At t = 600 FIRE-02
appears (radius 300 m) around SCOUT-03, which finishes its last step on the same tick. A
finished plan stays on the agent (`step_idx == len(steps)`), and `escape_hazard`
required `agent.plan is None`. So it never fired. Nothing can be planned from inside a
blocked voxel, so CBBA never gave the UAV a new plan, and the emergency return failed
every 5 s (`RETURN_FAILED`). This bug was there before ADR 0017. ADR 0017 only changed
the trajectory enough to expose it (before, the same seed had 81 incursion ticks, and a
later allocation moved the UAV).

## Decision

1. In `avoid_collisions`, the other UAV's vertical leg is held only if the avoider's
   offset points away from it (`_stepping_away`: `z_off_target` has the sign of
   `z_avoider − z_other`), as well as the ADR 0017 closing test.
2. `escape_hazard` fires for an airborne UAV inside a hazard that has **no step to
   execute** (`agent.step is None`), whether its plan is `None` or finished.

## Consequences

- Seeds 9 and 11 of both CBBA variants replay with no collision, no depletion and no
  long incursion.
- Tests (both failed before the fix):
  - `test_descent_is_not_held_when_the_avoiding_uav_steps_toward_it`;
  - `test_escape_after_the_plan_finished_inside_a_new_hazard`.
- Not changed: when both UAVs freeze (seed 9, t = 1283–1298), the conflict is only
  postponed by `avoid_hold_s`. It is detected again when the holds expire, and is then
  resolved by the normal rule. A deadlock-aware rule would need a priority on vertical
  legs. Revisit if a later trace shows it is unsafe.
- Engine behaviour changes, so all Phase 5 and Phase 6 reports were rerun.
