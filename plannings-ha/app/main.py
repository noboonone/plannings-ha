import datetime, json, mimetypes, os, posixpath, re, sys, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import engine, ha, helpers, store

VERSION = "1.4.0"
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
PORT = int(os.environ.get("PLANNING_PORT") or os.environ.get("INGRESS_PORT") or 8099)
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class Handler(BaseHTTPRequestHandler):
    server_version = "PlanningsHA/" + VERSION
    protocol_version = "HTTP/1.1"

    # ---------- helpers ----------
    def _strip(self, path):
        hdr = self.headers.get("X-Ingress-Path") or self.headers.get("X-Forwarded-Prefix") or ""
        hdr = hdr.rstrip("/")
        if hdr and path.startswith(hdr):
            path = path[len(hdr):] or "/"
        return posixpath.normpath(urllib.parse.unquote(path)) if path not in ("/", "") else "/"

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode() or "{}")
        except Exception:
            return {}

    def log_message(self, fmt, *args):
        pass

    # ---------- routes ----------
    def do_GET(self):
        p = self._strip(urllib.parse.urlparse(self.path).path)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        try:
            if p.startswith("/api/"):
                return self._api_get(p, q)
            return self._static(p)
        except Exception as e:
            return self._send(500, {"error": str(e)})

    def do_HEAD(self):
        return self.do_GET()

    def do_POST(self):
        p = self._strip(urllib.parse.urlparse(self.path).path)
        body = self._json_body()
        try:
            return self._api_post(p, body)
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:
            return self._send(500, {"error": str(e)})

    def do_PUT(self):
        p = self._strip(urllib.parse.urlparse(self.path).path)
        body = self._json_body()
        try:
            if p.startswith("/api/schedules/"):
                _parts = p.strip("/").split("/")
                sid = _parts[2] if len(_parts) > 2 else ""
                if not store.get_schedule(sid):
                    return self._send(404, {"error": "planning inconnu"})
                sch = store.update(sid, name=body.get("name"), slots=body.get("slots"),
                                   enabled=body.get("enabled"), entities=body.get("entities"))
                engine.reset_applied()
                info = helpers.sync(sch) if "name" in body else None
                return self._send(200, {"ok": True, "schedule": sch, "helper": info})
            return self._send(404, {"error": "route inconnue"})
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:
            return self._send(500, {"error": str(e)})

    def do_DELETE(self):
        p = self._strip(urllib.parse.urlparse(self.path).path)
        try:
            if p.startswith("/api/schedules/"):
                sid = p.split("/")[-1]
                sch = store.get_schedule(sid)
                if not sch:
                    return self._send(404, {"error": "planning inconnu"})
                helpers.remove(sch)
                store.delete(sid)
                return self._send(200, {"ok": True})
            return self._send(404, {"error": "route inconnue"})
        except Exception as e:
            return self._send(500, {"error": str(e)})

    def _static(self, p):
        if p == "/":
            p = "/index.html"
        fn = os.path.normpath(os.path.join(WEB_DIR, p.lstrip("/")))
        if not fn.startswith(WEB_DIR) or not os.path.isfile(fn):
            return self._send(404, {"error": "not found"})
        ctype = mimetypes.guess_type(fn)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(fn, "rb") as f:
            return self._send(200, f.read(), ctype)

    def _api_get(self, p, q):
        if p == "/api/health":
            return self._send(200, {"ok": True, "version": VERSION})
        if p == "/api/config":
            probe = ha.HA().probe()
            return self._send(200, {"version": VERSION, "ha": probe,
                                    "engine": engine.status(),
                                    "data_dir": store.DATA_DIR,
                                    "entities_count": len(ha.entities()) if probe.get("ok") else 0})
        if p == "/api/entities":
            items = ha.entities(force=q.get("force") == ["1"])
            cmap = store.resolve_colors([it["entity_id"] for it in items])
            for it in items:
                it["color"] = cmap.get(it["entity_id"], store.color_for(it["entity_id"]))
            return self._send(200, {"entities": items})
        if p == "/api/colors":
            return self._send(200, {"palette": store.PALETTE, "colors": store.colors()})
        if p == "/api/schedules":
            eid = (q.get("entity_id") or [None])[0]
            gates = engine.gate_states()
            items = store.list_schedules(eid)
            for it in items:
                hlp = store.get_helper(it["id"]) or {}
                it["helper"] = hlp or None
                it["helper_state"] = gates.get(it["id"]) if gates is not None else None
            return self._send(200, {"schedules": items})
        if p.startswith("/api/schedules/"):
            sid = p.split("/")[-1]
            sch = store.get_schedule(sid)
            return self._send(200, {"schedule": sch, "helper": store.get_helper(sid)}) if sch \
                else self._send(404, {"error": "inconnu"})
        if p == "/api/log":
            return self._send(200, {"log": store.tail_log(int((q.get("limit") or ["80"])[0]))})
        if p == "/api/status":
            return self._send(200, engine.status())
        return self._send(404, {"error": "route inconnue"})

    def _api_post(self, p, body):
        if p == "/api/schedules":
            eids = body.get("entity_ids")
            if eids is None:
                eids = [body.get("entity_id")] if body.get("entity_id") else []
            if not isinstance(eids, list):
                eids = [eids]
            eids = [e for e in eids if e]
            name = (body.get("name") or "").strip() or "Planning"
            sch = store.create(eids[0] if eids else "", name, entities=eids)
            info = helpers.sync(sch)
            return self._send(200, {"ok": True, "schedule": sch, "helper": info})
        if p == "/api/colors":
            eid = body.get("entity_id")
            color = (body.get("color") or "").strip()
            if not eid:
                raise ValueError("entity_id requis")
            if not HEX.match(color):
                raise ValueError("couleur attendue au format #rrggbb")
            return self._send(200, {"ok": True, "entity_id": eid,
                                    "color": store.set_color(eid, color)})
        if p.startswith("/api/schedules/"):
            parts = p.strip("/").split("/")
            sid = parts[2]
            act = parts[3] if len(parts) > 3 else None
            sch = store.get_schedule(sid)
            if not sch:
                return self._send(404, {"error": "planning inconnu"})
            if act == "activate":
                sch = store.set_active(sid, True)
                sync_switch(sid, True)
                return self._send(200, {"ok": True, "schedule": sch})
            if act == "active":
                on = bool(body.get("active", True))
                sch = store.set_active(sid, on)
                sync_switch(sid, on)
                return self._send(200, {"ok": True, "schedule": sch})
            if act == "duplicate":
                dup = store.duplicate(sid, (body.get("name") or sch["name"] + " (copie)").strip())
                info = helpers.sync(dup)
                return self._send(200, {"ok": True, "schedule": dup, "helper": info})
            if act == "entities":
                eid = body.get("entity_id")
                if not eid:
                    raise ValueError("entity_id requis")
                if (body.get("op") or "add") == "remove":
                    out = store.remove_entity(sid, eid)
                else:
                    out = store.add_entity(sid, eid)
                engine.reset_applied()
                return self._send(200, {"ok": True, "schedule": out})
            if act == "slot":
                key = body.get("key") or ""
                action = body.get("action")
                if not key:
                    raise ValueError("key requis")
                if action is not None:
                    if not isinstance(action, dict) or not action.get("action"):
                        raise ValueError("action invalide")
                    if "minute" in action:
                        try:
                            m = int(action["minute"])
                        except Exception:
                            raise ValueError("minute invalide")
                        if m not in engine.QUARTERS:
                            raise ValueError("minute doit être 0, 15, 30 ou 45")
                        action["minute"] = m
                engine.reset_applied()
                return self._send(200, {"ok": True,
                                        "schedule": store.touch_slot(sid, key, action,
                                                                     body.get("entity_id"))})
            return self._send(404, {"error": "action inconnue"})
        if p == "/api/settings":
            for k in ("engine_enabled", "dry_run"):
                if k in body:
                    store.set_setting(k, "1" if body[k] else "0")
            engine.reset_applied()
            return self._send(200, {"ok": True, "engine": engine.status()})
        if p == "/api/apply-now":
            eid = body.get("entity_id")
            sch = store.active_for(eid)
            if not sch:
                raise ValueError("aucun planning actif pour cette entité")
            d = datetime.datetime.now()
            action = engine.action_at(sch["slots"], eid, d)
            if not action:
                raise ValueError("aucun créneau actif maintenant (%s)" %
                                 engine.slot_key(d.weekday(), d.hour))
            done = engine.apply_slot(eid, sch, action, reason="test manuel")
            return self._send(200, {"ok": True, "calls": done,
                                    "dry_run": store.setting_bool("dry_run")})
        return self._send(404, {"error": "route inconnue"})


def sync_switch(sid, on):
    """Active/désactive dans le planning : le switch HA suit (sinon un planning
    réactivé depuis l'UI resterait coupé par son switch)."""
    row = store.get_helper(sid) or {}
    if row.get("entity_id"):
        helpers.apply_state(row["entity_id"], bool(on))


def _bootstrap_helpers():
    """Rattrapage : recrée les helpers manquants, purge ceux des plannings supprimés."""
    import time
    time.sleep(5)
    try:
        helpers.sync_all()
    except Exception as e:
        print("sync helpers: %s" % e, flush=True)


def main():
    store.conn()
    engine.start()
    threading.Thread(target=_bootstrap_helpers, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print("Plannings HA %s a l'ecoute sur 0.0.0.0:%d (data=%s)" % (VERSION, PORT, store.DATA_DIR), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
