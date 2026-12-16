// Simulation control calls shared by the top bar, time strip and event log.
import { api, type LogEvent, type SimControl } from "../api/client";
import { setSnapshot } from "../state/store";
import { met } from "./format";

export function control(body: SimControl): void {
  void api.POST("/sim/control", { body }).then(
    ({ error }) => {
      if (error)
        setSnapshot({
          error: String((error as { detail?: unknown }).detail ?? "Simulation control failed."),
        });
    },
    () =>
      setSnapshot({ error: "Could not reach the simulation. Check the connection and try again." }),
  );
}

export function jumpToEvent(event: LogEvent): void {
  control({ action: "jump", t: event.t });
}

/** Events the strip offers as jump targets, by name. */
const JUMP_NAME: Record<string, string> = {
  EVENT_UAV_FAILURE: "UAV failure",
  EVENT_STATION_OFFLINE: "station offline",
  EVENT_STATION_ONLINE: "station online",
  EVENT_STATION_MOVE: "station move",
  EVENT_COMM_BLACKOUT: "comm blackout",
  EVENT_HAZARD_ADD: "new hazard",
  EVENT_HAZARD_UPDATE: "hazard change",
  EVENT_HAZARD_REMOVE: "hazard cleared",
};

/** Accessible name of a jump tick, e.g. "Jump to UAV failure SCOUT-03 at T+00:35:00";
 * null for events that are not jump targets (task arrivals, wind). */
export function jumpLabel(e: LogEvent): string | null {
  const name = JUMP_NAME[e.type];
  if (!name) return null;
  const p = (e.data.payload ?? {}) as Record<string, unknown>;
  const subject = [p.uav, p.station, p.id].find((v) => typeof v === "string");
  return `Jump to ${name}${subject ? ` ${String(subject)}` : ""} at ${met(e.t)}`;
}
