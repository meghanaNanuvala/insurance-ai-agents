import { labelFor } from "../agents";
import type { AuditEntry, Review } from "../types";

interface Row {
  time: string;
  who: string;
  action: string;
  detail?: string;
  human?: boolean;
}

const clock = (iso: string) =>
  new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });

export function AuditTrail({ entries, reviews }: { entries: AuditEntry[]; reviews: Review[] }) {
  const rows: Row[] = [
    ...entries.map((e) => ({ time: e.timestamp, who: labelFor(e.agent), action: e.action, detail: e.detail })),
    ...reviews.map((r) => ({
      time: r.created_at,
      who: "Human reviewer",
      action: r.action === "approve" ? `Approved ${r.final_decision}` : `Overrode ${r.ai_decision} to ${r.final_decision}`,
      detail: r.reason,
      human: true,
    })),
  ];
  return (
    <section className="panel audit" aria-labelledby="audit-title">
      <p className="eyebrow">Audit trail</p>
      <h2 id="audit-title" className="panel-title">Written by the tools, not the model</h2>
      <ol className="audit-list">
        {rows.map((r, i) => (
          <li key={i} className={r.human ? "audit-human" : ""}>
            <span className="audit-time mono">{clock(r.time)}</span>
            <span className="audit-who">{r.who}</span>
            <span className="audit-action">{r.action}</span>
            {r.detail && <span className="audit-detail">{r.detail}</span>}
          </li>
        ))}
      </ol>
    </section>
  );
}
