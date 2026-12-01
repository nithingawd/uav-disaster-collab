# Shape: Report Figures

Status: **approved by the user on 2026-12-02** (PRD 21.5 gate), as written.
Date: 2026-12-02. Inherits the approved console direction (`docs/design/shape/console.md`,
Orienteering Course). Inputs: PRODUCT.md ("one language from console to paper"), PRD §9.12,
§16 (experiments E1–E7), the 8A figure content (`src/uavsim/viz/plots.py`, ADR 0024).

## 1. Job and audience

- **Mode: Read.** Reviewers and examiners read a two-column paper (IEEE/ACM style). They
  must see from one figure whether the joint method beats the baselines, and by how much,
  with uncertainty.
- The researcher makes the figures with `uavsim figures <exp_dir>` from real runs only
  (PRODUCT.md: truthful data).

## 2. Outcome and proof

- Each figure answers one question and needs no legend hunting:
  - KPI comparison;
  - SoC safety (traces against the reserve);
  - fleet activity (the Gantt chart);
  - station load (occupancy and queue);
  - critical response (CDF);
  - the trade-off (Pareto front);
  - scalability.
- Proof is the data itself: 95 % bootstrap CIs on every comparison, *n* stated, no
  smoothing that hides variance.

## 3. Direction (inherited, translated to print)

- **Paper is the light theme**, the near-native ISOM rendition. It uses the same inks as
  the console, so a reader who has seen the console reads the figures without a key.
- **The course purple marks the proposed method** (joint energy-aware planning) in every
  figure, as it marks the plan in the console. Baselines use neutral inks in a fixed order.
  One variant keeps one ink, dash and marker across all figures (`color.semantic.variant.*`
  tokens, ADR 0024).
- **Activities and hazards keep their console encodings:** task, transit, charging and
  queue each get an ink plus a fill pattern, so they read in grayscale.
- **Grayscale-safe by construction:** every series differs by line style or marker or fill
  pattern as well as ink. Checked by rendering each figure in grayscale.

## 4. Scope and boundaries

- In scope: the seven figure kinds in `viz/plots.py`, styled only through
  `frontend/src/design/tokens.json` → `viz/style.py`, plus the Phase 2/3 validation figures
  re-rendered in the same style (PRD 8B.11).
- Out of scope: changing what the figures compute (8A content stays), new figure kinds,
  and animation export (8B.13).
- Anti-goals:
  - chartjunk: no in-plot titles, no shadows, no 3D, no background fills, no gridlines
    heavier than hairlines;
  - decorative colour;
  - legends that force eye travel when direct labels fit.

## 5. Formats and ranges

| | Single column | Double column |
|---|---|---|
| Width | 3.5 in (88 mm) | 7.16 in (182 mm) |
| Height | 2.2–2.6 in | 2.4–3.2 in |

- Text ≥ 7 pt at print size: ticks 7 pt, labels 8 pt.
- Output: vector **PDF** with embedded fonts (Type 42) for the paper, and **PNG at 300 dpi**
  for previews and the report Markdown.
- Data ranges:
  - 2–6 variants per comparison;
  - 10–30 seeds;
  - 5–40 UAVs in a Gantt or SoC figure. Above 13 rows the Gantt is double-column, and SoC
    traces become small multiples by class.
- No titles inside figures (captions carry them). Units always shown. Axis labels in
  sentence case.

## 6. Per-figure intent

- **KPI comparison:** dot plus 95 % CI whisker per variant, sorted by effect, the proposed
  method first in purple. Replaces bars (a mean with a CI reads better as a point; bars
  imply a meaningful zero). Optional faint per-seed dots behind each estimate.
- **SoC traces:** one line per UAV in neutral ink, the selected or low-margin ones
  emphasised. Each UAV's **reserve floor** is a dashed line at the same ink, so the margin
  is visible (PRD 21.4 item 4).
- **Activity Gantt:** rows per UAV grouped by class, ink plus pattern per activity, and
  event onsets (failure, outage) marked as thin vertical rules with direct labels.
- **Station occupancy:** step lines for occupied pads and queue, with offline periods as a
  hatched band.
- **Response-time CDF:** step lines with direct end labels, *n* in the label.
- **Pareto (PWC vs. energy per task):** points with CI crosses, the front as a dashed line,
  variant names set beside points. No legend.
- **Scalability:** lines with markers against fleet size, CI bands as hairline whiskers, and
  direct labels.

## 7. Constraints and open decisions

- Styling values only in `tokens.json` (via `viz/style.py`). `plots.py` sets content.
- Fonts: the console's condensed workhorse family if its licence allows PDF embedding,
  otherwise a metric-compatible open face. Chosen in `craft`.
- Exact inks, dash patterns, markers and sizes are set in `craft` and recorded in
  `DESIGN.md`.
- After approval: `craft` builds the console and the tokens. The figures get their tokens
  then and are reviewed in step 8B.11 with a contact sheet.
