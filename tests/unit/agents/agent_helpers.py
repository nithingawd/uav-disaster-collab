"""Helpers for agent tests."""

from uavsim.core.types import PlanStep, UAVPlan, Vec3


def goto(eng, agent, goal: Vec3, t: float = 0.0, target: str | None = "X") -> PlanStep:
    path = eng.navigator.plan(agent.uav.pos, goal, agent.spec, t, agent.uav.payload_kg)
    assert path is not None
    return PlanStep("GOTO", target, path.waypoints, t, t + path.time_s, path.energy_wh, 0.0)


def plan(uid: str, *steps: PlanStep) -> UAVPlan:
    return UAVPlan(uid, tuple(steps))


def fly(agent, t0: float, max_s: float, dt: float = 1.0, until=None):
    """Step ``agent`` until it is idle (or ``until(agent)``); return the end time and samples."""
    t = t0
    samples = []
    while t < t0 + max_s:
        agent.step_dt(t, dt)
        t += dt
        samples.append(
            (t, agent.uav.pos, agent.uav.vel, agent.battery.soc_wh, agent.uav.mode, agent.speed)
        )
        if (until or (lambda a: a.idle))(agent):
            break
    return t, samples
