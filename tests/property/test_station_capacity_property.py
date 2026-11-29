"""PRD 15 key invariant 5: station slots are never exceeded by committed bookings.

Random plans (charge and swap steps at random times and SoC) are booked in turn with
``StationScheduler.book_plan``, the way the engine commits dispatched plans. At every
instant, the bookings at a station never exceed its slots, and swapped-out packs being
recharged never exceed its inventory.
"""

from hypothesis import given, settings
from hypothesis import strategies as st

from uavsim.core.types import ChargingStation, PlanStep, Vec3
from uavsim.energy.battery import BatteryModel
from uavsim.energy.stations import StationScheduler

step_st = st.tuples(
    st.sampled_from(["CHARGE", "SWAP"]),
    st.sampled_from(["B1", "S1"]),
    st.floats(0, 5000),  # arrival time
    st.floats(25, 240),  # SoC on arrival (Wh)
)


@settings(max_examples=150, deadline=None)
@given(plans=st.lists(st.lists(step_st, min_size=1, max_size=3), min_size=1, max_size=6))
def test_station_capacity_property(plans):
    s = StationScheduler(
        [
            ChargingStation("B1", Vec3(0, 0, 0), 2, 600, 120, False, batteries=2),
            ChargingStation("S1", Vec3(500, 0, 0), 1, 400, 90, False, batteries=1),
        ]
    )
    bm = BatteryModel(250.0)
    for k, plan in enumerate(plans):
        steps = []
        for kind, sid, t, soc in sorted(plan, key=lambda p: p[2]):
            end = t + 600.0
            steps.append(PlanStep(kind, sid, (Vec3(0, 0, 0),), t, end, soc - 250.0, 250.0))
        s.book_plan(f"U{k}", steps, bm, 0.0)
    for sid in ("B1", "S1"):
        st_ = s.station(sid)
        books = s.reservations(sid)
        for r in books:
            assert s.occupancy(sid, r.start) <= st_.slots
            assert s.spare_packs(sid, r.start) >= 0
