import Markdown from "react-markdown";
import type { Claim, Review } from "../types";
import { PayoutTape } from "./PayoutTape";

const CODE_LABEL: Record<string, string> = {
  COVERAGE_VERIFIED: "Coverage verified",
  FRAUD_REVIEW_REQUIRED: "Fraud review required",
  APPRAISAL_REQUIRED: "Appraisal required",
  INSUFFICIENT_COVERAGE_EVIDENCE: "Coverage evidence incomplete",
  OUTSIDE_POLICY_PERIOD: "Outside policy period",
  POLICY_EXCLUSION: "Policy exclusion",
};

export function DecisionPanel({ claim, finalMessage, review }: {
  claim: Claim;
  finalMessage: string;
  review?: Review;
}) {
  const decision = claim.decision ?? "ESCALATED";
  const blocked = (claim.compliance_issues ?? []).length > 0;
  return (
    <section className="panel decision" aria-labelledby="decision-title">
      <p className="eyebrow">Pipeline decision</p>
      <div className="decision-head">
        <h2 id="decision-title" className={`verdict verdict--${decision.toLowerCase()}`}>{decision}</h2>
        {review && review.action === "override" && (
          <span className="verdict-override">Overridden to {review.final_decision}</span>
        )}
      </div>
      <ul className="codes">
        {(claim.decision_reason_codes ?? []).map((c) => (
          <li key={c}>{CODE_LABEL[c] ?? c}</li>
        ))}
        <li>Fraud score {claim.fraud_score ?? "–"}/100</li>
        <li>{blocked ? "Compliance blocked" : "Compliance passed"}</li>
      </ul>

      {(claim.red_flags ?? []).length > 0 && (
        <div className="flags">
          <h3 className="subhead">Red flags</h3>
          <ul>{claim.red_flags!.map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
      )}

      {claim.assessment && (
        <>
          <h3 className="subhead">How the payout was calculated</h3>
          <PayoutTape assessment={claim.assessment} decision={claim.decision} claimId={claim.claim_id} />
          {claim.assessment.not_assessed.length > 0 && (
            <div className="not-assessed">
              <h3 className="subhead">Not covered by this payment</h3>
              <ul>
                {claim.assessment.not_assessed.map((n, i) => (
                  <li key={i}>
                    “{n.excerpt}” <span className="muted">({n.source})</span>
                    <br />
                    {n.note}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}

      {finalMessage && (
        <details className="compliance-note">
          <summary>Compliance agent's note</summary>
          <div className="prose"><Markdown>{finalMessage}</Markdown></div>
        </details>
      )}
    </section>
  );
}
