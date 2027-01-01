"""Offline /admin browser checks, with only synthetic responses.

Run with Python + Playwright and an installed WebKit browser. Set XBLY_WEBKIT_EXE
to use an already-installed Playwright WebKit executable at a custom location.
Set XBLY_LAYOUT_ENGINE=chromium to run the same suite in Chromium instead.
No database, credentials, external service or application server is used.
"""

import os
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


STATIC = Path(__file__).resolve().parents[1] / "bbw_web" / "static"
ORIGIN = "https://admin.example.invalid"
LONG = "abcdefghijklmnopqrstuvwx" * 3
USER = {
    "id": "00000000-0000-0000-0000-000000000001",
    "display_name": "示例用户",
    "upstream_uid": "1234567890",
    "status": "active",
    "media_quota_bytes": 4 * 1024**3,
    "media_used_bytes": 2 * 1024**3,
    "counts": {"messages": 12345, "media": 234, "activities": 23, "relationships": 115},
    "created_at": "2026-01-23T01:35:00Z",
    "last_login_at": "2026-01-24T02:29:00Z",
}


class OfflineAdmin:
    def __init__(self, browser, width=375, height=812, mobile=True):
        context = browser.new_context(
            viewport={"width": width, "height": height},
            is_mobile=mobile,
            has_touch=mobile,
            reduced_motion="reduce",
            service_workers="block",
        )
        self.page = context.new_page()
        self.page.set_default_timeout(4000)
        self.requests = []
        self.responses = {}
        self.errors = []
        self.failures = set()
        self.paused = set()
        self.waiting = []
        self.authenticated = True
        self.username = "demo-admin"
        self.user = USER.copy()
        self.page.on("pageerror", lambda err: self.errors.append(str(err)))
        self.page.route("**/*", self.route)

    def route(self, route):
        req = route.request
        url = urlsplit(req.url)
        path = url.path
        if url.netloc != urlsplit(ORIGIN).netloc:
            self.errors.append("Unexpected network request: " + url.netloc)
            return route.abort()
        if path == "/admin":
            return route.fulfill(path=STATIC / "admin.html", headers={"Cache-Control": "no-store"})
        if path in {"/static/theme.css", "/static/admin.css", "/static/admin.js", "/static/logout-guard.js", "/static/favicon.svg"}:
            return route.fulfill(path=STATIC / path.split("/")[-1])
        if not path.startswith("/api/admin/"):
            self.errors.append("Unexpected request: " + path)
            return route.abort()
        key = path.split("/")[-1]
        self.requests.append((req.method, key, parse_qs(url.query)))
        if key in self.paused:
            self.paused.remove(key)
            self.waiting.append(route)
            return
        if key in self.failures:
            return route.fulfill(status=503, json={"detail": "测试服务暂不可用"})
        if (req.method, key) in self.responses:
            return route.fulfill(json=self.responses[req.method, key])
        if key == "me":
            if not self.authenticated:
                return route.fulfill(status=401, json={"ok": False})
            return route.fulfill(json={"admin": {"username": self.username, "totp_enabled": True}})
        if key == "overview":
            return route.fulfill(json={
                "users": {"total": 128, "active": 125, "disabled": 3},
                "storage": {"used_bytes": 9 * 1024**3, "quota_bytes": 10 * 1024**3},
                "generated_at": "2026-01-23T01:35:00Z",
                "dependencies": [{"provider": "本地", "domain": "测试", "status": "available"}],
            })
        if key == self.user["id"]:
            return route.fulfill(json={"user": self.user})
        if key.startswith("byok-"):
            return route.fulfill(json={"feature": {"enabled": False}})
        if key == "invite-policy":
            if req.method == "POST":
                payload = req.post_data_json or {}
                return route.fulfill(json={
                    "ok": True,
                    "policy": {
                        "invite_required": bool(payload.get("invite_required", False)),
                        "source": "database",
                        "updated_at": "2026-12-19T01:30:00Z",
                    },
                })
            return route.fulfill(json={
                "ok": True,
                "policy": {"invite_required": True, "source": "default"},
            })
        if key == "invites" and req.method == "POST":
            return route.fulfill(json={"ok": True, "code": "synthetic-only"})
        if req.method != "GET":
            self.errors.append("Unexpected mutation: " + key)
            return route.abort()
        rows = {
            "users": [self.user],
            "audits": [{"action": "user.status", "target_display_name": LONG,
                        "reason": "本地测试", "details": {"note": LONG, "password": "hidden-value"}}],
            "invites": [{"label": "测试邀请码", "id": "synthetic", "max_uses": 5}],
            "conversations": [{"id": "test", "title": "测试会话"}],
            "messages": [{"body": LONG, "direction": "outgoing"}],
            "media": [{"original_filename": LONG, "status": "pending"}],
        }.get(key, [])
        payload = {"items": rows, "total": 101}
        if key == "invites":
            payload["policy"] = {"invite_required": True, "source": "default"}
        return route.fulfill(json=payload)

    def open(self, view):
        self.page.goto(ORIGIN + "/admin#/" + view)
        if self.authenticated:
            self.page.locator("#admin-view-" + view).wait_for()
            self.page.locator(".admin-view:visible .admin-loading").first.wait_for(state="hidden")
        else:
            self.page.locator("#admin-login-form").wait_for()
        return self.page


@unittest.skipUnless(sync_playwright, "Optional Playwright dependency missing")
class AdminLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        engine = os.getenv("XBLY_LAYOUT_ENGINE", "webkit")
        browser = {"webkit": pw.webkit, "chromium": pw.chromium}[engine]
        exe = os.getenv("XBLY_WEBKIT_EXE") if engine == "webkit" else None
        exe = exe or browser.executable_path
        if not Path(exe).is_file():
            raise unittest.SkipTest("Missing installed Playwright browser: " + engine)
        cls.browser = browser.launch(executable_path=exe)
        cls.addClassCleanup(cls.browser.close)

    def fixture(self, *args):
        f = OfflineAdmin(self.browser, *args)
        self.addCleanup(self.assertEqual, f.errors, [])
        self.addCleanup(f.page.context.close)
        return f

    def assert_fits(self, p):
        self.assertEqual(p.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
        self.assertEqual(p.locator('[aria-busy="true"]:visible').count(), 0)

    def test_small_login_fits_and_invalid_form_stays_local(self):
        f = self.fixture(320, 568)
        f.authenticated = False
        p = f.open("users")
        self.assertTrue(p.locator(".admin-skip-link").is_hidden())
        submit = p.locator("#admin-login-submit")
        box = submit.bounding_box()
        self.assertLessEqual(box["y"] + box["height"], 568)
        submit.click()
        self.assertIn("账号", p.locator("#admin-login-message").inner_text())
        self.assertEqual(p.evaluate("document.activeElement.id"), "admin-username")
        self.assertFalse(any(method == "POST" for method, *_ in f.requests))
        self.assert_fits(p)

    def test_restoring_session_skips_login_and_blocks_early_submission(self):
        f = self.fixture(1366, 820, False)
        f.paused.add("me")
        p = f.page
        with p.expect_request("**/api/admin/me"):
            p.goto(ORIGIN + "/admin#/users")
        self.assertFalse(p.locator("#admin-login-form").is_visible())
        self.assertFalse(p.locator("#admin-shell").is_visible())
        self.assertFalse(p.locator(".admin-skip-link").is_visible())
        self.assertEqual(p.get_by_role("heading", level=1).count(), 1)
        self.assertTrue(p.locator("#admin-boot [role=status]").is_visible())
        p.locator("#admin-login-form").evaluate("form => form.requestSubmit()")
        self.assertEqual(p.locator("#admin-login-message").text_content(), "")
        f.waiting.pop().fulfill(json={"admin": {"username": f.username}})
        p.locator("#admin-user-table button.admin-button").first.wait_for()
        self.assertFalse(p.locator("#admin-boot").is_visible())
        self.assertFalse(p.locator("#admin-login-form").is_visible())
        self.assertTrue(p.locator(".admin-skip-link").is_visible())
        self.assertEqual([key for _, key, _ in f.requests], ["me", "users"])
        self.assert_fits(p)

    def test_slow_session_check_settles_before_login_becomes_editable(self):
        for status in (401, 503):
            with self.subTest(status=status):
                f = self.fixture(320, 568)
                f.authenticated = False
                f.paused.add("me")
                p = f.page
                with p.expect_request("**/api/admin/me"):
                    p.goto(ORIGIN + "/admin")
                self.assertFalse(p.locator("#admin-username").is_visible())
                self.assertTrue(p.locator("#admin-boot").is_visible())
                f.waiting.pop().fulfill(status=status, json={"detail": "测试服务暂不可用"})
                p.locator("#admin-login-form").wait_for()
                self.assertFalse(p.locator("#admin-boot").is_visible())
                self.assertFalse(p.locator("#admin-shell").is_visible())
                self.assertEqual(bool(p.locator("#admin-login-message").inner_text()), status == 503)
                p.locator("#admin-username").fill("local-demo")
                p.locator("#admin-password").fill("synthetic")
                self.assertEqual(p.locator("#admin-username").input_value(), "local-demo")
                self.assertTrue(p.locator("#admin-password").input_value())
                self.assertEqual([key for _, key, _ in f.requests], ["me"])
                self.assert_fits(p)

    def test_drawer_current_item_keyboard_and_skip_link(self):
        f = self.fixture()
        p = f.open("users")
        toggle = p.locator("#admin-sidebar-toggle")
        toggle.click()
        current = p.locator('[data-admin-view="users"]')
        self.assertTrue(current.evaluate("el => document.activeElement === el"))
        tops = p.locator("[data-admin-view]").evaluate_all(
            "items => items.map(item => item.getBoundingClientRect().top)"
        )
        self.assertEqual(len(set(tops)), 5)
        current.click()
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")
        toggle.click()
        p.locator("#admin-sidebar-close").focus()
        p.keyboard.press("Shift+Tab")
        self.assertTrue(p.locator('[data-admin-view="security"]').evaluate("el => el === document.activeElement"))
        p.keyboard.press("Escape")
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")
        self.assertTrue(toggle.evaluate("el => el === document.activeElement"))
        p.locator(".admin-skip-link").focus()
        p.keyboard.press("Enter")
        self.assertTrue(p.url.endswith("#/users"))
        self.assertEqual(p.evaluate("document.activeElement.id"), "admin-content")
        self.assert_fits(p)

    def test_compact_quick_search_is_explicit_and_does_not_expose_the_query_in_navigation(self):
        f = self.fixture()
        p = f.open("overview")
        toggle = p.locator("#admin-search-toggle")
        search = p.locator("#admin-global-search")
        self.assertTrue(search.is_hidden())
        toggle.click()
        self.assertEqual(p.evaluate("document.activeElement.id"), "admin-global-search")
        search.fill("  demo-347  ")
        search.press("Escape")
        self.assertTrue(search.is_hidden())
        self.assertEqual(p.evaluate("document.activeElement.id"), "admin-search-toggle")
        self.assertFalse(any(path == "users" for _, path, _ in f.requests))
        toggle.press("Enter")
        search.press("Enter")
        p.locator("#admin-user-table tbody").wait_for()
        self.assertEqual([q.get("search") for _, k, q in f.requests if k == "users"], [["demo-347"]])
        self.assertEqual(p.url, ORIGIN + "/admin#/users")
        self.assertEqual(p.locator("#admin-user-query").input_value(), "demo-347")
        self.assertTrue(toggle.is_hidden())
        self.assertTrue(search.is_hidden())
        self.assert_fits(p)

    def test_large_text_adapts_to_table_space_and_preserves_the_logout_button(self):
        f = self.fixture(1101, 820, False)
        f.username = LONG
        p = f.open("overview")
        p.evaluate("document.documentElement.style.fontSize = '150%'")
        for width in (981, 1101, 1181, 1280):
            p.set_viewport_size({"width": width, "height": 820})
            self.assert_fits(p)
            self.assertTrue(p.locator("#admin-logout").evaluate("e => e.getBoundingClientRect().right <= innerWidth"))
        p.locator('[data-admin-view="users"]').click()
        row = p.locator("#admin-user-table tbody tr")
        row.wait_for()
        p.set_viewport_size({"width": 981, "height": 768})
        self.assertTrue(row.locator(".admin-row-toggle").is_visible())
        self.assertIn(USER["id"], row.inner_text())
        self.assert_fits(p)
        p.set_viewport_size({"width": 1480, "height": 900})
        self.assertTrue(row.locator(".admin-row-toggle").is_hidden())
        self.assertEqual(row.locator("td:visible").count(), 7)
        self.assert_fits(p)

    def test_unlocked_mobile_session_keeps_lock_action_visible_without_opening_sensitive_data(self):
        f = self.fixture(320, 568)
        until = f.page.evaluate("new Date(Date.now() + 120000).toISOString()")
        f.responses["GET", "me"] = {
            "admin": {"username": f.username, "totp_enabled": True, "sensitive_unlocked_until": until},
        }
        f.responses["POST", "lock"] = {"ok": True}
        p = f.open("overview")
        lock = p.locator("#admin-lock-sensitive")
        self.assertIn("剩余", p.locator("#admin-unlock-status").inner_text())
        self.assertTrue(lock.is_visible())
        self.assert_fits(p)
        lock.click()
        lock.wait_for(state="hidden")
        self.assertTrue(p.locator("#admin-unlock-status").is_hidden())
        self.assertEqual([(m, k) for m, k, _ in f.requests if m != "GET"], [("POST", "lock")])
        self.assert_fits(p)

    def test_long_names_in_detail_tabs_and_layout_breakpoints(self):
        for width, height in [(320, 568), (375, 812), (844, 390), (1024, 768), (1440, 900)]:
            with self.subTest(width=width):
                f = self.fixture(width, height, width < 981)
                f.user.update(display_name=LONG, upstream_uid=LONG)
                f.username = LONG
                p = f.open("users")
                if width == 844:
                    p.evaluate("""() => {
                        for (const side of ["left", "right"]) {
                            document.documentElement.style.setProperty("--admin-safe-" + side, "44px");
                        }
                    }""")
                if width < 981:
                    fonts = p.locator("input:visible, select:visible").evaluate_all(
                        "els => els.map(e => parseFloat(getComputedStyle(e).fontSize))"
                    )
                    self.assertGreaterEqual(min(fonts), 16)
                    self.assertGreaterEqual(p.locator("#admin-refresh").bounding_box()["height"], 44)
                self.assert_fits(p)
                p.locator("#admin-user-table button.admin-button").click()
                p.locator(".admin-user-profile-header").wait_for()
                self.assert_fits(p)
                sections = p.locator("#admin-user-section")
                tabs = p.locator("#admin-user-tabs")
                self.assertNotEqual(sections.is_visible(), tabs.is_visible())
                self.assertEqual(sections.locator("option").count(), 8)
                if width < 981:
                    self.assertTrue(sections.is_visible())
                    self.assertGreaterEqual(sections.bounding_box()["height"], 44)
                    self.assertIn("12,345", sections.locator('[value="messages"]').inner_text())
                if width == 1440:
                    self.assertTrue(tabs.is_visible())
                for tab in ("media", "agent", "credentials"):
                    if sections.is_visible():
                        sections.select_option(tab)
                    else:
                        p.locator("#admin-user-tab-" + tab).click()
                    self.assertEqual(sections.input_value(), tab)
                    self.assertEqual(tabs.locator('[aria-selected="true"]').get_attribute("data-user-tab"), tab)
                    p.locator("#admin-user-detail-content .admin-loading").wait_for(state="hidden")
                    self.assert_fits(p)
                p.locator("#admin-user-detail-close").click()
                self.assert_fits(p)

    def test_selected_user_section_follows_resizing_and_keyboard_without_reloading(self):
        f = self.fixture(1440, 900, False)
        p = f.open("users")
        p.locator("#admin-user-table button.admin-button").click()
        p.locator(".admin-user-profile-header").wait_for()
        tabs = p.locator("#admin-user-tabs")
        tabs.locator('[data-user-tab="profile"]').press("ArrowRight")
        p.get_by_text("查看消息", exact=True).wait_for()
        requests = len(f.requests)
        p.set_viewport_size({"width": 390, "height": 844})
        sections = p.locator("#admin-user-section")
        sections.wait_for()
        self.assertEqual(sections.input_value(), "messages")
        self.assertFalse(tabs.is_visible())
        self.assertEqual(len(f.requests), requests)
        sections.select_option("media")
        p.set_viewport_size({"width": 1440, "height": 900})
        tabs.wait_for()
        self.assertEqual(tabs.locator('[aria-selected="true"]').get_attribute("data-user-tab"), "media")
        self.assertEqual(tabs.locator('[tabindex="0"]').count(), 1)
        self.assertFalse(sections.is_visible())

    def test_modal_feedback_pending_guard_and_cancel_cleanup(self):
        f = self.fixture()
        p = f.open("users")
        opener = p.locator("#admin-user-login-open")
        opener.click()
        modal = p.locator("#admin-user-login-dialog")
        phone = modal.locator("input")
        self.assertEqual(modal.locator("textarea").count(), 0)
        submit = modal.locator("button[type=submit]")
        cancel = modal.locator("#admin-user-login-cancel")
        submit.click()
        notice = modal.locator('[role="alert"]')
        self.assertIn("手机号", notice.inner_text())
        self.assertEqual(phone.get_attribute("aria-invalid"), "true")
        phone.fill("123")
        submit.click()
        self.assertIn("完整手机号", notice.inner_text())
        self.assertEqual(phone.get_attribute("aria-invalid"), "true")
        self.assertFalse(any(method == "POST" for method, *_ in f.requests))
        f.paused.add("user-login")
        phone.fill("00000000000")
        with p.expect_request("**/api/admin/user-login"):
            submit.click()
        self.assertTrue(cancel.is_disabled())
        p.keyboard.press("Escape")
        self.assertTrue(modal.is_visible())
        f.waiting.pop().fulfill(status=503, json={"detail": "合成错误"})
        notice.wait_for()
        self.assertEqual(notice.inner_text(), "合成错误")
        self.assertEqual(sum(method == "POST" for method, *_ in f.requests), 1)
        self.assert_fits(p)
        cancel.click()
        opener.click()
        self.assertEqual(phone.input_value(), "")
        self.assertEqual(notice.text_content(), "")

    def test_quota_and_invite_validation_and_one_time_cleanup(self):
        f = self.fixture(568, 320)
        p = f.open("users")
        p.locator("#admin-user-table button.admin-button").click()
        p.get_by_text("调整媒体额度", exact=True).click()
        p.locator("#admin-user-media-quota-mib").fill("1")
        p.locator("#admin-user-media-quota-submit").click()
        self.assertIn("不能低于", p.locator("dialog[open] [role=alert]").inner_text())
        self.assert_fits(p)
        p.locator("#admin-user-media-quota-cancel").click()
        f.open("invites")
        submit = p.locator("#admin-invite-create-submit")
        self.assertFalse(submit.is_visible())
        p.locator("#admin-invite-compose-toggle").click()
        p.locator("#admin-invite-expires").fill("2001-01-01T00:01")
        submit.click()
        self.assertIn("失效时间", p.locator("#admin-invite-create-form [role=alert]").inner_text())
        self.assertFalse(any(method == "POST" for method, *_ in f.requests))
        p.locator("#admin-invite-expires").fill("")
        submit.click()
        code = p.locator("#admin-created-invite-code")
        code.wait_for()
        self.assertEqual(code.input_value(), "synthetic-only")
        self.assertFalse(submit.is_visible())
        p.locator("#admin-close-invite-result").click()
        p.wait_for_function("document.getElementById('admin-created-invite-code').value === ''")
        self.assert_fits(p)

    def test_invite_list_is_first_and_disclosures_preserve_drafts_without_writes(self):
        f = self.fixture(390, 844)
        p = f.open("invites")
        row = p.locator("#admin-invite-table tbody tr")
        requests = f.requests.copy()
        self.assertLess(row.bounding_box()["y"] + row.bounding_box()["height"], 844)
        self.assertEqual(row.locator("td:visible").count(), 5)
        self.assertIn("长期有效", row.inner_text())
        row.locator(".admin-row-toggle").click()
        self.assertEqual(row.locator("td:visible").count(), 7)
        toggle = p.locator("#admin-invite-compose-toggle")
        toggle.click()
        self.assertEqual(p.evaluate("document.activeElement.id"), "admin-invite-label")
        field = p.locator("#admin-invite-label")
        field.fill("内部测试")
        field.press("Escape")
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")
        self.assertEqual(p.evaluate("document.activeElement.id"), "admin-invite-compose-toggle")
        toggle.click()
        self.assertEqual(field.input_value(), "内部测试")
        self.assertEqual(f.requests, requests)
        self.assert_fits(p)

    def test_logout_masks_other_tabs_and_blocks_restore_until_retry(self):
        f = self.fixture()
        p = f.open("overview")
        other = p.context.new_page()
        other.set_default_timeout(5000)
        other.route("**/*", f.route)
        other.goto(p.url)
        other.locator("#admin-shell").wait_for()
        f.failures.add("logout")
        p.locator("#admin-logout").click()
        retry = p.locator("#admin-logout-retry:enabled")
        retry.wait_for()
        self.assertIn("尚未确认退出", p.locator("#admin-login-message").inner_text())
        self.assertTrue(p.locator(".admin-skip-link").is_hidden())
        p.set_viewport_size({"width": 320, "height": 568})
        p.evaluate("document.documentElement.style.fontSize='200%'")
        self.assertFalse(p.locator("#admin-login-submit").is_visible())
        self.assertTrue(p.get_by_role("heading", name="退出管理端").is_visible())
        self.assertTrue(retry.evaluate("b => b.getBoundingClientRect().bottom <= innerHeight"))
        other.locator("#admin-logout-retry").wait_for()
        self.assertFalse(other.locator("#admin-shell").is_visible())
        f.requests.clear()
        p.reload()
        retry.wait_for()
        self.assertFalse(p.locator("#admin-shell").is_visible())
        self.assertFalse(f.requests)
        f.failures.clear()
        f.responses["POST", "logout"] = {"ok": True}
        retry.click()
        p.locator("#admin-logout-retry").wait_for(state="hidden")
        other.locator("#admin-logout-retry").wait_for(state="hidden")
        self.assertEqual(f.requests, [("POST", "logout", {})])
        self.assertFalse(p.locator("#admin-login-submit").evaluate("el => el.inert"))
        self.assertTrue(p.locator("#admin-login-submit").is_visible())

    def test_invite_policy_conflicting_ack_requires_a_fresh_read(self):
        f = self.fixture()
        f.responses["POST", "invite-policy"] = {"ok": True, "policy": {"invite_required": True}}
        p = f.open("invites")
        switch = p.locator("#admin-invite-policy-control").get_by_role("switch")
        self.assertTrue(switch.is_checked())
        switch.focus()
        p.keyboard.press("Space")
        with p.expect_response(lambda r: r.request.method == "GET" and urlsplit(r.url).path.endswith("/invites")):
            p.locator("#admin-invite-policy-submit").click()
        switch.wait_for()
        self.assertTrue(switch.is_checked())
        self.assertEqual(p.locator("#admin-toast").get_attribute("data-type"), "error")
        self.assertEqual(sum(m == "POST" and k == "invite-policy" for m, k, _ in f.requests), 1)

    def test_failed_invite_refresh_does_not_leave_a_stale_actionable_policy(self):
        f = self.fixture()
        p = f.open("invites")
        policy = p.locator("#admin-invite-policy-control")
        self.assertTrue(policy.get_by_role("switch").is_checked())
        f.failures.add("invites")
        p.locator("#admin-refresh").click()
        p.locator("#admin-invite-table .admin-error-panel").wait_for()
        self.assertTrue(policy.get_by_role("switch").is_hidden())
        self.assertIn("未更新", policy.inner_text())
        f.failures.clear()
        p.locator("#admin-refresh").click()
        policy.get_by_role("switch").wait_for()
        self.assertTrue(policy.get_by_role("switch").is_enabled())
        self.assertTrue(all(method == "GET" for method, *_ in f.requests))
        self.assert_fits(p)

    def test_retry_only_reads_and_no_success_on_partial_failure(self):
        for view, key in [("overview", "overview"), ("users", "users"),
                          ("invites", "invites"), ("audit", "audits"),
                          ("security", "byok-model-runner")]:
            with self.subTest(view=view):
                f = self.fixture()
                f.failures.add(key)
                p = f.open(view)
                area = p.locator("#admin-view-" + view)
                retry = area.locator(".admin-error-panel button")
                retry.wait_for()
                p.locator("#admin-refresh").click()
                p.locator("#admin-refresh[aria-busy=true]").wait_for(state="hidden")
                self.assertTrue(p.locator("#admin-toast").is_hidden())
                self.assertIn("重试", p.locator("#admin-page-updated").inner_text())
                f.failures.clear()
                retry.click()
                p.locator("#admin-toast").wait_for()
                self.assertIn("已刷新", p.locator("#admin-toast").inner_text())
                self.assertEqual(area.locator(".admin-error-panel").count(), 0)
                self.assertTrue(all(method == "GET" for method, *_ in f.requests))
                self.assert_fits(p)

    def test_late_response_preserves_new_query_and_focus(self):
        f = self.fixture()
        p = f.open("users")
        self.assertTrue(p.locator("#admin-global-search").is_hidden())
        field = p.locator("#admin-user-query")
        field.fill("旧条件")
        f.paused.add("users")
        with p.expect_request("**/api/admin/users?**"):
            field.press("Enter")
        field.fill("新草稿")
        f.waiting.pop().fulfill(json={"items": [], "total": 0})
        p.locator("#admin-user-table .admin-empty").wait_for()
        self.assertEqual(field.input_value(), "新草稿")
        self.assertTrue(field.evaluate("el => el === document.activeElement"))
        self.assert_fits(p)

    def test_paging_and_refresh_use_last_applied_filters_not_unsent_edits(self):
        for view, scope, key, field_id, parameter, initial, draft in (
            ("users", "user", "users", "admin-user-query", "search", "测试", "未提交"),
            ("invites", "invite", "invites", "admin-invite-status", "state", "active", "expired"),
            ("audit", "audit", "audits", "admin-audit-action", "action", "user.status", "user.quota"),
        ):
            with self.subTest(view=view):
                f = self.fixture(375, 812, True)
                p = f.open(view)
                field = p.locator("#" + field_id)
                change = field.select_option if scope == "invite" else field.fill
                submit = p.locator(f"#admin-{scope}-filter-form button[type=submit]")
                marker = p.locator(f"#admin-{scope}-draft")
                more = p.locator(f"#admin-{scope}-pagination button").last

                def check(page_number, expected):
                    more.wait_for()
                    request = [q for method, path, q in f.requests if path == key and method == "GET"][-1]
                    self.assertEqual(request["page"], [str(page_number)])
                    self.assertEqual(request.get(parameter, [""])[0], expected)

                change(initial)
                self.assertTrue(marker.is_visible())
                submit.click()
                check(1, initial)
                self.assertTrue(marker.is_hidden())
                change(draft)
                more.click()
                check(2, initial)
                p.locator("#admin-refresh").click()
                check(2, initial)
                self.assertTrue(marker.is_visible())
                self.assertEqual(field.input_value(), draft)
                submit.click()
                check(1, draft)
                p.locator(f"#admin-{scope}-filter-reset").click()
                check(1, "all" if scope == "invite" else "")
                self.assertTrue(marker.is_hidden())
                self.assertEqual(field.input_value(), "")
                self.assert_fits(p)

    def test_list_and_detail_copy_the_full_internal_id_not_the_uid_or_abbreviation(self):
        f = self.fixture(1440, 900, False)
        f.page.add_init_script("""window.copied = [];
            Object.defineProperty(navigator, "clipboard", {
                value: {writeText: async text => {window.copied.push(text)}}
            });""")
        p = f.open("users")
        row = p.locator("#admin-user-table tbody tr")
        self.assertIn("…", row.locator(".admin-id-short").inner_text())
        self.assertNotIn(USER["id"], row.inner_text())
        copy = row.locator(".admin-copy-id")
        self.assertIn(USER["id"], copy.get_attribute("aria-label"))
        requests = f.requests.copy()
        copy.click()
        self.assertEqual(p.evaluate("window.copied"), [USER["id"]])
        self.assertEqual(f.requests, requests)
        row.locator(".admin-button").click()
        p.locator(".admin-user-profile-header").wait_for()
        self.assertIn(USER["id"], p.locator("#admin-user-detail-subtitle").inner_text())
        p.locator("#admin-user-detail-subtitle .admin-copy-id").click()
        self.assertEqual(p.evaluate("window.copied"), [USER["id"], USER["id"]])
        self.assertTrue(all(method == "GET" for method, *_ in f.requests))
        self.assert_fits(p)

    def test_denied_clipboard_reveals_and_selects_the_full_id_for_manual_copy(self):
        f = self.fixture(1280, 820, False)
        f.page.add_init_script("""Object.defineProperty(navigator, "clipboard", {
            value: {writeText: async () => {throw new Error("disabled in test")}}
        });""")
        p = f.open("users")
        row = p.locator("#admin-user-table tbody tr")
        row.locator(".admin-copy-id").click()
        p.locator("#admin-toast").wait_for()
        self.assertIn(USER["id"], row.inner_text())
        self.assertEqual(p.evaluate("String(window.getSelection())"), USER["id"])
        self.assert_fits(p)

    def test_compact_user_rows_reveal_existing_fields_without_opening_user_detail(self):
        f = self.fixture(390, 844, True)
        p = f.open("users")
        row = p.locator("#admin-user-table tbody tr")
        toggle = row.locator(".admin-row-toggle")
        toggle.wait_for()
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")
        self.assertEqual(row.locator("td:visible").count(), 4)
        for label in (USER["display_name"], USER["id"], USER["upstream_uid"], "正常"):
            self.assertIn(label, row.inner_text())
        self.assertLess(row.bounding_box()["height"], 220)
        requests = f.requests.copy()
        toggle.focus()
        top = toggle.bounding_box()["y"]
        self.assertGreaterEqual(toggle.bounding_box()["height"], 44)
        toggle.press("Enter")
        self.assertEqual(toggle.get_attribute("aria-expanded"), "true")
        self.assertAlmostEqual(toggle.bounding_box()["y"], top, delta=1)
        self.assertEqual(row.locator("td:visible").count(), 7)
        for field in toggle.get_attribute("aria-controls").split():
            self.assertTrue(row.locator("#" + field).is_visible())
        self.assertIn("默认权限", row.inner_text())
        self.assertIn("额度", row.inner_text())
        self.assertIn("注册", row.inner_text())
        toggle.press("Space")
        self.assertNotIn("注册", row.inner_text())
        p.set_viewport_size({"width": 1366, "height": 844})
        self.assertFalse(toggle.is_visible())
        self.assertEqual(row.locator("td:visible").count(), 7)
        self.assertEqual(f.requests, requests)
        self.assert_fits(p)

    def test_compact_user_rows_keep_extra_permissions_and_quota_alerts_visible(self):
        f = self.fixture(320, 568, True)
        f.user.update(status="disabled", byok_model_runner_enabled=True,
                      media_pending_bytes=USER["media_quota_bytes"] - USER["media_used_bytes"])
        p = f.open("users")
        row = p.locator("#admin-user-table tbody tr")
        row.locator(".admin-row-toggle").wait_for()
        for label in ("已停用", "模型运行", "含预留已满"):
            self.assertIn(label, row.inner_text())
        self.assertNotIn("注册", row.inner_text())
        self.assertNotIn("额度已用尽", row.inner_text())
        self.assert_fits(p)

    def test_enlarged_type_keeps_filter_actions_and_ids_readable(self):
        f = self.fixture(320, 568, True)
        p = f.open("users")
        p.evaluate("document.documentElement.style.fontSize = '20px'")
        form = p.locator("#admin-user-filter-form")
        self.assertTrue(form.evaluate("""e=>e.scrollWidth <= e.clientWidth"""))
        for button in form.locator("button").all():
            self.assertGreaterEqual(button.bounding_box()["height"], 44)
            self.assertTrue(button.evaluate("""e=>{
                const r = document.createRange();
                r.selectNodeContents(e);
                return r.getClientRects().length === 1;
            }"""))
        identifier = p.locator("#admin-user-table td .admin-table-secondary").first
        self.assertIn(USER["id"], identifier.inner_text())
        self.assertTrue(identifier.evaluate("""e=> e.offsetHeight <= 3 * parseFloat(getComputedStyle(e).lineHeight) + 1"""))
        p.locator("#admin-user-table button.admin-button").click()
        p.locator("h2#admin-user-detail-title").wait_for()
        p.locator(".admin-user-profile-header").wait_for()
        picker = p.locator("#admin-user-section")
        picker.select_option("messages")
        p.locator("#admin-user-detail-content").get_by_text("查看消息", exact=True).wait_for()
        self.assertTrue(picker.evaluate("""e => {
            const style = getComputedStyle(e);
            const ctx = document.createElement('canvas').getContext('2d');
            ctx.font = style.fontSize + ' ' + style.fontFamily;
            return e.clientWidth - parseFloat(style.paddingLeft) - Math.max(24, parseFloat(style.paddingRight))
                >= ctx.measureText(e.selectedOptions[0].textContent).width;
        }"""))
        self.assert_fits(p)

    def test_browser_back_closes_admin_dialog_before_returning_to_previous_section(self):
        for view, opener in (
            ("invites", "#admin-invite-policy-control .admin-feature-switch"),
            ("security", "#admin-byok-model-runner-control .admin-feature-switch"),
            ("users", "#admin-user-login-open"),
        ):
            with self.subTest(view=view):
                f = self.fixture(1280, 800, False)
                p = f.open("overview")
                p.locator(f'#admin-navigation [data-admin-view="{view}"]').click()
                p.locator(opener).first.click()
                p.locator("dialog[open]").wait_for()
                p.go_back()
                p.locator("dialog[open]").wait_for(state="hidden")
                self.assertEqual(urlsplit(p.url).fragment, "/" + view)
                self.assertTrue(p.locator("#admin-view-" + view).is_visible())
                p.go_back()
                p.locator("#admin-view-overview").wait_for()
                self.assertTrue(all(method == "GET" for method, *_ in f.requests))

    def test_user_detail_back_forward_and_escape_keep_the_filtered_list_private(self):
        f = self.fixture(390, 844, True)
        p = f.open("users")
        field = p.locator("#admin-user-query")
        field.fill("测试条件")
        field.press("Enter")
        p.locator("#admin-user-pagination button").last.click()
        row = p.locator("#admin-user-table button.admin-button")
        row.click()
        p.locator(".admin-user-profile-header").wait_for()
        self.assertTrue(p.url.endswith("#/users/detail"))
        self.assertEqual(p.evaluate("history.state"), {"adminUserDetail": True})
        self.assertNotIn(USER["id"], p.url)
        self.assertNotIn(USER["display_name"], p.title())
        p.get_by_text("停用该用户", exact=True).click()
        self.assertEqual(p.evaluate("document.activeElement.id"), "admin-user-status-cancel")
        p.go_back()
        p.locator("#admin-user-status-dialog").wait_for(state="hidden")
        self.assertTrue(p.locator("#admin-user-detail").is_visible())
        p.go_back()
        row.wait_for()
        self.assertTrue(row.evaluate("e=>e===document.activeElement"))
        self.assertEqual(field.input_value(), "测试条件")
        self.assertIn("第 2 /", p.locator("#admin-user-pagination").inner_text())
        p.go_forward()
        p.locator(".admin-user-profile-header").wait_for()
        p.locator("#admin-user-section").select_option("media")
        p.locator("#admin-user-detail-content .admin-detail-filter select").first.select_option("failed")
        p.locator("#admin-user-detail-content .admin-detail-filter [type=submit]").click()
        p.wait_for_function("ADMIN_STATE.detailFilters.mediaState === 'failed'")
        p.locator("#admin-user-detail-close").focus()
        p.keyboard.press("Escape")
        row.wait_for()
        row.click()
        p.locator(".admin-user-profile-header").wait_for()
        self.assertEqual(p.evaluate("ADMIN_STATE.detailFilters.mediaState"), "all")
        p.reload()
        row.wait_for()
        self.assertTrue(p.url.endswith("#/users"))
        self.assertTrue(p.locator("#admin-user-detail").is_hidden())
        self.assertTrue(all(method == "GET" for method, *_ in f.requests))
        self.assert_fits(p)

    def test_user_profile_and_status_require_matching_identity_and_confirmed_result(self):
        f = self.fixture(390, 844, True)
        p = f.open("users")
        row = p.locator("#admin-user-table button.admin-button")
        f.paused.add(USER["id"])
        with p.expect_request("**/api/admin/users/" + USER["id"]):
            row.click()
        f.waiting.pop().fulfill(json={"user": {"id": "wrong-user", "display_name": "不应渲染"}})
        p.locator("#admin-user-detail-content .admin-error-panel").wait_for()
        self.assertNotIn("不应渲染", p.locator("#admin-user-detail").inner_text())
        p.get_by_text("重新加载", exact=True).click()
        p.get_by_text("停用该用户", exact=True).click()
        p.keyboard.press("Enter")
        status = p.locator("#admin-user-status-dialog")
        status.wait_for(state="hidden")
        self.assertTrue(all(method == "GET" for method, *_ in f.requests))
        p.get_by_text("停用该用户", exact=True).click()
        f.paused.add("status")
        with p.expect_request("**/api/admin/users/*/status"):
            p.locator("#admin-user-status-submit").click()
        p.go_back()
        p.wait_for_function("location.hash === '#/users/detail'")
        self.assertTrue(status.is_visible())
        f.waiting.pop().fulfill(json={"ok": True, "user": {**USER, "status": "active"}})
        status.get_by_text("未确认修改结果，请取消并刷新用户详情后核对。", exact=True).first.wait_for()
        self.assertIn("停用该用户", p.locator("#admin-user-detail").inner_text())
        p.locator("#admin-user-status-cancel").click()
        p.locator("#admin-user-detail-close").click()
        row.wait_for()
        p.wait_for_function("document.activeElement.closest('#admin-user-table')")
        self.assertEqual([key for method, key, _ in f.requests if method == "POST"], ["status"])
        self.assert_fits(p)

    def test_shrinking_filtered_user_results_return_to_the_last_page_once(self):
        f = self.fixture(390, 844, True)
        requests = []

        def shrinking_results(r):
            query = parse_qs(urlsplit(r.request.url).query)
            page = int(query["page"][0])
            limit = int(query["limit"][0])
            requests.append((page, query.get("status"), query.get("search")))
            removed = f.user["status"] == "disabled"
            other = {**USER, "id": "other", "display_name": "仍在列表"}
            rows = [other] if page == 1 else [] if removed else [f.user]
            r.fulfill(json={"ok": True, "items": rows, "page": page, "limit": limit,
                            "total": limit if removed else limit + 1})

        f.page.route("**/api/admin/users?*", shrinking_results)
        p = f.open("users")
        p.locator("#admin-user-status").select_option("active")
        p.locator("#admin-user-filter-form button[type=submit]").click()
        p.locator("#admin-user-pagination").get_by_text("下一页").click()
        p.locator("#admin-user-table").get_by_text(USER["display_name"], exact=True).wait_for()
        query = p.locator("#admin-user-query")
        query.fill("尚未筛选")
        p.locator("#admin-user-table button.admin-button").click()
        p.get_by_text("停用该用户", exact=True).click()
        f.paused.add("status")
        with p.expect_request("**/api/admin/users/*/status"):
            p.locator("#admin-user-status-submit").click()
        f.user["status"] = "disabled"
        f.waiting.pop().fulfill(json={"ok": True, "user": f.user})
        p.locator("#admin-user-status-dialog").wait_for(state="hidden")
        p.locator("#admin-user-detail-close").click()
        p.locator("#admin-user-table").get_by_text("仍在列表", exact=True).wait_for()
        self.assertEqual([x[0] for x in requests], [1, 1, 2, 2, 1])
        self.assertEqual(requests[-2:], [(2, ["active"], None), (1, ["active"], None)])
        self.assertIn("第 1 / 1 页", p.locator("#admin-user-pagination").inner_text())
        self.assertEqual(query.input_value(), "尚未筛选")
        self.assertTrue(query.evaluate("el => el === document.activeElement"))
        self.assertEqual([key for method, key, _ in f.requests if method == "POST"], ["status"])
        self.assert_fits(p)

    def test_return_to_conversations_preserves_page_across_refresh(self):
        f = self.fixture()
        p = f.open("users")
        p.locator("#admin-user-table button.admin-button").click()
        p.locator("#admin-user-section").select_option("messages")
        p.locator("#admin-user-detail-pagination").get_by_text("下一页").click()
        p.get_by_text("查看消息", exact=True).click()
        p.get_by_text("返回会话列表", exact=True).click()
        p.get_by_text("查看消息", exact=True).wait_for()
        p.locator("#admin-refresh").click()
        p.locator("#admin-toast").wait_for()
        for _, key, params in f.requests[-3::2]:
            self.assertEqual(key, "conversations")
            self.assertEqual(params["page"], ["2"])
        self.assert_fits(p)

    def open_archive_section(self, f, tab):
        f.user.update(chat_retention_mode="manual", chat_retention_days=180)
        p = f.open("users")
        p.locator("#admin-user-table button.admin-button").click()
        p.get_by_text("长期保留", exact=True).first.wait_for(state="attached")
        section = p.locator("#admin-user-section")
        if section.is_visible():
            section.select_option(tab)
        else:
            p.locator("#admin-user-tab-" + tab).click()
        p.locator("#admin-user-detail-content table tbody tr").first.wait_for()
        return p

    def test_conversation_counts_are_distinct_from_unread_without_fetching_transcripts(self):
        for width in (320, 390, 768, 1024, 1440):
            with self.subTest(width=width):
                f = self.fixture(width, 820, width < 900)
                f.responses["GET", "conversations"] = {"items": [
                    {"id": "first", "title": "示例会话", "peer_upstream_uid": "12345678",
                     "sent_count": 12567, "received_count": 123, "unread_count": 5,
                     "last_message_at": USER["created_at"]},
                    {"id": "second", "title": LONG, "peer_upstream_uid": "12345678901234567890",
                     "sent_count": 0, "received_count": 0, "unread_count": 0},
                ], "total": 2}
                p = self.open_archive_section(f, "messages")
                table = p.locator(".admin-conversation-list table")
                self.assertEqual(table.locator("th").all_text_contents()[2:5], ["发送数量", "接收数量", "未读数量"])
                for name, expected in (("sent", "12,567"), ("received", "123"), ("unread", "5")):
                    values = table.locator("td.admin-peer-" + name)
                    self.assertEqual(values.all_text_contents(), [expected, "0"])
                    self.assertTrue(values.first.is_visible())
                self.assertFalse(any(key == "messages" for _, key, _ in f.requests))
                self.assert_fits(p)

    def media_fixture(self, f, extra=0):
        frame = {
            "id": "photo", "original_filename": "示例照片.jpg", "kind": "image",
            "content_type": "image/jpeg", "size_bytes": 345678,
            "conversation_title": "示例会话", "conversation_peer_upstream_uid": "12345678",
            "thumbnail_available": True, "download_available": True,
            "status": "available", "retention_mode": "manual",
        }
        items = [
            frame,
            dict(frame, id="video", original_filename="片段.mp4", kind="video",
                 content_type="video/mp4", thumbnail_available=False),
            dict(frame, id="deleted", original_filename=LONG + ".jpg", status="deleted",
                 thumbnail_available=False, download_available=False),
            dict(frame, id="special", original_filename="定期保存的文件", kind="file",
                 content_type="application/octet-stream", thumbnail_available=False,
                 retention_mode="timed", retention_expires_at=USER["last_login_at"]),
            *(dict(frame, id=f"more-{i}") for i in range(extra)),
        ]
        f.responses["GET", "media"] = {"items": items, "total": len(items)}
        f.responses["POST", "access"] = {"ok": True, "url": ORIGIN + "/test-original.jpg",
                                         "media": frame, "expires_in": 300}
        previews = []
        originals = []

        def image(route, log):
            log.append(urlsplit(route.request.url).path)
            route.fulfill(content_type="image/svg+xml", body=(
                '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="960" viewBox="0 0 1280 960">'
                '<rect width="1280" height="960" fill="#bedbf1"/>'
                '<circle cx="810" cy="240" r="90" fill="#fff3cf"/>'
                '<path d="M0 580L460 320L880 520L1280 370V960H0Z" fill="#6f879e"/>'
                '<path d="M0 530L770 730L1280 530V960H0Z" fill="#365c75"/></svg>'
            ))

        f.page.route("**/thumbnail", lambda route: image(route, previews))
        f.page.route("**/test-original.jpg", lambda route: image(route, originals))
        return previews, originals

    def test_media_thumbnail_is_lazy_and_opens_only_the_requested_original(self):
        for width in (320, 390, 768, 1440):
            with self.subTest(width=width):
                f = self.fixture(width, 820, width < 900)
                previews, originals = self.media_fixture(f, extra=30)
                p = self.open_archive_section(f, "media")
                table = p.locator(".admin-media-list")
                buttons = table.locator(".admin-media-thumb")
                self.assertEqual(buttons.count(), 31)
                p.wait_for_function("document.querySelector('.admin-media-thumb img')?.naturalWidth > 0")
                self.assertIn("/api/admin/users/" + USER["id"] + "/media/photo/thumbnail", previews)
                self.assertNotIn("/media/more-29/thumbnail", " ".join(previews))
                self.assertFalse(originals)
                self.assertFalse(any(key == "access" for _, key, _ in f.requests))
                self.assertEqual(table.locator("td.admin-file-retention").first.inner_text(), "长期保留")
                self.assertTrue(table.locator(".admin-file-open button").nth(2).is_disabled())
                self.assert_fits(p)
                buttons.first.click()
                zoom = p.locator("#admin-media-zoom")
                zoom.wait_for()
                self.assertEqual(originals, ["/test-original.jpg"])
                self.assertEqual([m for m, key, _ in f.requests if key == "access"], ["POST"])
                self.assertEqual(p.locator("#admin-media-title").inner_text(), "示例照片.jpg")
                self.assertIn("示例会话", p.locator("#admin-media-description").inner_text())
                preview = p.locator("#admin-media-preview")
                self.assertTrue(preview.evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
                zoom.click()
                self.assertEqual(zoom.inner_text(), "适应窗口")
                self.assertTrue(preview.evaluate("el => el.scrollWidth > el.clientWidth"))
                zoom.click()
                self.assertTrue(preview.evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
                p.keyboard.press("Escape")
                p.locator("#admin-media-dialog").wait_for(state="hidden")
                self.assertEqual(preview.locator("[src]").count(), 0)
                self.assertTrue(buttons.first.evaluate("b => b === document.activeElement"))
                buttons.last.scroll_into_view_if_needed()
                p.wait_for_function("Array.from(document.querySelectorAll('.admin-media-thumb img')).at(-1)?.naturalWidth > 0")
                self.assertTrue(any(path.endswith("/media/more-29/thumbnail") for path in previews))
                self.assert_fits(p)

    def test_media_thumbnail_and_late_original_are_discarded_on_section_change(self):
        f = self.fixture(390, 844)
        _, originals = self.media_fixture(f)
        f.paused.add("access")
        p = self.open_archive_section(f, "media")
        thumb = p.locator(".admin-media-thumb img[src]").element_handle()
        with p.expect_request("**/media/photo/access"):
            p.locator(".admin-media-thumb").click()
        p.locator("#admin-user-section").select_option("messages")
        p.locator(".admin-conversation-list table").wait_for()
        self.assertIsNone(thumb.get_attribute("src"))
        with p.expect_response("**/media/photo/access"):
            f.waiting.pop().fulfill(json=f.responses["POST", "access"])
        p.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        self.assertFalse(originals)
        self.assertTrue(p.locator("#admin-media-dialog").is_hidden())
        self.assertEqual(p.locator("#admin-media-preview [src]").count(), 0)
        self.assert_fits(p)

    def test_media_thumbnails_resume_after_session_check_without_losing_the_row(self):
        f = self.fixture(390, 844)
        previews, originals = self.media_fixture(f, extra=16)
        p = self.open_archive_section(f, "media")
        thumb = p.locator(".admin-media-thumb img").last
        thumb.scroll_into_view_if_needed()
        p.wait_for_function("Array.from(document.querySelectorAll('.admin-media-thumb img')).at(-1)?.naturalWidth > 0")
        position = thumb.bounding_box()["y"]
        visibility = """hidden => {
          Object.defineProperty(document, 'hidden', { configurable: true, value: hidden });
          document.dispatchEvent(new Event('visibilitychange'));
        }"""
        p.evaluate(visibility, True)
        self.assertEqual(p.locator(".admin-media-thumb img[src]").count(), 0)
        f.paused.add("me")
        with p.expect_request("**/api/admin/me"):
            p.evaluate(visibility, False)
        self.assertEqual(p.locator(".admin-media-thumb img[src]").count(), 0)
        f.waiting.pop().fulfill(json={"admin": {"username": f.username, "totp_enabled": True}})
        p.wait_for_function("Array.from(document.querySelectorAll('.admin-media-thumb img')).at(-1)?.naturalWidth > 0")
        self.assertAlmostEqual(thumb.bounding_box()["y"], position, delta=2)
        self.assertEqual(sum(path.endswith("/media/more-15/thumbnail") for path in previews), 2)
        self.assertFalse(originals)
        self.assert_fits(p)

    def test_failed_thumbnail_offers_inline_retry_without_fetching_the_original(self):
        f = self.fixture(390, 844)
        previews, originals = self.media_fixture(f)
        f.page.route("**/thumbnail", lambda route: route.fulfill(status=503), times=1)
        p = self.open_archive_section(f, "media")
        retry = p.get_by_role("button", name="重试预览", exact=True)
        retry.wait_for(timeout=2500)
        self.assertTrue(p.get_by_text("查看原图", exact=True).is_visible())
        self.assertFalse(originals)
        self.assert_fits(p)
        retry.click()
        p.wait_for_function("document.querySelector('.admin-media-thumb img')?.naturalWidth > 0")
        self.assertEqual(len(previews), 1)
        self.assertFalse(originals)
        self.assertFalse(any(key == "access" for _, key, _ in f.requests))
        self.assertEqual(retry.count(), 0)
        self.assert_fits(p)

    def test_media_thumbnail_error_keeps_manual_access_but_rejects_wrong_original(self):
        f = self.fixture()
        _, originals = self.media_fixture(f)
        f.page.route("**/thumbnail", lambda route: route.fulfill(status=415))
        f.responses["POST", "access"]["media"] = {"id": "another"}
        p = self.open_archive_section(f, "media")
        p.locator(".admin-media-thumb").wait_for(state="detached")
        p.get_by_text("查看原图", exact=True).click()
        p.get_by_text("返回的文件与所选媒体不一致", exact=False).wait_for()
        self.assertTrue(p.locator("#admin-media-dialog").is_hidden())
        self.assertFalse(originals)
        self.assert_fits(p)

    def open_conversation(self, f, index=0):
        p = f.open("users")
        p.locator("#admin-user-table button.admin-button").click()
        section = p.locator("#admin-user-section")
        if section.is_visible():
            section.select_option("messages")
        else:
            p.locator("#admin-user-tab-messages").click()
        p.get_by_text("查看消息", exact=True).nth(index).click()
        p.locator("#admin-user-detail-content table").wait_for()
        return p

    def message_image_fixture(self, f):
        previews, originals = self.media_fixture(f)
        f.responses["GET", "conversations"] = {"items": [
            {"id": "test", "title": "示例会话"}, {"id": "next", "title": "其他会话"}
        ], "total": 2}
        frame = f.responses["POST", "access"]["media"]
        frame.update(message_id="m1", conversation_id="test")
        image = {"id": "m1", "conversation_id": "test", "direction": "incoming",
                 "message_type": "image", "status": "received", "body": "[图片]",
                 "preview_media_id": frame["id"], "occurred_at": USER["created_at"]}
        f.responses["GET", "messages"] = {"items": [
            image,
            dict(image, id="m2", body="这是一条图片说明", preview_media_id="captioned", direction="outgoing", status="sent"),
            dict(image, id="m3", status="revoked", preview_media_id="revoked"),
            dict(image, id="m4", message_type="flash", preview_media_id="flash"),
            dict(image, id="m5", preview_media_id=None, body=None,
                 metadata={"media_report": {"url": "https://untrusted.invalid/private.jpg"}}),
        ], "total": 5}
        return previews, originals

    def test_message_images_display_inline_and_open_the_correct_original(self):
        for width in (390, 1440):
            with self.subTest(width=width):
                f = self.fixture(width, 844, width < 900)
                previews, originals = self.message_image_fixture(f)
                p = self.open_conversation(f)
                cells = p.locator(".admin-message-list td.admin-message-content")
                buttons = cells.locator(".admin-media-thumb")
                self.assertEqual(buttons.count(), 2)
                p.wait_for_function("document.querySelector('.admin-media-thumb img')?.naturalWidth > 0")
                self.assertEqual(cells.first.inner_text().strip(), "")
                self.assertEqual(cells.nth(1).inner_text().strip(), "这是一条图片说明")
                self.assertIn("已撤回", cells.nth(2).inner_text())
                self.assertNotIn("无文字内容", cells.last.inner_text())
                self.assertTrue(all(path.split("/")[-2] in {"photo", "captioned"} for path in previews))
                self.assertFalse(originals)
                self.assertFalse(any(key in {"media", "access"} for _, key, _ in f.requests))
                self.assert_fits(p)
                buttons.first.click()
                p.locator("#admin-media-zoom").wait_for()
                self.assertEqual(p.locator("#admin-media-title").inner_text(), "示例照片.jpg")
                self.assertEqual(len(originals), 1)
                p.keyboard.press("Escape")
                p.locator("#admin-media-dialog").wait_for(state="hidden")
                self.assertTrue(buttons.first.evaluate("el => el === document.activeElement"))
                self.assert_fits(p)

    def test_archived_gif_face_uses_an_image_only_when_linked_to_a_real_preview(self):
        f = self.fixture(390, 844)
        previews, originals = self.message_image_fixture(f)
        frame = f.responses["POST", "access"]["media"]
        frame.update(original_filename="动画.gif", content_type="image/gif", kind="attachment")
        rows = f.responses["GET", "messages"]["items"]
        rows[:] = [
            dict(rows[0], message_type="face", body="[动画表情]"),
            dict(rows[1], message_type="face", preview_media_id=None, body="未归档的表情"),
        ]
        p = self.open_conversation(f)
        cells = p.locator(".admin-message-list td.admin-message-content")
        p.wait_for_function("document.querySelector('.admin-media-thumb img')?.naturalWidth > 0")
        self.assertEqual(cells.first.inner_text().strip(), "")
        self.assertEqual(cells.last.inner_text(), "未归档的表情")
        self.assertEqual(len(previews), 1)
        self.assertFalse(originals)
        cells.first.locator(".admin-media-thumb").click()
        p.locator("#admin-media-preview img").wait_for()
        self.assertEqual(p.locator("#admin-media-title").inner_text(), "动画.gif")
        self.assertEqual(len(originals), 1)

    def test_message_image_rejects_mismatched_and_late_originals(self):
        f = self.fixture(390, 844)
        _, originals = self.message_image_fixture(f)
        p = self.open_conversation(f)
        button = p.locator(".admin-message-list .admin-media-thumb").first
        frame = f.responses["POST", "access"]["media"]
        frame["message_id"] = "wrong"
        button.click()
        p.get_by_text("返回的文件与所选媒体不一致", exact=False).wait_for()
        self.assertFalse(originals)
        frame["message_id"] = "m1"
        f.paused.add("access")
        with p.expect_request("**/media/photo/access"):
            button.click()
        f.responses["GET", "messages"] = {"items": [{"conversation_id": "next", "body": "另一段会话"}], "total": 1}
        p.get_by_role("button", name="下一个会话").click()
        p.get_by_text("另一段会话", exact=True).wait_for()
        with p.expect_response("**/media/photo/access"):
            f.waiting.pop().fulfill(json=f.responses["POST", "access"])
        p.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        self.assertEqual(p.locator(".admin-media-thumb").count(), 0)
        self.assertTrue(p.locator("#admin-media-dialog").is_hidden())
        self.assertFalse(originals)
        self.assert_fits(p)

    def test_reading_archive_wraps_translates_and_never_previews_revoked_text(self):
        f = self.fixture(390, 844)
        long_body = "第一段\n第二段\n" + "一条比较长的本地消息。" * 40 + "结束。"
        f.responses["GET", "messages"] = {"items": [
            {"direction": "incoming", "message_type": "text", "status": "delivered",
             "body": long_body, "body_truncated": True, "occurred_at": USER["created_at"]},
            {"direction": "outgoing", "message_type": "image", "status": "revoked",
             "body": "撤回前正文不应展示"},
            {"message_type": "unknown-format", "status": "pending", "body": "第一行\n第二行"},
        ], "total": 3}
        p = self.open_conversation(f)
        messages = p.locator(".admin-message-list")
        rows = messages.locator("tbody tr")
        self.assertEqual(rows.count(), 3)
        self.assertIn("已送达", rows.first.inner_text())
        self.assertIn("图片", rows.nth(1).inner_text())
        self.assertIn("已撤回", rows.nth(1).inner_text())
        self.assertNotIn("撤回前", messages.text_content())
        self.assertIn("unknown-format", rows.last.inner_text())
        self.assertIn("第一行\n第二行", rows.last.inner_text())
        self.assertIn("仅返回部分正文", rows.first.inner_text())
        self.assertNotIn("结束。", messages.inner_text())
        toggle = rows.first.get_by_role("button", name="展开正文")
        requests = list(f.requests)
        toggle.click()
        self.assertEqual(rows.first.locator(".admin-message-text").text_content(), long_body)
        rows.first.get_by_role("button", name="收起正文").click()
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")
        self.assertEqual(requests, f.requests)
        for percent in (100, 125, 200):
            p.set_viewport_size({"width": 320, "height": 568})
            p.evaluate("z => document.documentElement.style.fontSize = z + '%'", percent)
            self.assert_fits(p)
            self.assertTrue(rows.evaluate_all("rows => rows.every(row => row.scrollWidth <= row.clientWidth + 1)"))

    def test_phone_switcher_remains_reachable_without_carrying_over_reading_position(self):
        f = self.fixture(390, 844)
        f.responses["GET", "conversations"] = {"items": [
            {"id": "first", "title": "第一条会话"}, {"id": "second", "title": "第二条会话"}
        ], "total": 2}
        f.responses["GET", "messages"] = {"items": [
            {"body": f"本地记录 {i}", "message_type": "text", "direction": "incoming"}
            for i in range(24)
        ], "total": 24}
        p = self.open_conversation(f)
        switcher = p.locator(".admin-conversation-header")
        p.wait_for_function("getComputedStyle(document.querySelector('.admin-conversation-header')).position === 'sticky'")
        p.evaluate("scrollTo(0, document.body.scrollHeight)")
        self.assertGreaterEqual(switcher.bounding_box()["y"], p.locator(".admin-topbar").bounding_box()["height"] - 1)
        f.responses["GET", "messages"] = {"items": [{"body": "新的首行"}] * 18, "total": 18}
        switcher.get_by_role("button", name="下一个会话").click()
        first = p.get_by_text("新的首行", exact=True).first
        first.wait_for()
        box = switcher.bounding_box()
        self.assertGreaterEqual(first.bounding_box()["y"], box["y"] + box["height"] - 1)
        self.assertLess(first.bounding_box()["y"], 500)
        self.assertNotIn("本地记录", p.locator(".admin-message-list").inner_text())
        self.assertEqual(p.locator(".admin-conversation-position").inner_text(), "2 / 2")
        p.set_viewport_size({"width": 844, "height": 390})
        self.assertEqual(switcher.evaluate("e => getComputedStyle(e).position"), "static")
        self.assert_fits(p)

    def test_empty_results_return_to_filter_without_resetting_draft_or_starting_a_request(self):
        for view, scope, key, field, value in [
            ("users", "user", "users", "query", "不匹配的用户"),
            ("invites", "invite", "invites", "status", "expired"),
            ("audit", "audit", "audits", "target", "不存在的内部编号"),
        ]:
            with self.subTest(view=view):
                f = self.fixture(375, 812)
                p = f.open(view)
                f.responses["GET", key] = {"items": [], "total": 0}
                control = p.locator(f"#admin-{scope}-{field}")
                if field == "status":
                    control.select_option(value)
                else:
                    control.fill(value)
                form = p.locator(f"#admin-{scope}-filter-form")
                form.locator("button[type=submit]").click()
                p.locator(f"#admin-{scope}-table .admin-empty").wait_for()
                if field != "status":
                    control.fill("还未提交")
                before = control.input_value()
                requests = list(f.requests)
                p.get_by_role("button", name="调整筛选").click()
                self.assertTrue(form.evaluate("e => e.contains(document.activeElement)"))
                self.assertEqual(control.input_value(), before)
                self.assertEqual(f.requests, requests)
                self.assertTrue(p.locator(f"#admin-{scope}-pagination").is_hidden())
                self.assert_fits(p)

    def test_flat_overview_does_not_mistake_archive_counts_for_the_whole_snapshot(self):
        f = self.fixture()
        f.responses["GET", "overview"] = {
            "users": {"total": 103, "disabled": 0}, "data": {"messages": 951, "media": 23},
        }
        p = f.open("overview")
        metrics = p.locator("#admin-overview-metrics")
        self.assertIn("103", metrics.inner_text())
        self.assertIn("停用 0", metrics.inner_text())
        self.assertIn("951", metrics.inner_text())
        self.assertIn("未提供", metrics.inner_text())
        self.assertNotIn("管理端 未提供", metrics.inner_text())
        self.assertIn("23", p.locator("#admin-overview-jobs").inner_text())
        self.assert_fits(p)

    def test_conversation_steps_are_independent_of_message_pages_and_refresh(self):
        f = self.fixture(1440, 900, False)
        f.responses["GET", "conversations"] = {"items": [
            {"id": "a", "title": "首条会话"},
            {"title": "缺少编号"},
            {"conversation_id": "b", "peer_name": "中间会话", "peer_uid": "234"},
            {"upstream_conversation_id": "c", "title": "末条会话"},
        ], "total": 4}
        f.responses["GET", "messages"] = {"items": [{"body": "新消息"}], "total": 51}
        p = self.open_conversation(f)
        previous = p.get_by_role("button", name="上一个会话")
        next_button = p.get_by_role("button", name="下一个会话")
        self.assertTrue(previous.is_disabled())
        f.responses["GET", "messages"] = {"items": [{"body": "早前消息"}], "total": 51}
        p.locator("#admin-user-detail-pagination").get_by_text("下一页").click()
        p.get_by_text("早前消息", exact=True).wait_for()
        self.assertEqual(p.locator(".admin-conversation-position").inner_text(), "1 / 4")
        f.paused.add("messages")
        with p.expect_request("**/messages?*"):
            next_button.click()
        self.assertTrue(next_button.is_disabled())
        self.assertTrue(previous.is_disabled())
        self.assertEqual(p.get_by_text("早前消息", exact=True).count(), 0)
        f.waiting.pop().fulfill(json={"items": [], "total": 0})
        p.get_by_text("该会话暂无已归档消息", exact=True).wait_for()
        self.assertIn("对方用户编号 234", p.locator(".admin-conversation-header").inner_text())
        self.assertTrue(next_button.evaluate("e => e === document.activeElement"))
        f.responses["GET", "messages"] = {"items": [{"body": "末条内容"}], "total": 1}
        p.keyboard.press("Enter")
        p.get_by_text("末条内容", exact=True).wait_for()
        self.assertTrue(next_button.is_disabled())
        p.locator("#admin-refresh").click()
        p.locator("#admin-toast").wait_for()
        self.assertEqual(p.locator(".admin-conversation-position").inner_text(), "4 / 4")
        f.responses["GET", "messages"] = {"items": [{"body": "中间内容"}], "total": 1}
        previous.click()
        p.get_by_text("中间内容", exact=True).wait_for()
        self.assertEqual([q["page"] for _, key, q in f.requests if key == "conversations"], [["1"]])
        self.assertEqual([(q["conversation_id"][0], q["page"][0]) for _, key, q in f.requests if key == "messages"],
                         [("a", "1"), ("a", "2"), ("b", "1"), ("c", "1"), ("c", "1"), ("b", "1")])
        self.assert_fits(p)

    def test_conversation_steps_cross_list_pages_and_return_to_the_selected_row(self):
        f = self.fixture(390, 844)
        rows = [{"id": str(i), "title": f"会话名称 {i}"} for i in range(1, 52)]
        first = {"items": rows[:50], "page": 1, "limit": 50, "total": 51}
        second = {"items": rows[50:], "page": 2, "limit": 50, "total": 51}
        f.responses["GET", "conversations"] = first
        p = self.open_conversation(f, 49)
        next_button = p.get_by_role("button", name="下一个会话")
        previous = p.get_by_role("button", name="上一个会话")
        for target, button, page in [(51, next_button, second), (50, previous, first), (51, next_button, second)]:
            f.responses["GET", "conversations"] = page
            button.click()
            p.get_by_role("heading", name=f"会话名称 {target}", exact=True).wait_for()
            p.locator("#admin-user-detail-content table").wait_for()
            self.assertEqual(p.locator(".admin-conversation-position").inner_text(), f"{target} / 51")
            self.assertEqual(next_button.is_disabled(), target == 51)
            self.assertEqual(f.requests[-1][2]["conversation_id"], [str(target)])
            self.assertEqual(f.requests[-1][2]["page"], ["1"])
            self.assert_fits(p)
        p.get_by_text("返回会话列表", exact=True).click()
        row = p.get_by_text("查看消息", exact=True)
        row.wait_for()
        self.assertTrue(row.evaluate("e => e === document.activeElement"))
        self.assertIn("第 2 / 2 页", p.locator("#admin-user-detail-pagination").inner_text())
        self.assertEqual([q["page"][0] for _, key, q in f.requests if key == "conversations"],
                         ["1", "2", "1", "2", "2"])
        self.assertTrue(all(method == "GET" for method, _, _ in f.requests))
        self.assert_fits(p)

    def test_conversation_boundary_failure_preserves_current_messages_and_ignores_late_page(self):
        f = self.fixture()
        f.responses["GET", "conversations"] = {"items": [{"id": "a", "title": "当前会话"}], "total": 51}
        p = self.open_conversation(f)
        next_button = p.get_by_role("button", name="下一个会话")
        f.failures.add("conversations")
        next_button.click()
        p.locator("#admin-toast[data-type=error]").wait_for()
        self.assertTrue(next_button.is_enabled())
        self.assertTrue(p.get_by_text(LONG, exact=True).is_visible())
        f.failures.clear()
        f.paused.add("conversations")
        with p.expect_request("**/conversations?*"):
            next_button.click()
        self.assertTrue(next_button.is_disabled())
        p.locator("#admin-user-section").select_option("media")
        p.get_by_text(LONG, exact=True).first.wait_for()
        with p.expect_response("**/conversations?*"):
            f.waiting.pop().fulfill(json={"items": [{"id": "b", "title": "迟到的会话"}], "total": 51})
        self.assertEqual(p.locator("#admin-user-section").input_value(), "media")
        self.assertEqual(p.locator(".admin-conversation-header").count(), 0)
        self.assertEqual([q["conversation_id"] for _, k, q in f.requests if k == "messages"], [["a"]])
        self.assert_fits(p)

    def test_conversation_steps_relocate_an_overlapping_page_and_reject_mixed_messages(self):
        f = self.fixture(1366, 768, False)
        current = {"id": "current", "title": "当前会话"}
        f.responses["GET", "conversations"] = {
            "items": [{"id": "first"}, current], "page": 1, "limit": 2, "total": 3,
        }
        p = self.open_conversation(f, 1)
        # Activity moved the current conversation from page one's end to page two's start.
        f.responses["GET", "conversations"] = {
            "items": [current, {"id": "last", "title": "相邻会话"}], "page": 2, "limit": 2, "total": 4,
        }
        f.responses["GET", "messages"] = {"items": [{"conversation_id": "current", "body": "不应混入"}]}
        p.get_by_role("button", name="下一个会话").click()
        p.get_by_text("返回的消息与所选会话不一致，请重新加载。", exact=True).wait_for()
        self.assertEqual(p.get_by_text("不应混入", exact=True).count(), 0)
        self.assertEqual(f.requests[-1][2]["conversation_id"], ["last"])
        self.assertEqual(p.locator(".admin-conversation-position").inner_text(), "4 / 4")
        f.responses["GET", "messages"] = {"items": [{"conversation_id": "last", "body": "相邻会话内容"}]}
        p.get_by_text("重新加载", exact=True).click()
        p.get_by_text("相邻会话内容", exact=True).wait_for()
        self.assertEqual(f.requests[-1][2]["conversation_id"], ["last"])
        self.assertTrue(p.get_by_role("button", name="下一个会话").is_disabled())
        self.assert_fits(p)

    def test_single_conversation_remains_navigable_on_small_screens_and_message_errors(self):
        f = self.fixture(320, 568)
        f.responses["GET", "conversations"] = {"items": [{"id": "solo", "title": LONG, "peer_uid": LONG}], "total": 1}
        p = self.open_conversation(f)
        previous = p.get_by_role("button", name="上一个会话")
        next_button = p.get_by_role("button", name="下一个会话")
        back = p.get_by_role("button", name="返回会话列表")
        self.assertTrue(previous.is_disabled() and next_button.is_disabled())
        for font in (100, 150, 200):
            p.evaluate("font => document.documentElement.style.fontSize = font + '%'", font)
            for control in (previous, next_button, back):
                self.assertGreaterEqual(control.bounding_box()["height"], 44)
                self.assertTrue(control.evaluate("e => e.scrollWidth <= e.clientWidth + 1"))
            self.assert_fits(p)
        f.failures.add("messages")
        p.locator("#admin-refresh").click()
        p.get_by_text("重新加载", exact=True).wait_for()
        self.assertTrue(back.is_enabled())
        back.click()
        p.get_by_text("查看消息", exact=True).wait_for()
        self.assert_fits(p)

    def test_audit_details_are_deferred_and_redacted(self):
        f = self.fixture()
        p = f.open("audit")
        details = p.locator("#admin-audit-table details")
        self.assertEqual(details.locator("pre").count(), 0)
        summary = details.locator("summary")
        self.assertEqual(summary.inner_text(), "查看详情")
        summary.click()
        text = details.locator("pre").inner_text()
        self.assertEqual(summary.inner_text(), "收起详情")
        self.assertIn(LONG, text)
        self.assertNotIn("hidden-value", text)
        self.assert_fits(p)
        p.set_viewport_size({"width": 320, "height": 568})
        self.assertGreaterEqual(summary.bounding_box()["height"], 44)
        summary.press("Enter")
        self.assertTrue(details.locator("pre").is_hidden())
        self.assert_fits(p)

    def test_dialog_follows_keyboard_viewport_and_recovery(self):
        f = self.fixture()
        p = f.open("users")
        p.locator("#admin-user-login-open").click()
        p.locator("#admin-user-login-phone").focus()
        card = p.locator("dialog[open] .admin-dialog-card")
        cancel = p.locator("#admin-user-login-cancel")
        for top, height in [(75, 310), (100, 192), (0, 812)]:
            p.evaluate("""([top, height]) => {
                const viewport = window.visualViewport;
                for (const [key, value] of Object.entries({height, offsetTop: top})) {
                    Object.defineProperty(viewport, key, {configurable: true, value});
                }
                viewport.dispatchEvent(new Event("resize"));
                viewport.dispatchEvent(new Event("scroll"));
                return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
            }""", [top, height])
            frame = card.bounding_box()
            self.assertGreaterEqual(frame["y"], top)
            self.assertLessEqual(frame["y"] + frame["height"], top + height)
            cancel.scroll_into_view_if_needed()
            box = cancel.bounding_box()
            self.assertLessEqual(box["y"] + box["height"], top + height)
        cancel.click()
        self.assert_fits(p)

    def test_confirmation_shows_exact_target_and_cancellation_never_submits(self):
        f = self.fixture()
        p = f.open("users")
        p.locator("#admin-user-table button.admin-button").click()
        p.get_by_text("停用该用户", exact=True).click()
        target = p.locator("#admin-user-status-dialog .admin-dialog-target")
        self.assertIn(USER["display_name"], target.inner_text())
        self.assertIn(USER["id"], target.inner_text())
        p.locator("#admin-user-status-cancel").click()
        target.wait_for(state="detached")
        switch = p.locator("#admin-user-detail .admin-feature-switch").first
        switch.click()
        self.assertFalse(switch.locator("input").is_checked())
        self.assertIn(USER["id"], p.locator("dialog[open] .admin-dialog-target").inner_text())
        p.keyboard.press("Escape")
        self.assertFalse(switch.locator("input").is_checked())
        self.assertTrue(all(method == "GET" for method, *_ in f.requests))

    def test_per_user_moment_task_toggle_confirms_target_and_waits_for_server(self):
        f = self.fixture(320, 640)
        p = f.open("users")
        p.locator("#admin-user-table button.admin-button").click()
        toggle = p.get_by_role("switch", name="浏览动态任务进度同步与自动领奖")
        label = toggle.locator("..")
        self.assertTrue(label.evaluate("""e => {
            const track = e.querySelector('.admin-feature-switch-track').getBoundingClientRect();
            const text = e.closest('.admin-feature-panel').querySelector('h4').getBoundingClientRect();
            return track.left > text.right && track.top < text.bottom && track.bottom > text.top;
        }"""))
        city = p.get_by_role("switch", name="附近的人自定义城市")
        dialog = p.locator("#admin-user-feature-dialog")
        submit = dialog.locator("#admin-user-feature-submit")
        label.click()
        self.assertFalse(toggle.is_checked())
        self.assertIn("不重复上报", dialog.inner_text())
        self.assertIn("自动领取一次奖励", dialog.inner_text())
        self.assertIn(USER["id"], dialog.inner_text())
        p.locator("#admin-user-feature-cancel").click()
        self.assertTrue(all(method == "GET" for method, *_ in f.requests))
        self.assertFalse(toggle.is_checked())
        endpoint = ORIGIN + "/api/admin/users/" + USER["id"] + "/moment-view-task"

        for enabled in (True, False):
            label.click()
            self.assertEqual(submit.inner_text(), "确认开启" if enabled else "确认关闭")
            f.paused.add("moment-view-task")
            with p.expect_request(endpoint) as captured:
                submit.click()
            self.assertEqual(captured.value.method, "POST")
            self.assertEqual(captured.value.post_data_json, {"enabled": enabled})
            self.assertTrue(submit.is_disabled())
            self.assertTrue(p.locator("#admin-user-feature-cancel").is_disabled())
            p.keyboard.press("Escape")
            self.assertTrue(dialog.is_visible())
            self.assertNotEqual(toggle.is_checked(), enabled)
            self.assertEqual(len(f.waiting), 1)
            f.user["moment_view_task_enabled"] = enabled
            f.waiting.pop().fulfill(json={"ok": True, "changed": True, "user": f.user})
            dialog.wait_for(state="hidden")
            self.assertEqual(toggle.is_checked(), enabled)
            self.assertFalse(city.is_checked())
            self.assertTrue(toggle.evaluate("el => el === document.activeElement"))
        self.assertEqual([key for method, key, _ in f.requests if method == "POST"], ["moment-view-task"] * 2)
        self.assert_fits(p)

    def test_disabled_accounts_can_still_revoke_existing_grants_but_not_add_dependent_ones(self):
        f = self.fixture()
        f.user.update(status="disabled", byok_account_actions_enabled=True)
        p = f.open("users")
        p.locator("#admin-user-table button.admin-button").click()
        actions = p.get_by_role("switch", name="允许该用户执行模型请求的社交账号动作")
        agent = p.get_by_role("switch", name="允许该用户使用无人值守运营 Agent")
        actions.wait_for(state="attached")
        self.assertTrue(actions.is_checked())
        self.assertTrue(actions.is_enabled())
        self.assertTrue(agent.is_disabled())
        self.assertFalse(agent.is_checked())
        actions.locator("..").click()
        dialog = p.locator("#admin-user-byok-account-actions-dialog[open]")
        dialog.wait_for()
        self.assertIn(USER["id"], dialog.inner_text())
        self.assertTrue(actions.is_checked())
        p.keyboard.press("Escape")
        self.assertTrue(actions.is_checked())
        self.assertTrue(all(method == "GET" for method, *_ in f.requests))
        self.assert_fits(p)

    def test_mismatched_feature_confirmation_never_changes_the_open_user(self):
        f = self.fixture()
        p = f.open("users")
        p.locator("#admin-user-table button.admin-button").click()
        toggle = p.get_by_role("switch", name="浏览动态任务进度同步与自动领奖")
        p.route("**/api/admin/users/*/moment-view-task", lambda route: route.fulfill(
            json={"ok": True, "user": {"id": "another-user", "display_name": "其他用户", "moment_view_task_enabled": True}}
        ))
        toggle.locator("..").click()
        p.locator("#admin-user-feature-submit").click()
        p.get_by_text("未确认授权结果，请取消并刷新用户详情后核对。", exact=True).first.wait_for()
        p.locator("#admin-user-feature-cancel").click()
        self.assertFalse(toggle.is_checked())
        self.assertNotIn("其他用户", p.locator("#admin-user-detail").inner_text())

    def test_touch_tablet_keeps_search_tools_and_overview_notice_tappable(self):
        f = self.fixture(1024, 768, True)
        f.responses["GET", "overview"] = {"overview": {
            "storage": {"used_bytes": 120, "pending_bytes": 5, "quota_bytes": 100},
        }}
        page = f.open("overview")
        page.locator(".admin-overview-notice button").first.wait_for()
        for width in (1024, 768):
            page.set_viewport_size({"width": width, "height": 768})
            for tool in page.locator(".admin-topbar button:visible, .admin-overview-notice button:visible").all():
                box = tool.bounding_box()
                self.assertGreaterEqual(min(box["width"], box["height"]), 44, tool.get_attribute("id"))
            self.assert_fits(page)

    def test_overview_surfaces_late_failures_and_overage_without_loading_a_second_snapshot(self):
        f = self.fixture()
        dependencies = [{"domain": str(i), "status": "available"} for i in range(12)]
        dependencies.extend([
            {"status": "degraded", "checked_at": "2025-01-23T01:35:00Z",
             "error": {"kind": "rate_limited", "message": "raw-provider-error"}},
            {"status": "unrecognized"}, {"status": "unavailable"},
        ])
        f.responses["GET", "overview"] = {"overview": {
            "dependencies": dependencies,
            "storage": {"used_bytes": 120, "pending_bytes": 5, "quota_bytes": 100,
                        "configured_quota_bytes": 100, "ledger_quota_bytes": 150},
        }}
        p = f.open("overview")
        rows = p.locator("#admin-overview-health li:visible .admin-status")
        rows.first.wait_for()
        self.assertEqual(rows.all_inner_texts(), ["不可用", "降级", "未知", "可用"])
        health = p.locator("#admin-overview-health").inner_text()
        self.assertIn("请求受限", health)
        self.assertIn("2025/01/23", health)
        self.assertNotIn("raw-provider-error", health)
        alerts = p.locator("#admin-overview-alerts")
        self.assertIn("1 项不可用、1 项降级", alerts.inner_text())
        self.assertIn("超出额度 25 字节", alerts.inner_text())
        ring = p.locator(".admin-storage-ring")
        self.assertIn("125%", ring.inner_text())
        storage = p.locator("#admin-overview-storage").inner_text()
        for label in ("上传预留", "剩余可用", "配置上限", "账本上限", "超出额度"):
            self.assertIn(label, storage)
        self.assertIn("0 字节", storage)
        self.assertEqual(ring.evaluate("e => e.style.getPropertyValue('--used')"), "100%")
        requests = f.requests.copy()
        alerts.get_by_text("查看依赖").click()
        self.assertTrue(p.locator("#admin-overview-health").evaluate("e => e.parentElement === document.activeElement"))
        toggle = p.locator("#admin-overview-health button")
        toggle.click()
        self.assertEqual(rows.count(), 15)
        toggle.press("Enter")
        self.assertEqual(rows.count(), 4)
        self.assertEqual(f.requests, requests)
        self.assert_fits(p)

        f.responses["GET", "overview"] = {"storage": {"used_bytes": False, "quota_bytes": "  "}}
        p.locator("#admin-refresh").click()
        p.locator("#admin-overview-health .admin-field-note").wait_for()
        self.assertIn("尚无依赖采样", p.locator("#admin-overview-health").inner_text())
        self.assertIn("数据不完整", p.locator("#admin-overview-storage").inner_text())
        self.assertEqual(ring.count(), 0)
        self.assertEqual(alerts.inner_text(), "")
        self.assert_fits(p)

    def test_global_controls_keep_prerequisites_and_withhold_invalid_switches(self):
        f = self.fixture()
        f.responses["GET", "byok-model-runner"] = {"feature": {"enabled": False,
                                                              "production_allowlist_required": True}}
        p = f.open("security")
        global_controls = p.locator(".admin-global-features")
        switches = global_controls.get_by_role("switch")
        switches.nth(2).wait_for()
        self.assertEqual(switches.count(), 3)
        for switch in switches.all():
            self.assertTrue(switch.is_disabled())
            self.assertFalse(switch.is_checked())
            note = p.locator("#" + switch.get_attribute("aria-describedby"))
            self.assertTrue(note.is_visible())
            self.assertIn("需", note.inner_text())
        f.responses["GET", "byok-model-runner"] = {"feature": {}}
        p.locator("#admin-refresh").click()
        p.locator("#admin-byok-model-runner-control .admin-error-panel").wait_for()
        p.get_by_text("部分状态未更新，请重试").wait_for()
        self.assertEqual(switches.count(), 2)
        self.assertTrue(all(method == "GET" for method, *_ in f.requests))
        self.assert_fits(p)

    def test_older_overview_cannot_overwrite_refresh(self):
        f = self.fixture()
        f.paused.add("overview")
        p = f.page
        with p.expect_request("**/api/admin/overview"):
            p.goto(ORIGIN + "/admin#/overview")
        p.locator("#admin-refresh").click()
        p.locator("#admin-toast").wait_for()
        metrics = p.locator("#admin-overview-metrics")
        self.assertIn("128", metrics.inner_text())
        with p.expect_event("requestfinished", predicate=lambda req: req.url.endswith("/overview")):
            f.waiting.pop().fulfill(json={"users": {"total": 899}})
        p.evaluate("new Promise(resolve => requestAnimationFrame(() => resolve()))")
        self.assertIn("128", metrics.inner_text())
        self.assertNotIn("899", metrics.inner_text())
        self.assert_fits(p)

    def test_expiry_clears_search_and_old_user_identity(self):
        f = self.fixture()
        p = f.open("users")
        p.locator("#admin-user-query").fill("本地草稿")
        p.locator("#admin-user-table button.admin-button").click()
        p.locator(".admin-user-profile-header").wait_for()
        f.authenticated = False
        p.locator("#admin-refresh").click()
        p.locator("#admin-login-form").wait_for()
        self.assertEqual(p.locator("#admin-global-search").input_value(), "")
        self.assertEqual(p.locator("#admin-user-query").input_value(), "")
        self.assertEqual(p.evaluate("ADMIN_STATE.appliedFilters"), {})
        self.assertNotIn(USER["display_name"], p.locator("#admin-shell").text_content())
        self.assertNotIn(USER["id"], p.locator("#admin-shell").text_content())


if __name__ == "__main__":
    unittest.main()
