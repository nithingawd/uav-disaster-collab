import { scaleLinear } from "d3-scale";
import { useState } from "react";
import { api, API_URL, type WorldStatic } from "../api/client";
import { ScenarioMap } from "../map/ScenarioMap";
import { met } from "./format";
import {
  type Capabilities,
  type Comparison,
  type Preview,
  type Run,
  type RunDetail,
  message,
  number,
  percent,
  plannerName,
  result,
  runPath,
  text,
  title,
  useResource,
} from "./workspaceData";

export function DataState({
  error,
  retry,
  children,
}: {
  error?: string;
  retry?: () => void;
  children?: string;
}) {
  return (
    <div className="workspace-feedback" role={error ? "alert" : "status"}>
      {error ?? children ?? "Loading simulator data…"}{" "}
      {error && retry && (
        <button className="btn" onClick={retry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function RunMetrics({ run }: { run: Run }) {
  const c = run.counts ?? {};
  const k = run.kpis;
  const unfinished =
    typeof c.tasks_released === "number" &&
    typeof c.tasks_completed === "number" &&
    typeof c.tasks_expired === "number"
      ? Math.max(0, c.tasks_released - c.tasks_completed - c.tasks_expired)
      : null;
  return (
    <dl className="result-metrics">
      <div>
        <dt>Completed / released</dt>
        <dd>
          {number(c.tasks_completed)} / {number(c.tasks_released)}
        </dd>
      </div>
      <div>
        <dt>Expired / unfinished</dt>
        <dd>
          {number(c.tasks_expired)} / {number(unfinished)}
        </dd>
      </div>
      <div>
        <dt>Priority-weighted completion</dt>
        <dd>{percent(k.pwc)}</dd>
      </div>
      <div>
        <dt>Completed by deadline / released</dt>
        <dd>{percent(k.deadline_satisfaction_rate)}</dd>
      </div>
      <div>
        <dt>Energy per completed job</dt>
        <dd>
          {typeof k.energy_per_task_wh === "number"
            ? `${number(k.energy_per_task_wh, 1)} Wh`
            : "Unavailable"}
        </dd>
      </div>
      <div>
        <dt>Mean critical response</dt>
        <dd>
          {typeof k.critical_response_time_s === "number"
            ? `${number(k.critical_response_time_s, 1)} s`
            : "Unavailable"}{" "}
          <small>
            {number(c.critical_started)} / {number(c.critical_released)} critical started
          </small>
        </dd>
      </div>
      <div>
        <dt>Battery depletions / collisions</dt>
        <dd>
          {number(k.battery_depletion_events)} / {number(c.collisions)}
        </dd>
      </div>
      <div>
        <dt>Reserve violations / emergencies</dt>
        <dd>
          {number(k.reserve_violations)} / {number(c.emergency_landings)}
        </dd>
      </div>
    </dl>
  );
}

export function RunTable({
  runs,
  capabilities,
  selected,
  onSelect,
}: {
  runs: Run[];
  capabilities?: Capabilities;
  selected?: string;
  onSelect?: (id: string) => void;
}) {
  return (
    <div className="workspace-table-wrap">
      <table className="workspace-table">
        <thead>
          <tr>
            <th>Saved run</th>
            <th>Date</th>
            <th>Planner</th>
            <th>Seed</th>
            <th>Completed</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id} data-selected={selected === run.id}>
              <th scope="row">
                {onSelect ? (
                  <button
                    className="text-action"
                    aria-pressed={selected === run.id}
                    onClick={() => onSelect(run.id)}
                  >
                    {title(run.scenario)}
                  </button>
                ) : (
                  <a href={runPath(run.id)}>{title(run.scenario)}</a>
                )}
              </th>
              <td>
                {run.created_utc ? new Date(run.created_utc).toLocaleDateString() : "Unavailable"}
              </td>
              <td>{run.algorithm ? plannerName(run.algorithm, capabilities) : "Unavailable"}</td>
              <td>{run.issue && !run.algorithm ? "Unavailable" : run.seed}</td>
              <td>
                {number(run.counts?.tasks_completed)} / {number(run.counts?.tasks_released)}
              </td>
              <td>{run.issue ?? (run.partial ? "Partial" : "Completed")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function History({ capabilities }: { capabilities?: Capabilities }) {
  const runs = useResource<Run[]>("/runs");
  const [query, setQuery] = useState("");
  const [planner, setPlanner] = useState("");
  const [seed, setSeed] = useState("");
  const [date, setDate] = useState("");
  const [outcome, setOutcome] = useState("");
  const filtered = runs.data?.filter(
    (r) =>
      (r.scenario.toLowerCase().includes(query.toLowerCase()) ||
        r.id.toLowerCase().includes(query.toLowerCase())) &&
      (!planner || r.algorithm === planner) &&
      (!seed || r.seed === Number(seed)) &&
      (!date || r.created_utc?.startsWith(date)) &&
      (!outcome ||
        (outcome === "issue" ? r.issue : !r.issue && !!r.partial === (outcome === "partial"))),
  );
  return (
    <section className="workspace-page">
      <header className="workspace-page-head">
        <div>
          <h1>History</h1>
          <p>Open a saved result, replay it, or launch a live copy.</p>
        </div>
        <a className="btn btn-primary" href="/builder">
          New mission
        </a>
      </header>
      <div className="workspace-filters">
        <label>
          Scenario or run name
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <label>
          Planner
          <select value={planner} onChange={(e) => setPlanner(e.target.value)}>
            <option value="">All planners</option>
            {[...new Set(runs.data?.map((r) => r.algorithm).filter(Boolean))].map((name) => (
              <option key={name} value={name}>
                {plannerName(name, capabilities)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Seed
          <input type="number" min={0} value={seed} onChange={(e) => setSeed(e.target.value)} />
        </label>
        <label>
          Date (UTC)
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label>
          Outcome
          <select value={outcome} onChange={(e) => setOutcome(e.target.value)}>
            <option value="">All outcomes</option>
            <option value="complete">Completed</option>
            <option value="partial">Partial</option>
            <option value="issue">File issue</option>
          </select>
        </label>
      </div>
      {!filtered ? (
        <DataState error={runs.error} retry={runs.refresh} />
      ) : filtered.length ? (
        <RunTable runs={filtered} capabilities={capabilities} />
      ) : (
        <DataState>
          {runs.data?.length
            ? "No saved runs match these filters."
            : "Saved runs appear here after a mission finishes."}
        </DataState>
      )}
    </section>
  );
}

function OutcomeTable({ run }: { run: RunDetail }) {
  const [filter, setFilter] = useState("");
  const data = (run.outcomes ?? []).filter((job) =>
    text(job.id).toLowerCase().includes(filter.toLowerCase()),
  );
  return (
    <section>
      <div className="workspace-page-head">
        <h2>Job outcomes</h2>
        <label>
          Find job
          <input type="search" value={filter} onChange={(e) => setFilter(e.target.value)} />
        </label>
      </div>
      {data.length ? (
        <div className="workspace-table-wrap">
          <table className="workspace-table">
            <thead>
              <tr>
                <th>Job</th>
                <th>Priority</th>
                <th>Aircraft</th>
                <th>Started (s)</th>
                <th>Completed (s)</th>
                <th>Deadline (s)</th>
                <th>Outcome</th>
              </tr>
            </thead>
            <tbody>
              {data.map((j) => (
                <tr key={text(j.id)}>
                  <th scope="row">{text(j.id)}</th>
                  <td>{text(j.priority)}</td>
                  <td>{text(j.uav)}</td>
                  <td>{number(j.start_t, 1)}</td>
                  <td>{number(j.complete_t, 1)}</td>
                  <td>{number(j.soft_deadline, 1)}</td>
                  <td>
                    {typeof j.complete_t === "number" && typeof j.soft_deadline === "number"
                      ? j.complete_t <= j.soft_deadline
                        ? "On time"
                        : "Late"
                      : j.cancelled
                        ? "Cancelled"
                        : j.expired
                          ? "Expired"
                          : text(j.status)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No recorded jobs match this view.</p>
      )}
    </section>
  );
}

export function Debrief({
  id,
  capabilities,
  replay,
  liveCopy,
}: {
  id: string;
  capabilities?: Capabilities;
  replay: (id: string) => Promise<void>;
  liveCopy: (id: string) => Promise<void>;
}) {
  const value = useResource<RunDetail>(runPath(id));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const run = value.data;
  if (!run)
    return (
      <section className="workspace-page">
        <h1>Debrief</h1>
        <DataState error={value.error} retry={value.refresh} />
      </section>
    );
  const builder = `/builder?run=${encodeURIComponent(id)}`;
  return (
    <section className="workspace-page">
      <header className="workspace-page-head">
        <div>
          <h1>{title(run.scenario)}</h1>
          <p>
            {run.partial ? "Partial run" : "Completed run"} ·{" "}
            {plannerName(run.algorithm, capabilities)} · Seed {run.seed}
            {typeof run.timing?.sim_s === "number" &&
              ` · Observed through ${met(run.timing.sim_s)}`}
          </p>
        </div>
        <div className="workspace-actions">
          <button
            className="btn btn-primary"
            onClick={() => {
              setBusy(true);
              setError("");
              void replay(id)
                .catch((e: unknown) => setError(message(e)))
                .finally(() => setBusy(false));
            }}
            disabled={busy || !!run.issue}
          >
            Replay
          </button>
          {!run.issue && (
            <>
              <a className="btn" href={builder}>
                Edit a copy
              </a>
              <button
                className="btn"
                disabled={busy}
                onClick={() => {
                  setBusy(true);
                  setError("");
                  void liveCopy(id)
                    .catch((e: unknown) => setError(message(e)))
                    .finally(() => setBusy(false));
                }}
              >
                Start live copy
              </button>
            </>
          )}
          {!run.issue && (
            <a className="btn" href={`/compare?run=${encodeURIComponent(id)}`}>
              Compare this scenario
            </a>
          )}
          <a className="btn" href={`${API_URL}${runPath(id)}/download`}>
            Download results
          </a>
        </div>
      </header>
      {error && <DataState error={error} />}
      {run.issue && <DataState error={run.issue} />}
      <RunMetrics run={run} />
      <p>
        Task metrics exclude cancelled jobs and implicit relay work. Critical response is the mean
        time from release to start for priority-5 jobs that started.
      </p>
      <p>
        {run.recorded_inputs
          ? "Replay uses the recorded timed operator inputs."
          : "Replay reconstructs the configuration. Timed operator inputs are unavailable for this run."}
      </p>
      <OutcomeTable run={run} />
      <details>
        <summary>Timeline ({run.events.length} recorded events)</summary>
        <ol className="event-list">
          {run.events.map((e, i) => (
            <li key={`${e.t}-${i}`}>
              <time>{met(e.t)}</time> {title(e.type.replace(/^EVENT_/, "").toLowerCase())}
              {typeof e.data.task === "string" && ` · ${e.data.task}`}
            </li>
          ))}
        </ol>
      </details>
    </section>
  );
}

const metrics = [
  ["Jobs completed", "count", "up", (r: Run) => r.counts?.tasks_completed],
  [
    "Priority-weighted completion",
    "%",
    "up",
    (r: Run) => (typeof r.kpis.pwc === "number" ? r.kpis.pwc * 100 : null),
  ],
  ["Mean critical response", "s", "down", (r: Run) => r.kpis.critical_response_time_s],
  ["Energy per completed job", "Wh", "down", (r: Run) => r.kpis.energy_per_task_wh],
  [
    "Deadline satisfaction",
    "%",
    "up",
    (r: Run) =>
      typeof r.kpis.deadline_satisfaction_rate === "number"
        ? r.kpis.deadline_satisfaction_rate * 100
        : null,
  ],
  ["Battery depletion events", "count", "down", (r: Run) => r.kpis.battery_depletion_events],
  ["Collisions", "count", "down", (r: Run) => r.counts?.collisions],
  ["Initial planning time", "s", "down", (r: Run) => r.timing?.initial_plan_s],
  ["Total compute time", "s", "down", (r: Run) => r.timing?.wall_s],
] as const;

const criticalStartMetric = [
  "Critical started / released",
  "%",
  "up",
  (run: Run) => {
    const started = run.counts?.critical_started;
    const released = run.counts?.critical_released;
    return typeof started === "number" && typeof released === "number" && released > 0
      ? (started / released) * 100
      : null;
  },
] as const;
const chartMetrics = [...metrics, criticalStartMetric] as const;

function downloadComparison(
  batch: Comparison,
  runs: ReadonlyMap<string, Run>,
  capabilities: Capabilities,
) {
  const columns = [
    "Comparison ID",
    "Scenario",
    "Scenario revision",
    "Seed",
    "Duration (s)",
    "Initial jobs",
    "Intervention run ID",
    "Planner",
    "Planner ID",
    "Status",
    "Run ID",
    ...metrics.map(([name, unit]) => (unit === "count" ? name : `${name} (${unit})`)),
    "Critical jobs started",
    "Critical jobs released",
    "Critical jobs started (%)",
  ];
  const rows = batch.rows.map((row) => {
    const run = runs.get(row.run_id ?? "");
    return [
      batch.id,
      batch.draft.name,
      batch.revision,
      batch.draft.seed,
      batch.draft.duration_s,
      batch.draft.tasks.length,
      batch.intervention_run,
      plannerName(row.algorithm, capabilities),
      row.algorithm,
      row.status,
      row.run_id,
      ...metrics.map(([, , , value]) => run && value(run)),
      run?.counts?.critical_started,
      run?.counts?.critical_released,
      run && criticalStartMetric[3](run),
    ];
  });
  const field = (value: unknown) => {
    if (typeof value === "number") return Number.isFinite(value) ? String(value) : "";
    if (typeof value !== "string") return "";
    const safe = /^(?:[\t\r\n]|\s*[=+@-])/.test(value) ? `'${value}` : value;
    return `"${safe.replaceAll('"', '""')}"`;
  };
  const csv = [columns, ...rows].map((row) => row.map(field).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv, "\r\n"], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `comparison-${batch.id}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

function ComparisonRun({
  row,
  capabilities,
  run,
  error,
}: {
  row: Comparison["rows"][number];
  capabilities: Capabilities;
  run?: Run;
  error?: string;
}) {
  const loading = row.status === "completed" && !run;
  return (
    <tr>
      <th scope="row">
        {row.run_id ? (
          <a href={runPath(row.run_id)}>{plannerName(row.algorithm, capabilities)}</a>
        ) : (
          plannerName(row.algorithm, capabilities)
        )}
      </th>
      <td>
        {title(row.status)}
        {row.error && ` · ${row.error}`}
      </td>
      {loading ? (
        <td colSpan={metrics.length + 1}>
          {error ? "Saved metrics could not be loaded" : "Loading saved metrics…"}
        </td>
      ) : (
        <>
          {metrics.map(([label, , , value]) => (
            <td key={label}>{run ? number(value(run), 2) : "—"}</td>
          ))}
          <td>
            {run
              ? `${number(run.counts?.critical_started)} / ${number(run.counts?.critical_released)}`
              : "—"}
          </td>
        </>
      )}
    </tr>
  );
}

type IndexedRun = { index: number; run: Run };

function ComparisonBars({
  runs,
  capabilities,
  metric,
}: {
  runs: IndexedRun[];
  capabilities: Capabilities;
  metric: (typeof chartMetrics)[number];
}) {
  const values = runs
    .map(({ run }) => metric[3](run))
    .filter((v): v is number => typeof v === "number" && Number.isFinite(v));
  const max = metric[1] === "%" ? 100 : Math.max(0, ...values) || 1;
  const scale = scaleLinear().domain([0, max]).nice(4).clamp(true);
  const ticks = scale.ticks(4).filter((tick) => metric[1] !== "count" || Number.isInteger(tick));
  const formatTick = scale.tickFormat(4);
  return (
    <section className="comparison-chart" aria-label={metric[0]}>
      <header>
        <h3>{metric[0]}</h3>
        <p className="muted">
          {metric[2] === "up" ? "Higher is better" : "Lower is better"}
          {metric[1] !== "count" && ` · ${metric[1]}`}
        </p>
      </header>
      <div className="comparison-bars" role="list" aria-label="Planner results">
        <div className="comparison-axis" aria-hidden="true">
          {ticks.map((tick) => (
            <div className="comparison-tick" key={tick} style={{ bottom: `${scale(tick) * 100}%` }}>
              <span>{formatTick(tick)}</span>
            </div>
          ))}
        </div>
        {runs.map(({ run, index }) => {
          const name = plannerName(run.algorithm, capabilities);
          const value = metric[3](run);
          const available = typeof value === "number" && Number.isFinite(value);
          const label =
            metric === criticalStartMetric
              ? `${number(run.counts?.critical_started)} / ${number(run.counts?.critical_released)}`
              : available
                ? number(value, 2)
                : "Unavailable";
          return (
            <div
              className="comparison-bar"
              key={run.id}
              role="listitem"
              aria-label={`Planner ${index}, ${name}, ${label}${available && metric[1] !== "count" && metric !== criticalStartMetric ? ` ${metric[1]}` : ""}`}
            >
              <div className="comparison-bar-track" aria-hidden="true">
                {available && (
                  <div
                    className="comparison-bar-fill"
                    style={{ height: `${scale(value) * 100}%` }}
                  />
                )}
              </div>
              <span className="comparison-bar-index" aria-hidden="true">
                {index}
              </span>
              <span className="comparison-bar-value" title={label} aria-hidden="true">
                {label === "Unavailable" ? "—" : label}
              </span>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function JobComparison({ batch, capabilities }: { batch: Comparison; capabilities: Capabilities }) {
  const done = batch.rows.filter((r) => r.run_id);
  const [job, setJob] = useState("");
  const [planner, setPlanner] = useState("");
  const runId = done.find((r) => r.algorithm === planner)?.run_id ?? done[0]?.run_id;
  const world = useResource<WorldStatic>(runId ? `${runPath(runId)}/world` : null);
  const route = useResource<{ x: number; y: number }[]>(
    runId && job ? `${runPath(runId)}/jobs/${encodeURIComponent(job)}/route` : null,
  );
  if (!done.length) return null;
  return (
    <section>
      <h2>Job comparison</h2>
      <div className="workspace-filters">
        <label>
          Initial job
          <select value={job} onChange={(e) => setJob(e.target.value)}>
            <option value="">Select job</option>
            {batch.draft.tasks.map((j) => (
              <option key={j.id}>{j.id}</option>
            ))}
          </select>
        </label>
        <label>
          Planner on map
          <select
            value={planner || done[0]?.algorithm}
            onChange={(e) => setPlanner(e.target.value)}
          >
            {done.map((r) => (
              <option value={r.algorithm} key={r.algorithm}>
                {plannerName(r.algorithm, capabilities)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {job && (
        <>
          <div className="workspace-table-wrap">
            <table className="workspace-table">
              <thead>
                <tr>
                  <th>Planner</th>
                  <th>Aircraft</th>
                  <th>Started (s)</th>
                  <th>Completed (s)</th>
                  <th>Deadline outcome</th>
                </tr>
              </thead>
              <tbody>
                {done.map((r) => (
                  <JobRow key={r.algorithm} id={r.run_id!} job={job} capabilities={capabilities} />
                ))}
              </tbody>
            </table>
          </div>
          {world.data && (
            <div className="workspace-summary-map">
              <ScenarioMap
                world={world.data}
                jobs={batch.draft.tasks.filter((j) => j.id === job)}
                selected={job}
                route={route.data?.map((p) => [p.x, p.y])}
              />
            </div>
          )}
          {route.data?.length === 0 && <p>No recorded route for this planner and job.</p>}
        </>
      )}
    </section>
  );
}
function JobRow({
  id,
  job,
  capabilities,
}: {
  id: string;
  job: string;
  capabilities: Capabilities;
}) {
  const data = useResource<RunDetail>(runPath(id)).data;
  const j = data?.outcomes?.find((row) => row.id === job);
  const outcome =
    j && typeof j.soft_deadline === "number"
      ? typeof j.complete_t === "number"
        ? j.complete_t <= j.soft_deadline
          ? "On time"
          : "Late"
        : "No completion recorded"
      : "Unavailable";
  return (
    <tr>
      <th scope="row">{data ? plannerName(data.algorithm, capabilities) : "Loading…"}</th>
      <td>{text(j?.uav)}</td>
      <td>{number(j?.start_t, 1)}</td>
      <td>{number(j?.complete_t, 1)}</td>
      <td>{outcome}</td>
    </tr>
  );
}

export function Compare({
  capabilities,
  id,
  revision,
  run,
}: {
  capabilities: Capabilities;
  id?: string;
  revision?: string;
  run?: string;
}) {
  const batch = useResource<Comparison>(
    id ? `/workspace/comparisons/${encodeURIComponent(id)}` : null,
    1200,
  );
  const recent = useResource<Comparison[]>("/workspace/comparisons");
  const runs = useResource<Run[]>("/runs", id ? 1800 : 0);
  const source = useResource<Preview>(
    revision
      ? `/workspace/scenarios/${encodeURIComponent(revision)}`
      : run
        ? `/workspace/templates/run-${encodeURIComponent(run)}`
        : "/workspace/templates/assessment",
  );
  const [choices, setChoices] = useState(["energy_aware_insertion", "greedy_nearest"]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [inputs, setInputs] = useState(false);
  const [chart, setChart] = useState<string>(chartMetrics[0][0]);
  const current = batch.data;
  const runsById = new Map(runs.data?.map((r) => [r.id, r]));
  const runInfo = runsById.get(run ?? "");
  const completedRuns =
    current?.rows.flatMap((row, index) => {
      const saved = runsById.get(row.run_id ?? "");
      return saved ? [{ run: saved, index: index + 1 }] : [];
    }) ?? [];
  const idForInput = runInfo?.revision;
  async function start() {
    if (!source.data) return;
    setError("");
    setBusy(true);
    try {
      const key =
        revision ??
        idForInput ??
        (await result(api.POST("/workspace/scenarios", { body: source.data.draft })));
      const resultBatch = await result(
        api.POST("/workspace/comparisons", {
          body: {
            revision: key,
            algorithms: choices,
            intervention_run: inputs ? run : undefined,
          },
        }),
      );
      window.location.assign(`/compare/${resultBatch.id}`);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="workspace-page">
      <header className="workspace-page-head">
        <div>
          <h1>Compare algorithms</h1>
          <p>Run planners against the same initial jobs and scripted inputs.</p>
        </div>
        {current && (
          <div className="workspace-actions">
            <a className="btn" href={`/compare?scenario=${current.revision}`}>
              Run another comparison
            </a>
            <button
              className="btn btn-primary"
              type="button"
              disabled={!completedRuns.length}
              onClick={() => downloadComparison(current, runsById, capabilities)}
            >
              Download results (CSV)
            </button>
          </div>
        )}
      </header>
      {error && <DataState error={error} />}
      {id && !current && <DataState error={batch.error} retry={batch.refresh} />}
      {!id && (
        <>
          {!capabilities.research && (
            <DataState>
              Running comparisons requires local research access. Saved results are available below.
            </DataState>
          )}
          {source.data ? (
            <div className="compare-setup">
              <section>
                <h2>{title(source.data.draft.name)}</h2>
                <p>
                  {Object.values(source.data.draft.fleet).reduce((a, b) => a + b, 0)} aircraft ·{" "}
                  {source.data.draft.tasks.length} initial jobs · {source.data.draft.duration_s} s ·
                  seed {source.data.draft.seed}
                </p>
                <p>
                  Routing, charging and coordination stay fixed. Planner-generated follow-up jobs
                  can differ.
                </p>
                {run && (
                  <label>
                    Workload
                    <select
                      value={inputs ? "recorded" : "original"}
                      onChange={(e) => setInputs(e.target.value === "recorded")}
                    >
                      <option value="original">
                        Original workload, excluding live interventions
                      </option>
                      <option value="recorded" disabled={!idForInput}>
                        Original workload with recorded interventions
                      </option>
                    </select>
                  </label>
                )}
              </section>
              <fieldset>
                <legend>Planners</legend>
                {Object.entries(capabilities.planners).map(([key, [name, description]]) => (
                  <label className="check-row" key={key}>
                    <input
                      type="checkbox"
                      checked={choices.includes(key)}
                      onChange={(e) =>
                        setChoices(
                          e.target.checked ? [...choices, key] : choices.filter((a) => a !== key),
                        )
                      }
                    />
                    <span>
                      {name}
                      <small>{description}</small>
                    </span>
                  </label>
                ))}
                <button
                  className="btn btn-primary"
                  disabled={busy || choices.length < 2 || !capabilities.research}
                  onClick={() => void start()}
                >
                  {busy ? "Preparing workload…" : "Run comparison"}
                </button>
              </fieldset>
            </div>
          ) : (
            <DataState error={source.error} retry={source.refresh} />
          )}
          <div className="workspace-filters">
            <label>
              Use a saved run
              <select
                value={run ?? ""}
                onChange={(e) =>
                  window.location.assign(
                    e.target.value
                      ? `/compare?run=${encodeURIComponent(e.target.value)}`
                      : "/compare",
                  )
                }
              >
                <option value="">Controlled assessment template</option>
                {runs.data
                  ?.filter((r) => !r.issue)
                  .map((r) => (
                    <option key={r.id} value={r.id}>
                      {title(r.scenario)} · {plannerName(r.algorithm, capabilities)} · {r.seed}
                    </option>
                  ))}
              </select>
            </label>
            <a href="/builder">Use a Builder scenario</a>
          </div>
          <h2>Saved comparisons</h2>
          {recent.data?.length ? (
            <ul className="workspace-links">
              {recent.data.map((entry) => (
                <li key={entry.id}>
                  <a href={`/compare/${entry.id}`}>
                    {title(entry.draft.name)} ·{" "}
                    {entry.rows.map((r) => plannerName(r.algorithm, capabilities)).join(" / ")}
                  </a>
                </li>
              ))}
            </ul>
          ) : (
            <p>{recent.error ?? "Completed and in-progress comparisons appear here."}</p>
          )}
        </>
      )}
      {current && (
        <>
          <h2>{title(current.draft.name)}</h2>
          <p>
            {current.draft.tasks.length} initial jobs · seed {current.draft.seed} ·{" "}
            {current.draft.duration_s} s ·{" "}
            {current.intervention_run ? "Recorded interventions included" : "Original workload"}
          </p>
          <div className="workspace-actions">
            {current.rows.map((row) => {
              if (!capabilities.research || row.status === "completed") return null;
              const retry = row.status === "failed" || row.status === "cancelled";
              return (
                <button
                  className="btn"
                  key={row.algorithm}
                  onClick={() => {
                    const path = { key: current.id, planner: row.algorithm };
                    const request = retry
                      ? api.POST("/workspace/comparisons/{key}/retry/{planner}", {
                          params: { path },
                        })
                      : api.POST("/workspace/comparisons/{key}/cancel/{planner}", {
                          params: { path },
                        });
                    void result(request)
                      .then(batch.refresh)
                      .catch((e: unknown) => setError(message(e)));
                  }}
                >
                  {retry ? "Retry" : "Cancel"} {plannerName(row.algorithm, capabilities)}
                </button>
              );
            })}
          </div>
          <div className="workspace-table-wrap">
            <table className="workspace-table comparison-table">
              <thead>
                <tr>
                  <th>Planner</th>
                  <th>Status</th>
                  {metrics.map(([name, unit]) => (
                    <th key={name}>
                      {name} ({unit})
                    </th>
                  ))}
                  <th>Critical started / released</th>
                </tr>
              </thead>
              <tbody>
                {current.rows.map((row) => (
                  <ComparisonRun
                    key={row.algorithm}
                    row={row}
                    capabilities={capabilities}
                    run={runsById.get(row.run_id ?? "")}
                    error={runs.error}
                  />
                ))}
              </tbody>
            </table>
          </div>
          <JobComparison batch={current} capabilities={capabilities} />
          {completedRuns.length > 0 && (
            <section className="comparison-charts" aria-labelledby="comparison-charts-title">
              <header className="workspace-page-head">
                <div>
                  <h2 id="comparison-charts-title">Metric charts</h2>
                  {completedRuns.length < current.rows.length && (
                    <p className="muted">
                      Showing results for {completedRuns.length} of {current.rows.length} planners.
                    </p>
                  )}
                </div>
                <label>
                  Chart metric
                  <select value={chart} onChange={(e) => setChart(e.target.value)}>
                    <option value="all">All</option>
                    {chartMetrics.map(([name]) => (
                      <option key={name}>{name}</option>
                    ))}
                  </select>
                </label>
              </header>
              <ol className="comparison-planner-key" aria-label="Planner index">
                {completedRuns.map(({ run, index }) => (
                  <li key={run.id} value={index}>
                    {plannerName(run.algorithm, capabilities)}
                  </li>
                ))}
              </ol>
              <div className="comparison-chart-grid">
                {chartMetrics
                  .filter(([name]) => chart === "all" || chart === name)
                  .map((metric) => (
                    <ComparisonBars
                      key={metric[0]}
                      runs={completedRuns}
                      capabilities={capabilities}
                      metric={metric}
                    />
                  ))}
              </div>
            </section>
          )}
        </>
      )}
    </section>
  );
}

type Study = {
  id: string;
  title: string;
  metric: string;
  label: string;
  rows: Record<string, string>[];
  report: string;
  figures: string[];
};

export function Research({
  capabilities,
  switchPlanner,
  live,
}: {
  capabilities: Capabilities;
  switchPlanner: (planner: string) => Promise<void>;
  live: boolean;
}) {
  const index = useResource<Record<string, string>>("/workspace/studies");
  const [key, setKey] = useState("E1");
  const entry = useResource<Study>(`/workspace/studies/${key}`);
  const study = entry.data;
  const [planner, setPlanner] = useState("");
  const [notice, setNotice] = useState("");
  return (
    <section className="workspace-page research-page">
      <header className="workspace-page-head">
        <div>
          <h1>Research</h1>
          <p>Study results from the local experiment archive.</p>
        </div>
        <a className="btn" href="/compare">
          Compare a mission
        </a>
      </header>
      <div className="study-nav" role="group" aria-label="Studies">
        {Object.entries(index.data ?? {}).map(([id, name]) => (
          <button className="btn" aria-pressed={key === id} key={id} onClick={() => setKey(id)}>
            {id} · {name}
          </button>
        ))}
      </div>
      {capabilities.research ? (
        <details>
          <summary>Live planner controls</summary>
          {!live && <p>Start a live mission to switch its planner.</p>}
          <form
            className="workspace-actions"
            onSubmit={(e) => {
              e.preventDefault();
              void switchPlanner(planner).catch((e: unknown) => setNotice(message(e)));
            }}
          >
            <label>
              Planner
              <select value={planner} required onChange={(e) => setPlanner(e.target.value)}>
                <option value="">Select planner</option>
                {Object.entries(capabilities.planners).map(([id, [name]]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <button className="btn" disabled={!planner || !live}>
              Switch planner
            </button>
            {notice && <p role="status">{notice}</p>}
          </form>
        </details>
      ) : (
        <p>
          Research reports are available. Planner changes require a research-enabled local session.
        </p>
      )}
      {study ? (
        <article>
          <h2>
            {study.id} · {study.title}
          </h2>
          <p>
            {study.rows.length} recorded observations
            {study.rows.some((r) => r.seed) &&
              ` · ${new Set(study.rows.map((r) => r.seed).filter(Boolean)).size} distinct seeds`}
          </p>
          <p>
            <a href={`${API_URL}/workspace/studies/${key}/data`}>Download study CSV</a>
          </p>
          {study.figures.length > 0 && (
            <details open>
              <summary>Study figures</summary>
              <StudyFigure key={key} study={study} />
            </details>
          )}
          <details open>
            <summary>Study findings and limitations</summary>
            <StudyReport report={study.report} />
          </details>
        </article>
      ) : (
        <DataState error={entry.error ?? index.error} retry={entry.refresh} />
      )}
    </section>
  );
}

function StudyFigure({ study }: { study: Study }) {
  const [figure, setFigure] = useState(
    study.figures.find((name) => name.includes(study.metric)) ?? study.figures[0],
  );
  return (
    <>
      <label>
        Figure
        <select value={figure} onChange={(e) => setFigure(e.target.value)}>
          {study.figures.map((name) => (
            <option value={name} key={name}>
              {title(name.replace(/\.png$/, ""))}
            </option>
          ))}
        </select>
      </label>
      {figure && (
        <img
          className="study-figure"
          src={`${API_URL}/workspace/studies/${study.id}/figures/${encodeURIComponent(figure)}`}
          alt={`Recorded ${study.title.toLowerCase()} figure, ${title(figure.replace(/\.png$/, ""))}`}
        />
      )}
    </>
  );
}

function StudyReport({ report }: { report: string }) {
  const plain = (line: string) =>
    line
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .replaceAll("**", "")
      .replaceAll("`", "");
  return (
    <div className="study-report">
      {report.split(/\n\s*\n/).map((block, i) => {
        if (block.startsWith("#")) return <h3 key={i}>{plain(block.replace(/^#+\s*/, ""))}</h3>;
        if (block.startsWith("|")) {
          const rows = block
            .split("\n")
            .filter((row) => !/^\|[\s:|-]+$/.test(row))
            .map((row) => row.split("|").slice(1, -1));
          return (
            <div className="workspace-table-wrap" key={i}>
              <table className="workspace-table">
                <thead>
                  <tr>
                    {rows[0]?.map((cell, j) => (
                      <th key={j}>{plain(cell)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.slice(1).map((row, j) => (
                    <tr key={j}>
                      {row.map((cell, k) => (
                        <td key={k}>{plain(cell)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        return <p key={i}>{plain(block)}</p>;
      })}
    </div>
  );
}
