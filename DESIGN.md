---
name: Disaster Response UAV Ops Console
description: Coastal Survey, a map-first simulator built for the operator laptop.
colors:
  ground: "#F1F4EE"
  surface: "#FBFCF8"
  surface-raised: "#EAF0E9"
  surface-selected: "#D9EAE8"
  rule: "#D4DFDA"
  rule-strong: "#ABBFB9"
  control-edge: "#768E89"
  ink: "#142F34"
  ink-2: "#3C575A"
  ink-3: "#536969"
  course: "#005EA0"
  course-wash: "#D9ECF9"
  focus: "#005EA0"
  danger: "#B3121F"
  danger-wash: "#FBE9EA"
  caution: "#8A5A00"
  caution-wash: "#FBF1DC"
  map-ground: "#F2F5EB"
  map-grid: "#A8BDB3"
  map-matte: "#E2ECE5"
  track: "#397881"
  plan-other: "#617A73"
  uav: "#086271"
  command: "#163846"
  command-ink: "#F5FAF9"
  command-muted: "#B9D7DB"
  command-rule: "#557882"
  command-hover: "#254D5A"
  launch: "#C99B66"
  launch-hover: "#D9AD7B"
  launch-ink: "#261A10"
  ground-dark: "#0F1411"
  surface-dark: "#141A16"
  ink-dark: "#E7E3D6"
  course-dark: "#7BCBFF"
  focus-dark: "#F1E7A6"
  figure-background: "#FFFFFF"
  figure-text: "#1B1F1C"
  figure-axis: "#454B44"
  figure-grid: "#E4E1D6"
  figure-proposed: "#7B2CBF"
typography:
  brief:
    fontFamily: '"Barlow Semi Condensed", "Arial Narrow", sans-serif'
    fontSize: "38px"
    fontWeight: 700
    lineHeight: 1
    letterSpacing: "-0.025em"
  clock:
    fontSize: "23px"
    fontWeight: 700
    lineHeight: 1
    fontFeature: "tnum"
  body:
    fontFamily: '"Barlow Semi Condensed", "Arial Narrow", sans-serif'
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.4
    fontFeature: "tnum"
  tab:
    fontSize: "14px"
    fontWeight: 500
    lineHeight: 1.4
  figure:
    fontFamily: "Barlow Semi Condensed, DejaVu Sans"
    fontSize: "8pt"
  figure-tick:
    fontSize: "7pt"
rounded:
  control: "5px"
  pill: "999px"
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
    backgroundColor: "{colors.launch}"
    textColor: "{colors.launch-ink}"
    rounded: "{rounded.pill}"
    padding: "0 16px"
    height: "32px"
  button-hover:
    backgroundColor: "{colors.launch-hover}"
  button-danger:
    backgroundColor: "{colors.danger-wash}"
    textColor: "{colors.danger}"
  input:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 8px"
    height: "32px"
  tab:
    typography: "{typography.tab}"
    backgroundColor: "{colors.launch}"
    textColor: "{colors.launch-ink}"
    rounded: "{rounded.pill}"
    height: "44px"
  tab-selected:
    textColor: "{colors.launch-ink}"
  mode-mark-live:
    backgroundColor: "{colors.command}"
    textColor: "{colors.command-ink}"
    rounded: "{rounded.control}"
    height: "24px"
  alert-danger:
    backgroundColor: "{colors.danger-wash}"
    padding: "8px"
  alert-caution:
    backgroundColor: "{colors.caution-wash}"
    padding: "8px"
  mission-brief:
    backgroundColor: "{colors.command}"
    textColor: "{colors.command-ink}"
    rounded: "{rounded.control}"
    padding: "24px"
  table-row:
    height: "28px"
  course-title:
    textColor: "{colors.course}"
---

# Design System: Disaster Response UAV Ops Console

## Overview

**Creative North Star: "Coastal Survey"**

A limestone map, a survey grid and blue-green panels frame the simulated coastal city. The launch briefing introduces the scenario and fleet. Once the simulator advances, the map and flight activity show what the fleet is doing.

**Key Characteristics:**

- Light by default, with a saved dark theme for night operations.
- A dominant map with a fixed survey grid and clear flight traces.
- Pinned alerts and tabular time and energy values.

## Colors

Limestone terrain and muted structures keep nominal activity quiet. Deep blue-green carries the briefing and flight activity. Warm tan identifies action buttons and red marks danger actions and alerts. Course blue marks the selected UAV and its remaining route. Hazard patterns include marsh ruling for flood, stipple for fire and crosshatch for no-fly zones. UAV class uses marker shape.

**The Line Form Rule.** Flown tracks are solid, planned routes are dashed (6/4), and task boundaries are dotted (1/3) at laptop scale. The selected plan uses 3 px legs, numbered control rings and double rings at charge stops.

Print figures use their established chart and semantic tokens through `src/uavsim/viz/style.py`. The proposed method uses purple with a solid line and circle markers. Distinct dashes, markers and hatches keep methods and activity readable in grayscale at 3.5 in single-column width.

## Typography

Barlow Semi Condensed provides compact, readable copy with 0.12em word spacing. Use tabular figures throughout and align table numbers right. A 38 px bold briefing heading leads the intro. A 23 px bold mission clock leads live status. Body copy is 14 px, tabs use medium weight and table text is 12 px.

## Layout

At the 1366 × 768 laptop anchor, a 58 px top bar and 52 px timeline span the map and 470 px operations column. Alerts sit above the scrollable views. A pinned overflow line shows the count and oldest unlisted alert.

The coarse-pointer tablet (768–1279 px) uses 44 px targets, a resizable operations sheet and a selection drawer in landscape. Narrow non-tablet layouts stack at 920 px. On tablets and at widths up to 480 px, the legend sits inside Layers.

At 2560 px and up, the wall display scales with viewport width and puts coverage and alerts above the map and the fleet below it. The wall shows up to four alerts in two columns and keeps the overflow control visible below the list.

## Elevation & Depth

Flat fills and 1 px rules separate the panels. The map layers terrain and grid, hazards, paths, then selectable markers and labels.

## Shapes

Action buttons use a pill shape. Form fields and the briefing have 5 px corners. Tables and alert rows have straight edges. Live mode uses a filled mark, replay a dashed outline and fixture a dotted outline.

## Components

- **Mission briefing and Run simulation.** Scenario, UAV and station counts and duration come from simulator state. Run requires the stream and sends `play` to `POST /sim/control`. Focus moves to the transport control. Running or advancing the live simulation replaces the briefing with flight activity.
- **Alert stack.** Danger sorts before caution, newest first within severity. Alerts stay above tabs and map layer controls until acknowledged. A stale banner shows data age while UAV markers and labels fade.
- **Operations views.** Fleet, Tasks, Energy, Replans and Mission use a selected tab underline and fill. Fleet SoC pairs a number with a reserve tick. The course panel adds reserve and margins in Wh and a visit-order table.
- **Mission timeline.** Elapsed time, event shapes and alert ticks describe the run. Replay adds a scrubber and labelled event jumps.

## Do's and Don'ts

- **Do** read console values from `frontend/src/design/tokens.json` via `theme.ts` and print values via `style.py`.
- **Do** keep both themes WCAG 2.2 AA, with visible keyboard focus, 44 px tablet targets and reduced-motion support.
- **Do** require confirmation for grounding a UAV or cancelling a critical task, with 10 s undo where supported. Keep algorithm switching in research mode.
- **Don't** use alert colors for branding or nominal states, or color alone for status.
- **Don't** present stale positions as live or present simulated results as field evidence.

## Console workspace

The Home launcher previews the scenario with a rendered survey map and pairs saved runs with their recorded counts. The Scenario Builder uses the same geometry and palette to place jobs, with coordinate fields for keyboard entry. Mission Control expands its inspector in place and keeps the same timeline, selected course and alerts. Debrief and Compare lead with recorded outcomes. Compare gives each metric a common scale and puts exact values and their denominators in the results table.

Workspace pages use a shared header with the product wordmark, centered text navigation and view controls. On narrower screens, the links wrap below the wordmark. On the field tablet the Builder setup collapses to give the map more room. The dedicated wall view retains the fleet strip and alert band.

Builder, Mission Control, Compare, History and Research share a locally hosted NovaDay backdrop with blue-gray surfaces, slate ink and warm tan primary actions. Its original video and poster are by Alexander. The panels use a stronger surface tint in dark mode, and reduced motion uses the still frame. [NovaDay on 21st.dev](https://21st.dev/community/gradients/novaday-2966f0b2-2382-49f6-b952-adb32843511a)

Zoomable maps show a labelled **Reset view** button in the lower-right corner. It restores the map centre and fits the full area to the current viewport.

Compare opens with a single metric bar chart below the results table and job comparison. The metric selector includes **All** to show the full set. Each chart uses a numbered vertical scale and planner indices taken from the table order. The header offers a CSV with the workload, planner statuses and unrounded results. Missing measurements are blank in the export.
