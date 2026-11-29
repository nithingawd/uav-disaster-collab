"""Random static instances for the small-validation study (PRD 12, 14 Phase 5, 16 E7).

``small_instance(world, k)`` fills a freshly built world (normally
``scenarios/small_validation.yaml`` with ``configs/experiments/small_validation_gap.yaml``)
with instance ``k``:

- 8 to 12 tasks, all released at ``t = 0``, drawn from a fixed type mix: ASSESS 30%,
  SURVEY 20%, DELIVERY 20%, CONFIRM 15%, SAR 10%, RELAY 5%.
- Priorities are uniform on 1..5. Soft deadlines are 10 to 40 minutes. A DELIVERY gets a
  hard deadline 10 minutes after its soft one; a RELAY holds a 5 to 10 minute window
  starting 5 to 15 minutes in.
- Task points and polygons are uniform in the world (200 m margin), resampled while they
  touch a hazard grown by 150 m. A DELIVERY picks up at a random station.
- Each UAV starts landed at its base with a SoC uniform in [45%, 100%] of capacity.

Draws come from the run seed's ``small-instance-<k>`` stream, so instance ``k`` is the same
for every allocator.
"""

from uavsim.core.rng import RNGFactory
from uavsim.core.types import Task, TaskType, Vec3
from uavsim.scenario.loader import TaskSpec, task_from_spec
from uavsim.world.world import World

TYPE_MIX: tuple[tuple[TaskType, float], ...] = (
    (TaskType.ASSESS, 0.30),
    (TaskType.SURVEY, 0.20),
    (TaskType.DELIVERY, 0.20),
    (TaskType.CONFIRM, 0.15),
    (TaskType.SAR, 0.10),
    (TaskType.RELAY, 0.05),
)
_MARGIN_M = 200.0
_HAZARD_CLEAR_M = 150.0
_SOC_RANGE = (0.45, 1.0)


def small_instance(world: World, k: int, n_tasks: tuple[int, int] = (8, 12)) -> list[Task]:
    """Add instance ``k``'s tasks to ``world`` and set its UAVs' SoC; return the tasks.

    Call it before building a ``SimEngine`` on ``world`` (agents read the SoC then).
    """
    rng = RNGFactory(world.cfg.sim.seed).stream(f"small-instance-{k}")
    sx, sy = world.cfg.world.size_m
    stations = sorted(world.stations)
    types = [t for t, _ in TYPE_MIX]
    probs = [p for _, p in TYPE_MIX]

    def point() -> tuple[float, float]:
        for _ in range(200):
            x = float(rng.uniform(_MARGIN_M, sx - _MARGIN_M))
            y = float(rng.uniform(_MARGIN_M, sy - _MARGIN_M))
            if not world.hazards.is_blocked(Vec3(x, y, 60.0), _HAZARD_CLEAR_M):
                return round(x, 1), round(y, 1)
        raise RuntimeError("no hazard-free point found")  # pragma: no cover

    def square(side: float) -> list[tuple[float, float]]:
        for _ in range(200):
            cx, cy = point()
            h = side / 2.0
            corners = [(cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h)]
            if all(
                not world.hazards.is_blocked(Vec3(x, y, 60.0), _HAZARD_CLEAR_M)
                and _MARGIN_M / 2 <= x <= sx - _MARGIN_M / 2
                and _MARGIN_M / 2 <= y <= sy - _MARGIN_M / 2
                for x, y in corners
            ):
                return [(round(x, 1), round(y, 1)) for x, y in corners]
        raise RuntimeError("no hazard-free square found")  # pragma: no cover

    n = int(rng.integers(n_tasks[0], n_tasks[1] + 1))
    pos = {sid: st.pos for sid, st in world.stations.items()}
    out: list[Task] = []
    for i in range(n):
        tt = types[int(rng.choice(len(types), p=probs))]
        pr = int(rng.integers(1, 6))
        soft = float(round(rng.uniform(600.0, 2400.0)))
        tid = f"SV{k:02d}-{i:02d}"
        spec: TaskSpec
        if tt in (TaskType.SURVEY, TaskType.SAR):
            side = float(rng.uniform(150.0, 300.0)) if tt == TaskType.SURVEY else 150.0
            spec = TaskSpec(id=tid, type=tt, priority=pr, polygon=square(side), soft_deadline=soft)
        elif tt == TaskType.DELIVERY:
            x, y = point()
            spec = TaskSpec(
                id=tid,
                type=tt,
                priority=pr,
                pickup=stations[int(rng.integers(len(stations)))],
                drop=(x, y, 0.0),
                payload_kg=round(float(rng.uniform(0.5, 4.0)), 2),
                soft_deadline=soft,
                hard_deadline=soft + 600.0,
            )
        elif tt == TaskType.RELAY:
            x, y = point()
            w0 = float(round(rng.uniform(300.0, 900.0)))
            w1 = w0 + float(round(rng.uniform(300.0, 600.0)))
            spec = TaskSpec(id=tid, type=tt, priority=pr, pos=(x, y, 90.0), window=(w0, w1))
        else:
            x, y = point()
            spec = TaskSpec(id=tid, type=tt, priority=pr, pos=(x, y, 30.0), soft_deadline=soft)
        task = task_from_spec(spec, pos)
        world.add_task(task)
        out.append(task)
    for uid in sorted(world.uavs):
        u = world.uavs[uid]
        u.soc_wh = u.spec.battery_wh * float(rng.uniform(*_SOC_RANGE))
    return out
