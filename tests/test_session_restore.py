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

    def test_disposing_an_expired_or_replaced_runtime_never_holds_the_session_map(self):
        for action in ("drop", "get", "purge", "replace"):
            with self.subTest(action=action):
                old, live = _user("old"), _user("live")
                self.store.put(old)
                self.store.put(live)
                entered, release = threading.Event(), threading.Event()
                old.app.client.close.side_effect = lambda: (entered.set(), release.wait(5))
                if action in {"get", "purge"}:
                    old.last_seen = 0
                work = self.pool.submit({
                    "get": lambda: self.store.get("old"), "purge": self.store.purge_expired,
                    "drop": lambda: self.store.drop("old"), "replace": lambda: self.store.put(_user("old")),
                }[action])
                try:
                    self.assertTrue(entered.wait(2))
                    self.assertIs(self.pool.submit(self.store.get, "live").result(timeout=1), live)
                    self.assertIsNot(self.store.get("old"), old)
                    self.assertTrue(old.runtime_retired)
                finally:
                    release.set()
                    work.result(timeout=2)
                self.store.drop("old")
                old.app.client.close.assert_called_once()

    def test_password_switch_publishes_a_clean_runtime_only_after_commit(self):
        from bbw_protocol.session import Session

        def runtime():
            session = Session()
            def authenticate(*_args, **_kwargs):
                session.uid, session.token = "72", "new"
                return SimpleNamespace(ok=True)
            app = SimpleNamespace(session=session, auth=SimpleNamespace(login_password=authenticate),
                                  set_device=Mock(), whoami=session.summary, client=Mock(timeout=8))
            return SimpleNamespace(app=app, native=None)

        self.store.runtime_provider = SimpleNamespace(create_runtime=runtime)
        self.store.auto_heartbeat = False
        first = self.store.create()
        first.app.session.uid, first.app.session.token = "42", "old"
        first.private_remarks = ("42", {"33": "仅原账号可见"})
        first.voice_match_state["state"] = "waiting"
        first.match_history.append({"id": "old"})
        first.profile_cache["33"] = (0, {"nickname": "old"})
        original_sid = first.web_sid

        def complete(**kwargs):
            self.assertIs(self.store.get(original_sid), first)
            user = kwargs["web_user"]
            self.assertIsNot(first, user)
            self.assertFalse(user.private_remarks or user.voice_match_state or user.match_history or user.profile_cache)
            self.assertEqual(user.app.session.uid, "72")
            return UserIdentity(uuid.uuid4(), uuid.uuid4(), "72")

        db = SimpleNamespace(
            require_identity=lambda _sid: UserIdentity(uuid.uuid4(), uuid.uuid4(), "42"),
            precheck_login_credentials=Mock(return_value=SimpleNamespace(requires_invite=False)),
            rate_limit=Mock(return_value=True), capture_product_response=Mock(),
            complete_login=Mock(side_effect=complete), cancel_pending_login=Mock(), revoke_session=Mock(),
        )
        settings = SimpleNamespace(cookie_secure=False, trust_proxy_headers=False, upstream_auth_mode="provider-only")
        request = Request({
            "type": "http", "method": "POST", "path": "/api/auth/login", "query_string": b"",
            "headers": [(b"cookie", f"{bff_server.COOKIE_NAME}={original_sid}".encode()),
                        (b"host", b"localhost"), (b"content-type", b"application/json")],
            "app": SimpleNamespace(state=SimpleNamespace(persistence=db, settings=settings)),
            "client": ("127.0.0.1", 1234), "scheme": "http",
        })
        with patch.object(bff_server, "STORE", self.store):
            payload = b'{"phone":"13900000001","password":"synthetic"}'
            with patch.object(db, "complete_login", side_effect=RuntimeError("rollback")):
                self.assertEqual(api._legacy_dispatch_sync(request, payload).status_code, 503)
            self.assertIs(self.store.get(original_sid), first)
            self.assertEqual(first.app.session.uid, "42")
            first.app.client.close.assert_not_called()
            response = api._legacy_dispatch_sync(request, payload)
        self.assertEqual(response.status_code, 200, response.body)
        self.assertIsNone(self.store.get(original_sid))
        first.app.client.close.assert_called_once()
        self.assertEqual(len(self.store.users), 1)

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
