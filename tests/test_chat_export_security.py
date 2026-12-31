from __future__ import annotations

import csv
import io
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from bbw_web import bff_server


class ChatExportCsvSecurityTests(unittest.TestCase):
    def export(self, raw, *, allowed=True, jd=False, status=200, **params):
        result = SimpleNamespace(ok=status == 200, status=status, raw=raw, kind="text", headers={"content-type": "text/csv"})
        upstream = Mock(return_value=result)
        user = SimpleNamespace(app=SimpleNamespace(im=SimpleNamespace(export_chat_record=upstream)))
        if jd:
            user.native = SimpleNamespace(jd_chat=SimpleNamespace(history=Mock()))

        class Handler:
            path = "/api/im/export"
            response = None

            def _check_api_origin(self):
                return True

            def body(self):
                return {"peer": "9", **params}

            def sid(self):
                return "test-session"

            def user(self, _sid):
                return user

            def _send(self, status, body, content_type, **kwargs):
                self.response = (status, body, content_type, kwargs)

            def ok(self, payload, status=200, **kwargs):
                self.response = (status, payload, "application/json", kwargs)

        handler = Handler()
        with patch.object(bff_server, "STORE", SimpleNamespace()), patch.object(
            bff_server.Handler, "can_view_message_peer", return_value=allowed,
        ):
            bff_server.Handler.do_POST(handler)
        return handler.response, upstream

    def test_upstream_csv_formula_cells_are_neutralized(self):
        malicious = ["=1+1", "+1+1", "-1+1", "@SUM(1)", "  =1+1", "\t=1+1", "\r=1+1", "\n=1+1"]
        buffer = io.StringIO(newline="")
        csv.writer(buffer).writerows([["nickname", "message"], *[[text, text] for text in malicious]])
        response, _upstream = self.export("\ufeff" + buffer.getvalue())
        self.assertEqual(response[0], 200)
        decoded = response[1].decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(decoded, newline="")))
        for original, row in zip(malicious, rows[1:]):
            self.assertEqual(row, ["'" + original, "'" + original])
        self.assertTrue(response[1].startswith(b"\xef\xbb\xbf"))
        self.assertEqual(response[2], "text/csv; charset=utf-8")

    def test_normal_quotes_commas_and_multiline_content_are_preserved(self):
        rows = [["nickname", "message"], ["normal", 'line 1, "quoted"\r\nline 2'], ["other", "'already text"]]
        buffer = io.StringIO(newline="")
        csv.writer(buffer).writerows(rows)
        response, upstream = self.export(buffer.getvalue())
        actual = list(csv.reader(io.StringIO(response[1].decode("utf-8"), newline="")))
        self.assertEqual(actual, rows)
        upstream.assert_called_once_with(to_account="9", page="1", page_size="100", export="1")

    def test_malformed_upstream_csv_is_not_served_unsanitized(self):
        response, _upstream = self.export('nickname,message\r\nname,"=1+1')
        self.assertEqual(response[0], 502)
        self.assertFalse(response[1]["ok"])
        self.assertEqual(response[2], "application/json")

    def test_unauthorized_export_never_calls_provider(self):
        response, upstream = self.export('nickname,message\r\nname,=1+1', allowed=False)
        self.assertEqual(response[0], 403)
        upstream.assert_not_called()

    def test_web_page_counts_csv_records_not_lines_and_binds_peer(self):
        raw = '\ufeff时间,内容\r\n10:01,"两行, ""引号""\r\n下一行"\r\n10:02,=1+2\r\n'
        response, upstream = self.export(
            raw, format="csv-page", page=3, page_size=2, from_account="other", to_account="third",
        )
        upstream.assert_called_once_with(to_account="9", page="3", page_size="2", export="1")
        self.assertEqual(response[0], 200)
        self.assertEqual(response[1], {
            "ok": True, "format": "csv-page", "peer": "9", "page": 3, "has_more": True,
            "columns": ["时间", "内容"], "rows": [["10:01", '两行, "引号"\r\n下一行'], ["10:02", "'=1+2"]],
        })
        for body in ("", "10:03,末条\r\n"):
            response, _ = self.export("时间,内容\r\n" + body, format="csv-page", page=4, page_size=2)
            self.assertFalse(response[1]["has_more"])

    def test_jd_uses_history_only_after_peer_authorization(self):
        for allowed in (False, True):
            response, upstream = self.export("", allowed=allowed, jd=True, format="csv-page")
            upstream.assert_not_called()
            self.assertEqual(response[0], 200 if allowed else 403)
            if allowed:
                self.assertEqual(response[1], {"ok": True, "format": "history", "peer": "9"})

    def test_invalid_paged_csv_cannot_look_like_the_last_page(self):
        for raw in ('时间,内容\r\nname,"未结束', '时间,内容\r\n缺列', '<html>登录过期</html>'):
            response, _ = self.export(raw, format="csv-page")
            self.assertEqual(response[0], 502)
            self.assertFalse(response[1]["ok"])

    def test_paged_export_respects_upstream_denials_and_backoff(self):
        for status in (401, 403, 429):
            response, _ = self.export("", status=status, format="csv-page")
            self.assertEqual(response[0], 429 if status == 429 else 403)
            self.assertFalse(response[1]["ok"])
            self.assertNotIn("format", response[1])

    def test_export_probes_capped_jd_pages_without_changing_normal_scrolling(self):
        row = {"fromUserId": 9, "toUserId": 42, "messageId": "m1", "content": "test", "timestamp": 1800000000123}
        envelope = bff_server._jd_message_envelope
        self.assertFalse(envelope([row], "42", "9", page_size=200)["has_more"])
        for page, more in (([row], True), ([], False), ({"items": [row], "hasMore": False}, False)):
            result = envelope(page, "42", "9", page_size=200, probe_short_pages=True)
            self.assertIs(result["has_more"], more)
        filtered = envelope([dict(row, fromUserId=700)], "42", "9", page_size=200, probe_short_pages=True)
        self.assertFalse(filtered["history_verified"])

    def test_native_export_probe_requires_a_short_unfiltered_window_and_cannot_leak_notices(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult
        from bbw_web import jd_messages

        def row(index):
            return {"messageId": f"m{index}", "fromUserId": 42, "toUserId": 9,
                    "sequence": index, "timestamp": 1700000000000 + index}

        sample = [row(i) for i in range(1, 21)]
        notice = {**row(0), "fromUserId": 0, "toUserId": 42, "type": "SYSTEM", "content": "hidden notice"}
        for raw, expected in ((sample, True), ([row(1), notice], True), ([notice], False),
                              (sample + [row(21)], False), (sample + [notice], False),
                              ([row(1), row(1)], False), ([row(1), {}], False),
                              ([row(1), {**row(2), "toUserId": 99}], False),
                              ([row(1), {**notice, "type": "TEXT"}], False),
                              ([row(1), {**notice, "toUserId": 77}], False),
                              ({"data": sample, "hasMore": True}, False)):
            result = JdChatResult(True, 200, raw)
            items = jd_messages.message_envelope(result, "42", "9", require_exact_pair=True)["items"]
            self.assertEqual(jd_messages.verified_export_tail(result, "42", "9", items), expected)
            self.assertNotIn("hidden notice", str(items))

        history = Mock(return_value=JdChatResult(True, 200, [row(1), notice]))
        user = SimpleNamespace(
            uid="42", role="user", is_admin=False, authentication_source="upstream",
            app=SimpleNamespace(session=SimpleNamespace(uid="42"), im=SimpleNamespace()),
            native=SimpleNamespace(jd_chat=SimpleNamespace(history=history)),
        )
        handler = SimpleNamespace(
            path="/api/im/messages?peer=9&export=1&export_probe=1&before_seq=2&before=1700000000002",
            _check_api_origin=lambda: True, sid=lambda: "sid", user=lambda sid: user,
            ok=lambda payload, status=200, **kw: (status, payload),
        )
        with patch.object(bff_server, "STORE", SimpleNamespace()), patch.object(
            bff_server.Handler, "can_view_message_peer", return_value=True,
        ):
            status, payload = bff_server.Handler.do_GET(handler)
            self.assertEqual((status, history.call_args.kwargs["limit"]), (200, 21))
            self.assertTrue(payload["export_tail_verified"])
            self.assertFalse(payload["has_more"])
            self.assertEqual([i["id"] for i in payload["items"]], ["m1"])
            handler.path = "/api/im/messages?peer=9&export_probe=1"
            status, payload = bff_server.Handler.do_GET(handler)
            self.assertEqual(history.call_args.kwargs["limit"], 200)
            self.assertNotIn("export_tail_verified", payload)

    def test_exported_history_does_not_change_transport_on_an_interrupted_page(self):
        from bbw_protocol.adapters.jd_chat import JdChatResult

        row = {"fromUserId": 42, "toUserId": 9, "messageId": "m1", "timestamp": 1800000000123}
        history = Mock(side_effect=[
            JdChatResult(True, 200, [row]), JdChatResult(False, 403), JdChatResult(False, 503),
            JdChatResult(False, 429), TimeoutError("offline"),
            JdChatResult(False, 200, {"code": "403"}), JdChatResult(False, 200, {"code": 429}),
        ])
        compatibility = Mock()
        user = SimpleNamespace(
            uid="42", role="user", is_admin=False, authentication_source="upstream",
            app=SimpleNamespace(session=SimpleNamespace(uid="42"), im=SimpleNamespace(history_messages=compatibility)),
            native=SimpleNamespace(jd_chat=SimpleNamespace(history=history)),
        )
        handler = SimpleNamespace(
            path="/api/im/messages?peer=9&export=1&before=1800000000456", _check_api_origin=lambda: True,
            sid=lambda: "sid", user=lambda sid: user, ok=lambda payload, status=200, **kw: (status, payload),
        )
        with patch.object(bff_server, "STORE", SimpleNamespace()), patch.object(
            bff_server.Handler, "can_view_message_peer", return_value=True,
        ), patch.object(bff_server, "_tim_roaming_message_envelope") as roaming:
            status, payload = bff_server.Handler.do_GET(handler)
            self.assertEqual(status, 200)
            self.assertTrue(payload["has_more"])
            self.assertEqual(history.call_args.kwargs["before"], 1800000000456)
            for expected in (403, 502, 429, 502, 403, 429):
                status, payload = bff_server.Handler.do_GET(handler)
                self.assertEqual(status, expected)
                self.assertFalse(payload["ok"])
            roaming.assert_not_called()
            compatibility.assert_not_called()


if __name__ == "__main__":
    unittest.main()
