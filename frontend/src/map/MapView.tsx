// The map: deck.gl in local metres (x east, y north), drawn in the ink language. The map owns
// the field; only its own tools, the legend and the stale banner sit on it.
import { OrthographicView } from "@deck.gl/core";
import DeckGL from "@deck.gl/react";
import { useMemo, useState } from "react";
import { Icon } from "../components/Icon";
import {
  LAYERS,
  armAddTask,
  dataAgeMs,
  isStale,
  placeTask,
  select,
  toggleLayer,
  useConsole,
} from "../state/store";
import { useNow } from "../views/useNow";
import { notifyRendered } from "../replay/export";
import { buildLayers, pickedSelection } from "./layers";
import { useWall } from "../views/useWall";

const VIEW = new OrthographicView({ id: "map", flipY: false });

const LAYER_LABEL: Record<(typeof LAYERS)[number], string> = {
  buildings: "Buildings",
  collapsed: "Collapsed zones",
  fire: "Fire",
  flood: "Flood",
  nfz: "No-fly zones",
  wind: "Wind",
  comm: "Comm links",
  stations: "Stations",
  routes: "Planned routes",
  tracks: "Flown tracks",
  tasks: "Tasks",
  uavs: "UAVs",
};

function LayersMenu() {
  const [open, setOpen] = useState(false);
  const on = useConsole((s) => s.layers);
  return (
    <div className="layers" data-testid="layer-toggles">
      <button type="button" className="btn" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name="layers" />
        Layers
      </button>
      {open && (
        <fieldset className="layers-menu">
          <legend className="sr-only">Map layers</legend>
          {LAYERS.map((l) => (
            <label key={l}>
              <input type="checkbox" checked={on[l]} onChange={() => toggleLayer(l)} />
              {LAYER_LABEL[l]}
            </label>
          ))}
        </fieldset>
      )}
    </div>
  );
}

function Legend() {
  return (
    <div className="legend" aria-label="Map legend">
      <span>
        <svg viewBox="0 0 28 10" aria-hidden>
          <line x1="0" y1="5" x2="28" y2="5" stroke="var(--c-track)" strokeWidth="1.5" />
        </svg>
        Flown
      </span>
      <span>
        <svg viewBox="0 0 28 10" aria-hidden>
          <line
            x1="0"
            y1="5"
            x2="28"
            y2="5"
            stroke="var(--c-plan-other)"
            strokeWidth="1.5"
            strokeDasharray="6 4"
          />
        </svg>
        Planned
      </span>
      <span>
        <svg viewBox="0 0 28 10" aria-hidden>
          <line
            x1="0"
            y1="5"
            x2="20"
            y2="5"
            stroke="var(--c-course)"
            strokeWidth="3"
            strokeDasharray="6 4"
          />
          <circle cx="23" cy="5" r="4" fill="none" stroke="var(--c-course)" strokeWidth="1.5" />
        </svg>
        Selected course
      </span>
    </div>
  );
}

function StaleBanner() {
  const snap = useConsole((s) => s);
  const now = useNow(1000);
  if (!snap.state || !isStale(snap, now)) return null;
  const age = dataAgeMs(snap, now);
  return (
    <div className="stale-banner" role="status">
      <Icon name="danger" />
      Positions not live
      {age !== null ? ` · last update ${Math.round(age / 1000)} s ago` : ""}
    </div>
  );
}

export function MapView() {
  const snap = useConsole((s) => s);
  const now = useNow(1000);
  const stale = !!snap.state && isStale(snap, now);
  const { state, world, layers: on, selection: sel, theme, plan, addTaskArmed: armed } = snap;
  const wall = useWall();
  const layers = useMemo(
    () => buildLayers({ state, world, on, sel, theme, plan, stale, wall }),
    [state, world, on, sel, theme, plan, stale, wall],
  );
  const [sx, sy] = world?.size_m ?? [10000, 10000];
  // On the wall the world fills the map area (the map is the dominant element there).
  const [fit, setFit] = useState(0);
  const initialViewState = {
    target: [sx / 2, sy / 2, 0] as [number, number, number],
    zoom: Math.log2((wall && fit ? fit : 700) / Math.max(sx, sy)),
  };
  return (
    <section
      className="map-area"
      data-testid="map"
      aria-label="Map"
      data-armed={armed}
      ref={(el) => {
        const f = el ? 0.94 * Math.min(el.clientWidth, el.clientHeight) : 0;
        if (wall && Math.abs(f - fit) > 8) setFit(f);
      }}
    >
      <div className="map-tools">
        <button
          type="button"
          className="btn"
          aria-pressed={armed}
          onClick={() => armAddTask(!armed)}
          title="Add a task at a map position"
        >
          <Icon name="plus" />
          {armed ? "Click the map to place the task" : "Add task"}
        </button>
        <LayersMenu />
      </div>
      <StaleBanner />
      <div className="map-canvas" role="application" aria-label="Map canvas">
        <DeckGL
          views={VIEW}
          initialViewState={initialViewState}
          controller
          layers={layers}
          onAfterRender={notifyRendered}
          getCursor={({ isHovering }) => (armed ? "crosshair" : isHovering ? "pointer" : "grab")}
          onClick={(info) => {
            const [x, y] = info.coordinate ?? [];
            if (armed && x !== undefined && y !== undefined) {
              placeTask(x, y);
              return;
            }
            if (info.layer) select(pickedSelection(info.layer.id, info.object));
          }}
        />
      </div>
      <Legend />
    </section>
  );
}
