# UAV Ops Console redesign

Shape proposal for approval. [Frontend product brief](../../../frontend_redesign.md) · [Product](../../../PRODUCT.md) · [Coastal Survey design system](../../../DESIGN.md) · [PRD §§ 21.4–21.6](../../PRD.md#214-non-negotiables-impeccable-designs-within-these-verified-at-the-phase-8-gate)

## The demo the console must support

At 1366 × 768, a presenter gives an examiner control of the fleet mix and emergency locations. They launch the mission, find the first assignments, add a priority job, trace the replan, open the debrief, compare planners on matched inputs, replay an earlier earthquake and start a new live mission. One local service startup supports the entire sequence. A desktop shortcut opens the app and starts the service if needed. The terminal stays closed during the demo.

The workspace is designed for **Operate**. Research studies and the debrief narrative use **Read**, with the same navigation and data conventions. The presenter gets one clear action per screen. The operator always has a path to outstanding risks. The researcher can trace every displayed result to its run or study.

## Laptop layout

Use Coastal Survey throughout: the limestone survey map and fixed grid, blue-green controls, Barlow Semi Condensed with tabular numbers, and course blue for selection. Keep flown tracks solid, planned paths dashed, task boundaries dotted and warnings paired with icons and text. The first assignment is the focal moment. Selecting it connects the job, the UAV’s numbered route and projected energy after each stop. Use simulator geometry and existing experiment plots as the visuals.

A collapsed left rail gives Mission Control more map width. Expand it to show destination labels. The persistent top bar shows the active mission name, mode, clock, connection and data age. A pinned alert band surfaces active critical alerts and keeps overflow and acknowledgement within reach, including outside Mission Control. **Return to mission** resumes the mission view with its selection, map camera and tab. Viewed history and comparison runs show their own identity in the content heading, while the top bar still identifies the active mission.

```text
HOME
┌──────────────┬─────────────────────────────────────────────────────────┐
│ Destinations │ Active mission status and alerts, when applicable        │
├──────────────┼───────────────────────────────┬─────────────────────────┤
│ Home         │ New mission                   │ Selected scenario      │
│ Builder      │ Open saved run                │ Fleet · jobs · duration│
│ Mission      │ Compare algorithms            │ Seed · planner         │
│ Compare      │ Scenario map preview          │ Open in Builder        │
│ History      ├───────────────────────────────┴─────────────────────────┤
│ Research     │ Recent runs  [Search]       Selected run’s saved KPIs    │
└──────────────┴─────────────────────────────────────────────────────────┘

SCENARIO BUILDER
┌──────┬─────────────────────────┬───────────────────────────────────────┐
│ Rail │ Mission setup           │ Scenario map                         │
│      │ Template · name · seed  │ [Add job]  [Layers]  [Zoom]          │
│      │ Duration · fleet mix    │                                       │
│      │ Planner · Generate jobs │ Select a job to edit it              │
│      │ Jobs and validation     │ Job coordinates also editable by key │
│      ├─────────────────────────┴───────────────────────────────────────┤
│      │ Start live mission     Compare this scenario     Save scenario  │
└──────┴─────────────────────────────────────────────────────────────────┘

MISSION CONTROL
┌──────┬─────────────────────────────────────────────────────────────────┐
│ Rail │ Live or Replay · clock · connection · transport · speed         │
│      │ Pinned critical alerts and coverage status                      │
│      ├──────────────────────────────────────┬──────────────────────────┤
│      │ Add task · Layers · Zoom             │ Fleet Tasks Energy       │
│      │                                      │ Replans Mission          │
│      │ Map and selected course              │ Selection and next stop  │
│      │                                      │ Expand inspector         │
│      ├──────────────────────────────────────┴──────────────────────────┤
│      │ Mission timeline · events · alert onsets · replay scrubber      │
└──────┴─────────────────────────────────────────────────────────────────┘

DEBRIEF
┌──────┬─────────────────────────────────────────┬───────────────────────┐
│ Rail │ Run name · Completed or Partial          │ Replay                │
│      │ Completed / released · on time · energy  │ Edit a copy           │
│      │ Priority-weighted completion · safety   │ Compare this scenario │
│      │ Critical response and started / released │ Download results      │
│      ├─────────────────────────────────────────┴───────────────────────┤
│      │ Timeline and selectable per-job outcomes                        │
└──────┴──────────────────────────────────────────────────────────────────┘
```

At 1024 × 768 touch, collapse the rail, use a drawer for Builder settings and keep the existing landscape inspector drawer and portrait operations sheet. Keep the primary action and alerts outside scrolling panels. Provide 44 × 44 px touch targets. At 2560 px wall width, retain the dedicated view with the alert and coverage band, dominant map and fleet strip. Preserve direct fixture, wall, replay and MP4 export entry points.

## Destinations and interactions

| Destination | First viewport and primary action | Details and state handling |
| --- | --- | --- |
| **Home** `/` | New mission, Open saved run and Compare algorithms. The selected template shows a real map and its fleet, workload, duration and planner. | Open without autoplay. Offer earthquake and flood, controlled assessment and a blank workload on a valid map. Add blackout and failure presets after event validation. Search recent runs by name and show date, seed, planner, task count, completion and status. Show the selected run’s original KPIs before loading. A clean checkout offers the templates. A missing or incompatible artifact gets a reason on its row. |
| **Scenario Builder** `/builder` | Setup beside the map. Start live mission and Compare this scenario stay visible while editing. | Choose a template or duplicate a saved scenario. Edit name, seed, horizon, fleet counts by class, initial job count and planner. Use backend capabilities for bounds and readable planner descriptions. Generate once and preserve manual edits until Regenerate is confirmed. Add, move, edit and remove jobs via the map or coordinates. Include priority, release, deadline and applicable pickup, payload and search-area fields. Save and reopen named revisions. In a later pass expose supported outage, blackout, hazard and failure inputs. |
| **Mission Control** `/mission` | The existing deck.gl map leads. **Add task** stays prominent in live mode. The timeline, active risks and current session state remain visible as the inspector expands. | Preserve transport, speed, map layers, station queues, Fleet, Tasks, Energy, Replans, Mission KPIs, event history, acknowledgement, priority changes, grounding, release and supported undo. Show which critical jobs are unassigned. Keep lowest SoC and next charge easy to find. A selected job links its assignment, planned route, reserve projection and outcome. A replan shows its trigger, before/after assignees and affected UAVs and charge stops. Group repeated advisories with occurrence counts and history. Acknowledged and resolved each have their own status. |
| **Debrief** `/runs/:id` | Lead with completed/released, expired and unfinished jobs, then priority-weighted completion, deadline satisfaction, energy per completed job, response and safety events. | Include per-job actual start, completion and deadline outcome, a timeline, Replay, Edit a copy, Compare and downloadable results. Autosave terminal runs and offer Retry save on failure. Mark stopped runs Partial and show the observed horizon. Keep the final result available while a save is retried. |
| **Compare** `/compare` | Show the frozen common inputs above the planner choices. Default to Energy-Aware Insertion and Greedy Nearest. **Run comparison** starts the batch. | Offer Rolling Hungarian, Sequential Auction, Insertion + ALNS and Energy-Aware CBBA when compatible. Start from a revision or a run. Keep routing, charging and coordination fixed in allocator-only tests. Explain any incompatibility. Track each planner as queued, running, completed, failed or cancelled. Support cancellation, retry and reopening saved comparisons. Run one job at a time in the background while the live mission remains available. |
| **History** `/history` | Filter by scenario, date, planner, seed and outcome. Select a run to open its debrief. | Discover local runs dynamically, including the four Assessment 17 runs when available. **Replay** opens playback. **Start live copy** creates a fresh execution from the resolved scenario. Opening or copying preserves the original results. |
| **Research** `/research` | Lead with E1 allocation, E2 charging, E3 joint vs. decoupled and E5 scalability, with links to E4, E6 and E7. | Show real plots, paired sample sizes, conditions, uncertainty, limitations, adverse outcomes and safety events from study data. Identify single-run demonstrations and multi-seed results in their headings. Research tools are discoverable here. Changing a live planner or running protected research actions requires server-granted capability. |

Top-level destinations support Back, reload, direct links and keyboard navigation. Propose stable replay links keyed by run ID in addition to the current direct entry points. A run ID identifies stored execution results. A scenario revision identifies editable inputs. Starting from either a run or a replay creates a fresh live session from a copy.

## State transitions

| Before | Action or event | After and what the presenter sees |
| --- | --- | --- |
| Home, no mission | New mission or open a scenario | Builder opens a draft. Validation errors point to fields or map jobs. A valid, difficult workload gets a feasibility warning with a reason and can still launch. |
| Valid draft | Start live mission | Validate and freeze the resolved inputs. Show server-confirmed phases for world construction and initial assignment, followed by the first plan. A legitimate empty workload shows **Waiting for jobs**. Advance from **Starting** to **Live** with simulated time, requested speed and measured planning time in separate fields. |
| Starting | Launch fails or stalls | Name the last known phase. Preserve the draft, show any returned error and offer Retry. Keep the original mission usable. Only switch to the replacement after the server can supply its world and full state. |
| Live or paused | Navigate, reload, or run a background comparison | The server session keeps its mode and time. Reload restores from the server. Returning restores the same camera and selection when available. Back changes the viewed destination without running a mission command. |
| Live, running or paused | Add priority task | Place on map or enter coordinates, complete the short form and submit. Link the accepted job to its map and assignment. While paused, show **Submitted · applies on next tick** until the job arrives. A rejected action retains the form and explains the error. |
| Live or replay | Pause, play or change speed | **Live · Paused** or **Replay · Paused** keeps source and transport state distinct. Replay also supports event jumps, backward and forward scrubbing, and MP4 export. |
| Any active mission | Stale or disconnected stream | Show data age and mark positions and numbers as last known. Keep alerts visible. Reconnect using a fresh full state, and require a valid connection for commands. |
| Live | Horizon reached or stop confirmed | Show debrief and saving status. A stop produces a partial result. Retry saving the same execution if needed. A terminal run stays viewable from Mission Control and History once saved. |
| Active session or dirty draft | Load replay, start a live copy or launch another scenario | For affected unsaved work, offer **Save and continue**, **Discard** and **Cancel**. Saving a running mission preserves a partial snapshot. Cancel keeps current work. Prepare the candidate before replacing the original. On success refresh the world, state, event history, selection and pending requests as one session change. |
| Saved run | Open Debrief or Replay | Debrief reads the original artifacts. Replay discloses reconstruction from configuration. Apply recorded timed operator inputs where available and indicate when older interventions cannot be reconstructed. Keep historical KPIs associated with the saved result throughout. |

## Data and implementation handoff

- **Builder.** Use the existing scenario loader, seeded generators, registries and world model. Return preview geometry and the explicit resolved job list from the server. Validate bounds, times, quantities, class capabilities and task-specific fields server-side. Freeze the world/map seed, fleet, jobs with stable IDs, station settings, scripted events, duration and policies. Draft revisions and live actions have separate lifecycles. [Scenario loader](../../../src/uavsim/scenario/loader.py) · [Experiment sweep](../../../src/uavsim/experiments/sweep.py)
- **Session.** Reuse live operator endpoints and stream, course, alert and timeline components. Extend the server with idle, launch, stop and persistence support and explicit session identity. The current loader pauses the live session before replay construction, and client geometry refresh is keyed to replay run ID. Stage replacements before switching and match geometry, snapshots, deltas, plan and event responses to the current session so live-to-live changes cannot mix data. Record interventions in simulated time with deterministic ordering. Extend typed FastAPI contracts, regenerate OpenAPI and TypeScript, use opaque IDs with server-controlled storage roots and preserve backend authorization. [Server](../../../src/uavsim/api/server.py) · [Session](../../../src/uavsim/api/sim_control.py) · [Client store](../../../frontend/src/state/store.ts)
- **Results.** Read `summary.json` counts and KPIs plus recorded events, plans and ticks for supported detail. Show the units and denominator in the UI. Completion, weighted completion and deadline rates follow simulator definitions and disclose exclusions for cancelled or implicit jobs. Mean critical response is release-to-start for started priority-5 jobs, always paired with started/released counts. Record and label initial solver time, elapsed time from launch to the first assignment, and total compute time separately. Display **Unavailable** when evidence is missing and use zero for a recorded zero. [KPI definitions](../../../src/uavsim/metrics/kpis.py) · [Run writer](../../../src/uavsim/logging/writer.py)
- **Compare.** Run the existing simulator headlessly on one frozen explicit workload and identical scripted inputs. Label emergent follow-ups separately. When starting from a live run, offer the original workload or a recorded intervention schedule where supported and disclose exclusions. Show one aligned horizontal-bar group per metric, with units and direction, and a numeric table for completion, weighted completion, critical response, Wh per completed job, deadline rate, safety events, initial planning time and total compute time. Selecting a job opens its cross-run assignee, planned route, actual start, actual completion and missed deadline in one map with a planner selector. [Simulation runner](../../../src/uavsim/sim/runner.py)
- **Research.** Read the study index, manifests, CSVs and local figures. Carry the treatment, sample size and units into every chart. Keep the joint-versus-decoupled policy study in Research. [Study index](../../../reports/summary.md)

### Verified local example for History and Compare

The four saved Assessment 17 summaries report seed 73 and a 900 s horizon. Values below are rounded for display. A fresh install discovers whatever is available and calculates the display from those files.

| Planner | Completed / released | Weighted completion | Critical started / released | Mean critical response (s) | Energy (Wh / completed job) | On time / released |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Energy-Aware Insertion | 17 / 17 | 100% | 3 / 3 | 275.9 | 67.6 | 100% |
| Greedy Nearest | 15 / 17 | 85.4% | 2 / 3 | 169.9 | 138.2 | 88.2% |
| Rolling Hungarian | 17 / 17 | 100% | 3 / 3 | 306.4 | 118.9 | 100% |
| Sequential Auction | 17 / 17 | 100% | 3 / 3 | 385.5 | 63.9 | 100% |

## Delivery and acceptance

1. **Launch and switch.** Prove that one service startup supports Home → History → earthquake Replay → different live mission. Exercise Back, reload, direct links, all replacement choices and failed-load recovery. Verify the desktop shortcut and operator versus research permissions.
2. **Create and finish.** Use a custom fleet, seed, duration and job count, manually place an emergency, launch, follow an assignment, add a priority task, inspect a replan, finish and reopen the autosaved debrief. Verify empty workload, action failure, failed save and partial stop.
3. **Compare.** Run two planners, then four. Assert identical initial job IDs, positions, priorities, release times and deadlines, as well as common scripted inputs. Verify metrics and per-job evidence against artifacts. Exercise cancellation, retry, partial failure and missing metrics with live controls available.
4. **Present evidence.** Add named scenarios, supported event editing, richer inspector detail and study charts. Verify replay jumps and MP4 export. Synchronized multi-map playback follows the core flow.
5. **Rehearse.** Run backend tests and frontend lint, typecheck, unit tests, build and Playwright flows. Inspect 1366 × 768, 1024 × 768 and 2560 px wall with both themes, keyboard navigation, visible focus, screen-reader announcements, reduced motion and grayscale. Test offline assets and long names. Check ≥ 5 FPS at 13 UAVs, ≥ 2 FPS at 40 UAVs / 200 tasks, and ≤ 3 s local initial load. Measure first assignment and total compute independently. Run all seven timed PRD operator checks, including lowest SoC with next charge, unassigned critical jobs, S1 reroutes and the failure-event replay jump. [Operator acceptance checks](../../PRD.md#216-operator-task-checks-design-acceptance)

Proposed review decisions are the collapsed rail in Mission Control, persistent status when browsing results, separate Builder drafts and live sessions, and a single map with a planner selector in Compare. The proposal uses the current Coastal Survey tokens and existing renderers. Approved visual changes will be recorded in `DESIGN.md` and shared tokens during implementation.
