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

if ! docker image inspect "$NEW_IMAGE" >/dev/null 2>&1; then
    echo "ERROR: Docker image '$NEW_IMAGE' not found locally." >&2
    exit 1
fi

update_env_kv() {
    local key="$1"
    local val="$2"
    python3 - "$PROJECT_DIR/.env" "$key" "$val" <<'PY'
import pathlib, sys
env_path = pathlib.Path(sys.argv[1])
key, val = sys.argv[2], sys.argv[3]
lines = env_path.read_text(encoding="utf-8").splitlines()
updated = False
out = []
for line in lines:
    if line.startswith(f"{key}="):
        out.append(f"{key}={val}")
        updated = True
    else:
        out.append(line)
if not updated:
    out.append(f"{key}={val}")
env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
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
    echo "WARN: Drain timed out on '$service'; proceeding after grace window." >&2
    return 0
}

reload_gateway() {
    local active="$1"
    local standby="$2"
    "${COMPOSE[@]}" exec -T \
        -e "BACKEND_ACTIVE_UPSTREAM=$active" \
        -e "BACKEND_STANDBY_UPSTREAM=$standby" \
        backend-gateway caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
    "${COMPOSE[@]}" exec -T \
        -e "BACKEND_ACTIVE_UPSTREAM=$active" \
        -e "BACKEND_STANDBY_UPSTREAM=$standby" \
        backend-gateway caddy reload --address unix//tmp/caddy-admin.sock --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
}

echo "[1/7] Validating compose config and updating .env APP_IMAGE=$NEW_IMAGE"
update_env_kv "COMPOSE_FILE" "compose.yaml:compose.backend.yaml:compose.blue-green.yaml"
update_env_kv "APP_IMAGE" "$NEW_IMAGE"
"${COMPOSE[@]}" config --quiet

echo "[2/7] Running forward-compatible database migrations"
"${COMPOSE[@]}" up --no-deps --no-build --force-recreate --abort-on-container-exit --exit-code-from migrate migrate </dev/null

echo "[3/7] Starting and warming green slot (app-green) while blue slot serves live traffic"
"${COMPOSE[@]}" --profile blue-green up -d --no-deps --no-build app-green
wait_slot_ready app-green 60

if ! docker inspect --format '{{.State.Running}}' bbw-backend-gateway-1 2>/dev/null | grep -qx 'true'; then
    echo "[4/7] Initial bootstrap: handing port :18000 from legacy direct app binding to backend-gateway -> warm app-green"
    drain_slot app
    docker stop -t 5 bbw-app-1 >/dev/null
    "${COMPOSE[@]}" up -d --no-deps --no-build backend-gateway
    for _ in $(seq 1 25); do
        if docker exec bbw-backend-gateway-1 test -S /tmp/caddy-admin.sock 2>/dev/null; then
            break
        fi
        sleep 0.1
    done
    reload_gateway "app-green:8000" "app:8000"
    "${COMPOSE[@]}" up -d --no-deps --no-build app
else
    echo "[4/7] Zero-drop hot reload: switching backend-gateway active upstream to app-green:8000"
    reload_gateway "app-green:8000" "app:8000"
    drain_slot app
    "${COMPOSE[@]}" up -d --no-deps --no-build app
fi

echo "[5/7] Waiting for upgraded blue slot (app) to pass readiness check"
wait_slot_ready app 60

echo "[6/7] Zero-drop hot reload: switching backend-gateway active upstream back to app:8000 and draining app-green"
reload_gateway "app:8000" "app-green:8000"
drain_slot app-green
sleep 2
"${COMPOSE[@]}" --profile blue-green stop -t 30 app-green

echo "[7/7] Rolling background workers without dropping queue consumers"
existing_workers=($(docker ps --filter "label=com.docker.compose.project=bbw" --filter "label=com.docker.compose.service=worker" --format '{{.Names}}' | sort))
if (( ${#existing_workers[@]} > 1 )); then
    # Start one extra new worker first so capacity never dips below WORKER_SCALE, then roll old containers one by one
    new_scale=$(( WORKER_SCALE + 1 ))
    "${COMPOSE[@]}" up -d --no-deps --no-build --no-recreate --scale "worker=$new_scale" worker
    sleep 3
    for old_w in "${existing_workers[@]}"; do
        docker stop -t 30 "$old_w" >/dev/null && docker rm "$old_w" >/dev/null
        "${COMPOSE[@]}" up -d --no-deps --no-build --no-recreate --scale "worker=$WORKER_SCALE" worker
        sleep 2
    done
else
    "${COMPOSE[@]}" up -d --no-deps --no-build --scale "worker=$WORKER_SCALE" worker
fi
"${COMPOSE[@]}" up -d --no-deps --no-build im-ingest-worker sync-worker agent-worker transcode-worker scheduler

echo "Verifying backend-gateway readiness..."
curl --noproxy '*' -fsS --max-time 5 "http://100.83.127.12:18000/readyz"
echo ""
echo "Blue-green deployment of $NEW_IMAGE completed with zero downtime."
