import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { State } from "../../src/api/client";
import { App } from "../../src/App";
import {
  connect,
  getSnapshot,
  resetStore,
  setSnapshot,
  STALE_AFTER_MS,
} from "../../src/state/store";
import nominal from "./fixtures/nominal.json";

vi.mock("../../src/map/MapView", () => ({ MapView: () => <div data-testid="map" /> })); // no WebGL in jsdom

const base = nominal.state as unknown as State;

function load(patch: Partial<State> = {}) {
  setSnapshot({ state: { ...base, ...patch }, conn: "open", lastMsgMs: Date.now(), seq: 1 });
}

describe("App", () => {
  beforeEach(() => resetStore());
  afterEach(() => vi.unstubAllGlobals());

  it("renders the console root", () => {
    render(<App autoConnect={false} />);
    expect(screen.getByTestId("console-root")).toBeInTheDocument();
  });

  it("opens only the current stream when a previous world request is still pending", async () => {
    let resolveOlder!: (response: Response) => void;
    const older = new Promise<Response>((resolve) => {
      resolveOlder = resolve;
    });
    const world = { size_m: [2000, 2000], buildings: [] };
    vi.stubGlobal("fetch", (req: Request) =>
      req.url.includes("nominal") ? older : Promise.resolve(Response.json(world)),
    );
    const open = vi.fn(function () {
      return { close() {} };
    });
    vi.stubGlobal("WebSocket", open);
    const previous = connect("nominal");
    await connect("uav_failure");
    resolveOlder(Response.json({ ...world, size_m: [1000, 1000] }));
    await previous;
    expect(open).toHaveBeenCalledExactlyOnceWith(expect.stringContaining("fixture=uav_failure"));
    expect(getSnapshot().world).toEqual(world);
  });

  it("starts the simulation from the briefing and hands focus to the transport control", async () => {
    const clock = { ...base.clock, t: 0, playing: false, status: "paused" } as const;
    load({ mode: "live", clock });
    const request = vi.fn();
    vi.stubGlobal("fetch", async (req: Request) => {
      if (req.url.endsWith("/runs")) return Response.json([]);
      request(await req.json());
      return Response.json({ ...clock, playing: true, status: "live" });
    });
    render(<App autoConnect={false} />);
    const run = screen.getByRole("button", { name: "Run simulation" });
    await act(async () => fireEvent.click(run));
    expect(request).toHaveBeenCalledWith({ action: "play" });
    act(() => load({ mode: "live", clock: { ...clock, t: 2, playing: true, status: "live" } }));
    expect(run).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pause" })).toHaveFocus();
    expect(screen.getByRole("heading", { name: "Flight activity" })).toBeVisible();
  });

  it("shows every UAV with SoC and reserve numbers", () => {
    load();
    render(<App autoConnect={false} />);
    const rows = within(screen.getByTestId("fleet-view")).getAllByRole("row");
    expect(rows).toHaveLength(base.uavs.length + 1);
    expect(screen.getByTestId("fleet-view")).toHaveTextContent(base.uavs[0]!.reserve_wh.toFixed(0));
  });

  it("offers algorithm switching only in research mode", () => {
    load({ research: false });
    const { unmount } = render(<App autoConnect={false} />);
    expect(screen.queryByTestId("algorithm-switch")).toBeNull();
    unmount();
    load({ research: true });
    render(<App autoConnect={false} />);
    expect(screen.getByTestId("algorithm-switch")).toBeInTheDocument();
  });

  it("marks data stale with its age", () => {
    load();
    setSnapshot({ lastMsgMs: Date.now() - STALE_AFTER_MS - 1000 });
    render(<App autoConnect={false} />);
    expect(screen.getByTestId("connection")).toHaveAttribute("data-stale", "true");
    expect(screen.getByTestId("connection")).toHaveTextContent(
      /STALE · No new data · last data \d+ s ago/,
    );
  });

  it("lists unacknowledged alerts", () => {
    const alert = {
      id: "AL1",
      kind: "station_offline" as const,
      t: 5,
      subject: "S1",
      message: "offline",
      acked: false,
    };
    load({ alerts: [alert, { ...alert, id: "AL2", acked: true }] });
    render(<App autoConnect={false} />);
    expect(screen.getByTestId("alerts")).toHaveTextContent("1 unacknowledged");
    fireEvent.click(within(screen.getByTestId("alerts")).getByText("Show"));
    expect(getSnapshot().selection).toEqual({ kind: "station", id: "S1" });
  });

  it("grounds a UAV only after confirmation and offers undo", async () => {
    load();
    const fetch = vi.fn(async (req: Request) =>
      req.url.endsWith("/plan")
        ? Response.json({ t: 0, uavs: [] })
        : Response.json({
            id: "G1",
            action: "ground",
            subject: "X",
            undo_until_wall_s: Date.now() / 1000 + 10,
          }),
    );
    vi.stubGlobal("fetch", fetch);
    const groundCalls = () =>
      (fetch.mock.calls as unknown as [Request][]).filter(([r]) => r.url.includes("/ground"));
    const confirm = vi
      .spyOn(window, "confirm")
      .mockReturnValueOnce(false)
      .mockReturnValueOnce(true);
    render(<App autoConnect={false} />);
    // Ground lives on the selected UAV's course card
    fireEvent.click(
      within(screen.getByTestId("fleet-view")).getByRole("button", { name: base.uavs[0]!.id }),
    );
    const ground = () =>
      within(screen.getByTestId("course")).getByRole("button", { name: "Ground" });
    fireEvent.click(ground());
    expect(groundCalls()).toHaveLength(0);
    fireEvent.click(ground());
    expect(confirm).toHaveBeenCalledTimes(2);
    expect(await within(screen.getByTestId("pending")).findByText(/Undo/)).toBeInTheDocument();
    expect(groundCalls()).toHaveLength(1);
    expect(groundCalls()[0]![0].url).toContain(`/uavs/${base.uavs[0]!.id}/ground`);
  });

  it("orders alerts danger first, newest first, and counts the rest on a pinned line", () => {
    const a = (id: string, kind: State["alerts"][number]["kind"], t: number) => ({
      id,
      kind,
      t,
      subject: id,
      message: "m",
      acked: false,
    });
    load({
      alerts: [
        a("C1", "reserve_risk", 50),
        a("D1", "uav_failure", 10),
        a("D2", "station_offline", 40),
        a("D3", "critical_unassigned", 20),
        a("D4", "replan_failure", 5),
      ],
    });
    render(<App autoConnect={false} />);
    const alerts = screen.getByTestId("alerts");
    const shown = within(alerts)
      .getAllByRole("heading", { level: 3 })
      .map((h) => h.textContent);
    expect(shown).toEqual([
      "Station offline: D2",
      "Critical task unassigned: D3",
      "UAV failure: D1",
    ]);
    const more = within(alerts).getByRole("button", { name: /\+2 more, oldest T\+00:00:05/ });
    fireEvent.click(more);
    expect(within(alerts).getAllByRole("heading", { level: 3 })).toHaveLength(5);
    expect(screen.getByTestId("alert-announcer")).toHaveTextContent("Reserve at risk: C1");
  });

  it("moves focus with the selected tab on arrow keys", () => {
    load();
    render(<App autoConnect={false} />);
    const fleet = screen.getByRole("tab", { name: /Fleet/ });
    fleet.focus();
    fireEvent.keyDown(fleet, { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: /Tasks/ })).toHaveFocus();
  });

  it("sorts the fleet lowest SoC first and shows an empty state with no UAVs", () => {
    load();
    const { unmount } = render(<App autoConnect={false} />);
    const ids = within(screen.getByTestId("fleet-view"))
      .getAllByRole("row")
      .slice(1)
      .map((r) => r.getAttribute("data-uav"));
    const alive = base.uavs.filter((u) => u.alive);
    const lowest = [...alive].sort(
      (x, y) => x.soc_wh / x.capacity_wh - y.soc_wh / y.capacity_wh,
    )[0]!;
    expect(ids[0]).toBe(lowest.id);
    unmount();
    load({ uavs: [] });
    render(<App autoConnect={false} />);
    expect(screen.getByTestId("fleet-view")).toHaveTextContent("No UAVs");
  });
});
