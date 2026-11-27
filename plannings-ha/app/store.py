import hashlib, json, os, sqlite3, threading, time, uuid

DATA_DIR = os.environ.get("PLANNING_DATA_DIR") or "/data"
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "planning.db")

# Palette auto : teintes suffisamment distinctes en clair comme en sombre.
PALETTE = ["#4da3ff", "#e0653a", "#2f9e8f", "#8a6ad6", "#d9a520", "#c9457f",
           "#4f9d4f", "#5468d4", "#96603a", "#6f7f92", "#1f9ec4", "#d96fa8"]

_lock = threading.RLock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS schedules(
    id TEXT PRIMARY KEY, entity_id TEXT NOT NULL, name TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 0,
    slots TEXT NOT NULL DEFAULT '{}', created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS log(
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, entity_id TEXT,
    schedule_id TEXT, message TEXT, ok INTEGER);
CREATE TABLE IF NOT EXISTS entity_colors(
    entity_id TEXT PRIMARY KEY, color TEXT NOT NULL, updated REAL);
CREATE TABLE IF NOT EXISTS helper_map(
    schedule_id TEXT PRIMARY KEY, helper_id TEXT, entity_id TEXT, name TEXT,
    error TEXT, updated REAL);
"""


def conn():
    global _conn
    with _lock:
        if _conn is None:
            _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.executescript(SCHEMA)
            cols = {r["name"] for r in _conn.execute("PRAGMA table_info(schedules)")}
            if "entities" not in cols:  # migration 1.0 -> 1.1 (plannings multi-entités)
                _conn.execute("ALTER TABLE schedules ADD COLUMN entities TEXT NOT NULL DEFAULT '[]'")
            _conn.commit()
            # reprise des anciens créneaux : le créneau plat appartenait à l'entité du planning
            rows = _conn.execute("SELECT id, entity_id, entities, slots FROM schedules").fetchall()
            for r in rows:
                try:
                    slots = json.loads(r["slots"] or "{}")
                    ents = json.loads(r["entities"] or "[]")
                except Exception:
                    continue
                changed = False
                for k, v in list(slots.items()):
                    if isinstance(v, dict) and "action" in v:
                        slots[k] = {r["entity_id"]: v}
                        changed = True
                if r["entity_id"] and r["entity_id"] not in ents:
                    ents = [r["entity_id"]] + [e for e in ents if e != r["entity_id"]]
                    changed = True
                if changed:
                    _conn.execute("UPDATE schedules SET entities=?, slots=? WHERE id=?",
                                  (json.dumps(ents), json.dumps(slots), r["id"]))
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


# ---------------- couleurs d'entités ----------------

def _auto_color(entity_id):
    h = hashlib.md5(entity_id.encode()).hexdigest()
    return PALETTE[int(h[:8], 16) % len(PALETTE)]


def color_for(entity_id):
    r = conn().execute("SELECT color FROM entity_colors WHERE entity_id=?", (entity_id,)).fetchone()
    return r["color"] if r else _auto_color(entity_id)


def colors():
    rows = conn().execute("SELECT entity_id, color FROM entity_colors").fetchall()
    return {r["entity_id"]: r["color"] for r in rows}


def set_color(entity_id, color):
    with _lock:
        conn().execute("INSERT INTO entity_colors(entity_id,color,updated) VALUES(?,?,?) "
                       "ON CONFLICT(entity_id) DO UPDATE SET color=excluded.color, updated=excluded.updated",
                       (entity_id, color, now()))
        conn().commit()
    return color_for(entity_id)


def resolve_colors(entity_ids):
    """Couleurs effectives : choix explicite sinon teinte libre de la palette.

    Les couleurs auto évitent celles déjà prises, pour que deux entités d'un
    même planning ne partagent pas la même teinte par accident.
    """
    explicit = colors()
    used = {c.lower() for c in explicit.values()}
    out = {}
    for eid in sorted(set(entity_ids)):
        if eid in explicit:
            out[eid] = explicit[eid]
            continue
        h = hashlib.md5(eid.encode()).hexdigest()
        start = int(h[:8], 16) % len(PALETTE)
        pick = None
        for i in range(len(PALETTE)):
            c = PALETTE[(start + i) % len(PALETTE)]
            if c.lower() not in used:
                pick = c
                break
        pick = pick or PALETTE[start]
        used.add(pick.lower())
        out[eid] = pick
    return out


# ---------------- plannings ----------------

def _row(r):
    try:
        raw = json.loads(r["slots"] or "{}")
    except Exception:
        raw = {}
    try:
        ents = json.loads(r["entities"] or "[]")
    except Exception:
        ents = []
    slots = {}
    for key, v in raw.items():
        if not isinstance(v, dict):
            continue
        if "action" in v:          # format 1.0 : un seul propriétaire, l'entité du planning
            group = {r["entity_id"]: v}
        else:
            group = {e: a for e, a in v.items() if isinstance(a, dict)}
        if group:
            slots[key] = group
            for e in group:
                if e not in ents:
                    ents.append(e)
    if r["entity_id"] and r["entity_id"] not in ents:
        ents.insert(0, r["entity_id"])
    return {"id": r["id"], "entity_id": r["entity_id"], "name": r["name"],
            "enabled": bool(r["enabled"]), "active": bool(r["active"]),
            "entities": ents, "slots": slots,
            "created": r["created"], "updated": r["updated"]}


def list_schedules(entity_id=None):
    rows = conn().execute("SELECT * FROM schedules ORDER BY name COLLATE NOCASE").fetchall()
    out = [_row(r) for r in rows]
    if entity_id:
        out = [s for s in out if entity_id in s["entities"]]
    return out


def get_schedule(sid):
    r = conn().execute("SELECT * FROM schedules WHERE id=?", (sid,)).fetchone()
    return _row(r) if r else None


def active_for(entity_id):
    for r in conn().execute("SELECT * FROM schedules").fetchall():
        s = _row(r)
        if s["active"] and s["enabled"] and entity_id in s["entities"]:
            return s
    return None


def create(entity_id, name, slots=None, entities=None):
    """Crée un planning ; sans entité si `entities` est vide (l'utilisateur ajoute après)."""
    if entities is None:
        ents = [e for e in [entity_id] if e]
    else:
        ents = [e for e in entities if e]
    sid = uuid.uuid4().hex[:12]
    ts = now()
    with _lock:
        conn().execute("INSERT INTO schedules(id,entity_id,name,enabled,active,slots,entities,created,updated)"
                       " VALUES(?,?,?,0,0,?,?,?,?)",
                       (sid, ents[0] if ents else "", name, json.dumps(_clean_slots(slots or {})),
                        json.dumps(ents), ts, ts))
        conn().commit()
    return get_schedule(sid)


def _clean_slots(slots):
    """Ne garde que la forme {clé: {entité: action}} avec des actions dict."""
    out = {}
    for key, v in (slots or {}).items():
        if not isinstance(v, dict):
            continue
        if "action" in v:
            continue  # forme 1.0 : ignorée à l'écriture, migrée en lecture
        group = {e: a for e, a in v.items() if isinstance(a, dict)}
        if group:
            out[key] = group
    return out


def update(sid, **fields):
    sets, vals = [], []
    for k in ("name", "entity_id"):
        if k in fields and fields[k] is not None:
            sets.append("%s=?" % k)
            vals.append(fields[k])
    if "slots" in fields and fields["slots"] is not None:
        sets.append("slots=?")
        vals.append(json.dumps(_clean_slots(fields["slots"])))
    if "entities" in fields and fields["entities"] is not None:
        ents = [e for e in fields["entities"] if e]
        sets.append("entities=?")
        vals.append(json.dumps(ents))
        sets.append("entity_id=?")
        vals.append(ents[0] if ents else "")
    if "enabled" in fields and fields["enabled"] is not None:
        v = 1 if fields["enabled"] else 0
        sets.append("enabled=?")
        vals.append(v)
        sets.append("active=?")
        vals.append(v)
    if not sets:
        return get_schedule(sid)
    sets.append("updated=?")
    vals.append(now())
    vals.append(sid)
    with _lock:
        conn().execute("UPDATE schedules SET %s WHERE id=?" % ", ".join(sets), vals)
        conn().commit()
    return get_schedule(sid)


def set_active(sid, on=True):
    """Active/désactive CE planning, indépendamment des autres (plus d'exclusivité)."""
    s = get_schedule(sid)
    if not s:
        return None
    v = 1 if on else 0
    with _lock:
        conn().execute("UPDATE schedules SET active=?, enabled=?, updated=? WHERE id=?",
                       (v, v, now(), sid))
        conn().commit()
    return get_schedule(sid)


def activate(sid):
    """Compatibilité : active ce planning sans toucher aux autres."""
    return set_active(sid, True)


def add_entity(sid, entity_id):
    s = get_schedule(sid)
    if not s:
        return None
    ents = s["entities"]
    if entity_id not in ents:
        ents.append(entity_id)
    return update(sid, entities=ents)


def remove_entity(sid, entity_id):
    s = get_schedule(sid)
    if not s:
        return None
    ents = [e for e in s["entities"] if e != entity_id]
    slots = {k: {e: a for e, a in g.items() if e != entity_id} for k, g in s["slots"].items()}
    slots = {k: g for k, g in slots.items() if g}
    return update(sid, entities=ents, slots=slots)


def touch_slot(sid, key, action, entity_id=None):
    """Écrit un créneau d'une entité ; action None = retire l'action de cette entité."""
    s = get_schedule(sid)
    if not s:
        return None
    eid = entity_id or s["entity_id"]
    slots = {k: dict(g) for k, g in s["slots"].items()}
    group = slots.get(key) or {}
    if action is None:
        group.pop(eid, None)
    else:
        group[eid] = action
    if group:
        slots[key] = group
    else:
        slots.pop(key, None)
    ents = s["entities"]
    if action is not None and eid not in ents:
        ents = ents + [eid]
    return update(sid, slots=slots, entities=ents)


def duplicate(sid, new_name):
    """Copie un planning ; la copie démarre désactivée (rien ne double sur les entités)."""
    s = get_schedule(sid)
    if not s:
        return None
    return create(s["entity_id"], new_name, s["slots"], s["entities"])


def delete(sid):
    with _lock:
        conn().execute("DELETE FROM schedules WHERE id=?", (sid,))
        conn().execute("DELETE FROM log WHERE schedule_id=?", (sid,))
        conn().commit()


# ---------------- helpers input_boolean (miroir HA) ----------------

def get_helper(sid):
    r = conn().execute("SELECT * FROM helper_map WHERE schedule_id=?", (sid,)).fetchone()
    if not r:
        return None
    return {"schedule_id": r["schedule_id"], "helper_id": r["helper_id"],
            "entity_id": r["entity_id"], "name": r["name"],
            "error": r["error"], "updated": r["updated"]}


def set_helper(sid, helper_id, entity_id, name, error=None):
    with _lock:
        conn().execute("INSERT INTO helper_map(schedule_id,helper_id,entity_id,name,error,updated)"
                       " VALUES(?,?,?,?,?,?) ON CONFLICT(schedule_id) DO UPDATE SET"
                       " helper_id=excluded.helper_id, entity_id=excluded.entity_id,"
                       " name=excluded.name, error=excluded.error, updated=excluded.updated",
                       (sid, helper_id, entity_id, name, error, now()))
        conn().commit()
    return get_helper(sid)


def del_helper(sid):
    with _lock:
        conn().execute("DELETE FROM helper_map WHERE schedule_id=?", (sid,))
        conn().commit()


def helper_rows():
    rows = conn().execute("SELECT * FROM helper_map").fetchall()
    return [{"schedule_id": r["schedule_id"], "helper_id": r["helper_id"],
             "entity_id": r["entity_id"], "name": r["name"], "error": r["error"]} for r in rows]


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
