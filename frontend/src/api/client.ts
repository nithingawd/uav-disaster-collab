// Typed REST client. Types are generated from the API's OpenAPI document (`npm run gen:api`).
import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

type S = components["schemas"];
export type State = S["State"];
export type Delta = S["Delta"];
export type WorldStatic = S["WorldStatic"];
export type Uav = S["Uav"];
export type Task = S["Task"];
export type Station = S["Station"];
export type Hazard = S["Hazard"];
export type Alert = S["Alert"];
export type ActionResult = S["ActionResult"];
export type RunInfo = S["RunInfo"];
export type TaskCreate = S["TaskCreate"];
export type SimControl = S["SimControl"];
export type Plan = S["Plan"];
export type UavPlan = S["UavPlan"];
export type LogEvent = S["LogEvent"];

/** `?api=` (localhost only) lets `uavsim replay --export` point a built console at its own API. */
export function apiOverride(search: string): string | null {
  const v = new URLSearchParams(search).get("api");
  return v && /^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(v) ? v : null;
}

export const API_URL: string =
  (typeof window !== "undefined" ? apiOverride(window.location.search) : null) ??
  import.meta.env.VITE_API_URL ??
  "http://127.0.0.1:8000";

// `fetch` is looked up per call, so tests (and polyfills) can replace it after import.
export const api = createClient<paths>({ baseUrl: API_URL, fetch: (req) => globalThis.fetch(req) });

/** `WS /stream` URL; `fixture` streams a canned design state instead of the session. */
export function streamUrl(fixture: string | null): string {
  const u = new URL("/stream", API_URL.replace(/^http/, "ws"));
  if (fixture) u.searchParams.set("fixture", fixture);
  return u.toString();
}
