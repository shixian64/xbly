"""Offline deployment and measurement contracts for the web UX changes."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from bbw_prod.telemetry import measured_pool_map, request_telemetry_scope, snapshot_request_metrics
from bbw_protocol.telemetry import measure_upstream_call
from bbw_web.experience_metrics import ExperienceWindow
from tools import measure_web_entry
from tools.summarize_web_experience import summarize


ROOT = Path(__file__).resolve().parents[1]


class ExperienceMetricsTests(unittest.TestCase):
    def test_queued_text_sends_start_in_order_even_when_readers_keep_arriving(self):
        from bbw_web.store import RequestGate

        gate = RequestGate()
        first = gate.acquire_send()
        order = []
        count = 6
        entered = Event()
        wait = gate._condition.wait

        def observe_wait(*args, **kwargs):
            entered.set()
            return wait(*args, **kwargs)

        def send(index):
            lease = gate.acquire_send()
            try:
                order.append(index)
            finally:
                lease.release()

        with ThreadPoolExecutor(max_workers=count) as pool, patch.object(gate._condition, "wait", observe_wait):
            try:
                pending = []
                for index in range(count):
                    entered.clear()
                    pending.append(pool.submit(send, index))
                    self.assertTrue(entered.wait(2))
                gate.acquire_read().release()
                self.assertEqual(order, [])
            finally:
                first.release()
            for future in pending:
                future.result(timeout=2)
        self.assertEqual(order, list(range(count)))

    def test_slow_image_request_leaves_history_and_list_readable_without_parallel_senders(self):
        from bbw_web import bff_server
        from bbw_web.store import RequestGate

        account = SimpleNamespace(request_gate=RequestGate())

        def acquire(method, path):
            handler = SimpleNamespace(command=method, path=path, _held_user_lock=None)
            self.assertIs(bff_server.Handler.user(handler, "offline"), account)
            self.assertIsNotNone(handler._held_user_lock)
            return handler._held_user_lock

        def request(method, path, started):
            started.set()
            acquire(method, path).release()

        with patch.object(bff_server, "STORE", SimpleNamespace(require=lambda sid: account)), \
                ThreadPoolExecutor(max_workers=4) as pool:
            upload = acquire("POST", "/api/im/image/send")
            try:
                waiting = Event()
                text = pool.submit(request, "POST", "/api/im/rest/send", waiting)
                self.assertTrue(waiting.wait(2))
                for path in ("/api/im/messages?peer=9", "/api/im/conversations", "/api/im/live"):
                    pool.submit(request, "GET", path, Event()).result(timeout=2)
                self.assertFalse(text.done())
            finally:
                upload.release()
            text.result(timeout=2)

    def test_chat_send_shares_reads_but_serializes_with_sends_and_account_mutations(self):
        from bbw_web.bff_server import _request_lock_mode
        from bbw_web.store import RequestGate

        for kind in ("rest", "image", "media", "sticker"):
            self.assertEqual(_request_lock_mode("POST", f"/api/im/{kind}/send"), "send")
        self.assertEqual(_request_lock_mode("POST", "/api/social/blacklist-add"), "write")
        self.assertEqual(_request_lock_mode("POST", "/api/im/flash/send"), "write")
        self.assertEqual(_request_lock_mode("POST", "/api/im/rest/revoke"), "write")
        self.assertEqual(_request_lock_mode("GET", "/api/im/messages"), "read")
        gate = RequestGate()

        def attempt(acquire, entered):
            entered.set()
            lease = acquire()
            lease.release()

        with ThreadPoolExecutor(max_workers=3) as pool:
            history = gate.acquire_read()
            try:
                sender = pool.submit(gate.acquire_send).result(timeout=2)
            finally:
                history.release()
            try:
                # An active sender must not freeze a new incoming message read.
                pool.submit(attempt, gate.acquire_read, Event()).result(timeout=2)
                send_started, mutation_started = Event(), Event()
                second = pool.submit(attempt, gate.acquire_send, send_started)
                mutation = pool.submit(attempt, gate.acquire_write, mutation_started)
                self.assertTrue(send_started.wait(2) and mutation_started.wait(2))
                self.assertFalse(second.done())
                self.assertFalse(mutation.done())
            finally:
                sender.release()
                sender.release()
            mutation.result(timeout=2)
            second.result(timeout=2)
            block = gate.acquire_write()
            try:
                entering = Event()
                blocked = pool.submit(attempt, gate.acquire_send, entering)
                self.assertTrue(entering.wait(2))
                self.assertFalse(blocked.done())
            finally:
                block.release()
            blocked.result(timeout=2)

    def test_server_archive_ack_is_only_given_for_owned_history(self):
        from bbw_web.persistence import RuntimePersistence

        identity = SimpleNamespace(upstream_uid="42")
        rows = {"ok": True, "items": [{"id": "m", "from": "88", "text": "example"}]}
        for accepted in (True, False):
            owner = SimpleNamespace(
                _claim_response_digest=Mock(return_value=False),
                _queue_history_response=Mock(return_value=accepted),
            )
            result = RuntimePersistence.capture_product_response(
                owner, sid="test", identity=identity, method="GET", path="/api/im/messages",
                query={"peer": "88"}, request_data={}, response_data=rows, status=200, client_ip="127.0.0.1",
            )
            self.assertIs(result, accepted)
            owner._claim_response_digest.assert_not_called()
            owner._queue_history_response.assert_called_once()

    def test_visitor_count_windows_do_not_queue_relationship_imports(self):
        from bbw_web.persistence import RuntimePersistence

        identity = SimpleNamespace(user_id="owner", external_account_id="account", upstream_uid="42")
        owner = SimpleNamespace(
            _claim_response_digest=Mock(return_value=True), default_queue=Mock(), _queue_product_event=Mock(),
        )
        for query, response in [
            ({"summary": "1", "page": "4"}, {"ok": True, "count": 1, "visitor_keys": ["batch-key"]}),
            ({"page": "1"}, {"ok": True, "count": 1, "items": [{"id": "61"}]}),
        ]:
            RuntimePersistence.capture_product_response(
                owner, sid="test", identity=identity, method="GET", path="/api/social/visitors",
                query=query, request_data={}, response_data=response, status=200, client_ip="127.0.0.1",
            )
        owner.default_queue.enqueue.assert_called_once()
        self.assertEqual(owner.default_queue.enqueue.call_args.args[-1]["items"], [{"id": "61"}])
        self.assertEqual(owner._queue_product_event.call_count, 2)

    def test_friend_decisions_only_record_fixed_routes_and_response_counters(self):
        now = 0.0
        metrics = ExperienceWindow(lambda: now)
        for action in ("agree-friend", "reject-friend"):
            path = "/api/social/" + action
            metrics.observe("POST", path, 409, 280, {"uid": "private", "apply_id": "secret"})
            metrics.observe("POST", path + "?uid=private", 200, 280, {})
        now = 301
        data = metrics.observe("GET", "/readyz", 200, 2, {})
        self.assertNotIn("private", json.dumps(data))
        self.assertNotIn("secret", json.dumps(data))
        self.assertEqual({key: row["statuses"] for key, row in data["routes"].items()}, {
            "POST /api/social/agree-friend": {"409": 1},
            "POST /api/social/reject-friend": {"409": 1},
        })

    def test_window_counts_all_completed_requests_and_keeps_dynamic_fields_out(self):
        now = 0.0
        metrics = ExperienceWindow(lambda: now)
        path = "/api/im/messages"
        for code, elapsed in [(200, 29), (200, 999), (502, 1000), (429, 8000), (499, 20000)]:
            self.assertIsNone(metrics.observe("GET", path, code, elapsed, {
                "upstream_calls": 2, "gate_wait_ms": 20, "body": "sensitive",
            }))
        metrics.observe("GET", "/api/profile/sensitive", 200, 1000, {})
        metrics.observe("GET", path + "?peer=sensitive", 200, 1000, {})
        metrics.observe("DELETE", path, 200, 1000, {})
        now = 300
        window = metrics.observe("GET", path, 200, 1, {})
        self.assertNotIn("sensitive", json.dumps(window))
        self.assertEqual(list(window["routes"]), ["GET " + path])
        row = window["routes"]["GET " + path]
        self.assertEqual(row["count"], 5)
        self.assertEqual(row["upstream_calls"], 10)
        self.assertEqual(row["gate_wait_ms"], 100)
        self.assertEqual(row["4xx"], 2)
        self.assertEqual(row["5xx"], 1)
        self.assertEqual(row["429"], 1)
        self.assertEqual(row["499"], 1)
        self.assertEqual(row["statuses"], {"200": 2, "502": 1, "429": 1, "499": 1})
        self.assertEqual(sum(row["hist"]), 5)
        self.assertEqual(sum(row["hist"][window["bounds_ms"].index(1000) + 1:]), 3)
        now = 601
        second = metrics.observe("GET", "/readyz", 200, 3, {})
        self.assertEqual(second["routes"]["GET " + path]["count"], 1)
        now = 902
        self.assertIsNone(metrics.observe("GET", "/livez", 200, 4, {}))

    def test_log_report_merges_histograms_not_percentiles_and_discards_untrusted_fields(self):
        now = 0
        metrics = ExperienceWindow(lambda: now)
        route = "GET /api/im/messages"
        lines = ['INFO: {"event":"web_experience_window","bounds_ms":[]}\n', 'web_experience_window {\n']
        for timings in [[4] * 18 + [1000], [15000]]:
            for elapsed in timings:
                metrics.observe("GET", "/api/im/messages", 502 if elapsed == 15000 else 200, elapsed, {"upstream_calls": 2})
            now += 301
            data = metrics.observe("GET", "/readyz", 200, 1, {})
            row = data["routes"][route]
            row["secret"] = "not-a-metric"
            data["routes"][route + "?secret"] = row
            data["routes"]["GET /api/me"] = dict(row, count=100)
            lines.append("2026-12-23T00:00:00Z INFO: " + json.dumps(data))
        result = summarize(lines)
        self.assertEqual(result["windows"], 2)
        self.assertEqual(result["rejected_windows_or_rows"], 6)
        self.assertEqual(list(result["routes"]), [route])
        self.assertNotIn("secret", json.dumps(result))
        self.assertNotIn("not-a-metric", json.dumps(result))
        row = result["routes"][route]
        self.assertEqual((row["count"], row["5xx"], row["slow_ge_1s"], row["slow_pct"]), (20, 1, 2, 10))
        self.assertEqual(row["p50_ms"], "[0,50)")
        self.assertEqual(row["p95_ms"], "[1000,1500)")
        self.assertEqual(row["mean_upstream_calls"], 2)
        self.assertEqual(row["statuses"], {"200": 19, "502": 1})
        self.assertEqual(summarize([])["routes"], {})

    def test_send_report_separates_pending_and_legacy_windows_and_rejects_untrusted_codes(self):
        now = 0
        metrics = ExperienceWindow(lambda: now)
        route = "POST /api/im/rest/send"
        for status in (200, 202, 200, 409):
            metrics.observe("POST", "/api/im/rest/send", status, 123, {})
        now = 301
        data = metrics.observe("GET", "/readyz", 200, 1, {})
        lines = [json.dumps(data)]
        row = data["routes"][route]
        del row["statuses"]
        lines.append(json.dumps(data))
        for statuses in ({"private": 4}, {"202": 3}, {"200": True, "202": 3}, ["private"]):
            row["statuses"] = statuses
            lines.append(json.dumps(data))
        result = summarize(lines)
        self.assertEqual(result["routes"][route]["statuses"], {"200": 2, "202": 1, "409": 1, "untracked": 4})
        self.assertEqual(result["rejected_windows_or_rows"], 4)
        self.assertNotIn("private", json.dumps(result))

    def test_entry_comparison_uses_a_fresh_connection_then_keepalive_without_credentials(self):
        home, live = Mock(status=200), Mock(status=200)
        home.read.return_value = b'<script src="/static/app.js?v=test"></script>'
        home.getheader.return_value = "app;dur=2.4"
        live.read.return_value = b'{"ok":true}'
        live.getheader.return_value = "app;dur=1.23"
        with patch.object(measure_web_entry, "HTTPSConnection") as factory:
            conn = factory.return_value
            conn.getresponse.side_effect = [home, live]
            with patch.object(measure_web_entry, "perf_counter", side_effect=[0, .5, 1.5, 2, 2.4]):
                row = measure_web_entry.sample(measure_web_entry.PRIMARY)
            self.assertTrue(row["ok"])
            self.assertEqual((row["connect_ms"], row["home_ttfb_ms"], row["live_ttfb_ms"]), (500, 1500, 400))
            factory.assert_called_once_with(measure_web_entry.PRIMARY, timeout=10)
            conn.connect.assert_called_once()
            conn.close.assert_called_once()
            self.assertEqual([args.args for args in conn.request.call_args_list], [("GET", "/"), ("GET", "/livez")])
            for call in conn.request.call_args_list:
                self.assertEqual(list(call.kwargs["headers"]), ["User-Agent"])
            with self.assertRaises(ValueError):
                measure_web_entry.sample("other.invalid")
            home.status = 302
            conn.getresponse.side_effect = [home]
            failed = measure_web_entry.sample(measure_web_entry.CANARY)
            self.assertEqual(failed["error"], "home_http_302")
            self.assertFalse(failed["ok"])
        report = measure_web_entry.summary([row, failed, {**row, "home_app_ms": 6}])
        self.assertEqual((report["complete"], report["failed"]), (2, 1))
        self.assertEqual((report["home_app_ms_p50"], report["home_app_ms_p95"]), (2.4, 6))

    def test_thread_pool_reports_calls_without_cross_request_state(self):
        def lookup(uid):
            if uid == "cached":
                return uid
            with measure_upstream_call():
                with measure_upstream_call():
                    return uid

        peers = ["one", "cached", "two", "three"]
        with ThreadPoolExecutor(max_workers=3) as pool:
            with request_telemetry_scope() as state:
                self.assertEqual(measured_pool_map(pool, lookup, peers), peers)
                self.assertEqual(snapshot_request_metrics(state)["upstream_calls"], 3)
            with request_telemetry_scope() as new:
                self.assertEqual(measured_pool_map(pool, lookup, ["cached"]), ["cached"])
                self.assertEqual(snapshot_request_metrics(new)["upstream_calls"], 0)

    def test_session_preferences_use_a_boolean_and_keep_cookie_headers(self):
        from bbw_web.api import _replace_captured_json, _session_preferences

        self.assertEqual(_session_preferences(None), {})
        self.assertEqual(_session_preferences(SimpleNamespace(show_all_conversations="false")), {})
        for value in (True, False):
            fields = _session_preferences(SimpleNamespace(show_all_conversations=value))
            headers, raw = _replace_captured_json(
                [("Set-Cookie", "test=1; HttpOnly"), ("Content-Length", "1")],
                {"ok": True, **fields},
            )
            self.assertIs(json.loads(raw)["show_all_conversations"], value)
            self.assertIn(("Set-Cookie", "test=1; HttpOnly"), headers)
            self.assertEqual(dict(headers)["Content-Length"], str(len(raw)))
            self.assertIn(("Cache-Control", "no-store"), headers)

    def test_provider_5xx_does_not_evict_the_only_healthy_slot(self):
        for filename in ("Caddyfile", "docker/Caddyfile.backend"):
            with self.subTest(config=filename):
                config = (ROOT / filename).read_text(encoding="utf-8")
                self.assertNotIn("unhealthy_status 5xx", config)
                self.assertIn("health_uri /readyz", config)
                self.assertIn("health_status 200", config)
                self.assertIn("fail_duration 5s", config)
                self.assertIn("max_fails 1", config)
                if filename == "docker/Caddyfile.backend":
                    encoders = [s.strip() for s in config.splitlines() if s.strip().startswith("encode ")]
                    self.assertEqual(encoders, ["encode /static/* zstd gzip"])
