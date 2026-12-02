# Decisions: Phase 8B.13 replay animation + MP4 export

Taken autonomously (user asleep). Each: question, options, choice, why, how to reverse.

## D0. Worktree base
- Q: The worktree was created at 1799f42 (phase 6), not 375b04f (8B craft) as briefed.
- Choice: `git reset --hard 375b04f` before any work (worktree was clean).
- Reverse: n/a.

## D1. How the in-page animation plays
- Options: (a) server 5 Hz stream at a higher replay speed; (b) client-side tweening between
  stream states; (c) higher stream rate.
- Choice: (a). Replay sessions start at **20×** (`REPLAY_SPEED` in `api/sim_control.py`); the
  existing stream/map/time strip animate. The 90 min mission plays in ~4.5 min; at 5 Hz each
  update is 4 sim-s (a UAV moves a few pixels), which reads as motion.
- Why: no new code path, nothing to switch off for `prefers-reduced-motion` (no tweening is
  added; state still updates), and the sim measured ~56× real time max, so 20× is sustained.
- Reverse: change `REPLAY_SPEED`; operators can change Speed in the top bar anyway.

## D2. Run picker reachable without research mode
- Choice: the "Replay a saved run" picker shows in every non-fixture mode. In **live** mode
  Load asks `window.confirm` first (it replaces the live session), like Ground does.
  Algorithm switching stays research-only (PRD 21.4 #8).
- Copy is an engineering placeholder for Impeccable's clarify pass.
- Reverse: `TopBar.tsx`, the `ResearchControls` condition and `LEAVE_LIVE`.

## D3. World refetch on load
- Bug found: loading a run kept the live world (buildings). Store now refetches `/world` when
  `state.run_id` changes. Reverse: `handleMessage` in `state/store.ts`.

## D4. `--runs-dir`
- Kept default `runs/` (where `uavsim run` writes); documented pointing it at
  `reports/phase7/replanning/runs/replanning` in `docs/replay.md`.

## D5. Export rendering path
- Options: (a) record the live 5 Hz playback in real time; (b) frame-by-frame: seek the replay
  session, feed `/state` to the store, wait for deck.gl `onAfterRender`, composite.
- Choice: (b). Deterministic frames, no dropped frames, independent of tab/CPU speed. The WS
  stream is paused during export (states come from `GET /state`); afterwards the replay seeks
  back to where it was, paused, and the stream reconnects.
- Video: whole mission, 12 s × 15 fps = 180 frames (30 sim-s/frame), 1280×720, 4 Mbit/s.
  Constants `VIDEO` in `replay/export.ts`; band sizes in `tokens.json` `size.export`.
- Frame content: the map canvas (contain-fit) under a band with the dashed REPLAY mark, T+
  clock, run label, mission progress, in the theme's token inks via `ink()`.
- Reverse: `frontend/src/replay/export.ts`.

## D6. Encoder (attempt log)
1. **WebCodecs `VideoEncoder` H.264 (`avc1.640028`) + mp4-muxer 5.2.2** — first attempt.
   Probe: in Playwright Chromium 1255, `VideoEncoder` is undefined on `about:blank` (not a
   secure context) but present on `http://127.0.0.1`; avc/vp9/av1 all supported, `<video>`
   plays mp4/avc. Result: **works first time**, MP4 12 s / 180 frames, plays to end.
2. Fallback coded, not needed here: VP9-in-MP4 via the same muxer (if avc unsupported).
3. Fallback coded, not needed here: MediaRecorder `video/mp4` from `canvas.captureStream(0)`,
   frames paced in real time.
4. MediaRecorder WebM + JS remux: not implemented (1-3 cover current browsers). Next step if a
   target browser lacks all three.
- mp4-muxer is marked deprecated in favour of Mediabunny; chosen because it is small,
  dependency-free and stable. Reverse: swap for `mediabunny` in `webCodecsSink`.

## D7. Replay memory (blocker found and fixed)
- Attempt: CLI export while the 8100 API also held a replay → kernel OOM kill (12 GB python).
- Cause (pre-existing 8A): replay takes a deep-copied engine checkpoint every 300 sim-s; a
  late-mission copy is ~0.8-1 GB (planner/navigator caches), so a full replay held ~18 GB.
- Choice: `MAX_CHECKPOINTS = 3`; on overflow keep every other checkpoint and double the
  period. Backward seeks still restore from the nearest earlier checkpoint (or T0).
  Full export now peaks at 4.8 GB RSS. Test `test_replay_checkpoints_stay_bounded`.
- Reverse: raise `MAX_CHECKPOINTS`. Better long-term: drop planner caches before copying.

## D8. CLI `uavsim replay`
- PRD 9.13/14 names `uavsim replay runs/<id> --export mp4 --out x.mp4`; implemented.
  No Python Playwright and no ffmpeg on the machine, so the CLI serves the API (free port)
  and `frontend/dist` (free port) and runs `node frontend/scripts/export-replay.mjs`, which
  presses Export MP4 in headless Chromium: same rendering as the UI.
- The built console accepts `?api=http://127.0.0.1:<port>` (localhost only, validated) so one
  build serves any port. Without `--export`, `uavsim replay <dir>` serves the console with the
  run loaded.
- Verified by hand (no automated test: needs node + Chromium + a build); bad input paths are
  unit-tested.

## D9. Top bar overflow
- At 1280 px the top bar (nowrap) cut off the run picker / Export MP4. Added
  `overflow-x: auto` on `.topbar` so every control stays reachable. The tablet layout is
  another agent's; this only touches the laptop bar. Reverse: `console.css`.

## D10. Git identity
- No git identity configured; commits use `-c user.name=Claude -c user.email=noreply@anthropic.com`.
