// Replans (plan diff with reason notes beside the changed rows) and mission (KPIs, comm
// components, event log with jump-to-event in replay).
import type { State } from "../api/client";
import { select } from "../state/store";
import { control } from "./control";
import { fmt, met } from "./format";

const REASON: Record<string, string> = {
  UAV_FAILURE: "UAV failed",
  STATION_STATE: "station state changed",
  STATION_MOVE: "mobile station moved",
  HAZARD_ADD: "hazard on a planned path",
  HAZARD_UPDATE: "hazard grew onto a planned path",
  DEVIATION: "SoC or timing drifted from the plan",
  OPERATOR_GROUND: "operator grounded a UAV",
};

export function ReplansView({ state }: { state: State }) {
  const rounds = [...state.replans].reverse();
  return (
    <section aria-label="Plan changes" data-testid="plan-diff">
      {rounds.length === 0 ? (
        <div className="empty">
          <h3>No replans yet</h3>
          <p>Each replanning cycle appears here with what changed and why.</p>
        </div>
      ) : (
        rounds.map((r) => (
          <article key={`${r.t}-${r.kind}`} className="replan">
            <div className="replan-head">
              <b>{met(r.t)}</b>
              <span>{r.kind.toLowerCase().replaceAll("_", " ")}</span>
              {r.escalated && <span className="state-caution">escalated to full</span>}
              <span className="faint">{fmt(r.latency_s, 2)} s</span>
            </div>
            {r.changes.length === 0 ? (
              <p className="faint">No assignment changed.</p>
            ) : (
              <div className="replan-changes">
                {r.changes.map((c, i) => (
                  <div key={c.task_id} style={{ display: "contents" }}>
                    <button
                      type="button"
                      className="rowbtn"
                      onClick={() => select({ kind: "task", id: c.task_id })}
                    >
                      {c.task_id}
                    </button>
                    <span>
                      {c.before ?? "unassigned"} → {c.after ?? "unassigned"}
                    </span>
                    <span className="note">
                      {i === 0 ? r.reasons.map((x) => REASON[x] ?? x.toLowerCase()).join("; ") : ""}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </article>
        ))
      )}
    </section>
  );
}

const KPI_LABEL: Record<string, string> = {
  pwc: "Priority-weighted completion",
  critical_response_time_s: "Critical response, s",
  deadline_satisfaction_rate: "Deadlines met",
  energy_per_task_wh: "Energy per task, Wh",
  battery_depletion_events: "Battery depletions",
  reserve_violations: "Reserve violations",
};

export function MissionView({ state }: { state: State }) {
  const replay = state.mode === "replay";
  const events = [...state.events].reverse();
  return (
    <section aria-label="Mission" data-testid="mission-view">
      <dl className="facts">
        <dt>Scenario</dt>
        <dd>{state.scenario}</dd>
        <dt>Run</dt>
        <dd>{state.run_id ?? "live session"}</dd>
        <dt>Clock</dt>
        <dd>
          {met(state.clock.t)} of {met(state.clock.duration_s)}
        </dd>
        <dt>Wind</dt>
        <dd>
          {fmt(Math.hypot(...state.wind_mps), 1)} m/s ({fmt(state.wind_mps[0], 1)} east,{" "}
          {fmt(state.wind_mps[1], 1)} north)
        </dd>
        {Object.entries(state.kpis).map(([k, v]) => (
          <div key={k} style={{ display: "contents" }}>
            <dt>{KPI_LABEL[k] ?? k.replaceAll("_", " ")}</dt>
            <dd className="num" style={{ textAlign: "left" }}>
              {fmt(v, Math.abs(v ?? 0) < 10 ? 2 : 0)}
            </dd>
          </div>
        ))}
      </dl>
      <div className="section-head">
        <h2>Comm components</h2>
      </div>
      <table className="grid">
        <thead>
          <tr>
            <th>UAVs</th>
            <th>Coordination</th>
            <th>Algorithm</th>
          </tr>
        </thead>
        <tbody>
          {state.groups.map((g) => (
            <tr key={g.uav_ids.join(",")}>
              <td style={{ whiteSpace: "normal" }}>{g.uav_ids.join(", ")}</td>
              <td className={g.mode === "decentralized" ? "state-caution" : undefined}>{g.mode}</td>
              <td>{g.algorithm}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="section-head">
        <h2>Event log</h2>
        {replay && <span className="muted">Jump moves the replay to the event</span>}
      </div>
      <div className="log" data-testid="event-log">
        <ol>
          {events.map((e, i) => (
            <li key={`${e.t}-${e.type}-${i}`}>
              <span className="muted">{met(e.t)}</span>
              <span>
                {e.type
                  .replace(/^EVENT_/, "")
                  .toLowerCase()
                  .replaceAll("_", " ")}{" "}
                <span className="faint">
                  {Object.values(e.data)
                    .filter((v) => typeof v !== "object")
                    .join(" · ")}
                </span>
              </span>
              {replay ? (
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => control({ action: "seek", t: e.t })}
                >
                  Jump
                </button>
              ) : (
                <span />
              )}
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
