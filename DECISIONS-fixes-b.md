# Decisions: review fixes, batch B (Phase 8B frontend)

Each entry: question, options, choice, why, how to reverse.

## D1. Where the run picker, Load and Export MP4 go (finding 2)
- Options: second top-bar row; a popover menu in the bar; horizontal scroll (status quo).
- Choice: a "Saved runs" popover button in the controls group (run picker + Load, and Export
  MP4 in replay). Mode mark, clock, data age and the alert count moved into one `.status`
  cluster (`flex: none`); the product label and coordination text shrink with an ellipsis
  (full text in `title`). `overflow-x: auto` removed from `.topbar`.
- Why: one 44 px row keeps the brief's first viewport; a second row costs map height on every
  mode. Verified: no overflow at 1366 px in replay (scrollWidth <= clientWidth); tablet top bar
  still wraps onto its second line.
- Label "Saved runs", not "Replay": a button named "Replay" also matches
  `getByRole("button", { name: "Play" })` (substring), which the e2e suites use.
- The panel is `hidden`, not unmounted, so an MP4 export keeps running when it closes; its
  progress is only visible while the menu is open (ExportMp4.tsx is not in this batch's files).
- Reverse: move `<ReplayMenu>` children back into `.group`, restore `overflow-x: auto`.

## D2. "Show at most what fits" for alerts (finding 5)
- Options: measure the side column and fit cards; a per-layout count cap.
- Choice: a cap per layout in tokens (`size.alerts-visible`: laptop 3, tablet 2, wall 8);
  danger before caution, newest first; a pinned "+N more, oldest T+…" button toggles all
  (expanded, the stack scrolls within 50 % of the column).
- Why: deterministic, testable, no resize observer; three alert cards fit above the tabs at
  768 px height.
- Reverse: change the token values, or drop the cap (`cap={Infinity}`).

## D3. Live region (finding 15)
- Choice: `AlertAnnouncer`, a `.sr-only` `<p aria-live="assertive" aria-atomic>` mounted in
  App for both laptop and tablet trees (before any state arrives), announcing
  "<title>: <subject>" of the newest open alert. `aria-live` removed from the alert `<ul>`
  (it would double-announce and re-announces the whole list on reorders).
- Reverse: delete the component from App.tsx.

## D4. Label collisions (finding 13)
- Options: CollisionFilterExtension on three label layers; one merged label layer with the
  extension; hand-written screen-space offsets.
- Choice: all map labels (tasks, stations, UAVs) in ONE TextLayer `labels` with
  CollisionFilterExtension; priority critical task 1000 > failed UAV/offline station 800 >
  selected 600 > reserve risk 400 > other 0.
- Why: the extension compares picking colours (object index) without the layer id, so three
  layers' indices collide and labels "match" each other (seen: T019 vs SCOUT-01 still
  overlapped). It also samples the collision map at the label's anchor, but our labels are
  offset beside the marker, so with no adjustment every label was hidden. The test pass pads
  the label background back over its anchor (`collisionTestProps.padding`, a uniform;
  pixel offsets are attributes the pass cannot change), sized from the largest label offset
  plus token `label-collision-inset-px`.
- Trade-off (PRD 21.4 item 4): in a dense cluster a lower-priority UAV SoC label can be hidden
  at overview zoom (e.g. SCOUT-01 "89%" under "T019 UNASSIGNED"). It reappears on zoom and
  every SoC stays in the fleet table and wall strip. Labels now use one weight (600); the
  critical task label keeps danger ink, the larger ring and "UNASSIGNED".
- Residual: anchor sampling detects box-over-anchor, not every box-over-box overlap; a few
  partial overlaps remain on stress_40.
- Reverse: drop `extensions`/`getCollisionPriority` from the `labels` layer.

## D5. Non-colour cues on the map (findings 9, 10)
- Choice: "at risk" = a broken (dashed) ring glyph from the atlas (`ring-dashed`) around
  at-risk-deadline tasks (caution) and reserve-risk UAVs (caution; danger when below
  reserve); legend entry "At risk". Grounded UAVs append " GND". Reserve-risk and selected
  UAV labels read "ID 27% · res 25%" (`characterSet: "auto"` for the middle dot).
- Why: one encoding for "at risk" across tasks and UAVs (PRD 21.4 item 2).
- Reverse: remove the `risk-rings` layer and the label text changes in layers.ts.

## D6. Stale tables (finding 12)
- Options: `data-stale` on `.side` from App (App would re-render every second); on the
  components that show values.
- Choice: `data-stale` on the tab panel and the course card (each uses a 1 s `useStale`),
  plus a "Not live · values as of T+…" line under the tabs. CSS greys td text, course facts,
  dl values and SoC bars to ink-3.
- Reverse: remove `useStale` uses in side.tsx and the CSS block.

## D7. Below reserve (finding 18)
- Choice: `belowReserve(u)` (alive and SoC < reserve) -> `state-danger` and "below reserve"
  in the fleet margin cell (stacked small line so the table still fits 1366 px with Link
  visible), the course facts and the course-table Margin Wh column; SoC bar danger ink.
- Reverse: drop `belowReserve` uses.

## D8. Fleet order (finding 19)
- Choice: lowest SoC first by default (failed last), `aria-sort="ascending"` and a `sort-up`
  icon in the SoC header button; the UAV header restores fleet order.

## D9. Tablet sheet while the course drawer is open (finding 21)
- Options: CSS override of `--sheet` (grip stops working); effect that sets state (lint:
  set-state-in-effect); derived snap.
- Choice: derived: in landscape, while a UAV is selected the sheet shows "peek" unless the
  operator touched the grip for that UAV; on close it is back at the chosen snap.
- Legend: inside the Layers menu on tablet; the menu is a `position: fixed` popover at its
  static position so the map's `overflow: hidden` does not clip it.
- Reverse: remove `drawerFor`/`overrideFor` in tablet.tsx; render `<Legend/>` always.

## D10. Zoom buttons (finding 14)
- Choice: +/- buttons bottom-right of the map; they set a new `initialViewState` at the
  current centre with zoom +/- `size.map-geometry.zoom-step` (deck.gl deep-compares it).
- Reverse: delete `.map-zoom` and `zoomBy`.

## D11. Tokens (findings 15, 16, 17, 22)
- New: `control-edge` (dark #6A786C, light #8A8576) for input/select borders; dark `ink-3`
  #8E9789; light `surface-selected` #E6E3D8. Map sizes added for every former literal in
  layers.ts (laptop + wall sets); `size.map-geometry` for unitless map values (not scaled on
  the wall); `size.energy` for the timeline geometry; `size.alerts-visible`. Legend strokes and
  dashes moved to console.css classes.
- Kept in code: the 5 m tolerance in `courseLegs` (a geometry rule, not styling) and the
  atlas cell drawing constants (atlas.ts was already the design-side drawing code).

## D12. Font: "FIXT URE" and "I" for "i" (finding 24)
- The self-hosted Barlow Semi Condensed subsets are complete (latin + latin-ext). Applied the
  fallback: tabs and `dl.facts dd` at weight 500; mode mark letter-spacing 0.04em. At 12 px
  bold the T-U pair still shows a visible gap on the laptop (it renders correctly on the
  tablet's larger size); not fixed further.

## D13. Wall fleet table (finding 25)
- Hid Wh and Link in the side table at >= 2560 px. Note: the wall strip shows SoC %, mode and
  reserve, not Wh or link; Wh is still derivable from SoC and capacity and link loss raises a
  comm alert.

## D14. Perf measurement (finding 7)
- rAF callbacks for frame rate, WebGL2 `clear()` calls for redraw passes (counts include the
  collision pass), long tasks, and an in-page MutationObserver for time to first state
  (Playwright's own goto+poll overhead ~3 s is reported separately, not counted against the
  3 s budget). Baseline measured by building 85ea199 into a scratch dir.

## D15. Coordinator follow-ups
- `reserveRisk` now matches the backend rule (margin < 10 % of capacity, or `soc_end_wh` below
  reserve). Focus ring rule for `.timestrip [role="button"]` added. ConnectionStatus text left
  for the coordinator to switch to `ageLabel` at merge.
