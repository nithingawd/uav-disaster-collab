// One canvas atlas for the map: fill patterns (ISOM-style area screens) and marker shapes.
// Every cell is a white alpha mask; deck.gl tints it with the token ink of the feature.
const CELL = 32;

export const PATTERNS = ["marsh", "stipple", "hatch", "cross"] as const;
export type PatternName = (typeof PATTERNS)[number];
export const SHAPES = [
  "circle",
  "square",
  "diamond",
  "hexagon",
  "square-ring",
  "triangle",
  "ring-dashed",
] as const;
export type ShapeName = (typeof SHAPES)[number];

export interface AtlasCell {
  x: number;
  y: number;
  width: number;
  height: number;
  mask: boolean;
}

export interface Atlas {
  canvas: HTMLCanvasElement;
  patterns: Record<PatternName, AtlasCell>;
  shapes: Record<ShapeName, AtlasCell>;
}

function cell(col: number, row: number): AtlasCell {
  return { x: col * CELL, y: row * CELL, width: CELL, height: CELL, mask: true };
}

function drawPattern(g: CanvasRenderingContext2D, name: PatternName, x: number, y: number): void {
  g.save();
  g.translate(x, y);
  g.beginPath();
  g.rect(0, 0, CELL, CELL);
  g.clip();
  g.fillStyle = g.strokeStyle = "#fff";
  g.lineWidth = 2;
  if (name === "marsh") {
    // ISOM marsh: horizontal ruling
    for (let i = 4; i < CELL; i += 8) g.fillRect(0, i, CELL, 2);
  } else if (name === "stipple") {
    for (let i = 0; i < CELL; i += 8)
      for (let j = 0; j < CELL; j += 8) g.fillRect(i + ((j / 8) % 2) * 4, j + 2, 2, 2);
  } else {
    const step = 8;
    g.beginPath();
    for (let i = -CELL; i < CELL * 2; i += step) {
      g.moveTo(i, 0);
      g.lineTo(i + CELL, CELL);
      if (name === "cross") {
        g.moveTo(i + CELL, 0);
        g.lineTo(i, CELL);
      }
    }
    g.stroke();
  }
  g.restore();
}

function drawShape(g: CanvasRenderingContext2D, name: ShapeName, x: number, y: number): void {
  const c = CELL / 2;
  const r = c - 3;
  g.save();
  g.translate(x + c, y + c);
  g.fillStyle = g.strokeStyle = "#fff";
  g.beginPath();
  if (name === "circle" || name === "ring-dashed") g.arc(0, 0, r, 0, Math.PI * 2);
  else if (name === "square" || name === "square-ring")
    g.rect(-r + 1, -r + 1, 2 * r - 2, 2 * r - 2);
  else if (name === "diamond") {
    g.moveTo(0, -r);
    g.lineTo(r, 0);
    g.lineTo(0, r);
    g.lineTo(-r, 0);
  } else if (name === "triangle") {
    g.moveTo(0, -r);
    g.lineTo(r, r * 0.8);
    g.lineTo(-r, r * 0.8);
  } else {
    for (let k = 0; k < 6; k++) {
      const a = (Math.PI / 3) * k;
      g.lineTo(Math.cos(a) * r, Math.sin(a) * r);
    }
  }
  g.closePath();
  if (name === "square-ring" || name === "ring-dashed") {
    g.lineWidth = 3;
    // "at risk" (deadline or reserve): a broken ring, so the state never rests on colour
    if (name === "ring-dashed") g.setLineDash([5, 4]);
    g.stroke();
  } else g.fill();
  g.restore();
}

let cached: Atlas | null | undefined;

/** The atlas, or null where no 2D canvas exists (tests). */
export function getAtlas(): Atlas | null {
  if (cached !== undefined) return cached;
  const canvas = typeof document !== "undefined" ? document.createElement("canvas") : null;
  const g = canvas?.getContext?.("2d") ?? null;
  if (!canvas || !g) return (cached = null);
  canvas.width = CELL * Math.max(PATTERNS.length, SHAPES.length);
  canvas.height = CELL * 2;
  const patterns = {} as Record<PatternName, AtlasCell>;
  PATTERNS.forEach((p, i) => {
    drawPattern(g, p, i * CELL, 0);
    patterns[p] = cell(i, 0);
  });
  const shapes = {} as Record<ShapeName, AtlasCell>;
  SHAPES.forEach((s, i) => {
    drawShape(g, s, i * CELL, CELL);
    shapes[s] = cell(i, 1);
  });
  return (cached = { canvas, patterns, shapes });
}

/** Marker shape per UAV class (shape carries class; colour never alone). */
export function classShape(cls: string): ShapeName {
  const c = cls.toUpperCase();
  if (c.startsWith("HEAVY")) return "square";
  if (c.startsWith("VTOL")) return "diamond";
  if (c.startsWith("RELAY")) return "hexagon";
  return "circle";
}
