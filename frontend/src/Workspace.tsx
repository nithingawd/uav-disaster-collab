import { useEffect, useRef, useState, type MouseEvent } from "react";
import { App } from "./App";
import { api } from "./api/client";
import { Icon } from "./components/Icon";
import novaDayVideo from "./design/novaday.mp4";
import novaDayPoster from "./design/novaday.webp";
import { applyTheme } from "./design/theme";
import { ScenarioMap } from "./map/ScenarioMap";
import {
  connect,
  disconnect,
  getSnapshot,
  initialTheme,
  setSnapshot,
  setTheme,
  useConsole,
} from "./state/store";
import { HomeLanding } from "./views/HomeLanding";
import { ScenarioBuilder } from "./views/ScenarioBuilder";
import { ConnectionStatus } from "./views/TopBar";
import { AlertAnnouncer, AlertsPanel } from "./views/side";
import { useDeviceClass } from "./views/tablet";
import { met } from "./views/format";
import {
  Compare,
  DataState,
  Debrief,
  History,
  Research,
  RunMetrics,
  RunTable,
} from "./views/WorkspaceResults";
import {
  type Capabilities,
  type Preview,
  type Run,
  message,
  plannerName,
  result,
  runPath,
  title,
  useResource,
} from "./views/workspaceData";

const destinations = [
  ["/", "Home"],
  ["/builder", "Builder"],
  ["/mission", "Mission Control"],
  ["/compare", "Compare"],
  ["/history", "History"],
  ["/research", "Research"],
] as const;

function HomeTools({ capabilities }: { capabilities: Capabilities }) {
  const runs = useResource<Run[]>("/runs");
  const scenarios = useResource<Record<string, string>>("/workspace/scenarios");
  const [template, setTemplate] = useState("earthquake");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string>();
  const preview = useResource<Preview>(`/workspace/templates/${template}`);
  const shown = runs.data
    ?.filter((r) => `${r.scenario} ${r.id}`.toLowerCase().includes(query.toLowerCase()))
    .slice(0, 8);
  const run = shown?.find((r) => r.id === selected) ?? shown?.[0];
  const overview = preview.data;
  return (
    <section className="workspace-page workspace-home">
      <header className="workspace-page-head">
        <h2>Mission workspace</h2>
        <div className="workspace-actions">
          <a className="btn" href={`/builder?template=${template}`}>
            New mission
          </a>
          <a className="btn" href="/history">
            Open saved run
          </a>
          <a className="btn" href="/compare">
            Compare algorithms
          </a>
        </div>
      </header>
      <div className="home-scenario">
        {overview ? (
          <div className="workspace-summary-map">
            <ScenarioMap
              world={overview.world}
              jobs={overview.draft.tasks}
              stations={overview.stations}
              hazards={overview.hazards}
            />
          </div>
        ) : (
          <DataState error={preview.error} retry={preview.refresh}>
            Loading scenario preview…
          </DataState>
        )}
        <div className="home-brief">
          <label>
            Scenario template
            <select value={template} onChange={(e) => setTemplate(e.target.value)}>
              {Object.entries(capabilities.templates).map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          {overview && (
            <dl className="brief-details">
              <div>
                <dt>Aircraft</dt>
                <dd>{Object.values(overview.draft.fleet).reduce((a, b) => a + b, 0)}</dd>
              </div>
              <div>
                <dt>Initial jobs</dt>
                <dd>{overview.draft.tasks.length}</dd>
              </div>
              <div>
                <dt>Duration</dt>
                <dd>{met(overview.draft.duration_s).slice(2)}</dd>
              </div>
              <div>
                <dt>Seed</dt>
                <dd>{overview.draft.seed}</dd>
              </div>
              <div>
                <dt>Planner</dt>
                <dd>{plannerName(overview.draft.algorithm, capabilities)}</dd>
              </div>
            </dl>
          )}
          <a className="btn" href={`/builder?template=${template}`}>
            Open in Builder
          </a>
          {scenarios.data && Object.keys(scenarios.data).length > 0 && (
            <label>
              Open scenario
              <select
                defaultValue=""
                onChange={(e) => {
                  if (e.target.value) window.location.assign(`/builder?scenario=${e.target.value}`);
                }}
              >
                <option value="">Select saved scenario</option>
                {Object.entries(scenarios.data).map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </div>
      <section className="home-recent">
        <div className="workspace-page-head">
          <h2>Recent runs</h2>
          <label>
            Search runs
            <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} />
          </label>
        </div>
        {shown?.length ? (
          <div className="home-run-layout">
            <RunTable
              runs={shown}
              capabilities={capabilities}
              selected={run?.id}
              onSelect={setSelected}
            />
            {run && (
              <section className="home-run-detail">
                <h3>{title(run.scenario)}</h3>
                <RunMetrics run={run} />
                <a className="btn" href={runPath(run.id)}>
                  Open debrief
                </a>
              </section>
            )}
          </div>
        ) : (
          <DataState error={runs.error} retry={runs.refresh}>
            {shown
              ? query
                ? "No runs match this search."
                : "No saved runs yet. Start a mission to create one."
              : "Loading recent runs…"}
          </DataState>
        )}
      </section>
    </section>
  );
}

function ReplaceDialog({ answer }: { answer: (choice: "save" | "discard" | null) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      className="workspace-dialog"
      onCancel={(e) => {
        e.preventDefault();
        answer(null);
      }}
    >
      <h2>Replace the current mission?</h2>
      <p>Save a partial result from the active mission, or discard its unsaved results.</p>
      <div className="workspace-actions">
        <button className="btn" onClick={() => answer("save")}>
          Save and continue
        </button>
        <button className="btn" onClick={() => answer("discard")}>
          Discard
        </button>
        <button className="btn" autoFocus onClick={() => answer(null)}>
          Cancel
        </button>
      </div>
    </dialog>
  );
}

function WorkspaceApp() {
  const [url, setUrl] = useState(() => new URL(window.location.href));
  const [backgroundPaused, setBackgroundPaused] = useState(false);
  const backgroundRef = useRef<HTMLVideoElement>(null);
  const [showAlerts, setShowAlerts] = useState(false);
  const [action, setAction] = useState("");
  const [error, setError] = useState("");
  const [ask, setAsk] = useState<((value: "save" | "discard" | null) => void) | null>(null);
  const [visited, setVisited] = useState(false);
  const state = useConsole((s) => s.state);
  const theme = useConsole((s) => s.theme);
  const device = useConsole((s) => s.device);
  const capabilities = useResource<Capabilities>("/workspace");
  const path = url.pathname;
  const runId = path.match(/^\/runs\/([^/]+)$/)?.[1];
  const replayId = path.match(/^\/replay\/([^/]+)$/)?.[1];
  const batchId = path.match(/^\/compare\/([^/]+)$/)?.[1];
  const mission =
    path === "/mission" ||
    !!replayId ||
    (path === "/" && !!state?.direct_replay && !url.searchParams.has("home"));
  const home = path === "/" && !mission;
  const selected = mission ? "/mission" : batchId ? "/compare" : runId ? "/history" : path;
  const builder = path === "/builder";
  const template = url.searchParams.get("template") ?? "assessment";
  const revision = url.searchParams.get("scenario");
  const fromRun = url.searchParams.get("run");
  const preview = useResource<Preview>(
    builder
      ? revision
        ? `/workspace/scenarios/${encodeURIComponent(revision)}`
        : fromRun
          ? `/workspace/templates/run-${encodeURIComponent(fromRun)}`
          : `/workspace/templates/${encodeURIComponent(template)}`
      : null,
  );
  const alerts = state?.active ? state.alerts.filter((a) => !a.acked) : [];
  function go(pathname: string, replace = false) {
    const next = new URL(pathname, window.location.href);
    if (next.href === window.location.href) return;
    window.history[replace ? "replaceState" : "pushState"]({}, "", next);
    setUrl(next);
  }
  const visit = (e: MouseEvent<HTMLElement>) => {
    const link = (e.target as HTMLElement).closest<HTMLAnchorElement>("a[href]");
    if (
      !link ||
      link.origin !== window.location.origin ||
      link.download ||
      link.target ||
      e.button !== 0 ||
      e.metaKey ||
      e.ctrlKey ||
      e.shiftKey ||
      e.altKey
    )
      return;
    e.preventDefault();
    go(link.href);
  };
  useDeviceClass();
  useEffect(() => {
    setSnapshot({ theme: initialTheme() });
    void connect(null);
    const pop = () => setUrl(new URL(window.location.href));
    window.addEventListener("popstate", pop);
    return () => {
      window.removeEventListener("popstate", pop);
      disconnect();
    };
  }, []);
  useEffect(() => applyTheme(theme, document.documentElement, device), [theme, device]);
  useEffect(() => {
    const video = backgroundRef.current;
    if (!video) return;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => {
      if (backgroundPaused || document.hidden || motion.matches) video.pause();
      else void video.play().catch(() => {}); // The poster covers blocked autoplay.
    };
    motion.addEventListener("change", sync);
    document.addEventListener("visibilitychange", sync);
    sync();
    return () => {
      video.pause();
      motion.removeEventListener("change", sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [home, backgroundPaused]);
  useEffect(() => {
    if (mission || url.pathname.startsWith("/runs/")) return;
    document
      .querySelector(home ? ".home-landing" : ".workspace-page")
      ?.scrollIntoView({ block: "start" });
  }, [url, mission, home]);

  async function disposition() {
    const current = getSnapshot().state;
    if (!current?.active || current.mode !== "live" || current.run_id)
      return { current: current?.session_id ?? undefined };
    const choice = await new Promise<"save" | "discard" | null>((resolve) => setAsk(() => resolve));
    setAsk(null);
    return choice ? { current: current.session_id ?? undefined, replace: choice } : null;
  }
  async function openReplay(id: string) {
    const choice = await disposition();
    if (!choice) {
      if (replayId) go("/mission", true);
      return;
    }
    await result(
      api.POST("/workspace/replay/{run_id}", { params: { path: { run_id: id } }, body: choice }),
    );
    replayAttempt.current = id;
    go(`/replay/${encodeURIComponent(id)}`);
  }
  const replayAttempt = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!replayId) {
      replayAttempt.current = undefined;
      return;
    }
    if (
      !state ||
      (state.mode === "replay" && state.run_id === replayId) ||
      replayAttempt.current === replayId
    )
      return;
    replayAttempt.current = replayId;
    void openReplay(replayId).catch((cause: unknown) => setError(message(cause)));
  });

  const finished = state?.mode === "live" && state.clock.status === "ended";
  const debriefSeen = useRef<string | null>(null);
  const pendingSession = useRef<string | null>(null);
  useEffect(() => {
    if (pendingSession.current && pendingSession.current !== state?.session_id) return;
    pendingSession.current = null;
    if (path === "/mission" && finished && state?.run_id && debriefSeen.current !== state.run_id) {
      debriefSeen.current = state.run_id;
      const next = `/runs/${state.run_id}`;
      window.history.pushState({}, "", next);
      setUrl(new URL(window.location.href));
    }
  }, [path, finished, state?.run_id, state?.session_id]);

  async function launch(id: string) {
    const choice = await disposition();
    if (!choice) return;
    const started = await result(
      api.POST("/workspace/launch", { body: { revision: id, ...choice } }),
    );
    pendingSession.current = started.session_id ?? null;
    go("/mission");
  }
  async function liveCopy(id: string) {
    const preview = await result(
      api.GET("/workspace/templates/{key}", {
        params: { path: { key: `run-${id}` } },
      }),
    );
    const revision = await result(
      api.POST("/workspace/scenarios", {
        body: (preview as Preview).draft,
      }),
    );
    await launch(revision);
  }
  async function switchPlanner(algorithm: string) {
    const choice = await disposition();
    if (!choice) return;
    await result(
      api.POST("/sim/control", {
        body: { action: "algorithm", algorithm, replace: choice.replace },
      }),
    );
    go("/mission");
  }
  async function end() {
    if (!window.confirm("Stop this mission and save a partial result?")) return;
    setAction("Saving partial result");
    setError("");
    try {
      await result(
        api.POST("/workspace/stop", { headers: { "X-UAV-Session": state?.session_id ?? "" } }),
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setAction("");
    }
  }
  if (mission && !visited) setVisited(true);
  const caps = capabilities.data;
  const onMission =
    state?.mode === "replay" && state.run_id ? `/replay/${state.run_id}` : "/mission";

  const homeHref = state?.direct_replay ? "/?home=1" : "/";
  const destinationHref = (href: string) =>
    href === "/mission" && state?.active ? onMission : href === "/" ? homeHref : href;
  const themeToggle = (
    <button
      type="button"
      className="btn btn-sm"
      aria-label={theme === "dark" ? "Use light theme" : "Use dark theme"}
      onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
    >
      <Icon name={theme === "dark" ? "sun" : "moon"} />
    </button>
  );
  const status = !mission && (
    <div className="workspace-status">
      {home && <strong>Disaster Response</strong>}
      {state?.active && (
        <>
          <span className="mode-mark" data-mode={state.mode}>
            {state.mode === "live" ? "LIVE" : "REPLAY"}
            {state.clock.status === "paused"
              ? " · PAUSED"
              : state.clock.status === "ended"
                ? " · ENDED"
                : ""}
          </span>
          <span className="active-name" title={state.scenario}>
            {title(state.scenario)}
          </span>
          <strong>{met(state.clock.t)}</strong>
          <a className="btn btn-sm" href={onMission}>
            Return to mission
          </a>
        </>
      )}
      <ConnectionStatus />
      {state?.active && (
        <button
          className="btn btn-sm"
          aria-expanded={showAlerts}
          onClick={() => setShowAlerts(!showAlerts)}
        >
          <Icon name={alerts.length ? "danger" : "ok"} />
          {alerts.length} open alerts
        </button>
      )}
      {home && themeToggle}
    </div>
  );
  const alertPanel = !mission && state?.active && (alerts.length > 0 || showAlerts) && (
    <div className="workspace-alerts">
      <AlertsPanel state={state} history onShow={() => go(onMission)} />
    </div>
  );

  return (
    <div className="workspace" data-home={home} onClick={visit}>
      {!home && (
        <video
          ref={backgroundRef}
          className="workspace-backdrop"
          src={novaDayVideo}
          poster={novaDayPoster}
          preload="none"
          loop
          muted
          playsInline
          aria-hidden="true"
        />
      )}
      {!home && (
        <header className="workspace-header">
          <span className="workspace-wordmark">Disaster Response</span>
          <nav aria-label="Workspace">
            {destinations.map(([href, label]) => (
              <a
                key={href}
                href={destinationHref(href)}
                aria-current={selected === href ? "page" : undefined}
              >
                {label}
              </a>
            ))}
          </nav>
          <div className="workspace-header-tools">
            <button
              type="button"
              className="btn workspace-motion"
              aria-label={
                backgroundPaused ? "Play background animation" : "Pause background animation"
              }
              onClick={() => setBackgroundPaused(!backgroundPaused)}
            >
              <Icon name={backgroundPaused ? "play" : "pause"} />
            </button>
            {!mission && themeToggle}
          </div>
        </header>
      )}
      <div className="workspace-body">
        {!home && status}
        {!mission && state?.active && <AlertAnnouncer />}
        {!home && alertPanel}
        {mission && state && (
          <div className="mission-workspace-bar">
            <strong>{title(state.scenario)}</strong>
            {state.mode === "live" && state.active && !finished && (
              <span role="status">
                {state.first_assignment_s == null
                  ? state.tasks.length
                    ? "Awaiting first assignment"
                    : "Waiting for jobs"
                  : `First assignment ${state.first_assignment_s.toFixed(2)} s after launch`}
                {state.initial_plan_s != null &&
                  ` · Initial planning ${state.initial_plan_s.toFixed(2)} s`}
              </span>
            )}
            {state.mode === "replay" && <span>Reconstructed playback</span>}
            {finished && state.run_id && (
              <a className="btn btn-sm" href={runPath(state.run_id)}>
                Open debrief
              </a>
            )}
            {finished && !state.run_id && (
              <span role="status">{state.save_error ?? "Saving results…"}</span>
            )}
            {state.save_error && (
              <button
                className="btn btn-sm"
                onClick={() => {
                  setError("");
                  void result(api.POST("/workspace/save-run")).catch((e: unknown) =>
                    setError(message(e)),
                  );
                }}
              >
                Retry save
              </button>
            )}
            {state.mode === "live" && state.active && !finished && (
              <button className="btn btn-sm" disabled={!!action} onClick={() => void end()}>
                Stop mission
              </button>
            )}
          </div>
        )}
        {(error || action) && <DataState error={error || undefined}>{action}</DataState>}
        {visited && (
          <div className="workspace-mission" hidden={!mission}>
            <App autoConnect={false} workspace visible={mission} />
          </div>
        )}
        {!mission && (
          <main className="workspace-scroll">
            {home && (
              <>
                <HomeLanding homeHref={homeHref}>
                  {destinations.slice(1).map(([href, label]) => (
                    <a key={href} href={destinationHref(href)}>
                      {label}
                    </a>
                  ))}
                </HomeLanding>
                {status}
              </>
            )}
            {!caps ? (
              <section className="workspace-page">
                {home ? <h2>Mission workspace</h2> : <h1>UAV Ops Console</h1>}
                <DataState error={capabilities.error} retry={capabilities.refresh}>
                  Connecting to the local simulation service…
                </DataState>
              </section>
            ) : home ? (
              <HomeTools capabilities={caps} />
            ) : builder ? (
              <>
                <div className="workspace-builder-source">
                  <label>
                    Template
                    <select
                      value={revision || fromRun ? "" : template}
                      onChange={(e) => go(`/builder?template=${e.target.value}`)}
                    >
                      {(revision || fromRun) && <option value="">Saved configuration</option>}
                      {Object.entries(caps.templates).map(([id, name]) => (
                        <option value={id} key={id}>
                          {name}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                {preview.data ? (
                  <ScenarioBuilder
                    key={url.search}
                    source={preview.data}
                    draftKey={url.search}
                    capabilities={caps}
                    launch={launch}
                    compare={(id) => go(`/compare?scenario=${id}`)}
                  />
                ) : (
                  <DataState error={preview.error} retry={preview.refresh} />
                )}
              </>
            ) : path === "/history" ? (
              <History capabilities={caps} />
            ) : runId ? (
              <Debrief
                key={runId}
                id={runId}
                capabilities={caps}
                replay={openReplay}
                liveCopy={liveCopy}
              />
            ) : selected === "/compare" ? (
              <Compare
                key={url.pathname + url.search}
                capabilities={caps}
                id={batchId}
                revision={revision ?? undefined}
                run={fromRun ?? undefined}
              />
            ) : path === "/research" ? (
              <Research
                capabilities={caps}
                switchPlanner={switchPlanner}
                live={state?.mode === "live" && !!state.active}
              />
            ) : (
              <section className="workspace-page">
                <h1>Workspace page unavailable</h1>
                <a href="/">Open Home</a>
              </section>
            )}
          </main>
        )}
        {home && alertPanel}
      </div>
      {ask && <ReplaceDialog answer={ask} />}
    </div>
  );
}

export function Workspace() {
  const url = new URL(window.location.href);
  if (url.searchParams.has("fixture") || url.searchParams.has("api") || url.pathname === "/wall")
    return <App />;
  return <WorkspaceApp />;
}
