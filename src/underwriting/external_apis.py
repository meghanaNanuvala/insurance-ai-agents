"""
external_apis.py
================
Simulated third-party data clients.

Each class has the method signature a real integration would have. To go
live, replace the method body with a call to your provider: a credit
bureau's insurance-score API, an MVR vendor or the state BMV/DMV, and a
property-data provider. A credit pull requires the applicant's consent and
a permissible purpose under the Fair Credit Reporting Act (FCRA).
"""

import asyncio
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


# Simulated records. A real integration returns these from the provider.
_CREDIT = {("jamesrodriguez", "1988-03-14"): {"insurance_score": 742, "band": "good"}}
_MVR = {"DL-NY-8834521": {
    "license_status": "valid", "accidents_3yr": 1, "violations_3yr": 0,
    "incidents": [{"date": "2024-09-12", "type": "at-fault accident", "points": 0}],
}}
_PROPERTY = {_norm("42 Oak Street, Westchester, NY 10601"): {
    "estimated_value": 425_000, "year_built": 2005, "flood_zone": "X",
    "wildfire_risk": "low", "roof_age_years": 12,
}}


class CreditBureauClient:
    """Credit-based insurance score. Requires FCRA consent."""
    async def get_insurance_score(self, name: str, dob: str | None) -> dict:
        await asyncio.sleep(1.0)  # simulated latency
        hit = _CREDIT.get((_norm(name), dob or ""))
        base = {"source": "credit_bureau (simulated)", "retrieved_at": _now()}
        return {**base, "status": "hit", **hit} if hit else {**base, "status": "no_hit"}


class BMVClient:
    """Motor vehicle record (MVR) lookup."""
    async def get_motor_vehicle_record(self, license_number: str, state: str | None) -> dict:
        await asyncio.sleep(1.2)
        hit = _MVR.get(license_number)
        base = {"source": f"bmv_mvr_{state or 'unknown'} (simulated)", "retrieved_at": _now()}
        return {**base, "status": "hit", **hit} if hit else {**base, "status": "no_hit"}


class PropertyDataClient:
    """Property valuation and hazard report."""
    async def get_property_report(self, address: str) -> dict:
        await asyncio.sleep(0.8)
        hit = _PROPERTY.get(_norm(address))
        base = {"source": "property_data (simulated)", "retrieved_at": _now()}
        return {**base, "status": "hit", **hit} if hit else {**base, "status": "no_hit"}
