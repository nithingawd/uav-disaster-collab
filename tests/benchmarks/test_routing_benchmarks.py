"""Phase 3 routing benchmarks on the default map (PRD 14, Phase 3 gate).

Each test records its numbers, and all of them are written as JSON to
``$UAVSIM_BENCH_REPORT`` (default ``build/benchmarks/routing.json``) at module teardown.

``UAVSIM_PERF_SCALE`` (default 1) multiplies the latency budgets, for slow CI machines.
Timings exclude Numba compilation: every planner is warmed up first.

The D* Lite protocol (ADR 0007) runs three hazard-insertion scenarios, all on the
remaining route of a 2 km+ transit, with the UAV 20% of the way along:
- ``on_path``: a 150-300 m fire centred on the route.
- ``near_route``: a 100-300 m fire within 1 km of the route.
- ``growth``: an existing nearby fire grows by 20 m (one 40 s hazard update).

The PRD 14 gate (>= 3x, median) is measured on ``off_route`` (ADR 0007 amendment, chosen by
the owner in Phase 4): a 100-200 m fire centred 1.0-2.5 km from the remaining route, and at
least 1 km from it. The other scenarios are reported only:
- ``off_route_growth``: such a fire grows by 20 m.
- ``on_path``, ``near_route`` and ``growth`` (above).
"""

import copy
import json
import math
import os
import time
from itertools import pairwise
from pathlib import Path as FsPath
from typing import Any

import numpy as np
import pytest
from shapely.geometry import LineString, Point

import uavsim.energy  # noqa: F401  (registers energy models)
from uavsim.core.errors import NoPathError
from uavsim.core.rng import make_rng
from uavsim.core.types import Vec3
from uavsim.cost import CostOracle, calibrate, sample_pairs
from uavsim.routing import (
    AStar3D,
    CoveragePlanner,
    DStarLite,
    PlanConstraints,
    ThetaStar3D,
    VoxelGrid,
    make_planner,
)
from uavsim.routing.coverage import coverage_params
from uavsim.world.hazards import FireHazard

PERF_SCALE = float(os.environ.get("UAVSIM_PERF_SCALE", "1"))
REPORT = FsPath(os.environ.get("UAVSIM_BENCH_REPORT", "build/benchmarks/routing.json"))
N_PAIRS = 40
RAW = PlanConstraints(smoothing=False)

pytestmark = pytest.mark.slow
RESULTS: dict[str, Any] = {}


@pytest.fixture(scope="module", autouse=True)
def _write_report():
    yield
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    RESULTS["perf_scale"] = PERF_SCALE
    REPORT.write_text(json.dumps(RESULTS, indent=1, sort_keys=True))


@pytest.fixture(scope="module")
def bench(default_world_t600, energy_model):
    w = default_world_t600
    g = VoxelGrid.from_world(w)
    spec = w.uavs["SCOUT-01"].spec
    rng = make_rng(1, "bench")
    free = g.free_indices()
    pairs: list[tuple[Vec3, Vec3]] = []
    while len(pairs) < N_PAIRS:
        a, b = (g.center(int(x)) for x in rng.choice(free, 2))
        if math.hypot(a.x - b.x, a.y - b.y) >= 2000:
            pairs.append((a, b))
    return w, g, spec, pairs, energy_model


def stats_ms(ts: list[float]) -> dict[str, float]:
    return {
        "median_ms": float(np.median(ts) * 1e3),
        "p90_ms": float(np.percentile(ts, 90) * 1e3),
        "n": len(ts),
    }


def time_plans(planner, pairs, spec, t, c):
    planner.plan(*pairs[0], spec, t, c)  # warm-up (JIT, profile caches)
    ts, paths = [], []
    for a, b in pairs:
        t0 = time.perf_counter()
        paths.append(planner.plan(a, b, spec, t, c))
        ts.append(time.perf_counter() - t0)
    return ts, paths


def assert_safe(w, cfg, path):
    for a, b in pairwise(path.waypoints):
        assert not w.hazards.segment_blocked(a, b, cfg.routing.hazard_buffer_m)
        assert w.map.segment_clear(a, b, 0.0)


def test_astar_single_query_latency(bench):
    w, g, spec, pairs, model = bench
    out = {}
    for smoothing in (False, True):
        planner = AStar3D(g, model, w.cfg.routing)
        ts, paths = time_plans(planner, pairs, spec, w.t, PlanConstraints(smoothing=smoothing))
        for p in paths:
            assert_safe(w, w.cfg, p)
        out["smoothed" if smoothing else "raw"] = {
            **stats_ms(ts),
            "median_expansions": float(np.median([p.expansions for p in paths])),
        }
    RESULTS["astar"] = out
    assert out["raw"]["median_ms"] <= 100.0 * PERF_SCALE


def test_theta_star_latency_and_quality(bench):
    w, g, spec, pairs, model = bench
    ts, paths = time_plans(ThetaStar3D(g, model, w.cfg.routing), pairs, spec, w.t, RAW)
    a_paths = [AStar3D(g, model, w.cfg.routing).plan(a, b, spec, w.t, RAW) for a, b in pairs]
    ratio = [p.search_cost / q.search_cost for p, q in zip(paths, a_paths, strict=True)]
    for p in paths:
        assert_safe(w, w.cfg, p)
    RESULTS["theta_star"] = {
        **stats_ms(ts),
        "median_cost_ratio_vs_astar": float(np.median(ratio)),
        "max_cost_ratio_vs_astar": float(np.max(ratio)),
    }
    assert np.median(ratio) <= 1.0 + 1e-9


def _along(path, f):
    pts = path.waypoints
    cum = np.cumsum([0.0] + [math.dist(u, v) for u, v in pairwise(pts)])
    d = f * cum[-1]
    k = int(min(max(np.searchsorted(cum, d) - 1, 0), len(cum) - 2))
    s = (d - cum[k]) / max(cum[k + 1] - cum[k], 1e-9)
    u, v = pts[k], pts[k + 1]
    return Vec3(*(u[i] + (v[i] - u[i]) * s for i in range(3)))


def _dstar_case(kind, a, b, g, spec, model, cfg, rng):
    """One replan: ``(t_dstar, t_astar, equal_cost)`` or ``None`` if the case is degenerate."""
    ds = DStarLite(g, model, cfg.routing)
    p0 = ds.plan(a, b, spec, 600.0, RAW)
    s1 = _along(p0, 0.2)
    hz = copy.deepcopy(g.hazards)
    p = _along(p0, 0.2 + 0.8 * rng.random()) if kind != "on_path" else _along(p0, 0.5)
    if kind in ("off_route", "off_route_growth"):
        line = LineString([(q.x, q.y) for q in p0.waypoints])
        cx = cy = r = 0.0
        for _ in range(200):
            q = _along(p0, 0.2 + 0.8 * rng.random())
            ang, d = 2 * math.pi * rng.random(), 1000 + 1500 * rng.random()
            cx, cy, r = q.x + d * math.cos(ang), q.y + d * math.sin(ang), 100 + 100 * rng.random()
            if 200 < cx < 9800 and 200 < cy < 9800 and line.distance(Point(cx, cy)) > 1000:
                break
        hz.add_fire(FireHazard("Fx", cx, cy, r))
    elif kind == "on_path":
        hz.add_fire(FireHazard("Fx", p.x, p.y, 150 + 150 * rng.random()))
    elif kind == "near_route":
        ang, d = 2 * math.pi * rng.random(), 1000 * rng.random()
        hz.add_fire(
            FireHazard(
                "Fx", p.x + d * math.cos(ang), p.y + d * math.sin(ang), 100 + 200 * rng.random()
            )
        )
    else:
        hz.add_fire(FireHazard("Fx", p.x + 450, p.y, 200.0))
    g1 = g.with_hazards(hz)
    try:
        if kind in ("growth", "off_route_growth"):  # absorb the fire, then time its growth
            if not g1.is_free(g1.voxel_at(s1)):
                return None
            ds.set_grid(g1)
            ds.replan(s1, 600.0)
            hz = copy.deepcopy(hz)
            hz.fires["Fx"].radius_m += 20.0
            g1 = g1.with_hazards(hz)
        if not g1.is_free(g1.voxel_at(s1)):
            return None
        t0 = time.perf_counter()
        ds.set_grid(g1)
        p1 = ds.replan(s1, 600.0)
        t_ds = time.perf_counter() - t0
    except NoPathError:
        return None
    astar = AStar3D(g1, model, cfg.routing)
    astar.profile(spec, 0.0)  # both planners get the derived grid's profile ready-made
    t0 = time.perf_counter()
    q1 = astar.plan(s1, b, spec, 600.0, RAW)
    t_a = time.perf_counter() - t0
    for u, v in pairwise(p1.waypoints):
        assert not hz.segment_blocked(u, v, cfg.routing.hazard_buffer_m)
    return t_ds, t_a, abs(p1.search_cost - q1.search_cost) <= 1e-6 * q1.search_cost


GATED = "off_route"
REPORTED = ("off_route_growth", "on_path", "near_route", "growth")


def test_dstar_replan_speedup(bench):
    w, g, spec, pairs, model = bench
    rng = make_rng(2, "dstar-bench")
    _dstar_case("near_route", *pairs[0], g, spec, model, w.cfg, rng)  # warm-up
    out = {}
    for kind in (GATED, *REPORTED):
        rows = [
            r for a, b in pairs[:25] if (r := _dstar_case(kind, a, b, g, spec, model, w.cfg, rng))
        ]
        assert rows and all(r[2] for r in rows), f"{kind}: D* Lite cost differs from A*"
        t_ds, t_a = [r[0] for r in rows], [r[1] for r in rows]
        out[kind] = {
            "n": len(rows),
            "dstar_median_ms": float(np.median(t_ds) * 1e3),
            "astar_median_ms": float(np.median(t_a) * 1e3),
            "speedup_ratio_of_medians": float(np.median(t_a) / np.median(t_ds)),
        }
    RESULTS["dstar_lite"] = out
    speedup = out[GATED]["speedup_ratio_of_medians"]
    assert speedup >= 3.0 / PERF_SCALE, f"D* Lite {GATED} speed-up {speedup:.2f}x < 3x"


def test_fast_oracle_accuracy(bench):
    w, g, _, _, model = bench
    planner = make_planner(w.cfg.routing.planner, g, model, w.cfg.routing)
    specs = {u.id: u.spec for u in w.uavs.values()}
    out = {}
    for cls in sorted({s.cls for s in specs.values()}):
        spec = next(s for s in specs.values() if s.cls == cls)
        orc = CostOracle(planner, model, specs, w.cfg.cost)
        bands = w.cfg.world.altitude_bands_m
        cal_pairs = sample_pairs(g, make_rng(7, f"cal-{cls}"), 100, 300.0, bands)
        orc.calibrations[cls] = calibrate(orc, spec, cal_pairs)
        errs = []
        t_fast = []
        for a, b in sample_pairs(g, make_rng(8, f"eval-{cls}"), 100, 300.0, bands):  # held out
            ex = orc.exact(spec, a, b)
            if not ex.feasible:
                continue
            t0 = time.perf_counter()
            fast = orc.fast(spec, a, b)
            t_fast.append(time.perf_counter() - t0)
            errs.append(abs(fast.energy_wh / ex.energy_wh - 1.0))
        out[cls] = {
            "within_15pct": float(np.mean(np.array(errs) <= 0.15)),
            "median_abs_err": float(np.median(errs)),
            "p90_abs_err": float(np.percentile(errs, 90)),
            "fast_query_median_us": float(np.median(t_fast) * 1e6),
            "n": len(errs),
        }
    RESULTS["cost_oracle"] = out
    for cls, v in out.items():
        assert v["within_15pct"] >= 0.9, cls


def test_coverage_on_default_map(bench, specs):
    from shapely.geometry import box

    from uavsim.core.types import TaskType

    w, g, _, _, _ = bench
    alt, _, fp = coverage_params(TaskType.SURVEY, specs["SCOUT"], w.cfg.routing.coverage)
    area = box(3000, 3000, 4500, 4200)
    obstacles = g.blocked_footprint(alt, area)
    plan = CoveragePlanner(w.cfg.routing.coverage.overlap).plan(
        area, fp, alt, k=3, obstacles=obstacles
    )
    frac = plan.coverage_fraction()
    RESULTS["coverage"] = {"fraction": frac, "lanes": sum(len(r.lanes) for r in plan.routes)}
    assert frac >= 0.98
