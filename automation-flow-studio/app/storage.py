"""Persistance des schémas dans /data/flows."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path


def _pick_data_dir():
    candidates = [
        os.environ.get("AFS_DATA_DIR"),
        "/data",
        "/config/automation_flow_studio",
        os.path.join(os.getcwd(), "data"),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        try:
            path = Path(candidate)
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".afs_write_test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return path
        except Exception:
            continue
    raise RuntimeError("Aucun dossier de données inscriptible trouvé.")


DATA_DIR = _pick_data_dir()
FLOWS_DIR = DATA_DIR / "flows"
FLOWS_DIR.mkdir(parents=True, exist_ok=True)


def slugify(text):
    text = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(text or "")).strip("-").lower()
    return text or f"flow-{int(time.time())}"


def _path(flow_id):
    return FLOWS_DIR / f"{slugify(flow_id)}.json"


def list_flows():
    out = []
    for file in sorted(FLOWS_DIR.glob("*.json")):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            out.append({
                "id": data.get("id") or file.stem,
                "name": data.get("name") or file.stem,
                "updated": file.stat().st_mtime,
            })
        except Exception:
            continue
    return sorted(out, key=lambda f: f["name"].lower())


def get_flow(flow_id):
    file = _path(flow_id)
    if not file.exists():
        return None
    return json.loads(file.read_text(encoding="utf-8"))


def save_flow(flow):
    flow = dict(flow or {})
    flow_id = slugify(flow.get("id") or flow.get("name"))
    flow["id"] = flow_id
    _path(flow_id).write_text(
        json.dumps(flow, ensure_ascii=False, indent=2), encoding="utf-8")
    return flow


def delete_flow(flow_id):
    file = _path(flow_id)
    if file.exists():
        file.unlink()
        return True
    return False
