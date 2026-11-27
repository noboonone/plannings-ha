"""Faux Home Assistant pour la simulation (aucun acces a la vraie instance)."""
import json, sys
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
        if p == "/api/states":
            return self._j(200, STATES)
        if p == "/_calls":
            return self._j(200, CALLS)
        return self._j(404, {"error": "nope"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n).decode() or "{}")
        p = self.path.split("?")[0]
        if p == "/_reset":
            CALLS.clear()
            return self._j(200, {"ok": True})
        if p.startswith("/api/services/"):
            parts = p.strip("/").split("/")
            CALLS.append({"service": parts[2] + "." + parts[3], "data": body})
            return self._j(200, [])
        return self._j(404, {"error": "nope"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9101
    print("mock HA sur %d" % port, flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
