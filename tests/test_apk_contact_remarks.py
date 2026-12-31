"""v162 friend-remark display, ownership and read-after-write isolation."""
from __future__ import annotations

import json
from unittest.mock import Mock
from urllib.parse import parse_qs

import httpx

from apk_provider_case import OwnerProviderCase, body
from bbw_protocol.modules.social import SocialAPI
from bbw_web import contact_remarks, normalize

PATH = "/api/profile/remarks"


class ContactRemarkTests(OwnerProviderCase):
    def setUp(self):
        super().setUp()
        self.user.app.social = SocialAPI(self.client)
        self.contact = {"myid": "42", "yourid": "52", "id": "9301", "agree": 1, "type": "好友",
                        "userInfoList": {"id": "52", "nickname": "夏至"}}
        self.owner = {"id": "42", "nickname": "我", "friendsremark": "52:同学;69:其他备注;"}
        self.renamed = {**self.owner, "friendsremark": "52:同桌;69:其他备注;"}
        self.change = {"peer": "52", "remark": "同桌", "previous": "同学", "confirm_clear": False}

    def test_invalid_friend_snapshots_do_not_grant_or_clear_known_relationships(self):
        self.user.friend_message_peers = {"73"}
        for response in ({"success": False, "items": [self.contact]}, {"code": 503}, "unrecognized",
                         {"status": "FAILED", "items": [self.contact]},
                         {"pending": True, "items": []},
                         {"data": json.dumps({"ok": False, "items": [self.contact]})},
                         {"items": [], "result": "false"}, {"list": [], "items": [self.contact]},
                         {"has_more": True, "items": [self.contact]}, {"data": {"hasMore": 1, "list": []}},
                         {"next_page": 2, "items": []}, {"items": [], "total": 2},
                         {"topics": [self.contact]}, {"data": None, "items": []},
                         {"data": {"success": False, "items": [self.contact]}},
                         [{**self.contact, "agree": "0"}], [{**self.contact, "myid": "17"}]):
            with self.subTest(response=response):
                self.user.friend_message_peers = {"73"}
                self.replies.append(response)
                payload, status = self.dispatch("/api/social/friends")
                self.assertEqual(status, 503)
                self.assertFalse(payload["ok"])
                self.assertEqual(self.user.friend_message_peers, {"73"})
        for response, expected in (({"code": 200, "data": {"list": []}}, set()),
                                   ({"json": json.dumps([self.contact])}, {"52"}),
                                   ({"json": json.dumps({"friendList": [], "has_more": False})}, set())):
            self.replies.append(response)
            self.assertTrue(self.dispatch("/api/social/friends")[0]["ok"])
            self.assertEqual(self.user.friend_message_peers, expected)
        self.replies.extend([[self.contact], False])
        self.assertTrue(self.dispatch("/api/social/friends")[0]["ok"])
        self.assertEqual(self.user.friend_message_peers, {"52"})
        self.assertTrue(self.dispatch("/api/social/friends")[0]["ok"])
        self.assertFalse(self.user.friend_message_peers)

    def test_native_directory_profiles_are_not_application_rows(self):
        # FriendsFragment parses getAddFriend as UserInfoList[], not AddFriendList[].
        profile = {"id": "52", "nickname": "夏天", "portrait": "/images/a.jpg",
                   "gender": "女", "age": "25", "user_token": "not-for-web"}
        other = {"id": 53, "nickname": "", "portrait": "", "gender": "男", "age": 28}
        self.replies.extend([[profile, other], [profile, other]])
        path = "/api/social/friends"
        self.assertEqual(self.dispatch(path + "?summary=1"), ({"ok": True, "count": 2}, 200))
        data, status = self.dispatch(path)
        self.assertEqual(status, 200)
        self.assertEqual([p["id"] for p in data["items"]], ["52", "53"])
        self.assertEqual(data["items"][0]["nickname"], "夏天")
        self.assertEqual(self.user.friend_message_peers, {"52", "53"})
        self.assertNotIn("not-for-web", str(data))
        self.assertEqual([r.url.params["do"] for r in self.requests], ["getAddFriend"] * 2)
        # A profile cannot independently authorize a remark write or prove a
        # pending application was accepted, even when the address book saw it.
        self.assertEqual(contact_remarks.accepted_contacts([profile], "42"), [])
        self.replies.append([profile])
        self.assertEqual(self.dispatch(PATH, json_data=self.change)[1], 409)
        self.assertEqual(len(self.requests), 3)

    def test_native_directory_does_not_rescue_a_malformed_relationship(self):
        card = {"id": "52", "nickname": "夏天", "portrait": "/images/a.jpg", "age": 26}
        for override in ({"id": "42"}, {"id": "0"}, {"id": True}, {"myid": "7", "yourid": "8"},
                         {"myid": "42"}, {"uid": "999"}, {"apply_id": "11"}, {"targetId": "19"},
                         {"status": "pending"}, {"agree": "0"}, {"isFriend": False},
                         {"isFriendApply": True}, {"userInfoList": {"id": "7"}}, {"pending": True}):
            with self.subTest(override=override):
                self.user.friend_message_peers = {"73"}
                self.replies.append([self.contact, {**card, **override}])
                self.assertEqual(self.dispatch("/api/social/friends")[1], 503)
                self.assertEqual(self.user.friend_message_peers, {"73"})

    def test_negative_friend_receipts_do_not_report_success(self):
        for action in ("add-friend", "delete-friend", "friend-apply"):
            with self.subTest(action=action):
                before = len(self.requests)
                self.replies.append({"success": False, "items": [self.contact]})
                body = None if action == "friend-apply" else {"uid": "52"}
                payload, _ = self.dispatch("/api/social/" + action, json_data=body)
                self.assertFalse(payload["ok"])
                self.assertEqual(len(self.requests), before + 1)

    def test_pending_friendship_is_neither_a_receipt_nor_permission_to_write_remarks(self):
        self.replies.extend([
            {"code": 200, "processing": True}, {"code": 200, "accepted": False},
            {"data": {"status": "PENDING", "list": [self.contact]}},
        ])
        for action in ("add-friend", "delete-friend"):
            self.assertFalse(self.dispatch("/api/social/" + action, json_data={"uid": "52"})[0]["ok"])
        self.assertEqual(self.dispatch(PATH, json_data=self.change)[1], 503)
        self.assertEqual([r.url.params["do"] for r in self.requests[-1:]], ["getAddFriend"])

    def test_serialized_notes_are_owner_only_and_never_a_public_profile_label(self):
        for raw in ("52:同学;69:其他备注", "52:同学", {"52": "同学"}, '["同学"]', "52:同学;"):
            user = normalize.normalize_user({"id": 42, "nickname": "青岚", "friendsremark": raw, "friendstag": raw})
            self.assertEqual(user["friend_remark"], "")
            self.assertEqual(user["friend_tag"], "")
            self.assertNotIn("同学", str(user))
        self.replies.extend([{**self.owner, "id": "52"}, [{**self.owner, "id": "52", "friendsremark": "同学"}]])
        for _ in range(2):
            data, status = self.dispatch("/api/profile/user?uid=52")
            self.assertEqual(status, 200)
            self.assertNotIn("friend_remark", str(data))
            self.assertNotIn("同学", str(data))

    def test_scope_memo_and_current_contact_filter_do_not_import_another_accounts_map(self):
        self.user.friend_message_peers = {"52"}
        self.replies.append(self.owner)
        data, status = self.dispatch(PATH)
        self.assertEqual(status, 200, data)
        self.assertEqual(data, {"ok": True, "friend_remarks": {"52": "同学"}})
        self.assertEqual(contact_remarks.cached(self.user, ["52"]), {"friend_remarks": {"52": "同学"}})
        self.assertFalse(contact_remarks.cached(self.user, ["100"]))
        self.session.uid = "53"
        self.assertFalse(contact_remarks.cached(self.user, ["52"]))
        self.session.raw_user = self.owner
        self.assertFalse(contact_remarks.cached(self.user, ["52"]))
        self.session.uid = "42"
        self.user.private_remarks = None
        self.assertEqual(contact_remarks.cached(self.user, ["52"]), {"friend_remarks": {"52": "同学"}})
        self.assertEqual(len(self.requests), 1)

    def test_embedded_contact_map_does_not_enter_the_generic_response_archive(self):
        self.client.response_hook = Mock()
        self.replies.append({"items": [{"userInfoList": self.owner}]})
        result = self.client.call("syntheticFeed")
        self.assertTrue(result.ok)
        self.assertIn("friendsremark", result.raw)
        meta, observed = self.client.response_hook.call_args.args
        self.assertFalse(observed.raw)
        self.assertIsNone(observed.data)
        self.assertNotIn("同学", str((meta, observed)))

    def test_only_verified_friend_and_matching_old_note_are_writable(self):
        self.client.response_hook = Mock()
        self.replies.extend([[self.contact], self.owner, "", self.renamed])
        data, status = self.dispatch(PATH, json_data=self.change)
        self.assertEqual((status, data), (200, {"ok": True, "peer": "52", "remark": "同桌"}))
        self.assertEqual([r.url.params["do"] for r in self.requests], [
            "getAddFriend", "getUserAttributesMe1", "setfriendsremark", "getUserAttributesMe1",
        ])
        self.assertEqual(body(self.requests[2]), {"myid": "42", "friendid": "52", "newRemark": "同桌"})
        for callback in self.client.response_hook.call_args_list:
            self.assertEqual(callback.args[1].raw, "")
        self.replies.extend([[self.contact], self.renamed])
        self.assertTrue(self.dispatch(PATH, json_data=self.change)[0]["unchanged"])
        self.replies.extend([[self.contact], self.renamed])
        self.assertEqual(self.dispatch(PATH, json_data={**self.change, "remark": "隔壁"})[1], 409)
        self.assertEqual(sum(r.url.params["do"] == "setfriendsremark" for r in self.requests), 1)

    def test_clearing_preserves_the_empty_value_and_confirmation_and_rejects_injected_data(self):
        for patch in ({"remark": "  "}, {"remark": "同学;69:假名"}, {"remark": "a:b"}, {"remark": "x" * 25},
                      {"remark": "a\nb"}, {"peer": "42"}, {"peer": 52}, {"myid": "42"},
                      {"confirm_clear": 0}, {"previous": None}):
            self.assertEqual(self.dispatch(PATH, json_data={**self.change, **patch})[1], 400)
        self.assertEqual(self.dispatch(PATH, json_data=self.change, authenticated=False)[1], 401)
        self.assertEqual(self.dispatch(PATH + "?uid=52")[1], 400)
        self.assertFalse(self.requests)
        self.replies.extend([[self.contact], self.owner, True, {**self.owner, "friendsremark": "69:其他备注;"}])
        data, status = self.dispatch(PATH, json_data={**self.change, "remark": "", "confirm_clear": True})
        self.assertEqual((status, data["remark"]), (200, ""))
        fields = parse_qs(self.requests[2].content.decode(), keep_blank_values=True)
        self.assertEqual(fields, {"myid": ["42"], "friendid": ["52"], "newRemark": [""]})

    def test_missing_or_malformed_names_and_false_friend_links_cannot_create_a_write(self):
        for override in ({"agree": "0"}, {"myid": "17"}, {"userInfoList": {"id": "17"}},
                         {"yourid": "19"}, {"type": "待处理"}, {"myid": "0"},
                         {"state": 0}, {"status": "expired"}, {"request_state": "已撤回"},
                         {"is_friend": False}, {"accepted": "pending"}, {"apply_status": "999"},
                         {"user": {"id": "52", "userID": "109"}}):
            self.replies.append([{**self.contact, **override}])
            data, status = self.dispatch(PATH, json_data=self.change)
            self.assertEqual(status, 409, data)
        for item in ({"id": "42", "nickname": "没有返回备注"}, {"id": "69", "friendsremark": ""},
                     {**self.owner, "friendsremark": "52:不同;52:重复"}, {**self.owner, "friendsremark": "52:断:行"},
                     {**self.owner, "friendsremark": ["无效"]}):
            self.replies.extend([[self.contact], item])
            self.assertEqual(self.dispatch(PATH, json_data=self.change)[1], 503)
        self.assertFalse(any(r.url.params["do"] == "setfriendsremark" for r in self.requests))

    def test_direct_contact_pair_is_supported_without_a_separate_application_row(self):
        self.replies.extend([[{"id": "233", "uid": "42", "friendid": "52", "friendnickname": "小叶"}], self.owner])
        self.assertEqual(self.dispatch(PATH + "?peer=52"), ({"ok": True, "peer": "52", "remark": "同学"}, 200))

    def test_uncertain_save_only_checks_current_data_and_never_echoes_other_contacts(self):
        self.replies.extend([[self.contact], self.owner, httpx.ReadTimeout("late"), self.owner])
        data, status = self.dispatch(PATH, json_data=self.change)
        self.assertEqual(status, 202, data)
        self.assertTrue(data["pending"])
        self.replies.extend([[self.contact], self.renamed])
        data, status = self.dispatch(PATH + "?peer=52")
        self.assertEqual(data, {"ok": True, "peer": "52", "remark": "同桌"})
        self.assertEqual(sum(r.url.params["do"] == "setfriendsremark" for r in self.requests), 1)
