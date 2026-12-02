# Wall display layout (PRD 8B.9 `adapt`, wall class)

Command-centre wall, ≥ 2560 px wide, read by the incident commander from 2–4 m
(PRODUCT.md). Same codebase, same Orienteering Course inks; the layout switches at
`size.wall.min-width` (2560 px).

Screenshots (dark theme, `?fixture=…`):

| fixture | 2560 × 1440 | 3840 × 2160 |
| --- | --- | --- |
| nominal (13 UAVs) | `nominal-2560x1440-dark.png` | `nominal-3840x2160-dark.png` |
| stress_40 (40 UAVs) | `stress_40-2560x1440-dark.png` | `stress_40-3840x2160-dark.png` |
| uav_failure | `uav_failure-2560x1440-dark.png` | `uav_failure-3840x2160-dark.png` |

## Layout, top to bottom

1. **Top bar**: mode mark, mission clock (40 px at 2560), data age, sim controls, alert count.
2. **At-risk band** across the full width. Left: open alerts as cards with a 32 px title
   ("UAV failure: HEAVY-03") in danger/caution ink and icon; Show/Acknowledge stay as small
   secondary buttons. Right: critical-task coverage, readable without any click: the number of
   unassigned critical tasks (of the open critical tasks) and the number of deadlines at risk
   (with how many are late), each as a 41 px figure, with the first task ids.
3. **Map** (dominant, left) with the world fitted to the map area; wall marker and label sizes
   (`size.wall.map`: UAV 12 px, labels 22 px, course 5 px, at 2560 px, scaled with the width).
   **Side column** (24 vw): course card, add-task form and the tabbed views for operators.
4. **Fleet strip** across the full width: every UAV as a cell, lowest SoC first: id and mode,
   the SoC number as the biggest figure (41 px), a bar with the reserve tick, and the reserve
   as a number. UAVs near their reserve get caution ink, a heavier border and the caution icon;
   failed UAVs show "–" and FAILED in danger ink and sort last. 13 UAVs fill one row; 40 UAVs
   fill three balanced rows of 14, all visible without scrolling.
5. **Time strip**: mission timeline with alert onsets.

## Reading at distance

- Type scale in `vw` (`font.size.wall-*`): base 22 px, key figures 41 px at 2560 px, and the
  same proportion at 3840 px (33 px / 61 px). The SoC numbers, alert titles and coverage
  counts are the largest text on screen: what is at risk is read first.
- State is never colour alone: icons, the FAILED/RETURN words, border weight and numbers.
- Order carries meaning: the leftmost fleet cells are the UAVs closest to their reserve.
- Operator actions are unchanged but smaller relative to the status figures.

Regenerate: start the API on 8300 and the preview on 4203 (see `frontend/playwright.wall.config.ts`),
then `PROOF=1 npx playwright test -c playwright.wall.config.ts` in `frontend/`.
