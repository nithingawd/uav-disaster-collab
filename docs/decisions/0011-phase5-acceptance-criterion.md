# 0011: Phase 5 acceptance criterion: drop PWC from the gate

- Status: accepted (human decision, 2026-11-29)
- Date: 2026-11-29
- PRD sections: §4.3, §8.3, §14 Phase 5, §16
- Amends: PRD §14 Phase 5, third acceptance criterion

## Context

PRD §14 Phase 5 requires that, on the default scenario (30 seeds),
`EnergyAwareInsertion + QueueAware` beats `GreedyNearest + Reactive` on PWC **and** on
energy per task, with statistical significance.

The first acceptance run (`reports/phase5/acceptance/`, seeds 1–30, ADR 0010 weights) gave:

| metric | greedy + reactive | EAI + queue-aware | paired Wilcoxon (Holm) |
|---|---|---|---|
| PWC | 0.659 | 0.591 | worse, 3/27 wins, p < 0.0001 |
| energy per task (Wh) | 159.0 | 148.1 | better, 26/4 wins, p < 0.0001 |
| critical response time (s) | 578.5 | 371.1 | not tested (95% CIs disjoint) |

The investigation was run on tuning seeds 101–110 only, never on the acceptance seeds:

- **The PWC gap is mostly SURVEY tasks.** They are large, so their insertion gain turns
  negative once their discounted reward falls below their energy cost.
- **Changing weights doesn't fix it.** 11 weight sets were tried. None beat greedy on PWC,
  and every set that came close used more energy per task than greedy.
- **Neither do the other changes tested:**
  - removing the positive-gain-only insertion cutoff;
  - switching energy policy (reactive, predictive, queue-aware);
  - always charging partially at mid-route stops.

The cause is a mismatch between objective and metric. EAI maximises the PRD §8.3 objective:
time-discounted, priority-weighted reward minus energy cost. PWC counts completions
regardless of when they happen or what they cost. EAI therefore serves urgent work much
faster and spends less energy, but completes fewer low-urgency surveys than nearest-first
greedy.

## Decision

The third Phase 5 acceptance criterion becomes:

> On the default scenario (30 seeds, 1–30), `EnergyAwareInsertion + QueueAware` is
> significantly better than `GreedyNearest + Reactive` on **energy per task** (lower) and
> on **critical task response time** (lower). The test is the paired Wilcoxon signed-rank
> test with Holm correction, at α = 0.05 (PRD §16).

- PWC is no longer part of the gate. It is still computed and reported, and is still
  tested in the same Holm family. The gap is an open issue and a Phase 7 tuning target.
- `configs/experiments/phase5_acceptance.yaml` lists `energy_per_task_wh`,
  `critical_response_time_s` and `pwc` as its metrics.
- The criterion was fixed before the final acceptance run. That run comes after the
  hazard-incursion fix, and its weights are chosen on the tuning seeds only.

## Consequences

- Phase 5 can pass without EAI matching greedy on PWC. The §4.3 PWC target (≥ 0.90) is
  not met by any allocator yet. Greedy reaches about 0.66.
- The other Phase 5 criteria (validator, MILP gap, latency) are unchanged.
- Later phases that compare against greedy on PWC (e.g. Phase 7 replanning) should report
  this gap instead of assuming EAI wins on PWC.
