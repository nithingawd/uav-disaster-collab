from uavsim.core.config import Config
from uavsim.core.rng import RNGFactory
from uavsim.core.types import Event, EventType
from uavsim.scenario.events import EventEngine
from uavsim.scenario.loader import parse_scenario

UAVS = ["A-01", "A-02", "A-03"]
STATIONS = ["B1"]


def _engine(seed: int, rate: float = 1.0, mtbf: float | None = 1000.0) -> EventEngine:
    sc = parse_scenario(
        {
            "name": "t",
            "generators": {
                "random_tasks": {
                    "rate_per_min": rate,
                    "type_mix": {"ASSESS": 0.4, "DELIVERY": 0.3, "SURVEY": 0.3},
                },
                "uav_failures": {"mtbf_s": mtbf},
            },
            "events": [
                {"t": 50, "type": "STATION_ONLINE", "payload": {"station": "B1"}},
                {"t": 10, "type": "STATION_OFFLINE", "payload": {"station": "B1"}},
            ],
        }
    )
    return EventEngine(sc, 3600, (10000, 10000), UAVS, STATIONS, RNGFactory(seed))


def _sig(e: EventEngine) -> list[tuple[float, str, str]]:
    return [(ev.t, ev.type, repr(sorted(ev.payload.items()))) for ev in e.pending()]


def test_pop_in_time_order() -> None:
    e = _engine(1, rate=0, mtbf=None)
    assert e.peek_time() == 10
    assert e.pop_events(5) == []
    assert [x.type for x in e.pop_events(10)] == [EventType.STATION_OFFLINE]
    assert [x.type for x in e.pop_events(100)] == [EventType.STATION_ONLINE]
    assert len(e) == 0 and e.peek_time() is None


def test_ties_keep_insertion_order() -> None:
    e = _engine(1, rate=0, mtbf=None)
    e.pop_events(100)
    for sid in ("X", "Y", "Z"):
        e.push(Event(t=5, type=EventType.STATION_ONLINE, payload={"station": sid}))
    assert [x.payload["station"] for x in e.pop_events(5)] == ["X", "Y", "Z"]


def test_generators_are_deterministic() -> None:
    assert _sig(_engine(3)) == _sig(_engine(3))
    assert _sig(_engine(3)) != _sig(_engine(4))


def test_poisson_rate_is_plausible() -> None:
    n = sum(
        sum(ev.type == EventType.TASK_ARRIVAL for ev in _engine(s, rate=1.0, mtbf=None).pending())
        for s in range(20)
    )
    assert 60 * 20 * 0.85 < n < 60 * 20 * 1.15  # 60 expected per hour per seed


def test_generated_events_are_within_horizon_and_valid() -> None:
    e = _engine(5, rate=2.0, mtbf=500.0)
    for ev in e.pending():
        assert 0 <= ev.t < 3600
    fails = [ev for ev in e.pending() if ev.type == EventType.UAV_FAILURE]
    assert all(f.payload["uav"] in UAVS for f in fails)


def test_default_scenario_engine(default_cfg: Config) -> None:
    from uavsim.world.world import World

    w = World.from_config(default_cfg)
    e = w.make_event_engine()
    scripted = [
        ev for ev in e.pending() if not ev.payload.get("task", {}).get("id", "").startswith("RND")
    ]
    assert any(ev.type == EventType.COMM_BLACKOUT and ev.t == 2700 for ev in scripted)
