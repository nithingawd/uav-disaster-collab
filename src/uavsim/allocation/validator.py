"""``PlanValidator`` checks on a ``Plan`` (PRD 8.4, 15).

Every rule reads the plan's own predictions (waypoints, ETAs, predicted SoC):

1. **Capability and payload (c1, c2).** Every task step's UAV has the required
   capabilities and payload capacity. Along the plan, the payload carried (start payload,
   plus each ``PICKUP``, minus each ``DROP``) stays in ``[0, max_payload]``, and every
   ``DROP`` follows its ``PICKUP`` (or the UAV started loaded).
2. **Single assignment (c3).** No task appears in the task steps of two UAVs.
3. **Energy (c4).**
   - *SoC chain.* Each step's ``soc_after = soc_before - energy`` (the SoC before step 0 is
     the UAV's SoC when the plan starts now).
   - *Reserve walk.* After every step, the SoC is at or above ``battery floor + reserve``
     at the step's end point, with the reserve policy's home-energy term (dynamic reserve).
   - *Terminal.* After the last step, the UAV can still reach the cheapest online station
     with ``floor + reserve(0)`` left.
   A plan listed in ``plan.meta["forced_charge"]`` (a forced return) is exempt.
4. **Hard deadlines (c5).** A task's last step ends by its hard deadline.
5. **Station capacity (c6).** Charging intervals (a charge's own duration, ending at the
   step's ETA; waiting before it is queueing) never overlap more than ``slots`` times at a
   station, and swapped-out packs being recharged never exceed the station's inventory.
   Only plans made with a queue-aware energy policy promise this: the reactive and
   predictive policies ignore queues by design, and the station runtime queues their UAVs
   (ADR 0010). ``check_capacity`` defaults to ``energy.policy.uses_queues``. With
   ``only``, the other UAVs count through their station bookings and an overlap must
   involve one of the ``only`` plans.
6. **Airspace (c7).** With ``hazards`` given, no flown segment crosses a fire plume or an
   active no-fly zone (unbuffered; the planning buffer is a margin, not the constraint). A
   first segment that starts inside a hazard (an escape hop) is exempt.
7. **Relay windows (c8).** A ``RELAY`` task's step covers its whole time window.
8. **Charging.** A charge step lasts at least the CC-CV time from its start SoC to its end
   SoC at the station's power.
9. **Well-formed timing.** ETAs never go backwards, and every step that flies or holds
   somewhere has waypoints.

The energy checks allow ``energy_tol_frac`` of capacity (default 1%). The planner checks
the reserve at a station's position, while the plan's steps end on the UAV's pad up to a
few hundred metres away.
"""

from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from itertools import pairwise

from uavsim.core.types import Plan, PlanStep, TaskType, UAVPlan, UAVState, Vec3
from uavsim.energy.battery import BatteryModel
from uavsim.energy.manager import EnergyManager
from uavsim.world.hazards import HazardManager
from uavsim.world.world import WorldSnapshot

_TOL_S = 1e-6
_TASK_STEPS = ("DO_TASK", "PICKUP", "DROP")
_CHARGE_STEPS = ("CHARGE", "SWAP")


@dataclass(frozen=True)
class PlanViolation:
    """One broken constraint."""

    uav_id: str
    step: int | None
    rule: str
    detail: str


def validate_plan(
    plan: Plan,
    snapshot: WorldSnapshot,
    energy: EnergyManager,
    only: Collection[str] | None = None,
    hazards: HazardManager | None = None,
    check_capacity: bool | None = None,
    energy_tol_frac: float = 0.01,
) -> list[PlanViolation]:
    """All violations in ``plan`` (empty if valid).

    Args:
        plan: Plan to check.
        snapshot: World state the plan was made for (UAV specs and SoC, tasks).
        energy: Energy manager (reserve policy, usable fraction, stations, leg costs).
        only: Check only these UAVs' plans (e.g. the ones replanned this round). Single
            assignment and station capacity always look at the whole plan.
        hazards: Hazard state for the airspace rule (skipped when ``None``).
        check_capacity: Check station capacity (default: the energy policy is queue-aware).
        energy_tol_frac: Tolerance of the energy checks, as a fraction of capacity.
    """
    out: list[PlanViolation] = []
    forced = set(plan.meta.get("forced_charge", ()))
    _single_assignment(plan, out)
    cap_check = energy.policy.uses_queues if check_capacity is None else check_capacity
    if cap_check:
        _station_capacity(plan, snapshot, energy, out, only)
    for uid in sorted(plan.uav_plans):
        if only is not None and uid not in only:
            continue
        up = plan.uav_plans[uid]
        uav = snapshot.uavs.get(uid)
        if uav is None:
            out.append(PlanViolation(uid, None, "unknown_uav", "not in snapshot"))
            continue
        _timing_and_tasks(up, uav, snapshot, out)
        _payload(up, uav, snapshot, out)
        _charging(up, uav, snapshot, energy, out)
        if uid not in forced:
            fresh = bool(up.steps) and abs(up.steps[0].eta_start - snapshot.t) <= 1e-6
            _energy(up, uav, snapshot, energy, energy_tol_frac, fresh, out)
        if hazards is not None:
            _airspace(up, hazards, out)
    return out


# --------------------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------------------


def _single_assignment(plan: Plan, out: list[PlanViolation]) -> None:
    owner: dict[str, str] = {}
    for uid in sorted(plan.uav_plans):
        for i, s in enumerate(plan.uav_plans[uid].steps):
            if s.kind in _TASK_STEPS and s.target_id:
                prev = owner.setdefault(s.target_id, uid)
                if prev != uid:
                    out.append(
                        PlanViolation(uid, i, "single_assignment", f"{s.target_id} also in {prev}")
                    )


def _timing_and_tasks(
    up: UAVPlan, uav: UAVState, snapshot: WorldSnapshot, out: list[PlanViolation]
) -> None:
    uid, spec = up.uav_id, uav.spec
    last_end = -float("inf")
    task_end: dict[str, float] = {}
    task_steps: dict[str, list[PlanStep]] = defaultdict(list)
    for i, s in enumerate(up.steps):
        if s.eta_end < s.eta_start - _TOL_S or s.eta_start < last_end - _TOL_S:
            out.append(PlanViolation(uid, i, "timing", f"{s.eta_start} .. {s.eta_end}"))
        last_end = s.eta_end
        if not s.waypoints:
            out.append(PlanViolation(uid, i, "waypoints", f"{s.kind} has no waypoints"))
        if s.kind in _TASK_STEPS and s.target_id:
            task = snapshot.tasks.get(s.target_id)
            if task is None:
                out.append(PlanViolation(uid, i, "unknown_task", s.target_id))
                continue
            if not task.required_caps <= spec.capabilities:
                out.append(
                    PlanViolation(
                        uid, i, "capability", f"{task.id} needs {sorted(task.required_caps)}"
                    )
                )
            if task.payload_kg > spec.max_payload_kg:
                out.append(PlanViolation(uid, i, "payload", f"{task.id}: {task.payload_kg} kg"))
            task_end[task.id] = s.eta_end
            task_steps[task.id].append(s)
    for tid, end in task_end.items():
        task = snapshot.tasks[tid]
        hd = task.hard_deadline
        if hd is not None and end > hd + _TOL_S:
            out.append(
                PlanViolation(uid, None, "hard_deadline", f"{tid} ends {end:.0f} > {hd:.0f}")
            )
        if task.type == TaskType.RELAY and task.time_window is not None:
            w0, w1 = task.time_window
            st = task_steps[tid][0]
            if st.eta_start > w0 + 1.0 or st.eta_end < w1 - 1.0:
                out.append(
                    PlanViolation(
                        uid,
                        None,
                        "relay_window",
                        f"{tid} holds {st.eta_start:.0f}..{st.eta_end:.0f}, "
                        f"window {w0:.0f}..{w1:.0f}",
                    )
                )


def _payload(up: UAVPlan, uav: UAVState, snapshot: WorldSnapshot, out: list[PlanViolation]) -> None:
    load = uav.payload_kg
    picked: set[str] = set()
    for i, s in enumerate(up.steps):
        if s.kind not in ("PICKUP", "DROP") or not s.target_id:
            continue
        task = snapshot.tasks.get(s.target_id)
        if task is None:
            continue
        if s.kind == "PICKUP":
            load += task.payload_kg
            picked.add(task.id)
        else:
            if task.id not in picked and uav.payload_kg + 1e-9 < task.payload_kg:
                out.append(PlanViolation(up.uav_id, i, "payload", f"{task.id} dropped unpicked"))
            load -= task.payload_kg
        if load > uav.spec.max_payload_kg + 1e-9 or load < -1e-9:
            out.append(PlanViolation(up.uav_id, i, "payload", f"carrying {load:.2f} kg"))


def _end_point(s: PlanStep) -> Vec3 | None:
    return s.waypoints[-1] if s.waypoints else None


def _energy(
    up: UAVPlan,
    uav: UAVState,
    snapshot: WorldSnapshot,
    energy: EnergyManager,
    tol_frac: float,
    fresh: bool,
    out: list[PlanViolation],
) -> None:
    uid, spec = up.uav_id, uav.spec
    bm = BatteryModel.from_spec(spec, energy.usable_fraction)
    tol = tol_frac * bm.capacity_wh
    fixed = bm.floor_wh + energy.reserve.reserve_wh(bm, 0.0)
    payload = uav.payload_kg
    if fresh and up.steps:
        before = up.steps[0].soc_after_wh + up.steps[0].energy_wh
        if abs(before - uav.soc_wh) > tol:
            out.append(
                PlanViolation(uid, 0, "soc_chain", f"starts at {before:.1f}, UAV {uav.soc_wh:.1f}")
            )
    for i, (a, b) in enumerate(pairwise(up.steps), start=1):
        if abs(a.soc_after_wh - (b.soc_after_wh + b.energy_wh)) > tol:
            out.append(
                PlanViolation(
                    uid,
                    i,
                    "soc_chain",
                    f"{a.soc_after_wh:.1f} -> {b.soc_after_wh:.1f} with {b.energy_wh:.1f} Wh",
                )
            )
    for i, s in enumerate(up.steps):
        if s.kind in ("PICKUP", "DROP") and s.target_id and s.target_id in snapshot.tasks:
            kg = snapshot.tasks[s.target_id].payload_kg
            payload += kg if s.kind == "PICKUP" else -kg
        if s.soc_after_wh < fixed - tol:
            out.append(
                PlanViolation(uid, i, "energy", f"SoC {s.soc_after_wh:.2f} < {fixed:.2f} Wh")
            )
            continue
        if s.kind in _CHARGE_STEPS:
            continue  # landed at a station: the fixed part is the whole reserve
        end = _end_point(s)
        if end is None:
            continue
        need = energy.min_soc_wh(spec, max(payload, 0.0), end, s.eta_end)
        if s.soc_after_wh < need - tol:
            out.append(
                PlanViolation(uid, i, "reserve", f"SoC {s.soc_after_wh:.1f} < {need:.1f} Wh")
            )
    if up.steps:
        last = up.steps[-1]
        end = _end_point(last)
        if end is not None and last.kind not in _CHARGE_STEPS:
            sid, home = energy.home_cost(spec, max(payload, 0.0), end, last.eta_end)
            left = last.soc_after_wh - home.energy_wh
            if sid is None or left < fixed - tol:
                out.append(
                    PlanViolation(
                        uid, len(up.steps) - 1, "terminal", f"{left:.1f} Wh left at {sid}"
                    )
                )


def _charging(
    up: UAVPlan,
    uav: UAVState,
    snapshot: WorldSnapshot,
    energy: EnergyManager,
    out: list[PlanViolation],
) -> None:
    bm = BatteryModel.from_spec(uav.spec, energy.usable_fraction)
    for i, s in enumerate(up.steps):
        if s.kind != "CHARGE" or not s.target_id or s.target_id not in snapshot.stations:
            continue
        st = snapshot.stations[s.target_id]
        before = s.soc_after_wh + s.energy_wh
        need = bm.charge_time_s(before, s.soc_after_wh, st.charge_power_w)
        if s.eta_end - s.eta_start < need - 1.0:
            out.append(
                PlanViolation(
                    up.uav_id,
                    i,
                    "charge_time",
                    f"{s.eta_end - s.eta_start:.0f} s < {need:.0f} s to charge",
                )
            )


def _station_capacity(
    plan: Plan,
    snapshot: WorldSnapshot,
    energy: EnergyManager,
    out: list[PlanViolation],
    only: Collection[str] | None,
) -> None:
    slots: dict[str, list[tuple[float, float, str, int]]] = defaultdict(list)
    packs: dict[str, list[tuple[float, float, str, int]]] = defaultdict(list)
    # With ``only``, the other UAVs' stops are taken from the station bookings: that is the
    # table the new plans were made against, and a kept plan's predicted stop can be stale
    # (it queued, or a station change re-booked it). Without ``only``, every plan counts.
    if only is not None:
        for r in energy.stations.reservations():
            if r.uav_id in only or r.end <= snapshot.t or r.station_id not in snapshot.stations:
                continue
            slots[r.station_id].append((max(r.start, snapshot.t), r.end, r.uav_id, -1))
            if r.kind == "SWAP":
                packs[r.station_id].append((r.start, r.pack_ready or r.end, r.uav_id, -1))
    for uid in sorted(plan.uav_plans):
        uav = snapshot.uavs.get(uid)
        if uav is None or (only is not None and uid not in only):
            continue
        bm = BatteryModel.from_spec(uav.spec, energy.usable_fraction)
        for i, s in enumerate(plan.uav_plans[uid].steps):
            if s.kind not in _CHARGE_STEPS or not s.target_id:
                continue
            st = snapshot.stations.get(s.target_id)
            if st is None:
                continue
            before = s.soc_after_wh + s.energy_wh
            if s.kind == "SWAP":
                dur = st.swap_time_s or 0.0
                recharge = bm.charge_time_s(before, bm.capacity_wh, st.charge_power_w)
                start = s.eta_end - dur
                packs[st.id].append((start, start + dur + recharge, uid, i))
            else:
                dur = bm.charge_time_s(before, s.soc_after_wh, st.charge_power_w)
                start = s.eta_end - dur
            if dur > 0 and s.eta_end > snapshot.t:
                slots[st.id].append((max(start, snapshot.t), s.eta_end, uid, i))
    for sid, ivs in sorted(slots.items()):
        _overlap(ivs, snapshot.stations[sid].slots, sid, "station_capacity", out, only)
    for sid, ivs in sorted(packs.items()):
        _overlap(ivs, snapshot.stations[sid].batteries or 0, sid, "swap_inventory", out, only)


def _overlap(
    ivs: list[tuple[float, float, str, int]],
    limit: int,
    sid: str,
    rule: str,
    out: list[PlanViolation],
    only: Collection[str] | None,
) -> None:
    """Report the first interval start at which more than ``limit`` intervals overlap.

    With ``only``, an overlap counts only if one of its intervals belongs to those UAVs:
    plans kept from earlier rounds can go stale after a station outage or move, and that
    is not the new plans' fault.
    """
    for t0, *_ in sorted(ivs):
        live = [v for v in ivs if v[0] <= t0 + _TOL_S and t0 < v[1] - 1.0]
        if len(live) <= limit:
            continue
        if only is not None and not any(v[2] in only for v in live):
            continue
        who = next((v for v in live if only is None or v[2] in only), live[0])
        out.append(
            PlanViolation(who[2], who[3], rule, f"{sid}: {len(live)} > {limit} at t={t0:.0f}")
        )
        return


def _airspace(up: UAVPlan, hazards: HazardManager, out: list[PlanViolation]) -> None:
    first = True
    for i, s in enumerate(up.steps):
        for a, b in pairwise(s.waypoints):
            if first and hazards.is_blocked(a):
                first = False
                continue
            first = False
            if hazards.segment_blocked(a, b):
                out.append(PlanViolation(up.uav_id, i, "airspace", f"{s.kind} crosses a hazard"))
                break
        if s.waypoints:
            first = False
