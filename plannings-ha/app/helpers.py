"""Switchs HA des plannings : un helper `input_boolean.planning_ha_<nom>`.

Créé / renommé / supprimé automatiquement à chaque sauvegarde du planning.
Depuis 1.4.0 ce n'est plus un simple miroir : le moteur (`engine.tick`) ignore
un planning dont le switch est off. C'est le point de coupure utilisé par les
automatisations (ex. Tempo rouge) — `input_boolean.turn_off` sur le planning
concerne coupe le planning, et lui seul.

Les helpers HA sont des storage collections : ils ne se créent **que** par
WebSocket (`input_boolean/create|update|delete`). L'API REST des config entries
répond 404 « Invalid handler » depuis HA 2026.x (vérifié sur 2026.11.3).
"""
import re
import unicodedata

import ha, store
from ws import WS, WSError

PREFIX = "planning_ha_"
DISPLAY = "planning_HA "
ICON = "mdi:calendar-clock"

_TRANSLIT = {"œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE", "ß": "ss", "ø": "o", "Ø": "O",
             "đ": "d", "Đ": "D", "ł": "l", "Ł": "L"}


def slug(text):
    s = "".join(_TRANSLIT.get(ch, ch) for ch in (text or ""))
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()
    return (s or "planning")[:80]


def desired(sch):
    """(nom affiché, entity_id attendu) pour un planning."""
    display = (DISPLAY + (sch.get("name") or "").strip()).strip()
    return display, "input_boolean." + PREFIX + slug(sch.get("name"))


def _live_states():
    """Liste des états HA, ou None si HA ne répond pas."""
    try:
        h = ha.HA()
        h.timeout = 6
        st = h.states()
        return st if isinstance(st, list) else None
    except Exception:
        return None


def _state_of(states, entity_id):
    for st in states or []:
        if isinstance(st, dict) and st.get("entity_id") == entity_id:
            return st.get("state")
    return None


def _resolve_entity(name, fallback, states=None):
    """entity_id réel après création (HA peut suffixer en cas de collision)."""
    for st in states or []:
        if not isinstance(st, dict):
            continue
        if str(st.get("entity_id", "")).startswith("input_boolean.") \
                and (st.get("attributes") or {}).get("friendly_name") == name:
            return str(st["entity_id"])
    return fallback


def apply_state(entity_id, on):
    """Allume/éteint le switch du planning. Best effort, jamais bloquant."""
    if not entity_id:
        return None
    try:
        ha.HA().service("input_boolean", "turn_on" if on else "turn_off",
                        {"entity_id": entity_id})
        return "on" if on else "off"
    except Exception as e:
        store.log("", None, "switch %s: %s" % (entity_id, e), ok=False)
        return None


def _claimed(helper_id, sid):
    return any(r["helper_id"] == helper_id and r["schedule_id"] != sid
               for r in store.helper_rows())


def sync(sch):
    """Aligne le switch HA sur le planning. Ne lève jamais d'exception."""
    if not sch:
        return None
    name, expected = desired(sch)
    cur = store.get_helper(sch["id"]) or {}
    states = _live_states()
    old_entity = cur.get("entity_id") or ""
    old_state = _state_of(states, old_entity) if old_entity else None
    try:
        with WS(ha.ws_url(), ha._token(), timeout=6) as w:
            items = {h["id"]: h for h in (w.call("input_boolean/list") or [])}
            hid = cur.get("helper_id")
            if hid and hid in items and items[hid].get("name") == name:
                entity = _resolve_entity(name, expected, states)
                state = _state_of(_live_states(), entity)
                result = store.set_helper(sch["id"], hid, entity, name) or {}
                result["state"] = state
                return result
            if hid and hid in items:                     # renommage : l'ancien part
                w.call("input_boolean/delete", input_boolean_id=hid)
                items.pop(hid, None)
            same = next((h for h in items.values() if h.get("name") == name), None)
            if same and not _claimed(same["id"], sch["id"]):
                hid = same["id"]                         # adopté (mapping perdu / créé à la main)
            else:
                try:
                    hid = w.call("input_boolean/create", name=name, icon=ICON)["id"]
                except WSError:
                    fresh = {h["id"]: h for h in (w.call("input_boolean/list") or [])}
                    dup = next((h for h in fresh.values() if h.get("name") == name
                                and not _claimed(h["id"], sch["id"])), None)
                    if not dup:
                        raise
                    hid = dup["id"]
        entity = _resolve_entity(name, expected, _live_states())
        result = store.set_helper(sch["id"], hid, entity, name) or {}
        want = bool(sch.get("enabled") and sch.get("active"))
        if entity != old_entity and old_state in ("on", "off"):
            want = old_state == "on"        # renommage : le switch garde son état
        result["state"] = apply_state(entity, want) or _state_of(_live_states(), entity)
        store.log(sch.get("entity_id") or "", sch["id"],
                  "switch HA %s %s (%s)" % (entity, "on" if want else "off", name))
        return result
    except Exception as e:
        msg = "helper HA: %s" % (e,)
        store.log(sch.get("entity_id") or "", sch["id"], msg, ok=False)
        return store.set_helper(sch["id"], cur.get("helper_id"), cur.get("entity_id"), name,
                                error=str(e))


def remove(sch):
    """Supprime le helper d'un planning qui disparaît. Best effort."""
    if not sch:
        return
    cur = store.get_helper(sch["id"])
    if cur and cur.get("helper_id"):
        try:
            with WS(ha.ws_url(), ha._token(), timeout=6) as w:
                items = {h["id"] for h in (w.call("input_boolean/list") or [])}
                if cur["helper_id"] in items:
                    w.call("input_boolean/delete", input_boolean_id=cur["helper_id"])
            store.log(sch.get("entity_id") or "", sch["id"], "helper HA supprimé (%s)" % cur["entity_id"])
        except Exception as e:
            store.log(sch.get("entity_id") or "", sch["id"], "helper HA non supprimé: %s" % e, ok=False)
    store.del_helper(sch["id"])


def sync_all():
    """Rattrapage au démarrage + nettoyage des switchs de plannings disparus."""
    known = {s["id"] for s in store.list_schedules()}
    for row in store.helper_rows():
        if row["schedule_id"] not in known:
            remove({"id": row["schedule_id"], "name": row.get("name") or "",
                    "entity_id": row.get("entity_id") or ""})
    for sch in store.list_schedules():
        sync(sch)
    init_states()


def init_states():
    """Migration 1.3.0 → 1.4.0, une seule fois.

    Les helpers créés en 1.3.0 sont tous off (défaut HA) : sans ce rattrapage,
    le moteur 1.4.0 suspendrait tous les plannings actifs au premier démarrage.
    """
    if str(store.get("gate_init", "")) == "1":
        return
    for sch in store.list_schedules():
        row = store.get_helper(sch["id"]) or {}
        if row.get("entity_id"):
            apply_state(row["entity_id"], bool(sch.get("enabled") and sch.get("active")))
    store.set_setting("gate_init", "1")
    store.log("", None, "switchs de planning initialisés (migration 1.4.0)")
