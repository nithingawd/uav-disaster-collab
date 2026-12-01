import { describe, expect, it } from "vitest";
import type { State, WorldStatic } from "../../src/api/client";
import { buildLayers, pickedSelection } from "../../src/map/layers";
import { LAYERS, type LayerId } from "../../src/state/store";
import nominal from "./fixtures/nominal.json";

const state = nominal.state as unknown as State;
const world = nominal.world as unknown as WorldStatic;
const all = Object.fromEntries(LAYERS.map((l) => [l, true])) as Record<LayerId, boolean>;

describe("buildLayers", () => {
  it("builds every layer with data bound", () => {
    const ids = buildLayers(state, world, all, null).map((l) => l.id);
    expect(ids).toEqual(
      expect.arrayContaining(["buildings", "uavs", "tasks", "stations", "routes", "comm", "wind"]),
    );
    const uavs = buildLayers(state, world, all, null).find((l) => l.id === "uavs")!;
    expect(uavs.props.data).toBe(state.uavs);
  });

  it("drops toggled-off layers", () => {
    const ids = buildLayers(state, world, { ...all, uavs: false, routes: false }, null).map(
      (l) => l.id,
    );
    expect(ids).not.toContain("uavs");
    expect(ids).not.toContain("routes");
  });

  it("highlights the selected entity (linked highlighting)", () => {
    const id = state.uavs[2]!.id;
    const uavs = buildLayers(state, world, all, { kind: "uav", id }).find((l) => l.id === "uavs")!;
    expect(uavs.props.highlightedObjectIndex).toBe(2);
  });

  it("maps a picked object to a selection", () => {
    expect(pickedSelection("stations", { id: "S1" })).toEqual({ kind: "station", id: "S1" });
    expect(pickedSelection("buildings", { id: "B1" })).toBeNull();
  });
});
