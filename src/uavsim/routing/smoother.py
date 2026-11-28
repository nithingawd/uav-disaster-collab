"""``PathSmoother``: shortcutting and clearance-checked B-spline smoothing (PRD 9.4).

1. **Shortcutting** (string pulling). From each kept point, the smoother extends the
   straight line to later points for as long as the line is clear and costs no more than
   the original sub-path. It measures cost with the grid's composite cost, so a shortcut
   never trades a detour for a risky or headwind-heavy line.
2. **B-spline**. A clamped cubic B-spline uses the shortcut points as its control polygon,
   so it passes through both ends and rounds the corners inside the turn. The smoother
   samples it about every half voxel and checks every sample segment with the grid's
   conservative voxel walk. If any segment fails, it refines the control polygon (cuts
   each corner at 1/4 and 3/4, which pulls the curve toward the polyline) and tries again,
   up to ``max_refine`` times. If all attempts fail, it returns the shortcut polyline.
"""

from collections.abc import Sequence

import numpy as np
from scipy.interpolate import BSpline

from uavsim.core.geometry import path_length
from uavsim.core.types import Vec3
from uavsim.routing.base import PathSmootherLike
from uavsim.routing.grid import CostProfile, VoxelGrid


class PathSmoother(PathSmootherLike):
    """Shortcut and optionally spline-smooth a clear polyline.

    Args:
        spline: Apply B-spline smoothing after shortcutting.
        max_refine: Corner-cutting refinements to try before giving up on the spline.
        sample_frac: Spline sample spacing as a fraction of the horizontal voxel size.
    """

    def __init__(self, spline: bool = True, max_refine: int = 3, sample_frac: float = 0.5) -> None:
        self.spline = spline
        self.max_refine = max_refine
        self.sample_frac = sample_frac

    def smooth(self, grid: VoxelGrid, profile: CostProfile, points: Sequence[Vec3]) -> list[Vec3]:
        """Shortcut, then spline-smooth, ``points`` (end points are kept exactly)."""
        pts = self.shortcut(grid, profile, points)
        if self.spline and len(pts) >= 3:
            curve = self.bspline(grid, pts)
            if curve is not None:
                return curve
        return pts

    @staticmethod
    def shortcut(grid: VoxelGrid, profile: CostProfile, points: Sequence[Vec3]) -> list[Vec3]:
        """Greedy forward string pulling; never increases the composite cost."""
        n = len(points)
        if n <= 2:
            return list(points)
        seg = [grid.line_cost(points[k], points[k + 1], profile)[1] for k in range(n - 1)]
        out = [points[0]]
        i = 0
        while i < n - 1:
            j = i + 1
            along = seg[i]
            while j + 1 < n:
                along_next = along + seg[j]
                ok, c, _ = grid.line_cost(points[i], points[j + 1], profile)
                if not ok or c > along_next + 1e-9:
                    break
                j += 1
                along = along_next
            out.append(points[j])
            i = j
        return out

    def bspline(self, grid: VoxelGrid, points: Sequence[Vec3]) -> list[Vec3] | None:
        """Clear cubic B-spline through the ends of ``points``, or ``None`` if none found."""
        ctrl = np.asarray(points, dtype=np.float64)
        step = grid.res_xy * self.sample_frac
        for _ in range(self.max_refine + 1):
            curve = _sample_clamped(ctrl, step)
            if all(grid.segment_free(curve[k], curve[k + 1]) for k in range(len(curve) - 1)):
                return curve
            ctrl = _cut_corners(ctrl)
        return None


def _sample_clamped(ctrl: np.ndarray, step: float) -> list[Vec3]:
    n = len(ctrl)
    k = min(3, n - 1)
    inner = np.linspace(0.0, 1.0, n - k + 1)[1:-1]
    knots = np.concatenate([np.zeros(k + 1), inner, np.ones(k + 1)])
    spline = BSpline(knots, ctrl, k)
    length = path_length([Vec3(*p) for p in ctrl])
    m = max(2, int(np.ceil(length / step)) + 1)
    pts = spline(np.linspace(0.0, 1.0, m))
    out = [Vec3(float(p[0]), float(p[1]), float(p[2])) for p in pts]
    out[0] = Vec3(*map(float, ctrl[0]))
    out[-1] = Vec3(*map(float, ctrl[-1]))
    return out


def _cut_corners(ctrl: np.ndarray) -> np.ndarray:
    """Chaikin corner cutting that keeps the two end points."""
    a, b = ctrl[:-1], ctrl[1:]
    q = 0.75 * a + 0.25 * b
    r = 0.25 * a + 0.75 * b
    mid = np.empty((2 * len(a), 3))
    mid[0::2] = q
    mid[1::2] = r
    return np.vstack([ctrl[:1], mid[1:-1], ctrl[-1:]])
