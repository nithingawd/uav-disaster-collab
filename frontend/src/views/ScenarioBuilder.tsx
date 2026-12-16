import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { ScenarioMap } from "../map/ScenarioMap";
import {
  type Capabilities,
  type Draft,
  type Job,
  type Preview,
  jobPosition,
  message,
  plannerName,
  result,
  title,
} from "./workspaceData";

const types: Job["type"][] = ["ASSESS", "DELIVERY", "SURVEY", "SAR", "RELAY", "CONFIRM"];

function square([x, y]: [number, number], size: number): [number, number][] {
  const r = size / 2;
  return [
    [x - r, y - r],
    [x + r, y - r],
    [x + r, y + r],
    [x - r, y + r],
  ];
}

function withPosition(job: Job, point: [number, number]): Job {
  if (job.polygon?.length) {
    const [x, y] = jobPosition(job);
    return {
      ...job,
      polygon: job.polygon.map(([px, py]) => [px + point[0] - x, py + point[1] - y]),
    };
  }
  if (job.type === "DELIVERY") return { ...job, drop: point };
  return { ...job, pos: job.pos?.length === 3 ? [...point, job.pos[2]] : point };
}

export function ScenarioBuilder({
  source,
  draftKey,
  capabilities,
  launch,
  compare,
}: {
  source: Preview;
  draftKey: string;
  capabilities: Capabilities;
  launch: (revision: string) => Promise<void>;
  compare: (revision: string) => void;
}) {
  const cache = `uavsim.builder.${draftKey || source.draft.base}`;
  const [draft, setDraft] = useState<Draft>(() => {
    try {
      const stored = sessionStorage.getItem(cache);
      return stored ? (JSON.parse(stored) as Draft) : source.draft;
    } catch {
      return source.draft;
    }
  });
  const [preview, setPreview] = useState(source);
  const [count, setCount] = useState(draft.tasks.length);
  const [chosen, setChosen] = useState<string>();
  const [setupOpen, setSetupOpen] = useState(false);
  const jobFields = useRef<HTMLFieldSetElement>(null);
  useEffect(() => {
    if (chosen && jobFields.current && jobFields.current.offsetParent) {
      jobFields.current.scrollIntoView({ block: "nearest" });
    }
  }, [chosen, setupOpen]);

  const [place, setPlace] = useState<"add" | "move">();
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const job = draft.tasks.find((item) => item.id === chosen);
  const position = job ? jobPosition(job) : undefined;
  const station = Object.keys(preview.stations)[0] ?? "";
  function update(next: Draft) {
    setDraft(next);
    setNote("");
    try {
      sessionStorage.setItem(cache, JSON.stringify(next));
    } catch {
      /* draft stays in memory */
    }
  }
  function updateJob(next: Job) {
    update({ ...draft, tasks: draft.tasks.map((item) => (item.id === next.id ? next : item)) });
  }
  function addJob(point: [number, number]) {
    if (draft.tasks.length >= capabilities.max_jobs) {
      setError(`This scenario supports up to ${capabilities.max_jobs} initial jobs.`);
      return;
    }
    const id = `JOB-${crypto.randomUUID().slice(0, 8)}`;
    update({
      ...draft,
      tasks: [
        ...draft.tasks,
        {
          id,
          type: "ASSESS",
          priority: 5,
          release: 0,
          pos: point,
          soft_deadline: draft.duration_s,
          min_uavs: 1,
          payload_kg: 0,
        },
      ],
    });
    setChosen(id);
    setSetupOpen(true);
  }
  async function run(label: string, action: () => Promise<void>) {
    setBusy(label);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy("");
    }
  }
  async function validate(next: Draft) {
    const validated = (await result(api.POST("/workspace/preview", { body: next }))) as Preview;
    setPreview(validated);
    return validated;
  }
  async function finish(kind: "save" | "compare" | "launch") {
    const labels = {
      save: "Saving scenario",
      compare: "Preparing comparison",
      launch: "Validating scenario",
    };
    await run(labels[kind], async () => {
      const validated = await validate(draft);
      if (
        kind !== "save" &&
        validated.warnings.length &&
        !window.confirm(`${validated.warnings.join("\n")}\nContinue with this workload?`)
      )
        return;
      const id = await result(api.POST("/workspace/scenarios", { body: draft }));
      if (kind === "save") {
        setNote("Scenario saved. It is available from Open scenario.");
        try {
          sessionStorage.removeItem(cache);
        } catch {
          /* storage unavailable */
        }
      } else if (kind === "compare") compare(id);
      else {
        setBusy("Building the simulation world");
        await launch(id);
      }
    });
  }
  const archived = useState(() => Object.keys(source.draft.fleet))[0];
  return (
    <section className="workspace-page builder" aria-labelledby="builder-title">
      <header className="workspace-page-head">
        <div>
          <h1 id="builder-title">Scenario Builder</h1>
          <p>Choose the fleet and place jobs on the simulation map.</p>
        </div>
        <div className="workspace-actions">
          <button
            className="btn btn-primary"
            disabled={!!busy}
            onClick={() => void finish("launch")}
          >
            Start live mission
          </button>
          <button
            className="btn"
            disabled={!!busy || !capabilities.research}
            title={capabilities.research ? undefined : "Requires local research access"}
            onClick={() => void finish("compare")}
          >
            Compare this scenario
          </button>
          <button className="btn" disabled={!!busy} onClick={() => void finish("save")}>
            Save scenario
          </button>
        </div>
      </header>
      {(error || busy || note) && (
        <div className="workspace-feedback" role={error ? "alert" : "status"}>
          {error || busy || note}
        </div>
      )}
      {preview.warnings.length > 0 && (
        <ul className="scenario-warnings">
          {preview.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      <button
        className="btn setup-toggle"
        aria-expanded={setupOpen}
        aria-controls="scenario-setup"
        onClick={() => setSetupOpen(!setupOpen)}
      >
        {setupOpen ? "Hide mission setup" : "Show mission setup"}
      </button>
      <div className="builder-grid" data-setup-open={setupOpen}>
        <form
          id="scenario-setup"
          className="workspace-editor"
          onSubmit={(e) => {
            e.preventDefault();
            void run("Validating preview", async () => {
              await validate(draft);
              setNote("Preview updated.");
            });
          }}
        >
          <label>
            Mission name
            <input
              maxLength={120}
              required
              value={draft.name}
              onChange={(e) => update({ ...draft, name: e.target.value })}
            />
          </label>
          <div className="field-pair">
            <label>
              Seed
              <input
                type="number"
                min={0}
                max={4294967295}
                required
                value={draft.seed}
                onChange={(e) => update({ ...draft, seed: e.target.valueAsNumber })}
              />
            </label>
            <label>
              Duration (s)
              <input
                type="number"
                min={capabilities.min_duration_s}
                max={capabilities.max_duration_s}
                required
                value={draft.duration_s}
                onChange={(e) => update({ ...draft, duration_s: e.target.valueAsNumber })}
              />
            </label>
          </div>
          <fieldset>
            <legend>Aircraft by class</legend>
            <div className="field-pair">
              {[...new Set([...capabilities.aircraft, ...archived])].map((cls) => (
                <label key={cls}>
                  {cls}
                  <input
                    type="number"
                    min={0}
                    max={capabilities.max_fleet}
                    value={draft.fleet[cls] ?? 0}
                    onChange={(e) =>
                      update({ ...draft, fleet: { ...draft.fleet, [cls]: Number(e.target.value) } })
                    }
                  />
                </label>
              ))}
            </div>
          </fieldset>
          <label>
            Planner
            <select
              value={draft.algorithm}
              disabled={!capabilities.research}
              onChange={(e) => update({ ...draft, algorithm: e.target.value })}
            >
              {!capabilities.planners[draft.algorithm] && (
                <option value={draft.algorithm}>{plannerName(draft.algorithm)}</option>
              )}
              {Object.entries(capabilities.planners).map(([id, [name]]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <p className="muted">{capabilities.planners[draft.algorithm]?.[1]}</p>
          <div className="workspace-actions">
            <button className="btn" disabled={!!busy}>
              Validate and update map
            </button>
          </div>
          <fieldset>
            <legend>Workload</legend>
            <label>
              Generated job count
              <input
                type="number"
                min={0}
                max={capabilities.max_jobs}
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
              />
            </label>
            <div className="workspace-actions">
              <button
                className="btn"
                type="button"
                disabled={!!busy}
                onClick={() => {
                  if (
                    draft.tasks.length &&
                    !window.confirm("Replace the current jobs and manual edits?")
                  )
                    return;
                  void run("Generating jobs", async () => {
                    const value = (await result(
                      api.POST("/workspace/generate", { body: { draft, count } }),
                    )) as Preview;
                    setPreview(value);
                    update(value.draft);
                    setChosen(undefined);
                  });
                }}
              >
                Generate jobs
              </button>
              <button
                className="btn"
                type="button"
                onClick={() =>
                  addJob([
                    Math.round(preview.world.size_m[0] / 2),
                    Math.round(preview.world.size_m[1] / 2),
                  ])
                }
              >
                Add job by coordinates
              </button>
            </div>
            <label>
              Job ({draft.tasks.length})
              <select value={chosen ?? ""} onChange={(e) => setChosen(e.target.value || undefined)}>
                <option value="">Select a job</option>
                {draft.tasks.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.id} · {item.type} · P{item.priority}
                  </option>
                ))}
              </select>
            </label>
          </fieldset>
          {job && position && (
            <fieldset ref={jobFields} className="job-fields">
              <legend>{job.id}</legend>
              <label>
                Job type
                <select
                  value={job.type}
                  onChange={(e) => {
                    const type = e.target.value as Job["type"];
                    const { id, priority, release, soft_deadline, hard_deadline } = job;
                    const extra =
                      type === "DELIVERY"
                        ? { pickup: station, drop: position, payload_kg: 1 }
                        : type === "SAR" || type === "SURVEY"
                          ? { polygon: square(position, 200) }
                          : type === "RELAY"
                            ? {
                                pos: position,
                                window: [release ?? 0, soft_deadline ?? draft.duration_s] as [
                                  number,
                                  number,
                                ],
                              }
                            : { pos: position };
                    updateJob({
                      id,
                      type,
                      priority,
                      release,
                      soft_deadline,
                      hard_deadline,
                      min_uavs: 1,
                      payload_kg: 0,
                      ...extra,
                    });
                  }}
                >
                  {types.map((type) => (
                    <option key={type}>{type}</option>
                  ))}
                </select>
              </label>
              <div className="field-pair">
                <label>
                  Easting (m)
                  <input
                    type="number"
                    value={Math.round(position[0])}
                    onChange={(e) =>
                      updateJob(withPosition(job, [Number(e.target.value), position[1]]))
                    }
                  />
                </label>
                <label>
                  Northing (m)
                  <input
                    type="number"
                    value={Math.round(position[1])}
                    onChange={(e) =>
                      updateJob(withPosition(job, [position[0], Number(e.target.value)]))
                    }
                  />
                </label>
                <label>
                  Priority
                  <input
                    type="number"
                    min={1}
                    max={5}
                    value={job.priority}
                    onChange={(e) => updateJob({ ...job, priority: Number(e.target.value) })}
                  />
                </label>
                <label>
                  Release (s)
                  <input
                    type="number"
                    min={0}
                    value={job.release ?? 0}
                    onChange={(e) => updateJob({ ...job, release: Number(e.target.value) })}
                  />
                </label>
                <label>
                  Deadline (s)
                  <input
                    type="number"
                    min={0}
                    value={job.soft_deadline ?? ""}
                    onChange={(e) =>
                      updateJob({
                        ...job,
                        soft_deadline: e.target.value === "" ? null : Number(e.target.value),
                      })
                    }
                  />
                </label>
                <label>
                  Hard deadline (s)
                  <input
                    type="number"
                    min={0}
                    value={job.hard_deadline ?? ""}
                    onChange={(e) =>
                      updateJob({
                        ...job,
                        hard_deadline: e.target.value === "" ? null : Number(e.target.value),
                      })
                    }
                  />
                </label>
              </div>
              {job.type === "DELIVERY" && (
                <div className="field-pair">
                  <label>
                    Pickup station
                    <select
                      value={typeof job.pickup === "string" ? job.pickup : ""}
                      onChange={(e) => updateJob({ ...job, pickup: e.target.value })}
                    >
                      {typeof job.pickup !== "string" && (
                        <option value="">Saved pickup coordinates</option>
                      )}
                      {Object.keys(preview.stations).map((id) => (
                        <option key={id}>{id}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Payload (kg)
                    <input
                      type="number"
                      min={0.1}
                      step="any"
                      value={job.payload_kg ?? 1}
                      onChange={(e) => updateJob({ ...job, payload_kg: Number(e.target.value) })}
                    />
                  </label>
                </div>
              )}
              {job.polygon && (
                <label>
                  Replace search area with square (m per side)
                  <input
                    type="number"
                    min={1}
                    placeholder="Enter side length"
                    onBlur={(e) => {
                      if (e.target.valueAsNumber > 0)
                        updateJob({ ...job, polygon: square(position, e.target.valueAsNumber) });
                    }}
                  />
                </label>
              )}
              {job.window && (
                <div className="field-pair">
                  <label>
                    Window start (s)
                    <input
                      type="number"
                      min={0}
                      value={job.window[0]}
                      onChange={(e) =>
                        updateJob({ ...job, window: [Number(e.target.value), job.window![1]] })
                      }
                    />
                  </label>
                  <label>
                    Window end (s)
                    <input
                      type="number"
                      min={0}
                      value={job.window[1]}
                      onChange={(e) =>
                        updateJob({ ...job, window: [job.window![0], Number(e.target.value)] })
                      }
                    />
                  </label>
                </div>
              )}
              <button
                className="btn"
                type="button"
                onClick={() => {
                  update({ ...draft, tasks: draft.tasks.filter((item) => item.id !== job.id) });
                  setChosen(undefined);
                }}
              >
                Remove job
              </button>
            </fieldset>
          )}
          <ScenarioEvents draft={draft} update={update} preview={preview} />
        </form>
        <section className="workspace-map-panel" aria-label="Place scenario jobs">
          <div className="workspace-actions">
            <button
              className="btn"
              aria-pressed={place === "add"}
              onClick={() => setPlace(place === "add" ? undefined : "add")}
            >
              {place === "add" ? "Click map to add job" : "Add job on map"}
            </button>
            {job && (
              <button
                className="btn"
                aria-pressed={place === "move"}
                onClick={() => setPlace(place === "move" ? undefined : "move")}
              >
                {place === "move" ? "Click new location" : "Move selected job"}
              </button>
            )}
          </div>
          <ScenarioMap
            world={preview.world}
            jobs={draft.tasks}
            stations={preview.stations}
            hazards={preview.hazards}
            selected={chosen}
            onPick={(id) => {
              setChosen(id);
              setSetupOpen(true);
            }}
            onPlace={
              place
                ? (point) => {
                    if (place === "move" && job) updateJob(withPosition(job, point));
                    else addJob(point);
                    setPlace(undefined);
                  }
                : undefined
            }
          />
        </section>
      </div>
    </section>
  );
}

function ScenarioEvents({
  draft,
  update,
  preview,
}: {
  draft: Draft;
  update: (d: Draft) => void;
  preview: Preview;
}) {
  const [kind, setKind] = useState<
    "STATION_OFFLINE" | "COMM_BLACKOUT" | "HAZARD_ADD" | "UAV_FAILURE"
  >("STATION_OFFLINE");
  const [time, setTime] = useState(60);
  const [duration, setDuration] = useState(60);
  const [subject, setSubject] = useState("");
  const [x, setX] = useState(Math.round(preview.world.size_m[0] / 2));
  const [y, setY] = useState(Math.round(preview.world.size_m[1] / 2));
  const [size, setSize] = useState(400);
  const aircraft = Object.entries(draft.fleet).flatMap(([cls, count]) =>
    Array.from(
      { length: Math.max(0, Math.min(40, count)) },
      (_, i) => `${cls}-${String(i + 1).padStart(2, "0")}`,
    ),
  );
  const choices = kind === "STATION_OFFLINE" ? Object.keys(preview.stations) : aircraft;
  return (
    <details className="scenario-events">
      <summary>Scripted events ({draft.events.length})</summary>
      <ul>
        {draft.events.map((event, i) => (
          <li key={`${event.type}-${i}`}>
            {title(event.type.toLowerCase())} at {event.t} s
            <button
              type="button"
              className="btn btn-sm"
              aria-label={`Remove ${event.type} at ${event.t} s`}
              onClick={() =>
                update({ ...draft, events: draft.events.filter((_, index) => index !== i) })
              }
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
      <label>
        Event type
        <select
          value={kind}
          onChange={(e) => {
            setKind(e.target.value as typeof kind);
            setSubject("");
          }}
        >
          <option value="STATION_OFFLINE">Station outage</option>
          <option value="COMM_BLACKOUT">Communications blackout</option>
          <option value="HAZARD_ADD">Temporary no-fly zone</option>
          <option value="UAV_FAILURE">Aircraft failure</option>
        </select>
      </label>
      <div className="field-pair">
        <label>
          Event start (s)
          <input
            type="number"
            min={0}
            value={time}
            onChange={(e) => setTime(Number(e.target.value))}
          />
        </label>
        {kind !== "UAV_FAILURE" && (
          <label>
            Event duration (s)
            <input
              type="number"
              min={1}
              value={duration}
              onChange={(e) => setDuration(Number(e.target.value))}
            />
          </label>
        )}
      </div>
      {kind === "STATION_OFFLINE" || kind === "UAV_FAILURE" ? (
        <label>
          {kind === "STATION_OFFLINE" ? "Station" : "Aircraft"}
          <select value={subject || choices[0] || ""} onChange={(e) => setSubject(e.target.value)}>
            {choices.map((choice) => (
              <option key={choice}>{choice}</option>
            ))}
          </select>
        </label>
      ) : (
        <div className="field-pair">
          <label>
            Event easting (m)
            <input type="number" value={x} onChange={(e) => setX(Number(e.target.value))} />
          </label>
          <label>
            Event northing (m)
            <input type="number" value={y} onChange={(e) => setY(Number(e.target.value))} />
          </label>
          <label>
            Area side (m)
            <input
              type="number"
              min={1}
              value={size}
              onChange={(e) => setSize(Number(e.target.value))}
            />
          </label>
        </div>
      )}
      <button
        className="btn"
        type="button"
        disabled={time < 0 || time >= draft.duration_s || (kind !== "UAV_FAILURE" && duration <= 0)}
        onClick={() => {
          const target = subject || choices[0];
          const payload =
            kind === "STATION_OFFLINE"
              ? { station: target, duration_s: duration }
              : kind === "UAV_FAILURE"
                ? { uav: target }
                : {
                    polygon: square([x, y], size),
                    duration_s: duration,
                    ...(kind === "HAZARD_ADD" ? { kind: "nfz" } : {}),
                  };
          update({ ...draft, events: [...draft.events, { type: kind, t: time, payload }] });
        }}
      >
        Add event
      </button>
    </details>
  );
}
