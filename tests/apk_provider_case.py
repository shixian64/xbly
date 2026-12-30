"""Request-level owner fixture. This mock transport cannot contact an external host."""
from __future__ import annotations

from email import policy
from email.parser import BytesParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import httpx
from starlette.requests import Request

from bbw_protocol.client import ProtocolClient
from bbw_protocol.modules.profile import ProfileAPI
from bbw_protocol.session import Session
from bbw_web import api, bff_server
from bbw_web.store import WebUser


def body(request):
    return {k: v[0] for k, v in parse_qs(request.content.decode("utf-8")).items()}


def parts(request):
    header = b"Content-Type: " + request.headers["content-type"].encode() + b"\r\n\r\n"
    msg = BytesParser(policy=policy.default).parsebytes(header + request.content)
    return {p.get_param("name", header="Content-Disposition"): p for p in msg.iter_parts()}


class OwnerProviderCase(unittest.TestCase):
    def setUp(self):
        # The standalone BFF's account journal must never touch a real local wallet.
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(bff_server, "WEB_META_DIR", Path(directory)))
        self.session = Session(uid="42", token="session-token", phone="13800138000", nickname="原名",
                               portrait="/images/original.jpg", jd_chat_token="chat-token")
        self.client = ProtocolClient(self.session)
        self.client._http.close()
        self.requests = []
        self.replies = []

        def mock_provider(request):
            self.requests.append(request)
            response = self.replies.pop(0)
            if isinstance(response, Exception):
                raise response
            if isinstance(response, str):
                return httpx.Response(200, text=response)
            if isinstance(response, httpx.Response):
                return response
            return httpx.Response(200, json=response)

        self.client._http = httpx.Client(transport=httpx.MockTransport(mock_provider), follow_redirects=True)
        self.addCleanup(self.client.close)
        app = SimpleNamespace(
            session=self.session, profile=ProfileAPI(self.client), whoami=self.session.summary, client=self.client,
        )
        self.user = WebUser(web_sid="test-session", app=app, native=None)
        self.identity = SimpleNamespace(
            user_id="web-owner", upstream_uid=self.session.uid, account_provider="beibeiwu",
            external_account_id="account-owner", auth_source="provider", match_pool_online_list_enabled=False,
            nearby_custom_city_enabled=False,
        )
        self.block_recorder = Mock()
        self.policy_recorder = Mock()
        self.redis = Mock()
        self.redis.lock.return_value.acquire.return_value = True

    def dispatch(self, path, *, json_data=None, files=None, authenticated=True):
        method = "POST" if json_data is not None or files else "GET"
        url = "http://testserver" + path
        raw = httpx.Request(method, url, json=json_data, files=files)
        path = raw.url.path
        headers = [(k.lower(), v) for k, v in raw.headers.raw] + [(b"origin", b"http://testserver")]
        if authenticated:
            headers.append((b"cookie", (bff_server.COOKIE_NAME + "=test-session").encode()))
        db = SimpleNamespace(
            require_identity=lambda sid: self.identity if sid == "test-session" else None,
            settings=SimpleNamespace(redis_prefix="test"), redis=self.redis,
            rate_limit=lambda *args, **kwargs: True, capture_product_response=Mock(),
            replace_social_message_relationships=self.block_recorder,
            remember_message_policy_response=self.policy_recorder,
        )
        settings = SimpleNamespace(
            max_request_body_bytes=32 * 1024 * 1024, trust_proxy_headers=False, cookie_secure=False,
            upstream_auth_mode="provider-only",
        )
        request = Request({
            "type": "http", "http_version": "1.1", "method": method, "scheme": "http",
            "path": path, "raw_path": path.encode(), "query_string": raw.url.query, "headers": headers,
            "client": ("127.0.0.1", 1234), "server": ("testserver", 80),
            "app": SimpleNamespace(state=SimpleNamespace(settings=settings, persistence=db)),
        })
        store = Mock()
        store.get.return_value = self.user if authenticated else None
        if authenticated:
            store.require.return_value = self.user
        else:
            store.require.side_effect = KeyError("invalid or expired web session")
        with patch.object(bff_server, "STORE", store):
            response = api._legacy_dispatch_sync(request, raw.read())
        return json.loads(response.body), response.status_code
