# Phase 2: Energy models and battery

Date: 2026-11-28

## What was built

**`energy/`** (strict mypy; the physics is in `docs/algorithms.md` §1)
- `models.py`
  - `EnergyModel` strategy base.
  - Wind-aware polyline integration: `segment_energy` / `path_cost`, plus `hold_cost` for
    hovering and surveys. It samples wind per piece of at most 100 m and uses the
    wind-triangle ground speed, falling back to `max_speed` against strong headwinds.
  - `FleetEnergyModel` dispatch and the model registry.
  - Characteristic-figure helpers: endurance, minimum-power speed, `endurance_table`.
- `rotary.py`: `RotaryWingModel`, the Zeng et al. (2019) model with payload-scaled induced
  power, climb power and avionics/sensor loads.
- `fixed_wing.py`: `FixedWingVTOLModel`. It flies on the wing (parabolic drag polar) at or
  above 1.3 × stall speed, and on its lift rotors for hover, vertical phases and slow flight.
- `battery.py`
  - `BatteryModel`: usable window, Peukert-like discharge loss, CC-CV charge time and its
    inverse.
  - `BatteryState`: discharge, charge, swap, plus a cycle and swap counter.
- `manager.py`
  - `EnergyManager.is_feasible`, which implements PRD 10.2 with arrival, post-step and
    terminal reserve checks, payload limits, hard deadlines, task windows, queue-aware
    CHARGE and inventory-aware SWAP.
  - `StaticReserve` / `DynamicReserve` with the `RESERVE_POLICIES` registry.
  - An injectable `leg_cost` hook, ready for the Phase 3 Cost Oracle.
- `stations.py`: `StationScheduler`.
  - Per-station reservation table with first-fit queueing, expected wait, occupancy and
    queue length.
  - Swap-pack inventory with bench recharge.
  - Offline/online (going offline cancels unfinished bookings) and mobile-station moves.

**Schema and config**
- `UAVSpec.energy_params`: `RotorParams`, `FixedWingParams` and `EnergyParams` dataclasses,
  with Pydantic validation. A fixed-wing class must supply wing parameters.
- `energy.reserve_margin_frac`.
- `EnergyModelError` and `StationError`.
- `configs/uav_specs.yaml` now holds calibrated parameters for all four classes. The
  sources and assumptions are in `docs/algorithms.md` §2.

**CLI and figures**
- `uavsim plot-energy [--config] [--out-dir]` prints the endurance table and writes three
  figures to `runs/phase2_energy/`:
  - `power_vs_speed.png`: the U-curve for each class; the VTOL panel shows the rotor and
    wing curves.
  - `endurance_vs_payload.png`
  - `hover_vs_cruise.png`
- The figures use Matplotlib defaults, as ADR 0005 and ADR 0006 require.

## Acceptance criteria

| Criterion | Evidence |
|---|---|
| Hover power matches the closed form within ±2% | `test_power_models.py::test_hover_power_matches_closed_form` covers 4 classes × 3 payloads against an independently written momentum-theory closed form. `::test_rotary_aero_power_at_zero_speed_is_p0_plus_pi` checks P(0) = P0 + Pi exactly (rel 1e-12). |
| Minimum-power speed exists and is plausible (8–14 m/s for multirotors) | `::test_min_power_speed_is_plausible`: SCOUT 11.6, HEAVY 11.2, RELAY 9.6 m/s. `::test_power_vs_speed_is_u_shaped` checks the curve falls strictly to the minimum, then rises strictly. |
| Endurance: SCOUT hover ≈ 20–30 min, HEAVY hover ≈ 25–35 min, VTOL cruise ≈ 60–90 min | `::test_endurance_sanity_ranges`: SCOUT **27.3**, HEAVY **31.7**, VTOL **78.5** min (full pack, usable energy, still air, no reserve). The full table is in `docs/algorithms.md` §2.3. |
| Monotonic power vs. payload | `::test_power_strictly_increases_with_payload` (4 classes × 3 speeds) |
| Feasibility check rejects every sequence that would breach the reserve (Hypothesis) | `tests/property/test_energy_feasibility_props.py::test_feasibility_rejects_reserve_breach_property`. An independent tick simulator, with crab-angle kinematics and its own route home, is compared with `is_feasible`: a breach must be rejected, and a sequence that keeps a margin must be accepted. 120 examples covering both policies and every outcome (ok 29%, reserve 43%, terminal 25%). Also `::test_reserve_failure_is_prefix_closed`. |
| Station scheduler never exceeds slot capacity (property test) | `tests/property/test_station_capacity_props.py::test_station_capacity_property`. 200 random programs of reserve, cancel and offline/online on random station layouts, with brute-force slot and swap-inventory checks after every operation. It also checks that a possible booking is never refused. |
| Validation plots | `uv run uavsim plot-energy` (smoke test: `tests/unit/viz/test_plot_energy.py`) |

## Gate results

```
uv run ruff check .            All checks passed!
uv run ruff format --check .   63 files already formatted
uv run mypy src/uavsim         Success: no issues found in 42 source files (strict on energy/)
uv run pytest -q               226 passed (125 from Phase 1 + 101 new)
coverage                       energy/: battery 98%, fixed_wing 100%, manager 98%,
                               models 100%, rotary 100%, stations 100%; total 97%
```

- The Phase 1 snapshot hashes are unchanged (`c05ae87b01cdd81b` at t=0, `38874ced10523d60` at
  t=2700).
- The frontend is unchanged in this phase, so frontend lint, tests and `impeccable detect`
  were not re-run.

## Deviations from the PRD

All are recorded in ADR 0006. In short:

- New fields: `UAVSpec.energy_params` and `energy.reserve_margin_frac`.
- Power is electrical bus power, with `η_drive` as §8.5's unnamed `η`.
- `rotary_zeng2019` names a fleet model: rotary classes use Zeng, and fixed-wing classes use
  the VTOL model.
- The reserve is also checked on arrival at each step (stricter than §10.2).
- The nearest station is chosen by energy, not distance.
- §10.4 charging-stop insertion and the reactive / predictive / queue-aware policies (listed
  in §9.3) are left to Phase 5, which lists them as its own tasks.

## Bugs found by tests

None in library code. Hypothesis found two mistakes in the tests themselves:

- an exact float comparison of reservation durations;
- an assertion that wrongly covered the failing step's own outcome, which the manager
  deliberately records.

## Open issues

- The parameters reproduce the PRD's endurance targets. They are conservative (8–9 g/W at
  hover) compared with current commercial quadcopters (~12 g/W), and they are not fitted to
  a real airframe.
- There is no VTOL transition energy, and no rotor-speed change with mass (P0 is fixed).
  Both would matter only for detailed VTOL studies.
- `segment_energy` does about one power evaluation per 100 m. It is uncached until the
  Phase 3 Cost Oracle wraps it. The dynamic reserve evaluates the route home to every online
  station at each check, so it is the expensive policy.
- The engine (Phase 4) has to forward `STATION_*` events to `StationScheduler` and use
  `BatteryState` for execution.
