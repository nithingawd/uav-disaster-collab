"""Energy models, battery, feasibility and charging stations (PRD 9.3).

Importing the package registers the built-in energy models.
"""

from uavsim.energy.fixed_wing import FixedWingVTOLModel
from uavsim.energy.models import FleetEnergyModel, register_energy_model
from uavsim.energy.rotary import RotaryWingModel


def _zeng2019_fleet() -> FleetEnergyModel:
    rotary = RotaryWingModel()
    return FleetEnergyModel(rotary, FixedWingVTOLModel(rotary), name="rotary_zeng2019")


# Multirotor classes use Zeng et al. (2019); fixed-wing classes use the VTOL model, whose
# lift rotors use the same Zeng model (ADR 0006).
register_energy_model("rotary_zeng2019", _zeng2019_fleet)
