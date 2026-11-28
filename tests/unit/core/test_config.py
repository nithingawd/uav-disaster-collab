from pathlib import Path
from typing import Any

import pytest

from uavsim.core.config import (
    Config,
    check_fleet_classes,
    fleet_uav_ids,
    load_config,
    load_uav_specs,
    parse_config,
)
from uavsim.core.errors import ConfigError
from uavsim.core.types import Capability

REPO_ROOT = Path(__file__).resolve().parents[3]


def _err(data: dict[str, Any]) -> str:
    with pytest.raises(ConfigError) as exc:
        parse_config(data, "test.yaml")
    return str(exc.value)


def test_default_config_loads(default_cfg: Config) -> None:
    assert default_cfg.sim.seed == 42
    assert default_cfg.world.size_m == (10000, 10000)
    assert [f.cls for f in default_cfg.fleet] == ["SCOUT", "HEAVY", "VTOL", "RELAY"]
    assert {s.id for s in default_cfg.stations} == {"B1", "B2", "S1", "M1"}
    assert default_cfg.uav_specs_file == REPO_ROOT / "configs" / "uav_specs.yaml"
    assert default_cfg.scenario.is_file()


def test_unknown_key_rejected(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["routing"]["planer"] = "astar_3d"
    msg = _err(raw_cfg)
    assert "routing.planer" in msg and "unknown key" in msg and "test.yaml" in msg


def test_missing_required_key(raw_cfg: dict[str, Any]) -> None:
    del raw_cfg["fleet"]
    assert "fleet: required key is missing" in _err(raw_cfg)


def test_negative_seed(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["sim"]["seed"] = -1
    assert "sim.seed" in _err(raw_cfg)


def test_dt_longer_than_duration(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["sim"]["dt_s"] = 10000
    assert "dt_s (10000.0) must not exceed duration_s" in _err(raw_cfg)


def test_altitude_bands_must_increase(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["world"]["altitude_bands_m"] = [30, 30, 90]
    assert "strictly increasing" in _err(raw_cfg)


def test_street_wider_than_block(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["world"]["city_generator"]["street_width_m"] = 250
    assert "street_width_m" in _err(raw_cfg)


def test_grid_larger_than_world(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["world"]["grid_res_m"] = 20000
    assert "grid_res_m" in _err(raw_cfg)


def test_fleet_base_must_be_station(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["fleet"][0]["base"] = "B9"
    msg = _err(raw_cfg)
    assert "base 'B9' is not a station id" in msg and "B1" in msg


def test_fleet_count_positive(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["fleet"][0]["count"] = 0
    assert "fleet.0.count" in _err(raw_cfg)


def test_duplicate_station_ids(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["stations"][1]["id"] = "B1"
    assert "duplicate station ids: ['B1']" in _err(raw_cfg)


def test_station_outside_world(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["stations"][0]["pos"] = [12000, 0, 0]
    assert "outside the world" in _err(raw_cfg)


def test_batteries_need_swap_time(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["stations"][1]["batteries"] = 3
    assert "'swap_time_s' is null" in _err(raw_cfg)


def test_station_slots_positive(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["stations"][0]["slots"] = 0
    assert "stations.0.slots" in _err(raw_cfg)


def test_usable_fraction_range(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["energy"]["usable_fraction"] = 1.5
    assert "energy.usable_fraction" in _err(raw_cfg)


def test_reserve_policy_literal(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["energy"]["reserve_policy"] = "magic"
    msg = _err(raw_cfg)
    assert "energy.reserve_policy" in msg and "'static'" in msg


def test_coordination_mode_literal(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["coordination"]["mode"] = "anarchy"
    assert "coordination.mode" in _err(raw_cfg)


def test_priority_weight_base_above_one(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["allocation"]["priority_weight_base"] = 1.0
    assert "allocation.priority_weight_base" in _err(raw_cfg)


def test_multiple_problems_all_reported(raw_cfg: dict[str, Any]) -> None:
    raw_cfg["sim"]["seed"] = -1
    raw_cfg["energy"]["usable_fraction"] = 0
    msg = _err(raw_cfg)
    assert "2 problem(s)" in msg


def test_top_level_must_be_mapping() -> None:
    with pytest.raises(ConfigError, match="top level must be a mapping"):
        parse_config([1, 2], "x.yaml")


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="file not found"):
        load_config(tmp_path / "nope.yaml")


def test_invalid_yaml(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text("sim: [unclosed\n")
    with pytest.raises(ConfigError, match="invalid YAML"):
        load_config(p)


def test_config_is_frozen(default_cfg: Config) -> None:
    with pytest.raises(Exception):  # noqa: B017 - pydantic raises ValidationError
        default_cfg.sim.seed = 1  # type: ignore[misc]


def test_uav_specs_load() -> None:
    specs = load_uav_specs(REPO_ROOT / "configs" / "uav_specs.yaml")
    assert set(specs) == {"SCOUT", "HEAVY", "VTOL", "RELAY"}
    assert specs["SCOUT"].battery_wh == 250
    assert specs["RELAY"].capabilities == {Capability.COMM_RELAY, Capability.CAMERA_RGB}
    assert specs["VTOL"].is_fixed_wing


def test_uav_spec_cruise_above_max(tmp_path: Path) -> None:
    p = tmp_path / "specs.yaml"
    p.write_text(
        "classes:\n  X: {mass_empty_kg: 1, max_payload_kg: 0, battery_wh: 10, cruise_speed: 30,"
        " max_speed: 20, climb_rate: 1, rotor_disc_area_m2: 1, n_rotors: 4,"
        " is_fixed_wing: false, capabilities: [camera_rgb], comm_range_m: 1,"
        " sensor_footprint_m: 1}\n"
    )
    with pytest.raises(ConfigError, match="cruise_speed"):
        load_uav_specs(p)


def test_uav_spec_unknown_capability(tmp_path: Path) -> None:
    p = tmp_path / "specs.yaml"
    p.write_text(
        "classes:\n  X: {mass_empty_kg: 1, max_payload_kg: 0, battery_wh: 10, cruise_speed: 10,"
        " max_speed: 20, climb_rate: 1, rotor_disc_area_m2: 1, n_rotors: 4,"
        " is_fixed_wing: false, capabilities: [laser], comm_range_m: 1, sensor_footprint_m: 1}\n"
    )
    with pytest.raises(ConfigError, match="capabilities"):
        load_uav_specs(p)


def test_fleet_class_missing_from_specs(default_cfg: Config) -> None:
    specs = load_uav_specs(default_cfg.uav_specs_file)
    del specs["VTOL"]
    with pytest.raises(ConfigError, match=r"\['VTOL'\]"):
        check_fleet_classes(default_cfg, specs)


def test_fleet_uav_ids(default_cfg: Config) -> None:
    ids = fleet_uav_ids(default_cfg)
    assert len(ids) == 13
    assert ids[2] == ("SCOUT-03", "SCOUT", "B1")
    assert ids[-1] == ("RELAY-02", "RELAY", "B2")
