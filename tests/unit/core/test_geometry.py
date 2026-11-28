import math

import pytest
from shapely.geometry import box

from uavsim.core.geometry import (
    bounds_contain,
    buffer_polygon,
    circle,
    dist2,
    dist3,
    lerp,
    path_length,
    point_in_polygon,
    polygon_from_coords,
    segment_intersects_polygon,
    segment_intersects_prism,
)
from uavsim.core.types import Vec3

SQUARE = box(10, 10, 20, 20)


def test_distances() -> None:
    a, b = Vec3(0, 0, 0), Vec3(3, 4, 12)
    assert dist2(a, b) == 5
    assert dist3(a, b) == 13


def test_path_length_and_lerp() -> None:
    pts = [Vec3(0, 0, 0), Vec3(3, 4, 0), Vec3(3, 4, 10)]
    assert path_length(pts) == 15
    assert path_length(pts[:1]) == 0
    assert lerp(pts[0], pts[1], 0.5) == Vec3(1.5, 2, 0)


def test_polygon_from_coords_valid() -> None:
    p = polygon_from_coords([[0, 0], [4, 0], [4, 3]])
    assert p.area == 6


def test_polygon_from_coords_needs_three_vertices() -> None:
    with pytest.raises(ValueError, match="at least 3 vertices"):
        polygon_from_coords([[0, 0], [1, 1]])


def test_polygon_from_coords_rejects_bowtie() -> None:
    with pytest.raises(ValueError, match="invalid"):
        polygon_from_coords([[0, 0], [2, 2], [2, 0], [0, 2]])


def test_segment_crossing_polygon() -> None:
    assert segment_intersects_polygon(Vec3(0, 15, 50), Vec3(30, 15, 50), SQUARE)


def test_segment_missing_polygon() -> None:
    assert not segment_intersects_polygon(Vec3(0, 0, 0), Vec3(30, 5, 0), SQUARE)


def test_segment_touching_corner_counts() -> None:
    assert segment_intersects_polygon(Vec3(0, 0, 0), Vec3(10, 10, 0), SQUARE)


def test_segment_inside_polygon() -> None:
    assert segment_intersects_polygon(Vec3(12, 12, 0), Vec3(18, 18, 0), SQUARE)


def test_degenerate_segment_is_point_test() -> None:
    assert segment_intersects_polygon(Vec3(15, 15, 0), Vec3(15, 15, 9), SQUARE)
    assert not segment_intersects_polygon(Vec3(5, 5, 0), Vec3(5, 5, 9), SQUARE)


def test_prism_passed_above() -> None:
    assert not segment_intersects_prism(Vec3(0, 15, 100), Vec3(30, 15, 100), SQUARE, 0, 60)


def test_prism_passed_through_slab() -> None:
    assert segment_intersects_prism(Vec3(0, 15, 30), Vec3(30, 15, 30), SQUARE, 0, 60)


def test_prism_climbing_out_before_footprint() -> None:
    # Climbs from 0 to 100 m over x in [0, 30]; leaves the 0-20 m slab at x = 6, before x = 10.
    assert not segment_intersects_prism(Vec3(0, 15, 0), Vec3(30, 15, 100), SQUARE, 0, 20)


def test_prism_descending_into_footprint() -> None:
    # Descends from 100 to 0 m; inside the 0-60 m slab for x >= 12, which overlaps [10, 20].
    assert segment_intersects_prism(Vec3(0, 15, 100), Vec3(30, 15, 0), SQUARE, 0, 60)


def test_prism_rejects_inverted_range() -> None:
    with pytest.raises(ValueError):
        segment_intersects_prism(Vec3(0, 0, 0), Vec3(1, 1, 1), SQUARE, 10, 5)


def test_buffer_grows_and_shrinks() -> None:
    grown = buffer_polygon(SQUARE, 5)
    shrunk = buffer_polygon(SQUARE, -2)
    assert grown.area > SQUARE.area > shrunk.area
    assert grown.contains(SQUARE)
    assert shrunk.area == pytest.approx(36)


def test_buffer_shrinks_to_empty() -> None:
    assert buffer_polygon(SQUARE, -6).is_empty


def test_buffered_polygon_catches_near_miss() -> None:
    a, b = Vec3(0, 22, 0), Vec3(30, 22, 0)  # passes 2 m north of the square
    assert not segment_intersects_polygon(a, b, SQUARE)
    assert segment_intersects_polygon(a, b, buffer_polygon(SQUARE, 3))


def test_circle_area_and_validation() -> None:
    c = circle(0, 0, 10)
    assert c.area == pytest.approx(math.pi * 100, rel=0.01)
    with pytest.raises(ValueError):
        circle(0, 0, 0)


def test_point_in_polygon_boundary() -> None:
    assert point_in_polygon(Vec3(10, 15, 0), SQUARE)
    assert not point_in_polygon(Vec3(9.9, 15, 0), SQUARE)


def test_bounds_contain() -> None:
    assert bounds_contain(Vec3(0, 100, 0), 100, 100)
    assert not bounds_contain(Vec3(-1, 50, 0), 100, 100)
