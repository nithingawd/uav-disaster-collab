// Top bar: mode mark, mission clock, data age (stale marked), coordination, sim controls,
// alert count, theme; replay picker (any non-fixture mode), Export MP4 in replay; algorithm
// switch in research mode only (PRD 21.4 item 8).
import { useEffect, useState } from "react";
import { api, type RunInfo, type State } from "../api/client";
import { Icon } from "../components/Icon";
import { dataAgeMs, isStale, setTheme, useConsole } from "../state/store";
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
  const age = dataAgeMs(snap, now);
  const stale = isStale(snap, now);
  const text =
    snap.conn !== "open" && !snap.state
      ? snap.conn === "connecting"
        ? "Connecting to the simulation"
        : "No connection to the simulation"
      : age === null
        ? `stream ${snap.conn}`
        : `stream ${snap.conn} · last update ${(age / 1000).toFixed(1)} s ago`;
  return (
    <span className="age" role="status" data-testid="connection" data-stale={stale}>
      {stale && snap.state ? "STALE · " : ""}
      {text}
    </span>
  );
}

function ResearchControls({ state }: { state: State }) {
  const [runs, setRuns] = useState<RunInfo[]>([]);
  const [runId, setRunId] = useState("");
  const [algorithm, setAlgorithm] = useState("");
  useEffect(() => {
    if (state.mode === "fixture") return;
    void api.GET("/runs").then(({ data }) => setRuns(data ?? []));
  }, [state.mode]);
  return (
    <>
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

export function TopBar({ onAlerts }: { onAlerts: () => void }) {
  const state = useConsole((s) => s.state);
  const theme = useConsole((s) => s.theme);
  const open = state?.alerts.filter((a) => !a.acked).length ?? 0;
  const c = state?.clock;
  return (
    <header className="topbar">
      <span className="product">Disaster Response UAV Ops Console</span>
      {state && (
        <span className="mode-mark" data-mode={state.mode}>
          {MODE_LABEL[state.mode]}
        </span>
      )}
      {c && (
        <span className="clock">
          <span className="met">{met(c.t)}</span>
          <span className="muted">{clock24(state.updated_wall_s)}</span>
        </span>
      )}
      <ConnectionStatus />
      <span className="spacer" />
      {state && (
        <span className="muted">
          {state.coordination_mode} · {state.algorithm}
        </span>
      )}
      {state && (
        <div className="group" data-testid="controls">
          <button
            type="button"
            className="btn btn-sm"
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
              defaultValue={c?.speed}
              key={c?.speed}
              aria-label="Simulation speed"
              onBlur={(e) => control({ action: "speed", speed: Number(e.target.value) })}
            />
          </label>
          {(state.research || state.mode !== "fixture") && <ResearchControls state={state} />}
          {state.mode === "replay" && <ExportMp4 />}
        </div>
      )}
      <button
        type="button"
        className="btn btn-sm alert-count"
        data-open={open > 0}
        onClick={onAlerts}
      >
        <Icon name={open ? "danger" : "ok"} />
        {open} {open === 1 ? "alert" : "alerts"}
      </button>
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
