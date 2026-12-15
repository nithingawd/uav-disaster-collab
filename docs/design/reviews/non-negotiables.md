# Phase 8 integration checks

2026-12-15. PRD §21.4. The gate remains open. A passing automated check
covers only the behaviour described here.

| Item | Evidence and remaining work |
|---|---|
| 1. Alert visibility and persistence | API tests cover persistence, acknowledgement during an ongoing condition and a later recurrence. Chromium confirmed keyboard acknowledgement of SAR-01 during a live run. App ordering, tablet tab and wall band checks pass. Exercise all six alert types with operators. |
| 2. Semantic consistency | `DESIGN.md` defines the alert and course inks. Review all states in both themes with the figures. |
| 3. Non-colour cues | The atlas defines patterns and marker shapes, the map uses risk rings, and the fleet table uses text. Grayscale operator task 5 remains open. |
| 4. Battery and reserve | App tests check numeric values and reserves. The wall suite checks numeric charge ordering and visibility. |
| 5. Paths and modes | The legend distinguishes planned and flown paths. Replay E2E checks mode, animation, pause and playable MP4 export. Grayscale interpretation remains open. |
| 6. Stale data | The disconnected E2E test waits for both the connection warning and the map age. App unit tests cover stale data. |
| 7. Confirmation and undo | Grounding and undo pass in Chromium. The API test covers cancellation and undo. Verify the full 10 s window and critical cancellation in operator sessions. |
| 8. Research controls | App tests check algorithm visibility. The API also checks research mode. |
| 9. Accessibility | With reduced motion enabled, the SAR-01 warning stayed visible under Chromium protanopia, deuteranopia and tritanopia emulation in both themes at 1366×768. This spot check leaves other states, map readability and full WCAG 2.2 AA verification open. |
| 10. Keyboard and touch | Tab focus test and both tablet touch-target measurements pass. A full keyboard-only walkthrough remains open. |
| 11. Motion | `console.css` includes reduced-motion overrides. Flash frequency needs manual verification. |
| 12. Numeric stability | Tabular numerals are enabled. Check layout shift with a live clock and long IDs. |
| 13–14. Performance | [Local results](../../../proof/perf/integration.json) from the 1366×768 headless Chromium suite. All three in-page budgets passed. See measurement limits below. |
| 15. Styling | CI searches frontend and figure sources for colour codes and CSS dimensions outside the design system. The map atlas lives under `design/`. The check does not cover every numeric drawing constant or inline declaration. |

## Measurement limits

The 10 s samples counted 47.7 animation callbacks/s live, 60.1 on the nominal
fixture and 54.8 at 40 UAVs and 200 tasks. First fleet rows appeared in
963, 1025 and 948 ms respectively. Browser callbacks measure rendering capacity.
The live stream delivered 3.0 messages/s during this sample against a 5 Hz target.
This browser sample predates the pad and stream timing fixes.

A separate local WebSocket measurement used 13 UAVs on the default live run,
at normal speed for 65 s. The API used to sleep a full period after building and
sending the frame. Counting that work toward the same period raised throughput
after the first 10 s from 4.64 to 5.01 messages/s (256 vs 276 messages over
about 55 s). Including startup, rates were 4.43 and 4.77 messages/s. The
longest gap after the fix was 3.38 s during startup. This measures API delivery,
not screen paints. Repeat on representative hardware before final sign-off.

## Reproduction

From `frontend/`, run `npm run test:e2e`. Run the other suites sequentially
with `npx playwright test -c playwright.<suite>.config.ts` for `visual`, `tablet`,
`wall`, `perf` and `replay`. They share the build directory. Replay needs a
saved run. Set `REPLAY_RUNS` to its parent directory. Tablet writes proof files,
and `PERF_RESULTS` selects the performance JSON filename under `proof/perf/`.

The [operator protocol](operator-checks.md) requires real participants.
No attempts have been recorded. The [initial audit](critique-audit-1.md)
also needs a final live review.
