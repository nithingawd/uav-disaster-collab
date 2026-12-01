// Console state: stream connection, selection (linked highlighting), layer toggles and
// pending undoable actions. Plain external store read through `useConsole`.
import { useSyncExternalStore } from "react";
import {
  api,
  streamUrl,
  type ActionResult,
  type Delta,
  type State,
  type WorldStatic,
} from "../api/client";
import { applyDelta } from "./delta";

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
}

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
};

let snap: ConsoleSnapshot = initial;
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

/** Age of the data in ms, or null before the first message. */
export function dataAgeMs(s: ConsoleSnapshot, nowMs: number): number | null {
  return s.lastMsgMs === null ? null : nowMs - s.lastMsgMs;
}

/** Positions must never be shown as live when this is true (PRD 21.4 item 6). */
export function isStale(s: ConsoleSnapshot, nowMs: number): boolean {
  const age = dataAgeMs(s, nowMs);
  return (
    s.conn !== "open" ||
    age === null ||
    age > STALE_AFTER_MS ||
    s.state?.clock.status === "disconnected"
  );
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

export function handleMessage(d: Delta, nowMs: number): boolean {
  const next = applyDelta(snap.state, snap.seq, d);
  if (next === null) return false;
  setSnapshot({ state: next, seq: d.seq, lastMsgMs: nowMs });
  return true;
}

export async function connect(fixture: string | null): Promise<void> {
  disconnect();
  wanted = true;
  setSnapshot({ fixture, conn: "connecting", error: null });
  const w = await api.GET("/world", { params: { query: { fixture } } });
  if (w.data) setSnapshot({ world: w.data as WorldStatic });
  open();
}

function open(): void {
  if (!wanted) return;
  const sock = new WebSocket(streamUrl(snap.fixture));
  ws = sock;
  sock.onopen = () => {
    retry = 0;
    setSnapshot({ conn: "open", seq: 0 });
  };
  sock.onmessage = (ev: MessageEvent<string>) => {
    // A gap in the sequence: reconnect, the server starts again with a full state.
    if (!handleMessage(JSON.parse(ev.data) as Delta, Date.now())) sock.close();
  };
  sock.onclose = () => {
    if (ws !== sock) return;
    ws = null;
    setSnapshot({ conn: "closed" });
    if (wanted) timer = setTimeout(open, RECONNECT_MS[Math.min(retry++, RECONNECT_MS.length - 1)]);
  };
}

export function disconnect(): void {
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
  const { data, error } = await call;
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
