import { expect, test } from "@playwright/test";

test("Home links to the workspace destinations above the fold", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "UAV Ops Console" })).toBeVisible();
  const backdrop = page.locator("video.workspace-backdrop");
  await expect(backdrop).toHaveCount(0);
  const navigation = page.getByRole("navigation", { name: "Workspace" });
  for (const [label, route] of [
    ["Builder", "/builder"],
    ["Mission Control", "/mission"],
    ["Compare", "/compare"],
    ["History", "/history"],
    ["Research", "/research"],
  ]) {
    const link = navigation.getByRole("link", { name: label, exact: true });
    await expect(link).toBeInViewport();
    await expect(link).toHaveAttribute("href", route);
  }
  await expect(navigation.getByRole("link", { name: "Wall Display" })).toHaveCount(0);
  const openBuilder = page.getByRole("link", { name: "Open Scenario Builder" });
  await expect(openBuilder).toHaveCSS("background-color", "rgb(201, 155, 102)");
  await expect(openBuilder).toHaveCSS("border-radius", "999px");
  await openBuilder.click();
  await expect(page).toHaveURL(/\/builder$/);
  await expect(page.getByRole("heading", { name: "Scenario Builder" })).toBeVisible();
  for (const name of ["Start live mission", "Save scenario", "Add job on map", "Reset view"]) {
    const button = page.getByRole("button", { name, exact: true });
    await expect(button).toHaveCSS("background-color", "rgb(201, 155, 102)");
    await expect(button).toHaveCSS("border-radius", "999px");
  }
  const workspaceNav = page.locator("header.workspace-header").getByRole("navigation");
  await expect(workspaceNav.getByRole("link", { name: "Builder" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(workspaceNav.locator("svg")).toHaveCount(0);
  await expect(backdrop).toBeVisible();
  await expect(backdrop).toHaveAttribute("src", /novaday.*\.mp4$/);
  await page.goBack();
  await expect(navigation.getByRole("link", { name: "Builder" })).toBeInViewport();
  await expect(backdrop).toHaveCount(0);
});
