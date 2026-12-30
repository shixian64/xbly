"""End-to-end, offline coverage of view receipts and cross-session reward claims."""

import json
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import httpx
from starlette.requests import Request

from bbw_protocol.app import BeibeiwuApp
from bbw_protocol.client import ApiResult
from bbw_protocol.session import Session
from bbw_web import api, bff_server
from bbw_web.moment_rewards import MomentRewards
from bbw_web.persistence import RuntimePersistence, UserIdentity
from bbw_web.store import SessionStore, WebUser

TASK = {"id": "6", "name": "观看动态100条", "num": 100, "progress": 100, "content": "匹配卡一张"}
CLAIMED = dict(TASK, available="已领取")
VIEW = "luntanStatistic"
LIST = "createHotActivityList"
CLAIM = "receiveHotActivityList"


class _Redis:
    def __init__(self):
        self.values = {}
        self.mutex = threading.Lock()
        self.lock = Mock()

    def set(self, key, value, *, nx=False, xx=False, ex=None, keepttl=False):
        with self.mutex:
            if (nx and key in self.values) or (xx and key not in self.values):
                return None
            if not (ex or keepttl):
                raise ValueError("all keys must expire")
            self.values[key] = value
            return True

    def get(self, key):
        return self.values.get(key)

    def mget(self, keys):
        return [self.get(key) for key in keys]

    def eval(self, _script, _numkeys, key, *args):
        if _numkeys == 3:
            current, other, token, ttl = args
            with self.mutex:
                if key in self.values:
                    return 2 if self.values[key] == b"claimed" else 0
                if any(self.get(k) not in (None, b"v2:confirmed") for k in (current, other)):
                    return 0
                self.values[key] = self.values[current] = token
                return 1
        if _numkeys == 2:
            current, token = args
            with self.mutex:
                if (self.get(key), self.get(current)) != (token, token):
                    return 0
                self.values[key], self.values[current] = b"claimed", b"v2:confirmed"
                return 1
        hint = self.get(key)
        if hint == "idle":
            return 0
        if hint and hint > 1:
            self.values[key] -= 1
            return 0
        return 1


class _Persistence(RuntimePersistence):
    def __init__(self):
        self.identity = UserIdentity(uuid.uuid4(), uuid.uuid4(), "42", moment_view_task_enabled=True)
        self.require_identity = Mock(return_value=self.identity)
        self.revoke_non_provider_session = Mock(return_value=False)
        self.rate_limit = Mock(return_value=True)
        self.capture_product_response = Mock(return_value=True)
        self.settings = SimpleNamespace(redis_prefix="reward-test")
        self.redis = _Redis()


class MomentRewardTests(unittest.TestCase):
    def setUp(self):
        self.db = _Persistence()
        self.app = BeibeiwuApp(Session(uid="42", token="test"))
        self.addCleanup(self.app.client.close)
        self.app.client.request = Mock(side_effect=self.provider)
        self.user = WebUser(web_sid="test-session", app=self.app, native=SimpleNamespace())
        self.store = SessionStore(runtime_provider=SimpleNamespace())
        self.store.put(self.user)
        self.addCleanup(self.store.close)
        self.calls = []
        self.tasks = [TASK]
        self.refreshed = [CLAIMED]
        self.receipt = ApiResult(True, 200, "OK")
        self.view_result = ApiResult(True, 200, "true", data=True)

    def provider(self, url, body, **options):
        action = parse_qs(urlsplit(url).query)["do"][0]
        self.calls.append((action, body, options))
        if action == VIEW:
            return self.view_result
        if action == CLAIM:
            self.tasks = self.refreshed
            if isinstance(self.receipt, Exception):
                raise self.receipt
            return self.receipt
        if action == LIST:
            if isinstance(self.tasks, Exception):
                raise self.tasks
            return ApiResult(True, 200, "[]", data=self.tasks)
        if action == "haveHotActivityList":
            return ApiResult(True, 200, "[]", data=[dict(TASK, id="hint")])
        raise AssertionError(action)

    def request(self, path="/api/moments/view", *, method="POST", **body):
        state = SimpleNamespace(
            persistence=self.db, settings=SimpleNamespace(trust_proxy_headers=False, upstream_auth_mode="provider-only")
        )
        request = Request({
            "type": "http", "method": method, "scheme": "http", "path": path, "query_string": b"",
            "headers": [(b"host", b"testserver"), (b"content-type", b"application/json"),
                        (b"cookie", f"{bff_server.COOKIE_NAME}=test-session".encode())],
            "client": ("127.0.0.1", 12345), "app": SimpleNamespace(state=state),
        })
        with patch.object(bff_server, "STORE", self.store):
            response = api._legacy_dispatch_sync(request, json.dumps(body).encode() if body else b"")
        self.assertEqual(response.status_code, 200, response.body[:160])
        return json.loads(response.body)

    @property
    def actions(self):
        return [action for action, _, _ in self.calls]

    def test_confirmed_view_checks_authoritative_list_then_claims_and_verifies(self):
        self.assertFalse(self.user.moment_view_task_enabled)  # stale runtime, fresh request wins
        response = self.request(post_id="302", task_id="forged", uid="other", progress=1000)
        self.assertEqual(response["moment_reward"], {"state": "claimed", "id": "6"})
        self.assertEqual(self.actions, [VIEW, LIST, CLAIM, LIST])
        self.assertEqual(self.calls[0][1], {"uid": "42", "type": "pv", "postId": "302"})
        self.assertEqual(self.calls[1][1], {"uid": "42"})
        self.assertEqual(self.calls[2][1], {"id": "6"})
        self.assertIsNotNone(self.calls[1][2]["deadline"])
        self.assertIs(self.calls[1][2]["deadline"], self.calls[2][2]["deadline"])
        self.assertIs(self.calls[1][2]["deadline"], self.calls[3][2]["deadline"])
        self.assertEqual(self.db.require_identity.call_count, 2)
        self.assertFalse(self.calls[2][2]["_allow_reauth"])
        self.assertFalse(self.calls[2][2]["follow_redirects"])

    def test_permission_and_current_session_cannot_be_forged(self):
        self.user.moment_view_task_enabled = True
        self.db.require_identity.return_value = replace(self.db.identity, moment_view_task_enabled=False)
        result = self.request(post_id="302", assist_task=True, moment_view_task_enabled=True, auto_receive=True)
        self.assertNotIn("moment_reward", result)
        self.assertEqual(self.actions, [VIEW])
        self.assertFalse(self.db.redis.values)
        # Turning the automatic feature off does not prevent manual collection.
        self.assertEqual(self.request("/api/tasks/receive", id="6")["outcome"], "claimed")
        self.assertEqual(self.actions, [VIEW, LIST, CLAIM, LIST])

    def test_revoke_logout_rebind_or_midnight_during_the_read_blocks_claim(self):
        start = self.db.identity
        for current in (None, replace(start, moment_view_task_enabled=False),
                        replace(start, external_account_id=uuid.uuid4()), replace(start, user_id=uuid.uuid4()),
                        replace(start, upstream_uid="91"), replace(start, auth_source="web-local")):
            self.db.redis = _Redis()
            self.db.require_identity.side_effect = [start, current]
            self.assertNotIn("moment_reward", self.request(post_id="302"))
        self.db.require_identity.side_effect = None
        self.db.redis = _Redis()
        with patch("bbw_web.moment_rewards.provider_day", side_effect=["today", "today", "tomorrow"]):
            self.assertNotIn("moment_reward", self.request(post_id="303"))
        self.assertNotIn(CLAIM, self.actions)

    def test_unconfirmed_or_uncounted_view_never_contacts_tasks(self):
        results = (
            ApiResult(False, 504, "timeout"), ApiResult(False, 200, "false"),
            ApiResult(True, 200, "{}", data={"counted": False}),
            ApiResult(True, 200, "{}", data={"data": {"counted": "0"}}),
            ApiResult(True, 200, "{}", data={"success": False}),
        )
        for result in results:
            self.view_result = result
            self.assertNotIn("moment_reward", self.request(post_id="302"))
        self.assertEqual(self.actions, [VIEW] * len(results))

    def test_unrelated_inactive_duplicate_or_unproven_tasks_are_never_claimed(self):
        for items in ([], [TASK, TASK], [TASK, dict(TASK, name="每日聊天")], *(
            [dict(TASK, **change)] for change in (
                {"name": "邀请好友观看动态"}, {"name": "浏览动态并点赞"}, {"name": "发布动态"},
                {"name": "聊天30句"}, {"id": "0"}, {"id": "a"*129}, {"id": ""},
                {"progress": "?"}, {"progress": 99, "available": "可领取"}, {"num": 0},
                {"available": "已领取"}, {"state": "已过期"}, {"status": "已结束"},
            )
        )):
            with self.subTest(items=items):
                self.tasks = items
                self.db.redis = _Redis()
                self.calls.clear()
                self.assertNotIn("moment_reward", self.request(post_id="302"))
                self.assertEqual(self.actions, [VIEW, LIST])

    def test_wait_for_actual_views_and_recheck_even_when_progress_stalls(self):
        self.tasks = [dict(TASK, progress=97)]
        for i in range(3):
            self.assertNotIn("moment_reward", self.request(post_id=str(301 + i)))
        self.assertEqual(self.actions, [VIEW, LIST, VIEW, VIEW])
        self.tasks = [dict(TASK, progress=99)]
        self.assertNotIn("moment_reward", self.request(post_id="304"))
        self.tasks = [dict(TASK, name="浏览 动态 100 条")]
        self.assertEqual(self.request(post_id="305")["moment_reward"]["state"], "claimed")
        self.assertNotIn("moment_reward", self.request(post_id="306"))
        self.assertEqual(self.actions.count(VIEW), 6)
        self.assertEqual(self.actions.count(CLAIM), 1)

    def test_unknown_keeps_the_slot_across_refresh_and_manual_click(self):
        self.receipt = TimeoutError()
        self.refreshed = [TASK]
        with self.assertLogs(bff_server.LOGGER, level="WARNING"):
            result = self.request(post_id="302")
        self.assertTrue(result["ok"])
        self.assertEqual(result["moment_reward"], {"id": "6", "state": "unknown"})
        self.assertNotIn("moment_reward", self.request(post_id="303"))
        card, = self.request("/api/tasks", method="GET")["items"]
        self.assertTrue(card["claim_pending"])
        self.assertFalse(card["can_receive"])
        self.assertEqual(self.request("/api/tasks/receive", id="6")["outcome"], "unknown")
        self.tasks = [CLAIMED]
        self.assertEqual(self.request("/api/tasks/receive", id="6")["outcome"], "claimed")
        self.assertEqual(self.actions.count(CLAIM), 1)

    def test_manual_tasks_survive_refresh_and_only_recheck_an_uncertain_claim(self):
        self.db.identity = replace(self.db.identity, moment_view_task_enabled=False)
        self.db.require_identity.return_value = self.db.identity
        for tid, name in (("30", "每日发送30条消息"), ("31", "每日签到")):
            with self.subTest(name=name):
                self.calls.clear()
                task = dict(id=tid, name=name, num=30, progress=30, type="每日任务")
                self.tasks = self.refreshed = [task]
                self.receipt = ApiResult(False, 200, "", kind="empty")
                self.assertEqual(self.request("/api/tasks/receive", id=tid)["outcome"], "unknown")
                card, = self.request("/api/tasks", method="GET")["items"]
                self.assertTrue(card["claim_pending"])
                self.assertFalse(card["can_receive"])
                self.assertFalse(card.get("auto_receive"))
                self.assertEqual(self.request("/api/tasks/receive", id=tid)["outcome"], "unknown")
                self.tasks = [dict(task, available="已领取")]
                self.assertEqual(self.request("/api/tasks/receive", id=tid)["outcome"], "claimed")
                self.assertEqual(self.actions.count(CLAIM), 1)

    def test_manual_claim_must_not_use_another_activitys_receipt(self):
        self.tasks = [dict(id="81", name="每日签到", num=1, progress=1)]
        self.refreshed = [dict(id="81", name="发布动态", available="已领取")]
        result = self.request("/api/tasks/receive", id="81")
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], "unknown")
        self.assertEqual(self.actions.count(CLAIM), 1)

    def test_automatic_guard_refuses_non_browse_tasks_even_with_permission(self):
        guard = MomentRewards(self.db, self.db.identity, lambda: self.db.identity)
        submit = Mock(return_value={"outcome": "claimed", "ok": True})
        for title in ("每日签到", "每日发送30条消息", ""):
            task = {"id": "6", "title": title, "can_receive": True}
            self.assertFalse(guard.claim(self.app, task, submit, automatic=True)["ok"])
        submit.assert_not_called()

    def test_generic_manual_ack_with_no_follow_up_row_is_unconfirmed(self):
        self.tasks = [dict(id="77", name="每日签到", num=1, progress=1)]
        self.receipt = ApiResult(True, 200, "OK")
        self.refreshed = []
        result = self.request("/api/tasks/receive", id="77")
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], "unknown")
        self.assertEqual(self.actions.count(CLAIM), 1)

    def test_generic_ack_without_verification_is_not_a_receipt(self):
        self.refreshed = []
        self.assertEqual(self.request(post_id="302")["moment_reward"]["state"], "unknown")
        self.assertEqual(self.actions.count(CLAIM), 1)

    def test_same_id_for_a_different_task_is_not_a_receipt(self):
        self.refreshed = [dict(CLAIMED, name="发布动态")]
        self.assertEqual(self.request(post_id="302")["moment_reward"]["state"], "unknown")
        self.assertEqual(self.actions.count(CLAIM), 1)

    def test_same_browse_id_with_new_goal_is_not_a_receipt(self):
        self.refreshed = [dict(CLAIMED, name="观看动态200条", num=200)]
        self.assertEqual(self.request(post_id="302")["moment_reward"]["state"], "unknown")
        self.assertEqual(self.actions.count(CLAIM), 1)

    def test_definitive_receipt_beats_stale_list_and_protects_later_click(self):
        self.refreshed = [TASK]
        self.receipt = ApiResult(True, 200, "领取成功")
        self.assertEqual(self.request(post_id="302")["moment_reward"]["state"], "claimed")
        card, = self.request("/api/tasks", method="GET")["items"]
        self.assertTrue(card["is_claimed"])
        self.assertFalse(card["can_receive"])
        self.assertEqual(self.request("/api/tasks/receive", id="6")["outcome"], "claimed")
        self.assertEqual(self.actions.count(CLAIM), 1)

    def test_exhausted_budget_does_not_reserve_or_block_a_manual_claim(self):
        with patch("bbw_web.moment_rewards.RequestDeadline") as deadline:
            deadline.return_value.expired = False
            deadline.return_value.remaining.return_value = 0.1
            self.assertNotIn("moment_reward", self.request(post_id="302"))
        self.assertNotIn(CLAIM, self.actions)
        self.assertEqual(self.request("/api/tasks/receive", id="6")["outcome"], "claimed")
        self.assertEqual(self.actions.count(CLAIM), 1)

    def test_only_one_auto_claim_per_view_even_if_multiple_tasks_are_ready(self):
        self.tasks = [dict(TASK, id="7", name="每日聊天"), TASK, dict(TASK, id="8", name="浏览动态")]
        self.request(post_id="302")
        self.assertEqual([params for action, params, _ in self.calls if action == CLAIM], [{"id": "6"}])
        self.assertEqual(self.actions.count(VIEW), 1)

    def test_task_page_is_read_only_and_red_dot_never_grants_auto_claim(self):
        self.tasks = [dict(TASK, progress=99)]
        item, = self.request("/api/tasks", method="GET")["items"]
        self.assertTrue(item["auto_receive"])
        self.tasks = []
        item, = self.request("/api/tasks", method="GET")["items"]
        self.assertEqual(item["id"], "hint")
        self.assertNotIn("auto_receive", item)
        self.assertNotIn("moment_reward", self.request(post_id="302"))
        self.assertNotIn(CLAIM, self.actions)

    def test_redis_or_task_outage_never_replays_a_view_or_awards_locally(self):
        self.tasks = TimeoutError()
        with self.assertLogs(bff_server.LOGGER, level="WARNING"):
            response = self.request(post_id="302")
        self.assertTrue(response["ok"])
        self.tasks = [TASK]
        with patch.object(self.db.redis, "set", side_effect=ConnectionError()), self.assertLogs(
            bff_server.LOGGER, level="WARNING"
        ):
            self.assertTrue(self.request(post_id="303")["ok"])
        self.assertEqual(self.actions, [VIEW, LIST, VIEW, LIST])

    def test_receipts_follow_the_activity_version_not_the_display_label_or_id_alone(self):
        self.assertEqual(self.request(post_id="302")["moment_reward"]["state"], "claimed")
        self.tasks = [dict(TASK, name="每日浏览 动态 100 条", content="新展示文案")]
        self.assertTrue(self.request("/api/tasks", method="GET")["items"][0]["is_claimed"])
        self.tasks = [dict(TASK, name="观看动态200条", num=200, progress=200)]
        card, = self.request("/api/tasks", method="GET")["items"]
        self.assertTrue(card["can_receive"])
        self.assertFalse(card["is_claimed"])
        self.refreshed = [dict(self.tasks[0], available="已领取")]
        self.assertEqual(self.request("/api/tasks/receive", id="6")["outcome"], "claimed")
        self.tasks = [TASK]
        self.assertTrue(self.request("/api/tasks", method="GET")["items"][0]["is_claimed"])
        self.tasks = [dict(TASK, cycle_id="next")]
        self.assertFalse(self.request("/api/tasks", method="GET")["items"][0]["is_claimed"])
        self.assertEqual(self.actions.count(CLAIM), 2)

    def test_pending_and_unversioned_slots_prevent_another_claim_without_faking_credit(self):
        guard = MomentRewards(self.db, self.db.identity, lambda: self.db.identity)
        self.tasks = [dict(TASK, name="观看动态200条", num=200, progress=200)]
        for key, state in (("claim", b"claimed"), ("claim", b"pending"), ("manual", b"pending"),
                           ("claim", b"v2:pending:previous")):
            with self.subTest(key=key, state=state):
                self.db.redis.values = {f"{guard.prefix}:{key}:6": state}
                card, = self.request("/api/tasks", method="GET")["items"]
                self.assertTrue(card["claim_pending"])
                self.assertFalse(card["is_claimed"] or card["can_receive"])
                self.assertEqual(self.request("/api/tasks/receive", id="6")["outcome"], "unknown")
                self.assertNotIn("moment_reward", self.request(post_id="302"))
        self.assertNotIn(CLAIM, self.actions)

    def test_concurrent_manual_and_automatic_claims_share_one_per_account_and_day(self):
        task = bff_server.N.normalize_task(TASK)
        submit = Mock(return_value={"outcome": "claimed", "ok": True})
        def compete(i):
            guard = MomentRewards(self.db, self.db.identity, lambda: self.db.identity)
            return guard.claim(self.app, task, submit, automatic=bool(i % 2))
        with ThreadPoolExecutor(max_workers=8) as pool:
            responses = list(pool.map(compete, range(32)))
        self.assertEqual(sum(not response.get("duplicate") for response in responses), 1)
        submit.assert_called_once()
        with patch("bbw_web.moment_rewards.provider_day", return_value="tomorrow"):
            compete(1)
        self.db.identity = replace(self.db.identity, user_id=uuid.uuid4())
        compete(1)
        self.assertEqual(submit.call_count, 3)

    def test_real_protocol_cannot_replay_view_or_claim_on_redirect_or_session_expiry(self):
        for status in (307, 308, 401):
            with self.subTest(status=status):
                requests = []
                def respond(req):
                    requests.append(req.method)
                    return httpx.Response(status, headers={"Location": "https://example.invalid/redirect"})
                client = BeibeiwuApp(Session(uid="42", token="test"))
                client.client._http.close()
                with httpx.Client(transport=httpx.MockTransport(respond), follow_redirects=True) as transport:
                    client.client._http = transport
                    client.client.reauth_callback = Mock(return_value=True)
                    client.social.record_post_view("302")
                    client.call(CLAIM, id="6")
                    self.assertEqual(requests, ["POST", "POST"])
                    client.client.reauth_callback.assert_not_called()
