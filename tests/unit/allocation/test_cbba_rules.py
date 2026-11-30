"""CBBA bundle phase and the Choi, Brunet & How (2009) Table 1 update rules."""

import itertools

import networkx as nx
from cbba_helpers import DiscountScorer

from uavsim.allocation.cbba import CBBAAgent, build_bundle, release_outbid, run_cbba, update
from uavsim.core.config import CbbaConfig
from uavsim.core.rng import make_rng

RI, K, M, N = "A1", "A2", "A3", "A4"  # receiver, sender, third agents


def _recv(z: str | None, y: float, s: dict[str, int] | None = None) -> CBBAAgent:
    a = CBBAAgent(RI)
    a.z["j"] = z
    a.y["j"] = y
    a.s.update(s or {})
    return a


def _send(
    a: CBBAAgent, zk: str | None, yk: float, sk: dict[str, int] | None = None
) -> tuple[float, str | None]:
    update(a, K, {"j": yk}, {"j": zk}, sk or {}, 10)
    return a.y["j"], a.z["j"]


# --- sender thinks k (itself) wins -----------------------------------------------------


def test_update_sender_thinks_k_receiver_thinks_i() -> None:
    assert _send(_recv(RI, 5.0), K, 6.0) == (6.0, K)  # higher bid: update
    assert _send(_recv(RI, 5.0), K, 4.0) == (5.0, RI)  # lower: leave
    assert _send(_recv(RI, 5.0), K, 5.0) == (5.0, RI)  # tie: lower id (A1) keeps it


def test_update_sender_thinks_k_receiver_thinks_k() -> None:
    assert _send(_recv(K, 5.0), K, 3.0) == (3.0, K)


def test_update_sender_thinks_k_receiver_thinks_m() -> None:
    assert _send(_recv(M, 5.0, {M: 1}), K, 4.0, {M: 2}) == (4.0, K)  # newer info on m
    assert _send(_recv(M, 5.0, {M: 2}), K, 6.0, {M: 1}) == (6.0, K)  # higher bid
    assert _send(_recv(M, 5.0, {M: 2}), K, 4.0, {M: 1}) == (5.0, M)  # leave


def test_update_sender_thinks_k_receiver_thinks_none() -> None:
    assert _send(_recv(None, 0.0), K, 4.0) == (4.0, K)


# --- sender thinks i (the receiver) wins -------------------------------------------------


def test_update_sender_thinks_i() -> None:
    assert _send(_recv(RI, 5.0), RI, 5.0) == (5.0, RI)  # leave
    assert _send(_recv(K, 5.0), RI, 5.0) == (0.0, None)  # reset
    assert _send(_recv(M, 5.0, {M: 1}), RI, 5.0, {M: 2}) == (0.0, None)  # reset (newer)
    assert _send(_recv(M, 5.0, {M: 2}), RI, 5.0, {M: 1}) == (5.0, M)  # leave
    assert _send(_recv(None, 0.0), RI, 5.0) == (0.0, None)  # leave


# --- sender thinks m wins -----------------------------------------------------------------


def test_update_sender_thinks_m_receiver_thinks_i() -> None:
    assert _send(_recv(RI, 5.0, {M: 1}), M, 6.0, {M: 2}) == (6.0, M)
    assert _send(_recv(RI, 5.0, {M: 1}), M, 4.0, {M: 2}) == (5.0, RI)
    assert _send(_recv(RI, 5.0, {M: 2}), M, 6.0, {M: 1}) == (5.0, RI)


def test_update_sender_thinks_m_receiver_thinks_k() -> None:
    assert _send(_recv(K, 5.0, {M: 1}), M, 4.0, {M: 2}) == (4.0, M)  # update
    assert _send(_recv(K, 5.0, {M: 2}), M, 4.0, {M: 1}) == (0.0, None)  # reset


def test_update_sender_thinks_m_receiver_thinks_m() -> None:
    assert _send(_recv(M, 5.0, {M: 1}), M, 4.0, {M: 2}) == (4.0, M)
    assert _send(_recv(M, 5.0, {M: 2}), M, 4.0, {M: 1}) == (5.0, M)


def test_update_sender_thinks_m_receiver_thinks_n() -> None:
    newer_both = _send(_recv(N, 5.0, {M: 1, N: 1}), M, 4.0, {M: 2, N: 2})
    assert newer_both == (4.0, M)
    newer_m_higher = _send(_recv(N, 5.0, {M: 1, N: 2}), M, 6.0, {M: 2, N: 1})
    assert newer_m_higher == (6.0, M)
    newer_n_older_m = _send(_recv(N, 5.0, {M: 2, N: 1}), M, 6.0, {M: 1, N: 2})
    assert newer_n_older_m == (0.0, None)
    neither = _send(_recv(N, 5.0, {M: 2, N: 2}), M, 6.0, {M: 1, N: 1})
    assert neither == (5.0, N)


def test_update_sender_thinks_m_receiver_thinks_none() -> None:
    assert _send(_recv(None, 0.0, {M: 1}), M, 4.0, {M: 2}) == (4.0, M)
    assert _send(_recv(None, 0.0, {M: 2}), M, 4.0, {M: 1}) == (0.0, None)


# --- sender thinks nobody wins --------------------------------------------------------------


def test_update_sender_thinks_none() -> None:
    assert _send(_recv(RI, 5.0), None, 0.0) == (5.0, RI)  # leave
    assert _send(_recv(K, 5.0), None, 0.0) == (0.0, None)  # update
    assert _send(_recv(M, 5.0, {M: 1}), None, 0.0, {M: 2}) == (0.0, None)
    assert _send(_recv(M, 5.0, {M: 2}), None, 0.0, {M: 1}) == (5.0, M)
    assert _send(_recv(None, 0.0), None, 0.0) == (0.0, None)


def test_timestamps_merge() -> None:
    a = _recv(None, 0.0, {M: 3})
    update(a, K, {}, {}, {M: 5, N: 1}, 7)
    assert a.s == {M: 5, N: 1, K: 7}


# --- bundle phase -------------------------------------------------------------------------


def test_outbid_releases_tail() -> None:
    a = CBBAAgent(RI)
    a.bundle, a.path = ["a", "b", "c"], ["c", "a", "b"]
    for j, y in (("a", 3.0), ("b", 2.0), ("c", 1.0)):
        a.y[j], a.z[j] = y, RI
    a.z["b"], a.y["b"] = K, 9.0  # outbid on b
    assert release_outbid(a)
    assert a.bundle == ["a"] and a.path == ["a"]
    assert (a.y["c"], a.z["c"]) == (0.0, None)
    assert (a.y["b"], a.z["b"]) == (9.0, K)  # the winner's info is kept


def test_build_bundle_greedy_and_capped() -> None:
    sc = DiscountScorer({RI: (0, 0)}, {"t1": (100, 0), "t2": (200, 0), "t3": (900, 0)})
    a = CBBAAgent(RI)
    assert build_bundle(a, ["t1", "t2", "t3"], sc, 2, warp=False)
    assert a.bundle == ["t1", "t2"] and a.path == ["t1", "t2"]
    assert all(a.z[j] == RI for j in a.bundle)
    assert not build_bundle(a, ["t1", "t2", "t3"], sc, 2, warp=False)


def test_build_bundle_skips_task_held_by_higher_bid() -> None:
    sc = DiscountScorer({RI: (0, 0)}, {"t1": (100, 0)})
    a = CBBAAgent(RI)
    a.y["t1"], a.z["t1"] = 5.0, K
    assert not build_bundle(a, ["t1"], sc, 3, warp=False)
    assert a.bundle == []


def test_warped_bids_non_increasing_along_bundle() -> None:
    sc = DiscountScorer({RI: (0, 0)}, {f"t{k}": (100.0 * k, 0) for k in range(1, 5)}, penalty=0.5)
    a = CBBAAgent(RI)
    build_bundle(a, sorted(sc.tasks), sc, 4, warp=True)
    bids = [a.y[j] for j in a.bundle]
    assert len(bids) == 4 and all(b1 >= b2 for b1, b2 in itertools.pairwise(bids))


# --- full runs ----------------------------------------------------------------------------


def _paths_disjoint(assignment: dict[str, list[str]]) -> bool:
    seen = [j for p in assignment.values() for j in p]
    return len(seen) == len(set(seen))


def test_single_agent_converges_immediately() -> None:
    sc = DiscountScorer({RI: (0, 0)}, {"t1": (100, 0), "t2": (0, 100)})
    g: nx.Graph[str] = nx.Graph()
    g.add_node(RI)
    r = run_cbba([RI], ["t1", "t2"], sc, g, CbbaConfig(), make_rng(1, "t"))
    assert r.converged and r.rounds <= 2 and r.messages == 0
    assert sorted(r.assignment[RI]) == ["t1", "t2"]


def test_two_agents_known_optimum() -> None:
    sc = DiscountScorer({RI: (0, 0), K: (1000, 0)}, {"near_i": (50, 0), "near_k": (950, 0)})
    g: nx.Graph[str] = nx.Graph()
    g.add_edge(RI, K, p_loss=0.0)
    r = run_cbba([RI, K], ["near_i", "near_k"], sc, g, CbbaConfig(max_bundle=1), make_rng(1, "t"))
    assert r.converged and r.resolutions == 0 and r.agreed
    assert r.assignment == {RI: ["near_i"], K: ["near_k"]}
    assert r.messages > 0 and r.bytes > 0


def test_passive_gcs_node_relays_consensus() -> None:
    sc = DiscountScorer({RI: (0, 0), K: (10, 0)}, {"t": (5, 0)})
    g: nx.Graph[str] = nx.Graph()
    g.add_edge(RI, "GCS", p_loss=0.0)
    g.add_edge(K, "GCS", p_loss=0.0)
    r = run_cbba([RI, K], ["t"], sc, g, CbbaConfig(), make_rng(1, "t"))
    assert r.converged and r.resolutions == 0
    assert sum(len(p) for p in r.assignment.values()) == 1


def test_all_messages_dropped_hits_cap_and_is_conflict_free() -> None:
    sc = DiscountScorer({RI: (0, 0), K: (10, 0)}, {"t1": (5, 0), "t2": (6, 0)})
    g: nx.Graph[str] = nx.Graph()
    g.add_edge(RI, K, p_loss=0.0)
    cfg = CbbaConfig(extra_drop=1.0, max_rounds=20)
    r = run_cbba([RI, K], ["t1", "t2"], sc, g, cfg, make_rng(1, "t"))
    assert not r.converged and r.rounds == 20
    assert r.resolutions >= 1 and r.dropped == r.messages
    assert _paths_disjoint(r.assignment)


def test_sim_time_is_rounds_times_round_length() -> None:
    sc = DiscountScorer({RI: (0, 0), K: (10, 0)}, {"t1": (5, 0)})
    g: nx.Graph[str] = nx.Graph()
    g.add_edge(RI, K, p_loss=0.0)
    r = run_cbba([RI, K], ["t1"], sc, g, CbbaConfig(round_s=0.2), make_rng(1, "t"))
    assert r.sim_time_s == r.rounds * 0.2
