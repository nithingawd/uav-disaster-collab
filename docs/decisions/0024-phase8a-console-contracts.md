# 0024: Phase 8A engineering contracts (token paths, stream order, figure data)

- Status: accepted
- Date: 2026-12-02
- PRD sections: §9.12 (console, figures), §9.13 (API), §14 Phase 8A, §21.4 (non-negotiables)

## Context

Phase 8A builds the console's data plumbing and the figure content with no visual
decisions. A few interfaces had to be fixed so that 8B (Impeccable) can design on top of
them. The PRD does not specify them.

## Decisions

### 1. Design-token paths read by `viz/style.py`

`viz/style.py` converts `frontend/src/design/tokens.json` to Matplotlib rcParams. It reads
these paths. Each value may be plain or a DTCG token object (`{"$value": ...}`), and a
missing path keeps the Matplotlib default:

| Token path | rcParams |
|---|---|
| `color.chart.background` | `figure.facecolor`, `axes.facecolor`, `savefig.facecolor` |
| `color.chart.text` | `text.color`, `axes.labelcolor`, `xtick.color`, `ytick.color` |
| `color.chart.axis` | `axes.edgecolor` |
| `color.chart.grid` | `grid.color` |
| `color.chart.categorical` (list) | `axes.prop_cycle` |
| `font.family.chart` | `font.family` |
| `font.size.chart` (pt) | `font.size` |
| `size.chart.figure_in` ([w, h]) | `figure.figsize` |
| `size.chart.line_width` | `lines.linewidth` |
| `size.chart.dpi` | `savefig.dpi` |

Series with a fixed meaning read `color.semantic.<meaning>`: `activity.{task, transit,
charging, queue}`, `station.{occupancy, queue, offline}`, `variant.<name>`, `uav.<id>`.
Without it they use Matplotlib's cycle (`Cn`), so one meaning keeps one colour once the
token exists (PRD 21.4 item 2). Impeccable may rename these paths in 8B. If it does, only
`_RC` and the `semantic_color` names change.

### 2. `WS /stream` carries a collection's key order when it changes

The server orders collections in its own way: tasks by id, hazards by kind then id,
alerts by acknowledgement then newest first. A client that applies upserts in place and
appends new keys drifts from that order. A live check showed it: the reduced task list
differed from a fresh full state only in order. `Delta.order[collection]` is the full
key list, sent only when keeping and appending would give a different order. With it, the
frontend reducer rebuilds the server state exactly. Checked live: 19 messages including
an operator-added task and a grounding gave a state equal to a fresh full state.

### 3. Run summary fields for the figures

- `kpi_extras.critical_response_times_s`: per-task response times of priority-5 tasks,
  for the response-time CDF. The mean is still `kpis.critical_response_time_s`.
- `per_uav.<id>.reserve_floor_wh`: the emergency reserve floor (battery floor plus the
  reserve's fixed part), drawn on SoC traces (PRD 21.4 item 4). The console uses the live,
  position-dependent reserve from the API instead.
- `uavsim figures <exp_dir>` uses only the **newest run per seed**, because rerunning an
  experiment adds run directories next to the old ones (run ids start with a UTC time).

### 4. Unstyled map placeholder

deck.gl layers set no colours or sizes. Two settings are not design choices but keep the
placeholder readable. Area layers are outlines only, so stacked areas stay visible.
Widths and radii are in pixels, so they do not vanish at a 10 km zoom. 8B replaces both.

deck.gl positions its canvas absolutely at full size. In a browser the map then covered
the page and blocked every operator control. The browser test found this, since jsdom
mocks the map. The map gets a bounded box: one placeholder value, `MAP_BOX` in
`frontend/src/design/placeholder.ts`, kept in `design/` as CLAUDE.md requires. 8B replaces
it with the real layout.

## Consequences

- Experiments run before this ADR have no response-time list or reserve floors. Their
  figures skip the CDF and the reserve lines.
- The frontend's generated client (`src/api/schema.d.ts`) must be regenerated after any
  API model change: `npm --prefix frontend run gen:api`.
