"""Read markers: real HTTP routing, synthetic provider and isolated account state."""

from __future__ import annotations

import json
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from bbw_protocol.client import ApiResult
from bbw_protocol.modules.social import SocialAPI
from bbw_web import api, bff_server
from bbw_web.social_notices import CACHE_SECONDS, RETENTION_SECONDS, SocialNotices
from bbw_web.store import RequestGate


class _Redis(dict):
    @contextmanager
    def pipeline(self):
        def save(key, value, *, ex):
            assert ex == RETENTION_SECONDS
            self[key] = value

        yield SimpleNamespace(
            watch=lambda key: None, get=self.get, multi=lambda: None,
            set=save, execute=lambda: None,
        )


def _persistence():
    return SimpleNamespace(settings=SimpleNamespace(redis_prefix="test"), redis=_Redis())


def _pending(number, **more):
    return {
        "id": "88203", "direction": "incoming", "status": "pending",
        "apply_id": str(number), "can_accept": True, **more,
    }


class SocialNoticeTests(unittest.TestCase):
    def setUp(self):
        self.persistence = _persistence()
        self.clock = 1_800_000_000_000_000

    def service(self, owner="a"):
        self.clock += 1
        service = SocialNotices(self.persistence, SimpleNamespace(user_id=owner))
        service.started = self.clock
        return service

    def test_returning_visitor_uses_event_time_not_count_profile_or_order(self):
        first = {"id": "74106532", "visit_time": "1710000000", "nickname": "测试昵称"}
        other = {"id": "91", "visit_time": 1709999999}
        start = self.service().observe("visitors", [first, other])
        self.assertFalse(start["unread"])
        same = {**first, "visit_time": "1710000000000", "online": True, "avatar": "x"}
        self.assertEqual(self.service().observe("visitors", [other, same]), start)
        # The peer, list length and order stay the same; only the visit is new.
        again = {"id": first["id"], "custom_time": "2024-03-10 00:01"}
        notice = self.service().observe("visitors", [again, other])
        self.assertTrue(notice["unread"])
        self.assertGreater(notice["revision"], start["revision"])
        self.assertIsNone(self.service().recent("apply"))
        self.assertIsNone(self.service("b").recent("visitors"))
        self.assertNotIn(first["id"], str(self.persistence.redis))
        self.assertNotIn(first["nickname"], str(self.persistence.redis))
        read = self.service().acknowledge("visitors", notice["revision"])
        self.assertFalse(read["unread"])
        iso = {**again, "visit_time": "2024-03-09T16:01:00Z"}
        self.assertEqual(self.service().observe("visitors", [iso]), read)
        repeat = {**again, "custom_time": "2024-03-10 00:02"}
        self.assertTrue(self.service().observe("visitors", [repeat])["unread"])

    def test_empty_baseline_ties_stale_observations_and_late_ack(self):
        self.assertFalse(self.service().observe("visitors", [])["unread"])
        held = self.service()
        a = {"id": "1", "visit_time": 1710000000}
        b = {**a, "id": "2"}
        one = self.service().observe("visitors", [a])
        self.assertTrue(one["unread"])
        two = self.service().observe("visitors", [b, a])
        self.assertIsNone(held.observe("visitors", []))
        self.assertIsNone(self.service().observe("visitors", [{**a, "visit_time": 1709999000}]))
        self.assertEqual(self.service().acknowledge("visitors", one["revision"]), two)
        self.assertTrue(two["unread"])
        read = self.service().acknowledge("visitors", two["revision"])
        self.assertFalse(read["unread"])
        self.assertEqual(self.service().observe("visitors", [a, b, a]), read)
        self.assertEqual(self.service().recent("visitors"), read)
        self.clock += CACHE_SECONDS * 1_000_000
        self.assertIsNone(self.service().recent("visitors"))

    def test_removed_visit_does_not_leave_a_permanent_dot(self):
        self.service().observe("visitors", [])
        self.service().observe("visitors", [{"id": "1", "visit_time": 1710000000}])
        self.assertIsNone(self.service().observe("visitors", []))
        self.clock += CACHE_SECONDS * 1_000_000
        self.assertFalse(self.service().observe("visitors", [])["unread"])

    def test_visitor_clocks_use_provider_time_and_ignore_invalid_future_values(self):
        from bbw_web.social_notices import visit_time_ms
        expected = visit_time_ms({"custom_time": "1710000000"})
        self.assertEqual(expected, 1710000000000)
        for value in ("1710000000000", "2024-03-10 00:00:00", "2024-03-09T16:00:00Z"):
            self.assertEqual(visit_time_ms({"visit_time": "bad", "custom_time": value}), expected)
        self.assertEqual(visit_time_ms({"custom_time": "9999999999999"}), 0)
        self.assertEqual(visit_time_ms({"custom_time": "0"}), 0)

    def test_visits_without_a_timestamp_only_track_new_identities(self):
        a = {"id": "10"}
        b = {"id": "12"}
        self.assertFalse(self.service().observe("visitors", [a])["unread"])
        new = self.service().observe("visitors", [a, b])
        self.assertTrue(new["unread"])
        self.service().acknowledge("visitors", new["revision"])
        self.assertFalse(self.service().observe("visitors", [b, a])["unread"])

    def test_only_actionable_incoming_requests_and_independent_read_cursors(self):
        ignored = [
            _pending(5, direction="outgoing"), _pending(6, status="accepted"),
            _pending(7, status="rejected"), _pending(8, can_accept=False),
        ]
        self.assertFalse(self.service().observe("apply", ignored)["unread"])
        self.service().observe("visitors", [])
        visit = self.service().observe("visitors", [{"id": "9"}])
        incoming = self.service().observe("apply", [_pending(9), *ignored])
        self.assertTrue(incoming["unread"])
        self.assertIsNone(self.service("b").acknowledge("apply", incoming["revision"]))
        read = self.service().acknowledge("apply", incoming["revision"])
        self.assertFalse(read["unread"])
        self.assertEqual(self.service().recent("visitors"), visit)
        self.assertEqual(self.service().observe("apply", [_pending(9, nickname="新名称")]), read)
        again = self.service().observe("apply", [_pending(10)])
        self.assertTrue(again["unread"])
        self.assertEqual(self.service().acknowledge("apply", incoming["revision"]), again)
        self.assertFalse(self.service().observe("apply", [])["unread"])


class SocialNoticeHttpTests(unittest.TestCase):
    url = "/api/social/notifications"

    def setUp(self):
        self.persistence = persistence = _persistence()
        self.identity = SimpleNamespace(
            user_id="test-owner", external_account_id="test-account", upstream_uid="42",
            auth_source="provider", account_provider="beibeiwu",
            match_pool_online_list_enabled=False, nearby_custom_city_enabled=False,
        )
        persistence.require_identity = lambda sid: self.identity if sid == "test-session" else None
        persistence.rate_limit = Mock(return_value=True)
        persistence.capture_product_response = Mock(return_value=False)
        self.applications = [{"myid": "42", "yourid": "81", "id": "903", "agree": "0"}]
        self.visitors = [{"id": "81", "time": 1710000000}]

        def call(action, **params):
            if action == "Friendsapply0":
                rows = self.applications
            elif action == "ISawAndSawMe":
                rows = self.visitors if params["pageindex"] == "0" else []
            else:
                raise AssertionError(action)
            if isinstance(rows, ApiResult):
                return rows
            return ApiResult(True, 200, json.dumps(rows), data=rows)

        self.call = Mock(side_effect=call)
        app = SimpleNamespace(session=SimpleNamespace(uid="42"), call=self.call)
        app.social = SocialAPI(app)
        user = SimpleNamespace(app=app, request_gate=RequestGate())
        users = {"test-session": user}
        store = SimpleNamespace(get=users.get, require=users.__getitem__, drop=Mock())
        settings = SimpleNamespace(trust_proxy_headers=False, cookie_secure=True)
        self.enterContext(patch.object(bff_server, "STORE", store))
        self.enterContext(patch.object(api.app, "state", SimpleNamespace(settings=settings, persistence=persistence)))
        self.client = TestClient(api.app, base_url="https://xbly.test")
        self.addCleanup(self.client.close)
        self.client.cookies.set(bff_server.COOKIE_NAME, "test-session")

    def test_poll_is_bounded_and_does_not_ack_or_fetch_profiles(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["cache-control"].split(", "))
        data = response.json()
        self.assertTrue(data["apply"]["unread"])
        self.assertFalse(data["visitors"]["unread"])
        self.assertEqual(set(data["apply"]), {"revision", "unread"})
        self.assertEqual(self.client.get(self.url).json(), data)
        self.assertEqual(self.call.call_count, 2)
        self.call.assert_any_call("Friendsapply0", uid="42", pageIndex="1", timeout=2.5)
        self.call.assert_any_call("ISawAndSawMe", pageindex="0", type="谁看过我", timeout=2.5)
        self.visitors[0]["time"] += 5
        for query in ("type=seen_by_me", "type=seen_me&page=1"):
            self.assertNotIn("notice", self.client.get("/api/social/visitors?" + query).json())
        summary = self.client.get("/api/social/visitors?type=seen_me&summary=1").json()
        self.assertTrue(summary["notice"]["unread"])
        received = self.client.get("/api/social/friend-apply").json()
        self.assertEqual(received["notice"], data["apply"])
        archived = self.persistence.capture_product_response.call_args.kwargs["response_data"]
        self.assertNotIn("notice", archived)
        marked = self.client.put(self.url, json={"kind": "apply", "revision": data["apply"]["revision"]})
        self.assertFalse(marked.json()["apply"]["unread"])
        after = self.client.get("/api/social/friend-apply?summary=1").json()
        self.assertEqual(after["count"], 1)
        self.assertFalse(after["notice"]["unread"])
        self.assertEqual(self.client.get(self.url).json()["visitors"], summary["notice"])

    def test_failed_or_malformed_page_never_forgets_a_request(self):
        self.visitors = ApiResult(False, 503, "false")
        poll = self.client.get(self.url).json()
        self.assertIsNone(poll["visitors"])
        self.assertTrue(poll["apply"]["unread"])
        self.applications = ApiResult(True, 200, "{}", data={})
        self.assertNotIn("notice", self.client.get("/api/social/friend-apply").json())
        self.assertEqual(self.client.get(self.url).json()["apply"], poll["apply"])
        self.applications = ApiResult(False, 200, "false", data=False)
        empty = self.client.get("/api/social/friend-apply").json()
        self.assertFalse(empty["notice"]["unread"])

    def test_ack_is_scoped_to_the_current_login_and_validated(self):
        body = {"kind": "apply", "revision": 1}
        for invalid in ({"kind": "outgoing"}, {"user_id": "other"}, {"revision": True},
                        {"revision": 0}, {"revision": 2 ** 53}):
            self.assertEqual(self.client.put(self.url, json={**body, **invalid}).status_code, 422)
        headers = {"Origin": "https://other.test"}
        self.assertEqual(self.client.put(self.url, json=body, headers=headers).status_code, 403)
        self.persistence.rate_limit.return_value = False
        self.assertEqual(self.client.put(self.url, json=body).status_code, 429)
        self.assertEqual(self.client.get(self.url).status_code, 429)
        self.persistence.rate_limit.return_value = True
        self.client.cookies.clear()
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.client.put(self.url, json=body).status_code, 401)
        self.call.assert_not_called()
