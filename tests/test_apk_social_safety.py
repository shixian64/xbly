"""Account-bound relationship changes use a full, serialized, provider readback."""
from __future__ import annotations

from io import BytesIO
from unittest.mock import Mock

import httpx
from PIL import Image

from apk_provider_case import OwnerProviderCase, body, parts
from bbw_protocol.modules.social import SocialAPI
from bbw_web import bff_server

BLOCK = "/api/social/blacklist"
ADD = BLOCK + "-add"
DELETE = BLOCK + "-del"


class BlocklistTests(OwnerProviderCase):
    def setUp(self):
        super().setUp()
        self.user.app.social = SocialAPI(self.client)
        self.other = {"id": "811", "myid": "42", "yourid": "53", "yournickname": "其他人"}
        self.person = {"id": "812", "myid": "42", "yourid": "52", "yournickname": "夏天"}
        self.user.blocked_by_message_peers = {"52", "55"}

    def test_private_check_does_not_return_other_peers_or_touch_incoming(self):
        self.replies.extend([[self.other], [self.person, self.other]])
        for expected in (False, True):
            self.assertEqual(self.dispatch(BLOCK + "?peer=52"), (
                {"ok": True, "peer": "52", "blocked": expected}, 200,
            ))
        self.assertEqual(self.user.blocked_by_message_peers, {"52", "55"})
        self.assertEqual(self.user.blocked_message_peers, {"52", "53"})
        self.assertEqual(self.block_recorder.call_args.kwargs["kind"], "blacklist")
        self.assertTrue(self.block_recorder.call_args.kwargs["deactivate_missing"])

    def test_one_guard_owns_the_complete_change_and_only_confirmed_state_is_returned(self):
        self.client.response_hook = Mock()
        self.replies.extend([[self.other], "成功", [self.other, self.person]])
        result, status = self.dispatch(ADD, json_data={"peer": "52"})
        self.assertEqual(status, 200)
        self.assertEqual(result, {"ok": True, "peer": "52", "blocked": True, "changed": True})
        self.assertEqual([r.url.params["do"] for r in self.requests],
                         ["getMyBlackList", "addblacklist", "getMyBlackList"])
        self.assertEqual(body(self.requests[1]), {"myid": "42", "yourid": "52"})
        self.assertEqual(self.user.blocked_by_message_peers, {"52", "55"})
        self.assertEqual(self.user.blocked_message_peers, {"52", "53"})
        self.assertEqual([r.kwargs["peers"] for r in self.block_recorder.call_args_list],
                         [{"53"}, {"52", "53"}])
        self.policy_recorder.assert_not_called()
        self.redis.lock.return_value.acquire.assert_called_once()
        self.redis.lock.return_value.release.assert_called_once()
        self.assertEqual([c.args[1].raw for c in self.client.response_hook.call_args_list], [""] * 3)

        # The old Web form remains valid only when the owner matches.
        self.replies.extend([[self.person], "删除成功", False])
        result, status = self.dispatch(DELETE, json_data={"myid": "42", "yourid": "52"})
        self.assertEqual((status, result["blocked"], result["changed"]), (200, False, True))
        self.assertEqual(self.requests[-2].url.params["do"], "deleteblacklist")
        self.assertEqual(body(self.requests[-2]), {"myid": "42", "yourid": "52"})
        self.assertEqual(self.user.blocked_message_peers, set())
        self.assertIn("52", self.user.blocked_by_message_peers)

    def test_skip_noop_and_reject_ambiguous_peer_or_unknown_list(self):
        for data in ({"myid": "999", "yourid": "52"}, {"peer": "52", "token": "ignored"},
                     {"myid": "42", "peer": "52", "yourid": "51"}, {}, {"peer": "1"}, {"peer": "42"},
                     {"peer": "00"}, {"peer": 0}, {"peer": True}, {"peer": "５２"}, {"peer": ["52"]}):
            with self.subTest(data=data):
                self.assertEqual(self.dispatch(ADD, json_data=data)[1], 400)
        self.assertEqual(self.dispatch(ADD, authenticated=False, json_data={"peer": "52"})[1], 401)
        for query in ("?peer=42", "?peer=", "?peer", "?peer=52&peer=53", "?peer=&peer=53"):
            self.assertEqual(self.dispatch(BLOCK + query)[1], 400)
        self.assertFalse(self.requests)
        self.replies.extend([[self.person], False, {"list": [self.other], "has_more": True}])
        for path in (ADD, DELETE):
            result, status = self.dispatch(path, json_data={"peer": "52"})
            self.assertEqual((status, result.get("changed")), (200, False))
        self.assertEqual(self.dispatch(ADD, json_data={"peer": "52"})[1], 503)
        self.redis.lock.return_value.acquire.return_value = False
        self.assertEqual(self.dispatch(ADD, json_data={"peer": "52"})[1], 503)
        self.assertEqual([r.url.params["do"] for r in self.requests], ["getMyBlackList"] * 3)

    def test_never_follow_or_repeat_a_mutation_and_do_not_report_http_200_as_success(self):
        self.replies.extend([False, httpx.Response(307, headers={"location": "/again"}), False,
                             False, "操作成功", [self.other], False, httpx.ReadTimeout("late"), [self.person]])
        for expected in (202, 202, 200):
            result, status = self.dispatch(ADD, json_data={"peer": "52"})
            self.assertEqual(status, expected)
            self.assertEqual(result.get("ok"), expected == 200)
            self.assertEqual(result.get("pending", False), expected == 202)
        self.assertEqual(len(self.requests), 9)
        self.assertEqual(sum(r.url.params["do"] == "addblacklist" for r in self.requests), 3)

    def test_failed_readback_and_failed_storage_invalidate_old_permission(self):
        self.replies.extend([False, "OK", httpx.Response(503), [self.person], "OK", False])
        result, status = self.dispatch(ADD, json_data={"peer": "52"})
        self.assertEqual((status, result["pending"]), (202, True))
        self.assertIn("52", self.user.blocked_message_peers)
        self.assertEqual(self.user.blocked_message_peers_snapshot_at, 0)
        self.assertIn(BLOCK, self.user.message_block_write_failures)
        self.block_recorder.side_effect = [None, RuntimeError("offline")]
        result, status = self.dispatch(DELETE, json_data={"peer": "52"})
        self.assertEqual((status, result["pending"]), (202, True))
        self.assertIn(BLOCK, self.user.message_block_write_failures)
        self.assertEqual(self.user.blocked_message_peers_snapshot_at, 0)
        self.assertFalse(bff_server.Handler._restore_durable_message_block_snapshots(Mock(), self.user))
        self.assertIn("52", self.user.blocked_by_message_peers)
        self.policy_recorder.assert_not_called()


REPORT = "/api/social/report"


class SafetyReportTests(OwnerProviderCase):
    def setUp(self):
        super().setUp()
        self.user.app.social = SocialAPI(self.client)
        self.target = {"type": "user", "itemid": "52", "reason": "请核实情况"}
        self.scene = {**self.target, "scene": "聊天", "category": "恶意辱骂"}

    @staticmethod
    def photo():
        data = BytesIO()
        Image.new("RGB", (320, 640), "blue").save(data, "JPEG", exif=b"Exif\x00\x00private-test")
        return ("file", ("original-name.jpg", data.getvalue(), "image/jpeg"))

    def test_user_evidence_single_multipart_uses_original_aspect_and_drops_private_metadata(self):
        self.replies = ["举报成功"]
        self.client.response_hook = Mock()
        fields = [(k, (None, v)) for k, v in self.scene.items()]
        payload, status = self.dispatch(REPORT, files=fields + [self.photo()] * 2)
        self.assertEqual((payload, status), ({"ok": True, "outcome": "submitted"}, 200))
        self.assertEqual(len(self.requests), 1)
        request = self.requests[0]
        self.assertEqual(request.url.params["do"], "ReportViolationWithMultiImage")
        self.assertEqual(request.url.params["i"], "888")
        self.assertNotIn(b"original-name", request.content)
        self.assertNotIn(b"private-test", request.content)
        values = parts(request)
        self.assertEqual(set(values), {"myid", "type", "itemid", "reason", "postpicture0", "postpicture1"})
        for key, expected in {"myid": "42", "type": "聊天", "itemid": "52", "reason": "恶意辱骂：请核实情况"}.items():
            self.assertEqual(values[key].get_payload(decode=True).decode(), expected)
        with Image.open(BytesIO(values["postpicture1"].get_payload(decode=True))) as image:
            self.assertEqual((image.format, image.size), ("JPEG", (320, 640)))
        self.assertEqual(self.client.response_hook.call_args.args[1].raw, "")

    def test_category_can_replace_a_description_except_for_other_and_generic_report_is_bound(self):
        self.replies = [True, "提交成功", {"code": 200, "message": "举报成功"}]
        for scene in ("好友申请", "头像"):
            payload, status = self.dispatch(REPORT, json_data={**self.scene, "scene": scene, "reason": ""})
            self.assertEqual((status, payload["ok"]), (200, True))
            values = parts(self.requests[-1])
            self.assertEqual(values["reason"].get_payload(decode=True).decode(), "恶意辱骂")
            self.assertEqual(values["type"].get_payload(decode=True).decode(), scene)
        post = {**self.target, "type": "post"}
        self.assertEqual(self.dispatch(REPORT, json_data=post)[1], 200)
        self.assertEqual(body(self.requests[-1]), {**post, "myid": "42"})
        self.assertEqual(self.requests[-1].url.params["do"], "ReportViolation")

    def test_older_text_report_spellings_are_accepted_but_never_guess_between_targets(self):
        self.replies = [True, "举报成功"]
        for path, fields in (
            ("/api/report", {"target_id": 52, "target_type": "user", "reason_text": "请核实情况"}),
            (REPORT, {"targetId": "52", "targetType": "user", "reason": "请核实情况"}),
        ):
            self.assertEqual(self.dispatch(path, json_data=fields)[1], 200)
            self.assertEqual(body(self.requests[-1]), {**self.target, "myid": "42"})
        for competing in ({"target_id": "53"}, {"targetType": "post"}, {"reason_text": "其他内容"}):
            self.assertEqual(self.dispatch(REPORT, json_data={**self.target, **competing})[1], 400)
        self.assertEqual(len(self.requests), 2)

    def test_invalid_or_concurrent_reports_never_reach_the_provider(self):
        for changes in (
            {"myid": "52"}, {"reason": "  "}, {"reason": " ", "category": "其它"},
            {"type": "post", "scene": "聊天"}, {"type": "anything"}, {"scene": "群组"},
            {"category": "invalid"}, {"itemid": "42"}, {"itemid": "0"}, {"itemid": "1"},
            {"itemid": True}, {"reason": "海" * 121}, {"reason": "a\x00b"}, {"reason": {}},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.dispatch(REPORT, json_data={**self.target, **changes})[1], 400)
        fields = [(k, (None, v)) for k, v in self.scene.items()]
        for files in (
            fields + [("file", ("shot.jpg", b"not an image", "image/jpeg"))],
            fields + [("itemid", (None, "62")), self.photo()],
            fields + [self.photo()] * 10,
            [(k, (None, v)) for k, v in self.target.items()] + [self.photo()],
        ):
            self.assertIn(self.dispatch(REPORT, files=files)[1], {400, 413, 415})
        self.assertEqual(self.dispatch(REPORT, json_data=self.scene, authenticated=False)[1], 401)
        self.redis.lock.return_value.acquire.return_value = False
        self.assertEqual(self.dispatch(REPORT, json_data=self.scene)[1], 409)
        self.assertFalse(self.requests)

    def test_unclear_or_conflicting_receipt_never_claims_success_or_replays(self):
        for reply in (httpx.ReadTimeout("late"), httpx.Response(307, headers={"Location": "/another"}),
                      "unknown", "", {"code": 200, "message": "举报成功", "result": {"ok": False}}):
            self.replies.append(reply)
            size = len(self.requests)
            result, status = self.dispatch(REPORT, json_data=self.scene)
            self.assertEqual((status, result.get("pending"), result.get("ok")), (202, True, False))
            self.assertEqual(len(self.requests), size + 1)
            self.assertNotIn("请核实情况", str(result))
        self.replies.append(False)
        self.assertEqual(self.dispatch(REPORT, json_data=self.target)[1], 422)
