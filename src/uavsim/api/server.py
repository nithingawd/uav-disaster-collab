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

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from uavsim.api import schemas as sch
from uavsim.api.fixtures import FIXTURES, fixture_world, served_fixture
from uavsim.api.sim_control import ControlError, SimSession, SimThread
from uavsim.api.stream import Differ, build_state, plan_of, world_static


class Hub:
    """The current session (replaced when a run is loaded)."""

    def __init__(self, session: SimSession, runs_dir: Path) -> None:
        self.session = session
        self.runs_dir = runs_dir

    def get(self) -> SimSession:
        return self.session


def _run_info(d: Path) -> sch.RunInfo | None:
    p = d / "summary.json"
    if not p.is_file():
        return None
    s = json.loads(p.read_text())
    run = s.get("run", {})
    return sch.RunInfo(
        id=d.name,
        scenario=str(run.get("scenario", "")),
        algorithm=str(run.get("algorithm", "")),
        seed=int(run.get("seed", 0)),
        duration_s=float(run.get("duration_s", 0.0)),
        kpis={k: v for k, v in s.get("kpis", {}).items()},
    )


T = TypeVar("T")


def _guard(fn: Callable[[], T]) -> T:
    try:
        return fn()
    except KeyError as exc:
        raise HTTPException(404, f"not found: {exc.args[0]}") from exc
    except ControlError as exc:
        raise HTTPException(409, str(exc)) from exc


def create_app(
    session: SimSession,
    runs_dir: Path = Path("runs"),
    rate_hz: float = 5.0,
    start_thread: bool = True,
) -> FastAPI:
    hub = Hub(session, runs_dir)
    thread = SimThread(hub.get)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if start_thread:
            thread.start()
        yield
        if start_thread:
            thread.stop()

    app = FastAPI(title="uavsim ops console API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.hub = hub

    @app.get("/state", response_model=sch.State)
    def get_state(fixture_name: Annotated[str | None, Query(alias="fixture")] = None) -> sch.State:
        if fixture_name is not None:
            return _guard(lambda: served_fixture(fixture_name))
        return build_state(hub.get())

    @app.get("/world", response_model=sch.WorldStatic)
    def get_world(
        fixture_name: Annotated[str | None, Query(alias="fixture")] = None,
    ) -> sch.WorldStatic:
        if fixture_name is not None:
            return fixture_world()
        return world_static(hub.get())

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
        infos = [_run_info(d) for d in sorted(hub.runs_dir.iterdir(), reverse=True) if d.is_dir()]
        return [i for i in infos if i is not None]

    @app.get("/runs/{run_id}", response_model=sch.RunDetail)
    def get_run(run_id: str) -> sch.RunDetail:
        d = hub.runs_dir / run_id
        info = _run_info(d) if d.is_dir() and d.parent == hub.runs_dir else None
        if info is None:
            raise HTTPException(404, f"run {run_id} not found")
        events: list[sch.LogEvent] = []
        ev = d / "events.jsonl"
        if ev.is_file():
            for line in ev.read_text().splitlines():
                e = json.loads(line)
                t, kind = float(e.pop("t", 0.0)), str(e.pop("type", ""))
                if kind.startswith("EVENT_") or kind in ("REPLAN", "PLAN_INVALID"):
                    events.append(sch.LogEvent(t=t, type=kind, data=e))
        return sch.RunDetail(**info.model_dump(), events=events)

    @app.post("/tasks", response_model=sch.ActionResult, status_code=201)
    def post_task(req: sch.TaskCreate) -> sch.ActionResult:
        return _guard(lambda: hub.get().add_task(req))

    @app.patch("/tasks/{task_id}", response_model=sch.ActionResult)
    def patch_task(task_id: str, req: sch.TaskPatch) -> sch.ActionResult:
        return _guard(lambda: hub.get().patch_task(task_id, req))

    @app.post("/uavs/{uav_id}/ground", response_model=sch.ActionResult)
    def ground(uav_id: str) -> sch.ActionResult:
        return _guard(lambda: hub.get().ground(uav_id))

    @app.post("/uavs/{uav_id}/release", response_model=sch.ActionResult)
    def release(uav_id: str) -> sch.ActionResult:
        return _guard(lambda: hub.get().release(uav_id))

    @app.post("/actions/{action_id}/undo", response_model=sch.ActionResult)
    def undo(action_id: str) -> sch.ActionResult:
        return _guard(lambda: hub.get().undo(action_id))

    @app.post("/alerts/{alert_id}/ack", response_model=sch.Alert)
    def ack(alert_id: str) -> sch.Alert:
        return _guard(lambda: hub.get().ack(alert_id))

    @app.post("/sim/control", response_model=sch.SimClock)
    def control(req: sch.SimControl) -> sch.SimClock:
        s = hub.get()

        def apply() -> None:
            if req.action == "play":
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
                s.set_algorithm(req.algorithm)
            elif req.action == "load":
                d = hub.runs_dir / (req.run_id or "")
                if not req.run_id or not d.is_dir() or d.parent != hub.runs_dir:
                    raise KeyError(req.run_id or "")
                s.playing = False
                hub.session = SimSession.from_run(d, research=s.research)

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
        session: SimSession | None = None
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
                    if cur is not session:  # a new run was loaded: start with a full state
                        differ, session = Differ(), cur
                    st = await to_thread(build_state, cur)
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
