# Shape: Ops Console

Status: **approved by the user on 2026-12-02** (PRD 21.5 gate), as written.
Date: 2026-12-02. Inputs: `PRODUCT.md`, `docs/design/impeccable-brief.md`, PRD §9.12, §21.4,
§21.6, the 8A console (`frontend/src`, ADR 0024).

Decisions taken in discovery: the **operator laptop (1366×768)** is the anchor layout,
and the wall display and tablet adapt from it. The **dark theme** is designed first, and
the light theme is derived and held to the same bar. The UI uses the working title
"Disaster Response UAV Ops Console".

## 1. Job and audience

- **Mode: Operate.** People complete tasks here. Nobody browses it.
- **Fleet operator** (anchor): seated, 6–12 h shifts, dim tent, fatigued. Watches energy,
  queues and alerts, and steps in now and then.
- **Incident commander**: glances from 2–4 m at the wall display. Needs "what's at risk"
  in one look.
- **Researcher**: works in replay. Scrubs time, compares runs, exports figures.

## 2. Outcome and proof

- Primary job: **notice when a human is needed, then act safely.** Alerts outrank
  everything.
- Success means the PRD 21.6 operator checks pass:
  - lowest-SoC UAV and its next charge in 5 s;
  - an unassigned critical task in 3 s;
  - rerouted UAVs after the S1 outage in 15 s;
  - a priority-5 delivery added in 20 s;
  - planned vs. flown in grayscale in 5 s;
  - an alert noticed from the fleet table in 2 s;
  - in replay, the UAV-failure event found in 20 s.
- Product truth to show: the **joint plan**. For each UAV that means ordered tasks, 3D
  routes and charge stops, energy-feasible with a reserve, and replanned as the disaster
  changes. Every number comes from the sim stream. Nothing is invented.

## 3. Selected direction: Orienteering Course

Chosen on the decision page over the Synoptic Chart (the roll), Night Chart (pick) and
the category standard.

- **Thesis.** The disaster area is the terrain, drawn in a fixed ink language that never
  changes meaning. The **plan rides on top as the course**, in one reserved colour. The
  world never edits the plan, and the plan never edits the world.
- **The world lends four things only** (operate rule):
  - **Ink language (palette):** ISOM-derived terrain inks for map content, one reserved
    **course purple** for the plan, and the danger and caution colours for alerts only.
  - **Type:** one condensed workhorse family with tabular numerals. Control numbers set
    large beside their circles.
  - **Density:** dense and hairline-ruled, like a control-description sheet.
  - **Signature move:** the **selected UAV's plan drawn as an orienteering course**.
    - Leg lines run between **numbered control circles** in visit order.
    - Charge or swap stops are drawn as the **double circle** (the ISOM finish symbol,
      read here as "refuel").
    - The current position marks the start of the remaining course.
    - The side panel shows the matching **control-description table**: number, task
      code and type, start ETA, SoC after the step, reserve margin.

  Layout, navigation and controls stay standard web components.
- **Ink semantics (one meaning per encoding, colour never alone):**

  | Meaning | Ink and form |
  |---|---|
  | Selected UAV's plan | course purple, numbered circles, leg lines. Not used for anything else. |
  | Other UAVs' remaining plans | thin, dashed, neutral ink. They do not compete with the course. |
  | Flown track | solid neutral line. Grayscale tells it from the dashed plan. |
  | Flood | ISOM marsh: blue with horizontal ruling |
  | Fire / smoke | warm ink with a serrated edge and a stipple screen; smoke as a grey screen |
  | Collapsed zone | black boulder-field stipple |
  | Buildings | grey or black blocks, height in a label on selection |
  | No-fly zone | out-of-bounds cross-hatch with an "NFZ" label. **Never purple**, so it is never confused with the course (honest risk from the card, resolved here). |
  | Stations | square markers with occupancy and queue numbers |
  | Comm links | hairlines; a blackout area as a cross-ruled screen |
  | UAV class | shape plus class code (SCOUT, HEAVY, VTOL, RELAY) |
  | UAV SoC | always a number beside the marker; reserve margin on selection |
  | Danger (alerts only) | red plus a shape and a text label |
  | Caution (reserve risk, at-risk deadlines) | amber plus shape and text |

- **Dark-first translation.** The night rendition swaps the white paper for a deep,
  slightly green-black ground. The ISOM inks are lifted to keep their order and contrast
  (AA for text, distinguishable under the three colour-vision simulations). The light theme
  is close to native ISOM on white and doubles as the print style for the report figures.
- **Carried from the hand** (disciplines, not costume):
  - planned, flown and stale are told apart by line form (dashed, solid, dotted), not hue
    alone;
  - selecting a UAV puts its course at full ink and drops every other plan to a hairline;
  - the map owns the field and nothing floats over it, apart from map controls;
  - replan reasons sit as margin notes beside the changed rows.
- **Category rut refused:** a KPI-card grid over a dark basemap with chip-coloured status.
  Also no tactical HUD, glow or gradients (brief anti-references).

## 4. Scope and boundaries

- Fidelity: production screens for the **live, replay and research modes** on the laptop
  anchor, in both themes. The wall and tablet layouts come later through `adapt`.
- Covered surfaces: the shell, map, alert stack, fleet, tasks, energy, mission/KPIs,
  replans (plan diff), event log, time strip, add-task flow, ground/undo flow, run picker,
  layer toggles.
- Unchanged: the 8A data plumbing, store, API contract and operator-action behaviour.
  8B only replaces presentation.
- Anti-goals:
  - an orienteering costume (no forest textures as decoration, no app-like "GO" buttons);
  - colour-only status;
  - modals as the first answer (confirmation for ground and cancel is the exception);
  - motion for decoration.

## 5. States and ranges

- Fleet 5–40 UAVs (13 in the default scenario). Tasks 0–200 (about 40 typical). Stations
  3–5 (one mobile). Alerts 0–20 open.
- States to design:
  - first run (no run loaded) and connecting;
  - live, paused, replay, ended;
  - **stale and disconnected** (age shown, positions marked not live);
  - empty task queue;
  - all stations busy;
  - comm blackout (a decentralised component shown per group);
  - UAV failure;
  - 40 UAVs / 200 tasks (stress);
  - a task added while paused ("submitted, arrives on the next tick": the 8A finding);
  - undo window running;
  - API error on an action.
- All 7 fixtures exist (`?fixture=`) for `harden` and visual snapshots.

## 6. Interaction and layout (laptop anchor, intent only)

- **Top bar:**
  - product label;
  - the **mode mark** (LIVE vs REPLAY told apart by shape and text, not colour alone);
  - mission clock (T+hh:mm:ss and 24 h time) and data age, with the stale flag;
  - coordination mode and algorithm;
  - the open-alert count, which focuses the alert stack;
  - the run picker and algorithm switch (research mode only).
- **Map** takes most of the width. It owns the field. Layer toggles and zoom sit at its
  edge. Click to select; with add-task armed, click to place.
- **Right column** (fixed width):
  - The **alert stack** is pinned on top. It is always visible, persists until
    acknowledged, and is never hidden by tabs, scroll or layer toggles.
  - Below it, tabs: **Fleet | Tasks | Energy | Replans**.
  - Selecting a UAV opens its **course card** (the control-description table plus the
    ground and recall actions) above the tab content. Selecting a task or station opens
    the matching detail. Highlights are linked across map, tables and time strip.
- **Fleet table:** one row per UAV. The table fits 13 rows without scrolling at 1366×768.
  Each row: SoC (number plus a bar with a reserve tick), margin, mode, current and next
  task, next charge and ETA, link, health. It sorts with lowest SoC first available.
- **Tasks:** queue sorted by risk, then priority. Columns: priority, release, deadline,
  risk, assignee, ETA. Change priority and cancel inline.
- **Energy:**
  - per-station timeline of occupancy, reservations and queue, as a time-against-slot
    chart;
  - a fleet energy budget;
  - offline periods marked by pattern.
- **Replans:** each cycle shows kind, reason and latency. Changed assignments as
  before → after rows, with margin notes giving the reason.
- **Time strip** along the bottom: event ticks by type (shape-coded).
  - In replay it is the scrubber, and an event can be jumped to.
  - In live it shows the recent past and marks the onset of each alert.
- **Add task (US-01):** arm, click the map, then fill a short inline form (type, priority
  pre-set to 5, deadline). The new task appears as "submitted" until it arrives.
- **Ground (US-05) and cancel critical:** confirm, then a 10 s undo in the alert and
  action area.
- Keyboard: every action reachable, with visible focus. Shortcuts for the alert stack,
  next and previous UAV, and arming add-task.
- Motion: state changes only, 150–250 ms, none under `prefers-reduced-motion`. Alerts use
  no flashing.

## 7. Constraints and open decisions

- Binding: PRD 21.4 items 1–15. Styling values only in `frontend/src/design/` (tokens) and
  `viz/style.py`. Performance budget: ≥ 5 FPS at 13 UAVs, ≥ 2 FPS at 40 UAVs / 200 tasks,
  load ≤ 3 s.
- **Chart library (PRODUCT.md leaves it to shape):** Plain SVG with
  `d3-scale` / `d3-shape` for the energy timeline, SoC history and replan latency. It is
  fully stylable from tokens, small, and has no chart-kit look. The map stays on deck.gl.
  **Approved.**
- **Basemap:** none. The terrain is drawn from the sim's own geometry (buildings,
  collapsed zones, hazards), as an orienteering map is drawn from survey. **Approved.**
- Left to `craft` (not chosen here): exact inks and hex values, typeface, glyph shapes,
  spacing scale. They are recorded in `DESIGN.md` and tokens.
- Reference images for the craft bar: `.impeccable/reference/orienteering-board.png`,
  `orienteering-hero.png`. They set the bar only and are not to be copied.
- Next steps after approval:
  1. `/impeccable shape the report figures`;
  2. `craft`;
  3. `critique` and `audit`;
  4. `harden`, `onboard`, `clarify`, `adapt`, `optimize`;
  5. figures, then `polish`, `extract`, `document`.
