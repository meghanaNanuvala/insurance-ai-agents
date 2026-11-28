"""Underwriting: parallel checks, discrepancies, pricing and the accept/refer decision."""

import asyncio

import pytest

from src.underwriting import external_apis, rules
from src.underwriting.models import ApplicantProfile


@pytest.fixture(autouse=True)
def no_simulated_latency(monkeypatch):
    """The simulated APIs sleep to mimic latency; skip that in tests."""
    async def instant(_seconds):
        return None
    monkeypatch.setattr(external_apis.asyncio, "sleep", instant)


def applicant(**overrides) -> ApplicantProfile:
    data = dict(
        full_name="James Rodriguez", date_of_birth="1988-03-14",
        address="42 Oak Street, Westchester, NY 10601",
        license_number="DL-NY-8834521", license_state="NY",
        coverage_lines=["home", "auto"],
        self_reported_accidents_3yr=0, self_reported_violations_3yr=0,
        year_built=2005, credit_check_consent=True,
        prior_carrier="Northfield Mutual", missing_fields=[],
    )
    data.update(overrides)
    return ApplicantProfile(**data)


def evaluate(profile: ApplicantProfile):
    enrichment = asyncio.run(rules.enrich(profile))
    discrepancies = rules.find_discrepancies(profile, enrichment)
    return (enrichment, discrepancies, rules.price_policy(profile, enrichment),
            rules.decide(profile, enrichment, discrepancies))


def test_sample_applicant_runs_all_three_checks():
    enrichment, *_ = evaluate(applicant())
    assert set(enrichment) == {"credit", "mvr", "property"}
    assert all(r["status"] == "hit" for r in enrichment.values())


def test_undisclosed_accident_is_flagged_and_referred():
    _, discrepancies, _, decision = evaluate(applicant())
    assert discrepancies == [{
        "field": "accidents_3yr", "applicant_said": 0, "record_shows": 1,
        "source": "bmv_mvr_NY (simulated)",
    }]
    assert decision["decision"] == "refer_to_underwriter"


def test_premium_is_traceable_to_each_factor():
    _, _, pricing, _ = evaluate(applicant())
    lines = {l["coverage"]: l for l in pricing["lines"]}
    assert lines["auto"]["premium"] == 1179.90
    assert lines["home"]["premium"] == 1453.50
    assert pricing["total_annual_premium"] == 2633.40
    for line in pricing["lines"]:
        assert all(f["source"] for f in line["factors"])


def test_consistent_applicant_is_accepted():
    _, discrepancies, _, decision = evaluate(applicant(self_reported_accidents_3yr=1))
    assert discrepancies == []
    assert decision == {"decision": "accept", "reasons": []}


def test_no_consent_means_no_credit_check_and_a_neutral_factor():
    enrichment, _, pricing, _ = evaluate(applicant(credit_check_consent=False))
    assert "credit" not in enrichment
    credit_factors = [f for l in pricing["lines"] for f in l["factors"]
                      if f["factor"] == "credit-based insurance score"]
    assert credit_factors and all(f["multiplier"] == 1.0 for f in credit_factors)


def test_provider_outage_is_recorded_and_referred(monkeypatch):
    async def outage(*_args, **_kwargs):
        raise TimeoutError("BMV service unavailable")
    monkeypatch.setattr(rules.bmv_api, "get_motor_vehicle_record", outage)
    enrichment, _, _, decision = evaluate(applicant(self_reported_accidents_3yr=1))
    assert enrichment["mvr"]["status"] == "error"
    assert decision["decision"] == "refer_to_underwriter"
    assert any("mvr check returned 'error'" in r for r in decision["reasons"])


def test_unknown_license_is_referred():
    _, _, _, decision = evaluate(applicant(license_number="DL-NY-0000000"))
    assert decision["decision"] == "refer_to_underwriter"
    assert any("no_hit" in r for r in decision["reasons"])


def test_missing_application_fields_are_referred():
    _, _, _, decision = evaluate(applicant(self_reported_accidents_3yr=1, missing_fields=["date_of_birth"]))
    assert decision["decision"] == "refer_to_underwriter"
    assert "Missing from application: date_of_birth" in decision["reasons"]
