// Tokens -> CSS custom properties and map inks. tokens.json is the only source of styling
// values; components use the CSS variables, the map uses `ink()`.
import tokens from "./tokens.json";

export type ThemeName = keyof typeof tokens.theme;
export type InkName = keyof (typeof tokens.theme)["dark"];
export type RGBA = [number, number, number, number];

export const THEMES = Object.keys(tokens.theme) as ThemeName[];
export const MAP = tokens.size.map;

/** The theme for a first visit: the operator's OS preference, dark when unknown. */
export function preferredTheme(): ThemeName {
  const light =
    typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: light)").matches;
  return light ? "light" : "dark";
}

/** Write every token as a CSS variable on `root` and mark the theme. */
export function applyTheme(name: ThemeName, root: HTMLElement = document.documentElement): void {
  const vars: Record<string, string> = {};
  for (const [k, v] of Object.entries(tokens.theme[name])) vars[`--c-${k}`] = v;
  for (const [k, v] of Object.entries(tokens.space)) vars[`--s-${k}`] = v;
  for (const [k, v] of Object.entries(tokens.font.size))
    if (typeof v === "string") vars[`--fs-${k}`] = v;
  for (const [k, v] of Object.entries(tokens.font.weight)) vars[`--fw-${k}`] = String(v);
  for (const [k, v] of Object.entries(tokens.font.leading)) vars[`--lh-${k}`] = String(v);
  for (const [k, v] of Object.entries(tokens.size)) if (typeof v === "string") vars[`--z-${k}`] = v;
  for (const [k, v] of Object.entries(tokens.motion)) vars[`--m-${k}`] = v;
  vars["--font-ui"] = tokens.font.family.ui;
  for (const [k, v] of Object.entries(vars)) root.style.setProperty(k, v);
  root.dataset.theme = name;
  root.style.colorScheme = name;
}

/** A theme ink as deck.gl RGBA; `alpha` 0..1. */
export function ink(name: ThemeName, key: InkName, alpha = 1): RGBA {
  const hex = tokens.theme[name][key];
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255, Math.round(alpha * 255)];
}
