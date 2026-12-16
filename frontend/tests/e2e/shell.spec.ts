import { expect, test } from "@playwright/test";

test("console shell loads", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "UAV Ops Console" })).toBeVisible();
});
