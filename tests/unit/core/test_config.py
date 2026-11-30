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


_SPEC_BASE = (
    "classes:\n  X: {mass_empty_kg: 5, max_payload_kg: 0, battery_wh: 100, cruise_speed: 10,"
    " max_speed: 20, climb_rate: 1, rotor_disc_area_m2: 1, n_rotors: 4,"
    " is_fixed_wing: %s, capabilities: [camera_rgb], comm_range_m: 1, sensor_footprint_m: 1,"
    " energy_params: {rotor: {profile_drag_coeff: 0.012, solidity: 0.05, tip_speed_mps: 100,"
    " induced_correction: 0.1, fuselage_drag_ratio: 1}, drive_efficiency: 0.7,"
    " avionics_w: 15%s}}\n"
)
_WING = (
    ", fixed_wing: {wing_area_m2: 1, cd0: 0.03, oswald_e: 0.8, aspect_ratio: 9, cl_max: 1.3,"
    " prop_efficiency: 0.6}"
)


def test_uav_specs_carry_energy_params() -> None:
    specs = load_uav_specs(REPO_ROOT / "configs" / "uav_specs.yaml")
    for cls, spec in specs.items():
        assert spec.energy_params is not None, cls
        assert (spec.energy_params.fixed_wing is not None) == spec.is_fixed_wing
    ep = specs["SCOUT"].energy_params
    assert ep is not None and ep.rotor.tip_speed_mps == 110 and ep.sensor_power_w == 20


def test_fixed_wing_class_needs_wing_params(tmp_path: Path) -> None:
    p = tmp_path / "specs.yaml"
    p.write_text(_SPEC_BASE % ("true", ""))
    with pytest.raises(ConfigError, match="fixed_wing must be given"):
        load_uav_specs(p)
    p.write_text(_SPEC_BASE % ("false", _WING))
    with pytest.raises(ConfigError, match="is_fixed_wing is false"):
        load_uav_specs(p)
    p.write_text(_SPEC_BASE % ("true", _WING))
    assert load_uav_specs(p)["X"].energy_params is not None


def test_energy_params_ranges(tmp_path: Path) -> None:
    p = tmp_path / "specs.yaml"
    p.write_text(
        (_SPEC_BASE % ("false", "")).replace("drive_efficiency: 0.7", "drive_efficiency: 1.5")
    )
    with pytest.raises(ConfigError, match="drive_efficiency"):
        load_uav_specs(p)


def test_reserve_margin_default(default_cfg: Config) -> None:
    assert default_cfg.energy.reserve_margin_frac == 0.05


def test_cbba_and_coordination_defaults(default_cfg: Config) -> None:
    cb = default_cfg.allocation.cbba
    assert (cb.max_bundle, cb.max_rounds) == (5, 120)
    assert (cb.round_s, cb.latency_per_hop_s, cb.extra_drop) == (0.1, 0.05, 0.0)
    assert cb.bid_warping and cb.reservation_consensus
    co = default_cfg.coordination
    assert co.mode == "hybrid" and co.decentralized_algorithm == "energy_aware_cbba"
    assert (co.relay_horizon_s, co.relay_sample_s, co.relay_shift_s) == (600, 30, 900)
    assert (co.relay_priority, co.relay_period_s) == (4, 60)
    assert (co.relay_altitude_m, co.relay_dedup_m) == (120, 500)
    assert default_cfg.world.comm.blackouts is True
