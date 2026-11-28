Product. Disaster Response UAV Ops Console. A live and replay console for a heterogeneous fleet of 5–40 drones that survey damage, search for survivors, deliver medical supplies, and relay communications after an earthquake and flood. It shows where every drone is, what it is doing, how much energy it has, and what the planner intends next. It also lets commanders inject and re-prioritise tasks.

Register. Product / operational tool. Not marketing. Not a portfolio piece.

Primary users and context of use.

Incident Commander: scans for "what's at risk right now?" and decides priorities. Often standing, glancing at a wall display from 2–4 m, interrupted constantly.
UAV Fleet Operator: seated at a laptop for long shifts (6–12 h), monitoring energy, charging queues, and alerts, and occasionally intervening. High cognitive load, stress, fatigue, possibly at night in a dim tent or in harsh daylight.
Researcher: compares algorithms in replay mode and exports figures for papers. Wants precision and calm.
Device classes. Command-centre wall display (≥ 2560 px, viewed at distance); operator laptop (1366×768 minimum, mouse/keyboard); field tablet (1024×768, touch, outdoor glare). One codebase, adapted per class.

Jobs to be done, ranked.

Notice immediately when something needs a human: critical task unassigned, a drone at risk of running out of energy, a drone failure, a station offline, comm blackout, a replan failure.
Understand fleet energy at a glance: who is low, who is charging or queued, and whether the plan is energy-safe.
See which critical tasks are covered, by whom, and when they will start.
Understand what changed after a replan, and why.
Act quickly and safely: add a task, change a priority, ground or recall a drone, acknowledge an alert.
(Research mode) Compare runs and produce clean figures.
Information priority. The map is the primary spatial truth. Alerts and at-risk items come before everything else. Nominal, healthy activity should recede visually. The interface should be calm when things are fine and unmistakable when they are not.

Voice and tone. Plain, factual, operational. Short labels, imperative actions, no jokes, no exclamation marks, no marketing words. Alerts say what happened, which asset is involved, and what the operator can do. Units are always shown (metric). Times use a 24-hour clock plus mission elapsed time (T+hh:mm:ss).

Personality (three words). Calm, precise, trustworthy.

Anti-references (do not look like these). Generic SaaS admin templates and KPI-card grids; sci-fi or video-game HUDs (neon, glow, scan-lines, hexagons, "tactical" chrome); military-cliché camouflage aesthetics; glassmorphism; decorative gradients; cards nested in cards; decorative donut/gauge charts that encode a single number; emoji as icons; stock drone photography; motion for its own sake.

References in spirit (learn from, don't copy). Air-traffic-control and aviation displays (quiet until something matters), maritime chart display systems (layered, legible cartography), mission-control information density, and well-designed weather radar apps (time scrubbing over map layers).

Density. High but scannable: experienced operators want a lot on one screen. Progressive disclosure for detail (selection reveals more), never hiding alerts.

Themes. Both a dark theme (night operations, dim tents) and a light/high-contrast theme (daylight, glare) are required. Both must meet 21.4.

Report figures. Same visual language as the console, tuned for print and papers: grayscale-safe, legible at single-column width, no chartjunk.