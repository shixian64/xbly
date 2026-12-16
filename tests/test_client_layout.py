"""Offline browser regression tests for the real /#/msg entry point.

Set XBLY_LAYOUT_ENGINE=webkit or chromium to require a given Playwright engine.
Requests are fulfilled in an isolated context; no login, server, or live data is needed.
"""
import os
from pathlib import Path
import time
import unittest
from urllib.parse import urlsplit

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

    def open_page(self, width=375, height=667, *, route="msg", mobile=True, login=False, fail=None, hold_list=None, hold_older=None):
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
        page.get_by_text("一条测试消息 14", exact=True).first.wait_for()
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
        page.get_by_text("一条测试消息 14", exact=True).first.wait_for()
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
        page.wait_for_function("() => !!document.querySelector('.conversation-list [role=status]')")
        self.assertEqual(len(requests), 1)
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
        selects = page.locator(".discovery-filter-field select")
        selects.nth(2).select_option("35-44")
        self.assertEqual(selects.first.bounding_box()["y"], selects.nth(2).bounding_box()["y"])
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
        page.get_by_text("一条测试消息 14", exact=True).first.wait_for()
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
        page.get_by_text("一条测试消息 14", exact=True).first.wait_for()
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
        page.get_by_text("一条测试消息 14", exact=True).first.wait_for()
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
