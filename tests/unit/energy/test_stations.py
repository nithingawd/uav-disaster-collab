"""StationScheduler: reservations, queueing, swap inventory, online/offline, moves."""

import math

import pytest

from uavsim.core.errors import StationError
from uavsim.core.types import ChargingStation, Vec3
from uavsim.energy.stations import StationScheduler


def make() -> StationScheduler:
    return StationScheduler(
        [
            ChargingStation(
                "A", Vec3(0, 0, 0), slots=2, charge_power_w=600, swap_time_s=None, mobile=False
            ),
            ChargingStation(
                "S",
                Vec3(100, 0, 0),
                slots=1,
                charge_power_w=400,
                swap_time_s=90,
                mobile=False,
                batteries=2,
            ),
            ChargingStation(
                "M", Vec3(500, 500, 0), slots=1, charge_power_w=400, swap_time_s=None, mobile=True
            ),
        ]
    )


def test_books_immediately_when_free_then_queues() -> None:
    s = make()
    r1 = s.reserve("U1", "A", 100.0, 600.0)
    r2 = s.reserve("U2", "A", 100.0, 600.0)
    r3 = s.reserve("U3", "A", 200.0, 300.0)
    assert (r1.start, r2.start) == (100.0, 100.0)
    assert r3.start == 700.0 and r3.end == 1000.0  # waits for the first slot to free
    assert s.occupancy("A", 150.0) == 2
    assert s.occupancy("A", 700.0) == 1  # r1, r2 ended; r3 started
    assert s.queue_length("A", 150.0) == 1
    assert s.expected_wait("A", 200.0, 300.0) == pytest.approx(500.0)
    assert [r.id for r in s.reservations("A")] == [r1.id, r2.id, r3.id]


def test_backfills_a_gap_that_fits() -> None:
    s = make()
    s.reserve("U1", "S", 0.0, 100.0)
    s.reserve("U2", "S", 500.0, 100.0)
    gap = s.reserve("U3", "S", 50.0, 300.0)
    assert gap.start == 100.0
    too_long = s.earliest_start("S", 50.0, 450.0)
    assert too_long == 600.0


def test_cancel_frees_the_slot() -> None:
    s = make()
    r1 = s.reserve("U1", "S", 0.0, 100.0)
    assert s.earliest_start("S", 0.0, 50.0) == 100.0
    assert s.cancel(r1.id) == r1
    assert s.earliest_start("S", 0.0, 50.0) == 0.0
    with pytest.raises(StationError):
        s.cancel(r1.id)


def test_offline_station_cancels_and_rejects() -> None:
    s = make()
    done = s.reserve("U1", "A", 0.0, 100.0)
    live = s.reserve("U2", "A", 50.0, 500.0)
    future = s.reserve("U3", "A", 900.0, 100.0)
    dropped = s.set_online("A", False, t=200.0)
    assert {r.id for r in dropped} == {live.id, future.id}
    assert s.reservations("A") == (done,)
    assert s.earliest_start("A", 300.0, 10.0) is None
    assert math.isinf(s.expected_wait("A", 300.0, 10.0))
    assert s.online_stations()[0].id == "S"
    with pytest.raises(StationError, match="offline"):
        s.reserve("U4", "A", 300.0, 10.0)
    assert s.set_online("A", True, t=400.0) == ()
    assert s.reserve("U4", "A", 300.0, 10.0).start == 300.0


def test_swap_consumes_inventory_until_pack_recharged() -> None:
    s = make()
    a = s.reserve("U1", "S", 0.0, 90.0, "SWAP", recharge_s=1000.0)
    b = s.reserve("U2", "S", 0.0, 90.0, "SWAP", recharge_s=1000.0)
    assert (a.start, b.start) == (0.0, 90.0)  # one slot
    assert a.pack_ready == 1090.0 and b.pack_ready == 1180.0
    assert s.spare_packs("S", 100.0) == 0
    c = s.reserve("U3", "S", 200.0, 90.0, "SWAP", recharge_s=10.0)
    assert c.start == 1090.0  # waits for a recharged pack, not for the slot
    assert s.spare_packs("S", 1100.0) == 0
    assert s.spare_packs("S", 1200.0) == 2
    # charging (no pack needed) is not blocked by inventory
    assert s.earliest_start("S", 200.0, 50.0) == 200.0


def test_swap_rejected_where_impossible() -> None:
    s = make()
    assert s.earliest_start("A", 0.0, 90.0, "SWAP") is None
    with pytest.raises(StationError, match="cannot swap"):
        s.reserve("U1", "A", 0.0, 90.0, "SWAP")
    assert s.spare_packs("A", 0.0) == 0


def test_move_only_mobile() -> None:
    s = make()
    r = s.reserve("U1", "M", 0.0, 60.0)
    assert s.move("M", Vec3(900, 900, 0)) == (r,)
    assert s.station("M").pos == Vec3(900, 900, 0)
    with pytest.raises(StationError, match="not mobile"):
        s.move("A", Vec3(1, 1, 0))


def test_scheduler_copies_input_stations() -> None:
    st = ChargingStation("X", Vec3(0, 0, 0), 1, 100.0, None, mobile=True)
    s = StationScheduler([st])
    s.set_online("X", False, 0.0)
    assert st.online  # caller's object untouched
    s.station("X").online = True
    assert not s.station("X").online  # station() returns a copy


def test_bad_requests() -> None:
    s = make()
    with pytest.raises(StationError, match="unknown station"):
        s.reserve("U1", "Z", 0.0, 10.0)
    with pytest.raises(StationError, match="duration"):
        s.reserve("U1", "A", 0.0, 0.0)
    assert s.earliest_start("A", 0.0, -1.0) is None
    assert s.station_ids() == ("A", "S", "M")
