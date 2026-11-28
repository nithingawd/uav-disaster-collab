"""Run directory writer (PRD 9.11).

``runs/<run_id>/{config.yaml, ticks.parquet, stations.parquet, events.jsonl, plans.jsonl,
summary.json}`` with ``run_id = <UTC timestamp>_<scenario>_<algorithm>_s<seed>_<git hash>``.
"""

import copy
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from uavsim.core.config import Config
from uavsim.logging.schemas import STATIONS_SCHEMA, TICKS_SCHEMA, TIMING_KEYS
from uavsim.metrics.recorder import Recorder


def git_hash(cwd: Path | None = None) -> str:
    """Short commit hash of the working tree, ``"nogit"`` outside a repository."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return "nogit"
    return out.stdout.strip() or "nogit"


def make_run_id(
    scenario: str, algorithm: str, seed: int, commit: str, now: datetime | None = None
) -> str:
    """``<UTC timestamp>_<scenario>_<algorithm>_s<seed>_<git hash>``."""
    ts = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
    return f"{ts}_{scenario}_{algorithm}_s{seed}_{commit}"


def strip_timing(summary: dict[str, Any]) -> dict[str, Any]:
    """Copy of ``summary`` without wall-clock fields and run identity (for comparisons)."""
    out = copy.deepcopy(summary)
    for k in TIMING_KEYS:
        out.pop(k, None)
    out.get("kpis", {}).pop("replanning_latency_s", None)
    run = out.get("run", {})
    for k in ("run_id", "created_utc", "out_dir"):
        run.pop(k, None)
    return out


class RunWriter:
    """Writes one run's artefacts.

    Args:
        out_dir: Parent directory (``logging.out_dir``).
        run_id: Directory name.
    """

    def __init__(self, out_dir: Path, run_id: str) -> None:
        self.dir = Path(out_dir) / run_id
        self.dir.mkdir(parents=True, exist_ok=False)

    def write_config(self, cfg: Config) -> Path:
        """``config.yaml``: the resolved configuration of the run."""
        p = self.dir / "config.yaml"
        data = cfg.model_dump(mode="json")
        p.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        return p

    def write_logs(self, rec: Recorder, save_plans: bool = True) -> list[Path]:
        """``ticks.parquet``, ``stations.parquet``, ``events.jsonl`` and ``plans.jsonl``."""
        paths = [self.dir / "ticks.parquet", self.dir / "stations.parquet"]
        pq.write_table(pa.Table.from_pydict(rec.ticks, schema=TICKS_SCHEMA), paths[0])
        pq.write_table(pa.Table.from_pydict(rec.stations, schema=STATIONS_SCHEMA), paths[1])
        paths.append(_jsonl(self.dir / "events.jsonl", rec.events))
        if save_plans:
            paths.append(_jsonl(self.dir / "plans.jsonl", rec.plans))
        return paths

    def write_summary(self, summary: dict[str, Any]) -> Path:
        """``summary.json`` (sorted keys, two-space indent)."""
        p = self.dir / "summary.json"
        p.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return p


def _jsonl(path: Path, rows: list[dict[str, Any]]) -> Path:
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n")
    return path
