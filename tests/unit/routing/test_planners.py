"""A*, Theta*, D* Lite, the smoother and the planner registry."""

import copy
import math
from itertools import pairwise

import numpy as np
import pytest

from uavsim.core.config import RoutingConfig
from uavsim.core.errors import ConfigError, NoPathError, RoutingError
from uavsim.core.rng import make_rng
from uavsim.core.types import Vec3
from uavsim.routing import (
    AStar3D,
    DStarLite,
    PathSmoother,
    PlanConstraints,
    ThetaStar3D,
    available_planners,
    make_planner,
    register_planner,
)
from uavsim.world.hazards import FireHazard

RAW = PlanConstraints(smoothing=False)
CFG = RoutingConfig(hazard_buffer_m=25.0, risk_range_m=50.0, obstacle_clearance_m=5.0)


def city(make_grid, **kw):
    """1 km map with a wall (gap at the north end) and a fire."""
    return make_grid(
        buildings=[(475, 0, 525, 800, 100.0), (200, 600, 300, 700, 45.0)],
        fires=[(750.0, 300.0, 80.0)],
        wind=(3.0, -1.0),
        sigma=0.5,
        routing=CFG,
        **kw,
    )


def random_pairs(g, n, seed=0, min_d=300.0):
    rng = make_rng(seed, "pairs")
    free = g.free_indices()
    out = []
    while len(out) < n:
        i, j = rng.choice(free, 2)
        a, b = g.center(int(i)), g.center(int(j))
        if math.hypot(a.x - b.x, a.y - b.y) >= min_d:
            out.append((a, b))
    return out


def assert_safe(g, path):
    """Exact geometry: no segment enters a buffered hazard or touches a building."""
    for a, b in pairwise(path.waypoints):
        assert not g.hazards.segment_blocked(a, b, g.hazard_buffer_m), (a, b)
        assert g.map.segment_clear(a, b, 0.0), (a, b)


def brute_force_cost(g, prof, s, t):
    """Plain Dijkstra over the 26-neighbour graph (reference)."""
    import heapq

    from uavsim.routing.grid import STEPS, edge_cost

    dist = {s: 0.0}
    pq = [(0.0, s)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == t:
            return d
        if d > dist[u]:
            continue
        for k in range(len(STEPS)):
            v = u + int(g.offsets[k])
            if g.blocked[v]:
                continue
            c = edge_cost(u, v, k, g.wind_x, g.wind_y, g.risk, g.dirs, prof.prof)
            if d + c < dist.get(v, math.inf):
                dist[v] = d + c
                heapq.heappush(pq, (d + c, v))
    return math.inf


def test_registry_lists_and_builds(make_grid, energy_model):
    g = make_grid()
    assert {"astar_3d", "theta_star_3d", "dstar_lite"} <= set(available_planners())
    assert isinstance(make_planner("astar_3d", g, energy_model, CFG), AStar3D)
    assert isinstance(make_planner("theta_star_3d", g, energy_model, CFG), ThetaStar3D)
    assert isinstance(make_planner("dstar_lite", g, energy_model, CFG), DStarLite)
    with pytest.raises(ConfigError, match="unknown planner"):
        make_planner("nope", g, energy_model, CFG)
    with pytest.raises(ValueError, match="already registered"):
        register_planner("astar_3d", AStar3D)


def test_astar_is_optimal_against_dijkstra(make_grid, energy_model, specs):
    g = city(make_grid)
    spec = specs["SCOUT"]
    planner = AStar3D(g, energy_model, CFG)
    prof = planner.profile(spec, 0.0)
    for a, b in random_pairs(g, 6, seed=1):
        p = planner.plan(a, b, spec, 0.0, RAW)
        ref = brute_force_cost(g, prof, g.voxel_at(a), g.voxel_at(b))
        assert p.search_cost == pytest.approx(ref, rel=1e-9)


@pytest.mark.parametrize("cls", [AStar3D, ThetaStar3D, DStarLite])
def test_planners_produce_safe_feasible_paths(cls, make_grid, energy_model, specs):
    g = city(make_grid)
    planner = cls(g, energy_model, CFG)
    for a, b in random_pairs(g, 10, seed=2):
        for smoothing in (False, True):
            p = planner.plan(a, b, specs["HEAVY"], 0.0, PlanConstraints(smoothing=smoothing))
            assert p.waypoints[0] == a and p.waypoints[-1] == b
            assert p.feasible and p.energy_wh > 0
            assert len(p.segment_times) == len(p.waypoints) - 1
            assert_safe(g, p)


def test_theta_star_is_bounded_and_not_worse_than_grid_path(make_grid, energy_model, specs):
    g = city(make_grid)
    spec = specs["SCOUT"]
    a_star = AStar3D(g, energy_model, CFG)
    theta = ThetaStar3D(g, energy_model, CFG)
    ratios = []
    for a, b in random_pairs(g, 10, seed=3):
        pa = a_star.plan(a, b, spec, 0.0, RAW)
        pt = theta.plan(a, b, spec, 0.0, RAW)
        ratios.append(pt.search_cost / pa.search_cost)
    assert np.median(ratios) <= 1.0 + 1e-9
    assert max(ratios) < 1.1


def test_dstar_initial_plan_matches_astar(make_grid, energy_model, specs):
    g = city(make_grid)
    spec = specs["SCOUT"]
    for a, b in random_pairs(g, 6, seed=4):
        pa = AStar3D(g, energy_model, CFG).plan(a, b, spec, 0.0, RAW)
        pd = DStarLite(g, energy_model, CFG).plan(a, b, spec, 0.0, RAW)
        assert pd.search_cost == pytest.approx(pa.search_cost, rel=1e-9)


@pytest.mark.parametrize("change", ["add", "grow", "remove", "wind"])
def test_dstar_replan_equals_fresh_astar(change, make_grid, energy_model, specs):
    g = city(make_grid)
    spec = specs["SCOUT"]
    a, b = Vec3(112.5, 112.5, 40.0), Vec3(887.5, 887.5, 50.0)
    ds = DStarLite(g, energy_model, CFG)
    first = ds.plan(a, b, spec, 0.0, RAW)
    pos = first.waypoints[max(1, len(first.waypoints) // 3)]
    pos = g.center(g.voxel_at(pos))
    hz = copy.deepcopy(g.hazards)
    if change == "add":
        hz.add_fire(FireHazard("new", 700.0, 880.0, 60.0))
        g2 = g.with_hazards(hz)
    elif change == "grow":
        hz.fires["F0"].radius_m += 60.0
        g2 = g.with_hazards(hz)
    elif change == "remove":
        hz.remove("F0")
        g2 = g.with_hazards(hz)
    else:
        from uavsim.core.config import WindConfig
        from uavsim.world.wind import WindField

        field = WindField(
            WindConfig(mean_mps=(-4.0, 2.0), turbulence_sigma=1.0, cell_size_m=250.0),
            (1000.0, 1000.0),
            (30.0, 60.0),
            make_rng(9, "wind"),
        )
        g2 = g.with_wind(field)
    ds.set_grid(g2)
    repaired = ds.replan(pos, 0.0)
    fresh = AStar3D(g2, energy_model, CFG).plan(pos, b, spec, 0.0, RAW)
    assert repaired.search_cost == pytest.approx(fresh.search_cost, rel=1e-9)
    assert_safe(g2, repaired)


def test_dstar_replan_without_plan_raises(make_grid, energy_model):
    ds = DStarLite(make_grid(), energy_model, CFG)
    with pytest.raises(RoutingError):
        ds.replan(Vec3(100, 100, 40))


def test_unreachable_goal_raises(make_grid, energy_model, specs):
    # A ring of fire around the goal.
    g = make_grid(
        buildings=[(600, 600, 900, 625, 999), (600, 875, 900, 900, 999),
                   (600, 600, 625, 900, 999), (875, 600, 900, 900, 999)],
    )  # fmt: skip
    for cls in (AStar3D, ThetaStar3D, DStarLite):
        with pytest.raises(NoPathError):
            cls(g, energy_model, CFG).plan(Vec3(100, 100, 40), Vec3(750, 750, 40), specs["SCOUT"])


def test_altitude_constraints_are_respected(make_grid, energy_model, specs):
    g = city(make_grid)
    p = AStar3D(g, energy_model, CFG).plan(
        Vec3(112.5, 112.5, 0.0), Vec3(887.5, 887.5, 0.0), specs["SCOUT"], 0.0,
        PlanConstraints(z_min=50.0, z_max=50.0, smoothing=True),
    )  # fmt: skip
    body = [w for w in p.waypoints if w.z > 0]
    assert all(w.z == pytest.approx(50.0) for w in body)
    assert p.waypoints[0].z == 0.0 and p.waypoints[-1].z == 0.0


def test_budget_exhaustion_raises(make_grid, energy_model, specs):
    g = city(make_grid)
    with pytest.raises(NoPathError):
        AStar3D(g, energy_model, CFG).plan(
            Vec3(112.5, 112.5, 40), Vec3(887.5, 887.5, 40), specs["SCOUT"], 0.0,
            PlanConstraints(max_expansions=10),
        )  # fmt: skip


def test_smoother_keeps_clearance_and_never_raises_cost(make_grid, energy_model, specs):
    g = city(make_grid)
    spec = specs["SCOUT"]
    planner = AStar3D(g, energy_model, CFG)
    prof = planner.profile(spec, 0.0)
    sm = PathSmoother()
    for a, b in random_pairs(g, 8, seed=5):
        raw = planner.plan(a, b, spec, 0.0, RAW)
        body = list(raw.waypoints)
        short = sm.shortcut(g, prof, body)
        assert short[0] == body[0] and short[-1] == body[-1]
        c_raw = sum(g.line_cost(p, q, prof)[1] for p, q in pairwise(body))
        c_short = sum(g.line_cost(p, q, prof)[1] for p, q in pairwise(short))
        assert c_short <= c_raw * (1 + 1e-9)
        smooth = sm.smooth(g, prof, body)
        assert smooth[0] == body[0] and smooth[-1] == body[-1]
        for p, q in pairwise(smooth):
            assert g.map.segment_clear(p, q, 0.0)
            assert not g.hazards.segment_blocked(p, q, g.hazard_buffer_m)
