"""Offline worker regression tests: an unavailable TIM must not hide a failed JD read."""

from __future__ import annotations

import json
from contextlib import ExitStack, nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from bbw_prod import db as database
from bbw_prod.compatibility import CompatibilityMode
from bbw_protocol.adapters.jd_chat import JdChatResult
from bbw_web import bff_server as bff, jobs
from bbw_web.persistence import RuntimePersistence
from bbw_web.providers import LegacyBanghuaProvider


class JdHistorySyncTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())

        def replace(target, name, **kw):
            return stack.enter_context(patch.object(target, name, **kw))

        self.now = datetime(2026, 12, 24, 1, 15, tzinfo=UTC)
        self.owner, self.account_id = uuid.uuid4(), uuid.uuid4()
        self.user = SimpleNamespace(
            id=self.owner, status="active", disabled_at=None, chat_retention_days=7,
            profile={"nickname": "fixture", "userToken": "untrusted-profile-value"},
        )
        self.account = SimpleNamespace(
            id=self.account_id, user_id=self.owner, upstream_uid="42", provider="beibeiwu",
            sync_enabled=True, token_encrypted={"sealed": "test"}, token_expires_at=None,
        )
        self.settings = SimpleNamespace(
            active_sync_seconds=300, inactive_sync_seconds=3600, message_retention_days=180,
            redis_url="redis://never.invalid", redis_prefix="test",
        )
        replace(jobs, "compatibility_mode", return_value=CompatibilityMode.ENABLED)
        replace(jobs, "utcnow", return_value=self.now)
        replace(jobs, "get_settings", return_value=self.settings)
        for obj in (jobs, database):
            replace(obj, "session_scope", side_effect=lambda: nullcontext(Mock()))
        self.binding = replace(
            jobs.ExternalAccountRepository, "get_user_binding",
            return_value=(self.user, self.account),
        )
        self.cursor = replace(jobs.SyncCursorRepository, "get", return_value=None)
        replace(jobs, "_active_owner_ids", return_value={self.owner})
        self.durable = replace(jobs, "_durable_message_conversations")
        self.peers("51")
        self.ingest = replace(jobs, "ingest_history_response", side_effect=self.archive)
        self.save = replace(jobs, "_save_sync_result")
        self.redis = replace(jobs.Redis, "from_url").return_value
        self.redis.get.return_value = b"60020"
        self.tim = replace(jobs, "_default_message_history_transport").return_value
        self.cipher = replace(jobs.CredentialCipher, "from_settings").return_value
        self.cipher.decrypt_text.return_value = "test-session"
        self.blocks = replace(
            RuntimePersistence, "trusted_message_block_snapshot",
            return_value={"blacklist": [], "blacklisted_by": []},
        )
        self.allowed = replace(RuntimePersistence, "can_message_peer", return_value=True)
        self.restore = replace(LegacyBanghuaProvider, "create_runtime_from_state")
        self.runtime = self.restore.return_value
        self.runtime.app.session.uid = "42"
        self.jd = self.runtime.native.jd_chat
        self.jd.history.return_value = JdChatResult(True, 200, [])

    def peers(self, *uids):
        self.durable.return_value = [{"peer_id": peer} for peer in uids]

    @staticmethod
    def archive(_owner, _account, path, _query, data, *, expected_sync_uid=None):
        field = "conversations" if path.endswith("/conversations") else "messages_created"
        return {"ok": True, field: len(data["items"])}

    def row(self, **kw):
        return {
            "messageId": "message-1", "fromUserId": "51", "toUserId": "42",
            "timestamp": int(self.now.timestamp() * 1000), "type": "TEXT",
            "content": "synthetic private text", **kw,
        }

    def sync(self):
        return jobs.sync_account_history(str(self.owner), str(self.account_id))

    def test_same_denial_is_not_retried_by_active_sync_or_extended_by_ticks(self):
        self.jd.history.return_value = JdChatResult(False, 401, {})
        res = self.sync()
        self.assertEqual(res["history_reason"], "jd_access_denied")
        self.assertNotIn("jd_denied", res)
        original = self.save.call_args.kwargs["summary"]
        self.assertEqual(original["jd_denied"]["at"], self.now.isoformat())
        self.assertNotIn("test-session", str(original))
        self.jd.history.reset_mock()
        self.cipher.decrypt_text.reset_mock()
        for minutes in (5, 40, 59):
            checkpoint = self.save.call_args.kwargs["summary"]
            self.cursor.return_value = SimpleNamespace(cursor=json.dumps(checkpoint), watermark_at=None)
            with patch.object(jobs, "utcnow", return_value=self.now + timedelta(minutes=minutes)):
                held = self.sync()
            self.assertEqual(held["history_state"], "blocked")
            self.assertEqual(held["history_reason"], "jd_access_cooldown")
            self.assertEqual(held["jd_requests"], 0)
            self.assertEqual(self.save.call_args.kwargs["summary"]["jd_denied"], original["jd_denied"])
            self.assertFalse(self.save.call_args.kwargs["succeeded"])
        self.cipher.decrypt_text.assert_not_called()
        self.jd.history.assert_not_called()
        self.jd.history.return_value = JdChatResult(True, 200, [])
        with patch.object(jobs, "utcnow", return_value=self.now + timedelta(hours=1)):
            self.assertEqual(self.sync()["history_state"], "synced")
        self.assertNotIn("jd_denied", self.save.call_args.kwargs["summary"])
        self.jd.history.assert_called_once()

    def test_hold_is_lifted_for_new_login_new_chat_session_or_tim_recovery(self):
        then = self.now - timedelta(minutes=3)
        self.cursor.return_value = SimpleNamespace(
            cursor=json.dumps({"jd_denied": {"at": then.isoformat(), "independent": False}}),
            watermark_at=None,
        )
        self.account.last_authenticated_at = self.now - timedelta(minutes=1)
        self.assertEqual(self.sync()["history_state"], "synced")
        self.account.last_authenticated_at = self.now - timedelta(hours=1)
        self.account.jd_chat_token_encrypted = {"sealed": "fixture"}
        self.assertEqual(self.sync()["history_state"], "synced")
        self.assertEqual(self.jd.history.call_count, 2)
        self.account.jd_chat_token_encrypted = None
        self.redis.get.return_value = None
        with patch.object(jobs, "_tim_recent_conversations", return_value=[]), patch.object(
            jobs, "_tim_roaming_history", return_value=([], 1),
        ) as tim:
            recovered = self.sync()
        self.assertEqual(recovered["history_state"], "synced")
        tim.assert_called_once()
        self.assertEqual(self.jd.history.call_count, 2)

    def test_invalid_or_future_hold_cannot_indefinitely_delay_reconciliation(self):
        for marker in (None, "not-a-marker", {}, {"at": "tomorrow", "independent": False},
                       {"at": (self.now + timedelta(days=1)).isoformat(), "independent": False}):
            self.assertIsNone(jobs._jd_denial_hold({"jd_denied": marker}, None, False, self.now))

    def test_previous_release_denial_cools_down_but_a_new_session_is_not_suppressed(self):
        previous = {"history_reason": "jd_access_denied"}
        denied_at = self.now - timedelta(minutes=6)
        self.cursor.return_value = SimpleNamespace(
            cursor=json.dumps(previous), last_attempted_at=denied_at, watermark_at=None,
        )
        self.assertEqual(self.sync()["history_reason"], "jd_access_cooldown")
        self.jd.history.assert_not_called()
        self.assertIsNone(jobs._jd_denial_hold(
            previous, None, True, self.now, last_attempted_at=denied_at,
        ))
        self.assertIsNone(jobs._jd_denial_hold(
            previous, self.now, False, self.now, last_attempted_at=denied_at,
        ))

    def test_suspended_tim_restores_bound_jd_session_and_commits_real_history(self):
        self.jd.history.return_value = JdChatResult(True, 200, [self.row(), self.row()])
        result = self.sync()
        self.jd.history.assert_called_once_with(peer_id="51", limit=100, timeout=12.0)
        self.tim.recent_contacts.assert_not_called()
        self.cipher.decrypt_text.assert_called_once_with(
            self.account.token_encrypted, purpose="external-account.token",
            context=f"external-account:{self.account_id}:token",
        )
        state = self.restore.call_args.args[0]
        self.assertEqual((state.uid, state.token, state.raw_user), ("42", "test-session", {}))
        self.assertEqual(self.ingest.call_count, 1)
        owner, account, path, query, data = self.ingest.call_args.args
        self.assertEqual((owner, account), (str(self.owner), str(self.account_id)))
        self.assertEqual((path, query), ("/api/im/messages", {"peer": "51"}))
        self.assertEqual([row["id"] for row in data["items"]], ["message-1"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["history_state"], "synced")
        self.assertEqual(result["jd_requests"], 1)
        self.assertEqual(result["messages_created"], 1)
        self.assertTrue(self.save.call_args.kwargs["succeeded"])
        self.assertEqual(self.save.call_args.kwargs["watermark_at"], self.now)
        self.jd.close.assert_called_once()
        self.runtime.app.client.close.assert_called_once()
        self.assertNotIn("test-session", str(self.save.call_args))
        self.assertNotIn("synthetic private text", str(result))

    def test_separate_chat_session_is_restored_only_from_the_bound_envelope(self):
        self.account.jd_chat_token_encrypted = {"sealed": "chat"}
        self.cipher.decrypt_text.side_effect = ["general-test", "chat-test"]
        result = self.sync()
        self.assertTrue(result["ok"])
        self.cipher.decrypt_text.assert_called_with(
            self.account.jd_chat_token_encrypted, purpose="external-account.jd-chat",
            context=f"external-account:{self.account_id}:jd-chat:42",
        )
        state = self.restore.call_args.args[0]
        self.assertEqual((state.token, state.jd_chat_token, state.raw_user), ("general-test", "chat-test", {}))
        self.assertNotIn("chat-test", str(self.save.call_args))
        self.assertNotIn("chat-test", repr(state))

    def test_damaged_chat_envelope_cannot_fall_back_to_general_or_profile(self):
        self.account.jd_chat_token_encrypted = {"sealed": "invalid"}
        self.cipher.decrypt_text.side_effect = ["general-test", ValueError("private detail")]
        result = self.sync()
        self.assertEqual(result["history_reason"], "jd_credential_unavailable")
        self.assertNotIn("private detail", str(result))
        self.restore.assert_not_called()
        self.jd.history.assert_not_called()

    def test_fresh_60020_on_contacts_switches_in_the_same_job_even_without_profile(self):
        self.user.profile = {}
        self.redis.get.return_value = None
        self.tim.recent_contacts.return_value = SimpleNamespace(ok=False, error_code=60020)
        res = self.sync()
        self.redis.set.assert_called_once_with("test:tim-rest:suspended", b"60020", ex=3600)
        self.tim.roaming_messages.assert_not_called()
        self.tim.close.assert_called_once()
        self.assertTrue(res["contact_fallback"])
        self.assertEqual((res["history_synced_peers"], res["jd_requests"]), (1, 1))

    def test_mid_page_suspension_does_not_repeat_a_completed_tim_peer(self):
        self.peers("51", "52", "53")
        self.redis.get.return_value = None
        with patch.object(jobs, "_tim_recent_conversations", return_value=[]), patch.object(
            jobs, "_tim_roaming_history",
            side_effect=[([], 2), jobs._TimServiceSuspendedError()],
        ):
            res = self.sync()
        self.assertEqual(self.requested(), ["52", "53"])
        self.assertEqual(res["history_synced_peers"], 3)
        self.assertEqual(res["roaming_requests"], 4)
        self.assertEqual(res["jd_requests"], 2)
        self.assertEqual(res["history_state"], "synced")

    def test_healthy_tim_never_opens_the_jd_session(self):
        self.redis.get.return_value = None
        with patch.object(jobs, "_tim_recent_conversations", return_value=[]), patch.object(
            jobs, "_tim_roaming_history", return_value=([], 2),
        ):
            res = self.sync()
        self.assertEqual(res["history_state"], "synced")
        self.assertFalse(res["tim_suspended"])
        self.restore.assert_not_called()
        self.cipher.decrypt_text.assert_not_called()
        self.tim.close.assert_called_once()

    def requested(self):
        return [call.kwargs["peer_id"] for call in self.jd.history.call_args_list]

    def test_fallback_rotates_without_getting_stuck_on_initial_three(self):
        self.peers("51", "52", "53", "54", "55", "56", "57")
        res = self.sync()
        self.assertEqual(self.requested(), ["51", "52", "53"])
        self.assertEqual(res["next_peer_offset"], 3)
        self.restore.assert_called_once()
        self.jd.history.reset_mock()
        self.cursor.return_value = SimpleNamespace(
            cursor='{"next_peer_offset": 3}', watermark_at=None,
        )
        self.sync()
        self.assertEqual(self.requested(), ["54", "55", "56"])

    def test_only_explicitly_allowed_nonblocked_peers_spend_the_request_budget(self):
        self.peers("42", "bad", "051", "51", "52", "53", "54", "55", "56", "57")
        self.blocks.return_value = {"blacklist": ["51"], "blacklisted_by": ["52"]}
        self.allowed.side_effect = lambda identity, peer: peer != "53"
        self.sync()
        self.assertEqual(self.requested(), ["54", "55", "56"])
        identity = self.blocks.call_args.args[0]
        self.assertEqual((identity.user_id, identity.external_account_id), (self.owner, self.account_id))
        self.assertFalse(identity.match_pool_online_list_enabled)

    def test_no_conversation_or_authorization_does_not_open_runtime_or_report_sync(self):
        for peers in ((), ("51",)):
            self.peers(*peers)
            self.allowed.return_value = False
            res = self.sync()
            self.assertEqual(res["history_state"], "idle")
            self.assertFalse(self.save.call_args.kwargs["succeeded"])
            self.cipher.decrypt_text.assert_not_called()
            self.restore.assert_not_called()

    def test_absent_block_snapshot_fails_closed_without_attempting_jd(self):
        self.blocks.return_value = None
        res = self.sync()
        self.assertFalse(res["ok"])
        self.assertEqual(res["history_reason"], "jd_policy_not_ready")
        self.assertFalse(self.save.call_args.kwargs["succeeded"])
        self.cipher.decrypt_text.assert_not_called()
        self.jd.history.assert_not_called()

    def test_missing_expired_or_changed_binding_never_uses_profile_credentials(self):
        for key, value, reason in (
            ("token_encrypted", None, "jd_session_missing"),
            ("token_expires_at", self.now, "jd_session_expired"),
            ("upstream_uid", "99", "jd_binding_unavailable"),
            ("sync_enabled", False, "jd_binding_unavailable"),
        ):
            with self.subTest(key=key):
                changed = SimpleNamespace(**{**vars(self.account), key: value})
                self.binding.side_effect = [(self.user, self.account), (self.user, changed)]
                res = self.sync()
                self.assertEqual(res["history_reason"], reason)
                self.assertFalse(res["ok"])
                self.restore.assert_not_called()
                self.cipher.decrypt_text.assert_not_called()
                self.assertFalse(self.save.call_args.kwargs["succeeded"])

    def test_unavailable_session_material_is_not_replaced_by_profile_credentials(self):
        self.cipher.decrypt_text.side_effect = RuntimeError("sensitive detail")
        result = self.sync()
        self.assertEqual(result["history_reason"], "jd_credential_unavailable")
        self.assertNotIn("sensitive detail", str(self.save.call_args))
        self.restore.assert_not_called()
        self.ingest.assert_not_called()

    def test_failed_restore_is_visible_but_never_copies_exception_or_token(self):
        self.restore.side_effect = TypeError("sensitive detail test-session")
        with self.assertLogs("rq.worker", level="WARNING") as captured:
            res = self.sync()
        self.assertEqual(res["history_reason"], "jd_restore_failed")
        self.assertEqual(res["history_state"], "failed")
        self.assertTrue(res["degraded"])
        self.assertFalse(self.save.call_args.kwargs["succeeded"])
        self.assertEqual(self.save.call_args.kwargs["summary"]["peer_watermarks"], {})
        self.assertIn("jd_restore_failed", str(captured.output))
        for data in (captured.output, self.save.call_args, res):
            self.assertNotIn("sensitive detail", str(data))
            self.assertNotIn("test-session", str(data))
        self.assertNotIn(str(self.owner), str(captured.output))
        self.jd.history.assert_not_called()

    def test_account_failure_stops_after_one_attempt_and_keeps_old_watermark(self):
        self.peers("51", "52", "53")
        old = self.now - timedelta(days=1)
        self.cursor.return_value = SimpleNamespace(
            cursor='{"next_peer_offset": 1, "peer_watermarks": {"52": 1234}}',
            watermark_at=old,
        )
        for code, reason in ((401, "jd_access_denied"), (403, "jd_access_denied"),
                             (429, "jd_rate_limited"), (500, "jd_unavailable"),
                             (-1, "jd_unavailable")):
            with self.subTest(code=code):
                self.jd.history.reset_mock()
                self.jd.history.return_value = JdChatResult(False, code, error_info="not for logs")
                res = self.sync()
                self.assertEqual(self.requested(), ["52"])
                self.assertEqual(res["history_reason"], reason)
                self.assertFalse(res["ok"])
                self.assertEqual(res["next_peer_offset"], 1)
                self.assertEqual(res["jd_requests"], 1)
                saved = self.save.call_args.kwargs
                self.assertFalse(saved["succeeded"])
                self.assertEqual(saved["watermark_at"], old)
                self.assertEqual(saved["summary"]["peer_watermarks"], {"52": 1234})
                self.assertNotIn("not for logs", str(saved))

    def test_http_200_access_error_is_not_a_valid_empty_page(self):
        self.jd.history.return_value = JdChatResult(False, 200, {"code": "401", "data": []})
        result = self.sync()
        self.assertEqual(result["history_reason"], "jd_access_denied")
        self.assertFalse(result["ok"])
        self.ingest.assert_not_called()

    def test_partial_result_only_advances_committed_peers_and_can_resume(self):
        self.peers("51", "52", "53")
        self.jd.history.side_effect = [
            JdChatResult(True, 200, {"data": {"items": [self.row()]}}),
            RuntimeError("connection failure with sensitive payload"),
        ]
        res = self.sync()
        self.assertEqual(self.requested(), ["51", "52"])
        self.assertEqual(res["history_state"], "partial")
        self.assertEqual(res["next_peer_offset"], 1)
        saved = self.save.call_args.kwargs
        self.assertEqual(saved["summary"]["peer_watermarks"], {"51": int(self.now.timestamp())})
        self.assertFalse(saved["succeeded"])
        self.assertNotIn("sensitive payload", str(saved))
        self.jd.close.assert_called_once()

    def test_system_only_page_never_counts_as_a_private_history_or_moves_its_watermark(self):
        old = self.now - timedelta(hours=1)
        self.cursor.return_value = SimpleNamespace(
            cursor='{"peer_watermarks":{"51":234}}', watermark_at=old,
        )
        with self.assertLogs("rq.worker", level="INFO") as logs:
            result = self.sync_for_data([
                self.row(type="SYSTEM", fromUserId=0, content="private-notice"),
                self.row(type="OFFENSE_REVIEW", fromUserId=-1, messageId="second-id"),
            ])
        self.assertEqual((result["history_state"], result["history_reason"]), ("idle", "jd_system_only"))
        self.assertEqual((result["jd_system_pages"], result["history_synced_peers"]), (1, 0))
        self.assertEqual((result["peer_errors"], result["jd_requests"]), (0, 1))
        saved = self.save.call_args.kwargs
        self.assertFalse(saved["succeeded"])
        self.assertEqual(saved["summary"]["peer_watermarks"], {"51": 234})
        self.assertEqual(saved["watermark_at"], old)
        self.assertNotIn("jd_denied", saved["summary"])
        self.assertNotIn("private-notice", str((logs.output, result, saved)))
        self.assertNotIn("second-id", str((logs.output, result, saved)))
        self.ingest.assert_not_called()

    def test_notices_do_not_block_an_authorized_peer_or_bypass_the_three_read_limit(self):
        self.peers("51", "52", "53", "54", "55")
        self.blocks.return_value = {"blacklist": ["52"], "blacklisted_by": []}
        self.jd.history.side_effect = [
            JdChatResult(True, 200, [self.row(type="SYSTEM", fromUserId="0")]),
            JdChatResult(True, 200, [self.row(fromUserId="53")]),
            JdChatResult(True, 200, [self.row(type="SYSTEM", fromUserId=0)]),
        ]
        result = self.sync()
        self.assertEqual(self.requested(), ["51", "53", "54"])
        self.assertEqual(result["next_peer_offset"], 4)
        self.assertEqual((result["jd_system_pages"], result["history_synced_peers"]), (2, 1))
        self.assertEqual(result["messages_created"], 1)
        self.ingest.assert_called_once()
        self.assertEqual(set(self.save.call_args.kwargs["summary"]["peer_watermarks"]), {"53"})

    def test_malformed_or_unaddressed_rows_cannot_be_treated_as_system_only(self):
        self.peers("51", "52")
        system = self.row(type="SYSTEM", fromUserId=0)
        for data in (
            [system, {}], [system, "bad"], [system, self.row(fromUserId="0")],
            [dict(system, type="TEXT")], [dict(system, toUserId="10")],
            [dict(system, fromUserId=None)], [dict(system, fromUserId=False)],
            [dict(system, toUserId=0)], [dict(system, messageId="")],
            [dict(system, timestamp=0)], [dict(system, senderId="51")],
            [dict(system, timestamp=int(self.now.timestamp()) + 300)],
            [dict(system, fromUserId="000")], [dict(system, partnerId="99")],
            {"data": [system], "items": []},
        ):
            with self.subTest(container=type(data).__name__):
                self.jd.history.reset_mock()
                result = self.sync_for_data(data)
                self.assertFalse(result["ok"])
                self.assertEqual(result["history_reason"], "jd_invalid_response")
                self.assertEqual(self.requested(), ["51"])
                self.assertEqual(result["next_peer_offset"], 0)
                self.assertNotIn("jd_system_pages", result)
        self.ingest.assert_not_called()

    def test_timestamp_metadata_is_not_a_message_or_a_substitute_for_message_time(self):
        row = self.row()
        page = {"code": 200, "timestamp": row["timestamp"], "data": [row]}
        result = self.sync_for_data(page)
        self.assertEqual((result["history_state"], result["messages_created"]), ("synced", 1))
        self.assertEqual(self.sync_for_data(dict(page, data=[]))["history_synced_peers"], 1)
        nested = dict(page, data={"list": [row], "total": 1})
        self.assertEqual(self.sync_for_data(nested)["messages_created"], 1)
        for invalid in (
            dict(page, items=[]), dict(page, messageId="wrong"), dict(page, data=[], partnerId="51"),
            dict(page, data=[], success=False), dict(page, data=[], code=403),
            dict(page, data={"code": 403, "list": []}),
            dict(page, data={"code": 403, "list": [row]}),
            dict(page, data={"list": [row], "records": []}),
            dict(page, data=[self.row(timestamp=None)]),
        ):
            with self.subTest(keys=tuple(invalid)):
                self.assertFalse(self.sync_for_data(invalid)["ok"])

    def test_invalid_page_diagnostics_are_content_free_and_do_not_move_the_cursor(self):
        for data, detail in (
            ({"raw": "<html>private-value</html>"}, "non_json"),
            ({"raw": ""}, "empty_body"),
            ({"data": [], "items": [self.row()]}, "ambiguous_collections"),
            ([self.row(toUserId="", partnerId="private-value")], "missing_participants"),
            ([self.row(fromUserId=0)], "zero_sender_to_owner"),
            ([self.row(fromUserId=0, toUserId=0)], "zero_pair"),
            ([self.row(fromUserId=42, toUserId=0)], "zero_receiver_from_owner"),
            ([self.row(fromUserId="private-value")], "non_numeric_sender"),
            ([self.row(fromUserId="051")], "padded_sender"),
            ([self.row(messageId="")], "missing_message_id"),
            ([self.row(timestamp="private-value")], "invalid_timestamp"),
            ([self.row(timestamp=None)], "missing_timestamp"),
            ({"timestamp": 123, "data": {"code": 500, "list": []}}, "ambiguous_timestamp_envelope"),
            ([{"unknown": "private-value"}], "unrecognized_rows"),
            ("private-value", "string_envelope"),
            ([self.row(timestamp=int(self.now.timestamp()) + 3600)], "future_timestamp"),
        ):
            with self.subTest(detail=detail), self.assertLogs("rq.worker", level="WARNING") as logs:
                result = self.sync_for_data(data)
                self.assertEqual(result["history_reason"], "jd_invalid_response")
                self.assertEqual(result["jd_validation"], detail)
                self.assertEqual(result["history_synced_peers"], 0)
                self.assertIn(detail, str(logs.output))
                self.assertNotIn("private-value", str(logs.output))
                self.assertNotIn("synthetic private text", str(logs.output))
        self.ingest.assert_not_called()

    def test_invalid_pages_are_not_empty_successes_or_diagnosed_as_other_pairs(self):
        self.peers("51", "52", "53")
        for data in (
            {"raw": "<html>provider error</html>"}, {"items": [{}]},
            [self.row(messageId="")], [self.row(fromUserId="", partnerId="51")],
            [self.row(fromUserId="bad")], [self.row(timestamp="bad")],
            [self.row(fromUserId="61"), self.row(messageId="")],
            self.row(messageId="", content=[]), {"id": "row", "from": "52", "content": []},
            {"data": [], "items": [self.row(fromUserId="61")]},
        ):
            with self.subTest(data=data):
                self.jd.history.reset_mock()
                res = self.sync_for_data(data)
                self.assertEqual(res["history_reason"], "jd_invalid_response")
                self.assertFalse(res["ok"])
                self.assertEqual(self.requested(), ["51"])
                self.assertEqual(res["next_peer_offset"], 0)
                saved = self.save.call_args.kwargs
                self.assertIsNone(saved["watermark_at"])
                self.assertEqual(saved["summary"]["peer_watermarks"], {})
                self.assertEqual(saved["summary"]["jd_denied"]["cause"], "jd_invalid_response")
        self.ingest.assert_not_called()

    def test_mixed_participants_report_fixed_categories_without_payload_or_identifiers(self):
        mixed = [
            self.row(fromUserId=0, type="SYSTEM", content="private-notice"),
            self.row(fromUserId="not-a-real-id", messageId="secret-id"),
            self.row(fromUserId=742910, messageId="another"),
            self.row(fromUserId=741111, toUserId=742222, messageId="foreign"),
        ]
        with self.assertLogs("rq.worker", level="WARNING") as logs:
            result = self.sync_for_data(mixed)
        self.assertEqual(result["jd_validation"], "mixed_participants")
        event = json.loads(logs.records[-1].getMessage())
        self.assertEqual(event["jd_participant_classes"], [
            "different_peer", "foreign_pair", "native_notice", "non_numeric_sender",
        ])
        self.assertNotIn("jd_participant_classes", self.save.call_args.kwargs["summary"])
        for secret in ("742910", "741111", "742222", "secret-id", "private-notice", "not-a-real-id"):
            self.assertNotIn(secret, str(logs.output))
        self.ingest.assert_not_called()

    def test_web_history_distinguishes_empty_pages_from_completely_filtered_pages(self):
        for data in ([], {"list": []}, {"code": 200, "data": []}, [self.row()]):
            with self.subTest(data=data):
                result = bff._jd_message_envelope(JdChatResult(True, 200, data), "42", "51")
                self.assertTrue(result.get("history_verified", True))
        for data in ({"raw": "<html>private</html>"}, [self.row(fromUserId=52)],
                     {"success": False, "data": []}, {"code": 401, "data": []},
                     {"list": [], "items": []}, {"data": {"ok": False, "list": []}},
                     [self.row(messageId="")], [self.row(fromUserId=0), self.row(fromUserId=53)]):
            with self.subTest(data=data):
                result = bff._jd_message_envelope(JdChatResult(True, 200, data), "42", "51")
                self.assertEqual(result["items"], [])
                self.assertIs(result.get("history_verified"), False)

    def test_mixed_notice_diagnostics_never_admit_other_positive_senders(self):
        self.peers("51", "52")
        for sender, kind, label in (
            (1, "TEXT", "service_sender"), (42, "TEXT", "self_pair"),
            (741111, "SYSTEM", "positive_sender_notice"),
            (741111, "OFFENSE_REVIEW", "positive_sender_notice"),
            (741111, "TEXT", "different_peer"),
        ):
            self.jd.history.reset_mock()
            with self.subTest(label=label), self.assertLogs("rq.worker", level="WARNING") as logs:
                result = self.sync_for_data([
                    self.row(type="SYSTEM", fromUserId=0),
                    self.row(type=kind, fromUserId=sender, messageId="private-id"),
                ])
            event = json.loads(logs.records[-1].getMessage())
            self.assertCountEqual(event["jd_participant_classes"], ["native_notice", label])
            expected = "jd_notice_quarantined" if label == "positive_sender_notice" else "jd_invalid_response"
            self.assertEqual(result["history_reason"], expected)
            self.assertEqual(self.requested(), ["51"])
            self.assertEqual(result["next_peer_offset"], 0)
            self.assertNotIn("741111", str(logs.output))
            self.assertNotIn("private-id", str(logs.output))
        self.ingest.assert_not_called()

    def mixed_notices(self):
        return [
            self.row(type="SYSTEM", fromUserId=0),
            self.row(type="OFFENSE_REVIEW", fromUserId=741111, messageId="private-id"),
        ]

    def use_checkpoint(self):
        saved = self.save.call_args.kwargs
        self.cursor.return_value = SimpleNamespace(
            cursor=json.dumps(saved["summary"]), watermark_at=saved["watermark_at"],
            last_attempted_at=self.now,
        )
        self.jd.history.reset_mock()
        return saved["summary"]

    def test_mixed_notice_quarantine_skips_only_that_peer_after_reordering_and_expires(self):
        self.peers("51", "52", "53", "54", "55")
        old = self.now - timedelta(days=1)
        self.cursor.return_value = SimpleNamespace(cursor='{"peer_watermarks":{"51":12}}', watermark_at=old)
        with self.assertLogs("rq.worker", level="WARNING") as logs:
            first = self.sync_for_data(self.mixed_notices())
        self.assertEqual(self.requested(), ["51"])
        self.assertFalse(first["ok"])
        self.assertEqual((first["history_reason"], first["next_peer_offset"]), ("jd_notice_quarantined", 0))
        self.assertEqual(first["history_synced_peers"], 0)
        self.assertEqual(self.save.call_args.kwargs["watermark_at"], old)
        self.ingest.assert_not_called()
        snapshot = self.use_checkpoint()
        self.assertNotIn("jd_denied", snapshot)
        self.assertEqual(snapshot["peer_watermarks"], {"51": 12})
        hold = snapshot["jd_notice_holds"]
        self.assertEqual(len(hold), 1)
        self.assertNotIn("51", hold)
        self.assertNotIn("jd_notice_holds", str((first, logs.output)))
        for secret in ("private-id", "741111", "synthetic private text", "test-session"):
            self.assertNotIn(secret, str((first, logs.output, snapshot)))

        self.peers("52", "51", "53", "54", "55")
        self.jd.history.side_effect = lambda **kw: JdChatResult(True, 200, [
            self.row(fromUserId=kw["peer_id"], messageId="fixture-" + kw["peer_id"]),
        ])
        with patch.object(jobs, "utcnow", return_value=self.now + timedelta(minutes=5)):
            second = self.sync()
        self.assertEqual(self.requested(), ["52", "53", "54"])
        self.assertEqual((second["jd_notice_skipped"], second["messages_created"]), (1, 3))
        self.assertEqual(second["next_peer_offset"], 4)
        snapshot = self.use_checkpoint()
        self.assertEqual(snapshot["peer_watermarks"]["51"], 12)
        self.assertEqual(snapshot["jd_notice_holds"], hold)
        self.peers("51")
        self.restore.reset_mock()
        with patch.object(jobs, "utcnow", return_value=self.now + timedelta(seconds=3599)):
            skipped = self.sync()
        self.assertEqual((skipped["history_state"], skipped["history_reason"]), ("idle", "jd_notice_cooldown"))
        self.assertFalse(self.save.call_args.kwargs["succeeded"])
        self.jd.history.assert_not_called()
        self.restore.assert_not_called()
        self.assertEqual(self.use_checkpoint()["jd_notice_holds"], hold)
        with patch.object(jobs, "utcnow", return_value=self.now + timedelta(hours=1)):
            resumed = self.sync()
        self.assertEqual(self.requested(), ["51"])
        self.assertEqual(resumed["history_state"], "synced")
        self.assertNotIn("jd_notice_holds", self.save.call_args.kwargs["summary"])

    def test_mixed_notice_quarantine_never_replaces_account_holds_or_missing_policy(self):
        self.peers("51", "52")
        self.sync_for_data(self.mixed_notices())
        hold = self.use_checkpoint()["jd_notice_holds"]
        self.blocks.return_value = None
        self.assertEqual(self.sync()["history_reason"], "jd_policy_not_ready")
        self.jd.history.assert_not_called()
        self.assertEqual(self.use_checkpoint()["jd_notice_holds"], hold)
        self.blocks.return_value = {"blacklist": [], "blacklisted_by": []}
        refused = self.sync_for_data([self.row(fromUserId=741111)])
        self.assertEqual((self.requested(), refused["history_reason"]), (["52"], "jd_pair_mismatch"))
        self.assertEqual(self.use_checkpoint()["jd_denied"]["cause"], "jd_pair_mismatch")
        self.peers("53", "51")
        self.assertEqual(self.sync()["history_reason"], "jd_pair_cooldown")
        self.jd.history.assert_not_called()
        self.use_checkpoint()
        self.account.last_authenticated_at = self.now + timedelta(minutes=1)
        with patch.object(jobs, "utcnow", return_value=self.now + timedelta(minutes=2)):
            self.sync_for_data([])
        # The rejected second position was pinned. Login clears the holds,
        # not the list rotation, so that position is now the first read.
        self.assertEqual(self.requested(), ["51", "53"])

    def test_mixed_notice_quarantine_falls_back_to_account_hold_at_capacity(self):
        holds = {f"{i:064x}": self.now.timestamp() for i in range(jobs.MAX_METADATA_ITEMS)}
        self.cursor.return_value = SimpleNamespace(
            cursor=json.dumps({"jd_notice_holds": holds}), watermark_at=None,
        )
        self.assertEqual(self.sync_for_data(self.mixed_notices())["history_reason"], "jd_invalid_response")
        saved = self.save.call_args.kwargs["summary"]
        self.assertEqual(saved["jd_notice_holds"], holds)
        self.assertEqual(saved["jd_denied"]["cause"], "jd_invalid_response")
        self.ingest.assert_not_called()

    def test_mixed_notice_quarantine_keeps_earlier_results_and_discards_bad_hold_metadata(self):
        self.peers("51", "52", "53")
        holds = {
            "obsolete": self.now.timestamp(), "0" * 64: self.now.timestamp() + 61,
            "a" * 64: self.now.timestamp() - 3600, "b" * 64: "not-a-time",
        }
        self.cursor.return_value = SimpleNamespace(
            cursor=json.dumps({"jd_notice_holds": holds}), watermark_at=None,
        )
        self.jd.history.side_effect = [
            JdChatResult(True, 200, [self.row()]), JdChatResult(True, 200, self.mixed_notices()),
        ]
        result = self.sync()
        self.assertEqual((result["history_state"], result["history_reason"]), ("partial", "jd_notice_quarantined"))
        self.assertEqual(self.requested(), ["51", "52"])
        self.assertEqual(result["next_peer_offset"], 1)
        self.assertEqual(self.ingest.call_count, 1)
        saved = self.save.call_args.kwargs["summary"]
        self.assertEqual(set(saved["peer_watermarks"]), {"51"})
        self.assertEqual(len(saved["jd_notice_holds"]), 1)
        self.assertTrue(set(holds).isdisjoint(saved["jd_notice_holds"]))

    def test_mixed_notice_quarantine_requires_every_original_row_to_be_an_addressed_notice(self):
        self.peers("51", "52")
        native, other = self.mixed_notices()
        for raw in (
            [native, other, {}], [native, other, None], [native, other, self.row(fromUserId=65)],
            [native, dict(other, fromUserId=1)], [native, dict(other, fromUserId=42)],
            [native, dict(other, toUserId=65)], [native, dict(other, senderId="51")],
            [native, dict(other, partnerId="51")], [native, dict(other, timestamp=0)],
            [native, dict(other, timestamp=int(self.now.timestamp()) + 3600)],
            [native, dict(other, messageId=native["messageId"])], [native, dict(other, fromUserId="09")],
            {"data": [native, other]}, [native, dict(other, type="TEXT")],
        ):
            with self.subTest(raw_type=type(raw).__name__):
                self.jd.history.reset_mock()
                result = self.sync_for_data(raw)
                self.assertEqual(result["history_reason"], "jd_invalid_response")
                self.assertEqual(self.requested(), ["51"])
                saved = self.save.call_args.kwargs["summary"]
                self.assertNotIn("jd_notice_holds", saved)
                self.assertEqual(saved["jd_denied"]["cause"], "jd_invalid_response")
        self.ingest.assert_not_called()

    def test_invalid_page_stops_then_yields_one_turn_after_the_full_hold(self):
        self.peers("51", "52", "53", "54", "55", "56")
        self.cursor.return_value = SimpleNamespace(
            cursor=json.dumps({"next_peer_offset": 1, "peer_watermarks": {"52": 1234}}),
            watermark_at=self.now - timedelta(days=1),
        )
        bad = [self.row(fromUserId=0, type="SYSTEM"),
               self.row(fromUserId="invalid", messageId="second")]
        rejected = self.sync_for_data(bad)
        self.assertEqual(rejected["jd_validation"], "mixed_participants")
        self.assertEqual((self.requested(), rejected["next_peer_offset"]), (["52"], 1))
        self.ingest.assert_not_called()
        self.jd.history.reset_mock()
        self.jd.history.return_value = JdChatResult(True, 200, [])

        def tick(seconds):
            self.cursor.return_value.cursor = json.dumps(self.save.call_args.kwargs["summary"])
            with patch.object(jobs, "utcnow", return_value=self.now + timedelta(seconds=seconds)):
                return self.sync()

        held = tick(3599)
        self.assertEqual((held["history_reason"], held["next_peer_offset"]),
                         ("jd_invalid_cooldown", 1))
        self.jd.history.assert_not_called()
        self.assertNotIn("jd_rotation_resumed", held)
        self.blocks.return_value = {"blacklist": ["53"], "blacklisted_by": []}
        ready = tick(3600)
        self.assertEqual(self.requested(), ["54", "55", "56"])
        self.assertEqual((ready["history_state"], ready["next_peer_offset"]), ("synced", 0))
        self.assertTrue(ready["jd_rotation_resumed"])
        saved = self.save.call_args.kwargs["summary"]
        self.assertNotIn("jd_denied", saved)
        self.assertEqual(saved["peer_watermarks"]["52"], 1234)
        self.assertNotIn("53", saved["peer_watermarks"])
        self.jd.history.reset_mock()
        retried = tick(3900)
        self.assertEqual(self.requested(), ["51", "52", "54"])
        self.assertNotIn("jd_rotation_resumed", retried)
        self.assertGreater(self.save.call_args.kwargs["summary"]["peer_watermarks"]["52"], 1234)

    def test_resuming_a_short_rotation_does_not_wrap_immediately_back_to_the_bad_page(self):
        self.peers("51", "52")
        denied = {"at": (self.now - timedelta(hours=1)).isoformat(), "independent": False,
                  "cause": "jd_invalid_response"}
        self.cursor.return_value = SimpleNamespace(
            cursor=json.dumps({"next_peer_offset": 1, "jd_denied": denied}), watermark_at=None,
        )
        ready = self.sync()
        self.assertEqual((self.requested(), ready["next_peer_offset"]), (["51"], 1))
        self.assertEqual(set(self.save.call_args.kwargs["summary"]["peer_watermarks"]), {"51"})

    def test_invalid_rotation_is_not_carried_to_another_session_or_access_denial(self):
        self.peers("51", "52")
        denied = {"at": (self.now - timedelta(hours=1)).isoformat(), "independent": False,
                  "cause": "jd_invalid_response"}
        for marker, authenticated_at in (
            (denied, self.now), (denied | {"independent": True}, None),
            (denied | {"cause": "jd_access_denied"}, None),
            (denied | {"cause": "jd_pair_mismatch"}, None),
            (denied | {"at": "invalid"}, None),
        ):
            self.jd.history.reset_mock()
            self.account.last_authenticated_at = authenticated_at
            self.cursor.return_value = SimpleNamespace(
                cursor=json.dumps({"jd_denied": marker}), watermark_at=None,
            )
            self.assertNotIn("jd_rotation_resumed", self.sync())
            self.assertEqual(self.requested(), ["51", "52"])

    def test_expired_invalid_hold_with_one_peer_or_missing_policy(self):
        denied = {"at": (self.now - timedelta(hours=1)).isoformat(), "independent": False,
                  "cause": "jd_invalid_response"}
        self.cursor.return_value = SimpleNamespace(
            cursor=json.dumps({"jd_denied": denied}), watermark_at=None,
        )
        self.assertNotIn("jd_rotation_resumed", self.sync())
        self.assertEqual(self.requested(), ["51"])
        self.jd.history.reset_mock()
        self.peers("51", "52")
        self.blocks.return_value = None
        blocked = self.sync()
        self.assertEqual((blocked["history_reason"], blocked["next_peer_offset"]),
                         ("jd_policy_not_ready", 0))
        self.assertNotIn("jd_rotation_resumed", blocked)
        self.jd.history.assert_not_called()

    def test_wrong_pair_rejects_even_partner_hint_stops_and_holds_without_leaks(self):
        self.peers("51", "52", "53")
        old = self.now - timedelta(days=1)
        self.cursor.return_value = SimpleNamespace(
            cursor='{"next_peer_offset": 1, "peer_watermarks": {"52": 1234}}',
            watermark_at=old,
        )
        page = {"data": {"items": [
            self.row(fromUserId="761930", toUserId="876540", partnerId="52"),
            {"message_id": "other-message", "sender_id": 42, "receiver_id": 53},
        ]}}
        # Web history also discards explicit mismatches, before merging IDs.
        self.assertEqual(bff._jd_message_envelope(JdChatResult(True, 200, page), "42", "52")["items"], [])
        with self.assertLogs("rq.worker", level="WARNING") as logs:
            res = self.sync_for_data(page)
        self.assertEqual(self.requested(), ["52"])
        self.assertEqual((res["history_state"], res["history_reason"]), ("blocked", "jd_pair_mismatch"))
        self.assertEqual((res["jd_requests"], res["peer_errors"], res["history_synced_peers"]), (1, 1, 0))
        self.assertEqual(res["next_peer_offset"], 1)
        self.assertNotIn("jd_denied", res)
        self.ingest.assert_not_called()
        saved = self.save.call_args.kwargs
        self.assertFalse(saved["succeeded"])
        self.assertEqual(saved["watermark_at"], old)
        self.assertEqual(saved["summary"]["peer_watermarks"], {"52": 1234})
        marker = saved["summary"]["jd_denied"]
        self.assertEqual(marker["cause"], "jd_pair_mismatch")
        for value in ("761930", "876540", "other-message", "synthetic private text", "test-session"):
            self.assertNotIn(value, str((res, saved["summary"], logs.output)))
        self.cipher.decrypt_text.reset_mock()
        self.jd.history.reset_mock()
        for minutes in (5, 59):
            self.cursor.return_value.cursor = json.dumps(self.save.call_args.kwargs["summary"])
            with patch.object(jobs, "utcnow", return_value=self.now + timedelta(minutes=minutes)):
                held = self.sync()
            self.assertEqual((held["history_state"], held["history_reason"]), ("blocked", "jd_pair_cooldown"))
            self.assertEqual((held["jd_requests"], held["next_peer_offset"]), (0, 1))
            self.assertEqual(self.save.call_args.kwargs["summary"]["jd_denied"], marker)
        self.cipher.decrypt_text.assert_not_called()
        self.jd.history.assert_not_called()
        self.jd.history.return_value = JdChatResult(True, 200, [])
        with patch.object(jobs, "utcnow", return_value=self.now + timedelta(hours=1)):
            self.assertEqual(self.sync()["history_state"], "synced")
        self.assertEqual(self.requested(), ["52", "53", "51"])
        self.assertNotIn("jd_denied", self.save.call_args.kwargs["summary"])

    def test_pair_rejection_keeps_only_previous_successful_peer_and_allows_new_login(self):
        self.peers("51", "52", "53")
        self.jd.history.side_effect = [
            JdChatResult(True, 200, [self.row()]),
            JdChatResult(True, 200, [self.row(fromUserId="52", toUserId="67")]),
        ]
        result = self.sync()
        self.assertEqual(self.requested(), ["51", "52"])
        self.assertEqual((result["history_state"], result["history_reason"]), ("partial", "jd_pair_mismatch"))
        self.assertEqual((result["next_peer_offset"], result["history_synced_peers"]), (1, 1))
        self.ingest.assert_called_once()
        saved = self.save.call_args.kwargs
        self.assertFalse(saved["succeeded"])
        self.assertEqual(saved["summary"]["peer_watermarks"], {"51": int(self.now.timestamp())})
        self.cursor.return_value = SimpleNamespace(
            cursor=json.dumps(saved["summary"]), watermark_at=saved["watermark_at"],
        )
        self.account.last_authenticated_at = self.now + timedelta(minutes=1)
        self.jd.history.side_effect = None
        with patch.object(jobs, "utcnow", return_value=self.now + timedelta(minutes=5)):
            self.assertEqual(self.sync()["history_state"], "synced")
        self.assertEqual(self.requested()[2], "52")

    def test_old_invalid_batch_uses_original_attempt_time_not_a_pair_diagnosis(self):
        previous = {
            "history_state": "failed", "history_reason": "jd_invalid_response",
            "jd_requests": 3, "peer_errors": 3, "history_synced_peers": 0,
        }
        then = self.now - timedelta(minutes=55)
        self.account.jd_chat_token_encrypted = {"sealed": "fixture"}
        self.cursor.return_value = SimpleNamespace(
            cursor=json.dumps(previous), last_attempted_at=then, watermark_at=None,
        )
        result = self.sync()
        self.assertEqual((result["history_reason"], result["jd_requests"]), ("jd_invalid_cooldown", 0))
        self.cipher.decrypt_text.assert_not_called()
        self.jd.history.assert_not_called()
        marker = self.save.call_args.kwargs["summary"]["jd_denied"]
        self.assertEqual(marker, {"at": then.isoformat(), "independent": True, "cause": "jd_invalid_response"})
        for changes in ({"jd_requests": 0}, {"peer_errors": 1}, {"history_synced_peers": 1},
                        {"history_state": "partial"}, {"jd_requests": []}):
            self.assertIsNone(jobs._jd_denial_hold(
                previous | changes, None, True, self.now, last_attempted_at=then,
            ))
        self.assertIsNone(jobs._jd_denial_hold(
            previous, self.now, True, self.now, last_attempted_at=then,
        ))
        self.assertIsNone(jobs._jd_denial_hold(
            {"jd_denied": marker | {"cause": ["unsafe"]}}, None, True, self.now,
        ))
        self.cursor.return_value.cursor = json.dumps(self.save.call_args.kwargs["summary"])
        self.redis.get.return_value = None
        with patch.object(jobs, "_tim_recent_conversations", return_value=[]), patch.object(
            jobs, "_tim_roaming_history", return_value=([], 1),
        ) as tim:
            self.assertEqual(self.sync()["history_state"], "synced")
        tim.assert_called_once()
        self.jd.history.assert_not_called()

    def sync_for_data(self, data):
        self.jd.history.return_value = JdChatResult(True, 200, data)
        return self.sync()

    def test_enforces_owner_retention_and_preserves_valid_empty_response(self):
        old = (self.now - timedelta(days=8)).isoformat()
        res = self.sync_for_data([self.row(messageId="old", timestamp=old), self.row()])
        self.assertEqual(res["messages_created"], 1)
        self.assertEqual(self.ingest.call_args.kwargs["expected_sync_uid"], "42")
        self.assertEqual([i["id"] for i in self.ingest.call_args.args[4]["items"]], ["message-1"])
        empty = self.sync_for_data({"data": {"list": []}})
        self.assertEqual(empty["history_state"], "synced")
        self.assertEqual(empty["messages_created"], 0)
        self.assertEqual(empty["history_synced_peers"], 1)

    def test_ingest_failure_never_moves_watermark_and_closes_runtime(self):
        self.jd.history.return_value = JdChatResult(True, 200, [self.row()])
        self.ingest.side_effect = RuntimeError("db-error")
        with self.assertRaisesRegex(RuntimeError, "JD history sync failed: RuntimeError") as raised:
            self.sync()
        self.assertNotIn("db-error", str(raised.exception))
        self.jd.close.assert_called_once()
        saved = self.save.call_args.kwargs
        self.assertIsNone(saved["watermark_at"])
        self.assertFalse(saved["succeeded"])
        self.assertNotIn("db-error", saved["error"])
        self.assertEqual(saved["summary"]["history_state"], "failed")
        self.assertEqual(saved["summary"]["peer_watermarks"], {})

    def test_mixed_pair_duplicate_cannot_smuggle_a_foreign_body_into_an_allowed_row(self):
        data = [
            self.row(fromUserId="66", toUserId="77", partnerId="51", content="foreign"),
            self.row(content=""),
        ]
        result = self.sync_for_data(data)
        self.assertTrue(result["ok"])
        self.assertNotIn("foreign", str(self.ingest.call_args.args))

    def test_permission_retracted_while_reading_is_not_archived(self):
        self.allowed.side_effect = [True, False]
        result = self.sync_for_data([self.row()])
        self.assertEqual(result["history_reason"], "jd_permission_changed")
        self.assertFalse(self.save.call_args.kwargs["succeeded"])
        self.ingest.assert_not_called()
        self.jd.close.assert_called_once()

    def test_no_jd_runtime_or_history_method_is_not_a_success(self):
        self.runtime.native.jd_chat = None
        result = self.sync()
        self.assertEqual(result["history_reason"], "jd_runtime_unavailable")
        self.assertFalse(result["ok"])
        self.assertEqual(result["jd_requests"], 0)
        self.runtime.app.client.close.assert_called_once()
        self.ingest.assert_not_called()

    def test_worker_does_not_synthesize_archive_rows_from_local_policy_candidates(self):
        self.blocks.return_value = None
        self.sync()
        self.ingest.assert_not_called()

    def test_sync_disabled_cannot_start_any_network_or_credential_work(self):
        self.account.sync_enabled = False
        self.assertTrue(self.sync()["ignored"])
        self.redis.get.assert_not_called()
        self.cipher.decrypt_text.assert_not_called()
        self.ingest.assert_not_called()
        self.save.assert_not_called()


class HistorySchedulingTests(unittest.TestCase):
    def test_old_success_does_not_override_blocked_interval_or_transient_backoff(self):
        now = datetime(2026, 12, 24, 1, tzinfo=UTC)
        old = now - timedelta(days=1)
        account = SimpleNamespace(last_sync_at=old)
        cursor = SimpleNamespace(
            last_succeeded_at=old, last_attempted_at=now, next_sync_at=now + timedelta(hours=1),
        )
        self.assertEqual(jobs._history_due_at(account, cursor, 3600), now + timedelta(hours=1))
        # Active sessions may shorten a previously inactive interval.
        self.assertEqual(jobs._history_due_at(account, cursor, 300), now + timedelta(minutes=5))
        cursor.next_sync_at = now + timedelta(minutes=5)
        self.assertEqual(jobs._history_due_at(account, cursor, 3600), cursor.next_sync_at)
        account.last_sync_at = None
        self.assertIsNone(jobs._history_due_at(account, None, 300))
