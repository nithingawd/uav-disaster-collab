"""Local safety reflexes that override the plan (PRD 9.9).

- **Emergency return.** If ``SoC - E_home * emergency_factor < E_res``, the agent aborts its
  plan and flies to the online station that is cheapest to reach by a planned path, then
  charges (or swaps). If no online station is within reach, it lands at an offline one and
  waits. If none at all is within reach, it makes an emergency landing on open ground.
  - ``E_home`` is the fast Cost Oracle energy to that station's pad.
  - ``E_res = floor + reserve(0)``: the battery floor plus the reserve policy's fixed part.
    This is 20% of capacity for ``static``, and the 5% margin for ``dynamic``.
  - The dynamic policy's ``1.3 * E_home`` term is what the planner keeps. The reflex fires
    below ``1.2 * E_home``, so it does not fire on a plan that is going as predicted.
  - The check runs every ``agents.reflex_period_s``.
  - Extension (ADR 0009): a UAV already flying to a charger is re-checked against its
    remaining route. If the route needs more than the usable energy left, the return is
    redone (a nearer station, or a landing).
- **Collision avoidance.** For each pair of airborne UAVs, the closest point of approach over
  the next ``avoid_lookahead_s`` is computed from their current velocities. If it is below
  ``routing.min_separation_m``, the UAV with the lower id steps ``avoid_step_m``
  vertically away from the other: it climbs if it is level with or above the other and
  descends if it is below (ADR 0010; climbing regardless flew a UAV taking off into one
  landing above it). If that direction enters a hazard or a building, it tries the other
  one. The offset is held for ``avoid_hold_s`` after the last conflict, then removed.
  If the other UAV's current leg is vertical and moves toward the avoiding one, it holds
  that leg for the same time (ADR 0017), unless the avoiding UAV had to step toward it
  (ADR 0018).
- **Lost link.** A UAV with no path to a ground station keeps executing its plan for
  ``coordination.lost_link_timeout_s``.
  - After the timeout, a UAV that is working on a task finishes that step and then returns.
  - A UAV in transit returns at once. A landed UAV stays where it is.
  - Phase 6 adds local CBBA between the disconnected UAVs as the first option.
"""

import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from uavsim.agents.uav_agent import EventSink, UAVAgent
from uavsim.core.config import Config
from uavsim.core.types import PlanStep, UAVPlan, Vec3
from uavsim.cost.oracle import CostOracle
from uavsim.energy.manager import EnergyManager
from uavsim.energy.stations import StationRuntime
from uavsim.routing.base import Path
from uavsim.routing.navigator import Navigator
from uavsim.world.hazards import HazardManager


@dataclass
class ReflexContext:
    """Services the reflexes use.

    ``station_ok(id)`` is False for a station that cannot be used now, for example one
    swallowed by a fire. Being offline is tracked separately: a UAV may still land at an
    offline station and wait there.
    """

    cfg: Config
    navigator: Navigator
    oracle: CostOracle
    energy: EnergyManager
    stations: StationRuntime
    hazards: HazardManager
    emit: EventSink
    station_ok: Callable[[str], bool] = lambda _sid: True


# --- emergency return -------------------------------------------------------------------

_ROUTE_MARGIN = 1.1  # wind and turns on the remaining route of a return


def reserve_floor_wh(agent: UAVAgent, energy: EnergyManager) -> float:
    """``E_res`` of the emergency rule: battery floor plus the reserve's fixed part."""
    bm = agent.battery.model
    return bm.floor_wh + energy.reserve.reserve_wh(bm, 0.0)


def home_options(
    agent: UAVAgent, rc: ReflexContext, t: float, include_offline: bool = False
) -> list[tuple[float, str, Vec3]]:
    """``(fast energy_wh, station_id, pad)`` per usable station, cheapest first.

    Only online stations unless ``include_offline``.
    """
    out: list[tuple[float, str, Vec3]] = []
    for sid in rc.stations.station_ids():
        st = rc.stations.station(sid)
        if not rc.station_ok(sid) or (not st.online and not include_offline):
            continue
        pad = rc.navigator.pad(agent.id, st)
        est = rc.oracle.fast(agent.spec, agent.uav.pos, pad, t, agent.uav.payload_kg)
        if est.feasible:
            out.append((est.energy_wh, sid, pad))
    out.sort()
    return out


def needs_emergency_return(agent: UAVAgent, rc: ReflexContext, t: float) -> bool:
    """True if the emergency-return rule (PRD 9.9) fires for ``agent`` now."""
    if not agent.alive or not agent.airborne or agent.rtb or agent.heading_to_charge():
        return False
    opts = home_options(agent, rc, t)
    if not opts:
        return True
    e_home = opts[0][0]
    factor = rc.cfg.agents.emergency_factor
    return agent.battery.soc_wh - factor * e_home < reserve_floor_wh(agent, rc.energy)


def route_energy_wh(agent: UAVAgent) -> float:
    """Energy to fly the rest of the current step's route at cruise (still air) plus a 10%
    margin. Used to check that a UAV heading to a charger will get there."""
    pts = [agent.uav.pos, *agent.route]
    length = sum(math.dist(a, b) for a, b in itertools.pairwise(pts))
    spec = agent.spec
    p = agent.ctx.model.power(spec, spec.cruise_speed, 0.0, agent.uav.payload_kg, False)
    per_m = agent.battery.model.draw_wh(p, 1.0) / spec.cruise_speed
    return _ROUTE_MARGIN * length * per_m


def return_to_station(agent: UAVAgent, rc: ReflexContext, t: float, reason: str) -> bool:
    """Abort the plan and fly to a station, then charge there (or swap).

    Every usable station gets a planned path. The choice, in order:
    1. the online station whose path needs the least energy, if it is within the usable
       energy left;
    2. otherwise an offline station within reach: the UAV lands there and waits;
    3. otherwise an emergency landing on the nearest open ground (``emergency_land``).

    Returns False only if even the landing is impossible.
    """
    agent.absorb_offset()
    usable = agent.battery.soc_wh - agent.battery.model.floor_wh
    found: list[tuple[int, float, str, Vec3, Path]] = []
    for _, sid, pad in home_options(agent, rc, t, include_offline=True):
        path = rc.navigator.plan(agent.uav.pos, pad, agent.spec, t, agent.uav.payload_kg)
        if path is None or not path.feasible or path.energy_wh * _ROUTE_MARGIN > usable:
            continue
        tier = 0 if rc.stations.station(sid).online else 1
        found.append((tier, path.energy_wh, sid, pad, path))
    if not found:
        return emergency_land(agent, rc, t, reason)
    _, e_wh, sid, pad, path = min(found, key=lambda f: (f[0], f[1], f[2]))
    cap = agent.battery.model.capacity_wh
    kind: Literal["SWAP", "CHARGE"] = "SWAP" if rc.stations.can_swap(sid) else "CHARGE"
    arrive = t + path.time_s
    soc_arrive = agent.battery.soc_wh - path.energy_wh
    plan = UAVPlan(
        agent.id,
        (
            PlanStep("GOTO", sid, path.waypoints, t, arrive, path.energy_wh, soc_arrive),
            PlanStep(kind, sid, (pad,), arrive, arrive, 0.0, cap),
        ),
    )
    agent.dispatch(plan, t, rtb=True)
    rc.emit(
        t,
        "EMERGENCY_RETURN" if reason == "emergency" else "LOST_LINK_RETURN",
        {
            "uav": agent.id,
            "station": sid,
            "soc_wh": agent.battery.soc_wh,
            "path_energy_wh": e_wh,
            "reason": reason,
        },
    )
    if reason == "emergency":
        agent.stats.emergency_returns += 1
    else:
        agent.stats.lost_link_returns += 1
    return True


def emergency_land(agent: UAVAgent, rc: ReflexContext, t: float, reason: str) -> bool:
    """Land on the nearest open ground (street or park, clear of hazards and floods).

    This is the last resort when no station can be reached on the energy left. The UAV
    then stays landed for the rest of the run, and the landing is counted
    (``emergency_landings``).
    """
    buf = rc.cfg.routing.hazard_buffer_m
    p = agent.uav.pos

    def unsafe(q: Vec3) -> bool:
        return rc.hazards.is_blocked(q, buf) or rc.hazards.is_flooded(q)

    spot = rc.navigator.landing_point(p, unsafe)
    path = None
    if spot is not None:
        path = rc.navigator.plan(p, spot, agent.spec, t, agent.uav.payload_kg)
    if path is None or spot is None:
        # Last resort: straight down. Only buildings forbid it: a landing in a hazard's
        # buffer (or even under a growing plume) beats hovering until the pack is empty
        # (ADR 0010); the event says so.
        below = Vec3(p.x, p.y, 0.0)
        if not rc.navigator.grid.map.segment_clear(p, below):
            rc.emit(t, "RETURN_FAILED", {"uav": agent.id, "reason": reason})
            return False
        if unsafe(below):
            reason = f"{reason}_unsafe_spot"
        spot = below
        path = rc.navigator.planner.evaluate([p, below], agent.spec, agent.uav.payload_kg, t)
    arrive = t + path.time_s
    plan = UAVPlan(
        agent.id,
        (
            PlanStep(
                "GOTO",
                "LAND",
                path.waypoints,
                t,
                arrive,
                path.energy_wh,
                agent.battery.soc_wh - path.energy_wh,
            ),
        ),
    )
    agent.dispatch(plan, t, rtb=True)
    agent.stats.emergency_landings += 1
    rc.emit(
        t,
        "EMERGENCY_LANDING",
        {"uav": agent.id, "soc_wh": agent.battery.soc_wh, "at": list(spot), "reason": reason},
    )
    return True


ESCAPE_MAX_M = 1200.0
_ESCAPE_STEP_M = 25.0
_ESCAPE_DIRECTIONS = 16


def escape_hazard(agent: UAVAgent, rc: ReflexContext, t: float) -> bool:
    """Fly straight out of a hazard (ADR 0010).

    For an airborne UAV inside a fire plume or an active NFZ with no step to execute: nothing can be
    planned from inside a blocked voxel once the hazard is wider than the navigator's
    escape radius. The UAV flies straight, at its altitude, to the nearest point (16
    directions, 25 m rings, up to ``ESCAPE_MAX_M``) that is clear of the hazards grown by
    the planning buffer plus one ring and has no building in the way. It is then
    available to the allocator again.
    """
    p = agent.uav.pos
    if not agent.alive or not agent.airborne or agent.step is not None:
        return False  # a finished plan stays on the agent: only a step to execute counts
    if not rc.hazards.is_blocked(p):
        return False
    buf = rc.cfg.routing.hazard_buffer_m + _ESCAPE_STEP_M
    sx, sy = rc.cfg.world.size_m
    target: Vec3 | None = None
    r = _ESCAPE_STEP_M
    while target is None and r <= ESCAPE_MAX_M + 1e-9:
        for k in range(_ESCAPE_DIRECTIONS):
            ang = 2.0 * math.pi * k / _ESCAPE_DIRECTIONS
            q = Vec3(p.x + r * math.cos(ang), p.y + r * math.sin(ang), p.z)
            if not (0.0 <= q.x <= sx and 0.0 <= q.y <= sy):
                continue
            if rc.hazards.is_blocked(q, buf) or not rc.navigator.grid.map.segment_clear(p, q):
                continue
            target = q
            break
        r += _ESCAPE_STEP_M
    if target is None:
        rc.emit(t, "ESCAPE_FAILED", {"uav": agent.id})
        return False
    path = rc.navigator.planner.evaluate([p, target], agent.spec, agent.uav.payload_kg, t)
    plan = UAVPlan(
        agent.id,
        (
            PlanStep(
                "GOTO",
                "ESCAPE",
                path.waypoints,
                t,
                t + path.time_s,
                path.energy_wh,
                agent.battery.soc_wh - path.energy_wh,
            ),
        ),
    )
    agent.dispatch(plan, t)
    rc.emit(t, "ESCAPE", {"uav": agent.id, "to": list(target)})
    return True


LAND_BACK_MAX_ALT_M = 10.0
"""A UAV this low that loses its route has just lifted off: it lands straight back."""


def land_back(agent: UAVAgent, rc: ReflexContext, t: float) -> bool:
    """Land straight down after a route abort right after take-off (ADR 0010).

    A UAV that lifts off from a pad that a fire has reached would otherwise hover inside
    the fire with no plan: nothing can plan a way out from there. Landing back puts it on
    the ground (no incursion, no energy use) until a later round can plan it out.
    """
    p = agent.uav.pos
    if not agent.alive or not agent.airborne or p.z > LAND_BACK_MAX_ALT_M:
        return False
    below = Vec3(p.x, p.y, 0.0)
    if not rc.navigator.grid.map.segment_clear(p, below):
        return False
    path = rc.navigator.planner.evaluate([p, below], agent.spec, agent.uav.payload_kg, t)
    plan = UAVPlan(
        agent.id,
        (
            PlanStep(
                "GOTO",
                "LAND",
                path.waypoints,
                t,
                t + path.time_s,
                path.energy_wh,
                agent.battery.soc_wh - path.energy_wh,
            ),
        ),
    )
    agent.dispatch(plan, t, rtb=True)
    rc.emit(t, "LAND_BACK", {"uav": agent.id, "at": list(below)})
    return True


def emergency_return(agent: UAVAgent, rc: ReflexContext, t: float) -> bool:
    """Run the energy reflexes; True if one fired.

    - PRD 9.9: the emergency return, for a UAV that is not already heading to a charger.
    - Extension (ADR 0009): a UAV heading to a charger whose remaining route needs more
      than its usable energy lands at once.
    """
    if not agent.alive or not agent.airborne:
        return False
    if needs_emergency_return(agent, rc, t):
        return return_to_station(agent, rc, t, "emergency")
    s = agent.step
    if (
        agent.heading_to_charge()
        and s is not None
        and s.kind == "GOTO"
        and agent.battery.soc_wh - route_energy_wh(agent) < agent.battery.model.floor_wh
    ):
        if agent.rtb:  # the return already took the best station: land instead
            return emergency_land(agent, rc, t, "emergency")
        return return_to_station(agent, rc, t, "emergency")
    return False


# --- collision avoidance ----------------------------------------------------------------


def closest_approach(
    p1: Vec3, v1: Vec3, p2: Vec3, v2: Vec3, horizon_s: float
) -> tuple[float, float]:
    """``(min_distance, t)`` of two constant-velocity points over ``[0, horizon_s]``."""
    dp = (p2.x - p1.x, p2.y - p1.y, p2.z - p1.z)
    dv = (v2.x - v1.x, v2.y - v1.y, v2.z - v1.z)
    vv = dv[0] ** 2 + dv[1] ** 2 + dv[2] ** 2
    tc = 0.0 if vv < 1e-12 else -(dp[0] * dv[0] + dp[1] * dv[1] + dp[2] * dv[2]) / vv
    tc = min(max(tc, 0.0), horizon_s)
    d = math.sqrt(sum((dp[i] + dv[i] * tc) ** 2 for i in range(3)))
    return d, tc


_TRACK_STEP_S = 1.0


def _following_route(a: UAVAgent) -> bool:
    return a.phase == "travel" and bool(a.route)


def predict_track(a: UAVAgent, horizon_s: float, step_s: float = _TRACK_STEP_S) -> list[Vec3]:
    """Positions of ``a`` at ``0, step_s, …`` up to ``horizon_s`` (ADR 0015).

    A UAV flying a route is predicted along its remaining waypoints: horizontal legs at
    its airspeed (slowed to the climb rate on steep legs, wind ignored) and vertical legs
    at the climb rate, plus its current avoidance offset. Any other UAV (hovering, working
    on a task, sweeping) keeps its current velocity.
    """
    n = max(1, math.ceil(horizon_s / step_s - 1e-9))
    p0 = a.uav.pos
    if not _following_route(a):
        v = a.uav.vel
        return [
            Vec3(p0.x + v.x * k * step_s, p0.y + v.y * k * step_s, p0.z + v.z * k * step_s)
            for k in range(n + 1)
        ]
    off = p0.z - a.path_pos.z
    climb = a.spec.climb_rate
    cur = a.path_pos
    route = list(a.route)
    out = [p0]
    for _ in range(n):
        rem = step_s
        while rem > 1e-9 and route:
            b = route[0]
            dh = math.hypot(b.x - cur.x, b.y - cur.y)
            dz = b.z - cur.z
            if dh < 1e-3 and abs(dz) < 1e-3:
                cur = route.pop(0)
                continue
            if dh < 1e-3:
                if a.holds_vertical_leg():  # avoiding, or held by a conflict (ADR 0017)
                    break
                seg_t = abs(dz) / climb
            else:
                hs = a.airspeed if abs(dz) < 1e-6 else min(a.airspeed, climb * dh / abs(dz))
                seg_t = dh / max(hs, 1e-3)
            if seg_t <= rem:
                cur = route.pop(0)
                rem -= seg_t
            else:
                f = rem / seg_t
                cur = Vec3(cur.x + (b.x - cur.x) * f, cur.y + (b.y - cur.y) * f, cur.z + dz * f)
                rem = 0.0
        out.append(Vec3(cur.x, cur.y, cur.z + off))
    return out


def track_approach(ta: Sequence[Vec3], tb: Sequence[Vec3], step_s: float) -> tuple[float, float]:
    """``(min_distance, t)`` of two piecewise-linear tracks sampled every ``step_s``."""
    best, best_t = math.inf, 0.0
    for k in range(min(len(ta), len(tb)) - 1):
        a0, a1, b0, b1 = ta[k], ta[k + 1], tb[k], tb[k + 1]
        va = Vec3((a1.x - a0.x) / step_s, (a1.y - a0.y) / step_s, (a1.z - a0.z) / step_s)
        vb = Vec3((b1.x - b0.x) / step_s, (b1.y - b0.y) / step_s, (b1.z - b0.z) / step_s)
        d, tc = closest_approach(a0, va, b0, vb, step_s)
        if d < best:
            best, best_t = d, k * step_s + tc
    return best, best_t


def _reach_speed(a: UAVAgent) -> float:
    s = _speed(a)
    return max(s, a.airspeed) if _following_route(a) else s


def avoid_collisions(
    agents: Sequence[UAVAgent], rc: ReflexContext, t: float
) -> list[tuple[str, str, float]]:
    """Apply the lower-id-climbs rule; return the ``(climber, other, cpa_m)`` conflicts.

    ``agents`` must be in id order (deterministic).
    """
    acfg = rc.cfg.agents
    sep = rc.cfg.routing.min_separation_m
    live = [a for a in agents if a.alive and a.airborne]
    conflicts: list[tuple[str, str, float]] = []
    tracks: dict[str, list[Vec3]] = {}

    def track(x: UAVAgent) -> list[Vec3]:
        if x.id not in tracks:
            tracks[x.id] = predict_track(x, acfg.avoid_lookahead_s)
        return tracks[x.id]

    for i, a in enumerate(live):
        for b in live[i + 1 :]:
            pa, pb = a.uav.pos, b.uav.pos
            reach = sep + acfg.avoid_lookahead_s * (_reach_speed(a) + _reach_speed(b))
            if abs(pa.x - pb.x) > reach or abs(pa.y - pb.y) > reach or abs(pa.z - pb.z) > reach:
                continue
            d, _ = track_approach(track(a), track(b), _TRACK_STEP_S)
            if d >= sep:
                continue
            low = a if a.id < b.id else b
            other = b if low is a else a
            _step_aside(low, other, rc, t)
            if _stepping_away(low, other) and _closing_vertically(other, low):
                other.set_vertical_hold(t + acfg.avoid_hold_s)
            conflicts.append((low.id, other.id, d))
    for a in live:
        if a.z_off_target != 0.0 and t > a.avoid_until:
            a.set_avoidance(0.0, -math.inf)
        if a.vertical_hold_until > -math.inf and t > a.vertical_hold_until:
            a.set_vertical_hold(-math.inf)
    return conflicts


def _stepping_away(a: UAVAgent, other: UAVAgent) -> bool:
    """True if ``a``'s avoidance offset points away from ``other`` (ADR 0018).

    When the away direction is blocked, ``_step_aside`` steps toward the other UAV. Holding
    the other UAV's vertical leg would then keep it in the band the offset leads into.
    """
    return a.z_off_target * (a.uav.pos.z - other.uav.pos.z) > 0.0


def _closing_vertically(a: UAVAgent, other: UAVAgent) -> bool:
    """True if ``a`` is on a vertical leg (take-off, landing, band change) toward ``other``.

    The avoiding UAV only moves vertically, so it cannot get away from one that climbs or
    descends onto it along the same column (ADR 0017).
    """
    if not _following_route(a):
        return False
    b, p = a.route[0], a.path_pos
    if math.hypot(b.x - p.x, b.y - p.y) >= 1e-3:
        return False
    return (b.z - p.z) * (other.uav.pos.z - a.uav.pos.z) > 0.0


def _speed(a: UAVAgent) -> float:
    v = a.uav.vel
    return math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)


def _step_aside(agent: UAVAgent, other: UAVAgent, rc: ReflexContext, t: float) -> None:
    acfg = rc.cfg.agents
    hold = t + acfg.avoid_hold_s
    if agent.z_off_target != 0.0:  # already avoiding: keep the offset longer
        agent.set_avoidance(agent.z_off_target, hold)
        return
    p = agent.uav.pos
    away = 1.0 if p.z >= other.uav.pos.z else -1.0
    for sign in (away, -away):
        q = Vec3(p.x, p.y, p.z + sign * acfg.avoid_step_m)
        if q.z <= 0 or rc.hazards.is_blocked(q):
            continue
        if sign < 0 and rc.navigator.grid.map.is_occupied(q):
            continue
        agent.set_avoidance(sign * acfg.avoid_step_m, hold)
        return


# --- lost link ----------------------------------------------------------------------------


def lost_link(agent: UAVAgent, connected: bool, rc: ReflexContext, t: float) -> None:
    """Track link state and apply the lost-link behaviour after the timeout."""
    if connected or not agent.alive:
        agent.disconnected_since = None
        return
    if agent.disconnected_since is None:
        agent.disconnected_since = t
        return
    if t - agent.disconnected_since < rc.cfg.coordination.lost_link_timeout_s:
        return
    if agent.rtb or agent.heading_to_charge() or agent.return_after_step:
        return
    if not agent.airborne and agent.step is None:
        return
    s = agent.step
    working = s is not None and s.kind in ("DO_TASK", "PICKUP", "DROP") and agent.phase != "travel"
    sweeping = agent.action is not None and agent.action.airspeed is not None
    if working or sweeping:
        agent.return_after_step = True
        rc.emit(t, "LOST_LINK", {"uav": agent.id, "action": "finish_step_then_return"})
        return
    rc.emit(t, "LOST_LINK", {"uav": agent.id, "action": "return"})
    return_to_station(agent, rc, t, "lost_link")
