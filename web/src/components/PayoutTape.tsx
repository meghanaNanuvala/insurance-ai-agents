import type { Assessment, Decision } from "../types";

const amt = (n: number) => n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function Row({ label, value, strong, delay }: { label: string; value?: string; strong?: boolean; delay: number }) {
  return (
    <div className={`tape-row${strong ? " tape-row--strong" : ""}`} style={{ animationDelay: `${delay}ms` }}>
      <span>{label}</span>
      {value !== undefined && <span>{value}</span>}
    </div>
  );
}

/**
 * The payout printed like an adding-machine tape: every line item with the
 * document sentence that justifies it, then the deductible and limit math.
 */
export function PayoutTape({ assessment, decision, claimId }: {
  assessment: Assessment;
  decision?: Decision;
  claimId: string;
}) {
  let i = 0;
  const next = () => (i++) * 70;
  const held = decision && decision !== "APPROVED";
  const limitHit = assessment.gross_estimate - assessment.deductible > assessment.coverage_limit;

  return (
    <figure className="tape" aria-label="Payout calculation">
      <div className="tape-paper">
        <Row label={claimId} delay={next()} />
        <div className="tape-rule" />
        {assessment.line_items.length === 0 && <Row label="No priceable damage found" delay={next()} />}
        {assessment.line_items.map((li) => (
          <div className="tape-item" key={li.item}>
            <Row label={li.item} delay={next()} strong />
            <Row label="  parts" value={amt(li.parts)} delay={next()} />
            <Row label={`  labor ${li.labor_hours}h`} value={amt(li.labor)} delay={next()} />
            {li.refinish > 0 && <Row label="  refinish" value={amt(li.refinish)} delay={next()} />}
            <Row label="" value={amt(li.subtotal)} delay={next()} />
            {li.evidence.map((ev, k) => (
              <p className="tape-evidence" key={k} style={{ animationDelay: `${next()}ms` }}>
                <span className="tape-evidence-src">{ev.document}</span> “{ev.excerpt}”
              </p>
            ))}
          </div>
        ))}
        <div className="tape-rule tape-rule--double" />
        <Row label="Gross estimate" value={amt(assessment.gross_estimate)} delay={next()} />
        <Row label="Deductible" value={`-${amt(assessment.deductible)}`} delay={next()} />
        <Row label={`Limit ${amt(assessment.coverage_limit)}`} value={limitHit ? "applied" : "not reached"} delay={next()} />
        <Row label="Net payout" value={amt(assessment.net_payout)} strong delay={next()} />
        {held && <p className="tape-held" style={{ animationDelay: `${next()}ms` }}>Payment held: claim {decision?.toLowerCase()}</p>}
      </div>
      <figcaption className="tape-caption mono">{assessment.calculation}</figcaption>
    </figure>
  );
}
