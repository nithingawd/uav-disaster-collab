"""The PRD 8.3 objective and the route evaluator shared by the centralized allocators.

**Objective (maximised).**

    J = sum_j w_j * exp(-lambda_j * max(0, tau_j - a_j))      time-discounted reward
        - alpha * sum_i E_used,i                               energy
        - beta  * sum_i W_i                                    charging-queue waiting
        - gamma * sum_j w_j * max(0, end_j - soft_deadline_j)  lateness
        - switch_penalty * (tasks moved away from their previous UAV)

- ``w_j = base^(p_j - 1)`` (PRD 8.1).
- ``a_j = max(release_j, window start_j)`` is the earliest start (ADR 0014). For a task
  without a time window it is the release time, as in PRD 8.3.
- ``tau_j`` is the task's start: arrival at its first visit, or the window start for a
  relay that arrives early. ``end_j`` is when its last visit ends, so
  ``end_j - d_j = tau_j + dur_j - d_j``.
- The PRD sums the lateness term over all tasks j. A task with no start time (unassigned)
  is charged the lateness it would have if it ended at the planning horizon
  ``H = t_plan + horizon_s`` (ADR 0010). Route items therefore carry lateness relative to
  ``H``: ``w_j * (max(0, end_j - d_j) - max(0, H - d_j))``, and ``unassigned_penalty`` is
  the plan-level constant. Serving a late task is then always better than leaving it.
- The PRD leaves ``lambda_p`` open. ADR 0010:
  ``lambda_j = ln 2 / discount_half_life_s * w_j / w_max``. A priority-5 task loses half its
  value in ``discount_half_life_s`` (30 min by default), and a lower priority decays
  proportionally slower.

**Routes.** A route is a list of ``RouteItem``s: a task block (all the visits of one task;
a delivery's pickup and drop stay together) or a charging stop. ``RouteEvaluator`` turns
the items into ``SequenceStep``s, runs ``EnergyManager.is_feasible`` (the PRD 10.2 walk)
and scores the result.

**Incremental evaluation (PRD 10.3).** ``RouteState`` keeps the time, SoC, position and
payload at every item boundary (prefix arrays) and the objective terms of each item.
Changing a route from item ``p`` on re-walks only the suffix, starting from boundary
``p``. Every objective term and every reserve check is local to a step, so the resumed
result equals a full walk (a property test checks this).
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from uavsim.allocation.base import Visit
from uavsim.core.config import AllocationConfig
from uavsim.core.types import Task, UAVState, Vec3
from uavsim.energy.manager import EnergyManager, FeasibilityReport, SequenceStep, StepOutcome

ItemKind = Literal["TASK", "CHARGE", "SWAP"]
_LN2 = math.log(2.0)


@dataclass(frozen=True)
class ObjectiveParams:
    """Weights of the PRD 8.3 objective (``allocation.objective_weights``)."""

    alpha_energy: float = 0.001
    beta_wait: float = 0.01
    gamma_late: float = 0.005
    switch_penalty: float = 0.5
    weight_base: float = 2.0
    half_life_s: float = 1800.0
    horizon_t: float = math.inf

    @classmethod
    def from_config(cls, cfg: AllocationConfig, t_plan: float = 0.0) -> "ObjectiveParams":
        """Parameters from the ``allocation:`` section, for a plan made at ``t_plan``."""
        w = cfg.objective_weights
        return cls(
            alpha_energy=w.alpha_energy,
            beta_wait=w.beta_wait,
            gamma_late=w.gamma_late,
            switch_penalty=w.switch_penalty,
            weight_base=cfg.priority_weight_base,
            half_life_s=w.discount_half_life_s,
            horizon_t=t_plan + w.horizon_s,
        )

    def weight(self, task: Task) -> float:
        """``w_j = base^(p_j - 1)``."""
        return float(self.weight_base ** (task.priority - 1))

    def rate(self, task: Task) -> float:
        """Discount rate ``lambda_j`` (1/s)."""
        return _LN2 / self.half_life_s * self.weight(task) / self.weight_base**4

    def reward(self, task: Task, start_t: float) -> float:
        """``w_j * exp(-lambda_j * (tau_j - a_j))`` with ``a_j`` the earliest start
        (:func:`earliest_start`); a start before ``a_j`` earns the full weight."""
        return self.weight(task) * math.exp(
            -self.rate(task) * max(0.0, start_t - earliest_start(task))
        )

    def lateness(self, task: Task, end_t: float) -> float:
        """``w_j * max(0, end_j - d_j)`` (s, weighted)."""
        return self.weight(task) * max(0.0, end_t - task.soft_deadline)

    def horizon_lateness(self, task: Task) -> float:
        """Lateness of an unassigned task (as if it ended at the horizon)."""
        if not math.isfinite(self.horizon_t):
            return 0.0
        return self.lateness(task, self.horizon_t)

    def unassigned_penalty(self, tasks: Sequence[Task]) -> float:
        """``gamma * sum w_j * max(0, H - d_j)`` over ``tasks`` (a plan-level constant)."""
        return self.gamma_late * sum(self.horizon_lateness(t) for t in tasks)


def earliest_start(task: Task) -> float:
    """``a_j = max(release_j, window start_j)``: the reward discount clock (ADR 0014).

    A task with a time window cannot start before the window opens, so waiting for it is
    not a delay the plan can avoid.
    """
    if task.time_window is None:
        return task.release_time
    return max(task.release_time, task.time_window[0])


@dataclass(frozen=True)
class RouteItem:
    """One unit of a route: a task block or a charging stop."""

    kind: ItemKind
    target_id: str
    visits: tuple[Visit, ...]

    @property
    def steps(self) -> tuple[SequenceStep, ...]:
        """The item's feasibility steps."""
        return tuple(v.seq for v in self.visits)


@dataclass(frozen=True)
class ItemTerms:
    """Objective terms of one item."""

    reward: float = 0.0
    energy_wh: float = 0.0
    wait_s: float = 0.0
    late: float = 0.0
    switches: int = 0
    start_t: float | None = None
    end_t: float | None = None


@dataclass(frozen=True)
class Boundary:
    """State between two items (after item ``k - 1``, before item ``k``)."""

    t: float
    soc_wh: float
    pos: Vec3
    payload_kg: float


@dataclass(frozen=True)
class RouteState:
    """An evaluated route: items, boundaries (``len(items) + 1``), terms and the report."""

    uav: UAVState
    t0: float
    items: tuple[RouteItem, ...]
    boundaries: tuple[Boundary, ...]
    terms: tuple[ItemTerms, ...]
    report: FeasibilityReport
    params: ObjectiveParams

    @property
    def feasible(self) -> bool:
        """The whole route passes the energy walk (and its terminal check)."""
        return self.report.feasible

    @property
    def value(self) -> float:
        """Objective contribution of this route (``-inf`` if infeasible)."""
        if not self.feasible:
            return -math.inf
        return objective_of(self.terms, self.params)

    def task_ids(self) -> tuple[str, ...]:
        """Tasks in route order."""
        return tuple(it.target_id for it in self.items if it.kind == "TASK")

    @property
    def n_tasks(self) -> int:
        """Number of task items."""
        return sum(1 for it in self.items if it.kind == "TASK")


def objective_of(terms: Sequence[ItemTerms], p: ObjectiveParams) -> float:
    """``J`` of a set of item terms."""
    return sum(
        t.reward
        - p.alpha_energy * t.energy_wh
        - p.beta_wait * t.wait_s
        - p.gamma_late * t.late
        - p.switch_penalty * t.switches
        for t in terms
    )


class RouteEvaluator:
    """Feasibility and objective of routes, with prefix reuse.

    Args:
        energy: Energy manager used for the walk (its leg costs, reserve, stations).
        params: Objective weights.
        tasks: Tasks by id (release times, deadlines, priorities).
        prev_owner: Task id -> UAV id in the previous plan (for the switch penalty).
    """

    def __init__(
        self,
        energy: EnergyManager,
        params: ObjectiveParams,
        tasks: Mapping[str, Task],
        prev_owner: Mapping[str, str] | None = None,
    ) -> None:
        self.energy = energy
        self.params = params
        self.tasks = tasks
        self.prev_owner = dict(prev_owner or {})
        self.walks = 0

    def evaluate(self, uav: UAVState, items: Sequence[RouteItem], t0: float) -> RouteState:
        """Walk the whole route from the UAV's state at ``t0``."""
        start = Boundary(t0, uav.soc_wh, uav.pos, uav.payload_kg)
        return self._walk(uav, t0, (), (start,), (), tuple(items))

    def resume(self, base: RouteState, k: int, suffix: Sequence[RouteItem]) -> RouteState:
        """``base.items[:k] + suffix``, re-walking only from boundary ``k``."""
        if not 0 <= k <= len(base.items):
            raise IndexError(f"boundary {k} outside 0..{len(base.items)}")
        if len(base.boundaries) <= k:
            # the base route failed before boundary k: walk it in full
            return self.evaluate(base.uav, [*base.items[:k], *suffix], base.t0)
        return self._walk(
            base.uav,
            base.t0,
            base.items[:k],
            base.boundaries[: k + 1],
            base.terms[:k],
            tuple(suffix),
        )

    def insert(self, base: RouteState, item: RouteItem, p: int) -> RouteState:
        """``item`` inserted before item ``p`` (``p == len`` appends)."""
        return self.resume(base, p, [item, *base.items[p:]])

    def remove(self, base: RouteState, idx: Sequence[int]) -> RouteState:
        """The route without the items at ``idx``."""
        drop = set(idx)
        k = min(drop) if drop else len(base.items)
        rest = [it for i, it in enumerate(base.items) if i >= k and i not in drop]
        return self.resume(base, k, rest)

    # --- internals --------------------------------------------------------------------

    def _walk(
        self,
        uav: UAVState,
        t0: float,
        prefix: tuple[RouteItem, ...],
        bounds: tuple[Boundary, ...],
        terms: tuple[ItemTerms, ...],
        suffix: tuple[RouteItem, ...],
    ) -> RouteState:
        self.walks += 1
        b = bounds[-1]
        state = UAVState(uav.id, uav.spec, b.pos, uav.vel, b.soc_wh, b.payload_kg, uav.mode)
        seq = [st for it in suffix for st in it.steps]
        report = self.energy.is_feasible(state, seq, b.t)
        out_b = list(bounds)
        out_t = list(terms)
        outs = report.steps
        # Boundaries are kept only up to the item that failed, so a later ``resume`` never
        # starts after an infeasible prefix. A terminal failure keeps them all.
        fail = report.failed_step if report.failed_step is not None else len(seq)
        soc_prev = b.soc_wh
        j = 0
        for it in suffix:
            n_steps = len(it.visits)
            if j + n_steps > len(outs) or j + n_steps > fail:
                break  # the walk stopped (or failed) inside this item
            chunk = outs[j : j + n_steps]
            steps = seq[j : j + n_steps]
            out_t.append(self._terms(uav, it, steps, chunk, soc_prev))
            last = chunk[-1] if chunk else None
            if last is None:
                out_b.append(out_b[-1])
            else:
                soc_prev = last.soc_end_wh
                out_b.append(
                    Boundary(
                        last.end_t,
                        last.soc_end_wh,
                        self._end_pos(steps[-1]),
                        out_b[-1].payload_kg + sum(s.payload_delta_kg for s in steps),
                    )
                )
            j += n_steps
        return RouteState(
            uav, t0, (*prefix, *suffix), tuple(out_b), tuple(out_t), report, self.params
        )

    def _end_pos(self, step: SequenceStep) -> Vec3:
        if step.kind in ("CHARGE", "SWAP"):
            assert step.target_id is not None
            return self.energy.stations.station(step.target_id).pos
        assert step.location is not None
        return step.end_location or step.location

    def _terms(
        self,
        uav: UAVState,
        item: RouteItem,
        steps: Sequence[SequenceStep],
        outs: Sequence[StepOutcome],
        soc_prev: float,
    ) -> ItemTerms:
        energy_used = 0.0
        wait = 0.0
        bm = self.energy.battery(uav.spec)
        for st, o in zip(steps, outs, strict=True):
            energy_used += max(0.0, soc_prev - o.soc_arrive_wh)
            if st.kind in ("CHARGE", "SWAP"):
                assert st.target_id is not None
                station = self.energy.stations.station(st.target_id)
                if st.kind == "SWAP":
                    work = station.swap_time_s or 0.0
                else:
                    work = bm.charge_time_s(o.soc_arrive_wh, o.soc_end_wh, station.charge_power_w)
                wait += max(0.0, o.end_t - o.arrive_t - work)
            else:
                energy_used += max(0.0, o.soc_arrive_wh - o.soc_end_wh)
            soc_prev = o.soc_end_wh
        if item.kind != "TASK" or not outs:
            return ItemTerms(energy_wh=energy_used, wait_s=wait)
        task = self.tasks[item.target_id]
        first = steps[0]
        start = outs[0].arrive_t
        if first.earliest_start is not None:
            start = max(start, first.earliest_start)
        end = outs[-1].end_t
        prev = self.prev_owner.get(task.id)
        return ItemTerms(
            reward=self.params.reward(task, start),
            energy_wh=energy_used,
            wait_s=wait,
            late=self.params.lateness(task, end) - self.params.horizon_lateness(task),
            switches=1 if prev is not None and prev != uav.id else 0,
            start_t=start,
            end_t=end,
        )


def plan_objective(
    states: Sequence[RouteState], params: ObjectiveParams, open_tasks: Sequence[Task]
) -> float:
    """``J`` of a fleet of evaluated routes over the ``open_tasks`` being planned.

    Infeasible routes count ``-inf``. Every open task is charged its horizon lateness;
    the items of assigned tasks carry the difference.
    """
    return sum(s.value for s in states) - params.unassigned_penalty(open_tasks)
