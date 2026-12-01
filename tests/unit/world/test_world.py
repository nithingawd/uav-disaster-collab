"""Phase 1 acceptance: determinism, hazards over time, comm graph dynamics, event handling."""

from collections.abc import Callable

import pytest

from uavsim.core.config import Config
from uavsim.core.errors import EventError
from uavsim.core.types import Event, EventType, Vec3
from uavsim.world.world import World


def _world(cfg_with: Callable[..., Config], seed: int = 42, t: float = 0.0) -> World:
    w = World.from_config(cfg_with(seed))
    w.run_until(t, w.make_event_engine())
    return w


def test_same_seed_byte_identical_snapshot(cfg_with: Callable[..., Config]) -> None:
    a = _world(cfg_with, 42, 3000).snapshot()
    b = _world(cfg_with, 42, 3000).snapshot()
    assert a.to_bytes() == b.to_bytes()
    assert a.hash() == b.hash()


def test_different_seed_different_snapshot(cfg_with: Callable[..., Config]) -> None:
    assert _world(cfg_with, 1).snapshot().hash() != _world(cfg_with, 2).snapshot().hash()


def test_snapshot_hash_changes_over_time(cfg_with: Callable[..., Config]) -> None:
    w = _world(cfg_with)
    h0 = w.snapshot().hash()
    w.step()
    assert w.snapshot().hash() != h0


def test_initial_world_matches_config(cfg_with: Callable[..., Config]) -> None:
    w = _world(cfg_with)
    assert len(w.uavs) == 13
    assert w.uavs["SCOUT-01"].pos == w.stations["B1"].pos
    assert w.uavs["VTOL-01"].pos == w.stations["B2"].pos
    assert all(u.soc_wh == u.spec.battery_wh and u.mode == "IDLE" for u in w.uavs.values())
    assert len(w.visible_tasks()) == 30  # deliveries release at T+20 min
    assert {"FIRE-01"} == set(w.hazards.fires)


def test_hazards_change_over_time(cfg_with: Callable[..., Config]) -> None:
    w = _world(cfg_with)
    eng = w.make_event_engine()
    r0 = w.hazards.fires["FIRE-01"].radius_m
    c0 = (w.hazards.fires["FIRE-01"].cx, w.hazards.fires["FIRE-01"].cy)
    w.run_until(599, eng)
    assert "FIRE-02" not in w.hazards.fires
    w.run_until(600, eng)
    assert "FIRE-02" in w.hazards.fires  # T+10 min ignition
    w.run_until(1200, eng)
    f1 = w.hazards.fires["FIRE-01"]
    assert f1.radius_m == pytest.approx(r0 + 0.2 * 1200)  # growth_mps from the scenario
    assert (f1.cx, f1.cy) != c0  # drifted with the wind
    assert w.hazards.fires["FIRE-02"].radius_m == pytest.approx(300 + 0.5 * 600)
    assert not w.hazards.nfzs["NFZ-CORR"].active(1199)
    assert w.hazards.nfzs["NFZ-CORR"].active(w.t)  # time-windowed NFZ
    a_before = w.hazards.floods["FLOOD-01"].footprint_at(w.t).area
    w.run_until(3000, eng)
    assert w.hazards.floods["FLOOD-01"].footprint_at(w.t).area > a_before  # T+40 expansion


def test_comm_graph_changes_with_distance(cfg_with: Callable[..., Config]) -> None:
    w = _world(cfg_with)
    assert w.comm_graph.has_edge("SCOUT-01", "SCOUT-02")
    assert w.comm_graph.has_edge("SCOUT-01", "B1")
    w.uavs["SCOUT-01"].pos = Vec3(5000, 9500, 60)  # >2 km from every UAV, >5 km from B1
    w.step()
    assert not w.comm_graph.has_edge("SCOUT-01", "SCOUT-02")
    assert not w.comm_graph.has_edge("SCOUT-01", "B1")


def test_comm_graph_changes_with_blackout(cfg_with: Callable[..., Config]) -> None:
    w = _world(cfg_with)
    eng = w.make_event_engine()
    # Park two relays inside the NE quadrant, in range of S1 (5000, 6000) and of each other.
    w.uavs["RELAY-01"].pos = Vec3(7000, 7000, 90)
    w.uavs["RELAY-02"].pos = Vec3(7500, 7000, 90)
    w.run_until(2699, eng)
    assert w.comm_graph.has_edge("RELAY-01", "S1")
    w.run_until(2700, eng)  # T+45 blackout
    assert not w.comm_graph.has_edge("RELAY-01", "S1")
    assert w.comm_graph.has_edge("RELAY-01", "RELAY-02")
    w.run_until(3600, eng)  # 15 min later
    assert w.comm_graph.has_edge("RELAY-01", "S1")


def test_scripted_events_applied(cfg_with: Callable[..., Config]) -> None:
    w = _world(cfg_with)
    eng = w.make_event_engine()
    w.run_until(900, eng)
    assert {"CONF-01", "CONF-02", "CONF-03"} <= set(w.visible_tasks())
    w.run_until(1200, eng)
    assert {"DEL-01", "DEL-04"} <= set(w.visible_tasks())
    w.run_until(1800, eng)
    assert not w.stations["S1"].online
    w.run_until(2100, eng)
    assert w.uavs["SCOUT-03"].mode == "FAILED"
    assert "SCOUT-03" not in w.comm_graph
    w.run_until(2400, eng)
    assert w.stations["M1"].pos == Vec3(3500, 7000, 0)
    w.run_until(3000, eng)
    assert w.stations["S1"].online  # back after 20 min


def _ev(t: EventType, **payload: object) -> Event:
    return Event(t=0, type=t, payload=dict(payload))


def test_every_event_type_is_handled(cfg_with: Callable[..., Config]) -> None:
    w = _world(cfg_with)
    w.apply(
        _ev(
            EventType.TASK_ARRIVAL,
            task={"id": "X1", "type": "ASSESS", "priority": 1, "pos": [1, 1]},
        )
    )
    w.apply(_ev(EventType.PRIORITY_CHANGE, task="X1", priority=4))
    assert w.tasks["X1"].priority == 4
    w.apply(_ev(EventType.TASK_CANCEL, task="X1"))
    assert "X1" not in w.visible_tasks()
    w.apply(
        _ev(EventType.HAZARD_ADD, kind="nfz", polygon=[[0, 0], [10, 0], [10, 10]], duration_s=5)
    )
    w.apply(_ev(EventType.HAZARD_ADD, kind="flood", polygon=[[0, 0], [10, 0], [10, 10]]))
    w.apply(_ev(EventType.HAZARD_ADD, kind="fire", center=[1, 1], radius=5))
    assert {"NFZ-01", "FLOOD-01", "FIRE-01"} <= (
        w.hazards.nfzs.keys() | w.hazards.floods.keys() | w.hazards.fires.keys()
    )
    assert "FIRE-02" in w.hazards.fires  # auto-id skips the existing FIRE-01
    w.apply(_ev(EventType.HAZARD_UPDATE, id="FIRE-02", radius=50))
    assert w.hazards.fires["FIRE-02"].radius_m == 50
    w.apply(_ev(EventType.HAZARD_REMOVE, id="FIRE-02"))
    w.apply(_ev(EventType.UAV_FAILURE, uav="HEAVY-01"))
    w.apply(_ev(EventType.STATION_OFFLINE, station="B2"))
    w.apply(_ev(EventType.STATION_ONLINE, station="B2"))
    w.apply(_ev(EventType.STATION_MOVE, station="M1", to=[100, 100]))
    w.apply(_ev(EventType.COMM_BLACKOUT, polygon=[[0, 0], [10, 0], [10, 10]]))
    w.apply(_ev(EventType.WIND_CHANGE, mean_mps=[0, 5], turbulence_sigma=0.5))
    assert w.wind.sigma == 0.5
    assert w.stations["B2"].online and w.stations["M1"].pos == Vec3(100, 100, 0)
    assert w.uavs["HEAVY-01"].mode == "FAILED"


@pytest.mark.parametrize(
    ("etype", "payload", "match"),
    [
        (EventType.UAV_FAILURE, {"uav": "GHOST"}, "unknown UAV"),
        (EventType.STATION_OFFLINE, {"station": "Z"}, "unknown station"),
        (EventType.TASK_CANCEL, {"task": "nope"}, "unknown task"),
        (EventType.HAZARD_REMOVE, {"id": "nope"}, "unknown hazard"),
        (EventType.STATION_MOVE, {"station": "M1"}, "to"),
    ],
)
def test_bad_events_raise(
    cfg_with: Callable[..., Config], etype: EventType, payload: dict[str, object], match: str
) -> None:
    w = _world(cfg_with)
    with pytest.raises(EventError, match=match):
        w.apply(Event(t=0, type=etype, payload=payload))


def test_snapshot_is_isolated(cfg_with: Callable[..., Config]) -> None:
    w = _world(cfg_with)
    s = w.snapshot()
    s.uavs["SCOUT-01"].soc_wh = 0
    with pytest.raises(TypeError):
        s.uavs["NEW"] = s.uavs["SCOUT-01"]  # type: ignore[index]
    with pytest.raises(ValueError):
        s.wind_grid[0, 0, 0, 0] = 99
    with pytest.raises(Exception):  # noqa: B017 - networkx raises NetworkXError
        s.comm_graph.add_edge("a", "b")
    assert w.uavs["SCOUT-01"].soc_wh == w.uavs["SCOUT-01"].spec.battery_wh


def test_snapshot_hides_future_tasks(cfg_with: Callable[..., Config]) -> None:
    s = _world(cfg_with).snapshot()
    assert "DEL-01" not in s.tasks


def test_blackouts_disabled_ignores_event(cfg_with: Callable[..., Config]) -> None:
    cfg = cfg_with(42)
    off = cfg.model_copy(
        update={
            "world": cfg.world.model_copy(
                update={"comm": cfg.world.comm.model_copy(update={"blackouts": False})}
            )
        }
    )
    payload = {"polygon": [[0, 0], [10000, 0], [10000, 10000], [0, 10000]], "duration_s": 600}
    for c, expect_edge in ((cfg, False), (off, True)):
        w = World.from_config(c)
        w.apply(Event(0.0, EventType.COMM_BLACKOUT, payload))
        assert w.comm_graph.has_edge("SCOUT-01", "B1") is expect_edge


def test_delivery_pickup_follows_a_moved_station(cfg_with: Callable[..., Config]) -> None:
    """A delivery picked up at the truck follows it when it relocates (ADR 0019)."""
    w = _world(cfg_with)
    w.apply(
        _ev(
            EventType.TASK_ARRIVAL,
            task={
                "id": "DEL-M",
                "type": "DELIVERY",
                "priority": 5,
                "pickup": "M1",
                "drop": [5000, 5000],
                "payload_kg": 1.0,
            },
        )
    )
    w.apply(_ev(EventType.STATION_MOVE, station="M1", to=[3500, 7000]))
    task = w.tasks["DEL-M"]
    assert task.pickup_station == "M1"
    assert task.pickup_location == Vec3(3500, 7000, 0)
