// Side column: pinned alert stack (never hidden, PRD 21.4 item 1), undo/error strip, the
// selected UAV's course card, the add-task form and the tabbed views.
import { forwardRef, useEffect, useState } from "react";
import { api, type State, type TaskCreate } from "../api/client";
import { Icon } from "../components/Icon";
import { ALERTS_VISIBLE } from "../design/theme";
import { courseControls } from "../map/course";
import { belowReserve, reserveRisk, socPct } from "../map/layers";
import {
  TABS,
  act,
  armAddTask,
  expirePending,
  getSnapshot,
  isStale,
  select,
  setSnapshot,
  setTab,
  undo,
  useConsole,
  type EntityKind,
  type Tab,
} from "../state/store";
import { EnergyView } from "./energy";
import { fmt, met } from "./format";
import { MissionView, ReplansView } from "./mission";
import { FleetView, TaskView, groundUav, releaseUav } from "./tables";
import { useNow } from "./useNow";

const ALERT_TITLE: Record<State["alerts"][number]["kind"], string> = {
  uav_failure: "UAV failure",
  reserve_risk: "Reserve at risk",
  station_offline: "Station offline",
  comm_blackout: "Comm blackout",
  critical_unassigned: "Critical task unassigned",
  replan_failure: "Replan failed",
};
const SUBJECT: Partial<Record<State["alerts"][number]["kind"], EntityKind>> = {
  uav_failure: "uav",
  reserve_risk: "uav",
  station_offline: "station",
  critical_unassigned: "task",
};
const CAUTION = new Set(["reserve_risk", "comm_blackout"]);
type Alert = State["alerts"][number];

/** Open alerts, danger before caution, newest first within each level. */
function openAlerts(alerts: Alert[]): Alert[] {
  return alerts
    .filter((a) => !a.acked)
    .sort((a, b) => Number(CAUTION.has(a.kind)) - Number(CAUTION.has(b.kind)) || b.t - a.t);
}

/** Data is stale (PRD 21.4 item 6), re-checked every second. */
function useStale(): boolean {
  const now = useNow(1000);
  return useConsole((s) => !!s.state && isStale(s, now));
}

/**
 * Always mounted (PRD 21.4 item 1, WCAG 4.1.3): announces the newest open alert. A live
 * region only speaks for content that changes after it is in the tree, so it never unmounts.
 */
export function AlertAnnouncer() {
  const newest = useConsole((s) => {
    const open = (s.state?.alerts ?? []).filter((a) => !a.acked);
    const a = open.reduce<Alert | null>((m, x) => (!m || x.t > m.t ? x : m), null);
    return a ? `${ALERT_TITLE[a.kind]}: ${a.subject}` : "";
  });
  return (
    <p className="sr-only" aria-live="assertive" aria-atomic data-testid="alert-announcer">
      {newest}
    </p>
  );
}

export const AlertsPanel = forwardRef<
  HTMLElement,
  { state: State; cap?: number; onShow?: () => void; history?: boolean }
>(function AlertsPanel({ state, cap, onShow, history }, ref) {
  const device = useConsole((s) => s.device);
  const [all, setAll] = useState(false);
  const open = openAlerts(state.alerts);
  // Show what fits; the rest are counted on a pinned line, never scrolled out of sight.
  const limit = cap ?? ALERTS_VISIBLE[device];
  const max = all ? open.length : limit;
  const shown = open.slice(0, max);
  const hidden = open.slice(max);
  const oldest = hidden.reduce((m, a) => Math.min(m, a.t), Infinity);
  const ack = (id: string) =>
    void api.POST("/alerts/{alert_id}/ack", { params: { path: { alert_id: id } } });
  return (
    <section
      className="alerts"
      aria-label="Alerts"
      data-testid="alerts"
      data-expanded={all}
      ref={ref}
      tabIndex={-1}
    >
      <h2 className="sr-only">{open.length} unacknowledged alerts</h2>
      {open.length === 0 ? (
        <p className="alerts-empty">
          <Icon name="ok" />
          No open alerts.
        </p>
      ) : (
        <ul className="alert-list">
          {shown.map((a) => (
            <li
              key={a.id}
              className="alert"
              data-alert={a.kind}
              data-level={CAUTION.has(a.kind) ? "caution" : "danger"}
            >
              <Icon name={CAUTION.has(a.kind) ? "caution" : "danger"} />
              <div>
                <h3>
                  {ALERT_TITLE[a.kind]}: {a.subject}
                </h3>
                <p>
                  {met(a.t)} · {a.message}
                  {a.resolved && " · Resolved"}
                  {(a.occurrences ?? 1) > 1 && ` · ${a.occurrences} occurrences`}
                </p>
              </div>
              <div className="actions">
                {SUBJECT[a.kind] && (
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      select({ kind: SUBJECT[a.kind]!, id: a.subject });
                      onShow?.();
                    }}
                  >
                    Show
                  </button>
                )}
                <button type="button" className="btn btn-sm" onClick={() => ack(a.id)}>
                  Acknowledge
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {open.length > limit && (
        <button
          type="button"
          className="alerts-more"
          aria-expanded={all}
          onClick={() => setAll(!all)}
        >
          <Icon name="chevron" />
          {all ? "Show fewer alerts" : `+${hidden.length} more, oldest ${met(oldest)}`}
        </button>
      )}
      {history && state.alerts.some((a) => a.acked) && (
        <details className="alert-history">
          <summary>Acknowledged alerts</summary>
          <ul>
            {state.alerts
              .filter((a) => a.acked)
              .map((a) => (
                <li key={a.id}>
                  {met(a.t)} · {ALERT_TITLE[a.kind]}: {a.subject}
                  {a.resolved ? " · Resolved" : ""}
                </li>
              ))}
          </ul>
        </details>
      )}
    </section>
  );
});

const ACTION_LABEL: Record<string, string> = {
  ground: "Grounded",
  cancel: "Cancelled",
  add_task: "Added",
};

export function FlightActivity({ uavs }: { uavs: State["uavs"] }) {
  const stale = useStale();
  const flying = uavs.filter((u) => u.mode === "TRANSIT" || u.mode === "RTB").length;
  const working = uavs.filter((u) => u.mode === "TASK").length;
  const charging = uavs.filter((u) => u.mode === "CHARGING").length;
  return (
    <div className="flight-activity">
      <h2>Flight activity</h2>
      {stale ? (
        <p>Awaiting fresh telemetry</p>
      ) : (
        <p>
          <strong>{flying}</strong> in transit · <strong>{working}</strong> on task ·{" "}
          <strong>{charging}</strong> charging
        </p>
      )}
    </div>
  );
}

/** Undo windows (PRD 21.4 item 7), submitted tasks and the last error. */
export function ActionsStrip() {
  const pending = useConsole((s) => s.pending);
  const submitted = useConsole((s) => s.submitted);
  const error = useConsole((s) => s.error);
  const now = useNow(250);
  useEffect(() => expirePending(now), [now]);
  return (
    <section className="actions-strip" aria-label="Recent actions" data-testid="pending">
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {submitted.map((id) => (
        <div key={id} className="pending">
          <span>Task {id} submitted. It appears on the next simulation tick.</span>
        </div>
      ))}
      {pending.map((p) => (
        <div key={p.id} className="pending">
          <span>
            {ACTION_LABEL[p.action] ?? p.action} {p.subject}
          </span>
          <button type="button" className="btn btn-sm" onClick={() => void undo(p.id)}>
            <Icon name="undo" />
            Undo ({Math.max(0, Math.ceil((p.undo_until_wall_s ?? 0) - now / 1000))} s)
          </button>
        </div>
      ))}
    </section>
  );
}

export function TaskInspector({ state }: { state: State }) {
  const selected = useConsole((s) => s.selection);
  const task =
    selected?.kind === "task" ? state.tasks.find((t) => t.id === selected.id) : undefined;
  if (!task) return null;
  return (
    <section className="course task-inspector" aria-label={`Job ${task.id}`}>
      <div className="course-head">
        <h2>
          {task.id} · {task.type} · P{task.priority}
        </h2>
        <button className="btn btn-sm" aria-label="Close job" onClick={() => select(null)}>
          <Icon name="close" />
        </button>
        <p className="course-facts">
          <span>{task.status.replaceAll("_", " ")}</span>
          <span>{task.assigned_uav ?? "Unassigned"}</span>
          <span>Deadline {met(task.soft_deadline_s)}</span>
          {task.started_s != null && <span>Started {met(task.started_s)}</span>}
          {task.completed_s != null && <span>Completed {met(task.completed_s)}</span>}
        </p>
      </div>
    </section>
  );
}

/** The selected UAV's course: control descriptions in visit order (signature). */
export function CourseCard({ state }: { state: State }) {
  const sel = useConsole((s) => s.selection);
  const plan = useConsole((s) => s.plan);
  const stale = useStale();
  const uavId =
    sel?.kind === "uav"
      ? sel.id
      : sel?.kind === "task"
        ? state.tasks.find((t) => t.id === sel.id)?.assigned_uav
        : null;
  const u = state.uavs.find((x) => x.id === uavId);
  if (!u) return null;
  const controls = courseControls(state, plan, u.id);
  const margin = u.soc_wh - u.reserve_wh;
  const below = belowReserve(u);
  return (
    <section
      className="course"
      aria-label={`Course of ${u.id}`}
      data-testid="course"
      data-stale={stale}
    >
      <div className="course-head">
        <h2>
          {u.id} · {controls.length} {controls.length === 1 ? "control" : "controls"}
        </h2>
        <div className="group">
          {u.alive &&
            state.mode !== "replay" &&
            state.clock.status !== "ended" &&
            (u.grounded ? (
              <button type="button" className="btn btn-sm" onClick={() => releaseUav(u)}>
                <Icon name="release" />
                Release
              </button>
            ) : (
              <button type="button" className="btn btn-sm btn-danger" onClick={() => groundUav(u)}>
                <Icon name="ground" />
                Ground
              </button>
            ))}
          <button
            type="button"
            className="btn btn-sm"
            aria-label="Close course"
            onClick={() => select(null)}
          >
            <Icon name="close" />
          </button>
        </div>
        <p className="course-facts">
          <span>
            SoC <b>{socPct(u)}%</b> {fmt(u.soc_wh)} Wh
          </span>
          <span className={below ? "state-danger" : reserveRisk(u) ? "state-caution" : undefined}>
            Reserve {fmt(u.reserve_wh)} Wh · margin <b>{fmt(margin)} Wh</b>
            {below && " · below reserve"}
          </span>
          <span>
            At plan end <b>{fmt(u.soc_end_wh)} Wh</b>
          </span>
          <span>{u.uav_class}</span>
        </p>
      </div>
      {controls.length === 0 ? (
        <p className="empty">No remaining plan. The UAV is available for the next allocation.</p>
      ) : (
        <table className="grid controls-table">
          <thead>
            <tr>
              <th aria-label="Control number" />
              <th>Control</th>
              <th>Step</th>
              <th className="num">Start</th>
              <th className="num">SoC after</th>
              <th className="num">Margin Wh</th>
            </tr>
          </thead>
          <tbody>
            {controls.map((k) => {
              const show = () =>
                select({ kind: k.kind === "charge" ? "station" : "task", id: k.target });
              const m = k.socAfterWh != null ? k.socAfterWh - u.reserve_wh : null;
              return (
                <tr key={`${k.n}-${k.target}`} onClick={show}>
                  <td className="ctl">{k.n}</td>
                  <td>
                    <button type="button" className="rowbtn" onClick={show}>
                      {k.target}
                    </button>
                  </td>
                  <td className="muted">
                    {k.kind === "charge"
                      ? `${k.step.toLowerCase()} stop`
                      : k.step.toLowerCase().replace("_", " ")}
                  </td>
                  <td className="num">{k.etaStart != null ? met(k.etaStart) : "–"}</td>
                  <td className="num">{k.socAfterWh != null ? `${fmt(k.socAfterWh)} Wh` : "–"}</td>
                  <td className={`num ${m != null && m < 0 ? "state-danger" : ""}`}>
                    {m == null ? "–" : `${m >= 0 ? "+" : ""}${fmt(m)}`}
                    {m != null && m < 0 && <span className="below"> below reserve</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}

const TYPES: TaskCreate["type"][] = ["ASSESS", "CONFIRM", "DELIVERY", "SAR", "SURVEY", "RELAY"];

/** Add a task (US-01): a map click or typed x/y; priority preset to 5. */
export function AddTaskForm({ stations }: { stations: string[] }) {
  const armed = useConsole((s) => s.addTaskArmed);
  const tablet = useConsole((s) => s.device === "tablet");
  const [x, y] = useConsole((s) => s.draftPos);
  const [type, setType] = useState<TaskCreate["type"]>("ASSESS");
  const [priority, setPriority] = useState(5);
  const [pickup, setPickup] = useState("");
  if (!armed && !x && !y) return null;
  const close = () => {
    armAddTask(false);
    setSnapshot({ draftPos: ["", ""] });
  };
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const body = {
      type,
      priority,
      pos: [Number(x), Number(y)],
      ...(type === "DELIVERY" && pickup ? { pickup } : {}),
    } as TaskCreate;
    const r = await act(api.POST("/tasks", { body }));
    if (r) {
      setSnapshot({ submitted: [...getSnapshot().submitted, r.subject] });
      close();
    }
  };
  return (
    <form
      className="add-task"
      aria-label="Add task"
      data-testid="add-task"
      onSubmit={(e) => void submit(e)}
    >
      <div className="head">
        <h2>New task</h2>
        <div className="group">
          <button
            type="button"
            className="btn btn-sm"
            aria-pressed={armed}
            onClick={() => armAddTask(!armed)}
          >
            <Icon name="target" />
            {armed ? (tablet ? "Tap the map" : "Click the map") : "Place on map"}
          </button>
          <button type="button" className="btn btn-sm" aria-label="Close new task" onClick={close}>
            <Icon name="close" />
          </button>
        </div>
      </div>
      <label className="field">
        Type
        <select value={type} onChange={(e) => setType(e.target.value as TaskCreate["type"])}>
          {TYPES.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
      </label>
      <label className="field">
        Priority
        <input
          type="number"
          min={1}
          max={5}
          value={priority}
          onChange={(e) => setPriority(Number(e.target.value))}
        />
      </label>
      <label className="field">
        x m
        <input
          required
          inputMode="numeric"
          value={x}
          onChange={(e) => setSnapshot({ draftPos: [e.target.value, y] })}
        />
      </label>
      <label className="field">
        y m
        <input
          required
          inputMode="numeric"
          value={y}
          onChange={(e) => setSnapshot({ draftPos: [x, e.target.value] })}
        />
      </label>
      {type === "DELIVERY" && (
        <label className="field wide">
          Pickup station
          <select value={pickup} onChange={(e) => setPickup(e.target.value)}>
            <option value="">First station</option>
            {stations.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
      )}
      <button type="submit" className="btn btn-primary" style={{ gridColumn: "-2 / -1" }}>
        Add task
      </button>
    </form>
  );
}

const TAB_LABEL: Record<Tab, string> = {
  fleet: "Fleet",
  tasks: "Tasks",
  energy: "Energy",
  replans: "Replans",
  mission: "Mission",
};

export function TabbedViews({ state }: { state: State }) {
  const tab = useConsole((s) => s.tab);
  const stale = useStale();
  const counts: Partial<Record<Tab, number>> = {
    fleet: state.uavs.length,
    tasks: state.tasks.filter((t) => ["PENDING", "ASSIGNED", "IN_PROGRESS"].includes(t.status))
      .length,
    replans: state.replans.length,
  };
  const onKey = (e: React.KeyboardEvent) => {
    const i = TABS.indexOf(tab);
    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!d) return;
    const next = TABS[(i + d + TABS.length) % TABS.length]!;
    setTab(next);
    // roving tabindex: focus follows the selected tab (WAI-ARIA tabs pattern)
    document.getElementById(`tab-${next}`)?.focus();
  };
  return (
    <>
      <div className="tabs" role="tablist" aria-label="Views" onKeyDown={onKey}>
        {TABS.map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            id={`tab-${t}`}
            aria-selected={tab === t}
            aria-controls="tab-panel"
            tabIndex={tab === t ? 0 : -1}
            onClick={() => setTab(t)}
          >
            {TAB_LABEL[t]}
            {counts[t] != null && <span className="count">{counts[t]}</span>}
          </button>
        ))}
      </div>
      {stale && (
        <p className="stale-note" role="status">
          Not live · values as of {met(state.clock.t)}
        </p>
      )}
      <div
        className="panel-scroll"
        role="tabpanel"
        id="tab-panel"
        aria-labelledby={`tab-${tab}`}
        data-stale={stale}
      >
        {tab === "fleet" && <FleetView uavs={state.uavs} />}
        {tab === "tasks" && <TaskView tasks={state.tasks} />}
        {tab === "energy" && <EnergyView state={state} />}
        {tab === "replans" && <ReplansView state={state} />}
        {tab === "mission" && <MissionView state={state} />}
      </div>
    </>
  );
}
