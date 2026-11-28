"""Path planning: voxel grid, A*, Theta*, D* Lite, coverage, smoothing, deconfliction (PRD 9.4).

Importing the package registers the built-in planners (``routing.planner``).
"""

from uavsim.routing.astar import AStar3D
from uavsim.routing.base import (
    Path,
    PathPlanner,
    PlanConstraints,
    available_planners,
    make_planner,
    register_planner,
)
from uavsim.routing.coverage import CoveragePlan, CoveragePlanner, CoverageRoute
from uavsim.routing.deconflict import (
    Deconflictor,
    DeconflictRequest,
    ReservationTable,
    Resolution,
    TimedPath,
)
from uavsim.routing.dstar_lite import DStarLite
from uavsim.routing.grid import VoxelGrid
from uavsim.routing.smoother import PathSmoother
from uavsim.routing.theta_star import ThetaStar3D

__all__ = [
    "AStar3D",
    "CoveragePlan",
    "CoveragePlanner",
    "CoverageRoute",
    "DStarLite",
    "DeconflictRequest",
    "Deconflictor",
    "Path",
    "PathPlanner",
    "PathSmoother",
    "PlanConstraints",
    "ReservationTable",
    "Resolution",
    "ThetaStar3D",
    "TimedPath",
    "VoxelGrid",
    "available_planners",
    "make_planner",
    "register_planner",
]
