from __future__ import annotations

import logging
import threading
import unittest
import uuid
from contextlib import ExitStack, nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx

from bbw_protocol.adapters.jd_chat import JdChatClient, JdChatResult
from bbw_protocol.adapters.tim_rest import RestResult
from bbw_protocol.client import ApiResult
from bbw_web import bff_server, jobs
from bbw_web.dependency_health import (
    DependencyCircuitBreakerRegistry,
    DependencyCircuitOpen,
    DependencyDeadlineExceeded,
)
from bbw_web.interactive import PresenceCoordinator


class UpstreamDegradationResilienceTests(unittest.TestCase):
    def test_list_and_history_do_not_trip_or_reset_each_others_circuit(self) -> None:
        breakers = DependencyCircuitBreakerRegistry(failure_threshold=1, cooldown_seconds=20)
        app = SimpleNamespace(session=SimpleNamespace(uid="42"))
        client = Mock()
        client.conversations.return_value = JdChatResult(True, 200, [])
        breakers.record_failure("jd-chat", "im-read")

        def read_list():
            return bff_server._jd_recent_conversation_envelope(
                app, client, "42", breakers=breakers, fetch_profiles=False,
            )

        self.assertEqual(read_list()["items"], [])
        self.assertGreater(breakers.retry_after("jd-chat", "im-read"), 0)
        breakers.record_success("jd-chat", "im-read")
        client.conversations.return_value = JdChatResult(False, 502, None)
        with self.assertRaises(RuntimeError):
            read_list()
        with self.assertRaises(DependencyCircuitOpen):
            read_list()
        self.assertEqual(client.conversations.call_count, 2)
        client.history.return_value = JdChatResult(True, 200, [])
        history = bff_server._jd_dependency_call(
            client.history, peer_id="9", provider="jd-chat", domain="im-read", breakers=breakers,
        )
        self.assertTrue(history.ok)
        self.assertGreater(breakers.retry_after("jd-chat", "im-list"), 0)

    def test_jd_transport_timeout_sets_negative_status_and_trips_breaker(self) -> None:
        client = JdChatClient("valid-token", base_url="https://example.invalid")
        try:
            with patch.object(
                client._http,
                "request",
                side_effect=httpx.ReadTimeout("The read operation timed out"),
            ):
                res = client.conversations(timeout=1.0)
            self.assertFalse(res.ok)
            self.assertEqual(res.status_code, -1)
            self.assertTrue(bff_server._dependency_retryable(res))

            missing_tok = JdChatClient("", base_url="https://example.invalid")
            try:
                rejected = missing_tok.conversations(timeout=1.0)
                self.assertEqual(rejected.status_code, 0)
                self.assertFalse(bff_server._dependency_retryable(rejected))
            finally:
                missing_tok.close()

            breakers = DependencyCircuitBreakerRegistry(
                failure_threshold=2,
                failure_window_seconds=60.0,
                cooldown_seconds=30.0,
            )
            with patch.object(
                client._http,
                "request",
                side_effect=httpx.ReadTimeout("The read operation timed out"),
            ):
                bff_server._jd_dependency_call(
                    client.conversations,
                    provider="jd-chat",
                    domain="im-read",
                    breakers=breakers,
                    timeout=1.0,
                )
                bff_server._jd_dependency_call(
                    client.conversations,
                    provider="jd-chat",
                    domain="im-read",
                    breakers=breakers,
                    timeout=1.0,
                )
                self.assertGreater(breakers.retry_after("jd-chat", "im-read"), 0)
                with self.assertRaises(DependencyCircuitOpen):
                    bff_server._jd_dependency_call(
                        client.conversations,
                        provider="jd-chat",
                        domain="im-read",
                        breakers=breakers,
                        timeout=1.0,
                    )
        finally:
            client.close()

    def test_tim_suspension_error_60020_trips_breaker(self) -> None:
        suspended = RestResult(
            ok=False,
            action="recentcontact/get_list",
            error_code=60020,
            error_info="Service suspended",
        )
        self.assertTrue(bff_server._dependency_retryable(suspended))
        self.assertTrue(
            bff_server._dependency_retryable({"ok": False, "error_code": 60020})
        )

    def test_presence_coordinator_suppresses_circuit_open_tracebacks(self) -> None:
        coordinator = PresenceCoordinator(max_workers=1)
        done = threading.Event()
        logger = logging.getLogger("bbw_web.interactive")

        with self.assertLogs(logger, level="DEBUG") as captured:
            coordinator.submit(
                "467615",
                "frontback",
                lambda: (_ for _ in ()).throw(
                    DependencyCircuitOpen("beibeiwu", "presence", 15)
                ),
            )
            coordinator.submit(
                "467615",
                "heartbeat",
                lambda: (
                    done.set(),
                    (_ for _ in ()).throw(DependencyDeadlineExceeded("deadline")),
                ),
            )
            self.assertTrue(done.wait(2.0))
        coordinator.close()

        self.assertFalse(
            any(record.levelno >= logging.ERROR for record in captured.records)
        )

    def test_voice_cancel_is_lock_free_and_uses_circuit_breaker(self) -> None:
        self.assertEqual(
            bff_server._request_lock_mode("POST", "/api/match/voice/cancel"),
            "none",
        )
        self.assertEqual(
            bff_server._request_lock_mode("POST", "/api/match/voice/finish"),
            "none",
        )

        breakers = DependencyCircuitBreakerRegistry(
            failure_threshold=2,
            failure_window_seconds=60.0,
            cooldown_seconds=30.0,
        )
        dns_err = ApiResult(
            False, -1, "", message="[Errno -2] Name or service not known", kind="error"
        )
        calls: list[dict[str, object]] = []
        web_user = SimpleNamespace(
            app=SimpleNamespace(
                session=SimpleNamespace(uid="467615"),
                match=SimpleNamespace(
                    cancel_voice=lambda **kw: calls.append(kw) or dns_err
                ),
            ),
            native=SimpleNamespace(),
            lock=threading.RLock(),
            voice_match_state={},
        )

        responses: list[tuple[int, dict[str, object]]] = []
        for _ in range(3):
            handler = SimpleNamespace(
                path="/api/match/voice/cancel",
                command="POST",
                headers={"Content-Type": "application/json"},
                _check_api_origin=lambda: True,
                _release_request_locks=lambda: None,
                user=lambda _sid: web_user,
                sid=lambda: "sid-1",
                body=lambda: {"force_remote": True},
                ok=lambda payload, status=200, **_kw: responses.append((status, payload)),
                _request_dependency_breakers=breakers,
                _request_id="req-1",
            )
            with patch.object(bff_server, "STORE", object()):
                bff_server.Handler.do_POST(handler)

        self.assertEqual(len(calls), 2)
        self.assertEqual(responses[-1][0], 502)
        self.assertEqual(responses[-1][1]["code"], "DEPENDENCY_CIRCUIT_OPEN")

    def test_sync_account_history_short_circuits_peers_on_tim_60020(self) -> None:
        owner_id = uuid.uuid4()
        account_id = uuid.uuid4()
        roaming_calls: list[str] = []

        class SuspendedTim:
            def recent_contacts(self, *_args, **_kwargs):
                return RestResult(
                    ok=False,
                    action="recentcontact/get_list",
                    error_code=60020,
                    error_info="Service suspended",
                )

            def roaming_messages(self, sender, *_args, **_kwargs):
                roaming_calls.append(sender)
                return RestResult(
                    ok=False,
                    action="openim/admin_getroammsg",
                    error_code=60020,
                    error_info="Service suspended",
                )

            def close(self) -> None:
                return None

        with ExitStack() as stack:
            patches = {
                "session_scope": Mock(side_effect=lambda: nullcontext(SimpleNamespace())),
                "_load_owner_binding": Mock(
                    return_value=(
                        SimpleNamespace(profile={}),
                        SimpleNamespace(sync_enabled=True, upstream_uid="467615"),
                    )
                ),
                "SyncCursorRepository": Mock(
                    return_value=SimpleNamespace(get=lambda *_args: None)
                ),
                "_active_owner_ids": Mock(return_value={owner_id}),
                "_durable_message_conversations": Mock(
                    return_value=[
                        {"peer_id": "101"},
                        {"peer_id": "102"},
                        {"peer_id": "103"},
                    ]
                ),
                "ingest_history_response": Mock(return_value={"conversations": 3}),
                "_save_sync_result": Mock(),
            }
            for name, value in patches.items():
                stack.enter_context(patch.object(jobs, name, value))
            res = jobs.sync_account_history(
                str(owner_id),
                str(account_id),
                transport_factory=lambda: SuspendedTim(),
            )

        # Injecting a TIM transport must not fall through to live JD. A
        # short-circuit is not a successful remote history reconciliation.
        self.assertFalse(res["ok"])
        self.assertEqual(res["history_reason"], "tim_suspended")
        self.assertTrue(res["degraded"])
        self.assertEqual(roaming_calls, [])
        self.assertEqual(res["peer_errors"], 0)
        self.assertFalse(patches["_save_sync_result"].call_args.kwargs["succeeded"])



class LogAuditRemediationRegressionTests(unittest.TestCase):
    def test_protocol_redis_endpoint_defaults_to_applet_host(self) -> None:
        from bbw_protocol import client as protocol_client
        from bbw_protocol.app import BeibeiwuApp

        self.assertEqual(protocol_client.REDIS, protocol_client.APPLET)
        app = BeibeiwuApp()
        self.assertTrue(
            app.client.redis_url("removeXiaobeiMatch").startswith(
                protocol_client.APPLET + "?"
            )
        )
        captured_urls = []
        app.client.call_url = lambda url, *args, **kwargs: captured_urls.append(url)
        app.misc.front_or_back("1")
        self.assertEqual(
            captured_urls,
            [app.client.redis_url("xiaobeifrontorback", i="999999")],
        )

    def test_archive_batch_skips_reenqueue_when_job_already_finished(self) -> None:
        import uuid
        from bbw_web.persistence import RuntimePersistence

        enqueued = []

        class FakeQueueWithStatus:
            def __init__(self, status: str | None) -> None:
                self.status = status

            def fetch_job(self, _job_id: str):
                if self.status is None:
                    return None
                return SimpleNamespace(get_status=lambda **_kw: self.status)

            def enqueue(self, *args, **kwargs):
                enqueued.append((args, kwargs))

        identity = SimpleNamespace(
            user_id=uuid.uuid4(),
            external_account_id=uuid.uuid4(),
            upstream_uid="42",
        )
        payloads = [{"idempotency_key": "web-message:test:1"}]
        p = RuntimePersistence.__new__(RuntimePersistence)

        p.default_queue = FakeQueueWithStatus("finished")
        self.assertFalse(
            p.enqueue_message_archive_batch(
                identity=identity, payloads=payloads, client_ip="127.0.0.1"
            )
        )
        self.assertEqual(enqueued, [])

        p.default_queue = FakeQueueWithStatus("failed")
        self.assertTrue(
            p.enqueue_message_archive_batch(
                identity=identity, payloads=payloads, client_ip="127.0.0.1"
            )
        )
        self.assertEqual(len(enqueued), 1)

    def test_retryable_dependency_failure_logs_at_warning_level(self) -> None:
        from bbw_protocol.client import ApiResult
        from bbw_web import bff_server

        with patch.object(bff_server.LOGGER, "warning") as warning:
            bff_server._dependency_call(
                lambda: ApiResult(False, 503, "", code="UPSTREAM", kind="error"),
                provider="beibeiwu",
                domain="presence",
                request_id="req-warn",
            )
        warning.assert_called_once()
        self.assertIn('"outcome": "retryable_failure"', warning.call_args.args[0])
        self.assertIn('"failure_class": "server_error"', warning.call_args.args[0])

    def test_jd_failure_diagnostics_have_no_content_or_error_strings(self) -> None:
        for status, kind in [(-1, "transport"), (429, "rate_limited"), (504, "server_error")]:
            with self.subTest(status=status), patch.object(bff_server.LOGGER, "warning") as warning:
                bff_server._dependency_call(
                    lambda: JdChatResult(False, status, {"body": "private"}, "private"),
                    provider="jd-chat", domain="im-list",
                )
                logged = warning.call_args.args[0]
                self.assertIn(f'"failure_class": "{kind}"', logged)
                if status == 504:
                    self.assertIn('"failure_http_status": 504', logged)
                else:
                    self.assertNotIn("failure_http_status", logged)
                self.assertNotIn("private", logged)


if __name__ == "__main__":
    unittest.main()
