"""Wind-aware numeric integration along polylines (PRD 8.5 "Energy along a segment")."""

import math

import numpy as np
import pytest

from uavsim.core.config import WindConfig
from uavsim.core.rng import make_rng
from uavsim.core.types import UAVSpec, UAVState, Vec3
from uavsim.energy.battery import BatteryModel
from uavsim.energy.models import (
    INFEASIBLE,
    EnergyModel,
    SegmentCost,
    WindFn,
    ground_speed,
    wind_fn,
)
from uavsim.world.wind import WindField


def const_wind(wx: float, wy: float) -> WindFn:
    return lambda _p, _t: Vec3(wx, wy, 0.0)


def test_ground_speed_wind_triangle() -> None:
    east = (1.0, 0.0)
    assert ground_speed(15.0, east, Vec3(0, 0, 0)) == pytest.approx(15.0)
    assert ground_speed(15.0, east, Vec3(5, 0, 0)) == pytest.approx(20.0)
    assert ground_speed(15.0, east, Vec3(-5, 0, 0)) == pytest.approx(10.0)
    assert ground_speed(15.0, east, Vec3(0, 9, 0)) == pytest.approx(12.0)  # 9-12-15
    assert ground_speed(15.0, east, Vec3(0, 16, 0)) is None  # crosswind > airspeed
    assert ground_speed(15.0, east, Vec3(-15, 0, 0)) is None  # no headway


def test_still_air_level_leg(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    spec = specs["SCOUT"]
    a, b = Vec3(0, 0, 60), Vec3(3000, 4000, 60)
    cost = energy_model.path_cost(spec, 0.0, [a, b])
    t = 5000 / spec.cruise_speed
    p = energy_model.power(spec, spec.cruise_speed)
    assert cost.time_s == pytest.approx(t)
    assert cost.energy_wh == pytest.approx(BatteryModel.from_spec(spec).draw_wh(p, t))


def test_headwind_costs_more_than_tailwind(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    spec = specs["SCOUT"]
    path = [Vec3(0, 0, 60), Vec3(5000, 0, 60)]
    calm = energy_model.path_cost(spec, 0.0, path)
    head = energy_model.path_cost(spec, 0.0, path, const_wind(-5, 0))
    tail = energy_model.path_cost(spec, 0.0, path, const_wind(5, 0))
    assert tail.energy_wh < calm.energy_wh < head.energy_wh
    assert head.time_s == pytest.approx(5000 / 10)
    assert tail.time_s == pytest.approx(5000 / 20)


def test_strong_headwind_uses_max_speed_or_fails(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    spec = specs["SCOUT"]  # cruise 15, max 20
    path = [Vec3(0, 0, 60), Vec3(1000, 0, 60)]
    fast = energy_model.path_cost(spec, 0.0, path, const_wind(-16, 0))
    assert fast.feasible
    assert fast.time_s == pytest.approx(1000 / 4)
    assert energy_model.path_cost(spec, 0.0, path, const_wind(-25, 0)) == INFEASIBLE
    assert not INFEASIBLE.feasible


def test_climb_and_descent(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    spec = specs["HEAVY"]
    bm = BatteryModel.from_spec(spec)
    up = energy_model.path_cost(spec, 0.0, [Vec3(0, 0, 0), Vec3(0, 0, 90)])
    down = energy_model.path_cost(spec, 0.0, [Vec3(0, 0, 90), Vec3(0, 0, 0)])
    dt = 90 / spec.climb_rate
    assert up.time_s == pytest.approx(dt) and down.time_s == pytest.approx(dt)
    p_up = energy_model.power(spec, 0.0, climb_rate=spec.climb_rate, hover=True)
    assert up.energy_wh == pytest.approx(bm.draw_wh(p_up, dt))
    # descent recovers nothing: it costs exactly hover power for its duration
    assert down.energy_wh == pytest.approx(bm.draw_wh(energy_model.power(spec, 0.0), dt))
    assert down.energy_wh < up.energy_wh


def test_mixed_leg_climbs_first_then_cruises(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    spec = specs["SCOUT"]
    a, b = Vec3(0, 0, 0), Vec3(1500, 0, 60)
    whole = energy_model.path_cost(spec, 0.0, [a, b])
    parts = [
        energy_model.path_cost(spec, 0.0, [a, Vec3(0, 0, 60)]),
        energy_model.path_cost(spec, 0.0, [Vec3(0, 0, 60), b]),
    ]
    assert whole.energy_wh == pytest.approx(sum(p.energy_wh for p in parts))
    assert whole.time_s == pytest.approx(sum(p.time_s for p in parts))


def test_vtol_cruises_on_wing_and_climbs_on_rotors(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    vtol = specs["VTOL"]
    level = energy_model.path_cost(vtol, 0.0, [Vec3(0, 0, 90), Vec3(10_000, 0, 90)])
    expected_p = energy_model.power(vtol, vtol.cruise_speed)
    assert level.energy_wh == pytest.approx(
        BatteryModel.from_spec(vtol).draw_wh(expected_p, level.time_s)
    )
    climb = energy_model.path_cost(vtol, 0.0, [Vec3(0, 0, 0), Vec3(0, 0, 90)])
    assert climb.energy_wh / climb.time_s > 3 * level.energy_wh / level.time_s


def test_subsegment_length_does_not_matter_in_uniform_wind(specs: dict[str, UAVSpec]) -> None:
    from uavsim.energy.rotary import RotaryWingModel

    spec = specs["RELAY"]
    path = [Vec3(0, 0, 60), Vec3(2000, 1000, 90), Vec3(500, 3000, 30)]
    w = const_wind(3, -2)
    coarse = RotaryWingModel(max_subsegment_m=5000).path_cost(spec, 0.5, path, w)
    fine = RotaryWingModel(max_subsegment_m=10).path_cost(spec, 0.5, path, w)
    assert fine.energy_wh == pytest.approx(coarse.energy_wh, rel=1e-9)
    assert fine.time_s == pytest.approx(coarse.time_s, rel=1e-9)


def test_wind_sampled_along_path_and_time(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    spec = specs["SCOUT"]
    path = [Vec3(0, 0, 60), Vec3(4000, 0, 60)]
    # Headwind only in the second half of the path; and only after t = 1000 s
    half = energy_model.path_cost(
        spec, 0.0, path, lambda p, _t: Vec3(-5 if p.x > 2000 else 0, 0, 0)
    )
    calm = energy_model.path_cost(spec, 0.0, path)
    full = energy_model.path_cost(spec, 0.0, path, const_wind(-5, 0))
    assert calm.energy_wh < half.energy_wh < full.energy_wh
    later = energy_model.path_cost(
        spec, 0.0, path, lambda _p, t: Vec3(-5 if t > 1000 else 0, 0, 0), t0=0.0
    )
    assert later.energy_wh == pytest.approx(calm.energy_wh)


def test_segment_energy_uses_uav_payload(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    spec = specs["HEAVY"]
    path = [Vec3(0, 0, 60), Vec3(2000, 0, 60)]
    light = UAVState("H1", spec, path[0], Vec3(0, 0, 0), 1000.0, 0.0, "IDLE")
    loaded = UAVState("H2", spec, path[0], Vec3(0, 0, 0), 1000.0, 6.0, "IDLE")
    e_light = energy_model.segment_energy(light, path)
    e_loaded = energy_model.segment_energy(loaded, path)
    assert e_loaded.energy_wh > e_light.energy_wh
    assert e_loaded == energy_model.path_cost(spec, 6.0, path)


def test_degenerate_paths(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    spec = specs["SCOUT"]
    assert energy_model.path_cost(spec, 0.0, []) == SegmentCost(0.0, 0.0)
    assert energy_model.path_cost(spec, 0.0, [Vec3(1, 2, 3)]) == SegmentCost(0.0, 0.0)
    p = Vec3(5, 5, 50)
    assert energy_model.path_cost(spec, 0.0, [p, p]) == SegmentCost(0.0, 0.0)


def test_hold_cost_hover_in_wind_and_survey(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    spec = specs["SCOUT"]
    bm = BatteryModel.from_spec(spec)
    pos = Vec3(0, 0, 60)
    calm = energy_model.hold_cost(spec, 0.0, pos, 300.0)
    assert calm.energy_wh == pytest.approx(bm.draw_wh(energy_model.power(spec, 0.0), 300.0))
    windy = energy_model.hold_cost(spec, 0.0, pos, 300.0, const_wind(6, 8))
    assert windy.energy_wh == pytest.approx(bm.draw_wh(energy_model.power(spec, 10.0), 300.0))
    survey = energy_model.hold_cost(spec, 0.0, pos, 300.0, airspeed=12.0)
    assert survey.energy_wh == pytest.approx(bm.draw_wh(energy_model.power(spec, 12.0), 300.0))
    assert energy_model.hold_cost(spec, 0.0, pos, 0.0) == SegmentCost(0.0, 0.0)
    assert energy_model.hold_cost(spec, 0.0, pos, 125.0).time_s == 125.0


def test_wind_fn_adapts_world_wind_field(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    field = WindField(WindConfig(), (10_000, 10_000), (30, 60, 90), make_rng(1, "wind"))
    fn = wind_fn(field)
    p = Vec3(1234, 5678, 60)
    assert fn(p, 99.0) == field.wind_at(p)
    cost = energy_model.path_cost(specs["SCOUT"], 0.0, [Vec3(0, 0, 60), p], fn)
    assert cost.feasible and math.isfinite(cost.energy_wh)
    assert np.isfinite(cost.time_s)
