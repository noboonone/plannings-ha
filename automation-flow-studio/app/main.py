"""Automation Flow Studio — serveur Flask (add-on HA + conteneur Docker)."""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import timedelta
from urllib.parse import quote

import yaml
from flask import (Flask, jsonify, redirect, request, send_from_directory,
                   session)

from . import settings as app_settings
from . import storage
from .compiler import Compiler, FlowError, dump_yaml
from .ha import HomeAssistant, probe
from .parser import ParseError, yaml_to_flow

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# web/ vit sous app/ (en conteneur : /app/app/main.py -> /app/app/web)
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
VERSION = "1.0.7"


def load_options():
    options = {
        "log_level": os.environ.get("AFS_LOG_LEVEL", "info"),
        "syntax": os.environ.get("AFS_SYNTAX", "modern"),
        "head_conditions": os.environ.get("AFS_HEAD_CONDITIONS", "false") == "true",
        "deploy_mode": os.environ.get("AFS_DEPLOY_MODE", "api"),
        "output_file": os.environ.get("AFS_OUTPUT_FILE", "automations_flow_studio.yaml"),
        "output_dir": os.environ.get("AFS_OUTPUT_DIR", "/config"),
        "auto_reload": os.environ.get("AFS_AUTO_RELOAD", "true") == "true",
        "auth_user": os.environ.get("AFS_AUTH_USER", ""),
        "auth_password": os.environ.get("AFS_AUTH_PASSWORD", ""),
    }
    path = "/data/options.json"
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as handle:
                options.update(json.load(handle))
        except Exception:
            logging.warning("options.json illisible, valeurs par défaut utilisées")
    return options


OPTIONS = load_options()
logging.basicConfig(
    level=getattr(logging, str(OPTIONS.get("log_level", "info")).upper(), logging.INFO),
    format="[%(asctime)s] %(levelname)s %(message)s",
)

app = Flask(__name__, static_folder=None)
app.secret_key = app_settings.session_secret()
app.config.update(
    SESSION_COOKIE_NAME="afs_session",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
)
ha = HomeAssistant()

# --- correctif ingress (patch local) -----------------------------------------
class _IngressMiddleware:
    """Remet le prefixe ingress du Supervisor dans les URL absolues."""

    def __init__(self, wsgi_app):
        self._wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        prefix = (environ.get("HTTP_X_INGRESS_PATH")
                  or environ.get("HTTP_X_FORWARDED_PREFIX") or "").rstrip("/")
        if prefix:
            path = environ.get("PATH_INFO") or ""
            if path == prefix or path.startswith(prefix + "/"):
                environ["PATH_INFO"] = path[len(prefix):] or "/"
            environ["SCRIPT_NAME"] = prefix

        def _start(status, headers, exc_info=None):
            if prefix:
                fixed = []
                for name, value in headers:
                    if (name.lower() == "location" and value.startswith("/")
                            and value != prefix
                            and not value.startswith(prefix + "/")):
                        value = prefix + value
                    fixed.append((name, value))
                headers = fixed
            return start_response(status, headers, exc_info)

        return self._wsgi_app(environ, _start)


app.wsgi_app = _IngressMiddleware(app.wsgi_app)
# --- fin correctif ingress ---------------------------------------------------

#: pages et points d'entrée accessibles sans être connecté
OPEN_PATHS = {
    "/api/health",
    "/api/mode",
    "/api/session",
    "/api/setup",
    "/api/login",
    "/api/logout",
    "/login",
    "/setup",
    "/style.css",
    "/favicon.ico",
}


def _session_user():
    return str(session.get("afs_user") or "")


@app.before_request
def _require_auth():
    """Garde d'accès : installation puis page de connexion (cookie de session).

    - aucun compte configuré → tout mène à l'écran d'installation ;
    - compte configuré et pas de session → page de connexion pour les pages,
      401 JSON pour /api/* (le JavaScript de l'éditeur redirige alors) ;
    - /api/health reste ouvert (watchdog) et /style.css aussi (pages d'auth).
    """
    path = request.path
    if path in OPEN_PATHS:
        return None

    if not app_settings.configured():
        if path.startswith("/api/"):
            return jsonify({
                "ok": False,
                "error": "Installation requise : créez le compte sur /setup.",
                "setup_required": True,
            }), 401
        return redirect("/setup")

    if _session_user():
        return None

    if path.startswith("/api/"):
        return jsonify({
            "ok": False,
            "error": "Authentification requise.",
            "login_required": True,
        }), 401
    return redirect("/login?next=" + quote(path, safe=""))


def fail(message, code=400, **extra):
    payload = {"ok": False, "error": str(message)}
    payload.update(extra)
    return jsonify(payload), code


# --------------------------------------------------------------------------
# Statique
# --------------------------------------------------------------------------
@app.get("/")
@app.get("/index.html")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.get("/<path:filename>")
def static_files(filename):
    return send_from_directory(WEB_DIR, filename)


# --------------------------------------------------------------------------
# Installation, connexion, réglages
# --------------------------------------------------------------------------
def _next_target(default="/"):
    target = request.values.get("next") or default
    if not target.startswith("/") or target.startswith("//"):
        target = default
    root = (request.environ.get("SCRIPT_NAME") or "").rstrip("/")
    if root and not target.startswith(root + "/"):
        target = root + target
    return target


@app.get("/api/mode")
def mode():
    """Mode de déploiement, lisible sans session (écran /setup)."""
    return jsonify({
        "ok": True,
        "version": VERSION,
        "supervisor_mode": app_settings.supervisor_mode(),
    })


@app.get("/setup")
def setup_page():
    """Écran d'installation : accessible seulement tant qu'aucun compte n'existe."""
    if app_settings.configured():
        return (
            "<!doctype html><meta charset='utf-8'>"
            "<title>Flow Studio</title>"
            "<body style='font-family:sans-serif;padding:2rem'>"
            "<h1>Installation déjà faite</h1>"
            "<p>Un compte existe : l'écran d'installation est verrouillé. "
            "Passez par la page de connexion.</p>"
            "<p><a href='login'>Se connecter</a></p>",
            403,
        )
    return send_from_directory(WEB_DIR, "setup.html")


@app.get("/login")
def login_page():
    if not app_settings.configured():
        return redirect("/setup")
    return send_from_directory(WEB_DIR, "login.html")


@app.get("/api/session")
def session_state():
    configured = app_settings.configured()
    return jsonify({
        "ok": True,
        "configured": configured,
        "authenticated": configured and bool(_session_user()),
        "user": _session_user(),
        "setup_required": not configured,
    })


@app.post("/api/setup")
def setup_submit():
    """Crée le compte (une seule fois) et teste la connexion HA."""
    if app_settings.configured():
        return fail("Un compte existe déjà : l'écran d'installation est verrouillé.", 403)

    body = request.get_json(silent=True) or {}
    user = str(body.get("user") or "").strip()
    password = str(body.get("password") or "")
    confirm = str(body.get("password_confirm") or password)
    ha_url = str(body.get("ha_url") or "").strip()
    ha_token = str(body.get("ha_token") or "").strip()
    force = bool(body.get("force"))
    if app_settings.supervisor_mode():
        # add-on : rien à saisir, le Supervisor fournit l'URL et le jeton
        ha_url = ha_token = ""

    if len(user) < 3:
        return fail("Identifiant trop court (3 caractères minimum).")
    if len(password) < 8:
        return fail("Mot de passe trop court (8 caractères minimum).")
    if password != confirm:
        return fail("Les deux mots de passe ne correspondent pas.")
    if bool(ha_url) != bool(ha_token):
        return fail("Renseignez l'URL ET le jeton Home Assistant, ou laissez les deux vides.")

    ha_check = None
    if ha_url and ha_token:
        ok, message = probe(ha_url, ha_token)
        ha_check = {"ok": ok, "message": message}
        if not ok and not force:
            return jsonify({
                "ok": False,
                "error": message,
                "can_force": True,
                "ha_check": ha_check,
            })

    app_settings.set_account(user, password)
    if ha_url and ha_token:
        app_settings.set_ha(ha_url, ha_token)
    session.permanent = True
    session["afs_user"] = user
    logging.info("compte créé (%s) — connexion HA %s", user,
                 "testée" if ha_check else "non configurée")
    return jsonify({"ok": True, "user": user, "ha_check": ha_check})


@app.post("/api/login")
def login_submit():
    body = request.get_json(silent=True) or {}
    user = str(body.get("user") or "")
    password = str(body.get("password") or "")
    if not app_settings.configured():
        return fail("Aucun compte configuré : passez par l'écran d'installation.", 403)
    if not app_settings.check_credentials(user, password):
        logging.warning("connexion refusée pour %r", user)
        return fail("Identifiant ou mot de passe incorrect.", 401)
    session.permanent = True
    session["afs_user"] = user
    return jsonify({"ok": True, "user": user, "next": _next_target()})


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/settings")
def settings_get():
    data = app_settings.snapshot()
    data["ok"] = True
    data["env_locked"] = {
        "auth": data["auth_managed_by_env"],
        "ha_url": data["ha_sources"]["url"] == "env",
        "ha_token": data["ha_sources"]["token"] == "env",
    }
    data["auth_mode"] = "session"
    return jsonify(data)


@app.post("/api/settings/test")
def settings_test():
    """Teste une connexion HA (valeurs fournies, sinon celles en vigueur)."""
    body = request.get_json(silent=True) or {}
    url = str(body.get("ha_url") or "").strip()
    token = str(body.get("ha_token") or "").strip()
    current_url, current_token, _sources = app_settings.ha_config()
    if app_settings.supervisor_mode():
        url, token = "", ""   # add-on : la paire vient du Supervisor
    ok, message = probe(url or current_url, token or current_token)
    return jsonify({"ok": ok, "message": message})


@app.post("/api/settings")
def settings_update():
    """Écran « Réglages » : compte, URL et jeton Home Assistant."""
    body = request.get_json(silent=True) or {}
    warnings = []

    # --- compte ---------------------------------------------------------
    current_user, _source, _verifier = app_settings.account()
    new_user = str(body.get("user") or "").strip()
    current_password = str(body.get("current_password") or "")
    new_password = str(body.get("new_password") or "")
    confirm = str(body.get("new_password_confirm") or new_password)
    account_change = bool(new_password) or (new_user and new_user != current_user)

    if account_change:
        if app_settings.managed_by_env():
            return fail("L'identifiant et le mot de passe viennent des variables "
                        "d'environnement (AFS_AUTH_USER / AFS_AUTH_PASSWORD) : ils ne "
                        "se modifient pas depuis l'interface.", 409)
        if not app_settings.check_credentials(current_user, current_password):
            return fail("Mot de passe actuel incorrect.", 403)
        target_user = new_user or current_user
        if len(target_user) < 3:
            return fail("Identifiant trop court (3 caractères minimum).")
        if new_password:
            if len(new_password) < 8:
                return fail("Nouveau mot de passe trop court (8 caractères minimum).")
            if new_password != confirm:
                return fail("Les deux mots de passe ne correspondent pas.")
            app_settings.set_account(target_user, new_password)
        else:
            app_settings.update(auth_user=target_user)
        session["afs_user"] = target_user
        logging.info("compte mis à jour (%s)", target_user)

    # --- connexion Home Assistant --------------------------------------
    ha_check = None
    if app_settings.supervisor_mode():
        if body.get("ha_url") is not None or body.get("ha_token") is not None:
            warnings.append("Add-on : la connexion Home Assistant est fournie par le "
                            "Supervisor (http://supervisor/core/api) — aucune URL ni "
                            "jeton à saisir.")
    elif body.get("ha_url") is not None or body.get("ha_token") is not None:
        current_url, current_token, sources = app_settings.ha_config()
        target_url = str(body.get("ha_url") or "").strip() or current_url
        target_token = str(body.get("ha_token") or "").strip() or current_token
        if not target_url or not target_token:
            return fail("URL et jeton Home Assistant sont nécessaires tous les deux.")
        ok, message = probe(target_url, target_token)
        ha_check = {"ok": ok, "message": message}
        if not ok and not bool(body.get("force")):
            return jsonify({
                "ok": False,
                "error": message,
                "can_force": True,
                "ha_check": ha_check,
            })
        app_settings.set_ha(target_url, target_token)
        if sources["url"] == "env" or sources["token"] == "env":
            warnings.append("La connexion Home Assistant est pilotée par "
                            "l'environnement (AFS_HA_URL / AFS_HA_TOKEN) : les "
                            "valeurs enregistrées ici ne sont pas utilisées tant "
                            "que ces variables existent.")
        logging.info("connexion HA mise à jour (%s)", "testée" if ha_check else "non testée")

    payload = app_settings.snapshot()
    payload["ok"] = True
    payload["warnings"] = warnings
    payload["ha_check"] = ha_check
    payload["env_locked"] = {
        "auth": payload["auth_managed_by_env"],
        "ha_url": payload["ha_sources"]["url"] == "env",
        "ha_token": payload["ha_sources"]["token"] == "env",
    }
    return jsonify(payload)


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return jsonify({"ok": True, "version": VERSION})


@app.get("/api/config")
def config():
    return jsonify({
        "ok": True,
        "version": VERSION,
        "options": {k: v for k, v in OPTIONS.items() if k != "auth_password"},
        "auth_required": app_settings.configured(),
        "auth_mode": "session",
        "user": _session_user(),
        "setup_required": not app_settings.configured(),
        "supervisor_mode": app_settings.supervisor_mode(),
        "ha_available": ha.available,
        "data_dir": str(storage.DATA_DIR),
    })


@app.get("/api/entities")
def entities():
    try:
        states = ha.states()
    except Exception as exc:
        return fail(f"Entités indisponibles : {exc}", 502)
    items = []
    for state in states:
        entity_id = state.get("entity_id", "")
        attrs = state.get("attributes") or {}
        items.append({
            "entity_id": entity_id,
            "name": attrs.get("friendly_name") or entity_id,
            "state": state.get("state"),
        })
    items.sort(key=lambda e: e["entity_id"])
    return jsonify({"ok": True, "entities": items})


@app.get("/api/services")
def services():
    try:
        domains = ha.services()
    except Exception as exc:
        return fail(f"Services indisponibles : {exc}", 502)
    items = []
    for domain in domains:
        name = domain.get("domain")
        for service in (domain.get("services") or {}):
            items.append(f"{name}.{service}")
    items.sort()
    return jsonify({"ok": True, "services": items})


# --- lecture des automatisations de HA -------------------------------------
@app.get("/api/ha/automations")
def ha_automations():
    if not ha.available:
        return fail("API Home Assistant indisponible : renseignez l'URL et le "
                    "jeton dans « Réglages » (ou AFS_HA_TOKEN).", 502)
    try:
        items = ha.automations()
    except Exception as exc:
        return fail(f"Lecture des automatisations impossible : {exc}", 502)
    return jsonify({"ok": True, "count": len(items), "automations": items})


@app.get("/api/ha/automations/<automation_id>")
def ha_automation_get(automation_id):
    if not ha.available:
        return fail("API Home Assistant indisponible : renseignez l'URL et le "
                    "jeton dans « Réglages » (ou AFS_HA_TOKEN).", 502)
    try:
        config = ha.automation_config(automation_id)
    except Exception as exc:
        return fail(f"Automatisation « {automation_id} » illisible via l'API : {exc}", 502)
    if not isinstance(config, dict):
        return fail(f"Automatisation « {automation_id} » : configuration vide "
                    "ou illisible (entité orpheline ?)", 404)

    text = dump_yaml(config)
    payload = {"ok": True, "id": automation_id, "yaml": text, "flow": None,
               "count": 0, "warning": None}
    try:
        flow, count = yaml_to_flow(text, 0)
    except (ParseError, FlowError) as exc:
        payload["warning"] = (f"Graphe non reconstruit ({exc}). Le YAML est "
                              "disponible dans l'onglet YAML.")
        return jsonify(payload)

    payload["flow"] = flow
    payload["count"] = count
    return jsonify(payload)


# --- schémas ---------------------------------------------------------------
@app.get("/api/flows")
def flows_list():
    return jsonify({"ok": True, "flows": storage.list_flows()})


@app.get("/api/flows/<flow_id>")
def flows_get(flow_id):
    flow = storage.get_flow(flow_id)
    if not flow:
        return fail("Schéma introuvable", 404)
    return jsonify({"ok": True, "flow": flow})


@app.post("/api/flows")
def flows_save():
    body = request.get_json(silent=True) or {}
    flow = body.get("flow")
    if not flow:
        return fail("Aucun schéma fourni")
    try:
        saved = storage.save_flow(flow)
    except Exception as exc:
        return fail(f"Enregistrement impossible : {exc}", 500)
    return jsonify({"ok": True, "flow": saved})


@app.delete("/api/flows/<flow_id>")
def flows_delete(flow_id):
    return jsonify({"ok": storage.delete_flow(flow_id)})


# --- compilation -----------------------------------------------------------
@app.post("/api/compile")
def compile_route():
    body = request.get_json(silent=True) or {}
    flow = body.get("flow")
    if not flow:
        return fail("Aucun schéma fourni")
    options = dict(OPTIONS)
    options.update(body.get("options") or {})
    try:
        compiler = Compiler(flow, options)
        automation = compiler.compile()
        text = dump_yaml(automation)
    except FlowError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 200
    return jsonify({
        "ok": True,
        "yaml": text,
        "automation": automation,
        "warnings": compiler.warnings,
    })


@app.post("/api/parse")
def parse_route():
    body = request.get_json(silent=True) or {}
    text = body.get("yaml") or ""
    try:
        flow, count = yaml_to_flow(text, int(body.get("index") or 0))
    except (ParseError, FlowError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 200
    return jsonify({"ok": True, "flow": flow, "count": count})


# --- déploiement -----------------------------------------------------------
def _write_file_mode(automation):
    output_dir = str(OPTIONS.get("output_dir") or "/config")
    target = os.path.join(output_dir, OPTIONS["output_file"])
    existing = []
    created = False
    if os.path.exists(target):
        try:
            with open(target, encoding="utf-8") as handle:
                loaded = yaml.safe_load(handle) or []
            if isinstance(loaded, dict):
                loaded = [loaded]
            existing = [a for a in loaded if isinstance(a, dict)]
        except Exception:
            existing = []
    else:
        created = True

    replaced = False
    for index, item in enumerate(existing):
        if item.get("id") == automation.get("id"):
            existing[index] = automation
            replaced = True
            break
    if not replaced:
        existing.append(automation)

    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write(dump_yaml(existing))
        handle.write("\n")
    return target, created


@app.post("/api/deploy")
def deploy():
    body = request.get_json(silent=True) or {}
    flow = body.get("flow")
    if not flow:
        return fail("Aucun schéma fourni")

    options = dict(OPTIONS)
    options.update(body.get("options") or {})
    mode = body.get("mode") or options.get("deploy_mode", "api")

    try:
        compiler = Compiler(flow, options)
        automation = compiler.compile()
        text = dump_yaml(automation)
    except FlowError as exc:
        return fail(str(exc))

    if mode == "api":
        if not ha.available:
            return fail("Mode API impossible : aucun jeton Home Assistant. "
                        "Renseignez l'URL et le jeton dans « Réglages », "
                        "ou basculez en mode « fichier ».")
        try:
            ha.save_automation(automation["id"], automation)
            if options.get("auto_reload"):
                ha.reload_automations()
        except Exception as exc:
            return fail(f"Échec du déploiement via l'API : {exc}", 502)
        return jsonify({
            "ok": True,
            "mode": "api",
            "yaml": text,
            "warnings": compiler.warnings,
            "message": f"Automatisation « {automation['alias']} » enregistrée "
                       f"via l'API (id : {automation['id']}).",
        })

    try:
        target, created = _write_file_mode(automation)
    except Exception as exc:
        return fail(f"Écriture impossible dans {OPTIONS['output_file']} : {exc}", 500)

    reloaded = False
    if options.get("auto_reload") and ha.available:
        try:
            ha.reload_automations()
            reloaded = True
        except Exception:
            reloaded = False

    message = f"Automatisation écrite dans {target}."
    if created:
        message += (f"\nAjoutez cette ligne dans configuration.yaml :\n"
                    f"automation manual: !include {OPTIONS['output_file']}")
    if not reloaded:
        message += "\nRechargez les automatisations depuis HA (Outils de développement → YAML)."

    return jsonify({
        "ok": True,
        "mode": "file",
        "yaml": text,
        "warnings": compiler.warnings,
        "target": target,
        "message": message,
    })


if __name__ == "__main__":
    port = int(os.environ.get("AFS_PORT", "8099"))
    logging.info("Automation Flow Studio v%s — port %s", VERSION, port)
    app.run(host="0.0.0.0", port=port, threaded=True)
