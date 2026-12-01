// Mission, controls, alerts, event log, plan diff, add-task, layer toggles and undo:
// UNSTYLED placeholders (PRD 8A). Behaviour follows PRD 9.12 and the 21.4 non-negotiables;
// placement, encoding and copy are Impeccable's (8B).
import { useEffect, useState } from "react";
import { useNow } from "./useNow";
import { api, type RunInfo, type SimControl, type State, type TaskCreate } from "../api/client";
import {
  LAYERS,
  act,
  armAddTask,
  dataAgeMs,
  expirePending,
  isStale,
  select,
  setSnapshot,
  toggleLayer,
  undo,
  useConsole,
  type EntityKind,
} from "../state/store";
import { fmt } from "./format";

/** Connection and data age; stale data is always marked (PRD 21.4 item 6). */
export function ConnectionStatus() {
  const snap = useConsole((s) => s);
  const now = useNow();
  const age = dataAgeMs(snap, now);
  const stale = isStale(snap, now);
  return (
    <p role="status" data-testid="connection" data-stale={stale}>
      {snap.fixture ? `fixture ${snap.fixture}; ` : ""}
      stream {snap.conn}
      {snap.state ? `; server status ${snap.state.clock.status}` : ""}
      {age === null ? "; no data yet" : `; last update ${(age / 1000).toFixed(1)} s ago`}
      {stale ? "; STALE: positions are not live" : ""}
    </p>
  );
}

function control(body: SimControl) {
  void api.POST("/sim/control", { body }).then(({ error }) => {
    if (error)
      setSnapshot({ error: String((error as { detail?: unknown }).detail ?? "control failed") });
  });
}

export function MissionView({ state }: { state: State }) {
  const c = state.clock;
  return (
    <section aria-label="Mission" data-testid="mission-view">
      <dl>
        <dt>mode</dt>
        <dd>{state.mode}</dd>
        <dt>run</dt>
        <dd>{state.run_id ?? "-"}</dd>
        <dt>scenario</dt>
        <dd>{state.scenario}</dd>
        <dt>mission clock s</dt>
        <dd>
          {fmt(c.t)} / {fmt(c.duration_s)}
        </dd>
        <dt>algorithm</dt>
        <dd>{state.algorithm}</dd>
        <dt>coordination</dt>
        <dd>{state.coordination_mode}</dd>
        <dt>wind m/s (east, north)</dt>
        <dd>
          {fmt(state.wind_mps[0], 1)}, {fmt(state.wind_mps[1], 1)}
        </dd>
      </dl>
      <table aria-label="Comm components">
        <thead>
          <tr>
            <th>UAVs</th>
            <th>mode</th>
            <th>algorithm</th>
          </tr>
        </thead>
        <tbody>
          {state.groups.map((g) => (
            <tr key={g.uav_ids.join(",")}>
              <td>{g.uav_ids.join(", ")}</td>
              <td>{g.mode}</td>
              <td>{g.algorithm}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <table aria-label="KPIs">
        <tbody>
          {Object.entries(state.kpis).map(([k, v]) => (
            <tr key={k}>
              <th scope="row">{k}</th>
              <td>{fmt(v, 3)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function Controls({ state }: { state: State }) {
  const c = state.clock;
  const replay = state.mode === "replay";
  const [runs, setRuns] = useState<RunInfo[]>([]);
  const [runId, setRunId] = useState("");
  const [algorithm, setAlgorithm] = useState("");
  useEffect(() => {
    if (state.mode === "fixture") return;
    void api.GET("/runs").then(({ data }) => setRuns(data ?? []));
  }, [state.mode]);
  return (
    <section aria-label="Simulation controls" data-testid="controls">
      <button type="button" onClick={() => control({ action: c.playing ? "pause" : "play" })}>
        {c.playing ? "Pause" : "Play"}
      </button>
      <label>
        speed
        <input
          type="number"
          min={0.1}
          max={200}
          step={0.5}
          defaultValue={c.speed}
          onBlur={(e) => control({ action: "speed", speed: Number(e.target.value) })}
        />
      </label>
      {replay && (
        <label>
          time s
          <input
            type="range"
            min={0}
            max={c.duration_s}
            step={1}
            defaultValue={c.t}
            key={Math.round(c.t / 30)}
            onPointerUp={(e) => control({ action: "seek", t: Number(e.currentTarget.value) })}
            onKeyUp={(e) => control({ action: "seek", t: Number(e.currentTarget.value) })}
          />
        </label>
      )}
      {runs.length > 0 && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (runId) control({ action: "load", run_id: runId });
          }}
        >
          <label>
            replay run
            <select value={runId} onChange={(e) => setRunId(e.target.value)}>
              <option value="">-</option>
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id}
                </option>
              ))}
            </select>
          </label>
          <button type="submit">Load</button>
        </form>
      )}
      {state.research && (
        // Research/demo mode only, never in operator mode (PRD 21.4 item 8).
        <form
          data-testid="algorithm-switch"
          onSubmit={(e) => {
            e.preventDefault();
            if (algorithm) control({ action: "algorithm", algorithm });
          }}
        >
          <label>
            algorithm
            <input
              value={algorithm}
              onChange={(e) => setAlgorithm(e.target.value)}
              placeholder={state.algorithm}
            />
          </label>
          <button type="submit">Switch</button>
        </form>
      )}
    </section>
  );
}

/** What an alert's subject is, for linked highlighting. */
const SUBJECT: Partial<Record<State["alerts"][number]["kind"], EntityKind>> = {
  uav_failure: "uav",
  reserve_risk: "uav",
  station_offline: "station",
  critical_unassigned: "task",
};

/** Alerts stay listed until acknowledged; this panel is mounted in every view (21.4 item 1). */
export function AlertsPanel({ state }: { state: State }) {
  const open = state.alerts.filter((a) => !a.acked);
  const ack = (id: string) =>
    void api.POST("/alerts/{alert_id}/ack", { params: { path: { alert_id: id } } });
  return (
    <section aria-label="Alerts" data-testid="alerts" aria-live="assertive">
      <p>{open.length} unacknowledged alerts</p>
      <ul>
        {open.map((a) => (
          <li key={a.id} data-alert={a.kind}>
            {fmt(a.t)} s {a.kind} {a.subject}: {a.message}{" "}
            <button
              type="button"
              onClick={() => select({ kind: SUBJECT[a.kind] ?? "alert", id: a.subject })}
            >
              Show
            </button>{" "}
            <button type="button" onClick={() => ack(a.id)}>
              Acknowledge
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function EventLog({ state }: { state: State }) {
  const replay = state.mode === "replay";
  return (
    <section aria-label="Event log" data-testid="event-log">
      <ol reversed>
        {[...state.events].reverse().map((e, i) => (
          <li key={`${e.t}-${e.type}-${i}`}>
            {fmt(e.t)} s {e.type} {JSON.stringify(e.data)}
            {replay && (
              <button type="button" onClick={() => control({ action: "seek", t: e.t })}>
                Jump
              </button>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

export function PlanDiff({ state }: { state: State }) {
  return (
    <section aria-label="Plan changes" data-testid="plan-diff">
      <ol reversed>
        {[...state.replans].reverse().map((r) => (
          <li key={`${r.t}-${r.kind}`}>
            {fmt(r.t)} s {r.kind}
            {r.escalated ? " (escalated)" : ""} {fmt(r.latency_s, 2)} s [{r.reasons.join(", ")}]
            <ul>
              {r.changes.map((c) => (
                <li key={c.task_id}>
                  <button type="button" onClick={() => select({ kind: "task", id: c.task_id })}>
                    {c.task_id}
                  </button>
                  : {c.before ?? "-"} to {c.after ?? "-"}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function LayerToggles() {
  const layers = useConsole((s) => s.layers);
  return (
    <fieldset data-testid="layer-toggles">
      <legend>Layers</legend>
      {LAYERS.map((l) => (
        <label key={l}>
          <input type="checkbox" checked={layers[l]} onChange={() => toggleLayer(l)} />
          {l}
        </label>
      ))}
    </fieldset>
  );
}

/** Undo buttons for actions still inside their 10 s window (21.4 item 7). */
export function PendingActions() {
  const pending = useConsole((s) => s.pending);
  const error = useConsole((s) => s.error);
  const now = useNow(250);
  useEffect(() => expirePending(now), [now]);
  return (
    <section aria-label="Recent actions" data-testid="pending">
      {error && <p role="alert">{error}</p>}
      <ul>
        {pending.map((p) => (
          <li key={p.id}>
            {p.action} {p.subject}{" "}
            <button type="button" onClick={() => void undo(p.id)}>
              Undo ({Math.max(0, Math.ceil((p.undo_until_wall_s ?? 0) - now / 1000))} s)
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

const TYPES: TaskCreate["type"][] = ["SURVEY", "SAR", "DELIVERY", "RELAY", "ASSESS", "CONFIRM"];

/** Add a task (US-01). The position comes from a map click or the x/y fields (keyboard). */
export function AddTaskForm({ stations }: { stations: string[] }) {
  const armed = useConsole((s) => s.addTaskArmed);
  const [x, y] = useConsole((s) => s.draftPos);
  const [type, setType] = useState<TaskCreate["type"]>("ASSESS");
  const [priority, setPriority] = useState(5);
  const [pickup, setPickup] = useState("");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const body: TaskCreate = {
      type,
      priority,
      pos: [Number(x), Number(y)],
      ...(type === "DELIVERY" && pickup ? { pickup } : {}),
    } as TaskCreate;
    if (await act(api.POST("/tasks", { body }))) armAddTask(false);
  };
  return (
    <form aria-label="Add task" data-testid="add-task" onSubmit={(e) => void submit(e)}>
      <button type="button" aria-pressed={armed} onClick={() => armAddTask(!armed)}>
        {armed ? "Click the map to place the task" : "Place on map"}
      </button>
      <label>
        type
        <select value={type} onChange={(e) => setType(e.target.value as TaskCreate["type"])}>
          {TYPES.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
      </label>
      <label>
        priority
        <input
          type="number"
          min={1}
          max={5}
          value={priority}
          onChange={(e) => setPriority(Number(e.target.value))}
        />
      </label>
      <label>
        x m
        <input
          required
          inputMode="numeric"
          value={x}
          onChange={(e) => setSnapshot({ draftPos: [e.target.value, y] })}
        />
      </label>
      <label>
        y m
        <input
          required
          inputMode="numeric"
          value={y}
          onChange={(e) => setSnapshot({ draftPos: [x, e.target.value] })}
        />
      </label>
      {type === "DELIVERY" && (
        <label>
          pickup station
          <select value={pickup} onChange={(e) => setPickup(e.target.value)}>
            <option value="">default</option>
            {stations.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
      )}
      <button type="submit">Add task</button>
    </form>
  );
}
