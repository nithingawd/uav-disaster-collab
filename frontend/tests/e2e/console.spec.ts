import { expect, test } from "@playwright/test";
import { openConsole } from "../openConsole";

// End-to-end on the console: real API, real stream, real WebGL map.

test("a fixture streams into every view and the map renders", async ({ page }) => {
  await openConsole(page, "/?fixture=nominal");
  await expect(page.getByTestId("connection")).toContainText("stream open");
  await expect(page.getByTestId("fleet-view").locator("tbody tr")).toHaveCount(13);
  await page.getByRole("tab", { name: /Tasks/ }).click();
  await expect(page.getByTestId("task-view").locator("tbody tr")).toHaveCount(40);
  await expect(page.getByTestId("map").locator("canvas")).toBeVisible();
});

test("a disconnected fixture is marked stale", async ({ page }) => {
  await openConsole(page, "/?fixture=disconnected");
  await expect(page.getByTestId("connection")).toContainText("Simulation disconnected");
  await expect(page.getByText(/Positions not live .*last data/)).toBeVisible();
  await expect(page.getByTestId("connection")).toHaveAttribute("data-stale", "true");
});

test("operator adds a task by clicking the map (US-01)", async ({ page }) => {
  await openConsole(page, "/");
  await expect(page.getByTestId("connection")).toContainText("stream open");
  // An added task arrives on the next sim tick, so the sim must be running.
  await page.getByTestId("controls").getByRole("button", { name: "Play" }).click();
  await page.getByTestId("map").getByRole("button", { name: "Add task" }).click();
  const map = page.getByTestId("map").locator("canvas");
  const box = (await map.boundingBox())!;
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  const form = page.getByTestId("add-task");
  await expect(form.getByLabel("x m")).not.toHaveValue("");
  await form.getByLabel("Priority").fill("5");
  await form.getByRole("button", { name: "Add task" }).click();
  await page.getByRole("tab", { name: /Tasks/ }).click();
  await expect(page.getByTestId("task-view")).toContainText(/OP-\d+/);
  const controls = page.getByTestId("controls");
  await controls.getByRole("button", { name: "Pause" }).click();
  await expect(controls.getByRole("button", { name: "Play", exact: true })).toBeVisible();
});

test("grounding a UAV asks for confirmation and can be undone (US-05)", async ({ page }) => {
  await openConsole(page, "/");
  await expect(page.getByTestId("fleet-view").locator("tbody tr").first()).toBeVisible();
  await page.getByTestId("fleet-view").locator("tbody tr").first().getByRole("button").click();
  page.once("dialog", (d) => void d.accept());
  await page.getByTestId("course").getByRole("button", { name: "Ground" }).click();
  await expect(page.getByTestId("fleet-view")).toContainText("GROUNDED");
  await page.getByTestId("pending").getByRole("button", { name: /Undo/ }).click();
  await expect(page.getByTestId("fleet-view")).not.toContainText("GROUNDED");
});
