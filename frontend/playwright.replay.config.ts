import { defineConfig } from "@playwright/test";

// Replay + MP4 export e2e (8B.13) on its own ports (API 8100, preview 4183).
// `UAVSIM` overrides how the API is started; `REPLAY_RUNS` points at a folder of saved runs.
const uavsim = process.env.UAVSIM ?? "uv run uavsim";
const runs = process.env.REPLAY_RUNS ?? "runs";

export default defineConfig({
  testDir: "tests/e2e-replay",
  timeout: 360_000,
  use: { baseURL: "http://127.0.0.1:4183", acceptDownloads: true },
  webServer: [
    {
      command:
        "VITE_API_URL=http://127.0.0.1:8100 npm run build && npx vite preview --host 127.0.0.1 --port 4183 --strictPort",
      url: "http://127.0.0.1:4183",
      reuseExistingServer: true,
    },
    {
      command: `cd .. && ${uavsim} dashboard --no-frontend --port 8100 --runs-dir ${runs}`,
      url: "http://127.0.0.1:8100/fixtures",
      reuseExistingServer: true,
      timeout: 120_000,
    },
  ],
});
