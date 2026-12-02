// Tokens -> CSS custom properties and map inks. tokens.json is the only source of styling
// values; components use the CSS variables, the map uses `ink()`.
import tokens from "./tokens.json";

export type ThemeName = keyof typeof tokens.theme;
export type InkName = keyof (typeof tokens.theme)["dark"];
export type RGBA = [number, number, number, number];

export const THEMES = Object.keys(tokens.theme) as ThemeName[];
export const MAP = tokens.size.map;
/** Unitless map geometry (ratios, metres per m/s, fit widths); not scaled on the wall. */
export const MAP_GEO = tokens.size["map-geometry"];
/** Energy timeline SVG geometry per device class, and its axis ticks in minutes. */
export const ENERGY = tokens.size.energy;
/** Open alerts shown before the "+N more" line, per layout. */
export const ALERTS_VISIBLE = tokens.size["alerts-visible"];
/** Wall display: the viewport width it starts at, and its map sizes at that width. */
export const WALL_MIN_PX = parseInt(tokens.size.wall["min-width"]);

/** Map pixel sizes: the laptop set, or the wall set scaled from its WALL_MIN_PX reference. */
export function mapSizes(wallScale: number): typeof MAP {
  if (!wallScale) return MAP;
  const k = (v: number) => v * wallScale;
  const entries = Object.entries(tokens.size.wall.map).map(([key, v]) => [
    key,
    key === "pattern-scale" ? v : Array.isArray(v) ? v.map(k) : k(v as number),
  ]);
  return Object.fromEntries(entries) as typeof MAP;
}

/** Device classes (PRD 21.3). The wall display adapts later; the laptop is the anchor. */
export type Device = "laptop" | "tablet";

/** Field tablet: a touch screen 768-1279 px wide, in either orientation. */
export const TABLET_QUERY = "(pointer: coarse) and (min-width: 768px) and (max-width: 1279px)";

/** Write every token as a CSS variable on `root` and mark the theme and device class. */
export function applyTheme(
  name: ThemeName,
  root: HTMLElement = document.documentElement,
  device: Device = "laptop",
): void {
  const vars: Record<string, string> = {};
  const over = device === "tablet" ? tokens.device.tablet : null;
  for (const [k, v] of Object.entries(tokens.theme[name])) vars[`--c-${k}`] = v;
  for (const [k, v] of Object.entries(tokens.space)) vars[`--s-${k}`] = v;
  for (const [k, v] of Object.entries({ ...tokens.font.size, ...over?.font.size }))
    if (typeof v === "string") vars[`--fs-${k}`] = v;
  for (const [k, v] of Object.entries(tokens.font.weight)) vars[`--fw-${k}`] = String(v);
  for (const [k, v] of Object.entries(tokens.font.leading)) vars[`--lh-${k}`] = String(v);
  for (const [k, v] of Object.entries({ ...tokens.size, ...over?.size }))
    if (typeof v === "string") vars[`--z-${k}`] = v;
  for (const [k, v] of Object.entries(tokens.size.wall))
    if (typeof v === "string" && !k.startsWith("$")) vars[`--zw-${k}`] = v;
  for (const [k, v] of Object.entries(tokens.motion)) vars[`--m-${k}`] = v;
  vars["--font-ui"] = tokens.font.family.ui;
  vars["--word-spacing"] = tokens.font["word-spacing"];
  for (const [k, v] of Object.entries(vars)) root.style.setProperty(k, v);
  // tablet-only sizes (drawer, alert card) must not linger after a switch back to laptop
  for (const k of Object.keys(tokens.device.tablet.size))
    if (!(`--z-${k}` in vars)) root.style.removeProperty(`--z-${k}`);
  root.dataset.theme = name;
  root.dataset.device = device;
  root.style.colorScheme = name;
}

/** A theme ink as deck.gl RGBA; `alpha` 0..1. */
export function ink(name: ThemeName, key: InkName, alpha = 1): RGBA {
  const hex = tokens.theme[name][key];
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255, Math.round(alpha * 255)];
}
