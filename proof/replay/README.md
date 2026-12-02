# Proof: replay animation + MP4 export (Phase 8B.13)

All files here were written by the Playwright spec `frontend/tests/e2e-replay/replay.spec.ts`
(config `frontend/playwright.replay.config.ts`, API on 8100, preview on 4183) with
`REPLAY_PROOF=<this folder>`, against the saved run
`reports/phase7/replanning/runs/replanning/<…>_s10_1799f42` (earthquake_city_default,
energy_aware_insertion, 90 min mission), on 2026-12-02.

| File | How it was made | Checks it passed |
|---|---|---|
| `replay-1.png`, `replay-2.png` | Full-page screenshots of the console in replay mode after pressing **Play** (T+00:01:35 and T+00:03:37 in the run used while writing; each run of the spec takes them ~6 s apart). REPLAY mark (dashed) in the top bar, Pause button shown, map and fleet table moving. | Mission clock advanced between two reads; two screenshots of the map canvas differ byte for byte; after **Pause** the clock stays still. |
| `replay.mp4` | The spec loads the run, clicks **Export MP4** in the top bar and saves the browser download. Rendered in the page: 180 frames, each a seek of the replay session, drawn by the real deck.gl map and composited with a band (REPLAY mark, T+ clock, run label, mission progress) in token inks, encoded with WebCodecs H.264 and muxed by mp4-muxer. | Top-level boxes `ftyp, moov, mdat` (fast start); `mvhd` duration 12 s; codec `avc1` with `avcC`; `stsz` = 180 frames (15 fps × 12 s, whole 90 min mission); 3.5 MB; loaded in a `<video>` in Chromium: duration 12 s, 1280×720, played to `ended` (see `checks.json`). |
| `replay-frames.png` | `node frontend/scripts/mp4-contact-sheet.mjs proof/replay/replay.mp4 proof/replay/replay-frames.png`: Chromium decodes the MP4 and draws the frames at 0, ⅓, ⅔ and the end. | Shows T+00:00:00, T+00:30:11, T+01:00:21, T+01:30:00 with hazards spreading and UAVs moving: the video animates the whole mission. |
| `checks.json` | Written by the spec from the downloaded file and the in-browser playback. | |

The CLI path was also run by hand:
`PYTHONPATH=src python -m uavsim.cli replay <run dir> --export mp4 --out cli.mp4` → 3.46 MB,
`avc1`, 180 frames, 83 s wall time, peak RSS 4.8 GB (after bounding replay checkpoints).
