# 0003: DESIGN.md is created at the first Impeccable build, not in Phase 0

- Status: accepted
- Date: 2026-11-28
- PRD sections: §14 Phase 0 task 7, §21.2, §21.5 step 0

## Context

The PRD expects `/impeccable init` to produce `PRODUCT.md` and a seed `DESIGN.md`. The installed
Impeccable version separates the two: `init` records product truth only and never writes or offers
`DESIGN.md`. The visual world, and so `DESIGN.md`, is created by Impeccable's new-work flow the
first time a surface is built. A seed written now would contain no decided visuals, but Impeccable
would still read it as the visual authority.

## Decision

Phase 0 ships `PRODUCT.md` only. `DESIGN.md` is written by Impeccable at PRD §21.5 step 3 (the first
console build in Phase 8B), after the `shape` plans in steps 1–2 are approved. §21.2 asks for
command-name differences to be recorded in `DESIGN.md`. Until that file exists, they live here:

| PRD §21.5 | Installed Impeccable |
|---|---|
| step 0 `init` → PRODUCT.md + seed DESIGN.md | `init` → PRODUCT.md only |
| step 3 `craft` | `craft` is a deprecated alias for an ordinary new-work build; it establishes the visual world and writes DESIGN.md |
| CI `detect --fast` | `--fast` is deprecated and ignored; plain `detect` |

## Consequences

- Until Phase 8B, `CLAUDE.md`'s "read DESIGN.md before frontend work" means: there is no visual
  authority yet, so frontend work stays unstyled placeholders.
- The Phase 0 acceptance criteria are unaffected; they only require `PRODUCT.md`.
