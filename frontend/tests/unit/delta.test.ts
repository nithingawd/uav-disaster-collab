import { describe, expect, it } from "vitest";
import type { Delta, State } from "../../src/api/client";
import { applyDelta } from "../../src/state/delta";
import nominal from "./fixtures/nominal.json";

const base = nominal.state as unknown as State;
const full: Delta = { kind: "full", seq: 1, state: base, scalars: {}, upserts: {}, removes: {} };
const delta = (p: Partial<Delta>): Delta => ({
  kind: "delta",
  seq: 2,
  state: null,
  scalars: {},
  upserts: {},
  removes: {},
  ...p,
});

describe("applyDelta", () => {
  it("takes a full state", () => {
    expect(applyDelta(null, 0, full)).toBe(base);
  });

  it("replaces changed entities in place and appends new ones", () => {
    const u0 = { ...base.uavs[0]!, soc_wh: 1 };
    const fresh = { ...base.uavs[1]!, id: "NEW-01" };
    const next = applyDelta(base, 1, delta({ upserts: { uavs: [fresh, u0] } }))!;
    expect(next.uavs[0]!.soc_wh).toBe(1);
    expect(next.uavs.map((u) => u.id)).toEqual([...base.uavs.map((u) => u.id), "NEW-01"]);
    expect(next.tasks).toBe(base.tasks); // untouched collections keep their identity
  });

  it("removes entities and applies scalars", () => {
    const gone = base.tasks[0]!.id;
    const clock = { ...base.clock, t: 999 };
    const next = applyDelta(base, 1, delta({ removes: { tasks: [gone] }, scalars: { clock } }))!;
    expect(next.tasks.some((t) => t.id === gone)).toBe(false);
    expect(next.clock.t).toBe(999);
  });

  it("reorders a collection when the server sends its key order", () => {
    const [a, b, ...rest] = base.tasks;
    const order = [b!.id, a!.id, ...rest.map((t) => t.id)];
    const next = applyDelta(base, 1, delta({ order: { tasks: order } }))!;
    expect(next.tasks.map((t) => t.id)).toEqual(order);
  });

  it("keys groups by their UAV ids", () => {
    const g = { uav_ids: ["A", "B"], mode: "decentralized" as const, algorithm: "cbba" };
    const s = { ...base, groups: [{ ...g, mode: "centralized" as const }] };
    expect(applyDelta(s, 1, delta({ upserts: { groups: [g] } }))!.groups).toEqual([g]);
  });

  it("refuses a sequence gap or a delta without a base", () => {
    expect(applyDelta(base, 1, delta({ seq: 3 }))).toBeNull();
    expect(applyDelta(null, 1, delta({}))).toBeNull();
  });
});
