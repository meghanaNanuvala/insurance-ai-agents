import { useState, type FormEvent } from "react";
import { submitReview } from "../api";
import type { Decision, Review, RunRecord } from "../types";

const DECISIONS: Decision[] = ["APPROVED", "DENIED", "ESCALATED"];

export function ReviewPanel({ runId, aiDecision, review, onReviewed }: {
  runId: string;
  aiDecision: Decision;
  review?: Review;
  onReviewed: (run: RunRecord) => void;
}) {
  const [action, setAction] = useState<"approve" | "override">("approve");
  const alternatives = DECISIONS.filter((d) => d !== aiDecision);
  const [finalDecision, setFinalDecision] = useState<Decision>(alternatives[0]);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  if (review) {
    return (
      <section className="panel review" aria-labelledby="review-title">
        <p className="eyebrow">Human review</p>
        <h2 id="review-title" className="panel-title">
          {review.action === "approve" ? `Approved the ${review.final_decision.toLowerCase()} decision` : `Overrode to ${review.final_decision}`}
        </h2>
        <p className="review-reason">“{review.reason}”</p>
        <p className="muted mono">{new Date(review.created_at).toLocaleString()}</p>
      </section>
    );
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSaving(true);
    try {
      onReviewed(await submitReview(runId, action, reason, action === "override" ? finalDecision : undefined));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't save the review.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="panel review" aria-labelledby="review-title">
      <p className="eyebrow">Human review</p>
      <h2 id="review-title" className="panel-title">Your call on the {aiDecision.toLowerCase()} decision</h2>
      <form onSubmit={save} className="review-form">
        <fieldset className="choice">
          <legend className="sr-only">Review action</legend>
          <label className={action === "approve" ? "is-on" : ""}>
            <input type="radio" name="action" value="approve" checked={action === "approve"} onChange={() => setAction("approve")} />
            Approve
          </label>
          <label className={action === "override" ? "is-on" : ""}>
            <input type="radio" name="action" value="override" checked={action === "override"} onChange={() => setAction("override")} />
            Override
          </label>
        </fieldset>

        {action === "override" && (
          <label className="field">
            <span>Change decision to</span>
            <select value={finalDecision} onChange={(e) => setFinalDecision(e.target.value as Decision)}>
              {alternatives.map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          </label>
        )}

        <label className="field">
          <span>Reason (kept in the audit trail)</span>
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={3}
            required
            minLength={3}
            placeholder={action === "approve" ? "e.g. Estimate matches the photos; injury referred separately." : "e.g. Prior claims were all paid without issue; approve with appraisal."}
          />
        </label>

        {error && <p className="form-error" role="alert">{error}</p>}
        <button type="submit" className="btn btn--primary" disabled={saving || reason.trim().length < 3}>
          {saving ? "Saving…" : action === "approve" ? "Approve decision" : "Save override"}
        </button>
      </form>
    </section>
  );
}
