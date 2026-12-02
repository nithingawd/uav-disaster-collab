// Side column: pinned alert stack (never hidden, PRD 21.4 item 1), undo/error strip, the
// selected UAV's course card, the add-task form and the tabbed views.
import { forwardRef, useEffect, useState } from "react";
import { api, type State, type TaskCreate } from "../api/client";
import { Icon } from "../components/Icon";
import { courseControls } from "../map/course";
import { reserveRisk, socPct } from "../map/layers";
import {
  TABS,
  act,
  armAddTask,
  expirePending,
  getSnapshot,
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

export const AlertsPanel = forwardRef<HTMLElement, { state: State }>(function AlertsPanel(
  { state },
  ref,
) {
  const open = state.alerts.filter((a) => !a.acked);
  const ack = (id: string) =>
    void api.POST("/alerts/{alert_id}/ack", { params: { path: { alert_id: id } } });
  return (
    <section className="alerts" aria-label="Alerts" data-testid="alerts" ref={ref} tabIndex={-1}>
      <h2 className="sr-only">{open.length} unacknowledged alerts</h2>
      {open.length === 0 ? (
        <p className="alerts-empty">
          <Icon name="ok" />
          No open alerts.
        </p>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }} aria-live="assertive">
          {open.map((a) => (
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
                </p>
              </div>
              <div className="actions">
                {SUBJECT[a.kind] && (
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => select({ kind: SUBJECT[a.kind]!, id: a.subject })}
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
    </section>
  );
});

const ACTION_LABEL: Record<string, string> = {
  ground: "Grounded",
  cancel: "Cancelled",
  add_task: "Added",
};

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

/** The selected UAV's course: control descriptions in visit order (signature). */
export function CourseCard({ state }: { state: State }) {
  const sel = useConsole((s) => s.selection);
  const plan = useConsole((s) => s.plan);
  const u = sel?.kind === "uav" ? state.uavs.find((x) => x.id === sel.id) : undefined;
  if (!u) return null;
  const controls = courseControls(state, plan, u.id);
  const margin = u.soc_wh - u.reserve_wh;
  return (
    <section className="course" aria-label={`Course of ${u.id}`} data-testid="course">
      <div className="course-head">
        <h2>
          {u.id} · {controls.length} {controls.length === 1 ? "control" : "controls"}
        </h2>
        <div className="group">
          {u.alive &&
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
          <span className={reserveRisk(u) ? "state-caution" : undefined}>
            Reserve {fmt(u.reserve_wh)} Wh · margin <b>{fmt(margin)} Wh</b>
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
            </tr>
          </thead>
          <tbody>
            {controls.map((k) => (
              <tr
                key={`${k.n}-${k.target}`}
                onClick={() =>
                  select({ kind: k.kind === "charge" ? "station" : "task", id: k.target })
                }
              >
                <td className="ctl">{k.n}</td>
                <td>{k.target}</td>
                <td className="muted">
                  {k.kind === "charge"
                    ? `${k.step.toLowerCase()} stop`
                    : k.step.toLowerCase().replace("_", " ")}
                </td>
                <td className="num">{k.etaStart != null ? met(k.etaStart) : "–"}</td>
                <td className="num">{k.socAfterWh != null ? `${fmt(k.socAfterWh)} Wh` : "–"}</td>
              </tr>
            ))}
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
  const counts: Partial<Record<Tab, number>> = {
    fleet: state.uavs.length,
    tasks: state.tasks.filter((t) => ["PENDING", "ASSIGNED", "IN_PROGRESS"].includes(t.status))
      .length,
    replans: state.replans.length,
  };
  const onKey = (e: React.KeyboardEvent) => {
    const i = TABS.indexOf(tab);
    if (e.key === "ArrowRight") setTab(TABS[(i + 1) % TABS.length]!);
    if (e.key === "ArrowLeft") setTab(TABS[(i + TABS.length - 1) % TABS.length]!);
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
      <div className="panel-scroll" role="tabpanel" id="tab-panel" aria-labelledby={`tab-${tab}`}>
        {tab === "fleet" && <FleetView uavs={state.uavs} />}
        {tab === "tasks" && <TaskView tasks={state.tasks} />}
        {tab === "energy" && <EnergyView state={state} />}
        {tab === "replans" && <ReplansView state={state} />}
        {tab === "mission" && <MissionView state={state} />}
      </div>
    </>
  );
}
