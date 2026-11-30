"""Consensus message layer (PRD 9.7 message model, ADR 0013 D1)."""

import networkx as nx

from uavsim.coordination.messaging import GCS_NODE, MessageBus, consensus_graph, message_bytes
from uavsim.core.config import CbbaConfig
from uavsim.core.rng import make_rng


def _comm() -> "nx.Graph[str]":
    g: nx.Graph[str] = nx.Graph()
    for n in ("U1", "U2", "U3"):
        g.add_node(n, kind="uav")
    for n in ("B1", "B2"):
        g.add_node(n, kind="station")
    g.add_edge("U1", "B1", p_loss=0.1)
    g.add_edge("U2", "B2", p_loss=0.2)
    g.add_edge("U3", "B1", p_loss=0.4)
    g.add_edge("U3", "B2", p_loss=0.05)
    return g


def test_stations_contract_to_gcs() -> None:
    cg = consensus_graph(_comm(), ["U1", "U2", "U3"])
    assert set(cg.nodes) == {"U1", "U2", "U3", GCS_NODE}
    assert nx.has_path(cg, "U1", "U2")
    assert cg.edges["U3", GCS_NODE]["p_loss"] == 0.05  # best of the parallel links


def test_non_members_dropped() -> None:
    cg = consensus_graph(_comm(), ["U1"])
    assert set(cg.nodes) == {"U1", GCS_NODE}


def test_no_station_links_no_gcs_node() -> None:
    g: nx.Graph[str] = nx.Graph()
    g.add_node("U1", kind="uav")
    g.add_node("B1", kind="station")
    assert set(consensus_graph(g, ["U1"]).nodes) == {"U1"}


def _pair(p_loss: float) -> "nx.Graph[str]":
    g: nx.Graph[str] = nx.Graph()
    g.add_edge("A", "B", p_loss=p_loss)
    return g


def test_drop_rate_matches_p_loss() -> None:
    bus = MessageBus(_pair(0.3), CbbaConfig(), make_rng(1, "t"))
    for r in range(10_000):
        bus.send("A", "B", None, 10, r)
    assert abs(bus.dropped / bus.sent - 0.3) < 0.02
    assert bus.bytes == 10 * bus.sent


def test_latency_delays_delivery() -> None:
    cfg = CbbaConfig(latency_per_hop_s=0.25, round_s=0.1)
    bus = MessageBus(_pair(0.0), cfg, make_rng(1, "t"))
    bus.send("A", "B", "x", 1, 0)
    assert bus.deliver(1) == [] and bus.deliver(2) == []
    got = bus.deliver(3)
    assert [m.payload for m in got] == ["x"] and bus.delivered == 1


def test_min_one_round_latency() -> None:
    bus = MessageBus(_pair(0.0), CbbaConfig(latency_per_hop_s=0.0), make_rng(1, "t"))
    bus.send("A", "B", "x", 1, 4)
    assert bus.deliver(4) == [] and len(bus.deliver(5)) == 1


def test_extra_drop_one_drops_everything() -> None:
    bus = MessageBus(_pair(0.0), CbbaConfig(extra_drop=1.0), make_rng(1, "t"))
    for r in range(50):
        bus.send("A", "B", None, 1, r)
    assert bus.dropped == 50


def test_same_seed_same_drops() -> None:
    def run() -> list[int]:
        bus = MessageBus(_pair(0.5), CbbaConfig(), make_rng(7, "t"))
        for r in range(200):
            bus.send("A", "B", r, 1, r)
        return [m.payload for r in range(202) for m in bus.deliver(r)]  # type: ignore[misc]

    assert run() == run()


def test_message_bytes() -> None:
    assert message_bytes(0) == 16
    assert message_bytes(10, 2) == 16 + 200 + 48
