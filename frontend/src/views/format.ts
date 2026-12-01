// Number and time formatting (units always shown by the caller; metric, 24 h clock).
export function fmt(v: number | null | undefined, digits = 0): string {
  return v == null || Number.isNaN(v) ? "–" : v.toFixed(digits);
}

export function pct(v: number, of: number): string {
  return of > 0 ? `${Math.round((100 * v) / of)}` : "–";
}

/** Mission elapsed time, T+hh:mm:ss. */
export function met(t: number | null | undefined): string {
  if (t == null || Number.isNaN(t)) return "T+–";
  const s = Math.max(0, Math.floor(t));
  const hh = String(Math.floor(s / 3600)).padStart(2, "0");
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return `T+${hh}:${mm}:${ss}`;
}

/** Wall-clock time of a UNIX second, 24 h hh:mm:ss. */
export function clock24(unixS: number): string {
  return new Date(unixS * 1000).toLocaleTimeString("en-GB", { hour12: false });
}

/** A duration in seconds as "2 min 40 s" / "45 s". */
export function dur(s: number | null | undefined): string {
  if (s == null || Number.isNaN(s)) return "–";
  const v = Math.max(0, Math.round(s));
  return v >= 60 ? `${Math.floor(v / 60)} min ${v % 60} s` : `${v} s`;
}

/** A compact ETA for tables: "23 min", "45 s". */
export function eta(s: number | null | undefined): string {
  if (s == null || Number.isNaN(s)) return "–";
  const v = Math.max(0, Math.round(s));
  return v >= 60 ? `${Math.round(v / 60)} min` : `${v} s`;
}
