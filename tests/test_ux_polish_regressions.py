import json
from pathlib import Path
import re
import shutil
import subprocess
import time
from types import SimpleNamespace
import unittest

from bbw_web import bff_server
from bbw_web.normalize import normalize_comments


class UxPolishRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.app_js = (self.root / "bbw_web" / "static" / "app.js").read_text(encoding="utf-8")
        self.app_css = (self.root / "bbw_web" / "static" / "app.css").read_text(encoding="utf-8")

    def _js_between(self, start: str, end: str) -> str:
        s_idx = self.app_js.index(start)
        e_idx = self.app_js.index(end, s_idx + len(start))
        return self.app_js[s_idx:e_idx]

    def test_shared_light_surfaces_keep_readable_foregrounds(self) -> None:
        theme = (self.root / "bbw_web" / "static" / "theme.css").read_text(encoding="utf-8")
        colors = dict(re.findall(r"--([\w-]+):\s*#([a-f0-9]{6});", theme, flags=re.I))

        def luminance(token):
            channels = [int(value, 16) / 255 for value in re.findall("..", colors[token])]
            linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
            return sum(weight * c for weight, c in zip((0.2126, 0.7152, 0.0722), linear))

        for foreground, background in (
            ("text", "surface"), ("muted", "bg"), ("faint", "brand-soft"),
            ("action-ink", "action-fill"), ("action-ink", "action-hover"),
            ("bubble-text", "bubble-own"), ("brand", "brand-soft"),
            ("positive", "positive-soft"), ("warning", "warm"), ("danger", "danger-soft"),
        ):
            with self.subTest(foreground=foreground, background=background):
                self.assertGreaterEqual((luminance(background) + 0.05) / (luminance(foreground) + 0.05), 4.5)
        self.assertGreater(luminance("action-fill"), 0.6)
        self.assertLess(luminance("action-fill"), luminance("bubble-own"))
        self.assertLess(luminance("bubble-own"), luminance("surface"))

        # The reader and the admin console share theme.css, but app.css has
        # its own text, selection and chat surfaces (including a dark CTA).
        client = self.app_css.split(":root {", 1)[1].split("}", 1)[0]
        colors.update(re.findall(r"--([\w-]+):\s*#([a-f0-9]{6});", client, flags=re.I))
        for foreground, background in (
            ("text", "surface"), ("text", "bubble-own"), ("muted", "bg"),
            ("muted", "surface-soft"), ("muted", "bg-strong"), ("faint", "brand-soft"),
            ("brand", "brand-soft"), ("action-ink", "action-fill"),
            ("surface", "brand"), ("surface", "primary-hover"), ("like", "like-soft"),
        ):
            with self.subTest(client_text=foreground, background=background):
                light, dark = sorted((luminance(foreground), luminance(background)), reverse=True)
                self.assertGreaterEqual((light + 0.05) / (dark + 0.05), 4.5)

    def test_bff_presence_hydrates_from_fresh_profile_cache_when_tim_suspended(self) -> None:
        backend = SimpleNamespace(
            read_web_presence=lambda uids: {"9"} if "9" in uids else set(),
            presence_rest_retry_after=lambda: 300,
            mark_presence_rest_unavailable=lambda _code: None,
        )
        now = time.monotonic()
        profile_cache = {
            "10": (now, {"id": "10", "online": "在线", "hide_online": "0"}),
            "11": (now, {"id": "11", "online": "离线", "hide_online": "0"}),
            "12": (now, {"id": "12", "online": "在线", "hide_online": "1"}),
        }
        web_user = SimpleNamespace(
            app=SimpleNamespace(session=SimpleNamespace(uid="42")),
            native=SimpleNamespace(tim_rest=SimpleNamespace()),
            profile_cache=profile_cache,
        )

        class Harness:
            path = "/api/im/presence?uids=9,10,11,12,13"

            def __init__(self) -> None:
                self.result = None

            def _check_api_origin(self) -> bool:
                return True

            def sid(self) -> str:
                return "sid"

            def user(self, _sid):
                return web_user

            def ok(self, payload, status: int = 200, **_kwargs):
                self.result = (status, payload)
                return self.result

        previous = bff_server.PRESENCE_BACKEND
        previous_store = bff_server.STORE
        bff_server.PRESENCE_BACKEND = backend
        bff_server.STORE = SimpleNamespace()
        try:
            harness = Harness()
            bff_server.Handler.do_GET(harness)
        finally:
            bff_server.PRESENCE_BACKEND = previous
            bff_server.STORE = previous_store

        status_code, payload = harness.result
        self.assertEqual(status_code, 200)
        self.assertTrue(payload["ok"])
        by_uid = {item["uid"]: item for item in payload["items"]}
        self.assertEqual(by_uid["9"]["status"], "online")
        self.assertEqual(by_uid["9"]["source"], "web")
        self.assertEqual(by_uid["10"]["status"], "online")
        self.assertEqual(by_uid["10"]["source"], "profile")
        self.assertEqual(by_uid["11"]["status"], "offline")
        self.assertEqual(by_uid["11"]["source"], "profile")
        self.assertEqual(by_uid["12"]["status"], "unknown")
        self.assertEqual(by_uid["13"]["status"], "unknown")

    def test_frontend_presence_unknown_cache_does_not_shadow_known_entity_or_backoff_ttl(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required")
        part_a = self._js_between("function flagEnabled", "function updatePeerPresenceDom")
        part_b = self._js_between("function presenceUidFromRow", "async function subscribePeerPresence")
        part_c = self._js_between("function seedEntityPresence", "function hasExistingConversation")
        script = (
            """
const S = { presenceByUid: new Map(), subscribedPresenceUids: new Set(), imMode: "rest", chat: null };
function esc(v) { return String(v ?? ""); }
function updatePeerPresenceDom() {}
function refreshVisiblePeerPresence() { return Promise.resolve(); }
"""
            + part_a
            + part_b
            + part_c
            + """
function assert(cond, msg) { if (!cond) throw new Error(msg); }
rememberPeerPresence([{ uid: "100", status: "unknown" }], "rest", 300000);
const pKnown = peerPresence("100", { online: "在线" });
assert(pKnown.status === "online", "unknown cache shadowed entity online");
const backoffAge = S.presenceByUid.get("100").updatedAt - Date.now();
assert(backoffAge > 200000, "retry_after backoff was not applied to unknown REST entry");

seedEntityPresence([{ id: "200", nickname: "A" }], { assumeOnline: true });
assert(S.presenceByUid.get("200").status === "online", "online list did not seed online presence");
rememberPeerPresence([{ uid: "200", status: "unknown" }], "rest", 300000);
assert(S.presenceByUid.get("200").status === "online", "unknown REST overwrote fresh entity presence");
rememberPeerPresence([{ uid: "200", status: "unknown", hide_online: true }]);
assert(S.presenceByUid.get("200").status === "hidden", "hidden preference lost to older online status");
rememberPeerPresence([{ uid: "200", statusType: 1 }], "tim-event");
seedEntityPresence([{ id: "200", nickname: "A" }], { assumeOnline: true });
assert(peerPresence("200", {online: "在线"}).status === "hidden", "SDK or presence seed exposed a hidden status");
assert(presenceFromEntity({hideOnlineStatus:true, is_online:true}).status === "hidden", "JD hide preference lost");
"""
        )
        res = subprocess.run([node, "-"], input=script, text=True, encoding="utf-8", capture_output=True, timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_normalize_comments_flattens_nested_replies_and_extracts_reply_targets(self) -> None:
        raw = [
            {
                "id": "c1",
                "authid": "10",
                "nickname": "楼主朋友",
                "comment_text": "第一条主评论",
                "three_class": [
                    {
                        "id": "c2",
                        "authid": "20",
                        "nickname": "小夏",
                        "comment_text": "二级回复内容",
                        "subID": "c1",
                        "sub_userid": "10",
                        "sub_nickname": "楼主朋友",
                    }
                ],
            }
        ]
        items = normalize_comments(raw)
        self.assertEqual([item["id"] for item in items], ["c1", "c2"])
        self.assertEqual(items[1]["main_id"], "c1")
        self.assertEqual(items[1]["reply_to_name"], "楼主朋友")
        self.assertEqual(items[1]["reply_to_uid"], "10")

    def test_moment_media_and_threaded_comments_render_cleanly_in_node(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required")
        moment_media = self._js_between("function momentMediaHtml", "function momentOwnershipMenu")
        reactions_js = self._js_between("function momentReactionContent", "function renderMomentCard")
        comments_js = self._js_between("function momentCommentCard", "function isBrowseMomentsTaskTitle")
        confirm_js = self._js_between("const INLINE_CONFIRM_TIMERS", "function clearMomentReplyTarget")
        script = (
            """
const S = { user: { uid: "42" } };
function esc(v) { return String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
function mediaUrl(v) { return String(v || ""); }
function avatarHtml(u) { return u ? `<span class="avatar"><img src="${esc(u)}" /></span>` : ""; }
function itemsOf(d) { return Array.isArray(d?.items) ? d.items : []; }
function emptyState(t, d) { return `<div class="empty">${t}:${d}</div>`; }
"""
            + moment_media
            + reactions_js
            + comments_js
            + confirm_js
            + """
function assert(cond, msg) { if (!cond) throw new Error(msg); }
const sixGrid = momentMediaHtml({ id: "p1", pictures: ["1.jpg", "2.jpg", "3.jpg", "4.jpg", "5.jpg", "6.jpg"] });
assert(sixGrid.includes("media-count-6"), "6 images should use media-count-6 3-col grid");
assert(sixGrid.includes('data-moment-gallery-index="5"'), "missing gallery index on 6th image");

const vidHtml = momentMediaHtml({ id: "p2", video: "https://oss.banghua.xin/v.mp4", cover: "https://oss.banghua.xin/c.jpg" });
assert(vidHtml.includes('data-video-wrap-state="poster"'), "missing initial video wrap state");

const html = momentCommentsHtml(
  {
    items: [
      { id: "101", author_id: "42", nickname: "作者本人", avatar: "https://oss.banghua.xin/a.jpg", content: "欢迎大家", like_count: 2 },
      { id: "102", author_id: "88", nickname: "路人甲", main_id: "101", content: "支持一下", like_count: 0 },
      { id: "103", author_id: "99", nickname: "路人乙", main_id: "101", sub_id: "102", content: "同支持", like_count: 1 },
    ],
  },
  { dataset: { postId: "p9", authorId: "42" } },
  false
);
assert(html.includes("已显示 3 条评论"), "missing loaded comment count header");
assert(html.includes("comment-author-tag"), "missing post author badge");
assert(html.includes("moment-comment-replies"), "replies were not nested under root comment");
assert(html.includes("回复 <strong>路人甲</strong>"), "sub-reply did not resolve parent nickname");
assert(html.includes('data-action="moment-comment-reply"'), "missing reply button");
assert(html.includes("data-reply-banner"), "missing reply target banner");

const btn = {
  textContent: "删除",
  dataset: {},
  isConnected: true,
  classes: new Set(),
  classList: {
    add(c) { btn.classes.add(c); },
    remove(c) { btn.classes.delete(c); },
  },
};
assert(confirmInlineAction(btn, "确认删除") === false, "first click should arm confirmation");
assert(btn.textContent === "确认删除" && btn.classes.has("is-confirm-armed"), "button did not show armed state");
assert(confirmInlineAction(btn, "确认删除") === true, "second click should confirm action");
assert(btn.textContent === "删除" && !btn.classes.has("is-confirm-armed"), "button did not reset after confirm");
process.exit(0);
"""
        )
        res = subprocess.run([node, "-"], input=script, text=True, encoding="utf-8", capture_output=True, timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_video_mutual_exclusion_social_filtering_and_responsive_css_contracts(self) -> None:
        self.assertIn("function pauseOtherPlayingMedia(activeMedia)", self.app_js)
        self.assertIn("function pauseOffscreenMomentVideos()", self.app_js)
        self.assertIn("function openMediaGalleryViewer(urls", self.app_js)
        self.assertIn("function stepMediaGalleryViewer(delta)", self.app_js)
        self.assertIn('data-action="prev-viewer-media"', self.app_js)
        self.assertIn('data-action="next-viewer-media"', self.app_js)
        self.assertIn("data-social-filter", self.app_js)
        self.assertIn("互相关注", self.app_js)
        self.assertIn(".presence-badge.presence-unknown {\n  display: none;\n}", self.app_css)
        self.assertIn(".moment-video-start {\n  position: absolute;\n  inset: 0;", self.app_css)
        self.assertIn(".user-card.has-avatar .card-actions", self.app_css)
        self.assertIn("@media (min-width: 1280px)", self.app_css)
        self.assertIn("font-size: 16px;", self.app_css)

    def test_mobile_keyboard_isolation_read_labels_and_retry_ux_contracts(self) -> None:
        self.assertIn("function resetMobileChatDocumentScroll(", self.app_js)
        self.assertIn("function notifyIncomingMessage(", self.app_js)
        self.assertIn("function syncChatJumpLatestUi(", self.app_js)
        self.assertIn('data-action="moment-reload-comments"', self.app_js)
        self.assertIn('data-action="retry-profile"', self.app_js)
        self.assertIn('data-action="retry-conversation-list"', self.app_js)
        self.assertIn(
            ":root:not(.keyboard-visible) body.chat-conversation-open:not(.message-search-open) .page-root.message-route",
            self.app_css,
        )
        self.assertIn(".chat-read-indicator {\n  display: none;", self.app_css)
        self.assertIn(".chat-message-state.is-unread", self.app_css)


if __name__ == "__main__":
    unittest.main()
