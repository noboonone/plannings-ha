"""Faux Home Assistant pour la simulation (aucun acces a la vraie instance).

REST pour les etats/services, et un WebSocket minimal sur /api/websocket
pour les helpers input_boolean (storage collections, comme la vraie instance).
"""
import base64, hashlib, json, re, struct, sys, threading, unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATES = [
    {"entity_id": "climate.cuisine_room_temperature", "state": "heat",
     "attributes": {"friendly_name": "Cuisine", "hvac_modes": ["off", "fan_only", "heat", "cool", "heat_cool", "dry"],
                    "fan_modes": ["auto", "quiet", "1", "2", "3"], "preset_modes": ["away", "boost", "none"],
                    "min_temp": 16, "max_temp": 30, "target_temp_step": 0.5, "temperature": 17}},
    {"entity_id": "climate.chambres_room_temperature", "state": "off",
     "attributes": {"friendly_name": "Chambres", "hvac_modes": ["off", "heat", "cool", "fan_only"],
                    "fan_modes": ["auto", "1", "2", "3"], "preset_modes": ["away", "none"],
                    "min_temp": 16, "max_temp": 30, "target_temp_step": 0.5, "temperature": 16.5}},
    {"entity_id": "switch.prise_chauffage_salle_de_bain", "state": "off",
     "attributes": {"friendly_name": "Chauffage SdB"}},
    {"entity_id": "light.salon", "state": "on", "attributes": {"friendly_name": "Salon"}},
    {"entity_id": "fan.ventilateur", "state": "off", "attributes": {"friendly_name": "Ventilateur"}},
    {"entity_id": "sensor.bruit", "state": "1", "attributes": {"friendly_name": "Ignoré"}},
]

CALLS = []
HELPERS = {}          # id -> {"id", "name", "icon"}
_seq = [0]
_lock = threading.Lock()


def _slug(text):
    s = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _j(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/api/websocket" and (self.headers.get("Upgrade") or "").lower() == "websocket":
            return self._ws_open()
        if p == "/api/states":
            return self._j(200, STATES)
        if p == "/_calls":
            return self._j(200, CALLS)
        if p == "/_helpers":
            return self._j(200, list(HELPERS.values()))
        return self._j(404, {"error": "nope"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n).decode() or "{}")
        p = self.path.split("?")[0]
        if p == "/_reset":
            CALLS.clear()
            return self._j(200, {"ok": True})
        if p == "/_setstate":
            with _lock:
                for s in STATES:
                    if s["entity_id"] == (body or {}).get("entity_id"):
                        s["state"] = (body or {}).get("state")
                        return self._j(200, s)
            return self._j(404, {"error": "entite inconnue"})
        if p.startswith("/api/services/"):
            parts = p.strip("/").split("/")
            CALLS.append({"service": parts[2] + "." + parts[3], "data": body})
            if parts[2] == "input_boolean" and parts[3] in ("turn_on", "turn_off"):
                new = "on" if parts[3] == "turn_on" else "off"
                with _lock:
                    for s in STATES:
                        if s["entity_id"] == (body or {}).get("entity_id"):
                            s["state"] = new
            return self._j(200, [])
        return self._j(404, {"error": "nope"})

    # ---------- websocket minimal ----------
    def _ws_open(self):
        key = self.headers.get("Sec-WebSocket-Key") or ""
        acc = base64.b64encode(hashlib.sha1(
            (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", acc)
        self.end_headers()
        self.wfile.flush()
        try:
            self._ws_send({"type": "auth_required", "ha_version": "sim"})
            while True:
                msg = self._ws_recv()
                if msg is None:
                    return
                if msg.get("type") == "auth":
                    if msg.get("access_token"):
                        self._ws_send({"type": "auth_ok", "ha_version": "sim"})
                    else:
                        self._ws_send({"type": "auth_invalid", "message": "no token"})
                        return
                    continue
                self._ws_send(self._ws_result(msg))
        except Exception:
            return

    def _ws_result(self, msg):
        mid = msg.get("id")
        t = msg.get("type")
        if t == "input_boolean/list":
            return {"id": mid, "success": True, "result": list(HELPERS.values())}
        if t == "input_boolean/create":
            name = msg.get("name")
            if not name:
                return {"id": mid, "success": False, "error": {"code": "invalid_format", "message": "name required"}}
            with _lock:
                if any(h["name"] == name for h in HELPERS.values()):
                    return {"id": mid, "success": False,
                            "error": {"code": "already_exists", "message": "name already in use"}}
                _seq[0] += 1
                hid = "hb%04d" % _seq[0]
                item = {"id": hid, "name": name, "icon": msg.get("icon")}
                HELPERS[hid] = item
                STATES.append({"entity_id": "input_boolean." + _slug(name), "state": "off",
                               "attributes": {"friendly_name": name}})
            return {"id": mid, "success": True, "result": dict(item)}
        if t == "input_boolean/update":
            with _lock:
                item = HELPERS.get(msg.get("input_boolean_id"))
                if not item:
                    return {"id": mid, "success": False,
                            "error": {"code": "not_found", "message": "helper inconnu"}}
                item["name"] = msg.get("name", item["name"])
                item["icon"] = msg.get("icon", item.get("icon"))
            return {"id": mid, "success": True, "result": dict(item)}
        if t == "input_boolean/delete":
            with _lock:
                item = HELPERS.pop(msg.get("input_boolean_id"), None)
                if item:
                    STATES[:] = [s for s in STATES if s["attributes"].get("friendly_name") != item["name"]]
            return {"id": mid, "success": True, "result": None}
        return {"id": mid, "success": False, "error": {"code": "unknown_command", "message": t}}

    def _ws_send(self, obj):
        data = json.dumps(obj).encode()
        head = bytearray([0x81])
        ln = len(data)
        if ln < 126:
            head.append(ln)
        elif ln < 65536:
            head.append(126)
            head += struct.pack(">H", ln)
        else:
            head.append(127)
            head += struct.pack(">Q", ln)
        self.wfile.write(bytes(head) + data)
        self.wfile.flush()

    def _ws_recv(self):
        h = self.rfile.read(2)
        if len(h) < 2:
            return None
        op = h[0] & 0x0F
        masked = bool(h[1] & 0x80)
        ln = h[1] & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", self.rfile.read(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", self.rfile.read(8))[0]
        mask = self.rfile.read(4) if masked else None
        data = self.rfile.read(ln) if ln else b""
        if mask:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        if op == 0x8:
            return None
        if op == 0x9:
            return self._ws_recv()
        return json.loads(data.decode() or "{}")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9101
    print("mock HA sur %d" % port, flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
