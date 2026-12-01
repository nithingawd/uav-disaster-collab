"""Energy-Aware CBBA (PRD 10.6), registered as ``energy_aware_cbba``.

It extends ``cbba`` in three ways:

- **Charging-stop insertion.** A task that no position can take without running below
  reserve may still be bid on if the energy policy can add a charging stop (PRD 10.4,
  ``RouteKit.options``). The bundle score then includes the stop's time, energy and
  queueing.
- **Bid warping.** With ``allocation.cbba.bid_warping``, the bid on the k-th bundle task
  is ``min(c, y[b_{k-1}])``, so bids are non-increasing along a bundle. Energy terms make
  the scores non-DMG, and warping restores CBBA's convergence guarantee.
- **Station-reservation consensus.** With ``allocation.cbba.reservation_consensus``,
  every agent also sends the stops of its current path (``StopBooking``: station and
  slot interval, stamped with the round the path was made), with what it has learned
  of the others' stops. An agent whose stop would push a station past its slots, counting
  only the stops with priority over it, loses. Priority goes to the earlier stamp, then
  the lower agent id.
  - The loser books the winners' stops in the planning station table (under
    ``tentative_id``) and re-plans its route, which re-inserts its charging stop: it queues
    later or goes to another station.
  - If the route still conflicts or is no longer feasible, the loser releases every
    bundle task from the first task after the conflicting stop.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from uavsim.allocation.base import register_allocator
from uavsim.allocation.cbba import CBBAAgent, CBBAAllocator, RouteScorer, tentative_id
from uavsim.allocation.insertion import RouteKit
from uavsim.allocation.objective import RouteState
from uavsim.core.errors import StationError


@dataclass(frozen=True)
class StopBooking:
    """A charging stop as announced in consensus: station, slot interval, owner, stamp."""

    station_id: str
    start: float
    end: float
    owner: str
    stamp: int


def _prior(a: StopBooking, b: StopBooking) -> bool:
    """``a`` takes the slot before ``b``: earlier stamp, then lower owner id."""
    return (a.stamp, a.owner) < (b.stamp, b.owner)


def conflicting(
    own: Sequence[StopBooking],
    others: Mapping[str, Sequence[StopBooking]],
    slots: Mapping[str, int],
) -> list[int]:
    """Indexes of ``own`` stops that do not fit next to the stops with priority over them.

    A stop conflicts if, at some instant of its interval, the overlapping prior stops at
    the same station already fill every slot.
    """
    out: list[int] = []
    for idx, r in enumerate(own):
        win = [
            o
            for lst in others.values()
            for o in lst
            if o.station_id == r.station_id and _prior(o, r) and o.start < r.end and r.start < o.end
        ]
        if not win:
            continue
        points = {r.start} | {o.start for o in win if o.start > r.start}
        peak = max(sum(1 for o in win if o.start <= p < o.end) for p in points)
        if peak + 1 > slots.get(r.station_id, 0):
            out.append(idx)
    return out


_Known = dict[str, tuple[int, tuple[StopBooking, ...]]]


def prior_owners(view: _Known, stamp: int, agent_id: str) -> list[str]:
    """Owners in ``view`` whose stops have priority over ``agent_id``'s (stamped
    ``stamp``): earlier stamp, then lower id. A loser books only these before it re-plans;
    the others yield to it."""
    return sorted(o for o, (st, _) in view.items() if o != agent_id and (st, o) < (stamp, agent_id))


class ReservationConsensus:
    """Consensus hooks carrying station reservations (see the module docstring)."""

    def __init__(self, kit: RouteKit, scorer: RouteScorer) -> None:
        self.kit = kit
        self.scorer = scorer
        self.slots = {
            sid: kit.energy.stations.station(sid).slots for sid in kit.energy.stations.station_ids()
        }
        self.view: dict[str, _Known] = {}
        self._stamp: dict[str, tuple[tuple[str, ...], int]] = {}
        self._booked: dict[str, int] = {}
        self._own: dict[str, int] = {}  # stops in each agent's last payload
        self.conflicts = 0

    def bookings(self, agent: CBBAAgent, round_: int) -> tuple[StopBooking, ...]:
        """The stops of ``agent``'s current path, stamped with the round it was made."""
        path = tuple(agent.path)
        prev = self._stamp.get(agent.id)
        if prev is None or prev[0] != path:
            self._stamp[agent.id] = prev = (path, round_)
        st = self.scorer.path_state(agent.id, path)
        return self._stops(agent.id, st, prev[1])

    def _stops(self, owner: str, st: RouteState, stamp: int) -> tuple[StopBooking, ...]:
        if not st.feasible:
            return ()
        stations = self.kit.energy.stations
        bm = self.kit.energy.battery(st.uav.spec)
        out: list[StopBooking] = []
        for step in self.kit.stop_steps(st):
            iv = stations.stop_interval(step, bm)
            if iv is None or step.target_id is None:
                continue
            _, start, dur, _ = iv
            out.append(StopBooking(step.target_id, start, start + dur, owner, stamp))
        return tuple(out)

    def payload(self, agent: CBBAAgent, round_: int) -> object:
        """Own stops plus every stop learned so far (owner -> (stamp, stops))."""
        known: _Known = dict(self.view.get(agent.id, {}))
        if agent.bids:
            own = self.bookings(agent, round_)
            known[agent.id] = (self._stamp[agent.id][1], own)
            self._own[agent.id] = len(own)
        else:
            self._own[agent.id] = 0
        return known

    def size(self, agent: CBBAAgent) -> int:
        """Stops carried in ``agent``'s payload: its own (as last sent) and the learned ones."""
        learned = sum(len(b) for o, (_, b) in self.view.get(agent.id, {}).items() if o != agent.id)
        return self._own.get(agent.id, 0) + learned

    def on_receive(self, agent: CBBAAgent, sender: str, payload: object, round_: int) -> int | None:
        """Merge the sender's stops; on a lost slot, re-plan or release (module docstring)."""
        assert isinstance(payload, dict)
        view = self.view.setdefault(agent.id, {})
        for owner, (stamp, books) in sorted(payload.items()):
            if owner == agent.id:
                continue
            if owner not in view or stamp > view[owner][0]:
                view[owner] = (stamp, books)
        if not agent.bids or not agent.path:
            return None
        own = self.bookings(agent, round_)
        others = {o: b for o, (_, b) in view.items()}
        if not conflicting(own, others, self.slots):
            return None
        self.conflicts += 1
        old = self.scorer.path_state(agent.id, agent.path)
        for o in prior_owners(view, self._stamp[agent.id][1], agent.id):
            self._book(o, view[o])
        self.scorer.invalidate(agent.id)
        new = self.scorer.path_state(agent.id, agent.path)
        if new.feasible:
            self._stamp.pop(agent.id, None)
            if not conflicting(self.bookings(agent, round_), others, self.slots):
                return None
        return _cut_after_first_stop(agent, old)

    def _book(self, owner: str, entry: tuple[int, tuple[StopBooking, ...]]) -> None:
        """Book ``owner``'s announced stops in the planning table (once per stamp)."""
        stamp, books = entry
        if self._booked.get(owner) == stamp:
            return
        stations = self.kit.energy.stations
        stations.cancel_uav(tentative_id(owner), self.kit.t)
        for b in books:
            try:
                stations.reserve(tentative_id(owner), b.station_id, b.start, b.end - b.start)
            except StationError:
                continue
        self._booked[owner] = stamp


def _cut_after_first_stop(agent: CBBAAgent, state: RouteState) -> int | None:
    """Bundle index to release from: the earliest-added task after the first stop."""
    after: list[str] = []
    seen_stop = False
    for it in state.items:
        if it.kind != "TASK":
            seen_stop = True
        elif seen_stop:
            after.append(it.target_id)
    idx = [agent.bundle.index(j) for j in after if j in agent.bundle]
    return min(idx) if idx else None


class EnergyAwareCBBA(CBBAAllocator):
    """CBBA with charging-stop insertion, bid warping and reservation consensus."""

    name = "energy_aware_cbba"
    charging = True

    def warp(self) -> bool:
        """``allocation.cbba.bid_warping``."""
        return self.ctx.cfg.allocation.cbba.bid_warping

    def hooks(self, kit: RouteKit, scorer: RouteScorer) -> ReservationConsensus | None:
        """Reservation consensus, if enabled."""
        if not self.ctx.cfg.allocation.cbba.reservation_consensus:
            return None
        return ReservationConsensus(kit, scorer)


register_allocator(EnergyAwareCBBA.name, EnergyAwareCBBA)
