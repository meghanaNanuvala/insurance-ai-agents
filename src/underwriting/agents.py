"""
agents.py
=========
The two Claude steps of the underwriting workflow:

1. extract_applicant: read unstructured application documents into a
   validated ApplicantProfile (native structured outputs).
2. write_underwriter_summary: explain the rule-based decision and premium
   for a human underwriter, without changing them.
"""

import json

from llama_index.core.prompts import PromptTemplate
from llama_index.llms.anthropic import Anthropic

from .. import common  # noqa: F401  (loads ANTHROPIC_API_KEY from .env)
from .models import ApplicantProfile

llm = Anthropic(model="claude-opus-5-5", max_tokens=16000)

EXTRACT_PROMPT = PromptTemplate(
    "Extract the applicant's details from these insurance application documents.\n"
    "Use only what the documents state. If a field isn't stated, leave it null and "
    "add its name to missing_fields; don't guess. Set credit_check_consent to true "
    "only if the applicant explicitly consents.\n\n{documents}"
)

SUMMARY_PROMPT = """You are writing a case summary for a human insurance underwriter.

The decision and premium below were computed by fixed rules. Explain them; don't
change them or suggest a different price.
- Open with the decision and the reasons for it.
- For each discrepancy: what the applicant reported, what the record shows, and the source.
- Explain the premium using the listed factors.
- End with what the underwriter should verify before binding the policy.
Use only the data below. Keep it under 250 words.

{case_json}"""


async def extract_applicant(documents: list[dict]) -> ApplicantProfile:
    """Claude reads unstructured documents and returns a validated ApplicantProfile."""
    text = "\n\n".join(f"--- {d['type']} ---\n{d['text']}" for d in documents)
    return await llm.astructured_predict(ApplicantProfile, EXTRACT_PROMPT, documents=text)


async def write_underwriter_summary(case: dict) -> str:
    response = await llm.acomplete(
        SUMMARY_PROMPT.format(case_json=json.dumps(case, indent=2, default=str)))
    return response.text
