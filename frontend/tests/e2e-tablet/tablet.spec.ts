import { expect, test, type Page } from "@playwright/test";
import { openConsole } from "../openConsole";
import { mkdirSync, writeFileSync } from "node:fs";

// Field-tablet layout (PRD 21.3, 21.4 item 10, 8B.9 adapt): its own composition in both
// orientations, 44 px touch targets, alerts always visible, touch flows work.

const PROOF = "../proof/tablet";
const LANDSCAPE = { width: 1024, height: 768 };
const PORTRAIT = { width: 768, height: 1024 };
const LAPTOP = { width: 1366, height: 768 };
const TABS = ["Fleet", "Tasks", "Energy", "Replans", "Mission"];
const INTERACTIVE =
  'button, a[href], input, select, textarea, [role="tab"], tbody tr, [style*="cursor: pointer"]';

type Box = { what: string; w: number; h: number };

/** Every rendered interactive element's box (scrolled-away ones included). */
async function measure(page: Page): Promise<Box[]> {
  return page.locator(INTERACTIVE).evaluateAll((els) =>
    els
      .map((el) => {
        const r = el.getBoundingClientRect();
        const label =
          el.getAttribute("aria-label") ??
          el.getAttribute("data-uav") ??
          el.getAttribute("data-task") ??
          el.getAttribute("data-station") ??
          (el.textContent ?? "").trim().slice(0, 30);
        const type = el.getAttribute("type");
        const what = `${el.tagName.toLowerCase()}${type ? `[${type}]` : ""} ${label}`;
        return { what, w: Math.round(r.width * 10) / 10, h: Math.round(r.height * 10) / 10 };
      })
      .filter((b) => b.w > 0 && b.h > 0),
  );
}

async function open(page: Page, fixture: string, theme = "dark") {
  await page.addInitScript((t) => localStorage.setItem("uavsim.theme", t), theme);
  await openConsole(page, `/?fixture=${fixture}`);
  await expect(page.getByTestId("connection")).toContainText("stream open");
  await expect(page.getByTestId("fleet-view").locator("tbody tr").first()).toBeVisible();
}

/** Measure across every tab, the layers menu, the course card and the new-task form. */
async function measureAll(page: Page): Promise<Box[]> {
  const out: Box[] = [];
  for (const t of TABS) {
    await page.getByRole("tab", { name: new RegExp(t) }).tap();
    out.push(...(await measure(page)));
  }
  await page.getByRole("tab", { name: /Fleet/ }).tap();
  await page.getByTestId("fleet-view").locator("tbody tr").first().tap();
  await expect(page.getByTestId("course")).toBeVisible();
  out.push(...(await measure(page)));
  await page.getByRole("button", { name: "Close course" }).tap();
  await page.getByTestId("layer-toggles").getByRole("button", { name: "Layers" }).tap();
  out.push(...(await measure(page)));
  await page.getByTestId("layer-toggles").getByRole("button", { name: "Layers" }).tap();
  await page.getByTestId("map").getByRole("button", { name: "Add task" }).tap();
  out.push(...(await measure(page)));
  return out;
}

for (const [name, viewport] of [
  ["landscape", LANDSCAPE],
  ["portrait", PORTRAIT],
] as const) {
  test.describe(`tablet ${name}`, () => {
    test.use({ viewport, hasTouch: true });

    test("uses the tablet layout, not the laptop side column", async ({ page }) => {
      await open(page, "nominal");
      await expect(page.locator("html")).toHaveAttribute("data-device", "tablet");
      const cols = await page
        .getByTestId("console-root")
        .evaluate((el) => getComputedStyle(el).gridTemplateColumns);
      expect(cols).not.toContain("480px");
      const map = (await page.getByTestId("map").boundingBox())!;
      expect(map.width).toBeGreaterThan(viewport.width - 2); // map runs full width
      await expect(page.getByTestId("alerts")).toBeVisible();
      // alerts stay visible from every view
      for (const t of TABS) {
        await page.getByRole("tab", { name: new RegExp(t) }).tap();
        await expect(page.getByTestId("alerts")).toBeInViewport();
      }
    });

    test("every interactive element is at least 44 x 44 px", async ({ page }) => {
      await open(page, "nominal");
      const boxes = await measureAll(page);
      const small = boxes.filter((b) => b.w < 44 || b.h < 44);
      mkdirSync(PROOF, { recursive: true });
      writeFileSync(
        `${PROOF}/touch-targets-${name}.json`,
        JSON.stringify(
          { viewport, measured: boxes.length, under44: small, min: minOf(boxes), boxes },
          null,
          1,
        ),
      );
      expect(boxes.length).toBeGreaterThan(50);
      expect(small).toEqual([]);
    });

    test("tapping a fleet row opens the course card", async ({ page }) => {
      await open(page, "nominal");
      const row = page.getByTestId("fleet-view").locator("tbody tr").nth(2);
      const id = await row.getAttribute("data-uav");
      await row.tap();
      await expect(page.getByTestId("course")).toBeVisible();
      await expect(page.getByTestId("course")).toContainText(id!);
    });

    test("tapping the map in add-task mode fills the position", async ({ page }) => {
      await open(page, "nominal");
      await page.getByTestId("map").getByRole("button", { name: "Add task" }).tap();
      await expect(page.getByTestId("add-task")).toBeVisible();
      await page.waitForTimeout(500); // deck.gl picks up the resized map on the next frame
      const box = (await page.getByTestId("map").locator("canvas").boundingBox())!;
      // A finger tap lasts ~80 ms; touchscreen.tap() is instantaneous, which deck.gl's tap
      // recogniser (correctly) does not treat as a tap.
      const cdp = await page.context().newCDPSession(page);
      const point = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
      await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [point] });
      await page.waitForTimeout(80);
      await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
      const form = page.getByTestId("add-task");
      await expect(form.getByLabel("x m")).not.toHaveValue("");
      await expect(form.getByLabel("y m")).not.toHaveValue("");
    });

    test("the sheet grip snaps between tabs-only, half and full", async ({ page }) => {
      await open(page, "nominal");
      const sheet = page.locator(".sheet");
      await expect(sheet).toHaveAttribute("data-snap", "half");
      await page.getByTestId("sheet-grip").tap();
      await expect(sheet).toHaveAttribute("data-snap", "full");
      await page.getByTestId("sheet-grip").tap();
      await expect(sheet).toHaveAttribute("data-snap", "peek");
      await expect(page.getByRole("tab", { name: /Fleet/ })).toBeInViewport();
      // tapping the grip never selects what slides under the finger
      await expect(page.getByTestId("course")).toHaveCount(0);
      // dragging the grip up most of the screen snaps to full
      const g = (await page.getByTestId("sheet-grip").boundingBox())!;
      await page.mouse.move(g.x + g.width / 2, g.y + g.height / 2);
      await page.mouse.down();
      await page.mouse.move(g.x + g.width / 2, viewport.height * 0.2, { steps: 8 });
      await page.mouse.up();
      await expect(sheet).toHaveAttribute("data-snap", "full");
    });
  });
}

function minOf(boxes: Box[]) {
  return {
    w: Math.min(...boxes.map((b) => b.w)),
    h: Math.min(...boxes.map((b) => b.h)),
  };
}

test.describe("laptop anchor is unchanged", () => {
  test.use({ viewport: LAPTOP });
  test("keeps the 480 px side column", async ({ page }) => {
    await open(page, "nominal");
    await expect(page.locator("html")).toHaveAttribute("data-device", "laptop");
    const cols = await page
      .getByTestId("console-root")
      .evaluate((el) => getComputedStyle(el).gridTemplateColumns);
    expect(cols).toContain("480px");
  });
});

// Proof screenshots (proof/tablet/README.md).
const SHOTS = [
  { file: "tablet-landscape-dark", viewport: LANDSCAPE, theme: "dark", touch: true },
  { file: "tablet-landscape-light", viewport: LANDSCAPE, theme: "light", touch: true },
  { file: "tablet-portrait-dark", viewport: PORTRAIT, theme: "dark", touch: true },
  { file: "tablet-portrait-light", viewport: PORTRAIT, theme: "light", touch: true },
  { file: "laptop-1366-dark", viewport: LAPTOP, theme: "dark", touch: false },
] as const;
for (const s of SHOTS)
  test.describe(`proof ${s.file}`, () => {
    test.use({ viewport: s.viewport, hasTouch: s.touch });
    test("screenshot, nominal, UAV selected", async ({ page }) => {
      await open(page, "nominal", s.theme);
      const row = page.getByTestId("fleet-view").locator("tbody tr").nth(2);
      if (s.touch) await row.tap();
      else await row.click();
      await expect(page.getByTestId("course")).toBeVisible();
      await page.waitForTimeout(800); // map layers settle
      await page.screenshot({ path: `${PROOF}/${s.file}.png` });
    });
  });
for (const [file, viewport, theme] of [
  ["tablet-landscape-stress40-dark", LANDSCAPE, "dark"],
  ["tablet-landscape-stress40-light", LANDSCAPE, "light"],
  ["tablet-portrait-stress40-dark", PORTRAIT, "dark"],
] as const)
  test.describe(`proof ${file}`, () => {
    test.use({ viewport, hasTouch: true });
    test("screenshot, stress_40", async ({ page }) => {
      await open(page, "stress_40", theme);
      await page.waitForTimeout(800);
      await page.screenshot({ path: `${PROOF}/${file}.png` });
    });
  });
for (const [file, viewport, theme, tab] of [
  ["tablet-landscape-alerts-light", LANDSCAPE, "light", "Tasks"],
  ["tablet-portrait-alerts-dark", PORTRAIT, "dark", "Tasks"],
  ["tablet-portrait-energy-light", PORTRAIT, "light", "Energy"],
] as const)
  test.describe(`proof ${file}`, () => {
    test.use({ viewport, hasTouch: true });
    test("screenshot, uav_failure (open alerts)", async ({ page }) => {
      await open(page, "uav_failure", theme);
      await page.getByRole("tab", { name: new RegExp(tab) }).tap();
      await page.waitForTimeout(800);
      await page.screenshot({ path: `${PROOF}/${file}.png` });
    });
  });
test.describe("proof tablet energy view", () => {
  test.use({ viewport: LANDSCAPE, hasTouch: true });
  test("screenshot, energy tab, sheet full", async ({ page }) => {
    await open(page, "stations_busy", "light");
    await page.getByRole("tab", { name: /Energy/ }).tap();
    await page.getByTestId("sheet-grip").tap();
    await page.waitForTimeout(500);
    await page.screenshot({ path: `${PROOF}/tablet-landscape-energy-light.png` });
  });
});
