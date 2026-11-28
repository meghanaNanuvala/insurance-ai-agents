"""
tools.py
========
Tool functions for the claims processing pipeline agents.

Each agent has a dedicated tool that reads from and writes to the
shared Context object (shared-state communication pattern).
"""

import json
import re

from llama_index.core.workflow import Context

from ..common import generate_claim_id, log_audit, days_between
from ..models import ClaimType


def classify_claim_type(description: str) -> ClaimType:
    """Classify claim type from description (simplified)."""
    desc = description.lower()
    if any(w in desc for w in ["vehicle", "car", "truck", "collision",
                                "accident", "bumper", "fender"]):
        return ClaimType.AUTO
    elif any(w in desc for w in ["house", "roof", "flood", "fire",
                                  "property", "building"]):
        return ClaimType.PROPERTY
    elif any(w in desc for w in ["hospital", "medical", "surgery",
                                  "doctor", "injury"]):
        return ClaimType.HEALTH
    return ClaimType.LIABILITY


async def process_fnol(ctx: Context, claim_data: dict) -> str:
    """Process First Notice of Loss and create claim record.

    Used by: FNOLAgent (root agent).
    Writes: claim record to shared state.
    """
    claim_id = generate_claim_id()
    claim_type = classify_claim_type(claim_data.get("description", ""))

    claim = {
        "claim_id": claim_id,
        "policyholder_name": claim_data.get("name", ""),
        "policy_number": claim_data.get("policy_number", ""),
        "claim_type": claim_type.value,
        "date_of_loss": claim_data.get("date_of_loss", ""),
        "description": claim_data.get("description", ""),
        "status": "received",
        "parsed_documents": [],
        "audit_log": [],
    }

    state = await ctx.store.get("state")
    state["claim"] = claim
    log_audit(state, "FNOLAgent", "Claim created",
              f"ID: {claim_id}, Type: {claim_type.value}")
    await ctx.store.set("state", state)
    return f"FNOL processed. Claim {claim_id}. Type: {claim_type.value}."


async def parse_documents(ctx: Context) -> str:
    """Parse submitted documents and extract structured data.

    Used by: DocumentParser.
    Reads: submitted_documents from state.
    Writes: parsed_documents, damage_description to claim.
    """
    state = await ctx.store.get("state")
    claim = state["claim"]
    documents = state.get("submitted_documents", [])

    parsed = []
    damage_desc_parts = []

    for doc in documents:
        doc_type = doc.get("type", "unknown")
        if doc_type == "photo":
            # In production: call vision model
            desc = doc.get("description",
                           "Vehicle damage visible in photo.")
            parsed.append({
                "type": "damage_photo",
                "damage_description": desc,
            })
            damage_desc_parts.append(desc)
        elif doc_type == "claim_form":
            parsed.append({
                "type": "claim_form",
                "fields": doc.get("fields", {}),
            })
        elif doc_type == "police_report":
            parsed.append({
                "type": "police_report",
                "summary": doc.get("summary", ""),
            })

    claim["parsed_documents"] = parsed
    claim["damage_description"] = " ".join(damage_desc_parts)
    claim["status"] = "parsing"
    log_audit(state, "DocumentParser",
              f"Parsed {len(parsed)} documents",
              f"Types: {[d['type'] for d in parsed]}")
    await ctx.store.set("state", state)
    return f"Parsed {len(parsed)} documents."


def coverage_evidence(claim: dict, policy: dict) -> tuple[list[str], bool]:
    """Return supported denial codes and whether basic evidence is complete.

    Exclusion matching is a simplified rule, not a legal coverage assessment.
    """
    from datetime import date

    try:
        loss = date.fromisoformat(claim["date_of_loss"])
        start = date.fromisoformat(policy["inception_date"])
        end = date.fromisoformat(policy["expiration_date"])
    except (KeyError, TypeError, ValueError):
        return [], False
    if start > end:
        return [], False
    codes = []
    if not start <= loss <= end:
        codes.append("OUTSIDE_POLICY_PERIOD")
    exclusions = policy.get("exclusions")
    if not isinstance(exclusions, list) or not all(isinstance(x, str) and x.strip() for x in exclusions):
        return codes, False
    description = claim.get("description", "")
    if not isinstance(description, str) or not description.strip():
        return codes, False
    if any(x.lower() in description.lower() for x in exclusions):
        codes.append("POLICY_EXCLUSION")
    return codes, True


async def verify_coverage(ctx: Context) -> str:
    """Check policy coverage for this claim.

    Used by: CoverageAgent.
    Reads: claim, policy from state.
    Writes: coverage fields to claim.
    """
    state = await ctx.store.get("state")
    claim = state["claim"]
    policy = state.get("policy", {})

    # Check basic coverage
    reason_codes, evidence_complete = coverage_evidence(claim, policy)
    is_covered = evidence_complete and not reason_codes
    exclusions = []
    reasoning_parts = []
    if not evidence_complete:
        reasoning_parts.append("Coverage evidence is incomplete or invalid; human review required.")

    # Check policy period
    dol = claim.get("date_of_loss", "")
    inception = policy.get("inception_date", "")
    expiration = policy.get("expiration_date", "")

    if "OUTSIDE_POLICY_PERIOD" in reason_codes:
        reasoning_parts.append(
            f"Date of loss {dol} outside policy period "
            f"({inception} to {expiration})."
        )

    # Check exclusions
    policy_exclusions = policy.get("exclusions", [])
    description = claim.get("description", "")
    for exclusion in (policy_exclusions if isinstance(policy_exclusions, list) else []):
        if not isinstance(exclusion, str) or not exclusion.strip():
            continue
        if isinstance(description, str) and exclusion.lower() in description.lower():
            exclusions.append(exclusion)

    if exclusions:
        reasoning_parts.append(
            f"Exclusions found: {exclusions}"
        )

    if is_covered and not exclusions:
        reasoning_parts.append(
            f"Event covered under {policy.get('coverage_sections', 'comprehensive coverage')}. "
            f"Limit: ${policy.get('coverage_limit', 0):,.0f}. "
            f"Deductible: ${policy.get('deductible', 0):,.0f}."
        )

    claim["coverage_verified"] = is_covered and not exclusions
    claim["applicable_limit"] = policy.get("coverage_limit", 0)
    claim["deductible"] = policy.get("deductible", 0)
    claim["exclusions_found"] = exclusions
    claim["coverage_reasoning"] = " ".join(reasoning_parts)
    claim["coverage_reason_codes"] = reason_codes
    claim["coverage_evidence_complete"] = evidence_complete
    claim["status"] = "coverage_check"

    log_audit(state, "CoverageAgent",
              f"Coverage: {'verified' if claim['coverage_verified'] else 'denied'}",
              claim["coverage_reasoning"])
    await ctx.store.set("state", state)
    return f"Coverage {'verified' if claim['coverage_verified'] else 'not verified'}."


async def screen_for_fraud(ctx: Context) -> str:
    """Screen claim against fraud indicators.

    Used by: FraudScreener.
    Reads: claim, policy, claims_history from state.
    Writes: fraud_score, red_flags, fraud_recommendation to claim.
    """
    state = await ctx.store.get("state")
    claim = state["claim"]
    policy = state.get("policy", {})

    red_flags = []
    score = 0

    # Red flag 1: Claim within 30 days of policy inception
    dol = claim.get("date_of_loss", "")
    inception = policy.get("inception_date", "")
    if dol and inception:
        days = days_between(inception, dol)
        if days < 0:
            red_flags.append(
                f"Date of loss predates policy inception by {-days} days"
            )
            score += 25
        elif days < 30:
            red_flags.append(
                f"Claim filed {days} days after policy inception"
            )
            score += 25

    # Red flag 2: Multiple prior claims
    prior_claims = state.get("claims_history", [])
    if len(prior_claims) >= 3:
        red_flags.append(
            f"{len(prior_claims)} prior claims in 12 months"
        )
        score += 20

    # Red flag 3: Late reporting
    # (Amount-vs-limit checks belong AFTER assessment; screening
    # runs before the payout exists, so it is not checked here.)
    if dol:
        report_delay = days_between(
            dol, state.get("fnol_date", dol)
        )
        if report_delay < 0:
            red_flags.append(
                f"Claim reported {-report_delay} days before the "
                "recorded date of loss"
            )
            score += 15
        elif report_delay > 30:
            red_flags.append(
                f"Claim reported {report_delay} days after loss"
            )
            score += 15

    score = min(score, 100)
    recommendation = "investigate" if score > 40 else "proceed"

    claim["fraud_score"] = score
    claim["red_flags"] = red_flags
    claim["fraud_recommendation"] = recommendation
    claim["status"] = "fraud_screening"

    log_audit(state, "FraudScreener",
              f"Score: {score}/100. Recommendation: {recommendation}",
              f"Red flags: {red_flags}")
    await ctx.store.set("state", state)
    return f"Fraud screening complete. Score: {score}/100."


LABOR_RATE = 150  # $/hour, body-shop labor rate

# Simplified repair catalog. In production: a repair-estimating API or a shop estimate.
REPAIR_CATALOG = {
    "bumper":     {"item": "Front bumper cover: replace",  "parts": 1850, "labor_hours": 9.0, "refinish": 300},
    "headlight":  {"item": "Headlight assembly: replace",  "parts": 650,  "labor_hours": 1.0, "refinish": 0},
    "tail light": {"item": "Tail light assembly: replace", "parts": 450,  "labor_hours": 1.0, "refinish": 0},
    "airbag":     {"item": "Airbag module + SRS reset",    "parts": 3800, "labor_hours": 8.0, "refinish": 0},
}
INJURY_TERMS = ("pain", "injury", "injured", "whiplash", "hospital")
NEGATION = re.compile(r"\b(no|not|never|without|did not|didn't)\b", re.IGNORECASE)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def find_damage_evidence(parsed_docs: list[dict], keyword: str) -> list[dict]:
    """Sentences in damage photos that mention `keyword`, skipping negated ones.

    Only damage evidence counts: "Airbags did not deploy" in the claim
    description must not add an airbag line item.
    """
    refs = []
    for i, doc in enumerate(parsed_docs, start=1):
        if doc.get("type") != "damage_photo":
            continue
        for sentence in _sentences(doc.get("damage_description", "")):
            if keyword in sentence.lower() and not NEGATION.search(sentence):
                refs.append({"document": f"document {i} (damage photo)", "excerpt": sentence})
    return refs


def find_unassessed_mentions(claim: dict, parsed_docs: list[dict]) -> list[dict]:
    """Injury mentions this collision assessment does NOT price; flagged for separate review."""
    sources = [("claim description", claim.get("description", ""))]
    sources += [(f"document {i} ({d['type'].replace('_', ' ')})", d.get("summary", ""))
                for i, d in enumerate(parsed_docs, 1)]
    found = []
    for source, text in sources:
        for sentence in _sentences(text):
            if any(t in sentence.lower() for t in INJURY_TERMS) and not NEGATION.search(sentence):
                found.append({"source": source, "excerpt": sentence,
                              "note": "Bodily injury is not priced under collision coverage; "
                                      "refer for separate review."})
    return found


async def assess_damage(ctx: Context) -> str:
    """Build an itemized, evidence-linked repair estimate and net payout.

    Used by: AssessmentAgent.
    Reads: parsed_documents, deductible, applicable_limit from claim.
    Writes: assessment (line items + evidence), estimated_payout to claim.
    """
    state = await ctx.store.get("state")
    claim = state["claim"]
    docs = claim.get("parsed_documents", [])
    deductible = claim.get("deductible") or 0
    limit = claim.get("applicable_limit") or 0

    line_items = []
    for keyword, spec in REPAIR_CATALOG.items():
        evidence = find_damage_evidence(docs, keyword)
        if not evidence:
            continue
        labor = spec["labor_hours"] * LABOR_RATE
        line_items.append({
            "item": spec["item"],
            "parts": spec["parts"],
            "labor_hours": spec["labor_hours"],
            "labor": labor,
            "refinish": spec["refinish"],
            "subtotal": spec["parts"] + labor + spec["refinish"],
            "evidence": evidence,
        })

    gross = sum(li["subtotal"] for li in line_items)
    payout = min(max(0, gross - deductible), limit)

    assessment = {
        "line_items": line_items,
        "gross_estimate": gross,
        "deductible": deductible,
        "coverage_limit": limit,
        "net_payout": payout,
        "calculation": f"min(max(0, ${gross:,.0f} - ${deductible:,.0f}), ${limit:,.0f}) = ${payout:,.0f}",
        "not_assessed": find_unassessed_mentions(claim, docs),
        "requires_human_appraisal": not line_items,  # nothing priceable found
    }

    claim["assessment"] = assessment
    claim["estimated_payout"] = payout
    claim["status"] = "assessment"
    log_audit(state, "AssessmentAgent", f"Estimated payout: ${payout:,.0f}",
              assessment["calculation"])
    await ctx.store.set("state", state)
    # Return the full breakdown so the agent (and the agents after it) can see it.
    return json.dumps(assessment, indent=2)


async def make_decision(ctx: Context) -> str:
    """Make final claim decision with reasoning.

    Used by: DecisionAgent.
    Reads: coverage, fraud, assessment data from claim.
    Writes: decision, decision_reasoning to claim.
    """
    state = await ctx.store.get("state")
    claim = state["claim"]

    # Decision logic
    evidence_codes, evidence_complete = coverage_evidence(claim, state.get("policy", {}))
    reason_codes = []
    if not claim.get("coverage_verified", False):
        if evidence_complete and evidence_codes:
            decision = "DENIED"
            reason_codes = evidence_codes
            reasoning = (
                f"Claim denied on recorded coverage evidence: {evidence_codes}. "
                f"{claim.get('coverage_reasoning', '')}"
            )
        else:
            decision = "ESCALATED"
            reason_codes = ["INSUFFICIENT_COVERAGE_EVIDENCE"]
            reasoning = "Coverage could not be established from the supplied evidence; refer for human review."
    elif claim.get("fraud_recommendation") == "investigate":
        decision = "ESCALATED"
        reason_codes = ["FRAUD_REVIEW_REQUIRED"]
        reasoning = (
            f"Claim escalated for fraud investigation. "
            f"Fraud score: {claim.get('fraud_score', 0)}/100. "
            f"Red flags: {claim.get('red_flags', [])}."
        )
    elif claim.get("assessment", {}).get("requires_human_appraisal"):
        decision = "ESCALATED"
        reason_codes = ["APPRAISAL_REQUIRED"]
        reasoning = "No priceable damage found in the submitted evidence; refer to a human appraiser."
    else:
        decision = "APPROVED"
        reason_codes = ["COVERAGE_VERIFIED"]
        reasoning = (
            f"Claim approved. Coverage verified under "
            f"{claim.get('coverage_reasoning', 'policy')}. "
            f"Fraud score: {claim.get('fraud_score', 0)}/100 (low risk). "
            f"Estimated payout: ${claim.get('estimated_payout', 0):,.0f} "
            f"({claim.get('assessment', {}).get('calculation', 'no breakdown')})."
        )
        not_assessed = claim.get("assessment", {}).get("not_assessed", [])
        if not_assessed:
            reasoning += (" Not covered by this payment, referred separately: "
                          + "; ".join(n["excerpt"] for n in not_assessed))

    claim["decision"] = decision
    claim["decision_reasoning"] = reasoning
    claim["decision_reason_codes"] = reason_codes
    claim["status"] = decision.lower()

    log_audit(state, "DecisionAgent",
              f"Decision: {decision}", reasoning)
    await ctx.store.set("state", state)
    return f"Decision: {decision}."


def reconcile_payout(claim: dict) -> list[str]:
    """Every line item must have evidence and the arithmetic must add up to the payout."""
    a = claim.get("assessment")
    if not a:
        return ["Approval has no itemized assessment."]
    issues = []
    for li in a["line_items"]:
        if not li["evidence"]:
            issues.append(f"Line item '{li['item']}' has no supporting evidence.")
        if abs(li["subtotal"] - (li["parts"] + li["labor"] + li["refinish"])) > 0.01:
            issues.append(f"Line item '{li['item']}' subtotal doesn't add up.")
    gross = sum(li["subtotal"] for li in a["line_items"])
    expected = min(max(0, gross - a["deductible"]), a["coverage_limit"])
    if abs(gross - a["gross_estimate"]) > 0.01:
        issues.append("Gross estimate doesn't match the sum of line items.")
    if abs(expected - a["net_payout"]) > 0.01 or a["net_payout"] != claim.get("estimated_payout"):
        issues.append("Net payout doesn't reconcile with line items, deductible and limit.")
    return issues


async def validate_compliance(ctx: Context) -> str:
    """Apply the built-in evidence checks; not a legal compliance certification.

    Used by: ComplianceAgent (guardrail — has veto power).
    Reads: decision, reasoning, assessment from claim.
    Writes: status update, compliance issues if found.
    """
    state = await ctx.store.get("state")
    claim = state["claim"]
    issues = []

    # Check 1: Denial reason validity
    if claim.get("decision") == "DENIED":
        evidence_codes, complete = coverage_evidence(claim, state.get("policy", {}))
        codes = claim.get("decision_reason_codes", [])
        if (not complete or not evidence_codes or not isinstance(codes, list)
                or not all(isinstance(code, str) for code in codes)
                or set(codes) != set(evidence_codes)):
            issues.append("Denial requires reason codes supported by the policy and loss evidence.")
        if claim.get("coverage_verified") is not False:
            issues.append("Denial contradicts the recorded coverage result.")

    if claim.get("decision") not in {"APPROVED", "DENIED", "ESCALATED"}:
        issues.append("Unrecognized decision value.")
    if claim.get("decision") == "APPROVED":
        codes, complete = coverage_evidence(claim, state.get("policy", {}))
        if not complete or codes or claim.get("coverage_verified") is not True:
            issues.append("Approval requires complete, consistent coverage evidence.")
        if claim.get("fraud_recommendation") == "investigate":
            issues.append("Approval cannot bypass a fraud referral.")
        issues.extend(reconcile_payout(claim))

    # Check 2: Reasoning completeness
    if len(claim.get("decision_reasoning", "")) < 50:
        issues.append(
            "Decision reasoning is missing or too short for the documentation check."
        )

    # Check 3: All pipeline stages completed
    required_fields = [
        "coverage_verified", "fraud_score", "estimated_payout",
    ]
    for field in required_fields:
        if claim.get(field) is None:
            issues.append(f"Missing required field: {field}")

    if issues:
        claim["status"] = "compliance_review"
        claim["compliance_issues"] = issues
        log_audit(state, "ComplianceAgent",
                  "BLOCKED — compliance issues", str(issues))
        await ctx.store.set("state", state)
        return f"BLOCKED: {issues}"
    else:
        claim["compliance_issues"] = []
        log_audit(state, "ComplianceAgent",
                  "PASSED — evidence checks")
        await ctx.store.set("state", state)
        return "Decision validated against the built-in evidence checks."
