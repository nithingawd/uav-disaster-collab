"""Charging-station reservations, queueing and swap inventory (PRD 9.3, 10.4).

Each station has a reservation table of half-open intervals ``[start, end)``. A booking
gets the earliest start at or after the requested arrival time at which:

1. fewer than ``slots`` reservations overlap the whole interval (charge or swap), and
2. for a swap, a charged spare pack is in stock for the whole time the swapped-out pack is
   being recharged (``[start, start + swap_time + recharge_s)``).

A UAV that arrives before its start waits in the queue (landed, ``QUEUED``). Packs
recharge on a separate bench charger, which does not use a slot (ADR 0006). Any pack fits
any class.

``StationRuntime`` (Phase 4) is the execution side: physical slots taken first come, first
served, the swap-pack bench, and take-off clearances.

Offline stations take no bookings, and taking a station offline cancels every
reservation that has not finished yet. Moving a mobile station keeps its bookings but
returns them, so their routes can be replanned.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from uavsim.core.errors import StationError
from uavsim.core.types import ChargingStation, PlanStep, Vec3
from uavsim.energy.battery import BatteryModel

ReservationKind = Literal["CHARGE", "SWAP"]
_EPS_S = 1e-9


@dataclass(frozen=True)
class Reservation:
    """A booked slot. For swaps, ``pack_ready`` is when the swapped-out pack is charged."""

    id: str
    station_id: str
    uav_id: str
    kind: ReservationKind
    start: float
    end: float
    pack_ready: float | None = None

    def overlaps(self, t0: float, t1: float) -> bool:
        """True if ``[start, end)`` intersects ``[t0, t1)``."""
        return self.start < t1 - _EPS_S and t0 < self.end - _EPS_S


class StationScheduler:
    """Reservation table for all stations.

    Args:
        stations: Station states. They are copied; keep them in sync with ``set_online``
            and ``move`` (PRD events ``STATION_OFFLINE`` / ``ONLINE`` / ``MOVE``).
    """

    def __init__(self, stations: list[ChargingStation] | tuple[ChargingStation, ...]) -> None:
        self._stations: dict[str, ChargingStation] = {s.id: replace(s) for s in stations}
        self._bookings: dict[str, list[Reservation]] = {sid: [] for sid in self._stations}
        self._next_id = 0
        self._version = 0
        self._online: tuple[tuple[str, Vec3], ...] | None = None

    # ----------------------------------------------------------------------------------
    # Queries
    # ----------------------------------------------------------------------------------

    def station(self, station_id: str) -> ChargingStation:
        """Current state of a station (a copy)."""
        return replace(self._get(station_id))

    def station_ids(self) -> tuple[str, ...]:
        """All station ids, in config order."""
        return tuple(self._stations)

    def online_stations(self) -> tuple[ChargingStation, ...]:
        """Copies of the stations that are online."""
        return tuple(replace(s) for s in self._stations.values() if s.online)

    @property
    def version(self) -> int:
        """Bumped whenever a station goes on/offline or moves (for caches)."""
        return self._version

    def online_positions(self) -> tuple[tuple[str, Vec3], ...]:
        """``(id, pos)`` of the online stations, in config order (cached)."""
        if self._online is None:
            self._online = tuple((s.id, s.pos) for s in self._stations.values() if s.online)
        return self._online

    def reservations(self, station_id: str | None = None) -> tuple[Reservation, ...]:
        """Bookings at one station (or all), ordered by start time."""
        ids = [station_id] if station_id is not None else list(self._stations)
        out = [r for sid in ids for r in self._bookings_of(sid)]
        return tuple(sorted(out, key=lambda r: (r.start, r.id)))

    def occupancy(self, station_id: str, t: float) -> int:
        """Number of slots in use at time ``t``."""
        return sum(1 for r in self._bookings_of(station_id) if r.start <= t < r.end)

    def queue_length(self, station_id: str, t: float) -> int:
        """Bookings that start after ``t`` (UAVs that will be queued or are inbound)."""
        return sum(1 for r in self._bookings_of(station_id) if r.start > t)

    def spare_packs(self, station_id: str, t: float) -> int:
        """Charged spare packs in stock at time ``t`` (0 for a station that cannot swap)."""
        st = self._get(station_id)
        if st.batteries is None:
            return 0
        return st.batteries - self._packs_out(station_id, t)

    def earliest_start(
        self,
        station_id: str,
        t_arrive: float,
        duration_s: float,
        kind: ReservationKind = "CHARGE",
        recharge_s: float = 0.0,
        held: Sequence[tuple[float, float]] = (),
    ) -> float | None:
        """Earliest feasible start at or after ``t_arrive``, or ``None`` if there is none.

        ``None`` means the station is offline, a swap was asked of a station that cannot
        swap, or the station has no spare packs at all. ``held`` are extra pack intervals
        ``(start, pack_ready)`` not in the table (a route's earlier swaps here).
        """
        st = self._get(station_id)
        if not st.online or duration_s < 0:
            return None
        if kind == "SWAP" and (st.swap_time_s is None or not st.batteries):
            return None
        books = self._bookings_of(station_id)
        candidates = {t_arrive}
        candidates.update(r.end for r in books if r.end > t_arrive)
        if kind == "SWAP":
            candidates.update(
                r.pack_ready for r in books if r.pack_ready is not None and r.pack_ready > t_arrive
            )
            candidates.update(end for _, end in held if end > t_arrive)
        for c in sorted(candidates):
            if self._slot_free(station_id, c, c + duration_s) and (
                kind == "CHARGE"
                or self._pack_free(station_id, c, c + duration_s + recharge_s, held)
            ):
                return c
        return None  # pragma: no cover - the last end / pack_ready always fits

    def expected_wait(
        self,
        station_id: str,
        eta: float,
        duration_s: float,
        kind: ReservationKind = "CHARGE",
        recharge_s: float = 0.0,
    ) -> float:
        """Queueing delay for a booking requested at ``eta`` (``inf`` if impossible)."""
        start = self.earliest_start(station_id, eta, duration_s, kind, recharge_s)
        return math.inf if start is None else start - eta

    def copy(self, bookings: bool = True) -> "StationScheduler":
        """An independent scheduler with the same stations (and bookings, unless
        ``bookings`` is false). Planning works on copies so tentative bookings never leak."""
        out = StationScheduler(list(self._stations.values()))
        if bookings:
            out._bookings = {sid: list(b) for sid, b in self._bookings.items()}
        out._next_id = self._next_id
        return out

    # ----------------------------------------------------------------------------------
    # Mutations
    # ----------------------------------------------------------------------------------

    def cancel_uav(self, uav_id: str, t: float) -> tuple[Reservation, ...]:
        """Drop every booking of ``uav_id`` that has not ended by ``t``."""
        dropped: list[Reservation] = []
        for sid, books in self._bookings.items():
            keep = [r for r in books if r.uav_id != uav_id or r.end <= t]
            dropped.extend(r for r in books if r.uav_id == uav_id and r.end > t)
            self._bookings[sid] = keep
        return tuple(dropped)

    def restore(self, reservations: Sequence[Reservation]) -> None:
        """Put back bookings returned by ``cancel_uav`` (ids are kept)."""
        for r in reservations:
            self._bookings_of(r.station_id).append(r)

    def prune(self, t: float) -> None:
        """Forget bookings (and swapped-out packs) that are over by ``t``."""
        for sid, books in self._bookings.items():
            self._bookings[sid] = [r for r in books if max(r.end, r.pack_ready or 0.0) > t]

    def book_plan(
        self,
        uav_id: str,
        steps: Sequence[PlanStep],
        battery: BatteryModel,
        t: float,
    ) -> tuple[Reservation, ...]:
        """Replace ``uav_id``'s bookings with the charge and swap steps of a new plan.

        A step's charge starts ``duration`` before its planned end (anything earlier is
        queueing). The SoC before a step is ``soc_after_wh + energy_wh``. A step that cannot
        be booked (offline station, no pack) is skipped: the plan was checked against this
        table, so that only happens for plans made without queue awareness.
        """
        self.prune(t)
        self.cancel_uav(uav_id, t)
        out = [self.book_step(uav_id, s, battery, t) for s in steps]
        return tuple(r for r in out if r is not None)

    def stop_interval(
        self, step: PlanStep, battery: BatteryModel
    ) -> tuple[ReservationKind, float, float, float] | None:
        """``(kind, start, duration, recharge)`` a plan's charge or swap step occupies, or
        ``None`` (not a stop, unknown station, nothing to do)."""
        if step.kind not in ("CHARGE", "SWAP") or step.target_id is None:
            return None
        st = self._stations.get(step.target_id)
        if st is None:
            return None
        soc_in = step.soc_after_wh + step.energy_wh
        if step.kind == "SWAP":
            if st.swap_time_s is None:
                return None
            dur = st.swap_time_s
            recharge = battery.charge_time_s(soc_in, battery.capacity_wh, st.charge_power_w)
            kind: ReservationKind = "SWAP"
        else:
            dur = battery.charge_time_s(soc_in, step.soc_after_wh, st.charge_power_w)
            recharge = 0.0
            kind = "CHARGE"
        if dur <= 0:
            return None
        return kind, max(step.eta_end - dur, step.eta_start), dur, recharge

    def book_step(
        self, uav_id: str, step: PlanStep, battery: BatteryModel, t: float
    ) -> Reservation | None:
        """Book one charge or swap step at its planned start (or the earliest after it).

        A stop already under way at ``t`` (re-booked after a station change) is booked for
        what is left of it, ``[t, eta_end)``; a swap's pack is still ready at the planned
        time.
        """
        iv = self.stop_interval(step, battery)
        if iv is None or step.eta_end <= t:
            return None
        kind, start, dur, recharge = iv
        assert step.target_id is not None
        if not self._stations[step.target_id].online:
            return None
        if start < t:
            dur = step.eta_end - t
            start = t
        try:
            return self.reserve(uav_id, step.target_id, start, dur, kind, recharge)
        except StationError:
            return None

    def reserve(
        self,
        uav_id: str,
        station_id: str,
        t_arrive: float,
        duration_s: float,
        kind: ReservationKind = "CHARGE",
        recharge_s: float = 0.0,
    ) -> Reservation:
        """Book the earliest feasible interval (queueing if needed).

        For a swap, ``duration_s`` is normally the station's ``swap_time_s`` and
        ``recharge_s`` is the bench-charge time of the swapped-out pack.

        Raises:
            StationError: If the station is unknown or offline, a swap is impossible there,
                or ``duration_s`` is not positive.
        """
        if duration_s <= 0 or recharge_s < 0:
            raise StationError(
                f"station {station_id}: duration must be > 0 and recharge >= 0, "
                f"got {duration_s} and {recharge_s}"
            )
        start = self.earliest_start(station_id, t_arrive, duration_s, kind, recharge_s)
        if start is None:
            st = self._get(station_id)
            why = "is offline" if not st.online else "cannot swap (no swap time or no packs)"
            raise StationError(f"station {station_id} {why}; cannot book {kind} for {uav_id}")
        self._next_id += 1
        res = Reservation(
            id=f"R{self._next_id:06d}",
            station_id=station_id,
            uav_id=uav_id,
            kind=kind,
            start=start,
            end=start + duration_s,
            pack_ready=start + duration_s + recharge_s if kind == "SWAP" else None,
        )
        self._bookings[station_id].append(res)
        return res

    def cancel(self, reservation_id: str) -> Reservation:
        """Remove a booking and return it.

        Raises:
            StationError: If no booking has that id.
        """
        for books in self._bookings.values():
            for i, r in enumerate(books):
                if r.id == reservation_id:
                    return books.pop(i)
        raise StationError(f"no reservation {reservation_id}")

    def set_online(self, station_id: str, online: bool, t: float) -> tuple[Reservation, ...]:
        """Change a station's status. Going offline cancels and returns every booking that
        ends after ``t``."""
        st = self._get(station_id)
        st.online = online
        self._version += 1
        self._online = None
        if online:
            return ()
        books = self._bookings[station_id]
        dropped = tuple(r for r in books if r.end > t)
        self._bookings[station_id] = [r for r in books if r.end <= t]
        return dropped

    def move(self, station_id: str, pos: Vec3) -> tuple[Reservation, ...]:
        """Relocate a mobile station and return its bookings (their routes are now stale).

        Raises:
            StationError: If the station is not mobile.
        """
        st = self._get(station_id)
        if not st.mobile:
            raise StationError(f"station {station_id} is not mobile and cannot move")
        st.pos = pos
        self._version += 1
        self._online = None
        return self.reservations(station_id)

    # ----------------------------------------------------------------------------------
    # Internals
    # ----------------------------------------------------------------------------------

    def _get(self, station_id: str) -> ChargingStation:
        try:
            return self._stations[station_id]
        except KeyError:
            raise StationError(f"unknown station {station_id}") from None

    def _bookings_of(self, station_id: str) -> list[Reservation]:
        self._get(station_id)
        return self._bookings[station_id]

    def _slot_free(self, station_id: str, t0: float, t1: float) -> bool:
        """True if at most ``slots - 1`` bookings overlap at every instant of ``[t0, t1)``."""
        slots = self._stations[station_id].slots
        over = [r for r in self._bookings[station_id] if r.overlaps(t0, max(t1, t0 + _EPS_S))]
        # Occupancy is piecewise constant and only rises at a booking start, so checking
        # t0 and every start inside the interval covers the maximum.
        points = [t0] + [r.start for r in over if r.start > t0]
        return all(sum(1 for r in over if r.start <= p < r.end) < slots for p in points)

    def _packs_out(
        self, station_id: str, t: float, held: Sequence[tuple[float, float]] = ()
    ) -> int:
        return sum(
            1
            for r in self._bookings[station_id]
            if r.pack_ready is not None and r.start <= t < r.pack_ready
        ) + sum(1 for a, b in held if a <= t < b)

    def _pack_free(
        self, station_id: str, t0: float, t1: float, held: Sequence[tuple[float, float]] = ()
    ) -> bool:
        """True if a spare pack stays free over ``[t0, t1)``."""
        stock = self._stations[station_id].batteries or 0
        starts = [r.start for r in self._bookings[station_id] if r.pack_ready is not None]
        points = [t0] + [a for a in [*starts, *(a for a, _ in held)] if t0 < a < t1]
        return all(self._packs_out(station_id, p, held) < stock for p in points)


# --------------------------------------------------------------------------------------
# Execution-side station state (Phase 4)
# --------------------------------------------------------------------------------------


@dataclass
class _Bay:
    """Runtime state of one station: slot holders, FIFO queue and swap-pack stock."""

    station: ChargingStation
    holders: list[str]
    queue: list[str]
    spare: int
    bench: list[float]  # times at which packs on the bench charger are full again


class StationRuntime:
    """Physical slots, queues and spare packs during a simulation run (PRD 9.3).

    ``StationScheduler`` books future intervals for planning. ``StationRuntime`` is what
    actually happens: a UAV that lands for a ``CHARGE`` or ``SWAP`` calls ``request`` each
    tick until it gets a slot. Slots go first come, first served, so at most ``slots`` UAVs
    hold one at any time. Swapped-out packs recharge on the bench (no slot) and return to
    stock when full.

    Args:
        stations: Station states. They are copied; keep them in sync with ``sync``.
    """

    def __init__(self, stations: list[ChargingStation] | tuple[ChargingStation, ...]) -> None:
        self._bays: dict[str, _Bay] = {
            s.id: _Bay(replace(s), [], [], s.batteries or 0, []) for s in stations
        }
        self._last_departure: dict[str, float] = {}
        self._field_departures: list[tuple[Vec3, float]] = []

    # --- queries ----------------------------------------------------------------------

    def station(self, station_id: str) -> ChargingStation:
        """Current state of a station (a copy)."""
        return replace(self._bay(station_id).station)

    def station_ids(self) -> tuple[str, ...]:
        """All station ids, in config order."""
        return tuple(self._bays)

    def occupancy(self, station_id: str) -> int:
        """Slots in use."""
        return len(self._bay(station_id).holders)

    def queue_length(self, station_id: str) -> int:
        """UAVs waiting for a slot."""
        return len(self._bay(station_id).queue)

    def spare_packs(self, station_id: str) -> int:
        """Charged spare packs in stock (0 for a station that cannot swap)."""
        return self._bay(station_id).spare

    def holds_slot(self, station_id: str, uav_id: str) -> bool:
        """True if ``uav_id`` holds a slot at ``station_id``."""
        return uav_id in self._bay(station_id).holders

    def can_swap(self, station_id: str) -> bool:
        """True if the station is online, swap-capable and has a charged spare pack."""
        b = self._bay(station_id)
        return b.station.online and b.station.swap_time_s is not None and b.spare > 0

    def near(self, pos: Vec3, within_m: float) -> str | None:
        """Id of the closest station within ``within_m`` (horizontal), or ``None``."""
        best: tuple[float, str] | None = None
        for sid, b in self._bays.items():
            d = math.hypot(b.station.pos.x - pos.x, b.station.pos.y - pos.y)
            if d <= within_m and (best is None or d < best[0]):
                best = (d, sid)
        return best[1] if best else None

    # --- mutations --------------------------------------------------------------------

    def request_departure(self, station_id: str, t: float, interval_s: float) -> bool:
        """Take-off clearance: at most one departure per station every ``interval_s``."""
        last = self._last_departure.get(station_id)
        if last is not None and t - last < interval_s - _EPS_S:
            return False
        self._last_departure[station_id] = t
        return True

    def request_departure_at(self, pos: Vec3, t: float, interval_s: float, within_m: float) -> bool:
        """Take-off clearance away from any station (ADR 0015): at most one departure
        within ``within_m`` (horizontal) of ``pos`` every ``interval_s``."""
        self._field_departures = [
            (q, t0) for q, t0 in self._field_departures if t - t0 < interval_s - _EPS_S
        ]
        if any(math.hypot(q.x - pos.x, q.y - pos.y) <= within_m for q, _ in self._field_departures):
            return False
        self._field_departures.append((pos, t))
        return True

    def request(self, station_id: str, uav_id: str) -> bool:
        """Ask for a slot; join the queue if needed. Returns True once the slot is held.

        Raises:
            StationError: If the station is unknown.
        """
        b = self._bay(station_id)
        if uav_id in b.holders:
            return True
        if not b.station.online:
            return False
        if uav_id not in b.queue:
            b.queue.append(uav_id)
        if len(b.holders) < b.station.slots and b.queue[0] == uav_id:
            b.queue.pop(0)
            b.holders.append(uav_id)
            return True
        return False

    def release(self, station_id: str, uav_id: str) -> None:
        """Leave the slot or the queue (no-op if the UAV holds neither)."""
        b = self._bay(station_id)
        if uav_id in b.holders:
            b.holders.remove(uav_id)
        if uav_id in b.queue:
            b.queue.remove(uav_id)

    def take_pack(self, station_id: str, recharge_s: float, t: float) -> bool:
        """Swap: take a spare pack and put the old one on the bench until ``t + recharge_s``.

        Returns False (and changes nothing) if no spare pack is in stock.
        """
        b = self._bay(station_id)
        if not self.can_swap(station_id):
            return False
        b.spare -= 1
        b.bench.append(t + recharge_s)
        return True

    def step(self, t: float) -> None:
        """Return bench packs that are full by ``t`` to stock."""
        for b in self._bays.values():
            done = [r for r in b.bench if r <= t + _EPS_S]
            if done:
                b.bench = [r for r in b.bench if r > t + _EPS_S]
                b.spare += len(done)

    def sync(self, station: ChargingStation) -> tuple[str, ...]:
        """Copy a station's online flag and position. Going offline evicts and returns every
        slot holder and queued UAV."""
        b = self._bay(station.id)
        was_online = b.station.online
        b.station.online = station.online
        b.station.pos = station.pos
        if was_online and not station.online:
            evicted = (*b.holders, *b.queue)
            b.holders.clear()
            b.queue.clear()
            return evicted
        return ()

    def _bay(self, station_id: str) -> _Bay:
        try:
            return self._bays[station_id]
        except KeyError:
            raise StationError(f"unknown station {station_id}") from None
