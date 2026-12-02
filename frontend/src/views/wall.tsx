// Wall display (PRD 8B.9 adapt, >= 2560 px): what the incident commander reads from 2–4 m.
// The fleet strip (every UAV's SoC number, reserve and mode, lowest SoC first) and the
// critical-task coverage summary. Both are read-only at a glance; a click still selects.
import type { State, Task, Uav } from "../api/client";
import { Icon } from "../components/Icon";
import { OPEN, criticalUnassigned, reserveRisk, socPct } from "../map/layers";
import { select, useConsole } from "../state/store";
import { MODE } from "./tables";

/** Alive UAVs lowest SoC first, failed ones last (the alert band already names them). */
export function bySocAscending(uavs: Uav[]): Uav[] {
  return [...uavs].sort(
    (a, b) =>
      Number(b.alive) - Number(a.alive) || a.soc_wh / a.capacity_wh - b.soc_wh / b.capacity_wh,
  );
}

export function WallFleetStrip({ uavs }: { uavs: Uav[] }) {
  const sel = useConsole((s) => (s.selection?.kind === "uav" ? s.selection.id : null));
  // At most 14 per row (cells stay wide enough for id, mode and reserve); rows balanced.
  const cols = Math.ceil(uavs.length / Math.ceil(uavs.length / 14)) || 1;
  return (
    <section className="wall-fleet" aria-label="Fleet, lowest SoC first" data-testid="wall-fleet">
      <ol style={{ "--cols": cols } as React.CSSProperties}>
        {bySocAscending(uavs).map((u) => {
          const risk = reserveRisk(u);
          const level = !u.alive ? "danger" : risk ? "caution" : "ok";
          const p = socPct(u);
          const r = u.capacity_wh > 0 ? Math.round((100 * u.reserve_wh) / u.capacity_wh) : 0;
          return (
            <li key={u.id} data-uav={u.id} data-level={level} aria-current={sel === u.id}>
              <button type="button" onClick={() => select({ kind: "uav", id: u.id })}>
                <span className="id">{u.id}</span>
                <span className="mode">{MODE(u)}</span>
                <span className="soc-num" data-testid="wall-soc">
                  {u.alive ? `${p}%` : "–"}
                </span>
                <span className="soc-bar" aria-hidden>
                  <i style={{ width: `${u.alive ? p : 0}%` }} />
                  <b style={{ left: `${r}%` }} />
                </span>
                <span className="reserve">
                  {risk && <Icon name="caution" />}
                  res {r}%
                  <span className="sr-only">{risk ? ", reserve at risk" : ", reserve"}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

/** The first few ids (a wall is read, not scanned), the rest as a count. */
function TaskIds({ tasks, max = 8 }: { tasks: Task[]; max?: number }) {
  if (tasks.length === 0) return null;
  return (
    <span className="ids">
      {tasks.slice(0, max).map((t) => (
        <button
          key={t.id}
          type="button"
          className="rowbtn"
          onClick={() => select({ kind: "task", id: t.id })}
        >
          {t.id}
        </button>
      ))}
      {tasks.length > max && <span className="faint">+{tasks.length - max} more</span>}
    </span>
  );
}

/** Critical-task coverage: unassigned critical tasks and deadlines at risk, no clicks needed. */
export function CoverageSummary({ state }: { state: State }) {
  const open = state.tasks.filter((t) => OPEN.has(t.status));
  const critical = open.filter((t) => t.priority >= 5);
  const unassigned = critical.filter(criticalUnassigned);
  const atRisk = open.filter((t) => t.deadline_risk !== "none");
  const late = atRisk.filter((t) => t.deadline_risk === "late").length;
  return (
    <section className="coverage" aria-label="Critical task coverage" data-testid="coverage">
      <div data-level={unassigned.length ? "danger" : "ok"}>
        <b>{unassigned.length}</b>
        <span>
          critical {unassigned.length === 1 ? "task" : "tasks"} unassigned
          <span className="faint"> of {critical.length} open</span>
        </span>
        <TaskIds tasks={unassigned} />
      </div>
      <div data-level={late ? "danger" : atRisk.length ? "caution" : "ok"}>
        <b>{atRisk.length}</b>
        <span>
          {atRisk.length === 1 ? "deadline" : "deadlines"} at risk
          {late > 0 && <span className="faint"> · {late} late</span>}
        </span>
        <TaskIds tasks={atRisk} />
      </div>
    </section>
  );
}
