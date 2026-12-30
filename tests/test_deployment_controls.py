"""Exercise the deployment gate with isolated, browser-only pending logins."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
import threading
from unittest.mock import Mock, patch

from starlette.requests import Request
from starlette.responses import Response

from apk_provider_case import OwnerProviderCase
from bbw_web import api, bff_server
from bbw_web.store import SessionStore


class DeploymentControls(OwnerProviderCase):
    def setUp(self):
        super().setUp()
        self.store = SessionStore(auto_heartbeat=False, runtime_provider=SimpleNamespace())
        self.addCleanup(self.store.close)
        self.enterContext(patch.object(bff_server, "STORE", self.store))
        self.sid = "case_" + "a" * 28
        self.user.web_sid = self.sid
        self.store.put(self.user)
        self.db = SimpleNamespace(
            health=Mock(return_value={"ok": True}),
            rate_limit=Mock(return_value=True),
            require_identity=Mock(return_value=None),
            cancel_pending_login=Mock(return_value=True),
            finish_pending_login=Mock(return_value=self.identity),
        )
        self.state = SimpleNamespace(
            deployment_control_token=b"test-only", deployment_id="app:" + "b" * 32,
            deploy_lock=threading.Lock(), draining=False, accepting_logins=True,
            login_starts_in_flight=0, persistence=self.db,
            settings=SimpleNamespace(cookie_secure=False, trust_proxy_headers=False),
        )

    def request(self, path, *, authenticated=False, marker=None):
        cookie = api._pending_cookie_name(bff_server.COOKIE_NAME) + "=" + self.sid
        headers = [(b"host", b"testserver"), (b"content-type", b"application/json"), (b"cookie", cookie.encode())]
        if authenticated:
            headers.append((b"authorization", b"Bearer test-only"))
        if marker:
            headers.append((b"x-bbw-deployment", marker.encode()))

        async def receive():
            return {"type": "http.request", "body": b'{"invite_code":"fixture"}'}

        return Request({
            "type": "http", "method": "GET" if path in ("/readyz", "/internal/deployment") else "POST",
            "scheme": "http", "path": path, "query_string": b"", "headers": headers,
            "client": ("127.0.0.1", 1234), "app": SimpleNamespace(state=self.state),
        }, receive=receive)

    def drain(self):
        response = Response()
        result = api.begin_drain(self.request("/internal/drain", authenticated=True), response)
        return response.status_code, result["login_starts_in_flight"], result["pending_logins"]

    def test_inflight_login_can_create_and_finish_a_challenge_but_no_new_starts(self):
        async def admit(request):
            self.assertEqual(self.drain(), (409, 1, 0))
            self.user.mark_pending(300)
            return Response()

        req = self.request("/api/auth/login")
        self.assertEqual(asyncio.run(api.security_headers(req, admit)).status_code, 200)
        self.assertEqual(self.drain(), (409, 0, 1))
        for path in api.LOGIN_START_PATHS:
            self.assertEqual(asyncio.run(api.security_headers(self.request(path), admit)).status_code, 503)

        def finish(**kwargs):
            self.user.clear_pending()
            # The operation is still in flight even after consuming the marker.
            self.assertEqual(self.drain(), (409, 1, 0))
            return self.identity

        self.db.finish_pending_login.side_effect = finish
        response = asyncio.run(api.security_headers(self.request("/api/auth/invite"), api.complete_pending_invite))
        self.assertEqual(response.status_code, 200)
        self.db.finish_pending_login.assert_called_once()
        self.assertEqual(self.drain(), (200, 0, 0))
        self.assertEqual(api.readyz(self.request("/readyz"), Response()), {"ok": False})
        api.resume_after_drain(self.request("/internal/resume", authenticated=True))
        self.assertTrue(self.state.accepting_logins)
        self.assertFalse(self.state.draining)

    def test_busy_candidate_cannot_be_paused_and_pending_login_can_be_cancelled(self):
        req = self.request("/internal/pause", authenticated=True)
        self.user.mark_pending(300)
        with self.assertRaises(api.HTTPException) as error:
            api.pause_logins(req)
        self.assertEqual(error.exception.status_code, 409)
        self.assertTrue(self.state.accepting_logins)
        self.assertEqual(self.drain(), (409, 0, 1))
        response = asyncio.run(api.security_headers(
            self.request("/api/auth/invite/cancel"), api.cancel_pending_invite,
        ))
        self.assertEqual(response.status_code, 200)
        self.db.cancel_pending_login.assert_called_once_with(self.sid)
        self.assertIsNone(self.store.get(self.sid))
        self.assertEqual(self.drain(), (200, 0, 0))

    def test_slot_probe_fails_on_wrong_process_or_unready_database_and_never_returns_identity(self):
        for action, handler in (("deployment", api.deployment_identity), ("pause", api.pause_logins)):
            with self.assertRaises(api.HTTPException) as error:
                handler(self.request("/internal/" + action))
            self.assertEqual(error.exception.status_code, 404)
        api.pause_logins(self.request("/internal/pause", authenticated=True))
        self.assertFalse(self.state.accepting_logins)
        result = api.deployment_identity(self.request("/internal/deployment", authenticated=True))
        marker = json.loads(result.body)["deployment"]
        self.assertEqual(api.readyz(self.request("/readyz"), Response()), {"ok": True})
        request = self.request("/readyz", marker=marker)
        self.assertEqual(api.readyz(request, Response()), {"ok": True, "matched": True})
        for wrong in ("app:" + "a" * 32, "app-green:" + "b" * 32):
            response = Response()
            self.assertEqual(api.readyz(self.request("/readyz", marker=wrong), response), {"ok": False})
            self.assertEqual(response.status_code, 503)
        self.db.health.return_value = {"ok": False}
        self.assertEqual(api.readyz(request, Response()), {"ok": False})

    def test_all_local_login_handlers_are_pinned_by_both_gateways(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("Caddyfile", "docker/Caddyfile.backend"):
            config = (root / name).read_text(encoding="utf-8")
            paths = config.split("@pinned_login {", 1)[1].split("path ", 1)[1].splitlines()[0].split()
            self.assertEqual(set(paths), api.LOGIN_START_PATHS | api.LOGIN_FINISH_PATHS)
            self.assertIn("reverse_proxy @pinned_login {$LOGIN_UPSTREAM:app:8000}", config)
            self.assertIn("request_header @external -X-BBW-Deployment", config)
