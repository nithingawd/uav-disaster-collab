"""``PlanValidator`` checks on a ``Plan`` (PRD 8.4, 15).

Phase 4 checks the constraints that can be read from the plan itself:

1. **Capability and payload (8.4 c1, c2).** Every task step's UAV has the task's required
   capabilities and payload capacity.
2. **Single assignment (c3).** No task appears in the task steps of two UAVs.
3. **Energy (c4).** Every predicted SoC is at or above the battery floor plus the reserve
   policy's fixed part. A plan that ends in a forced return to a charger (listed in
   ``plan.meta["forced_charge"]``) is exempt.
4. **Hard deadlines (c5).** A task's last step ends by its hard deadline.
5. **Well-formed timing.** ETAs never go backwards, and every step that flies or holds
   somewhere has waypoints.

Phase 5 adds the full reserve walk (dynamic reserve and terminal reachability), station
capacity (c6) and relay windows (c8).
"""

from collections.abc import Collection
from dataclasses import dataclass

from uavsim.core.types import Plan
from uavsim.energy.battery import BatteryModel
from uavsim.energy.manager import EnergyManager
from uavsim.world.world import WorldSnapshot

_TOL_WH = 1e-6
_TOL_S = 1e-6
_TASK_STEPS = ("DO_TASK", "PICKUP", "DROP")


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
) -> list[PlanViolation]:
    """All violations in ``plan`` (empty if valid).

    Args:
        plan: Plan to check.
        snapshot: World state the plan was made for (UAV specs, tasks).
        energy: Energy manager (reserve policy and usable fraction).
        only: Check only these UAVs' plans (e.g. the ones replanned this round); the
            single-assignment rule always looks at the whole plan.
    """
    out: list[PlanViolation] = []
    forced = set(plan.meta.get("forced_charge", ()))
    owner: dict[str, str] = {}
    for uid in sorted(plan.uav_plans):
        up = plan.uav_plans[uid]
        for i, s in enumerate(up.steps):
            if s.kind in _TASK_STEPS and s.target_id:
                prev = owner.setdefault(s.target_id, uid)
                if prev != uid:
                    out.append(
                        PlanViolation(uid, i, "single_assignment", f"{s.target_id} also in {prev}")
                    )
    for uid in sorted(plan.uav_plans):
        if only is not None and uid not in only:
            continue
        up = plan.uav_plans[uid]
        uav = snapshot.uavs.get(uid)
        if uav is None:
            out.append(PlanViolation(uid, None, "unknown_uav", "not in snapshot"))
            continue
        spec = uav.spec
        bm = BatteryModel.from_spec(spec, energy.usable_fraction)
        floor = bm.floor_wh + energy.reserve.reserve_wh(bm, 0.0)
        last_end = -float("inf")
        task_end: dict[str, float] = {}
        for i, s in enumerate(up.steps):
            if s.eta_end < s.eta_start - _TOL_S or s.eta_start < last_end - _TOL_S:
                out.append(PlanViolation(uid, i, "timing", f"{s.eta_start} .. {s.eta_end}"))
            last_end = s.eta_end
            if not s.waypoints:
                out.append(PlanViolation(uid, i, "waypoints", f"{s.kind} has no waypoints"))
            if uid not in forced and s.soc_after_wh < floor - _TOL_WH:
                out.append(
                    PlanViolation(uid, i, "energy", f"SoC {s.soc_after_wh:.2f} < {floor:.2f} Wh")
                )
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
        for tid, end in task_end.items():
            hd = snapshot.tasks[tid].hard_deadline
            if hd is not None and end > hd + _TOL_S:
                out.append(
                    PlanViolation(uid, None, "hard_deadline", f"{tid} ends {end:.0f} > {hd:.0f}")
                )
    return out
