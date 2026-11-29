"""``MILPExact``: an exact CP-SAT model for small instances (PRD 8, 9.6, 14 Phase 5).

It solves the PRD 8.3 / 8.4 problem for the available UAVs and open tasks of one round
(at most ``allocation.milp.max_uavs`` UAVs and ``max_tasks`` tasks; larger instances
raise ``AllocationError``). It is used to measure the optimality gap of the heuristics.

**Data** comes from the same ``RouteKit`` as the heuristics, so every algorithm is scored
by one model:
- task blocks (entry and exit points, service time and energy, relay start times, hard
  deadlines) from ``RouteKit.task_item``, timed by the evaluator on a full pack;
- leg time and energy from the kit's hazard-aware fast legs;
- reserve thresholds from ``EnergyManager.min_soc_wh`` at each entry and exit point (the
  dynamic reserve is a constant per node, which keeps it linear), and the terminal check
  from ``EnergyManager.home_cost``.

**Model** (per UAV ``u``):
- Nodes: a depot (the UAV's position now), one node per capable task, and
  ``milp.charge_copies`` charge nodes per online station (plus as many swap nodes where
  the station can swap). ``add_circuit`` over the nodes, with a self-loop for a skipped
  node; the depot's self-loop is the empty route. The arc back to the depot ends the
  route (it is not flown; the terminal reserve check sits on it). Two stops are never
  adjacent, as in the heuristics.
- Each task is visited by at most one UAV (c3); capability and payload rule pairs out
  (c1, c2). A delivery is one node (pickup then drop), as in the heuristics.
- Time in whole seconds. Arrival = departure + leg time. A task starts at or after its
  arrival and its earliest start (relay window start) and ends ``service`` later, by its
  hard deadline (c5; for a relay, the window end, c8). Hovering before the start costs
  hover energy.
- SoC in mWh. Arrival SoC = departure SoC - leg energy; a task subtracts its service
  energy; arrival and departure SoC stay above the node's reserve threshold, and the SoC
  after the last node minus the energy home stays above ``floor + reserve(0)`` (c4).
- Charging: ``G(x) = max(x, 2x - knee)`` is exact for the CC-CV curve (full rate to the
  knee, half rate above), so ``charge time = 3.6 * (G(out) - G(in)) / P`` seconds, with
  ``G`` from ``add_max_equality``. A swap takes ``swap_time_s`` and ends full. Charging
  starts at or after arrival; the difference is queueing.
- Station capacity (c6): every charge interval (optional, present if visited) and every
  committed booking go into ``add_cumulative`` with the station's slots. Spare-pack
  inventory is not modelled; the small-validation stations stock more packs than the
  model has swap nodes (ADR 0010).
- Objective: the PRD 8.3 terms scaled by 1e6 and rounded. The reward is a table lookup
  (``add_element``) on the start time in steps of ``milp.time_step_s``; it is the only
  discretised term, and the reported objective is the evaluator's, not the model's. The
  time horizon is the latest deadline plus one hour (at most four hours).

The solution is decoded into routes (a charge node becomes a stop with target SoC
``out / capacity``) and re-evaluated by ``RouteEvaluator``. ``meta`` records the solver
status, wall time, model objective and best bound.
"""

import itertools
import math
import time
from dataclasses import dataclass, replace
from typing import Literal

from ortools.sat.python import cp_model

from uavsim.allocation.base import capable, register_allocator
from uavsim.allocation.insertion import RoundResult, RouteAllocator, RouteKit, regret_insert
from uavsim.allocation.objective import RouteItem, RouteState
from uavsim.core.errors import AllocationError
from uavsim.core.types import Task, UAVState, Vec3
from uavsim.energy.manager import SequenceStep

_SCALE = 1_000_000
_MWH = 1000.0
_HORIZON_S = 4 * 3600
_SLACK_S = 3600.0


@dataclass(frozen=True)
class _Node:
    kind: Literal["DEPOT", "TASK", "CHARGE", "SWAP"]
    target: str
    entry: Vec3
    exit: Vec3
    item: RouteItem | None = None
    service_s: int = 0
    service_mwh: int = 0
    earliest: int | None = None
    deadline: int | None = None
    thr_in: int = 0
    thr_out: int = 0
    home_mwh: int = 0


def _end(step: SequenceStep) -> Vec3:
    assert step.location is not None
    return step.end_location or step.location


class MILPExact(RouteAllocator):
    """Exact CP-SAT allocation for small instances (validation)."""

    name = "milp_exact"

    def build_routes(
        self, kit: RouteKit, routes: dict[str, RouteState], pool: list[Task]
    ) -> RoundResult:
        """Solve the round exactly and decode the routes."""
        mcfg = self.ctx.cfg.allocation.milp
        if len(routes) > mcfg.max_uavs or len(pool) > mcfg.max_tasks:
            raise AllocationError(
                f"milp_exact handles at most {mcfg.max_uavs} UAVs and {mcfg.max_tasks} tasks; "
                f"got {len(routes)} and {len(pool)}"
            )
        if not routes or not pool:
            return RoundResult(dict(routes), {"milp_status": "EMPTY"})
        # Warm start (PRD 9.6): regret insertion's routes are given to CP-SAT as a hint.
        hint_routes, _ = regret_insert(
            kit, routes, pool, self.ctx.cfg.allocation.regret_k, self.is_rejected
        )
        t_build = time.perf_counter()
        model = cp_model.CpModel()
        t0 = math.floor(kit.t)
        last = max(max(t.soft_deadline, t.hard_deadline or 0.0) for t in pool)
        horizon = int(min(_HORIZON_S, max(0.0, last - t0) + _SLACK_S))
        tmax = t0 + horizon
        params = kit.params
        ow = self.ctx.cfg.allocation.objective_weights
        step = int(mcfg.time_step_s)
        n_buckets = horizon // step + 1
        visit_task: dict[str, list[cp_model.LiteralT]] = {t.id: [] for t in pool}
        obj: list[cp_model.LinearExprT] = []
        decode: dict[str, tuple[list[_Node], dict[tuple[int, int], cp_model.IntVar]]] = {}
        soc_out: dict[tuple[str, int], cp_model.IntVar] = {}
        intervals: dict[str, list[cp_model.IntervalVar]] = {}
        times: dict[tuple[str, str], tuple[cp_model.IntVar, cp_model.IntVar, cp_model.IntVar]] = {}
        stations = kit.energy.stations

        for uid in sorted(routes):
            uav = routes[uid].uav
            nodes = self._nodes(kit, uav, pool)
            cap = round(uav.spec.battery_wh * _MWH)
            bm = kit.energy.battery(uav.spec)
            fixed = math.ceil((bm.floor_wh + kit.energy.reserve.reserve_wh(bm, 0.0)) * _MWH)
            knee = round(bm.cc_cv_knee * bm.capacity_wh * _MWH)
            hover_w = kit.energy.model.power(uav.spec, 0.0, 0.0, uav.payload_kg, hover=True)
            hover_mwh_s = math.ceil(bm.draw_wh(hover_w, 1.0) * _MWH)
            n = len(nodes)
            arcs: list[tuple[int, int, cp_model.IntVar]] = []
            x: dict[tuple[int, int], cp_model.IntVar] = {}
            skip = [model.new_bool_var(f"skip_{uid}_{i}") for i in range(n)]
            visited = [skip[i].negated() for i in range(n)]
            arr = [model.new_int_var(t0, tmax, f"arr_{uid}_{i}") for i in range(n)]
            dep = [model.new_int_var(t0, tmax, f"dep_{uid}_{i}") for i in range(n)]
            sa = [model.new_int_var(0, cap, f"sa_{uid}_{i}") for i in range(n)]
            sd = [model.new_int_var(0, cap, f"sd_{uid}_{i}") for i in range(n)]
            model.add(dep[0] == t0)
            model.add(sd[0] == min(cap, round(uav.soc_wh * _MWH)))
            for i in range(n):
                arcs.append((i, i, skip[i]))
            for a in range(n):
                for b in range(n):
                    if a == b:
                        continue
                    na, nb = nodes[a], nodes[b]
                    if na.kind in ("CHARGE", "SWAP") and nb.kind in ("CHARGE", "SWAP"):
                        continue
                    lit = model.new_bool_var(f"x_{uid}_{a}_{b}")
                    x[(a, b)] = lit
                    arcs.append((a, b, lit))
                    model.add_implication(lit, visited[a])
                    model.add_implication(lit, visited[b])
                    if b == 0:  # route end: terminal reserve check
                        model.add(sd[a] - na.home_mwh >= fixed).only_enforce_if(lit)
                        continue
                    leg = kit.energy.leg_cost(uav.spec, uav.payload_kg, na.exit, nb.entry, kit.t)
                    if not leg.feasible:
                        model.add(lit == 0)
                        continue
                    lt, le = math.ceil(leg.time_s), math.ceil(leg.energy_wh * _MWH)
                    model.add(arr[b] == dep[a] + lt).only_enforce_if(lit)
                    model.add(sa[b] == sd[a] - le).only_enforce_if(lit)
                    obj.append(-round(_SCALE * ow.alpha_energy * le / _MWH) * lit)
            model.add_circuit(arcs)
            for i in range(1, n):
                nd = nodes[i]
                v = visited[i]
                model.add(sa[i] >= nd.thr_in).only_enforce_if(v)
                model.add(sd[i] >= nd.thr_out).only_enforce_if(v)
                if nd.kind == "TASK":
                    task = kit.snap.tasks[nd.target]
                    visit_task[task.id].append(v)
                    start = model.new_int_var(t0, tmax, f"start_{uid}_{i}")
                    model.add(start >= arr[i])
                    if nd.earliest is not None:
                        model.add(start >= nd.earliest)
                    model.add(dep[i] == start + nd.service_s)
                    times[(uid, task.id)] = (start, dep[i], arr[i])
                    if nd.deadline is not None:
                        model.add(dep[i] <= nd.deadline).only_enforce_if(v)
                    wait = model.new_int_var(0, horizon, f"hw_{uid}_{i}")
                    model.add(wait == start - arr[i])
                    model.add(sd[i] == sa[i] - nd.service_mwh - hover_mwh_s * wait).only_enforce_if(
                        v
                    )
                    obj.append(-round(_SCALE * ow.alpha_energy * nd.service_mwh / _MWH) * v)
                    obj.append(-round(_SCALE * ow.alpha_energy * hover_mwh_s / _MWH) * wait)
                    # reward: table lookup on the start-time bucket
                    rel = model.new_int_var(0, horizon, f"rel_{uid}_{i}")
                    model.add(rel == start - t0)
                    bucket = model.new_int_var(0, n_buckets - 1, f"bk_{uid}_{i}")
                    model.add_division_equality(bucket, rel, step)
                    table = [
                        round(_SCALE * params.reward(task, t0 + k * step)) for k in range(n_buckets)
                    ]
                    rv = model.new_int_var(0, max(table), f"rv_{uid}_{i}")
                    model.add_element(bucket, table, rv)
                    gain = model.new_int_var(0, max(table), f"g_{uid}_{i}")
                    model.add(gain <= rv)
                    model.add(gain <= max(table) * v)
                    obj.append(gain)
                    late = model.new_int_var(0, horizon, f"late_{uid}_{i}")
                    model.add(late >= dep[i] - math.floor(task.soft_deadline)).only_enforce_if(v)
                    w_j = params.weight(task)
                    obj.append(-round(_SCALE * params.gamma_late * w_j) * late)
                    obj.append(
                        round(_SCALE * params.gamma_late * params.horizon_lateness(task)) * v
                    )
                    prev = kit.eval.prev_owner.get(task.id)
                    if prev is not None and prev != uid:
                        obj.append(-round(_SCALE * params.switch_penalty) * v)
                else:
                    st = stations.station(nd.target)
                    cs = model.new_int_var(t0, tmax, f"cs_{uid}_{i}")
                    model.add(cs >= arr[i])
                    dur = model.new_int_var(0, horizon, f"tc_{uid}_{i}")
                    model.add(dep[i] == cs + dur)
                    if nd.kind == "SWAP":
                        model.add(sd[i] == cap).only_enforce_if(v)
                        model.add(dur == math.ceil(st.swap_time_s or 0.0)).only_enforce_if(v)
                    else:
                        model.add(sd[i] >= sa[i])
                        g_in = model.new_int_var(0, 2 * cap, f"gi_{uid}_{i}")
                        g_out = model.new_int_var(0, 2 * cap, f"go_{uid}_{i}")
                        model.add_max_equality(g_in, [sa[i], 2 * sa[i] - knee])
                        model.add_max_equality(g_out, [sd[i], 2 * sd[i] - knee])
                        p10 = round(10 * st.charge_power_w)
                        model.add(p10 * dur >= 36 * (g_out - g_in))
                        model.add(p10 * dur <= 36 * (g_out - g_in) + p10 - 1)
                    model.add(dur == 0).only_enforce_if(skip[i])
                    qwait = model.new_int_var(0, horizon, f"qw_{uid}_{i}")
                    model.add(qwait == cs - arr[i])
                    obj.append(-round(_SCALE * ow.beta_wait) * qwait)
                    iv = model.new_optional_interval_var(cs, dur, dep[i], v, f"iv_{uid}_{i}")
                    intervals.setdefault(nd.target, []).append(iv)
                    soc_out[(uid, i)] = sd[i]
            # symmetry: copy k+1 of a station stop is used only if copy k is
            for a in range(1, n):
                for b in range(a + 1, n):
                    if nodes[a].kind in ("CHARGE", "SWAP") and (nodes[a].kind, nodes[a].target) == (
                        nodes[b].kind,
                        nodes[b].target,
                    ):
                        model.add_implication(visited[b], visited[a])
                        break
            decode[uid] = (nodes, x)
            self._hint(model, nodes, x, skip, hint_routes[uid])

        for lits in visit_task.values():
            if lits:
                model.add(sum(lits) <= 1)
        for sid, ivs in intervals.items():
            booked = [
                model.new_fixed_size_interval_var(
                    math.floor(r.start), max(1, math.ceil(r.end - r.start)), f"bk_{r.id}"
                )
                for r in stations.reservations(sid)
                if r.end > kit.t
            ]
            model.add_cumulative(
                ivs + booked, [1] * (len(ivs) + len(booked)), stations.station(sid).slots
            )
        model.maximize(sum(obj))
        build_s = time.perf_counter() - t_build

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = mcfg.time_limit_s
        solver.parameters.num_workers = mcfg.workers
        solver.parameters.random_seed = self.ctx.cfg.sim.seed
        status = solver.solve(model)
        meta: dict[str, object] = {
            "milp_status": solver.status_name(status),
            "milp_build_s": build_s,
            "milp_solve_s": solver.wall_time,
            "milp_objective": solver.objective_value / _SCALE
            if status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
            else None,
            "milp_bound": solver.best_objective_bound / _SCALE,
        }
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return RoundResult(dict(routes), meta)
        out = dict(routes)
        bad = 0
        for uid, (nodes, x) in decode.items():
            uav = routes[uid].uav
            cap_wh = uav.spec.battery_wh
            order: list[int] = []
            cur = 0
            for _ in range(len(nodes)):
                nxt = next((b for (a, b), lit in x.items() if a == cur and solver.value(lit)), None)
                if nxt is None or nxt == 0:
                    break
                order.append(nxt)
                cur = nxt
            items: list[RouteItem] = []
            for i in order:
                nd = nodes[i]
                if nd.kind == "TASK":
                    assert nd.item is not None
                    items.append(nd.item)
                elif nd.kind == "SWAP":
                    items.append(kit.charge_item(uav, nd.target, "SWAP"))
                else:
                    frac = min(1.0, solver.value(soc_out[(uid, i)]) / _MWH / cap_wh + 1e-6)
                    items.append(kit.charge_item(uav, nd.target, "CHARGE", max(frac, 0.01)))
            route = kit.eval.evaluate(uav, items, kit.t)
            if not route.feasible:
                bad += 1
            out[uid] = route
        meta["milp_decode_infeasible"] = bad
        meta["milp_task_times"] = {
            tid: (uid, solver.value(a), solver.value(b), solver.value(c))
            for (uid, tid), (a, b, c) in sorted(times.items())
            if any(tid in out[uid].task_ids() for _ in (0,))
        }
        return RoundResult(out, meta)

    def _hint(
        self,
        model: cp_model.CpModel,
        nodes: list[_Node],
        x: dict[tuple[int, int], cp_model.IntVar],
        skip: list[cp_model.IntVar],
        route: RouteState,
    ) -> None:
        """Hint the arcs and skips of ``route`` (stops map to the first free copy)."""
        used: set[int] = set()
        order: list[int] = []
        for it in route.items:
            kind = "TASK" if it.kind == "TASK" else it.kind
            idx = next(
                (
                    i
                    for i, nd in enumerate(nodes)
                    if i not in used and nd.kind == kind and nd.target == it.target_id
                ),
                None,
            )
            if idx is None:
                return  # the route uses more stops than the model has copies
            used.add(idx)
            order.append(idx)
        path = [0, *order, 0] if order else []
        on = set(itertools.pairwise(path))
        for (a, b), lit in x.items():
            model.add_hint(lit, (a, b) in on)
        for i, sk in enumerate(skip):
            model.add_hint(sk, not (i == 0 and order) and i not in used)

    # --- data -------------------------------------------------------------------------

    def _nodes(self, kit: RouteKit, uav: UAVState, pool: list[Task]) -> list[_Node]:
        """Depot, task and station nodes for one UAV."""
        en = kit.energy
        spec = uav.spec
        bm = en.battery(spec)
        fixed = math.ceil((bm.floor_wh + en.reserve.reserve_wh(bm, 0.0)) * _MWH)
        p = uav.payload_kg
        home0 = en.home_cost(spec, p, uav.pos, kit.t)[1].energy_wh
        nodes = [_Node("DEPOT", uav.id, uav.pos, uav.pos, home_mwh=math.ceil(home0 * _MWH))]
        for task in pool:
            if not capable(spec, task) or self.is_rejected(uav.id, task.id):
                continue
            item = kit.task_item(uav, task)
            if item is None:
                continue
            steps = item.steps
            entry, exit_ = steps[0].location, _end(steps[-1])
            assert entry is not None
            earliest = steps[0].earliest_start
            ts = max(kit.t, earliest or kit.t)
            full = replace(uav, pos=entry, soc_wh=spec.battery_wh)
            ev = kit.eval.evaluate(full, [item], ts)
            outs = ev.report.steps
            if len(outs) < len(steps):
                continue  # not even feasible from its own entry on a full pack
            deadlines = [s.hard_deadline for s in steps if s.hard_deadline is not None]
            home = en.home_cost(spec, p, exit_, kit.t)[1].energy_wh
            nodes.append(
                _Node(
                    "TASK",
                    task.id,
                    entry,
                    exit_,
                    item,
                    service_s=math.ceil(outs[-1].end_t - ts),
                    service_mwh=math.ceil((spec.battery_wh - outs[-1].soc_end_wh) * _MWH),
                    earliest=None if earliest is None else math.ceil(earliest),
                    deadline=None if not deadlines else math.floor(min(deadlines)),
                    thr_in=math.ceil(en.min_soc_wh(spec, p, entry, kit.t) * _MWH),
                    thr_out=math.ceil(en.min_soc_wh(spec, p, exit_, kit.t) * _MWH),
                    home_mwh=math.ceil(home * _MWH),
                )
            )
        copies = self.ctx.cfg.allocation.milp.charge_copies
        for sid, spos in en.stations.online_positions():
            for kind in en.stop_options(sid):
                for _ in range(copies):
                    nodes.append(_Node(kind, sid, spos, spos, thr_in=fixed, thr_out=fixed))
        return nodes


register_allocator(MILPExact.name, MILPExact)
