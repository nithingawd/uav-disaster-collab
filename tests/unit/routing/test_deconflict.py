"""ReservationTable, exact separation and priority-based Deconflictor (PRD 9.4)."""

import math

import pytest

from uavsim.core.config import DeconflictionConfig, RoutingConfig
from uavsim.core.types import Vec3
from uavsim.routing import AStar3D
from uavsim.routing.deconflict import (
    Deconflictor,
    DeconflictRequest,
    ReservationTable,
    TimedPath,
    min_distance,
    separation_ok,
)


def tp(uid, pts, times, prio=0):
    return TimedPath(uid, prio, tuple(Vec3(*p) for p in pts), tuple(times))


def test_min_distance_head_on_and_crossing():
    a = tp("a", [(0, 0, 50), (1000, 0, 50)], [0, 100])
    b = tp("b", [(1000, 0, 50), (0, 0, 50)], [0, 100])
    d, t = min_distance(a, b)
    assert d == pytest.approx(0.0, abs=1e-9) and t == pytest.approx(50.0)
    c = tp("c", [(500, -500, 60), (500, 500, 60)], [0, 100])
    d2, t2 = min_distance(a, c)
    assert d2 == pytest.approx(10.0) and t2 == pytest.approx(50.0)
    late = tp("late", [(0, 0, 50), (1, 0, 50)], [200, 201])
    assert min_distance(a, late)[0] == math.inf


def test_min_distance_matches_dense_sampling():
    a = tp("a", [(0, 0, 50), (400, 300, 50), (800, 0, 70)], [0, 40, 90])
    b = tp("b", [(800, 300, 60), (300, 0, 50), (0, 300, 50)], [10, 60, 100])
    d, _ = min_distance(a, b)
    best = min(
        math.dist(a.position_at(t), b.position_at(t)) for t in [10 + i * 0.01 for i in range(8001)]
    )
    assert d == pytest.approx(best, abs=1e-3) and d <= best + 1e-9


def test_timed_path_delay_and_validation():
    a = tp("a", [(0, 0, 50), (100, 0, 50)], [0, 10])
    held = a.delayed(5)
    assert held.position_at(3) == Vec3(0, 0, 50)
    assert held.position_at(10) == Vec3(50, 0, 50)
    assert a.position_at(11) is None
    with pytest.raises(ValueError):
        tp("x", [(0, 0, 0), (1, 0, 0)], [5, 4])


def test_reservation_table_finds_conflicts_and_releases():
    table = ReservationTable(min_separation_m=30.0, slot_s=2.0)
    a = tp("a", [(0, 0, 50), (1000, 0, 50)], [0, 100])
    table.reserve(a)
    b = tp("b", [(500, -500, 60), (500, 500, 60)], [0, 100])  # 10 m apart at t=50
    found = table.conflicts(b)
    assert [c.other for c in found] == ["a"] and found[0].distance_m == pytest.approx(10.0)
    assert table.conflicts(tp("b", [(500, -500, 60), (500, 500, 60)], [200, 300])) == []
    assert table.conflicts(tp("b", [(500, -500, 100), (500, 500, 100)], [0, 100])) == []
    table.release("a")
    assert "a" not in table and table.conflicts(b) == []


def test_no_missed_conflicts_on_random_pairs():
    """The cell/slot prefilter never hides a true conflict (exact check agrees)."""
    from uavsim.core.rng import make_rng

    rng = make_rng(0, "deconflict")
    for _ in range(200):
        pts = rng.uniform(0, 600, (2, 2, 2))
        z = rng.uniform(40, 60, (2, 2))
        a = tp("a", [(*pts[0, 0], z[0, 0]), (*pts[0, 1], z[0, 1])], [0, float(rng.uniform(20, 60))])
        b = tp("b", [(*pts[1, 0], z[1, 0]), (*pts[1, 1], z[1, 1])], [5, float(rng.uniform(20, 60))])
        table = ReservationTable(30.0, 2.0)
        table.reserve(a)
        truth = min_distance(a, b)[0] < 30.0 - 1e-9
        assert bool(table.conflicts(b)) == truth


def test_deconflictor_resolves_head_on_by_altitude(make_grid, energy_model, specs):
    g = make_grid(bands=(30.0, 60.0))
    cfg = RoutingConfig(hazard_buffer_m=25.0, risk_range_m=50.0, obstacle_clearance_m=0.0)
    planner = AStar3D(g, energy_model, cfg)
    spec = specs["SCOUT"]
    a, b = Vec3(112.5, 512.5, 30.0), Vec3(887.5, 512.5, 30.0)
    reqs = [
        DeconflictRequest("hi", 5, a, b, spec, 0.0),
        DeconflictRequest("lo", 1, b, a, spec, 0.0),
    ]
    res = {r.uav_id: r for r in Deconflictor(planner, cfg, (30.0, 60.0)).resolve(reqs)}
    assert res["hi"].action == "none"
    assert res["lo"].action in {"altitude", "wait"}
    assert separation_ok([res["hi"].path, res["lo"].path], cfg.min_separation_m)


def test_deconflictor_falls_back_to_waiting(make_grid, energy_model, specs):
    g = make_grid(bands=(30.0, 30.0))  # a single band: only waiting can help
    cfg = RoutingConfig(
        hazard_buffer_m=25.0, risk_range_m=50.0, obstacle_clearance_m=0.0,
        deconfliction=DeconflictionConfig(wait_step_s=10.0, max_wait_s=600.0),
    )  # fmt: skip
    planner = AStar3D(g, energy_model, cfg)
    spec = specs["SCOUT"]
    a, b = Vec3(112.5, 512.5, 30.0), Vec3(887.5, 512.5, 30.0)
    c, d = Vec3(512.5, 112.5, 30.0), Vec3(512.5, 887.5, 30.0)
    reqs = [
        DeconflictRequest("hi", 5, a, b, spec, 0.0),
        DeconflictRequest("lo", 1, c, d, spec, 0.0),
    ]
    res = {r.uav_id: r for r in Deconflictor(planner, cfg, (30.0,)).resolve(reqs)}
    assert res["lo"].action == "wait" and res["lo"].delay_s > 0
    assert separation_ok([res["hi"].path, res["lo"].path], cfg.min_separation_m)
