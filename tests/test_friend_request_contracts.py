from __future__ import annotations

import ast
import json
from contextlib import contextmanager
import sys
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bbw_protocol.client import ApiResult, _parse_result  # noqa: E402
from bbw_protocol.modules.social import SocialAPI  # noqa: E402
from bbw_web import bff_server as BFF  # noqa: E402
from bbw_web.jobs import ingest_social_snapshot, record_product_events_batch  # noqa: E402


class FriendRequestProtocolContractTests(unittest.TestCase):
    def test_add_friend_uses_exact_v154_wire_parameters(self) -> None:
        calls: list[tuple[str, dict[str, str]]] = []

        class FakeClient:
            session = SimpleNamespace(uid="42")

            def call(self, action: str, params=None, **kwargs):
                body = dict(params or {})
                body.update(kwargs)
                calls.append((action, body))
                return ApiResult(True, 200, "true", data=True)

        result = SocialAPI(FakeClient()).add_friend("9", "你好，想认识你")

        self.assertTrue(result.ok)
        self.assertEqual(
            calls,
            [
                (
                    "addfriend0",
                    {
                        "type": "好友",
                        "room_master_id": "0",
                        "find_friend_id": "0",
                        "audio_friend": "",
                        "audio_during_friend": "0",
                        "myid": "9",
                        "yourid": "42",
                        "yourwords": "你好，想认识你",
                        "gift_string": "[]",
                    },
                )
            ],
        )


    def test_decline_addresses_the_incoming_request_not_the_friendship(self) -> None:
        client = Mock(session=SimpleNamespace(uid="42"))
        SocialAPI(client).reject_friend("9")
        client.call.assert_called_once_with("DeleteFriendsapply", myid="42", yourid="9")


class FriendDecisionTests(unittest.TestCase):
    incoming = {"id": "req-1", "myid": "42", "yourid": "9", "agree": "0"}
    body = {"uid": "9", "apply_id": "req-1", "page": "1"}

    def setUp(self):
        self.app = Mock(session=SimpleNamespace(uid="42"))
        self.social = self.app.social
        self.social.reject_friend.return_value = ApiResult(True, 200, "T", data=True)
        self.social.friends.return_value = self.page([])

    @staticmethod
    def page(rows):
        return ApiResult(True, 200, "[]", data=rows)

    def run_decision(self, *reads, reject=True, **changes):
        self.social.friend_apply_list.side_effect = [
            self.page(rows) if isinstance(rows, list) else rows for rows in reads
        ]
        return BFF._decide_friend_request(self.app, {**self.body, **changes}, reject=reject)

    def test_request_path_rechecks_then_removes_only_the_selected_application(self):
        self.social.friend_apply_list.side_effect = [self.page([self.incoming]), self.page([])]
        handler = Mock(path="/api/social/reject-friend")
        handler.user.return_value = SimpleNamespace(app=self.app)
        handler.body.return_value = {**self.body, "myid": "ignore", "yourid": "ignore"}
        with patch.object(BFF, "STORE", SimpleNamespace()):
            BFF.Handler.do_POST(handler)
        result, status = handler.ok.call_args.args
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"] and result["verified"])
        self.assertEqual(result["application_status"], "rejected")
        self.social.reject_friend.assert_called_once_with("9")
        self.social.delete_friend.assert_not_called()
        self.social.agree_friend.assert_not_called()
        self.social.friends.assert_not_called()

    def test_legacy_recipient_alias_still_needs_a_known_pending_state(self):
        legacy = {"id": "req-1", "uid": "42", "yourid": "9"}
        for invalid in (legacy, dict(legacy, uid="77", agree="0"),
                        dict(legacy, friendid="99", agree="0")):
            self.assertEqual(self.run_decision([invalid])[1], 409)
        self.social.reject_friend.assert_not_called()
        result, status = self.run_decision([dict(legacy, agree="0")], [])
        self.assertEqual(status, 200)
        self.assertTrue(result["verified"])
        self.social.reject_friend.assert_called_once_with("9")

    def test_missing_stale_ambiguous_and_foreign_requests_are_not_submitted(self):
        row = self.incoming
        for rows in (
            [], [dict(row, myid="9", yourid="42")], [dict(row, myid="19")],
            [dict(row, yourid="8")], [dict(row, id="new")], [dict(row, id="")],
            [dict(row, agree="1")], [dict(row, agree="2")], [dict(row, agree=None)],
            [dict(row, status="rejected")], [dict(row, status="accepted")],
            [dict(row, status="2")], [dict(row, status="unsupported")],
            [row, row], [row, dict(row, id="new")],
            [dict(row, myid="77", direction="incoming")],
        ):
            for reject in (True, False):
                with self.subTest(rows=rows, reject=reject):
                    result, code = self.run_decision(rows, reject=reject)
                    self.assertFalse(result["ok"])
                    self.assertEqual(code, 409)
        self.social.reject_friend.assert_not_called()
        self.social.agree_friend.assert_not_called()

    def test_negative_or_failed_read_envelopes_cannot_issue_or_verify_a_decision(self):
        for fields in ({"success": False}, {"ok": False}, {"status": "FAILED"},
                       {"processing": True}, {"data": {"success": False}}):
            with self.subTest(fields=fields):
                def failed(rows):
                    return _parse_result(200, json.dumps({**fields, "items": rows}), {})

                self.social.reject_friend.reset_mock()
                self.assertEqual(self.run_decision(failed([self.incoming]))[1], 503)
                self.social.reject_friend.assert_not_called()
                self.social.reject_friend.return_value = _parse_result(200, "true", {})
                self.assertEqual(self.run_decision([self.incoming], failed([]))[1], 409)
                self.social.reject_friend.return_value = _parse_result(200, json.dumps({"code": 200, **fields}), {})
                self.assertEqual(self.run_decision([self.incoming], [])[1], 409)
                self.social.agree_friend.return_value = _parse_result(200, "true", {})
                accepted = dict(self.incoming, agree="1")
                self.social.friends.return_value = failed([accepted])
                self.assertEqual(self.run_decision([self.incoming], [], reject=False)[1], 409)
                self.social.friends.return_value = self.page([self.incoming])
                self.assertEqual(self.run_decision([self.incoming], failed([accepted]), reject=False)[1], 409)

    def test_missing_and_conflicting_identifiers_do_not_even_fetch(self):
        for invalid in ({"uid": ""}, {"uid": "42"}, {"apply_id": ""}, {"id": "another"},
                        {"page": "0"}, {"page": "0x1"}, {"page": "100001"}):
            result, status = self.run_decision(**invalid)
            self.assertFalse(result["ok"])
            self.assertEqual(status, 400)
        self.social.friend_apply_list.assert_not_called()

    def test_failed_partial_and_unchanged_list_are_not_confirmation(self):
        failed = ApiResult(False, 503, "false", data=False)
        result, status = self.run_decision(failed)
        self.assertEqual(status, 503)
        self.social.reject_friend.assert_not_called()
        for after in (failed, ApiResult(True, 200, "OK", data="OK"), [self.incoming], [{}],
                      [dict(self.incoming, agree="1")], [dict(self.incoming, id="new")]):
            result, status = self.run_decision([self.incoming], after)
            self.assertEqual(status, 409)
            self.assertFalse(result["verified"])
        self.social.reject_friend.return_value = ApiResult(False, 500, "failed")
        self.assertFalse(self.run_decision([self.incoming], [])[0]["ok"])

    def test_page_boundaries_and_explicit_rejections(self):
        for after in ([dict(self.incoming, status="rejected")],
                      ApiResult(False, 200, "false", data=False)):
            result, _ = self.run_decision([self.incoming], after)
            self.assertTrue(result["verified"])
        result, _ = self.run_decision([self.incoming], [], [self.incoming], page="6")
        self.assertFalse(result["ok"])
        self.assertEqual([c.args[0] for c in self.social.friend_apply_list.call_args_list[-3:]],
                         ["6", "6", "5"])
        self.social.reject_friend.return_value = ApiResult(False, 200, "", kind="empty")
        self.assertTrue(self.run_decision([self.incoming], [])[0]["ok"])

    def test_transport_timeouts_never_resubmit_a_decision(self):
        with self.assertLogs(BFF.LOGGER, level="WARNING"):
            self.assertEqual(self.run_decision(TimeoutError())[1], 503)
            self.social.reject_friend.assert_not_called()
            self.social.reject_friend.side_effect = TimeoutError()
            result, _ = self.run_decision([self.incoming], [])
            self.assertFalse(result["verified"])
            self.social.reject_friend.assert_called_once_with("9")
            result, _ = self.run_decision([self.incoming], [dict(self.incoming, status="rejected")])
            self.assertTrue(result["verified"])
            self.assertEqual(self.social.reject_friend.call_count, 2)

    def test_accept_sends_the_checked_application_record_not_the_applicant(self):
        row = dict(self.incoming, id="913457", userInfoList={"id": "9"})
        accepted = False

        def call(action, **fields):
            nonlocal accepted
            if action == "Friendsapply0":
                self.assertEqual(fields, {"uid": "42", "pageIndex": "3"})
                return self.page([dict(row, agree="1" if accepted else "0")])
            if action == "getAddFriend":
                return self.page([])
            self.assertEqual(action, "agreefriend0")
            accepted = fields == {"id": row["id"]}
            return ApiResult(True, 200, "T", data=True)

        client = Mock(session=self.app.session)
        client.call.side_effect = call
        self.app.social = SocialAPI(client)
        result, status = BFF._decide_friend_request(
            self.app, dict(self.body, apply_id=row["id"], page="3"), reject=False,
        )
        self.assertEqual(status, 200)
        self.assertTrue(result["verified"])
        self.assertEqual(result["application_status"], "accepted")
        writes = [c.kwargs for c in client.call.call_args_list if c.args[0] == "agreefriend0"]
        self.assertEqual(writes, [{"id": "913457"}])

    def test_delayed_acceptance_rechecks_the_same_request_without_writing_again(self):
        self.social.agree_friend.return_value = ApiResult(True, 200, "T", data=True)
        with patch.object(BFF.time, "sleep"):
            result, status = self.run_decision(
                [self.incoming], [self.incoming], [dict(self.incoming, agree="1")],
                page="3", reject=False,
            )
        self.assertTrue(result["verified"])
        self.assertEqual(status, 200)
        self.assertEqual([c.args for c in self.social.friend_apply_list.call_args_list], [("3",)] * 3)
        self.social.agree_friend.assert_called_once_with("req-1")

    def test_pending_or_replaced_application_does_not_authorize_after_an_ack(self):
        self.social.agree_friend.return_value = ApiResult(True, 200, "T", data=True)
        for last in ([self.incoming], [], [dict(self.incoming, agree="1", id="new")],
                     [dict(self.incoming, agree="1", yourid="80")], TimeoutError()):
            with self.subTest(last=last), patch.object(BFF.time, "sleep"):
                self.social.agree_friend.reset_mock()
                result, status = self.run_decision([self.incoming], [self.incoming], last, reject=False)
                self.assertEqual(status, 409)
                self.assertFalse(result["verified"])
                self.social.agree_friend.assert_called_once_with("req-1")

    def test_disappearance_cannot_authorize_a_conversation(self):
        result, code = self.run_decision([self.incoming], [], reject=False)
        self.assertFalse(result["ok"])
        self.assertEqual(code, 409)
        self.social.agree_friend.assert_called_once_with("req-1")
        self.social.reject_friend.assert_not_called()


class FriendRequestBffContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.old_store = BFF.STORE
        BFF.STORE = SimpleNamespace()

    def tearDown(self) -> None:
        BFF.STORE = self.old_store

    @staticmethod
    def _run(payload: dict[str, object]):
        calls: list[tuple[str, str]] = []
        limiter_calls: list[tuple[str, str, int, float]] = []
        result = ApiResult(True, 200, "true", data=True)
        app = SimpleNamespace(
            session=SimpleNamespace(uid="42"),
            social=SimpleNamespace(
                add_friend=lambda uid, leave_word: calls.append((uid, leave_word)) or result,
            ),
        )
        web_user = SimpleNamespace(app=app)

        class Harness:
            path = "/api/social/add-friend"

            def __init__(self) -> None:
                self.response = None

            def _check_api_origin(self):
                return True

            def body(self):
                return payload

            def sid(self):
                return "sid-friend-request"

            def user(self, _sid):
                return web_user

            def _allow_sensitive_action(self, action, key, *, limit, window_sec):
                limiter_calls.append((action, key, limit, window_sec))
                return True

            def ok(self, obj, status=200, **_kwargs):
                self.response = (status, obj)
                return self.response

        harness = Harness()
        BFF.Handler.do_POST(harness)
        return calls, limiter_calls, harness.response

    def test_add_friend_accepts_target_and_trimmed_message(self) -> None:
        calls, limiter_calls, response = self._run(
            {"uid": " 9 ", "leave_word": " 你好，想认识你 "}
        )

        self.assertEqual(calls, [("9", "你好，想认识你")])
        self.assertEqual(limiter_calls, [("friend-request", "42", 10, 60.0)])
        self.assertEqual(response[0], 200)
        self.assertTrue(response[1]["ok"])

    def test_add_friend_rejects_self(self) -> None:
        calls, limiter_calls, response = self._run({"uid": "42", "leave_word": "你好"})

        self.assertEqual(calls, [])
        self.assertEqual(limiter_calls, [])
        self.assertEqual(response[0], 400)
        self.assertFalse(response[1]["ok"])
        self.assertEqual(response[1]["error"], "不能申请添加自己为好友")

    def test_add_friend_rejects_message_over_100_characters(self) -> None:
        calls, limiter_calls, response = self._run(
            {"uid": "9", "leave_word": "好" * 101}
        )

        self.assertEqual(calls, [])
        self.assertEqual(limiter_calls, [])
        self.assertEqual(response[0], 400)
        self.assertFalse(response[1]["ok"])
        self.assertEqual(response[1]["error"], "好友申请留言不能超过 100 个字符")


class FriendRequestPersistenceContractTests(unittest.TestCase):
    def test_add_friend_maps_to_active_friend_request_relationship(self) -> None:
        source = (ROOT / "bbw_web" / "jobs.py").read_text(encoding="utf-8-sig")
        tree = ast.parse(source)
        assignment = next(
            node
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name)
                and target.id == "PRODUCT_RELATIONSHIP_MAP"
                for target in node.targets
            )
        )
        relationship_map = ast.literal_eval(assignment.value)

        self.assertEqual(
            relationship_map["/api/social/add-friend"],
            ("friend_request", "active"),
        )

    def test_rejection_only_resolves_the_exact_incoming_request_and_survives_late_snapshots(self):
        owner = uuid.uuid4()
        account = SimpleNamespace(id=uuid.uuid4(), upstream_uid="42")
        db, events, relations = Mock(), Mock(), Mock()
        db.scalar.return_value = None
        events.insert_idempotent.return_value = SimpleNamespace(id=uuid.uuid4())
        relations.upsert.side_effect = lambda **kw: SimpleNamespace(id=uuid.uuid4(), **kw)
        decision = {
            "path": "/api/social/reject-friend", "status": 200,
            "request": {"uid": "9", "apply_id": "req-1"},
            "response": {"ok": True, "verified": True, "application_status": "rejected"},
        }
        snapshot = dict(id="9", apply_id="req-1", direction="incoming", status="pending")

        @contextmanager
        def scope():
            yield db

        def ingest(*items):
            return ingest_social_snapshot(
                str(owner), str(account.id), "/api/social/friend-apply", {}, {"items": list(items)}
            )

        with (
            patch("bbw_web.jobs.session_scope", new=scope),
            patch("bbw_web.jobs._load_owner_binding", return_value=(SimpleNamespace(id=owner), account)),
            patch("bbw_web.jobs.ActivityEventRepository", return_value=events),
            patch("bbw_web.jobs.RelationshipRepository", return_value=relations),
        ):
            record_product_events_batch(str(owner), [
                dict(decision, response={"ok": False}),
                dict(decision, response={"ok": True, "verified": False}),
                dict(decision, status=409),
                decision,
            ])
            relations.upsert.assert_called_once()
            change = relations.upsert.call_args.kwargs
            self.assertEqual(change["kind"], "friend_request")
            self.assertEqual(change["status"], "inactive")
            self.assertEqual(change["subject_upstream_uid"], "9")
            self.assertEqual(change["extra_data"]["resolved_apply_id"], "req-1")
            db.scalar.return_value = SimpleNamespace(**change)
            late = ingest(
                snapshot, dict(snapshot, apply_id="req-2", status="rejected"),
                dict(snapshot, apply_id="req-3", direction="outgoing"),
            )
            self.assertEqual((late["relationships"], late["events"]), (0, 0))
            relations.upsert.assert_called_once()
            self.assertEqual(ingest(dict(snapshot, apply_id="req-4"))["relationships"], 1)
            self.assertEqual(relations.upsert.call_args.kwargs["status"], "active")

    def test_product_event_batch_reuses_owner_binding_and_transaction(self) -> None:
        owner_id = uuid.uuid4()
        db = Mock()
        user = SimpleNamespace(id=owner_id)
        account = SimpleNamespace(upstream_uid="42")
        event_repository = Mock()
        relationship_repository = Mock()
        payloads = [
            {"path": "/api/social/follow", "status": 200},
            {"path": "/api/social/visit", "status": 200},
        ]

        @contextmanager
        def fake_session_scope():
            yield db

        with (
            patch("bbw_web.jobs.session_scope", new=fake_session_scope),
            patch(
                "bbw_web.jobs._load_owner_binding", return_value=(user, account)
            ) as load_binding,
            patch(
                "bbw_web.jobs.ActivityEventRepository",
                return_value=event_repository,
            ),
            patch(
                "bbw_web.jobs.RelationshipRepository",
                return_value=relationship_repository,
            ),
            patch(
                "bbw_web.jobs._record_product_event_in_session",
                side_effect=[
                    {"event_id": "event-1", "relationship_id": "relation-1"},
                    {"event_id": "event-2", "relationship_id": None},
                ],
            ) as record_event,
        ):
            result = record_product_events_batch(str(owner_id), payloads)

        load_binding.assert_called_once_with(db, owner_id, None)
        self.assertEqual(record_event.call_count, 2)
        self.assertIs(
            record_event.call_args_list[0].kwargs["relationship_cache"],
            record_event.call_args_list[1].kwargs["relationship_cache"],
        )
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["relationship_updates"], 1)

    def test_product_event_batch_marks_conversations_read_off_request_path(self) -> None:
        owner_id = uuid.uuid4()
        db = Mock()
        user = SimpleNamespace(id=owner_id)
        account = SimpleNamespace(upstream_uid="42")
        event_repository = Mock()
        event_repository.insert_idempotent.return_value = SimpleNamespace(
            id=uuid.uuid4()
        )
        conversation_repository = Mock()
        conversation_repository.mark_peers_read.return_value = 2

        @contextmanager
        def fake_session_scope():
            yield db

        with (
            patch("bbw_web.jobs.session_scope", new=fake_session_scope),
            patch(
                "bbw_web.jobs._load_owner_binding", return_value=(user, account)
            ),
            patch(
                "bbw_web.jobs.ActivityEventRepository",
                return_value=event_repository,
            ),
            patch("bbw_web.jobs.RelationshipRepository", return_value=Mock()),
            patch(
                "bbw_web.jobs.ConversationRepository",
                return_value=conversation_repository,
            ),
        ):
            result = record_product_events_batch(
                str(owner_id),
                [
                    {
                        "path": "/api/im/read",
                        "status": 200,
                        "request": {"peers": ["9", "10", "9"]},
                        "response": {"ok": True, "read_peers": ["9", "10"]},
                    }
                ],
            )

        args = conversation_repository.mark_peers_read.call_args.args
        self.assertEqual(args, (owner_id, ["9", "10"]))
        self.assertIn("observed_at", conversation_repository.mark_peers_read.call_args.kwargs)
        self.assertEqual(result["conversations_marked_read"], 2)

    def test_accepting_or_observing_friend_closes_pending_request(self) -> None:
        source = (ROOT / "bbw_web" / "jobs.py").read_text(encoding="utf-8-sig")

        agree_block = source.split('if path == "/api/social/agree-friend":', 1)[
            1
        ].split("return {", 1)[0]
        self.assertIn('kind="friend_request"', agree_block)
        self.assertIn('status="inactive"', agree_block)
        self.assertIn('"resolved_as": "accepted"', agree_block)

        snapshot_block = source.split('if route == "/api/social/friends":', 1)[
            1
        ].split('if route in {"/api/social/visitors"', 1)[0]
        self.assertIn('kind="friend_request"', snapshot_block)
        self.assertIn('status="inactive"', snapshot_block)
        self.assertIn('"resolved_as": "accepted"', snapshot_block)


if __name__ == "__main__":
    unittest.main()


class FriendRequestDialogContractTests(unittest.TestCase):
    def test_add_friend_uses_accessible_in_page_dialog(self) -> None:
        html = (ROOT / "bbw_web" / "static" / "index.html").read_text(encoding="utf-8-sig")
        js = (ROOT / "bbw_web" / "static" / "app.js").read_text(encoding="utf-8")
        css = (ROOT / "bbw_web" / "static" / "app.css").read_text(encoding="utf-8")
        add_friend = js.split('if (action === "add-friend")', 1)[1].split('if (action === "friend-apply-load-more")', 1)[0]

        self.assertIn('id="friend-request-dialog"', html)
        self.assertIn('aria-labelledby="friend-request-title"', html)
        self.assertIn('maxlength="100"', html)
        self.assertIn('dialog.showModal()', js)
        self.assertIn('await requestFriendMessage(button)', add_friend)
        self.assertIn('aria-describedby="friend-request-context friend-request-count"', html)
        self.assertIn('await showRelationshipDialog(dialog, button)', js)
        self.assertIn('submit.disabled = !input.value.trim()', js)
        self.assertNotIn('window.prompt', add_friend)
        self.assertIn('.friend-request-dialog::backdrop', css)
