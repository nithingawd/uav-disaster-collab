# Decisions: Phase 8B.11 report figures

Taken autonomously (user asleep). Each entry: question, options, choice, why, how to reverse.

## D1. Worktree base commit
- Q: The worktree started at 1799f42, the brief says base 375b04f (phase-8b).
- Options: work on 1799f42; reset to 375b04f.
- Choice: `git reset --hard 375b04f` (1799f42 is its ancestor; the worktree was clean).
- Why: figures.md, tokens.json and the 8A style contract exist only on phase-8b.
- Reverse: n/a (nothing was lost).

## D2. Exact print encodings (figures.md §7 leaves them to `craft`; no DESIGN.md exists)
- Q: Which dashes, markers, hatches and sizes?
- Choice (all in `frontend/src/design/tokens.json`, read only by `viz/style.py`):
  - `figure.series.dashes`: solid, [4,1.5], [1.2,1.2], [4,1.2,1.2,1.2], [2,1], [6,1.5,1.2,1.5,1.2,1.5]
    (in line widths), paired 1:1 with `color.chart.categorical`.
  - `figure.series.markers`: o, s, ^, D, v, P.
  - `figure.hatch.activity`: task solid, transit `////`, charging `....`, queue `xxxx`;
    `figure.hatch.station.offline`: `////`. Pattern lines are drawn in paper ink over the fill.
  - `size.chart`: single 3.5x2.4 in, wide 7.16x2.8 in, map 7.16x6.4 in; hairline 0.35 pt (grid,
    hatch, scalability whiskers); axis 0.6 pt; ticks 2.5 pt; marker 4 pt; label offset 3 pt;
    muted line 0.6 pt. `font.size.chart` 8 (labels), `font.size.chart_tick` 7 (ticks, legends).
  - `figure.alpha.seed` 0.3, `figure.errorbar.capsize` 0, no top/right spines, frameless
    legends, `figure.image.cmap` Greys (debug map heights), `figure.output.fonttype` 42.
  - New semantic inks: `soc.trace` #8D897D (plan-other), `soc.emphasis` #1B1F1C (ink),
    `event.failure` #B3121F (light danger), `figure.reference` #454B44 (ink-2; Pareto front,
    cruise-speed line).
- Why: values reuse the light-theme inks of the console; dash/marker cycles are maximally
  distinct in grayscale; sizes meet the ≥7 pt rule.
- Reverse: edit the tokens; no code change needed. Impeccable `critique` may revise them.

## D3. Stable variant -> style mapping
- Q: How does one variant keep one ink/dash/marker across figures?
- Choice: `plots.variant_styles`: variants whose name contains `joint`, `replanning` or
  `proposed` come first, then all others sorted by name; position i gets `style.series_style(i)`.
  Position 0 is course purple, solid, circle. A `color.semantic.variant.<name>` token overrides
  the ink (ADR 0024).
- Why: deterministic per experiment and independent of row order in results.csv.
- Limit: the mapping is stable within one experiment's variant set; two experiments with
  different variant sets can give a baseline different styles.
- Reverse: change `PROPOSED` / `variant_styles` in plots.py.

## D4. KPI sort order ("sorted by effect" and "proposed first")
- Choice: proposed method on the top row, the rest by mean, largest first. Per-seed dots drawn
  faint on the row (no jitter: no RNG needed). `plot_kpi_bars` keeps its name (callers unchanged).
- Reverse: the `rows` line in `plot_kpi_bars`.

## D5. SoC traces
- Choice: all UAVs in muted neutral ink (thin, solid); the UAV with the least margin over its
  reserve floor (or the lowest SoC if no floor) emphasised in ink and directly labelled.
  Reserve floors dashed in the same ink and width. Above 13 UAVs and with classes known
  (from `per_uav.cls`): one panel per class, double column.
- Note: the phase7 runs predate `per_uav.reserve_floor_wh`, so the proof SoC figures show no
  floor. No fallback (a static fraction would misstate the dynamic reserve). Re-running the
  experiment adds the floors.
- Reverse: `plot_soc_traces`.

## D6. Gantt events
- Choice: a UAV's first FAILED tick is a thin rule in its row, in `event.failure` ink, with a
  legend entry ("failure") rather than a per-row text label (labels collided with bars). The
  activity legend sits above the axes in one row. Station outages are shown in the station
  figure (hatched band), not in the Gantt (the ticks table has no station data).
- Reverse: `plot_activity_gantt`.

## D7. Station occupancy layout
- Choice: up to 2 stations stacked single column; more stations in a 2-column grid at double
  width, shared axes, integer y ticks, one shared legend above.

## D8. Direct labels
- CDF: each curve labelled at a staggered quantile (0.25..0.75) with its marker, label up-left.
- Pareto: names beside points, front dashed in reference ink, no legend (the caption states
  that dashed = front). Scalability: names at each curve's last point.
- Station and Gantt keep a compact legend above the axes (activity/series keys do not fit as
  direct labels).

## D9. Validation figures (Phase 2/3 + debug map)
- Choice: token style; in-figure titles and suptitles removed; power-vs-speed is one row of
  class panels (double column) with panel names above each axes (annotations, not titles) and
  one shared legend; endurance-vs-payload uses direct labels; world map uses the `map` size,
  gray height ramp, legend outside, point layers differ by marker (layers past the 6 styles
  drawn hollow). The world-map title (scenario, t, seed) is dropped; the CLI prints t and the
  snapshot hash.
- Reverse: `plot_world` / energy functions in plots.py.

## D10. Output
- `save_report_figures` and `save_energy_plots` write `<stem>.png` (300 dpi) and `<stem>.pdf`
  (Type 42, which Matplotlib 3.11 embeds as CIDFontType2) and return both paths.
  `save_world_plot` keeps its single given path. Saving happens inside the token rc context
  (savefig reads dpi and the font type at save time).

## D11. Fonts
- Barlow Semi Condensed Regular/Medium/SemiBold/Bold TTF + OFL.txt downloaded from the
  google/fonts repo into `src/uavsim/viz/fonts/` (OFL allows embedding). `style.register_fonts`
  adds them to Matplotlib's font manager; `font.family` is `[token, "DejaVu Sans"]` so a
  missing face falls back without error.

## D12. Contact sheet
- Choice: `plots.write_contact_sheet(paths, out)` plus `uavsim figures --contact-sheet`.
  Each PNG shown at its print width (CSS 96 px/in) in colour and in grayscale, with its PDF
  link. `proof/figures/` holds the phase7/replanning report figures and `validation/`
  (energy + world at t=700).
- Not in the proof: response CDF (phase7 runs have no `critical_response_times_s`) and
  scalability (no `n_uavs` sweep); both are covered by unit tests.

## D13. Commit identity
- Q: git has no user.name/email configured in this environment.
- Choice: commit with a one-off `-c user.name="Claude (agent)" -c user.email=noreply@anthropic.com`; git config untouched.
- Reverse: `git commit --amend --reset-author` after setting your identity.
