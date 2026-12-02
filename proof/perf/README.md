# Console rendering budget (PRD 21.4 item 13)

Spec: `frontend/tests/perf/perf.spec.ts`, config `frontend/playwright.perf.config.ts`
(API 8500, preview 4223, one worker, 1366x768, headless Chromium).

```
cd frontend
UAVSIM=/abs/path/.venv/bin/uavsim npx playwright test -c playwright.perf.config.ts
```

Per case, after the first state is on screen, a UAV is selected (adds the course layers) and a
10 s window counts `requestAnimationFrame` callbacks (the frames the page could paint), WebGL2
`clear()` calls (deck.gl redraw passes, the collision-filter pass included), stream messages
and long tasks (> 50 ms). `firstStateMs` is page time from navigation start to the first fleet
row in the DOM (MutationObserver); `firstStateWithRunnerMs` adds Playwright's own overhead
(context start, polling) and is not the page's load.

Machine: AMD Ryzen 7 7840HS / Radeon 780M, 16 threads, headless Chromium. Results:
`results.json` (this branch), `baseline-85ea199.json` (phase-8b head before the fixes).

| case | budget | FPS (rAF) | redraw passes/s | stream msg/s | first state | long tasks in window (max) |
|---|---|---|---|---|---|---|
| nominal live (13 UAVs, playing) | >= 5 FPS, load <= 3 s | 51.2 | 10.0 | 4.7 | 796 ms | 1 (705 ms) |
| nominal fixture (13 UAVs) | >= 5 FPS | 58.0 | 10.0 | 4.9 | 166 ms | 1 (369 ms) |
| stress_40 (40 UAVs / 200 tasks) | >= 2 FPS | 57.8 | 9.8 | 4.8 | 179 ms | 1 (377 ms) |

Baseline (85ea199): nominal live 54.6 FPS, 3 long tasks (max 518 ms, total 624 ms); nominal
fixture 58.8 FPS; stress_40 58.9 FPS, first state 180 ms.

Reading:

- Every case is an order of magnitude inside the budget on this machine, before and after.
  The 5 Hz re-tessellation of ~5,600 buildings (fixed here: building arrays memoised per
  `world`, hazard/task subsets memoised per stream collection, MapView subscribes per field)
  did not show in rAF FPS on this fast CPU; on the live run it shows as fewer long tasks
  (3 -> 1). It matters on the mid-range laptop the PRD names, which this run does not have.
- The one long task left in each window is the selection click (course layers, collision
  filter's first collision-map pass); it is a single stall, not a per-tick cost.
- Both counts are about twice the 5 Hz stream rate in redraw passes (main pass + collision
  pass), so deck.gl redraws only when data changes, not every animation frame.
