"""No external HTTP or real payment details: exercise the actual API boundary."""
import tempfile
from pathlib import Path
from unittest.mock import patch
import uuid

import httpx

from apk_provider_case import OwnerProviderCase, body
from bbw_protocol.modules.economy import EconomyAPI
from bbw_web import bff_server, withdrawal
from bbw_web.write_journal import StandaloneWalletJournal


class WalletReceipts(OwnerProviderCase):
    def setUp(self):
        super().setUp()
        self.user.app.economy = EconomyAPI(self.client)
        self.enterContext(patch.object(bff_server, "RECENT_MUTATIONS", {}))

    def withdraw(self, amount):
        return self.dispatch("/api/wallet/withdraw", json_data={
            "alipay": "fixture@example.invalid", "name": "模拟", "amount": amount,
        })

    def test_only_exact_positive_decimal_amounts_cross_the_provider_boundary(self):
        for bad in ("0", "0.000", "-1", "1e3", ".01", "12.345", "1.", "２", "90071992547409.92", True, 1.2):
            self.assertEqual(self.withdraw(bad)[1], 400, bad)
        self.assertFalse(self.requests)
        for submitted, expected in (("0.01", "0.01"), ("0.07", "0.07"), ("0012.3", "12.30")):
            self.replies.append(True)
            self.assertEqual(self.withdraw(submitted), ({"ok": True, "outcome": "accepted"}, 200))
            self.assertEqual(body(self.requests[-1])["transamount"], expected)

    def test_lost_or_contradictory_receipt_locks_other_tabs_even_after_guard_expires(self):
        for response in (httpx.ReadTimeout("lost"), httpx.Response(408), httpx.Response(502), "",
                         {"code": 200, "success": True, "result": {"ok": False}}, {"code": 504}):
            with self.subTest(response=response), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(bff_server, "WEB_META_DIR", Path(tmp)), patch.object(bff_server, "RECENT_MUTATIONS", {}):
                before = len(self.requests)
                self.replies.append(response)
                self.assertEqual(self.withdraw("1.00"), withdrawal.unknown())
                bff_server.RECENT_MUTATIONS.clear()
                self.assertEqual(self.withdraw("2.00"), withdrawal.unknown())
                self.assertEqual(len(self.requests), before + 1)
                self.assertTrue(StandaloneWalletJournal(Path(tmp), "42").pending_withdrawal())
                self.assertFalse(StandaloneWalletJournal(Path(tmp), "43").pending_withdrawal())

    def test_nonterminal_or_malformed_flags_keep_the_same_account_blocked(self):
        for response in (
            httpx.Response(202, json={"success": False}),
            {"code": 202, "success": False},
            {"ok": False, "status": "PENDING"},
            {"success": "pending"},
            {"success": False, "status": "SUCCESS"},
            {"success": False, "submitted": True},
            {"success": True, "submitted": False},
            {"success": False, "code": 200},
            {"success": False, "message": "提现申请已受理"},
            {"success": True, "status": "PROCESSING"},
            {"success": True, "status": 500},
            {"success": True, "data": {"status": 500}},
            {"ok": False, "pending": True},
            {"success": True, "processing": True},
            {"success": True, "result": "processing"},
            {"success": True, "result": 202},
            {"success": True, "data": 500},
            {"code": 403, "error": "pending", "success": False},
            {"code": 403, "error": 202},
            {"success": True, "data": {"queued": True}},
            {"success": True, "data": {"message": "处理中"}},
            {"success": True, "json": '{"status":"processing"}'},
            {"success": True, "message": "提现成功", "msg": "处理中"},
        ):
            with self.subTest(response=response), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(bff_server, "WEB_META_DIR", Path(tmp)), patch.object(bff_server, "RECENT_MUTATIONS", {}):
                before = len(self.requests)
                self.replies[:] = [response, True]
                first = self.withdraw("1.00")
                bff_server.RECENT_MUTATIONS.clear()
                second = self.withdraw("1.00")
                self.assertEqual(len(self.requests), before + 1)
                self.assertEqual((first, second), (withdrawal.unknown(), withdrawal.unknown()))
                self.assertTrue(StandaloneWalletJournal(Path(tmp), "42").pending_withdrawal())

    def test_final_provider_receipts_still_release_the_account(self):
        for response, terminal in (
            ({"success": False}, "rejected"),
            ({"ok": False, "status": "FAILED"}, "rejected"),
            ({"code": 403, "message": "余额不足"}, "rejected"),
            ({"code": 200, "message": "提现申请已提交"}, "accepted"),
            ({"success": True, "data": {"reference": "fixture"}}, "accepted"),
        ):
            with self.subTest(response=response):
                bff_server.RECENT_MUTATIONS.clear()
                self.replies.append(response)
                self.assertEqual(self.withdraw("1.00")[0]["outcome"], terminal)
                self.assertFalse(StandaloneWalletJournal(bff_server.WEB_META_DIR, "42").pending_withdrawal())

    def test_completed_request_id_is_never_reused(self):
        values = {"alipay": "fixture@example.invalid", "name": "模拟", "amount": "1.20"}
        request_id = str(uuid.uuid4())
        self.replies.append({"code": 403, "message": "余额不足"})
        journal = StandaloneWalletJournal(bff_server.WEB_META_DIR, "42")
        submit = lambda: withdrawal.submit(self.user.app, journal, values, request_id)
        self.assertEqual(submit()[0]["outcome"], "rejected")
        self.assertFalse(journal.pending_withdrawal())
        self.assertEqual(submit()[0]["outcome"], "duplicate")
        self.assertEqual(len(self.requests), 1)
