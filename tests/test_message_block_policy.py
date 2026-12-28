"""Synthetic block-list responses only. Never open a provider connection."""

import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from bbw_protocol.app import BeibeiwuApp
from bbw_protocol.client import _parse_result
from bbw_protocol.session import Session
from bbw_web import bff_server as bff
from bbw_web.store import WebUser


OWN = "/api/social/blacklist"
INCOMING = "/api/social/blacklist-me"


def response(data, *, status=200):
    return _parse_result(status, json.dumps(data), {})


class MessageBlockPolicyTests(unittest.TestCase):
    def setUp(self):
        app = BeibeiwuApp(Session(uid="42", token="synthetic"))
        self.request = app.client.request = Mock(return_value=response(False))
        self.user = WebUser("offline", app, native=None)
        self.write = Mock()
        self.harness = SimpleNamespace(
            _request_message_block_snapshot_recorder=self.write,
            _request_message_peer_authorizer=lambda _peer: True,
        )

    def store(self, result, *, incoming=False):
        attr = "blocked_by_message_peers" if incoming else "blocked_message_peers"
        return bff.Handler._store_message_block_snapshot(
            self.harness, self.user, path=INCOMING if incoming else OWN, result=result,
            peer_attribute=attr, timestamp_attribute=attr + "_snapshot_at",
        )

    def test_both_calls_post_the_authenticated_uid_and_store_only_the_peer(self):
        self.request.side_effect = [
            response([{"id": "710", "myid": 42, "yourid": "51"}]),
            response([{"id": "720", "myid": "52", "yourid": 42}]),
        ]
        self.assertTrue(bff.Handler.ensure_message_blocks_loaded(self.harness, self.user))
        self.assertEqual(self.request.call_count, 2)
        for call, action in zip(self.request.call_args_list, ("getMyBlackList", "getBlackListMe")):
            self.assertIn("do=" + action, call.args[0])
            self.assertEqual(call.args[1], {"uid": "42"})
        self.assertEqual([call.args for call in self.write.call_args_list],
                         [(OWN, {"51"}), (INCOMING, {"52"})])
        self.assertFalse(bff.Handler.can_message_peer(self.harness, self.user, "51"))
        self.assertFalse(bff.Handler.can_message_peer(self.harness, self.user, "52"))
        self.assertTrue(bff.Handler.can_message_peer(self.harness, self.user, "53"))
        self.assertEqual(self.request.call_count, 2)

    def test_list_cards_use_peer_metadata_not_the_relation_id(self):
        for incoming, item in (
            (False, {"id": 81, "myid": 42, "yourid": 51, "yournickname": "对方"}),
            (True, {"id": 82, "yourid": 42, "myid": 51, "mynickname": "对方"}),
            (False, {"uid": 51, "nickname": "对方"}),
            (True, {"id": "51", "nickname": "对方"}),
        ):
            with self.subTest(incoming=incoming, item=item):
                ok, payload = self.store(response({"code": 200, "data": [item], "total": 1}),
                                         incoming=incoming)
                self.assertTrue(ok)
                self.assertEqual((payload["count"], payload["status"]), (1, 200))
                self.assertEqual(payload["items"], payload["list"])
                card = payload["items"][0]
                self.assertEqual((card["id"], card["nickname"]), ("51", "对方"))
                self.assertEqual(self.write.call_args.args, (INCOMING if incoming else OWN, {"51"}))

    def test_unverified_or_partial_lists_cannot_clear_or_replace_previous_blocks(self):
        self.user.blocked_message_peers = {"51"}
        self.user.blocked_message_peers_snapshot_at = 123.0
        valid = {"myid": "42", "yourid": "52"}
        secret = "synthetic-provider-diagnostic"
        invalid = [
            _parse_result(200, "", {}), _parse_result(200, "<html>" + secret + "</html>", {}),
            response(True), response(None), response("false"), response(False, status=503),
            response([], status=206), response({}), response({"ok": True}),
            response({"ok": False, "items": []}), response({"code": 500, "list": []}),
            response({"code": 200, "error": secret, "items": []}),
            response({"users": [valid], "list": []}),
            response({"data": {"list": [], "has_more": True}}),
            response({"items": [], "nextPage": 2}), response({"list": [valid], "total": 2}),
            response({"code": 200, "items": [], "status": "error"}),
            response({"account": "71", "items": []}),
            response({"message": "登录失效", "list": []}),
            response([{"id": "91", "myId": 42, "yourId": 51}]),
            response([{"uid": "52", "id": "91"}]),
            response([valid, None]), response([valid, {"nickname": secret}]),
            response([valid, {"id": "91", "myid": "42"}]),
            response([valid, {"myid": "77", "yourid": "51"}]),
            response([valid, {"myid": "51", "yourid": "42"}]),
            response([valid, {**valid, "uid": 61}]),
            response([valid, {**valid, "user": {"uid": "61"}}]),
            *(response([{**valid, "yourid": uid}])
              for uid in ("", "0", 0, -1, True, ["51"], None, "42", "051", "not-a-peer")),
        ]
        with self.assertLogs(bff.LOGGER, level="WARNING") as captured:
            for result in invalid:
                with self.subTest(body=result.raw, status=result.status):
                    stored, payload = self.store(result)
                    self.assertFalse(stored)
                    self.assertFalse(payload["ok"])
                    self.assertEqual(self.user.blocked_message_peers, {"51"})
                    self.assertEqual(self.user.blocked_message_peers_snapshot_at, 123.0)
        self.assertNotIn(secret, str(captured.output))
        self.write.assert_not_called()

    def test_reverse_list_rejects_another_owners_block_and_missing_sender(self):
        for row in ({"myid": 51, "yourid": 43}, {"id": 51, "yourid": 42},
                    {"myid": 42, "yourid": 51}):
            self.assertFalse(self.store(response([row]), incoming=True)[0])
        self.write.assert_not_called()

    def test_only_confirmed_empty_resets_a_direction(self):
        for result in (response(False), response([]), response({"code": 200, "items": []})):
            self.user.blocked_message_peers = {"51"}
            self.user.blocked_by_message_peers = {"52"}
            stored, payload = self.store(result)
            self.assertTrue(stored)
            self.assertEqual(payload["items"], [])
            self.assertEqual(self.user.blocked_message_peers, set())
            self.assertEqual(self.user.blocked_by_message_peers, {"52"})
            self.assertEqual(self.write.call_args.args, (OWN, set()))

    def test_missing_session_cannot_commit_even_an_empty_list(self):
        self.user.app.session.uid = "0"
        self.assertFalse(self.store(response(False))[0])
        self.write.assert_not_called()

    def test_message_policy_recovers_after_only_the_missing_direction_is_retried(self):
        self.request.side_effect = [
            _parse_result(200, "<html>unavailable</html>", {}),
            response([{"myid": "52", "yourid": "42"}]),
            response([{"myid": "42", "yourid": "51"}]),
        ]
        self.user.friend_message_peers = {"51", "52", "53"}
        route = self.harness
        route.path = "/api/im/message-policy"
        route._check_api_origin = lambda: True
        route.sid = lambda: "offline"
        route.user = lambda _sid: self.user
        route.ok = lambda data, status=200, **kw: (status, data, kw.get("extra_headers", {}))

        def check(now):
            with patch.object(bff, "STORE", SimpleNamespace()), patch.object(
                bff.time, "monotonic", return_value=now,
            ):
                return bff.Handler.do_GET(route)

        status, data, headers = check(100)
        self.assertEqual((status, data["code"]), (503, "MESSAGE_BLOCK_POLICY_UNAVAILABLE"))
        retry = int(headers["Retry-After"])
        self.assertEqual(check(100 + retry - 1)[0], 503)
        self.assertEqual(self.request.call_count, 2)
        self.write.assert_called_once_with(INCOMING, {"52"})
        status, data, _ = check(100 + retry)
        self.assertEqual((status, data["blocked_peers"], data["allowed_peers"]),
                         (200, ["51", "52"], ["53"]))
        self.assertEqual(self.request.call_count, 3)
        self.assertIn("do=getMyBlackList", self.request.call_args.args[0])
        self.assertEqual(self.request.call_args.args[1], {"uid": "42"})
        self.assertEqual(self.write.call_args.args, (OWN, {"51"}))

    def test_previously_committed_lists_only_queue_the_action_log(self):
        from bbw_web.persistence import RuntimePersistence

        service = Mock()
        service._claim_response_digest.return_value = True
        for path in (OWN, INCOMING):
            RuntimePersistence.capture_product_response(
                service, identity=Mock(upstream_uid="42"), sid=None, method="GET", path=path,
                query={}, request_data={}, response_data={"ok": True, "items": [{"id": "51"}]},
                status=200, client_ip="127.0.0.1",
            )
        service.default_queue.enqueue.assert_not_called()
        self.assertEqual(service._queue_product_event.call_count, 2)

    def test_failed_write_never_reinstates_a_stale_success_during_retry(self):
        self.user.blocked_message_peers_snapshot_at = time.monotonic() - 120
        self.user.blocked_by_message_peers_snapshot_at = time.monotonic()
        loader = self.harness._request_message_block_snapshot_loader = Mock(
            return_value={"blacklist": [], "blacklisted_by": []},
        )
        self.request.return_value = response([{"myid": "42", "yourid": "51"}])
        self.write.side_effect = RuntimeError("synthetic failure")
        self.assertFalse(bff.Handler.ensure_message_blocks_loaded(self.harness, self.user))
        self.assertFalse(bff.Handler.can_message_peer(self.harness, self.user, "51"))
        self.assertEqual(self.user.blocked_message_peers, {"51"})
        self.assertEqual(self.request.call_count, 1)
        loader.assert_not_called()
        self.user.message_blocks_retry_at = 0
        self.write.side_effect = None
        self.assertTrue(bff.Handler.ensure_message_blocks_loaded(self.harness, self.user))
        self.assertEqual(self.request.call_count, 2)
        self.assertFalse(bff.Handler.can_message_peer(self.harness, self.user, "51"))
        self.assertTrue(bff.Handler.can_message_peer(self.harness, self.user, "52"))
