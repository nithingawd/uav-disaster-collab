"""Run artefacts (PRD 7.3, 9.11)."""

import json
from datetime import UTC, datetime

import pyarrow.parquet as pq

from uavsim.core.types import Vec3
from uavsim.logging.schemas import TICKS_SCHEMA
from uavsim.logging.writer import RunWriter, make_run_id, strip_timing
from uavsim.metrics.recorder import Recorder, TickSample

PRD_73 = (
    "t, uav_id, x, y, z, vx, vy, vz, soc_wh, mode, current_task_id, payload_kg, connected, "
    "energy_step_wh"
)


def test_tick_schema_matches_prd_7_3():
    assert TICKS_SCHEMA.names == [c.strip() for c in PRD_73.split(",")]


def test_run_id_format():
    rid = make_run_id(
        "scn", "greedy_nearest", 7, "abc1234", datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    )
    assert rid == "20260102T030405Z_scn_greedy_nearest_s7_abc1234"


def test_writes_all_artefacts(tmp_path, default_cfg):
    rec = Recorder()
    s = TickSample(
        "A", Vec3(1, 2, 3), Vec3(0, 0, 0), 10.0, "IDLE", None, 0.0, True, 0.0, True, True
    )
    rec.record_tick(1.0, 1.0, {"A": Vec3(1, 2, 3)}, [s], [], [], 0.0)
    rec.event(1.0, "X", {"a": 1})
    w = RunWriter(tmp_path, "run1")
    w.write_config(default_cfg)
    w.write_logs(rec)
    w.write_summary({"kpis": {"pwc": 1.0}})
    names = {p.name for p in w.dir.iterdir()}
    assert names == {
        "config.yaml",
        "ticks.parquet",
        "stations.parquet",
        "events.jsonl",
        "plans.jsonl",
        "summary.json",
    }
    t = pq.read_table(w.dir / "ticks.parquet")
    assert t.num_rows == 1 and t.schema.names == TICKS_SCHEMA.names
    assert json.loads((w.dir / "events.jsonl").read_text())["type"] == "X"


def test_strip_timing():
    s = {
        "run": {"run_id": "x", "seed": 1},
        "kpis": {"pwc": 1, "replanning_latency_s": {}},
        "timing": {},
    }
    assert strip_timing(s) == {"run": {"seed": 1}, "kpis": {"pwc": 1}}
