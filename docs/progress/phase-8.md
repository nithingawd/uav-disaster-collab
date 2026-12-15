# Phase 8: Ops Console and Report Figures

## 8B integration, 2026-12-15

The console, tablet and wall layouts, replay export, design tokens and report
figures are implemented. **Acceptance is still open.** See the
[15-item checklist](../design/reviews/non-negotiables.md) and the
[participant protocol](../design/reviews/operator-checks.md).

- The frontend CI job now installs the locked Python backend for Playwright.
  Performance and replay previews explicitly bind their IPv4 readiness address.
- The add-task test verifies the HTTP 201 response, pending state and the same
  task ID after Play. The stale-state test requires the disconnected warning
  and map age. Browser startup waits for the first state. The performance
  suite independently retains its 3 s initial-state limit.
- Local frontend checks passed for type checking, formatting, build, 37 unit
  tests, 5 console checks, 23 tablet checks, 4 wall checks, 2 replay checks
  and 3 performance cases. Wall proof capture is opt-in. ESLint reported four
  Fast Refresh warnings. Impeccable detect returned an empty list.
- Run the Linux Chromium fixture comparisons with
  `cd frontend && npx playwright test -c playwright.visual.config.ts`.
  All seven Linux comparisons passed. The suite fixes wall time in the browser and stream for deterministic
  screenshots while retaining the disconnected fixture's age.
- Python CI selection before ADR 0025 passed 633 tests with 76 slow deselected.
  After ADR 0025 the two affected unit files passed 21 tests. Ruff and mypy
  passed. See [Phase 6](phase-6.md) for the targeted simulation checks.
- The Phase 7 scripted-event latency and churn test passed. The four Phase 6
  regression cases passed on the fixed engine. Generating figures from those
  diagnostic runs produced 12 PDF/PNG pairs and a contact sheet. This was a
  rendering check only.
- The seed 1 default replay had no collisions, invalid plans or depletions.
  HEAVY-03 was inside FIRE-02 when it appeared at 600 s. Nine hazard ticks
  preceded its simulated random failure at 609 s. There was one reserve
  violation. These observations still need review.
- All 37 API tests passed after the alert, stream pacing and replay fixes. See the
  checklist for measured delivery rates and the remaining startup gap.
- In the default seed 42 run, priority-5 search task SAR-01 was still pending
  30 simulated seconds after release. At initial allocation all six scouts and
  both VTOLs failed the battery reserve check for the full sweep, including
  the planner's full-pack check from the nearest station. SCOUT-01 would
  finish with 48.0 Wh against a required 72.9 Wh. The planner and scenario
  are unchanged.
- Acknowledging SAR-01 at 30 s used to produce another alert at 31 s.
  Acknowledgement now silences the same continuous condition until it clears.
  In Chromium, keyboard acknowledgement at 39 s left one acknowledged alert
  and a pending task at 67 s. A regression test covers a new occurrence
  after the task priority drops and rises again. Repeated warnings for one
  condition share a single outstanding alert until acknowledgement.
- The timeline and event log use [event jumps](../decisions/0026-replay-event-jumps.md).
  A Chromium keyboard jump to the seed 1 SCOUT-03 failure at 2100 s paused at
  2101 s with the UAV failed and its alert present. This is a functional check,
  not a timed operator attempt.
- Pending work includes real operator sessions, accessibility verification,
  cold-start latency analysis, and fresh multi-seed reports. Existing
  figures use the historical data. The Phase 5 and 6 aggregates have not
  been recomputed after the simulator fixes.

The following sections record the 8A handoff on 2026-12-02.

## 8A: What was built

Contracts are in ADR 0024 (token paths, stream key order, figure data). No visual
decisions were made. The console is an unstyled placeholder, and the figures use
Matplotlib defaults until `frontend/src/design/tokens.json` exists.

| 8A task | Built | Main files |
|---|---|---|
| 1. FastAPI service | Every PRD 9.13 endpoint, `WS /stream` deltas (5 Hz default), sim control, replay from `runs/<id>`, operator actions with a 10 s undo window. `uavsim dashboard` starts the API and the Vite dev server. `uavsim openapi` writes the schema. Deltas now carry a collection's key order when it changes (ADR 0024). | `api/server.py`, `api/stream.py`, `api/sim_control.py`, `cli.py` |
| 2. TS client and frontend state | Types generated from OpenAPI (`npm run gen:api`), `openapi-fetch` client, an external store. The store applies deltas, reconnects with backoff, resyncs on a sequence gap, and tracks data age and staleness. It also holds the selection (linked highlighting), layer toggles, add-task mode and undoable actions. | `frontend/src/api/`, `frontend/src/state/` |
| 3. Map layers | deck.gl (orthographic, local metres) layers for buildings, collapsed zones, fire, flood, NFZs, wind, comm links, stations, planned routes, flown tracks, tasks and task areas, UAVs. They are pickable and highlight the selection. | `frontend/src/map/` |
| 4. Operator actions | Add a task by map click or typed x/y (US-01). Change priority, cancel. Ground or release a UAV (US-05). Acknowledge alerts, undo. Play, pause, speed, seek, jump to an event, load a past run (US-08). Algorithm switching is shown in research mode only. | `frontend/src/views/` |
| Views | Fleet (SoC Wh and %, reserve, SoC at plan end, next charge and ETA), tasks (deadline risk), energy (stations, reservations, fleet budget), mission (clock, KPIs, coordination per comm component), alerts (always mounted until acknowledged), event log, plan diff, connection status (data age, stale flag). | `frontend/src/views/` |
| 5. Figure content | KPI bars with 95 % CI, SoC traces with reserve floors, activity Gantt (task, transit, charging, queue), station occupancy and queue, critical response-time CDF, Pareto (PWC vs energy per task), scalability curves. `uavsim figures <exp_dir>` writes them all from an experiment directory. | `viz/plots.py`, `cli.py` |
| 5. Token converter | `tokens.json` (plain or DTCG values) to rcParams, semantic colours and an `.mplstyle` file. Tested with a dummy token file. | `viz/style.py` |
| 6. Design fixtures | nominal, 40-UAV / 200-task stress, all stations busy, comm blackout, UAV failure, empty, disconnected. Served by `GET /state?fixture=`, `WS /stream?fixture=`, and `?fixture=<name>` in the console URL. | `api/fixtures.py` |

PRD 21.4 behaviour that 8A implements (8B decides how it looks):
- Alerts stay listed until acknowledged and are mounted in every view (item 1).
- SoC is always a number, with the reserve next to it (item 4).
- Stale or disconnected data is marked with its age (item 6).
- Ground and cancel ask for confirmation and can be undone within 10 s (item 7).
- Algorithm switching only in research mode (item 8).
- Every operator function uses native controls and works from the keyboard (item 10).

## 8A: Evidence

- **Live stream check** (`uavsim dashboard --no-frontend`, sim at 50x speed): the frontend
  reducer (`src/state/delta.ts`, run by Node) applied 19 messages, including an
  operator-added task (201) and a grounding (200, 10 s undo window). The result was equal,
  field for field, to a fresh full state. Before the key-order fix it differed only in task
  order (ADR 0024).
- **Figures**: `uavsim figures reports/phase7/replanning` writes 11 figures in 2.6 s. The
  activity Gantt also confirmed the Phase 7 outage fix. In the newest seed-1 run no UAV
  queues at S1 through its outage. The old run in the same folder still did.
- **Frontend**: `npm run typecheck`, `npm run lint`, `prettier --check` clean.
  `npm test`: 16 passed (delta reducer incl. key order and sequence gaps, layer binding
  and highlighting, App: fleet and SoC numbers, research-only algorithm switch, stale
  marking, alerts and selection, ground confirmation and undo). `npm run build` succeeds.
- **Python**: `ruff check`, `ruff format --check` and `mypy src/uavsim` clean.
  New tests: `tests/unit/viz/test_style.py` (5), `tests/unit/viz/test_report_figures.py`
  (7), `tests/unit/api/test_server.py` (Differ key order), `tests/unit/test_cli.py`
  (`openapi`, `figures`), `tests/unit/metrics/test_kpis.py` (response-time list).
  `pytest -m "not slow"`: 614 passed (76 slow deselected) in 3 min 11 s.
- **Browser (Chromium, Playwright)**: `npm run test:e2e` 5 passed against the real API
  and the built console. Covered: the nominal fixture streams into the fleet (13 rows)
  and task (40 rows) views, the WebGL map renders, the disconnected fixture is marked
  stale. In a live session, a task added by clicking the map appears (US-01), and
  grounding asks for confirmation, applies, and is undone (US-05). The first run found a
  bug that jsdom could not: deck.gl's full-page canvas covered the page and blocked every
  control. Fixed with a bounded map box (`frontend/src/design/placeholder.ts`, ADR 0024).
- **Style literals**: no colour, size, inline style or class name in `frontend/src`
  outside `frontend/src/design/` (grep). `design/` holds only the map-box placeholder.

## Deviations from the PRD

- 8A.3 names MapLibre/deck.gl. Only deck.gl is used, in local metres with no basemap,
  because the simulator has no geographic coordinates. 8B can add a basemap layer.
- `uavsim replay --export mp4` (8B.13) is not part of 8A.

## Open issues at the 8A handoff

1. **`npx impeccable detect` not run.** The package is not installed locally, and
   fetching it with `npx --yes` was blocked in this session. A manual grep found no style
   literals. Run `npx impeccable detect --fast --json frontend/` before 8B.
2. **A task added while the sim is paused stays invisible until Play.** The API queues
   it as a `TASK_ARRIVAL` event for the next tick, while grounding applies at once. The
   console shows nothing in between. A UX question for 8B (show it as "submitted").
3. **Bundle size.** The production bundle is over 500 kB (deck.gl). The ≤ 3 s initial
   load (PRD 21.4 item 13) belongs to 8B `optimize`.
4. **Old experiments lack the new summary fields** (response times, reserve floors), so
   their figures skip the CDF and the reserve lines. Rerun them to get both.
5. **Figures use colour only** to tell series apart until tokens exist. PRD 21.4 item 3
   (not colour alone) is for 8B (tokens can add hatches and markers).
