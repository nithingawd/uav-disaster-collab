"""Server-owned scenario revisions, run archives and sequential comparisons."""

import csv
import json
import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, RLock
from typing import Annotated, Any, Literal
from uuid import uuid4

import yaml
from pydantic import ConfigDict, Field

from uavsim.allocation.base import available_allocators
from uavsim.api import schemas as sch
from uavsim.api.sim_control import ControlError, SimSession
from uavsim.api.stream import world_geometry, world_hazards
from uavsim.core.config import Config, FleetEntry, fleet_uav_ids, load_config, load_uav_specs
from uavsim.core.errors import UavsimError
from uavsim.core.types import EventType
from uavsim.experiments.sweep import assessment_tasks
from uavsim.logging.writer import RunWriter, git_hash
from uavsim.scenario.loader import (
    EventSpec,
    ScenarioFile,
    TaskSpec,
    Zones,
    check_scenario,
    parse_scenario,
)
from uavsim.world.world import World

PLANNERS = {
    "energy_aware_insertion": (
        "Energy-Aware Insertion",
        "Inserts jobs using route, energy and deadline costs.",
    ),
    "greedy_nearest": ("Greedy Nearest", "Assigns each job to the closest feasible aircraft."),
    "hungarian_rolling": ("Rolling Hungarian", "Matches aircraft and jobs in rolling batches."),
    "sequential_auction": ("Sequential Auction", "Awards jobs by marginal insertion cost."),
    "alns": ("Insertion + ALNS", "Improves insertion plans with a bounded local search."),
    "energy_aware_cbba": ("Energy-Aware CBBA", "Coordinates bundles with energy-aware bids."),
}
TEMPLATES = {
    "earthquake": "Earthquake and flood",
    "assessment": "Controlled assessment",
    "blank": "Blank workload",
    "blackout": "Communications blackout",
    "failure": "Aircraft failure",
}
STUDIES = {
    "E1": ("Allocation", "allocation_comparison", "pwc", "priority-weighted completion"),
    "E2": ("Charging", "energy_policy_comparison", "charging_queue_wait_min", "queue wait (min)"),
    "E3": ("Joint versus decoupled", "joint_vs_decoupled", "pwc", "priority-weighted completion"),
    "E5": ("Scalability", "scalability", "wall_s", "compute time (s)"),
    "E4": (
        "Communication degradation",
        "comm_degradation_sweep",
        "pwc",
        "priority-weighted completion",
    ),
    "E6": ("Dynamic events", "dynamic_robustness", "pwc", "priority-weighted completion"),
    "E7": ("Optimality gap", "heuristic_optimality_gap", "gap_pct", "optimality gap (%)"),
}
MAX_FLEET, MAX_JOBS = 40, 200
Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,199}$")]


class Draft(sch._Model):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    base: Id
    name: Annotated[str, Field(min_length=1, max_length=120)]
    seed: Annotated[int, Field(ge=0, le=2**32 - 1)]
    duration_s: Annotated[float, Field(gt=0, le=86400)]
    fleet: dict[str, Annotated[int, Field(ge=0, le=MAX_FLEET)]]
    algorithm: str
    tasks: Annotated[list[TaskSpec], Field(max_length=MAX_JOBS)]
    events: Annotated[list[EventSpec], Field(max_length=MAX_JOBS)]


class Preview(sch._Model):
    draft: Draft
    world: sch.WorldStatic
    stations: dict[str, tuple[float, float, float]]
    hazards: list[sch.Hazard] = Field(default_factory=list)
    warnings: list[str]


class Capabilities(sch._Model):
    templates: dict[str, str]
    aircraft: list[str]
    planners: dict[str, tuple[str, str]]
    max_fleet: int = MAX_FLEET
    max_jobs: int = MAX_JOBS
    max_duration_s: int = 86400
    min_duration_s: float
    research: bool


class Generate(sch._Model):
    draft: Draft
    count: Annotated[int, Field(ge=0, le=MAX_JOBS)]


Disposition = Literal["discard", "save"]


class Launch(sch._Model):
    revision: Id
    current: str | None = None
    replace: Disposition | None = None


class Replay(sch._Model):
    current: str | None = None
    replace: Disposition | None = None


class ComparisonInput(sch._Model):
    revision: Id
    algorithms: Annotated[list[str], Field(min_length=2, max_length=6)]
    intervention_run: Id | None = None


class ComparisonRow(sch._Model):
    algorithm: str
    status: Literal["queued", "running", "completed", "failed", "cancelled"] = "queued"
    run_id: str | None = None
    error: str | None = None


class Comparison(sch._Model):
    id: str
    revision: str
    intervention_run: str | None
    draft: Draft
    rows: list[ComparisonRow]


def owned(root: Path, key: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,199}", key):
        raise KeyError(key)
    path = root / key
    if path.resolve().parent != root.resolve():
        raise KeyError(key)
    return path


def _read(path: Path) -> Any:  # noqa: ANN401
    return json.loads(path.read_text())


def _write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{uuid4().hex}.tmp")
    temp.write_text(json.dumps(value, allow_nan=False))
    temp.replace(path)


def run_config(path: Path) -> Config:
    cfg = load_config(path / "config.yaml")
    return cfg.model_copy(
        update={
            key: path / name
            for key, name in (("scenario", "scenario.yaml"), ("uav_specs_file", "uav_specs.yaml"))
            if (path / name).is_file()
        }
    )


def run_info(path: Path) -> sch.RunInfo:
    try:
        info = _read(path / "summary.json")
        run = info["run"]
        issue = None
        if not (path / "config.yaml").is_file():
            issue = "Run configuration is missing"
        else:
            try:
                cfg = run_config(path)
                if not cfg.scenario.is_file() or not cfg.uav_specs_file.is_file():
                    issue = "Scenario or aircraft definitions are missing"
            except (UavsimError, OSError, ValueError):
                issue = "Run configuration is incompatible"
        timing = info.get("timing", {})
        if timing.get("wall_s") == 0 and timing.get("sim_s", 0) > 0:
            timing = {**timing, "wall_s": None}
        return sch.RunInfo(
            id=path.name,
            scenario=run["scenario"],
            algorithm=run["algorithm"],
            seed=run["seed"],
            duration_s=run["duration_s"],
            kpis=info.get("kpis", {}),
            counts=info.get("counts", {}),
            timing=timing,
            created_utc=run.get("created_utc"),
            partial=run.get("partial", False),
            issue=issue,
            revision=run.get("revision"),
        )
    except (OSError, ValueError, TypeError, KeyError):
        return sch.RunInfo(
            id=path.name,
            scenario=path.name,
            algorithm="",
            seed=0,
            duration_s=0,
            kpis={},
            issue="Run summary is missing or incompatible",
        )


def run_events(path: Path) -> list[sch.LogEvent]:
    if not (events := path / "events.jsonl").is_file():
        return []
    with events.open() as stream:
        result = []
        for line in stream:
            entry = json.loads(line)
            result.append(sch.LogEvent(t=entry.pop("t"), type=entry.pop("type"), data=entry))
        return result


def run_detail(path: Path) -> sch.RunDetail:
    info = run_info(path)
    events = run_events(path)
    outcomes: dict[str, dict[str, Any]] = {}
    if (file := path / "outcomes.json").is_file():
        outcomes = {row["id"]: row for row in _read(file)}
    else:
        try:
            cfg = run_config(path)
            scenario = ScenarioFile.model_validate(yaml.safe_load(cfg.scenario.read_text()))
            for task in scenario.tasks:
                outcomes[task.id] = {
                    "id": task.id,
                    "type": task.type,
                    "priority": task.priority,
                    "release_t": task.release,
                    "soft_deadline": task.effective_soft_deadline(),
                }
        except (UavsimError, OSError, ValueError):
            pass
        for event in events:
            if event.type == "EVENT_TASK_ARRIVAL":
                payload = event.data.get("payload", {})
                if isinstance(payload, dict) and (spec := payload.get("task")):
                    outcomes.setdefault(
                        spec["id"],
                        {
                            "id": spec["id"],
                            "type": spec["type"],
                            "priority": spec["priority"],
                            "release_t": spec.get("release", event.t),
                            "soft_deadline": spec.get("soft_deadline"),
                        },
                    )
            identifier = event.data.get("task")
            if not isinstance(identifier, str):
                continue
            if event.type not in {"TASK_START", "TASK_COMPLETE", "TASK_EXPIRED", "TASK_CANCELLED"}:
                continue
            row = outcomes.setdefault(identifier, {"id": identifier})
            if event.type == "TASK_START":
                row.setdefault("start_t", event.t)
                row["uav"] = event.data.get("uav")
            elif event.type == "TASK_COMPLETE":
                row.update(complete_t=event.t, status="COMPLETED")
            else:
                row["status"] = event.type.removeprefix("TASK_")
    return sch.RunDetail(
        **info.model_dump(),
        events=events,
        outcomes=list(outcomes.values()),
        recorded_inputs=(path / "inputs.json").is_file(),
    )


class Workspace:
    def __init__(self, runs: Path, initial: SimSession) -> None:
        self.runs = runs.resolve()
        self.root = self.runs / ".workspace"
        self.initial = initial
        self._base = getattr(initial, "cfg", None)
        self.lock = RLock()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="comparison")
        self.jobs: dict[tuple[str, str], Event] = {}

    @property
    def base(self) -> Config:
        return self._base or self.initial.cfg

    def capabilities(self) -> Capabilities:
        return Capabilities(
            templates=TEMPLATES,
            aircraft=list(load_uav_specs(self.base.uav_specs_file)),
            planners={k: v for k, v in PLANNERS.items() if k in available_allocators()},
            min_duration_s=self.base.sim.dt_s,
            research=self.initial.research,
        )

    def source(self, key: str) -> tuple[Config, ScenarioFile]:
        if key.startswith("run-"):
            path = owned(self.runs, key[4:])
            if not (path / "config.yaml").is_file():
                raise KeyError(key)
            cfg = run_config(path)
        else:
            cfg = self.base
            if key not in TEMPLATES:
                raise KeyError(key)
        scenario = ScenarioFile.model_validate(yaml.safe_load(cfg.scenario.read_text()))
        if key in {"assessment", "blank", "failure", "blackout"}:
            cfg = cfg.model_copy(
                update={"sim": cfg.sim.model_copy(update={"seed": 73, "duration_s": 900.0})}
            )
            tasks = assessment_tasks(cfg, 17) if key != "blank" else []
            events = []
            if key == "failure":
                uid = fleet_uav_ids(cfg)[0][0]
                events = [EventSpec(t=300, type=EventType.UAV_FAILURE, payload={"uav": uid})]
            if key == "blackout":
                w, h = cfg.world.size_m
                events = [
                    EventSpec(
                        t=240,
                        type=EventType.COMM_BLACKOUT,
                        payload={
                            "polygon": [[w / 2, h / 2], [w, h / 2], [w, h], [w / 2, h]],
                            "duration_s": 180,
                        },
                    )
                ]
            scenario = ScenarioFile(
                name=TEMPLATES[key],
                zones=Zones() if key == "assessment" else scenario.zones,
                tasks=tuple(TaskSpec.model_validate(t) for t in tasks),
                events=tuple(events),
            )
        return cfg, scenario

    def template(self, key: str) -> Preview:
        cfg, scenario = self.source(key)
        fleet = Counter[str]()
        for entry in cfg.fleet:
            fleet[entry.cls] += entry.count
        return self.preview(
            Draft(
                base=key,
                name=scenario.name,
                seed=cfg.sim.seed,
                duration_s=cfg.sim.duration_s,
                fleet=dict(fleet),
                algorithm=cfg.allocation.algorithm,
                tasks=list(scenario.tasks),
                events=list(scenario.events),
            )
        )

    def resolve(self, draft: Draft) -> tuple[Config, ScenarioFile]:
        cfg, source = self.source(draft.base)
        if not draft.name.strip():
            raise ControlError("Enter a mission name")
        if draft.algorithm != cfg.allocation.algorithm and (
            not self.initial.research or draft.algorithm not in self.capabilities().planners
        ):
            raise ControlError("Planner selection requires an authorized research session")
        specs = load_uav_specs(cfg.uav_specs_file)
        if not draft.fleet.keys() <= specs.keys():
            raise ControlError("Fleet contains an unknown aircraft class")
        if not 1 <= sum(draft.fleet.values()) <= MAX_FLEET:
            raise ControlError(f"Select 1 to {MAX_FLEET} aircraft")
        if draft.duration_s < cfg.sim.dt_s:
            raise ControlError(f"Duration must be at least {cfg.sim.dt_s:g} seconds")
        old_counts = Counter[str]()
        for entry in cfg.fleet:
            old_counts[entry.cls] += entry.count
        fleet = cfg.fleet
        if old_counts != Counter(draft.fleet):
            bases = {entry.cls: entry.base for entry in reversed(cfg.fleet)}
            fleet = tuple(
                FleetEntry(cls=cls, count=n, base=bases.get(cls, cfg.fleet[0].base))
                for cls, n in draft.fleet.items()
                if n
            )
        cfg = cfg.model_copy(
            update={
                "fleet": fleet,
                "sim": cfg.sim.model_copy(
                    update={
                        "seed": draft.seed,
                        "duration_s": draft.duration_s,
                        "realtime_factor": 0,
                    }
                ),
                "allocation": cfg.allocation.model_copy(update={"algorithm": draft.algorithm}),
            }
        )
        for task in draft.tasks:
            if task.release >= draft.duration_s:
                raise ControlError(f"Job {task.id} is released outside the mission horizon")
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", task.id):
                raise ControlError(f"Invalid job identifier {task.id!r}")
        # Template scripts beyond a shortened horizon never execute.
        events = tuple(event for event in draft.events if event.t < draft.duration_s)
        scenario = ScenarioFile(
            name=draft.name.strip(),
            description=source.description,
            zones=source.zones,
            tasks=tuple(draft.tasks),
            events=events,
            generators=source.generators,
        )
        return cfg, scenario

    def draft_world(self, draft: Draft) -> tuple[Config, ScenarioFile, World]:
        cfg, scenario = self.resolve(draft)
        specs = load_uav_specs(cfg.uav_specs_file)
        loaded = parse_scenario(scenario.model_dump(mode="json"))
        check_scenario(loaded, cfg, frozenset(uid for uid, _, _ in fleet_uav_ids(cfg)))
        return cfg, scenario, World(cfg, loaded, specs)

    def preview(self, draft: Draft) -> Preview:
        cfg, scenario, world = self.draft_world(draft)
        specs = load_uav_specs(cfg.uav_specs_file)
        warnings = [
            f"{job.id} needs capabilities or payload capacity the selected fleet cannot provide"
            for job in world.tasks.values()
            if sum(
                e.count
                for e in cfg.fleet
                if job.required_caps <= specs[e.cls].capabilities
                and job.payload_kg <= specs[e.cls].max_payload_kg
            )
            < job.min_uavs
        ]
        outside = len(draft.events) - len(scenario.events)
        if outside:
            warnings.append(f"{outside} scripted events fall outside this mission's horizon")
        return Preview(
            draft=draft,
            world=world_geometry(world),
            hazards=world_hazards(world),
            stations={s.id: s.pos for s in cfg.stations},
            warnings=warnings,
        )

    def generate(self, request: Generate) -> Preview:
        cfg, _ = self.source(request.draft.base)
        cfg = cfg.model_copy(
            update={
                "sim": cfg.sim.model_copy(
                    update={
                        "seed": request.draft.seed,
                        "duration_s": request.draft.duration_s,
                    }
                )
            }
        )
        draft = request.draft.model_copy(
            update={
                "tasks": [TaskSpec.model_validate(t) for t in assessment_tasks(cfg, request.count)]
            }
        )
        return self.preview(draft)

    def revision(self, draft: Draft) -> str:
        cfg, scenario, world = self.draft_world(draft)
        events = [
            {"t": e.t, "type": str(e.type), "payload": e.payload}
            for e in world.make_event_engine().pending()
            if e.t < draft.duration_s
        ]
        resolved = scenario.model_dump(mode="json")
        resolved.update(events=events, generators={})
        frozen: dict[str, Any] = {
            "draft": draft.model_dump(mode="json"),
            "config": cfg.model_dump(mode="json"),
            "scenario": resolved,
            "specs": cfg.uav_specs_file.read_text(),
        }
        identifier = sha256(json.dumps(frozen, sort_keys=True).encode()).hexdigest()[:24]
        root = self.root / "scenarios"
        root.mkdir(parents=True, exist_ok=True)
        path = root / identifier
        with self.lock:
            if path.is_dir():
                return identifier
            with TemporaryDirectory(dir=root) as staging:
                ready = Path(staging) / "ready"
                ready.mkdir()
                _write(ready / "draft.json", frozen["draft"])
                (ready / "scenario.yaml").write_text(yaml.safe_dump(resolved))
                (ready / "uav_specs.yaml").write_text(frozen["specs"])
                (ready / "config.yaml").write_text(yaml.safe_dump(frozen["config"]))
                ready.rename(path)
        return identifier

    def archived_preview(self, key: str) -> Preview:
        path = owned(self.root / "scenarios", key)
        if not path.is_dir():
            raise KeyError(key)
        cfg = run_config(path)
        world = World.from_config(cfg)
        return Preview(
            draft=Draft.model_validate(_read(path / "draft.json")),
            world=world_geometry(world),
            hazards=world_hazards(world),
            stations={s.id: s.pos for s in cfg.stations},
            warnings=[],
        )

    def save(self, session: SimSession, *, finalize: bool = True) -> str:
        with session.lock:
            if finalize and session.run_id:
                return session.run_id
            summary = session.engine.summary()
            now = datetime.now(UTC)
            identifier = f"{now:%Y%m%dT%H%M%SZ}_{uuid4().hex[:12]}"
            cfg = session.cfg
            summary["run"] = {
                "run_id": identifier,
                "created_utc": now.isoformat(),
                "scenario": session.engine.world.scenario.name,
                "algorithm": cfg.allocation.algorithm,
                "seed": cfg.sim.seed,
                "duration_s": cfg.sim.duration_s,
                "git_hash": git_hash(),
                "partial": session.t < cfg.sim.duration_s,
                "revision": session.revision,
            }
            summary["timing"].update(
                wall_s=session.compute_s if session.t else None,
                initial_plan_s=session.initial_plan_s,
                first_assignment_s=session.first_assignment_s,
            )
            self.runs.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=self.runs, prefix=".saving-") as staging:
                writer = RunWriter(Path(staging), identifier)
                writer.write_config(cfg)
                writer.write_logs(session.engine.rec)
                writer.write_summary(summary)
                (writer.dir / "scenario.yaml").write_bytes(cfg.scenario.read_bytes())
                (writer.dir / "uav_specs.yaml").write_bytes(cfg.uav_specs_file.read_bytes())
                _write(writer.dir / "inputs.json", session.inputs)
                _write(
                    writer.dir / "outcomes.json",
                    [asdict(row) for row in session.engine.ledger.records.values()],
                )
                writer.dir.rename(self.runs / identifier)
            if finalize:
                session.run_id = identifier
                session.save_error = None
            return identifier

    def autosave(self, session: SimSession) -> None:
        try:
            self.save(session)
        except Exception:
            logging.getLogger(__name__).exception("Could not save mission")
            session.save_error = "Could not save run results. Retry save."

    def comparison_path(self, key: str) -> Path:
        return owned(self.root / "comparisons", key).with_suffix(".json")

    def comparison(self, key: str) -> Comparison:
        path = self.comparison_path(key)
        if not path.is_file():
            raise KeyError(key)
        return Comparison.model_validate(_read(path))

    def start_comparison(self, request: ComparisonInput) -> Comparison:
        self.require_research()
        if (
            len(set(request.algorithms)) != len(request.algorithms)
            or not set(request.algorithms) <= self.capabilities().planners.keys()
        ):
            raise ControlError("Choose distinct supported planners")
        path = owned(self.root / "scenarios", request.revision)
        if not path.is_dir():
            raise KeyError(request.revision)
        batch = Comparison(
            id=uuid4().hex,
            revision=request.revision,
            intervention_run=request.intervention_run,
            draft=Draft.model_validate(_read(path / "draft.json")),
            rows=[ComparisonRow(algorithm=a) for a in request.algorithms],
        )
        cfg, inputs = self.compare_inputs(batch)
        with self.lock:
            _write(self.comparison_path(batch.id), batch.model_dump(mode="json"))
            for row in batch.rows:
                self.submit(batch.id, row.algorithm, cfg, inputs, batch.revision)
        return batch

    def compare_inputs(self, batch: Comparison) -> tuple[Config, dict[float, Any]]:
        cfg = run_config(owned(self.root / "scenarios", batch.revision))
        inputs = {}
        if batch.intervention_run:
            source = owned(self.runs, batch.intervention_run)
            if not (source / "inputs.json").is_file():
                raise ControlError("This run has no recorded intervention schedule")
            if _read(source / "summary.json")["run"].get("revision") != batch.revision:
                raise ControlError("Recorded interventions require the original frozen revision")
            inputs = {float(t): actions for t, actions in _read(source / "inputs.json").items()}
        return cfg, inputs

    def update_row(self, key: str, planner: str, **patch: str | None) -> Comparison:
        batch = self.comparison(key)
        batch.rows = [
            r.model_copy(update=patch) if r.algorithm == planner else r for r in batch.rows
        ]
        _write(self.comparison_path(key), batch.model_dump(mode="json"))
        return batch

    def submit(
        self,
        key: str,
        planner: str,
        cfg: Config,
        inputs: dict[float, Any],
        revision: str,
    ) -> None:
        stop = Event()
        self.jobs[key, planner] = stop
        self.worker.submit(self._compare, key, planner, cfg, inputs, revision, stop)

    def _compare(
        self,
        key: str,
        planner: str,
        cfg: Config,
        inputs: dict[float, Any],
        revision: str,
        stop: Event,
    ) -> None:
        with self.lock:
            if stop.is_set():
                return
            self.update_row(key, planner, status="running")
        try:
            variant = cfg.model_copy(
                update={"allocation": cfg.allocation.model_copy(update={"algorithm": planner})}
            )
            session = SimSession(
                variant, mode="replay" if inputs else "live", checkpoint_every_s=float("inf")
            )
            session.revision = revision
            session.inputs = inputs
            while not session.ended and not stop.is_set():
                session.step()
            with self.lock:
                if not stop.is_set():
                    self.update_row(key, planner, status="completed", run_id=self.save(session))
        except Exception as exc:
            with self.lock:
                if not stop.is_set():
                    self.update_row(key, planner, status="failed", error=str(exc))
        finally:
            with self.lock:
                if self.jobs.get((key, planner)) is stop:
                    self.jobs.pop((key, planner))

    def manage_row(self, key: str, planner: str, retry: bool = False) -> Comparison:
        self.require_research()
        with self.lock:
            batch = self.comparison(key)
            row = next((r for r in batch.rows if r.algorithm == planner), None)
            if row is None:
                raise KeyError(planner)
            if retry and row.status in {"failed", "cancelled"}:
                cfg, inputs = self.compare_inputs(batch)
                batch = self.update_row(key, planner, status="queued", error=None)
                self.submit(key, planner, cfg, inputs, batch.revision)
            elif not retry and row.status in {"queued", "running"}:
                if stop := self.jobs.pop((key, planner), None):
                    stop.set()
                batch = self.update_row(key, planner, status="cancelled")
            return batch

    def comparisons(self) -> list[Comparison]:
        with self.lock:
            batches = []
            folder = self.root / "comparisons"
            for path in sorted(
                folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
            ):
                batch = self.comparison(path.stem)
                for row in batch.rows:
                    if (
                        row.status in {"queued", "running"}
                        and (batch.id, row.algorithm) not in self.jobs
                    ):
                        batch = self.update_row(
                            batch.id, row.algorithm, status="failed", error="Service restarted"
                        )
                batches.append(batch)
            return batches

    def close(self) -> None:
        with self.lock:
            for stop in self.jobs.values():
                stop.set()
            self.worker.shutdown(wait=False, cancel_futures=True)

    def require_research(self) -> None:
        if not self.initial.research:
            raise ControlError("This action requires the local research workspace")


def study_data(key: str) -> dict[str, Any]:
    if key not in STUDIES:
        raise KeyError(key)
    title, folder, metric, label = STUDIES[key]
    path = Path("reports") / folder
    with (path / ("gap.csv" if key == "E7" else "results.csv")).open() as file:
        data = list(csv.DictReader(file))
    return {
        "id": key,
        "title": title,
        "metric": metric,
        "label": label,
        "rows": data,
        "report": (path / "report.md").read_text(),
        "figures": sorted(p.name for p in (path / "figures").glob("*.png")),
    }
