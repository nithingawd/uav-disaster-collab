// Top bar: mode mark, mission clock, data age (stale marked), coordination, sim controls,
// alert count, theme; replay picker (any non-fixture mode), Export MP4 in replay; algorithm
// switch in research mode only (PRD 21.4 item 8).
import { useEffect, useState, type Ref } from "react";
import { api, type RunInfo, type State } from "../api/client";
import { Icon } from "../components/Icon";
import { ageLabel, isStale, setTheme, useConsole } from "../state/store";
import { control } from "./control";
import { ExportMp4 } from "./ExportMp4";
import { clock24, met } from "./format";
import { useNow } from "./useNow";

const LEAVE_LIVE = "Replaying a saved run ends the live session in this console. Continue?";
const MODE_LABEL = { live: "LIVE", replay: "REPLAY", fixture: "FIXTURE" } as const;

/** Connection and data age; stale data is always marked with its age (PRD 21.4 item 6). */
export function ConnectionStatus() {
  const snap = useConsole((s) => s);
  const now = useNow();
  const label = ageLabel(snap, now);
  const stale = isStale(snap, now);
  // live: receipt age; stale: the data's own age and why (store.ageLabel)
  const text =
    snap.conn !== "open" && !snap.state
      ? snap.conn === "connecting"
        ? "Connecting to the simulation"
        : "No connection to the simulation"
      : label === null
        ? `stream ${snap.conn}`
        : stale
          ? label
          : `stream ${snap.conn} · ${label}`;
  return (
    <span className="age" role="status" data-testid="connection" data-stale={stale}>
      {stale && snap.state ? "STALE · " : ""}
      {text}
    </span>
  );
}

/**
 * Saved-runs menu: the run picker, Load and (in replay) Export MP4 in one popover, so the bar
 * fits a 1366 px laptop in every mode.
 */
function ReplayMenu({ state, runs }: { state: State; runs: RunInfo[] }) {
  const [open, setOpen] = useState(false);
  const [runId, setRunId] = useState("");
  const replay = state.mode === "replay";
  if (runs.length === 0 && !replay) return null;
  return (
    <div className="menu" data-testid="replay-menu">
      <button
        type="button"
        className="btn btn-sm"
        aria-expanded={open}
        aria-controls="replay-menu-panel"
        onClick={() => setOpen(!open)}
      >
        <Icon name="film" />
        Saved runs
        <Icon name="chevron" />
      </button>
      {/* hidden, not unmounted: an MP4 export keeps running while the menu is closed */}
      <div className="menu-panel" id="replay-menu-panel" hidden={!open}>
        {runs.length > 0 && (
          <form
            className="group"
            onSubmit={(e) => {
              e.preventDefault();
              // Loading a run replaces the live session: confirm, as for other high-impact actions.
              if (!runId) return;
              if (state.mode === "live" && !window.confirm(LEAVE_LIVE)) return;
              control({ action: "load", run_id: runId });
            }}
          >
            <select
              aria-label="Saved run to replay"
              value={runId}
              onChange={(e) => setRunId(e.target.value)}
            >
              <option value="">Replay a saved run</option>
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.scenario} · {r.algorithm} · seed {r.seed}
                </option>
              ))}
            </select>
            <button type="submit" className="btn btn-sm" disabled={!runId}>
              Load
            </button>
          </form>
        )}
        {replay && <ExportMp4 />}
      </div>
    </div>
  );
}

function ResearchControls({ state }: { state: State }) {
  const [runs, setRuns] = useState<RunInfo[]>([]);
  const [algorithm, setAlgorithm] = useState("");
  useEffect(() => {
    if (state.mode === "fixture") return;
    void api.GET("/runs").then(({ data }) => setRuns(data ?? []));
  }, [state.mode]);
  return (
    <>
      <ReplayMenu state={state} runs={runs} />
      {state.research && (
        <form
          className="group"
          data-testid="algorithm-switch"
          onSubmit={(e) => {
            e.preventDefault();
            if (algorithm) control({ action: "algorithm", algorithm });
          }}
        >
          <input
            aria-label="Algorithm"
            value={algorithm}
            onChange={(e) => setAlgorithm(e.target.value)}
            placeholder={state.algorithm}
            size={14}
          />
          <button type="submit" className="btn btn-sm" disabled={!algorithm}>
            Switch
          </button>
        </form>
      )}
    </>
  );
}

export function TopBar({
  onAlerts,
  transportRef,
  workspace = false,
}: {
  onAlerts: () => void;
  transportRef?: Ref<HTMLButtonElement>;
  workspace?: boolean;
}) {
  const state = useConsole((s) => s.state);
  const theme = useConsole((s) => s.theme);
  const open = state?.alerts.filter((a) => !a.acked).length ?? 0;
  const c = state?.clock;
  const stale = useConsole((s) => isStale(s, Date.now()));
  const coord = state && `${state.coordination_mode} · ${state.algorithm}`;
  return (
    <header className="topbar">
      <h1 className={workspace ? "sr-only" : "product"}>
        <span className="product-mark">
          <Icon name="route" />
        </span>
        <span className="product-name">
          Disaster Response <small>UAV Ops Console</small>
        </span>
      </h1>
      {/* status never scrolls or shrinks: mode, clock, data age, open alerts */}
      <div className="status">
        {state && (
          <span className="mode-mark" data-mode={state.mode}>
            {MODE_LABEL[state.mode]}
            {workspace && !c?.playing && c?.status === "paused" ? " · PAUSED" : ""}
          </span>
        )}
        {c && (
          <span className="clock">
            <span className="met">{met(c.t)}</span>
            <span className="muted">{clock24(state.updated_wall_s)}</span>
          </span>
        )}
        <ConnectionStatus />
        <button
          type="button"
          className="btn btn-sm alert-count"
          data-open={open > 0}
          onClick={onAlerts}
        >
          <Icon name={open ? "danger" : "ok"} />
          {open} {open === 1 ? "alert" : "alerts"}
        </button>
      </div>
      <span className="spacer" />
      {coord && (
        <span className="muted coord" title={coord}>
          {coord}
        </span>
      )}
      {state && (
        <div className="group" data-testid="controls">
          <button
            type="button"
            className="btn btn-sm transport"
            ref={transportRef}
            disabled={workspace && (stale || c?.status === "ended")}
            data-playing={c?.playing}
            onClick={() => control({ action: c?.playing ? "pause" : "play" })}
          >
            <Icon name={c?.playing ? "pause" : "play"} />
            {c?.playing ? "Pause" : "Play"}
          </button>
          <label className="group muted">
            Speed
            <input
              className="speed"
              type="number"
              min={0.1}
              max={200}
              step={0.5}
              disabled={workspace && stale}
              defaultValue={c?.speed}
              key={c?.speed}
              aria-label="Simulation speed"
              onBlur={(e) => control({ action: "speed", speed: Number(e.target.value) })}
            />
          </label>
          {!workspace && (state.research || state.mode !== "fixture") && (
            <ResearchControls state={state} />
          )}
          {workspace && state.mode === "replay" && <ExportMp4 />}
        </div>
      )}
      <button
        type="button"
        className="btn btn-sm"
        aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
        onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
      >
        <Icon name={theme === "dark" ? "sun" : "moon"} />
      </button>
    </header>
  );
}
