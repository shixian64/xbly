from __future__ import annotations

import json
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from bbw_protocol.adapters import jd_chat
from bbw_protocol.adapters.jd_chat import JdChatClient
from bbw_web import jobs
from bbw_web.persistence import RuntimePersistence


class _MemoryRedis:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, **_kwargs):
        self.values[key] = value
        return True

    def lock(self, *_args, **_kwargs):
        return SimpleNamespace(acquire=lambda **_kwargs: True, release=lambda: None)

    def close(self):
        pass


class TimReadIntentRegressionTests(unittest.TestCase):
    def setUp(self):
        self.persistence = RuntimePersistence.__new__(RuntimePersistence)
        self.persistence.settings = SimpleNamespace(redis_prefix="test", redis_url="redis://unused")
        self.persistence.redis = _MemoryRedis()
        self.persistence.default_queue = Mock()
        self.transport = SimpleNamespace(
            mark_c2c_read=Mock(return_value=SimpleNamespace(ok=True)),
            sync_c2c_message_read_receipts=Mock(return_value=SimpleNamespace(ok=True, data={})),
            close=Mock(),
        )
        self.state_key = self.persistence._tim_read_state_key("42", "9")

    def enqueue(self, receipts=()):
        return self.persistence.enqueue_tim_read_sync(
            account_uid="42", peers=["9"], receipt_messages=receipts,
        )

    def run_worker(self):
        with patch.object(jobs, "get_settings", return_value=self.persistence.settings), patch.object(
            jobs.Redis, "from_url", return_value=self.persistence.redis,
        ), patch.object(jobs, "_default_message_read_transport", return_value=self.transport):
            return jobs.sync_tim_conversation_read(self.state_key)

    def test_later_read_with_identical_receipts_is_a_new_intent(self):
        # A later visit must clear newly arrived messages even when the browser
        # has no per-message receipt snapshot, including within the same second.
        with patch("bbw_web.persistence.time.time", return_value=1800000000.0):
            first = self.enqueue()
            self.run_worker()
            second = self.enqueue()
            self.run_worker()
        self.assertEqual(self.transport.mark_c2c_read.call_count, 2)
        self.assertNotEqual(first["job_ids"], second["job_ids"])

    def test_replaying_one_queued_intent_does_not_repeat_upstream_calls(self):
        self.enqueue()
        self.run_worker()
        replay = self.run_worker()
        self.assertEqual(replay["reason"], "already_synced")
        self.transport.mark_c2c_read.assert_called_once_with("42", "9")

    def test_pending_jobs_coalesce_to_latest_intent(self):
        self.enqueue()
        self.enqueue()
        self.run_worker()
        self.run_worker()
        self.transport.mark_c2c_read.assert_called_once_with("42", "9")

    def test_new_identical_intent_during_dispatch_is_not_lost(self):
        self.enqueue()
        def dispatch(*_args):
            if self.transport.mark_c2c_read.call_count == 1:
                self.enqueue()
            return SimpleNamespace(ok=True)
        self.transport.mark_c2c_read.side_effect = dispatch
        result = self.run_worker()
        self.assertEqual(self.transport.mark_c2c_read.call_count, 2)
        self.assertEqual(len(result["processed_versions"]), 2)
        self.assertEqual(len(set(result["processed_versions"])), 2)

    def test_receipt_snapshot_aba_does_not_reuse_old_intent(self):
        self.enqueue([{"MsgSequence": 1}])
        self.run_worker()
        self.enqueue([{"MsgSequence": 2}])
        self.enqueue([{"MsgSequence": 1}])
        self.run_worker()
        self.assertEqual(self.transport.mark_c2c_read.call_count, 2)


class JdAckCorrelationRegressionTests(unittest.TestCase):
    def send(self, frames, *, interrupt=""):
        sent = []
        pending = list(frames)
        class Socket:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                if interrupt == "close":
                    raise ConnectionError("close failed")

            async def send(self, value):
                sent.append(json.loads(value))
                if interrupt == "write":
                    raise ConnectionError()

            async def recv(self):
                if interrupt == "await_ack":
                    raise ConnectionError("connection closed before ACK")
                if not pending:
                    raise TimeoutError()
                item = pending.pop(0)
                if callable(item):
                    item = item(sent[0]["messageId"])
                return item if isinstance(item, (str, bytes)) else json.dumps(item)

        client = JdChatClient("test-only-token", base_url="https://example.invalid")
        try:
            with patch.dict(sys.modules, {"websockets": SimpleNamespace(connect=lambda *_args, **_kwargs: Socket())}), patch.object(
                client, "_request", side_effect=AssertionError("HTTP fallback would duplicate the message"),
            ):
                result = client.send_text("42", "9", "hello", client_message_id="client-1")
                self.assertEqual(len(sent), 1)
                return result
        finally:
            client.close()

    def test_close_failure_does_not_erase_the_correlated_receipt(self):
        for kind in ("ACK", "NACK"):
            with self.subTest(kind=kind):
                result = self.send([lambda mid: {"type": kind, "messageId": mid}], interrupt="close")
                self.assertEqual(result.ok, kind == "ACK")
                self.assertEqual(result.data["ack"]["type"], kind)
                self.assertFalse(result.data["delivery_uncertain"])
        stale = self.send([{"type": "ACK", "messageId": "old"}], interrupt="close")
        self.assertFalse(stale.ok)
        self.assertTrue(stale.data["delivery_uncertain"])

    def test_interrupted_write_and_ack_wait_are_pending_not_a_retry(self):
        for stage in ("write", "await_ack"):
            with self.subTest(stage=stage):
                result = self.send([], interrupt=stage)
                self.assertFalse(result.ok)
                self.assertTrue(result.data["delivery_uncertain"])
                self.assertTrue(result.data["ws_sent"])
                self.assertEqual(result.data["ws_stage"], stage)

    def test_binary_ack_and_controls_do_not_lose_the_matching_message(self):
        for before in ([], ["PONG"], [b"\\xff", "{", "null", {"type": "PRESENCE"}],
                       [b'{"type":"NACK","messageId":"old"}']):
            with self.subTest(frame_count=len(before)):
                result = self.send([
                    *before,
                    lambda mid: json.dumps({"data": {"type": "ACK", "content": mid}}).encode(),
                ])
                self.assertTrue(result.ok)
                self.assertEqual(result.data["messageId"], result.data["ack"]["content"])

    def test_heartbeat_cannot_abort_waiting_for_a_text_ack(self):
        result = self.send(["PONG", lambda mid: {"type": "ACK", "messageId": mid}])
        self.assertTrue(result.ok)

    def test_binary_nack_matches_the_right_message(self):
        result = self.send([lambda mid: json.dumps({"type": "NACK", "messageId": mid}).encode()])
        self.assertFalse(result.ok)
        self.assertTrue(result.data["delivery_rejected"])
        self.assertFalse(result.data["delivery_uncertain"])

    def test_only_heartbeat_malformed_and_stale_ack_remains_pending(self):
        result = self.send(["PONG", b"not-json", b'{"type":"ACK","content":"another"}'])
        self.assertEqual(result.status_code, 504)
        self.assertTrue(result.data["delivery_uncertain"])
        self.assertNotIn("delivery_rejected", result.data)

    def test_receipt_diagnostics_are_fixed_and_do_not_log_message_data(self):
        from bbw_web.message_sender import ChatSender

        for status, receipt, reason in (
            (504, {"ws_sent": True}, "ack_timeout"),
            (502, {"ws_sent": True}, "ws_unconfirmed"),
            (502, {"ws_sent": True, "ws_stage": "write"}, "ws_write_interrupted"),
            (502, {"ws_sent": True, "ws_stage": "await_ack"}, "ws_ack_interrupted"),
            (502, {"ws_sent": True, "ws_stage": "synthetic-private-value"}, "ws_unconfirmed"),
            (200, {"ws_sent": True, "ack": {"status": "unknown"}}, "ack_unverified"),
            (202, {}, "provider_pending"),
            (502, {}, "unverified_response"),
        ):
            receipt.update(messageId="synthetic-provider-id", delivery_uncertain=True,
                           content="synthetic-message-body")
            adapter = Mock()
            adapter.send_text.return_value = jd_chat.JdChatResult(
                False, status, receipt, "synthetic-exception-text",
            )
            sender = ChatSender(SimpleNamespace(jd_chat=adapter), "42", "9", "test-client-id")
            with self.assertLogs("bbw_web.message_sender", level="WARNING") as logs:
                reply, code = sender.send_text(
                    "test-message", quote={}, local_only=False, local_sender=None,
                    history_mirror=Mock(side_effect=AssertionError("no fallback write")),
                )
            self.assertEqual([rec.getMessage() for rec in logs.records], ["jd_send_pending reason=" + reason])
            self.assertEqual((code, reply["delivery"], reply["retryable"]), (202, "pending", False))
            self.assertEqual(reply["message_id"], "synthetic-provider-id")
            adapter.send_text.assert_called_once()

    def test_unrelated_ack_is_skipped_until_current_ack(self):
        result = self.send([
            {"type": "ACK", "content": "previous-message"},
            lambda message_id: {"type": "ACK", "content": message_id},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_unrelated_negative_ack_cannot_reject_current_message(self):
        result = self.send([
            {"type": "NACK", "messageId": "previous-message", "content": "rejected"},
            lambda message_id: {"type": "ACK", "content": message_id},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_explicit_ack_identity_takes_precedence_over_human_content(self):
        result = self.send([
            lambda message_id: {"type": "ACK", "messageId": message_id, "content": "accepted"},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_notifications_do_not_consume_the_ack_wait_budget(self):
        result = self.send([
            *[{"type": "PRESENCE", "content": "online"}] * 4,
            lambda message_id: {"type": "ACK", "content": message_id},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_busy_socket_cannot_extend_the_total_ack_deadline(self):
        ticks = iter(range(10))
        clock = SimpleNamespace(time=lambda: 1800000000.0, monotonic=lambda: next(ticks))
        with patch.object(jd_chat, "time", clock):
            result = self.send([{"type": "PRESENCE", "content": "online"}] * 10)
        self.assertFalse(result.ok)
        self.assertEqual(result.status_code, 504)
        self.assertTrue(result.data["delivery_uncertain"])

    def test_matching_ack_just_after_three_seconds_can_still_confirm_without_resending(self):
        ticks = iter([0, 0.1, 3.8])
        clock = SimpleNamespace(time=lambda: 1800000000.0, monotonic=lambda: next(ticks))
        with patch.object(jd_chat, "time", clock):
            result = self.send(["PONG", lambda mid: {"type": "ACK", "content": mid}])
        self.assertTrue(result.ok, result.error_info)

    def test_ack_data_matches_original_message_not_the_control_frame(self):
        result = self.send([
            {"type": "ACK", "data": {"messageId": "previous"}},
            lambda mid: {"type": "ACK", "messageId": "ack-frame", "data": {"messageId": mid}},
        ])
        self.assertTrue(result.ok, result.error_info)
        self.assertEqual(result.data["messageId"], result.data["ack"]["data"]["messageId"])
        unrelated = self.send([
            lambda mid: {"type": "ACK", "messageId": mid, "data": {"messageId": "other"}},
        ])
        self.assertFalse(unrelated.ok)
        self.assertTrue(unrelated.data["delivery_uncertain"])

    def test_uncorrelated_nack_alone_does_not_authorize_resend(self):
        for frame in ({"type": "NACK"}, {"type": "NACK", "content": "rejected"},
                      {"type": "NACK", "messageId": "unrelated", "content": "rejected"}):
            with self.subTest(frame=frame):
                # send() also fails the test on a second write or HTTP fallback.
                result = self.send([frame])
                self.assertFalse(result.ok)
                self.assertTrue(result.data["delivery_uncertain"])
                self.assertFalse(result.data.get("delivery_rejected"))

    def test_negative_ack_requires_correlation_and_no_conflicting_flags(self):
        confirmed = self.send([
            {"type": "NACK", "content": "not our ID"},
            {"type": "ACK", "messageId": "old", "success": False},
            lambda mid: {"type": "ACK", "messageId": mid, "ok": True},
        ])
        self.assertTrue(confirmed.ok)
        wrapped = self.send([lambda mid: {"success": False, "data": {"type": "ACK", "messageId": mid}}])
        self.assertFalse(wrapped.ok)
        conflicting = self.send([lambda mid: {"type": "ACK", "messageId": mid, "success": False, "ok": True}])
        self.assertFalse(conflicting.ok)
        self.assertTrue(conflicting.data["delivery_uncertain"])

    def test_nested_negative_ack_is_neither_success_nor_a_rejection_of_another_write(self):
        for negative in ({"type": "NACK"}, {"status": "REJECTED"}, {"ok": False}, {"success": False}):
            with self.subTest(negative=negative):
                result = self.send([
                    {"type": "ACK", "data": {"messageId": "previous", **negative}},
                    lambda mid: {"type": "ACK", "messageId": "control", "data": {"messageId": mid, **negative}},
                ])
                self.assertFalse(result.ok)
                self.assertTrue(result.data["delivery_rejected"])
                self.assertNotEqual(result.data["ack"]["data"]["messageId"], "previous")

    def test_apk_content_identity_is_preserved_when_ack_has_own_id(self):
        result = self.send([
            lambda message_id: {"type": "ACK", "messageId": "ack-frame-id", "content": message_id},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_nested_ack_and_structured_content_are_correlated(self):
        result = self.send([
            {"data": {"type": "ACK", "content": {"messageId": "previous-message"}}},
            lambda message_id: {"data": {"type": "ACK", "content": {"messageId": message_id}}},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_unrelated_ack_without_confirmation_remains_uncertain(self):
        result = self.send([{"type": "ACK", "content": "previous-message"}] * 3)
        self.assertFalse(result.ok)
        self.assertTrue(result.data["delivery_uncertain"])

    def test_current_negative_ack_still_reports_rejection(self):
        result = self.send([
            lambda message_id: {"type": "NACK", "messageId": message_id, "content": "rejected"},
        ])
        self.assertFalse(result.ok)
        self.assertTrue(result.data["delivery_rejected"])
        self.assertFalse(result.data["delivery_uncertain"])



class UnreadRegressionFixesTests(unittest.TestCase):
    def test_concurrent_read_cannot_replace_the_socket_waiting_for_a_message_ack(self):
        devices, receipts = [], []
        session = SimpleNamespace(uid="42", token="local-test", device_id="web-original")
        client = JdChatClient(session=session, base_url="https://example.invalid")
        self.addCleanup(client.close)

        class Socket:
            def __init__(self, url, **_kwargs):
                self.device = parse_qs(urlsplit(url).query)["deviceId"][0]

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

            async def send(self, value):
                self.frame = json.loads(value)
                devices.append((self.frame["type"], self.device))

            async def recv(self):
                if self.frame["type"] != "READ_RECEIPT":
                    receipts.append(client.send_read_receipt_ws("42", ["9"]))
                    if devices[-1][1] == self.device:
                        raise ConnectionError("same-device connection replaced")
                return json.dumps({"type": "ACK", "content": self.frame["messageId"]})

        with patch.dict(sys.modules, {"websockets": SimpleNamespace(connect=Socket)}), patch.object(
            client, "_request", side_effect=AssertionError("no second delivery"),
        ):
            text = client.send_text("42", "9", "synthetic")
            image = client.send_image("42", "9", image_url="https://example.invalid/img.png")
        self.assertTrue(text.ok and image.ok and all(r.ok for r in receipts))
        self.assertEqual([kind for kind, _ in devices], ["TEXT", "READ_RECEIPT", "IMAGE", "READ_RECEIPT"])
        self.assertEqual(devices[0][1], devices[2][1])
        self.assertEqual(devices[1][1], devices[3][1])
        self.assertNotEqual(devices[0][1], devices[1][1])
        self.assertEqual(session.device_id, "web-original")

    def test_binary_read_rejection_is_recognized_even_after_unrelated_control(self):
        sent, frames = [], ["PONG", b'{"type":"NACK","messageId":"unrelated"}']

        class Socket:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

            async def send(self, value):
                sent.append(json.loads(value))
                frames.append(json.dumps({
                    "data": {"type": "NACK", "messageId": sent[-1]["messageId"]},
                }).encode())

            async def recv(self):
                if not frames:
                    raise TimeoutError()
                return frames.pop(0)

        client = JdChatClient("test-only-token", base_url="https://example.invalid")
        self.addCleanup(client.close)
        with patch.dict(sys.modules, {"websockets": SimpleNamespace(connect=lambda *_a, **_kw: Socket())}):
            result = client.send_read_receipt_ws("42", ["9"])
        self.assertFalse(result.ok)
        self.assertEqual(len(sent), 1)
        self.assertEqual(frames, [])

    def test_read_receipts_preserve_wrapped_decisions_and_ignore_unrelated_failures(self):
        class Socket:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

            async def send(self, value):
                mid = json.loads(value)["messageId"]
                self.frames = [
                    {"success": False, "data": {"type": "ACK", "messageId": "other"}},
                    {**fields, "data": {"type": "ACK", "messageId": mid}},
                ]

            async def recv(self):
                return json.dumps(self.frames.pop(0))

        client = JdChatClient("test-only", base_url="https://example.invalid")
        self.addCleanup(client.close)
        for fields, expected in (
            ({"success": False}, False),
            ({"delivery": "sent", "status": "PENDING"}, False),
            ({"success": True}, True),
        ):
            with self.subTest(fields=fields), patch.dict(
                sys.modules, {"websockets": SimpleNamespace(connect=lambda *_a, **_kw: Socket())},
            ):
                self.assertIs(client.send_read_receipt_ws("42", ["9"]).ok, expected)

    def test_jd_send_read_receipt_ws_matches_apk_v162_frame_contract(self):
        sent = []
        captured_urls = []

        class Socket:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

            async def send(self, value):
                sent.append(json.loads(value))

            async def recv(self):
                raise TimeoutError("control frame expects no ACK")

        def fake_connect(url, **_kwargs):
            captured_urls.append(url)
            return Socket()

        session = SimpleNamespace(uid="42", token="test-token", raw_user={}, device_id="web-fixed-dev")
        client = JdChatClient("test-token", session=session, base_url="https://test.banghua.xin")
        try:
            with patch.dict(sys.modules, {"websockets": SimpleNamespace(connect=fake_connect)}):
                outcome = client.send_read_receipt_ws(
                    "42", ["717476", "11375", "717476", "42"], device_id=session.device_id,
                )
        finally:
            client.close()

        self.assertTrue(outcome.ok, outcome.error_info)
        self.assertEqual(outcome.data["sent_peers"], ["717476", "11375"])
        self.assertEqual(len(sent), 2)
        self.assertIn("wss://testchat.banghua.xin/ws/chat?", captured_urls[0])
        self.assertIn("deviceId=web-fixed-dev", captured_urls[0])
        for frame, expected_to in zip(sent, (717476, 11375)):
            self.assertEqual(frame["fromUserId"], 42)
            self.assertEqual(frame["toUserId"], expected_to)
            self.assertEqual(frame["type"], "READ_RECEIPT")
            self.assertEqual(frame["content"], "")
            self.assertEqual(frame["status"], "SENT")
            self.assertIsInstance(frame["timestamp"], int)
            self.assertTrue(frame["messageId"])

    def test_bff_im_read_triggers_http_read_and_ws_read_receipt_when_tim_suspended(self):
        from bbw_web import bff_server

        http_reads = []
        ws_receipts = []

        class FakeJdChat:
            def mark_conversation_read(self, *, peer_id, timeout=None, deadline=None):
                http_reads.append(peer_id)
                return SimpleNamespace(ok=True, status_code=200, data={"ok": True})

            def send_read_receipt_ws(self, sender_id, peer_ids, *, timeout=None):
                ws_receipts.append((sender_id, list(peer_ids)))
                return SimpleNamespace(ok=True, status_code=200, data={"sent_peers": list(peer_ids)})

        app = SimpleNamespace(session=SimpleNamespace(uid="42"))
        web_user = SimpleNamespace(
            app=app,
            native=SimpleNamespace(jd_chat=FakeJdChat(), tim_rest=SimpleNamespace()),
            authentication_source="provider",
            conversation_message_peers={"717476"},
        )

        class Harness:
            path = "/api/im/read"
            _request_local_read_marker = None
            _request_budget_config = {"provider_timeout_seconds": 2.0}
            _request_dependency_breakers = None
            _request_id = "req-read-1"

            def __init__(self):
                self.response = None

            def _request_read_sync_enqueuer(self, **_kwargs):
                return {"durable": False}

            def _check_api_origin(self):
                return True

            def body(self):
                return {"peer": "717476", "receipt_messages": []}

            def sid(self):
                return "sid-read"

            def user(self, _sid):
                return web_user

            def _allow_sensitive_action(self, *_args, **_kwargs):
                return True

            def ok(self, obj, status=200, **_kwargs):
                self.response = (status, obj)
                return self.response

        old_store = bff_server.STORE
        bff_server.STORE = SimpleNamespace()
        try:
            with patch.object(bff_server.Handler, "web_user_capabilities", return_value={}), patch.object(
                bff_server.Handler, "can_view_message_peer", return_value=True
            ), patch.object(bff_server.Handler, "acquire_peer_request_gate", return_value=None):
                harness = Harness()
                bff_server.Handler.do_POST(harness)
        finally:
            bff_server.STORE = old_store

        self.assertIsNotNone(harness.response)
        status, payload = harness.response
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(http_reads, ["717476"])
        self.assertEqual(ws_receipts, [("42", ["717476"])])
        self.assertEqual(payload["jd_read_peers"], ["717476"])
        self.assertEqual(payload["jd_receipt_peers"], ["717476"])
        self.assertEqual(payload["compatibility_sync"], "failed")

    def test_backend_read_watermarks_clamp_stale_unread_and_allow_newer_activity(self):
        from datetime import UTC, datetime
        import uuid
        from bbw_web import bff_server

        items = [
            {
                "peer_id": "11375",
                "timestamp": "2026-12-10T05:24:53+00:00",
                "unread_count": 3,
                "source": "tim_rest",
            },
            {
                "peer_id": "717476",
                "timestamp": "2026-12-10T15:00:00+00:00",
                "unread_count": 2,
                "source": "jd_chat",
            },
        ]
        changed = bff_server._apply_conversation_read_watermarks(
            items,
            {
                "11375": "2026-12-10T05:25:00+00:00",
                "717476": "2026-12-10T14:00:00+00:00",
            },
        )
        self.assertTrue(changed)
        self.assertEqual(items[0]["unread_count"], 0)
        self.assertEqual(items[0]["read_through_at"], "2026-12-10T05:25:00+00:00")
        self.assertEqual(items[1]["unread_count"], 2)

        # Also verify jobs._upsert_conversations honors existing read_through_at
        owner_id = uuid.uuid4()
        t_read = datetime(2026, 12, 10, 8, 1, 35, tzinfo=UTC)
        t_old_msg = datetime(2026, 12, 10, 6, 47, 10, tzinfo=UTC)
        existing_conv = SimpleNamespace(
            upstream_conversation_id="C2C717476",
            peer_upstream_uid="717476",
            kind="direct",
            title="Peer",
            unread_count=0,
            unread_observed_at=t_read,
            last_message_at=t_old_msg,
            extra_data={"read_through_at": t_read.isoformat()},
        )
        written_batches = []

        class FakeRepo:
            def __init__(self, _db):
                pass

            def list_by_upstream_ids(self, *_args):
                return {"C2C717476": existing_conv}

            def upsert_many(self, batch):
                written_batches.extend(batch)
                return [SimpleNamespace(upstream_conversation_id=b["upstream_conversation_id"]) for b in batch]

        stale_tim_candidate = jobs._conversation_candidate(
            owner_user_id=owner_id,
            peer_uid="717476",
            unread_count=4,
            unread_observed_at=datetime(2026, 12, 10, 14, 23, 20, tzinfo=UTC),
            last_message_at=t_old_msg,
            metadata={"last_source": "tim"},
        )
        with patch.object(jobs, "ConversationRepository", FakeRepo):
            jobs._upsert_conversations(None, owner_user_id=owner_id, candidates=[stale_tim_candidate])
        self.assertEqual(len(written_batches), 1)
        self.assertEqual(written_batches[0]["unread_count"], 0)
        self.assertEqual(written_batches[0]["extra_data"]["read_through_at"], t_read.isoformat())

    def test_frontend_authority_isolation_persistent_watermark_and_live_replay_guard(self):
        import pathlib
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required")
        root = pathlib.Path(__file__).resolve().parents[1]
        app_js = (root / "bbw_web" / "static" / "app.js").read_text(encoding="utf-8")

        def slice_between(start_marker: str, end_marker: str) -> str:
            return start_marker + app_js.split(start_marker, 1)[1].split(end_marker, 1)[0]

        read_storage_block = slice_between(
            "const CONVERSATION_READ_LIMIT = 1000;",
            "function ensureMessageSyncChannel()",
        )
        live_apply_block = slice_between(
            "function applyJdLiveMessages(rows) {",
            "function pollJdLiveMessages(",
        )
        merge_helpers_block = slice_between(
            "function preserveConversationDisplayName(preferred, fallback) {",
            "function applyCachedConversationProfile(item) {",
        )

        script = f"""
const storageMap = new Map();
const localStorage = {{
  getItem: (k) => (storageMap.has(k) ? storageMap.get(k) : null),
  setItem: (k, v) => storageMap.set(k, String(v)),
  removeItem: (k) => storageMap.delete(k),
}};
const S = {{
  user: {{ uid: '42' }},
  route: 'nearby',
  activePeer: '',
  showAllConversations: true,
  conversationAuthorityProvider: '',
  dismissedConversationPeers: new Map(),
  readConversationPeers: new Map(),
  readConversationAccount: '',
  conversations: [],
  imMessages: [],
}};
function messageSyncAccountId() {{ return String(S.user?.uid || ''); }}
function conversationPeer(item) {{ return String(item?.peer_id || item?.conversation_user || ''); }}
function conversationInSelectedRange() {{ return true; }}
function applyCachedConversationProfile(item) {{ return item; }}
function conversationNameIsPlaceholder(name, peer) {{ return !name || name === peer; }}
function conversationDisplayName(item) {{ return String(item?.nickname || item?.peer_id || ''); }}
function conversationAvatar(item) {{ return String(item?.avatar || ''); }}
function conversationAvatarFallback(item) {{ return String(item?.avatar_fallback || ''); }}
function validAvatarValue(...vals) {{ return vals.find((v) => v && String(v).trim()) || ''; }}
function conversationProfileResolved(item) {{ return Boolean(item?.profile_resolved); }}
function timMessageEntry(raw, peer, me) {{
  const from = String(raw?.from || raw?.fromUserId || '');
  return {{
    id: String(raw?.id || raw?.messageId || ''),
    peer,
    type: from === me ? 'mine' : 'theirs',
    text: String(raw?.text || raw?.content || ''),
    timestamp: Number(raw?.timestamp || raw?.time || 0),
    sequence: String(raw?.sequence || ''),
  }};
}}
function timMessageSequence(raw) {{ return String(raw?.sequence || raw?.seq || ''); }}
function messagePreview(entry) {{ return String(entry?.text || ''); }}
function tuiEmojiPreviewText(t) {{ return String(t || ''); }}
function canStartPrivateChat() {{ return true; }}
function messagesReferToSameMessage(a, b) {{ return Boolean(a.id && a.id === b.id); }}
function isVisibleActiveConversation(peer) {{ return S.route === 'msg' && S.activePeer === peer; }}
function ensureConversationForPeer(peer) {{
  let c = S.conversations.find((x) => conversationPeer(x) === peer);
  if (!c) {{
    c = {{ peer_id: peer, conversation_type: 'C2C', source: 'local', unread_count: 0, unread_observed_at: 0, unread_authoritative: false, timestamp: 0 }};
    S.conversations.push(c);
  }}
  return c;
}}
function mergeJdLiveBatch(peer, entries) {{ S.imMessages.push(...entries); return new Set(entries); }}
function updateConversationPreviewFromMessages(peer) {{}}
function invalidateChatAssistSuggestion() {{}}
function scheduleChatAssistRefresh() {{}}
function recalculateUnreadTotal() {{}}
function refreshMessageConversationRegion() {{}}
function persistDismissedConversationPeers() {{}}

{read_storage_block}
{merge_helpers_block}
{live_apply_block}

// 1. Root Cause 1: JD unread_count=0 at T+2s must NOT be overwritten by TIM unreadCount=3 at T+7s
syncReadConversationAccount();
const jdConv = {{
  conversation_id: 'C2C717476',
  conversation_type: 'C2C',
  source: 'jd_chat',
  provider: 'jd-chat',
  peer_id: '717476',
  last_message: '你好',
  timestamp: 1765378030000,
  preview_timestamp: 1765378030000,
  unread_count: 0,
  unread_observed_at: 1000,
  unread_authoritative: true,
}};
S.conversations = mergeConversationSources([jdConv], []);
const lateTimConv = {{
  conversation_id: 'C2C717476',
  conversation_type: 'C2C',
  source: 'tim',
  peer_id: '717476',
  last_message: '你好',
  timestamp: 1765378030000,
  preview_timestamp: 1765378030000,
  unread_count: 3,
  unread_observed_at: 7000,
  unread_authoritative: true,
}};
S.conversations = mergeConversationSources(S.conversations, [lateTimConv]);
if (S.conversations[0].unread_count !== 0) {{
  throw new Error('Late TIM overwrote JD unread=0: ' + JSON.stringify(S.conversations[0]));
}}
if (S.conversations[0].provider !== 'jd-chat') {{
  throw new Error('JD provider authority was lost after TIM merge: ' + JSON.stringify(S.conversations[0]));
}}

// Second TIM update still cannot overwrite preserved JD authority
S.conversations = mergeConversationSources(S.conversations, [{{ ...lateTimConv, unread_observed_at: 12000 }}]);
if (S.conversations[0].unread_count !== 0) {{
  throw new Error('Second TIM update overwrote JD unread=0');
}}

// Reverse race: TIM arrives first with unread=3, then JD arrives with unread=0
const reversed = mergeConversationSources([jdConv], [{{ ...lateTimConv, unread_observed_at: 500 }}]);
if (reversed[0].unread_count !== 0) {{
  throw new Error('JD failed to clear earlier TIM unread');
}}

// Session-level JD primary flag suppresses normalizeTimConversation unread authority
S.conversationAuthorityProvider = 'jd-chat';
const normalizedTim = normalizeTimConversation({{
  conversationID: 'C2C11375',
  unreadCount: 5,
  userProfile: {{ userID: '11375', nick: 'User' }},
  lastMessage: {{ lastTime: 1765344293, messageForShow: 'hi' }},
}});
if (normalizedTim.unread_count !== 0 || normalizedTim.unread_authoritative !== false) {{
  throw new Error('Compatibility TIM unread was not suppressed when JD is primary');
}}

// 2. Root Cause 2a: readConversationPeers persists across logout & re-login
rememberConversationReadThrough('11375', 1765344293000);
// Simulate logout cleanup
S.readConversationAccount = '';
S.readConversationPeers.clear();
S.user = null;
syncReadConversationAccount();
if (S.readConversationPeers.size !== 0) throw new Error('Logout did not clear memory map');
// Re-login same user
S.user = {{ uid: '42' }};
syncReadConversationAccount();
if (S.readConversationPeers.get('11375') !== 1765344293000) {{
  throw new Error('Re-login lost persisted read watermark: ' + S.readConversationPeers.get('11375'));
}}

// 3. Root Cause 2b: applyJdLiveMessages blocks historical WS replay on fresh login
S.imMessages = [];
S.conversations = [{{ ...jdConv }}];
S.readConversationPeers.clear(); // Even on a brand-new browser with empty localStorage!
applyJdLiveMessages([{{
  id: 'hist-msg-1',
  from: '717476',
  to: '42',
  text: '你好',
  timestamp: 1765378030000,
}}]);
if (S.conversations[0].unread_count !== 0) {{
  throw new Error('Historical WS replay falsely incremented unread_count to ' + S.conversations[0].unread_count);
}}

// Genuine new message with timestamp > snapshot MUST still increment unread_count
applyJdLiveMessages([{{
  id: 'new-msg-2',
  from: '717476',
  to: '42',
  text: '新消息',
  timestamp: 1765378099000,
}}]);
if (S.conversations[0].unread_count !== 1) {{
  throw new Error('Genuine new live message failed to increment unread_count: ' + S.conversations[0].unread_count);
}}
console.log('FRONTEND_REGRESSION_TESTS_OK');
"""
        proc = subprocess.run(
            [node, "-"],
            input=script,
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("FRONTEND_REGRESSION_TESTS_OK", proc.stdout)

class JdMessagingAndPresenceSystemicRegressionTests(unittest.TestCase):
    def test_jd_duplicate_recall_is_terminal_and_a_missing_count_is_not_a_read(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import bff_server

        app = SimpleNamespace(session=SimpleNamespace(uid="42"))
        raw = {"fromUserId": 9, "toUserId": 42, "messageId": "message-12",
               "sequence": 12, "timestamp": 1800000001000, "content": "原文"}
        recalled = {**raw, "status": "RECALLED", "timestamp": 1800000000000}
        for rows in ([raw], [{**raw, "unreadCount": "invalid"}], [raw, recalled], [recalled, raw]):
            with self.subTest(rows=rows):
                jd = SimpleNamespace(conversations=Mock(return_value=JdChatResult(True, 200, rows)))
                item = bff_server._jd_recent_conversation_envelope(
                    app, jd, "42", fetch_profiles=False
                )["items"][0]
                self.assertFalse(item["unread_authoritative"])
                self.assertEqual(item["last_message"], "原文" if len(rows) == 1 else "对方撤回了一条消息")

    def test_jd_summary_keeps_current_preview_and_recognizes_history_sequence_aliases(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import bff_server

        now = 1800000000000
        for alias in ("sequence", "msgSequence", "msg_sequence", "MsgSeq", "msgSeq"):
            with self.subTest(alias=alias):
                rows = [
                    {"fromUserId": 9, "toUserId": 42, "messageId": "old", alias: 30,
                     "timestamp": now + 1000, "content": "设备时钟快的旧消息", "unreadCount": 3},
                    {"fromUserId": 9, "toUserId": 42, "messageId": "new", alias: 31,
                     "timestamp": now, "status": "RECALLED", "unreadCount": 0},
                ]
                jd = SimpleNamespace(conversations=Mock(return_value=JdChatResult(True, 200, rows)))
                app = SimpleNamespace(session=SimpleNamespace(uid="42"))
                item = bff_server._jd_recent_conversation_envelope(
                    app, jd, "42", fetch_profiles=False
                )["items"][0]
                self.assertEqual((item["activity_sequence"], item["unread_count"]), ("31", 0))
                self.assertEqual(bff_server._jd_message_envelope(
                    {"data": rows}, "42", "9"
                )["items"][-1]["sequence"], "31")
                for seq, ts in (("31", now), ("918273645", now - 1000), ("", now + 5000)):
                    cached = {
                        "last_message": "旧缓存不应覆盖撤回状态", "preview_sequence": seq,
                        "preview_timestamp": ts, "preview_authoritative": True,
                    }
                    bff_server._attach_cached_conversation_summaries([item], {"9": cached})
                    self.assertEqual(item["last_message"], "对方撤回了一条消息")
                    self.assertEqual(item["preview_sequence"], "31")
                    self.assertFalse(item["preview_stale"])

    def test_cached_preview_never_borrows_a_sequence_or_resurrects_revoked_text(self):
        from contextlib import nullcontext
        from datetime import UTC, datetime, timedelta
        from bbw_web import archive_api

        now = datetime.now(UTC)
        identity = SimpleNamespace(user_id="synthetic-owner")
        conv = SimpleNamespace(
            id="conversation", peer_upstream_uid="9", provider="tim",
            title="好友", upstream_conversation_id="C2C9", unread_observed_at=None,
            unread_count=0, last_message_at=now,
            extra_data={"last_message": "最新摘要", "preview_timestamp": now.isoformat()},
        )
        message = SimpleNamespace(
            upstream_message_id="older", occurred_at=now - timedelta(minutes=1),
            body="旧内容", status="received", extra_data={"message_sequence": "81"},
        )
        request = SimpleNamespace(
            cookies={}, app=SimpleNamespace(state=SimpleNamespace(persistence=SimpleNamespace(
                require_identity=lambda _sid: identity, rate_limit=lambda *_a, **_kw: True,
            ))),
        )
        repo = SimpleNamespace(
            list_for_owner=lambda *_a, **_kw: [conv],
            list_for_peers_with_latest=lambda *_a: [(conv, message)],
        )
        with (
            patch("bbw_web.persistence.session_scope", return_value=nullcontext(None)),
            patch("bbw_web.persistence.ConversationRepository", return_value=repo),
            patch.object(archive_api, "session_scope", return_value=nullcontext(None)),
            patch.object(archive_api, "ConversationRepository", return_value=repo),
            patch.object(archive_api, "MessageRepository") as messages,
            patch.object(archive_api, "_local_public_profile_map", return_value={}),
        ):
            messages.return_value.latest_for_conversations.return_value = {conv.id: message}

            def snapshots():
                yield RuntimePersistence.conversation_summary_map(None, identity, ["9"])["9"]
                yield archive_api.archived_conversations(request)["items"][0]

            for row in snapshots():
                self.assertEqual((row["last_message"], row["preview_sequence"]), ("最新摘要", ""))
            message.occurred_at = now
            message.status = "revoked"
            conv.extra_data["preview_sequence"] = "81"
            for row in snapshots():
                self.assertEqual(row["last_message"], "消息已撤回")
                self.assertTrue(row["preview_revoked"])
            message.status = "received"
            message.extra_data.clear()
            message.occurred_at = now + timedelta(minutes=1)
            for row in snapshots():
                self.assertEqual((row["last_message"], row["preview_sequence"]), ("旧内容", ""))

    def test_im_summary_does_not_wait_for_brief_profiles_or_pollute_the_cache(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import bff_server

        cache = {}
        app = SimpleNamespace(session=SimpleNamespace(uid="42"))
        row = {
            "fromUserId": 42, "toUserId": 501, "type": "TEXT", "content": "发出的消息",
            "messageId": "m-1", "sequence": 42, "unreadCount": 0, "timestamp": 1797498000000,
        }
        batch = Mock(return_value=JdChatResult(True, 200, {"data": [
            {"id": 501, "nickname": "好友", "avatar": "", "hideOnlineStatus": True, "isOnline": True},
            {"id": 777, "nickname": "未请求的用户"},
        ]}))
        jd = SimpleNamespace(conversations=Mock(return_value=JdChatResult(True, 200, [row])), users_batch=batch)
        user = SimpleNamespace(
            native=SimpleNamespace(jd_chat=jd), app=app, profile_cache=cache,
            conversation_message_peers={"501"},
        )

        class Harness:
            path = "/api/profile/users?uids=501&brief=1"

            def _check_api_origin(self):
                return True

            def sid(self):
                return "sid"

            def user(self, _sid):
                return user

            def ok(self, payload, *_args, **_kwargs):
                return payload

        def snapshot():
            return bff_server._jd_recent_conversation_envelope(
                app, jd, "42", profile_cache=cache, fetch_profiles=False,
            )["items"][0]

        self.assertEqual(snapshot()["activity_sequence"], "42")
        batch.assert_not_called()
        with patch.object(bff_server, "STORE", SimpleNamespace()):
            profile = bff_server.Handler.do_GET(Harness())
            self.assertEqual(profile["items"][0]["nickname"], "好友")
            self.assertEqual(snapshot()["nickname"], "好友")
            self.assertEqual(snapshot()["user"]["hide_online"], "1")
            self.assertNotIn("isOnline", snapshot()["user"])
            bff_server.Handler.do_GET(Harness())
        batch.assert_called_once()
        self.assertEqual(batch.call_args[0][0], ["501"])
        self.assertNotIn("777", cache)
        cache.clear()
        batch.side_effect = TimeoutError()
        with patch.object(bff_server, "STORE", SimpleNamespace()), patch.object(
            bff_server, "_fetch_social_profile"
        ) as fallback:
            harness = Harness()
            harness.path = "/api/profile/users?uids=501,777&brief=1"
            degraded = bff_server.Handler.do_GET(harness)
        fallback.assert_not_called()
        self.assertEqual(batch.call_args[0][0], ["501"])
        self.assertTrue(degraded["partial"])
        self.assertEqual(degraded["items"], [])
        self.assertEqual(degraded["pending_uids"], [])

    def test_outgoing_last_message_does_not_leak_own_avatar_and_hydrates_via_users_batch(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import bff_server

        app = SimpleNamespace(
            session=SimpleNamespace(uid="42"),
            user_info=lambda _uid: SimpleNamespace(ok=False, data={}),
        )
        batch_calls = []

        def fake_users_batch(ids, **_kwargs):
            batch_calls.append(list(ids))
            return JdChatResult(
                True,
                200,
                {
                    "data": [
                        {
                            "id": 99,
                            "nickname": "PeerRealName",
                            "avatar": "https://oss.banghua.xin/avatars/99.jpg",
                        }
                    ]
                },
            )

        client = SimpleNamespace(
            conversations=lambda **_kwargs: JdChatResult(
                True,
                200,
                {
                    "data": [
                        {
                            "id": "msg-out-1",
                            "fromUserId": 42,
                            "toUserId": 99,
                            "fromUserNickname": "MyOwnName",
                            "fromUserAvatar": "https://oss.banghua.xin/avatars/42.jpg",
                            "type": "TEXT",
                            "content": "我刚发出的消息",
                            "sequence": 120,
                            "timestamp": 1800000100000,
                            "unreadCount": 0,
                        }
                    ]
                },
            ),
            users_batch=fake_users_batch,
        )
        cache = {}
        env = bff_server._jd_recent_conversation_envelope(
            app,
            client,
            "42",
            cache,
        )
        self.assertIsNotNone(env)
        items = env["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["peer_id"], "99")
        self.assertEqual(items[0]["nickname"], "PeerRealName")
        self.assertEqual(items[0]["avatar"], "https://oss.banghua.xin/avatars/99.jpg")
        self.assertEqual(batch_calls, [["99"]])

    def test_cached_summaries_merge_by_sequence_first_and_preserve_slow_clock_jd_unread(self):
        from bbw_web import bff_server

        items = [
            {
                "peer_id": "99",
                "conversation_user": "99",
                "source": "jd_chat",
                "provider": "jd-chat",
                "last_message": "慢时钟手机发来的新消息",
                "content": "慢时钟手机发来的新消息",
                "timestamp": 1800000000000 - 165000,
                "preview_timestamp": 1800000000000 - 165000,
                "activity_sequence": "205",
                "preview_sequence": "205",
                "preview_authoritative": True,
                "unread_count": 2,
                "unread_authoritative": True,
            }
        ]
        summaries = {
            "99": {
                "last_message": "旧的快时钟缓存消息",
                "content": "旧的快时钟缓存消息",
                "preview_timestamp": 1800000000000 + 37000,
                "preview_sequence": "204",
                "preview_authoritative": True,
                "read_through_at": 1800000000000,
            }
        }
        bff_server._attach_cached_conversation_summaries(items, summaries)
        bff_server._apply_conversation_read_watermarks(items, {"99": 1800000000000})
        self.assertEqual(items[0]["last_message"], "慢时钟手机发来的新消息")
        self.assertEqual(items[0]["preview_sequence"], "205")
        self.assertEqual(items[0]["unread_count"], 2)
        self.assertFalse(items[0]["preview_stale"])

    def test_realtime_receiver_normalizes_sticker_location_and_separates_control_frames(self):
        from bbw_protocol.adapters.jd_realtime import JdRealtimeReceiver
        from bbw_web import jd_live

        receiver = JdRealtimeReceiver(uid="42", token="tok", base_url="https://example.invalid")
        self.addCleanup(receiver.close)
        receiver._start_locked = lambda: None
        receiver._accept(
            json.dumps(
                {
                    "type": "STICKER",
                    "messageId": "m-sticker",
                    "fromUserId": 9,
                    "toUserId": 42,
                    "mediaUrl": "https://oss.banghua.xin/stickers/1.gif",
                    "sequence": 11,
                    "timestamp": 1800000001000,
                }
            )
        )
        receiver._accept(
            json.dumps(
                {
                    "type": "READ_RECEIPT",
                    "fromUserId": 9,
                    "toUserId": 42,
                    "messageId": "m-prev",
                }
            )
        )
        receiver._accept(
            json.dumps(
                {
                    "type": "RECALL_MESSAGE",
                    "fromUserId": 9,
                    "toUserId": 42,
                    "targetMessageId": "m-recalled-1",
                }
            )
        )
        polled = receiver.poll("")
        self.assertEqual([item.get("messageId") or item.get("id") for item in polled["items"]], ["m-sticker"])
        self.assertEqual(polled["items"][0]["type"], "STICKER")

        ctrl = receiver.poll_controls("")
        self.assertEqual([c["type"] for c in ctrl["items"]], ["READ_RECEIPT", "RECALL_MESSAGE"])
        self.assertTrue(ctrl["cursor"])

        import threading as _th
        user = SimpleNamespace(
            lock=_th.RLock(),
            app=SimpleNamespace(session=SimpleNamespace(uid="42")),
            native=SimpleNamespace(
                jd_chat=SimpleNamespace(
                    poll_live=lambda cursor="", limit=50: {
                        "items": polled["items"],
                        "cursor": polled["cursor"],
                        "connected": True,
                        "gap": False,
                        "has_more": False,
                    },
                    poll_live_controls=lambda cursor="", limit=50: receiver.poll_controls(cursor, limit=limit),
                )
            ),
        )
        persistence = SimpleNamespace(
            trusted_message_block_snapshot=lambda _id: {"blacklist": [], "blacklisted_by": []},
            can_message_peer=lambda _id, peer: peer == "9",
            archive_jd_live_messages=lambda _id, _envs: {"ok": True},
        )
        identity = SimpleNamespace(upstream_uid="42", account_uid="42", web_user_id="w1")
        status, payload = jd_live.live_messages(
            user=user,
            identity=identity,
            persistence=persistence,
            cursor="",
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["read_receipt_peers"], ["9"])
        self.assertEqual(
            payload["revoked_messages"],
            [{"peer": "9", "message_id": "m-recalled-1", "from": "9"}],
        )
        self.assertEqual(payload["control_cursor"], ctrl["cursor"])
        self.assertTrue(payload["refresh_conversations"])

    def test_bff_presence_resolves_from_jd_user_profile_and_respects_hide_online_status(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import bff_server

        backend = SimpleNamespace(
            read_web_presence=lambda _uids: {"14"},
            presence_rest_retry_after=lambda: 300,
            mark_presence_rest_unavailable=lambda _code: None,
        )
        profiles_by_uid = {
            "10": {"userId": 10, "nickname": "U10", "isOnline": True, "hideOnlineStatus": False},
            "11": {"userId": 11, "nickname": "U11", "isOnline": False, "hideOnlineStatus": False},
            "12": {"userId": 12, "nickname": "U12", "isOnline": True, "hideOnlineStatus": True},
            "13": {"userId": 99, "nickname": "different", "isOnline": True},
            "14": {"userId": 14, "isOnline": True},
        }
        jd_client = SimpleNamespace(
            user_profile=lambda uid, **_kw: JdChatResult(
                True, 200, {"data": profiles_by_uid[str(uid)]}
            )
            if str(uid) in profiles_by_uid
            else JdChatResult(False, 404, error_info="not found")
        )
        web_user = SimpleNamespace(
            app=SimpleNamespace(session=SimpleNamespace(uid="42")),
            native=SimpleNamespace(tim_rest=SimpleNamespace(), jd_chat=jd_client),
            profile_cache={
                "10": ("bad timestamp", {}),
                "11": ("bad shape",),
                "12": (time.monotonic() - 180, {"online": "在线", "last_seen_at": "old", "is_online": True}),
                "14": (time.monotonic() - 180, {"hide_online": "1"}),
            },
        )

        class Harness:
            path = "/api/im/presence?uids=10,11,12,13,14"

            def __init__(self):
                self.result = None

            def _check_api_origin(self):
                return True

            def sid(self):
                return "sid"

            def user(self, _sid):
                return web_user

            def ok(self, payload, status=200, **_kwargs):
                self.result = (status, payload)
                return self.result

        prev_backend = bff_server.PRESENCE_BACKEND
        prev_store = bff_server.STORE
        bff_server.PRESENCE_BACKEND = backend
        bff_server.STORE = SimpleNamespace()
        try:
            h = Harness()
            bff_server.Handler.do_GET(h)
        finally:
            bff_server.PRESENCE_BACKEND = prev_backend
            bff_server.STORE = prev_store

        self.assertIsNotNone(h.result)
        status, body = h.result
        self.assertEqual(status, 200)
        by_uid = {row["uid"]: row for row in body["items"]}
        self.assertEqual(by_uid["10"]["status"], "online")
        self.assertTrue(by_uid["10"]["is_online"])
        self.assertEqual(by_uid["11"]["status"], "offline")
        self.assertFalse(by_uid["11"]["is_online"])
        self.assertEqual(by_uid["12"]["status"], "unknown")
        self.assertTrue(by_uid["12"]["hide_online"])
        self.assertFalse({"is_online", "online", "last_seen_at"} & web_user.profile_cache["12"][1].keys())
        self.assertEqual(by_uid["13"]["status"], "unknown")
        self.assertNotIn("13", web_user.profile_cache)
        self.assertEqual(by_uid["14"]["status"], "unknown")
        self.assertEqual(web_user.profile_cache["14"][1], {"hide_online": "1"})
        self.assertEqual(body["retry_after"], 0)

    def test_bff_revoke_uses_jd_recall_message(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import bff_server

        recalled_ids = []
        jd_client = SimpleNamespace(
            recall_message=lambda mid, **_kw: (
                recalled_ids.append(mid) or JdChatResult(True, 200, {"ok": True})
            )
        )
        tim_rest = SimpleNamespace(
            revoke_c2c=Mock(side_effect=AssertionError("TIM revoke_c2c should not be called when JD recall succeeds"))
        )
        web_user = SimpleNamespace(
            app=SimpleNamespace(session=SimpleNamespace(uid="42")),
            native=SimpleNamespace(jd_chat=jd_client, tim_rest=tim_rest),
        )

        class Harness:
            path = "/api/im/rest/revoke"

            def __init__(self):
                self.response = None

            def _check_api_origin(self):
                return True

            def body(self):
                return {"from": "42", "to": "9", "msg_key": "550e8400-e29b-41d4-a716-446655440000"}

            def sid(self):
                return "sid"

            def user(self, _sid):
                return web_user

            def ok(self, obj, status=200, **_kwargs):
                self.response = (status, obj)
                return self.response

        prev_store = bff_server.STORE
        bff_server.STORE = SimpleNamespace()
        try:
            h = Harness()
            bff_server.Handler.do_POST(h)
        finally:
            bff_server.STORE = prev_store
        self.assertEqual(recalled_ids, ["550e8400-e29b-41d4-a716-446655440000"])
        self.assertEqual(h.response[0], 200)
        self.assertTrue(h.response[1]["ok"])
        self.assertEqual(h.response[1]["provider"], "jd-chat")


    def test_im_messages_recovers_lost_receipts_by_outgoing_exact_id_only(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import bff_server

        local = [f"local-text-1797497000000-unique{i}" for i in range(5)]
        def row(i, sender=42, peer=9, **extra):
            return {
                "messageId": JdChatClient.message_id_for_client("42", "9", local[i]),
                "fromUserId": sender, "toUserId": peer, "content": "相同的内容", "type": "TEXT",
                "timestamp": 1797496999000, **extra,
            }

        history = [
            row(0), row(1, 9, 42), row(2, clientMessageId="explicit"),
            row(3), row(4, 42, 88),
        ]
        jd = SimpleNamespace(
            history=lambda **kwargs: JdChatResult(True, 200, history),
            message_id_for_client=JdChatClient.message_id_for_client,
        )
        account = SimpleNamespace(
            uid="42", role="user", is_admin=False, authentication_source="upstream",
            app=SimpleNamespace(session=SimpleNamespace(uid="42")), native=SimpleNamespace(jd_chat=jd),
        )
        handler = SimpleNamespace(
            path="/api/im/messages?peer=9", _check_api_origin=lambda: True,
            sid=lambda: "sid", user=lambda sid: account, ok=lambda payload, *a, **kw: payload,
        )
        with patch.object(bff_server, "STORE", SimpleNamespace()), patch.object(
            bff_server.Handler, "can_view_message_peer", return_value=True
        ):
            for header in ("", ",".join([*local[:3], local[4]]), "x" * 4096):
                handler.headers = {"X-XBLY-Pending-Sends": header}
                payload = bff_server.Handler.do_GET(handler)
                by_id = {item["id"]: item["client_message_id"] for item in payload["items"]}
                self.assertEqual(len(by_id), 4)
                self.assertEqual(by_id[history[0]["messageId"]], local[0] if header.startswith("local-") else "")
                self.assertEqual(by_id[history[1]["messageId"]], "")
                self.assertEqual(by_id[history[2]["messageId"]], "explicit")
                self.assertEqual(by_id[history[3]["messageId"]], "")

    def test_im_messages_converts_before_seconds_to_jd_ms_and_forwards_before_seq(self):
        from unittest.mock import patch
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import bff_server

        history_calls = []

        def fake_history(*, peer_id, limit=50, before=None, before_seq=None, **_kwargs):
            history_calls.append(
                {"peer_id": peer_id, "limit": limit, "before": before, "before_seq": before_seq}
            )
            return JdChatResult(
                True,
                200,
                [
                    {
                        "messageId": "m-older-1",
                        "fromUserId": 9,
                        "toUserId": 42,
                        "content": "更早的历史消息",
                        "type": "TEXT",
                        "timestamp": 1797496999000,
                        "sequence": 87,
                        "status": "READ",
                    }
                ],
            )

        web_user = SimpleNamespace(
            uid="42",
            role="user",
            is_admin=False,
            authentication_source="upstream",
            conversation_message_peers={"9"},
            app=SimpleNamespace(session=SimpleNamespace(uid="42")),
            native=SimpleNamespace(jd_chat=SimpleNamespace(history=fake_history)),
        )

        class Harness:
            path = "/api/im/messages?peer=9&before=1797497000&before_seq=88"
            _request_budget_config = {}
            _request_dependency_breakers = None
            _request_id = "req-hist-1"

            def __init__(self):
                self.result = None

            def _check_api_origin(self):
                return True

            def sid(self):
                return "sid"

            def user(self, _sid):
                return web_user

            def ok(self, payload, status=200, **_kwargs):
                self.result = (status, payload)
                return self.result

        prev_store = bff_server.STORE
        bff_server.STORE = SimpleNamespace()
        try:
            with patch.object(bff_server.Handler, "can_view_message_peer", return_value=True):
                h = Harness()
                bff_server.Handler.do_GET(h)
        finally:
            bff_server.STORE = prev_store

        self.assertEqual(len(history_calls), 1)
        self.assertEqual(history_calls[0]["peer_id"], "9")
        self.assertEqual(history_calls[0]["before"], 1797497000000)
        self.assertEqual(history_calls[0]["before_seq"], 88)
        self.assertEqual(h.result[0], 200)
        self.assertEqual(len(h.result[1]["items"]), 1)
        self.assertEqual(h.result[1]["items"][0]["id"], "m-older-1")

    def test_jd_conversation_users_batch_uses_full_profile_cache_ttl_for_avatarless_peers(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import bff_server

        batch_calls = []

        def fake_users_batch(ids, **_kwargs):
            batch_calls.append(list(ids))
            return JdChatResult(
                True,
                200,
                [{"id": 501, "nickname": "无头像用户", "avatar": ""}],
            )

        raw_rows = [
            {
                "messageId": "m-pin-1",
                "fromUserId": 42,
                "toUserId": 501,
                "content": "我发出的最后一条消息",
                "type": "TEXT",
                "timestamp": 1797498000000,
                "sequence": 12,
                "unreadCount": 0,
                "isPinned": True,
                "pinnedAt": 1797497500000,
            }
        ]
        client = SimpleNamespace(
            conversations=lambda **_kw: JdChatResult(True, 200, raw_rows),
            users_batch=fake_users_batch,
        )
        fake_app = SimpleNamespace(user=None)
        profile_cache = {}

        env1 = bff_server._jd_recent_conversation_envelope(
            fake_app, client, "42", profile_cache=profile_cache
        )
        self.assertIsNotNone(env1)
        self.assertEqual(len(batch_calls), 1)
        self.assertEqual(env1["items"][0]["peer_id"], "501")
        self.assertEqual(env1["items"][0]["nickname"], "无头像用户")
        self.assertEqual(env1["items"][0]["avatar"], "")
        self.assertTrue(env1["items"][0]["is_pinned"])
        self.assertEqual(env1["items"][0]["pinned_at"], 1797497500000)

        # Simulate 120 seconds elapsed (> PROFILE_CACHE_ERROR_TTL_SEC=60s, < PROFILE_CACHE_TTL_SEC=900s)
        ts_cached, cached_profile = profile_cache["501"]
        profile_cache["501"] = (ts_cached - 120.0, cached_profile)

        env2 = bff_server._jd_recent_conversation_envelope(
            fake_app, client, "42", profile_cache=profile_cache
        )
        self.assertIsNotNone(env2)
        # Must NOT re-invoke GET /api/users/batch every 60s for avatarless users!
        self.assertEqual(len(batch_calls), 1)
        self.assertEqual(env2["items"][0]["nickname"], "无头像用户")

    def test_jd_quote_round_trip_across_ws_sender_realtime_and_envelope(self):
        from bbw_protocol.adapters.jd_chat import JdChatClient, JdChatResult, _normalize_jd_quote
        import json
        from bbw_protocol.adapters.jd_realtime import JdRealtimeReceiver
        from bbw_web import bff_server

        norm = _normalize_jd_quote(
            {
                "message_id": "orig-uuid-99",
                "sender_uid": "5279",
                "sender_name": "小贝好友",
                "text": "被引用的文字",
                "kind": "audio",
                "thumbnail_url": "https://oss.banghua.xin/thumb.webp",
            }
        )
        self.assertEqual(
            norm,
            {
                "type": "VOICE",
                "content": "被引用的文字",
                "messageId": "orig-uuid-99",
                "fromUserId": 5279,
                "fromUserNickname": "小贝好友",
                "thumbnailUrl": "https://oss.banghua.xin/thumb.webp",
            },
        )

        adapter = JdChatClient("tok-test")
        self.addCleanup(adapter.close)
        captured_frames = []
        adapter._send_ws_chat_message = lambda msg, **_kw: (
            captured_frames.append(msg)
            or JdChatResult(True, 200, {"messageId": msg["messageId"], "status": "SENT"})
        )
        send_res = adapter.send_text(
            "42",
            "5279",
            "回复内容",
            client_message_id="cli-q-1",
            quote={
                "message_id": "orig-uuid-99",
                "sender_uid": "5279",
                "sender_name": "小贝好友",
                "text": "被引用的文字",
                "kind": "text",
            },
        )
        self.assertTrue(send_res.ok)
        self.assertEqual(len(captured_frames), 1)
        self.assertEqual(captured_frames[0]["quote"]["messageId"], "orig-uuid-99")
        self.assertEqual(captured_frames[0]["quote"]["fromUserId"], 5279)

        rt = JdRealtimeReceiver(uid="42", token="tok", base_url="https://chat.banghua.xin")
        self.addCleanup(rt.close)
        rt._accept(
            json.dumps({
                "type": "TEXT",
                "messageId": "reply-uuid-1",
                "fromUserId": 5279,
                "toUserId": 42,
                "content": "实时收到带引用的回复",
                "timestamp": 1797498100000,
                "sequence": 77,
                "quote": {
                    "messageId": "orig-uuid-99",
                    "fromUserId": 42,
                    "fromUserNickname": "我",
                    "content": "原消息内容",
                    "type": "TEXT",
                    "thumbnailUrl": "javascript:alert(1)",
                },
            })
        )
        with patch.object(rt, "_start_locked"):
            polled = rt.poll("")
        self.assertEqual(len(polled["items"]), 1)
        rt_quote = polled["items"][0]["quote"]
        self.assertEqual(rt_quote["messageId"], "orig-uuid-99")
        self.assertNotIn("thumbnailUrl", rt_quote)

        env_payload = bff_server._jd_message_envelope({"ok": True, "data": polled["items"]}, "42", peer_uid="5279")
        env_msg = env_payload["items"][0]
        self.assertIsNotNone(env_msg)
        self.assertEqual(env_msg["quote"]["message_id"], "orig-uuid-99")
        self.assertEqual(env_msg["quote"]["sender_uid"], "42")
        self.assertEqual(env_msg["quote"]["text"], "原消息内容")

    def test_bff_media_and_sticker_send_routes_use_apk_v162_contracts(self):
        from unittest.mock import patch
        from bbw_protocol.adapters.jd_chat import JdChatClient, JdChatResult
        from bbw_web import bff_server, flash_photo as F

        upload_calls = []
        ws_frames = []

        adapter = JdChatClient("tok-media")
        adapter.upload_single_file = lambda raw, *, filename, content_type, directory, **_kw: (
            upload_calls.append(
                {"size": len(raw), "filename": filename, "content_type": content_type, "directory": directory}
            )
            or JdChatResult(
                True,
                200,
                {
                    "url": f"https://oss.banghua.xin/uploads/{directory}/{filename}",
                    "size": len(raw),
                    "mimeType": content_type,
                    "versions": {"aac": f"https://oss.banghua.xin/uploads/{directory}/{filename}"}
                    if directory == "chat/voice"
                    else {},
                },
            )
        )
        adapter._send_ws_chat_message = lambda msg, **_kw: (
            ws_frames.append(msg)
            or JdChatResult(True, 200, {"messageId": msg["messageId"], "status": "SENT"})
        )

        web_user = SimpleNamespace(
            uid="42",
            role="user",
            is_admin=False,
            authentication_source="upstream",
            conversation_message_peers={"5279"},
            app=SimpleNamespace(session=SimpleNamespace(uid="42")),
            native=SimpleNamespace(jd_chat=adapter),
        )

        for kind, fname, ctype, expected_dir, expected_ws_type in (
            ("audio", "note.m4a", "audio/mp4", "chat/voice", "VOICE"),
            ("video", "clip.mp4", "video/mp4", "chat/videos", "VIDEO"),
            ("file", "report.pdf", "application/pdf", "chat/files", "FILE"),
        ):
            part = F.UploadPart(
                filename=fname,
                content_type=ctype,
                data=b"demo-binary-payload",
            )

            class MediaHarness:
                path = "/api/im/media/send"
                _request_budget_config = {}
                _request_dependency_breakers = None
                _request_id = f"req-{kind}"

                def __init__(self):
                    self.response = None

                def _check_api_origin(self):
                    return True

                def _allow_sensitive_action(self, *_a, **_kw):
                    return True

                def chat_media_multipart_body(self):
                    return (
                        {
                            "to": "5279",
                            "kind": kind,
                            "duration": "7.5",
                            "width": "640",
                            "height": "360",
                            "client_message_id": f"cli-{kind}-1",
                        },
                        part,
                    )

                def sid(self):
                    return "sid"

                def user(self, _sid):
                    return web_user

                def ok(self, obj, status=200, **_kwargs):
                    self.response = (status, obj)
                    return self.response

            prev_store = bff_server.STORE
            bff_server.STORE = SimpleNamespace()
            try:
                with patch.object(bff_server.Handler, "can_message_peer", return_value=True):
                    mh = MediaHarness()
                    bff_server.Handler.do_POST(mh)
            finally:
                bff_server.STORE = prev_store

            self.assertEqual(mh.response[0], 200)
            self.assertTrue(mh.response[1]["ok"])
            self.assertEqual(mh.response[1]["native_type"], expected_ws_type)
            self.assertEqual(upload_calls[-1]["directory"], expected_dir)
            self.assertEqual(ws_frames[-1]["type"], expected_ws_type)
            self.assertEqual(ws_frames[-1]["attachments"][0]["fileName"], fname)
            if kind == "audio":
                self.assertIn("voiceFormats", ws_frames[-1]["attachments"][0])
            if kind == "file":
                self.assertEqual(ws_frames[-1]["content"], fname)

        for sticker_url, expected_status in (
            ("https://oss.banghua.xin/stickers/happy.webp", 200),
            ("https://evil.example.com/track.webp", 400),
        ):
            class StickerHarness:
                path = "/api/im/sticker/send"

                def __init__(self):
                    self.response = None

                def _check_api_origin(self):
                    return True

                def _allow_sensitive_action(self, *_a, **_kw):
                    return True

                def body(self):
                    return {
                        "to": "5279",
                        "url": sticker_url,
                        "name": "开心",
                        "client_message_id": "cli-stk-1",
                    }

                def sid(self):
                    return "sid"

                def user(self, _sid):
                    return web_user

                def ok(self, obj, status=200, **_kwargs):
                    self.response = (status, obj)
                    return self.response

            prev_store = bff_server.STORE
            bff_server.STORE = SimpleNamespace()
            try:
                with patch.object(bff_server.Handler, "can_message_peer", return_value=True):
                    sh = StickerHarness()
                    bff_server.Handler.do_POST(sh)
            finally:
                bff_server.STORE = prev_store
            self.assertEqual(sh.response[0], expected_status)
            if expected_status == 200:
                self.assertEqual(ws_frames[-1]["type"], "STICKER")
                self.assertEqual(ws_frames[-1]["attachments"][0]["url"], sticker_url)

    def test_bff_im_stickers_normalizes_and_merges_apk_v162_catalog(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import bff_server

        jd_client = SimpleNamespace(
            stickers=lambda **_kw: JdChatResult(
                True,
                200,
                [
                    {
                        "id": 2,
                        "category": "小贝日常",
                        "name": "晚安",
                        "imageUrl": "https://oss.banghua.xin/stickers/night.webp",
                        "thumbnailUrl": "https://oss.banghua.xin/stickers/night_t.webp",
                        "sortOrder": 20,
                    },
                    {
                        "id": 1,
                        "category": "小贝日常",
                        "name": "早安",
                        "imageUrl": "https://oss.banghua.xin/stickers/morning.webp",
                        "thumbnailUrl": "https://oss.banghua.xin/stickers/morning_t.webp",
                        "sortOrder": 10,
                    },
                ],
            )
        )
        web_user = SimpleNamespace(
            app=SimpleNamespace(im=SimpleNamespace(stickers=lambda: {"groups": []})),
            native=SimpleNamespace(jd_chat=jd_client),
        )

        class Harness:
            path = "/api/im/stickers"
            _request_dependency_breakers = None
            _request_id = "req-stk-cat"

            def __init__(self):
                self.result = None

            def _check_api_origin(self):
                return True

            def sid(self):
                return "sid"

            def user(self, _sid):
                return web_user

            def ok(self, payload, status=200, **_kwargs):
                self.result = (status, payload)
                return self.result

        prev_cache = bff_server._JD_STICKERS_CACHE
        prev_store = bff_server.STORE
        bff_server._JD_STICKERS_CACHE = (0.0, None)
        bff_server.STORE = SimpleNamespace()
        try:
            h = Harness()
            bff_server.Handler.do_GET(h)
        finally:
            bff_server._JD_STICKERS_CACHE = prev_cache
            bff_server.STORE = prev_store

        self.assertEqual(h.result[0], 200)
        body = h.result[1]
        self.assertTrue(body["ok"])
        self.assertEqual(body["groups"][0]["group_name"], "小贝日常")
        self.assertEqual([s["name"] for s in body["groups"][0]["stickers"]], ["早安", "晚安"])

    def test_sequence_read_watermark_suppresses_inflight_jd_unread_without_hiding_newer_slow_clock_messages(self):
        from bbw_web import bff_server

        stale_fast_clock_item = {
            "peer_id": "99",
            "conversation_user": "99",
            "source": "jd_chat",
            "provider": "jd-chat",
            "timestamp": 1800000000000 + 37000,
            "activity_sequence": "305",
            "preview_sequence": "305",
            "unread_count": 3,
            "unread_authoritative": True,
        }
        newer_slow_clock_item = {
            "peer_id": "100",
            "conversation_user": "100",
            "source": "jd_chat",
            "provider": "jd-chat",
            "timestamp": 1800000000000 - 165000,
            "activity_sequence": "306",
            "preview_sequence": "306",
            "unread_count": 1,
            "unread_authoritative": True,
        }
        items = [stale_fast_clock_item, newer_slow_clock_item]
        changed = bff_server._apply_conversation_read_watermarks(
            items,
            {"99": "2026-12-18T00:00:00+00:00", "100": "2026-12-18T00:00:00+00:00"},
            sequence_watermarks={"99": 305, "100": 305},
        )
        self.assertTrue(changed)
        self.assertEqual(items[0]["unread_count"], 0)
        self.assertEqual(items[0]["read_through_sequence"], "305")
        self.assertEqual(items[1]["unread_count"], 1)
        self.assertEqual(items[1]["read_through_sequence"], "305")

    def test_message_policy_exposes_jd_chat_authority_provider(self):
        from bbw_web import bff_server

        jd_client = SimpleNamespace(conversations=lambda **_kw: None)
        web_user = SimpleNamespace(
            authentication_source="web-session",
            native=SimpleNamespace(jd_chat=jd_client),
            app=SimpleNamespace(session=SimpleNamespace(uid="42")),
            match_pool_online_list_enabled=True,
            nearby_custom_city_enabled=False,
            blocked_message_peers=set(),
            blocked_by_message_peers=set(),
            match_message_peers=set(),
            friend_message_peers={"99"},
            conversation_message_peers=set(),
        )

        class PolicyHarness:
            path = "/api/im/message-policy"

            def __init__(self):
                self.result = None

            def _check_api_origin(self):
                return True

            def sid(self):
                return "sid"

            def user(self, _sid):
                return web_user

            def ok(self, payload, status=200, **_kwargs):
                self.result = (status, payload)
                return self.result

        prev_store = bff_server.STORE
        bff_server.STORE = SimpleNamespace()
        try:
            with patch.object(bff_server.Handler, "ensure_message_blocks_loaded", return_value=True), patch.object(
                bff_server.Handler, "message_block_snapshots_fresh", return_value=True
            ):
                ph = PolicyHarness()
                bff_server.Handler.do_GET(ph)
        finally:
            bff_server.STORE = prev_store

        self.assertEqual(ph.result[0], 200)
        self.assertEqual(ph.result[1]["im_authority_provider"], "jd-chat")

    def test_dismissed_conversations_endpoint_and_list_filtering_resist_timestamp_jitter_and_resurface_on_new_sequence(self):
        from bbw_web import bff_server, store

        web_user = SimpleNamespace(
            authentication_source="web-session",
            native=SimpleNamespace(jd_chat=None),
            app=SimpleNamespace(session=SimpleNamespace(uid="42")),
            friend_message_peers={"99", "100"},
            match_message_peers=set(),
            conversation_message_peers={"99", "100"},
            blocked_message_peers=set(),
            blocked_by_message_peers=set(),
            peer_request_gate=store.PeerRequestGate(),
        )

        class PostHarness:
            path = "/api/im/conversations/dismiss"
            headers = {"Content-Type": "application/json"}

            def __init__(self, body_dict):
                self._body = body_dict
                self.result = None
                self._held_peer_lock = None
                self._held_user_lock = None

            def _check_api_origin(self):
                return True

            def sid(self):
                return "sid-dismiss"

            def user(self, _sid):
                return web_user

            def body(self):
                return dict(self._body)

            def ok(self, payload, status=200, **_kwargs):
                self.result = (status, payload)
                return self.result

        prev_store = bff_server.STORE
        bff_server.STORE = SimpleNamespace()
        try:
            ph = PostHarness(
                {
                    "items": [
                        {
                            "peer": "99",
                            "timestamp": 1800000000000,
                            "sequence": 500,
                            "message_id": "m-500",
                        },
                        {
                            "peer": "100",
                            "timestamp": 1800000100000,
                            "sequence": 0,
                            "message_id": "",
                        },
                    ]
                }
            )
            bff_server.Handler.do_POST(ph)
            if ph._held_peer_lock is not None:
                ph._held_peer_lock.release()
            self.assertEqual(ph.result[0], 200)
            self.assertTrue(ph.result[1]["ok"])
            self.assertEqual(web_user.jd_dismissed_peers["99"]["sequence"], 500)

            candidates = [
                {
                    "peer_id": "99",
                    "timestamp": 1800000000000 + 165000,
                    "activity_sequence": "500",
                    "message_id": "m-500",
                },
                {
                    "peer_id": "100",
                    "timestamp": 1800000100745,
                    "activity_sequence": "",
                    "message_id": "m-legacy",
                },
                {
                    "peer_id": "101",
                    "timestamp": 1800000050000,
                    "activity_sequence": "10",
                    "message_id": "m-10",
                },
            ]
            visible, changed = bff_server._filter_dismissed_conversation_items(
                candidates,
                web_user.jd_dismissed_peers,
            )
            self.assertTrue(changed)
            self.assertEqual([item["peer_id"] for item in visible], ["101"])

            # Sequence 501 (newer message) resurfaces peer 99 even if peer clock is slow
            newer_candidates = [
                {
                    "peer_id": "99",
                    "timestamp": 1800000000000 - 45000,
                    "activity_sequence": "501",
                    "message_id": "m-501",
                }
            ]
            visible_after_new, changed_after_new = bff_server._filter_dismissed_conversation_items(
                newer_candidates,
                web_user.jd_dismissed_peers,
            )
            self.assertFalse(changed_after_new)
            self.assertEqual([item["peer_id"] for item in visible_after_new], ["99"])

            # Explicit restore clears session dismissal state
            restore_ph = PostHarness({"peer": "99", "restore": True})
            bff_server.Handler.do_POST(restore_ph)
            if restore_ph._held_peer_lock is not None:
                restore_ph._held_peer_lock.release()
            self.assertEqual(restore_ph.result[0], 200)
            self.assertNotIn("99", web_user.jd_dismissed_peers)
        finally:
            bff_server.STORE = prev_store

    def test_jd_live_archives_all_frames_but_suppresses_pre_dismissal_replay_frames(self):
        import threading
        from bbw_web import jd_live

        archived_batches = []
        raw_frames = [
            {
                "id": "m-500",
                "fromUserId": "99",
                "toUserId": "42",
                "content": "删除前的旧缓冲消息",
                "type": "TEXT",
                "status": "DELIVERED",
                "seq": 500,
                "createdAt": 1800000000417,
            },
            {
                "id": "m-501",
                "fromUserId": "99",
                "toUserId": "42",
                "content": "删除后的全新消息",
                "type": "TEXT",
                "status": "DELIVERED",
                "seq": 501,
                "createdAt": 1800000010000,
            },
        ]

        jd_client = SimpleNamespace(
            poll_live=lambda cursor, limit=50: {
                "items": list(raw_frames),
                "cursor": "0123456789abcdef0123456789abcdef:2",
                "connected": True,
                "gap": False,
                "has_more": False,
            },
            poll_live_controls=lambda cursor, limit=50: {"items": [], "cursor": ""},
        )
        web_user = SimpleNamespace(
            lock=threading.RLock(),
            app=SimpleNamespace(session=SimpleNamespace(uid="42")),
            native=SimpleNamespace(jd_chat=jd_client),
            jd_dismissed_peers={},
        )
        identity = SimpleNamespace(
            user_id="user-uuid-42",
            external_account_id="ext-42",
            upstream_uid="42",
        )

        class FakePersistence:
            def trusted_message_block_snapshot(self, _id):
                return {"blacklist": [], "blacklisted_by": []}

            def can_message_peer(self, _id, _peer):
                return True

            def archive_jd_live_messages(self, _id, envelopes):
                archived_batches.append(envelopes)
                return {"ok": True}

            def conversation_dismissed_watermarks(self, _id, _peers):
                return {
                    "99": {
                        "timestamp": "2027-01-15T08:00:00+00:00",
                        "sequence": 500,
                        "message_id": "m-500",
                    }
                }

        status_code, payload = jd_live.live_messages(
            user=web_user,
            identity=identity,
            persistence=FakePersistence(),
            cursor="",
        )
        self.assertEqual(status_code, 200)
        self.assertEqual(len(archived_batches), 1)
        # Both frames were archived durably to PostgreSQL...
        self.assertEqual(len(archived_batches[0][0]["response_data"]["items"]), 2)
        # ...but only sequence 501 (> dismissed sequence 500) is replayed to the browser live feed
        self.assertEqual([item["id"] for item in payload["items"]], ["m-501"])


    def test_archived_conversations_filters_dismissed_peers_and_surfaces_newer_sequence(self):
        import uuid
        from contextlib import contextmanager
        from datetime import UTC, datetime
        from bbw_web import archive_api

        owner_id = uuid.uuid4()
        conv_hidden = SimpleNamespace(
            id=uuid.uuid4(),
            owner_user_id=owner_id,
            provider="tim",
            upstream_conversation_id="C2C88",
            peer_upstream_uid="88",
            kind="direct",
            title="已删会话",
            unread_count=0,
            unread_observed_at=datetime(2026, 12, 18, 8, 0, tzinfo=UTC),
            last_message_at=datetime(2026, 12, 18, 8, 0, tzinfo=UTC),
            extra_data={
                "dismissed_through_at": "2026-12-18T08:00:00+00:00",
                "dismissed_through_sequence": "20",
                "dismissed_message_id": "msg-20",
            },
        )
        conv_resurfaced = SimpleNamespace(
            id=uuid.uuid4(),
            owner_user_id=owner_id,
            provider="tim",
            upstream_conversation_id="C2C89",
            peer_upstream_uid="89",
            kind="direct",
            title="新消息会话",
            unread_count=0,
            unread_observed_at=datetime(2026, 12, 18, 8, 5, tzinfo=UTC),
            last_message_at=datetime(2026, 12, 18, 8, 5, tzinfo=UTC),
            extra_data={
                "dismissed_through_at": "2026-12-18T08:00:00+00:00",
                "dismissed_through_sequence": "20",
                "dismissed_message_id": "msg-20",
            },
        )
        msg_hidden = SimpleNamespace(
            id=uuid.uuid4(),
            upstream_message_id="msg-20",
            occurred_at=datetime(2026, 12, 18, 8, 0, tzinfo=UTC),
            body="旧消息",
            message_type="text",
            status="read",
            extra_data={"message_sequence": "20"},
        )
        msg_resurfaced = SimpleNamespace(
            id=uuid.uuid4(),
            upstream_message_id="msg-21",
            occurred_at=datetime(2026, 12, 18, 8, 5, tzinfo=UTC),
            body="删除后的新消息",
            message_type="text",
            status="sent",
            extra_data={"message_sequence": "21"},
        )

        @contextmanager
        def fake_scope():
            yield SimpleNamespace()

        req = SimpleNamespace(
            cookies={archive_api.legacy.COOKIE_NAME: "sid-arch"},
            app=SimpleNamespace(
                state=SimpleNamespace(
                    persistence=SimpleNamespace(
                        require_identity=lambda _s: SimpleNamespace(user_id=owner_id, upstream_uid="42"),
                        rate_limit=lambda *_a, **_kw: True,
                    )
                )
            ),
        )
        with patch.object(archive_api, "session_scope", fake_scope), patch.object(
            archive_api,
            "ConversationRepository",
            return_value=SimpleNamespace(list_for_owner=lambda *_a, **_kw: [conv_hidden, conv_resurfaced]),
        ), patch.object(
            archive_api,
            "MessageRepository",
            return_value=SimpleNamespace(
                latest_for_conversations=lambda *_a, **_kw: {
                    conv_hidden.id: msg_hidden,
                    conv_resurfaced.id: msg_resurfaced,
                }
            ),
        ), patch.object(archive_api, "_local_public_profile_map", return_value={}):
            payload = archive_api.archived_conversations(req, limit=100)
        self.assertTrue(payload["ok"])
        self.assertEqual([item["peer_id"] for item in payload["items"]], ["89"])
        self.assertEqual(payload["items"][0]["message_id"], "msg-21")


    def test_archived_conversations_prefers_newer_conversation_metadata_over_stale_archived_message(self):
        import uuid
        from contextlib import contextmanager
        from datetime import UTC, datetime
        from bbw_web import archive_api, normalize

        norm = normalize.normalize_conversation(
            {
                "peer_id": "77",
                "content": "最新摘要内容",
                "timestamp": "1800000900000",
                "sequence": "36475077",
            }
        )
        self.assertEqual(norm["preview_sequence"], "36475077")

        owner_id = uuid.uuid4()
        conv_newer_meta = SimpleNamespace(
            id=uuid.uuid4(),
            owner_user_id=owner_id,
            provider="tim",
            upstream_conversation_id="C2C77",
            peer_upstream_uid="77",
            kind="direct",
            title="测试对象",
            unread_count=0,
            unread_observed_at=datetime(2026, 12, 18, 11, 10, tzinfo=UTC),
            last_message_at=datetime(2026, 12, 18, 11, 10, tzinfo=UTC),
            extra_data={
                "last_message": "我在手机或列表刚发的最新消息",
                "preview_timestamp": "2026-12-18T11:10:00+00:00",
                "preview_sequence": "205",
                "preview_authoritative": True,
            },
        )
        stale_archived_msg = SimpleNamespace(
            id=uuid.uuid4(),
            upstream_message_id="msg-old-200",
            occurred_at=datetime(2026, 12, 18, 10, 0, tzinfo=UTC),
            body="一小时前对方的旧归档消息",
            message_type="text",
            status="read",
            extra_data={"message_sequence": "200"},
        )

        @contextmanager
        def fake_scope():
            yield SimpleNamespace()

        req = SimpleNamespace(
            cookies={archive_api.legacy.COOKIE_NAME: "sid-preview"},
            app=SimpleNamespace(
                state=SimpleNamespace(
                    persistence=SimpleNamespace(
                        require_identity=lambda _s: SimpleNamespace(user_id=owner_id, upstream_uid="42"),
                        rate_limit=lambda *_a, **_kw: True,
                    )
                )
            ),
        )
        with patch.object(archive_api, "session_scope", fake_scope), patch.object(
            archive_api,
            "ConversationRepository",
            return_value=SimpleNamespace(list_for_owner=lambda *_a, **_kw: [conv_newer_meta]),
        ), patch.object(
            archive_api,
            "MessageRepository",
            return_value=SimpleNamespace(
                latest_for_conversations=lambda *_a, **_kw: {conv_newer_meta.id: stale_archived_msg}
            ),
        ), patch.object(archive_api, "_local_public_profile_map", return_value={}):
            payload = archive_api.archived_conversations(req, limit=100)

        self.assertEqual(len(payload["items"]), 1)
        self.assertEqual(payload["items"][0]["last_message"], "我在手机或列表刚发的最新消息")
        self.assertEqual(payload["items"][0]["preview_sequence"], "205")

        from bbw_web import persistence as persistence_mod

        with patch.object(persistence_mod, "session_scope", fake_scope), patch.object(
            persistence_mod,
            "ConversationRepository",
            return_value=SimpleNamespace(
                list_for_peers_with_latest=lambda *_a, **_kw: [(conv_newer_meta, stale_archived_msg)]
            ),
        ):
            summary_map = persistence_mod.RuntimePersistence.conversation_summary_map(
                SimpleNamespace(),
                SimpleNamespace(user_id=owner_id),
                ["77"],
            )
        self.assertEqual(summary_map["77"]["last_message"], "我在手机或列表刚发的最新消息")
        self.assertEqual(summary_map["77"]["preview_sequence"], "205")

    def test_capture_product_response_enqueues_confirmed_jd_send_for_immediate_server_archive(self):
        import uuid
        from bbw_web.persistence import RuntimePersistence

        enqueued = []
        dummy = SimpleNamespace(
            enqueue_message_archive=lambda **kwargs: enqueued.append(kwargs) or True,
            _claim_response_digest=lambda *_a, **_kw: False,
            set_web_presence=lambda *_a, **_kw: None,
        )
        identity = SimpleNamespace(
            user_id=uuid.uuid4(),
            external_account_id=uuid.uuid4(),
            upstream_uid="42",
        )

        # 1) Confirmed 200 JD send -> immediately enqueued for durable PostgreSQL archive
        queued = RuntimePersistence.capture_product_response(
            dummy,
            sid="sid-1",
            identity=identity,
            method="POST",
            path="/api/im/rest/send",
            query={},
            request_data={"to": "99", "text": "无痕模式刚发出的消息", "client_message_id": "cmid-1"},
            response_data={
                "ok": True,
                "provider": "jd-chat",
                "source": "jd_chat",
                "from": "42",
                "to": "99",
                "message_id": "8f4e2a10-1234-4567-89ab-cdef01234567",
                "msg_key": "8f4e2a10-1234-4567-89ab-cdef01234567",
                "sequence": "36475100",
                "timestamp": 1800000900123,
            },
            status=200,
            client_ip="127.0.0.1",
        )
        self.assertIs(queued, True)
        self.assertEqual(len(enqueued), 1)
        archived_payload = enqueued[0]["payload"]
        self.assertEqual(archived_payload["direction"], "outgoing")
        self.assertEqual(archived_payload["peer_uid"], "99")
        self.assertEqual(archived_payload["upstream_message_id"], "8f4e2a10-1234-4567-89ab-cdef01234567")
        self.assertEqual(archived_payload["text"], "无痕模式刚发出的消息")
        self.assertEqual(archived_payload["message_sequence"], "36475100")

        # 2) Indeterminate 202 delivery_uncertain send -> NOT prematurely archived
        queued = RuntimePersistence.capture_product_response(
            dummy,
            sid="sid-1",
            identity=identity,
            method="POST",
            path="/api/im/rest/send",
            query={},
            request_data={"to": "99", "text": "待确认消息"},
            response_data={
                "ok": True,
                "delivery_uncertain": True,
                "provider": "jd-chat",
                "to": "99",
                "message_id": "8f4e2a10-9999-4567-89ab-cdef01234567",
            },
            status=202,
            client_ip="127.0.0.1",
        )
        self.assertIs(queued, False)
        self.assertEqual(len(enqueued), 1)


if __name__ == "__main__":
    unittest.main()
