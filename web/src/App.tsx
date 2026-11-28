import { useEffect, useMemo, useRef, useState } from "react";
import { createRun, followRun, getConfig, getRun, getScenarios } from "./api";
import { deriveAgents } from "./agents";
import { AuditTrail } from "./components/AuditTrail";
import { ClaimFile } from "./components/ClaimFile";
import { DecisionPanel } from "./components/DecisionPanel";
import { ReviewPanel } from "./components/ReviewPanel";
import { Timeline } from "./components/Timeline";
import type { RunEvent, RunRecord, Scenario } from "./types";

type Phase = "idle" | "running" | "done" | "failed";

export default function App() {
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [liveAvailable, setLiveAvailable] = useState(false);
  const [mode, setMode] = useState<"replay" | "live">("replay");
  const [passcode, setPasscode] = useState("");
  const [phase, setPhase] = useState<Phase>("idle");
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [run, setRun] = useState<RunRecord | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const stop = useRef<(() => void) | null>(null);

  useEffect(() => {
    Promise.all([getScenarios(), getConfig()])
      .then(([s, c]) => {
        setScenarios(s);
        setSelected(s[0]?.id ?? "");
        setLiveAvailable(c.live_available);
      })
      .catch(() => setError("Couldn't reach the API. Start it with: uvicorn src.api.main:app"));
    return () => stop.current?.();
  }, []);

  const scenario = scenarios.find((s) => s.id === selected);
  const agents = useMemo(() => deriveAgents(events, phase === "done"), [events, phase]);
  const completed = events.find((e): e is Extract<RunEvent, { type: "completed" }> => e.type === "completed");
  const claim = run?.claim ?? completed?.claim ?? null;
  const review = run?.reviews[0];

  function pick(id: string) {
    if (phase === "running") return;
    stop.current?.();
    setSelected(id);
    setEvents([]);
    setRun(null);
    setRunId(null);
    setPhase("idle");
    setError(null);
  }

  async function start() {
    if (!scenario) return;
    stop.current?.();
    setEvents([]);
    setRun(null);
    setError(null);
    setPhase("running");
    try {
      const { run_id } = await createRun(scenario.id, mode, passcode);
      setRunId(run_id);
      stop.current = followRun(
        run_id,
        (ev) => {
          setEvents((prev) => [...prev, ev]);
          if (ev.type === "error") setError(`The run failed: ${ev.message}`);
        },
        async () => {
          try {
            const record = await getRun(run_id);
            setRun(record);
            setPhase(record.status === "failed" ? "failed" : "done");
          } catch {
            setPhase("done");
          }
        },
        (msg) => {
          setError(msg);
          setPhase("failed");
        },
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't start the run.");
      setPhase("failed");
    }
  }

  const canStart =
    !!scenario && phase !== "running" &&
    (mode === "replay" ? scenario.has_recording : liveAvailable && passcode.length > 0);

  return (
    <div className="desk">
      <header className="masthead">
        <div>
          <h1 className="wordmark">Claims Desk</h1>
          <p className="lede">
            Seven Claude agents take an auto claim from first notice of loss to a decision,
            and every dollar of the payout traces back to a document. A person makes the final call.
          </p>
        </div>
        <a className="repo-link" href="https://github.com/meghanaNanuvala/insurance-ai-agents">Source on GitHub</a>
      </header>

      <nav className="tabs" aria-label="Sample claims">
        {scenarios.map((s) => (
          <button
            key={s.id}
            className={`tab${s.id === selected ? " tab--on" : ""}`}
            aria-pressed={s.id === selected}
            onClick={() => pick(s.id)}
            disabled={phase === "running" && s.id !== selected}
          >
            <span className="tab-title">{s.title}</span>
            <span className="tab-sub">{s.summary}</span>
          </button>
        ))}
      </nav>

      <div className="controls">
        <fieldset className="choice" disabled={phase === "running"}>
          <legend className="sr-only">Run mode</legend>
          <label className={mode === "replay" ? "is-on" : ""}>
            <input type="radio" name="mode" checked={mode === "replay"} onChange={() => setMode("replay")} />
            Replay a recorded run
          </label>
          <label className={mode === "live" ? "is-on" : ""} title={liveAvailable ? "" : "Live runs aren't enabled on this server."}>
            <input type="radio" name="mode" checked={mode === "live"} onChange={() => setMode("live")} disabled={!liveAvailable} />
            Run live on Claude
          </label>
        </fieldset>
        {mode === "live" && (
          <label className="field field--inline">
            <span>Passcode</span>
            <input type="password" value={passcode} onChange={(e) => setPasscode(e.target.value)} autoComplete="off" />
          </label>
        )}
        <button className="btn btn--primary" onClick={start} disabled={!canStart}>
          {phase === "running" ? "Processing…" : phase === "idle" ? "Process claim" : "Process again"}
        </button>
        <p className="controls-note">
          {mode === "replay"
            ? "Replays a real recorded run at 3x speed. Free, no API calls."
            : liveAvailable ? "Calls Claude for every agent step; takes about a minute." : "Live runs aren't enabled on this server."}
        </p>
      </div>

      {error && <p className="banner-error" role="alert">{error}</p>}

      {scenario && (
        <main className="grid">
          <ClaimFile scenario={scenario} />
          <Timeline agents={agents} />
          <div className="column">
            {claim && phase !== "running" ? (
              <>
                <DecisionPanel claim={claim} finalMessage={completed?.final_message ?? ""} review={review} />
                {runId && run && claim.decision && (
                  <ReviewPanel key={runId} runId={runId} aiDecision={claim.decision} review={review} onReviewed={setRun} />
                )}
              </>
            ) : (
              <section className="panel placeholder">
                <p className="eyebrow">Pipeline decision</p>
                <p className="placeholder-text">
                  {phase === "running"
                    ? "The decision, payout calculation and review appear when the compliance agent finishes."
                    : "Process the claim to see the decision, the payout calculation and the review step."}
                </p>
              </section>
            )}
          </div>
          {claim?.audit_log && phase !== "running" && (
            <AuditTrail entries={claim.audit_log} reviews={run?.reviews ?? []} />
          )}
        </main>
      )}
    </div>
  );
}
