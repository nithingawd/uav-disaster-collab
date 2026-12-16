import { describe, expect, it } from "vitest";
import type { State, WorldStatic } from "../../src/api/client";
import { buildLayers, courseLegs, pickedSelection } from "../../src/map/layers";
import { LAYERS, type LayerId } from "../../src/state/store";
import nominal from "./fixtures/nominal.json";

const state = nominal.state as unknown as State;
const world = nominal.world as unknown as WorldStatic;
const all = Object.fromEntries(LAYERS.map((l) => [l, true])) as Record<LayerId, boolean>;

describe("buildLayers", () => {
  it("builds every layer with data bound", () => {
    const ids = buildLayers({
      state,
      world,
      on: all,
      sel: null,
      theme: "dark",
      plan: null,
      stale: false,
    }).map((l) => l.id);
    expect(ids).toEqual(
      expect.arrayContaining([
        "buildings",
        "uavs",
        "tasks",
        "stations",
        "routes",
        "comm",
        "wind",
        "flood",
        "nfz",
      ]),
    );
    const uavs = buildLayers({
      state,
      world,
      on: all,
      sel: null,
      theme: "dark",
      plan: null,
      stale: false,
    }).find((l) => l.id === "uavs")!;
    expect(uavs.props.data).toBe(state.uavs);
  });

  it("drops toggled-off layers", () => {
    const ids = buildLayers({
      state,
      world,
      on: { ...all, uavs: false, routes: false },
      sel: null,
      theme: "dark",
      plan: null,
      stale: false,
    }).map((l) => l.id);
    expect(ids).not.toContain("uavs");
    expect(ids).not.toContain("routes");
  });

  it("highlights the selected entity (linked highlighting)", () => {
    const id = state.uavs[2]!.id;
    const uavs = buildLayers({
      state,
      world,
      on: all,
      sel: { kind: "uav", id },
      theme: "dark",
      plan: null,
      stale: false,
    }).find((l) => l.id === "uavs")!;
    expect(uavs.props.highlightedObjectIndex).toBe(2);
  });

  it("maps a picked object to a selection", () => {
    expect(pickedSelection("stations", { id: "S1" })).toEqual({ kind: "station", id: "S1" });
    expect(pickedSelection("buildings", { id: "B1" })).toBeNull();
  });
});

describe("course", () => {
  it("draws the selected UAV's plan as numbered controls", () => {
    const u = state.uavs.find((x) => x.current_task_id || x.next_task_id || x.next_charge_station)!;
    const layers = buildLayers({
      state,
      world,
      on: all,
      sel: { kind: "uav", id: u.id },
      theme: "dark",
      plan: null,
      stale: false,
    });
    const ids = layers.map((l) => l.id);
    expect(ids).toEqual(expect.arrayContaining(["course", "course-controls", "course-numbers"]));
    const nums = layers.find((l) => l.id === "course-numbers")!.props.data as { n: number }[];
    expect(nums.map((k) => k.n)).toEqual(nums.map((_, i) => i + 1));
  });
});

describe("performance and course legs", () => {
  const input = {
    state,
    world,
    on: all,
    sel: null,
    theme: "dark" as const,
    plan: null,
    stale: false,
  };
  it("keeps static layer data refs stable across ticks (no re-tessellation)", () => {
    const a = buildLayers(input).find((l) => l.id === "buildings")!;
    const b = buildLayers({ ...input, state: { ...state } }).find((l) => l.id === "buildings")!;
    expect(b.props.data).toBe(a.props.data);
  });

  it("draws a fixed survey grid inside the world boundary", () => {
    const layers = buildLayers(input);
    const grid = layers.find((layer) => layer.id === "survey-grid")!;
    expect(grid.props.data).toContainEqual([
      [1000, 0],
      [1000, world.size_m[1]],
    ]);
    expect(grid.props.data).toContainEqual([
      [0, 1000],
      [world.size_m[0], 1000],
    ]);
    const next = buildLayers({ ...input, state: { ...state } }).find(
      (layer) => layer.id === grid.id,
    );
    expect(next?.props.data).toBe(grid.props.data);
  });

  it("joins the course to its controls when the route stops short", () => {
    expect(
      courseLegs(
        [0, 0],
        [],
        [
          [10, 10],
          [20, 20],
        ],
      ),
    ).toEqual([
      [0, 0],
      [10, 10],
      [20, 20],
    ]);
    expect(
      courseLegs(
        [0, 0],
        [
          [5, 5],
          [20, 20],
        ],
        [[20, 20]],
      ),
    ).toEqual([
      [0, 0],
      [5, 5],
      [20, 20],
    ]);
  });

  it("labels grounded UAVs GND and reserve-risk UAVs with their reserve", () => {
    const u0 = state.uavs[0]!;
    const grounded = { ...u0, id: "G", grounded: true };
    const risky = { ...u0, id: "R", soc_wh: u0.reserve_wh + 1 };
    const s2 = { ...state, uavs: [grounded, risky] };
    const layer = buildLayers({ ...input, state: s2 }).find((l) => l.id === "labels")!;
    const texts = (layer.props.data as { text: string }[]).map((l) => l.text);
    expect(texts.find((t) => t.includes("GND"))).toMatch(/GND$/);
    expect(texts).toContainEqual(expect.stringMatching(/^R \d+% · res \d+%$/));
  });
});
