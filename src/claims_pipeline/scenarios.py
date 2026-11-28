"""
scenarios.py
============
Sample claims for the CLI runner and the demo API.

Each scenario bundles everything the pipeline needs: the FNOL submission,
the policy, the submitted documents, prior claims history, and the date
the claim was reported. All people and policies here are fictional.
"""

STANDARD_COLLISION = {
    "id": "standard_collision",
    "title": "Rear-end collision",
    "summary": "Same-day report, no prior claims, damage matches photos and police report.",
    "expected": "APPROVED",
    "claim": {
        "name": "Sarah Chen",
        "policy_number": "POL-2024-AUTO-78432",
        "date_of_loss": "2026-04-08",
        "description": (
            "Rear-ended a stopped delivery truck on I-95 in "
            "heavy rain at approximately 2:47 AM. Front bumper "
            "cracked, headlight broken. Airbags did not deploy. "
            "Experiencing back pain."
        ),
    },
    "policy": {
        "policy_number": "POL-2024-AUTO-78432",
        "policyholder_name": "Sarah Chen",
        "inception_date": "2025-01-15",
        "expiration_date": "2026-07-15",
        "claim_type": "auto",
        "coverage_limit": 50000,
        "deductible": 500,
        "coverage_sections": "collision coverage",
        "exclusions": ["racing", "intentional damage"],
    },
    "documents": [
        {
            "type": "claim_form",
            "fields": {
                "claimant": "Sarah Chen",
                "date": "2026-04-08",
                "location": "I-95 Northbound, mile marker 42",
                "description": "Rear-end collision with delivery truck",
            },
        },
        {
            "type": "photo",
            "description": (
                "Front bumper cracked with visible impact marks. "
                "Right headlight assembly broken. Paint transfer "
                "from the delivery truck's rear step visible."
            ),
        },
        {
            "type": "photo",
            "description": (
                "Close-up of bumper damage showing crack extending "
                "approximately 18 inches. Bumper partially detached "
                "on right side."
            ),
        },
        {
            "type": "police_report",
            "summary": (
                "Report #2026-04-08-5521. Two-vehicle rear-end "
                "collision. Driver (Chen) struck stopped delivery "
                "vehicle. Weather: rain. Road conditions: wet. "
                "No citations issued. No injuries reported at scene."
            ),
        },
    ],
    "claims_history": [],
    "fnol_date": "2026-04-08",
}

FRAUD_FLAGS = {
    "id": "fraud_flags",
    "title": "Single-car guardrail strike",
    "summary": "Loss 13 days after policy start, reported 38 days late, 3 prior claims.",
    "expected": "ESCALATED",
    "claim": {
        "name": "Daniel Reyes",
        "policy_number": "POL-2026-AUTO-55190",
        "date_of_loss": "2026-04-02",
        "description": (
            "Lost control at night on Route 9 and hit the guardrail. "
            "Front bumper torn off and left headlight smashed. "
            "No other vehicles involved."
        ),
    },
    "policy": {
        "policy_number": "POL-2026-AUTO-55190",
        "policyholder_name": "Daniel Reyes",
        "inception_date": "2026-03-20",
        "expiration_date": "2027-03-20",
        "claim_type": "auto",
        "coverage_limit": 40000,
        "deductible": 1000,
        "coverage_sections": "collision coverage",
        "exclusions": ["racing", "intentional damage"],
    },
    "documents": [
        {
            "type": "claim_form",
            "fields": {
                "claimant": "Daniel Reyes",
                "date": "2026-04-02",
                "location": "Route 9 Southbound, near exit 14",
                "description": "Single-vehicle collision with guardrail",
            },
        },
        {
            "type": "photo",
            "description": (
                "Front bumper torn off and lying beside the vehicle. "
                "Left headlight assembly smashed. Guardrail paint "
                "scraped along the driver side."
            ),
        },
        {
            "type": "police_report",
            "summary": (
                "Report #2026-05-10-0871, filed 2026-05-10. Driver reports a "
                "single-vehicle collision with the guardrail on 2026-04-02. "
                "No witnesses. No injuries reported."
            ),
        },
    ],
    "claims_history": [
        {"date": "2025-06-14", "type": "auto", "amount": 4200},
        {"date": "2025-10-03", "type": "auto", "amount": 6800},
        {"date": "2026-01-22", "type": "auto", "amount": 3100},
    ],
    "fnol_date": "2026-05-10",
}

SCENARIOS = {s["id"]: s for s in (STANDARD_COLLISION, FRAUD_FLAGS)}
