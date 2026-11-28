"""Property: the station scheduler never exceeds slot capacity or swap inventory."""

from dataclasses import dataclass

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from uavsim.core.errors import StationError
from uavsim.core.types import ChargingStation, Vec3
from uavsim.energy.stations import Reservation, StationScheduler


@dataclass(frozen=True)
class Reserve:
    station: int
    t: float
    duration: float
    swap: bool
    recharge: float


@dataclass(frozen=True)
class Cancel:
    pick: int


@dataclass(frozen=True)
class Toggle:
    station: int
    online: bool
    t: float


station_strategy = st.builds(
    lambda slots, swap, packs: (slots, swap, packs),
    st.integers(1, 3),
    st.booleans(),
    st.integers(0, 3),
)
times = st.floats(0, 10_000, allow_nan=False)
ops = st.lists(
    st.one_of(
        st.builds(
            Reserve, st.integers(0, 2), times, st.floats(1, 3000), st.booleans(), st.floats(0, 4000)
        ),
        st.builds(Cancel, st.integers(0, 1000)),
        st.builds(Toggle, st.integers(0, 2), st.booleans(), times),
    ),
    max_size=40,
)


def check_invariants(sched: StationScheduler) -> None:
    """Brute-force capacity and inventory checks, independent of the scheduler internals."""
    for sid in sched.station_ids():
        st_ = sched.station(sid)
        books = sched.reservations(sid)
        for r in books:
            assert r.end > r.start
            in_use = [b for b in books if b.start <= r.start < b.end]
            assert len(in_use) <= st_.slots, f"{sid}: {len(in_use)} > {st_.slots} slots"
            if r.kind == "SWAP":
                assert st_.swap_time_s is not None and st_.batteries
                out = [
                    b
                    for b in books
                    if b.pack_ready is not None and b.start <= r.start < b.pack_ready
                ]
                assert len(out) <= st_.batteries, f"{sid}: {len(out)} packs out"


@settings(max_examples=200, deadline=None)
@given(layout=st.lists(station_strategy, min_size=3, max_size=3), program=ops)
def test_station_capacity_property(
    layout: list[tuple[int, bool, int]], program: list[object]
) -> None:
    stations = [
        ChargingStation(
            f"S{i}",
            Vec3(i * 100.0, 0, 0),
            slots=slots,
            charge_power_w=500.0,
            swap_time_s=90.0 if swap else None,
            mobile=False,
            batteries=packs if swap else None,
        )
        for i, (slots, swap, packs) in enumerate(layout)
    ]
    sched = StationScheduler(stations)
    made: list[Reservation] = []
    for op in program:
        if isinstance(op, Reserve):
            sid = f"S{op.station}"
            st_ = sched.station(sid)
            kind = "SWAP" if op.swap else "CHARGE"
            possible = st_.online and (
                kind == "CHARGE" or (st_.swap_time_s is not None and bool(st_.batteries))
            )
            try:
                r = sched.reserve("U", sid, op.t, op.duration, kind, op.recharge)
            except StationError:
                assert not possible, "a possible booking was refused"
            else:
                assert possible
                assert r.start >= op.t and r.end - r.start == pytest.approx(op.duration)
                made.append(r)
        elif isinstance(op, Cancel):
            live = sched.reservations()
            if live:
                sched.cancel(live[op.pick % len(live)].id)
        elif isinstance(op, Toggle):
            sid = f"S{op.station}"
            dropped = sched.set_online(sid, op.online, op.t)
            if not op.online:
                assert all(r.end > op.t for r in dropped)
                assert all(r.end <= op.t for r in sched.reservations(sid))
        check_invariants(sched)
