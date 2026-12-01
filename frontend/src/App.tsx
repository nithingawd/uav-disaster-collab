// Console shell. UNSTYLED placeholder: structure and data binding only. Layout, styling and
// UI copy are decided by Impeccable in 8B (PRD §21, DESIGN.md).
import { useEffect } from "react";
import { MapView } from "./map/MapView";
import { connect, disconnect, useConsole } from "./state/store";
import {
  AddTaskForm,
  AlertsPanel,
  ConnectionStatus,
  Controls,
  EventLog,
  LayerToggles,
  MissionView,
  PendingActions,
  PlanDiff,
} from "./views/panels";
import { EnergyView, FleetView, TaskView } from "./views/tables";

/** `?fixture=<name>` streams a canned design state (PRD 8A.6). */
function fixtureFromUrl(): string | null {
  return new URLSearchParams(window.location.search).get("fixture");
}

export function App({ autoConnect = true }: { autoConnect?: boolean }) {
  const state = useConsole((s) => s.state);
  useEffect(() => {
    if (!autoConnect) return;
    void connect(fixtureFromUrl());
    return disconnect;
  }, [autoConnect]);
  return (
    <main data-testid="console-root">
      <ConnectionStatus />
      {state && <AlertsPanel state={state} />}
      <PendingActions />
      {state && <Controls state={state} />}
      <LayerToggles />
      <MapView />
      {state && (
        <>
          <AddTaskForm stations={state.stations.map((s) => s.id)} />
          <MissionView state={state} />
          <FleetView uavs={state.uavs} />
          <TaskView tasks={state.tasks} />
          <EnergyView stations={state.stations} uavs={state.uavs} />
          <PlanDiff state={state} />
          <EventLog state={state} />
        </>
      )}
    </main>
  );
}
