from hypothesis import given
from hypothesis import strategies as st
from shapely.geometry import box

from uavsim.core.geometry import (
    buffer_polygon,
    lerp,
    segment_intersects_polygon,
    segment_intersects_prism,
)
from uavsim.core.types import Vec3

coord = st.floats(-100, 100, allow_nan=False)
alt = st.floats(0, 200, allow_nan=False)
pt = st.builds(Vec3, coord, coord, alt)
SQUARE = box(-20, -20, 20, 20)


@given(pt, pt)
def test_unbounded_prism_equals_2d_test(a: Vec3, b: Vec3) -> None:
    assert segment_intersects_prism(a, b, SQUARE, -1e9, 1e9) == segment_intersects_polygon(
        a, b, SQUARE
    )


@given(pt, pt, st.floats(0, 50))
def test_buffer_is_monotone(a: Vec3, b: Vec3, margin: float) -> None:
    if segment_intersects_polygon(a, b, SQUARE):
        assert segment_intersects_polygon(a, b, buffer_polygon(SQUARE, margin))


@given(pt, pt, st.floats(0, 1))
def test_prism_hit_implies_sampled_point_is_never_falsely_clear(a: Vec3, b: Vec3, s: float) -> None:
    # Any sampled point that is inside the prism means the segment must intersect it.
    p = lerp(a, b, s)
    inside = SQUARE.contains(box(p.x, p.y, p.x, p.y).centroid) and 50 <= p.z <= 100
    if inside:
        assert segment_intersects_prism(a, b, SQUARE, 50, 100)
