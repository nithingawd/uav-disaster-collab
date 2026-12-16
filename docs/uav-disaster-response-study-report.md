# Collaborative UAVs for disaster response

Routing, task assignment, battery management and communications in one simulator

> **Study report and presentation guide** · Repository snapshot `b1bbfb7` · 16 December 2026

A simulated earthquake and flood put a mixed drone fleet under competing demands. The project asks which aircraft should serve each task, how it should get there, and when it should recharge or swap its battery as the city and communications network change.

![The project’s operations console. The map and side panels show simulated aircraft, mission tasks, stations and alerts.](../proof/review-fixes/laptop-nominal-dark.png)

*The project’s operations console. The map and side panels show simulated aircraft, mission tasks, stations and alerts.*

- **13** · UAVs in the default fleet
- **90 min** · Default mission duration
- **2,700** · Full Phase 9 simulation runs

**Main result.** Joint planning increased mean priority-weighted completion from **39.5% to 61.1%** in the matched E3 comparison. Queue-aware charging reduced mean wait by **78.4%** in the matched E2 comparison. The default mission averaged **62.3%** priority-weighted completion against a **90%** target, and the wider suite still recorded safety events.

**Sources** · [Phase 9 results](../reports/summary.md) · [Project requirements](PRD.md)

## What problem does this solve?

After a disaster, responders may need an aerial survey, a thermal search, a medical delivery and a radio relay at the same time. A nearby drone can be a poor assignment if it lacks the right sensor, needs a detour, carries too little payload, or has insufficient battery to complete the job and reach a charger. A charger can also be occupied, unavailable or on the move. The project makes those dependencies part of the scheduling decision.

**The research question.** How much do task completion, response time and energy use change when assignment, routing and charging are planned together? The project also asks how the fleet behaves when communications degrade, work arrives faster, and aircraft or stations fail.

**The approach.** Run the same synthetic missions with different planners and policies. A one-second simulator moves the aircraft, updates weather and hazards, applies failures and records what happened. A web console lets an operator observe the simulated mission, intervene and replay it.

**The contribution.** One configurable testbed combines a heterogeneous fleet, route and energy estimation, charging reservations, event-driven replanning, ground and peer coordination, and a traceable evaluation. The candidate method is a practical planning heuristic. The exact solver is a separate, small-instance reference.

### Reading and presentation map

| Start here | What you will find |
|---|---|
| [Mission and architecture](#the-earthquake-scenario) | The earthquake scenario, fleet, mission timeline, software architecture and simulation loop |
| [Technical foundations](#how-an-aircraft-finds-a-route) | Routing, battery and charging models, task assignment, communications and replanning |
| [Console and evaluation methods](#what-an-operator-sees-and-does) | Operations console, replay, experimental design, metrics and statistics |
| [Experiment results](#faster-response-and-shorter-queues) | All seven studies, comparison tables, and the Phase 5–7 benchmark history |
| [Project targets and limitations](#what-the-default-mission-achieved) | Default targets, safety events, engineering verification, limitations and remaining work |
| [Presentation and viva](#a-10-minute-presentation) | Presentation structure, demo steps, likely viva questions, glossary and sources |
| [Figure appendix](#figures-for-the-results-slides) | Four repository figures ready to reference in the presentation |

> **One-minute explanation.** The system is a research simulator for coordinating drones after an earthquake. It compares plans by asking whether each drone can perform its assigned work and still reach power, while protecting against changing hazards and link loss. The experiments show a completion benefit from joint planning and shorter queues from reservation-aware charging. The default results also expose a gap between those improvements and the operational targets.

**Sources** · [Requirements and use cases](PRD.md) · [Project overview](../README.md) · [Algorithm notes](algorithms.md)

## The earthquake scenario

The default is a synthetic 10 × 10 km coastal city following a magnitude 7.1 earthquake with flooding. The map uses local metres, procedural buildings, collapsed zones, fire and smoke, floods and no-fly zones. Routing uses a 25 m horizontal grid, five configured flight bands from 30 to 150 m, a 50 m hazard buffer and a 15 m planning separation setting. The 90-minute mission advances in 1 s ticks. Wind, task arrivals, failures and simulated detections use seeded randomness.

| Aircraft | Qty. and base | Cruise | Pack | Max payload | Primary use |
|---|---|---|---|---|---|
| SCOUT | 6 · B1 | 15 m/s | 250 Wh | 0.5 kg | RGB and thermal sensing |
| HEAVY | 3 · B1 | 12 m/s | 1,000 Wh | 8 kg | Payload delivery and RGB sensing |
| VTOL | 2 · B2 | 22 m/s | 800 Wh | 1 kg | Fast transit, RGB and thermal sensing |
| RELAY | 2 · B2 | 12 m/s | 500 Wh | 1 kg | Radio relay and RGB sensing |

**Tasks.** The 30 jobs released at the start include 16 district surveys, 5 thermal search-and-rescue (SAR) scans, 4 relay windows and 5 damage assessments. Deliveries require pickup before drop and a suitable payload capability. Confirmation tasks check suspected detections. A soft deadline affects value and on-time scoring. A hard deadline can rule out completion. The default also generates random assessment, delivery and survey work at 0.5 tasks per minute and random failures at a configured MTBF of 20,000 s, in addition to scripted events.

| Mission time | Scripted event |
|---|---|
| T+10 min | A second fire plume ignites in the central corridor |
| T+15 min | Three critical confirmation tasks are released |
| T+20 min | Four medical deliveries are released. A helicopter corridor restriction takes effect |
| T+30–50 min | S1 charging outage |
| T+35 min | SCOUT-03 suffers a simulated motor fault |
| T+40 min | Floods expand and the M1 mobile station relocates |
| T+45–60 min | Communications blackout in the north-east region |

**Charging network.** B1 has four 600 W slots and six spare packs with a 120 s swap. B2 has three 600 W slots and charging only. S1 has two 400 W slots and four spare packs with a 90 s swap. M1 is mobile and has two 400 W slots.

**Sources** · [Default configuration](../configs/default.yaml) · [Aircraft specifications](../configs/uav_specs.yaml) · [Scenario script](../scenarios/earthquake_city_default.yaml)

## From input to mission record

**YAML configuration & scenario** **→** **World and event engine** **→** **Plan and validate** **→** **Execute and record** **→** **Console and reports**

The **world** represents airspace, hazards, wind, stations, tasks and communication links. An **allocator** decides which tasks and charging stops belong on each drone’s plan. The **navigator and cost oracle** estimate or build paths. The **energy manager** scores feasibility for the planned sequence. The **replanner** decides when existing plans should change. The **agent** executes an accepted plan in the simulated world.

| Layer | What it owns | Where to look |
|---|---|---|
| Inputs and domain | Pydantic validation, geometry, clock, seeded random streams, aircraft and task types | core/, world/, scenario/ |
| Planning | 3D routes and sweeps, leg estimates, assignment objective, plan validation, energy and station bookings | routing/, cost/, allocation/, energy/ |
| Collaboration | GCS groups, isolated groups, bid exchange, relay jobs and plan reconciliation | coordination/, replanning/ |
| Execution | Event application, flight state, kinematics, reflexes and station runtime | sim/, agents/ |
| Evidence | Counters, task ledger, logs, experiment aggregation, plots and statistical comparisons | metrics/, logging/, experiments/, viz/ |
| Operator tools | Typer commands, FastAPI/OpenAPI service and React console | cli.py, api/, frontend/ |

### What happens during one tick

1. Apply due events, such as a task release, hazard expansion or station outage, and expire tasks that are beyond a hard deadline or relay window.
2. Refresh affected environmental information and check remaining paths. Evaluate local energy, separation and lost-link reflexes.
3. When a planning trigger fires, form communication groups, select a planning scope, generate candidate plans and dispatch updates. The experiments enable the plan validator.
4. Advance the aircraft and stations. Record task updates, simulated flight, energy, relevant events and summary counters.

**What gets saved.** The run directory contains the resolved `config.yaml`, aircraft `ticks.parquet`, station `stations.parquet`, an `events.jsonl` stream, optional `plans.jsonl`, and `summary.json`. A run ID includes UTC time, scenario, allocator, seed and Git hash. Named seeded streams support repeatable inputs. Wall-clock timing and bounded search can vary with processor load.

**Sources** · [Simulation engine](../src/uavsim/sim/engine.py) · [Run writer](../src/uavsim/logging/writer.py) · [Algorithm notes](algorithms.md)

## How an aircraft finds a route

**The planner works in 3D.** The grid maps buildings, hazards and restricted airspace to blocked or risky cells. The route search balances travel time, energy and risk. It checks line of sight before using a shortcut and validates smoothed paths against the grid and turn constraints. When the hazard picture changes, the remaining path can be repaired or replaced before execution.

| Technique | What it does | Role in the project |
|---|---|---|
| 3D A* | Expands nodes using accrued cost plus an estimate to the goal | Grid-search baseline |
| Lazy Theta* | Allows any-angle segments across visible grid cells | Default transit router, `theta_star_3d` |
| D* Lite | Reuses a search as blocked cells or costs change | Selectable router and incremental local route repair |
| Coverage sweeps | Plan parallel passes over a polygon using sensor footprint and free airspace | District survey and thermal SAR tasks |
| Deconfliction | Uses spatial separation with timing or altitude adjustments | Planning checks and execution-stage avoidance complement each other |

**The cost oracle serves two levels of detail.** During allocation, the planner may compare many task positions across many aircraft. The fast estimate uses simple leg costs and calibrated detours, with additional hazard-aware checks in the route evaluator. Exact evaluation builds an actual path through the navigator and evaluates its time and energy. Caching avoids repeating equivalent queries. The simulator later flies the path with wind and acceleration, so realised energy can differ from the estimate.

**What happens on a survey.** A survey requires a route to the polygon, a coverage sweep and a feasible continuation or return. The aircraft starts the task when the sweep starts. The survey coverage metric counts area proportionally as flight progresses, so a partial sweep contributes some mapped area even when the task is incomplete.

**Why distance can mislead.** Wind changes achievable ground speed. A detour can add time and energy. A different airframe can be more efficient on a long transit and more expensive when hovering. The planner needs the suitability and energy costs of an entire mission segment.

> **For the presentation.** Routing asks “How can the aircraft get there?” Allocation asks “Which aircraft should do it, and in what order?” The cost oracle connects the two.

**Sources** · [Routing and cost oracle implementation notes](algorithms.md) · [Lazy Theta* paper](https://doi.org/10.1609/aaai.v24i1.7566) · [D* Lite paper](https://publications.ri.cmu.edu/d-lite)

## How battery constraints change the plan

The rotary-wing model estimates aerodynamic power from blade profile, induced lift and fuselage drag. The VTOL uses a wing-borne drag model above its configured flight threshold and rotor power in vertical flight and hover. Electrical losses, avionics, sensing, payload, climb and wind affect battery draw. Energy in Wh is electrical power integrated over time and divided by 3,600 when time is measured in seconds. The aircraft parameters are engineering estimates for synthetic classes.

**The default reserve.** Only 90% of pack capacity is usable. The lowest 10% is the usable floor. The dynamic reserve, above that floor, includes 1.3× the estimated energy to the least-energy reachable station plus a 5%-of-capacity margin. A route walk checks state of charge (SoC) on arrival and after each action, and verifies terminal reachability to an online station. A static reserve is available for comparison.

| Charging policy | How it decides |
|---|---|
| Reactive | Uses a threshold to send aircraft for power. The same dispatch reserve checks still apply |
| Predictive | Can insert a charging stop during planning, using a planning copy without existing reservations |
| QueueAware | Uses existing reservations and pack inventory to estimate when a stop can start. It can try partial charging when a full stop would queue |

Charging uses a two-rate approximation to constant-current/constant-voltage (CC-CV), with half power above 80% SoC. A swap returns the aircraft to full charge after a fixed duration if a spare pack and a slot are available. The used pack recharges separately. Planning books time intervals against capacity. Landed aircraft may queue during execution. Station state changes can cancel bookings or trigger reroutes.

![Repository model check. Estimated endurance changes with payload and airframe. The curves come from the simulator’s analytical model.](../proof/figures/validation/endurance_vs_payload.png)

*Repository model check. Estimated endurance changes with payload and airframe. The curves come from the simulator’s analytical model.*

**Sources** · [Energy equations and validation](algorithms.md) · [Default energy settings](../configs/default.yaml) · [Rotary-wing model paper](https://arxiv.org/abs/1804.02238)

## How the planner chooses jobs

The planner maximises a score based on the value of serving tasks, minus energy, charging wait, lateness and reassignment costs. The reward rises with priority and decays when a task starts later. A feasibility pass checks task windows, capabilities, payload, route legality, available charge and station constraints. The simulator’s completion KPI uses the raw task priority as its weight. The planning objective uses powers of a configurable base, so those two numbers answer different questions.

| Method | How it assigns work |
|---|---|
| GreedyNearest | Take the nearest feasible candidate as work becomes available |
| HungarianRolling | Build a UAV-by-task gain matrix and solve one batch of single-task assignments |
| SequentialAuction | Repeatedly award a task to the UAV with the smallest added route-finish time |
| EnergyAwareInsertion | Insert each candidate task at a feasible route position, including charging when appropriate. Use regret-k to favour tasks that would lose the most if their best option disappeared |
| Insertion + ALNS | Start from insertion and iteratively remove and reinsert tasks within a time and iteration budget |
| CBBA and EA-CBBA | Exchange bids for bundles. The energy-aware version accounts for charging and shares station reservations |
| Exact-model reference | Use OR-Tools CP-SAT on a discretised, mixed-integer formulation with time, charge and station constraints |

**What regret means.** Suppose Task A has one good position and much worse alternatives, while Task B has several similarly good placements. Regret insertion considers the penalty of losing Task A’s best position, reducing the chance that flexible work blocks scarce choices. The route evaluator reuses the unchanged prefix of a route when testing insertions.

**What ALNS adds.** Adaptive Large Neighbourhood Search chooses among several ways to remove tasks, then reinserts them with different repair rules. It may temporarily accept a worse plan to escape a local optimum and retains the best solution found within its budget.

**A quick scoring example.** If a mission releases jobs with priorities 5, 3 and 2, completing the priority-5 and priority-2 jobs gives PWC = (5 + 2) ÷ (5 + 3 + 2) = 70%. Two completed jobs out of three would be 66.7% under an unweighted count.

**Why a scoring model needs a validator.** Plan search uses estimates. The final checks look for missing or duplicate assignments, infeasible battery or payload sequences, illegal visits and projected station conflicts. Execution still encounters new events, model error and reflex actions.

**Sources** · [Planning objective and algorithms](algorithms.md) · [Allocation validator](../src/uavsim/allocation/validator.py)

## How the fleet adapts to disruption

The simulator builds a graph from live UAVs and stations. Range determines link availability, and the log-distance model gives each edge a loss probability. A blackout cuts infrastructure links at affected endpoints while UAV-to-UAV mesh links can survive. GCS means ground control station. The connectivity KPI counts whether a graph path exists to a station. Message delivery probability is a different measurement.

| Mode | GCS-reachable group | Isolated groups |
|---|---|---|
| Centralized | Selected central allocator | No new local allocation. Lost-link return can trigger after 30 s |
| Decentralized | Bundle-based peer allocation | Bundle-based peer allocation within each group |
| Hybrid | Selected central allocator | Local energy-aware bundle allocation with task partitioning during a blackout |

**Consensus-based bundle algorithm (CBBA).** Aircraft build task bundles and exchange bids and winners, dropping conflicting suffixes when they lose a claim. EA-CBBA includes the cost of energy stops, makes bids non-increasing along a bundle, and shares intended charging reservations. Bounded rounds and reconciliation handle practical cases. The project documents cases where unwarped, time-dependent bids lack the diminishing marginal gain property needed for the usual CBBA convergence argument.

**Reconnect and relay.** A rejoining UAV can keep a task already in progress or a delivery in hand, while stale future assignments go back to the pending pool. The shared execution ledger can reject duplicate task starts. The optional relay planner predicts future connectivity and proposes relay work for persistent gaps. Planner-generated relay jobs are tracked separately from scored mission work.

**Replanning.** Aircraft failure, station changes and hazards intersecting a route can trigger local replanning, escalating when too much priority weight remains unassigned. Urgent tasks are considered immediately. Lower-priority work is batched every 30 s by default. The system can also react to SoC or ETA deviations and mode changes. Work already in progress, a loaded delivery, charging and reflex plans normally get stability protection. Outages can release affected charging aircraft.

> **For the presentation.** The hybrid mode keeps ground-based planning for connected drones and gives isolated groups a way to assign work locally. The experiments measure how much that helps under specific blackouts.

**Sources** · [Coordination and relay notes](algorithms.md) · [Replanning progress](progress/phase-7.md) · [Original CBBA paper](https://dspace.mit.edu/entities/publication/b0bf0a05-be3b-433b-9f4b-ce314ed5178b)

## What an operator sees and does

The console shows a local-metre map with buildings, hazards, wind, communication links, planned routes, flown tracks, tasks, stations and aircraft. Linked selections let an operator correlate a map marker with fleet and task details. The energy view shows current SoC, reserve, station use and bookings. The mission view shows the clock, KPIs and coordination. Alerts, event history and plan changes help explain interruptions.

| Workflow | Available controls |
|---|---|
| Observe | Follow aircraft, inspect planned and flown paths, check station use, identify low reserve and stale data |
| Intervene | Add a task, change its priority, cancel it, ground or release a drone, acknowledge alerts and use the 10 s undo window for eligible actions |
| Review | Play, pause, change speed, scrub time and jump to the state after a recorded event |
| Present | Open a saved mission or export a 12 s, 1280 × 720 H.264 MP4 when browser encoding is available |

**Software.** Python 3.11+ provides the simulator. The stack uses NumPy, SciPy, Shapely, NetworkX, Numba, Pydantic, OR-Tools, PyArrow and Matplotlib. FastAPI supplies the service. React, TypeScript, Vite and deck.gl provide the console. The frontend requires Node 22.12+ and uses generated types from the OpenAPI schema.

**State flow.** REST supplies resources such as `/state`, `/world`, `/plan` and `/runs`. Separate action endpoints handle operator commands. A WebSocket at `/stream` sends sequenced changes, configured for 5 Hz. The client applies deltas, detects gaps, resynchronises and marks stale state. Research mode exposes algorithm controls. The tablet and wall layouts support different viewing and interaction needs.

![Repository grayscale review sheet for planned and flown paths and operating modes. Human interpretation checks remain open.](../proof/replay/operator-task-5-grayscale.png)

*Repository grayscale review sheet for planned and flown paths and operating modes. Human interpretation checks remain open.*

**Sources** · [Console verification](progress/phase-8.md) · [Replay and MP4 guide](replay.md) · [Service endpoints](../src/uavsim/api/server.py)

## How the experiments were designed

The requirements define hypotheses, baselines and success targets. Phase 9 ran six mission studies (E1–E6) with 30 paired seeds per treatment, plus a small-instance solver study (E7). A paired comparison uses the same seed or instance on both sides, reducing variation from random inputs. The mission studies total 2,700 runs. E7 adds 80 allocations on 20 generated instances. The 83 short diagnostics were used for implementation checks and are outside the full-run totals.

| Study | Factor changed | Sample |
|---|---|---|
| E1 · Allocation | Five methods with QueueAware and a common coordination setting | 5 × 30 = 150 |
| E2 · Energy policies | Three policies × partial charging on/off × swaps on/off | 12 × 30 = 360 |
| E3 · Joint planning | Joint planning and QueueAware versus travel-time-first assignment with reactive charging and a feasibility screen | 2 × 30 = 60 |
| E4 · Communications | Four modes/relay settings × four blackout areas × three loss floors | 48 × 30 = 1,440 |
| E5 · Scalability | Four fleet sizes × four seeded assessment workloads | 16 × 30 = 480 |
| E6 · Dynamic events | Default plus six one-factor changes in failures, arrivals and outages | 7 × 30 = 210 |
| E7 · Solver reference | CP-SAT and three heuristic methods on 3 × 3 km, 5-UAV instances with 8–12 tasks | 4 × 20 = 80 allocations |

### How to read the metrics

- **PWC** is the sum of completed task priorities divided by the sum of released, uncancelled task priorities. Implicit relay jobs are excluded. **Deadline satisfaction** divides on-time completions by released, uncancelled mission tasks.
- **Critical response** reports release-to-start time for priority-5 jobs that started. Read it with the count of starts. **Energy per task** divides total fleet energy by completed tasks, so changing the denominator changes the result.
- **Queue wait** averages minutes waiting for a slot across visits. **Fleet utilisation** is productive airborne task time divided by all airborne time. **Survey coverage** weights partial coverage by polygon area. **Planning latency** measures wall-clock allocation time. **Connectivity** is the share of live aircraft-ticks with a station path.

**Statistics.** Reports use seeded percentile bootstrap 95% confidence intervals, paired Wilcoxon signed-rank tests, Holm correction for multiple comparisons and rank-biserial effect sizes. A ratio interval resamples paired seeds when reporting relative change. A percentage-point change subtracts rates directly.

**Sources** · [Experiment design ADR](decisions/0027-phase9-experiment-design.md) · [Metric code](../src/uavsim/metrics/kpis.py) · [Statistics code](../src/uavsim/metrics/stats.py)

## Faster response and shorter queues

### E1 · Which allocator performs best?

All five treatments used the same earthquake inputs, QueueAware policy and GCS planning treatment. EA-CBBA ran consensus on that group. This comparison isolates allocator choice from changing the coordination mode.

| Allocator | Mean PWC | Mean Wh/task | Mean critical response |
|---|---|---|---|
| GreedyNearest | 64.8% | 162.95 | 9.71 min |
| HungarianRolling | 63.6% | 197.09 | 5.83 min |
| SequentialAuction | 64.8% | **148.84** | 11.43 min |
| Insertion + ALNS | 62.8% | 177.18 | 5.63 min |
| EA-CBBA | 62.6% | 175.69 | **5.37 min** |

Greedy and SequentialAuction led mean PWC at the displayed precision. SequentialAuction used the least Wh per completed task, with the slowest critical response. EA-CBBA had the fastest mean response. Insertion + ALNS reached critical work 4.08 min sooner than GreedyNearest across 30 paired wins, while using 8.7% more Wh/task (paired 95% interval 4.9% to 12.8% more). No treatment met the 90% PWC or four-minute response target.

### E2 · Does charging policy reduce congestion?

The study crossed Reactive, Predictive and QueueAware with the partial-charge and swap toggles. With both features enabled, QueueAware reduced mean wait from **2.17 to 0.47 min** relative to Reactive, a **78.4%** reduction (paired 95% interval **67.4% to 86.0%**). This exceeded the 30% target.

| Both features enabled | Reactive | QueueAware |
|---|---|---|
| Mean queue wait | 2.17 min | **0.47 min** |
| Visits per mission | 25.9 | 30.8 |
| Mean PWC | 61.2% | 61.1% |
| Productive airborne utilisation | 47.3% | 44.8% |

QueueAware also went from 1.66 to 0.47 min when swaps were enabled with partial charging held on. The principal measured benefit was shorter waits per visit. Completion barely changed and productive utilisation fell in the matched contrast.

**Sources** · [E1 full report](../reports/allocation_comparison/report.md) · [E2 full report](../reports/energy_policy_comparison/report.md)

## Joint planning and communication loss

### E3 · Does joint planning improve the mission?

The centralised treatments retained dispatch safeguards. The decoupled baseline assigned by nearest travel time first, then checked routes and battery, deferring failed candidates to a later round. It used reactive charging. The joint treatment planned assignments and energy stops together with QueueAware, so this is a comparison of two planning configurations.

| Metric | Decoupled | Joint | Result |
|---|---|---|---|
| Mean PWC | 39.5% | 61.1% | **+54.7% relative** (95% interval +45.3% to +64.0%). Target +10% met |
| Mean energy per task | 187.82 Wh | 185.29 Wh | **1.3% saving**. Target 15% missed, interval includes equal energy |
| Mean tasks completed | 33.3 | 48.0 | 14.7 more tasks per mission |
| Mean critical response | 21.13 min | 5.79 min | Response improved for started tasks |
| Mean per-run maximum GCS planning | 0.61 s | 4.76 s | Higher planning cost |

### E4 · Which mode tolerates a blackout?

The experiment crossed east-side blackout coverage of 0%, 25%, 50% and 75% with packet-loss floors of 0.02, 0.10 and 0.30. The blackout began at T+45 min and lasted 15 min. The table shows the harshest setting, 75% blackout area and 0.30 loss floor.

| Mode | PWC | Connectivity | Critical response |
|---|---|---|---|
| Centralized | 58.6% | 87.4% | 5.77 min |
| Decentralized | 60.8% | 87.4% | 5.30 min |
| Hybrid | 60.5% | 87.5% | 5.74 min |
| Hybrid with relay planning | 60.3% | 87.5% | 5.74 min |

At 75% blackout, raising loss from 0.02 to 0.30 increased decentralized negotiation rounds from **22.70 to 35.14** and mean messages per mission from about **227,000 to 351,000**. The severe setting’s mean per-run maximum planning time was **6.29 s**, above the 5 s threshold. The matched relay-planning effect on PWC was **−0.15 percentage points** (95% interval −0.89 to +0.62). The connectivity interval also crossed zero. The relay arm completed 11 of 20 planner-generated relay tasks.

**Sources** · [E3 full report](../reports/joint_vs_decoupled/report.md) · [E4 full report](../reports/comm_degradation_sweep/report.md)

## Scale and robustness limits

### E5 · What happens as fleet and workload grow?

The fleet varied across 5, 13, 25 and 40 UAVs. Each fleet faced 20, 60, 120 or 200 seeded assessment tasks, all released at T+0. The 200-task stratum holds task mix constant.

| Aircraft | Mean PWC | Mean per-run planning p95 | Mean per-run maximum | Mean peak memory |
|---|---|---|---|---|
| 5 | 51.4% | 0.72 s | 1.64 s | 691 MiB |
| 13 | 86.5% | 0.46 s | 3.73 s | 744 MiB |
| 25 | 98.8% | 0.40 s | 6.92 s | 763 MiB |
| 40 | 99.4% | 0.26 s | 10.50 s | 776 MiB |

The largest case peaked at **815 MiB** resident process memory and **13.24 s** for its slowest cycle. More UAVs improved completion for this workload. The mean p95 fell while the worst cycles became slower. The 99.4% figure describes the controlled assessment workload with 40 UAVs.

### E6 · How much do changing conditions matter?

E6 changes one factor at a time from the 30-seed default (62.3% PWC, 20,000 s failure MTBF, 0.5 arrivals per minute, one scripted outage). MTBF means mean time between failures.

| Change from default | PWC | Difference | Paired 95% interval |
|---|---|---|---|
| Failure MTBF 10,000 s | 58.3% | −4.0 pp | −6.2 to −1.8 pp |
| Failure MTBF 5,000 s | 50.5% | −11.8 pp | −14.5 to −9.2 pp |
| 1 random arrival/min | 51.9% | −10.5 pp | −12.5 to −8.5 pp |
| 2 random arrivals/min | 38.6% | −23.7 pp | −25.9 to −21.4 pp |
| 0 scripted outages | 62.5% | +0.1 pp | −1.5 to +1.7 pp |
| 3 scripted outages | 59.8% | −2.6 pp | −4.5 to −0.8 pp |

Two arrivals per minute increased completed jobs from 49.6 to 65.3 on average, yet incoming priority weight grew faster than service. Mean per-run planning p95 rose from 1.66 to 4.31 s and churn from 2.8% to 9.9%. At 5,000 s MTBF, mean failures rose from 3.5 to 9.1.

**Sources** · [E5 full report](../reports/scalability/report.md) · [E6 full report](../reports/dynamic_robustness/report.md)

## Solver comparison and benchmark history

### E7 · How close do heuristics come to the solver?

The 60 s CP-SAT solve budget yielded three **OPTIMAL** model solutions and 17 **FEASIBLE** incumbents with open bounds. The mean model gap to the solver’s bound was 14.14%. The study compared the heuristics and incumbent under a shared planned objective, then rebuilt exact paths for a separate executed objective check.

| Method | Planned gap to incumbent, 95% CI | Assigned | Mean solve/run time |
|---|---|---|---|
| CP-SAT reference | Reference | 184 / 191 | 56.89 s |
| Insertion | −0.12% [−0.36%, +0.15%] | 185 / 191 | 0.21 s |
| Insertion + ALNS | −0.16% [−0.39%, +0.11%] | 186 / 191 | 0.28 s |
| CBBA | +11.86% [+0.10%, +27.36%] | 183 / 191 | 0.21 s |

Gap is (reference score − heuristic score) divided by the absolute reference score. A negative value means the heuristic scored higher under the shared evaluator. All three planned-objective paired tests had Holm-adjusted p ≈ 0.883. The bootstrap interval for the CBBA mean and the paired signed-rank test summarise different aspects of the sample. No validator violations were recorded in E7. The three proven optima apply to the discretised model.

### How earlier experiments fit

| Stage | What the benchmark found |
|---|---|
| Phase 5 · 2026-12-16 refresh | Compared with Greedy + Reactive, Insertion + QueueAware used 14.78 fewer Wh/task with response 256 s faster. ALNS + QueueAware used 20.10 fewer Wh/task with response 252.2 s faster. Mean PWC was lower by 2.24 and 1.27 pp respectively |
| Phase 6 · 2026-12-16 refresh | In full connectivity, EA-CBBA reached 99.9% of central insertion PWC (95% interval 98.1–101.9%). In the blackout study, hybrid with relay planning reached 93.8% of the no-blackout central reference PWC. Its matching relay connectivity change was +1.05 pp, Holm p = 0.489 |
| Phase 7 · original paired study | 10 seeds per arm. Busy replanning vs idle-only raised PWC from 57.3% to 62.8%, cut critical response from 15.77 to 5.64 min and reduced energy from 181.98 to 168.29 Wh/task |

Phase 5 changed both allocator and energy policy. Phase 9 E1 held QueueAware fixed. These different controls explain how the energy comparisons can point in different directions. The refreshed Phase 5 gap study (one proven model optimum) and E7 (three) are separate runs.

**Sources** · [E7 solver report](../reports/heuristic_optimality_gap/report.md) · [Phase 5](progress/phase-5.md) · [Phase 6](progress/phase-6.md) · [Phase 7](progress/phase-7.md)

## What the default mission achieved

| Requirement | Target | 30-seed evidence |
|---|---|---|
| Priority-weighted completion | ≥90% | 62.3% · missed |
| Critical response | ≤4 min | 5.70 min · missed. 293 of 389 released priority-5 jobs started |
| Deadline satisfaction | ≥85% | 47.4% · missed |
| Battery depletion | Zero | Zero in the default arm · met in this sample |
| Reserve violations | Zero | 43 reserve entries · missed |
| Energy per completed task | ≥15% below greedy | 179.57 Wh default. In E1, matched insertion + ALNS used 8.7% more than greedy · missed |
| Charging queue wait | ≥30% below reactive | 0.66 min default. Matched E2 contrast cut wait 78.4% · met in that comparison |
| Centralized planning maximum | ≤2 s | 6.16 s worst · missed |
| Decentralized planning maximum | ≤5 s | 0.38 s worst in default isolated groups. Exceeded 5 s under severe E4 stress |
| Fleet utilisation | ≥70% | 45.6% · missed |
| Survey coverage | ≥95% | 81.6% · missed |
| Connectivity | Report | 99.2% mean |

### What the event records show

**Phase 9 full mission suite.** Across E1–E6, the saved results contain **26 depletions, 2,985 reserve entries, 18 collisions and 2 invalid plans**. Repeated treatments can reproduce the same seed-level event. Each depletion followed an emergency-landing command. The invalid plans were projected station-capacity violations. A reserve entry is an early operating-threshold event, while depletion means reaching the usable battery floor in flight.

**Two examples worth explaining.** In seed 42, all eight eligible aircraft failed SAR-01’s battery-reserve check for the full sweep even on a full pack from the nearest station. In E1’s ALNS seed 25, VTOL-01 began an emergency landing with 107.26 Wh and reached the usable floor 41 s later, at 6.94 m altitude. Its landing route climbed on approach. The report identifies the lack of a pre-dispatch energy comparison for that reflex route. In seed 1, a separate hazard trace shows nine incursion ticks after a fire appeared around HEAVY-03 and before its simulated failure.

> **Conclusion for a presentation.** The simulator demonstrates measurable scheduling improvements and exposes where the system falls short. The evidence supports continued simulation research and identifies concrete safety and latency issues to fix.

**Sources** · [Default KPI evaluation and event traces](progress/phase-9.md) · [Default arm and robustness data](../reports/dynamic_robustness/report.md)

## What has been validated

| Phase | Delivered or recorded |
|---|---|
| 0–1 | Project setup, schema and YAML validation, seeded core, procedural world and scenario generation |
| 2–3 | Aircraft and battery models, station scheduler, 3D planners, coverage, deconfliction and cost oracle |
| 4–5 | Tick engine and aircraft agents, run logs, centralized baselines, energy-aware insertion, ALNS and small-instance reference |
| 6–7 | Distributed bidding, hybrid coordination, relays, plan reconciliation and event-triggered replanning |
| 8 | Web console, API and design, tablet/wall variants, figures, replay and MP4 export. Human design acceptance remains open |
| 9 | E1–E7, compact data and figures, regression runs and refreshed Phase 5–6 evidence |
| 10 | Formal hardening and handoff phase deferred, including profiling, coverage targets and fresh-clone verification. Hardware integrations remain stretch work |

**Recorded project checks.** Phase 9 reports 653 non-slow Python tests passed with 84 deselected, three full 90-minute golden regressions passed for seeds 1–3, and 37 frontend unit tests passed. Ruff and mypy passed. Its implementation commit has a recorded passing Python and frontend CI run. Phase 8 records browser checks for live console actions, replay, tablet, wall, visual comparisons and performance.

**Open usability and accessibility checks.** The console gate still calls for real participants, keyboard-only workflows, grayscale interpretation and full WCAG 2.2 AA verification. A post-fix stream sample reached 5.01 messages/s after excluding the first 10 seconds. It averaged 4.77 messages/s with startup included and recorded a 3.38 s startup gap. This sample measures API delivery on local hardware.

**Limits of the evidence.** The city, radio network, sensors, airframe estimates and weather are synthetic. Search detections are simulated, the airframe parameters are uncalibrated against named commercial vehicles, and the VTOL model omits transition energy. The 30 seeds quantify variation within these configurations. Field performance, other disaster types and cross-machine timing need their own measurements. E5 uses an assessment-only workload. E7 mostly compares approximate incumbents.

**Work remaining in the project.** The recorded gaps point to emergency-landing energy checks, the projected S1 booking conflict, startup and tail planning time, and low service rates for deliveries and long relay shifts. The console still needs operator validation. Certified flight control, real-flight validation, a production vision pipeline and regulatory tooling are outside the v1 scope.

**Sources** · [Progress records](progress/phase-9.md) · [Console acceptance checklist](design/reviews/non-negotiables.md) · [Phase 10 scope](PRD.md#phase-10-documentation-hardening-and-stretch-goals-2-days--optional)

## A 10-minute presentation

| Slide | Time | What to say or show |
|---|---|---|
| 1 · The disaster-response problem | 0:45 | Open with the competing demands of thermal search, delivery and relay, and the battery constraint |
| 2 · Scenario and fleet | 0:55 | Show the synthetic city, the four aircraft types and the 90-minute mission |
| 3 · Architecture | 0:55 | Follow a task through the world, planner, aircraft execution and console |
| 4 · The joint decision | 1:10 | Explain route cost, capability, battery reserve and queue reservation with one delivery example |
| 5 · Blackouts and replanning | 1:00 | Explain local bundles, hybrid mode and recovery from a station outage |
| 6 · How it was tested | 0:45 | Explain paired seeds and PWC. Show what the 2,700 runs represent |
| 7 · Main measured outcomes | 1:20 | Show E3 39.5% → 61.1% PWC and E2 2.17 → 0.47 min wait. State that the energy-saving goal was missed |
| 8 · Console demonstration | 1:20 | Select an aircraft, compare SoC with reserve, and jump to the SCOUT-03 failure |
| 9 · Limits and conclusion | 1:50 | Compare 62.3% default PWC with 90% target, explain safety events and summarise next work |

**Suggested opening.** “Imagine a hospital asks for a medical delivery while another drone is searching rubble with a thermal camera. Which aircraft should take the delivery, and can it finish and reach a charger that has a free slot? This project simulates those decisions and tests them under failures and blackouts.”

**Demo script.** Open a saved seed-1 default mission and select SCOUT-03. Show its route and numeric SoC and reserve. Jump to the scripted motor fault at T+35 min and show the failure status and alert. Use an existing exported clip as the fallback. The exact demo actions can be rehearsed offline with a saved replay.

```bash
# From the repository root. Install once.
uv sync --locked && npm --prefix frontend ci

# Run a recorded 90-minute seed-1 mission and start the console.
uv run uavsim run --seed 1 --validate-plans
uv run uavsim dashboard

# Run a small E1 trial into a separate path and generate its figures.
uv run uavsim experiment configs/experiments/allocation_comparison.yaml \
  --seeds 1 --workers 1 --out-dir runs/presentation-e1
uv run uavsim figures runs/presentation-e1
```
The local console is usually at `http://localhost:5173`. Load the saved run from the replay menu. Keep to eight workers or fewer for experiment batches on this project’s development machine.

**Sources** · [CLI implementation](../src/uavsim/cli.py) · [Replay guide](replay.md) · [Repository replay MP4](../proof/replay/replay.mp4)

## Likely questions and short answers

**Why can no single allocator be called the winner?** E1 ranks them differently by PWC, response and Wh per completed task. The correct comparison depends on the mission priority and keeps the charging policy fixed.

**Why can better completion coexist with missed safety targets?** A higher completion average describes service across missions. Reserve entries, depletions and collisions measure individual failures. The default study and the wider stress suite had different safety outcomes.

**Does 61.1% prove that joint planning is always better?** In E3, 29 of 30 matched missions improved PWC over the specific decoupled baseline. The paired interval clears the target under the tested assumptions. Other fleet mixes, scenarios and baselines would need evaluation.

**How can a heuristic beat an exact solver?** A solver can return a feasible incumbent when time expires. An incumbent can be worse than another feasible solution. Even a proven optimum is for the discretised model and its objective.

**What is original in the project?** The system integrates routing, charging reservations, task assignment, communications and replanning in one benchmarked disaster-response simulator. Individual methods such as D* Lite, CBBA and the rotary-wing power model are drawn from prior work.

**Can it control real drones?** The delivered system runs simulated UAVs with simulated sensors and flight dynamics. ROS 2 and PX4 integration were listed as stretch goals.

### Glossary

| Term | Meaning |
|---|---|
| UAV · VTOL · SAR | Unmanned aerial vehicle · vertical take-off and landing · search and rescue |
| GCS · NFZ · SoC | Ground control station · no-fly zone · battery state of charge |
| CBBA · EA-CBBA · ALNS | Consensus-based bundle algorithm · energy-aware CBBA · adaptive large neighbourhood search |
| PWC · KPI · CI · pp | Priority-weighted completion · key performance indicator · confidence interval · percentage points |
| CP-SAT · MTBF · RSS | Constraint programming with Boolean satisfiability · mean time between failures · resident set size |
| p95 · Churn | 95th percentile · change in the planned assignment set from one round to the next |

### Evidence to open during questions

- **Design and code.** Read the [requirements](PRD.md), [algorithm guide](algorithms.md) and [default configuration](../configs/default.yaml). The Git baseline of this study report is `b1bbfb7`.
- **Results.** Start with the [Phase 9 index](../reports/summary.md), [progress and acceptance record](progress/phase-9.md), and its linked per-study reports, CSVs and PDF figures.
- **Console.** See the [replay workflow](replay.md) and the [operator acceptance checks](design/reviews/operator-checks.md).

## Figures for the results slides

These plots come from the saved experiment reports. Use the [experiment tables](#faster-response-and-shorter-queues) for the rounded numbers and comparison conditions.

![E1. An allocator’s position depends on both mission completion and energy per completed task. See the [E1 response-time comparison](#e1--which-allocator-performs-best).](../reports/allocation_comparison/figures/pareto_pwc_energy.png)

*E1. An allocator’s position depends on both mission completion and energy per completed task. See the [E1 response-time comparison](#e1--which-allocator-performs-best).*

![E4. Priority-weighted completion across blackout areas with a 0.30 packet-loss floor. A blackout covered part of the city for 15 minutes.](../reports/comm_degradation_sweep/figures/blackout_pwc_loss-0.3.png)

*E4. Priority-weighted completion across blackout areas with a 0.30 packet-loss floor. A blackout covered part of the city for 15 minutes.*

**Sources** · [E1 report and figures](../reports/allocation_comparison/report.md) · [E4 report and figures](../reports/comm_degradation_sweep/report.md)

## Figures for the workload slides

The scalability and arrivals experiments have different task mixes. The first batches assessment jobs at T+0. The second increases random mission arrivals under the default disaster scenario.

![E5. Priority-weighted completion across the fleet-size and workload grid. Planning time and memory are reported separately.](../reports/scalability/figures/scalability_pwc.png)

*E5. Priority-weighted completion across the fleet-size and workload grid. Planning time and memory are reported separately.*

![E6. Priority-weighted completion as random arrivals increase. The [E6 paired comparisons](#e6--how-much-do-changing-conditions-matter) quantify the change from default.](../reports/dynamic_robustness/figures/robustness_pwc_by_arrival_rate_per_min.png)

*E6. Priority-weighted completion as random arrivals increase. The [E6 paired comparisons](#e6--how-much-do-changing-conditions-matter) quantify the change from default.*

**Sources** · [E5 report and figures](../reports/scalability/report.md) · [E6 report and figures](../reports/dynamic_robustness/report.md)
