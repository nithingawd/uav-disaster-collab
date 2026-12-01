import pytest
from shapely.geometry import box

from uavsim.core.errors import EventError
from uavsim.core.types import Vec3
from uavsim.world.hazards import FireHazard, FloodHazard, HazardManager, NoFlyZone

CALM = lambda p: Vec3(0, 0, 0)  # noqa: E731
EAST = lambda p: Vec3(5, 0, 0)  # noqa: E731


def _run(h: HazardManager, seconds: int, wind=CALM) -> None:  # type: ignore[no-untyped-def]
    for _ in range(seconds):
        h.step(h.t + 1, 1.0, wind)


def test_fire_grows_and_caps() -> None:
    h = HazardManager()
    h.add_fire(FireHazard("F", 0, 0, 100, growth_mps=0.5, max_radius_m=200))
    _run(h, 100)
    assert h.fires["F"].radius_m == pytest.approx(150)
    _run(h, 1000)
    assert h.fires["F"].radius_m == 200


def test_fire_drifts_with_wind() -> None:
    h = HazardManager()
    h.add_fire(FireHazard("F", 1000, 1000, 50, drift_factor=0.1))
    _run(h, 100, EAST)
    assert h.fires["F"].cx == pytest.approx(1050)
    assert h.fires["F"].cy == pytest.approx(1000)


def test_flood_expands_over_time() -> None:
    h = HazardManager()
    h.add_flood(FloodHazard("W", box(0, 0, 100, 100), expansion_mps=1.0))
    a0 = h.floods["W"].footprint_at(0).area
    _run(h, 50)
    assert h.floods["W"].footprint_at(h.t).area > a0
    assert h.is_flooded(Vec3(140, 50, 0))
    assert not h.is_flooded(Vec3(160, 50, 0))


def test_flood_update_is_continuous() -> None:
    h = HazardManager()
    h.add_flood(FloodHazard("W", box(0, 0, 100, 100), expansion_mps=1.0))
    _run(h, 50)
    before = h.floods["W"].footprint_at(h.t).area
    h.update("W", {"expansion_mps": 0.0})
    _run(h, 50)
    assert h.floods["W"].footprint_at(h.t).area == pytest.approx(before)


def test_nfz_time_window_and_altitude() -> None:
    h = HazardManager()
    h.add_nfz(NoFlyZone("N", box(0, 0, 100, 100), 50, 150, active_from=10, active_until=20))
    p = Vec3(50, 50, 100)
    assert not h.is_blocked(p)
    _run(h, 15)
    assert h.is_blocked(p)
    assert not h.is_blocked(Vec3(50, 50, 20))
    assert h.segment_blocked(Vec3(-50, 50, 100), Vec3(150, 50, 100))
    assert not h.segment_blocked(Vec3(-50, 50, 200), Vec3(150, 50, 200))
    _run(h, 10)
    assert not h.is_blocked(p)


def test_buffer_extends_blocking() -> None:
    h = HazardManager()
    h.add_fire(FireHazard("F", 0, 0, 100))
    p = Vec3(120, 0, 50)
    assert not h.is_blocked(p)
    assert h.is_blocked(p, buffer_m=50)
    assert h.segment_blocked(Vec3(-200, 130, 50), Vec3(200, 130, 50), buffer_m=50)


def test_duplicate_and_unknown_ids() -> None:
    h = HazardManager()
    h.add_fire(FireHazard("F", 0, 0, 10))
    with pytest.raises(EventError):
        h.add_flood(FloodHazard("F", box(0, 0, 1, 1), 0))
    with pytest.raises(EventError):
        h.remove("nope")
    with pytest.raises(EventError):
        h.update("nope", {})
    h.remove("F")
    assert not h.fires


def test_fire_spread_margin_stops_at_max_radius() -> None:
    """The planning margin does not grow a capped fire past its cap (open issue 8)."""
    f = FireHazard("F", 0.0, 0.0, 90.0, growth_mps=1.0, drift_factor=0.1, max_radius_m=100.0)
    assert f.spread_m(60.0, 0.0) == pytest.approx(10.0)
    assert f.spread_m(60.0, 5.0) == pytest.approx(10.0 + 0.1 * 5.0 * 60.0)
    assert FireHazard("G", 0.0, 0.0, 90.0, growth_mps=1.0).spread_m(60.0, 0.0) == 60.0
