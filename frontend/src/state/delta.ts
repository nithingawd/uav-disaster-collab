// Applies `WS /stream` messages to the console state (mirror of `api/stream.py::Differ`).
import type { Delta, State } from "../api/client";

export const COLLECTIONS = ["uavs", "tasks", "stations", "hazards", "alerts", "groups"] as const;
type Collection = (typeof COLLECTIONS)[number];
type Entity = Record<string, unknown>;

export function keyOf(collection: Collection, e: Entity): string {
  return collection === "groups" ? (e.uav_ids as string[]).join(",") : String(e.id);
}

/**
 * The next state, or `null` if `d` cannot be applied (a delta with no base state or a gap
 * in `seq`). The caller then reconnects, and the server starts again with a full state.
 */
export function applyDelta(prev: State | null, prevSeq: number, d: Delta): State | null {
  if (d.kind === "full") return d.state ?? null;
  if (prev === null || d.seq !== prevSeq + 1) return null;
  const next = { ...prev, ...(d.scalars as Partial<State>) } as State;
  for (const c of COLLECTIONS) {
    const ups = (d.upserts?.[c] ?? []) as Entity[];
    const gone = new Set(d.removes?.[c] ?? []);
    const order = d.order?.[c];
    if (ups.length === 0 && gone.size === 0 && !order) continue;
    const byKey = new Map(ups.map((e) => [keyOf(c, e), e]));
    const out: Entity[] = [];
    for (const e of prev[c] as unknown as Entity[]) {
      const k = keyOf(c, e);
      if (gone.has(k)) continue;
      out.push(byKey.get(k) ?? e);
      byKey.delete(k);
    }
    out.push(...byKey.values()); // new entities, in server order
    // The server sends the full key order only when keeping and appending would be wrong.
    const byOrder = order && new Map(out.map((e) => [keyOf(c, e), e]));
    (next as unknown as Record<Collection, Entity[]>)[c] = byOrder
      ? order.map((k) => byOrder.get(k)!)
      : out;
  }
  return next;
}
