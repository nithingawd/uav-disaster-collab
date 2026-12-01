// Decode an MP4 in Chromium and save four frames (start, 1/3, 2/3, end) as one PNG.
// Proof tool for the replay export: `node scripts/mp4-contact-sheet.mjs in.mp4 out.png`.
import { chromium } from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";

const [, , mp4, out] = process.argv;
const browser = await chromium.launch();
const page = await browser.newPage();
const data = await page.evaluate(async (b64) => {
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const v = document.createElement("video");
  v.muted = true;
  v.src = URL.createObjectURL(new Blob([bytes], { type: "video/mp4" }));
  await new Promise((r) => (v.onloadeddata = r));
  const c = document.createElement("canvas");
  c.width = v.videoWidth;
  c.height = v.videoHeight;
  const ctx = c.getContext("2d");
  const ts = [0, v.duration / 3, (2 * v.duration) / 3, v.duration - 0.05];
  for (let i = 0; i < 4; i++) {
    v.currentTime = ts[i];
    await new Promise((r) => (v.onseeked = r));
    ctx.drawImage(
      v,
      (i % 2) * (c.width / 2),
      Math.floor(i / 2) * (c.height / 2),
      c.width / 2,
      c.height / 2,
    );
  }
  return c.toDataURL("image/png");
}, readFileSync(mp4).toString("base64"));
writeFileSync(out, Buffer.from(data.split(",")[1], "base64"));
await browser.close();
