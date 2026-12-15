# Phase 8 integration checks

2026-12-15. PRD §21.4. The gate remains open. A passing automated check
covers only the behaviour described here.

| Item | Evidence and remaining work |
|---|---|
| 1. Alert visibility and persistence | `test_alerts_persist_until_acknowledged`, App alert ordering tests, tablet tab checks and wall band test. Exercise acknowledgement of all six alert types with operators. |
| 2. Semantic consistency | `DESIGN.md` defines the alert and course inks. Review all states in both themes with the figures. |
| 3. Non-colour cues | The atlas defines patterns and marker shapes, the map uses risk rings, and the fleet table uses text. Grayscale operator task 5 remains open. |
| 4. Battery and reserve | App tests check numeric values and reserves. The wall suite checks numeric charge ordering and visibility. |
| 5. Paths and modes | The legend distinguishes planned and flown paths. Replay E2E checks mode, animation, pause and playable MP4 export. Grayscale interpretation remains open. |
| 6. Stale data | The disconnected E2E test waits for both the connection warning and the map age. App unit tests cover stale data. |
| 7. Confirmation and undo | Grounding and undo pass in Chromium. The API test covers cancellation and undo. Verify the full 10 s window and critical cancellation in operator sessions. |
| 8. Research controls | App tests check algorithm visibility. The API also checks research mode. |
| 9. Accessibility | WCAG 2.2 AA and colour-vision simulations for both themes remain unverified. A clean design scan alone cannot establish compliance. |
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
Repeat on representative hardware under controlled load before claiming sustained
live updates. The sample was taken during integration, before the pad fix.

## Reproduction

From `frontend/`, run `npm run test:e2e`. Run the other suites sequentially
with `npx playwright test -c playwright.<suite>.config.ts` for `visual`, `tablet`,
`wall`, `perf` and `replay`. They share the build directory. Replay needs a
saved run. Set `REPLAY_RUNS` to its parent directory. Tablet writes proof files,
and `PERF_RESULTS` selects the performance JSON filename under `proof/perf/`.

The [operator protocol](operator-checks.md) requires real participants.
No attempts have been recorded. The [initial audit](critique-audit-1.md)
also needs a final live review.
