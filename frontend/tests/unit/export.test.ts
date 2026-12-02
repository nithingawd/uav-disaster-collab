import { afterEach, describe, expect, it, vi } from "vitest";

const muxed = vi.hoisted(() => ({ chunks: 0, finalized: false, options: null as unknown }));
vi.mock("mp4-muxer", () => ({
  ArrayBufferTarget: class {
    buffer = new ArrayBuffer(16);
  },
  Muxer: class {
    constructor(o: unknown) {
      muxed.options = o;
    }
    addVideoChunk() {
      muxed.chunks++;
    }
    finalize() {
      muxed.finalized = true;
    }
  },
}));

import { apiOverride } from "../../src/api/client";
import { exportFilename, frameTimes, openSink } from "../../src/replay/export";

describe("frameTimes", () => {
  it("spans the whole mission with first and last instants", () => {
    const t = frameTimes(5400, 12, 15);
    expect(t).toHaveLength(180);
    expect(t[0]).toBe(0);
    expect(t.at(-1)).toBe(5400);
    expect(t[1]! - t[0]!).toBeCloseTo(5400 / 179);
  });
  it("always has at least two frames", () => {
    expect(frameTimes(100, 0, 15)).toEqual([0, 100]);
  });
});

describe("apiOverride", () => {
  it("accepts only a localhost API (uavsim replay --export)", () => {
    expect(apiOverride("?api=http://127.0.0.1:8123")).toBe("http://127.0.0.1:8123");
    expect(apiOverride("?api=http://localhost:9")).toBe("http://localhost:9");
    expect(apiOverride("?api=http://evil.example:80")).toBeNull();
    expect(apiOverride("?api=http://127.0.0.1:8123@evil.example")).toBeNull();
    expect(apiOverride("")).toBeNull();
  });
});

describe("exportFilename", () => {
  it("is a safe .mp4 name from the run id", () => {
    expect(exportFilename("20261201T145658Z_quake_s5")).toBe(
      "replay-20261201T145658Z_quake_s5.mp4",
    );
    expect(exportFilename("a/b c:d")).toBe("replay-a_b_c_d.mp4");
    expect(exportFilename(null)).toBe("replay-mission.mp4");
  });
});

describe("openSink (WebCodecs + mp4-muxer)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("encodes each frame, a key frame every 2 s, and muxes H.264 into an MP4", async () => {
    const encoded: { ts: number; key: boolean }[] = [];
    class FakeEncoder {
      static isConfigSupported = vi.fn(async (c: { codec: string }) => ({
        supported: c.codec.startsWith("avc1"),
      }));
      state = "configured";
      encodeQueueSize = 0;
      private out: (c: unknown, m: unknown) => void;
      constructor(init: { output: (c: unknown, m: unknown) => void }) {
        this.out = init.output;
      }
      configure() {}
      encode(f: { timestamp: number }, o: { keyFrame: boolean }) {
        encoded.push({ ts: f.timestamp, key: o.keyFrame });
        this.out({}, {});
      }
      async flush() {}
      close() {
        this.state = "closed";
      }
    }
    class FakeFrame {
      timestamp: number;
      constructor(_src: unknown, init: { timestamp: number }) {
        this.timestamp = init.timestamp;
      }
      close() {}
    }
    vi.stubGlobal("VideoEncoder", FakeEncoder);
    vi.stubGlobal("VideoFrame", FakeFrame);
    const canvas = Object.assign(document.createElement("canvas"), { width: 64, height: 32 });
    const sink = await openSink(canvas, 15);
    expect(sink.label).toMatch(/H\.264/);
    for (let i = 0; i < 31; i++) await sink.add(canvas, i);
    const blob = await sink.finish();
    expect(blob.type).toBe("video/mp4");
    expect(muxed.options).toMatchObject({ video: { codec: "avc", width: 64, height: 32 } });
    expect(muxed.chunks).toBe(31);
    expect(muxed.finalized).toBe(true);
    expect(encoded.filter((e) => e.key).map((e) => e.ts)).toEqual([0, 2e6]);
  });

  it("fails clearly when the browser has no MP4 encoder", async () => {
    vi.stubGlobal("VideoEncoder", undefined);
    vi.stubGlobal("MediaRecorder", undefined);
    const canvas = document.createElement("canvas");
    await expect(openSink(canvas, 15)).rejects.toThrow(/cannot encode MP4/);
  });
});
