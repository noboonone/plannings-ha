"""Miroirs HA des plannings : un helper `input_boolean.planning_ha_<nom>`.

Créé / renommé / supprimé automatiquement à chaque sauvegarde du planning.
Le helper n'est qu'un miroir (support d'automatisations et de tableaux de bord) :
il ne pilote pas le planning.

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


def _resolve_entity(name, fallback):
    """entity_id réel après création (HA peut suffixer en cas de collision)."""
    try:
        h = ha.HA()
        h.timeout = 6
        states = h.states()
        if not isinstance(states, list):
            return fallback
        for st in states:
            if not isinstance(st, dict):
                continue
            if str(st.get("entity_id", "")).startswith("input_boolean.") \
                    and (st.get("attributes") or {}).get("friendly_name") == name:
                return str(st["entity_id"])
    except Exception:
        pass
    return fallback


def _claimed(helper_id, sid):
    return any(r["helper_id"] == helper_id and r["schedule_id"] != sid
               for r in store.helper_rows())


def sync(sch):
    """Aligne le helper HA sur l'état du planning. Ne lève jamais d'exception."""
    if not sch:
        return None
    name, expected = desired(sch)
    cur = store.get_helper(sch["id"]) or {}
    try:
        with WS(ha.ws_url(), ha._token(), timeout=6) as w:
            items = {h["id"]: h for h in (w.call("input_boolean/list") or [])}
            hid = cur.get("helper_id")
            if hid and hid in items and items[hid].get("name") == name:
                return store.set_helper(sch["id"], hid, _resolve_entity(name, expected), name)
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
        entity = _resolve_entity(name, expected)
        result = store.set_helper(sch["id"], hid, entity, name)
        store.log(sch.get("entity_id") or "", sch["id"], "helper HA %s (%s)" % (entity, name))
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
    """Rattrapage au démarrage + nettoyage des helpers de plannings disparus."""
    known = {s["id"] for s in store.list_schedules()}
    for row in store.helper_rows():
        if row["schedule_id"] not in known:
            remove({"id": row["schedule_id"], "name": row.get("name") or "",
                    "entity_id": row.get("entity_id") or ""})
    for sch in store.list_schedules():
        sync(sch)
