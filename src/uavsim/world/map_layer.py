"""Height map and occupancy queries (PRD 9.2)."""

import math

import numpy as np

from uavsim.core.geometry import dist3, lerp
from uavsim.core.types import Vec3
from uavsim.world.city_gen import Building, CityMap


class MapLayer:
    """2.5D obstacle map backed by a height raster.

    A point is *occupied* if it is outside the world rectangle, below ground, or at or
    below the roof of the building in its cell.
    """

    def __init__(
        self,
        heights: np.ndarray,
        res_m: float,
        size_m: tuple[float, float],
        buildings: tuple[Building, ...] = (),
    ) -> None:
        if heights.ndim != 2:
            raise ValueError(f"heights must be 2D, got shape {heights.shape}")
        self.heights = heights
        self.res_m = res_m
        self.size_m = size_m
        self.buildings = buildings

    @classmethod
    def from_city(cls, city: CityMap) -> "MapLayer":
        """Wrap a generated city."""
        return cls(city.heights, city.res_m, city.size_m, city.buildings)

    @property
    def shape(self) -> tuple[int, int]:
        """Raster shape ``(ny, nx)``."""
        ny, nx = self.heights.shape
        return int(ny), int(nx)

    def in_bounds(self, x: float, y: float) -> bool:
        """True if ``(x, y)`` lies inside the world rectangle."""
        return 0.0 <= x <= self.size_m[0] and 0.0 <= y <= self.size_m[1]

    def cell_of(self, x: float, y: float) -> tuple[int, int]:
        """Raster index ``(iy, ix)`` of the cell containing ``(x, y)`` (clamped)."""
        ny, nx = self.shape
        ix = min(max(math.floor(x / self.res_m), 0), nx - 1)
        iy = min(max(math.floor(y / self.res_m), 0), ny - 1)
        return iy, ix

    def height_at(self, x: float, y: float) -> float:
        """Obstacle height (m) at ``(x, y)``; 0 for streets and open ground."""
        iy, ix = self.cell_of(x, y)
        return float(self.heights[iy, ix])

    def is_occupied(self, p: Vec3, clearance_m: float = 0.0) -> bool:
        """True if ``p`` is out of bounds, underground, or inside a building (+clearance)."""
        if not self.in_bounds(p.x, p.y) or p.z < 0:
            return True
        h = self.height_at(p.x, p.y)
        return h > 0 and p.z <= h + clearance_m

    def segment_clear(self, a: Vec3, b: Vec3, clearance_m: float = 0.0) -> bool:
        """True if straight segment ``a -> b`` stays in free space.

        Samples at half the raster resolution, which cannot skip a whole cell.
        """
        n = max(1, math.ceil(dist3(a, b) / (self.res_m / 2)))
        return all(not self.is_occupied(lerp(a, b, i / n), clearance_m) for i in range(n + 1))

    def max_height(self) -> float:
        """Tallest obstacle on the map."""
        return float(self.heights.max(initial=0.0))
