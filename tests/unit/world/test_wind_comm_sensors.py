import math

import numpy as np
import pytest
from shapely.geometry import box

from uavsim.core.config import CommConfig, WindConfig
from uavsim.core.rng import make_rng
from uavsim.core.types import Capability, ChargingStation, TaskType, UAVSpec, UAVState, Vec3
from uavsim.world.comm import Blackout, CommModel
from uavsim.world.sensors import CollapsedZone, SensorModel
from uavsim.world.wind import WindField

BANDS = (30.0, 60.0, 120.0)


def _wind(seed: int = 1, sigma: float = 1.0) -> WindField:
    cfg = WindConfig(mean_mps=(3.0, 1.0), turbulence_sigma=sigma, update_period_s=60)
    return WindField(cfg, (10000, 10000), BANDS, make_rng(seed, "wind"))


def test_wind_deterministic_and_time_varying() -> None:
    a, b = _wind(), _wind()
    p = Vec3(4321, 1234, 75)
    assert a.wind_at(p) == b.wind_at(p)
    w0 = a.wind_at(p)
    a.advance_to(59)
    assert a.wind_at(p) == w0 and a.epoch == 0
    a.advance_to(600)
    assert a.epoch == 10 and a.wind_at(p) != w0


def test_wind_without_turbulence_is_sheared_mean() -> None:
    w = _wind(sigma=0.0)
    low, high = w.wind_at(Vec3(500, 500, 30)), w.wind_at(Vec3(500, 500, 120))
    assert low.x == pytest.approx(3.0 * 3.0 ** (1 / 7))
    assert high.x > low.x
    assert high.x / high.y == pytest.approx(3.0)


def test_wind_change_relaxes_to_new_mean() -> None:
    w = _wind(sigma=0.0)
    w.set_mean((0.0, -5.0))
    w.advance_to(60 * 200)
    v = w.wind_at(Vec3(5000, 5000, 30))
    assert v.x == pytest.approx(0.0, abs=1e-3)
    assert v.y < -5.0


def _spec(rng_m: float) -> UAVSpec:
    return UAVSpec(
        cls="T", mass_empty_kg=1, max_payload_kg=0, battery_wh=100, cruise_speed=10,
        max_speed=15, climb_rate=2, rotor_disc_area_m2=0.5, n_rotors=4, is_fixed_wing=False,
        capabilities=frozenset({Capability.CAMERA_THERMAL}), comm_range_m=rng_m,
        sensor_footprint_m=50,
    )  # fmt: skip


def _uav(uid: str, x: float, y: float, rng_m: float = 2000) -> UAVState:
    return UAVState(uid, _spec(rng_m), Vec3(x, y, 60), Vec3(0, 0, 0), 100, 0, "IDLE")


STATION = ChargingStation("B1", Vec3(0, 0, 0), 2, 500, None, False)


def test_comm_links_follow_distance() -> None:
    m = CommModel(CommConfig(gcs_range_m=5000))
    g = m.build_graph(0, [_uav("A", 1000, 0), _uav("B", 2500, 0)], [STATION])
    assert g.has_edge("A", "B") and g.has_edge("A", "B1") and g.has_edge("B", "B1")
    g = m.build_graph(0, [_uav("A", 1000, 0), _uav("B", 3500, 0)], [STATION])
    assert not g.has_edge("A", "B")


def test_link_range_is_weaker_radio() -> None:
    m = CommModel(CommConfig())
    g = m.build_graph(0, [_uav("A", 0, 0, 5000), _uav("B", 3000, 0, 2000)], [])
    assert not g.has_edge("A", "B")


def test_packet_loss_rises_with_distance() -> None:
    m = CommModel(CommConfig(packet_loss_base=0.02))
    losses = [m.packet_loss(d, 2000) for d in (10, 500, 1000, 1500, 2000)]
    assert losses == sorted(losses)
    assert losses[0] == pytest.approx(0.02, abs=1e-3)
    assert losses[-1] == pytest.approx(0.51)
    assert CommModel(CommConfig(model="unit_disk")).packet_loss(1999, 2000) == 0.02


def test_blackout_cuts_infrastructure_but_not_mesh() -> None:
    m = CommModel(CommConfig())
    m.add_blackout(Blackout(box(500, -100, 3000, 100), t_start=10, t_end=20))
    uavs = [_uav("A", 1000, 0), _uav("B", 2000, 0)]
    before = m.build_graph(5, uavs, [STATION])
    during = m.build_graph(15, uavs, [STATION])
    after = m.build_graph(25, uavs, [STATION])
    assert before.has_edge("A", "B1") and not during.has_edge("A", "B1")
    assert during.has_edge("A", "B")
    assert after.has_edge("A", "B1")


def test_failed_uav_not_in_graph() -> None:
    u = _uav("A", 10, 0)
    u.mode = "FAILED"
    assert "A" not in CommModel(CommConfig()).build_graph(0, [u], [STATION])


def test_detection_probability_shape() -> None:
    s = SensorModel()
    base = s.detection_probability(30, 0, True, 0.8)
    assert s.detection_probability(90, 0, True, 0.8) < base
    assert s.detection_probability(30, 10, True, 0.8) < base
    assert s.detection_probability(30, 0, False, 0.8) < base
    assert s.detection_probability(30, 0, True, 0.0) == 0.0
    assert base == pytest.approx(0.8 * 0.9)


def test_scan_spawns_critical_confirm() -> None:
    s = SensorModel()
    zone = CollapsedZone("CZ", box(0, 0, 100, 100), survivor_prior=1.0)
    rng = make_rng(1, "sensors")
    assert s.scan(_uav("A", 500, 500), zone, 0, rng) is None  # outside the zone
    tasks = [s.scan(_uav("A", 50, 50), zone, 100, rng) for _ in range(20)]
    hits = [t for t in tasks if t is not None]
    assert len(hits) > 5
    t = hits[0]
    assert t.type == TaskType.CONFIRM and t.priority == 5 and t.release_time == 100
    assert len({h.id for h in hits}) == len(hits)
    assert math.isfinite(t.soft_deadline)
    assert np.isclose(t.location.x, 50)
