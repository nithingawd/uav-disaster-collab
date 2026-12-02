// Headless driver for `uavsim replay <run> --export mp4`: opens the built console (already in
// replay mode), presses Export MP4 and saves the download. The video is rendered by the same
// replay view and encoder a user gets in the browser (PRD 9.12 "Animation export").
// Usage: node scripts/export-replay.mjs <console url> <out.mp4>
import { chromium } from "@playwright/test";

const [, , url, out] = process.argv;
if (!url || !out) {
  console.error("usage: export-replay.mjs <console url> <out.mp4>");
  process.exit(2);
}
const browser = await chromium.launch();
try {
  const page = await browser.newPage({
    viewport: { width: 1600, height: 900 },
    acceptDownloads: true,
  });
  await page.goto(url);
  await page.locator(".mode-mark", { hasText: "REPLAY" }).waitFor({ timeout: 60_000 });
  const download = page.waitForEvent("download", { timeout: 30 * 60_000 });
  await page.getByRole("button", { name: "Export MP4" }).click();
  let last = "";
  const tick = setInterval(async () => {
    const t = await page
      .getByTestId("export-progress")
      .innerText()
      .catch(() => "");
    const m = t.match(/\d+ %/)?.[0];
    if (m && m !== last) console.log(`exporting ${(last = m)}`);
  }, 2000);
  const failed = page
    .locator(".error[role=alert]")
    .waitFor({ timeout: 30 * 60_000 })
    .then(async () => {
      throw new Error(await page.locator(".error[role=alert]").innerText());
    });
  const dl = await Promise.race([download, failed]).finally(() => clearInterval(tick));
  await dl.saveAs(out);
  console.log(`wrote ${out}`);
} finally {
  await browser.close();
}
