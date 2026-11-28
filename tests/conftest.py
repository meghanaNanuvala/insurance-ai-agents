"""
Shared test helpers.

The claims tools only touch `ctx.store.get/set`, so tests drive them with a
tiny in-memory stand-in for the LlamaIndex workflow Context. That runs the
real pipeline logic (coverage, fraud scoring, payout math, decision,
compliance) with no Claude calls, no API key, and no cost.
"""

import asyncio
import copy

import pytest

from src.claims_pipeline.scenarios import FRAUD_FLAGS, STANDARD_COLLISION
from src.claims_pipeline.tools import (
    assess_damage, make_decision, parse_documents, process_fnol,
    screen_for_fraud, validate_compliance, verify_coverage,
)


class FakeStore:
    def __init__(self, state: dict) -> None:
        self._data = {"state": state}

    async def get(self, key, default=None):
        return self._data.get(key, default)

    async def set(self, key, value) -> None:
        self._data[key] = value


class FakeCtx:
    """Stand-in for llama_index Context: only the `store` the tools use."""

    def __init__(self, state: dict) -> None:
        self.store = FakeStore(state)


def make_ctx(scenario: dict) -> FakeCtx:
    """A fresh context seeded the same way run.build_workflow seeds it."""
    s = copy.deepcopy(scenario)
    return FakeCtx({
        "claim": {},
        "policy": s["policy"],
        "submitted_documents": s["documents"],
        "claims_history": s["claims_history"],
        "fnol_date": s["fnol_date"],
    })


async def _run_pipeline(ctx: FakeCtx, claim_data: dict) -> dict:
    """Call the seven tools in pipeline order, as the agents would."""
    await process_fnol(ctx, claim_data)
    await parse_documents(ctx)
    await verify_coverage(ctx)
    await screen_for_fraud(ctx)
    await assess_damage(ctx)
    await make_decision(ctx)
    await validate_compliance(ctx)
    return (await ctx.store.get("state"))["claim"]


def run_pipeline(scenario: dict, claim_overrides: dict | None = None,
                 policy_overrides: dict | None = None,
                 documents: list | None = None) -> dict:
    ctx = make_ctx(scenario)
    state = ctx.store._data["state"]
    if policy_overrides:
        state["policy"].update(policy_overrides)
    if documents is not None:
        state["submitted_documents"] = documents
    claim_data = {**copy.deepcopy(scenario["claim"]), **(claim_overrides or {})}
    return asyncio.run(_run_pipeline(ctx, claim_data))


@pytest.fixture
def standard():
    return copy.deepcopy(STANDARD_COLLISION)


@pytest.fixture
def fraud():
    return copy.deepcopy(FRAUD_FLAGS)
