import type { AgentView } from "../agents";
import { labelFor } from "../agents";

function Step({ view, index }: { view: AgentView; index: number }) {
  const elapsed =
    view.startedAt !== undefined && view.finishedAt !== undefined
      ? `${(view.finishedAt - view.startedAt).toFixed(1)}s`
      : null;
  return (
    <li className={`step step--${view.status}`} aria-current={view.status === "working" ? "step" : undefined}>
      <span className="step-num" aria-hidden="true">{index + 1}</span>
      <div className="step-body">
        <div className="step-head">
          <h3 className="step-label">{view.label}</h3>
          <span className="step-status">
            {view.status === "working" ? "Working" : view.status === "done" ? elapsed ?? "Done" : "Waiting"}
          </span>
        </div>
        <p className="step-role">{view.role}</p>
        {view.result && <p className="step-result">{view.result}</p>}
        {view.args && (
          <details className="step-detail">
            <summary>What the agent passed to its tool</summary>
            <pre>{JSON.stringify(view.args, null, 2)}</pre>
          </details>
        )}
        {view.handoff && (
          <details className="step-detail">
            <summary>Handoff note to {labelFor(view.handoff.to)}</summary>
            <p>{view.handoff.reason}</p>
          </details>
        )}
      </div>
    </li>
  );
}

export function Timeline({ agents }: { agents: AgentView[] }) {
  return (
    <section className="panel timeline" aria-labelledby="timeline-title">
      <p className="eyebrow">Pipeline</p>
      <h2 id="timeline-title" className="panel-title">Seven agents, in order</h2>
      <ol className="steps" aria-live="polite">
        {agents.map((a, i) => (
          <Step key={a.name} view={a} index={i} />
        ))}
      </ol>
    </section>
  );
}
