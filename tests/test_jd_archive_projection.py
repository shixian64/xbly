"""Read-only reconciliation of unambiguous historical TIM/JD projections."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from bbw_protocol.adapters.jd_chat import JdChatClient
from bbw_web import archive_api as archive
from bbw_web.providers import LegacyBanghuaProvider


class ArchiveMirrorTests(unittest.TestCase):
    def setUp(self):
        self.owner = uuid.uuid4()
        self.thread = uuid.uuid4()
        self.when = datetime(2026, 7, 1, 0, 30, tzinfo=UTC)
        self.tim = self.row(legacy=True)
        self.jd = self.row()
        persistence = Mock()
        persistence.require_identity.return_value = SimpleNamespace(
            user_id=self.owner, upstream_uid="88001",
        )
        self.request = SimpleNamespace(
            cookies={archive.legacy.COOKIE_NAME: "fixture"},
            app=SimpleNamespace(state=SimpleNamespace(persistence=persistence)),
        )

    def row(self, *, legacy=False, offset=0):
        seq = str((812345678 if legacy else 1234567) + offset)
        value = str(987654321 + offset) if legacy else ""
        mid = "tim-c2c:" + f"{17 + offset:064x}" if legacy else str(uuid.uuid4())
        key = f"{seq}_{value}_{int(self.when.timestamp())}" if legacy else mid
        return SimpleNamespace(
            id=uuid.uuid4(), owner_user_id=self.owner, conversation_id=self.thread,
            provider="tim", upstream_message_id=mid, message_type="text",
            sender_upstream_uid="88001", recipient_upstream_uid="88002",
            direction="outgoing", body="同一条历史消息", status="read" if legacy else "sent",
            occurred_at=self.when,
            created_at=self.when + timedelta(days=0 if legacy else 5, seconds=1 + offset),
            extra_data={
                "source": "history", "message_sequence": seq, "message_key": key,
                "message_random": value, "is_peer_read": legacy,
                "read_at": (self.when + timedelta(seconds=3)).isoformat() if legacy else "",
            },
        )

    def page(self, rows, *, limit=200):
        with patch.object(archive, "session_scope") as scope:
            db = scope.return_value.__enter__.return_value
            db.scalars.side_effect = [[self.thread], sorted(
                rows, key=archive._archive_message_cursor_key, reverse=True,
            )]
            result = archive.archived_messages(self.request, peer="88002", limit=limit)
            self.assertEqual(db.scalars.call_count, 2)
            db.add.assert_not_called()
            db.execute.assert_not_called()
            db.delete.assert_not_called()
        return result

    def test_lost_send_is_matched_only_on_the_authorized_outgoing_jd_row(self):
        provider = LegacyBanghuaProvider()
        self.request.app.state.persistence.runtime_provider = provider
        key = "local-text-archive-confirmation"
        mid = JdChatClient.message_id_for_client("88001", "88002", key)
        self.jd.upstream_message_id = mid
        self.jd.extra_data.update(message_provider="jd-chat", message_key=mid)
        original = copy.deepcopy(self.jd)

        def read(row, hint=key):
            self.request.headers = {"X-XBLY-Pending-Sends": hint}
            item, = self.page([row])["items"]
            return item["client_message_id"]

        with patch.object(provider, "create_runtime", side_effect=AssertionError("offline only")):
            self.assertEqual(read(self.jd), key)
            self.assertEqual(self.jd, original)
            for hint in ("", "local-text-other", "x" * 1600 + "," + key, "local-text-x," * 16 + key):
                self.assertEqual(read(self.jd, hint), "")
            for change in (
                {"sender_upstream_uid": "88003"}, {"recipient_upstream_uid": "88003"},
                {"direction": "incoming"}, {"provider": "web-local"}, {"status": "failed"},
                {"message_type": "flash"}, {"upstream_message_id": str(uuid.uuid4())},
            ):
                with self.subTest(change=list(change)):
                    other = copy.deepcopy(self.jd)
                    vars(other).update(change)
                    self.assertEqual(read(other), "")
            for fields in ({"message_provider": "tim"}, {"message_key": "other"}, {"source": "browser"},
                           {"canonical_message_id": "other"}, {"client_message_id": "existing"}):
                with self.subTest(fields=list(fields)):
                    other = copy.deepcopy(self.jd)
                    other.extra_data.update(fields)
                    self.assertEqual(read(other), fields.get("client_message_id", ""))
            # Browser archive retries generate a fallback key, not a send ID.
            alternate = copy.deepcopy(self.jd)
            alternate.extra_data["client_message_key"] = "web-message:abc123"
            self.assertEqual(read(alternate, ""), "web-message:abc123")
            self.assertEqual(read(alternate, "local-text-other"), "web-message:abc123")
            self.assertEqual(read(alternate), key)
            self.assertEqual(alternate.extra_data["client_message_key"], "web-message:abc123")
            alternate.extra_data["client_message_id"] = "web-message:abc123"
            self.assertEqual(read(alternate), "web-message:abc123")
            self.request.app.state.persistence.runtime_provider = SimpleNamespace()
            self.assertEqual(read(self.jd), "")

    def test_old_receipt_survives_but_the_new_id_and_order_stay_together(self):
        before = copy.deepcopy([self.tim, self.jd])
        response = self.page([self.tim, self.jd])
        self.assertEqual(response["count"], 1)
        item, = response["items"]
        self.assertEqual(item["id"], self.jd.upstream_message_id)
        self.assertEqual(item["message_key"], item["id"])
        self.assertEqual(item["sequence"], "1234567")
        self.assertEqual(item["message_random"], "")
        self.assertTrue(item["is_peer_read"])
        self.assertEqual(item["status"], "read")
        self.assertEqual(item["read_at"], self.tim.extra_data["read_at"])
        self.assertEqual(before, [self.tim, self.jd])
        self.assertFalse(any(key.startswith("_") for key in item))

    def test_newer_receipt_is_not_lost_and_incoming_is_not_acknowledged(self):
        self.tim.extra_data.update(is_peer_read=False, read_at="")
        self.tim.status = "sent"
        self.jd.extra_data.update(is_peer_read=True, read_at="2026-07-01T01:30:00Z")
        self.jd.status = "read"
        item, = self.page([self.tim, self.jd])["items"]
        self.assertEqual(item["read_at"], self.jd.extra_data["read_at"])
        self.assertTrue(item["is_peer_read"])
        for row in (self.jd, self.tim):
            row.sender_upstream_uid, row.recipient_upstream_uid = "88002", "88001"
            row.direction = "incoming"
            row.status = "received"
            row.extra_data.update(is_peer_read=None, read_at="")
        item, = self.page([self.jd, self.tim])["items"]
        self.assertIsNone(item["is_peer_read"])
        self.assertEqual(item["status"], "received")

    def test_no_guess_for_non_matching_or_recent_records(self):
        for change in (
            {"owner_user_id": uuid.uuid4()}, {"conversation_id": uuid.uuid4()},
            {"recipient_upstream_uid": "88003"}, {"sender_upstream_uid": "88004"},
            {"direction": "incoming"}, {"body": self.jd.body + " "},
            {"occurred_at": self.when + timedelta(microseconds=1)},
            {"created_at": self.tim.created_at + timedelta(seconds=1)},
            {"message_type": "image"}, {"provider": "web-local"},
            {"upstream_message_id": "not-a-provider-id"},
        ):
            with self.subTest(fields=list(change)):
                altered = copy.deepcopy(self.jd)
                vars(altered).update(change)
                self.assertEqual(self.page([self.tim, altered])["count"], 2)
        for change in (
            {"message_key": "unrelated"}, {"source": "browser"}, {"message_random": "99"},
            {"canonical_message_id": "local"}, {"client_message_id": "client"},
            {"quote": {"text": "other"}}, {"media_report": {"name": "file"}},
            {"flash_id": "flash"}, {"message_sequence": ""},
        ):
            with self.subTest(fields=list(change)):
                altered = copy.deepcopy(self.jd)
                altered.extra_data.update(change)
                self.assertEqual(self.page([self.tim, altered])["count"], 2)
        for key in ("", "812345678_987654321_1234567890", "812345678_444_1234567890"):
            self.tim.extra_data["message_key"] = key
            self.assertEqual(self.page([self.tim, self.jd])["count"], 2)

    def test_same_second_repeats_and_ambiguous_pairs_are_never_guessed(self):
        second_jd = self.row(offset=1)
        second_tim = self.row(legacy=True, offset=1)
        for rows in ([self.jd, second_jd], [self.tim, second_tim],
                     [self.tim, self.jd, second_jd], [self.tim, second_tim, self.jd]):
            self.assertEqual(self.page(rows)["count"], len(rows))

    def test_derived_browser_retry_key_and_empty_media_are_not_a_second_send(self):
        self.tim.extra_data.update(
            client_message_key="web-message:abcd4567xyz123",
            media_report={"url": "", "size": 0, "name": "", "duration": 0},
        )
        jd, = self.page([self.tim, self.jd])["items"]
        self.assertEqual(jd["client_message_id"], "")
        self.assertEqual(jd["media"], {})
        self.tim.extra_data["client_message_key"] = "different-send"
        self.assertEqual(self.page([self.tim, self.jd])["count"], 2)

    def test_recall_on_either_side_cannot_restore_a_copy_of_the_text(self):
        for recalled in (self.tim, self.jd):
            with self.subTest(legacy=recalled is self.tim):
                recalled.extra_data["revoked"] = True
                visible, = self.page([self.tim, self.jd])["items"]
                self.assertEqual(visible["status"], "revoked")
                self.assertTrue(visible["revoked"])
                self.assertEqual((visible["text"], visible["body"], visible["recalled_text"]), ("", "", ""))
                recalled.extra_data["revoked"] = False

    def test_page_index_preserves_matching_order_and_drops_stale_identities(self):
        def entry(mid, seq, key, **more):
            return {
                "from": "88001", "to": "88002", "flow": "out",
                "id": mid, "sequence": seq, "message_key": key, "text": "visible", **more,
            }

        first = entry("old", "42", "common")
        richer = entry("canonical", "43", "common", message_random="771")
        distinct = entry("old", "99", "next")
        opposite = {**first, "flow": "in"}
        peer = {**first, "to": "88003"}
        projected = archive._deduplicate_archived_message_items([
            first, richer, distinct, opposite, peer,
        ])
        self.assertEqual([i["id"] for i in projected], ["canonical", "old", "old", "old"])
        # The third input matches the first by sequence and the second by
        # key; match the first only. Neither the set order nor ID type wins.
        projected = archive._deduplicate_archived_message_items([
            entry("a", "11", "one"), entry("b", "12", "two"),
            entry(" 11 ", "13", "two", revoked=True),
        ])
        self.assertEqual([bool(i.get("revoked")) for i in projected], [True, False])

    def test_large_distinct_page_does_not_require_pairwise_comparisons(self):
        rows = [{"id": str(i), "sequence": str(2000 + i)} for i in range(600)]
        with patch.object(
            archive, "_archived_items_refer_to_same_message",
            wraps=archive._archived_items_refer_to_same_message,
        ) as compare:
            self.assertEqual(archive._deduplicate_archived_message_items(rows), rows)
            self.assertEqual(compare.call_count, 0)

    def test_paging_retains_oldest_raw_cursor_in_a_folded_pair(self):
        older = self.row(offset=3)
        older.occurred_at -= timedelta(minutes=1)
        response = self.page([self.tim, self.jd, older], limit=1)
        self.assertTrue(response["has_more"])
        self.assertEqual(response["items"][0]["id"], self.jd.upstream_message_id)
        self.assertEqual(
            archive._decode_archive_message_cursor(response["next_cursor"]),
            (self.tim.occurred_at, self.tim.created_at, self.tim.id),
        )

    def test_search_orders_newest_first_and_only_counts_one_projection(self):
        conversation = SimpleNamespace(
            id=self.thread, upstream_conversation_id="C2C88002", peer_upstream_uid="88002",
            title="模拟联系人", extra_data={},
        )
        with (
            patch.object(archive, "session_scope"),
            patch.object(archive, "_local_public_profile_map", return_value={}),
            patch.object(archive, "ConversationRepository") as threads,
            patch.object(archive, "MessageRepository") as messages,
        ):
            threads.return_value.list_by_ids.return_value = [conversation]
            messages.return_value.search_for_owner.return_value = ([self.jd, self.tim], {}, False)
            result = archive.archived_message_search(
                self.request, q="历史", peer="", kind="all", search_date="", limit=20,
            )
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["items"][0]["id"], self.jd.upstream_message_id)
        self.assertEqual(result["items"][0]["match_count"], 1)
        self.assertEqual(result["groups"][0]["count"], 1)
