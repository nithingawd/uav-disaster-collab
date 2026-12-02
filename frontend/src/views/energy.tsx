// Energy view: fleet energy budget and a per-station timeline of reservations (time against
// station), the selected UAV's bookings in the course ink, offline stations hatched.
import { scaleLinear } from "d3-scale";
import { useState } from "react";
import type { State } from "../api/client";
import { ENERGY } from "../design/theme";
import { select, useConsole } from "../state/store";
import { fmt, met } from "./format";

// Chart geometry per device class (tokens size.energy): the tablet draws at its measured
// width (no scaling of the type) with touch-height rows and room for larger station labels.
const TICKS_MIN = ENERGY["ticks-min"];
const HORIZON_S = TICKS_MIN[TICKS_MIN.length - 1]! * 60;

export function EnergyView({ state }: { state: State }) {
  const sel = useConsole((s) => s.selection);
  const device = useConsole((s) => s.device);
  const g = ENERGY[device];
  const { row: ROW, label: LABEL, l1, l2, bar } = g;
  const [measured, setMeasured] = useState<number>(ENERGY.laptop.width);
  const W = device === "tablet" ? measured : ENERGY.laptop.width;
  const right = W - g["pad-right"];
  const t0 = state.clock.t;
  const x = scaleLinear()
    .domain([t0, t0 + HORIZON_S])
    .range([LABEL, right])
    .clamp(true);
  // explicit ticks: now, +15, +30, +45 min; the last is anchored at its end so it never clips
  const ticks = TICKS_MIN.map((m) => t0 + m * 60);
  const alive = state.uavs.filter((u) => u.alive);
  const total = alive.reduce((a, u) => a + u.capacity_wh, 0);
  const soc = alive.reduce((a, u) => a + u.soc_wh, 0);
  const reserve = alive.reduce((a, u) => a + Math.min(u.reserve_wh, u.soc_wh), 0);
  const h = g.axis + state.stations.length * ROW;
  const selUav = sel?.kind === "uav" ? sel.id : null;
  return (
    <section aria-label="Energy" data-testid="energy-view">
      <div className="budget">
        <div className="section-head" style={{ padding: 0 }}>
          <h2>Fleet energy</h2>
          <span className="muted">
            {fmt(soc)} of {fmt(total)} Wh · reserve {fmt(reserve)} Wh
          </span>
        </div>
        <div
          className="budget-bar"
          role="img"
          aria-label={`Fleet energy ${fmt(soc)} Wh of ${fmt(total)} Wh, of which ${fmt(reserve)} Wh is reserve`}
        >
          <span className="reserve" style={{ width: `${total ? (100 * reserve) / total : 0}%` }} />
          <span
            className="usable"
            style={{ width: `${total ? (100 * (soc - reserve)) / total : 0}%` }}
          />
        </div>
        <p className="faint">Hatched: reserve that plans may not use. Solid: usable energy.</p>
      </div>
      <div className="section-head">
        <h2>Stations, next 45 min</h2>
        <span className="muted">bars: charge and swap bookings</span>
      </div>
      <div
        className="timeline"
        ref={(el) => {
          if (el && el.clientWidth > 0 && Math.abs(el.clientWidth - measured) > 4)
            setMeasured(el.clientWidth);
        }}
      >
        <svg
          viewBox={`0 0 ${W} ${h}`}
          role="img"
          aria-label="Station reservations over the next 45 minutes"
        >
          <defs>
            <pattern
              id="hatch-danger"
              width={g.hatch}
              height={g.hatch}
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <line
                x1="0"
                y1="0"
                x2="0"
                y2={g.hatch}
                stroke="var(--c-danger)"
                strokeWidth={g["hatch-px"]}
              />
            </pattern>
          </defs>
          <g className="axis">
            {ticks.map((t, i) => (
              <g key={i}>
                <line className="gridline" x1={x(t)} x2={x(t)} y1={g["grid-y"]} y2={h} />
                <text
                  x={x(t)}
                  y={g["tick-y"]}
                  textAnchor={i === 0 ? "start" : i === ticks.length - 1 ? "end" : "middle"}
                >
                  {i === 0 ? "now" : `+${TICKS_MIN[i]} min`}
                </text>
              </g>
            ))}
          </g>
          <line className="now" x1={x(t0)} x2={x(t0)} y1={g["grid-y"]} y2={h} />
          {state.stations.map((s, i) => {
            const y = g.top + i * ROW;
            return (
              <g
                key={s.id}
                onClick={() => select({ kind: "station", id: s.id })}
                style={{ cursor: "pointer" }}
              >
                {/* the whole row is the tap target, not just its ink */}
                <rect className="hit" x={0} y={y} width={W} height={ROW} />
                <text className="row-label name" x={0} y={y + l1}>
                  {s.id}
                  {s.mobile ? " (mobile)" : ""}
                </text>
                <text className="row-label" x={0} y={y + l2}>
                  {s.online ? `${s.occupancy}/${s.slots} · queue ${s.queue.length}` : "offline"}
                </text>
                {!s.online && (
                  <rect
                    className="offline"
                    x={LABEL}
                    y={y + g["resv-inset"] / 2}
                    width={right - LABEL}
                    height={ROW - 2 * g["resv-inset"]}
                  />
                )}
                {s.reservations.map((r) => {
                  const x0 = x(r.start_s);
                  const x1 = Math.max(x(r.end_s), x0 + g["resv-min"]);
                  const mine = r.uav_id === selUav;
                  return (
                    <g key={`${r.uav_id}-${r.start_s}`}>
                      <rect
                        className={`resv ${r.kind.toLowerCase()} ${mine ? "mine" : ""}`}
                        x={x0}
                        y={y + g["resv-inset"]}
                        width={x1 - x0}
                        height={ROW - 3 * g["resv-inset"]}
                      >
                        <title>
                          {r.uav_id} {r.kind.toLowerCase()} {met(r.start_s)} to {met(r.end_s)}
                        </title>
                      </rect>
                      {x1 - x0 > g["resv-label-min"] && (
                        <text className="resv-label" x={x0 + g["resv-label-x"]} y={y + bar}>
                          {r.uav_id}
                        </text>
                      )}
                    </g>
                  );
                })}
              </g>
            );
          })}
        </svg>
      </div>
      <table className="grid">
        <thead>
          <tr>
            <th>Station</th>
            <th>State</th>
            <th className="num">Pads</th>
            <th>Queue</th>
            <th className="num">Spare packs</th>
          </tr>
        </thead>
        <tbody>
          {state.stations.map((s) => (
            <tr
              key={s.id}
              data-station={s.id}
              aria-selected={sel?.kind === "station" && sel.id === s.id}
              onClick={() => select({ kind: "station", id: s.id })}
            >
              <td>
                <button
                  type="button"
                  className="rowbtn"
                  onClick={(e) => {
                    e.stopPropagation();
                    select({ kind: "station", id: s.id });
                  }}
                >
                  {s.id}
                </button>
              </td>
              <td className={s.online ? (s.usable ? undefined : "state-caution") : "state-danger"}>
                {s.online ? (s.usable ? "online" : "online, hazard") : "OFFLINE"}
              </td>
              <td className="num">
                {s.occupancy}/{s.slots}
              </td>
              <td>{s.queue.length ? s.queue.join(", ") : "–"}</td>
              <td className="num">{s.spare_packs ?? "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
