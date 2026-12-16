"""Console state from a session, and the ``WS /stream`` delta encoding (PRD 9.13)."""

import math
import time
from typing import Any

from shapely.geometry.base import BaseGeometry

from uavsim.api import schemas as sch
from uavsim.api.sim_control import SimSession
from uavsim.core.types import TaskStatus
from uavsim.world.world import World

AT_RISK_MARGIN_S = 300.0
COLLECTIONS = ("uavs", "tasks", "stations", "hazards", "alerts", "groups")
_DONE = {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.EXPIRED}


def _pt(p: Any) -> sch.Point:  # noqa: ANN401 - Vec3-like
    return sch.Point(x=float(p.x), y=float(p.y), z=float(p.z))


def _ring(geom: BaseGeometry) -> list[tuple[float, float]]:
    if geom.is_empty:
        return []
    g: Any = geom if geom.geom_type == "Polygon" else max(geom.geoms, key=lambda x: x.area)  # type: ignore[attr-defined]
    return [(round(x, 1), round(y, 1)) for x, y in g.exterior.coords]


def world_static(s: SimSession) -> sch.WorldStatic:
    return world_geometry(s.engine.world)


def world_geometry(w: World) -> sch.WorldStatic:
    collapsed = [
        sch.Building(id=z.id, polygon=_ring(z.polygon), height_m=0.0, collapsed=True)
        for z in w.collapsed
    ]
    blds = [
        sch.Building(
            id=f"B{b.id}",
            polygon=[(b.x0, b.y0), (b.x1, b.y0), (b.x1, b.y1), (b.x0, b.y1), (b.x0, b.y0)],
            height_m=b.height_m,
        )
        for b in w.map.buildings
    ]
    return sch.WorldStatic(size_m=w.map.size_m, buildings=blds + collapsed)


def _uav(s: SimSession, a: Any) -> sch.Uav:  # noqa: ANN401 - UAVAgent
    u = a.uav
    plan = a.plan
    steps = list(plan.steps[a.step_idx :]) if plan is not None else []
    tasks = [st.target_id for st in steps if st.kind == "DO_TASK" and st.target_id]
    cur = a.current_task_id()
    nxt = next((t for t in tasks if t != cur), None)
    charge = next((st for st in steps if st.kind in ("CHARGE", "SWAP")), None)
    route = [_pt(p) for p in a.route]
    for st in steps[1:]:
        route.extend(_pt(p) for p in st.waypoints)
    vx, vy = float(u.vel.x), float(u.vel.y)
    alive = a.alive
    return sch.Uav(
        id=a.id,
        uav_class=u.spec.cls,
        pos=_pt(u.pos),
        heading_deg=(math.degrees(math.atan2(vx, vy)) % 360.0) if (vx or vy) else 0.0,
        speed_mps=math.hypot(vx, vy),
        soc_wh=u.soc_wh,
        capacity_wh=u.spec.battery_wh,
        reserve_wh=s.reserve_wh(a.id) if alive else 0.0,
        soc_end_wh=steps[-1].soc_after_wh if steps else None,
        mode=str(u.mode),
        phase=str(a.phase),
        health=u.health,
        alive=alive,
        connected=a.disconnected_since is None,
        grounded=a.id in s.engine.grounded,
        rtb=a.rtb,
        current_task_id=cur,
        next_task_id=nxt,
        next_charge_station=charge.target_id if charge else None,
        next_charge_eta_s=charge.eta_start if charge else None,
        route=route if alive else [],
        track=list(s.tracks.get(a.id, ())),
    )


def _tasks(s: SimSession) -> list[sch.Task]:
    eng = s.engine
    t = s.t
    owners = eng.owners()
    eta: dict[str, float] = {}
    for a in eng._order:
        if a.plan is None:
            continue
        for st in a.plan.steps[a.step_idx :]:
            if st.target_id and st.target_id not in eta:
                eta[st.target_id] = st.eta_start
    out = []
    for task in sorted(eng.world.visible_tasks().values(), key=lambda k: k.id):
        e = eta.get(task.id) if task.id in owners else None
        record = eng.ledger.records.get(task.id)
        done = task.status in _DONE
        if done:
            risk = "none"
        elif t > task.soft_deadline:
            risk = "late"
        elif (e is not None and e > task.soft_deadline) or (
            e is None and task.soft_deadline - t < AT_RISK_MARGIN_S
        ):
            risk = "at_risk"
        else:
            risk = "none"
        out.append(
            sch.Task(
                id=task.id,
                type=task.type,
                priority=task.priority,
                status=str(task.status),
                pos=_pt(task.location),
                polygon=_ring(task.geometry) if task.geometry is not None else None,
                release_s=task.release_time,
                soft_deadline_s=task.soft_deadline,
                hard_deadline_s=task.hard_deadline,
                assigned_uav=owners.get(task.id),
                eta_start_s=e,
                started_s=record.start_t if record else None,
                completed_s=record.complete_t if record else None,
                deadline_risk=risk,  # type: ignore[arg-type]
                cancel_pending=s.cancel_pending(task.id),
            )
        )
    return out


def _stations(s: SimSession) -> list[sch.Station]:
    eng = s.engine
    out = []
    for sid in sorted(eng.world.stations):
        st = eng.world.stations[sid]
        rt = eng.stations
        bay = rt._bay(sid)
        res = [
            sch.Reservation(uav_id=r.uav_id, start_s=r.start, end_s=r.end, kind=str(r.kind))
            for r in eng.scheduler.reservations(sid)
            if r.end >= s.t
        ]
        out.append(
            sch.Station(
                id=sid,
                pos=_pt(st.pos),
                online=st.online,
                usable=eng.scheduler.station(sid).online,
                mobile=st.mobile,
                slots=st.slots,
                occupancy=rt.occupancy(sid),
                queue=list(bay.queue),
                spare_packs=rt.spare_packs(sid) if st.batteries is not None else None,
                reservations=sorted(res, key=lambda r: (r.start_s, r.uav_id)),
            )
        )
    return out


def world_hazards(world: World) -> list[sch.Hazard]:
    h = world.hazards
    t = world.t
    out = [
        sch.Hazard(id=f.id, kind="fire", polygon=_ring(f.footprint()), active=True)
        for f in sorted(h.fires.values(), key=lambda x: x.id)
    ]
    out += [
        sch.Hazard(id=f.id, kind="flood", polygon=_ring(f.footprint_at(t)), active=True)
        for f in sorted(h.floods.values(), key=lambda x: x.id)
    ]
    out += [
        sch.Hazard(id=n.id, kind="nfz", polygon=_ring(n.footprint), active=n.active(t))
        for n in sorted(h.nfzs.values(), key=lambda x: x.id)
    ]
    return out


def build_state(s: SimSession, status: sch.StreamStatus | None = None) -> sch.State:
    """The full console state of ``s`` (call with ``s.lock`` free or held)."""
    with s.lock:
        eng = s.engine
        w = eng.world
        if status is None:
            status = "ended" if s.ended else ("live" if s.playing else "paused")
        mean = w.wind.mean
        groups = [
            sch.Group(
                uav_ids=sorted(g.uav_ids),
                mode="centralized" if g.gcs else "decentralized",
                algorithm=g.algorithm,
            )
            for g in eng._groups
        ]
        return sch.State(
            session_id=s.session_id,
            active=s.active,
            direct_replay=s.direct_replay,
            save_error=s.save_error,
            initial_plan_s=s.initial_plan_s,
            first_assignment_s=s.first_assignment_s,
            mode=s.mode,
            run_id=s.run_id,
            scenario=w.scenario.name,
            algorithm=s.cfg.allocation.algorithm,
            coordination_mode=str(s.cfg.coordination.mode),
            research=s.research,
            clock=sch.SimClock(
                t=s.t, duration_s=s.duration_s, playing=s.playing, speed=s.speed, status=status
            ),
            updated_wall_s=time.time(),
            uavs=[_uav(s, a) for a in eng._order],
            tasks=_tasks(s),
            stations=_stations(s),
            hazards=world_hazards(w),
            comm_links=sorted((min(a, b), max(a, b)) for a, b in w.comm_graph.edges()),
            groups=groups,
            wind_mps=(float(mean[0]), float(mean[1])),
            kpis=s.kpis(),
            alerts=s.alerts.listing(),
            events=list(s.events)[-100:],
            replans=list(s.replans)[-10:],
        )


def plan_of(s: SimSession) -> sch.Plan:
    with s.lock:
        eng = s.engine
        return sch.Plan(
            session_id=s.session_id,
            t=s.t,
            uavs=[
                sch.UavPlan(
                    uav_id=a.id,
                    step_idx=a.step_idx,
                    steps=[
                        sch.PlanStep(
                            kind=str(st.kind),
                            target_id=st.target_id,
                            eta_start_s=st.eta_start,
                            eta_end_s=st.eta_end,
                            energy_wh=st.energy_wh,
                            soc_after_wh=st.soc_after_wh,
                        )
                        for st in a.plan.steps
                    ],
                )
                for a in eng._order
                if a.plan is not None
            ],
        )


class Differ:
    """Turns successive states into ``Delta`` messages for one client."""

    def __init__(self) -> None:
        self.seq = 0
        self._prev: dict[str, dict[str, Any]] | None = None
        self._prev_scalars: dict[str, Any] = {}

    def next(self, state: sch.State) -> sch.Delta:
        self.seq += 1
        doc = state.model_dump(mode="json")
        cols = {c: {self._key(c, e): e for e in doc.pop(c)} for c in COLLECTIONS}
        if self._prev is None:
            self._prev, self._prev_scalars = cols, doc
            return sch.Delta(kind="full", seq=self.seq, state=state)
        ups: dict[str, list[dict[str, object]]] = {}
        rms: dict[str, list[str]] = {}
        order: dict[str, list[str]] = {}
        for c, cur in cols.items():
            old = self._prev[c]
            changed = [e for k, e in cur.items() if old.get(k) != e]
            gone = [k for k in old if k not in cur]
            if changed:
                ups[c] = changed
            if gone:
                rms[c] = gone
            if list(cur) != [k for k in old if k in cur] + [k for k in cur if k not in old]:
                order[c] = list(cur)  # the client cannot infer this order (appending new keys)
        scalars = {k: v for k, v in doc.items() if self._prev_scalars.get(k) != v}
        self._prev, self._prev_scalars = cols, doc
        return sch.Delta(
            kind="delta", seq=self.seq, scalars=scalars, upserts=ups, removes=rms, order=order
        )

    @staticmethod
    def _key(collection: str, e: dict[str, Any]) -> str:
        if collection == "groups":
            return ",".join(e["uav_ids"])
        return str(e["id"])
