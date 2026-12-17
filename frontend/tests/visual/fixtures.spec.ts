import { expect, test } from "@playwright/test";
import type { components } from "../../src/api/schema";
import { openConsole } from "../openConsole";

for (const fixture of [
  "nominal",
  "stress_40",
  "stations_busy",
  "comm_blackout",
  "uav_failure",
  "empty",
  "disconnected",
]) {
  test(fixture, async ({ page }) => {
    await page.addInitScript("localStorage.setItem('uavsim.theme', 'dark')");
    // Freeze both clocks, retaining the disconnected fixture's 45 s data age.
    const now = Date.UTC(2026, 0, 1, 12);
    await page.clock.setFixedTime(now);
    await page.routeWebSocket(/\/stream\?fixture=/, (socket) => {
      socket.connectToServer().onMessage((message) => {
        const frame: components["schemas"]["Delta"] = JSON.parse(message.toString());
        const data = frame.state ?? frame.scalars;
        if (data) data.updated_wall_s = now / 1000 - (fixture === "disconnected" ? 45 : 0);
        socket.send(JSON.stringify(frame));
      });
    });
    await openConsole(page, `/?fixture=${fixture}`);
    await expect(page.locator(".mode-mark")).toHaveText("FIXTURE");
    await expect(page.getByTestId("map").locator("canvas")).toBeVisible();
    await expect(page).toHaveScreenshot(`${fixture}.png`);
  });
}
