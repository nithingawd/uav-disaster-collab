"""Procedural city generator (PRD 3.2, 9.2).

Produces a Manhattan-style grid: streets of ``street_width_m`` every ``block_size_m``,
each block split into 1 or 4 building lots (or left empty as a park). Building heights
are taller near the city centre and capped at ``max_building_m``. The result is a 2.5D
height raster plus the building footprints that produced it.
"""

import math
from dataclasses import dataclass

import numpy as np
from shapely.geometry import Polygon, box

from uavsim.core.config import CityGenConfig

_SETBACK_M = 5.0
_MIN_BUILDING_M = 3.0


@dataclass(frozen=True)
class Building:
    """Axis-aligned building footprint with a flat roof."""

    id: int
    x0: float
    y0: float
    x1: float
    y1: float
    height_m: float

    @property
    def footprint(self) -> Polygon:
        """Footprint as a Shapely polygon."""
        return box(self.x0, self.y0, self.x1, self.y1)


@dataclass(frozen=True)
class CityMap:
    """Output of the generator.

    Attributes:
        heights: ``(ny, nx)`` float32 raster of building heights in metres; row ``i``
            covers ``y in [i*res, (i+1)*res)``.
        res_m: Cell size in metres.
        size_m: World extent ``(size_x, size_y)``.
        buildings: Footprints in generation order.
    """

    heights: np.ndarray
    res_m: float
    size_m: tuple[float, float]
    buildings: tuple[Building, ...]


def generate_city(
    cfg: CityGenConfig,
    size_m: tuple[float, float],
    res_m: float,
    rng: np.random.Generator,
) -> CityMap:
    """Generate a city deterministically from ``rng``.

    Args:
        cfg: Generator parameters.
        size_m: World extent in metres.
        res_m: Raster cell size in metres.
        rng: Seeded generator (use ``RNGFactory.stream("city")``).
    """
    sx, sy = size_m
    nx, ny = math.ceil(sx / res_m), math.ceil(sy / res_m)
    heights = np.zeros((ny, nx), dtype=np.float32)
    cx, cy = sx / 2, sy / 2
    radius = 0.35 * math.hypot(sx, sy) / 2
    bsize, street = cfg.block_size_m, cfg.street_width_m

    buildings: list[Building] = []
    n_bx, n_by = math.ceil(sx / bsize), math.ceil(sy / bsize)
    for by in range(n_by):
        for bx in range(n_bx):
            x0, y0 = bx * bsize + street, by * bsize + street
            x1, y1 = min((bx + 1) * bsize, sx), min((by + 1) * bsize, sy)
            if x1 - x0 < 2 * _SETBACK_M + res_m or y1 - y0 < 2 * _SETBACK_M + res_m:
                continue
            if rng.random() < cfg.park_fraction:
                continue
            split = rng.random() < 0.5
            lots = _split_lot(x0, y0, x1, y1) if split else [(x0, y0, x1, y1)]
            for lx0, ly0, lx1, ly1 in lots:
                mx, my = (lx0 + lx1) / 2, (ly0 + ly1) / 2
                downtown = math.exp(-((math.hypot(mx - cx, my - cy) / radius) ** 2))
                h = float(rng.lognormal(math.log(8.0 + 60.0 * downtown), 0.45))
                h = round(min(max(h, _MIN_BUILDING_M), cfg.max_building_m), 1)
                b = Building(
                    id=len(buildings),
                    x0=lx0 + _SETBACK_M,
                    y0=ly0 + _SETBACK_M,
                    x1=lx1 - _SETBACK_M,
                    y1=ly1 - _SETBACK_M,
                    height_m=h,
                )
                buildings.append(b)
                _rasterize(heights, b, res_m)
    return CityMap(heights=heights, res_m=res_m, size_m=(sx, sy), buildings=tuple(buildings))


def _split_lot(
    x0: float, y0: float, x1: float, y1: float
) -> list[tuple[float, float, float, float]]:
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    return [(x0, y0, mx, my), (mx, y0, x1, my), (x0, my, mx, y1), (mx, my, x1, y1)]


def _rasterize(heights: np.ndarray, b: Building, res: float) -> None:
    """Mark every cell whose centre lies inside the footprint."""
    ix0 = math.ceil(b.x0 / res - 0.5)
    ix1 = math.floor(b.x1 / res - 0.5)
    iy0 = math.ceil(b.y0 / res - 0.5)
    iy1 = math.floor(b.y1 / res - 0.5)
    if ix1 < ix0 or iy1 < iy0:
        return
    region = heights[iy0 : iy1 + 1, ix0 : ix1 + 1]
    np.maximum(region, b.height_m, out=region)
