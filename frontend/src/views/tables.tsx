// Fleet, task and energy views: plain tables, UNSTYLED placeholders (layout, encoding and
// copy are decided by Impeccable in 8B). Rows are selectable for linked highlighting.
import { api, type Station, type Task, type Uav } from "../api/client";
import { act, select, useConsole, type EntityKind } from "../state/store";
import { fmt, pct } from "./format";

function useSelected(kind: EntityKind): string | null {
  return useConsole((s) => (s.selection?.kind === kind ? s.selection.id : null));
}

function SelectButton({ kind, id }: { kind: EntityKind; id: string }) {
  return (
    <button type="button" onClick={() => select({ kind, id })}>
      {id}
    </button>
  );
}

export function FleetView({ uavs }: { uavs: Uav[] }) {
  const sel = useSelected("uav");
  const ground = (u: Uav) => {
    if (window.confirm(`Ground ${u.id}? It returns to a station and leaves planning.`))
      void act(api.POST("/uavs/{uav_id}/ground", { params: { path: { uav_id: u.id } } }));
  };
  const release = (u: Uav) =>
    void act(api.POST("/uavs/{uav_id}/release", { params: { path: { uav_id: u.id } } }));
  return (
    <section aria-label="Fleet" data-testid="fleet-view">
      <table>
        <thead>
          <tr>
            <th>UAV</th>
            <th>class</th>
            <th>mode</th>
            <th>SoC Wh</th>
            <th>SoC %</th>
            <th>reserve Wh</th>
            <th>SoC at plan end Wh</th>
            <th>current task</th>
            <th>next task</th>
            <th>next charge</th>
            <th>charge ETA s</th>
            <th>connected</th>
            <th>health</th>
            <th>action</th>
          </tr>
        </thead>
        <tbody>
          {uavs.map((u) => (
            <tr key={u.id} aria-selected={sel === u.id} data-uav={u.id}>
              <td>
                <SelectButton kind="uav" id={u.id} />
              </td>
              <td>{u.uav_class}</td>
              <td>
                {u.alive ? u.mode : "FAILED"}
                {u.grounded ? " (grounded)" : ""}
                {u.rtb ? " (return)" : ""}
              </td>
              <td>{fmt(u.soc_wh)}</td>
              <td>{pct(u.soc_wh, u.capacity_wh)}</td>
              <td>{fmt(u.reserve_wh)}</td>
              <td>{fmt(u.soc_end_wh)}</td>
              <td>{u.current_task_id ?? "-"}</td>
              <td>{u.next_task_id ?? "-"}</td>
              <td>{u.next_charge_station ?? "-"}</td>
              <td>{fmt(u.next_charge_eta_s)}</td>
              <td>{u.connected ? "yes" : "no"}</td>
              <td>{fmt(u.health)}</td>
              <td>
                {u.alive &&
                  (u.grounded ? (
                    <button type="button" onClick={() => release(u)}>
                      Release
                    </button>
                  ) : (
                    <button type="button" onClick={() => ground(u)}>
                      Ground
                    </button>
                  ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

const PRIORITIES = [1, 2, 3, 4, 5];
const OPEN = new Set(["PENDING", "ASSIGNED", "IN_PROGRESS"]);

export function TaskView({ tasks }: { tasks: Task[] }) {
  const sel = useSelected("task");
  const setPriority = (t: Task, priority: number) =>
    void act(
      api.PATCH("/tasks/{task_id}", {
        params: { path: { task_id: t.id } },
        body: { priority, cancel: false },
      }),
    );
  const cancel = (t: Task) => {
    if (window.confirm(`Cancel task ${t.id} (priority ${t.priority})?`))
      void act(
        api.PATCH("/tasks/{task_id}", {
          params: { path: { task_id: t.id } },
          body: { cancel: true },
        }),
      );
  };
  return (
    <section aria-label="Tasks" data-testid="task-view">
      <table>
        <thead>
          <tr>
            <th>task</th>
            <th>type</th>
            <th>priority</th>
            <th>status</th>
            <th>release s</th>
            <th>soft deadline s</th>
            <th>hard deadline s</th>
            <th>deadline risk</th>
            <th>assigned</th>
            <th>ETA s</th>
            <th>action</th>
          </tr>
        </thead>
        <tbody>
          {tasks.map((t) => (
            <tr key={t.id} aria-selected={sel === t.id} data-task={t.id}>
              <td>
                <SelectButton kind="task" id={t.id} />
              </td>
              <td>{t.type}</td>
              <td>
                {OPEN.has(t.status) ? (
                  <select
                    aria-label={`priority of ${t.id}`}
                    value={t.priority}
                    onChange={(e) => setPriority(t, Number(e.target.value))}
                  >
                    {PRIORITIES.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                ) : (
                  t.priority
                )}
              </td>
              <td>
                {t.status}
                {t.cancel_pending ? " (cancel pending)" : ""}
              </td>
              <td>{fmt(t.release_s)}</td>
              <td>{fmt(t.soft_deadline_s)}</td>
              <td>{fmt(t.hard_deadline_s)}</td>
              <td>{t.deadline_risk}</td>
              <td>{t.assigned_uav ?? "-"}</td>
              <td>{fmt(t.eta_start_s)}</td>
              <td>
                {OPEN.has(t.status) && !t.cancel_pending && (
                  <button type="button" onClick={() => cancel(t)}>
                    Cancel
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function EnergyView({ stations, uavs }: { stations: Station[]; uavs: Uav[] }) {
  const sel = useSelected("station");
  const alive = uavs.filter((u) => u.alive);
  const sum = (f: (u: Uav) => number) => alive.reduce((a, u) => a + f(u), 0);
  return (
    <section aria-label="Energy" data-testid="energy-view">
      <dl>
        <dt>fleet SoC Wh</dt>
        <dd>{fmt(sum((u) => u.soc_wh))}</dd>
        <dt>fleet capacity Wh</dt>
        <dd>{fmt(sum((u) => u.capacity_wh))}</dd>
        <dt>fleet reserve Wh</dt>
        <dd>{fmt(sum((u) => u.reserve_wh))}</dd>
      </dl>
      <table>
        <thead>
          <tr>
            <th>station</th>
            <th>online</th>
            <th>usable for planning</th>
            <th>occupied / slots</th>
            <th>queue</th>
            <th>spare packs</th>
            <th>reservations (UAV kind start-end s)</th>
          </tr>
        </thead>
        <tbody>
          {stations.map((s) => (
            <tr key={s.id} aria-selected={sel === s.id} data-station={s.id}>
              <td>
                <SelectButton kind="station" id={s.id} />
                {s.mobile ? " (mobile)" : ""}
              </td>
              <td>{s.online ? "yes" : "no"}</td>
              <td>{s.usable ? "yes" : "no"}</td>
              <td>
                {s.occupancy} / {s.slots}
              </td>
              <td>{s.queue.length ? s.queue.join(", ") : "-"}</td>
              <td>{s.spare_packs ?? "-"}</td>
              <td>
                {s.reservations.length
                  ? s.reservations
                      .map((r) => `${r.uav_id} ${r.kind} ${fmt(r.start_s)}-${fmt(r.end_s)}`)
                      .join("; ")
                  : "-"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
