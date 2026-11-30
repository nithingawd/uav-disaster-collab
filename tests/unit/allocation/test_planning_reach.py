"""``planning_reach``: the planning group overrides GCS connectivity (Phase 6)."""

import dataclasses
from collections.abc import Callable

import networkx as nx

from uavsim.allocation.base import gcs_connected, planning_reach
from uavsim.core.config import Config
from uavsim.world.world import World


def test_planning_reach_uses_group_when_set(cfg_with: Callable[..., Config]) -> None:
    snap = World.from_config(cfg_with(42)).snapshot()
    dark = dataclasses.replace(snap, comm_graph=nx.Graph())
    assert planning_reach(dark) == frozenset()
    grouped = dataclasses.replace(dark, planning_group=frozenset({"SCOUT-01"}))
    assert planning_reach(grouped) == frozenset({"SCOUT-01"})
    assert planning_reach(snap) == gcs_connected(snap)


def test_snapshot_restricts_tasks(cfg_with: Callable[..., Config]) -> None:
    w = World.from_config(cfg_with(42))
    snap = w.snapshot(planning_group=frozenset({"SCOUT-01"}), task_ids=frozenset({"SUR-01"}))
    assert set(snap.tasks) == {"SUR-01"}
    assert snap.planning_group == frozenset({"SCOUT-01"})
