# CLAUDE.md

## Project
Collaborative UAV disaster-response simulator: joint routing, task allocation, energy management.
The full spec is in docs/PRD.md. It is the source of truth; read the relevant sections before coding.

## Rules
- Work ONE phase at a time (PRD Section 14). Do not start the next phase until the phase gate passes.
- Before coding a phase: summarise the tasks and acceptance criteria and list the files you will create/change.
- Follow the repo structure in PRD Section 12 exactly. Follow the interfaces in Sections 7 and 9.
- All randomness via the seeded RNG from core/rng.py. Never call random/np.random globals.
- All algorithms are pluggable via registries + config (strategy pattern). No hard-coded algorithm choice.
- Every plan must pass allocation/validator.py in tests.
- Type hints everywhere; mypy --strict for core/, energy/, allocation/, routing/.
- Write tests alongside code (unit + property tests listed in PRD Section 15).
- At the end of each phase, write docs/progress/phase-N.md: what was built, test results, deviations from the PRD, open issues.
- If the PRD is ambiguous, choose the simplest option consistent with it, record it as an ADR in docs/decisions/, and continue.
- Run experiments and parallel tests with at most 8 worker processes (`processes:` in experiment configs, ProcessPoolExecutor sizes). Each worker holds a full simulation; 18 workers ran the 15 GB dev machine out of memory.

## Design (all design decisions belong to Impeccable — PRD Section 21)
- Never make visual/UX decisions yourself. Layout, colour, type, icons, map styling, chart styling,
  motion, states and UI copy are decided via /impeccable commands and recorded in DESIGN.md.
- Before any frontend or figure work: read PRODUCT.md and DESIGN.md. DESIGN.md is authoritative for visuals.
- Follow the command sequence and gates in PRD 21.5. Stop for human approval after every `shape`.
- Non-negotiables in PRD 21.4 (safety semantics, accessibility, performance) override any design choice.
- Styling values only in frontend/src/design/ and src/uavsim/viz/style.py. No hard-coded colours/sizes elsewhere.
- Engineering-only UI work (API client, state, data binding) uses unstyled placeholders.
- To change a functional requirement for design reasons: write an ADR and ask, never silently change it.

## Commands
- Install: uv sync && npm --prefix frontend install
- Tests: uv run pytest -q && npm --prefix frontend test
- Lint/format: uv run ruff check . --fix && uv run ruff format . && npm --prefix frontend run lint
- Types: uv run mypy src/uavsim && npm --prefix frontend run typecheck
- Design lint: npx impeccable detect --fast --json frontend/
- Run sim: uv run uavsim run --config configs/default.yaml
- Console: uv run uavsim dashboard   (starts API + frontend dev server)

## Definition of Done (per phase)
1. All phase acceptance criteria met (show evidence: test names / command output).
2. pytest green, ruff clean, mypy clean (and frontend lint/typecheck/tests + impeccable detect when frontend changed).
3. docs/progress/phase-N.md written.
