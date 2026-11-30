"""Relay planning (PRD 9.7, 10.8; ADR 0013 D9).

The GCS predicts where each UAV will be over the next ``relay_horizon_s``, every
``relay_sample_s``, by following its dispatched plan. At each sample it builds the comm
graph those positions would give, with the blackouts in force at that time.

- **Disconnected clusters.** An isolated component (no path to a station) is tracked
  across consecutive samples while its members overlap. A track lasting at least
  ``disconnection_threshold_s`` is a ``RelayNeed``.
- **Relay point.** At the track's middle sample, the anchor is the node nearest to the
  cluster's centroid that is still linked: an online station outside every blackout, or
  a GCS-connected UAV. The relay point ``p*`` is the point on the segment from the centroid
  to the anchor that minimises ``max(d(p, centroid), d(p, anchor))`` (a geometric Steiner
  approximation), subject to these constraints:
  - ``p*`` can link to some member (within ``min(relay range, member range)``);
  - ``p*`` can link to the anchor: within ``gcs_range_m`` of a station and outside the
    blackout, or within ``min(relay range, anchor range)`` of a UAV;
  - ``p*`` is free (``free(p)``: not in a building, hazard or no-fly zone).
  It sits at ``relay_altitude_m``. The comm model has no line-of-sight term, so a
  line-of-sight check against buildings would reject relays the simulated radio accepts.
  Only the relay's own position is checked (ADR 0013).
- **Relay tasks.** Each need becomes implicit RELAY tasks ``IREL-NNN`` at ``p*``
  (priority ``relay_priority``, capability ``comm_relay``). The window is the predicted
  interval, split into shifts of at most ``relay_shift_s``, because a single hold longer
  than a relay UAV's endurance cannot be served (ADR 0010 Q1). A shift that overlaps an
  existing implicit relay within ``relay_dedup_m`` is not created again. The tasks then go
  through normal allocation. A disconnection still under way at the horizon, inside a
  blackout with a known end, lasts until that end. Open relay positions are capped at the
  number of live relay UAVs. The first shift opens no earlier than the nearest relay
  UAV can arrive (its planned, hazard-aware flight time plus a takeoff margin): a relay
  that arrives after its window opens is infeasible.
"""

import dataclasses
import itertools
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

import networkx as nx

from uavsim.coordination.modes import IMPLICIT_PREFIX
from uavsim.core.config import Config
from uavsim.core.geometry import dist3, point_in_polygon
from uavsim.core.types import (
    Capability,
    ChargingStation,
    Task,
    TaskStatus,
    TaskType,
    UAVPlan,
    UAVSpec,
    UAVState,
    Vec3,
)
from uavsim.world.comm import CommModel

_CANDIDATES = 50
_MIN_SHIFT_S = 60.0
_LEAD_MARGIN_S = 120.0
"""Takeoff and climb allowance before a relay window may open."""

Samples = list[tuple[float, dict[str, Vec3]]]


def _along(points: Sequence[Vec3], frac: float) -> Vec3:
    """Point at ``frac`` (0..1) of the polyline's length."""
    if len(points) == 1:
        return points[0]
    seg = [dist3(a, b) for a, b in itertools.pairwise(points)]
    total = sum(seg)
    if total <= 0:
        return points[-1]
    goal = max(0.0, min(1.0, frac)) * total
    for (a, b), d in zip(itertools.pairwise(points), seg, strict=True):
        if goal <= d and d > 0:
            s = goal / d
            return Vec3(a.x + s * (b.x - a.x), a.y + s * (b.y - a.y), a.z + s * (b.z - a.z))
        goal -= d
    return points[-1]


def _position(plan: UAVPlan | None, start: Vec3, t: float) -> Vec3:
    """Predicted position at ``t`` following ``plan`` from ``start``."""
    pos = start
    if plan is None:
        return pos
    for s in plan.steps:
        pts = [pos, *s.waypoints]
        if t < s.eta_start:
            return pos
        if t < s.eta_end and s.eta_end > s.eta_start:
            return _along(pts, (t - s.eta_start) / (s.eta_end - s.eta_start))
        pos = pts[-1]
    return pos


def predict_positions(
    plans: Mapping[str, UAVPlan],
    uavs: Mapping[str, UAVState],
    t: float,
    horizon_s: float,
    sample_s: float,
) -> Samples:
    """``[(t_k, {uav: position})]`` for ``t_k = t, t + sample_s, ..., t + horizon_s``."""
    n = math.floor(horizon_s / sample_s + 1e-9)
    out: Samples = []
    for k in range(n + 1):
        tk = t + k * sample_s
        out.append(
            (tk, {uid: _position(plans.get(uid), uavs[uid].pos, tk) for uid in sorted(uavs)})
        )
    return out


@dataclass(frozen=True)
class RelayNeed:
    """A cluster predicted to lose its GCS link for a while."""

    members: frozenset[str]
    t_start: float
    t_end: float
    centroid: Vec3
    anchor: Vec3
    anchor_kind: Literal["station", "uav"]
    member_pos: Mapping[str, Vec3] = field(default_factory=dict)
    anchor_range_m: float = 0.0
    """Comm range of an anchor UAV (0 for a station)."""


def _graph(
    comm: CommModel,
    t: float,
    uavs: Mapping[str, UAVState],
    pos: Mapping[str, Vec3],
    stations: Sequence[ChargingStation],
) -> "nx.Graph[str]":
    moved = [dataclasses.replace(u, pos=pos[uid]) for uid, u in uavs.items()]
    return comm.build_graph(t, moved, [s for s in stations if s.online])


def disconnections(
    samples: Samples,
    uavs: Mapping[str, UAVState],
    comm: CommModel,
    stations: Sequence[ChargingStation],
    threshold_s: float,
) -> list[RelayNeed]:
    """Clusters isolated for at least ``threshold_s`` over the predicted samples."""
    if not samples:
        return []
    step = samples[1][0] - samples[0][0] if len(samples) > 1 else 0.0
    live = {u: s for u, s in uavs.items() if s.mode != "FAILED"}
    # track: members, first sample index, last sample index
    tracks: list[tuple[set[str], int, int]] = []
    open_: list[int] = []
    graphs: list[nx.Graph[str]] = []
    for k, (tk, pos) in enumerate(samples):
        g = _graph(comm, tk, live, pos, stations)
        graphs.append(g)
        comps = [
            {n for n in c if g.nodes[n].get("kind") == "uav"}
            for c in nx.connected_components(g)
            if not any(g.nodes[n].get("kind") == "station" for n in c)
        ]
        still: list[int] = []
        for comp in sorted(comps, key=min):
            hit = next((i for i in open_ if tracks[i][0] & comp and i not in still), None)
            if hit is None:
                tracks.append((set(comp), k, k))
                still.append(len(tracks) - 1)
            else:
                m, k0, _ = tracks[hit]
                tracks[hit] = (m | comp, k0, k)
                still.append(hit)
        open_ = still
    out: list[RelayNeed] = []
    last = len(samples) - 1
    for members, k0, k1 in tracks:
        t0, t1 = samples[k0][0], samples[k1][0] + step
        if k1 == last:
            t1 = max(t1, _blackout_end(comm, samples[last], members))
        if t1 - t0 < threshold_s - 1e-9:
            continue
        km = (k0 + k1) // 2
        need = _need(members, t0, t1, samples[km], graphs[km], live, comm, stations)
        if need is not None:
            out.append(need)
    return out


def _blackout_end(
    comm: CommModel, sample: tuple[float, dict[str, Vec3]], members: set[str]
) -> float:
    """Latest known end of an active blackout holding a member (``-inf`` if none): a
    disconnection still going at the horizon lasts at least that long."""
    tk, pos = sample
    ends = [
        b.t_end
        for b in comm.blackouts
        if b.t_end is not None
        and b.active(tk)
        and any(point_in_polygon(pos[u], b.polygon) for u in members)
    ]
    return max(ends, default=-math.inf)


def _need(
    members: set[str],
    t0: float,
    t1: float,
    sample: tuple[float, dict[str, Vec3]],
    g: "nx.Graph[str]",
    uavs: Mapping[str, UAVState],
    comm: CommModel,
    stations: Sequence[ChargingStation],
) -> RelayNeed | None:
    tm, pos = sample
    mpos = {u: pos[u] for u in sorted(members)}
    c = Vec3(
        sum(p.x for p in mpos.values()) / len(mpos),
        sum(p.y for p in mpos.values()) / len(mpos),
        sum(p.z for p in mpos.values()) / len(mpos),
    )
    linked: set[str] = set()
    for comp in nx.connected_components(g):
        if any(g.nodes[n].get("kind") == "station" for n in comp):
            linked |= {n for n in comp if g.nodes[n].get("kind") == "uav"}
    cands: list[tuple[float, str, Vec3, Literal["station", "uav"], float]] = []
    for s in stations:
        if s.online and not comm.in_blackout(s.pos.x, s.pos.y, s.pos.z, tm):
            cands.append((dist3(c, s.pos), s.id, s.pos, "station", 0.0))
    for u in sorted(linked - members):
        cands.append((dist3(c, pos[u]), u, pos[u], "uav", uavs[u].spec.comm_range_m))
    if not cands:
        return None
    _, _, anchor, kind, rng = min(cands, key=lambda x: (x[0], x[1]))
    return RelayNeed(frozenset(members), t0, t1, c, anchor, kind, mpos, rng)


def relay_point(
    need: RelayNeed,
    relay: UAVSpec,
    specs: Mapping[str, UAVSpec],
    cfg: Config,
    comm: CommModel,
    free: Callable[[Vec3], bool],
) -> Vec3 | None:
    """The relay position for ``need`` (module docstring), or ``None`` if there is none."""
    z = cfg.coordination.relay_altitude_m
    c, a = need.centroid, need.anchor
    tm = 0.5 * (need.t_start + need.t_end)
    best: tuple[float, Vec3] | None = None
    for k in range(_CANDIDATES):
        f = k / (_CANDIDATES - 1)
        p = Vec3(c.x + f * (a.x - c.x), c.y + f * (a.y - c.y), z)
        if not any(
            dist3(p, q) <= min(relay.comm_range_m, specs[u].comm_range_m)
            for u, q in need.member_pos.items()
        ):
            continue
        if need.anchor_kind == "station":
            if dist3(p, a) > cfg.world.comm.gcs_range_m or comm.in_blackout(p.x, p.y, p.z, tm):
                continue
        elif dist3(p, a) > min(relay.comm_range_m, need.anchor_range_m):
            continue
        if not free(p):
            continue
        cost = max(dist3(p, c), dist3(p, a))
        if best is None or cost < best[0]:
            best = (cost, p)
    return None if best is None else best[1]


def split_window(t0: float, t1: float, shift_s: float) -> list[tuple[float, float]]:
    """``[t0, t1)`` as consecutive shifts of at most ``shift_s`` (a tail shorter than a
    minute joins the last shift)."""
    out: list[tuple[float, float]] = []
    a = t0
    while a < t1 - 1e-9:
        b = min(t1, a + shift_s)
        if t1 - b < _MIN_SHIFT_S:
            b = t1
        out.append((a, b))
        a = b
    return out


def _covered(p: Vec3, w: tuple[float, float], existing: Mapping[str, Task], dedup_m: float) -> bool:
    for t in existing.values():
        if not t.id.startswith(IMPLICIT_PREFIX) or t.time_window is None:
            continue
        if t.status in (TaskStatus.COMPLETED, TaskStatus.EXPIRED, TaskStatus.FAILED):
            continue
        a, b = t.time_window
        if a < w[1] and w[0] < b and math.dist(t.location[:2], p[:2]) <= dedup_m:
            return True
    return False


def _open_positions(tasks: Mapping[str, Task], dedup_m: float) -> list[Vec3]:
    """Distinct positions (``dedup_m`` apart) of the open implicit relays."""
    out: list[Vec3] = []
    for t in sorted(tasks.values(), key=lambda t: t.id):
        if not t.id.startswith(IMPLICIT_PREFIX):
            continue
        if t.status in (TaskStatus.COMPLETED, TaskStatus.EXPIRED, TaskStatus.FAILED):
            continue
        if all(math.dist(t.location[:2], q[:2]) > dedup_m for q in out):
            out.append(t.location)
    return out


def _straight_line_s(u: UAVState, p: Vec3) -> float:
    return dist3(u.pos, p) / u.spec.cruise_speed


def plan_relays(
    t: float,
    uavs: Mapping[str, UAVState],
    plans: Mapping[str, UAVPlan],
    comm: CommModel,
    stations: Sequence[ChargingStation],
    cfg: Config,
    existing: Mapping[str, Task],
    next_id: int,
    free: Callable[[Vec3], bool],
    travel_s: Callable[[UAVState, Vec3], float] | None = None,
) -> list[Task]:
    """Implicit RELAY tasks for the predicted disconnections (module docstring).

    ``travel_s(uav, p)`` is the relay UAV's planned flight time to ``p`` (the engine
    passes the hazard-aware leg cost the allocator uses); without it, the straight line at
    cruise speed.
    """
    if travel_s is None:
        travel_s = _straight_line_s
    co = cfg.coordination
    relays = [
        u
        for uid, u in sorted(uavs.items())
        if u.mode != "FAILED" and Capability.COMM_RELAY in u.spec.capabilities
    ]
    if not relays:
        return []
    relay = relays[0].spec
    samples = predict_positions(plans, uavs, t, co.relay_horizon_s, co.relay_sample_s)
    needs = disconnections(samples, uavs, comm, stations, co.disconnection_threshold_s)
    specs = {u: s.spec for u, s in uavs.items()}

    def weight(n: RelayNeed) -> tuple[float, str]:
        pr = 0.0
        for u in n.members:
            p = plans.get(u)
            for s in p.steps if p is not None else ():
                task = existing.get(s.target_id or "")
                if task is not None and s.kind == "DO_TASK":
                    pr += task.priority
        return (-pr, min(n.members))

    out: list[Task] = []
    known = dict(existing)
    nid = next_id
    for need in sorted(needs, key=weight):
        if len(_open_positions(known, co.relay_dedup_m)) >= len(relays):
            break  # every relay UAV already has an open relay position
        p = relay_point(need, relay, specs, cfg, comm, free)
        if p is None:
            continue
        # A relay must be on station when its window opens: not before the nearest relay
        # UAV can get there.
        lead = min(travel_s(u, p) for u in relays) + _LEAD_MARGIN_S
        if not math.isfinite(lead):
            continue
        for w in split_window(max(need.t_start, t + lead), need.t_end, co.relay_shift_s):
            if _covered(p, w, known, co.relay_dedup_m):
                continue
            task = Task(
                id=f"{IMPLICIT_PREFIX}{nid:03d}",
                type=TaskType.RELAY,
                priority=co.relay_priority,
                location=p,
                geometry=None,
                required_caps=frozenset({Capability.COMM_RELAY}),
                release_time=t,
                soft_deadline=w[1],
                hard_deadline=None,
                duration_est=w[1] - w[0],
                time_window=w,
            )
            nid += 1
            out.append(task)
            known[task.id] = task
    return out
