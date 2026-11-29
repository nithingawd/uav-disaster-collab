"""``HungarianRolling``: one task per available UAV per round (PRD 9.6 baseline).

Each round builds an (available UAVs x open tasks) matrix. A cell is the objective gain
(PRD 8.3) of the UAV's best single-task route for that task, with charging stops if the
energy policy plans them (``RouteKit.best_insert`` into an empty route). Infeasible or
non-improving pairs are excluded. ``scipy.optimize.linear_sum_assignment`` then picks the
assignment with the largest total gain. A UAV gets at most one task per round; later
rounds (when it becomes available again) give it the next one.
"""

import math

import numpy as np
from scipy.optimize import linear_sum_assignment

from uavsim.allocation.base import register_allocator
from uavsim.allocation.insertion import RoundResult, RouteAllocator, RouteKit, delta
from uavsim.allocation.objective import RouteState
from uavsim.core.types import Task

_EXCLUDED = 1e12


class HungarianRolling(RouteAllocator):
    """Rolling one-to-one assignment by the Hungarian method."""

    name = "hungarian_rolling"

    def build_routes(
        self, kit: RouteKit, routes: dict[str, RouteState], pool: list[Task]
    ) -> RoundResult:
        """Assign at most one task to each available UAV."""
        uids = sorted(routes)
        if not uids or not pool:
            return RoundResult(dict(routes), {"pairs": 0})
        gain = np.full((len(uids), len(pool)), -math.inf)
        cand: dict[tuple[int, int], RouteState] = {}
        for i, uid in enumerate(uids):
            for j, task in enumerate(pool):
                if self.is_rejected(uid, task.id):
                    continue
                o = kit.best_insert(routes[uid], task)
                if o is None:
                    continue
                d = delta(o, routes[uid])
                if d > 0:
                    gain[i, j] = d
                    cand[(i, j)] = o
        cost = np.where(np.isfinite(gain), -gain, _EXCLUDED)
        rows, cols = linear_sum_assignment(cost)
        out = dict(routes)
        for i, j in zip(rows, cols, strict=True):
            o = cand.get((int(i), int(j)))
            if o is not None:
                out[uids[int(i)]] = o
        return RoundResult(out, {"pairs": len(cand)})


register_allocator(HungarianRolling.name, HungarianRolling)
