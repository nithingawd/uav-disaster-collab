"""StationRuntime: slots, FIFO queue, outages, swap packs, departures (PRD 9.3)."""

from dataclasses import replace

import pytest

from uavsim.core.errors import StationError
from uavsim.core.types import ChargingStation, Vec3

ST = ChargingStation(
    "S",
    Vec3(100.0, 100.0, 0.0),
    slots=2,
    charge_power_w=400,
    swap_time_s=90,
    mobile=False,
    batteries=1,
)


def _rt():
    from uavsim.energy.stations import StationRuntime

    return StationRuntime([ST])


def test_slots_are_first_come_first_served():
    rt = _rt()
    assert rt.request("S", "A") and rt.request("S", "B")
    assert not rt.request("S", "C") and not rt.request("S", "D")
    assert rt.occupancy("S") == 2 and rt.queue_length("S") == 2
    rt.release("S", "A")
    assert not rt.request("S", "D")  # C is ahead of D
    assert rt.request("S", "C") and rt.holds_slot("S", "C")
    assert rt.queue_length("S") == 1


def test_offline_evicts_holders_and_queue_and_refuses_requests():
    rt = _rt()
    rt.request("S", "A")
    rt.request("S", "B")
    rt.request("S", "C")
    evicted = rt.sync(replace(ST, online=False))
    assert evicted == ("A", "B", "C")
    assert rt.occupancy("S") == 0 and not rt.request("S", "A")
    rt.sync(ST)
    assert rt.request("S", "A")


def test_swap_pack_goes_to_the_bench_and_returns_when_charged():
    rt = _rt()
    assert rt.can_swap("S")
    assert rt.take_pack("S", recharge_s=600.0, t=10.0)
    assert not rt.can_swap("S") and not rt.take_pack("S", 600.0, 11.0)
    rt.step(609.0)
    assert rt.spare_packs("S") == 0
    rt.step(610.0)
    assert rt.spare_packs("S") == 1


def test_departure_interval():
    rt = _rt()
    assert rt.request_departure("S", 0.0, 10.0)
    assert not rt.request_departure("S", 9.0, 10.0)
    assert rt.request_departure("S", 10.0, 10.0)


def test_near_and_unknown_station():
    rt = _rt()
    assert rt.near(Vec3(150.0, 100.0, 0.0), 100.0) == "S"
    assert rt.near(Vec3(500.0, 100.0, 0.0), 100.0) is None
    with pytest.raises(StationError):
        rt.request("X", "A")
