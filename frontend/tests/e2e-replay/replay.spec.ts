import { expect, test, type Page } from "@playwright/test";
import { openConsole } from "../openConsole";
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

// 8B.13: a saved run replays as an animation in the page, and exports as a playable MP4.
// `REPLAY_PROOF=<dir>` also writes the screenshots and the MP4 there (proof/replay/).
const proof = process.env.REPLAY_PROOF;
test.describe.configure({ mode: "serial" });

/** The run picker, Load and Export MP4 live in the top bar's Replay menu. */
async function openReplayMenu(page: Page) {
  const menu = page.getByTestId("controls").getByRole("button", { name: "Saved runs" });
  if ((await menu.getAttribute("aria-expanded")) !== "true") await menu.click();
}

async function loadRun(page: Page) {
  await openConsole(page, "/");
  await expect(page.getByTestId("connection")).toContainText("stream open");
  await openReplayMenu(page);
  const pick = page.getByLabel("Saved run to replay");
  await expect(pick.locator("option")).not.toHaveCount(1);
  await pick.selectOption({ index: 1 });
  page.once("dialog", (d) => void d.accept()); // leaving the live session is confirmed
  const loaded = page.waitForResponse((r) => r.url().endsWith("/sim/control") && r.ok());
  await page.getByTestId("controls").getByRole("button", { name: "Load" }).click();
  await loaded;
  await expect(page.locator(".mode-mark")).toHaveText("REPLAY");
  await expect(page.locator(".topbar .met")).toHaveText("T+00:00:00");
}

const met = (page: Page) => page.locator(".topbar .met").innerText();

/** Box sizes and types of an MP4's top level, plus the movie header duration in seconds. */
function mp4Info(buf: Buffer): { boxes: string[]; durationS: number } {
  const boxes: string[] = [];
  let durationS = 0;
  for (let o = 0; o + 8 <= buf.length;) {
    const size = buf.readUInt32BE(o);
    const type = buf.toString("latin1", o + 4, o + 8);
    boxes.push(type);
    if (type === "moov") {
      const m = buf.indexOf("mvhd", o, "latin1");
      const v = buf[m + 4];
      const ts = v === 1 ? buf.readUInt32BE(m + 24) : buf.readUInt32BE(m + 16);
      const du = v === 1 ? Number(buf.readBigUInt64BE(m + 28)) : buf.readUInt32BE(m + 20);
      durationS = du / ts;
    }
    if (size < 8) break;
    o += size;
  }
  return { boxes, durationS };
}

test("a saved run replays as an animation with play and pause", async ({ page }) => {
  await loadRun(page);
  const map = page.getByTestId("map").locator("canvas");
  await page.getByTestId("controls").getByRole("button", { name: "Play" }).click();
  await page.waitForTimeout(1500);
  const t1 = await met(page);
  const shot1 = await map.screenshot();
  await expect.poll(() => met(page), { timeout: 15_000 }).not.toBe(t1);
  await page.waitForTimeout(3000);
  const shot2 = await map.screenshot();
  const t2 = await met(page);
  expect(t2 > t1).toBe(true); // T+hh:mm:ss compares in time order
  expect(shot1.equals(shot2)).toBe(false);
  if (proof) {
    mkdirSync(proof, { recursive: true });
    await page.screenshot({ path: join(proof, "replay-1.png") });
  }
  await page.waitForTimeout(6000);
  if (proof) await page.screenshot({ path: join(proof, "replay-2.png") });
  await page.getByTestId("controls").getByRole("button", { name: "Pause" }).click();
  await expect(page.getByTestId("controls").getByRole("button", { name: "Play" })).toBeVisible();
  await page.waitForTimeout(500); // the last in-flight stream message
  const paused = await met(page);
  await page.waitForTimeout(1500);
  expect(await met(page)).toBe(paused);
});

test("Export MP4 downloads a video that plays to the end in Chromium", async ({ page }) => {
  await loadRun(page);
  const download = page.waitForEvent("download", { timeout: 340_000 });
  await openReplayMenu(page);
  await page.getByTestId("controls").getByRole("button", { name: "Export MP4" }).click();
  await expect(page.getByTestId("export-progress")).toBeVisible();
  const dl = await download;
  expect(dl.suggestedFilename()).toMatch(/^replay-.+\.mp4$/);
  const file = test.info().outputPath("replay.mp4");
  await dl.saveAs(file);
  const buf = readFileSync(file);
  const { boxes, durationS } = mp4Info(buf);
  expect(boxes[0]).toBe("ftyp");
  expect(boxes).toContain("moov");
  expect(durationS).toBeGreaterThan(0);

  await page.route("**/__replay.mp4", (r) =>
    r.fulfill({ body: buf, contentType: "video/mp4", headers: { "accept-ranges": "none" } }),
  );
  const played = await page.evaluate(async () => {
    const v = document.createElement("video");
    v.muted = true;
    v.src = "/__replay.mp4";
    document.body.append(v);
    await new Promise((res, rej) => {
      v.onloadedmetadata = res;
      v.onerror = () => rej(new Error(`video error ${v.error?.code} ${v.error?.message}`));
    });
    const out = { duration: v.duration, width: v.videoWidth, height: v.videoHeight, ended: false };
    v.playbackRate = 4;
    await v.play();
    await new Promise((res) => (v.onended = res));
    out.ended = v.ended;
    return { ...out, at: v.currentTime };
  });
  expect(played.duration).toBeGreaterThan(0);
  expect(played.width).toBeGreaterThan(0);
  expect(played.ended).toBe(true);
  if (proof) {
    copyFileSync(file, join(proof, "replay.mp4"));
    writeFileSync(
      join(proof, "checks.json"),
      JSON.stringify(
        { bytes: buf.length, boxes, mvhdDurationS: durationS, chromium: played },
        null,
        2,
      ),
    );
  }
});
