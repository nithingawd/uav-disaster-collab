"""Rotary (Zeng 2019) and fixed-wing VTOL power models; Phase 2 acceptance figures."""

import itertools
import math
from dataclasses import replace

import numpy as np
import pytest

from uavsim.core.errors import ConfigError, EnergyModelError
from uavsim.core.types import UAVSpec
from uavsim.energy.fixed_wing import WING_SPEED_FACTOR, FixedWingVTOLModel
from uavsim.energy.models import (
    AIR_DENSITY,
    GRAVITY,
    EnergyModel,
    available_energy_models,
    cruise_endurance_s,
    hover_endurance_s,
    make_energy_model,
    min_power_speed,
    register_energy_model,
)
from uavsim.energy.rotary import RotaryWingModel

MULTIROTORS = ("SCOUT", "HEAVY", "RELAY")


def closed_form_hover_aero(spec: UAVSpec, payload_kg: float = 0.0) -> float:
    """P0 + Pi written out independently of the model code (PRD 8.5)."""
    ep = spec.energy_params
    assert ep is not None
    r, a, rho = ep.rotor, spec.rotor_disc_area_m2, AIR_DENSITY
    w = (spec.mass_empty_kg + payload_kg) * GRAVITY
    p0 = r.profile_drag_coeff / 8 * rho * r.solidity * a * r.tip_speed_mps**3
    ideal_induced = w * math.sqrt(w / (2 * rho * a))  # momentum theory: T * v_i
    return p0 + (1 + r.induced_correction) * ideal_induced


# --------------------------------------------------------------------------------------
# Acceptance: hover power, U-curve, payload, endurance
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("cls", ["SCOUT", "HEAVY", "RELAY", "VTOL"])
@pytest.mark.parametrize("payload_frac", [0.0, 0.5, 1.0])
def test_hover_power_matches_closed_form(
    specs: dict[str, UAVSpec], energy_model: EnergyModel, cls: str, payload_frac: float
) -> None:
    spec = specs[cls]
    ep = spec.energy_params
    assert ep is not None
    payload = payload_frac * spec.max_payload_kg
    expected = closed_form_hover_aero(spec, payload) / ep.drive_efficiency
    expected += ep.avionics_w + ep.sensor_power_w
    got = energy_model.power(spec, 0.0, payload_kg=payload, hover=True)
    assert got == pytest.approx(expected, rel=0.02)


@pytest.mark.parametrize("cls", MULTIROTORS)
def test_rotary_aero_power_at_zero_speed_is_p0_plus_pi(specs: dict[str, UAVSpec], cls: str) -> None:
    model = RotaryWingModel()
    c = model.coefficients(specs[cls])
    assert model.aero_power(specs[cls], 0.0) == pytest.approx(c.hover_w, rel=1e-12)
    assert c.hover_w == pytest.approx(closed_form_hover_aero(specs[cls]), rel=1e-12)


@pytest.mark.parametrize("cls", MULTIROTORS)
def test_min_power_speed_is_plausible(
    specs: dict[str, UAVSpec], energy_model: EnergyModel, cls: str
) -> None:
    v_min, p_min = min_power_speed(energy_model, specs[cls])
    assert 8.0 <= v_min <= 14.0
    assert p_min < energy_model.power(specs[cls], 0.0)


@pytest.mark.parametrize("cls", MULTIROTORS)
def test_power_vs_speed_is_u_shaped(
    specs: dict[str, UAVSpec], energy_model: EnergyModel, cls: str
) -> None:
    spec = specs[cls]
    v_min, _ = min_power_speed(energy_model, spec)
    v = np.linspace(0.0, spec.max_speed, 200)
    p = np.array([energy_model.power(spec, float(x)) for x in v])
    left, right = p[v <= v_min], p[v >= v_min]
    assert np.all(np.diff(left) < 0), "power must fall from hover to the minimum"
    assert np.all(np.diff(right) > 0), "power must rise from the minimum to max speed"


@pytest.mark.parametrize("cls", ["SCOUT", "HEAVY", "RELAY", "VTOL"])
@pytest.mark.parametrize("speed_frac", [0.0, 0.5, 1.0])
def test_power_strictly_increases_with_payload(
    specs: dict[str, UAVSpec], energy_model: EnergyModel, cls: str, speed_frac: float
) -> None:
    spec = specs[cls]
    v = speed_frac * spec.cruise_speed
    loads = np.linspace(0.0, spec.max_payload_kg, 9)
    p = [energy_model.power(spec, v, payload_kg=float(m)) for m in loads]
    assert all(b > a for a, b in itertools.pairwise(p))


def test_endurance_sanity_ranges(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    """PRD Phase 2: SCOUT hover 20-30 min, HEAVY hover 25-35 min, VTOL cruise 60-90 min."""
    scout = hover_endurance_s(energy_model, specs["SCOUT"]) / 60
    heavy = hover_endurance_s(energy_model, specs["HEAVY"]) / 60
    vtol = cruise_endurance_s(energy_model, specs["VTOL"]) / 60
    assert 20 <= scout <= 30, scout
    assert 25 <= heavy <= 35, heavy
    assert 60 <= vtol <= 90, vtol


def test_endurance_decreases_with_payload(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    spec = specs["HEAVY"]
    empty = hover_endurance_s(energy_model, spec)
    full = hover_endurance_s(energy_model, spec, spec.max_payload_kg)
    assert full < 0.75 * empty


# --------------------------------------------------------------------------------------
# Rotary details
# --------------------------------------------------------------------------------------


def test_climb_adds_potential_energy_rate(specs: dict[str, UAVSpec]) -> None:
    model = RotaryWingModel()
    spec = specs["SCOUT"]
    ep = spec.energy_params
    assert ep is not None
    level = model.power(spec, 5.0)
    climbing = model.power(spec, 5.0, climb_rate=3.0)
    assert climbing - level == pytest.approx(
        spec.mass_empty_kg * GRAVITY * 3.0 / ep.drive_efficiency
    )
    assert model.power(spec, 5.0, climb_rate=-3.0) == pytest.approx(level)  # no regen


def test_induced_term_is_stable_at_high_speed(specs: dict[str, UAVSpec]) -> None:
    model = RotaryWingModel()
    spec = specs["SCOUT"]
    c = model.coefficients(spec)
    for v in (5.0, 15.0, 60.0):
        naive_inner = math.sqrt(1 + v**4 / (4 * c.v0_mps**4)) - v**2 / (2 * c.v0_mps**2)
        naive = (
            c.p0_w * (1 + 3 * v**2 / c.tip_speed_mps**2)
            + c.pi_w * math.sqrt(naive_inner)
            + c.parasite_coeff * v**3
        )
        assert model.aero_power(spec, v) == pytest.approx(naive, rel=1e-6)


def test_rotary_rejects_negative_inputs(specs: dict[str, UAVSpec]) -> None:
    model = RotaryWingModel()
    with pytest.raises(ValueError, match="airspeed"):
        model.aero_power(specs["SCOUT"], -1.0)
    with pytest.raises(ValueError, match="payload"):
        model.power(specs["SCOUT"], 0.0, payload_kg=-0.1)


def test_missing_energy_params_raise(specs: dict[str, UAVSpec]) -> None:
    bare = replace(specs["SCOUT"], energy_params=None)
    with pytest.raises(EnergyModelError, match="SCOUT"):
        RotaryWingModel().power(bare, 0.0)


# --------------------------------------------------------------------------------------
# Fixed-wing VTOL
# --------------------------------------------------------------------------------------


def test_vtol_uses_lift_rotors_below_wing_speed(specs: dict[str, UAVSpec]) -> None:
    vtol = specs["VTOL"]
    fw = FixedWingVTOLModel()
    v_wing = fw.min_wing_speed(vtol)
    assert v_wing == pytest.approx(WING_SPEED_FACTOR * fw.stall_speed(vtol))
    for v in (0.0, 5.0, v_wing - 0.1):
        assert fw.power(vtol, v) == pytest.approx(fw.rotary.power(vtol, v))
    # hover=True forces rotor-borne flight even at cruise speed
    assert fw.power(vtol, 22.0, hover=True) == pytest.approx(fw.rotary.power(vtol, 22.0))


def test_vtol_wing_power_matches_formula(specs: dict[str, UAVSpec]) -> None:
    vtol = specs["VTOL"]
    ep = vtol.energy_params
    assert ep is not None and ep.fixed_wing is not None
    w = ep.fixed_wing
    v, rho, weight = 22.0, AIR_DENSITY, vtol.mass_empty_kg * GRAVITY
    thrust_power = 0.5 * rho * v**3 * w.wing_area_m2 * w.cd0 + 2 * weight**2 / (
        rho * v * w.wing_area_m2 * math.pi * w.oswald_e * w.aspect_ratio
    )
    expected = thrust_power / w.prop_efficiency + ep.avionics_w + ep.sensor_power_w
    assert FixedWingVTOLModel().power(vtol, v) == pytest.approx(expected, rel=1e-12)
    stall = math.sqrt(2 * weight / (rho * w.wing_area_m2 * w.cl_max))
    assert FixedWingVTOLModel().stall_speed(vtol) == pytest.approx(stall)


def test_vtol_hover_is_costly(specs: dict[str, UAVSpec], energy_model: EnergyModel) -> None:
    vtol = specs["VTOL"]
    hover = energy_model.power(vtol, 0.0, hover=True)
    cruise = energy_model.power(vtol, vtol.cruise_speed)
    assert hover > 3 * cruise
    # and the VTOL hovers worse than every multirotor in the fleet
    for cls in MULTIROTORS:
        assert hover_endurance_s(energy_model, vtol) < hover_endurance_s(energy_model, specs[cls])


def test_vtol_wing_requires_params(specs: dict[str, UAVSpec]) -> None:
    ep = specs["VTOL"].energy_params
    assert ep is not None
    no_wing = replace(specs["VTOL"], energy_params=replace(ep, fixed_wing=None))
    with pytest.raises(EnergyModelError, match="fixed_wing"):
        FixedWingVTOLModel().stall_speed(no_wing)
    with pytest.raises(ValueError, match="airspeed"):
        FixedWingVTOLModel().wing_aero_power(specs["VTOL"], 0.0)


def test_fleet_model_dispatches_by_class(
    specs: dict[str, UAVSpec], energy_model: EnergyModel
) -> None:
    assert energy_model.power(specs["SCOUT"], 10.0) == pytest.approx(
        RotaryWingModel().power(specs["SCOUT"], 10.0)
    )
    assert energy_model.power(specs["VTOL"], 22.0) == pytest.approx(
        FixedWingVTOLModel().power(specs["VTOL"], 22.0)
    )


# --------------------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------------------


def test_registry() -> None:
    assert "rotary_zeng2019" in available_energy_models()
    assert make_energy_model("rotary_zeng2019").name == "rotary_zeng2019"
    with pytest.raises(ConfigError, match="unknown model 'nope'"):
        make_energy_model("nope")
    with pytest.raises(ValueError, match="already registered"):
        register_energy_model("rotary_zeng2019", RotaryWingModel)


def test_model_rejects_bad_numerics() -> None:
    with pytest.raises(ValueError):
        RotaryWingModel(rho=0.0)
