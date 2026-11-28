"""Rotary-wing propulsion power model of Zeng, Xu & Zhang (2019) (PRD 8.5).

Aerodynamic power at airspeed ``V``::

    P(V) = P0 (1 + 3V^2 / U_tip^2)
         + Pi (sqrt(1 + V^4 / (4 v0^4)) - V^2 / (2 v0^2))^(1/2)
         + 1/2 d0 rho s A V^3

with ``P0 = delta/8 rho s A U_tip^3``, ``Pi = (1 + k) W^(3/2) / sqrt(2 rho A)`` and
``v0 = sqrt(W / (2 rho A))``. ``W`` is the total weight, so payload scales ``Pi`` as
``(m / m_ref)^(3/2)`` and ``v0`` is recomputed (PRD 8.5). ``A`` is the combined disc area of
all rotors, treated as one equivalent rotor.

Bus power: ``P / drive_efficiency + m g v_climb / drive_efficiency + avionics + sensor``.
"""

import math
from dataclasses import dataclass

from uavsim.core.types import UAVSpec
from uavsim.energy.models import GRAVITY, EnergyModel, require_params, total_mass_kg


@dataclass(frozen=True)
class RotorCoefficients:
    """Derived Zeng-model coefficients for one class at one take-off mass."""

    p0_w: float  # blade profile power in hover
    pi_w: float  # induced power in hover
    v0_mps: float  # mean induced velocity in hover
    tip_speed_mps: float
    parasite_coeff: float  # 1/2 d0 rho s A, so parasite power = coeff * V^3

    @property
    def hover_w(self) -> float:
        """Closed-form aerodynamic hover power ``P0 + Pi``."""
        return self.p0_w + self.pi_w


class RotaryWingModel(EnergyModel):
    """Zeng et al. (2019) multirotor model; registered as ``rotary_zeng2019``."""

    name = "rotary_zeng2019"

    def coefficients(self, spec: UAVSpec, payload_kg: float = 0.0) -> RotorCoefficients:
        """Model coefficients for ``spec`` carrying ``payload_kg``."""
        r = require_params(spec).rotor
        rho, area = self.rho, spec.rotor_disc_area_m2
        weight = total_mass_kg(spec, payload_kg) * GRAVITY
        return RotorCoefficients(
            p0_w=r.profile_drag_coeff / 8.0 * rho * r.solidity * area * r.tip_speed_mps**3,
            pi_w=(1.0 + r.induced_correction) * weight**1.5 / math.sqrt(2.0 * rho * area),
            v0_mps=math.sqrt(weight / (2.0 * rho * area)),
            tip_speed_mps=r.tip_speed_mps,
            parasite_coeff=0.5 * r.fuselage_drag_ratio * rho * r.solidity * area,
        )

    def aero_power(self, spec: UAVSpec, airspeed: float, payload_kg: float = 0.0) -> float:
        """Aerodynamic power ``P(V)`` (W), before drive losses."""
        if airspeed < 0:
            raise ValueError(f"airspeed must be >= 0, got {airspeed}")
        c = self.coefficients(spec, payload_kg)
        v2 = airspeed * airspeed
        v0_2 = c.v0_mps * c.v0_mps
        blade = c.p0_w * (1.0 + 3.0 * v2 / c.tip_speed_mps**2)
        # sqrt(1 + x^2) - x with x = V^2 / (2 v0^2); written as 1 / (sqrt(1 + x^2) + x) to
        # avoid cancellation at high speed.
        x = v2 / (2.0 * v0_2)
        induced = c.pi_w * math.sqrt(1.0 / (math.sqrt(1.0 + x * x) + x))
        parasite = c.parasite_coeff * airspeed**3
        return blade + induced + parasite

    def power(
        self,
        spec: UAVSpec,
        airspeed: float,
        climb_rate: float = 0.0,
        payload_kg: float = 0.0,
        hover: bool = False,
    ) -> float:
        """Bus power (W). ``hover`` is ignored: a multirotor is always rotor-borne."""
        ep = require_params(spec)
        aero = self.aero_power(spec, airspeed, payload_kg)
        climb = total_mass_kg(spec, payload_kg) * GRAVITY * max(climb_rate, 0.0)
        return (aero + climb) / ep.drive_efficiency + ep.avionics_w + ep.sensor_power_w
