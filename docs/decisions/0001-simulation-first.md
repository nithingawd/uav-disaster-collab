# 0001: Simulation first

- Status: accepted
- Date: 2026-11-28
- PRD sections: §4.2, §6.2, §9.14

## Context

The project studies joint routing, task allocation and energy management for a collaborative UAV
fleet. Real hardware, ROS 2 and PX4 SITL add setup cost and nondeterminism that get in the way of
comparing algorithms.

## Decision

Build a self-contained, deterministic Python simulator first. All randomness flows from one seeded
`numpy.random.Generator` (`uavsim.core.rng`). Hardware/middleware integration (PX4, ROS 2,
PettingZoo) stays behind the `integration/` backend interface and is a stretch goal.

## Consequences

- Experiments are reproducible from a config plus a seed.
- Results are bounded by model fidelity (energy, wind, comms); calibration matters.
- Integration later needs only a new backend, not changes to planners.
