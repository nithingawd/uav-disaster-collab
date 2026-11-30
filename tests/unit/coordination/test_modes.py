"""Coordination policies: planning groups per mode (PRD 9.7, ADR 0013 D5)."""

import networkx as nx
import pytest

from uavsim.coordination.modes import available_coordination, make_coordination
from uavsim.core.config import Config
from uavsim.core.types import Capability, Task, TaskStatus, TaskType, Vec3


def _task(tid: str, x: float, status: TaskStatus = TaskStatus.PENDING) -> Task:
    return Task(
        id=tid,
        type=TaskType.ASSESS,
        priority=3,
        location=Vec3(x, 0.0, 60.0),
        geometry=None,
        required_caps=frozenset({Capability.CAMERA_RGB}),
        release_time=0.0,
        soft_deadline=1000.0,
        hard_deadline=None,
        duration_est=60.0,
        status=status,
    )


def _graph() -> "nx.Graph[str]":
    """U1-U2 linked to station B1; U3-U4 an isolated pair; U5 alone."""
    g: nx.Graph[str] = nx.Graph()
    for u in ("U1", "U2", "U3", "U4", "U5"):
        g.add_node(u, kind="uav")
    g.add_node("B1", kind="station")
    g.add_edge("U1", "B1", p_loss=0.0)
    g.add_edge("U1", "U2", p_loss=0.0)
    g.add_edge("U3", "U4", p_loss=0.0)
    return g


TASKS = {
    "T-in": _task("T-in", 8000.0),  # inside the blackout (x > 5000)
    "T-out": _task("T-out", 1000.0),
    "T-busy": _task("T-busy", 9000.0, TaskStatus.ASSIGNED),
}


# U3-U4 sit inside the blackout (x > 5000); U5 is out of range but outside it.
POS = {
    "U1": Vec3(1000, 0, 60),
    "U2": Vec3(2000, 0, 60),
    "U3": Vec3(8000, 0, 60),
    "U4": Vec3(8500, 0, 60),
    "U5": Vec3(3000, 9000, 60),
}


def _dark(p: Vec3) -> bool:
    return p.x > 5000.0


def _policy(default_cfg: Config, mode: str):
    return make_coordination(mode, default_cfg)


def test_registry():
    assert {"centralized", "decentralized", "hybrid"} <= set(available_coordination())


def test_centralized_single_gcs_group(default_cfg: Config):
    gs = _policy(default_cfg, "centralized").groups(_graph(), TASKS, _dark, POS)
    assert len(gs) == 1
    g = gs[0]
    assert g.uav_ids == {"U1", "U2"} and g.gcs and g.task_ids is None
    assert g.algorithm == default_cfg.allocation.algorithm


def test_hybrid_splits_gcs_and_isolated_components(default_cfg: Config):
    gs = _policy(default_cfg, "hybrid").groups(_graph(), TASKS, _dark, POS)
    assert [sorted(g.uav_ids) for g in gs] == [["U1", "U2"], ["U3", "U4"], ["U5"]]
    assert gs[0].gcs and gs[0].algorithm == default_cfg.allocation.algorithm
    assert all(not g.gcs and g.algorithm == "energy_aware_cbba" for g in gs[1:])


def test_hybrid_task_partition_by_blackout(default_cfg: Config):
    gs = _policy(default_cfg, "hybrid").groups(_graph(), TASKS, _dark, POS)
    assert gs[0].task_ids == {"T-out", "T-busy"}  # non-pending tasks are always visible
    assert gs[1].task_ids == {"T-in", "T-busy"}  # U3-U4: inside the blackout
    assert gs[2].task_ids == {"T-busy"}  # U5: isolated by range only, outside it


def test_hybrid_no_dark_group_gcs_keeps_blackout_tasks(default_cfg: Config):
    """Review I6: a UAV isolated by range alone must not take over the blackout's tasks."""
    g = _graph()
    g.remove_edge("U3", "U4")
    g.remove_nodes_from(["U3", "U4"])
    gs = _policy(default_cfg, "hybrid").groups(g, TASKS, _dark, POS)
    assert gs[0].gcs and gs[0].task_ids is None
    assert gs[1].uav_ids == {"U5"} and gs[1].task_ids == {"T-busy"}


def test_decentralized_every_component_gets_cbba(default_cfg: Config):
    gs = _policy(default_cfg, "decentralized").groups(_graph(), TASKS, _dark, POS)
    assert [sorted(g.uav_ids) for g in gs] == [["U1", "U2"], ["U3", "U4"], ["U5"]]
    assert all(g.algorithm == "energy_aware_cbba" and g.task_ids is None for g in gs)
    assert gs[0].gcs and not gs[1].gcs


def test_all_stations_dark_hybrid_has_no_gcs_group(default_cfg: Config):
    g = _graph()
    g.remove_edge("U1", "B1")
    gs = _policy(default_cfg, "hybrid").groups(g, TASKS, _dark, POS)
    assert not any(x.gcs for x in gs)
    assert sorted(u for x in gs for u in x.uav_ids) == ["U1", "U2", "U3", "U4", "U5"]
    assert all(x.task_ids is None for x in gs)  # no GCS group: nothing to partition


def test_two_stations_one_gcs_group(default_cfg: Config):
    g = _graph()
    g.add_node("B2", kind="station")
    g.add_edge("U3", "B2", p_loss=0.0)
    gs = _policy(default_cfg, "centralized").groups(g, TASKS, _dark, POS)
    assert gs[0].uav_ids == {"U1", "U2", "U3", "U4"}


def test_unknown_mode_rejected(default_cfg: Config):
    with pytest.raises(Exception, match="coordination"):
        make_coordination("nope", default_cfg)


def test_hybrid_implicit_relay_in_blackout_goes_to_gcs_group(default_cfg: Config):
    """An implicit relay is a GCS task for the GCS's relay UAVs (ADR 0013 D9): it stays
    with the GCS group even when it lies inside the blackout. Offered to the dark group
    instead, no relay UAV ever saw it (Phase 6 acceptance: 155 of 188 expired unstarted)."""
    tasks = {**TASKS, "IREL-001": _task("IREL-001", 7000.0)}
    gs = _policy(default_cfg, "hybrid").groups(_graph(), tasks, _dark, POS)
    assert "IREL-001" in gs[0].task_ids
    assert all("IREL-001" not in g.task_ids for g in gs[1:])
