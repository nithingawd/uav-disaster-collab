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
  test.setTimeout(60_000);
  await openConsole(page, "/mission");
  await expect(page.getByTestId("connection")).toContainText("stream open");
  await page.getByTestId("map").getByRole("button", { name: "Add task" }).click();
  const map = page.getByTestId("map").locator("canvas");
  const box = (await map.boundingBox())!;
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  const form = page.getByTestId("add-task");
  await expect(form.getByLabel("x m")).not.toHaveValue("");
  await form.getByLabel("Priority").fill("5");
  const created = page.waitForResponse(
    (r) => r.url().endsWith("/tasks") && r.request().method() === "POST",
  );
  await form.getByRole("button", { name: "Add task" }).click();
  const response = await created;
  expect(response.status()).toBe(201);
  const { id } = await response.json();
  await expect(page.getByTestId("pending")).toContainText(`Task ${id} submitted`);
  const tasksTab = page.getByRole("tab", { name: /Tasks/ });
  await tasksTab.click();
  await expect(tasksTab).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  const controls = page.getByTestId("controls");
  // The first tick releases the queued task and can compile the route planner on cold CI runners.
  await controls.getByRole("button", { name: "Play", exact: true }).click();
  await expect(page.getByTestId("task-view").getByText(id, { exact: true })).toBeVisible({
    timeout: 30_000,
  });
  await expect(page.getByTestId("pending")).not.toContainText(id);
  await controls.getByRole("button", { name: "Pause" }).click();
  await expect(controls.getByRole("button", { name: "Play", exact: true })).toBeVisible();
  const task = page.getByTestId("task-view").getByRole("button", { name: id, exact: true });
  await expect(task).toHaveCSS("border-radius", "0px");
  await task.click();
  await expect(task.locator("xpath=ancestor::tr")).toHaveAttribute("aria-selected", "true");
});

test("grounding a UAV asks for confirmation and can be undone (US-05)", async ({ page }) => {
  await openConsole(page, "/mission");
  await expect(page.getByTestId("fleet-view").locator("tbody tr").first()).toBeVisible();
  await page.getByTestId("fleet-view").locator("tbody tr").first().getByRole("button").click();
  page.once("dialog", (d) => void d.accept());
  await page.getByTestId("course").getByRole("button", { name: "Ground" }).click();
  await expect(page.getByTestId("fleet-view")).toContainText("GROUNDED");
  await page.getByTestId("pending").getByRole("button", { name: /Undo/ }).click();
  await expect(page.getByTestId("fleet-view")).not.toContainText("GROUNDED");
});
