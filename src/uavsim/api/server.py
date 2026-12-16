"""FastAPI service for the ops console (PRD 9.13).

``create_app`` serves one session (live or replay) plus canned fixture states. The session
is advanced by a ``SimThread``; ``WS /stream`` sends a full state, then deltas at
``rate_hz`` (default 5 Hz). ``?fixture=<name>`` streams a canned state instead.
"""

import json
from asyncio import sleep, to_thread
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from typing import Annotated, Any, TypeVar

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import ValidationError

from uavsim.api import schemas as sch
from uavsim.api.fixtures import FIXTURES, fixture_world, served_fixture
from uavsim.api.sim_control import ControlError, SimSession, SimThread
from uavsim.api.stream import Differ, build_state, plan_of, world_geometry, world_static
from uavsim.api.workspace import (
    STUDIES,
    Capabilities,
    Comparison,
    ComparisonInput,
    Draft,
    Generate,
    Launch,
    Preview,
    Replay,
    Workspace,
    owned,
    run_config,
    run_detail,
    run_info,
    study_data,
)
from uavsim.core.errors import UavsimError
from uavsim.world.world import World


class Hub:
    """The current session (replaced when a run is loaded)."""

    def __init__(self, session: SimSession, runs_dir: Path) -> None:
        self.session = session
        self.runs_dir = runs_dir

    def get(self) -> SimSession:
        return self.session


T = TypeVar("T")


def _guard(fn: Callable[[], T]) -> T:
    try:
        return fn()
    except KeyError as exc:
        raise HTTPException(404, f"not found: {exc.args[0]}") from exc
    except ControlError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (UavsimError, ValidationError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(409, "A required local file could not be read or written") from exc


def create_app(
    session: SimSession,
    runs_dir: Path = Path("runs"),
    rate_hz: float = 5.0,
    start_thread: bool = True,
) -> FastAPI:
    hub = Hub(session, runs_dir)
    workspace = Workspace(runs_dir, session)
    thread = SimThread(hub.get, on_end=workspace.autosave)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if start_thread:
            thread.start()
        yield
        if start_thread:
            thread.stop()
        workspace.close()

    app = FastAPI(title="uavsim ops console API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.hub = hub

    def session_for(request: Request) -> SimSession:
        current = hub.get()
        identity = request.headers.get("X-UAV-Session")
        if identity and identity != current.session_id:
            raise HTTPException(409, "The mission changed. Retry in the current mission.")
        return current

    @app.get("/state", response_model=sch.State)
    def get_state(fixture_name: Annotated[str | None, Query(alias="fixture")] = None) -> sch.State:
        if fixture_name is not None:
            return _guard(lambda: served_fixture(fixture_name))
        return build_state(hub.get())

    @app.get("/world", response_model=sch.WorldStatic)
    def get_world(
        fixture_name: Annotated[str | None, Query(alias="fixture")] = None,
        session_id: str | None = None,
    ) -> sch.WorldStatic:
        if fixture_name is not None:
            return fixture_world()
        current = hub.get()
        with current.lock:
            if session_id is not None and current.session_id != session_id:
                raise HTTPException(409, "Session changed")
            return world_static(current)

    @app.get("/fixtures", response_model=list[str])
    def list_fixtures() -> list[str]:
        return sorted(FIXTURES)

    @app.get("/plan", response_model=sch.Plan)
    def get_plan() -> sch.Plan:
        return plan_of(hub.get())

    @app.get("/runs", response_model=list[sch.RunInfo])
    def list_runs() -> list[sch.RunInfo]:
        if not hub.runs_dir.is_dir():
            return []
        runs = [
            run_info(d)
            for d in hub.runs_dir.iterdir()
            if d.is_dir()
            and not d.is_symlink()
            and not d.name.startswith(".")
            and ((d / "config.yaml").exists() or (d / "summary.json").exists())
        ]
        return sorted(
            runs,
            key=lambda run: (run.created_utc is not None, run.created_utc or run.id),
            reverse=True,
        )

    def archive(run_id: str) -> Path:
        d = owned(workspace.runs, run_id)
        if not d.is_dir():
            raise KeyError(run_id)
        return d

    @app.get("/runs/{run_id}", response_model=sch.RunDetail)
    def get_run(run_id: str) -> sch.RunDetail:
        return _guard(lambda: run_detail(archive(run_id)))

    @app.get("/runs/{run_id}/world", response_model=sch.WorldStatic)
    def get_run_world(run_id: str) -> sch.WorldStatic:
        return _guard(lambda: world_geometry(World.from_config(run_config(archive(run_id)))))

    @app.get("/runs/{run_id}/jobs/{job_id}/route", response_model=list[sch.Point])
    def get_job_route(run_id: str, job_id: str) -> list[sch.Point]:
        def read_route() -> list[sch.Point]:
            plan = archive(run_id) / "plans.jsonl"
            if not plan.is_file():
                return []
            route: list[sch.Point] = []
            with plan.open() as rows:
                for line in rows:
                    record = json.loads(line)
                    steps = record.get("steps", [])
                    for i, step in enumerate(steps):
                        if step.get("target_id") == job_id:
                            relevant = steps[max(0, i - 1) : i + 1]
                            points = [
                                sch.Point(x=x, y=y, z=z)
                                for leg in relevant
                                for x, y, z in leg.get("waypoints", [])
                            ]
                            if points:
                                route = points
            return route

        return _guard(read_route)

    @app.get("/runs/{run_id}/download")
    def download_run(run_id: str) -> FileResponse:
        file = _guard(lambda: archive(run_id)) / "summary.json"
        if not file.is_file():
            raise HTTPException(404, "Run summary unavailable")
        return FileResponse(file, filename=f"{run_id}.json", media_type="application/json")

    @app.get("/workspace", response_model=Capabilities)
    def capabilities() -> Capabilities:
        return _guard(workspace.capabilities)

    @app.get("/workspace/templates/{key}", response_model=Preview)
    def template(key: str) -> Preview:
        return _guard(lambda: workspace.template(key))

    @app.post("/workspace/preview", response_model=Preview)
    def preview(draft: Draft) -> Preview:
        return _guard(lambda: workspace.preview(draft))

    @app.post("/workspace/generate", response_model=Preview)
    def generate(request: Generate) -> Preview:
        return _guard(lambda: workspace.generate(request))

    @app.get("/workspace/scenarios", response_model=dict[str, str])
    def saved_scenarios() -> dict[str, str]:
        root = workspace.root / "scenarios"
        if not root.is_dir():
            return {}
        return {
            p.name: json.loads((p / "draft.json").read_text())["name"]
            for p in sorted(root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
            if not p.is_symlink() and (p / "draft.json").is_file()
        }

    @app.post("/workspace/scenarios", response_model=str, status_code=201)
    def save_scenario(draft: Draft) -> str:
        return _guard(lambda: workspace.revision(draft))

    @app.get("/workspace/scenarios/{key}", response_model=Preview)
    def get_scenario(key: str) -> Preview:
        return _guard(lambda: workspace.archived_preview(key))

    def replace_session(
        current: SimSession, candidate: SimSession, request: Replay | Launch
    ) -> sch.State:
        snapshot = build_state(candidate)
        with workspace.lock, current.lock:
            if hub.get() is not current or (
                request.current and request.current != current.session_id
            ):
                raise ControlError("The active session changed. Review it before replacing it.")
            unsaved = current.active and current.mode == "live" and not current.run_id
            if unsaved and request.replace is None:
                raise ControlError("Choose how to handle the unsaved mission")
            if unsaved and request.replace == "save":
                workspace.save(current, finalize=False)
            current.playing = False
            hub.session = candidate
            return snapshot

    @app.post("/workspace/launch", response_model=sch.State)
    def launch(request: Launch) -> sch.State:
        current = hub.get()

        def start() -> sch.State:
            started = monotonic()
            path = owned(workspace.root / "scenarios", request.revision)
            if not path.is_dir():
                raise KeyError(request.revision)
            cfg = run_config(path)
            if (
                not current.research
                and cfg.allocation.algorithm != workspace.base.allocation.algorithm
            ):
                raise ControlError("Planner selection requires an authorized research session")
            candidate = SimSession(cfg, research=current.research)
            candidate.started_at = started
            candidate.revision = request.revision
            candidate.managed = True
            candidate.playing = True
            return replace_session(current, candidate, request)

        return _guard(start)

    @app.post("/workspace/replay/{run_id}", response_model=sch.State)
    def replay(run_id: str, request: Replay) -> sch.State:
        current = hub.get()
        return _guard(
            lambda: replace_session(
                current, SimSession.from_run(archive(run_id), research=current.research), request
            )
        )

    @app.post("/workspace/stop", response_model=sch.State)
    def stop(request: Request) -> sch.State:
        current = session_for(request)
        if not current.active or current.mode != "live":
            raise HTTPException(409, "There is no live mission to stop")
        with current.lock:
            current.playing = False
            current.stopped = True
            workspace.autosave(current)
            return build_state(current)

    @app.post("/workspace/save-run", response_model=str)
    def retry_save(request: Request) -> str:
        current = session_for(request)
        if current.mode != "live" or not current.ended:
            raise HTTPException(409, "Finish or stop the mission before saving it")
        return _guard(lambda: workspace.save(current))

    @app.get("/workspace/comparisons", response_model=list[Comparison])
    def comparisons() -> list[Comparison]:
        return _guard(workspace.comparisons)

    @app.post("/workspace/comparisons", response_model=Comparison, status_code=202)
    def compare(request: ComparisonInput) -> Comparison:
        return _guard(lambda: workspace.start_comparison(request))

    @app.get("/workspace/comparisons/{key}", response_model=Comparison)
    def comparison(key: str) -> Comparison:
        return _guard(lambda: workspace.comparison(key))

    @app.post("/workspace/comparisons/{key}/cancel/{planner}", response_model=Comparison)
    def cancel_comparison(key: str, planner: str) -> Comparison:
        return _guard(lambda: workspace.manage_row(key, planner))

    @app.post("/workspace/comparisons/{key}/retry/{planner}", response_model=Comparison)
    def retry_comparison(key: str, planner: str) -> Comparison:
        return _guard(lambda: workspace.manage_row(key, planner, retry=True))

    @app.get("/workspace/studies", response_model=dict[str, str])
    def studies() -> dict[str, str]:
        return {key: value[0] for key, value in STUDIES.items()}

    @app.get("/workspace/studies/{key}")
    def study(key: str) -> dict[str, Any]:
        return _guard(lambda: study_data(key))

    @app.get("/workspace/studies/{key}/data")
    def study_csv(key: str) -> FileResponse:
        if key not in STUDIES:
            raise HTTPException(404)
        path = Path("reports") / STUDIES[key][1] / ("gap.csv" if key == "E7" else "results.csv")
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, filename=f"{key}.csv", media_type="text/csv")

    @app.get("/workspace/studies/{key}/figures/{name}")
    def study_figure(key: str, name: str) -> FileResponse:
        if key not in STUDIES or not name.endswith(".png"):
            raise HTTPException(404)
        directory = Path("reports") / STUDIES[key][1] / "figures"
        path = _guard(lambda: owned(directory, name.removesuffix(".png"))).with_suffix(".png")
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type="image/png")

    @app.post("/tasks", response_model=sch.ActionResult, status_code=201)
    def post_task(req: sch.TaskCreate, request: Request) -> sch.ActionResult:
        session = session_for(request)
        return _guard(lambda: session.add_task(req))

    @app.patch("/tasks/{task_id}", response_model=sch.ActionResult)
    def patch_task(task_id: str, req: sch.TaskPatch, request: Request) -> sch.ActionResult:
        session = session_for(request)
        return _guard(lambda: session.patch_task(task_id, req))

    @app.post("/uavs/{uav_id}/ground", response_model=sch.ActionResult)
    def ground(uav_id: str, request: Request) -> sch.ActionResult:
        session = session_for(request)
        return _guard(lambda: session.ground(uav_id))

    @app.post("/uavs/{uav_id}/release", response_model=sch.ActionResult)
    def release(uav_id: str, request: Request) -> sch.ActionResult:
        session = session_for(request)
        return _guard(lambda: session.release(uav_id))

    @app.post("/actions/{action_id}/undo", response_model=sch.ActionResult)
    def undo(action_id: str, request: Request) -> sch.ActionResult:
        session = session_for(request)
        return _guard(lambda: session.undo(action_id))

    @app.post("/alerts/{alert_id}/ack", response_model=sch.Alert)
    def ack(alert_id: str, request: Request) -> sch.Alert:
        session = session_for(request)
        return _guard(lambda: session.ack(alert_id))

    @app.post("/sim/control", response_model=sch.SimClock)
    def control(req: sch.SimControl, request: Request) -> sch.SimClock:
        s = session_for(request)

        def apply() -> None:
            if req.action == "play":
                if s.ended:
                    raise ControlError("This mission has ended")
                s.active = True
                s.playing = True
            elif req.action == "pause":
                s.playing = False
            elif req.action == "speed":
                if req.speed is None:
                    raise ControlError("speed requires 'speed'")
                s.speed = req.speed
            elif req.action in ("seek", "jump"):
                if req.t is None:
                    raise ControlError(f"{req.action} requires 't'")
                # Events at t are applied by the tick starting at t.
                s.seek(req.t + s.engine.dt if req.action == "jump" else req.t)
            elif req.action == "algorithm":
                if not req.algorithm:
                    raise ControlError("algorithm requires 'algorithm'")
                if not s.research or s.mode != "live":
                    raise ControlError("Planner changes require a live research session")
                with s.lock:
                    if s.managed and s.active and not s.run_id:
                        if req.replace is None:
                            raise ControlError("Choose how to handle the unsaved mission")
                        if req.replace == "save":
                            workspace.save(s, finalize=False)
                    s.set_algorithm(req.algorithm)
            elif req.action == "load":
                candidate = SimSession.from_run(archive(req.run_id or ""), research=s.research)
                replace_session(s, candidate, Replay(replace="discard"))

        _guard(apply)
        cur = hub.get()
        return build_state(cur).clock

    @app.websocket("/stream")
    async def stream(
        ws: WebSocket,
        fixture_name: Annotated[str | None, Query(alias="fixture")] = None,
        rate: Annotated[float | None, Query(gt=0, le=30)] = None,
    ) -> None:
        await ws.accept()
        period = 1.0 / (rate or rate_hz)
        differ = Differ()
        session_id: str | None = None
        try:
            while True:
                deadline = monotonic() + period
                if fixture_name is not None:
                    if fixture_name not in FIXTURES:
                        await ws.close(code=4404, reason=f"unknown fixture {fixture_name}")
                        return
                    st = served_fixture(fixture_name)
                else:
                    cur = hub.get()
                    st = await to_thread(build_state, cur)
                    if cur is not hub.get() or st.session_id != cur.session_id:
                        continue
                    if st.session_id != session_id:
                        differ, session_id = Differ(), st.session_id
                msg = differ.next(st)
                await ws.send_text(msg.model_dump_json())
                await sleep(max(0.0, deadline - monotonic()))
        except WebSocketDisconnect:
            return

    return app


def openapi_schema(app: FastAPI) -> dict[str, Any]:
    """The OpenAPI document, with the stream message types added as components."""
    doc = app.openapi()
    comps = doc.setdefault("components", {}).setdefault("schemas", {})
    for model in (sch.Delta, sch.State, sch.WorldStatic):
        js = model.model_json_schema(ref_template="#/components/schemas/{model}")
        for name, sub in js.pop("$defs", {}).items():
            comps.setdefault(name, sub)
        comps.setdefault(model.__name__, js)
    return doc
