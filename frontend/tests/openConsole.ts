import { expect, type Page } from "@playwright/test";

export async function openConsole(page: Page, url: string) {
  await page.goto(url);
  // The shell mounts before the first stream frame. Software WebGL can delay browser
  // automation during startup. The perf suite separately enforces the 3 s in-page budget.
  await expect(page.locator(".mode-mark")).toBeVisible({ timeout: 15_000 });
}
