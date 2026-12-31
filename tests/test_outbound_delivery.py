"""Offline, cross-layer tests of the production send route and its side effects."""

import json
import sys
import time
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from starlette.requests import Request

from bbw_agent.action_executor import AccountActionError, _send_private_message
from bbw_prod.message_delivery import MESSAGE_SEND_PATHS, DeliveryState, confirmed_send, tim_send_state
from bbw_protocol.adapters.jd_chat import JdChatClient, JdChatResult
from bbw_protocol.adapters.tim_rest import RestResult, TimRestClient
from bbw_protocol.client import ApiResult
from bbw_web import api, bff_server
from bbw_web.message_sender import ChatSender
from bbw_web.persistence import RuntimePersistence, UserIdentity
from bbw_web.store import SessionStore, WebUser


class DeliveryContractTests(unittest.TestCase):
    def test_rejected_ack_classifies_only_control_fields_and_never_writes_twice(self):
        for reason, expected in (("发言频繁，请稍后重试", "rate_limit"), ("content_filter", "content"),
                                 ("聊天权限不足", "access"), ("系统繁忙", "temporary"),
                                 ("token_expired", "auth"), ("消息过长", "size"), ("", "unknown")):
            with self.subTest(reason=reason):
                adapter = Mock()
                adapter.send_text.return_value = JdChatResult(False, 502, {
                    "ws_sent": True, "delivery_rejected": True,
                    "data": {"messageId": "original", "status": "SENT", "content": "敏感文字不应被分析"},
                    "ack": {"messageId": "control", "type": "ACK", "status": "REJECTED",
                            "content": "original", "errorReason": reason + " PRIVATE_FRAME"},
                })
                tim = Mock()
                sender = ChatSender(SimpleNamespace(jd_chat=adapter, tim_rest=tim), "42", "9", "attempt")
                with self.assertLogs("bbw_web.message_sender", "WARNING") as logs:
                    reply, status = sender.send_text("test", quote={}, local_only=False, local_sender=None,
                                                      history_mirror=Mock(side_effect=AssertionError))
                self.assertEqual((status, reply["message_id"], reply["rejection_reason"]), (409, "original", expected))
                self.assertTrue(reply["delivery_rejected"])
                self.assertFalse(reply["retryable"])
                self.assertNotIn("PRIVATE_FRAME", str(reply) + str(logs.output))
                self.assertNotIn("original", str(logs.output))
                self.assertNotIn("敏感文字", str(reply) + str(logs.output))
                self.assertIn("jd_send_rejected via=ws reason=" + expected, logs.output[0])
                adapter.send_text.assert_called_once()
                tim.send_text.assert_not_called()

    def test_confirmed_positions_are_consistent_for_text_images_and_other_media(self):
        for kind in ("text", "image", "audio", "video", "face", "file"):
            for extra, expected in (
                ({"msgSeq": "233"}, "233"),
                ({"data": {"messageId": "sent", "msg_sequence": "234"}}, "234"),
                ({"ack": {"type": "ACK", "messageId": "sent", "sequence": "235"}}, "235"),
                ({"ack": {"type": "ACK", "messageId": "control", "sequence": "999",
                          "content": {"messageId": "sent", "seq": "236"}}}, "236"),
                ({"ack": {"type": "ACK", "content": "sent", "messageId": "control", "sequence": "999"}}, ""),
                ({"ack": {"type": "ACK", "messageId": "other", "sequence": "999"}}, ""),
            ):
                with self.subTest(kind=kind, fields=list(extra), expected=expected):
                    adapter = Mock()
                    result = JdChatResult(True, 200, {"messageId": "sent", "ws_sent": True, **extra})
                    sender = ChatSender(SimpleNamespace(jd_chat=adapter), "42", "9", "attempt")
                    if kind == "text":
                        adapter.send_text.return_value = result
                        reply, status = sender.send_text("hello", quote={}, local_only=False, local_sender=None,
                                                          history_mirror=Mock(side_effect=AssertionError))
                    else:
                        reply, status = sender.send_rich(Mock(return_value=result), label="附件", fields={"kind": kind})
                    self.assertEqual(status, 200)
                    self.assertEqual(reply.get("sequence", ""), expected)
                    self.assertEqual(reply.get("message_id"), "sent")

    def test_only_browser_confirmed_receipts_can_trigger_server_side_effects(self):
        cases = Path(__file__).with_name("fixtures") / "chat_delivery.json"
        for status, body, expected in json.loads(cases.read_text(encoding="utf-8")):
            with self.subTest(status=status, body=body):
                self.assertEqual(confirmed_send(status, body), expected == "sent")


class _Persistence(RuntimePersistence):
    """Run the real capture and policy code, replacing only I/O."""

    def __init__(self):
        self.identity = UserIdentity(uuid.uuid4(), uuid.uuid4(), "42")
        self.require_identity = Mock(return_value=self.identity)
        self.revoke_non_provider_session = Mock(return_value=False)
        self.rate_limit = Mock(return_value=True)
        self.can_message_peer = Mock(return_value=True)
        self.grant_message_peers = Mock()
        self.enqueue_message_archive = Mock(return_value=True)
        self._claim_response_digest = Mock(return_value=False)
        self.cleared = []

    def clear_conversations_dismissed(self, identity, peers):
        self.cleared.extend(peers)


class OutboundDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.persistence = _Persistence()
        self.http = Mock()
        with patch("bbw_protocol.adapters.jd_chat.httpx.Client", return_value=self.http):
            self.jd = JdChatClient("test-only", base_url="https://example.invalid")
        self.real_ws = self.jd.send_text_ws
        self.jd.send_text_ws = Mock(return_value=JdChatResult(
            False, 0, {"ws_sent": False, "delivery_uncertain": False}
        ))
        self.tim = Mock(return_value=RestResult(True, "send", data={"MsgKey": "tim-1"}))
        self.mirror = Mock(return_value=ApiResult(True, 200, "true", data=True))
        self.user = WebUser(
            web_sid="test-session",
            app=SimpleNamespace(
                session=SimpleNamespace(uid="42", logged_in=True),
                im=SimpleNamespace(history_message_insert=self.mirror),
            ),
            native=SimpleNamespace(jd_chat=self.jd, tim_rest=SimpleNamespace(send_text=self.tim)),
        )
        self.user.friend_message_peers.add("9")
        self.user.blocked_message_peers_snapshot_at = time.monotonic()
        self.user.blocked_by_message_peers_snapshot_at = time.monotonic()
        self.user.jd_dismissed_peers = {"9": {"sequence": "21"}}
        self.store = SessionStore(runtime_provider=SimpleNamespace())
        self.store.put(self.user)
        self.addCleanup(self.store.close)

    def send(self, path="/api/im/rest/send", *, expect_ws=True, **extra):
        settings = SimpleNamespace(trust_proxy_headers=False, upstream_auth_mode="provider-only")
        state = SimpleNamespace(persistence=self.persistence, settings=settings)
        request = Request({
            "type": "http", "method": "POST", "scheme": "http",
            "path": path, "query_string": b"",
            "headers": [
                (b"host", b"testserver"), (b"content-type", b"application/json"),
                (b"cookie", f"{bff_server.COOKIE_NAME}=test-session".encode()),
            ],
            "client": ("127.0.0.1", 12345), "app": SimpleNamespace(state=state),
        })
        body = json.dumps({"to": "9", "text": "example", "client_message_id": "client-1", **extra})
        with patch.object(bff_server, "STORE", self.store):
            result = api._legacy_dispatch_sync(request, body.encode())
        if path == "/api/im/rest/send" and expect_ws:
            self.jd.send_text_ws.assert_called_once()
        return result.status_code, json.loads(result.body)

    def assert_no_confirmation(self):
        self.assertIn("9", self.user.jd_dismissed_peers)
        self.assertNotIn("9", self.user.conversation_message_peers)
        self.assertEqual(self.persistence.cleared, [])
        self.persistence.grant_message_peers.assert_not_called()
        self.persistence.enqueue_message_archive.assert_not_called()
        self.mirror.assert_not_called()

    def test_lost_http_response_cannot_send_again_through_tim(self):
        self.http.request.side_effect = httpx.ReadTimeout("simulated response loss")
        status, body = self.send()
        self.http.request.assert_called_once()
        self.tim.assert_not_called()
        self.assertEqual(status, 202)
        self.assertEqual(body["delivery"], "pending")
        self.assertEqual(body["client_message_id"], "client-1")
        self.assertFalse(body["retryable"])
        self.assert_no_confirmation()

    def test_full_transport_chain_connect_failure_then_lost_http_response(self):
        self.jd.send_text_ws.side_effect = self.real_ws
        connect = Mock(side_effect=ConnectionRefusedError("not connected"))
        self.http.request.side_effect = httpx.ReadTimeout("lost reply")
        with patch.dict(sys.modules, {"websockets": SimpleNamespace(connect=connect)}):
            status, body = self.send()
        self.assertEqual((status, body["delivery"]), (202, "pending"))
        connect.assert_called_once()
        self.http.request.assert_called_once()
        self.tim.assert_not_called()
        self.assert_no_confirmation()

    def test_negative_boolean_ack_cannot_confirm_or_trigger_a_fallback(self):
        self.jd.send_text_ws.side_effect = self.real_ws

        class Socket:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

            async def send(self, data):
                self.mid = json.loads(data)["messageId"]

            async def recv(self):
                return json.dumps({"type": "ACK", "messageId": self.mid, "success": False, "ok": False})

        with patch.dict(sys.modules, {"websockets": SimpleNamespace(connect=Mock(return_value=Socket()))}):
            status, response = self.send()
        self.assertEqual(status, 409, response)
        self.http.request.assert_not_called()
        self.tim.assert_not_called()
        self.assert_no_confirmation()

    def test_quote_skips_incapable_http_and_old_adapter_without_sending_plain_text(self):
        for old in ("", "send_text_ws", "send_text"):
            with self.subTest(old=old):
                if old:
                    setattr(self.jd, old, lambda sender, peer, text: self.fail("quote dropped"))
                status, data = self.send(
                    expect_ws=not old, quote={"message_id": "original", "text": "reply", "sender_uid": "9"},
                )
                self.http.request.assert_not_called()
                self.assertEqual(status, 200, data)
                self.assertIn("original", self.tim.call_args.kwargs["cloud_custom_data"])
                self.tim.reset_mock()

    def test_archive_uses_the_submitted_frame_instead_of_untrusted_request_fields(self):
        self.jd.send_text_ws.return_value = JdChatResult(True, 200, {
            "messageId": "new", "ws_sent": True, "data": {"quote": {"messageId": "posted", "content": "trimmed"}},
        })
        self.assertEqual(self.send(quote={"message_id": "not-sent", "text": "original"})[0], 200)
        archived = self.persistence.enqueue_message_archive.call_args.kwargs["payload"]["quote"]
        self.assertEqual((archived["message_id"], archived["text"]), ("posted", "trimmed"))

    def test_full_transport_chain_exception_during_ws_write_stops_immediately(self):
        self.jd.send_text_ws.side_effect = self.real_ws
        writes = []

        class Socket:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                pass

            async def send(self, data):
                writes.append(json.loads(data))
                raise ConnectionError("lost during write")

        connect = Mock(return_value=Socket())
        with patch.dict(sys.modules, {"websockets": SimpleNamespace(connect=connect)}):
            status, body = self.send()
        self.assertEqual(len(writes), 1)
        self.assertEqual((status, body["message_id"]), (202, writes[0]["messageId"]))
        self.http.request.assert_not_called()
        self.tim.assert_not_called()
        self.assert_no_confirmation()

    def test_http_gateway_failure_is_pending_not_a_negative_ack(self):
        self.http.request.return_value = httpx.Response(502, text="bad gateway")
        self.assertEqual(self.send()[0], 202)
        self.tim.assert_not_called()
        self.assert_no_confirmation()

    def test_mixed_receipts_do_not_confirm_a_send_or_start_another_transport(self):
        class Socket:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

            async def send(self, data):
                self.mid = json.loads(data)["messageId"]

            async def recv(self):
                return json.dumps({"type": "ACK", "messageId": self.mid, **fields})

        for transport in ("ws", "http"):
            for fields, expected in (
                ({"delivery": "sent", "status": "FAILED"}, 202),
                ({"delivery": "sent", "status": "PENDING"}, 202),
                ({"delivery": "failed", "status": "SENT"}, 202),
                ({"status": "FAILED"}, 409),
                ({"ok": "false"}, 409),
                ({"success": 0}, 409),
                ({"data": {"code": 500}}, 202),
                ({"pending": True}, 202),
                ({"data": {"processing": True}}, 202),
                ({"queued": True}, 202),
                ({"error": "failed"}, 202),
                ({"data": {"error": "failed"}}, 202),
                ({"data": {"delivery_not_sent": True}}, 202),
                ({"delivery_not_sent": True}, 202),
                ({"ws_sent": False}, 202),
                ({"deliveryRejected": True}, 409),
                ({"data": {"ok": "invalid"}}, 202),
                ({"data": {"status": "REJECTED"}}, 409),
                ({"success": True, "data": {"ok": False}}, 202),
            ):
                with self.subTest(transport=transport, fields=fields):
                    self.jd.send_text_ws.reset_mock()
                    self.http.request.reset_mock()
                    self.jd.send_text_ws.side_effect = self.real_ws if transport == "ws" else None
                    self.http.request.return_value = httpx.Response(200, json={"messageId": "http-id", **fields})
                    with patch.dict(sys.modules, {"websockets": SimpleNamespace(connect=Mock(return_value=Socket()))}):
                        status, result = self.send()
                    self.assertEqual(status, expected, result)
                    if expected == 202:
                        self.assertEqual(result["delivery"], "pending")
                        self.assertFalse(result["retryable"])
                        self.assertTrue(result["message_id"])
                    self.assertEqual(self.http.request.call_count, int(transport == "http"))
                    self.tim.assert_not_called()
                    self.assert_no_confirmation()

    def test_legacy_adapter_cannot_confirm_negative_ack_or_override_pending_with_ws_sent_false(self):
        for result in (
            JdChatResult(False, 0, {"ws_sent": False, "status": "PENDING"}),
            JdChatResult(False, 0, {"ws_sent": False, "status": "SENT"}),
            JdChatResult(False, 0, {"ws_sent": False, "queued": True}),
            JdChatResult(False, 0, {"ws_sent": False, "data": {"processing": True}}),
            JdChatResult(True, 200, {"messageId": "legacy", "ack": {"error": "failed"}}),
            JdChatResult(False, 0, {"ws_sent": False, "data": {"status": "PROCESSING"}}),
            JdChatResult(False, 0, {"ws_sent": False, "ack": None, "data": {"ws_sent": True}}),
            JdChatResult(True, 200, {"messageId": "legacy", "ack": {"type": "NACK"}}),
            JdChatResult(True, 200, {"messageId": "legacy", "ack": {"code": 500}}),
            JdChatResult(True, 200, {"messageId": "legacy", "ack": {"deliveryNotSent": True}}),
            JdChatResult(True, 200, {"messageId": "legacy", "data": {"success": False}}),
            JdChatResult(True, 200, {"messageId": "legacy", "ack": {"delivery": "sent", "status": "FAILED"}}),
        ):
            with self.subTest(result=result):
                self.jd.send_text_ws.reset_mock()
                self.jd.send_text_ws.return_value = result
                self.assertEqual(self.send()[0], 202)
                self.http.request.assert_not_called()
                self.tim.assert_not_called()
                self.assert_no_confirmation()

    def test_http_rejection_is_final(self):
        self.http.request.return_value = httpx.Response(403, json={"success": False})
        self.assertEqual(self.send()[0], 409)
        self.tim.assert_not_called()
        self.assert_no_confirmation()

    def test_http_pending_id_is_preserved_for_reconciliation_not_confirmation(self):
        self.http.request.return_value = httpx.Response(
            202, json={"success": True, "data": {"messageId": "pending-42"}}
        )
        status, body = self.send()
        self.assertEqual((status, body["message_id"]), (202, "pending-42"))
        self.tim.assert_not_called()
        self.assert_no_confirmation()

    def test_redirect_invalid_or_ambiguous_http_receipts_are_not_replayable(self):
        for response in (
            httpx.Response(307, headers={"Location": "https://example.invalid/redirect"}),
            httpx.Response(408),
            httpx.Response(200, text="not JSON"),
            httpx.Response(204),
            httpx.Response(200, json={"code": 502, "success": False}),
            httpx.Response(200, json={"code": 202, "success": True}),
            httpx.Response(200, json={"ok": True, "data": {"delivery": "pending"}}),
            httpx.Response(200, json={"messageId": "received", "status": "PROCESSING"}),
            httpx.Response(200, json={"messageId": {"unexpected": "object"}}),
            httpx.Response(200, json={"messageId": "conflict", "delivery_not_sent": True}),
        ):
            with self.subTest(response=response):
                self.jd.send_text_ws.reset_mock()
                self.http.request.reset_mock()
                self.http.request.return_value = response
                self.assertEqual(self.send()[0], 202)
                self.http.request.assert_called_once()
                self.assertFalse(self.http.request.call_args.kwargs["follow_redirects"])
                self.tim.assert_not_called()
                self.assert_no_confirmation()

    def test_ambiguous_ws_never_starts_a_second_transport(self):
        for result in (
            JdChatResult(False, 502),
            JdChatResult(True, 202, {"messageId": "a"}),
            JdChatResult(True, 502, {"messageId": "b"}),
            JdChatResult(False, 504, {"ws_sent": False, "deliveryUncertain": "true"}),
            JdChatResult(False, 504, {"ws_sent": False, "ack": {"delivery_uncertain": True}}),
            JdChatResult(False, 0, {"ws_sent": False, "data": {"ws_sent": True}}),
        ):
            with self.subTest(result=result):
                self.jd.send_text_ws.reset_mock()
                self.jd.send_text_ws.return_value = result
                self.assertEqual(self.send()[0], 202)
                self.http.request.assert_not_called()
                self.tim.assert_not_called()
                self.assert_no_confirmation()

    def test_ws_implementation_error_is_not_retried_or_exposed(self):
        self.jd.send_text_ws.side_effect = TypeError("private wire detail")
        status, body = self.send()
        self.assertEqual((status, body["message_id"]), (202, self.jd.message_id_for_client("42", "9", "client-1")))
        self.assertNotIn("private wire detail", str(body))
        self.http.request.assert_not_called()
        self.tim.assert_not_called()
        self.assert_no_confirmation()

    def test_ws_pending_keeps_hidden_state_and_grants_unchanged(self):
        self.jd.send_text_ws.return_value = JdChatResult(
            False, 504, {"ws_sent": True, "delivery_uncertain": True, "messageId": "jd-1"}
        )
        status, body = self.send()
        self.assertEqual((status, body["message_id"]), (202, "jd-1"))
        self.http.request.assert_not_called()
        self.tim.assert_not_called()
        self.assert_no_confirmation()

    def test_nack_cannot_resurrect_hidden_conversations(self):
        self.jd.send_text_ws.return_value = JdChatResult(
            False, 502, {"ws_sent": True, "delivery_rejected": True}
        )
        self.assertEqual(self.send()[0], 409)
        self.http.request.assert_not_called()
        self.tim.assert_not_called()
        self.assert_no_confirmation()

    def test_confirmed_http_send_commits_each_effect_once(self):
        self.http.request.return_value = httpx.Response(200, json={"messageId": "jd-1"})
        status, body = self.send()
        self.assertEqual((status, body["message_id"]), (200, "jd-1"))
        self.tim.assert_not_called()
        self.mirror.assert_not_called()
        self.assertNotIn("9", self.user.jd_dismissed_peers)
        self.assertIn("9", self.user.conversation_message_peers)
        self.assertEqual(self.persistence.cleared, ["9"])
        self.persistence.grant_message_peers.assert_called_once()
        self.persistence.enqueue_message_archive.assert_called_once()

    def test_connect_failure_allows_one_backup_attempt_with_same_client_id(self):
        self.http.request.side_effect = httpx.ConnectError("not connected")
        self.assertEqual(self.send()[0], 200)
        self.tim.assert_called_once_with("42", "9", "example", idempotency_key="client-1")
        self.mirror.assert_called_once()

    def test_failed_backup_does_not_mirror_or_grant(self):
        self.http.request.side_effect = httpx.ConnectError("not connected")
        self.tim.return_value = RestResult(False, "send", error_code=123)
        self.assertEqual(self.send()[0], 400)
        self.tim.assert_called_once()
        self.assert_no_confirmation()

    def test_policy_only_grants_the_recipient_in_a_confirmed_handler_receipt(self):
        for path in MESSAGE_SEND_PATHS:
            with self.subTest(path=path):
                args = dict(identity=self.persistence.identity, method="POST", path=path,
                            request_data={"to": "other", "uid": "different"})
                for status, receipt in (
                    (202, {"ok": True, "to": "9"}),
                    (200, {"ok": True, "to": "9", "delivery_uncertain": True}),
                    (200, {"ok": True, "to": "9", "delivery": "pending"}),
                    (200, {"ok": True}),
                ):
                    self.persistence.remember_message_policy_response(
                        **args, status=status, response_data=receipt,
                    )
                self.persistence.grant_message_peers.assert_not_called()
                self.persistence.remember_message_policy_response(
                    **args, status=200, response_data={"ok": True, "target_id": "9"},
                )
                self.persistence.grant_message_peers.assert_called_once()
                self.assertEqual(self.persistence.grant_message_peers.call_args.kwargs["peers"], ["9"])
                self.persistence.grant_message_peers.reset_mock()

    def test_timeout_of_last_transport_is_not_a_retryable_failure(self):
        self.http.request.side_effect = httpx.ConnectError("not connected")
        self.tim.return_value = RestResult(False, "send", error_code=-1, failure_kind="timeout")
        status, body = self.send()
        self.assertEqual((status, body["delivery"]), (202, "pending"))
        self.assertFalse(body["retryable"])
        self.tim.assert_called_once()
        self.assert_no_confirmation()

    def test_sticker_validation_and_receipts_follow_the_same_confirmation_rule(self):
        path = "/api/im/sticker/send"
        self.assertEqual(self.send(path)[0], 400)
        self.assert_no_confirmation()
        for result, expected in (
            (JdChatResult(False, 502, {"delivery_rejected": True}), 409),
            (JdChatResult(False, 0, {"ws_sent": False}), 502),
            (JdChatResult(True, 202, {"delivery_uncertain": True}), 202),
            (RuntimeError("post-write failure"), 202),
        ):
            with self.subTest(result=result):
                self.jd.send_sticker = Mock(side_effect=[result])
                status, body = self.send(path, name="test")
                self.jd.send_sticker.assert_called_once()
                self.assertEqual(status, expected)
                self.assertIs(body["retryable"], status == 502)
                self.assert_no_confirmation()
        self.jd.send_sticker = Mock(return_value=JdChatResult(True, 200, {"messageId": "stk-1"}))
        self.assertEqual(self.send(path, name="test")[0], 200)
        self.assertNotIn("9", self.user.jd_dismissed_peers)
        self.assertEqual(self.persistence.cleared, ["9"])
        self.persistence.grant_message_peers.assert_called_once()
        self.persistence.enqueue_message_archive.assert_called_once()


class TimReceiptTests(unittest.TestCase):
    def test_transport_preserves_202_and_avoids_redirect_replay(self):
        client = TimRestClient.__new__(TimRestClient)
        client.admin_id, client.sdk_app_id, client.timeout = "test", 0, 1
        client._usersig = Mock(return_value="test-only")
        client._http = Mock()
        for status in (202, 307):
            client._http.post.return_value = httpx.Response(status, json={"ActionStatus": "OK"})
            result = client.call("openim/sendmsg", {})
            self.assertIs(tim_send_state(result), DeliveryState.PENDING)
            self.assertFalse(client._http.post.call_args.kwargs["follow_redirects"])

    def test_ambiguous_or_inconsistent_tim_envelopes_cannot_confirm(self):
        for receipt in (
            RestResult(True, "send", data={"raw": "unexpected"}),
            RestResult(True, "send", data={"ActionStatus": "FAIL"}),
            RestResult(True, "send", data={"ActionStatus": "PENDING", "MsgKey": "key"}),
            RestResult(True, "send", data={"ActionStatus": "OK", "ErrorCode": 7}),
            RestResult(True, "send", data={"MsgKey": "key"}, status_code="502"),
            RestResult(True, "send", data={"MsgKey": "key"}, error_code="malformed"),
        ):
            self.assertIsNot(tim_send_state(receipt), DeliveryState.CONFIRMED)

    def test_agent_timeout_does_not_write_history_and_closes_all_owned_clients(self):
        identity = SimpleNamespace(owner_user_id=uuid.uuid4(), external_account_id=uuid.uuid4(),
                                   upstream_uid="42", match_pool_online_list_enabled=False, sid="sid")
        user = WebUser(web_sid="sid", app=SimpleNamespace(session=SimpleNamespace(uid="42"), client=Mock()),
                       native=SimpleNamespace(tim_rest=Mock(), jd_chat=Mock()))
        user.internal_user_id = str(identity.owner_user_id)
        user.external_account_id = str(identity.external_account_id)
        user.native.tim_rest.send_text.return_value = RestResult(True, "send", data={}, status_code=202)
        persistence = SimpleNamespace(can_message_peer=Mock(return_value=True), restore_web_user=Mock(return_value=user),
                                      remember_agent_external_text_message=Mock())
        with self.assertRaises(AccountActionError) as error:
            _send_private_message(identity=identity, persistence=persistence, target="9",
                                  content="test", idempotency_key="stable-test-only")
        self.assertTrue(error.exception.outcome_unknown)
        user.native.tim_rest.send_text.assert_called_once()
        persistence.remember_agent_external_text_message.assert_not_called()
        user.app.client.close.assert_called_once()
        user.native.tim_rest.close.assert_called_once()
        user.native.jd_chat.close.assert_called_once()
