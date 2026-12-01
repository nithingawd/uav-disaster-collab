"""Energy-aware CBBA (PRD 10.6): charging insertion, bid warping, reservation consensus."""

import pytest
from alloc_helpers import allocate

from uavsim.allocation import available_allocators, validate_plan
from uavsim.allocation.ea_cbba import (
    ReservationConsensus,
    StopBooking,
    conflicting,
    prior_owners,
)


def _b(owner: str, stamp: int, t0: float, t1: float, station: str = "S") -> StopBooking:
    return StopBooking(station, t0, t1, owner, stamp)


def test_registered():
    assert "energy_aware_cbba" in available_allocators()


def test_reservation_conflict_lower_id_wins_on_equal_stamp():
    a1 = [_b("A1", 3, 0, 100)]
    a2 = [_b("A2", 3, 50, 150)]
    slots = {"S": 1}
    assert conflicting(a1, {"A2": a2}, slots) == []
    assert conflicting(a2, {"A1": a1}, slots) == [0]


def test_reservation_conflict_earlier_stamp_wins():
    a1 = [_b("A1", 5, 0, 100)]
    a2 = [_b("A2", 2, 50, 150)]
    assert conflicting(a1, {"A2": a2}, {"S": 1}) == [0]
    assert conflicting(a2, {"A1": a1}, {"S": 1}) == []


def test_no_conflict_with_free_slot_or_other_station():
    a1 = [_b("A1", 1, 0, 100)]
    a2 = [_b("A2", 1, 50, 150)]
    assert conflicting(a2, {"A1": a1}, {"S": 2}) == []
    a3 = [_b("A3", 0, 50, 150, station="T")]
    assert conflicting(a2, {"A3": a3}, {"S": 1, "T": 1}) == []


def test_conflict_counts_overlapping_winners_against_slots():
    me = [_b("A9", 9, 0, 100)]
    others = {"A1": [_b("A1", 1, 0, 40)], "A2": [_b("A2", 1, 60, 100)]}
    # the two winners never overlap each other: one slot each time -> 2 slots suffice
    assert conflicting(me, others, {"S": 2}) == []
    assert conflicting(me, others, {"S": 1}) == [0]


@pytest.mark.parametrize("k", [0, 1, 2])
def test_ea_cbba_plan_is_valid(small_engine, k):
    eng = small_engine("energy_aware_cbba", k)
    snap, plan = allocate(eng)
    assert plan.algorithm == "energy_aware_cbba"
    assert validate_plan(plan, snap, eng.energy, hazards=eng.world.hazards) == []
    assert plan.meta["cbba_converged"] is True


def _drain(eng, frac: float) -> None:
    for u in eng.world.uavs.values():
        u.soc_wh = frac * u.spec.battery_wh


def _charge_before_task(plan) -> bool:
    for up in plan.uav_plans.values():
        kinds = [s.kind for s in up.steps if s.kind in ("CHARGE", "SWAP", "DO_TASK", "PICKUP")]
        if "DO_TASK" in kinds or "PICKUP" in kinds:
            first = next(i for i, k in enumerate(kinds) if k in ("DO_TASK", "PICKUP"))
            if any(k in ("CHARGE", "SWAP") for k in kinds[:first]):
                return True
    return False


def test_ea_cbba_inserts_charging_stop_when_needed(small_engine):
    std = small_engine("cbba", 0, policy="queue_aware")
    _drain(std, 0.3)
    _, p_std = allocate(std)
    ea = small_engine("energy_aware_cbba", 0, policy="queue_aware")
    _drain(ea, 0.3)
    snap, p_ea = allocate(ea)
    n_std = sum(len(t) for t in p_std.meta["assigned"].values())
    n_ea = sum(len(t) for t in p_ea.meta["assigned"].values())
    assert n_ea > n_std
    assert _charge_before_task(p_ea)
    assert validate_plan(p_ea, snap, ea.energy, hazards=ea.world.hazards) == []


def test_station_conflicts_are_resolved_by_consensus(small_engine):
    eng = small_engine("energy_aware_cbba", 0, policy="queue_aware")
    _drain(eng, 0.3)
    snap, plan = allocate(eng)
    m = plan.meta
    assert m["cbba_station_conflicts"] >= 1
    assert m["cbba_converged"] is True and m["cbba_agreed"] is True
    assert validate_plan(plan, snap, eng.energy, hazards=eng.world.hazards) == []


def test_reservation_consensus_can_be_disabled(small_engine):
    eng = small_engine(
        "energy_aware_cbba", 0, policy="queue_aware", cbba={"reservation_consensus": False}
    )
    _drain(eng, 0.3)
    _, plan = allocate(eng)
    assert plan.meta["cbba_station_conflicts"] == 0


def test_loser_books_only_the_stops_with_priority():
    """Phase 6 open issue 5: a lower-priority agent's stops are not booked."""
    b = StopBooking("S1", 0.0, 10.0, "x", 0)
    view = {"A": (1, (b,)), "C": (1, (b,)), "D": (3, (b,)), "B": (2, (b,))}
    assert prior_owners(view, 2, "B") == ["A", "C"]
    assert prior_owners(view, 1, "B") == ["A"]


def test_reservation_payload_size_counts_own_and_learned_stops():
    """Phase 6 open issue 5: the byte count includes the agent's own stops."""
    b = StopBooking("S1", 0.0, 10.0, "x", 0)
    rc = ReservationConsensus.__new__(ReservationConsensus)
    rc.view = {"A": {"B": (1, (b, b)), "C": (2, (b,))}}
    rc._own = {"A": 2}
    agent = type("Agent", (), {"id": "A"})()
    assert rc.size(agent) == 5
