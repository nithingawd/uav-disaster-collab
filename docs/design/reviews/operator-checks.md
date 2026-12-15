# Operator task checks (PRD 21.6)

Status: **kit prepared, checks not run** (they need real participants). Results go in the
table at the end. Failures go back through `critique` → fix (PRD 21.6).

## Pass rule

A task passes when **at least 4 of 5 participants** complete it within its time limit
unaided. A solo project may instead use the developer plus 2 reviewers who did not build
the console (all 3 must pass). Record every attempt, including failures.

## Participants

- People unfamiliar with this build. Note their background: none, gaming/maps, GIS,
  aviation, emergency services.
- No briefing beyond the session script below. Don't point at the screen during a task.

## Setup checklist (per session)

1. A laptop at 1366×768 or larger, the console in Chromium at 100 % zoom, dark theme
   (the default).
2. From the repository root, run `uv run uavsim run --seed 1 --validate-plans`
   once to prepare the task 7 replay. The default config uses seed 42. Use the
   saved config for the live session too. Replace `<run_id>` with the directory
   name printed by that command.

   ```bash
   uv run uavsim dashboard --config "runs/<run_id>/config.yaml"
   ```
3. For tasks 1–6, use the live session. Move the clock to the stated mission time with
   Play and speed (or prepare a replay at that time).
4. Reset between participants: reload the page and restart the API.
5. Stopwatch. Screen recording with the participant's consent.
6. Print the [task 5 grayscale image](../../../proof/replay/operator-task-5-grayscale.png).
   It shows the seed 1 replay at T+00:20:00 with VTOL-01 selected. Chromium
   captured it in light mode at 1366×768 with achromatopsia emulation.

## Session script (read aloud)

> "This is an operations console for a fleet of drones after an earthquake. I'll ask you
> to find or do a few things. Work as you would normally; say out loud what you are looking
> at. I'll time each task. There are no wrong answers; we are testing the screen, not you."

## Tasks

| # | Task (read aloud exactly) | Start state | Success criterion | Limit |
|---|---|---|---|---|
| 1 | "Which drone has the lowest battery right now, and where will it charge next?" | Live, T+00:30:00, Fleet tab | Names the lowest-SoC UAV **and** its next charge station | 5 s |
| 2 | "Is any critical task currently not assigned to a drone?" | Live, a moment with ≥ 1 unassigned priority-5 task (default scenario around T+00:00:30) | Answers yes **and** names the task, or no when none is unassigned | 3 s |
| 3 | "Station S1 just went offline. Which drones were rerouted because of it?" | Live, just after the scripted S1 outage (T+00:30:00) | Names every UAV whose plan was changed by the outage (Replans tab or course cards) | 15 s |
| 4 | "Add a priority-5 delivery task at this location." (point at a map spot once, then stop pointing) | Live, any time, running | Task created with type DELIVERY, priority 5, within ~200 m of the spot; visible as submitted or in Tasks | 20 s |
| 5 | "On this printout, which lines are planned routes and which are flown paths?" | Printed grayscale screenshot | Correctly identifies planned (dashed) vs flown (solid), including the selected course | 5 s |
| 6 | While the participant reads the Fleet table (ask: "Read me the battery of SCOUT-05"), the scripted SCOUT-03 failure fires at T+00:35:00. Ask nothing; note when they notice. | Live at T+00:34:50, speed 1, Fleet tab | Participant notices the new alert without prompting | 2 s |
| 7 | "In this replay, jump to the moment a drone failed and tell me which tasks it had were reassigned." | Replay of a saved run, from T+00:00:00 (the failure is SCOUT-03 at T+00:35:00) | Reaches the UAV-failure event (Mission tab event log → Jump, or time strip) and names the reassigned tasks (Replans tab) | 20 s |

## Observation sheet (copy one per participant)

| Field | Value |
|---|---|
| Participant id | P_ |
| Background | |
| Date, device, theme | |

| # | Time (s) | Completed? | Path taken (tabs/clicks) | Hesitations / wrong turns | Quote |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |
| 5 | | | | | |
| 6 | | | | | |
| 7 | | | | | |

After the session, ask: "What was hardest to find?" and "Was anything unclear or
misleading?". Note the answers verbatim.

## Results

| # | Task | Passes / participants | Median time | Verdict | Follow-up |
|---|---|---|---|---|---|
| 1 | Lowest SoC + next charge | – | – | not run | |
| 2 | Critical task unassigned | – | – | not run | |
| 3 | Rerouted after S1 outage | – | – | not run | |
| 4 | Add priority-5 delivery | – | – | not run | |
| 5 | Planned vs flown in grayscale | – | – | not run | |
| 6 | Notice alert from fleet table | – | – | not run | |
| 7 | Replay: jump to failure, reassigned tasks | – | – | not run | |

## Design support for each task (what the console offers)

1. The Fleet tab's "SoC" header sorts lowest first. The Next charge column shows the
   station and ETA.
2. Unassigned priority-5 tasks are labelled "UNASSIGNED" in red on the map and sorted first
   in the Tasks tab. The "Critical task unassigned" alert is pinned.
3. The "Station offline" alert's Show button. The Replans tab lists each cycle's changed
   assignments with the reason ("station state changed").
4. The Add task tool on the map: tap the map, then the form (priority preset 5) → Add task.
   A "submitted" note shows until the task arrives.
5. Line form, not colour: flown = solid, planned = dashed, the selected course = thick
   dashed purple with numbered circles. A legend sits on the map.
6. The alert stack is pinned above every tab, with a red frame, an icon and text. The top
   bar alert count changes.
7. The Mission tab event log has a Jump button in replay. The time strip marks events by
   shape (failure = ×). The Replans tab shows the reassignment.
