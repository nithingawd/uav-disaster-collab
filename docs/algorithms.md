# Algorithms

This file explains the algorithms behind each module and the assumptions they rely on.
Each phase adds its own section. The PRD (Sections 8 and 10) is the specification; this
file records how it was implemented and why.

---

## 1. Energy models (Phase 2, `src/uavsim/energy/`)

### 1.1 Rotary-wing power (Zeng, Xu & Zhang, 2019)

Aerodynamic power at airspeed `V` (`energy/rotary.py`):

```
P(V) = P0 (1 + 3V²/U_tip²)
     + Pi (sqrt(1 + V⁴/(4 v0⁴)) − V²/(2 v0²))^½
     + ½ d0 ρ s A V³

P0 = δ/8 · ρ s A U_tip³            blade profile power in hover
Pi = (1 + k) · W^{3/2} / sqrt(2ρA)  induced power in hover
v0 = sqrt(W / (2ρA))                mean induced velocity in hover
```

- **Combined disc.** `A` is the disc area of all rotors combined (`rotor_disc_area_m2`),
  treated as one equivalent rotor. That is the usual first-order treatment of a multirotor:
  momentum theory depends only on total thrust and total disc area.
- **Payload.** `W = (mass_empty_kg + payload) · g`, recomputed for every call. This is the
  same as PRD 8.5's `Pi(m) = Pi_ref (m/m_ref)^{3/2}` with `v0` recomputed. `P0` does not
  depend on mass, because the model assumes a fixed rotor speed.
- **Numerics.** The induced term is evaluated as `Pi · (1/(sqrt(1+x²)+x))^½` with
  `x = V²/(2v0²)`. That is algebraically identical to the PRD form, but it does not lose
  precision at high speed.
- **Bus power.** This is what the battery supplies:
  ```
  P_bus = (P(V) + m g v_climb) / η_drive + P_avionics + P_sensor
  ```
  - `η_drive` (motor and ESC) converts electrical power to shaft power.
  - Climb adds `m g v_climb / η` (PRD 8.5).
  - Descent recovers nothing; it costs level-flight power (conservative).
- **Hover.** `P_bus(0) = (P0 + Pi)/η_drive + P_avionics + P_sensor`. The tests compare it
  with a closed form written out independently from momentum theory (PRD acceptance: ±2%;
  the result agrees to machine precision).

### 1.2 Fixed-wing VTOL (`energy/fixed_wing.py`)

Wing-borne thrust power at airspeed `V`, from a parabolic drag polar:

```
P = ½ ρ V³ S C_D0 + 2 W² / (ρ V S π e AR)
P_bus = (P + m g v_climb) / η_prop + P_avionics + P_sensor
```

- **When the wing flies.** The wing is used only at or above `1.3 × V_stall`, where
  `V_stall = sqrt(2W / (ρ S C_Lmax))`; 1.3 is the conventional approach-speed margin. Below
  that, and for every vertical phase, hover and task hold, the VTOL flies on its lift rotors
  through the Zeng model with its own `rotor` parameters.
- **Rotor-mode drag.** In rotor mode the wing meets the flow broadside, so the VTOL's
  `fuselage_drag_ratio` is large (4.0).
- **Transition.** Transition energy is not modelled (ADR 0006).
- **Hover is costly.** For the default specs VTOL hover costs 4.2× its cruise power, and its
  hover endurance (18 min) is the fleet's lowest. Allocators learn this from the energy
  model and the cost oracle, not from a rule (PRD 8.5).

### 1.3 Battery (`energy/battery.py`)

- **SoC.** `soc_wh` is the energy stored in the pack, from 0 to `battery_wh`. The usable
  window is the top `usable_fraction` (default 0.9), so the pack is empty at
  `floor = (1 − usable_fraction) · capacity`. The world starts every UAV at
  `soc_wh = battery_wh`.
- **Discharge loss** (PRD 8.5, the optional Peukert-like term):
  `η_batt(P) = 1 − k · P / P_max`, with `P_max = max_c_rate · capacity`. It is clamped at 0.5
  for draws far above the rating. Cells deliver `∫ P_bus / η_batt dt`. With `k = 0.05`,
  the loss is under 2% at hover for every class.
- **Charging.** CC-CV approximation: linear at the station's `charge_power_w` up to 80% SoC,
  then half rate to 100%. `charge_time_s` and `soc_after_charge` are exact inverses
  (a Hypothesis property checks this).
- **Swap.** Fixed `swap_time_s`, after which SoC is 100%. Inventory is tracked by the station
  scheduler (1.6).
- **Wear.** `BatteryState` counts equivalent full cycles (`discharged_wh / capacity`) and
  swaps, for execution in Phase 4.

### 1.4 Energy along a segment (`EnergyModel.path_cost` / `segment_energy`)

The energy for a polyline `[p0, p1, …]` is integrated numerically, leg by leg.

- **Leg profile.** For each leg `a → b`:
  1. Climb vertically at `a` to `max(a.z, b.z)` at `climb_rate`.
  2. Cruise horizontally.
  3. Descend vertically at `b`.

  This is how multirotors and VTOLs fly a transit, and it keeps vertical and horizontal
  power separate.
- **Horizontal pieces.** The horizontal part is split into pieces of at most 100 m. Each
  piece uses the wind sampled at its midpoint, at the current time (`WindFn(pos, t)`, so a
  time-varying field works).
  - The commanded airspeed is the cruise speed. Ground speed comes from the wind triangle:
    `V_g = w·ĥ + sqrt(V_a² − (w×ĥ)²)`.
  - If the UAV cannot make at least 0.5 m/s of headway, it retries at `max_speed`. If that
    also fails, the leg is infeasible (`SegmentCost(inf, inf)`).
- **Vertical pieces.** These use rotor-borne power at airspeed `|w|`, the wind at
  mid-altitude.
- **Hover and loiter** (`hold_cost`). A hover is flown at airspeed `|w|`, in rotor mode. A
  survey sweep is flown at a given airspeed. Wind is re-sampled every 60 s.
- **Energy.** Each piece contributes `P_bus / η_batt(P_bus) · Δt`.
- **Wind source.** `wind_fn(world.wind)` adapts the Phase 1 `WindField`.
- **Caching.** None here. Results will be cached by `(class, payload bucket, from, to,
  wind epoch)` in the Phase 3 Cost Oracle.

### 1.5 Feasibility with reserve (`energy/manager.py`, PRD 10.2)

`EnergyManager.is_feasible(uav, sequence, t0)` walks the sequence and tracks time, SoC,
position and payload. A sequence is made of `GOTO`, `TASK`, `CHARGE` and `SWAP` steps.

**What each step does**
- Every step first flies the leg to its target.
- **TASK**
  - Hovers until `earliest_start` if the UAV is early. Waiting costs hover energy.
  - Hovers or sweeps for `duration_s`.
  - Applies `payload_delta_kg`: positive for a pickup, negative for a drop.
  - Ends at `end_location`.
- **CHARGE**
  - Asks the station scheduler for the earliest start, so queueing is predicted. Waiting is
    done landed and costs no energy.
  - Charges with CC-CV up to `target_soc_frac`.
- **SWAP**
  - Needs a free slot and a charged spare pack.
  - Ends with a full pack after `swap_time_s`.

**Where the reserve is checked.** At each of these points, `soc ≥ floor + reserve(pos)`:

| Check point | Why |
|---|---|
| On arrival at every step | Stricter than the PRD 10.2 pseudocode, which checks only after the step. Without this, a UAV that reaches a charger below reserve and then recharges would pass. |
| After every step's action | As in PRD 10.2. |
| Terminal | `soc − E(last → cheapest online station) ≥ floor + reserve(at station)`. This is PRD 8.4 constraint 4. "Nearest" is by energy rather than distance, so wind is accounted for. |

**Other checks**
- Payload stays within `[0, max_payload_kg]`.
- `t ≤ hard_deadline` after a task.
- Target stations are online.

**Failure reasons:** `reserve`, `terminal`, `deadline`, `payload`, `unreachable`,
`station_offline`, `no_swap`, `no_station`. `failed_step` gives the step index, or
`len(sequence)` for the terminal check.

**Reserve policies** (registry `RESERVE_POLICIES`, chosen by `energy.reserve_policy`):

| Policy | Reserve (Wh above the floor) |
|---|---|
| `static` | `reserve_static_frac · capacity` (default 20%) |
| `dynamic` | `reserve_safety_factor · E(pos → cheapest online station) + reserve_margin_frac · capacity` (1.3 and 5% by default) |

**Leg costs.** These come from `leg_cost(spec, payload, a, b, t)`. The default flies a
straight line through the energy model and the wind. The Phase 3 Cost Oracle replaces it
through the same hook, so feasibility then accounts for routes around obstacles.

**Tests**
- `tests/property/test_energy_feasibility_props.py` uses an independent, time-stepped
  simulator. It crabs into the wind, integrates power tick by tick and computes its own
  route home. The property: `is_feasible` rejects every sequence whose simulated SoC drops
  below the reserve, and accepts every sequence that keeps a margin.
  - The generated examples cover every outcome: feasible, reserve breach and terminal
    breach, under both policies.
- A second property checks that a reserve failure is prefix-closed: appending steps never
  repairs it.

### 1.6 Station scheduler (`energy/stations.py`)

- **Bookings.** Each station has a reservation table of half-open intervals `[start, end)`.
  `reserve(uav, station, t_arrive, duration, kind)` books the earliest start `≥ t_arrive` at
  which:
  - fewer than `slots` bookings overlap the whole interval; and
  - for a swap, a charged spare pack stays in stock while the swapped-out pack is
    recharged, over `[start, start + swap_time + recharge_s)`.
- **Search.** The candidate starts are the arrival time and every booking end (or pack-ready
  time). The first candidate that satisfies both conditions wins. Gaps may be backfilled.
- **Packs.** Packs recharge on a separate bench charger that does not use a slot. Any pack
  fits any class.
- **Status changes.**
  - Taking a station offline cancels and returns every booking that has not finished.
  - An offline station accepts no bookings.
  - `move` (mobile stations only) keeps the bookings and returns them for re-routing.
- **Property test.** `test_station_capacity_property` runs random programs of reserve,
  cancel, offline and online operations. After every operation it checks, by brute force,
  that occupancy never exceeds `slots` and that packs out never exceed the inventory. It
  also checks that a possible booking is never refused.

### 1.7 Registry

`energy.model: rotary_zeng2019` names a `FleetEnergyModel`. It sends multirotor classes to
`RotaryWingModel` and fixed-wing classes to `FixedWingVTOLModel`, whose lift rotors use the
same Zeng model. New models are added with `register_energy_model(name, factory)`, with no
schema change (ADR 0004, ADR 0006).

---

## 2. UAV class parameters (`configs/uav_specs.yaml`)

### 2.1 Where the numbers come from

The PRD 3.4 table fixes speed, battery, payload and capabilities. The other parameters are
engineering estimates. Each was chosen inside the range typical for its type of vehicle,
then the masses and drag were adjusted until the Phase 2 sanity ranges held. They are not
fitted to any specific commercial airframe. The reasoning:

| Parameter | Value(s) | Basis |
|---|---|---|
| Pack mass (in `mass_empty_kg`) | 155–160 Wh/kg | Typical pack-level specific energy of Li-ion/LiPo UAV packs, 150–200 Wh/kg. SCOUT 1.6 kg, HEAVY 6.2 kg, VTOL 5.0 kg, RELAY 3.1 kg. |
| Airframe mass | SCOUT 2.4, HEAVY 8.3, VTOL 8.0, RELAY 3.4 kg | Frame, motors, ESCs, avionics and sensor or gimbal for each class. HEAVY is a hexacopter rated for 8 kg of payload (22.5 kg maximum take-off mass). |
| `rotor_disc_area_m2` | 4×15″, 6×25″, 4×17″ (VTOL lift), 4×24″ | Prop sizes usual for the take-off mass. RELAY uses large props, giving low disc loading for long hovers. The VTOL's small lift rotors give high disc loading, which is why its hover is costly. |
| `profile_drag_coeff` δ | 0.012 | Zeng et al. (2019) value. |
| `solidity` s | 0.06 (VTOL 0.07) | Zeng et al. use 0.05. Small two-blade props are 0.05–0.08. |
| `tip_speed_mps` | 110–140 | Hover tip speed of 15–25″ props at cruise RPM. Zeng et al. use 120. |
| `induced_correction` k | 0.12 (VTOL 0.15) | Zeng et al. use 0.1. Raised slightly for rotor–rotor interference. |
| `fuselage_drag_ratio` d0 | 1.2–1.4 (VTOL 4.0) | Gives a parasite flat-plate area `d0·s·A` of 0.03–0.14 m², typical of camera multirotors. Zeng et al. use 0.6 for a smaller vehicle. The VTOL value models the wing broadside-on in rotor mode. |
| `drive_efficiency` | 0.70–0.75 | Motor × ESC efficiency of 0.75–0.85, with a small allowance for losses. |
| `avionics_w` | 15 | PRD 8.5 example. |
| `sensor_power_w` | Thermal 20, relay radio 30, RGB gimbal 5 | PRD 8.5 examples; the RGB gimbal is an estimate. |
| `peukert_k`, `max_c_rate` | 0.05; 10 C (SCOUT), 5 C (others) | Mild high-rate loss; rates typical of each pack size. |
| VTOL wing | S 1.1 m², AR 9 (span ~3.1 m), C_D0 0.032, e 0.75, C_Lmax 1.3 | Small-UAV values. C_D0 is raised from a clean airframe's ~0.025 for the lift-rotor booms and stopped props. Cruise L/D is about 10. |
| VTOL `prop_efficiency` | 0.55 | Electrical-to-thrust: motor and ESC (~0.85) × pusher prop (~0.65). |

### 2.2 Sanity check

This sanity check was not used for calibration. A Matrice-300-class quadcopter
(≈ 6.3 kg with ≈ 550 Wh of packs, published hover endurance ≈ 55 min) achieves about
12 g/W. The specs here give 8–9 g/W at hover (SCOUT 8.2, HEAVY 8.7, RELAY 9.0), which is
conservative. The 20–35 min targets in the PRD imply heavier airframes per Wh than that
benchmark. These parameters reproduce the PRD targets, not the benchmark.

### 2.3 Results

Still air, no payload, full pack, usable energy only, no reserve. Reproduce with
`uv run uavsim plot-energy`.

| Class | Hover W | Cruise W | Min-power speed | Hover endurance | Cruise endurance | PRD target |
|---|---|---|---|---|---|---|
| SCOUT | 490 | 384 (15 m/s) | 11.6 m/s (361 W) | **27.3 min** | 34.9 min | hover 20–30 ✓ |
| HEAVY | 1676 | 1239 (12 m/s) | 11.2 m/s (1236 W) | **31.7 min** | 43.0 min | hover 25–35 ✓ |
| VTOL | 2279 (rotors) | 546 (22 m/s, wing) | 15.7 m/s* (318 W) | 18.4 min | **78.5 min** | cruise 60–90 ✓ |
| RELAY | 723 | 579 (12 m/s) | 9.6 m/s (557 W) | 36.8 min | 46.1 min | — |

\* The VTOL's best wing-borne speed is the 1.3 × stall floor. The unconstrained optimum of
the drag polar lies below it.

**Minimum-power speed.** For the multirotors it falls between 9.6 and 11.6 m/s, inside the
PRD's 8–14 m/s. The PRD cruise speeds sit at or above it, between the minimum-power speed
and the maximum-range speed, which is consistent.

**Payload.** At its full 8 kg, HEAVY's hover endurance falls to 18.9 min (−40%).

**Figures** (written to `runs/phase2_energy/`):
- `power_vs_speed.png`: the U-curve for each class, with the VTOL's rotor and wing curves.
- `endurance_vs_payload.png`
- `hover_vs_cruise.png`

### 2.4 References

- Y. Zeng, J. Xu, R. Zhang, "Energy Minimization for Wireless Communication With
  Rotary-Wing UAV," *IEEE Trans. Wireless Commun.*, 18(4), 2019.
- J. D. Anderson, *Aircraft Performance and Design*, McGraw-Hill, 1999 (parabolic drag
  polar, stall speed).
- J. G. Leishman, *Principles of Helicopter Aerodynamics*, 2nd ed., CUP, 2006 (momentum
  theory, figure of merit).
