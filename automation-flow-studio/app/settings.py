"""Réglages persistants (compte + connexion Home Assistant).

Stockés dans ``<AFS_DATA_DIR>/settings.json`` (droits 600, donc l'équivalent
du .env en niveau de protection, mais modifiable depuis l'interface).

Priorité : les variables d'environnement (AFS_AUTH_USER / AFS_AUTH_PASSWORD,
AFS_HA_URL / AFS_HA_TOKEN, SUPERVISOR_TOKEN) gardent la main si elles sont
posées — un déploiement existant ne change pas de comportement. Sinon les
valeurs viennent de settings.json.

Aucune valeur secrète n'est jamais renvoyée par l'API : le jeton HA n'est
exposé qu'en « posé / non posé », le mot de passe seulement haché.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
from pathlib import Path

from . import storage

PBKDF2_ROUNDS = 200_000
FILENAME = "settings.json"


def _settings_path() -> Path:
    override = (os.environ.get("AFS_SETTINGS_FILE") or "").strip()
    if override:
        return Path(override)
    return Path(storage.DATA_DIR) / FILENAME


SETTINGS_FILE = _settings_path()


# --------------------------------------------------------------------------
# lecture / écriture
# --------------------------------------------------------------------------
def read() -> dict:
    if not SETTINGS_FILE.exists():
        return {}
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception as exc:  # fichier corrompu : on repart à vide
        logging.warning("settings.json illisible (%s)", exc)
        return {}
    return data if isinstance(data, dict) else {}


def write(data: dict) -> None:
    """Écriture atomique en 600 : jamais de fichier intermédiaire lisible."""
    data = dict(data or {})
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_FILE.with_name(SETTINGS_FILE.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(SETTINGS_FILE)


def update(**values) -> dict:
    data = read()
    for key, value in values.items():
        data[key] = value
    write(data)
    return data


# --------------------------------------------------------------------------
# mot de passe
# --------------------------------------------------------------------------
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", str(password).encode("utf-8"), bytes.fromhex(salt), PBKDF2_ROUNDS
    )
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, rounds, salt, expected = str(encoded).split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", str(password).encode("utf-8"), bytes.fromhex(salt), int(rounds)
        )
    except Exception:
        return False
    return hmac.compare_digest(digest.hex(), expected)


# --------------------------------------------------------------------------
# compte (identifiant + mot de passe)
# --------------------------------------------------------------------------
def env_credentials():
    return (
        (os.environ.get("AFS_AUTH_USER") or "").strip(),
        os.environ.get("AFS_AUTH_PASSWORD") or "",
    )


def account():
    """(identifiant, source, vérificateur|None) — env prioritaire."""
    env_user, env_password = env_credentials()
    if env_user and env_password:
        return env_user, "env", ("plain", env_password)
    data = read()
    stored_user = str(data.get("auth_user") or "").strip()
    stored_hash = str(data.get("auth_password_hash") or "")
    if stored_user and stored_hash:
        return stored_user, FILENAME, ("hash", stored_hash)
    return "", "none", None


def configured() -> bool:
    return bool(account()[0])


def managed_by_env() -> bool:
    env_user, env_password = env_credentials()
    return bool(env_user and env_password)


def check_credentials(user, password) -> bool:
    name, _source, verifier = account()
    if not name or verifier is None:
        return False
    if not hmac.compare_digest(str(user or ""), name):
        return False
    kind, value = verifier
    if kind == "plain":
        return hmac.compare_digest(str(password or ""), value)
    return verify_password(str(password or ""), value)


def set_account(user, password) -> None:
    update(auth_user=str(user).strip(), auth_password_hash=hash_password(password))


# --------------------------------------------------------------------------
# connexion Home Assistant
# --------------------------------------------------------------------------
SUPERVISOR_URL = "http://supervisor/core/api"


def supervisor_token() -> str:
    """Jeton injecté par le Supervisor quand l'app tourne en add-on."""
    return (os.environ.get("SUPERVISOR_TOKEN")
            or os.environ.get("HASSIO_TOKEN")
            or "").strip()


def supervisor_mode() -> bool:
    """Vrai dans l'add-on : URL et jeton viennent du Supervisor."""
    return bool(supervisor_token())


def env_ha():
    url = (os.environ.get("AFS_HA_URL") or "").strip()
    token = supervisor_token() or (os.environ.get("AFS_HA_TOKEN") or "").strip()
    return url, token


def ha_config():
    """(url, token, sources) — env champ par champ, sinon settings.json.

    En add-on, la paire URL/jeton vient du Supervisor et n'est JAMAIS lue dans
    settings.json : un jeton Supervisor associé à une URL LAN ou publique
    répond 401 sur toutes les routes, et un jeton longue durée n'a aucune
    raison d'être stocké quand l'add-on peut s'authentifier tout seul.
    """
    if supervisor_mode():
        return SUPERVISOR_URL, supervisor_token(), {"url": "supervisor", "token": "supervisor"}
    env_url, env_token = env_ha()
    data = read()
    stored_url = str(data.get("ha_url") or "").strip()
    stored_token = str(data.get("ha_token") or "").strip()
    url = env_url or stored_url
    token = env_token or stored_token
    sources = {
        "url": "env" if env_url else ("settings.json" if stored_url else "none"),
        "token": "env" if env_token else ("settings.json" if stored_token else "none"),
    }
    return url, token, sources


def set_ha(url=None, token=None, replace_token=True) -> None:
    data = read()
    if url is not None:
        data["ha_url"] = str(url).strip()
    if replace_token and token is not None:
        data["ha_token"] = str(token).strip()
    write(data)


# --------------------------------------------------------------------------
# clé de signature des cookies de session
# --------------------------------------------------------------------------
def session_secret() -> str:
    data = read()
    secret = str(data.get("session_secret") or "")
    if secret:
        return secret
    secret = secrets.token_hex(32)
    update(session_secret=secret)
    return secret


def snapshot():
    """Vue sans secret, pour l'API."""
    user, source, _verifier = account()
    url, token, sources = ha_config()
    return {
        "user": user,
        "auth_source": source,
        "auth_managed_by_env": managed_by_env(),
        "ha_url": url,
        "ha_token_set": bool(token),
        "ha_sources": sources,
        "supervisor_mode": supervisor_mode(),
        "settings_file": str(SETTINGS_FILE),
        "configured": bool(user),
    }
