"""
models.py
=========
Data contract between the document-reading step and the rest of the
underwriting workflow.
"""

from typing import Literal

from pydantic import BaseModel, Field


class ApplicantProfile(BaseModel):
    """Structured applicant data extracted from unstructured documents."""
    full_name: str
    date_of_birth: str | None = Field(None, description="YYYY-MM-DD")
    address: str | None = None
    license_number: str | None = None
    license_state: str | None = Field(None, description="Two-letter state code")
    coverage_lines: list[Literal["auto", "home"]]
    self_reported_accidents_3yr: int | None = Field(
        None, description="At-fault accidents the applicant reports in the last 3 years")
    self_reported_violations_3yr: int | None = Field(
        None, description="Moving violations the applicant reports in the last 3 years")
    year_built: int | None = Field(None, description="Home's year built, as the applicant states it")
    credit_check_consent: bool = Field(
        description="True only if the applicant explicitly consents to a credit check")
    prior_carrier: str | None = None
    missing_fields: list[str] = Field(
        default_factory=list, description="Required fields the documents don't state")
