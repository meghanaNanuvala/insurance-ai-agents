"""
main.py
=======
FastAPI backend for the claims-pipeline demo.

Run (from the project root):
    uvicorn src.api.main:app --reload

Modes:
  * replay: plays back a recorded real run (free, instant, always available).
  * live:   runs the pipeline on Claude. Requires DEMO_PASSCODE to be set on
            the server and the matching passcode in the request; one live
            run at a time, so a public link can't run up the API bill.
"""

import asyncio
import json
import os
import secrets
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import common  # noqa: F401  (loads ANTHROPIC_API_KEY / DEMO_PASSCODE from .env)
from ..claims_pipeline.scenarios import SCENARIOS
from . import store
from .runner import run_live

RECORDINGS_DIR = Path(__file__).parent / "recordings"
WEB_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"
REPLAY_SPEED = 3.0       # replay 3x faster than the original run
REPLAY_MAX_GAP = 1.5     # ...and never pause more than 1.5s between events


class LiveRun:
    """In-memory event buffer for a live run, so the SSE stream can follow it."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self.done = False
        self.changed = asyncio.Condition()

    async def emit(self, event: dict) -> None:
        async with self.changed:
            self.events.append(event)
            self.changed.notify_all()

    async def finish(self) -> None:
        async with self.changed:
            self.done = True
            self.changed.notify_all()


live_runs: dict[str, LiveRun] = {}
live_lock = asyncio.Lock()


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init_db()
    yield


app = FastAPI(title="Insurance claims agents demo", lifespan=lifespan)


def _load_recording(scenario_id: str) -> dict | None:
    path = RECORDINGS_DIR / f"{scenario_id}.json"
    return json.loads(path.read_text()) if path.exists() else None


def _live_available() -> bool:
    return bool(os.getenv("DEMO_PASSCODE")) and bool(os.getenv("ANTHROPIC_API_KEY"))


# --------------------------------------------------------------------------- API

@app.get("/api/config")
def config() -> dict:
    return {"live_available": _live_available()}


@app.get("/api/scenarios")
def scenarios() -> list[dict]:
    return [
        {
            "id": s["id"], "title": s["title"], "summary": s["summary"],
            "expected": s["expected"], "claim": s["claim"], "policy": s["policy"],
            "documents": s["documents"], "claims_history": s["claims_history"],
            "fnol_date": s["fnol_date"],
            "has_recording": (RECORDINGS_DIR / f"{s['id']}.json").exists(),
        }
        for s in SCENARIOS.values()
    ]


class RunRequest(BaseModel):
    scenario: str
    mode: Literal["replay", "live"] = "replay"
    passcode: str | None = None


@app.post("/api/runs")
async def create_run(req: RunRequest) -> dict:
    if req.scenario not in SCENARIOS:
        raise HTTPException(404, f"Unknown scenario {req.scenario!r}")
    run_id = uuid.uuid4().hex[:12]

    if req.mode == "replay":
        rec = _load_recording(req.scenario)
        if rec is None:
            raise HTTPException(404, "No recording for this scenario yet.")
        store.create_run(run_id, req.scenario, "replay", "completed",
                         events=rec["events"], claim=rec.get("claim"))
        return {"run_id": run_id}

    # Live mode: passcode-gated, one at a time.
    expected = os.getenv("DEMO_PASSCODE")
    if not _live_available():
        raise HTTPException(403, "Live runs are not enabled on this server.")
    if not req.passcode or not secrets.compare_digest(req.passcode, expected):
        raise HTTPException(403, "Wrong passcode.")
    if live_lock.locked():
        raise HTTPException(429, "A live run is already in progress. Try again in a minute.")

    run = LiveRun()
    live_runs[run_id] = run
    store.create_run(run_id, req.scenario, "live", "running")
    asyncio.create_task(_execute_live(run_id, SCENARIOS[req.scenario], run))
    return {"run_id": run_id}


async def _execute_live(run_id: str, scenario: dict, run: LiveRun) -> None:
    async with live_lock:
        claim, status = None, "completed"
        try:
            claim = await run_live(scenario, run.emit)
        except Exception as exc:  # surface the failure to the UI instead of hanging
            status = "failed"
            await run.emit({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
        finally:
            store.finish_run(run_id, status, run.events, claim)
            await run.finish()


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict:
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    return run


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


@app.get("/api/runs/{run_id}/events")
async def stream_events(run_id: str) -> StreamingResponse:
    record = store.get_run(run_id)
    if record is None:
        raise HTTPException(404, "Run not found")

    async def follow_live(run: LiveRun):
        sent = 0
        while True:
            async with run.changed:
                await run.changed.wait_for(lambda: len(run.events) > sent or run.done)
                pending, done = run.events[sent:], run.done
            for ev in pending:
                yield _sse(ev)
            sent += len(pending)
            if done and sent >= len(run.events):
                break

    async def replay(events: list[dict]):
        prev_t = 0.0
        for ev in events:
            gap = max(0.0, ev.get("t", prev_t) - prev_t)
            await asyncio.sleep(min(gap / REPLAY_SPEED, REPLAY_MAX_GAP))
            prev_t = ev.get("t", prev_t)
            yield _sse(ev)

    async def gen():
        live = live_runs.get(run_id)
        source = follow_live(live) if live is not None else replay(record["events"])
        async for chunk in source:
            yield chunk
        yield "event: end\ndata: {}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class ReviewRequest(BaseModel):
    action: Literal["approve", "override"]
    final_decision: Literal["APPROVED", "DENIED", "ESCALATED"] | None = None
    reason: str = Field(min_length=3, max_length=1000)


@app.post("/api/runs/{run_id}/review")
def review(run_id: str, req: ReviewRequest) -> dict:
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    if run["status"] != "completed" or not run["claim"]:
        raise HTTPException(409, "Only a completed run can be reviewed.")
    if run["reviews"]:
        raise HTTPException(409, "This run has already been reviewed.")

    ai_decision = run["claim"].get("decision")
    if req.action == "approve":
        final = ai_decision
    else:
        if req.final_decision is None or req.final_decision == ai_decision:
            raise HTTPException(422, "An override needs a decision different from the AI's.")
        final = req.final_decision
    store.add_review(run_id, req.action, ai_decision, final, req.reason.strip())
    return store.get_run(run_id)


# ------------------------------------------------------------- built frontend

if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
