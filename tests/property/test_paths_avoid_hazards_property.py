"""Property: planned paths never enter buffered hazard geometry (Phase 3 acceptance, PRD 14).

The safety oracle is the exact world geometry, independent of the voxel grid:
``HazardManager.segment_blocked`` (fire discs and active NFZ prisms, grown by
``routing.hazard_buffer_m``) and ``MapLayer.segment_clear`` (buildings).

1. **Default map** at T+45 min (both fires, the corridor NFZ active), with random extra
   fires. 1,000 random start/goal pairs, ground take-offs included, planned with the
   configured planner, smoothing on.
2. **Random small maps** (hypothesis): random buildings, fires and NFZs; every registered
   planner, smoothing on and off.

A pair whose endpoint lies inside a hazard, or that has no path, raises ``NoPathError``.
That is the correct outcome, not a violation. The test also requires most pairs to give a
path, so it cannot pass vacuously.
"""

import copy
from itertools import pairwise

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import uavsim.energy  # noqa: F401  (registers energy models)
from uavsim.core.config import RoutingConfig
from uavsim.core.errors import NoPathError
from uavsim.core.rng import make_rng
from uavsim.core.types import Vec3
from uavsim.energy.models import make_energy_model
from uavsim.routing import PlanConstraints, VoxelGrid, available_planners, make_planner
from uavsim.world.hazards import FireHazard

N_PAIRS = 1000
PAIRS_PER_HAZARD_SET = 100


def violations(grid: VoxelGrid, waypoints: tuple[Vec3, ...]) -> list[tuple[Vec3, Vec3]]:
    """Segments that cross buffered hazards or touch a building."""
    bad = []
    for a, b in pairwise(waypoints):
        if grid.hazards.segment_blocked(a, b, grid.hazard_buffer_m) or not grid.map.segment_clear(
            a, b, 0.0
        ):
            bad.append((a, b))
    return bad


def random_point(rng, grid: VoxelGrid, bands: list[float]) -> Vec3:
    """An endpoint: 10% uniform anywhere (may be inside a building or hazard), otherwise a
    random point in a free voxel, a third of them on open ground below it (take-off)."""
    size = grid.nx * grid.res_xy
    u = rng.random()
    if u < 0.1:
        z = 0.0 if rng.random() < 0.3 else float(rng.choice(bands))
        return Vec3(float(rng.uniform(0, size)), float(rng.uniform(0, size)), z)
    free = grid.free_indices()
    h = grid.res_xy / 2
    while True:
        c = grid.center(int(rng.choice(free)))
        p = Vec3(c.x + float(rng.uniform(-h, h)), c.y + float(rng.uniform(-h, h)), c.z)
        if u >= 0.4:
            return p
        ground = Vec3(p.x, p.y, 0.0)
        if not grid.map.is_occupied(ground, 0.0):  # not a rooftop column
            return ground


@pytest.mark.slow
def test_paths_avoid_hazards_property(default_world_t2700, energy_model, specs):
    w = default_world_t2700
    cfg = w.cfg
    base = VoxelGrid.from_world(w)
    size = base.nx * base.res_xy
    bands = list(cfg.world.altitude_bands_m)
    fleet = sorted(specs.values(), key=lambda s: s.cls)
    rng = make_rng(2026, "hazard-property")
    planned = rejected = 0
    failures = []
    for batch in range(N_PAIRS // PAIRS_PER_HAZARD_SET):
        hz = copy.deepcopy(base.hazards)
        for i in range(int(rng.integers(1, 4))):
            hz.add_fire(
                FireHazard(
                    f"P{batch}-{i}",
                    float(rng.uniform(0, size)),
                    float(rng.uniform(0, size)),
                    float(rng.uniform(80, 300)),
                )
            )
        grid = base.with_hazards(hz)
        planner = make_planner(cfg.routing.planner, grid, energy_model, cfg.routing)
        for _ in range(PAIRS_PER_HAZARD_SET):
            a, b = random_point(rng, grid, bands), random_point(rng, grid, bands)
            spec = fleet[int(rng.integers(len(fleet)))]
            try:
                path = planner.plan(a, b, spec, w.t, PlanConstraints(smoothing=True))
            except NoPathError:
                rejected += 1
                continue
            planned += 1
            assert path.waypoints[0] == a and path.waypoints[-1] == b
            bad = violations(grid, path.waypoints)
            if bad:
                failures.append((a, b, spec.cls, bad[:3]))
    assert not failures, f"{len(failures)} unsafe paths, e.g. {failures[:3]}"
    assert planned + rejected == N_PAIRS
    print(f"\nhazard property: planned={planned} rejected={rejected} unsafe=0")
    assert planned >= 0.85 * N_PAIRS, (planned, rejected)


# --- random small maps, every planner ------------------------------------------------------

MODEL = make_energy_model("rotary_zeng2019")
SMALL_CFG = RoutingConfig(hazard_buffer_m=25.0, risk_range_m=60.0, obstacle_clearance_m=5.0)

coord = st.floats(0.0, 1000.0, allow_nan=False)
building = st.tuples(
    st.floats(0, 900), st.floats(0, 900), st.floats(25, 150), st.floats(25, 150), st.floats(10, 120)
).map(lambda t: (t[0], t[1], t[0] + t[2], t[1] + t[3], t[4]))
fire = st.tuples(coord, coord, st.floats(20.0, 150.0))
nfz = st.tuples(st.floats(0, 800), st.floats(0, 800), st.floats(50, 200), st.floats(0, 50)).map(
    lambda t: (
        [[t[0], t[1]], [t[0] + t[2], t[1]], [t[0] + t[2], t[1] + t[2]], [t[0], t[1] + t[2]]],
        t[3],
        1000.0,
    )
)
point = st.tuples(coord, coord, st.sampled_from([0.0, 30.0, 45.0, 60.0])).map(lambda t: Vec3(*t))


@settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    buildings=st.lists(building, max_size=6),
    fires=st.lists(fire, max_size=3),
    nfzs=st.lists(nfz, max_size=2),
    wind=st.tuples(st.floats(-6, 6), st.floats(-6, 6)),
    pairs=st.lists(st.tuples(point, point), min_size=1, max_size=4),
    smoothing=st.booleans(),
)
def test_paths_avoid_hazards_random_maps(
    make_grid, specs, buildings, fires, nfzs, wind, pairs, smoothing
):
    grid = make_grid(
        buildings=buildings, fires=fires, nfzs=nfzs, wind=wind, sigma=0.5, routing=SMALL_CFG
    )
    for name in available_planners():
        planner = make_planner(name, grid, MODEL, SMALL_CFG)
        for a, b in pairs:
            try:
                path = planner.plan(a, b, specs["SCOUT"], 0.0, PlanConstraints(smoothing=smoothing))
            except NoPathError:
                continue
            assert not violations(grid, path.waypoints), (name, a, b, path.waypoints)
