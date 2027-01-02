"""Offline browser regression tests for the real /#/msg entry point.

Set XBLY_LAYOUT_ENGINE=webkit or chromium to require a given Playwright engine.
Requests are fulfilled in an isolated context; no login, server, or live data is needed.
"""
from base64 import b64decode
import csv
from itertools import permutations
import os
from pathlib import Path
import time
import unittest
from urllib.parse import parse_qs, urlsplit

STATIC = Path(__file__).resolve().parents[1] / "bbw_web" / "static"
# Exercise the dormant optional UI only when the mock server explicitly offers it.
SUGGESTIONS_ON = {
    "ready": True, "chat_suggestions_available": True, "chat_suggestions_enabled": True,
}
NAME = "海边日落和一只小猫"
PIXEL_PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class ClientLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine = os.environ.get("XBLY_LAYOUT_ENGINE", "webkit")
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            if "XBLY_LAYOUT_ENGINE" in os.environ:
                raise
            raise unittest.SkipTest("Install Playwright to run the offline layout tests")
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        browser_type = {"webkit": pw.webkit, "chromium": pw.chromium}[engine]
        override = os.environ.get("XBLY_WEBKIT_EXE") if engine == "webkit" else None
        if "XBLY_LAYOUT_ENGINE" not in os.environ and not Path(override or browser_type.executable_path).exists():
            raise unittest.SkipTest("Install Playwright WebKit or select XBLY_LAYOUT_ENGINE=chromium")
        cls.browser = browser_type.launch(executable_path=override or None)
        cls.addClassCleanup(cls.browser.close)

    def open_page(
        self, width=375, height=667, *, route="msg", mobile=True, login=False,
        fail=None, hold_list=None, hold_older=None, intercept=None, init_script=None, account_port=None,
        enforce_csp=False,
    ):
        if enforce_csp or account_port:
            from bbw_web.api import HTML_CSP

            # The loopback fixture uses plain HTTP; don't upgrade its test
            # socket to TLS. On the HTTPS fixture apply the exact served policy.
            csp = HTML_CSP.removesuffix("; upgrade-insecure-requests") if account_port else HTML_CSP
        else:
            csp = None
        origin = f"http://127.0.0.1:{int(account_port)}" if account_port else "https://xbly.test"
        host = urlsplit(origin).netloc
        context = self.browser.new_context(
            viewport={"width": width, "height": height}, is_mobile=mobile,
            has_touch=mobile, locale="zh-CN", service_workers="block",
        )
        self.addCleanup(context.close)
        if init_script:
            context.add_init_script(init_script)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])
        page.set_default_timeout(6000)

        def respond(request):
            url = urlsplit(request.request.url)
            path = url.path
            if url.scheme == "blob" and path.startswith(origin + "/"):
                # WebKit exposes local previews to routing, unlike Chromium.
                return request.continue_()
            if url.netloc != host:
                return request.abort()
            if path in (
                "/", "/static/theme.css", "/static/app.css", "/static/message-delivery.js", "/static/app.js",
                "/static/logout-guard.js",
                "/static/account-tools.js", "/static/profile-showcase.js", "/static/moment-attachments.js",
                "/static/chat-attachment-review.js", "/static/chat-export.js",
                "/static/personal-plan.js", "/static/report-editor.js", "/static/voice-playback.js", "/static/voice-local.js",
                "/static/favicon.svg", "/static/avatar-default.svg", "/static/riverside.svg", "/static/profile-bay.svg",
            ):
                filename = "index.html" if path == "/" else path.rsplit("/", 1)[1]
                if csp and path == "/":
                    return request.fulfill(path=STATIC / filename, headers={"Content-Security-Policy": csp})
                return request.fulfill(path=STATIC / filename)
            if not path.startswith("/api/"):
                return request.fulfill(status=404, body="")
            if intercept and intercept(request, url):
                return
            if hold_older is not None and path == "/api/im/messages" and "before=" in url.query:
                hold_older.append(request)
                page.evaluate("() => { window.testOlderRequestHeld = true; }")
                return
            if hold_list is not None and path == "/api/im/conversations":
                hold_list.append(request)
                return
            if fail and path in fail:
                return request.fulfill(status=503, json={"ok": False, "error": "临时不可用"})
            payload = {"ok": True, "items": []}
            now = int(time.time())
            if path == "/api/me":
                payload["user"] = {"logged_in": not login, "nickname": "测试窗口", "uid": "88001"}
            elif path == "/api/im/message-policy":
                payload.update(allowed_peers=["88002", "88099"], blocked_peers=[], match_peers=[])
            elif path == "/api/profile/user":
                payload["items"] = [{"id": "88002", "uid": "88002", "nickname": NAME}]
            elif path == "/api/im/conversations":
                payload["items"] = [{
                    "peer_id": "88002", "uid": "88002", "nickname": NAME, "timestamp": now - 100,
                    "last_message": "测试消息", "user": {"uid": "88002", "nickname": NAME},
                }]
            elif path == "/api/im/messages":
                payload["items"] = [
                    {"id": str(9900 + i), "peer": "88002", "from_user_id": "88002",
                     "to_user_id": "88001", "type": "text", "text": f"一条测试消息 {i}",
                     "timestamp": now - 100 + i}
                    for i in range(15)
                ]
            return request.fulfill(json=payload)

        context.route("**/*", respond)
        page.goto(origin + "/#/" + route)
        return page

    def wait_for_held(self, page, requests, count=1):
        # The request event can precede its asynchronous route callback.
        deadline = time.monotonic() + 3
        while len(requests) < count and time.monotonic() < deadline:
            page.wait_for_timeout(10)
        self.assertEqual(len(requests), count)

    @staticmethod
    def visual_viewport(page, height, top, scale=1):
        # A desktop engine has no real iPhone keyboard. Move the visible rectangle explicitly.
        page.evaluate("""async ([height, offsetTop, scale]) => {
          const v = window.visualViewport;
          for (const [key, value] of Object.entries({height, offsetTop, pageTop: window.scrollY + offsetTop, scale})) {
            Object.defineProperty(v, key, {configurable:true, value});
          }
          v.dispatchEvent(new Event('resize'));
          v.dispatchEvent(new Event('scroll'));
          await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
        }""", [height, top, scale])

    def test_startup_does_not_wait_for_assistant_or_block_im_on_a_slow_page(self):
        held = {}
        paths = []

        def intercept(request, url):
            paths.append(url.path)
            if url.path in ("/api/agent/status", "/api/profile/me"):
                held[url.path] = request
                return True
            if url.path == "/api/me":
                request.fulfill(json={
                    "ok": True, "user": {"logged_in": True, "uid": "88001"},
                    "show_all_conversations": True,
                })
                return True

        page = self.open_page(route="me", intercept=intercept)
        page.wait_for_function("() => S.route === 'me' && S.messagePolicyReady", timeout=3500)
        self.assertTrue(page.evaluate("S.showAllConversations"))
        self.assertNotIn("/api/preferences/conversations", paths)
        self.assertCountEqual(held, ["/api/agent/status", "/api/profile/me"])
        self.assertIn("/api/im/conversations", paths)
        held["/api/profile/me"].fulfill(json={"ok": True})
        page.locator(".profile-summary-card").wait_for()
        self.assertEqual(page.locator("#mine-tab-agent").count(), 0)
        held["/api/agent/status"].fulfill(json={"ok": True, "available": True})
        page.locator("#mine-tab-agent").wait_for(state="attached")

    @staticmethod
    def tap_visible_card(page, card):
        # Locator.tap waits for disabled buttons, masking a lost first tap.
        box = card.bounding_box()
        page.touchscreen.tap(box["x"] + box["width"] * 0.45, box["y"] + box["height"] / 2)

    def test_conversation_tap_waits_for_policy_and_only_opens_the_last_choice(self):
        held, history = [], []

        def intercept(request, url):
            if url.path == "/api/im/message-policy":
                held.append(request)
                return True
            if url.path == "/api/im/messages" and "summary=" not in url.query:
                history.append(parse_qs(url.query)["peer"][0])
            if url.path == "/api/im/conversations":
                request.fulfill(json={"ok": True, "items": [
                    {"peer_id": uid, "nickname": name, "last_message": "新消息", "timestamp": int(time.time()) - 50}
                    for uid, name in [("88002", NAME), ("88099", "春日")]
                ]})
                return True

        page = self.open_page(intercept=intercept)
        self.wait_for_held(page, held)
        for uid in ("88002", "88099", "88002"):
            card = page.locator(f'.conversation-card[data-uid="{uid}"]')
            self.tap_visible_card(page, card)
            self.assertEqual(page.locator('.conversation-card[aria-busy=true]').get_attribute("data-uid"), uid)
            self.assertEqual(page.evaluate("S.activePeer"), "")
            self.assertEqual(history, [])
        # Allow the independent startup sync to begin while policy is still
        # held. Otherwise its forced refresh can be mistaken for a second tap.
        page.wait_for_function("() => S.messageSyncTimer && !S.authenticatedServicesTimer")
        self.assertEqual(page.evaluate("S.activePeer"), "")
        self.assertEqual(history, [])
        held[0].fulfill(json={"ok": True, "allowed_peers": ["88002", "88099"]})
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        self.assertEqual(page.evaluate("S.activePeer"), "88002")
        self.assertEqual(history, ["88002"])
        self.assertEqual(len(held), 1)
        self.assertEqual(page.locator(".conversation-card[aria-busy=true]").count(), 0)

    def test_conversation_tap_cannot_bypass_block_or_reopen_after_leaving(self):
        for leave in (False, True):
            with self.subTest(leave=leave):
                held, history = [], []

                def intercept(request, url):
                    if url.path == "/api/im/message-policy":
                        held.append(request)
                        return True
                    if url.path == "/api/im/messages" and "summary=" not in url.query:
                        history.append(url.path)

                page = self.open_page(intercept=intercept)
                self.wait_for_held(page, held)
                card = page.locator(".conversation-card").first
                self.tap_visible_card(page, card)
                self.assertEqual(card.get_attribute("aria-busy"), "true")
                if leave:
                    page.locator('[data-route="me"]:visible').first.tap()
                    page.locator(".profile-summary-card").wait_for()
                held[0].fulfill(json={"ok": True, "allowed_peers": ["88002"],
                                      "blocked_peers": [] if leave else ["88002"]})
                page.wait_for_function("S.messagePolicyReady && !S.openingConversationPeer")
                if leave:
                    self.assertEqual(page.evaluate("S.route"), "me")
                else:
                    self.assertTrue(card.is_disabled())
                    self.assertIn("当前无法打开", page.locator("#toast").inner_text())
                self.assertEqual(page.evaluate("S.activePeer"), "")
                self.assertEqual(history, [])

    def test_conversation_tap_retries_failed_policy_without_spamming_or_opening_late(self):
        calls = []

        def intercept(request, url):
            if url.path == "/api/im/message-policy":
                calls.append(url.path)
                if len(calls) <= 2:
                    request.fulfill(status=503, headers={} if len(calls) == 1 else {"Retry-After": "10"},
                                    json={"ok": False, "code": "MESSAGE_BLOCK_POLICY_UNAVAILABLE"})
                    return True

        page = self.open_page(intercept=intercept)
        page.wait_for_function("S.messagePolicyFailures === 1 && !S.messagePolicyRefreshPromise")
        card = page.locator(".conversation-card").first
        self.tap_visible_card(page, card)
        page.wait_for_function("S.messagePolicyFailures === 2 && !S.openingConversationPeer")
        self.assertRegex(page.locator("#toast").inner_text(), r"\d+ 秒后重试")
        self.tap_visible_card(page, card)
        page.evaluate("() => runMessageSyncCycle({force:true})")
        self.assertEqual(len(calls), 2)
        self.assertEqual(page.evaluate("S.activePeer"), "")
        # Advance just beyond the server cooldown, well short of the normal minute.
        page.evaluate("""() => {
          S.messagePolicyRetryAt = Date.now() - 1;
          S.messageLastPolicySyncAt = Date.now() - 10001;
          return runMessageSyncCycle();
        }""")
        self.assertEqual(len(calls), 3)
        self.assertTrue(page.evaluate("S.messagePolicyReady && !S.messagePolicyFailures && !S.activePeer"))
        self.tap_visible_card(page, card)
        page.locator("#im-text").wait_for()
        self.assertEqual(page.evaluate("S.activePeer"), "88002")

    def test_conversation_tap_pins_the_hit_target_across_list_reordering(self):
        page = self.open_page()
        first = page.locator(".conversation-card").first
        first.wait_for()
        page.wait_for_function("S.messagePolicyReady")
        page.evaluate("""() => {
          document.addEventListener('pointerdown', e => {
            const card = e.target.closest('.conversation-card');
            applyConversationSummaries([{peer_id:'88099', nickname:'春日', last_message:'插队的新消息',
                                         unread:1, timestamp:Date.now()}]);
            window.pinned = card.isConnected && card === document.querySelector('.conversation-card');
          }, {once:true});
        }""")
        self.tap_visible_card(page, first)
        self.assertTrue(page.evaluate("window.pinned"))
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        self.assertEqual(page.evaluate("S.activePeer"), "88002")
        page.wait_for_function("document.querySelector('.conversation-card').dataset.uid === '88099'")
        self.assertEqual(page.locator('.conversation-card[data-uid="88099"] .unread-badge').text_content(), "1")

    def test_conversation_swipe_reveals_remove_without_swallowing_the_next_tap(self):
        held = []

        def intercept(request, url):
            if url.path == "/api/im/message-policy":
                held.append(request)
                return True

        page = self.open_page(intercept=intercept)
        self.wait_for_held(page, held)
        card = page.locator(".conversation-card").first
        self.tap_visible_card(page, card)
        self.assertEqual(card.get_attribute("aria-busy"), "true")
        box = card.bounding_box()
        x, y = box["x"] + box["width"] * 0.65, box["y"] + box["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x - 66, y, steps=4)
        page.evaluate("""() => {
          S.conversations[0].nickname = '新昵称';
          refreshMessageConversationRegion({refreshList:true, refreshPane:false});
        }""")
        page.mouse.up()
        held[0].fulfill(json={"ok": True, "allowed_peers": ["88002"]})
        page.wait_for_function("S.messagePolicyReady && !S.conversationSwipeGesture")
        page.locator(".conversation-item.is-delete-revealed").wait_for()
        self.assertEqual(page.evaluate("S.activePeer"), "")
        self.tap_visible_card(page, card)
        page.locator("#im-text").wait_for()
        self.assertEqual(page.evaluate("S.activePeer"), "88002")

    def test_conversation_tap_works_with_restricted_storage_history_and_older_array_api(self):
        page = self.open_page(init_script="""
          delete Array.prototype.at;
          const denied = () => {throw new DOMException("Restricted", "SecurityError")};
          Object.defineProperty(window, "localStorage", {get: denied});
          Object.defineProperty(navigator, "locks", {value: {request: async () => denied()}});
          window.BroadcastChannel = class {constructor() {denied()}};
          history.pushState = denied;
        """)
        card = page.locator(".conversation-card").first
        self.tap_visible_card(page, card)
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        self.assertEqual(page.evaluate("S.activePeer"), "88002")
        page.locator("[data-action=close-conversation]").first.tap()
        card.wait_for()
        self.assertEqual(page.evaluate("S.activePeer"), "")

    def test_tab_lock_failure_never_repeats_a_started_task(self):
        page = self.open_page()
        page.locator(".conversation-card").first.wait_for()
        outcome = page.evaluate("""async () => {
          let runs = 0;
          const task = () => {
            runs++;
            throw new DOMException('Task failed', 'SecurityError');
          };
          Object.defineProperty(navigator, 'locks', {
            value: {request: async (name, opts, fn) => fn({name})}
          });
          try {
            await runCrossTabOperation('test', task);
          } catch (error) {
            return [error.message, runs];
          }
        }""")
        self.assertEqual(outcome, ["Task failed", 1])

    def reload_with_presence(self, page):
        # WebKit cannot route a pagehide keepalive to the offline test host.
        page.evaluate("""() => localStorage.setItem(
          PRESENCE_TAB_STORAGE_PREFIX + tabCoordinationAccount() + ':other-tab',
          JSON.stringify({expiresAt:Date.now() + 60000})
        )""")
        page.reload()

    def test_conversation_reload_reconciles_replay_archive_and_summary_in_any_order(self):
        held = {key: [] for key in ("archive", "summary", "live")}
        reads = []
        paths = {"/api/archive/conversations": "archive", "/api/im/conversations": "summary",
                 "/api/im/live": "live"}

        def intercept(request, url):
            if url.path in paths:
                held[paths[url.path]].append(request)
                return True
            if url.path == "/api/im/read":
                reads.append(request.request.post_data_json)
            if url.path == "/api/me":
                request.fulfill(json={"ok": True, "im_authority_provider": "jd-chat",
                                      "user": {"uid": "88001", "logged_in": True}})
                return True

        def event(peer, seq, text, *, outgoing=False):
            sender, recipient = ("88001", peer) if outgoing else (peer, "88001")
            return {"peer_id": peer, "from": sender, "to": recipient, "text": text,
                    "id": f"abcdefab-0000-4000-8000-{seq:012d}", "timestamp": now + seq * 1000,
                    "sequence": str(seq), "source": "jd_chat", "provider": "jd-chat",
                    "type": "text", "status": "DELIVERED"}

        def summary(row, unread=0, *, archive=False):
            return {"peer_id": row["peer_id"], "message_id": row["id"],
                    "source": "archive" if archive else "jd_chat",
                    "provider": "tim" if archive else "jd-chat",
                    "from_user_id": row["from"], "timestamp": row["timestamp"],
                    "activity_sequence": row["sequence"], "preview_sequence": row["sequence"],
                    "preview_timestamp": row["timestamp"], "last_message": row["text"],
                    "preview_authoritative": True, "unread_count": unread,
                    "unread_authoritative": not archive, "unread_observed_at": now / 1000}

        now = int(time.time() * 1000) - 150_000
        replay = event("88002", 70, "已看过的消息")
        reply = event("88002", 71, "我的最新回复", outgoing=True)
        seen = event("88099", 81, "先前已读", outgoing=True)
        fresh = event("88099", 82, "刚到的新消息")
        payloads = {
            "archive": {"ok": True, "items": [summary(replay, archive=True), summary(fresh, archive=True)]},
            "live": {"ok": True, "provider": "jd-chat", "connected": True, "cursor": "epoch:2",
                     "items": [replay, fresh]},
            "summary": {"ok": True, "provider": "jd-chat", "items": [summary(reply), summary(seen)]},
        }
        settled = {
            "archive": "S.conversationArchiveLoadedAt && !S.conversationArchivePromise",
            "live": "S.jdLiveCursor && !S.jdLivePollPromise",
            "summary": "S.conversationLastRefreshAt && !S.conversationRefreshPromise",
        }
        page = self.open_page(intercept=intercept)
        for index, order in enumerate(permutations(held)):
            with self.subTest(order=order):
                if index:
                    self.reload_with_presence(page)
                for pending in held.values():
                    self.wait_for_held(page, pending)
                for key in order:
                    held[key].pop().fulfill(json=payloads[key])
                    page.wait_for_function("() => " + settled[key])

                def assert_list():
                    self.assertEqual(page.title(), "(1) XBLY")
                    self.assertEqual(page.locator(".conversation-preview").all_text_contents(),
                                     ["刚到的新消息", "我的最新回复"])
                    self.assertEqual(page.evaluate("""() => S.conversations.map(c =>
                      [conversationPeer(c), conversationActivitySequence(c), conversationUnreadCount(c)]
                    )"""), [["88099", 82, 1], ["88002", 71, 0]])
                    self.assertFalse(page.evaluate("S.readConversationSequences.get('88099') >= 82"))

                assert_list()
                # A later authoritative response at 82 must still be able to report it unread.
                page.evaluate("() => { void refreshConversationSummary({force:true}); }")
                self.wait_for_held(page, held["summary"])
                held["summary"].pop().fulfill(json={"ok": True, "provider": "jd-chat",
                                                     "items": [summary(reply), summary(fresh, 1)]})
                page.wait_for_function("() => " + settled["summary"])
                assert_list()
                self.assertEqual(reads, [])

    def open_sync_fixture(self, intercept=None, *, enter=True):
        # Keep milliseconds non-zero to catch accidental truncation to seconds.
        start = int(time.time()) * 1000 - 300_000 + 777

        def event(seq, peer="88002"):
            return {"peer_id": peer, "from": peer, "to": "88001", "type": "text", "text": f"同步消息 {seq}",
                    "id": f"abcdefab-0000-4000-8000-{seq:012d}", "timestamp": start + seq * 1000,
                    "sequence": str(seq), "source": "jd_chat", "provider": "jd-chat", "status": "DELIVERED"}

        def summary(seq, unread=0):
            row = event(seq)
            return {"peer_id": "88002", "message_id": row["id"], "source": "jd_chat", "provider": "jd-chat",
                    "from_user_id": row["from"], "timestamp": row["timestamp"], "activity_sequence": str(seq),
                    "preview_sequence": str(seq), "preview_timestamp": row["timestamp"], "last_message": row["text"],
                    "preview_authoritative": True, "unread_count": unread, "unread_authoritative": True}

        def respond(request, url):
            if intercept and intercept(request, url, event, summary):
                return True
            if url.path == "/api/im/conversations":
                request.fulfill(json={"ok": True, "items": [summary(100)], "provider": "jd-chat"})
            elif url.path == "/api/im/live":
                request.fulfill(json={"ok": True, "connected": True, "items": [], "cursor": "abc:1", "provider": "jd-chat"})
            elif url.path == "/api/im/messages":
                request.fulfill(headers={"X-XBLY-Archive": "accepted"},
                                json={"ok": True, "provider": "jd-chat", "items": [event(i) for i in range(80, 101)]})
            else:
                return False
            return True

        page = self.open_page(intercept=respond)
        page.wait_for_function("""() => S.jdLiveCursor && !S.jdLivePollPromise && S.conversations.length &&
          !S.conversationRefreshPromise && S.messagePolicyReady""")
        page.evaluate("stopMessageSyncTimer()")
        if enter:
            page.locator(".conversation-card").first.tap()
            page.locator("#im-log").wait_for()
            page.wait_for_function("() => S.imMessageLoadedPeers.has('88002') && S.imMessageLoadingPeers.size === 0")
        return page, event, summary

    def test_background_summary_transfers_notice_and_older_tab_read_spares_the_next_reply(self):
        snapshot = [100, 0]

        def handle(request, url, event, summary):
            if url.path == "/api/im/conversations":
                request.fulfill(json={"ok": True, "items": [summary(*snapshot)], "provider": "jd-chat"})
                return True

        first, event, _ = self.open_sync_fixture(handle, enter=False)
        other = first.context.new_page()
        other.set_default_timeout(6000)
        errors = []
        other.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])
        other.goto("https://xbly.test/#/msg")
        other.wait_for_function("""() => S.jdLiveCursor && S.messagePolicyReady &&
          !S.conversationRefreshPromise && S.conversations.length""")
        other.evaluate("stopMessageSyncTimer()")
        first.evaluate("""() => {
          Object.defineProperty(document, 'hidden', {get: () => true, configurable: true});
          rememberVisiblePresenceTab(false);
        }""")
        other.evaluate("() => rememberVisiblePresenceTab(true)")
        snapshot[:] = [101, 1]
        first.evaluate("() => refreshConversationSummary({force:true})")
        other.wait_for_function("S.unreadTotal === 1 && S.incomingNoticePeer === '88002'")
        self.assertEqual(first.evaluate("S.incomingNoticePeer"), "")
        other.evaluate("rows => applyJdLiveMessages(rows)", [event(101), event(102)])
        self.assertEqual(other.evaluate("S.unreadTotal"), 2)
        first.evaluate("() => broadcastConversationRead('88002', Date.now(), 101)")
        other.wait_for_function("S.unreadTotal === 1")
        self.assertEqual(other.evaluate("S.incomingNoticeMessageId"), event(102)["id"])
        first.evaluate("() => broadcastConversationRead('88002', Date.now(), 102)")
        other.wait_for_function("S.unreadTotal === 0 && !S.incomingNoticePeer")

    def test_older_history_retries_exact_provider_boundary_after_sparse_archive_advances(self):
        pages, cursors = [], []

        def handle(request, url, event, summary):
            query = parse_qs(url.query)
            if url.path == "/api/archive/messages":
                cursor = query.get("cursor", [""])[0]
                cursors.append(cursor)
                request.fulfill(json={"ok": True, "items": [event(30 if cursor else 55)],
                                      "next_cursor": "" if cursor else "p1", "has_more": not cursor})
                return True
            if url.path == "/api/im/messages" and "before" in query:
                pages.append((query["before"][0], query["before_seq"][0]))
                if len(pages) == 1:
                    request.fulfill(status=503, json={"ok": False})
                else:
                    request.fulfill(json={"ok": True, "items": [event(79)]})
                return True

        page, event, _ = self.open_sync_fixture(handle)
        page.evaluate("() => loadOlderConversationMessages('88002')")
        page.get_by_role("button", name="重试加载更早消息").tap()
        page.locator("#im-log").get_by_text("同步消息 79", exact=True).wait_for()
        self.assertEqual(pages, [(str(event(80)["timestamp"]), "80")] * 2)
        self.assertEqual(cursors, ["", "p1"])
        self.assertTrue(page.evaluate("S.imMessageHistoryExhaustedPeers.has('88002')"))

    def test_filtered_history_page_cannot_finish_the_provider_cursor(self):
        pages = []

        def handle(request, url, event, summary):
            query = parse_qs(url.query)
            if url.path == "/api/im/messages" and "before" in query:
                pages.append((query["before"][0], query["before_seq"][0]))
                request.fulfill(json={"ok": True, "items": [], "history_verified": False}
                                if len(pages) == 1 else {"ok": True, "items": [event(79)]})
                return True

        p, event, _ = self.open_sync_fixture(handle)
        p.evaluate("() => loadOlderConversationMessages('88002')")
        self.assertFalse(p.evaluate("S.imMessageHistoryExhaustedPeers.has('88002')"))
        p.get_by_role("button", name="重试加载更早消息").tap()
        p.locator("#im-log").get_by_text("同步消息 79", exact=True).wait_for()
        self.assertEqual(pages, [(str(event(80)["timestamp"]), "80")] * 2)

    def test_duplicate_archive_page_with_progress_can_continue_without_polling_forever(self):
        cursors = []

        def handle(request, url, event, summary):
            if url.path == "/api/archive/messages":
                cursor = parse_qs(url.query).get("cursor", [""])[0]
                cursors.append(cursor)
                next_cursor = {"": "p1", "p1": "p2"}.get(cursor, "")
                request.fulfill(json={"ok": True, "items": [event(90 if next_cursor else 31)],
                                      "next_cursor": next_cursor, "has_more": bool(next_cursor)})
                return True
            if url.path == "/api/im/messages" and "before=" in url.query:
                request.fulfill(json={"ok": True, "items": []})
                return True

        page, _, _ = self.open_sync_fixture(handle)
        page.evaluate("() => loadOlderConversationMessages('88002')")
        self.assertFalse(page.evaluate("S.imMessageHistoryExhaustedPeers.has('88002')"))
        page.get_by_role("button", name="加载更早消息", exact=True).tap()
        page.locator("#im-log").get_by_text("同步消息 31", exact=True).wait_for()
        self.assertEqual(cursors, ["", "p1", "p2"])

    def test_sync_missing_or_compatibility_pages_are_not_current_jd_snapshots(self):
        responses = []

        def handle(r, url, event, summary):
            if responses and url.path in ("/api/im/conversations", "/api/im/messages"):
                r.fulfill(**responses[-1])
                return True

        page, _, _ = self.open_sync_fixture(handle)
        for response in (
            {"status": 204, "body": ""},
            {"json": {"ok": True}},
            {"json": {"ok": True, "items": [None]}},
            {"json": {"ok": True, "items": [{}]}},
            {"json": {"success": False, "items": []}},
            {"json": {"ok": True, "source": "history", "items": []}},
            {"json": {"ok": True, "source": "tim_rest", "items": []}},
        ):
            with self.subTest(response=response):
                responses.append(response)
                snapshot = page.evaluate("""async () => {
                  const start = S.conversationSummaryRevision;
                  await refreshConversationSummary({force:true, manual:true});
                  const loaded = await loadConversationMessages('88002', {force:true});
                  return [S.conversationSummaryRevision === start, !!S.conversationNextRefreshAt,
                          loaded, S.imHistoryGapPeers.has('88002')];
                }""")
                self.assertEqual(snapshot, [True, True, False, True])
                self.assertIn("同步消息 100", page.locator("#im-log").inner_text())
        responses.append({"json": {"ok": True, "data": {"conversations": []}}})
        page.evaluate("refreshConversationSummary({force:true, manual:true})")
        self.assertEqual(page.evaluate("S.conversationNextRefreshAt"), 0)
        responses.clear()
        self.assertTrue(page.evaluate("loadConversationMessages('88002', {force:true})"))
        self.assertFalse(page.evaluate("S.imHistoryGapPeers.has('88002')"))

    def test_sync_bad_older_response_retries_exact_page_instead_of_ending_history(self):
        requests = []

        def handle(r, url, event, summary):
            if url.path == "/api/im/messages" and "before=" in url.query:
                requests.append(url.query)
                r.fulfill(json={"ok": True} if len(requests) == 1 else {"ok": True, "items": [event(79)]})
                return True

        page, _, _ = self.open_sync_fixture(handle)
        page.evaluate("loadOlderConversationMessages('88002')")
        self.assertTrue(page.evaluate("chatHistoryPages('88002').failed"))
        self.assertFalse(page.evaluate("S.imMessageHistoryExhaustedPeers.has('88002')"))
        page.evaluate("loadOlderConversationMessages('88002')")
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0], requests[1])
        page.locator("#im-log").get_by_text("同步消息 79", exact=True).wait_for()

    def test_sync_shared_history_cooldown_keeps_archive_and_list_available_and_resumes_on_time(self):
        live, archive, summaries = [], [], []

        def handle(r, url, event, summary):
            if url.path == "/api/im/conversations":
                summaries.append(url.path)
            if url.path == "/api/archive/messages":
                target = parse_qs(url.query)["peer"][0]
                archive.append(target)
                r.fulfill(json={"ok": True, "items": [event(55, target)]})
                return True
            if url.path == "/api/im/messages":
                live.append(parse_qs(url.query)["peer"][0])
                if len(live) == 2:
                    r.fulfill(status=502, headers={"Retry-After": "5"}, json={
                        "ok": False, "code": "UPSTREAM_HISTORY_UNAVAILABLE", "retry_after": 5,
                        "jd_history_retry_after": 5,
                    })
                    return True

        p, _, _ = self.open_sync_fixture(handle)
        first = len(summaries)
        p.evaluate("""async () => {
          window.testClock = Date.now();
          Date.now = () => window.testClock;
          await loadConversationMessages("88002", {force:true});
          await loadConversationMessages("88003", {force:true});
          await loadConversationPreview("88004", Date.now());
          await refreshConversationSummary({force:true});
          window.testClock += 4000;
          await syncMessagesInBackground();
        }""")
        self.assertEqual(live, ["88002", "88002"])
        self.assertGreater(len(summaries), first)
        self.assertIn("88003", archive)
        self.assertTrue(p.evaluate("""S.imMessages.some(m => m.peer === '88003' && m.text === '同步消息 55')
          && S.imHistoryGapPeers.has('88003') && !S.imMessageLoadedPeers.has('88003')"""))
        p.evaluate("""async () => {
          window.testClock += 1500;
          await Promise.all([syncMessagesInBackground(), syncMessagesInBackground()]);
        }""")
        self.assertEqual(live, ["88002"] * 3)
        self.assertFalse(p.evaluate("S.imHistoryGapPeers.has('88002')"))

    def test_sync_peer_failure_is_not_a_shared_history_pause(self):
        live = []

        def handle(r, url, event, summary):
            if url.path == "/api/im/messages":
                target = parse_qs(url.query)["peer"][0]
                live.append(target)
                if len(live) == 2:
                    r.fulfill(status=503, headers={"Retry-After": "25"}, json={"ok": False})
                else:
                    r.fulfill(json={"ok": True, "provider": "jd-chat", "items": [event(100, target)]})
                return True

        p, _, _ = self.open_sync_fixture(handle)
        p.evaluate("""async () => {
          await loadConversationMessages("88002", {force:true});
          await loadConversationMessages("88003", {force:true});
        }""")
        self.assertEqual(live, ["88002", "88002", "88003"])
        self.assertTrue(p.evaluate("S.imHistoryGapPeers.has('88002') && S.imMessageLoadedPeers.has('88003')"))

    def test_sync_history_uses_first_visible_tick_after_cooldown_even_if_previous_tick_skipped(self):
        reads = []

        def handle(r, url, event, summary):
            if url.path == "/api/im/messages":
                reads.append(r)
                if len(reads) == 2:
                    r.fulfill(status=503, headers={"Retry-After": "20"}, json={"ok": False})
                    return True

        page, _, _ = self.open_sync_fixture(handle)
        page.evaluate("""async () => {
          await loadConversationMessages('88002', {force:true});
          window.retryAt = S.imHistoryRetryAt.get('88002');
          Date.now = () => retryAt - 1000;
          await syncMessagesInBackground();
        }""")
        self.assertEqual(len(reads), 2)
        self.assertTrue(page.evaluate("S.imHistoryGapPeers.has('88002')"))
        page.evaluate("""async () => {
          Date.now = () => retryAt + 2000;
          await Promise.all([syncMessagesInBackground(), syncMessagesInBackground()]);
        }""")
        self.assertEqual(len(reads), 3)
        self.assertFalse(page.evaluate("S.imHistoryGapPeers.has('88002')"))

    def test_loading_and_prepending_older_history_do_not_move_the_first_bubble(self):
        held = []

        def intercept(request, url, event, summary):
            if url.path == "/api/im/messages" and "before=" in url.query:
                held.append(request)
                return True

        page, event, _ = self.open_sync_fixture(intercept)
        page.set_viewport_size({"width": 320, "height": 568})
        page.evaluate("document.documentElement.style.fontSize = '200%'")
        top = page.evaluate("""() => {
          const log = $('im-log');
          cancelChatLogAutoScroll(log);
          window.firstBodyY = () => log.querySelector('[data-message-sequence="80"] .chat-message-text')
            .getBoundingClientRect().top - log.getBoundingClientRect().top;
          log.scrollTop = 0;
          const y = firstBodyY();
          log.dispatchEvent(new Event('scroll'));
          return y;
        }""")
        self.wait_for_held(page, held)
        progress = page.locator("#im-log .chat-history-status.is-loading")
        progress.wait_for()
        self.assertTrue(progress.evaluate("""node => {
          const log = node.parentElement.getBoundingClientRect();
          const r = node.getBoundingClientRect();
          return r.top >= log.top && r.bottom <= log.top + firstBodyY();
        }"""))
        self.assertAlmostEqual(page.evaluate("firstBodyY()"), top, delta=1)
        # The last older item belongs to the same time group even at midnight.
        older = [event(i) for i in range(65, 80)]
        older[-1]["timestamp"] = event(80)["timestamp"]
        held[0].fulfill(json={"ok": True, "items": older})
        page.wait_for_function("S.imMessageOlderLoadingPeers.size === 0")
        self.assertEqual(len(held), 1)
        self.assertEqual(page.locator("#im-log .chat-message-row").count(), 36)
        # The time remains available to assistive technology, but no longer occupies a line.
        stamp = page.locator('[data-message-sequence="80"] .chat-sent-time')
        self.assertLessEqual(stamp.bounding_box()["height"], 1)
        self.assertAlmostEqual(page.evaluate("firstBodyY()"), top, delta=1)

    def test_expanding_cached_history_keeps_the_visible_text_and_row_index(self):
        page, _, _ = self.open_sync_fixture()
        kept, index_ok, line, order, delta = page.evaluate("""async () => {
          const log = $('im-log'), peer = S.activePeer;
          const start = new Date(2026, 3, 15, 10).getTime();
          S.imMessages = Array.from({length: 640}, (_, i) => ({
            id: 'cached-' + i, sequence: String(i + 1), peer, type: '', direction: 'in',
            kind: 'text', timestamp: start + i * 1000, text: '第 ' + (i + 1) + ' 条'
          }));
          S.imMessageRenderLimits.delete(peer);
          refreshChatLog({forceBottom: true});
          cancelChatLogAutoScroll(log);
          const rows = () => [...log.querySelectorAll('.chat-message-row')];
          const old = rows();
          const y = () => log.querySelector('[data-message-id="cached-240"] .chat-message-text')
            .getBoundingClientRect().top;
          log.scrollTop = 45;
          const before = y();
          const selected = old[1].querySelector('.chat-message-text').firstChild;
          getSelection().setBaseAndExtent(selected, 0, selected, selected.length);
          log.dispatchEvent(new Event('scroll'));
          await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
          const next = rows(), index = CHAT_LOG_MESSAGE_NODES.get(log);
          return [old.filter(r => r.isConnected).length,
            next.every(r => index.get('identity|' + r.dataset.messageIdentity) === r),
            getSelection().toString(), next.length === 600 &&
            next.every((r, i) => r.dataset.messageId === 'cached-' + (40 + i)), y() - before];
        }""")
        # The first timestamp merges; the other 399 bubbles did not change.
        self.assertGreaterEqual(kept, 399)
        self.assertTrue(index_ok and order)
        self.assertEqual(line, "第 242 条")
        self.assertAlmostEqual(delta, 0, delta=1)

    def test_history_refresh_during_a_press_only_operates_on_unchanged_text(self):
        page, _, _ = self.open_sync_fixture()
        bubble = page.locator('[data-message-sequence="90"] .chat-message-text')
        for sequence, should_open in [(81, True), (99, True), (90, False)]:
            with self.subTest(sequence=sequence):
                bubble.evaluate("""node => {
                  closeChatMessageActions();
                  const log = $('im-log');
                  cancelChatLogAutoScroll(log);
                  noteChatLogUserScrollIntent(log);
                  node.scrollIntoView({block:'center', behavior:'instant'});
                  log.dispatchEvent(new Event('scroll'));
                }""")
                box = bubble.bounding_box()
                page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                page.mouse.down()
                page.evaluate("""seq => {
                  S.imMessages.find(m => Number(m.sequence) === seq).text = '改后消息 ' + seq;
                  refreshChatLog();
                }""", sequence)
                page.mouse.up()
                self.assertEqual(page.locator(".chat-message-row.is-actions-open").count(), int(should_open))
                self.assertEqual(bubble.evaluate("n => !!n.closest('.is-actions-open')"), should_open)
                self.assertEqual(page.get_by_text(f"改后消息 {sequence}", exact=True).count(), 1)

    def test_recalled_text_is_not_retained_between_unchanged_neighbours(self):
        page, _, _ = self.open_sync_fixture()
        data = page.evaluate("""() => {
          const hit = () => $('im-log').querySelector('[data-message-sequence="90"]');
          const old = hit();
          const entry = S.imMessages.find(m => Number(m.sequence) === 90);
          entry.revoked = true;
          refreshChatLog();
          return [old.isConnected, hit().textContent.includes('同步消息 90'),
            !!hit().querySelector('[data-action=quote-chat-message]'),
            !!hit().querySelector('.chat-message-revoked')];
        }""")
        self.assertEqual(data, [False, False, False, True])

    def test_older_history_preserves_the_row_visible_at_delivery_not_at_request(self):
        older = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages" and "before=" in url.query:
                older.append(request)
                return True

        page, event, _ = self.open_sync_fixture(handle)
        page.evaluate("""() => {
          const log = $('im-log');
          cancelChatLogAutoScroll(log);
          log.scrollTop = 190;
          window.older = loadOlderConversationMessages('88002', log);
        }""")
        self.wait_for_held(page, older)
        page.evaluate("""() => {
          const log = $('im-log');
          log.scrollTop = 560;
          const row = [...log.querySelectorAll('.chat-message-row')]
            .find(el => el.getBoundingClientRect().top >= log.getBoundingClientRect().top);
          window.visibleId = row.dataset.messageId;
          window.rowY = row.getBoundingClientRect().top;
        }""")
        older[0].fulfill(json={"ok": True, "items": [event(i) for i in range(65, 80)]})
        page.evaluate("older")
        delta = page.evaluate("""async () => {
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
          return [...$('im-log').querySelectorAll('.chat-message-row')]
            .find(el => el.dataset.messageId === visibleId).getBoundingClientRect().top - rowY;
        }""")
        self.assertLess(abs(delta), 2)

    def test_stale_zero_unread_history_recovers_before_optional_archive_returns(self):
        archive, histories = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/archive/messages":
                archive.append(request)
                return True
            if url.path == "/api/im/messages":
                histories.append(url.query)
                request.fulfill(headers={"X-XBLY-Archive": "accepted"},
                                json={"ok": True, "items": [event(98 if len(histories) == 1 else 101)]})
                return True

        page, event, summary = self.open_sync_fixture(handle)
        self.wait_for_held(page, archive)
        self.assertTrue(page.evaluate("S.imHistoryGapPeers.has('88002')"))
        page.evaluate("row => applyConversationSummaries([row])", summary(101))
        page.locator("#im-log").get_by_text("同步消息 101", exact=True).wait_for()
        self.assertEqual(len(histories), 2)
        self.assertFalse(page.evaluate("S.imHistoryGapPeers.has('88002')"))
        archive[0].fulfill(json={"ok": True, "items": [event(88)]})
        page.locator("#im-log").get_by_text("同步消息 88", exact=True).wait_for()
        self.assertEqual(page.evaluate("activeConversation().last_message"), "同步消息 101")

    def test_sync_late_archive_updates_the_card_and_order_not_the_unread_snapshot(self):
        archive, reads = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/archive/messages":
                archive.append(request)
                return True
            if url.path == "/api/im/read":
                reads.append(request.request.post_data_json)

        p, event, summary = self.open_sync_fixture(handle)
        self.wait_for_held(p, archive)
        p.evaluate("row => applyConversationSummaries([row])",
                   {**summary(103), "peer_id": "88099", "from_user_id": "88099"})
        self.assertEqual(p.locator(".conversation-card").first.get_attribute("data-uid"), "88099")
        archive[0].fulfill(json={"ok": True, "items": [event(105)]})
        p.locator("#im-log").get_by_text("同步消息 105", exact=True).wait_for()
        self.assertEqual(p.evaluate("""() => {
          const c = activeConversation();
          return [c.last_message, c.preview_sequence, c.activity_sequence,
            S.readConversationSequences.get('88002'), S.unreadTotal];
        }"""), ["同步消息 105", "105", "100", 100, 0])
        p.evaluate("row => applyConversationSummaries([row])", summary(100))
        self.assertEqual(p.locator(".conversation-card").first.get_attribute("data-uid"), "88002")
        self.assertEqual(p.locator(".conversation-preview").first.text_content(), "同步消息 105")
        self.assertEqual(reads, [])

    def test_sync_archive_corrects_the_card_when_provider_history_is_down(self):
        reads = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                request.fulfill(status=502, json={"ok": False})
                return True
            if url.path == "/api/archive/messages":
                request.fulfill(json={"ok": True, "items": [event(110)]})
                return True
            if url.path == "/api/im/conversations":
                request.fulfill(json={"ok": True, "items": [summary(100, 2)], "provider": "jd-chat"})
                return True
            if url.path == "/api/im/read":
                reads.append(request.request.post_data_json)

        p, _, _ = self.open_sync_fixture(handle, enter=False)
        p.locator(".conversation-card").first.tap()
        p.locator("#im-log").get_by_text("同步消息 110", exact=True).wait_for()
        p.wait_for_function("() => S.imMessageLoadingPeers.size === 0")
        self.assertEqual(p.locator(".conversation-preview").first.text_content(), "同步消息 110")
        self.assertEqual(p.evaluate("[S.imHistoryGapPeers.has('88002'), S.unreadTotal]"), [True, 2])
        self.assertFalse(reads)

    def test_sync_new_summary_bypasses_fresh_archive_once_when_provider_fails(self):
        archives, histories, reads = [], [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                histories.append(url.query)
                if len(histories) > 1:
                    request.fulfill(status=502, json={"ok": False})
                    return True
            if url.path == "/api/archive/messages":
                archives.append(url.query)
                request.fulfill(json={"ok": True, "items": [event(100 if len(archives) == 1 else 104)]})
                return True
            if url.path == "/api/im/read":
                reads.append(request.request.post_data_json)

        p, _, summary = self.open_sync_fixture(handle)
        p.wait_for_function("() => !S.imArchiveLoadingPromises.size")
        self.assertEqual(len(archives), 1)
        row = summary(105, 2)
        p.evaluate("row => applyConversationSummaries([row])", row)
        p.wait_for_function("() => !S.imMessageLoadingPeers.size && !S.imArchiveLoadingPromises.size")
        self.assertEqual(len(histories), 2)
        self.assertEqual(len(archives), 2)
        self.assertIn("同步消息 104", p.locator("#im-log").inner_text())
        self.assertEqual(p.locator(".conversation-preview").first.text_content(), "同步消息 105")
        p.evaluate("loadConversationMessages('88002', {force: true})")
        self.assertEqual(len(archives), 2)
        self.assertEqual(p.evaluate("S.unreadTotal"), 2)
        self.assertFalse(reads)

    def test_sync_filtered_previews_cannot_starve_other_conversations_or_clear_last_text(self):
        calls = []

        def handle(request, url, event, summary):
            query = parse_qs(url.query)
            if url.path == "/api/im/messages" and "summary" in query:
                peer = query["peer"][0]
                calls.append(peer)
                if peer in ("88002", "88003"):
                    request.fulfill(json={"ok": True, "items": [], "history_verified": False})
                else:
                    request.fulfill(json={"ok": True, "items": [event(101, peer)]})
                return True

        p, _, _ = self.open_sync_fixture(handle, enter=False)
        rows = p.evaluate("""async () => {
          const base = S.conversations[0];
          S.conversations = ['88002','88003','88004','88005'].map(peer => ({
            ...base, peer_id: peer, from_user_id: peer, preview_stale: true
          }));
          await hydrateStaleConversationPreviews();
          await hydrateStaleConversationPreviews();
          return S.conversations.map(c => [c.peer_id, c.last_message, c.preview_stale]);
        }""")
        self.assertCountEqual(calls, ["88002", "88003", "88004", "88005"])
        self.assertCountEqual(rows, [
            ["88002", "同步消息 100", True], ["88003", "同步消息 100", True],
            ["88004", "同步消息 101", False], ["88005", "同步消息 101", False],
        ])
        self.assertEqual(p.locator("[data-conversation-item]").evaluate_all(
            "items => items.map(el => el.dataset.uid)"
        ), ["88004", "88005", "88002", "88003"])

    def test_sync_preview_racing_chat_open_repairs_the_already_loaded_page_once(self):
        held, reads = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                if "summary" in parse_qs(url.query):
                    held.append(request)
                else:
                    reads.append(url.path)
                    rows = [event(100)] if len(reads) == 1 else [event(100), event(101)]
                    request.fulfill(json={"ok": True, "provider": "jd-chat", "items": rows})
                return True

        p, event, _ = self.open_sync_fixture(handle, enter=False)
        p.evaluate("""() => {
          S.conversations[0].preview_stale = true;
          window.hydrating = hydrateStaleConversationPreviews();
        }""")
        self.wait_for_held(p, held)
        p.locator(".conversation-card").first.tap()
        p.wait_for_function("() => S.imMessageLoadedPeers.has('88002') && !S.imMessageLoadingPeers.size")
        held.pop().fulfill(json={"ok": True, "items": [event(101)]})
        p.evaluate("() => window.hydrating")
        p.wait_for_function("() => !S.imMessageLoadingPeers.size")
        self.assertEqual(len(reads), 2)
        self.assertEqual(p.locator("#im-log").get_by_text("同步消息 101", exact=True).count(), 1)
        self.assertEqual(p.evaluate("activeConversation().last_message"), "同步消息 101")

    def test_sync_preview_after_recall_does_not_revive_a_body_or_consume_the_notice(self):
        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                request.fulfill(json={"ok": True, "provider": "jd-chat", "items": [event(101)]})
                return True

        p, event, _ = self.open_sync_fixture(handle, enter=False)
        p.evaluate("""async id => {
          S.conversations[0].preview_stale = true;
          applyJdLiveControls({revoked_messages:[{peer:'88002', from:'88002', message_id:id}]});
          await hydrateStaleConversationPreviews();
        }""", event(101)["id"])
        self.assertNotIn("同步消息 101", p.locator(".conversation-card").first.inner_text())
        self.assertIn("已撤回", p.locator(".conversation-card").first.inner_text())
        self.assertTrue(p.evaluate("S.conversations[0].preview_revoked"))
        p.locator(".conversation-card").first.tap()
        p.wait_for_function("() => S.imMessageLoadedPeers.has('88002')")
        self.assertIn("对方撤回了一条消息", p.locator("#im-log").inner_text())
        self.assertNotIn("同步消息 101", p.locator("#im-log").inner_text())

    def test_sync_preview_budget_visits_untried_peers_before_retrying_unavailable_ones(self):
        calls = []

        def handle(request, url, event, summary):
            query = parse_qs(url.query)
            if url.path == "/api/im/messages" and "summary" in query:
                calls.append(query["peer"][0])
                request.fulfill(json={"ok": False}, status=502)
                return True

        p, _, _ = self.open_sync_fixture(handle, enter=False)
        p.evaluate("""async () => {
          const base = S.conversations[0];
          S.conversations = ['88002','88003','88004','88005','88006','88007'].map(peer => ({
            ...base, peer_id: peer, from_user_id: peer, preview_stale: true
          }));
          await hydrateStaleConversationPreviews();
          for (const peer of S.conversationPreviewFetchedAt.keys()) {
            S.conversationPreviewFetchedAt.set(peer, Date.now() - CONVERSATION_PREVIEW_REFRESH_MS - 1);
          }
          await hydrateStaleConversationPreviews();
        }""")
        self.assertEqual(len(calls), 8)
        self.assertCountEqual(calls[:4], ["88002", "88003", "88004", "88005"])
        self.assertCountEqual(calls[4:6], ["88006", "88007"])
        self.assertEqual(len(set(calls[4:])), 4)

    def test_sync_filtered_history_is_not_a_verified_empty_chat(self):
        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                request.fulfill(json={"ok": True, "source": "jd_chat", "items": [], "history_verified": False})
                return True
            if url.path == "/api/archive/messages":
                request.fulfill(json={"ok": True, "items": [event(100)]})
                return True

        p, _, _ = self.open_sync_fixture(handle, enter=False)
        p.locator(".conversation-card").first.tap()
        p.locator("#im-log").get_by_text("同步消息 100", exact=True).wait_for()
        p.wait_for_function("() => !S.imMessageLoadingPeers.size")
        self.assertEqual(p.evaluate("""[
          S.imMessageLoadedPeers.has('88002'), S.imHistoryGapPeers.has('88002'),
          S.imHistoryRetryAt.get('88002') > Date.now(), S.unreadTotal
        ]"""), [False, True, True, 0])
        self.assertTrue(p.locator("[data-chat-status-banner]").is_hidden())

    def test_sync_gap_live_catchup_rechecks_once_without_reading_past_a_stale_page(self):
        histories, reads = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                histories.append(request)
                return len(histories) > 2  # initial page and the first stale page end at 100
            if url.path == "/api/im/read":
                reads.append(request.request.post_data_json["read_sequence"])

        p, event, summary = self.open_sync_fixture(handle)
        p.evaluate("row => applyConversationSummaries([row])", summary(104, 4))
        p.wait_for_function("S.imHistoryGapPeers.has('88002') && !S.imMessageLoadingPeers.size")
        banner = p.locator("[data-chat-status-banner]")
        self.assertTrue(banner.is_hidden())
        # Only a live tail is available. Don't wait for the 12s fallback tick,
        # but never assume the missing interval was delivered or read.
        p.evaluate("row => applyJdLiveMessages([row])", event(104))
        self.wait_for_held(p, histories, 3)
        p.locator("#im-log").get_by_text("同步消息 104", exact=True).wait_for()
        self.assertTrue(banner.is_hidden())
        histories[-1].fulfill(json={"ok": True, "provider": "jd-chat", "items": [event(100)]})
        p.wait_for_function("!S.imMessageLoadingPeers.size")
        p.evaluate("row => { applyJdLiveMessages([row]); acknowledgeVisibleChat(); }", event(104))
        self.assertEqual(len(histories), 3)
        self.assertTrue(p.evaluate("S.imHistoryGapPeers.has('88002') && !S.conversationReadReportTimers.size"))
        self.assertTrue(banner.is_hidden())
        self.assertFalse(reads)
        p.evaluate("() => { void loadConversationMessages('88002', {force:true}); }")
        self.wait_for_held(p, histories, 4)
        histories[-1].fulfill(json={"ok": True, "provider": "jd-chat",
                                    "items": [event(i) for i in range(101, 105)]})
        self.wait_for_held(p, reads)
        self.assertEqual(reads, [104])
        self.assertFalse(p.evaluate("S.imHistoryGapPeers.has('88002')"))
        self.assertTrue(banner.is_hidden())

    def test_sync_gap_cooldown_is_not_a_failed_retry_and_never_warns_another_peer(self):
        histories = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                histories.append(url.path)
                if len(histories) == 2:
                    request.fulfill(status=503, json={"ok": False, "jd_history_retry_after": 45})
                    return True

        p, _, _ = self.open_sync_fixture(handle)
        p.evaluate("""() => {
          const log = document.getElementById('im-log');
          cancelChatLogAutoScroll(log);
          log.scrollTop = 215;
        }""")
        p.clock.install()
        p.evaluate("""async () => {
          for (let i=0; i<3; ++i) await loadConversationMessages('88002', {force:true});
        }""")
        banner = p.locator("[data-chat-status-banner]")
        self.assertTrue(banner.is_hidden())
        p.clock.fast_forward(11000)
        self.assertTrue(banner.is_visible())
        self.assertFalse(banner.evaluate("el => el.classList.contains('is-warn')"))
        self.assertTrue(banner.locator("button").is_hidden())
        self.assertEqual(len(histories), 2)
        self.assertEqual(p.locator("#im-log").evaluate("log => log.scrollTop"), 215)
        p.evaluate("S.activePeer='88099'; updateImConnectionStatus()")
        self.assertTrue(banner.is_hidden())
        p.clock.fast_forward(35000)
        p.evaluate("S.activePeer='88002'; updateImConnectionStatus()")
        self.assertFalse(banner.evaluate("el => el.classList.contains('is-warn')"))
        p.evaluate("syncMessagesInBackground()")
        self.assertEqual(len(histories), 3)
        self.assertTrue(banner.is_hidden())

    def test_sync_gap_recovered_by_live_and_history_cancels_the_delayed_hint(self):
        histories, live = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                histories.append(url.path)
                if len(histories) == 3:
                    request.fulfill(json={"ok": True, "provider": "jd-chat",
                                          "items": [event(i) for i in range(101, 105)]})
                    return True
            if url.path == "/api/im/live":
                live.append(url.path)
                if len(live) > 1:
                    request.fulfill(json={"ok": True, "provider": "jd-chat", "connected": True,
                                          "cursor": "abc:5", "items": [event(104)]})
                    return True

        p, _, summary = self.open_sync_fixture(handle)
        p.clock.install()
        p.evaluate("row => applyConversationSummaries([row])", summary(104))
        p.wait_for_function("S.imHistoryGapPeers.has('88002') && !S.imMessageLoadingPeers.size")
        p.evaluate("pollJdLiveMessages({force:true})")
        p.wait_for_function("!S.imMessageLoadingPeers.size && !S.imHistoryGapPeers.has('88002')")
        p.locator("#im-log").get_by_text("同步消息 103", exact=True).wait_for()
        p.clock.fast_forward(12000)
        self.assertTrue(p.locator("[data-chat-status-banner]").is_hidden())
        self.assertEqual(len(histories), 3)

    def test_sync_archive_cannot_ack_a_message_missing_from_the_provider_page(self):
        held, reads = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/conversations":
                request.fulfill(json={"ok": True, "provider": "jd-chat", "items": [summary(100, 2)]})
                return True
            if url.path == "/api/archive/messages":
                request.fulfill(json={"ok": True, "items": [event(100)]})
                return True
            if url.path == "/api/im/messages":
                held.append(request)
                return True
            if url.path == "/api/im/read":
                reads.append(request.request.post_data_json)
                request.fulfill(json={"ok": True})
                return True

        p, event, _ = self.open_sync_fixture(handle, enter=False)
        p.locator(".conversation-card").first.tap()
        self.wait_for_held(p, held)
        p.locator("#im-log").get_by_text("同步消息 100", exact=True).wait_for()

        def release(rows):
            self.wait_for_held(p, held)
            held.pop().fulfill(headers={"X-XBLY-Archive": "accepted"},
                               json={"ok": True, "provider": "jd-chat", "items": rows})
            p.wait_for_function("() => !S.imMessageLoadingPeers.size")

        for rows in ([], [event(98)]):
            release(rows)
            self.assertEqual(p.evaluate("""() => {
              acknowledgeVisibleChat();
              return [S.unreadTotal, S.imHistoryGapPeers.has('88002'),
                S.readConversationSequences.get('88002') || 0, S.conversationReadReportTimers.size];
            }"""), [2, True, 0, 0])
            self.assertFalse(reads)
            p.evaluate("() => { void loadConversationMessages('88002', {force:true}); }")
        release([event(100)])
        self.wait_for_held(p, reads)
        self.assertEqual([r["read_sequence"] for r in reads], [100])
        self.assertEqual(p.evaluate("[S.unreadTotal, S.imHistoryGapPeers.has('88002')]"), [0, False])
        self.assertEqual(p.locator("#im-log").get_by_text("同步消息 100", exact=True).count(), 1)

    def test_sync_late_archive_copy_does_not_erase_or_advance_verified_position(self):
        p, event, _ = self.open_sync_fixture()
        result = p.evaluate("""rows => {
          const peer = '88002';
          const position = () => [latestLoadedPeerMessageSequence(peer), latestLoadedPeerMessageTimestamp(peer)];
          const before = position();
          mergePeerMessages(peer, rows.map(row => timMessageEntry({...row, source:'archive'}, peer, '88001')));
          return [before, position(), conversationReadSnapshot(peer).read_sequence];
        }""", [event(100), event(105)])
        self.assertEqual(result, [[100, event(100)["timestamp"]], [100, event(100)["timestamp"]], 100])

    def test_sync_same_text_history_advances_the_sort_clock_without_showing_it(self):
        newer = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages" and newer:
                request.fulfill(json={"ok": True, "items": newer}, headers={"X-XBLY-Archive": "accepted"})
                return True

        p, event, _ = self.open_sync_fixture(handle)
        newer.append({**event(199), "text": "同步消息 100"})
        p.evaluate("() => loadConversationMessages('88002', {force:true})")
        self.assertFalse(p.locator(".conversation-card time").count())
        self.assertEqual(p.evaluate("conversationPreviewTimestamp(activeConversation())"), newer[0]["timestamp"])
        self.assertEqual(p.evaluate("activeConversation().preview_message_id"), newer[0]["id"])

    def test_sync_summary_recall_removes_a_loaded_body_even_when_history_is_stale(self):
        p, event, summary = self.open_sync_fixture()
        row = {**summary(100), "preview_revoked": True, "last_message": "消息已撤回"}
        p.evaluate("row => applyConversationSummaries([row])", row)
        self.assertEqual(p.locator("#im-log .chat-line.is-revoked").count(), 1)
        self.assertNotIn(event(100)["text"], p.locator("#im-log").inner_text())
        p.evaluate("() => loadConversationMessages('88002', {force:true})")
        self.assertEqual(p.locator("#im-log .chat-line.is-revoked").count(), 1)
        self.assertNotIn(event(100)["text"], p.locator(".conversation-preview").first.text_content())

    def test_sync_newer_archive_summary_immediately_repairs_open_zero_unread_chat_once(self):
        histories = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                histories.append(url.query)
                if len(histories) > 1:
                    request.fulfill(json={"ok": True, "items": [event(105)]},
                                    headers={"X-XBLY-Archive": "accepted"})
                    return True

        p, event, summary = self.open_sync_fixture(handle)
        row = {**summary(105), "source": "archive", "preview_source": "archive", "preview_provider": "jd-chat"}
        p.evaluate("row => applyConversationSummaries([row], {authority: 'archive'})", row)
        p.wait_for_function("() => !S.imMessageLoadingPeers.size")
        self.assertEqual(len(histories), 2)
        self.assertIn(event(105)["text"], p.locator("#im-log").inner_text())
        p.evaluate("row => applyConversationSummaries([row], {authority: 'archive'})", row)
        self.assertEqual(len(histories), 2)

    def test_missing_live_interval_is_not_acknowledged_by_the_buffered_tail(self):
        live, histories, reads = [], [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/live":
                live.append(url.query)
                if len(live) > 1:
                    request.fulfill(json={"ok": True, "connected": True, "cursor": "abc:55", "gap": True,
                                          "cursor_gap": True, "items": [event(120)]})
                    return True
            if url.path == "/api/im/messages":
                histories.append(url.query)
                if len(histories) > 2:
                    request.fulfill(headers={"X-XBLY-Archive": "accepted"},
                                    json={"ok": True, "items": [event(i) for i in range(101, 121)]})
                    return True
            if url.path == "/api/im/read":
                reads.append(request.request.post_data_json["read_sequence"])

        page, _, _ = self.open_sync_fixture(handle)
        page.evaluate("() => pollJdLiveMessages({ force: true })")
        page.wait_for_function("() => !S.imMessageLoadingPeers.size && S.imHistoryGapPeers.has('88002')")
        self.assertEqual(len(histories), 2)
        self.assertFalse(page.locator("#message-notice").is_visible())
        self.assertEqual(page.title(), "(1) XBLY")
        self.assertEqual(reads, [])
        with page.expect_response("**/api/im/read"):
            page.evaluate("() => loadConversationMessages('88002', {force: true})")
        self.assertFalse(page.evaluate("S.imHistoryGapPeers.has('88002')"))
        self.assertEqual(reads, [120])
        self.assertEqual(page.title(), "XBLY")

    def test_read_burst_serializes_and_only_persists_confirmed_snapshots(self):
        reads = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/read":
                reads.append(request)
                return True

        page, event, summary = self.open_sync_fixture(handle)
        page.evaluate("""row => {
          window.sentReads = [];
          window.sentLists = [];
          ensureMessageSyncChannel().postMessage = payload => {
            if (payload.type === 'read-watermark') sentReads.push(payload.sequence);
            if (payload.type === 'conversations') sentLists.push(payload.items[0]?.unread_count);
          };
          window.confirmedSeq = () => JSON.parse(localStorage.getItem(readConversationStorageKey()) || '[]')
            .find(row => row[0] === '88002')?.[2];
          applyJdLiveMessages([row]);
        }""", event(101))
        self.wait_for_held(page, reads)
        page.evaluate("rows => applyJdLiveMessages(rows)", [event(i) for i in (102, 103, 104)])
        page.wait_for_function("() => !S.conversationReadReportTimers.has('88002')")
        page.evaluate("""row => {
          advanceConversationReadWatermark('88099', {sequence: 5, timestamp: Date.now()});
          applyConversationSummaries([row], {broadcast: true});
        }""", summary(104, 4))
        self.assertEqual(len(reads), 1)
        self.assertEqual(page.evaluate("[S.unreadTotal, confirmedSeq(), sentLists, sentReads]"), [0, 100, [4], []])
        reads[0].fulfill(json={"ok": True})
        self.wait_for_held(page, reads, 2)
        self.assertEqual([r.request.post_data_json["read_sequence"] for r in reads], [101, 104])
        self.assertEqual(page.evaluate("[confirmedSeq(), sentReads]"), [101, [101]])
        reads[1].fulfill(status=503, json={"ok": False})
        page.wait_for_function("() => !S.pendingConversationReads.size")
        self.assertEqual(page.evaluate("[S.unreadTotal, confirmedSeq(), sentReads]"), [3, 101, [101]])

    def test_stale_read_rechecks_a_fresh_list_then_only_acknowledges_displayed_history(self):
        reads, histories, lists = [], [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/read":
                reads.append(request.request.post_data_json["read_sequence"])
                if len(reads) == 1:
                    request.fulfill(status=409, json={"ok": False, "code": "IM_READ_SNAPSHOT_STALE",
                                                     "latest_sequence": "104"})
                else:
                    request.fulfill(json={"ok": True})
                return True
            if url.path == "/api/im/conversations":
                lists.append(url.path)
                if reads:
                    request.fulfill(json={"ok": True, "provider": "jd-chat", "items": [summary(104, 4)]})
                    return True
            if url.path == "/api/im/messages" and reads:
                histories.append(request)
                return True

        p, event, _ = self.open_sync_fixture(handle)
        p.evaluate("""row => {
          S.conversationLastRefreshAt = Date.now();
          applyJdLiveMessages([row]);
        }""", event(101))
        self.wait_for_held(p, histories)
        p.wait_for_function("!S.conversationRefreshPromise && S.imHistoryGapPeers.has('88002')")
        self.assertTrue(p.locator("[data-chat-status-banner]").is_hidden())
        self.assertEqual((len(lists), reads), (2, [101]))
        # A higher unread list position invalidates the old local override.
        self.assertLessEqual(p.evaluate("S.readConversationSequences.get('88002') || 0"), 100)
        self.assertGreater(p.evaluate("S.unreadTotal"), 0)
        histories[0].fulfill(json={"ok": True, "provider": "jd-chat", "items": [event(i) for i in range(101, 105)]})
        p.locator("#im-log").get_by_text("同步消息 104", exact=True).wait_for()
        p.wait_for_function("!S.pendingConversationReads.size && S.readConversationSequences.get('88002') === 104")
        self.assertEqual((len(histories), reads), (1, [101, 104]))
        self.assertEqual(p.evaluate("[S.unreadTotal, S.imHistoryGapPeers.has('88002')]"), [0, False])

    def test_stale_read_fence_survives_older_history_and_a_live_cursor_gap(self):
        reads, histories, live = [], [], []
        through = [102]

        def handle(request, url, event, summary):
            if url.path == "/api/im/read":
                reads.append(request.request.post_data_json["read_sequence"])
                request.fulfill(status=409, json={"ok": False, "code": "IM_READ_SNAPSHOT_STALE",
                                                 "latest_sequence": "104"})
                return True
            if url.path == "/api/im/conversations" and reads:
                request.fulfill(json={"ok": True, "provider": "jd-chat", "items": [summary(101, 2)]})
                return True
            if url.path == "/api/im/messages" and reads:
                histories.append(url.path)
                request.fulfill(json={"ok": True, "provider": "jd-chat", "items": [event(through[0])]})
                return True
            if url.path == "/api/im/live":
                live.append(url.path)
                if len(live) > 1:
                    request.fulfill(json={"ok": True, "cursor": "abc:9", "cursor_gap": True,
                                          "connected": True, "items": [event(102)]})
                    return True

        p, event, _ = self.open_sync_fixture(handle)
        p.evaluate("row => applyJdLiveMessages([row])", event(101))
        p.wait_for_function("S.imHistoryGapPeers.has('88002') && !S.imMessageLoadingPeers.size")
        p.evaluate("pollJdLiveMessages({force:true})")
        p.wait_for_function("!S.imMessageLoadingPeers.size")
        self.assertGreaterEqual(len(histories), 2)
        self.assertEqual(p.evaluate("S.imHistoryRepairs.get('88002')?.sequence"), 104)
        self.assertTrue(p.evaluate("S.imHistoryGapPeers.has('88002')"))
        through[0] = 104
        p.evaluate("""() => {
          Object.defineProperty(document, "hidden", {get: () => true, configurable: true});
          return loadConversationMessages("88002", {force:true});
        }""")
        self.assertFalse(p.evaluate("S.imHistoryGapPeers.has('88002')"))
        self.assertEqual(reads, [101])
        self.assertFalse(p.evaluate("S.pendingConversationReads.size"))

    def test_stale_read_does_not_repeat_a_queued_report_below_the_required_sequence(self):
        reads, history = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/read":
                reads.append(request)
                return True
            if url.path == "/api/im/messages" and reads:
                history.append(request)
                return True
            if url.path == "/api/im/conversations" and reads:
                request.fulfill(json={"ok": True, "provider": "jd-chat", "items": [summary(104, 4)]})
                return True

        p, event, _ = self.open_sync_fixture(handle)
        p.evaluate("row => applyJdLiveMessages([row])", event(101))
        self.wait_for_held(p, reads)
        p.evaluate("row => applyJdLiveMessages([row])", event(102))
        p.wait_for_function("!S.conversationReadReportTimers.has('88002')")
        reads[0].fulfill(status=409, json={"ok": False, "code": "IM_READ_SNAPSHOT_STALE",
                                         "latest_sequence": "104"})
        self.wait_for_held(p, history)
        p.wait_for_function("!S.conversationRefreshPromise")
        self.assertEqual(len(reads), 1)
        history[0].fulfill(json={"ok": True, "provider": "jd-chat", "items": [event(103)]})
        p.wait_for_function("!S.imMessageLoadingPeers.size")
        self.assertEqual(len(history), 1)
        self.assertTrue(p.evaluate("S.imHistoryGapPeers.has('88002')"))
        self.assertEqual(len(reads), 1)

    def test_provider_confirmation_wins_over_a_lost_receipt_response(self):
        reads = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/read":
                reads.append(request)
                return True

        page, event, summary = self.open_sync_fixture(handle)
        page.evaluate("row => applyJdLiveMessages([row])", event(101))
        self.wait_for_held(page, reads)
        page.evaluate("row => applyConversationSummaries([row])", summary(101, 0))
        with page.expect_response("**/api/im/read"):
            reads[0].fulfill(status=503, json={"ok": False})
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        self.assertEqual(page.evaluate("[S.unreadTotal, S.readConversationSequences.get('88002')]"), [0, 101])

    def test_notice_touch_keeps_target_and_withdrawal_is_identity_scoped(self):
        page, event, _ = self.open_sync_fixture(enter=False)
        page.evaluate("""([first, second]) => {
          applyJdLiveMessages([first]);
          document.addEventListener('pointerdown', () => applyJdLiveMessages([second]), {once: true});
        }""", [event(101), event(102, "88099")])
        page.locator('[data-action="open-message-notice"]').tap()
        page.wait_for_function("() => S.activePeer === '88002'")
        page.wait_for_function("() => S.incomingNoticePeer === '88099'")
        self.assertEqual(page.evaluate("S.activePeer"), "88002")
        page.evaluate("""([oldId, nextId]) => {
          window.recall = id => applyJdLiveControls({revoked_messages:[{peer:'88099', from:'88099', message_id:id}]});
          recall(oldId);
          recall(nextId);
        }""", [event(101)["id"], event(103)["id"]])
        self.assertIn("同步消息 102", page.locator("#message-notice").inner_text())
        page.evaluate("id => recall(id)", event(102)["id"])
        self.assertFalse(page.locator("#message-notice").is_visible())
        page.evaluate("row => applyJdLiveMessages([row])", event(103, "88099"))
        self.assertFalse(page.locator("#message-notice").is_visible())
        self.assertTrue(page.evaluate("S.imMessages.find(m => m.sequence == 103).revoked"))
        self.assertNotIn("同步消息 103", page.locator("#message-notice").inner_text())

    def test_archive_only_paging_stays_available_without_reading_or_skipping_provider_history(self):
        provider_calls, archive_cursors, reads = [], [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                provider_calls.append(url.query)
                request.fulfill(status=503, headers={"Retry-After": "30"}, json={"ok": False})
                return True
            if url.path == "/api/archive/messages":
                cursor = parse_qs(url.query).get("cursor", [""])[0]
                archive_cursors.append(cursor)
                request.fulfill(json={"ok": True, "items": [event(81 if cursor else 90)],
                                      "next_cursor": "" if cursor else "p1", "has_more": not cursor})
                return True
            if url.path == "/api/im/read":
                reads.append(request)

        page, _, _ = self.open_sync_fixture(handle, enter=False)
        page.locator(".conversation-card").first.tap()
        page.locator("#im-log").get_by_text("同步消息 90", exact=True).wait_for()
        page.wait_for_function("!S.imMessageLoadingPeers.size")
        page.get_by_role("button", name="加载更早消息", exact=True).tap()
        page.locator("#im-log").get_by_text("同步消息 81", exact=True).wait_for()
        self.assertEqual(len(provider_calls), 1)
        self.assertEqual(archive_cursors, ["", "p1"])
        self.assertTrue(page.evaluate("S.imHistoryGapPeers.has('88002')"))
        self.assertEqual(reads, [])

    def test_non_overlapping_full_history_reopens_the_missing_interval(self):
        calls = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                before = parse_qs(url.query).get("before_seq", [""])[0]
                calls.append(before)
                if len(calls) > 1:
                    rows = range(101, 165) if before else range(165, 365)
                    request.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
                        "ok": True, "items": [event(i) for i in rows], "has_more": not before,
                    })
                    return True

        page, _, _ = self.open_sync_fixture(handle)
        page.evaluate("() => loadConversationMessages('88002', {force:true})")
        page.evaluate("() => loadOlderConversationMessages('88002')")
        self.assertEqual(calls, ["", "", "165"])
        self.assertEqual(page.evaluate("new Set(S.imMessages.map(entry => entry.sequence)).size"), 285)

    def test_count_and_notice_follow_authority_independently_from_cached_rows(self):
        snapshot = [100, 0]

        def handle(request, url, event, summary):
            if url.path == "/api/im/conversations":
                request.fulfill(json={"ok": True, "items": [summary(*snapshot)], "provider": "jd-chat"})
                return True

        page, event, _ = self.open_sync_fixture(handle, enter=False)
        page.evaluate("""row => {
          mergePeerMessages('88002', [timMessageEntry({...row, source:'archive'}, '88002', '88001')]);
          applyJdLiveMessages([row]);
          applyJdLiveMessages([row]);
        }""", event(101))
        self.assertEqual(page.evaluate("[S.imMessages.length, S.unreadTotal]"), [1, 1])
        self.assertIn("同步消息 101", page.locator("#message-notice").inner_text())
        # A second device read 101; 102 is now the only unread message.
        snapshot[:] = [102, 1]
        page.evaluate("() => refreshConversationSummary({force:true})")
        self.assertIn("同步消息 102", page.locator("#message-notice").inner_text())
        page.evaluate("() => advanceConversationReadWatermark('88002', {sequence: 101})")
        self.assertTrue(page.locator("#message-notice").is_visible())
        snapshot[:] = [102, 0]
        page.evaluate("() => refreshConversationSummary({force:true})")
        self.assertEqual(page.title(), "XBLY")
        self.assertFalse(page.locator("#message-notice").is_visible())

    def test_scrolled_chat_uses_one_inline_hint_for_summary_and_live_events(self):
        page, event, summary = self.open_sync_fixture()
        page.evaluate("""row => {
          cancelChatLogAutoScroll();
          $('im-log').scrollTop = 260;
          applyConversationSummaries([row]);
        }""", summary(101, 1))
        page.evaluate("row => applyJdLiveMessages([row, row])", event(101))
        jump = page.locator("[data-chat-jump-latest]")
        self.assertIn("查看 1 条新消息", jump.inner_text())
        self.assertFalse(page.locator("#message-notice").is_visible())
        page.evaluate("row => applyConversationSummaries([row])", summary(101, 0))
        self.assertEqual(jump.inner_text(), "回到底部")
        page.evaluate("row => applyJdLiveMessages([row])", event(102))
        self.assertIn("查看 1 条新消息", jump.inner_text())
        page.evaluate("id => applyJdLiveControls({revoked_messages:[{peer:'88002', message_id:id}]})", event(102)["id"])
        self.assertEqual(jump.inner_text(), "回到底部")
        self.assertEqual(page.title(), "XBLY")

    def test_receipt_before_history_applies_only_to_eligible_earlier_outgoing_rows(self):
        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                rows = [{**event(i), "from": "88001", "to": "88002"} for i in range(98, 102)]
                request.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={"ok": True, "items": rows})
                return True

        page, event, _ = self.open_sync_fixture(handle, enter=False)
        page.evaluate("""timestamp => applyJdLiveControls({
          read_receipt_peers:['88002'], read_receipt_times:{'88002':timestamp}
        })""", event(100)["timestamp"])
        page.locator(".conversation-card").first.tap()
        page.wait_for_function("() => S.imMessageLoadedPeers.has('88002')")
        self.assertEqual(page.evaluate("S.imMessages.map(m => m.peerRead)"), [True, True, True, False])

    def test_history_inflight_failure_and_recovery_keep_authoritative_unread(self):
        paths = []
        held = []
        receipts = []
        now = int(time.time()) - 5

        def intercept(request, url):
            paths.append(url.path)
            if url.path == "/api/im/conversations":
                request.fulfill(json={"ok": True, "provider": "jd-chat", "items": [{
                    "source": "jd_chat", "provider": "jd-chat", "peer_id": "88002",
                    "uid": "88002", "nickname": NAME, "user": {"uid": "88002", "nickname": NAME},
                    "timestamp": now, "last_message": "等待同步的消息", "preview_timestamp": now,
                    "activity_sequence": 82, "preview_sequence": 82, "unread_count": 2,
                    "unread_authoritative": True, "jd_unread_authoritative": True,
                }]})
                return True
            if url.path == "/api/im/live":
                request.fulfill(json={"ok": True, "connected": True, "cursor": "a:1",
                                      "provider": "jd-chat", "items": []})
                return True
            if url.path == "/api/im/messages":
                held.append(request)
                return True
            if url.path == "/api/im/read":
                receipts.append(request.request.post_data_json)

        page = self.open_page(intercept=intercept)
        page.wait_for_function("() => S.jdLiveConnected && S.unreadTotal === 2")
        page.locator(".unread-filter").click()
        self.assertEqual(page.locator(".unread-filter").get_attribute("aria-pressed"), "true")
        with page.expect_request("**/api/im/messages?*"):
            page.locator(".conversation-card").first.click()
        page.locator("#im-text").wait_for()
        page.evaluate("""() => {
          window.dispatchEvent(new Event("focus"));
          window.dispatchEvent(new Event("focus"));
          void loadConversationMessages("88002", {force:true});
          void runMessageSyncCycle();
        }""")
        self.assertEqual(page.title(), "(2) XBLY")
        self.wait_for_held(page, held)
        held[0].fulfill(status=503, headers={"Retry-After": "30"}, json={"ok": False})
        retry = page.get_by_role("button", name="重新加载", exact=True)
        retry.wait_for()
        self.assertEqual(page.title(), "(2) XBLY")
        self.assertTrue(page.evaluate("S.imHistoryRetryAt.get('88002') >= Date.now() + 25000"))
        page.evaluate("() => loadConversationMessages('88002', {force:true, automatic:true})")
        self.assertEqual(len(held), 1)
        self.assertEqual(receipts, [])
        with page.expect_request("**/api/im/messages?*"):
            retry.click()
        self.wait_for_held(page, held, 2)
        with page.expect_response("**/api/im/read"):
            held[1].fulfill(headers={"X-XBLY-Archive": "accepted"}, json={"ok": True, "items": [{
                "id": "entry-82", "source": "jd_chat", "provider": "jd-chat", "sequence": 82,
                "from": "88002", "to": "88001", "type": "text", "text": "最新记录已同步",
                "timestamp": now,
            }]})
        page.locator("#im-log").get_by_text("最新记录已同步", exact=True).wait_for()
        self.assertEqual(page.title(), "XBLY")
        self.assertEqual([r["read_sequence"] for r in receipts], [82])
        for path in ("/api/im/conversations", "/api/archive/conversations", "/api/im/message-policy"):
            self.assertEqual(paths.count(path), 1, paths)
        self.assertNotIn("/api/archive/messages/batch", paths)

    def test_match_likes_are_read_only_do_not_auto_visit_and_page_separately(self):
        reads, details, decisions = [], [], []

        def intercept(r, url):
            if url.path == "/api/profile/likes":
                values = parse_qs(url.query)
                direction = values["direction"][0]
                index = int(values["page"][0])
                reads.append((direction, index))
                row = {"id": "88002", "nickname": "听海", "kind": "喜欢"}
                if direction == "sent":
                    rows = []
                elif not index:
                    rows = [row]
                else:
                    rows = [row, {"id": "88015", "nickname": "云朵", "kind": "超级喜欢"}]
                r.fulfill(json={"ok": True, "direction": direction, "page": index, "items": rows,
                                "next_page": index + 1 if rows else None})
                return True
            if url.path == "/api/profile/user":
                details.append(url.query)
            # Login startup clears the previously disabled voice queue once.
            if (r.request.method == "POST" and url.path != "/api/match/voice/cancel"
                    and any(word in url.path for word in ("follow", "match", "like"))):
                decisions.append(url.path)
            return False

        page = self.open_page(320, 568, route="match", intercept=intercept)
        entry = page.get_by_role("button", name="喜欢记录")
        entry.wait_for()
        self.assertEqual(reads, [])
        entry.tap()
        sheet = page.locator("#likes-dialog")
        sheet.get_by_text("听海", exact=True).wait_for()
        self.assertFalse(sheet.locator('[data-action="open-chat"]').count())
        more = sheet.get_by_role("button", name="加载更多")
        more.tap()
        sheet.get_by_text("超级喜欢", exact=True).wait_for()
        self.assertEqual(sheet.locator(".user-card").count(), 2)
        more.tap()
        more.wait_for(state="hidden")
        self.assertEqual(sheet.locator(".user-card").count(), 2)
        self.assertFalse(details)
        sheet.get_by_role("button", name="我喜欢的").tap()
        sheet.get_by_text("还没有喜欢的人").wait_for()
        self.assertFalse(sheet.locator(".user-card").count())
        sheet.get_by_role("button", name="喜欢我的").tap()
        sheet.get_by_text("听海", exact=True).wait_for()
        self.assertEqual(reads, [("received", 0), ("received", 1), ("received", 2), ("sent", 0), ("received", 0)])
        self.assertFalse(details)
        page.add_style_tag(content="html {font-size: 200% !important}")
        self.assertLessEqual(sheet.evaluate("el=>el.scrollWidth-el.clientWidth"), 1)
        page.add_style_tag(content="html {font-size: 100% !important}")
        sheet.locator('[data-action="open-profile"]').tap()
        page.locator("#profile-dialog .profile-hero-title").wait_for()
        page.go_back()
        page.locator("#profile-dialog").wait_for(state="hidden")
        sheet.get_by_text("听海", exact=True).wait_for()
        self.assertEqual(len(details), 1)
        page.go_back()
        sheet.wait_for(state="detached")
        self.assertFalse(decisions)

    def test_match_likes_can_switch_away_from_a_stalled_list_and_recover_without_replaying(self):
        held = []
        sent = []

        def intercept(r, url):
            if url.path != "/api/profile/likes":
                return False
            if "received" in url.query:
                # Keep the request pending through the assertions, not past context teardown.
                self.addCleanup(r.abort)
                held.append(r)
            elif not sent:
                sent.append(r)
                r.fulfill(status=503, json={"ok": False, "error": "暂时无法读取喜欢记录"})
            else:
                sent.append(r)
                r.fulfill(json={"ok": True, "direction": "sent", "page": 0, "items": [], "hidden": True})
            return True

        page = self.open_page(1220, 770, route="match", mobile=False, intercept=intercept)
        page.get_by_role("button", name="喜欢记录").click()
        sheet = page.locator("#likes-dialog")
        self.wait_for_held(page, held)
        sheet.get_by_role("button", name="我喜欢的").click()
        sheet.get_by_text("暂时无法读取喜欢记录").wait_for()
        self.assertNotIn("还没有", sheet.inner_text())
        sheet.get_by_role("button", name="刷新").click()
        sheet.get_by_text("部分记录当前不可见").wait_for()
        self.assertEqual(len(held), 1)
        self.assertEqual(len(sent), 2)
        self.assertTrue(all(r.request.method == "GET" for r in sent + held))

    def test_match_history_is_optional_and_double_submission_cannot_spend_twice(self):
        held = []
        attempts = []

        def intercept(request, url):
            if url.path == "/api/match/history" and not held:
                held.append(request)
                return True
            if url.path in ("/api/match/online", "/api/match/local"):
                attempts.append(request)
                return True

        page = self.open_page(320, 568, route="match", intercept=intercept)
        online = page.locator('.match-submit[value="online"]')
        local = page.locator('.match-submit[value="local"]')
        online.wait_for()
        self.wait_for_held(page, held)
        for button in (online, local):
            rect = button.bounding_box()
            self.assertLessEqual(rect["y"] + rect["height"], page.locator("#bottom-nav").bounding_box()["y"])
            self.assertTrue(button.is_enabled())
        confirmations = []
        page.on("dialog", lambda dialog: (confirmations.append(dialog.message), dialog.accept()))
        with page.expect_request("**/api/match/online"):
            online.click()
        self.assertIn("可能消耗 1 张匹配卡", confirmations[0])
        self.wait_for_held(page, attempts)
        self.assertTrue(online.is_disabled())
        self.assertTrue(local.is_disabled())
        self.assertTrue(page.locator('.match-filter-form input').first.is_disabled())
        self.assertIn("已锁定", page.locator("#match-property-hint").text_content())
        page.evaluate("() => runMatch('/api/match/local')")
        self.assertEqual(len(attempts), 1)
        held[0].fulfill(status=503, json={"ok": False})
        page.locator("#discovery-tab-online").click()
        page.locator("#discovery-panel").wait_for()
        attempts[0].fulfill(json={"ok": True, "matched": True, "message": "迟到的匹配结果"})
        page.wait_for_function("() => !S.matchSubmitting")
        self.assertNotIn("迟到的匹配结果", page.locator("#page-root").inner_text())
        page.locator("#match-hub-tab-match").click()
        page.locator("#match-hub-panel").wait_for()
        self.assertNotIn("迟到的匹配结果", page.locator("#match-hub-panel").inner_text())
        self.assertEqual(len(attempts), 1)

    def test_match_filters_expose_selection_and_history_without_submitting_or_moving_tabs(self):
        submissions = []
        peer = {"user_id": "88002", "nickname": NAME, "city": "杭州"}

        def intercept(r, url):
            if url.path in ("/api/match/online", "/api/match/local", "/api/social/visit"):
                submissions.append(url.path)
            elif url.path == "/api/match/status":
                r.fulfill(json={"ok": True, "display": {"online": 2, "local": 0, "card": 3},
                                "latest_match": {"peer": peer, "matched_at": int(time.time())}})
                return True
            elif url.path == "/api/match/history":
                r.fulfill(json={"ok": True, "items": [
                    {**peer, "match_mode": "local", "matched_at": int(time.time()) - 120},
                    {"user_id": "88003", "nickname": "小川", "match_mode": "online"},
                ]})
                return True
            elif url.path == "/api/im/message-policy":
                r.fulfill(json={"ok": True, "allowed_peers": ["88002"], "blocked_peers": ["88003"]})
                return True

        page = self.open_page(1280, 820, route="nearby", mobile=False, intercept=intercept)
        tab = page.locator("#match-hub-tab-match")
        tab.wait_for()
        before = tab.bounding_box()
        tab.click()
        page.locator(".match-history-card").first.wait_for()
        for key in ("x", "y", "width", "height"):
            self.assertAlmostEqual(tab.bounding_box()[key], before[key], delta=1, msg=key)
        setup = page.locator(".match-setup")
        history = page.locator(".match-history-section")
        self.assertLess(setup.bounding_box()["x"] + setup.bounding_box()["width"], history.bounding_box()["x"])
        self.assertIn("同城匹配", history.locator(".match-history-mode").first.inner_text())
        self.assertTrue(history.locator(".match-history-mode [title]").first.get_attribute("title"))
        page.locator('#match-result [data-action="open-profile"]').wait_for()
        self.assertTrue(history.locator(".profile-visit-notice").is_visible())
        self.assertTrue(setup.locator(".profile-visit-notice").is_hidden())
        self.assertTrue(history.locator('[data-uid="88003"][data-action="open-chat"]').is_hidden())
        result_chat = setup.get_by_role("button", name=f"与{NAME}聊天")
        result_chat.wait_for()
        self.assertTrue(result_chat.locator("span").is_visible())
        page.set_viewport_size({"width": 320, "height": 680})
        self.assertTrue(setup.locator(".profile-visit-notice").is_visible())
        self.assertTrue(history.locator(".profile-visit-notice").is_hidden())
        self.assertTrue(result_chat.locator("span").is_hidden())
        self.assertTrue(result_chat.locator("svg").is_visible())
        self.assertLessEqual(setup.bounding_box()["y"] + setup.bounding_box()["height"], history.bounding_box()["y"] + 1)
        form = page.locator(".match-filter-form")
        picker = form.locator(".match-preferences summary")
        self.assertIn("性别不限 · 双", picker.inner_text())
        self.assertTrue(form.locator(".match-choices").is_hidden())
        picker.click()
        form.get_by_role("radio", name="女").check()
        form.get_by_role("checkbox", name="Z").check()
        self.assertIn("女 · 双/Z 轮换", picker.inner_text())
        self.assertEqual(form.locator('input[type="radio"]:checked').input_value(), "女")
        self.assertEqual(form.locator('input:checked + span svg[aria-hidden=true]:visible').count(), 2)
        self.assertEqual(form.locator('input:not(:checked) + span svg:visible').count(), 0)
        self.assertTrue(form.locator('input[type="checkbox"]').evaluate_all("""inputs=>inputs.every(input=>{
          const marks = [...input.nextElementSibling.querySelectorAll("svg")].filter(s=>s.getClientRects().length);
          if (!input.checked) return marks.length===0;
          const expected = document.createElement("div");
          expected.innerHTML = uiIcon("check");
          return marks.length===1 && marks[0].isEqualNode(expected.firstElementChild);
        })"""))
        self.assertTrue(form.locator(".match-filter-option").evaluate_all(
            "els=>els.length === 6 && els.every(e=>e.clientHeight >= 44 && e.clientWidth >= 44)"
        ))
        picker.click()
        self.assertIn("女 · 双/Z 轮换", picker.inner_text())
        self.assertTrue(form.locator(".match-choices").is_hidden())
        self.assertEqual(submissions, [])

    def test_match_preference_keys_and_empty_selection_do_not_start_a_match(self):
        posts = []

        def intercept(request, url):
            if url.path == "/api/match/status":
                request.fulfill(json={"ok": True, "display": {"online": 2, "local": 0, "card": 3}})
                return True
            if url.path in ("/api/match/online", "/api/match/local"):
                posts.append((url.path, request.request.post_data_json))
                request.fulfill(json={"ok": True, "matched": False})
                return True

        page = self.open_page(390, 844, route="match", intercept=intercept)
        form = page.locator(".match-filter-form")
        picker = form.locator(".match-preferences summary")
        picker.press("Enter")
        hint = form.get_by_role("status")
        double = form.get_by_role("checkbox", name="双")
        self.assertIn("可多选", hint.inner_text())
        first_y = form.locator(".match-submit").first.bounding_box()["y"]
        form.get_by_role("radio", name="不限").press("ArrowRight")
        male = form.get_by_role("radio", name="男")
        self.assertTrue(male.is_checked())
        male.press("Enter")
        double.press("Enter")
        form.evaluate("f => f.requestSubmit()")
        self.assertTrue(double.is_checked())
        double.press("Space")
        self.assertFalse(double.is_checked())
        self.assertEqual(form.locator("fieldset[aria-invalid=true]").get_attribute("aria-describedby"), hint.get_attribute("id"))
        self.assertIn("至少选一种", hint.inner_text())
        self.assertEqual(form.locator(".match-submit:disabled").count(), 2)
        self.assertEqual(form.locator("input:enabled").count(), 6)
        self.assertTrue(double.evaluate("e=>e===document.activeElement"))
        double.press("Escape")
        self.assertTrue(picker.evaluate("e=>e===document.activeElement"))
        self.assertIn("男 · 请选择属性", picker.inner_text())
        self.assertTrue(form.locator(".match-choices").is_hidden())
        # A temporary empty draft must survive a quota refresh and HTML-only
        # cache restore, without resurrecting the server default or enabling a CTA.
        form.locator(".match-balance summary").click()
        page.get_by_role("button", name="刷新次数").click()
        page.wait_for_function("() => !document.querySelector('.match-quota-retry').disabled")
        page.locator("#discovery-tab-online").click()
        page.locator("#discovery-panel").wait_for()
        page.evaluate("() => { S.routeDomCache.clear(); S.panelDomCache.clear(); }")
        page.locator("#match-hub-tab-match").click()
        self.assertIn("男 · 请选择属性", picker.inner_text())
        picker.click()
        self.assertTrue(form.locator(".match-stats-grid").is_hidden())
        double.wait_for()
        self.assertTrue(male.is_checked())
        self.assertFalse(double.is_checked())
        self.assertEqual(form.locator(".match-submit:disabled").count(), 2)
        form.get_by_role("checkbox", name="B").tap()
        self.assertEqual(form.locator(".match-submit:enabled").count(), 2)
        form.get_by_role("checkbox", name="Z").press("Space")
        self.assertIn("男 · Z/B 轮换", picker.inner_text())
        self.assertEqual(hint.inner_text(), "每次用一种")
        self.assertEqual(form.locator("[aria-invalid=true]").count(), 0)
        self.assertAlmostEqual(form.locator(".match-submit").first.bounding_box()["y"], first_y, delta=1)
        picker.press("Space")
        self.assertTrue(form.locator(".match-choices").is_hidden())
        self.assertEqual(posts, [])
        with page.expect_response("**/api/match/local"):
            form.locator('.match-submit[value="local"]').press("Enter")
        self.assertEqual(posts, [("/api/match/local", {"gender": "男", "properties": ["Z", "B"]})])

    def test_match_draft_survives_new_prices_but_never_overrides_a_waiting_match(self):
        status = {"ok": True, "display": {"online": 2, "local": 0, "card": 3}}
        posts = []

        def intercept(request, url):
            if url.path == "/api/match/status":
                request.fulfill(json=status)
                return True
            if url.path in ("/api/match/online", "/api/match/local"):
                posts.append(url.path)
                request.fulfill(json={"ok": True})
                return True

        page = self.open_page(390, 844, route="match", intercept=intercept)
        form = page.locator(".match-filter-form")
        picker = form.locator(".match-preferences summary")
        picker.click()
        female = form.get_by_role("radio", name="女")
        female.check()
        form.get_by_role("checkbox", name="双").uncheck()
        page.locator("#discovery-tab-online").click()
        page.locator("#discovery-panel").wait_for()
        # Simulate the short-lived quota cache going stale in another tab.
        page.evaluate("""() => {
          for (const cache of [S.pageCache, S.panelCache])
            cache.get("match:match").time -= FAST_VIEW_CACHE_TTL_MS + 1;
        }""")
        status["display"]["online"] = 0
        page.locator("#match-hub-tab-match").click()
        form.get_by_text("消耗 1 张匹配卡").wait_for()
        self.assertIn("女 · 请选择属性", picker.inner_text())
        picker.click()
        self.assertTrue(female.is_checked())
        self.assertEqual(form.locator("input[name=property]:checked").count(), 0)
        self.assertEqual(form.locator(".match-submit:disabled").count(), 2)

        status["filters"] = {"gender": "男", "properties": ["Z"]}
        status["waiting"] = {"request_id": "queued", "status": "waiting",
                             "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 300))}
        for remaining in (1, 0):
            status["display"]["local"] = remaining
            page.evaluate("() => switchMatchHubTab('match', {force: true})")
            self.assertIn("男 · Z", picker.inner_text())
            picker.click()
            self.assertTrue(form.get_by_role("radio", name="男").is_checked())
            self.assertTrue(form.get_by_role("checkbox", name="Z").is_checked())
            self.assertEqual(form.locator("input:disabled, button:disabled").count(), 8)
            self.assertIn("匹配中", form.get_by_role("status").inner_text())
        del status["waiting"]
        page.evaluate("() => switchMatchHubTab('match', {force: true})")
        picker.click()
        self.assertTrue(form.get_by_role("checkbox", name="Z").is_checked())
        self.assertEqual(form.locator(":disabled").count(), 0)
        self.assertEqual(posts, [])

    def test_match_filters_keep_touch_targets_and_visible_costs_with_large_type(self):
        def quota(request, url):
            if url.path == "/api/match/status":
                request.fulfill(json={"ok": True, "display": {"online": 2, "local": 0, "card": 3}})
                return True

        page = self.open_page(320, 568, route="match", intercept=quota)
        # Measure at rest, not mid-transition as the pressed summary returns from scale(.985).
        page.emulate_media(reduced_motion="reduce")
        form = page.locator(".match-filter-form")
        picker = form.locator(".match-preferences summary")
        picker.click()
        form.get_by_role("checkbox", name="Z").check()
        form.get_by_role("checkbox", name="B").check()
        for width, height, zoom in ((320, 568, 100), (320, 568, 150), (320, 568, 200), (360, 740, 125),
                                    (390, 844, 100), (568, 320, 100), (768, 1024, 100), (1280, 820, 100)):
            picker.click()
            page.set_viewport_size({"width": width, "height": height})
            page.evaluate("z => {document.documentElement.style.fontSize=z+'%'; window.scrollTo(0,0)}", zoom)
            collapsed = form.evaluate("""f=>{
              const rect = el=>el.getBoundingClientRect();
              const [a,b] = [...f.querySelectorAll('summary')].map(rect);
              const [online,local] = [...f.querySelectorAll('.match-submit')].map(rect);
              return {
                tools: [a,b].every(r=>r.width>=44 && r.height>=44 && r.right<=innerWidth && r.bottom<=online.top) &&
                  (a.right<=b.left || a.bottom<=b.top) && !f.querySelector('details[open]') &&
                  document.documentElement.scrollWidth<=innerWidth,
                height: online.top-rect(f).top, local: local.bottom,
                fold: rect(document.querySelector('#bottom-nav')).top || innerHeight,
              };
            }""")
            self.assertTrue(collapsed["tools"], (width, zoom, collapsed))
            self.assertLessEqual(collapsed["local"], collapsed["fold"] + 1, (width, zoom))
            if zoom == 100:
                self.assertLessEqual(collapsed["height"], 60)
            picker.click()
            metrics = form.evaluate("""f=>{
              const rect = el=>el.getBoundingClientRect();
              const groups = Array.from(f.querySelectorAll('fieldset'));
              const hint = rect(f.querySelector('#match-property-hint'));
              const [online,local] = Array.from(f.querySelectorAll('.match-submit'), rect);
              return {
                safe: groups.every(g=>{
                  const title = rect(g.querySelector('legend'));
                  const options = [...g.querySelectorAll('input')].map(rect);
                  return options.length===3 && options.every((r,i)=>
                    r.width>=44 && r.height>=44 && r.right<=innerWidth &&
                    (r.bottom<=hint.top || r.top>=hint.bottom) &&
                    (title.right<=r.left || title.bottom<=r.top) && (!i || options[i-1].right<=r.left+.1));
                }) && hint.bottom<=online.top && document.documentElement.scrollWidth<=innerWidth &&
                  Array.from(f.querySelectorAll('[data-match-cost]')).every(el=>
                    rect(el).height < 1.1*parseFloat(getComputedStyle(el).lineHeight) &&
                    rect(el).right <= rect(el.closest('button')).right),
                height: online.top - rect(f).top, online: online.bottom, local: local.bottom,
                fold: rect(document.querySelector('#bottom-nav')).top || innerHeight,
              };
            }""")
            self.assertTrue(metrics["safe"], (width, zoom, metrics))
            self.assertLessEqual(metrics["online"], metrics["fold"] + 1, (width, zoom))
            if zoom <= 150:
                self.assertLessEqual(metrics["local"], metrics["fold"] + 1, (width, zoom))
            if zoom == 100:
                self.assertLessEqual(metrics["height"], 150)
        page.set_viewport_size({"width": 320, "height": 568})
        page.emulate_media(forced_colors="active")
        page.evaluate("document.documentElement.style.fontSize = '200%'")
        action = form.locator(".match-submit").first
        first_y = action.bounding_box()["y"]
        form.get_by_role("checkbox", name="Z").uncheck()
        form.get_by_role("checkbox", name="双").uncheck()
        form.get_by_role("checkbox", name="B").uncheck()
        self.assertAlmostEqual(action.bounding_box()["y"], first_y, delta=1)

    def test_match_controls_are_distinct_tappable_surfaces_during_refresh(self):
        statuses, held = [], []

        def intercept(route, url):
            if url.path != "/api/match/status":
                return False
            statuses.append(url.path)
            if len(statuses) == 1:
                route.fulfill(json={"ok": True, "display": {"online": 2, "local": 0, "card": 3}})
            else:
                held.append(route)
            return True

        page = self.open_page(320, 568, route="match", intercept=intercept)
        summary = page.locator(".match-balance summary")
        retry = page.get_by_role("button", name="刷新次数")
        history = page.get_by_role("button", name="刷新历史")
        summary.wait_for()
        history.wait_for()
        self.assertTrue(page.locator(".match-quota-retry").is_hidden())
        page.locator(".match-preferences summary").click()
        summary.press("Enter")
        self.assertTrue(page.locator(".match-stats-grid").is_visible())
        self.assertTrue(page.locator(".match-choices").is_hidden())
        self.assertEqual(statuses, ["/api/match/status"])
        self.assertTrue(page.locator(".match-page").evaluate("""page=>{
          const buttons = [...page.querySelectorAll('.match-submit, .match-filter-form .btn, .match-section-head button')];
          const styles = buttons.map(b=>getComputedStyle(b));
          return buttons.length === 7 && new Set(styles.map(s=>s.borderRadius)).size === 1 &&
            buttons.every((b,i)=>b.offsetHeight >= 44 && styles[i].backgroundColor !== 'rgba(0, 0, 0, 0)') &&
            buttons.filter(b=>b.matches('.btn')).every(b=>getComputedStyle(b).borderStyle === 'solid' &&
              getComputedStyle(b).borderColor !== 'rgba(0, 0, 0, 0)');
        }"""))
        self.assertEqual(retry.bounding_box()["width"], history.bounding_box()["width"])
        retry.tap()
        self.wait_for_held(page, held)
        self.assertTrue(retry.is_disabled())
        for size in ("100%", "125%", "200%"):
            page.evaluate("size=>document.documentElement.style.fontSize=size", size)
            self.assertTrue(summary.evaluate("""s=>{
              const a=s.getBoundingClientRect(), b=document.querySelector('.match-quota-retry').getBoundingClientRect();
                  const c=document.querySelector('.match-stats-grid').getBoundingClientRect();
                  return a.bottom < b.top && c.right < b.left && b.right <= innerWidth &&
                document.documentElement.scrollWidth <= innerWidth;
            }"""), size)
        held[0].fulfill(json={"ok": True, "display": {"online": 1, "local": 0, "card": 3}})
        page.locator('#match-stats .match-stats-grid').get_by_text("1 次", exact=True).wait_for()
        self.assertTrue(retry.is_enabled())

    def test_match_quota_retry_is_read_only_and_two_tabs_share_submission_lock(self):
        posts, statuses = [], []

        def intercept(request, url):
            if url.path == "/api/match/status":
                statuses.append(url.path)
                request.fulfill(json={
                    "ok": True, "nums_ok": len(statuses) > 1, "cards_ok": True,
                    "display": {"online": 0, "local": 2, "card": 4},
                })
                return True
            if url.path in ("/api/match/online", "/api/match/local"):
                posts.append(request)
                return True

        page = self.open_page(route="match", intercept=intercept)
        retry = page.locator('[data-action="match-stats-refresh"]')
        cost = page.locator('[data-match-cost="online"]')
        cost.wait_for()
        self.assertEqual(cost.get_attribute("data-known"), "false")
        self.assertIn("次数未知", cost.inner_text())
        self.assertNotIn("在线免费", page.locator("#match-stats").inner_text())
        self.assertTrue(page.locator(".match-stats-grid").is_hidden())
        summary = page.locator(".match-balance summary")
        summary.click()
        retry.press("Enter")
        page.locator("#match-stats").get_by_text("在线免费", exact=True).wait_for()
        self.assertTrue(summary.evaluate("e=>e===document.activeElement"))
        page.keyboard.press("Escape")
        self.assertTrue(page.locator(".match-stats-grid").is_hidden())
        self.assertEqual(cost.get_attribute("data-known"), "true")
        self.assertIn("消耗 1 张匹配卡", cost.inner_text())
        self.assertIn("免费 · 余 2 次", page.locator('[data-match-cost="local"]').inner_text())
        self.assertEqual(len(posts), 0)
        self.assertEqual(len(statuses), 2)
        other = page.context.new_page()
        other.set_default_timeout(5000)
        other.goto("https://xbly.test/#/match")
        other.locator(".match-submit").first.wait_for()
        page.locator('.match-submit[value="online"]').click()
        self.wait_for_held(page, posts)
        other.locator('.match-submit[value="local"]').click()
        other.locator("#match-result").get_by_text("另一个页面正在匹配").wait_for()
        self.assertEqual(len(posts), 1)
        posts[0].fulfill(status=502, json={"ok": False, "error": "暂时无法确认匹配结果"})
        page.locator("#match-result .error-state").wait_for()
        page.locator("#match-result .error-state button").click()
        page.wait_for_function("() => !S.matchSubmitting && !document.querySelector('#match-result .error-state')")
        self.assertEqual(len(posts), 1)

    def test_profile_partial_counts_retry_editor_cancel_and_private_reminders(self):
        held = []
        paths = []

        def intercept(request, url):
            # A delayed stats reply can outlive the notification poll timer.
            if url.path.startswith("/api/social/") and url.path != "/api/social/notifications":
                paths.append(url.path)
                if url.path == "/api/social/fans" and not held:
                    held.append(request)
                    return True
                request.fulfill(json={"ok": True, "count": 17})
                return True

        page = self.open_page(route="me", intercept=intercept)
        page.wait_for_function("() => document.querySelector('[data-me-stat=friends]')?.textContent === '17'")
        self.assertEqual(page.locator("[data-me-stat=fans]").inner_text(), "—")
        self.wait_for_held(page, held)
        held[0].fulfill(status=503, json={"ok": False})
        page.locator('[data-action="retry-me-stats"]').click()
        page.wait_for_function("() => document.querySelector('[data-me-stat=fans]')?.textContent === '17'")
        self.assertCountEqual(paths, [
            "/api/social/friends", "/api/social/follows", "/api/social/visitors",
            "/api/social/fans", "/api/social/fans",
        ])
        self.assertTrue(page.locator("#profile-editor").is_hidden())
        page.locator('[data-action="focus-profile-editor"]').click()
        page.locator("#profile-nickname").fill("未保存编辑")
        page.locator('[data-action="cancel-profile-editor"]').click()
        self.assertTrue(page.locator("#profile-editor").is_visible())
        page.get_by_role("button", name="放弃修改").click()
        self.assertTrue(page.locator("#profile-editor").is_hidden())
        self.assertEqual(page.locator("#profile-nickname").input_value(), "测试窗口")
        page.evaluate("""() => {
          window.notices = [];
          window.permissionCount = 0;
          window.Notification = class {
            static permission = "default";
            static async requestPermission() { permissionCount++; return this.permission = "granted"; }
            constructor(title, options) { notices.push({title, options}); }
            close() { window.didClose = true; }
          };
        }""")
        page.locator("#mine-tab-settings").click()
        toggle = page.get_by_role("switch", name="系统消息提醒")
        toggle.wait_for()
        self.assertFalse(toggle.is_checked())
        self.assertEqual(page.evaluate("permissionCount"), 0)
        toggle.click()
        page.wait_for_function("() => systemNoticeEnabled()")
        self.assertTrue(toggle.is_checked())
        page.evaluate("""() => {
          Object.defineProperty(document, "hidden", {configurable:true, value:true});
          notifyIncomingMessage({peer:"88099", name:"秘密昵称", preview:"私密内容"});
          delete document.hidden;
        }""")
        self.assertEqual(page.evaluate("permissionCount"), 1)
        self.assertEqual(page.evaluate("notices"), [{
            "title": "XBLY 收到新消息", "options": {"body": "点击查看聊天", "tag": "xbly-message"},
        }])
        toggle.click()
        page.wait_for_function("() => !systemNoticeEnabled() && window.didClose === true")
        self.assertFalse(toggle.is_checked())

    def test_system_reminder_switch_rolls_back_when_permission_is_not_granted(self):
        page = self.open_page(route="settings", init_script="""
          window.Notification = class {
            static permission = "default";
            static async requestPermission() { return this.permission; }
          };
        """)
        toggle = page.get_by_role("switch", name="系统消息提醒")
        toggle.press("Space")
        page.wait_for_function("""() => {
          const input=document.querySelector('[data-setting=message-reminders]');
          return input?.dataset.pending === "false" && !input.checked && !input.disabled;
        }""")
        self.assertFalse(page.evaluate("systemNoticeEnabled()"))
        page.evaluate("Notification.requestPermission = async () => Notification.permission = 'denied'")
        toggle.tap()
        page.locator("#message-reminders").get_by_text("此站点的通知被阻止", exact=False).wait_for()
        self.assertEqual(toggle.count(), 0)

    def test_moment_search_clear_and_late_page_do_not_mix_feeds(self):
        held = []
        requests = []

        def post(pid, text):
            return {"id": str(pid), "uid": "88002", "nickname": NAME, "content": text, "text": text}

        def intercept(request, url):
            if url.path != "/api/moments/posts":
                return
            query = parse_qs(url.query)
            requests.append(query)
            if query.get("search") == ["长岛"]:
                request.fulfill(json={"ok": True, "items": [post(2, "搜索长岛结果")], "next_cursor": "1"})
            elif query.get("tab") == ["最新"]:
                request.fulfill(json={"ok": True, "items": [post(3, "按时间显示")],
                                      "has_more": False, "next_cursor": "8"})
            elif query.get("cursor") == ["2"]:
                if not held:
                    held.append(request)
                else:
                    # Restoring the original tab can ask for its next page again.
                    request.fulfill(json={"ok": True, "items": [], "has_more": False})
            else:
                request.fulfill(json={"ok": True, "items": [post(1, "原始推荐"), post(1, "重复内容")],
                                      "next_cursor": "2"})
            return True

        page = self.open_page(route="moments", intercept=intercept)
        page.locator('#moment-feed [data-post-id="1"]').wait_for()
        self.assertEqual(page.locator("#moment-feed [data-post-card]").count(), 1)
        page.wait_for_function("() => document.querySelector('[data-action=moment-load-more]')?.dataset.loadingMore === '1'")
        self.wait_for_held(page, held)
        page.locator("[data-action=moment-search-toggle]").click()
        search = page.get_by_role("searchbox", name="搜索动态内容")
        search.fill("长岛")
        search.press("Enter")
        page.locator('#moment-feed [data-post-id="2"]').wait_for()
        held[0].fulfill(json={"ok": True, "items": [post(4, "过期响应")]})
        self.assertEqual(page.locator("[data-action=moment-load-more]").count(), 0)
        self.assertNotIn("过期响应", page.locator("#moment-feed").inner_text())
        page.locator("[data-action=moment-clear-search]").click()
        page.locator('#moment-feed [data-post-id="1"]').wait_for()
        self.assertEqual(page.locator("#community-search input").input_value(), "")
        self.assertTrue(page.locator("#community-search").is_hidden())
        page.locator('.moment-tabs [data-tab="最新"]').click()
        page.locator('#moment-feed [data-post-id="3"]').wait_for()
        self.assertEqual(page.locator("[data-action=moment-load-more]").count(), 0)
        self.assertEqual(page.locator("#moment-feed [data-post-card]").count(), 1)
        self.assertNotIn("search", requests[-1])

    def test_jd_read_scope_is_explicit_only_for_known_unmixed_conversations(self):
        reports = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/read":
                reports.append(request.request.post_data_json)
                request.fulfill(json={"ok": True, "read": True})
                return True

        page, _, _ = self.open_sync_fixture(handle)
        page.evaluate("""async () => {
          const peer = '88002';
          await reportConversationRead(conversationReadSnapshot(peer));
          await reportConversationsRead([peer]);
          S.imMessages.push({type:'other', peer, source:'tim_rest', provider:'tim-rest', id:'old-tim'});
          await reportConversationRead(conversationReadSnapshot(peer));
          await reportConversationsRead([peer]);
          S.imMessages.pop();
          await reportConversationsRead([peer, '88099']);
          S.conversationAuthorityProvider = 'tim-rest';
          await reportConversationRead(conversationReadSnapshot(peer));
        }""")
        self.assertEqual([row.get("read_provider") for row in reports], ["jd-chat", "jd-chat", None, None, None, None])

    def test_read_all_does_not_consume_a_new_conversation_during_receipt(self):
        held = []

        def intercept(request, url):
            if url.path == "/api/im/read":
                held.append(request)
                return True

        page = self.open_page(intercept=intercept)
        page.locator(".conversation-card").first.wait_for()
        page.evaluate("""() => {
          const item = S.conversations[0];
          Object.assign(item, {unread_count: 2, unread:2, activity_sequence:"30"});
          recalculateUnreadTotal();
        }""")
        page.locator(".conversation-manage summary").click()
        with page.expect_request("**/api/im/read"):
            page.locator("#mark-all-read-list").click()
        self.wait_for_held(page, held)
        self.assertEqual(held[0].request.post_data_json["read_sequences"], {"88002": 30})
        page.evaluate("""() => {
          const item = ensureConversationForPeer('88099', {name:'新消息用户'});
          Object.assign(item, {unread_count: 1, unread: 1, activity_sequence:"31", timestamp:Date.now()});
          recalculateUnreadTotal();
        }""")
        held[0].fulfill(json={"ok": True})
        page.wait_for_function("() => S.unreadTotal === 1")
        self.assertEqual(page.title(), "(1) XBLY")
        self.assertFalse(page.evaluate("S.readConversationSequences.has('88099')"))

    def test_chat_above_bottom_holds_receipts_and_other_peers_do_not_replace_log(self):
        receipts = []

        def intercept(request, url):
            if url.path == "/api/im/read":
                receipts.append(request.request.post_data_json)

        page = self.open_page(intercept=intercept)
        page.locator(".conversation-card").first.click()
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        page.wait_for_function("() => !S.imMessageLoadingPeers.size && S.messagePolicyReady")
        page.evaluate("""() => {
          const log = document.getElementById("im-log");
          cancelChatLogAutoScroll(log);
          log.scrollTop = 100;
          log.dispatchEvent(new Event('scroll'));
          window.original = log.querySelector(".chat-message-row");
          addImMessage("另一个会话", "mine", "88099", {id:"other",timestamp:Date.now()});
        }""")
        self.assertTrue(page.evaluate("original.isConnected"))
        self.assertAlmostEqual(page.locator("#im-log").evaluate("e => e.scrollTop"), 100, delta=1)
        page.evaluate("""() => {
          S.jdLiveCursor = 'a:1';
          applyJdLiveMessages([{
            from:'88002',to:'88001',type:'text',id:'live-95',sequence:95,
            timestamp:Date.now(),text:'滚动期间的新消息',source:'jd_chat',provider:'jd-chat'
          }]);
        }""")
        pill = page.locator("[data-chat-jump-latest]")
        pill.wait_for()
        self.assertIn("1 条新消息", pill.inner_text())
        status = page.locator("#im-live-status")
        self.assertIsNone(page.locator("#im-log").get_attribute("aria-live"))
        self.assertEqual(status.get_attribute("role"), "status")
        self.assertEqual(status.text_content(), "收到 1 条新消息")
        # The log itself is not a live region. History refreshes and a replay
        # of the same envelope must not cause another announcement.
        self.assertTrue(status.evaluate("""node => {
          const line = node.firstChild;
          refreshChatLog();
          applyJdLiveMessages([{
            from:'88002',to:'88001',type:'text',id:'live-95',sequence:95,
            timestamp:Date.now(),text:'滚动期间的新消息',source:'jd_chat',provider:'jd-chat'
          }]);
          return line === node.firstChild;
        }"""))
        self.assertEqual(receipts, [])
        self.assertEqual(page.title(), "(1) XBLY")
        with page.expect_response("**/api/im/read"):
            pill.click()
        self.assertEqual([r["read_sequence"] for r in receipts], [95])
        self.assertEqual(page.title(), "XBLY")

    def test_send_dedupes_only_current_draft_and_late_ack_keeps_new_reply_unread(self):
        sends = []
        reads = []

        def intercept(request, url):
            if url.path == "/api/im/rest/send":
                sends.append(request)
                return True
            if url.path == "/api/im/read":
                reads.append(request.request.post_data_json)

        page = self.open_page(intercept=intercept)
        page.locator(".conversation-card").first.click()
        page.wait_for_function("() => S.imMessageLoadedPeers.has('88002') && S.messagePolicyReady")
        page.evaluate("""() => {
          S.conversationAuthorityProvider = 'jd-chat'; S.jdLiveCursor = 'a:1';
          window.archiveFallbacks = [];
          const original = archiveMessageBestEffort;
          archiveMessageBestEffort = (entry, direction) => {
            archiveFallbacks.push(entry.id); original(entry, direction);
          };
        }""")
        entry = page.locator("#im-text")
        entry.fill("第一条消息")
        page.evaluate("""() => {
          const form = document.getElementById("im-text").form;
          form.requestSubmit(); form.requestSubmit();
        }""")
        self.wait_for_held(page, sends)
        self.assertEqual(entry.input_value(), "")
        entry.fill("第二条消息")
        page.evaluate("() => document.getElementById('im-text').form.requestSubmit()")
        self.wait_for_held(page, sends, 2)
        self.assertEqual([item.request.post_data_json["text"] for item in sends], ["第一条消息", "第二条消息"])
        self.assertNotEqual(sends[0].request.post_data_json["client_message_id"],
                            sends[1].request.post_data_json["client_message_id"])
        sends[1].fulfill(headers={"X-XBLY-Archive": "accepted"},
                         json={"ok": True, "message_id": "sent-102", "sequence": 102,
                                "provider": "jd-chat", "timestamp": int(time.time() * 1000)})
        page.wait_for_function("() => S.imMessages.some(m => m.id === 'sent-102')")
        page.locator('[data-action=close-conversation]').first.click()
        page.wait_for_function("() => !S.activePeer")
        page.evaluate("""() => applyJdLiveMessages([{
          from:"88002",to:"88001",type:"text",id:"reply-103",sequence:103,timestamp:Date.now()+1000,
          text:"对方刚回复了",source:"jd_chat",provider:"jd-chat"
        }])""")
        page.wait_for_function("() => S.unreadTotal === 1")
        sends[0].fulfill(json={"ok": True, "message_id": "sent-101", "sequence": 101,
                                "provider": "jd-chat", "timestamp": int(time.time() * 1000) - 100})
        page.wait_for_function("() => S.imMessages.some(m => m.id === 'sent-101')")
        self.assertNotIn("sent-102", page.evaluate("archiveFallbacks"))
        self.assertIn("sent-101", page.evaluate("archiveFallbacks"))
        self.assertIn("对方刚回复了", page.locator(".conversation-card").first.inner_text())
        self.assertEqual(page.title(), "(1) XBLY")
        self.assertEqual(len(sends), 2)
        self.assertEqual(reads, [])

    def test_confirmed_live_echo_wins_over_a_late_pending_http_receipt(self):
        sends = []

        def intercept(request, url):
            if url.path == "/api/im/rest/send":
                sends.append(request)
                return True

        page = self.open_page(intercept=intercept)
        page.locator(".conversation-card").first.click()
        page.wait_for_function("() => S.imMessageLoadedPeers.has('88002') && S.messagePolicyReady")
        page.evaluate("""() => {
          S.conversationAuthorityProvider = 'jd-chat';
          window.pendingAction = sendTextMessage('88002', '回执顺序测试');
        }""")
        self.wait_for_held(page, sends)
        client_id = sends[0].request.post_data_json["client_message_id"]
        page.evaluate("""id => applyJdLiveMessages([{
          id: 'live-101', message_id: 'live-101', client_message_id: id, sequence: '101',
          from: '88001', to: '88002', timestamp: Date.now(), type: 'TEXT', text: '回执顺序测试',
          source: 'jd_chat', provider: 'jd-chat', status: 'READ', is_peer_read: true
        }])""", client_id)
        page.wait_for_function("() => S.imMessages.some(m => m.id === 'live-101' && m.delivery === 'sent')")
        sends[0].fulfill(status=202, json={
            "ok": True, "delivery": "pending", "delivery_uncertain": True, "client_message_id": client_id,
        })
        self.assertEqual(page.evaluate("async () => (await pendingAction).id"), "live-101")
        rows = page.evaluate("""id => S.imMessages.filter(m => m.clientMessageId === id)
            .map(m => [m.id, m.delivery, m.peerRead])""", client_id)
        self.assertEqual(rows, [["live-101", "sent", True]])
        self.assertEqual(len(sends), 1)

    def test_delivery_partial_history_does_not_reverse_successful_sends(self):
        sends, held, reads = [], [], []

        def mine(row, text):
            return {**row, "text": text, "from": "88001", "to": "88002", "status": "SENT"}

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                body = request.request.post_data_json
                sends.append(body["text"])
                row = event(100 + len(sends))
                request.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
                    "ok": True, "provider": "jd-chat", "source": "jd_chat",
                    "message_id": row["id"], "client_message_id": body["client_message_id"],
                    "timestamp": row["timestamp"],  # confirmed but no provider sequence
                })
                return True
            if url.path == "/api/im/messages" and sends:
                reads.append(len(sends))
                if len(reads) == 1:
                    held.append(request)
                else:
                    request.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
                        "ok": True, "provider": "jd-chat", "items": [
                            mine(event(i), text) for i, text in enumerate(sends, 101)
                        ],
                    })
                return True

        p, event, _ = self.open_sync_fixture(handle)
        p.evaluate("sendTextMessage('88002','先发')")
        p.evaluate("() => { void loadConversationMessages('88002',{force:true}); }")
        self.wait_for_held(p, held)
        p.evaluate("sendTextMessage('88002','后发')")
        held[0].fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
            "ok": True, "provider": "jd-chat", "items": [mine(event(101), sends[0])],
        })
        p.wait_for_function("!S.imMessageLoadingPeers.size")
        rows = p.locator("#im-log .chat-message-row.mine")
        self.assertEqual(rows.locator(".chat-message-text").all_text_contents(), sends)
        self.assertEqual(p.evaluate("""() => [latestLoadedPeerMessageSequence('88002'),
            activeConversation().last_message, S.imHistoryGapPeers.size]"""), [101, "后发", 0])
        # The short check runs on the existing visible tick, not once per write.
        now = p.evaluate("Date.now()")
        for elapsed in (5000, 21000):
            p.clock.set_fixed_time((now + elapsed) / 1000)
            p.evaluate("syncMessagesInBackground()")
        self.assertEqual(reads, [1, 2])
        self.assertEqual(sends, ["先发", "后发"])
        self.assertEqual(rows.evaluate_all("rs=>rs.map(r=>r.dataset.messageSequence)"), ["101", "102"])

    def test_delivery_receipt_and_live_echo_preserve_unsequenced_siblings(self):
        sends = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                sends.append(request)
                return True

        p, event, _ = self.open_sync_fixture(handle)
        p.evaluate("""() => { window.writes = ['甲','乙','丙'].map(text=>sendTextMessage('88002',text)); }""")
        self.wait_for_held(p, sends, 3)
        order = ["甲", "乙", "丙"]
        rows = p.locator("#im-log .chat-message-row.mine .chat-message-text")
        for i in (0, 2, 1):
            sends[i].fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
                "ok": True, "provider": "jd-chat", "source": "jd_chat",
                "timestamp": event(103 - i)["timestamp"], "message_id": event(101 + i)["id"],
                "sequence": 101 if i == 0 else None,
            })
            p.evaluate("async i=>{await writes[i]}", i)
            self.assertEqual(rows.all_text_contents(), order)
        p.evaluate("row=>applyJdLiveMessages([row])", {
            **event(102), "from": "88001", "to": "88002", "text": "乙", "status": "SENT",
        })
        self.assertEqual(rows.all_text_contents(), order)
        self.assertEqual(p.evaluate("activeConversation().last_message"), "丙")

    def test_sync_cold_chat_keeps_local_send_after_previous_history_without_a_sequence_hint(self):
        history = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                history.append(request)
                return True
            if url.path == "/api/im/conversations":
                item = {**summary(100), "preview_sequence": "", "activity_sequence": ""}
                request.fulfill(json={"ok": True, "provider": "jd-chat", "items": [item]})
                return True
            if url.path == "/api/im/rest/send":
                request.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
                    "ok": True, "provider": "jd-chat", "message_id": event(101)["id"],
                })
                return True

        p, event, _ = self.open_sync_fixture(handle, enter=False)
        p.locator(".conversation-card").first.tap()
        self.wait_for_held(p, history)
        p.evaluate("sendTextMessage('88002','刚刚发送')")
        p.locator("#im-log").get_by_text("刚刚发送", exact=True).wait_for()
        history[0].fulfill(json={"ok": True, "provider": "jd-chat", "items": [event(i) for i in range(80, 101)]})
        p.wait_for_function("!S.imMessageLoadingPeers.size")
        self.assertEqual(p.locator("#im-log .chat-message-text").last.text_content(), "刚刚发送")
        self.assertEqual(p.evaluate("latestLoadedPeerMessageSequence('88002')"), 100)

    def test_sync_cold_replay_and_partial_archives_do_not_paint_a_peer_only_transcript(self):
        for variant in ("empty", "behind", "complete"):
            with self.subTest(variant=variant):
                history, archive, reads = [], [], []

                def handle(request, url, event, summary):
                    if url.path == "/api/im/messages":
                        history.append(request)
                        return True
                    if url.path == "/api/archive/messages":
                        archive.append(request)
                        return True
                    if url.path == "/api/im/read":
                        reads.append(request.request.post_data_json)

                p, event, _ = self.open_sync_fixture(handle, enter=False)
                p.evaluate("row=>applyJdLiveMessages([row])", event(91))
                p.locator(".conversation-card").first.tap()
                self.wait_for_held(p, history)
                self.wait_for_held(p, archive)
                log = p.locator("#im-log")
                p.evaluate("row=>applyJdLiveMessages([row])", event(99))
                self.assertEqual(log.locator(".chat-message-row").count(), 0)
                rows = [event(91), {**event(96), "from": "88001", "to": "88002", "text": "我的回复"},
                        event(99), event(100)]
                cached = {"empty": [], "behind": [rows[0], rows[2]], "complete": rows}[variant]
                archive[0].fulfill(json={"ok": True, "items": cached})
                p.wait_for_function("S.imArchiveLoadedPeers.has('88002')")
                p.evaluate("refreshChatLog()")
                if variant == "complete":
                    self.assertEqual(log.locator(".chat-message-row").count(), 4)
                else:
                    self.assertEqual(log.locator(".chat-message-row").count(), 0)
                    self.assertTrue(log.locator(".chat-line.system.is-loading").is_visible())
                self.assertFalse(reads)
                history[0].fulfill(json={"ok": True, "provider": "jd-chat", "items": rows})
                p.wait_for_function("!S.imMessageLoadingPeers.size")
                self.assertEqual(log.locator(".chat-message-text").all_text_contents(), [r["text"] for r in rows])
                p.context.close()

    def test_sync_archive_without_outgoing_positions_interleaves_by_time_until_verified(self):
        history = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/messages":
                history.append(request)
                return True
            if url.path == "/api/archive/messages":
                request.fulfill(json={"ok": True, "items": [
                    {**r, "provider": "tim", "sequence": "" if r["from"] == "88001" else r["sequence"]}
                    for r in rows
                ]})
                return True

        p, event, _ = self.open_sync_fixture(handle, enter=False)
        rows = [event(i) if i % 2 else {**event(i), "from": "88001", "to": "88002"} for i in range(81, 101)]
        p.locator(".conversation-card").first.tap()
        self.wait_for_held(p, history)
        p.wait_for_function("S.imArchiveLoadedPeers.has('88002')")
        log = p.locator("#im-log .chat-message-row")
        ids = [r["id"] for r in rows]
        self.assertEqual(log.evaluate_all("rs=>rs.map(r=>r.dataset.messageId)"), ids)
        self.assertEqual(p.evaluate("latestLoadedPeerMessageSequence('88002')"), 0)
        history[0].fulfill(json={"ok": True, "provider": "jd-chat", "items": rows})
        p.wait_for_function("!S.imMessageLoadingPeers.size")
        self.assertEqual(log.evaluate_all("rs=>rs.map(r=>r.dataset.messageId)"), ids)

    def test_chat_search_disconnected_context_can_continue_on_each_side_without_skipping(self):
        cursors = []

        def handle(request, url, event, summary):
            # A second extension crosses the 400-row rendering budget.
            if url.path == "/api/im/messages":
                request.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
                    "ok": True, "provider": "jd-chat", "items": [event(i) for i in range(120, 421)],
                })
                return True
            if url.path == "/api/im/conversations":
                request.fulfill(json={"ok": True, "provider": "jd-chat", "items": [summary(420)]})
                return True
            if url.path == "/api/archive/search":
                request.fulfill(json={"ok": True, "items": [{**rows[40], "context_cursor": "hit"}]})
                return True
            if url.path != "/api/archive/messages" or "around=" not in url.query:
                return
            cursor, = parse_qs(url.query)["around_cursor"]
            cursors.append(cursor)
            start, end = {"hit": (11, 70), "older": (1, 60), "newer": (41, 100), "last": (71, 130)}[cursor]
            edges = {}
            if start > 1:
                edges["before"] = {"id": rows[start]["id"], "neighbor_id": rows[start-1]["id"], "cursor": "older"}
            if end < 130:
                edges["after"] = {"id": rows[end]["id"], "neighbor_id": rows[end+1]["id"],
                                  "cursor": "newer" if end == 70 else "last"}
            request.fulfill(json={"ok": True, "context": True, "context_edges": edges,
                                  "items": [rows[i] for i in range(start, end + 1)]})
            return True

        p, event, _ = self.open_sync_fixture(handle)
        rows = {i: event(i) for i in range(1, 131)}
        rows[40]["text"] = "周日买书"
        p.locator(".chat-head [data-action=open-conversation-message-search]").tap()
        p.locator("#message-search-input").fill("买书")
        p.locator("#message-search-input").press("Enter")
        p.locator(".message-search-result").first.tap()
        log = p.locator("#im-log")
        log.get_by_text(rows[70]["text"], exact=True).wait_for()
        button = log.get_by_role("button", name="加载后续消息", exact=True)
        self.assertEqual(button.count(), 1)
        button.tap()
        log.get_by_text(rows[71]["text"], exact=True).wait_for()
        button.tap()
        log.get_by_text(rows[101]["text"], exact=True).wait_for()
        self.assertEqual(button.count(), 0)
        self.assertEqual(log.get_by_role("button", name="加载更早消息", exact=True).count(), 1)
        log.get_by_role("button", name="加载更早消息", exact=True).tap()
        log.get_by_text(rows[1]["text"], exact=True).wait_for()
        self.assertEqual(cursors, ["hit", "newer", "last", "older"])
        self.assertEqual(log.locator(".is-search-target").get_attribute("data-message-id"), rows[40]["id"])
        self.assertEqual(log.locator(".chat-message-row").evaluate_all(
            "rs=>rs.map(r=>Number(r.dataset.messageSequence))"), list(range(1, 421)))
        p.get_by_role("button", name="返回结果", exact=True).tap()
        p.locator("#message-search-input").wait_for()
        self.assertEqual(p.evaluate("chatMessageRenderLimit('88002')"), 400)

    def test_delivery_missing_position_probe_is_bounded_and_respects_cooldowns(self):
        calls, sends = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                sends.append(request.request.post_data_json["text"])
                request.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
                    "ok": True, "provider": "jd-chat", "message_id": event(100 + len(sends))["id"],
                })
                return True
            if url.path == "/api/im/messages":
                calls.append(url.query)  # intentionally stale provider replica

        p, _, _ = self.open_sync_fixture(handle)
        now = p.evaluate("Date.now()")
        p.clock.set_fixed_time(now / 1000)
        p.evaluate("""async () => {
          await Promise.all(['先发', '后发', '最后'].map(text => sendTextMessage('88002', text)));
          S.imHistoryProviderRetryAt = Date.now() + 7000;
          S.imHistoryRetryAt.set('88002', Date.now() + 4000);
        }""")
        for seconds, total in ((3, 1), (5, 1), (8, 2), (11, 2), (21, 3), (40, 3), (60, 3)):
            p.clock.set_fixed_time((now + 1000 * seconds) / 1000)
            p.evaluate("syncMessagesInBackground()")
            self.assertEqual(len(calls), total, seconds)
        self.assertEqual(sends, ["先发", "后发", "最后"])
        self.assertEqual(p.locator("#im-log .chat-message-row.mine .chat-message-text").all_text_contents(), sends)

    def test_chat_search_distinguishes_equal_times_and_keeps_hit_on_echo_and_pane_refresh(self):
        contexts, images = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/test-search-image.png":
                images.append(request)
                return True
            if url.path == "/api/archive/search":
                request.fulfill(json={"ok": True, "items": [rows[30], rows[29]]})
                return True
            if url.path == "/api/archive/messages" and "around=" in url.query:
                contexts.append(parse_qs(url.query))
                request.fulfill(json={"ok": True, "items": rows, "context": True})
                return True

        p, event, _ = self.open_sync_fixture(handle)
        rows = [event(i) for i in range(11, 71)]
        rows[27].update(type="image", text="", media={"url": "https://xbly.test/api/test-search-image.png"})
        for i in (29, 30):
            rows[i].update(text="周末去看展", timestamp=rows[29]["timestamp"], context_cursor=f"anchor-{i}")
        p.locator(".chat-head [data-action=open-conversation-message-search]").tap()
        field = p.locator("#message-search-input")
        field.fill("看展")
        field.press("Enter")
        p.locator(".message-search-result").nth(1).tap()
        log = p.locator("#im-log")
        log.get_by_text(rows[28]["text"], exact=True).wait_for()

        def assert_selected():
            hit = log.locator(".is-search-target")
            self.assertEqual(hit.count(), 1)
            self.assertEqual(hit.get_attribute("data-message-id"), rows[29]["id"])
            self.assertTrue(log.evaluate("""el=>{
              const view=el.getBoundingClientRect(), bubble=el.querySelector('.is-search-target .chat-line');
              const rect=bubble.getBoundingClientRect();
              return Math.abs(rect.top+rect.bottom-view.top-view.bottom)<6;
            }"""))

        assert_selected()
        self.wait_for_held(p, images)
        for image in images:
            image.fulfill(content_type="image/png", body=PIXEL_PNG)
        p.wait_for_function("document.querySelector('#im-log .chat-image-button img')?.naturalWidth")
        frames = "() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))"
        p.evaluate(frames)
        assert_selected()
        p.set_viewport_size({"width": 412, "height": 784})
        p.evaluate(frames)
        assert_selected()
        self.assertEqual(contexts[0].get("around_cursor"), ["anchor-29"])
        self.assertNotIn("看展", str(contexts[0]))
        p.evaluate("row=>applyJdLiveMessages([row])", {**rows[29], "timestamp": rows[29]["timestamp"] + 1})
        assert_selected()
        p.evaluate("refreshMessageConversationRegion({refreshPane:true})")
        assert_selected()
        p.evaluate("row=>applyJdLiveMessages([row])", event(101))
        assert_selected()
        self.assertEqual(log.locator(".chat-message-row").count(), 82)
        # Search-only fragments must not become a fake continuous page when
        # the reader exits. The live echo and the new delivery are durable.
        p.get_by_role("button", name="返回结果", exact=True).tap()
        field.wait_for()
        p.keyboard.press("Escape")
        field.wait_for(state="hidden")
        self.assertEqual(log.locator(".chat-message-row").evaluate_all(
            "rs=>rs.map(r=>Number(r.dataset.messageSequence))"), [40, *range(80, 102)])

    def test_chat_search_switches_windows_and_retries_only_the_missing_context(self):
        calls = []

        def handle(request, url, event, summary):
            if url.path == "/api/archive/search":
                request.fulfill(json={"ok": True, "items": [rows[60], rows[20]]})
                return True
            if url.path != "/api/archive/messages" or "around=" not in url.query:
                return
            pos = int(parse_qs(url.query)["around_cursor"][0])
            calls.append(pos)
            if len(calls) == 2:
                request.fulfill(status=503, json={"ok": False})
            else:
                request.fulfill(json={"ok": True, "context": True,
                                      "items": rows[pos-10:pos+11], "context_edges": {}})
            return True

        p, event, _ = self.open_sync_fixture(handle)
        rows = [event(i) for i in range(80)]
        for i in (20, 60):
            rows[i].update(text=f"预约看展 {i}", context_cursor=str(i))
        p.locator(".chat-head [data-action=open-conversation-message-search]").tap()
        p.locator("#message-search-input").fill("看展")
        p.locator("#message-search-input").press("Enter")
        p.locator(".message-search-result").first.tap()
        log = p.locator("#im-log")
        context = log.get_by_text(rows[59]["text"], exact=True)
        context.wait_for()
        p.get_by_role("button", name="更早的结果").tap()
        self.wait_for_held(p, calls, 2)
        self.assertEqual(context.count(), 0)
        retry = log.get_by_role("button", name="重新加载前后消息")
        retry.tap()
        log.get_by_text(rows[19]["text"], exact=True).wait_for()
        self.assertEqual(retry.count(), 0)
        self.assertEqual(log.locator(".is-search-target").get_attribute("data-message-id"), rows[20]["id"])
        self.assertEqual(p.evaluate("oldestPeerMessageSequence('88002')"), 80)
        self.assertEqual(p.evaluate("oldestPeerMessageTimestamp('88002')"), event(80)["timestamp"])
        p.get_by_role("button", name="更新的结果").tap()
        context.wait_for()
        self.assertEqual(log.get_by_text(rows[19]["text"], exact=True).count(), 0)
        self.assertEqual(calls, [60, 20, 20, 60])

    def test_delivery_identical_rapid_sends_keep_distinct_rows_and_late_first_ack_never_wins(self):
        sends = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                sends.append(request)
                return True

        p, event, _ = self.open_sync_fixture(handle)
        p.evaluate("""() => {
          window.rapid = [sendTextMessage('88002', '收到'), sendTextMessage('88002', '收到')];
        }""")
        self.wait_for_held(p, sends, 2)
        ids = [req.request.post_data_json["client_message_id"] for req in sends]
        self.assertNotEqual(ids[0], ids[1])
        timestamp = int(time.time() * 1000)
        for i in (1, 0):
            sends[i].fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
                "ok": True, "provider": "jd-chat", "source": "jd_chat", "client_message_id": ids[i],
                "sequence": 101 + i, "timestamp": timestamp + i, "message_id": event(101 + i)["id"],
            })
            p.evaluate("async i => { await rapid[i]; }", i)
        self.assertEqual(p.evaluate("""() => peerChatMessageEntries('88002')
            .filter(m => m.type === 'mine').map(m => [m.clientMessageId, m.sequence, m.delivery])"""),
                         [[ids[0], "101", "sent"], [ids[1], "102", "sent"]])
        self.assertEqual(p.locator("#im-log").get_by_text("收到", exact=True).count(), 2)
        self.assertEqual(p.evaluate("activeConversation().preview_message_id"), event(102)["id"])
        self.assertEqual(p.evaluate("activeConversation().activity_sequence"), "100")

    def test_delivery_echo_without_client_id_resolves_queued_ack_and_remains_read(self):
        sends = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                sends.append(request)
                return True

        p, event, _ = self.open_sync_fixture(handle)
        p.evaluate("""() => {
          window.reconciles = [];
          schedulePendingMessageReconciliation = (_, id) => reconciles.push(id);
          window.sent = sendTextMessage('88002', '先到的回显');
        }""")
        self.wait_for_held(p, sends)
        echo = {**event(101), "from": "88001", "to": "88002", "text": "先到的回显", "status": "READ",
                "is_peer_read": True, "canonical_message_id": event(101)["id"], "msg_key": event(101)["id"]}
        p.evaluate("row => applyJdLiveMessages([row])", echo)
        sends[0].fulfill(status=202, json={
            "ok": True, "delivery": "pending", "message_id": echo["id"], "provider": "jd-chat",
        })
        self.assertEqual(p.evaluate("""async () => {
            const result = await sent;
            return [result.delivery, result.peerRead, reconciles.length, S.imMessages.filter(m => m.type==='mine').length];
        }"""), ["sent", True, 0, 1])
        self.assertEqual(p.locator("#im-log").get_by_text("先到的回显", exact=True).count(), 1)
        self.assertEqual(p.locator("#im-log .chat-message-state.is-pending").count(), 0)

    def test_delivery_confirmed_message_survives_local_post_send_failure(self):
        writes = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                writes.append(request.request.post_data_json)
                request.fulfill(json={"ok": True, "provider": "jd-chat", "message_id": event(101)["id"]})
                return True

        p, _, _ = self.open_sync_fixture(handle)
        self.assertEqual(p.evaluate("""async () => {
          archiveMessageBestEffort = () => { throw new Error('offline cache unavailable'); };
          const row = await sendTextMessage('88002', '已确认的消息').catch(() => null);
          return [row?.delivery, S.imMessages.find(m => m.type === 'mine').delivery];
        }"""), ["sent", "sent"])
        self.assertEqual(p.locator("#im-log [data-action=retry-chat-message]").count(), 0)
        self.assertEqual(len(writes), 1)

    def test_delivery_pending_rechecks_a_fresh_archive_when_provider_read_fails_without_resending(self):
        writes, archives, histories = [], [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                writes.append(request.request.post_data_json)
                request.fulfill(status=202, json={"ok": True, "provider": "jd-chat", "delivery": "pending",
                                                "message_id": event(101)["id"]})
                return True
            if url.path == "/api/archive/messages":
                archives.append(url.query)
                items = [] if not writes else [{**event(101), "from": "88001", "to": "88002",
                                                "text": "待回执", "canonical_message_id": event(101)["id"]}]
                request.fulfill(json={"ok": True, "items": items})
                return True
            if url.path == "/api/im/messages" and writes:
                histories.append(url.query)
                request.fulfill(status=502, json={"ok": False})
                return True

        p, _, _ = self.open_sync_fixture(handle)
        p.wait_for_function("() => S.imArchiveLoadedPeers.has('88002')")
        p.evaluate("() => sendTextMessage('88002', '待回执')")
        self.assertEqual(p.locator("#im-log .chat-message-state.is-pending").count(), 1)
        self.assertIn("等待确认", p.locator(".conversation-preview").first.text_content())
        p.wait_for_function("() => S.imMessages.some(m => m.text === '待回执' && m.delivery === 'sent')")
        self.assertEqual((len(writes), len(archives), len(histories)), (1, 2, 1))
        self.assertEqual(p.locator(".conversation-preview").first.text_content(), "待回执")
        self.assertEqual(p.locator("#im-log").get_by_text("待回执", exact=True).count(), 1)

    def test_lost_post_and_unavailable_history_match_only_the_exact_archive_echo(self):
        writes, hints = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                writes.append(request.request.post_data_json["client_message_id"])
                request.abort("failed")
                return True
            if writes and url.path == "/api/im/messages":
                request.fulfill(status=502, json={"ok": False, "jd_history_retry_after": 30})
                return True
            if url.path == "/api/archive/messages":
                hint = request.request.headers.get("x-xbly-pending-sends")
                hints.append(hint)
                rows = [] if not writes else [{
                    **event(101), "from": "88001", "to": "88002", "text": "只投递一次",
                    "source": "archive", "provider": "tim", "message_provider": "jd-chat",
                    "msg_key": event(101)["id"], "is_peer_read": True, "status": "read",
                    "client_message_id": hint if hint == writes[0] else "",
                }]
                request.fulfill(json={"ok": True, "items": rows})
                return True

        p, _, _ = self.open_sync_fixture(handle)
        p.wait_for_function("S.imArchiveLoadedPeers.has('88002')")
        p.evaluate("sendTextMessage('88002', '只投递一次')")
        p.wait_for_function("S.imMessages.some(m => m.type === 'mine' && m.delivery === 'sent')")
        self.assertEqual(len(writes), 1)
        self.assertEqual(hints, [None, writes[0]])
        self.assertEqual(p.evaluate("S.imMessages.filter(m => m.type === 'mine').map(m => [m.delivery, m.peerRead])"),
                         [["sent", True]])
        self.assertEqual(p.locator("#im-log").get_by_text("只投递一次", exact=True).count(), 1)
        self.assertEqual(p.locator("#im-log [data-action=retry-chat-message]").count(), 0)

    def test_delivery_pending_uses_archive_during_history_pause_without_restarting_its_clock(self):
        writes, archives, histories = [], [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                writes.append(request.request.post_data_json)
                request.fulfill(status=202, json={"ok": True, "provider": "jd-chat", "delivery": "pending",
                                                "message_id": event(101)["id"]})
                return True
            if url.path == "/api/archive/messages":
                archives.append(url.query)
                items = [] if not writes else [{**event(101), "from": "88001", "to": "88002",
                    "text": "暂停期间发送", "canonical_message_id": event(101)["id"]}]
                request.fulfill(json={"ok": True, "items": items})
                return True
            if url.path == "/api/im/messages":
                histories.append(url.query)
                if len(histories) > 1:
                    request.fulfill(status=502, json={"ok": False, "retry_after": 30, "jd_history_retry_after": 30})
                    return True

        p, _, _ = self.open_sync_fixture(handle)
        p.wait_for_function("S.imArchiveLoadedPeers.has('88002')")
        p.evaluate("loadConversationMessages('88002', {force:true})")
        retry_at = p.evaluate("S.imHistoryRetryAt.get('88002')")
        p.evaluate("sendTextMessage('88002', '暂停期间发送')")
        p.wait_for_function("S.imMessages.some(m => m.text === '暂停期间发送' && m.delivery === 'sent')")
        self.assertEqual((len(writes), len(archives), len(histories)), (1, 2, 2))
        self.assertTrue(p.evaluate("S.imHistoryGapPeers.has('88002')"))
        self.assertEqual(p.evaluate("S.imHistoryRetryAt.get('88002')"), retry_at)
        self.assertEqual(p.locator("#im-log").get_by_text("暂停期间发送", exact=True).count(), 1)

    def test_delivery_rejected_text_can_be_edited_after_refresh_without_resending(self):
        writes = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                writes.append(request.request.post_data_json)
                if len(writes) == 1:
                    request.fulfill(status=409, json={
                        "ok": False, "code": "JD_MESSAGE_REJECTED", "delivery_rejected": True,
                        "error": "内容未通过审核，请修改后再发", "rejection_reason": "content",
                        "client_message_id": writes[0]["client_message_id"],
                    })
                else:
                    request.fulfill(json={"ok": True, "provider": "jd-chat", "message_id": "fixed", "sequence": 101})
                return True

        p, _, _ = self.open_sync_fixture(handle)
        p.evaluate("() => sendTextMessage('88002', '未发出的草稿').catch(() => false)")
        self.assertEqual(p.locator("#im-log .chat-retry-reason").inner_text(), "这条消息未发出，请稍后重试")
        self.assertEqual(p.locator('[data-action="retry-chat-message"]').count(), 1)
        self.assertEqual(p.locator('[data-action="edit-rejected-text"]').count(), 1)
        self.assertFalse(p.evaluate("JSON.stringify(localStorage).includes('未发出的草稿')"))
        self.reload_with_presence(p)
        p.wait_for_function("() => S.messagePolicyReady && S.conversations.length && !S.conversationRefreshPromise")
        if not p.evaluate("S.activePeer"):
            p.locator(".conversation-card").first.tap()
        edit = p.locator('[data-action="edit-rejected-text"]')
        edit.wait_for()
        self.assertEqual(p.locator('[data-action="retry-chat-message"]').count(), 1)
        self.assertEqual(len(writes), 1)
        p.locator("#im-text").fill("刚输入的下一条")
        p.once("dialog", lambda dialog: dialog.dismiss())
        edit.tap()
        self.assertEqual(p.locator("#im-text").input_value(), "刚输入的下一条")
        p.locator("#im-text").fill("")
        edit.tap()
        self.assertEqual(p.locator("#im-text").input_value(), "未发出的草稿")
        self.assertEqual(edit.count(), 0)
        self.assertEqual(len(writes), 1)
        self.assertFalse(p.evaluate("JSON.stringify(sessionStorage).includes('未发出的草稿')"))
        p.evaluate("() => sendTextMessage('88002', '改后再发')")
        self.assertEqual(len(writes), 2)
        self.assertNotEqual(writes[1]["client_message_id"], writes[0]["client_message_id"])

    def test_delivery_temporary_rejection_keeps_retry_and_clears_draft_before_next_write(self):
        writes = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                writes.append(request)
                if len(writes) == 1:
                    request.fulfill(status=409, json={
                        "ok": False, "code": "JD_MESSAGE_REJECTED", "delivery_rejected": True,
                        "error": "这条消息未发出，请稍后重试",
                    })
                return True

        p, _, _ = self.open_sync_fixture(handle)
        p.evaluate("() => sendTextMessage('88002', '短暂故障').catch(() => false)")
        self.assertTrue(p.evaluate("JSON.stringify(sessionStorage).includes('短暂故障')"))
        p.locator('[data-action="retry-chat-message"]').tap()
        self.wait_for_held(p, writes, 2)
        self.assertFalse(p.evaluate("JSON.stringify(sessionStorage).includes('短暂故障')"))
        self.assertEqual(writes[0].request.post_data_json, writes[1].request.post_data_json)
        writes[1].fulfill(json={"ok": True, "message_id": "recovered", "provider": "jd-chat", "sequence": 101})
        p.wait_for_function("() => S.imMessages.some(m => m.text === '短暂故障' && m.delivery === 'sent')")
        self.assertEqual(len(writes), 2)
        self.assertEqual(p.locator('[data-action="edit-rejected-text"]').count(), 0)

    def test_delivery_failed_send_is_marked_on_card_and_double_retry_only_issues_one_write(self):
        sends = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                sends.append(request)
                if len(sends) == 1:
                    request.fulfill(status=409, json={"ok": False, "delivery_rejected": True, "error": "明确拒绝"})
                return True

        p, event, _ = self.open_sync_fixture(handle)
        p.evaluate("() => sendTextMessage('88002', '重试一次').catch(() => false)")
        self.assertIn("发送失败", p.locator(".conversation-preview").first.text_content())
        client = sends[0].request.post_data_json["client_message_id"]
        p.evaluate("""id => {
          window.retries = Promise.allSettled([retryFailedChatMessage(id), retryFailedChatMessage(id)]);
        }""", client)
        self.wait_for_held(p, sends, 2)
        self.assertEqual(sends[1].request.post_data_json["client_message_id"], client)
        sends[1].fulfill(json={"ok": True, "message_id": event(101)["id"], "provider": "jd-chat", "sequence": 101})
        p.wait_for_function("() => S.imMessages.some(m => m.text === '重试一次' && m.delivery === 'sent')")
        self.assertEqual(len(sends), 2)
        self.assertEqual(p.locator(".conversation-preview").first.text_content(), "重试一次")
        self.assertEqual(p.locator("#im-log .chat-message-row.mine").count(), 1)

    def test_delivery_unknown_can_only_check_history_and_never_promotes_a_similar_message(self):
        writes, ready, checks = [], [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                writes.append(request.request.post_data_json)
                request.abort("failed")
                return True
            if url.path == "/api/im/messages" and writes:
                checks.append(request.request.headers.get("x-xbly-pending-sends"))
                echo = {**event(101), "text": "相似的内容", "from": "88001", "to": "88002",
                        "timestamp": int(time.time() * 1000)}
                if ready:
                    echo["client_message_id"] = writes[0]["client_message_id"]
                request.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={"ok": True, "items": [echo]})
                return True

        p, _, _ = self.open_sync_fixture(handle)
        p.evaluate("""async () => {
          const timer = window.setTimeout;
          let last;
          window.setTimeout = (callback, delay, ...args) => {
            if (delay === 45000) { last = callback; return 0; }
            return timer(callback, delay, ...args);
          };
          try { await sendTextMessage('88002', '相似的内容'); } finally { window.setTimeout = timer; }
          await last();
        }""")
        self.assertEqual(p.locator("#im-log [data-action=retry-chat-message]").count(), 0)
        self.assertIn("未确认", p.locator("#im-log").inner_text())
        ready.append(True)
        p.locator("#im-log [data-action=check-chat-delivery]").tap()
        p.wait_for_function("() => !S.imMessageLoadingPeers.size && !S.imMessages.some(m => m.delivery === 'unconfirmed')")
        self.assertEqual(p.locator("#im-log").get_by_text("相似的内容", exact=True).count(), 1)
        self.assertEqual(len(writes), 1)
        self.assertEqual(checks[-1], writes[0]["client_message_id"])

    def test_delivery_gateway_timeout_waits_for_echo_instead_of_offering_a_second_write(self):
        writes, hints = [], []

        def handle(r, url, event, summary):
            if url.path == "/api/im/rest/send":
                writes.append(r.request.post_data_json)
                r.fulfill(status=504, json={"ok": False, "error": "Gateway Timeout"})
                return True
            if writes and url.path == "/api/im/messages":
                hints.append(r.request.headers.get("x-xbly-pending-sends"))
                echo = {**event(101), "text": writes[0]["text"], "from": "88001", "to": "88002",
                        "client_message_id": writes[0]["client_message_id"]}
                r.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={"ok": True, "items": [echo]})
                return True

        page, _, _ = self.open_sync_fixture(handle)
        page.evaluate("sendTextMessage('88002', '网关超时').catch(() => null)")
        self.assertEqual(page.locator("#im-log [data-action=retry-chat-message]").count(), 0)
        page.wait_for_function("S.imMessages.some(m=>m.text==='网关超时' && m.delivery==='sent')")
        self.assertEqual(len(writes), 1)
        self.assertEqual(hints, [writes[0]["client_message_id"]])
        self.assertEqual(page.locator("#im-log").get_by_text("网关超时", exact=True).count(), 1)

    def test_delivery_a_failed_earlier_message_keeps_its_retry_without_rolling_back_the_latest_reply(self):
        writes = []

        def handle(request, url, event, summary):
            if url.path == "/api/im/rest/send":
                writes.append(request)
                return True

        p, event, _ = self.open_sync_fixture(handle)
        p.evaluate("""() => {
          window.done = Promise.allSettled([sendTextMessage('88002', '第一条'), sendTextMessage('88002', '第二条')]);
        }""")
        self.wait_for_held(p, writes, 2)
        writes[1].fulfill(headers={"X-XBLY-Archive": "accepted"},
                          json={"ok": True, "message_id": event(102)["id"], "sequence": "102", "provider": "jd-chat"})
        p.wait_for_function("() => S.imMessages.some(m => m.text === '第二条' && m.delivery === 'sent')")
        writes[0].fulfill(status=409, json={"ok": False, "delivery_rejected": True})
        p.evaluate("async () => { await done; }")
        self.assertEqual(p.locator(".conversation-preview").first.text_content(), "第二条")
        self.assertEqual(p.locator("#im-log .chat-message-row.mine").count(), 2)
        self.assertEqual(p.locator("#im-log .chat-message-row.mine").first.locator("[data-action=retry-chat-message]").count(), 1)
        self.assertEqual(p.evaluate("latestLoadedPeerMessageSequence('88002')"), 102)
        self.assertEqual(len(writes), 2)

    def test_delivery_flash_never_claims_success_while_sending_failed_or_uncertain(self):
        posts = []

        def handle(r, url, event, summary):
            if url.path == "/api/im/flash/send":
                posts.append(r)
                return True

        page, _, _ = self.open_sync_fixture(handle)
        page.locator("#im-file-flash").set_input_files({
            "name": "a.png", "mimeType": "image/png", "buffer": PIXEL_PNG,
        })
        page.locator("[data-flash-send]").tap()
        self.wait_for_held(page, posts)
        card = page.locator("#im-log .chat-flash")
        self.assertNotIn("已发送", card.inner_text())
        posts[0].fulfill(status=413, json={"ok": False, "error": "图片过大"})
        page.locator("#im-log [data-action=retry-chat-message]").wait_for()
        self.assertNotIn("已发送", card.inner_text())
        page.evaluate("""() => {
          const id = S.imMessages.find(m=>m.kind==='flash').id;
          window.doubleRetry = Promise.allSettled([retryFailedChatMessage(id),retryFailedChatMessage(id)]);
        }""")
        self.wait_for_held(page, posts, 2)
        posts[1].fulfill(status=504, json={"ok": False, "error": "gateway timeout"})
        page.wait_for_function("S.imMessages.some(m=>m.kind==='flash' && m.delivery==='unconfirmed')")
        self.assertEqual(len(posts), 2)
        self.assertNotIn("已发送", card.inner_text())
        self.assertEqual(page.locator("#im-log [data-action=retry-chat-message]").count(), 0)
        self.assertFalse(page.evaluate("S.imMessages.some(m=>m.kind==='flash' && m.retryFile)"))

    def test_delivery_flash_confirmed_receipt_survives_optional_archive_failure(self):
        posts = []

        def handle(r, url, event, summary):
            if url.path == "/api/im/flash/send":
                posts.append(r)
                r.fulfill(json={"ok": True, "target_id": "88002", "uniqueid": "confirmed-1"})
                return True

        page, _, _ = self.open_sync_fixture(handle)
        page.evaluate("""() => {
          const archive = archiveMessageBestEffort;
          archiveMessageBestEffort = (row, direction) => {
            if(row.kind === "flash") throw new Error("optional archive unavailable");
            return archive(row, direction);
          };
        }""")
        page.locator("#im-file-flash").set_input_files({
            "name": "b.png", "mimeType": "image/png", "buffer": PIXEL_PNG,
        })
        page.locator("[data-flash-send]").tap()
        page.wait_for_function("S.imMessages.some(m=>m.kind==='flash' && m.delivery!=='sending')")
        self.assertEqual(page.evaluate("S.imMessages.find(m=>m.kind==='flash').delivery"), "sent")
        self.assertEqual(len(posts), 1)
        self.assertEqual(page.locator("#im-log [data-action=retry-chat-message]").count(), 0)

    def test_delivery_rest_picker_matches_server_limits_and_common_photo_mime_aliases(self):
        page, _, _ = self.open_sync_fixture()
        result = page.evaluate("""() => {
          const check = (kind, name, type, size) => {
            const f = normalizeChatPickerFile(kind, new File(['x'], name, {type}));
            Object.defineProperty(f, 'size', {value:size});
            try { validateChatFile(kind, f); return f.type; }
            catch(error) { return error.message; }
          };
          const mb = 1024 * 1024;
          return [
            check('image','a.jpg','image/jpg',20*mb),
            check('image','b.jpeg','image/pjpeg',1),
            check('image','c.png','image/x-png',1),
            check('image','d.png','image/svg+xml',1),
            check('image','e.png','image/png',20*mb+1),
            check('file','a.bin','application/octet-stream',30*mb),
            check('file','a.bin','application/octet-stream',30*mb+1),
            check('video','a.mp4','video/mp4',30*mb),
            check('video','a.mp4','video/mp4',30*mb+1),
          ];
        }""")
        self.assertEqual(result[:3], ["image/jpeg", "image/jpeg", "image/png"])
        self.assertIn("不受支持", result[3])
        self.assertIn("20 MB", result[4])
        self.assertEqual(result[5], "application/octet-stream")
        self.assertIn("30 MB", result[6])
        self.assertEqual(result[7], "video/mp4")
        self.assertIn("30 MB", result[8])

    def test_delivery_image_size_rejection_in_html_is_not_a_lost_receipt(self):
        uploads = []

        def handle(r, url, event, summary):
            if url.path == "/api/im/image/send":
                uploads.append(r)
                r.fulfill(status=413, content_type="text/html", body="<html>too large</html>")
                return True

        page, _, _ = self.open_sync_fixture(handle)
        page.locator("#im-file-image").set_input_files({
            "name": "a.png", "mimeType": "image/png", "buffer": PIXEL_PNG,
        })
        self.assertEqual(uploads, [])
        page.locator("#chat-upload-review [data-send]").click()
        page.wait_for_function("S.imMessages.some(m=>m.kind==='image' && m.delivery!=='sending')")
        status = page.evaluate("S.imMessages.find(m=>m.kind==='image')")
        self.assertEqual(status["delivery"], "failed")
        self.assertIn("过大", status["retryError"])
        self.assertNotIn("<html>", status["retryError"])
        self.assertEqual(len(uploads), 1)

    def test_delivery_image_picker_continues_after_rejection_and_preserves_confirmed_media(self):
        uploads, images = [], []

        def handle(request, url, event, summary):
            if url.path == "/api/im/image/send":
                uploads.append(request.request.post_data_buffer)
                if len(uploads) == 1:
                    request.fulfill(status=413, json={"ok": False, "error": "图片过大"})
                else:
                    request.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
                        "ok": True, "message_id": event(102)["id"], "provider": "jd-chat", "sequence": 102,
                        "media": {"url": "https://xbly.test/api/test/image", "thumbnail": "https://xbly.test/api/test/thumb"},
                    })
                return True
            if url.path in ("/api/test/image", "/api/test/thumb"):
                images.append(url.path)
                if url.path.endswith("thumb"):
                    request.fulfill(status=404, body="")
                else:
                    request.fulfill(content_type="image/png", body=PIXEL_PNG)
                return True

        p, event, _ = self.open_sync_fixture(handle)
        p.locator("#im-file-image").set_input_files([
            {"name": name, "mimeType": "image/png", "buffer": PIXEL_PNG} for name in ("one.png", "two.png")
        ])
        self.assertEqual(uploads, [])
        p.locator("#chat-upload-review [data-send]").click()
        p.wait_for_function("() => !document.querySelector('#im-file-image').disabled")
        self.assertEqual(len(uploads), 2)
        for body, name in zip(uploads, (b"one.png", b"two.png")):
            self.assertIn(name, body)
            self.assertIn(b'client_message_id', body)
        self.assertEqual(p.locator("#im-log [data-action=retry-chat-message]").count(), 1)
        ok = p.locator('#im-log .chat-line[data-message-id="' + event(102)["id"] + '"]')
        p.wait_for_function("""id => document.querySelector('#im-log .chat-line[data-message-id="' + id +
            '"] img')?.naturalWidth === 1""", arg=event(102)["id"])
        self.assertIn("/api/test/image", images)
        p.evaluate("row => applyJdLiveMessages([row])", {
            **event(102), "from": "88001", "to": "88002", "type": "IMAGE", "kind": "image",
            "text": "", "canonical_message_id": event(102)["id"], "status": "DELIVERED",
        })
        self.assertEqual(ok.locator("img").count(), 1)
        self.assertEqual(p.locator(".conversation-preview").first.text_content(), "[图片]")
        self.assertEqual(len(uploads), 2)

    def test_revoke_text_survives_refresh_and_a_stale_history_response_without_leaking(self):
        message = {
            "id": "jd-own-502", "message_id": "jd-own-502", "sequence": "502", "peer": "88002",
            "from": "88001", "to": "88002", "type": "TEXT", "kind": "text", "text": "只放回自己的编辑框",
            "timestamp": int(time.time()), "source": "jd_chat", "provider": "jd-chat",
        }
        revokes = []

        def intercept(request, url):
            if url.path == "/api/im/messages":
                request.fulfill(json={"ok": True, "items": [message]}, headers={"X-Archive-Accepted": "1"})
                return True
            if url.path == "/api/im/rest/revoke":
                revokes.append(request)
                return True

        p = self.open_page(intercept=intercept, init_script="window.confirm = () => true")
        p.locator(".conversation-card").first.click()
        p.locator("#im-log [data-chat-message-bubble]").tap()
        p.locator('[data-action="revoke-chat-message"]').tap()
        self.wait_for_held(p, revokes)
        self.assertEqual(revokes[0].request.post_data_json["msg_key"], message["message_id"])
        # History may replace the original object while the revoke is in flight.
        p.evaluate("() => loadConversationMessages('88002', {force: true})")
        revokes[0].fulfill(json={"ok": True, "revoked": True, "provider": "jd-chat"})
        edit = p.locator('#im-log [data-action="edit-revoked-message"]')
        edit.wait_for()
        original = message["text"]
        self.assertTrue(p.evaluate("() => S.imMessages.find(m => m.id === 'jd-own-502').revoked"))
        p.evaluate("() => loadConversationMessages('88002', {force: true})")
        self.assertEqual(edit.count(), 1)
        self.assertNotIn(original, p.locator("#im-log").inner_text())
        self.assertNotIn(original, p.evaluate("() => JSON.stringify(localStorage)"))
        message.update(text="", status="RECALLED", revoked=True)
        self.reload_with_presence(p)
        p.wait_for_function("() => S.authenticated && S.conversations.length > 0")
        if not p.evaluate("() => S.activePeer"):
            p.locator(".conversation-card").first.click()
        p.wait_for_function("() => S.imMessageLoadedPeers.has('88002')")
        self.assertEqual(edit.count(), 1)
        self.assertNotIn(original, p.locator("#im-log").inner_text())
        self.assertNotIn(original, p.evaluate("""() => JSON.stringify([
          S.conversations, messageArchivePayload(S.imMessages.find(m => m.id === 'jd-own-502'))
        ])"""))
        p.locator("#im-text").fill("未发送的草稿")
        p.evaluate("() => { window.confirm = () => false; }")
        edit.tap()
        self.assertEqual(p.locator("#im-text").input_value(), "未发送的草稿")
        p.evaluate("() => { window.confirm = () => true; }")
        edit.tap()
        self.assertEqual(p.locator("#im-text").input_value(), original)
        self.assertEqual(p.evaluate("""row => {
          const canEdit = (overrides, peer) => canEditRevokedMessage(timMessageEntry({...row, ...overrides}, peer));
          const result = [canEdit({}, '88099'), canEdit({from:'88002',to:'88001'}, '88002'),
            canEdit({kind:'image'}, '88002'), canEdit({id:'other',message_id:'other'}, '88002')];
          S.user.uid = '88003';
          result.push(canEdit({from:'88003'}, '88002'));
          resetMessageSession();
          return result;
        }""", message), [False] * 5)
        self.assertNotIn(original, p.evaluate("() => JSON.stringify(sessionStorage)"))
        self.assertEqual(len(revokes), 1)

    def test_revoke_text_only_restores_a_sender_draft_never_the_notice_or_an_incoming_body(self):
        p, _ = self.open_mobile_chat()
        self.assertEqual(p.evaluate("""() => {
          const row = {id:'web-1', canonical_message_id:'web-1', provider:'web-local',
            status:'revoked', kind:'text', from:'88001', to:'88002', text:'[消息已撤回]', recalled_text:'原文'};
          return [{}, {from:'88002',to:'88001'}, {recalled_text:''}, {kind:'image'}].map(extra => {
            const item = timMessageEntry({...row, ...extra}, '88002');
            return [item.revoked, item.text, canEditRevokedMessage(item), recalledMessageText(item)];
          });
        }"""), [[True, "", True, "原文"]] + [[True, "", False, ""]] * 3)

    def test_revoke_text_expires_and_storage_denial_does_not_block_current_tab_editing(self):
        p, _ = self.open_mobile_chat()
        self.assertEqual(p.evaluate("""() => {
          const item = {id:'expired-id', peer:'88002', type:'mine', revoked:true, kind:'text'};
          rememberChatReeditDraft(item, '会过期的文字');
          const [row] = JSON.parse(sessionStorage.getItem(CHAT_REEDIT_STORAGE_KEY));
          row.expires = Date.now() - 1;
          sessionStorage.setItem(CHAT_REEDIT_STORAGE_KEY, JSON.stringify([row]));
          restoreChatReeditDrafts(S.user);
          const result = [canEditRevokedMessage(item), sessionStorage.getItem(CHAT_REEDIT_STORAGE_KEY)];
          Object.defineProperty(window, 'sessionStorage', {get() { throw new Error('denied'); }});
          rememberChatReeditDraft(item, '本页可用');
          result.push(recalledMessageText(item));
          restoreChatReeditDrafts(S.user);
          result.push(canEditRevokedMessage(item));
          return result;
        }"""), [False, None, "本页可用", False])

    def test_message_sticker_reaches_fetch_as_json_and_respects_archive_ack(self):
        requests = []

        def intercept(request, url):
            if url.path == "/api/im/sticker/send":
                requests.append(request.request)
                request.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={
                    "ok": True, "provider": "jd-chat", "message_id": "confirmed-sticker",
                    "timestamp": int(time.time() * 1000), "kind": "face",
                })
                return True

        page = self.open_page(intercept=intercept)
        page.locator(".conversation-card").first.click()
        page.wait_for_function("() => S.imMessageLoadedPeers.has('88002') && S.messagePolicyReady")
        page.evaluate("""async () => {
          S.conversationAuthorityProvider = 'jd-chat';
          await sendChatSticker(3, "https://oss.banghua.xin/stickers/cat_wave.webp");
        }""")
        self.assertEqual(len(requests), 1)
        request = requests[0]
        self.assertEqual(request.headers["content-type"], "application/json")
        self.assertEqual(request.post_data_json["to"], "88002")
        self.assertEqual(request.post_data_json["index"], 3)
        self.assertTrue(request.post_data_json["client_message_id"])
        self.assertTrue(page.evaluate("S.imMessages.some(m => m.id === 'confirmed-sticker' && m.delivery === 'sent')"))
        self.assertFalse(page.evaluate("[...S.archiveQueue.values()].some(e => e.payload.upstream_message_id === 'confirmed-sticker')"))

    def open_voice_chat(self, *, width=390, media_mock=True, intercept=None):
        fixture = Path(__file__).parent / "fixtures" / "voice-media.js"
        page = self.open_page(
            width, 780, mobile=width < 600, intercept=intercept,
            init_script=fixture.read_text(encoding="utf-8") if media_mock else None,
        )
        page.locator(".conversation-card").first.click()
        page.wait_for_function("S.imMessageLoadedPeers.has('88002')")
        # The first history read establishes the account's read state. After we
        # replace it with audio, a late sync must not reinsert the 15 sample texts.
        page.route("**/api/im/messages?peer=88002", lambda r: r.fulfill(json={"ok": True, "items": []}))
        page.evaluate("""() => {
          stopMessageSyncTimer();
          S.imMessageHistoryExhaustedPeers.add("88002");
          window.voice = (i = 1) => S.imMessages.find(entry => entry.id === "voice-" + i);
          S.imMessages = [1, 2, 3].map(i => ({
            kind: "audio", id: "voice-" + i, peer: "88002", type: i === 2 ? "mine" : "",
            timestamp: Date.now() - 40000 + i * 1000, source: "jd_chat",
            media: {duration: 18, url: "https://xbly.test/sample/voice-" + i + ".wav"},
          }));
          refreshChatLog({forceBottom: true});
        }""")
        return page

    def test_voice_chat_real_audio_survives_log_and_row_replacement(self):
        page = self.open_voice_chat(media_mock=False)
        # Silent, local PCM. The Windows WebKit harness lacks a native audio
        # decoder; on that port also check that codec failure is recoverable.
        page.evaluate("""() => {
          const silent = (seconds = 12) => {
            const buffer = new ArrayBuffer(44 + seconds * 16000);
            const view = new DataView(buffer);
            const ascii = (o,s) => [...s].forEach((c,i)=>view.setUint8(o+i,c.charCodeAt(0)));
            const u32 = (o,n) => view.setUint32(o,n,true), u16 = (o,n) => view.setUint16(o,n,true);
            ascii(0,'RIFF');u32(4,buffer.byteLength-8);ascii(8,'WAVEfmt ');u32(16,16);u16(20,1);u16(22,1);
            u32(24,8000);u32(28,16000);u16(32,2);u16(34,16);ascii(36,'data');u32(40,buffer.byteLength-44);
            return URL.createObjectURL(new Blob([buffer],{type:"audio/wav"}));
          };
          voice().media.url = silent(18);
          refreshChatLog();
        }""")
        row = page.locator(".chat-audio").first
        button = row.locator(".chat-audio-button")
        button.tap()
        page.wait_for_function("""() => document.querySelector("[data-voice-transport]")?.currentTime > 0.15
          || document.querySelector('.chat-audio[data-playback="failed"]')""")
        if self.browser.browser_type.name == "webkit" and row.get_attribute("data-playback") == "failed":
            self.assertIn("解码", row.locator(".chat-audio-note").inner_text())
            self.assertEqual(button.get_attribute("title"), "重试播放")
            self.assertEqual(row.locator(".chat-audio-unplayed").count(), 1)
            return
        page.evaluate("""() => {
          window.original = document.querySelector('audio[data-voice-transport]');
          window.at = original.currentTime;
          window.initialRow = document.querySelector('.chat-audio');
          refreshChatLog();
          refreshChatMessageEntry(voice());
        }""")
        page.wait_for_function("original.currentTime > at + 0.15")
        self.assertTrue(page.evaluate("""!initialRow.isConnected && original.isConnected && !original.paused &&
          original === document.querySelector('audio[data-voice-transport]')"""))
        self.assertEqual(row.locator(".chat-audio-unplayed").count(), 0)
        button.tap()
        self.assertTrue(page.evaluate("original.paused"))
        slider = row.locator("input[type=range]")
        slider.press("PageUp")
        self.assertGreater(page.evaluate("original.currentTime"), 4.9)
        button.tap()
        page.wait_for_function("original.currentTime > 5.6 && !original.paused")
        self.assertEqual(row.get_attribute("data-playback"), "playing")

    def test_voice_chat_drag_and_seek_before_play_then_pause_and_resume(self):
        page = self.open_voice_chat(width=1280)
        row = page.locator(".chat-audio").first
        button = row.locator(".chat-audio-button")
        slider = row.locator("input[type=range]")
        self.assertEqual(slider.get_attribute("aria-label"), "语音播放进度")
        slider.press("ArrowRight")
        self.assertEqual(float(slider.input_value()), 1)
        self.assertEqual(page.evaluate("voiceEvents"), [])
        self.assertFalse(page.locator("[data-voice-transport]").count())
        self.assertEqual(row.locator(".chat-audio-unplayed").count(), 1)
        button.click()
        self.assertEqual(page.evaluate("transport().currentTime"), 1)
        box = slider.bounding_box()
        page.mouse.move(box["x"] + 14, box["y"] + 15)
        page.mouse.down()
        page.mouse.move(box["x"] + box["width"] * 0.7, box["y"] + 15, steps=7)
        page.mouse.up()
        self.assertTrue(11 < page.evaluate("transport().currentTime") < 15)
        self.assertFalse(page.locator(".is-actions-open").count())
        self.assertTrue(page.evaluate("""toggleChatMessageActions(document.querySelector('.chat-audio')
            .closest('.chat-message-row'))"""))
        page.locator(".is-actions-open [data-action=voice-speed]").click()
        self.assertEqual(page.evaluate("transport().playbackRate"), 1.5)
        page.evaluate("""() => {
          advance('timeupdate', {currentTime: 14.5});
          refreshChatLog();
          advance('pause', {paused: true});
          refreshChatMessageEntry(voice());
        }""")
        self.assertEqual(button.get_attribute("title"), "继续播放")
        self.assertEqual(row.locator("[data-audio-duration]").inner_text(), "0:14 / 0:18")
        slider.press("ArrowLeft")
        self.assertEqual(page.evaluate("transport().currentTime"), 13.5)
        self.assertTrue(page.evaluate("transport().paused"))
        button.click()
        self.assertEqual(page.evaluate("voiceEvents"), ["play:voice-1", "play:voice-1"])
        self.assertFalse(page.evaluate("transport().paused"))
        page.evaluate("advance('ended', {ended:true, paused:true, currentTime:18}); refreshChatLog()")
        self.assertEqual(float(slider.input_value()), 0)
        self.assertEqual(button.get_attribute("title"), "重新播放")
        button.click()
        self.assertEqual(page.evaluate("transport().currentTime"), 0)

    def test_voice_chat_racing_plays_keep_only_current_message_and_stop_on_recall(self):
        page = self.open_voice_chat()
        buttons = page.locator(".chat-audio-button")
        page.evaluate("window.deferPlayback = true")
        buttons.first.tap()
        page.evaluate("window.oldVoice = transport()")
        self.assertEqual(buttons.first.get_attribute("title"), "取消加载")
        self.assertTrue(buttons.first.locator(".chat-audio-unplayed").count())
        page.evaluate("window.deferPlayback = false")
        buttons.nth(1).tap()
        page.evaluate("""() => {
          settlePlayback();
          advance("error", {error: {code: 3}}, oldVoice);
          advance("timeupdate", {currentTime: 7.25});
          S.imMessages.unshift({...voice(), id:"older", timestamp:voice().timestamp - 9999});
          refreshChatLog();
        }""")
        self.assertEqual(page.evaluate("voiceEvents"), ["play:voice-1", "pause:voice-1", "play:voice-2"])
        self.assertTrue(page.evaluate("oldVoice.paused && !oldVoice.isConnected && !transport().paused"))
        self.assertEqual(page.locator("audio[data-voice-transport]").count(), 1)
        page.locator(".chat-audio[data-audio-message-id=voice-3] .chat-audio-button").tap()
        page.locator(".chat-audio[data-audio-message-id=voice-2] .chat-audio-button").tap()
        self.assertEqual(page.evaluate("transport().currentTime"), 7.25)
        page.evaluate("redactRevokedContent(voice(2)); refreshChatLog()")
        self.assertFalse(page.locator("[data-voice-transport]").count())
        self.assertEqual(page.evaluate("voiceEvents.at(-1)"), "pause:voice-2")

    def test_voice_chat_failure_retry_buffering_timeout_and_no_unrequested_restart(self):
        page = self.open_voice_chat()
        row = page.locator(".chat-audio").first
        button = row.locator(".chat-audio-button")
        page.clock.install()
        page.evaluate("window.forbidOnce = true")
        button.click()
        self.assertIn("浏览器已暂停", row.locator(".chat-audio-note").inner_text())
        self.assertTrue(button.locator(".chat-audio-unplayed").count())
        button.click()
        page.evaluate("""() => {
          advance('timeupdate', {currentTime: 6.25});
          advance('waiting', {readyState: 1});
        }""")
        page.clock.fast_forward(700)
        self.assertEqual(row.get_attribute("data-playback"), "loading")
        page.evaluate("advance('playing', {readyState: 4}); advance('error', {error:{code:2}})")
        self.assertEqual(row.get_attribute("data-playback"), "failed")
        self.assertIn("加载失败", row.locator(".chat-audio-note").inner_text())
        page.evaluate("refreshChatLog()")
        self.assertEqual(button.get_attribute("title"), "重试播放")
        button.click()
        self.assertEqual(page.evaluate("transport().currentTime"), 6.25)
        self.assertEqual(row.get_attribute("data-playback"), "playing")
        self.assertFalse(row.locator(".chat-audio-note").is_visible())
        self.assertEqual(page.evaluate("voiceEvents.filter(x => x.startsWith('play:')).length"), 3)
        page.evaluate("advance('stalled', {readyState: 1})")
        page.clock.fast_forward(20000)
        self.assertIn("超时", row.locator(".chat-audio-note").inner_text())
        self.assertFalse(page.locator("[data-voice-transport]").count())
        page.evaluate("window.deferPlayback = true")
        button.click()
        button.click()
        page.evaluate("settlePlayback()")
        page.clock.fast_forward(21000)
        self.assertEqual(row.get_attribute("data-playback"), "paused")
        self.assertTrue(page.evaluate("transport().paused"))
        self.assertEqual(page.evaluate("voiceEvents.filter(x => x.startsWith('play:')).length"), 4)

    def test_voice_chat_late_native_grant_is_ignored_after_cancel_or_leaving(self):
        grants = []

        def intercept(request, url):
            if url.path == "/api/im/media/attachments/token-1/access":
                grants.append(request)
                return True
            return False

        page = self.open_voice_chat(intercept=intercept)
        page.evaluate("""() => {
          voice().media = {attachmentId: "token-1", duration: 18};
          refreshChatLog();
        }""")
        button = page.locator(".chat-audio-button").first
        self.assertFalse(grants)
        button.tap()
        self.wait_for_held(page, grants)
        button.tap()
        grants[0].fulfill(json={"ok": True, "url": "https://xbly.test/sample/cancelled.wav"})
        button.tap()
        self.wait_for_held(page, grants, 2)
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}))")
        grants[1].fulfill(json={"ok": True, "url": "https://xbly.test/sample/late.wav"})
        page.wait_for_timeout(120)
        self.assertEqual(page.evaluate("voiceEvents"), [])
        self.assertFalse(page.locator("[data-voice-transport]").count())

    def test_voice_chat_expired_sdk_url_renews_once_without_changing_message_or_position(self):
        page = self.open_voice_chat()
        page.evaluate("""() => {
          const entry = voice();
          Object.assign(entry, {source: "tim", provider: "tim", messageRandom: "802"});
          entry.media.url = "https://imrich.qcloud.com/file?authkey=stale";
          window.lookups = [];
          S.imMode = "sdk";
          S.imConnected = true;
          const signed = (peer, value) => ({
            ID: "voice-1", from: peer, to: "88001", type:"TIMSoundElem",
            payload: {second: 18, url: "https://imrich.qcloud.com/file?authKey=" + value},
          });
          S.chat = {
            findMessage(id) { lookups.push(id); return signed("88099", "wrong-peer"); },
            async getMessageListHopping({conversationID}) {
              lookups.push(conversationID);
              return { data: {messageList: [signed("88002", "fresh")]} };
            },
            async getMessageList() { lookups.push("unexpected"); return {data:{isCompleted:true}}; },
          };
          refreshChatLog();
        }""")
        row = page.locator(".chat-audio").first
        row.locator(".chat-audio-button").click()
        self.assertEqual(page.evaluate("lookups"), [])
        page.evaluate("""() => {
          advance('timeupdate', {currentTime: 5.5});
          advance('error', {error: {code: 2}});
        }""")
        page.wait_for_function("transport()?.src.endsWith('authKey=fresh')")
        self.assertEqual(page.evaluate("voiceEvents"), ["play:voice-1", "pause:voice-1", "play:voice-1"])
        self.assertEqual(page.evaluate("lookups"), ["voice-1", "C2C88002"])
        self.assertEqual(page.evaluate("transport().currentTime"), 5.5)
        self.assertTrue(page.evaluate("voice().media.url === transport().src"))
        page.evaluate("advance('error', {error: {code: 4}})")
        self.assertEqual(row.get_attribute("data-playback"), "failed")
        self.assertEqual(page.evaluate("lookups.length"), 2)
        self.assertEqual(page.evaluate("S.imAudioSourceRefreshes.size"), 0)

    def test_voice_identity_duplicate_random_isolated_in_log_player_text_and_recall(self):
        for canonical, token in ((True, "314159"), (False, "314159"), (False, "0")):
            with self.subTest(canonical=canonical, token=token):
                page = self.open_voice_chat()
                page.evaluate("""([canonical, token]) => {
                  S.imMode = "sdk";
                  S.chat = {async convertVoiceToText({message}) {
                    window.converted = message.ID;
                    return {data:{result:"只属于第二条"}};
                  }};
                  const make = i => {
                    const id = "clip-" + i;
                    return timMessageEntry({ID:id, message_key:id, message_random:token, sequence:100+i,
                      canonical_message_id:canonical ? id : "", type:"TIMSoundElem", kind:"audio",
                      flow:"in", from:"88002", to:"88001", timestamp:Date.now()-5000+1000*i,
                      source:"tim", provider:"tim", media:{url:voice(i).media.url,duration:18}},
                      "88002", "88001");
                  };
                  const clips = [make(1),make(2)];
                  S.imMessages = [clips[0]];
                  refreshChatLog();
                  mergePeerMessages("88002", [clips[1]]);
                  refreshChatMessageEntry(clips[1]);
                  window.recallClip = i => applyMessageRevokedEvent({data:[{
                    ...clips[i-1].rawMessage, isRevoked:true
                  }]}, "88001");
                }""", [canonical, token])
                rows = page.locator(".chat-audio")
                self.assertEqual(page.evaluate("S.imMessages.length"), 2)
                self.assertEqual(rows.count(), 2)
                self.assertEqual(page.evaluate(
                    "findChatMessageByIdentity('clip-2', S.imMessages[1].messageRandom)?.id"
                ), "clip-2")
                rows.nth(1).locator(".chat-audio-button").tap()
                rows.nth(1).locator(".chat-voice-text").tap()
                page.wait_for_function("S.imVoiceTranscriptLoading.size === 0")
                page.evaluate("refreshChatLog()")
                self.assertEqual(page.evaluate("[transport().dataset.audioMessageId,converted]"), ["clip-2"]*2)
                self.assertTrue(page.evaluate("transport().src.endsWith('/voice-2.wav')"))
                self.assertEqual(rows.first.locator(".chat-audio-unplayed").count(), 1)
                self.assertEqual(rows.first.locator(".chat-voice-transcript").count(), 0)
                self.assertEqual(rows.nth(1).locator(".chat-voice-transcript").inner_text(), "只属于第二条")
                page.evaluate("recallClip(1)")
                self.assertEqual(page.evaluate("S.imMessages.map(x=>!!x.revoked)"), [True, False])
                self.assertTrue(page.evaluate("!transport().paused"))
                self.assertEqual(rows.first.locator(".chat-voice-transcript").inner_text(), "只属于第二条")
                page.evaluate("recallClip(2)")
                self.assertTrue(page.evaluate("!transport() && !document.querySelector('.chat-audio')"))
                self.assertFalse(page.evaluate("S.imMessages.some(x=>voiceMessageText(x))"))
                page.close()

    def test_voice_identity_enrichment_keeps_progress_heard_and_pending_transcript(self):
        page = self.open_voice_chat()
        page.evaluate("""() => {
          const id = "msg-303";
          window.base = {id, message_key:id, type:"TIMSoundElem", kind:"audio", sequence:"303",
            flow:"in", from:"88002", to:"88001", timestamp:Date.now()-5000, media:voice().media};
          const archive = timMessageEntry({...base,source:"archive",provider:"tim"},"88002","88001");
          S.imMessages = [archive];
          refreshChatLog();
        }""")
        row = page.locator(".chat-audio")
        row.locator(".chat-audio-button").tap()
        page.evaluate("""() => {
          window.original = transport();
          advance("timeupdate",{currentTime:4.5});
          S.imMode = "sdk";
          S.chat = {convertVoiceToText:()=>new Promise(r=>window.completeText=r)};
          window.enrich = extra => {
            const next = timMessageEntry({...base,source:"tim",provider:"tim",message_random:"43212",...extra},
              "88002","88001");
            mergePeerMessages("88002",[next]);
            refreshChatLog();
          };
          enrich({});
        }""")
        self.assertTrue(page.evaluate("transport()===original && !original.paused && original.currentTime===4.5"))
        row.locator(".chat-voice-text").tap()
        page.wait_for_function("typeof completeText === 'function'")
        page.evaluate("""() => {
          enrich({canonical_message_id:"canonical-303"});
          completeText({data:{result:"同步后仍是原消息"}});
        }""")
        page.wait_for_function("S.imVoiceTranscriptLoading.size===0")
        self.assertEqual(page.evaluate("S.imMessages.length"), 1)
        self.assertTrue(page.evaluate("transport()===original && !original.paused && original.currentTime===4.5"))
        self.assertEqual(row.locator(".chat-audio-unplayed").count(), 0)
        self.assertEqual(row.locator(".chat-voice-transcript").inner_text(), "同步后仍是原消息")
        page.evaluate("""() => {
          leaveChatVoice({reset:true});
          S.imMessages = [timMessageEntry({...base,canonical_message_id:"canonical-303",
            source:"archive",provider:"tim"},"88002","88001")];
          refreshChatLog();
        }""")
        self.assertEqual(row.locator(".chat-audio-unplayed").count(), 0)

    def test_voice_identity_late_text_does_not_follow_switch_or_recall(self):
        for action in ("switch", "recall", "account"):
            with self.subTest(action=action):
                page = self.open_voice_chat()
                page.evaluate("""() => {
                  S.imMode="sdk";
                  S.chat={convertVoiceToText:()=>new Promise(r=>window.completeText=r),
                    async getMessageList(){return {data:{isCompleted:true,messageList:[]}}}};
                  S.imMessageLoadedPeers.add("88099");
                  S.imMessages=["88002","88099"].map((peer,i)=>timMessageEntry({
                    ID:"clip-"+peer, message_random:"0", sequence:15+i, flow:"in", from:peer,
                    to:"88001", type:"TIMSoundElem", source:"tim", provider:"tim", kind:"audio",
                    timestamp:Date.now()-2000,media:voice(i+1).media},peer,"88001"));
                  refreshChatLog();
                }""")
                page.locator(".chat-voice-text").first.tap()
                page.wait_for_function("typeof completeText==='function'")
                page.evaluate("""async action=>{
                  if (action==="switch") {
                    if (!await openPrivateConversation("88099",{chatOrigin:"conversation",refreshList:false}))
                      throw Error("fixture did not switch chat");
                  } else if (action==="recall") {
                    applyMessageRevokedEvent({data:[{...S.imMessages[0].rawMessage,isRevoked:true}]},"88001");
                  } else {
                    S.sessionGeneration++;
                    resetMessageSession();
                    S.user={uid:"88056"};
                  }
                  completeText({data:{result:"不应回填"}});
                }""", action)
                page.wait_for_function("S.imVoiceTranscriptLoading.size===0")
                self.assertFalse(page.evaluate("""() => S.imMessages.some(item=>voiceMessageText(item)==="不应回填") ||
                    document.querySelector("#im-log")?.innerText.includes("不应回填") ||
                    JSON.stringify(localStorage).includes("不应回填")"""))
                page.close()

    def test_voice_identity_sdk_transcript_only_receives_original_provider_message(self):
        page = self.open_voice_chat()
        page.evaluate("""() => {
          for (const name of ["SpeechRecognition","webkitSpeechRecognition"]) {
            Object.defineProperty(window,name,{value:undefined,configurable:true});
          }
          S.imMode = "sdk";
          window.convertedClips = [];
          S.chat = {async convertVoiceToText({message}) {
            convertedClips.push(message.ID);
            return {data:{result:"原消息的文字"}};
          }};
          S.imMessages = [["jd-chat","jd_chat"],["tim","tim","native-id"],["tim","tim"]]
            .map(([provider,source,attachment_id],i) => timMessageEntry({
              ID:"clip-"+i,kind:"audio",type:"TIMSoundElem",from:"88002",to:"88001",
              attachment_id,provider,source,timestamp:Date.now()-10000+i,media:voice(i+1).media
            },"88002","88001"));
          refreshChatLog();
        }""")
        for index in range(3):
            page.evaluate("""i => {
              const row = voiceRow(scopedVoiceKey(S.imMessages[i])).closest(".chat-message-row");
              row.querySelector('[data-action="voice-to-text"]')?.click();
            }""", index)
            page.wait_for_function("S.imVoiceTranscriptLoading.size===0")
        self.assertEqual(page.evaluate("convertedClips"), ["clip-2"])

    def test_voice_identity_tencent_uuid_renews_only_the_exact_sdk_clip(self):
        page = self.open_voice_chat()
        archive_reads = []
        def missing(route):
            archive_reads.append(route.request.post_data_json)
            route.fulfill(status=404, json={"detail":"not archived"})
        page.route("**/api/media/voice/playback", missing)
        page.evaluate("""() => {
          const signed = (id, seq, value) => ({
            ID:id, from:"88002", to:"88001", type:"TIMSoundElem", sequence:seq, message_random:"802",
            payload:{second:18,url:"https://imrich.qcloud.com/file?authKey="+value},
          });
          S.imMessages = [timMessageEntry({...signed("voice-1",111,"old"), provider:"tim",source:"tim",
            message_key:"14d6fd9e-36b6-4346-a2d4-b43cd49f0af2"},"88002","88001")];
          S.imMode="sdk";
          S.imConnected=true;
          window.lookups=0;
          S.chat={
            findMessage() {return signed("voice-other",112,"wrong");},
            async getMessageListHopping() {
              lookups++;
              return {data:{messageList:[signed("voice-other",112,"wrong"),signed("voice-1",111,"fresh")]}};
            },
            async getMessageList() {return {data:{isCompleted:true}};},
          };
          refreshChatLog();
        }""")
        page.locator(".chat-audio-button").tap()
        page.evaluate("""() => {
          advance("timeupdate",{currentTime:5.5});
          advance("error",{error:{code:2}});
        }""")
        page.wait_for_function("S.imAudioSourceRefreshes.size === 0 && document.querySelector('.chat-audio').dataset.playback!=='loading'")
        self.assertEqual(archive_reads, [])
        self.assertTrue(page.evaluate("lookups===1 && transport()?.src.endsWith('authKey=fresh')"))
        self.assertEqual(page.evaluate("transport().currentTime"), 5.5)
        self.assertTrue(page.evaluate("voice().media.url===transport().src"))

    def test_voice_identity_legacy_heard_is_migrated_once_for_the_right_account(self):
        page = self.open_voice_chat()
        page.evaluate("""() => {
          window.playedKey="bbw:im:audio-played";
          localStorage.setItem(playedKey, JSON.stringify(["voice-1",JSON.stringify(["88001","88002",false,"random:333"])]));
          voice(3).messageRandom="333";
          refreshChatLog();
        }""")
        self.assertEqual(page.locator(".chat-audio-unplayed").count(), 0)
        self.assertFalse(page.evaluate("JSON.parse(localStorage.getItem(playedKey)).includes('voice-1')"))
        page.evaluate("""() => {
          S.user={uid:"88056"};
          refreshChatLog();
        }""")
        self.assertEqual(page.locator(".chat-audio-unplayed").count(), 2)

    def test_voice_identity_never_imports_ambiguous_played_or_transcript_markers(self):
        page = self.open_voice_chat()
        page.evaluate("""() => {
          const marker=JSON.stringify(["88001","88002",false,"random:444"]);
          localStorage.setItem("bbw:im:audio-played",JSON.stringify(["voice-1",marker]));
          localStorage.setItem(readConversationStorageKey("88056"), JSON.stringify([["88002",Date.now()]]));
          localStorage.setItem(VOICE_TRANSCRIPT_STORAGE_KEY,JSON.stringify({
            "88001|tim|88002|in|444":{text:"旧转写不能串行",status:3}
          }));
          for(const item of [voice(),voice(3)]) {
            item.direction="in"; item.messageRandom="444"; hydrateVoiceTranscript(item,{}, {});
          }
          refreshChatLog();
        }""")
        self.assertEqual(page.locator(".chat-audio-unplayed").count(), 2)
        self.assertEqual(page.locator(".chat-voice-transcript").count(), 0)
        self.assertFalse(page.evaluate("S.imMessages.some(x=>voiceMessageText(x))"))

    def test_voice_identity_outgoing_ack_and_read_receipt_do_not_clone_a_playing_row(self):
        page = self.open_voice_chat()
        page.evaluate("""() => {
          const temp = {...voice(2), id:"local-audio-test", clientMessageId:"local-audio-test",
            direction:"out", delivery:"sending", source:"local"};
          S.imMessages = [temp];
          refreshChatLog();
        }""")
        page.locator(".chat-audio-button").tap()
        page.evaluate("""() => {
          window.original = transport();
          advance("timeupdate", {currentTime:6});
          updateLocalMessage("local-audio-test", {id:"remote-803",clientMessageId:"local-audio-test",
            delivery:"sent",source:"tim",messageRandom:"7000",sequence:"803"});
          applyPeerReadEvent({data:[{ID:"remote-803",from:"88002",to:"88001"}]});
        }""")
        self.assertEqual(page.locator(".chat-audio").count(), 1)
        self.assertTrue(page.evaluate("S.imMessages.length===1 && S.imMessages[0].peerRead"))
        page.evaluate("refreshChatLog()")
        self.assertTrue(page.evaluate("transport()===original && !original.paused && original.currentTime===6"))
        page.evaluate("markLocalMessageRevoked(S.imMessages[0])")
        self.assertTrue(page.evaluate("!transport() && !original.isConnected"))

    def test_voice_identity_repeated_random_does_not_scan_the_page(self):
        page = self.open_voice_chat()
        result = page.evaluate("""() => {
          const original = messagesReferToSameMessage;
          const rows = Array.from({length:240}, (_,i) => ({
            id:"recording-"+i, peer:"88002", kind:"audio", direction:"in", sequence:String(101+i),
            messageRandom:"314159", msgKey:"web-message:shared", clientMessageId:"web-message:shared",
            timestamp:Date.now()-50000+i, source:i%2?"archive":"tim", provider:"tim", media:voice().media
          }));
          S.imMessages = [];
          let compared = 0;
          messagesReferToSameMessage = (a,b) => {++compared; return original(a,b);};
          try {
            mergePeerMessages("88002", rows);
            const keys = new Set(rows.map(item => messageArchivePayload({...item, revoked:true}).idempotency_key));
            return [S.imMessages.length, keys.size, compared];
          } finally {
            messagesReferToSameMessage = original;
          }
        }""")
        self.assertEqual(result[:2], [240, 240])
        self.assertLess(result[2], 240)

    def test_voice_identity_sdk_and_roaming_history_aliases_are_not_two_clips(self):
        page = self.open_voice_chat()
        page.evaluate("""() => {
          const sdk = "144115244515357923-1784548811-44783465";
          const history = "2000110001_44783465_1784548811";
          const common = {kind:"audio",type:"TIMSoundElem",from:"88002",to:"88001",
            timestamp:1784548811000,media:voice().media};
          window.liveClip = timMessageEntry({...common,ID:sdk,source:"tim"},"88002","88001");
          window.archiveClip = timMessageEntry({...common,id:"tim-c2c:sample",message_key:history,
            message_random:"44783465",sequence:"2000110001",source:"archive",provider:"tim"},"88002","88001");
          S.imMessages = [archiveClip];
          refreshChatLog();
        }""")
        page.locator(".chat-audio-button").tap()
        page.evaluate("""()=>{
          window.original = transport();
          advance("timeupdate",{currentTime:3});
          mergePeerMessages("88002",[liveClip]);
          mergePeerMessages("88002",[archiveClip]);
          refreshChatLog();
        }""")
        self.assertEqual(page.evaluate("S.imMessages.length"), 1)
        self.assertTrue(page.evaluate("transport()===original && !original.paused && original.currentTime===3"))
        page.evaluate("""() => applyMessageRevokedEvent({data:[{
          id:"2000110001", source:"tim", flow:"in", from:"88002", to:"88001", isRevoked:true
        }]}, "88001")""")
        self.assertTrue(page.evaluate("S.imMessages.length===1 && S.imMessages[0].revoked && !transport()"))

    def test_voice_identity_sdk_id_survives_a_history_echo_and_quote_lookup(self):
        page = self.open_voice_chat()
        result = page.evaluate("""() => {
          const id = "144115244515357923-1784548811-44783465";
          const other = "144115244515357924-1784548811-44783465";
          const common = {kind:"audio",type:"TIMSoundElem",from:"88002",to:"88001",
            timestamp:1784548811000,media:voice().media};
          const make = extra => timMessageEntry({...common,...extra},"88002","88001");
          const archive = make({id:"tim-c2c:sample",message_key:"2000110001_44783465_1784548811",
            sequence:"2000110001",source:"archive",provider:"tim"});
          S.imMessages = [archive];
          const target = findQuotedMessage({message_id:id,message_random:"44783465"});
          const unrelated = findQuotedMessage({message_id:"absent",message_sequence:"2000110001"});
          S.imMessages = [];
          mergePeerMessages("88002", [make({ID:id}), archive, make({ID:other})]);
          return [target === archive, !unrelated, S.imMessages.length];
        }""")
        self.assertEqual(result, [True, True, 2])

    def test_voice_identity_renewal_cannot_overwrite_a_newer_request_after_return(self):
        page = self.open_voice_chat()
        page.evaluate("""() => {
          Object.assign(voice(), {source:"tim",provider:"tim",messageRandom:"123"});
          voice().media.url="https://imrich.qcloud.com/file?authkey=stale";
          window.waiters=[];
          S.imMode="sdk"; S.imConnected=true;
          S.chat={
            getMessageListHopping() {return new Promise(r=>waiters.push(r));},
            async getMessageList() {throw Error("unexpected history scan");},
          };
          window.resolveGrant=(i,tag)=>waiters[i]({data:{messageList:[{
            ID:"voice-1",type:"TIMSoundElem",from:"88002",to:"88001",
            payload:{url:"https://imrich.qcloud.com/file?authkey="+tag,second:18}
          }]}});
          refreshChatLog();
        }""")
        button = page.locator(".chat-audio-button").first
        for i in (1, 2):
            button.tap()
            page.evaluate("advance('error',{error:{code:2}})")
            page.wait_for_function("n => waiters.length===n", arg=i)
            if i == 1:
                page.evaluate("leaveChatVoice();refreshChatLog()")
        page.evaluate("resolveGrant(1,'current')")
        page.wait_for_function("transport()?.src.endsWith('authkey=current')")
        page.evaluate("resolveGrant(0,'old')")
        page.wait_for_timeout(100)
        self.assertTrue(page.evaluate("""()=>transport().src.endsWith('authkey=current') &&
          voice().media.url===transport().src && !transport().paused && S.imAudioSourceRefreshes.size===0"""))

    def test_voice_chat_existing_and_sdk_text_survive_rerender_cancel_and_recall(self):
        page = self.open_voice_chat()
        requested = []
        page.on("request", lambda r: requested.append(r.url))
        page.evaluate("""() => {
          S.imMode = "sdk";
          window.converted = [];
          S.chat = {
            convertVoiceToText(input) {
              converted.push(input.message);
              if (input.message.ID === "voice-3")
                return new Promise(resolve => window.finishConversion = resolve);
              return Promise.resolve({code:0, data:{result:"<strong>傍晚见</strong>"}});
            }
          };
          for (const item of S.imMessages.filter(row => row.kind === 'audio')) {
            item.source = "tim";
            item.rawMessage = { ID:item.id, type:"TIMSoundElem" };
          }
          const raw = {localCustomData: JSON.stringify({voice_to_text_view_status:1}),
                       media:{voice_text:"已经有文字"}, voiceText:{unexpected:true}};
          hydrateVoiceTranscript(voice(), raw, {});
          refreshChatLog();
        }""")
        rows = page.locator(".chat-audio")
        toggle = rows.first.locator(".chat-voice-text")
        self.assertEqual(toggle.inner_text(), "展开")
        toggle.tap()
        self.assertEqual(rows.first.locator(".chat-voice-transcript").inner_text(), "已经有文字")
        self.assertFalse(page.evaluate("converted.length"))
        toggle.tap()
        page.evaluate("refreshChatLog()")
        self.assertFalse(rows.first.locator(".chat-voice-transcript").count())
        second = rows.nth(1)
        second.locator(".chat-audio-button").tap()
        second.locator(".chat-voice-text").tap()
        self.assertTrue(page.evaluate("converted.length === 1 && converted[0] === voice(2).rawMessage"))
        self.assertEqual(second.locator(".chat-voice-transcript").inner_text(), "<strong>傍晚见</strong>")
        self.assertFalse(second.locator(".chat-voice-transcript strong").count())
        self.assertTrue(page.evaluate("messageSearchEntryText(voice(2)).includes('傍晚见')"))
        self.assertFalse(page.evaluate("JSON.stringify(localStorage).includes('傍晚见')"))
        page.evaluate("refreshChatLog()")
        self.assertFalse(page.evaluate("transport().paused"))
        self.assertEqual(second.locator(".chat-voice-text").inner_text(), "收起")
        third = rows.nth(2).locator(".chat-voice-text")
        third.tap()
        self.assertEqual(third.inner_text(), "取消")
        page.evaluate("refreshChatMessageEntry(voice(3))")
        third.tap()
        page.evaluate("finishConversion({data:{result:'迟到的结果'}})")
        self.assertEqual(third.inner_text(), "转文字")
        self.assertFalse(page.locator(".chat-voice-transcript").filter(has_text="迟到").count())
        page.evaluate("redactRevokedContent(voice(2));refreshChatLog()")
        self.assertFalse(page.locator("#im-log").filter(has_text="傍晚见").count())
        self.assertNotIn("傍晚见", page.evaluate("messageSearchEntryText(voice(2))"))
        self.assertFalse(any("voice-local.js" in url or "/sample/" in url for url in requested))

    def voice_offline_harness(self, page):
        fixture = Path(__file__).parent / "fixtures" / "voice-offline.js"
        page.evaluate(fixture.read_text(encoding="utf-8"))
        audio = []

        def recording(route):
            audio.append((route.request.method, urlsplit(route.request.url).path))
            route.fulfill(body=b"test recording", content_type="audio/wav")

        page.route("**/sample/voice-*.wav", recording)
        page.evaluate("""() => {
          S.imMode = "sdk";
          S.chat = {
            async convertVoiceToText() { offline.sdk++; throw Error("not enabled"); },
          };
          for (const item of S.imMessages.filter(row => row.kind === 'audio')) {
            item.rawMessage = {ID:item.id, type:"TIMSoundElem"};
          }
          voice(2).source = "tim";
          voice(3).source = "tim";
          voice(3).provider = "jd-chat";
        }""")
        return audio

    def test_voice_chat_local_pack_requires_consent_then_only_reads_the_selected_track(self):
        page = self.open_voice_chat()
        audio = self.voice_offline_harness(page)
        row = page.locator(".chat-audio").first
        button = row.locator(".chat-voice-text")
        button.tap()
        install = row.locator("[data-action=install-voice-pack]")
        install.wait_for()
        self.assertEqual(page.evaluate("[offline.installs, offline.sdk, offline.mic]"), [0, 0, 0])
        self.assertEqual(audio, [])
        install.tap()
        row.locator(".chat-voice-transcript").filter(has_text="今天有阳光").wait_for()
        self.assertEqual(audio, [("GET", "/sample/voice-1.wav")])
        self.assertEqual(page.evaluate("[offline.installs, offline.starts, offline.stops, offline.closed]"), [1, 1, 1, 1])
        self.assertEqual(page.evaluate("offline.policies"), ["microphone 'none'; camera 'none'"])
        self.assertEqual(page.evaluate("[offline.sdk, offline.mic, offline.speaker]"), [0, 0, 0])
        self.assertFalse(page.locator("iframe[title=本机语音识别], audio[data-voice-transport]").count())
        self.assertTrue(row.locator(".chat-audio-unplayed").count())
        self.assertFalse(page.evaluate("JSON.stringify([localStorage,sessionStorage]).includes('今天有阳光')"))
        button.tap()
        page.evaluate("refreshChatLog()")
        button.tap()
        self.assertEqual(row.locator(".chat-voice-transcript").inner_text(), "今天有阳光")
        self.assertEqual(len(audio), 1)
        page.evaluate("""() => {
          S.imMessages = S.imMessages.map(entry => ({...entry, peer:"88099"}));
          S.activePeer = "88099";
          refreshChatLog();
        }""")
        self.assertEqual(button.inner_text(), "转文字")
        self.assertNotIn("今天有阳光", page.locator("#im-log").inner_text())

    def test_voice_chat_local_fallback_after_sdk_rejection_cancel_and_cleanup_on_leave(self):
        page = self.open_voice_chat()
        audio = self.voice_offline_harness(page)
        page.evaluate("offline.pack = 'available'; offline.hold = true")
        rows = page.locator(".chat-audio")
        button = rows.nth(1).locator(".chat-voice-text")
        button.tap()
        page.wait_for_function("offline.starts === 1")
        self.assertEqual(page.evaluate("offline.sdk"), 1)
        self.assertEqual(button.inner_text(), "取消")
        page.evaluate("refreshChatLog()")
        button.tap()
        page.wait_for_function("offline.stops === 1 && offline.closed === 1")
        self.assertEqual(button.inner_text(), "转文字")
        self.assertFalse(rows.nth(1).locator(".chat-voice-transcript").count())
        rows.nth(2).locator(".chat-voice-text").tap()
        page.wait_for_function("offline.starts === 2")
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted:true}))")
        page.wait_for_function("offline.stops === 2 && offline.closed === 2")
        self.assertEqual(audio, [("GET", "/sample/voice-2.wav"), ("GET", "/sample/voice-3.wav")])
        self.assertEqual(page.evaluate("[offline.sdk,offline.mic,offline.speaker,offline.aborts]"), [1, 0, 0, 2])
        self.assertEqual(page.evaluate("S.imVoiceTranscriptLoading.size"), 0)
        self.assertFalse(page.locator("iframe[title=本机语音识别]").count())
        self.assertFalse(rows.locator(".chat-voice-transcript").count())

    def test_voice_chat_without_offline_support_does_not_read_audio_or_fall_back_to_microphone(self):
        page = self.open_voice_chat()
        audio = self.voice_offline_harness(page)
        row = page.locator(".chat-audio").first
        button = row.locator(".chat-voice-text")
        for settings in ({"pack": "unavailable"}, {"pack": "available", "insecure": True}):
            page.evaluate("options => Object.assign(offline, options)", settings)
            button.tap()
            row.locator(".chat-voice-transcript").filter(has_text="暂不支持中文离线转写").wait_for()
            self.assertEqual(button.inner_text(), "收起")
            button.tap()
            self.assertFalse(row.locator(".chat-voice-transcript").count())
            self.assertEqual(button.inner_text(), "转文字")
        self.assertEqual(audio, [])
        self.assertEqual(page.evaluate("[offline.sdk, offline.installs, offline.mic, offline.starts]"), [0, 0, 0, 0])
        self.assertFalse(page.locator("iframe[title=本机语音识别]").count())
        page.evaluate("offline.insecure = false; offline.duration = 181")
        button.tap()
        row.locator(".chat-voice-transcript").filter(has_text="3 分钟").wait_for()
        self.assertEqual(page.evaluate("[offline.starts,offline.closed]"), [0, 1])
        self.assertTrue(row.locator(".chat-audio-unplayed").count())

    def test_voice_chat_local_compat_only_uses_selected_archive_when_reading_fails(self):
        for problem in ("denied", "codec", "no-url"):
            with self.subTest(problem=problem):
                page = self.open_voice_chat()
                self.voice_offline_harness(page)
                self.prepare_archive_voice(page)
                requests = []
                direct = []

                def serve(route):
                    requests.append(route.request.post_data_json)
                    route.fulfill(body=b"valid", content_type="audio/mpeg")

                def original(route):
                    direct.append(route.request.method)
                    route.fulfill(status=403 if problem == "denied" else 200, body=b"bad", content_type="audio/aac")

                page.route("**/sample/unplayable.aac", original)
                page.route("**/api/media/voice/playback", serve)
                page.evaluate("""problem => {
                  offline.pack = 'available';
                  if (problem === 'no-url') voice().media.url = '';
                  const decode = AudioContext.prototype.decodeAudioData;
                  AudioContext.prototype.decodeAudioData = async function(bytes) {
                    if (bytes.byteLength !== 5) throw Error("invalid format");
                    return decode.call(this, bytes);
                  };
                  refreshChatLog();
                }""", problem)
                row = page.locator(".chat-audio").first
                row.locator(".chat-voice-text").tap()
                row.locator(".chat-voice-transcript").filter(has_text="今天有阳光").wait_for(timeout=5500)
                self.assertEqual(direct, [] if problem == "no-url" else ["GET"])
                self.assertEqual(requests, [{
                    "account": "88001", "peer": "88002", "message_id": "9024eb0e-4951-45b9-a363-52913b5ea161",
                }])
                self.assertEqual(page.evaluate("[offline.sdk,offline.starts,offline.mic,offline.speaker,offline.closed]"),
                                 [0, 1, 0, 0, 1])
                self.assertTrue(row.locator(".chat-audio-unplayed").count())
                page.close()

    def test_voice_chat_local_transcription_reuses_private_blob_without_fetching_blob_url(self):
        page = self.open_voice_chat()
        audio = self.voice_offline_harness(page)
        self.prepare_archive_voice(page)
        reads = []

        def serve(route):
            reads.append(route.request.method)
            route.fulfill(body=b"test-voice", content_type="audio/mpeg")

        page.route("**/api/media/voice/playback", serve)
        page.evaluate("""() => {
          offline.pack = 'available';
          // The page's connect-src allows HTTPS but not fetching blob: URLs.
          const fetchOriginal = window.fetch;
          window.blocked = 0;
          window.fetch = function(target, options) {
            if (String(target).startsWith("blob:")) {
              blocked++;
              throw new TypeError("connect-src");
            }
            return fetchOriginal.call(this, target, options);
          };
        }""")
        row = page.locator(".chat-audio").first
        row.locator(".chat-audio-button").tap()
        page.evaluate("advance('error', {error: {code: 4}})")
        page.wait_for_function("transport()?.src.startsWith('blob:')")
        row.locator(".chat-voice-text").tap()
        row.locator(".chat-voice-transcript").filter(has_text="今天有阳光").wait_for()
        self.assertEqual(reads, ["POST"])
        self.assertEqual(audio, [])
        self.assertEqual(page.evaluate("[blocked, offline.sdk, offline.mic, offline.starts, transport().paused]"),
                         [0, 0, 0, 1, False])
        page.evaluate("voicePlayer.leave()")
        self.assertTrue(page.evaluate("!voicePlayer.source && !transport()"))

    def test_voice_chat_local_browser_did_not_return_text_is_not_saved_or_resent(self):
        page = self.open_voice_chat()
        audio = self.voice_offline_harness(page)
        page.evaluate("""() => {
          offline.pack = 'available';
          SpeechRecognition.prototype.stop = function() {
            this.onspeechstart();
            this.onend();
          };
        }""")
        row = page.locator(".chat-audio").first
        row.locator(".chat-voice-text").tap()
        row.locator(".chat-voice-transcript").filter(has_text="浏览器未返回文字").wait_for()
        page.evaluate("refreshChatLog()")
        self.assertEqual(row.locator(".chat-voice-text").inner_text(), "收起")
        self.assertTrue(row.locator(".chat-audio-unplayed").count())
        row.locator(".chat-voice-text").tap()
        self.assertFalse(row.locator(".chat-voice-transcript").count())
        self.assertEqual(row.locator(".chat-voice-text").inner_text(), "转文字")
        self.assertEqual(audio, [("GET", "/sample/voice-1.wav")])
        self.assertEqual(page.evaluate("[offline.sdk,offline.starts,offline.mic,offline.closed]"), [0, 1, 0, 1])

    def test_voice_chat_touch_targets_scrubbing_and_large_text_fit_the_phone(self):
        for width, size in ((320, 32), (390, 16)):
            with self.subTest(width=width, size=size):
                page = self.open_voice_chat(width=width)
                page.evaluate("size => document.documentElement.style.fontSize = size + 'px'", size)
                row = page.locator(".chat-audio").first
                slider = row.locator(".chat-audio-progress")
                self.assertTrue(row.evaluate("""row => {
                  const bar = row.querySelector('.chat-audio-bar');
                  const targets = [...bar.querySelectorAll('input,button')];
                  const fits = el => el.scrollWidth <= el.clientWidth + 1;
                  return document.body.scrollWidth <= innerWidth && fits(bar) && fits(bar.querySelector('.chat-audio-time'))
                    && targets.length === 3 && targets.every(control => {
                      const box = control.getBoundingClientRect();
                      return box.width >= 44 && box.height >= 44 && box.left >= 0 && box.right <= innerWidth;
                    });
                }"""))
                track = slider.bounding_box()
                slider.tap(position={"x": int(track["width"] * 0.62), "y": 12})
                self.assertTrue(10 < float(slider.input_value()) < 13)
                self.assertFalse(page.evaluate("voiceEvents.length"))
                row.locator(".chat-audio-button").tap()
                if self.browser.browser_type.name == "chromium":
                    session = page.context.new_cdp_session(page)
                    try:
                        for kind, fraction in [("touchStart", 0.62), ("touchMove", 0.42),
                                               ("touchMove", 0.22), ("touchEnd", 0)]:
                            session.send("Input.dispatchTouchEvent", {
                                "type": kind,
                                "touchPoints": [] if kind == "touchEnd" else [{
                                    "x": round(track["x"] + track["width"] * fraction),
                                    "y": round(track["y"] + 12),
                                }],
                            })
                    finally:
                        session.detach()
                else:
                    slider.tap(position={"x": int(track["width"] * 0.22), "y": 12})
                self.assertTrue(1 < page.evaluate("transport().currentTime") < 5)
                self.assertEqual(row.get_attribute("data-playback"), "playing")
                self.assertFalse(page.locator(".is-actions-open").count())
                self.assertEqual(page.evaluate("voiceEvents"), ["play:voice-1"])
                page.close()

    @staticmethod
    def prepare_archive_voice(page):
        page.evaluate("""() => {
          const item = voice();
          item.msgKey = "9024eb0e-4951-45b9-a363-52913b5ea161";
          item.media.url = "https://xbly.test/sample/unplayable.aac";
          item.media.duration = 8;
          refreshChatLog();
        }""")

    def test_voice_chat_archive_recovery_is_once_per_play_and_releases_private_blob(self):
        page = self.open_voice_chat()
        requests = []

        def serve(route):
            requests.append(route.request.post_data_json)
            route.fulfill(status=200, body=b"test-only", content_type="audio/mpeg")

        page.route("**/api/media/voice/playback", serve)
        self.prepare_archive_voice(page)
        page.evaluate("""() => {
          const revoke = URL.revokeObjectURL.bind(URL);
          window.released = [];
          URL.revokeObjectURL = url => { released.push(url); revoke(url); };
        }""")
        first = page.locator(".chat-audio").first
        first.locator(".chat-audio-button").tap()
        self.assertEqual(requests, [])
        page.evaluate("""() => {
          advance('timeupdate', {currentTime: 3.15});
          advance('error', {error: {code: 4}});
        }""")
        page.wait_for_function("transport()?.src.startsWith('blob:')")
        source = page.evaluate("transport().src")
        self.assertAlmostEqual(page.evaluate("transport().currentTime"), 3.15)
        self.assertEqual(requests, [{
            "account": "88001", "peer": "88002", "message_id": "9024eb0e-4951-45b9-a363-52913b5ea161",
        }])
        page.evaluate("refreshChatLog()")
        self.assertFalse(page.evaluate("transport().paused"))
        self.assertFalse(page.evaluate("JSON.stringify(localStorage).includes(transport().src)"))
        page.evaluate("advance('error', {error: {code: 3}})")
        self.assertIn(source, page.evaluate("released"))
        self.assertEqual(first.get_attribute("data-playback"), "failed")
        self.assertEqual(len(requests), 1)

    def test_voice_chat_stuck_source_uses_one_compat_read_cancel_cannot_start_it(self):
        page = self.open_voice_chat()
        held = []
        page.route("**/api/media/voice/playback", lambda route: held.append(route))
        self.prepare_archive_voice(page)
        page.clock.install()
        page.evaluate("window.deferPlayback = true")
        first = page.locator(".chat-audio-button").first
        first.click()
        page.clock.fast_forward(6500)
        self.wait_for_held(page, held)
        self.assertTrue(first.locator(".chat-audio-unplayed").count())
        first.click()
        held[0].fulfill(body=b"late", content_type="audio/mpeg")
        page.evaluate("settlePlayback()")
        page.clock.fast_forward(24000)
        self.assertEqual(page.evaluate("voiceEvents"), ["play:voice-1", "pause:voice-1"])
        self.assertEqual(len(held), 1)
        self.assertFalse(page.locator("audio[data-voice-transport]").count())
        self.assertTrue(first.locator(".chat-audio-unplayed").count())

    def test_chat_history_media_waits_for_play_intent(self):
        media_requests = []
        page = self.open_page()
        page.locator(".conversation-card").first.click()
        page.wait_for_function("() => S.imMessageLoadedPeers.has('88002')")

        def intercept_media(route):
            media_requests.append(route.request.url)
            route.fulfill(status=404, body="")

        page.route("**/sample/*", intercept_media)
        page.evaluate("""() => {
          const play = HTMLMediaElement.prototype.play;
          window.playRequests = [];
          HTMLMediaElement.prototype.play = function (...args) {
            playRequests.push(this.src);
            return play.apply(this, args);
          };
          S.imMessages = Array.from({length: 16}, (_, i) => ({
            id: "media-" + i, type: "other", source: "jd_chat", peer: "88002",
            kind: i % 2 ? "audio" : "video", timestamp: Date.now() - 30000 + i * 1000,
            media: {duration: 3, url: "https://xbly.test/sample/" + i + (i % 2 ? ".m4a" : ".mp4")}
          }));
          refreshChatLog({forceBottom: true});
        }""")
        self.assertEqual(page.locator("#im-log video[preload=none]").count(), 8)
        self.assertEqual(page.locator("#im-log .chat-audio").count(), 8)
        self.assertFalse(page.locator("audio[data-voice-transport], #im-log audio").count())
        page.wait_for_timeout(250)
        self.assertEqual(media_requests, [])
        self.assertEqual(page.evaluate("playRequests"), [])
        button = page.locator("#im-log .chat-audio-button").last
        if self.browser.browser_type.name == "chromium":
            with page.expect_request("**/sample/15.m4a"):
                button.click()
        else:
            # WebKit's native media pipeline does not always expose a
            # network request through Playwright. Verify the actual play call.
            button.click()
        self.assertEqual(page.evaluate("playRequests[0]"), "https://xbly.test/sample/15.m4a")
        self.assertTrue(all(url.endswith("/15.m4a") for url in media_requests))

    def test_profile_and_contacts_do_not_wait_for_visit_and_application_counters(self):
        visits, counters = [], []

        def intercept(request, url):
            if url.path == "/api/social/visit":
                visits.append(request)
                return True
            if url.path == "/api/social/friend-apply" and parse_qs(url.query).get("summary") == ["1"]:
                counters.append(request)
                return True
            if url.path == "/api/social/friends":
                request.fulfill(json={"ok": True, "items": [{"id": "88002", "nickname": NAME}]})
                return True

        page = self.open_page(route="social?tab=friends", intercept=intercept)
        page.locator("#friend-filter").wait_for()
        self.wait_for_held(page, counters)
        page.locator("#social-tab-panel").get_by_text(NAME, exact=True).first.wait_for()
        counters[0].fulfill(json={"ok": True, "count": 3, "has_more": False})
        page.locator('.relationship-tabs [data-tab="apply"]').filter(has_text="好友申请 3").wait_for()
        page.evaluate("() => { void openProfile('88002'); }")
        self.wait_for_held(page, visits)
        page.locator("#profile-dialog-body").get_by_text(NAME, exact=True).first.wait_for()
        self.assertEqual(visits[0].request.post_data_json["uid"], "88002")
        visits[0].fulfill(status=503, json={"ok": False})
        page.evaluate("() => { void openProfile('88003'); }")
        page.locator("#profile-dialog-body").get_by_text("返回的用户资料不匹配", exact=False).wait_for()
        self.assertEqual(len(visits), 1)
        self.assertFalse(page.evaluate("S.conversationProfilesByUid.has('88003')"))

    def test_moment_clip_local_selection_requires_explicit_check_if_codec_cannot_preview(self):
        import shutil
        import subprocess
        import tempfile
        if not shutil.which("ffmpeg"):
            self.skipTest("video fixture needs ffmpeg")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "example.mp4"
            subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                "-i", "color=c=skyblue:s=160x256:r=10:d=2", "-threads", "1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
            ], check=True, timeout=10)
            video = {"name": "private-original.mp4", "mimeType": "video/mp4", "buffer": path.read_bytes()}
        requests = []

        def intercept(r, url):
            if url.path.startswith("/api/moments/publish"):
                requests.append((url.path, r.request.post_data_buffer))
                r.fulfill(json={"ok": True, "outcome": "review", "submitted": True})
                return True
            return False

        page = self.open_page(390, 844, route="moments", intercept=intercept)
        page.locator("details.moment-compose > summary").tap()
        form = page.locator('form[data-form="moment-publish"]')
        form.locator("textarea").fill("新视频")
        with page.expect_file_chooser() as chooser:
            form.get_by_role("button", name="视频", exact=True).tap()
        chooser.value.set_files(video)
        submit = form.get_by_role("button", name="公开发布")
        submit.wait_for(timeout=15000)
        self.assertTrue(form.locator("[data-pick-moment=image]").is_disabled())
        check = form.get_by_role("checkbox", name="我已核对视频")
        if check.is_visible():
            self.assertTrue(submit.is_disabled())
            self.assertIn("private-original.mp4", form.inner_text())
            check.tap()
        else:
            player = form.locator(".moment-compose-preview-item video")
            self.assertTrue(player.is_visible())
            self.assertTrue(player.get_attribute("src").startswith("blob:"))
            self.assertFalse(player.evaluate("el => el.autoplay"))
        self.assertTrue(submit.is_enabled())
        self.assertFalse(requests)
        submit.tap()
        form.wait_for(state="hidden")
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0][0], "/api/moments/publish-media")
        self.assertNotIn(b"private-original", requests[0][1])
        self.assertIn(b"video", requests[0][1])
        self.assertIsNone(page.evaluate("S.momentAttachments"))

    def test_moment_photos_public_only_local_preview_and_single_review_submission(self):
        sent = []

        def intercept(r, url):
            if not url.path.startswith("/api/moments/publish"):
                return False
            sent.append(r)
            return True

        page = self.open_page(320, 568, route="moments", intercept=intercept, init_script="""
            window.revokedDraftUrls = [];
            const revoke = URL.revokeObjectURL.bind(URL);
            URL.revokeObjectURL = url => { window.revokedDraftUrls.push(url); revoke(url); };
        """)
        summary = page.locator("details.moment-compose > summary")
        summary.tap()
        form = page.locator('form[data-form="moment-publish"]')
        text = form.locator("textarea")
        text.fill("阳光落在水面上")
        visibility = form.locator("[name=visibility_scope]")
        photo = form.get_by_role("button", name="照片", exact=True)
        video = form.get_by_role("button", name="视频", exact=True)
        submit = form.locator("button[type=submit]")
        with page.expect_file_chooser() as chooser:
            photo.tap()
        chooser.value.set_files(self.portrait_fixture())
        preview = form.locator(".moment-compose-preview-item img")
        preview.wait_for()
        local_url = preview.get_attribute("src")
        self.assertTrue(local_url.startswith("blob:"))
        self.assertTrue(video.is_disabled())
        self.assertEqual(submit.inner_text(), "公开发布")
        self.assertFalse(sent)
        form.locator("[name=comment_mode]").select_option("private")
        visibility.select_option(label="仅好友可见")
        self.assertTrue(submit.is_disabled())
        self.assertIn("移除附件", form.locator("[data-moment-media-note]").inner_text())
        self.assertTrue(photo.is_disabled())
        self.assertFalse(sent)
        page.evaluate("go('me')")
        page.locator(".profile-summary-card").wait_for()
        page.evaluate("() => { clearMomentCache(); go('moments'); }")
        summary.wait_for()
        if not form.is_visible():
            summary.tap()
        preview.wait_for()
        self.assertEqual(preview.get_attribute("src"), local_url)
        self.assertEqual(visibility.input_value(), "仅好友可见")
        self.assertTrue(submit.is_disabled())
        self.assertFalse(page.evaluate("""url => JSON.stringify([localStorage, sessionStorage]).includes(url)""", local_url))
        visibility.select_option(label="公开")
        for percent in (100, 160, 200):
            page.evaluate("size => document.documentElement.style.fontSize = size + '%'", percent)
            self.assertTrue(form.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), percent)
        page.evaluate("document.documentElement.style.fontSize = ''")
        text.press("Control+Enter")
        self.assertFalse(sent)
        submit.evaluate("button => {button.click(); button.click()}")
        self.wait_for_held(page, sent)
        self.assertTrue(submit.is_disabled())
        self.assertTrue(form.locator("[data-action=remove-moment-attachment]").is_disabled())
        self.assertEqual(len(sent), 1)
        request = sent[0].request
        self.assertEqual(urlsplit(request.url).path, "/api/moments/publish-media")
        payload = request.post_data_buffer
        self.assertNotIn(b"private-name", payload)
        self.assertNotIn(b"media_asset_ids", payload)
        for field in [b"confirm_public", b"yes", b"private", b"image", "阳光落在水面上".encode()]:
            self.assertIn(field, payload)
        sent[0].fulfill(json={"ok": True, "outcome": "review", "submitted": True})
        form.wait_for(state="hidden")
        self.assertTrue(page.evaluate("url => window.revokedDraftUrls.includes(url)", local_url))
        self.assertIsNone(page.evaluate("S.momentAttachments"))
        self.assertIsNone(page.evaluate("S.momentDraft"))
        summary.tap()
        self.assertEqual(text.input_value(), "")
        self.assertEqual(preview.count(), 0)

    def test_moment_ambiguous_media_submission_is_read_only_until_draft_discarded(self):
        attempts = []

        def intercept(r, url):
            if url.path != "/api/moments/publish-media":
                return False
            attempts.append(url.path)
            if len(attempts) == 1:
                r.fulfill(status=503, json={"ok": False, "outcome": "not_submitted", "error": "没有发布动态"})
            else:
                r.fulfill(status=202, json={"ok": False, "outcome": "unknown"})
            return True

        page = self.open_page(1280, 760, route="moments", mobile=False, intercept=intercept)
        summary = page.locator("details.moment-compose > summary")
        summary.click()
        form = page.locator('form[data-form="moment-publish"]')
        form.locator("textarea").fill("明天见")
        files = form.locator('[data-moment-media="image"]')
        files.set_input_files(self.portrait_fixture())
        submit = form.get_by_role("button", name="公开发布")
        submit.click()
        page.wait_for_function("() => !S.momentPublishing")
        self.assertTrue(submit.is_enabled())
        submit.click()
        check = form.get_by_role("button", name="查看我的动态")
        check.wait_for()
        self.assertTrue(submit.is_disabled())
        self.assertTrue(form.locator("textarea").is_disabled())
        form.evaluate("el => el.requestSubmit()")
        check.click()
        page.locator("#community-title").get_by_text("我的动态").or_(page.get_by_text("我的动态", exact=True)).first.wait_for()
        self.assertEqual(len(attempts), 2)
        if not form.is_visible():
            summary.click()
        self.assertTrue(submit.is_disabled())
        clear = form.locator("[data-action=clear-moment-draft]")
        clear.click()
        clear.click()
        self.assertTrue(form.locator("textarea").is_enabled())
        self.assertIsNone(page.evaluate("S.momentAttachments"))
        self.assertFalse(page.evaluate("S.momentNeedsCheck"))

    def test_expired_lazy_attachment_module_preserves_the_draft_and_suggests_refresh(self):
        page = self.open_page(360, 640, route="moments")
        requests = []

        def expired(route):
            requests.append(route.request.url)
            route.fulfill(status=410, headers={"Cache-Control": "no-store"}, body="asset version expired")

        page.route("**/static/moment-attachments.js?*", expired)
        page.locator("details.moment-compose > summary").tap()
        form = page.locator('form[data-form="moment-publish"]')
        form.locator("textarea").fill("保留这份草稿")
        form.locator('[data-moment-media="image"]').set_input_files(self.portrait_fixture())
        page.get_by_text("预览加载失败，请刷新后重试", exact=True).first.wait_for()
        self.assertEqual(len(requests), 1)
        self.assertEqual(form.locator("textarea").input_value(), "保留这份草稿")
        self.assertEqual(page.evaluate("Boolean(S.momentAttachments)"), False)

    def test_moment_attachment_removal_unblocks_text_and_logout_discards_preview(self):
        page = self.open_page(360, 640, route="moments")
        page.locator("details.moment-compose > summary").tap()
        form = page.locator('form[data-form="moment-publish"]')
        form.locator("textarea").fill("保留文字")
        files = form.locator('[data-moment-media="image"]')
        files.set_input_files(self.portrait_fixture())
        remove = form.get_by_role("button", name="移除照片 1")
        remove.wait_for()
        scope = form.locator("[name=visibility_scope]")
        scope.select_option(label="仅自己可见")
        remove.tap()
        self.assertEqual(form.locator("textarea").input_value(), "保留文字")
        self.assertTrue(form.get_by_role("button", name="发布", exact=True).is_enabled())
        self.assertTrue(form.locator("[data-pick-moment=image]").is_disabled())
        self.assertFalse(page.evaluate("Boolean(S.momentAttachments)"))
        scope.select_option(label="公开")
        files.set_input_files(self.portrait_fixture())
        remove.wait_for()
        self.assertEqual(page.evaluate("S.momentAttachments.count"), 1)
        page.evaluate("() => logout({ notifyServer: false })")
        self.assertIsNone(page.evaluate("S.momentAttachments"))
        self.assertIsNone(page.evaluate("S.momentDraft"))

    def test_ambiguous_text_publication_keeps_draft_and_prevents_resubmission(self):
        writes = []

        def intercept(route, url):
            if url.path == "/api/moments/publish":
                writes.append(route.request.post_data_json)
                route.fulfill(status=503, json={"ok": False})
                return True

        page = self.open_page(375, 667, route="moments", intercept=intercept)
        page.locator("details.moment-compose > summary").click()
        form = page.locator('form[data-form="moment-publish"]')
        form.locator("textarea").fill("待核对的文字")
        form.locator("[name=visibility_scope]").select_option(label="仅自己可见")
        form.evaluate("form => form.requestSubmit()")
        page.wait_for_function("() => S.momentNeedsCheck && !S.momentPublishing")
        self.assertEqual(form.locator("textarea").input_value(), "待核对的文字")
        self.assertEqual(form.locator("[name=visibility_scope]").input_value(), "仅自己可见")
        self.assertTrue(form.locator("[type=submit]").is_disabled())
        self.assertTrue(form.locator("[data-action=check-moment-publish]").is_visible())
        form.evaluate("form => form.requestSubmit()")
        self.assertEqual(len(writes), 1)

    def test_moment_draft_keeps_visibility_and_late_publish_cannot_take_over_navigation(self):
        held = []

        def intercept(request, url):
            if url.path == "/api/moments/publish":
                held.append(request)
                return True

        page = self.open_page(320, 568, route="moments", intercept=intercept)
        form = page.locator('form[data-form="moment-publish"]')
        summary = page.locator("details.moment-compose > summary")
        text = form.locator("textarea")
        topic = form.locator("input[name=topic]")
        scope = form.locator("select[name=visibility_scope]")
        privacy = form.locator("select[name=comment_mode]")
        submit = form.locator("button[type=submit]")

        def open_editor():
            summary.wait_for()
            if not form.is_visible():
                summary.click()
            form.wait_for()

        # A delayed toggle frame must not redirect topic input to the post body.
        summary.wait_for()
        focused = summary.evaluate("""async el => {
            el.click();
            const topic = el.parentElement.querySelector('input[name=topic]');
            topic.focus();
            await new Promise(resolve => el.parentElement.addEventListener(
                'toggle', () => requestAnimationFrame(resolve), {once: true}
            ));
            return document.activeElement === topic;
        }""")
        self.assertTrue(focused)
        page.wait_for_function("""() => document.querySelector('.moment-compose button[type=submit]')
            .getBoundingClientRect().bottom <= document.querySelector('.bottom-nav').getBoundingClientRect().top""")
        text.fill("不应落盘的动态草稿")
        topic.fill("假期")
        scope.select_option(label="仅自己可见")
        privacy.select_option("private")
        page.evaluate("go('me')")
        page.locator(".profile-summary-card").wait_for()
        page.evaluate("() => { clearMomentCache(); go('moments'); }")
        open_editor()
        self.assertEqual(text.input_value(), "不应落盘的动态草稿")
        self.assertEqual(topic.input_value(), "假期")
        self.assertEqual(scope.input_value(), "仅自己可见")
        self.assertEqual(privacy.input_value(), "private")
        self.assertFalse(page.evaluate("""() => JSON.stringify([localStorage,sessionStorage])
            .includes("不应落盘的动态草稿")"""))
        form.evaluate("el => { el.requestSubmit(); el.requestSubmit(); }")
        self.wait_for_held(page, held)
        self.assertTrue(text.is_disabled())
        self.assertTrue(scope.is_disabled())
        self.assertTrue(submit.is_disabled())
        self.assertEqual(held[0].request.post_data_json, {
            "text": "不应落盘的动态草稿", "topic": "假期", "plate": "动态",
            "visibility_scope": "仅自己可见", "comment_forbid": False, "hide_comment": True,
        })
        held[0].fulfill(status=409, json={"ok": False, "outcome": "not_submitted"})
        page.wait_for_function("() => !S.momentPublishing")
        self.assertEqual(scope.input_value(), "仅自己可见")
        self.assertEqual(text.input_value(), "不应落盘的动态草稿")
        self.assertTrue(submit.is_enabled())
        self.assertEqual(len(held), 1)
        submit.click()
        self.wait_for_held(page, held, 2)
        page.evaluate("go('me')")
        page.locator(".profile-summary-card").wait_for()
        held[1].fulfill(json={"ok": True, "outcome": "review"})
        page.wait_for_function("() => !S.momentPublishing && !S.momentDraft")
        self.assertEqual(page.evaluate("S.route"), "me")
        page.evaluate("go('moments')")
        open_editor()
        self.assertEqual(text.input_value(), "")
        self.assertEqual(scope.input_value(), "公开")
        self.assertEqual(privacy.input_value(), "open")
        self.assertTrue(submit.is_disabled())
        text.fill("未提交的另一条动态")
        self.assertTrue(submit.is_enabled())
        page.evaluate("() => logout({ notifyServer: false })")
        self.assertIsNone(page.evaluate("S.momentDraft"))

    def test_long_profile_is_readable_and_does_not_push_counts_below_mobile_navigation(self):
        def intercept(request, url):
            if url.path == "/api/profile/me":
                request.fulfill(json={"ok": True, "user": {
                    "nickname": "很长的个人昵称" * 4, "uid": "88001", "signature": "一个很长的签名" * 36,
                }})
                return True

        page = self.open_page(320, 568, route="me", intercept=intercept)
        toggle = page.locator("#profile-signature-toggle")
        toggle.wait_for()
        signature = page.locator("#profile-signature-text")
        initial = signature.bounding_box()["height"]
        self.assertLess(initial, 90)
        self.assertTrue(page.evaluate("""() => document.querySelector('.profile-stats')
            .getBoundingClientRect().bottom < document.querySelector('.bottom-nav').getBoundingClientRect().top"""))
        toggle.click()
        self.assertEqual(toggle.get_attribute("aria-expanded"), "true")
        self.assertGreater(signature.bounding_box()["height"], initial)
        toggle.click()
        self.assertEqual(signature.bounding_box()["height"], initial)
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")

    def test_moment_composer_does_not_wait_for_feed_or_disappear_on_error(self):
        held = []

        def intercept(request, url):
            if url.path == "/api/moments/posts":
                held.append(request)
                return True

        page = self.open_page(route="moments", intercept=intercept)
        self.wait_for_held(page, held)
        page.locator("details.moment-compose > summary").click()
        editor = page.locator('form[data-form="moment-publish"] textarea')
        editor.fill("动态列表慢时也能编辑")
        held[0].fulfill(status=503, json={"ok": False, "error": "暂时不可用"})
        retry = page.locator('#moments-tab-panel .error-state [data-action="refresh-route"]')
        retry.wait_for()
        self.assertEqual(editor.input_value(), "动态列表慢时也能编辑")
        retry.click()
        self.wait_for_held(page, held, 2)
        page.locator('.moment-tabs button[data-tab="最新"]').click()
        self.wait_for_held(page, held, 3)
        self.assertEqual(parse_qs(urlsplit(held[2].request.url).query)["tab"], ["最新"])
        held[2].fulfill(json={"ok": True, "items": [{"id": "55", "text": "新列表"}], "has_more": False})
        held[1].fulfill(json={"ok": True, "items": [{"id": "44", "text": "旧列表"}], "has_more": False})
        page.locator('#moment-feed [data-post-id="55"]').wait_for()
        self.assertEqual(page.locator('#moment-feed [data-post-id="44"]').count(), 0)
        self.assertEqual(editor.input_value(), "动态列表慢时也能编辑")
        self.assertEqual(len(held), 3)

    def test_live_replay_below_summary_never_acknowledges_unseen_messages(self):
        receipts = []

        def intercept(request, url):
            if url.path == "/api/im/read":
                receipts.append(request.request.post_data_json)
            if url.path == "/api/im/messages":
                request.fulfill(json={"ok": True, "items": [{
                    "peer": "88002", "from": "88002", "to": "88001", "id": "jd-50",
                    "sequence": 50, "text": "起点", "timestamp": int(time.time()) - 2,
                    "source": "jd_chat", "provider": "jd-chat",
                }]})
                return True

        page = self.open_page(intercept=intercept)
        page.locator(".conversation-card").first.click()
        page.locator("#im-log").get_by_text("起点", exact=True).wait_for()
        page.wait_for_function("() => !S.imMessageLoadingPeers.size && isVisibleActiveConversation('88002')")
        page.evaluate("""() => {
          Object.assign(activeConversation(), {
            provider: 'jd-chat', source:'jd_chat', unread_authoritative: true,
            jd_unread_authoritative:true, unread_count:1, unread:1, activity_sequence:55,
          });
          window.replay = sequence => ({
            peer:'88002',from:'88002',to:'88001',sequence,id:'jd-'+sequence,
            timestamp:Date.now(),text:'实时消息 '+sequence,type:'text',source:'jd_chat',provider:'jd-chat'
          });
          applyJdLiveMessages([replay(51), replay(51)]);
        }""")
        self.assertEqual(page.locator('#im-log [data-message-id="jd-51"].chat-message-row').count(), 1)
        self.assertEqual(page.evaluate("conversationUnreadCount(activeConversation())"), 1)
        self.assertFalse(page.evaluate("S.conversationReadReportTimers.has('88002')"))
        self.assertLess(page.evaluate("S.readConversationSequences.get('88002') || 0"), 55)
        self.assertEqual(receipts, [])
        with page.expect_response("**/api/im/read"):
            page.evaluate("() => applyJdLiveMessages([replay(52),replay(53),replay(54),replay(55)])")
        self.assertEqual([row["read_sequence"] for row in receipts], [55])
        self.assertEqual(page.evaluate("conversationUnreadCount(activeConversation())"), 0)
        self.assertEqual(page.locator("#im-log .chat-message-row").count(), 6)

    def test_tim_revocation_requires_one_unambiguous_message_across_cached_and_loaded_rows(self):
        page = self.open_page()
        page.locator(".conversation-card").first.wait_for()
        result = page.evaluate("""() => {
          const me = '88001', peer = '88002';
          const raw = (id, sequence, revoked = false) => ({source:'tim', provider:'tim', from:peer, to:me,
            timestamp:1800000000000, message_type:'text', id, sequence, revoked, text:revoked ? '' : id});
          const entry = (...args) => timMessageEntry(raw(...args), peer, me);
          const sdk = n => '14411524451535792'+n+'-1784548811-44783465';
          const history = '2000110001_44783465_1784548811';
          const surviving = rows => rows.filter(row => !row.revoked).map(row => row.text).sort();
          const check = (mode, first, second, recall) => {
            S.imMessages = [];
            S.imPendingRevocations.clear();
            S.imMessageLoadedPeers.add(peer);
            const rows = [entry(...first), entry(...second)];
            const control = entry(...recall, true);
            if (mode === 'live') {
              S.imMessages = rows;
              applyMessageRevokedEvent({data: [raw(...recall, true)]}, me);
            } else if (mode === 'batch') {
              mergePeerMessages(peer, [...rows, control]);
            } else if (mode === 'first') {
              mergePeerMessages(peer, [control, ...rows]);
            } else {
              if (mode === 'split') S.imMessages = [rows.pop()];
              queuePendingMessageRevocation(control);
              const loaded = mergePendingMessageRevocations(peer, rows, {keepMissing:true});
              return surviving([...S.imMessages, ...loaded]);
            }
            return surviving(S.imMessages);
          };
          const snapshots = {};
          for (const mode of ['live', 'batch', 'first', 'pending', 'split']) {
            snapshots[mode] = [
              check(mode, ['alpha','31'], ['bravo','31'], ['31','31']),
              check(mode, ['31','99'], ['bravo','31'], ['31','31']),
              check(mode, [sdk(0),'2000110000'], [sdk(1),'2000110001'], [history,'2000110001']),
              check(mode, [sdk(0),''], [sdk(1),''], [history,'2000110001']),
              check(mode, ['alpha','31'], ['bravo','31'], ['bravo','31']),
            ];
          }
          return snapshots;
        }""")
        sdk = [f"14411524451535792{n}-1784548811-44783465" for n in range(2)]
        for mode, rows in result.items():
            with self.subTest(mode=mode):
                self.assertEqual(rows, [["alpha", "bravo"], ["31"], sdk[:1], sdk, ["alpha"]])

    def test_tim_identical_stamp_only_bridges_different_wire_formats(self):
        page = self.open_page()
        page.locator(".conversation-card").first.wait_for()
        result = page.evaluate("""() => {
          const peer = '88002';
          const sdk = '144115244515357923-1784548811-44783465';
          const history = '2000110001_44783465_1784548811';
          const archived = {source:'archive', provider:'tim', message_provider:'tim', id:'tim-c2c:derived',
            tim_sdk_id:sdk, tim_history_id:history, msg_key:history, message_random:'44783465'};
          const rows = [{id:sdk}, {id:history}, {id:'144115244515357924-1784548811-44783465'},
                        {id:'2000110002_44783465_1784548811'}];
          const snapshots = [];
          for (const order of [[archived,...rows], [...rows,archived], [rows[1], rows[0], ...rows.slice(2)]]) {
            S.imMessages = [];
            for (const raw of order) {
              const entry = timMessageEntry({source:'tim', provider:'tim', text:'hello', timestamp:1800000000000,
                message_type:'text', message_random:'44783465', from:peer, to:'88001', ...raw},peer,'88001');
              mergePeerMessages(peer,[entry]);
            }
            snapshots.push(S.imMessages.filter(row => row.peer === peer).length);
          }
          return snapshots;
        }""")
        self.assertEqual(result, [3, 3, 3])

    def test_duplicate_sequence_and_native_id_are_scoped_by_message_transport(self):
        page = self.open_page()
        page.locator(".conversation-card").first.wait_for()
        rows = page.evaluate("""() => {
          const peer = '88002';
          const message = {source:'archive', provider:'tim', id:'abcdefab-0000-4000-8000-000000000081',
            sequence:'99', text:'tim message',
            timestamp:1800000000000, from:peer, to:'88001', message_type:'text', message_provider:'tim'};
          const variants = [
            message, {...message, message_provider:'jd-chat', text:'jd message'},
            {...message, id:'other', text:'another TIM message'},
          ].map(row => timMessageEntry(row, peer, '88001'));
          S.imMessages = [];
          mergePeerMessages(peer, variants);
          mergePeerMessages(peer, variants.slice().reverse());
          return S.imMessages.filter(row => row.peer === peer).map(row => row.text).sort();
        }""")
        self.assertEqual(rows, ["another TIM message", "jd message", "tim message"])

    def test_history_aliases_cover_legacy_projections_without_quadratic_scans(self):
        page = self.open_page()
        page.locator(".conversation-card").first.wait_for()
        result = page.evaluate("""() => {
          const base = {peer:'88002',direction:'in',kind:'text',text:'相同文本',
                        source:'jd_chat', provider:'jd-chat', timestamp:1800000004900};
          const inputs = [
            {...base, id:'provider', sequence:91, media:{url:'https://xbly.test/a'}},
            {...base, source:'archive', direction:'', id:'old', timestamp:base.timestamp+15000},
            {...base, source:'archive', id:'over-window', timestamp:base.timestamp+15001},
            {...base, source:'archive', id:'out', direction:'out'},
            {...base, id:'jd-92', sequence:92, timestamp:base.timestamp+950},
            {...base, id:'jd-98', sequence:98, timestamp:base.timestamp+950},
            {...base, id:'image', kind:'image',media:{uuid:'a'}},
            {...base, id:'image2', kind:'image',media:{uuid:'a'}, source:'archive'},
            {...base, id:'local-1', source:'local', delivery:'pending',clientMessageId:'client'},
            {...base, id:'remote-1',text:'另一条',clientMessageId:'client'},
            {...base, id:'with-seq',sequence:723,source:'http',text:'不同投影'},
            {...base, id:'723',source:'archive',text:'不同内容'},
            {...base, id:'old-random',messageRandom:'444',timestamp:0},
            {...base, id:'new-random',messageRandom:'444'},
            {...base, canonicalMessageId:'a',id:'same-key'},
            {...base, canonicalMessageId:'b',id:'same-key'},
          ];
          const mismatch = [];
          for (const left of inputs) {
            const index = new Map(), order = new Map(), aliases = new Map();
            const key = messageIdentityKey(left);
            addIndexedMessage(index, aliases, order, key, left);
            const rows = new Map([[key,left]]);
            for (const right of inputs) {
              const indexed = !!findIndexedMessage(index, rows, order, right, messageIdentityKey(right));
              if (indexed !== messagesReferToSameMessage(left,right)) mismatch.push([left.id,right.id]);
            }
          }
          const original = messagesReferToSameMessage;
          let comparisons = 0;
          messagesReferToSameMessage = (a,b) => { comparisons++; return original(a,b); };
          S.imMessages = [];
          const rows = Array.from({length:2000}, (_,i)=>({
            ...base, id:'msg-'+i, sequence:10001+i, text:'第 '+i+' 条', timestamp:1800000000000+i*2500
          }));
          const start = performance.now();
          mergePeerMessages('88002', rows);
          const mergeMs = performance.now()-start;
          messagesReferToSameMessage = original;
          const sorted = peerChatMessageEntries('88002');
          return {mismatch, comparisons, count:sorted.length, first:sorted[0].sequence,
                  last:sorted.at(-1).sequence, mergeMs};
        }""")
        self.assertEqual(result["mismatch"], [])
        self.assertEqual((result["count"], result["first"], result["last"]), (2000, 10001, 12000))
        # Count comparisons instead of assuming a particular machine's CPU speed.
        self.assertLess(result["comparisons"], 4 * result["count"])

    def test_live_burst_merges_once_and_retains_active_chat_and_pending_sends(self):
        page = self.open_page()
        page.locator(".conversation-card").first.click()
        page.wait_for_function("() => S.imMessageLoadedPeers.has('88002') && S.messagePolicyReady")
        result = page.evaluate("""() => {
          const peer = '88099';
          const activeIds = peerChatMessageEntries('88002').map(e=>e.id);
          const activeRow = document.querySelector('#im-log .chat-message-row');
          const messages = Array.from({length:1984}, (_,i)=>({
            peer, id:'b-'+i, sequence:i+1, timestamp:1800000000000+i*1000, kind:'text',
            direction:'in',source:'jd_chat',provider:'jd-chat',text:'缓存 '+i
          }));
          S.imMessages.push({peer, id:'pending',type:'mine',text:'未确认',delivery:'pending'}, ...messages);
          S.imMessageLoadedPeers.add(peer);
          S.imArchiveLoadedPeers.add(peer);
          S.imMessageHistoryExhaustedPeers.add(peer);
          S.imMessageArchiveCursors.set(peer,'old-cursor');
          const rows = Array.from({length:50}, (_,i)=>({
            from:peer,to:'88001',sequence:i+1985,id:'live-'+i,text:'批量消息 '+i,
            type:'text',source:'jd_chat',provider:'jd-chat',timestamp:1800002000000+i*1000
          }));
          const original = mergePeerMessages;
          let merges = 0;
          mergePeerMessages = (...args) => { merges++; return original(...args); };
          applyJdLiveMessages(rows);
          const mergeCount = merges;
          applyJdLiveMessages(rows);
          mergePeerMessages = original;
          const conversation = S.conversations.find(c=>conversationPeer(c)===peer);
          return {
            mergeCount, unread:conversationUnreadCount(conversation), preview:conversation.last_message,
            activeRetained:activeRow.isConnected &&
              JSON.stringify(activeIds)===JSON.stringify(peerChatMessageEntries('88002').map(e=>e.id)),
            pending:S.imMessages.some(e=>e.id==='pending'), count:S.imMessages.length,
            staleFlags:S.imMessageLoadedPeers.has(peer) || S.imArchiveLoadedPeers.has(peer) ||
              S.imMessageHistoryExhaustedPeers.has(peer) || S.imMessageArchiveCursors.has(peer)
          };
        }""")
        self.assertEqual(result["mergeCount"], 1)
        self.assertEqual(result["unread"], 50)
        self.assertEqual(result["preview"], "批量消息 49")
        self.assertTrue(result["activeRetained"] and result["pending"])
        self.assertEqual(result["count"], 2000)
        self.assertFalse(result["staleFlags"])

    def test_chat_entry_respects_latest_choice_and_archive_ack_preserves_live_rows(self):
        held = []

        def intercept(request, url):
            if url.path == "/api/archive/messages":
                held.append(request)
                return True

        page = self.open_page(intercept=intercept)
        page.locator(".conversation-card").first.wait_for()
        page.evaluate("""() => {
          const original = ensurePrivateChatEntryPermission;
          ensurePrivateChatEntryPermission = (peer, origin) => peer === '88099'
            ? new Promise(resolve => { window.allowFirst = resolve; })
            : original(peer, origin);
          window.first = openPrivateConversation("88099", {chatOrigin:"conversation"});
        }""")
        page.locator(".conversation-card").first.click()
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        self.wait_for_held(page, held)
        self.assertFalse(page.evaluate("async () => { allowFirst(true); return await first; }"))
        self.assertEqual(page.evaluate("S.activePeer"), "88002")
        page.evaluate("() => {window.liveRow = document.querySelector('#im-log .chat-message-row');}")
        held[0].fulfill(json={"ok": True, "items": []})
        page.wait_for_function("() => !S.imMessageLoadingPeers.size")
        self.assertTrue(page.evaluate("liveRow.isConnected"))
        page.evaluate("""() => {
          window.another = openPrivateConversation("88099", {chatOrigin:"conversation"});
          go("me");
        }""")
        page.locator(".profile-summary-card").wait_for()
        self.assertFalse(page.evaluate("async () => { allowFirst(true); return await another; }"))
        self.assertEqual(page.evaluate("S.route"), "me")
        self.assertEqual(page.evaluate("S.activePeer"), "88002")

    def test_cross_tab_read_waits_for_confirmation_and_never_clears_a_newer_reply(self):
        receipts = []

        def intercept(request, url):
            if url.path == "/api/im/read":
                receipts.append(request)
                return True

        page = self.open_page(intercept=intercept)
        page.locator(".conversation-card").first.wait_for()
        page.evaluate("""() => {
          ensureMessageSyncChannel();
          window.observerTab = new BroadcastChannel("bbw-message-summary");
          window.reportedReads = [];
          observerTab.onmessage = ({data}) => {
            if (data.type === "read-watermark") reportedReads.push(data.sequence);
          };
          Object.assign(S.conversations[0], {unread_count:1, unread:1, timestamp:Date.now(),
            source:'jd_chat', provider:'jd-chat', activity_sequence:55, unread_authoritative:true});
          recalculateUnreadTotal();
          notifyIncomingMessage({peer:'88002', sequence:55, timestamp:Date.now(), preview:'最新回复'});
          window.otherRead = sequence => new Promise(resolve => {
            const channel = S.messageSyncChannel;
            const listener = ({data}) => {
              if (data.type !== 'read-watermark') return;
              channel.removeEventListener('message', listener);
              resolve();
            };
            channel.addEventListener('message', listener);
            observerTab.postMessage({type:'read-watermark', account:messageSyncAccountId(),
              peer:'88002', timestamp:Date.now()+5000, sequence});
          });
        }""")
        page.evaluate("otherRead(54)")
        self.assertEqual(page.title(), "(1) XBLY")
        self.assertTrue(page.locator("#message-notice").is_visible())
        self.assertFalse(page.evaluate("S.readConversationSequences.has('88002')"))
        page.evaluate("otherRead(55)")
        self.assertEqual(page.title(), "XBLY")
        self.assertFalse(page.locator("#message-notice").is_visible())
        page.locator(".conversation-card").first.click()
        page.wait_for_function("() => isVisibleActiveConversation('88002') && S.imMessageLoadedPeers.has('88002')")
        page.evaluate("""() => {
          const now = Date.now();
          applyJdLiveMessages([{peer:'88002',from:'88002',to:'88001',sequence:56,id:'jd-56',
            timestamp:now,text:'新回复',type:'text',source:'jd_chat',provider:'jd-chat'}]);
        }""")
        self.wait_for_held(page, receipts)
        self.assertEqual(receipts[0].request.post_data_json["read_sequence"], 56)
        self.assertEqual(page.evaluate("reportedReads"), [])
        receipts[0].fulfill(json={"ok": True})
        page.wait_for_function("() => reportedReads.length === 1")
        self.assertEqual(page.evaluate("reportedReads"), [56])
        page.evaluate("observerTab.close()")

    def test_logout_failure_survives_reload_and_waits_for_explicit_confirmation(self):
        attempts, reads = [], []

        def intercept(route, url):
            if url.path == "/api/me":
                reads.append(url.path)
            if url.path != "/api/auth/logout":
                return False
            attempts.append(url.path)
            if len(attempts) == 1:
                route.fulfill(status=503, json={"ok": False})
            elif len(attempts) == 2:
                route.abort()
            else:
                route.fulfill(status=401, json={"ok": False})
            return True

        page = self.open_page(route="settings", intercept=intercept)
        button = page.locator('[data-action="logout"]')
        button.click()
        button.click()
        retry = page.locator("#logout-retry:enabled")
        retry.wait_for()
        self.assertFalse(page.locator("#screen-app").is_visible())
        self.assertIn("尚未确认退出", page.locator("#login-message").inner_text())
        self.assertIsNone(page.evaluate("S.user"))
        page.set_viewport_size({"width": 320, "height": 568})
        page.evaluate("document.documentElement.style.fontSize='200%'")
        self.assertTrue(page.get_by_role("heading", name="退出账号").is_visible())
        self.assertFalse(page.locator("#login-submit").is_visible())
        self.assertTrue(retry.evaluate("e=>e.getBoundingClientRect().bottom <= innerHeight"))
        reads.clear()
        page.reload()
        retry.wait_for()
        self.assertEqual(reads, [])
        self.assertEqual(len(attempts), 1)
        retry.click()
        retry.wait_for()
        self.assertIn("尚未确认退出", page.locator("#login-message").inner_text())
        retry.click()
        page.locator("#logout-retry").wait_for(state="hidden")
        self.assertEqual(len(attempts), 3)
        self.assertEqual(page.locator("#login-message").inner_text(), "")
        self.assertFalse(page.locator("#login-credentials-step").evaluate("el => el.inert"))
        self.assertTrue(page.locator("#login-submit").is_visible())

    def test_sms_cooldown_uses_its_own_retry_after_limit(self):
        requests = []

        def intercept(route, url):
            if url.path == "/api/features":
                route.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
            elif url.path == "/api/auth/sms-send":
                requests.append(url.path)
                route.fulfill(status=429, headers={"Retry-After": "600"}, json={"ok": False, "error": "发送过于频繁"})
            else:
                return False
            return True

        page = self.open_page(375, 667, login=True, intercept=intercept)
        page.locator("[data-mode=sms]").tap()
        page.locator("#phone").fill("13800138000")
        page.locator("#sms-accept").check()
        page.locator("#send-sms").tap()
        button = page.locator("#send-sms").filter(has_text="秒后重试")
        button.wait_for()
        self.assertEqual(requests, ["/api/auth/sms-send"])
        self.assertGreaterEqual(int(button.inner_text().split()[0]), 595)
        self.assertTrue(button.is_disabled())

    def test_phone_registration_over_http_keeps_an_invite_failure_separate_from_the_sms_exchange(self):
        from apk_browser_flow import BrowserAccount
        from bbw_web import bff_server

        server = BrowserAccount()
        self.addCleanup(server.doCleanups)
        server.setUp(invite=True)
        self.addCleanup(self.assertEqual, server.errors, [])
        p = self.open_page(390, 844, account_port=server.port, intercept=server.intercept)
        p.get_by_role("tab", name="短信登录 / 注册").tap()
        p.locator("#phone").fill("13800138000")
        p.locator("#sms-accept").check()
        p.locator("#sms-code").fill("012345")
        p.locator("#login-submit").tap()
        gate = p.locator("#invite-code")
        gate.wait_for()
        db = server.state.persistence
        db.begin_pending_login.assert_called_once()
        self.assertEqual(db.begin_pending_login.call_args.kwargs["mode"], "sms")
        self.assertFalse(db.begin_pending_login.call_args.kwargs["password"])
        gate.fill("MOCKWRONG")
        p.locator("#login-submit").tap()
        p.get_by_text("邀请码暂不可用", exact=False).wait_for()
        self.assertFalse(p.evaluate("S.authenticated"))
        self.assertTrue(server.user.pending_until)
        session = bff_server.COOKIE_NAME
        before = {cookie["name"] for cookie in p.context.cookies()}
        self.assertNotIn(session, before)
        self.assertIn(session + "_pending_login", before)
        gate.fill("MOCKVALID")
        p.locator("#login-submit").tap()
        p.locator("#bottom-nav [data-route=me]").wait_for()
        self.assertTrue(p.evaluate("S.authenticated && S.route === 'msg'"))
        after = {cookie["name"] for cookie in p.context.cookies()}
        self.assertIn(session, after)
        self.assertNotIn(session + "_pending_login", after)
        self.assertFalse(server.user.pending_until)
        self.assertEqual(server.calls.count("/api/auth/invite"), 2)
        self.assertEqual(server.calls.count("/api/auth/sms-login"), 1)
        self.assertEqual(server.calls.count("/api/auth/sms-send"), 0)
        self.assertEqual(len(server.requests), 2)
        self.assertEqual(p.evaluate("S.user.uid"), "88001")
        self.assertEqual(db.finish_pending_login.call_count, 2)
        db.complete_login.assert_not_called()

    def test_phone_registration_to_profile_and_avatar_over_actual_http(self):
        from apk_browser_flow import BrowserAccount

        server = BrowserAccount()
        self.addCleanup(server.doCleanups)
        server.setUp()
        self.addCleanup(self.assertEqual, server.errors, [])
        p = self.open_page(375, 740, account_port=server.port, intercept=server.intercept)
        p.get_by_role("tab", name="短信登录 / 注册").tap()
        p.locator("#phone").fill("13800138000")
        p.locator("#sms-accept").check()
        p.locator("#send-sms").tap()
        p.get_by_text("验证码已发送", exact=False).wait_for()
        p.locator("#sms-code").fill("012345")
        p.locator("#login-submit").tap()
        p.locator("#bottom-nav [data-route=me]").wait_for()
        self.assertTrue(p.evaluate("S.authenticated && S.route === 'msg'"))
        self.assertEqual(p.evaluate("S.user.uid"), "88001")
        self.assertFalse(server.state.persistence.complete_login.call_args.kwargs["password_verified"])
        p.locator("#bottom-nav [data-route=me]").tap()
        p.locator(".profile-edit-button").tap()
        p.locator("#profile-signature").fill("下次见")
        p.locator('[data-form="profile-details"] [type="submit"]').tap()
        p.locator("#profile-editor").wait_for(state="hidden")
        p.locator("#profile-signature-text").filter(has_text="下次见").wait_for()
        sheet = self.choose_portrait(p)
        sheet.get_by_role("button", name="保存头像").click()
        sheet.wait_for(state="detached")
        # A fresh tab must recover the identity from its own HTTP cookie, not
        # the first page's state, dialog, or optimistic rendering.
        other = p.context.new_page()
        errors = []
        other.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])
        other.set_default_timeout(6000)
        other.goto(p.url)
        other.locator("#profile-signature-text").filter(has_text="下次见").wait_for()
        self.assertIn("example.jpg", other.evaluate("S.user.avatar"))
        self.assertEqual(other.evaluate("S.user.uid"), "88001")
        self.assertEqual(server.profile["signature"], "下次见")
        for path in ("auth/sms-send", "auth/sms-login", "profile/reset", "profile/avatar"):
            self.assertEqual(server.calls.count("/api/" + path), 1)
        self.assertGreaterEqual(server.calls.count("/api/profile/me"), 2)
        self.assertFalse(server.replies)
        server.store.login_password.assert_not_called()

    def test_phone_registration_requires_a_send_receipt_and_never_repeats_the_request(self):
        for acknowledged in (False, True):
            sent = []

            def intercept(r, url):
                if url.path == "/api/features":
                    r.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
                elif url.path == "/api/auth/sms-send":
                    sent.append(r.request.post_data_json)
                    r.fulfill(json={"ok": True, **({"sent": True} if acknowledged else {})})
                else:
                    return False
                return True

            page = self.open_page(320, 590, login=True, intercept=intercept)
            page.get_by_role("tab", name="短信登录 / 注册").tap()
            page.locator("#phone").fill("13800138000")
            page.locator("#sms-accept").check()
            page.locator("#send-sms").tap()
            label = "验证码已发送" if acknowledged else "发送结果待确认"
            page.locator("#sms-delivery").filter(has_text=label).wait_for()
            self.assertTrue(page.locator("#send-sms").is_disabled())
            self.assertTrue(page.locator("#sms-code").is_editable())
            self.assertEqual(len(sent), 1)
            self.assertNotIn("code", sent[0])
            self.assertNotIn("password", sent[0])
            page.close()

    def test_phone_registration_rejects_replayed_posts_and_incomplete_invite_receipts(self):
        posts = []

        def intercept(r, url):
            if url.path == "/api/features":
                r.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
                return True
            if not url.path.startswith("/api/auth/") or r.request.method != "POST":
                return False
            posts.append(url.path)
            if url.path == "/api/auth/sms-send":
                # Playwright's route.fulfill rejects synthetic 307s in WebKit.
                # Model a failed fetch and check the actual Request redirect policy.
                r.abort("failed")
            elif url.path == "/api/auth/sms-login":
                r.fulfill(status=202, json={"ok": True, "requires_invite": True})
            else:
                r.fulfill(json={"ok": True, "user": {"uid": "0", "logged_in": True}})
            return True

        page = self.open_page(375, 740, login=True, intercept=intercept, init_script="""
          window.loginRedirectModes = [];
          const sendRequest = window.fetch.bind(window);
          window.fetch = (url, init) => {
            if (String(url).startsWith("/api/auth/") && init?.method === "POST")
              loginRedirectModes.push(new Request(url, init).redirect);
            return sendRequest(url, init);
          };
        """)
        page.locator('[data-mode="sms"]').tap()
        page.locator("#phone").fill("13800138000")
        page.locator("#sms-accept").check()
        button = page.locator("#send-sms")
        code = page.locator("#sms-code")
        offset = """() => Math.abs(document.querySelector('#send-sms').getBoundingClientRect().top -
          document.querySelector('#sms-code').getBoundingClientRect().top)"""
        self.assertLessEqual(page.evaluate(offset), 1)
        button.tap()
        page.get_by_text("发送结果待确认", exact=False).wait_for()
        self.assertEqual(posts, ["/api/auth/sms-send"])
        self.assertLessEqual(page.evaluate(offset), 1)
        code.fill("012345")
        page.locator("#login-submit").tap()
        page.locator("#invite-code").fill("EXAMPLE")
        page.locator("#login-submit").tap()
        page.get_by_text("暂未确认登录状态", exact=False).wait_for()
        self.assertFalse(page.evaluate("S.authenticated"))
        self.assertEqual(page.locator("#invite-code").input_value(), "")
        self.assertEqual(posts, ["/api/auth/sms-send", "/api/auth/sms-login", "/api/auth/invite"])
        self.assertEqual(page.evaluate("window.loginRedirectModes"), ["error"] * 3)

    def test_phone_registration_is_explicit_and_keeps_invite_as_a_separate_step(self):
        writes = []
        held = []

        def intercept(r, url):
            if url.path == "/api/features":
                r.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
                return True
            if url.path.startswith("/api/auth/") and r.request.method == "POST":
                writes.append((url.path, r.request.post_data_json))
                if url.path == "/api/auth/sms-send":
                    r.fulfill(status=202, json={"ok": False, "pending": True})
                elif url.path == "/api/auth/sms-login":
                    held.append(r)
                elif url.path == "/api/auth/invite":
                    r.fulfill(json={"ok": True, "user": {"uid": "88001", "logged_in": True}})
                else:
                    r.fulfill(status=400, json={"ok": False})
                return True
            return False

        page = self.open_page(375, 740, login=True, intercept=intercept)
        page.get_by_role("tab", name="短信登录 / 注册").tap()
        page.locator("#phone").fill("13800138000")
        page.locator("#send-sms").tap()
        page.locator('#sms-accept[aria-invalid="true"]').wait_for()
        self.assertEqual(writes, [])
        self.assertEqual(page.locator("#sms-agreement a").count(), 2)
        page.locator("#sms-accept").check()
        page.locator("#send-sms").tap()
        page.get_by_text("发送结果待确认", exact=False).wait_for()
        self.assertTrue(page.locator("#send-sms").is_disabled())
        page.locator("#sms-code").fill("012345")
        page.locator("#login-submit").tap()
        self.wait_for_held(page, held)
        self.assertTrue(page.locator("#sms-accept").is_disabled())
        page.evaluate("document.querySelector('#login-form').requestSubmit()")
        held[0].fulfill(status=202, json={"ok": True, "requires_invite": True})
        page.locator("#invite-code").wait_for()
        self.assertFalse(page.evaluate("S.authenticated"))
        self.assertEqual(page.locator("#sms-code").input_value(), "")
        page.locator("#invite-code").fill("EXAMPLE")
        page.locator("#login-submit").tap()
        page.wait_for_function("S.authenticated && S.route === 'msg'")
        self.assertEqual([w[0] for w in writes], [
            "/api/auth/sms-send", "/api/auth/sms-login", "/api/auth/invite",
        ])
        self.assertEqual(writes[1][1], {
            "accept_terms": True, "phone": "13800138000", "code": "012345", "turnstile_token": "",
        })
        self.assertEqual(writes[2][1], {"invite_code": "EXAMPLE"})

    def test_phone_registration_existing_user_uses_verified_session_and_clears_stale_code(self):
        writes = []

        def intercept(r, url):
            if url.path == "/api/features":
                r.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
                return True
            if url.path.startswith("/api/auth/") and r.request.method == "POST":
                writes.append(url.path)
                r.fulfill(json={"ok": True, "user": {"uid": "88001", "logged_in": True}})
                return True
            return False

        page = self.open_page(1220, 840, login=True, mobile=False, intercept=intercept)
        page.locator('[data-mode="sms"]').click()
        page.locator("#phone").fill("13800138000")
        page.locator("#sms-code").fill("012345")
        page.locator("#phone").fill("13800138001")
        self.assertEqual(page.locator("#sms-code").input_value(), "")
        page.locator("#sms-code").fill("1234")
        page.locator("#sms-accept").check()
        page.locator("#login-submit").click()
        page.wait_for_function("S.authenticated && S.route === 'msg'")
        self.assertEqual(writes, ["/api/auth/sms-login"])
        self.assertEqual(page.locator("#sms-code").input_value(), "")

    def test_phone_registration_normalizes_only_digits_and_waits_for_one_explicit_request(self):
        checks, sends, logins = [], [], []

        def intercept(r, url):
            if url.path == "/api/features":
                r.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
            elif url.path == "/api/auth/security":
                checks.append(url.path)
                r.fulfill(json={"ok": True, "enabled": False})
            elif url.path == "/api/auth/sms-send":
                sends.append(r)
            elif url.path == "/api/auth/sms-login":
                logins.append(r)
            else:
                return False
            return True

        page = self.open_page(320, 568, login=True, intercept=intercept)
        page.locator('[data-mode="sms"]').tap()
        phone, code = page.locator("#phone"), page.locator("#sms-code")
        send, submit = page.locator("#send-sms"), page.locator("#login-submit")
        phone.fill("１３８ ００１３-８０００")
        self.assertEqual(phone.input_value(), "13800138000")
        code.focus()
        self.assertEqual(checks, [])
        page.locator("#sms-accept").check()
        for invalid in ("+86 13800138000", "1234567890123456789"):
            phone.fill(invalid)
            send.tap()
            page.locator("#phone[aria-invalid=true]").wait_for()
            self.assertEqual(phone.input_value(), invalid)
        self.assertEqual(sends, [])
        phone.fill("１３８ ００１３-８０００")
        send.tap()
        self.wait_for_held(page, sends)
        self.assertEqual(send.inner_text(), "发送中…")
        self.assertTrue(send.is_disabled())
        self.assertEqual(sends[0].request.post_data_json["phone"], "13800138000")
        page.evaluate("document.querySelector('#login-form').requestSubmit()")
        sends[0].fulfill(json={"ok": True, "sent": True})
        page.locator("#sms-delivery").filter(has_text="验证码已发送").wait_for()
        for invalid in ("验证码 012345", "012345678"):
            code.fill(invalid)
            submit.tap()
            page.locator("#sms-code[aria-invalid=true]").wait_for()
        self.assertEqual(logins, [])
        code.fill("０１２-３４５")
        self.assertEqual(code.input_value(), "012345")
        page.clock.install()
        submit.tap()
        self.wait_for_held(page, logins)
        self.assertEqual(submit.inner_text(), "正在验证…")
        page.clock.fast_forward(4500)
        self.assertEqual(submit.inner_text(), "等待账号服务…")
        self.assertEqual(logins[0].request.post_data_json["code"], "012345")
        logins[0].fulfill(json={"ok": True, "user": {"uid": "88001", "logged_in": True}})
        page.wait_for_function("S.authenticated && S.route === 'msg'")
        self.assertEqual((len(sends), len(logins)), (1, 1))
        self.assertEqual(page.locator("#login-progress").text_content(), "")

    def test_password_visibility_remasks_on_background_mode_change_and_submit(self):
        attempts = []

        def intercept(r, url):
            if url.path == "/api/features":
                r.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
            elif url.path == "/api/auth/login":
                attempts.append(r)
            else:
                return False
            return True

        page = self.open_page(320, 568, login=True, intercept=intercept)
        password = page.locator("#password")
        toggle = page.get_by_role("button", name="显示密码")
        page.locator("#phone").fill("18800000000")
        password.fill("offline-test")
        password.evaluate("e => e.setSelectionRange(2, 5)")
        toggle.tap()
        self.assertEqual(password.get_attribute("type"), "text")
        self.assertEqual(password.evaluate("e => [e.selectionStart,e.selectionEnd]"), [2, 5])
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        self.assertEqual(password.get_attribute("type"), "password")
        toggle.tap()
        page.locator('[data-mode="sms"]').tap()
        self.assertEqual(password.get_attribute("type"), "password")
        page.locator('[data-mode="password"]').tap()
        password.fill("offline-test")
        toggle.tap()
        page.locator("#login-submit").tap()
        self.wait_for_held(page, attempts)
        self.assertEqual(password.get_attribute("type"), "password")
        self.assertTrue(toggle.is_disabled())
        attempts[0].fulfill(status=202, json={"ok": True, "requires_invite": True})
        page.locator("#invite-code").wait_for()
        self.assertEqual(password.input_value(), "")
        self.assertEqual(len(attempts), 1)

    def test_touch_login_and_keyboard_navigation(self):
        page = self.open_page(320, 568, login=True)
        page.locator("#phone").wait_for()
        self.assertGreaterEqual(page.locator("#phone").evaluate("e=>parseFloat(getComputedStyle(e).fontSize)"), 16)
        page.locator('[data-mode="password"]').focus()
        page.keyboard.press("ArrowRight")
        self.assertEqual(page.evaluate("document.activeElement.dataset.mode"), "sms")
        self.assertTrue(page.locator("#password").is_visible())
        page.keyboard.press("Enter")
        page.locator("#sms-code").wait_for()
        self.assertEqual(page.locator('[data-mode="sms"]').get_attribute("aria-selected"), "true")
        page.evaluate("document.documentElement.style.fontSize = '200%'")
        self.assertTrue(page.locator(".login-card").evaluate("""card => {
          const tabs = [...card.querySelectorAll('[role="tab"]')];
          return card.scrollWidth <= card.clientWidth + 1 && tabs.every(el =>
            el.scrollWidth <= el.clientWidth + 1 && el.getBoundingClientRect().right <= innerWidth);
        }"""))
        self.assertLessEqual(page.locator('#send-sms').evaluate('el => el.getBoundingClientRect().right'), 320)

    def test_discovery_filters_and_post_search_fit_large_text_on_small_phones(self):
        page = self.open_page(320, 568, route="nearby")
        page.evaluate("document.documentElement.style.fontSize = '20px'")
        page.locator(".discovery-filters summary").click()
        for name, value in (("gender", "不限"), ("property", "不限"), ("age", "18-24")):
            field = page.locator(f".discovery-filter-field select[name={name}]")
            field.select_option(label=value)
            # Leave room for the browser's native arrow as well as the full option.
            self.assertTrue(field.evaluate("""e=>{
                const style = getComputedStyle(e);
                const ctx = document.createElement('canvas').getContext('2d');
                ctx.font = style.fontSize + ' ' + style.fontFamily;
                const room = e.clientWidth - parseFloat(style.paddingLeft) - Math.max(24, parseFloat(style.paddingRight));
                return ctx.measureText(e.selectedOptions[0].textContent).width <= room;
            }"""))
        page.locator(".discovery-filter-field [name=age]").press("Escape")
        self.assertTrue(page.locator(".discovery-filter-form").is_hidden())
        page.evaluate("location.hash='#/moments'")
        page.locator('[data-action="moment-search-toggle"]').click()
        search = page.get_by_role("searchbox", name="搜索动态内容")
        self.assertTrue(search.evaluate("""e=>{
            const css = getComputedStyle(e);
            const ctx = document.createElement('canvas').getContext('2d');
            ctx.font = css.fontSize + ' ' + css.fontFamily;
            return ctx.measureText(e.placeholder).width <= e.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight);
        }"""))

    def _list_waiting_for_chat_policy(self, route, width=390, height=844, zoom=100):
        pending = []
        rows = [
            {"uid": str(88002 + i), "user_id": str(88002 + i), "nickname": f"散步的朋友 {i + 1}",
             "city": "杭州", "signature": "假期想去看看海。", "age": 21 + i} for i in range(9)
        ]

        if route == "social?tab=friends":
            rows[0]["nickname"] = "周末想去天边旅行的阿明"

        def intercept(request, url):
            if url.path == "/api/im/message-policy":
                pending.append(request)
            elif url.path in ("/api/match/online-users", "/api/social/follows", "/api/social/friends"):
                request.fulfill(json={"ok": True, "items": rows, "total": len(rows), "has_more": False})
            elif url.path == "/api/profile/remarks" and url.query == "peer=88002":
                request.fulfill(json={"ok": True, "peer": "88002", "remark": "旅行同伴"})
            elif url.path == "/api/profile/user":
                request.fulfill(json={"ok": True, "items": [rows[0]]})
            else:
                return False
            return True

        page = self.open_page(width, height, route=route, intercept=intercept)
        page.evaluate("z => document.documentElement.style.fontSize = z + '%'", zoom)
        page.locator(".user-card[data-uid='88002']").wait_for()
        page.evaluate("void refreshMessagePolicy()")
        self.wait_for_held(page, pending)
        return page, pending[0]

    def test_discovery_keeps_the_request_under_a_press_when_chat_appears(self):
        page, held = self._list_waiting_for_chat_policy("nearby")
        cards = page.locator(".discovery-user-card")
        add = cards.first.locator("[data-action=add-friend]")
        chat = cards.first.locator("[data-action=open-chat]")
        self.assertTrue(chat.is_hidden())
        before = add.bounding_box()
        height = page.evaluate("document.scrollingElement.scrollHeight")
        point = [before["x"] + before["width"] / 2, before["y"] + before["height"] / 2]
        page.mouse.move(*point)
        page.mouse.down()
        held.fulfill(json={"ok": True, "allowed_peers": ["88002"], "blocked_peers": ["88003"]})
        chat.wait_for()
        # The press animation can scale the visual box. Check the original
        # point before mouseup, then check what the release actually opened.
        on_target = add.evaluate("(b, xy) => b.contains(document.elementFromPoint(...xy))", point)
        current_height = page.evaluate("document.scrollingElement.scrollHeight")
        page.mouse.up()
        self.assertTrue(on_target)
        self.assertEqual(current_height, height)
        self.assertTrue(cards.nth(1).locator("[data-action=open-chat]").is_hidden())
        self.assertIn("散步的朋友 1", page.locator("#friend-request-title").inner_text())
        self.assertTrue(page.locator("#friend-request-message").is_visible())
        self.assertTrue(page.locator("#profile-dialog").is_hidden())

    def test_directory_actions_do_not_swap_targets_during_chat_permission_changes(self):
        for width, height, zoom in ((390, 844, 100), (320, 568, 200)):
            with self.subTest(width=width):
                page, held = self._list_waiting_for_chat_policy("social?tab=follows", width, height, zoom)
                row = page.locator(".directory-row[data-uid='88002']")
                chat = row.locator("[data-action=open-chat]")
                profile = row.locator("[data-action=open-profile]")
                actions = row.locator(".card-actions button:not([data-action=open-chat])")
                layout = """buttons => buttons.map(el => {
                  const r = el.getBoundingClientRect();
                  return [r.left, r.top + scrollY, r.width, r.height];
                })"""
                before = actions.evaluate_all(layout)
                self.assertEqual(len(before), 2)
                held.fulfill(json={"ok": True, "allowed_peers": ["88002"]})
                chat.wait_for()
                self.assertEqual(actions.evaluate_all(layout), before)
                self.assertIn("散步的朋友 1", chat.get_attribute("aria-label"))
                chat.focus()
                page.evaluate("restrictPrivateChats(['88002'])")
                self.assertTrue(chat.is_hidden())
                self.assertTrue(profile.evaluate("e => document.activeElement === e"))
                self.assertTrue(page.locator("#profile-dialog").is_hidden())
                self.assertEqual(actions.evaluate_all(layout), before)

    def test_chat_never_takes_the_pencil_position_of_a_long_contact_name(self):
        page, held = self._list_waiting_for_chat_policy("social?tab=friends", 320, 568)
        row = page.locator(".directory-row[data-uid='88002']")
        pencil = row.locator(".contact-name .ui-icon")
        box = pencil.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        held.fulfill(json={"ok": True, "allowed_peers": ["88002"]})
        row.locator("[data-action=open-chat]").wait_for()
        self.assertEqual(pencil.bounding_box(), box)
        page.mouse.click(x, y)
        field = page.locator("#remark-dialog input")
        field.wait_for()
        self.assertEqual(field.input_value(), "旅行同伴")
        self.assertTrue(page.locator("#im-log").is_hidden())

    def test_short_landscape_contact_does_not_scroll_a_second_time_on_permission_change(self):
        page, held = self._list_waiting_for_chat_policy("social?tab=friends", 568, 320, 200)
        page.evaluate("""async () => {
          scrollTo({top: (document.scrollingElement.scrollHeight - innerHeight) * 0.6, behavior: 'instant'});
          await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
        }""")
        start = page.evaluate("scrollY")
        self.assertGreater(start, 320)
        profile = page.locator(".directory-row [data-action=open-profile]").nth(4)
        before = profile.bounding_box()
        held.fulfill(json={"ok": True, "allowed_peers": [str(uid) for uid in range(88002, 88011, 2)]})
        page.locator(".directory-row [data-action=open-chat]:visible").first.wait_for()
        self.assertAlmostEqual(page.evaluate("scrollY"), start, delta=1)
        self.assertEqual(profile.bounding_box(), before)

    def test_profile_keeps_the_friend_action_and_explains_a_late_chat_decision(self):
        for width, zoom, granted in ((390, 100, True), (320, 200, False)):
            with self.subTest(width=width):
                page, held = self._list_waiting_for_chat_policy("nearby", width, 680, zoom)
                page.locator(".discovery-person").first.click()
                footer = page.locator("#profile-actions")
                add = footer.locator("[data-action=add-friend]")
                chat = footer.locator("[data-action=open-chat]")
                add.wait_for()
                before = add.bounding_box()
                self.assertTrue(chat.is_hidden())
                self.assertTrue(footer.get_by_text("正在确认私聊权限").is_visible())
                if granted:
                    held.fulfill(json={"ok": True, "allowed_peers": ["88002"]})
                    chat.wait_for()
                    self.assertEqual(add.bounding_box(), before)
                    self.assertTrue(footer.locator("[data-policy-status]").is_hidden())
                    chat.focus()
                    page.evaluate("restrictPrivateChats(['88002'])")
                    self.assertTrue(add.evaluate("el => document.activeElement === el"))
                else:
                    held.fulfill(status=503, json={"ok": False})
                footer.get_by_text("暂时无法私聊").wait_for()
                self.assertTrue(chat.is_hidden())
                self.assertEqual(add.bounding_box(), before)
                self.assertTrue(footer.evaluate("e => e.scrollWidth <= e.clientWidth"))

    def test_discovery_keeps_the_bio_separate_from_profile_visits_and_drafting(self):
        visits = []
        writes = []
        person = {"uid": "88003", "nickname": "小川", "city": "苏州",
                  "signature": "下班后常逛旧书店，周末去爬山。",
                  "avatar": "https://xbly.test/static/favicon.svg"}

        def intercept(r, url):
            if url.path in ("/api/match/online-users", "/api/profile/user"):
                r.fulfill(json={"ok": True, "items": [person]})
                return True
            if url.path == "/api/social/visit":
                visits.append(r.request.post_data_json)
            if url.path == "/api/social/add-friend":
                writes.append(r.request.post_data_json)
            return False

        p = self.open_page(390, 844, route="nearby", intercept=intercept)
        card = p.locator(".discovery-user-card")
        identity = card.locator(".discovery-person")
        identity.locator("img").wait_for()
        bio = card.locator(".card-description")
        add = card.locator("[data-action=add-friend]")
        self.assertIn("访客记录", p.locator(".discovery-result-head").inner_text())
        self.assertGreaterEqual(identity.bounding_box()["height"], 44)
        self.assertAlmostEqual(identity.locator("strong").bounding_box()["x"], bio.bounding_box()["x"], delta=1)
        self.assertLess(identity.bounding_box()["y"], bio.bounding_box()["y"])
        bio.tap()
        self.assertFalse(p.locator("#profile-dialog").is_visible())
        self.assertEqual(visits, [])

        p.set_viewport_size({"width": 320, "height": 568})
        p.evaluate("document.documentElement.style.fontSize='125%'")
        self.assertTrue(card.evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.assertGreaterEqual(add.bounding_box()["y"], bio.bounding_box()["y"] + bio.bounding_box()["height"])
        add.tap()
        field = p.locator("#friend-request-message")
        field.wait_for()
        self.assertEqual(p.locator("#friend-request-excerpt").inner_text(), person["signature"])
        self.assertIn(person["nickname"], p.locator("#friend-request-title").inner_text())
        self.assertEqual(field.input_value(), "")
        field.fill("你也喜欢旧书店吗？")
        for percent in (150, 200):
            p.evaluate("z => document.documentElement.style.fontSize = z + '%'", percent)
            self.assertTrue(p.locator("#friend-request-dialog").evaluate("""dialog => {
              const bounds = dialog.getBoundingClientRect();
              const controls = dialog.querySelectorAll('h2, textarea, #friend-request-uid, button');
              return dialog.scrollWidth <= dialog.clientWidth + 1 && [...controls].every(el => {
                const r = el.getBoundingClientRect();
                return r.top >= bounds.top && r.bottom <= bounds.bottom && r.left >= 0 && r.right <= innerWidth;
              });
            }"""), percent)
        quote = p.locator("#friend-request-context")
        p.wait_for_function("document.getElementById('friend-request-context').tabIndex === 0")
        self.assertTrue(quote.evaluate("el => el.scrollHeight > el.clientHeight"))
        field.press("Shift+Tab")
        self.assertTrue(quote.evaluate("el => el === document.activeElement"))
        field.focus()
        p.evaluate("document.documentElement.style.fontSize='125%'")
        p.wait_for_function("!document.getElementById('friend-request-context').hasAttribute('tabindex')")
        self.visual_viewport(p, 240, 82)
        for selector in ("#friend-request-title", "#friend-request-message", "#friend-request-form [value=send]"):
            box = p.locator(selector).bounding_box()
            self.assertGreaterEqual(box["y"], 82)
            self.assertLessEqual(box["y"] + box["height"], 322)
        field.press("Escape")
        p.locator("#friend-request-dialog").wait_for(state="hidden")
        self.visual_viewport(p, 568, 0)
        self.assertEqual(visits, [])
        self.assertEqual(writes, [])
        identity.press("Enter")
        self.wait_for_held(p, visits)
        self.assertEqual(visits, [{"uid": person["uid"]}])
        self.assertTrue(p.locator("#profile-dialog").is_visible())

    def test_discovery_load_more_focus_moves_to_new_people_only_on_keyboard(self):
        pages = []

        def intercept(r, url):
            if url.path != "/api/match/online-users":
                return False
            number = int(parse_qs(url.query).get("page", ["1"])[0])
            pages.append(number)
            start = (number - 1) * 12
            people = [{"uid": str(100 + start + i), "nickname": f"测试用户 {start + i}"} for i in range(12)]
            r.fulfill(json={"ok": True, "items": people, "has_more": number < 3})
            return True

        p = self.open_page(390, 844, route="nearby", intercept=intercept)
        more = p.locator('[data-action="nearby-load-more"]')
        more.focus()
        more.press("Enter")
        p.locator(".discovery-result-head").get_by_text("24 人", exact=True).wait_for()
        p.wait_for_function("document.activeElement.dataset.uid === '112'")
        self.assertEqual(p.evaluate("document.activeElement.dataset.action"), "open-profile")
        more.tap()
        p.locator(".discovery-result-head").get_by_text("36 人", exact=True).wait_for()
        self.assertFalse(p.evaluate("document.activeElement.dataset.uid === '124'"))
        self.assertEqual(pages, [1, 2, 3])

    def test_assistant_tabs_fit_and_keep_selection_on_resize_without_writes(self):
        actions = []

        def intercept(r, url):
            if url.path == "/api/agent/status":
                r.fulfill(json={"ok": True, "available": True, "settings": {"ready": True},
                                "autonomy": {"visible": True, "user_authorized": True}})
                return True
            if url.path.startswith("/api/agent/") and r.request.method != "GET":
                actions.append(url.path)
            return False

        p = self.open_page(320, 568, route="agent", intercept=intercept)
        p.evaluate("document.documentElement.style.fontSize = '20px'")
        tabs = p.locator(".agent-menu [role=tab]")
        tabs.first.wait_for()
        self.assertEqual(tabs.count(), 3)
        tabs.first.focus()
        tabs.first.press("End")
        self.assertTrue(tabs.last.evaluate("t=>t===document.activeElement"))
        tabs.last.press("Enter")
        p.locator("#agent-tab-panel-model").wait_for()
        for w in [320, 390, 768, 1366]:
            p.set_viewport_size({"width": w, "height": 800})
            self.assertTrue(p.locator(".agent-menu").evaluate("""e=>{
                const tabs = [...e.querySelectorAll('button')];
                return e.scrollWidth <= e.clientWidth + 1 && tabs.every(b =>
                  b.offsetHeight >= 44 && b.offsetTop === tabs[0].offsetTop &&
                  b.querySelector('strong').scrollWidth <= b.querySelector('strong').clientWidth + 1);
            }"""), w)
            self.assertTrue(p.locator("#agent-tab-panel-model").is_visible())
        self.assertEqual(actions, [])

    def test_assistant_reports_effective_sending_and_requires_confirmation_to_disable(self):
        writes = []
        autonomy = {
            "visible": True, "user_authorized": True, "user_enabled": True,
            "system_enabled": True, "background_enabled": True, "effective_enabled": True,
            "auto_reply_enabled": True, "auto_reply_effective": True,
            "allowed_actions": ["send_private_message"],
            "usage_today": {"browse_actions": 18, "reply_actions": 2, "match_actions": 0},
        }

        def intercept(r, url):
            if url.path == "/api/agent/status":
                r.fulfill(json={
                    "ok": True, "available": True, "settings": {"ready": True, "user_enabled": True},
                    "execution": {"available": True, "admin_granted": True, "system_enabled": True,
                                  "user_enabled": True, "allowed_actions": ["send_private_message"],
                                  "selected_actions": ["send_private_message"]},
                    "autonomy": autonomy,
                })
                return True
            if url.path.startswith("/api/agent/") and r.request.method != "GET":
                writes.append(url.path)
            return False

        p = self.open_page(390, 844, route="agent", intercept=intercept)
        overview = p.locator("#agent-tab-panel-overview")
        overview.wait_for()
        self.assertIn("自动回复已开启", overview.inner_text())
        self.assertIn("主动私信已关闭", overview.inner_text())
        self.assertEqual(overview.locator(".agent-social-stat strong").all_inner_texts(), ["18", "0", "2", "—", "—"])
        overview.locator("[data-action=agent-open-settings]").press("Enter")
        form = p.locator(".agent-social-form")
        switch = form.get_by_role("switch", name="运行自动社交助手")
        self.assertTrue(switch.evaluate("el=>el===document.activeElement"))
        self.assertTrue(switch.is_checked())
        self.assertEqual(form.get_by_role("switch").count(), 7)
        for width in (320, 390, 1366):
            p.set_viewport_size({"width": width, "height": 844})
            self.assertTrue(form.get_by_role("switch").evaluate_all("""els=>els.every(input=>{
                const label = input.closest('label'), row = label.getBoundingClientRect();
                const text = label.querySelector('span').getBoundingClientRect();
                const track = input.getBoundingClientRect();
                return row.height >= 44 && track.width >= 44 && track.height >= 24 &&
                  track.left > text.right && row.right - track.right < 20 &&
                  Math.abs(track.top + track.height/2 - row.top - row.height/2) < 2;
            })"""), width)
        p.set_viewport_size({"width": 390, "height": 844})
        discovery = form.get_by_role("switch", name="浏览在线用户")
        self.assertFalse(discovery.is_checked())
        form.get_by_text("浏览在线用户", exact=True).tap()
        self.assertTrue(discovery.is_checked())
        self.assertTrue(form.evaluate("f=>new FormData(f).has('discovery_enabled')"))
        discovery.press("Space")
        self.assertFalse(discovery.is_checked())
        self.assertFalse(form.evaluate("f=>new FormData(f).has('discovery_enabled')"))
        switch.press("Space")
        submit = form.locator("[type=submit]")
        self.assertIn("确认关闭", submit.inner_text())
        self.assertTrue(form.locator("[data-agent-close-note]").is_visible())
        p.keyboard.press("Tab")
        self.assertTrue(submit.evaluate("el=>el===document.activeElement && el.getBoundingClientRect().bottom < innerHeight"))
        switch.check()
        self.assertTrue(form.locator("[data-agent-close-note]").is_hidden())
        self.assertTrue(submit.evaluate("el=>el.previousElementSibling.matches('.agent-cadence-group')"))
        p.set_viewport_size({"width": 320, "height": 568})
        p.evaluate("document.documentElement.style.fontSize = '200%'")
        self.assertTrue(discovery.evaluate("""el=>{
            const row = el.closest("label");
            const title = row.querySelector("strong").getBoundingClientRect();
            const hint = row.querySelector("small").getBoundingClientRect();
            const track = el.getBoundingClientRect();
            return title.right < track.left && hint.top >= track.bottom &&
              hint.width > title.width && document.documentElement.scrollWidth <= innerWidth;
        }"""))
        self.assertEqual(writes, [])

        autonomy.update(halted=True, halted_reason="服务暂停", user_authorized=False)
        locked = self.open_page(320, 568, route="agent", intercept=intercept)
        notice = locked.locator("[data-agent-autonomy-notice]")
        self.assertIn("暂停自动发送", notice.inner_text())
        self.assertIn("服务暂停", notice.inner_text())
        self.assertNotIn("自动回复已开启", notice.inner_text())
        notice.locator("[data-action=agent-open-settings]").click()
        self.assertTrue(locked.locator(".agent-social-form [name=user_enabled]").is_disabled())
        self.assertEqual(locked.locator('.agent-social-form [role="switch"]:disabled').count(), 7)
        self.assertTrue(locked.locator(".agent-social-form [type=submit]").is_disabled())
        self.assertEqual(writes, [])

    def test_settings_failed_write_does_not_freeze_a_cached_switch(self):
        held = []

        def intercept(request, url):
            if url.path == "/api/preferences/conversations" and request.request.method == "PUT":
                held.append(request)
                return True

        page = self.open_page(390, 844, route="settings", intercept=intercept)
        switch = page.get_by_role("switch", name="显示全部会话")
        switch.click()
        self.wait_for_held(page, held)
        self.assertEqual(switch.get_attribute("aria-busy"), "true")
        page.locator('#bottom-nav [data-route="msg"]').tap()
        page.locator(".conversation-card").first.wait_for()
        held[0].fulfill(status=503, json={"ok": False})
        page.get_by_text("聊天列表设置未保存", exact=True).wait_for()
        page.evaluate("go('settings')")
        switch.wait_for()
        self.assertFalse(switch.is_checked())
        self.assertTrue(switch.is_enabled())
        switch.focus()
        page.keyboard.press("Space")
        self.wait_for_held(page, held, 2)
        held[1].fulfill(json={"ok": True, "show_all_conversations": True})
        page.locator('[data-setting=show-all-conversations]:enabled:checked').wait_for()
        self.assertTrue(page.evaluate("S.showAllConversations"))
        self.assertEqual(len(held), 2)

    def test_login_field_recovery_and_single_inflight_check(self):
        checks, logins = [], []

        def intercept(request, url):
            if url.path == "/api/features":
                request.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
                return True
            if url.path == "/api/auth/security":
                checks.append(request)
                return True
            if url.path in {"/api/auth/login", "/api/auth/sms-login", "/api/auth/sms-send"}:
                logins.append(url.path)
                request.fulfill(json={"ok": True, "requires_invite": True})
                return True

        page = self.open_page(320, 568, login=True, intercept=intercept)
        phone = page.locator("#phone")
        phone.wait_for()
        page.evaluate("document.documentElement.style.fontSize = '20px'")
        self.assertTrue(page.locator("#login-tabs button").evaluate_all("""buttons => buttons.every(e =>
            e.scrollWidth <= e.clientWidth && e.offsetHeight < 60)"""))
        page.locator("#login-submit").click()
        self.assertEqual(page.locator("#login-field-error").inner_text(), "请输入有效手机号")
        self.assertEqual(page.evaluate("document.activeElement.id"), "phone")
        phone.fill("18800000000")
        self.assertEqual(page.locator("#login-field-error").count(), 0)
        phone.press("Enter")
        self.assertEqual(page.evaluate("document.activeElement.id"), "password")
        self.wait_for_held(page, checks)
        page.locator("#login-submit").click()
        self.assertEqual(page.locator("#password").get_attribute("aria-invalid"), "true")
        page.locator("#password").fill("offline-test")
        page.locator("#login-submit").click()
        self.assertTrue(page.locator('[data-mode="sms"]').is_disabled())
        self.assertFalse(phone.is_editable())
        checks[0].fulfill(json={"ok": True, "enabled": False})
        page.locator("#invite-code").wait_for()
        self.assertEqual(len(checks), 1)
        self.assertEqual(logins, ["/api/auth/login"])
        self.assertEqual(page.locator("#password").input_value(), "")
        page.locator("#login-submit").click()
        page.locator("#invite-code[aria-invalid=true]").wait_for()
        self.assertTrue(page.locator("#invite-code").is_editable())

    def open_pending_password_login(self, *, mobile=True):
        attempts = []

        def intercept(request, url):
            if url.path == "/api/features":
                request.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
                return True
            if url.path == "/api/auth/login":
                attempts.append(request)
                return True

        width, height = (320, 568) if mobile else (1280, 800)
        page = self.open_page(width, height, login=True, mobile=mobile, intercept=intercept)
        page.locator("#phone").fill("18800000000")
        page.locator("#password").fill("offline-test")
        page.clock.install()
        page.locator("#login-submit").click()
        self.wait_for_held(page, attempts)
        return page, attempts

    def test_slow_password_login_waits_in_place_and_accepts_a_single_late_response(self):
        page, attempts = self.open_pending_password_login()
        button = page.locator("#login-submit")
        self.assertEqual(button.inner_text(), "登录中…")
        initial = button.bounding_box()
        page.clock.fast_forward(41000)
        self.assertEqual(button.inner_text(), "等待账号服务…")
        self.assertEqual(page.locator("#login-progress").text_content(), button.inner_text())
        self.assertEqual(button.evaluate("el => getComputedStyle(el).opacity"), "1")
        self.assertTrue(button.is_disabled())
        self.assertTrue(page.locator('[data-mode="sms"]').is_disabled())
        self.assertFalse(page.locator("#password").is_editable())
        self.assertEqual(button.bounding_box(), initial)
        page.evaluate("document.querySelector('#login-form').requestSubmit()")
        attempts[0].fulfill(status=202, json={"ok": True, "requires_invite": True})
        page.locator("#invite-code").wait_for()
        page.clock.fast_forward(5000)
        self.assertEqual(button.inner_text(), "验证并进入")
        self.assertEqual(page.locator("#login-progress").text_content(), "")
        self.assertEqual(page.locator("#password").input_value(), "")
        self.assertEqual(len(attempts), 1)

    def test_password_timeout_recovers_without_replay_and_releases_the_submit_button(self):
        page, attempts = self.open_pending_password_login(mobile=False)
        page.clock.fast_forward(44000)
        self.assertTrue(page.locator("#login-submit").is_disabled())
        page.clock.fast_forward(1100)
        button = page.locator("#login-submit:enabled")
        button.wait_for()
        self.assertEqual(button.inner_text(), "登录")
        self.assertIn("账号服务响应超时", page.locator("#login-message").inner_text())
        self.assertTrue(page.locator("#password").is_editable())
        self.assertTrue(page.locator('[data-mode="sms"]').is_enabled())
        self.assertEqual(page.locator("#login-progress").text_content(), "")
        attempts[0].fulfill(status=202, json={"ok": True, "requires_invite": True})
        page.clock.fast_forward(60000)
        self.assertEqual(len(attempts), 1)
        self.assertFalse(page.locator("#invite-code").is_visible())
        button.click()
        self.wait_for_held(page, attempts, 2)
        attempts[1].fulfill(status=503, json={"ok": False, "error": "账号服务暂不可用"})
        button.wait_for()
        page.clock.fast_forward(6000)
        self.assertEqual(page.locator("#login-message").inner_text(), "账号服务暂不可用")
        self.assertEqual(button.inner_text(), "登录")
        self.assertEqual(len(attempts), 2)

    def test_login_recovers_from_a_failed_check_or_widget_without_submitting(self):
        scripts, attempts, checks = [], [], []

        def intercept(r, url):
            if url.path == "/api/features":
                r.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
                return True
            if url.path == "/api/auth/security":
                checks.append(url.path)
                if len(checks) == 1:
                    r.fulfill(status=503, json={"ok": False, "error": "验证服务不可用"})
                else:
                    r.fulfill(json={"ok": True, "enabled": True, "required": True, "site_key": "offline-only"})
                return True
            if url.path.startswith("/api/auth/") and r.request.method == "POST":
                attempts.append(url.path)
                r.fulfill(status=409, json={"ok": False})
                return True
            return False

        def offline_script(r):
            scripts.append("offline")
            r.abort()

        page = self.open_page(375, 720, login=True, intercept=intercept)
        page.route("https://challenges.cloudflare.com/**", offline_script)
        page.locator("#login-form").wait_for()
        # Fill in reverse order; there must be just one check on the blur/submit pair.
        page.locator("#password").fill("local-test")
        page.locator("#phone").fill("13800000000")
        submit = page.locator("#login-submit")
        submit.click()
        page.locator("#login-form[data-pending=false]").wait_for()
        self.assertEqual(attempts, [])
        self.assertTrue(page.locator("#login-message").inner_text().strip())
        self.assertEqual(scripts, [])
        for attempt in (1, 2):
            submit.click()
            page.locator("#login-form[data-pending=false]").wait_for()
            self.assertEqual(len(scripts), attempt, (len(checks), page.locator("#login-message").inner_text()))
            self.assertEqual(page.locator("#cf-turnstile-script").count(), 0)
            self.assertIn("安全验证", page.locator("#login-message").inner_text())
            self.assertTrue(page.locator("#phone").is_editable())
            self.assertTrue(submit.is_enabled())
            self.assertEqual(attempts, [])
        self.assertEqual(len(checks), 3)

    def test_skip_to_content_and_message_actions_by_keyboard_and_touch(self):
        page = self.open_page(1280, 800, mobile=False)
        page.locator(".conversation-card").first.wait_for()
        self.assertEqual(page.title(), "XBLY")
        self.assertNotIn(NAME, page.title())
        self.assertEqual(page.locator("h1:visible").inner_text(), "消息")
        page.locator("#skip-content").focus()
        page.keyboard.press("Enter")
        self.assertEqual(page.evaluate("document.activeElement.id"), "page-root")
        page.locator(".conversation-card").first.click()
        row = page.locator("#im-log .has-context-actions").last
        toggle = row.get_by_role("button", name="消息操作", exact=True)
        toggle.wait_for(state="attached")
        bubble = row.locator("[data-chat-message-bubble]")
        self.assertIsNone(bubble.get_attribute("aria-expanded"))
        self.assertIsNone(bubble.get_attribute("aria-label"))
        toggle.focus()
        page.keyboard.press("Enter")
        self.assertEqual(toggle.get_attribute("aria-expanded"), "true")
        actions = row.locator(".chat-message-actions")
        self.assertTrue(actions.is_visible())
        page.keyboard.press("Tab")
        self.assertTrue(actions.evaluate("e=>e.contains(document.activeElement)"))
        page.keyboard.press("Escape")
        self.assertTrue(toggle.evaluate("e=>e===document.activeElement"))
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")
        self.assertTrue(actions.is_hidden())
        bubble.click()
        self.assertTrue(actions.is_visible())
        self.assertTrue(actions.evaluate("""e=> e.getBoundingClientRect().bottom <=
            e.closest('#im-log').getBoundingClientRect().bottom + 1"""))
        page.locator("#im-text").click()
        self.assertTrue(actions.is_hidden())

    def test_discovery_empty_first_page_can_continue_without_mixing_tabs(self):
        held = []
        online_pages = []

        def intercept(request, url):
            if url.path == "/api/match/online-users":
                number = int(parse_qs(url.query)["page"][0])
                online_pages.append(number)
                if number == 3:
                    held.append(request)
                else:
                    people = [] if number == 1 else [{"uid": "88103", "nickname": "第二页的用户"}]
                    request.fulfill(json={"ok": True, "source_count": 10, "items": people})
                return True
            if url.path == "/api/match/nearby-users":
                request.fulfill(json={"ok": True, "items": [{"uid": "88104", "nickname": "附近的人甲"}]})
                return True

        page = self.open_page(390, 844, route="nearby", intercept=intercept)
        more = page.locator('[data-action="nearby-load-more"]')
        page.locator(".discovery-page-note").wait_for()
        self.assertEqual(online_pages, [1])
        more.click()
        page.get_by_text("第二页的用户").wait_for()
        self.assertEqual(page.locator("[data-discovery-count]").inner_text(), "1 人")
        self.assertEqual(page.locator(".discovery-page-note").count(), 0)
        more.click()
        self.wait_for_held(page, held)
        page.get_by_role("tab", name="附近", exact=True).click()
        page.get_by_text("附近的人甲").wait_for()
        held[0].fulfill(json={"ok": True, "items": [{"uid": "88105", "nickname": "过期用户"}]})
        page.get_by_role("tab", name="在线", exact=True).click()
        page.get_by_text("第二页的用户").wait_for()
        self.assertEqual(page.get_by_text("过期用户").count(), 0)
        self.assertTrue(more.is_enabled())
        self.assertEqual(more.get_attribute("data-page"), "3")

    def open_chat_for_export(self, intercept, *, csp=False):
        page = self.open_page(320, 568, intercept=intercept, enforce_csp=csp)
        page.locator(".conversation-card").first.click()
        page.locator("#im-log .chat-message-row").nth(10).wait_for()
        page.locator(".chat-details summary").click()
        return page, page.locator('[data-action="export-chat-record"]')

    def download_chat_csv(self, page, button):
        with page.expect_download(timeout=12000) as download:
            button.click()
        file = download.value
        self.assertRegex(file.suggested_filename, r"^chat_export_88002_\d+\.csv$")
        with file.path().open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows[0], ["时间", "发送者", "消息类型", "内容"])
        page.locator("#chat-export-dialog").wait_for(state="detached")
        self.assertIn(f"{len(rows) - 1} 条", page.locator("#toast").text_content())
        return rows[1:]

    def test_chat_export_paginates_the_entire_legacy_conversation(self):
        calls = []

        def intercept(request, url):
            if url.path != "/api/im/export":
                return False
            data = request.request.post_data_json
            calls.append(data)
            start = (data["page"] - 1) * data["page_size"]
            rows = [["2026-12-30 13:51:21", str(88001 + i % 2), "text", f"消息{i}"]
                    for i in range(start, min(523, start + data["page_size"]))]
            request.fulfill(json={
                "ok": True, "format": "csv-page", "peer": data["peer"], "page": data["page"],
                "columns": ["时间", "发送者", "消息类型", "内容"], "rows": rows, "has_more": len(rows) == 100,
            })
            return True

        page, button = self.open_chat_for_export(intercept, csp=True)
        rows = self.download_chat_csv(page, button)
        self.assertEqual([row[-1] for row in rows], [f"消息{i}" for i in range(523)])
        self.assertEqual(calls, [{"peer": "88002", "format": "csv-page", "page": i, "page_size": 100}
                                 for i in range(1, 7)])

    def test_chat_export_merges_both_sides_beyond_the_ui_cache_without_changing_the_chat(self):
        provider, archive = [], []
        total = 2137
        start = 1798691519123

        def row(i, **kwargs):
            return {
                "id": f"m-{i}", "canonical_message_id": f"m-{i}", "sequence": i, "provider": "jd-chat",
                "from": "88001" if i % 2 else "88002", "to": "88002" if i % 2 else "88001",
                "timestamp": start + (i // 5) * 1000, "text": f"消息{i}", "type": "text", **kwargs,
            }

        def intercept(request, url):
            query = parse_qs(url.query)
            if url.path == "/api/im/messages" and query.get("export") == ["1"]:
                provider.append(query)
                # A short page is not the end, and several messages share the boundary millisecond.
                last = int(query.get("before_seq", [total + 1])[0]) - 1
                items = [row(i) for i in range(max(6, last - 99), last + 1)]
                if len(provider) == 1:
                    items.extend([row(total + 1, status="FAILED"), row(total + 2, to="88099", text="其他人的消息")])
                request.fulfill(json={
                    "ok": True, "items": items, "provider": "jd-chat", "has_more": bool(items),
                })
                return True
            if url.path == "/api/archive/messages" and provider:
                archive.append(query)
                first = "cursor" not in query
                items = ([row(4, text="收到"), row(5, text="收到"), row(6), row(77, revoked=True),
                          row(78, **{"from": "88099", "text": "其他会话"})] if first else
                         [row(1, text='首条, "内容"\r\n下一行'), row(2, text="=1+1"), row(3, type="image")])
                request.fulfill(json={
                    "ok": True, "items": items, "has_more": first,
                    "next_cursor": "time+id/encoded=" if first else "",
                })
                return True
            return False

        page, button = self.open_chat_for_export(intercept, csp=True)
        page.evaluate("S.conversationAuthorityProvider='jd-chat'")
        snapshot = "S.imMessages.map(m=>[m.id,m.text,m.revoked])"
        before = page.evaluate(snapshot)
        rows = self.download_chat_csv(page, button)
        self.assertEqual(page.evaluate(snapshot), before)
        self.assertEqual(len(rows), total)
        self.assertEqual([r[1] for r in rows], ["我（88001）" if i % 2 else "对方（88002）"
                                                for i in range(1, total + 1)])
        expected = [f"消息{i}" for i in range(1, total + 1)]
        expected[:5] = ['首条, "内容"\r\n下一行', "'=1+1", "[图片]", "收到", "收到"]
        expected[76] = "[消息已撤回]"
        self.assertEqual([r[-1] for r in rows], expected)
        self.assertTrue(all(q["peer"] == ["88002"] for q in provider + archive))
        self.assertEqual(provider[1]["before_seq"], [str(total - 99)])
        self.assertEqual(provider[1]["before"], [str(start + ((total - 99) // 5) * 1000)])
        self.assertEqual(provider[-1]["before_seq"], ["6"])
        self.assertEqual([q.get("cursor") for q in archive], [None, ["time+id/encoded="]])

    def test_chat_export_recovers_the_2830_boundary_by_verified_overlap(self):
        calls = []

        def row(seq):
            return {"id": f"m-{seq}", "sequence": str(seq), "timestamp": 1798691519123 + seq,
                    "from": "88002", "to": "88001", "type": "text", "text": f"消息{seq}"}

        def intercept(request, url):
            query = parse_qs(url.query)
            if url.path == "/api/im/messages" and query.get("export") == ["1"]:
                calls.append(query)
                count = int(query.get("before_seq", [2832])[0])
                page = {"ok": True, "provider": "jd-chat", "export_lookahead": 21, "has_more": True}
                if "export_probe" in query:
                    page.update(items=[row(2), row(1)], has_more=False, export_tail_verified=True)
                elif count == 2:
                    page.update(items=[], history_verified=False, has_more=False)
                else:
                    page["items"] = [row(i) for i in range(count - 1, max(count - 201, 1), -1)]
                request.fulfill(json=page)
                return True
            if url.path == "/api/archive/messages" and calls:
                request.fulfill(json={"ok": True, "items": [row(1)], "has_more": False})
                return True
            return False

        page, button = self.open_chat_for_export(intercept, csp=True)
        page.evaluate("S.conversationAuthorityProvider='jd-chat'; S.imArchiveLoadedPeers.add(S.activePeer)")
        rows = self.download_chat_csv(page, button)
        self.assertEqual([r[-1] for r in rows], [f"消息{i}" for i in range(1, 2832)])
        self.assertEqual(len(calls), 17)
        self.assertEqual(calls[-1]["before_seq"], ["3"])
        self.assertEqual(calls[-1]["export_probe"], ["1"])

    def test_chat_export_stalled_sequence_retries_by_the_same_clock_and_can_resume(self):
        calls, downloads = [], []
        start = 1798691519123

        def row(seq, offset):
            return {"id": f"m-{seq}", "sequence": seq, "timestamp": start + offset,
                    "from": "88002", "to": "88001", "type": "text", "text": f"消息{seq}"}

        def intercept(request, url):
            query = parse_qs(url.query)
            if url.path == "/api/im/messages" and query.get("export") == ["1"]:
                calls.append(query)
                stalled = len(calls) < 4
                request.fulfill(json={"ok": True, "provider": "jd-chat", "has_more": stalled,
                                      "items": [row(4, 10), row(3, 11)] if stalled else [row(2, 2)]})
                return True
            if url.path == "/api/archive/messages" and calls:
                request.fulfill(json={"ok": True, "items": [row(1, 1)], "has_more": False})
                return True
            return False

        page, button = self.open_chat_for_export(intercept, csp=True)
        page.evaluate("S.conversationAuthorityProvider='jd-chat'; S.imArchiveLoadedPeers.add(S.activePeer)")
        page.on("download", lambda download: downloads.append(download))
        button.click()
        dialog = page.locator("#chat-export-dialog")
        retry = dialog.get_by_role("button", name="继续读取")
        retry.wait_for()
        self.assertIn("2 条", dialog.inner_text())
        self.assertTrue(dialog.get_by_role("button", name="仅导出已归档记录").is_visible())
        self.assertTrue(dialog.evaluate("d => d.scrollWidth <= d.clientWidth + 1"))
        self.assertEqual(downloads, [])
        rows = self.download_chat_csv(page, retry)
        self.assertEqual([r[-1] for r in rows], ["消息1", "消息2", "消息3", "消息4"])
        self.assertEqual([q.get("before_seq") for q in calls], [None, ["3"], None, ["3"]])
        self.assertEqual([q.get("before") for q in calls], [None] + [[str(start + 11)]] * 3)

    def test_chat_export_archive_choice_is_explicit_and_does_not_mix_cloud_rows(self):
        calls, downloads = [], []

        def row(i):
            return {"id": f"m-{i}", "sequence": i, "timestamp": 1798691519123 + i,
                    "from": "88002", "to": "88001", "type": "text", "text": f"消息{i}"}

        def intercept(request, url):
            if url.path == "/api/im/messages" and parse_qs(url.query).get("export") == ["1"]:
                calls.append("provider")
                request.fulfill(json={"ok": True, "provider": "jd-chat", "has_more": True,
                                      "items": [row(5), {**row(4), "revoked": True}]})
                return True
            if url.path == "/api/archive/messages" and calls:
                calls.append("archive")
                request.fulfill(json={"ok": True, "items": [row(1), row(4)], "has_more": False})
                return True
            return False

        page, button = self.open_chat_for_export(intercept)
        page.evaluate("S.conversationAuthorityProvider='jd-chat'; S.imArchiveLoadedPeers.add(S.activePeer)")
        page.on("download", lambda file: downloads.append(file))
        button.click()
        dialog = page.locator("#chat-export-dialog")
        choice = dialog.get_by_role("button", name="仅导出已归档记录")
        choice.wait_for()
        self.assertEqual(downloads, [])
        self.assertNotIn("archive", calls)
        with page.expect_download(timeout=12000) as download:
            choice.click()
        file = download.value
        self.assertTrue(file.suggested_filename.startswith("chat_archive_only_"))
        with file.path().open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual([r[-1] for r in rows[1:]], ["消息1", "[消息已撤回]"])
        self.assertIn("仅含归档", page.locator("#toast").text_content())

    def test_chat_export_cancel_back_logout_and_late_previous_session_never_download(self):
        held, downloads = [], []

        def intercept(request, url):
            if url.path == "/api/im/export":
                held.append(request)
                return True
            return False

        page, button = self.open_chat_for_export(intercept)
        page.on("download", lambda file: downloads.append(file))
        dialog = page.locator("#chat-export-dialog")
        for action in ("cancel", "escape", "back", "late", "reset"):
            if not button.is_visible():
                page.locator(".chat-details summary").click()
            if action == "escape":
                page.evaluate("S.friendRemarks.set(S.activePeer, S.activePeerName + 'x'.repeat(160))")
            button.click()
            self.wait_for_held(page, held)
            dialog.wait_for()
            self.assertIn(NAME, dialog.inner_text())
            self.assertTrue(dialog.evaluate("d => d.scrollWidth <= d.clientWidth + 1"))
            request = held.pop()
            if action == "cancel":
                dialog.get_by_role("button", name="取消").click()
            elif action == "escape":
                page.keyboard.press("Escape")
            elif action == "back":
                page.evaluate("history.back()")
            elif action == "late":
                page.evaluate("S.sessionGeneration++")
                request.fulfill(json={
                    "ok": True, "format": "csv-page", "peer": "88002", "page": 1, "has_more": False,
                    "columns": ["时间", "内容"], "rows": [["2026-12-30", "旧账号消息"]],
                })
            else:
                page.evaluate("resetMessageSession()")
            dialog.wait_for(state="detached")
            if action != "late":
                request.abort()
            page.wait_for_function("!activeChatExport && !pendingLayerReturns.length")
            if action != "reset":
                self.assertEqual(page.evaluate("S.activePeer"), "88002")
            if action in ("cancel", "escape", "back"):
                self.assertTrue(page.locator(".chat-details summary").evaluate("e => e === document.activeElement"))
        self.assertEqual(downloads, [])

    def test_chat_export_interruption_does_not_download_visible_or_partial_rows(self):
        calls, downloads = [], []

        def intercept(request, url):
            if url.path != "/api/im/export":
                return False
            calls.append(request.request.post_data_json["page"])
            if calls[-1] == 1:
                request.fulfill(json={
                    "ok": True, "format": "csv-page", "peer": "88002", "page": 1, "has_more": True,
                    "columns": ["时间", "内容"], "rows": [["2026-12-30", "仅第一页"]],
                })
            else:
                request.fulfill(status=503, json={"ok": False})
            return True

        page, button = self.open_chat_for_export(intercept)
        page.on("download", lambda file: downloads.append(file))
        button.click()
        page.locator("#toast.error").wait_for()
        self.assertIn("没有下载文件", page.locator("#toast").text_content())
        self.assertEqual(calls, [1, 2, 2])
        self.assertEqual(downloads, [])
        self.assertTrue(button.is_enabled())

    def test_short_header_and_split_view(self):
        for width, height in [(320, 568), (375, 667), (641, 810), (768, 1024), (961, 720), (1280, 800)]:
            with self.subTest(width=width):
                page = self.open_page(width, height, mobile=width <= 960)
                page.locator(".conversation-card").first.wait_for()
                self.assertLess(page.locator(".pane-head h2").bounding_box()["height"], 30)
                self.assertTrue(page.locator(".conversation-layout").evaluate("e=>e.scrollWidth <= e.clientWidth + 1"))
                page.locator(".conversation-card").first.click()
                page.locator("#im-text").wait_for()
                title = page.locator(".chat-head h2")
                self.assertEqual(title.text_content(), NAME)
                self.assertLess(title.bounding_box()["height"], 30)
                self.assertTrue(page.locator(".chat-head").evaluate("e=>e.scrollWidth <= e.clientWidth + 1"))
                search = page.get_by_role("button", name="查找聊天记录", exact=True)
                self.assertTrue(search.is_visible())
                self.assertTrue(search.locator("svg[aria-hidden=true]").is_visible())
                self.assertGreaterEqual(search.bounding_box()["width"], 44)
                self.assertGreaterEqual(search.bounding_box()["height"], 44)
                self.assertEqual(search.inner_text(), "" if width <= 960 else "查找聊天记录")
                export = page.locator('[data-action="export-chat-record"]')
                self.assertTrue(export.is_hidden())
                page.locator(".chat-details summary").click()
                self.assertTrue(export.is_visible())
                self.assertEqual(export.inner_text(), "导出聊天记录")
                self.assertTrue(page.get_by_role("button", name="查看资料", exact=True).is_visible())
                self.assertIn("可能留下访客记录", page.locator(".chat-profile").inner_text())
                page.keyboard.press("Escape")
                self.assertTrue(export.is_hidden())
                if 641 <= width <= 960:
                    self.assertTrue(page.locator("#bottom-nav").is_visible())
                    self.assertLessEqual(page.locator(".chat-composer").evaluate("e=>e.getBoundingClientRect().bottom"),
                                         page.locator("#bottom-nav").bounding_box()["y"] + 1)

    def test_scheduled_bottom_frame_yields_to_a_gesture_before_the_scroll_event(self):
        page = self.open_page()
        page.locator(".conversation-card").first.click()
        page.locator("#im-log .chat-message-row").nth(10).wait_for()
        for gesture in ("wheel", "PageUp", "touchmove"):
            with self.subTest(gesture=gesture):
                # Two callbacks in one frame. The browser delivers the scroll
                # event only after both have had the opportunity to change top.
                result = page.evaluate("""gesture => new Promise(resolve => {
                    const log = document.getElementById("im-log");
                    requestAnimationFrame(() => {
                        const event = gesture === "wheel" ? new WheelEvent("wheel", {bubbles:true,deltaY:-240}) :
                            gesture === "PageUp" ? new KeyboardEvent("keydown", {bubbles:true,key:gesture}) :
                            new Event(gesture, {bubbles:true});
                        log.dispatchEvent(event);
                        log.scrollTop = 120;
                        requestAnimationFrame(() => requestAnimationFrame(() => {
                            const top = log.scrollTop, following = chatLogShouldFollowBottom(log);
                            scrollChatLogToBottom(log);
                            resolve([top, following, log.scrollTop, chatLogShouldFollowBottom(log)]);
                        }));
                    });
                    scrollChatLogToBottom(log);
                })""", gesture)
                self.assertEqual(result[:2], [120, False])
                self.assertGreater(result[2], 120)
                self.assertTrue(result[3])

    def test_keyboard_resizing_does_not_jump_to_latest_or_block_send(self):
        page = self.open_page()
        page.locator(".conversation-card").first.click()
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        page.locator("#im-text").fill("测试草稿")
        self.visual_viewport(page, 320, 50)
        log = page.locator("#im-log")
        log.evaluate("""e => {
          e.dispatchEvent(new WheelEvent('wheel',{bubbles:true,deltaY:-330}));
          e.scrollTop=120;
        }""")
        self.visual_viewport(page, 321, 49)
        self.assertAlmostEqual(log.evaluate("e=>e.scrollTop"), 120, delta=1)
        self.visual_viewport(page, 200, 70, 1.5)
        self.assertEqual(page.evaluate("document.documentElement.style.getPropertyValue('--app-viewport-height')"), "321px")
        self.visual_viewport(page, 321, 49)
        page.locator("#im-text").fill("多行草稿\n" * 8)
        send = page.locator(".chat-send-button").bounding_box()
        self.assertLessEqual(send["y"] + send["height"], 370.5)
        self.assertGreater(log.bounding_box()["height"], 24)

    @staticmethod
    def archive_hit(index, text, *, peer="88002", kind="text", media=None):
        return {
            "id": str(12000 + index), "peer_id": peer, "peer": peer,
            "conversation_name": NAME if peer == "88002" else "小河",
            "from_user_id": peer, "to_user_id": "88001", "direction": "in",
            "timestamp": int(time.time()) - 86400 - 90 * index,
            "type": kind, "kind": kind, "text": text, "media": media or {},
        }

    def test_chat_search_ime_group_drilldown_and_read_only_recent_messages(self):
        searches, reads, recent, held = [], [], [], []
        first = self.archive_hit(1, "很长的前文" * 10 + "书店 <b>靠窗</b>")
        items = [first, self.archive_hit(2, "那家书店"), self.archive_hit(3, "书店见", peer="88099")]

        def intercept(request, url):
            q = parse_qs(url.query)
            if url.path == "/api/archive/search":
                searches.append((q["q"][0], q.get("peer", [""])[0]))
                if q["q"] == ["旧的"]:
                    held.append(request)
                    return True
                rows = items if q["q"] == ["书店"] else []
                if "peer" in q:
                    rows = [r for r in rows if r["peer_id"] in q["peer"]]
                request.fulfill(json={"ok": True, "items": rows})
                return True
            if url.path == "/api/archive/messages" and q.get("limit") == ["30"]:
                recent.append(q["peer"][0])
                request.fulfill(json={"ok": True, "items": [first]})
                return True
            if url.path == "/api/im/read" or (url.path == "/api/im/messages" and "summary" not in q):
                reads.append(url.path)

        page = self.open_page(390, 844, intercept=intercept)
        page.locator(".conversation-card").first.wait_for()
        page.get_by_role("button", name="搜索聊天记录").first.click()
        field = page.locator("#message-search-input")
        self.assertLessEqual(page.locator("#message-search-results").bounding_box()["y"], 125)
        self.assertEqual(searches, [])
        field.evaluate("""e=>{
          e.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));
          e.value='jiu';
          e.dispatchEvent(new InputEvent('input',{bubbles:true,isComposing:true}));
        }""")
        self.assertTrue(page.evaluate("!S.messageSearchTimer && !S.messageSearchQuery"))
        field.evaluate("""e=>{e.value='旧的';e.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true}))}""")
        self.wait_for_held(page, held)
        field.fill("书店")
        field.press("Enter")
        groups = page.locator(".message-search-group")
        groups.first.wait_for()
        held[0].fulfill(json={"ok": True, "items": [self.archive_hit(4, "旧的结果")]})
        self.assertEqual(groups.count(), 2)
        self.assertEqual(groups.first.locator("mark").inner_text(), "书店")
        self.assertIn("<b>靠窗</b>", groups.first.inner_text())
        self.assertEqual(groups.first.locator("b").count(), 0)
        groups.first.tap()
        results = page.locator(".message-search-result")
        results.first.wait_for()
        self.assertEqual(results.count(), 2)
        page.evaluate("history.back()")
        groups.first.wait_for()
        self.assertEqual(field.input_value(), "书店")
        self.assertTrue(groups.first.evaluate("b=>b===document.activeElement"))
        self.assertEqual(searches, [("旧的", ""), ("书店", ""), ("书店", "88002")])
        field.fill("海边")
        field.press("Enter")
        person = page.locator(".message-search-person")
        person.wait_for()
        self.assertEqual(person.locator("mark").inner_text(), "海边")
        person.tap()
        results.first.wait_for()
        self.assertEqual(recent, ["88002"])
        self.assertEqual(field.input_value(), "")
        self.assertFalse(page.evaluate("Boolean(S.activePeer)"))
        self.assertEqual(reads, [])
        page.keyboard.press("Escape")
        self.assertEqual(field.input_value(), "海边")
        page.get_by_role("button", name="清空关键词").click()
        self.assertEqual(page.locator(".message-search-people h3").inner_text(), "最近聊天")

    def test_chat_search_dates_types_and_large_text_share_one_surface(self):
        searches = []
        # The general fixture is 100 seconds old. Just after midnight that
        # would correctly match "yesterday", invalidating this empty-state test.
        now = int(time.time())

        def intercept(request, url):
            if url.path == "/api/im/messages":
                request.fulfill(json={"ok": True, "items": [{
                    "id": "9900", "peer": "88002", "from_user_id": "88002", "to_user_id": "88001",
                    "type": "text", "text": "今天的消息", "timestamp": now,
                }]})
                return True
            if url.path == "/api/archive/search":
                searches.append(parse_qs(url.query, keep_blank_values=True))
                request.fulfill(json={"ok": True, "items": []})
                return True

        page = self.open_page(320, 568, intercept=intercept)
        page.clock.set_fixed_time(now)
        page.locator(".conversation-card").first.click()
        page.locator(".chat-head [data-action=open-conversation-message-search]").tap()
        page.locator(".message-search-result").first.wait_for()
        date = page.locator(".message-search-date")
        calendar = page.locator("#message-search-calendar")
        filters = page.locator(".message-search-filter")
        boxes = filters.evaluate_all("els => els.map(e=>e.getBoundingClientRect())")
        self.assertEqual(len(boxes), 4)
        self.assertTrue(all(b["y"] == boxes[0]["y"] and b["height"] >= 44 for b in boxes))
        date.tap()
        today = time.strftime("%Y-%m-%d", time.gmtime(now + 8 * 3600))
        yesterday = time.strftime("%Y-%m-%d", time.gmtime(now - 16 * 3600))
        self.assertEqual(calendar.locator("[aria-current=date]").get_attribute("data-date"), today)
        self.assertEqual(page.locator("#message-search-input").get_attribute("placeholder"), "当前聊天")
        self.assertTrue(calendar.locator(".search-month-days button").evaluate_all("""days=>
          days.length>=28 && days.every(day=>{
            const r=day.getBoundingClientRect();
            return r.width>=44 && r.height>=44 && r.left>=0 && r.right<=innerWidth;
          })"""))
        self.assertTrue(page.get_by_role("button", name="下个月").is_disabled())
        page.keyboard.press("ArrowLeft")
        self.assertEqual(page.evaluate("document.activeElement.dataset.date"), yesterday)
        page.keyboard.press("Escape")
        self.assertTrue(calendar.is_hidden())
        self.assertTrue(date.evaluate("e=>document.activeElement===e"))
        self.assertEqual(searches, [])
        date.tap()
        page.get_by_role("button", name="上个月").tap()
        self.assertTrue(page.get_by_role("button", name="下个月").is_enabled())
        page.get_by_role("button", name="昨天").tap()
        empty = page.locator(".message-search-empty")
        empty.wait_for()
        self.assertEqual(searches[-1]["date"], [yesterday])
        media = page.locator(".message-search-filter[data-kind=media]")
        media.tap()
        empty.wait_for()
        self.assertEqual(searches[-1]["kind"], ["media"])
        field = page.locator("#message-search-input")
        field.fill("照片")
        field.press("Enter")
        empty.wait_for()
        self.assertEqual(searches[-1], {
            "peer": ["88002"], "date": [yesterday], "kind": ["media"], "limit": ["200"], "q": ["照片"],
        })
        page.get_by_role("button", name="清空关键词").tap()
        empty.wait_for()
        self.assertEqual(searches[-1]["q"], [""])
        self.assertEqual(searches[-1]["date"], [yesterday])
        self.assertEqual(media.get_attribute("aria-pressed"), "true")
        page.evaluate("document.documentElement.style.fontSize='200%'")
        date.tap()
        self.assertTrue(page.locator(".message-search-pane").evaluate("""p=>
           [p,...p.querySelectorAll('.message-search-filters,button,.message-search-calendar')].every(
             e=>e.scrollWidth<=e.clientWidth+1)"""))
        page.get_by_role("button", name="不限日期").tap()
        empty.wait_for()
        self.assertEqual(searches[-1]["date"], [""])
        media.tap()
        page.locator(".message-search-result").first.wait_for()
        self.assertEqual(media.get_attribute("aria-pressed"), "false")
        self.assertEqual(len(searches), 5)
        page.evaluate("""()=>{
          S.messageSearchHistory=['很长的一条历史搜索词','咖啡','之前看过的那家书店'].map(
            query=>({peer:'88002',query}));
          refreshMessageSearchResults();
        }""")
        self.assertTrue(page.locator(".message-search-history").evaluate("""row=>
          row.scrollWidth<=row.clientWidth+1 && [...row.querySelectorAll('button')].every(
            b=>b.getBoundingClientRect().width>=44)"""))

    def test_chat_history_media_only_previews_thumbnails_and_keeps_private_items_closed(self):
        unexpected = []
        preview = "https://xbly.test/static/favicon.svg"
        private = "https://xbly.test/api/private/never-fetch"
        media = [
            self.archive_hit(1, "", kind="image", media={"thumbnail_url": preview, "url": private}),
            self.archive_hit(2, "", kind="video", media={"poster": preview, "url": private}),
            self.archive_hit(3, "", kind="flash", media={"url": private, "thumbnail_url": preview}),
            self.archive_hit(4, "", kind="image", media={"thumbnail_url": private, "url": private}),
        ]

        def intercept(request, url):
            if "private" in url.path or "flash" in url.path:
                unexpected.append(url.path)
            if url.path != "/api/archive/search":
                return
            kind = parse_qs(url.query)["kind"][0]
            rows = {
                "media": media,
                "file": [self.archive_hit(5, "", kind="file", media={"name": "路线.pdf", "size": 8192})],
                "link": [self.archive_hit(6, "路线 https://example.org/map")],
            }[kind]
            request.fulfill(json={"ok": True, "items": rows})
            return True

        page = self.open_page(390, 844, intercept=intercept)
        page.locator(".conversation-card").first.tap()
        page.locator(".chat-head [data-action=open-conversation-message-search]").tap()
        page.locator(".message-search-filter[data-kind=media]").tap()
        gallery = page.locator(".message-search-gallery")
        gallery.first.wait_for()
        self.assertEqual(gallery.locator("button").count(), 4)
        self.assertEqual(gallery.locator("img").count(), 2)
        self.assertEqual(gallery.locator("video, audio, a").count(), 0)
        self.assertEqual(gallery.get_by_role("button", name="闪图").locator("img").count(), 0)
        self.assertTrue(gallery.locator("img").evaluate_all("imgs=>imgs.every(i=>i.src.endsWith('/favicon.svg'))"))
        # Transparent areas in a thumbnail must not reveal the fallback label.
        first = gallery.locator("img").first
        first.evaluate("e => e.decode()")
        self.assertTrue(first.evaluate("e => getComputedStyle(e.previousElementSibling).visibility === 'hidden'"))
        first.evaluate("e => e.dispatchEvent(new Event('error'))")
        self.assertEqual(gallery.locator("img").count(), 1)
        self.assertEqual(gallery.locator("button:not(:has(img)) > span:visible").count(), 3)
        page.locator(".message-search-filter[data-kind=file]").tap()
        page.locator(".message-search-result").get_by_text("路线.pdf").wait_for()
        page.locator(".message-search-filter[data-kind=link]").tap()
        page.locator(".message-search-result").get_by_text("路线 https://example.org/map").wait_for()
        self.assertEqual(unexpected, [])

    def test_keyboard_action_takes_over_a_queued_search_alignment_even_at_the_bottom(self):
        rows = [self.archive_hit(i, "书店门口" if i == 12 else f"上下文第 {i} 条") for i in range(32)]

        def intercept(request, url):
            if url.path == "/api/archive/search":
                request.fulfill(json={"ok": True, "items": [rows[12]]})
            elif url.path == "/api/archive/messages" and "around=" in url.query:
                request.fulfill(json={"ok": True, "items": rows})
            else:
                return False
            return True

        p = self.open_page(320, 568, intercept=intercept)
        p.locator(".conversation-card").first.tap()
        p.wait_for_function("() => S.imMessageLoadedPeers.has('88002') && !S.imMessageLoadingPeers.size")
        p.locator(".chat-head [data-action=open-conversation-message-search]").tap()
        field = p.locator("#message-search-input")
        field.fill("书店")
        field.press("Enter")
        p.locator(".message-search-result").first.tap()
        p.locator("#im-log .is-search-target").get_by_text("书店门口", exact=True).wait_for()
        p.wait_for_function("() => chatSearchAnchor() && document.querySelectorAll('#im-log .chat-message-toggle').length >= 30")
        # A resize or an image above the search hit can queue a frame just
        # as Shift+Tab reveals the last message action. Make that race deterministic.
        p.evaluate("""() => {
          const log = $('im-log');
          log.addEventListener('focusin', () => {
            window.alignmentQueued = scheduleChatLogBottomMaintenance(log);
          }, {capture:true, once:true});
          $('im-text').focus();
        }""")
        for _ in range(6):
            p.keyboard.press("Shift+Tab")
            if p.evaluate("document.activeElement.matches('.chat-message-toggle')"):
                break
        self.assertTrue(p.evaluate("window.alignmentQueued"))
        p.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        self.assertTrue(p.evaluate("""() => {
          const log = $('im-log'), b = document.activeElement;
          const a = b.getBoundingClientRect(), r = log.getBoundingClientRect();
          return b === [...log.querySelectorAll('.chat-message-toggle')].at(-1) &&
            a.top >= r.top - 1 && a.bottom <= r.bottom + 1 && !chatSearchAnchor();
        }"""))
        p.get_by_role("button", name="返回结果", exact=True).click()
        self.assertEqual(field.input_value(), "书店")

    def test_chat_hit_navigation_restores_result_scroll_draft_and_original_reading_anchor(self):
        contexts = []
        hits = [self.archive_hit(i, f"周六看展 {i}") for i in range(18)]

        def intercept(request, url):
            if url.path == "/api/archive/search":
                request.fulfill(json={"ok": True, "items": hits})
                return True
            if url.path == "/api/archive/messages" and "around=" in url.query:
                contexts.append(request)
                return True

        page = self.open_page(375, 568, intercept=intercept)
        page.locator(".conversation-card").first.tap()
        chat = page.locator("#im-log")
        chat.get_by_text("一条测试消息 14", exact=True).wait_for()
        draft = page.locator("#im-text")
        draft.fill("还没发的草稿")
        draft.blur()
        page.wait_for_function("!S.imMessageLoadingPeers.size && S.messagePolicyReady")
        chat.evaluate("""l=>{
          cancelChatLogAutoScroll(l);
          l.scrollTop=120;
          l.dispatchEvent(new Event("scroll"));
        }""")
        page.locator("[data-chat-jump-latest]").wait_for()
        anchor = chat.get_by_text("一条测试消息 4", exact=True)
        top = anchor.bounding_box()["y"]
        opener = page.locator(".chat-head [data-action=open-conversation-message-search]")
        opener.tap()
        field = page.locator("#message-search-input")
        field.fill("看展")
        field.press("Enter")
        result = page.locator(".message-search-result").nth(11)
        result.wait_for()
        result.evaluate("e=>e.scrollIntoView({block:'center'})")
        results = page.locator("#message-search-results")
        scroll = results.evaluate("e=>e.scrollTop")
        self.assertGreater(scroll, 0)
        result.tap()
        self.wait_for_held(page, contexts)
        target = chat.locator(".is-search-target")
        self.assertIn("看展 11", target.inner_text())
        self.assertTrue(page.locator(".chat-back").is_hidden())
        self.assertEqual(page.locator(".chat-search-nav [role=status]").inner_text(), "12 / 18")
        layer = page.evaluate("history.state.bbwLayer")
        page.get_by_role("button", name="更早的结果").tap()
        self.wait_for_held(page, contexts, 2)
        self.assertIn("看展 12", target.inner_text())
        contexts[1].fulfill(json={"ok": True, "items": [self.archive_hit(40, "更早的上下文")]})
        chat.get_by_text("更早的上下文", exact=True).wait_for()
        contexts[0].fulfill(json={"ok": True, "items": [self.archive_hit(42, "过期的上下文")]})
        page.get_by_role("button", name="更新的结果").tap()
        self.wait_for_held(page, contexts, 3)
        self.assertEqual(page.evaluate("history.state.bbwLayer"), layer)
        self.assertIn("看展 11", target.inner_text())
        page.evaluate("history.back()")
        result.wait_for()
        contexts[2].fulfill(json={"ok": True, "items": [self.archive_hit(43, "退出后的上下文")]})
        self.assertTrue(result.evaluate("b=>b===document.activeElement"))
        self.assertAlmostEqual(scroll, results.evaluate("e=>e.scrollTop"), delta=2)
        self.assertEqual(field.input_value(), "看展")
        page.keyboard.press("Escape")
        self.assertTrue(opener.evaluate("e=>e===document.activeElement"))
        self.assertEqual(draft.input_value(), "还没发的草稿")
        self.assertNotIn("过期的上下文", chat.inner_text())
        self.assertNotIn("退出后的上下文", chat.inner_text())
        self.assertEqual(target.count(), 0)
        self.assertAlmostEqual(anchor.bounding_box()["y"], top, delta=2)
        opener.tap()
        repeat = page.locator("[data-action=repeat-message-search]")
        self.assertEqual(repeat.inner_text(), "看展")
        page.keyboard.press("Escape")
        page.locator(".chat-back").tap()
        page.locator("[data-action=open-global-message-search]").tap()
        self.assertEqual(repeat.count(), 0)

    def test_chat_search_centers_the_first_hit_until_the_reader_takes_over(self):
        held = {}
        rows = [self.archive_hit(i, "车站见" if i == 14 else f"路上 {i}") for i in range(30)]

        def intercept(request, url):
            if url.path == "/api/archive/search":
                request.fulfill(json={"ok": True, "items": [rows[14]]})
            elif url.path == "/api/archive/messages" and "around=" in url.query:
                held["around"] = request
            elif url.path == "/api/im/messages" and "summary=" not in url.query:
                held["live"] = request
            else:
                return
            return True

        page = self.open_page(390, 844, intercept=intercept)
        page.locator("[data-action=open-global-message-search]").tap()
        page.locator("#message-search-input").fill("车站")
        page.locator("#message-search-input").press("Enter")
        page.locator(".message-search-group").tap()
        self.wait_for_held(page, held, 2)
        log = page.locator("#im-log")
        self.assertEqual(log.locator(".chat-message-row").count(), 1)
        held["live"].fulfill(json={"ok": True, "items": rows})
        log.get_by_text("路上 0", exact=True).wait_for()
        self.assertTrue(log.evaluate("""l=>{
          const view=l.getBoundingClientRect(), hit=l.querySelector(".is-search-target .chat-line").getBoundingClientRect();
          return Math.abs(hit.top+hit.bottom-view.top-view.bottom)<5;
        }"""))
        log.evaluate("""l=>{
          l.dispatchEvent(new WheelEvent('wheel',{deltaY:-180,bubbles:true}));
          l.scrollTop-=180;
        }""")
        anchor = log.get_by_text("路上 16", exact=True)
        top = anchor.bounding_box()["y"]
        held["around"].fulfill(json={"ok": True, "items": [self.archive_hit(40, "更早的记录")]})
        log.get_by_text("更早的记录", exact=True).wait_for()
        self.assertAlmostEqual(top, anchor.bounding_box()["y"], delta=2)

    def test_global_single_hit_can_return_and_archive_failure_keeps_local_matches(self):
        searches = []
        long_hit = self.archive_hit(3, "很长的消息内容。" * 200 + "测试消息", peer="88099")

        def intercept(request, url):
            if url.path != "/api/archive/search":
                return
            searches.append(url.query)
            if len(searches) == 1:
                request.fulfill(status=503, json={"ok": False})
            else:
                request.fulfill(json={"ok": True, "items": [long_hit]})
            return True

        page = self.open_page(1280, 800, mobile=False, intercept=intercept)
        page.locator(".conversation-card").first.click()
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        page.locator("[data-action=open-global-message-search]").click()
        field = page.locator("#message-search-input")
        field.fill("测试消息")
        field.press("Enter")
        page.locator(".message-search-warning").wait_for()
        self.assertIn("仅显示已加载", page.locator(".message-search-warning").inner_text())
        self.assertEqual(page.locator(".message-search-group").count(), 1)
        page.locator("[data-action=retry-message-search]").click()
        single = page.locator('.message-search-group[data-uid="88099"]')
        single.wait_for()
        single.click()
        page.locator(".is-search-target").wait_for()
        self.assertEqual(page.evaluate("S.activePeer"), "88099")
        self.assertEqual(page.locator(".chat-search-nav").count(), 0)
        # An oversized bubble must land on the word, not on its midpoint.
        self.assertTrue(page.evaluate("""()=>{
          const log=$('im-log').getBoundingClientRect();
          const text=document.querySelector('.is-search-target .chat-message-text').lastChild;
          const range=new Range();
          range.setStart(text,text.length-4); range.setEnd(text,text.length);
          const word=range.getBoundingClientRect();
          return word.height>0 && word.top>=log.top && word.bottom<=log.bottom;
        }"""))
        page.get_by_role("button", name="返回结果").click()
        self.assertTrue(single.evaluate("b=>b===document.activeElement"))
        self.assertEqual(page.evaluate("S.activePeer"), "88002")
        self.assertEqual(len(searches), 2)
        self.assertEqual(field.input_value(), "测试消息")
        self.assertEqual(searches[0], searches[1])
        page.get_by_role("button", name="清空关键词").click()
        repeat = page.locator("[data-action=repeat-message-search]")
        repeat.click()
        single.wait_for()
        self.assertEqual(field.input_value(), "测试消息")
        self.assertEqual(searches[0], searches[2])
        page.get_by_role("button", name="清空关键词").click()
        page.get_by_role("button", name="清空最近搜索").click()
        self.assertEqual(repeat.count(), 0)
        self.assertFalse(page.evaluate("JSON.stringify([history.state,localStorage,sessionStorage]).includes('测试消息')"))

    def test_chat_search_orders_and_bounds_local_hits_and_merges_same_ids_per_peer(self):
        rows = [self.archive_hit(i, f"旅途笔记 {i}") for i in range(212)]
        other = {**self.archive_hit(0, "旅途笔记 另一个人", peer="88099"), "timestamp": int(time.time())}
        held = []

        def intercept(request, url):
            if url.path == "/api/im/messages":
                request.fulfill(json={"ok": True, "items": list(reversed(rows))})
                return True
            if url.path == "/api/archive/search":
                held.append(request)
                return True

        page = self.open_page(1280, 800, mobile=False, intercept=intercept)
        page.locator(".conversation-card").first.click()
        page.locator("#im-log").get_by_text("旅途笔记 0", exact=True).wait_for()
        page.locator("[data-action=open-global-message-search]").click()
        field = page.locator("#message-search-input")
        field.fill("旅途笔记")
        field.press("Enter")
        self.wait_for_held(page, held)
        self.assertEqual(page.evaluate("S.messageSearchResults.length"), 200)
        self.assertEqual(page.evaluate("S.messageSearchResults[0].text"), "旅途笔记 0")
        held[0].fulfill(json={"ok": True, "items": [other, rows[0], rows[1]]})
        page.wait_for_function("!S.messageSearchLoading")
        groups = page.locator(".message-search-group")
        self.assertEqual(groups.count(), 2)
        self.assertEqual(groups.first.get_attribute("data-uid"), "88099")
        self.assertTrue(page.locator(".message-search-limit").is_visible())
        self.assertEqual(page.evaluate("new Set(S.messageSearchResults.map(r=>r.peer+':'+r.id)).size"), 200)

    def test_global_search_keyboard_and_focus_restoration(self):
        page = self.open_page()
        trigger = page.locator('[data-action="open-global-message-search"]')
        trigger.click()
        page.locator("#message-search-input").focus()
        self.visual_viewport(page, 310, 75)
        box = page.locator(".message-search-view").bounding_box()
        self.assertAlmostEqual(box["y"], 75, delta=1)
        self.assertLessEqual(box["y"] + box["height"], 386)
        self.assertGreaterEqual(page.locator(".message-search-results").bounding_box()["height"], 95)
        self.assertLess(page.locator(".message-search-date span").bounding_box()["height"], 20)
        self.visual_viewport(page, 667, 0)
        page.locator('[data-action="message-search-back"]').click()
        self.assertTrue(trigger.evaluate("e=>e===document.activeElement"))

    def test_landscape_menu_fits_large_text_and_returns_focus_without_covering_the_inbox(self):
        page = self.open_page(568, 320)
        page.evaluate("document.documentElement.style.fontSize='200%'")
        opener = page.locator("#open-menu")
        close = page.locator("#close-menu")
        sidebar = page.locator("#sidebar")
        row = page.locator(".conversation-card").first
        row.wait_for()
        self.assertTrue(close.is_hidden())
        self.assertTrue(row.evaluate("""e=>{
            const list=e.closest('.conversation-list-pane').getBoundingClientRect();
            return e.querySelector('.conversation-title-line').getBoundingClientRect().bottom <= list.bottom;
        }"""))
        opener.click()
        page.wait_for_function("""() => document.activeElement.id === 'close-menu' &&
            document.querySelector('#sidebar').getBoundingClientRect().left >= -1""")
        self.assertTrue(page.locator(".app-main").evaluate("e=>e.inert"))
        self.assertTrue(sidebar.evaluate("""s=>{
            const r=s.getBoundingClientRect(), button=s.querySelector('#close-menu').getBoundingClientRect();
            return s.scrollWidth <= s.clientWidth + 1 && button.right <= r.right && button.height >= 44;
        }"""))
        sidebar.evaluate("e=>e.scrollTop=e.scrollHeight")
        self.assertTrue(close.evaluate("b=>b.getBoundingClientRect().top >= -1"))
        page.keyboard.press("Escape")
        close.wait_for(state="hidden")
        self.assertTrue(opener.evaluate("b=>document.activeElement === b"))
        self.assertFalse(page.locator(".app-main").evaluate("e=>e.inert"))
        opener.click()
        close.wait_for()
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_function("document.documentElement.dataset.navigationMode === 'bottom'")
        self.assertFalse(page.locator(".app-main").evaluate("e=>e.inert"))
        self.assertTrue(sidebar.evaluate("s=>s.inert"))
        self.assertTrue(page.locator("#drawer-mask").is_hidden())

    def test_landscape_with_safe_area_and_short_keyboard(self):
        page = self.open_page(844, 390)
        page.add_style_tag(content=":root {--safe-left:47px; --safe-right:47px; --safe-bottom:21px;}")
        page.locator(".conversation-card").first.click()
        page.locator(".chat-more-toggle").click()
        actions = page.locator(".chat-more-action")
        actions.first.wait_for()
        self.assertTrue(actions.evaluate_all("""items=>items.every(b=>{
            const r=b.getBoundingClientRect();
            return r.left >= 46 && r.right <= innerWidth - 46 && r.bottom <= innerHeight - 20;
        })"""))
        page.locator(".chat-more-toggle").click()
        page.locator("#im-text").fill("多行草稿\n" * 8)
        self.visual_viewport(page, 174, 20)
        send = page.locator(".chat-send-button").bounding_box()
        self.assertLessEqual(send["x"] + send["width"], 798)
        self.assertLessEqual(send["y"] + send["height"], 195)
        self.assertGreaterEqual(page.locator("#im-log").bounding_box()["height"], 24)

    def test_section_deep_link_has_visible_return_and_keyboard_switcher(self):
        page = self.open_page(route="settings")
        page.locator("#mine-page-title").wait_for()
        self.assertEqual(page.locator("#mine-page-title").inner_text(), "设置")
        page.locator(".mine-switcher summary").click()
        self.assertTrue(page.locator("#mine-tab-tasks").is_visible())
        page.keyboard.press("Escape")
        self.assertTrue(page.locator("#mine-tab-tasks").is_hidden())
        self.assertEqual(page.evaluate("location.hash"), "#/settings")
        page.get_by_role("button", name="返回我的").click()
        page.locator("#mine-tab-settings").wait_for()
        self.assertEqual(page.evaluate("location.hash"), "#/me")
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        self.assertEqual(page.locator('[data-action="logout"]').count(), 0)

    def test_fast_tab_return_discards_stale_busy_state(self):
        page = self.open_page(route="moments")
        tabs = page.locator(".moment-tabs button")
        tabs.first.wait_for()
        held = []
        page.route("**/api/moments/posts?*", lambda request: held.append(request))
        with page.expect_request("**/api/moments/posts?*"):
            tabs.nth(1).click()
        panel = page.locator("#moments-tab-panel")
        self.assertEqual(panel.get_attribute("aria-busy"), "true")
        tabs.first.click()
        self.assertIsNone(panel.get_attribute("aria-busy"))
        self.assertTrue(panel.evaluate("e=>getComputedStyle(e).pointerEvents !== 'none'"))
        self.assertTrue(tabs.first.is_enabled())
        self.assertEqual(tabs.first.get_attribute("aria-selected"), "true")
        self.assertEqual(len(held), 1)
        held[0].fulfill(json={"ok": True, "items": []})
        self.assertIsNone(panel.get_attribute("aria-busy"))

    def test_history_failure_is_retryable_not_empty(self):
        failed = {"/api/im/messages", "/api/archive/messages"}
        page = self.open_page(fail=failed)
        page.locator(".conversation-card").first.click()
        retry = page.get_by_role("button", name="重新加载", exact=True)
        retry.wait_for()
        self.assertIn("暂时无法加载", page.locator("#im-log").inner_text())
        failed.clear()
        retry.click()
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        self.assertFalse(retry.is_visible())

    def test_sync_uses_fresh_archive_during_provider_outage_without_ack_or_resend(self):
        calls = []
        failing = [False]

        def handle(r, url, event, summary):
            if url.path not in ("/api/im/conversations", "/api/im/messages", "/api/im/rest/send",
                                "/api/im/read", "/api/archive/messages", "/api/archive/conversations"):
                return
            calls.append(url.path)
            own = {**event(101), "from": "88001", "to": "88002", "text": "已发的回复",
                   "status": "sent", "client_message_id": "local-text-cold123", "provider": "tim"}
            if url.path.startswith("/api/archive/"):
                if url.path.endswith("messages"):
                    items = [event(100)]
                    if failing[0]:
                        items.append({**own, "sequence": ""})
                else:
                    items = [summary(100)]
                    if failing[0]:
                        items.append({**summary(99), "peer_id": "88099", "last_message": "其他会话"})
                r.fulfill(json={"ok": True, "items": items})
                return True
            if failing[0]:
                r.fulfill(status=502, json={"ok": False, "retry_after": 45})
                return True
            if url.path == "/api/im/messages":
                r.fulfill(headers={"X-XBLY-Archive": "accepted"}, json={"ok": True, "provider": "jd-chat",
                          "items": [event(100)] if calls.count(url.path) == 1 else [event(100), own]})
                return True

        p, _, _ = self.open_sync_fixture(handle)
        p.wait_for_function("!S.imArchiveLoadingPromises.size && !S.conversationArchivePromise")
        now = p.evaluate("Date.now()")
        p.clock.set_fixed_time(now / 1000)
        failing[0] = True
        p.evaluate("""async () => {
            await Promise.all([refreshConversationSummary({force:true}),
                               loadConversationMessages('88002', {force:true})]);
        }""")
        self.assertTrue(p.evaluate("S.imHistoryGapPeers.has('88002') && !!S.conversationNextRefreshAt"))
        before = len(calls)
        for sec in (3, 13, 15):
            p.clock.set_fixed_time((now + sec * 1000) / 1000)
            p.evaluate("async () => { await Promise.all([syncMessagesInBackground(),syncConversationSummaryInBackground()]); }")
        self.assertCountEqual(calls[before:], ["/api/archive/messages", "/api/archive/conversations"])
        self.assertEqual(p.locator("#im-log .chat-message-text").all_text_contents(), ["同步消息 100", "已发的回复"])
        self.assertTrue(p.evaluate("S.conversations.some(c=>conversationPeer(c)==='88099')"))
        self.assertEqual(p.evaluate("activeConversation().last_message"), "已发的回复")
        self.assertTrue(p.evaluate("S.imHistoryGapPeers.has('88002') && !!S.conversationNextRefreshAt"))
        self.assertEqual(p.evaluate("latestLoadedPeerMessageSequence('88002')"), 100)
        self.assertIn("列表更新延迟", p.locator("#conversation-sync-warning").text_content())
        p.evaluate("updateImConnectionStatus()")
        self.assertIn("历史更新延迟", p.locator("[data-chat-status-banner]").text_content())
        failing[0] = False
        p.clock.set_fixed_time((now + 46000) / 1000)
        p.evaluate("async () => { await Promise.all([syncMessagesInBackground(),syncConversationSummaryInBackground()]); }")
        self.assertEqual(p.evaluate("latestLoadedPeerMessageSequence('88002')"), 101)
        self.assertTrue(p.locator("#conversation-sync-warning").is_hidden())
        self.assertTrue(p.locator("[data-chat-status-banner]").is_hidden())
        self.assertEqual(p.locator("#im-log").get_by_text("已发的回复", exact=True).count(), 1)
        self.assertEqual(p.evaluate("activeConversation().last_message"), "已发的回复")
        self.assertNotIn("/api/im/rest/send", calls)

    def test_list_failure_recovers_on_next_sync_after_backoff(self):
        failed = {"/api/im/conversations", "/api/archive/conversations"}
        page = self.open_page(fail=failed)
        page.get_by_text("聊天列表暂时无法加载", exact=True).wait_for()
        self.assertEqual(page.locator(".conversation-list .welcome-state").count(), 0)
        failed.clear()
        page.evaluate("""() => {
          const now = Date.now.bind(Date);
          Date.now = () => now()+31000;
          window.dispatchEvent(new Event('online'));
        }""")
        page.locator(".conversation-card").first.wait_for()
        self.assertNotIn("暂时无法加载", page.locator(".conversation-list").inner_text())

    def test_list_existing_rows_recover_on_first_due_tick_not_the_normal_poll(self):
        calls = []

        def intercept(r, url):
            if url.path == "/api/im/conversations":
                calls.append(r)
                if len(calls) == 2:
                    r.fulfill(status=502, json={"ok": False, "retryable": True})
                    return True

        page = self.open_page(intercept=intercept)
        card = page.locator(".conversation-card").first
        card.wait_for()
        page.evaluate("""async () => {
          stopMessageSyncTimer();
          await S.conversationRefreshPromise;
          await refreshConversationSummary({force:true});
          await loadArchivedConversationSummary({force:true});
        }""")
        warning = page.locator("#conversation-sync-warning")
        self.assertTrue(warning.is_visible())
        self.assertIn("测试消息", card.inner_text())
        page.evaluate("""async () => {
          const now = Date.now();
          Date.now = () => now + 1000;
          await syncConversationSummaryInBackground();
        }""")
        self.assertEqual(len(calls), 2)
        page.evaluate("""async () => {
          const now = Date.now();
          Date.now = () => now + 8000;
          S.messageLastSummarySyncAt = Date.now();
          await Promise.all([syncConversationSummaryInBackground(), syncConversationSummaryInBackground()]);
        }""")
        self.assertEqual(len(calls), 3)
        self.assertFalse(warning.is_visible())
        self.assertIn("测试消息", card.inner_text())

    def test_list_broadcast_clears_cached_warning_and_beats_an_older_failed_request(self):
        page = self.open_page()
        page.locator(".conversation-card").first.wait_for()
        held = []
        page.route("**/api/im/conversations?*", lambda request: held.append(request))
        page.evaluate("""async () => {
          stopMessageSyncTimer();
          await Promise.all([S.conversationArchivePromise, S.conversationRefreshPromise]);
          refreshMessageConversationRegion({refreshList:true,refreshPane:false});
          window.testGoodSummary = () => ensureMessageSyncChannel().onmessage({data: {
            type:"conversations", account:messageSyncAccountId(), showAll:includesOlderConversations(),
            items:[], updatedAt:Date.now()
          }});
          void refreshConversationSummary({force:true});
        }""")
        self.wait_for_held(page, held)
        held[0].fulfill(status=502, json={"ok": False})
        warning = page.locator("#conversation-sync-warning")
        warning.wait_for()
        page.evaluate("testGoodSummary()")
        self.assertFalse(warning.is_visible())
        page.evaluate("void refreshConversationSummary({force:true})")
        self.wait_for_held(page, held, 2)
        page.evaluate("testGoodSummary()")
        held[1].fulfill(status=502, json={"ok": False})
        page.wait_for_function("!S.conversationRefreshPromise")
        self.assertFalse(warning.is_visible())
        self.assertEqual(page.evaluate("S.conversationNextRefreshAt"), 0)

    def test_list_retry_respects_provider_cooldown_and_manual_taps_are_coalesced(self):
        page = self.open_page()
        page.locator(".conversation-card").first.wait_for()
        held = []
        page.route("**/api/im/conversations?*", lambda request: held.append(request))
        page.evaluate("""async () => {
          stopMessageSyncTimer();
          await S.conversationRefreshPromise;
          void refreshConversationSummary({force:true});
        }""")
        self.wait_for_held(page, held)
        held[0].fulfill(status=429, headers={"Retry-After": "20"}, json={"ok": False, "retry_after": 18})
        warning = page.locator("#conversation-sync-warning")
        warning.wait_for()
        retry = warning.locator("button")
        self.assertTrue(retry.is_disabled())
        page.evaluate("""async () => {
          const now = Date.now();
          Date.now = () => now + 19000;
          await syncConversationSummaryInBackground({force:true});
        }""")
        self.assertEqual(len(held), 1)
        page.evaluate("""() => {
          const now = Date.now();
          Date.now = () => now + 2000;
          void syncConversationSummaryInBackground();
        }""")
        self.wait_for_held(page, held, 2)
        held[1].fulfill(status=502, json={"ok":False})
        warning.locator("button:enabled").wait_for()
        retry.click()
        self.wait_for_held(page, held, 3)
        self.assertTrue(retry.is_disabled())
        page.evaluate("void refreshConversationSummary({force:true})")
        held[2].fulfill(json={"ok":True, "items":[]})
        warning.wait_for(state="hidden")
        self.assertEqual(len(held), 3)

    def test_failed_page_reads_do_not_publish_empty_or_zero_values(self):
        for route, endpoint, restored in (
            ("me", "/api/profile/me", ".profile-summary-card"),
            ("social?tab=friends", "/api/social/friends", ".contact-surface .welcome-state"),
            ("social?tab=black", "/api/social/blacklist", ".social-filter-surface"),
            ("wallet", "/api/wallet", ".stats-grid"),
            ("tasks", "/api/tasks", "#task-result"),
            ("match", "/api/match/status", "#match-history"),
        ):
            with self.subTest(route=route):
                failed = {endpoint}
                page = self.open_page(route=route, fail=failed)
                page.locator(".page-root .error-state, .page-root .page-enter").first.wait_for()
                retry = page.locator('.error-state [data-action="refresh-route"]')
                self.assertTrue(retry.is_visible(), route)
                self.assertEqual(page.locator(restored).count(), 0)
                failed.clear()
                retry.click()
                page.locator(restored).wait_for(state="attached")
                self.assertFalse(retry.is_visible())

    def test_pending_list_is_not_empty_until_success(self):
        requests = []
        page = self.open_page(hold_list=requests)
        page.get_by_text("正在加载聊天列表…", exact=True).wait_for()
        self.assertEqual(page.locator(".conversation-list .welcome-state").count(), 0)
        self.wait_for_held(page, requests)
        page.wait_for_function("() => !S.conversationArchivePromise && S.conversationArchiveLoadedAt > 0")
        self.assertIn("正在加载聊天列表", page.evaluate("""() => {
            // Web Locks callback not yet entered, archive already resolved.
            const pending = S.conversationRefreshPromise;
            S.conversationRefreshPromise = null;
            try { return conversationListHtml(); }
            finally { S.conversationRefreshPromise = pending; }
        }"""))
        self.assertTrue(page.locator(".conversation-list [role=status]").is_visible())
        requests[0].fulfill(json={"ok": True, "items": []})
        page.get_by_text("最近 7 天没有会话", exact=True).wait_for()

    def test_temporary_history_range_uses_both_sources_without_saving_a_preference(self):
        requests, settings = [], []

        def intercept(request, url):
            if url.path == "/api/preferences/conversations" and request.request.method != "GET":
                settings.append(request.request.method)
            if url.path not in ("/api/archive/conversations", "/api/im/conversations"):
                return False
            recent = "since" in parse_qs(url.query)
            requests.append((url.path, recent))
            old = {"peer_id": "88002", "nickname": NAME, "last_message": "之前的聊天",
                   "timestamp": int(time.time()) - 9 * 86400}
            request.fulfill(json={"ok": True, "items": [] if recent else [old]})
            return True

        page = self.open_page(1366, 768, mobile=False, intercept=intercept)
        action = page.get_by_role("button", name="查看全部会话", exact=True)
        action.wait_for()
        self.assertTrue(page.locator(".chat-placeholder").is_hidden())
        self.assertEqual(page.locator("[data-action=open-contacts]:visible").count(), 1)
        preference = "localStorage.getItem(conversationPreferenceStorageKey(S.conversationPreferenceAccount))"
        saved = page.evaluate(preference)
        action.press("Enter")
        page.locator(".conversation-card").get_by_text("之前的聊天").wait_for()
        self.assertEqual(page.evaluate("document.activeElement.dataset.action"), "return-recent-conversations")
        page.locator(".unread-filter").click()
        page.get_by_text("没有未读消息", exact=True).wait_for()
        page.get_by_role("button", name="取消未读筛选").click()
        page.locator(".conversation-card").get_by_text("之前的聊天").wait_for()
        self.assertEqual(page.evaluate("[S.showAllConversations, S.previewAllConversations]"), [False, True])
        self.assertEqual(page.evaluate(preference), saved)
        page.locator("[data-action=return-recent-conversations]").click()
        action.wait_for()
        self.assertEqual(page.locator(".conversation-card").count(), 0)
        self.assertFalse(page.evaluate("includesOlderConversations()"))
        self.assertEqual(page.evaluate(preference), saved)
        self.assertFalse(settings)
        for path in ("/api/archive/conversations", "/api/im/conversations"):
            self.assertEqual([recent for source, recent in requests if source == path], [True, False, True])

    def test_incomplete_history_does_not_suggest_the_account_is_empty(self):
        failed = {"/api/archive/conversations"}

        def intercept(request, url):
            if url.path == "/api/im/conversations":
                request.fulfill(json={"ok": True, "items": []})
                return True
            return False

        page = self.open_page(fail=failed, intercept=intercept)
        page.get_by_text("历史会话暂时无法加载", exact=True).wait_for()
        self.assertEqual(page.locator(".welcome-state").count(), 0)
        failed.clear()
        page.get_by_role("button", name="立即重试").click()
        page.get_by_text("最近 7 天没有会话", exact=True).wait_for()

    def test_history_preview_cannot_repopulate_recent_list_after_return(self):
        held = []

        def intercept(request, url):
            if url.path not in ("/api/im/conversations", "/api/archive/conversations"):
                return False
            if "since" not in parse_qs(url.query):
                held.append(request)
            else:
                request.fulfill(json={"ok": True, "items": []})
            return True

        page = self.open_page(intercept=intercept)
        page.locator(".welcome-state [data-action=preview-all-conversations]").tap()
        self.wait_for_held(page, held, 2)
        page.locator("[data-action=return-recent-conversations]").tap()
        for request in held:
            request.fulfill(json={"ok": True, "items": [
                {"peer_id": "88002", "nickname": NAME, "timestamp": int(time.time())},
            ]})
        page.get_by_text("最近 7 天没有会话", exact=True).wait_for()
        self.assertEqual(page.locator(".conversation-card").count(), 0)

    def test_empty_history_and_empty_contacts_offer_direct_discovery(self):
        def intercept(request, url):
            if url.path == "/api/im/conversations":
                request.fulfill(json={"ok": True, "items": []})
                return True
            return False

        page = self.open_page(320, 568, intercept=intercept)
        page.get_by_text("最近 7 天没有会话", exact=True).wait_for()
        self.assertTrue(page.locator(".unread-filter").is_hidden())
        self.assertTrue(page.locator(".conversation-manage").is_hidden())
        for percent in (100, 125, 150, 200):
            page.evaluate("z => document.documentElement.style.fontSize = z + '%'", percent)
            self.assertTrue(page.get_by_role("button", name="搜索聊天记录", exact=True).is_visible())
            self.assertTrue(page.locator(".pane-head h2").evaluate("""el => {
                const title = document.createRange();
                title.selectNodeContents(el);
                const contacts = document.querySelector('.pane-head [data-action=open-contacts]');
                return el.offsetHeight <= parseFloat(getComputedStyle(el).lineHeight) + 1 &&
                    title.getBoundingClientRect().right + 4 <= contacts.getBoundingClientRect().left;
            }"""), percent)
            self.assertTrue(page.locator(".welcome-actions .btn.primary").evaluate("""el => {
                const rect = el.getBoundingClientRect();
                return rect.left >= 0 && rect.right <= innerWidth &&
                    rect.bottom <= document.querySelector('#bottom-nav').getBoundingClientRect().top;
            }"""), percent)
        page.evaluate("document.documentElement.style.fontSize = ''")
        page.locator(".welcome-state [data-action=preview-all-conversations]").tap()
        page.get_by_text("先认识一个人吧").wait_for()
        page.locator(".welcome-state [data-route=moments]").tap()
        page.locator("#community-title").wait_for()
        page.locator('#bottom-nav [data-route=msg]').tap()
        page.locator('[data-action=open-contacts]').tap()
        page.get_by_text("还没有好友", exact=True).wait_for()
        self.assertTrue(page.locator(".welcome-state [data-action=social-open-tab]").is_hidden())
        self.assertTrue(page.locator(".welcome-state [data-route=moments]").is_visible())
        page.locator(".welcome-state [data-route=nearby]").tap()
        page.locator("#discovery-tab-online").wait_for()
        page.locator(".discovery-empty-state").wait_for()
        self.assertTrue(page.locator(".discovery-result-head .visit-hint").is_hidden())
        self.assertEqual(page.locator(".discovery-empty-state button").count(), 1)
        page.locator(".discovery-empty-state [data-route=moments]").tap()
        page.locator("#moment-feed").get_by_text("暂时没有动态", exact=True).wait_for()
        page.locator("[data-action=moment-search-toggle]").tap()
        search = page.get_by_role("searchbox", name="搜索动态内容")
        search.fill("旧书店")
        search.press("Enter")
        page.locator("#moment-feed").get_by_text("没有找到相关动态", exact=True).wait_for()
        self.assertEqual(search.input_value(), "旧书店")
        page.locator("[data-action=moment-clear-search]").tap()
        page.locator("#moment-feed").get_by_text("暂时没有动态", exact=True).wait_for()

    def test_second_tab_failure_never_restores_a_pending_placeholder(self):
        failed = {"/api/tasks"}
        page = self.open_page(route="me", fail=failed)
        page.locator("#mine-tab-wallet").wait_for()
        held = []
        page.route("**/api/wallet", lambda request: held.append(request))
        with page.expect_request("**/api/wallet"):
            page.locator("#mine-tab-wallet").click()
        page.locator('#mine-tab-panel[aria-busy="true"]').wait_for()
        page.locator(".mine-switcher summary").click()
        page.locator("#mine-tab-tasks").click()
        retry = page.locator('#mine-tab-panel .error-state [data-action="refresh-route"]')
        retry.wait_for()
        held[0].fulfill(json={"ok": True, "items": []})
        self.assertEqual(page.evaluate("location.hash"), "#/tasks")
        self.assertNotIn("正在准备页面", page.locator("#mine-tab-panel").inner_text())
        failed.clear()
        retry.click()
        page.locator("#task-result").wait_for(state="attached")

    def test_compact_filters_and_feed_at_320(self):
        page = self.open_page(320, 568, route="nearby")
        page.locator(".discovery-filters summary").click()
        selects = page.locator(".discovery-filter-field select")
        selects.nth(2).select_option("35-44")
        self.assertEqual(page.evaluate("S.nearbyFilters.online.age"), "不限")
        positions = selects.evaluate_all("els => els.map(e => e.getBoundingClientRect().y)")
        self.assertEqual(positions[0], positions[2])
        page.get_by_role("button", name="应用筛选").click()
        page.locator(".filter-summary").wait_for()
        self.assertIn("35-44", page.locator(".filter-summary").inner_text())
        self.assertEqual(page.evaluate("S.nearbyFilters.online.age"), "35-44")
        self.assertTrue(selects.first.is_hidden())
        page.locator('#bottom-nav [data-route="moments"]').click()
        page.locator('[data-action="moment-search-toggle"]').click()
        search = page.locator(".moment-search input")
        search.wait_for()
        button = page.locator(".moment-search [type=submit]")
        self.assertAlmostEqual(search.bounding_box()["y"], button.bounding_box()["y"], delta=1)
        self.assertTrue(page.locator(".moment-tabs button").evaluate_all(
            "els=>els.length>2 && els.every(e=>e.offsetWidth>=44 && e.offsetHeight>=44)"
        ))
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth"))


    @staticmethod
    def set_keyboard_metrics(page, height, offset, *, notify=True):
        page.evaluate("""([height, offsetTop, notify]) => {
          const v=window.visualViewport;
          for (const [key,value] of Object.entries({height, offsetTop})) {
            Object.defineProperty(v,key,{configurable:true,value});
          }
          Object.defineProperty(v,"pageTop",{configurable:true,get:()=>window.scrollY + offsetTop});
          if (notify) v.dispatchEvent(new Event('resize'));
        }""", [height, offset, notify])

    def open_mobile_chat(self, width=393, height=750):
        page = self.open_page(width, height)
        page.locator(".conversation-card").first.tap()
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        return page, page.locator("#im-text")

    def test_returning_to_a_draft_preserves_initial_newlines_and_shows_the_last_line_without_focus(self):
        page, field = self.open_mobile_chat(320, 568)
        page.evaluate("document.documentElement.style.fontSize = '200%'")
        draft = "\n\n" + "先选好时间和地点。\n" * 8 + "记得带相机。"
        field.fill(draft)
        field.evaluate("e=>{ e.setSelectionRange(e.value.length,e.value.length); e.scrollTop=e.scrollHeight }")
        page.locator(".chat-back").tap()
        card = page.locator('.conversation-card[data-uid="88002"]')
        card.locator(".conversation-draft").wait_for()
        self.assertNotIn("记得带相机", card.inner_text())
        card.tap()
        field.wait_for()
        self.assertEqual(field.input_value(), draft)
        self.assertTrue(field.evaluate("""e => document.activeElement !== e &&
          e.selectionStart === e.value.length && e.scrollHeight > e.clientHeight &&
          e.scrollHeight - e.clientHeight - e.scrollTop < 3"""))
        field.focus()
        page.keyboard.insert_text("明早见。")
        self.assertEqual(field.input_value(), draft + "明早见。")
        self.assertNotIn("记得带相机", page.evaluate("JSON.stringify(history.state)"))

    def test_switching_chats_restores_each_caret_without_replacing_a_previous_selection(self):
        def intercept(route, url):
            if url.path == "/api/im/conversations":
                route.fulfill(json={"ok": True, "items": [
                    {"peer_id": uid, "nickname": name, "timestamp": int(time.time()) - 60}
                    for uid, name in [("88002", NAME), ("88099", "春日")]
                ]})
                return True
            if url.path == "/api/im/messages":
                route.fulfill(json={"ok": True, "items": []})
                return True

        page = self.open_page(1280, 800, mobile=False, intercept=intercept)
        field = page.locator("#im-text")

        def open_thread(uid):
            page.locator(f'.conversation-card[data-uid="{uid}"]').click()
            page.wait_for_function("uid=>S.activePeer===uid && S.messagePolicyReady", arg=uid)
            field.wait_for()

        open_thread("88002")
        field.fill("周六车站见。")
        field.evaluate("e=>e.setSelectionRange(2,2)")
        open_thread("88099")
        self.assertEqual(field.input_value(), "")
        field.fill("在河边等你。")
        field.evaluate("e=>e.setSelectionRange(1,3)")
        page.evaluate("refreshMessageConversationRegion({refreshList:false})")
        self.assertEqual(field.evaluate("e=>[e.selectionStart,e.selectionEnd]"), [1, 3])
        open_thread("88002")
        self.assertTrue(field.evaluate("e=>e===document.activeElement"))
        page.keyboard.insert_text("九点")
        self.assertEqual(field.input_value(), "周六九点车站见。")
        open_thread("88099")
        # Switching back must not leave a live selection that the next keystroke deletes.
        page.keyboard.insert_text("一起")
        self.assertEqual(field.input_value(), "在河边一起等你。")
        field.fill("")
        open_thread("88002")
        page.keyboard.insert_text("半")
        self.assertEqual(field.input_value(), "周六九点半车站见。")
        open_thread("88099")
        self.assertEqual(field.input_value(), "")

    def test_empty_editor_fits_the_first_frame_after_text_zoom_and_clearing_a_draft(self):
        page, field = self.open_mobile_chat(320, 480)
        field.fill("先写几行\n再清空\n下一行")
        field.fill("")
        frames = field.evaluate("""async input => {
          const log = document.getElementById("im-log");
          const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
          const measure = () => [input.clientHeight, parseFloat(getComputedStyle(input).lineHeight),
            input.getBoundingClientRect().top, log.clientHeight];
          const samples = [];
          for (const size of [20, 24, 32, 16]) {
            document.documentElement.style.fontSize = size + "px";
            const atResize = measure();
            await frame(); await frame(); await frame();
            samples.push([size, atResize, measure()]);
          }
          return samples;
        }""")
        for size, first, settled in frames:
            self.assertGreaterEqual(first[0] + 1, first[1], size)
            self.assertEqual(first, settled, size)

    def test_large_text_preserves_chat_identity_and_space_to_type_at_320(self):
        page, field = self.open_mobile_chat(320, 568)
        page.evaluate("() => rememberPeerPresence([{uid:'88002',status:'online'}])")
        page.locator(".chat-head-copy .presence-badge").wait_for()
        for percent in (150, 200):
            page.evaluate("z => document.documentElement.style.fontSize = z + '%'", percent)
            field.fill("这是我在桥边拍的照片。")
            self.assertTrue(page.locator(".chat-head").evaluate("""head => {
              const name = head.querySelector('h2');
              const dot = head.querySelector('.presence-badge').getBoundingClientRect();
              const actions = head.querySelector('.chat-head-actions').getBoundingClientRect();
              return name.offsetWidth >= parseFloat(getComputedStyle(name).fontSize) &&
                dot.right < actions.left && actions.right <= innerWidth;
            }"""), percent)
            self.assertTrue(field.evaluate("""el => {
              const css = getComputedStyle(el);
              const available = el.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight);
              return available >= 3 * parseFloat(css.fontSize);
            }"""), percent)

    def assert_composer_in_view(self, page, height, offset):
        target = """([h,y]) => {
          const area=document.querySelector('.page-root.message-route').getBoundingClientRect();
          const input=document.querySelector('#im-text');
          const field=input.getBoundingClientRect();
          const last=document.querySelector('#im-log .chat-message-row:last-child').getBoundingClientRect();
          const log=document.querySelector('#im-log').getBoundingClientRect();
          return Math.abs(area.top-y)<2 && Math.abs(area.bottom-(y+h))<2 &&
                 field.top>=y && field.bottom<=y+h && last.top>=log.top-1 && last.bottom<=log.bottom+1 &&
                 document.elementFromPoint(field.x+field.width/2,field.y+field.height/2)===input;
        }"""
        try:
            page.wait_for_function(target, arg=[height, offset], timeout=2500)
        except Exception as error:
            layout = page.evaluate("""() => {
              const box=s=>document.querySelector(s)?.getBoundingClientRect().toJSON();
              return {y:scrollY, viewport:[visualViewport.height, visualViewport.offsetTop, visualViewport.pageTop],
                mode:document.documentElement.className, focus:document.activeElement?.id,
                pane:box('.page-root.message-route'), field:box('#im-text'),
                bounds:box('#im-log'), last:box('#im-log .chat-message-row:last-child'),
                scrollTop:document.getElementById('im-log')?.scrollTop,
                scrollHeight:document.getElementById('im-log')?.scrollHeight,
                follow:chatLogShouldFollowBottom(document.getElementById('im-log')),
                userScroll:chatLogHasRecentUserScrollIntent(document.getElementById('im-log')),
                beforeGuard:typeof CHAT_LOG_KEYBOARD_SETTLING_UNTIL!=="undefined" ? (CHAT_LOG_KEYBOARD_SETTLING_UNTIL.get(document.getElementById('im-log'))||0)-Date.now() : null};
            }""")
            self.fail(f"Expected the chat and editor inside viewport y={offset}..{offset+height}: {layout} ({type(error).__name__})")

    def test_notification_is_reachable_while_typing_and_dismiss_keeps_keyboard_and_draft(self):
        for width, height, visible, offset in ((375, 750, 252, 84), (812, 375, 155, 35)):
            with self.subTest(width=width):
                page, editor = self.open_mobile_chat(width, height)
                editor.tap()
                editor.fill("正在写的草稿")
                self.set_keyboard_metrics(page, visible, offset)
                page.wait_for_function("document.documentElement.classList.contains('keyboard-visible')")
                page.evaluate("""() => {
                  window.editorTop = $('im-text').getBoundingClientRect().top;
                  notifyIncomingMessage({peer:'88099', name:'另一位好友', preview:'晚上好', sequence:102});
                }""")
                close = page.locator('[data-action="dismiss-message-notice"]')
                close.wait_for()
                self.assertTrue(close.evaluate("""(btn, offset) => {
                  const b=btn.getBoundingClientRect(), notice=$('message-notice').getBoundingClientRect();
                  const field=$('im-text').getBoundingClientRect();
                  return b.height >= 44 && notice.top >= offset && notice.bottom <= field.top &&
                    Math.abs(field.top - editorTop) < 1 && document.elementFromPoint(b.x+b.width/2, b.y+b.height/2) === btn;
                }""", offset))
                close.tap()
                self.assertTrue(editor.evaluate("el => el === document.activeElement"))
                self.assertEqual(editor.input_value(), "正在写的草稿")
                self.assertFalse(page.locator("#message-notice").is_visible())

    def test_ios_text_zoom_keeps_latest_visible_when_editor_height_stays_the_same(self):
        page, field = self.open_mobile_chat(320, 568)
        field.tap()
        self.set_keyboard_metrics(page, 245, 20)
        field.fill("草稿")
        self.assert_composer_in_view(page, 245, 20)
        height = field.evaluate("e => e.offsetHeight")
        page.evaluate("""() => {
          // The keyboard's initial settling timers must not mask a lost bottom anchor.
          cancelChatLogScheduledScroll(document.getElementById('im-log'));
          document.documentElement.style.fontSize = '150%';
        }""")
        self.assert_composer_in_view(page, 245, 20)
        self.assertEqual(field.evaluate("e => e.offsetHeight"), height)

    def test_ios_typing_within_a_line_never_moves_the_message_log(self):
        page, field = self.open_mobile_chat(393, 852)
        field.tap()
        self.set_keyboard_metrics(page, 395, 73)
        self.assert_composer_in_view(page, 395, 73)
        for lines in (3, 7):
            with self.subTest(lines=lines):
                draft = "第一行\n" * (lines - 1) + "周"
                field.fill(draft)
                self.assert_composer_in_view(page, 395, 73)
                # A settled screenshot misses WebKit clamping scrollTop during a
                # height measurement and the bottom follower undoing it next frame.
                positions = field.evaluate("""async input => {
                  const log = document.getElementById('im-log');
                  const sample = () => [log.scrollTop, input.offsetHeight, input.getBoundingClientRect().bottom];
                  const draft = input.value;
                  const trace = [sample()];
                  const record = () => trace.push(sample());
                  log.addEventListener('scroll', record);
                  for (const text of ['m', 'mo', '末', '末见']) {
                    input.value = draft + text;
                    input.dispatchEvent(new InputEvent('input', {bubbles:true, isComposing:/^[a-z]/.test(text)}));
                    record();
                    await new Promise(requestAnimationFrame);
                    record();
                  }
                  log.removeEventListener('scroll', record);
                  return trace;
                }""")
                self.assertEqual(field.input_value(), draft + "末见")
                self.assertTrue(all(row == positions[0] for row in positions), positions)
                self.assert_composer_in_view(page, 395, 73)

    def test_ios_pinyin_wrap_only_shrinks_when_the_candidate_is_committed(self):
        page, field = self.open_mobile_chat(375, 812)
        field.tap()
        self.set_keyboard_metrics(page, 380, 62)
        self.assert_composer_in_view(page, 380, 62)
        heights = field.evaluate("""async input => {
          const prefix = '今天下午我们';
          const long = 'zhongwenshurufaceshi';
          const heights = [input.offsetHeight];
          input.dispatchEvent(new CompositionEvent('compositionstart', {bubbles:true}));
          for (const data of [long, 'z', long, '走']) {
            input.value = prefix + data;
            input.dispatchEvent(new InputEvent('input', {
              bubbles:true, isComposing:true, inputType:'insertCompositionText', data
            }));
            await new Promise(requestAnimationFrame);
            heights.push(input.offsetHeight);
          }
          input.dispatchEvent(new CompositionEvent('compositionend', {bubbles:true, data:'走'}));
          await new Promise(requestAnimationFrame);
          heights.push(input.offsetHeight);
          return heights;
        }""")
        self.assertGreater(heights[1], heights[0])
        self.assertEqual(heights[1:-1], [heights[1]] * 4)
        self.assertEqual(heights[-1], heights[0])
        self.assertEqual(field.input_value(), "今天下午我们走")
        self.assert_composer_in_view(page, 380, 62)

    def test_ios_typing_ignores_a_spurious_keyboard_frame_but_accepts_a_real_resize(self):
        page, field = self.open_mobile_chat(393, 852)
        field.tap()
        self.set_keyboard_metrics(page, 395, 73)
        self.assert_composer_in_view(page, 395, 73)
        # WKWebView can briefly report the whole layout viewport or stale
        # page coordinates while the IME still owns the same editor.
        trace = field.evaluate("""async input => {
          const pane = document.querySelector('.page-root.message-route');
          const v = visualViewport;
          const trace = [];
          for (const [height, offsetTop, pageTop] of [
            [395,73,0], [395,73,73], [852,0,0], [395,73,73], [443,73,73], [395,73,73],
          ]) {
            for (const [key,value] of Object.entries({height,offsetTop,pageTop})) {
              Object.defineProperty(v,key,{configurable:true,value});
            }
            v.dispatchEvent(new Event('resize'));
            v.dispatchEvent(new Event('scroll'));
            input.dispatchEvent(new InputEvent('input',{bubbles:true,isComposing:true}));
            await new Promise(requestAnimationFrame);
            const r = pane.getBoundingClientRect();
            trace.push([r.top, r.bottom, document.activeElement === input]);
          }
          return trace;
        }""")
        self.assertEqual(trace, [[73, 468, True]] * len(trace))
        self.set_keyboard_metrics(page, 332, 48)
        self.assert_composer_in_view(page, 332, 48)
        self.set_keyboard_metrics(page, 852, 0)
        self.assert_composer_in_view(page, 852, 0)

    def test_ios_keyboard_rejects_multi_frame_height_and_pan_bursts_during_typing(self):
        p, field = self.open_mobile_chat(393, 852)
        field.tap()
        self.set_keyboard_metrics(p, 395, 73)
        self.assert_composer_in_view(p, 395, 73)
        # A second animation frame can repeat the same wrong geometry.
        # A final screenshot would miss the jump to fullscreen and back.
        frames = field.evaluate("""async input => {
          const pane = document.querySelector('.page-root.message-route');
          const log = document.getElementById('im-log');
          const last = log.querySelector('.chat-message-row:last-child');
          const sample = () => [pane.getBoundingClientRect().top,
            input.getBoundingClientRect().bottom, last.getBoundingClientRect().bottom,
            log.scrollTop, document.activeElement === input, getComputedStyle(pane).position];
          const frames = [sample()];
          input.dispatchEvent(new CompositionEvent('compositionstart', {bubbles:true}));
          let n=0;
          for (const [height,offsetTop,pageTop,count=3] of [
            [852,0,0], [395,73,73], [443,73,73,10], [395,73,73],
            [395,0,73], [395,73,73], [395.5,72.5,73], [395,73,73]
          ]) {
            for (const [key,value] of Object.entries({height,offsetTop,pageTop})) {
              Object.defineProperty(visualViewport,key,{configurable:true,value});
            }
            input.value = "周" + "m".repeat(++n);
            input.dispatchEvent(new InputEvent("input",{bubbles:true,isComposing:true}));
            for (let i=0;i<count;i++) {
              visualViewport.dispatchEvent(new Event('resize'));
              visualViewport.dispatchEvent(new Event('scroll'));
              await new Promise(requestAnimationFrame);
              frames.push(sample());
            }
          }
          input.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true}));
          return frames;
        }""")
        for frame in frames:
            self.assertEqual(frame, frames[0])
        self.assertEqual(field.input_value(), "周" + "m" * 8)
        self.assert_composer_in_view(p, 395, 73)

    def test_ios_opening_keyboard_does_not_amplify_one_document_scroll(self):
        p, field = self.open_mobile_chat(393, 852)
        p.add_style_tag(content="html {min-height: 1200px;}")
        field.tap()
        self.set_keyboard_metrics(p, 395, 73)
        self.assert_composer_in_view(p, 395, 73)
        # WebKit may anchor the document to the focused editor, compensating
        # every adjustment of the pane's top with another document scroll.
        frames = field.evaluate("""async input => {
          const pane = document.querySelector('.page-root.message-route');
          const start = input.getBoundingClientRect().bottom;
          window.scrollTo(0, 60);
          window.dispatchEvent(new Event("scroll"));
          const frames = [];
          for (let i=0; i<12; i++) {
            await new Promise(requestAnimationFrame);
            frames.push([window.scrollY, pane.getBoundingClientRect().top,
              input.getBoundingClientRect().bottom - start]);
          }
          return frames;
        }""")
        self.assertEqual(frames, [[60, 73, 0]] * len(frames))
        self.assert_composer_in_view(p, 395, 73)

    def test_ios_keyboard_holds_a_suspect_resize_but_follows_real_document_scroll(self):
        p, field = self.open_mobile_chat(393, 852)
        p.add_style_tag(content="html {min-height: 1200px;}")
        field.tap()
        self.set_keyboard_metrics(p, 395, 73)
        self.assert_composer_in_view(p, 395, 73)
        frames = field.evaluate("""async input => {
          const pane = document.querySelector('.page-root.message-route');
          const rows = [];
          for (const [y,height] of [[60,852],[100,0],[40,852]]) {
            window.scrollTo(0,y);
            Object.defineProperty(visualViewport,'height',{configurable:true,value:height});
            Object.defineProperty(visualViewport,'offsetTop',{configurable:true,value:0});
            window.dispatchEvent(new Event('scroll'));
            visualViewport.dispatchEvent(new Event('resize'));
            await new Promise(requestAnimationFrame);
            rows.push([window.scrollY, pane.getBoundingClientRect().top, pane.getBoundingClientRect().height]);
          }
          // The browser silently corrects its metrics. A pending timer must
          // re-read the live viewport, not commit a captured fullscreen size.
          Object.defineProperty(visualViewport,'height',{configurable:true,value:395});
          Object.defineProperty(visualViewport,'offsetTop',{configurable:true,value:73});
          return rows;
        }""")
        self.assertEqual(frames, [[60, 73, 395], [100, 73, 395], [40, 73, 395]])
        p.wait_for_timeout(400)
        self.assert_composer_in_view(p, 395, 73)
        # A genuine persistent keyboard change needs no further input event.
        self.set_keyboard_metrics(p, 338, 43)
        self.assert_composer_in_view(p, 338, 43)
        # A blank viewport at blur must not strand the pane above the keyboard.
        self.set_keyboard_metrics(p, 0, 0)
        field.blur()
        self.assert_composer_in_view(p, 852, 0)

    def test_ios_keyboard_repeated_resize_and_typing_cannot_starve_a_real_change(self):
        p, field = self.open_mobile_chat(393, 852)
        field.tap()
        self.set_keyboard_metrics(p, 395, 73)
        self.assert_composer_in_view(p, 395, 73)
        # An actual change of keyboard can keep dispatching identical resize
        # events during continuous typing. It must settle without a blur.
        changes = field.evaluate("""async input => {
          const pane = document.querySelector('.page-root.message-route');
          const geometry = () => {
            const r = pane.getBoundingClientRect();
            return [r.top, r.height, document.activeElement === input];
          };
          const changes = [geometry()];
          for (const [key,value] of Object.entries({height:338,offsetTop:43,pageTop:43})) {
            Object.defineProperty(visualViewport,key,{configurable:true,value});
          }
          const start = performance.now();
          while (performance.now() - start < 1800) {
            input.value = input.value === "周" ? "周末" : "周";
            input.dispatchEvent(new InputEvent("input",{bubbles:true}));
            visualViewport.dispatchEvent(new Event("resize"));
            await new Promise(requestAnimationFrame);
            const rect = geometry();
            if (rect.some((value,i) => value !== changes.at(-1)[i])) changes.push(rect);
            if (rect[1] === 338) break;
          }
          return changes;
        }""")
        self.assertEqual(changes, [[73, 395, True], [43, 338, True]])
        self.assert_composer_in_view(p, 338, 43)

    def test_ios_marked_text_keeps_its_height_across_mixed_input_flags(self):
        p, field = self.open_mobile_chat(375, 812)
        field.tap()
        self.set_keyboard_metrics(p, 380, 62)
        self.assert_composer_in_view(p, 380, 62)
        heights = field.evaluate("""async input => {
          const heights = [input.offsetHeight];
          input.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));
          for (const composing of [true, false, true, false]) {
            input.value = '今天下午我们' + (composing ? 'zhongwenshurufaceshi' : '走');
            input.dispatchEvent(new InputEvent('input',{
              bubbles:true,isComposing:composing,inputType:'insertCompositionText'
            }));
            await new Promise(requestAnimationFrame);
            heights.push(input.offsetHeight);
          }
          input.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true,data:'走'}));
          await new Promise(requestAnimationFrame);
          return [...heights, input.offsetHeight];
        }""")
        self.assertGreater(heights[1], heights[0])
        self.assertEqual(heights[1:-1], [heights[1]] * 4)
        self.assertEqual(heights[-1], heights[0])
        self.assertEqual(field.input_value(), "今天下午我们走")
        self.assert_composer_in_view(p, 380, 62)

    def test_ios_tapping_send_keeps_the_keyboard_but_a_late_result_cannot_reopen_it(self):
        sends = []

        def intercept(request, url):
            if url.path == "/api/im/rest/send":
                sends.append(request.request.post_data_json["text"])
                request.fulfill(json={"ok": True, "message_id": f"sent-{len(sends)}",
                                      "timestamp": int(time.time() * 1000)})
                return True

        p = self.open_page(393, 852, intercept=intercept)
        p.locator(".conversation-card").first.tap()
        p.wait_for_function("() => S.imMessageLoadedPeers.has('88002') && S.messagePolicyReady")
        field = p.locator("#im-text")
        field.tap()
        self.set_keyboard_metrics(p, 395, 73)
        self.assert_composer_in_view(p, 395, 73)
        field.evaluate("""e => {
          window.editorBlurs = 0;
          e.addEventListener("blur", () => ++editorBlurs);
        }""")
        field.fill("第一行\n第二行")
        send = p.locator(".chat-send-button")
        send.tap()
        self.wait_for_held(p, sends)
        self.assertEqual(field.input_value(), "")
        self.assertEqual(p.evaluate("editorBlurs"), 0)
        self.assert_composer_in_view(p, 395, 73)

        # No second tap to focus. Dismissing the keyboard manually while
        # the next send is waiting must still be respected.
        p.keyboard.insert_text("接着写")
        self.assertEqual(field.input_value(), "接着写")
        p.evaluate("""() => {
          const check = ensurePrivateChatPermission;
          const gate = new Promise(done => { window.finishWait = done; });
          ensurePrivateChatPermission = async peer => {
            await gate;
            return check(peer);
          };
        }""")
        send.tap()
        p.wait_for_function("() => S.imSubmittingDrafts.size === 1")
        field.blur()
        self.set_keyboard_metrics(p, 852, 0)
        p.evaluate("finishWait()")
        self.wait_for_held(p, sends, 2)
        self.assertEqual(sends, ["第一行\n第二行", "接着写"])
        self.assertFalse(field.evaluate("e => e === document.activeElement"))
        self.assert_composer_in_view(p, 852, 0)

    def test_ios_keyboard_geometry_arrives_without_resize_event(self):
        page, input = self.open_mobile_chat()
        input.tap()
        page.wait_for_timeout(160)
        self.set_keyboard_metrics(page, 252, 84, notify=False)
        self.assert_composer_in_view(page, 252, 84)

    def test_ios_zero_height_does_not_snap_back_over_keyboard(self):
        page, input = self.open_mobile_chat()
        input.tap()
        self.set_keyboard_metrics(page, 260, 78)
        self.assert_composer_in_view(page, 260, 78)
        self.set_keyboard_metrics(page, 0, 0)
        # Observe after the browser has had time to apply the invalid sample.
        page.evaluate("() => new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
        self.assert_composer_in_view(page, 260, 78)
        self.set_keyboard_metrics(page, 285, 40)
        self.assert_composer_in_view(page, 285, 40)

    def test_ios_fullscreen_chat_moves_in_document_space(self):
        page, input = self.open_mobile_chat()
        # A genuine document scroll, plus an independent native viewport pan.
        page.add_style_tag(content="html {min-height: 960px;}")
        page.evaluate("window.scrollTo(0,75)")
        input.focus()
        self.set_keyboard_metrics(page, 268, 50)
        page.wait_for_timeout(120)
        self.assertGreater(page.evaluate("scrollY"), 0)
        self.assertEqual(page.locator(".page-root.message-route").evaluate(
            "el=>getComputedStyle(el).position"), "absolute")
        self.assert_composer_in_view(page, 268, 50)

    def test_ios_keyboard_chinese_draft_and_latest_stay_visible_through_transition(self):
        page, input = self.open_mobile_chat()
        input.tap()
        page.evaluate("""() => {
          const input=document.getElementById('im-text');
          input.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
          input.value="待选中文";
          input.setSelectionRange(2,3);
          input.dispatchEvent(new InputEvent("input",{bubbles:true,data:"中文",isComposing:true,inputType:"insertCompositionText"}));
          window.initialDraftInput=input;
        }""")
        self.set_keyboard_metrics(page, 268, 50)
        self.assert_composer_in_view(page, 268, 50)
        self.set_keyboard_metrics(page, 208, 65)
        self.assert_composer_in_view(page, 208, 65)
        self.assertEqual(input.input_value(), "待选中文")
        self.assertTrue(input.evaluate("e=>e===initialDraftInput&&e===document.activeElement&&e.selectionStart===2&&e.selectionEnd===3"))
        self.assertTrue(page.locator('.chat-send-button').evaluate(
            "e=>{const r=e.getBoundingClientRect();return r.bottom<=273 && document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===e}"))
        page.evaluate("""() => {
          const input=document.activeElement;
          input.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true,data:"中文"}));
          input.blur();
        }""")
        page.wait_for_timeout(150)
        self.set_keyboard_metrics(page, 750, 0, notify=False)
        self.assert_composer_in_view(page, 750, 0)
        self.assertEqual(input.input_value(), "待选中文")

    def test_ios_refocusing_same_editor_rechecks_keyboard_metrics(self):
        page, input = self.open_mobile_chat()
        input.tap()
        # The previous opening has settled; the native keyboard may close while
        # leaving the WebKit editor focused.
        page.wait_for_timeout(850)
        self.assertTrue(input.evaluate("e=>e===document.activeElement"))
        input.tap()
        page.wait_for_timeout(160)
        self.set_keyboard_metrics(page, 252, 80, notify=False)
        self.assert_composer_in_view(page, 252, 80)

    def test_ios_late_older_history_reply_does_not_hide_latest_after_keyboard_opens(self):
        older = []
        page = self.open_page(393, 750, hold_older=older)
        page.locator(".conversation-card").first.tap()
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        input = page.locator("#im-text")
        input.tap()
        if not older:
            # Hold the historical page at its old offset, before returning to latest.
            with page.expect_request(lambda req: "/api/im/messages?" in req.url and "before=" in req.url):
                page.evaluate("""() => {
                  const log=document.getElementById("im-log");
                  log.scrollTop=0;
                  window.pendingOlder=loadOlderConversationMessages(S.activePeer,log);
                }""")
        page.wait_for_function("() => window.testOlderRequestHeld===true")
        self.assertEqual(len(older), 1)
        page.evaluate("() => scrollChatLogToBottom()")
        self.set_keyboard_metrics(page, 250, 70)
        self.assert_composer_in_view(page, 250, 70)
        older[0].fulfill(json={"ok": True, "items": []})
        page.wait_for_function("() => S.imMessageOlderLoadingPeers.size===0")
        page.evaluate("() => new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
        self.assert_composer_in_view(page, 250, 70)

    def test_ios_keyboard_close_with_stale_viewport_metrics_never_leaves_top_blank_gap(self):
        page, input = self.open_mobile_chat(393, 852)
        page.add_style_tag(content="html {min-height: 1180px;}")
        page.evaluate("window.scrollTo(0, 330)")
        input.focus()
        self.set_keyboard_metrics(page, 400, 20)
        self.assert_composer_in_view(page, 400, 20)
        # Simulate iOS Edge CWKWebView blurring the input without emitting a final
        # visualViewport resize event, leaving visualViewport height/offsetTop stale.
        page.evaluate("() => document.getElementById('im-text').blur()")
        page.wait_for_function("""() => {
          const root = document.querySelector('.page-root.message-route');
          const rect = root.getBoundingClientRect();
          return !document.documentElement.classList.contains('keyboard-visible') &&
                 getComputedStyle(root).position === 'fixed' &&
                 Math.abs(rect.top) < 2 &&
                 Math.abs(rect.bottom - window.innerHeight) < 2 &&
                 window.scrollY === 0;
        }""")
        composer_rect = input.bounding_box()
        self.assertGreater(composer_rect["y"], 700)
        self.assertLessEqual(composer_rect["y"] + composer_rect["height"], 852)

    @staticmethod
    def chat_geometry(page):
        # Check the whole conversation, not just the tapped row: a short log is
        # bottom-aligned and can move even when scrollTop and scrollHeight don't.
        return page.evaluate("""() => {
          const log = document.getElementById('im-log');
          const rect = node => {
            const r = node.getBoundingClientRect();
            return [r.x, r.y, r.width, r.height].map(Math.round);
          };
          return [scrollY, log.scrollTop, log.scrollHeight, rect(log), rect(document.getElementById('im-text')),
            ...Array.from(log.querySelectorAll('.chat-message-row, .chat-line, .chat-message-time'), rect)];
        }""")

    def assert_action_bar(self, page, labels):
        bar = page.locator("#im-log .is-actions-open .chat-message-actions")
        bar.wait_for()
        self.assertEqual(bar.locator("button").all_inner_texts(), labels)
        self.assertTrue(bar.evaluate("""menu => {
          const log = menu.closest('#im-log').getBoundingClientRect();
          const rect = menu.getBoundingClientRect();
          const bubble = menu.closest('.chat-message-row').querySelector('.chat-line').getBoundingClientRect();
          return rect.left >= log.left && rect.right <= log.right &&
            rect.top >= log.top && rect.bottom <= log.bottom &&
            (rect.bottom < bubble.top || rect.top > bubble.bottom ||
             rect.left > bubble.right || rect.right < bubble.left) &&
            [...menu.querySelectorAll('button')].every(button => {
              const b = button.getBoundingClientRect();
              return b.height >= 44 && b.width >= 44 &&
                button.contains(document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2));
            });
        }"""))
        return bar

    def test_message_actions_in_short_chat_never_push_messages_or_times(self):
        now = int(time.time())
        attempts = []

        def messages(request, url):
            if url.path == "/api/im/rest/revoke":
                attempts.append(request.request.method)
            if url.path != "/api/im/messages":
                return False
            items = [
                {"id": "question", "peer": "88002", "from_user_id": "88002", "to_user_id": "88001",
                 "type": "text", "text": "出发了吗？", "timestamp": now - 240},
                {"id": "older", "peer": "88002", "from_user_id": "88001", "to_user_id": "88002",
                 "type": "text", "text": "路上了", "timestamp": now - 180, "msg_key": "old-key"},
                {"id": "newer", "peer": "88002", "from_user_id": "88001", "to_user_id": "88002",
                 "type": "text", "text": "马上到", "timestamp": now - 1, "msg_key": "new-key"},
            ]
            request.fulfill(json={"ok": True, "items": [] if "before=" in url.query else items})
            return True

        p = self.open_page(390, 760, intercept=messages)
        p.locator(".conversation-card").first.tap()
        bubbles = p.locator("#im-log [data-chat-message-bubble]")
        bubbles.nth(2).wait_for()
        self.assertEqual(bubbles.count(), 3)
        geometry = self.chat_geometry(p)
        for i, labels in enumerate((["引用"], ["引用", "尝试撤回"], ["引用", "撤回"])):
            with self.subTest(actions=labels):
                bubbles.nth(i).tap()
                self.assertEqual(self.chat_geometry(p), geometry)
                bar = self.assert_action_bar(p, labels)
                bubbles.nth(i).tap()
                self.assertTrue(bar.is_hidden())
                self.assertEqual(self.chat_geometry(p), geometry)
        # Age the last message without re-rendering the conversation.
        p.evaluate("() => { const now = Date.now(); Date.now = () => now + 121000; }")
        bubbles.last.tap()
        bar = self.assert_action_bar(p, ["引用", "尝试撤回"])
        with p.expect_event("dialog") as confirmation:
            p.once("dialog", lambda dialog: dialog.dismiss())
            bar.get_by_role("button", name="尝试撤回", exact=True).tap()
        self.assertIn("超过 2 分钟", confirmation.value.message)
        self.assertFalse(attempts)
        self.assertEqual(self.chat_geometry(p), geometry)

    def test_message_actions_flip_at_top_and_dismiss_on_scroll(self):
        p, _ = self.open_mobile_chat(320, 480)
        p.evaluate("""() => {
            document.documentElement.style.fontSize = '20px';
            const log = document.getElementById('im-log');
            cancelChatLogAutoScroll(log);
            S.imMessages.find(m => m.id === '9905').text = '周末要不要一起到河边的公园走一走？';
            renderChatLog(log);
            const row = log.querySelectorAll('.chat-message-row')[5];
            log.scrollTop += row.getBoundingClientRect().top - log.getBoundingClientRect().top - 8;
        }""")
        bubble = p.locator("#im-log [data-chat-message-bubble]").nth(5)
        geometry = self.chat_geometry(p)
        bubble.tap()
        self.assertEqual(self.chat_geometry(p), geometry)
        bar = self.assert_action_bar(p, ["引用"])
        self.assertGreater(bar.bounding_box()["y"], bubble.bounding_box()["y"])
        p.locator("#im-log").evaluate("log => log.scrollTop += 60")
        bar.wait_for(state="hidden")
        self.assertEqual(p.locator('#im-log [aria-expanded="true"]').count(), 0)

    def test_reduced_motion_message_actions_land_at_final_position_on_first_frame(self):
        p, _ = self.open_mobile_chat(390, 760)
        p.emulate_media(reduced_motion="reduce")
        bubble = p.locator("#im-log [data-chat-message-bubble]").last
        frames = bubble.evaluate("""async bubble => {
          const menu = bubble.closest('.chat-message-row').querySelector('.chat-message-actions');
          const measure = () => {
            const r = menu.getBoundingClientRect();
            return [r.left, r.top, r.width, r.height];
          };
          bubble.click();
          const frames = [measure()];
          for (let i = 0; i < 3; i++) {
            await new Promise(resolve => requestAnimationFrame(resolve));
            frames.push(measure());
          }
          return frames;
        }""")
        self.assertEqual(frames, [frames[0]] * 4)
        self.assert_action_bar(p, ["引用"])

    def open_chat_with_quoted_reply(self, *, long=False, count=48):
        p, _ = self.open_mobile_chat(390, 660)
        p.wait_for_function("S.imMessageLoadedPeers.has(S.activePeer)")
        p.evaluate("""([longText, count]) => {
          stopMessageSyncTimer();
          const peer = S.activePeer, now = Date.now();
          S.imMessages = Array.from({length: count}, (_, i) => ({
            id: "quote-" + i, peer, sequence: String(i + 1), type: i % 2 ? "mine" : "",
            text: (i === 8 && longText) ? "从桥边散步到车站。".repeat(120) : "周末的消息 " + i,
            kind: "text", delivery: "sent", source: "jd_chat", provider: "jd-chat",
            timestamp: now - (count + 400 - i) * 1000,
          }));
          S.imMessages.at(-1).quote = messageQuoteSnapshot(S.imMessages[8]);
          S.imMessageHistoryExhaustedPeers.add(peer);
          refreshChatLog({forceBottom: true});
        }""", [long, count])
        trigger = p.locator('[data-action="jump-to-quoted-message"]')
        trigger.wait_for()
        p.wait_for_function("chatLogIsNearBottom()")
        return p, trigger

    def test_quote_jump_overrides_keyboard_bottom_follow_and_keeps_its_cue_on_refresh(self):
        p, trigger = self.open_chat_with_quoted_reply()
        p.emulate_media(reduced_motion="no-preference")
        p.evaluate("""() => {
          CHAT_LOG_KEYBOARD_SETTLING_UNTIL.set($('im-log'), Date.now() + 3000);
          S.messageSearchReturn = {target: S.activePeer, followMatch: true, identity: {id:"quote-42"}};
        }""")
        trigger.tap()
        state = p.evaluate("""async () => {
          const frame = () => new Promise(requestAnimationFrame);
          for (let i = 0; i < 5; i++) await frame();
          const log = $('im-log');
          const marker = () => log.querySelector('.is-quote-target');
          const top = () => marker()?.getBoundingClientRect().top - log.getBoundingClientRect().top;
          const before = top(), bottom = marker()?.getBoundingClientRect().bottom;
          const visible = before >= 0 && bottom <= log.getBoundingClientRect().bottom;
          refreshChatLog();
          await frame();
          return [visible, chatLogShouldFollowBottom(), S.messageSearchReturn?.followMatch,
                  marker()?.dataset.messageId, top() - before, !document.querySelector('[data-chat-jump-latest]').hidden];
        }""")
        self.assertEqual(state[:4], [True, False, False, "quote-8"])
        self.assertAlmostEqual(state[4], 0, delta=1)
        self.assertTrue(state[5])

    def test_keyboard_quote_enters_the_original_message_at_its_beginning(self):
        p, trigger = self.open_chat_with_quoted_reply(long=True, count=440)
        self.assertEqual(p.locator('[data-message-id="quote-8"]').count(), 0)
        trigger.press("Enter")
        self.assertTrue(p.evaluate("""async () => {
          await new Promise(requestAnimationFrame);
          const row = () => $('im-log').querySelector('[data-message-id="quote-8"]');
          const current = () => row() === document.activeElement && row().tabIndex === -1;
          const first = current();
          refreshMessageConversationRegion({refreshList: false, refreshPane: true});
          await new Promise(requestAnimationFrame);
          const box = row().querySelector(".chat-line").getBoundingClientRect();
          const view = $('im-log').getBoundingClientRect();
          return first && current() && box.height > view.height && box.top >= view.top && box.top < view.top + 15;
        }"""))
        p.keyboard.press("Tab")
        self.assertTrue(p.evaluate("""document.activeElement.closest('.chat-message-row')?.dataset.messageId === 'quote-8'"""))

    def test_late_quote_lookup_cannot_replace_a_later_choice_or_jump_in_another_chat(self):
        p, _ = self.open_chat_with_quoted_reply()
        for leave in (False, True):
            with self.subTest(leave=leave):
                target = p.evaluate("""async leave => {
                  const peer = S.activePeer;
                  const original = loadConversationMessages;
                  let complete;
                  loadConversationMessages = () => new Promise(resolve => { complete = resolve; });
                  try {
                    await jumpToQuotedMessage({message_id: "quote-8"});
                    const pending = jumpToQuotedMessage({message_id: "late-quote"});
                    if (leave) S.activePeer = "88099";
                    else await jumpToQuotedMessage({message_id: "quote-8"});
                    const alias = S.imMessages[15];
                    alias.id = "late-quote";
                    alias.peer = S.activePeer;
                    const before = $('im-log').scrollTop;
                    complete(true);
                    const stale = await pending;
                    alias.id = "quote-15";
                    alias.peer = peer;
                    return [Boolean(stale), $('im-log').scrollTop - before,
                            $('im-log').querySelector('.is-quote-target')?.dataset.messageId];
                  } finally {
                    loadConversationMessages = original;
                    S.activePeer = peer;
                  }
                }""", leave)
                self.assertEqual(target, [False, 0, "quote-8"])

    def test_reselecting_a_scrolled_discovery_tab_honors_reduced_motion_immediately(self):
        def handle(r, url):
            if url.path == "/api/match/online-users":
                users = [{"uid": str(89001 + i), "nickname": "同学" + str(i)} for i in range(18)]
                r.fulfill(json={"ok": True, "items": users})
                return True

        p = self.open_page(390, 660, route="nearby", intercept=handle)
        p.locator(".discovery-person").first.wait_for()
        p.emulate_media(reduced_motion="reduce")
        p.evaluate("scrollTo({top: 640, behavior: 'instant'})")
        self.assertGreater(p.evaluate("scrollY"), 480)
        p.locator("#discovery-tab-online").tap()
        self.assertEqual(p.evaluate("() => new Promise(done => requestAnimationFrame(() => done(scrollY)))"), 0)

    def test_tapping_message_preserves_mobile_editor_keyboard_and_quote_target(self):
        p, editor = self.open_mobile_chat(390, 844)
        editor.tap()
        editor.fill("还没写完")
        self.set_keyboard_metrics(p, 440, 5)
        self.assert_composer_in_view(p, 440, 5)
        p.evaluate("""() => {
          cancelChatLogScheduledScroll(document.getElementById('im-log'));
          window.inputBlurCount = 0;
          document.getElementById('im-text').addEventListener('blur', () => window.inputBlurCount++);
        }""")
        geometry = self.chat_geometry(p)
        bubble = p.locator("#im-log [data-chat-message-bubble]").last
        bubble.tap()
        self.assertEqual(p.evaluate("window.inputBlurCount"), 0)
        self.assertEqual(self.chat_geometry(p), geometry)
        bar = self.assert_action_bar(p, ["引用"])
        bar.locator("button").tap()
        quote = p.locator(".chat-compose-quote")
        quote.wait_for()
        self.assertIn("一条测试消息 14", quote.inner_text())
        self.assertTrue(bar.is_hidden())
        self.assertEqual(editor.input_value(), "还没写完")
        self.assertEqual(p.evaluate("document.activeElement.id"), "im-text")
        self.assertEqual(p.evaluate("window.inputBlurCount"), 0)
        self.assert_composer_in_view(p, 440, 5)
        quote.locator("button").tap()
        self.assertEqual(p.evaluate("window.inputBlurCount"), 0)
        self.assertEqual(self.chat_geometry(p), geometry)

        # Actual gestures should still dismiss the menu while the keyboard settles.
        bubble.tap()
        bar.wait_for()
        p.evaluate("""() => {
          syncChatKeyboardTransition();
          const log = document.getElementById("im-log");
          log.dispatchEvent(new Event("touchmove", { bubbles: true }));
          log.scrollTop -= 24;
          log.dispatchEvent(new Event("scroll"));
        }""")
        self.assertTrue(bar.is_hidden())

    def test_jump_to_latest_never_covers_quote_when_opening_an_older_outgoing_message(self):
        page, _ = self.open_mobile_chat(320, 480)
        page.evaluate("""() => {
          const now = Date.now();
          for (let i = 0; i < 12; i++) {
            const text = '引用目标 ' + i;
            addImMessage(text, "mine", "88002", {
              id: "history-" + i, peer: "88002", type: "mine", kind: "text",
              text, timestamp: now - 20000 + i * 1000, delivery: "sent",
            });
          }
        }""")
        bubble = page.locator(".chat-message-row.mine [data-chat-message-bubble]").nth(3)
        bubble.evaluate("""e => {
          const log = e.closest('#im-log');
          cancelChatLogAutoScroll(log);
          log.scrollTop += e.getBoundingClientRect().bottom - log.getBoundingClientRect().bottom + 65;
          S.pendingChatScrollUnread.set('88002', 2);
          syncChatJumpLatestUi(log);
        }""")
        jump = page.locator("[data-chat-jump-latest]")
        jump.wait_for()
        geometry = self.chat_geometry(page)
        bubble.tap()
        self.assertEqual(self.chat_geometry(page), geometry)
        action = page.locator('.is-actions-open [data-action="quote-chat-message"]')
        action.wait_for()
        self.assertTrue(action.evaluate("""e => {
            const r = e.getBoundingClientRect();
            return e.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2));
        }"""))
        self.assertIn("2 条新消息", jump.inner_text())
        action.tap()
        cancel = page.locator("[data-action=cancel-chat-quote]")
        cancel.wait_for()
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        self.assertEqual(page.locator("#im-log").evaluate("log => log.scrollTop"), geometry[1])
        self.assertTrue(jump.is_visible())
        self.assertIn("2 条新消息", jump.inner_text())
        self.assertLessEqual(jump.bounding_box()["y"] + jump.bounding_box()["height"], cancel.bounding_box()["y"])
        cancel.tap()
        self.assertTrue(cancel.is_hidden())
        self.assertEqual(self.chat_geometry(page), geometry)

    def test_short_chat_restores_the_jump_after_a_menu_target_changes(self):
        page, _ = self.open_mobile_chat(568, 320)
        page.wait_for_function("S.imMessageLoadedPeers.has('88002')")
        page.evaluate("""() => {
          stopMessageSyncTimer();
          const log = document.getElementById('im-log');
          cancelChatLogAutoScroll(log);
          const row = log.querySelectorAll(".chat-message-row.has-context-actions")[5];
          row.scrollIntoView({block: "center", behavior: "instant"});
          log.dispatchEvent(new Event('scroll'));
          syncChatJumpLatestUi(log);
        }""")
        jump = page.locator("[data-chat-jump-latest]")
        menu = page.locator("#im-log .is-actions-open .chat-message-actions")
        jump.wait_for()
        bubble = page.locator(".chat-message-row.has-context-actions [data-chat-message-bubble]").nth(5)
        bubble.tap()
        menu.wait_for()
        self.assertTrue(jump.is_hidden())
        page.evaluate("refreshChatLog()")
        self.assertTrue(menu.is_visible())
        self.assertTrue(jump.is_hidden())

        # A real unread count still outranks the ordinary shortcut.
        page.evaluate("S.pendingChatScrollUnread.set(S.activePeer, 2); syncChatJumpLatestUi()")
        self.assertTrue(jump.is_visible())
        self.assertIn("2 条新消息", jump.inner_text())
        page.evaluate("S.pendingChatScrollUnread.delete(S.activePeer); syncChatJumpLatestUi()")
        self.assertTrue(jump.is_hidden())
        page.keyboard.press("Escape")
        self.assertTrue(menu.is_hidden())
        self.assertTrue(jump.is_visible())

        # A disappearing row must not leave the shortcut permanently hidden.
        for full in [False, True]:
            bubble.tap()
            menu.wait_for()
            self.assertTrue(jump.is_hidden())
            page.evaluate("""full => {
              const id = document.querySelector("#im-log .is-actions-open").dataset.messageId;
              const current = S.imMessages.find(m => m.peer === S.activePeer && m.id === id);
              const previous = {...current};
              Object.assign(current, {revoked: true, text: ""});
              if (full) refreshChatLog();
              else refreshChatMessageEntry(current, {previousEntry: previous});
            }""", full)
            self.assertTrue(menu.is_hidden())
            self.assertTrue(jump.is_visible())

    def test_outgoing_read_labels_jump_latest_pill_incoming_banner_and_mobile_back(self):
        page, _ = self.open_mobile_chat(393, 750)
        page.evaluate("""() => {
          const now = Date.now();
          addImMessage("已读消息测试", "mine", "88002", {
            id: "out-read-1", peer: "88002", type: "mine", kind: "text",
            text: "已读消息测试", timestamp: now - 3000, delivery: "sent",
            peerRead: true, source: "tim", provider: "tim",
          });
          addImMessage("未读消息测试", "mine", "88002", {
            id: "out-unread-2", peer: "88002", type: "mine", kind: "text",
            text: "未读消息测试", timestamp: now - 2000, delivery: "sent",
            peerRead: false, source: "tim", provider: "tim",
          });
          addImMessage("失败消息测试", "mine", "88002", {
            id: "out-fail-3", peer: "88002", type: "mine", kind: "text",
            text: "失败消息测试", timestamp: now - 1000, delivery: "failed",
            retryError: "网络超时",
          });
        }""")
        self.assertEqual(
            page.locator('#im-log .chat-message-row.mine .chat-message-state.is-read').inner_text(),
            "已读",
        )
        self.assertEqual(
            page.locator('#im-log .chat-message-row.mine .chat-message-state.is-unread').inner_text(),
            "未读",
        )
        self.assertIn(
            "网络超时",
            page.locator('#im-log .chat-message-row.mine .chat-retry-reason').inner_text(),
        )
        self.assertTrue(
            page.locator("#im-log .chat-read-indicator").first.evaluate(
                "el => getComputedStyle(el).display === 'none'"
            )
        )

        # Scroll away from bottom -> floating jump pill appears and reflects new unread count
        page.evaluate("""() => {
          const log = document.getElementById('im-log');
          log.scrollTop = 0;
          log.dispatchEvent(new Event('scroll'));
        }""")
        pill = page.locator("[data-chat-jump-latest]")
        pill.wait_for(state="visible")
        self.assertEqual(pill.inner_text(), "回到底部")
        page.evaluate("""() => {
          S.pendingChatScrollUnread.set('88002', 2);
          syncChatJumpLatestUi(document.getElementById('im-log'));
        }""")
        self.assertIn("2 条新消息", pill.inner_text())
        pill.click()
        page.wait_for_function("() => document.querySelector('[data-chat-jump-latest]')?.hidden === true")

        # Incoming message notice from another peer & unread title badge
        page.evaluate("""() => {
          const conv = ensureConversationForPeer('88099', { name: '远方好友' });
          conv.unread_count = 3;
          recalculateUnreadTotal();
          notifyIncomingMessage({ peer: '88099', name: '远方好友', preview: '晚上一起散步吗' });
        }""")
        self.assertEqual(page.title(), "(3) XBLY")
        notice = page.locator("#message-notice")
        self.assertFalse(notice.evaluate("el => el.classList.contains('hide')"))
        self.assertIn("远方好友", notice.inner_text())
        self.assertIn("晚上一起散步吗", notice.inner_text())
        notice.locator('[data-action="open-message-notice"]').click()
        page.wait_for_function("() => S.activePeer === '88099' && document.getElementById('message-notice').classList.contains('hide')")

        # Browser Back on mobile single-pane chat returns to conversation list without leaving /#/msg
        page.go_back()
        page.wait_for_function("() => location.hash === '#/msg' && !S.activePeer && !document.body.classList.contains('chat-conversation-open')")

    def test_profile_dialog_retry_and_top_layer_error_toast_priority(self):
        failed = {"/api/profile/user"}
        page = self.open_page(fail=failed)
        page.locator(".conversation-card").first.click()
        page.locator(".chat-details summary").click()
        page.locator('.chat-profile').click()
        retry = page.locator('#profile-dialog [data-action="retry-profile"]')
        retry.wait_for()
        self.assertIn("用户资料暂时没有加载成功", page.locator("#profile-dialog-body").inner_text())

        # Error toast projects inside open <dialog> top layer and resists immediate info overwrite
        page.evaluate("""() => {
          toast('资料读取异常，请稍后重试', 'error', 4000);
          toast('后台静默同步完成', 'info', 2000);
        }""")
        dialog_toast = page.locator("#profile-dialog .dialog-toast.error")
        dialog_toast.wait_for()
        self.assertEqual(dialog_toast.get_attribute("role"), "alert")
        self.assertIn("资料读取异常", dialog_toast.inner_text())

        failed.clear()
        retry.click()
        page.locator("#profile-dialog-body").get_by_text(NAME, exact=True).first.wait_for()
        self.assertEqual(page.locator('#profile-dialog [data-action="retry-profile"]').count(), 0)

    def test_sticky_jd_live_gap_never_loops_refresh_banner_once_history_syncs(self):
        failed = set()
        page = self.open_page(fail=failed)
        page.route(
            "**/api/im/live*",
            lambda request: request.fulfill(
                json={
                    "ok": True,
                    "connected": True,
                    "cursor": "a" * 32 + ":1",
                    "gap": True,
                    "has_more": False,
                    "items": [],
                }
            ),
        )
        page.locator(".conversation-card").first.click()
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        page.evaluate("() => pollJdLiveMessages({ force: true })")
        banner = page.locator("[data-chat-status-banner]")
        # Sticky server gap=true must NOT show a false warning when HTTP history succeeded.
        self.assertTrue(banner.is_hidden())

        # The receipt fence is immediate. A brief repair is silent; a slow
        # one gets a neutral status before a repeated failure offers retry.
        page.evaluate("stopMessageSyncTimer()")
        page.clock.install()
        failed.add("/api/im/messages")
        page.evaluate("() => loadConversationMessages('88002', { force: true })")
        self.assertTrue(page.evaluate("S.imHistoryGapPeers.has('88002')"))
        self.assertTrue(banner.is_hidden())
        page.clock.fast_forward(9000)
        self.assertTrue(banner.is_hidden())
        page.clock.fast_forward(1500)
        self.assertIn("正在同步消息", banner.inner_text())
        self.assertTrue(page.locator("#im-log").evaluate("log => log.scrollHeight - log.scrollTop - log.clientHeight <= 1"))
        self.assertTrue(banner.locator("button").is_hidden())
        self.assertFalse(banner.evaluate("el => el.classList.contains('is-warn')"))
        page.evaluate("() => loadConversationMessages('88002', { force: true })")
        self.assertIn("消息同步失败", banner.inner_text())
        self.assertTrue(banner.evaluate("el => el.classList.contains('is-warn')"))
        self.assertTrue(banner.get_by_role("button", name="重试", exact=True).is_enabled())
        self.assertTrue(page.locator("#im-log").evaluate("log => log.scrollHeight - log.scrollTop - log.clientHeight <= 1"))

        # Clicking "重试" reconciles history and keeps the banner hidden even though
        # /api/im/live continues returning gap=true.
        failed.clear()
        banner.locator('[data-action="reconnect-im"]').click()
        page.wait_for_function(
            "() => S.imMessageLoadingPeers.size === 0 && !S.imHistoryGapPeers.has('88002') && document.querySelector('[data-chat-status-banner]')?.hidden === true"
        )
        page.get_by_text("聊天记录已同步", exact=True).wait_for()
        page.evaluate("() => pollJdLiveMessages({ force: true })")
        self.assertTrue(banner.is_hidden())

    @staticmethod
    def install_voice_doubles(page):
        # Browser-only doubles: no microphone, audio playback or network upload.
        page.evaluate("""async () => {
          window.testVoice = {requests:0,stops:0,calls:[],players:[]};
          const v = window.testVoice;
          if (!navigator.mediaDevices) Object.defineProperty(navigator, 'mediaDevices', {value:{}, configurable:true});
          Object.defineProperty(navigator.mediaDevices, 'getUserMedia', {configurable:true, value:async () => {
            v.requests++;
            if(v.delay) await new Promise(r => v.resolve=r);
            if(v.deny) throw new DOMException("denied", "NotAllowedError");
            let live=true;
            return {getTracks:() => [{stop(){if(live)v.stops++;live=false}}]};
          }});
          window.MediaRecorder=class {
            static isTypeSupported(){return true}
            constructor(){this.state='inactive';this.mimeType='audio/webm'}
            start(){this.state="recording"}
            stop(){
              this.state='inactive';
              this.ondataavailable?.({data:new Blob(['test-only'],{type:this.mimeType})});
              window.setTimeout(()=>this.onstop?.(), v.stopDelay || 5)
            }
          };
          window.Audio=class extends EventTarget {
            constructor(src){super();this.src=src;this.paused=true;v.players.push(this)}
            async play(){this.paused=false;this.dispatchEvent(new Event('play'))}
            pause(){this.paused=true;this.dispatchEvent(new Event('pause'))}
            removeAttribute(){this.src=''}
            load(){}
          };
          window.sendTimMediaFile=async (kind,file,meta)=>{
            v.calls.push([kind,file.size,meta.peer,meta.duration]);
            clearVoicePreview();
          };
        }""")

    def open_voice_fixture(self):
        page = self.open_page(375, 700)
        self.install_voice_doubles(page)
        page.locator(".conversation-card").first.tap()
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        return page, page.locator("#im-text")

    @staticmethod
    def press_voice_field(page, field):
        rect = field.bounding_box()
        x, y = rect["x"] + 38, rect["y"] + 20
        page.mouse.move(x, y)
        page.mouse.down()
        return x, y

    def test_voice_hold_preserves_native_editing_and_release_only_previews(self):
        page, field = self.open_voice_fixture()
        self.assertIn("长按录音", field.get_attribute("placeholder"))

        def check_composer():
            actions = page.locator(".chat-compose-main button:visible")
            self.assertEqual(actions.count(), 2)
            self.assertEqual(actions.first.get_attribute("aria-label"), "更多")
            self.assertTrue(actions.first.locator("svg[aria-hidden=true]").is_visible())
            self.assertEqual(actions.last.inner_text(), "发送")

        check_composer()
        self.assertTrue(page.locator(".chat-send-button").is_disabled())
        composer_box = field.bounding_box()
        field.tap()
        self.assertTrue(field.evaluate("el => el === document.activeElement"))
        self.press_voice_field(page, field)
        self.assertTrue(field.evaluate("el => el.dispatchEvent(new Event('contextmenu', {bubbles:true,cancelable:true}))"))
        page.wait_for_timeout(510)
        page.mouse.up()
        self.assertEqual(page.evaluate("testVoice.requests"), 0)
        field.fill("还没写完")
        check_composer()
        self.assertTrue(page.locator(".chat-send-button").is_enabled())
        self.assertEqual(field.bounding_box()["width"], composer_box["width"])
        field.blur()
        self.press_voice_field(page, field)
        self.assertFalse(page.evaluate("Boolean(S.imVoicePress)"))
        page.mouse.up()
        self.assertEqual(field.input_value(), "还没写完")
        field.fill("")
        field.blur()
        self.press_voice_field(page, field)
        page.wait_for_function("() => S.imRecordingState?.recorder?.state === 'recording'")
        page.evaluate("S.imRecordingState.startedAt -= 1500")
        page.mouse.up()
        listen = page.locator("[data-action=listen-voice-note]")
        listen.wait_for()
        self.assertEqual(page.evaluate("[testVoice.requests,testVoice.stops,testVoice.players.length,testVoice.calls]"), [1, 1, 0, []])
        self.assertEqual(listen.get_attribute("aria-pressed"), "false")
        listen.tap()
        self.assertEqual(listen.get_attribute("aria-pressed"), "true")
        self.assertEqual(page.evaluate("testVoice.calls"), [])
        page.locator("[data-action=discard-voice-note]").tap()
        self.assertTrue(page.evaluate("!S.imVoicePreview && testVoice.players[0].paused && !testVoice.players[0].src"))
        self.assertEqual(page.evaluate("testVoice.calls"), [])
        self.assertTrue(field.is_editable())

        # A keyboard-accessible alternative has the same local preview contract.
        page.locator(".chat-more-toggle").tap()
        page.locator("[data-action=begin-voice-note]").click()
        page.locator("[data-action=stop-voice-note]:enabled").wait_for()
        page.evaluate("S.imRecordingState.startedAt -= 1200")
        page.locator("[data-action=stop-voice-note]").click()
        listen.wait_for()
        self.assertEqual(page.evaluate("testVoice.calls"), [])
        page.locator("[data-action=send-voice-note]").click()
        page.wait_for_function("() => testVoice.calls.length === 1 && !S.imVoicePreview")
        self.assertEqual(page.evaluate("testVoice.calls[0].slice(0,3)"), ["audio", 9, "88002"])
        self.assertEqual(page.evaluate("testVoice.stops"), 2)

    def test_more_preserves_unsent_text_and_selection_and_does_not_start_voice(self):
        page, field = self.open_voice_fixture()
        send = page.locator(".chat-send-button")
        field.fill("   ")
        self.assertTrue(send.is_disabled())
        field.fill("照片还没选好")
        field.evaluate("el => el.setSelectionRange(1, 3)")
        page.locator(".chat-more-toggle").tap()
        attach = page.get_by_role("button", name="图片与动图")
        attach.wait_for()
        self.assertEqual(page.locator("[data-action=begin-voice-note]").count(), 0)
        self.assertTrue(send.is_enabled())
        self.assertEqual(field.input_value(), "照片还没选好")
        self.assertEqual(field.evaluate("el => [el.selectionStart, el.selectionEnd]"), [1, 3])
        with page.expect_file_chooser() as chooser:
            attach.tap()
        chooser.value.set_files([])
        self.assertEqual(field.input_value(), "照片还没选好")
        self.assertEqual(page.evaluate("[testVoice.requests, testVoice.calls]"), [0, []])
        field.fill("")
        self.assertTrue(send.is_disabled())

    def test_chat_time_groups_follow_pauses_and_midnight_with_individual_times_on_tap(self):
        def intercept(request, url):
            if url.path != "/api/im/messages":
                return False
            start = int(time.mktime((2026, 1, 5, 23, 48, 0, 0, 0, -1)))
            request.fulfill(json={"ok": True, "items": [
                {"id": str(9990 + i), "peer": "88002", "from_user_id": "88002",
                 "to_user_id": "88001", "type": "text", "text": f"第 {i} 条消息",
                 "timestamp": start + offset}
                for i, offset in enumerate([0, 60, 359, 659, 719, 720])
            ]})
            return True

        page = self.open_page(375, 750, intercept=intercept)
        page.locator(".conversation-card").first.click()
        page.locator("#im-log").get_by_text("第 5 条消息", exact=True).wait_for()
        labels = page.locator("#im-log .chat-sent-time[datetime][title]")
        self.assertEqual(labels.count(), 6)
        self.assertEqual(labels.evaluate_all("els => els.map(e => e.clientWidth > 1)"),
                         [True, False, False, True, False, True])
        before = self.chat_geometry(page)
        page.locator("#im-log [data-chat-message-bubble]").nth(1).tap()
        menu = page.locator("#im-log .is-actions-open .chat-message-actions")
        menu.wait_for()
        self.assertEqual(menu.get_attribute("data-clock"), "23:49")
        self.assertEqual(self.chat_geometry(page), before)
        page.evaluate("""() => {
          closeChatMessageActions();
          const item = S.imMessages.find(m => m.id === '9992');
          const previous = {...item};
          item.timestamp += 1000;
          refreshChatMessageEntry(item, {previousEntry: previous});
        }""")
        self.assertEqual(labels.evaluate_all("els => els.map(e => e.clientWidth > 1)"),
                         [True, False, True, False, False, True])

    def test_read_receipts_leave_the_selected_text_and_reply_button_alone(self):
        page, _ = self.open_mobile_chat()
        page.wait_for_function("S.imMessageLoadedPeers.has('88002')")
        page.evaluate("""() => {
          stopMessageSyncTimer();
          S.imMessages = ['我想复制这一句', '明天见', '先引用这句'].map((text, i) => ({
            peer: '88002', kind: 'text', type: i === 1 ? '' : 'mine', text,
            id: 'receipt-' + i, source: i === 0 ? 'tim' : 'jd_chat',
            timestamp: Date.now() - 8000 + 1000 * i, delivery: 'sent', peerRead: false
          }));
          refreshChatLog({forceBottom:true});
        }""")
        log = page.get_by_role("region", name="聊天记录", exact=True)
        outgoing = log.get_by_role("group", name="我的消息", exact=True)
        self.assertEqual(outgoing.count(), 2)
        self.assertEqual(log.get_by_role("group", name="对方的消息", exact=True)
                         .filter(has_text="明天见").locator(".chat-message-text").inner_text(), "明天见")
        # Locate and select in the same task: an in-flight history response
        # can detach a retained element handle before selection even begins.
        page.evaluate("""() => {
          const e = document.querySelector('[data-message-id="receipt-0"] .chat-message-text');
          const range = document.createRange(), selection = getSelection();
          range.selectNodeContents(e);
          selection.removeAllRanges();
          selection.addRange(range);
          if (selection.toString() !== '我想复制这一句') throw new Error("Missing initial selection");
          applyPeerReadEvent({data: {ID: 'receipt-0'}});
        }""")
        self.assertEqual(page.evaluate("getSelection().toString()"), "我想复制这一句")
        page.evaluate("refreshChatLog()")
        self.assertEqual(page.evaluate("getSelection().toString()"), "我想复制这一句")
        self.assertEqual(outgoing.first.locator(".is-read-time").count(), 1)
        self.assertEqual(outgoing.last.locator(".chat-message-state.is-unread").count(), 1)
        page.evaluate("getSelection().removeAllRanges()")
        toggle = outgoing.last.locator("[data-chat-actions-toggle]")
        quote = outgoing.last.locator('[data-action="quote-chat-message"]')
        toggle.focus()
        page.keyboard.press("Enter")
        page.keyboard.press("Tab")
        self.assertTrue(quote.evaluate("e => e === document.activeElement"))
        page.evaluate("""() => applyJdLiveControls({
          read_receipt_peers: ['88002'], read_receipt_times: {'88002': Date.now()}
        })""")
        self.assertEqual(log.locator(".is-read-time").count(), 2)
        self.assertEqual(page.locator("#im-live-status").text_content(), "")
        self.assertTrue(quote.evaluate("e => e === document.activeElement"))
        page.evaluate("refreshChatLog()")
        self.assertTrue(quote.evaluate("e => e === document.activeElement"))
        self.assertEqual(toggle.get_attribute("aria-expanded"), "true")
        page.keyboard.press("Escape")
        self.assertTrue(toggle.evaluate("e => e === document.activeElement"))
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")

        # A stale selection must not re-insert a recalled message.
        page.evaluate("""() => {
          const e = document.querySelector('[data-message-id="receipt-0"] .chat-message-text');
          const range = document.createRange(), selection = getSelection();
          range.selectNodeContents(e);
          selection.removeAllRanges();
          selection.addRange(range);
          redactRevokedContent(S.imMessages.find(item => item.id === 'receipt-0'));
          refreshChatLog();
        }""")
        self.assertEqual(page.evaluate("getSelection().toString()"), "")
        self.assertNotIn("我想复制这一句", log.inner_text())
        self.assertEqual(outgoing.first.locator(".is-read-time").count(), 0)

    def test_live_window_does_not_evict_the_selected_bubble_or_shift_its_time_group(self):
        page, _ = self.open_mobile_chat(568, 320)
        page.wait_for_function("S.imMessageLoadedPeers.has('88002') && !S.imMessageLoadingPeers.size")
        results = page.evaluate("""() => {
          stopMessageSyncTimer();
          document.documentElement.style.fontSize = '200%';
          const log = document.getElementById("im-log"), peer = S.activePeer, now = Date.now();
          S.imMessageHistoryExhaustedPeers.add(peer);
          const n = chatMessageRenderLimit(peer);
          const run = (index, added, sdk = false) => {
            const message = i => ({
              id: 'edge-' + i, sequence:String(i + 1), peer, text:'周末在哪里见面 ' + i, kind:'text',
              direction:'in', timestamp:now - (n + 60 - i) * 1000,
              source:sdk ? 'tim' : 'jd_chat', provider:sdk ? 'tim' : 'jd-chat'
            });
            S.imMessageRenderLimits.delete(peer);
            S.imMessages = Array.from({length:n}, (_, i) => message(i));
            refreshChatLog({forceBottom:true});
            cancelChatLogAutoScroll(log);
            const body = () => log.querySelector('[data-message-id="edge-' + index + '"] .chat-message-text');
            body().scrollIntoView({block:'center', behavior:'instant'});
            const top = body().getBoundingClientRect().top, text = body().firstChild;
            getSelection().setBaseAndExtent(text, 0, text, 4);
            const batch = Array.from({length:added}, (_, i) => message(n + i));
            if (sdk) {
              attachTimHandlers({on(){}}, {EVENT:{}}, {userID:'88001'});
              S.imHandler({data:batch.map(m => ({...m, from:peer, to:'88001', type:'TIMTextElem'}))});
            } else {
              mergeJdLiveBatch(peer, batch);
            }
            const limit = chatMessageRenderLimit(peer);
            const measure = () => ({
              selected:getSelection().toString(), drift:(body()?.getBoundingClientRect().top ?? -9999) - top,
              limit:chatMessageRenderLimit(peer), rows:log.querySelectorAll('.chat-message-row').length,
              tail:lastRenderedChatMessageRow(log)?.dataset.messageId,
            });
            const live = measure();
            refreshChatLog();
            const history = measure();
            getSelection().removeAllRanges();
            return {live, history, limit, n, index, added, sdk};
          };
          return [run(0,1), run(7,12), run(31,45), run(180,1), run(28,12,true)];
        }""")
        for case in results:
            with self.subTest(index=case["index"], sdk=case["sdk"]):
                n, added = case["n"], case["added"]
                self.assertLessEqual(case["limit"], n + added)
                if case["index"] > added + 10:
                    self.assertEqual(case["limit"], n)
                for snapshot in [case["live"], case["history"]]:
                    self.assertEqual(snapshot["selected"], "周末在哪")
                    self.assertLessEqual(abs(snapshot["drift"]), 1)
                    self.assertEqual(snapshot["limit"], case["limit"])
                    self.assertEqual(snapshot["rows"], case["limit"])
                    self.assertEqual(snapshot["tail"], f"edge-{n + added - 1}")

    def test_sidebar_toggle_preserves_reader_and_draft_then_returns_keyboard_focus(self):
        page = self.open_page(932, 700, mobile=False)
        page.locator(".conversation-card").first.click()
        page.wait_for_function("S.imMessageLoadedPeers.has('88002') && !S.imMessageLoadingPeers.size")
        top = page.evaluate("""() => {
          stopMessageSyncTimer();
          const log = document.getElementById('im-log'), field = document.getElementById('im-text');
          S.imMessages.forEach(m => {m.text = '周末散步记得带相机。'.repeat(7)});
          refreshChatLog({forceBottom:true});
          field.value = '周六在车站见。';
          field.dispatchEvent(new Event('input', {bubbles:true}));
          field.setSelectionRange(2, 5, 'backward');
          cancelChatLogAutoScroll(log);
          const row = log.querySelectorAll('.chat-message-row')[5];
          log.scrollTop += row.getBoundingClientRect().top - log.getBoundingClientRect().top + 4;
          log.dispatchEvent(new Event('scroll'));
          S.pendingChatScrollUnread.set(S.activePeer, 2);
          syncChatJumpLatestUi(log);
          window.sidebarProbe = () => [log.isConnected, field.isConnected, field.value, field.selectionDirection,
            field.selectionStart, field.selectionEnd, S.pendingChatScrollUnread.get(S.activePeer),
            row.getBoundingClientRect().top - log.getBoundingClientRect().top];
          return sidebarProbe().at(-1);
        }""")
        menu = page.locator(".conversation-manage summary")
        menu.click()
        page.locator(".conversation-collapse-toggle").focus()
        for selector in (".conversation-expand-toggle", ".conversation-manage summary"):
            page.keyboard.press("Enter")
            page.wait_for_function("sel => document.activeElement.matches(sel)", arg=selector)
            state = page.evaluate("sidebarProbe()")
            self.assertEqual(state[:-1], [True, True, "周六在车站见。", "backward", 2, 5, 2])
            self.assertAlmostEqual(state[-1], top, delta=1)
            self.assertIn("2 条新消息", page.locator("[data-chat-jump-latest]").inner_text())
        self.assertTrue(page.locator(".conversation-list").is_visible())
        self.assertFalse(page.locator(".conversation-expand-toggle").is_visible())

    def test_same_peer_pane_refresh_keeps_the_reader_selection_and_focused_action(self):
        page, _ = self.open_mobile_chat(390, 620)
        page.wait_for_function("S.imMessageLoadedPeers.has('88002') && !S.imMessageLoadingPeers.size")
        state = page.evaluate("""() => {
          stopMessageSyncTimer();
          const log = document.getElementById('im-log');
          cancelChatLogAutoScroll(log);
          log.scrollTop = 120;
          log.dispatchEvent(new Event('scroll'));
          S.pendingChatScrollUnread.set(S.activePeer, 2);
          const row = () => document.querySelectorAll('#im-log .chat-message-row')[4];
          const top = row().getBoundingClientRect().top;
          const text = row().querySelector('.chat-message-text').firstChild;
          getSelection().setBaseAndExtent(text, 0, text, 4);
          refreshMessageConversationRegion({refreshPane:true});
          const selected = getSelection().toString();
          getSelection().removeAllRanges();
          toggleChatMessageActions(row());
          row().querySelector('[data-action=quote-chat-message]').focus({preventScroll:true});
          refreshMessageConversationRegion({refreshPane:true});
          return [selected, S.pendingChatScrollUnread.get(S.activePeer), chatLogShouldFollowBottom(),
            document.activeElement === row().querySelector('[data-action=quote-chat-message]'),
            row().getBoundingClientRect().top - top];
        }""")
        self.assertEqual(state[:4], ["一条测试", 2, False, True])
        self.assertAlmostEqual(state[4], 0, delta=1)

    def test_read_receipt_burst_keeps_the_scrolled_window_and_applies_offscreen(self):
        page, _ = self.open_mobile_chat(390, 844)
        page.wait_for_function("S.imMessageLoadedPeers.has('88002')")
        result = page.evaluate("""() => {
          stopMessageSyncTimer();
          const log = document.getElementById("im-log"), peer = S.activePeer, now = Date.now();
          const limit = chatMessageRenderLimit(peer), total = limit + 40;
          S.imMessages = Array.from({length: total}, (_, i) => ({
            id: "burst-" + i, sequence: String(i + 1), peer, kind: "text", text: "周末见。",
            type: i % 2 ? "mine" : "", timestamp: now - (total - i + 300) * 1000,
            source: "jd_chat", provider: "jd-chat", delivery: "sent", peerRead: i % 2 ? false : null,
          }));
          refreshChatLog({forceBottom: true});
          cancelChatLogAutoScroll(log);
          log.scrollTop = Math.round((log.scrollHeight - log.clientHeight) / 2);
          log.dispatchEvent(new Event("scroll"));
          const top = log.scrollTop, height = log.scrollHeight;
          const rows = [...log.querySelectorAll(".chat-message-row")];
          applyJdLiveControls({read_receipt_peers: [peer], read_receipt_times: {[peer]: now}});
          return {
            limit, total, rows: rows.length, kept: rows.every(e => e.isConnected),
            visible: log.querySelectorAll(".is-read-time").length,
            applied: S.imMessages.filter(e => e.peerRead === true).length,
            drift: log.scrollTop - top, delta: log.scrollHeight - height,
          };
        }""")
        self.assertGreater(result["visible"], 24)
        self.assertEqual(result["rows"], result["limit"])
        self.assertEqual(result["visible"], result["limit"] // 2)
        self.assertEqual(result["applied"], result["total"] // 2)
        self.assertTrue(result["kept"])
        self.assertLessEqual(abs(result["drift"]), 1)
        self.assertEqual(result["delta"], 0)

    def test_history_repaint_keeps_voice_focus_but_never_moves_it_to_another_clip(self):
        page = self.open_voice_chat()
        slider = page.locator('[data-message-id="voice-2"] .chat-audio-progress')
        slider.focus()
        for change in ("refreshChatLog()", "refreshChatMessageEntry(voice(2))"):
            page.evaluate(change)
            self.assertTrue(slider.evaluate("e => e === document.activeElement"))
        page.evaluate("""() => {
          S.imMessages = S.imMessages.filter(item => item.id !== 'voice-2');
          refreshChatLog();
        }""")
        self.assertEqual(page.locator("#im-log .chat-audio-progress").count(), 2)
        self.assertFalse(page.evaluate("document.activeElement.matches('.chat-audio-progress')"))

    def test_chat_time_read_clock_is_only_shown_on_demand(self):
        page, _ = self.open_mobile_chat(393, 750)
        page.evaluate("""() => addImMessage('时间详情', 'mine', '88002', {
            id: 'read-when', peer: '88002', type: 'mine', kind: 'text', text: '时间详情',
            timestamp: Date.now() - 2000, delivery: 'sent', peerRead: true,
            readAt: Date.now() - 1000, source: 'tim', provider: 'tim'
        })""")
        row = page.locator('#im-log .chat-message-row[data-message-id="read-when"]')
        clock = row.locator(".is-read-time[title] .chat-read-clock")
        self.assertEqual(clock.count(), 1)
        self.assertFalse(clock.evaluate("e => e.offsetWidth > 1"))
        before = self.chat_geometry(page)
        row.locator("[data-chat-message-bubble]").tap()
        self.assertTrue(clock.evaluate("e => e.offsetWidth > 1"))
        self.assertEqual(self.chat_geometry(page), before)

    def test_voice_release_before_permission_swipe_cancel_and_leave_are_local(self):
        page, field = self.open_voice_fixture()
        page.evaluate("testVoice.delay = true")
        self.press_voice_field(page, field)
        page.wait_for_function("() => Boolean(testVoice.resolve)")
        page.mouse.up()
        page.evaluate("() => { testVoice.resolve(); testVoice.delay = false; }")
        page.wait_for_function("() => testVoice.stops === 1 && !S.imRecordingState")
        self.assertFalse(page.evaluate("Boolean(S.imVoicePreview)"))
        x, y = self.press_voice_field(page, field)
        page.wait_for_function("() => Boolean(S.imRecordingState?.recorder)")
        page.evaluate("S.imRecordingState.startedAt -= 2000")
        page.mouse.move(x, y - 110)
        self.assertIn("松手取消", page.locator("#im-record-status").inner_text())
        page.mouse.up()
        page.wait_for_function("() => testVoice.stops === 2 && !S.imRecordingState")
        self.assertFalse(page.evaluate("Boolean(S.imVoicePreview)"))
        self.press_voice_field(page, field)
        page.wait_for_function("() => Boolean(S.imRecordingState?.recorder)")
        page.evaluate("S.imRecordingState.startedAt -= 1800")
        page.mouse.up()
        page.locator("[data-action=listen-voice-note]").wait_for()
        page.go_back()
        page.wait_for_function("() => !S.activePeer && !S.imVoicePreview && !S.imRecordingState")
        self.assertEqual(page.evaluate("testVoice.stops"), 3)
        self.assertEqual(page.evaluate("testVoice.calls"), [])

    def test_view_task_requires_permission_and_a_real_task_one_stationary_post_only(self):
        for enabled, active in ((False, True), (True, False), (True, True)):
            with self.subTest(enabled=enabled, active=active):
                views, checks = [], []

                def intercept(route, url):
                    params = parse_qs(url.query)
                    if url.path == "/api/me":
                        payload = {"user": {"uid": "88001", "nickname": "测试", "logged_in": True},
                                   "capabilities": {"moment_view_task": enabled}}
                    elif url.path in ("/api/tasks", "/api/tasks/receive"):
                        checks.append((url.path, params))
                        payload = {}
                    elif url.path == "/api/moments/posts":
                        payload = {"items": [
                            {"id": str(i), "author_id": "88002", "nickname": NAME, "content": f"第 {i} 条动态"}
                            for i in range(101, 116)
                        ], "has_more": False}
                    elif url.path == "/api/moments/view":
                        views.append(route.request.post_data_json)
                        payload = {"counted": True}
                        if enabled and active and len(views) == 1:
                            payload["moment_reward"] = {"id": "v", "state": "claimed"}
                    else:
                        return False
                    route.fulfill(json={"ok": True, **payload})
                    return True

                page = self.open_page(390, 844, route="moments", intercept=intercept)
                page.locator("#moment-feed [data-post-card]").first.wait_for()
                page.wait_for_function("() => S.momentViewedIds.size === 1")
                page.evaluate("() => { observeMomentCards(); scheduleMomentViewScan(); }")
                page.wait_for_timeout(790)
                self.assertEqual(len(views), 1)
                self.assertEqual(list(views[0]), ["post_id"])
                if enabled and active:
                    self.assertIn("浏览动态任务奖励已自动领取", page.locator("#toast").inner_text())
                else:
                    self.assertNotIn("自动领取", page.locator("#toast").inner_text())
                self.assertEqual(checks, [])
                page.evaluate("window.scrollTo({top: document.body.scrollHeight, behavior: 'instant'})")
                page.wait_for_function("() => S.momentViewedIds.size === 2")
                page.evaluate("window.scrollTo({top: 0, behavior: 'instant'})")
                page.wait_for_timeout(780)
                self.assertEqual(len(views), 2)
                self.assertNotEqual(views[0]["post_id"], views[1]["post_id"])
                self.assertEqual(checks, [])
                page.context.close()

    def test_profile_topic_back_restores_original_feed_without_second_visit(self):
        profiles, visits, profile_posts, searches = [], [], [], []

        def intercept(request, url):
            if url.path == "/api/profile/user":
                uid = parse_qs(url.query)["uid"][0]
                profiles.append(uid)
                request.fulfill(json={"ok": True, "items": [
                    {"uid": uid, "nickname": NAME if uid == "88002" else "远山"}
                ]})
                return True
            elif url.path == "/api/social/visit":
                visits.append(request.request.post_data_json["uid"])
            elif url.path == "/api/moments/posts":
                params = parse_qs(url.query)
                payload = {"ok": True, "has_more": False}
                if "uid" in params:
                    profile_posts.append(params["uid"])
                    payload.update(feed_type="user", target_uid="88002")
                    ids = [300]
                elif "search" in params:
                    searches.append(params["search"])
                    ids = [400]
                else:
                    ids = range(101, 116)
                payload["items"] = [
                    {"id": str(i), "content": f"海边散步 {i}", "topics": ["周末漫步"],
                     "author_id": "88099" if i == 400 else "88002", "nickname": "远山" if i == 400 else NAME}
                    for i in ids
                ]
                request.fulfill(json=payload)
                return True

        page = self.open_page(390, 844, route="moments", intercept=intercept)
        author = page.locator('#moment-feed [data-post-id="110"] .moment-author')
        author.scroll_into_view_if_needed()
        before = page.evaluate("window.scrollY")
        self.assertGreater(before, 500)
        author.tap()
        page.locator('[data-action="profile-moments-toggle"]').click()
        topic = page.locator("#profile-moment-feed [data-action=moment-topic-search]")
        topic.click()
        page.locator('#moment-feed [data-post-id="400"]').wait_for()
        self.assertFalse(page.locator("#profile-dialog").is_visible())
        # Visit someone else from the topic before restoring the original sheet.
        page.locator('#moment-feed [data-post-id="400"] .moment-author').click()
        page.locator(".profile-hero-title").get_by_text("远山", exact=True).wait_for()
        self.wait_for_held(page, visits, 2)
        page.go_back()
        page.locator("#profile-dialog").wait_for(state="hidden")
        page.get_by_text("返回资料", exact=True).click()
        topic.wait_for()
        page.wait_for_function("pos => Math.abs(scrollY - pos) < 3", arg=before)
        self.assertTrue(topic.evaluate("el => el === document.activeElement"))
        self.assertEqual(page.locator(".profile-hero-title h2").text_content(), NAME)
        for action in ("profile-report", "add-friend", "open-chat"):
            self.assertEqual(page.locator(f"#profile-dialog [data-action={action}]").get_attribute("data-uid"), "88002")
        page.go_back()
        page.locator("#profile-dialog").wait_for(state="hidden")
        self.assertLess(abs(page.evaluate("scrollY") - before), 3)
        self.assertEqual(profiles, ["88002", "88099"])
        self.assertEqual(visits, profiles)
        self.assertEqual(profile_posts, [["88002"]])
        self.assertEqual(searches, [["周末漫步"]])
        self.assertNotIn("周末漫步", page.url)

    def test_community_hides_retired_category_and_remembers_public_tab_after_personal_view(self):
        def intercept(route, url):
            if url.path == "/api/moments/posts":
                route.fulfill(json={"ok": True, "has_more": False, "items": [
                    {"id": "901", "plate": "招募令", "content": "旧分类内容"},
                    {"id": "902", "plate": "recruitment", "content": "旧分类内容"},
                    {"id": "903", "plate": "动态", "content": "正文提到招募令仍可阅读"},
                ]})
                return True

        page = self.open_page(route="moments", intercept=intercept)
        feed = page.locator("#moment-feed")
        feed.get_by_text("正文提到招募令仍可阅读").wait_for()
        self.assertNotIn("旧分类内容", feed.inner_text())
        self.assertEqual(page.locator(".moment-tabs button").all_inner_texts(), ["推荐", "附近", "最新", "关注"])
        page.locator('.moment-tabs [data-tab="最新"]').tap()
        page.wait_for_function("() => S.momentsTab === '最新'")
        page.locator("#bottom-nav [data-route=me]").tap()
        page.locator("[data-action=open-own-moments]").click()
        page.get_by_text("返回我的", exact=True).first.wait_for()
        page.locator("#bottom-nav [data-route=msg]").tap()
        page.locator(".conversation-card").first.wait_for()
        page.locator("#bottom-nav [data-route=moments]").tap()
        page.locator('.moment-tabs [data-tab="最新"][aria-selected=true]').wait_for()
        self.assertNotIn("旧分类内容", feed.inner_text())
        self.assertTrue(page.locator("#community-search").is_hidden())

    def test_wallet_review_masks_details_locks_unknown_outcome_and_never_saves_inputs_to_cache(self):
        requests = []

        def intercept(route, url):
            if url.path == "/api/wallet/withdraw":
                requests.append(route)
                return True

        page = self.open_page(360, 720, route="wallet", intercept=intercept)
        page.locator(".wallet-withdraw summary").tap()
        form = page.locator('[data-form="wallet-withdraw"]')
        form.locator("#withdraw-account").fill("sample-only@example.invalid")
        form.locator("#withdraw-name").fill("示例账户")
        form.locator("#withdraw-amount").fill("12.3")
        form.locator('[type="submit"]').click()
        self.assertNotIn("sample-only", form.inner_text())
        self.assertNotIn("示例账户", form.inner_text())
        self.assertIn("12.30", form.inner_text())
        self.assertEqual(requests, [])
        form.locator("[data-action=withdraw-edit]").click()
        self.assertEqual(form.locator("#withdraw-name").input_value(), "示例账户")
        form.locator("#withdraw-amount").fill("0.07")
        form.locator('[type="submit"]').click()
        form.locator("[data-action=withdraw-confirm]").click()
        self.wait_for_held(page, requests)
        self.assertRegex(requests[0].request.headers["x-xbly-withdrawal-id"], r"^[0-9a-f-]{32,36}$")
        self.assertEqual(requests[0].request.post_data_json, {
            "alipay": "sample-only@example.invalid", "name": "示例账户", "amount": "0.07"
        })
        self.assertTrue(form.locator("[data-action=withdraw-edit]").is_disabled())
        self.assertTrue(form.locator("[data-action=withdraw-confirm]").is_disabled())
        page.locator("#bottom-nav [data-route=msg]").click()
        page.locator(".conversation-card").first.wait_for()
        requests[0].fulfill(status=200, json={"ok": False, "status": 504})
        page.wait_for_function("() => S.withdrawalState === 'unknown'")
        self.assertTrue(page.evaluate("""() => [S.pageCache,S.panelCache,S.routeDomCache,S.panelDomCache]
          .every(cache => !cache.has("wallet") && !cache.has("mine:wallet"))"""))
        page.go_back()
        page.locator(".wallet-withdraw summary").click()
        self.assertIn("不要重复提交", page.locator("#wallet-result").inner_text())
        self.assertTrue(form.is_hidden())
        self.assertEqual(form.locator("#withdraw-account").input_value(), "")
        self.assertNotIn("sample-only", page.evaluate("JSON.stringify(history.state) || ''"))
        self.assertEqual(len(requests), 1)

    @staticmethod
    def portrait_fixture():
        from io import BytesIO
        from PIL import Image, ImageDraw
        stream = BytesIO()
        image = Image.new("RGB", (280, 124), "#d6edff")
        ImageDraw.Draw(image).ellipse((77, 17, 142, 82), fill="#ffddcc")
        image.save(stream, "PNG")
        return {"name": "private-name.png", "mimeType": "image/png", "buffer": stream.getvalue()}

    def choose_portrait(self, page):
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name="更换头像").click()
        chooser.value.set_files(self.portrait_fixture())
        sheet = page.locator("#portrait-dialog")
        sheet.locator("[data-confirm]:enabled").wait_for()
        return sheet

    def test_profile_portrait_crop_preview_cancel_then_save_only_the_edited_jpeg(self):
        uploads = []

        def intercept(r, url):
            if url.path != "/api/profile/avatar":
                return False
            uploads.append(r.request.post_data_buffer)
            r.fulfill(json={"ok": True, "user": {"avatar": "https://oss.banghua.xin/images/test.jpg?changed=1"}})
            return True

        # WebKit omits the binary part from intercepted request.post_data_buffer.
        # Observe the actual File in the browser before Playwright serializes the request.
        page = self.open_page(375, 740, route="me", intercept=intercept, init_script="""
            const realFetch = window.fetch;
            window.fetch = function(input, options) {
                if (String(input).endsWith('/api/profile/avatar')) {
                    window.sentPortrait = options.body.get("file");
                }
                return realFetch.apply(this, arguments);
            }
        """)
        page.route("https://oss.banghua.xin/images/test.jpg*", lambda r: r.fulfill(
            content_type="image/png", body=self.portrait_fixture()["buffer"]
        ))
        page.locator(".profile-edit-button").tap()
        self.assertNotEqual(page.evaluate("document.activeElement.id"), "profile-nickname")
        page.locator("#profile-nickname").fill("未保存的草稿")
        sheet = self.choose_portrait(page)
        self.assertTrue(sheet.evaluate("el => el.scrollWidth <= el.clientWidth"))
        canvas = sheet.locator("canvas")
        before = canvas.evaluate("el => el.toDataURL()")
        sheet.locator("[data-rotate]").click()
        sheet.locator("#portrait-zoom").press("ArrowRight")
        canvas.press("ArrowUp")
        self.assertNotEqual(before, canvas.evaluate("el => el.toDataURL()"))
        sheet.locator("[data-reset]").click()
        self.assertEqual(before, canvas.evaluate("el => el.toDataURL()"))
        sheet.get_by_role("button", name="取消").click()
        sheet.wait_for(state="detached")
        self.assertEqual(uploads, [])
        self.assertEqual(page.evaluate("document.activeElement.dataset.action"), "change-portrait")
        sheet = self.choose_portrait(page)
        sheet.get_by_role("button", name="保存头像").click()
        sheet.wait_for(state="detached")
        self.assertEqual(len(uploads), 1)
        self.assertIn(b'filename="portrait.jpg"', uploads[0])
        self.assertIn(b"image/jpeg", uploads[0])
        self.assertEqual(page.evaluate("""async () => Array.from(new Uint8Array(
            await window.sentPortrait.slice(0, 3).arrayBuffer()))"""), [255, 216, 255])
        self.assertNotIn(b"private-name", uploads[0])
        self.assertEqual(page.locator("#profile-nickname").input_value(), "未保存的草稿")
        self.assertIn("changed=1", page.evaluate("S.user.avatar"))
        self.assertTrue(page.locator(".portrait-action img").evaluate("el => el.src.includes('changed=1')"))

    def test_portrait_pinch_and_reselection_preserve_the_last_decodable_crop(self):
        p = self.open_page(320, 568, route="me")
        sheet = self.choose_portrait(p)
        canvas = sheet.locator("canvas")
        original = canvas.evaluate("el => el.toDataURL()")
        # Exercise the same pointer handler in engines without a test API for
        # hardware multi-touch. Synthetic pointers have no OS capture token.
        canvas.evaluate("""el => {
          const rect = el.getBoundingClientRect();
          el.setPointerCapture = () => {};
          const emit = (kind, id, dx) => el.dispatchEvent(new PointerEvent(kind, {
            pointerType: "touch", pointerId: id, isPrimary: id === 7, button: 0,
            clientX: rect.x + rect.width / 2 + dx, clientY: rect.y + rect.height / 2
          }));
          emit('pointerdown', 7, -30);
          emit('pointerdown', 8, 30);
          emit('pointermove', 8, 90);
          emit('pointercancel', 8, 90);
          emit('pointermove', 7, -24);
          emit('pointerup', 7, -24);
          emit('pointermove', 8, 120);
        }""")
        crop = canvas.evaluate("el => el.toDataURL()")
        self.assertNotEqual(crop, original)
        self.assertEqual(sheet.locator(".crop-percentage").inner_text(), "200%")
        self.assertEqual(sheet.locator("#portrait-zoom").input_value(), "2")
        sheet.locator("[type=file]").set_input_files({
            "name": "damaged.png", "mimeType": "image/png", "buffer": b"broken"
        })
        sheet.get_by_text("已保留原图", exact=False).wait_for()
        self.assertTrue(canvas.is_visible())
        self.assertTrue(sheet.get_by_role("button", name="保存头像").is_enabled())
        self.assertEqual(canvas.evaluate("el => el.toDataURL()"), crop)
        sheet.get_by_role("button", name="还原").tap()
        self.assertEqual(sheet.locator(".crop-percentage").inner_text(), "100%")
        self.assertEqual(canvas.evaluate("el => el.toDataURL()"), original)
        self.assertTrue(sheet.evaluate("el => el.scrollWidth <= el.clientWidth"))

    def test_fast_hash_return_does_not_start_the_latest_route_twice(self):
        page = self.open_page(390, 780)
        page.locator(".conversation-card").first.wait_for()
        page.evaluate("""() => {
          window.startRouteSeq = S.routeSeq;
          window.seenChanges = 0;
          window.addEventListener("hashchange", () => seenChanges++);
          // Both events arrive after the hash already points at the message list.
          go("settings");
          go("msg");
        }""")
        page.wait_for_function("seenChanges >= 2")
        self.assertEqual(page.evaluate("[S.route, S.routeSeq - startRouteSeq]"), ["msg", 1])
        # A navigation followed by a real browser Back is not a stale event.
        page.evaluate("go('settings')")
        page.wait_for_function("S.route === 'settings'")
        page.go_back()
        page.wait_for_function("S.route === 'msg'")
        self.assertEqual(page.evaluate("S.routeSeq - startRouteSeq"), 3)

    def test_portrait_back_keeps_the_write_single_and_a_late_profile_cannot_restore_an_old_avatar(self):
        uploads, reads = [], []
        old = {"uid": "88001", "nickname": "小川", "avatar": "", "portrait": ""}
        image_url = "https://oss.banghua.xin/images/approved.jpg?version=2"

        def intercept(r, url):
            if url.path == "/api/profile/avatar":
                uploads.append(r)
            elif url.path == "/api/profile/me":
                if uploads:
                    reads.append(r)
                else:
                    r.fulfill(json={"ok": True, "user": old})
            else:
                return False
            return True

        p = self.open_page(390, 844, route="me", intercept=intercept)
        p.route(image_url, lambda r: r.fulfill(content_type="image/png", body=self.portrait_fixture()["buffer"]))
        sheet = self.choose_portrait(p)
        sheet.get_by_role("button", name="保存头像").tap()
        self.wait_for_held(p, uploads)
        p.go_back()
        sheet.wait_for(state="detached")
        button = p.locator(".portrait-action")
        self.assertTrue(button.is_disabled())
        self.assertEqual(button.inner_text(), "保存中")
        # Dispatch both changes in the same task: the first queued hashchange
        # must not issue a second read for the final profile.
        p.evaluate("() => { go('settings'); go('me'); }")
        self.wait_for_held(p, reads)
        uploads[0].fulfill(json={"ok": True, "user": {"avatar": image_url}})
        p.wait_for_function("!S.portraitUploading && S.user.avatar?.includes('approved.jpg')")
        reads[0].fulfill(json={"ok": True, "user": old})
        p.get_by_role("button", name="更换头像").wait_for()
        self.assertTrue(button.is_enabled())
        self.assertEqual(button.locator("img").get_attribute("src"), image_url)
        self.assertEqual(p.evaluate("S.user.portrait"), image_url)
        self.assertEqual(len(uploads), 1)
        self.assertEqual(len(reads), 1)

    def test_profile_avatar_timeout_provides_a_read_not_a_second_upload(self):
        calls = []

        def intercept(r, url):
            if url.path == "/api/profile/avatar":
                calls.append("write")
                r.fulfill(status=202, json={"ok": False, "pending": True, "error": "头像已提交审核"})
            elif url.path == "/api/profile/me":
                calls.append("read")
                r.fulfill(json={"ok": True, "user": {"uid": "88001", "nickname": "夏至"}})
            else:
                return False
            return True

        page = self.open_page(320, 568, route="me", intercept=intercept)
        sheet = self.choose_portrait(page)
        sheet.get_by_role("button", name="保存头像").tap()
        sheet.get_by_text("头像已提交审核").wait_for()
        self.assertEqual(sheet.locator("[data-pick]:visible").count(), 0)
        sheet.get_by_role("button", name="刷新资料").tap()
        sheet.wait_for(state="detached")
        self.assertEqual(calls, ["read", "write", "read"])

    def test_profile_account_fields_use_the_v162_values_and_normalize_for_readback(self):
        posts = []
        me = {"uid": "88001", "nickname": "夏至", "age": "20", "property": "双",
              "is_realname": False, "gender": "女", "city": "浙江-杭州"}

        def intercept(r, url):
            if url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": me})
            elif url.path == "/api/profile/regions":
                r.fulfill(json={"ok": True, "regions": {"浙江": ["杭州"], "江苏": ["苏州"]}})
            elif url.path == "/api/profile/reset":
                values = r.request.post_data_json
                posts.append((values["type"], values["value"]))
                if values["type"] == "地区设置":
                    me["city"] = "苏州"
                    r.fulfill(status=202, json={"ok": False, "pending": True, "error": "暂未确认"})
                else:
                    r.fulfill(json={"ok": True})
            else:
                return False
            return True

        page = self.open_page(1280, 800, route="me", mobile=False, intercept=intercept)
        page.locator(".profile-edit-button").click()
        form = page.locator("#profile-editor")
        form.locator("#profile-region-list option").first.wait_for(state="attached")
        form.locator("#profile-signature").fill("夏天快到了")
        form.locator("#profile-city").fill("没有这个地区")
        submit = form.locator('[type="submit"]')
        submit.click()
        form.locator('#profile-city[aria-invalid="true"]').wait_for()
        self.assertFalse(posts)
        form.locator("#profile-city").fill("苏州")
        form.locator("#profile-age").select_option("28")
        form.locator("#profile-property").select_option("Z")
        form.locator("#profile-gender").select_option("男")
        consent = form.get_by_role("checkbox", name="我已了解，本次修改可能消耗属性卡。")
        self.assertTrue(submit.is_disabled())
        consent.check()
        submit.click()
        form.get_by_role("button", name="核对修改").wait_for()
        self.assertTrue(consent.is_hidden())
        self.assertEqual(posts, [("签名设置", "夏天快到了"), ("地区设置", "江苏-苏州")])
        submit.click()
        form.get_by_role("button", name="保存修改").wait_for()
        self.assertEqual(posts, [("签名设置", "夏天快到了"), ("地区设置", "江苏-苏州")])
        self.assertTrue(form.is_visible())
        self.assertTrue(submit.is_disabled())
        consent.check()
        submit.click()
        form.wait_for(state="hidden")
        self.assertEqual(posts, [("签名设置", "夏天快到了"), ("地区设置", "江苏-苏州"),
                                 ("性别设置", "男"), ("年龄设置", "28"), ("属性设置", "Z")])
        self.assertIn("江苏-苏州", page.locator(".profile-head").inner_text())
        page.locator(".profile-edit-button").click()
        self.assertTrue(submit.is_disabled())

    def test_profile_verified_gender_disabled_and_privacy_controls_never_guess(self):
        settings = {"allowlocation": "0", "allowgroup": "1", "allowfriend": "1", "hide_online": "0"}
        writes = []

        def intercept(r, url):
            if url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": {"uid": "88001", "nickname": "夏至",
                                                     "is_realname": True, "gender": "女"}})
            elif url.path == "/api/profile/privacy":
                if r.request.method == "GET":
                    r.fulfill(json={"ok": True, "settings": settings, "partial": True, "locked": ["hide_online"]})
                else:
                    body = r.request.post_data_json
                    writes.append(body)
                    if body["field"] == "allowgroup":
                        r.fulfill(status=409, json={"ok": False, "error": "请刷新后核对"})
                    else:
                        settings[body["field"]] = body["value"]
                        r.fulfill(json={"ok": True, **body})
            else:
                return False
            return True

        page = self.open_page(360, 640, route="me", intercept=intercept)
        page.locator(".profile-edit-button").tap()
        self.assertTrue(page.locator("#profile-gender").is_disabled())
        page.locator('[data-action="account-privacy"]').tap()
        sheet = page.locator("#privacy-dialog")
        distance = sheet.get_by_role("switch", name="隐藏距离")
        self.assertTrue(distance.is_checked())
        self.assertTrue(sheet.get_by_role("switch", name="隐藏在线状态").is_disabled())
        self.assertEqual(sheet.get_by_role("switch", name="隐藏我的粉丝").count(), 0)
        distance.tap()
        sheet.get_by_text("隐藏距离已更新").wait_for()
        self.assertFalse(distance.is_checked())
        self.assertTrue(sheet.get_by_role("button", name="刷新设置").is_visible())
        group = sheet.get_by_role("switch", name="允许查看群组")
        group.tap()
        sheet.get_by_text("请刷新后核对").wait_for()
        self.assertTrue(group.is_checked())
        self.assertTrue(group.is_disabled())
        self.assertTrue(sheet.get_by_text("待核对", exact=True).is_visible())
        distance.tap()
        sheet.get_by_text("隐藏距离已更新").wait_for()
        self.assertTrue(group.is_disabled())
        sheet.get_by_role("button", name="刷新设置").tap()
        sheet.locator('input[name="allowgroup"]:enabled').wait_for()
        self.assertEqual(writes, [{"field": "allowlocation", "previous": "0", "value": "1"},
                                  {"field": "allowgroup", "previous": "1", "value": "0"},
                                  {"field": "allowlocation", "previous": "1", "value": "0"}])
        page.go_back()
        sheet.wait_for(state="detached")
        self.assertTrue(page.locator("#profile-editor").is_visible())

    def test_profile_album_crop_is_local_and_application_can_only_be_submitted_once(self):
        writes = []

        def intercept(r, url):
            if url.path != "/api/profile/album":
                return False
            if r.request.method == "GET":
                r.fulfill(json={"ok": True, "can_apply": True, "photos": [], "revision": ""})
            else:
                writes.append(r.request.post_data_buffer)
                r.fulfill(json={"ok": True, "submitted": True})
            return True

        page = self.open_page(320, 568, route="me", intercept=intercept)
        page.locator(".profile-edit-button").tap()
        page.get_by_role("button", name="个人相册").tap()
        dialog = page.locator("#showcase-dialog")
        with page.expect_file_chooser() as chooser:
            dialog.get_by_role("button", name="选择照片").tap()
        chooser.value.set_files(self.portrait_fixture())
        dialog.get_by_text("裁剪", exact=True).tap()
        dialog.get_by_role("button", name="旋转").tap()
        dialog.get_by_role("button", name="完成裁剪").tap()
        self.assertTrue(dialog.evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.assertFalse(writes)
        submit = dialog.get_by_role("button", name="提交审核")
        submit.evaluate("el => {el.click(); el.click()}")
        dialog.get_by_text("已提交，等待审核").wait_for()
        self.assertEqual(len(writes), 1)
        self.assertIn(b'filename="photo.jpg"', writes[0])
        self.assertNotIn(b"private-name", writes[0])
        self.assertEqual(dialog.locator(".showcase-tile").count(), 0)
        dialog.get_by_role("button", name="完成").tap()
        dialog.wait_for(state="detached")

    def test_profile_album_removal_is_explicit_and_refreshes_after_an_unclear_outcome(self):
        calls = []

        def intercept(r, url):
            if url.path == "/api/profile/album":
                calls.append("album")
                r.fulfill(json={"ok": True, "photos": ["/static/riverside.svg"], "can_remove": True,
                                "status": "已通过", "revision": "current-review"})
            elif url.path == "/api/profile/album/remove":
                calls.append(r.request.post_data_json)
                r.fulfill(status=202, json={"ok": False, "pending": True, "error": "请稍后核对"})
            else:
                return False
            return True

        page = self.open_page(1280, 760, mobile=False, route="me", intercept=intercept)
        page.locator(".profile-edit-button").click()
        page.locator('[data-tool="album"]').click()
        sheet = page.locator("#showcase-dialog")
        sheet.get_by_role("button", name="移除个人相册").click()
        sheet.get_by_role("button", name="取消").click()
        self.assertEqual(calls, ["album"])
        sheet.get_by_role("button", name="移除个人相册").click()
        sheet.get_by_role("button", name="确认移除").click()
        sheet.get_by_text("请稍后核对").wait_for()
        self.assertEqual(sheet.get_by_text("确认移除").count(), 0)
        sheet.get_by_role("button", name="重新加载").click()
        sheet.get_by_text("已通过").wait_for()
        self.assertEqual(calls, ["album", {"revision": "current-review", "confirm": True}, "album"])

    def test_profile_voice_intro_requires_opt_in_preview_and_releases_the_microphone(self):
        writes = []

        def intercept(r, url):
            if url.path != "/api/profile/intro":
                return False
            if r.request.method == "POST":
                writes.append(url.path)
                r.fulfill(json={"ok": True, "submitted": True})
            else:
                r.fulfill(json={"ok": True, "can_apply": True, "audio": "", "revision": ""})
            return True

        page = self.open_page(375, 740, route="me", intercept=intercept)
        self.install_voice_doubles(page)
        page.evaluate("""() => {
            const clock = performance.now.bind(performance);
            window.testOffset = 0;
            Object.defineProperty(performance, "now", {value: () => clock() + window.testOffset});
        }""")
        page.locator(".profile-edit-button").tap()
        trigger = page.locator('[data-tool="intro"]')
        trigger.tap()
        dialog = page.locator("#showcase-dialog")
        record = dialog.get_by_role("button", name="开始录音")
        stop = dialog.get_by_role("button", name="完成录音")
        send = dialog.get_by_role("button", name="提交审核")
        record.wait_for()
        self.assertEqual(page.evaluate("testVoice.requests"), 0)
        record.tap()
        stop.tap()
        dialog.get_by_text("录音不足 5 秒", exact=False).wait_for()
        self.assertTrue(send.is_disabled())
        record.tap()
        page.evaluate("testOffset += 6000")
        stop.tap()
        dialog.locator("audio:visible").wait_for()
        dialog.get_by_role("button", name="删除录音").tap()
        self.assertTrue(send.is_disabled())
        record.tap()
        stop.wait_for()
        dialog.locator("[data-close]").tap()
        dialog.wait_for(state="detached")
        page.wait_for_function("testVoice.stops === 3")
        self.assertFalse(writes)
        trigger.tap()
        record.tap()
        page.evaluate("testOffset += 6000")
        stop.tap()
        dialog.locator("audio:visible").wait_for()
        send.tap()
        dialog.get_by_text("已提交，等待审核").wait_for()
        self.assertEqual(writes, ["/api/profile/intro"])
        self.assertEqual(page.evaluate("testVoice.calls.length"), 0)
        self.assertEqual(page.evaluate("testVoice.stops"), 4)

    def test_profile_tags_show_real_status_and_require_selection_before_upload(self):
        writes = []

        def intercept(r, url):
            if url.path != "/api/profile/tags":
                return False
            if r.request.method == "GET":
                r.fulfill(json={"ok": True, "items": [
                    {"tag": "摄影", "status": "已通过", "can_apply": False},
                    {"tag": "绘画", "status": "已拒绝", "can_apply": True, "description": "请提交绘画作品"},
                ]})
            else:
                writes.append(r.request.post_data_buffer)
                r.fulfill(status=202, json={"ok": False, "pending": True, "error": "审核中"})
            return True

        page = self.open_page(375, 688, route="me", intercept=intercept)
        page.locator(".profile-edit-button").tap()
        page.locator('[data-tool="tags"]').tap()
        sheet = page.locator("#showcase-dialog")
        sheet.get_by_text("已通过").wait_for()
        self.assertEqual(sheet.locator(".showcase-tag button").count(), 1)
        sheet.get_by_role("button", name="重新申请").tap()
        sheet.get_by_text("请提交绘画作品").wait_for()
        self.assertTrue(sheet.get_by_role("button", name="提交审核").is_disabled())
        with page.expect_file_chooser() as chooser:
            sheet.get_by_role("button", name="选择图片").tap()
        chooser.value.set_files(self.portrait_fixture())
        sheet.get_by_role("button", name="提交审核").tap()
        sheet.get_by_text("审核中").wait_for()
        self.assertEqual(len(writes), 1)
        self.assertIn("绘画".encode(), writes[0])
        self.assertEqual(sheet.get_by_role("button", name="提交审核").count(), 0)

    def test_profile_settings_feedback_sends_only_the_typed_content(self):
        sent = []

        def intercept(r, url):
            if url.path != "/api/profile/feedback":
                return False
            sent.append(r.request.post_data_json)
            r.fulfill(json={"ok": True})
            return True

        page = self.open_page(375, 667, route="settings", intercept=intercept)
        page.locator('[data-tool="feedback"]').tap()
        dialog = page.locator("#showcase-dialog")
        send = dialog.get_by_role("button", name="提交反馈")
        self.assertTrue(send.is_disabled())
        dialog.get_by_role("textbox", name="反馈内容").fill("希望增加字体设置")
        send.tap()
        dialog.get_by_text("感谢反馈，意见已送达").wait_for()
        self.assertEqual(sent, [{"content": "希望增加字体设置"}])

    def test_profile_privacy_loading_does_not_trap_the_user(self):
        held = []

        def intercept(r, url):
            if url.path == "/api/profile/privacy":
                # Keep the request pending through the assertions, not past context teardown.
                self.addCleanup(r.abort)
                held.append(r)
                return True
            return False

        page = self.open_page(375, 667, route="me", intercept=intercept)
        page.locator('[data-action="account-privacy"]').tap()
        self.wait_for_held(page, held)
        sheet = page.locator("#privacy-dialog")
        sheet.get_by_role("button", name="完成").tap()
        sheet.wait_for(state="detached")
        self.assertEqual(len(held), 1)
        self.assertEqual(held[0].request.method, "GET")
        self.assertTrue(page.locator(".profile-edit-button").is_visible())

    def test_profile_failed_upload_before_review_retains_the_selected_crop(self):
        writes = []

        def intercept(r, url):
            if url.path != "/api/profile/album":
                return False
            if r.request.method == "GET":
                r.fulfill(json={"ok": True, "can_apply": True, "photos": [], "revision": ""})
            else:
                writes.append(r.request.method)
                if len(writes) == 1:
                    r.fulfill(status=503, json={
                        "ok": False, "code": "PROFILE_UPLOAD_FAILED", "error": "上传未完成，未提交审核",
                    })
                else:
                    r.fulfill(json={"ok": True, "submitted": True})
            return True

        page = self.open_page(375, 640, route="me", intercept=intercept)
        page.locator(".profile-edit-button").tap()
        page.get_by_role("button", name="个人相册").tap()
        dialog = page.locator("#showcase-dialog")
        with page.expect_file_chooser() as chooser:
            dialog.get_by_role("button", name="选择照片").tap()
        chooser.value.set_files(self.portrait_fixture())
        submit = dialog.get_by_role("button", name="提交审核")
        submit.tap()
        dialog.get_by_text("上传未完成，未提交审核").wait_for()
        self.assertEqual(dialog.locator(".showcase-tile").count(), 1)
        self.assertEqual(writes, ["POST"])
        submit.tap()
        dialog.get_by_text("已提交，等待审核").wait_for()
        self.assertEqual(writes, ["POST", "POST"])

    def test_profile_history_does_not_contain_draft_and_consent_tracks_edited_fields(self):
        history, saved = [], []

        def intercept(r, url):
            if url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": {"uid": "88001", "nickname": "春夏", "property": "双"}})
            elif url.path == "/api/profile/reset-num":
                history.append((r.request.method, parse_qs(url.query)))
                r.fulfill(json={"ok": True, "type": parse_qs(url.query)["type"][0], "last_changed": 1660000000})
            elif url.path == "/api/profile/reset":
                saved.append(r.request.post_data_json["type"])
                r.fulfill(json={"ok": True})
            else:
                return False
            return True

        page = self.open_page(320, 568, route="me", intercept=intercept)
        page.locator(".profile-edit-button").tap()
        form = page.locator("#profile-editor")
        self.assertFalse(history)
        name = form.locator("#profile-nickname")
        check = form.locator(".profile-card-consent input")
        submit = form.locator("[type=submit]")
        name.fill("清晨微风")
        form.locator(".profile-rename-hint").get_by_text("上次修改：", exact=False).wait_for()
        check.check()
        name.fill("日出")
        self.assertFalse(check.is_checked())
        self.assertTrue(submit.is_disabled())
        form.locator("#profile-property").select_option("Z")
        form.get_by_text("我已了解，本次修改可能消耗改名卡和属性卡。").wait_for()
        self.assertEqual(history, [("GET", {"type": ["昵称"]}), ("GET", {"type": ["属性"]})])
        self.assertFalse(saved)
        name.fill("春夏")
        self.assertIn("消耗属性卡", form.locator(".profile-card-consent").inner_text())
        self.assertNotIn("改名卡", form.locator(".profile-card-consent").inner_text())
        self.assertTrue(form.evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
        check.check()
        submit.tap()
        form.wait_for(state="hidden")
        self.assertEqual(saved, ["属性设置"])

    def test_personal_plan_changes_are_explicit_and_keep_the_current_draft(self):
        calls = []
        items = []
        categories = ["无分类", "学习"]

        def intercept(r, url):
            if not url.path.startswith("/api/planner/"):
                return False
            op = url.path.removeprefix("/api/planner/")
            data = {"ok": True}
            if op == "day":
                data.update(date="20261230", today="20261230", items=items, timer_available=False)
            elif op == "categories":
                data.update(categories=categories)
            elif r.request.method == "POST":
                values = r.request.post_data_json
                calls.append((op, values))
                if op == "create":
                    items.append({
                        **values, "id": "91", "revision": "first", "personal": True,
                        "editable": True, "description": "", "done": False,
                    })
                elif op == "category":
                    categories.append(values["category"])
                elif op == "complete":
                    items[0].update(done=values["done"], revision="second")
                elif op == "update":
                    items[0].update(values, revision="third")
                elif op == "delete":
                    items.clear()
            r.fulfill(json=data)
            return True

        page = self.open_page(320, 568, route="me", intercept=intercept)
        page.locator('[data-action="personal-plan"]').tap()
        sheet = page.locator("#plan-dialog")

        def tap(name):
            sheet.get_by_role("button", name=name, exact=True).tap()

        tap("新建计划")
        sheet.get_by_label("计划标题").fill("读一本书")
        tap("新建分类")
        sheet.get_by_label("新分类名称").fill("阅读")
        tap("保存分类")
        sheet.get_by_text("已选用新分类", exact=False).wait_for()
        self.assertEqual(sheet.get_by_label("计划标题").input_value(), "读一本书")
        self.assertEqual(calls, [("category", {"category": "阅读"})])
        tap("创建计划")
        sheet.get_by_text("读一本书", exact=True).wait_for()
        self.assertEqual(calls[-1], ("create", {"date": "20261230", "category": "阅读", "title": "读一本书"}))
        self.assertFalse(sheet.get_by_role("button", name="专注").count())
        tap("标为完成")
        sheet.get_by_text("已完成 1 / 1").wait_for()
        self.assertEqual(calls[-1], ("complete", {"id": "91", "date": "20261230", "revision": "first", "done": True}))
        tap("编辑")
        sheet.get_by_label("计划描述").fill("为明天写下笔记")
        tap("删除计划")
        tap("保留计划")
        self.assertEqual(sheet.get_by_label("计划描述").input_value(), "为明天写下笔记")
        self.assertEqual(len(calls), 3)
        tap("保存修改")
        sheet.get_by_text("为明天写下笔记").wait_for()
        self.assertEqual(calls[-1][1]["revision"], "second")
        tap("编辑")
        tap("删除计划")
        tap("确认删除")
        sheet.get_by_text("这一天还没有计划").wait_for()
        self.assertEqual(calls[-1], ("delete", {"id": "91", "date": "20261230", "revision": "third", "confirm": True}))
        self.assertEqual(len(calls), 5)
        tap("关闭")
        sheet.wait_for(state="detached")

    def test_personal_plan_focus_uses_only_server_time_and_does_not_retry_an_uncertain_save(self):
        posts = []
        focus = {}
        item = {"id": "42", "revision": "current", "title": "练习素描",
                "editable": True, "personal": True, "done": False}
        day = "20261230"

        def intercept(r, url):
            if not url.path.startswith("/api/planner/"):
                return False
            op = url.path.removeprefix("/api/planner/")
            status = 200
            data = {"ok": True}
            if op == "day":
                data.update(date=day, today=day, items=[item], timer_available=True, focus=focus or None)
            elif op == "statistics":
                data.update(date=day, sessions=[{"title": "练习素描", "seconds": 300}], totals=None)
            else:
                posts.append((op, r.request.post_data_json))
                if op == "focus/start":
                    focus.update(date=day, id="42", elapsed=0, target=300, run="abcdef")
                elif op == "focus/finish":
                    status = 202
                    data.update(ok=False, pending=True, error="待核对")
                    focus.clear()
            r.fulfill(status=status, json=data)
            return True

        page = self.open_page(1280, 820, mobile=False, route="me", intercept=intercept)
        entry = page.locator('[data-action="personal-plan"]')
        entry.click()
        sheet = page.locator("#plan-dialog")

        def click(name):
            sheet.get_by_role("button", name=name, exact=True).click()

        click("专注")
        sheet.get_by_label("专注时长").select_option("5")
        self.assertEqual(posts, [])
        click("开始专注")
        end = sheet.get_by_role("button", name="结束并保存")
        end.wait_for()
        self.assertTrue(end.is_disabled())
        click("放弃计时")
        click("取消")
        click("关闭")
        sheet.wait_for(state="detached")
        self.assertEqual(posts, [("focus/start", {"id": "42", "date": day, "revision": "current", "minutes": 5})])
        focus.update(elapsed=300)
        entry.click()
        sheet.get_by_text("专注时间已到").wait_for()
        click("结束并保存")
        self.assertEqual(len(posts), 1)
        sheet.get_by_role("button", name="确认保存").evaluate("el => {el.click(); el.click()}")
        sheet.get_by_text("待核对").wait_for()
        click("核对专注记录")
        sheet.get_by_text("累计统计暂不可用").wait_for()
        sheet.get_by_text("5 分 0 秒").wait_for()
        click("返回计划")
        sheet.get_by_text("已完成 0 / 1").wait_for()
        self.assertEqual(posts[-1], ("focus/finish", {"run": "abcdef", "confirm": True}))
        self.assertEqual(len(posts), 2)

    def test_personal_plan_requires_another_confirmation_after_a_rejected_save(self):
        posts = []
        day = "20261230"
        focus = {"id": "42", "elapsed": 317, "target": 1500, "date": day, "run": "initial"}

        def intercept(r, url):
            if url.path == "/api/planner/day":
                r.fulfill(json={"ok": True, "date": day, "today": day, "items": [], "focus": focus})
            elif url.path == "/api/planner/focus/finish":
                posts.append(r.request.post_data_json)
                focus.update(state="recoverable", run="retry")
                r.fulfill(status=409, json={"ok": False, "focus": focus, "error": "请稍后手动重试"})
            else:
                return False
            return True

        page = self.open_page(route="me", intercept=intercept)
        page.locator('[data-action="personal-plan"]').tap()
        sheet = page.locator("#plan-dialog")
        sheet.get_by_role("button", name="结束并保存").tap()
        sheet.get_by_role("button", name="确认保存").tap()
        sheet.get_by_text("已冻结 5 分 17 秒").wait_for()
        sheet.get_by_role("button", name="重试保存").tap()
        self.assertEqual(posts, [{"run": "initial", "confirm": True}])
        sheet.get_by_role("button", name="确认保存").tap()
        sheet.get_by_text("已冻结 5 分 17 秒").wait_for()
        self.assertEqual(posts[-1], {"run": "retry", "confirm": True})

    def test_personal_plan_day_navigation_distinguishes_empty_and_failed_at_large_type(self):
        reads = []

        def intercept(r, url):
            if url.path != "/api/planner/day":
                return False
            reads.append(url.query)
            if len(reads) == 1:
                r.fulfill(status=503, json={"ok": False, "error": "计划服务暂不可用"})
            else:
                day = url.query.removeprefix("date=") or "20261230"
                items = [] if day == "20261129" else [{
                    "id": "50", "title": "记录学习笔记" * 8, "description": "example" * 25,
                    "personal": False, "supervised": True, "category": "阅读",
                }]
                r.fulfill(json={"ok": True, "date": day, "today": "20261230", "items": items})
            return True

        page = self.open_page(320, 568, route="me", intercept=intercept)
        entry = page.locator('[data-action="personal-plan"]')
        entry.wait_for()
        self.assertEqual(reads, [])
        entry.tap()
        sheet = page.locator("#plan-dialog")
        sheet.get_by_text("计划服务暂不可用").wait_for()
        self.assertNotIn("没有计划", sheet.inner_text())
        sheet.get_by_role("button", name="刷新").tap()
        sheet.get_by_text("监督计划", exact=False).wait_for()
        self.assertEqual(sheet.locator(".plan-item button").count(), 0)
        page.add_style_tag(content="html { font-size: 200% !important; }")
        self.assertLessEqual(sheet.evaluate("el => el.scrollWidth - el.clientWidth"), 1)
        page.add_style_tag(content="html { font-size: 100% !important; }")
        picker = sheet.get_by_label("计划日期")
        text_only = picker.evaluate("el => el.type === 'text'")
        picker.fill("2026-11-29")
        if text_only:
            sheet.get_by_role("button", name="跳转").tap()
        sheet.get_by_text("这一天还没有计划").wait_for()
        self.assertEqual(reads[-1], "date=20261129")
        sheet.get_by_role("button", name="今天").tap()
        sheet.get_by_text("监督计划", exact=False).wait_for()
        self.assertEqual(reads[-1], "")

    def test_profile_region_picker_joins_the_initial_request_and_only_edits_on_confirmation(self):
        held = []
        writes = []

        def intercept(r, url):
            if url.path == "/api/profile/regions":
                held.append(r)
                return True
            if url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": {
                    "uid": "88001", "logged_in": True, "nickname": "青岚", "city": "浙江-杭州",
                }})
                return True
            if url.path.startswith("/api/profile/") and r.request.method == "POST":
                writes.append(url.path)
            return False

        page = self.open_page(320, 568, route="me", intercept=intercept)
        page.locator(".profile-edit-button").tap()
        choose = page.get_by_role("button", name="选择地区")
        choose.tap()
        sheet = page.locator("#region-dialog")
        sheet.get_by_text("正在读取地区…").wait_for()
        self.wait_for_held(page, held)
        self.assertEqual(len(held), 1)
        held[0].fulfill(json={"ok": True, "regions": {
            "浙江": ["杭州", "绍兴"], "北京": ["北京"], "江苏": ["南京", "苏州"],
        }})
        province = sheet.locator("[data-province]")
        city = sheet.locator("[data-city]")
        self.assertEqual(province.input_value(), "浙江")
        self.assertEqual(city.input_value(), "杭州")
        province.select_option("北京")
        self.assertEqual(city.input_value(), "北京")
        sheet.get_by_role("button", name="取消").tap()
        sheet.wait_for(state="detached")
        self.assertEqual(page.locator("#profile-city").input_value(), "浙江-杭州")
        choose.tap()
        province.select_option("江苏")
        confirm = sheet.get_by_role("button", name="使用此地区")
        self.assertTrue(confirm.is_disabled())
        city.select_option("苏州")
        page.add_style_tag(content="html { font-size: 200% !important; }")
        self.assertLessEqual(sheet.evaluate("el => el.scrollWidth - el.clientWidth"), 1)
        confirm.tap()
        sheet.wait_for(state="detached")
        self.assertEqual(page.locator("#profile-city").input_value(), "江苏-苏州")
        self.assertTrue(page.get_by_role("button", name="保存修改").is_enabled())
        self.assertEqual(len(held), 1)
        self.assertFalse(writes)

    def test_contact_remark_search_save_clear_and_large_type_stay_on_the_list(self):
        visits, writes = [], []
        note = {"88002": "同桌"}

        def intercept(r, url):
            if url.path == "/api/social/friends":
                r.fulfill(json={"ok": True, "items": [
                    {"user_id": "88002", "nickname": NAME, "city": "杭州"},
                    {"id": "88003", "nickname": "小川", "city": "苏州"},
                ]})
                return True
            if url.path in ("/api/profile/user", "/api/social/visit"):
                visits.append(url.path)
            if url.path != "/api/profile/remarks":
                return False
            if r.request.method == "POST":
                data = r.request.post_data_json
                writes.append(data)
                note[data["peer"]] = data["remark"]
                r.fulfill(json={"ok": True, "peer": data["peer"], "remark": data["remark"]})
            elif url.query:
                peer = parse_qs(url.query)["peer"][0]
                r.fulfill(json={"ok": True, "peer": peer, "remark": note.get(peer, "")})
            else:
                r.fulfill(json={"ok": True, "friend_remarks": note})
            return True

        p = self.open_page(320, 590, route="social?tab=friends", intercept=intercept)
        edit = p.locator('[data-action=edit-friend-remark][data-uid="88002"]')
        edit.get_by_text("同桌", exact=True).wait_for()
        p.locator("[data-contact-caption]").filter(has_text="昵称：" + NAME).wait_for()
        edit.tap()
        sheet = p.get_by_role("dialog", name="好友备注")
        field = sheet.get_by_role("textbox", name="备注名")
        self.assertEqual(field.input_value(), "同桌")
        field.fill("同:学")
        sheet.get_by_role("button", name="保存").tap()
        sheet.get_by_role("status").filter(has_text="英文冒号").wait_for()
        self.assertFalse(writes)
        field.fill("周末骑行")
        p.evaluate("document.documentElement.style.fontSize = '160%'")
        self.assertTrue(sheet.evaluate("e => e.scrollWidth <= e.clientWidth + 1"))
        sheet.get_by_role("button", name="保存").tap()
        sheet.wait_for(state="hidden")
        self.assertEqual(writes, [{"peer": "88002", "previous": "同桌", "remark": "周末骑行",
                                    "confirm_clear": False}])
        edit.get_by_text("周末骑行", exact=True).wait_for()
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
        p.evaluate("document.documentElement.style.fontSize = ''")
        search = p.locator("#friend-filter")
        for q in ("周末", NAME):
            search.fill(q)
            p.locator(".contact-total").filter(has_text="找到 1 位").wait_for()
            self.assertEqual(p.locator("[data-friend-row]:visible").count(), 1)
        search.fill("")
        edit.tap()
        sheet.get_by_role("button", name="清除备注").tap()
        sheet.get_by_role("button", name="保留").tap()
        self.assertEqual(field.input_value(), "周末骑行")
        field.fill("")
        sheet.get_by_role("button", name="保存").tap()
        self.assertEqual(len(writes), 1)
        sheet.get_by_role("button", name="确认清除").tap()
        sheet.wait_for(state="hidden")
        edit.get_by_text(NAME, exact=True).wait_for()
        self.assertEqual(writes[1], {"peer": "88002", "previous": "周末骑行", "remark": "", "confirm_clear": True})
        self.assertEqual(visits, [])
        self.assertEqual(p.locator("[data-contact-caption]").first.text_content(), "杭州")
        search.fill("骑行")
        p.locator("#friend-search-empty").wait_for()

    def test_contact_remark_old_list_and_uncertain_write_never_retry_or_replace_chat_identity(self):
        pending, writes, reads = [], [], []

        def intercept(r, url):
            if url.path == "/api/social/friends":
                r.fulfill(json={"ok": True, "items": [
                    {"id": "88002", "nickname": NAME}, {"id": "88003", "nickname": "桥"},
                ]})
                return True
            if url.path == "/api/im/message-policy":
                r.fulfill(json={"ok": True, "allowed_peers": ["88002"], "friend_remarks": {"88002": "旧备注"}})
                return True
            if url.path != "/api/profile/remarks":
                return False
            if r.request.method == "POST":
                writes.append(r.request.post_data_json)
                r.fulfill(status=202, json={"ok": False, "pending": True, "error": "暂时无法确认保存结果"})
            elif url.query:
                reads.append(url.query)
                r.fulfill(json={"ok": True, "peer": "88002", "remark": "旧备注" if not writes else "新备注"})
            else:
                pending.append(r)
            return True

        p = self.open_page(390, 800, route="social?tab=friends", intercept=intercept)
        edit = p.locator('[data-action=edit-friend-remark][data-uid="88002"]')
        edit.tap()
        sheet = p.locator("#remark-dialog")
        field = sheet.get_by_role("textbox", name="备注名")
        field.fill("新备注")
        sheet.get_by_role("button", name="保存").tap()
        retry = sheet.get_by_role("button", name="重新读取")
        retry.wait_for()
        self.assertTrue(sheet.get_by_role("button", name="保存").is_hidden())
        self.assertEqual(len(writes), 1)
        retry.tap()
        p.wait_for_function("document.querySelector('#remark-dialog input')?.value === '新备注'")
        sheet.get_by_role("button", name="取消").tap()
        self.assertEqual(reads, ["peer=88002"] * 2)
        self.assertEqual(len(writes), 1)
        self.assertTrue(pending)
        pending[-1].fulfill(json={"ok": True, "friend_remarks": {"88002": "旧备注", "88003": "同班"}})
        p.locator("[data-action=edit-friend-remark]").filter(has_text="同班").wait_for()
        edit.get_by_text("新备注", exact=True).wait_for()
        p.locator('#bottom-nav [data-route="msg"]').tap()
        card = p.locator('.conversation-card[data-uid="88002"]')
        card.get_by_text("新备注", exact=True).wait_for()
        self.assertEqual(card.get_attribute("data-name"), NAME)
        self.assertIn("新备注", card.get_attribute("aria-label"))
        card.tap()
        p.locator(".chat-head h2").filter(has_text="新备注").wait_for()
        self.assertEqual(p.evaluate("S.activePeerName"), NAME)
        self.assertNotIn("新备注", p.evaluate("JSON.stringify([S.conversations, localStorage, sessionStorage])"))
        self.assertEqual(p.evaluate("() => {resetMessageSession(); return S.friendRemarks.size;}"), 0)

    def test_message_policy_remark_does_not_require_a_profile_or_address_book_read(self):
        reads = []

        def intercept(r, url):
            if url.path == "/api/im/message-policy":
                r.fulfill(json={"ok": True, "allowed_peers": ["88002"], "blocked_peers": [], "match_peers": [],
                                "friend_remarks": {"88002": "同桌 <写作>"}})
                return True
            if url.path in ("/api/social/friends", "/api/profile/remarks"):
                reads.append(url.path)
            return False

        p = self.open_page(1280, 760, mobile=False, intercept=intercept)
        card = p.locator('.conversation-card[data-uid="88002"]')
        card.get_by_text("同桌 <写作>", exact=True).wait_for()
        self.assertIn("同桌 <写作>", card.get_attribute("aria-label"))
        self.assertEqual(card.get_attribute("data-name"), NAME)
        card.click()
        p.locator(".chat-head h2").filter(has_text="同桌 <写作>").wait_for()
        self.assertFalse(reads)
        self.assertEqual(p.evaluate("S.activePeerName"), NAME)

    def test_profile_navigation_keeps_only_my_edits_and_rechecks_live_values_and_consent(self):
        user = {"uid": "88001", "nickname": "初夏", "signature": "春天", "age": "27"}
        writes = []

        def intercept(r, url):
            if url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": user})
            elif url.path == "/api/profile/reset":
                writes.append(r.request.post_data_json)
                r.fulfill(json={"ok": True})
            else:
                return False
            return True

        p = self.open_page(320, 620, route="me", intercept=intercept)
        edit = p.locator(".profile-edit-button")
        edit.tap()
        form = p.locator(".profile-details-editor")
        check = form.locator(".profile-card-consent input")
        name = form.locator("#profile-nickname")
        name.fill("夏末微风")
        form.locator("#profile-signature").fill("沿着海岸散步")
        check.check()
        p.evaluate("go('settings')")
        user.update(nickname="九月", age="28", signature="在路上")
        p.evaluate("go('me')")
        p.get_by_role("button", name="继续编辑").tap()
        self.assertEqual(name.input_value(), "夏末微风")
        self.assertEqual(form.locator("#profile-age").input_value(), "28")
        self.assertFalse(check.is_checked())
        self.assertFalse(p.evaluate("""() => [localStorage, sessionStorage, history.state].some(
            value => JSON.stringify(value).includes('沿着海岸散步'))"""))
        check.check()
        save = form.locator("[type=submit]")
        self.assertTrue(save.is_disabled())
        form.locator(".profile-conflict").filter(has_text="九月").get_by_text("使用最新").tap()
        self.assertEqual(name.input_value(), "九月")
        self.assertFalse(check.is_checked())
        p.evaluate("go('me', {force:true})")
        p.get_by_role("button", name="继续编辑").tap()
        self.assertEqual(form.locator(".profile-conflict").count(), 1)
        form.locator(".profile-conflict").get_by_text("保留草稿").tap()
        self.assertEqual(form.locator("#profile-signature").input_value(), "沿着海岸散步")
        self.assertFalse(writes)
        save.tap()
        p.locator("#profile-editor").wait_for(state="hidden")
        self.assertEqual([(w["type"], w["value"]) for w in writes], [("签名设置", "沿着海岸散步")])
        self.assertIsNone(p.evaluate("S.profileDraft"))
        edit.tap()
        name.fill("仅供取消")
        p.locator("[data-action=cancel-profile-editor]").tap()
        p.get_by_role("button", name="放弃修改").tap()
        self.assertIsNone(p.evaluate("S.profileDraft"))
        edit.tap()
        name.fill("不能跨账号")
        p.evaluate("resetMessageSession()")
        self.assertIsNone(p.evaluate("S.profileDraft"))

    def test_profile_pending_after_navigation_can_only_read_back_even_with_an_invalid_name(self):
        user = {"uid": "88001", "nickname": "五月", "signature": "你好"}
        writes, held = [], []

        def intercept(r, url):
            if url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": user})
            elif url.path == "/api/profile/reset":
                writes.append(r.request.post_data_json)
                held.append(r)
            else:
                return False
            return True

        p = self.open_page(390, 780, route="me", intercept=intercept)
        p.locator(".profile-edit-button").tap()
        form = p.locator(".profile-details-editor")
        form.locator("#profile-signature").fill("等待核对")
        form.locator("[type=submit]").tap()
        self.wait_for_held(p, held)
        p.evaluate("go('settings')")
        p.evaluate("go('me')")
        p.get_by_role("button", name="继续编辑").tap()
        self.assertTrue(form.locator("[type=submit]").is_disabled())
        held[0].fulfill(status=202, json={"ok": False, "pending": True, "error": "结果待核对"})
        form.get_by_role("button", name="核对修改").wait_for()
        p.evaluate("go('me', {force:true})")
        p.get_by_role("button", name="继续编辑").tap()
        form.locator("#profile-nickname").fill("")
        user["signature"] = "等待核对"
        form.get_by_role("button", name="核对修改").tap()
        form.get_by_role("button", name="保存修改").wait_for()
        self.assertEqual(form.locator("#profile-nickname").input_value(), "")
        self.assertEqual(p.evaluate("S.profileDraft.edits.map(e => e.name)"), ["nickname"])
        self.assertEqual(len(writes), 1)

    def test_chat_block_is_explicit_and_an_older_policy_cannot_reopen_the_editor(self):
        visited, writes, held, waiting = [], [], [], []
        blocked = set()

        def intercept(r, url):
            if url.path == "/api/im/message-policy":
                if waiting:
                    waiting.pop()
                    held.append(r)
                else:
                    r.fulfill(json={"ok": True, "allowed_peers": ["88002"], "blocked_peers": sorted(blocked)})
            elif url.path == "/api/social/blacklist":
                self.assertEqual(parse_qs(url.query), {"peer": ["88002"]})
                r.fulfill(json={"ok": True, "peer": "88002", "blocked": "88002" in blocked})
            elif url.path == "/api/social/blacklist-add":
                writes.append(r.request.post_data_json)
                blocked.add("88002")
                r.fulfill(json={"ok": True, "peer": "88002", "blocked": True})
            elif url.path in {"/api/profile/user", "/api/social/visit"}:
                visited.append(url.path)
                r.fulfill(json={"ok": True})
            else:
                return False
            return True

        p = self.open_page(390, 760, intercept=intercept)
        p.locator(".conversation-card").first.tap()
        p.locator("#im-text").fill("未发送")
        p.locator(".chat-details summary").tap()
        add = p.locator(".chat-details [data-action=manage-user-block]")
        add.tap()
        sheet = p.locator("#block-dialog")
        submit = sheet.get_by_role("button", name="加入黑名单")
        submit.wait_for()
        self.assertEqual(writes, [])
        self.assertIn("88002", sheet.inner_text())
        self.assertIn("双方将无法私聊", sheet.inner_text())
        sheet.get_by_role("button", name="取消").tap()
        sheet.wait_for(state="detached")
        self.assertEqual(p.locator("#im-text").input_value(), "未发送")
        waiting.append(True)
        p.evaluate("void refreshMessagePolicy()")
        self.wait_for_held(p, held)
        p.locator(".chat-details summary").tap()
        add.tap()
        submit.tap()
        sheet.wait_for(state="detached")
        p.locator(".chat-readonly-notice").filter(has_text="当前无法与对方私聊").wait_for()
        held[0].fulfill(json={"ok": True, "allowed_peers": ["88002"], "blocked_peers": []})
        p.wait_for_timeout(160)
        self.assertFalse(p.evaluate("canStartPrivateChat('88002')"))
        self.assertTrue(p.locator("#im-text").is_hidden())
        self.assertEqual(writes, [{"peer": "88002"}])
        self.assertFalse(visited)
        self.assertEqual(p.evaluate("['1','88001','0','other'].map(id => blockMenuItem(id,'名'))"), [""] * 4)

    def test_blacklist_open_and_removal_keep_an_incoming_block_until_a_complete_policy(self):
        outgoing = {"88002", "88004"}
        writes, policies = [], []

        def intercept(r, url):
            if url.path == "/api/im/message-policy":
                policies.append(True)
                peers = sorted(outgoing | {"88002", "88003"})
                r.fulfill(json={"ok": True, "allowed_peers": ["88002", "88004"], "blocked_peers": peers})
            elif url.path == "/api/social/blacklist" and url.query:
                r.fulfill(json={"ok": True, "peer": "88002", "blocked": "88002" in outgoing})
            elif url.path == "/api/social/blacklist":
                r.fulfill(json={"ok": True, "items": [{"id": i, "nickname": "小夏" + i} for i in sorted(outgoing)]})
            elif url.path == "/api/social/blacklist-del":
                writes.append(r.request.post_data_json)
                outgoing.remove("88002")
                r.fulfill(json={"ok": True, "blocked": False, "peer": "88002"})
            else:
                return False
            return True

        p = self.open_page(360, 760, intercept=intercept)
        p.wait_for_function("S.messagePolicyReady")
        p.evaluate("go('social')")
        p.locator("[data-action=social-tab][data-tab=black]").first.tap()
        remove = p.locator('[data-action=unblock-user][data-uid="88002"]')
        remove.wait_for()
        self.assertTrue(p.evaluate("S.blockedPrivateMessagePeers.has('88003')"))
        remove.tap()
        sheet = p.locator("#block-dialog")
        self.assertFalse(writes)
        sheet.get_by_role("button", name="移出黑名单").tap()
        remove.wait_for(state="detached")
        p.wait_for_function("!S.messagePolicyRefreshPromise")
        self.assertEqual(p.evaluate("[...S.blockedPrivateMessagePeers].sort()"), ["88002", "88003", "88004"])
        self.assertFalse(p.evaluate("canStartPrivateChat('88002')"))
        self.assertGreaterEqual(len(policies), 2)
        self.assertEqual(writes, [{"peer": "88002"}])

    def test_profile_blacklist_failure_is_read_only_and_late_close_stays_on_profile(self):
        visits, writes, reads = [], [], []

        def intercept(r, url):
            if url.path == "/api/social/visit":
                visits.append(True)
                r.fulfill(json={"ok": True})
            elif url.path == "/api/social/blacklist":
                reads.append(url.query)
                if len(reads) == 1:
                    r.fulfill(status=503, json={"ok": False})
                else:
                    r.fulfill(json={"ok": True, "peer": "88002", "blocked": bool(writes)})
            elif url.path == "/api/social/blacklist-add":
                writes.append(r.request.post_data_json)
                r.fulfill(status=202, json={"ok": False, "pending": True, "error": "结果待核对"})
            elif url.path == "/api/im/message-policy":
                r.fulfill(json={"ok": True, "allowed_peers": ["88002"],
                                "blocked_peers": ["88002"] if writes else []})
            else:
                return False
            return True

        p = self.open_page(1024, 720, mobile=False, intercept=intercept)
        p.locator(".conversation-card").first.click()
        p.locator(".chat-details summary").click()
        p.locator(".chat-profile").click()
        profile = p.locator("#profile-dialog")
        profile.locator(".profile-options summary").click()
        profile.locator("[data-action=manage-user-block]").click()
        sheet = p.locator("#block-dialog")
        retry = sheet.get_by_role("button", name="重新核对")
        retry.wait_for()
        self.assertTrue(sheet.get_by_role("button", name="加入黑名单").is_hidden())
        retry.click()
        sheet.get_by_role("button", name="加入黑名单").click()
        retry.wait_for()
        self.assertEqual(writes, [{"peer": "88002"}])
        self.assertFalse(p.evaluate("canStartPrivateChat('88002')"))
        retry.click()
        sheet.wait_for(state="detached")
        self.assertTrue(profile.is_visible())
        self.assertEqual(reads, ["peer=88002"] * 3)
        self.assertEqual(len(writes), 1)
        self.assertEqual(len(visits), 1)
        self.assertTrue(profile.locator("[data-action=open-chat]").is_hidden())
        p.go_back()
        profile.wait_for(state="hidden")

    def test_chat_report_uploads_only_the_chosen_evidence_and_never_visits_or_resends(self):
        reports, visits = [], []

        def intercept(r, url):
            if url.path == "/api/social/report":
                reports.append(r.request.headers["content-type"])
                r.fulfill(status=202, json={"ok": False, "pending": True})
            elif url.path in {"/api/social/visit", "/api/profile/user"}:
                visits.append(url.path)
                r.fulfill(json={"ok": True})
            else:
                return False
            return True

        p = self.open_page(320, 568, intercept=intercept, init_script="""
            window.reportInputs = [];
            const request = window.fetch;
            window.fetch = (url, opts) => {
              if (url === '/api/social/report') {
                window.reportInputs.push([...opts.body].map(([key, value]) =>
                  [key, value instanceof File ? value.name : value]));
              }
              return request(url, opts);
            };
        """)
        p.locator(".conversation-card").first.tap()
        p.locator("#im-text").fill("不应随举报上传的私信")
        p.locator(".chat-details summary").tap()
        p.get_by_role("button", name="举报对话").tap()
        form = p.locator("[data-form=social-report]")
        save = form.locator("[type=submit]")
        save.tap()
        form.get_by_text("请说明需要核实的情况").wait_for()
        self.assertFalse(reports)
        form.locator("#report-category").select_option("垃圾广告")
        form.locator("#report-file").set_input_files([self.portrait_fixture()] * 2)
        first = form.get_by_role("button", name="查看第 1 张图片")
        first.tap()
        viewer = p.locator("#report-preview-dialog")
        image = viewer.locator("img")
        image.wait_for()
        self.assertTrue(image.evaluate("e => e.complete && e.naturalWidth > 0 && e.src.startsWith('blob:')"))
        viewer.get_by_role("button", name="放大").tap()
        self.assertTrue(viewer.locator(".report-viewport").evaluate("e => e.scrollWidth > e.clientWidth"))
        self.assertTrue(viewer.evaluate("e => e.scrollWidth <= e.clientWidth + 1"))
        viewer.get_by_role("button", name="适应宽度").tap()
        self.assertTrue(viewer.locator(".report-viewport").evaluate("e => e.scrollWidth <= e.clientWidth + 1"))
        p.go_back()
        viewer.wait_for(state="detached")
        self.assertTrue(first.evaluate("el => el === document.activeElement"))
        self.assertEqual(form.locator("#report-category").input_value(), "垃圾广告")
        form.get_by_role("button", name="移除第 2 张图片").tap()
        self.assertEqual(form.locator(".report-photos canvas").count(), 1)
        self.assertFalse(reports)
        self.assertTrue(p.locator("#relationship-dialog").evaluate("d => d.scrollWidth <= d.clientWidth + 1"))
        save.tap()
        form.get_by_text("暂未确认举报结果，请勿重复提交").wait_for()
        self.assertFalse(save.count())
        self.assertEqual(len(reports), 1)
        self.assertIn("multipart/form-data", reports[0])
        self.assertEqual(p.evaluate("window.reportInputs"), [[
            ["type", "user"], ["itemid", "88002"], ["category", "垃圾广告"],
            ["reason", ""], ["scene", "聊天"], ["file", "evidence"],
        ]])
        p.go_back()
        form.wait_for(state="hidden")
        self.assertEqual(p.locator("#im-text").input_value(), "不应随举报上传的私信")
        self.assertEqual(visits, [])
        self.assertEqual(len(reports), 1)

    def test_report_lookup_never_reuses_files_between_targets_and_keeps_text_after_refusal(self):
        writes = []

        def intercept(r, url):
            if url.path != "/api/social/report":
                return False
            writes.append(r.request.post_data_json)
            r.fulfill(status=422, json={"ok": False, "outcome": "not_submitted", "error": "请核对举报内容"})
            return True

        p = self.open_page(390, 800, route="social?tab=visitors", intercept=intercept)
        p.locator(".relationship-tools summary").tap()
        p.locator("[data-action=relationship-report]").tap()
        form = p.locator("[data-form=social-report]")
        form.locator("#report-id").fill("88002")
        form.locator("#report-scene").select_option("头像")
        form.locator("#report-file").set_input_files(self.portrait_fixture())
        form.locator("canvas").wait_for()
        form.locator("#report-id").fill("88004")
        self.assertFalse(form.locator("canvas").count())
        form.locator("#report-scene").select_option("好友申请")
        form.locator("#report-category").select_option("其它")
        form.locator("[type=submit]").tap()
        self.assertFalse(writes)
        form.locator("#report-reason").fill("请核实该申请")
        form.locator("[type=submit]").tap()
        form.get_by_text("请核对举报内容").wait_for()
        self.assertEqual(form.locator("#report-reason").input_value(), "请核实该申请")
        self.assertEqual(writes, [{"type": "user", "itemid": "88004", "category": "其它",
                                   "scene": "好友申请", "reason": "请核实该申请"}])
        p.locator("[data-action=relationship-close]").tap()
        form.locator("textarea").wait_for(state="detached")
        self.assertFalse(p.evaluate("JSON.stringify([localStorage, sessionStorage, history.state]).includes('请核实该申请')"))

    def test_post_report_binds_the_post_not_the_author_and_returns_to_the_menu(self):
        writes = []

        def intercept(r, url):
            if url.path == "/api/moments/posts":
                r.fulfill(json={"ok": True, "items": [
                    {"id": "202", "author_id": "88002", "nickname": NAME, "content": "江南细雨"}
                ]})
            elif url.path == "/api/social/report":
                writes.append(r.request.post_data_json)
                r.fulfill(json={"ok": True, "outcome": "submitted"})
            else:
                return False
            return True

        p = self.open_page(1220, 820, mobile=False, route="moments", intercept=intercept)
        more = p.locator("#moment-feed .moment-menu summary").first
        more.click()
        p.locator("[data-action=moment-report]").first.click()
        form = p.locator("[data-form=social-report]")
        form.get_by_text("动态编号 202").wait_for()
        self.assertTrue(form.locator(".report-evidence").is_hidden())
        form.locator("#report-category").select_option("造谣传谣")
        form.locator("[type=submit]").click()
        form.wait_for(state="hidden")
        p.wait_for_function("document.activeElement === document.querySelector('#moment-feed .moment-menu summary')")
        self.assertEqual(writes, [{"type": "post", "itemid": "202", "category": "造谣传谣",
                                   "scene": "", "reason": ""}])

    def test_photo_order_is_local_until_confirmed_and_controls_the_album_and_public_post(self):
        from io import BytesIO
        from PIL import Image

        photos = []
        for color in ("red", "green", "blue"):
            stream = BytesIO()
            Image.new("RGB", (112, 84), color).save(stream, "PNG")
            photos.append({"name": color + ".png", "mimeType": "image/png", "buffer": stream.getvalue()})

        for album in (True, False):
            with self.subTest(album=album):
                writes = []

                def intercept(r, url):
                    if url.path == "/api/profile/album" and r.request.method == "GET":
                        r.fulfill(json={"ok": True, "can_apply": True, "photos": [], "revision": ""})
                    elif url.path in {"/api/profile/album", "/api/moments/publish-media"}:
                        writes.append(url.path)
                        r.fulfill(json={"ok": True, "submitted": True})
                    else:
                        return False
                    return True

                p = self.open_page(320, 568, route="me" if album else "moments", intercept=intercept, init_script="""
                    window.uploadPixels = [];
                    const send = window.fetch;
                    window.fetch = async (url, options) => {
                      if (options.method === 'POST' && ['/api/profile/album','/api/moments/publish-media'].includes(url)) {
                        for (const f of options.body.getAll('file')) {
                          const el = new Image();
                          el.src = URL.createObjectURL(f);
                          await el.decode();
                          const ctx = document.createElement('canvas').getContext('2d');
                          ctx.drawImage(el, 0, 0);
                          const rgb = [...ctx.getImageData(1, 1, 1, 1).data.slice(0, 3)];
                          uploadPixels.push(rgb.indexOf(Math.max(...rgb)));
                          URL.revokeObjectURL(el.src);
                        }
                      }
                      return send(url, options);
                    };
                """)
                if album:
                    p.locator(".profile-edit-button").tap()
                    p.get_by_role("button", name="个人相册").tap()
                    surface = p.locator("#showcase-dialog")
                    picker = surface.locator("input[type=file]")
                else:
                    p.locator("details.moment-compose > summary").tap()
                    surface = p.locator("[data-form=moment-publish]")
                    surface.locator("textarea").fill("三月的颜色")
                    picker = surface.locator("[data-moment-media=image]")
                picker.set_input_files(photos)
                order = surface.get_by_role("button", name="调整顺序")
                order.wait_for()
                urls = surface.locator("img").evaluate_all("images => images.map(i => i.src)")
                self.assertEqual(len(urls), 3)
                self.assertFalse(writes)
                order.tap()
                sheet = p.locator("#photo-order-dialog")
                tiles = sheet.locator(".photo-order-grid button")
                tiles.first.tap()
                self.assertEqual(tiles.first.get_attribute("aria-pressed"), "true")
                self.assertTrue(sheet.get_by_text("完成排序").is_disabled())
                tiles.last.tap()
                self.assertTrue(sheet.evaluate("el => el.scrollWidth <= el.clientWidth"))
                p.go_back()
                sheet.wait_for(state="detached")
                self.assertTrue(surface.is_visible())
                self.assertEqual(surface.locator("img").evaluate_all("images => images.map(i => i.src)"), urls)
                order.tap()
                tiles.nth(1).tap()
                tiles.first.tap()
                sheet.get_by_text("还原顺序").tap()
                tiles.first.tap()
                tiles.last.tap()
                sheet.get_by_text("完成排序").tap()
                sheet.wait_for(state="detached")
                self.assertTrue(surface.is_visible())
                self.assertEqual(surface.locator("img").evaluate_all("images => images.map(i => i.src)"), urls[::-1])
                self.assertEqual(writes, [])
                surface.get_by_role("button", name="提交审核" if album else "公开发布").tap()
                self.wait_for_held(p, writes)
                self.assertEqual(p.evaluate("window.uploadPixels"), [2, 1, 0])
                self.assertEqual(writes, ["/api/profile/album" if album else "/api/moments/publish-media"])
                p.close()

    def test_profile_edit_stale_consent_and_preflight_failure_are_not_saved_or_discarded(self):
        writes = []

        def intercept(r, url):
            if url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": {"uid": "88001", "nickname": "春天", "property": "双"}})
            elif url.path == "/api/profile/reset":
                data = r.request.post_data_json
                writes.append({key: value for key, value in data.items() if key != "operation_id"})
                if len(writes) == 1:
                    r.fulfill(status=409, json={"ok": False, "code": "PROFILE_EDIT_CONFLICT",
                                                "user": {"nickname": "在海边"}, "outcome": "not_submitted"})
                elif len(writes) == 2:
                    r.fulfill(status=503, json={"ok": False, "outcome": "not_submitted",
                                                "error": "暂时无法核对原资料，本项没有提交"})
                else:
                    r.fulfill(json={"ok": True, "user": {"nickname": "夏天"}})
            else:
                return False
            return True

        p = self.open_page(375, 720, route="me", intercept=intercept)
        p.locator(".profile-edit-button").tap()
        form = p.locator(".profile-details-editor")
        name = form.locator("#profile-nickname")
        name.fill("夏天")
        check = form.locator(".profile-card-consent input")
        check.check()
        save = form.locator("[type=submit]")
        save.tap()
        form.locator(".profile-conflict").filter(has_text="在海边").wait_for()
        self.assertEqual(name.input_value(), "夏天")
        self.assertEqual(p.locator(".profile-head h2").inner_text(), "在海边")
        self.assertTrue(save.is_disabled())
        self.assertFalse(check.is_checked())
        form.get_by_text("保留草稿").tap()
        self.assertTrue(save.is_disabled())
        check.check()
        save.tap()
        form.locator(".profile-save-feedback").filter(has_text="没有提交").wait_for()
        self.assertEqual(save.inner_text(), "保存修改")
        self.assertEqual(name.input_value(), "夏天")
        save.tap()
        form.wait_for(state="hidden")
        self.assertEqual(writes, [
            {"type": "昵称设置", "value": "夏天", "previous": value, "card_confirmed": True}
            for value in ("春天", "在海边", "在海边")
        ])

    def test_public_card_name_wins_over_older_resolved_im_directory_and_sender(self):
        p = self.open_page(375, 720)
        values = p.evaluate("""() => {
          const peer = "88002";
          const previous = { peer_id: peer, nickname: "旧昵称", profile_resolved: true };
          rememberConversationProfile(peer, {id: peer, nickname: "公开新昵称"}, {publicProfile: true});
          rememberConversationProfile(peer, {id: peer, nickname: "旧昵称"});
          const current = applyCachedConversationProfile(previous);
          const sender = incomingMessageSenderInfo({nickname: "旧昵称"}, current, peer);
          return [current.nickname, sender.name];
        }""")
        self.assertEqual(values, ["公开新昵称", "公开新昵称"])

    def test_inspect_public_nickname_never_saves_visits_or_consumes_a_draft(self):
        reads, writes = [], []

        def intercept(r, url):
            if url.path == "/api/profile/me" and parse_qs(url.query).get("inspect") == ["1"]:
                reads.append((r.request.method, parse_qs(url.query)))
                if len(reads) == 1:
                    r.fulfill(status=202, json={"ok": False, "pending": True, "public_nickname": "旧名字"})
                else:
                    r.fulfill(json={"ok": True, "user": {"nickname": "新名字"}, "confirmed_by": "profile"})
            elif url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": {"uid": "88001", "nickname": "新名字"}})
            elif url.path in ("/api/profile/reset", "/api/profile/user"):
                writes.append(url.path)
                r.fulfill(status=500, json={"ok": False})
            else:
                return False
            return True

        p = self.open_page(320, 640, route="me", intercept=intercept)
        p.locator(".profile-edit-button").tap()
        button = p.get_by_role("button", name="核对公开昵称")
        button.tap()
        p.locator("[data-public-name-result]").filter(has_text="仍显示「旧名字」").wait_for()
        p.locator("#profile-nickname").fill("新草稿")
        button.tap()
        p.locator("[data-public-name-result]").filter(has_text="均显示「新名字」").wait_for()
        self.assertEqual(p.locator("#profile-nickname").input_value(), "新草稿")
        self.assertFalse(p.locator(".profile-card-consent input").is_checked())
        self.assertTrue(p.locator("#profile-editor").evaluate("e => e.scrollWidth <= e.clientWidth + 1"))
        self.assertEqual(reads, [("GET", {"verify_nickname": ["1"], "inspect": ["1"]})] * 2)
        self.assertFalse(writes)

    def test_unconfirmed_nickname_only_checks_published_name_and_never_renames_twice(self):
        writes, checks = [], []

        def intercept(r, url):
            if url.path == "/api/profile/me" and parse_qs(url.query).get("verify_nickname") == ["1"]:
                checks.append(True)
                if len(checks) == 1:
                    r.fulfill(status=202, json={"ok": False, "pending": True, "error": "公开资料尚未更新"})
                else:
                    r.fulfill(json={"ok": True, "user": {"nickname": "夏天"}, "confirmed_by": "profile"})
            elif url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": {"uid": "88001", "nickname": "春天", "property": "双"}})
            elif url.path == "/api/profile/reset":
                writes.append(r.request.post_data_json["value"])
                r.fulfill(status=202, json={"ok": False, "pending": True, "error": "昵称尚未同步"})
            else:
                return False
            return True

        p = self.open_page(375, 720, route="me", intercept=intercept)
        p.locator(".profile-edit-button").tap()
        form = p.locator(".profile-details-editor")
        form.locator("#profile-nickname").fill("夏天")
        form.locator(".profile-card-consent input").check()
        form.locator("[type=submit]").tap()
        check = form.get_by_role("button", name="核对修改")
        check.tap()
        form.locator(".profile-save-feedback").filter(has_text="公开资料尚未更新").wait_for()
        self.assertEqual(p.locator(".profile-head h2").inner_text(), "春天")
        check.tap()
        form.wait_for(state="hidden")
        self.assertEqual(p.locator(".profile-head h2").inner_text(), "夏天")
        self.assertEqual((writes, len(checks)), (["夏天"], 2))

    def test_confirmed_profile_batch_survives_navigation_but_never_authorizes_a_later_save(self):
        writes, held = [], []
        user = {"uid": "88001", "nickname": "初夏", "property": "双"}

        def intercept(r, url):
            if url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": user})
            elif url.path == "/api/profile/reset":
                data = r.request.post_data_json
                writes.append((data["type"], data["value"], data["card_confirmed"]))
                if len(writes) == 1:
                    held.append(r)
                else:
                    user["property"] = "Z"
                    r.fulfill(json={"ok": True, "user": {"property": "Z"}})
            else:
                return False
            return True

        page = self.open_page(375, 760, route="me", intercept=intercept)
        page.locator(".profile-edit-button").tap()
        form = page.locator(".profile-details-editor")
        check = form.locator(".profile-card-consent input")
        form.locator("#profile-nickname").fill("初秋")
        form.locator("#profile-property").select_option("Z")
        check.check()
        form.locator("[type=submit]").tap()
        self.wait_for_held(page, held)
        page.evaluate("go('settings')")
        page.evaluate("go('me')")
        page.get_by_role("button", name="继续编辑").tap()
        self.assertTrue(check.is_disabled())
        self.assertFalse(check.is_checked())
        user["nickname"] = "初秋"
        held[0].fulfill(json={"ok": True, "user": {"nickname": "初秋"}})
        form.wait_for(state="hidden")
        self.assertEqual(writes, [("昵称设置", "初秋", True), ("属性设置", "Z", True)])
        page.locator(".profile-edit-button").tap()
        form.locator("#profile-property").select_option("双")
        self.assertFalse(check.is_checked())
        self.assertTrue(form.locator("[type=submit]").is_disabled())

    def test_profile_editor_adapts_to_large_type_and_counts_the_current_draft(self):
        def intercept(route, url):
            if url.path != "/api/me":
                return False
            route.fulfill(json={"ok": True, "user": {
                "uid": "88001", "logged_in": True, "nickname": "云舒", "signature": "慢慢走"
            }})
            return True

        page = self.open_page(320, 568, route="me", intercept=intercept)
        page.locator(".profile-edit-button").click()
        form = page.locator(".profile-details-editor")
        submit = form.get_by_role("button", name="保存修改")
        counter = form.locator("#profile-signature-count")
        self.assertEqual(counter.text_content(), "3 / 30")
        self.assertTrue(submit.is_disabled())
        # Read both positions in one frame, even while the editor is scrolling into view.
        row_offset = """form => form.querySelector('#profile-gender').getBoundingClientRect().y -
            form.querySelector('#profile-city').getBoundingClientRect().y"""
        self.assertAlmostEqual(form.evaluate(row_offset), 0, delta=2)
        form.locator("textarea").fill("今天要去散步")
        self.assertEqual(counter.text_content(), "6 / 30")
        self.assertTrue(submit.is_enabled())
        page.evaluate("document.documentElement.style.fontSize = '200%'")
        self.assertGreater(form.evaluate(row_offset), 0)
        self.assertTrue(form.evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.assertTrue(page.locator(".profile-head h2").evaluate("""el =>
            el.scrollWidth <= el.clientWidth && el.offsetHeight <= parseFloat(getComputedStyle(el).lineHeight) + 1
        """))
        form.get_by_role("button", name="取消", exact=True).click()
        form.get_by_role("button", name="放弃修改", exact=True).click()
        page.locator(".profile-edit-button").click()
        self.assertEqual(counter.text_content(), "3 / 30")
        self.assertTrue(submit.is_disabled())

    def test_profile_partial_failure_only_resubmits_the_unsaved_field(self):
        requests = []
        user = {"uid": "88001", "nickname": "旧昵称", "city": "杭州", "signature": "你好"}

        def intercept(route, url):
            if url.path == "/api/profile/me":
                route.fulfill(json={"ok": True, "user": user})
                return True
            if url.path == "/api/profile/reset":
                body = route.request.post_data_json
                requests.append(body["type"])
                if len(requests) == 2:
                    route.fulfill(json={"ok": False, "error": "城市暂未保存"})
                else:
                    user["nickname" if body["type"] == "昵称设置" else "city"] = body["value"]
                    route.fulfill(json={"ok": True})
                return True

        page = self.open_page(route="me", intercept=intercept)
        page.locator(".profile-edit-button").click()
        form = page.locator('[data-form="profile-details"]')
        submit = form.locator('[type="submit"]')
        self.assertTrue(submit.is_disabled())
        form.locator("#profile-nickname").fill("新昵称")
        form.locator("#profile-city").fill("苏州")
        self.assertTrue(submit.is_disabled())
        form.get_by_role("checkbox", name="我已了解，本次修改可能消耗改名卡。").check()
        submit.click()
        form.locator('#profile-city[aria-invalid="true"]').wait_for()
        self.assertIn("已保存 1 项", form.inner_text())
        message = form.locator("#profile-city + .profile-save-feedback")
        self.assertTrue(message.is_visible())
        self.assertEqual(form.locator("#profile-city").get_attribute("aria-errormessage"), message.get_attribute("id"))
        self.assertEqual(form.locator("#profile-city").input_value(), "苏州")
        self.assertEqual(page.locator(".profile-head h2").inner_text(), "新昵称")
        self.assertEqual(requests, ["昵称设置", "地区设置"])
        # Another view can refresh the user object before a retry.
        page.evaluate("S.user.nickname = '旧昵称'")
        submit.click()
        page.locator("#profile-editor").wait_for(state="hidden")
        self.assertEqual(requests, ["昵称设置", "地区设置", "地区设置"])
        self.assertIn("苏州", page.locator(".profile-head").inner_text())

    @staticmethod
    def comment_response(page, **payload):
        import json
        from bbw_protocol.client import _parse_result
        from bbw_web.bff_server import _comment_page

        raw = _parse_result(200, json.dumps({"code": 200, **payload}), {})
        return _comment_page(raw, "88001", page)

    def test_private_comments_follow_only_valid_bff_pages_and_retry_without_losing_the_reply(self):
        pages = []
        first = {"id": "201", "author_id": "88003", "nickname": "岸边", "content": "第一条"}
        responses = [
            {"list": [first], "has_more": True, "next_page": 3},
            {"list": [], "next_page": 5},
            {"list": [first], "next_page": 6},
            {"list": [], "next_page": 7},
            {"list": [{"id": "202", "author_id": "88004", "content": "第二条"}], "next_page": 6},
            {"list": [{"id": "203", "author_id": "88005", "content": "第三条"}], "has_more": False},
        ]

        def intercept(route, url):
            if url.path == "/api/moments/posts":
                route.fulfill(json={"ok": True, "has_more": False, "items": [
                    {"id": "200", "author_id": "88002", "nickname": NAME,
                     "content": "春天", "comment_count": 999, "hide_comment": True}
                ]})
            elif url.path == "/api/moments/comments":
                params = parse_qs(url.query)
                pages.append(int(params["page"][0]))
                self.assertEqual(params["hide_comment"], ["1"])
                route.fulfill(json=self.comment_response(pages[-1], **responses.pop(0)))
            else:
                return False
            return True

        page = self.open_page(route="moments", intercept=intercept)
        page.locator("[data-action=moment-toggle-comments]").tap()
        page.locator("[data-action=moment-comment-reply]").click()
        text = page.get_by_role("textbox", name="评论内容")
        text.fill("回复草稿")
        more = page.locator("[data-action=moment-more-comments]")
        retry = page.locator("[data-action=moment-retry-comments]")
        for _ in range(3):
            old = more.element_handle()
            more.click()
            old.wait_for_element_state("hidden")
        retry.wait_for()
        self.assertEqual(more.count(), 0)
        self.assertEqual(pages, [1, 3, 5, 6])
        retry.click()
        page.locator('[data-comment-id="202"]').wait_for()
        retry.click()
        page.locator('[data-comment-id="203"]').wait_for()
        self.assertEqual(pages, [1, 3, 5, 6, 6, 6])
        self.assertEqual(page.locator("[data-comment-row]").count(), 3)
        self.assertEqual(more.count() + retry.count(), 0)
        self.assertEqual(text.input_value(), "回复草稿")
        self.assertIn("岸边", page.locator("[data-reply-label]").inner_text())

    def test_private_comment_badge_alone_does_not_reveal_a_next_page(self):
        def intercept(route, url):
            if url.path == "/api/moments/posts":
                route.fulfill(json={"ok": True, "items": [
                    {"id": "200", "author_id": "88002", "nickname": NAME,
                     "content": "春天", "comment_count": 999, "hide_comment": True}
                ]})
            elif url.path == "/api/moments/comments":
                route.fulfill(json=self.comment_response(1, list=[
                    {"id": "201", "author_id": "72", "content": "hello"},
                ]))
            else:
                return False
            return True

        page = self.open_page(route="moments", intercept=intercept)
        page.locator("[data-action=moment-toggle-comments]").tap()
        page.locator('[data-comment-id="201"]').wait_for()
        self.assertEqual(page.locator(".comment-load-more").count(), 0)

    def test_comment_pagination_preserves_reply_and_prevents_unintended_public_comment(self):
        pages, sends = [], []

        def intercept(route, url):
            if url.path == "/api/moments/posts":
                route.fulfill(json={"ok": True, "has_more": False, "items": [
                    {"id": "200", "author_id": "88002", "nickname": NAME, "content": "春天", "comment_count": 2}
                ]})
            elif url.path == "/api/moments/comments":
                page_no = parse_qs(url.query)["page"][0]
                pages.append(page_no)
                comments = [{"id": "201", "author_id": "88003", "nickname": "岸边", "content": "一起去吗"}]
                if page_no == "2":
                    comments.append({"id": "202", "author_id": "88004", "nickname": "晴天", "main_id": "201",
                                     "content": "周六可以"})
                route.fulfill(json=self.comment_response(int(page_no), list=comments, has_more=page_no == "1"))
            elif url.path == "/api/moments/comment":
                sends.append(route.request.post_data_json)
                route.fulfill(json={"ok": True})
            else:
                return False
            return True

        page = self.open_page(route="moments", intercept=intercept)
        page.locator('[data-action="moment-toggle-comments"]').tap()
        page.locator('[data-action="moment-comment-reply"]').click()
        text = page.get_by_role("textbox", name="评论内容")
        text.fill("可以的")
        text.dispatch_event("keydown", {"key": "Enter", "isComposing": True})
        text.press("Shift+Enter")
        self.assertEqual(text.input_value(), "可以的\n")
        self.assertEqual(sends, [])
        text.fill("可以的")
        page.locator("[data-action=moment-more-comments]").tap()
        page.locator('[data-comment-id="202"]').wait_for()
        self.assertEqual(page.locator("[data-comment-row]").count(), 2)
        self.assertEqual(pages, ["1", "2"])
        self.assertEqual(text.input_value(), "可以的")
        self.assertIn("岸边", page.locator("[data-reply-label]").inner_text())
        self.assertEqual(page.locator("[data-action=moment-more-comments]").count(), 0)
        page.locator('[data-comment-id="201"]').evaluate("row => row.remove()")
        text.press("Enter")
        page.get_by_text("原评论已不可用", exact=False).first.wait_for()
        self.assertEqual(sends, [])
        self.assertEqual(text.input_value(), "可以的")
        page.locator("[data-action=moment-cancel-reply]").click()
        self.assertEqual(text.input_value(), "可以的")
        text.press("Enter")
        self.wait_for_held(page, sends)
        self.assertNotIn("parent_comment_id", sends[0])
        self.assertEqual(sends[0]["main_id"], "0")
        self.assertEqual(sends[0]["text"], "可以的")
        page.locator("[data-action=moment-more-comments]").wait_for()

    def test_clear_moment_draft_requires_second_click_and_never_publishes(self):
        published = []

        def intercept(route, url):
            if url.path == "/api/moments/publish":
                published.append(route.request.post_data_json)
                route.fulfill(json={"ok": True})
                return True

        page = self.open_page(320, 568, route="moments", intercept=intercept)
        summary = page.locator("details.moment-compose > summary")
        summary.click()
        form = page.locator('form[data-form="moment-publish"]')
        text = form.locator("textarea")
        visibility = form.locator('[name="visibility_scope"]')
        clear = form.locator('[data-action="clear-moment-draft"]')
        submit = form.locator('button[type="submit"]')
        self.assertTrue(clear.is_hidden())
        self.assertTrue(submit.is_disabled())
        visibility.select_option(label="仅自己可见")
        self.assertTrue(clear.is_visible())
        self.assertTrue(submit.is_disabled())
        text.fill("春日记事")
        for percent in (150, 200):
            page.evaluate("z => document.documentElement.style.fontSize = z + '%'", percent)
            self.assertTrue(form.evaluate("""form => {
              const box = form.getBoundingClientRect();
              return [...form.querySelectorAll('.moment-compose-submit-row button')].every(el => {
                const r = el.getBoundingClientRect();
                return r.left >= box.left && r.right <= box.right && el.scrollWidth <= el.clientWidth + 1;
              });
            }"""), percent)
        page.evaluate("document.documentElement.style.fontSize = ''")
        clear.tap()
        self.assertEqual(clear.inner_text(), "确认清空")
        self.assertEqual(text.input_value(), "春日记事")
        text.fill("春日记事 第二稿")
        self.assertEqual(clear.inner_text(), "清空草稿")
        clear.tap()
        self.assertEqual(text.input_value(), "春日记事 第二稿")
        clear.tap()
        self.assertEqual(text.input_value(), "")
        self.assertEqual(visibility.input_value(), "公开")
        self.assertTrue(clear.is_hidden())
        self.assertTrue(submit.is_disabled())
        self.assertIsNone(page.evaluate("S.momentDraft"))
        self.assertEqual(published, [])

    def test_message_first_navigation_and_retired_match_tab(self):
        retired = []

        def intercept(route, url):
            if "bottle" in url.path:
                retired.append(url.path)
            return False

        page = self.open_page(390, 844, route="", intercept=intercept)
        page.locator(".conversation-card").first.wait_for()
        self.assertEqual(page.evaluate("S.route"), "msg")
        self.assertEqual(page.locator("#bottom-nav [data-route]").evaluate_all(
            "buttons => buttons.map(button => button.dataset.route)"
        ), ["msg", "nearby", "moments", "me"])
        page.locator("[data-action=open-contacts]:visible").first.tap()
        page.get_by_text("通讯录", exact=True).first.wait_for()
        page.get_by_role("button", name="返回消息", exact=True).first.click()
        page.locator(".conversation-card").first.wait_for()
        page.evaluate("location.hash = '#/match?tab=bottle'")
        page.locator("#match-stats").wait_for()
        self.assertEqual(page.evaluate("location.hash"), "#/match?tab=match")
        self.assertNotIn("漂流瓶", page.locator("body").inner_text())
        self.assertEqual(retired, [])

    def test_navigation_tracks_the_contacts_entry_and_reselects_without_history_loops(self):
        for width, nav in [(390, "#bottom-nav"), (1280, "#primary-nav")]:
            with self.subTest(width=width):
                p = self.open_page(width, 800, mobile=width < 640)
                p.locator(".conversation-card").first.wait_for()
                current = p.locator(f"{nav} [aria-current=page]")
                p.locator("[data-action=open-contacts]:visible").first.click()
                p.locator('[data-action="social-tab"][data-tab="follows"]').click()
                p.wait_for_function("S.socialTab === 'follows'")
                self.assertEqual(current.count(), 1)
                self.assertEqual(current.get_attribute("data-route"), "msg")
                here = p.evaluate("history.length")
                p.locator(f"{nav} [data-route=msg]").click()
                p.locator(".conversation-card").first.wait_for()
                self.assertEqual(p.evaluate("history.length"), here)
                p.locator(f"{nav} [data-route=me]").click()
                p.locator("#mine-tab-social").click()
                p.locator("[data-action=mine-return][aria-label=返回我的]").wait_for()
                self.assertEqual(current.count(), 1)
                self.assertEqual(current.get_attribute("data-route"), "me" if width < 640 else "social")

    def test_active_tab_returns_to_the_top_without_losing_filters_or_marking_read(self):
        reads, lists = [], []

        def handle(r, u):
            if u.path == "/api/im/read":
                reads.append(u.path)
            if u.path != "/api/im/conversations":
                return
            lists.append(u.path)
            r.fulfill(json={"ok": True, "items": [
                {"peer_id": str(88002 + i), "nickname": f"小溪 {i}", "last_message": "明天见",
                 "timestamp": int(time.time()) - 10 * i, "unread_count": 1, "unread_authoritative": True}
                for i in range(25)]})
            return True

        p = self.open_page(360, 650, intercept=handle)
        tab = p.locator("#bottom-nav [data-route=msg]")
        p.locator(".conversation-card").first.wait_for()
        p.evaluate("stopMessageSyncTimer()")
        desc = tab.get_attribute("aria-describedby")
        self.assertTrue(desc)
        self.assertIn("25 条未读", p.locator("#" + desc).text_content())
        p.locator(".unread-filter").click()
        p.locator(".unread-filter[aria-pressed=true]").wait_for()
        el = p.locator("#conversation-list")
        el.evaluate("e => e.scrollTop=700")
        self.assertGreater(el.evaluate("e => e.scrollTop"), 420)
        before = len(lists)
        tab.tap()
        p.wait_for_function("document.getElementById('conversation-list').scrollTop === 0")
        self.assertTrue(p.evaluate("S.unreadOnly && !S.activePeer"))
        self.assertEqual(len(lists), before)
        self.assertFalse(reads)

    def test_wallet_gift_retry_is_read_only_and_does_not_reset_a_withdrawal(self):
        calls = []

        def handle(r, u):
            if not u.path.startswith("/api/wallet"):
                return
            calls.append((r.request.method, u.path))
            r.fulfill(json={"ok": True, "my_gifts": {"ok": len(calls) > 1, "items": []}})
            return True

        p = self.open_page(360, 740, route="wallet", intercept=handle)
        p.locator(".wallet-withdraw summary").tap()
        p.locator("#withdraw-amount").fill("12.3")
        p.get_by_role("button", name="重新加载礼物").click()
        p.get_by_text("还没有礼物").wait_for()
        self.assertTrue(p.locator(".wallet-withdraw").evaluate("e=>e.open"))
        self.assertEqual(p.locator("#withdraw-amount").input_value(), "12.3")
        self.assertEqual(calls, [("GET", "/api/wallet")] * 2)

    def test_large_draft_keeps_whole_lines_and_the_last_line_in_view(self):
        p, field = self.open_mobile_chat(320, 568)
        for percent in (100, 125, 150, 200):
            with self.subTest(scale=percent):
                p.evaluate("n => document.documentElement.style.fontSize = n + '%'", percent)
                text = "路上看见了好多新开的花。\n" * 8 + "明天见。"
                field.fill(text)
                p.wait_for_function("document.querySelector('#im-text').scrollHeight > 120")
                dims = field.evaluate("""e => {
                  const s = getComputedStyle(e);
                  const line = parseFloat(s.lineHeight);
                  const h = e.clientHeight - parseFloat(s.paddingTop) - parseFloat(s.paddingBottom);
                  return [Math.abs(h - Math.round(h / line) * line),
                    e.scrollHeight - e.clientHeight - e.scrollTop, e.clientHeight];
                }""")
                self.assertLessEqual(dims[0], 1, dims)
                self.assertLessEqual(dims[1], 2, dims)
                self.assertGreaterEqual(dims[2], 44)
                self.assertEqual(field.input_value(), text)

    def test_unread_toggle_stays_in_place_and_exposes_selection(self):
        p = self.open_page(390, 700)
        p.locator(".conversation-card").first.wait_for()
        p.evaluate("stopMessageSyncTimer()")
        button = p.locator(".unread-filter")
        box = button.bounding_box()
        button.click()
        current = p.get_by_role("button", name="取消未读筛选")
        self.assertEqual(current.get_attribute("aria-pressed"), "true")
        for key in ("x", "y", "width", "height"):
            self.assertAlmostEqual(current.bounding_box()[key], box[key], delta=1, msg=key)
        current.click()
        self.assertEqual(button.get_attribute("aria-pressed"), "false")

    def test_community_toolbar_fits_on_one_line_with_enlarged_text(self):
        p = self.open_page(320, 568, route="moments")
        tools = p.locator(".moments-toolbar")
        tools.wait_for()
        for font in (16, 20, 24, 32):
            with self.subTest(font=font):
                p.evaluate("n => document.documentElement.style.fontSize = n + 'px'", font)
                self.assertTrue(tools.evaluate("""t => {
                  const boxes = [...t.querySelectorAll("h2, .community-tools button, summary")]
                    .map(e => e.getBoundingClientRect());
                  return t.scrollWidth <= t.clientWidth + 1 && boxes.length === 4 &&
                    boxes.slice(1).every((b, i) => b.width >= 44 && b.height >= 44 &&
                      b.left >= boxes[i].right && b.y < boxes[i].bottom && b.bottom > boxes[i].y);
                }"""))
                self.assertTrue(p.get_by_role("button", name="我的动态").is_visible())
                self.assertTrue(tools.locator("summary").get_by_text("发布动态", exact=True).is_visible())

    def test_single_landscape_photo_and_reply_author_follow_the_reading_column(self):
        def handle(r, u):
            if u.path == "/api/moments/posts":
                r.fulfill(json={"ok": True, "items": [
                    {"id": "71", "author_id": "88002", "nickname": "小舟", "content": "沿河",
                     "pictures": ["https://xbly.test/static/riverside.svg"], "comment_count": 2}]})
            elif u.path == "/api/moments/comments":
                r.fulfill(json={"ok": True, "items": [
                    {"id": "51", "author_id": "88003", "nickname": "好友", "content": "新桥？"},
                    {"id": "52", "author_id": "88002", "nickname": "小舟", "main_id": "51", "content": "是的"}]})
            else:
                return
            return True

        p = self.open_page(390, 780, route="moments", intercept=handle)
        image = p.locator(".moment-image-open:enabled img")
        image.wait_for()
        self.assertTrue(image.evaluate("""img => {
          const box = img.getBoundingClientRect();
          return box.width >= 0.85 * img.closest(".moment-media-grid").clientWidth &&
            Math.abs(box.width / box.height - img.naturalWidth / img.naturalHeight) < 0.04;
        }"""))
        p.locator("[data-action=moment-toggle-comments]").tap()
        title = p.locator(".moment-comment--reply .moment-comment-title")
        title.wait_for()
        self.assertTrue(title.evaluate("""t => {
          const name = t.querySelector("button").getBoundingClientRect();
          const tag = t.querySelector(".comment-author-tag").getBoundingClientRect();
          return tag.left >= name.right && tag.y < name.bottom && tag.bottom > name.y;
        }"""))

    def test_discovery_filter_anchor_and_one_step_reset_preserve_the_current_list(self):
        writes = []

        def handle(r, u):
            if u.path in ("/api/match/online", "/api/match/local", "/api/social/visit") and r.request.method == "POST":
                writes.append(u.path)
            if u.path != "/api/match/online-users":
                return
            r.fulfill(json={"ok": True, "items": [{"uid": "88002", "nickname": "小溪"}]})
            return True

        for w, font in ((320, 20), (390, 16), (1280, 16)):
            with self.subTest(width=w):
                p = self.open_page(w, 740, route="nearby", intercept=handle, mobile=w < 640)
                p.evaluate("n=>document.documentElement.style.fontSize=n+'px'", font)
                p.locator(".discovery-person").wait_for()
                tool = p.locator(".discovery-filters summary")
                start = tool.bounding_box()
                tool.click()
                self.assertTrue(p.locator(".discovery-result-head .visit-hint").is_visible())
                for key in ("x", "y", "width", "height"):
                    self.assertAlmostEqual(tool.bounding_box()[key], start[key], delta=1)
                p.locator(".discovery-filter-field select[name=age]").select_option("18-24")
                p.get_by_role("button", name="应用筛选").click()
                clear = p.get_by_role("button", name="清除已应用的筛选")
                clear.wait_for()
                self.assertIn("18-24", p.locator(".filter-summary").inner_text())
                clear.click()
                p.locator(".filter-summary").wait_for(state="detached")
                self.assertEqual(p.evaluate("S.nearbyFilters.online.age"), "不限")
                self.assertEqual(p.locator(".discovery-loading-wrap").count(), 0)
                self.assertTrue(p.locator(".discovery-person").is_visible())
                self.assertTrue(tool.evaluate("e=>document.activeElement===e"))
                p.close()
        self.assertFalse(writes)

    def test_profile_moments_mismatch_offers_one_local_retry_without_another_visit(self):
        reads, visits = [], []

        def handle(r, u):
            if u.path == "/api/social/visit":
                visits.append(u.path)
            if u.path != "/api/moments/posts":
                return
            reads.append(u.query)
            first = len(reads) == 1
            r.fulfill(json={"ok": True, "feed_type": "user", "target_uid": "88003" if first else "88002",
                            "has_more": False, "items": [{"id": "10", "content": "不应显示" if first else "沿河散步"}]})
            return True

        p = self.open_page(360, 690, intercept=handle)
        p.locator(".conversation-card").first.click()
        p.locator(".chat-details summary").click()
        p.locator(".chat-profile").click()
        p.get_by_role("button", name="查看个人动态").click()
        retry = p.get_by_role("button", name="重试个人动态")
        retry.wait_for()
        self.assertEqual(p.locator("#profile-moments .error-state[role=status]").count(), 1)
        self.assertFalse(p.locator("#profile-dialog .dialog-toast:visible").count())
        self.assertNotIn("不应显示", p.locator("#profile-dialog").inner_text())
        retry.click()
        p.locator("#profile-moment-feed").get_by_text("沿河散步").wait_for()
        self.assertEqual(len(reads), 2)
        self.assertEqual(len(visits), 1)

    def test_unverified_decision_has_read_only_recovery_and_no_duplicate_submit(self):
        reads, writes = [], []

        def serve(r, u):
            if u.path == "/api/social/friend-apply":
                reads.append(r.request.method)
                pending = not writes
                r.fulfill(json={"ok": True, "pending_incoming_count": int(pending), "items": [
                    {"id": "805", "apply_id": "18", "nickname": "小林", "direction": "incoming",
                     "status": "pending" if pending else "accepted"}]})
            elif u.path == "/api/social/agree-friend":
                writes.append(r.request.post_data_json)
                r.fulfill(json={"ok": True, "verified": False})
            else:
                return False
            return True

        p = self.open_page(320, 640, route="social?tab=apply", intercept=serve)
        p.evaluate("document.documentElement.style.fontSize='125%'")
        card = p.locator(".friend-application-card")
        accept = card.get_by_role("button", name="同意小林的好友申请")
        reject = card.get_by_role("button", name="拒绝小林的好友申请")
        self.assertGreaterEqual(accept.bounding_box()["height"], 44)
        self.assertGreaterEqual(accept.bounding_box()["x"] - reject.bounding_box()["x"]
                                - reject.bounding_box()["width"], 6)
        accept.tap()
        check = card.get_by_role("button", name="核对申请状态")
        check.wait_for()
        box = check.bounding_box()
        self.assertLessEqual(box["y"] + box["height"], p.locator("#bottom-nav").bounding_box()["y"])
        self.assertIn("待确认", card.get_by_role("alert").inner_text())
        self.assertEqual(card.get_attribute("data-application-status"), "pending")
        self.assertTrue(card.evaluate("e=>e.scrollWidth<=e.clientWidth+1"))
        self.assertFalse(p.evaluate("S.privateMessagePeers.has('805')"))
        self.assertEqual(len(writes), 1)
        latest = len(reads)
        check.tap()
        p.locator(".friend-application-status--accepted").wait_for()
        self.assertEqual(reads[latest:], ["GET"])
        self.assertEqual(len(writes), 1)
        self.assertFalse(check.count())

    def test_uncertain_application_check_stays_on_its_page_and_checks_both_ids(self):
        first = {"id": "39", "nickname": "第一位", "apply_id": "9", "direction": "incoming", "status": "pending"}
        more = {**first, "id": "93", "nickname": "另一位", "apply_id": "10", "source_page": "3"}
        requests = []

        def serve(r, u):
            if u.path == "/api/social/friend-apply":
                if "page=3" not in u.query:
                    r.fulfill(json={"ok": True, "items": [first], "has_more": True, "next_page": "3"})
                    return True
                requests.append(r.request.method)
                if len(requests) == 3:
                    r.fulfill(json={"ok": False, "error": "暂时不可用"})
                elif len(requests) == 4:
                    r.fulfill(json={"ok": True, "items": [{**more, "status": "accepted", "id": "395"}]})
                else:
                    r.fulfill(json={"ok": True, "items": [more]})
            elif u.path == "/api/social/agree-friend":
                requests.append(r.request.method)
                r.fulfill(json={"ok": True, "verified": False})
            else:
                return False
            return True

        p = self.open_page(390, 796, route="social?tab=apply", intercept=serve)
        p.get_by_role("button", name="加载更多申请").tap()
        row = p.locator('[data-friend-application-key="10"]')
        row.locator('[data-action="agree-friend"]').tap()
        verify = row.get_by_role("button", name="核对申请状态")
        verify.tap()
        row.get_by_text("暂时无法核对，请稍后重试。").wait_for()
        verify.tap()
        row.get_by_role("button", name="刷新申请列表").wait_for()
        self.assertEqual(requests, ["GET", "POST", "GET", "GET"])
        self.assertEqual(p.locator('[data-application-status="pending"]').count(), 2)
        self.assertFalse(p.locator(".friend-application-status--accepted").count())
        self.assertFalse(p.evaluate("S.privateMessagePeers.has('93')"))

    def test_mine_keeps_identity_legible_and_separates_long_counts_at_large_type(self):
        def serve(r, u):
            if u.path != "/api/profile/me":
                return False
            r.fulfill(json={"ok": True, "user": {"nickname": "山间晴时", "city": "杭州", "uid": "88001"}})
            return True

        p = self.open_page(320, 640, route="me", intercept=serve)
        p.locator(".profile-head h2").wait_for()
        p.evaluate("document.documentElement.style.fontSize='125%'")
        name = p.locator(".profile-head h2")
        self.assertTrue(name.evaluate("e => e.clientHeight <= parseFloat(getComputedStyle(e).lineHeight)+1"))
        self.assertGreaterEqual(p.get_by_role("button", name="更换头像").bounding_box()["width"], 44)
        stats = p.evaluate("""() => {
            S.meStats = {friends: 14, fans: 58336, visitors: 927510, follows: 530, followsExact: false};
            updateMeStatsDom();
            return [...document.querySelectorAll(".profile-stats button")].map(button => {
                const number = button.querySelector("strong");
                return [button.getAttribute("aria-label"), number.scrollWidth <= number.clientWidth + 1,
                        number.clientHeight <= parseFloat(getComputedStyle(number).lineHeight) + 1];
            });
        }""")
        self.assertEqual(stats[1][0], "关注，至少 530 人")
        self.assertEqual(stats[-1][0], "谁看过我，927510 人")
        self.assertTrue(all(fits and single for _, fits, single in stats))
        p.locator(".profile-edit-button").tap()
        select = p.get_by_role("button", name="选择地区")
        self.assertGreaterEqual(select.bounding_box()["height"], 44)
        self.assertTrue(p.locator("#profile-editor").evaluate("e => e.scrollWidth <= e.clientWidth+1"))

    def test_mobile_feedback_keeps_its_privacy_notice_and_restores_focus(self):
        p = self.open_page(320, 568, route="settings")
        p.evaluate("document.documentElement.style.fontSize='125%'")
        trigger = p.locator('[data-action="account-showcase"][data-tool="feedback"]')
        trigger.tap()
        dialog = p.get_by_role("dialog", name="意见反馈")
        text = dialog.get_by_role("textbox", name="反馈内容")
        text.fill("想调整字号")
        dialog.get_by_text("5 / 500", exact=True).wait_for()
        self.assertIn("验证码", dialog.inner_text())
        self.assertTrue(dialog.evaluate("e => e.scrollWidth <= e.clientWidth+1"))
        self.assertLessEqual(dialog.bounding_box()["y"] + dialog.bounding_box()["height"], 569)
        p.evaluate("document.documentElement.style.fontSize='200%'")
        text.focus()
        self.visual_viewport(p, 252, 18)
        self.assertTrue(text.evaluate("""e => {
          const d=e.closest('dialog'), head=d.querySelector('.account-dialog-head').getBoundingClientRect();
          const r=e.getBoundingClientRect(), b=d.getBoundingClientRect();
          return r.top>=head.bottom-1 && r.bottom<=b.bottom+1 && b.top>=17 && b.bottom<=271 &&
            document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)===e;
        }"""))
        self.assertEqual(text.input_value(), "想调整字号")
        self.visual_viewport(p, 568, 0)
        text.fill(" ")
        self.assertTrue(dialog.get_by_role("button", name="提交反馈").is_disabled())
        dialog.get_by_role("button", name="关闭").tap()
        # A closed dialog leaves the accessibility tree before its close handler
        # restores focus and removes the actual element on the next frame.
        p.locator("#showcase-dialog").wait_for(state="detached")
        self.assertTrue(trigger.evaluate("e => e === document.activeElement"))

    def test_login_methods_stay_in_place_and_consent_is_a_separate_target(self):
        def serve(r, u):
            if u.path in ("/api/features", "/api/auth/security"):
                r.fulfill(json={"ok": True, "enabled": False, "capabilities": {"invite_login": True}})
                return True
            return False

        p = self.open_page(390, 844, login=True, intercept=serve)
        switch = p.get_by_role("tab", name="短信登录 / 注册")
        start = switch.bounding_box()["y"]
        switch.tap()
        p.get_by_role("tabpanel", name="短信登录 / 注册").wait_for()
        self.assertAlmostEqual(start, switch.bounding_box()["y"], delta=1)
        for element in p.locator(".sms-consent label, .sms-consent a").all():
            self.assertGreaterEqual(element.bounding_box()["height"], 44)
        agreement = p.locator("#sms-accept")
        self.assertFalse(agreement.is_checked())
        p.locator(".sms-consent label").tap()
        self.assertTrue(agreement.is_checked())
        p.locator("#phone").fill("13800000000")
        p.locator("#login-submit").tap()
        code = p.locator("#sms-code")
        p.locator("#login-field-error").wait_for()
        self.assertIn("login-field-error", code.get_attribute("aria-describedby").split())
        code.fill("1234")
        self.assertEqual(code.get_attribute("aria-describedby"), "sms-delivery")
        p.get_by_role("tab", name="密码登录").tap()
        self.assertFalse(agreement.is_checked())

    def test_login_challenge_fits_a_small_phone_before_any_login_submission(self):
        attempts = []

        def serve(r, u):
            if u.path == "/api/features":
                r.fulfill(json={"ok": True, "capabilities": {"invite_login": True}})
            elif u.path == "/api/auth/security":
                r.fulfill(json={"ok": True, "required": True, "enabled": True, "site_key": "offline-only"})
            elif u.path.startswith("/api/auth/") and r.request.method == "POST":
                attempts.append(u.path)
                r.fulfill(status=409, json={"ok": False})
            else:
                return False
            return True

        # Geometry only: no external scripts, tokens or successful authentication.
        p = self.open_page(320, 520, login=True, intercept=serve, init_script="""window.turnstile = {
            render(box, options) {
                const shape = document.createElement("div");
                shape.style.width = options.size === "compact" ? "150px" : "300px";
                shape.style.height = options.size === "compact" ? "140px" : "65px";
                shape.id = "offline-challenge-shape";
                box.append(shape);
                return 1;
            }
        }""")
        p.locator("#password").fill("local-only")
        p.locator("#phone").fill("13800000000")
        p.locator("#login-submit").tap()
        p.locator("#login-message").filter(has_text="请先完成人机验证").wait_for()
        self.assertEqual(attempts, [])
        self.assertTrue(p.locator("#turnstile-widget").evaluate("e => e.scrollWidth <= e.clientWidth"))
        box = p.locator("#offline-challenge-shape").bounding_box()
        self.assertGreaterEqual(box["y"], 0)
        self.assertLessEqual(box["y"] + box["height"], 521)

    def test_one_unseen_row_is_not_bottom_after_scrolling_back_towards_latest(self):
        page, event, _ = self.open_sync_fixture()
        log = page.locator("#im-log")
        top = log.evaluate("""log => {
          cancelChatLogAutoScroll(log);
          const end = log.scrollHeight - log.clientHeight;
          for (const gap of [180, 72]) {
            log.scrollTop = end - gap;
            log.dispatchEvent(new Event("scroll"));
          }
          return log.scrollTop;
        }""")
        jump = page.locator("[data-chat-jump-latest]")
        self.assertTrue(jump.is_visible())
        self.assertEqual(jump.inner_text(), "回到底部")
        page.evaluate("row => applyJdLiveMessages([row])", event(101))
        self.assertIn("1 条新消息", jump.inner_text())
        self.assertAlmostEqual(log.evaluate("log => log.scrollTop"), top, delta=1)
        jump.tap()
        jump.wait_for(state="hidden")
        self.assertLessEqual(log.evaluate("log => log.scrollHeight - log.clientHeight - log.scrollTop"), 1)

    def test_chat_attachment_preview_is_local_reorders_and_only_sends_the_confirmed_files(self):
        sent = []

        def handle(r, url, event, summary):
            if url.path == "/api/im/image/send":
                sent.append(r.request.post_data_buffer)
                r.fulfill(status=413, json={"ok": False, "error": "图片过大"})
                return True

        p, _, _ = self.open_sync_fixture(handle)
        field = p.locator("#im-text")
        field.fill("这份草稿不能被附件带走")
        p.locator(".chat-more-toggle").click()
        with p.expect_file_chooser() as chooser:
            p.get_by_role("button", name="图片与动图").click()
        chooser.value.set_files([{"name": name, "mimeType": "image/png", "buffer": PIXEL_PNG}
                                for name in ["first.png", "second.png", "third.png"]])
        review = p.locator("#chat-upload-review")
        review.wait_for()
        self.assertEqual(sent, [])
        self.assertIn(p.evaluate("S.activePeerName || S.activePeer"), review.inner_text())
        self.assertNotIn("first.png", p.url)
        self.assertNotIn("first.png", p.evaluate("JSON.stringify(history.state)"))
        review.locator(".chat-review-rail button").nth(1).click()
        review.get_by_role("button", name="移除").click()
        review.get_by_role("button", name="前移").click()
        self.assertIn("third.png", review.locator(".chat-review-caption").inner_text())
        self.assertEqual(sent, [])
        review.get_by_role("button", name="发送 2 张图片").click()
        p.wait_for_function("!document.querySelector('#im-file-image').disabled")
        self.assertEqual(len(sent), 2)
        self.assertIn(b"third.png", sent[0])
        self.assertIn(b"first.png", sent[1])
        self.assertNotIn(b"second.png", b"".join(sent))
        self.assertEqual(field.input_value(), "这份草稿不能被附件带走")

    def test_chat_attachment_cancel_back_and_session_reset_release_the_file(self):
        page, field = self.open_mobile_chat(320, 568)
        field.fill("保留草稿")
        page.evaluate("""() => {
          window.previewReleases = [];
          const revoke = URL.revokeObjectURL.bind(URL);
          URL.revokeObjectURL = url => { previewReleases.push(url); revoke(url); };
          window.sends = [];
          window.sendChatUploadBatch = (kind, items) => sends.push([kind, items.length]);
        }""")
        review = page.locator("#chat-upload-review")
        for method in ("escape", "back", "reset"):
            page.locator("#im-file-image").set_input_files(self.portrait_fixture())
            preview = review.locator(".chat-review-stage img")
            preview.wait_for()
            src = preview.get_attribute("src")
            self.assertTrue(src.startswith("blob:"))
            if method == "escape":
                page.keyboard.press("Escape")
            elif method == "back":
                page.evaluate("history.back()")
            else:
                page.evaluate("resetMessageSession()")
            review.wait_for(state="detached")
            self.assertEqual(page.evaluate("s => previewReleases.filter(x => x === s).length", src), 1)
            self.assertEqual(page.evaluate("sends"), [])
            if method != "reset":
                self.assertEqual(field.input_value(), "保留草稿")
                self.assertEqual(page.evaluate("S.activePeer"), "88002")
                page.wait_for_function("!pendingLayerReturns.length && !$('im-file-image').disabled")

    def test_unusable_image_must_be_removed_and_preview_never_crops_the_file(self):
        page, _ = self.open_mobile_chat(320, 568)
        page.evaluate("document.documentElement.style.fontSize='125%'")
        photo = self.portrait_fixture()
        page.locator("#im-file-image").set_input_files([
            photo, {"name": "bad.png", "mimeType": "image/png", "buffer": b""}, photo,
        ])
        dialog = page.locator("#chat-upload-review")
        error = dialog.get_by_role("alert")
        error.wait_for()
        self.assertIn("不可读取", error.inner_text())
        self.assertTrue(dialog.locator("[data-send]").is_disabled())
        dialog.get_by_role("button", name="移除").click()
        self.assertTrue(dialog.locator("[data-send]").is_enabled())
        image = dialog.locator(".chat-review-stage img")
        image.evaluate("i => i.decode()")
        self.assertTrue(image.evaluate("""img => {
          const image = img.getBoundingClientRect();
          const stage = img.parentElement.getBoundingClientRect();
          return image.top >= stage.top - 1 && image.bottom <= stage.bottom + 1 &&
            image.left >= stage.left - 1 && image.right <= stage.right + 1 &&
            getComputedStyle(img).objectFit === 'contain';
        }"""))
        for percent in (125, 200):
            page.evaluate("z => document.documentElement.style.fontSize=z+'%'", percent)
            self.assertTrue(dialog.evaluate("""d => d.scrollWidth <= d.clientWidth + 1 &&
              d.querySelector('footer').getBoundingClientRect().bottom <= innerHeight"""))
        dialog.get_by_role("button", name="取消").click()
        dialog.wait_for(state="detached")

    def open_policy_chat(self, width=390, height=844, *, intercept=None):
        page = self.open_page(
            width, height, enforce_csp=True, intercept=intercept,
            init_script="""window.blockedStyles = [];
                addEventListener("securitypolicyviolation", e => {
                  if (e.effectiveDirective.startsWith("style-src")) blockedStyles.push(e.effectiveDirective);
                })""",
        )
        page.locator(".conversation-card").first.tap()
        page.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        page.evaluate("stopMessageSyncTimer()")
        return page

    def test_served_policy_preserves_the_weekday_for_every_history_date(self):
        from datetime import date, timedelta

        page = self.open_policy_chat()
        page.locator(".chat-head [data-action=open-conversation-message-search]").tap()
        page.locator(".message-search-date").tap()
        # A discarded offset makes every month start on Monday. Check the
        # actual columns rather than the date stored on each button.
        columns = page.evaluate("""() => {
          const result = {};
          const center = e => { const r=e.getBoundingClientRect(); return r.left+r.width/2; };
          for (const year of [2024, 2025]) for (let month=1; month<=12; month++) {
            showMessageCalendar(year + '-' + String(month).padStart(2, '0') + '-01');
            const grid = document.querySelector('.search-month-days');
            const headers = [...grid.querySelectorAll('span')].map(center);
            for (const day of grid.querySelectorAll('button')) {
              const x = center(day);
              result[day.dataset.date] = headers.findIndex(h => Math.abs(h-x)<1);
            }
          }
          return result;
        }""")
        start = date(2024, 1, 1)
        days = (start + timedelta(days=i) for i in range((date(2026, 1, 1) - start).days))
        self.assertEqual(columns, {d.isoformat(): d.weekday() for d in days})
        self.assertEqual(page.evaluate("blockedStyles"), [])

    def test_served_policy_preserves_media_geometry_and_the_current_voice_position(self):
        page = self.open_policy_chat()
        samples = page.evaluate("""() => {
          const now=Date.now(), peer='88002', frames=[];
          const original=voicePlayer;
          voicePlayer = { current:null, state:()=>({phase:'paused', time:5, duration:20}) };
          const media = [
            {peer,id:'photo',kind:'image',timestamp:now-3,media:{url:'/static/profile-bay.svg',width:1200,height:570}},
            {peer,id:'clip',kind:'video',timestamp:now-2,media:{url:'/api/test/clip.mp4',width:230,height:96}},
            {peer,id:'voice',kind:'audio',timestamp:now-1,media:{url:'/api/test/sample.wav',duration:20}},
          ];
          const take = () => {
            const el = selector => document.querySelector('#im-log '+selector);
            frames.push([el('.chat-image-button img').getBoundingClientRect().width,
              el('.chat-video').getBoundingClientRect().height,
              getComputedStyle(el('.chat-audio-progress')).getPropertyValue('--voice-progress').trim()]);
          };
          try {
            S.imMessages = media;
            refreshChatLog({forceBottom:true}); take();
            for (const item of media) refreshChatMessageEntry(item);
            take();
            refreshMessageConversationRegion({refreshList:false, refreshPane:true}); take();
            S.imMessages = []; refreshChatLog();
            for (const item of media) { S.imMessages.push(item); refreshChatMessageEntry(item); }
            take();
            return frames;
          } finally { voicePlayer=original; }
        }""")
        for width, height, progress in samples:
            self.assertAlmostEqual(width, 390 * 0.72, delta=1)
            self.assertAlmostEqual(height, 128, delta=1)
            self.assertEqual(progress, "25%")
        self.assertEqual(page.evaluate("blockedStyles"), [])

    def test_photo_retry_holds_its_frame_and_does_not_fetch_again_after_recovery(self):
        requests = []

        def intercept(route, url):
            if url.path == "/api/test/slow-photo.svg":
                requests.append(route)
                page.evaluate("n => window.imageRequests = n", len(requests))
                return True

        page = self.open_policy_chat(320, 568, intercept=intercept)
        page.clock.install()
        page.evaluate("""() => {
          document.documentElement.style.fontSize='200%';
          CHAT_MEDIA_RETRY_DELAYS_MS[0]=30000;
          S.imMessages.push({peer:'88002', id:'photo', kind:'image', timestamp:Date.now(),
            media:{url:'/api/test/slow-photo.svg', width:640, height:304}});
          refreshChatLog({forceBottom:true});
        }""")
        button = page.locator("#im-log .chat-image-button")
        button.wait_for()
        initial = button.bounding_box()
        self.assertGreater(initial["height"], 100)
        page.wait_for_function("() => window.imageRequests === 1")
        requests[0].fulfill(status=503, body="")
        button.get_by_text("立即重试").wait_for()
        self.assertAlmostEqual(button.bounding_box()["height"], initial["height"], delta=1)
        with page.expect_request("**/api/test/slow-photo.svg"):
            button.focus()
            page.keyboard.press("Enter")
        button.get_by_text("加载中…").wait_for()
        self.assertAlmostEqual(button.bounding_box()["height"], initial["height"], delta=1)
        page.wait_for_function("() => window.imageRequests === 2")
        requests[1].fulfill(content_type="image/svg+xml", headers={"Cache-Control":"no-store"},
            body='<svg xmlns="http://www.w3.org/2000/svg" width="640" height="304"/>')
        page.wait_for_function("() => document.querySelector('#im-log .chat-image-button img').naturalWidth===640")
        page.clock.fast_forward(31000)
        page.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
        self.assertEqual(len(requests), 2)
        self.assertEqual(button.get_attribute("aria-label"), "查看原图")
        self.assertAlmostEqual(button.bounding_box()["height"], initial["height"], delta=1)
        self.assertTrue(button.evaluate("el=>document.activeElement===el"))
        page.keyboard.press("Enter")
        viewer = page.locator("#chat-media-viewer")
        viewer.wait_for()
        page.keyboard.press("Escape")
        viewer.wait_for(state="hidden")
        self.assertTrue(button.evaluate("el=>document.activeElement===el"))
        self.assertEqual(page.evaluate("blockedStyles"), [])

    def open_retry_video(self):
        page = self.open_policy_chat(320, 568)
        page.clock.install()
        page.evaluate("""() => {
          document.documentElement.style.fontSize='200%';
          S.imMessages.push({peer:'88002', id:'clip', kind:'video', timestamp:Date.now(),
            media:{url:'/api/test/clip.mp4', width:230, height:96, duration:5}});
          refreshChatLog({forceBottom:true});
          const video=window.clip=document.querySelector('#im-log video');
          // Drive browser events without requiring a codec or a media server.
          window.reloads=0;
          video.load=()=>{};
          Object.defineProperties(video, {
            preload:{value:'none', writable:true},
            src:{set(){ reloads++; }},
          });
          video.focus({preventScroll:true});
        }""")
        return page, page.locator("#im-log .chat-video")

    def test_early_video_retry_returns_focus_and_does_not_restart_a_recovered_player(self):
        page, frame = self.open_retry_video()
        height = frame.bounding_box()["height"]
        page.evaluate("""() => {
          CHAT_MEDIA_RETRY_DELAYS_MS[0]=30000;
          clip.dispatchEvent(new Event('error'));
          refreshChatLog();
        }""")
        retry = frame.get_by_role("button", name="立即重试加载视频")
        self.assertTrue(retry.evaluate("el=>document.activeElement===el"))
        self.assertAlmostEqual(frame.bounding_box()["height"], height, delta=1)
        page.keyboard.press("Enter")
        page.wait_for_function("() => reloads===1")
        self.assertTrue(retry.is_hidden())
        self.assertAlmostEqual(frame.bounding_box()["height"], height, delta=1)
        self.assertTrue(page.evaluate("document.activeElement===clip"))
        page.evaluate("clip.dispatchEvent(new Event('loadedmetadata'))")
        page.clock.fast_forward(31000)
        page.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
        self.assertEqual(page.evaluate("reloads"), 1)
        self.assertTrue(frame.locator("video").evaluate("el=>el===clip && !el.hidden"))
        self.assertEqual(page.evaluate("blockedStyles"), [])

    def test_slow_video_hint_is_nonblocking_and_does_not_steal_focus_or_retry_by_itself(self):
        page, frame = self.open_retry_video()
        height = frame.bounding_box()["height"]
        page.evaluate("""() => {
          Object.defineProperty(clip,'paused',{value:false,writable:true});
          clip.dispatchEvent(new Event('play'));
        }""")
        hint = frame.get_by_text("加载较慢")
        page.clock.fast_forward(11000)
        self.assertTrue(hint.is_hidden())
        page.clock.fast_forward(1500)
        self.assertTrue(hint.is_visible())
        page.evaluate("refreshChatLog()")
        self.assertTrue(hint.is_visible())
        self.assertAlmostEqual(frame.bounding_box()["height"], height, delta=1)
        self.assertTrue(frame.evaluate("""el=>{
          const control=el.querySelector('button').getBoundingClientRect();
          return !clip.paused && !clip.hidden && control.height>=44 &&
            el.getBoundingClientRect().bottom-control.bottom>=44;
        }"""))
        page.locator("#im-text").focus()
        page.evaluate("clip.dispatchEvent(new Event('loadedmetadata'))")
        self.assertTrue(hint.is_hidden())
        self.assertEqual(page.evaluate("document.activeElement.id"), "im-text")
        self.assertEqual(page.evaluate("reloads"), 0)
        self.assertEqual(page.evaluate("blockedStyles"), [])

    def test_video_poster_leaves_space_for_controls_and_its_duration_yields_to_the_player(self):
        page, _ = self.open_mobile_chat(390, 844)
        page.evaluate("""() => {
          S.imMessages = [{peer:'88002', id:'test-clip', kind:'video', timestamp:Date.now(),
            media:{url:'/api/test/clip.mp4', poster:'/static/profile-bay.svg',
              width:1080, height:360, duration:43}}];
          refreshChatLog({forceBottom:true});
        }""")
        clip = page.locator("#im-log .chat-video")
        video = clip.locator("video")
        self.assertEqual(video.get_attribute("preload"), "none")
        self.assertIn("0:43", video.get_attribute("aria-label"))
        label = clip.get_by_text("0:43", exact=True)
        for percent in (100, 200):
            page.evaluate("size => document.documentElement.style.fontSize = size + '%'", percent)
            bounds = video.bounding_box()
            tag = label.bounding_box()
            self.assertGreaterEqual(bounds["height"], 128)
            self.assertGreaterEqual(bounds["y"] + bounds["height"] - tag["y"] - tag["height"], 64)
            self.assertLessEqual(bounds["x"] + bounds["width"], 390)
        video.evaluate("el => el.dispatchEvent(new Event('loadedmetadata'))")
        self.assertTrue(label.is_hidden())
        self.assertEqual(video.bounding_box()["height"], bounds["height"])
        # A normal log/row/pane refresh must not reset a playing or manually
        # paused video. Sharing a URL does not make two players interchangeable.
        video.evaluate("""el => {
          window.originalClip = el;
          el.muted = true;
          const clip = S.imMessages.find(entry => entry.id === 'test-clip');
          S.imMessages = [clip, {...clip, id: 'other-clip', timestamp: clip.timestamp + 1000}];
          refreshChatLog();
          refreshChatMessageEntry(clip);
          refreshMessageConversationRegion({refreshList:false, refreshPane:true});
        }""")
        videos = page.locator("#im-log video")
        self.assertEqual(videos.count(), 2)
        self.assertTrue(videos.first.evaluate("e => e === originalClip && e.muted && e.paused"))
        self.assertFalse(videos.last.evaluate("e => e === originalClip || e.muted"))
        page.evaluate("""() => {
          const clip = S.imMessages.find(entry => entry.id === 'test-clip');
          clip.media = {...clip.media, url:'/api/test/replaced.mp4'};
          refreshChatLog();
        }""")
        self.assertFalse(videos.first.evaluate("e => e === originalClip || e.muted"))

    def test_expired_chat_preview_keeps_the_draft_and_never_starts_an_upload(self):
        page, editor = self.open_mobile_chat(320, 568)
        requests = []
        page.route("**/static/chat-attachment-review.js?*", lambda route: route.fulfill(
            status=410, headers={"Cache-Control": "no-store"}, body="asset version expired"))
        page.on("request", lambda r: requests.append(r.url) if r.method == "POST" else None)
        editor.fill("我还在写这条消息")
        page.locator("#im-file-image").set_input_files(self.portrait_fixture())
        page.get_by_text("预览加载失败，附件未发送。请先复制草稿，再刷新页面。", exact=True).wait_for()
        self.assertEqual(editor.input_value(), "我还在写这条消息")
        self.assertFalse(page.locator("#chat-upload-review").count())
        self.assertFalse(page.evaluate("Boolean(activeChatUploadReview)"))
        self.assertFalse([url for url in requests if "upload" in url or "send" in url])

    def test_flash_review_is_scrollable_by_keyboard_without_focusing_send_on_entry(self):
        p, _ = self.open_mobile_chat(320, 568)
        p.evaluate("document.documentElement.style.fontSize = '200%'")
        p.locator("#im-file-flash").set_input_files(self.portrait_fixture())
        dialog = p.locator("#chat-flash-confirm")
        panel = dialog.get_by_role("region", name="附件预览")
        panel.wait_for()
        self.assertTrue(panel.evaluate("el => document.activeElement === el && el.scrollTop === 0"))
        self.assertTrue(panel.evaluate("el => el.scrollHeight > el.clientHeight"))
        self.assertIn("截图", panel.inner_text())
        p.keyboard.press("End")
        p.wait_for_function("document.querySelector('.chat-review-scroll').scrollTop > 0")
        self.assertTrue(dialog.locator("[data-flash-cancel]").is_visible())
        p.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        self.assertEqual(p.locator("#im-log .chat-flash").count(), 0)

    def test_loading_chat_image_reserves_the_same_space_as_the_decoded_photo(self):
        held = []

        def serve(r, url):
            if url.path == "/api/test/delayed-image.png":
                held.append(r)
                return True

        p = self.open_page(390, 844, intercept=serve)
        p.locator(".conversation-card").first.tap()
        p.wait_for_function("S.imMessageLoadedPeers.has('88002')")
        p.evaluate("""() => {
          S.imMessages = [{peer:'88002', id:'img-1', kind:'image', timestamp:Date.now(),
            media:{url:'/api/test/delayed-image.png', width:280, height:124}}];
          refreshChatLog({forceBottom:true});
        }""")
        self.wait_for_held(p, held)
        img = p.locator("#im-log .chat-image-button img")
        before = img.bounding_box()
        self.assertGreater(before["width"], 230)
        held[0].fulfill(content_type="image/png", body=self.portrait_fixture()["buffer"])
        img.evaluate("node => node.decode()")
        after = img.bounding_box()
        for axis in ("x", "y", "width", "height"):
            self.assertAlmostEqual(before[axis], after[axis], delta=1, msg=axis)

    def test_voice_preview_and_playback_actions_stay_reachable_at_double_text_size(self):
        page = self.open_voice_chat(width=320)
        self.install_voice_doubles(page)
        page.set_viewport_size({"width": 320, "height": 568})
        page.evaluate("document.documentElement.style.fontSize = '200%'")
        page.evaluate("refreshChatLog({forceBottom:true})")

        def check_tools(selector):
            self.assertTrue(page.locator(selector).evaluate("""box => {
              const buttons = [...box.querySelectorAll('button:not([hidden])')];
              return buttons.length >= 2 && box.scrollWidth <= box.clientWidth + 1 && buttons.every(b => {
                const r = b.getBoundingClientRect();
                return r.width >= 44 && r.height >= 44 && r.left >= 0 && r.right <= innerWidth &&
                  r.top >= 0 && r.bottom <= innerHeight && b.scrollWidth <= b.clientWidth + 1 &&
                  b.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2));
              });
            }"""))

        page.locator(".chat-audio").last.evaluate("a => toggleChatMessageActions(a.closest('.chat-message-row'))")
        check_tools(".is-actions-open .chat-message-actions")
        page.locator(".chat-more-toggle").click()
        page.locator("[data-action=begin-voice-note]").click()
        page.wait_for_function("S.imRecordingState?.recorder?.state === 'recording'")
        check_tools("#im-voice-tools")
        page.evaluate("S.imRecordingState.startedAt -= 12500")
        page.locator("[data-action=stop-voice-note]").click()
        page.locator(".voice-listen").wait_for()
        check_tools("#im-voice-tools")
        page.locator("[data-action=discard-voice-note]").click()
        page.locator("#im-text").wait_for()
        self.assertEqual(page.evaluate("testVoice.calls"), [])

    def test_review_recipient_and_choices_are_visible_on_entry_and_send_closes_the_tray(self):
        for width, height, size in ((320, 568, 200), (812, 375, 100)):
            with self.subTest(width=width):
                p, field = self.open_mobile_chat(width, height)
                p.evaluate("""size => {
                  document.documentElement.style.fontSize = size + '%';
                  window.calls = [];
                  window.sendChatUploadBatch = (k, files, peer) => calls.push([k, files.length, peer]);
                }""", size)
                field.fill("保留输入")
                p.locator(".chat-more-toggle").click()
                p.locator("#im-file-image").set_input_files([self.portrait_fixture()] * 3)
                dialog = p.locator("#chat-upload-review")
                dialog.wait_for()
                self.assertTrue(dialog.evaluate("""d => {
                  const to = d.querySelector('#chat-review-to').getBoundingClientRect();
                  const top = d.getBoundingClientRect().top;
                  return to.top >= top && to.bottom <= d.querySelector('footer').getBoundingClientRect().top &&
                    [...d.querySelectorAll('footer button')].every(button => {
                      const r = button.getBoundingClientRect();
                      return r.left >= 0 && r.right <= innerWidth && r.height >= 44 &&
                        r.bottom <= innerHeight && button.scrollWidth <= button.clientWidth + 1 &&
                        button.contains(document.elementFromPoint(r.left+r.width/2, r.top+r.height/2));
                    });
                }"""))
                p.keyboard.press("Enter")
                self.assertTrue(dialog.is_visible())
                self.assertEqual(p.evaluate("calls"), [])
                dialog.locator("[data-send]").evaluate("b => { b.click(); b.click(); }")
                p.wait_for_function("calls.length && !pendingLayerReturns.length")
                self.assertEqual(p.evaluate("calls"), [["image", 3, "88002"]])
                self.assertFalse(p.evaluate("S.imComposerPanel || topScreenLayer()?.name === 'chat-tools'"))
                self.assertEqual(field.input_value(), "保留输入")
                p.close()

    def test_paste_respects_text_and_switching_chat_discards_the_local_screenshot(self):
        p, field = self.open_mobile_chat()
        field.fill("文字草稿")
        p.evaluate("""() => {
          S.friendRemarks.set(S.activePeer, "我的同学");
          window.sent = [];
          window.sendChatUploadBatch = (...args) => sent.push(args[0]);
          window.pasteHere = text => {
            const event = new Event('paste', {bubbles:true, cancelable:true});
            const image = new File(['local only'], 'shot.png', {type:'image/png'});
            Object.defineProperty(event, 'clipboardData', {value:{getData: () => text, files:[image]}});
            return $('im-text').dispatchEvent(event);
          };
        }""")
        self.assertTrue(p.evaluate("pasteHere('文本和图片')"))
        self.assertFalse(p.locator("#chat-upload-review").count())
        self.assertFalse(p.evaluate("pasteHere('')"))
        p.locator("#chat-upload-review").wait_for()
        self.assertEqual(field.input_value(), "文字草稿")
        self.assertEqual(p.locator("#chat-review-to bdi").inner_text(), "我的同学")
        p.evaluate("openPrivateConversation('88099', {name:'另一位',chatOrigin:'conversation'})")
        p.wait_for_function("S.activePeer === '88099' && !pendingLayerReturns.length")
        self.assertFalse(p.locator("#chat-upload-review").count())
        self.assertEqual(p.evaluate("sent"), [])

    def test_back_while_review_loads_does_not_resurrect_a_dialog_or_send(self):
        p, _ = self.open_mobile_chat()
        held = []
        p.route("**/static/chat-attachment-review.js*", lambda route: held.append(route))
        p.evaluate("() => { window.sent = []; window.sendChatUploadBatch = k => sent.push(k); }")
        p.locator("#im-file-image").set_input_files(self.portrait_fixture())
        p.wait_for_function("topScreenLayer()?.name === 'chat-upload'")
        p.evaluate("history.back()")
        p.wait_for_function("!activeChatUploadReview")
        self.assertEqual(len(held), 1)
        held[0].fulfill(path=STATIC / "chat-attachment-review.js")
        p.wait_for_function("!$('im-file-image').disabled")
        self.assertEqual(p.evaluate("S.activePeer"), "88002")
        self.assertFalse(p.locator("#chat-upload-review").count())
        self.assertEqual(p.evaluate("sent"), [])

    def test_document_never_embeds_an_arbitrary_file_and_video_preview_is_released_on_exit(self):
        p, _ = self.open_mobile_chat()
        p.evaluate("""() => {
          window.sent = []; window.released = []; window.backCalls = 0;
          window.sendChatUploadBatch = k => sent.push(k);
          const revoke = URL.revokeObjectURL.bind(URL);
          URL.revokeObjectURL = url => { released.push(url); revoke(url); };
          const back = history.back.bind(history);
          history.back = () => { backCalls++; back(); };
        }""")
        review = p.locator("#chat-upload-review")
        p.locator("#im-file-file").set_input_files(
            {"name": "本地文件.html", "mimeType": "text/html", "buffer": b"<h1>not rendered</h1>"})
        review.wait_for()
        self.assertIn("本地文件.html", review.inner_text())
        self.assertFalse(review.locator("img,video,object,iframe,embed,h1").count())
        review.locator("[data-cancel]").click()
        p.wait_for_function("!pendingLayerReturns.length && !$('im-file-file').disabled")
        p.locator("#im-file-video").set_input_files(
            {"name": "本地视频.mp4", "mimeType": "video/mp4", "buffer": b"video-placeholder"})
        review.wait_for()
        p.wait_for_function("""() => document.querySelector('#chat-upload-review video')?.src.startsWith('blob:')
          || document.querySelector('.chat-review-stage')?.textContent.includes('无法预览')""")
        before = p.evaluate("backCalls")
        p.evaluate("dispatchEvent(new Event('pagehide'))")
        self.assertEqual(p.evaluate("backCalls"), before)
        self.assertFalse(review.count())
        self.assertEqual(p.evaluate("released.filter(url => url.startsWith('blob:')).length"), 1)
        self.assertEqual(p.evaluate("sent"), [])

    def test_global_search_shows_the_hit_not_only_a_clipped_prefix_at_large_sizes(self):
        def search(request, url):
            if url.path != "/api/archive/search":
                return
            rows = [self.archive_hit(i, "这一段很长的聊天内容" * i + "图书馆门口见") for i in (1, 9)]
            request.fulfill(json={"ok": True, "items": rows})
            return True

        p = self.open_page(320, 630, intercept=search)
        p.locator("[data-action=open-global-message-search]").tap()
        field = p.locator("#message-search-input")
        field.fill("图书馆")
        field.press("Enter")
        group = p.locator(".message-search-group")
        group.locator(".message-search-group-count").wait_for()
        for size in (100, 125, 200):
            p.evaluate("s => document.documentElement.style.fontSize = s + '%'", size)
            self.assertTrue(group.evaluate("""button => {
              const mark = button.querySelector('mark');
              const box = mark.parentElement.getBoundingClientRect();
              const parts = [...mark.getClientRects()];
              return mark.textContent === '图书馆' && parts.length > 0 &&
                parts.every(r => r.left >= box.left-1 && r.right <= box.right+1 &&
                  r.bottom <= box.bottom+1 && r.top >= box.top-1) &&
                button.scrollWidth <= button.clientWidth + 1;
            }"""), size)
        p.get_by_role("button", name="清空关键词").tap()
        self.assertTrue(field.evaluate("i => document.activeElement === i && !i.value"))

    def test_wallet_gifts_wrap_without_cutting_the_next_name_or_making_up_a_price(self):
        def wallet(r, url):
            if url.path != "/api/wallet":
                return
            r.fulfill(json={"ok": True, "my_gifts": {"items": [
                {"name": "风景", "price": 0}, {"name": "长礼物名称" * 10}, {"name": "相机", "price": 15},
            ]}})
            return True

        p = self.open_page(320, 568, route="wallet", intercept=wallet)
        cards = p.locator(".gift-card")
        cards.first.wait_for()
        self.assertEqual(cards.count(), 3)
        self.assertIn("0 乐园币", cards.first.inner_text())
        self.assertEqual(cards.nth(1).inner_text(), "长礼物名称" * 10)
        for scale in (100, 200):
            p.evaluate("s => document.documentElement.style.fontSize = s + '%'", scale)
            self.assertTrue(cards.evaluate_all("""items => items.every(c => {
              const r = c.getBoundingClientRect();
              return r.left >= 0 && r.right <= innerWidth && c.scrollWidth <= c.clientWidth + 1 &&
                c.scrollHeight <= c.clientHeight + 1;
            })"""))

    def test_chat_menu_and_report_feedback_are_reachable_on_short_large_text_screens(self):
        page, _ = self.open_mobile_chat(667, 320)
        page.evaluate("document.documentElement.style.fontSize='200%'")
        toggle = page.locator(".chat-details summary")
        toggle.tap()
        panel = page.locator(".chat-details .action-popover")
        self.assertTrue(panel.evaluate("""e => {
          const r=e.getBoundingClientRect();
          return r.bottom <= innerHeight && r.top >= 0 && r.height >= 140 &&
            e.scrollWidth <= e.clientWidth+1;
        }"""))
        report = panel.get_by_role("button", name="举报对话")
        report.scroll_into_view_if_needed()
        self.assertTrue(report.evaluate("""b => {
          const r=b.getBoundingClientRect();
          return b.contains(document.elementFromPoint(r.left + r.width/2, r.top + r.height/2));
        }"""))
        report.tap()
        insets = page.add_style_tag(content=":root{--safe-left:44px;--safe-right:44px;--safe-bottom:21px}")
        page.locator("#relationship-dialog[open] #report-category").wait_for()
        controls = page.locator("#relationship-dialog").locator(
            "#report-category, #report-reason, [data-action=relationship-close]"
        )
        self.assertEqual(controls.count(), 3)
        self.assertTrue(controls.evaluate_all("""items => items.every(e => {
            const r = e.getBoundingClientRect();
            return r.width >= 44 && r.left >= 43 && r.right <= innerWidth - 43;
          })"""))
        insets.evaluate("e => e.remove()")
        page.set_viewport_size({"width": 320, "height": 568})
        form = page.locator("[data-form=social-report]")
        form.locator("[type=submit]").tap()
        field = form.locator("#report-reason")
        page.wait_for_function("document.activeElement === $('report-reason')")
        self.assertEqual(field.get_attribute("aria-invalid"), "true")
        self.assertIn("report-field-error", field.get_attribute("aria-describedby"))
        self.assertTrue(field.evaluate("""f => {
          const d=f.closest('dialog'), r=f.getBoundingClientRect();
          const box=d.getBoundingClientRect();
          return d.scrollWidth <= d.clientWidth + 1 &&
            r.bottom > box.top && r.top < box.bottom;
        }"""))
        self.visual_viewport(page, 252, 18)
        self.assertTrue(field.evaluate("""el=>{
          const b=el.getBoundingClientRect(), d=el.closest("dialog").getBoundingClientRect();
          return b.top>=d.top && b.bottom<=d.bottom+1 && b.bottom<=271;
        }"""))
        self.assertEqual(field.get_attribute("aria-required"), "true")
        self.visual_viewport(page, 568, 0)
        field.fill("明确说明")
        self.assertIsNone(field.get_attribute("aria-invalid"))
        form.locator("#report-category").select_option(label="垃圾广告")
        self.assertEqual(field.get_attribute("aria-required"), "false")
        form.locator("#report-category").select_option(label="其它")
        self.assertEqual(field.get_attribute("aria-required"), "true")
        self.assertEqual(field.input_value(), "明确说明")
        self.assertIn("report-scope", field.get_attribute("aria-describedby"))
        self.assertIn("4 / 120", form.inner_text())
        form.locator("#report-file").set_input_files([self.portrait_fixture()] * 2)
        form.get_by_text("已选 2 / 9 张", exact=False).wait_for()
        form.get_by_role("button", name="移除第 1 张图片").tap()
        self.assertIn("已选 1 / 9 张", form.inner_text())
        page.keyboard.press("Escape")
        form.wait_for(state="hidden")
        form.locator("canvas").wait_for(state="detached")
        self.assertFalse(form.locator("canvas").count())

    def test_login_recovery_stays_above_the_form_and_preserves_the_phone(self):
        checks = []

        def handle(r, url):
            if url.path != "/api/me":
                return
            checks.append(r)
            if len(checks) == 1:
                r.fulfill(status=503, headers={"Retry-After": "30"}, json={"ok": False})
            return True

        p = self.open_page(320, 568, login=True, intercept=handle)
        retry = p.get_by_role("button", name="重新检查登录状态")
        retry.wait_for()
        p.evaluate("document.documentElement.style.fontSize='200%'")
        self.assertLess(retry.bounding_box()["y"], p.locator("#phone").bounding_box()["y"])
        self.assertFalse(p.locator("#login-message").inner_text())
        p.locator("#phone").fill("13800000001")
        retry.click()
        self.wait_for_held(p, checks, 2)
        self.assertTrue(retry.is_disabled())
        self.assertIn("正在重新检查", p.locator("#session-recovery-message").inner_text())
        checks[-1].fulfill(json={"ok": True, "user": {"logged_in": False}})
        retry.wait_for(state="hidden")
        self.assertEqual(p.locator("#phone").input_value(), "13800000001")
        self.assertTrue(p.locator("#login-submit").is_enabled())
        self.assertEqual(len(checks), 2)

    def test_keyboard_focus_stays_clear_of_the_bottom_nav_and_does_not_follow_the_chat(self):
        p = self.open_page(320, 568, route="me")
        p.locator("#mine-tab-social").wait_for()
        p.evaluate("document.documentElement.style.fontSize='125%'")
        p.locator("#mine-tab-social").focus()
        p.keyboard.press("Tab")
        # WebKit can move focus before it pans the page. Verify the target
        # immediately, then check clearance and hit testing after layout.
        self.assertTrue(p.locator("#mine-tab-wallet").evaluate("b => b === document.activeElement"))
        p.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        self.assertTrue(p.locator("#mine-tab-wallet").evaluate("""b => {
          const r = b.getBoundingClientRect();
          return b === document.activeElement && r.bottom <= $('bottom-nav').getBoundingClientRect().top &&
            b.contains(document.elementFromPoint(r.left+r.width/2, r.top+r.height/2));
        }"""))
        p.close()
        page, field = self.open_mobile_chat(320, 568)
        page.evaluate("document.documentElement.style.fontSize='125%'")
        field.focus()
        page.locator(".chat-more-toggle").focus()
        for _ in range(10):
            page.keyboard.press("Shift+Tab")
            if page.evaluate("!chatLogIsNearBottom()"):
                break
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        self.assertTrue(page.evaluate("""() => {
          const log=$('im-log'), target=document.activeElement, r=target.getBoundingClientRect();
          return log.contains(target) && !chatLogShouldFollowBottom(log) &&
            r.top >= log.getBoundingClientRect().top-1 && r.bottom <= log.getBoundingClientRect().bottom+1 &&
            target.contains(document.elementFromPoint(r.left+r.width/2, r.top+r.height/2));
        }"""))

    def test_gallery_at_double_text_keeps_the_picture_and_all_controls_in_view(self):
        p = self.open_page(320, 568, route="moments")
        p.locator(".moment-tabs").wait_for()
        p.evaluate("""() => {
          document.documentElement.style.fontSize = '200%';
          const url = location.origin + '/static/riverside.svg';
          openMediaGalleryViewer(Array.from({length: 9}, (_, i) => url + '?n=' + i), 0, '公开相册');
        }""")
        viewer = p.get_by_role("dialog", name="公开相册", exact=False)
        viewer.locator(".chat-viewer-image.is-loaded").wait_for()
        for w, h in ((320, 568), (568, 320)):
            p.set_viewport_size({"width": w, "height": h})
            self.assertTrue(viewer.evaluate("""dialog => {
              const img = dialog.querySelector('img').getBoundingClientRect();
              const head = dialog.querySelector('[data-viewer-title]');
              const actions = [...dialog.querySelectorAll('button')].filter(button => button.getClientRects().length);
              return img.height > 90 && head.clientHeight < 104 &&
                head.scrollWidth <= head.clientWidth + 1 && dialog.scrollWidth <= dialog.clientWidth &&
                actions.length === 4 && actions.every(button => {
                  const r = button.getBoundingClientRect();
                  return r.width >= 44 && r.height >= 44 && r.top >= 0 && r.bottom <= innerHeight &&
                    r.left >= 0 && r.right <= innerWidth && button.scrollWidth <= button.clientWidth + 1;
                });
            }"""))
        viewer.get_by_role("button", name="放大").click()
        viewer.get_by_role("button", name="还原").click()
        viewer.get_by_role("button", name="下一张").click()
        self.assertIn("2 / 9", viewer.locator("[data-viewer-title]").inner_text())
        viewer.get_by_role("button", name="关闭").click()
        viewer.wait_for(state="hidden")

    def test_gallery_zoom_respects_the_actual_photo_edges_and_browser_shortcuts(self):
        p = self.open_page(375, 667, route="moments")
        p.locator(".moment-tabs").wait_for()
        p.evaluate("""() => {
          const url = location.origin + '/static/riverside.svg';
          openMediaGalleryViewer([url, url + '?b']);
        }""")
        viewer = p.locator("#chat-media-viewer[open]")
        image = viewer.locator("img.is-loaded")
        image.wait_for()
        self.assertTrue(viewer.evaluate("""dialog => ['+', '-', '0', 'ArrowLeft'].every(key =>
          dialog.dispatchEvent(new KeyboardEvent('keydown', {key, ctrlKey:true, bubbles:true, cancelable:true}))
        )"""))
        viewer.get_by_role("button", name="放大").click()
        # Pan a wide photo vertically and horizontally far past its valid edges.
        self.assertTrue(image.evaluate("""img => {
          const move = (type, x, y) => img.dispatchEvent(new PointerEvent(type, {
            bubbles:true, pointerId:21, button:0, clientX:x, clientY:y, pointerType:'mouse'
          }));
          move('pointerdown', 190, 340); move('pointermove', 1100, -800); move('pointerup', 1100, -800);
          const frame = img.parentElement.getBoundingClientRect(), r = img.getBoundingClientRect();
          return Math.abs(r.left-frame.left) < 2 && Math.abs(r.top+r.bottom-frame.top-frame.bottom) < 3;
        }"""))
        p.set_viewport_size({"width": 667, "height": 375})
        p.wait_for_function("""() => {
          const img = document.querySelector('#chat-media-viewer img');
          const frame = img.parentElement.getBoundingClientRect(), r = img.getBoundingClientRect();
          return r.left < frame.left+2 && r.right > frame.right-2 && r.top <= frame.top+2 && r.bottom >= frame.bottom-2;
        }""")
        p.keyboard.press("0")
        p.keyboard.press("ArrowRight")
        image.wait_for()
        self.assertIn("2 / 2", viewer.locator("[data-viewer-title]").inner_text())
        # Two pointers expand the view; lifting a finger is not a gallery swipe.
        self.assertTrue(image.evaluate("""img => {
          const move = (type, id, x) => img.dispatchEvent(new PointerEvent(type, {
            bubbles:true, pointerId:id, button:0, clientX:x, clientY:170, pointerType:'touch'
          }));
          move('pointerdown', 41, 280); move('pointerdown', 42, 360);
          move('pointermove', 42, 455); move('pointerup', 42, 455); move('pointerup', 41, 280);
          return img.classList.contains('is-zoomed') && !img.classList.contains('is-panning');
        }"""))
        self.assertIn("2 / 2", viewer.locator("[data-viewer-title]").inner_text())
        p.keyboard.press("Escape")
        viewer.wait_for(state="hidden")
        self.assertEqual(p.locator("#chat-media-viewer img").count(), 0)

    def test_offline_inbox_and_chat_use_one_inline_warning_and_leave_controls_visible(self):
        p = self.open_page(375, 667)
        p.locator(".conversation-card").first.wait_for()
        online = """flag => {
          Object.defineProperty(navigator, 'onLine', {configurable:true, value:flag});
          window.dispatchEvent(new Event(flag ? 'online' : 'offline'));
        }"""
        p.evaluate(online, False)
        warning = p.locator("[data-conversation-offline]")
        warning.wait_for()
        self.assertIn("网络连接已断开", warning.inner_text())
        self.assertTrue(p.locator("#toast").is_hidden())
        p.evaluate(online, True)
        warning.wait_for(state="hidden")
        p.locator(".conversation-card").first.click()
        p.locator("#im-log .chat-message-text").first.wait_for()
        p.locator("#im-text").fill("保留输入")
        p.evaluate(online, False)
        p.locator("[data-chat-status-banner]").filter(has_text="网络连接已断开").wait_for()
        self.assertFalse(p.locator("#toast").is_visible())
        insets = p.add_style_tag(content=":root{--safe-left:44px;--safe-right:44px}")
        self.assertTrue(p.locator("[data-chat-status-banner] > span").evaluate("""e => {
          const r = e.getBoundingClientRect();
          return r.left >= 43 && r.right <= innerWidth - 43;
        }"""))
        insets.evaluate("e => e.remove()")
        p.set_viewport_size({"width": 1366, "height": 800})
        self.assertFalse(warning.is_visible())
        p.evaluate(online, True)
        p.locator("[data-chat-status-banner]").filter(has_text="网络连接已断开").wait_for(state="hidden")
        self.assertFalse(p.locator("#toast").is_visible())
        self.assertEqual(p.locator("#im-text").input_value(), "保留输入")

    def test_active_chat_loses_send_controls_when_access_changes_even_during_editing(self):
        p = self.open_page(1366, 840, mobile=False)
        card = p.locator(".conversation-card").first
        card.click()
        p.locator("#im-log .chat-message-text").first.wait_for()
        p.locator("#im-text").fill("未发送的想法")
        p.evaluate("""() => {
          stopMessageSyncTimer();
          window.existingLog = $('im-log');
          restrictPrivateChats(['88002']);
        }""")
        self.assertFalse(p.locator("#im-text").count())
        self.assertTrue(p.locator(".chat-readonly-notice").is_visible())
        self.assertFalse(card.is_enabled())
        self.assertIn("无法私聊", card.inner_text())
        self.assertNotIn("未发送的想法", card.inner_text())
        self.assertTrue(p.evaluate("existingLog === $('im-log')"))
        p.evaluate("""() => {
          replaceBlockedPrivateMessagePeers([]);
          replaceMessagePolicyAllowedPeers(['88002']);
          setMessagePolicyReady(true, currentMessagePolicyFingerprint());
        }""")
        self.assertTrue(card.is_enabled())
        self.assertNotIn("无法私聊", card.inner_text())
        self.assertIn("有草稿", card.get_attribute("aria-label"))
        self.assertEqual(p.locator("#im-text").input_value(), "未发送的想法")
        self.assertTrue(p.evaluate("existingLog === $('im-log')"))

    def test_no_unread_state_clears_the_filter_in_place_and_restores_focus(self):
        p = self.open_page(320, 568)
        p.locator(".conversation-card").first.wait_for()
        p.locator(".unread-filter").click()
        p.locator(".conversation-list").get_by_role("button", name="取消筛选").click()
        p.locator(".conversation-card").first.wait_for()
        self.assertEqual(p.locator(".unread-filter").get_attribute("aria-pressed"), "false")
        self.assertTrue(p.locator(".unread-filter").evaluate("e => e === document.activeElement"))
        self.assertFalse(p.evaluate("Boolean(S.activePeer)"))

    def test_chat_suggestions_stay_off_for_legacy_opt_in_and_live_messages(self):
        calls = []

        def intercept(r, url):
            if url.path == "/api/agent/status":
                r.fulfill(json={"ok": True, "available": True, "settings": {
                    "ready": True, "chat_suggestions_enabled": True,
                }})
            elif url.path.startswith("/api/agent/conversations/"):
                calls.append(url.path)
                r.fulfill(status=404, json={"ok": False})
            else:
                return False
            return True

        p = self.open_page(390, 844, intercept=intercept)
        p.wait_for_function("S.aiAgentAccessEnabled && S.aiAgentModelReady")
        p.locator(".conversation-card").first.click()
        p.wait_for_function("S.imMessageLoadedPeers.has(S.activePeer)")
        field = p.locator("#im-text")
        field.fill("这是手写草稿")
        p.evaluate("""() => applyJdLiveMessages(['88002', '88099'].map((from, i) => ({
          from, to:'88001', type:'text', id:'reply-'+from, sequence:500+i,
          timestamp:Date.now()+i, text:'周六见', source:'jd_chat', provider:'jd-chat'
        })))""")
        p.evaluate("() => loadConversationMessages(S.activePeer, {force:true, automatic:true})")
        self.assertTrue(p.evaluate("""() => !S.aiAgentChatSuggestionsEnabled &&
          !S.chatAssistRefreshTimers.size && !S.chatAssistLoadingPeers.size &&
          !S.chatAssistByPeer.size && !S.chatAssistRequestTokens.size"""))
        self.assertEqual(p.locator("[data-chat-agent-assist]").count(), 0)
        self.assertEqual(field.input_value(), "这是手写草稿")
        self.assertTrue(p.locator(".chat-send-button").is_enabled())
        self.assertEqual(calls, [])

    def test_chat_suggestions_have_no_switch_in_model_settings_when_unavailable(self):
        writes = []

        def intercept(r, url):
            if url.path == "/api/agent/status":
                r.fulfill(json={
                    "ok": True, "available": True,
                    "autonomy": {"visible": True, "user_authorized": True},
                    "settings": {"ready": True, "user_enabled": True,
                                 "chat_suggestions_available": False, "chat_suggestions_enabled": True},
                })
            elif url.path == "/api/agent/settings":
                writes.append(r.request.post_data_json)
                r.fulfill(json={"ok": True})
            else:
                return False
            return True

        p = self.open_page(390, 844, route="agent", intercept=intercept)
        p.locator("#agent-menu-model").click()
        form = p.locator('form[data-form="agent-settings"]')
        form.wait_for()
        self.assertTrue(form.locator('[name="user_enabled"]').is_checked())
        self.assertEqual(form.locator('[name="chat_suggestions_enabled"]').count(), 0)
        self.assertNotIn("聊天建议", form.inner_text())
        self.assertFalse(p.evaluate("S.aiAgentChatSuggestionsEnabled"))
        form.locator('button[type="submit"]').click()
        self.wait_for_held(p, writes)
        self.assertTrue(writes[0]["user_enabled"])
        self.assertFalse(writes[0]["chat_suggestions_enabled"])

    def open_suggestion_recheck(self, draft="建议正文"):
        pending, generated = [], []
        hold = False

        def status(revision):
            return {"ok": True, "assist_status": {
                "context_message_count": 2, "latest_message": {"fingerprint": revision},
                "capabilities": {"can_suggest": True, "runner_ready": True},
            }}

        def handle(r, url):
            if url.path == "/api/agent/status":
                r.fulfill(json={"ok": True, "available": True, "settings": SUGGESTIONS_ON})
            elif url.path.endswith("/assist-status"):
                if hold:
                    pending.append(r)
                else:
                    r.fulfill(json=status("first"))
            elif url.path.endswith("/suggest"):
                generated.append(url.path)
                r.fulfill(json={"ok": True, "draft": draft, "run_id": "review"})
            else:
                return False
            return True

        def abort_pending():
            while pending:
                pending.pop().abort()

        p = self.open_page(390, 844, intercept=handle)
        self.addCleanup(abort_pending)
        p.wait_for_function("S.aiAgentChatSuggestionsEnabled")
        p.locator(".conversation-card").first.click()
        generate = p.locator('[data-action="generate-chat-agent-suggestion"]')
        generate.wait_for()
        p.wait_for_function("""S.imMessageLoadedPeers.has(S.activePeer) &&
            !S.chatAssistRefreshTimers.has(S.activePeer) && !S.chatAssistLoadingPeers.has(S.activePeer)""")
        hold = True
        p.locator("#im-text").fill("保留草稿")

        def start():
            p.evaluate("void loadChatAssistStatus(S.activePeer, {force:true})")
            self.wait_for_held(p, pending)
            self.assertTrue(generate.is_disabled())

        def finish(revision="first"):
            self.wait_for_held(p, pending)
            pending.pop().fulfill(json=status(revision))
            p.wait_for_function("!S.chatAssistLoadingPeers.has(S.activePeer)")
            self.assertTrue(generate.is_enabled())

        return p, generate, start, finish, generated

    def test_chat_suggestions_turning_off_discards_late_generation_and_refresh(self):
        p, _, _, _, _ = self.open_suggestion_recheck()
        pending = []
        p.route("**/api/agent/conversations/*/suggest", lambda r: pending.append(r))
        p.locator("#im-text").fill("")
        p.evaluate("() => { window.generation = generateChatAgentSuggestion(S.activePeer); }")
        self.wait_for_held(p, pending)
        p.evaluate("""() => {
          scheduleChatAssistRefresh(S.activePeer, 1000);
          setAiAgentAccess(true, {settings: {ready: true, chat_suggestions_available: false,
                                           chat_suggestions_enabled: true}});
        }""")
        pending.pop().fulfill(json={"ok": True, "draft": "迟到的结果", "run_id": "late"})
        self.assertEqual(p.evaluate("window.generation"), "")
        self.assertTrue(p.evaluate("""() => S.aiAgentAccessEnabled && S.aiAgentModelReady &&
          !S.chatAssistRefreshTimers.size && !S.chatAssistRequestTokens.size &&
          !S.chatAssistByPeer.size && !S.chatAssistGeneratingPeers.size &&
          !S.chatAssistSuggestions.size"""))
        self.assertEqual(p.locator("#im-text").input_value(), "")
        self.assertEqual(p.locator("[data-chat-agent-assist]").count(), 0)

    def test_chat_suggestion_press_survives_an_unchanged_status_refresh_once(self):
        p, generate, start, finish, generated = self.open_suggestion_recheck()
        box = generate.bounding_box()
        p.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        p.mouse.down()
        start()
        finish()
        p.mouse.up()
        p.get_by_text("建议正文", exact=True).wait_for()
        self.assertEqual(len(generated), 1)
        self.assertEqual(p.locator("#im-text").input_value(), "保留草稿")

    def test_chat_suggestion_recheck_keeps_focus_but_never_replays_disabled_keys(self):
        p, generate, start, finish, generated = self.open_suggestion_recheck()
        toggle = p.locator('[data-action="toggle-chat-agent-info"]')
        toggle.focus()
        for expanded in ("true", "false"):
            p.keyboard.press("Enter")
            self.assertEqual(toggle.get_attribute("aria-expanded"), expanded)
            self.assertTrue(toggle.evaluate("b => b === document.activeElement"))
        generate.focus()
        start()
        p.keyboard.press("Enter")
        p.keyboard.down("Space")
        finish()
        p.keyboard.up("Space")
        self.assertTrue(generate.evaluate("b => b === document.activeElement"))
        self.assertFalse(generated)
        self.assertFalse(p.evaluate("S.chatAssistGeneratingPeers.has(S.activePeer) || !!chatAssistSuggestion()"))
        p.keyboard.press("Enter")
        p.get_by_text("建议正文", exact=True).wait_for()
        self.assertEqual(len(generated), 1)
        self.assertEqual(p.locator("#im-text").input_value(), "保留草稿")

    def test_chat_suggestion_touch_cannot_land_on_a_replacement_action(self):
        p, generate, start, finish, generated = self.open_suggestion_recheck()

        # A mobile browser may re-hit-test the same coordinates at release.
        def touch(phase):
            generate.dispatch_event(phase, {"pointerType": "touch", "isPrimary": True, "button": 0})

        for already_busy in (False, True):
            if already_busy:
                start()
            touch("pointerdown")
            if not already_busy:
                start()
            finish("next")
            touch("pointerup")
            generate.dispatch_event("click", {"detail": 1})
            self.assertFalse(p.evaluate("S.chatAssistGeneratingPeers.has(S.activePeer) || !!chatAssistSuggestion()"))
            self.assertFalse(generated)
        generate.tap()
        p.get_by_text("建议正文", exact=True).wait_for()
        self.assertEqual(len(generated), 1)
        self.assertEqual(p.locator("#im-text").input_value(), "保留草稿")

    def test_chat_suggestion_waits_for_context_and_keeps_long_preview_controls_reachable(self):
        draft = "周六下午可以在书店碰面。" * 27
        p, generate, _, finish, generated = self.open_suggestion_recheck(draft)
        # An unchanged poll need not block during its debounce. A new message
        # must keep the action unavailable until the replacement check resolves.
        self.assertEqual(generate.evaluate("""button => {
          const flags = [];
          for (const [delay, waitForContext] of [[60000, false], [60000, true], [0, false]]) {
            scheduleChatAssistRefresh(S.activePeer, delay, {waitForContext});
            flags.push(button.getAttribute("aria-disabled"));
          }
          return flags;
        }"""), [None, "true", "true"])
        finish()
        generate.focus()
        p.keyboard.press("Enter")
        p.get_by_text(draft, exact=True).wait_for()
        region = p.locator("[data-chat-agent-assist]")
        self.assertTrue(region.evaluate("""panel => {
          const visible = button => {
            const b = button.getBoundingClientRect();
            return button.contains(document.elementFromPoint(b.x + b.width/2, b.y + b.height/2));
          };
          return panel.matches(":focus-visible") && [...panel.querySelectorAll("button")].every(visible);
        }"""))
        old_top = region.evaluate("e => e.scrollTop = Math.floor((e.scrollHeight - e.clientHeight) / 2)")
        self.assertGreater(old_top, 0)
        # A gap over the pinned row can expose fragments of the scrolled text.
        self.assertAlmostEqual(region.evaluate("""panel => {
          const row = panel.querySelector(".chat-agent-assist-head").getBoundingClientRect();
          return row.top - panel.getBoundingClientRect().top;
        }"""), 0, delta=1)
        toggle = region.get_by_role("button", name="聊天建议", exact=True)
        toggle.click()
        self.assertTrue(p.locator("#chat-agent-info").evaluate("""e => {
          const a = e.getBoundingClientRect(), b = e.parentElement.getBoundingClientRect();
          return a.top >= b.top && a.bottom <= b.bottom;
        }"""))
        toggle.click()
        self.assertAlmostEqual(region.evaluate("e => e.scrollTop"), old_top, delta=1)
        self.assertEqual(len(generated), 1)
        self.assertEqual(p.locator("#im-text").input_value(), "保留草稿")

    def test_chat_suggestion_can_be_reviewed_without_overwriting_an_existing_or_late_draft(self):
        requests, feedback, sent = [], [], []
        status = {"relationship_stage": "engaged", "context_message_count": 6,
                  "policy": {"allow_address_terms": ["同学"]},
                  "capabilities": {"can_suggest": True, "runner_ready": True}}

        def intercept(r, url):
            if url.path == "/api/agent/status":
                r.fulfill(json={"ok": True, "available": True,
                                "settings": SUGGESTIONS_ON})
            elif url.path.endswith("/assist-status"):
                r.fulfill(json={"ok": True, "assist_status": status})
            elif url.path.endswith("/suggest"):
                requests.append(r)
            elif url.path.endswith("/suggestion-feedback"):
                feedback.append(r.request.post_data_json["event"])
                r.fulfill(json={"ok": True})
            elif url.path.startswith("/api/im/") and "send" in url.path:
                sent.append(url.path)
                r.fulfill(json={"ok": False})
            else:
                return False
            return True

        p = self.open_page(390, 844, intercept=intercept)
        p.wait_for_function("S.aiAgentChatSuggestionsEnabled")
        p.locator(".conversation-card").first.click()
        field = p.locator("#im-text")
        region = p.locator("[data-chat-agent-assist]")
        generate = region.get_by_role("button", name="生成建议", exact=True)
        generate.wait_for()
        self.assertLessEqual(region.bounding_box()["height"], 60)
        region.get_by_role("button", name="聊天建议", exact=True).click()
        self.assertIn("上下文 6 条", region.inner_text())
        self.assertIn("同学", region.inner_text())
        region.get_by_role("button", name="聊天建议", exact=True).click()
        draft = "这是我的原稿，请保留。"
        field.fill(draft)
        generate.click()
        self.wait_for_held(p, requests)
        self.assertNotIn(draft, str(requests[0].request.post_data_json))
        suggestion = "周六去散步？<b>一起去吗</b>"
        requests[0].fulfill(json={"ok": True, "draft": suggestion, "run_id": "preview-only"})
        region.get_by_text(suggestion, exact=True).wait_for()
        self.assertFalse(region.locator("b").count())
        self.assertEqual(field.input_value(), draft)
        field.fill("编辑后的原稿")
        region.get_by_role("button", name="采用", exact=True).click()
        self.assertEqual(field.input_value(), suggestion)
        region.get_by_role("button", name="撤销建议", exact=True).click()
        self.assertEqual(field.input_value(), "编辑后的原稿")
        self.assertEqual(feedback, ["adopted", "dismissed"])

        field.fill("")
        generate.click()
        self.wait_for_held(p, requests, 2)
        field.fill("我打字时才返回")
        requests[1].fulfill(json={"ok": True, "draft": "迟到的建议", "run_id": "delayed"})
        region.get_by_text("迟到的建议", exact=True).wait_for()
        self.assertEqual(field.input_value(), "我打字时才返回")
        region.get_by_role("button", name="不回复", exact=True).click()
        self.assertEqual(field.input_value(), "我打字时才返回")
        field.fill("")
        generate.click()
        self.wait_for_held(p, requests, 3)
        requests[2].fulfill(json={"ok": True, "draft": "在空输入框里先编辑", "run_id": "initial"})
        p.wait_for_function("$('im-text').value === '在空输入框里先编辑'")
        field.fill("我改过的建议")
        region.get_by_role("button", name="采用", exact=True).click()
        self.assertEqual(field.input_value(), "我改过的建议")
        region.get_by_role("button", name="撤销建议", exact=True).click()
        self.assertEqual(field.input_value(), "我改过的建议")
        self.assertEqual(sent, [])

    def test_chat_suggestion_does_not_reappear_after_invalidation_and_fits_large_type(self):
        held = []

        def handle(r, url):
            if url.path == "/api/agent/status":
                r.fulfill(json={"ok": True, "available": True,
                                "settings": SUGGESTIONS_ON})
            elif url.path.endswith("/assist-status"):
                r.fulfill(json={"ok": True, "assist_status": {"context_message_count": 2,
                    "capabilities": {"can_suggest": True, "runner_ready": True}}})
            elif url.path.endswith("/suggest"):
                held.append(r)
            else:
                return False
            return True

        p = self.open_page(320, 568, intercept=handle)
        p.wait_for_function("S.aiAgentChatSuggestionsEnabled")
        p.evaluate("document.documentElement.style.fontSize='200%'")
        p.locator(".conversation-card").first.click()
        region = p.locator("[data-chat-agent-assist]")
        field = p.locator("#im-text")
        generate = region.get_by_role("button", name="生成建议", exact=True)
        generate.click()
        self.wait_for_held(p, held)
        p.evaluate("invalidateChatAssistSuggestion(S.activePeer)")
        with p.expect_response("**/suggest"):
            held[0].fulfill(json={"ok": True, "draft": "上个上下文的建议", "run_id": "stale"})
        p.wait_for_function("!S.chatAssistGeneratingPeers.has(S.activePeer)")
        self.assertFalse(field.input_value())
        self.assertFalse(region.get_by_text("上个上下文的建议").count())
        field.fill("保留这个草稿")
        generate.click()
        self.wait_for_held(p, held, 2)
        held[1].fulfill(json={"ok": True, "draft": "一条很长的建议。" * 20, "run_id": "new"})
        region.get_by_text("一条很长的建议。", exact=False).first.wait_for()
        for size in ((320, 568), (568, 320)):
            p.set_viewport_size({"width": size[0], "height": size[1]})
            self.assertTrue(region.evaluate("""e => {
              const input = $('im-text').getBoundingClientRect();
              return e.scrollWidth <= e.clientWidth + 1 && input.bottom <= innerHeight &&
                input.y > 0 && $('im-log').clientHeight >= 44;
            }"""))
        region.get_by_role("button", name="不回复", exact=True).click()
        self.assertEqual(field.input_value(), "保留这个草稿")

    def test_chat_tools_keep_the_reading_position_selection_and_a_usable_short_panel(self):
        held, sent = [], []

        def intercept(r, url):
            if url.path == "/api/im/stickers":
                held.append(r)
                return True
            if url.path.startswith("/api/im/") and "send" in url.path:
                sent.append(url.path)
            return False

        p = self.open_page(812, 375, intercept=intercept)
        p.locator(".conversation-card").first.click()
        field = p.locator("#im-text")
        field.fill("准备插入内容")
        p.wait_for_function("S.imMessageLoadedPeers.has('88002')")
        p.evaluate("""() => {
          stopMessageSyncTimer();
          S.directImCredentialsEnabled = true;
          window.oldLog = $('im-log');
          window.oldField = $('im-text');
          oldField.setSelectionRange(2, 4);
          cancelChatLogAutoScroll(oldLog);
          oldLog.scrollTop = 120;
        }""")
        p.locator(".chat-more-toggle").click()
        self.assertTrue(p.evaluate("oldField === $('im-text') && oldLog === $('im-log')"))
        p.locator("[data-panel=sticker]").click()
        self.wait_for_held(p, held)
        held[0].fulfill(json={"ok": True, "items": []})
        p.wait_for_function("S.imStickersLoaded && !S.imStickersLoading")
        self.assertTrue(p.evaluate("""() => oldField === $('im-text') && oldLog === $('im-log') &&
          oldField.selectionStart === 2 && oldField.selectionEnd === 4 && Math.abs(oldLog.scrollTop-120) <= 2"""))
        self.assertTrue(p.locator(".chat-sticker-group").evaluate("""e => {
          const r = e.getBoundingClientRect();
          const first = e.querySelector('button').getBoundingClientRect();
          return r.height >= 70 && first.top >= r.top && first.bottom <= r.bottom+1 && r.bottom <= innerHeight;
        }"""))
        # The offline fixture does not serve external sticker resources.
        first = p.locator(".chat-sticker-item").first
        first.locator("img").wait_for(state="hidden")
        self.assertTrue(first.inner_text().strip())
        p.set_viewport_size({"width": 320, "height": 568})
        p.evaluate("document.documentElement.style.fontSize='200%'")
        self.assertTrue(p.locator(".chat-sticker-group").evaluate("""e => e.clientHeight >= 80 &&
          e.scrollWidth <= e.clientWidth && e.getBoundingClientRect().bottom <= innerHeight"""))
        p.locator(".chat-more-toggle").click()
        self.assertFalse(p.locator(".chat-composer-panel").count())
        self.assertEqual(field.input_value(), "准备插入内容")
        self.assertEqual(sent, [])

    def open_tab_during_read(self, route, endpoint, *, cached):
        held, writes = [], []
        pause = not cached

        def intercept(r, url):
            if r.request.method == "POST" and url.path in (
                "/api/match/local", "/api/match/online", "/api/social/agree-friend", "/api/social/visit",
            ):
                writes.append(url.path)
            if pause and url.path == endpoint and not held:
                held.append(r)
                return True
            if url.path in ("/api/match/status", "/api/match/online-users", "/api/match/nearby-users", "/api/social/friends"):
                name = "附近的人选" if "nearby" in url.path else "同学甲"
                r.fulfill(json={"ok": True, "items": [{"id": "88002", "nickname": name}], "count": 1,
                                "display": {"online": 2, "local": 1}})
                return True
            return False

        p = self.open_page(390, 844, route=route, mobile=False, intercept=intercept)
        if cached:
            p.wait_for_function("() => S.pageCache.size > 0 && !root().querySelector('[data-route-pending]')")
            pause = True
            p.evaluate("() => { window.pendingRefresh = activateRoute(S.route, { force: true }); }")
        self.wait_for_held(p, held)
        return p, held[0], writes

    def check_press_across_tab_response(self, route, endpoint, tab_id, *, cached=False, failed=False):
        # Replacing the button between pointerdown and pointerup, even with
        # focus restoration, loses that click.
        p, response, writes = self.open_tab_during_read(route, endpoint, cached=cached)
        tab = p.locator("#" + tab_id)
        point = tab.evaluate("""el => {
          window.pressedClicks = 0;
          el.addEventListener("click", () => window.pressedClicks++);
          const r = el.getBoundingClientRect();
          return [r.x + r.width/2, r.y + r.height/2];
        }""")
        p.mouse.move(*point)
        p.mouse.down()
        if failed:
            response.fulfill(status=503, json={"ok": False})
        else:
            response.fulfill(json={"ok": True, "items": [{"id": "88002", "nickname": "刚上线"}], "count": 1})
        p.wait_for_function("""() => !root().classList.contains('is-refreshing') &&
          !root().querySelector('[data-route-pending]')""")
        if cached and failed:
            self.assertTrue(p.locator("#toast").is_visible())
            self.assertTrue(p.evaluate("""() => $('toast').getBoundingClientRect().bottom <
              $('bottom-nav').getBoundingClientRect().top"""))
        self.assertTrue(tab.evaluate("(el, xy) => el.contains(document.elementFromPoint(...xy))", point))
        p.mouse.up()
        p.locator(f'#{tab_id}[aria-selected="true"]').wait_for()
        self.assertEqual(p.evaluate("window.pressedClicks"), 1)
        self.assertEqual(writes, [])
        p.close()

    def test_first_tab_response_does_not_swallow_a_press(self):
        self.check_press_across_tab_response("nearby", "/api/match/online-users", "match-hub-tab-match")
        self.check_press_across_tab_response("match", "/api/match/status", "discovery-tab-nearby", failed=True)
        self.check_press_across_tab_response("social?tab=friends", "/api/social/friends", "social-tab-apply")

    def test_cached_tab_refresh_and_failure_feedback_stay_out_of_the_way(self):
        self.check_press_across_tab_response("nearby", "/api/match/online-users", "match-hub-tab-match", cached=True)
        self.check_press_across_tab_response("match", "/api/match/status", "discovery-tab-nearby", cached=True, failed=True)

    def test_tab_switch_supersedes_a_late_page_refresh_and_its_progress(self):
        for route, endpoint, target in (
            ("nearby", "/api/match/online-users", "discovery-tab-nearby"),
            ("social?tab=friends", "/api/social/friends", "social-tab-apply"),
        ):
            with self.subTest(route=route):
                p, late, writes = self.open_tab_during_read(route, endpoint, cached=True)
                p.locator("#" + target).click()
                p.locator(f'#{target}[aria-selected="true"]').wait_for()
                p.wait_for_function("""() => !root().hasAttribute("aria-busy") &&
                  !root().querySelector('[role=tabpanel][aria-busy=true]')""")
                late.fulfill(json={"ok": True, "items": [{"id": "88003", "nickname": "晚到的名单"}]})
                p.evaluate("() => window.pendingRefresh")
                self.assertEqual(p.locator("#" + target).get_attribute("aria-selected"), "true")
                self.assertNotIn("晚到的名单", p.locator("#page-root").inner_text())
                if route == "nearby":
                    self.assertIn("附近的人选", p.locator("#discovery-panel").inner_text())
                self.assertEqual(writes, [])
                p.close()

    def test_list_refresh_keeps_the_live_search_and_filter_but_replaces_results_and_costs(self):
        for route, endpoint in (
            ("nearby", "/api/match/online-users"),
            ("social?tab=friends", "/api/social/friends"),
            ("match", "/api/match/status"),
        ):
            with self.subTest(route=route):
                p, response, writes = self.open_tab_during_read(route, endpoint, cached=True)
                if route == "nearby":
                    p.locator(".discovery-filters summary").click()
                    editor = p.locator(".discovery-filters [name=gender]")
                    editor.select_option("女")
                elif route == "match":
                    p.locator(".match-preferences summary").click()
                    editor = p.get_by_role("radio", name="女")
                    editor.check()
                else:
                    editor = p.locator("#friend-filter")
                    editor.fill("同学")
                    editor.evaluate("el => el.setSelectionRange(1, 1)")
                editor.focus()
                editor.evaluate("el => { window.currentEditor = el; }")
                response.fulfill(json={"ok": True, "items": [{"id": "88004", "nickname": "同学乙"}],
                                       "count": 1, "display": {"online": 7, "local": 2}})
                p.evaluate("() => window.pendingRefresh")
                self.assertTrue(editor.evaluate("el => currentEditor === el && document.activeElement === el"))
                if route == "match":
                    self.assertTrue(editor.is_checked())
                    self.assertIn("7 次", p.locator('[data-match-cost="online"]').inner_text())
                else:
                    self.assertIn("同学乙", p.locator("#page-root").inner_text())
                    self.assertEqual(editor.input_value(), "女" if route == "nearby" else "同学")
                    if route != "nearby":
                        self.assertEqual(editor.evaluate("el => el.selectionStart"), 1)
                self.assertEqual(writes, [])
                p.close()

    def test_desktop_sidebar_keeps_the_brand_and_double_size_unread_count_on_one_line(self):
        p = self.open_page(961, 540, mobile=False)
        p.locator(".conversation-card").first.wait_for()
        for w, h, scale in ((961, 540, 1), (1024, 600, 2), (1181, 640, 1.25), (1440, 900, 2)):
            with self.subTest(w=w):
                p.set_viewport_size({"width": w, "height": h})
                self.assertTrue(p.evaluate("""scale => {
                  document.documentElement.style.fontSize = (scale * 100) + '%';
                  const sidebar = $('sidebar'), nav = sidebar.querySelector('.side-navigation');
                  const badge = sidebar.querySelector('[data-unread-badge]');
                  badge.classList.remove('hide');
                  badge.textContent = '99+';
                  const r = e => e.getBoundingClientRect();
                  const labels = [...nav.querySelectorAll('.nav-item:not(.child) > span')];
                  return labels.length >= 4 && labels.every(e =>
                    r(e).height < parseFloat(getComputedStyle(e).fontSize) * 1.8) &&
                    r(sidebar.querySelector('.side-brand strong')).right <= r(sidebar).right &&
                    r(nav).height >= 88 && r(badge).right <= r(nav).right &&
                    nav.scrollWidth <= nav.clientWidth + 1 && badge.scrollWidth <= badge.clientWidth + 1;
                }""", scale))

    def test_split_view_keeps_the_editor_and_send_visible_under_a_suggestion_and_quote(self):
        def handle(request, url):
            if url.path == "/api/agent/status":
                request.fulfill(json={"ok": True, "available": True,
                                      "settings": SUGGESTIONS_ON})
            elif url.path.endswith("/assist-status"):
                request.fulfill(json={"ok": True, "assist_status": {"context_message_count": 2,
                                "capabilities": {"can_suggest": True, "runner_ready": True}}})
            else:
                return False
            return True

        p = self.open_page(1024, 600, mobile=False, intercept=handle)
        p.wait_for_function("S.aiAgentChatSuggestionsEnabled")
        p.evaluate("document.documentElement.style.fontSize='200%'")
        p.locator(".conversation-card").first.click()
        p.locator("#im-log").get_by_text("一条测试消息 14", exact=True).wait_for()
        p.locator("[data-chat-agent-assist]").wait_for()
        p.locator("#im-text").fill("今天一起去散步吧。\n" * 8 + "明天见")
        p.evaluate("""() => {
          S.chatAssistSuggestions.set(S.activePeer, {text:'湖边有家新店。'.repeat(12), applied:false});
          refreshChatAgentAssistRegion();
          document.querySelectorAll('#im-log .chat-message-text').item(12).click();
          document.querySelector('[data-action=quote-chat-message]').click();
        }""")
        p.locator(".chat-compose-quote").wait_for()
        for w, h in ((1024, 600), (1050, 350)):
            if w != 1024:
                p.set_viewport_size({"width": w, "height": h})
                p.wait_for_function("() => document.querySelector('.chat-pane').clientHeight === innerHeight")
            self.assertTrue(p.evaluate("""() => {
              const box = s => document.querySelector(s).getBoundingClientRect();
              const log = box('#im-log'), suggestion = box('.chat-agent-assist'), quote = box('.chat-compose-quote');
              return log.height >= 44 && suggestion.height >= 44 && quote.height >= 44 &&
                ['#im-text', '.chat-send-button', '.chat-more-toggle'].every(s =>
                  box(s).top >= quote.bottom && box(s).bottom <= innerHeight + 1);
            }"""))

    def test_conversation_menu_can_reach_the_last_action_in_a_short_window(self):
        for w, h in ((568, 320), (1050, 350)):
            with self.subTest(width=w):
                p = self.open_page(w, h, mobile=w < 640)
                p.locator(".conversation-card").first.wait_for()
                p.evaluate("""() => {
                  const s = document.documentElement.style;
                  s.fontSize = '200%';
                  s.setProperty('--safe-bottom', '21px');
                }""")
                p.locator(".conversation-manage summary").click()
                menu = p.locator(".conversation-manage[open] .action-popover")
                self.assertTrue(menu.evaluate("""m => {
                  const btns = [...m.querySelectorAll('button')].filter(b => b.offsetHeight);
                  const b = btns.at(-1);
                  const r = m.getBoundingClientRect(), l = m.closest('.conversation-list-pane').getBoundingClientRect();
                  const hit = e => { const a=e.getBoundingClientRect();
                    return e.contains(document.elementFromPoint(a.left+a.width/2, a.top+a.height/2)); };
                  return r.bottom <= l.bottom + 1 && hit(btns[0]) && hit(b) &&
                    btns.every(e => e.scrollWidth <= e.clientWidth + 1 && e.offsetHeight >= 44);
                }"""))
                p.close()

    def test_split_chat_media_fit_their_bubble_instead_of_the_full_browser(self):
        p = self.open_page(961, 540, mobile=False, enforce_csp=True)
        p.locator(".conversation-card").first.click()
        p.wait_for_function("() => S.imMessageLoadedPeers.has('88002') && !S.imMessageLoadingPeers.size")
        p.evaluate("""() => {
          const style = document.documentElement.style;
          style.fontSize = '200%';
          for (const side of ['left','right']) style.setProperty('--safe-'+side, '44px');
          const item = (kind, media) => ({id:kind, peer:S.activePeer, kind, timestamp:Date.now(), media});
          S.imMessages = [
            item('image', {width:1200, height:570, url:'/static/profile-bay.svg'}),
            item('file', {name:'周末散步路线.pdf', size:71322, url:'/api/test/demo.pdf'}),
            item('video', {width:230, height:96, url:'/api/test/sample.mp4'}),
            item('flash', {uniqueid:'offline-fixture'}),
          ];
          refreshChatLog({forceBottom:true});
        }""")
        for sel in (".chat-image-button", ".chat-image-button img", ".chat-file", ".chat-video", ".chat-flash"):
            with self.subTest(sel=sel):
                self.assertTrue(p.locator("#im-log " + sel).first.evaluate("""e => {
                  const r = e.getBoundingClientRect(), bubble = e.closest('.chat-line').getBoundingClientRect();
                  return r.width >= 110 && r.left >= bubble.left - 1 && r.right <= bubble.right + 1 &&
                    e.scrollWidth <= e.clientWidth + 1;
                }"""))

    def test_tab_feedback_keeps_sender_and_navigation_clear_at_double_size(self):
        for width, height, route in ((320, 568, "match"), (568, 320, "social?tab=friends"),
                                 (640, 360, "social?tab=friends"), (568, 320, "moments")):
            with self.subTest(route=route):
                p = self.open_page(width, height, route=route)
                p.locator(".discovery-tabs, .relationship-tabs, .moment-tabs").first.wait_for()
                p.evaluate("""() => {
                  const style = document.documentElement.style;
                  style.fontSize = '200%';
                  if (innerWidth > innerHeight) {
                    style.setProperty('--safe-left', '44px');
                    style.setProperty('--safe-right', '44px');
                    style.setProperty('--safe-bottom', '21px');
                  }
                  notifyIncomingMessage({ peer:'88099', name:'新同事', preview:'刚到车站', sequence:9, messageId:'164' });
                  toast('刷新失败，已保留原内容', 'error', 6000);
                }""")
                p.locator("#message-notice").wait_for()
                self.assertTrue(p.evaluate("""() => {
                  const toast = $('toast').getBoundingClientRect();
                  const notice = $('message-notice').getBoundingClientRect();
                  const bottom = $('bottom-nav').getBoundingClientRect();
                  const tabs = root().querySelector('.discovery-tabs, .relationship-tabs, .moment-tabs');
                  const sender = $('message-notice').querySelector('strong');
                  return tabs.getBoundingClientRect().bottom < toast.top && toast.bottom < notice.top
                    && notice.bottom <= (bottom.height ? bottom.top : innerHeight - 21)
                    && sender.clientWidth >= 3 * parseFloat(getComputedStyle(sender).fontSize);
                }"""))
                if width > height:
                    self.assertTrue(p.evaluate("""() => {
                      const tab = root().querySelector('.relationship-tabs, .moment-tabs');
                      const btn = $('message-notice').querySelector('button');
                      const r = btn.getBoundingClientRect();
                      toast('已显示缓存内容，最新数据暂时无法更新', 'error', 6000);
                      const alert = $('toast').getBoundingClientRect();
                      return alert.top >= tab.getBoundingClientRect().bottom &&
                        alert.bottom < $('message-notice').getBoundingClientRect().top &&
                        btn.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2));
                    }"""))
                p.locator('[data-action="dismiss-message-notice"]').click()
                self.assertFalse(p.locator("#message-notice").is_visible())
                self.assertTrue(p.locator("#toast").is_visible())
                p.locator("#toast").click()
                self.assertFalse(p.locator("#toast").is_visible())
                p.close()

    def test_relationships_from_account_keep_tabs_clickable_during_the_slow_contacts_read(self):
        held = []

        def intercept(r, url):
            if url.path == "/api/social/friends" and not url.query and not held:
                held.append(r)
                return True

        p = self.open_page(390, 844, route="me", intercept=intercept)
        p.locator("#mine-tab-social").click()
        self.wait_for_held(p, held)
        p.locator("#social-tab-panel[aria-busy=true]").wait_for()
        self.assertIn("加载通讯录", p.locator("#social-tab-panel").inner_text())
        p.locator("#social-tab-apply").click()
        p.locator(".friend-application-section").wait_for()
        held[0].fulfill(json={"ok": True, "items": [{"id": "88004", "nickname": "晚到的名单"}]})
        self.assertFalse(p.locator("#mine-tab-panel[aria-busy=true]").count())
        self.assertEqual(p.locator("#social-tab-apply").get_attribute("aria-selected"), "true")
        self.assertNotIn("晚到的名单", p.locator("#page-root").inner_text())

    def test_new_feed_detaches_the_old_actions_and_restores_the_original_rows_only_on_failure(self):
        held = []

        def intercept(r, url):
            if url.path != "/api/moments/posts":
                return False
            if parse_qs(url.query).get("tab") == ["最新"]:
                held.append(r)
            else:
                r.fulfill(json={"ok": True, "items": [{"id": "12", "uid": "88002", "content": "原来的推荐"}], "has_more": False})
            return True

        p = self.open_page(390, 844, route="moments", intercept=intercept)
        p.locator('#moment-feed [data-post-id="12"]').wait_for()
        p.evaluate("() => { window.originalRow = root().querySelector('[data-post-id]'); }")
        latest = p.locator('.moment-tabs [data-tab="最新"]')
        latest.click()
        self.wait_for_held(p, held)
        panel = p.locator("#moments-tab-panel")
        self.assertIn("正在加载最新动态", panel.get_by_role("status").inner_text())
        self.assertFalse(p.evaluate("originalRow.isConnected"))
        held[0].fulfill(status=503, json={"ok": False, "error": "暂时不可用"})
        p.wait_for_function("() => originalRow.isConnected")
        self.assertEqual(p.locator('.moment-tabs [aria-selected=true]').inner_text(), "推荐")
        latest.click()
        self.wait_for_held(p, held, 2)
        self.assertFalse(panel.locator("[data-post-id]").count())
        held[1].fulfill(json={"ok": True, "items": [{"id": "13", "uid": "88003", "content": "新内容"}], "has_more": False})
        panel.locator('[data-post-id="13"]').wait_for()
        self.assertIn("新内容", panel.inner_text())
        self.assertFalse(p.evaluate("originalRow.isConnected"))

    def test_moment_search_accepts_a_new_query_mid_read_and_keeps_edits_on_failure(self):
        held, terms = [], []

        def intercept(r, url):
            if url.path != "/api/moments/posts":
                return False
            term = parse_qs(url.query).get("search", [""])[0]
            if term:
                terms.append(term)
                held.append(r)
            else:
                r.fulfill(json={"ok": True, "items": [{"id": "12", "uid": "88002", "content": "推荐列表"}], "has_more": False})
            return True

        p = self.open_page(320, 568, route="moments", intercept=intercept)
        p.locator('#moment-feed [data-post-id="12"]').wait_for()
        p.locator("[data-action=moment-search-toggle]").click()
        field = p.get_by_role("searchbox", name="搜索动态内容")
        field.fill("春天")
        before = field.bounding_box()
        field.press("Enter")
        self.wait_for_held(p, held)
        self.assertEqual(field.bounding_box(), before)
        self.assertFalse(p.locator("#moment-feed [data-post-id]").count())
        field.press("Enter")
        field.fill("夏天")
        field.press("Enter")
        self.wait_for_held(p, held, 2)
        self.assertEqual(terms, ["春天", "夏天"])
        field.fill("秋天")
        held[1].fulfill(json={"ok": True, "items": [{"id": "18", "uid": "88003", "content": "夏天的结果"}], "has_more": False})
        p.locator('#moment-feed [data-post-id="18"]').wait_for()
        held[0].fulfill(json={"ok": True, "items": [{"id": "13", "uid": "88003", "content": "旧结果"}], "has_more": False})
        self.assertEqual(field.input_value(), "秋天")
        self.assertNotIn("旧结果", p.locator("#moment-feed").inner_text())
        field.press("Enter")
        self.wait_for_held(p, held, 3)
        held[2].fulfill(status=503, json={"ok": False, "error": "暂时不可用"})
        p.locator('#moments-tab-panel [data-action="refresh-route"]').wait_for()
        self.assertEqual(field.input_value(), "秋天")
        self.assertFalse(p.locator("#moment-feed [data-post-id]").count())
        p.locator("[data-action=moment-clear-search]").click()
        p.locator('#moment-feed [data-post-id="12"]').wait_for()
        self.assertTrue(p.locator("#community-search").is_hidden())
        self.assertEqual(terms, ["春天", "夏天", "秋天"])

    def test_slow_discovery_can_switch_tabs_before_the_first_result_and_never_restores_loading(self):
        pending, writes = [], []

        def intercept(r, url):
            if r.request.method == "POST" and url.path in {"/api/social/visit", "/api/match/local", "/api/match/online"}:
                writes.append(url.path)
            if url.path == "/api/match/online-users" and not pending:
                pending.append(r)
                return True
            if url.path in ("/api/match/online-users", "/api/match/nearby-users"):
                person = "附近的同学" if "nearby" in url.path else "刚刚上线"
                r.fulfill(json={"ok": True, "items": [{"id": "88002", "nickname": person}], "count": 1})
                return True
            return False

        p = self.open_page(320, 568, route="nearby", intercept=intercept)
        self.wait_for_held(p, pending)
        self.assertTrue(p.locator("#discovery-tab-nearby").is_visible())
        self.assertEqual(p.locator("#discovery-panel").get_attribute("aria-busy"), "true")
        p.locator("#discovery-tab-online").focus()
        p.keyboard.press("ArrowRight")
        p.keyboard.press("Enter")
        p.get_by_text("附近的同学", exact=True).first.wait_for()
        pending[0].fulfill(json={"ok": True, "items": [{"id": "88007", "nickname": "迟到的名单"}]})
        self.assertEqual(p.locator("#discovery-tab-nearby").get_attribute("aria-selected"), "true")
        self.assertTrue(p.locator("#discovery-tab-nearby").evaluate("e => document.activeElement === e"))
        self.assertNotIn("迟到的名单", p.locator("#discovery-panel").inner_text())
        p.locator("#discovery-tab-online").click()
        p.get_by_text("刚刚上线", exact=True).first.wait_for()
        self.assertNotIn("正在加载", p.locator("#discovery-panel").inner_text())
        self.assertEqual(writes, [])

    def test_unavailable_match_and_pending_applications_leave_other_sections_navigable(self):
        writes, held = [], []

        def intercept(r, url):
            if r.request.method == "POST" and url.path in (
                    "/api/match/local", "/api/match/online", "/api/social/agree-friend", "/api/social/visit"):
                writes.append(url.path)
            if url.path == "/api/match/status":
                r.fulfill(status=503, json={"ok": False})
            elif url.path == "/api/social/friend-apply" and not url.query and not held:
                held.append(r)
            elif url.path == "/api/social/friend-apply" and not url.query:
                r.fulfill(status=503, json={"ok": False})
            elif url.path == "/api/social/friends":
                r.fulfill(json={"ok": True, "items": [{"id": "88003", "nickname": "测试联系人"}]})
            else:
                return False
            return True

        p = self.open_page(route="match", intercept=intercept)
        p.locator(".error-state").first.wait_for()
        self.assertTrue(p.locator("#match-hub-panel [data-action=refresh-route]").is_visible())
        self.assertFalse(p.locator(".match-submit").count())
        p.locator("#discovery-tab-online").click()
        p.locator("details.discovery-filters").first.wait_for()
        p.close()

        p = self.open_page(route="social?tab=apply", intercept=intercept)
        self.wait_for_held(p, held)
        p.locator(".relationship-tabs [data-tab=friends]").click()
        p.locator("#social-tab-panel").get_by_text("测试联系人", exact=True).first.wait_for()
        held[0].fulfill(json={"ok": True, "items": [], "pending_incoming_count": 0})
        p.locator(".relationship-tabs [data-tab=apply]").click()
        p.locator("#social-tab-panel [data-action=refresh-route]").wait_for()
        self.assertFalse(p.locator("#social-tab-panel [data-action=agree-friend]").count())
        p.locator(".relationship-tabs [data-tab=friends]").click()
        p.locator("#social-tab-panel").get_by_text("测试联系人", exact=True).first.wait_for()
        self.assertFalse(p.locator("#mine-tab-panel[aria-busy=true]").count())
        self.assertEqual(writes, [])

    def test_shared_text_match_quota_is_one_rolling_window_not_two_card_prices(self):
        writes = []
        rate = {"limit": 10, "window_seconds": 60, "remaining": 0, "retry_after_seconds": 30}
        display = {"online": "0", "local": "0", "card": "—", "money": "12"}
        status = {"ok": True, "status": {
            "rate_limit_scope": "shared_text_match", "rate_limit": rate, "display": display,
        }, "display": display}

        def intercept(r, url):
            if url.path == "/api/match/status":
                r.fulfill(json=status)
                return True
            if url.path in ("/api/match/online", "/api/match/local"):
                writes.append(url.path)
                r.fulfill(json={"ok": True})
                return True
            return False

        page = self.open_page(320, 568, route="match", intercept=intercept)
        form = page.locator(".match-filter-form")
        online = form.locator('[data-match-cost="online"]')
        local = form.locator('[data-match-cost="local"]')
        summary = form.locator(".match-balance summary")
        remaining = summary.locator("#match-shared-left")
        remaining.wait_for()
        self.assertEqual(remaining.text_content(), "在线和同城共用，次数已用完")
        self.assertTrue(online.is_hidden() and local.is_hidden())
        self.assertEqual(form.locator('.match-submit[aria-describedby="match-shared-left"]').count(), 2)
        self.assertEqual(form.locator('.match-submit').all_inner_texts(), ["在线匹配", "同城匹配"])
        self.assertNotIn("匹配卡", form.inner_text())
        summary.click()
        self.assertTrue(remaining.is_hidden())
        self.assertEqual(summary.inner_text(), "次数与余额")
        self.assertIn("在线和同城共用次数，60 秒内最多 10 次", form.inner_text())
        self.assertNotIn("部分数据未更新", form.inner_text())
        self.assertEqual(form.locator(".match-stats-grid .stat-card").count(), 2)
        page.evaluate("document.documentElement.style.fontSize='200%'")
        self.assertTrue(form.evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
        rate.update(remaining=3, retry_after_seconds=0)
        display.update(online="3", local="3")
        retry = form.locator('[data-action="match-stats-refresh"]')
        retry.click()
        form.locator("#match-quota-panel").get_by_text("3 次", exact=True).wait_for()
        summary.click()
        self.assertIn("剩余 3 次", remaining.inner_text())
        self.assertEqual(form.inner_text().count("3 次"), 1)
        self.assertTrue(online.is_hidden() and local.is_hidden())
        summary.click()
        del rate["remaining"]
        retry.click()
        form.get_by_text("部分数据未更新", exact=True).wait_for()
        summary.click()
        self.assertIn("次数待核对", remaining.inner_text())
        summary.click()
        warnings = []

        def cancel(d):
            warnings.append(d.message)
            d.dismiss()

        page.on("dialog", cancel)
        form.locator(".match-submit[value=local]").click()
        self.assertEqual(len(warnings), 1)
        self.assertNotIn("匹配卡", warnings[0])
        status.clear()
        status.update(ok=True, display={"online": 0, "local": 0, "card": 1})
        retry.click()
        page.get_by_text("需 2 张卡 · 余 1 张").wait_for()
        self.assertFalse(remaining.count())
        self.assertEqual(form.locator('.match-submit[aria-describedby="match-shared-left"]').count(), 0)
        self.assertTrue(online.is_visible() and local.is_visible())
        self.assertEqual(online.inner_text(), "消耗 1 张匹配卡")
        status["cards_ok"] = False
        retry.click()
        page.get_by_text("消耗 2 张匹配卡").wait_for()
        self.assertNotIn("共用", form.inner_text())
        self.assertFalse(writes)

    def test_invalid_post_media_explains_the_problem_inline_and_preserves_the_last_good_selection(self):
        sent = []

        def intercept(r, url):
            if url.path.startswith("/api/moments/publish"):
                sent.append(url.path)
                r.fulfill(json={"ok": True, "outcome": "review"})
                return True
            return False

        page = self.open_page(812, 375, route="moments", intercept=intercept)
        page.locator(".moment-compose > summary").click()
        form = page.locator('form[data-form="moment-publish"]')
        form.locator("textarea").fill("待发布的草稿")
        error = form.locator("#moment-selection-error")
        form.locator("[data-moment-media=video]").set_input_files({
            "name": "bad.mp4", "mimeType": "video/mp4", "buffer": b"not-an-mp4",
        })
        error.wait_for()
        self.assertIn("MP4 或 MOV", error.inner_text())
        self.assertNotIn("bad.mp4", error.inner_text())
        self.assertEqual(form.locator("textarea").input_value(), "待发布的草稿")
        self.assertIn("moment-selection-error", form.locator("[data-pick-moment=video]").get_attribute("aria-describedby"))
        photos = form.locator("[data-moment-media=image]")
        photos.set_input_files(self.portrait_fixture())
        preview = form.locator(".moment-compose-preview-item img")
        preview.wait_for()
        url = preview.get_attribute("src")
        self.assertTrue(error.is_hidden())
        photos.set_input_files([self.portrait_fixture()] * 9)
        page.get_by_text("未添加：最多选择 9 张照片", exact=True).wait_for()
        self.assertEqual(preview.count(), 1)
        self.assertEqual(preview.get_attribute("src"), url)
        self.assertTrue(form.evaluate("el=>el.scrollWidth<=el.clientWidth + 1"))
        form.locator("[data-action=remove-moment-attachment]").click()
        self.assertTrue(error.is_hidden())
        self.assertEqual(form.locator("textarea").input_value(), "待发布的草稿")
        self.assertFalse(sent)

    def test_short_keyboard_preserves_quote_editor_and_draft_above_the_fold(self):
        def intercept(r, url):
            if url.path == "/api/agent/status":
                r.fulfill(json={"ok": True, "available": True,
                                "settings": SUGGESTIONS_ON})
                return True
            if url.path.endswith("/assist-status"):
                r.fulfill(json={"ok": True, "assist_status": {
                    "capabilities": {"can_suggest": True, "runner_ready": True},
                }})
                return True
            return False

        p = self.open_page(568, 320, intercept=intercept)
        p.wait_for_function("S.aiAgentChatSuggestionsEnabled")
        p.evaluate("document.documentElement.style.fontSize='200%'")
        p.locator(".conversation-card").first.click()
        field = p.locator("#im-text")
        region = p.locator("[data-chat-agent-assist]")
        region.get_by_role("button", name="生成建议", exact=True).wait_for()
        text = "我们周末去爬山，记得带相机。\n" * 7 + "明天见。"
        field.fill(text)
        # A width-only safe-area change reflows the last line without
        # dispatching an input or a resize on window.
        p.add_style_tag(content=":root{--safe-left:44px;--safe-right:44px;--safe-bottom:21px}")
        p.wait_for_function("""() => {
          const t = document.getElementById('im-text');
          return t.scrollHeight - t.scrollTop - t.clientHeight < 3;
        }""")
        p.locator("#im-log [data-chat-message-bubble]").last.tap()
        # A history response must not close a touch-opened menu while the
        # editor still owns focus. Keep the action out of the text if it fits.
        p.evaluate("""() => {
          refreshChatLog();
          // A late keyboard relayout can move the transcript with no gesture.
          syncChatKeyboardTransition();
          const log = document.getElementById("im-log");
          log.scrollTop = log.scrollHeight - log.clientHeight - 48;
          log.dispatchEvent(new Event("scroll"));
        }""")
        action = p.locator('.chat-message-actions:visible [data-action="quote-chat-message"]')
        action.wait_for()
        self.assertEqual(p.evaluate("document.activeElement.id"), "im-text")
        self.assertTrue(action.evaluate("""e => {
          const row = e.closest(".chat-message-row");
          const bubble = row.querySelector("[data-chat-message-bubble]").getBoundingClientRect();
          const bar = e.parentElement.getBoundingClientRect();
          return bubble.right <= bar.left || bubble.bottom <= bar.top || bubble.top >= bar.bottom;
        }"""))
        action.tap()
        quote = p.get_by_role("button", name="取消引用")
        quote.wait_for()
        field.focus()
        self.visual_viewport(p, 154, 12)
        self.assertTrue(region.is_hidden())
        p.wait_for_function("""() => {
          const t = document.getElementById('im-text');
          const bounds = ['.chat-send-button', '#im-text', '[data-action=cancel-chat-quote]']
            .map(s=>document.querySelector(s).getBoundingClientRect());
          return bounds.every(b=>b.top>=12 && b.bottom<=167 && b.left>=43 && b.right<=525 &&
            b.height>=44 && b.width>=44) &&
            t.scrollHeight-t.clientHeight-t.scrollTop<3 &&
            t.clientHeight>=parseFloat(getComputedStyle(t).lineHeight)-1 &&
            document.getElementById('im-log').clientHeight>=24;
        }""")
        self.assertEqual(field.input_value(), text)
        quote.tap()
        self.assertTrue(quote.is_hidden())
        self.assertEqual(field.input_value(), text)
        self.visual_viewport(p, 320, 0)
        region.get_by_role("button", name="生成建议", exact=True).wait_for()
        self.assertEqual(p.evaluate("document.activeElement.id"), "im-text")
        self.assertEqual(field.input_value(), text)

    def test_private_chat_draft_returns_to_the_same_peer_but_not_to_the_list_preview(self):
        page = self.open_page(390, 844, route="msg")
        card = page.locator(".conversation-card").first
        text = page.locator("#im-text")
        close = page.locator('[data-action="close-conversation"]')
        card.tap()
        text.fill("未发送的私人内容")
        close.tap()
        card.wait_for()
        self.assertIn("有草稿", card.inner_text())
        self.assertIn("有草稿", card.get_attribute("aria-label"))
        self.assertNotIn("私人内容", card.inner_text() + card.get_attribute("aria-label"))
        card.tap()
        self.assertEqual(text.input_value(), "未发送的私人内容")
        text.fill("")
        close.tap()
        card.wait_for()
        self.assertNotIn("有草稿", card.inner_text() + card.get_attribute("aria-label"))

    def test_batch_scope_does_not_expand_when_a_new_unread_conversation_arrives(self):
        page = self.open_page(390, 844, route="msg")
        page.locator(".conversation-card").first.wait_for()
        page.evaluate("""() => {
            Object.assign(S.conversations[0], {unread_count: 1, unread: 1});
            ensureConversationForPeer("88099", {name: "已读的会话"});
            recalculateUnreadTotal();
            refreshMessageConversationRegion({refreshList: true, refreshPane: false});
        }""")
        page.get_by_text("只看未读", exact=True).tap()
        page.locator(".conversation-manage summary").tap()
        page.locator("[data-action=start-conversation-batch]").tap()
        self.assertEqual(page.evaluate("S.conversationBatchPeers"), ["88002"])
        selector = page.locator(".conversation-select-control")
        self.assertGreaterEqual(selector.bounding_box()["width"], 44)
        self.assertGreaterEqual(selector.locator("input").bounding_box()["width"], 24)
        selector.tap(position={"x": 4, "y": 8})
        self.assertTrue(selector.locator("input").is_checked())
        selector.locator("input").tap()
        self.assertFalse(selector.locator("input").is_checked())
        page.evaluate("""() => {
            const newPeer = ensureConversationForPeer("88090", {name: "刚刚收到的会话"});
            Object.assign(newPeer, {unread_count: 1, unread: 1});
            recalculateUnreadTotal();
            refreshMessageConversationRegion({refreshList: true, refreshPane: false});
        }""")
        page.locator("[data-action=toggle-conversation-select-all]").tap()
        self.assertEqual(page.evaluate("Array.from(S.selectedConversationPeers)"), ["88002"])
        self.assertEqual(page.evaluate("S.conversationBatchPeers"), ["88002"])
        self.assertNotIn("刚刚收到的会话", page.locator("#conversation-list").inner_text())

    def test_icon_reactions_keep_names_counts_and_rollback_in_sync(self):
        likes = []

        def intercept(route, url):
            if url.path == "/api/moments/posts":
                route.fulfill(json={"ok": True, "items": [
                    {"id": "201", "author_id": "88002", "nickname": NAME, "content": "周末散步",
                     "like_count": 12, "comment_count": 18},
                    {"id": "202", "author_id": "88003", "content": "仅查看", "comment_forbid": True},
                ]})
            elif url.path == "/api/moments/comments":
                route.fulfill(json={"ok": True, "items": [
                    {"id": "301", "author_id": "88003", "content": "在哪里？", "like_count": 2},
                ]})
            elif url.path in ("/api/social/like-post", "/api/moments/comment-like"):
                likes.append(route)
            else:
                return False
            return True

        page = self.open_page(320, 568, route="moments", intercept=intercept)
        reactions = page.locator(".moment-reactions").first
        like = reactions.locator("[data-action=moment-like]")
        comments = reactions.locator("[data-action=moment-toggle-comments]")
        reactions.get_by_role("button", name="点赞 12", exact=True).wait_for()
        reactions.get_by_role("button", name="评论 18", exact=True).wait_for()
        self.assertEqual(page.get_by_role("button", name="查看评论 0", exact=True).count(), 1)
        self.assertTrue(reactions.locator("button").evaluate_all("""buttons => buttons.every(b => {
          const icon = b.querySelector('svg[aria-hidden=true]');
          return icon?.querySelector('path') && icon.getBoundingClientRect().width >= 18 &&
            b.offsetWidth >= 44 && b.offsetHeight >= 44 && getComputedStyle(b).borderStyle === 'solid';
        })"""))
        like.locator("svg").tap()
        self.wait_for_held(page, likes)
        self.assertEqual(like.get_attribute("aria-pressed"), "true")
        self.assertNotEqual(like.locator("svg").evaluate("s=>getComputedStyle(s).fill"), "none")
        reactions.get_by_role("button", name="点赞 13", exact=True).wait_for()
        likes[0].fulfill(json={"ok": False, "message": "未能点赞"})
        reactions.get_by_role("button", name="点赞 12", exact=True).wait_for()
        self.assertEqual(like.get_attribute("aria-pressed"), "false")
        self.assertEqual(like.locator("svg").evaluate("s=>getComputedStyle(s).fill"), "none")
        comments.press("Enter")
        thread = page.locator(".moment-comment-actions")
        thread.get_by_role("button", name="点赞 2", exact=True).locator("svg").tap()
        self.wait_for_held(page, likes, 2)
        likes[1].fulfill(json={"ok": True})
        thread.get_by_role("button", name="点赞 3", exact=True).wait_for()
        self.assertEqual(comments.get_attribute("aria-expanded"), "true")
        self.assertEqual(like.locator("[data-like-count]").inner_text(), "12")

    def test_comment_reader_can_collapse_while_loading_and_return_to_the_cached_thread(self):
        held = []

        def intercept(route, url):
            if url.path == "/api/moments/posts":
                route.fulfill(json={"ok": True, "has_more": False, "items": [
                    {"id": "201", "author_id": "88002", "nickname": NAME, "content": "夏日出行", "comment_count": 20}
                ]})
            elif url.path == "/api/moments/comments":
                held.append(route)
            else:
                return False
            return True

        page = self.open_page(320, 568, route="moments", intercept=intercept)
        toggle = page.locator("[data-action=moment-toggle-comments]").first
        toggle.tap()
        self.wait_for_held(page, held)
        toggle.tap()
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")
        toggle.tap()
        self.assertEqual(toggle.get_attribute("aria-expanded"), "true")
        page.get_by_text("最新", exact=True).first.click()
        page.wait_for_function('() => S.momentsTab === "最新"')
        held[0].fulfill(json={"ok": True, "items": [
            {"id": str(i), "author_id": "88003", "nickname": "岸边", "content": f"散步路线 {i}"}
            for i in range(501, 521)
        ], "has_more": False})
        self.assertEqual(page.locator("[data-comment-row]").count(), 0)
        page.get_by_text("推荐", exact=True).first.click()
        page.locator('[data-comment-id="501"]').wait_for()
        self.assertEqual(len(held), 1)
        self.assertEqual(page.locator("[data-comment-row]").count(), 20)
        text = page.get_by_role("textbox", name="评论内容")
        send = page.locator(".moment-comment-form button[type=submit]")
        self.assertTrue(send.is_disabled())
        self.assertFalse(text.evaluate("input => input === document.activeElement"))
        self.assertLess(text.bounding_box()["y"], page.locator("[data-comment-row]").first.bounding_box()["y"])
        text.fill("  ")
        self.assertTrue(send.is_disabled())
        short_height = text.bounding_box()["height"]
        text.fill("夏日的傍晚在河边散步。" * 8)
        self.assertTrue(text.evaluate("""el => el.scrollWidth <= el.clientWidth + 1 &&
            el.scrollHeight > el.clientHeight && el.offsetHeight <= parseFloat(getComputedStyle(el).maxHeight) + 1
        """))
        self.assertGreater(text.bounding_box()["height"], short_height)
        text.fill("可以分享路线吗")
        self.assertAlmostEqual(text.bounding_box()["height"], short_height, delta=1)
        self.assertTrue(send.is_enabled())
        toggle.tap()
        self.assertTrue(text.is_hidden())
        toggle.tap()
        self.assertEqual(text.input_value(), "可以分享路线吗")
        self.assertEqual(len(held), 1)

    def test_deleted_comment_does_not_return_in_late_pagination_or_redirect_a_reply(self):
        late = []
        removed = []

        def intercept(route, url):
            if url.path == "/api/moments/posts":
                route.fulfill(json={"ok": True, "items": [
                    {"id": "203", "author_id": "88002", "nickname": NAME, "content": "看晚霞", "comment_count": 4}
                ]})
            elif url.path == "/api/moments/comments":
                if parse_qs(url.query)["page"][0] == "1":
                    route.fulfill(json={"ok": True, "items": [
                        {"id": "301", "author_id": "88001", "is_self": True, "nickname": "我", "content": "桥上见"}
                    ], "has_more": True})
                else:
                    late.append(route)
            elif url.path == "/api/moments/comment-delete":
                removed.append(route.request.post_data_json)
                route.fulfill(json={"ok": True})
            else:
                return False
            return True

        page = self.open_page(route="moments", intercept=intercept)
        page.locator("[data-action=moment-toggle-comments]").tap()
        page.locator("[data-action=moment-comment-reply]").click()
        text = page.get_by_role("textbox", name="评论内容")
        text.fill("周六好")
        page.locator("[data-action=moment-more-comments]").click()
        self.wait_for_held(page, late)
        delete = page.locator("[data-action=moment-comment-delete]")
        delete.click()
        self.assertEqual(removed, [])
        delete.click()
        page.locator('[data-comment-id="301"]').wait_for(state="detached")
        self.assertEqual(removed, [{"comment_id": "301"}])
        late[0].fulfill(json=self.comment_response(2, has_more=False, list=[
            {"id": "301", "author_id": "88001", "nickname": "我", "content": "桥上见"},
            {"id": "302", "main_id": "301", "author_id": "88003", "nickname": "岸边", "content": "几点"},
            {"id": "303", "author_id": "88004", "nickname": "晚风", "content": "想看照片"}
        ]))
        page.locator('[data-comment-id="303"]').wait_for()
        self.assertEqual(page.locator("[data-comment-row]").count(), 1)
        self.assertEqual(text.input_value(), "周六好")
        self.assertIn("原评论已不可用", page.locator("[data-reply-label]").inner_text())

    def test_light_gallery_centers_images_and_keeps_all_controls_available(self):
        page = self.open_page(320, 568, route="moments")
        page.wait_for_selector(".moment-tabs")
        page.evaluate("""() => {
            const url = location.origin + "/static/favicon.svg";
            openMediaGalleryViewer([url, url + "?page=2", url + "?page=3"]);
        }""")
        dialog = page.get_by_role("dialog", name="动态图片", exact=False)
        image = dialog.locator("[data-viewer-image].is-loaded")
        image.wait_for()
        self.assertEqual(dialog.get_by_role("button").count(), 4)
        for w, h in ((320, 568), (844, 390), (1366, 840)):
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_function("""() => {
                const dialog = document.querySelector('#chat-media-viewer');
                const box = dialog.querySelector('.chat-viewer-body').getBoundingClientRect();
                const image = dialog.querySelector('[data-viewer-image]').getBoundingClientRect();
                return Math.abs(image.top+image.bottom-box.top-box.bottom) < 8 &&
                    image.height > 50 && image.height <= box.height && dialog.scrollWidth <= dialog.clientWidth;
            }""")
            self.assertTrue(dialog.get_by_role("button").evaluate_all("""buttons => buttons.every(button => {
                const bounds = button.getBoundingClientRect();
                return bounds.top >= 0 && bounds.bottom <= innerHeight && bounds.height >= 44 &&
                    bounds.width >= 44 && bounds.left >= 0 && bounds.right <= innerWidth &&
                    bounds.height < 52;
            })"""))
        page.keyboard.press("ArrowRight")
        image.wait_for()
        self.assertIn("2 / 3", dialog.locator("[data-viewer-title]").inner_text())
        dialog.get_by_role("button", name="放大").click()
        self.assertTrue(dialog.locator("img.is-zoomed").is_visible())
        dialog.get_by_role("button", name="上一张").click()
        image.wait_for()
        self.assertEqual(dialog.locator("img.is-zoomed").count(), 0)
        self.assertIn("1 / 3", dialog.locator("[data-viewer-title]").inner_text())
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        self.assertEqual(page.locator("#chat-media-viewer img").count(), 0)
        page.evaluate("""() => openChatMediaViewer("image", location.origin + "/static/absent.jpg")""")
        page.locator("[data-viewer-error]").wait_for()
        self.assertTrue(page.locator("[data-action=zoom-viewer-media]").is_disabled())
        self.assertTrue(page.locator(".chat-viewer-pages").is_hidden())

    def test_keyboard_opens_gallery_and_recovers_a_single_photo_after_switching_tabs(self):
        requests = []

        def intercept(route, url):
            if url.path == "/api/test-picture":
                requests.append(url.path)
                if len(requests) == 1:
                    route.fulfill(status=404)
                else:
                    route.fulfill(path=STATIC / "favicon.svg")
            elif url.path == "/api/moments/posts":
                pictures = ["https://xbly.test/api/test-picture"] if parse_qs(url.query).get("tab") == ["推荐"] else []
                route.fulfill(json={"ok": True, "has_more": False, "items": [
                    {"id": "777", "nickname": NAME, "author_id": "88002", "content": "散步", "pictures": pictures}
                ]})
            else:
                return False
            return True

        page = self.open_page(390, 844, route="moments", intercept=intercept)
        page.locator('img[data-media-retry-pending="1"]').wait_for(state="attached")
        page.get_by_text("最新", exact=True).first.tap()
        page.locator(".moment-image-open").wait_for(state="detached")
        page.wait_for_timeout(1060)
        self.assertEqual(len(requests), 1)
        page.get_by_text("推荐", exact=True).first.tap()
        photo = page.locator(".moment-image-open:enabled")
        photo.wait_for()
        self.assertEqual(len(requests), 2)
        self.assertGreaterEqual(photo.bounding_box()["width"], 44)
        photo.press("Enter")
        page.locator("#chat-media-viewer[open]").wait_for()
        page.keyboard.press("Escape")
        page.locator("#chat-media-viewer").wait_for(state="hidden")
        self.assertTrue(photo.evaluate("el => document.activeElement === el"))

    def test_relationship_filters_follow_count_and_removal_of_the_last_matching_row(self):
        removed = []

        def intercept(route, url):
            if url.path in {"/api/social/follows", "/api/social/friends"}:
                route.fulfill(json={"ok": True, "items": [
                    {"user_id": str(i), "nickname": "小周" if i == 100 else "晚风",
                     "city": "杭州西湖" if i == 100 else "杭州"} for i in range(100, 106)
                ]})
            elif url.path == "/api/social/unfollow":
                removed.append(route.request.post_data_json)
                route.fulfill(json={"ok": True})
            else:
                return False
            return True

        page = self.open_page(320, 568, route="social?tab=follows", intercept=intercept)
        query = page.locator("[data-social-filter]")
        query.fill("西湖")
        page.get_by_text("找到 1 人", exact=True).wait_for()
        target = page.locator("[data-action=unfollow-user]:visible")
        target.tap()
        self.assertEqual(target.inner_text(), "确认取关")
        self.assertFalse(removed)
        target.tap()
        page.get_by_text("没有找到匹配的用户", exact=True).wait_for()
        self.assertEqual(removed, [{"uid": "100"}])
        self.assertEqual(query.input_value(), "西湖")
        self.assertEqual(page.locator("[data-social-count]").inner_text(), "找到 0 人")
        query.fill("")
        page.get_by_text("共 5 人", exact=True).wait_for()
        self.assertEqual(page.locator("[data-friend-row]:visible").count(), 5)
        page.get_by_text("通讯录", exact=True).first.tap()
        page.locator("#friend-filter").fill("104")
        page.get_by_text("找到 1 位", exact=True).wait_for()
        self.assertEqual(page.locator("[data-friend-row]:visible .user-card").get_attribute("data-uid"), "104")

    def test_moment_author_context_stays_local_until_an_explicit_friend_request(self):
        visits, requests, posts = [], [], []
        name = "小川<书店>"
        text = "旧书里有一张十年前的车票。"

        def intercept(request, url):
            if url.path == "/api/moments/posts":
                posts.append(url.query)
                request.fulfill(json={"ok": True, "has_more": False, "next_cursor": "", "items": [
                    {"id": "120", "author_id": "88003", "nickname": name,
                     "content": text, "topics": ["旧书"]},
                ]})
                return True
            if url.path == "/api/profile/user":
                request.fulfill(json={"ok": True, "items": [
                    {"uid": "88003", "nickname": name, "signature": "在旧书店工作。"}
                ]})
                return True
            if url.path == "/api/social/visit":
                visits.append(request.request.post_data_json)
            if url.path == "/api/social/add-friend":
                requests.append(request.request.post_data_json)
            return False

        page = self.open_page(320, 568, route="moments", intercept=intercept)
        page.locator(".profile-visit-notice").wait_for()
        page.locator("[data-action=dismiss-visit-hint]").click()
        self.assertFalse(visits)
        page.locator(".moment-author").first.click()
        page.locator(".profile-source-moment").wait_for()
        self.assertEqual(page.locator(".profile-source-moment").inner_text(), text)
        self.assertEqual(page.locator(".profile-source > figcaption").text_content(), "你刚才看到的动态")
        self.assertEqual(len(posts), 1)
        self.assertNotIn("uid", parse_qs(posts[0]))
        page.evaluate("document.documentElement.style.fontSize='125%'")
        action = page.locator(".profile-dialog-actions [data-action=add-friend]")
        self.assertLessEqual(action.evaluate("e => e.getBoundingClientRect().bottom"), 568)
        action.click()
        field = page.locator("#friend-request-message")
        self.assertIn(name, page.locator("#friend-request-title").inner_text())
        self.assertIn("88003", page.locator("#friend-request-peer").inner_text())
        self.assertEqual(page.locator("#friend-request-excerpt").inner_text(), text)
        self.assertEqual(field.input_value(), "")
        self.assertEqual(page.locator("#friend-request-count").inner_text(), "0 / 100")
        field.fill("   ")
        self.assertTrue(page.locator("#friend-request-form [value=send]").is_disabled())
        field.fill("先不发了")
        # A missed touch just inside the sheet is not a click on the backdrop.
        page.touchscreen.tap(3, field.bounding_box()["y"] + 10)
        self.assertTrue(field.is_visible())
        self.assertEqual(field.input_value(), "先不发了")
        page.go_back()
        page.locator("#friend-request-dialog").wait_for(state="hidden")
        self.assertTrue(page.locator("#profile-dialog").is_visible())
        self.assertFalse(requests)
        action.click()
        sheet = page.locator("#friend-request-dialog")
        page.touchscreen.tap(100, sheet.bounding_box()["y"] / 2)
        sheet.wait_for(state="hidden")
        self.assertFalse(requests)
        action.click()
        self.assertEqual(field.input_value(), "")
        field.fill("  那张车票是去哪里的？  ")
        page.locator("#friend-request-form [value=send]").click()
        page.locator(".profile-identity").get_by_text("已申请", exact=True).wait_for()
        self.assertEqual(visits, [{"uid": "88003"}])
        self.assertEqual(requests, [{"uid": "88003", "leave_word": "那张车票是去哪里的？"}])

    def test_public_profile_intro_only_loads_after_a_click_and_stops_on_back(self):
        def intercept(r, url):
            if url.path != "/api/profile/user":
                return False
            r.fulfill(json={"ok": True, "items": [{
                "uid": "88002", "nickname": "小荷", "public_mbti": "ISFP",
                "public_tags": ["旅行", "摄影", "写作", "<b>爱好</b>", "example" * 4],
                "public_intro": {"src": "https://oss.banghua.xin/audio/fixture.mp3", "duration": 18},
            }]})
            return True

        page = self.open_page(320, 568, intercept=intercept)
        page.locator(".conversation-card").first.tap()
        page.locator(".chat-details summary").tap()
        page.locator(".chat-profile").tap()
        profile = page.locator("#profile-dialog")
        profile.get_by_text("ISFP", exact=True).wait_for()
        self.assertEqual(profile.locator(".profile-public-tags li").count(), 5)
        self.assertFalse(profile.locator(".profile-public-tags b").count())
        audio = profile.locator(".profile-public-intro audio")
        self.assertIsNone(audio.get_attribute("src"))
        # Use an inert, media-shaped element. A native <audio src=""> issues
        # its own delayed error even if a stubbed play() resolved successfully.
        audio.evaluate("""real => {
          const state = window.testVoice = {plays:0, stops:0, started:false};
          const fake = document.createElementNS("urn:fixture", "audio");
          Object.defineProperties(fake, {
            src: {set(value) { this.setAttribute("src", value); }},
            hidden: {set(value) { this.toggleAttribute("hidden", value); }}
          });
          fake.hidden = true;
          fake.setAttribute("style", "display:block;height:32px");
          fake.play = () => {
            if (++state.plays === 1) return Promise.reject(new Error("offline"));
            fake.dispatchEvent(new Event("playing"));
            return Promise.resolve();
          };
          fake.addEventListener("playing", () => { state.started = true; });
          fake.pause = () => { state.stops++; };
          fake.focus = () => {};
          fake.load = () => {};
          real.replaceWith(fake);
        }""")
        self.assertTrue(profile.evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
        start = profile.get_by_role("button", name="听语音介绍 · 18 秒")
        start.tap()
        profile.get_by_text("暂时无法播放", exact=False).wait_for()
        start.tap()
        audio.wait_for(state="attached")
        page.wait_for_function("() => window.testVoice.started")
        self.assertIsNone(audio.get_attribute("hidden"))
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        self.assertIsNotNone(audio.get_attribute("src"))
        self.assertEqual(page.evaluate("window.testVoice.plays"), 2)
        self.assertEqual(audio.get_attribute("src"), "https://oss.banghua.xin/audio/fixture.mp3")
        self.assertEqual(profile.locator(".profile-public-intro [role=status]").inner_text(), "")
        page.go_back()
        profile.wait_for(state="hidden")
        self.assertEqual(page.evaluate("window.testVoice.stops"), 1)
        self.assertIsNone(audio.get_attribute("src"))

    def test_native_voice_intro_load_error_restores_the_play_button(self):
        page = self.open_page()
        page.locator(".conversation-card").first.wait_for()
        page.evaluate("""() => {
          const dialog = document.createElement("div");
          dialog.id = "test-intro";
          dialog.innerHTML = '<div class="profile-public-intro"><button data-src="invalid">播放</button>' +
              '<audio hidden></audio><span role="status"></span></div>';
          document.body.append(dialog);
          const audio = dialog.querySelector("audio");
          audio.addEventListener("error", e => { window.realMediaError = e.isTrusted; });
          Object.defineProperty(audio, "src", {set() { this.setAttribute("src", ""); }});
          audio.play = async () => {};
          playProfileIntro(dialog.querySelector("button"));
        }""")
        page.wait_for_function("() => window.realMediaError")
        dialog = page.locator("#test-intro")
        dialog.get_by_text("暂时无法播放", exact=False).wait_for()
        self.assertTrue(dialog.get_by_role("button", name="播放").is_visible())
        self.assertIsNone(dialog.locator("audio").get_attribute("src"))

    def test_public_album_preview_returns_to_the_same_profile_without_duplicate_visit(self):
        requests = []

        def intercept(r, url):
            if url.path == "/api/profile/user":
                requests.append(url.path)
                r.fulfill(json={"ok": True, "items": [{
                    "uid": "88002", "nickname": "小荷",
                    "public_photos": ["https://xbly.test/static/riverside.svg?item=" + str(i) for i in range(9)],
                }]})
                return True
            if url.path == "/api/social/visit":
                requests.append(url.path)
            return False

        page = self.open_page(320, 568, intercept=intercept)
        page.locator(".conversation-card").first.tap()
        page.locator(".chat-details summary").tap()
        page.locator(".chat-profile").tap()
        profile = page.locator("#profile-dialog")
        gallery = profile.get_by_role("group", name="公开相册")
        gallery.wait_for()
        self.assertEqual(gallery.locator("button").count(), 9)
        self.assertTrue(profile.evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
        gallery.locator("button").nth(2).focus()
        page.keyboard.press("Tab")
        self.assertTrue(gallery.locator("button").nth(3).evaluate("""b => {
          const r=b.getBoundingClientRect(), rail=b.parentElement.getBoundingClientRect();
          return b === document.activeElement && r.left >= rail.left-1 && r.right <= rail.right+1;
        }"""))
        gallery.get_by_role("button", name="查看相册照片 2").tap()
        viewer = page.locator("#chat-media-viewer")
        viewer.wait_for()
        self.assertEqual(page.evaluate("activeMediaGallery.index"), 1)
        page.keyboard.press("ArrowRight")
        self.assertEqual(page.evaluate("activeMediaGallery.index"), 2)
        page.go_back()
        viewer.wait_for(state="hidden")
        self.assertTrue(profile.is_visible())
        self.assertEqual(requests, ["/api/profile/user", "/api/social/visit"])

    def test_landscape_profile_shows_identity_before_contact_actions_and_respects_insets(self):
        def intercept(route, url):
            if url.path != "/api/profile/user":
                return False
            route.fulfill(json={"ok": True, "items": [{
                "uid": "88002", "nickname": "小舟", "avatar": "https://xbly.test/static/profile-bay.svg",
                "sex": "女", "age": 22, "signature": "周末一起去看海。",
            }]})
            return True

        page = self.open_page(568, 320, intercept=intercept)
        page.locator(".conversation-card").first.click()
        page.add_style_tag(content="""
            :root {font-size:200%; --safe-left:44px; --safe-right:44px; --safe-bottom:21px}
        """)
        page.locator(".chat-details summary").click()
        page.locator(".chat-profile").click()
        profile = page.locator("#profile-dialog[open]")
        name = profile.get_by_role("heading", name="小舟")
        name.wait_for()
        profile.locator(".profile-portrait [data-action=profile-photo]").wait_for()
        self.assertTrue(name.evaluate("""heading => {
          const box = e => e.getBoundingClientRect();
          const scroller = document.getElementById("profile-dialog-body");
          return scroller.scrollTop === 0 && scroller.scrollWidth <= scroller.clientWidth &&
            box(heading).top >= box(document.querySelector(".profile-dialog-bar")).bottom &&
            box(heading).bottom <= box(document.getElementById("profile-actions")).top;
        }"""))

        def assert_accessible(selector, count):
            buttons = profile.locator(selector)
            self.assertEqual(buttons.count(), count)
            self.assertTrue(buttons.evaluate_all("""items => items.every(button => {
              const r = button.getBoundingClientRect();
              return r.left >= 43 && r.right <= 525 && r.top >= 0 && r.bottom <= 300 &&
                r.width >= 44 && r.height >= 44 &&
                button.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2));
            })"""))

        assert_accessible("#close-profile, .profile-options summary, .profile-portrait button, "
                          ".profile-relations button, #profile-actions button", 6)
        profile.locator(".profile-options summary").tap()
        assert_accessible(".profile-options .profile-report", 1)
        page.keyboard.press("Escape")
        self.assertTrue(profile.is_visible())
        self.assertTrue(profile.locator(".profile-report").is_hidden())
        profile.locator("#profile-actions [data-action=add-friend]").tap()
        page.locator("#friend-request-message").wait_for()
        self.assertTrue(page.locator("#friend-request-dialog").evaluate("""dialog => {
          const bounds = dialog.getBoundingClientRect();
          const controls = dialog.querySelectorAll("h2, textarea, #friend-request-uid, button");
          return dialog.scrollWidth <= dialog.clientWidth && [...controls].every(e => {
            const r = e.getBoundingClientRect();
            return r.left >= 43 && r.right <= 525 && r.top >= bounds.top && r.bottom <= 300;
          });
        }"""))

    def test_profile_photo_requires_a_loaded_image_and_menu_targets_the_visible_person(self):
        profile = {"uid": "88002", "nickname": NAME, "avatar": "https://xbly.test/missing.svg"}

        def intercept(route, url):
            if url.path == "/api/profile/user":
                route.fulfill(json={"ok": True, "items": [profile]})
                return True
            return False

        page = self.open_page(375, 720, intercept=intercept, init_script="""
            Object.defineProperty(navigator, "clipboard", { configurable: true,
                value: {writeText: async text => { window.copied = text; }} });
        """)
        page.locator(".conversation-card").first.click()
        page.locator(".chat-details summary").click()
        page.locator(".chat-profile").click()
        placeholder = page.locator(".profile-portrait .avatar-empty")
        placeholder.wait_for()
        self.assertIn("avatar-default.svg", placeholder.evaluate("el => getComputedStyle(el).backgroundImage"))
        self.assertEqual(placeholder.text_content(), "")
        zoom = page.locator(".profile-portrait [data-action=profile-photo]")
        self.assertTrue(zoom.is_hidden())

        more = page.locator("#profile-tools summary")
        report = page.locator("[data-action=profile-report]")
        self.assertTrue(report.is_hidden())
        more.press("Enter")
        report.wait_for()
        page.keyboard.press("Escape")
        self.assertTrue(report.is_hidden())
        self.assertTrue(more.evaluate("el => el === document.activeElement"))
        more.click()
        page.locator("[data-action=profile-copy-id]").click()
        page.wait_for_function("window.copied === '88002'")
        more.click()
        report.click()
        form = page.locator("#relationship-dialog[open] form[data-form=social-report]")
        self.assertEqual(form.get_attribute("data-target-id"), "88002")
        self.assertTrue(page.locator("#profile-dialog").is_visible())
        page.locator("#relationship-dialog [data-action=relationship-close]").click()
        form.wait_for(state="hidden")
        page.wait_for_function("document.activeElement === document.querySelector('.profile-options summary')")
        self.assertTrue(more.evaluate("el => el === document.activeElement"))
        page.go_back()
        page.locator("#profile-dialog").wait_for(state="hidden")

        profile["avatar_fallback"] = "https://xbly.test/static/favicon.svg?backup"
        page.locator(".chat-details summary").click()
        page.locator(".chat-profile").click()
        zoom.wait_for()
        zoom.press("Enter")
        viewer = page.locator("#chat-media-viewer[open]")
        viewer.locator("img").first.wait_for()
        self.assertEqual(viewer.locator("img").first.get_attribute("src"), profile["avatar_fallback"])
        page.keyboard.press("Escape")
        viewer.wait_for(state="hidden")
        self.assertTrue(zoom.evaluate("el => el === document.activeElement"))

    def test_profile_posts_scroll_between_header_and_contact_actions_without_reloading(self):
        reads = []

        def intercept(route, url):
            if url.path != "/api/moments/posts":
                return False
            reads.append(parse_qs(url.query))
            route.fulfill(json={"ok": True, "feed_type": "user", "target_uid": "88002", "has_more": False,
                                "items": [{"id": str(i), "author_id": "88002", "content": f"沿河散步 {i}"}
                                          for i in range(300, 308)]})
            return True

        page = self.open_page(320, 568, intercept=intercept)
        page.locator(".conversation-card").first.click()
        page.locator(".chat-details summary").click()
        page.locator(".chat-profile").click()
        toggle = page.get_by_role("button", name="查看个人动态")
        toggle.wait_for()
        self.assertFalse(reads)
        toggle.click()
        page.locator("#profile-dialog.profile-scrolled").wait_for()
        self.assertEqual(page.locator(".profile-scroll-name").text_content(), NAME)
        collapse = page.get_by_role("button", name="收起个人动态")
        header = page.locator(".profile-dialog-bar")
        self.assertGreaterEqual(collapse.bounding_box()["y"], header.bounding_box()["y"] + header.bounding_box()["height"] - 1)
        collapse.click()
        page.locator("#profile-moment-feed").wait_for(state="hidden")
        toggle.click()
        last = page.locator("#profile-moment-feed .moment-card").last
        last.scroll_into_view_if_needed()
        self.assertTrue(page.locator("#close-profile").evaluate("el => el.getBoundingClientRect().top >= 0"))
        footer = page.locator("#profile-actions").bounding_box()
        self.assertAlmostEqual(footer["y"] + footer["height"], 568, delta=2)
        self.assertLessEqual(last.bounding_box()["y"] + last.bounding_box()["height"], footer["y"] + 1)
        self.assertEqual(reads, [{"uid": ["88002"], "page": ["1"]}])

    def test_last_post_menu_fits_between_sticky_tabs_and_navigation(self):
        def intercept(route, url):
            if url.path != "/api/moments/posts":
                return False
            route.fulfill(json={"ok": True, "has_more": False, "items": [
                {"id": str(i), "author_id": "88001", "nickname": "云舒", "is_self": True, "content": "周末散步"}
                for i in range(100, 108)
            ]})
            return True

        page = self.open_page(320, 568, route="moments", intercept=intercept)
        more = page.locator("#moment-feed .moment-menu summary").last
        more.wait_for()
        page.evaluate("scrollTo(0, document.body.scrollHeight)")
        more.tap()
        panel = page.locator(".moment-menu[open] .moment-menu-panel")
        panel.wait_for()
        page.wait_for_function("""() => {
            const menu = document.querySelector('.moment-menu[open] .moment-menu-panel').getBoundingClientRect();
            const tabs = document.querySelector('.moment-tabs').getBoundingClientRect();
            const nav = document.getElementById('bottom-nav').getBoundingClientRect();
            return menu.top >= tabs.bottom && menu.bottom <= nav.top && menu.height > 120;
        }""")
        # Scroll the menu itself, not the whole feed. Do not activate the action.
        position = page.evaluate("scrollY")
        last_action = panel.locator('[data-action=moment-delete]')
        last_action.focus()
        self.assertTrue(last_action.evaluate("""el => {
            const r = el.getBoundingClientRect();
            return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) === el;
        }"""))
        self.assertEqual(page.evaluate("scrollY"), position)
        page.keyboard.press("Escape")
        self.assertTrue(more.evaluate("el => el === document.activeElement"))

    def test_post_text_photos_and_actions_share_a_reading_edge(self):
        def intercept(route, url):
            if url.path != "/api/moments/posts":
                return False
            route.fulfill(json={"ok": True, "items": [
                {"id": "101", "author_id": "88002", "nickname": NAME, "content": "沿河散步",
                 "topics": ["周末"], "pictures": ["https://xbly.test/static/favicon.svg"]},
            ]})
            return True

        for width in (390, 1280):
            with self.subTest(width=width):
                page = self.open_page(width, 844, route="moments", mobile=width < 960, intercept=intercept)
                card = page.locator("#moment-feed .moment-card").first
                card.locator(".moment-image-open:enabled").wait_for()
                anchor = ".avatar" if width == 390 else "strong"
                left = card.locator(".moment-author " + anchor).bounding_box()["x"]
                for selector in (".moment-content", ".moment-media-grid", ".moment-actions"):
                    self.assertAlmostEqual(card.locator(selector).bounding_box()["x"], left, delta=2)
                if width == 390:
                    self.assertGreaterEqual(card.locator(".moment-media-grid").bounding_box()["width"], 350)
                card.get_by_role("button", name="话题 周末").wait_for()

    def test_profile_shows_relationships_as_text_and_only_offers_available_actions(self):
        profile = {"uid": "88002", "nickname": "晚风和纸鸢"}

        def intercept(request, url):
            if url.path == "/api/profile/user":
                request.fulfill(json={"ok": True, "items": [profile]})
                return True
            return False

        page = self.open_page(320, 700, intercept=intercept)
        page.locator(".conversation-card").first.click()

        def open_profile():
            page.locator(".chat-details summary").click()
            page.locator(".chat-profile").click()
            page.locator(".profile-identity").wait_for()

        open_profile()
        actions = page.locator(".profile-dialog-actions")
        friend = actions.locator("[data-action=add-friend]")
        chat = actions.locator("[data-action=open-chat]")
        follow = page.locator(".profile-relations [data-action=follow-user]")
        self.assertTrue(actions.evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.assertLess(follow.bounding_box()["y"], friend.bounding_box()["y"])
        self.assertAlmostEqual(friend.bounding_box()["y"], chat.bounding_box()["y"], delta=2)
        self.assertGreaterEqual(follow.bounding_box()["height"], 44)
        friend.click()
        self.assertIn(profile["nickname"], page.locator("#friend-request-title").inner_text())
        self.assertTrue(page.locator("#friend-request-context").is_hidden())
        self.assertTrue(page.locator("#friend-request-form button[type=submit]").is_disabled())
        page.locator("#friend-request-message").fill("你好，想认识你。")
        page.locator("#friend-request-form button[type=submit]").click()
        page.locator(".profile-identity").get_by_text("已申请").wait_for()
        self.assertEqual(friend.count(), 0)
        follow.click()
        page.locator(".profile-identity").get_by_text("已关注").wait_for()
        self.assertEqual(follow.count(), 0)
        page.locator("#close-profile").click()

        profile["is_follower"] = True
        open_profile()
        self.assertIn("已申请", page.locator(".profile-identity").inner_text())
        self.assertIn("已关注", page.locator(".profile-identity").inner_text())
        self.assertEqual(follow.count(), 0)
        self.assertEqual(actions.locator("[disabled], [data-action=add-friend], [data-action=follow-user]").count(), 0)
        page.locator("#close-profile").click()
        profile["is_friend"] = True
        open_profile()
        self.assertIn("已是好友", page.locator(".profile-identity").inner_text())
        self.assertNotIn("已申请", page.locator(".profile-identity").inner_text())

    def test_quick_media_reopen_keeps_the_new_image_and_each_back_step(self):
        page = self.open_page(320, 568, route="moments")
        page.wait_for_selector(".moment-tabs")
        page.evaluate("() => openProfile('88002')")
        page.locator(".profile-identity").wait_for()
        # The next view opens before the asynchronous popstate from the first close.
        page.evaluate("""() => {
            openMediaGalleryViewer([location.origin + '/static/favicon.svg']);
            closeChatMediaViewer();
            openChatMediaViewer('image', location.origin + '/static/absent.jpg');
        }""")
        page.locator("[data-viewer-error]").wait_for()
        page.wait_for_function("() => !pendingLayerReturns.length && history.state?.bbwLayer === screenLayers.at(-1)?.id")
        viewer = page.locator("#chat-media-viewer")
        self.assertTrue(viewer.is_visible())
        page.go_back()
        viewer.wait_for(state="hidden")
        self.assertTrue(page.locator("#profile-dialog").is_visible())
        self.assertEqual(page.evaluate("screenLayers.map(l => l.name)"), ["profile"])

        # Closing both layers and opening a fresh image must not leave a ghost profile.
        page.evaluate("""() => {
            const url = location.origin + '/static/favicon.svg';
            openMediaGalleryViewer([url]);
            closeChatMediaViewer();
            closeProfileDialog();
            openMediaGalleryViewer([url]);
        }""")
        page.wait_for_function("() => !pendingLayerReturns.length && history.state?.bbwLayer === screenLayers.at(-1)?.id")
        viewer.locator("img.is-loaded").wait_for()
        page.go_back()
        viewer.wait_for(state="hidden")
        self.assertTrue(page.locator("#profile-dialog").is_hidden())
        self.assertEqual(page.evaluate("screenLayers.length"), 0)
        self.assertEqual(page.evaluate("location.hash"), "#/moments")

    def test_switching_sections_during_a_close_keeps_only_the_last_destination(self):
        page = self.open_page(375, 764, route="moments")
        page.wait_for_selector(".moment-tabs")
        page.evaluate("""() => {
            openMediaGalleryViewer([location.origin + '/static/favicon.svg']);
            closeChatMediaViewer();
            go('me');
            go('nearby');
        }""")
        page.wait_for_function("() => location.hash === '#/nearby' && S.route === 'nearby' && !pendingLayerReturns.length")
        self.assertTrue(page.locator("#chat-media-viewer").is_hidden())
        page.go_back()
        page.wait_for_function("() => location.hash === '#/moments' && S.route === 'moments'")
        self.assertEqual(page.evaluate("screenLayers.length"), 0)

    def test_contact_dots_are_independent_and_reading_does_not_decide_a_request(self):
        notices = {"apply": {"revision": 81, "unread": True}, "visitors": {"revision": 61, "unread": True}}
        checks, reads = [], []

        def intercept(r, url):
            if url.path == "/api/social/notifications":
                if r.request.method == "GET":
                    checks.append(r)
                    return True
                body = r.request.post_data_json
                reads.append(body)
                kind = body["kind"]
                notices[kind] = {"revision": body["revision"] + 1, "unread": False}
                r.fulfill(json={"ok": True, kind: notices[kind]})
            elif url.path == "/api/social/friend-apply":
                incoming = {"id": "81", "apply_id": "36", "direction": "incoming",
                            "status": "pending", "nickname": "小川"}
                r.fulfill(json={"ok": True, "count": 1, "items": [incoming], "notice": notices["apply"]})
            elif url.path == "/api/social/visitors":
                r.fulfill(json={"ok": True, "items": [{"id": "81"}], "total": 1, "notice": notices["visitors"]})
            elif url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": {"uid": "88001", "nickname": "测试窗口"}})
            else:
                return False
            return True

        page = self.open_page(320, 720, intercept=intercept)
        contacts = page.locator(".pane-head-actions [data-action=open-contacts]")
        contacts.wait_for()
        self.wait_for_held(page, checks)
        before = contacts.bounding_box()
        unread = page.evaluate("S.unreadTotal")
        checks[0].fulfill(json={"ok": True, **notices})
        page.locator("body.has-new-applications.has-new-visitors").wait_for()
        self.assertEqual(contacts.bounding_box(), before)
        self.assertEqual(page.evaluate("S.unreadTotal"), unread)
        colors = """el => ['::before','::after'].map(p => {
          const style = getComputedStyle(el, p);
          return style.content === 'none' ? null : style.backgroundColor;
        })"""
        red, orange = contacts.evaluate(colors)
        self.assertTrue(red and orange and red != orange)
        mine = page.locator("#bottom-nav [data-route=me]")
        self.assertEqual(mine.evaluate(colors), [None, orange])
        contacts.tap()
        page.locator(".application-count").wait_for()
        apply = page.locator('[data-action=social-tab][data-tab=apply]')
        self.assertEqual(apply.evaluate(colors), [red, None])
        self.assertEqual(page.locator('[data-tab=visitors]').evaluate(colors), [None, orange])
        self.assertEqual(reads, [])
        apply.tap()
        page.locator("body.has-new-visitors:not(.has-new-applications)").wait_for()
        self.assertEqual(page.locator(".application-count").inner_text(), "1")
        self.assertTrue(page.locator('[data-action=reject-friend]').is_visible())
        page.locator("[data-action=mine-return]").tap()
        contacts.wait_for()
        self.assertEqual(contacts.evaluate(colors), [None, orange])
        mine.tap()
        who = page.locator('[data-visitor-tab=seen_me]')
        who.wait_for()
        self.assertEqual(who.evaluate(colors), [None, orange])
        self.assertEqual(reads, [{"kind": "apply", "revision": 81}])
        who.tap()
        page.locator("body:not(.has-new-applications):not(.has-new-visitors)").wait_for()
        self.assertEqual(reads, [{"kind": "apply", "revision": 81}, {"kind": "visitors", "revision": 61}])
        self.assertEqual(mine.evaluate(colors), [None, None])

    def test_visitors_require_a_visible_current_page_not_a_stale_response_or_failed_fetch(self):
        incoming, reads = [], []
        notice = {"revision": 10, "unread": True}

        def intercept(r, url):
            if url.path == "/api/social/notifications":
                if r.request.method == "PUT":
                    reads.append(r)
                    return True
                r.fulfill(json={"ok": True, "visitors": notice})
            elif url.path == "/api/social/visitors":
                if parse_qs(url.query)["type"] == ["seen_me"]:
                    incoming.append(r)
                    return True
                r.fulfill(json={"ok": True, "items": [], "total": 0})
            else:
                return False
            return True

        page = self.open_page(1366, 820, mobile=False, route="social?tab=visitors&view=seen_by_me",
                              intercept=intercept)
        page.locator("body.has-new-visitors [data-visitor-type=seen_by_me]").wait_for()
        self.assertEqual(reads, [])
        page.locator('[data-action=visitor-tab][data-tab=seen_me]').click()
        self.wait_for_held(page, incoming)
        incoming[0].fulfill(status=503, json={"ok": False, "error": "访客加载失败"})
        page.get_by_text("访客加载失败").first.wait_for()
        parent = page.locator("body.has-new-visitors [data-action=social-tab][data-tab=visitors]")
        parent.click()
        self.wait_for_held(page, incoming, 2)
        rows = {"ok": True, "items": [{"id": "82", "nickname": "访客"}], "total": 1}
        incoming[1].fulfill(json={**rows, "notice": {"revision": 9, "unread": True}})
        page.locator("[data-visitor-type=seen_me]").wait_for()
        self.assertEqual(reads, [])
        parent.click()
        self.wait_for_held(page, incoming, 3)
        incoming[2].fulfill(json={**rows, "notice": notice})
        self.wait_for_held(page, reads)
        self.assertEqual(reads[0].request.post_data_json, {"kind": "visitors", "revision": 10})
        notice["revision"] = 12
        page.evaluate("() => { S.socialNoticesCheckedAt = 0; return refreshSocialNotices(); }")
        reads[0].fulfill(json={"ok": True, "visitors": {"unread": False, "revision": 11}})
        parent.click()
        self.wait_for_held(page, incoming, 4)
        self.assertEqual(len(reads), 1)
        incoming[3].fulfill(json={**rows, "notice": notice})
        self.wait_for_held(page, reads, 2)
        self.assertEqual(reads[1].request.post_data_json, {"kind": "visitors", "revision": 12})
        reads[1].fulfill(json={"ok": True, "visitors": {"unread": False, "revision": 13}})
        page.locator("body:not(.has-new-visitors)").wait_for()

    def test_new_application_while_viewing_outgoing_waits_for_incoming_to_reload(self):
        notice = {"revision": 1, "unread": False}
        held, reads = [], []

        def intercept(r, url):
            if url.path == "/api/social/notifications":
                if r.request.method == "PUT":
                    reads.append(r.request.post_data_json)
                    notice.update(revision=3, unread=False)
                r.fulfill(json={"ok": True, "apply": notice})
            elif url.path == "/api/social/friend-apply":
                if notice["unread"]:
                    held.append(r)
                    return True
                r.fulfill(json={"ok": True, "items": [], "notice": notice})
            else:
                return False
            return True

        page = self.open_page(390, 720, route="social?tab=apply", intercept=intercept)
        page.get_by_role("tab", name="已发出").tap()
        notice.update(revision=2, unread=True)
        page.evaluate("() => { S.socialNoticesCheckedAt = 0; return refreshSocialNotices(); }")
        page.locator("body.has-new-applications").wait_for()
        page.get_by_role("tab", name="收到的").tap()
        self.wait_for_held(page, held)
        self.assertEqual(reads, [])
        held[0].fulfill(json={"ok": True, "notice": notice, "items": [
            {"id": "81", "apply_id": "61", "direction": "incoming", "status": "pending"},
        ]})
        page.locator("body:not(.has-new-applications) .application-count").wait_for()
        self.assertEqual(reads, [{"kind": "apply", "revision": 2}])

    def test_visible_relationship_counts_follow_new_notices_without_marking_them_read(self):
        state = {"visitors": {"revision": 5, "unread": False}, "apply": {"revision": 8, "unread": False}}
        methods = []

        def intercept(r, url):
            if url.path == "/api/profile/me":
                r.fulfill(json={"ok": True, "user": {"uid": "88001", "nickname": "测试窗口"}})
            elif url.path == "/api/social/notifications":
                methods.append(r.request.method)
                r.fulfill(json={"ok": True, **state})
            elif url.path in ("/api/social/visitors", "/api/social/friend-apply"):
                kind = "visitors" if url.path.endswith("/visitors") else "apply"
                count = int(state[kind]["unread"])
                r.fulfill(json={"ok": True, "count": count, "total": count, "notice": state[kind]})
            elif url.path.startswith("/api/social/"):
                r.fulfill(json={"ok": True, "count": 0, "items": []})
            else:
                return False
            return True

        page = self.open_page(390, 740, route="me", intercept=intercept)
        page.wait_for_function("() => S.meStatsAt > 0 && !S.socialNoticesRequest")
        stat = page.locator("[data-me-stat=visitors]")
        self.assertEqual(stat.inner_text(), "0")
        poll = "() => { S.socialNoticesCheckedAt = 0; return refreshSocialNotices(); }"
        state["visitors"].update(revision=6, unread=True)
        page.evaluate(poll)
        page.locator("body.has-new-visitors [data-me-stat=visitors]").get_by_text("1", exact=True).wait_for()
        page.locator('[data-action=social-open-tab][data-tab=friends]').tap()
        page.wait_for_function("() => S.route === 'social' && S.friendSummary?.count === 0")
        primary = page.locator("[data-empty-contacts] .btn.primary")
        primary.wait_for()
        self.assertTrue(page.locator("[data-empty-contacts] [data-route=moments]").is_visible())
        self.assertEqual(primary.get_attribute("data-route"), "nearby")
        state["apply"].update(revision=9, unread=True)
        page.evaluate(poll)
        page.locator("body.has-new-visitors.has-new-applications .application-count").wait_for()
        self.assertEqual(page.locator(".application-count").inner_text(), "1")
        self.assertTrue(page.locator("[data-empty-contacts] [data-tab=apply]").is_visible())
        self.assertTrue(page.locator("[data-empty-contacts] [data-route=moments]").is_hidden())
        self.assertEqual(primary.get_attribute("data-route"), "nearby")
        self.assertEqual(set(methods), {"GET"})

    def test_incoming_report_does_not_visit_accept_or_reject_and_uses_the_peer_not_application_id(self):
        records = [
            {"id": "13", "apply_id": "93", "direction": "outgoing", "status": "pending"},
            {"id": "11", "apply_id": "91", "direction": "incoming", "status": "pending",
             "nickname": "小川", "leave_words": "原留言不要自动附加"},
            {"id": "12", "apply_id": "92", "direction": "incoming", "status": "accepted"},
        ]
        writes = []

        def intercept(r, url):
            if url.path == "/api/social/friend-apply":
                r.fulfill(json={"ok": True, "items": records, "pending_incoming_count": 1})
            elif url.path.startswith("/api/social/") and r.request.method == "POST":
                writes.append((url.path, r.request.post_data_json))
                r.fulfill(json={"ok": True, "outcome": "submitted"})
            else:
                return False
            return True

        p = self.open_page(320, 568, route="social?tab=apply", intercept=intercept)
        report = p.locator('[data-action="application-report"]')
        report.wait_for()
        self.assertEqual(report.count(), 1)
        for font in (16, 24):
            p.evaluate("size => document.documentElement.style.fontSize = size + 'px'", font)
            self.assertTrue(report.evaluate("""el => {
              const group = el.closest('.card-actions');
              const buttons = Array.from(group.querySelectorAll('button'));
              return group.scrollWidth <= group.clientWidth + 1 && buttons.length === 4 &&
                buttons.every(b => b.scrollWidth <= b.clientWidth + 1 && b.offsetHeight >= 44);
            }"""))
        report.tap()
        form = p.locator('[data-form="social-report"]')
        form.get_by_text("小川", exact=True).wait_for()
        self.assertFalse(writes)
        self.assertTrue(form.locator(".report-evidence").is_visible())
        self.assertTrue(form.locator("#report-scene").is_hidden())
        form.locator("#report-category").select_option("垃圾广告")
        form.locator("[type=submit]").tap()
        form.wait_for(state="hidden")
        self.assertTrue(p.locator('[data-action="agree-friend"]').is_enabled())
        self.assertTrue(p.locator('[data-action="reject-friend"]').is_enabled())
        self.assertEqual(writes, [("/api/social/report", {"type": "user", "itemid": "11", "scene": "好友申请",
                                                          "category": "垃圾广告", "reason": ""})])

    def test_application_review_decline_cancel_and_accept_are_distinct(self):
        pending = [
            {"id": "11", "apply_id": "91", "direction": "incoming", "status": "pending",
             "nickname": "小川", "leave_words": "你好，认识一下", "source_page": "2"},
            {"id": "12", "apply_id": "92", "direction": "incoming", "status": "pending",
             "nickname": "阿云", "leave_words": "你好"},
        ]
        records = [
            {"id": "13", "apply_id": "93", "direction": "outgoing", "status": "pending",
             "nickname": "发出的申请"},
            {"id": "14", "apply_id": "94", "direction": "incoming", "status": "accepted",
             "nickname": "已同意的申请"},
            {"id": "15", "apply_id": "95", "direction": "incoming", "status": "rejected",
             "nickname": "已拒绝的申请"},
        ]
        held = []

        def intercept(r, url):
            if url.path == "/api/social/friend-apply":
                r.fulfill(json={"ok": True, "items": records + pending,
                                "pending_incoming_count": len(pending)})
                return True
            if url.path.startswith("/api/social/") and r.request.method == "POST":
                held.append(r)
                return True

        page = self.open_page(390, 675, route="social?tab=apply", intercept=intercept)
        page.locator(".application-count").get_by_text("2", exact=True).wait_for()
        # This fixture's startup policy is static. Exercise the delayed variant separately below.
        page.wait_for_function("S.messagePolicyReady && !S.messagePolicyRefreshPromise")
        self.assertFalse(page.evaluate("S.privateMessagePeers.has('12')"))
        self.assertEqual(page.locator('[data-action="agree-friend"]').count(), 2)
        self.assertEqual(page.locator('[data-action="reject-friend"]').count(), 2)
        self.assertIn("小川", page.locator(".friend-application-card").first.inner_text())
        page.get_by_role("tab", name="已发出").tap()
        page.get_by_text("发出的申请", exact=True).wait_for()
        self.assertEqual(page.locator('[data-action="reject-friend"]:visible').count(), 0)
        page.get_by_role("tab", name="收到的").tap()
        reject = page.locator('[data-action="reject-friend"][data-id="91"]')
        dialog = page.locator("#friend-decision-dialog")
        reject.tap()
        dialog.wait_for()
        self.assertIn("小川", dialog.inner_text())
        dialog.get_by_role("button", name="取消").tap()
        page.wait_for_function("!pendingLayerReturns.length && !screenLayers.length")
        reject.tap()
        page.go_back()
        dialog.wait_for(state="hidden")
        self.assertEqual(held, [])
        self.assertTrue(reject.is_enabled())
        reject.tap()
        dialog.get_by_role("button", name="确认拒绝").tap()
        self.wait_for_held(page, held)
        request = held[0].request
        self.assertEqual(urlsplit(request.url).path, "/api/social/reject-friend")
        self.assertEqual(request.post_data_json, {"uid": "11", "apply_id": "91", "page": "2"})
        self.assertTrue(reject.is_disabled())
        agree = page.locator('[data-action="agree-friend"][data-id="91"]')
        self.assertTrue(agree.is_disabled())
        agree.evaluate("button => button.click()")
        pending.pop(0)
        held[0].fulfill(json={"ok": True, "verified": True, "application_removed": True,
                              "application_status": "rejected"})
        reject.wait_for(state="detached")
        self.assertEqual(page.locator(".application-count").inner_text(), "1")
        self.assertFalse(page.evaluate("S.privateMessagePeers.has('11')"))
        page.locator('[data-action="agree-friend"][data-id="92"]').tap()
        self.wait_for_held(page, held, 2)
        self.assertEqual(urlsplit(held[1].request.url).path, "/api/social/agree-friend")
        self.assertEqual(held[1].request.post_data_json["uid"], "12")
        held[1].fulfill(json={"ok": True, "verified": True, "application_status": "accepted"})
        page.locator('[data-friend-application-key="92"] .friend-application-status--accepted').wait_for()
        self.assertTrue(page.evaluate("S.privateMessagePeers.has('12')"))
        self.assertEqual(page.locator(".application-count, [data-action=reject-friend]").count(), 0)
        self.assertEqual(len(held), 2)

    def test_accepted_friend_rechecks_a_stale_policy_but_respects_the_new_response(self):
        policies = []
        decisions = []

        def intercept(route, url):
            if url.path == "/api/social/friend-apply":
                route.fulfill(json={"ok": True, "pending_incoming_count": 1, "items": [
                    {"id": "12", "apply_id": "92", "direction": "incoming",
                     "status": "pending", "nickname": "阿云"},
                ]})
            elif url.path == "/api/social/agree-friend":
                decisions.append(route.request.post_data_json)
                route.fulfill(json={"ok": True, "verified": True, "application_status": "accepted"})
            elif url.path == "/api/im/message-policy":
                policies.append(route)
            else:
                return False
            return True

        for allowed in (True, False):
            with self.subTest(allowed=allowed):
                policies.clear()
                decisions.clear()
                page = self.open_page(390, 675, route="social?tab=apply", intercept=intercept)
                self.wait_for_held(page, policies)
                page.locator('[data-action="agree-friend"][data-id="92"]').tap()
                page.locator(".friend-application-status--accepted").wait_for()
                self.assertFalse(page.evaluate("canStartPrivateChat('12')"))
                policies[0].fulfill(json={"ok": True, "allowed_peers": [], "blocked_peers": []})
                self.wait_for_held(page, policies, 2)
                self.assertFalse(page.evaluate("canStartPrivateChat('12')"))
                policies[1].fulfill(json={"ok": True, "allowed_peers": ["12"] if allowed else [],
                                          "blocked_peers": [] if allowed else ["12"]})
                page.wait_for_function("!S.messagePolicyRefreshPromise")
                self.assertEqual(page.evaluate("canStartPrivateChat('12')"), allowed)
                self.assertEqual(len(policies), 2)
                self.assertEqual([item["uid"] for item in decisions], ["12"])
                page.context.close()

    def test_application_paging_deduplicates_and_uncertain_writes_do_not_look_successful(self):
        held = []
        one = {"id": "81", "apply_id": "11", "direction": "incoming", "status": "pending",
               "nickname": "先到的申请"}
        two = {**one, "id": "82", "apply_id": "12", "nickname": "第二页申请", "source_page": "6"}

        def intercept(r, url):
            if url.path == "/api/social/friend-apply":
                more = "page=6" in url.query
                r.fulfill(json={"ok": True, "items": [one, two] if more else [one],
                                "has_more": not more, "next_page": "" if more else "6"})
                return True
            if url.path == "/api/social/reject-friend":
                held.append(r)
                return True

        page = self.open_page(1280, 800, route="social?tab=apply", mobile=False, intercept=intercept)
        page.get_by_text("1+", exact=True).wait_for()
        page.get_by_role("button", name="加载更多申请").click()
        page.get_by_text("第二页申请", exact=True).wait_for()
        self.assertEqual(page.locator(".application-count").inner_text(), "2")
        self.assertEqual(page.locator("[data-action=agree-friend]").count(), 2)
        reject = page.locator('[data-action="reject-friend"][data-id="12"]')
        reject.click()
        page.keyboard.press("Escape")
        page.locator("#friend-decision-dialog").wait_for(state="hidden")
        page.wait_for_function("!screenLayers.length && !pendingLayerReturns.length")
        self.assertFalse(held)
        reject.click()
        page.get_by_role("button", name="确认拒绝").click()
        self.wait_for_held(page, held)
        self.assertEqual(held[0].request.post_data_json["page"], "6")
        held[0].fulfill(status=409, json={"ok": False, "error": "请刷新列表"})
        page.locator('[data-action="reject-friend"][data-id="12"]:enabled').wait_for()
        self.assertEqual(page.locator(".application-count").inner_text(), "2")
        self.assertEqual(page.locator("[data-action=agree-friend]:enabled").count(), 2)
        self.assertFalse(page.evaluate("S.privateMessagePeers.has('82')"))

    def test_follows_and_fans_keep_opaque_cursors_filter_and_independent_totals(self):
        cursor = "9830012398765432101"
        calls = []

        def intercept(r, url):
            if url.path not in ("/api/social/follows", "/api/social/fans"):
                return False
            tab = url.path.rsplit("/", 1)[1]
            params = parse_qs(url.query)
            index = params["page"][0]
            summary = "summary" in params
            calls.append((tab, index, summary))
            if summary:
                r.fulfill(json={"ok": True, "count": 4 if tab == "follows" else 3,
                                "count_exact": True, "head_key": tab})
                return True
            first = index == "0"
            ids = [15, 20] if first else ([20, 21, 22] if tab == "follows" else [20, 23])
            r.fulfill(json={"ok": True, "head_key": tab, "has_more": first,
                            "next_page": cursor if first else None, "items": [
                {"id": str(uid), "nickname": f"成员{uid}"} for uid in ids
            ]})
            return True

        page = self.open_page(route="me", intercept=intercept)
        page.wait_for_function("document.querySelector('[data-me-stat=follows]')?.textContent === '4' && "
                               "document.querySelector('[data-me-stat=fans]')?.textContent === '3'")
        page.locator("[data-me-stat=follows]").tap()
        more = page.locator("[data-action=relationship-load-more]")
        more.wait_for()
        page.locator("[data-social-filter]").fill("成员22")
        page.locator("[data-social-search-empty]").wait_for()
        more.tap()
        page.get_by_text("找到 1 人", exact=True).wait_for()
        self.assertEqual(page.locator("[data-friend-row]").count(), 4)
        self.assertEqual(more.count(), 0)
        page.locator("[data-action=social-tab][data-tab=fans]").tap()
        more.tap()
        more.wait_for(state="detached")
        self.assertEqual(page.locator("[data-friend-row]").count(), 3)
        page.locator("[data-action=social-tab][data-tab=follows]").tap()
        self.assertEqual(page.locator("[data-social-filter]").input_value(), "成员22")
        self.assertEqual(page.locator("[data-friend-row]:visible").count(), 1)
        self.assertCountEqual(calls, [(tab, index, summary) for tab in ("follows", "fans")
                                     for index, summary in (("0", True), ("0", False), (cursor, False))])

    def test_visitors_load_both_directions_filter_across_pages_and_keep_incoming_count(self):
        calls = []
        visits = []

        def intercept(r, url):
            if url.path == "/api/social/visit":
                visits.append(r.request.method)
            if url.path != "/api/social/visitors":
                return False
            params = parse_qs(url.query)
            direction, index = params["type"][0], int(params["page"][0])
            calls.append((direction, index))
            if direction == "seen_me":
                ids = [range(1, 15), [14, 15, 15, *range(16, 24)], []][index]
                data = {"has_more": bool(ids), "next_page": index + 1 if ids else None}
            else:
                ids = [[51], [52, 53]][index]
                data = {"total": 3, "has_more": True, "next_page": index + 1}
            r.fulfill(json={"ok": True, **data, "items": [
                {"id": str(uid), "nickname": f"访客 {uid}", "city": "厦门" if uid == 22 else "杭州"}
                for uid in ids
            ]})
            return True

        page = self.open_page(360, 740, route="social?tab=visitors", intercept=intercept)
        rows = page.locator("#social-tab-panel [data-friend-row]")
        count = page.locator("[data-social-count]")
        more = page.locator("[data-action=visitor-load-more]")
        search = page.locator("[data-social-filter]")
        more.wait_for()
        self.assertEqual(rows.count(), 14)
        self.assertEqual(count.inner_text(), "已加载 14 人")
        self.assertGreaterEqual(more.bounding_box()["height"], 44)
        search.fill("厦门")
        page.locator("[data-social-search-empty]").wait_for()
        # Sample the append itself, before a subsequent frame can hide unrelated visitors.
        page.evaluate("""() => {
          const list = document.querySelector('[data-visitor-type="seen_me"]');
          const observer = new MutationObserver(() => {
            if (!list.querySelector('[data-friend-row] .user-card[data-uid="22"]')) return;
            observer.disconnect();
            window.visitorAppendState = [
              list.querySelectorAll('[data-friend-row]:not([hidden])').length,
              list.querySelector('[data-social-count]').textContent.trim(),
            ];
          });
          observer.observe(list, {childList: true, subtree: true});
        }""")
        more.tap()
        page.locator('[data-friend-row] .user-card[data-uid="22"]').wait_for()
        self.assertEqual(rows.count(), 23)
        self.assertEqual(page.evaluate("window.visitorAppendState"), [1, "找到 1 人"])
        self.assertEqual(page.locator("[data-friend-row]:visible").count(), 1)
        self.assertEqual(count.inner_text(), "找到 1 人")
        more.tap()
        more.wait_for(state="detached")
        search.fill("")
        rows.nth(22).wait_for()
        self.assertEqual(count.inner_text(), "共 23 人")
        page.locator("[data-tab=seen_by_me]").tap()
        page.locator("[data-visitor-type=seen_by_me]").wait_for()
        self.assertEqual(count.inner_text(), "共 3 人")
        more.tap()
        more.wait_for(state="detached")
        self.assertEqual(rows.count(), 3)
        self.assertEqual(page.evaluate("S.meStats.visitors"), 23)
        page.locator("[data-tab=seen_me]").tap()
        page.locator("[data-visitor-type=seen_me]").wait_for()
        self.assertEqual(rows.count(), 23)
        self.assertEqual(more.count(), 0)
        self.assertEqual(calls, [
            ("seen_me", 0), ("seen_me", 1), ("seen_me", 2), ("seen_by_me", 0), ("seen_by_me", 1),
        ])
        self.assertFalse(visits)

    def test_visitors_retry_the_same_page_ignore_late_results_and_stop_repeated_pages(self):
        held = []
        pages = []

        def intercept(r, url):
            if url.path != "/api/social/visitors":
                return False
            params = parse_qs(url.query)
            if params["type"] == ["seen_by_me"]:
                r.fulfill(json={"ok": True, "items": [{"id": "9", "nickname": "我看过的用户"}], "has_more": False})
                return True
            index = int(params["page"][0])
            pages.append(index)
            if index == 1 and pages.count(1) <= 2:
                held.append(r)
            else:
                r.fulfill(json={"ok": True, "items": [{"id": "7", "nickname": "来访用户"}],
                                "next_page": index + 1, "has_more": True})
            return True

        page = self.open_page(1366, 820, mobile=False, route="social?tab=visitors", intercept=intercept)
        more = page.locator("[data-action=visitor-load-more]")
        more.click()
        self.wait_for_held(page, held)
        self.assertTrue(more.is_disabled())
        more.evaluate("el => el.click()")
        held[0].fulfill(status=503, json={"ok": False, "error": "请求未完成"})
        page.locator("[data-action=visitor-load-more]:enabled").wait_for()
        self.assertEqual(page.locator("[data-friend-row]").count(), 1)
        more.click()
        self.wait_for_held(page, held, 2)
        page.locator("[data-tab=seen_by_me]").click()
        page.locator("[data-visitor-type=seen_by_me]").wait_for()
        held[1].fulfill(json={"ok": True, "items": [{"id": "8", "nickname": "过期数据"}]})
        self.assertEqual(page.locator("[data-friend-row] .user-card").get_attribute("data-uid"), "9")
        page.locator("[data-tab=seen_me]").click()
        more.click()
        more.wait_for(state="detached")
        self.assertEqual(pages, [0, 1, 1, 1])
        self.assertEqual(page.locator("[data-friend-row]").count(), 1)
        self.assertEqual(page.locator("[data-social-count]").inner_text(), "已加载 1 人")

    def test_me_visitor_stat_accumulates_distinct_batches_and_reuses_a_matching_total(self):
        calls = []

        def intercept(r, url):
            if url.path != "/api/social/visitors":
                return False
            params = parse_qs(url.query)
            index = int(params["page"][0])
            if params.get("summary") == ["1"]:
                calls.append(index)
                keys = ["a", "b", "c"] if index == 0 else ["c", "d"]
                r.fulfill(json={"ok": True, "count": len(keys), "visitor_keys": keys, "head_key": "first",
                                "count_exact": index == 4, "has_more": index == 0, "next_page": 4 if not index else None})
            else:
                ids = [1, 2] if index == 0 else [2, 3, 4]
                r.fulfill(json={"ok": True, "head_key": "first", "items": [
                    {"id": str(i), "nickname": f"访客 {i}"} for i in ids
                ], "has_more": True})
            return True

        page = self.open_page(route="me", intercept=intercept)
        status = page.locator("[data-me-stat=visitors]")
        page.wait_for_function("document.querySelector('[data-me-stat=visitors]')?.textContent === '3+'")
        page.wait_for_function("document.querySelector('[data-me-stat=visitors]')?.textContent === '4'")
        self.assertEqual(calls, [0, 4])
        status.tap()
        page.locator("[data-visitor-type=seen_me]").wait_for()
        self.assertEqual(page.locator("[data-social-count]").inner_text(), "共 4 人")
        self.assertEqual(page.evaluate("S.meStats.visitors"), 4)
        more = page.locator("[data-action=visitor-load-more]")
        more.press("Enter")
        more.wait_for(state="detached")
        page.wait_for_function("document.activeElement?.dataset.uid === '3'")
        self.assertEqual(page.locator("[data-friend-row]").count(), 4)
        self.assertEqual(calls, [0, 4])

    def test_visitors_new_first_page_does_not_inherit_an_old_limit(self):
        def intercept(r, url):
            if url.path != "/api/social/visitors":
                return False
            params = parse_qs(url.query)
            if params.get("summary") == ["1"]:
                r.fulfill(json={"ok": True, "count": 1, "count_exact": True, "head_key": "old"})
            else:
                first = params["page"] == ["0"]
                r.fulfill(json={"ok": True, "head_key": "new", "items": [
                    {"uid": "20" if first else "19", "nickname": "同名用户"}
                ], "has_more": first})
            return True

        page = self.open_page(route="me", intercept=intercept)
        page.wait_for_function("document.querySelector('[data-me-stat=visitors]')?.textContent === '1'")
        page.locator("[data-me-stat=visitors]").tap()
        more = page.locator("[data-action=visitor-load-more]")
        more.wait_for()
        self.assertEqual(page.locator("[data-social-count]").inner_text(), "已加载 1 人")
        more.tap()
        more.wait_for(state="detached")
        page.wait_for_function("document.querySelector('[data-social-count]')?.textContent === '共 2 人'")
        self.assertEqual(page.evaluate("S.meStats.visitors"), 2)

    def test_me_visitor_summary_stops_when_leaving_the_page(self):
        calls = []

        def intercept(r, url):
            if url.path != "/api/social/visitors":
                return False
            params = parse_qs(url.query)
            if params.get("summary") == ["1"]:
                calls.append(params["page"][0])
                r.fulfill(json={"ok": True, "count": 1, "count_exact": False, "visitor_keys": ["a"],
                                "has_more": True, "next_page": 4})
            else:
                r.fulfill(json={"ok": True, "items": [{"id": "12", "nickname": "访客"}], "has_more": False})
            return True

        page = self.open_page(route="me", intercept=intercept)
        page.wait_for_function("document.querySelector('[data-me-stat=visitors]')?.textContent === '1+'")
        page.evaluate("window.pendingVisitStats = ME_STATS_REQUESTS.get(S.routeController.signal); void 0")
        page.locator("[data-me-stat=visitors]").tap()
        page.locator("[data-visitor-type=seen_me]").wait_for()
        page.evaluate("window.pendingVisitStats")
        self.assertEqual(calls, ["0"])
        self.assertTrue(page.evaluate("S.meStats.visitorsExact"))

    def test_directory_search_keeps_number_lookup_local_until_an_explicit_visit(self):
        profile_requests = []

        def intercept(r, url):
            if url.path == "/api/social/friends":
                r.fulfill(json={"ok": True, "items": [
                    {"user_id": "88002", "nickname": NAME, "city": "杭州"},
                    {"user_id": "88003", "nickname": "小川", "city": "苏州"},
                ]})
                return True
            if url.path in ("/api/profile/user", "/api/social/visit"):
                profile_requests.append(url.path)

        page = self.open_page(320, 680, route="social?tab=friends", intercept=intercept)
        field = page.get_by_role("searchbox", name="搜索好友", exact=False)
        clear = page.get_by_role("button", name="清空搜索")
        total = page.locator(".contact-search [role=status]")
        lookup = page.locator("[data-action=lookup-friend-number]")
        field.wait_for()
        self.assertTrue(clear.is_hidden())
        field.fill("苏州")
        total.filter(has_text="找到 1 位").wait_for()
        self.assertEqual(page.locator("[data-friend-row]:visible").count(), 1)
        for invalid in ("春天", "1e23", "9" * 129):
            field.fill(invalid)
            page.locator("#friend-search-empty").wait_for()
            self.assertTrue(lookup.is_hidden())
        field.fill("  001239  ")
        lookup.wait_for()
        self.assertEqual(total.inner_text(), "找到 0 位")
        for scale in ("100%", "150%", "200%"):
            page.evaluate("s=>document.documentElement.style.fontSize=s", scale)
            self.assertTrue(lookup.evaluate("""b=>b.getBoundingClientRect().right <= innerWidth &&
                document.documentElement.scrollWidth <= innerWidth"""), scale)
        lookup.click()
        number = page.locator("#social-uid")
        self.assertEqual(number.input_value(), "001239")
        self.assertTrue(number.evaluate("e=>document.activeElement === e"))
        self.assertTrue(page.locator("#relationship-dialog").evaluate("""d=>{
          const b=d.getBoundingClientRect();
          return d.scrollWidth <= d.clientWidth + 1 && [...d.querySelectorAll('button:not([hidden]),input')]
            .filter(e=>e.clientWidth).every(e=>e.getBoundingClientRect().right <= b.right + 1);
        }"""))
        number.press("Escape")
        page.wait_for_function("!pendingLayerReturns.length && !screenLayers.length")
        page.wait_for_function("document.activeElement?.dataset.action === 'lookup-friend-number'")
        self.assertEqual(profile_requests, [])
        self.assertEqual(field.input_value().strip(), "001239")
        clear.click()
        total.filter(has_text="2 位好友").wait_for()
        self.assertTrue(field.evaluate("e=>document.activeElement === e && !e.value"))
        self.assertTrue(clear.is_hidden())
        self.assertEqual(page.locator("[data-friend-row]:visible").count(), 2)
        page.locator("[data-action=relationship-find]").click()
        self.assertEqual(number.input_value(), "")
        # On rotation the action must not be visible without the visit warning.
        page.add_style_tag(content=":root{--safe-left:44px;--safe-right:44px;--safe-bottom:21px}")
        page.set_viewport_size({"width": 568, "height": 320})
        page.wait_for_function("""() => {
          const dialog = document.getElementById("relationship-dialog");
          const hint = dialog.querySelector("#lookup-visit-hint").getBoundingClientRect();
          const action = dialog.querySelector('[value="view"]').getBoundingClientRect();
          return hint.height > 0 && hint.top > 0 && hint.bottom <= action.top &&
            action.bottom <= 300 && dialog.scrollWidth <= dialog.clientWidth &&
            [...dialog.querySelectorAll("input, button:not([hidden])")].every(e => {
              const r = e.getBoundingClientRect();
              return r.left >= 43 && r.right <= 525 && r.height >= 44;
            });
        }""")
        self.assertEqual(profile_requests, [])

    def test_sticky_directory_search_starts_at_the_first_result_and_clear_returns_to_reading(self):
        def intercept(r, url):
            if url.path == "/api/social/friends":
                r.fulfill(json={"ok": True, "items": [
                    {"user_id": str(3000 + i), "nickname": "小川", "city": "杭州" if i >= 12 else "苏州",
                     "letter": "H" if i >= 12 else "A"} for i in range(32)
                ]})
                return True

        page = self.open_page(375, 680, route="social?tab=friends", intercept=intercept)
        field = page.locator("#friend-filter")
        field.wait_for()
        page.evaluate("window.scrollTo(0, 1530)")
        field.click()
        original = page.evaluate("window.scrollY")
        self.assertGreater(original, 1200)
        field.fill("杭州")
        total = page.locator(".contact-search [role=status]")
        total.filter(has_text="找到 20 位").wait_for()
        self.assertEqual(page.locator(".contact-group h3:visible").all_inner_texts(), ["H"])
        self.assertTrue(page.locator("[data-friend-row]:visible").first.evaluate("""row=>{
          const first = row.getBoundingClientRect(), bar = document.querySelector('.contact-search').getBoundingClientRect();
          return first.top >= bar.bottom && first.bottom <= innerHeight;
        }"""))
        page.locator("[data-action=clear-relationship-search]").click()
        total.filter(has_text="32 位好友").wait_for()
        self.assertAlmostEqual(page.evaluate("window.scrollY"), original, delta=2)
        self.assertTrue(field.evaluate("e=>document.activeElement === e"))

    def test_directory_tabs_keep_keyboard_focus_visible_when_a_late_count_arrives(self):
        held = []

        def intercept(r, url):
            if url.path == "/api/social/friend-apply" and "summary=1" in url.query:
                held.append(r)
                return True

        page = self.open_page(320, 650, route="social?tab=friends", intercept=intercept)
        self.wait_for_held(page, held)
        page.evaluate("document.documentElement.style.fontSize='175%'")
        first = page.locator(".relationship-tabs [data-tab=friends]")
        last = page.locator(".relationship-tabs [data-tab=black]")
        first.press("End")
        self.assertTrue(last.evaluate("b=>b === document.activeElement"))
        self.assertEqual(first.get_attribute("aria-selected"), "true")
        held[0].fulfill(json={"ok": True, "count": 123, "has_more": True})
        page.locator(".relationship-tabs .application-count").filter(has_text="123+").wait_for()
        page.wait_for_function("!tabLayoutFrame")
        self.assertTrue(last.evaluate("""b=>{
          const a=b.getBoundingClientRect(), c=b.parentElement.getBoundingClientRect();
          return b === document.activeElement && a.left >= c.left - 1 && a.right <= c.right + 1;
        }"""))
        last.press("Enter")
        page.locator(".relationship-tabs [data-tab=black][aria-selected=true]").wait_for()
        self.assertEqual(page.locator('.relationship-tabs [tabindex="0"]').count(), 1)
        self.assertEqual(last.get_attribute("tabindex"), "0")

    def test_relationship_tools_do_not_move_the_list_and_restore_the_current_tab(self):
        visits = []

        def intercept(r, url):
            if url.path == "/api/social/visitors":
                r.fulfill(json={"ok": True, "items": [
                    {"id": "88002", "nickname": NAME, "visit_time": 1732512030},
                ]})
                return True
            if url.path == "/api/social/visit":
                visits.append(r.request.post_data_json)
                r.fulfill(json={"ok": True})
                return True

        page = self.open_page(375, 667, route="social?tab=visitors", intercept=intercept)
        person = page.locator("#social-tab-panel .user-card").first
        person.wait_for()
        top = person.bounding_box()["y"]
        self.assertLess(top, 325)
        page.locator("[data-action=relationship-find]").tap()
        self.assertAlmostEqual(top, person.bounding_box()["y"], delta=2)
        page.locator("#social-uid").fill("88002")
        self.assertEqual(visits, [])
        page.locator('#relationship-dialog [value="view"]').click()
        page.locator("#profile-dialog .profile-hero-title").wait_for()
        self.wait_for_held(page, visits)
        self.assertEqual(visits[0]["uid"], "88002")
        page.go_back()
        page.locator("#profile-dialog").wait_for(state="hidden")
        self.assertTrue(page.locator("#relationship-dialog").is_hidden())
        page.locator(".relationship-tools summary").tap()
        page.locator("[data-action=relationship-report]").tap()
        page.locator("#report-id").wait_for()
        page.locator("[data-action=relationship-close]").tap()
        page.wait_for_function("!pendingLayerReturns.length && !screenLayers.length")
        self.assertIn("tab=visitors", page.url)
        self.assertAlmostEqual(top, person.bounding_box()["y"], delta=2)

    def test_relationship_lookup_status_and_late_report_are_bound_to_the_original_form(self):
        held = []
        def intercept(r, url):
            if url.path in {"/api/social/follow", "/api/social/report"}:
                held.append(r)
                return True

        page = self.open_page(320, 568, route="social?tab=friends", intercept=intercept)
        page.locator(".relationship-tools summary").tap()
        page.locator("[data-action=relationship-report]").tap()
        page.locator("#report-id").fill("88002")
        page.locator("#report-reason").fill("仅供测试")
        page.locator('[data-form=social-report] [type=submit]').tap()
        self.wait_for_held(page, held)
        page.locator("[data-action=relationship-close]").tap()
        page.wait_for_function("!pendingLayerReturns.length && !screenLayers.length")
        page.locator("[data-action=relationship-find]").tap()
        page.locator("#social-uid").fill("88003")
        held[0].fulfill(json={"ok": True})
        page.wait_for_function("document.querySelector('[data-form=social-report]').dataset.pending === 'false'")
        self.assertTrue(page.locator("#relationship-dialog").is_visible())
        self.assertEqual(page.locator("#social-uid").input_value(), "88003")
        follow = page.locator('#relationship-dialog [value=follow]')
        unfollow = page.locator('#relationship-dialog [value=unfollow]')
        follow.tap()
        self.wait_for_held(page, held, 2)
        self.assertEqual(held[1].request.post_data_json, {"uid": "88003"})
        held[1].fulfill(json={"ok": True})
        follow.wait_for(state="hidden")
        self.assertTrue(unfollow.is_visible())
        page.locator("#social-uid").fill("88004")
        self.assertTrue(follow.is_visible())
        self.assertEqual(page.locator("#social-user-result").inner_text(), "")
        self.assertEqual(len(held), 2)

    def test_browse_reward_card_explains_opt_in_and_never_resubmits_pending(self):
        for width, height in ((320, 568), (1280, 800)):
            with self.subTest(width=width):
                writes = []
                task = {"id": "6", "title": "观看动态100条", "progress": 99, "total": 100,
                        "auto_receive": True, "reward": "匹配卡一张"}

                def intercept(r, url):
                    if url.path == "/api/tasks":
                        r.fulfill(json={"ok": True, "items": [task],
                                        "moment_view_task": {"state": "active", "id": "6"}})
                        return True
                    if url.path in ("/api/tasks/receive", "/api/moments/view"):
                        writes.append(url.path)
                        r.fulfill(status=409, json={"ok": False})
                        return True
                    return False

                page = self.open_page(width, height, route="tasks", mobile=width < 800, intercept=intercept)
                card = page.locator(".task-card")
                card.get_by_text("99/100 · 浏览达标后自动领取", exact=True).wait_for()
                card.get_by_role("button", name="查看动态").wait_for()
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
                refresh = page.get_by_role("button", name="更新进度")
                task.update(progress=100, claim_pending=True)
                refresh.click()
                card.get_by_text("领取结果待确认，请稍后更新进度").wait_for()
                self.assertEqual(card.locator("button").count(), 0)
                task.update(is_claimed=True)
                refresh.click()
                card.get_by_text("已领取", exact=True).wait_for()
                self.assertNotIn("待确认", card.inner_text())
                self.assertEqual(writes, [])
                page.context.close()

    def test_chat_task_reentry_claim_and_ambiguous_results(self):
        visits, writes = [], []
        task = {"id": "115", "title": "聊天30句", "progress": 19, "total": 30,
                "progress_text": "19/30", "reward": "匹配卡一张", "is_chat_task": True}

        def intercept(r, url):
            if url.path == "/api/tasks":
                visits.append(url.query)
                r.fulfill(json={"ok": True, "items": [task]})
                return True
            if url.path == "/api/tasks/receive":
                writes.append(r)
                return True

        page = self.open_page(375, 667, route="tasks", intercept=intercept)
        page.get_by_text("19/30", exact=True).wait_for()
        self.assertEqual(page.locator("[data-action=receive-task]").count(), 0)
        page.locator('[data-action="mine-return"]').click()
        page.locator("#mine-tab-tasks").wait_for()
        task.update(chat_sent_today=32, can_check_chat_reward=True)
        page.locator("#mine-tab-tasks").tap()
        claim = page.get_by_role("button", name="核对并领取")
        claim.wait_for()
        self.assertEqual(len(visits), 2)
        self.assertEqual(len(writes), 0)
        self.assertIn("今日已发 32 条", page.locator(".task-card").inner_text())
        self.assertIn("任务记录 19/30", page.locator(".task-card").inner_text())
        claim.tap()
        self.wait_for_held(page, writes)
        self.assertEqual(writes[0].request.post_data_json, {"id": "115"})
        self.assertTrue(claim.is_disabled())
        writes[0].fulfill(json={"ok": False, "outcome": "unknown",
                                "error": {"detail": "任务进度尚未同步"}})
        page.get_by_text("任务进度尚未同步").wait_for()
        self.assertTrue(page.get_by_role("button", name="待确认").is_disabled())
        self.assertFalse(page.locator(".task-card.done").count())
        self.assertEqual(len(writes), 1)
        task.update(progress=30, progress_text="30/30", can_receive=True)
        page.get_by_role("button", name="更新进度").tap()
        page.get_by_role("button", name="领取奖励").tap()
        self.wait_for_held(page, writes, 2)
        writes[1].fulfill(json={"ok": True, "outcome": "claimed", "task": {
            **task, "progress": 0, "progress_text": "0/30", "is_claimed": True,
        }})
        page.locator(".task-card.done").get_by_text("已领取", exact=True).wait_for()
        self.assertNotIn("0/30", page.locator(".task-card").inner_text())
        self.assertEqual(page.locator("[data-action=receive-task]").count(), 0)

    def assert_default_avatar(self, avatar):
        avatar.wait_for(state="visible")
        self.assertEqual(avatar.get_attribute("aria-hidden"), "true")
        self.assertEqual(avatar.text_content(), "")
        self.assertIn("/static/avatar-default.svg?v=", avatar.evaluate("el => getComputedStyle(el).backgroundImage"))
        box = avatar.bounding_box()
        self.assertGreaterEqual(box["width"], 26)
        self.assertEqual(box["width"], box["height"])

    def test_discovery_default_avatar_aligns_names_and_bios_with_real_photos(self):
        def intercept(request, url):
            if url.path != "/api/match/online-users":
                return False
            request.fulfill(json={"ok": True, "items": [
                {"uid": "88003", "nickname": "小川", "city": "苏州", "signature": "周末去爬山。"},
                {"uid": "88004", "nickname": "晚风", "city": "苏州", "signature": "下班后去散步。",
                 "avatar": "https://xbly.test/static/favicon.svg"},
            ]})
            return True

        page = self.open_page(390, 844, route="nearby", intercept=intercept)
        missing = page.locator('.discovery-user-card[data-uid="88003"]')
        photo = page.locator('.discovery-user-card[data-uid="88004"]')
        self.assert_default_avatar(missing.locator(".avatar-empty"))
        photo.locator(".avatar:not(.avatar-loading) img").wait_for()
        for selector in (".avatar", ".discovery-person strong", ".card-description"):
            self.assertEqual(missing.locator(selector).bounding_box()["x"], photo.locator(selector).bounding_box()["x"])
        self.assertAlmostEqual(missing.locator(".discovery-person strong").bounding_box()["x"],
                               missing.locator(".card-description").bounding_box()["x"], delta=1)
        page.set_viewport_size({"width": 320, "height": 568})
        page.evaluate("document.documentElement.style.fontSize='125%'")
        self.assert_default_avatar(missing.locator(".avatar-empty"))
        self.assertTrue(missing.evaluate("el => el.scrollWidth <= el.clientWidth"))

    def test_conversation_avatars_keep_the_same_slot_through_failure_fallback_and_recovery(self):
        def intercept(request, url):
            if url.path != "/api/im/conversations":
                return False
            now = int(time.time())
            request.fulfill(json={"ok": True, "items": [
                {"peer_id": "88002", "nickname": NAME, "timestamp": now},
                {"peer_id": "88099", "nickname": "春风", "timestamp": now - 60,
                 "avatar": "https://xbly.test/static/favicon.svg"},
            ]})
            return True

        page = self.open_page(390, 700, intercept=intercept)
        first = page.locator('.conversation-card[data-uid="88002"]')
        second = page.locator('.conversation-card[data-uid="88099"]')
        self.assert_default_avatar(first.locator(".avatar-empty"))
        second.locator(".avatar:not(.avatar-loading) img").wait_for()
        self.assertEqual(first.get_attribute("data-avatar"), "")
        start = first.locator(".conversation-copy").bounding_box()
        with_photo = second.locator(".conversation-copy").bounding_box()
        self.assertEqual(start["x"], with_photo["x"])
        self.assertEqual(first.bounding_box()["height"], second.bounding_box()["height"])
        self.assertTrue(first.locator(".avatar-empty").evaluate("""async slot => {
            const portrait = new Image();
            portrait.src = getComputedStyle(slot).backgroundImage.slice(5, -2);
            await portrait.decode();
            return portrait.naturalWidth > 0;
        }"""))

        def change_photo(photo, backup=""):
            page.evaluate("""([photo, backup]) => {
              const row = S.conversations.find(c => c.peer_id === '88002');
              Object.assign(row, {avatar: photo, avatar_fallback: backup});
              renderConversationList(document.querySelector('.conversation-list'));
            }""", [photo, backup])

        waiting = []
        page.route("**/slow-photo", lambda r: waiting.append(r))
        change_photo("https://xbly.test/slow-photo", "https://xbly.test/broken-photo")
        self.wait_for_held(page, waiting)
        loading = first.locator(".avatar-loading")
        self.assert_default_avatar(loading)
        self.assertEqual(first.locator(".conversation-copy").bounding_box(), start)
        self.assertEqual(loading.locator("img").evaluate("el => getComputedStyle(el).opacity"), "0")
        waiting.pop().fulfill(status=404, body="")
        self.assert_default_avatar(first.locator(".avatar-empty"))
        self.assertEqual(first.locator("img[data-avatar-image]").count(), 0)
        self.assertEqual(first.locator(".conversation-copy").bounding_box(), start)
        change_photo("https://xbly.test/missing", "https://xbly.test/static/favicon.svg?backup")
        first.locator('.avatar:not(.avatar-loading) img[src$="?backup"]').wait_for()
        self.assertEqual(first.locator(".conversation-copy").bounding_box(), start)
        change_photo("https://xbly.test/static/favicon.svg?updated")
        first.locator('.avatar:not(.avatar-loading) img[src$="?updated"]').wait_for()
        self.assertEqual(first.locator(".conversation-copy").bounding_box(), start)
        self.assertEqual(first.locator(".avatar").evaluate("el => getComputedStyle(el).backgroundImage"), "none")
        self.assertFalse(page.evaluate("[...S.failedAvatarUrls.keys()].some(url => url.includes('avatar-default'))"))

    def test_default_avatars_in_community_replies_profiles_and_account(self):
        def intercept(request, url):
            if url.path == "/api/moments/posts":
                items = [{"id": "45", "author_id": "88002", "nickname": NAME, "content": "散步",
                          "avatar": "https://xbly.test/unavailable", "comment_count": 2}]
            elif url.path == "/api/moments/comments":
                items = [{"id": "51", "author_id": "88002", "nickname": NAME, "content": "留言"},
                         {"id": "52", "author_id": "88003", "nickname": "晚风", "content": "回复", "main_id": "51"}]
            else:
                return False
            request.fulfill(json={"ok": True, "items": items, "has_more": False})
            return True

        page = self.open_page(1366, 850, route="moments", mobile=False, intercept=intercept)
        self.assert_default_avatar(page.locator("#side-avatar.avatar-empty"))
        self.assert_default_avatar(page.locator(".moment-author .avatar-empty"))
        page.locator("[data-action=moment-toggle-comments]").click()
        self.assert_default_avatar(page.locator(".moment-comment--reply .avatar"))
        author = page.locator('[data-comment-id="51"] > .moment-comment-avatar')
        self.assert_default_avatar(author.locator(".avatar"))
        self.assertTrue(page.locator(".moment-comment-avatar").evaluate_all("""buttons =>
            buttons.length === 2 && buttons.every(b => b.clientWidth >= 44 && b.clientHeight >= 44)
        """))
        author.click()
        self.assert_default_avatar(page.locator(".profile-dialog-hero .avatar"))
        self.assertEqual(page.locator(".profile-source-moment").count(), 0)
        page.keyboard.press("Escape")
        page.evaluate("() => applyUser({...S.user, avatar:location.origin+'/static/favicon.svg'})")
        page.locator("#side-avatar:not(.avatar-loading) img").wait_for()
        page.evaluate("() => applyUser({...S.user, avatar:location.origin+'/broken-sidebar'})")
        self.assert_default_avatar(page.locator("#side-avatar.avatar-empty"))
        page.evaluate("() => applyUser(null)")
        self.assertTrue(page.locator("#side-avatar").is_hidden())

    def test_conversation_list_aligns_presence_above_counts_without_showing_timestamps(self):
        def intercept(request, url):
            if url.path != "/api/im/conversations":
                return False
            now = int(time.time())
            request.fulfill(json={"ok": True, "items": [
                {"peer_id": "88099", "nickname": "小川", "timestamp": now - 172800},
                {"peer_id": "88002", "nickname": NAME * 4, "timestamp": now, "unread_count": 101},
            ]})
            return True

        for width in (320, 390, 1366):
            with self.subTest(width=width):
                page = self.open_page(width, 740, mobile=width <= 960, intercept=intercept)
                first = page.locator('.conversation-card[data-uid="88002"]')
                first.wait_for()
                badge = first.locator(".unread-badge")
                self.assertEqual(badge.inner_text(), "99+")
                original = badge.bounding_box()
                right = original["x"] + original["width"]
                page.evaluate("""() => rememberPeerPresence([
                  {uid:'88002',status:'online'}, {uid:'88099',status:'offline'}
                ])""")
                self.assertFalse(page.locator(".conversation-card time, .conversation-title-line .presence-badge").count())
                self.assertEqual(page.locator(".conversation-meta .presence-badge").count(), 2)
                rows = page.locator(".conversation-card")
                self.assertEqual(rows.count(), 2)
                self.assertEqual(rows.first.get_attribute("data-uid"), "88002")
                for row in rows.all():
                    name = row.locator(".conversation-title-line strong").bounding_box()
                    dot = row.locator(".conversation-meta .presence-badge").bounding_box()
                    self.assertGreater(dot["x"], name["x"] + name["width"])
                    self.assertAlmostEqual(dot["y"] + dot["height"] / 2, name["y"] + name["height"] / 2, delta=2)
                    self.assertAlmostEqual(dot["x"] + dot["width"] / 2, right - 10, delta=1)
                first_dot = first.locator(".presence-badge").bounding_box()
                self.assertLess(first_dot["y"] + first_dot["height"], original["y"])
                self.assertEqual(badge.bounding_box(), original)
                page.evaluate("() => rememberPeerPresence([{uid:'88002',hide_online:true}])")
                self.assertTrue(first.locator(".presence-badge").is_hidden())
                self.assertEqual(badge.bounding_box(), original)

    def test_presence_dots_and_compact_composer_have_no_repeated_explanations(self):
        page = self.open_page(390, 655)
        row = page.locator(".conversation-card").first
        row.wait_for()
        page.evaluate("() => rememberPeerPresence([{uid:'88002',status:'online'}])")
        dot = row.locator(".conversation-meta [data-presence-uid]")
        dot.wait_for()
        self.assertEqual(dot.inner_text(), "")
        self.assertEqual(dot.get_attribute("aria-label"), "在线状态：在线")
        self.assertEqual(row.get_attribute("aria-description"), "在线状态：在线")
        self.assertNotEqual(dot.evaluate("b => getComputedStyle(b).backgroundColor"), "rgba(0, 0, 0, 0)")
        row.tap()
        page.locator("#im-text").wait_for()
        page.locator("#im-log .chat-message-time").first.wait_for()
        page.evaluate("() => rememberPeerPresence([{uid:'88002',status:'offline'}])")
        chat_dot = page.locator(".chat-head .presence-badge")
        chat_dot.wait_for()
        self.assertEqual(chat_dot.get_attribute("aria-label"), "在线状态：离线")
        self.assertEqual(chat_dot.evaluate("b => getComputedStyle(b).backgroundColor"), "rgba(0, 0, 0, 0)")
        self.assertEqual(chat_dot.evaluate("b => getComputedStyle(b).borderTopStyle"), "solid")
        page.locator(".chat-details summary").tap()
        self.assertEqual(page.locator(".chat-details button").all_inner_texts(), ["查看资料\n可能留下访客记录", "导出聊天记录", "加入黑名单", "举报对话"])
        page.locator(".chat-details summary").tap()
        page.evaluate("S.directImCredentialsEnabled = true")
        page.locator(".chat-more-toggle").tap()
        panel = page.locator(".chat-more-panel")
        panel.wait_for()
        expected = ["图片", "视频", "文件", "闪图", "表情包"]
        if page.evaluate("voiceRecordingAvailability().available"):
            expected.append("录音")
        self.assertEqual(panel.locator("button").all_inner_texts(), expected)
        self.assertEqual(panel.locator(".chat-panel-head, span").count(), 0)
        self.assertTrue(panel.evaluate("p => p.clientHeight >= p.scrollHeight && p.getBoundingClientRect().bottom <= innerHeight + 1"))
        self.assertEqual(panel.locator("button > svg.ui-icon[aria-hidden=true]").count(), len(expected))
        page.set_viewport_size({"width": 320, "height": 568})
        for size in ("100%", "150%", "200%"):
            page.evaluate("z=>document.documentElement.style.fontSize=z", size)
            self.assertTrue(panel.evaluate("""p=>{
              const box = p.getBoundingClientRect();
              return box.left >= -1 && box.right <= innerWidth + 1 && p.scrollHeight <= p.clientHeight + 1 &&
                [...p.querySelectorAll('button')].every(b=>{
                  const r = b.getBoundingClientRect();
                  return r.width >= 44 && r.height >= 44 && r.left >= 0 && r.right <= innerWidth &&
                    b.scrollWidth <= b.clientWidth + 1;
                });
            }"""), size)
        page.evaluate("() => rememberPeerPresence([{uid:'88002',hide_online:true}])")
        chat_dot.wait_for(state="hidden")
        self.assertIsNone(chat_dot.get_attribute("aria-label"))
        self.assertIsNone(chat_dot.get_attribute("title"))
        self.assertIsNone(row.get_attribute("aria-description"))

if __name__ == "__main__":
    unittest.main()
