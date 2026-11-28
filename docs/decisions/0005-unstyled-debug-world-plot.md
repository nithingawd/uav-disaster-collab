# 0005: `uavsim plot-world` is an unstyled engineering debug figure

- Status: accepted
- Date: 2026-11-28
- PRD sections: §9.12, §14 Phase 1 task 7, §21.1, §21.4 item 15

## Context

Phase 1 asks for a quick static plot to check the world visually. Figure styling belongs to
Impeccable, and the Matplotlib style must come from `frontend/src/design/tokens.json` through
`viz/style.py`. Neither `tokens.json` nor `DESIGN.md` exists yet (ADR 0003).

## Decision

- `viz/plots.py` uses Matplotlib defaults throughout: default colour cycle, default colormap,
  default markers. It contains no colour, size or font literals. Each layer reuses the colour
  Matplotlib assigned to its first artist.
- `viz/style.py` is the only place with styling values. For now it returns empty rcParams and
  a single placeholder figure size, so the 10 km map is readable.
- The figure is for engineering verification only. It is not a report figure or a design
  artifact.

## Consequences

- The default 10-colour cycle wraps, so some layers share a colour (for example "comm blackout"
  and "task ASSESS"). Read the figure together with its legend. Do not use it in reports.
- In Phase 8, Impeccable's tokens populate `style.rc_params()`, and the figure picks them up
  without code changes in `plots.py`.
