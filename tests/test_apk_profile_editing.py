"""Exercise the real Web handler and protocol encoder, never a live account."""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import httpx
from PIL import Image

from bbw_protocol.client import MultipartBytes, _parse_result
from bbw_protocol.modules.social import SocialAPI
from bbw_web import bff_server, profile_images, profile_privacy, profile_service
from bbw_web import moment_clip, moment_publish
from bbw_web.flash_photo import UploadPart
from apk_provider_case import OwnerProviderCase, body, parts


def image_bytes(size=(115, 78), fmt="PNG"):
    stream = BytesIO()
    image = Image.new("RGBA", size, (20, 50, 80, 0))
    exif = Image.Exif()
    exif[0x010E] = "private-description"
    image.save(stream, fmt, exif=exif)
    return stream.getvalue()


class ProfileProviderCase(OwnerProviderCase):
    def test_interest_history_forwards_only_direction_and_page_and_uses_the_embedded_peer(self):
        self.user.app.social = SocialAPI(self.client)
        card = {"id": "52", "nickname": "风", "portrait": "images/test.jpg", "address": "never",
                "phone": "do-not-publish", "signature": "do-not-publish"}
        item = {"id": "91231", "uid1": "52", "uid2": 42, "userInfoList": card, "type": "超级喜欢"}
        base = "/api/profile/likes?direction="
        self.replies.extend([[item, item], [{**item, "uid1": "42", "uid2": "52"}], False])
        for i, (direction, kind) in enumerate([("received", "喜欢我的"), ("sent", "我喜欢的")]):
            data, status = self.dispatch(base + direction + "&page=" + str(i))
            self.assertEqual(status, 200, data)
            self.assertEqual(self.requests[-1].url.params["do"], "ILikeAndLikeMe")
            self.assertEqual(body(self.requests[-1]), {"pageindex": str(i), "type": kind})
            self.assertEqual(data["direction"], direction)
            self.assertEqual(data["next_page"], i + 1)
            self.assertEqual([p["id"] for p in data["items"]], ["52"])
            self.assertEqual(data["items"][0]["kind"], "超级喜欢")
            for private in ("uid1", "uid2", "91231", "do-not-publish", "never"):
                self.assertNotIn(private, str(data))
        data, status = self.dispatch(base + "sent&page=2")
        self.assertEqual(status, 200)
        self.assertEqual(data["items"], [])
        self.assertIsNone(data["next_page"])

    def test_interest_history_fails_closed_for_hidden_peers_wrong_accounts_and_unknown_responses(self):
        self.user.app.social = SocialAPI(self.client)
        route = "/api/profile/likes?direction=received"
        for suffix in ("&uid=5", "&direction=sent", "&page=-1", "&page=001", "&page=a", "other"):
            self.assertEqual(self.dispatch(route + suffix)[1], 400)
        self.assertEqual(self.dispatch(route, authenticated=False)[1], 401)
        self.assertEqual(len(self.requests), 0)
        row = {"uid1": "52", "uid2": "42", "userInfoList": {"id": "52", "nickname": "隐藏用户"}}
        self.replies.extend([[
            {**row, "hidden": 1}, {**row, "userInfoList": None},
            {**row, "uid1": "40"}, {**row, "userInfoList": {**row["userInfoList"], "uid": "40"}},
        ], [{**row, "uid2": "12"}], {"code": 403}, "<html>", httpx.ConnectTimeout("timeout")])
        data, status = self.dispatch(route)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["items"], [])
        self.assertTrue(data["hidden"])
        self.assertNotIn("隐藏用户", str(data))
        for expected in (503, 403, 503, 503):
            data, status = self.dispatch(route)
            self.assertEqual(status, expected, data)
            self.assertNotIn("items", data)
            self.assertNotIn("隐藏用户", str(data))
        self.assertEqual(len(self.requests), 5)

    def test_v162_fields_signed_as_current_owner_and_sent_once_as_multipart(self):
        for key, value, title, expected, attr in (
            ("昵称设置", " 春风 ", "昵称设置", "春风", "nickname"),
            ("个性签名设置", "春天到了", "签名设置", "春天到了", "signature"),
            ("城市设置", "杭州", "地区设置", "浙江-杭州", "city"),
            ("年龄设置", "28", "年龄设置", "28", "age"),
            ("性别设置", "female", "性别设置", "女", "gender"),
            ("属性设置", "双", "属性设置", "双", "property"),
        ):
            with self.subTest(key=key):
                self.replies.append("设置成功！")
                if attr == "nickname":
                    self.replies.extend([{"id": "42", "nickname": expected}] * 2)
                start = len(self.requests)
                data, status = self.dispatch("/api/profile/reset", json_data={
                    "type": key, "value": value, "userID": "9", "as_form": True,
                })
                self.assertEqual(status, 200, data)
                self.assertEqual(data["user"], {attr: expected})
                req = self.requests[start]
                self.assertEqual(req.url.params["do"], "resetNew")
                fields = parts(req)
                self.assertEqual(set(fields), {"type", "value", "userID", "sign"})
                self.assertEqual(fields["userID"].get_payload(decode=True), b"42")
                self.assertEqual(fields["type"].get_payload(decode=True).decode(), title)
                self.assertEqual(fields["value"].get_payload(decode=True).decode(), expected)
        self.assertEqual(len(self.requests), 8)
        self.assertEqual(self.session.nickname, "春风")
        self.assertEqual(self.session.raw_user["region"], "浙江-杭州")
        self.redis.lock.assert_called_with("test:decision:web-owner:profile", timeout=90, thread_local=False)
        self.redis.lock.return_value.release.assert_called()

    def test_guarded_card_edits_cannot_overwrite_unseen_changes_or_spend_twice(self):
        path = "/api/profile/reset"
        payload = {"type": "昵称设置", "value": "候鸟", "previous": "原名", "card_confirmed": True}
        self.assertEqual(self.dispatch(path, json_data={**payload, "card_confirmed": "true"})[1], 400)
        self.assertFalse(self.requests)
        self.replies.extend([{"id": "42", "nickname": "在路上", "token": "not-for-web"},
                             {"id": "42", "nickname": "在路上"}, "设置成功"] +
                            [{"id": "42", "nickname": "候鸟"}] * 4)
        data, status = self.dispatch(path, json_data=payload)
        self.assertEqual((status, data["code"], data["user"]), (409, "PROFILE_EDIT_CONFLICT", {"nickname": "在路上"}))
        self.assertNotIn("not-for-web", str(data))
        self.assertEqual(self.session.nickname, "在路上")
        self.assertEqual(self.session.token, "session-token")
        accepted = {**payload, "previous": "在路上"}
        self.assertEqual(self.dispatch(path, json_data=accepted)[1], 200)
        self.session.nickname = "重新载入时的旧值"
        again, status = self.dispatch(path, json_data=accepted)
        self.assertEqual(self.session.nickname, "候鸟")
        self.assertEqual((status, again.get("changed")), (200, False))
        self.assertEqual([r.url.params["do"] for r in self.requests],
                         ["getUserAttributesMe1", "getUserAttributesMe1", "resetNew", "getUserAttributesMe1",
                          "getUserAttributes", "getUserAttributesMe1", "getUserAttributes"])
        self.assertEqual(set(parts(self.requests[2])), {"userID", "value", "sign", "type"})

    def test_public_nickname_inspection_only_reports_uid_matched_names_without_mutation(self):
        current = {"id": "42", "nickname": "春天"}
        path = "/api/profile/me?verify_nickname=1&inspect=1"
        self.replies.extend([current, {"id": "42", "nickname": "冬天", "token": "private"}])
        data, status = self.dispatch(path)
        self.assertEqual((status, data["public_nickname"]), (202, "冬天"))
        self.assertNotIn("private", str(data))
        self.replies.extend([current, {"id": "77", "nickname": "旁人"}])
        data, status = self.dispatch(path)
        self.assertEqual(status, 202)
        self.assertNotIn("旁人", str(data))
        self.assertNotIn("public_nickname", data)
        self.replies.extend([current, current])
        data, status = self.dispatch(path)
        self.assertEqual((status, data["user"]["nickname"]), (200, "春天"))
        self.assertEqual(self.session.nickname, "原名")
        self.assertEqual([r.url.params["do"] for r in self.requests],
                         ["getUserAttributesMe1", "getUserAttributes"] * 3)

    def test_successful_receipt_is_not_a_synchronized_name(self):
        old = {"id": "42", "nickname": "原名"}
        new = {"id": "42", "nickname": "候鸟", "token": "not-returned"}
        edit = {"type": "昵称设置", "value": "候鸟", "previous": "原名", "card_confirmed": True}
        self.replies.extend([old, "设置成功", new, old])
        data, status = self.dispatch("/api/profile/reset", json_data=edit)
        self.assertEqual((status, data["pending"], self.session.nickname), (202, True, "原名"))
        self.assertNotIn("user", data)
        self.assertNotIn("not-returned", str(data))
        for public in ({"id": "77", "nickname": "候鸟"}, {"id": "42", "age": "24"},
                       httpx.ReadTimeout("late"), {"code": 400, "data": new}):
            self.replies.extend([new, public])
            self.assertEqual(self.dispatch("/api/profile/me?verify_nickname=1")[1], 202)
            self.assertEqual(self.session.nickname, "原名")
        self.replies.extend([new, new])
        result, status = self.dispatch("/api/profile/me?verify_nickname=1")
        self.assertEqual((status, result["user"], self.session.nickname), (200, {"nickname": "候鸟"}, "候鸟"))
        actions = [r.url.params["do"] for r in self.requests]
        self.assertEqual(actions.count("resetNew"), 1)
        self.assertNotIn("getUserAttributes0", actions)
        self.assertTrue(all(body(r)["userId"] == "42" for r in self.requests
                            if r.url.params["do"] == "getUserAttributes"))

    def test_missing_name_does_not_confirm_from_the_session_or_a_stale_snapshot(self):
        self.session.nickname = "候鸟"
        self.replies.extend(["设置成功", {"id": "42", "age": "27"}])
        result, status = self.dispatch("/api/profile/reset", json_data={"type": "昵称设置", "value": "候鸟"})
        self.assertEqual((status, result.get("pending")), (202, True))
        self.assertEqual(len(self.requests), 2)

    def test_guarded_profile_edit_checks_current_identity_gender_and_region_aliases(self):
        path = "/api/profile/reset"
        edit = {"type": "性别设置", "previous": "女", "value": "男"}
        self.replies.extend([{"id": 11, "gender": "女"}, {"id": "42", "age": 26},
                             {"id": "42", "sex": "female", "rp_verify_time": 12345},
                             {"id": "42", "region": "杭州市"}, "设置成功"])
        for _ in range(2):
            data, status = self.dispatch(path, json_data=edit)
            self.assertEqual((status, data.get("outcome")), (503, "not_submitted"))
        self.assertEqual(self.dispatch(path, json_data=edit)[1], 409)
        region = {"type": "地区设置", "previous": "浙江-杭州", "value": "江苏-苏州"}
        self.assertEqual(self.dispatch(path, json_data=region)[1], 200)
        self.assertEqual(sum(r.url.params["do"] == "resetNew" for r in self.requests), 1)
        self.assertEqual(parts(self.requests[-1])["type"].get_payload(decode=True).decode(), "地区设置")

    def test_me_preserves_omitted_portrait_but_does_not_resurrect_a_removed_portrait(self):
        self.replies.extend([{"id": 42, "nickname": "初夏"}, {"id": 42, "nickname": "初夏", "portrait": None}])
        self.assertIn("original.jpg", self.dispatch("/api/profile/me")[0]["user"]["avatar"])
        data, status = self.dispatch("/api/profile/me")
        self.assertEqual((status, data["user"]["avatar"], self.session.portrait), (200, "", ""))

    def test_invalid_or_restricted_edits_never_reach_provider(self):
        self.session.rp_verify_time = "1234567"
        for title, value in (
            ("昵称设置", "昵称" * 6), ("签名设置", "字" * 31), ("属性设置", "不详"),
            ("地区设置", "不可选地区"), ("年龄设置", "17"), ("年龄设置", "51"),
            ("签名设置", ["unexpected"]), ("昵称设置", " \n"), ("签名设置", "x\u0000"),
            ("性别设置", "男"), ("头像设置", "/tmp/file"), ("user_role", "test"),
        ):
            data, status = profile_service.edit(self.user, {"type": title, "value": value})
            self.assertEqual(status, 400, title)
            self.assertFalse(data["ok"])
        self.assertFalse(self.requests)
        self.assertEqual(len(profile_service.regions()), 34)
        self.assertEqual(profile_service.region_name("浙江省 杭州市"), "浙江-杭州")

    def test_ambiguous_results_only_read_back_and_never_replay(self):
        edit = {"type": "昵称设置", "value": "春风"}
        for ambiguous in ("", "暂未得到修改结果", httpx.ReadTimeout("timeout"),
                          httpx.Response(307, headers={"Location": "https://test.invalid/should-not-follow"})):
            with self.subTest(result=ambiguous):
                self.requests.clear()
                self.replies.extend([ambiguous, {"id": "42", "nickname": "原名"}])
                data, status = profile_service.edit(self.user, edit)
                self.assertEqual(status, 202, data)
                self.assertTrue(data["pending"])
                self.assertFalse(data["ok"])
                self.assertEqual([r.url.params["do"] for r in self.requests],
                                 ["resetNew", "getUserAttributesMe1"])
        self.replies.extend(["", {"id": "42", "nickname": "春风"}, {"id": "42", "nickname": "春风"}])
        data, status = profile_service.edit(self.user, edit)
        self.assertEqual((status, data.get("confirmed_by")), (200, "profile"))

    def test_nested_refusal_overrides_positive_text_without_repeating_or_discarding_a_write(self):
        replies = [
            {"code": 200, "message": "设置成功", "result": False},
            {"code": 200, "message": "设置成功", "msg": "修改失败"},
            {"code": 200, "data": {"ok": False}},
            {"code": 200, "json": '{"data":{"success":false}}'},
        ]
        for reply in replies:
            self.replies.extend([reply, {"id": "42", "nickname": "原名"}])
            data, status = profile_service.edit(self.user, {"type": "昵称设置", "value": "春风"})
            self.assertEqual((status, data.get("pending")), (202, True))
            self.assertEqual(self.session.nickname, "原名")
        self.assertEqual(sum(r.url.params["do"] == "resetNew" for r in self.requests), len(replies))

    def test_explicit_refusal_or_review_is_not_promoted_to_success(self):
        for upstream, status in [
            ("未实名账号不可修改个人信息", 409), ("改名卡不足", 409),
            ({"code": 200, "success": 0, "message": "成功"}, 409),
            ({"code": 200, "ok": "false", "message": "设置成功"}, 409),
            ({"code": 200, "message": "不成功"}, 409),
            ("已提交审核", 202), ({"code": 200, "message": "审核中"}, 202),
            ({"code": 200, "data": {"message": "正在审核"}}, 202),
        ]:
            self.replies.append(upstream)
            data, actual = profile_service.edit(self.user, {"type": "昵称设置", "value": "不应保存"})
            self.assertEqual(actual, status, data)
            self.assertFalse(data["ok"])
            self.assertEqual(self.session.nickname, "原名")

    def test_nickname_receipts_distinguish_change_review_and_unavailability(self):
        path = "/api/profile/reset"
        for note, status in (("昵称已被使用", 409), ("昵称已提交审核", 202), ("昵称已修改成功", 200)):
            with self.subTest(note=note):
                self.replies.append({"code": 200, "message": note, "success": status != 409})
                if status == 200:
                    self.replies.extend([{"uid": "42", "nickname": "新昵称"}] * 2)
                data, actual = self.dispatch(path, json_data={"type": "昵称设置", "value": "新昵称"})
                self.assertEqual(actual, status, data)
        self.assertEqual(self.session.nickname, "新昵称")
        self.assertEqual(sum(r.url.params["do"] == "resetNew" for r in self.requests), 3)

    def test_read_me_returns_only_current_profile_masks_phone_and_ignores_credentials(self):
        row = {
            "id": 42, "nickname": "夏至", "region": "江苏-苏州", "signature": "好天气",
            "property": "双", "age": 24, "rp_verify_time": "12", "gender": "女",
            "vip": "2200000000", "svip": 0, "portrait": "/images/x.jpg",
            "thumbnail_portrait": "/images/x-small.jpg", "token": "ignore-unknown-token",
            "phone": "private-number", "address": "private-address", "password": "private-value",
        }
        for source in (row, {"code": 200, "json": json.dumps(row)},
                       [{"id": 12, "nickname": "不属于我"}, row], {"userInfoList": [row]}):
            self.replies.append(source)
            data, status = self.dispatch("/api/profile/me")
            self.assertEqual(status, 200, data)
            who = data["user"]
            self.assertEqual(who["uid"], "42")
            self.assertEqual(who["nickname"], "夏至")
            self.assertEqual(who["city"], row["region"])
            self.assertEqual(who["property"], "双")
            self.assertTrue(who["is_realname"])
            self.assertEqual(who["phone"], "138****8000")
            self.assertTrue(who["avatar_fallback"].endswith("/images/x-small.jpg"))
            self.assertEqual(data["items"], [who])
            for marker in ("token", "private-", "不属于我", "13800138000"):
                self.assertNotIn(marker, str(data))
            self.assertEqual(self.session.token, "session-token")
            self.assertEqual(self.session.jd_chat_token, "chat-token")

    def test_profile_expiry_zero_and_personal_cache_are_not_stale(self):
        self.session.vip = self.session.svip = "2200000000"
        self.session.raw_user.update(vip=2200000000, region="浙江-杭州")
        self.user.profile_cache.update({"42": (1, {"nickname": "旧昵称"}), "51": (2, {})})
        self.replies.append({"id": "42", "vip": 0, "svip": 0, "region": "", "nickname": "新昵称"})
        data, status = self.dispatch("/api/profile/me")
        self.assertEqual(status, 200)
        self.assertEqual(data["user"]["vip"], "0")
        self.assertEqual(self.session.svip, "0")
        self.assertEqual(self.session.raw_user["vip"], "0")
        self.assertEqual(self.session.raw_user["region"], "")
        self.assertEqual(set(self.user.profile_cache), {"51"})
        self.user.profile_cache["42"] = (1, {"nickname": "新昵称"})
        self.replies.append("修改成功")
        self.assertEqual(self.dispatch("/api/profile/reset", json_data={
            "type": "签名设置", "value": "森林与海",
        })[1], 200)
        self.assertEqual(set(self.user.profile_cache), {"51"})

    def test_prior_change_is_not_a_quota_or_an_edit_and_never_discloses_other_data(self):
        self.replies.extend([False, {"time": "1651012345000", "uid": 42, "nickname": "旧名"}])
        data, status = self.dispatch("/api/profile/reset-num")
        self.assertEqual((status, data), (200, {"ok": True, "type": "昵称", "last_changed": None}))
        data, status = profile_service.reset_history(self.user, "属性")
        self.assertEqual(data, {"ok": True, "type": "属性", "last_changed": 1651012345})
        self.assertEqual(body(self.requests[-1]), {"uid": "42", "type": "属性"})
        self.assertEqual(profile_service.reset_history(self.user, "任意查询")[1], 400)
        self.assertEqual(len(self.requests), 2)
        for invalid in ({"time": "1651012345", "userid": "1"}, {"code": 500}, {"time": "bad"},
                        {"time": "1651012345", "type": "属性"}, {"time": "9900000000"}):
            self.replies.append(invalid)
            data, status = profile_service.reset_history(self.user, "昵称")
            self.assertEqual(status, 503)
            self.assertNotIn("last_changed", data)

    def test_public_user_card_does_not_fetch_review_data_or_publish_an_unapproved_recording(self):
        row = {"id": "73", "nickname": "青岚", "mbti": "intp", "tag": "写作,摄影,写作,",
               "audio": "audio/voice.mp3", "audio_duration": 16, "audio_status": "已通过"}
        self.client.response_hook = Mock()
        self.replies.append([row])
        data, status = self.dispatch("/api/profile/user?uid=73")
        self.assertEqual(status, 200, data)
        card = data["items"][0]
        self.assertEqual(card["public_mbti"], "INTP")
        self.assertEqual(card["public_tags"], ["写作", "摄影"])
        self.assertEqual(card["public_intro"], {"src": "https://oss.banghua.xin/audio/voice.mp3", "duration": 16})
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.client.response_hook.call_args.args[1].raw, "")
        for override in (
            {"audio_status": "审核中"}, {"audio_status": None}, {"audio_review_status": "已拒绝"},
            {"audio_private": 1}, {"audio_duration": "0"}, {"audio": "https://elsewhere.invalid/audio/hidden.mp3"},
            {"audio": "audio/../hidden.mp3"}, {"audio": "audio/hidden.html"},
        ):
            self.replies.append([{**row, **override}])
            data, status = self.dispatch("/api/profile/user?uid=73")
            self.assertEqual(status, 200, data)
            self.assertNotIn("public_intro", data["items"][0])
            self.assertNotIn(".mp3", str(data))
        without_review = {k: v for k, v in row.items() if k != "audio_status"}
        self.replies.append([{**without_review, "tag_status": "审核中", "mbti": "UNKNOWN"}])
        data, status = self.dispatch("/api/profile/user?uid=73")
        self.assertEqual(status, 200)
        self.assertNotIn("public_", str(data))

    def test_account_wrappers_cannot_override_the_owner_or_insert_a_foreign_child(self):
        other = {"id": "90", "nickname": "外部资料", "audio": "audio/foreign.mp3"}
        self.replies.extend([
            {"uid": "90", "data": {"id": "42", "nickname": "不可信"}},
            {"id": "42", "nickname": "当前资料", "user": other},
            {"user_id": "90", "json_obj": {"id": "6", "status": "已通过", "album": "images/foreign.jpg"}},
            {"uid": "90", "data": other},
        ])
        self.assertEqual(self.dispatch("/api/profile/me")[1], 503)
        self.assertEqual(self.session.nickname, "原名")
        data, status = self.dispatch("/api/profile/user?uid=42")
        self.assertEqual(status, 200)
        self.assertEqual(data["items"][0]["nickname"], "当前资料")
        self.assertNotIn("外部资料", str(data))
        for tool in ("album", "intro"):
            data, status = self.dispatch("/api/profile/" + tool)
            self.assertEqual(status, 503)
            self.assertNotIn("foreign", str(data))

    def test_visitor_sees_only_the_matching_profiles_explicit_public_album(self):
        row = {"uid": "27", "nickname": "夏至", "album_anonymity": 0,
               "album": "images/one.jpg,images/two.jpg", "audio": "audio/not-public.mp3",
               "phone": "private-number", "token": "private-token"}
        result = _parse_result(200, json.dumps([{"uid": "42", "nickname": "其他账号"}, row]), {})
        data, status = profile_service.public_profile(result, "27")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["nickname"], "夏至")
        self.assertEqual(data["items"][0]["public_photos"],
                         ["https://oss.banghua.xin/images/one.jpg", "https://oss.banghua.xin/images/two.jpg"])
        for private in ("private-", "audio/", "其他账号"):
            self.assertNotIn(private, str(data))
        self.assertEqual(profile_service.public_profile(result, "44")[1], 503)
        for restricted in (
            {"album_anonymity": None}, {"album_anonymity": "1"}, {"album_status": "审核中"},
            {"album_status": "未知"}, {"album": {"private": 1, "photos": ["images/one.jpg"]}},
            {"album": [{"status": "已拒绝", "url": "images/one.jpg"}]},
            {"album": [{"uid": "99", "url": "images/one.jpg"}]},
        ):
            response = _parse_result(200, json.dumps({**row, **restricted}), {})
            data, status = profile_service.public_profile(response, "27")
            self.assertEqual(status, 200)
            self.assertNotIn("public_photos", data["items"][0])
            self.assertNotIn("images/one.jpg", str(data))

    def test_no_first_row_fallback_or_mutation_on_ambiguous_identity(self):
        for row in ({"id": "8"}, {"id": "42", "uid": "99"}, {"id": "42", "ok": False}, {}):
            result = {**row, "nickname": "别人的资料", "token": "foreign"}
            self.replies.append(result)
            data, status = profile_service.read_me(self.user)
            self.assertEqual(status, 503)
            self.assertNotIn("user", data)
            self.assertIsNone(bff_server._enrich_session_profile(
                self.user, _parse_result(200, json.dumps(result), {})
            ))
            self.assertEqual(self.session.uid, "42")
            self.assertEqual(self.session.nickname, "原名")
            self.assertEqual(self.session.token, "session-token")

    def test_response_hook_only_observes_status_not_active_profile_or_media_payload(self):
        hook = Mock()
        self.client.response_hook = hook
        self.replies.append({"id": "42", "nickname": "夏至", "token": "never-archive",
                             "album": "pending-photo", "audio": "pending-sound"})
        data, status = profile_service.read_me(self.user)
        self.assertEqual(status, 200)
        self.assertEqual(data["user"]["nickname"], "夏至")
        hook.assert_called_once()
        meta, observed = hook.call_args.args
        self.assertEqual(observed.status, 200)
        self.assertFalse(observed.raw)
        self.assertIsNone(observed.data)
        self.assertNotIn("never-archive", repr((meta, observed)))

    def test_portrait_formdata_named_jpeg_reencoded_masked_and_reread(self):
        upload = {"file": ("phone-private.png", image_bytes(), "image/png")}
        self.replies.append({"code": "200", "portrait": "/images/first.jpg"})
        data, status = self.dispatch("/api/profile/avatar", files=upload)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["user"]["avatar"], "https://oss.banghua.xin/images/first.jpg")
        self.assertEqual(self.session.portrait, data["user"]["avatar"])
        fields = parts(self.requests[0])
        self.assertEqual(set(fields), {"userPortrait", "userID", "sign", "type"})
        self.assertEqual(fields["type"].get_payload(decode=True).decode(), "头像设置")
        self.assertEqual(fields["userID"].get_payload(decode=True), b"42")
        image = fields["userPortrait"]
        self.assertEqual(image.get_filename(), "portrait.jpg")
        self.assertEqual(image.get_content_type(), "image/jpeg")
        raw = image.get_payload(decode=True)
        self.assertNotIn(b"private-description", raw)
        with Image.open(BytesIO(raw)) as im:
            self.assertEqual(im.size, (78, 78))
            self.assertEqual(im.getpixel((0, 0)), (255, 255, 255))
        self.replies.extend(["设置成功", {"id": 42, "portrait": "/images/changed.jpg"}])
        data, status = self.dispatch("/api/profile/avatar", files=upload)
        self.assertEqual((status, data.get("confirmed_by")), (200, "profile"))
        self.assertTrue(data["user"]["avatar"].endswith("/changed.jpg"))
        self.assertEqual(len(self.requests), 3)

    def test_portrait_response_requires_a_confirmed_owner_and_media_path(self):
        for result in (
            "待审核", "", {"message": "审核中", "portrait": "/images/future.jpg"},
            {"id": "8", "portrait": "/images/foreign.jpg"},
            {"code": 200, "result": False, "portrait": "/images/future.jpg"},
            {"code": 200, "data": {"success": False}, "portrait": "/images/future.jpg"},
            {"portrait": "https://unknown.invalid/avatar.jpg"}, {"portrait": "not a URL"},
        ):
            self.replies.append(result)
            data, status = profile_service.change_portrait(
                self.user, UploadPart("name.png", "image/png", image_bytes())
            )
            self.assertEqual(status, 202, data)
            self.assertFalse(data["ok"])
            self.assertEqual(self.session.portrait, "/images/original.jpg")
        self.assertEqual(len(self.requests), 8)

    def test_malformed_uploads_and_concurrent_edits_do_not_reach_provider(self):
        for files in (
            {"file": ("picture.png", b"bad input", "image/png")},
            {"file": ("picture.png", image_bytes((24, 32)), "image/png")},
            {"extra": ("unexpected.png", image_bytes(), "image/png")},
            {"file": ("picture.png", image_bytes(), "image/png"), "uid": (None, "9")},
        ):
            data, status = self.dispatch("/api/profile/avatar", files=files)
            self.assertIn(status, (400, 413, 415), data)
            self.assertFalse(data["ok"])
        self.redis.lock.return_value.acquire.return_value = False
        data, status = self.dispatch("/api/profile/nick", json_data={"name": "另一个名字"})
        self.assertEqual((status, data.get("code")), (409, "DECISION_IN_PROGRESS"))
        self.assertFalse(self.requests)

    def test_image_file_boundaries_and_no_user_filenames(self):
        for name in ("../outside.png", "x\r\n.png", "file.jpg.1", "dir/name.jpg"):
            with self.assertRaises(ValueError):
                MultipartBytes(name, b"contents")
        for part in (
            UploadPart("x.jpg", "image/jpeg", b""),
            UploadPart("x.png", "image/png", b"x" * (profile_images.MAX_FILE_BYTES + 1)),
            UploadPart("x.png", "image/png", image_bytes((8193, 32))),
            UploadPart("x.gif", "image/gif", image_bytes(fmt="GIF")),
        ):
            with self.assertRaises(profile_images.ImageInputError):
                profile_images.prepare_jpeg(part, portrait=True)
        large = UploadPart("x.png", "image/png", image_bytes((2016, 960)))
        for crop, expected in ((True, (768, 768)), (False, (1920, 914))):
            result = profile_images.prepare_jpeg(large, portrait=crop)
            with Image.open(BytesIO(result)) as image:
                self.assertEqual(image.format, "JPEG")
                self.assertEqual(image.size, expected)

    def test_privacy_partial_read_ignores_foreign_unknown_fields_and_checks_expiry(self):
        self.replies.extend([{"allowfriend": 2, "allowstatus": "maybe", "unused": 1},
                             {"uid": 77, "hide_online": "0"}, {"id": "42", "nickname": "小溪"}])
        data, status = self.dispatch("/api/profile/privacy")
        self.assertEqual(status, 200, data)
        self.assertTrue(data["partial"])
        self.assertEqual(data["settings"], {"allowfriend": "2"})
        self.assertIn("hide_online", data["locked"])
        self.assertNotIn("allowfriend", data["locked"])
        update = {"field": "hide_online", "value": "1", "previous": "0"}
        self.session.svip = str(int(time.time()) - 1)
        self.assertEqual(profile_privacy.update(self.user, update)[1], 403)
        self.assertEqual(len(self.requests), 3)

    def test_privacy_toggle_rechecks_state_and_does_not_flip_on_retry(self):
        self.session.vip = str(int(time.time()) + 1200)
        self.replies.extend([
            {"json": '{"hide_online":"0"}'}, httpx.ReadTimeout("uncertain"), {"hide_online": 1},
            {"hide_online": 1},
        ])
        update = {"field": "hide_online", "previous": "0", "value": "1", "uid": "8"}
        data, status = self.dispatch("/api/profile/privacy", json_data=update)
        self.assertEqual((status, data.get("value")), (200, "1"))
        data, status = self.dispatch("/api/profile/privacy", json_data=update)
        self.assertTrue(data["unchanged"])
        self.assertEqual([r.url.params["do"] for r in self.requests],
                         ["getAllow", "setAllow", "getAllow", "getAllow"])
        self.assertEqual(body(self.requests[1]), {"type": "hide_online", "uid": "42"})

    def test_friend_privacy_has_four_positions_rejects_stale_edits_and_unknown_fields(self):
        update = {"field": "allowfriend", "previous": "1", "value": "3"}
        self.replies.extend([{"allowfriend": "2"}, {"allowfriend": 1}, "设置成功", {"allowfriend": "3"}])
        self.assertEqual(profile_privacy.update(self.user, update)[1], 409)
        self.assertEqual(profile_privacy.update(self.user, update)[1], 200)
        self.assertEqual(len(self.requests), 4)
        self.assertEqual(body(self.requests[2]), {"type": "friend", "userid": "42", "position": "3"})
        self.assertEqual(self.requests[2].url.params["do"], "setprivatesetting")
        for key, value in (("allowfriend", "4"), ("allowgroup", True), ("unknown", "1")):
            self.assertEqual(profile_privacy.update(self.user, {**update, "field": key, "value": value})[1], 400)
        self.assertEqual(len(self.requests), 4)

    def test_no_media_mutations_without_an_authenticated_owner(self):
        for route, kwargs in (
            ("album", {"files": {"file": ("x.png", image_bytes(), "image/png")}}),
            ("avatar", {"files": {"file": ("x.png", image_bytes(), "image/png")}}),
            ("tags", {"files": {"file": ("x.png", image_bytes(), "image/png")}}),
            ("privacy", {"json_data": {"previous": "0", "value": "1", "field": "hide_online"}}),
            ("intro/remove", {"json_data": {"confirm": True}}),
        ):
            data, status = self.dispatch("/api/profile/" + route, authenticated=False, **kwargs)
            self.assertEqual(status, 401, data)
        self.assertFalse(self.requests)
        self.redis.lock.assert_not_called()

    def test_album_stages_cropped_images_only_once_then_requests_review(self):
        frames = [
            ("file", ("private-a.png", image_bytes(), "image/png")),
            ("file", ("private-b.png", image_bytes((125, 100)), "image/png")),
        ]
        self.replies.extend([False, {"code": 200, "message": "提交成功"}])
        self.user.app.im = Mock()
        with patch("bbw_web.flash_photo.upload_image", side_effect=[
            {"path": "images/a.jpg"}, {"path": "images/b.jpg"},
        ]) as upload:
            data, status = self.dispatch("/api/profile/album", files=frames)
            self.assertEqual(status, 200, data)
            self.assertTrue(data["submitted"])
            self.assertEqual(upload.call_count, 2)
            for call in upload.call_args_list:
                img = Image.open(BytesIO(call.args[1]))
                self.assertEqual(img.width, img.height)
                self.assertNotIn("private", str(img.info))
        self.assertEqual([r.url.params["do"] for r in self.requests], ["getUserAlbum", "applyUserAlbum"])
        self.assertEqual(body(self.requests[1]), {"album": "images/a.jpg,images/b.jpg"})
        self.assertNotIn("images/", str(data))

    def test_hidden_tenth_photo_cannot_be_deleted_by_a_nine_photo_revision(self):
        photos = [f"images/{n}.jpg" for n in range(10)]
        record = {"id": 9, "uid": "42", "status": "已通过"}
        self.replies.extend([{**record, "album": photos[:9]}, {**record, "album": photos}])
        initial, status = self.dispatch("/api/profile/album")
        self.assertEqual(status, 200)
        data, status = self.dispatch("/api/profile/album/remove", json_data={
            "confirm": True, "revision": initial["revision"],
        })
        self.assertEqual((status, data["code"]), (409, "ALBUM_TOO_LARGE"))
        self.assertEqual([req.url.params["do"] for req in self.requests], ["getUserAlbum"] * 2)

    def test_literals_and_explicit_clear_are_distinct_from_missing_profile_fields(self):
        for value in ("0", "null", "none", "undefined", "普通文字", ""):
            self.replies.append({"uid": "42", "signature": value, "description": "stale"})
            data, status = self.dispatch("/api/profile/me")
            self.assertEqual((status, data["user"]["signature"]), (200, value))
        self.replies.append({"uid": "42", "description": "0"})
        data, status = self.dispatch("/api/profile/reset", json_data={
            "type": "签名设置", "previous": "0", "value": "0",
        })
        self.assertEqual((status, data["changed"]), (200, False))
        self.assertFalse(any(r.url.params["do"] == "resetNew" for r in self.requests))

    def test_album_rechecks_identity_and_revision_before_removal(self):
        original = {"id": 9, "uid": "42", "album": "images/a.jpg,images/b.jpg", "status": "已通过"}
        self.replies.extend([{**original, "uid": "11"}, original])
        self.assertEqual(self.dispatch("/api/profile/album")[1], 503)
        data, status = self.dispatch("/api/profile/album")
        self.assertEqual(status, 200, data)
        self.assertEqual(len(data["photos"]), 2)
        self.assertFalse(data["can_apply"])
        remove = "/api/profile/album/remove"
        payload = {"confirm": True, "revision": data["revision"], "album_id": 77}
        self.assertEqual(self.dispatch(remove, json_data={"revision": data["revision"]})[1], 400)
        self.replies.extend([{**original, "id": "16"}, original, httpx.ReadTimeout("unknown"), False])
        self.assertEqual(self.dispatch(remove, json_data=payload)[1], 409)
        data, status = self.dispatch(remove, json_data=payload)
        self.assertEqual((status, data["photos"]), (200, []))
        writes = [r for r in self.requests if r.url.params["do"] == "cancelUserAlbum"]
        self.assertEqual(len(writes), 1)
        self.assertEqual(body(writes[0]), {"album_id": "9"})

    def test_photo_failure_before_review_cleans_only_new_partial_uploads(self):
        self.user.app.im = Mock()
        frames = [("file", ("a.png", image_bytes(), "image/png")),
                  ("file", ("b.png", image_bytes((120, 110)), "image/png"))]
        self.replies.extend([False, False, False, ""])
        with patch("bbw_web.flash_photo.upload_image", side_effect=[
            {"path": "images/new.jpg"}, OSError("down"), {"path": "images/unknown.jpg"},
        ]) as upload, patch("bbw_web.flash_photo.delete_image") as discard:
            bad = [frames[0], ("file", ("bad.png", b"wrong type", "image/png"))]
            self.assertEqual(self.dispatch("/api/profile/album", files=bad)[1], 415)
            upload.assert_not_called()
            self.assertEqual(self.dispatch("/api/profile/album", files=frames)[1], 503)
            discard.assert_called_once_with(self.user.app.im, "images/new.jpg")
            data, status = self.dispatch("/api/profile/album", files=frames[:1])
            self.assertEqual(status, 202, data)
            self.assertEqual(discard.call_count, 1)

    def test_provider_gateway_ambiguity_does_not_discard_an_album_being_reviewed(self):
        self.user.app.im = Mock()
        frame = [("file", ("a.png", image_bytes(), "image/png"))]
        with patch("bbw_web.flash_photo.upload_image", return_value={"path": "images/new.jpg"}), \
                patch("bbw_web.flash_photo.delete_image") as discard:
            for reply in ({"code": 200, "success": True, "message": "已提交审核，如审核失败请修改后重试"},
                          {"code": 500, "message": "网络失败"},
                          httpx.Response(202, json={"code": 403}),
                          httpx.Response(403, json=True),
                          httpx.Response(403, json="已提交审核"),
                          httpx.Response(403, json=["pending"]),
                          {"code": 403, "queued": True},
                          {"code": 403, "error": "pending"},
                          {"code": 403, "reason": "queued"},
                          {"code": 403, "accepted": True},
                          {"code": 403, "status": "PROCESSING"},
                          {"code": 403, "status": 202},
                          {"code": 403, "message": "处理中"},
                          httpx.Response(500, json={"code": 500, "message": "失败"})):
                self.replies.extend([False, reply])
                data, status = self.dispatch("/api/profile/album", files=frame)
                self.assertEqual(status, 202, data)
                self.assertTrue(data["pending"])
                discard.assert_not_called()

    def test_personal_tags_must_come_from_provider_and_require_evidence(self):
        available = [{"tag": "摄影", "award": "15"}, {"tag": "旅行", "description": "旅行照片"}]
        mine = [{"uid": "42", "tag": "摄影", "status": "已通过", "pictures": "private-proof"}]
        self.user.app.im = Mock()
        self.replies.extend([available, mine] * 4 + ["申请成功"])
        data, status = self.dispatch("/api/profile/tags")
        self.assertEqual(status, 200, data)
        self.assertFalse(data["items"][0]["can_apply"])
        self.assertNotIn("private-proof", str(data))
        self.assertTrue(data["items"][1]["can_apply"])
        with patch("bbw_web.flash_photo.upload_image", return_value={"path": "images/proof.jpg"}) as upload:
            for tag, expected in (("摄影", 409), ("随意添加", 409), ("旅行", 200)):
                files = {"tag": (None, tag), "file": ("example.png", image_bytes(), "image/png")}
                data, status = self.dispatch("/api/profile/tags", files=files)
                self.assertEqual(status, expected, (data, tag))
            upload.assert_called_once()
            img = Image.open(BytesIO(upload.call_args.args[1]))
            self.assertEqual(img.size, (115, 78))
        self.assertEqual(self.requests[-1].url.params["do"], "applyMyUserTag")
        self.assertEqual(body(self.requests[-1]), {"tag": "旅行", "pictures": "images/proof.jpg"})

    @staticmethod
    def silent_take(seconds):
        import wave
        buf = BytesIO()
        with wave.open(buf, "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(16000)
            output.writeframes(b"\0\0" * (seconds * 16000))
        return {"file": ("mic.wav", buf.getvalue(), "audio/wav")}

    def test_voice_intro_is_separate_from_chat_and_duration_is_measured(self):
        import shutil
        if not shutil.which("ffmpeg"):
            self.skipTest("FFmpeg is required for local recording conversion")
        self.user.app.im = Mock()
        empty = {"id": 42, "audio": ""}
        self.replies.extend([False, empty] * 3 + ["设置成功"])
        with patch("bbw_web.flash_photo.upload_voice_intro", return_value="audio/test.mp3") as upload:
            for seconds, expected in ((2, 400), (61, 400), (6, 200)):
                data, status = self.dispatch("/api/profile/intro", files=self.silent_take(seconds))
                self.assertEqual(status, expected, data)
            upload.assert_called_once()
            self.assertTrue(upload.call_args.args[1].startswith(b"ID3"))
        self.assertEqual(self.requests[-1].url.params["do"], "resetAudio")
        self.assertEqual(body(self.requests[-1]), {"audio": "audio/test.mp3", "audio_duration": "6"})

    def test_intro_does_not_remove_someone_elses_recording_or_a_stale_take(self):
        pending = {"uid": "42", "id": "12", "audio": "audio/test.mp3", "audio_duration": 6}
        self.replies.extend([{**pending, "uid": 11}, pending, {**pending, "audio": "audio/new.mp3"},
                             pending, "设置成功", False, {"id": 42, "audio": ""}])
        self.assertEqual(self.dispatch("/api/profile/intro")[1], 503)
        data, status = self.dispatch("/api/profile/intro")
        self.assertEqual((status, data["status"]), (200, "审核中"))
        payload = {"confirm": True, "revision": data["revision"]}
        self.assertEqual(self.dispatch("/api/profile/intro/remove", json_data=payload)[1], 409)
        self.assertEqual(self.dispatch("/api/profile/intro/remove", json_data=payload)[1], 200)
        self.assertEqual(parse_qs(self.requests[-3].content.decode(), keep_blank_values=True),
                         {"audio": [""], "audio_duration": [""]})

    def test_privacy_extra_flags_read_back_explicitly_and_do_not_depend_on_vip(self):
        for field, endpoint, request_field in (
            ("noti_content_hide", "SetNotiContentHide", "noti_content_hide"),
            ("album_anonymity", "setUserAlbumAnonymity", "check"),
        ):
            self.replies.extend([{"id": 42, field: "0"}, "", {"id": 42, field: "1"}])
            data, status = self.dispatch("/api/profile/privacy", json_data={
                "field": field, "previous": "0", "value": "1",
            })
            self.assertEqual(status, 200, data)
            self.assertEqual(self.requests[-2].url.params["do"], endpoint)
            self.assertEqual(body(self.requests[-2]), {request_field: "1"})

    def test_personality_result_and_feedback_have_no_raw_profile_data(self):
        self.replies.extend([{"code": 200, "message": "INTP", "extra": "性格介绍", "other": "private"},
                             "反馈成功"])
        data, status = self.dispatch("/api/profile/personality")
        self.assertEqual((status, data.get("type")), (200, "INTP"))
        self.assertNotIn("private", str(data))
        data, status = self.dispatch("/api/profile/feedback", json_data={"content": "希望增加字号设置", "userID": "5"})
        self.assertEqual(status, 200, data)
        self.assertEqual(self.requests[-1].url.params["do"], "feedback")
        self.assertEqual(body(self.requests[-1])["userID"], "42")
        self.assertEqual(body(self.requests[-1])["content"], "希望增加字号设置")
        self.assertNotIn("希望增加字号设置", str(data))


class PublicMomentProviderCase(OwnerProviderCase):
    def setUp(self):
        super().setUp()
        self.user.app.social = SocialAPI(self.client)
        self.user.app.im = Mock()
        self.session.rp_verify_time = "1650000000"

    def files(self, *images, **overrides):
        data = {"text": "午后", "topic": "天气", "kind": "image", "visibility_scope": "公开",
                "comment_mode": "open", "confirm_public": "yes", **overrides}
        parts = [(key, (None, value)) for key, value in data.items() if value is not None]
        if not images:
            images = (image_bytes(),)
        return parts + [("file", ("private-file.dat", value, "application/octet-stream")) for value in images]

    def test_comment_page_only_exposes_trusted_feed_hints_and_keeps_explicit_false(self):
        path = "/api/moments/comments?postid=701&author_id=72&hide_comment=1&page=3"
        row = {"id": "201", "author_id": "42", "content": "留在这里", "has_more": True, "next_page": 88}
        for hints, expected in (
            ({"has_more": True, "next_page": 6}, {"has_more": True, "next_page": 6}),
            ({"data": {"pagination": {"hasMore": "1", "nextPage": "5"}}}, {"has_more": True, "next_page": 5}),
            ({"pagination": {"has_more": 1}}, {"has_more": True}),
            ({"has_more": "false", "next_page": 7}, {"has_more": False}),
            ({"next_page": ""}, {"has_more": False}),
            ({"total": 9999, "count": 987}, {}),
            ({"next_page": 7, "pagination": {"next_page": 5}}, {"has_more": False, "pagination_invalid": True}),
        ):
            with self.subTest(hints=hints):
                self.replies.append({"code": 200, "list": [row], **hints})
                data, status = self.dispatch(path)
                self.assertEqual((status, data["ok"], data["count"]), (200, True, 1))
                self.assertTrue(data["items"][0]["is_self"])
                self.assertEqual({k: data[k] for k in ("has_more", "next_page", "pagination_invalid", "total")
                                  if k in data}, expected)
                self.assertEqual(body(self.requests[-1])["pageIndex"], "3")
                self.assertEqual(body(self.requests[-1])["hide_comment"], "1")

    def test_invalid_comment_pages_cannot_advance_or_reach_the_provider(self):
        path = "/api/moments/comments?postid=701&author_id=72&page="
        for page in ("-1", "0", "2.5", "false", "100001", "001", "1e2"):
            with self.subTest(page=page):
                self.assertEqual(self.dispatch(path + page)[1], 400)
        self.assertEqual(self.requests, [])
        for cursor in (1, 2, "0", True, [3], 3.5, "0x10", "1e2", 100001):
            with self.subTest(cursor=cursor):
                self.replies.append({"code": 200, "list": [], "has_more": True, "next_page": cursor})
                data, status = self.dispatch(path + "2")
                self.assertEqual((status, data["has_more"], data["pagination_invalid"]), (200, False, True))
                self.assertNotIn("next_page", data)

    def test_public_photo_moment_verified_once_and_never_reported_live(self):
        self.replies.append({"code": 200, "message": "已提交审核，请稍等！"})
        images = [image_bytes(), image_bytes((125, 111))]
        text = "雨" * 2000
        with patch("bbw_web.flash_photo.upload_image", side_effect=[
            {"path": "images/one.jpg"}, {"path": "images/two.jpg"},
        ]) as upload:
            data, status = self.dispatch(moment_publish.PATH, files=self.files(
                *images, text=text, comment_mode="private",
            ))
        self.assertEqual((status, data), (200, {"ok": True, "outcome": "review", "submitted": True}))
        self.assertEqual(upload.call_count, 2)
        self.assertEqual(Image.open(BytesIO(upload.call_args_list[0].args[1])).size, (115, 78))
        self.assertNotIn(b"private-description", upload.call_args_list[0].args[1])
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0].url.params["do"], "fabutiezi1")
        form = body(self.requests[0])
        self.assertEqual(form["authid"], "42")
        self.assertEqual(form["postpicture"], "images/one.jpg,images/two.jpg")
        self.assertEqual(form["posttext"], text)
        self.assertEqual(form["visibility_scope"], "公开")
        self.assertEqual(form["platename"], "动态")
        self.assertEqual(json.loads(form["topicLists"]), [{"topic": "天气"}])
        self.assertEqual((form["hide_comment"], form["comment_forbid"]), ("1", "0"))
        self.assertNotIn("postvideo", form)
        self.redis.lock.assert_called_with("test:decision:web-owner:moment:media", timeout=180, thread_local=False)

    def test_media_never_sends_a_nonpublic_post_or_accepts_paths_or_foreign_id(self):
        with patch("bbw_web.flash_photo.upload_image") as upload:
            for fields in (
                {"visibility_scope": "仅自己可见"}, {"visibility_scope": "仅好友可见"},
                {"visibility_scope": "好友及粉丝可见"}, {"visibility_scope": None}, {"confirm_public": None},
                {"uid": "999"}, {"cover": "images/x.jpg"}, {"media_asset_ids": "1234"},
                {"postvideo": "https://xbly.test/not-a-file"}, {"plate": "招募令"},
                {"postpicture": "images/x.jpg"}, {"text": ""}, {"text": "雪" * 2001}, {"topic": "晴" * 41},
                {"kind": "external"}, {"comment_mode": "unknown"}, {"post_bg": "paid"},
            ):
                with self.subTest(fields=list(fields)):
                    data, status = self.dispatch(moment_publish.PATH, files=self.files(**fields))
                    self.assertEqual(status, 400, data)
            for parts in (self.files(image_bytes(), image_bytes()), self.files(*[b"invalid"] * 10),
                          self.files(image_bytes(), b"not an image"), self.files(b"broken", kind="video"),
                          self.files(image_bytes(), image_bytes(), kind="video"),
                          [*self.files(), ("visibility_scope", (None, "公开"))]):
                self.assertIn(self.dispatch(moment_publish.PATH, files=parts)[1], {400, 415})
            self.assertEqual(self.dispatch(moment_publish.PATH, files=self.files(), authenticated=False)[1], 401)
            self.session.phone = ""
            self.assertEqual(self.dispatch(moment_publish.PATH, files=self.files())[1], 403)
            self.session.phone = "13000000000"
            self.session.rp_verify_time = "0"
            self.assertEqual(self.dispatch(moment_publish.PATH, files=self.files())[1], 403)
            self.redis.lock.return_value.acquire.return_value = False
            self.assertEqual(self.dispatch(moment_publish.PATH, files=self.files())[1], 409)
            upload.assert_not_called()
        self.assertFalse(self.requests)

    def test_text_publication_requires_positive_non_conflicting_receipt(self):
        for response, status, outcome in (
            ({"code": 200, "success": False, "message": "发布失败"}, 409, "not_submitted"),
            ({"code": 200, "data": {"ok": False}}, 202, "unknown"),
            ("", 202, "unknown"), (httpx.ReadTimeout("lost"), 202, "unknown"),
            ({"code": 200, "message": "已提交审核"}, 200, "review"),
            (True, 200, "review"),
        ):
            with self.subTest(response=response):
                self.replies.append(response)
                data, actual = self.dispatch("/api/moments/publish", json_data={"text": "动态"})
                self.assertEqual((actual, data["outcome"], data["ok"]), (status, outcome, status == 200))
        self.assertEqual(len(self.requests), 6)

    def test_public_media_partial_upload_and_ambiguous_decision_have_different_cleanup(self):
        with patch("bbw_web.flash_photo.upload_image", side_effect=[
            {"path": "images/new.jpg"}, OSError("down"),
        ]), patch("bbw_web.flash_photo.delete_image") as discard:
            files = self.files(image_bytes(), image_bytes((125, 111)))
            data, status = self.dispatch(moment_publish.PATH, files=files)
            self.assertEqual((status, data["outcome"]), (503, "not_submitted"))
            discard.assert_called_once_with(self.user.app.im, "images/new.jpg")
            self.assertFalse(self.requests)
        with patch("bbw_web.flash_photo.upload_image", return_value={"path": "images/second.jpg"}), \
                patch("bbw_web.flash_photo.delete_image") as discard:
            self.client.reauth_callback = Mock(return_value=True)
            replies = [httpx.ReadTimeout("slow"), httpx.Response(307, headers={"Location": "/no"}), "",
                       {"code": 200, "success": True, "message": "已提交审核，如审核失败请修改后重试"},
                       {"code": 500, "message": "网络失败"}, {"message": "审核结果未知"},
                       httpx.Response(202, json={"code": 403}), httpx.Response(403, json=True),
                       httpx.Response(403, json="已提交审核"), httpx.Response(403, json=["pending"]),
                       {"code": 403, "queued": True},
                       {"code": 403, "error": "pending"},
                       {"code": 403, "reason": "queued"},
                       {"code": 403, "accepted": True}, {"code": 403, "status": "PROCESSING"},
                       {"code": 403, "status": 202}, {"code": 403, "message": "处理中"},
                       {"code": 200, "message": "提交成功", "data": {"ok": False}},
                       {"code": 200, "result": False}, {"code": 200, "json": "false"}]
            for reply in replies:
                self.replies.append(reply)
                data, status = self.dispatch(moment_publish.PATH, files=self.files())
                self.assertEqual((status, data["outcome"]), (202, "unknown"))
                discard.assert_not_called()
                self.assertNotIn("images/", str(data))
            self.assertEqual(len(self.requests), len(replies))
            self.replies.append({"code": "403", "message": "不允许发布"})
            data, status = self.dispatch(moment_publish.PATH, files=self.files())
            self.assertEqual((status, data["outcome"]), (409, "not_submitted"))
            discard.assert_called_once_with(self.user.app.im, "images/second.jpg")
            self.client.reauth_callback.assert_not_called()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "local video tools unavailable")
    def test_local_mp4_is_probed_encoded_and_published_with_sanitized_cover(self):
        def generate(duration):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "original.mp4"
                subprocess.run([
                    "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                    "-i", f"color=c=skyblue:s=144x248:r=5:d={duration}", "-metadata", "title=private-original",
                    "-threads", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
                ], check=True, timeout=10)
                return path.read_bytes()

        with patch("bbw_web.flash_photo.upload_moment_video", return_value="video/new.mp4") as video, \
                patch("bbw_web.flash_photo.upload_image", return_value={"path": "images/cover.jpg"}) as cover:
            for duration in (0.4, 61):
                rejected = self.files(generate(duration), kind="video")
                self.assertEqual(self.dispatch(moment_publish.PATH, files=rejected)[1], 400)
            video.assert_not_called()
            cover.assert_not_called()
            raw = generate(2)
            self.assertIn(b"private-original", raw)
            self.replies.append("发布成功，等待审核！")
            data, status = self.dispatch(
                moment_publish.PATH, files=self.files(raw, kind="video", comment_mode="closed"),
            )
            self.assertEqual(status, 200, data)
            self.assertEqual(data["outcome"], "review")
            video.assert_called_once()
            cover.assert_called_once()
            mp4 = video.call_args.args[1]
            self.assertNotIn(b"private-original", mp4)
            self.assertEqual(mp4[4:8], b"ftyp")
            self.assertEqual(Image.open(BytesIO(cover.call_args.args[1])).size, (144, 248))
            fields = body(self.requests[-1])
            self.assertNotIn("postpicture", fields)
            for name, value in {"width": "144", "height": "248", "duration": "2", "comment_forbid": "1",
                                "postvideo": "video/new.mp4", "cover": "images/cover.jpg"}.items():
                self.assertEqual(fields[name], value)

    def test_video_tools_unavailable_fail_before_upload_and_text_stays_separate(self):
        with patch.object(moment_clip.shutil, "which", return_value=None), \
                patch("bbw_web.flash_photo.upload_moment_video") as video:
            data, status = self.dispatch(moment_publish.PATH, files=self.files(
                b"\x00" * 4 + b"ftyp" + b"x" * 40, kind="video",
            ))
            self.assertEqual((status, data["outcome"]), (503, "not_submitted"))
            video.assert_not_called()
        data, status = self.dispatch("/api/moments/publish", json_data={
            "text": "不可使用私有资源", "media_asset_ids": ["1"],
        })
        self.assertEqual(status, 409)
        self.assertEqual(data["code"], "APK_TEXT_MOMENT_ONLY")
        self.replies.append({"code": 200, "message": "成功"})
        data, status = self.dispatch("/api/moments/publish", json_data={
            "text": "普通文字", "visibility_scope": "仅自己可见",
        })
        self.assertEqual(status, 200, data)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(body(self.requests[0])["visibility_scope"], "仅自己可见")
        self.assertNotIn("postpicture", body(self.requests[0]))


if __name__ == "__main__":
    unittest.main()
