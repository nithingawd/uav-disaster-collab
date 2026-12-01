"""Consensus-Based Bundle Algorithm (PRD 9.6, 10.6; Choi, Brunet & How, 2009).

**Core (world-free).** Each agent ``i`` keeps a bundle ``b_i`` (tasks in the order they
were added), a path ``p_i`` (the same tasks in execution order), winning bids ``y_i[j]``,
winners ``z_i[j]`` and timestamps ``s_i[k]`` (the round of the newest information from
``k``). A run alternates:

1. **Bundle phase.** While ``|b_i| < L``: for each task, the marginal score ``c_ij`` of its
   best insertion into ``p_i`` (from a ``Scorer``). Task ``j`` is biddable if ``c_ij``
   beats ``(y_i[j], z_i[j])``. The task with the largest ``c_ij`` is added (ties: smaller
   id). With **bid warping** (energy-aware CBBA) the bid is ``min(c_ij, y_i[b_i[-1]])``,
   so bids never increase along a bundle and the convergence guarantee holds for non-DMG
   scores.
2. **Consensus.** Every node sends ``(y, z, s)`` to its neighbours over a ``MessageBus``.
   A receiver applies Table 1 of Choi et al. per task (``update``), then releases the
   first task it was outbid on and everything after it (``release_outbid``).

Bids compare by value, then the lower agent id wins a tie. Nodes in the graph that are not
bidding agents (the contracted ground-station node) run the consensus rules only.

**Termination (ADR 0013 D2).** The run has converged when no node's bids, winners or
bundle changed for ``streak`` rounds: ``streak = D * delay * (1 + ceil(ln 1e-4 / ln p))``,
where ``D`` is the graph diameter, ``delay`` the message delay in rounds and ``p`` the
largest link loss, so a quiet spell caused by dropped messages is unlikely. If
``max_rounds`` runs out first, a safety pass keeps each still-contested task with its
highest bidder and counts it in ``resolutions``.

**Allocator.** ``CBBAAllocator`` (``cbba``) runs this over the available UAVs of a
planning group, scoring with the Phase 5 route evaluator (``RouteScorer``): the marginal
PRD 8.3 objective of inserting a task into the UAV's route, energy-feasible routes only,
no charging stops. The chosen routes go through the shared exact build of
``RouteAllocator``.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol, cast

import networkx as nx
import numpy as np

from uavsim.allocation.base import capable, planning_reach, register_allocator
from uavsim.allocation.insertion import RoundResult, RouteAllocator, RouteKit, delta
from uavsim.allocation.objective import RouteState
from uavsim.coordination.messaging import MessageBus, consensus_graph, message_bytes
from uavsim.core.config import CbbaConfig
from uavsim.core.rng import RNGFactory
from uavsim.core.types import Task
from uavsim.energy.stations import Reservation

_Payload = tuple[dict[str, float], dict[str, "str | None"], dict[str, int], object]
_QUIET_P = 1e-4
"""Accepted chance that a quiet spell is only dropped messages (termination streak)."""


class Scorer(Protocol):
    """Marginal score of inserting a task into an agent's path."""

    def best_insertion(
        self, agent: str, path: Sequence[str], task: str
    ) -> tuple[float, int] | None:
        """``(c_ij, position)`` of the best insertion, or ``None`` if infeasible."""
        ...


class ConsensusHooks(Protocol):
    """Extra consensus state carried with the bids (energy-aware CBBA reservations)."""

    def payload(self, agent: "CBBAAgent", round_: int) -> object:
        """Extra state ``agent`` sends in round ``round_``."""
        ...

    def size(self, agent: "CBBAAgent") -> int:
        """Number of reservation entries in ``agent``'s payload (message accounting)."""
        ...

    def on_receive(
        self, agent: "CBBAAgent", sender: str, payload: object, round_: int
    ) -> int | None:
        """Merge ``payload``; return the bundle index to release from, or ``None``."""
        ...


@dataclass
class CBBAAgent:
    """One node's CBBA state."""

    id: str
    bids: bool = True
    bundle: list[str] = field(default_factory=list)
    path: list[str] = field(default_factory=list)
    y: dict[str, float] = field(default_factory=dict)
    z: dict[str, str | None] = field(default_factory=dict)
    s: dict[str, int] = field(default_factory=dict)

    def state(self) -> tuple[object, ...]:
        """Comparable snapshot (change detection)."""
        return (
            tuple(self.bundle),
            tuple(sorted(self.y.items())),
            tuple(sorted((k, v or "") for k, v in self.z.items())),
        )


def beats(a: float, a_agent: str | None, b: float, b_agent: str | None) -> bool:
    """Bid ``(a, a_agent)`` wins over ``(b, b_agent)``: higher value, then lower id."""
    if a_agent is None:
        return False
    if b_agent is None:
        return a > 0.0
    return a > b or (a == b and a_agent < b_agent)


def build_bundle(
    agent: CBBAAgent, tasks: Sequence[str], scorer: Scorer, max_bundle: int, warp: bool
) -> bool:
    """Bundle phase (Phase 1). Returns True if the bundle changed."""
    changed = False
    while len(agent.bundle) < max_bundle:
        cap = agent.y[agent.bundle[-1]] if warp and agent.bundle else math.inf
        best: tuple[float, str, int, float] | None = None
        for j in tasks:
            if j in agent.bundle:
                continue
            r = scorer.best_insertion(agent.id, agent.path, j)
            if r is None:
                continue
            c, n = r
            bid = min(c, cap)
            if bid <= 0.0 or not beats(bid, agent.id, agent.y.get(j, 0.0), agent.z.get(j)):
                continue
            if best is None or c > best[0] or (c == best[0] and j < best[1]):
                best = (c, j, n, bid)
        if best is None:
            break
        _, j, n, bid = best
        agent.bundle.append(j)
        agent.path.insert(n, j)
        agent.y[j] = bid
        agent.z[j] = agent.id
        changed = True
    return changed


def update(
    receiver: CBBAAgent,
    sender_id: str,
    y_k: Mapping[str, float],
    z_k: Mapping[str, str | None],
    s_k: Mapping[str, int],
    round_: int,
) -> set[str]:
    """Apply Table 1 of Choi et al. (2009) for every task; then merge timestamps.

    Returns the tasks whose ``(y, z)`` changed at the receiver.
    """
    i, k = receiver.id, sender_id
    s_i = receiver.s

    def newer(m: str) -> bool:
        return s_k.get(m, -1) > s_i.get(m, -1)

    changed: set[str] = set()
    for j in sorted(set(z_k) | set(receiver.z)):
        zk, yk = z_k.get(j), y_k.get(j, 0.0)
        zi, yi = receiver.z.get(j), receiver.y.get(j, 0.0)
        act = "leave"
        if zk == k:
            if zi == i:
                act = "update" if beats(yk, k, yi, i) else "leave"
            elif zi == k or zi is None or newer(zi) or beats(yk, k, yi, zi):
                act = "update"
        elif zk == i:
            if zi == k or (zi is not None and zi != i and newer(zi)):
                act = "reset"
        elif zk is not None:  # sender thinks m (neither i nor k)
            m = zk
            if zi == i:
                act = "update" if newer(m) and beats(yk, m, yi, i) else "leave"
            elif zi == k:
                act = "update" if newer(m) else "reset"
            elif zi == m or zi is None:
                act = "update" if newer(m) else "leave"
            else:  # receiver thinks n (a fourth agent)
                n = zi
                if (newer(m) and newer(n)) or (newer(m) and beats(yk, m, yi, n)):
                    act = "update"
                elif newer(n) and s_i.get(m, -1) > s_k.get(m, -1):
                    act = "reset"
        else:  # sender thinks nobody
            if zi == k or (zi is not None and zi != i and newer(zi)):
                act = "update"
        if act == "update":
            new = (yk, zk)
        elif act == "reset":
            new = (0.0, None)
        else:
            continue
        if (yi, zi) != new:
            receiver.y[j], receiver.z[j] = new
            changed.add(j)
    for m, ts in s_k.items():
        if m != i and ts > s_i.get(m, -1):
            s_i[m] = ts
    s_i[k] = max(s_i.get(k, -1), round_)
    return changed


def release_from(agent: CBBAAgent, n: int, keep_first: bool) -> None:
    """Drop ``bundle[n:]``; reset bids on the dropped tasks (all of them, or all but
    ``bundle[n]`` when ``keep_first``: the task someone else won)."""
    dropped = agent.bundle[n:]
    for idx, j in enumerate(dropped):
        if keep_first and idx == 0:
            continue
        if agent.z.get(j) == agent.id:
            agent.y[j], agent.z[j] = 0.0, None
    agent.bundle = agent.bundle[:n]
    agent.path = [j for j in agent.path if j in agent.bundle]


def release_outbid(agent: CBBAAgent) -> bool:
    """Release the first task ``agent`` no longer wins, and every task after it."""
    for n, j in enumerate(agent.bundle):
        if agent.z.get(j) != agent.id:
            release_from(agent, n, keep_first=True)
            return True
    return False


@dataclass(frozen=True)
class CBBAResult:
    """Outcome of one CBBA run."""

    assignment: dict[str, list[str]]
    rounds: int
    converged: bool
    messages: int
    dropped: int
    bytes: int
    resolutions: int
    sim_time_s: float
    agreed: bool = True
    """Consensus reached: every node holds the same winners, and each raw bundle holds
    exactly the tasks its agent wins (checked before the safety pass)."""


def _streak(graph: "nx.Graph[str]", delay: int, extra_drop: float) -> float:
    """Quiet rounds needed to declare convergence (``inf`` if every message is lost)."""
    diam = max((nx.diameter(graph.subgraph(c)) for c in nx.connected_components(graph)), default=0)
    if diam == 0:
        return 1
    p = max((float(d.get("p_loss", 0.0)) for _, _, d in graph.edges(data=True)), default=0.0)
    p = min(1.0, p + extra_drop)
    if p >= 1.0 - 1e-9:
        return math.inf
    factor = 1 if p <= 0.0 else 1 + math.ceil(math.log(_QUIET_P) / math.log(p))
    return diam * delay * factor


def run_cbba(
    agents: Sequence[str],
    tasks: Sequence[str],
    scorer: Scorer,
    graph: "nx.Graph[str]",
    cfg: CbbaConfig,
    rng: np.random.Generator,
    warp: bool = False,
    hooks: ConsensusHooks | None = None,
) -> CBBAResult:
    """Run CBBA to convergence or ``cfg.max_rounds`` (see the module docstring)."""
    bidders = set(agents)
    nodes: dict[str, CBBAAgent] = {}
    for n in sorted(set(graph.nodes) | bidders):
        nodes[n] = CBBAAgent(n, bids=n in bidders)
    g: nx.Graph[str] = nx.Graph(graph)
    g.add_nodes_from(nodes)
    bus = MessageBus(g, cfg, rng)
    streak_needed = _streak(g, bus.delay, cfg.extra_drop)
    task_list = sorted(tasks)
    quiet = 0
    rounds = 0
    converged = False
    for r in range(1, cfg.max_rounds + 1):
        rounds = r
        before = {n: a.state() for n, a in nodes.items()}
        for n in sorted(nodes):
            a = nodes[n]
            a.s[a.id] = r
            if a.bids:
                build_bundle(a, task_list, scorer, cfg.max_bundle, warp)
        for n in sorted(nodes):
            a = nodes[n]
            extra = hooks.payload(a, r) if hooks is not None else None
            size = message_bytes(len(a.z), hooks.size(a) if hooks is not None else 0)
            msg = (dict(a.y), dict(a.z), dict(a.s), extra)
            for nb in sorted(g.neighbors(n)):
                bus.send(n, nb, msg, size, r)
        for m in bus.deliver(r):
            a = nodes[m.dst]
            payload = cast(_Payload, m.payload)
            y_k, z_k, s_k, extra = payload
            update(a, m.src, y_k, z_k, s_k, m.sent_round)
            if a.bids:
                release_outbid(a)
                if hooks is not None and extra is not None:
                    cut = hooks.on_receive(a, m.src, extra, r)
                    if cut is not None and cut < len(a.bundle):
                        release_from(a, cut, keep_first=False)
        if all(nodes[n].state() == before[n] for n in nodes):
            quiet += 1
            if quiet >= streak_needed:
                converged = True
                break
        else:
            quiet = 0
    agreed = _agreed(nodes)
    assignment = {n: [j for j in nodes[n].path if nodes[n].z.get(j) == n] for n in sorted(bidders)}
    resolutions = _resolve(assignment, nodes)
    return CBBAResult(
        assignment=assignment,
        rounds=rounds,
        converged=converged,
        messages=bus.sent,
        dropped=bus.dropped,
        bytes=bus.bytes,
        resolutions=resolutions,
        sim_time_s=rounds * cfg.round_s,
        agreed=agreed,
    )


def _agreed(nodes: Mapping[str, CBBAAgent]) -> bool:
    """Every node's winner table is the same, and bundles match it exactly."""
    tasks = sorted({j for a in nodes.values() for j in a.z})
    views = {tuple(a.z.get(j) for j in tasks) for a in nodes.values()}
    if len(views) > 1:
        return False
    win = dict(zip(tasks, next(iter(views)), strict=True)) if views else {}
    for a in nodes.values():
        if not a.bids:
            continue
        if sorted(a.bundle) != sorted(j for j, w in win.items() if w == a.id):
            return False
    return True


def _resolve(assignment: dict[str, list[str]], nodes: Mapping[str, CBBAAgent]) -> int:
    """Keep each multiply-claimed task with its best bidder only (safety pass, D2)."""
    claims: dict[str, list[str]] = {}
    for n in sorted(assignment):
        for j in assignment[n]:
            claims.setdefault(j, []).append(n)
    count = 0
    for j, owners in sorted(claims.items()):
        if len(owners) < 2:
            continue
        count += 1
        win = owners[0]
        for o in owners[1:]:
            if beats(nodes[o].y.get(j, 0.0), o, nodes[win].y.get(j, 0.0), win):
                win = o
        for o in owners:
            if o != win:
                assignment[o] = [t for t in assignment[o] if t != j]
    return count


# --------------------------------------------------------------------------------------
# Allocator
# --------------------------------------------------------------------------------------


def tentative_id(agent: str) -> str:
    """Owner id of the bookings an agent learned about during consensus (kept apart from
    its committed bookings in the planning station table)."""
    return f"cbba:{agent}"


class RouteScorer:
    """CBBA scores from the route evaluator: ``S_i(p)`` is the PRD 8.3 value of UAV ``i``'s
    route ``p`` (energy-feasible only). With ``charging``, an infeasible route may get
    charging stops (``RouteKit.options`` / ``charging``; energy-aware CBBA).

    Args:
        kit: The round's route toolkit.
        routes: Empty route of every bidding UAV.
        tasks: Task pool by id.
        charging: Allow charging-stop insertion.
        rejected: ``(uav, task) -> True`` to skip a pair (failed exact builds).
    """

    def __init__(
        self,
        kit: RouteKit,
        routes: Mapping[str, RouteState],
        tasks: Mapping[str, Task],
        charging: bool,
        rejected: "Callable[[str, str], bool] | None" = None,
    ) -> None:
        self.kit = kit
        self.empty = dict(routes)
        self.tasks = tasks
        self.charging = charging
        self.rejected = rejected or (lambda _u, _t: False)
        self._paths: dict[tuple[str, tuple[str, ...]], RouteState] = {}
        self._best: dict[tuple[str, tuple[str, ...], str], tuple[float, int] | None] = {}

    def invalidate(self, agent: str) -> None:
        """Forget ``agent``'s cached routes and scores (its station view changed)."""
        self._paths = {k: v for k, v in self._paths.items() if k[0] != agent}
        self._best = {k: v for k, v in self._best.items() if k[0] != agent}

    def _own_out(self, agent: str) -> tuple[Reservation, ...]:
        """Take ``agent``'s own bookings out of the table while it is evaluated, so it
        never queues behind itself (they are put back with ``_own_back``)."""
        st = self.kit.energy.stations
        return st.cancel_uav(agent, self.kit.t) + st.cancel_uav(tentative_id(agent), self.kit.t)

    def _own_back(self, own: tuple[Reservation, ...]) -> None:
        self.kit.energy.stations.restore(own)

    def path_state(self, agent: str, path: Sequence[str]) -> RouteState:
        """Evaluated route for ``path`` (task order), with charging stops if allowed."""
        key = (agent, tuple(path))
        hit = self._paths.get(key)
        if hit is None:
            own = self._own_out(agent)
            try:
                hit = self._path_state(agent, path)
            finally:
                self._own_back(own)
            self._paths[key] = hit
        return hit

    def _path_state(self, agent: str, path: Sequence[str]) -> RouteState:
        uav = self.empty[agent].uav
        items = []
        for j in path:
            it = self.kit.task_item(uav, self.tasks[j])
            assert it is not None, j
            items.append(it)
        st = self.kit.eval.evaluate(uav, items, self.kit.t)
        if not st.feasible and self.charging:
            st = self.kit.charging(st) or st
        return st

    def best_insertion(
        self, agent: str, path: Sequence[str], task: str
    ) -> tuple[float, int] | None:
        """Marginal value of ``task`` at its best feasible position in ``path``."""
        key = (agent, tuple(path), task)
        if key in self._best:
            return self._best[key]
        base = self.path_state(agent, path)
        own = self._own_out(agent)
        try:
            out = self._score(agent, base, task)
        finally:
            self._own_back(own)
        self._best[key] = out
        return out

    def _score(self, agent: str, base: RouteState, task: str) -> tuple[float, int] | None:
        path = list(base.task_ids())
        uav = self.empty[agent].uav
        t = self.tasks[task]
        if len(path) >= self.kit.max_tasks or not capable(uav.spec, t):
            return None
        if self.rejected(agent, task):
            return None
        item = self.kit.task_item(uav, t)
        if item is None:
            return None
        if not base.feasible:
            return None
        if self.charging:
            opts = self.kit.options(base, item)
        else:
            cands = (self.kit.eval.insert(base, item, p) for p in range(len(base.items) + 1))
            opts = [c for c in cands if c.feasible]
        if not opts:
            return None
        best = max(opts, key=lambda st: st.value)
        new_path = best.task_ids()
        if new_path.count(task) != 1:
            return None
        # the new route keeps the old task order with ``task`` inserted (positions in task
        # order; charging stops are not part of the CBBA path)
        pos = new_path.index(task)
        if [j for j in new_path if j != task] != list(path):
            return None
        self._paths.setdefault((agent, tuple(new_path)), best)
        return delta(best, base), pos


class CBBAAllocator(RouteAllocator):
    """Standard CBBA over the planning group's available UAVs (``cbba``).

    Busy UAVs of the group are passive consensus nodes (they relay but never bid), so a
    multi-hop chain through them still connects the bidders.
    """

    name = "cbba"
    charging = False

    def warp(self) -> bool:
        """Bid warping (energy-aware CBBA only)."""
        return False

    def hooks(self, kit: RouteKit, scorer: RouteScorer) -> ConsensusHooks | None:
        """Extra consensus state (energy-aware CBBA reservations)."""
        return None

    def build_routes(
        self, kit: RouteKit, routes: dict[str, RouteState], pool: list[Task]
    ) -> RoundResult:
        """Run CBBA over the bidders and return their routes."""
        cfg = self.ctx.cfg
        snap = kit.snap
        tasks = {t.id: t for t in pool}
        scorer = RouteScorer(kit, routes, tasks, self.charging, self.is_rejected)
        members = set(planning_reach(snap)) | set(routes)
        graph = consensus_graph(snap.comm_graph, members)
        # Groups of one tick are disjoint, so the first bidder tells them apart. Whole-second
        # times keep their old key; others get milliseconds, so two rounds in the same
        # second (``sim.dt_s`` < 1) never share a drop stream.
        first = min(routes) if routes else "none"
        tk = f"{snap.t:.0f}" if snap.t == int(snap.t) else f"{snap.t:.3f}"
        rng = RNGFactory(cfg.sim.seed).stream(f"cbba_messages:{tk}:{first}")
        cb = cfg.allocation.cbba
        hooks = self.hooks(kit, scorer)
        res = run_cbba(
            sorted(routes), sorted(tasks), scorer, graph, cb, rng, warp=self.warp(), hooks=hooks
        )
        out = {uid: scorer.path_state(uid, res.assignment.get(uid, [])) for uid in routes}
        meta: dict[str, object] = {
            "cbba_rounds": res.rounds,
            "cbba_converged": res.converged,
            "cbba_agreed": res.agreed,
            "cbba_messages": res.messages,
            "cbba_dropped": res.dropped,
            "cbba_bytes": res.bytes,
            "cbba_resolutions": res.resolutions,
            "cbba_sim_time_s": res.sim_time_s,
            "cbba_station_conflicts": getattr(hooks, "conflicts", 0),
        }
        return RoundResult(out, meta)


register_allocator(CBBAAllocator.name, CBBAAllocator)
