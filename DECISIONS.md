# Phase 8B decisions (autonomous overnight run)

Each entry: question, options, choice, why, how to reverse. Entries marked **[CHECK]** are
ones the user should double-check.

## D1. Typeface
- Question: which condensed workhorse sans with tabular figures (shape brief §3)?
- Options: Barlow Semi Condensed, Roboto Condensed, IBM Plex Sans Condensed (on Impeccable's overused list), system UI.
- Choice: **Barlow Semi Condensed** (OFL), self-hosted in `frontend/src/design/fonts/`.
- Why: plain highway-signage character, legible small, condensed like ISOM control
  numerals. The OFL licence allows embedding in the PDF figures.
- Reverse: change `font.family` in `tokens.json` and replace the font files.

## D2. Map pattern rendering
- Question: how to draw hazard patterns (marsh ruling, hatch, stipple) with 5,620 buildings on the map?
- Options: SVG map (native patterns, slow at 5,620 shapes), deck.gl + FillStyleExtension with a runtime pattern atlas.
- Choice: **deck.gl + `@deck.gl/extensions` 9.4.2**, with a pattern atlas drawn on a canvas from tokens.
- Why: keeps the 8A WebGL map and its performance budget.
- Reverse: drop the extension and use plain fills.

## D3. Chart helpers
- Choice: `d3-scale` 4.0.2 + `d3-shape` 3.2.0, drawing plain SVG (approved in the shape brief).

## D4. Token file shape
- Question: how are themes represented?
- Choice: `tokens.json` holds `theme.dark` and `theme.light` ink sets, plus shared type,
  space, size and motion. `design/theme.ts` writes them as CSS variables. The chart tokens
  for print are light-theme inks (figures brief §3).
- Reverse: edit `tokens.json`. No component holds a raw value.

## D5. Default theme
- Question: which theme does a first visit open in?
- Options: the OS preference, or always dark.
- Choice: **dark** until the operator switches (the choice is remembered in localStorage).
- Why: the approved brief is dark first, for night operations in dim tents. Headless and
  daylight browsers report "light", which put the anchor theme second.
- Reverse: `initialTheme()` in `frontend/src/state/store.ts` → return `preferredTheme()`.

## D6. A fifth tab, "Mission" **[CHECK]**
- Question: where do KPIs, comm components and the event log live? The brief lists four
  tabs (Fleet, Tasks, Energy, Replans).
- Options: squeeze them into Energy or Replans, or add a Mission tab.
- Choice: **a Mission tab** (KPIs, wind, comm components per group, event log with Jump in
  replay).
- Why: they serve neither the energy nor the replan question, and the event log needs
  room for jump-to-event (operator check 7).
- Reverse: drop `"mission"` from `TABS` in `store.ts` and move `MissionView`.

## D7. Ground / Release on the course card
- Choice: the ground and release actions moved from every fleet row to the selected UAV's
  course card (brief §6: the course card carries the ground and recall actions).
- Why: one destructive button per screen instead of 13; the operator acts on the UAV they
  are looking at. Confirmation and the 10 s undo are unchanged.

## D8. Map pattern scale and quiet buildings
- Choice: fill patterns repeat at `size.map.pattern-scale` = 8 (they repeat in metres);
  buildings use a fill one step off the ground with no outline.
- Why: at scale 1 the patterns rendered as flat fills, and outlined buildings (5,620 of
  them) overpowered hazards and plans ("quiet when nominal").
- Reverse: `tokens.json` `size.map.pattern-scale` and the building inks.
