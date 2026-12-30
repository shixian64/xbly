#!/usr/bin/env bash
set -euo pipefail

# Blue-green backend rollout. Existing gateway and active blue slot required.
# Usage: ./docker/blue-green-deploy.sh <immutable_image> [worker_count] [--single-host]
readonly NEW_IMAGE="${1:?Usage: $0 <image> [workers] [--single-host]}"
readonly WORKER_SCALE="${2:-5}"
readonly PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

case "${3:-}" in
    --single-host)
        GATEWAY=caddy
        GATEWAY_PORT=8080
        CONFIG="$PROJECT_DIR/Caddyfile"
        FILES=compose.yaml:compose.blue-green.yaml
        ;;
    "")
        GATEWAY=backend-gateway
        GATEWAY_PORT=8000
        CONFIG="$PROJECT_DIR/docker/Caddyfile.backend"
        FILES=compose.yaml:compose.backend.yaml:compose.blue-green.yaml
        ;;
    *) echo "ERROR: unknown deployment mode." >&2; exit 1 ;;
esac
readonly GATEWAY GATEWAY_PORT CONFIG FILES
export COMPOSE_FILE="$FILES"
readonly -a COMPOSE=(docker compose --profile blue-green)

# Do not race another operator for the same two slots, even across a .env swap.
exec 9< "$PROJECT_DIR/compose.yaml"
flock -n 9 || { echo "ERROR: cannot acquire the deployment lock." >&2; exit 1; }

if ! [[ "$WORKER_SCALE" =~ ^[1-9][0-9]*$ ]]; then
    echo "ERROR: worker_replicas must be a positive integer." >&2
    exit 1
fi
if ! docker image inspect "$NEW_IMAGE" >/dev/null 2>&1; then
    echo "ERROR: Docker image '$NEW_IMAGE' not found locally." >&2
    exit 1
fi

persist_image() {
    python3 - "$PROJECT_DIR/.env" "$NEW_IMAGE" "$FILES" "$GATEWAY" "$1" <<'PY'
import os, pathlib, sys, tempfile
env_path = pathlib.Path(sys.argv[1]).resolve(strict=True)
changes = {
    "APP_IMAGE": sys.argv[2],
    "COMPOSE_FILE": sys.argv[3],
}
target = sys.argv[5] + ":8000"
if sys.argv[4] == "caddy":
    changes.update(APP_UPSTREAM=target, APP_STANDBY_UPSTREAM="")
else:
    changes.update(BACKEND_UPSTREAMS=target)
out = []
found = set()
for line in env_path.read_text(encoding="utf-8").splitlines():
    key, sep, _ = line.partition("=")
    key = key.strip().removeprefix("export ").strip()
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
        if "${COMPOSE[@]}" exec -T "$service" python /app/docker/healthcheck.py >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done
    echo "ERROR: Service '$service' did not pass healthcheck within ${attempts}s." >&2
    return 1
}

slot_control() {
    "${COMPOSE[@]}" exec -T "$1" python /app/docker/healthcheck.py "$2"
}

slot_identity() {
    local marker
    marker=$(slot_control "$1" identity) || return 1
    # Old healthcheck.py treats unknown actions as plain readiness (no output).
    # Permit it only for the original source, never a candidate.
    if [[ -z "$marker" && "${2:-}" == legacy-source ]]; then return 0; fi
    if ! [[ "$marker" =~ ^$1:[0-9a-f]{32}$ ]]; then
        echo "ERROR: Unexpected deployment identity for '$1'." >&2
        return 1
    fi
    printf '%s' "$marker"
}

drain_slot() {
    local service="$1" try
    # 300s challenge TTL + up to 45s of in-flight login + completion margin.
    for ((try=0; try<210; try++)); do
        if slot_control "$service" drain >/dev/null 2>&1; then return 0; fi
        sleep 2
    done
    echo "ERROR: Drain timed out on '$service'; restoring previous routing." >&2
    return 1
}

verify_route() {
    local expected="$1" reply
    if [[ -z "$expected" ]]; then
        # Rollback to a pre-probe source with no alternate upstream.
        "${COMPOSE[@]}" exec -T "$GATEWAY" wget -q -T 8 -t 1 -O /dev/null \
            "http://127.0.0.1:$GATEWAY_PORT/readyz"
        return
    fi
    reply=$("${COMPOSE[@]}" exec -T "$GATEWAY" wget -q -T 8 -t 1 -O - \
        --header "X-BBW-Deployment: $expected" "http://127.0.0.1:$GATEWAY_PORT/readyz") || return 1
    if [[ "${reply//[[:space:]]/}" != '{"ok":true,"matched":true}' ]]; then
        echo "ERROR: Gateway did not confirm the expected slot and generation." >&2
        return 1
    fi
}

verify_gateway() {
    local service="$1" marker="$2" asset expected actual
    [[ -n "$marker" ]] || return 1
    verify_route "$marker" || return 1
    for asset in app.js message-delivery.js logout-guard.js; do
        expected=$("${COMPOSE[@]}" exec -T "$service" sha256sum "/app/bbw_web/static/$asset") || return 1
        actual=$("${COMPOSE[@]}" exec -T "$GATEWAY" sh -ec '
            wget -q -T 8 -t 1 -O - "http://127.0.0.1:$1/static/$2" | sha256sum' sh "$GATEWAY_PORT" "$asset") || return 1
        if [[ -z "$expected" || "${expected%% *}" != "${actual%% *}" ]]; then
            echo "ERROR: Gateway is not serving the expected $asset for '$service'; refusing to drain." >&2
            return 1
        fi
    done
    # Refuse a fallback or restart during the asset checks, too.
    verify_route "$marker" || return 1
    echo "Gateway verified: $service"
}

reload_gateway() {
    local active="$1" standby="$2" login="$3" upstreams="$1:8000" backup=""
    if [[ -n "$standby" ]]; then
        backup="$standby:8000"
        upstreams+=" $backup"
    fi
    local -a exec=("${COMPOSE[@]}" exec -T
        -e "BACKEND_UPSTREAMS=$upstreams"
        -e "APP_UPSTREAM=$active:8000"
        -e "APP_STANDBY_UPSTREAM=$backup"
        -e "LOGIN_UPSTREAM=$login:8000" "$GATEWAY")
    # Validate and apply the same snapshot; the bind mount may be stale.
    local snapshot
    snapshot=$(<"$CONFIG") || return 1
    [[ -n "$snapshot" ]] || return 1
    "${exec[@]}" caddy validate --config - --adapter caddyfile <<< "$snapshot" >/dev/null || return 1
    "${exec[@]}" caddy reload --address unix//tmp/caddy-admin.sock --config - --adapter caddyfile <<< "$snapshot" >/dev/null
}

rollback_from=""
rollback_id=""
restore_on_failure() {
    local rc=$?
    if [[ -n "$rollback_from" ]]; then
        echo "Restoring login admission and gateway to $rollback_from; keeping both slots." >&2
        if ! slot_control "$rollback_from" resume >/dev/null ||
           ! reload_gateway "$rollback_from" "" "$rollback_from" ||
           ! verify_route "$rollback_id"; then
            echo "ERROR: Check both slots and the gateway manually. Do not stop either slot." >&2
        fi
    fi
    exit "$rc"
}
trap restore_on_failure EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

switch_slot() {
    local source="$1" target="$2" marker
    marker=$(slot_identity "$target")
    rollback_id=$(slot_identity "$source" "${3:-}")
    # No new local login is possible on the candidate until its final
    # route is verified and persisted. A failed probe can safely roll back.
    slot_control "$target" pause >/dev/null
    rollback_from="$source"
    reload_gateway "$target" "$source" "$source"
    verify_gateway "$target" "$marker"
    drain_slot "$source"
    reload_gateway "$target" "" "$target"
    verify_gateway "$target" "$marker"
    persist_image "$target"
    rollback_from=""
    # After resume a lost acknowledgement must not redirect new challenges.
    if ! slot_control "$target" resume >/dev/null; then
        echo "ERROR: Recheck '$target' and resume its logins; keeping both slots." >&2
        exit 1
    fi
    verify_gateway "$target" "$marker"
    ACTIVE_ID="$marker"
}

echo "[1/7] Checking active blue slot, gateway and compose configuration"
export APP_IMAGE="$NEW_IMAGE"
"${COMPOSE[@]}" config --quiet
gateway=$("${COMPOSE[@]}" ps --status running -q "$GATEWAY")
green=$("${COMPOSE[@]}" ps --status running -q app-green)
if [[ -z "$gateway" || -n "$green" ]] || ! "${COMPOSE[@]}" exec -T "$GATEWAY" test -S /tmp/caddy-admin.sock; then
    echo "ERROR: Requires a running hot-reload gateway and an unused green slot. See deployment guide." >&2
    exit 1
fi
wait_slot_ready app 5

echo "[2/7] Running forward-compatible database migrations"
"${COMPOSE[@]}" up --no-deps --no-build --force-recreate --abort-on-container-exit --exit-code-from migrate migrate </dev/null

echo "[3/7] Starting and warming green slot while blue serves live traffic"
"${COMPOSE[@]}" up -d --no-deps --no-build --force-recreate app-green
wait_slot_ready app-green 60

echo "[4/7] Moving traffic to green, then draining blue"
switch_slot app app-green legacy-source

echo "[5/7] Starting and warming upgraded blue slot"
"${COMPOSE[@]}" up -d --no-deps --no-build --force-recreate app
wait_slot_ready app 60

echo "[6/7] Moving traffic to blue, then draining green"
switch_slot app-green app
sleep 2
"${COMPOSE[@]}" stop -t 30 app-green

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

verify_gateway app "$ACTIVE_ID"
echo "Blue-green deployment of $NEW_IMAGE completed."
