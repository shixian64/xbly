"""Exercise the split-gateway rollout without a Docker engine or live .env."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
if os.name == "nt":
    # Do not run a WSL shim with paths from a Windows checkout.
    git = Path(shutil.which("git") or ".")
    shell = git.parent.parent / "bin" / "bash.exe"
    BASH = str(shell) if shell.is_file() else None
else:
    BASH = shutil.which("bash")

STUBS = r"""
set -e
sleep() { :; }
flock() { :; }
python3() { "$TEST_PYTHON" "$@"; }
blue=app:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
green_marker=app-green:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
upgraded=app:cccccccccccccccccccccccccccccccc
routed=$blue
auth=app
reloads=0
docker() {
    local config
    echo "$*" >> commands
    case "$*" in
        *"ps --status running -q backend-gateway"|*"ps --status running -q caddy")
            [[ "$CASE" == no_gateway ]] || echo live-gateway ;;
        *"ps --status running -q app-green") [[ "$CASE" != green_live ]] || echo live-green ;;
        *"test -S /tmp/caddy-admin.sock") [[ "$CASE" != admin_off ]] || return 1 ;;
        *"ps --status running -q worker")
            printf 'old1\nold2\n'
            if [[ -f extra && "$CASE" != worker_failure ]]; then echo extra; fi
            ;;
        *"--scale worker=3 worker") echo ready > extra ;;
        *"up -d --no-deps --no-build --force-recreate app")
            [[ "$routed" == "$green_marker" && "$auth" == app-green ]] || return 9
            blue=$upgraded ;;
        *"caddy validate --config -"*|*"caddy reload "*"--config - "*)
            read -r config
            [[ "$config" == host-config ]] || return 2
            if [[ "$*" == *"caddy validate"* && "$CASE" == invalid && $reloads == 0 ]]; then
                # Only the candidate config is invalid.
                [[ "$*" != *APP_UPSTREAM=app-green:8000* ]] || return 1
            fi
            if [[ "$*" == *"caddy reload "* ]]; then
                reloads=$((reloads+1))
                [[ "$CASE" != reload_error || $reloads != 1 ]] || return 1
                [[ "$CASE" != final_error || $reloads != 2 ]] || return 1
                if [[ "$*" == *APP_UPSTREAM=app-green:8000* ]]; then routed=$green_marker; else routed=$blue; fi
                if [[ "$*" == *LOGIN_UPSTREAM=app-green:8000* ]]; then auth=app-green; else auth=app; fi
                if [[ "$CASE" == old_slot && $reloads == 1 ]]; then routed=$blue; fi
                if [[ "$CASE" == old_process && $reloads == 3 ]]; then routed=app:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; fi
            fi
            ;;
        *"app-green python /app/docker/healthcheck.py identity")
            [[ "$CASE" != wrong_label ]] && echo "$green_marker" || echo "$blue" ;;
        *"app python /app/docker/healthcheck.py identity")
            if [[ "$CASE" != legacy || "$blue" == "$upgraded" ]]; then echo "$blue"; fi ;;
        *"--header X-BBW-Deployment:"*)
            if [[ "$CASE" == plain && $reloads == 1 ]]; then
                echo '{"ok":true}'
            elif [[ "$*" == *"X-BBW-Deployment: $routed "* ]]; then
                echo '{"ok":true,"matched":true}'
            else
                echo '{"ok":false}'
            fi
            ;;
        *"sha256sum /app/"*) echo "new  app.js" ;;
        *"backend-gateway sh -ec "*|*" caddy sh -ec "*)
            if [[ $reloads == 1 && ( "$CASE" == stale ||
                ( "$CASE" == stale_delivery && "$*" == *message-delivery.js* ) ||
                ( "$CASE" == stale_guard && "$*" == *logout-guard.js* ) ) ]]; then
                echo "old  -"
            else
                echo "new  -"
            fi
            ;;
        *"healthcheck.py drain")
            # On both cutovers, in-flight starts, invite completion and
            # cancellation must still be routed to the source at every poll.
            [[ "$*" == *"exec -T $auth python"* && "$routed" != "$auth:"* ]] || return 3
            [[ "$CASE" != pending && ( "$CASE" != second_pending || "$auth" != app-green ) ]] || return 1
            if [[ "$CASE" == in_flight ]]; then
                if [[ ! -f "$auth-start" ]]; then echo in-flight > "$auth-start"; return 1; fi
                if [[ ! -f "$auth-invite" ]]; then echo pending > "$auth-invite"; return 1; fi
            fi
            ;;
        *"healthcheck.py resume") [[ "$CASE" != resume_unknown ]] || return 1 ;;
        *" migrate") [[ "$CASE" != migration ]] || return 1 ;;
    esac
    return 0
}
source docker/blue-green-deploy.sh bbw-app:test 2 "$MODE"
"""


@unittest.skipUnless(BASH, "requires a native Bash installation")
class BlueGreenTests(unittest.TestCase):
    def run_case(self, case: str, *, ok: bool = False, mode: str = "") -> tuple[str, str]:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "docker").mkdir()
            for name, body in {
                ".env": "APP_IMAGE=old\nOTHER=value\n",
                "compose.yaml": "services: {}\n",
                "Caddyfile": "host-config\n",
                "docker/Caddyfile.backend": "host-config\n",
                "docker/blue-green-deploy.sh": (ROOT / "docker/blue-green-deploy.sh").read_text(encoding="utf-8"),
            }.items():
                (root / name).write_bytes(body.encode())
            result = subprocess.run(
                [BASH, "--noprofile", "--norc", "-c", STUBS],
                cwd=root, capture_output=True, text=True, timeout=20,
                env={**os.environ, "BASH_ENV": "", "CASE": case, "MODE": mode, "TEST_PYTHON": Path(sys.executable).as_posix()},
            )
            self.assertEqual(result.returncode == 0, ok, result.stderr)
            return (root / "commands").read_text(), (root / ".env").read_text()

    def test_verified_switches_and_worker_replacements(self):
        for mode in ("", "--single-host"):
            with self.subTest(mode=mode):
                commands, env = self.run_case("in_flight", ok=True, mode=mode)
                self.assertIn("APP_IMAGE=bbw-app:test\nOTHER=value\n", env)
                expected = "APP_UPSTREAM=app:8000" if mode else "BACKEND_UPSTREAMS=app:8000"
                self.assertIn(expected, env)
                self.assertIn("127.0.0.1:8080/readyz" if mode else "127.0.0.1:8000/readyz", commands)
                self.assertEqual(commands.count("caddy reload --address unix//tmp/caddy-admin.sock "), 4)
                first, second = commands.split("up -d --no-deps --no-build --force-recreate app\n")
                for stage, source, target in ((first, "app", "app-green"), (second, "app-green", "app")):
                    drain = f"exec -T {source} python /app/docker/healthcheck.py drain"
                    self.assertEqual(stage.count(drain), 3)
                    for marker in (f"LOGIN_UPSTREAM={source}:8000", f"X-BBW-Deployment: {target}:",
                                   "sha256sum /app/bbw_web/static/logout-guard.js",
                                   "sha256sum /app/bbw_web/static/message-delivery.js"):
                        self.assertLess(stage.index(marker), stage.index(drain))
                    self.assertLess(stage.rindex(drain), stage.index(f"LOGIN_UPSTREAM={target}:8000"))
                    self.assertLess(stage.index("healthcheck.py pause"), stage.index("caddy reload "))
                    self.assertGreater(stage.index("healthcheck.py resume"), stage.rindex("caddy reload "))
                self.assertEqual(commands.count("--scale worker=3 worker"), 2)
                self.assertEqual(commands.count("stop -t 60 old"), 2)
                self.assertNotIn("rm extra", commands)

    def test_bootstrap_or_live_green_requires_manual_intervention(self):
        for case in ("no_gateway", "admin_off", "green_live"):
            with self.subTest(case=case):
                commands, env = self.run_case(case)
                self.assertNotIn(" migrate", commands)
                self.assertNotIn("healthcheck.py drain", commands)
                self.assertNotIn("--force-recreate", commands)
                self.assertEqual(env, "APP_IMAGE=old\nOTHER=value\n")

    def test_migration_or_asset_or_slot_mismatch_never_drains_or_persists(self):
        for case in ("migration", "stale", "stale_delivery", "stale_guard", "old_slot", "plain",
                     "wrong_label", "invalid", "reload_error"):
            with self.subTest(case=case):
                commands, env = self.run_case(case)
                self.assertEqual(env, "APP_IMAGE=old\nOTHER=value\n")
                self.assertNotIn("healthcheck.py drain", commands)
                if "caddy validate" in commands:
                    self.assertIn("app python /app/docker/healthcheck.py resume", commands)
                    self.assertIn("LOGIN_UPSTREAM=app:8000", commands.split("healthcheck.py resume")[-1])
                    self.assertIn("X-BBW-Deployment: app:aaaa", commands.split("healthcheck.py resume")[-1])

    def test_second_switch_checks_process_generation_not_just_service_or_assets(self):
        commands, env = self.run_case("old_process")
        self.assertIn("BACKEND_UPSTREAMS=app-green:8000", env)
        self.assertIn("X-BBW-Deployment: app:cccc", commands)
        self.assertNotIn("app-green python /app/docker/healthcheck.py drain", commands)
        self.assertNotIn("stop -t 30 app-green", commands)
        self.assertIn("LOGIN_UPSTREAM=app-green:8000", commands.rsplit("healthcheck.py resume", 1)[-1])

    def test_timeout_or_final_reload_failure_resumes_previous_slot(self):
        for case in ("pending", "second_pending", "final_error"):
            with self.subTest(case=case):
                commands, env = self.run_case(case)
                source = "app-green" if case == "second_pending" else "app"
                if "pending" in case:
                    self.assertEqual(commands.count(f"{source} python /app/docker/healthcheck.py drain"), 210)
                self.assertIn(f"{source} python /app/docker/healthcheck.py resume", commands)
                self.assertIn("LOGIN_UPSTREAM=" + source + ":8000", commands.rsplit("healthcheck.py resume", 1)[-1])
                if source == "app":
                    self.assertNotIn("--force-recreate app\n", commands)
                    self.assertEqual(env, "APP_IMAGE=old\nOTHER=value\n")
                self.assertNotIn("stop -t 30 app-green", commands)

    def test_legacy_source_can_be_replaced_but_resume_uncertainty_keeps_verified_route(self):
        self.run_case("legacy", ok=True)
        commands, env = self.run_case("resume_unknown")
        self.assertIn("BACKEND_UPSTREAMS=app-green:8000", env)
        self.assertEqual(commands.count("caddy reload "), 2)
        self.assertNotIn("--force-recreate app\n", commands)

    def test_worker_failure_does_not_force_stop(self):
        commands, _ = self.run_case("worker_failure")
        self.assertIn("--scale worker=3 worker", commands)
        self.assertNotIn("stop -t 60 old", commands)
