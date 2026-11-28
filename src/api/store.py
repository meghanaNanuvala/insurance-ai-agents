"""
store.py
========
SQLite persistence for demo runs and human reviews.

Runs hold the streamed event list and the final claim record. Reviews are
stored separately so a human override never overwrites what the pipeline
decided; both are shown together in the audit trail.
"""

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.getenv("DEMO_DB", "data/demo.db"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS runs (
                id          TEXT PRIMARY KEY,
                scenario    TEXT NOT NULL,
                mode        TEXT NOT NULL,      -- 'replay' | 'live'
                status      TEXT NOT NULL,      -- 'running' | 'completed' | 'failed'
                created_at  TEXT NOT NULL,
                events      TEXT NOT NULL DEFAULT '[]',
                claim       TEXT
            );
            CREATE TABLE IF NOT EXISTS reviews (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id          TEXT NOT NULL REFERENCES runs(id),
                action          TEXT NOT NULL,  -- 'approve' | 'override'
                ai_decision     TEXT,
                final_decision  TEXT NOT NULL,
                reason          TEXT NOT NULL,
                created_at      TEXT NOT NULL
            );
        """)


def create_run(run_id: str, scenario: str, mode: str, status: str,
               events: list | None = None, claim: dict | None = None) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO runs (id, scenario, mode, status, created_at, events, claim) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, scenario, mode, status, _now(), json.dumps(events or []),
             json.dumps(claim) if claim is not None else None),
        )


def finish_run(run_id: str, status: str, events: list, claim: dict | None) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE runs SET status = ?, events = ?, claim = ? WHERE id = ?",
            (status, json.dumps(events), json.dumps(claim) if claim is not None else None, run_id),
        )


def get_run(run_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        reviews = conn.execute(
            "SELECT action, ai_decision, final_decision, reason, created_at "
            "FROM reviews WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
    return {
        "id": row["id"],
        "scenario": row["scenario"],
        "mode": row["mode"],
        "status": row["status"],
        "created_at": row["created_at"],
        "events": json.loads(row["events"]),
        "claim": json.loads(row["claim"]) if row["claim"] else None,
        "reviews": [dict(r) for r in reviews],
    }


def add_review(run_id: str, action: str, ai_decision: str | None,
               final_decision: str, reason: str) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO reviews (run_id, action, ai_decision, final_decision, reason, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, action, ai_decision, final_decision, reason, _now()),
        )
