---
version: 1
slug: "frontend-src-app-tsx"
primary_target: "frontend/src/App.tsx"
related_targets: ["frontend/src/map/MapView.tsx","frontend/src/views/TopBar.tsx","frontend/src/views/side.tsx"]
---

# Surface brief: Ops Console

Scope: the live console, with the operator laptop at 1366×768 as the design anchor. Visitor mode: **Operate**. Wall, tablet, replay and research continue using the same controls and semantics.

Audience and job: a fleet operator starts the simulation, follows UAVs and checks for situations requiring action. Every result comes from the simulator.

## Direction contract

THESIS: The map is the simulator. A mission briefing gives the operator enough context to start, then yields its place to live operations.

OWN-WORLD: Coastal Survey uses a limestone map ground, blue-green structural surfaces, a ruled kilometre grid and strong blue selected flight paths. Tabular type anchors navigation, time and energy. Red and amber flag exceptions.

STORY: Check the scenario and starting fleet, run the simulation, follow solid flight traces, and select a UAV to compare its flown track with its dashed remaining plan. Alerts stay in view throughout.

FIRST VIEWPORT: A 58 px control bar, a dominant left map with its own toolbar, a 470 px right column for pinned alerts and the launch briefing or operations tabs, and a 52 px timeline. Run simulation leads the briefing.

FORM: Coastal Survey, grounded direction 6, seed:1141c076495de8d0. The signature is a survey grid that stays fixed to the scenario as live tracks accumulate over it.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
