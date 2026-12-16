// Time strip: the whole mission on one line. Event ticks are shape-coded by type, alert
// onsets are marked, and in replay the strip is the scrubber and key event ticks are
// buttons that jump to the event.
import { scaleLinear } from "d3-scale";
import { useState, type KeyboardEvent, type ReactElement } from "react";
import type { State } from "../api/client";
import { missionEvents, useConsole } from "../state/store";
import { control, jumpLabel, jumpToEvent } from "./control";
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
  // While dragging, the scrubber shows the drag position, not the (still moving) clock.
  const [drag, setDrag] = useState<number | null>(null);
  const all = useConsole(missionEvents);
  const replay = state.mode === "replay";
  const c = state.clock;
  const status =
    c.status === "disconnected"
      ? "Disconnected"
      : c.status === "ended"
        ? "Ended"
        : c.playing
          ? replay
            ? "Playing replay"
            : "Running"
          : c.t === 0 && state.mode === "live"
            ? "Ready"
            : "Paused";
  const x = scaleLinear()
    .domain([0, Math.max(1, c.duration_s)])
    .range([8, width - 8]);
  const events = all.filter((e) => e.type.startsWith("EVENT_"));
  const labelToLeft = x(c.t) > width - 78;
  const seek = (t: number) => control({ action: "seek", t });
  const commit = () => {
    if (drag !== null) seek(drag);
    setDrag(null);
  };
  return (
    <footer className="timestrip" aria-label="Mission timeline">
      <div className="timeline-label">
        <h2>Mission timeline</h2>
        <span data-playing={c.playing}>{status}</span>
      </div>
      <span className="muted">{met(0)}</span>
      <div
        className="track"
        ref={(el) => {
          if (el && Math.abs(el.clientWidth - width) > 4) setWidth(el.clientWidth);
        }}
      >
        <svg>
          <g aria-hidden>
            <rect className="past" x={x(0)} y={13} width={Math.max(0, x(c.t) - x(0))} height={6} />
            <line className="tick" x1={x(0)} x2={x(c.duration_s)} y1={16} y2={16} />
          </g>
          {events.map((e, i) => {
            const label = replay ? jumpLabel(e) : null;
            if (!label)
              return (
                <g key={`${e.t}-${i}`} aria-hidden>
                  {mark(e.type, x(e.t), false)}
                </g>
              );
            return (
              <g
                key={`${e.t}-${i}`}
                role="button"
                tabIndex={0}
                aria-label={label}
                onClick={() => jumpToEvent(e)}
                onKeyDown={(k: KeyboardEvent) => {
                  if (k.key !== "Enter" && k.key !== " ") return;
                  k.preventDefault();
                  jumpToEvent(e);
                }}
              >
                <title>{label}</title>
                {mark(e.type, x(e.t), false)}
              </g>
            );
          })}
          <g aria-hidden>
            {state.alerts.map((a) => (
              <line key={a.id} className="tick alert" x1={x(a.t)} x2={x(a.t)} y1={4} y2={28} />
            ))}
            <line className="now" x1={x(c.t)} x2={x(c.t)} y1={2} y2={30} />
            <text
              className="t-label"
              x={x(c.t) + (labelToLeft ? -4 : 4)}
              y={44}
              textAnchor={labelToLeft ? "end" : "start"}
            >
              {met(c.t)}
            </text>
          </g>
        </svg>
        {replay && (
          <input
            type="range"
            aria-label="Replay time"
            aria-valuetext={met(drag ?? c.t)}
            min={0}
            max={c.duration_s}
            step={1}
            value={drag ?? c.t}
            onChange={(e) => setDrag(Number(e.currentTarget.value))}
            onPointerUp={commit}
            onKeyUp={commit}
            onBlur={commit}
          />
        )}
      </div>
      <span className="muted">{met(c.duration_s)}</span>
    </footer>
  );
}
