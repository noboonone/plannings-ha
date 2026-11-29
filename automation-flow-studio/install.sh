#!/usr/bin/env bash
# Installation d'Automation Flow Studio (conteneur Docker autonome).
# Usage :  ./install.sh          (depuis le dossier du projet)
# Fonctionne avec Docker Compose v2, l'ancien docker-compose v1,
# ou sans aucun compose (repli en `docker build` + `docker run`).
set -euo pipefail

cd "$(dirname "$0")"

IMAGE="automation-flow-studio:latest"
CONTAINER="automation-flow-studio"

if ! command -v docker >/dev/null 2>&1; then
    echo "Docker absent. Installe-le d'abord :"
    echo "  sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2"
    exit 1
fi

if [ ! -f .env ]; then
    cp env.example .env
    chmod 600 .env
    echo "[AFS] .env créé depuis env.example (mode 'file')."
fi

# .env -> variables du shell (docker compose le fait seul, pas le repli manuel).
set -a
# shellcheck disable=SC1091
. ./.env
set +a

PORT="${AFS_PORT:-8099}"
OUT_HOST="${AFS_OUTPUT_DIR_HOST:-./config}"

mkdir -p data "${OUT_HOST}"

if docker compose version >/dev/null 2>&1; then
    echo "[AFS] Docker Compose v2 détecté."
    docker compose up -d --build
    sleep 4
    docker compose ps
elif command -v docker-compose >/dev/null 2>&1; then
    echo "[AFS] Ancien 'docker-compose' (v1) détecté."
    docker-compose up -d --build
    sleep 4
    docker-compose ps
else
    echo "[AFS] Aucun 'docker compose' : repli en docker build + docker run."
    docker rm -f "${CONTAINER}" >/dev/null 2>&1 || true
    docker build -t "${IMAGE}" .
    docker run -d --name "${CONTAINER}" --restart unless-stopped \
        -p "${PORT}:8099" \
        -v "$(pwd)/data:/data" \
        -v "$(cd "${OUT_HOST}" && pwd):/config" \
        -e AFS_DEPLOY_MODE="${AFS_DEPLOY_MODE:-file}" \
        -e AFS_SYNTAX="${AFS_SYNTAX:-modern}" \
        -e AFS_HEAD_CONDITIONS="${AFS_HEAD_CONDITIONS:-false}" \
        -e AFS_OUTPUT_DIR="/config" \
        -e AFS_OUTPUT_FILE="${AFS_OUTPUT_FILE:-automations_flow_studio.yaml}" \
        -e AFS_AUTO_RELOAD="${AFS_AUTO_RELOAD:-true}" \
        -e AFS_DATA_DIR="/data" \
        -e AFS_PORT="8099" \
        -e AFS_LOG_LEVEL="${AFS_LOG_LEVEL:-info}" \
        -e AFS_AUTH_USER="${AFS_AUTH_USER:-}" \
        -e AFS_AUTH_PASSWORD="${AFS_AUTH_PASSWORD:-}" \
        -e AFS_HA_URL="${AFS_HA_URL:-}" \
        -e AFS_HA_TOKEN="${AFS_HA_TOKEN:-}" \
        "${IMAGE}"
    sleep 4
    docker ps --filter "name=${CONTAINER}"
fi

echo
if curl -s -m 5 "http://127.0.0.1:${PORT}/api/health"; then
    echo
else
    echo "Health-check indisponible (le conteneur démarre peut-être encore)."
fi
echo
echo "[AFS] Interface : http://$(hostname -I | awk '{print $1}'):${PORT}/"
if [ -n "${AFS_AUTH_USER:-}" ]; then
    echo "[AFS] Authentification activée (identifiant : ${AFS_AUTH_USER})."
fi
