# UAV Ops Console — frontend redesign

## Start here with Impeccable

> Use $impeccable to shape the UAV Ops Console using frontend_redesign.md as the agreed product brief. Read PRODUCT.md, DESIGN.md, AGENT.md and docs/PRD.md §§ 21.4–21.6. Inspect the current working tree, including uncommitted changes. Start with the launcher → scenario builder → live mission → debrief flow. Show the proposed laptop layout and state transitions at the shape review. After approval, implement and verify each milestone below, including the backend work needed for real interactions. Preserve existing operator, tablet, wall and replay capabilities.

**Success test.** An examiner chooses a fleet and places emergencies on the map. The presenter launches a fresh mission, shows the first assignments, adds a priority job, inspects a replan, opens results, compares planners on matched inputs, replays an earlier earthquake and starts another live mission. The terminal stays closed throughout.

This is an implementation plan. Items described as proposed still need to be built.

## Product and launch contract

The primary audience is a presenter operating a laptop in front of a panel. Operators need a reliable live map. Researchers need traceable comparisons. Use Impeccable’s **Operate** mode for interactive screens and **Read** for reports.

- Start the local Python service and web app once. Make the normal dashboard entry point sufficient for the full local demo. Offer a desktop shortcut for a completely terminal-free start. The browser still needs the local service.
- Open **Home** with no mission playing automatically. Preserve direct replay, fixture, wall and export entry points. No repeated commands, flags, paths, YAML edits or process restarts for any workflow below.
- Surface research features in the local demo through an explicit **Research** workspace. Keep backend authorization for algorithm changes. Ordinary operator sessions retain their existing restrictions. A client toggle alone cannot grant access.
- Keep one active interactive mission. Navigation leaves it intact. Show mode, clock, connection status, open alerts and **Return to mission** across screens. Confirm before replacing unsaved work. Offer **Save and continue**, **Discard** and **Cancel**. A failed load keeps the original session usable.
- Treat scenario, run and replay as separate concepts. A scenario contains editable inputs. A run records one execution. Replay reconstructs a past run. **Run again** creates a new live session from a copy.

## Navigation and composition

Use a compact, collapsible left rail on laptop. Keep the current map dominant in Mission Control. The secondary inspector can expand for detailed Fleet, Tasks, Energy and Replans views without losing the selected drone, task or timeline position. Use real navigable destinations with Back, reload and keyboard support.

| Destination | Main question | Primary action |
|---|---|---|
| Home | What can I launch or resume? | Create mission |
| Scenario Builder | Which jobs, aircraft and conditions are we testing? | Start live mission |
| Mission Control | What is happening and what needs intervention? | Inspect or add a task |
| Compare | How did each planner handle these jobs? | Run comparison |
| History | Which earlier execution do I want? | Replay or run again |
| Research | What did the larger studies establish? | Explore a study |
| Debrief, reached from a run | What was completed, missed and learned? | Compare this scenario |

### 1. Home and saved missions

Make **New mission**, **Open saved run** and **Compare algorithms** available immediately. Pair the selected scenario’s map preview with a compact summary of fleet, workload, duration and planner. Below it, show searchable recent runs with human-readable names, date, seed, planner, task count, completion and status. Show the selected run’s actual KPIs before loading it.

Offer the existing earthquake and flood mission, controlled assessment workload, and a blank custom workload on a valid base map. Add blackout and failure presets after validating the underlying event configurations. Discover local runs dynamically. Include the four Assessment 17 runs when available. Keep a usable empty state on a clean checkout. Explain missing or incompatible files per row.

### 2. Scenario Builder

Use a setup column beside a large interactive map. Keep **Start live mission** and **Compare this scenario** accessible without scrolling through advanced settings.

- Select a template or duplicate a saved configuration. Edit mission name, simulated duration, seed, fleet counts by supported aircraft class, job count and algorithm. Offer readable algorithm names with a one-line explanation. Populate choices and bounds from backend capabilities.
- Generate jobs once and preview them. Allow click or keyboard coordinate entry to add, move, edit and remove jobs. Support priority, release time, deadline and type-specific fields such as pickup, payload or search area. Preserve manual edits until the user explicitly regenerates.
- Validate map bounds, times, quantities, aircraft capabilities and required fields on the server. Distinguish malformed inputs from valid but difficult missions. Explain likely unserviceable tasks before launch. Do not silently reduce the workload.
- Save and reopen named scenarios. Freeze the resolved job list, map seed, fleet, station settings, scripted events, duration and policies at launch. Later edits create a new revision.
- In a later pass expose supported station outages, communication blackouts, hazards and aircraft failures with location, start and duration where applicable. Avoid controls for events the engine cannot execute.

### 3. Mission Control and debrief

Reuse the current deck.gl map, routes, time strip, alerts, course inspector, operator controls and stream. Expose **Live**, **Replay** and **Paused** clearly. Show simulated time, requested speed and measured initial planning time separately. During startup show meaningful stages such as building the world, computing assignments and awaiting the first plan. Mark an empty initial workload as waiting for jobs.

Keep **Add task** prominent in live mode. Let the presenter follow a task from assignment to route, battery projection and completion. A replan should explain its trigger, changed assignments and affected aircraft. Group recurring advisories, preserve alert history and keep critical risks visible. Acknowledgement and resolution are distinct.

On completion show a debrief with completed/released counts, expired and unfinished jobs, priority-weighted completion, deadline satisfaction, energy per completed task, response time and safety events. Show units, denominator and missing values explicitly. Include per-job outcomes, a timeline, **Replay**, **Edit a copy**, **Compare** and downloadable results. Save the completed run automatically. Show a retry action if saving fails. Mark stopped missions as partial.

### 4. Compare algorithms

Start from a builder revision, saved run or completed mission. Default to Energy-Aware Insertion versus Greedy Nearest. Offer Rolling Hungarian, Sequential Auction, Insertion + ALNS and Energy-Aware CBBA where compatible. Keep the joint-versus-decoupled policy study separate.

1. Display the common inputs and what varies. Freeze one workload for every algorithm. Keep routing, charging and coordination fixed for allocator-only tests. Show a warning or block incompatible combinations.
2. Run independent headless executions in the background. Start sequentially to protect live controls. Show queued, running, completed, failed and cancelled states per algorithm. Support cancellation, retry and reopening results. Never replace the interactive session to perform a benchmark.
3. Show aligned horizontal bars and an accessible numeric table. Include jobs completed, weighted completion, critical response, Wh per completed job, deadline rate, safety events, initial planning time and total compute time. Label direction and units. Show critical jobs started out of released alongside response time.
4. Select a job to compare assigned drone, planned route, actual start, completion and missed deadline across runs. Reuse one map with a planner selector first. Synchronized maps can follow later.
5. For exact job matching use the same explicit job list and scripted inputs. Distinguish emergent follow-up work from initial jobs. A shared seed alone cannot guarantee identical downstream events. For live edits, explicitly offer the original workload or a recorded intervention schedule where supported. Label any exclusions.

### 5. History and Research

History filters by scenario, date, planner, seed and outcome. Each run opens a debrief with **Replay** and **Start live copy**. Preserve the original result. Replay currently re-simulates saved configuration. Record timed operator inputs for reproducibility or disclose when they cannot be reconstructed. Keep historical metrics separate from newly computed values.

Research reads the existing report data. Lead with E1 allocation, E2 charging, E3 joint planning and E5 scalability. Link to the remaining studies, sample sizes, assumptions and limitations. Use [the study index](reports/summary.md) and study CSVs. Keep individual demonstrations distinct from 30-seed means. Include adverse results and safety events.

## Visual direction for Impeccable

Build on the existing Coastal Survey design language and local tokens. Keep the console recognisable. Use the city map, selected routes and real experiment plots as the main visuals. Give the laptop presenter a clear hierarchy at projector distance. Preserve high-contrast light and dark modes, consistent typography, tabular numerals and reserved warning colours. Pair status colour with text and icons. Avoid ornamental dashboards and repeated tile grids.

Design and inspect at 1366×768 laptop, 1024×768 touch tablet and 2560 px wall width. Collapse setup into a drawer on smaller screens. Preserve the dedicated wall view. Cover visible focus, keyboard map alternatives, reduced motion, screen-reader announcements, long run names, empty history, disconnected streams, stale data, backend errors and slow computations. Record approved visual changes in DESIGN.md and shared design tokens.

## Engineering handoff

| Existing implementation | Required change |
|---|---|
| [CLI](src/uavsim/cli.py), [FastAPI server](src/uavsim/api/server.py), [session](src/uavsim/api/sim_control.py) | Make a single startup sufficient. Add validated scenario preview, create, save, load and fresh live-session replacement. Keep the current session until its replacement succeeds. |
| [Experiment generator](src/uavsim/experiments/sweep.py), [runner](src/uavsim/sim/runner.py), [writer](src/uavsim/logging/writer.py) | Reuse seeded generation, registered planners and existing run artifacts. Persist resolved inputs and timed actions. Add comparison job status and cancellation. |
| [API schemas](src/uavsim/api/schemas.py), [client](frontend/src/api/client.ts) | Extend typed contracts and regenerate OpenAPI and TypeScript definitions. Use opaque IDs, server-owned storage roots and validated fields. Never accept arbitrary filesystem paths or shell commands. |
| [App](frontend/src/App.tsx), [store](frontend/src/state/store.ts), [top bar](frontend/src/views/TopBar.tsx) | Move the existing saved-run picker and research controls into discoverable workflows. On session change refresh world geometry, full state, event history and selection together. Discard stale updates. |
| [Map](frontend/src/map/MapView.tsx), [views](frontend/src/views), [design](frontend/src/design) | Reuse rendering and operator interactions. Keep builder drafts separate from live actions. Use existing D3 scales and shared tokens for comparisons. |

## Delivery order and acceptance gates

1. **Launch and switch.** From a single startup, open History, load a saved earthquake, return to Home and launch a different live assessment without restarting. Verify Back, refresh, cancel and failed-load recovery.
2. **Create and finish.** Enter a custom fleet, seed, duration and job count. Place an emergency manually. Start, inspect an assignment, add another task, view replanning, finish, save and reopen results. This is the minimum live demo.
3. **Compare.** Run two planners on a frozen workload, then four. Assert identical initial job IDs, coordinates, priorities, release times and deadlines. Verify the UI against saved summaries. Test cancellation, partial failure and missing metrics.
4. **Present evidence.** Add study charts, named scenarios, event editing and richer inspector views. Preserve existing replay export. Defer synchronized multi-map playback until the core flow passes.
5. **Rehearse.** Run backend tests, frontend lint, typecheck, unit tests, build and Playwright flows. Inspect real rendered screens at the target sizes. Check the demo offline using local assets. Capture the measured time to first assignment and end-to-end compute time separately. Record any unmet checks.

### Local rehearsal reference

The four locally saved `assessment_17` runs use seed 73, 13 aircraft, 17 assessment jobs and a 15-minute simulated horizon. Greedy completed 15 jobs. Hungarian, Auction and Energy-Aware Insertion completed 17. Confirm values from saved summaries at runtime. These local artifacts may be absent on another machine.

For the panel, invite a new workload first. Show how quickly the first decision appears, then use the completed comparison to explain trade-offs. If the panel has little time, open an explicitly labelled saved result. Never promise fixed latency for arbitrary workloads.
