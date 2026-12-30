"""Personal plans and timers, through the normal account and BFF boundaries."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import httpx

from apk_provider_case import OwnerProviderCase, body
from bbw_protocol.modules.planner import PlannerAPI
from bbw_web import personal_plan as plans


class PersonalPlanTests(OwnerProviderCase):
    def setUp(self):
        super().setUp()
        self.user.app.planner = PlannerAPI(self.client)
        self.cache = {}
        self.redis.get.side_effect = self.cache.get

        def start(key, value, *, nx, ex):
            self.assertTrue(nx)
            self.assertEqual(ex, 86400)
            if key in self.cache:
                return False
            self.cache[key] = value
            return True
        self.redis.set.side_effect = start
        def transition(script, count, key, expected, updated):
            self.assertIn("KEEPTTL", script)
            self.assertEqual(count, 1)
            if self.cache.get(key) != expected:
                return 0
            if updated:
                self.cache[key] = updated
            else:
                del self.cache[key]
            return 1
        self.redis.eval.side_effect = transition
        self.day = "20261230"
        self.item = {"id": "65", "uid": "42", "type": "阅读", "title": "读散文", "end_time": "0",
                     "date_ymd": self.day, "supervisor_id": "0", "description": "第一章"}
        current = patch.object(plans, "_today", return_value=self.day)
        current.start()
        self.addCleanup(current.stop)

    def post(self, action, **data):
        return self.dispatch(plans.PREFIX + action, json_data=data)

    def entry(self, item=None):
        self.replies.append([item or self.item])
        data, status = self.dispatch(plans.PREFIX + "day?date=" + self.day)
        self.assertEqual(status, 200, data)
        return data["items"][0]

    def identity_fields(self, item=None):
        row = self.entry(item)
        return {"id": row["id"], "revision": row["revision"], "date": self.day}

    def test_day_owner_and_date_validation_does_not_fabricate_empty_days(self):
        row = self.entry()
        self.assertTrue(row["personal"])
        self.assertTrue(row["editable"])
        self.assertNotIn("_end", row)
        self.assertEqual(body(self.requests[0]), {"uid": "42", "date_ymd": self.day})
        self.assertEqual(self.dispatch(plans.PREFIX + "day?date=20260230")[1], 400)
        self.assertEqual(len(self.requests), 1)
        for malformed in ([{**self.item, "uid": "21"}], [{**self.item, "date_ymd": "20261231"}],
                          {"uid": "21", "json_obj": [self.item]}, {"userId": "21", "data": [self.item]},
                          "<html>", {"code": 500}, {}, [self.item, self.item]):
            self.replies.append(malformed)
            data, status = self.dispatch(plans.PREFIX + "day")
            self.assertEqual(status, 503, data)
            self.assertNotIn("items", data)
        self.replies.append(False)
        data, status = self.dispatch(plans.PREFIX + "day")
        self.assertEqual((status, data["items"]), (200, []))

    def test_category_and_new_plan_verified_by_one_second_read(self):
        categories = [{"type": "阅读", "uid": "42"}]
        self.replies.extend([False, True, categories])
        self.assertEqual(self.post("category", category="阅读")[1], 200)
        self.assertEqual(body(self.requests[1]), {"uid": "42", "order": "0", "type": "阅读"})
        self.replies.extend([categories, False, "", [self.item]])
        data, status = self.post("create", title="读散文", date=self.day, category="阅读")
        self.assertEqual(status, 200, data)
        self.assertEqual(body(self.requests[-2]), {
            "uid": "42", "supervisor_id": "0", "date_ymd": self.day, "type": "阅读", "title": "读散文",
        })
        self.assertEqual(self.requests[-2].url.params["do"], "drawUpAPlan")
        self.replies.extend([categories, [self.item]])
        self.assertEqual(self.post("create", title="读散文", date=self.day, category="阅读")[1], 409)
        self.assertEqual(sum(r.url.params["do"] == "drawUpAPlan" for r in self.requests), 1)

    def test_no_foreign_or_supervised_assignments_and_no_private_media_overwrite(self):
        for key in ("uid", "supervisor_id", "postpicture", "userID"):
            self.assertEqual(self.post("create", title="任务", date=self.day, category="无分类", **{key: "8"})[1], 400)
        self.assertFalse(self.requests)
        for override in ({"supervisor_id": "82"}, {"supervision_user": {"uid": "20"}}, {"pictures": "private.jpg"},
                         {"type": "中文" * 60}, {"description": "补充" * 151}, {"title": "读书" * 25}):
            plan = {**self.item, **override}
            data = self.identity_fields(plan)
            self.replies.append([plan])
            self.assertEqual(self.post("update", **data, title="修改", category="阅读", description="")[1], 409)
        self.assertTrue(all(r.url.params["do"] == "getDatePlan" for r in self.requests))
        self.redis.lock.return_value.acquire.return_value = False
        self.assertEqual(self.post("category", category="专注")[1], 409)
        self.assertEqual(self.dispatch(plans.PREFIX + "create", json_data={}, authenticated=False)[1], 401)

    def test_edit_delete_and_conflict_guard_are_scoped_to_the_current_record(self):
        data = self.identity_fields()
        new = {**self.item, "title": "读完第一章", "description": "做笔记"}
        self.replies.extend([[self.item], "保存成功", [new]])
        result, status = self.post("update", **data, title=new["title"], description=new["description"], category="阅读")
        self.assertEqual(status, 200, result)
        self.assertEqual(self.requests[-2].url.params["do"], "updateAPlan")
        self.replies.append([new])
        self.assertEqual(self.post("delete", **data, confirm=True)[1], 409)
        updated = self.identity_fields(new)
        self.replies.append([new])
        self.assertEqual(self.post("delete", **updated, confirm=False)[1], 400)
        self.replies.extend([[new], True, False])
        self.assertEqual(self.post("delete", **updated, confirm=True)[1], 200)
        self.assertEqual(self.requests[-2].url.params["do"], "deletePlanById")
        self.assertEqual(body(self.requests[-2]), {"id": "65"})

    def test_complete_is_a_checked_transition_not_a_blind_toggle(self):
        fields = self.identity_fields()
        done = {**self.item, "end_time": "1800000000"}
        self.replies.extend([[self.item], httpx.ReadTimeout("late"), [done]])
        self.assertEqual(self.post("complete", **fields, done=True)[1], 200)
        self.assertEqual(body(self.requests[-2]), {"id": "65", "end_time": "0"})
        self.replies.append([done])
        self.assertEqual(self.post("complete", **fields, done=True)[1], 409)
        fields = self.identity_fields(done)
        self.replies.extend([[done], True, [done]])
        self.assertEqual(self.post("complete", **fields, done=False)[1], 202)
        self.assertEqual(body(self.requests[-2]), {"id": "65", "end_time": "1800000000"})
        self.assertEqual(sum(r.url.params["do"] == "completePlanById" for r in self.requests), 2)

    def test_focus_has_one_server_clock_and_only_real_elapsed_time_can_be_recorded(self):
        fields = self.identity_fields()
        self.replies.extend([[self.item], [self.item], [self.item], [self.item]])
        with patch("bbw_web.personal_plan.time.time", return_value=10000):
            first, status = self.post("focus/start", **fields, minutes=25)
            self.assertEqual(status, 200, first)
            self.assertEqual(self.post("focus/start", **fields, minutes=5)[1], 409)
        self.assertNotIn(self.item["title"], str(self.cache))
        run = first["focus"]["run"]
        with patch("bbw_web.personal_plan.time.time", return_value=10299):
            restored, status = self.dispatch(plans.PREFIX + "day")
            self.assertEqual((status, restored["focus"]["elapsed"]), (200, 299))
            self.assertEqual(self.post("focus/finish", run=run, confirm=True, seconds=500)[1], 400)
            self.assertEqual(self.post("focus/finish", run=run, confirm=True)[1], 409)
            self.assertEqual(self.post("focus/cancel", run="stale", confirm=True)[1], 409)
        self.replies.append(True)
        with patch("bbw_web.personal_plan.time.time", return_value=10317):
            result, status = self.post("focus/finish", run=run, confirm=True)
            self.assertEqual(status, 200, result)
            self.assertEqual(self.post("focus/finish", run=run, confirm=True)[1], 409)
        self.assertFalse(self.cache)
        self.assertEqual(body(self.requests[-1]), {"uid": "42", "plan_id": "65", "title": "读散文", "during": "317"})
        self.assertEqual(sum(r.url.params["do"] == "submitConcentration" for r in self.requests), 1)

    def test_focus_cancel_does_not_submit_a_record_and_expired_timer_is_bounded(self):
        fields = self.identity_fields()
        self.replies.extend([[self.item], [self.item]])
        with patch("bbw_web.personal_plan.time.time", return_value=10000):
            first, _ = self.post("focus/start", **fields, minutes=5)
            self.assertEqual(self.post("focus/cancel", run=first["focus"]["run"], confirm=True)[1], 200)
            second, _ = self.post("focus/start", **fields, minutes=5)
        self.assertTrue(all(r.url.params["do"] == "getDatePlan" for r in self.requests))
        self.replies.extend([[self.item], httpx.ReadTimeout("late")])
        with patch("bbw_web.personal_plan.time.time", return_value=14000):
            data, status = self.post("focus/finish", run=second["focus"]["run"], confirm=True)
            self.assertEqual(status, 202, data)
            self.assertEqual(body(self.requests[-1])["during"], "300")
            self.replies.append([self.item])
            pending = self.dispatch(plans.PREFIX + "day")[0]["focus"]
            self.assertEqual((pending["state"], pending["elapsed"]), ("pending", 300))
            self.assertEqual(self.post("focus/finish", run=pending["run"], confirm=True)[1], 202)
            self.assertEqual(self.post("focus/cancel", run=pending["run"], confirm=True)[1], 200)
            self.assertFalse(self.cache)
            self.assertEqual(sum(r.url.params["do"] == "submitConcentration" for r in self.requests), 1)

    def test_focus_rejection_freezes_elapsed_and_requires_a_fresh_confirmation(self):
        fields = self.identity_fields()
        self.replies.extend([[self.item], [self.item], httpx.Response(429, json={"code": 429})])
        with patch("bbw_web.personal_plan.time.time", return_value=10000):
            first, _ = self.post("focus/start", **fields, minutes=25)
        run = first["focus"]["run"]
        with patch("bbw_web.personal_plan.time.time", return_value=10317):
            failed, status = self.post("focus/finish", run=run, confirm=True)
            self.assertEqual((status, failed["focus"]["state"]), (409, "recoverable"))
            self.assertEqual(self.post("focus/finish", run=run, confirm=True)[1], 409)
        self.replies.extend([[self.item], [self.item], True])
        with patch("bbw_web.personal_plan.time.time", return_value=11000):
            retry = self.dispatch(plans.PREFIX + "day")[0]["focus"]
            self.assertEqual(retry["elapsed"], 317)
            self.assertNotEqual(run, retry["run"])
            self.assertEqual(self.post("focus/finish", run=retry["run"], confirm=True)[1], 200)
        self.assertFalse(self.cache)
        self.assertEqual([body(r)["during"] for r in self.requests if r.url.params["do"] == "submitConcentration"],
                         ["317", "317"])

    def test_late_focus_receipt_cannot_clear_a_new_clock(self):
        persistence = SimpleNamespace(redis=self.redis, settings=SimpleNamespace(redis_prefix="test"))
        clock = plans.FocusClock(persistence, self.identity)
        plan = {"id": "65", "done": False, "personal": True}
        with patch("bbw_web.personal_plan.time.time", return_value=10000):
            clock.start("42", plan, self.day, 25)
        with patch("bbw_web.personal_plan.time.time", return_value=10317):
            active = clock.state("42")
            writing = clock.transition("42", active, "submitting")
            with self.assertRaises(plans.PlanIssue):
                clock.transition("42", active, "submitting")
        with patch("bbw_web.personal_plan.time.time", return_value=10500):
            pending = clock.state("42")
            self.assertEqual((pending["state"], pending["elapsed"]), ("pending", 317))
            clock.transition("42", pending, None)
            new = clock.start("42", plan, self.day, 25)
            with self.assertRaises(plans.PlanIssue):
                clock.transition("42", writing, None)
            self.assertEqual(clock.state("42"), new["focus"])

    def test_partial_statistics_display_no_made_up_counts(self):
        totals = {"plan_all": "7", "plan_completed": "6", "concentration_all": "2", "concentration_total": "32"}
        self.replies.extend([totals, [{"uid": 42, "title": "读散文", "during": "357", "private": "never"}]])
        data, status = self.dispatch(plans.PREFIX + "statistics?date=" + self.day)
        self.assertEqual(status, 200)
        self.assertEqual(data["totals"]["plan_completed"], 6)
        self.assertEqual(data["sessions"], [{"title": "读散文", "seconds": 357}])
        self.replies.extend([totals, [{"uid": 39, "title": "他人", "during": "300"}]])
        data, status = self.dispatch(plans.PREFIX + "statistics")
        self.assertIsNone(data["sessions"])
        self.assertNotIn("他人", str(data))
        self.replies.extend([{**totals, "plan_completed": "20"}, False])
        data, status = self.dispatch(plans.PREFIX + "statistics")
        self.assertEqual(status, 200)
        self.assertIsNone(data["totals"])
        self.assertEqual(data["sessions"], [])
