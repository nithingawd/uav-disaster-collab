"""Battery model (PRD 8.5, 9.3).

State of charge (``soc_wh``) is the energy stored in the pack, from 0 to ``capacity_wh``.
Only the top ``usable_fraction`` is usable: the pack counts as empty at ``floor_wh``.
Reserves (``energy.manager``) sit on top of that floor.

Charging is a CC-CV approximation: linear at the station's power up to ``cc_cv_knee`` of
capacity, then at half that power up to full. A swap resets the pack to full.
"""

import math
from dataclasses import dataclass

from uavsim.core.types import UAVSpec

# Lowest discharge efficiency the Peukert-like term may produce. It is reached only when the
# draw is far above the pack's rated power, which the specs never ask for.
_MIN_DISCHARGE_EFFICIENCY = 0.5
_SECONDS_PER_HOUR = 3600.0


@dataclass(frozen=True)
class BatteryModel:
    """Stateless battery parameters and conversions.

    Args:
        capacity_wh: Nameplate capacity.
        usable_fraction: Share of capacity that may be used (``energy.usable_fraction``).
        peukert_k: Discharge loss factor ``k`` in ``eta(P) = 1 - k * P / max_power_w``.
        max_power_w: Rated maximum discharge power.
        cc_cv_knee: SoC fraction at which charging drops to half rate.
    """

    capacity_wh: float
    usable_fraction: float = 0.9
    peukert_k: float = 0.0
    max_power_w: float = math.inf
    cc_cv_knee: float = 0.8

    def __post_init__(self) -> None:
        if self.capacity_wh <= 0:
            raise ValueError(f"capacity_wh must be > 0, got {self.capacity_wh}")
        if not 0 < self.usable_fraction <= 1:
            raise ValueError(f"usable_fraction must be in (0, 1], got {self.usable_fraction}")
        if not 0 < self.cc_cv_knee <= 1:
            raise ValueError(f"cc_cv_knee must be in (0, 1], got {self.cc_cv_knee}")

    @classmethod
    def from_spec(cls, spec: UAVSpec, usable_fraction: float = 0.9) -> "BatteryModel":
        """Battery of a UAV class; a spec without ``energy_params`` gets a lossless pack."""
        ep = spec.energy_params
        if ep is None:
            return cls(spec.battery_wh, usable_fraction)
        return cls(
            capacity_wh=spec.battery_wh,
            usable_fraction=usable_fraction,
            peukert_k=ep.peukert_k,
            max_power_w=ep.max_c_rate * spec.battery_wh,
        )

    @property
    def floor_wh(self) -> float:
        """SoC at which the usable energy is exhausted."""
        return self.capacity_wh * (1.0 - self.usable_fraction)

    @property
    def usable_wh(self) -> float:
        """Usable energy of a full pack."""
        return self.capacity_wh * self.usable_fraction

    def efficiency(self, power_w: float) -> float:
        """Discharge efficiency at bus power ``power_w``: ``1 - k * P / P_max``."""
        if self.peukert_k == 0.0 or power_w <= 0.0:
            return 1.0
        return max(_MIN_DISCHARGE_EFFICIENCY, 1.0 - self.peukert_k * power_w / self.max_power_w)

    def draw_wh(self, power_w: float, duration_s: float) -> float:
        """Energy taken from the cells to supply ``power_w`` for ``duration_s``."""
        return power_w / self.efficiency(power_w) * duration_s / _SECONDS_PER_HOUR

    def charge_time_s(self, soc_from_wh: float, soc_to_wh: float, power_w: float) -> float:
        """Time to charge from ``soc_from_wh`` to ``soc_to_wh`` at station power ``power_w``."""
        if power_w <= 0:
            raise ValueError(f"charge power must be > 0, got {power_w}")
        lo = min(max(soc_from_wh, 0.0), self.capacity_wh)
        hi = min(max(soc_to_wh, 0.0), self.capacity_wh)
        if hi <= lo:
            return 0.0
        knee = self.cc_cv_knee * self.capacity_wh
        cc = max(0.0, min(hi, knee) - lo)
        cv = max(0.0, hi - max(lo, knee))
        return (cc / power_w + cv / (power_w / 2.0)) * _SECONDS_PER_HOUR

    def soc_after_charge(self, soc_wh: float, duration_s: float, power_w: float) -> float:
        """SoC after charging for ``duration_s`` at station power ``power_w`` (inverse of
        ``charge_time_s``)."""
        if power_w <= 0:
            raise ValueError(f"charge power must be > 0, got {power_w}")
        soc = min(max(soc_wh, 0.0), self.capacity_wh)
        knee = self.cc_cv_knee * self.capacity_wh
        hours = max(duration_s, 0.0) / _SECONDS_PER_HOUR
        if soc < knee:
            to_knee_h = (knee - soc) / power_w
            if hours <= to_knee_h:
                return soc + power_w * hours
            soc, hours = knee, hours - to_knee_h
        return min(self.capacity_wh, soc + power_w / 2.0 * hours)


@dataclass
class BatteryState:
    """Mutable pack state for execution (agents, Phase 4), with a cycle counter.

    ``discharged_wh`` accumulates all energy drawn. ``cycles`` is equivalent full cycles,
    ``discharged_wh / capacity_wh``. A swap replaces the pack but keeps the counters (they
    describe the airframe's usage).
    """

    model: BatteryModel
    soc_wh: float
    discharged_wh: float = 0.0
    swaps: int = 0

    def __post_init__(self) -> None:
        if not 0.0 <= self.soc_wh <= self.model.capacity_wh:
            raise ValueError(f"soc_wh {self.soc_wh} outside [0, {self.model.capacity_wh}]")

    @property
    def cycles(self) -> float:
        """Equivalent full cycles."""
        return self.discharged_wh / self.model.capacity_wh

    @property
    def depleted(self) -> bool:
        """True once the usable energy is exhausted."""
        return self.soc_wh <= self.model.floor_wh

    def discharge(self, energy_wh: float) -> float:
        """Remove ``energy_wh`` (cell-side) and return the new SoC (clamped at 0)."""
        if energy_wh < 0:
            raise ValueError(f"discharge energy must be >= 0, got {energy_wh}")
        taken = min(energy_wh, self.soc_wh)
        self.soc_wh -= taken
        self.discharged_wh += taken
        return self.soc_wh

    def charge(self, duration_s: float, power_w: float) -> float:
        """Charge with CC-CV for ``duration_s``; return the energy added."""
        before = self.soc_wh
        self.soc_wh = self.model.soc_after_charge(before, duration_s, power_w)
        return self.soc_wh - before

    def swap(self) -> None:
        """Replace the pack with a full one."""
        self.soc_wh = self.model.capacity_wh
        self.swaps += 1
