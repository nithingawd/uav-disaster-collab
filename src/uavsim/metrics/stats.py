"""Statistics for experiment reports (PRD 16).

- ``bootstrap_ci``: mean and percentile bootstrap 95% CI (seeded RNG, 10,000 resamples).
- ``wilcoxon_paired``: two-sided Wilcoxon signed-rank test on paired samples (paired by
  seed), via ``scipy.stats.wilcoxon``.
- ``holm``: Holm-Bonferroni step-down adjustment of a family of p-values.
- ``ratio_ci``: ratio of two means, paired by seed, with a bootstrap 95% CI (Phase 6
  acceptance: "X achieves >= 80% of Y").
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy import stats

from uavsim.core.rng import RNGFactory


@dataclass(frozen=True)
class MeanCI:
    """Mean with a bootstrap confidence interval."""

    mean: float
    lo: float
    hi: float
    n: int


def bootstrap_ci(
    xs: Sequence[float], level: float = 0.95, resamples: int = 10_000, seed: int = 0
) -> MeanCI:
    """Mean and percentile bootstrap CI of ``xs`` (NaNs dropped)."""
    a = np.asarray([x for x in xs if x is not None and math.isfinite(x)], dtype=float)
    if a.size == 0:
        return MeanCI(math.nan, math.nan, math.nan, 0)
    rng = RNGFactory(seed).stream("bootstrap")
    idx = rng.integers(0, a.size, size=(resamples, a.size))
    means = a[idx].mean(axis=1)
    q = (1.0 - level) / 2.0
    return MeanCI(
        float(a.mean()), float(np.quantile(means, q)), float(np.quantile(means, 1 - q)), int(a.size)
    )


def ratio_ci(
    a: Sequence[float],
    b: Sequence[float],
    level: float = 0.95,
    resamples: int = 10_000,
    seed: int = 0,
) -> MeanCI:
    """``mean(a) / mean(b)`` with a paired percentile bootstrap CI (pairs with a NaN are
    dropped; seeds are resampled together)."""
    pairs = [(x, y) for x, y in zip(a, b, strict=True) if math.isfinite(x) and math.isfinite(y)]
    if not pairs or sum(y for _, y in pairs) == 0:
        return MeanCI(math.nan, math.nan, math.nan, len(pairs))
    xa = np.asarray([x for x, _ in pairs], dtype=float)
    ya = np.asarray([y for _, y in pairs], dtype=float)
    rng = RNGFactory(seed).stream("bootstrap_ratio")
    idx = rng.integers(0, xa.size, size=(resamples, xa.size))
    num, den = xa[idx].mean(axis=1), ya[idx].mean(axis=1)
    ratios = np.divide(num, den, out=np.full_like(num, np.nan), where=den != 0)
    ratios = ratios[np.isfinite(ratios)]
    q = (1.0 - level) / 2.0
    return MeanCI(
        float(xa.mean() / ya.mean()),
        float(np.quantile(ratios, q)) if ratios.size else math.nan,
        float(np.quantile(ratios, 1 - q)) if ratios.size else math.nan,
        int(xa.size),
    )


@dataclass(frozen=True)
class PairedTest:
    """Result of a paired comparison ``a - b``."""

    statistic: float
    p_value: float
    n: int
    mean_diff: float
    wins: int
    losses: int
    rank_biserial: float


def wilcoxon_paired(a: Sequence[float], b: Sequence[float]) -> PairedTest:
    """Two-sided Wilcoxon signed-rank test of ``a`` against ``b`` (same length, paired)."""
    if len(a) != len(b):
        raise ValueError(f"paired samples differ in length: {len(a)} vs {len(b)}")
    pairs = [
        (x, y)
        for x, y in zip(a, b, strict=True)
        if x is not None and y is not None and math.isfinite(x) and math.isfinite(y)
    ]
    d = np.asarray([x - y for x, y in pairs], dtype=float)
    wins, losses = int((d > 0).sum()), int((d < 0).sum())
    if d.size == 0:
        return PairedTest(math.nan, math.nan, 0, math.nan, 0, 0, math.nan)
    if not np.any(d):
        return PairedTest(0.0, 1.0, int(d.size), 0.0, 0, 0, 0.0)
    res = stats.wilcoxon(d, alternative="two-sided", zero_method="wilcox")
    nonzero = d[d != 0]
    ranks = stats.rankdata(np.abs(nonzero))
    effect = float(ranks @ np.sign(nonzero) / ranks.sum())
    return PairedTest(
        float(res.statistic), float(res.pvalue), int(d.size), float(d.mean()), wins, losses, effect
    )


@dataclass(frozen=True)
class IndependentTest:
    statistic: float
    p_value: float
    n_a: int
    n_b: int
    rank_biserial: float


def mann_whitney_u(a: Sequence[float], b: Sequence[float]) -> IndependentTest:
    """Two-sided Mann-Whitney U with rank-biserial effect (positive favors larger a)."""
    x, y = ([v for v in sample if math.isfinite(v)] for sample in (a, b))
    if not x or not y:
        return IndependentTest(math.nan, math.nan, len(x), len(y), math.nan)
    result = stats.mannwhitneyu(x, y, alternative="two-sided")
    u = float(result.statistic)
    return IndependentTest(u, float(result.pvalue), len(x), len(y), 2 * u / (len(x) * len(y)) - 1)


def holm(p_values: Sequence[float]) -> list[float]:
    """Holm-adjusted p-values, in the input order."""
    order = sorted(
        (i for i, p in enumerate(p_values) if math.isfinite(p)), key=lambda i: p_values[i]
    )
    m = len(order)
    adj = [math.nan] * len(p_values)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p_values[i]))
        adj[i] = running
    return adj
