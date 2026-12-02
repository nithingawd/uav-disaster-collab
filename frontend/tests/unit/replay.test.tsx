// Replay jump-to-event (time strip ticks, event log) and the data age while stale.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LogEvent, State } from "../../src/api/client";
import {
  ageLabel,
  dataAge,
  dataAgeMs,
  getSnapshot,
  handleMessage,
  isStale,
  resetStore,
  setSnapshot,
} from "../../src/state/store";
import { jumpLabel } from "../../src/views/control";
import { MissionView } from "../../src/views/mission";
import { TimeStrip } from "../../src/views/TimeStrip";
import nominal from "./fixtures/nominal.json";

const base = nominal.state as unknown as State;
const failure: LogEvent = {
  t: 2100,
  type: "EVENT_UAV_FAILURE",
  data: { payload: { uav: "SCOUT-03", cause: "motor_fault" } },
};
const arrival: LogEvent = { t: 6, type: "EVENT_TASK_ARRIVAL", data: { payload: {} } };

function bodies(fetch: ReturnType<typeof vi.fn>): unknown[] {
  return (fetch.mock.calls as unknown as [Request][])
    .filter(([r]) => r.url.endsWith("/sim/control"))
    .map(([r]) => r);
}

describe("jumpLabel", () => {
  it("names key events with subject and mission time", () => {
    expect(jumpLabel(failure)).toBe("Jump to UAV failure SCOUT-03 at T+00:35:00");
    expect(
      jumpLabel({ t: 1800, type: "EVENT_STATION_OFFLINE", data: { payload: { station: "S1" } } }),
    ).toBe("Jump to station offline S1 at T+00:30:00");
    expect(jumpLabel({ t: 900, type: "EVENT_COMM_BLACKOUT", data: { payload: {} } })).toBe(
      "Jump to comm blackout at T+00:15:00",
    );
    expect(jumpLabel(arrival)).toBeNull();
  });
});

describe("replay events", () => {
  beforeEach(() => resetStore());
  afterEach(() => vi.unstubAllGlobals());

  it("loads the whole run log and the strip tick seeks to the failure", async () => {
    const fetch = vi.fn(async (req: Request) =>
      req.url.includes("/runs/R1")
        ? Response.json({ events: [arrival, failure] })
        : Response.json({ t: 2100, duration_s: 5400, playing: true, speed: 20, status: "live" }),
    );
    vi.stubGlobal("fetch", fetch);
    const replay: State = {
      ...base,
      mode: "replay",
      run_id: "R1",
      events: [],
      clock: { ...base.clock, t: 0, duration_s: 5400 },
    };
    handleMessage({ kind: "full", seq: 1, state: replay } as never, Date.now());
    await waitFor(() => expect(getSnapshot().runEvents?.events).toHaveLength(2));
    render(<TimeStrip state={replay} />);
    const tick = screen.getByRole("button", { name: "Jump to UAV failure SCOUT-03 at T+00:35:00" });
    expect(tick).toHaveAttribute("tabindex", "0");
    expect(screen.queryByRole("button", { name: /task arrival/i })).toBeNull();
    fireEvent.keyDown(tick, { key: "Enter" });
    await waitFor(() => expect(bodies(fetch)).toHaveLength(1));
    const req = bodies(fetch)[0] as Request;
    expect(await req.json()).toEqual({ action: "seek", t: 2100 });
  });

  it("the event log lists the whole run in replay, with Jump", () => {
    const replay: State = { ...base, mode: "replay", run_id: "R1", events: [] };
    setSnapshot({ state: replay, runEvents: { runId: "R1", events: [arrival, failure] } });
    render(<MissionView state={replay} />);
    expect(screen.getAllByRole("button", { name: "Jump" })).toHaveLength(2);
  });

  it("the scrubber keeps its node while the clock moves", () => {
    const replay: State = { ...base, mode: "replay", run_id: "R1" };
    const { rerender } = render(<TimeStrip state={replay} />);
    const input = screen.getByLabelText("Replay time");
    input.focus();
    rerender(
      <TimeStrip state={{ ...replay, clock: { ...replay.clock, t: replay.clock.t + 60 } }} />,
    );
    expect(screen.getByLabelText("Replay time")).toBe(input);
    expect(document.activeElement).toBe(input);
  });
});

describe("data age", () => {
  beforeEach(() => resetStore());

  it("uses receipt age while live and the data's own age while disconnected", () => {
    const now = 1_800_000_000_000;
    const live = { ...base, updated_wall_s: now / 1000 - 0.2 };
    setSnapshot({ state: live, conn: "open", lastMsgMs: now - 200 });
    expect(dataAge(getSnapshot(), now)).toEqual({ ms: 200, source: "receipt" });
    expect(isStale(getSnapshot(), now)).toBe(false);
    // a disconnected sim behind a live stream: messages are fresh, the data is 45 s old
    const off = {
      ...live,
      updated_wall_s: now / 1000 - 45,
      clock: { ...live.clock, status: "disconnected" as const },
    };
    setSnapshot({ state: off, lastMsgMs: now });
    expect(dataAgeMs(getSnapshot(), now)).toBe(45_000);
    expect(isStale(getSnapshot(), now)).toBe(true);
    expect(ageLabel(getSnapshot(), now)).toBe("Simulation disconnected · last data 45 s ago");
  });

  it("is null and stale before the first message", () => {
    expect(dataAge(getSnapshot(), Date.now())).toBeNull();
    expect(isStale(getSnapshot(), Date.now())).toBe(true);
  });
});
