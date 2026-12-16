import { expect, test } from "@playwright/test";

test("Home opens without autoplay and Builder places an emergency on the scenario map", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "UAV Ops Console" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open saved run" })).toBeVisible();
  await page.getByLabel("Scenario template").selectOption("blank");
  await page.getByRole("link", { name: "New mission" }).click();
  await expect(page.getByRole("heading", { name: "Scenario Builder" })).toBeVisible();
  await page.getByLabel("Mission name").fill("Examiner workload");
  await page.getByRole("button", { name: "Add job on map" }).click();
  await page.getByRole("button", { name: "Reset view" }).click();
  await expect(page.getByRole("combobox", { name: "Job (0)", exact: true })).toBeVisible();
  await page.getByRole("region", { name: "Scenario map" }).locator("canvas").click();
  await expect(page.getByLabel("Priority", { exact: true })).toHaveValue("5");
  await expect(page.getByLabel("Easting (m)", { exact: true })).not.toHaveValue("0");
  await page.reload();
  await expect(page.getByLabel("Mission name")).toHaveValue("Examiner workload");
  await expect(page.getByRole("combobox", { name: "Job (1)", exact: true })).toBeVisible();
});

for (const [url, mapName] of [
  ["/?fixture=nominal", "Map"],
  ["/builder?template=blank", "Scenario map"],
]) {
  test(`Reset view restores the default framing of the ${mapName}`, async ({ page }) => {
    await page.goto(url);
    const map = page.getByRole("region", { name: mapName, exact: true });
    const canvas = map.locator("canvas");
    const reset = map.getByRole("button", { name: "Reset view" });
    const builder = mapName === "Scenario map";
    await expect(reset).toBeVisible();
    if (!builder) await expect(map.getByText("1 km grid")).toBeVisible();
    const bounds = (await canvas.boundingBox())!;
    const position = { x: Math.round(bounds.width * 0.58), y: Math.round(bounds.height * 0.56) };
    const arm = builder
      ? page.getByRole("button", { name: "Add job on map", exact: true })
      : map.getByRole("button", { name: "Add task", exact: true });
    const fields = builder ? page : page.getByTestId("add-task");
    const easting = fields.getByLabel(builder ? "Easting (m)" : "x m", { exact: true });
    const northing = fields.getByLabel(builder ? "Northing (m)" : "y m", { exact: true });
    const coordinatesAtPoint = async () => {
      await arm.click();
      await canvas.click({ position });
      return [Number(await easting.inputValue()), Number(await northing.inputValue())] as const;
    };

    const [east, north] = await coordinatesAtPoint();
    const displacement = ([x, y]: readonly [number, number]) => Math.hypot(x - east, y - north);
    // Zoom around a different point so both the zoom and the centre change.
    await canvas.hover({ position: { x: position.x - 40, y: position.y - 40 } });
    await page.mouse.wheel(0, -550);
    expect(displacement(await coordinatesAtPoint())).toBeGreaterThan(100);
    await reset.focus();
    await page.keyboard.press("Enter");
    // Allow for click-coordinate rounding when the page scrolls to the job fields.
    expect(displacement(await coordinatesAtPoint())).toBeLessThan(30);
  });
}
