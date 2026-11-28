# 0006: Phase 2 energy-model, battery and station choices

- Status: accepted
- Date: 2026-11-28
- PRD sections: §7.1, §8.4, §8.5, §9.3, §10.2, §10.4, §11, §14 Phase 2

## Context

PRD §8.5, §9.3 and §10.2 specify the energy models, the battery, feasibility and the station
scheduler. Several details are left open. As before, each item below takes the simplest
option consistent with the PRD. The physics and the parameter sources are in
`docs/algorithms.md`.

## Decision

**Schema (extends §7.1 and §11; all additions optional)**
- `UAVSpec.energy_params: EnergyParams | None` (frozen dataclasses in `core/types.py`). It
  holds:
  - rotor parameters (δ, s, U_tip, k, d0);
  - `drive_efficiency`, `avionics_w`, `sensor_power_w`, `peukert_k`, `max_c_rate`;
  - `fixed_wing` (S, C_D0, e, AR, C_Lmax, η_prop) for fixed-wing classes.
- The field is optional in the schema, so a spec still validates on its own. The energy
  models raise `EnergyModelError` for a class without it. A fixed-wing class must have
  `fixed_wing`, and a rotary class must not.
- New key `energy.reserve_margin_frac` (default 0.05). It is the "+ margin" in §9.3's
  dynamic reserve, which the §11 example does not name.
- `mass_empty_kg` includes the battery. `rotor_disc_area_m2` is the total over all rotors,
  used as one equivalent disc.

**Energy model**
- Power is electrical bus power: `P_aero / η_drive + avionics + sensor`. §8.5 gives
  aerodynamic power and a climb term divided by an unnamed `η`; `η_drive` is that `η`.
- `energy.model: rotary_zeng2019` builds a `FleetEnergyModel`. Multirotors use Zeng 2019.
  Fixed-wing classes use `FixedWingVTOLModel`, whose lift rotors use the same Zeng model. The
  config names a model family, and the airframe type picks the variant.
- The VTOL flies on the wing only at or above 1.3 × stall speed, and only when `hover=False`.
  Transition energy is ignored.
- Leg kinematics: climb at the start, cruise at the higher altitude, descend at the end.
  - Cruise holds the cruise airspeed; ground speed comes from the wind triangle.
  - A headwind too strong at cruise speed falls back to `max_speed`; if that also fails,
    the leg is infeasible (infinite cost).
  - Hovering in wind means flying at airspeed `|w|`.
  - Descent recovers nothing.
- `segment_energy(uav, path, wind, t0)` takes a full polyline, including the start point.
  `wind` is a `(pos, t) -> Vec3` callable, and `wind_fn(world.wind)` adapts the Phase 1
  field.

**Battery**
- `soc_wh` is stored energy in `[0, capacity]`. The pack is empty at
  `(1 − usable_fraction) · capacity`, and reserves sit above that floor.
- The Peukert-like efficiency is clamped at 0.5 or above.
- CC-CV charging: full rate below 80% SoC, half rate above. Station power is the only
  limit. Charging is lossless.

**Feasibility (§10.2)**
- The reserve is checked on arrival at each step, as well as after each step and at the
  terminal check. The §10.2 pseudocode checks only after a step, which would let a UAV reach
  a charger below reserve.
- "Nearest online station" means the cheapest by energy, not the closest by distance.
- Waiting for a task window costs hover energy. Waiting in a charging queue is done landed
  and costs nothing.
- For a CHARGE or SWAP step, the flight target is the station's current position from the
  scheduler.
- Leg costs go through an injectable `leg_cost` hook (straight line by default). The Phase 3
  Cost Oracle plugs in there.
- Charging-stop insertion (§10.4) and the `reactive` / `predictive` / `queue_aware`
  policies are deferred to Phase 5, which lists them as its own tasks.

**Stations**
- Bookings are first-fit with backfilling: the earliest start at or after arrival with a
  free slot over the whole interval. There is no strict FIFO.
- A swap needs one charged pack, from the swap's start until that pack is replaced by the
  recharged swapped-out pack. The bench charger does not use a slot. Packs fit every class.
- Going offline cancels the bookings that have not finished. Moving is allowed only for
  `mobile` stations, and the station's bookings are returned for re-routing.
- The scheduler holds its own copies of the stations. The simulation engine (Phase 4)
  forwards `STATION_*` events to it.

**Figures**
- `uavsim plot-energy` produces engineering validation figures with Matplotlib defaults
  only, as in ADR 0005. They are not report figures.

## Consequences

- The §11 example configs still validate unchanged.
- Phase 3 must supply a `LegCostFn` that wraps the Cost Oracle. Phase 5 builds charging-stop
  insertion and the energy policies on `EnergyManager` and `StationScheduler`.
- The specs are calibrated to the PRD sanity ranges. If they are re-tuned, rerun
  `uv run uavsim plot-energy` and update `docs/algorithms.md` §2.3.
