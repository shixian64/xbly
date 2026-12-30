"""Local browser -> Web handler -> MockTransport acceptance test fixture.

Use a real loopback HTTP boundary here. Playwright's WebKit interception drops
binary FormData and does not always install a synthetic Set-Cookie header.
No live provider, credentials, SMS gateway, database, files or background tasks.
"""
from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import threading
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from starlette.requests import Request

from apk_provider_case import OwnerProviderCase, parts
from bbw_protocol.modules.auth import AuthAPI
from bbw_protocol.session import Session
from bbw_web import api, bff_server


class BrowserAccount(OwnerProviderCase):
    paths = {
        "/api/auth/sms-send", "/api/auth/sms-login", "/api/auth/invite", "/api/me", "/api/profile/me",
        "/api/profile/reset", "/api/profile/avatar",
    }

    def setUp(self, *, invite=False):
        super().setUp()
        self.calls = []
        self.errors = []
        self.gate = threading.Lock()
        self.client.session = self.session = self.user.app.session = Session()
        self.user.app.whoami = self.session.summary
        self.user.app.set_device = Mock()
        self.user.app.auth = AuthAPI(self.client)
        self.identity.upstream_uid = "88001"
        self.profile = {"id": "88001", "nickname": "小荷", "gender": "女", "signature": "第一天",
                        "region": "浙江-杭州", "age": "24"}
        self.store = Mock(auto_heartbeat=False)
        self.store.create.return_value = self.user
        self.store.rotate_sid.side_effect = lambda user: setattr(user, "web_sid", secrets.token_hex(32))
        self.store.send_sms.side_effect = self.user.app.auth.send_sms
        self.store.get.side_effect = lambda sid: self.user if self.session.logged_in and sid == self.user.web_sid else None
        self.store.require.side_effect = self._require
        db = SimpleNamespace(
            settings=SimpleNamespace(redis_prefix="test"), redis=self.redis, rate_limit=lambda *a, **kw: True,
            require_identity=lambda sid: self.identity if self.store.get(sid) and not self.user.pending_until else None,
            precheck_login_credentials=lambda **kw: SimpleNamespace(normalized_phone="13800138000", requires_invite=invite),
            complete_login=Mock(return_value=self.identity), capture_product_response=Mock(),
            begin_pending_login=Mock(return_value=300), finish_pending_login=Mock(side_effect=self._finish),
            peek_pending_login=Mock(),
        )
        settings = SimpleNamespace(max_request_body_bytes=1024 * 1024, trust_proxy_headers=False,
                                   cookie_secure=False, upstream_auth_mode="provider-only")
        self.state = SimpleNamespace(persistence=db, settings=settings)
        fixture = self

        class Bridge(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                path = urlsplit(self.path).path
                size = int(self.headers.get("Content-Length", "0"))
                if (path not in fixture.paths or self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}"
                        or not 0 <= size <= 1024 * 1024):
                    return self.send_error(404)
                try:
                    raw = self.rfile.read(size)
                    with fixture.gate:
                        response = fixture._handle(self, path, raw)
                except Exception as exc:
                    fixture.errors.append(exc)
                    return self.send_error(500)
                self.send_response(response.status_code)
                for key, value in response.raw_headers:
                    self.send_header(key.decode("latin1"), value.decode("latin1"))
                self.end_headers()
                self.wfile.write(response.body)

            do_POST = do_GET

        server = ThreadingHTTPServer(("127.0.0.1", 0), Bridge)
        self.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)

    def _require(self, sid):
        if not self.store.get(sid):
            raise KeyError("no matching signed-in test session")
        return self.user

    def _finish(self, *, raw_sid, invite_code, web_user, client_ip, user_agent, old_sid):
        started = self.state.persistence.begin_pending_login.call_args.kwargs
        self.assertEqual((raw_sid, client_ip, user_agent), tuple(started[k] for k in ("raw_sid", "client_ip", "user_agent")))
        self.assertIs(web_user, self.user)
        self.assertTrue(web_user.pending_until)
        self.assertIsNone(old_sid)
        if invite_code != "MOCKVALID":
            raise PermissionError("邀请码暂不可用")
        web_user.clear_pending()
        return self.identity

    def intercept(self, route, url):
        if url.path == "/api/features":
            route.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
        elif url.path in self.paths and url.netloc == f"127.0.0.1:{self.port}":
            route.continue_()
        else:
            return False
        return True

    def _handle(self, wire, path, raw):
        self.calls.append(path)
        if path == "/api/auth/sms-send":
            self.replies.append({"code": 200, "message": "发送成功"})
        elif path == "/api/auth/sms-login":
            self.replies.extend([{"code": 200, "message": "验证成功"}, {
                "code": 200, "json": json.dumps({**self.profile, "token": "synthetic-provider-token"}),
            }])
        elif path == "/api/profile/me":
            self.replies.append(self.profile)
        elif path == "/api/profile/reset":
            self.assertEqual(json.loads(raw)["previous"], self.profile["signature"])
            self.replies.extend([self.profile.copy(), "设置成功"])
        elif path == "/api/profile/avatar":
            self.replies.append({"code": 200, "portrait": "/images/example.jpg"})
        req = Request({
            "type": "http", "http_version": "1.1", "method": wire.command, "scheme": "http",
            "path": path, "raw_path": path.encode(), "query_string": urlsplit(wire.path).query.encode(),
            "headers": [(k.lower().encode(), v.encode("latin1")) for k, v in wire.headers.items()],
            "client": wire.client_address, "server": wire.server.server_address,
            "app": SimpleNamespace(state=self.state),
        })
        with patch.object(bff_server, "STORE", self.store), patch.object(bff_server, "RATE_LIMIT_BUCKETS", {}):
            if path == "/api/auth/invite":
                async def receive():
                    return {"type": "http.request", "body": raw, "more_body": False}

                response = asyncio.run(api.complete_pending_invite(Request(req.scope, receive=receive)))
            else:
                response = api._legacy_dispatch_sync(req, raw)
        self.assertNotIn(b"synthetic-provider-token", response.body)
        self.assertNotIn(b"13800138000", response.body)
        self.assertNotIn(b"012345", response.body)
        if path in {"/api/profile/reset", "/api/profile/avatar"}:
            self.assertEqual(response.status_code, 200)
            form = parts(self.requests[-1])
            self.assertEqual(form["userID"].get_payload(decode=True), b"88001")
            if path.endswith("reset"):
                self.assertEqual(form["type"].get_payload(decode=True).decode(), "签名设置")
                self.profile["signature"] = form["value"].get_payload(decode=True).decode()
            else:
                self.assertTrue(form["userPortrait"].get_payload(decode=True).startswith(b"\xff\xd8\xff"))
                self.profile["portrait"] = "/images/example.jpg"
        return response
