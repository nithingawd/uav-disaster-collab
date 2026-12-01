// MP4 export of a mission replay (PRD 9.12 "Animation export", 8B.13), rendered from the
// console's own replay view: each frame seeks the replay session, draws the state through the
// real map, and composites the deck.gl canvas with a mode/clock band in the token inks.
// Encoding: WebCodecs (H.264, else VP9) into an MP4 via mp4-muxer; MediaRecorder MP4 last.
import { ArrayBufferTarget, Muxer } from "mp4-muxer";
import { api, type State } from "../api/client";
import tokens from "../design/tokens.json";
import { ink, type InkName, type ThemeName } from "../design/theme";
import { connect, disconnect, getSnapshot, setSnapshot } from "../state/store";
import { met } from "../views/format";

const X = tokens.size.export;
export const VIDEO = { seconds: 12, fps: 15, bitrate: 4_000_000 };

/** Mission times of each video frame: the whole mission, first and last instant included. */
export function frameTimes(durationS: number, seconds = VIDEO.seconds, fps = VIDEO.fps): number[] {
  const n = Math.max(2, Math.round(seconds * fps));
  return Array.from({ length: n }, (_, i) => (durationS * i) / (n - 1));
}

/** `replay-<run id>.mp4`, safe for every file system. */
export function exportFilename(runId: string | null | undefined): string {
  const stem = (runId ?? "mission").replace(/[^A-Za-z0-9._-]+/g, "_").slice(0, 120);
  return `replay-${stem}.mp4`;
}

// --- render sync: MapView reports each deck.gl redraw -----------------------------------

let waiters: (() => void)[] = [];
export function notifyRendered(): void {
  const w = waiters;
  waiters = [];
  w.forEach((f) => f());
}
function nextRender(timeoutMs: number): Promise<void> {
  return new Promise((res) => {
    waiters.push(res);
    setTimeout(res, timeoutMs); // an unchanged frame does not redraw
  });
}

// --- compositing --------------------------------------------------------------------------

const css = (theme: ThemeName, k: InkName, a = 1) => {
  const [r, g, b, al] = ink(theme, k, a);
  return `rgba(${r},${g},${b},${al / 255})`;
};
const font = (weight: number, px: number) => `${weight} ${px}px ${tokens.font.family.ui}`;

/** One video frame: the map canvas fitted below a band with the REPLAY mark and clock. */
export function drawFrame(
  ctx: CanvasRenderingContext2D,
  map: HTMLCanvasElement,
  state: State,
  theme: ThemeName,
): void {
  const { width: W, height: H } = ctx.canvas;
  const band = X["band-px"];
  const pad = X["pad-px"];
  const w = tokens.font.weight;
  ctx.fillStyle = css(theme, "map-ground");
  ctx.fillRect(0, 0, W, H);
  // map: contain-fit under the band
  const s = Math.min(W / map.width, (H - band) / map.height);
  const mw = map.width * s;
  const mh = map.height * s;
  ctx.drawImage(map, (W - mw) / 2, band + (H - band - mh) / 2, mw, mh);
  // band
  ctx.fillStyle = css(theme, "surface-raised");
  ctx.fillRect(0, 0, W, band);
  ctx.fillStyle = css(theme, "rule");
  ctx.fillRect(0, band - X["rule-px"] / 2, W, X["rule-px"] / 2);
  ctx.textBaseline = "middle";
  const mid = band / 2;
  // mode mark: dashed outline + text, as in the top bar (live vs replay not by colour alone)
  ctx.font = font(w.bold, X["mark-px"]);
  const label = "REPLAY";
  const mw2 = ctx.measureText(label).width + 2 * pad * 0.6;
  ctx.strokeStyle = css(theme, "ink");
  ctx.lineWidth = X["rule-px"];
  ctx.setLineDash(X.dash);
  ctx.strokeRect(pad, mid - X["mark-h-px"] / 2, mw2, X["mark-h-px"]);
  ctx.setLineDash([]);
  ctx.fillStyle = css(theme, "ink");
  ctx.fillText(label, pad + pad * 0.6, mid);
  // mission clock
  let x = pad + mw2 + pad;
  ctx.font = font(w.bold, X["met-px"]);
  const clock = met(state.clock.t);
  ctx.fillText(clock, x, mid);
  x += ctx.measureText(clock).width + pad;
  ctx.font = font(w.regular, X["text-px"]);
  ctx.fillStyle = css(theme, "ink-2");
  ctx.fillText(`of ${met(state.clock.duration_s)}`, x, mid);
  ctx.textAlign = "right";
  ctx.fillText(`${state.scenario} · ${state.algorithm} · ${state.coordination_mode}`, W - pad, mid);
  ctx.textAlign = "left";
  // mission progress along the band's foot
  const frac = state.clock.duration_s > 0 ? state.clock.t / state.clock.duration_s : 0;
  ctx.fillStyle = css(theme, "ink");
  ctx.fillRect(0, band - X["progress-px"], W * Math.min(1, frac), X["progress-px"]);
}

// --- encoders -----------------------------------------------------------------------------

export interface FrameSink {
  readonly label: string;
  add(canvas: HTMLCanvasElement, i: number): Promise<void>;
  finish(): Promise<Blob>;
  close(): void;
}

const CODECS = [
  { codec: "avc1.640028", muxer: "avc" as const, label: "H.264 (WebCodecs)" },
  { codec: "vp09.00.10.08", muxer: "vp9" as const, label: "VP9 (WebCodecs)" },
];

async function webCodecsSink(w: number, h: number, fps: number): Promise<FrameSink | null> {
  if (typeof VideoEncoder === "undefined") return null;
  for (const c of CODECS) {
    const config: VideoEncoderConfig = {
      codec: c.codec,
      width: w,
      height: h,
      bitrate: VIDEO.bitrate,
      framerate: fps,
      ...(c.muxer === "avc" ? { avc: { format: "avc" as const } } : {}),
    };
    const ok = await VideoEncoder.isConfigSupported(config).catch(() => null);
    if (!ok?.supported) continue;
    const target = new ArrayBufferTarget();
    const muxer = new Muxer({
      target,
      video: { codec: c.muxer, width: w, height: h, frameRate: fps },
      fastStart: "in-memory",
    });
    let failure: unknown = null;
    const enc = new VideoEncoder({
      output: (chunk, meta) => muxer.addVideoChunk(chunk, meta),
      error: (e) => (failure = e),
    });
    enc.configure(config);
    const us = 1e6 / fps;
    return {
      label: c.label,
      async add(canvas, i) {
        if (failure) throw failure;
        const f = new VideoFrame(canvas, {
          timestamp: Math.round(i * us),
          duration: Math.round(us),
        });
        enc.encode(f, { keyFrame: i % (2 * fps) === 0 });
        f.close();
        if (enc.encodeQueueSize > 8) await new Promise((r) => setTimeout(r, 0));
      },
      async finish() {
        await enc.flush();
        if (failure) throw failure;
        muxer.finalize();
        enc.close();
        return new Blob([target.buffer], { type: "video/mp4" });
      },
      close() {
        if (enc.state !== "closed") enc.close();
      },
    };
  }
  return null;
}

/** Fallback: MediaRecorder writing MP4 directly, frames paced in real time. */
function recorderSink(canvas: HTMLCanvasElement, fps: number): FrameSink | null {
  const type = ["video/mp4;codecs=avc1", "video/mp4"].find(
    (t) => typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(t),
  );
  if (!type) return null;
  const stream = canvas.captureStream(0);
  const track = stream.getVideoTracks()[0] as CanvasCaptureMediaStreamTrack;
  const rec = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: VIDEO.bitrate });
  const parts: Blob[] = [];
  rec.ondataavailable = (e) => parts.push(e.data);
  rec.start();
  return {
    label: "MediaRecorder MP4",
    async add() {
      track.requestFrame();
      await new Promise((r) => setTimeout(r, 1000 / fps)); // the recorder stamps wall time
    },
    finish: () =>
      new Promise((res) => {
        rec.onstop = () => res(new Blob(parts, { type: "video/mp4" }));
        rec.stop();
      }),
    close() {
      if (rec.state !== "inactive") rec.stop();
    },
  };
}

export async function openSink(canvas: HTMLCanvasElement, fps: number): Promise<FrameSink> {
  const sink = (await webCodecsSink(canvas.width, canvas.height, fps)) ?? recorderSink(canvas, fps);
  if (!sink)
    throw new Error("This browser cannot encode MP4 video (no WebCodecs or MediaRecorder MP4).");
  return sink;
}

// --- the export ---------------------------------------------------------------------------

export interface ExportProgress {
  done: number;
  total: number;
}

async function stateAt(t: number): Promise<State> {
  const r = await api.POST("/sim/control", { body: { action: "seek", t } });
  if (r.error) throw new Error("Seek failed during export.");
  const s = await api.GET("/state");
  if (!s.data) throw new Error("Could not read the replay state during export.");
  return s.data as State; // the generated GET type widens tuples; same model as the stream
}

/**
 * Render the replayed mission into an MP4. The stream is paused while frames are fed to the
 * store directly; afterwards the replay returns to where it was, paused, and the stream resumes.
 */
export async function exportReplay(
  onProgress: (p: ExportProgress) => void,
  signal: AbortSignal,
): Promise<{ blob: Blob; filename: string; encoder: string }> {
  const snap = getSnapshot();
  const start = snap.state;
  if (!start || start.mode !== "replay") throw new Error("Load a saved run to export it.");
  const map = document.querySelector<HTMLCanvasElement>("[data-testid=map] canvas");
  if (!map) throw new Error("The map is not ready.");
  const out = document.createElement("canvas");
  out.width = X.width;
  out.height = X.height;
  const ctx = out.getContext("2d")!;
  const times = frameTimes(start.clock.duration_s);
  if (start.clock.playing) await api.POST("/sim/control", { body: { action: "pause" } });
  disconnect();
  let sink: FrameSink | null = null;
  try {
    sink = await openSink(out, VIDEO.fps);
    for (let i = 0; i < times.length; i++) {
      if (signal.aborted) throw new DOMException("Export cancelled", "AbortError");
      const st = await stateAt(times[i]!);
      const drawn = nextRender(500);
      setSnapshot({ state: st, lastMsgMs: Date.now() });
      await drawn;
      drawFrame(ctx, map, st, getSnapshot().theme);
      await sink.add(out, i);
      onProgress({ done: i + 1, total: times.length });
    }
    const blob = await sink.finish();
    return { blob, filename: exportFilename(start.run_id), encoder: sink.label };
  } finally {
    sink?.close();
    await api.POST("/sim/control", { body: { action: "seek", t: start.clock.t } });
    void connect(snap.fixture);
  }
}
