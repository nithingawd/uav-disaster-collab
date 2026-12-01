import { expect, test } from "@playwright/test";

// End-to-end on the unstyled 8A console: real API, real stream, real WebGL map.

test("a fixture streams into every view and the map renders", async ({ page }) => {
  await page.goto("/?fixture=nominal");
  await expect(page.getByTestId("connection")).toContainText("stream open");
  await expect(page.getByTestId("fleet-view").locator("tbody tr")).toHaveCount(13);
  await expect(page.getByTestId("task-view").locator("tbody tr")).toHaveCount(40);
  await expect(page.getByTestId("map").locator("canvas")).toBeVisible();
});

test("a disconnected fixture is marked stale", async ({ page }) => {
  await page.goto("/?fixture=disconnected");
  await expect(page.getByTestId("connection")).toHaveAttribute("data-stale", "true");
});

test("operator adds a task by clicking the map (US-01)", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("connection")).toContainText("stream open");
  // An added task arrives on the next sim tick, so the sim must be running.
  await page.getByTestId("controls").getByRole("button", { name: "Play" }).click();
  const form = page.getByTestId("add-task");
  await form.getByRole("button", { name: "Place on map" }).click();
  const map = page.getByTestId("map").locator("canvas");
  const box = (await map.boundingBox())!;
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await expect(form.getByLabel("x m")).not.toHaveValue("");
  await form.getByLabel("priority").fill("5");
  await form.getByRole("button", { name: "Add task" }).click();
  await expect(page.getByTestId("task-view")).toContainText(/OP-\d+/);
});

test("grounding a UAV asks for confirmation and can be undone (US-05)", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("fleet-view").locator("tbody tr").first()).toBeVisible();
  page.once("dialog", (d) => void d.accept());
  await page.getByTestId("fleet-view").getByRole("button", { name: "Ground" }).first().click();
  await expect(page.getByTestId("fleet-view")).toContainText("(grounded)");
  await page.getByTestId("pending").getByRole("button", { name: /Undo/ }).click();
  await expect(page.getByTestId("fleet-view")).not.toContainText("(grounded)");
});
