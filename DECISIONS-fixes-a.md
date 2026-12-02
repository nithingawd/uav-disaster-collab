# Decisions: Phase 8B review fixes (set A: findings 1, 3, 4, 6, 11, 20)

Taken autonomously. Each entry: question, options, choice, why, how to reverse.

## F1. Replay event source (finding 1)
- Q: Where do the time strip and Mission event log get the whole run's events?
- Options: raise the stream's event tail; add a new endpoint; fetch `GET /runs/{id}` once.
- Choice: `store.handleMessage` fetches `GET /runs/{id}` once per replayed run into
  `runEvents`; `missionEvents(snap)` returns it in replay (else the stream tail).
- Why: the endpoint exists and already filters to `EVENT_*`, `REPLAN`, `PLAN_INVALID`; the
  stream stays small (PRD 21.4 performance).
- Reverse: drop `runEvents`/`loadRunEvents`; views read `state.events` again.

## F2. Jump ticks (finding 1)
- Q: Which ticks are buttons, and how, without new CSS (console.css is another agent's)?
- Choice: in replay, UAV failure, station offline/online/move, comm blackout and hazard
  add/update/remove ticks are SVG `<g role="button" tabIndex=0>` with an `aria-label` like
  "Jump to UAV failure SCOUT-03 at T+00:35:00" (+ `<title>` tooltip); Enter/Space/click seek.
  Task arrivals stay decorative (too many, not operator moments). `jumpLabel` lives in
  `views/control.ts` (react-refresh lint: component files export components only).
- Focus ring: browser default outline on the focused SVG group; a styled ring needs a
  console.css rule (left to the CSS owner).
- Reverse: TimeStrip.tsx.

## F3. Scrubber (finding 1)
- Choice: controlled range input, `value = drag ?? clock.t`; `onChange` sets the drag value,
  pointer-up / key-up / blur commit one seek. No `key` remount, so focus and drags survive.
- Reverse: TimeStrip.tsx.

## F4. Data age (finding 3)
- Q: TopBar.tsx (ConnectionStatus) is owned by another agent; how does its text change?
- Choice: `dataAge(s, now) -> {ms, source}`; while stale (socket not open, receipt older
  than 3 s, or `clock.status === "disconnected"`) the age is the data's own,
  `max(receipt age, now - updated_wall_s*1000)` (never younger than receipt, for clock
  skew). `dataAgeMs` returns that, so TopBar and the map's stale banner show the corrected
  number unchanged. `ageLabel(s, now)` gives the full text ("Simulation disconnected · last
  data 45 s ago") for the TopBar owner to adopt; I did not edit TopBar. `isStale` semantics
  unchanged (stale iff not the receipt case).
- Fixtures: `fixture()` keeps a fixed `updated_wall_s` (stable snapshots); the server serves
  `served_fixture()`, re-stamped to now minus the fixture's age, so the disconnected fixture
  reads 45 s, not months.
- Reverse: store.ts, fixtures.served_fixture, server.py.

## F5. Reserve-risk alert (finding 4)
- Q: Frontend `reserveRisk` is margin < 10 % of capacity only; the brief adds "or plan-end
  SoC < reserve". Which condition?
- Choice: backend raises `reserve_risk` when `soc - reserve < 0.1*capacity` OR predicted
  plan-end SoC < reserve; clears (AlertBook semantics: once acked) otherwise. The old
  RESERVE_VIOLATION-event trigger is removed: a breach is a subset of the new condition and
  the event carried no values for the message. layers.ts (another agent's) still has only
  the margin rule; aligning it means adding `|| (u.soc_end_wh ?? Infinity) < u.reserve_wh`.
- Reserve value: `SimSession.reserve_wh` (the same number the console shows).
- Reverse: `_after_tick` loop in sim_control.py.

## F6. Fixture alerts (finding 4)
- Choice: fixtures build alerts with the live `AlertBook`, rules and copy: one
  `critical_unassigned` per PENDING priority-5 task, one `reserve_risk` per UAV meeting the
  F5 condition, plus the failure/blackout ones. Alert ids are now sequential from A00000.
  stress_40 now has 12 critical + 19 reserve alerts; the old "Below reserve" copy is gone.
- Reverse: fixtures._state.

## F7. Charge-stop diffs (finding 6)
- Choice: `ReplanDiff.charge_changes: list[ChargeChange{uav_id, before, after}]` (default
  `[]`, so old clients keep working), from each alive UAV's next CHARGE/SWAP station in its
  remaining plan, before vs after the tick that produced replan rounds. `None` = no stop.
  ReplansView lists them after task rows as "SCOUT-05 · charge S1 → B1" (the UAV id is a
  select button, like task ids), reason note beside the first row.
- Limit: a UAV that finishes its charge step in the same tick as a replan shows
  "charge S1 → none".
- Reverse: schemas.ChargeChange, sim_control `_charge_stops`, mission.tsx.

## F8. Reserve floor for old runs (finding 11)
- Q: phase7 runs lack `per_uav.reserve_floor_wh` (DECISIONS-figures D5 chose no fallback).
- Choice: `plots.config_reserve_floors` derives it from the run's config.yaml with the
  engine's own formula (battery floor + reserve fixed part, per class); a unit test checks it
  equals the recorded value on a fresh run, so it is exact, not a static fraction. Used only
  when no run floor is recorded. Re-rendered `proof/figures/soc_*_s1.{png,pdf}` from
  reports/phase7/replanning (main checkout's runs); other proof figures untouched.
- Reverse: drop the fallback in `save_report_figures`; restore the old PNG/PDFs from git.

## F9. Alert copy (finding 20)
- Choice (body only; the title "Kind: subject" is the console's):
  - uav_failure: "Failed at T+…. Its tasks are being reassigned."
  - reserve_risk: "Margin 6 Wh over reserve." | "4 Wh below reserve." | "Plan ends at 30 Wh,
    under the 44 Wh reserve." + "Return planned to B1." | "No charge stop planned. Ground it."
  - station_offline: "Offline since T+…. Booked UAVs are being rerouted. Check the Replans tab."
  - comm_blackout: "Blackout from T+…. UAVs in the area plan locally (CBBA)."
  - critical_unassigned: "Released T+…, no UAV is planned for it. Free or release a UAV, or
    cancel lower-priority work." (Deviation: the brief's "Raise its priority" is impossible,
    critical is already priority 5.)
  - replan_failure: "The last plan could not be built. Check stations and hazards."
- This copy is engineering-written to the PRODUCT.md voice; Impeccable `clarify` may revise it
  in `ALERT_TEXT`.
- Reverse: `ALERT_TEXT` in sim_control.py.
