import { expect, test, type Page } from "@playwright/test";
import { openConsole } from "../openConsole";

// The command-centre wall layout at 2560 x 1440 (config default), dark theme.

async function open(page: Page, fixture: string) {
  await openConsole(page, `/?fixture=${fixture}`);
  await expect(page.getByTestId("connection")).toContainText("stream open");
}

test("the alert band runs across the top, above the map", async ({ page }) => {
  await open(page, "uav_failure");
  const band = page.getByTestId("wall-band");
  await expect(band).toBeVisible();
  await expect(band.getByTestId("alerts").locator(".alert").first()).toBeVisible();
  await expect(band.getByTestId("coverage")).toContainText("critical");
  const b = (await band.boundingBox())!;
  const m = (await page.getByTestId("map").boundingBox())!;
  expect(b.width).toBeGreaterThan(2500);
  expect(b.y + b.height).toBeLessThanOrEqual(m.y + 1);
  const more = band.getByRole("button", { name: /\+\d+ more/ });
  const control = (await more.boundingBox())!;
  expect(control.y + control.height).toBeLessThanOrEqual(m.y + 1);
  await more.click();
  await expect(band.getByRole("button", { name: "Show fewer alerts" })).toBeVisible();
});

for (const [fixture, n] of [
  ["nominal", 13],
  ["stress_40", 40],
] as const) {
  test(`the fleet strip shows all ${n} UAVs with SoC numbers, lowest first (${fixture})`, async ({
    page,
  }) => {
    await open(page, fixture);
    const cells = page.getByTestId("wall-fleet").locator("li");
    await expect(cells).toHaveCount(n);
    const socs = await page.getByTestId("wall-soc").allTextContents();
    const alive = socs.filter((s) => s !== "–").map((s) => Number(s.replace("%", "")));
    expect(alive.length).toBeGreaterThan(0);
    expect(alive).toEqual([...alive].sort((a, b) => a - b));
    // every cell is fully on screen, no scrolling needed
    for (const c of await cells.all()) await expect(c).toBeInViewport({ ratio: 1 });
  });
}

test("the wall layout differs from the laptop layout", async ({ page }) => {
  await open(page, "nominal");
  const wallSide = (await page.locator(".side").boundingBox())!;
  const wallFont = await page.locator(".console").evaluate((e) => getComputedStyle(e).fontSize);
  await expect(page.locator(".side").getByTestId("alerts")).toHaveCount(0);

  await page.setViewportSize({ width: 1366, height: 768 });
  await expect(page.getByTestId("wall-band")).toHaveCount(0);
  await expect(page.getByTestId("wall-fleet")).toHaveCount(0);
  await expect(page.locator(".side").getByTestId("alerts")).toBeVisible();
  const lapSide = (await page.locator(".side").boundingBox())!;
  const lapFont = await page.locator(".console").evaluate((e) => getComputedStyle(e).fontSize);
  expect(wallSide.width).toBeGreaterThan(lapSide.width);
  expect(parseFloat(wallFont)).toBeGreaterThan(parseFloat(lapFont));
});

test("proof screenshots", async ({ page }) => {
  test.skip(!process.env.PROOF, "set PROOF=1 to write proof/wall screenshots");
  test.setTimeout(120_000);
  for (const [w, h] of [
    [2560, 1440],
    [3840, 2160],
  ]) {
    await page.setViewportSize({ width: w, height: h });
    for (const fixture of ["nominal", "stress_40", "uav_failure"]) {
      await open(page, fixture);
      await page.waitForTimeout(1500); // map tiles and fonts settle
      await page.screenshot({ path: `../proof/wall/${fixture}-${w}x${h}-dark.png` });
    }
  }
});
