import { expect, test } from "@playwright/test";

test("console shell loads", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("console-root")).toBeAttached();
});
