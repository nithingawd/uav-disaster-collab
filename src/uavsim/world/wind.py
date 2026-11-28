"""Spatially varying, time-varying wind field (PRD 9.2).

The field is a coarse grid (``cell_size_m``) per altitude band. Each cell's vector follows
an Ornstein-Uhlenbeck process around the mean wind, updated every ``update_period_s``.
The mean grows with altitude by a 1/7 power law (reference height 10 m). Queries
interpolate bilinearly in (x, y) and linearly between bands in z.
"""

import math

import numpy as np

from uavsim.core.config import WindConfig
from uavsim.core.types import Vec3

_REF_HEIGHT_M = 10.0
_SHEAR_EXPONENT = 1.0 / 7.0


class WindField:
    """Wind field; advance with ``advance_to(t)``, query with ``wind_at(pos)``.

    Args:
        cfg: Wind configuration.
        size_m: World extent.
        altitude_bands_m: Altitudes (m) at which the grid is defined.
        rng: Seeded generator (use ``RNGFactory.stream("wind")``).
    """

    def __init__(
        self,
        cfg: WindConfig,
        size_m: tuple[float, float],
        altitude_bands_m: tuple[float, ...],
        rng: np.random.Generator,
    ) -> None:
        self.cfg = cfg
        self.size_m = size_m
        self.bands = np.asarray(altitude_bands_m, dtype=np.float64)
        self._rng = rng
        self.nx = max(2, math.ceil(size_m[0] / cfg.cell_size_m) + 1)
        self.ny = max(2, math.ceil(size_m[1] / cfg.cell_size_m) + 1)
        self.mean = np.asarray(cfg.mean_mps, dtype=np.float64)
        self.sigma = cfg.turbulence_sigma
        self.epoch = 0
        self._phi = math.exp(-cfg.update_period_s / cfg.correlation_time_s)
        shape = (len(self.bands), self.ny, self.nx, 2)
        self.grid = self._mean_grid() + self.sigma * rng.standard_normal(shape)

    def _shear(self) -> np.ndarray:
        return (np.maximum(self.bands, 1.0) / _REF_HEIGHT_M) ** _SHEAR_EXPONENT

    def _mean_grid(self) -> np.ndarray:
        shear = self._shear()[:, None, None, None]
        return np.broadcast_to(shear * self.mean, (len(self.bands), self.ny, self.nx, 2)).copy()

    def set_mean(self, mean_mps: tuple[float, float], sigma: float | None = None) -> None:
        """Change the mean wind (and optionally turbulence); the OU state relaxes to it."""
        self.mean = np.asarray(mean_mps, dtype=np.float64)
        if sigma is not None:
            self.sigma = sigma

    def advance_to(self, t: float) -> None:
        """Run OU updates for every period boundary crossed up to time ``t``."""
        target = math.floor(t / self.cfg.update_period_s + 1e-9)
        while self.epoch < target:
            mu = self._mean_grid()
            noise = self._rng.standard_normal(self.grid.shape)
            self.grid = mu + self._phi * (self.grid - mu)
            self.grid += self.sigma * math.sqrt(1 - self._phi**2) * noise
            self.epoch += 1

    def wind_at(self, pos: Vec3) -> Vec3:
        """Horizontal wind vector (m/s) at ``pos``; ``z`` component is always 0."""
        gx = min(max(pos.x / self.cfg.cell_size_m, 0.0), self.nx - 1.0)
        gy = min(max(pos.y / self.cfg.cell_size_m, 0.0), self.ny - 1.0)
        ix, iy = min(int(gx), self.nx - 2), min(int(gy), self.ny - 2)
        fx, fy = gx - ix, gy - iy
        g = self.grid
        layer = (
            g[:, iy, ix] * (1 - fx) * (1 - fy)
            + g[:, iy, ix + 1] * fx * (1 - fy)
            + g[:, iy + 1, ix] * (1 - fx) * fy
            + g[:, iy + 1, ix + 1] * fx * fy
        )
        wx = float(np.interp(pos.z, self.bands, layer[:, 0]))
        wy = float(np.interp(pos.z, self.bands, layer[:, 1]))
        return Vec3(wx, wy, 0.0)
