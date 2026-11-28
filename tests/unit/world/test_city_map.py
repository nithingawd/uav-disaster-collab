import numpy as np
import pytest

from uavsim.core.config import CityGenConfig
from uavsim.core.rng import make_rng
from uavsim.core.types import Vec3
from uavsim.world.city_gen import generate_city
from uavsim.world.map_layer import MapLayer

CFG = CityGenConfig(block_size_m=200, street_width_m=30, max_building_m=120)


def _city(seed: int = 1, size: float = 2000.0):  # type: ignore[no-untyped-def]
    return generate_city(CFG, (size, size), 25.0, make_rng(seed, "city"))


def test_city_is_deterministic() -> None:
    a, b = _city(1), _city(1)
    assert a.heights.tobytes() == b.heights.tobytes()
    assert a.buildings == b.buildings


def test_city_varies_with_seed() -> None:
    assert not np.array_equal(_city(1).heights, _city(2).heights)


def test_heights_within_limits() -> None:
    c = _city()
    assert c.heights.shape == (80, 80)
    assert c.heights.max() <= 120
    assert all(3.0 <= b.height_m <= 120 for b in c.buildings)


def test_streets_are_open() -> None:
    c = _city()
    # Cell centres at x = 12.5 m (+ k * 200 m) lie on the north-south streets.
    for k in range(10):
        ix = int((k * 200 + 12.5) // 25)
        assert np.all(c.heights[:, ix] == 0)


def test_raster_matches_footprints() -> None:
    c = _city()
    m = MapLayer.from_city(c)
    b = max(c.buildings, key=lambda x: x.height_m)
    cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
    assert m.height_at(cx, cy) == pytest.approx(b.height_m)


def test_occupancy_queries() -> None:
    c = _city()
    m = MapLayer.from_city(c)
    b = max(c.buildings, key=lambda x: x.height_m)
    cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
    assert m.is_occupied(Vec3(cx, cy, b.height_m - 1))
    assert not m.is_occupied(Vec3(cx, cy, b.height_m + 1))
    assert m.is_occupied(Vec3(cx, cy, b.height_m + 1), clearance_m=5)
    assert m.is_occupied(Vec3(-1, 0, 50))
    assert m.is_occupied(Vec3(10, 10, -1))
    assert not m.is_occupied(Vec3(12.5, 500, 1))  # street


def test_segment_clear() -> None:
    c = _city()
    m = MapLayer.from_city(c)
    top = m.max_height()
    assert m.segment_clear(Vec3(100, 100, top + 10), Vec3(1900, 1900, top + 10))
    b = max(c.buildings, key=lambda x: x.height_m)
    cy = (b.y0 + b.y1) / 2
    assert not m.segment_clear(Vec3(b.x0 - 20, cy, 1), Vec3(b.x1 + 20, cy, 1))
