// Map layers bound to console data. UNSTYLED placeholder (PRD 8A.3): no colours, sizes or
// widths are chosen here; deck.gl defaults apply. Two exceptions keep the placeholder
// readable and are not design decisions: area layers are outlines only, so stacked areas
// stay visible, and widths/radii are in pixels, so they do not vanish at a 10 km zoom.
// Impeccable replaces all of this in 8B (tokens in frontend/src/design/).
import { LineLayer, PathLayer, PolygonLayer, ScatterplotLayer } from "@deck.gl/layers";
import type { Layer } from "@deck.gl/core";
import type { State, WorldStatic } from "../api/client";
import type { EntityKind, LayerId, Selection } from "../state/store";

type XY = [number, number];
const xy = (p: { x: number; y: number }): XY => [p.x, p.y];

/** The index of the selected entity in `items`, or -1 (deck.gl highlight). */
function selectedIndex(items: { id: string }[], kind: EntityKind, sel: Selection): number {
  return sel?.kind === kind ? items.findIndex((e) => e.id === sel.id) : -1;
}

const AREA = { filled: false, stroked: true, lineWidthUnits: "pixels" as const };
const PIX = { widthUnits: "pixels" as const };

export function buildLayers(
  state: State | null,
  world: WorldStatic | null,
  on: Record<LayerId, boolean>,
  sel: Selection,
): Layer[] {
  const out: Layer[] = [];
  if (world) {
    const intact = world.buildings.filter((b) => !b.collapsed);
    const collapsed = world.buildings.filter((b) => b.collapsed);
    if (on.buildings)
      out.push(
        new PolygonLayer({ id: "buildings", data: intact, getPolygon: (b) => b.polygon, ...AREA }),
      );
    if (on.collapsed)
      out.push(
        new PolygonLayer({
          id: "collapsed",
          data: collapsed,
          getPolygon: (b) => b.polygon,
          ...AREA,
        }),
      );
  }
  if (!state) return out;

  for (const kind of ["fire", "flood", "nfz"] as const) {
    if (!on[kind]) continue;
    const data = state.hazards.filter((h) => h.kind === kind && h.active);
    out.push(
      new PolygonLayer({
        id: kind,
        data,
        getPolygon: (h) => h.polygon,
        pickable: true,
        highlightedObjectIndex: selectedIndex(data, "hazard", sel),
        ...AREA,
      }),
    );
  }
  if (on.wind && world) {
    // One vector from the map centre, 100 s of drift long.
    const c: XY = [world.size_m[0] / 2, world.size_m[1] / 2];
    const [wx, wy] = state.wind_mps;
    out.push(
      new LineLayer({
        id: "wind",
        data: [{ from: c, to: [c[0] + wx * 100, c[1] + wy * 100] as XY }],
        getSourcePosition: (d) => d.from,
        getTargetPosition: (d) => d.to,
        ...PIX,
      }),
    );
  }
  if (on.comm) {
    const pos = new Map(state.uavs.map((u) => [u.id, xy(u.pos)]));
    const links = state.comm_links.filter(([a, b]) => pos.has(a) && pos.has(b));
    out.push(
      new LineLayer({
        id: "comm",
        data: links,
        getSourcePosition: ([a]) => pos.get(a)!,
        getTargetPosition: ([, b]) => pos.get(b)!,
        ...PIX,
      }),
    );
  }
  if (on.routes) {
    const data = state.uavs.filter((u) => u.route.length > 0);
    out.push(
      new PathLayer({
        id: "routes",
        data,
        getPath: (u) => [xy(u.pos), ...u.route.map(xy)],
        highlightedObjectIndex: selectedIndex(data, "uav", sel),
        ...PIX,
      }),
    );
  }
  if (on.tracks) {
    const data = state.uavs.filter((u) => u.track.length > 1);
    out.push(
      new PathLayer({
        id: "tracks",
        data,
        getPath: (u) => u.track.map(xy),
        highlightedObjectIndex: selectedIndex(data, "uav", sel),
        ...PIX,
      }),
    );
  }
  if (on.tasks) {
    const areas = state.tasks.filter((t) => t.polygon);
    out.push(
      new PolygonLayer({
        id: "task-areas",
        data: areas,
        getPolygon: (t) => t.polygon!,
        pickable: true,
        highlightedObjectIndex: selectedIndex(areas, "task", sel),
        ...AREA,
      }),
      new ScatterplotLayer({
        id: "tasks",
        data: state.tasks,
        getPosition: (t) => xy(t.pos),
        radiusUnits: "pixels",
        pickable: true,
        highlightedObjectIndex: selectedIndex(state.tasks, "task", sel),
      }),
    );
  }
  if (on.stations)
    out.push(
      new ScatterplotLayer({
        id: "stations",
        data: state.stations,
        getPosition: (s) => xy(s.pos),
        radiusUnits: "pixels",
        pickable: true,
        highlightedObjectIndex: selectedIndex(state.stations, "station", sel),
      }),
    );
  if (on.uavs)
    out.push(
      new ScatterplotLayer({
        id: "uavs",
        data: state.uavs,
        getPosition: (u) => xy(u.pos),
        radiusUnits: "pixels",
        pickable: true,
        highlightedObjectIndex: selectedIndex(state.uavs, "uav", sel),
      }),
    );
  return out;
}

/** What a picked layer object selects (linked highlighting). */
export function pickedSelection(layerId: string, object: unknown): Selection {
  const id = (object as { id?: string } | null)?.id;
  if (!id) return null;
  const kind: Record<string, EntityKind> = {
    uavs: "uav",
    tasks: "task",
    "task-areas": "task",
    stations: "station",
    fire: "hazard",
    flood: "hazard",
    nfz: "hazard",
  };
  return kind[layerId] ? { kind: kind[layerId], id } : null;
}
