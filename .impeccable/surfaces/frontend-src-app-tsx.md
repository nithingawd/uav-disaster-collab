---
version: 1
slug: "frontend-src-app-tsx"
primary_target: "frontend/src/App.tsx"
related_targets: ["frontend/src/map/MapView.tsx","frontend/src/views/panels.tsx","frontend/src/views/tables.tsx"]
---

# Surface brief: Ops Console (frontend/src/App.tsx)

Scope: the whole web ops console (live, replay, research modes). Visitor mode: **Operate**.
Shape brief (approved): `docs/design/shape/console.md`. Figures brief: `docs/design/shape/figures.md`.

Audience and job: fleet operator on a 1366x768 laptop in a dim tent for 6-12 h (anchor);
incident commander at a wall display; researcher in replay. Notice when a human is needed,
then act safely. Proof: the joint plan and its energy margin, from the sim stream only.

## Direction contract

THESIS: The disaster area is terrain drawn in a fixed ink language; the plan rides above it
as an orienteering course in one reserved purple. Refuses the dark KPI-card dashboard with
chip-coloured status.

OWN-WORLD: Night rendition of ISOM inks on a deep green-black ground: marsh blue ruling for
flood, serrated warm ink with stipple for fire, black boulder stipple for collapsed zones,
cross-hatch for no-fly, hairline rules everywhere, one condensed workhorse sans with tabular
numerals, control numbers set large. Course purple is used for the plan and nothing else;
red and amber only for alerts.

STORY: The operator sees at once whether anything needs them (pinned alert stack), reads
fleet energy as numbers against reserve ticks, selects a UAV to see its course and
control-description table, and acts (add task by map click, ground with undo) without
leaving the screen.

FIRST VIEWPORT: Top bar 44px: product label, LIVE/REPLAY mark, T+ clock and 24 h time, data
age, coordination, alert count. Map owns the left ~64%. Right column 480px: alert stack
pinned top, then Fleet | Tasks | Energy | Replans tabs; selecting a UAV puts its course card
above the tabs. Time strip 48px across the bottom.

FORM: Orienteering Course (catalog challenger notation-diagram-systems-orienteering-map,
chosen by the user over the rolled position 3), seed:aef10c62068c1b89. Signature interaction:
selecting a UAV draws its remaining plan as a purple course (numbered control circles, leg
lines, double-circle charge stops) with the matching control-description table.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
