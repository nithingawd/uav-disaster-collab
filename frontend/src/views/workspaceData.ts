import { useEffect, useState } from "react";
import type { components } from "../api/schema";
import { API_URL } from "../api/client";

type Schema = components["schemas"];
export type Draft = Schema["Draft"];
export type Job = Schema["TaskSpec"];
export type Preview = Schema["Preview"];
export type Capabilities = Schema["Capabilities"];
export type Comparison = Schema["Comparison"];
export type Run = Schema["RunInfo"];
export type RunDetail = Schema["RunDetail"];

export async function result<T>(call: Promise<{ data?: T; error?: unknown }>): Promise<T> {
  const { data, error } = await call;
  if (data !== undefined) return data;
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  throw new Error(
    typeof detail === "string"
      ? detail
      : Array.isArray(detail)
        ? detail
            .map((e: { loc: string[]; msg: string }) => `${e.loc.slice(1).join(".")}: ${e.msg}`)
            .join(". ")
        : "The simulation service could not complete this request.",
  );
}

export function useResource<T>(path: string | null, poll = 0) {
  const [snapshot, setSnapshot] = useState<{ path: string; data?: T; error?: string }>();
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!path) return;
    let alive = true;
    const controller = new AbortController();
    const load = async () => {
      try {
        const response = await fetch(API_URL + path, { signal: controller.signal });
        if (!response.ok) {
          const e = (await response.json()) as { detail?: string };
          throw new Error(e.detail || "Could not load this data.");
        }
        const data = (await response.json()) as T;
        if (alive) setSnapshot({ path, data });
      } catch (error) {
        if (alive)
          setSnapshot({ path, error: String(error instanceof Error ? error.message : error) });
      }
    };
    void load();
    const id = poll ? window.setInterval(() => void load(), poll) : undefined;
    return () => {
      alive = false;
      controller.abort();
      window.clearInterval(id);
    };
  }, [path, poll, revision]);
  return {
    data: path && snapshot?.path === path ? snapshot.data : undefined,
    error: path && snapshot?.path === path ? snapshot.error : undefined,
    refresh: () => setRevision((i) => i + 1),
  };
}

export const title = (s: string) => s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
export const plannerName = (s: string, capabilities?: Capabilities) =>
  capabilities?.planners[s]?.[0] ?? title(s);
export const message = (error: unknown) => (error instanceof Error ? error.message : String(error));
export const runPath = (id: string) => `/runs/${encodeURIComponent(id)}`;
export const text = (v: unknown) =>
  typeof v === "string" ? v : typeof v === "number" ? String(v) : "Unavailable";
export const number = (v: unknown, digits = 0) =>
  typeof v === "number" && Number.isFinite(v)
    ? new Intl.NumberFormat(undefined, { maximumFractionDigits: digits }).format(v)
    : "Unavailable";
export const percent = (v: unknown) =>
  typeof v === "number" ? `${number(v * 100, 1)}%` : "Unavailable";

export function jobPosition(job: Job): [number, number] {
  if (job.polygon?.length) {
    const [x, y] = job.polygon.reduce(([sx, sy], [px, py]) => [sx + px, sy + py], [0, 0]);
    return [x / job.polygon.length, y / job.polygon.length];
  }
  const [x, y] = job.drop ?? job.pos ?? [0, 0];
  return [x, y];
}
