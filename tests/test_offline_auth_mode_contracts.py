from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from starlette.requests import Request  # noqa: E402

from bbw_prod.config import ConfigurationError, Settings  # noqa: E402
from bbw_web import api as web_api  # noqa: E402
from bbw_web import bff_server  # noqa: E402
from bbw_web.persistence import RuntimePersistence  # noqa: E402
from bbw_web.providers import ProviderAuthenticationRejected, ProviderRuntime, ProviderUnavailable  # noqa: E402
from bbw_web.store import SessionStore  # noqa: E402


class UpstreamAuthenticationSettingsTests(unittest.TestCase):
    def test_provider_only_is_default_with_bounded_login_budget(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            settings = Settings.from_env()

        self.assertEqual(settings.upstream_auth_mode, "provider-only")
        self.assertEqual(settings.upstream_auth_timeout_seconds, 5)
        self.assertEqual(settings.local_password_auth_concurrency, 2)

    def test_provider_first_alias_is_normalized_and_local_only_is_rejected(self) -> None:
        with patch.dict(
            os.environ,
            {"BBW_UPSTREAM_AUTH_MODE": "PROVIDER-FIRST"},
            clear=True,
        ):
            settings = Settings.from_env()
        self.assertEqual(settings.upstream_auth_mode, "provider-only")

        for invalid in ("LOCAL-ONLY", "unsafe-auto"):
            with self.subTest(invalid=invalid), patch.dict(
                os.environ,
                {"BBW_UPSTREAM_AUTH_MODE": invalid},
                clear=True,
            ):
                with self.assertRaises(ConfigurationError):
                    Settings.from_env()

    def test_local_password_auth_concurrency_is_strictly_bounded(self) -> None:
        for configured in ("1", "8"):
            with self.subTest(configured=configured), patch.dict(
                os.environ,
                {"BBW_LOCAL_PASSWORD_AUTH_CONCURRENCY": configured},
                clear=True,
            ):
                settings = Settings.from_env()
                self.assertEqual(
                    settings.local_password_auth_concurrency, int(configured)
                )

        for invalid in ("0", "9", "not-an-integer"):
            with self.subTest(invalid=invalid), patch.dict(
                os.environ,
                {"BBW_LOCAL_PASSWORD_AUTH_CONCURRENCY": invalid},
                clear=True,
            ):
                with self.assertRaises(ConfigurationError):
                    Settings.from_env()


class _TimeoutSession:
    uid = "0"
    token = "0"
    phone = ""
    password = ""
    nickname = ""

    @property
    def logged_in(self) -> bool:
        return False


class _TimeoutClient:
    def __init__(self) -> None:
        self.timeout = 30
        self.close_calls = 0

    def close(self) -> None:
        self.close_calls += 1


class _TimeoutAuth:
    def __init__(self, client: _TimeoutClient) -> None:
        self.client = client
        self.observed_timeouts: list[float] = []
        self.deadline: float | None = None

    def login_password(self, _phone: str, _password: str, *, deadline: float | None = None) -> object:
        self.deadline = deadline
        self.observed_timeouts.append(float(self.client.timeout))
        return SimpleNamespace(
            ok=False,
            status=-1,
            raw="transport unavailable",
            code="",
            message="transport unavailable",
        )


class _TimeoutApplication:
    def __init__(self) -> None:
        self.session = _TimeoutSession()
        self.client = _TimeoutClient()
        self.auth = _TimeoutAuth(self.client)

    def set_device(self, **_kwargs: object) -> dict[str, str]:
        return {}


class _TimeoutProvider:
    provider_id = "test-provider"

    def __init__(self) -> None:
        self.application: _TimeoutApplication | None = None

    def create_runtime(self, _session: object = None) -> ProviderRuntime:
        self.application = _TimeoutApplication()
        return ProviderRuntime(
            provider_id=self.provider_id,
            app=self.application,
            native=SimpleNamespace(app=self.application),
        )

    def create_runtime_from_state(self, _state: object) -> ProviderRuntime:
        return self.create_runtime()

    def load_runtime(self, _path: object = None) -> ProviderRuntime:
        return self.create_runtime()


class UpstreamLoginBudgetTests(unittest.TestCase):
    def test_web_post_shares_one_deadline_and_restores_provider_default(self) -> None:
        request, body, persistence = _login_request()
        request._body = body
        provider = _TimeoutProvider()
        store = SessionStore(runtime_provider=provider, auto_heartbeat=False)
        self.addCleanup(store.close)
        with patch.object(bff_server, "STORE", store), patch.object(bff_server, "RATE_LIMIT_BUCKETS", {}):
            start = time.monotonic()
            response = asyncio.run(web_api._legacy_dispatch(request))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(persistence.login_failures, [])
        self.assertEqual(store.users, {})
        assert provider.application is not None
        auth = provider.application.auth
        self.assertEqual(len(auth.observed_timeouts), 1)
        self.assertGreater(auth.observed_timeouts[0], 40)
        self.assertLessEqual(auth.observed_timeouts[0], 45)
        self.assertAlmostEqual(auth.deadline - start, 45, delta=1)
        self.assertEqual(provider.application.client.timeout, 30)
        self.assertEqual(provider.application.client.close_calls, 1)

    def test_expired_budget_does_not_start_a_password_request(self) -> None:
        provider = _TimeoutProvider()
        store = SessionStore(runtime_provider=provider, auto_heartbeat=False)
        self.addCleanup(store.close)
        with self.assertRaises(ProviderUnavailable):
            store.login_password(None, "13800138000", "test", deadline=time.monotonic() - 1)
        self.assertIsNone(provider.application)
        self.assertFalse(store.users)

    def test_password_capacity_never_queues_or_blocks_other_routes_and_releases_on_error(self) -> None:
        request, body, persistence = _login_request()
        request._body = body
        slots = threading.BoundedSemaphore(1)
        with patch.object(web_api, "_PASSWORD_LOGIN_SLOTS", slots), patch.object(
            web_api, "_legacy_dispatch_sync", side_effect=RuntimeError("stub dispatch")
        ) as dispatch:
            with slots:
                response = asyncio.run(web_api._legacy_dispatch(request))
                self.assertEqual(response.status_code, 503)
                self.assertEqual(json.loads(response.body)["code"], "LOGIN_BUSY")
                dispatch.assert_not_called()
                self.assertEqual(persistence.precheck_calls, 0)
                self.assertEqual(persistence.login_failures, [])
                sms, _, _ = _login_request()
                sms.scope.update(path="/api/auth/sms-login", raw_path=b"/api/auth/sms-login")
                sms._body = b"{}"
                with self.assertRaisesRegex(RuntimeError, "stub dispatch"):
                    asyncio.run(web_api._legacy_dispatch(sms))
                self.assertFalse(hasattr(sms.state, "password_login_deadline"))
            with self.assertRaisesRegex(RuntimeError, "stub dispatch"):
                asyncio.run(web_api._legacy_dispatch(request))
            self.assertTrue(slots.acquire(blocking=False))
            slots.release()

    def test_provider_login_uses_short_budget_and_restores_client_timeout(self) -> None:
        provider = _TimeoutProvider()
        store = SessionStore(
            runtime_provider=provider,
            auto_heartbeat=False,
            upstream_auth_timeout_sec=4,
        )
        self.addCleanup(store.close)

        with self.assertRaises(ProviderUnavailable):
            store.login_password(None, "13800138000", "password")

        assert provider.application is not None
        self.assertEqual(provider.application.auth.observed_timeouts, [4.0])
        self.assertEqual(provider.application.client.timeout, 30)
        self.assertEqual(provider.application.client.close_calls, 1)


class _ProviderOnlyPersistence:
    def __init__(self) -> None:
        self.precheck_calls = 0
        self.local_login_calls = 0
        self.login_failures: list[dict[str, str]] = []

    def require_identity(self, _sid: str) -> None:
        return None

    def rate_limit(self, *_args: object, **_kwargs: object) -> bool:
        return True

    def precheck_login_credentials(self, **_kwargs: object) -> object:
        self.precheck_calls += 1
        return SimpleNamespace(
            normalized_phone="13800138000",
            requires_invite=False,
        )

    def complete_local_password_login(self, **_kwargs: object) -> object:
        self.local_login_calls += 1
        raise AssertionError("provider-only login must never use local credentials")

    def record_login_failure(self, *, phone: str, client_ip: str) -> None:
        self.login_failures.append({"phone": phone, "client_ip": client_ip})

    def capture_product_response(self, **_kwargs: object) -> None:
        return None


class _UnavailableLoginHandler:
    calls = 0

    def __init__(self, **_kwargs: object) -> None:
        type(self).calls += 1

    def do_POST(self) -> None:
        return None

    def finish_capture(self) -> tuple[int, list[tuple[str, str]], bytes]:
        body = json.dumps(
            {
                "ok": False,
                "code": "UPSTREAM_AUTH_UNAVAILABLE",
                "error": "登录服务暂时不可用，请稍后重试",
                "retryable": True,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        return 503, [("Content-Type", "application/json")], body


def _login_request(*, upstream_auth_mode: str = "provider-only") -> tuple[Request, bytes, _ProviderOnlyPersistence]:
    payload = {
        "phone": "13800138000",
        "password": "provider-password",
        "mode": "password",
    }
    raw_body = json.dumps(payload).encode("utf-8")
    persistence = _ProviderOnlyPersistence()
    application = SimpleNamespace(
        state=SimpleNamespace(
            persistence=persistence,
            settings=SimpleNamespace(
                max_request_body_bytes=1024 * 1024,
                trust_proxy_headers=False,
                cookie_secure=False,
                upstream_auth_mode=upstream_auth_mode,
            ),
        )
    )
    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/auth/login",
            "raw_path": b"/api/auth/login",
            "query_string": b"",
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(raw_body)).encode("ascii")),
                (b"host", b"testserver"),
                (b"user-agent", b"provider-only-test"),
            ],
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
            "app": application,
        }
    )
    return request, raw_body, persistence


class LoginChallengeTests(unittest.TestCase):
    def test_history_requires_a_challenge_not_a_timed_account_lock(self) -> None:
        persistence = object.__new__(RuntimePersistence)
        persistence.turnstile = SimpleNamespace(enabled=True, site_key="test-site", verify=Mock(return_value=True))
        persistence.precheck_account = Mock(return_value=object())
        options = {"phone": "13800138000", "client_ip": "127.0.0.1"}
        for count in (0, 1, 2, 5, 30):
            with self.subTest(count=count):
                persistence._login_failure_count = Mock(return_value=count)
                persistence.turnstile.verify.reset_mock()
                state = persistence.login_security_state(**options)
                self.assertEqual(state["required"], count >= 2)
                result = persistence.precheck_login_credentials(**options, turnstile_token="verified")
                self.assertIs(result, persistence.precheck_account.return_value)
                self.assertEqual(persistence.turnstile.verify.call_count, int(count >= 2))

        persistence.turnstile.verify.return_value = False
        persistence.precheck_account.reset_mock()
        with self.assertRaisesRegex(PermissionError, "人机验证"):
            persistence.precheck_login_credentials(**options, turnstile_token="")
        persistence.precheck_account.assert_not_called()


class ProviderOnlyAuthenticationDispatchTests(unittest.TestCase):
    def test_password_redirect_is_not_a_credentials_rejection(self) -> None:
        for status in (302, 307, 308):
            with self.subTest(status=status):
                request, body, persistence = _login_request()
                store = Mock()
                store.login_password.side_effect = ProviderAuthenticationRejected(upstream_status=status)
                with patch.object(bff_server, "STORE", store), patch.object(bff_server, "RATE_LIMIT_BUCKETS", {}):
                    response = web_api._legacy_dispatch_sync(request, body)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(json.loads(response.body)["code"], "UPSTREAM_AUTH_INTERRUPTED")
                self.assertEqual(store.login_password.call_count, 1)
                self.assertEqual(persistence.login_failures, [])
                self.assertNotIn("set-cookie", response.headers)

    def test_sms_login_counts_rejection_but_not_provider_faults_or_request_throttling(self) -> None:
        import httpx

        for upstream, expected in ((-1, 503), (502, 503), (429, 429), (408, 503), (200, 401), (401, 401),
                                   (httpx.ReadError("private-transport-error"), 503)):
            with self.subTest(upstream=upstream):
                request, _, persistence = _login_request()
                request.scope.update(path="/api/auth/sms-login", raw_path=b"/api/auth/sms-login")
                body = json.dumps({"phone": "13800138000", "code": "123456", "accept_terms": True}).encode()
                store = Mock()
                store.get.return_value = None
                user = store.create.return_value
                user.lock = threading.RLock()
                sms_login = user.app.auth.sms_login
                if isinstance(upstream, Exception):
                    sms_login.side_effect = upstream
                else:
                    sms_login.return_value = SimpleNamespace(ok=False, status=upstream, message="private-provider-error")
                with patch.object(bff_server, "STORE", store), patch.object(bff_server, "RATE_LIMIT_BUCKETS", {}):
                    response = web_api._legacy_dispatch_sync(request, body)
                self.assertEqual(response.status_code, expected)
                self.assertEqual(len(persistence.login_failures), int(expected == 401))
                self.assertNotIn(b"private-", response.body)
                self.assertNotIn("set-cookie", response.headers)
                store.drop.assert_called_once_with(user.web_sid)

    def test_request_throttle_is_independent_from_credential_rejections(self) -> None:
        request, body, persistence = _login_request()
        store = Mock()
        store.login_password.side_effect = ProviderUnavailable("timeout", upstream_status=-1)
        with patch.object(bff_server, "STORE", store), patch.object(bff_server, "RATE_LIMIT_BUCKETS", {}):
            results = [web_api._legacy_dispatch_sync(request, body).status_code for _ in range(9)]
        self.assertEqual(results, [503] * 8 + [429])
        self.assertEqual(store.login_password.call_count, 8)
        self.assertEqual(persistence.login_failures, [])

    def test_upstream_unavailable_never_falls_back_to_local_password(self) -> None:
        request, raw_body, persistence = _login_request()
        _UnavailableLoginHandler.calls = 0

        with patch.object(web_api, "CapturingHandler", _UnavailableLoginHandler):
            response = web_api._legacy_dispatch_sync(request, raw_body)

        payload = json.loads(bytes(response.body).decode("utf-8"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(payload["code"], "UPSTREAM_AUTH_UNAVAILABLE")
        self.assertTrue(payload["retryable"])
        self.assertEqual(_UnavailableLoginHandler.calls, 1)
        self.assertEqual(persistence.precheck_calls, 1)
        self.assertEqual(persistence.local_login_calls, 0)
        self.assertEqual(persistence.login_failures, [])

    def test_precheck_errors_do_not_leak_details_or_invent_a_15_minute_lock(self) -> None:
        for path in ("/api/auth/login", "/api/auth/sms-login", "/api/auth/sms-send"):
            with self.subTest(path=path):
                request, raw_body, persistence = _login_request()
                if path != "/api/auth/login":
                    raw_body = json.dumps({"phone": "13800138000", "code": "123456", "accept_terms": True}).encode()
                request.scope.update(path=path, raw_path=path.encode())
                persistence.precheck_login_credentials = Mock(side_effect=RuntimeError("private-internal-error"))
                with patch.object(web_api, "CapturingHandler") as handler:
                    response = web_api._legacy_dispatch_sync(request, raw_body)
                handler.assert_not_called()
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("retry-after", response.headers)
                self.assertNotIn(b"private-internal-error", response.body)
                self.assertEqual(persistence.login_failures, [])

    def test_runtime_defensively_rejects_retired_local_only_mode(self) -> None:
        request, raw_body, persistence = _login_request(
            upstream_auth_mode="local-only"
        )

        with patch.object(
            web_api,
            "CapturingHandler",
            side_effect=AssertionError("retired mode must fail before dispatch"),
        ):
            response = web_api._legacy_dispatch_sync(request, raw_body)

        payload = json.loads(bytes(response.body).decode("utf-8"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(payload["code"], "UPSTREAM_AUTH_MODE_UNSUPPORTED")
        self.assertEqual(persistence.precheck_calls, 0)
        self.assertEqual(persistence.local_login_calls, 0)

    def test_legacy_argon_gate_remains_bounded_but_is_not_a_login_route(self) -> None:
        gate = web_api._LocalPasswordAuthGate(2)

        with gate.claim() as first:
            with gate.claim() as second:
                with gate.claim() as third:
                    self.assertTrue(first)
                    self.assertTrue(second)
                    self.assertFalse(third)


class VerifiedPhoneRegistrationTests(unittest.TestCase):
    """Only synthetic, non-routable provider responses are used."""

    def _dispatch(self, *, body, path="/api/auth/sms-login", invite=False):
        from bbw_protocol.client import ApiResult
        request, _, db = _login_request()
        request.scope.update(path=path, raw_path=path.encode())
        db.precheck_login_credentials = Mock(return_value=SimpleNamespace(
            normalized_phone="13800138000", requires_invite=invite,
        ))
        db.complete_login = Mock(return_value=SimpleNamespace())
        db.begin_pending_login = Mock(return_value=300)
        fresh = Mock(web_sid="a" * 64)
        fresh.lock = threading.RLock()
        fresh.public.return_value = {"user": {"uid": "42", "logged_in": True}}
        fresh.app.session = SimpleNamespace(uid="42", logged_in=True)
        fresh.app.auth.sms_login.return_value = ApiResult(True, 200, "")
        store = Mock()
        store.create.return_value = fresh
        store.get.side_effect = lambda sid: fresh if sid == fresh.web_sid else None
        store.send_sms.return_value = ApiResult(False, 200, "", kind="empty")
        with patch.object(bff_server, "STORE", store), patch.object(bff_server, "RATE_LIMIT_BUCKETS", {}):
            result = web_api._legacy_dispatch_sync(request, json.dumps(body).encode())
        return result, store, db

    def test_same_phone_flow_obeys_web_invite_gate_and_does_not_store_a_password(self):
        for invite in (True, False):
            with self.subTest(invite=invite):
                response, store, db = self._dispatch(invite=invite, body={
                    "phone": "13800138000", "code": "012345", "accept_terms": True,
                    "password": "not-a-password", "uid": "ignored",
                })
                payload = json.loads(response.body)
                self.assertNotIn(b"012345", response.body)
                self.assertNotIn(b"not-a-password", response.body)
                store.create.return_value.app.auth.sms_login.assert_called_once_with("13800138000", "012345")
                store.login_password.assert_not_called()
                if invite:
                    self.assertEqual(response.status_code, 202)
                    self.assertTrue(payload["requires_invite"])
                    self.assertFalse(payload["authenticated"])
                    self.assertNotIn("user", payload)
                    self.assertEqual(db.begin_pending_login.call_args.kwargs["mode"], "sms")
                    self.assertEqual(db.begin_pending_login.call_args.kwargs["password"], "")
                    self.assertEqual(db.begin_pending_login.call_args.kwargs["upstream_uid"], "42")
                    db.complete_login.assert_not_called()
                else:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(payload["user"]["uid"], "42")
                    db.begin_pending_login.assert_not_called()
                    self.assertFalse(db.complete_login.call_args.kwargs["password_verified"])
                    self.assertEqual(db.complete_login.call_args.kwargs["password"], "")

    def test_validation_precedes_sms_and_code_exchange(self):
        valid = {"phone": "13800138000", "code": "001234", "accept_terms": True}
        for patch_body in ({"accept_terms": "true"}, {"phone": "123"}, {"code": "invalid"}, {"code": 123456}):
            result, store, db = self._dispatch(body={**valid, **patch_body})
            self.assertEqual(result.status_code, 400)
            store.create.assert_not_called()
            db.precheck_login_credentials.assert_not_called()
        result, store, _ = self._dispatch(body={"phone": valid["phone"]}, path="/api/auth/sms-send")
        self.assertEqual(result.status_code, 400)
        store.send_sms.assert_not_called()

    def test_empty_send_is_pending_not_resent_or_advertised_as_confirmed(self):
        result, store, _ = self._dispatch(
            body={"phone": "13800138000", "accept_terms": True}, path="/api/auth/sms-send"
        )
        self.assertEqual(result.status_code, 202)
        self.assertTrue(json.loads(result.body)["pending"])
        self.assertFalse(json.loads(result.body)["ok"])
        store.send_sms.assert_called_once()
        self.assertNotIn(b"13800138000", result.body)
        store.create.assert_not_called()

    def test_send_sms_does_not_claim_delivery_on_conflicts_or_gateway_failure(self):
        from bbw_protocol.client import _parse_result
        from bbw_web.sms_auth import send_response
        for status, raw, expected in (
            (200, '{"code":200,"message":"短信发送失败"}', 400),
            (200, '{"code":200,"data":{"success":false}}', 400),
            (200, '{"code":200,"data":false}', 400),
            (200, '{"code":200,"ok":"false"}', 400),
            (200, '{"code":200,"message":"不成功"}', 400),
            (200, '{"code":200,"json":"false"}', 400),
            (200, '{"code":200,"result":false}', 400),
            (200, '{"code":200,"status":"pending"}', 202),
            (200, '{"code":200,"data":{"data":{"success":false}}}', 400),
            (200, '{"code":200,"message":"发送成功","info":"发送失败"}', 400),
            (200, '{"code":200,"message":"发送成功","data":true}', 200),
            (200, '{"code":503}', 202), (504, 'timeout', 202),
            (200, '{"code":429}', 429), (200, '发送成功', 200),
        ):
            data, actual = send_response(_parse_result(status, raw, {}))
            self.assertEqual(actual, expected)
            self.assertEqual(bool(data.get("sent")), expected == 200)

    def test_provider_sms_requires_explicit_verification_not_transport_success(self):
        from bbw_protocol.client import _parse_result
        from bbw_protocol.modules.auth import AuthAPI
        for status, raw in ((200, "{}"), (200, "true"), (200, "200"), (200, "<html>"),
                            (200, ""), (200, '{"code":403}'), (200, '{"code":200,"ok":false}'),
                            (200, '{"code":200,"success":0}'), (200, '{"code":200,"ok":"false"}'),
                            (200, '{"code":200,"message":"验证码已过期"}'),
                            (200, '{"code":200,"message":"验证码不正确"}'), (200, '{"code":200,"data":0}'),
                            (200, '{"code":200,"data":{"data":{"ok":false}}}'),
                            (200, '{"code":200,"message":"ok","msg":"验证失败"}'),
                            (200, '{"code":200,"verified":false}'), (200, '{"code":200,"data":false}'),
                            (200, '{"code":200,"data":{"success":false}}'),
                            (200, '{"code":200,"result":false}'),
                            (200, '{"code":200,"json":"false"}'),
                            (200, '{"code":200,"data":"验证失败"}'),
                            (200, '{"code":200,"reason":"incorrect"}'),
                            (200, '{"code":200,"status":"pending"}'),
                            (200, '{"code":200,"result":{"verified":false}}'),
                            (200, '{"code":200,"data":{"message":"正在审核"}}'),
                            (200, '{"code":200,"error":"Rejected"}'), (502, '{"code":"200"}')):
            with self.subTest(status=status, raw=raw):
                auth = AuthAPI(Mock())
                with patch.object(auth, "sms_verify", return_value=_parse_result(status, raw, {})), \
                     patch.object(auth, "login_onekey") as exchange:
                    self.assertFalse(auth.sms_login("13800138000", "012345").ok)
                    exchange.assert_not_called()

    def test_provider_verifies_code_and_creates_only_one_session(self):
        import httpx
        from urllib.parse import parse_qs
        from bbw_protocol.client import ProtocolClient
        from bbw_protocol.modules.auth import AuthAPI
        client = ProtocolClient()
        client._http.close()
        self.addCleanup(client.close)
        frames = []

        def provider(request):
            fields = parse_qs(request.content.decode())
            frames.append(fields)
            if len(frames) == 1:
                self.assertEqual(fields, {"phone": ["13800138000"], "code": ["012345"]})
                return httpx.Response(200, json={"code": "200", "message": "验证成功。"})
            self.assertEqual(fields["userAccount"], frames[0]["phone"])
            self.assertNotIn("userPassword", fields)
            return httpx.Response(200, json={
                "code": "200", "json": json.dumps({"id": "42", "token": "test-only", "nickname": "小溪", "verified": 0}),
            })

        client._http = httpx.Client(transport=httpx.MockTransport(provider))
        result = AuthAPI(client).sms_login("13800138000", "012345")
        self.assertTrue(result.ok)
        self.assertEqual(client.session.uid, "42")
        self.assertTrue(client.session.logged_in)
        self.assertFalse(client.session.password)
        self.assertEqual(len(frames), 2)

    def test_contradictory_or_incomplete_session_is_not_applied(self):
        from bbw_protocol.client import _parse_result
        from bbw_protocol.modules.auth import AuthAPI
        from bbw_protocol.session import Session

        for response in (
            {"code": 200, "ok": "false", "id": "42", "token": "sample"},
            {"code": 200, "id": "42", "token": ""},
            {"code": 200, "id": "0", "token": "sample"},
            {"code": 200, "id": "42", "token": "null"},
            {"code": 200, "id": "42", "uid": "24", "token": "sample"},
            {"code": 200, "uid": "24", "json": json.dumps({"id": "42", "token": "sample"})},
            {"code": 200, "id": "24", "json": json.dumps({"id": "42", "token": "sample"})},
            {"code": 200, "phone": "13000000000", "json": json.dumps({"id": "42", "token": "sample"})},
            {"code": 200, "json": json.dumps({"id": "42", "userAccount": "13000000000", "token": "sample"})},
            {"code": 200, "id": "42", "phone": "13000000000", "token": "sample"},
            {"code": 200, "json": json.dumps({"ok": False, "id": "42", "token": "sample"})},
            {"code": 200, "json": "[]"}, {"code": 200, "json": "not json"},
        ):
            client = Mock(session=Session())
            client.request.side_effect = [
                _parse_result(200, '{"code":"200"}', {}), _parse_result(200, json.dumps(response), {}),
            ]
            result = AuthAPI(client).sms_login("13800138000", "012345")
            self.assertFalse(result.ok)
            self.assertFalse(client.session.logged_in)


if __name__ == "__main__":
    unittest.main()
