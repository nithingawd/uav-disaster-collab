// The map: deck.gl in local metres (x east, y north), drawn in the ink language. The map owns
// the field; only its own tools, the legend and the stale banner sit on it.
import { OrthographicView } from "@deck.gl/core";
import DeckGL, { type DeckGLRef } from "@deck.gl/react";
import { useMemo, useRef, useState } from "react";
import { Icon } from "../components/Icon";
import { MAP_GEO } from "../design/theme";
import {
  armAddTask,
  dataAgeMs,
  isStale,
  LAYERS,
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

function LayersMenu({ legend }: { legend: boolean }) {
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
          {/* tablet: the legend lives here, so it never covers the map */}
          {legend && <Legend />}
        </fieldset>
      )}
    </div>
  );
}

// Legend glyphs: geometry in the 28x10 viewBox; strokes and dashes come from console.css.
function Legend() {
  return (
    <div className="legend" aria-label="Map legend">
      <span>
        <svg viewBox="0 0 28 10" aria-hidden>
          <line className="lg-flown" x1="0" y1="5" x2="28" y2="5" />
        </svg>
        Flown
      </span>
      <span>
        <svg viewBox="0 0 28 10" aria-hidden>
          <line className="lg-planned" x1="0" y1="5" x2="28" y2="5" />
        </svg>
        Planned
      </span>
      <span>
        <svg viewBox="0 0 28 10" aria-hidden>
          <line className="lg-course" x1="0" y1="5" x2="20" y2="5" />
          <circle className="lg-control" cx="23" cy="5" r="4" />
        </svg>
        Selected course
      </span>
      <span>
        <svg viewBox="0 0 28 10" aria-hidden>
          <circle className="lg-risk" cx="14" cy="5" r="4" />
        </svg>
        At risk
      </span>
    </div>
  );
}

/** Data is stale (PRD 21.4 item 6), re-checked every second. */
function useStale(): boolean {
  const now = useNow(1000);
  return useConsole((s) => !!s.state && isStale(s, now));
}

function StaleBanner() {
  const stale = useStale();
  // the data's own age, as in the top bar (store.dataAgeMs), not the receipt time
  const snap = useConsole((s) => s);
  const now = useNow(1000);
  if (!stale) return null;
  const age = dataAgeMs(snap, now);
  return (
    <div className="stale-banner" role="status">
      <Icon name="danger" />
      Positions not live
      {age !== null ? ` · last data ${Math.round(age / 1000)} s ago` : ""}
    </div>
  );
}

export function MapView() {
  // Narrow subscriptions: the map re-renders for what it draws, not for every store change.
  const state = useConsole((s) => s.state);
  const world = useConsole((s) => s.world);
  const on = useConsole((s) => s.layers);
  const sel = useConsole((s) => s.selection);
  const theme = useConsole((s) => s.theme);
  const plan = useConsole((s) => s.plan);
  const armed = useConsole((s) => s.addTaskArmed);
  const tablet = useConsole((s) => s.device === "tablet");
  const stale = useStale();
  const wall = useWall();
  const deck = useRef<DeckGLRef>(null);
  const down = useRef<[number, number]>([0, 0]);
  const layers = useMemo(
    () => buildLayers({ state, world, on, sel, theme, plan, stale, wall }),
    [state, world, on, sel, theme, plan, stale, wall],
  );
  const [sx, sy] = world?.size_m ?? [10000, 10000];
  // On the wall the world fills the map area (the map is the dominant element there).
  const [fit, setFit] = useState(0);
  // +/- buttons (brief §6): a new initial view at the current centre, one zoom step away
  const [zoomed, setZoomed] = useState<{ target: [number, number, number]; zoom: number }>();
  const initialViewState = zoomed ?? {
    target: [sx / 2, sy / 2, 0] as [number, number, number],
    zoom: Math.log2((wall && fit ? fit : MAP_GEO["fit-px"]) / Math.max(sx, sy)),
  };
  const zoomBy = (dz: number) => {
    const vp = deck.current?.deck?.getViewports()[0];
    if (!vp) return;
    const [x, y] = vp.unproject([vp.width / 2, vp.height / 2]);
    setZoomed({ target: [x!, y!, 0], zoom: vp.zoom + dz });
  };
  return (
    <section
      className="map-area"
      data-testid="map"
      aria-label="Map"
      data-armed={armed}
      ref={(el) => {
        const f = el ? MAP_GEO["wall-fit-share"] * Math.min(el.clientWidth, el.clientHeight) : 0;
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
          {armed ? `${tablet ? "Tap" : "Click"} the map to place the task` : "Add task"}
        </button>
        <LayersMenu legend={tablet} />
      </div>
      <div className="map-zoom" role="group" aria-label="Zoom">
        <button
          type="button"
          className="btn"
          aria-label="Zoom in"
          onClick={() => zoomBy(MAP_GEO["zoom-step"])}
        >
          <Icon name="plus" />
        </button>
        <button
          type="button"
          className="btn"
          aria-label="Zoom out"
          onClick={() => zoomBy(-MAP_GEO["zoom-step"])}
        >
          <Icon name="minus" />
        </button>
      </div>
      <StaleBanner />
      {/* Add-task placement uses the DOM click, not deck.gl's tap recogniser: on touch
          screens the recogniser drops the first tap on the canvas, the DOM click does not. */}
      <div
        className="map-canvas"
        role="application"
        aria-label="Map canvas"
        onPointerDown={(e) => (down.current = [e.clientX, e.clientY])}
        onClick={(e) => {
          const [dx, dy] = down.current;
          if (!armed || Math.hypot(e.clientX - dx, e.clientY - dy) > 6) return; // a pan
          const r = e.currentTarget.getBoundingClientRect();
          const p = deck.current?.deck
            ?.getViewports()[0]
            ?.unproject([e.clientX - r.left, e.clientY - r.top]);
          if (p) placeTask(p[0]!, p[1]!);
        }}
      >
        <DeckGL
          ref={deck}
          views={VIEW}
          initialViewState={initialViewState}
          controller
          layers={layers}
          onAfterRender={notifyRendered}
          getCursor={({ isHovering }) => (armed ? "crosshair" : isHovering ? "pointer" : "grab")}
          onClick={(info) => {
            if (!armed && info.layer) select(pickedSelection(info.layer.id, info.object));
          }}
        />
      </div>
      {!tablet && <Legend />}
    </section>
  );
}
