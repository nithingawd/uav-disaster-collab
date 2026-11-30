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

---

## 3. Routing (Phase 3, `src/uavsim/routing/`)

### 3.1 Voxel grid (`grid.py`)

The airspace is a grid of 25 m × 25 m columns and 10 m levels, covering every altitude band
(30–150 m on the default map, giving 13 levels). The arrays are flat and padded by one
blocked voxel on every side, so a kernel never needs a bounds check. Voxel `(ix, iy, iz)`
has index `(iz+1)·sz + (iy+1)·sy + (ix+1)`.

**Blocking.** A voxel is blocked if its *closed* box is:
- within `obstacle_clearance_m` of a building (from the raster heights), or
- within `hazard_buffer_m + 1 m` of a fire disc or an NFZ prism that is active at the
  snapshot time (or within `lookahead_s`).

Every point of a free box is therefore outside every buffered hazard. Moving between two
neighbouring free voxels keeps the UAV inside the union of their closed boxes, so it is
safe. This includes diagonal moves through a shared corner.

**Edge cost.** For a move from voxel `u` to neighbour `v`:

`c(u→v) = w_t·Δt + w_e·ΔE + w_r·½(ρ_u + ρ_v)·Δt`

- `Δt` comes from the wind triangle, using `u`'s wind and the class cruise airspeed. If the
  wind is too strong, it falls back to `max_speed`. A move with no solution costs ∞.
  Vertical moves use `climb_rate`.
- `ΔE` uses the energy model's power at that airspeed and climb rate, drawn through
  `BatteryModel.draw_wh`. This is the same accounting as `EnergyModel.path_cost`, so planned
  costs match evaluated costs.
- `ρ` is the risk density. It is 1 inside the buffered hazard and falls linearly to 0 at
  `risk_range_m`, computed with a Euclidean distance transform per level.

**Wind.** Wind is sampled from `WindField` at every voxel centre: bilinear within a level,
linear between bands. It matches `WindField.wind_at` to 1e-12 m/s.

**Profiles.** Each class and payload has a `CostProfile`:
- the packed power rates;
- `h8`, the cheapest horizontal move per direction over the whole grid;
- `c2[k, column]`, the cheapest move in direction `k` over a column's free levels;
- the up and down step costs.

A grid derived with `with_hazards` inherits its parent's profiles and recomputes `c2` only
for the columns whose blocking changed. The result is bit-identical to a full rebuild.

**Line walks.** `walk_line` is a 3D DDA (Amanatides & Woo, 1987) through the voxels a
segment crosses. It returns whether the segment is clear and its integrated cost. It
rejects lines that touch a blocked voxel at an edge or corner. Theta*, the smoother and
`segment_free` use it.

**Connectors.** A start or goal outside the grid levels (for example on the ground) is
joined to the nearest free level above or below it by a vertical segment. That segment is
checked exactly against `HazardManager.segment_blocked` and `MapLayer.segment_clear`. An
endpoint inside a hazard or building raises `NoPathError`.

### 3.2 A* (`astar.py`)

A* over the 26-neighbour graph. Neighbours are grouped by horizontal direction, so each
group solves the wind triangle once.

**Heuristic.** A reverse 2D Dijkstra from the goal column over `c2` (the horizontal
relaxation), plus `up`/`down` times the level difference. This is the exact distance in a
relaxed graph whose edges cost no more than the real ones, so it is admissible and
consistent. A* is therefore optimal: the unit tests compare it with plain Dijkstra to 1e-9.

**Cost of the heuristic.** The Dijkstra stops once it passes `1.1 ×` the start's distance.
Lookups use `min(h2, stop)`, which is still a lower bound. Results are cached per goal
column.

**Ties.** Ties on `f` are broken towards larger `g`.

### 3.3 Lazy Theta* (`theta_star.py`)

Lazy Theta* (Nash, Koenig & Tovey, 2010) on the same grid and heuristic:
- When a node is expanded, it is linked to its grandparent with an O(1) cost estimate.
- At SetVertex, the line of sight and exact cost are checked with `walk_line`. If the check
  fails, the node falls back to its best closed neighbour.

Any-angle paths are bounded-suboptimal. On the default map they cost 3.4% less than A*'s
grid paths (median) and have far fewer turn points.

### 3.4 D* Lite (`dstar_lite.py`)

The optimised D* Lite of Koenig & Likhachev (2002, Fig. 4), searching backward from the
goal.

**Open list.** An indexed binary heap with keys stored inline. `UpdateVertex` is a no-op
when `rhs` did not change.

**Heuristic.** `h_S(u) = max(octile(S, u), H0(u) − H0(S))`:
- `octile(S, u)` is the relaxed-graph distance over `h8`.
- `H0` is a forward 2D Dijkstra potential from the first start, plus the vertical term.

Both terms are consistent lower bounds on `cost(S → u)`, and so is their maximum.

**Re-keying instead of `k_m`.** Instead of accumulating `k_m`, every replan re-keys the open
list for the new start. It costs O(open), but the keys stay tight.

**Termination.** A relative tie band of 1e-9 stops ulp-level key differences from
expanding stale nodes. The path cost is `min(g, rhs)` at the start.

**Changes.** `set_grid` takes the changed voxels from `with_hazards`, which diffs only the
bounding box of the changed hazards plus margins, or from a full diff otherwise. The
affected vertices are each changed voxel and its predecessors.
- If no voxel became free and the wind is unchanged, costs only rose. Vertices with
  `rhs = ∞` are then skipped.
- Otherwise `H0` is recomputed, because a cost decrease can make the old potential
  inadmissible.

**Correctness and speed.** Every benchmark replan equals a fresh A* cost to 1e-6. The
speed-up is below the PRD's 3× (`docs/progress/phase-3.md`). Each expansion costs about 3×
an A* expansion because of predecessor scans and heap updates. A fire on the route also
forces a repair region that grows with the detour.

### 3.5 Smoothing (`smoother.py`)

1. **Shortcutting.** A greedy forward pull: from each waypoint, jump to the farthest later
   waypoint that is in line of sight and whose cost does not exceed the original sub-path's.
2. **B-spline.** A clamped cubic B-spline through the shortcut points. Each spline piece,
   sampled at half a voxel, must pass `segment_free`. If one fails, the control polygon is
   refined by Chaikin corner cutting, up to `max_refine` times. Otherwise the spline is
   dropped and the shortcut path is kept.

Start and goal connectors are never smoothed.

### 3.6 Coverage (`coverage.py`, PRD 10.7)

**Regions.**
- *Target* = task polygon minus obstacles. Obstacles are buffered hazards and voxels
  blocked at the sweep altitude (`VoxelGrid.blocked_footprint`).
- *Flyable* = the polygon grown by half a swath, minus the obstacles.

**Lanes.**
- Lane spacing is `≤ footprint·(1 − overlap)`, and the outer lanes are inset by half a
  swath.
- Each lane spans its swath strip's extent within the target, clipped to the flyable
  region.
- Pieces on consecutive lanes that overlap one-to-one form a boustrophedon cell (Choset,
  2000). A split or merge around an obstacle starts a new cell.

**Sweep angle.** The candidates are every polygon edge direction plus a 15° fan. The
planner keeps the angle with the fewest lane pieces, then the shortest total lane length.

**Route.** Each cell is flown as a zigzag. Cells are ordered greedily by nearest entry.
Transits that cross an obstacle are routed by the `connector` (a planner).

**k-way split.** The route is cut where each UAV's share of length is in proportion to
`1/energy_per_m`, so all shares have equal energy, and each UAV gets a contiguous piece.

**Metric.** `coverage_fraction` is the area of `∪ lanes ⊕ (swath/2)`, intersected with the
target, divided by the target area.

### 3.7 Deconfliction (`deconflict.py`)

A `TimedPath` is linear between waypoints with absolute times.

**Candidate pairs.** `ReservationTable` books the 3D cells (edge at least
`min_separation_m`) that a path occupies in each `slot_s` time slot. A query looks in
neighbouring cells and slots.

**Exact check.** For each candidate pair, the table computes the exact minimum distance:
relative motion is linear between the merged breakpoints, so each piece has a closed form.

**Resolution.** Requests are handled in priority order:
1. Keep the path if it is clear.
2. Otherwise replan in each other altitude band (`z_min = z_max = band`), nearest first.
3. Otherwise hold at the start for `wait_step_s, 2·wait_step_s, …` up to `max_wait_s`.
4. Otherwise book the path as `unresolved`.

---

## 4. Cost Oracle (Phase 3, `src/uavsim/cost/`)

### 4.1 Fast mode (PRD 10.1)

For a leg `a → b`:
- **Horizontal distance:** `d = |ab|_xy · f_region`.
- **Wind:** the mean of 5 samples along the line at cruise altitude, solved with the wind
  triangle at cruise airspeed, with the `max_speed` fallback.
- **Vertical term:** `|Δz| / climb_rate`, at climb or descent power.
- **Risk:** the mean risk density along the line × time.

A query takes about 85 µs.

### 4.2 Exact mode

The configured planner, with smoothing, plans the leg. The path is evaluated with the
energy model and the grid's wind. It is stored under `path_ref`. An unreachable leg returns
an infeasible estimate (∞ time and energy) and does not raise.

### 4.3 Calibration (`calibration.py`)

For each class, the oracle runs exact queries on random free-voxel pairs at band altitudes,
at least 300 m apart. For each pair it computes

`r = (E_exact − E_vertical) / E_horizontal(f = 1)`

so the factor absorbs both the longer ground track and the climbs over obstacles.
- Each region (`region_size_m`, keyed by the leg's midpoint) takes the median `r` of its
  samples, if it has at least `min_region_samples`.
- Other legs use the global median.
- Factors are clamped to [0.5, 5].
- Calibrations save to and load from JSON.

**Default map results** (100 calibration pairs and 100 held-out pairs per class):

| Class | Within ±15% | Median error | p90 error |
|---|---|---|---|
| SCOUT | 100% | 1.7% | 5.6% |
| HEAVY | 99% | 1.5% | 6.0% |
| RELAY | 100% | 2.1% | 6.9% |
| VTOL | 98% | 1.4% | 4.0% |

### 4.4 Caching

An LRU cache (`cache_size`) is keyed by fidelity, class, payload (0.01 kg) and both
endpoints snapped to the voxel lattice. `set_grid` clears it when `(hazard_key, wind_epoch)`
changes. `as_leg_cost()` adapts the oracle to `EnergyManager`'s leg-cost hook.

### 4.5 References

- P. E. Hart, N. J. Nilsson, B. Raphael, "A Formal Basis for the Heuristic Determination of
  Minimum Cost Paths," *IEEE Trans. SSC*, 4(2), 1968.
- A. Nash, S. Koenig, C. Tovey, "Lazy Theta*: Any-Angle Path Planning and Path Length
  Analysis in 3D," *AAAI*, 2010.
- S. Koenig, M. Likhachev, "D* Lite," *AAAI*, 2002.
- J. Amanatides, A. Woo, "A Fast Voxel Traversal Algorithm for Ray Tracing,"
  *Eurographics*, 1987.
- H. Choset, "Coverage of Known Spaces: The Boustrophedon Cellular Decomposition,"
  *Autonomous Robots*, 9, 2000.

---

## 5. Simulation engine and agents (Phase 4, `src/uavsim/sim/`, `agents/`, `allocation/greedy.py`)

Decisions and parameter values are in ADR 0009.

### 5.1 Tick loop (`sim/engine.py`, PRD 6.3)

```
for each tick t (dt = sim.dt_s):
    apply due events; react (failure -> stop agent, cancel -> stop task work,
                             station change -> sync scheduler + runtime, drop stale plans)
    expire tasks past their hard deadline / relay window
    refresh the planning grid (hazards every grid_refresh_s or on a hazard event / NFZ
        switch; wind every wind_refresh_s), then check and repair every remaining route
    reflexes: lost link; energy (every reflex_period_s); collision avoidance
    if a UAV is available and (something changed or batch_interval_s passed):
        plan = allocator.allocate(snapshot, executing plan, oracle, energy)
        validate (optional); dispatch each changed UAV plan to a linked UAV
    step every agent by dt (id order); SAR scans; station bench chargers; world.step()
    record the tick (logs, collisions, incursions, connectivity, cumulative PWC)
```

### 5.2 Agent kinematics and energy (`agents/uav_agent.py`)

Each tick is integrated piecewise along the route; one tick may cross several waypoints.
For a segment `a -> b` with horizontal length `d_h` and climb `dz`:

- **Vertical segment** (`d_h ~ 0`): move at the climb rate `c`. Power is
  `P(|w|, c if dz > 0 else 0, hover=True)`, where `w` is the true wind at the UAV.
- **Otherwise**:
  - The target ground speed is `v* = wind_triangle(V_cmd, heading, w)`, falling back to
    `max_speed` against a strong headwind. It is capped at `c * d_h / |dz|`, so the climb
    rate holds.
  - Before a vertical segment or the step end it is also capped at
    `max(1, sqrt(2 * a_max * d_rem))` (braking).
  - Speed changes by at most `a_max * dt_piece`.
  - Power is `P(|v * heading - w|, max(v_z, 0), hover=False)`. Below wing speed, the VTOL
    model switches to its rotors on its own.
- **Energy**: `battery.draw_wh(P, dt_piece)`, with the Peukert-like efficiency (§1.3).
- **Hold**: zero on the ground. In the air, `P(|w|, 0, hover=True)`.
- **Avoidance offset**: added to the path altitude at the climb rate. Climbing adds
  `P(0, v_z) - P(0, 0)`.

`V_cmd` is the cruise speed, or the sweep speed of a SURVEY / SAR step (§3.6).

### 5.3 Task and station semantics

| Step | Execution | Task status |
|---|---|---|
| `GOTO` | fly the waypoints | — |
| `DO_TASK` SURVEY/SAR | fly the coverage route at the sweep speed; progress = flown share | IN_PROGRESS at the sweep start, COMPLETED at its end |
| `DO_TASK` ASSESS/CONFIRM | hover `duration_est` | IN_PROGRESS → COMPLETED |
| `DO_TASK` RELAY | hold until the window start, then until the window end | IN_PROGRESS at the window start |
| `PICKUP` / `DROP` | hold `duration_est / 2`, then payload `±payload_kg` | IN_PROGRESS at pickup, COMPLETED at drop |
| `CHARGE` | land on the UAV's pad, queue FIFO for a slot, CC-CV to the predicted SoC (or full) | — |
| `SWAP` | as `CHARGE`, then `swap_time_s` with a spare pack; the old pack recharges on the bench | — |

The ledger handles the task statuses.
- A task given up (plan replaced, reflex, failure) goes back to `PENDING`.
- An unstarted task expires after its hard deadline. A relay expires at its window end.
- If a station goes offline mid-charge, the UAV returns to the queue and stays landed.

### 5.4 Reflexes (`agents/reflexes.py`)

- **Emergency return** (PRD 9.9):
  - The rule: `SoC - 1.2 * E_home < floor + reserve(0)`, with `E_home` the fast-oracle
    energy to the cheapest usable online station.
  - The station is chosen by planned-path energy, in this order:
    1. an online station within the usable energy (with a 10% margin);
    2. an offline station within reach (land there and wait);
    3. an emergency landing on the nearest open ground cell, clear of hazards and floods.
- **Return check**: a UAV heading to a charger with
  `SoC - 1.1 * remaining_route_length * e_per_m < floor` re-plans its return. If it is
  already on a reflex return, it lands.
- **Collision avoidance**:
  - Each airborne UAV's track over `avoid_lookahead_s` is predicted in 1 s samples
    (ADR 0015). A UAV flying a route follows its remaining waypoints: airspeed
    horizontally (slowed on steep legs), climb rate vertically, plus its current avoidance
    offset. Any other UAV keeps its current velocity.
  - For each pair, take the closest approach of the two piecewise-linear tracks. Within a
    sample: `t* = clamp(-dp·dv / |dv|^2, 0, 1 s)`, `d = |dp + dv t*|`.
  - If `d < min_separation_m`, the lower id climbs `avoid_step_m` (it descends if a hazard
    blocks the climb).
  - The offset is held `avoid_hold_s` after the last conflict.
- **Lost link**: no comm path to any station for `lost_link_timeout_s`.
  - A UAV doing task work finishes the step, then returns.
  - A UAV in transit returns at once.

### 5.5 GreedyNearest (`allocation/greedy.py`, PRD 9.6 baseline)

```
for u in available UAVs (id order; idle or optionally charging; linked to a GCS):
    for task in PENDING tasks u can do, by (fast time to entry, -priority, id):
        skip if a recent exact build failed for (u, task) in the same state
        skip unless fast_feasible(u, task)        # fast legs, approximate task points
        build the exact plan (Navigator legs + coverage route), check is_feasible
        if feasible: assign and stop               # at most max_exact_tries builds
    no task: charge/swap at the cheapest reachable station
             (in the air: forced to the cheapest-by-path station in reach;
              on the ground: only if feasible, else stay landed)
```

The `PlanBuilder` (`allocation/base.py`) feeds the planned legs' exact time and energy
into `EnergyManager.is_feasible`. The reserve's home-energy queries use the fast oracle.
`PlanStep` ETAs and predicted SoC come from the feasibility report. Sweeps are timed with
the wind-aware path integral, so `P(V) * T` matches their energy.

### 5.6 Collision and incursion metrics (`metrics/recorder.py`)

Within a tick, each UAV is taken to move linearly from start to end. The closest approach
of each pair over `s ∈ [0, 1]` is `|dp + s * dv|`.
- A collision is an approach below `collision_distance_m` (5 m).
- A separation loss is an approach below `min_separation_m` (15 m).
- Each is counted once per encounter.

A hazard incursion is a tick end at which an airborne UAV is inside an unbuffered fire or
an active NFZ.

## 6. Centralized allocation and energy integration (Phase 5, `src/uavsim/allocation/`, `energy/manager.py`)

Design decisions: ADR 0010. Only available UAVs are planned; busy UAVs keep their routes.

### 6.1 Objective (`allocation/objective.py`, PRD 8.3)

```
w_j     = base^(p_j − 1)                         base = priority_weight_base
λ_j     = ln 2 / half_life · w_j / w_max         critical tasks decay fastest
a_j     = max(release_j, window_start_j)         earliest start (ADR 0014)
R_j(t)  = w_j · exp(−λ_j · max(0, t − a_j))
late_j(t) = w_j · max(0, t − soft_deadline_j)
J = Σ_assigned [R_j(start) − γ (late_j(end) − late_j(H))]
    − α Σ energy − β Σ queue wait − switch_penalty · reassignments
    − γ Σ_unassigned late_j(H)                    H = t_plan + horizon_s
```

Charging an unassigned task its lateness at the horizon makes serving any feasible task,
even a late one, raise J.

### 6.2 Route evaluator (PRD 10.3)

A route is a list of items (a task's visits, or a charge/swap stop). `RouteEvaluator`
walks the sequence through `EnergyManager.is_feasible` and keeps one boundary per item:
`(t, SoC, payload, position, J so far)`. `insert(state, item, k)` resumes from boundary
k, so an insertion costs only the suffix walk. Infeasible routes have value −∞.

Leg costs during search come from `HazardAwareLegs`: the fast oracle's time and energy,
multiplied by a detour ratio when the straight line crosses a hazard column. The ratio
comes from a coarse 2D octile A* on the hazard mask. Legs are memoised per grid. The
chosen routes are rebuilt with exact Navigator paths (`RouteKit.materialize`).

### 6.3 Charging-stop insertion (PRD 10.4)

```
insert_charging_stops(uav, sequence):
    report = is_feasible(sequence); if feasible: return as is
    if policy does not plan stops: return None
    for n_stops in 1..max_charge_stops:
        for gap g ≤ failing step (not next to an existing stop):
            for station s in 3 nearest online (+ nearest swap station):
                for kind in {CHARGE full, SWAP if s swaps}:
                    walk from boundary g with the stop inserted   # prefix reuse
                    queue-aware: the stop starts at the earliest free slot/pack
        keep the best feasible (earliest final time, then largest reserve margin)
        congested (a full charge would queue): also try partial targets (1% bisection)
```

The planning copy of the scheduler is empty for `predictive` and holds the bookings for
`queue_aware`.

### 6.4 Insertion heuristics (PRD 10.3, 9.6)

- **EnergyAwareInsertion**: regret-k.
  ```
  while pool and some route can take a task:
      for each task: best and k-th best insertion gain over all routes and positions
      choose argmax(regret + 0.1 · best gain) with best gain > 0
      insert; recompute options only for the changed route
  ```
  Options try charging stops only for energy failures, only with the task appended.
- **HungarianRolling**: gains of single-task routes; `linear_sum_assignment`.
- **SequentialAuction**: SSI. Each round, every UAV bids the increase in its route finish
  time for each task; the lowest bid wins.

### 6.5 ALNS (PRD 10.5)

```
s = s_best = EAI solution;  T = start_temp_frac · |J(s)|
for it < iterations_per_tick and time budget left:
    destroy ~ adaptive weights over {random, worst, related, route, priority}
            removes 10–30 % of assigned tasks
    repair  ~ adaptive weights over {regret-2, regret-3, greedy}
    accept if J' > J or rand < exp((J' − J)/T);  T ← cooling · T
    scores (33 new best, 9 improving, 13 accepted), weights updated with reaction 0.1
```

### 6.6 Exact model (`allocation/milp.py`, CP-SAT)

- Nodes: one depot per UAV, task visits, and `charge_copies` copies of each station.
- Per UAV, an `add_circuit` over arc literals; a self-loop marks a skipped node, and the
  depot's self-loop is an empty route.
- On every used arc, time and SoC are propagated (integer seconds and mWh).
- Charging time is linear in SoC up to the CC-CV knee and doubled above it:
  `G(x) = max(x, 2x − knee)`.
- Station slots: `add_cumulative` over optional intervals.
- Reward: `add_element` over start-time buckets of `time_step_s`.
- The objective is J scaled by 1e6, with a hint from regret insertion.
- The decoded routes are re-evaluated with the route evaluator (planned J) and then
  built exactly (executed J).

### 6.7 Validator (`allocation/validator.py`, PRD 8.4)

The rules are listed in ADR 0010. Energy is re-derived from each step's `energy_wh`
chain, with a tolerance of `energy_tol_frac` (1%) of capacity.

### 6.8 Statistics (`metrics/stats.py`)

- Percentile bootstrap 95% CI of the mean (10 000 resamples, seeded).
- Paired two-sided Wilcoxon signed-rank (`scipy.stats.wilcoxon`, zero differences
  dropped) against the baseline.
- Holm step-down correction over the metrics of each variant.
- Ratio of means paired by seed (`ratio_ci`, Phase 6): `mean(a) / mean(b)`, with a
  percentile bootstrap that resamples seeds together.

## 7. Decentralized collaboration (Phase 6, `src/uavsim/allocation/cbba.py`, `ea_cbba.py`, `coordination/`)

Design decisions: ADR 0013.

### 7.1 CBBA (`allocation/cbba.py`, PRD 10.6; Choi, Brunet & How, 2009)

The core does not depend on the world. Scores come from a `Scorer`:
`best_insertion(agent, path, task) -> (c, position) | None`.

```
run_cbba(agents, tasks, scorer, graph):
    nodes = agents (bidders) + other graph nodes (passive: GCS, busy UAVs)
    repeat for r = 1..max_rounds:
        for each bidder i (id order):                      # bundle phase
            while |b_i| < L:
                for each task j not in b_i: (c_ij, n_j) = scorer.best_insertion(i, p_i, j)
                    bid_j = min(c_ij, y_i[b_i[-1]]) if warping else c_ij
                    biddable if bid_j > 0 and (bid_j, i) beats (y_i[j], z_i[j])
                J = argmax c_ij over biddable (ties: smaller task id)
                append J to b_i, insert at n_J in p_i, y_i[J] = bid_J, z_i[J] = i
        every node sends (y, z, s) to each neighbour         # consensus
        for each delivered message (k -> i): Table 1 update/reset/leave per task,
            then merge timestamps (s_i[k] = sent round; s_i[m] = max)
            release the first task of b_i that i no longer wins and everything after it
        if no node's (bundle, y, z) changed for `streak` rounds: converged
    safety pass: a task still in two paths stays with its best bidder only
```

- "Beats" means a higher bid, with ties going to the lower agent id. Bids never use
  wall-clock time, so a run is deterministic for a given seed.
- Table 1 is implemented row by row (`update`). Its tests, one per sender/receiver
  belief pair, are in `tests/unit/allocation/test_cbba_rules.py`.
- `streak = D · delay · (1 + ceil(ln 1e-4 / ln p_max))`: the PRD's "no change for D
  rounds", lengthened against message loss.
- `agreed`: every node holds the same winner table, and each raw bundle matches it. The
  property tests (1,000 random connected graphs with lossy links, for both the DMG and
  the warped non-DMG scorer) assert `converged`, `agreed` and no safety-pass fixes.

**Allocator.** `CBBAAllocator` runs the core over the available UAVs of a planning group.
The consensus graph is the comm graph over the group, with stations contracted into the
GCS node (`consensus_graph`). `RouteScorer` scores with the Phase 5 `RouteKit`:

```
S_i(p) = RouteEvaluator value of UAV i's route for path p      (PRD 8.3 terms)
c_ij   = S_i(p ⊕_best j) − S_i(p)   over energy-feasible positions only
         (energy_aware_cbba: + charging-stop insertion via RouteKit.options)
```

The routes it picks go through the shared exact build and fallback of `RouteAllocator`.
Plan meta carries `cbba_rounds`, `cbba_converged`, `cbba_agreed`, `cbba_messages`,
`cbba_dropped`, `cbba_bytes`, `cbba_resolutions`, `cbba_sim_time_s` and
`cbba_station_conflicts`.

### 7.2 Energy-aware CBBA (`allocation/ea_cbba.py`)

- **Charging stops** in the bundle score: a task that fits only with a stop gets a bid
  that includes the stop's time, energy and queueing.
- **Bid warping**: bids are non-increasing along a bundle. Energy terms are non-DMG (a
  stop that is already planned makes later tasks cheaper), and warping restores
  convergence.
- **Station-reservation consensus**: each agent sends its path's stops
  `(station, start, end, stamp)` together with every stop it has learned of.

```
on receive:
    merge newer stop lists per owner
    conflict(r) if, during r, the overlapping prior stops (earlier stamp, then lower id)
                at r's station already fill its slots
    on conflict: book the prior stops in the planning table (tentative, "cbba:<owner>")
                 re-plan the path (the charging stop moves later or elsewhere)
                 still conflicting or infeasible -> release bundle from the first task
                                                    after the stop
```

### 7.3 Coordination modes (`coordination/modes.py`, PRD 9.7)

Every tick, the comm graph splits the fleet into the **GCS group** (a path to any
station) and **isolated groups** (the other components).

| mode | GCS group | isolated groups | disconnected UAV |
|---|---|---|---|
| `centralized` | `allocation.algorithm` | not planned | lost-link return after 30 s |
| `decentralized` | `decentralized_algorithm` | `decentralized_algorithm` | keeps working |
| `hybrid` | `allocation.algorithm` | `decentralized_algorithm` | keeps working |

- **Hybrid task partition:** while some isolated group has a member inside an active
  blackout, a PENDING task inside a blackout goes to those dark groups and any other
  PENDING task to the GCS group. Groups isolated by range alone get no PENDING tasks.
  With no dark group, the GCS group sees everything.
- Each group is planned on its own snapshot, and its plans are dispatched to its members.
- A task claimed by two groups is executed once. `TaskBook.start` refuses a task another
  UAV has in progress, and the refused UAV skips it.

### 7.4 Plan merge (`coordination/merge.py`)

When UAVs rejoin the GCS group (hybrid only), and only for plans an isolated group made
(never a safety reflex):
- a rejoining UAV that is working on a task or charging keeps that step, and the rest is
  cut; a delivery in hand is kept through its DROP;
- a rejoining UAV that is only travelling drops its plan;
- the dropped tasks go back to PENDING for the next central allocation;
- a task in progress keeps its UAV.

### 7.5 Relay planning (`coordination/relay_planner.py`, PRD 10.8)

```
plan_relays(t):
    samples = predicted positions along the dispatched plans, t .. t + 600 s, every 30 s
    for each sample: comm graph at those positions (blackouts active at that time)
    tracks = isolated components followed across samples while members overlap
    for each track lasting >= 120 s (ongoing at the horizon in a blackout: until its end):
        anchor = nearest live, non-dark station or GCS-connected UAV to the centroid
        p* = argmin over 50 points on centroid -> anchor of max(d(p, c), d(p, anchor))
             s.t. a member within min(relay range, member range),
                  anchor within gcs_range (station; p* not dark) or the UAV link range,
                  p* clear of buildings, hazards and NFZs
        RELAY tasks IREL-NNN at p*, window split into <= 900 s shifts,
        first shift no earlier than the nearest relay UAV can arrive
    (de-duplicated within 500 m; at most one open relay position per relay UAV)
```

Implicit relays are left out of every task KPI and counted on their own.
`coordination.relay_role` keeps the `comm_relay` UAVs for RELAY tasks only, so a relay
UAV is free when a relay is needed (busy plans are never changed, ADR 0010 Q2).
