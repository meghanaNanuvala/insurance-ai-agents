"""
rules.py
========
Deterministic steps of the underwriting workflow: which external checks
to run (in parallel), application-vs-record discrepancies, traceable
pricing, and the accept / refer decision.

Pricing and decisions stay rule-based so they are auditable and
reproducible; the LLM steps only read documents and explain results.
"""

import asyncio

from .external_apis import BMVClient, CreditBureauClient, PropertyDataClient
from .models import ApplicantProfile

credit_api, bmv_api, property_api = CreditBureauClient(), BMVClient(), PropertyDataClient()


async def enrich(profile: ApplicantProfile) -> dict:
    """Run only the checks this application needs, in parallel.

    return_exceptions=True: one failing provider is recorded as an error
    (and leads to a referral) instead of sinking the whole run.
    """
    checks = {}
    if profile.credit_check_consent:
        checks["credit"] = credit_api.get_insurance_score(profile.full_name, profile.date_of_birth)
    if "auto" in profile.coverage_lines and profile.license_number:
        checks["mvr"] = bmv_api.get_motor_vehicle_record(profile.license_number, profile.license_state)
    if "home" in profile.coverage_lines and profile.address:
        checks["property"] = property_api.get_property_report(profile.address)

    results = await asyncio.gather(*checks.values(), return_exceptions=True)
    return {name: ({"status": "error", "error": str(r)} if isinstance(r, Exception) else r)
            for name, r in zip(checks, results)}


def find_discrepancies(profile: ApplicantProfile, enrichment: dict) -> list[dict]:
    """Where what the applicant said differs from third-party records."""
    out = []
    mvr = enrichment.get("mvr", {})
    if mvr.get("status") == "hit":
        for field, reported in (("accidents_3yr", profile.self_reported_accidents_3yr),
                                ("violations_3yr", profile.self_reported_violations_3yr)):
            if reported is not None and reported != mvr[field]:
                out.append({"field": field, "applicant_said": reported,
                            "record_shows": mvr[field], "source": mvr["source"]})
        if mvr["license_status"] != "valid":
            out.append({"field": "license_status", "applicant_said": "valid (implied)",
                        "record_shows": mvr["license_status"], "source": mvr["source"]})
    prop = enrichment.get("property", {})
    if prop.get("status") == "hit" and profile.year_built and profile.year_built != prop["year_built"]:
        out.append({"field": "year_built", "applicant_said": profile.year_built,
                    "record_shows": prop["year_built"], "source": prop["source"]})
    return out


CREDIT_FACTORS = {"excellent": 0.90, "good": 0.95, "fair": 1.05, "poor": 1.20}
AUTO_BASE = 1200.0
HOME_RATE = 0.004  # of estimated property value


def _line(name: str, base: float, base_note: str, factors: list[dict]) -> dict:
    premium = base
    for f in factors:
        premium *= f["multiplier"]
    return {"coverage": name, "base": round(base, 2), "base_note": base_note,
            "factors": factors, "premium": round(premium, 2)}


def price_policy(profile: ApplicantProfile, enrichment: dict) -> dict:
    """Premium per coverage line with every factor and its source listed."""
    credit = enrichment.get("credit", {})
    credit_factor = (CREDIT_FACTORS.get(credit.get("band"), 1.0)
                     if credit.get("status") == "hit" else 1.0)
    shared = [{"factor": "credit-based insurance score",
               "value": credit.get("band", "not used"), "multiplier": credit_factor,
               "source": credit.get("source", "no consent / no record: neutral factor")}]
    if {"auto", "home"} <= set(profile.coverage_lines):
        shared.append({"factor": "home + auto bundle", "value": True, "multiplier": 0.90,
                       "source": "application"})

    lines = []
    mvr = enrichment.get("mvr", {})
    if "auto" in profile.coverage_lines and mvr.get("status") == "hit":
        factors = [
            {"factor": "at-fault accidents (3yr)", "value": mvr["accidents_3yr"],
             "multiplier": 1 + 0.15 * mvr["accidents_3yr"], "source": mvr["source"]},
            {"factor": "moving violations (3yr)", "value": mvr["violations_3yr"],
             "multiplier": 1 + 0.10 * mvr["violations_3yr"], "source": mvr["source"]},
            *shared,
        ]
        lines.append(_line("auto", AUTO_BASE, "flat auto base rate", factors))

    prop = enrichment.get("property", {})
    if "home" in profile.coverage_lines and prop.get("status") == "hit":
        factors = [
            {"factor": "flood zone", "value": prop["flood_zone"],
             "multiplier": 1.35 if prop["flood_zone"].startswith(("A", "V")) else 1.0,
             "source": prop["source"]},
            {"factor": "roof age (years)", "value": prop["roof_age_years"],
             "multiplier": 1.15 if prop["roof_age_years"] > 20 else 1.0, "source": prop["source"]},
            *shared,
        ]
        base = prop["estimated_value"] * HOME_RATE
        lines.append(_line("home", base, f"{HOME_RATE:.1%} of ${prop['estimated_value']:,}", factors))

    return {"lines": lines, "total_annual_premium": round(sum(l["premium"] for l in lines), 2)}


def decide(profile: ApplicantProfile, enrichment: dict, discrepancies: list[dict]) -> dict:
    """Accept only when data is complete and consistent; otherwise refer. Never auto-decline."""
    reasons = []
    if profile.missing_fields:
        reasons.append(f"Missing from application: {', '.join(profile.missing_fields)}")
    required = (["mvr"] if "auto" in profile.coverage_lines else []) + \
               (["property"] if "home" in profile.coverage_lines else [])
    for name in required:
        result = enrichment.get(name)
        if result is None:
            reasons.append(f"Required {name} check could not run (missing input).")
        elif result.get("status") != "hit":
            reasons.append(f"{name} check returned '{result.get('status')}' {result.get('error', '')}".strip())
    if discrepancies:
        reasons.append(f"{len(discrepancies)} discrepancy(ies) between application and third-party records.")
    return {"decision": "refer_to_underwriter" if reasons else "accept", "reasons": reasons}
