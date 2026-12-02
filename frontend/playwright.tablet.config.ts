import { defineConfig } from "@playwright/test";

// Field-tablet layout (8B.9 adapt). Own ports so it can run beside the default config.
const uavsim = process.env.UAVSIM ?? "uv run uavsim";

export default defineConfig({
  testDir: "tests/e2e-tablet",
  use: { baseURL: "http://localhost:4193" },
  // WebGL map per page: few workers and a longer timeout keep it stable on a shared machine
  workers: 2,
  timeout: 60_000,
  webServer: [
    {
      command:
        "VITE_API_URL=http://127.0.0.1:8200 npm run build && npx vite preview --port 4193 --strictPort",
      url: "http://localhost:4193",
      reuseExistingServer: true,
    },
    {
      command: `cd .. && ${uavsim} dashboard --no-frontend --port 8200`,
      url: "http://127.0.0.1:8200/fixtures",
      reuseExistingServer: true,
      timeout: 120_000,
    },
  ],
});
