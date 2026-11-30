"""Coordination modes: which UAVs are planned together, by which allocator (PRD 9.7).

Each allocation the fleet is split into *planning groups* (ADR 0013 D5):

- **GCS group**: the UAVs with a comm path to any ground station. Stations are treated
  as one ground control station (ground backhaul), so this is one group even when its
  UAVs reach different stations.
- **Isolated groups**: the other connected components of the comm graph.

Policies (``coordination.mode``):

- ``centralized``: only the GCS group is planned, with ``allocation.algorithm``.
  Disconnected UAVs fall back to the lost-link reflex.
- ``decentralized``: every group is planned with ``coordination.decentralized_algorithm``
  (CBBA; the GCS acts as a consensus relay). Every group sees every task; a task claimed
  by two groups is only ever executed once (the engine's execution guard).
- ``hybrid`` (default): the GCS group uses ``allocation.algorithm``, isolated groups use
  ``coordination.decentralized_algorithm``. While a GCS group exists and some isolated
  group has a member inside an active blackout region, a PENDING task inside a blackout
  is offered only to those dark groups, and any other PENDING task only to the GCS
  group. Groups isolated by range alone get no PENDING tasks; with no dark group, the GCS
  group sees every task. Tasks that are not PENDING are visible to every group.

Groups are ordered GCS group first, then by smallest member id.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import networkx as nx

from uavsim.core.config import Config
from uavsim.core.errors import ConfigError
from uavsim.core.types import Task, TaskStatus, Vec3

IMPLICIT_PREFIX = "IREL-"
"""Id prefix of the implicit relay tasks the GCS creates (``relay_planner``)."""


@dataclass(frozen=True)
class PlanningGroup:
    """UAVs planned together, their allocator, and their share of the tasks."""

    uav_ids: frozenset[str]
    algorithm: str
    gcs: bool
    task_ids: frozenset[str] | None = None
    """Tasks the group may see (``None``: all)."""


Dark = Callable[[Vec3], bool]
"""``pos -> True`` if the position lies inside an active blackout region."""


def components(comm_graph: "nx.Graph[str]") -> tuple[frozenset[str], list[frozenset[str]]]:
    """``(GCS-connected UAVs, isolated UAV components sorted by smallest id)``."""
    gcs: set[str] = set()
    isolated: list[frozenset[str]] = []
    for comp in nx.connected_components(comm_graph):
        uavs = frozenset(n for n in comp if comm_graph.nodes[n].get("kind") == "uav")
        if not uavs:
            continue
        if any(comm_graph.nodes[n].get("kind") == "station" for n in comp):
            gcs |= uavs
        else:
            isolated.append(uavs)
    isolated.sort(key=min)
    return frozenset(gcs), isolated


class CoordinationPolicy(ABC):
    """Strategy interface for coordination modes."""

    name: str = "abstract"

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.central = cfg.allocation.algorithm
        self.decentral = cfg.coordination.decentralized_algorithm

    @abstractmethod
    def groups(
        self,
        comm_graph: "nx.Graph[str]",
        tasks: Mapping[str, Task],
        dark: Dark,
        positions: Mapping[str, Vec3],
    ) -> list[PlanningGroup]:
        """Planning groups for the current comm graph and tasks."""


class Centralized(CoordinationPolicy):
    """Only the GCS group is planned."""

    name = "centralized"

    def groups(
        self,
        comm_graph: "nx.Graph[str]",
        tasks: Mapping[str, Task],
        dark: Dark,
        positions: Mapping[str, Vec3],
    ) -> list[PlanningGroup]:
        """One group: the GCS-connected UAVs."""
        gcs, _ = components(comm_graph)
        return [PlanningGroup(gcs, self.central, True)] if gcs else []


class Decentralized(CoordinationPolicy):
    """Every group runs the decentralized allocator."""

    name = "decentralized"

    def groups(
        self,
        comm_graph: "nx.Graph[str]",
        tasks: Mapping[str, Task],
        dark: Dark,
        positions: Mapping[str, Vec3],
    ) -> list[PlanningGroup]:
        """The GCS group and every isolated component, all decentralized."""
        gcs, isolated = components(comm_graph)
        out = [PlanningGroup(gcs, self.decentral, True)] if gcs else []
        out += [PlanningGroup(c, self.decentral, False) for c in isolated]
        return out


class Hybrid(CoordinationPolicy):
    """Centralized while connected, decentralized in isolated components."""

    name = "hybrid"

    def groups(
        self,
        comm_graph: "nx.Graph[str]",
        tasks: Mapping[str, Task],
        dark: Dark,
        positions: Mapping[str, Vec3],
    ) -> list[PlanningGroup]:
        """GCS group (central allocator) plus isolated groups (decentralized)."""
        gcs, isolated = components(comm_graph)
        if not gcs:
            return [PlanningGroup(c, self.decentral, False) for c in isolated]
        if not isolated:
            return [PlanningGroup(gcs, self.central, True)]
        shared = frozenset(k for k, t in tasks.items() if t.status != TaskStatus.PENDING)
        in_dark = [any(dark(positions[u]) for u in c if u in positions) for c in isolated]
        if not any(in_dark):
            # only range-isolated groups: the GCS keeps every task
            out = [PlanningGroup(gcs, self.central, True)]
            return out + [PlanningGroup(c, self.decentral, False, shared) for c in isolated]
        # an implicit relay is the GCS's task for its own relay UAVs, wherever it lies
        inside = frozenset(
            k
            for k, t in tasks.items()
            if t.status == TaskStatus.PENDING
            and dark(t.location)
            and not k.startswith(IMPLICIT_PREFIX)
        )
        outside = frozenset(
            k for k, t in tasks.items() if t.status == TaskStatus.PENDING and k not in inside
        )
        out = [PlanningGroup(gcs, self.central, True, shared | outside)]
        out += [
            PlanningGroup(c, self.decentral, False, shared | inside if d else shared)
            for c, d in zip(isolated, in_dark, strict=True)
        ]
        return out


_REGISTRY: dict[str, Callable[[Config], CoordinationPolicy]] = {
    Centralized.name: Centralized,
    Decentralized.name: Decentralized,
    Hybrid.name: Hybrid,
}


def register_coordination(name: str, factory: Callable[[Config], CoordinationPolicy]) -> None:
    """Register a coordination policy under ``name``; names must be unique."""
    if name in _REGISTRY:
        raise ValueError(f"coordination mode {name!r} is already registered")
    _REGISTRY[name] = factory


def available_coordination() -> tuple[str, ...]:
    """Registered mode names, sorted."""
    return tuple(sorted(_REGISTRY))


def make_coordination(name: str, cfg: Config) -> CoordinationPolicy:
    """Build the registered policy ``name`` (``coordination.mode``)."""
    try:
        return _REGISTRY[name](cfg)
    except KeyError:
        raise ConfigError(
            f"coordination.mode: unknown mode {name!r}; available: {list(available_coordination())}"
        ) from None
