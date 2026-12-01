from pathlib import Path
from typing import Any

import pytest

from uavsim.core.config import Config, fleet_uav_ids
from uavsim.core.errors import ScenarioError
from uavsim.core.types import Capability, EventType, TaskType, Vec3
from uavsim.scenario.loader import (
    TaskSpec,
    check_scenario,
    load_scenario,
    parse_payload,
    parse_scenario,
    task_from_spec,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SCENARIO = REPO_ROOT / "scenarios" / "earthquake_city_default.yaml"


def _uav_ids(cfg: Config) -> frozenset[str]:
    return frozenset(u for u, _, _ in fleet_uav_ids(cfg))


def _minimal(**extra: Any) -> dict[str, Any]:
    return {"name": "t", **extra}


def test_default_scenario_loads_and_matches_prd(default_cfg: Config) -> None:
    sc = load_scenario(SCENARIO)
    check_scenario(sc, default_cfg, _uav_ids(default_cfg))
    initial = [t for t in sc.tasks if t.release == 0]
    assert len(initial) == 30  # PRD 3.5: about 30 initial tasks
    by_type = {tt: sum(t.type == tt for t in initial) for tt in TaskType}
    assert by_type[TaskType.SAR] == 5
    assert by_type[TaskType.RELAY] == 4
    assert by_type[TaskType.SURVEY] == 16
    assert len(sc.zones.collapsed) == 5
    times = [e.t for e in sc.events]
    assert times == sorted(times)
    kinds = {e.type for e in sc.events}
    assert {
        EventType.HAZARD_ADD,
        EventType.TASK_ARRIVAL,
        EventType.STATION_OFFLINE,
        EventType.UAV_FAILURE,
        EventType.STATION_MOVE,
        EventType.COMM_BLACKOUT,
    } <= kinds


def test_survey_without_polygon_rejected() -> None:
    with pytest.raises(ScenarioError, match="SURVEY tasks need 'polygon'"):
        parse_scenario(_minimal(tasks=[{"id": "S", "type": "SURVEY", "priority": 3}]))


def test_delivery_needs_pickup_and_drop() -> None:
    with pytest.raises(ScenarioError, match="need 'pickup' and 'drop'"):
        parse_scenario(
            _minimal(tasks=[{"id": "D", "type": "DELIVERY", "priority": 3, "drop": [1, 1]}])
        )


def test_relay_window_must_be_ordered() -> None:
    with pytest.raises(ScenarioError, match="window end must be after"):
        parse_scenario(
            _minimal(
                tasks=[{"id": "R", "type": "RELAY", "priority": 3, "pos": [1, 1], "window": [9, 1]}]
            )
        )


def test_hard_deadline_before_soft() -> None:
    with pytest.raises(ScenarioError, match="hard_deadline"):
        parse_scenario(
            _minimal(
                tasks=[
                    {
                        "id": "A",
                        "type": "ASSESS",
                        "priority": 2,
                        "pos": [1, 1],
                        "soft_deadline": 100,
                        "hard_deadline": 50,
                    }
                ]
            )
        )


def test_priority_out_of_range() -> None:
    with pytest.raises(ScenarioError, match=r"tasks\.0\.priority"):
        parse_scenario(
            _minimal(tasks=[{"id": "A", "type": "ASSESS", "priority": 9, "pos": [1, 1]}])
        )


def test_duplicate_task_ids() -> None:
    t = {"id": "A", "type": "ASSESS", "priority": 2, "pos": [1, 1]}
    with pytest.raises(ScenarioError, match="duplicate task ids"):
        parse_scenario(_minimal(tasks=[t, t]))


def test_bad_event_payload_reports_time_and_field() -> None:
    with pytest.raises(ScenarioError, match=r"STATION_OFFLINE payload at t=10\.0.*station"):
        parse_scenario(_minimal(events=[{"t": 10, "type": "STATION_OFFLINE", "payload": {}}]))


def test_unknown_event_type() -> None:
    with pytest.raises(ScenarioError, match=r"events\.0\.type"):
        parse_scenario(_minimal(events=[{"t": 0, "type": "METEOR", "payload": {}}]))


def test_hazard_add_kind_discriminates() -> None:
    p = parse_payload(EventType.HAZARD_ADD, {"kind": "fire", "center": [1, 2], "radius": 5})
    assert p.radius == 5
    with pytest.raises(ScenarioError):
        parse_payload(EventType.HAZARD_ADD, {"kind": "fire", "polygon": [[0, 0], [1, 0], [1, 1]]})


def test_type_mix_must_sum_to_one() -> None:
    with pytest.raises(ScenarioError, match="sum to 1"):
        parse_scenario(
            _minimal(generators={"random_tasks": {"rate_per_min": 1, "type_mix": {"ASSESS": 0.5}}})
        )


def test_type_mix_rejects_unsupported_type() -> None:
    with pytest.raises(ScenarioError, match="type_mix supports"):
        parse_scenario(
            _minimal(generators={"random_tasks": {"rate_per_min": 1, "type_mix": {"SAR": 1.0}}})
        )


def test_check_scenario_reports_unknown_refs(default_cfg: Config) -> None:
    sc = parse_scenario(
        _minimal(
            tasks=[{"id": "A", "type": "ASSESS", "priority": 2, "pos": [20000, 1]}],
            events=[
                {"t": 1, "type": "UAV_FAILURE", "payload": {"uav": "GHOST-01"}},
                {"t": 2, "type": "STATION_ONLINE", "payload": {"station": "Z9"}},
                {"t": 3, "type": "HAZARD_REMOVE", "payload": {"id": "FIRE-77"}},
                {"t": 4, "type": "TASK_CANCEL", "payload": {"task": "NOPE"}},
            ],
        )
    )
    with pytest.raises(ScenarioError) as exc:
        check_scenario(sc, default_cfg, _uav_ids(default_cfg))
    msg = str(exc.value)
    for needle in ("outside the world", "GHOST-01", "Z9", "FIRE-77", "NOPE"):
        assert needle in msg


def test_task_from_spec_defaults() -> None:
    sar = TaskSpec.model_validate(
        {
            "id": "S",
            "type": "SAR",
            "priority": 5,
            "polygon": [[0, 0], [400, 0], [400, 320], [0, 320]],
        }
    )
    t = task_from_spec(sar, {})
    assert t.required_caps == {Capability.CAMERA_THERMAL}
    assert t.location == Vec3(200, 160, 60)
    assert t.duration_est == 400 * 320 / (40 * 8) + 60
    assert t.soft_deadline == 1800


def test_task_from_spec_delivery_resolves_station() -> None:
    d = TaskSpec.model_validate(
        {
            "id": "D",
            "type": "DELIVERY",
            "priority": 5,
            "pickup": "B1",
            "drop": [5, 6],
            "payload_kg": 2,
        }
    )
    t = task_from_spec(d, {"B1": Vec3(1, 2, 0)})
    assert t.pickup_location == Vec3(1, 2, 0)
    assert t.pickup_station == "B1"
    assert t.location == Vec3(5, 6, 0)
    with pytest.raises(ScenarioError, match="pickup station 'B1'"):
        task_from_spec(d, {})


def test_relay_duration_and_window() -> None:
    r = TaskSpec.model_validate(
        {"id": "R", "type": "RELAY", "priority": 4, "pos": [1, 2, 90], "window": [300, 2700]}
    )
    t = task_from_spec(r, {})
    assert t.duration_est == 2400
    assert t.time_window == (300, 2700)
    assert t.soft_deadline == 2700


def test_comm_blackout_scenario_loads(default_cfg: Config) -> None:
    from shapely.geometry import Polygon

    sc = load_scenario(REPO_ROOT / "scenarios" / "comm_blackout.yaml")
    check_scenario(sc, default_cfg, _uav_ids(default_cfg))
    outs = [e for e in sc.events if e.type == EventType.COMM_BLACKOUT]
    assert len(outs) == 1
    area = Polygon(outs[0].payload["polygon"]).area
    assert area == pytest.approx(0.5 * 10000 * 10000)
    assert (outs[0].t, outs[0].payload["duration_s"]) == (900, 2700)
    default = load_scenario(SCENARIO)
    assert [t.id for t in sc.tasks] == [t.id for t in default.tasks]
