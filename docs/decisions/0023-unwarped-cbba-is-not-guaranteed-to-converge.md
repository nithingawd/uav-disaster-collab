# 0023: Unwarped CBBA is not guaranteed to converge; the property test checks the invariant as the PRD states it

- Status: accepted
- Date: 2026-12-02
- PRD sections: §10.6 (CBBA, DMG, bid warping), §15 key invariant 4
- Related: ADR 0013 D2 (round cap and safety pass)

## Context

`test_cbba_conflict_free_property` failed now and then and was recorded as flaky (Phase 7
open issue 3). It is deterministic: seed 409 (5 agents, 16 tasks, no message loss) fails
on every run, and also on commit `1799f42`. Hypothesis only sometimes generates it.

CBBA never converges on that instance (still cycling after 10,000 rounds). The cause is
the score, not the consensus code. The test's `DiscountScorer` (time-discounted reward,
best-position path insertion) was assumed to be DMG, but it is not in every instance. For
A00 with path `[T02, T09, T14]`, T08's marginal score is 0.654. Once T04, which lies
near T08, is in the path, it is 0.862. So A00's bundle ends `T04 @ 0.675, T08 @ 0.862`
with rising bids. When A04 outbids A00 on T04, A00 drops T04 and T08, rebuilds them in
the other order, outbids A04 again, and the cycle repeats.

CBBA's convergence guarantee (Choi et al. 2009) needs DMG. PRD 10.6 gives bid warping as
the fix for non-DMG scores and uses it in EA-CBBA. Plain CBBA is the textbook baseline
without warping. PRD 15 invariant 4 is "no double assignment *after CBBA converges*".

## Decision

- No algorithm change. Plain CBBA stays unwarped, as the PRD baseline.
- The unwarped property test checks the invariant as stated. On runs that converge,
  winners agree and no safety resolution is needed. On every run, no task is claimed
  twice after the safety pass (ADR 0013 D2), and bundles respect `max_bundle`.
- The warped test still requires convergence on every instance, since warping guarantees
  it. Seed 409 converges there.
- Both tests pin seed 409 with `@example`.

## Consequences

- In the simulator, a non-converging CBBA round ends at `cbba.max_rounds` and uses the
  safety pass, so plans stay conflict-free and pass the validator. The rate is reported
  as `cbba_converged_frac`, which is 1.0 in the Phase 6 and Phase 7 reports.
- If a run ever shows `cbba_converged_frac` < 1 with plain CBBA, this is the expected
  cause. Warping plain CBBA too would change the baseline and needs its own decision.
