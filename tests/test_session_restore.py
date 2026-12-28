"""Exercise in-process session ownership without sockets or a database."""

import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock, patch

from starlette.requests import Request

from bbw_web import api, bff_server
from bbw_web.persistence import UserIdentity
from bbw_web.store import SessionStore, WebUser


def _user(sid):
    return WebUser(
        web_sid=sid,
        app=SimpleNamespace(client=Mock()),
        native=SimpleNamespace(jd_chat=Mock(), tim_rest=Mock()),
    )


class SessionRestoreTests(unittest.TestCase):
    def setUp(self):
        self.store = SessionStore(runtime_provider=SimpleNamespace())
        self.entered = threading.Event()
        self.release = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.addCleanup(self.store.close)
        self.addCleanup(self.pool.shutdown)
        self.addCleanup(self.release.set)
        self.candidate = _user("sid")
        self.loader = Mock(side_effect=self._load)

    def _load(self, sid):
        self.entered.set()
        if not self.release.wait(5):
            raise AssertionError("restore stalled")
        return self.candidate

    def start_restore(self):
        work = self.pool.submit(self.store.get_or_restore, "sid", self.loader)
        self.assertTrue(self.entered.wait(2))
        return work

    def test_cold_live_requests_share_runtime_and_other_sessions_can_progress(self):
        persistence = SimpleNamespace(
            require_identity=Mock(return_value=SimpleNamespace(user_id="owner", upstream_uid="42")),
            rate_limit=Mock(return_value=True),
            restore_web_user=self.loader,
        )
        app = SimpleNamespace(state=SimpleNamespace(settings=SimpleNamespace(), persistence=persistence))

        def poll():
            return api._legacy_dispatch_sync(Request({
                "type": "http", "method": "GET", "path": "/api/im/live", "query_string": b"",
                "headers": [(b"cookie", f"{bff_server.COOKIE_NAME}=sid".encode())],
                "app": app, "client": ("127.0.0.1", 1234), "scheme": "http",
            }), b"")

        with patch.object(bff_server, "STORE", self.store), patch(
            "bbw_web.jd_live.live_messages", return_value=(200, {"ok": True})
        ) as live:
            first = self.pool.submit(poll)
            self.assertTrue(self.entered.wait(2))
            try:
                second = self.pool.submit(poll)
                other = self.pool.submit(self.store.get_or_restore, "other", _user)
                self.assertEqual(other.result(timeout=2).web_sid, "other")
            finally:
                self.release.set()
            self.assertEqual([f.result(timeout=2).status_code for f in (first, second)], [200, 200])
            self.assertEqual(live.call_count, 2)
            self.assertTrue(all(call.kwargs["user"] is self.candidate for call in live.call_args_list))
            self.loader.assert_called_once_with("sid")
            self.assertIs(self.store.get_or_restore("sid", self.fail), self.candidate)

    def test_drop_during_restore_cannot_resurrect_session_or_leak_clients(self):
        first = self.start_restore()
        self.store.drop("sid")
        self.release.set()
        self.assertIsNone(first.result(timeout=2))
        self.assertIsNone(self.store.get("sid"))
        self.candidate.app.client.close.assert_called_once()
        self.candidate.native.jd_chat.close.assert_called_once()
        self.candidate.native.tim_rest.close.assert_called_once()

    def test_logout_invalidates_restore_started_during_durable_revocation(self):
        old = _user("sid")
        old.app.auth = SimpleNamespace(logout=Mock(return_value=SimpleNamespace(ok=True)))
        old.app.session = SimpleNamespace(uid="42", logged_in=True)
        self.store.put(old)
        late = []

        def revoke(_sid):
            self.assertIsNone(self.store.get("sid"))
            late.append(self.start_restore())

        persistence = SimpleNamespace(
            require_identity=Mock(return_value=UserIdentity(uuid.uuid4(), uuid.uuid4(), "42")),
            rate_limit=Mock(return_value=True), revoke_session=revoke,
            capture_product_response=Mock(return_value=False),
        )
        settings = SimpleNamespace(cookie_secure=False, trust_proxy_headers=False)
        app = SimpleNamespace(state=SimpleNamespace(settings=settings, persistence=persistence))
        request = Request({
            "type": "http", "method": "POST", "path": "/api/auth/logout", "query_string": b"",
            "headers": [(b"cookie", f"{bff_server.COOKIE_NAME}=sid".encode()), (b"host", b"localhost"),
                        (b"content-type", b"application/json")],
            "app": app, "client": ("127.0.0.1", 1234), "scheme": "http",
        })
        with patch.object(bff_server, "STORE", self.store):
            response = api._legacy_dispatch_sync(request, b"{}")
        self.release.set()
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(late[0].result(timeout=2))
        self.assertIsNone(self.store.get("sid"))
        old.native.jd_chat.close.assert_called_once()
        self.candidate.native.jd_chat.close.assert_called_once()

    def test_shutdown_during_restore_disposes_late_runtime(self):
        first = self.start_restore()
        self.store.close()
        self.release.set()
        self.assertIsNone(first.result(timeout=2))
        self.assertIsNone(self.store.get("sid"))
        self.candidate.native.jd_chat.close.assert_called_once()

    def test_put_wins_over_late_restore(self):
        first = self.start_restore()
        explicit = _user("sid")
        self.store.put(explicit)
        self.release.set()
        self.assertIs(first.result(timeout=2), explicit)
        self.assertIs(self.store.get("sid"), explicit)
        self.candidate.native.jd_chat.close.assert_called_once()
        explicit.native.jd_chat.close.assert_not_called()

    def test_mismatched_runtime_is_disposed_and_never_published(self):
        self.candidate.web_sid = "another"
        self.release.set()
        self.assertIsNone(self.store.get_or_restore("sid", self.loader))
        self.assertFalse(self.store.users)
        self.candidate.native.jd_chat.close.assert_called_once()

    def test_error_is_shared_by_waiters_but_does_not_poison_future_attempts(self):
        def fail(sid):
            self._load(sid)
            raise RuntimeError("storage unavailable")

        self.loader.side_effect = fail
        first = self.start_restore()
        # Signal only after the second caller is actually waiting on this flight.
        waiting = threading.Event()
        flight = self.store._restores["sid"]
        get_result = flight.result

        def observed_result():
            waiting.set()
            return get_result()

        with patch.object(flight, "result", observed_result):
            second = self.pool.submit(self.store.get_or_restore, "sid", self.loader)
            self.assertTrue(waiting.wait(2))
            self.release.set()
            for task in (first, second):
                with self.assertRaisesRegex(RuntimeError, "storage unavailable"):
                    task.result(timeout=2)
        self.loader.assert_called_once()
        self.assertFalse(self.store._restores)
        self.assertIsNone(self.store.get_or_restore("sid", lambda sid: None))
        self.assertEqual(self.store.get_or_restore("sid", _user).web_sid, "sid")
