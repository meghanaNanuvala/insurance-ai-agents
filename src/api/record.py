"""
record.py
=========
Record real pipeline runs for the demo's replay mode.

Usage (calls Claude, costs real money):
    python -m src.api.record                    # all scenarios
    python -m src.api.record standard_collision

A recording is only saved when the run reaches the scenario's expected
decision, so replay always shows a representative run. Failed attempts are
reported, not hidden.
"""

import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import common  # noqa: F401  (loads ANTHROPIC_API_KEY from .env)
from ..claims_pipeline.agents import llm
from ..claims_pipeline.scenarios import SCENARIOS
from .runner import run_live

RECORDINGS_DIR = Path(__file__).parent / "recordings"
MAX_ATTEMPTS = 3


async def record(scenario_id: str) -> bool:
    scenario = SCENARIOS[scenario_id]
    for attempt in range(1, MAX_ATTEMPTS + 1):
        events: list[dict] = []

        async def emit(ev: dict) -> None:
            events.append(ev)

        claim = await run_live(scenario, emit)
        decision = (claim or {}).get("decision")
        print(f"{scenario_id} attempt {attempt}: decision={decision} "
              f"(expected {scenario['expected']}), {len(events)} events, "
              f"{events[-1]['t'] if events else 0:.0f}s")
        if decision == scenario["expected"]:
            RECORDINGS_DIR.mkdir(exist_ok=True)
            out = {
                "scenario": scenario_id,
                "model": llm.model,
                "recorded_at": datetime.now(timezone.utc).isoformat(),
                "attempts_needed": attempt,
                "claim": claim,
                "events": events,
            }
            (RECORDINGS_DIR / f"{scenario_id}.json").write_text(json.dumps(out, indent=2))
            return True
    return False


async def main(ids: list[str]) -> None:
    for sid in ids:
        ok = await record(sid)
        print(f"{sid}: {'saved' if ok else 'NOT saved (no run reached the expected decision)'}")


if __name__ == "__main__":
    ids = sys.argv[1:] or list(SCENARIOS)
    unknown = [i for i in ids if i not in SCENARIOS]
    if unknown:
        sys.exit(f"Unknown scenario(s): {unknown}. Choose from: {', '.join(SCENARIOS)}")
    asyncio.run(main(ids))
