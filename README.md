# uav-disaster-collab

Collaborative UAV disaster-response simulator: joint routing, task allocation and energy management
for a heterogeneous drone fleet, with a web ops console.

The specification is [docs/PRD.md](docs/PRD.md). Progress per phase is in [docs/progress/](docs/progress/).

## Setup

Requires Python 3.11+ with [uv](https://docs.astral.sh/uv/) and Node 22.12+ (Vitest 5 and jsdom need it; the PRD asks for Node 20+).

```bash
uv sync && npm --prefix frontend install
uv run pre-commit install
```

## Commands

```bash
uv run pytest -q && npm --prefix frontend test          # tests
uv run ruff check . && uv run ruff format --check .     # lint
uv run mypy src/uavsim && npm --prefix frontend run typecheck
uv run uavsim --version
npm --prefix frontend run build
```

## Local console demo

Start the API and frontend together with `uv run uavsim dashboard --research --open`.
Home opens without starting a mission. Use Scenario Builder to launch a live mission,
History to reopen results and Research to inspect the saved studies. Use the plain
`dashboard` command for an operator session.

On Linux, run `uv run uavsim desktop-shortcut` once from this checkout to create
`UAV Ops Console.desktop`. Open that shortcut from your file manager after setting up
the project dependencies. It starts the local research service and opens the browser.

[Replay and MP4 export](docs/replay.md) · [Console redesign](docs/design/shape/console-redesign.md)
