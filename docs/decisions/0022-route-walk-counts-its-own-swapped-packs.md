# 0022: A route's earlier swaps count against a station's pack stock

- Status: accepted
- Date: 2026-12-01
- PRD sections: §9.3 (station scheduler), §8.4 (feasibility), §15 key invariant (every plan
  passes the validator)

## Context

`EnergyManager.is_feasible` timed each SWAP against the planning station table alone. A
pack swapped out by an earlier SWAP of the *same* route is not in the table yet, but it
stays on the charger until full (`pack_ready`, which is hours for a HEAVY pack). So a
route with two swaps at one station could take more packs than the station holds.

Found in `test_no_battery_depletion[4-hybrid_comm_blackout]`. At t = 1786, EA-CBBA gave
SCOUT-04 swaps at S1 at t = 1909 and 3649. With the swaps of SCOUT-02, HEAVY-03 and
SCOUT-01, five packs were out at t = 3649, but S1 holds four. The validator reported
`swap_inventory: S1: 5 > 4`.

Charge slots cannot be double-booked this way: one UAV's stops never overlap in time.

## Decision

- `StationScheduler.earliest_start` takes `held`, extra `(start, pack_ready)` pack
  intervals that are not in the table.
- `is_feasible` passes the route's earlier swaps at the same station.
- The walk stays pure. Nothing is booked in the table and nothing has to be undone.

## Consequences

- A second swap at the same station waits for a free pack, like a swap that another
  UAV's booking blocks.
- Every allocator times its plans through `is_feasible`, so all of them get the fix.
- Not changed: `_forced` in `allocation/base.py` still times each stop on its own. It
  builds steps from the paths alone and runs only when the reserve check fails part-way.
- Test: `test_second_swap_in_a_route_waits_for_the_first_swaps_pack` (it failed before
  the fix).
