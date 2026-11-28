"""Geometry helpers (Shapely-based, PRD 9.1).

2D operations work on the horizontal (x, y) plane. 3D obstacles are vertical prisms: a
footprint polygon plus a ``[z_min, z_max]`` altitude range.
"""

import math
from collections.abc import Iterable, Sequence

from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry

from uavsim.core.types import Vec3

_MIN_BUFFER_M = 1e-6


def dist2(a: Vec3, b: Vec3) -> float:
    """Horizontal (x, y) distance in metres."""
    return math.hypot(b.x - a.x, b.y - a.y)


def dist3(a: Vec3, b: Vec3) -> float:
    """Euclidean 3D distance in metres."""
    return math.sqrt((b.x - a.x) ** 2 + (b.y - a.y) ** 2 + (b.z - a.z) ** 2)


def path_length(points: Sequence[Vec3]) -> float:
    """Total 3D length of a polyline."""
    return sum(dist3(points[i], points[i + 1]) for i in range(len(points) - 1))


def lerp(a: Vec3, b: Vec3, s: float) -> Vec3:
    """Point at fraction ``s`` in [0, 1] along segment ``a -> b``."""
    return Vec3(a.x + (b.x - a.x) * s, a.y + (b.y - a.y) * s, a.z + (b.z - a.z) * s)


def polygon_from_coords(coords: Iterable[Sequence[float]]) -> Polygon:
    """Build a valid polygon from ``[[x, y], ...]``.

    Raises:
        ValueError: If fewer than 3 vertices are given or the polygon is invalid
            (self-intersecting or zero area).
    """
    pts = [(float(c[0]), float(c[1])) for c in coords]
    if len(pts) < 3:
        raise ValueError(f"a polygon needs at least 3 vertices, got {len(pts)}")
    poly = Polygon(pts)
    if not poly.is_valid or poly.area <= 0:
        raise ValueError(f"polygon is invalid (self-intersecting or zero area): {pts}")
    return poly


def circle(center_x: float, center_y: float, radius: float, quad_segs: int = 16) -> Polygon:
    """Polygonal approximation of a circle."""
    if radius <= 0:
        raise ValueError(f"radius must be > 0, got {radius}")
    return Point(center_x, center_y).buffer(radius, quad_segs=quad_segs)


def buffer_polygon(poly: BaseGeometry, distance_m: float) -> BaseGeometry:
    """Grow (``distance_m > 0``) or shrink (``< 0``) a geometry by a margin.

    Shrinking past the polygon's inradius returns an empty geometry. Margins below 1 um are
    a no-op: GEOS returns an *empty* polygon for subnormal distances such as 5e-248.
    """
    if abs(distance_m) < _MIN_BUFFER_M:
        return poly
    return poly.buffer(distance_m)


def point_in_polygon(p: Vec3, poly: BaseGeometry) -> bool:
    """True if ``p`` lies inside ``poly`` or on its boundary (2D)."""
    return bool(poly.intersects(Point(p.x, p.y)))


def segment_intersects_polygon(a: Vec3, b: Vec3, poly: BaseGeometry) -> bool:
    """True if the horizontal projection of segment ``a -> b`` touches ``poly``."""
    if a.x == b.x and a.y == b.y:
        return point_in_polygon(a, poly)
    return bool(LineString([(a.x, a.y), (b.x, b.y)]).intersects(poly))


def segment_intersects_prism(
    a: Vec3, b: Vec3, footprint: BaseGeometry, z_min: float, z_max: float
) -> bool:
    """True if 3D segment ``a -> b`` passes through a vertical prism.

    The segment is clipped to the prism's altitude slab first, then its horizontal
    projection is tested against the footprint.
    """
    if z_min > z_max:
        raise ValueError(f"z_min ({z_min}) must be <= z_max ({z_max})")
    dz = b.z - a.z
    if dz == 0:
        if not z_min <= a.z <= z_max:
            return False
        return segment_intersects_polygon(a, b, footprint)
    s0 = (z_min - a.z) / dz
    s1 = (z_max - a.z) / dz
    lo, hi = max(0.0, min(s0, s1)), min(1.0, max(s0, s1))
    if lo > hi:
        return False
    return segment_intersects_polygon(lerp(a, b, lo), lerp(a, b, hi), footprint)


def bounds_contain(p: Vec3, size_x: float, size_y: float) -> bool:
    """True if ``p`` lies inside the world rectangle ``[0, size_x] x [0, size_y]``."""
    return 0.0 <= p.x <= size_x and 0.0 <= p.y <= size_y
