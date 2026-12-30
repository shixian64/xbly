"""Opt-in real Caddy checks with disposable loopback listeners and no Docker."""
from __future__ import annotations

from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import socket
import subprocess
import tempfile
from threading import Thread
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
CADDY = os.environ.get("XBLY_TEST_CADDY")
if CADDY and os.name == "posix":
    CADDY = str(Path(CADDY).resolve(strict=True))


class Slot(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        name = self.server.slot
        if self.path == "/readyz":
            marker = self.headers.get("X-BBW-Deployment")
            matched = marker == name
            body = b'{"ok":true,"matched":true}' if matched else b'{"ok":true}'
            self.send_response(503 if marker and not matched else 200)
        else:
            body = name.encode()
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_GET


@unittest.skipUnless(CADDY and os.name == "posix", "run with XBLY_TEST_CADDY on Linux (or WSL)")
class GatewayRoutingTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.log = self.enterContext((self.directory / "gateway.log").open("wb"))
        self.slots = {}
        for name in ("app", "app-green"):
            service = ThreadingHTTPServer(("127.0.0.1", 0), Slot)
            service.slot = name
            self.addCleanup(service.server_close)
            Thread(target=service.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
            self.addCleanup(service.shutdown)
            self.slots[name] = f"127.0.0.1:{service.server_port}"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.options = dict(cwd=self.directory)

    def configure(self, filename):
        config = (ROOT / filename).read_text(encoding="utf-8")
        # Use the real matchers, headers, proxy and load-balancing policies.
        # Do not bind to the LAN, contact ACME or any configured upstream.
        config = config.replace("unix//tmp/caddy-admin.sock", "unix/admin.sock")
        config = config.replace("admin unix/admin.sock", "admin unix/admin.sock\n\tdefault_bind 127.0.0.1")
        if filename == "Caddyfile":
            config = config.replace("http_port 8080", f"auto_https off\n\thttp_port {self.port}")
            config = config.replace("http://127.0.0.1:8080", f"http://127.0.0.1:{self.port}")
        else:
            config = config.replace("\n:8000 {", f"\n:{self.port} {{")
        self.config = config.encode()

    def env(self, active="app", login=None):
        data = str(self.directory)
        env = {**os.environ, "APPDATA": data, "XDG_DATA_HOME": data, "XDG_CONFIG_HOME": data,
               "APP_DOMAIN": f"http://web.test:{self.port}", "WXAI_DOMAIN": f"http://other.test:{self.port}",
               "WXAI_UPSTREAM": self.slots["app"], "ACME_EMAIL": "test@example.test",
               "APP_UPSTREAM": self.slots[active], "APP_STANDBY_UPSTREAM": "",
               "BACKEND_UPSTREAMS": self.slots[active]}
        env.pop("LOGIN_UPSTREAM", None)
        if login:
            env["LOGIN_UPSTREAM"] = self.slots[login]
            if active != login:
                env["APP_STANDBY_UPSTREAM"] = self.slots[login]
                env["BACKEND_UPSTREAMS"] += " " + self.slots[login]
        return env

    def fetch(self, path, method="GET", probe=None, source="127.0.0.1"):
        http = HTTPConnection("127.0.0.1", self.port, timeout=3, source_address=(source, 0))
        try:
            headers = {"X-BBW-Deployment": probe} if probe else {}
            http.request(method, path, headers=headers)
            response = http.getresponse()
            return response.status, response.read()
        finally:
            http.close()

    @contextmanager
    def running(self, *, disabled=False):
        config = self.config.replace(b"admin unix/admin.sock", b"admin off") if disabled else self.config
        (self.directory / "Caddyfile").write_bytes(config)
        proc = subprocess.Popen(
            [CADDY, "run", "--config", "Caddyfile", "--adapter", "caddyfile"], env=self.env(),
            stdin=subprocess.DEVNULL, stdout=self.log, stderr=subprocess.STDOUT, **self.options,
        )
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    self.fail((self.directory / "gateway.log").read_text(encoding="utf-8")[-1500:])
                try:
                    if self.fetch("/readyz")[0] == 200:
                        break
                except OSError:
                    pass
                time.sleep(0.05)
            else:
                self.fail("Caddy did not become ready on loopback")
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=8)

    def reload(self, active, login, *, invalid=False, disabled=False):
        config = self.config.replace(b"default_bind", b"invalid_bind_directive") if invalid else self.config
        for command in (["validate"], ["reload", "--address", "unix/admin.sock"]):
            run = subprocess.run(
                [CADDY, *command, "--config", "-", "--adapter", "caddyfile"],
                env=self.env(active, login), input=config, capture_output=True, timeout=10, **self.options,
            )
            if invalid or (disabled and command[0] == "reload"):
                self.assertNotEqual(run.returncode, 0)
                return
            if run.returncode != 0:
                self.fail(run.stderr.decode(errors="replace")[-600:] +
                          (self.directory / "gateway.log").read_text(encoding="utf-8")[-2600:])

    def check_handoffs(self, *, single_host=False):
        with self.running() as proc:
            external = self.fetch("/readyz", probe="app", source="127.0.0.2")
            if single_host:
                self.assertEqual(external[0], 403)
            else:
                self.assertEqual(external, (200, b'{"ok":true}'))
            self.assertEqual(self.fetch("/api/auth/invite/cancel", "POST"), (200, b"app"))
            self.assertEqual(self.fetch("/internal/deployment")[0], 404)
            self.assertEqual(self.fetch("/internal/drain", "POST")[0], 404)
            self.reload("app-green", "app", invalid=True)
            self.assertEqual(self.fetch("/static/app.js"), (200, b"app"))
            for source, target in (("app", "app-green"), ("app-green", "app")):
                self.reload(target, source)
                self.assertEqual(self.fetch("/static/app.js"), (200, target.encode()))
                self.assertEqual(self.fetch("/readyz", probe=target), (200, b'{"ok":true,"matched":true}'))
                self.assertEqual(self.fetch("/readyz", probe=source)[0], 503)
                for path in ("/api/auth/login", "/api/auth/sms-login", "/api/auth/sms-send", "/api/admin/user-login",
                             "/api/auth/invite", "/api/auth/invite/cancel"):
                    self.assertEqual(self.fetch(path, "POST"), (200, source.encode()), path)
                self.reload(target, target)
                self.assertEqual(self.fetch("/api/auth/invite", "POST"), (200, target.encode()))
                self.assertIsNone(proc.poll())

    def test_single_host_disabled_admin_and_both_reload_directions(self):
        self.configure("Caddyfile")
        with self.running(disabled=True):
            self.reload("app-green", "app", disabled=True)
            self.assertEqual(self.fetch("/static/app.js"), (200, b"app"))
        self.check_handoffs(single_host=True)

    def test_backend_both_reload_directions(self):
        self.configure("docker/Caddyfile.backend")
        self.check_handoffs()
