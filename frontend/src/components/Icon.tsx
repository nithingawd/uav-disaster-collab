// Authored icon set: one 24-unit grid, one stroke (set in design/console.css `.icon`).
const PATHS = {
  home: "m3 10 9-7 9 7M5 9v11h5v-6h4v6h5V9",
  compare: "M4 5h16M4 12h11M4 19h6",
  research: "M4 5h6a2 2 0 0 1 2 2v14a3 3 0 0 0-3-3H4zM20 5h-6a2 2 0 0 0-2 2m0 14a3 3 0 0 1 3-3h5V5",
  danger: "M12 3 2.5 20h19L12 3Zm0 6v5m0 3.2v.1",
  caution: "M12 2.5 21.5 12 12 21.5 2.5 12 12 2.5Zm0 5.5v5m0 3.2v.1",
  ok: "M4 12.5 9.5 18 20 6",
  play: "M7 4.5v15l12.5-7.5L7 4.5Z",
  pause: "M8 5v14M16 5v14",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  "sort-up": "M12 19V5m-6 6 6-6 6 6",
  chevron: "m6 9 6 6 6-6",
  layers: "M12 3 2.5 8 12 13l9.5-5L12 3ZM2.5 12.5 12 17.5l9.5-5M2.5 16.5 12 21.5l9.5-5",
  ground: "M12 3v12m-5-5 5 5 5-5M5 20h14",
  release: "M12 21V9m-5 5 5-5 5 5M5 4h14",
  undo: "M9 14 4 9l5-5M4 9h10.5a5.5 5.5 0 0 1 0 11H11",
  close: "M6 6l12 12M18 6 6 18",
  target: "M12 2v4m0 12v4M2 12h4m12 0h4M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10Z",
  route: "M5 16V6h14v12h-7m0-3-3 3 3 3M5 16a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z",
  sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm0-6v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5Z",
  film: "M4 4h16v16H4zM8 4v16M16 4v16M4 8h4m8 0h4M4 16h4m8 0h4M4 12h16",
  resize: "M7 9.5 12 4.5l5 5M7 14.5l5 5 5-5",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name, label }: { name: IconName; label?: string }) {
  return (
    <svg
      className="icon"
      viewBox="0 0 24 24"
      aria-hidden={label ? undefined : true}
      role={label ? "img" : undefined}
      aria-label={label}
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
