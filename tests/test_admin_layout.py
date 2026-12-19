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
        self.page = browser.new_page(
            viewport={"width": width, "height": height},
            is_mobile=mobile,
            has_touch=mobile,
            reduced_motion="reduce",
            service_workers="block",
        )
        self.page.set_default_timeout(4000)
        self.requests = []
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
        if path in {"/static/admin.css", "/static/admin.js", "/static/favicon.svg"}:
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
        return route.fulfill(json={"items": rows, "total": 101})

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
        self.addCleanup(f.page.close)
        return f

    def assert_fits(self, p):
        self.assertEqual(p.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
        self.assertEqual(p.locator('[aria-busy="true"]:visible').count(), 0)

    def test_small_login_fits_and_invalid_form_stays_local(self):
        f = self.fixture(320, 568)
        f.authenticated = False
        p = f.open("users")
        submit = p.locator("#admin-login-submit")
        box = submit.bounding_box()
        self.assertLessEqual(box["y"] + box["height"], 568)
        submit.click()
        self.assertIn("账号", p.locator("#admin-login-message").inner_text())
        self.assertEqual(p.evaluate("document.activeElement.id"), "admin-username")
        self.assertFalse(any(method == "POST" for method, *_ in f.requests))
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
                p.locator("#admin-user-table button").click()
                p.locator(".admin-user-profile-header").wait_for()
                self.assert_fits(p)
                for tab in ("media", "agent", "credentials"):
                    p.locator("#admin-user-tab-" + tab).click()
                    p.locator("#admin-user-detail-content .admin-loading").wait_for(state="hidden")
                    self.assert_fits(p)
                p.locator("#admin-user-detail-close").click()
                self.assert_fits(p)

    def test_modal_feedback_pending_guard_and_cancel_cleanup(self):
        f = self.fixture()
        p = f.open("users")
        opener = p.locator("#admin-user-login-open")
        opener.click()
        modal = p.locator("#admin-user-login-dialog")
        phone = modal.locator("input")
        reason = modal.locator("textarea")
        submit = modal.locator("button[type=submit]")
        cancel = modal.locator("#admin-user-login-cancel")
        submit.click()
        notice = modal.locator('[role="alert"]')
        self.assertIn("手机号", notice.inner_text())
        self.assertEqual(phone.get_attribute("aria-invalid"), "true")
        phone.fill("00000000000")
        reason.fill("短")
        submit.click()
        self.assertIn("操作理由", notice.inner_text())
        self.assertEqual(reason.get_attribute("aria-invalid"), "true")
        self.assertFalse(any(method == "POST" for method, *_ in f.requests))
        f.paused.add("user-login")
        reason.fill("合成测试")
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
        self.assertEqual(reason.input_value(), "")
        self.assertEqual(notice.text_content(), "")

    def test_quota_and_invite_validation_and_one_time_cleanup(self):
        f = self.fixture(568, 320)
        p = f.open("users")
        p.locator("#admin-user-table button").click()
        p.get_by_text("调整媒体额度", exact=True).click()
        p.locator("#admin-user-media-quota-mib").fill("1")
        p.locator("#admin-user-media-quota-submit").click()
        self.assertIn("不能低于", p.locator("dialog[open] [role=alert]").inner_text())
        self.assert_fits(p)
        p.locator("#admin-user-media-quota-cancel").click()
        f.open("invites")
        submit = p.locator("#admin-invite-create-submit")
        p.locator("#admin-invite-expires").fill("2001-01-01T00:01")
        submit.click()
        self.assertIn("失效时间", p.locator("#admin-invite-create-form [role=alert]").inner_text())
        self.assertFalse(any(method == "POST" for method, *_ in f.requests))
        p.locator("#admin-invite-expires").fill("")
        submit.click()
        code = p.locator("#admin-created-invite-code")
        code.wait_for()
        self.assertEqual(code.input_value(), "synthetic-only")
        p.locator("#admin-close-invite-result").click()
        p.wait_for_function("document.getElementById('admin-created-invite-code').value === ''")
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
        field = p.locator("#admin-global-search")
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

    def test_return_to_conversations_preserves_page_across_refresh(self):
        f = self.fixture()
        p = f.open("users")
        p.locator("#admin-user-table button").click()
        p.locator("#admin-user-tab-messages").click()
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

    def test_audit_details_are_deferred_and_redacted(self):
        f = self.fixture()
        p = f.open("audit")
        details = p.locator("#admin-audit-table details")
        self.assertEqual(details.locator("pre").count(), 0)
        details.locator("summary").click()
        text = details.locator("pre").inner_text()
        self.assertIn(LONG, text)
        self.assertNotIn("hidden-value", text)
        self.assert_fits(p)

    def test_dialog_follows_keyboard_viewport_and_recovery(self):
        f = self.fixture()
        p = f.open("users")
        p.locator("#admin-user-login-open").click()
        p.locator("#admin-user-login-reason").focus()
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
        p.locator("#admin-user-table button").click()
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
        p.locator("#admin-global-search").fill("本地草稿")
        p.locator("#admin-user-table button").click()
        p.locator(".admin-user-profile-header").wait_for()
        f.authenticated = False
        p.locator("#admin-refresh").click()
        p.locator("#admin-login-form").wait_for()
        self.assertEqual(p.locator("#admin-global-search").input_value(), "")
        self.assertNotIn(USER["display_name"], p.locator("#admin-shell").text_content())
        self.assertNotIn(USER["id"], p.locator("#admin-shell").text_content())


if __name__ == "__main__":
    unittest.main()
