# 0025. Recheck pad hazards before allocation and departure

2026-12-15. Extends ADRs 0010 and 0016.

The station check prevents planning **to** a blocked station. A UAV already
charging or queued there can still be offered work. In the Phase 6 communication
blackout experiment, centralized seed 30, S1 became unusable at 4574 s. HEAVY-03
was given invalid routes from S1 at 5121 and 5137 s. The validator logged both
violations. Execution aborted those routes later.

SCOUT-02 finished charging at 5256.835 s. Its earlier departure clearance was
still set. It climbed before the next tick's route check and spent one tick in
the hazard before landing back.

Use the existing live, buffered no-takeoff check for UAVs on the ground. Exclude
them from the allocation group and busy-task release while blocked. Recheck the
pad before using a cached departure slot. Airborne UAVs keep their escape
behaviour and the operator's grounded set remains independent.

Regression tests in `test_step_start_checks.py` and `test_uav_agent.py` failed
before the change. The 5400 s rerun of `central_blackout` seed 30 with plan
validation recorded zero invalid plans, incursion ticks, collisions or depletions.
This single case does not replace the multi-seed acceptance reports.
