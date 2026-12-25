"""SQLite storage: settings, sessions, the application tracker and cached answers."""
import hashlib
import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from paths import DATA_DIR, DB_PATH

_lock = threading.RLock()
session_lock = threading.RLock()     # hold while loading, changing and saving a session
_SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, data TEXT NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS applications (
  id TEXT PRIMARY KEY, title TEXT, company TEXT, portal TEXT, location TEXT, url TEXT,
  status TEXT NOT NULL, message TEXT, resume_path TEXT, cover_path TEXT, notes TEXT DEFAULT '',
  created REAL NOT NULL, updated REAL NOT NULL, submitted REAL
);
"""


@contextmanager
def _conn():
    with _lock:
        c = sqlite3.connect(DB_PATH, timeout=15)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()


def update_moved_paths(old, new=DATA_DIR):
    """Point saved file paths at the new data folder after the app was renamed."""
    old, new = f"{old}/", f"{new}/"
    with _conn() as c:
        for table, column in (("sessions", "data"), ("applications", "resume_path"), ("applications", "cover_path")):
            c.execute(f"UPDATE {table} SET {column}=replace({column},?,?) WHERE instr({column},?)", (old, new, old))


with _conn() as _c:
    _c.executescript(_SCHEMA)
for _name in ("QuickJob", "Hirelark"):
    update_moved_paths(DATA_DIR.parent / _name)
try:
    DB_PATH.chmod(0o600)
except OSError:
    pass


# ── settings ────────────────────────────────────────────────
def get_kv(key, default=None):
    with _conn() as c:
        row = c.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def set_kv(key, value):
    with _conn() as c:
        c.execute("INSERT INTO kv VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, json.dumps(value)))


# ── sessions ────────────────────────────────────────────────
def save_session(session):
    with _conn() as c:
        c.execute("INSERT INTO sessions VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET "
                  "data=excluded.data, updated=excluded.updated",
                  (session["id"], json.dumps(session), time.time()))


def load_session(session_id):
    with _conn() as c:
        row = c.execute("SELECT data FROM sessions WHERE id=?", (session_id,)).fetchone()
    return json.loads(row["data"]) if row else None


def latest_session():
    with _conn() as c:
        row = c.execute("SELECT data FROM sessions ORDER BY updated DESC LIMIT 1").fetchone()
    return json.loads(row["data"]) if row else None


# ── exact-match cache ───────────────────────────────────────
# Exact on purpose: "similar" matches used to return one company's cover
# letter for another company.
def cache_key(*parts):
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()


def cache_get(key, max_age=None):
    with _conn() as c:
        row = c.execute("SELECT value, created FROM cache WHERE key=?", (key,)).fetchone()
    if not row or (max_age and time.time() - row["created"] > max_age):
        return None
    return json.loads(row["value"])


def cache_set(key, value):
    with _conn() as c:
        c.execute("INSERT INTO cache VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET "
                  "value=excluded.value, created=excluded.created", (key, json.dumps(value), time.time()))


# ── tracker ─────────────────────────────────────────────────
_TRACKING = {"gclid", "fbclid", "ref", "refid", "trk", "trackingid", "source", "src"}


def canonical_url(url):
    s = urlsplit(url or "")
    query = [(k, v) for k, v in parse_qsl(s.query)
             if k.lower() not in _TRACKING and not k.lower().startswith("utm_")]
    return urlunsplit((s.scheme.lower(), s.netloc.lower(), s.path.rstrip("/"), urlencode(sorted(query)), ""))


def job_key(job):
    base = canonical_url(job.get("url")) or f"{job.get('company')}|{job.get('title')}|{job.get('location')}"
    return hashlib.sha256(base.encode()).hexdigest()[:16]


def upsert_application(job, status, message="", resume_path="", cover_path=""):
    app_id, now = job_key(job), time.time()
    with _conn() as c:
        c.execute(
            "INSERT INTO applications (id,title,company,portal,location,url,status,message,resume_path,"
            "cover_path,created,updated) VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "status=excluded.status, message=excluded.message, resume_path=excluded.resume_path, "
            "cover_path=excluded.cover_path, updated=excluded.updated",
            (app_id, job.get("title", ""), job.get("company", ""), job.get("portal", ""),
             job.get("location", ""), job.get("url", ""), status, message, resume_path, cover_path, now, now))
    return app_id


def update_application(app_id, **fields):
    allowed = {k: v for k, v in fields.items() if k in ("status", "message", "notes")}
    if not allowed:
        return get_application(app_id)
    now = time.time()
    sets, values = [f"{k}=?" for k in allowed] + ["updated=?"], list(allowed.values()) + [now]
    if "status" in allowed:
        later = allowed["status"] in ("submitted", "interview", "offer", "rejected")
        sets.append("submitted=COALESCE(submitted,?)" if later else "submitted=?")
        values.append(now if later else None)
    with _conn() as c:
        c.execute(f"UPDATE applications SET {', '.join(sets)} WHERE id=?", (*values, app_id))
    return get_application(app_id)


def get_application(app_id):
    with _conn() as c:
        row = c.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone()
    return dict(row) if row else None


def list_applications():
    with _conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM applications ORDER BY updated DESC")]


def delete_application(app_id):
    with _conn() as c:
        c.execute("DELETE FROM applications WHERE id=?", (app_id,))


def find_submitted(job):
    """An earlier submitted application for the same link, or the same title at the same company."""
    company, title = (job.get("company") or "").strip().lower(), (job.get("title") or "").strip().lower()
    with _conn() as c:
        row = c.execute(
            "SELECT * FROM applications WHERE submitted IS NOT NULL AND "
            "(id=? OR (?<>'' AND lower(trim(company))=? AND lower(trim(title))=?)) LIMIT 1",
            (job_key(job), company, company, title)).fetchone()
    return dict(row) if row else None


def recover_interrupted():
    """Jobs that were open when the app quit: we can't know whether they were sent."""
    with _conn() as c:
        c.execute("UPDATE applications SET status='not_confirmed', message=? WHERE status IN "
                  "('queued','opening','needs_login','needs_you','ready')",
                  ("JobLark closed before this was confirmed. Did you submit it?",))
