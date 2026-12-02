import { defineConfig } from "@playwright/test";

// Wall display layout (PRD 8B.9 adapt): run against an already-built preview and API,
//   API:     uavsim dashboard --no-frontend --port 8300
//   preview: VITE_API_URL=http://127.0.0.1:8300 npm run build && npx vite preview --port 4203
// `PROOF=1` also writes the proof screenshots to ../proof/wall.
export default defineConfig({
  testDir: "tests/wall",
  use: {
    baseURL: "http://localhost:4203",
    viewport: { width: 2560, height: 1440 },
    colorScheme: "dark",
  },
});
