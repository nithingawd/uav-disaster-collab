"""Helpers for allocation tests (imported by conftest and test modules)."""

from typing import Any

from uavsim.core.config import Config
from uavsim.core.types import Plan
from uavsim.sim.engine import SimEngine
from uavsim.world.world import WorldSnapshot


def with_allocation(cfg: Config, **upd: Any) -> Config:
    """``cfg`` with ``allocation`` fields replaced (``milp`` and ``alns`` take dicts)."""
    for key in ("milp", "alns", "cbba"):
        if key in upd:
            upd[key] = getattr(cfg.allocation, key).model_copy(update=upd[key])
    return cfg.model_copy(update={"allocation": cfg.allocation.model_copy(update=upd)})


def allocate(eng: SimEngine) -> tuple[WorldSnapshot, Plan]:
    """One allocation round at the engine's current time."""
    snap = eng.world.snapshot({a.id: a.progress for a in eng._order})
    return snap, eng.allocator.allocate(snap, eng.current_plan(), eng.oracle, eng.energy)
