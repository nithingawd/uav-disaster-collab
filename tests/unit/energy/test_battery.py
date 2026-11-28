"""Battery model: usable window, Peukert-like loss, CC-CV charging, swaps, cycle counter."""

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from uavsim.core.types import UAVSpec
from uavsim.energy.battery import BatteryModel, BatteryState

PACK = BatteryModel(capacity_wh=250.0, usable_fraction=0.9, peukert_k=0.05, max_power_w=2500.0)


def test_floor_and_usable() -> None:
    assert PACK.floor_wh == pytest.approx(25.0)
    assert PACK.usable_wh == pytest.approx(225.0)


def test_from_spec(specs: dict[str, UAVSpec]) -> None:
    bm = BatteryModel.from_spec(specs["SCOUT"], 0.85)
    assert bm.capacity_wh == 250
    assert bm.usable_fraction == 0.85
    assert bm.max_power_w == pytest.approx(10 * 250)
    assert bm.peukert_k == 0.05


def test_efficiency_and_draw() -> None:
    assert PACK.efficiency(0.0) == 1.0
    assert PACK.efficiency(500.0) == pytest.approx(1 - 0.05 * 500 / 2500)
    assert PACK.efficiency(1e9) == 0.5  # clamped
    assert PACK.draw_wh(500.0, 3600.0) == pytest.approx(500.0 / 0.99)
    lossless = BatteryModel(100.0)
    assert lossless.draw_wh(100.0, 36.0) == pytest.approx(1.0)


def test_cc_cv_charge_times() -> None:
    bm = BatteryModel(capacity_wh=100.0)
    # CC: 0 -> 80 Wh at 400 W = 0.2 h
    assert bm.charge_time_s(0.0, 80.0, 400.0) == pytest.approx(720.0)
    # CV: 80 -> 100 Wh at half rate (200 W) = 0.1 h
    assert bm.charge_time_s(80.0, 100.0, 400.0) == pytest.approx(360.0)
    assert bm.charge_time_s(0.0, 100.0, 400.0) == pytest.approx(1080.0)
    assert bm.charge_time_s(90.0, 50.0, 400.0) == 0.0
    assert bm.charge_time_s(0.0, 500.0, 400.0) == pytest.approx(1080.0)  # clamped to full
    with pytest.raises(ValueError):
        bm.charge_time_s(0.0, 10.0, 0.0)


def test_soc_after_charge() -> None:
    bm = BatteryModel(capacity_wh=100.0)
    assert bm.soc_after_charge(0.0, 720.0, 400.0) == pytest.approx(80.0)
    assert bm.soc_after_charge(70.0, 360.0, 400.0) == pytest.approx(80.0 + 200 * (270 / 3600))
    assert bm.soc_after_charge(50.0, 1e6, 400.0) == 100.0
    with pytest.raises(ValueError):
        bm.soc_after_charge(0.0, 1.0, -1.0)


@given(
    a=st.floats(0, 1000),
    b=st.floats(0, 1000),
    power=st.floats(50, 5000),
)
def test_charge_time_and_soc_after_charge_are_inverse(a: float, b: float, power: float) -> None:
    bm = BatteryModel(capacity_wh=1000.0)
    lo, hi = min(a, b), max(a, b)
    dt = bm.charge_time_s(lo, hi, power)
    assert bm.soc_after_charge(lo, dt, power) == pytest.approx(hi, abs=1e-6)


def test_invalid_parameters() -> None:
    with pytest.raises(ValueError):
        BatteryModel(0.0)
    with pytest.raises(ValueError):
        BatteryModel(10.0, usable_fraction=0.0)
    with pytest.raises(ValueError):
        BatteryModel(10.0, cc_cv_knee=1.5)


def test_battery_state_cycle() -> None:
    s = BatteryState(PACK, soc_wh=250.0)
    s.discharge(200.0)
    assert s.soc_wh == pytest.approx(50.0)
    assert not s.depleted
    s.discharge(30.0)
    assert s.depleted
    assert s.discharge(1e6) == 0.0  # clamped
    assert s.discharged_wh == pytest.approx(250.0)
    assert s.cycles == pytest.approx(1.0)
    added = s.charge(3600.0, 100.0)
    assert added == pytest.approx(100.0)
    s.swap()
    assert s.soc_wh == 250.0 and s.swaps == 1
    assert s.cycles == pytest.approx(1.0)  # counters survive a swap
    with pytest.raises(ValueError):
        s.discharge(-1.0)
    with pytest.raises(ValueError):
        BatteryState(PACK, soc_wh=math.inf)
