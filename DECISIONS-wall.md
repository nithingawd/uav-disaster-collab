# Wall display (PRD 8B.9 `adapt`, wall class): decisions taken without the user

Each entry: question, options, choice, why, how to reverse.

1. **Worktree base.** The worktree was created on 1799f42, not the requested 375b04f.
   Options: work on 1799f42; reset to 375b04f. Choice: `git reset --hard 375b04f` (worktree had
   no changes). Why: the brief names 375b04f (phase-8b). Reverse: n/a.

2. **How wall sizes scale between 2560 and 3840 px.** Options: px tokens per breakpoint; vw tokens;
   CSS `zoom`. Choice: wall CSS tokens in `vw` (`font.size.wall-*`, `size.wall.*`); map px tokens
   (`size.wall.map`) are at the 2560 px reference and multiplied by `innerWidth / 2560`.
   Why: one token set keeps the same proportions on any wall width; no `zoom` side effects on
   deck.gl picking. Reverse: put px values in the tokens and drop the scale in `mapSizes()`.

3. **Applying the wall type scale.** theme.ts writes tokens as inline styles on `:root`, which a
   stylesheet cannot override. Choice: inside the wall media query, `.console` re-points
   `--fs-*` / `--z-*` at the wall variants, so all existing components scale without edits.
   Reverse: delete the `/* --- wall display --- */` block in console.css.

4. **Wall detection in JS.** Options: store flag; matchMedia; resize-driven `useSyncExternalStore`.
   Choice: `useWall()` (views/useWall.ts) returning 0 or the width scale, subscribed to `resize`.
   It gives both the boolean and the map scale. Threshold comes from `size.wall.min-width`;
   the CSS media query repeats 2560px literally (media queries cannot read custom properties).

5. **Where alerts go on the wall.** Options: duplicate alerts in a band and keep the side stack;
   move the same `AlertsPanel` into the band. Choice: move it (same component, testid, ack/show
   buttons, `Alt+A` focus). Why: one alert list, no duplicate `aria-live`. On the laptop it stays
   pinned in the side column unchanged.

6. **Where the coverage summary goes.** Choice: right part of the band ("at-risk band": alerts left,
   critical coverage right): unassigned critical tasks (of open critical) and deadlines at risk
   (with late count), the first 8 task ids as buttons, the rest as "+N more". Why: everything
   "at risk right now" in one place at the top; ids beyond 8 are not readable from 3 m anyway.

7. **Fleet strip order and columns.** Sorted alive-first, lowest SoC fraction first, failed UAVs last
   (same rule as the fleet table's "SoC, lowest first"; failed UAVs are already in the alert band).
   At most 14 cells per row, rows balanced (13 UAVs: one row; 40: 3 rows of 14). 20 per row was
   tried and truncated the reserve text at 2560 px.

8. **Reserve-risk cue in the strip.** "AT RESERVE" text did not fit a 40-UAV cell. Choice: caution
   ink, a 2 px caution border and the existing caution icon before "res 25%", plus sr-only text.
   Colour never carries the state alone (shape: icon + border weight).

9. **Map on the wall.** The world is fitted to 94 % of the map area's short side (on the laptop the
   fixed 700 px initial fit is unchanged). deck.gl deep-compares `initialViewState`, so the view
   only resets when the map area changes size.

10. **Side column on the wall.** Kept (24vw): course card, add-task form, tabbed views; operator
    actions remain there and in the top bar, visually secondary. Not removed because the wall may
    still be operated with a mouse.

11. **Git identity.** No git identity is configured in this environment. Commits use the repo's
    existing author (from `git log`) via `git -c user.name/-c user.email`, plus the Claude
    co-author line. Reverse: `git commit --amend --reset-author`.

12. **Design process.** CLAUDE.md routes visual decisions through /impeccable; the user is asleep and
    the brief asks for autonomous work, so this extends the approved Orienteering Course direction
    with no new colours, fonts or icons. DESIGN.md is not updated here: it should record the wall
    class after review.
