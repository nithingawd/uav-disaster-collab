"""Synthetic CBBA instances: agents and tasks on a 2D plane (no world)."""

import math
from collections.abc import Mapping, Sequence

import networkx as nx
import numpy as np


class DiscountScorer:
    """Path score ``sum_k lam^(arrival_k / scale)`` (Choi et al. 2009). With best-position
    insertion it is not DMG in every instance (ADR 0023).

    With ``penalty > 0`` it adds ``penalty * len(path)^2`` as a bonus, so later tasks are
    worth more than earlier ones (non-DMG, like the energy terms).
    """

    def __init__(
        self,
        agents: Mapping[str, tuple[float, float]],
        tasks: Mapping[str, tuple[float, float]],
        lam: float = 0.95,
        scale: float = 100.0,
        penalty: float = 0.0,
        caps: Mapping[str, frozenset[str]] | None = None,
    ) -> None:
        self.agents, self.tasks, self.lam, self.scale = agents, tasks, lam, scale
        self.penalty = penalty
        self.caps = caps

    def score(self, agent: str, path: Sequence[str]) -> float:
        x, y = self.agents[agent]
        t, s = 0.0, 0.0
        for j in path:
            tx, ty = self.tasks[j]
            t += math.hypot(tx - x, ty - y)
            x, y = tx, ty
            s += self.lam ** (t / self.scale)
        return s + self.penalty * len(path) ** 2

    def best_insertion(
        self, agent: str, path: Sequence[str], task: str
    ) -> tuple[float, int] | None:
        if self.caps is not None and task not in self.caps[agent]:
            return None
        base = self.score(agent, path)
        best: tuple[float, int] | None = None
        for n in range(len(path) + 1):
            c = self.score(agent, [*path[:n], task, *path[n:]]) - base
            if best is None or c > best[0]:
                best = (c, n)
        return best


def random_instance(
    rng: np.random.Generator, n_agents: int, n_tasks: int, p_loss_max: float
) -> tuple[
    list[str], dict[str, tuple[float, float]], dict[str, tuple[float, float]], "nx.Graph[str]"
]:
    """Agents, positions, tasks and a random connected graph (spanning tree + extras)."""
    agents = [f"A{i:02d}" for i in range(n_agents)]
    pos = {a: (float(rng.uniform(0, 1000)), float(rng.uniform(0, 1000))) for a in agents}
    tasks = {
        f"T{j:02d}": (float(rng.uniform(0, 1000)), float(rng.uniform(0, 1000)))
        for j in range(n_tasks)
    }
    g: nx.Graph[str] = nx.Graph()
    g.add_nodes_from(agents)
    for i in range(1, n_agents):
        g.add_edge(
            agents[i], agents[int(rng.integers(0, i))], p_loss=float(rng.uniform(0, p_loss_max))
        )
    for _ in range(int(rng.integers(0, n_agents))):
        a, b = rng.choice(n_agents, 2, replace=False)
        g.add_edge(agents[int(a)], agents[int(b)], p_loss=float(rng.uniform(0, p_loss_max)))
    return agents, pos, tasks, g
