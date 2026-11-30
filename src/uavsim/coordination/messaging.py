"""Consensus message layer (PRD 9.7 message model, ADR 0013 D1).

CBBA runs in synchronous rounds. Each round a node sends its consensus state to each
neighbour in the *consensus graph*:

- The consensus graph is the comm graph restricted to a group's UAVs, with every ground
  station contracted into one passive ``GCS`` node (ground infrastructure forwards
  consensus traffic; the GCS applies the update rules but never bids).
- A message over edge ``e`` is lost with probability ``p_loss(e) + cbba.extra_drop``
  (capped at 1); otherwise it is delivered ``max(1, ceil(latency_per_hop_s / round_s))``
  rounds after it was sent.
- Sent, dropped and delivered messages and their sizes are counted.
"""

import heapq
import math
from collections.abc import Iterable
from dataclasses import dataclass

import networkx as nx
import numpy as np

from uavsim.core.config import CbbaConfig

GCS_NODE = "GCS"
"""Id of the contracted ground-station node in a consensus graph."""

_HEADER_BYTES = 16
_TASK_ENTRY_BYTES = 20  # float64 bid + int32 winner + float64 timestamp
_RESERVATION_BYTES = 24  # station index + start + end


def message_bytes(n_tasks: int, n_reservations: int = 0) -> int:
    """Size of one consensus message (an accounting model, not a wire format)."""
    return _HEADER_BYTES + n_tasks * _TASK_ENTRY_BYTES + n_reservations * _RESERVATION_BYTES


def consensus_graph(comm_graph: "nx.Graph[str]", members: Iterable[str]) -> "nx.Graph[str]":
    """The comm graph over ``members``, with station nodes contracted into ``GCS_NODE``.

    Parallel links into the GCS keep the smallest ``p_loss``. The GCS node is present only
    if some member links to a station.
    """
    keep = set(members)
    g: nx.Graph[str] = nx.Graph()
    for n in sorted(keep):
        if n in comm_graph:
            g.add_node(n, kind="uav")
    for a, b, d in comm_graph.edges(data=True):
        ka = comm_graph.nodes[a].get("kind")
        kb = comm_graph.nodes[b].get("kind")
        loss = float(d.get("p_loss", 0.0))
        if ka == "station" and kb == "station":
            continue
        if ka == "station" or kb == "station":
            u = b if ka == "station" else a
            if u not in keep:
                continue
            u, v = u, GCS_NODE
        else:
            if a not in keep or b not in keep:
                continue
            u, v = a, b
        if g.has_edge(u, v):
            g.edges[u, v]["p_loss"] = min(g.edges[u, v]["p_loss"], loss)
        else:
            if v == GCS_NODE and GCS_NODE not in g:
                g.add_node(GCS_NODE, kind="gcs")
            g.add_edge(u, v, p_loss=loss)
    return g


@dataclass(frozen=True)
class Message:
    """One consensus message."""

    src: str
    dst: str
    sent_round: int
    deliver_round: int
    payload: object
    size_bytes: int


class MessageBus:
    """Delivers messages over a consensus graph with loss and latency.

    Args:
        graph: Consensus graph (edges carry ``p_loss``).
        cfg: ``allocation.cbba`` (latency, round length, extra drop).
        rng: Seeded generator for the drop draws (one draw per send, in send order).
    """

    def __init__(self, graph: "nx.Graph[str]", cfg: CbbaConfig, rng: np.random.Generator) -> None:
        self.graph = graph
        self.cfg = cfg
        self.rng = rng
        self.delay = max(1, math.ceil(cfg.latency_per_hop_s / cfg.round_s - 1e-9))
        self.sent = 0
        self.dropped = 0
        self.delivered = 0
        self.bytes = 0
        self._queue: list[tuple[int, str, str, int, int, Message]] = []
        self._seq = 0

    def send(self, src: str, dst: str, payload: object, size_bytes: int, round_: int) -> None:
        """Send ``payload`` from ``src`` to its neighbour ``dst`` in round ``round_``."""
        self.sent += 1
        self.bytes += size_bytes
        loss = min(1.0, float(self.graph.edges[src, dst].get("p_loss", 0.0)) + self.cfg.extra_drop)
        if self.rng.random() < loss:
            self.dropped += 1
            return
        m = Message(src, dst, round_, round_ + self.delay, payload, size_bytes)
        heapq.heappush(self._queue, (m.deliver_round, dst, src, round_, self._seq, m))
        self._seq += 1

    def deliver(self, round_: int) -> list[Message]:
        """Messages due by ``round_``, ordered by ``(dst, src, sent_round)``."""
        out: list[Message] = []
        while self._queue and self._queue[0][0] <= round_:
            out.append(heapq.heappop(self._queue)[-1])
        self.delivered += len(out)
        return out

    @property
    def pending(self) -> int:
        """Messages in flight."""
        return len(self._queue)
