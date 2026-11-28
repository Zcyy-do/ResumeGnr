from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import settings
from app.services.crypto import decrypt_text, encrypt_text

_DB = settings.data_dir / "app.db"
_LOCK = threading.Lock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
  id TEXT PRIMARY KEY,
  name TEXT,
  email TEXT,
  phone TEXT,
  snapshot_json TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS versions (
  id TEXT PRIMARY KEY,
  profile_key TEXT NOT NULL,
  profile_name TEXT,
  session_id TEXT,
  target_jd TEXT,
  template TEXT,
  ats_score INTEGER,
  score_json TEXT,
  files_json TEXT,
  resume_json TEXT,
  profile_json TEXT,
  created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_versions_profile ON versions(profile_key);
CREATE TABLE IF NOT EXISTS applications (
  id TEXT PRIMARY KEY,
  version_id TEXT,
  company TEXT,
  position TEXT,
  status TEXT,
  note TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS rate_hits (
  ip TEXT NOT NULL,
  ts REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rate_hits_ip ON rate_hits(ip, ts);
"""


def _dump(obj: Any) -> str:
    return encrypt_text(json.dumps(obj, ensure_ascii=False))


def _load(blob: str | None) -> Any:
    return json.loads(decrypt_text(blob or "null"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with _LOCK:
        con = sqlite3.connect(_DB, timeout=5)
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(_SCHEMA)
            con.commit()
        finally:
            con.close()


def _conn() -> sqlite3.Connection:
    con = sqlite3.connect(_DB, timeout=5)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=5000")
    return con


def rate_allow(ip: str, limit: int, window: float) -> bool:
    now = time.time()
    cutoff = now - window
    with _LOCK:
        con = _conn()
        try:
            con.execute("DELETE FROM rate_hits WHERE ts < ?", (cutoff,))
            used = con.execute(
                "SELECT COUNT(*) FROM rate_hits WHERE ip=? AND ts >= ?", (ip, cutoff)
            ).fetchone()[0]
            if used >= limit:
                return False
            con.execute("INSERT INTO rate_hits (ip, ts) VALUES (?,?)", (ip, now))
            con.commit()
            return True
        finally:
            con.close()


def profile_key(profile: dict[str, Any]) -> str:
    basics = profile.get("basics") or {}
    for field in ("email", "phone", "name"):
        value = str(basics.get(field) or "").strip().lower()
        if value:
            return hashlib.sha1(f"{field}:{value}".encode("utf-8")).hexdigest()[:12]
    experiences = json.dumps(profile.get("experiences", []), ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(f"exp:{experiences}".encode("utf-8")).hexdigest()[:12]


def upsert_profile(profile: dict[str, Any], pid: str) -> None:
    basics = profile.get("basics") or {}
    now = _now()
    with _LOCK:
        con = _conn()
        try:
            con.execute(
                "INSERT INTO profiles (id, name, email, phone, snapshot_json, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?)"
                " ON CONFLICT(id) DO UPDATE SET name=excluded.name, email=excluded.email,"
                " phone=excluded.phone, snapshot_json=excluded.snapshot_json, updated_at=excluded.updated_at",
                (
                    pid,
                    encrypt_text(str(basics.get("name") or "")),
                    encrypt_text(str(basics.get("email") or "")),
                    encrypt_text(str(basics.get("phone") or "")),
                    _dump(profile),
                    now,
                    now,
                ),
            )
            con.commit()
        finally:
            con.close()


def list_profiles() -> list[dict[str, Any]]:
    con = _conn()
    try:
        rows = con.execute(
            "SELECT p.*, (SELECT COUNT(*) FROM versions v WHERE v.profile_key = p.id) AS version_count"
            " FROM profiles p ORDER BY p.updated_at DESC"
        ).fetchall()
        result = []
        for row in rows:
            data = dict(row)
            data["snapshot"] = _load(data.pop("snapshot_json"))
            for field in ("name", "email", "phone"):
                data[field] = decrypt_text(data.get(field) or "")
            result.append(data)
        return result
    finally:
        con.close()


def get_profile(pid: str) -> dict[str, Any] | None:
    con = _conn()
    try:
        row = con.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone()
    finally:
        con.close()
    if not row:
        return None
    data = dict(row)
    data["snapshot"] = _load(data.pop("snapshot_json"))
    for field in ("name", "email", "phone"):
        data[field] = decrypt_text(data.get(field) or "")
    return data


def _decode_version(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["score"] = json.loads(data.pop("score_json") or "null")
    data["files"] = json.loads(data.pop("files_json") or "null")
    data["resume"] = _load(data.pop("resume_json"))
    data["profile"] = _load(data.pop("profile_json"))
    data["profile_id"] = data.get("profile_key")
    return data


def create_version(
    profile: dict[str, Any],
    target_jd: str,
    template: str,
    score: dict[str, Any],
    files: dict[str, Any],
    resume: dict[str, Any],
    session_id: str = "",
) -> dict[str, Any]:
    vid = f"v_{uuid.uuid4().hex[:12]}"
    key = profile_key(profile)
    upsert_profile(profile, key)
    name = (profile.get("basics") or {}).get("name", "")
    with _LOCK:
        con = _conn()
        try:
            con.execute(
                "INSERT INTO versions (id, profile_key, profile_name, session_id, target_jd, template, ats_score,"
                " score_json, files_json, resume_json, profile_json, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    vid, key, name, session_id, target_jd, template, int(score.get("ats_score", 0)),
                    json.dumps(score, ensure_ascii=False), json.dumps(files, ensure_ascii=False),
                    _dump(resume), _dump(profile), _now(),
                ),
            )
            con.commit()
        finally:
            con.close()
    return get_version(vid) or {}


def migrate_profiles() -> dict[str, int]:
    con = _conn()
    try:
        rows = con.execute("SELECT id, profile_key, profile_json FROM versions").fetchall()
    finally:
        con.close()

    updates: list[tuple[str, str]] = []
    profiles: list[tuple[dict[str, Any], str]] = []
    for row in rows:
        try:
            profile = _load(row["profile_json"]) or {}
        except Exception:
            continue
        if not isinstance(profile, dict) or not profile:
            continue
        pid = profile_key(profile)
        profiles.append((profile, pid))
        if pid != row["profile_key"]:
            updates.append((pid, row["id"]))

    if updates:
        with _LOCK:
            con = _conn()
            try:
                con.executemany("UPDATE versions SET profile_key=? WHERE id=?", updates)
                con.commit()
            finally:
                con.close()

    with _LOCK:
        con = _conn()
        try:
            rows = con.execute("SELECT id, name, email, phone FROM profiles").fetchall()
            encrypted = [
                (
                    encrypt_text(row["name"] or ""),
                    encrypt_text(row["email"] or ""),
                    encrypt_text(row["phone"] or ""),
                    row["id"],
                )
                for row in rows
            ]
            if encrypted:
                con.executemany(
                    "UPDATE profiles SET name=?, email=?, phone=? WHERE id=?", encrypted
                )
                con.commit()
        finally:
            con.close()

    for profile, pid in profiles:
        upsert_profile(profile, pid)

    return {"rekeyed": len(updates), "profiles": len({pid for _, pid in profiles})}


def list_versions(profile_key_value: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    con = _conn()
    try:
        if profile_key_value:
            rows = con.execute(
                "SELECT * FROM versions WHERE profile_key=? ORDER BY created_at DESC LIMIT ?",
                (profile_key_value, limit),
            ).fetchall()
        else:
            rows = con.execute("SELECT * FROM versions ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [_decode_version(r) for r in rows]
    finally:
        con.close()


def get_version(vid: str) -> dict[str, Any] | None:
    con = _conn()
    try:
        row = con.execute("SELECT * FROM versions WHERE id=?", (vid,)).fetchone()
        return _decode_version(row) if row else None
    finally:
        con.close()


def delete_version(vid: str) -> bool:
    with _LOCK:
        con = _conn()
        try:
            cur = con.execute("DELETE FROM versions WHERE id=?", (vid,))
            con.execute("DELETE FROM applications WHERE version_id=?", (vid,))
            con.commit()
            return cur.rowcount > 0
        finally:
            con.close()


def create_application(
    version_id: str, company: str, position: str, status: str = "已投递", note: str = ""
) -> dict[str, Any]:
    aid = f"a_{uuid.uuid4().hex[:12]}"
    now = _now()
    with _LOCK:
        con = _conn()
        try:
            con.execute(
                "INSERT INTO applications (id, version_id, company, position, status, note, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (aid, version_id, company, position, status, note, now, now),
            )
            con.commit()
        finally:
            con.close()
    return get_application(aid) or {}


def list_applications() -> list[dict[str, Any]]:
    con = _conn()
    try:
        rows = con.execute("SELECT * FROM applications ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def get_application(aid: str) -> dict[str, Any] | None:
    con = _conn()
    try:
        row = con.execute("SELECT * FROM applications WHERE id=?", (aid,)).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


def update_application(aid: str, status: str | None = None, note: str | None = None) -> dict[str, Any] | None:
    with _LOCK:
        con = _conn()
        try:
            row = con.execute("SELECT * FROM applications WHERE id=?", (aid,)).fetchone()
            if not row:
                return None
            con.execute(
                "UPDATE applications SET status=?, note=?, updated_at=? WHERE id=?",
                (status or row["status"], note if note is not None else row["note"], _now(), aid),
            )
            con.commit()
        finally:
            con.close()
    return get_application(aid)


def delete_application(aid: str) -> bool:
    with _LOCK:
        con = _conn()
        try:
            cur = con.execute("DELETE FROM applications WHERE id=?", (aid,))
            con.commit()
            return cur.rowcount > 0
        finally:
            con.close()


init_db()
migrate_profiles()