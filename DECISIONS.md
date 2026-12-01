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
