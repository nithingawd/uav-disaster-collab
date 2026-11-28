# PRD: Optimising Routing, Task Allocation, and Energy Management in Collaborative UAV Systems

**Scenario:** Disaster Management (Earthquake + Urban Flood Response)
**Document type:** Product Requirements Document + Complete Implementation Plan
**Intended consumer:** Claude Code (agentic implementation), with human review at each phase gate
**Version:** 1.1 (all design decisions delegated to Impeccable)
**Status:** Ready for implementation

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Problem Statement](#2-problem-statement)
3. [Disaster Scenario Definition](#3-disaster-scenario-definition)
4. [Goals, Non-Goals, and Success Metrics](#4-goals-non-goals-and-success-metrics)
5. [Users and Use Cases](#5-users-and-use-cases)
6. [System Overview and Architecture](#6-system-overview-and-architecture)
7. [Domain Model (Entities and Data Schemas)](#7-domain-model-entities-and-data-schemas)
8. [Mathematical Formulation](#8-mathematical-formulation)
9. [Module Specifications](#9-module-specifications)
10. [Algorithms (with Pseudocode)](#10-algorithms-with-pseudocode)
11. [Configuration Specification](#11-configuration-specification)
12. [Repository Structure](#12-repository-structure)
13. [Technology Stack](#13-technology-stack)
14. [Implementation Plan (Phased)](#14-implementation-plan-phased)
15. [Testing Strategy](#15-testing-strategy)
16. [Experiments and Benchmarking](#16-experiments-and-benchmarking)
17. [Non-Functional Requirements](#17-non-functional-requirements)
18. [Risks and Mitigations](#18-risks-and-mitigations)
19. [Glossary](#19-glossary)
20. [References (Algorithmic Background)](#20-references-algorithmic-background)
21. [Design Ownership: Impeccable (Steering Instructions)](#21-design-ownership-impeccable-steering-instructions)
22. [How to Use This PRD](#22-how-to-use-this-prd)

---

## 1. Executive Summary

When an earthquake or flood strikes, ground access is often cut off. Responders need fast aerial situational awareness, survivor detection, delivery of critical supplies (medicine, water, radios), and temporary communication coverage. A fleet of heterogeneous UAVs can do all of this, but only if three tightly coupled problems are solved together:

1. **Routing:** finding safe, short, energy-efficient 3D paths through hazardous, changing airspace (smoke plumes, collapsed structures, no-fly zones, wind).
2. **Task allocation:** deciding which UAV does which task, in what order, given UAV capabilities, task priorities, deadlines, and dynamically arriving requests.
3. **Energy management:** keeping every UAV airborne and productive by planning charging or battery-swap visits, managing charging-station congestion, and never letting a UAV run out of battery mid-mission.

This project builds a **simulation-first, modular Python platform** that solves these jointly. It uses centralized and decentralized (consensus-based) allocation, energy-aware routing, and continuous replanning when the disaster evolves. It includes baseline algorithms for comparison, a live web ops console, and a reproducible experiment harness that produces publication-quality metrics and plots. All visual and UX design is delegated to the Impeccable design skill under the steering contract in Section 21.

---

## 2. Problem Statement

Existing UAV mission planners usually optimise routing, allocation, and energy **in isolation**:

- Allocation ignores energy, so UAVs get bundles they cannot physically finish.
- Routing ignores allocation, so UAVs fly redundant or conflicting paths.
- Energy management is reactive ("return when battery < 20%"), which wastes flight time and causes charging-station pile-ups.
- Centralized planners fail when communication with the ground control station is degraded, which is common in disasters.

**Core problem:** Given a heterogeneous UAV fleet, a set of charging/swap stations, a dynamic disaster environment, and a stream of prioritized, time-sensitive tasks, compute and continuously update a **joint plan** (assignments + 3D routes + charging schedule) that maximises priority-weighted, time-discounted task completion while guaranteeing energy feasibility and safety, and that degrades gracefully under communication loss.

---

## 3. Disaster Scenario Definition

### 3.1 Narrative

A magnitude 7.1 earthquake hits a mid-sized coastal city (simulated area: **10 km × 10 km**). Within hours, heavy rain causes flooding in low-lying districts. Roads are blocked, cellular towers are partially down, and several fires create smoke plumes. A Disaster Response Command Centre (DRCC) deploys a UAV fleet from two launch bases and has access to three charging/battery-swap stations, one of which is mobile (a truck).

### 3.2 Environment Elements

| Element | Description | Simulation representation |
|---|---|---|
| Terrain & buildings | Urban grid with heights 0–120 m | 2.5D height map (raster) |
| Collapsed zones | Debris areas, high survivor probability | Polygons with `survivor_prior` |
| Flood zones | Expanding water bodies | Time-varying polygons |
| Fire/smoke plumes | Dynamic no-fly / high-cost zones | Moving circles/ellipses with radius growth |
| No-fly zones (NFZ) | Hospital helipads, manned aircraft corridors | Static or time-windowed 3D prisms |
| Wind field | Spatially varying wind vector | 2D vector grid per altitude band, time-varying |
| Communication | Degraded infrastructure | Range-limited links + packet-loss model |
| Launch bases | Fleet origin, also charging | Points with charging slots |
| Charging/swap stations | Fixed and mobile | Points with slots, charge rate, swap time |

### 3.3 Task Types

| Task type | Code | Description | Required capability | Duration model | Typical priority |
|---|---|---|---|---|---|
| Area Survey / Mapping | `SURVEY` | Cover a polygon with camera footprint (lawnmower pattern) | `camera_rgb` | Function of area / sweep width | Medium |
| Search & Rescue Scan | `SAR` | Thermal scan of a collapsed zone for survivors | `camera_thermal` | Area-based + hover checks | **High** |
| Supply Delivery | `DELIVERY` | Pick up a payload at a depot, drop it at a target | `payload` (kg capacity) | Travel + drop time | High (medical) / Medium |
| Communication Relay | `RELAY` | Hover at a point to provide mesh/LTE relay for a window | `comm_relay` | Fixed time window | High |
| Damage Assessment | `ASSESS` | Point inspection of a structure (orbit) | `camera_rgb` | Fixed orbit time | Medium/Low |
| Victim Confirmation | `CONFIRM` | Spawned dynamically when SAR detects a possible survivor | `camera_thermal` or `camera_rgb` | Short hover | **Critical** |

Each task has: location/geometry, priority (1–5), release time, soft deadline, hard deadline (optional), required capabilities, estimated duration, and (for delivery) payload mass.

### 3.4 UAV Fleet (Heterogeneous)

| UAV class | Code | Count (default) | Cruise speed | Battery | Payload | Capabilities | Notes |
|---|---|---|---|---|---|---|---|
| Scout quadcopter | `SCOUT` | 6 | 15 m/s | 250 Wh | 0.5 kg | camera_rgb, camera_thermal | Agile, short endurance |
| Heavy-lift hexacopter | `HEAVY` | 3 | 12 m/s | 1000 Wh | 8 kg | payload, camera_rgb | High hover power |
| Fixed-wing VTOL | `VTOL` | 2 | 22 m/s | 800 Wh | 1 kg | camera_rgb, camera_thermal | Efficient cruise, costly hover |
| Relay quadcopter | `RELAY` | 2 | 12 m/s | 500 Wh | 1 kg | comm_relay, camera_rgb | Tethered option later (stretch) |

### 3.5 Dynamic Events (Scenario Script)

The scenario engine injects events over time:

- `T+0 min`: Initial task set (≈30 tasks): surveys of all districts, SAR at 5 collapse zones, 4 relay points.
- `T+10 min`: Fire plume #2 ignites and blocks a corridor (routes must replan).
- `T+15 min`: SAR detection spawns 3 `CONFIRM` tasks (critical).
- `T+20 min`: Hospital requests 4 urgent medical deliveries.
- `T+30 min`: Charging station #2 fails (offline 20 min), so the energy plan must adapt.
- `T+35 min`: One SCOUT UAV fails (motor fault), so its tasks must be reallocated.
- `T+40 min`: Flood zone expands; the mobile charging truck relocates.
- `T+45 min`: Communication blackout in the north-east quadrant (decentralized mode must take over).
- Random Poisson arrivals of new tasks throughout (configurable rate λ).

---

## 4. Goals, Non-Goals, and Success Metrics

### 4.1 Goals

- **G1:** Joint optimisation of routing, task allocation, and energy management for a heterogeneous UAV fleet.
- **G2:** Guaranteed energy feasibility: zero battery-depletion events under nominal conditions.
- **G3:** Real-time dynamic replanning on events (new tasks, UAV failure, station outage, new hazards).
- **G4:** Collaborative operation in both **centralized** (ground control) and **decentralized** (UAV-to-UAV consensus) modes, with automatic fallback.
- **G5:** Reproducible benchmarking against baselines, with statistical reporting.
- **G6:** Clear visualization of the mission for operators and for reports.
- **G7:** Clean, modular, tested, documented code that can be extended to research (e.g., MARL) or hardware (ROS 2 / PX4 SITL).

### 4.2 Non-Goals (v1)

- Real hardware flight control or certified autopilot code.
- Computer vision for survivor detection (detections are simulated with probabilistic sensor models).
- Detailed CFD aerodynamics (we use an analytical rotorcraft power model).
- Regulatory compliance tooling (e.g., UTM integration). Hooks only.

### 4.3 Success Metrics (KPIs)

| KPI | Definition | Target (default scenario) |
|---|---|---|
| Priority-Weighted Completion (PWC) | Σ(priority × completed) / Σ(priority) | ≥ 0.90 |
| Critical Task Response Time | Mean time from release to start for priority-5 tasks | ≤ 4 min |
| Deadline Satisfaction Rate | Fraction of tasks completed before soft deadline | ≥ 0.85 |
| Battery Depletion Events | Count of UAVs reaching SoC ≤ 0 in flight | **0** (hard requirement) |
| Reserve Violations | Count of SoC < reserve threshold while not heading to a charger | 0 |
| Energy per Task | Total Wh consumed / tasks completed | ≥15% lower than greedy baseline |
| Charging Queue Wait | Mean minutes waiting at stations | ≥30% lower than reactive baseline |
| Fleet Utilisation | Productive time / airborne time | ≥ 0.70 |
| Replanning Latency | Wall-clock time to produce a new plan after an event | ≤ 2 s (centralized), ≤ 5 s (decentralized, 13 UAVs) |
| Survey Coverage | % of survey polygons covered | ≥ 95% |
| Comm Connectivity | % of time each UAV is connected to the mesh | Reported (no hard target) |

---

## 5. Users and Use Cases

### 5.1 Personas

- **Incident Commander (IC):** Sets priorities, approves high-level plans, injects tasks.
- **UAV Fleet Operator:** Monitors the fleet, battery status, charging, and alerts; can override.
- **Researcher / Developer:** Runs experiments, compares algorithms, extends modules.

### 5.2 User Stories

| ID | As a… | I want to… | So that… |
|---|---|---|---|
| US-01 | IC | add a new high-priority task by clicking on the map | the fleet responds immediately |
| US-02 | IC | see which tasks are at risk of missing deadlines | I can re-prioritise |
| US-03 | Operator | see every UAV's SoC, planned route, and next charging stop | I trust energy safety |
| US-04 | Operator | be alerted when a station goes offline and see the adapted plan | I can coordinate ground crews |
| US-05 | Operator | manually ground or reassign a UAV | I keep human control |
| US-06 | Researcher | run 30 Monte Carlo seeds of 5 algorithms with one command | I get statistically valid comparisons |
| US-07 | Researcher | plug in a new allocation algorithm via a common interface | I can benchmark my method |
| US-08 | Researcher | replay a saved mission log | I can debug and make figures |

---

## 6. System Overview and Architecture

### 6.1 High-Level Architecture

```
┌──────────────────────────────────────────────────────────────────────────┐
│                         Scenario & Event Engine                          │
│  (loads YAML scenario, injects dynamic events, random task arrivals)      │
└───────────────┬──────────────────────────────────────────────────────────┘
                │ events
┌───────────────▼──────────────────────────────────────────────────────────┐
│                         Simulation Core (discrete-time)                   │
│  World State: map, hazards, wind, UAVs, tasks, stations, comm graph       │
│  Physics: kinematics, energy model, sensor model, failure model           │
└───────┬──────────────────────┬───────────────────────────┬───────────────┘
        │ state snapshot       │ telemetry                 │ comm graph
┌───────▼───────────────────────────────────────────────────▼──────────────┐
│                         Mission Planner (Orchestrator)                    │
│  ┌────────────────┐  ┌─────────────────┐  ┌───────────────────────────┐   │
│  │ Task Allocation│◄─┤ Cost Oracle     ├─►│ Energy Manager            │   │
│  │ (central/CBBA/ │  │ (path cost,     │  │ (feasibility, charging    │   │
│  │  auction/MILP) │  │  energy, time)  │  │  schedule, station queue) │   │
│  └───────┬────────┘  └────────┬────────┘  └─────────────┬─────────────┘   │
│          │                    │                         │                 │
│  ┌───────▼────────────────────▼─────────────────────────▼─────────────┐   │
│  │ Route Planner (3D A*/Theta*, D* Lite replanning, coverage paths)    │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│  Replanning Manager: triggers, plan diffing, stability (anti-churn)        │
│  Coordination Layer: centralized ↔ decentralized mode switching            │
└───────┬──────────────────────────────────────────────────────────────────┘
        │ plans (assignments + waypoints + charge stops)
┌───────▼──────────────────────────────────────────────────────────────────┐
│     Execution Layer (per-UAV agent: follows plan, reports, local reflexes)│
└───────┬──────────────────────────────────────────────────────────────────┘
        │ logs / metrics / state stream
┌───────▼──────────────┐   ┌──────────────────────┐   ┌──────────────────┐
│ Metrics & Logger     │   │ API (FastAPI + WS) → │   │ Experiment Runner│
│ (Parquet/JSONL)      │   │ Web Ops Console*     │   │ (Monte Carlo)    │
└──────────────────────┘   └──────────────────────┘   └──────────────────┘
```

\* All visual and UX design decisions for the Web Ops Console and report figures are owned by **Impeccable** (Section 21).

### 6.2 Key Architectural Principles

1. **Strategy pattern for every algorithm.** Allocation, routing, and energy policies implement abstract interfaces and are selected by config.
2. **Single Cost Oracle.** All modules query one `CostOracle` for travel time, energy, and risk between two states. This keeps the three sub-problems consistent and lets results be cached.
3. **Simulation determinism.** All randomness flows from one seeded `numpy.random.Generator` passed down explicitly.
4. **Plans are data.** A `Plan` is an immutable, serialisable object. Replanning produces a new `Plan` plus a diff.
5. **Agents own execution; the planner owns intent.** UAV agents follow plans but keep local safety reflexes (emergency return-to-charge, collision avoidance).
6. **Decentralization is a first-class mode**, not an afterthought. Every agent can run CBBA locally using only its comm-graph neighbours.
7. **Engineering owns *what*, Impeccable owns *how it looks and feels*.** This PRD specifies information, functions, data contracts, safety semantics, and performance budgets. Every visual and UX decision is delegated to Impeccable and recorded in `DESIGN.md`: layout, hierarchy, colour, type, iconography, motion, chart styling, copy tone, and states.

### 6.3 Simulation Loop (per tick, default Δt = 1 s sim time)

```
for t in timeline:
    events = scenario_engine.pop_events(t)
    world.apply(events)
    if replanning_manager.should_replan(events, world, t):
        plan = mission_planner.replan(world.snapshot(), current_plan, mode=coordination.mode(t))
        dispatch(plan)
    for uav in world.uavs:
        uav.agent.step(dt)          # follow waypoints, consume energy, execute task
        sensors.update(uav)         # may spawn CONFIRM tasks
    world.stations.step(dt)         # charging progress, queues
    comm.update_graph(world)
    metrics.record(world, t)
```

---

## 7. Domain Model (Entities and Data Schemas)

Use **Pydantic v2** models for config and I/O, and **frozen dataclasses** (or `attrs`) for hot-path internal state.

### 7.1 Core Entities

```python
# src/uavsim/core/types.py (illustrative; implement fully)

class Vec3(NamedTuple):
    x: float; y: float; z: float            # metres, local ENU frame

class Capability(str, Enum):
    CAMERA_RGB = "camera_rgb"
    CAMERA_THERMAL = "camera_thermal"
    PAYLOAD = "payload"
    COMM_RELAY = "comm_relay"

class TaskType(str, Enum):
    SURVEY = "SURVEY"; SAR = "SAR"; DELIVERY = "DELIVERY"
    RELAY = "RELAY"; ASSESS = "ASSESS"; CONFIRM = "CONFIRM"

class TaskStatus(str, Enum):
    PENDING = "PENDING"; ASSIGNED = "ASSIGNED"; IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"; FAILED = "FAILED"; EXPIRED = "EXPIRED"

@dataclass
class Task:
    id: str
    type: TaskType
    priority: int                          # 1..5
    location: Vec3                         # entry point (survey: polygon centroid / start)
    geometry: Optional[Polygon]            # for SURVEY / SAR
    required_caps: frozenset[Capability]
    release_time: float                    # s
    soft_deadline: float                   # s
    hard_deadline: Optional[float]
    duration_est: float                    # s, at nominal speed
    payload_kg: float = 0.0
    pickup_location: Optional[Vec3] = None # DELIVERY
    min_uavs: int = 1                      # >1 => cooperative task (stretch: coalition)
    status: TaskStatus = TaskStatus.PENDING

@dataclass
class UAVSpec:
    cls: str
    mass_empty_kg: float
    max_payload_kg: float
    battery_wh: float
    cruise_speed: float
    max_speed: float
    climb_rate: float
    rotor_disc_area_m2: float
    n_rotors: int
    is_fixed_wing: bool
    capabilities: frozenset[Capability]
    comm_range_m: float
    sensor_footprint_m: float              # swath width at survey altitude

@dataclass
class UAVState:
    id: str
    spec: UAVSpec
    pos: Vec3
    vel: Vec3
    soc_wh: float
    payload_kg: float
    mode: Literal["IDLE","TRANSIT","TASK","CHARGING","QUEUED","RTB","FAILED"]
    health: float = 1.0

@dataclass
class ChargingStation:
    id: str
    pos: Vec3
    slots: int
    charge_power_w: float                  # per slot
    swap_time_s: Optional[float]           # if battery-swap capable
    mobile: bool
    online: bool = True

@dataclass(frozen=True)
class PlanStep:
    kind: Literal["GOTO","DO_TASK","CHARGE","SWAP","PICKUP","DROP","HOVER","LOITER"]
    target_id: Optional[str]
    waypoints: tuple[Vec3, ...]
    eta_start: float
    eta_end: float
    energy_wh: float
    soc_after_wh: float

@dataclass(frozen=True)
class UAVPlan:
    uav_id: str
    steps: tuple[PlanStep, ...]

@dataclass(frozen=True)
class Plan:
    created_at: float
    algorithm: str
    uav_plans: Mapping[str, UAVPlan]
    unassigned_task_ids: frozenset[str]
    objective_value: float
    meta: Mapping[str, Any]
```

### 7.2 Event Schema

```python
class EventType(str, Enum):
    TASK_ARRIVAL="TASK_ARRIVAL"; TASK_CANCEL="TASK_CANCEL"; PRIORITY_CHANGE="PRIORITY_CHANGE"
    HAZARD_ADD="HAZARD_ADD"; HAZARD_UPDATE="HAZARD_UPDATE"; HAZARD_REMOVE="HAZARD_REMOVE"
    UAV_FAILURE="UAV_FAILURE"; STATION_OFFLINE="STATION_OFFLINE"; STATION_ONLINE="STATION_ONLINE"
    STATION_MOVE="STATION_MOVE"; COMM_BLACKOUT="COMM_BLACKOUT"; WIND_CHANGE="WIND_CHANGE"

@dataclass
class Event:
    t: float
    type: EventType
    payload: dict
```

### 7.3 Log Schema (per tick, Parquet)

`t, uav_id, x, y, z, vx, vy, vz, soc_wh, mode, current_task_id, payload_kg, connected, energy_step_wh`

Plus event logs (`events.jsonl`), plan logs (`plans.jsonl`), and summary metrics (`summary.json`).

---

## 8. Mathematical Formulation

### 8.1 Sets and Parameters

- `U`: set of UAVs, `T(t)`: set of released, uncompleted tasks, `S`: set of charging stations.
- `p_j ∈ {1..5}`: priority of task j; `w_j = 2^(p_j - 1)`: weight (exponential emphasis on critical tasks).
- `cap(i)`: capabilities of UAV i; `req(j)`: required capabilities of task j.
- `E_i(t)`: available energy of UAV i; `E_res,i`: reserve energy (default 20% of capacity).
- `c^E_i(a,b)`, `c^T_i(a,b)`: energy and time for UAV i to fly from a to b (from the Cost Oracle; depend on wind, payload, path).
- `τ_j`: start time of task j; `d_j`: soft deadline.

### 8.2 Decision Variables

- `x_ij ∈ {0,1}`: UAV i assigned task j.
- Sequence (path) `π_i`: ordered list of tasks and charging stops for UAV i.
- `y_is^k ∈ {0,1}`: UAV i uses station s at its k-th charge stop, with charge amount `q_is^k`.

### 8.3 Objective (maximise)

```
J = Σ_i Σ_j  x_ij · w_j · R_j(τ_j)                       # time-discounted reward
    − α · Σ_i E_used,i                                    # energy cost
    − β · Σ_i W_i                                         # charging queue waiting time
    − γ · Σ_j  w_j · max(0, τ_j + dur_j − d_j)            # lateness penalty
```

with time-discounted reward `R_j(τ) = exp(−λ_p · (τ − release_j))`, where `λ_p` is higher for higher priority (critical tasks lose value fastest).

Default weights: `α = 0.001 / Wh`, `β = 0.01 / s`, `γ = 0.005 / s`, configurable.

### 8.4 Constraints

1. **Capability:** `x_ij = 1 ⇒ req(j) ⊆ cap(i)`.
2. **Payload:** carried payload along `π_i` never exceeds `max_payload_i`.
3. **Single assignment:** `Σ_i x_ij ≤ 1` (or `= min_uavs_j` for cooperative tasks).
4. **Energy feasibility (core safety constraint):** for every prefix of `π_i`, the SoC after each step is ≥ `E_res,i`. After the final task, the UAV can still reach a station: `SoC_after_last − c^E_i(last, nearest_online_station) ≥ E_res,i`.
5. **Hard deadlines:** `τ_j + dur_j ≤ hard_deadline_j` if defined.
6. **Station capacity:** at any time, the number of UAVs charging at s is ≤ `slots_s` (others queue).
7. **Airspace safety:** paths avoid NFZs and hazard polygons (hard), and respect min separation between UAVs (soft in planning, enforced at execution by deconfliction).
8. **Communication (relay tasks):** relay UAV hovers within its window for the full duration.

This is an NP-hard variant of the **Electric Vehicle Routing Problem with Time Windows, heterogeneous fleet, and recharging (E-VRPTW-HF)**, made dynamic. We therefore use (a) exact MILP for small instances (validation), (b) heuristics and consensus algorithms for real-time use, and (c) metaheuristic improvement in idle compute time.

### 8.5 Energy Model (Rotary-Wing)

Use the widely cited rotary-wing propulsion power model (Zeng, Xu & Zhang, 2019):

```
P(V) = P0 · (1 + 3V² / U_tip²)
     + Pi · ( sqrt(1 + V⁴ / (4 v0⁴)) − V² / (2 v0²) )^(1/2)
     + ½ · d0 · ρ · s · A · V³
```

- `V`: airspeed (ground velocity minus wind vector, magnitude), `ρ`: air density (1.225 kg/m³).
- `P0`: blade profile power at hover, `Pi`: induced power at hover, `U_tip`: rotor tip speed, `v0`: mean rotor induced velocity at hover, `d0`: fuselage drag ratio, `s`: rotor solidity, `A`: rotor disc area.
- **Payload effect:** scale induced power with total mass: `Pi(m) = Pi_ref · (m / m_ref)^(3/2)`; recompute `v0 = sqrt(m g / (2 ρ A))`.
- **Climb:** add `m · g · v_climb / η` for ascent; descent recovers 0 (conservative).
- **Avionics/payload electronics:** constant `P_avionics` (e.g., 15 W; +20 W thermal camera; +30 W relay radio).
- **Hover:** `P(0) = P0 + Pi`.

**Fixed-wing VTOL model (simplified):**
- Cruise: `P = (½ ρ V³ S C_D0 + 2 W² / (ρ V S π e AR)) / η_prop`.
- Vertical phases: use the rotary model with VTOL rotor parameters.
- Hover-heavy tasks (RELAY, CONFIRM) are expensive for VTOL, and the allocator must learn this from the cost oracle, not from hard-coded rules.

**Battery model:**
- Usable energy = `capacity_wh × usable_fraction` (default 0.9).
- Optional Peukert-like efficiency loss at high power draw: `η_batt(P) = 1 − k · P / P_max`.
- Charging: CC-CV approximation, linear until 80% SoC at `charge_power_w`, then half rate to 100%.
- Battery swap: fixed `swap_time_s`, resets SoC to 100% (if spare batteries are available at the station; track inventory).

**Energy along a segment:** integrate `P(V_air(t)) / η_batt` over the time the segment takes, using wind sampled along the path. The Cost Oracle caches results by `(uav_class, payload_bucket, from_node, to_node, wind_epoch)`.

---

## 9. Module Specifications

### 9.1 `core/`: Types, Geometry, RNG, Clock

- Typed entities (Section 7), geometry helpers (Shapely-based polygon ops, 3D distance, segment–polygon intersection), seeded RNG factory, sim clock.
- **Acceptance:** 100% type-checked by `mypy --strict` on `core/`.

### 9.2 `world/`: Environment

- `MapLayer`: loads a height map (synthetic generator + optional GeoTIFF import), building footprints, and zones.
- `HazardManager`: fire plumes (growth rate, drift with wind), flood polygons (expansion over time), NFZs (time-windowed).
- `WindField`: spatial grid per altitude band; time-varying via Perlin/OU noise; query `wind_at(pos, t)`.
- `CommModel`: unit-disk graph with range per UAV/station plus log-distance path loss and packet-loss probability; blackout regions; outputs a `networkx.Graph` each tick.
- `SensorModel`: SAR detection probability `P_d = f(altitude, speed, thermal, survivor_prior)`; false-positive rate; spawns `CONFIRM` tasks.
- **Synthetic city generator:** procedural streets/blocks/buildings so no external data is required.
- **Acceptance:** world reproduces identically from the same seed; hazards evolve visibly; comm graph changes with distance.

### 9.3 `energy/`: Energy Models and Manager

- `EnergyModel` (interface): `power(uav_spec, airspeed, climb_rate, payload, hover:bool) -> W`; `segment_energy(uav, path, wind, t0) -> (Wh, s)`.
- `RotaryWingModel`, `FixedWingVTOLModel` implementations.
- `BatteryModel`: discharge, charge (CC-CV), swap, optional degradation counter (cycle count).
- `EnergyManager` (policy interface):
  - `is_feasible(uav_state, sequence) -> FeasibilityReport` (checks Constraint 4 at every step).
  - `insert_charging_stops(uav_state, sequence, stations, reservations) -> sequence'` (optimal or heuristic insertion; Section 10.4).
  - `reserve_policy`: static %, or dynamic reserve = energy to nearest online station × safety factor (1.3) + margin.
  - Policies: `ReactiveThreshold` (baseline), `PredictiveInsertion` (proposed), `QueueAwareScheduling` (proposed + station reservations).
- `StationScheduler`: reservation table per station (time-slot booking), queue simulation, battery inventory for swaps, mobile station relocation handling.
- **Acceptance:** unit tests verify hover power within ±2% of the closed-form value, monotonic power vs. payload, the U-shaped power-vs-speed curve, and that a feasibility check rejects any sequence that would breach the reserve.

### 9.4 `routing/`: Path Planning

- **Graph representation:** 3D voxel grid (default 25 m horizontal × 10 m vertical, altitude bands 30–150 m) with a lazily built adjacency; plus a sparse **visibility/roadmap graph** (PRM) for long-range queries.
- `PathPlanner` interface: `plan(start, goal, uav_spec, t, constraints) -> Path`.
- Implementations:
  - `AStar3D`: edge cost = weighted sum of time, energy (from the energy model with the local wind), and risk (proximity to hazards).
  - `ThetaStar3D`: any-angle variant for smoother, shorter paths.
  - `DStarLite`: incremental replanning when hazards change (reuse the search tree).
  - `CoveragePlanner`: boustrophedon (lawnmower) decomposition for SURVEY/SAR polygons, with sweep spacing = footprint × (1 − overlap); orientation chosen to minimise turns; supports splitting a polygon among k UAVs.
- `PathSmoother`: shortcutting + B-spline smoothing with clearance checks.
- `Deconfliction`: time-indexed reservation of altitude layers / 4D corridors; simple priority-based conflict resolution (higher-priority mission keeps the slot; the other changes altitude band or waits).
- **Wind-aware cost:** ground speed = commanded airspeed vector + wind; headwind legs cost more energy and time.
- **Acceptance:** paths never intersect NFZ/hazards (property-based tests); D* Lite replans faster than full A* recompute on hazard updates (benchmark); coverage ≥ 98% of polygon area for single-UAV coverage.

### 9.5 `cost/`: Cost Oracle

- `CostOracle.query(uav_id, from, to, t, payload) -> CostEstimate(time_s, energy_wh, risk, path_ref)`.
- Two fidelity levels:
  - **Fast estimate:** straight-line distance × detour factor (learned/calibrated from past A* results) + wind correction. Used inside allocation loops.
  - **Exact:** full path planning + energy integration. Used for the final plan and its verification.
- LRU cache keyed by discretised positions; invalidated by hazard/wind epoch changes.
- **Acceptance:** fast estimate within ±15% of exact for 90% of sampled pairs (calibration test).

### 9.6 `allocation/`: Task Allocation

`TaskAllocator` interface:

```python
class TaskAllocator(ABC):
    name: str
    @abstractmethod
    def allocate(self, snapshot: WorldSnapshot, prev_plan: Optional[Plan],
                 oracle: CostOracle, energy: EnergyManager) -> Plan: ...
```

Implementations:

| Name | Type | Role |
|---|---|---|
| `GreedyNearest` | Centralized heuristic | Baseline: each idle UAV takes the nearest feasible task |
| `HungarianRolling` | Centralized | Baseline: one task per UAV per round, via Hungarian (scipy `linear_sum_assignment`) |
| `SequentialAuction` | Centralized/market | Baseline: SSI auction with marginal-cost bids |
| `EnergyAwareInsertion` | Centralized heuristic | **Proposed:** regret-k insertion with energy feasibility + charging insertion |
| `ALNSImprover` | Centralized metaheuristic | **Proposed:** Adaptive Large Neighbourhood Search on top of insertion, anytime |
| `MILPExact` | Centralized exact | Validation on small instances (≤ 5 UAVs, ≤ 12 tasks) via OR-Tools CP-SAT or PuLP/HiGHS |
| `CBBA` | **Decentralized** | **Proposed:** Consensus-Based Bundle Algorithm with energy-aware marginal scores |
| `EnergyAwareCBBA` | **Decentralized** | **Proposed:** CBBA where the bundle score includes charging-stop insertion cost and reserve feasibility |

All allocators must:
- respect capabilities, payload, and energy feasibility (verified post hoc by `PlanValidator`);
- be **warm-startable** from `prev_plan` (for plan stability);
- expose `objective_value` and timing in `Plan.meta`.

### 9.7 `coordination/`: Collaboration Layer

- `CoordinationMode`: `CENTRALIZED`, `DECENTRALIZED`, `HYBRID`.
- **Hybrid policy (default):** the ground control station (GCS) runs centralized planning while UAVs are connected to it (directly or via relay multi-hop). UAVs in disconnected components run CBBA within their component. On reconnection, the GCS merges plans (conflict resolution: keep tasks already `IN_PROGRESS`; re-auction the rest).
- **Message model:** each message has a size, latency (per hop), and a drop probability; CBBA convergence is simulated over these messages (not instant).
- **Relay-aware planning (collaboration):** the planner can create *implicit* RELAY tasks when it predicts that a cluster of UAVs will be disconnected for more than a threshold (e.g., 120 s). A RELAY UAV is positioned to bridge the components (Steiner-point heuristic).
- **Cooperative tasks:** large SURVEY polygons may be split across k UAVs (coverage partitioning); `min_uavs > 1` tasks use coalition formation (stretch goal).
- **Acceptance:** with a 50% comm blackout, decentralized mode still achieves ≥ 80% of centralized PWC; no task is executed by two UAVs simultaneously (conflict-free after consensus).

### 9.8 `replanning/`: Dynamic Replanning Manager

- **Triggers:** new task (priority ≥ 4 triggers immediately; lower priority is batched every N s), UAV failure, station offline/online/move, new hazard intersecting a planned path, SoC deviation > 10% from plan, task completed early/late beyond a threshold, comm topology change (mode switch).
- **Scope control:** local repair first (affected UAV only), escalating to a full replan if local repair fails or objective degradation > 10%.
- **Plan stability (anti-churn):** a switching penalty in the objective for reassigning tasks already ASSIGNED; tasks `IN_PROGRESS` are frozen; minimum dwell time between replans per UAV.
- **Anytime behaviour:** return the best plan within the time budget (`replan_budget_ms`), and continue ALNS improvement in the background between ticks.
- **Acceptance:** replanning latency meets the KPI; reassignment churn ≤ 20% of assigned tasks per replan on average.

### 9.9 `agents/`: UAV Execution Agents

- Finite-state machine per UAV: `IDLE → TRANSIT → TASK → TRANSIT → QUEUED → CHARGING → …`, plus `RTB`, `FAILED`.
- Follows waypoints with simple kinematics (max speed/accel/climb rate), executes task actions, reports progress.
- **Local safety reflexes (override the plan):**
  - Emergency return: if `SoC − E_to_nearest_station × 1.2 < E_res`, abort and go to the nearest reachable online station.
  - Collision avoidance: if separation < `min_sep` (e.g., 15 m), altitude step-change by a deterministic rule (lower ID climbs).
  - Lost-link behaviour: continue the current plan up to `lost_link_timeout`, then run local CBBA with reachable neighbours or loiter/return.
- **Acceptance:** zero collisions in the default scenario; emergency return is triggered correctly in fault-injection tests.

### 9.10 `scenario/`: Scenario and Event Engine

- Loads `scenarios/*.yaml` (Section 11), with deterministic event scripts plus stochastic generators (Poisson task arrivals, random UAV failure with MTBF, hazard growth noise).
- Scenario generator CLI: `uavsim gen-scenario --size 10km --uavs 13 --tasks 30 --seed 7`.
- Ships with scenarios: `earthquake_city_default`, `flood_rural`, `small_validation` (for MILP), `stress_large` (40 UAVs, 200 tasks), `comm_blackout`.

### 9.11 `metrics/` and `logging/`

- Computes all KPIs in Section 4.3 incrementally, plus time-series (SoC per UAV, cumulative PWC, queue lengths).
- Writes `runs/<run_id>/{config.yaml, ticks.parquet, events.jsonl, plans.jsonl, summary.json}`.
- `run_id` = timestamp + scenario + algorithm + seed + git hash.

### 9.12 `frontend/` + `viz/`: Web Ops Console and Report Figures

> **Design ownership:** This section lists only **functional requirements** (what must be shown and what the operator must be able to do). Layout, visual hierarchy, colour, typography, iconography, map styling, chart styling, motion, states, and copy are **decided by Impeccable** following the steering brief in Section 21, and recorded in `DESIGN.md`. Claude Code must not invent visual treatments outside that workflow.

**Web Ops Console (live + replay), `frontend/`.** A browser app fed by the API in 9.13.

*Information that must be available (Impeccable decides priority, placement, and encoding):*
- Map layers: terrain/buildings (with height), collapsed zones, flood extent, fire/smoke plumes, NFZs, wind, comm links/graph, charging stations (online state, slot occupancy, queue, battery inventory), UAVs (class, position, heading, altitude, SoC, mode, health, connectivity), planned routes vs. executed tracks, tasks (type, priority, status, deadline risk, assigned UAV).
- Fleet view: per-UAV SoC (current and predicted at the end of its plan), mode, current/next task, next charge stop and ETA, connectivity, health.
- Task view: queue with priority, release time, deadline, deadline-risk, assignment, status.
- Energy view: station occupancy and reservations over time, queue lengths, fleet-wide energy budget.
- Mission view: mission clock, KPI summary (Section 4.3), coordination mode (centralized/decentralized/hybrid per comm component), active algorithm.
- Event log and **alerts** (UAV failure, reserve breach risk, station offline, comm blackout, critical task unassigned, replan failure), plus a plan-diff view after each replan.

*Operator functions:*
- Play / pause / speed; timeline scrubber (replay mode); jump to event.
- Add a task on the map (US-01); change task priority; cancel task.
- Ground / recall a UAV (US-05); acknowledge alerts.
- Toggle layers; select and focus a UAV, task, or station (with linked highlighting across all views).
- Switch algorithm/mode (demo/research mode only, never in operator mode).
- Load a past run for replay (US-08).

*Hard functional/safety constraints (non-negotiable; Impeccable designs within them):* see Section 21.4 ("Non-negotiables").

**Report figures, `src/uavsim/viz/`.** These are Matplotlib figures for experiment reports: KPI bars with 95% CI, SoC traces, UAV activity Gantt (task/transit/charging/queue), station occupancy, response-time CDF, Pareto (PWC vs. energy), and scalability curves. Visual style comes **only** from Impeccable's design tokens via `viz/style.py`, which converts `frontend/src/design/tokens.json` into a Matplotlib style sheet. No hard-coded colours, fonts, or sizes in plotting code.

**Animation export.** MP4/GIF of a mission replay, rendered from the console's replay view (headless browser capture) so it matches the approved design.

### 9.13 `cli/` and `api/`

- CLI via **Typer**: `uavsim run`, `uavsim experiment`, `uavsim dashboard`, `uavsim replay`, `uavsim gen-scenario`, `uavsim validate-plan`. CLI output stays plain and functional (Rich tables allowed; colours, if any, are read from the same tokens).
- **FastAPI** service (core, required by the console): `GET /state`, `GET /plan`, `GET /runs`, `GET /runs/{id}`, `POST /tasks`, `PATCH /tasks/{id}`, `POST /uavs/{id}/ground`, `POST /alerts/{id}/ack`, `POST /sim/control` (play/pause/speed/seek), `WS /stream` (state deltas at a configurable rate, default 5 Hz). Typed with Pydantic. An OpenAPI-generated TypeScript client is used by the frontend.

### 9.14 `integration/` (Stretch)

- ROS 2 bridge stub and PX4 SITL adapter interface (`ExecutionBackend` interface with `SimBackend` (default) and `PX4Backend` (stub)).
- MARL environment wrapper (`PettingZoo` ParallelEnv) exposing the same world, for learning-based allocation research.

---

## 10. Algorithms (with Pseudocode)

### 10.1 Energy-Aware Cost Oracle (fast path)

```
function FAST_COST(uav, a, b, t, payload):
    d = euclid(a, b) * detour_factor(region(a,b))
    w = mean_wind_along(a, b, t)
    V_air = cruise_speed(uav)
    V_ground = project_ground_speed(V_air, heading(a,b), w)   # solve wind triangle
    time = d / V_ground + climb_time(a.z, b.z)
    P = energy_model.power(uav.spec, V_air, climb=0, payload)
    E = P * time / 3600 / η_batt + climb_energy(a.z, b.z, mass)
    risk = hazard_proximity_integral(a, b, t)
    return CostEstimate(time, E, risk)
```

### 10.2 Feasibility Check with Reserve

```
function IS_FEASIBLE(uav_state, sequence):
    soc = uav_state.soc_wh; t = now; pos = uav_state.pos; payload = uav_state.payload
    for step in sequence:
        c = oracle(uav, pos, step.location, t, payload)
        soc -= c.energy; t += c.time
        if step.is_task: soc -= task_energy(step, uav, payload); t += task_duration(step)
        if step.is_charge: (t, soc) = charge_until(step.station, step.target_soc, t, reservations)
        payload = update_payload(step, payload)
        if soc < E_res(uav): return INFEASIBLE(at=step)
        if step.hard_deadline and t > step.hard_deadline: return INFEASIBLE(deadline)
        pos = step.end_location
    e_home = oracle(uav, pos, nearest_online_station(pos, t), t, payload).energy
    return FEASIBLE if soc - e_home >= E_res(uav) else INFEASIBLE(terminal)
```

### 10.3 Energy-Aware Regret Insertion (Centralized, Proposed)

```
function ENERGY_AWARE_INSERTION(snapshot, prev_plan, k=3):
    routes = warm_start(prev_plan, freeze=IN_PROGRESS)
    U = unassigned released tasks, sorted by weight desc
    while U not empty:
        for task j in U:
            options_j = []
            for uav i with req(j) ⊆ cap(i):
                for position p in 0..len(routes[i]):
                    cand = insert(routes[i], j, p)
                    if not IS_FEASIBLE(i, cand):
                        cand = INSERT_CHARGING_STOPS(i, cand)       # 10.4
                        if cand is None: continue
                    Δ = objective(cand) - objective(routes[i]) - switch_penalty(i, j, prev_plan)
                    options_j.append((Δ, i, cand))
            best_j = top-k of options_j by Δ
            regret_j = Σ_{m=2..k} (best_j[1].Δ - best_j[m].Δ)   # lost value if best is taken away
        j* = argmax_j (regret_j + ε·best_j[1].Δ)   # ties broken by priority
        if no feasible option for j*: mark unassigned; U.remove(j*); continue
        routes[i*] = cand*;  U.remove(j*)
    return Plan(routes)
```

Complexity: O(|T|² · |U| · L) per full run; use the fast oracle and incremental feasibility (prefix SoC arrays) to keep this ≤ 1 s for 13 UAVs / 60 tasks.

### 10.4 Charging-Stop Insertion with Station Reservations

```
function INSERT_CHARGING_STOPS(uav, sequence):
    # Dynamic programming over positions in the sequence (small L), state = SoC bucket
    for each gap g between consecutive steps (including before the first):
        for each online station s reachable within energy margin:
            cost_g_s = detour_time(g, s) + expected_wait(s, eta) + charge_time(s, needed_energy)
    choose the minimum set of (g, s, charge_amount) such that IS_FEASIBLE holds,
        minimising total added time (+ β·wait), using DP over gaps with SoC discretised to 1% buckets
    # Partial charging is allowed: charge only to what the next segment(s) need + reserve,
    # unless the station is uncongested (then top up to 100%).
    reserve slots in StationScheduler (tentative; confirmed on plan commit)
    return new_sequence or None
```

**Queue-aware expected wait:** `expected_wait(s, eta)` is read from the reservation table: if all slots are booked at `eta`, wait until the earliest slot frees up. Prefer a battery swap if `swap_time < charge_time` and inventory > 0.

### 10.5 ALNS Improvement (Anytime)

- **Destroy operators:** random removal, worst-cost removal, related (Shaw) removal (spatial-temporal proximity), station-congestion removal (remove tasks around the most congested charging window), UAV-route removal.
- **Repair operators:** regret-2, regret-3, greedy energy-aware insertion.
- **Acceptance:** simulated annealing with temperature decay; adaptive operator weights (scores σ1=33, σ2=9, σ3=13, reaction factor 0.1).
- **Runs** in background between ticks within `improve_budget_ms`; a plan swap happens only if improvement > `swap_threshold` (stability).

### 10.6 Energy-Aware CBBA (Decentralized, Proposed)

Based on the Consensus-Based Bundle Algorithm (Choi, Brunet & How, 2009), extended so that bundle scores include energy feasibility and charging insertion.

```
Each agent i maintains:
    b_i (bundle, ordered list of tasks), p_i (path),
    y_i[j] (winning bid for j), z_i[j] (winning agent for j), s_i[k] (timestamp of last info from k)

PHASE 1 — Bundle construction (local):
    while |b_i| < L_max:
        for each task j not in b_i with req(j) ⊆ cap(i):
            for each insertion position n in p_i:
                cand = p_i ⊕_n j
                if not IS_FEASIBLE_LOCAL(i, cand): cand = INSERT_CHARGING_STOPS_LOCAL(i, cand)
                if cand is None: continue
                c_ij(n) = S_i(cand) − S_i(p_i)            # marginal score (objective J terms for agent i)
            c_ij = max_n c_ij(n);  h_ij = 1[c_ij > y_i[j]]
        J* = argmax_j c_ij · h_ij
        if no positive J*: break
        add J* to b_i at best n; update p_i; y_i[J*] = c_iJ*; z_i[J*] = i

    # Diminishing-marginal-gain (DMG) property is required for convergence:
    # enforce by scoring with S_i computed on the bundle prefix, and cap bids:
    # y_i[b_i[k]] = min(c, y_i[b_i[k−1]]) (bid-warping fix for non-DMG energy effects)

PHASE 2 — Consensus (with neighbours N_i in comm graph):
    exchange (y_i, z_i, s_i) with neighbours (messages may be dropped/delayed)
    apply standard CBBA update/reset/leave rules per task j
    if agent i is outbid on task b_i[k]: release b_i[k] and all tasks after it in the bundle

Repeat Phase 1–2 until no changes for D rounds (D = network diameter) or round budget reached.
```

**Notes for implementation:**
- Energy terms make scores non-DMG. Use the **bid-warping** fix (bids are non-increasing along the bundle) to keep CBBA's convergence guarantee.
- Charging stations are a shared resource. Agents also broadcast their **station reservations**; conflicts are resolved by timestamp + agent ID (lower ID wins) and the loser re-inserts its charging stop.
- Communication is simulated per round with latency/drop; record convergence rounds and message counts as metrics.

### 10.7 Coverage Planning for SURVEY / SAR

```
function COVERAGE(polygon, footprint, overlap, k_uavs):
    cells = boustrophedon_decompose(polygon minus hazards/NFZ)
    angle = argmin_θ total_turns(cells, θ)   # sweep direction aligned with the longest edge
    lanes = generate_lanes(cells, spacing = footprint * (1 - overlap), angle)
    if k_uavs > 1: partitions = split_lanes_balanced(lanes, k_uavs, energy_weights)
    return [connect_lanes_min_turn(part) for part in partitions]
```

SAR uses lower altitude, slower speed (better detection probability), and a higher thermal sensor power draw. This trade-off is exposed in config.

### 10.8 Relay Placement for Collaboration

```
function PLAN_RELAYS(predicted_positions(t..t+H), gcs, comm_range):
    components = connected_components(comm_graph(predicted_positions))
    if all connected or no relay UAV available: return []
    for each disconnected component C (by sum of task priority):
        p* = point minimising max(dist(p, C_centroid), dist(p, main_component)) subject to ≤ comm_range
             (geometric Steiner approximation; check line-of-sight against buildings)
        create implicit RELAY task at p* with window = predicted disconnection interval
    return relay_tasks  # these go through normal allocation with high priority
```

### 10.9 Replanning Decision

```
function SHOULD_REPLAN(events, world, t):
    if any(e.type in {UAV_FAILURE, STATION_OFFLINE, STATION_MOVE, HAZARD_ADD} and affects_plan(e)): return FULL_OR_LOCAL
    if any(e.type == TASK_ARRIVAL and e.task.priority >= 4): return LOCAL_INSERT
    if soc_deviation(world) > 0.10: return LOCAL_REPAIR(uav)
    if t - last_batch_replan >= batch_interval and pending_low_priority: return LOCAL_INSERT
    if comm_mode_changed: return MODE_SWITCH
    return NONE
```

---

## 11. Configuration Specification

All configuration is in YAML, validated by Pydantic. Example `configs/default.yaml`:

```yaml
sim:
  seed: 42
  dt_s: 1.0
  duration_s: 5400          # 90 minutes
  realtime_factor: 0        # 0 = as fast as possible; >0 for dashboard

world:
  size_m: [10000, 10000]
  altitude_bands_m: [30, 60, 90, 120, 150]
  grid_res_m: 25
  city_generator: { block_size_m: 200, street_width_m: 30, max_building_m: 120 }
  wind: { mean_mps: [3.0, 1.0], turbulence_sigma: 1.0, update_period_s: 60 }
  comm: { model: "log_distance", gcs_range_m: 5000, packet_loss_base: 0.02 }

fleet:
  - { cls: SCOUT, count: 6, base: B1 }
  - { cls: HEAVY, count: 3, base: B1 }
  - { cls: VTOL,  count: 2, base: B2 }
  - { cls: RELAY, count: 2, base: B2 }

uav_specs_file: configs/uav_specs.yaml

stations:
  - { id: B1, pos: [1000, 1000, 0], slots: 4, charge_power_w: 600, swap_time_s: 120, batteries: 6 }
  - { id: B2, pos: [9000, 1500, 0], slots: 3, charge_power_w: 600, swap_time_s: null }
  - { id: S1, pos: [5000, 6000, 0], slots: 2, charge_power_w: 400, swap_time_s: 90, batteries: 4 }
  - { id: M1, pos: [3000, 8000, 0], slots: 2, charge_power_w: 400, mobile: true }

energy:
  model: rotary_zeng2019
  usable_fraction: 0.9
  reserve_policy: dynamic          # static | dynamic
  reserve_static_frac: 0.20
  reserve_safety_factor: 1.3
  policy: queue_aware              # reactive | predictive | queue_aware
  partial_charging: true

routing:
  planner: theta_star_3d           # astar_3d | theta_star_3d | dstar_lite
  cost_weights: { time: 1.0, energy: 0.5, risk: 2.0 }
  hazard_buffer_m: 50
  min_separation_m: 15
  smoothing: true

allocation:
  algorithm: energy_aware_insertion   # greedy_nearest | hungarian_rolling | sequential_auction |
                                       # energy_aware_insertion | alns | milp_exact | cbba | energy_aware_cbba
  regret_k: 3
  alns: { improve_budget_ms: 500, iterations_per_tick: 50, swap_threshold: 0.02 }
  cbba: { max_bundle: 5, max_rounds: 50 }
  objective_weights: { alpha_energy: 0.001, beta_wait: 0.01, gamma_late: 0.005, switch_penalty: 0.5 }
  priority_weight_base: 2.0

coordination:
  mode: hybrid                     # centralized | decentralized | hybrid
  lost_link_timeout_s: 30
  relay_planning: true
  disconnection_threshold_s: 120

replanning:
  batch_interval_s: 30
  replan_budget_ms: 2000
  soc_deviation_threshold: 0.10
  min_dwell_s: 20

scenario: scenarios/earthquake_city_default.yaml

logging:
  out_dir: runs/
  tick_log_every_s: 1
  save_plans: true
```

Example scenario `scenarios/earthquake_city_default.yaml` (excerpt):

```yaml
name: earthquake_city_default
tasks:
  - { id: SAR-01, type: SAR, priority: 5, polygon: [[2000,3000],[2600,3000],[2600,3500],[2000,3500]],
      release: 0, soft_deadline: 1200, required_caps: [camera_thermal] }
  - { id: REL-01, type: RELAY, priority: 4, pos: [6000, 7000, 90], release: 0,
      window: [300, 2700], required_caps: [comm_relay] }
  - { id: DEL-01, type: DELIVERY, priority: 5, pickup: B1, drop: [7200, 4100, 0], payload_kg: 4.0,
      release: 1200, soft_deadline: 1800, hard_deadline: 2400, required_caps: [payload] }
generators:
  random_tasks: { rate_per_min: 0.5, type_mix: { ASSESS: 0.4, DELIVERY: 0.3, SURVEY: 0.3 } }
  uav_failures: { mtbf_s: 20000 }
events:
  - { t: 600,  type: HAZARD_ADD,      payload: { kind: fire, center: [5200, 5000], radius: 300, growth_mps: 0.5 } }
  - { t: 1800, type: STATION_OFFLINE, payload: { station: S1, duration_s: 1200 } }
  - { t: 2100, type: UAV_FAILURE,     payload: { uav: SCOUT-03 } }
  - { t: 2400, type: STATION_MOVE,    payload: { station: M1, to: [3500, 7000, 0] } }
  - { t: 2700, type: COMM_BLACKOUT,   payload: { polygon: [[6000,6000],[10000,6000],[10000,10000],[6000,10000]], duration_s: 900 } }
```

---

## 12. Repository Structure

```
uav-disaster-collab/
├── CLAUDE.md                        # Instructions for Claude Code (see Section 22)
├── PRODUCT.md                       # Written by `/impeccable init` from the brief (Section 21.3); Impeccable-owned
├── DESIGN.md                        # Design system & decisions; Impeccable-owned (Section 21)
├── README.md
├── pyproject.toml                   # uv/poetry, ruff, mypy, pytest config
├── docs/
│   ├── PRD.md                       # this document
│   ├── architecture.md
│   ├── algorithms.md
│   ├── design/
│   │   ├── impeccable-brief.md      # Steering brief (copy of Section 21.3), input to /impeccable init
│   │   ├── shape/                   # Outputs of /impeccable shape (UX plans), one file per surface
│   │   └── reviews/                 # critique / audit / detect reports per iteration
│   └── decisions/                   # ADRs (architecture decision records)
├── configs/
│   ├── default.yaml
│   ├── uav_specs.yaml
│   └── experiments/
│       ├── allocation_comparison.yaml
│       ├── energy_policy_comparison.yaml
│       ├── comm_degradation_sweep.yaml
│       └── scalability.yaml
├── scenarios/
│   ├── earthquake_city_default.yaml
│   ├── flood_rural.yaml
│   ├── small_validation.yaml
│   ├── comm_blackout.yaml
│   └── stress_large.yaml
├── src/uavsim/
│   ├── __init__.py
│   ├── core/          (types.py, geometry.py, rng.py, clock.py, errors.py)
│   ├── world/         (map_layer.py, city_gen.py, hazards.py, wind.py, comm.py, sensors.py, world.py)
│   ├── energy/        (models.py, rotary.py, fixed_wing.py, battery.py, manager.py, stations.py)
│   ├── routing/       (grid.py, astar.py, theta_star.py, dstar_lite.py, coverage.py, smoother.py, deconflict.py)
│   ├── cost/          (oracle.py, cache.py, calibration.py)
│   ├── allocation/    (base.py, greedy.py, hungarian.py, auction.py, insertion.py, alns.py, milp.py,
│   │                   cbba.py, ea_cbba.py, validator.py, objective.py)
│   ├── coordination/  (modes.py, messaging.py, relay_planner.py, merge.py)
│   ├── replanning/    (manager.py, triggers.py, stability.py)
│   ├── agents/        (uav_agent.py, fsm.py, reflexes.py)
│   ├── scenario/      (loader.py, generator.py, events.py)
│   ├── metrics/       (kpis.py, recorder.py, stats.py)
│   ├── logging/       (writer.py, schemas.py)
│   ├── sim/           (engine.py, runner.py)
│   ├── viz/           (plots.py, style.py [tokens.json → mplstyle], animate.py)
│   ├── experiments/   (runner.py, sweep.py, report.py)
│   ├── api/           (server.py, schemas.py, stream.py, sim_control.py)
│   ├── integration/   (backend.py, px4_stub.py, pettingzoo_env.py)   # stretch
│   └── cli.py
├── frontend/                        # Web Ops Console; visual design owned by Impeccable
│   ├── package.json
│   ├── vite.config.ts
│   ├── src/
│   │   ├── api/                     # OpenAPI-generated client + WebSocket store (engineering-owned)
│   │   ├── state/                   # client state, selection, linked highlighting (engineering-owned)
│   │   ├── design/                  # tokens.json, theme, primitives (Impeccable-owned)
│   │   ├── components/              # UI components (structure: shared; visuals: Impeccable)
│   │   ├── map/                     # map layers (data binding: engineering; styling: Impeccable)
│   │   └── views/                   # console surfaces as defined by /impeccable shape
│   └── tests/                       # Vitest unit + Playwright e2e/visual snapshots
├── .claude/skills/impeccable/       # installed by `npx impeccable skills install`
├── tests/
│   ├── unit/          (mirrors src structure)
│   ├── property/      (hypothesis tests: path safety, feasibility invariants)
│   ├── integration/   (end-to-end small scenarios)
│   ├── regression/    (golden-run summaries with tolerances)
│   └── benchmarks/    (pytest-benchmark: routing, allocation latency)
├── notebooks/
│   └── analysis_template.ipynb
├── runs/              (gitignored)
└── .github/workflows/ci.yml
```

---

## 13. Technology Stack

| Concern | Choice | Reason |
|---|---|---|
| Language | Python 3.11+ | Ecosystem, readability, research-friendly |
| Packaging | `uv` (or Poetry) | Fast, reproducible lockfile |
| Numerics | NumPy, SciPy | Arrays, `linear_sum_assignment`, interpolation |
| Geometry | Shapely 2.x | Polygons, intersections, buffers |
| Graphs | NetworkX | Comm graph, connectivity, roadmap |
| Optimisation | OR-Tools (CP-SAT, routing), HiGHS via PuLP (optional) | MILP validation, VRP comparison |
| Acceleration | Numba (optional) | A* inner loops / energy integration if profiling shows need |
| Config/validation | Pydantic v2, PyYAML | Typed configs |
| CLI | Typer + Rich | Ergonomic CLI and pretty output |
| Data | Pandas + PyArrow (Parquet) | Logs and analysis |
| API | FastAPI + Uvicorn, WebSockets, OpenAPI → TypeScript client | Typed contract between sim and console |
| Console frontend | Node 20+, Vite, React + TypeScript | A real web frontend gives Impeccable full control over design (Streamlit would cap it) |
| Map & charts rendering | MapLibre GL JS / deck.gl for the map; chart library chosen by Impeccable during `shape` (must support full custom styling and ≥ 5 FPS updates) | Engines are engineering choices; their look is Impeccable's |
| Design system | **Impeccable** (`/impeccable` skill + `npx impeccable detect`) | Owns all visual and UX decisions (Section 21) |
| Report figures | Matplotlib with a style sheet generated from Impeccable's `tokens.json` | One visual language across console and reports |
| Animation | Playwright headless capture of replay view → ffmpeg | Exports match the approved design |
| Testing | pytest, hypothesis, pytest-benchmark, pytest-cov; Vitest, Playwright | Unit/property/perf; frontend unit/e2e/visual |
| Quality | ruff (lint+format), mypy (strict on core/energy/allocation), ESLint + Prettier + `tsc --noEmit`, pre-commit | Consistency |
| CI | GitHub Actions | Lint, type-check, tests, smoke run, `npx impeccable detect --fast --json frontend/` |
| Stretch | PettingZoo, ROS 2 (rclpy), PX4 SITL | Integration and research |

---

## 14. Implementation Plan (Phased)

Each phase ends with a **phase gate**: all acceptance criteria pass, tests are green, `ruff` and `mypy` are clean, and a short `docs/progress/phase-N.md` summary is written. Claude Code should **not** start the next phase until the gate passes.

Effort estimates assume one developer working with Claude Code.

---

### Phase 0: Project Scaffolding + Design Handover (1 day)

**Tasks**
1. Create the repo structure (Section 12), `pyproject.toml` with dependencies and tool configs.
2. Set up ruff, mypy, pytest, pre-commit, and a GitHub Actions CI workflow.
3. Create `CLAUDE.md` (template in Section 22.2).
4. Add an empty `uavsim` CLI with `--version` and a `hello` smoke command.
5. Add an ADR template, `docs/decisions/0001-simulation-first.md`, and `docs/decisions/0002-design-delegated-to-impeccable.md`.
6. Scaffold `frontend/` (Vite + React + TS, ESLint/Prettier/Vitest/Playwright) with a blank page only. **No styling.**
7. Install Impeccable (`npx impeccable skills install`), copy Section 21.3 to `docs/design/impeccable-brief.md`, and run `/impeccable init` using the brief. The human answers any questions init asks, using the brief. This produces `PRODUCT.md` and a seed `DESIGN.md`.

**Acceptance criteria**
- `uv sync && uv run pytest` passes (with one trivial test).
- `uv run uavsim --version` prints the version.
- `npm --prefix frontend run build` succeeds.
- `PRODUCT.md` exists and reflects the brief (product register, audience, voice, anti-references, non-negotiables).
- CI runs lint + type-check + tests on push.

---

### Phase 1: Core Types, Config, and World Model (2 days)

**Tasks**
1. Implement `core/types.py` (all entities in Section 7), `geometry.py`, `rng.py`, `clock.py`.
2. Implement Pydantic config models for every YAML section (Section 11) with validation errors that are clear and actionable.
3. Implement `world/city_gen.py` (procedural city), `map_layer.py` (height map + occupancy queries).
4. Implement `hazards.py` (fire growth/drift, flood expansion, NFZ windows), `wind.py`, `comm.py`, `sensors.py`.
5. Implement `scenario/loader.py` and `events.py`; load `earthquake_city_default.yaml`.
6. Implement `world/world.py` with `apply(event)` and `snapshot()` (an immutable view for planners).
7. Quick static plot script: `uavsim plot-world --scenario ...` (matplotlib) to visually verify.

**Acceptance criteria**
- Same seed produces a byte-identical world snapshot hash.
- Hazards change over time according to config; the comm graph changes with distance and blackout.
- Unit tests for geometry (segment–polygon intersection, buffers) and config validation (≥ 20 tests).

---

### Phase 2: Energy Models and Battery (2 days)

**Tasks**
1. Implement `energy/rotary.py` (Section 8.5), `fixed_wing.py`, `battery.py` (CC-CV charging, swap, inventory).
2. Define `uav_specs.yaml` with physically plausible parameters for all four classes. Document their sources/assumptions in `docs/algorithms.md`.
3. Implement `segment_energy` (wind-aware numeric integration along a polyline).
4. Implement `energy/manager.py` feasibility check (Section 10.2) and reserve policies.
5. Implement `energy/stations.py` with `StationScheduler` (reservation table, queue, inventory, online/offline, move).
6. Produce validation plots: power vs. speed (U-curve) per class, endurance vs. payload, hover vs. cruise.

**Acceptance criteria**
- Hover power matches the closed form within ±2%; minimum-power speed exists and is plausible (8–14 m/s for multirotors).
- Endurance at hover for SCOUT ≈ 20–30 min, HEAVY (no payload) ≈ 25–35 min, VTOL cruise ≈ 60–90 min (sanity ranges; tune specs).
- Feasibility check rejects all sequences that would breach the reserve (property-based test with hypothesis).
- Station scheduler never exceeds slot capacity (property test).

---

### Phase 3: Routing and Path Planning (3 days)

**Tasks**
1. Implement the 3D grid with lazy adjacency, obstacle/hazard inflation (`hazard_buffer_m`).
2. Implement `AStar3D` with a composite cost (time, energy, risk) using the energy model plus local wind.
3. Implement `ThetaStar3D` and `PathSmoother` (shortcutting + clearance-checked B-spline).
4. Implement `DStarLite` for incremental replanning on hazard updates.
5. Implement `CoveragePlanner` (boustrophedon, sweep angle optimisation, k-way lane partitioning).
6. Implement `Deconfliction` (4D reservation by altitude band + time).
7. Implement `cost/oracle.py` with fast and exact modes, caching, and `calibration.py` (fit detour factors from sampled A* runs).
8. Benchmarks: A* vs. Theta* vs. D* Lite (replan) timing and path quality.

**Acceptance criteria**
- Property test: 1,000 random start/goal pairs never produce a path intersecting NFZ/hazard (buffered) geometry.
- D* Lite replanning after a hazard insertion is ≥ 3× faster than a full A* recompute on the default map (median).
- Coverage ≥ 98% of free polygon area; k-way split is balanced within ±10% energy.
- Fast oracle within ±15% of exact energy for ≥ 90% of samples.
- Single A* query on the default map ≤ 100 ms median (optimise with Numba/heuristics if needed).

---

### Phase 4: Simulation Engine and UAV Agents (2 days)

**Tasks**
1. Implement `sim/engine.py` (loop in Section 6.3) and `sim/runner.py`.
2. Implement `agents/fsm.py`, `uav_agent.py` (waypoint following with kinematic limits, task execution semantics per task type, pickup/drop logic).
3. Implement `agents/reflexes.py` (emergency return, collision avoidance, lost-link behaviour).
4. Implement `metrics/recorder.py`, `kpis.py`, and `logging/writer.py` (Parquet/JSONL).
5. Implement a trivial `GreedyNearest` allocator now so the end-to-end loop runs.
6. CLI: `uavsim run --config configs/default.yaml --algorithm greedy_nearest`.

**Acceptance criteria**
- Full 90-minute default scenario runs end-to-end with the greedy allocator in ≤ 5 minutes wall-clock (headless).
- Logs and `summary.json` are produced with all KPIs from Section 4.3.
- Fault-injection test: a UAV forced to low SoC triggers emergency return and does not deplete.
- Zero collisions in the default scenario.

---

### Phase 5: Centralized Task Allocation and Energy Integration (4 days)

**Tasks**
1. Implement `allocation/objective.py` (Section 8.3) and `validator.py` (checks all constraints in 8.4 on any `Plan`).
2. Implement baselines: `HungarianRolling`, `SequentialAuction`.
3. Implement `EnergyAwareInsertion` (Section 10.3) with incremental feasibility (prefix SoC arrays).
4. Implement charging-stop insertion (Section 10.4), integrated with `StationScheduler` reservations; partial charging; swap vs. charge decision.
5. Implement energy policies: `ReactiveThreshold` (baseline), `PredictiveInsertion`, `QueueAwareScheduling`.
6. Implement `ALNSImprover` (Section 10.5) with the anytime budget.
7. Implement `MILPExact` with OR-Tools CP-SAT for `small_validation.yaml` (≤ 5 UAVs, ≤ 12 tasks, discretised time), used to measure the optimality gap of the heuristics.
8. Integration tests: every allocator's plan passes `PlanValidator` on 50 random small instances.

**Acceptance criteria**
- `PlanValidator` passes for 100% of plans from all allocators (no capability/payload/energy violations).
- On `small_validation`, `EnergyAwareInsertion + ALNS` is within 10% of the MILP optimum on average over 20 instances.
- On the default scenario (30 seeds), `EnergyAwareInsertion + QueueAware` beats `GreedyNearest + Reactive` on PWC and energy per task, with statistical significance (Section 16).
- Allocation latency for 13 UAVs / 60 tasks ≤ 1 s (insertion), with ALNS improvements within its budget.

---

### Phase 6: Decentralized Collaboration (CBBA) and Hybrid Coordination (4 days)

**Tasks**
1. Implement `coordination/messaging.py` (per-hop latency, drops, message accounting).
2. Implement standard `CBBA` (bundle + consensus rules, faithful to the original paper's update table).
3. Implement `EnergyAwareCBBA` (Section 10.6) with bid-warping and station-reservation consensus.
4. Implement `coordination/modes.py` (centralized / decentralized / hybrid switching based on GCS connectivity) and `merge.py` (plan merge on reconnection).
5. Implement `relay_planner.py` (Section 10.8) and integrate implicit RELAY tasks.
6. Tests: CBBA converges to a conflict-free assignment on connected graphs (property test); convergence-round and message-count metrics are recorded.

**Acceptance criteria**
- No double assignment after convergence in 1,000 random instances (connected graph).
- With full connectivity, `EnergyAwareCBBA` achieves ≥ 90% of centralized `EnergyAwareInsertion` PWC.
- In the `comm_blackout` scenario, hybrid mode achieves ≥ 80% of the no-blackout centralized PWC, with zero depletion events.
- Relay planning measurably increases connectivity % vs. relay planning disabled.

---

### Phase 7: Dynamic Replanning (2 days)

**Tasks**
1. Implement `replanning/triggers.py` (Section 10.9), `manager.py` (local repair → full replan escalation), `stability.py` (switching penalty, frozen in-progress tasks, min dwell).
2. Wire D* Lite into route repair when hazards change.
3. Handle all event types in Section 7.2 end-to-end, with integration tests for each.
4. Measure replanning latency and churn.

**Acceptance criteria**
- Every scripted event in the default scenario produces a valid new plan within the latency KPI.
- A UAV failure leads to reallocation of all its non-completed tasks within one replanning cycle.
- A station outage leads to rerouting of all UAVs with reservations at that station, with zero depletion.
- Average churn ≤ 20%.

---

### Phase 8: Ops Console and Report Figures, Designed by Impeccable (6 days)

This phase has two tracks. **8A is engineering-owned** (data and behaviour). **8B is Impeccable-owned** (all design). Claude Code must not write any styling in 8A. Every visual decision happens in 8B through `/impeccable` commands, in the order below. Full rules are in Section 21.

**8A: API and data plumbing (engineering, 1.5 days)**
1. Implement the FastAPI service (Section 9.13): REST endpoints, `WS /stream` with state deltas, sim control (play/pause/speed/seek), replay from `runs/<id>`.
2. Generate the TypeScript client from OpenAPI; implement the frontend WebSocket store, selection state, and linked-highlighting state.
3. Bind map layers to data (MapLibre/deck.gl layers with **placeholder, unstyled** rendering).
4. Implement operator actions end-to-end (add task, change priority, cancel, ground UAV, ack alert).
5. Implement `viz/plots.py` figure *content* (data, axes, which series), with no styling, and `viz/style.py` (tokens → mplstyle converter, tested with a dummy `tokens.json`).
6. Provide a fixtures endpoint/mode with canned states for design work: nominal, 40-UAV stress, all-stations-busy, comm blackout, UAV failure, empty (no run), stream disconnected.

**8B: Design (Impeccable, 4.5 days), in this order**
1. `/impeccable shape the ops console` → UX plan for every surface (live operator mode, replay/analysis mode, research/demo mode) saved to `docs/design/shape/console.md`. **Human review gate:** approve before any visual code.
2. `/impeccable shape the report figures` → figure design plan saved to `docs/design/shape/figures.md`.
3. `/impeccable craft the ops console` → build the approved shape with real components, tokens in `frontend/src/design/tokens.json`, decisions written to `DESIGN.md`.
4. `/impeccable critique` (whole console, then the map, fleet view, and alerts separately) → fix findings.
5. `/impeccable audit` → accessibility, performance, responsive checks; fix all critical/high findings.
6. `/impeccable harden` using the fixtures from 8A.6 (long IDs, 40 UAVs, 200 tasks, zero tasks, disconnected stream, stale data, all stations offline).
7. `/impeccable onboard` → first-run state (no run loaded), empty states, the "connecting to simulation" state.
8. `/impeccable clarify` → all UI copy, alert text, units, and labels.
9. `/impeccable adapt` → command-centre wall display (≥ 2560 px), operator laptop (1366×768), field tablet (1024×768 touch).
10. `/impeccable optimize` → keep ≥ 5 FPS at 13 UAVs and ≥ 2 FPS at 40 UAVs.
11. Apply tokens to report figures via `viz/style.py`. Regenerate the Phase 2/3/9 figures, then `/impeccable critique the report figures` (rendered into an HTML contact sheet for review).
12. `/impeccable polish` → final pass; `/impeccable extract` → consolidate components/tokens into the design system; `/impeccable document` → refresh `DESIGN.md`.
13. Animation export (`uavsim replay --export mp4`) captured from the designed replay view.

**Acceptance criteria**
- Console runs the default scenario at ≥ 5 FPS at 13 UAVs in live mode.
- All user stories US-01 to US-05 and US-08 are demonstrable.
- Every non-negotiable in Section 21.4 is verified (checklist in `docs/design/reviews/non-negotiables.md` with evidence).
- `npx impeccable detect --json frontend/` reports zero findings, or each remaining finding is justified in `DESIGN.md`.
- `/impeccable audit` has no unresolved critical/high issues. Playwright visual snapshots are committed for every fixture state.
- No hard-coded colour, font, size, spacing, radius, shadow, or easing values outside `frontend/src/design/` and `viz/style.py` (lint rule + grep check in CI).
- The operator task checks in Section 21.6 pass.
- Report figures are generated automatically from an experiment directory and use the token-derived style.

---

### Phase 9: Experiments, Benchmarking, and Reporting (3 days)

**Tasks**
1. Implement `experiments/runner.py` (parallel Monte Carlo via `multiprocessing`/`joblib`), `sweep.py` (parameter grids), `report.py` (Markdown + figures).
2. Implement statistics: mean, 95% CI (bootstrap), Wilcoxon signed-rank / Mann–Whitney U tests with Holm correction, effect sizes.
3. Run the experiments in Section 16 and generate `reports/<experiment>/report.md`.
4. Regression tests: golden summary metrics for 3 seeds of the default scenario, with tolerances.

**Acceptance criteria**
- `uavsim experiment configs/experiments/allocation_comparison.yaml` runs 5 algorithms × 30 seeds and produces a report with tables and figures.
- All Section 4.3 KPI targets are met by the proposed method on the default scenario, or deviations are documented with analysis.

---

### Phase 10: Documentation, Hardening, and Stretch Goals (2 days + optional)

**Tasks**
1. Write `README.md` (quick start), `docs/architecture.md`, and `docs/algorithms.md` (all formulas, parameter tables, assumptions).
2. Profile and optimise the hot paths (A*, feasibility checks, oracle cache hit rate ≥ 80%).
3. Increase test coverage to ≥ 85% on `energy/`, `allocation/`, `routing/`.
4. **Stretch (optional, separate milestones):**
   - PettingZoo MARL environment wrapper + a simple MAPPO baseline for allocation.
   - Coalition formation for `min_uavs > 1` tasks.
   - PX4 SITL backend adapter (for 1–3 UAVs).
   - Battery degradation-aware long-horizon planning (multi-day operations).

**Acceptance criteria**
- A fresh clone can follow the README to run the default scenario and dashboard in ≤ 10 minutes.
- CI green; coverage thresholds met.

---

### Phase Summary

| Phase | Name | Est. effort | Key deliverable |
|---|---|---|---|
| 0 | Scaffolding + Design Handover | 1 d | Repo, CI, CLAUDE.md, Impeccable installed, PRODUCT.md |
| 1 | Core + World | 2 d | Deterministic disaster world |
| 2 | Energy | 2 d | Validated energy + station models |
| 3 | Routing | 3 d | Safe, wind/energy-aware 3D paths, coverage |
| 4 | Sim + Agents | 2 d | End-to-end run with baseline |
| 5 | Centralized Allocation + Energy | 4 d | Energy-aware insertion + ALNS + MILP validation |
| 6 | Decentralized CBBA + Hybrid | 4 d | EA-CBBA, relay planning, mode switching |
| 7 | Dynamic Replanning | 2 d | Event-driven, stable replanning |
| 8 | Ops Console + Figures (8A eng, 8B Impeccable) | 6 d | API, designed console, DESIGN.md, token-styled figures |
| 9 | Experiments | 3 d | Statistical comparison report |
| 10 | Docs + Hardening | 2 d (+ stretch) | Production-quality repo |
| **Total** | | **≈ 31 days** | |

> **Note on figures before Phase 8:** the validation plots in Phases 1–3 are internal engineering checks and use plain Matplotlib defaults. They are not design deliverables, and they are regenerated with the token style in Phase 8B.11.

---

## 15. Testing Strategy

| Level | Tooling | What is tested | Examples |
|---|---|---|---|
| Unit | pytest | Pure functions/classes | Power model values, A* on toy grids, CBBA update rules, objective computation |
| Property-based | hypothesis | Invariants | Paths never enter NFZ; feasibility ⇒ simulated SoC ≥ reserve; station slots never exceeded; no double assignment after CBBA |
| Integration | pytest | Multi-module flows | Load scenario → plan → simulate 10 min → validate KPIs not NaN; each event type handled |
| Regression | pytest + golden files | Behaviour stability | `summary.json` for seeds {1,2,3} within tolerance (±2% PWC, ±5% energy) |
| Performance | pytest-benchmark | Latency KPIs | A* query, insertion allocation, CBBA convergence time |
| Plan validation | `PlanValidator` | Every produced plan in tests and (optionally) in runs | Enabled by `--validate-plans` flag; mandatory in CI |
| Simulation-vs-plan consistency | Custom | Predicted SoC vs. simulated SoC | Mean absolute deviation ≤ 5% (no wind noise) |

**Key invariant tests (must exist):**
1. `test_no_battery_depletion_default_scenario` (all algorithms, 5 seeds).
2. `test_paths_avoid_hazards_property`.
3. `test_plan_validator_rejects_infeasible_energy`.
4. `test_cbba_conflict_free_property`.
5. `test_station_capacity_property`.
6. `test_determinism_same_seed_same_summary`.

---

## 16. Experiments and Benchmarking

All experiments use **30 seeds** unless stated, and report mean ± 95% bootstrap CI. Significance is tested with the Wilcoxon signed-rank test (paired by seed), Holm-corrected, α = 0.05.

### E1: Allocation Algorithm Comparison
- **Algorithms:** GreedyNearest, HungarianRolling, SequentialAuction, EnergyAwareInsertion(+ALNS), EnergyAwareCBBA.
- **Energy policy:** fixed to QueueAware (to isolate allocation).
- **Scenario:** earthquake_city_default.
- **Metrics:** all KPIs; computation time.

### E2: Energy Policy Ablation
- **Policies:** ReactiveThreshold (20%), PredictiveInsertion, QueueAwareScheduling; partial charging on/off; swap on/off.
- **Allocator:** fixed to EnergyAwareInsertion.
- **Metrics:** depletion events, reserve violations, queue wait, utilisation, PWC.

### E3: Joint vs. Decoupled Optimisation (core research claim)
- **Decoupled:** allocate ignoring energy → route → reactive charging.
- **Joint:** proposed energy-aware allocation with charging insertion and wind-aware routing.
- **Hypothesis:** joint optimisation improves PWC by ≥ 10% and reduces energy/task by ≥ 15%.

### E4: Communication Degradation Sweep
- **Variable:** blackout area fraction {0, 0.25, 0.5, 0.75}, packet loss {0.02, 0.1, 0.3}.
- **Modes:** centralized-only (UAVs freeze plans when disconnected), decentralized-only, hybrid (+/− relay planning).
- **Metrics:** PWC, critical response time, CBBA rounds/messages, connectivity %.

### E5: Scalability
- **Fleet:** {5, 13, 25, 40} UAVs; tasks {20, 60, 120, 200}.
- **Metrics:** planning latency, PWC, memory.

### E6: Robustness to Dynamic Events
- **Variable:** UAV failure rate (MTBF), task arrival rate λ, station outage frequency.
- **Metrics:** PWC degradation curve, replanning latency, churn.

### E7: Heuristic Optimality Gap
- **Scenario:** small_validation, 20 instances.
- **Compare:** MILP optimum vs. Insertion vs. Insertion+ALNS vs. CBBA.

### Deliverables
- `reports/E*/report.md` with tables, figures (KPI bars with CI, Pareto plot of PWC vs. energy, Gantt examples, scalability curves), and a short discussion.
- `reports/summary.md` aggregating headline results.

---

## 17. Non-Functional Requirements

| Category | Requirement |
|---|---|
| Performance | Default scenario headless run ≤ 5 min; replanning ≤ 2 s centralized; dashboard ≥ 5 FPS |
| Determinism | Same config + seed ⇒ identical `summary.json` (bitwise, excluding timing fields) |
| Safety (sim) | Zero battery depletion and zero NFZ incursions under nominal conditions |
| Extensibility | New allocator/planner/energy policy added via one class + registry entry + config value, with no core changes |
| Code quality | ruff clean; mypy strict on `core`, `energy`, `allocation`, `routing`; docstrings on public APIs (Google style) |
| Test coverage | ≥ 85% on `energy`, `allocation`, `routing`; ≥ 75% overall |
| Observability | Structured logs (JSON), per-run artefacts, plan diffs saved |
| Portability | Linux/macOS/Windows; no GPU needed; Python 3.11+ |
| Documentation | Every algorithm has a section in `docs/algorithms.md` with formula, pseudocode, parameters, and references |
| Design governance | All visual/UX decisions made through Impeccable and recorded in `DESIGN.md`; no styling values outside the token files; `impeccable detect` in CI |
| Accessibility | WCAG 2.2 AA minimum for the console; full keyboard operation; colour never the sole carrier of meaning |

---

## 18. Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|
| 3D A* too slow for allocation inner loops | Latency KPI missed | High | Fast oracle with calibrated detour factors; caching; PRM roadmap; Numba |
| CBBA non-convergence due to non-DMG energy scores | Conflicting assignments | Medium | Bid-warping; round cap + centralized fallback; property tests |
| Energy model parameters unrealistic | Misleading results | Medium | Sanity ranges in Phase 2; document assumptions; sensitivity analysis in E2 |
| Plan churn under frequent events | Wasted energy, operator distrust | Medium | Switching penalty, frozen in-progress tasks, min dwell, batching |
| Charging-station congestion | Idle fleet | Medium | Reservation table, partial charging, swap preference, queue-aware insertion |
| Scope creep (MARL, ROS) | Delays core | High | Strictly marked as stretch; phase gates |
| Console rendering performance at 40 UAVs | Poor UX | Medium | WebSocket deltas, WebGL map layers, decimated tracks; `/impeccable optimize` within the 21.4 budget |
| Design drift (ad hoc styling creeps into code) | Inconsistent, untrustworthy UI | Medium | Token-only styling lint, `impeccable detect` in CI, CLAUDE.md rule, `DESIGN.md` as the single source |
| Aesthetic choices that compromise safety readability | Operator error | Low | Non-negotiables (21.4) override any design choice; operator task checks (21.6) are gate criteria |
| Impeccable command set changes between versions | Workflow prompts break | Low | Pin the Impeccable version in `package.json`/install notes; run `/impeccable` with no args to list current commands and map the 21.5 steps to them |
| MILP intractable even for small cases | No optimality gap | Low | Time-indexed CP-SAT with coarse time steps; restrict to ≤ 12 tasks; time limit + report best bound |

---

## 19. Glossary

- **ALNS:** Adaptive Large Neighbourhood Search, a destroy-and-repair metaheuristic.
- **CBBA:** Consensus-Based Bundle Algorithm, a decentralized auction-plus-consensus task allocation method.
- **DMG:** Diminishing Marginal Gain, a scoring property required by CBBA's convergence guarantee.
- **D\* Lite:** Incremental heuristic search for fast replanning in changing graphs.
- **E-VRPTW:** Electric Vehicle Routing Problem with Time Windows (and recharging).
- **GCS:** Ground Control Station.
- **NFZ:** No-Fly Zone.
- **PWC:** Priority-Weighted Completion.
- **SoC:** State of Charge (here in Wh).
- **SSI:** Sequential Single-Item auction.
- **Theta\*:** Any-angle variant of A*.
- **RTB:** Return To Base.

---

## 20. References (Algorithmic Background)

These are well-established works that the algorithms here build on. Claude Code should implement from the descriptions in this PRD and cite these in `docs/algorithms.md`.

1. H.-L. Choi, L. Brunet, J. P. How, "Consensus-Based Decentralized Auctions for Robust Task Allocation," *IEEE Transactions on Robotics*, 2009. (CBBA)
2. Y. Zeng, J. Xu, R. Zhang, "Energy Minimization for Wireless Communication with Rotary-Wing UAV," *IEEE Transactions on Wireless Communications*, 2019. (Rotary-wing power model)
3. S. Koenig, M. Likhachev, "D* Lite," *AAAI*, 2002.
4. A. Nash, K. Daniel, S. Koenig, A. Felner, "Theta*: Any-Angle Path Planning on Grids," *AAAI*, 2007.
5. S. Ropke, D. Pisinger, "An Adaptive Large Neighborhood Search Heuristic for the Pickup and Delivery Problem with Time Windows," *Transportation Science*, 2006. (ALNS)
6. M. Schneider, A. Stenger, D. Goeke, "The Electric Vehicle-Routing Problem with Time Windows and Recharging Stations," *Transportation Science*, 2014. (E-VRPTW)
7. H. Choset, "Coverage of Known Spaces: The Boustrophedon Cellular Decomposition," *Autonomous Robots*, 2000.
8. H. W. Kuhn, "The Hungarian Method for the Assignment Problem," *Naval Research Logistics Quarterly*, 1955.
9. S. Koenig et al., "The Power of Sequential Single-Item Auctions for Agent Coordination," *AAAI*, 2006.

---

## 21. Design Ownership: Impeccable (Steering Instructions)

All design decisions in this project are handed over to **Impeccable** (`pbakaus/impeccable`), a design skill for Claude Code that is driven through `/impeccable <command> <target>`. This section is the **steering contract**. It tells Impeccable what the product is, who uses it, what must never be compromised, and in what order to work. It deliberately does **not** pick colours, fonts, layouts, or chart styles, because those are Impeccable's decisions.

### 21.1 Ownership Boundaries

| Area | Owner | Notes |
|---|---|---|
| Information architecture, layout, visual hierarchy, density | **Impeccable** | Produced by `shape`, built by `craft` |
| Colour system, incl. status/priority/SoC/hazard encodings, light/dark themes | **Impeccable** | Must satisfy 21.4 |
| Typography, numerals, scale | **Impeccable** | |
| Iconography (task types, UAV classes, stations, hazards) | **Impeccable** | |
| Map cartography (basemap, building heights, hazard/flood/NFZ rendering, routes vs. tracks) | **Impeccable** | Engineering supplies the layers and data |
| Chart styling (console + report figures) and choice of chart library | **Impeccable** | Library must meet the performance budget |
| Motion, transitions, alert behaviour (visual) | **Impeccable** | Must satisfy 21.4 |
| Empty, loading, error, disconnected, stale-data states | **Impeccable** | Fixtures provided by engineering |
| UX copy, labels, alert text, tone | **Impeccable** | |
| Responsive/adaptive behaviour per device class | **Impeccable** | Device classes defined in 21.3 |
| Design tokens, component library, `DESIGN.md` | **Impeccable** | `DESIGN.md` is the design source of truth |
| *What* information and functions exist | Engineering (Section 9.12) | Impeccable may propose additions/removals via an ADR |
| Data contracts, API, state management, performance budgets | Engineering | |
| Safety and accessibility floors | Engineering (21.4) | Non-negotiable |

**Conflict rule:** functional and safety requirements (Section 9.12, 21.4) win over aesthetics. For every other visual question, `DESIGN.md` wins over this PRD, over Claude Code's defaults, and over any older code.

### 21.2 Setup

```bash
# from the repo root (Phase 0)
npx impeccable skills install          # or, in Claude Code: /plugin marketplace add pbakaus/impeccable
# reload Claude Code, then in the session:
/impeccable init                        # answer using docs/design/impeccable-brief.md (Section 21.3)
```

- When `init` asks whether the surface is **brand** or **product**, answer **product** (an operational tool and dashboard).
- `init` writes `PRODUCT.md` and offers `DESIGN.md`. Accept both. Review `PRODUCT.md` against 21.3 and correct any drift before continuing.
- Optional: pin frequently used commands, e.g. `/impeccable pin critique`, `/impeccable pin audit`.
- Run `/impeccable` with no arguments to see the current command list. If command names differ in the installed version, map the steps in 21.5 to their nearest equivalents and note the mapping in `DESIGN.md`.

### 21.3 Steering Brief (input to `/impeccable init`; save as `docs/design/impeccable-brief.md`)

> **Product.** *Disaster Response UAV Ops Console.* A live and replay console for a heterogeneous fleet of 5–40 drones that survey damage, search for survivors, deliver medical supplies, and relay communications after an earthquake and flood. It shows where every drone is, what it is doing, how much energy it has, and what the planner intends next. It also lets commanders inject and re-prioritise tasks.
>
> **Register.** Product / operational tool. Not marketing. Not a portfolio piece.
>
> **Primary users and context of use.**
> 1. *Incident Commander:* scans for "what's at risk right now?" and decides priorities. Often standing, glancing at a wall display from 2–4 m, interrupted constantly.
> 2. *UAV Fleet Operator:* seated at a laptop for long shifts (6–12 h), monitoring energy, charging queues, and alerts, and occasionally intervening. High cognitive load, stress, fatigue, possibly at night in a dim tent or in harsh daylight.
> 3. *Researcher:* compares algorithms in replay mode and exports figures for papers. Wants precision and calm.
>
> **Device classes.** Command-centre wall display (≥ 2560 px, viewed at distance); operator laptop (1366×768 minimum, mouse/keyboard); field tablet (1024×768, touch, outdoor glare). One codebase, adapted per class.
>
> **Jobs to be done, ranked.**
> 1. Notice immediately when something needs a human: critical task unassigned, a drone at risk of running out of energy, a drone failure, a station offline, comm blackout, a replan failure.
> 2. Understand fleet energy at a glance: who is low, who is charging or queued, and whether the plan is energy-safe.
> 3. See which critical tasks are covered, by whom, and when they will start.
> 4. Understand what changed after a replan, and why.
> 5. Act quickly and safely: add a task, change a priority, ground or recall a drone, acknowledge an alert.
> 6. (Research mode) Compare runs and produce clean figures.
>
> **Information priority.** The map is the primary spatial truth. Alerts and at-risk items come before everything else. Nominal, healthy activity should recede visually. The interface should be *calm when things are fine and unmistakable when they are not*.
>
> **Voice and tone.** Plain, factual, operational. Short labels, imperative actions, no jokes, no exclamation marks, no marketing words. Alerts say what happened, which asset is involved, and what the operator can do. Units are always shown (metric). Times use a 24-hour clock plus mission elapsed time (T+hh:mm:ss).
>
> **Personality (three words).** Calm, precise, trustworthy.
>
> **Anti-references (do not look like these).** Generic SaaS admin templates and KPI-card grids; sci-fi or video-game HUDs (neon, glow, scan-lines, hexagons, "tactical" chrome); military-cliché camouflage aesthetics; glassmorphism; decorative gradients; cards nested in cards; decorative donut/gauge charts that encode a single number; emoji as icons; stock drone photography; motion for its own sake.
>
> **References in spirit (learn from, don't copy).** Air-traffic-control and aviation displays (quiet until something matters), maritime chart display systems (layered, legible cartography), mission-control information density, and well-designed weather radar apps (time scrubbing over map layers).
>
> **Density.** High but scannable: experienced operators want a lot on one screen. Progressive disclosure for detail (selection reveals more), never hiding alerts.
>
> **Themes.** Both a dark theme (night operations, dim tents) and a light/high-contrast theme (daylight, glare) are required. Both must meet 21.4.
>
> **Report figures.** Same visual language as the console, tuned for print and papers: grayscale-safe, legible at single-column width, no chartjunk.

### 21.4 Non-Negotiables (Impeccable designs within these; verified at the Phase 8 gate)

**Safety semantics**
1. Alerts for battery-depletion risk, UAV failure, critical task unassigned, station offline, comm blackout, and replan failure are **persistent until acknowledged**, are visible from every view, and cannot be hidden by layer toggles or scrolling.
2. One semantic encoding per meaning, used consistently on the map, in tables, and in charts. For example, "critical" looks the same everywhere, and the colour reserved for danger is never used for decoration or branding.
3. **Colour is never the only carrier of meaning.** Every status, priority, and hazard also has a shape, icon, pattern, or text label.
4. SoC is always shown with a number (Wh or %) next to any graphic encoding, and the reserve threshold is visible wherever SoC is shown.
5. Planned versus executed paths, and live versus replay mode, must be unambiguous at a glance (including in grayscale).
6. Stale or disconnected data must be visibly marked as such, with the age of the last update. The UI must never show stale positions as live.
7. Destructive or high-impact operator actions (ground UAV, cancel critical task) require confirmation and are undoable within 10 s where the sim allows it.
8. Algorithm/mode switching is available only in research/demo mode, never in operator mode.

**Accessibility**
9. WCAG 2.2 AA minimum in both themes. Status encodings must remain distinguishable under protanopia, deuteranopia, and tritanopia simulation.
10. Full keyboard operation of every operator function, with visible focus. Touch targets are ≥ 44×44 px on the tablet class.
11. Respect `prefers-reduced-motion`. No flashing above 3 Hz. Alert attention cues must also work without motion.
12. Numbers that update live use tabular figures and must not cause layout shift.

**Performance**
13. ≥ 5 FPS at 13 UAVs and ≥ 2 FPS at 40 UAVs / 200 tasks on a mid-range laptop. Initial load ≤ 3 s on localhost.
14. Visual effects must never cost frame rate below these budgets.

**Engineering hygiene**
15. Styling values live only in `frontend/src/design/` (tokens, theme, primitives) and `viz/style.py`. Components consume tokens. CI fails on hard-coded colour/size literals elsewhere.

### 21.5 Impeccable Workflow (Command Sequence and Gates)

| Step | Command | Target | Output | Gate |
|---|---|---|---|---|
| 0 | `init` | project | `PRODUCT.md`, seed `DESIGN.md` | Human checks against 21.3 (Phase 0) |
| 1 | `shape` | ops console (all modes) | `docs/design/shape/console.md` | **Human approval before any visual code** |
| 2 | `shape` | report figures | `docs/design/shape/figures.md` | Human approval |
| 3 | `craft` | ops console | Components, `tokens.json`, `DESIGN.md` updates | Builds, renders fixtures |
| 4 | `critique` | console → map → fleet view → alerts | `docs/design/reviews/critique-N.md` | All high-severity findings fixed |
| 5 | `audit` | console | `docs/design/reviews/audit-N.md` | No critical/high a11y/perf/responsive issues |
| 6 | `harden` | console (with all fixtures) | Edge-case fixes | All fixture states render correctly |
| 7 | `onboard` | first-run, empty, connecting states | States implemented | Reviewed |
| 8 | `clarify` | all copy and alerts | Copy updates | Voice matches 21.3 |
| 9 | `adapt` | wall / laptop / tablet | Adaptive layouts | Playwright snapshots per class |
| 10 | `optimize` | console | Perf fixes | Budgets in 21.4 met |
| 11 | `critique` | report figures (HTML contact sheet) | Figure fixes | Grayscale and single-column checks pass |
| 12 | `polish` → `extract` → `document` | whole frontend | Final pass, consolidated design system, refreshed `DESIGN.md` | Phase 8 gate |
| CI | `npx impeccable detect --fast --json frontend/` | every push | Findings report | Zero unjustified findings |

**Iteration loop.** For any new UI surface or change after Phase 8: `shape` (if new) → `craft` → `critique` → `audit` → `polish`. For tweaks, use `/impeccable live` to iterate on variants in the browser, then commit the chosen variant and record the decision in `DESIGN.md`.

### 21.6 Operator Task Checks (design acceptance)

Run these on the default scenario with a person unfamiliar with the build. A pass is ≥ 4/5 participants (or the developer plus 2 reviewers for a solo project) within the time limits:

| # | Task | Limit |
|---|---|---|
| 1 | Identify the UAV with the lowest SoC and its next charge stop | 5 s |
| 2 | Tell whether any critical task is currently unassigned | 3 s |
| 3 | After the station-S1 outage event, find which UAVs were rerouted | 15 s |
| 4 | Add a priority-5 delivery task at a clicked location | 20 s |
| 5 | Tell from a still screenshot (grayscale) which paths are planned vs. flown | 5 s |
| 6 | Notice an alert raised while looking at the fleet table | 2 s |
| 7 | In replay, jump to the UAV-failure event and see its reassigned tasks | 20 s |

Record the results in `docs/design/reviews/operator-checks.md`. Failures go back through `critique` → fix.

### 21.7 Rules for Claude Code During Design Work

- Never write CSS, inline styles, colour literals, font choices, or chart styling outside the Impeccable workflow. If a task needs UI, invoke the appropriate `/impeccable` command.
- Load `PRODUCT.md` and `DESIGN.md` before any frontend or figure work. Treat `DESIGN.md` as authoritative for visuals.
- Engineering-only frontend work (API client, state, data binding) uses unstyled placeholders until Impeccable styles them.
- If a functional requirement seems to block a good design, don't silently change it. Write an ADR proposing the change and ask the human.
- Every design iteration leaves a trace: a review file in `docs/design/reviews/`, plus a `DESIGN.md` entry for each decision (what, why, alternatives rejected).
- Never weaken a non-negotiable (21.4) to pass a critique or detector rule.

### 21.8 Steering Cheat Sheet (feedback → command)

Use these when reviewing the console. Add a focus argument to target an area, e.g. `/impeccable quieter the fleet table`.

| If you think… | Run |
|---|---|
| "Too busy, I can't see what matters" | `/impeccable distill` or `/impeccable quieter` (target the noisy area) |
| "Alerts don't grab me" / "critical items blend in" | `/impeccable bolder the alerts` |
| "It looks flat and generic" | `/impeccable critique` then `/impeccable bolder` (in moderation) |
| "Colour feels random or meaningless" | `/impeccable colorize` with a note that the encodings must follow 21.4 |
| "Hard to read numbers / wall display illegible" | `/impeccable typeset` then `/impeccable adapt the wall display` |
| "Spacing feels off / misaligned panels" | `/impeccable layout` |
| "Transitions feel jumpy or distracting" | `/impeccable animate` (purposeful, reduced-motion safe) or `/impeccable quieter` |
| "Labels or alerts are confusing" | `/impeccable clarify` |
| "Breaks with long IDs / many drones / no data" | `/impeccable harden` |
| "First screen is empty and unhelpful" | `/impeccable onboard` |
| "It's slow" | `/impeccable optimize` |
| "Accessibility worries" | `/impeccable audit` |
| "Ready to ship?" | `/impeccable polish` |
| "Our design docs are out of date" | `/impeccable document` |

Avoid `/impeccable delight` and `/impeccable overdrive` on operator mode. They conflict with the calm, trustworthy register. They are acceptable only on the research/replay landing view, and only if `critique` confirms they don't distract.

---

## 22. How to Use This PRD

This section explains (A) how to drive Claude Code with this document to build the system, and (B) how to use the finished system.

### 22.1 Setup: Put the PRD Where Claude Code Can See It

```bash
mkdir uav-disaster-collab && cd uav-disaster-collab
git init
mkdir -p docs
cp /path/to/PRD_UAV_Disaster_Management.md docs/PRD.md
```

Start Claude Code in the repo root:

```bash
claude
```

### 22.2 Create `CLAUDE.md` (Persistent Instructions for Claude Code)

Ask Claude Code to create it in Phase 0, or paste this in yourself. Claude Code reads `CLAUDE.md` automatically at the start of every session.

```markdown
# CLAUDE.md

## Project
Collaborative UAV disaster-response simulator: joint routing, task allocation, energy management.
The full spec is in docs/PRD.md. It is the source of truth; read the relevant sections before coding.

## Rules
- Work ONE phase at a time (PRD Section 14). Do not start the next phase until the phase gate passes.
- Before coding a phase: summarise the tasks and acceptance criteria and list the files you will create/change.
- Follow the repo structure in PRD Section 12 exactly. Follow the interfaces in Sections 7 and 9.
- All randomness via the seeded RNG from core/rng.py. Never call random/np.random globals.
- All algorithms are pluggable via registries + config (strategy pattern). No hard-coded algorithm choice.
- Every plan must pass allocation/validator.py in tests.
- Type hints everywhere; mypy --strict for core/, energy/, allocation/, routing/.
- Write tests alongside code (unit + property tests listed in PRD Section 15).
- At the end of each phase, write docs/progress/phase-N.md: what was built, test results, deviations from the PRD, open issues.
- If the PRD is ambiguous, choose the simplest option consistent with it, record it as an ADR in docs/decisions/, and continue.

## Design (all design decisions belong to Impeccable — PRD Section 21)
- Never make visual/UX decisions yourself. Layout, colour, type, icons, map styling, chart styling,
  motion, states and UI copy are decided via /impeccable commands and recorded in DESIGN.md.
- Before any frontend or figure work: read PRODUCT.md and DESIGN.md. DESIGN.md is authoritative for visuals.
- Follow the command sequence and gates in PRD 21.5. Stop for human approval after every `shape`.
- Non-negotiables in PRD 21.4 (safety semantics, accessibility, performance) override any design choice.
- Styling values only in frontend/src/design/ and src/uavsim/viz/style.py. No hard-coded colours/sizes elsewhere.
- Engineering-only UI work (API client, state, data binding) uses unstyled placeholders.
- To change a functional requirement for design reasons: write an ADR and ask, never silently change it.

## Commands
- Install: uv sync && npm --prefix frontend install
- Tests: uv run pytest -q && npm --prefix frontend test
- Lint/format: uv run ruff check . --fix && uv run ruff format . && npm --prefix frontend run lint
- Types: uv run mypy src/uavsim && npm --prefix frontend run typecheck
- Design lint: npx impeccable detect --fast --json frontend/
- Run sim: uv run uavsim run --config configs/default.yaml
- Console: uv run uavsim dashboard   (starts API + frontend dev server)

## Definition of Done (per phase)
1. All phase acceptance criteria met (show evidence: test names / command output).
2. pytest green, ruff clean, mypy clean (and frontend lint/typecheck/tests + impeccable detect when frontend changed).
3. docs/progress/phase-N.md written.
```

### 22.3 Phase-by-Phase Prompts for Claude Code

Use one prompt per phase. Review the output and run the tests yourself before moving on. Suggested prompts:

**Phase 0**
```
Read docs/PRD.md Sections 12, 13, 14 (Phase 0), 21.1–21.3 and 22.2. Implement Phase 0 exactly:
scaffold the repo, pyproject with dependencies, ruff/mypy/pytest/pre-commit, CI workflow,
CLAUDE.md, the CLI stub, and an unstyled Vite + React + TS frontend shell. Copy PRD Section 21.3
to docs/design/impeccable-brief.md and install Impeccable with `npx impeccable skills install`.
Then stop and tell me to reload Claude Code so I can run /impeccable init.
```

After reloading, run init yourself so you can answer its questions:
```
/impeccable init
```
Answer from `docs/design/impeccable-brief.md`, choose **product** when asked brand vs. product, then ask Claude Code to finish the Phase 0 gate.

**Phase 1**
```
Implement Phase 1 of docs/PRD.md (Core Types, Config, World Model). Follow Section 7 for the data
models and Section 11 for config schemas. Include the procedural city generator and the
earthquake_city_default scenario. Add the tests listed in the acceptance criteria. Finish with
`uavsim plot-world` output saved to runs/phase1_world.png and the phase gate checks.
```

**Phase 2**
```
Implement Phase 2 (Energy Models and Battery) per PRD Sections 8.5, 9.3, and 10.2. Create
configs/uav_specs.yaml with plausible parameters and document the assumptions in docs/algorithms.md.
Generate the validation plots and confirm the endurance sanity ranges. Add property tests for
feasibility and station capacity.
```

**Phase 3**
```
Implement Phase 3 (Routing) per PRD Sections 9.4, 9.5, 10.1, and 10.7. Include A*, Theta*, D* Lite,
coverage planning, smoothing, deconfliction, and the Cost Oracle with calibration. Add the
benchmarks and the hazard-avoidance property test. Report the latency numbers against the targets.
```

**Phase 4**
```
Implement Phase 4 (Simulation Engine and UAV Agents) per PRD Sections 6.3, 9.9, and 9.11, with the
GreedyNearest allocator for an end-to-end run. Run the default scenario headless and show summary.json.
```

**Phase 5**
```
Implement Phase 5 (Centralized Allocation + Energy Integration) per PRD Sections 8.3, 8.4, 9.6,
10.3, 10.4, and 10.5. Include PlanValidator, the baselines, EnergyAwareInsertion, charging-stop
insertion with reservations, the energy policies, ALNS, and MILPExact (CP-SAT) for small_validation.
Report the optimality gap and a 30-seed comparison vs. greedy+reactive.
```

**Phase 6**
```
Implement Phase 6 (CBBA, Energy-Aware CBBA, Hybrid Coordination, Relay Planning) per PRD Sections
9.7, 10.6, and 10.8. Implement standard CBBA first and test it, then the energy-aware extension
with bid-warping. Run the comm_blackout scenario and report against the acceptance criteria.
```

**Phase 7**
```
Implement Phase 7 (Dynamic Replanning) per PRD Sections 9.8 and 10.9. Add an integration test
for every event type in Section 7.2. Report replanning latency and churn.
```

**Phase 8A (engineering only, no styling)**
```
Implement Phase 8A per PRD Sections 9.12, 9.13 and 14 (Phase 8A): FastAPI + WebSocket stream,
TS client, frontend state and data binding with UNSTYLED placeholders, operator actions end-to-end,
figure content in viz/plots.py, viz/style.py token converter, and the design fixtures
(nominal, 40-UAV stress, all-stations-busy, comm blackout, UAV failure, empty, disconnected).
Do not make any visual design decisions; those belong to Impeccable in 8B.
```

**Phase 8B (design, handed to Impeccable).** Run these one at a time. Review the output after each and stop at the gates (21.5):
```
/impeccable shape the ops console — live operator mode, replay/analysis mode and research/demo mode.
  Use PRODUCT.md, the functional requirements in docs/PRD.md 9.12 and the non-negotiables in 21.4.
  Save the plan to docs/design/shape/console.md.          ← review & approve before continuing
/impeccable shape the report figures (PRD 9.12, 21.3 "Report figures"); save to docs/design/shape/figures.md
/impeccable craft the ops console from docs/design/shape/console.md, using the 8A fixtures
/impeccable critique the ops console
/impeccable critique the map
/impeccable critique the fleet and energy views
/impeccable critique the alerts
/impeccable audit
/impeccable harden using every fixture state
/impeccable onboard the first-run, empty and connecting states
/impeccable clarify all UI copy and alert text
/impeccable adapt for the wall display, operator laptop and field tablet (PRD 21.3)
/impeccable optimize to meet the PRD 21.4 performance budgets
/impeccable critique the report figures
/impeccable polish
/impeccable extract
/impeccable document
```
Then ask Claude Code: *"Run the Phase 8 gate: non-negotiables checklist (21.4), `impeccable detect`, Playwright snapshots, the operator task checks (21.6), and the ≥ 5 FPS check. Report evidence for each."*

Use the steering cheat sheet (21.8) whenever you react to something you see.

**Phase 9**
```
Implement Phase 9 (Experiments) per PRD Section 16. Build the experiment runner, stats, and report
generator. Run E1–E7 (use fewer seeds first for a smoke test, then the full 30) and generate the reports.
```

**Phase 10**
```
Implement Phase 10 per PRD Section 14: README, architecture and algorithms docs, profiling and
optimisation, coverage thresholds. List any stretch goals you recommend next.
```

**Tips for working with Claude Code on this project**
- **Plan before code:** for big phases (3, 5, 6), first ask *"Propose a detailed plan for Phase N; do not write code yet,"* review it, then say *"Proceed."*
- **Keep context focused:** reference specific PRD sections in prompts rather than asking it to re-read the whole document.
- **Verify, don't trust:** run `uv run pytest -q` and the phase's demo command yourself at each gate.
- **Use `/clear` between phases** so each phase starts with fresh context; `CLAUDE.md` and `docs/progress/` carry continuity.
- **When something fails,** give Claude Code the failing test output and ask it to fix the root cause without weakening the test.
- **Commit at each phase gate:** `git commit -m "Phase N: <name>"`, so you can roll back.
- **Change requirements in the PRD first,** then tell Claude Code which section changed, so the spec remains the single source of truth.
- **Don't art-direct in plain prompts.** If you want a visual change, phrase it as an Impeccable command with a focus (21.8), e.g. `/impeccable quieter the event log`, so the decision lands in `DESIGN.md` instead of in scattered code.
- **Approve `shape` outputs carefully.** It is the cheapest point to change the design; after `craft`, changes cost more.

### 22.4 Using the Finished System

**Install**
```bash
git clone <your-repo-url> uav-disaster-collab && cd uav-disaster-collab
uv sync
npm --prefix frontend install
```

**Run a single mission (headless)**
```bash
uv run uavsim run --config configs/default.yaml --algorithm energy_aware_insertion --seed 42
# Output: runs/<run_id>/{config.yaml, ticks.parquet, events.jsonl, plans.jsonl, summary.json}
```

**Switch algorithms / policies / modes from the CLI (override config)**
```bash
uv run uavsim run --config configs/default.yaml \
    --set allocation.algorithm=energy_aware_cbba \
    --set energy.policy=queue_aware \
    --set coordination.mode=hybrid
```

**Launch the live Ops Console**
```bash
uv run uavsim dashboard --config configs/default.yaml
# Starts the API (http://localhost:8000) and the console (http://localhost:5173).
# Operator mode: monitor the fleet, acknowledge alerts, add or re-prioritise tasks, ground or recall UAVs.
# Add --mode research to enable algorithm switching and run comparison views.
# The exact layout and controls are whatever Impeccable designed; see DESIGN.md for the guide.
```

**Evolve the design later**
```bash
# in Claude Code, from the repo root
/impeccable critique the <area>        # review
/impeccable <command> the <area>        # steer (see PRD 21.8)
/impeccable live                        # iterate visual variants in the browser
/impeccable document                    # keep DESIGN.md current
npx impeccable detect --json frontend/  # deterministic anti-pattern scan (also in CI)
```

**Replay a past mission and export a video**
```bash
uv run uavsim replay runs/<run_id>
uv run uavsim replay runs/<run_id> --export mp4 --out mission.mp4
```

**Generate a new scenario**
```bash
uv run uavsim gen-scenario --size 10000 --uavs 13 --tasks 40 --hazards 3 --seed 7 \
    --out scenarios/my_scenario.yaml
uv run uavsim run --config configs/default.yaml --set scenario=scenarios/my_scenario.yaml
```

**Validate a plan file**
```bash
uv run uavsim validate-plan runs/<run_id>/plans.jsonl
```

**Run experiments and produce reports**
```bash
uv run uavsim experiment configs/experiments/allocation_comparison.yaml --workers 8
uv run uavsim experiment configs/experiments/comm_degradation_sweep.yaml --seeds 30
# Reports: reports/<experiment>/report.md (+ figures/)
```

**Add your own algorithm**
1. Create `src/uavsim/allocation/my_algo.py` with a class implementing `TaskAllocator.allocate(...)`.
2. Register it: `@register_allocator("my_algo")`.
3. Run: `uv run uavsim run --set allocation.algorithm=my_algo`.
4. Benchmark: add `my_algo` to `configs/experiments/allocation_comparison.yaml` and rerun the experiment.

The same pattern applies to path planners (`@register_planner`), energy policies (`@register_energy_policy`), and scenarios (drop a YAML into `scenarios/`).

**Interpret results.** Check `summary.json` first:
- `battery_depletion_events` must be `0`.
- Compare `pwc`, `critical_response_time_s`, `energy_per_task_wh`, `mean_queue_wait_s` across algorithms.
- Use the Gantt and SoC plots in the report to understand *why* one method wins (e.g., less queueing, fewer detours).
