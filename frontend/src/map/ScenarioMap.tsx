import { PathStyleExtension } from "@deck.gl/extensions";
import { OrthographicView, type OrthographicViewState } from "@deck.gl/core";
import { PathLayer, PolygonLayer, ScatterplotLayer } from "@deck.gl/layers";
import DeckGL, { type DeckGLRef } from "@deck.gl/react";
import { useRef, useState } from "react";
import type { Hazard, WorldStatic } from "../api/client";
import { ink, MAP, MAP_GEO } from "../design/theme";
import { getSnapshot, useConsole } from "../state/store";
import { jobPosition, type Job, type Preview } from "../views/workspaceData";
import { buildLayers } from "./layers";

const dash = new PathStyleExtension({ dash: true });
const view = new OrthographicView({ id: "preview", flipY: false });

export function ScenarioMap({
  world,
  jobs = [],
  stations,
  hazards,
  selected,
  onPick,
  onPlace,
  route,
}: {
  world: WorldStatic;
  jobs?: Job[];
  stations?: Preview["stations"];
  hazards?: Hazard[];
  selected?: string;
  onPick?: (id: string) => void;
  onPlace?: (pos: [number, number]) => void;
  route?: [number, number][];
}) {
  const deck = useRef<DeckGLRef>(null);
  const dragStart = useRef<[number, number]>([0, 0]);
  const theme = useConsole((s) => s.theme);
  const [fit, setFit] = useState(MAP_GEO["fit-px"]);
  const [w, h] = world.size_m;
  const [camera, setCamera] = useState<OrthographicViewState>();
  const layers = buildLayers({
    world,
    state: null,
    on: getSnapshot().layers,
    sel: null,
    theme,
    plan: null,
    stale: false,
  });
  if (hazards?.length)
    layers.push(
      new PolygonLayer<Hazard>({
        id: "preview-hazards",
        data: hazards.filter((hazard) => hazard.active),
        getPolygon: (hazard) => hazard.polygon,
        getFillColor: (hazard) => ink(theme, hazard.kind, 0.24),
        getLineColor: (hazard) => ink(theme, hazard.kind),
        lineWidthMinPixels: 1,
      }),
    );
  if (stations)
    layers.push(
      new ScatterplotLayer({
        id: "preview-stations",
        data: Object.values(stations),
        getPosition: (p) => p,
        getFillColor: ink(theme, "ink"),
        radiusUnits: "pixels",
        getRadius: MAP["station-px"] / 2,
      }),
    );
  layers.push(
    new PolygonLayer<Job>({
      id: "preview-areas",
      data: jobs.filter((job) => job.polygon?.length),
      getPolygon: (job) => job.polygon ?? [],
      getFillColor: ink(theme, "course", 0.13),
      getLineColor: ink(theme, "course"),
      lineWidthMinPixels: 1,
    }),
  );
  layers.push(
    new ScatterplotLayer<Job>({
      id: "preview-jobs",
      data: jobs,
      pickable: !!onPick,
      getPosition: jobPosition,
      radiusUnits: "pixels",
      getRadius: (job) => (job.id === selected ? MAP["uav-selected-px"] : MAP["task-px"]),
      getFillColor: (job) => ink(theme, job.priority === 5 ? "danger" : "course"),
      stroked: true,
      getLineColor: ink(theme, "surface"),
      lineWidthMinPixels: 1,
      updateTriggers: { getRadius: selected },
    }),
  );
  if (route?.length)
    layers.push(
      new PathLayer<[number, number][], { getDashArray: [number, number] }>({
        id: "comparison-route",
        data: [route],
        getPath: (points) => points,
        getColor: ink(theme, "course"),
        widthMinPixels: MAP["course-px"],
        extensions: [dash],
        getDashArray: MAP.dash as [number, number],
      }),
    );
  return (
    <div className="scenario-map" role="region" aria-label="Scenario map">
      <div
        className="map-canvas"
        onPointerDown={(event) => {
          dragStart.current = [event.clientX, event.clientY];
        }}
        onClick={(event) => {
          if (
            !onPlace ||
            Math.hypot(event.clientX - dragStart.current[0], event.clientY - dragStart.current[1]) >
              6
          )
            return;
          const bounds = event.currentTarget.getBoundingClientRect();
          const point = deck.current?.deck
            ?.getViewports()[0]
            ?.unproject([event.clientX - bounds.left, event.clientY - bounds.top]);
          const [x, y] = point ?? [];
          if (x !== undefined && y !== undefined && x >= 0 && x <= w && y >= 0 && y <= h)
            onPlace([Math.round(x), Math.round(y)]);
        }}
      >
        <DeckGL
          ref={deck}
          views={view}
          controller
          layers={layers}
          viewState={camera ?? { target: [w / 2, h / 2, 0], zoom: Math.log2(fit / Math.max(w, h)) }}
          onViewStateChange={({ viewState }) => {
            if ("target" in viewState) setCamera(viewState);
          }}
          onResize={({ width, height }) => {
            if (width && height) setFit(Math.min(width, height) * MAP_GEO["fit-share"]);
          }}
          onClick={(info) => {
            if (!onPlace && info.layer?.id === "preview-jobs" && info.object)
              onPick?.((info.object as Job).id);
          }}
          getCursor={({ isDragging }) => (isDragging ? "grabbing" : onPlace ? "crosshair" : "grab")}
        />
      </div>
      <div className="map-zoom">
        <button type="button" className="btn map-reset" onClick={() => setCamera(undefined)}>
          Reset view
        </button>
      </div>
    </div>
  );
}
