import { defineConfig } from "@playwright/test";

// Wall display layout (PRD 8B.9 adapt) at 2560x1440. Starts its own API (port 8300) and a
// preview built against it (port 4203). `PROOF=1` also writes the proof screenshots to
// ../proof/wall. `UAVSIM` overrides how the API is started (default: uv run uavsim).
const uavsim = process.env.UAVSIM ?? "uv run uavsim";

export default defineConfig({
  testDir: "tests/wall",
  use: {
    baseURL: "http://localhost:4203",
    viewport: { width: 2560, height: 1440 },
    colorScheme: "dark",
  },
  webServer: [
    {
      command:
        "VITE_API_URL=http://127.0.0.1:8300 npm run build && npx vite preview --port 4203 --strictPort",
      url: "http://localhost:4203",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      command: `cd .. && ${uavsim} dashboard --no-frontend --port 8300`,
      url: "http://127.0.0.1:8300/fixtures",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
});
