"""Simplified fixed-wing VTOL power model (PRD 8.5).

Wing-borne cruise at airspeed ``V`` (thrust power, before propulsion losses)::

    P = 1/2 rho V^3 S C_D0 + 2 W^2 / (rho V S pi e AR)

Bus power is ``(P + m g v_climb) / prop_efficiency + avionics + sensor``.

The wing is used only at or above ``WING_SPEED_FACTOR`` times the stall speed
``sqrt(2 W / (rho S C_Lmax))``. Hover, vertical phases and slower flight use the lift
rotors through the rotary-wing model with the class's ``rotor`` parameters. Hover-heavy
tasks are therefore expensive for the VTOL. That comes out of this model, not out of a rule
in the allocator. Transition energy is not modelled (ADR 0006).
"""

import math

from uavsim.core.errors import EnergyModelError
from uavsim.core.types import FixedWingParams, UAVSpec
from uavsim.energy.models import GRAVITY, EnergyModel, require_params, total_mass_kg
from uavsim.energy.rotary import RotaryWingModel

WING_SPEED_FACTOR = 1.3  # wing-borne above 1.3 x stall speed (usual approach-speed margin)


class FixedWingVTOLModel(EnergyModel):
    """Wing cruise plus rotor-borne VTOL phases.

    Args:
        rotary: Model used for rotor-borne flight; a ``RotaryWingModel`` with the same air
            density by default.
    """

    name = "fixed_wing_vtol"

    def __init__(self, rotary: RotaryWingModel | None = None, **kwargs: float) -> None:
        super().__init__(**kwargs)
        self.rotary = rotary or RotaryWingModel(rho=self.rho)

    def stall_speed(self, spec: UAVSpec, payload_kg: float = 0.0) -> float:
        """Stall speed (m/s) at the given payload."""
        fw = _wing(spec)
        weight = total_mass_kg(spec, payload_kg) * GRAVITY
        return math.sqrt(2.0 * weight / (self.rho * fw.wing_area_m2 * fw.cl_max))

    def min_wing_speed(self, spec: UAVSpec, payload_kg: float = 0.0) -> float:
        """Lowest airspeed (m/s) at which the model flies on the wing."""
        return WING_SPEED_FACTOR * self.stall_speed(spec, payload_kg)

    def wing_aero_power(self, spec: UAVSpec, airspeed: float, payload_kg: float = 0.0) -> float:
        """Thrust power (W) for level wing-borne flight; ``airspeed`` must be > 0."""
        if airspeed <= 0:
            raise ValueError(f"wing-borne airspeed must be > 0, got {airspeed}")
        fw = _wing(spec)
        weight = total_mass_kg(spec, payload_kg) * GRAVITY
        rho, s = self.rho, fw.wing_area_m2
        parasite = 0.5 * rho * airspeed**3 * s * fw.cd0
        induced = 2.0 * weight**2 / (rho * airspeed * s * math.pi * fw.oswald_e * fw.aspect_ratio)
        return parasite + induced

    def power(
        self,
        spec: UAVSpec,
        airspeed: float,
        climb_rate: float = 0.0,
        payload_kg: float = 0.0,
        hover: bool = False,
    ) -> float:
        """Bus power (W): lift rotors if ``hover`` or below wing speed, else the wing."""
        if hover or airspeed < self.min_wing_speed(spec, payload_kg):
            return self.rotary.power(spec, airspeed, climb_rate, payload_kg, hover=True)
        ep = require_params(spec)
        fw = _wing(spec)
        aero = self.wing_aero_power(spec, airspeed, payload_kg)
        climb = total_mass_kg(spec, payload_kg) * GRAVITY * max(climb_rate, 0.0)
        return (aero + climb) / fw.prop_efficiency + ep.avionics_w + ep.sensor_power_w


def _wing(spec: UAVSpec) -> FixedWingParams:
    fw = require_params(spec).fixed_wing
    if fw is None:
        raise EnergyModelError(f"UAV class {spec.cls} has no energy_params.fixed_wing")
    return fw
