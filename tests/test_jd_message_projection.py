"""JD rows have the same identity and visibility across history and live reads."""

from __future__ import annotations

import json
import unittest
from itertools import permutations
from types import SimpleNamespace

from bbw_web import conversation_state, jd_conversations, jd_messages


class JdMessageProjectionTests(unittest.TestCase):
    pair = {"messageId": "same-id", "fromUserId": 42, "toUserId": 9}

    def image(self):
        return {
            **self.pair, "clientMessageId": "request-id", "timestamp": 1_800_000_000_000,
            "type": "IMAGE", "status": "SENT", "sequence": "9007199254740993",
            "content": "caption", "attachments": [{"url": "https://img.test/photo.jpg"}],
            "quote": {"messageId": "previous", "fromUserId": 9, "content": "quoted text"},
        }

    def envelope(self, rows, **options):
        return jd_messages.message_envelope({"data": {"messages": rows}}, "42", "9", **options)

    def test_wrapped_page_keeps_every_row_and_counts_repeated_wrappers_for_pagination(self):
        rows = [
            {"data": [{"items": [{**self.pair, "messageId": str(i), "sequence": i}]}]}
            for i in range(1, 101)
        ]
        result = self.envelope(rows, page_size=100)
        self.assertEqual([m["id"] for m in result["items"]], [str(i) for i in range(1, 101)])
        self.assertTrue(result["has_more"])
        duplicate = self.envelope([rows[0], rows[0]], page_size=2)
        self.assertEqual(duplicate["count"], 1)
        self.assertTrue(duplicate["has_more"])

    def test_collection_cycle_does_not_mask_later_siblings_or_override_empty_pages(self):
        cycle = {}
        cycle["data"] = [cycle]
        rows = [cycle, json.dumps({"records": [self.pair]})]
        self.assertEqual(jd_messages.collection_rows(rows), [self.pair])
        self.assertEqual(jd_messages.collection_rows({"data": [], "records": rows}), [])

    def test_history_and_conversation_use_the_same_media_and_revision_aliases(self):
        for native, kind, object_name, preview in (
            ("picture", "image", "TIMImageElem", "[图片]"),
            ("voice", "audio", "TIMSoundElem", "[语音]"),
            (5, "video", "TIMVideoFileElem", "[视频]"),
            ("6", "file", "TIMFileElem", "[文件]"),
        ):
            with self.subTest(native=native):
                row = {
                    "messageKey": "msg", "from": 42, "to": 9, "messageType": native,
                    "sentAt": 1800000000000, "msgSeq": "9007199254740993",
                }
                history, = self.envelope([row], require_exact_pair=True)["items"]
                summary, = jd_conversations.conversation_envelope([row], "42", observed_at=123)["items"]
                self.assertEqual(history["id"], "msg")
                self.assertEqual(summary["message_id"], history["id"])
                self.assertEqual(history["timestamp"], row["sentAt"])
                self.assertEqual(summary["timestamp"], history["timestamp"])
                self.assertEqual(summary["preview_sequence"], history["sequence"])
                self.assertEqual(history["kind"], kind)
                self.assertEqual(history["object_name"], object_name)
                self.assertEqual(summary["object_name"], object_name)
                self.assertEqual(summary["last_message"], preview)

    def test_history_orders_iso_and_numeric_clocks_only_when_no_sequence_is_available(self):
        rows = [
            {**self.pair, "messageId": "a", "createdAt": "2026-01-01T00:00:02Z"},
            {**self.pair, "messageId": "b", "timestamp": 1767225601000},
            {**self.pair, "messageId": "z", "timestamp": 1767225600000000},
        ]
        result = self.envelope(rows)
        self.assertEqual([item["id"] for item in result["items"]], ["z", "b", "a"])
        summary, = jd_conversations.conversation_envelope(rows, "42", observed_at=123)["items"]
        self.assertEqual(summary["message_id"], result["items"][-1]["id"])

    def test_status_only_duplicate_keeps_original_identity_media_and_order(self):
        image = self.image()
        receipt = {**self.pair, "status": "READ", "readAt": "1800000000010"}
        older = {**self.pair, "messageId": "older", "sequence": "9007199254740992"}
        for rows in permutations([image, receipt, older]):
            with self.subTest(order=[row.get("status") for row in rows]):
                result = self.envelope(list(rows), page_size=3)
                self.assertEqual([item["id"] for item in result["items"]], ["older", "same-id"])
                self.assertTrue(result["has_more"])
                self.assertIs(result["items"], result["list"])
                item = result["items"][1]
                self.assertEqual(item["kind"], "image")
                self.assertEqual(item["object_name"], "TIMImageElem")
                self.assertEqual(item["image_url"], item["media"]["url"])
                self.assertEqual(item["client_message_id"], "request-id")
                self.assertEqual(item["timestamp"], image["timestamp"])
                self.assertEqual(item["sequence"], image["sequence"])
                self.assertEqual(item["quote"]["text"], "quoted text")
                self.assertTrue(item["is_peer_read"])
                self.assertEqual(item["status"], "READ")
                self.assertEqual(item["read_at"], receipt["readAt"])

    def test_recall_is_terminal_even_if_an_older_body_or_read_receipt_arrives_last(self):
        recall = {**self.pair, "status": "RECALLED"}
        receipt = {**self.pair, "status": "READ"}
        for rows in permutations([self.image(), recall, receipt]):
            with self.subTest(order=[row["status"] for row in rows]):
                item, = self.envelope(list(rows))["items"]
                self.assertTrue(item["revoked"])
                self.assertEqual(item["status"], "RECALLED")
                self.assertEqual(item["client_message_id"], "request-id")
                self.assertEqual(item["sequence"], "9007199254740993")
                for private in ("caption", "quoted text", "photo.jpg"):
                    self.assertNotIn(private, json.dumps(item))
                for key in ("quote", "media", "payload", "url", "image_url"):
                    self.assertNotIn(key, item)

    def test_partner_fallback_cannot_override_a_foreign_participant(self):
        valid = {**self.pair, "content": "original"}
        for sender, receiver in [(7, 8), (7, None), (None, 7), (9, 9)]:
            foreign = {
                **self.pair, "fromUserId": sender, "toUserId": receiver,
                "partnerId": 9, "content": "foreign", "status": "RECALLED",
            }
            with self.subTest(sender=sender, receiver=receiver):
                item, = self.envelope([valid, foreign])["items"]
                self.assertEqual(item["text"], "original")
                self.assertFalse(item.get("revoked"))
        partial = {**valid, "fromUserId": None, "partnerId": 9}
        self.assertEqual(self.envelope([partial])["count"], 1)
        self.assertEqual(self.envelope([partial], require_exact_pair=True)["count"], 0)

    def test_summary_cannot_grant_a_peer_from_a_conflicting_pair(self):
        from bbw_web import bff_server

        rows = [
            {**self.pair, "fromUserId": 7, "toUserId": 8, "partnerId": 9, "sequence": 99},
            {**self.pair, "fromUserId": 7, "toUserId": None, "peerId": 10, "sequence": 98},
            {**self.pair, "content": "original", "sequence": 1},
        ]
        result = bff_server._jd_recent_conversation_envelope(
            SimpleNamespace(session=SimpleNamespace(uid="42")),
            SimpleNamespace(conversations=lambda **kwargs: rows), "42", fetch_profiles=False,
        )
        item, = result["items"]
        self.assertEqual((item["peer_id"], item["content"]), ("9", "original"))
        self.assertFalse(result["snapshot_complete"])

    def test_invalid_conversation_page_is_not_an_authoritative_empty_snapshot(self):
        def project(payload, since=None):
            return jd_conversations.conversation_envelope(
                SimpleNamespace(ok=True, data=payload), "42", observed_at=123, activity_since=since,
            )

        for invalid in (
            None, {}, {"raw": "<html>upstream error</html>"}, [{"unknown": "row"}],
            {"ok": False, "list": []}, {"data": {"items": None}}, {"items": [], "list": [self.pair]},
            [dict(self.pair, fromUserId=8, toUserId=7)],
        ):
            with self.subTest(payload=invalid), self.assertRaises(RuntimeError):
                project(invalid)
        for empty in ([], {"items": []}, {"data": {"conversations": []}}, {"list": [], "has_more": "0"}):
            with self.subTest(payload=empty):
                page = project(empty)
                self.assertTrue(page["snapshot_complete"])
                self.assertEqual(page["items"], [])
        old = dict(self.pair, timestamp=1_790_000_000_000)
        recent = project([old], since=1_800_000_000)
        self.assertEqual(recent["items"], [])
        self.assertFalse(recent["snapshot_complete"])
        self.assertTrue(project([old])["snapshot_complete"])
        for rows in ([old, {"invalid": "row"}], {"data": {"items": [old, None]}},
                     {"conversations": [old], "hasMore": True}, {"items": [old], "next_cursor": "next"}):
            partial = project(rows)
            self.assertFalse(partial["snapshot_complete"])
            self.assertEqual(partial["count"], 1)

    def test_legacy_entry_points_and_direct_projection_agree(self):
        from bbw_web import bff_server

        self.assertIs(bff_server._jd_message_envelope, jd_messages.message_envelope)
        self.assertIs(bff_server._apply_conversation_read_watermarks, conversation_state.apply_read_watermarks)
        self.assertIs(bff_server._filter_dismissed_conversation_items, conversation_state.filter_dismissed_conversations)

    def test_dismissal_uses_sequence_before_clock_and_ignores_nonfinite_fallbacks(self):
        mark = conversation_state.merge_dismissed_watermarks(
            {"sequence": 11, "timestamp": 1_800_000_000}, {"sequence": 10, "timestamp": "inf"}
        )
        self.assertEqual(mark["timestamp"], 1_800_000_000)
        self.assertEqual(mark["sequence"], 11)
        self.assertFalse(conversation_state.is_conversation_dismissed(
            {"activity_sequence": 12, "timestamp": 1_700_000_000}, mark
        ))
        self.assertTrue(conversation_state.is_conversation_dismissed(
            {"activity_sequence": 10, "timestamp": 1_900_000_000}, mark
        ))
        self.assertFalse(conversation_state.is_conversation_dismissed(
            {"timestamp": 1_900_000_000}, mark
        ))
