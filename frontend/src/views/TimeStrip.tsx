// Time strip: the whole mission on one line. Event ticks are shape-coded by type, alert
// onsets are marked, and in replay the strip is the scrubber.
import { scaleLinear } from "d3-scale";
import { useState, type ReactElement } from "react";
import type { State } from "../api/client";
import { control } from "./control";
import { met } from "./format";

function mark(type: string, x: number, alert: boolean): ReactElement {
  const cls = `tick-mark${alert ? " alert" : ""}`;
  const y = 16;
  if (type.includes("FAILURE"))
    return <path className={cls} d={`M${x - 4} ${y - 4}l8 8m0 -8l-8 8`} stroke="currentColor" />;
  if (type.includes("STATION"))
    return <rect className={cls} x={x - 3.5} y={y - 3.5} width={7} height={7} />;
  if (type.includes("HAZARD")) return <path className={cls} d={`M${x} ${y - 4.5}l4.5 8h-9z`} />;
  if (type.includes("COMM"))
    return <path className={cls} d={`M${x} ${y - 4.5}l4.5 4.5l-4.5 4.5l-4.5 -4.5z`} />;
  return <circle className={cls} cx={x} cy={y} r={2.2} />;
}

export function TimeStrip({ state }: { state: State }) {
  const [width, setWidth] = useState(1000);
  const replay = state.mode === "replay";
  const c = state.clock;
  const x = scaleLinear()
    .domain([0, Math.max(1, c.duration_s)])
    .range([8, width - 8]);
  const events = state.events.filter((e) => e.type.startsWith("EVENT_"));
  return (
    <footer className="timestrip" aria-label="Mission timeline">
      <span className="muted">{met(0)}</span>
      <div
        className="track"
        ref={(el) => {
          if (el && Math.abs(el.clientWidth - width) > 4) setWidth(el.clientWidth);
        }}
      >
        <svg aria-hidden>
          <rect className="past" x={x(0)} y={13} width={Math.max(0, x(c.t) - x(0))} height={6} />
          <line className="tick" x1={x(0)} x2={x(c.duration_s)} y1={16} y2={16} />
          {events.map((e, i) => (
            <g key={`${e.t}-${i}`}>{mark(e.type, x(e.t), false)}</g>
          ))}
          {state.alerts.map((a) => (
            <line key={a.id} className="tick alert" x1={x(a.t)} x2={x(a.t)} y1={4} y2={28} />
          ))}
          <line className="now" x1={x(c.t)} x2={x(c.t)} y1={2} y2={30} />
          <text className="t-label" x={x(c.t) + 4} y={44}>
            {met(c.t)}
          </text>
        </svg>
        {replay && (
          <input
            type="range"
            aria-label="Replay time"
            min={0}
            max={c.duration_s}
            step={1}
            defaultValue={c.t}
            key={Math.round(c.t / 10)}
            onPointerUp={(e) => control({ action: "seek", t: Number(e.currentTarget.value) })}
            onKeyUp={(e) => control({ action: "seek", t: Number(e.currentTarget.value) })}
          />
        )}
      </div>
      <span className="muted">{met(c.duration_s)}</span>
    </footer>
  );
}
