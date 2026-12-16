// The survey grid and terrain sit below hazards, flown tracks and the selected course.
import type { Layer } from "@deck.gl/core";
import {
  CollisionFilterExtension,
  FillStyleExtension,
  PathStyleExtension,
} from "@deck.gl/extensions";
import { IconLayer, PathLayer, PolygonLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import type { Plan, State, Task, Uav, WorldStatic } from "../api/client";
import { MAP_GEO, ink, mapSizes, type InkName, type ThemeName } from "../design/theme";
import type { EntityKind, LayerId, Selection } from "../state/store";
import { classShape, getAtlas, type PatternName } from "../design/atlas";
import { courseControls } from "./course";

type XY = [number, number];
const xy = (p: { x: number; y: number }): XY => [p.x, p.y];
const FONT = "Barlow Semi Condensed, sans-serif";
export const OPEN = new Set(["PENDING", "ASSIGNED", "IN_PROGRESS"]);
const DASH = new PathStyleExtension({ dash: true });
const PATTERN = new FillStyleExtension({ pattern: true });
const COLLIDE = new CollisionFilterExtension();
/** Label collision priority: critical task > failed UAV > selected > the rest. */
const PRIORITY = { critical: 1000, failed: 800, selected: 600, risk: 400, other: 0 } as const;

// Derived arrays memoised on their source (world, or a stream collection that keeps its
// identity while unchanged), so static layers keep one data ref and deck.gl does not
// re-tessellate ~5,600 buildings on every 5 Hz tick.
const derived = new WeakMap<object, Map<string, unknown>>();
function once<T>(src: object, key: string, make: () => T): T {
  let m = derived.get(src);
  if (!m) derived.set(src, (m = new Map()));
  if (!m.has(key)) m.set(key, make());
  return m.get(key) as T;
}
const openTasks = (tasks: Task[]) =>
  once(tasks, "open", () => tasks.filter((t) => OPEN.has(t.status)));

export function gridSpacing([width, height]: WorldStatic["size_m"]): number {
  const base = MAP_GEO["grid-m"];
  return base * Math.max(1, Math.ceil(Math.max(width, height) / (base * 20)));
}

/** Margin over the reserve is negative: the UAV is below its reserve. */
export function belowReserve(u: Uav): boolean {
  return u.alive && u.soc_wh < u.reserve_wh;
}

export function reservePct(u: Uav): number {
  return u.capacity_wh > 0 ? Math.round((100 * u.reserve_wh) / u.capacity_wh) : 0;
}

/**
 * Course legs: the route when it reaches the last control (within 5 m), else straight legs
 * through the controls (fixtures, or a route that stops short of the plan).
 */
export function courseLegs(pos: XY, route: XY[], controls: XY[]): XY[] {
  const end = route[route.length - 1];
  const last = controls[controls.length - 1];
  const reaches = !last || (!!end && Math.hypot(end[0] - last[0], end[1] - last[1]) < 5);
  return reaches ? [pos, ...route] : [pos, ...controls];
}

/** Reserve at risk (the backend rule): margin under 10 % of capacity, or plan ends below reserve. */
export function reserveRisk(u: Uav): boolean {
  return (
    u.alive &&
    (u.soc_wh - u.reserve_wh < 0.1 * u.capacity_wh || (u.soc_end_wh ?? Infinity) < u.reserve_wh)
  );
}

export function socPct(u: Uav): number {
  return u.capacity_wh > 0 ? Math.round((100 * u.soc_wh) / u.capacity_wh) : 0;
}

/** Unassigned open critical task (priority 5): an alert-level condition. */
export function criticalUnassigned(t: Task): boolean {
  return t.priority >= 5 && OPEN.has(t.status) && !t.assigned_uav;
}

function selectedIndex(items: { id: string }[], kind: EntityKind, sel: Selection): number {
  return sel?.kind === kind ? items.findIndex((e) => e.id === sel.id) : -1;
}

export interface LayerInput {
  state: State | null;
  world: WorldStatic | null;
  on: Record<LayerId, boolean>;
  sel: Selection;
  theme: ThemeName;
  plan: Plan | null;
  /** Data is stale: positions are drawn faded (PRD 21.4 item 6). */
  stale: boolean;
  /** Wall display scale (useWall): 0 = laptop map sizes. */
  wall?: number;
}

export function buildLayers(input: LayerInput): Layer[] {
  const { state, world, on, sel, theme, plan, stale, wall = 0 } = input;
  const MAP = mapSizes(wall);
  const c = (k: InkName, a = 1) => ink(theme, k, a);
  const atlas = getAtlas();
  const pattern = (name: PatternName) =>
    atlas
      ? {
          extensions: [PATTERN],
          fillPatternAtlas: atlas.canvas,
          fillPatternMapping: atlas.patterns,
          fillPatternMask: true,
          getFillPattern: () => name,
          // the pattern repeats in metres; scale so a screen reads at the overview zoom
          getFillPatternScale: MAP["pattern-scale"],
          getFillPatternOffset: [0, 0] as XY,
        }
      : {};
  // Every map label (tasks, stations, UAVs) goes into one TextLayer at the end, so the
  // collision filter sees one index space (it matches picking colours, which repeat across
  // layers) and hides lower-priority labels under higher ones.
  const lbl: Label[] = [];
  const area = { lineWidthUnits: "pixels" as const, getLineWidth: MAP["edge-px"], stroked: true };
  const out: Layer[] = [];

  if (world) {
    const [width, height] = world.size_m;
    const frame = once(world, "survey-frame", () => [
      [
        [0, 0],
        [width, 0],
        [width, height],
        [0, height],
      ] as XY[],
    ]);
    const grid = once(world, "survey-grid", () => {
      const step = gridSpacing(world.size_m);
      const lines: XY[][] = [];
      for (let x = step; x < width; x += step)
        lines.push([
          [x, 0],
          [x, height],
        ]);
      for (let y = step; y < height; y += step)
        lines.push([
          [0, y],
          [width, y],
        ]);
      return lines;
    });
    out.push(
      new PolygonLayer({
        id: "survey-frame",
        data: frame,
        getPolygon: (d) => d,
        getFillColor: c("map-ground"),
        getLineColor: c("map-grid"),
        ...area,
        updateTriggers: { getFillColor: theme, getLineColor: theme },
      }),
      new PathLayer({
        id: "survey-grid",
        data: grid,
        getPath: (d) => d,
        getColor: c("map-grid", 0.62),
        widthUnits: "pixels",
        getWidth: MAP["edge-px"],
        updateTriggers: { getColor: theme },
      }),
    );
    const intact = once(world, "intact", () => world.buildings.filter((b) => !b.collapsed));
    const collapsed = once(world, "collapsed", () => world.buildings.filter((b) => b.collapsed));
    if (on.buildings)
      out.push(
        new PolygonLayer({
          id: "buildings",
          data: intact,
          getPolygon: (b) => b.polygon,
          getFillColor: c("building"),
          getLineColor: c("building-edge"),
          ...area,
          stroked: false,
          updateTriggers: { getFillColor: theme, getLineColor: theme },
        }),
      );
    if (on.collapsed)
      out.push(
        new PolygonLayer({
          id: "collapsed",
          data: collapsed,
          getPolygon: (b) => b.polygon,
          getFillColor: c("collapsed"),
          getLineColor: c("collapsed"),
          ...area,
          ...pattern("stipple"),
          updateTriggers: { getFillColor: theme, getLineColor: theme },
        }),
      );
  }
  if (!state) return out;

  // hazards: one ink + one screen each (colour never alone)
  const hazard = (kind: "fire" | "flood" | "nfz", screen: PatternName, inkName: InkName) => {
    const data = once(state.hazards, kind, () =>
      state.hazards.filter((h) => h.kind === kind && h.active),
    );
    return new PolygonLayer({
      id: kind,
      data,
      getPolygon: (h) => h.polygon,
      getFillColor: c(inkName, 0.85),
      getLineColor: c(inkName),
      ...area,
      getLineWidth: MAP["hazard-edge-px"],
      pickable: true,
      highlightedObjectIndex: selectedIndex(data, "hazard", sel),
      highlightColor: c("ink", 0.25),
      ...pattern(screen),
      ...(kind === "nfz"
        ? { extensions: [...(atlas ? [PATTERN] : []), DASH], getDashArray: MAP.dash as XY }
        : {}),
      updateTriggers: { getFillColor: theme, getLineColor: theme },
    });
  };
  if (on.flood) out.push(hazard("flood", "marsh", "flood"));
  if (on.fire) out.push(hazard("fire", "stipple", "fire"));
  if (on.nfz) {
    out.push(hazard("nfz", "cross", "nfz"));
    out.push(
      new TextLayer({
        id: "nfz-labels",
        data: once(state.hazards, "nfz-labels", () =>
          state.hazards.filter((h) => h.kind === "nfz" && h.active && h.polygon.length),
        ),
        getPosition: (h) => h.polygon[0] as XY,
        getText: (h) => `NFZ ${h.id}`,
        getColor: c("nfz"),
        getSize: MAP["label-px"],
        fontFamily: FONT,
        fontWeight: 600,
        getTextAnchor: "start",
        getAlignmentBaseline: "top",
        getPixelOffset: MAP["nfz-label-offset"] as XY,
        updateTriggers: { getColor: theme },
      }),
    );
  }
  if (on.wind && world) {
    const a = MAP_GEO["wind-anchor"];
    const k = MAP_GEO["wind-m-per-mps"];
    const o: XY = [world.size_m[0] * a, world.size_m[1] * a];
    const [wx, wy] = state.wind_mps;
    out.push(
      new PathLayer({
        id: "wind",
        data: [[o, [o[0] + wx * k, o[1] + wy * k]]],
        getPath: (d) => d as XY[],
        getColor: c("ink-2"),
        widthUnits: "pixels",
        getWidth: MAP["wind-px"],
        updateTriggers: { getColor: theme },
      }),
    );
  }
  if (on.comm) {
    const pos = new Map(state.uavs.map((u) => [u.id, xy(u.pos)]));
    out.push(
      new PathLayer({
        id: "comm",
        data: state.comm_links.filter(([a, b]) => pos.has(a) && pos.has(b)),
        getPath: ([a, b]) => [pos.get(a)!, pos.get(b)!],
        getColor: c("comm", 0.8),
        widthUnits: "pixels",
        getWidth: MAP["plan-px"],
        updateTriggers: { getColor: theme },
      }),
    );
  }

  const selectedAircraft =
    sel?.kind === "uav"
      ? sel.id
      : sel?.kind === "task"
        ? state.tasks.find((t) => t.id === sel.id)?.assigned_uav
        : null;
  const selUav = state.uavs.find((u) => u.id === selectedAircraft);
  // flown tracks: solid; other plans: thin dashed (planned vs flown by line form)
  if (on.tracks)
    out.push(
      new PathLayer({
        id: "tracks",
        data: state.uavs.filter((u) => u.track.length > 1),
        getPath: (u) => u.track.map(xy),
        getColor: (u) => c("track", selUav && u.id !== selUav.id ? 0.26 : 0.95),
        widthUnits: "pixels",
        getWidth: (u) => (u.id === selUav?.id ? MAP["course-px"] : MAP["track-px"]),
        updateTriggers: { getColor: [theme, selUav?.id], getWidth: [selUav?.id, wall] },
      }),
    );
  if (on.routes)
    out.push(
      new PathLayer({
        id: "routes",
        data: state.uavs.filter((u) => u.route.length > 0 && u.id !== selUav?.id),
        getPath: (u) => [xy(u.pos), ...u.route.map(xy)],
        getColor: c("plan-other", selUav ? 0.45 : 0.9),
        widthUnits: "pixels",
        getWidth: MAP["plan-px"],
        extensions: [DASH],
        getDashArray: MAP.dash as XY,
        updateTriggers: { getColor: [theme, selUav?.id] },
      }),
    );

  if (on.tasks) {
    const open = openTasks(state.tasks);
    const tInk = (t: Task): InkName =>
      criticalUnassigned(t) ? "danger" : t.deadline_risk !== "none" ? "caution" : "ink-3";
    out.push(
      new PolygonLayer({
        id: "task-areas",
        data: once(state.tasks, "areas", () => open.filter((t) => t.polygon)),
        getPolygon: (t) => t.polygon!,
        filled: false,
        getLineColor: (t) => c(tInk(t), 0.7),
        ...area,
        extensions: [DASH],
        getDashArray: MAP.dot as XY,
        pickable: true,
        updateTriggers: { getLineColor: theme },
      }),
      new ScatterplotLayer({
        id: "tasks",
        data: open,
        getPosition: (t) => xy(t.pos),
        radiusUnits: "pixels",
        getRadius: (t) =>
          criticalUnassigned(t) ? MAP["task-px"] + MAP["task-critical-extra-px"] : MAP["task-px"],
        filled: true,
        stroked: true,
        getFillColor: c("map-ground"),
        getLineColor: (t) => c(tInk(t)),
        lineWidthUnits: "pixels",
        getLineWidth: (t) =>
          criticalUnassigned(t) ? MAP["task-critical-edge-px"] : MAP["task-edge-px"],
        pickable: true,
        highlightedObjectIndex: selectedIndex(open, "task", sel),
        highlightColor: c("ink", 0.4),
        updateTriggers: {
          getLineColor: theme,
          getFillColor: theme,
          getRadius: wall,
          getLineWidth: wall,
        },
      }),
    );
    for (const t of open) {
      const crit = criticalUnassigned(t);
      if (crit || (sel?.kind === "task" && sel.id === t.id))
        lbl.push({
          pos: xy(t.pos),
          text: crit ? `${t.id} UNASSIGNED` : t.id,
          color: c(crit ? "danger" : "ink"),
          offset: MAP["task-label-offset"] as XY,
          priority: crit ? PRIORITY.critical : PRIORITY.selected,
        });
    }
  }

  if (on.stations) {
    const sInk = (s: State["stations"][number]): InkName => (s.online ? "station" : "danger");
    out.push(
      new IconLayer({
        id: "stations",
        data: state.stations,
        getPosition: (s) => xy(s.pos),
        iconAtlas: atlas?.canvas as unknown as string, // deck.gl accepts a canvas; its typings omit it
        iconMapping: atlas?.shapes,
        getIcon: () => "square-ring",
        sizeUnits: "pixels",
        getSize: MAP["station-px"] * MAP_GEO["station-icon-ratio"],
        getColor: (s) => c(sInk(s)),
        pickable: true,
        highlightedObjectIndex: selectedIndex(state.stations, "station", sel),
        highlightColor: c("ink", 0.4),
        updateTriggers: { getColor: theme },
      }),
    );
    for (const s of state.stations)
      lbl.push({
        pos: xy(s.pos),
        text: s.online ? `${s.id} ${s.occupancy}/${s.slots} q${s.queue.length}` : `${s.id} OFFLINE`,
        color: c(s.online ? "ink-2" : "danger"),
        offset: MAP["station-label-offset"] as XY,
        priority: s.online ? PRIORITY.other : PRIORITY.failed,
      });
  }

  // the course: the selected UAV's remaining plan (signature)
  if (selUav && on.routes) {
    const controls = courseControls(state, plan, selUav.id);
    const legs = courseLegs(
      xy(selUav.pos),
      selUav.route.map(xy),
      controls.map((k) => k.pos),
    );
    out.push(
      new PathLayer({
        id: "course",
        data: [legs],
        getPath: (d) => d as XY[],
        getColor: c("course"),
        widthUnits: "pixels",
        getWidth: MAP["course-px"],
        extensions: [DASH],
        getDashArray: MAP.dash as XY,
        updateTriggers: { getColor: theme },
      }),
      new ScatterplotLayer({
        id: "course-controls",
        data: [
          ...controls.map((k) => ({ ...k, r: MAP["control-px"] })),
          ...controls
            .filter((k) => k.kind === "charge")
            .map((k) => ({ ...k, r: MAP["control-px"] + MAP["charge-ring-extra-px"] })),
        ],
        getPosition: (k) => k.pos,
        radiusUnits: "pixels",
        getRadius: (k) => k.r,
        filled: false,
        stroked: true,
        lineWidthUnits: "pixels",
        getLineWidth: MAP["control-edge-px"],
        getLineColor: c("course"),
        updateTriggers: { getLineColor: theme },
      }),
      new TextLayer({
        id: "course-numbers",
        data: controls,
        getPosition: (k) => k.pos,
        getText: (k) => String(k.n),
        getColor: c("course"),
        getSize: MAP["control-label-px"],
        fontFamily: FONT,
        fontWeight: 700,
        getTextAnchor: "start",
        getPixelOffset: [MAP["control-px"] + MAP["control-label-gap-px"], -MAP["control-px"]],
        updateTriggers: { getColor: theme },
      }),
    );
  }

  // "At risk" is a broken ring around the marker (deadline at risk, reserve at risk), so the
  // state never rests on colour alone (PRD 21.4 item 3).
  const atRisk: { id: string; pos: XY; ink: InkName }[] = [];
  if (on.tasks)
    for (const t of openTasks(state.tasks))
      if (t.deadline_risk !== "none") atRisk.push({ id: t.id, pos: xy(t.pos), ink: "caution" });
  if (on.uavs)
    for (const u of state.uavs)
      if (reserveRisk(u) && u.id !== selUav?.id)
        atRisk.push({ id: u.id, pos: xy(u.pos), ink: belowReserve(u) ? "danger" : "caution" });
  if (atRisk.length)
    out.push(
      new IconLayer({
        id: "risk-rings",
        data: atRisk,
        getPosition: (r) => r.pos,
        iconAtlas: atlas?.canvas as unknown as string, // deck.gl accepts a canvas; its typings omit it
        iconMapping: atlas?.shapes,
        getIcon: () => "ring-dashed",
        sizeUnits: "pixels",
        getSize: MAP["risk-ring-px"],
        getColor: (r) => c(r.ink),
        updateTriggers: { getColor: theme },
      }),
    );

  if (on.uavs) {
    const uInk = (u: Uav): InkName =>
      !u.alive
        ? "danger"
        : u.id === selUav?.id
          ? "course"
          : reserveRisk(u)
            ? "caution"
            : u.grounded
              ? "ink-3"
              : "uav";
    const a = stale ? 0.35 : 1;
    out.push(
      new IconLayer({
        id: "uavs",
        data: state.uavs,
        getPosition: (u) => xy(u.pos),
        iconAtlas: atlas?.canvas as unknown as string, // deck.gl accepts a canvas; its typings omit it
        iconMapping: atlas?.shapes,
        getIcon: (u) => classShape(u.uav_class),
        sizeUnits: "pixels",
        getSize: (u) => 2 * (u.id === selUav?.id ? MAP["uav-selected-px"] : MAP["uav-px"]),
        getColor: (u) => c(uInk(u), a),
        pickable: true,
        highlightedObjectIndex: selectedIndex(state.uavs, "uav", sel),
        highlightColor: c("course", 0.5),
        updateTriggers: { getColor: [theme, selUav?.id, stale], getSize: [selUav?.id, wall] },
      }),
    );
    // SoC as a number beside every marker (PRD 21.4 item 4), ids where it matters; grounded
    // reads GND; selected and reserve-risk UAVs carry their reserve as text, so neither
    // rests on colour alone (PRD 21.4 items 3-4)
    for (const u of state.uavs) {
      const sel1 = u.id === selUav?.id;
      const risk = reserveRisk(u);
      lbl.push({
        pos: xy(u.pos),
        text: !u.alive
          ? `${u.id} FAILED`
          : (sel1 || risk ? `${u.id} ${socPct(u)}% · res ${reservePct(u)}%` : `${socPct(u)}%`) +
            (u.grounded ? " GND" : ""),
        color: c(uInk(u) === "uav" ? "ink-2" : uInk(u), a),
        offset: MAP["uav-label-offset"] as XY,
        priority: !u.alive
          ? PRIORITY.failed
          : sel1
            ? PRIORITY.selected
            : risk
              ? PRIORITY.risk
              : PRIORITY.other,
      });
    }
  }

  if (lbl.length) {
    // The collision test samples the collision map at each label's anchor, but labels sit
    // at a pixel offset beside their marker. In the test pass only, the label background is
    // padded back over the anchor (padding is a uniform; offsets are attributes).
    const ox = Math.max(...lbl.map((l) => Math.abs(l.offset[0])));
    const oy = Math.max(...lbl.map((l) => Math.abs(l.offset[1])));
    const i = MAP["label-collision-inset-px"];
    out.push(
      new TextLayer({
        id: "labels",
        data: lbl,
        getPosition: (l) => l.pos,
        getText: (l) => l.text,
        characterSet: "auto",
        getColor: (l) => l.color,
        getSize: MAP["label-px"],
        fontFamily: FONT,
        fontWeight: 600,
        getTextAnchor: "start",
        getPixelOffset: (l) => l.offset,
        background: true,
        getBackgroundColor: c("map-ground", 0.85),
        extensions: [COLLIDE],
        collisionTestProps: { padding: [ox + i, oy + i, i, oy + i] },
        getCollisionPriority: (l: Label) => l.priority,
        updateTriggers: { getBackgroundColor: theme },
      }),
    );
  }
  return out;
}

interface Label {
  pos: XY;
  text: string;
  color: ReturnType<typeof ink>;
  offset: XY;
  priority: number;
}

/** What a picked layer object selects (linked highlighting). */
export function pickedSelection(layerId: string, object: unknown): Selection {
  const id = (object as { id?: string } | null)?.id;
  if (!id) return null;
  const kind: Record<string, EntityKind> = {
    uavs: "uav",
    "uav-labels": "uav",
    tasks: "task",
    "task-areas": "task",
    stations: "station",
    fire: "hazard",
    flood: "hazard",
    nfz: "hazard",
  };
  return kind[layerId] ? { kind: kind[layerId], id } : null;
}
