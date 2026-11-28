"""Task allocation (PRD 9.6). Importing the package registers the built-in allocators."""

from uavsim.allocation import greedy as _greedy  # noqa: F401  (registers greedy_nearest)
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
