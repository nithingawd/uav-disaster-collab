# Phase 0: Project scaffolding + design handover

Date: 2026-11-28

## What was built

- Repo tree per PRD §12: `src/uavsim/<subpackage>/__init__.py` for every package, `tests/{unit,property,integration,regression,benchmarks}`, `configs/`, `scenarios/`, `notebooks/`, `docs/{decisions,design/shape,design/reviews,progress}`. Empty dirs hold a `.gitkeep`. Module files come in later phases.
- `pyproject.toml` (uv + hatchling, Python ≥ 3.11, `.python-version` = 3.12): runtime deps from §13 (numpy, scipy, shapely, networkx, ortools, pydantic, pyyaml, typer, rich, pandas, pyarrow, fastapi, uvicorn, websockets, matplotlib); optional extras `milp` (pulp, highspy) and `accel` (numba); dev group (pytest, pytest-cov, pytest-benchmark, hypothesis, ruff, mypy, pre-commit, stubs, httpx).
- Tool config:
  - ruff: lint + format. TID251 bans stdlib `random` and the global `numpy.random.*` functions everywhere except `core/rng.py`.
  - mypy: typed defs required everywhere; `strict = true` for core/energy/allocation/routing.
  - pytest: benchmarks disabled by default.
- `.pre-commit-config.yaml`: local hooks for ruff check, ruff format, mypy, and frontend lint and typecheck.
- `.github/workflows/ci.yml`, run on push and PR:
  - Python job: ruff, mypy, pytest, CLI smoke.
  - Frontend job: ESLint, Prettier, tsc, Vitest, build, Playwright e2e, `impeccable detect`.
- CLI `uavsim` (Typer + Rich) with `--version` and `hello`.
- ADRs: `0000-template.md`, `0001-simulation-first.md`, `0002-design-delegated-to-impeccable.md`.
- `frontend/`: Vite 8 + React 19 + TS 6, ESLint (typescript-eslint, react-hooks, prettier), Prettier, Vitest (jsdom + Testing Library) and Playwright. It renders a single empty `<main>` with **no styling**. The `src/{api,state,design,components,map,views}` folders follow §12.
- `README.md` and `.gitignore` (`runs/`, `node_modules/`, caches and local config are ignored).

Already present before this phase: `CLAUDE.md`, `PRODUCT.md`, `docs/design/impeccable-brief.md`, and the Impeccable skill (installed at user level).

## Acceptance criteria

| Criterion | Evidence |
|---|---|
| `uv sync && uv run pytest` passes | `tests/unit/test_cli.py::test_version_prints_version`, `::test_hello_smoke`: 2 passed |
| `uv run uavsim --version` prints version | `uavsim 0.1.0` |
| `npm --prefix frontend run build` succeeds | `dist/index.html`, `dist/assets/index-*.js` built |
| `PRODUCT.md` reflects the brief | present (written by `/impeccable init`) |
| CI runs lint + type-check + tests on push | `.github/workflows/ci.yml` (not yet run: there is no remote and nothing is committed) |

Also clean: ruff check and format, mypy (19 files), ESLint, Prettier, `tsc -b`, Vitest (1 passed), Playwright (1 passed), `npx impeccable detect --json frontend/` → `[]`.

## Deviations from the PRD

- **Markdown is excluded from ruff** (`extend-exclude = ["*.md"]`). ruff 0.17 formats Python code blocks inside Markdown, and it rewrote the illustrative code in `docs/PRD.md`. The PRD was restored byte-for-byte from `../PRD_UAV_Disaster_Management_v1.1.md`.
- **`--fast` dropped in CI.** `impeccable detect` reports that `--fast` is deprecated and ignored, so CI calls it without the flag. `CLAUDE.md` still lists `--fast`, which is harmless.
- **Node 22.12+, not 20+.** Vitest 5 and jsdom 31 require it; CI uses Node 22.
- **Impeccable is installed at user level** (`~/.claude/skills/impeccable`), not under `.claude/skills/impeccable/` in the repo.
- **No seed `DESIGN.md`.** The installed Impeccable's `init` writes `PRODUCT.md` only. `DESIGN.md` will be created at the first Phase 8B build; see ADR 0003.
- `/impeccable init` was re-run on 2026-11-28 and confirmed `PRODUCT.md`. The only change was pointing the spec references at `docs/PRD.md`.

## Open issues

- The product name is still undecided. The working title is used until one is chosen.
- CI is unverified until the repo is pushed to GitHub.
