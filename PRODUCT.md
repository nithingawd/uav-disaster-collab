# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Set by the PRD (docs/PRD.md, Section 13): Vite + React + TypeScript console fed by a FastAPI service (REST + `WS /stream` at 5 Hz, OpenAPI-generated TS client). MapLibre GL JS / deck.gl render the map. The chart library is chosen during `shape`; it must allow full custom styling and keep up with updates at 5 FPS or more. Report figures are Matplotlib, styled only through `src/uavsim/viz/style.py` from `frontend/src/design/tokens.json`.

## Users

Register: product / operational tool. Not marketing, not a portfolio piece.

1. **Incident Commander.** Scans for "what's at risk right now?" and sets priorities. Often standing, glancing at a wall display from 2–4 m, interrupted constantly.
2. **UAV Fleet Operator.** Seated at a laptop for 6–12 h shifts, watching energy, charging queues and alerts, and stepping in now and then. High cognitive load, stress and fatigue, possibly at night in a dim tent or in harsh daylight.
3. **Researcher.** Compares algorithms in replay mode and exports figures for papers. Wants precision and calm.

Jobs, ranked:
1. Notice immediately when something needs a human: a critical task unassigned, a drone at risk of running out of energy, a drone failure, a station offline, a comm blackout, a replan failure.
2. Understand fleet energy at a glance: who is low, who is charging or queued, and whether the plan is energy-safe.
3. See which critical tasks are covered, by whom, and when they will start.
4. Understand what changed after a replan, and why.
5. Act quickly and safely: add a task, change a priority, ground or recall a drone, acknowledge an alert.
6. (Research mode) Compare runs and produce clean figures.

## Product Purpose

An academic research project. A simulation-first Python platform that jointly optimises routing, task allocation and energy management for a heterogeneous UAV fleet (5–40 drones) after an earthquake and flood. It ships with a live and replay web ops console and a reproducible experiment harness.

The console shows where every drone is, what it is doing, how much energy it has and what the planner intends next. It lets commanders inject and re-prioritise tasks. Success means the research claim (joint beats decoupled optimisation, experiment E3) is backed by reproducible experiments and clear figures, and the console passes the operator task checks in PRD Section 21.6.

The readers who judge the work are academic reviewers and examiners. The operator personas are the design target the console is evaluated against, not current customers.

## Positioning

Most planners optimise routing, allocation and energy separately. This one computes a single joint plan (assignments, 3D routes and charging schedule), guarantees energy feasibility with a reserve, replans continuously as the disaster evolves, and falls back from centralised to decentralised (CBBA) coordination when communication degrades. The console's job is to make that joint plan, and its energy safety, legible and trustworthy.

## Operating Context

- Modes: live operator mode, replay/analysis mode, and research/demo mode (the only mode where algorithm switching is allowed).
- Device classes, one codebase: command-centre wall display (≥ 2560 px, read from a distance), operator laptop (1366×768 minimum, mouse and keyboard), field tablet (1024×768, touch, outdoor glare).
- Lighting: night operations in dim tents and harsh daylight. Both a dark theme and a light/high-contrast theme are required.
- Scenario: a simulated 10 km × 10 km coastal city with collapsed zones, expanding floods, moving smoke plumes, no-fly zones, wind, degraded comms, two launch bases and three charging/swap stations (one mobile). Scripted events: new fires, CONFIRM tasks, urgent deliveries, station outage, UAV failure, flood expansion, NE comm blackout (PRD Section 3).
- Information priority: the map is the primary spatial truth. Alerts and at-risk items come before everything else. Nominal, healthy activity recedes. Calm when things are fine, unmistakable when they are not.
- Density: high but scannable. Progressive disclosure (selection reveals more); alerts are never hidden.
- Report figures: the same visual language as the console, tuned for print. Grayscale-safe, legible at single-column width, no chartjunk.

## Capabilities and Constraints

What must be shown and what operators can do is defined in PRD Section 9.12. The safety, accessibility and performance non-negotiables in PRD Section 21.4 bind every design decision:

- Safety alerts (battery-depletion risk, UAV failure, critical task unassigned, station offline, comm blackout, replan failure) persist until acknowledged, are visible from every view, and cannot be hidden by layer toggles or scrolling.
- One semantic encoding per meaning across map, tables and charts. The danger colour is never decoration or branding.
- Colour is never the only carrier of meaning.
- SoC always appears as a number (Wh or %) next to any graphic, with the reserve threshold visible.
- Planned vs. executed paths, and live vs. replay mode, are unambiguous at a glance, including in grayscale.
- Stale or disconnected data is marked with the age of the last update. Stale positions are never shown as live.
- Ground UAV and cancel critical task need confirmation and can be undone within 10 s where the sim allows it.
- Algorithm/mode switching only in research/demo mode.
- WCAG 2.2 AA in both themes. Status encodings stay distinguishable under protanopia, deuteranopia and tritanopia.
- Full keyboard operation with visible focus. Touch targets ≥ 44×44 px on tablet.
- Respect `prefers-reduced-motion`. No flashing above 3 Hz. Alert cues work without motion.
- Live numbers use tabular figures and cause no layout shift.
- ≥ 5 FPS at 13 UAVs, ≥ 2 FPS at 40 UAVs / 200 tasks on a mid-range laptop. Initial load ≤ 3 s on localhost. Visual effects never cost frame rate below these budgets.
- Styling values live only in `frontend/src/design/` and `src/uavsim/viz/style.py`.

Terminology: SoC (state of charge), reserve, PWC (priority-weighted completion), CBBA, task codes SURVEY / SAR / DELIVERY / RELAY / ASSESS / CONFIRM, UAV classes SCOUT / HEAVY / VTOL / RELAY, T+hh:mm:ss mission elapsed time. Full glossary in PRD Section 19.

Open decision: **the product name.** Until one is chosen, the UI and figures use a plain descriptive label ("Disaster Response UAV Ops Console" is the working title; `uavsim` is the package and CLI name).

## Brand Commitments

- Personality: calm, precise, trustworthy.
- Voice: plain, factual, operational. Short labels, imperative actions. No jokes, no exclamation marks, no marketing words. Alerts state what happened, which asset is involved, and what the operator can do. Units always shown, metric. Times in 24-hour clock plus T+hh:mm:ss.
- Binding anti-references (from the brief): generic SaaS admin templates and KPI-card grids; sci-fi or video-game HUDs (neon, glow, scan-lines, hexagons, "tactical" chrome); military camouflage clichés; glassmorphism; decorative gradients; cards nested in cards; decorative donut/gauge charts that encode a single number; emoji as icons; stock drone photography; motion for its own sake.
- References in spirit, to learn from and not copy: air-traffic-control and aviation displays, maritime chart display systems, mission-control information density, weather radar apps (time scrubbing over map layers).
- No logo or other brand assets exist.

## Evidence on Hand

- Everything is simulated. There are no partner agencies, field trials, real flight data or real users. Future work must never imply deployment, endorsement or real-world results.
- The only results will be simulator output and experiments E1–E7 (PRD Section 16), stored under `runs/` and `reports/`. Figures and KPIs must come from those runs, never from invented numbers.
- Source documents: `docs/PRD.md` (spec) and `docs/design/impeccable-brief.md` (steering brief).

## Product Principles

1. **Safety state beats everything.** If a human needs to act, that outranks every other element on every surface and device.
2. **Quiet when nominal.** Healthy activity recedes so that exceptions stand out without decoration.
3. **Show the plan's reasoning.** Energy feasibility, reserves, coverage and replan diffs are shown explicitly so the operator can trust the planner rather than take it on faith.
4. **Truthful data.** Never show more certainty than the data has: stale is marked stale, simulated is never presented as real, and figures come only from reproducible runs.
5. **One language from console to paper.** The same semantic encodings in the live console, replay and printed figures.

## Accessibility & Inclusion

WCAG 2.2 AA minimum in both themes. Safe under colour-vision deficiency (protanopia, deuteranopia, tritanopia). Full keyboard operation. Reduced-motion support. Readable from 2–4 m on the wall display and under outdoor glare on the tablet. Designed for fatigued operators on 6–12 h shifts.
