#!/usr/bin/env bash
set -euo pipefail

# Zero-downtime blue-green backend rollout for split Edge/Backend architecture.
# Usage: ./docker/blue-green-deploy.sh <immutable_app_image_tag> [worker_replicas]

readonly NEW_IMAGE="${1:?Usage: $0 <app_image_tag> [worker_replicas]}"
readonly WORKER_SCALE="${2:-5}"
readonly PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

readonly -a COMPOSE=(
    docker compose
    -f "$PROJECT_DIR/compose.yaml"
    -f "$PROJECT_DIR/compose.backend.yaml"
    -f "$PROJECT_DIR/compose.blue-green.yaml"
)

if ! [[ "$WORKER_SCALE" =~ ^[1-9][0-9]*$ ]]; then
    echo "ERROR: worker_replicas must be a positive integer." >&2
    exit 1
fi
if ! docker image inspect "$NEW_IMAGE" >/dev/null 2>&1; then
    echo "ERROR: Docker image '$NEW_IMAGE' not found locally." >&2
    exit 1
fi

persist_image() {
    python3 - "$PROJECT_DIR/.env" "$NEW_IMAGE" <<'PY'
import os, pathlib, sys, tempfile
env_path = pathlib.Path(sys.argv[1]).resolve(strict=True)
changes = {
    "APP_IMAGE": sys.argv[2],
    "COMPOSE_FILE": "compose.yaml:compose.backend.yaml:compose.blue-green.yaml",
}
out = []
found = set()
for line in env_path.read_text(encoding="utf-8").splitlines():
    key, sep, _ = line.partition("=")
    if sep and key in changes:
        found.add(key)
        line = f"{key}={changes[key]}"
    out.append(line)
out.extend(f"{key}={val}" for key, val in changes.items() if key not in found)
tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=env_path.parent, delete=False)
try:
    with tmp:
        tmp.write("\n".join(out) + "\n")
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, env_path)
finally:
    pathlib.Path(tmp.name).unlink(missing_ok=True)
PY
}

wait_slot_ready() {
    local service="$1"
    local attempts="${2:-45}"
    for _ in $(seq 1 "$attempts"); do
        if "${COMPOSE[@]}" --profile blue-green exec -T "$service" python /app/docker/healthcheck.py >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done
    echo "ERROR: Service '$service' did not pass healthcheck within ${attempts}s." >&2
    return 1
}

drain_slot() {
    local service="$1"
    for _ in $(seq 1 30); do
        if "${COMPOSE[@]}" --profile blue-green exec -T "$service" python /app/docker/healthcheck.py drain >/dev/null 2>&1; then
            return 0
        fi
        sleep 2
    done
    echo "ERROR: Drain timed out on '$service'; leaving both slots running. Check pending logins before stopping either slot." >&2
    return 1
}

verify_gateway() {
    local service="$1" asset expected actual
    # Both deferred scripts must belong to the new slot before draining the old one.
    for asset in app.js message-delivery.js; do
        expected=$("${COMPOSE[@]}" --profile blue-green exec -T "$service" sha256sum "/app/bbw_web/static/$asset")
        actual=$("${COMPOSE[@]}" exec -T backend-gateway sh -ec '
            wget -q -T 8 -t 1 -O /dev/null http://127.0.0.1:8000/readyz
            wget -q -T 8 -t 1 -O - "http://127.0.0.1:8000/static/$1" | sha256sum' sh "$asset")
        if [[ -z "$expected" || "${expected%% *}" != "${actual%% *}" ]]; then
            echo "ERROR: Gateway is not serving the expected $asset for '$service'; refusing to drain." >&2
            return 1
        fi
        echo "Gateway ready: $service $asset=${expected%% *}"
    done
}

reload_gateway() {
    local active="$1"
    local standby="${2:-}"
    local upstreams="$active"
    if [[ -n "$standby" ]]; then
        upstreams="$active $standby"
    fi
    # A Git checkout replaces the file, but a running single-file bind mount
    # may still point at its old inode. Read the host version for both commands.
    local config="$PROJECT_DIR/docker/Caddyfile.backend"
    "${COMPOSE[@]}" exec -T \
        -e "BACKEND_UPSTREAMS=$upstreams" \
        backend-gateway caddy validate --config - --adapter caddyfile < "$config" >/dev/null
    "${COMPOSE[@]}" exec -T \
        -e "BACKEND_UPSTREAMS=$upstreams" \
        backend-gateway caddy reload --address unix//tmp/caddy-admin.sock --config - --adapter caddyfile < "$config" >/dev/null
    verify_gateway "${active%:*}"
}

echo "[1/7] Validating compose config for APP_IMAGE=$NEW_IMAGE"
# Leave the persisted image untouched on migration or green start failure.
export APP_IMAGE="$NEW_IMAGE"
"${COMPOSE[@]}" config --quiet

echo "[2/7] Running forward-compatible database migrations"
"${COMPOSE[@]}" up --no-deps --no-build --force-recreate --abort-on-container-exit --exit-code-from migrate migrate </dev/null

echo "[3/7] Starting and warming green slot (app-green) while blue slot serves live traffic"
"${COMPOSE[@]}" --profile blue-green up -d --no-deps --no-build app-green
wait_slot_ready app-green 60

gateway=$("${COMPOSE[@]}" ps --status running -q backend-gateway)
if [[ -z "$gateway" ]]; then
    echo "[4/7] Initial bootstrap: handing port :18000 from legacy direct app binding to backend-gateway -> warm app-green"
    drain_slot app
    "${COMPOSE[@]}" stop -t 30 app
    "${COMPOSE[@]}" up -d --no-deps --no-build backend-gateway
    for _ in $(seq 1 25); do
        if "${COMPOSE[@]}" exec -T backend-gateway test -S /tmp/caddy-admin.sock 2>/dev/null; then
            break
        fi
        sleep 0.1
    done
    reload_gateway "app-green:8000" "app:8000"
    persist_image
else
    echo "[4/7] Zero-drop hot reload: switching backend-gateway active upstream to app-green:8000"
    reload_gateway "app-green:8000" "app:8000"
    persist_image
    drain_slot app
fi
"${COMPOSE[@]}" up -d --no-deps --no-build --force-recreate app

echo "[5/7] Waiting for upgraded blue slot (app) to pass readiness check"
wait_slot_ready app 60

echo "[6/7] Zero-drop hot reload: switching backend-gateway active upstream back to app:8000 and draining app-green"
reload_gateway "app:8000" ""
drain_slot app-green
sleep 2
"${COMPOSE[@]}" --profile blue-green stop -t 30 app-green

echo "[7/7] Rolling background workers without dropping queue consumers"
workers=$("${COMPOSE[@]}" ps --status running -q worker)
existing_workers=()
if [[ -n "$workers" ]]; then
    mapfile -t existing_workers <<< "$workers"
fi
if (( ${#existing_workers[@]} > 0 && ${#existing_workers[@]} <= WORKER_SCALE )); then
    # Bring up one extra consumer before each stop. Never select a worker
    # created by this release for removal, even if Compose reuses its name.
    new_scale=$(( WORKER_SCALE + 1 ))
    for old_w in "${existing_workers[@]}"; do
        "${COMPOSE[@]}" up -d --no-deps --no-build --no-recreate --scale "worker=$new_scale" worker
        sleep 3
        running=$("${COMPOSE[@]}" ps --status running -q worker | wc -l)
        if (( running < new_scale )); then
            echo "ERROR: Replacement worker did not start; keeping existing consumers." >&2
            exit 1
        fi
        docker stop -t 60 "$old_w" >/dev/null
        docker rm "$old_w" >/dev/null
    done
else
    "${COMPOSE[@]}" up -d --no-deps --no-build --scale "worker=$WORKER_SCALE" worker
fi
"${COMPOSE[@]}" up -d --no-deps --no-build im-ingest-worker sync-worker agent-worker transcode-worker scheduler

verify_gateway app
echo "Blue-green deployment of $NEW_IMAGE completed."
