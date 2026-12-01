import { defineConfig } from "@playwright/test";

// `UAVSIM` overrides how the API is started (default: through uv, as in CLAUDE.md).
const uavsim = process.env.UAVSIM ?? "uv run uavsim";

export default defineConfig({
  testDir: "tests/e2e",
  use: { baseURL: "http://localhost:4173" },
  webServer: [
    {
      command: "npm run build && npm run preview -- --port 4173 --strictPort",
      url: "http://localhost:4173",
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `cd .. && ${uavsim} dashboard --no-frontend --port 8000`,
      url: "http://127.0.0.1:8000/fixtures",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
});
