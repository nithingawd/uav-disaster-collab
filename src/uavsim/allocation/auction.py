"""``SequentialAuction``: sequential single-item auction with marginal-cost bids (PRD 9.6).

The classic SSI auction (Koenig et al., 2006, MiniSum):
- Every available UAV bids, for every unassigned task, the *marginal cost* of adding it
  to its route: the increase in the route's finish time from its cheapest feasible
  insertion (charging stops included if the energy policy plans them).
- The lowest bid over all (UAV, task) pairs wins. The task is added to that route, only
  that UAV's bids are recomputed, and the auction repeats until no task has a feasible
  bid or every route holds ``allocation.max_route_tasks`` tasks.
- Bids ignore priority (ties go to the higher priority, then the smaller id). That, and
  bidding on cost rather than on the PRD 8.3 objective, is what makes it a baseline.
"""

import math

from uavsim.allocation.base import capable, register_allocator
from uavsim.allocation.insertion import RoundResult, RouteAllocator, RouteKit
from uavsim.allocation.objective import RouteState
from uavsim.core.types import Task


class SequentialAuction(RouteAllocator):
    """SSI auction on marginal route time."""

    name = "sequential_auction"

    def build_routes(
        self, kit: RouteKit, routes: dict[str, RouteState], pool: list[Task]
    ) -> RoundResult:
        """Auction the open tasks one at a time."""
        out = dict(routes)
        bids: dict[tuple[str, str], tuple[float, RouteState] | None] = {}
        todo = sorted(pool, key=lambda t: (-t.priority, t.id))
        rounds = 0
        while todo:
            best: tuple[float, int, str, Task, str, RouteState] | None = None
            for task in todo:
                for uid in sorted(out):
                    key = (task.id, uid)
                    if key not in bids:
                        bids[key] = self._bid(kit, out[uid], task)
                    b = bids[key]
                    if b is None:
                        continue
                    cand = (b[0], -task.priority, task.id, task, uid, b[1])
                    if best is None or cand[:3] < best[:3]:
                        best = cand
            if best is None:
                break
            _, _, _, task, uid, state = best
            out[uid] = state
            todo.remove(task)
            rounds += 1
            for key in [k for k in bids if k[1] == uid]:
                del bids[key]
        return RoundResult(out, {"auction_rounds": rounds})

    def _bid(self, kit: RouteKit, state: RouteState, task: Task) -> tuple[float, RouteState] | None:
        """``(marginal finish time, route)`` of the cheapest insertion, or ``None``."""
        uid = state.uav.id
        if state.n_tasks >= kit.max_tasks or not capable(state.uav.spec, task):
            return None
        if self.is_rejected(uid, task.id):
            return None
        item = kit.task_item(state.uav, task)
        if item is None:
            return None
        opts = kit.options(state, item)
        if not opts:
            return None
        base = state.report.final_t if state.feasible else kit.t
        o = min(opts, key=lambda s: (s.report.final_t, -s.value))
        cost = o.report.final_t - base
        return (cost, o) if math.isfinite(cost) else None


register_allocator(SequentialAuction.name, SequentialAuction)
