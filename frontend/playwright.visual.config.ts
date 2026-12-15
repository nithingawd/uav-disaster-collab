import { defineConfig } from "@playwright/test";
import consoleConfig from "./playwright.config";

export default defineConfig({
  ...consoleConfig,
  testDir: "tests/visual",
  workers: 1,
  use: { ...consoleConfig.use, timezoneId: "UTC", viewport: { width: 1366, height: 768 } },
});
