import { defineConfig } from "@playwright/test";

// Rendering budget (PRD 21.4 item 13) on its own ports (API 8500, preview 4223), one worker
// so runs do not compete for the GPU. `UAVSIM` overrides how the API is started.
const uavsim = process.env.UAVSIM ?? "uv run uavsim";

export default defineConfig({
  testDir: "tests/perf",
  workers: 1,
  timeout: 90_000,
  use: { baseURL: "http://127.0.0.1:4223", viewport: { width: 1366, height: 768 } },
  webServer: [
    {
      command:
        "VITE_API_URL=http://127.0.0.1:8500 npm run build && npx vite preview --host 127.0.0.1 --port 4223 --strictPort",
      url: "http://127.0.0.1:4223",
      reuseExistingServer: true,
    },
    {
      command: `cd .. && ${uavsim} dashboard --no-frontend --port 8500`,
      url: "http://127.0.0.1:8500/fixtures",
      reuseExistingServer: true,
      timeout: 120_000,
    },
  ],
});
