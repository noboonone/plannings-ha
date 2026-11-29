"""Daikin Thermostat Card — installeur.

1. copie la carte dans /config/www/ ;
2. enregistre la ressource Lovelace /local/better-daikin-thermostat.js
   si elle n'existe pas déjà (WebSocket `lovelace/resources/create`).

L'add-on n'a rien à faire tourner : `startup: once` + `boot: manual`, il
s'arrête proprement (code 0) une fois l'installation terminée.
"""
import json
import os
import shutil
import sys

from ws_client import WS

CARD = "/app/better-daikin-thermostat.js"
TARGET_DIR = "/config/www"
DEFAULT_URL = "/local/better-daikin-thermostat.js"


def log(msg):
    print(msg, flush=True)


def options():
    try:
        with open("/data/options.json", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def install_file():
    os.makedirs(TARGET_DIR, exist_ok=True)
    dst = os.path.join(TARGET_DIR, os.path.basename(CARD))
    shutil.copyfile(CARD, dst)
    with open(dst, "rb") as fh:
        size = len(fh.read())
    log("carte copiée: %s (%d octets)" % (dst, size))


def register_resource(resource_url):
    token = os.environ.get("SUPERVISOR_TOKEN") or os.environ.get("HASSIO_TOKEN")
    if not token:
        raise RuntimeError("SUPERVISOR_TOKEN absent (homeassistant_api: true ?)")
    with WS("ws://supervisor/core/websocket", token) as ws:
        items = ws.call("lovelace/resources/list")
        known = [i.get("url", "").split("?")[0] for i in (items or [])]
        if resource_url in known:
            log("ressource déjà enregistrée: %s" % resource_url)
            return
        ws.call("lovelace/resources/create", res_type="module", url=resource_url)
        log("ressource Lovelace enregistrée: %s" % resource_url)


def main():
    log("Daikin Thermostat Card — installation")
    try:
        install_file()
    except Exception as exc:  # noqa: BLE001
        log("ERREUR copie: %s" % exc)
        return 1
    url = (options().get("resource_url") or DEFAULT_URL).strip() or DEFAULT_URL
    try:
        register_resource(url)
    except Exception as exc:  # noqa: BLE001
        log("AVERTISSEMENT ressource non enregistrée (%s)" % exc)
        log("À faire à la main: Paramètres → Tableaux de bord → Ressources → %s (module JavaScript)" % url)
    log("terminé — la carte 'custom:better-daikin-thermostat' est disponible après rechargement du navigateur")
    return 0


if __name__ == "__main__":
    sys.exit(main())
