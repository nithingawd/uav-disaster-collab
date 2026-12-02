"""Canned console states for design and visual tests (PRD 14 Phase 8A.6).

Each fixture is a synthetic but schema-valid ``State``, generated from a fixed seed so
snapshots are stable. They cover the states Impeccable must design for: nominal, 40-UAV
stress, all stations busy, comm blackout, UAV failure, no run loaded, stream disconnected.
"""

import math
import time
from collections.abc import Callable

from uavsim.api import schemas as sch
from uavsim.api.sim_control import CRITICAL, RISK_MARGIN, AlertBook, met, reserve_text
from uavsim.core.rng import RNGFactory
from uavsim.core.types import TaskType

SIZE = (10_000.0, 10_000.0)
_CLASSES = ("SCOUT", "VTOL", "HEAVY", "RELAY")
_CAP = {"SCOUT": 120.0, "VTOL": 400.0, "HEAVY": 900.0, "RELAY": 300.0}
_TYPES = (TaskType.SURVEY, TaskType.SAR, TaskType.DELIVERY, TaskType.RELAY, TaskType.CONFIRM)
WALL_T0 = 1_780_000_000.0  # fixed, so snapshots do not depend on the clock


def _stations(n: int, busy: bool, t: float) -> list[sch.Station]:
    out = []
    for i in range(n):
        ang = 2 * math.pi * i / n
        slots = 2 if i % 2 else 4
        queue = [f"Q{i}-{k}" for k in range(3)] if busy else []
        out.append(
            sch.Station(
                id=f"S{i + 1}" if i < n - 1 else "M1",
                pos=sch.Point(x=5000 + 3500 * math.cos(ang), y=5000 + 3500 * math.sin(ang)),
                online=True,
                usable=True,
                mobile=i == n - 1,
                slots=slots,
                occupancy=slots if busy else i % 2,
                queue=queue,
                spare_packs=(0 if busy else 3) if i % 2 == 0 else None,
                reservations=[
                    sch.Reservation(
                        uav_id=f"R{i}-{k}",
                        start_s=t + 120 * k,
                        end_s=t + 120 * k + 600,
                        kind="CHARGE",
                    )
                    for k in range(4 if busy else 1)
                ],
            )
        )
    return out


def _state(
    seed: int,
    n_uav: int,
    n_task: int,
    t: float = 1800.0,
    busy: bool = False,
    blackout: bool = False,
    failure: bool = False,
    status: sch.StreamStatus = "live",
    wall_age_s: float = 0.0,
) -> sch.State:
    rng = RNGFactory(seed).stream("fixtures")
    stations = _stations(4, busy, t)
    uavs: list[sch.Uav] = []
    for i in range(n_uav):
        cls = _CLASSES[i % len(_CLASSES)]
        uid = f"{cls}-{i + 1:02d}"
        x, y = (float(v) for v in rng.uniform(500, 9500, 2))
        cap = _CAP[cls]
        soc = float(rng.uniform(0.15, 0.95)) * cap
        alive = not (failure and i == 2)
        route = [sch.Point(x=x + 300 * k, y=y + 200 * k, z=120) for k in range(1, 5)]
        uavs.append(
            sch.Uav(
                id=uid,
                uav_class=cls,
                pos=sch.Point(x=x, y=y, z=120.0 if alive else 0.0),
                heading_deg=float(rng.uniform(0, 360)),
                speed_mps=12.0 if alive else 0.0,
                soc_wh=soc,
                capacity_wh=cap,
                reserve_wh=0.25 * cap,
                soc_end_wh=max(0.0, soc - 0.2 * cap),
                mode="FAILED" if not alive else "TRANSIT",
                phase="travel",
                health=1.0 if alive else 0.0,
                alive=alive,
                connected=not (blackout and i % 3 == 0),
                grounded=False,
                rtb=soc < 0.3 * cap,
                current_task_id=f"T{i:03d}" if i < n_task else None,
                next_task_id=f"T{i + n_uav:03d}" if i + n_uav < n_task else None,
                next_charge_station=stations[i % len(stations)].id,
                next_charge_eta_s=t + float(rng.uniform(60, 1200)),
                route=route if alive else [],
                track=[sch.Point(x=x - 200 * k, y=y - 100 * k, z=120) for k in range(10, 0, -1)],
            )
        )
    tasks: list[sch.Task] = []
    for j in range(n_task):
        x, y = (float(v) for v in rng.uniform(300, 9700, 2))
        prio = int(rng.integers(1, 6))
        assigned = uavs[j % n_uav].id if n_uav and j % 5 != 4 else None
        if failure and n_uav > 2 and assigned == uavs[2].id:
            assigned = None
        tasks.append(
            sch.Task(
                id=f"T{j:03d}",
                type=_TYPES[j % len(_TYPES)],
                priority=prio,
                status="ASSIGNED" if assigned else "PENDING",
                pos=sch.Point(x=x, y=y),
                polygon=None,
                release_s=max(0.0, t - 600),
                soft_deadline_s=t + float(rng.uniform(-200, 2400)),
                hard_deadline_s=None,
                assigned_uav=assigned,
                eta_start_s=t + 300 if assigned else None,
                deadline_risk=("late", "at_risk", "none", "none", "none")[j % 5],
            )
        )
    # Alerts follow the fixture's own data, with the live session's rules and copy.
    book = AlertBook()
    if failure and n_uav > 2:
        book.raise_("uav_failure", uavs[2].id, t - 30)
    if blackout:
        book.raise_("comm_blackout", "BLK-01", t - 60)
    for u in uavs:
        if u.alive and (
            u.soc_wh - u.reserve_wh < RISK_MARGIN * u.capacity_wh
            or (u.soc_end_wh is not None and u.soc_end_wh < u.reserve_wh)
        ):
            state, action = reserve_text(
                u.soc_wh, u.reserve_wh, u.soc_end_wh, u.next_charge_station
            )
            book.raise_("reserve_risk", u.id, t - 10, state=state, action=action)
    for k in tasks:
        if k.priority >= CRITICAL and k.status == "PENDING":
            book.raise_("critical_unassigned", k.id, t - 5, at=met(k.release_s))
    alerts = book.listing()
    links = [(uavs[i].id, uavs[i + 1].id) for i in range(0, max(0, n_uav - 1), 2)]
    if blackout:
        links = links[: len(links) // 3]
    return sch.State(
        mode="fixture",
        run_id=None,
        scenario="fixture",
        algorithm="energy_aware_insertion",
        coordination_mode="hybrid",
        research=False,
        clock=sch.SimClock(
            t=t, duration_s=7200.0, playing=status == "live", speed=1.0, status=status
        ),
        updated_wall_s=WALL_T0 - wall_age_s,
        uavs=uavs,
        tasks=tasks,
        stations=stations,
        hazards=[
            sch.Hazard(id="FIRE-01", kind="fire", polygon=_circle(6200, 4800, 450), active=True),
            sch.Hazard(
                id="FLOOD-01",
                kind="flood",
                polygon=[(0, 0), (3000, 0), (2600, 1800), (0, 2200), (0, 0)],
                active=True,
            ),
            sch.Hazard(
                id="NFZ-01",
                kind="nfz",
                polygon=[(7000, 7000), (8000, 7000), (8000, 8000), (7000, 8000), (7000, 7000)],
                active=True,
            ),
        ],
        comm_links=links,
        groups=[
            sch.Group(
                uav_ids=sorted(u.id for u in uavs),
                mode="centralized",
                algorithm="energy_aware_insertion",
            )
        ],
        wind_mps=(4.0, -2.0),
        kpis={"pwc": 0.82, "critical_response_time_s": 210.0, "battery_depletion_events": 0.0},
        alerts=alerts,
        events=[
            sch.LogEvent(t=t - 5 * k, type="TASK_COMPLETE", data={"task": f"T{k:03d}"})
            for k in range(5)
        ],
        replans=[
            sch.ReplanDiff(
                t=t - 30,
                kind="FULL_OR_LOCAL",
                escalated=False,
                latency_s=0.8,
                reasons=["UAV_FAILURE"] if failure else ["BATCH"],
                changes=[
                    sch.PlanChange(
                        task_id="T002",
                        before=uavs[2].id if n_uav > 2 else None,
                        after=uavs[0].id if uavs else None,
                    )
                ],
                charge_changes=[
                    sch.ChargeChange(uav_id=u.id, before=stations[0].id, after=stations[1].id)
                    for u in uavs[:1]
                ],
            )
        ],
    )


def _circle(cx: float, cy: float, r: float, n: int = 24) -> list[tuple[float, float]]:
    pts = [
        (cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n))
        for k in range(n)
    ]
    return [*pts, pts[0]]


def _empty() -> sch.State:
    st = _state(0, 0, 0, t=0.0, status="paused")
    return st.model_copy(
        update={
            "stations": [],
            "hazards": [],
            "replans": [],
            "events": [],
            "kpis": {},
            "scenario": "",
        }
    )


FIXTURES: dict[str, Callable[[], sch.State]] = {
    "nominal": lambda: _state(1, 13, 40),
    "stress_40": lambda: _state(2, 40, 200),
    "stations_busy": lambda: _state(3, 13, 40, busy=True),
    "comm_blackout": lambda: _state(4, 13, 40, blackout=True),
    "uav_failure": lambda: _state(5, 13, 40, failure=True),
    "empty": _empty,
    "disconnected": lambda: _state(1, 13, 40, status="disconnected", wall_age_s=45.0),
}


def fixture(name: str) -> sch.State:
    try:
        return FIXTURES[name]()
    except KeyError:
        raise KeyError(name) from None


def served_fixture(name: str) -> sch.State:
    """``fixture(name)`` stamped with the current wall clock, keeping its data age (a
    disconnected fixture reads 45 s old, not months)."""
    st = fixture(name)
    return st.model_copy(update={"updated_wall_s": time.time() - (WALL_T0 - st.updated_wall_s)})


def fixture_world() -> sch.WorldStatic:
    rng = RNGFactory(7).stream("fixtures.world")
    blds = []
    for i in range(120):
        x, y = (float(v) for v in rng.uniform(1000, 9000, 2))
        w, h = (float(v) for v in rng.uniform(40, 160, 2))
        blds.append(
            sch.Building(
                id=f"B{i}",
                polygon=[(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)],
                height_m=float(rng.uniform(8, 80)),
                collapsed=i % 17 == 0,
            )
        )
    return sch.WorldStatic(size_m=SIZE, buildings=blds)
