"""Property: the feasibility check rejects every sequence that would breach the reserve.

An independent, time-stepped simulator flies each random sequence. It crabs into a
constant wind, integrates power tick by tick and finds its own way home. Where the
simulated SoC ever drops below the reserve, ``is_feasible`` must reject the sequence. Where
``is_feasible`` accepts, the simulated SoC must stay at or above the reserve throughout.
"""

import math
from dataclasses import dataclass
from pathlib import Path

from hypothesis import HealthCheck, event, given, settings
from hypothesis import strategies as st

import uavsim.energy  # noqa: F401  (registers models)
from uavsim.core.config import EnergyConfig, load_uav_specs
from uavsim.core.types import ChargingStation, UAVSpec, UAVState, Vec3
from uavsim.energy.battery import BatteryModel
from uavsim.energy.manager import EnergyManager, SequenceStep
from uavsim.energy.models import make_energy_model
from uavsim.energy.stations import StationScheduler

REPO_ROOT = Path(__file__).resolve().parents[2]
SPECS = load_uav_specs(REPO_ROOT / "configs" / "uav_specs.yaml")
MODEL = make_energy_model("rotary_zeng2019")
STATIONS = (
    ChargingStation("B1", Vec3(1000, 1000, 0), 4, 600, 120, False, batteries=6),
    ChargingStation("B2", Vec3(9000, 1500, 0), 3, 600, None, False),
    ChargingStation("S1", Vec3(5000, 6000, 0), 2, 400, 90, False, batteries=4),
)
DT = 5.0  # s; power is constant within a phase, so the tick only sets the number of steps
TOL_WH = 1e-3


@dataclass
class Sim:
    """Minimal tick-based flight simulator, independent of ``EnergyModel.path_cost``."""

    spec: UAVSpec
    wind: Vec3
    bm: BatteryModel

    def _draw(self, p: float, dt: float) -> float:
        return p / self.bm.efficiency(p) * dt / 3600.0

    def leg(self, payload: float, a: Vec3, b: Vec3) -> float | None:
        """Energy (Wh) to fly a -> b; ``None`` if the wind makes it impossible."""
        s, w, e = self.spec, self.wind, 0.0
        wspeed = math.hypot(w.x, w.y)
        zc = max(a.z, b.z)
        # climb at a
        z = a.z
        while z < zc - 1e-9:
            dt = min(DT, (zc - z) / s.climb_rate)
            e += self._draw(MODEL.power(s, wspeed, s.climb_rate, payload, hover=True), dt)
            z += s.climb_rate * dt
        # cruise along the track, crabbing into the wind
        x, y = a.x, a.y
        while (rem := math.hypot(b.x - x, b.y - y)) > 1e-6:
            hx, hy = (b.x - x) / rem, (b.y - y) / rem
            nx, ny = -hy, hx
            w_par, w_perp = w.x * hx + w.y * hy, w.x * nx + w.y * ny
            gs = None
            va = s.cruise_speed
            for va in (s.cruise_speed, s.max_speed):
                if abs(w_perp) <= va:
                    a_par = math.sqrt(va * va - w_perp * w_perp)  # air velocity cancels w_perp
                    if a_par + w_par >= 0.5:
                        gs = a_par + w_par
                        break
            if gs is None:
                return None
            step = min(gs * DT, rem)
            e += self._draw(MODEL.power(s, va, 0.0, payload), step / gs)
            x, y = x + step * hx, y + step * hy
        # descend at b (hover power, no regeneration)
        z = zc
        while z > b.z + 1e-9:
            dt = min(DT, (z - b.z) / s.climb_rate)
            e += self._draw(MODEL.power(s, wspeed, 0.0, payload, hover=True), dt)
            z -= s.climb_rate * dt
        return e

    def hold(self, payload: float, duration: float, airspeed: float) -> float:
        e, done = 0.0, 0.0
        va = airspeed if airspeed > 0 else math.hypot(self.wind.x, self.wind.y)
        p = MODEL.power(self.spec, va, 0.0, payload, hover=airspeed == 0)
        while done < duration - 1e-9:
            dt = min(DT, duration - done)
            e += self._draw(p, dt)
            done += dt
        return e

    def home(self, payload: float, pos: Vec3) -> float:
        costs = [self.leg(payload, pos, st.pos) for st in STATIONS]
        return min((c for c in costs if c is not None), default=math.inf)


coord = st.floats(0, 10_000, allow_nan=False)
alt = st.sampled_from([30.0, 60.0, 90.0, 120.0])
steps = st.lists(
    st.one_of(
        st.builds(lambda x, y, z: SequenceStep("GOTO", Vec3(x, y, z)), coord, coord, alt),
        st.builds(
            lambda x, y, z, d, v: SequenceStep("TASK", Vec3(x, y, z), duration_s=d, airspeed=v),
            coord,
            coord,
            alt,
            st.floats(0, 900),
            st.sampled_from([0.0, 8.0, 12.0]),
        ),
    ),
    max_size=4,
)


@settings(max_examples=120, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    cls=st.sampled_from(sorted(SPECS)),
    soc_frac=st.floats(0.05, 1.0),
    payload_frac=st.floats(0, 1),
    seq=steps,
    wind=st.tuples(st.floats(-8, 8), st.floats(-8, 8)),
    policy=st.sampled_from(["static", "dynamic"]),
)
def test_feasibility_rejects_reserve_breach_property(
    cls: str,
    soc_frac: float,
    payload_frac: float,
    seq: list[SequenceStep],
    wind: tuple[float, float],
    policy: str,
) -> None:
    spec = SPECS[cls]
    w = Vec3(wind[0], wind[1], 0.0)
    cfg = EnergyConfig(reserve_policy=policy)  # type: ignore[arg-type]
    mgr = EnergyManager.from_config(cfg, MODEL, StationScheduler(STATIONS), wind=lambda _p, _t: w)
    payload = payload_frac * spec.max_payload_kg
    start = STATIONS[0].pos
    uav = UAVState("U", spec, start, Vec3(0, 0, 0), soc_frac * spec.battery_wh, payload, "IDLE")
    report = mgr.is_feasible(uav, seq)

    # ---- independent simulation --------------------------------------------------------
    bm = mgr.battery(spec)
    sim = Sim(spec, w, bm)

    def threshold(pos: Vec3) -> float:
        home = sim.home(payload, pos) if policy == "dynamic" else 0.0
        return bm.floor_wh + mgr.reserve.reserve_wh(bm, home)

    soc, pos, margin, unreachable = uav.soc_wh, start, math.inf, False
    for step in seq:
        assert step.location is not None
        e = sim.leg(payload, pos, step.location)
        if e is None:
            unreachable = True
            break
        soc -= e
        margin = min(margin, soc - threshold(step.location))
        if step.kind == "TASK":
            soc -= sim.hold(payload, step.duration_s, step.airspeed)
            margin = min(margin, soc - threshold(step.location))
        pos = step.location
    if not unreachable:
        margin = min(
            margin, soc - sim.home(payload, pos) - (bm.floor_wh + mgr.reserve.reserve_wh(bm, 0.0))
        )

    # ---- the property ------------------------------------------------------------------
    event(f"{policy}: {report.reason}")
    if unreachable:
        assert report.reason == "unreachable"
        return
    if margin < -TOL_WH:
        assert not report.feasible, f"breach of {-margin:.3f} Wh accepted"
        assert report.reason in ("reserve", "terminal")
    if report.feasible:
        assert margin >= -TOL_WH
    if margin > TOL_WH:
        assert report.feasible, f"rejected ({report.reason}) with {margin:.3f} Wh to spare"
    passed = report.steps if report.feasible else report.steps[: report.failed_step]
    for o in passed:
        assert o.soc_arrive_wh >= o.min_soc_arrive_wh - 1e-9
        assert o.soc_end_wh >= o.min_soc_end_wh - 1e-9


@settings(max_examples=80, deadline=None)
@given(
    cls=st.sampled_from(sorted(SPECS)),
    soc_frac=st.floats(0.05, 1.0),
    seq=steps,
    extra=steps,
)
def test_reserve_failure_is_prefix_closed(
    cls: str, soc_frac: float, seq: list[SequenceStep], extra: list[SequenceStep]
) -> None:
    """Appending steps can never repair an earlier reserve breach."""
    spec = SPECS[cls]
    mgr = EnergyManager.from_config(EnergyConfig(), MODEL, StationScheduler(STATIONS))
    uav = UAVState("U", spec, STATIONS[0].pos, Vec3(0, 0, 0), soc_frac * spec.battery_wh, 0, "IDLE")
    first = mgr.is_feasible(uav, seq)
    longer = mgr.is_feasible(uav, seq + extra)
    if first.reason == "reserve":
        assert longer.reason == "reserve" and longer.failed_step == first.failed_step
    if longer.feasible:
        assert first.feasible
