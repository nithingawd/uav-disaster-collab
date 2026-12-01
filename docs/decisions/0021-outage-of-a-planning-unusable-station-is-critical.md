# 0021: The outage of a station that is already unusable for planning is still critical

- Status: accepted
- Date: 2026-12-01
- PRD sections: §10.9 (replanning triggers), §14 Phase 7 (acceptance)
- Amends: ADR 0016 (a station is unusable for planning while a hazard covers it), ADR 0020 (critical events)

## Context

`SimEngine._sync_stations` raised the critical signal only when a station's *planning*
state (scheduler online, from ADR 0016) or its position changed.

In the default scenario (seed 1), a hazard takes S1 out of planning at t = 1716. In that
same tick SCOUT-03 and VTOL-01 are landing at S1 and get plans that swap there. The
idle-charge plan uses the world's `online` flag, which is still true. At t = 1800 the
scripted `STATION_OFFLINE` evicts both UAVs from the runtime bay. The planning state does
not change, so no replanning cycle runs. That fails the Phase 7 criterion "every scripted
event produces a valid new plan".

## Decision

- `_sync_stations` also treats a station as changed when the runtime sync evicts UAVs.
  That happens when a station goes offline with UAVs on its pads or in its queue.
- UAVs landed at a station that goes offline are added to the event's `affected` set.
  The replanning cycle then reroutes them to another station if one is feasible, or lets
  them wait on the ground (`_idle_charge_plan`). Their plans are not aborted, as before.

## Consequences

- An outage always gives a `FULL_OR_LOCAL` cycle when it takes a station away from a UAV.
- Not changed: planning to a station that a hazard covers while a UAV is landing there is
  still possible, because the idle-charge plan reads the world `online` flag. It is
  recorded as an open issue in `docs/progress/phase-7.md`.
- Test: `test_outage_of_a_station_already_unusable_for_planning_still_triggers_a_replan`
  (it failed before the fix).

## Amendment (2026-12-02): landed UAVs were frozen

The `affected` UAVs above were never actually replanned. A UAV queued or charging at a
station is frozen (`stability.frozen`), and the manager only releases busy UAVs that are
not frozen. It worked in the original seed-1 trajectory only because the evicted charge was
the plan's last step, which counts as idle. After the review fixes of 2026-12-02 changed the
trajectory, SCOUT-03 and SCOUT-05 sat queued at the offline S1 for the full 20-minute
outage, and `test_every_scripted_event_gets_a_valid_plan_within_the_latency_kpi` failed
("no replanning cycle for STATION_OFFLINE at t=1800").

Decision: a CHARGE or SWAP step at a station whose world `online` flag is false is not
frozen and skips the minimum dwell, since waiting there protects no work. A UAV carrying a
payload stays frozen. Test: `test_charge_at_an_offline_station_is_not_frozen`.
