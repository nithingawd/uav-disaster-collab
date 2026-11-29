"""Charging-stop insertion invariants (PRD 10.4, 15).

- A sequence returned by ``insert_charging_stops`` always passes ``is_feasible``.
- The original steps keep their order; inserted steps are charge or swap stops, never
  adjacent to each other.
- No inserted stop could have been left out: if the input was already feasible, nothing
  is inserted.
"""

from hypothesis import given, settings
from hypothesis import strategies as st

from uavsim.core.config import EnergyConfig
from uavsim.core.types import ChargingStation, UAVState, Vec3
from uavsim.energy.manager import EnergyManager, SequenceStep
from uavsim.energy.stations import StationScheduler

POLICIES = st.sampled_from(["predictive", "queue_aware"])
steps_st = st.lists(
    st.tuples(st.floats(-3000, 3000), st.floats(-3000, 3000), st.floats(0, 900)),
    min_size=1,
    max_size=4,
)


def _manager(energy_model, policy: str, busy: bool) -> EnergyManager:
    sched = StationScheduler(
        [
            ChargingStation("B1", Vec3(0, 0, 0), 1, 600, 120, False, batteries=2),
            ChargingStation("S1", Vec3(2500, 2500, 0), 1, 400, None, False),
        ]
    )
    if busy:
        sched.reserve("OTHER", "B1", 0.0, 1800.0)
    cfg = EnergyConfig(reserve_policy="dynamic", policy=policy)
    return EnergyManager.from_config(cfg, energy_model, sched)


@settings(max_examples=60, deadline=None)
@given(steps=steps_st, frac=st.floats(0.25, 1.0), policy=POLICIES, busy=st.booleans())
def test_inserted_sequences_are_feasible(specs, energy_model, steps, frac, policy, busy):
    m = _manager(energy_model, policy, busy)
    spec = specs["SCOUT"]
    u = UAVState("U1", spec, Vec3(0, 0, 0), Vec3(0, 0, 0), frac * spec.battery_wh, 0.0, "IDLE")
    seq = [SequenceStep("TASK", Vec3(x, y, 60.0), duration_s=d) for x, y, d in steps]
    base = m.is_feasible(u, seq, 0.0)
    out = m.insert_charging_stops(u, seq, 0.0)
    if base.feasible:
        assert out is not None and out.inserted == () and out.sequence == tuple(seq)
        return
    if out is None:
        return
    assert m.is_feasible(u, list(out.sequence), 0.0).feasible
    ins = set(out.inserted)
    assert [s for i, s in enumerate(out.sequence) if i not in ins] == seq
    assert all(out.sequence[i].kind in ("CHARGE", "SWAP") for i in ins)
    assert not any(i + 1 in ins for i in ins)
    assert len(ins) <= m.policy.cfg.max_charge_stops
