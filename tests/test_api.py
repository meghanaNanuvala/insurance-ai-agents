"""Demo API in replay mode: no Claude calls. Live runs are only tested up to the passcode gate."""

import json

import pytest
from fastapi.testclient import TestClient

from src.api import main, store


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(main, "REPLAY_MAX_GAP", 0.0)  # replay instantly
    monkeypatch.delenv("DEMO_PASSCODE", raising=False)
    with TestClient(main.app) as c:
        yield c


def recording(scenario_id: str) -> dict:
    return json.loads((main.RECORDINGS_DIR / f"{scenario_id}.json").read_text())


def start_replay(client, scenario_id="standard_collision") -> str:
    res = client.post("/api/runs", json={"scenario": scenario_id, "mode": "replay"})
    assert res.status_code == 200, res.text
    return res.json()["run_id"]


def stream(client, run_id: str) -> list[dict]:
    events = []
    with client.stream("GET", f"/api/runs/{run_id}/events") as res:
        assert res.headers["content-type"].startswith("text/event-stream")
        for line in res.iter_lines():
            if line.startswith("data: ") and line != "data: {}":
                events.append(json.loads(line[len("data: "):]))
    return events


def test_lists_both_scenarios_with_recordings(client):
    scenarios = {s["id"]: s for s in client.get("/api/scenarios").json()}
    assert set(scenarios) == {"standard_collision", "fraud_flags"}
    assert all(s["has_recording"] for s in scenarios.values())


def test_live_is_off_without_a_passcode(client):
    assert client.get("/api/config").json() == {"live_available": False}


@pytest.mark.parametrize("scenario_id", ["standard_collision", "fraud_flags"])
def test_replay_streams_the_recorded_run(client, scenario_id):
    rec = recording(scenario_id)
    run_id = start_replay(client, scenario_id)
    events = stream(client, run_id)
    assert events == rec["events"]
    assert events[-1]["type"] == "completed"

    run = client.get(f"/api/runs/{run_id}").json()
    assert run["status"] == "completed"
    assert run["claim"]["decision"] == rec["claim"]["decision"]


def test_approve_is_recorded_once(client):
    run_id = start_replay(client)
    res = client.post(f"/api/runs/{run_id}/review", json={"action": "approve", "reason": "Matches photos"})
    assert res.status_code == 200
    review = res.json()["reviews"][0]
    assert review["final_decision"] == review["ai_decision"] == "APPROVED"

    again = client.post(f"/api/runs/{run_id}/review", json={"action": "approve", "reason": "Again"})
    assert again.status_code == 409


def test_override_keeps_the_ai_decision(client):
    run_id = start_replay(client, "fraud_flags")
    same = client.post(f"/api/runs/{run_id}/review",
                       json={"action": "override", "final_decision": "ESCALATED", "reason": "No change"})
    assert same.status_code == 422

    res = client.post(f"/api/runs/{run_id}/review",
                      json={"action": "override", "final_decision": "APPROVED", "reason": "Prior claims paid"})
    assert res.status_code == 200
    body = res.json()
    assert body["claim"]["decision"] == "ESCALATED"          # pipeline's decision untouched
    assert body["reviews"][0]["final_decision"] == "APPROVED"


def test_review_needs_a_reason(client):
    run_id = start_replay(client)
    res = client.post(f"/api/runs/{run_id}/review", json={"action": "approve", "reason": ""})
    assert res.status_code == 422


def test_live_is_refused_when_not_enabled(client):
    res = client.post("/api/runs", json={"scenario": "standard_collision", "mode": "live", "passcode": "x"})
    assert res.status_code == 403


def test_live_refuses_a_wrong_passcode(client, monkeypatch):
    monkeypatch.setenv("DEMO_PASSCODE", "right-passcode")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-never-used")
    res = client.post("/api/runs", json={"scenario": "standard_collision", "mode": "live", "passcode": "wrong"})
    assert res.status_code == 403
    assert res.json()["detail"] == "Wrong passcode."


def test_unknown_scenario_and_run_return_404(client):
    assert client.post("/api/runs", json={"scenario": "nope", "mode": "replay"}).status_code == 404
    assert client.get("/api/runs/missing").status_code == 404
