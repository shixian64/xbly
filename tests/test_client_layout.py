"""Offline browser regression tests for the real /#/msg entry point.

Set XBLY_LAYOUT_ENGINE=webkit or chromium to require a given Playwright engine.
Requests are fulfilled in an isolated context; no login, server, or live data is needed.
"""
import os
from pathlib import Path
import time
import unittest
from urllib.parse import parse_qs, urlsplit

STATIC = Path(__file__).resolve().parents[1] / "bbw_web" / "static"
NAME = "海边日落和一只小猫"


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
        fail=None, hold_list=None, hold_older=None, intercept=None,
    ):
        context = self.browser.new_context(
            viewport={"width": width, "height": height}, is_mobile=mobile,
            has_touch=mobile, locale="zh-CN", service_workers="block",
        )
        self.addCleanup(context.close)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])
        page.set_default_timeout(6000)

        def respond(request):
            url = urlsplit(request.request.url)
            path = url.path
            if url.netloc != "xbly.test":
                return request.abort()
            if path in ("/", "/static/app.css", "/static/app.js", "/static/favicon.svg"):
                filename = "index.html" if path == "/" else path.rsplit("/", 1)[1]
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
        page.goto("https://xbly.test/#/" + route)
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

    def test_match_history_is_optional_and_double_submission_cannot_spend_twice(self):
        held = []
        attempts = []

        def intercept(request, url):
            if url.path == "/api/match/history":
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
        with page.expect_request("**/api/match/online"):
            online.click()
        self.wait_for_held(page, attempts)
        self.assertTrue(online.is_disabled())
        self.assertTrue(local.is_disabled())
        self.assertTrue(page.locator('.match-filter-form input').first.is_disabled())
        page.evaluate("() => runMatch('/api/match/local')")
        self.assertEqual(len(attempts), 1)
        held[0].fulfill(status=503, json={"ok": False})
        page.locator("#match-hub-tab-bottle").click()
        page.locator("#bottle-text").wait_for()
        attempts[0].fulfill(json={"ok": True, "matched": True, "message": "迟到的匹配结果"})
        page.wait_for_function("() => !S.matchSubmitting")
        self.assertNotIn("迟到的匹配结果", page.locator("#match-hub-panel").inner_text())
        self.assertEqual(len(attempts), 1)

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
        retry.wait_for()
        self.assertNotIn("在线匹配消耗", page.locator("#match-stats").inner_text())
        retry.click()
        page.locator("#match-stats").get_by_text("在线匹配消耗", exact=True).wait_for()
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
            if url.path.startswith("/api/social/"):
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
        self.assertEqual(paths.count("/api/social/fans"), 2)
        self.assertEqual(len(paths), 5)
        self.assertTrue(page.locator("#profile-editor").is_hidden())
        page.locator('[data-action="focus-profile-editor"]').click()
        page.locator("#profile-nickname").fill("未保存编辑")
        page.locator('[data-action="cancel-profile-editor"]').click()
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
        toggle = page.locator('[data-action="toggle-message-reminders"]')
        toggle.wait_for()
        self.assertEqual(page.evaluate("permissionCount"), 0)
        toggle.click()
        page.wait_for_function("() => systemNoticeEnabled()")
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
                held.append(request)
            else:
                request.fulfill(json={"ok": True, "items": [post(1, "原始推荐"), post(1, "重复内容")],
                                      "next_cursor": "2"})
            return True

        page = self.open_page(route="moments", intercept=intercept)
        page.locator('#moment-feed [data-post-id="1"]').wait_for()
        self.assertEqual(page.locator("#moment-feed [data-post-card]").count(), 1)
        page.wait_for_function("() => document.querySelector('[data-action=moment-load-more]')?.dataset.loadingMore === '1'")
        self.wait_for_held(page, held)
        search = page.get_by_role("searchbox", name="搜索动态内容")
        search.fill("长岛")
        search.press("Enter")
        page.locator('#moment-feed [data-post-id="2"]').wait_for()
        held[0].fulfill(json={"ok": True, "items": [post(4, "过期响应")]})
        self.assertEqual(page.locator("[data-action=moment-load-more]").count(), 0)
        self.assertNotIn("过期响应", page.locator("#moment-feed").inner_text())
        page.locator("[data-action=moment-clear-search]").click()
        page.locator('#moment-feed [data-post-id="1"]').wait_for()
        self.assertEqual(search.input_value(), "")
        page.locator('.moment-tabs [data-tab="最新"]').click()
        page.locator('#moment-feed [data-post-id="3"]').wait_for()
        self.assertEqual(page.locator("[data-action=moment-load-more]").count(), 0)
        self.assertEqual(page.locator("#moment-feed [data-post-card]").count(), 1)
        self.assertNotIn("search", requests[-1])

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
        self.assertEqual(page.locator("#im-log :is(audio,video)[preload=none]").count(), 16)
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
        scope = form.locator("select")
        privacy = form.locator("input[name=hide_comment]")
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
        privacy.check()
        page.evaluate("go('me')")
        page.locator(".profile-summary-card").wait_for()
        page.evaluate("() => { clearMomentCache(); go('moments'); }")
        open_editor()
        self.assertEqual(text.input_value(), "不应落盘的动态草稿")
        self.assertEqual(topic.input_value(), "假期")
        self.assertEqual(scope.input_value(), "仅自己可见")
        self.assertTrue(privacy.is_checked())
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
        held[0].fulfill(status=503, json={"ok": False})
        page.wait_for_function("() => !S.momentPublishing")
        self.assertEqual(scope.input_value(), "仅自己可见")
        self.assertEqual(text.input_value(), "不应落盘的动态草稿")
        self.assertTrue(submit.is_enabled())
        self.assertEqual(len(held), 1)
        submit.click()
        self.wait_for_held(page, held, 2)
        page.evaluate("go('me')")
        page.locator(".profile-summary-card").wait_for()
        held[1].fulfill(json={"ok": True})
        page.wait_for_function("() => !S.momentPublishing && !S.momentDraft")
        self.assertEqual(page.evaluate("S.route"), "me")
        page.evaluate("go('moments')")
        open_editor()
        self.assertEqual(text.input_value(), "")
        self.assertEqual(scope.input_value(), "公开")
        self.assertFalse(privacy.is_checked())
        self.assertTrue(submit.is_enabled())
        text.fill("未提交的另一条动态")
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
                for action in ("查找聊天记录", "导出聊天记录"):
                    button = page.get_by_role("button", name=action, exact=True)
                    self.assertTrue(button.is_visible())
                    self.assertEqual(button.inner_text(), action[:2] if width <= 960 else action)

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

    def test_landscape_with_safe_area_and_short_keyboard(self):
        page = self.open_page(844, 390)
        page.add_style_tag(content=":root {--safe-left:47px; --safe-right:47px; --safe-bottom:21px;}")
        page.locator(".conversation-card").first.click()
        page.locator("#im-text").fill("多行草稿\n" * 8)
        self.visual_viewport(page, 174, 20)
        send = page.locator(".chat-send-button").bounding_box()
        self.assertLessEqual(send["x"] + send["width"], 798)
        self.assertLessEqual(send["y"] + send["height"], 195)
        self.assertGreaterEqual(page.locator("#im-log").bounding_box()["height"], 24)

    def test_selected_tab_visible_on_deep_link(self):
        page = self.open_page(route="settings")
        page.locator("#mine-tab-settings.on").wait_for()
        page.wait_for_function("""() => {
          const rect = document.getElementById('mine-tab-settings').getBoundingClientRect();
          return rect.left>=0 && rect.right<=innerWidth;
        }""")
        page.locator("#mine-tab-settings").focus()
        page.keyboard.press("Home")
        self.assertEqual(page.evaluate("document.activeElement.id"), "mine-tab-me")
        self.assertEqual(page.evaluate("location.hash"), "#/settings")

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

    def test_list_failure_recovers_on_next_sync_after_backoff(self):
        failed = {"/api/im/conversations", "/api/archive/conversations"}
        page = self.open_page(fail=failed)
        page.get_by_text("聊天列表暂时无法加载", exact=True).wait_for()
        self.assertNotIn("还没有聊天记录", page.locator(".conversation-list").inner_text())
        failed.clear()
        page.evaluate("""() => {
          const now = Date.now.bind(Date);
          Date.now = () => now()+31000;
          window.dispatchEvent(new Event('online'));
        }""")
        page.locator(".conversation-card").first.wait_for()
        self.assertNotIn("暂时无法加载", page.locator(".conversation-list").inner_text())

    def test_failed_page_reads_do_not_publish_empty_or_zero_values(self):
        for route, endpoint, restored in (
            ("me", "/api/profile/me", ".profile-summary-card"),
            ("social?tab=friends", "/api/social/friends", "#friend-filter"),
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
        self.assertNotIn("还没有聊天记录", page.locator(".conversation-list").inner_text())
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
        page.get_by_text("还没有聊天记录", exact=True).wait_for()

    def test_second_tab_failure_never_restores_a_pending_placeholder(self):
        failed = {"/api/tasks"}
        page = self.open_page(route="me", fail=failed)
        page.locator("#mine-tab-me.on").wait_for()
        held = []
        page.route("**/api/wallet", lambda request: held.append(request))
        with page.expect_request("**/api/wallet"):
            page.locator("#mine-tab-wallet").click()
        page.locator('#mine-tab-panel[aria-busy="true"]').wait_for()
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
        selects = page.locator(".discovery-select-trigger")
        selects.nth(2).click()
        page.get_by_role("option", name="35-44", exact=True).click()
        # The filter response can replace all three controls between two
        # bounding_box calls. Measure the same rendered row in one frame.
        page.wait_for_function("""() => {
          const controls = document.querySelectorAll('.discovery-select-trigger');
          return controls[2]?.innerText.includes('35-44') && controls[0].offsetHeight > 0 &&
                 controls[2].offsetHeight > 0;
        }""")
        positions = selects.evaluate_all("els => els.map(e => e.getBoundingClientRect().y)")
        self.assertEqual(positions[0], positions[2])
        page.locator('#bottom-nav [data-route="moments"]').click()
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
        page.locator('[data-action="open-profile"]').first.click()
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

        # When live HTTP history fails while cached messages are on screen, show refresh banner.
        failed.add("/api/im/messages")
        page.evaluate("() => loadConversationMessages('88002', { force: true })")
        banner.wait_for(state="visible")
        self.assertIn("断线期间可能遗漏部分消息", banner.inner_text())

        # Clicking "刷新记录" reconciles history and keeps the banner hidden even though
        # /api/im/live continues returning gap=true.
        failed.clear()
        banner.locator('[data-action="reconnect-im"]').click()
        page.wait_for_function(
            "() => S.imMessageLoadingPeers.size === 0 && !S.imHistoryGapPeers.has('88002') && document.querySelector('[data-chat-status-banner]')?.hidden === true"
        )
        page.get_by_text("聊天记录已同步", exact=True).wait_for()
        page.evaluate("() => pollJdLiveMessages({ force: true })")
        self.assertTrue(banner.is_hidden())

if __name__ == "__main__":
    unittest.main()
