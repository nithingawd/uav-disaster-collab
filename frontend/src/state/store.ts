// Console state: stream connection, selection (linked highlighting), layer toggles and
// pending undoable actions. Plain external store read through `useConsole`.
import { useSyncExternalStore } from "react";
import {
  api,
  streamUrl,
  type ActionResult,
  type Delta,
  type LogEvent,
  type Plan,
  type State,
  type WorldStatic,
} from "../api/client";
import { applyDelta } from "./delta";
import type { Device, ThemeName } from "../design/theme";

/** Data older than this is marked stale (PRD 21.4 item 6). Stream default is 5 Hz. */
export const STALE_AFTER_MS = 3000;
const RECONNECT_MS = [500, 1000, 2000, 5000];

export type ConnStatus = "connecting" | "open" | "closed";
export type EntityKind = "uav" | "task" | "station" | "alert" | "hazard";
export type Selection = { kind: EntityKind; id: string } | null;

export const LAYERS = [
  "buildings",
  "collapsed",
  "fire",
  "flood",
  "nfz",
  "wind",
  "comm",
  "stations",
  "routes",
  "tracks",
  "tasks",
  "uavs",
] as const;
export type LayerId = (typeof LAYERS)[number];

export interface ConsoleSnapshot {
  state: State | null;
  world: WorldStatic | null;
  fixture: string | null;
  conn: ConnStatus;
  seq: number;
  /** Browser time (ms) of the last applied message. */
  lastMsgMs: number | null;
  selection: Selection;
  layers: Record<LayerId, boolean>;
  /** Add-task mode (US-01): the next map click picks the position. */
  addTaskArmed: boolean;
  /** Add-task position being edited (x, y in m), from a map click or typed. */
  draftPos: [string, string];
  /** Undoable actions still inside their undo window. */
  pending: ActionResult[];
  error: string | null;
  theme: ThemeName;
  /** Device class (PRD 21.3): picks the laptop or the field-tablet layout. */
  device: Device;
  tab: Tab;
  /** Latest `GET /plan` (live and replay; fixtures have none). */
  plan: Plan | null;
  /** Operator-added task ids not yet in the stream (they arrive on the next sim tick). */
  submitted: string[];
  /** Replay: the whole run's event log (`GET /runs/{id}`); the stream only has the recent tail. */
  runEvents: { runId: string; events: LogEvent[] } | null;
}

export const TABS = ["fleet", "tasks", "energy", "replans", "mission"] as const;
export type Tab = (typeof TABS)[number];

const initial: ConsoleSnapshot = {
  state: null,
  world: null,
  fixture: null,
  conn: "closed",
  seq: 0,
  lastMsgMs: null,
  selection: null,
  layers: Object.fromEntries(LAYERS.map((l) => [l, true])) as Record<LayerId, boolean>,
  addTaskArmed: false,
  draftPos: ["", ""],
  pending: [],
  error: null,
  theme: "light",
  device: "laptop",
  tab: "fleet",
  plan: null,
  submitted: [],
  runEvents: null,
};

let snap: ConsoleSnapshot = initial;

api.use({
  onRequest({ request, schemaPath }) {
    if (
      request.method !== "GET" &&
      snap.state?.session_id &&
      (/^\/(tasks|uavs|alerts|actions|sim)\b/.test(schemaPath) ||
        schemaPath === "/workspace/stop" ||
        schemaPath === "/workspace/save-run")
    ) {
      request.headers.set("X-UAV-Session", snap.state.session_id);
    }
    return request;
  },
});
const listeners = new Set<() => void>();

export function getSnapshot(): ConsoleSnapshot {
  return snap;
}

export function setSnapshot(patch: Partial<ConsoleSnapshot>): void {
  snap = { ...snap, ...patch };
  listeners.forEach((l) => l());
}

export function resetStore(): void {
  disconnect();
  snap = initial;
  listeners.forEach((l) => l());
}

function subscribe(l: () => void): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}

export function useConsole<T>(select: (s: ConsoleSnapshot) => T): T {
  return useSyncExternalStore(subscribe, () => select(snap));
}

export interface DataAge {
  ms: number;
  /** `receipt`: since the browser got the last message; `data`: since the server built it. */
  source: "receipt" | "data";
}

/**
 * Age of the data, or null before the first message. While stale, messages can still
 * arrive (a disconnected simulation behind a live stream), so the age is the data's own:
 * now minus the server wall time the state was built at.
 */
export function dataAge(s: ConsoleSnapshot, nowMs: number): DataAge | null {
  if (s.lastMsgMs === null) return null;
  const receipt = Math.max(0, nowMs - s.lastMsgMs);
  const stale =
    s.conn !== "open" || receipt > STALE_AFTER_MS || s.state?.clock.status === "disconnected";
  if (!stale || !s.state) return { ms: receipt, source: "receipt" };
  // never younger than the receipt age (clock skew between server and browser)
  return { ms: Math.max(receipt, nowMs - s.state.updated_wall_s * 1000), source: "data" };
}

/** Age of the data in ms (the data's own age while stale), or null before the first message. */
export function dataAgeMs(s: ConsoleSnapshot, nowMs: number): number | null {
  return dataAge(s, nowMs)?.ms ?? null;
}

/** Status text for the age, e.g. "Simulation disconnected · last data 45 s ago". */
export function ageLabel(s: ConsoleSnapshot, nowMs: number): string | null {
  const a = dataAge(s, nowMs);
  if (a === null) return null;
  if (a.source === "receipt") return `last update ${(a.ms / 1000).toFixed(1)} s ago`;
  const what =
    s.state?.clock.status === "disconnected"
      ? "Simulation disconnected"
      : s.conn !== "open"
        ? "No connection to the simulation"
        : "No new data";
  return `${what} · last data ${Math.round(a.ms / 1000)} s ago`;
}

/** Positions must never be shown as live when this is true (PRD 21.4 item 6). */
export function isStale(s: ConsoleSnapshot, nowMs: number): boolean {
  return dataAge(s, nowMs)?.source !== "receipt";
}

// --- selection and toggles ------------------------------------------------------------

export function select(sel: Selection): void {
  setSnapshot({ selection: sel });
}

export function isSelected(kind: EntityKind, id: string): boolean {
  return snap.selection?.kind === kind && snap.selection.id === id;
}

export function toggleLayer(id: LayerId): void {
  setSnapshot({ layers: { ...snap.layers, [id]: !snap.layers[id] } });
}

export function setTheme(theme: ThemeName): void {
  setSnapshot({ theme });
  try {
    localStorage.setItem("uavsim.theme", theme);
  } catch {
    // storage unavailable (private mode): the choice lasts this session only
  }
}

export function initialTheme(): ThemeName {
  try {
    const t = localStorage.getItem("uavsim.theme");
    if (t === "dark" || t === "light") return t;
  } catch {
    // storage unavailable; use the default theme
  }
  return "light";
}

export function setTab(tab: Tab): void {
  setSnapshot({ tab });
}

/** Fetch the current plan (course card). Fixtures have no session plan. */
export async function refreshPlan(): Promise<void> {
  if (snap.fixture) return;
  const { data } = await api.GET("/plan").catch(() => ({ data: undefined }));
  if (data && data.session_id === snap.state?.session_id) setSnapshot({ plan: data });
}

export function armAddTask(on: boolean): void {
  setSnapshot({ addTaskArmed: on });
}

/** A map click while add-task is armed: fill the position and disarm. */
export function placeTask(x: number, y: number): void {
  setSnapshot({ draftPos: [x.toFixed(0), y.toFixed(0)], addTaskArmed: false });
}

// --- stream ---------------------------------------------------------------------------

let ws: WebSocket | null = null;
let retry = 0;
let timer: ReturnType<typeof setTimeout> | null = null;
let wanted = false;
let connectionAttempt = 0;

export function handleMessage(d: Delta, nowMs: number): boolean {
  const next = applyDelta(snap.state, snap.seq, d);
  if (next === null) return false;
  const switched = !!next.session_id && next.session_id !== snap.state?.session_id;
  const arrived = snap.submitted.filter((id) => !next.tasks.some((t) => t.id === id));
  setSnapshot({
    state: next,
    seq: d.seq,
    lastMsgMs: nowMs,
    ...(arrived.length !== snap.submitted.length ? { submitted: arrived } : {}),
    ...(switched
      ? {
          world: null,
          plan: null,
          selection: null,
          runEvents: null,
          pending: [],
          submitted: [],
          addTaskArmed: false,
          draftPos: ["", ""] as [string, string],
          error: null,
        }
      : {}),
  });
  if (switched || (!snap.world && d.kind === "full")) void refreshWorld();
  if (next.mode === "replay" && next.run_id && snap.runEvents?.runId !== next.run_id)
    void loadRunEvents(next.run_id);
  return true;
}

let loadingRun: string | null = null;

async function loadRunEvents(runId: string): Promise<void> {
  if (loadingRun === runId) return;
  loadingRun = runId;
  const { data } = await api
    .GET("/runs/{run_id}", { params: { path: { run_id: runId } } })
    .catch(() => ({ data: undefined }));
  if (loadingRun !== runId) return;
  loadingRun = null;
  if (data && snap.state?.run_id === runId)
    setSnapshot({ runEvents: { runId, events: data.events } });
}

/** Events for the time strip and event log: the whole run in replay, else the stream tail. */
const NO_EVENTS: LogEvent[] = [];

export function missionEvents(s: ConsoleSnapshot): LogEvent[] {
  const st = s.state;
  if (!st) return NO_EVENTS; // a stable reference: useSyncExternalStore compares selections
  return st.mode === "replay" && s.runEvents?.runId === st.run_id ? s.runEvents.events : st.events;
}

async function refreshWorld(): Promise<void> {
  const attempt = connectionAttempt;
  const session = snap.state?.session_id;
  try {
    const w = await api.GET("/world", {
      params: { query: { fixture: snap.fixture, session_id: session ?? undefined } },
    });
    if (w.data && attempt === connectionAttempt && session === snap.state?.session_id)
      setSnapshot({ world: w.data as WorldStatic });
  } catch {
    // The stream reconnects when the API is back and asks for the world again.
  }
}

export async function connect(fixture: string | null): Promise<void> {
  disconnect();
  const attempt = connectionAttempt;
  wanted = true;
  setSnapshot({
    fixture,
    conn: "connecting",
    error: null,
    ...(fixture !== snap.fixture ? { world: null } : {}),
  });
  // Geometry can arrive after the first fleet and alert snapshot.
  const preview = fixture ? refreshWorld() : Promise.resolve();
  queueMicrotask(() => {
    if (attempt === connectionAttempt) open();
  });
  await preview;
}

function open(): void {
  if (!wanted) return;
  const sock = new WebSocket(streamUrl(snap.fixture));
  ws = sock;
  sock.onopen = () => {
    if (ws !== sock) return;
    retry = 0;
    setSnapshot({ conn: "open", seq: 0 });
  };
  sock.onmessage = (ev: MessageEvent<string>) => {
    // A gap in the sequence: reconnect, the server starts again with a full state.
    if (ws === sock && !handleMessage(JSON.parse(ev.data) as Delta, Date.now())) sock.close();
  };
  sock.onclose = () => {
    if (ws !== sock) return;
    ws = null;
    setSnapshot({ conn: "closed" });
    if (wanted) timer = setTimeout(open, RECONNECT_MS[Math.min(retry++, RECONNECT_MS.length - 1)]);
  };
}

export function disconnect(): void {
  connectionAttempt++;
  wanted = false;
  if (timer) clearTimeout(timer);
  timer = null;
  const sock = ws;
  ws = null;
  sock?.close();
}

// --- operator actions -----------------------------------------------------------------

/** Run an API call; record undoable results; return false and set `error` on failure. */
export async function act(
  call: Promise<{ data?: ActionResult; error?: unknown }>,
): Promise<ActionResult | null> {
  const session = snap.state?.session_id;
  const { data, error } = await call.catch(() => ({ data: undefined, error: undefined }));
  if (session !== snap.state?.session_id) return null;
  if (!data) {
    setSnapshot({ error: errorText(error) });
    return null;
  }
  if (data.undo_until_wall_s != null) setSnapshot({ pending: [...snap.pending, data] });
  setSnapshot({ error: null });
  return data;
}

export async function undo(id: string): Promise<void> {
  const { error } = await api.POST("/actions/{action_id}/undo", {
    params: { path: { action_id: id } },
  });
  setSnapshot({
    pending: snap.pending.filter((p) => p.id !== id),
    error: error ? errorText(error) : null,
  });
}

/** Drop actions whose undo window has passed (server wall clock, seconds). */
export function expirePending(nowMs: number): void {
  const live = snap.pending.filter((p) => (p.undo_until_wall_s ?? 0) * 1000 > nowMs);
  if (live.length !== snap.pending.length) setSnapshot({ pending: live });
}

function errorText(e: unknown): string {
  if (e && typeof e === "object" && "detail" in e) return String((e as { detail: unknown }).detail);
  return "request failed";
}
