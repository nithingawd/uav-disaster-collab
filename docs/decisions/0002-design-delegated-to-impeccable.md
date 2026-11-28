# 0002: Design delegated to Impeccable

- Status: accepted
- Date: 2026-11-28
- PRD sections: §21

## Context

The ops console and report figures need a coherent, safety-critical visual language. Ad-hoc styling
by engineering would be inconsistent and would mix design choices into code.

## Decision

All visual and UX decisions (layout, colour, type, icons, map and chart styling, motion, states, UI
copy) are made through `/impeccable` commands and recorded in `DESIGN.md`, which is authoritative for
visuals. Engineering owns what information and functions exist, data contracts, performance budgets
and the non-negotiables in PRD §21.4. Styling values live only in `frontend/src/design/` and
`src/uavsim/viz/style.py`. Until Impeccable has designed a surface, engineering UI work uses unstyled
placeholders.

## Consequences

- Phase 0 ships an unstyled frontend shell.
- Changing a functional requirement for design reasons needs an ADR and human approval.
- `npx impeccable detect` runs in CI on `frontend/`.
