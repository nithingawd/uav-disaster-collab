# ADR 0027 — Phase 9 experiment design

E1 runs every allocator on the GCS planning group with QueueAware charging.
EA-CBBA runs consensus on that group. All five treatments use the same
earthquake, communication model, relay script and lost-link safety behaviour.
This isolates the allocator from the effect of switching coordination modes.
E4 measures coordination separately. E1 uses the configured anytime ALNS
budget, so processor contention can affect the amount of improvement.

E2 crosses the three policies with partial charging and station swap stock.
The fixed-threshold policy still enforces the dynamic dispatch reserve. E3
uses nearest-by-travel-time assignment before routing and energy feasibility.
A failed candidate is deferred to the next round, while the existing charge
and return safeguards stay active. This gives the decoupled treatment a
defined sequence without allowing unsafe dispatch. Both treatments use the
same centralized coordination. PWC and energy claims are relative changes in
the seed-paired means.

E4 varies packet-loss floor in the log-distance model. Blackouts are east-side
strips of the specified area at the same scheduled time and duration. Lost-link
returns remain active during the centralized allocation freeze. The hybrid
relay pair holds relay role fixed and toggles implicit planning.

E5 uses a prefix of seeded assessment tasks, with all tasks released at T+0.
That gives exactly the requested 20, 60, 120 or 200 tasks for each fleet size
and avoids variance in task mix or runtime arrivals. The fleet keeps all four
classes. Peak RSS is measured in a fresh process per run and includes Python,
libraries, setup, planning, recording and serialization.

E6 uses one-factor-at-a-time contrasts against the default scenario. Random
failure MTBF is 20,000, 10,000 or 5,000 s. Arrival intensity is 0.5, 1 or 2 tasks
per minute. Scripted charging-station outage count is 0, 1 or 3 in a 90-minute
mission. Pairing on the same seed uses the scenario's named random streams.

E7 reports signed gaps to the MILP incumbent under the shared objective, with
solver status and its own bound alongside. An optimal status applies to the
discretized MILP model. Full trajectory feasibility is checked separately.
