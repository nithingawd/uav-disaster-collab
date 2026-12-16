import { useEffect, useRef, useState } from "react";
import type { State } from "./api/client";
import { Icon } from "./components/Icon";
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
import { control } from "./views/control";
import { met } from "./views/format";
import { OperationsSheet, useDeviceClass } from "./views/tablet";
import { useWall } from "./views/useWall";
import { CoverageSummary, WallFleetStrip } from "./views/wall";
import {
  ActionsStrip,
  AddTaskForm,
  AlertAnnouncer,
  AlertsPanel,
  CourseCard,
  FlightActivity,
  TabbedViews,
  TaskInspector,
} from "./views/side";

/** `?fixture=<name>` streams a canned design state (PRD 8A.6). */
function fixtureFromUrl(): string | null {
  return new URLSearchParams(window.location.search).get("fixture");
}

/** Poll `GET /plan` while a UAV is selected (course card and course on the map). */
function usePlanPolling(): void {
  const selUav = useConsole((s) => {
    if (s.selection?.kind === "uav") return s.selection.id;
    if (s.selection?.kind === "task")
      return s.state?.tasks.find((t) => t.id === s.selection?.id)?.assigned_uav;
    return null;
  });
  useEffect(() => {
    if (!selUav) return;
    void refreshPlan();
    const id = setInterval(() => void refreshPlan(), 2000);
    return () => clearInterval(id);
  }, [selUav]);
}

function MissionBriefing({ state, onRun }: { state: State | null; onRun: () => void }) {
  const connected = useConsole((s) => s.conn === "open");
  return (
    <section className="mission-brief" aria-labelledby="mission-brief-title">
      <h2 id="mission-brief-title">Run a rescue mission</h2>
      <p>
        Coordinate a simulated drone fleet through a disaster response. Follow flights on the map,
        watch battery reserves, and see how the plan adapts.
      </p>
      {state ? (
        <>
          <p className="brief-scenario">{state.scenario.replaceAll("_", " ")}</p>
          <dl className="brief-details">
            <div>
              <dt>UAVs</dt>
              <dd>{state.uavs.length}</dd>
            </div>
            <div>
              <dt>Charging stations</dt>
              <dd>{state.stations.length}</dd>
            </div>
            <div>
              <dt>Mission duration</dt>
              <dd>{met(state.clock.duration_s).slice(2)}</dd>
            </div>
          </dl>
        </>
      ) : (
        <p className="brief-connection">
          Waiting for the simulator. Start the API with <code>uavsim dashboard</code>.
        </p>
      )}
      <button
        type="button"
        className="btn brief-run"
        disabled={!state || !connected}
        onClick={onRun}
      >
        <Icon name="play" />
        Run simulation
      </button>
    </section>
  );
}

export function App({
  autoConnect = true,
  workspace = false,
  visible = true,
}: {
  autoConnect?: boolean;
  workspace?: boolean;
  visible?: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const state = useConsole((s) => s.state);
  const theme = useConsole((s) => s.theme);
  const device = useConsole((s) => s.device);
  const tab = useConsole((s) => s.tab);
  const selection = useConsole((s) => s.selection);
  const editingTask = useConsole((s) => s.addTaskArmed || s.draftPos.some(Boolean));
  const alertsRef = useRef<HTMLElement>(null);
  const transportRef = useRef<HTMLButtonElement>(null);
  // Wall display: alerts and coverage move to a band across the top, the fleet to a strip.
  const wall = useWall() > 0;
  const briefing =
    !wall &&
    (!state ||
      (state.mode === "live" &&
        state.clock.t === 0 &&
        !state.clock.playing &&
        tab === "fleet" &&
        !selection &&
        !editingTask));
  const run = () => {
    transportRef.current?.focus();
    control({ action: "play" });
  };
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
    if (!visible) return;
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
  }, [visible]);
  if (device === "tablet")
    return (
      <main className="console" data-testid="console-root">
        <TopBar workspace={workspace} onAlerts={() => alertsRef.current?.focus()} />
        <AlertAnnouncer />
        {state ? (
          <AlertsPanel state={state} ref={alertsRef} history={workspace} />
        ) : (
          <div className="alerts" />
        )}
        <ActionsStrip />
        <MapView />
        {/* selected UAV's course or the new-task form: a drawer beside the map (landscape)
            or a sheet over the tabs (portrait); empty when neither is open */}
        <aside className="ctx" aria-label="Selection">
          {state && <AddTaskForm stations={state.stations.map((s) => s.id)} />}
          {state && workspace && <TaskInspector state={state} />}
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
    <main
      className="console"
      data-testid="console-root"
      data-wall={wall}
      data-inspector-expanded={expanded}
    >
      <TopBar
        workspace={workspace}
        onAlerts={() => alertsRef.current?.focus()}
        transportRef={transportRef}
      />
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
            {!wall && <AlertsPanel state={state} ref={alertsRef} history={workspace} />}
            <ActionsStrip />
            {!wall && state.mode === "live" && (state.clock.playing || state.clock.t > 0) && (
              <FlightActivity uavs={state.uavs} />
            )}
            <AddTaskForm stations={state.stations.map((s) => s.id)} />
            {workspace && <TaskInspector state={state} />}
            <CourseCard state={state} />
            {briefing && <MissionBriefing state={state} onRun={run} />}
            {workspace && !wall && (
              <button
                type="button"
                className="btn inspector-toggle"
                aria-expanded={expanded}
                onClick={() => setExpanded(!expanded)}
              >
                {expanded ? "Narrow inspector" : "Expand inspector"}
              </button>
            )}
            <TabbedViews state={state} />
          </>
        ) : (
          <MissionBriefing state={null} onRun={run} />
        )}
      </aside>
      {wall && state && <WallFleetStrip uavs={state.uavs} />}
      {state && <TimeStrip state={state} />}
    </main>
  );
}
