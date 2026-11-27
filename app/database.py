"""SQLite persistence layer for SpecTalk sessions, messages, and specs."""

from __future__ import annotations

import copy
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import DATABASE_PATH

DEFAULT_CHECKLIST: dict[str, dict[str, str]] = {
    "problem": {
        "label": "Problem & Goal",
        "status": "pending",
        "summary": "",
        "notes": "",
    },
    "users": {
        "label": "Users & Roles",
        "status": "pending",
        "summary": "",
        "notes": "",
    },
    "features": {
        "label": "Main Features",
        "status": "pending",
        "summary": "",
        "notes": "",
    },
    "data": {
        "label": "Data to Store",
        "status": "pending",
        "summary": "",
        "notes": "",
    },
    "integrations": {
        "label": "Integrations",
        "status": "pending",
        "summary": "",
        "notes": "",
    },
    "deadline_budget": {
        "label": "Deadline & Budget",
        "status": "pending",
        "summary": "",
        "notes": "",
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    """Create tables if they do not exist."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                mode TEXT NOT NULL DEFAULT 'text',
                status TEXT NOT NULL DEFAULT 'active',
                checklist_json TEXT NOT NULL,
                spec_json TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                model_used TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
            );
            """
        )


def merge_checklist(incoming: dict[str, Any] | None) -> dict[str, dict[str, str]]:
    """Normalize an incoming checklist dict against DEFAULT_CHECKLIST."""
    merged = copy.deepcopy(DEFAULT_CHECKLIST)
    if not isinstance(incoming, dict):
        return merged

    valid_statuses = {"pending", "needs_clarification", "complete"}
    for key, base in merged.items():
        item = incoming.get(key)
        if not isinstance(item, dict):
            continue
        status = str(item.get("status", base["status"])).strip()
        if status in valid_statuses:
            base["status"] = status
        if "summary" in item and item["summary"] is not None:
            base["summary"] = str(item["summary"]).strip()
        if "notes" in item and item["notes"] is not None:
            base["notes"] = str(item["notes"]).strip()
    return merged


def _row_to_session(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "mode": row["mode"],
        "status": row["status"],
        "checklist": merge_checklist(json.loads(row["checklist_json"])),
        "spec": json.loads(row["spec_json"]) if row["spec_json"] else None,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_session(mode: str = "text", title: str = "New Discovery Call") -> dict[str, Any]:
    session_id = uuid.uuid4().hex[:12]
    now = _now_iso()
    checklist = copy.deepcopy(DEFAULT_CHECKLIST)
    normalized_mode = "voice" if mode == "voice" else "text"

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO sessions (id, title, mode, status, checklist_json, spec_json, created_at, updated_at)
            VALUES (?, ?, ?, 'active', ?, NULL, ?, ?)
            """,
            (session_id, title, normalized_mode, json.dumps(checklist), now, now),
        )
    return get_session(session_id)  # type: ignore[return-value]


def get_session(session_id: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
    if not row:
        return None
    return _row_to_session(row)


def list_sessions(limit: int = 30) -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_row_to_session(r) for r in rows]


def update_session_mode(session_id: str, mode: str) -> dict[str, Any] | None:
    normalized_mode = "voice" if mode == "voice" else "text"
    with _connect() as conn:
        conn.execute(
            "UPDATE sessions SET mode = ?, updated_at = ? WHERE id = ?",
            (normalized_mode, _now_iso(), session_id),
        )
    return get_session(session_id)


def update_session_state(
    session_id: str,
    *,
    title: str | None = None,
    status: str | None = None,
    checklist: dict[str, Any] | None = None,
    spec: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    current = get_session(session_id)
    if not current:
        return None

    new_title = title.strip() if title and title.strip() else current["title"]
    new_status = status if status else current["status"]
    new_checklist = merge_checklist(checklist) if checklist is not None else current["checklist"]
    new_spec = spec if spec is not None else current["spec"]

    with _connect() as conn:
        conn.execute(
            """
            UPDATE sessions
            SET title = ?, status = ?, checklist_json = ?, spec_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_title,
                new_status,
                json.dumps(new_checklist),
                json.dumps(new_spec) if new_spec is not None else None,
                _now_iso(),
                session_id,
            ),
        )
    return get_session(session_id)


def delete_session(session_id: str) -> bool:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    return cur.rowcount > 0


def add_message(
    session_id: str,
    role: str,
    content: str,
    model_used: str | None = None,
) -> dict[str, Any]:
    now = _now_iso()
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO messages (session_id, role, content, model_used, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, role, content, model_used, now),
        )
        conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE id = ?",
            (now, session_id),
        )
        msg_id = cur.lastrowid
    return {
        "id": msg_id,
        "session_id": session_id,
        "role": role,
        "content": content,
        "model_used": model_used,
        "created_at": now,
    }


def get_messages(session_id: str) -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "session_id": r["session_id"],
            "role": r["role"],
            "content": r["content"],
            "model_used": r["model_used"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]
