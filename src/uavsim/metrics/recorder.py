"""Per-tick recording and incremental safety metrics (PRD 9.11).

``Recorder`` keeps:
- the per-UAV tick log (PRD 7.3 schema) and a per-station log, in columns;
- the event log (world events, agent and engine events) and the plan log;
- incremental counters: collisions and separation losses, hazard incursions, reserve
  violations, connectivity, the replanning latencies and the cumulative-PWC series.

**Collisions** are checked on the continuous motion within each tick. Each UAV is taken to
move in a straight line from its start position to its end position. The check finds the
closest approach of every pair of live, airborne UAVs.
- A pair closer than ``agents.collision_distance_m`` is a collision.
- A pair closer than ``routing.min_separation_m`` is a separation loss.
- Each is counted once per encounter: the pair must open up again before it counts again.

**Hazard incursions** count ticks at which an airborne UAV is inside a fire plume or an
active no-fly zone (no buffer). Floods do not block flight (ADR 0007).
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from uavsim.core.types import Vec3


@dataclass
class TickSample:
    """One UAV at the end of one tick."""

    uav_id: str
    pos: Vec3
    vel: Vec3
    soc_wh: float
    mode: str
    task_id: str | None
    payload_kg: float
    connected: bool
    energy_step_wh: float
    alive: bool
    airborne: bool


@dataclass
class StationSample:
    """One station at the end of one tick."""

    station_id: str
    online: bool
    occupancy: int
    queue: int
    spare_packs: int


TICK_COLUMNS = (
    "t",
    "uav_id",
    "x",
    "y",
    "z",
    "vx",
    "vy",
    "vz",
    "soc_wh",
    "mode",
    "current_task_id",
    "payload_kg",
    "connected",
    "energy_step_wh",
)
STATION_COLUMNS = ("t", "station_id", "online", "occupancy", "queue_len", "spare_packs")


@dataclass
class Recorder:
    """Collects logs and counters for one run.

    Args:
        collision_m: Distance below which two UAVs have collided.
        separation_m: Minimum separation.
        tick_log_every_s: Tick-log sampling period (``logging.tick_log_every_s``).
        series_every_s: Period of the cumulative-PWC series in ``summary.json``.
    """

    collision_m: float = 5.0
    separation_m: float = 15.0
    tick_log_every_s: float = 1.0
    series_every_s: float = 60.0
    ticks: dict[str, list[Any]] = field(default_factory=lambda: {c: [] for c in TICK_COLUMNS})
    stations: dict[str, list[Any]] = field(default_factory=lambda: {c: [] for c in STATION_COLUMNS})
    events: list[dict[str, Any]] = field(default_factory=list)
    plans: list[dict[str, Any]] = field(default_factory=list)
    latencies_s: list[float] = field(default_factory=list)
    series: dict[str, list[float]] = field(default_factory=lambda: {"t": [], "cum_pwc": []})
    collisions: int = 0
    separation_losses: int = 0
    min_separation_m: float = math.inf
    incursion_ticks: int = 0
    reserve_violations: int = 0
    connected_ticks: dict[str, int] = field(default_factory=dict)
    alive_ticks: dict[str, int] = field(default_factory=dict)
    _close: set[tuple[str, str]] = field(default_factory=set)
    _hit: set[tuple[str, str]] = field(default_factory=set)
    _in_violation: set[str] = field(default_factory=set)
    _next_log_t: float = 0.0
    _next_series_t: float = 0.0

    # --- events and plans -------------------------------------------------------------

    def event(self, t: float, kind: str, payload: Mapping[str, Any]) -> None:
        """Append an event-log entry."""
        self.events.append({"t": round(t, 6), "type": kind, **dict(payload)})

    def plan(self, record: dict[str, Any]) -> None:
        """Append a plan-log entry."""
        self.plans.append(record)

    def latency(self, seconds: float) -> None:
        """Record one allocation's wall-clock time."""
        self.latencies_s.append(seconds)

    # --- per tick ---------------------------------------------------------------------

    def record_tick(
        self,
        t: float,
        dt: float,
        starts: Mapping[str, Vec3],
        samples: Sequence[TickSample],
        stations: Iterable[StationSample],
        in_hazard: Iterable[str],
        cum_pwc: float,
    ) -> None:
        """Record the state at the end of a tick that began at ``t - dt``."""
        self._motion_checks(t, dt, starts, samples)
        self.incursion_ticks += sum(1 for _ in in_hazard)
        for s in samples:
            if s.alive:
                self.alive_ticks[s.uav_id] = self.alive_ticks.get(s.uav_id, 0) + 1
                if s.connected:
                    self.connected_ticks[s.uav_id] = self.connected_ticks.get(s.uav_id, 0) + 1
        if t >= self._next_log_t - 1e-9:
            self._next_log_t += self.tick_log_every_s
            c = self.ticks
            for s in samples:
                c["t"].append(t)
                c["uav_id"].append(s.uav_id)
                c["x"].append(s.pos.x)
                c["y"].append(s.pos.y)
                c["z"].append(s.pos.z)
                c["vx"].append(s.vel.x)
                c["vy"].append(s.vel.y)
                c["vz"].append(s.vel.z)
                c["soc_wh"].append(s.soc_wh)
                c["mode"].append(s.mode)
                c["current_task_id"].append(s.task_id)
                c["payload_kg"].append(s.payload_kg)
                c["connected"].append(s.connected)
                c["energy_step_wh"].append(s.energy_step_wh)
            sc = self.stations
            for st in stations:
                sc["t"].append(t)
                sc["station_id"].append(st.station_id)
                sc["online"].append(st.online)
                sc["occupancy"].append(st.occupancy)
                sc["queue_len"].append(st.queue)
                sc["spare_packs"].append(st.spare_packs)
        if t >= self._next_series_t - 1e-9:
            self._next_series_t += self.series_every_s
            self.series["t"].append(t)
            self.series["cum_pwc"].append(cum_pwc)

    def reserve_state(self, t: float, uav_id: str, violating: bool) -> None:
        """Update one UAV's reserve state; count each entry into violation."""
        if violating and uav_id not in self._in_violation:
            self._in_violation.add(uav_id)
            self.reserve_violations += 1
            self.event(t, "RESERVE_VIOLATION", {"uav": uav_id})
        elif not violating:
            self._in_violation.discard(uav_id)

    def _motion_checks(
        self, t: float, dt: float, starts: Mapping[str, Vec3], samples: Sequence[TickSample]
    ) -> None:
        live = [s for s in samples if s.alive and (s.airborne or starts[s.uav_id].z > 0.5)]
        for i, a in enumerate(live):
            a0 = starts[a.uav_id]
            for b in live[i + 1 :]:
                b0 = starts[b.uav_id]
                reach = (
                    self.separation_m
                    + abs(a.pos.x - a0.x)
                    + abs(b.pos.x - b0.x)
                    + abs(a.pos.y - a0.y)
                    + abs(b.pos.y - b0.y)
                    + abs(a.pos.z - a0.z)
                    + abs(b.pos.z - b0.z)
                )
                if abs(a0.x - b0.x) > reach or abs(a0.y - b0.y) > reach or abs(a0.z - b0.z) > reach:
                    self._close.discard((a.uav_id, b.uav_id))
                    self._hit.discard((a.uav_id, b.uav_id))
                    continue
                d = _min_distance(a0, a.pos, b0, b.pos)
                self.min_separation_m = min(self.min_separation_m, d)
                key = (a.uav_id, b.uav_id)
                if d < self.separation_m:
                    if key not in self._close:
                        self._close.add(key)
                        self.separation_losses += 1
                        self.event(t, "SEPARATION_LOSS", {"uavs": list(key), "distance_m": d})
                else:
                    self._close.discard(key)
                if d < self.collision_m:
                    if key not in self._hit:
                        self._hit.add(key)
                        self.collisions += 1
                        self.event(t, "COLLISION", {"uavs": list(key), "distance_m": d})
                else:
                    self._hit.discard(key)

    def connectivity(self) -> dict[str, float]:
        """Share of live ticks with a link to a station, per UAV."""
        return {
            u: self.connected_ticks.get(u, 0) / n for u, n in sorted(self.alive_ticks.items()) if n
        }


def _min_distance(a0: Vec3, a1: Vec3, b0: Vec3, b1: Vec3) -> float:
    """Closest approach of two points moving linearly over the same interval."""
    dp = (b0.x - a0.x, b0.y - a0.y, b0.z - a0.z)
    dv = (b1.x - b0.x - (a1.x - a0.x), b1.y - b0.y - (a1.y - a0.y), b1.z - b0.z - (a1.z - a0.z))
    vv = dv[0] ** 2 + dv[1] ** 2 + dv[2] ** 2
    s = 0.0 if vv < 1e-12 else -(dp[0] * dv[0] + dp[1] * dv[1] + dp[2] * dv[2]) / vv
    s = min(max(s, 0.0), 1.0)
    return math.sqrt(sum((dp[i] + dv[i] * s) ** 2 for i in range(3)))
