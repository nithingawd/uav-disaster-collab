"""VoxelGrid: layout, blocking, wind, risk, costs, line walks and incremental updates."""

import copy
import itertools
import math

import numpy as np
import pytest

from uavsim.core.config import CostWeights, RoutingConfig
from uavsim.core.errors import NoPathError, RoutingError
from uavsim.core.rng import make_rng
from uavsim.core.types import Vec3
from uavsim.routing.grid import (
    H8_STEPS,
    INF,
    STEPS,
    VoxelGrid,
    edge_cost,
    hazard_key,
    octile_h,
)
from uavsim.world.hazards import FireHazard, FloodHazard

W = CostWeights()


def test_layout_levels_and_indexing(make_grid):
    g = make_grid(bands=(30.0, 60.0))
    assert list(g.z_levels) == [30.0, 40.0, 50.0, 60.0]
    assert (g.nx, g.ny, g.nz) == (40, 40, 4)
    i = g.index(2, 5, 7)
    assert g.unravel(i) == (2, 5, 7)
    assert g.center(i) == Vec3(187.5, 137.5, 50.0)
    assert g.voxel_at(Vec3(187.5, 137.5, 50.0)) == i
    assert g.voxel_at(Vec3(-1.0, 10.0, 40.0)) == -1
    assert g.voxel_at(Vec3(10.0, 10.0, 200.0)) == -1


def test_padding_is_blocked(make_grid):
    g = make_grid()
    b = g.blocked.reshape(g.NZ, g.NY, g.NX)
    assert b[0].all() and b[-1].all() and b[:, 0].all() and b[:, :, -1].all()
    assert not b[1:-1, 1:-1, 1:-1].any()


def test_level_range(make_grid):
    g = make_grid()
    assert g.level_range(None, None) == (1, 4)
    assert g.level_range(40.0, 40.0) == (2, 2)
    assert g.level_range(35.0, 55.0) == (2, 3)
    with pytest.raises(RoutingError):
        g.level_range(41.0, 49.0)


def test_buildings_block_up_to_roof_plus_clearance(make_grid):
    g = make_grid(
        buildings=[(400, 400, 450, 450, 42.0)],
        routing=RoutingConfig(obstacle_clearance_m=10.0, hazard_buffer_m=0.0, risk_range_m=0.0),
    )
    col = (16, 16)  # inside the building
    # Level bottoms: 25, 35, 45, 55 m; blocked while bottom <= 42 + 10.
    assert [bool(g.blocked3[k, *col]) for k in range(4)] == [True, True, True, False]
    # One cell beside the roof is blocked too (horizontal clearance), two cells is free.
    assert g.blocked3[0, 16, 15] and not g.blocked3[0, 16, 14]


def test_fire_blocks_every_level_and_free_centres_are_clear(make_grid):
    g = make_grid(fires=[(500.0, 500.0, 100.0)])
    assert g.blocked3[:, 20, 20].all()
    for i in g.free_indices():
        c = g.center(int(i))
        assert not g.hazards.is_blocked(c, g.hazard_buffer_m + 0.5)


def test_nfz_blocks_only_its_altitudes(make_grid):
    g = make_grid(nfzs=[([[300, 300], [700, 300], [700, 700], [300, 700]], 50.0, 1000.0)])
    # Buffer 25 m + 1 m: levels with top >= 24 m are blocked -> all four; use a tight NFZ.
    tight = make_grid(
        nfzs=[([[300, 300], [700, 300], [700, 700], [300, 700]], 58.0, 1000.0)],
        routing=RoutingConfig(hazard_buffer_m=0.0, risk_range_m=0.0, obstacle_clearance_m=0.0),
    )
    assert g.blocked3[:, 20, 20].all()
    assert [bool(tight.blocked3[k, 20, 20]) for k in range(4)] == [False, False, False, True]


def test_inactive_nfz_ignored_unless_in_lookahead(make_grid):
    g = make_grid()
    hz = copy.deepcopy(g.hazards)
    from uavsim.core.geometry import polygon_from_coords
    from uavsim.world.hazards import NoFlyZone

    hz.add_nfz(
        NoFlyZone("N", polygon_from_coords([[300, 300], [700, 300], [700, 700]]), 0, 1e3, 100)
    )
    assert not g.with_hazards(hz).blocked3.any()
    ahead = VoxelGrid(
        map_layer=g.map,
        z_levels=g.z_levels,
        res_z=g.res_z,
        building_blocked=g._building,
        hazards=hz,
        wind_x=g._wind3[0],
        wind_y=g._wind3[1],
        wind_epoch=0,
        routing=g.routing,
        lookahead_s=200.0,
    )
    assert ahead.blocked3.any()


def test_wind_matches_wind_field(default_world_t600):
    w = default_world_t600
    g = VoxelGrid.from_world(w)
    rng = make_rng(3, "wind-check")
    for i in rng.choice(g.free_indices(), 500):
        c = g.center(int(i))
        expect = w.wind.wind_at(c)
        assert g.wind_x[i] == pytest.approx(expect.x, abs=1e-12)
        assert g.wind_y[i] == pytest.approx(expect.y, abs=1e-12)
        assert g.wind_at(c).x == pytest.approx(expect.x, abs=1e-9)


def test_risk_field_falls_off_with_distance(make_grid):
    g = make_grid(fires=[(500.0, 500.0, 100.0)])
    lv = 1
    blocked_cols = g.hazard_mask[lv]
    assert (g.risk3[lv][blocked_cols] == 1.0).all()
    assert g.risk3[lv, 20, 0] == 0.0  # far away
    row = g.risk3[lv, 20]
    edge = int(np.flatnonzero(~blocked_cols[20])[-1])  # free cell nearest the fire, east side
    assert 0.0 < row[edge] < 1.0 or row[edge] == 0.0
    assert all(a >= b for a, b in itertools.pairwise(row[22:]))


def test_floods_do_not_change_the_hazard_key(make_grid):
    g = make_grid()
    hz = copy.deepcopy(g.hazards)
    k0 = hazard_key(hz)
    from shapely.geometry import box

    hz.add_flood(FloodHazard("FL", box(0, 0, 100, 100), 1.0))
    assert hazard_key(hz) == k0
    hz.add_fire(FireHazard("F", 10, 10, 5))
    assert hazard_key(hz) != k0


def test_edge_cost_lower_bounds(energy_model, specs, make_grid):
    g = make_grid(wind=(4.0, -2.0), sigma=1.0, fires=[(600.0, 400.0, 80.0)])
    prof = g.profile(specs["SCOUT"], 0.0, energy_model, W)
    rng = make_rng(1, "edges")
    for i in rng.choice(g.free_indices(), 400):
        i = int(i)
        for k, (dz, dy, dx) in enumerate(STEPS):
            j = i + int(g.offsets[k])
            if g.blocked[j]:
                continue
            c = edge_cost(i, j, k, g.wind_x, g.wind_y, g.risk, g.dirs, prof.prof)
            assert c < INF
            if dz == 0:
                assert c >= prof.h8[dy + 1, dx + 1] - 1e-12
                assert c >= prof.c2[H8_STEPS.index((dy, dx)), i % g.sz] - 1e-12
            assert c >= octile_h(i, j, g.sz, g.sy, prof.h8, prof.up, prof.down) - 1e-12


def test_edge_cost_matches_energy_model_in_still_air(energy_model, specs, make_grid):
    g = make_grid()
    spec = specs["SCOUT"]
    prof = g.profile(spec, 0.0, energy_model, CostWeights(time=0.0, energy=1.0, risk=0.0))
    i = g.index(1, 10, 10)
    k = STEPS.index((0, 0, 1))
    c = edge_cost(i, i + 1, k, g.wind_x, g.wind_y, g.risk, g.dirs, prof.prof)
    seg = energy_model.path_cost(spec, 0.0, (g.center(i), g.center(i + 1)))
    assert c == pytest.approx(seg.energy_wh, rel=1e-9)


def test_walk_line_clear_blocked_and_corner_touch(make_grid):
    g = make_grid(
        buildings=[(500, 500, 525, 525, 200.0)],
        routing=RoutingConfig(obstacle_clearance_m=0.0, hazard_buffer_m=0.0, risk_range_m=0.0),
    )
    assert g.segment_free(Vec3(100, 100, 40), Vec3(900, 100, 50))
    assert not g.segment_free(Vec3(100, 512, 40), Vec3(900, 512, 40))
    # Through the building's corner exactly: rejected (corner touch counts as a collision).
    assert not g.segment_free(Vec3(450, 450, 40), Vec3(575, 575, 40))
    # Out of the grid.
    assert not g.segment_free(Vec3(100, 100, 40), Vec3(1200, 100, 40))


def test_line_cost_is_additive(energy_model, specs, make_grid):
    g = make_grid(wind=(3.0, 1.0), sigma=0.5)
    prof = g.profile(specs["HEAVY"], 0.0, energy_model, W)
    a, b, c = Vec3(100, 100, 40), Vec3(400, 300, 50), Vec3(800, 900, 30)
    _, c_ac, _ = g.line_cost(a, c, prof)
    m = Vec3(*(a[d] + 0.37 * (c[d] - a[d]) for d in range(3)))
    _, c1, _ = g.line_cost(a, m, prof)
    _, c2, _ = g.line_cost(m, c, prof)
    assert c1 + c2 == pytest.approx(c_ac, rel=1e-9)
    assert g.line_cost(a, b, prof)[0]


def test_connect_ground_start_uses_vertical_connector(make_grid):
    g = make_grid()
    v, conn = g.connect(Vec3(512.0, 512.0, 0.0), *g.level_range(None, None))
    assert conn == [Vec3(512.0, 512.0, 30.0)]
    assert g.unravel(v) == (0, 20, 20)
    v2, conn2 = g.connect(g.center(v), *g.level_range(None, None))
    assert v2 == v and conn2 == []


def test_connect_inside_fire_raises(make_grid):
    g = make_grid(fires=[(500.0, 500.0, 100.0)])
    with pytest.raises(NoPathError):
        g.connect(Vec3(500.0, 500.0, 0.0), *g.level_range(None, None))
    with pytest.raises(NoPathError):
        g.connect(Vec3(-5.0, 500.0, 40.0), *g.level_range(None, None))


@pytest.mark.parametrize("change", ["add", "grow", "move", "remove"])
def test_with_hazards_delta_and_profiles_match_full_rebuild(change, energy_model, specs, make_grid):
    g = make_grid(wind=(2.0, 1.0), sigma=0.7, fires=[(300.0, 300.0, 60.0)])
    spec = specs["SCOUT"]
    g.profile(spec, 0.0, energy_model, W)
    hz = copy.deepcopy(g.hazards)
    if change == "add":
        hz.add_fire(FireHazard("new", 700.0, 650.0, 90.0))
    elif change == "grow":
        hz.fires["F0"].radius_m += 30.0
    elif change == "move":
        hz.fires["F0"].cx += 200.0
    else:
        hz.remove("F0")
    g1 = g.with_hazards(hz)
    delta = g1.delta_from(g)
    assert delta is not None
    assert np.array_equal(np.sort(delta), np.sort(g1.changed_voxels(g)))
    full = VoxelGrid(
        map_layer=g.map,
        z_levels=g.z_levels,
        res_z=g.res_z,
        building_blocked=g._building,
        hazards=hz,
        wind_x=g._wind3[0],
        wind_y=g._wind3[1],
        wind_epoch=g.wind_epoch,
        routing=g.routing,
    )
    p_inc = g1.profile(spec, 0.0, energy_model, W)
    p_full = full.profile(spec, 0.0, energy_model, W)
    assert np.array_equal(p_inc.c2, p_full.c2)
    assert np.array_equal(p_inc.h8, p_full.h8)
    assert g1.delta_from(full) is None


def test_with_wind_changes_epoch_and_key(default_world_t600):
    w = default_world_t600
    g = VoxelGrid.from_world(w)
    field = copy.deepcopy(w.wind)
    field.advance_to(w.t + 120)
    g2 = g.with_wind(field)
    assert g2.wind_epoch == field.epoch != g.wind_epoch
    assert g2.key != g.key and not g2.same_wind(g)
    assert g.same_wind(g.with_hazards(g.hazards))


def test_blocked_footprint_and_path_risk(make_grid, energy_model, specs):
    g = make_grid(fires=[(500.0, 500.0, 100.0)])
    fp = g.blocked_footprint(40.0)
    assert fp.contains(g.hazards.fires["F0"].footprint())
    assert g.blocked_footprint(40.0, fp.buffer(-1000)).is_empty
    pts = [Vec3(100, 100, 40), Vec3(900, 100, 40)]
    assert g.path_risk(pts, [10.0]) == 0.0
    near = [Vec3(100, 500 - 165, 40), Vec3(900, 500 - 165, 40)]
    assert g.path_risk(near, [10.0]) > 0.0
    assert math.isfinite(g.risk_at(Vec3(10, 10, 0.0)))
