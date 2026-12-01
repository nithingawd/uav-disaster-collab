// Plain number formatting for the unstyled placeholders (units and copy are 8B decisions).
export function fmt(v: number | null | undefined, digits = 0): string {
  return v == null ? "-" : v.toFixed(digits);
}

export function pct(v: number, of: number): string {
  return of > 0 ? `${Math.round((100 * v) / of)}` : "-";
}
