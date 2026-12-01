// The selected UAV's remaining plan as an orienteering course: numbered controls in visit
// order. Shared by the map (circles, legs) and the course card (control descriptions).
import type { Plan, State } from "../api/client";

export interface Control {
  n: number;
  kind: "task" | "charge";
  /** Task id, or station id for a charge/swap stop. */
  target: string;
  /** Step kind as planned (DO_TASK, PICKUP, DROP, CHARGE, SWAP). */
  step: string;
  pos: [number, number];
  etaStart: number | null;
  socAfterWh: number | null;
}

const TASK_STEPS = new Set(["DO_TASK", "PICKUP", "DROP"]);
const CHARGE_STEPS = new Set(["CHARGE", "SWAP"]);

/**
 * Controls of `uavId`'s remaining plan. Uses `GET /plan` when available; otherwise (fixtures)
 * falls back to the UAV's current task, next task and next charge stop from the stream.
 */
export function courseControls(state: State, plan: Plan | null, uavId: string): Control[] {
  const taskPos = new Map(state.tasks.map((t) => [t.id, [t.pos.x, t.pos.y] as [number, number]]));
  const stationPos = new Map(
    state.stations.map((s) => [s.id, [s.pos.x, s.pos.y] as [number, number]]),
  );
  const out: Control[] = [];
  const push = (step: string, target: string, eta: number | null, soc: number | null) => {
    const charge = CHARGE_STEPS.has(step);
    const pos = charge ? stationPos.get(target) : taskPos.get(target);
    const last = out[out.length - 1];
    if (!pos || (last && last.target === target && last.step === step)) return;
    out.push({
      n: out.length + 1,
      kind: charge ? "charge" : "task",
      target,
      step,
      pos,
      etaStart: eta,
      socAfterWh: soc,
    });
  };
  const up = plan?.uavs.find((p) => p.uav_id === uavId);
  if (up) {
    for (const s of up.steps.slice(up.step_idx)) {
      if (s.target_id && (TASK_STEPS.has(s.kind) || CHARGE_STEPS.has(s.kind)))
        push(s.kind, s.target_id, s.eta_start_s, s.soc_after_wh);
    }
    return out;
  }
  const u = state.uavs.find((x) => x.id === uavId);
  if (!u) return out;
  if (u.current_task_id) push("DO_TASK", u.current_task_id, null, null);
  if (u.next_task_id) push("DO_TASK", u.next_task_id, null, null);
  if (u.next_charge_station) push("CHARGE", u.next_charge_station, u.next_charge_eta_s, null);
  return out;
}
