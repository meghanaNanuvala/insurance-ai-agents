"""
run.py
======
Entry point for the claims processing pipeline.

Usage:
    python -m src.claims_pipeline.run                 # standard collision
    python -m src.claims_pipeline.run fraud_flags     # claim with fraud red flags

Processes a sample claim through the 7-agent pipeline.
"""

import asyncio
import json
import sys

from llama_index.core.agent.workflow import AgentWorkflow

from .agents import (
    fnol_agent, parser_agent, coverage_agent,
    fraud_agent, assessment_agent, decision_agent,
    compliance_agent,
)
from .scenarios import SCENARIOS, STANDARD_COLLISION
from .tools import LABOR_RATE

# Kept for backwards compatibility with earlier imports.
SAMPLE_CLAIM = STANDARD_COLLISION["claim"]
SAMPLE_POLICY = STANDARD_COLLISION["policy"]
SAMPLE_DOCUMENTS = STANDARD_COLLISION["documents"]

# Seven agents each need ~3 workflow iterations (tool call, handoff,
# response), so LlamaIndex's default max_iterations=20 is too tight.
MAX_ITERATIONS = 60


def build_workflow(scenario: dict) -> AgentWorkflow:
    """A fresh 7-agent workflow whose shared state is seeded from a scenario."""
    return AgentWorkflow(
        agents=[
            fnol_agent, parser_agent, coverage_agent,
            fraud_agent, assessment_agent, decision_agent,
            compliance_agent,
        ],
        root_agent=fnol_agent.name,
        initial_state={
            "claim": {},
            "policy": scenario["policy"],
            "submitted_documents": scenario["documents"],
            "claims_history": scenario["claims_history"],
            "fnol_date": scenario["fnol_date"],
        },
    )


async def run_claims_pipeline(scenario: dict = STANDARD_COLLISION):
    """Run the full 7-agent claims processing pipeline."""
    workflow = build_workflow(scenario)
    handler = workflow.run(
        user_msg=json.dumps(scenario["claim"]),
        max_iterations=MAX_ITERATIONS,
    )

    # Stream agent transitions (banner only when the agent changes)
    last_agent = None
    async for event in handler.stream_events():
        name = getattr(event, "current_agent_name", None)
        if name and name != last_agent:
            print(f"\n{'=' * 50}")
            print(f"  Agent: {name}")
            print(f"{'=' * 50}")
            last_agent = name
        delta = getattr(event, "delta", None)
        if delta:
            print(delta, end="", flush=True)

    result = await handler

    # Print audit trail from the final workflow state
    print(f"\n\n{'=' * 60}")
    print("  AUDIT TRAIL")
    print(f"{'=' * 60}")
    state = await handler.ctx.store.get("state")
    for entry in state["claim"].get("audit_log", []):
        print(f"  [{entry.get('timestamp', '')}] "
              f"{entry.get('agent', '')}: {entry.get('action', '')}")
    print(result)

    # Payout breakdown: every dollar traced to a document
    a = state["claim"].get("assessment", {})
    print(f"\n{'=' * 60}")
    print("  PAYOUT BREAKDOWN")
    print(f"{'=' * 60}")
    for li in a.get("line_items", []):
        print(f"  {li['item']}: parts ${li['parts']:,.0f} + labor "
              f"{li['labor_hours']}h x ${LABOR_RATE} + refinish ${li['refinish']:,.0f} "
              f"= ${li['subtotal']:,.0f}")
        for ev in li["evidence"]:
            print(f"      <- {ev['document']}: \"{ev['excerpt']}\"")
    print(f"\n  {a.get('calculation', 'no assessment recorded')}")
    for n in a.get("not_assessed", []):
        print(f"\n  NOT ASSESSED ({n['source']}): \"{n['excerpt']}\"")
        print(f"      {n['note']}")

    return result


if __name__ == "__main__":
    scenario_id = sys.argv[1] if len(sys.argv) > 1 else STANDARD_COLLISION["id"]
    if scenario_id not in SCENARIOS:
        sys.exit(f"Unknown scenario {scenario_id!r}. Choose from: {', '.join(SCENARIOS)}")
    print(f"Processing claim: {SCENARIOS[scenario_id]['title']}...\n")
    asyncio.run(run_claims_pipeline(SCENARIOS[scenario_id]))
