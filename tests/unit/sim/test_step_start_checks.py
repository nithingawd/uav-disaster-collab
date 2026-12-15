"""Step-start route checks against hazards (ADR 0010, ADR 0012)."""

import math
from pathlib import Path

from uavsim.core.config import load_config
from uavsim.core.types import Vec3
from uavsim.sim.engine import _seg_point_dist2
from uavsim.sim.runner import build_engine, with_overrides
from uavsim.world.hazards import FireHazard

REPO_ROOT = Path(__file__).resolve().parents[3]


def _engine():
    cfg = with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), "greedy_nearest", seed=1
    )
    eng = build_engine(cfg)
    eng.run(200)
    return eng


def _crosses(pts: list[Vec3], f: FireHazard) -> bool:
    return any(
        _seg_point_dist2(pts[i], pts[i + 1], f.cx, f.cy) <= f.radius_m**2
        for i in range(len(pts) - 1)
    )


def test_route_from_inside_the_spread_margin_is_still_checked():
    """A UAV outside a fire but inside its spread margin (e.g. just lifted off a pad next
    to it) starts a step whose route crosses the live fire: the route must be repaired,
    not skipped as if the UAV were escaping (seed 104 incursion, ADR 0012)."""
    eng = _engine()
    a = next(
        x
        for x in eng._order
        if x.alive and x.airborne and x.uav.pos.z > 20 and x.step is not None and x.route
    )
    p = a.uav.pos
    d = (1.0, 0.0)  # fly east
    q = Vec3(p.x + 1500.0 * d[0], p.y + 1500.0 * d[1], p.z)
    r = 200.0
    # Centre 100 m off the route, so the route crosses the live fire. The UAV is 15 m
    # outside the live fire plus the check buffer, but inside the 60 s spread margin.
    gap = r + eng.cfg.routing.hazard_buffer_m * eng.cfg.agents.route_check_buffer_frac + 15.0
    along = math.sqrt(gap**2 - 100.0**2)
    fire = FireHazard("FIRE-T", p.x + along, p.y + 100.0, r, growth_mps=2.0, drift_factor=0.0)
    eng.world.hazards.add_fire(fire)
    eng._refresh_grid(eng.world.t, hazards=True)
    assert eng._hazard_check().point(p)  # inside the spread margin
    a.replace_route([q])
    eng._departures.pop(a.id, None)  # the step starts now

    eng._step_start_checks(eng.world.t)

    assert not (a.plan is not None and _crosses([a.uav.pos, *a.route], fire))


def test_uav_inside_the_live_fire_is_left_to_the_escape_reflex():
    """Inside the live fire, the route is the way out: the step-start check leaves it."""
    eng = _engine()
    a = next(
        x
        for x in eng._order
        if x.alive and x.airborne and x.uav.pos.z > 20 and x.step is not None and x.route
    )
    p = a.uav.pos
    fire = FireHazard("FIRE-T", p.x + 50.0, p.y, 200.0, drift_factor=0.0)
    eng.world.hazards.add_fire(fire)
    q = Vec3(p.x - 1500.0, p.y, p.z)
    a.replace_route([q])
    eng._departures.pop(a.id, None)

    eng._step_start_checks(eng.world.t)

    assert a.route == [q]


def test_station_with_a_pad_inside_the_route_check_is_unusable_for_planning():
    """A pad that the route check would refuse as a goal (inside a fire's spread margin)
    must not be planned to, even if the station is clear of the live fire plus the planning
    buffer. Otherwise every replan sends a UAV there and every step start aborts it
    (comm_blackout seed 1 abort loop, ADR 0016)."""
    eng = _engine()
    st = eng.world.stations["S1"]
    c = st.pos
    pad = max(eng.navigator.pads(st), key=lambda p: math.hypot(p.x - c.x, p.y - c.y))
    ux, uy = (pad.x - c.x, pad.y - c.y) if pad != c else (1.0, 0.0)
    n = math.hypot(ux, uy)
    r = 200.0
    d = r + eng.cfg.routing.hazard_buffer_m + 20.0  # from the outermost pad, away from c
    fire = FireHazard(
        "FIRE-T", pad.x + d * ux / n, pad.y + d * uy / n, r, growth_mps=2.0, drift_factor=0.0
    )
    eng.world.hazards.add_fire(fire)
    assert not eng.world.hazards.is_blocked(c, eng.cfg.routing.hazard_buffer_m)
    assert eng._hazard_check().point(pad)

    eng._sync_stations(eng.world.t)

    assert not eng.scheduler.station("S1").online


def test_blocked_pad_is_excluded_from_allocation_until_clear(monkeypatch):
    eng = build_engine(load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT))
    a = eng.agents["HEAVY-03"]
    blocked = a.uav.pos
    groups = []
    monkeypatch.setattr(
        eng, "_allocate_group", lambda t, g, snap, busy: groups.append(snap.planning_group)
    )
    eng.actx.no_takeoff = lambda p: p == blocked

    assert eng.run_round(0, frozenset(), "FULL")
    assert groups and all(a.id not in group for group in groups)
    eng.actx.no_takeoff = lambda p: False
    groups.clear()
    assert eng.run_round(1, frozenset(), "FULL")
    assert any(a.id in group for group in groups)
