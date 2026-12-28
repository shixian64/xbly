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
        if path in {"/static/theme.css", "/static/admin.css", "/static/admin.js", "/static/favicon.svg"}:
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
