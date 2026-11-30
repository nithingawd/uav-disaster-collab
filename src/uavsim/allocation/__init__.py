"""Task allocation (PRD 9.6). Importing the package registers the built-in allocators."""

from uavsim.allocation import alns as _alns  # noqa: F401  (alns)
from uavsim.allocation import auction as _auction  # noqa: F401  (sequential_auction)
from uavsim.allocation import cbba as _cbba  # noqa: F401  (cbba)
from uavsim.allocation import ea_cbba as _ea_cbba  # noqa: F401  (energy_aware_cbba)
from uavsim.allocation import greedy as _greedy  # noqa: F401  (registers greedy_nearest)
from uavsim.allocation import hungarian as _hungarian  # noqa: F401  (hungarian_rolling)
from uavsim.allocation import insertion as _insertion  # noqa: F401  (energy_aware_insertion)
from uavsim.allocation import milp as _milp  # noqa: F401  (milp_exact)
from uavsim.allocation.base import (
    AllocationContext,
    PlanBuilder,
    TaskAllocator,
    available_allocators,
    make_allocator,
    register_allocator,
)
from uavsim.allocation.greedy import GreedyNearest
from uavsim.allocation.validator import PlanViolation, validate_plan

__all__ = [
    "AllocationContext",
    "GreedyNearest",
    "PlanBuilder",
    "PlanViolation",
    "TaskAllocator",
    "available_allocators",
    "make_allocator",
    "register_allocator",
    "validate_plan",
]
