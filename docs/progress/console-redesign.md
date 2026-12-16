# Console redesign progress

The approved [shape proposal](../design/shape/console-redesign.md) is implemented across Home, Scenario Builder, Mission Control, Debrief, Compare, History and Research. The local launcher opens Home in a research-enabled session. The standard dashboard starts an operator session.

## Verification

- The Chromium rehearsal exercised map placement in Builder, live launch, the first assigned course and its energy projection, task injection while paused, return from History, partial autosave, Debrief, reconstruction in Replay, planner comparison and study figures. The rehearsal used the real FastAPI stream and wrote run artifacts to a temporary directory.
- The browser rehearsal captured the laptop workspace at 1366 × 768, the tablet Builder at 1024 × 768 and the wall display at 2560 px. Compared and historical metrics were read from run artifacts. The wall used the existing nominal design fixture. A second rehearsal rendered Home in dark mode, replayed the saved December 15 earthquake and started a fresh assessment session without restarting the service.
- The focused Python suite passed 70 API, scenario and CLI tests. The comparison regression also passed with four planners, including cancellation and retry, matched initial jobs and reused timed inputs. Failed session replacement, stale commands, archive replay and research authorization were covered. The broad Python run was stopped after failures and did not produce a complete result.
- All 40 frontend unit tests passed. Type checking, the production build, Ruff, mypy and the Impeccable detector passed. ESLint reported only the existing Fast Refresh warnings. The preview build reported its large-bundle warning.
- All three rendering-budget checks passed after the first telemetry frame was made independent of the geometry request. First state rendered in 669 ms for 13 live aircraft and 612 ms for the 40-aircraft fixture. Browser frame rates were 58.7 and 24.6 FPS respectively. The 40-aircraft fixture received 5.1 stream messages/s. The live sample received 0.3 messages/s while initial planning was underway. [Raw measurements](../../proof/perf/console-redesign.json)
- In the one-aircraft rehearsal, the first assignment appeared 2.09 s after launch and the initial planner call took 0.50 s. The paired 60 s headless cases recorded 0.36 s of tick compute for Energy-Aware Insertion and 0.70 s for Greedy Nearest. The MP4 export was verified as 12.0 s of H.264 video at 1280 × 720.

Operator timing with unfamiliar reviewers and validation on a physical tablet or wall display remain separate acceptance checks.
