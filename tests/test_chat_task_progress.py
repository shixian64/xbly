"""Daily chat tasks: separate sent counts, provider eligibility and receipts."""
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch
import uuid

from sqlalchemy import create_engine, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from bbw_protocol.client import ApiResult
from bbw_web import bff_server as server
from bbw_web.api import _decision_slot
from bbw_web.normalize import normalize_task
from bbw_web.persistence import RuntimePersistence, UserIdentity


DAILY = {
    "type": "每日任务", "id": "7", "name": "聊天30句", "content": "匹配卡一张",
    "num": "30", "progress": "19", "available": "未完成",
}


def listed(*tasks):
    return ApiResult(True, 200, "[]", data=list(tasks))


class ChatProgressTests(unittest.TestCase):
    def test_daily_sent_message_counter_does_not_apply_to_other_rules(self):
        for name in ("聊天30句", "每日聊天", "和他人聊天30句", "发送 30 条消息", "累计发送30条聊天消息"):
            self.assertTrue(normalize_task(dict(DAILY, name=name))["is_chat_task"], name)
        count = Mock(return_value=30)
        for changes in (
            {"name": "与3个人聊天30句"}, {"name": "聊天30分钟"}, {"name": "回复聊天30句"},
            {"name": "观看动态30条"}, {"name": "完成3次匹配"}, {"type": "每周任务"},
            {"available": "已领取"}, {"available": "已过期"}, {"progress": 30},
        ):
            item = normalize_task(dict(DAILY, **changes))
            server._attach_chat_progress([item], count)
            self.assertNotIn("chat_sent_today", item, changes)
        count.assert_not_called()

    def test_formatted_counts_and_receipts(self):
        for value in ("30", "30句", "30/30", "30 条／30条", 35):
            task = normalize_task(dict(DAILY, progress=value))
            self.assertTrue(task["can_receive"], value)
            self.assertGreaterEqual(task["progress"], 30)
        for value in ("30/40", "30%", "昨天30句", None):
            self.assertFalse(normalize_task(dict(DAILY, progress=value))["can_receive"], value)
        self.assertTrue(normalize_task(dict(DAILY, status="可领取"))["can_receive"])
        self.assertFalse(normalize_task(dict(DAILY, status="未完成领取"))["is_claimed"])
        self.assertFalse(normalize_task(dict(DAILY, available="可领取", status="已领取"))["can_receive"])

    def test_task_endpoints_count_only_for_the_authoritative_list_and_ignore_client_counts(self):
        calls = []
        def upstream(action, **kwargs):
            calls.append((action, kwargs))
            if action == "createHotActivityList":
                return listed(DAILY)
            if action == "haveHotActivityList":
                return listed(dict(DAILY, id="hint"))
            self.fail("Ineligible task should never be submitted")

        app = SimpleNamespace(session=SimpleNamespace(uid="42"), call=upstream)
        handler = Mock(path="/api/tasks", _request_moment_view_task_enabled=False)
        handler.user.return_value = SimpleNamespace(app=app)
        count = handler._request_sent_messages_today
        count.side_effect = [31, 29]
        with patch.object(server, "STORE", SimpleNamespace()):
            server.Handler.do_GET(handler)
            item, = handler.ok.call_args.args[0]["items"]
            self.assertEqual(item["id"], "7")
            self.assertEqual(item["chat_sent_today"], 31)
            self.assertTrue(item["can_check_chat_reward"])
            handler.path = "/api/tasks/receive"
            handler.body.return_value = {"id": "7", "uid": "someone-else", "chat_sent_today": 900, "progress": 999}
            server.Handler.do_POST(handler)
            self.assertEqual(handler.ok.call_args.args[0]["code"], "TASK_NOT_READY")
            handler.path = "/api/tasks?moment_view=1"
            server.Handler.do_GET(handler)
            self.assertEqual(handler.ok.call_args.args[0]["moment_view_task"]["state"], "disabled")
            self.assertEqual(count.call_count, 2)
            self.assertEqual(len(calls), 3)
            self.assertTrue(all(kwargs == {"uid": "42"} for _, kwargs in calls))

    def test_display_count_does_not_change_provider_eligibility(self):
        task = normalize_task(DAILY)
        for n in (29, 30, 41):
            server._attach_chat_progress([task], lambda: n)
            self.assertEqual(task["progress_text"], "19/30")
            self.assertEqual(task["chat_sent_today"], n)
            self.assertEqual(task["can_check_chat_reward"], n >= 30)
            self.assertFalse(task["can_receive"])
        without_count = normalize_task(DAILY)
        with self.assertLogs(server.LOGGER, level="WARNING"):
            server._attach_chat_progress([without_count], Mock(side_effect=TimeoutError))
        self.assertNotIn("can_check_chat_reward", without_count)

    def test_only_the_current_task_can_be_checked_and_only_once(self):
        app = Mock(session=SimpleNamespace(uid="42"))
        app.call.side_effect = [
            listed(DAILY),
            ApiResult(False, 200, "", kind="empty"),
            listed(dict(DAILY, available="已领取", progress=0)),
        ]
        result = server._receive_task(app, "7", lambda: 31)
        self.assertTrue(result["ok"])
        self.assertEqual(result["outcome"], "claimed")
        self.assertEqual(app.call.call_args_list, [
            call("createHotActivityList", uid="42"),
            call("receiveHotActivityList", id="7"),
            call("createHotActivityList", uid="42"),
        ])

    def test_missing_changed_incomplete_or_already_claimed_are_never_submitted(self):
        for state, count in (
            (listed(), 42), (listed(DAILY, DAILY), 42), (listed(dict(DAILY, id="8")), 42),
            (listed(dict(DAILY, available="已领取")), 42),
            (listed(dict(DAILY, available="已结束")), 42),
            (listed(dict(DAILY, name="观看动态30条")), 42),
            (ApiResult(False, 500, "[]", data=[DAILY]), 42),
            (listed(DAILY), 29),
        ):
            app = Mock(session=SimpleNamespace(uid="42"))
            app.call.return_value = state
            result = server._receive_task(app, "7", lambda: count)
            app.call.assert_called_once_with("createHotActivityList", uid="42")
            if result["ok"]:
                self.assertTrue(result["task"]["is_claimed"])

    def test_empty_or_opaque_response_is_not_a_receipt_and_never_retried(self):
        for result in (ApiResult(False, 200, "", kind="empty"), ApiResult(True, 200, "{}"),
                       ApiResult(False, 500, "false"), ApiResult(True, 200, "OK")):
            app = Mock(session=SimpleNamespace(uid="42"))
            app.call.side_effect = [listed(DAILY), result, listed(DAILY)]
            answer = server._receive_task(app, "7", lambda: 35)
            self.assertFalse(answer["ok"])
            self.assertEqual(answer["outcome"], "unknown")
            self.assertEqual(answer["task"]["chat_sent_today"], 35)
            self.assertEqual(app.call.call_count, 3)

    def test_no_ambiguous_claim_is_retried_after_timeout(self):
        app = Mock(session=SimpleNamespace(uid="42"))
        with self.assertLogs(server.LOGGER, level="WARNING"):
            app.call.side_effect = [TimeoutError()]
            self.assertEqual(server._receive_task(app, "7", lambda: 30)["code"], "TASK_UNAVAILABLE")
            app.call.assert_called_once_with("createHotActivityList", uid="42")
            for verified in (True, False):
                app.call.reset_mock()
                after = listed(dict(DAILY, available="已领取")) if verified else TimeoutError()
                app.call.side_effect = [listed(DAILY), TimeoutError(), after]
                answer = server._receive_task(app, "7", lambda: 30)
                self.assertEqual(answer["outcome"], "claimed" if verified else "unknown")
                self.assertEqual(app.call.call_args_list.count(call("receiveHotActivityList", id="7")), 1)

    def test_production_gate_serializes_competing_actions_for_the_same_identity(self):
        store = Mock()
        user = SimpleNamespace(user_id="owner")
        lock = store.redis.lock.return_value
        lock.acquire.side_effect = [True, False, True]
        with _decision_slot(store, user, "/api/social/reject-friend", {"uid": "9"}) as first:
            self.assertTrue(first)
            with _decision_slot(store, user, "/api/social/agree-friend", {"uid": "9"}) as second:
                self.assertFalse(second)
        with _decision_slot(store, user, "/api/tasks/receive", {"id": "7"}) as reward:
            self.assertTrue(reward)
        self.assertEqual(lock.release.call_count, 2)
        keys = [c.args[0] for c in store.redis.lock.call_args_list]
        self.assertEqual(keys[0], keys[1])
        self.assertNotEqual(keys[0], keys[2])


class DailyArchiveCountTests(unittest.TestCase):
    def test_account_day_delivery_and_provider_id_without_content(self):
        # No body column: attempting to read text instead of an aggregate fails.
        engine = create_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        identity = UserIdentity(uuid.uuid4(), uuid.uuid4(), "42")
        now = datetime(2026, 12, 24, 17, tzinfo=UTC)
        statements = []
        with Session(engine) as db:
            db.execute(text("""CREATE TABLE messages (
                owner_user_id TEXT, provider TEXT, sender_upstream_uid TEXT,
                recipient_upstream_uid TEXT, occurred_at TIMESTAMP, direction TEXT,
                status TEXT, message_type TEXT, upstream_message_id TEXT, metadata JSON
            )"""))
            rows = []
            for index, changes in enumerate([
                {}, {"status": "read"}, {"status": "delivered", "seconds": -3600},
                {"metadata": '{"canonical_message_id":"copy"}'},
                {"metadata": '{"canonical_message_id":"copy"}'},
                {"provider": "web-local", "metadata": '{"canonical_message_id":"copy"}'},
                {"provider": "web-local", "metadata": '{"canonical_message_id":"28e3873f-7f61-4231-ad13-2f770052eeb5"}'},
                {"provider": "other"}, {"recipient": "11", "metadata": '{"canonical_message_id":"copy"}'},
                {"owner": uuid.uuid4().hex}, {"sender": "41"}, {"recipient": "42"},
                {"recipient": "1"}, {"direction": "incoming"}, {"seconds": -3601},
                {"seconds": 1}, {"status": "sending"}, {"status": "failed"},
                {"status": "revoked"}, {"metadata": '{"revoked": true}'},
                {"kind": "system"}, {"mid": "local-1"}, {"mid": "pending-2"},
            ]):
                row = {
                    "owner": identity.user_id.hex, "provider": "tim", "sender": "42", "recipient": "9",
                    "direction": "outgoing", "kind": "text", "status": "sent",
                    "mid": str(index), "metadata": "{}", **changes,
                }
                # SQLite stores the application timestamps as local wall time in this fixture.
                observed = now + timedelta(hours=8, seconds=row.pop("seconds", -1))
                row["at"] = observed.strftime("%Y-%m-%d %H:%M:%S.%f")
                rows.append(row)
            db.execute(text("""INSERT INTO messages VALUES (
                :owner,:provider,:sender,:recipient,:at,:direction,:status,:kind,:mid,:metadata
            )"""), rows)

            def scalar(statement):
                statements.append(str(statement.compile(dialect=postgresql.dialect())))
                return db.scalar(statement)

            @contextmanager
            def scope():
                yield SimpleNamespace(scalar=scalar)

            with (
                patch("bbw_web.persistence.session_scope", new=scope),
                patch("bbw_web.persistence.utcnow", return_value=now),
            ):
                self.assertEqual(RuntimePersistence.sent_messages_today(identity), 6)
        self.assertEqual(len(statements), 1)
        self.assertIn("count(*)", statements[0])
        self.assertNotIn("messages.body", statements[0])
