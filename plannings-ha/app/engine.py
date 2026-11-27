import json, threading, time, datetime

import store
from ha import HA

_applied = {}
_state = {"last_tick": 0, "last_error": "", "running": False}
_lock = threading.Lock()

DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]


def slot_key(dow, hour):
    return "%d-%d" % (dow, hour)


def describe(action, entity=None):
    if not action:
        return "aucun créneau"
    a = action.get("action")
    if a == "off":
        return "Arrêt"
    if a == "on":
        return "Marche"
    if a == "climate":
        bits = [{"heat": "Chauffage", "cool": "Froid", "fan_only": "Ventilation",
                 "dry": "Déshumidification", "heat_cool": "Auto",
                 "auto": "Auto", "off": "Arrêt"}.get(action.get("hvac"), action.get("hvac") or "?")]
        if action.get("temp") is not None:
            bits.append("%s°" % action["temp"])
        if action.get("fan"):
            bits.append("ventil. %s" % action["fan"])
        return " ".join(bits)
    return json.dumps(action, ensure_ascii=False)


def _calls(entity_id, action):
    dom = entity_id.split(".")[0]
    a = action.get("action")
    out = []
    if a == "off":
        out.append((dom, "turn_off", {"entity_id": entity_id}))
        return out
    if a == "on":
        out.append((dom, "turn_on", {"entity_id": entity_id}))
        return out
    if a == "climate":
        hv = action.get("hvac")
        if hv == "off":
            out.append((dom, "turn_off", {"entity_id": entity_id}))
            return out
        if hv:
            out.append((dom, "set_hvac_mode", {"entity_id": entity_id, "hvac_mode": hv}))
        if action.get("temp") is not None:
            out.append((dom, "set_temperature",
                        {"entity_id": entity_id, "temperature": float(action["temp"])}))
        if action.get("fan"):
            out.append((dom, "set_fan_mode", {"entity_id": entity_id, "fan_mode": action["fan"]}))
        if action.get("preset"):
            out.append((dom, "set_preset_mode", {"entity_id": entity_id, "preset_mode": action["preset"]}))
        return out
    return out


def apply_slot(entity_id, schedule, action, reason="planning"):
    """Exécute (ou simule) un créneau. Retourne la liste des appels effectués."""
    calls = _calls(entity_id, action)
    dry = store.setting_bool("dry_run")
    ha = HA()
    done = []
    for dom, svc, data in calls:
        label = "%s.%s %s" % (dom, svc, json.dumps(data, ensure_ascii=False))
        if dry:
            store.log(entity_id, schedule.get("id") if schedule else None,
                      "[SIMULATION] " + label + "  (" + reason + ")", True)
            done.append(label + " [simulation]")
            continue
        try:
            ha.service(dom, svc, data)
            store.log(entity_id, schedule.get("id") if schedule else None,
                      label + "  (" + reason + ")", True)
            done.append(label)
        except Exception as e:
            store.log(entity_id, schedule.get("id") if schedule else None,
                      "ECHEC " + label + " : " + str(e), False)
            done.append("ECHEC " + label + " : " + str(e))
    return done


def tick(force_now=None):
    if not store.setting_bool("engine_enabled"):
        return
    nowdt = force_now or datetime.datetime.now()
    dow = nowdt.weekday()
    hour = nowdt.hour
    key = slot_key(dow, hour)
    for sch in store.list_schedules():
        if not (sch["enabled"] and sch["active"]):
            continue
        action = sch["slots"].get(key)
        sig = json.dumps(action, sort_keys=True) if action else None
        prev = _applied.get(sch["id"])
        if sig == prev and prev is not None:
            continue
        _applied[sch["id"]] = sig
        if action is None:
            continue
        apply_slot(sch["entity_id"], sch, action,
                   reason="%s %02dh" % (DAYS[dow], hour))
    _state["last_tick"] = time.time()


def run_forever():
    _state["running"] = True
    while True:
        try:
            tick()
            _state["last_error"] = ""
        except Exception as e:
            _state["last_error"] = str(e)
        time.sleep(max(10, int(store.get("tick", "20") or 20)))


def start():
    t = threading.Thread(target=run_forever, name="planning-engine", daemon=True)
    t.start()
    return t


def status():
    return {"engine_enabled": store.setting_bool("engine_enabled"),
            "dry_run": store.setting_bool("dry_run"),
            "last_tick": _state["last_tick"], "last_error": _state["last_error"],
            "applied": dict(_applied)}


def reset_applied():
    _applied.clear()
