"""Communication model (PRD 9.2).

Nodes are UAVs and ground stations (every station doubles as a ground control station).

* UAV-UAV links exist within ``min(comm_range_i, comm_range_j)``.
* UAV-station links exist within ``gcs_range_m``.
* Station-station links are not modelled here (ADR 0004).
* A blackout region cuts every infrastructure (UAV-station) link whose UAV or station lies
  inside it. Mesh links between UAVs survive, which is what lets decentralized
  coordination take over.
* Failed UAVs are not in the graph.

Edges carry ``distance_m`` and ``p_loss``. With the log-distance model, the link margin is
``10 * n * log10(range / d)`` dB and ``p_loss = base + (1 - base) / (1 + exp(margin / 3))``,
so loss is ``base`` close in and rises to about ``(1 + base) / 2`` at the range edge.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass

import networkx as nx
from shapely.geometry import Polygon

from uavsim.core.config import CommConfig
from uavsim.core.geometry import dist3, point_in_polygon
from uavsim.core.types import ChargingStation, UAVState, Vec3

_MARGIN_SCALE_DB = 3.0


@dataclass
class Blackout:
    """Infrastructure outage over ``polygon`` during ``[t_start, t_end)``."""

    polygon: Polygon
    t_start: float
    t_end: float | None

    def active(self, t: float) -> bool:
        """True if the outage is in force at ``t``."""
        return self.t_start <= t and (self.t_end is None or t < self.t_end)


class CommModel:
    """Builds the communication graph each tick."""

    def __init__(self, cfg: CommConfig) -> None:
        self.cfg = cfg
        self.blackouts: list[Blackout] = []

    def add_blackout(self, blackout: Blackout) -> None:
        """Register an outage."""
        self.blackouts.append(blackout)

    def in_blackout(self, x: float, y: float, z: float, t: float) -> bool:
        """True if a point lies inside an active blackout region."""
        p = Vec3(x, y, z)
        return any(b.active(t) and point_in_polygon(p, b.polygon) for b in self.blackouts)

    def packet_loss(self, d: float, range_m: float) -> float:
        """Packet-loss probability at distance ``d`` for a link of nominal ``range_m``."""
        base = self.cfg.packet_loss_base
        if self.cfg.model == "unit_disk":
            return base
        margin = 10.0 * self.cfg.path_loss_exponent * math.log10(range_m / max(d, 1.0))
        return base + (1.0 - base) / (1.0 + math.exp(margin / _MARGIN_SCALE_DB))

    def build_graph(
        self, t: float, uavs: Iterable[UAVState], stations: Iterable[ChargingStation]
    ) -> "nx.Graph[str]":
        """Return the communication graph at time ``t``."""
        g: nx.Graph[str] = nx.Graph()
        live = sorted((u for u in uavs if u.mode != "FAILED"), key=lambda u: u.id)
        sts = sorted(stations, key=lambda s: s.id)
        for u in live:
            g.add_node(u.id, kind="uav")
        for s in sts:
            g.add_node(s.id, kind="station")
        for i, a in enumerate(live):
            for b in live[i + 1 :]:
                rng = min(a.spec.comm_range_m, b.spec.comm_range_m)
                d = dist3(a.pos, b.pos)
                if d <= rng:
                    g.add_edge(a.id, b.id, distance_m=d, p_loss=self.packet_loss(d, rng))
        gcs = self.cfg.gcs_range_m
        for s in sts:
            s_dark = self.in_blackout(s.pos.x, s.pos.y, s.pos.z, t)
            for u in live:
                if s_dark or self.in_blackout(u.pos.x, u.pos.y, u.pos.z, t):
                    continue
                d = dist3(u.pos, s.pos)
                if d <= gcs:
                    g.add_edge(u.id, s.id, distance_m=d, p_loss=self.packet_loss(d, gcs))
        return g
