"""Simulation de bout en bout : add-on + faux HA, sans toucher a la vraie instance."""
import json, os, shutil, sqlite3, subprocess, sys, time, urllib.request, urllib.error, datetime, socket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDDIR = os.path.join(ROOT, "plannings-ha")
APP = os.path.join(ADDDIR, "app")
DATA = os.path.join(ROOT, "tests", "_data")
MOCK_PORT = 19101
APP_PORT = 18199
BASE = "http://127.0.0.1:%d/" % APP_PORT
MOCK = "http://127.0.0.1:%d/" % MOCK_PORT
CLIM = "climate.cuisine_room_temperature"
SWITCH = "switch.prise_chauffage_salle_de_bain"

results = []
ENV = None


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



def mock_state(eid):
    for st in json.loads(urllib.request.urlopen(MOCK + "api/states").read()):
        if st["entity_id"] == eid:
            return st["state"]
    return None


def mock_setstate(eid, state):
    req_mock("_setstate", {"entity_id": eid, "state": state})


def req_mock(path, body=None):
    data = json.dumps(body or {}).encode()
    r = urllib.request.Request(MOCK + path.lstrip("/"), data=data, method="POST",
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=10) as resp:
        return json.loads(resp.read() or b"{}")


def tick_now():
    script = ("import sys; sys.path.insert(0, %r); import engine; engine.tick(); print('ok')" % APP)
    return subprocess.run([sys.executable, "-c", script], env=ENV, capture_output=True, text=True)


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


def mock_calls():
    return json.loads(urllib.request.urlopen(MOCK + "_calls").read())


def mock_helpers():
    return json.loads(urllib.request.urlopen(MOCK + "_helpers").read())


def mock_reset():
    subprocess.run(["curl", "-s", "-X", "POST", MOCK + "_reset", "-d", "{}"], capture_output=True)


def main():
    shutil.rmtree(DATA, ignore_errors=True)
    os.makedirs(DATA, exist_ok=True)
    env = dict(os.environ)
    global ENV
    env.update({"PLANNING_HA_URL": MOCK + "api", "PLANNING_HA_TOKEN": "sim-token",
                "PLANNING_DATA_DIR": DATA, "PLANNING_PORT": str(APP_PORT),
                "PYTHONPATH": ADDDIR, "PYTHONUNBUFFERED": "1"})
    ENV = env
    mock = subprocess.Popen([sys.executable, "-u", os.path.join(ROOT, "tests", "mock_ha.py"), str(MOCK_PORT)], env=env)
    app = subprocess.Popen([sys.executable, "-u", "app/main.py"], cwd=ADDDIR, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        check("mock HA demarre", wait_port(MOCK_PORT))
        check("add-on demarre", wait_port(APP_PORT))
        if app.poll() is not None:
            print("SORTIE APP:\n" + app.stdout.read())
            return

        # 1. config / entites / couleurs
        code, cfg = req("api/config")
        check("GET api/config", code == 200 and cfg["ha"]["ok"], cfg.get("ha"))
        check("filtre des domaines", cfg["entities_count"] == 5, cfg["entities_count"])
        check("version 1.4.0", cfg["version"] == "1.4.0", cfg["version"])
        code, ents = req("api/entities")
        clim = [e for e in ents["entities"] if e["entity_id"] == CLIM][0]
        check("modes clim lus", "heat_cool" in clim["hvac_modes"] and clim["fan_modes"],
              "%s / %s" % (clim["hvac_modes"], clim["fan_modes"]))
        check("sensor exclu", all(not e["entity_id"].startswith("sensor.") for e in ents["entities"]))
        check("couleur auto par entite", bool(clim.get("color", "").startswith("#")), clim.get("color"))
        code, pal = req("api/colors")
        check("palette servie", code == 200 and len(pal["palette"]) >= 8)

        # 2. planning multi-entites
        code, r1 = req("api/schedules", "POST", {"name": "Semaine", "entity_ids": [CLIM, SWITCH]})
        s1 = r1["schedule"]
        check("creation planning multi-entites", code == 200 and s1["entities"] == [CLIM, SWITCH], s1.get("entities"))
        check("entite principale = 1ere", s1["entity_id"] == CLIM)
        code, r2 = req("api/schedules", "POST", {"entity_id": CLIM, "name": "Week-end"})
        s2 = r2["schedule"]
        code, lst = req("api/schedules?entity_id=" + CLIM)
        check("filtre par entite", len(lst["schedules"]) == 2, [s["name"] for s in lst["schedules"]])
        code, lst = req("api/schedules?entity_id=light.salon")
        check("filtre entite absente", len(lst["schedules"]) == 0, lst)

        # renommage (PUT sur /api/schedules/<id>)
        code, rn = req("api/schedules/%s" % s1["id"], "PUT", {"name": "Semaine renommee"})
        check("renommage planning", code == 200 and rn["schedule"]["name"] == "Semaine renommee",
              (code, rn))
        code, relu = req("api/schedules/%s" % s1["id"])
        check("nom relu apres renommage", relu["schedule"]["name"] == "Semaine renommee",
              relu["schedule"].get("name"))
        code, missing = req("api/schedules/inexistant", "PUT", {"name": "X"})
        check("renommage id inconnu = 404", code == 404, (code, missing))

        # 2bis. helpers input_boolean miroirs : creation/renommage/suppression auto
        hs = mock_helpers()
        names = sorted(h["name"] for h in hs)
        check("un helper cree par planning", names == ["planning_HA Semaine renommee", "planning_HA Week-end"], names)
        code, gh = req("api/schedules/%s" % s1["id"])
        hlp = gh.get("helper") or {}
        check("miroir expose par l'API", hlp.get("entity_id") == "input_boolean.planning_ha_semaine_renommee", hlp)
        check("ancien helper supprime au renommage", len(hs) == 2, hs)
        code, ac = req("api/schedules", "POST", {"name": "Été 2027", "entity_ids": [SWITCH]})
        check("slug des accents", (ac.get("helper") or {}).get("entity_id") == "input_boolean.planning_ha_ete_2027",
              ac.get("helper"))
        req("api/schedules/%s" % ac["schedule"]["id"], "DELETE")
        check("suppression du planning = suppression du helper", len(mock_helpers()) == 2, mock_helpers())
        code, dp = req("api/schedules/%s/duplicate" % s1["id"], "POST", {})
        check("helper cree pour une copie",
              (dp.get("helper") or {}).get("entity_id") == "input_boolean.planning_ha_semaine_renommee_copie",
              dp.get("helper"))
        req("api/schedules/%s" % dp["schedule"]["id"], "DELETE")
        check("copie supprimee: helper retire", len(mock_helpers()) == 2, mock_helpers())

        # ajout / retrait d'entite
        code, ad = req("api/schedules/%s/entities" % s2["id"], "POST", {"entity_id": SWITCH, "op": "add"})
        check("ajout entite au planning", SWITCH in ad["schedule"]["entities"], ad["schedule"]["entities"])
        code, rm = req("api/schedules/%s/entities" % s2["id"], "POST", {"entity_id": SWITCH, "op": "remove"})
        check("retrait entite", SWITCH not in rm["schedule"]["entities"], rm["schedule"]["entities"])
        code, e = req("api/schedules/%s/entities" % s2["id"], "POST", {"entity_id": CLIM, "op": "remove"})
        check("retrait de la derniere entite autorise", code == 200 and e["schedule"]["entities"] == [], e)
        code, ad = req("api/schedules/%s/entities" % s2["id"], "POST", {"entity_id": CLIM, "op": "add"})
        check("entite remise apres vidage", ad["schedule"]["entities"] == [CLIM], ad["schedule"]["entities"])

        # 3. creneaux par entite + quart d'heure
        code, _ = req("api/schedules/%s/slot" % s1["id"], "POST",
                      {"key": "5-8", "entity_id": CLIM,
                       "action": {"action": "climate", "hvac": "heat", "temp": 21, "minute": 30}})
        code, got = req("api/schedules/%s" % s1["id"])
        grp = got["schedule"]["slots"].get("5-8", {})
        check("creneau clim ecrit", grp.get(CLIM, {}).get("temp") == 21, grp)
        check("quart d'heure conserve", grp.get(CLIM, {}).get("minute") == 30, grp)
        req("api/schedules/%s/slot" % s1["id"], "POST",
            {"key": "5-8", "entity_id": SWITCH, "action": {"action": "on", "minute": 15}})
        code, got = req("api/schedules/%s" % s1["id"])
        grp = got["schedule"]["slots"].get("5-8", {})
        check("2 entites sur la meme case", set(grp) == {CLIM, SWITCH}, grp)
        req("api/schedules/%s/slot" % s1["id"], "POST", {"key": "5-8", "entity_id": SWITCH, "action": None})
        code, got = req("api/schedules/%s" % s1["id"])
        grp = got["schedule"]["slots"].get("5-8", {})
        check("effacement cible une seule entite", set(grp) == {CLIM}, grp)
        code, bad = req("api/schedules/%s/slot" % s1["id"], "POST",
                        {"key": "5-9", "entity_id": CLIM, "action": {"action": "off", "minute": 7}})
        check("minute hors quart refuse", code == 400, bad)

        # 4. couleurs
        code, c = req("api/colors", "POST", {"entity_id": CLIM, "color": "#123456"})
        check("couleur enregistree", code == 200 and c["color"] == "#123456", c)
        code, ents = req("api/entities")
        check("couleur reprise dans /api/entities",
              [e for e in ents["entities"] if e["entity_id"] == CLIM][0]["color"] == "#123456")
        code, bad = req("api/colors", "POST", {"entity_id": CLIM, "color": "rouge"})
        check("couleur invalide refusee", code == 400, bad)
        code, ents = req("api/entities")
        autos = [e["color"] for e in ents["entities"] if e["entity_id"] in ("light.salon", "fan.ventilateur")]
        check("couleurs auto distinctes", len(set(autos)) == 2, autos)

        # 5. activation individuelle : chaque planning s'active/se désactive seul
        code, a1 = req("api/schedules/%s/activate" % s1["id"], "POST", {})
        check("planning 1 actif", a1["schedule"]["active"] is True and a1["schedule"]["enabled"] is True)
        code, a2 = req("api/schedules/%s/active" % s2["id"], "POST", {"active": True})
        check("activation du planning 2", a2["schedule"]["active"] is True)
        code, lst = req("api/schedules")
        actives = sorted(s["id"] for s in lst["schedules"] if s["active"])
        check("deux actifs independants (plus d'exclusivite)", actives == sorted([s1["id"], s2["id"]]), actives)
        code, off = req("api/schedules/%s/active" % s1["id"], "POST", {"active": False})
        check("desactivation d'un seul planning", off["schedule"]["active"] is False and off["schedule"]["enabled"] is False)
        code, lst = req("api/schedules")
        actives = [s["id"] for s in lst["schedules"] if s["active"]]
        check("le voisin reste actif", actives == [s2["id"]], actives)
        req("api/schedules/%s/active" % s2["id"], "POST", {"active": False})
        req("api/schedules/%s/activate" % s1["id"], "POST", {})

        # 6. migration du format 1.0 (creneau plat = entite du planning)
        con = sqlite3.connect(os.path.join(DATA, "planning.db"))
        con.execute("INSERT INTO schedules(id,entity_id,name,enabled,active,slots,entities,created,updated)"
                    " VALUES(?,?,?,1,0,?,?,?,?)",
                    ("legacy000001", SWITCH, "Ancien format",
                     json.dumps({"2-7": {"action": "on"}}), "[]", time.time(), time.time()))
        con.commit()
        con.close()
        code, lg = req("api/schedules/legacy000001")
        grp = (lg.get("schedule") or {}).get("slots", {}).get("2-7", {})
        check("migration format 1.0", grp.get(SWITCH, {}).get("action") == "on", grp)
        check("entite heritee du format 1.0", (lg.get("schedule") or {}).get("entities") == [SWITCH])

        # 7. moteur : simulation puis reel
        req("api/settings", "POST", {"engine_enabled": True, "dry_run": True})
        now = datetime.datetime.now()
        key = "%d-%d" % (now.weekday(), now.hour)
        req("api/schedules/%s/slot" % s1["id"], "POST",
            {"key": key, "entity_id": CLIM,
             "action": {"action": "climate", "hvac": "cool", "temp": 24, "fan": "2", "minute": 0}})
        mock_reset()
        code, ap = req("api/apply-now", "POST", {"entity_id": CLIM})
        check("apply-now en simulation", code == 200 and ap["dry_run"] is True, ap)
        check("simulation: zero appel HA", mock_calls() == [], mock_calls())

        req("api/settings", "POST", {"dry_run": False})
        code, ap = req("api/apply-now", "POST", {"entity_id": CLIM})
        calls = mock_calls()
        svcs = [c["service"] for c in calls]
        check("reel: hvac_mode envoye", "climate.set_hvac_mode" in svcs, svcs)
        check("reel: consigne envoyee",
              any(c["service"] == "climate.set_temperature" and c["data"].get("temperature") == 24 for c in calls), calls)
        check("reel: ventilation envoyee",
              any(c["service"] == "climate.set_fan_mode" and c["data"].get("fan_mode") == "2" for c in calls), calls)

        # 8. quart d'heure : rien avant, action au quart
        mock_reset()
        req("api/schedules/%s/slot" % s1["id"], "POST",
            {"key": "2-7", "entity_id": CLIM,
             "action": {"action": "climate", "hvac": "fan_only", "temp": None, "fan": "quiet", "minute": 30}})
        tick_script = (
            "import datetime, sys; sys.path.insert(0, %r);"
            "import engine;"
            "engine.tick(force_now=datetime.datetime(2026, 1, 7, 7, 20));"
            "print('avant')" % APP)
        p = subprocess.run([sys.executable, "-c", tick_script], env=env, capture_output=True, text=True)
        check("avant le quart: aucun appel", mock_calls() == [], (p.stderr[-300:], mock_calls()))
        tick_script = (
            "import datetime, sys; sys.path.insert(0, %r);"
            "import engine;"
            "engine.tick(force_now=datetime.datetime(2026, 1, 7, 7, 30));"
            "engine.tick(force_now=datetime.datetime(2026, 1, 7, 7, 35));"
            "print('apres')" % APP)
        p = subprocess.run([sys.executable, "-c", tick_script], env=env, capture_output=True, text=True)
        calls = mock_calls()
        svcs = [c["service"] for c in calls]
        check("au quart: mode envoye", any(c["data"].get("hvac_mode") == "fan_only" for c in calls), calls)
        check("pas de consigne en ventilation", "climate.set_temperature" not in svcs, svcs)
        check("idempotent dans le process (2 appels, pas 4)", len(calls) == 2, calls)

        # 9. planning d'une autre entite (switch) et multi-entites au moteur
        mock_reset()
        req("api/schedules/%s/slot" % s1["id"], "POST",
            {"key": "1-9", "entity_id": SWITCH, "action": {"action": "on", "minute": 0}})
        tick_script = (
            "import datetime, sys; sys.path.insert(0, %r);"
            "import engine;"
            "engine.tick(force_now=datetime.datetime(2026, 1, 6, 9, 1));"
            "print('ok')" % APP)
        subprocess.run([sys.executable, "-c", tick_script], env=env, capture_output=True, text=True)
        svcs = [c["service"] for c in mock_calls()]
        check("moteur: switch.allume depuis un planning multi-entites", "switch.turn_on" in svcs, svcs)


        # 9bis. switch par planning : le moteur obeit au switch HA
        ent = "input_boolean.planning_ha_semaine_renommee"
        check("switch cree allume pour un planning actif", mock_state(ent) == "on", mock_state(ent))
        req("api/schedules/%s/slot" % s1["id"], "POST",
            {"key": key, "entity_id": SWITCH, "action": {"action": "on", "minute": 0}})
        mock_reset()
        tick_now()
        svcs = [c["service"] for c in mock_calls()]
        check("switch on : le planning applique", "switch.turn_on" in svcs, svcs)

        req_mock("api/services/input_boolean/turn_off", {"entity_id": ent})
        mock_reset()
        tick_now()
        check("switch off : plus aucun appel du planning", mock_calls() == [], mock_calls())
        code, lg = req("api/log")
        check("journal: suspension tracee", "suspendu" in " ".join(x["message"] for x in lg["log"]))
        code, lst = req("api/schedules")
        me = [p for p in lst["schedules"] if p["id"] == s1["id"]][0]
        check("etat du switch expose par l'API", me.get("helper_state") == "off", me.get("helper_state"))
        other = [p for p in lst["schedules"] if p["id"] != s1["id"]]
        check("le switch d'un planning ne coupe pas les autres actifs",
              all(p.get("helper_state") != "off" for p in other if p.get("active")),
              [(p["name"], p.get("active"), p.get("helper_state")) for p in other])
        inactive = [p for p in other if not p.get("active") and p.get("helper_state")]
        check("un planning inactif a son switch eteint",
              all(p.get("helper_state") == "off" for p in inactive),
              [(p["name"], p.get("helper_state")) for p in inactive])

        req_mock("api/services/input_boolean/turn_on", {"entity_id": ent})
        mock_reset()
        tick_now()
        svcs = [c["service"] for c in mock_calls()]
        check("switch on : reprise immediate du creneau courant", "switch.turn_on" in svcs, svcs)

        req("api/schedules/%s/active" % s1["id"], "POST", {"active": False})
        check("desactiver le planning eteint son switch", mock_state(ent) == "off", mock_state(ent))
        req("api/schedules/%s/activate" % s1["id"], "POST", {})
        check("activer le planning rallume son switch", mock_state(ent) == "on", mock_state(ent))

        mock_setstate(ent, "unavailable")
        mock_reset()
        tick_now()
        svcs = [c["service"] for c in mock_calls()]
        check("switch indisponible : le moteur ne bloque pas", "switch.turn_on" in svcs, svcs)
        mock_setstate(ent, "on")

        # 10. ingress
        code, d = req("api/hassio_ingress/TOK/api/config", headers={"X-Ingress-Path": "/api/hassio_ingress/TOK"})
        check("ingress: api derriere prefixe", code == 200 and d["version"] == "1.4.0", code)
        r = urllib.request.Request(BASE + "api/hassio_ingress/TOK/style.css",
                                   headers={"X-Ingress-Path": "/api/hassio_ingress/TOK"})
        with urllib.request.urlopen(r) as resp:
            body = resp.read()
            check("ingress: css derriere prefixe", resp.status == 200 and b"--acc" in body, resp.status)
        r = urllib.request.Request(BASE + "api/hassio_ingress/TOK/", headers={"X-Ingress-Path": "/api/hassio_ingress/TOK"})
        with urllib.request.urlopen(r) as resp:
            html = resp.read().decode()
            check("ingress: page servie + assets relatifs",
                  resp.status == 200 and 'href="style.css"' in html and 'src="app.js"' in html)
            check("ingress: selecteur de quart d'heure present", 'id="sel-minute"' in html)
            check("ingress: liste des plannings presente", 'id="plan-list"' in html)

        # 11. suppression et erreurs
        code, _ = req("api/schedules/%s" % s2["id"], "DELETE")
        check("suppression", code == 200)
        code, _ = req("api/schedules/%s" % s2["id"])
        check("supprime = 404", code == 404)
        code, e = req("api/schedules", "POST", {})
        sch_new = e.get("schedule") or {}
        check("creation d'un planning vide acceptee", code == 200, e)
        check("planning neuf sans entite et inactif",
              sch_new.get("entities") == [] and sch_new.get("active") is False, sch_new)

        # 12. journal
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
