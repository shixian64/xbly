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
python3() { "$TEST_PYTHON" "$@"; }
docker() {
    local config
    echo "$*" >> commands
    case "$*" in
        *"ps --status running -q backend-gateway") echo live-gateway ;;
        *"ps --status running -q worker")
            printf 'old1\nold2\n'
            if [[ -f extra && "$CASE" != worker_failure ]]; then echo extra; fi
            ;;
        *"--scale worker=3 worker") echo ready > extra ;;
        *"caddy validate --config -"*|*"caddy reload "*"--config - "*)
            read -r config
            [[ "$config" == host-config ]] || return 2
            ;;
        *"sha256sum /app/"*) echo "new  app.js" ;;
        *"backend-gateway sh -ec "*)
            if [[ "$CASE" == stale || ( "$CASE" == stale_delivery && "$*" == *message-delivery.js* ) ]]; then
                echo "old  -"
            else
                echo "new  -"
            fi
            ;;
        *"healthcheck.py drain") [[ "$CASE" != pending ]] || return 1 ;;
        *" migrate") [[ "$CASE" != migration ]] || return 1 ;;
    esac
    return 0
}
source docker/blue-green-deploy.sh bbw-app:test 2
"""


@unittest.skipUnless(BASH, "requires a native Bash installation")
class BlueGreenTests(unittest.TestCase):
    def run_case(self, case: str, *, ok: bool = False) -> tuple[str, str]:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "docker").mkdir()
            for name, body in {
                ".env": "APP_IMAGE=old\nOTHER=value\n",
                "docker/Caddyfile.backend": "host-config\n",
                "docker/blue-green-deploy.sh": (ROOT / "docker/blue-green-deploy.sh").read_text(encoding="utf-8"),
            }.items():
                (root / name).write_bytes(body.encode())
            result = subprocess.run(
                [BASH, "--noprofile", "--norc", "-c", STUBS],
                cwd=root, capture_output=True, text=True, timeout=20,
                env={**os.environ, "BASH_ENV": "", "CASE": case, "TEST_PYTHON": Path(sys.executable).as_posix()},
            )
            self.assertEqual(result.returncode == 0, ok, result.stderr)
            return (root / "commands").read_text(), (root / ".env").read_text()

    def test_verified_switches_and_worker_replacements(self):
        commands, env = self.run_case("success", ok=True)
        self.assertIn("APP_IMAGE=bbw-app:test\nOTHER=value\n", env)
        self.assertEqual(commands.count("caddy reload "), 2)
        self.assertLess(commands.index("sha256sum /app/bbw_web/static/message-delivery.js"),
                        commands.index("healthcheck.py drain"))
        self.assertLess(commands.index("BACKEND_UPSTREAMS=app-green:8000 app:8000"), commands.index("healthcheck.py drain"))
        self.assertEqual(commands.count("--scale worker=3 worker"), 2)
        self.assertEqual(commands.count("stop -t 60 old"), 2)
        self.assertNotIn("rm extra", commands)

    def test_migration_or_asset_mismatch_never_drains_or_persists(self):
        for case in ("migration", "stale", "stale_delivery"):
            with self.subTest(case=case):
                commands, env = self.run_case(case)
                self.assertEqual(env, "APP_IMAGE=old\nOTHER=value\n")
                self.assertNotIn("healthcheck.py drain", commands)

    def test_pending_login_or_worker_failure_does_not_force_stop(self):
        commands, _ = self.run_case("pending")
        self.assertIn("healthcheck.py drain", commands)
        self.assertNotIn("--force-recreate app", commands)
        commands, _ = self.run_case("worker_failure")
        self.assertIn("--scale worker=3 worker", commands)
        self.assertNotIn("stop -t 60 old", commands)
