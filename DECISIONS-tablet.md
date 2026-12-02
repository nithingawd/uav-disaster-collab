# Decisions: field-tablet layout (PRD 8B.9 `adapt`, tablet class)

Taken autonomously (the user was asleep). Each entry: question, options, choice, why, how
to reverse.

## D0. Worktree base
- Question: the worktree was checked out at 1799f42 (phase 6), not 375b04f as briefed.
- Options: work on 1799f42; reset the (clean) worktree branch to 375b04f.
- Choice: `git reset --hard 375b04f` on the worktree branch (nothing uncommitted, branch
  local to this worktree).
- Why: the 8B console (`console.css`, `views/side.tsx`, ...) only exists from 375b04f.
- Reverse: n/a (branch is private to this worktree).

## D1. How the tablet class is detected
- Options: width only; pointer only; `(pointer: coarse)` AND 768-1279 px wide; UA sniffing.
- Choice: `(pointer: coarse) and (min-width: 768px) and (max-width: 1279px)`
  (`TABLET_QUERY` in `design/theme.ts`), watched by `useDeviceClass()` (`views/tablet.tsx`),
  published to the store as `device` and written to `<html data-device="tablet">`.
- Why: as briefed; a narrow desktop window with a mouse keeps the laptop layout, a
  touch tablet gets the touch layout in both orientations (768 portrait, 1024 landscape).
  Verified: Playwright `hasTouch: true` makes `(pointer: coarse)` match in Chromium.
- Reverse: change `TABLET_QUERY`.

## D2. Tablet sizes as tokens, not CSS literals
- Options: literal sizes in a tablet CSS block; a `device.tablet` token group that
  `applyTheme` writes over the base tokens.
- Choice: `tokens.json > device.tablet` (type scale one step up, `hit`/`row` 44 px,
  `topbar`/`timestrip` 60 px, `drawer` 400 px, `alert-card` 500 px, `map-min` 200 px);
  `applyTheme(theme, root, device)` merges them. Every existing rule that uses `--z-hit` /
  `--z-row` / `--fs-*` becomes touch-sized with no per-rule override.
- Why: CLAUDE.md (styling values only in `design/`), one source of truth.
- Reverse: drop the `device` key and the `device` argument.

## D3. Landscape composition: bottom sheet + selection drawer
- Question: landscape 1024x768 is short; bottom sheet or side drawer?
- Options: (a) side drawer (closest to the laptop's 480 px column); (b) bottom sheet
  with snap points, full-width map; (c) bottom sheet plus a right drawer for the selection.
- Choice: (c). Map runs full width; the operations views (Fleet/Tasks/Energy/Replans/
  Mission) live in a snap-point bottom sheet (tabs only / half / full) under the map; the
  selected UAV's course card and the new-task form open as a 400 px drawer to the right of
  map + sheet, only while something is selected.
- Why: brief asks for a bottom sheet/drawer and a course card "as a sheet"; full-width
  tables need fewer reflows than in a narrow column; the shape brief says nothing floats over
  the map but map controls, so the sheet is a grid row, not an overlay.
- Reverse: change `grid-template-areas` in the tablet block of `console.css`.

## D4. Portrait composition: stacked, selection as a sheet over the views
- Choice: top bar / alert strip / map / operations sheet / time strip, stacked. The
  course card and new-task form overlay the operations sheet (same grid area) until closed;
  the sheet is forced to at least "half" while they are open.
- Why: a drawer beside the map leaves no map at 768 px; stacking it between map and
  sheet left the map ~130 px tall.
- Reverse: give `.ctx` its own grid row in the portrait media query.

## D5. Sheet snap mechanics
- Choice: grid row `minmax(0, var(--sheet))` with the map `minmax(--z-map-min, 1fr)`;
  snaps are `--sheet` values chosen by `:has(.sheet[data-snap=...])`. The grip (a 66x44
  button at the end of the tab row, new `resize` icon) cycles snaps on tap / Enter and
  resizes on drag, snapping on release (<30 % of the viewport: tabs only, <55 %: half,
  else full). Default: half.
- Why: first attempt used fixed sheet heights; with an alert open in "full" snap the
  grid squeezed the alert strip and the map to ~0 (overflowing containers have a 0 auto
  minimum). Track-based sizing guarantees the map minimum and the alert strip's height.
- Reverse: `views/tablet.tsx` `OperationsSheet`, CSS `--sheet` rules.

## D6. Alerts on the tablet
- Choice: a persistent full-width strip under the top bar (PRD 21.4 item 1), alert cards
  side by side (min 500 px, growing to fill), extra alerts scroll sideways; the strip has
  `min-height: min-content` so no layout state can collapse it. Tested visible in every tab.
- Reverse: tablet `.alerts` rules.

## D7. Topbar
- Choice: wraps on the tablet; the spacer becomes a line break so line 1 is status
  (product, mode, clock, data age) and line 2 the controls. Portrait wraps to three lines.
  Product label kept (identity is not mine to drop).

## D8. Tables
- Choice: no columns hidden. At 15-17 px all fleet columns fit at 1024 and 768 (checked in
  screenshots); SoC number + reserve tick + margin always visible. Rows 44 px.
- Reverse: hide columns in the tablet block if more columns are added later.

## D9. Energy timeline
- Choice: on the tablet the SVG draws at its measured width (no viewBox up-scaling of type)
  with 48 px rows and a wider label gutter; each station row has a transparent full-row hit
  rect so the tap target is the whole 48 px row (also on the laptop, harmless).
- Why: the first measurement found the station groups only 36 px tall.

## D10. Touch copy
- "Click the map" becomes "Tap the map" on the tablet (map tool and new-task form).

## D11. Checkbox / scrubber targets
- Checkboxes are sized to `--z-hit` (44 px) on the tablet. The replay scrubber thumb is a
  44x44 touch area drawn as the strip's 8 px "now" bar (`::-webkit-slider-thumb`,
  `::-moz-range-thumb`). The scrubber only renders in replay mode, which no fixture
  provides, so it is not in the automated 44 px measurement (noted in the proof README).

## D12. Test tap duration (attempt log)
- Attempt 1: `page.touchscreen.tap()` on the map in add-task mode did not fill x/y.
- Diagnosis: the browser does fire pointer/touch/click events, but Playwright's tap is
  instantaneous and deck.gl's tap recogniser ignores it; a CDP `touchStart`, 80 ms,
  `touchEnd` sequence (a real finger tap) places the task. Mouse click also works.
- Attempt 2: with the 80 ms CDP tap the FIRST tap on the canvas was still ignored; the
  second one placed the task (also when the Add task button was tapped the same way). So a
  real operator's first tap after "Add task" would do nothing: an app bug, not a test one.
- Fix (attempt 3, works): add-task placement moved from deck.gl's `onClick` (its tap
  recogniser) to the DOM `click` on the map wrapper, unprojected through the deck
  viewport (`MapView.tsx`); a press that moved > 6 px is a pan and does not place. Entity
  selection still uses deck.gl picking. The laptop mouse path uses the same code (existing
  e2e "operator adds a task by clicking the map" covers it).
- The spec keeps the realistic 80 ms CDP tap (instant taps are not taps for deck.gl).
- Reverse: restore the `armed` branch in DeckGL `onClick`.

## D14. Sheet grip: tap cycles in onClick, not on pointer-up (attempt log)
- Attempt 1 cycled the snap on pointer-up. In portrait the layout changed before the
  browser's synthetic click arrived, so the click landed on the fleet row that slid under
  the finger and opened a course card (found by the e2e test timing out).
- Fix: drags snap on pointer-up; taps (and Enter/Space) cycle in the grip's own `onClick`;
  a click that follows a drag is ignored. The spec asserts that a grip tap selects nothing
  and that a drag up snaps to full.

## D15. Verification notes
- The existing laptop e2e (`tests/e2e`, 5 tests) was run against this build on ports
  4193/8200 with a temporary config: 5 passed on a fresh API session. (Two failed on an API
  session that earlier runs had left in a different live state; a fresh session fixed it.)
- Pre-existing, not changed: the energy axis label "+45 min" is clipped at the right edge
  on both laptop and tablet; reservation `<title>` tooltips are hover-only (on the tablet
  the wider bars show the UAV label inline more often).

## D13. Measured "visible interactive elements"
- Measured every rendered button, link, input, select, tab, table row and pointer-cursor
  SVG group with a non-zero box, including ones scrolled out of the sheet, across all five
  tabs, with the course card, the layers menu and the new-task form open. Stricter than
  "in viewport".
