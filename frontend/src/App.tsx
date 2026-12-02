// The ops console shell (docs/design/shape/console.md): top bar, map, side column with the
// pinned alert stack, time strip. Data and behaviour come from the 8A store.
import { useEffect, useRef } from "react";
import { ALERTS_VISIBLE, applyTheme } from "./design/theme";
import { MapView } from "./map/MapView";
import {
  armAddTask,
  connect,
  disconnect,
  initialTheme,
  refreshPlan,
  select,
  setSnapshot,
  useConsole,
} from "./state/store";
import { TimeStrip } from "./views/TimeStrip";
import { TopBar } from "./views/TopBar";
import { OperationsSheet, useDeviceClass } from "./views/tablet";
import { useWall } from "./views/useWall";
import { CoverageSummary, WallFleetStrip } from "./views/wall";
import {
  ActionsStrip,
  AddTaskForm,
  AlertAnnouncer,
  AlertsPanel,
  CourseCard,
  TabbedViews,
} from "./views/side";

/** `?fixture=<name>` streams a canned design state (PRD 8A.6). */
function fixtureFromUrl(): string | null {
  return new URLSearchParams(window.location.search).get("fixture");
}

/** Poll `GET /plan` while a UAV is selected (course card and course on the map). */
function usePlanPolling(): void {
  const selUav = useConsole((s) => (s.selection?.kind === "uav" ? s.selection.id : null));
  useEffect(() => {
    if (!selUav) return;
    void refreshPlan();
    const id = setInterval(() => void refreshPlan(), 2000);
    return () => clearInterval(id);
  }, [selUav]);
}

export function App({ autoConnect = true }: { autoConnect?: boolean }) {
  const state = useConsole((s) => s.state);
  const theme = useConsole((s) => s.theme);
  const device = useConsole((s) => s.device);
  const alertsRef = useRef<HTMLElement>(null);
  // Wall display: alerts and coverage move to a band across the top, the fleet to a strip.
  const wall = useWall() > 0;
  useEffect(() => setSnapshot({ theme: initialTheme() }), []);
  useDeviceClass();
  useEffect(() => applyTheme(theme, document.documentElement, device), [theme, device]);
  useEffect(() => {
    if (!autoConnect) return;
    void connect(fixtureFromUrl());
    return disconnect;
  }, [autoConnect]);
  usePlanPolling();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) return;
      if (e.key === "Escape") {
        armAddTask(false);
        select(null);
      } else if (e.key === "a" && e.altKey) alertsRef.current?.focus();
      else if (e.key === "n" && e.altKey) armAddTask(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  if (device === "tablet")
    return (
      <main className="console" data-testid="console-root">
        <TopBar onAlerts={() => alertsRef.current?.focus()} />
        <AlertAnnouncer />
        {state ? <AlertsPanel state={state} ref={alertsRef} /> : <div className="alerts" />}
        <ActionsStrip />
        <MapView />
        {/* selected UAV's course or the new-task form: a drawer beside the map (landscape)
            or a sheet over the tabs (portrait); empty when neither is open */}
        <aside className="ctx" aria-label="Selection">
          {state && <AddTaskForm stations={state.stations.map((s) => s.id)} />}
          {state && <CourseCard state={state} />}
        </aside>
        <OperationsSheet>
          {state ? (
            <TabbedViews state={state} />
          ) : (
            <div className="empty">
              <h3>Connecting to the simulation</h3>
            </div>
          )}
        </OperationsSheet>
        {state && <TimeStrip state={state} />}
      </main>
    );
  return (
    <main className="console" data-testid="console-root" data-wall={wall}>
      <TopBar onAlerts={() => alertsRef.current?.focus()} />
      <AlertAnnouncer />
      {wall && state && (
        <div className="wall-band" data-testid="wall-band">
          <AlertsPanel state={state} ref={alertsRef} cap={ALERTS_VISIBLE.wall} />
          <CoverageSummary state={state} />
        </div>
      )}
      <MapView />
      <aside className="side" aria-label="Operations">
        {state ? (
          <>
            {!wall && <AlertsPanel state={state} ref={alertsRef} />}
            <ActionsStrip />
            <AddTaskForm stations={state.stations.map((s) => s.id)} />
            <CourseCard state={state} />
            <TabbedViews state={state} />
          </>
        ) : (
          <div className="empty">
            <h3>Connecting to the simulation</h3>
            <p>
              The console shows the fleet as soon as the first state arrives. Start the API with{" "}
              <code>uavsim dashboard</code> if this does not clear.
            </p>
          </div>
        )}
      </aside>
      {wall && state && <WallFleetStrip uavs={state.uavs} />}
      {state && <TimeStrip state={state} />}
    </main>
  );
}
