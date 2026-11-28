"""Path-planner interface, path type and planner registry (PRD 9.4).

``PathPlanner.plan(start, goal, uav_spec, t, constraints) -> Path`` is a template method:

1. Get the cost profile for the class and payload from the grid.
2. Connect start and goal to free voxels (vertical take-off and landing connectors).
3. Run the subclass's ``_search`` between the two voxels.
4. Smooth the polyline (``routing.smoothing``), keeping the connectors fixed.
5. Integrate the energy model with this grid's wind, and the risk field, along the result.

Planners are strategies: ``routing.planner`` names a registered factory.
"""

import math
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from uavsim.core.config import RoutingConfig
from uavsim.core.errors import ConfigError, NoPathError
from uavsim.core.geometry import dist3
from uavsim.core.types import UAVSpec, Vec3
from uavsim.energy.models import EnergyModel
from uavsim.routing.grid import CostProfile, VoxelGrid


@dataclass(frozen=True)
class PlanConstraints:
    """Per-query options.

    Attributes:
        payload_kg: Payload carried along the path.
        z_min: Lowest altitude the grid part of the path may use (``None`` = lowest level).
        z_max: Highest altitude the grid part of the path may use (``None`` = highest).
        smoothing: Override ``routing.smoothing`` for this query.
        max_expansions: Search budget; exceeding it raises ``NoPathError``.
    """

    payload_kg: float = 0.0
    z_min: float | None = None
    z_max: float | None = None
    smoothing: bool | None = None
    max_expansions: int = 20_000_000


@dataclass(frozen=True)
class Path:
    """A planned path and its predicted cost.

    ``segment_times`` / ``segment_energy`` are per waypoint pair (energy model with this
    grid's wind). ``risk`` is the exposure ``sum(risk_density * dt)``. ``search_cost`` is
    the planner's objective value for the unsmoothed path.
    """

    waypoints: tuple[Vec3, ...]
    time_s: float
    energy_wh: float
    risk: float
    length_m: float
    search_cost: float
    planner: str
    expansions: int
    segment_times: tuple[float, ...] = field(default_factory=tuple)
    segment_energy: tuple[float, ...] = field(default_factory=tuple)

    @property
    def feasible(self) -> bool:
        """False if some leg cannot be flown (e.g. a headwind above ``max_speed``)."""
        return math.isfinite(self.energy_wh) and math.isfinite(self.time_s)

    def cost(self, weights: tuple[float, float, float]) -> float:
        """``w_t * time + w_e * energy + w_r * risk`` of the evaluated path."""
        wt, we, wr = weights
        return wt * self.time_s + we * self.energy_wh + wr * self.risk


@dataclass(frozen=True)
class SearchResult:
    """Output of a planner's grid search: voxel waypoints (turn points) and their cost."""

    voxels: tuple[int, ...]
    cost: float
    expansions: int


class PathSmootherLike(ABC):
    """What ``PathPlanner`` needs from a smoother (see ``routing.smoother``)."""

    @abstractmethod
    def smooth(self, grid: VoxelGrid, profile: CostProfile, points: Sequence[Vec3]) -> list[Vec3]:
        """Smoothed version of ``points`` with the same end points, clear of obstacles."""


class PathPlanner(ABC):
    """Strategy interface for 3D path planning (PRD 9.4).

    Args:
        grid: Planning grid (airspace snapshot).
        model: Energy model used for edge costs and path evaluation.
        cfg: ``routing:`` configuration (cost weights, smoothing flag).
        smoother: Smoother used when smoothing is on (default ``PathSmoother``).
    """

    name: str = "abstract"

    def __init__(
        self,
        grid: VoxelGrid,
        model: EnergyModel,
        cfg: RoutingConfig,
        smoother: PathSmootherLike | None = None,
    ) -> None:
        self._grid = grid
        self.model = model
        self.cfg = cfg
        if smoother is None:
            from uavsim.routing.smoother import PathSmoother

            smoother = PathSmoother()
        self.smoother = smoother

    @property
    def grid(self) -> VoxelGrid:
        """Current planning grid."""
        return self._grid

    def set_grid(self, grid: VoxelGrid) -> None:
        """Replace the planning grid (D* Lite overrides this to repair its search tree)."""
        self._grid = grid

    def profile(self, spec: UAVSpec, payload_kg: float) -> CostProfile:
        """Cost profile of a class and payload on the current grid."""
        return self._grid.profile(spec, payload_kg, self.model, self.cfg.cost_weights)

    def plan(
        self,
        start: Vec3,
        goal: Vec3,
        uav_spec: UAVSpec,
        t: float = 0.0,
        constraints: PlanConstraints | None = None,
    ) -> Path:
        """Plan a collision-free path from ``start`` to ``goal`` for a UAV class.

        Raises:
            NoPathError: If start or goal cannot be connected to the grid, or no path exists.
        """
        c = constraints or PlanConstraints()
        grid = self._grid
        prof = self.profile(uav_spec, c.payload_kg)
        lz = grid.level_range(c.z_min, c.z_max)
        s_vox, s_conn = grid.connect(start, *lz)
        g_vox, g_conn = grid.connect(goal, *lz)
        if s_vox == g_vox:
            res = SearchResult((s_vox,), 0.0, 0)
        else:
            res = self._search(s_vox, g_vox, prof, lz, c)
        head = [start, *s_conn]
        tail = [*reversed(g_conn), goal]
        body = [grid.center(v) for v in res.voxels]
        smoothing = self.cfg.smoothing if c.smoothing is None else c.smoothing
        if smoothing and len(body) > 2:
            body = self.smoother.smooth(grid, prof, body)
        points = _dedupe([*head, *body, *tail])
        return self.evaluate(points, uav_spec, c.payload_kg, t, res.cost, res.expansions)

    @abstractmethod
    def _search(
        self,
        start: int,
        goal: int,
        profile: CostProfile,
        levels: tuple[int, int],
        constraints: PlanConstraints,
    ) -> SearchResult:
        """Grid search between two free voxels; raises ``NoPathError`` if none."""

    def evaluate(
        self,
        points: Sequence[Vec3],
        spec: UAVSpec,
        payload_kg: float,
        t: float = 0.0,
        search_cost: float = math.nan,
        expansions: int = 0,
    ) -> Path:
        """Energy, time and risk of flying ``points`` (this grid's wind)."""
        wind = self._grid.wind_fn()
        times: list[float] = []
        energy: list[float] = []
        clock = t
        for a, b in pairwise(points):
            seg = self.model.path_cost(spec, payload_kg, (a, b), wind, clock)
            times.append(seg.time_s)
            energy.append(seg.energy_wh)
            clock += seg.time_s if math.isfinite(seg.time_s) else 0.0
        total_t = sum(times)
        risk = self._grid.path_risk(points, times) if math.isfinite(total_t) else math.inf
        length = sum(dist3(a, b) for a, b in pairwise(points))
        return Path(
            waypoints=tuple(points),
            time_s=total_t,
            energy_wh=sum(energy),
            risk=risk,
            length_m=length,
            search_cost=search_cost,
            planner=self.name,
            expansions=expansions,
            segment_times=tuple(times),
            segment_energy=tuple(energy),
        )


def _dedupe(points: Sequence[Vec3]) -> list[Vec3]:
    out: list[Vec3] = []
    for p in points:
        if not out or dist3(out[-1], p) > 1e-9:
            out.append(p)
    if len(out) == 1:
        out.append(out[0])
    return out


def compress(chain: Sequence[int]) -> tuple[int, ...]:
    """Keep only the voxels of a neighbour chain where the step direction changes."""
    if len(chain) <= 2:
        return tuple(chain)
    keep = [chain[0]]
    for prev, cur, nxt in zip(chain, chain[1:], chain[2:], strict=False):
        if cur - prev != nxt - cur:
            keep.append(cur)
    keep.append(chain[-1])
    return tuple(keep)


def no_path(start: int, goal: int, grid: VoxelGrid, why: str = "no path") -> NoPathError:
    """``NoPathError`` naming the two voxel centres."""
    return NoPathError(f"{why}: {grid.center(start)} -> {grid.center(goal)}")


# --------------------------------------------------------------------------------------
# Registry (``routing.planner`` names an entry)
# --------------------------------------------------------------------------------------

PlannerFactory = Callable[[VoxelGrid, EnergyModel, RoutingConfig], PathPlanner]
_REGISTRY: dict[str, PlannerFactory] = {}


def register_planner(name: str, factory: PlannerFactory) -> None:
    """Register ``factory`` under ``name``; names must be unique."""
    if name in _REGISTRY:
        raise ValueError(f"planner {name!r} is already registered")
    _REGISTRY[name] = factory


def available_planners() -> tuple[str, ...]:
    """Registered planner names, sorted."""
    return tuple(sorted(_REGISTRY))


def make_planner(name: str, grid: VoxelGrid, model: EnergyModel, cfg: RoutingConfig) -> PathPlanner:
    """Build the registered planner ``name`` (``routing.planner`` in the config)."""
    try:
        factory = _REGISTRY[name]
    except KeyError:
        raise ConfigError(
            f"routing.planner: unknown planner {name!r}; available: {list(available_planners())}"
        ) from None
    return factory(grid, model, cfg)
