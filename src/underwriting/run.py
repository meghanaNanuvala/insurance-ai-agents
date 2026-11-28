"""
run.py
======
Applicant onboarding and underwriting workflow.

Usage:
    python -m src.underwriting.run

1. Claude extracts an ApplicantProfile from unstructured documents.
2. Required external checks (credit, BMV/MVR, property) run in parallel.
3. Fixed rules find discrepancies, price each line, and decide accept / refer.
4. Claude writes the underwriter summary.
"""

import asyncio
import json
import time

from .agents import extract_applicant, write_underwriter_summary
from .rules import decide, enrich, find_discrepancies, price_policy

# Unstructured input: what an applicant actually sends.
SAMPLE_DOCUMENTS = [
    {"type": "application_email", "text": (
        "Hi, I'd like a quote to bundle home and auto insurance. I'm James Rodriguez, "
        "born March 14, 1988, living at 42 Oak Street, Westchester, NY 10601. "
        "My NY driver's license is DL-NY-8834521. I've had no accidents and no tickets "
        "in the last three years. The house was built in 2005. "
        "You have my permission to run a credit check."
    )},
    {"type": "prior_declarations_page", "text": (
        "Northfield Mutual (fictional) - Homeowners Declarations. Named insured: James Rodriguez. "
        "Policy period 2025-10-01 to 2026-10-01. Form HO-3. No claims during policy period."
    )},
]


async def run_underwriting() -> dict:
    print("1. Extracting applicant profile from documents (Claude)...")
    profile = await extract_applicant(SAMPLE_DOCUMENTS)
    print(json.dumps(profile.model_dump(), indent=2))

    print("\n2. Running external checks in parallel (credit, BMV/MVR, property)...")
    start = time.perf_counter()
    enrichment = await enrich(profile)
    print(f"   {len(enrichment)} checks in {time.perf_counter() - start:.1f}s")
    for name, r in enrichment.items():
        print(f"   {name}: {r['status']} ({r.get('source', '')})")

    discrepancies = find_discrepancies(profile, enrichment)
    pricing = price_policy(profile, enrichment)
    decision = decide(profile, enrichment, discrepancies)

    print(f"\n{'=' * 60}\n  DECISION: {decision['decision']}\n{'=' * 60}")
    for r in decision["reasons"]:
        print(f"  - {r}")
    for d in discrepancies:
        print(f"  DISCREPANCY {d['field']}: applicant said {d['applicant_said']}, "
              f"record shows {d['record_shows']} ({d['source']})")

    print(f"\n{'=' * 60}\n  PREMIUM BREAKDOWN\n{'=' * 60}")
    for line in pricing["lines"]:
        print(f"  {line['coverage']}: base ${line['base']:,.2f} ({line['base_note']})")
        for f in line["factors"]:
            print(f"      x {f['multiplier']:.2f}  {f['factor']} = {f['value']}  [{f['source']}]")
        print(f"      = ${line['premium']:,.2f}")
    print(f"\n  Total annual premium: ${pricing['total_annual_premium']:,.2f}")

    case = {"applicant": profile.model_dump(), "external_checks": enrichment,
            "discrepancies": discrepancies, "pricing": pricing, "decision": decision}
    print(f"\n{'=' * 60}\n  UNDERWRITER SUMMARY (Claude)\n{'=' * 60}\n")
    case["summary"] = await write_underwriter_summary(case)
    print(case["summary"])
    return case


if __name__ == "__main__":
    asyncio.run(run_underwriting())
