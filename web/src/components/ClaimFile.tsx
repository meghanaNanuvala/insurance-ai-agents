import type { Scenario } from "../types";

const money = (n: number) => `$${n.toLocaleString()}`;

function docText(d: Scenario["documents"][number]): string {
  if (d.description) return d.description;
  if (d.summary) return d.summary;
  if (d.fields) return Object.values(d.fields).join(" · ");
  return "";
}

const DOC_LABEL: Record<string, string> = {
  claim_form: "Claim form",
  photo: "Damage photo",
  police_report: "Police report",
};

export function ClaimFile({ scenario }: { scenario: Scenario }) {
  const { claim, policy } = scenario;
  return (
    <section className="panel claim-file" aria-labelledby="claim-file-title">
      <p className="eyebrow">Claim submitted</p>
      <h2 id="claim-file-title" className="claimant">{claim.name}</h2>
      <p className="description">{claim.description}</p>

      <dl className="facts">
        <div><dt>Policy</dt><dd className="mono">{claim.policy_number}</dd></div>
        <div><dt>Date of loss</dt><dd className="mono">{claim.date_of_loss}</dd></div>
        <div><dt>Reported</dt><dd className="mono">{scenario.fnol_date}</dd></div>
        <div><dt>Policy period</dt><dd className="mono">{policy.inception_date} – {policy.expiration_date}</dd></div>
        <div><dt>Coverage</dt><dd>{policy.coverage_sections}</dd></div>
        <div><dt>Limit / deductible</dt><dd className="mono">{money(policy.coverage_limit)} / {money(policy.deductible)}</dd></div>
        <div><dt>Prior claims</dt><dd className="mono">{scenario.claims_history.length}</dd></div>
      </dl>

      <h3 className="subhead">Documents</h3>
      <ol className="docs">
        {scenario.documents.map((d, i) => (
          <li key={i}>
            <span className="doc-label">Document {i + 1} · {DOC_LABEL[d.type] ?? d.type}</span>
            <span className="doc-text">{docText(d)}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
