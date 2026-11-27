"""Simulation de bout en bout : add-on + faux HA, sans toucher a la vraie instance."""
import json, os, shutil, subprocess, sys, time, urllib.request, urllib.error, datetime, socket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDDIR = os.path.join(ROOT, "plannings-ha")
APP = os.path.join(ADDDIR, "app")
DATA = os.path.join(ROOT, "tests", "_data")
MOCK_PORT = 19101
APP_PORT = 18199
BASE = "http://127.0.0.1:%d/" % APP_PORT
MOCK = "http://127.0.0.1:%d/" % MOCK_PORT

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond), extra))
    print(("PASS " if cond else "FAIL ") + name + (("  -> " + str(extra)) if extra else ""), flush=True)


def req(path, method="GET", body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    r = urllib.request.Request(BASE + path.lstrip("/"), data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=15) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"raw": raw.decode("utf-8", "replace")[:200]}


def wait_port(port, secs=15):
    t0 = time.time()
    while time.time() - t0 < secs:
        s = socket.socket()
        s.settimeout(0.4)
        try:
            s.connect(("127.0.0.1", port))
            s.close()
            return True
        except Exception:
            time.sleep(0.2)
    return False


def main():
    shutil.rmtree(DATA, ignore_errors=True)
    os.makedirs(DATA, exist_ok=True)
    env = dict(os.environ)
    env.update({"PLANNING_HA_URL": MOCK + "api", "PLANNING_HA_TOKEN": "sim-token",
                "PLANNING_DATA_DIR": DATA, "PLANNING_PORT": str(APP_PORT),
                "PYTHONPATH": ADDDIR, "PYTHONUNBUFFERED": "1"})
    mock = subprocess.Popen([sys.executable, "-u", os.path.join(ROOT, "tests", "mock_ha.py"), str(MOCK_PORT)], env=env)
    app = subprocess.Popen([sys.executable, "-u", "app/main.py"], cwd=ADDDIR, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        check("mock HA demarre", wait_port(MOCK_PORT))
        check("add-on demarre", wait_port(APP_PORT))
        if app.poll() is not None:
            print("SORTIE APP:\n" + app.stdout.read())
            return

        # 1. config / entites
        code, cfg = req("api/config")
        check("GET api/config", code == 200 and cfg["ha"]["ok"], cfg.get("ha"))
        check("filtre des domaines", cfg["entities_count"] == 5, cfg["entities_count"])
        code, ents = req("api/entities")
        clim = [e for e in ents["entities"] if e["entity_id"] == "climate.cuisine_room_temperature"][0]
        check("modes clim lus", "heat_cool" in clim["hvac_modes"] and clim["fan_modes"],
              "%s / %s" % (clim["hvac_modes"], clim["fan_modes"]))
        check("sensor exclu", all(not e["entity_id"].startswith("sensor.") for e in ents["entities"]))

        # 2. plannings multiples par entite
        code, r1 = req("api/schedules", "POST", {"entity_id": clim["entity_id"], "name": "Semaine"})
        s1 = r1["schedule"]
        check("creation planning 1", code == 200 and s1["name"] == "Semaine")
        check("1er planning selectionne d'office", s1["active"] is True)
        code, r2 = req("api/schedules", "POST", {"entity_id": clim["entity_id"], "name": "Week-end"})
        s2 = r2["schedule"]
        check("creation planning 2", code == 200 and s2["active"] is False)
        code, lst = req("api/schedules?entity_id=" + clim["entity_id"])
        check("2 plannings pour l'entite", len(lst["schedules"]) == 2, [s["name"] for s in lst["schedules"]])

        # 3. tuiles / creneaux
        code, _ = req("api/schedules/%s/slot" % s2["id"], "POST",
                      {"key": "5-8", "action": {"action": "climate", "hvac": "heat", "temp": 21, "fan": "auto", "preset": None}})
        code, got = req("api/schedules/%s" % s2["id"])
        check("creneau ecrit", got["schedule"]["slots"].get("5-8", {}).get("temp") == 21, got["schedule"]["slots"])
        code, _ = req("api/schedules/%s/slot" % s2["id"], "POST", {"key": "5-8", "action": None})
        code, got = req("api/schedules/%s" % s2["id"])
        check("creneau efface", "5-8" not in got["schedule"]["slots"])

        # 4. selection / sauvegarde / suppression
        code, act = req("api/schedules/%s/activate" % s2["id"], "POST", {})
        check("selection planning", act["schedule"]["active"] is True)
        code, lst = req("api/schedules?entity_id=" + clim["entity_id"])
        actives = [s["id"] for s in lst["schedules"] if s["active"]]
        check("un seul planning actif", actives == [s2["id"]], actives)
        code, upd = req("api/schedules/%s" % s2["id"], "PUT", {"name": "Week-end renomme", "enabled": False})
        check("sauvegarde nom + etat", upd["schedule"]["name"] == "Week-end renomme" and upd["schedule"]["enabled"] is False)
        code, dup = req("api/schedules/%s/duplicate" % s2["id"], "POST", {"name": "Copie"})
        check("duplication", code == 200 and dup["schedule"]["name"] == "Copie")
        req("api/schedules/%s" % s2["id"], "PUT", {"enabled": True})

        # 5. moteur : simulation d'abord
        req("api/settings", "POST", {"engine_enabled": True, "dry_run": True})
        now = datetime.datetime.now()
        key = "%d-%d" % (now.weekday(), now.hour)
        req("api/schedules/%s/slot" % s2["id"], "POST",
            {"key": key, "action": {"action": "climate", "hvac": "cool", "temp": 24, "fan": "2", "preset": None}})
        subprocess.run(["curl", "-s", "-X", "POST", MOCK + "_reset", "-d", "{}"], capture_output=True)
        code, ap = req("api/apply-now", "POST", {"entity_id": clim["entity_id"]})
        calls = json.loads(urllib.request.urlopen(MOCK + "_calls").read())
        check("apply-now en simulation", code == 200 and ap["dry_run"] is True, ap)
        check("simulation: zero appel HA", calls == [], calls)

        # 6. moteur : reel, verifie par le faux HA
        req("api/settings", "POST", {"dry_run": False})
        code, ap = req("api/apply-now", "POST", {"entity_id": clim["entity_id"]})
        calls = json.loads(urllib.request.urlopen(MOCK + "_calls").read())
        svcs = [c["service"] for c in calls]
        check("reel: hvac_mode envoye", "climate.set_hvac_mode" in svcs, svcs)
        check("reel: consigne envoyee", any(c["service"] == "climate.set_temperature" and c["data"].get("temperature") == 24 for c in calls), calls)
        check("reel: ventilation envoyee", any(c["service"] == "climate.set_fan_mode" and c["data"].get("fan_mode") == "2" for c in calls), calls)

        # 7. tick horaire (horloge forcee) sur un autre creneau
        subprocess.run(["curl", "-s", "-X", "POST", MOCK + "_reset", "-d", "{}"], capture_output=True)
        req("api/schedules/%s/slot" % s2["id"], "POST",
            {"key": "2-7", "action": {"action": "climate", "hvac": "fan_only", "temp": None, "fan": "quiet", "preset": None}})
        tick_script = (
            "import datetime, sys; sys.path.insert(0, %r);"
            "import engine;"
            "engine.tick(force_now=datetime.datetime(2026, 1, 7, 7, 5));"
            "engine.tick(force_now=datetime.datetime(2026, 1, 7, 7, 6));"
            "print('tick ok')" % APP)
        p = subprocess.run([sys.executable, "-c", tick_script], env=env, capture_output=True, text=True)
        calls = json.loads(urllib.request.urlopen(MOCK + "_calls").read())
        svcs = [c["service"] for c in calls]
        check("tick horaire declenche", "climate.set_hvac_mode" in svcs, (p.stdout, p.stderr[-300:], svcs))
        check("tick: mode ventilation", any(c["data"].get("hvac_mode") == "fan_only" for c in calls), calls)
        check("tick: pas de consigne en ventilation", not any(s == "climate.set_temperature" for s in svcs), svcs)
        p2 = None
        check("tick idempotent dans le meme process (2 appels, pas 4)", len(calls) == 2, calls)

        # 8. plannings d'autres domaines (switch)
        code, rs = req("api/schedules", "POST", {"entity_id": "switch.prise_chauffage_salle_de_bain", "name": "SdB matin"})
        sid = rs["schedule"]["id"]
        req("api/schedules/%s/slot" % sid, "POST", {"key": "0-6", "action": {"action": "on"}})
        code, lst = req("api/schedules?entity_id=switch.prise_chauffage_salle_de_bain")
        check("planning switch", code == 200 and len(lst["schedules"]) == 1)

        # 9. ingress
        code, d = req("api/hassio_ingress/TOK/api/config", headers={"X-Ingress-Path": "/api/hassio_ingress/TOK"})
        check("ingress: api derriere prefixe", code == 200 and d["version"] == "1.0.0", code)
        r = urllib.request.Request(BASE + "api/hassio_ingress/TOK/style.css",
                                   headers={"X-Ingress-Path": "/api/hassio_ingress/TOK"})
        with urllib.request.urlopen(r) as resp:
            body = resp.read()
            check("ingress: css derriere prefixe", resp.status == 200 and b"--heat" in body, resp.status)
        r = urllib.request.Request(BASE + "api/hassio_ingress/TOK/", headers={"X-Ingress-Path": "/api/hassio_ingress/TOK"})
        with urllib.request.urlopen(r) as resp:
            html = resp.read().decode()
            check("ingress: page servie + assets relatifs",
                  resp.status == 200 and 'href="style.css"' in html and 'src="app.js"' in html)

        # 10. suppressions et erreurs
        code, _ = req("api/schedules/%s" % dup["schedule"]["id"], "DELETE")
        check("suppression", code == 200)
        code, _ = req("api/schedules/%s" % dup["schedule"]["id"])
        check("supprime = 404", code == 404)
        code, e = req("api/schedules", "POST", {})
        check("creation sans entite refusee", code == 400, e)

        # 11. journal
        code, lg = req("api/log")
        msgs = " ".join(x["message"] for x in lg["log"])
        check("journal: simulation tracee", "[SIMULATION]" in msgs)
        check("journal: reel trace", "climate.set_hvac_mode" in msgs)

    finally:
        for p in (app, mock):
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                pass
        out = ""
        try:
            out = app.stdout.read() or ""
        except Exception:
            pass
        if out.strip():
            print("--- log add-on ---\n" + out[-1500:])
        ko = [r for r in results if not r[1]]
        print("\n%d/%d tests OK" % (len(results) - len(ko), len(results)))
        if ko:
            print("ECHECS:", [r[0] for r in ko])
            sys.exit(1)


if __name__ == "__main__":
    main()
