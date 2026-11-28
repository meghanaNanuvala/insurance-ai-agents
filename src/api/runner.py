"""
runner.py
=========
Runs the claims pipeline live and turns LlamaIndex workflow events into a
small, UI-friendly event stream:

    agent_started  {agent}
    tool_call      {agent, tool, args}
    tool_result    {agent, tool, output}
    handoff        {agent, to, reason}
    agent_message  {agent, text}
    completed      {claim, final_message}
    error          {message}

Every event carries `t`, seconds since the run started, so recordings can
be replayed with their original pacing.
"""

import json
import time
from typing import Awaitable, Callable

from llama_index.core.agent.workflow import (
    AgentInput, AgentOutput, ToolCall, ToolCallResult,
)

from ..claims_pipeline.run import MAX_ITERATIONS, build_workflow

Emit = Callable[[dict], Awaitable[None]]


async def run_live(scenario: dict, emit: Emit) -> dict | None:
    """Run one claim through the pipeline, emitting events. Returns the final claim record."""
    start = time.monotonic()

    async def send(event: dict) -> None:
        await emit({"t": round(time.monotonic() - start, 2), **event})

    workflow = build_workflow(scenario)
    handler = workflow.run(user_msg=json.dumps(scenario["claim"]), max_iterations=MAX_ITERATIONS)

    current = None
    async for ev in handler.stream_events():
        # ToolCallResult is not a ToolCall subclass, but check it first for clarity.
        if isinstance(ev, AgentInput):
            if ev.current_agent_name != current:
                current = ev.current_agent_name
                await send({"type": "agent_started", "agent": current})
        elif isinstance(ev, ToolCallResult):
            if ev.tool_name != "handoff":
                await send({"type": "tool_result", "agent": current, "tool": ev.tool_name,
                            "output": str(ev.tool_output.content)})
        elif isinstance(ev, ToolCall):
            if ev.tool_name == "handoff":
                await send({"type": "handoff", "agent": current,
                            "to": ev.tool_kwargs.get("to_agent"),
                            "reason": ev.tool_kwargs.get("reason", "")})
            else:
                await send({"type": "tool_call", "agent": current, "tool": ev.tool_name,
                            "args": ev.tool_kwargs})
        elif isinstance(ev, AgentOutput):
            text = (ev.response.content or "").strip() if ev.response else ""
            if text and not ev.tool_calls:
                await send({"type": "agent_message", "agent": ev.current_agent_name, "text": text})

    result = await handler
    state = await handler.ctx.store.get("state")
    claim = state.get("claim") or None
    await send({"type": "completed", "claim": claim, "final_message": str(result)})
    return claim
