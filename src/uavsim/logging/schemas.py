"""Schemas of the run artefacts (PRD 7.3, 9.11).

- ``ticks.parquet``: one row per UAV per logged tick (``TICKS_SCHEMA``, PRD 7.3).
- ``stations.parquet``: one row per station per logged tick (``STATIONS_SCHEMA``; an
  extension, ADR 0009, for the energy view and the queue-length series).
- ``events.jsonl``: ``{"t", "type", ...payload}`` per line.
- ``plans.jsonl``: one ``plan_record`` per dispatched UAV plan, plus one ``allocation``
  line per allocation call.
- ``summary.json``: run metadata, KPIs, counts, per-UAV figures, series and timing.
"""

from typing import Any

import pyarrow as pa

from uavsim.core.types import PlanStep, UAVPlan, Vec3

TICKS_SCHEMA = pa.schema(
    [
        ("t", pa.float64()),
        ("uav_id", pa.string()),
        ("x", pa.float64()),
        ("y", pa.float64()),
        ("z", pa.float64()),
        ("vx", pa.float64()),
        ("vy", pa.float64()),
        ("vz", pa.float64()),
        ("soc_wh", pa.float64()),
        ("mode", pa.string()),
        ("current_task_id", pa.string()),
        ("payload_kg", pa.float64()),
        ("connected", pa.bool_()),
        ("energy_step_wh", pa.float64()),
    ]
)

STATIONS_SCHEMA = pa.schema(
    [
        ("t", pa.float64()),
        ("station_id", pa.string()),
        ("online", pa.bool_()),
        ("occupancy", pa.int32()),
        ("queue_len", pa.int32()),
        ("spare_packs", pa.int32()),
    ]
)

TIMING_KEYS = ("timing",)
"""Top-level summary keys that hold wall-clock values (excluded from determinism checks)."""


def _vec(p: Vec3) -> list[float]:
    return [round(p.x, 3), round(p.y, 3), round(p.z, 3)]


def step_record(s: PlanStep) -> dict[str, Any]:
    """JSON form of a plan step (waypoints rounded to 1 mm)."""
    return {
        "kind": s.kind,
        "target_id": s.target_id,
        "eta_start": round(s.eta_start, 3),
        "eta_end": round(s.eta_end, 3),
        "energy_wh": round(s.energy_wh, 4),
        "soc_after_wh": round(s.soc_after_wh, 4),
        "waypoints": [_vec(p) for p in s.waypoints],
    }


def plan_record(t: float, algorithm: str, plan: UAVPlan, reason: str) -> dict[str, Any]:
    """JSON form of a dispatched UAV plan."""
    return {
        "t": round(t, 6),
        "type": "uav_plan",
        "uav_id": plan.uav_id,
        "algorithm": algorithm,
        "reason": reason,
        "steps": [step_record(s) for s in plan.steps],
    }
