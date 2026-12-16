from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = salt_hex or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()
    return digest, salt


def verify_password(password: str, expected_hash: str, salt_hex: str) -> bool:
    computed, _ = hash_password(password, salt_hex)
    return hmac.compare_digest(computed, expected_hash)


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                action TEXT NOT NULL,
                target_name TEXT,
                status TEXT NOT NULL,
                llm_fallback_used INTEGER NOT NULL DEFAULT 0,
                ml_used INTEGER NOT NULL DEFAULT 0,
                details TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        cur = conn.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0] == 0:
            default_user = os.getenv("DOC_CHECKER_ADMIN_USER", "admin")
            default_pass = os.getenv("DOC_CHECKER_ADMIN_PASS", "ChangeMe@123")
            pw_hash, salt = hash_password(default_pass)
            conn.execute(
                "INSERT INTO users (username, password_hash, salt, role, created_at) VALUES (?, ?, ?, ?, ?)",
                (default_user, pw_hash, salt, "admin", _utc_now()),
            )
        conn.commit()


def authenticate_user(db_path: Path, username: str, password: str) -> dict[str, Any] | None:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT id, username, password_hash, salt, role FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
    if not row:
        return None
    if not verify_password(password, row["password_hash"], row["salt"]):
        return None
    return {"id": row["id"], "username": row["username"], "role": row["role"]}


def record_audit_log(
    db_path: Path,
    username: str,
    action: str,
    status: str,
    target_name: str | None = None,
    llm_fallback_used: bool = False,
    ml_used: bool = False,
    details: str | None = None,
) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (
                username, action, target_name, status,
                llm_fallback_used, ml_used, details, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                username,
                action,
                target_name,
                status,
                1 if llm_fallback_used else 0,
                1 if ml_used else 0,
                details,
                _utc_now(),
            ),
        )
        conn.commit()


def fetch_recent_logs(db_path: Path, limit: int = 100) -> list[dict[str, Any]]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]