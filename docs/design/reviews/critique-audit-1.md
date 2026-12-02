# Combined critique + audit, round 1 (8B steps 4–5)

Date: 2026-12-02. Reviewer: a fresh delegated agent with read-only access. It reviewed from
the code and the captures, without a live browser (degraded mode, as disclosed). The
mechanical detector (`impeccable detect`) reported 0 findings beforehand.

Evidence:
- `.impeccable/review/merged/`: laptop captures in both themes for all 7 fixtures, plus
  the tabs;
- `proof/tablet/`, `proof/wall/`, `proof/replay/`, `proof/figures/`.

## Non-negotiables (PRD 21.4) before fixes

| # | Status | Main gap |
|---|---|---|
| 1 Alerts persistent and visible | partial | Battery-risk alert only after the breach. Newest alerts can scroll out of sight. In replay the top bar overflows and hides the count. |
| 2 One encoding per meaning | partial | The light selection tint is the course purple. Caution amber is used for both near reserve and below reserve. |
| 3 Colour not alone | partial | At-risk tasks, grounded UAVs and reserve-risk UAVs differ by colour only on the map. |
| 4 SoC number with reserve | partial | Map labels lack the reserve. The SoC figure lacks the floor. |
| 5 Planned/flown, live/replay | partial | The REPLAY mark scrolls out of the top bar. |
| 6 Stale marked with age | partial | The age is the browser's receipt time, not the data's own age. Tables still look live. |
| 7 Confirm + 10 s undo | met | |
| 8 Algorithm switch in research mode only | met | |
| 9 WCAG AA, CVD | partial | Dark ink-3 on the selected row is 4.46:1. Input borders are about 1.9:1. |
| 10 Keyboard, focus, 44 px | partial | Arrow keys switch tabs without moving focus. Course and energy rows are click only. There are no zoom buttons. |
| 11 Reduced motion | met | |
| 12 Tabular figures | met | |
| 13 FPS and load budget | not evidenced | Buildings are re-tessellated every tick. Nothing measured. |
| 14 Effects never cost frame rate | met | |
| 15 Styling only in `design/` | partial | Raw sizes in `layers.ts`, `energy.tsx`, `TimeStrip.tsx` and the `MapView` legend. |

## Findings (25) and where they were fixed

- **P0**
  - 1: replay cannot jump to the UAV failure (events only up to now; the scrubber
    remounts).
- **P1**
  - 2: the top bar overflows.
  - 3: the stale age is wrong.
  - 4: the reserve-risk alert fires too late, and fixture alerts don't match their data.
  - 5: new alerts can be hidden.
  - 6: charge-stop reroutes are missing from the replans (operator task 3).
  - 7: performance risk, unmeasured.
- **P2**
  - 8: the course legs don't join the controls; there is no margin column.
  - 9: colour-only map states.
  - 10: map SoC labels lack the reserve.
  - 11: the SoC figure lacks the reserve floor.
  - 12: stale values look live.
  - 13: safety labels collide.
  - 14: keyboard gaps.
  - 15: no live-region announcement of the first alert.
  - 16: contrast (ink-3, input borders).
  - 17: purple selection tint.
  - 18: below reserve looks the same as near reserve.
  - 19: the fleet's default order is by id, not lowest SoC.
  - 20: alert copy repeats the title and gives no action.
  - 21: the tablet map is starved.
- **P3**
  - 22: energy-timeline axis ticks.
  - 23: the empty fleet state.
  - 24: "i" reads as "I", and "FIXT URE".
  - 25: the wall fleet table clips.

Fixes were applied in one batch, in two parallel parts:
- backend and timeline data: findings 1, 3, 4, 6, 11, 20;
- frontend UI and accessibility: the rest.

The results are recorded in `MORNING_SUMMARY.md` and the `DECISIONS-fixes-*.md` files.

## Operator checks (21.6): expected outcome before fixes
1 likely pass (tight), 2 likely pass live / fail on fixtures, 3 likely fail, 4 likely pass,
5 likely pass, 6 likely pass for the first alert, 7 likely fail. Tasks 3 and 7 are
addressed by findings 6 and 1. The real sessions are not run yet
(`docs/design/reviews/operator-checks.md`).

## Must not be lost
- The ink language holds from console to paper: course purple only for the plan and the
  proposed method; inks, dashes, hatches and the solid/dashed/dotted mode mark all survive
  grayscale.
- The wall's at-risk band and the lowest-SoC-first fleet strip, with the reserve printed
  beside every bar.
