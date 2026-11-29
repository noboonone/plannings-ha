#!/usr/bin/env bash
set -euo pipefail

OPTIONS="/data/options.json"

if [ -f "${OPTIONS}" ]; then
    export AFS_LOG_LEVEL="$(jq -r '.log_level      // "info"'  "${OPTIONS}")"
    export AFS_SYNTAX="$(jq -r '.syntax            // "modern"' "${OPTIONS}")"
    export AFS_HEAD_CONDITIONS="$(jq -r '.head_conditions // false' "${OPTIONS}")"
    export AFS_DEPLOY_MODE="$(jq -r '.deploy_mode   // "api"'   "${OPTIONS}")"
    export AFS_OUTPUT_FILE="$(jq -r '.output_file   // "automations_flow_studio.yaml"' "${OPTIONS}")"
    export AFS_OUTPUT_DIR="$(jq -r '.output_dir     // "/config"' "${OPTIONS}")"
    export AFS_AUTO_RELOAD="$(jq -r '.auto_reload   // true'    "${OPTIONS}")"
    export AFS_AUTH_USER="$(jq -r '.auth_user       // ""'      "${OPTIONS}")"
    export AFS_AUTH_PASSWORD="$(jq -r '.auth_password // ""'    "${OPTIONS}")"
    export AFS_DATA_DIR="/data"
else
    : "${AFS_LOG_LEVEL:=info}"
    : "${AFS_SYNTAX:=modern}"
    : "${AFS_HEAD_CONDITIONS:=false}"
    : "${AFS_DEPLOY_MODE:=api}"
    : "${AFS_OUTPUT_FILE:=automations_flow_studio.yaml}"
    : "${AFS_OUTPUT_DIR:=/config}"
    : "${AFS_AUTO_RELOAD:=true}"
    : "${AFS_AUTH_USER:=}"
    : "${AFS_AUTH_PASSWORD:=}"
    : "${AFS_DATA_DIR:=/data}"
fi

mkdir -p "${AFS_DATA_DIR}/flows" 2>/dev/null || true
mkdir -p "${AFS_OUTPUT_DIR}" 2>/dev/null || true

echo "[AFS] Démarrage sur le port ${AFS_PORT:-8099} (mode=${AFS_DEPLOY_MODE})"
exec python3 -m app.main
