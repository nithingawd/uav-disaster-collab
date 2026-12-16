# Replaying a saved run and exporting it as MP4

## In the console

```bash
uv run uavsim dashboard                       # offers the runs in runs/ (written by `uavsim run`)
uv run uavsim dashboard --runs-dir reports/phase7/replanning/runs/replanning
```

`--runs-dir` is a folder with one saved run per subfolder (`config.yaml`, `summary.json`, …).
Open **History**, select a saved run, and choose **Replay** from its debrief. If a live mission has unsaved results, choose **Save and continue**, **Discard**, or **Cancel**. **Play**, **Pause**, **Speed** (default 20×) and the time strip drive playback. Newly saved console runs include timed operator inputs. Older archives replay from configuration, and the debrief marks whether those inputs are available.

To start a fresh interactive mission from the same configuration, use **Start live copy**. The saved run and its original results stay in History.

**Export MP4** (Mission Control top bar in replay) renders the whole mission into a 12 s, 15 fps, 1280×720
H.264 MP4 from the replay view and downloads it. Progress is shown; **Cancel** stops it. It
needs a browser with WebCodecs (Chrome/Edge, recent Firefox/Safari) or MediaRecorder MP4.

Or directly: `uv run uavsim replay runs/<run_id>` (API + dev server with that run loaded).

## Headless

```bash
npm --prefix frontend run build      # once
uv run uavsim replay runs/<run_id> --export mp4 --out mission.mp4
```

This serves the API and the built console on free ports and runs
`frontend/scripts/export-replay.mjs`, which opens the console in headless Chromium, presses
Export MP4 and saves the download: the same rendering a user gets. Needs `node` and the
Playwright Chromium (`npx playwright install chromium`).

## Tests

```bash
cd frontend
UAVSIM="uv run uavsim" REPLAY_RUNS=reports/phase7/replanning/runs/replanning \
  npx playwright test -c playwright.replay.config.ts
```
