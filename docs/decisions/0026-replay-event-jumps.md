# 0026. Show the result of a replay event

2026-12-15. PRD §9.13 and §21.6 task 7.

A replay paused at time `t` has completed the previous tick. The engine
applies events stamped `t` at the start of the next tick. In the seed 1
default replay, jumping to the 2100 s failure previously showed SCOUT-03
alive with no failure alert.

Use the `jump` action on `POST /sim/control` for the timeline and event
log buttons. The client supplies the event timestamp. The server advances
to that time plus the configured simulation step, bounded by the run end.
The button still names the event's logged time. For the default 1 s step,
the clock reads 2101 s when the failure is visible.

The scrubber, ordinary `seek` requests and MP4 frame selection retain their
existing exact-time behaviour. Both operations are replay-only.
