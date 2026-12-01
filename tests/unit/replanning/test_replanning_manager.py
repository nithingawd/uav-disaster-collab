"""Replanning manager: local scope, escalation to a full replan, churn (PRD 9.8)."""

from collections.abc import Collection

from uavsim.core.config import ReplanningConfig
from uavsim.replanning.manager import ReplanningManager


class _Host:
    """Fake engine: ``assign`` maps the busy set of a round to the owners after it."""

    def __init__(self, free: set[str], owners: dict[str, str], assign) -> None:
        self.free = frozenset(free)
        self._owners = dict(owners)
        self.assign = assign
        self.calls: list[tuple[frozenset[str], str]] = []

    def replannable(self, t: float) -> frozenset[str]:
        return self.free

    def nearest_capable(
        self, task_ids: Collection[str], k: int, among: frozenset[str]
    ) -> frozenset[str]:
        return frozenset({"U2"}) & among if task_ids else frozenset()

    def held_tasks(self, uav_ids: Collection[str]) -> frozenset[str]:
        return frozenset(j for j, u in self._owners.items() if u in uav_ids)

    def owners(self) -> dict[str, str]:
        return dict(self._owners)

    def task_weight(self, task_id: str) -> float:
        return 1.0

    def run_round(self, t: float, busy: frozenset[str], kind: str) -> bool:
        self.calls.append((busy, kind))
        self._owners = self.assign(busy, self._owners)
        return True


def test_failure_repaired_locally_does_not_escalate():
    def assign(busy, owners):
        return {**owners, "T9": "U2"}  # the nearest capable UAV takes the failed UAV's task

    host = _Host({"U2", "U3"}, {"T1": "U2", "T2": "U3"}, assign)
    m = ReplanningManager(ReplanningConfig())
    m.signals.critical, m.signals.stake = True, {"T9"}
    rec = m.step(100.0, host)
    assert rec is not None and rec.kind == "FULL_OR_LOCAL" and not rec.escalated
    assert host.calls == [(frozenset({"U2"}), "FULL_OR_LOCAL")]
    assert (rec.moved, rec.assigned) == (0, 2)


def test_unassigned_stake_escalates_to_full_replan():
    def assign(busy, owners):
        return {**owners, "T9": "U3"} if "U3" in busy else owners

    host = _Host({"U2", "U3"}, {"T1": "U2", "T2": "U3"}, assign)
    m = ReplanningManager(ReplanningConfig())
    m.signals.critical, m.signals.stake = True, {"T9"}
    rec = m.step(100.0, host)
    assert rec is not None and rec.escalated
    assert [k for _, k in host.calls] == ["FULL_OR_LOCAL", "FULL"]
    assert host.calls[1][0] == frozenset({"U2", "U3"})
    assert m.summary()["escalations"] == 1


def test_busy_replanning_off_only_plans_available_uavs():
    host = _Host({"U2"}, {}, lambda busy, owners: owners)
    m = ReplanningManager(ReplanningConfig(busy_replanning=False))
    m.signals.urgent = {"T9"}
    m.step(100.0, host)
    assert host.calls == [(frozenset(), "LOCAL_INSERT")]


def test_churn_is_averaged_over_rounds():
    host = _Host({"U2"}, {"T1": "U2", "T2": "U3"}, lambda busy, owners: {"T1": "U3", "T2": "U3"})
    m = ReplanningManager(ReplanningConfig())
    m.signals.available = True
    m.step(10.0, host)
    m.signals.available = True
    m.step(20.0, host)
    s = m.summary()
    assert s["rounds"] == 2 and s["moved_tasks"] == 1
    assert s["churn_mean"] == 0.25  # 1/2 then 0/2


def test_deviating_uav_is_released_when_a_higher_rule_fires():
    # Review finding 1: a drift signal in the same tick as an urgent task was dropped.
    host = _Host({"U2", "U3"}, {}, lambda busy, owners: owners)
    m = ReplanningManager(ReplanningConfig())
    m.signals.urgent, m.signals.repair = {"T9"}, {"U3"}
    m.step(100.0, host)
    assert host.calls[0] == (frozenset({"U2", "U3"}), "LOCAL_INSERT")


def test_nearest_capable_is_taken_among_replannable_uavs():
    # Review finding 2: the k nearest must be chosen from the UAVs that may be replanned.
    seen: list[frozenset[str]] = []
    host = _Host({"U2"}, {}, lambda busy, owners: owners)
    host.nearest_capable = lambda ids, k, among: seen.append(among) or frozenset(among)
    m = ReplanningManager(ReplanningConfig())
    m.signals.urgent = {"T9"}
    m.step(100.0, host)
    assert seen == [frozenset({"U2"})]
