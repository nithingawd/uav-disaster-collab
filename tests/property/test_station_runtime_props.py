"""Station runtime invariants under random request/release/outage sequences (PRD 15)."""

from hypothesis import given, settings
from hypothesis import strategies as st

from uavsim.core.types import ChargingStation, Vec3
from uavsim.energy.stations import StationRuntime

UAVS = [f"U{i}" for i in range(6)]
op = st.one_of(
    st.tuples(st.just("req"), st.sampled_from(UAVS)),
    st.tuples(st.just("rel"), st.sampled_from(UAVS)),
    st.tuples(st.just("toggle"), st.just("")),
)


@settings(max_examples=300, deadline=None)
@given(slots=st.integers(1, 3), ops=st.lists(op, max_size=60))
def test_slots_never_exceeded_and_grants_follow_queue_order(slots, ops):
    station = ChargingStation("S", Vec3(0, 0, 0), slots, 400.0, None, False)
    rt = StationRuntime([station])
    online = True
    for kind, uid in ops:
        if kind == "toggle":
            online = not online
            station.online = online
            rt.sync(station)
        elif kind == "rel":
            rt.release("S", uid)
        else:
            queued_before = list(rt._bays["S"].queue)
            granted = rt.request("S", uid)
            if granted and uid in queued_before:
                # Nobody who queued earlier may be skipped.
                assert queued_before.index(uid) == 0
        assert rt.occupancy("S") <= slots
        assert not (set(rt._bays["S"].holders) & set(rt._bays["S"].queue))
        if not online:
            assert rt.occupancy("S") == 0
