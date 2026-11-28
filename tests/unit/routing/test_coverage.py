"""CoveragePlanner (PRD 10.7): coverage fraction, sweep angle, obstacles, k-way balance."""

import math
from itertools import pairwise

import pytest
from shapely import affinity
from shapely.geometry import Point, Polygon

from uavsim.core.config import CoverageConfig
from uavsim.core.types import TaskType, Vec3
from uavsim.routing.coverage import CoveragePlanner, coverage_params, sweep_energy_per_m

RECT = Polygon([(0, 0), (800, 0), (800, 500), (0, 500)])
SHAPES = {
    "rect": RECT,
    "rot30": affinity.rotate(RECT, 30),
    "triangle": Polygon([(0, 0), (900, 0), (300, 700)]),
    "L": Polygon([(0, 0), (800, 0), (800, 300), (300, 300), (300, 800), (0, 800)]),
    "hex": Point(0, 0).buffer(400, quad_segs=2),
}


@pytest.mark.parametrize("name", sorted(SHAPES))
@pytest.mark.parametrize("hole", [False, True])
def test_coverage_at_least_98_percent(name, hole):
    poly = SHAPES[name]
    obs = Point(poly.centroid.x + 30, poly.centroid.y).buffer(120) if hole else None
    plan = CoveragePlanner(0.2).plan(poly, 60.0, 90.0, obstacles=obs)
    assert plan.coverage_fraction() >= 0.98
    if obs is not None:
        for r in plan.routes:
            for a, b in r.lanes:
                from shapely.geometry import LineString

                assert not LineString([(a.x, a.y), (b.x, b.y)]).intersects(obs.buffer(-1e-6))
    assert all(w.z == 90.0 for r in plan.routes for w in r.waypoints)


def test_sweep_angle_follows_long_edge_of_rotated_rectangle():
    plan = CoveragePlanner(0.2).plan(SHAPES["rot30"], 60.0, 90.0)
    assert math.degrees(plan.angle_rad) == pytest.approx(30.0, abs=1e-6)
    assert len(plan.routes[0].lanes) == math.ceil((500 - 60) / 48) + 1


def test_lane_spacing_respects_overlap():
    plan = CoveragePlanner(0.3).plan(RECT, 50.0, 90.0)
    ys = sorted({round(a.y, 6) for a, _ in plan.routes[0].lanes})
    gaps = [b - a for a, b in pairwise(ys)]
    assert max(gaps) <= 50.0 * 0.7 + 1e-9
    assert ys[0] == pytest.approx(25.0) and ys[-1] == pytest.approx(475.0)


@pytest.mark.parametrize(
    "classes", [["SCOUT", "SCOUT"], ["SCOUT", "HEAVY", "VTOL"], ["SCOUT"] * 3 + ["HEAVY"] * 2]
)
def test_k_way_split_balances_energy_within_10_percent(classes, energy_model, specs):
    speed = 12.0
    e = [sweep_energy_per_m(energy_model, specs[c], speed) for c in classes]
    plan = CoveragePlanner(0.2).plan(RECT, 60.0, 90.0, k=len(classes), energy_per_m=e)
    assert plan.coverage_fraction() >= 0.98
    energy = [
        energy_model.path_cost(specs[c], 0.0, r.waypoints, airspeed=speed).energy_wh
        for c, r in zip(classes, plan.routes, strict=True)
    ]
    mean = sum(energy) / len(energy)
    assert max(abs(x - mean) / mean for x in energy) <= 0.10
    # Contiguous pieces: each route starts where the previous one ended.
    for r0, r1 in zip(plan.routes, plan.routes[1:], strict=False):
        assert r0.waypoints[-1] == r1.waypoints[0]


def test_connector_used_for_transits_crossing_obstacles():
    calls = []

    def connector(a: Vec3, b: Vec3):
        calls.append((a, b))
        return [a, Vec3(a.x, a.y, a.z), b]

    # A wall splitting the area forces two cells and an obstacle-crossing transit.
    wall = Polygon([(390, -10), (410, -10), (410, 400), (390, 400)])
    CoveragePlanner(0.2).plan(RECT, 60.0, 90.0, obstacles=wall, connector=connector)
    assert calls


def test_empty_target_and_validation():
    plan = CoveragePlanner().plan(RECT, 60.0, 90.0, k=2, obstacles=RECT.buffer(10))
    assert len(plan.routes) == 2 and plan.coverage_fraction() == 1.0
    with pytest.raises(ValueError):
        CoveragePlanner(overlap=1.0)
    with pytest.raises(ValueError):
        CoveragePlanner().plan(RECT, 0.0, 90.0)
    with pytest.raises(ValueError):
        CoveragePlanner().plan(RECT, 60.0, 90.0, k=2, energy_per_m=[1.0])


def test_coverage_params_scale_footprint_with_altitude(specs):
    cfg = CoverageConfig()
    spec = specs["SCOUT"]
    alt, v, fp = coverage_params(TaskType.SURVEY, spec, cfg)
    assert (alt, v, fp) == (cfg.survey_altitude_m, spec.cruise_speed, spec.sensor_footprint_m)
    alt2, v2, fp2 = coverage_params(TaskType.SAR, spec, cfg)
    assert alt2 == cfg.sar_altitude_m and v2 == cfg.sar_speed_mps
    assert fp2 == pytest.approx(spec.sensor_footprint_m * alt2 / alt)
