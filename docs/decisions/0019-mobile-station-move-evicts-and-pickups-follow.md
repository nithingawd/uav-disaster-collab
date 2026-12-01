# 0019: A moving station evicts its UAVs, and pickups there follow it

- Status: accepted (human decision, 2026-12-01)
- Date: 2026-12-01
- PRD sections: §3 (T+40 min the mobile truck relocates), §9.4 (StationScheduler: mobile
  station relocation handling)
- Resolves: Phase 6 open issue 7 (ADR 0015 "mobile station moves leave stale positions")

## Context

`STATION_MOVE` moves a mobile station instantly (M1 moves about 1.1 km at T+40 min).
Before this ADR:

- UAVs charging or queued at the station stayed on the old pads and kept charging, because
  `SimEngine._sync_stations` skipped UAVs already at the station.
- A DELIVERY whose pickup was that station kept the old pickup point. The loader resolved
  the station id to a position and dropped the id.

## Decision

Chosen by the user:

1. **Evict.** When the station moves, every UAV queued or charging on its pads is sent
   off with the charge it has. Its plan is aborted with reason `station_moved`, a
   `STATION_EVICT` event is logged, and the allocator replans it from where it stands. It
   is on the ground, so it uses no energy while it waits.
2. **Pickups follow the truck.** `Task.pickup_station` keeps the station id from the
   scenario. `STATION_MOVE` sets `pickup_location` of every task picked up there to the
   new position. A plan with a `PICKUP` of such a task still ahead (including one being
   loaded now) is aborted, so it is replanned to the new point. A payload already loaded
   is not affected.
3. `RouteKit.task_item` keys its cache on `pickup_location` too, so a moved pickup is
   rebuilt and not reused.

## Consequences

- The truck's UAVs lose the rest of their charge stop. That is the realistic cost of a
  relocation. Option rejected: carrying them, which teleports UAVs at no energy cost.
- The move is still instantaneous. A drive time would need a station offline window and is
  not in the PRD.
- Tests: `test_station_move_evicts_uavs_on_its_pads`,
  `test_station_move_aborts_a_pending_pickup_there`,
  `test_station_move_leaves_unrelated_plans_alone`,
  `test_delivery_pickup_follows_a_moved_station`,
  `test_task_from_spec_delivery_resolves_station`.
