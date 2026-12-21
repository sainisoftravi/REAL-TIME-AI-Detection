import os
import sqlite3
import hashlib
import secrets
import threading
from datetime import datetime, timedelta
from typing import Optional

from backend.config import DATA_DIR, SAVE_DIR

DB_PATH = os.path.join(DATA_DIR, "platform.db")
_db_lock = threading.Lock()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, expected = stored.split("$", 2)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return secrets.compare_digest(dk.hex(), expected)
    except Exception:
        return False


def init_db():
    with _db_lock:
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'viewer',
                    password_hash TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    last_login TEXT
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ai_type TEXT NOT NULL,
                    alert_level TEXT NOT NULL DEFAULT 'info',
                    text TEXT NOT NULL,
                    conf REAL NOT NULL DEFAULT 0.0,
                    time TEXT NOT NULL,
                    camera_id TEXT NOT NULL,
                    camera TEXT NOT NULL,
                    zone TEXT NOT NULL DEFAULT 'Full Frame',
                    plate_url TEXT NOT NULL,
                    vehicle_url TEXT NOT NULL,
                    video_url TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'new',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_events_created ON events(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_events_ai ON events(ai_type);
                CREATE INDEX IF NOT EXISTS idx_events_cam ON events(camera_id);
                """
            )
            cur = conn.execute("SELECT COUNT(*) AS cnt FROM users")
            if cur.fetchone()["cnt"] == 0:
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn.execute(
                    "INSERT INTO users (username, full_name, role, password_hash, active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                    ("admin", "System Administrator", "admin", hash_password("admin123"), now),
                )
            conn.commit()
        finally:
            conn.close()


# ---- User Queries ----

def get_user_by_username(username: str) -> Optional[dict]:
    with _db_lock:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip().lower(),)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def get_user_by_id(user_id: int) -> Optional[dict]:
    with _db_lock:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT id, username, full_name, role, active, created_at, last_login FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def list_users() -> list[dict]:
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT id, username, full_name, role, active, created_at, last_login FROM users ORDER BY id ASC"
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def create_user(username: str, full_name: str, role: str, password: str) -> dict:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    uname = username.strip().lower()
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute(
                "INSERT INTO users (username, full_name, role, password_hash, active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                (uname, full_name.strip() or uname, role, hash_password(password), now),
            )
            conn.commit()
            uid = cur.lastrowid
            row = conn.execute(
                "SELECT id, username, full_name, role, active, created_at, last_login FROM users WHERE id = ?",
                (uid,),
            ).fetchone()
            return dict(row)
        finally:
            conn.close()


def update_user(user_id: int, full_name: Optional[str] = None, role: Optional[str] = None, active: Optional[bool] = None, password: Optional[str] = None) -> Optional[dict]:
    with _db_lock:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return None
            new_name = full_name.strip() if full_name is not None else row["full_name"]
            new_role = role if role is not None else row["role"]
            new_active = (1 if active else 0) if active is not None else row["active"]
            new_hash = hash_password(password) if (password and len(password) >= 4) else row["password_hash"]
            conn.execute(
                "UPDATE users SET full_name = ?, role = ?, active = ?, password_hash = ? WHERE id = ?",
                (new_name, new_role, new_active, new_hash, user_id),
            )
            conn.commit()
            updated = conn.execute(
                "SELECT id, username, full_name, role, active, created_at, last_login FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(updated)
        finally:
            conn.close()


def delete_user(user_id: int) -> bool:
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def touch_user_login(user_id: int):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _db_lock:
        conn = _connect()
        try:
            conn.execute("UPDATE users SET last_login = ? WHERE id = ?", (now, user_id))
            conn.commit()
        finally:
            conn.close()


# ---- Event Queries ----

def insert_event(ev: dict) -> int:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute(
                """
                INSERT INTO events (ai_type, alert_level, text, conf, time, camera_id, camera, zone, plate_url, vehicle_url, video_url, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', ?)
                """,
                (
                    ev.get("ai_type", "anpr"),
                    ev.get("alert_level", "info"),
                    ev.get("text", ""),
                    float(ev.get("conf", 0.0)),
                    ev.get("time", now),
                    ev.get("camera_id", ""),
                    ev.get("camera", ""),
                    ev.get("zone", "Full Frame"),
                    ev.get("plate_url", ""),
                    ev.get("vehicle_url", ""),
                    ev.get("video_url", ""),
                    now,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()


def query_events(
    ai_type: str = "",
    camera_id: str = "",
    alert_level: str = "",
    status: str = "",
    q: str = "",
    min_conf: float = 0.0,
    date_from: str = "",
    date_to: str = "",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict], int]:
    clauses = []
    params: list = []

    if ai_type and ai_type != "all":
        clauses.append("ai_type = ?")
        params.append(ai_type)
    if camera_id and camera_id != "all":
        clauses.append("camera_id = ?")
        params.append(camera_id)
    if alert_level and alert_level != "all":
        clauses.append("alert_level = ?")
        params.append(alert_level)
    if status and status != "all":
        clauses.append("status = ?")
        params.append(status)
    if min_conf > 0:
        clauses.append("conf >= ?")
        params.append(min_conf)
    if q:
        clauses.append("(UPPER(text) LIKE ? OR UPPER(camera) LIKE ? OR UPPER(zone) LIKE ?)")
        like = f"%{q.strip().upper()}%"
        params.extend([like, like, like])
    if date_from:
        clauses.append("time >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("time <= ?")
        params.append(date_to + " 23:59:59" if len(date_to) == 10 else date_to)

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with _db_lock:
        conn = _connect()
        try:
            total = conn.execute(f"SELECT COUNT(*) AS cnt FROM events {where}", params).fetchone()["cnt"]
            rows = conn.execute(
                f"SELECT * FROM events {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                params + [limit, offset],
            ).fetchall()
            return [dict(r) for r in rows], int(total)
        finally:
            conn.close()


def get_event_stats() -> dict:
    today_prefix = datetime.now().strftime("%Y-%m-%d") + "%"
    with _db_lock:
        conn = _connect()
        try:
            total_all = conn.execute("SELECT COUNT(*) AS cnt FROM events").fetchone()["cnt"]
            total_today = conn.execute("SELECT COUNT(*) AS cnt FROM events WHERE time LIKE ?", (today_prefix,)).fetchone()["cnt"]
            critical_today = conn.execute(
                "SELECT COUNT(*) AS cnt FROM events WHERE time LIKE ? AND alert_level = 'critical'",
                (today_prefix,),
            ).fetchone()["cnt"]
            by_ai_rows = conn.execute(
                "SELECT ai_type, COUNT(*) AS cnt FROM events WHERE time LIKE ? GROUP BY ai_type ORDER BY cnt DESC",
                (today_prefix,),
            ).fetchall()
            hourly_rows = conn.execute(
                "SELECT substr(time, 12, 2) AS hr, COUNT(*) AS cnt FROM events WHERE time LIKE ? GROUP BY hr ORDER BY hr ASC",
                (today_prefix,),
            ).fetchall()
            hour_map = {r["hr"]: r["cnt"] for r in hourly_rows if r["hr"]}
            hourly = [{"hour": f"{h:02d}:00", "count": hour_map.get(f"{h:02d}", 0)} for h in range(24)]
            return {
                "total_all": int(total_all),
                "total_today": int(total_today),
                "critical_today": int(critical_today),
                "by_ai": [{"ai_type": r["ai_type"], "count": int(r["cnt"])} for r in by_ai_rows],
                "hourly": hourly,
            }
        finally:
            conn.close()


def update_event_status(event_id: int, status: str) -> bool:
    if status not in ("new", "verified", "false_positive"):
        return False
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute("UPDATE events SET status = ? WHERE id = ?", (status, event_id))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def delete_event(event_id: int) -> bool:
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def clear_events():
    with _db_lock:
        conn = _connect()
        try:
            conn.execute("DELETE FROM events")
            conn.commit()
        finally:
            conn.close()


def cleanup_old_events(days: int = 30) -> int:
    cutoff = (datetime.now() - timedelta(days=max(1, days))).strftime("%Y-%m-%d %H:%M:%S")
    removed = 0
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT id, plate_url, vehicle_url, video_url FROM events WHERE created_at < ?",
                (cutoff,),
            ).fetchall()
            for r in rows:
                for key in ("plate_url", "vehicle_url", "video_url"):
                    fname = os.path.basename(r[key] or "")
                    if fname:
                        fpath = os.path.join(SAVE_DIR, fname)
                        if os.path.exists(fpath):
                            try:
                                os.remove(fpath)
                            except OSError:
                                pass
            cur = conn.execute("DELETE FROM events WHERE created_at < ?", (cutoff,))
            conn.commit()
            removed = cur.rowcount
        finally:
            conn.close()
    return int(removed)
