---
name: Disaster Response UAV Ops Console
description: An orienteering map at night. Terrain and hazards in a fixed ink language, the joint plan above them as a course in one reserved purple.
colors:
  # dark theme (first; night ops in a dim tent)
  ground: "#0F1411"
  surface: "#141A16"
  surface-raised: "#1A221C"
  surface-selected: "#232B3A"
  rule: "#28332B"
  rule-strong: "#3A483D"
  control-edge: "#6A786C"
  ink: "#E7E3D6"
  ink-2: "#B0B6A5"
  ink-3: "#8E9789"
  course: "#B98AEE"
  course-wash: "#2C2340"
  danger: "#FF6B6B"
  danger-wash: "#3A1C1E"
  caution: "#E9A93C"
  caution-wash: "#332714"
  focus: "#F1E7A6"
  map-ground: "#0F1411"
  building: "#18201A"
  building-edge: "#202A22"
  collapsed: "#9AA394"
  flood: "#6AAEE0"
  fire: "#D07A4A"
  nfz: "#9DB04A"
  comm: "#58717A"
  track: "#B0B6A5"
  plan-other: "#6F7A6C"
  station: "#E7E3D6"
  uav: "#E7E3D6"
  # light / daylight theme (also the print-figure inks)
  ground-light: "#F6F4EC"
  surface-light: "#FFFFFF"
  surface-raised-light: "#EFEDE4"
  surface-selected-light: "#E6E3D8"
  rule-light: "#DCD8CB"
  rule-strong-light: "#B9B4A4"
  control-edge-light: "#8A8576"
  ink-light: "#1B1F1C"
  ink-2-light: "#454B44"
  ink-3-light: "#5F655D"
  course-light: "#7B2CBF"
  course-wash-light: "#F1E8FA"
  danger-light: "#B3121F"
  danger-wash-light: "#FBE9EA"
  caution-light: "#8A5A00"
  caution-wash-light: "#FBF1DC"
  focus-light: "#1B1F1C"
  map-ground-light: "#FFFFFF"
  building-light: "#ECE9DF"
  building-edge-light: "#DDD9CC"
  collapsed-light: "#5F655D"
  flood-light: "#2F7DBF"
  fire-light: "#A4502A"
  nfz-light: "#5E6F12"
  comm-light: "#5D7480"
  track-light: "#454B44"
  plan-other-light: "#8D897D"
  station-light: "#1B1F1C"
  uav-light: "#1B1F1C"
  chart-grid: "#E4E1D6"
typography:
  display:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, sans-serif"
    fontSize: "23px"
    fontWeight: 700
    lineHeight: 1
    fontFeature: "tnum"
  headline:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, sans-serif"
    fontSize: "19px"
    fontWeight: 700
    lineHeight: 1.4
    fontFeature: "tnum"
  control-number:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, sans-serif"
    fontSize: "18px"
    fontWeight: 700
    lineHeight: 1.2
    fontFeature: "tnum"
  title:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.4
    fontFeature: "tnum"
  body:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.4
    fontFeature: "tnum"
  label:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, sans-serif"
    fontSize: "12px"
    fontWeight: 500
    lineHeight: 1.4
    fontFeature: "tnum"
  caption:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, sans-serif"
    fontSize: "11px"
    fontWeight: 400
    lineHeight: 1.2
    fontFeature: "tnum"
  figure:
    fontFamily: "Barlow Semi Condensed, DejaVu Sans"
    fontSize: "8pt"
    fontWeight: 400
  figure-tick:
    fontFamily: "Barlow Semi Condensed, DejaVu Sans"
    fontSize: "7pt"
    fontWeight: 400
rounded:
  hairline: "2px"
spacing:
  "1": "2px"
  "2": "4px"
  "3": "6px"
  "4": "8px"
  "5": "12px"
  "6": "16px"
  "7": "24px"
  "8": "32px"
components:
  button:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.hairline}"
    padding: "0 12px"
    height: "32px"
  button-hover:
    backgroundColor: "{colors.surface-raised}"
  button-pressed:
    backgroundColor: "{colors.surface-selected}"
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    rounded: "{rounded.hairline}"
    padding: "0 12px"
    height: "32px"
  button-primary-hover:
    backgroundColor: "{colors.ink-2}"
  button-danger:
    backgroundColor: "transparent"
    textColor: "{colors.danger}"
    rounded: "{rounded.hairline}"
    padding: "0 12px"
    height: "32px"
  button-danger-hover:
    backgroundColor: "{colors.danger-wash}"
  button-sm:
    typography: "{typography.label}"
    padding: "0 8px"
    height: "26px"
  input:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink}"
    rounded: "{rounded.hairline}"
    padding: "0 8px"
    height: "32px"
  tab:
    backgroundColor: "transparent"
    textColor: "{colors.ink-2}"
    height: "36px"
  tab-selected:
    textColor: "{colors.ink}"
  alert-danger:
    backgroundColor: "{colors.danger-wash}"
    textColor: "{colors.ink}"
    padding: "8px"
  alert-caution:
    backgroundColor: "{colors.caution-wash}"
    textColor: "{colors.ink}"
    padding: "8px"
  mode-mark-live:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    typography: "{typography.label}"
    padding: "0 6px"
    height: "24px"
  table-row:
    typography: "{typography.label}"
    height: "28px"
  table-row-selected:
    backgroundColor: "{colors.surface-selected}"
  course-title:
    textColor: "{colors.course}"
    typography: "{typography.headline}"
---

# Design System: Disaster Response UAV Ops Console

## Overview

**Creative North Star: "The Orienteering Course"**

The disaster area is terrain drawn in a fixed ink language, a night rendition of ISOM orienteering inks on a deep green-black ground. Flood is marsh-blue ruling, fire is warm ink with stipple, collapsed zones are boulder stipple, no-fly zones are cross-hatch with a dashed edge. Above that terrain the joint plan rides as an orienteering course: numbered control circles, dashed leg lines, double circles at charge stops, all in one reserved purple, with a control-description table beside it. Selecting a UAV draws its course; that is the system's signature.

Everything else is hairline rules and one condensed workhorse sans with tabular figures. Surfaces are flat and separated by 1 px rules, never by shadow or cards. The system is quiet when nominal: healthy activity sits in ink-2 and ink-3, and only alerts earn red or amber. It refuses the dark KPI-card dashboard with chip-coloured status, sci-fi HUD chrome (glow, scan-lines, hexagon frames), glassmorphism and decorative gradients.

One codebase serves three device classes from the same tokens: the 1366x768 laptop is the anchor, the field tablet gets its own touch layouts, and the command-centre wall re-points every size token at a viewport-relative variant. One language runs from console to paper: report figures read the same `tokens.json` through `src/uavsim/viz/style.py`.

**Key Characteristics:**
- Map-first layout: the map owns the left, a 480 px operations column the right, alerts pinned above everything.
- Fixed ink language: one ink plus one pattern screen per hazard; colour never carries meaning alone.
- One reserved purple for the plan (console) and the proposed method (figures).
- Line form carries state: flown solid, planned dashed, bounds and non-live data dotted.
- Flat hairline construction, 2 px corners, no shadows.
- Barlow Semi Condensed throughout, tabular figures, widened word spacing.
- Dark first; a light daylight theme that doubles as the print-figure palette.

## Colors

A muted green-black terrain palette with paper-warm inks, where the only saturated colours are the course purple and the two alert inks. All values live in `frontend/src/design/tokens.json` under `theme.dark` and `theme.light`; `theme.ts` writes them as `--c-<name>` and the map reads them with `ink()`. Keys ending `-light` in the frontmatter are the light-theme value of the same token.

### Primary
- **Course Purple** (`course`; light `course-light`): the plan and nothing else. The selected UAV's remaining course (dashed legs, control circles, control numbers), its marker, the course card title, the control-description numbers, its own charging reservations on the energy timeline. In figures, series 0 (the proposed method).
- **Course Wash** (`course-wash`): the purple's quiet fill, behind the selected UAV's reservations.

### Secondary (alert inks)
- **Danger Red** (`danger`, `danger-wash`): danger-level alerts, critical tasks unassigned, failed UAVs, stations offline, below-reserve SoC, stale-data banners and age, destructive buttons, offline hatch on the timeline. In figures, failure events and offline stations.
- **Caution Amber** (`caution`, `caution-wash`): caution-level alerts, deadline-at-risk and reserve-at-risk markers and rows, queue time.

### Tertiary (map and figure inks)
- **Marsh Blue** (`flood`): flood hazard, always with the marsh ruling screen. In figures, charging time.
- **Burnt Sienna** (`fire`): fire hazard, always with the stipple screen.
- **Olive Hatch** (`nfz`): no-fly zones, always with cross-hatch and a dashed edge, labelled `NFZ <id>`.
- **Boulder Grey** (`collapsed`): collapsed buildings, with stipple.
- **Slate Link** (`comm`): comm links between UAVs, thin solid at 80% opacity.
- **Track Grey** (`track`): flown tracks, solid.
- **Plan Grey** (`plan-other`): other UAVs' planned routes, thin dashed. In figures, transit time.
- **Building / Building Edge** (`building`, `building-edge`): the city's footprints, barely above the ground.

### Neutral
- **Night Ground** (`ground`, `map-ground`): page and map ground; inputs sit on it.
- **Surface / Surface Raised** (`surface`, `surface-raised`): the side column; the top bar, time strip, add-task form and pending-undo rows.
- **Surface Selected** (`surface-selected`): the selected row, pressed toggle, selected tab on tablet.
- **Rule / Rule Strong** (`rule`, `rule-strong`): 1 px dividers; strong rules bound sections and menus.
- **Control Edge** (`control-edge`): input borders, chosen for 3:1 against the ground (WCAG 1.4.11).
- **Ink / Ink 2 / Ink 3** (`ink`, `ink-2`, `ink-3`): primary text and UAV/station markers; secondary text and nominal bars; tertiary labels, table heads, stale values.
- **Focus** (`focus`): the focus ring. A pale yellow in dark, ink in light, so it is never confused with an alert or the course.

### Named Rules

**The Reserved Purple Rule.** Course purple marks the plan in the console and the proposed method in figures. Nothing else gets it: not brand, not selection chrome, not charts of other methods.

**The Alerts Own Red Rule.** Danger and caution inks appear only where a human may need to act. They are never decoration, status chips for healthy states, or brand.

**The Ink Plus Screen Rule.** Every hazard is one ink plus one pattern screen (marsh ruling, stipple, cross-hatch); every UAV class is one marker shape. Colour is never the only carrier of meaning, so the map reads in grayscale and under colour-vision deficiency.

**The Line Form Rule.** Flown is solid, planned is dashed (6/4 at laptop scale), task-area bounds are dotted (1/3). Live vs replay vs fixture is the mode mark's outline: filled, dashed, dotted. Stale positions fade to 35% opacity under a danger banner that states the data age; they are never drawn as live.

## Typography

**Display Font:** Barlow Semi Condensed (self-hosted woff2, 400/500/600/700, with Arial Narrow, sans-serif)
**Body Font:** the same face
**Figure Font:** Barlow Semi Condensed TTF registered in Matplotlib, DejaVu Sans as glyph fallback

**Character:** One condensed workhorse sans, as on a printed control-description sheet: dense, numeric, unadorned. Hierarchy comes from size and weight steps, never from a second family, uppercase tracking or colour.

### Hierarchy
- **Display** (700, 23px, line-height 1): the T+ mission clock in the top bar.
- **Headline** (700, 19px): the course card title (in course purple).
- **Control Number** (700, 18px): control numbers in the control-description table; on the map they are 18 px course-purple labels beside each control circle.
- **Title** (600, 16px): product label, section heads, panel heads, empty-state heads.
- **Body** (400, 14px, 1.4): default UI text, alert titles at 700.
- **Label** (500, 12px): table cells and heads, legends, field labels, alert detail, course facts.
- **Caption** (400, 11px, 1.2): timeline axes, "below reserve" notes, wall fleet sub-lines.

Tablet lifts every step one notch for glare (13/15/17/19/22/27 px, control 22 px). The wall maps every step to a viewport-width size (0.70vw to 1.56vw, alerts 1.25vw, big SoC and coverage numbers 1.6vw).

### Named Rules

**The Tabular Figures Rule.** `font-variant-numeric: tabular-nums` is set on the body, so every live number (SoC, Wh, T+ clock, data age, margins) is fixed-width and causes no layout shift. Numbers in tables right-align.

**The Condensed Spacing Rule.** The condensed face's word space is about 2 px at 12 px, so words run together. Body copy carries `word-spacing` of 0.12em (the `font.word-spacing` token). Keep it on any surface that sets this face.

**The Medium Tab Rule.** At 14 px the semibold "i" reads as "I"; tab labels use weight 500, not 600.

## Layout

**Laptop (anchor, 1366x768, mouse and keyboard).** One full-height grid: top bar (44px), map plus side column (480px), time strip (52px). The map takes the rest of the width (about 64% at 1366). The side column stacks, top to bottom: the alert stack pinned (it never scrolls away; overflow becomes a pinned "+N more" line, 3 alerts visible), the action strip (undo windows, errors), the course card when a UAV is selected, then Fleet | Tasks | Energy | Replans tabs with a scrolling panel. Map tools sit top-left, legend bottom-left, zoom bottom-right, stale banner top-right, all on surface with a 1 px rule. Table rows are 28 px, hit targets 32 px.

**Tablet (`data-device="tablet"`, touch, 768-1279 px wide).** `theme.ts` sets every hit target and row to 44 px and lifts the type scale. The layout is its own. Landscape: top bar wraps into status and controls lines (60 px), alerts become a persistent horizontal strip of 500 px cards under the top bar (2 visible, more scroll sideways), the map runs full width with a 200 px minimum, the operations views live in a snap-point sheet below the map (peek, half at 42vh, full), and the selection (course card, add task) opens as a 400 px drawer beside the map. Portrait: everything stacks in one column, the sheet sits at 46vh, and the selection opens as a sheet over the views. The legend moves inside the Layers menu. Range-thumbs and tabs grow to 44 px.

**Wall (min-width 2560px, read from 2-4 m).** Every laptop size token is re-pointed at a `vw` variant on `.console`, so 2560 and 3840 px walls keep one proportion (side column 24vw, top bar and time strip 2.5vw). Two regions are added: an at-risk band under the top bar (alerts in a multi-column grid over the map, critical-task coverage counts over the side column, max 14vw tall, 8 alerts visible) and a fleet strip below the map (every UAV, lowest SoC first: id, mode, big SoC number, reserve, bar with reserve tick). The side table drops its Wh and link columns because the strip carries them. Map marker sizes scale from the 2560 px reference. Operator controls remain, secondary.

**Spacing rhythm.** An 8-step scale from 2 to 32 px (`--s-1` to `--s-8`); panel padding is 8 px vertical by 12 px horizontal, gaps 4-16 px. Density is high but every panel scrolls inside itself; the page never scrolls.

### Named Rules

**The Pinned Alerts Rule.** On every device class, alerts sit outside every scroll container and above every layer toggle. What does not fit is counted, never scrolled out of sight.

## Elevation & Depth

Flat. No shadows anywhere in the console. Depth is tonal: ground, surface, surface-raised, surface-selected, each separated by a 1 px rule (`rule` or `rule-strong`), and 2 px rules where the wall needs a region boundary to read at distance. Floating map tools, menus and the legend are surface plus a 1 px strong rule, not a lifted panel. On the map, depth is ink order: terrain and hazards beneath, tracks and routes above, the course above those, risk rings and labels on top.

### Named Rules

**The Hairline Rule.** Separation is a rule, not a shadow, a card or a gap of colour. If a region needs more weight, the rule goes from `rule` to `rule-strong`, or from 1 px to 2 px on the wall.

## Shapes

Corners are 2 px on buttons, inputs, tab buttons (tablet), the sheet grip and wall fleet tiles; alerts, panels and menus are square. Borders are 1 px; focus rings, the mode mark and wall emphasis borders are 2 px. Icons are an authored set on one 24-unit grid, drawn at 16 px with a 1.75 stroke, round caps and joins (18 px in alerts, 22 px on tablet, 0.94vw on the wall).

Map marker shapes carry class and role: UAV class by shape (SCOUT circle, HEAVY square, VTOL diamond, RELAY hexagon), stations as square rings, tasks as hollow circles on the map ground (larger and thicker-edged when critical and unassigned), at-risk states as a broken dashed ring (5/4) around the marker. The course draws control circles as open rings and charge stops as double rings. Pattern screens (marsh ruling, stipple, diagonal and cross hatch) are white alpha masks in one canvas atlas, tinted by the feature's ink.

## Components

### Buttons
Plain and tool-like: outlined, flat, no fills unless pressed or primary.
- **Shape:** 2 px corners, 1 px `rule-strong` border, 32 px minimum height (26 px small; 44 px tablet).
- **Default:** transparent, ink text, semibold, optional 16 px icon before the label.
- **Primary:** solid ink with surface text (the one filled action in a group).
- **Danger:** danger-ink text and border; hover fills with danger wash. Ground and cancel-critical confirm first and offer undo for 10 s.
- **Hover / Pressed / Focus:** hover raises to `surface-raised` with an `ink-3` border (150 ms); `aria-pressed` toggles take `surface-selected` with an ink border; focus is a 2 px `focus` outline offset 2 px.
- **Disabled:** ink-3 text, not-allowed cursor.

### Mode Mark
A 24 px box with a 2 px ink border and bold small text. LIVE is filled ink; REPLAY is a dashed outline; FIXTURE dotted. The same outline language is burned into exported MP4s, so live vs replay never rests on colour.

### Alerts
- **Style:** a 1 px border in the alert ink over its wash, square corners, an 18 px authored icon (triangle for danger, diamond for caution) in the alert ink, a bold title and a label-size detail line in ink-2, actions on the right.
- **Order:** newest danger first. Persist until acknowledged.
- **Device:** stacked in the side column (laptop), side-by-side cards in a horizontal strip (tablet), a multi-column grid with 1.25vw titles and 2 px borders (wall).

### Tabs
Equal-width text tabs in ink-2, medium weight, with a count in ink-3. The selected tab is ink with a 2 px ink underline. On tablet they become 44 px outlined buttons; selected fills with `surface-selected`.

### Tables
Label-size text, 28 px rows divided by 1 px rules, sticky ink-3 heads, right-aligned tabular numbers. Hover raises the row; the selected row takes `surface-selected` and a bold first cell. Caution and danger states are bold in their ink; off states are ink-3 with a strike-through.

### Inputs / Fields
- **Style:** night-ground fill, 1 px `control-edge` border, 2 px corners, 32 px height, field label above in 12 px ink-2.
- **Focus:** the shared 2 px focus outline. Range inputs use ink as accent colour.

### SoC Readout
Number first, then a 6 px bar on `rule` with the fill in ink-2 and a 2 px ink tick at the reserve threshold; the fill turns caution or danger with the state. On the wall fleet strip the number is 1.6vw bold and the bar 0.4vw. SoC never appears as a graphic without its number.

### Course Card (signature)
Appears above the tabs when a UAV is selected: a purple headline title, a wrap of course facts (label-size ink-2 with ink-bold values), and the control-description table whose first column is the large purple control number. It mirrors the purple course drawn on the map.

### Energy Timeline
An SVG per UAV row: axis ticks at 0/15/30/45 min in caption-size ink-3, the now-line in ink, station reservations as raised boxes with an ink-3 edge (swap stations darker), the selected UAV's own reservations in course wash with a purple edge, offline windows in a danger diagonal hatch. Geometry per device class lives in `size.energy`.

### Time Strip
A full-width scrubber on surface-raised: past shaded in rule, ticks in ink-3 (danger for alert events, which are focusable SVG buttons), the now-line 2 px ink, caption-size time labels.

### Report Figures
Matplotlib styled only through `src/uavsim/viz/style.py` from the same tokens: white ground, ink text, ink-2 axes, `chart-grid` grid lines, no top/right spines, no legend frame, no error-bar caps, Greys for images, TrueType embedding (fonttype 42), 300 dpi. Print sizes: 3.5x2.4 in single column, 7.16x2.8 in double column, 7.16x6.4 in for the map. Lines 1.2 pt (muted 0.6), axes 0.6 pt, hairlines 0.35 pt, 2.5 pt ticks, 4 pt markers. Series cycle six inks (course purple first for the proposed method, then ink, ink-3, flood blue, fire sienna, nfz olive), each paired with its own dash pattern (solid, long dash, dot, dash-dot, short dash, dash-dot-dot) and marker (circle, square, triangle, diamond, down-triangle, plus) so every series differs in all three and reads in grayscale. Activity bars pair ink with hatch: task solid, transit `////`, charging `....`, queue `xxxx`; offline stations `////`. Seed dots sit at 30% opacity behind an estimate.

## Do's and Don'ts

### Do:
- **Do** take every value from `frontend/src/design/tokens.json` (console via `theme.ts` CSS variables and `ink()`, figures via `style.py`); nothing else holds styling values.
- **Do** give each new hazard or class one ink plus one screen or shape, so it reads in grayscale.
- **Do** draw the selected UAV's plan as the course: dashed purple legs (3 px), open control rings (13 px) with large purple numbers, double rings at charge stops.
- **Do** put the SoC number beside every SoC graphic and show the reserve threshold as a tick or text.
- **Do** keep alerts pinned outside every scroll container on laptop, tablet and wall.
- **Do** keep 44 px targets on tablet and the wall's `vw` tokens when adding controls.
- **Do** set the condensed face with tabular figures and the 0.12em word-spacing token.
- **Do** design both themes, dark first, and check WCAG 2.2 AA in each.

### Don't:
- **Don't** use course purple for anything but the plan (console) or the proposed method (figures).
- **Don't** use danger or caution ink for decoration, branding, healthy states or emphasis.
- **Don't** build KPI-card grids, chip-coloured status pills, cards nested in cards, or donut/gauge charts that encode one number.
- **Don't** add shadows, glow, scan-lines, hexagon frames, glassmorphism or decorative gradients; pattern hatches are the only repeating fills.
- **Don't** draw stale positions as live, or a planned path solid.
- **Don't** add a second type family, uppercase-tracked labels or emoji icons; icons come from the authored 24-unit set.
- **Don't** animate for its own sake; transitions are 150-200 ms state changes, off under `prefers-reduced-motion`, and nothing flashes above 3 Hz.

## Open Items

- **Map labels at stress_40 density.** All map labels share one collision-filtered TextLayer (priority: critical task, failed UAV, selected, at risk, the rest). At overview zoom with 40 UAVs / 200 tasks, lower-priority SoC labels can be hidden; they return on zoom and remain in the Fleet table. Not yet resolved.
- **PRD 21.6 operator task checks** have not been run against this build.
