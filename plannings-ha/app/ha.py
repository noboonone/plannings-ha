import json, os, threading, time, urllib.error, urllib.request


def _base():
    env = os.environ
    if env.get("PLANNING_HA_URL"):
        return env["PLANNING_HA_URL"].rstrip("/")
    if env.get("SUPERVISOR_TOKEN") or env.get("HASSIO_TOKEN"):
        return "http://supervisor/core/api"
    return env.get("HASS_URL", "http://192.168.70.100:8123/api").rstrip("/")


def _token():
    env = os.environ
    return (env.get("PLANNING_HA_TOKEN") or env.get("SUPERVISOR_TOKEN")
            or env.get("HASSIO_TOKEN") or env.get("HASS_TOKEN") or "")


def ws_url():
    """URL WebSocket déduite de la base REST (…/api -> …/api/websocket)."""
    base = _base()
    if base.endswith("/api"):
        return base[:-4] + "/api/websocket"
    return base + "/api/websocket"


class HA:
    def __init__(self):
        self.base = _base()
        self.token = _token()
        self.timeout = 15

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Authorization": "Bearer " + self.token,
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            raw = r.read()
        try:
            return json.loads(raw) if raw else {}
        except Exception:
            return {"raw": raw.decode("utf-8", "replace")}

    def states(self):
        return self.call("GET", "/states")

    def service(self, domain, service, data):
        return self.call("POST", "/services/%s/%s" % (domain, service), data)

    def probe(self):
        try:
            st = self.states()
            return {"ok": True, "entities": len(st), "base": self.base,
                    "token_len": len(self.token)}
        except urllib.error.HTTPError as e:
            return {"ok": False, "base": self.base, "error": "HTTP %s %s" % (e.code, e.reason),
                    "token_len": len(self.token)}
        except Exception as e:
            return {"ok": False, "base": self.base, "error": str(e), "token_len": len(self.token)}


DOMAINS = ("climate", "switch", "light", "fan", "water_heater", "humidifier", "input_boolean")

_cache = {"at": 0.0, "items": [], "lock": threading.Lock()}


def entities(force=False):
    now = time.time()
    with _cache["lock"]:
        if not force and _cache["items"] and now - _cache["at"] < 60:
            return _cache["items"]
    ha = HA()
    out = []
    try:
        for s in ha.states():
            eid = s.get("entity_id", "")
            dom = eid.split(".")[0]
            if dom not in DOMAINS:
                continue
            a = s.get("attributes") or {}
            item = {
                "entity_id": eid,
                "name": a.get("friendly_name") or eid,
                "domain": dom,
                "state": s.get("state"),
                "hvac_modes": a.get("hvac_modes") or [],
                "fan_modes": a.get("fan_modes") or [],
                "preset_modes": a.get("preset_modes") or [],
                "swing_modes": a.get("swing_modes") or [],
                "min_temp": a.get("min_temp"),
                "max_temp": a.get("max_temp"),
                "target_temp_step": a.get("target_temp_step") or 0.5,
                "temperature": a.get("temperature"),
            }
            out.append(item)
    except Exception as e:
        with _cache["lock"]:
            _cache["items"] = _cache["items"] or []
        raise RuntimeError("HA injoignable (%s): %s" % (ha.base, e))
    out.sort(key=lambda x: (DOMAINS.index(x["domain"]), x["name"].lower()))
    with _cache["lock"]:
        _cache.update({"at": now, "items": out})
    return out
