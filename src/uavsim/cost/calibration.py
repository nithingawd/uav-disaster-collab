"""Detour-factor calibration for the fast Cost Oracle (PRD 9.5, 10.1).

The fast estimate multiplies straight-line distance by a *detour factor*. The factor is
fitted so that the estimate's horizontal energy matches the exact (planned) path's energy:

    r = (E_exact - E_vertical) / E_horizontal(factor = 1)

``r`` absorbs both the longer ground track and the extra climbs over obstacles that the
straight line ignores. ``DetourCalibration`` keeps the median ``r`` per region (the cell of
the leg's midpoint, ``cost.region_size_m``) and falls back to the global median where a
region has fewer than ``cost.min_region_samples`` samples. Factors are clamped to
``[0.5, 5]``.
"""

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path as FsPath
from typing import TYPE_CHECKING, Any

import numpy as np

from uavsim.core.types import UAVSpec, Vec3
from uavsim.routing.grid import VoxelGrid

if TYPE_CHECKING:
    from uavsim.cost.oracle import CostOracle

_MIN_FACTOR, _MAX_FACTOR = 0.5, 5.0


@dataclass
class DetourCalibration:
    """Regional detour factors for one UAV class."""

    region_size_m: float
    default: float
    factors: dict[tuple[int, int], float] = field(default_factory=dict)
    global_factor: float | None = None
    n_samples: int = 0

    def region(self, a: Vec3, b: Vec3) -> tuple[int, int]:
        """Region key of leg ``a -> b`` (cell of its midpoint)."""
        mx, my = (a.x + b.x) / 2, (a.y + b.y) / 2
        return math.floor(mx / self.region_size_m), math.floor(my / self.region_size_m)

    def factor(self, a: Vec3, b: Vec3) -> float:
        """Detour factor for leg ``a -> b``."""
        f = self.factors.get(self.region(a, b))
        if f is not None:
            return f
        return self.global_factor if self.global_factor is not None else self.default

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "region_size_m": self.region_size_m,
            "default": self.default,
            "global_factor": self.global_factor,
            "n_samples": self.n_samples,
            "factors": [[k[0], k[1], v] for k, v in sorted(self.factors.items())],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DetourCalibration":
        """Inverse of ``to_dict``."""
        return cls(
            region_size_m=float(data["region_size_m"]),
            default=float(data["default"]),
            factors={(int(i), int(j)): float(v) for i, j, v in data["factors"]},
            global_factor=data["global_factor"],
            n_samples=int(data["n_samples"]),
        )

    def save(self, path: str | FsPath) -> None:
        """Write as JSON."""
        FsPath(path).write_text(json.dumps(self.to_dict(), indent=1))

    @classmethod
    def load(cls, path: str | FsPath) -> "DetourCalibration":
        """Read from JSON."""
        return cls.from_dict(json.loads(FsPath(path).read_text()))


def sample_pairs(
    grid: VoxelGrid,
    rng: np.random.Generator,
    n: int,
    min_dist_m: float = 300.0,
    altitudes: Sequence[float] | None = None,
) -> list[tuple[Vec3, Vec3]]:
    """``n`` random pairs of free voxel centres at least ``min_dist_m`` apart horizontally.

    ``altitudes`` restricts the endpoints to the nearest grid levels.
    """
    levels = None if altitudes is None else sorted({grid.level_of(z) for z in altitudes})
    free = grid.free_indices(levels)
    out: list[tuple[Vec3, Vec3]] = []
    while len(out) < n:
        i, j = rng.choice(free, 2)
        a, b = grid.center(int(i)), grid.center(int(j))
        if math.hypot(a.x - b.x, a.y - b.y) >= min_dist_m:
            out.append((a, b))
    return out


def calibrate(
    oracle: "CostOracle",
    spec: UAVSpec,
    pairs: Sequence[tuple[Vec3, Vec3]],
    payload_kg: float = 0.0,
) -> DetourCalibration:
    """Fit regional detour factors for ``spec`` from exact queries on ``pairs``.

    Pairs with no path are skipped.
    """
    cfg = oracle.cfg
    cal = DetourCalibration(cfg.region_size_m, cfg.default_detour)
    by_region: dict[tuple[int, int], list[float]] = {}
    ratios: list[float] = []
    for a, b in pairs:
        exact = oracle.exact(spec, a, b, 0.0, payload_kg)
        if not exact.feasible:
            continue
        e_h, e_v = oracle.fast_parts(spec, a, b, payload_kg)
        if e_h <= 1e-9:
            continue
        r = min(max((exact.energy_wh - e_v) / e_h, _MIN_FACTOR), _MAX_FACTOR)
        ratios.append(r)
        by_region.setdefault(cal.region(a, b), []).append(r)
    if ratios:
        cal.global_factor = float(np.median(ratios))
    cal.factors = {
        k: float(np.median(v)) for k, v in by_region.items() if len(v) >= cfg.min_region_samples
    }
    cal.n_samples = len(ratios)
    return cal
