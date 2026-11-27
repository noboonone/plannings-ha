import json, os, sqlite3, threading, time, uuid

DATA_DIR = os.environ.get("PLANNING_DATA_DIR") or "/data"
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "planning.db")

_lock = threading.RLock()
_conn = None


def conn():
    global _conn
    with _lock:
        if _conn is None:
            _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.executescript("""
            CREATE TABLE IF NOT EXISTS schedules(
                id TEXT PRIMARY KEY, entity_id TEXT NOT NULL, name TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 0,
                slots TEXT NOT NULL DEFAULT '{}', created REAL, updated REAL);
            CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
            CREATE TABLE IF NOT EXISTS log(
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, entity_id TEXT,
                schedule_id TEXT, message TEXT, ok INTEGER);
            """)
            _conn.commit()
    return _conn


DEFAULTS = {
    "engine_enabled": "0",   # le moteur ne pilote rien tant que Niko ne l'active pas
    "dry_run": "1",          # simulation par défaut
    "tick": "20",
}


def get(k, default=None):
    r = conn().execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
    if r is None:
        return default if default is not None else DEFAULTS.get(k)
    return r["v"]


def setting_bool(k):
    return str(get(k, DEFAULTS.get(k, "0"))) in ("1", "true", "True", "on")


def set_setting(k, v):
    with _lock:
        conn().execute("INSERT INTO settings(k,v) VALUES(?,?) "
                       "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
        conn().commit()


def now():
    return time.time()


def _row(r):
    return {"id": r["id"], "entity_id": r["entity_id"], "name": r["name"],
            "enabled": bool(r["enabled"]), "active": bool(r["active"]),
            "slots": json.loads(r["slots"] or "{}"),
            "created": r["created"], "updated": r["updated"]}


def list_schedules(entity_id=None):
    if entity_id:
        rows = conn().execute("SELECT * FROM schedules WHERE entity_id=? ORDER BY name COLLATE NOCASE",
                              (entity_id,)).fetchall()
    else:
        rows = conn().execute("SELECT * FROM schedules ORDER BY entity_id, name COLLATE NOCASE").fetchall()
    return [_row(r) for r in rows]


def get_schedule(sid):
    r = conn().execute("SELECT * FROM schedules WHERE id=?", (sid,)).fetchone()
    return _row(r) if r else None


def active_for(entity_id):
    r = conn().execute("SELECT * FROM schedules WHERE entity_id=? AND active=1 AND enabled=1",
                       (entity_id,)).fetchone()
    return _row(r) if r else None


def create(entity_id, name, slots=None):
    sid = uuid.uuid4().hex[:12]
    ts = now()
    with _lock:
        n = conn().execute("SELECT COUNT(*) c FROM schedules WHERE entity_id=?", (entity_id,)).fetchone()["c"]
        conn().execute("INSERT INTO schedules(id,entity_id,name,enabled,active,slots,created,updated)"
                       " VALUES(?,?,?,1,?,?,?,?)",
                       (sid, entity_id, name, 1 if n == 0 else 0,
                        json.dumps(slots or {}), ts, ts))
        conn().commit()
    return get_schedule(sid)


def update(sid, **fields):
    sets, vals = [], []
    for k in ("name", "entity_id"):
        if k in fields and fields[k] is not None:
            sets.append("%s=?" % k)
            vals.append(fields[k])
    if "slots" in fields and fields["slots"] is not None:
        sets.append("slots=?")
        vals.append(json.dumps(fields["slots"]))
    if "enabled" in fields and fields["enabled"] is not None:
        sets.append("enabled=?")
        vals.append(1 if fields["enabled"] else 0)
    if not sets:
        return get_schedule(sid)
    sets.append("updated=?")
    vals.append(now())
    vals.append(sid)
    with _lock:
        conn().execute("UPDATE schedules SET %s WHERE id=?" % ", ".join(sets), vals)
        conn().commit()
    return get_schedule(sid)


def activate(sid):
    s = get_schedule(sid)
    if not s:
        return None
    with _lock:
        conn().execute("UPDATE schedules SET active=0 WHERE entity_id=?", (s["entity_id"],))
        conn().execute("UPDATE schedules SET active=1, updated=? WHERE id=?", (now(), sid))
        conn().commit()
    return get_schedule(sid)


def touch_slot(sid, key, action):
    """Écrit un créneau ; action None = efface le créneau."""
    s = get_schedule(sid)
    if not s:
        return None
    slots = s["slots"]
    if action is None:
        slots.pop(key, None)
    else:
        slots[key] = action
    return update(sid, slots=slots)


def duplicate(sid, new_name):
    s = get_schedule(sid)
    if not s:
        return None
    return create(s["entity_id"], new_name, s["slots"])


def delete(sid):
    with _lock:
        conn().execute("DELETE FROM schedules WHERE id=?", (sid,))
        conn().execute("DELETE FROM log WHERE schedule_id=?", (sid,))
        conn().commit()


def log(entity_id, schedule_id, message, ok=True):
    with _lock:
        conn().execute("INSERT INTO log(ts,entity_id,schedule_id,message,ok) VALUES(?,?,?,?,?)",
                       (now(), entity_id, schedule_id, message, 1 if ok else 0))
        conn().execute("DELETE FROM log WHERE id NOT IN (SELECT id FROM log ORDER BY id DESC LIMIT 400)")
        conn().commit()


def tail_log(limit=80):
    rows = conn().execute("SELECT * FROM log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{"ts": r["ts"], "entity_id": r["entity_id"], "schedule_id": r["schedule_id"],
             "message": r["message"], "ok": bool(r["ok"])} for r in rows]
