import { expect, test } from "@playwright/test";
import { openConsole } from "../openConsole";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";

// Rendering budget (PRD 21.4 item 13): >= 5 FPS at 13 UAVs, >= 2 FPS at 40 UAVs / 200 tasks,
// initial load <= 3 s on localhost. Over a 10 s window it counts requestAnimationFrame
// callbacks (frames the page could paint), WebGL clear() calls (deck.gl redraw passes) and
// long tasks, and the stream messages that arrived. Results go to ../proof/perf/results.json.

const OUT = "../proof/perf";
const WINDOW_MS = 10_000;
const CASES = [
  { name: "nominal-live", url: "/mission", play: true, minFps: 5 },
  { name: "nominal-fixture", url: "/?fixture=nominal", play: false, minFps: 5 },
  { name: "stress_40", url: "/?fixture=stress_40", play: false, minFps: 2 },
] as const;

type Perf = { raf: number; clears: number; long: number[] };

for (const c of CASES)
  test(`${c.name}: frame rate and time to first state`, async ({ page }) => {
    await page.addInitScript(() => {
      const w = window as unknown as { __perf: Perf };
      w.__perf = { raf: 0, clears: 0, long: [] };
      const clear = WebGL2RenderingContext.prototype.clear;
      WebGL2RenderingContext.prototype.clear = function (mask: number) {
        w.__perf.clears++;
        return clear.call(this, mask);
      };
      new PerformanceObserver((l) =>
        l.getEntries().forEach((e) => w.__perf.long.push(e.duration)),
      ).observe({ type: "longtask", buffered: true });
      // the moment the first fleet row is in the DOM, in page time
      const t = w as unknown as { __first?: number; __canvas?: number };
      const mo = new MutationObserver(() => {
        if (!t.__first && document.querySelector('[data-testid="fleet-view"] tbody tr'))
          t.__first = performance.now();
        if (!t.__canvas && document.querySelector('[data-testid="map"] canvas'))
          t.__canvas = performance.now();
        if (t.__first && t.__canvas) mo.disconnect();
      });
      document.addEventListener("DOMContentLoaded", () =>
        mo.observe(document.body, { childList: true, subtree: true }),
      );
    });
    let messages = 0;
    page.on("websocket", (ws) => ws.on("framereceived", () => messages++));
    const t0 = Date.now();
    await openConsole(page, c.url);
    await expect(page.getByTestId("fleet-view").locator("tbody tr").first()).toBeVisible();
    await expect(page.getByTestId("map").locator("canvas")).toBeVisible();
    const wallMs = Date.now() - t0;
    // In-page time from navigation start to the first state on screen, without the test
    // runner's own overhead: the PRD budget is the page's load, not Playwright's.
    const [firstStateMs, mapCanvasMs, loadEventMs] = (
      await page.evaluate(() => {
        const t = window as unknown as { __first: number; __canvas: number };
        const nav = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming;
        return [t.__first, t.__canvas, nav.loadEventEnd];
      })
    ).map(Math.round);
    const play = page.getByTestId("controls").getByRole("button", { name: "Play", exact: true });
    if (c.play && (await play.isVisible())) await play.click(); // the live sim may already run
    // a selected UAV adds the course layers, the heaviest selection state
    await page.getByTestId("fleet-view").locator("tbody tr").first().getByRole("button").click();
    await page.evaluate(() => {
      const w = window as unknown as { __perf: Perf };
      w.__perf.raf = 0;
      w.__perf.clears = 0;
      w.__perf.long = [];
      const tick = () => {
        w.__perf.raf++;
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
    const m0 = messages;
    await page.waitForTimeout(WINDOW_MS);
    const p = await page.evaluate(() => (window as unknown as { __perf: Perf }).__perf);
    const s = WINDOW_MS / 1000;
    const result = {
      case: c.name,
      url: c.url,
      firstStateMs,
      mapCanvasMs,
      loadEventMs,
      firstStateWithRunnerMs: wallMs,
      fps: +(p.raf / s).toFixed(1),
      glClearsPerS: +(p.clears / s).toFixed(1),
      streamMsgsPerS: +((messages - m0) / s).toFixed(1),
      longTasks: p.long.length,
      longTaskMaxMs: Math.round(Math.max(0, ...p.long)),
      longTaskTotalMs: Math.round(p.long.reduce((a, b) => a + b, 0)),
    };
    mkdirSync(OUT, { recursive: true });
    const file = `${OUT}/${process.env.PERF_RESULTS ?? "results.json"}`;
    let all: Record<string, unknown> = {};
    try {
      all = JSON.parse(readFileSync(file, "utf8")) as Record<string, unknown>;
    } catch {
      // first case of the run
    }
    all[c.name] = result;
    writeFileSync(file, JSON.stringify(all, null, 2) + "\n");
    expect(result.fps).toBeGreaterThanOrEqual(c.minFps);
    expect(firstStateMs).toBeLessThanOrEqual(3000);
  });
