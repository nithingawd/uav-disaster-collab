// Fleet and task tables. Rows select (linked highlighting); SoC is always a number with the
// reserve shown (PRD 21.4 item 4); colour never carries state alone.
import { useState } from "react";
import { api, type Task, type Uav } from "../api/client";
import { Icon } from "../components/Icon";
import { belowReserve, criticalUnassigned, reserveRisk, socPct } from "../map/layers";
import { act, select, useConsole, type EntityKind } from "../state/store";
import { eta, fmt, met } from "./format";

function useSelected(kind: EntityKind): string | null {
  return useConsole((s) => (s.selection?.kind === kind ? s.selection.id : null));
}

export function groundUav(u: Uav): void {
  if (
    window.confirm(
      `Ground ${u.id}? It returns to a station and leaves planning. You can undo for 10 s.`,
    )
  )
    void act(api.POST("/uavs/{uav_id}/ground", { params: { path: { uav_id: u.id } } }));
}

export function releaseUav(u: Uav): void {
  void act(api.POST("/uavs/{uav_id}/release", { params: { path: { uav_id: u.id } } }));
}

function Soc({ u }: { u: Uav }) {
  const level = !u.alive || belowReserve(u) ? "danger" : reserveRisk(u) ? "caution" : "ok";
  const p = socPct(u);
  const r = u.capacity_wh > 0 ? (100 * u.reserve_wh) / u.capacity_wh : 0;
  return (
    <span className="soc" data-level={level}>
      <span className="num">{u.alive ? `${p}%` : "–"}</span>
      <span className="soc-bar" aria-hidden>
        <i style={{ width: `${u.alive ? p : 0}%` }} />
        <b style={{ left: `${r}%` }} />
      </span>
    </span>
  );
}

export const MODE = (u: Uav) =>
  !u.alive ? "FAILED" : u.grounded ? "GROUNDED" : u.rtb ? "RETURN" : u.mode;

export function FleetView({ uavs }: { uavs: Uav[] }) {
  const sel = useSelected("uav");
  // brief §6: lowest SoC first by default; the UAV header restores fleet order
  const [bySoc, setBySoc] = useState(true);
  if (uavs.length === 0)
    return (
      <section aria-label="Fleet" data-testid="fleet-view">
        <div className="empty">
          <h3>No UAVs in this scenario</h3>
          <p>The fleet appears here when the simulation reports its first UAV.</p>
        </div>
      </section>
    );
  const rows = bySoc
    ? [...uavs].sort(
        (a, b) =>
          Number(b.alive) - Number(a.alive) || a.soc_wh / a.capacity_wh - b.soc_wh / b.capacity_wh,
      )
    : uavs;
  return (
    <section aria-label="Fleet" data-testid="fleet-view">
      <table className="grid fleet-grid">
        <thead>
          <tr>
            <th>
              <button
                type="button"
                className="rowbtn sort"
                aria-pressed={!bySoc}
                onClick={() => setBySoc(false)}
              >
                UAV
              </button>
            </th>
            <th aria-sort={bySoc ? "ascending" : undefined}>
              <button
                type="button"
                className="rowbtn sort"
                aria-pressed={bySoc}
                onClick={() => setBySoc(true)}
              >
                SoC
                {bySoc && <Icon name="sort-up" label="sorted lowest first" />}
              </button>
            </th>
            <th className="num col-wh">Wh</th>
            <th className="num">Margin Wh</th>
            <th>Mode</th>
            <th>Task</th>
            <th>Next charge</th>
            <th className="col-link">Link</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((u) => {
            const margin = u.soc_wh - u.reserve_wh;
            const below = belowReserve(u);
            return (
              <tr
                key={u.id}
                aria-selected={sel === u.id}
                data-uav={u.id}
                onClick={() => select({ kind: "uav", id: u.id })}
              >
                <td>
                  <button
                    type="button"
                    className="rowbtn"
                    onClick={() => select({ kind: "uav", id: u.id })}
                  >
                    {u.id}
                  </button>
                </td>
                <td>
                  <Soc u={u} />
                </td>
                <td className="num col-wh">{u.alive ? fmt(u.soc_wh) : "–"}</td>
                <td
                  className={`num ${below ? "state-danger" : reserveRisk(u) ? "state-caution" : ""}`}
                >
                  {u.alive ? `${margin >= 0 ? "+" : ""}${fmt(margin)}` : "–"}
                  {below && <span className="below"> below reserve</span>}
                  <span className="sr-only"> over a reserve of {fmt(u.reserve_wh)} Wh</span>
                </td>
                <td className={!u.alive ? "state-danger" : u.grounded ? "faint" : undefined}>
                  {MODE(u)}
                </td>
                <td>{u.current_task_id ?? u.next_task_id ?? "–"}</td>
                <td>
                  {u.next_charge_station
                    ? `${u.next_charge_station} · ${eta(u.next_charge_eta_s)}`
                    : "–"}
                </td>
                <td className={`col-link ${u.connected ? "faint" : "state-caution"}`}>
                  {u.connected ? "ok" : "lost"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

const OPEN = new Set(["PENDING", "ASSIGNED", "IN_PROGRESS"]);
const RISK_ORDER = { late: 0, at_risk: 1, none: 2 } as const;

export function TaskView({ tasks }: { tasks: Task[] }) {
  const sel = useSelected("task");
  const [showDone, setShowDone] = useState(false);
  const rows = tasks
    .filter((t) => showDone || OPEN.has(t.status))
    .sort(
      (a, b) =>
        Number(criticalUnassigned(b)) - Number(criticalUnassigned(a)) ||
        RISK_ORDER[a.deadline_risk] - RISK_ORDER[b.deadline_risk] ||
        b.priority - a.priority,
    );
  const setPriority = (t: Task, priority: number) =>
    void act(
      api.PATCH("/tasks/{task_id}", {
        params: { path: { task_id: t.id } },
        body: { priority, cancel: false },
      }),
    );
  const cancel = (t: Task) => {
    const what = t.priority >= 5 ? "critical task" : "task";
    if (window.confirm(`Cancel ${what} ${t.id}? You can undo for 10 s.`))
      void act(
        api.PATCH("/tasks/{task_id}", {
          params: { path: { task_id: t.id } },
          body: { cancel: true },
        }),
      );
  };
  return (
    <section aria-label="Tasks" data-testid="task-view">
      <div className="section-head">
        <span className="muted">Unassigned critical first, then by deadline risk and priority</span>
        <label className="group muted">
          <input
            type="checkbox"
            checked={showDone}
            onChange={(e) => setShowDone(e.target.checked)}
          />
          Show closed
        </label>
      </div>
      {rows.length === 0 ? (
        <div className="empty">
          <h3>No open tasks</h3>
          <p>
            Tasks appear here as the scenario releases them. Use Add task on the map to create one.
          </p>
        </div>
      ) : (
        <table className="grid">
          <thead>
            <tr>
              <th>Task</th>
              <th>Type</th>
              <th>P</th>
              <th>Status</th>
              <th>Risk</th>
              <th>UAV</th>
              <th className="num">Start</th>
              <th className="num">Deadline</th>
              <th>
                <span className="sr-only">Action</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((t) => {
              const crit = criticalUnassigned(t);
              return (
                <tr
                  key={t.id}
                  aria-selected={sel === t.id}
                  data-task={t.id}
                  onClick={() => select({ kind: "task", id: t.id })}
                >
                  <td>
                    <button
                      type="button"
                      className="rowbtn"
                      onClick={() => select({ kind: "task", id: t.id })}
                    >
                      {t.id}
                    </button>
                  </td>
                  <td>{t.type}</td>
                  <td onClick={(e) => e.stopPropagation()}>
                    {OPEN.has(t.status) ? (
                      <select
                        aria-label={`Priority of ${t.id}`}
                        value={t.priority}
                        onChange={(e) => setPriority(t, Number(e.target.value))}
                      >
                        {[1, 2, 3, 4, 5].map((p) => (
                          <option key={p} value={p}>
                            {p}
                          </option>
                        ))}
                      </select>
                    ) : (
                      t.priority
                    )}
                  </td>
                  <td className={!OPEN.has(t.status) ? "faint" : undefined}>
                    {t.status.toLowerCase().replace("_", " ")}
                    {t.cancel_pending ? " · cancelling" : ""}
                  </td>
                  <td className={t.deadline_risk === "none" ? "faint" : "state-caution"}>
                    {t.deadline_risk === "none" ? "–" : t.deadline_risk.replace("_", " ")}
                  </td>
                  <td className={crit ? "state-danger" : undefined}>
                    {t.assigned_uav ?? (crit ? "UNASSIGNED" : "–")}
                  </td>
                  <td className="num">{t.eta_start_s != null ? met(t.eta_start_s) : "–"}</td>
                  <td className="num">{met(t.soft_deadline_s)}</td>
                  <td onClick={(e) => e.stopPropagation()}>
                    {OPEN.has(t.status) && !t.cancel_pending && (
                      <button type="button" className="btn btn-sm" onClick={() => cancel(t)}>
                        Cancel
                      </button>
                    )}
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
