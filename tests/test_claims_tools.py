"""Claims pipeline: the deterministic logic behind each agent's tool."""

import asyncio

from src.claims_pipeline.tools import reconcile_payout, validate_compliance

from .conftest import FakeCtx, run_pipeline

AGENT_ORDER = ["FNOLAgent", "DocumentParser", "CoverageAgent", "FraudScreener",
               "AssessmentAgent", "DecisionAgent", "ComplianceAgent"]


# ------------------------------------------------------------ end to end

def test_standard_claim_is_approved_for_3800(standard):
    claim = run_pipeline(standard)
    assert claim["decision"] == "APPROVED"
    assert claim["estimated_payout"] == 3800
    assert claim["compliance_issues"] == []
    assert [e["agent"] for e in claim["audit_log"]] == AGENT_ORDER


def test_fraud_flag_claim_is_escalated(fraud):
    claim = run_pipeline(fraud)
    assert claim["fraud_score"] == 60
    assert claim["fraud_recommendation"] == "investigate"
    assert len(claim["red_flags"]) == 3
    assert claim["decision"] == "ESCALATED"
    assert claim["decision_reason_codes"] == ["FRAUD_REVIEW_REQUIRED"]
    assert claim["compliance_issues"] == []


# ------------------------------------------------------------ payout

def test_payout_is_itemized_with_evidence(standard):
    a = run_pipeline(standard)["assessment"]
    items = {li["item"]: li for li in a["line_items"]}
    assert set(items) == {"Front bumper cover: replace", "Headlight assembly: replace"}
    assert items["Front bumper cover: replace"]["subtotal"] == 3500
    assert items["Headlight assembly: replace"]["subtotal"] == 800
    assert a["gross_estimate"] == 4300
    assert a["calculation"] == "min(max(0, $4,300 - $500), $50,000) = $3,800"
    for li in a["line_items"]:
        assert li["evidence"], f"{li['item']} has no evidence"
        assert all(ev["document"].endswith("(damage photo)") for ev in li["evidence"])


def test_negated_damage_is_not_priced(standard):
    docs = standard["documents"] + [{"type": "photo", "description": "Airbags did not deploy."}]
    a = run_pipeline(standard, documents=docs)["assessment"]
    assert not any("Airbag" in li["item"] for li in a["line_items"])
    assert a["net_payout"] == 3800


def test_damage_shown_in_a_photo_is_priced(standard):
    docs = standard["documents"] + [{"type": "photo", "description": "Driver airbag deployed."}]
    a = run_pipeline(standard, documents=docs)["assessment"]
    assert any("Airbag" in li["item"] for li in a["line_items"])
    assert a["net_payout"] == 3800 + 5000


def test_injury_is_listed_as_not_assessed(standard):
    a = run_pipeline(standard)["assessment"]
    excerpts = [n["excerpt"] for n in a["not_assessed"]]
    assert "Experiencing back pain." in excerpts
    # "No injuries reported at scene." is negated, so it must not be flagged.
    assert not any("No injuries" in e for e in excerpts)


def test_coverage_limit_caps_the_payout(standard):
    claim = run_pipeline(standard, policy_overrides={"coverage_limit": 2000})
    assert claim["estimated_payout"] == 2000


def test_no_priceable_damage_goes_to_an_appraiser(standard):
    docs = [d for d in standard["documents"] if d["type"] != "photo"]
    claim = run_pipeline(standard, documents=docs)
    assert claim["assessment"]["requires_human_appraisal"] is True
    assert claim["decision"] == "ESCALATED"
    assert claim["decision_reason_codes"] == ["APPRAISAL_REQUIRED"]


# ------------------------------------------------------------ coverage and decision

def test_loss_outside_policy_period_is_denied(standard):
    claim = run_pipeline(standard, claim_overrides={"date_of_loss": "2027-01-01"})
    assert claim["coverage_verified"] is False
    assert claim["decision"] == "DENIED"
    assert claim["decision_reason_codes"] == ["OUTSIDE_POLICY_PERIOD"]
    assert claim["compliance_issues"] == []  # denial matches the evidence


def test_excluded_cause_is_denied(standard):
    desc = standard["claim"]["description"] + " Vehicle was racing at the time."
    claim = run_pipeline(standard, claim_overrides={"description": desc})
    assert claim["decision"] == "DENIED"
    assert claim["decision_reason_codes"] == ["POLICY_EXCLUSION"]


def test_missing_description_is_escalated_not_guessed(standard):
    """The known intake failure (agent drops a field) must fail safe."""
    claim = run_pipeline(standard, claim_overrides={"description": ""})
    assert claim["decision"] == "ESCALATED"
    assert claim["decision_reason_codes"] == ["INSUFFICIENT_COVERAGE_EVIDENCE"]


# ------------------------------------------------------------ compliance guardrail

def _revalidate(claim: dict, scenario: dict) -> str:
    ctx = FakeCtx({"claim": claim, "policy": scenario["policy"]})
    return asyncio.run(validate_compliance(ctx))


def test_compliance_blocks_a_payout_that_does_not_reconcile(standard):
    claim = run_pipeline(standard)
    claim["estimated_payout"] = 9999
    claim["assessment"]["net_payout"] = 9999
    result = _revalidate(claim, standard)
    assert result.startswith("BLOCKED")
    assert "doesn't reconcile" in result


def test_compliance_blocks_a_line_item_without_evidence(standard):
    claim = run_pipeline(standard)
    claim["assessment"]["line_items"][0]["evidence"] = []
    assert any("no supporting evidence" in i for i in reconcile_payout(claim))
    assert _revalidate(claim, standard).startswith("BLOCKED")


def test_compliance_blocks_an_approval_that_skips_a_fraud_referral(fraud):
    claim = run_pipeline(fraud)
    claim["decision"] = "APPROVED"
    claim["decision_reason_codes"] = ["COVERAGE_VERIFIED"]
    result = _revalidate(claim, fraud)
    assert result.startswith("BLOCKED")
    assert "fraud referral" in result
