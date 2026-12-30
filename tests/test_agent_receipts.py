"""Exercise the fixed provider actions without a live account."""
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx

from apk_provider_case import OwnerProviderCase
from bbw_agent import action_executor as actions
from bbw_protocol.modules.social import SocialAPI


class AgentActionReceipts(OwnerProviderCase):
    def setUp(self):
        super().setUp()
        self.user.app.social = SocialAPI(self.client)
        self.identity.owner_user_id = self.identity.user_id
        self.persistence = SimpleNamespace()
        self.enterContext(patch.object(actions, "_provider_web_user", return_value=self.user))
        self.enterContext(patch.object(actions, "_close_restored_web_user"))
        self.enterContext(patch.object(actions, "_ensure_not_blocked"))

    def execute(self, response, action=actions.PUBLISH_TEXT_POST):
        publish = action == actions.PUBLISH_TEXT_POST
        self.replies.append(response)
        before = len(self.requests)
        try:
            return actions.execute_account_action(
                identity=self.identity, persistence=self.persistence, action_type=action,
                target_upstream_uid="" if publish else "234567",
                content="模拟发布" if publish else "", idempotency_key="fixture-action",
            )
        finally:
            self.assertEqual(len(self.requests), before + 1)

    def test_gateway_failures_and_contradictory_receipts_never_confirm_a_write(self):
        for action in (actions.PUBLISH_TEXT_POST, actions.FOLLOW_USER, actions.REQUEST_FRIEND):
            for response in (
                *(httpx.Response(status, json={"message": "timeout"}) for status in (408, 502, 504)),
                httpx.ReadTimeout("lost"), {"code": 504}, {"code": 200, "data": {"ok": False}},
            ):
                with self.subTest(action=action, response=response):
                    with self.assertRaises(actions.AccountActionError) as error:
                        self.execute(response, action)
                    self.assertTrue(error.exception.outcome_unknown, error.exception.code)

    def test_decline_is_final_while_provider_acceptance_can_be_archived(self):
        for action in (actions.PUBLISH_TEXT_POST, actions.FOLLOW_USER, actions.REQUEST_FRIEND):
            with self.subTest(action=action):
                with self.assertRaises(actions.AccountActionError) as error:
                    self.execute({"code": 403, "message": "未实名"}, action)
                self.assertFalse(error.exception.outcome_unknown)
                self.assertEqual(self.execute({"code": 200, "message": "成功"}, action).action_type, action)
        self.assertTrue(self.execute({"code": 200, "message": "已提交审核"}).created)

    def test_acknowledged_follow_with_failed_local_archive_needs_review(self):
        archive = Mock(side_effect=RuntimeError("local transaction failed"))
        self.persistence.remember_agent_external_social_action = archive
        with self.assertRaises(actions.AccountActionError) as error:
            self.execute({"code": 200}, actions.FOLLOW_USER)
        self.assertTrue(error.exception.outcome_unknown)
        self.assertEqual(error.exception.code, "external_social_archive_failed")
        archive.assert_called_once()
