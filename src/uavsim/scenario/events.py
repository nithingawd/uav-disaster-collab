"""Event engine: scripted events plus stochastic generators (PRD 3.5, 9.10).

Stochastic events (Poisson task arrivals, random UAV failures) are drawn once, up front,
from named RNG streams, then merged with the script. The result is a fixed timeline for
a given seed, which keeps runs reproducible and lets the timeline be inspected.
"""

import heapq
import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from uavsim.core.rng import RNGFactory
from uavsim.core.types import Event, EventType, TaskType
from uavsim.scenario.loader import GENERATED_TASK_TYPES, GeneratorsSpec, Scenario, parse_payload

_EDGE_MARGIN_M = 300.0
_RANDOM_DEADLINE_S = 1800.0


class EventEngine:
    """Time-ordered queue of events.

    Args:
        scenario: Loaded scenario (supplies the script and generator settings).
        duration_s: Horizon for stochastic generation.
        size_m: World extent, for random task locations.
        uav_ids: Fleet UAV ids, for random failures.
        station_ids: Station ids, for random delivery pickups.
        rngs: RNG factory; streams ``scenario.random_tasks`` and ``scenario.uav_failures``.
    """

    def __init__(
        self,
        scenario: Scenario,
        duration_s: float,
        size_m: tuple[float, float],
        uav_ids: Sequence[str],
        station_ids: Sequence[str],
        rngs: RNGFactory,
    ) -> None:
        self._heap: list[tuple[float, int, Event]] = []
        self._seq = 0
        for e in scenario.events:
            self.push(e)
        gen = scenario.generators
        for e in _random_tasks(
            gen, duration_s, size_m, station_ids, rngs.stream("scenario.random_tasks")
        ):
            self.push(e)
        for e in _uav_failures(gen, duration_s, uav_ids, rngs.stream("scenario.uav_failures")):
            self.push(e)

    def push(self, event: Event) -> None:
        """Queue an event (validates its payload). Ties keep insertion order."""
        parse_payload(event.type, event.payload)
        heapq.heappush(self._heap, (event.t, self._seq, event))
        self._seq += 1

    def pop_events(self, t: float) -> list[Event]:
        """Remove and return every event with ``event.t <= t``, in time order."""
        out: list[Event] = []
        while self._heap and self._heap[0][0] <= t + 1e-9:
            out.append(heapq.heappop(self._heap)[2])
        return out

    def peek_time(self) -> float | None:
        """Time of the next event, or ``None`` if the queue is empty."""
        return self._heap[0][0] if self._heap else None

    def pending(self) -> list[Event]:
        """All queued events in time order (does not consume them)."""
        return [e for _, _, e in sorted(self._heap)]

    def __len__(self) -> int:
        return len(self._heap)


def _random_tasks(
    gen: GeneratorsSpec,
    duration_s: float,
    size_m: tuple[float, float],
    station_ids: Sequence[str],
    rng: np.random.Generator,
) -> list[Event]:
    spec = gen.random_tasks
    if spec.rate_per_min <= 0:
        return []
    types = [t for t in GENERATED_TASK_TYPES if spec.type_mix.get(t, 0.0) > 0]
    probs = np.array([spec.type_mix[t] for t in types], dtype=np.float64)
    probs /= probs.sum()
    mean_gap = 60.0 / spec.rate_per_min
    events: list[Event] = []
    t = float(rng.exponential(mean_gap))
    n = 0
    while t < duration_s:
        n += 1
        ttype = types[int(rng.choice(len(types), p=probs))]
        task = _random_task(f"RND-{n:04d}", ttype, t, size_m, station_ids, rng)
        events.append(Event(t=round(t, 3), type=EventType.TASK_ARRIVAL, payload={"task": task}))
        t += float(rng.exponential(mean_gap))
    return events


def _random_task(
    tid: str,
    ttype: TaskType,
    t: float,
    size_m: tuple[float, float],
    station_ids: Sequence[str],
    rng: np.random.Generator,
) -> dict[str, Any]:
    x = float(rng.uniform(_EDGE_MARGIN_M, size_m[0] - _EDGE_MARGIN_M))
    y = float(rng.uniform(_EDGE_MARGIN_M, size_m[1] - _EDGE_MARGIN_M))
    x, y = round(x, 1), round(y, 1)
    release = round(t, 3)
    task: dict[str, Any] = {
        "id": tid,
        "type": str(ttype),
        "priority": int(rng.integers(1, 5)),
        "release": release,
        "soft_deadline": release + _RANDOM_DEADLINE_S,
    }
    if ttype == TaskType.ASSESS:
        task["pos"] = [x, y]
    elif ttype == TaskType.DELIVERY:
        task["pickup"] = station_ids[int(rng.integers(0, len(station_ids)))]
        task["drop"] = [x, y, 0.0]
        task["payload_kg"] = round(float(rng.uniform(0.5, 4.0)), 2)
    else:  # SURVEY
        h = round(float(rng.uniform(100.0, 250.0)), 1)
        task["polygon"] = [[x - h, y - h], [x + h, y - h], [x + h, y + h], [x - h, y + h]]
    return task


def _uav_failures(
    gen: GeneratorsSpec, duration_s: float, uav_ids: Sequence[str], rng: np.random.Generator
) -> list[Event]:
    mtbf = gen.uav_failures.mtbf_s
    if mtbf is None:
        return []
    events: list[Event] = []
    for uid in sorted(uav_ids):
        t_fail = float(rng.exponential(mtbf))
        if t_fail < duration_s and math.isfinite(t_fail):
            events.append(
                Event(
                    t=round(t_fail, 3),
                    type=EventType.UAV_FAILURE,
                    payload={"uav": uid, "cause": "random"},
                )
            )
    return events
