// The map: deck.gl in local metres (x east, y north). UNSTYLED placeholder (PRD 8A.3).
import { OrthographicView } from "@deck.gl/core";
import DeckGL from "@deck.gl/react";
import { useMemo } from "react";
import { MAP_BOX } from "../design/placeholder";
import { placeTask, select, useConsole } from "../state/store";
import { buildLayers, pickedSelection } from "./layers";

const VIEW = new OrthographicView({ id: "map", flipY: false });

export function MapView() {
  const state = useConsole((s) => s.state);
  const world = useConsole((s) => s.world);
  const on = useConsole((s) => s.layers);
  const sel = useConsole((s) => s.selection);
  const armed = useConsole((s) => s.addTaskArmed);
  const layers = useMemo(() => buildLayers(state, world, on, sel), [state, world, on, sel]);
  const [sx, sy] = world?.size_m ?? [10000, 10000];
  const initialViewState = {
    target: [sx / 2, sy / 2, 0] as [number, number, number],
    zoom: Math.log2(800 / Math.max(sx, sy)),
  };
  return (
    <div data-testid="map" aria-label="Map" role="application" style={MAP_BOX}>
      <DeckGL
        views={VIEW}
        initialViewState={initialViewState}
        controller
        layers={layers}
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
  );
}
