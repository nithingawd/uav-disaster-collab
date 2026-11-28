"""Cost Oracle (PRD 9.5, 10.1): cache, fast/exact modes, invalidation and calibration."""

import copy
import math

import pytest

from uavsim.core.config import CostConfig, RoutingConfig
from uavsim.core.errors import RoutingError
from uavsim.core.rng import make_rng
from uavsim.core.types import Vec3
from uavsim.cost import CostOracle, DetourCalibration, LRUCache, calibrate, sample_pairs
from uavsim.routing import AStar3D, VoxelGrid
from uavsim.world.hazards import FireHazard

CFG = RoutingConfig(hazard_buffer_m=25.0, risk_range_m=50.0, obstacle_clearance_m=5.0)


def oracle(make_grid, energy_model, specs, **grid_kw):
    g = make_grid(routing=CFG, **grid_kw)
    planner = AStar3D(g, energy_model, CFG)
    return CostOracle(
        planner, energy_model, {"s1": specs["SCOUT"], "h1": specs["HEAVY"]}, CostConfig()
    )


def test_lru_cache_evicts_and_counts():
    c: LRUCache[str, int] = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    assert c.get("a") == 1  # "a" is now most recent
    c.put("c", 3)
    assert "b" not in c and "a" in c and len(c) == 2
    assert c.get("b") is None
    assert (c.hits, c.misses) == (1, 1)
    c.clear()
    assert len(c) == 0
    with pytest.raises(ValueError):
        LRUCache(0)


def test_fast_query_still_air_matches_closed_form(make_grid, energy_model, specs):
    orc = oracle(make_grid, energy_model, specs)
    spec = specs["SCOUT"]
    a, b = Vec3(100, 100, 40), Vec3(700, 900, 40)
    est = orc.query("s1", a, b, fidelity="fast")
    d = math.hypot(600, 800) * CostConfig().default_detour
    assert est.time_s == pytest.approx(d / spec.cruise_speed)
    ref = energy_model.path_cost(spec, 0.0, (a, Vec3(a.x + d, a.y, a.z))).energy_wh
    assert est.energy_wh == pytest.approx(ref, rel=1e-9)
    assert est.path_ref is None and est.fidelity == "fast" and est.feasible


def test_fast_query_includes_climb(make_grid, energy_model, specs):
    orc = oracle(make_grid, energy_model, specs)
    flat = orc.query("s1", Vec3(100, 100, 30), Vec3(600, 100, 30))
    climb = orc.query("s1", Vec3(100, 100, 30), Vec3(600, 100, 60))
    assert climb.time_s == pytest.approx(flat.time_s + 30 / specs["SCOUT"].climb_rate)
    assert climb.energy_wh > flat.energy_wh


def test_headwind_slows_and_tailwind_speeds(make_grid, energy_model, specs):
    orc = oracle(make_grid, energy_model, specs, wind=(6.0, 0.0))
    east = orc.query("s1", Vec3(100, 500, 40), Vec3(900, 500, 40))
    west = orc.query("s1", Vec3(900, 500, 40), Vec3(100, 500, 40))
    assert west.time_s > east.time_s


def test_exact_query_returns_safe_stored_path(make_grid, energy_model, specs):
    orc = oracle(make_grid, energy_model, specs, fires=[(500.0, 500.0, 120.0)])
    a, b = Vec3(100, 500, 40), Vec3(900, 500, 40)
    est = orc.query("s1", a, b, fidelity="exact")
    assert est.path_ref is not None and est.fidelity == "exact"
    path = orc.path(est.path_ref)
    assert path.energy_wh == est.energy_wh and path.waypoints[0] == a
    from itertools import pairwise

    for p, q in pairwise(path.waypoints):
        assert not orc.grid.hazards.segment_blocked(p, q, orc.grid.hazard_buffer_m)
    with pytest.raises(RoutingError):
        orc.path("missing")
    with pytest.raises(RoutingError):
        orc.query("nobody", a, b)


def test_unreachable_exact_query_is_infeasible(make_grid, energy_model, specs):
    walls = [(600, 600, 900, 625, 999), (600, 875, 900, 900, 999),
             (600, 600, 625, 900, 999), (875, 600, 900, 900, 999)]  # fmt: skip
    orc = oracle(make_grid, energy_model, specs, buildings=walls)
    est = orc.query("s1", Vec3(100, 100, 40), Vec3(750, 750, 40), fidelity="exact")
    assert not est.feasible


def test_cache_hits_and_invalidation_on_hazard_change(make_grid, energy_model, specs):
    orc = oracle(make_grid, energy_model, specs)
    a, b = Vec3(100, 100, 40), Vec3(900, 900, 40)
    first = orc.query("s1", a, b, fidelity="exact")
    assert orc.query("s1", Vec3(101, 102, 40), b, fidelity="exact") is first  # same voxel
    assert orc.cache.hits == 1
    orc.query("h1", a, b, fidelity="exact")  # other class: a miss
    assert orc.cache.hits == 1
    orc.set_grid(orc.grid.with_hazards(orc.grid.hazards))  # same key: kept
    assert len(orc.cache) == 2
    hz = copy.deepcopy(orc.grid.hazards)
    hz.add_fire(FireHazard("F", 500.0, 500.0, 150.0))
    orc.set_grid(orc.grid.with_hazards(hz))
    assert len(orc.cache) == 0
    after = orc.query("s1", a, b, fidelity="exact")
    assert after.energy_wh > first.energy_wh


def test_as_leg_cost_feeds_energy_manager(make_grid, energy_model, specs):
    orc = oracle(make_grid, energy_model, specs)
    leg = orc.as_leg_cost()
    a, b = Vec3(100, 100, 40), Vec3(800, 100, 40)
    seg = leg(specs["SCOUT"], 0.0, a, b, 0.0)
    est = orc.query_spec(specs["SCOUT"], a, b)
    assert (seg.energy_wh, seg.time_s) == (est.energy_wh, est.time_s)


def test_calibration_fits_and_round_trips(tmp_path, make_grid, energy_model, specs):
    # Scattered blocks and a fire: detours are mild and fairly uniform (as in a city).
    blocks = [
        (x, y, x + 50, y + 50, 80.0) for x in range(150, 900, 200) for y in range(150, 900, 250)
    ]
    orc = oracle(make_grid, energy_model, specs, buildings=blocks, fires=[(500.0, 550.0, 60.0)])
    g: VoxelGrid = orc.grid
    spec = specs["SCOUT"]
    pairs = sample_pairs(g, make_rng(1, "cal"), 40, 300.0)
    cal = calibrate(orc, spec, pairs)
    assert cal.n_samples > 30 and cal.global_factor is not None and cal.global_factor >= 1.0
    path = tmp_path / "cal.json"
    cal.save(path)
    assert DetourCalibration.load(path) == cal
    orc.calibrations[spec.cls] = cal
    held_out = sample_pairs(g, make_rng(2, "eval"), 40, 300.0)
    errs = []
    for a, b in held_out:
        ex = orc.exact(spec, a, b)
        if ex.feasible:
            errs.append(abs(orc.fast(spec, a, b).energy_wh / ex.energy_wh - 1))
    assert sum(e <= 0.15 for e in errs) / len(errs) >= 0.9


def test_region_fallback():
    cal = DetourCalibration(1000.0, 1.1, {(0, 0): 1.3}, global_factor=1.2)
    assert cal.factor(Vec3(100, 100, 0), Vec3(300, 300, 0)) == 1.3
    assert cal.factor(Vec3(5000, 100, 0), Vec3(5300, 300, 0)) == 1.2
    assert DetourCalibration(1000.0, 1.1).factor(Vec3(0, 0, 0), Vec3(1, 1, 0)) == 1.1
