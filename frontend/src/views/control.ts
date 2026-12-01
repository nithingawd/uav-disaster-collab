// Simulation control calls shared by the top bar, time strip and event log.
import { api, type SimControl } from "../api/client";
import { setSnapshot } from "../state/store";

export function control(body: SimControl): void {
  void api.POST("/sim/control", { body }).then(({ error }) => {
    if (error)
      setSnapshot({
        error: String((error as { detail?: unknown }).detail ?? "Simulation control failed."),
      });
  });
}
