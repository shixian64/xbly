from __future__ import annotations

import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from bbw_protocol.adapters import jd_chat
from bbw_protocol.adapters.jd_chat import JdChatClient
from bbw_web import jobs
from bbw_web.persistence import RuntimePersistence


class _MemoryRedis:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, **_kwargs):
        self.values[key] = value
        return True

    def lock(self, *_args, **_kwargs):
        return SimpleNamespace(acquire=lambda **_kwargs: True, release=lambda: None)

    def close(self):
        pass


class TimReadIntentRegressionTests(unittest.TestCase):
    def setUp(self):
        self.persistence = RuntimePersistence.__new__(RuntimePersistence)
        self.persistence.settings = SimpleNamespace(redis_prefix="test", redis_url="redis://unused")
        self.persistence.redis = _MemoryRedis()
        self.persistence.default_queue = Mock()
        self.transport = SimpleNamespace(
            mark_c2c_read=Mock(return_value=SimpleNamespace(ok=True)),
            sync_c2c_message_read_receipts=Mock(return_value=SimpleNamespace(ok=True, data={})),
            close=Mock(),
        )
        self.state_key = self.persistence._tim_read_state_key("42", "9")

    def enqueue(self, receipts=()):
        return self.persistence.enqueue_tim_read_sync(
            account_uid="42", peers=["9"], receipt_messages=receipts,
        )

    def run_worker(self):
        with patch.object(jobs, "get_settings", return_value=self.persistence.settings), patch.object(
            jobs.Redis, "from_url", return_value=self.persistence.redis,
        ), patch.object(jobs, "_default_message_read_transport", return_value=self.transport):
            return jobs.sync_tim_conversation_read(self.state_key)

    def test_later_read_with_identical_receipts_is_a_new_intent(self):
        # A later visit must clear newly arrived messages even when the browser
        # has no per-message receipt snapshot, including within the same second.
        with patch("bbw_web.persistence.time.time", return_value=1800000000.0):
            first = self.enqueue()
            self.run_worker()
            second = self.enqueue()
            self.run_worker()
        self.assertEqual(self.transport.mark_c2c_read.call_count, 2)
        self.assertNotEqual(first["job_ids"], second["job_ids"])

    def test_replaying_one_queued_intent_does_not_repeat_upstream_calls(self):
        self.enqueue()
        self.run_worker()
        replay = self.run_worker()
        self.assertEqual(replay["reason"], "already_synced")
        self.transport.mark_c2c_read.assert_called_once_with("42", "9")

    def test_pending_jobs_coalesce_to_latest_intent(self):
        self.enqueue()
        self.enqueue()
        self.run_worker()
        self.run_worker()
        self.transport.mark_c2c_read.assert_called_once_with("42", "9")

    def test_new_identical_intent_during_dispatch_is_not_lost(self):
        self.enqueue()
        def dispatch(*_args):
            if self.transport.mark_c2c_read.call_count == 1:
                self.enqueue()
            return SimpleNamespace(ok=True)
        self.transport.mark_c2c_read.side_effect = dispatch
        result = self.run_worker()
        self.assertEqual(self.transport.mark_c2c_read.call_count, 2)
        self.assertEqual(len(result["processed_versions"]), 2)
        self.assertEqual(len(set(result["processed_versions"])), 2)

    def test_receipt_snapshot_aba_does_not_reuse_old_intent(self):
        self.enqueue([{"MsgSequence": 1}])
        self.run_worker()
        self.enqueue([{"MsgSequence": 2}])
        self.enqueue([{"MsgSequence": 1}])
        self.run_worker()
        self.assertEqual(self.transport.mark_c2c_read.call_count, 2)


class JdAckCorrelationRegressionTests(unittest.TestCase):
    def send(self, frames):
        sent = []
        pending = list(frames)
        class Socket:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

            async def send(self, value):
                sent.append(json.loads(value))

            async def recv(self):
                item = pending.pop(0)
                if callable(item):
                    item = item(sent[0]["messageId"])
                return json.dumps(item)

        client = JdChatClient("test-only-token", base_url="https://example.invalid")
        try:
            with patch.dict(sys.modules, {"websockets": SimpleNamespace(connect=lambda *_args, **_kwargs: Socket())}), patch.object(
                client, "_request", side_effect=AssertionError("HTTP fallback would duplicate the message"),
            ):
                return client.send_text("42", "9", "hello", client_message_id="client-1")
        finally:
            client.close()

    def test_unrelated_ack_is_skipped_until_current_ack(self):
        result = self.send([
            {"type": "ACK", "content": "previous-message"},
            lambda message_id: {"type": "ACK", "content": message_id},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_unrelated_negative_ack_cannot_reject_current_message(self):
        result = self.send([
            {"type": "NACK", "messageId": "previous-message", "content": "rejected"},
            lambda message_id: {"type": "ACK", "content": message_id},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_explicit_ack_identity_takes_precedence_over_human_content(self):
        result = self.send([
            lambda message_id: {"type": "ACK", "messageId": message_id, "content": "accepted"},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_notifications_do_not_consume_the_ack_wait_budget(self):
        result = self.send([
            *[{"type": "PRESENCE", "content": "online"}] * 4,
            lambda message_id: {"type": "ACK", "content": message_id},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_busy_socket_cannot_extend_the_total_ack_deadline(self):
        ticks = iter(range(10))
        clock = SimpleNamespace(time=lambda: 1800000000.0, monotonic=lambda: next(ticks))
        with patch.object(jd_chat, "time", clock):
            result = self.send([{"type": "PRESENCE", "content": "online"}] * 10)
        self.assertFalse(result.ok)
        self.assertEqual(result.status_code, 504)
        self.assertTrue(result.data["delivery_uncertain"])

    def test_apk_content_identity_is_preserved_when_ack_has_own_id(self):
        result = self.send([
            lambda message_id: {"type": "ACK", "messageId": "ack-frame-id", "content": message_id},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_nested_ack_and_structured_content_are_correlated(self):
        result = self.send([
            {"data": {"type": "ACK", "content": {"messageId": "previous-message"}}},
            lambda message_id: {"data": {"type": "ACK", "content": {"messageId": message_id}}},
        ])
        self.assertTrue(result.ok, result.error_info)

    def test_unrelated_ack_without_confirmation_remains_uncertain(self):
        result = self.send([{"type": "ACK", "content": "previous-message"}] * 3)
        self.assertFalse(result.ok)
        self.assertTrue(result.data["delivery_uncertain"])

    def test_current_negative_ack_still_reports_rejection(self):
        result = self.send([
            lambda message_id: {"type": "NACK", "messageId": message_id, "content": "rejected"},
        ])
        self.assertFalse(result.ok)
        self.assertTrue(result.data["delivery_rejected"])
        self.assertFalse(result.data["delivery_uncertain"])



class UnreadRegressionFixesTests(unittest.TestCase):
    def test_jd_send_read_receipt_ws_matches_apk_v162_frame_contract(self):
        sent = []
        captured_urls = []

        class Socket:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

            async def send(self, value):
                sent.append(json.loads(value))

            async def recv(self):
                raise TimeoutError("control frame expects no ACK")

        def fake_connect(url, **_kwargs):
            captured_urls.append(url)
            return Socket()

        session = SimpleNamespace(uid="42", token="test-token", raw_user={}, device_id="web-fixed-dev")
        client = JdChatClient("test-token", session=session, base_url="https://test.banghua.xin")
        try:
            with patch.dict(sys.modules, {"websockets": SimpleNamespace(connect=fake_connect)}):
                outcome = client.send_read_receipt_ws("42", ["717476", "11375", "717476", "42"])
        finally:
            client.close()

        self.assertTrue(outcome.ok, outcome.error_info)
        self.assertEqual(outcome.data["sent_peers"], ["717476", "11375"])
        self.assertEqual(len(sent), 2)
        self.assertIn("wss://testchat.banghua.xin/ws/chat?", captured_urls[0])
        self.assertIn("deviceId=web-fixed-dev", captured_urls[0])
        for frame, expected_to in zip(sent, (717476, 11375)):
            self.assertEqual(frame["fromUserId"], 42)
            self.assertEqual(frame["toUserId"], expected_to)
            self.assertEqual(frame["type"], "READ_RECEIPT")
            self.assertEqual(frame["content"], "")
            self.assertEqual(frame["status"], "SENT")
            self.assertIsInstance(frame["timestamp"], int)
            self.assertTrue(frame["messageId"])

    def test_bff_im_read_triggers_http_read_and_ws_read_receipt_when_tim_suspended(self):
        from bbw_web import bff_server

        http_reads = []
        ws_receipts = []

        class FakeJdChat:
            def mark_conversation_read(self, *, peer_id, timeout=None, deadline=None):
                http_reads.append(peer_id)
                return SimpleNamespace(ok=True, status_code=200, data={"ok": True})

            def send_read_receipt_ws(self, sender_id, peer_ids, *, timeout=None):
                ws_receipts.append((sender_id, list(peer_ids)))
                return SimpleNamespace(ok=True, status_code=200, data={"sent_peers": list(peer_ids)})

        app = SimpleNamespace(session=SimpleNamespace(uid="42"))
        web_user = SimpleNamespace(
            app=app,
            native=SimpleNamespace(jd_chat=FakeJdChat(), tim_rest=SimpleNamespace()),
            authentication_source="provider",
            conversation_message_peers={"717476"},
        )

        class Harness:
            path = "/api/im/read"
            _request_local_read_marker = None
            _request_budget_config = {"provider_timeout_seconds": 2.0}
            _request_dependency_breakers = None
            _request_id = "req-read-1"

            def __init__(self):
                self.response = None

            def _request_read_sync_enqueuer(self, **_kwargs):
                return {"durable": False}

            def _check_api_origin(self):
                return True

            def body(self):
                return {"peer": "717476", "receipt_messages": []}

            def sid(self):
                return "sid-read"

            def user(self, _sid):
                return web_user

            def _allow_sensitive_action(self, *_args, **_kwargs):
                return True

            def ok(self, obj, status=200, **_kwargs):
                self.response = (status, obj)
                return self.response

        old_store = bff_server.STORE
        bff_server.STORE = SimpleNamespace()
        try:
            with patch.object(bff_server.Handler, "web_user_capabilities", return_value={}), patch.object(
                bff_server.Handler, "can_view_message_peer", return_value=True
            ), patch.object(bff_server.Handler, "acquire_peer_request_gate", return_value=None):
                harness = Harness()
                bff_server.Handler.do_POST(harness)
        finally:
            bff_server.STORE = old_store

        self.assertIsNotNone(harness.response)
        status, payload = harness.response
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(http_reads, ["717476"])
        self.assertEqual(ws_receipts, [("42", ["717476"])])
        self.assertEqual(payload["jd_read_peers"], ["717476"])
        self.assertEqual(payload["jd_receipt_peers"], ["717476"])
        self.assertEqual(payload["compatibility_sync"], "failed")

    def test_backend_read_watermarks_clamp_stale_unread_and_allow_newer_activity(self):
        from datetime import UTC, datetime
        import uuid
        from bbw_web import bff_server

        items = [
            {
                "peer_id": "11375",
                "timestamp": "2026-12-10T05:24:53+00:00",
                "unread_count": 3,
                "source": "tim_rest",
            },
            {
                "peer_id": "717476",
                "timestamp": "2026-12-10T15:00:00+00:00",
                "unread_count": 2,
                "source": "jd_chat",
            },
        ]
        changed = bff_server._apply_conversation_read_watermarks(
            items,
            {
                "11375": "2026-12-10T05:25:00+00:00",
                "717476": "2026-12-10T14:00:00+00:00",
            },
        )
        self.assertTrue(changed)
        self.assertEqual(items[0]["unread_count"], 0)
        self.assertEqual(items[0]["read_through_at"], "2026-12-10T05:25:00+00:00")
        self.assertEqual(items[1]["unread_count"], 2)

        # Also verify jobs._upsert_conversations honors existing read_through_at
        owner_id = uuid.uuid4()
        t_read = datetime(2026, 12, 10, 8, 1, 35, tzinfo=UTC)
        t_old_msg = datetime(2026, 12, 10, 6, 47, 10, tzinfo=UTC)
        existing_conv = SimpleNamespace(
            upstream_conversation_id="C2C717476",
            peer_upstream_uid="717476",
            kind="direct",
            title="Peer",
            unread_count=0,
            unread_observed_at=t_read,
            last_message_at=t_old_msg,
            extra_data={"read_through_at": t_read.isoformat()},
        )
        written_batches = []

        class FakeRepo:
            def __init__(self, _db):
                pass

            def list_by_upstream_ids(self, *_args):
                return {"C2C717476": existing_conv}

            def upsert_many(self, batch):
                written_batches.extend(batch)
                return [SimpleNamespace(upstream_conversation_id=b["upstream_conversation_id"]) for b in batch]

        stale_tim_candidate = jobs._conversation_candidate(
            owner_user_id=owner_id,
            peer_uid="717476",
            unread_count=4,
            unread_observed_at=datetime(2026, 12, 10, 14, 23, 20, tzinfo=UTC),
            last_message_at=t_old_msg,
            metadata={"last_source": "tim"},
        )
        with patch.object(jobs, "ConversationRepository", FakeRepo):
            jobs._upsert_conversations(None, owner_user_id=owner_id, candidates=[stale_tim_candidate])
        self.assertEqual(len(written_batches), 1)
        self.assertEqual(written_batches[0]["unread_count"], 0)
        self.assertEqual(written_batches[0]["extra_data"]["read_through_at"], t_read.isoformat())

    def test_frontend_authority_isolation_persistent_watermark_and_live_replay_guard(self):
        import pathlib
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required")
        root = pathlib.Path(__file__).resolve().parents[1]
        app_js = (root / "bbw_web" / "static" / "app.js").read_text(encoding="utf-8")

        def slice_between(start_marker: str, end_marker: str) -> str:
            return start_marker + app_js.split(start_marker, 1)[1].split(end_marker, 1)[0]

        read_storage_block = slice_between(
            "const CONVERSATION_READ_LIMIT = 1000;",
            "function ensureMessageSyncChannel()",
        )
        live_apply_block = slice_between(
            "function applyJdLiveMessages(rows) {",
            "function pollJdLiveMessages(",
        )
        merge_helpers_block = slice_between(
            "function preserveConversationDisplayName(preferred, fallback) {",
            "function applyCachedConversationProfile(item) {",
        )

        script = f"""
const storageMap = new Map();
const localStorage = {{
  getItem: (k) => (storageMap.has(k) ? storageMap.get(k) : null),
  setItem: (k, v) => storageMap.set(k, String(v)),
  removeItem: (k) => storageMap.delete(k),
}};
const S = {{
  user: {{ uid: '42' }},
  route: 'nearby',
  activePeer: '',
  showAllConversations: true,
  conversationAuthorityProvider: '',
  dismissedConversationPeers: new Map(),
  readConversationPeers: new Map(),
  readConversationAccount: '',
  conversations: [],
  imMessages: [],
}};
function messageSyncAccountId() {{ return String(S.user?.uid || ''); }}
function conversationPeer(item) {{ return String(item?.peer_id || item?.conversation_user || ''); }}
function conversationInSelectedRange() {{ return true; }}
function applyCachedConversationProfile(item) {{ return item; }}
function conversationNameIsPlaceholder(name, peer) {{ return !name || name === peer; }}
function conversationDisplayName(item) {{ return String(item?.nickname || item?.peer_id || ''); }}
function conversationAvatar(item) {{ return String(item?.avatar || ''); }}
function conversationAvatarFallback(item) {{ return String(item?.avatar_fallback || ''); }}
function validAvatarValue(...vals) {{ return vals.find((v) => v && String(v).trim()) || ''; }}
function conversationProfileResolved(item) {{ return Boolean(item?.profile_resolved); }}
function timMessageEntry(raw, peer, me) {{
  const from = String(raw?.from || raw?.fromUserId || '');
  return {{
    id: String(raw?.id || raw?.messageId || ''),
    peer,
    type: from === me ? 'mine' : 'theirs',
    text: String(raw?.text || raw?.content || ''),
    timestamp: Number(raw?.timestamp || raw?.time || 0),
    sequence: String(raw?.sequence || ''),
  }};
}}
function timMessageSequence(raw) {{ return String(raw?.sequence || raw?.seq || ''); }}
function messagePreview(entry) {{ return String(entry?.text || ''); }}
function tuiEmojiPreviewText(t) {{ return String(t || ''); }}
function canStartPrivateChat() {{ return true; }}
function messagesReferToSameMessage(a, b) {{ return Boolean(a.id && a.id === b.id); }}
function isVisibleActiveConversation(peer) {{ return S.route === 'msg' && S.activePeer === peer; }}
function ensureConversationForPeer(peer) {{
  let c = S.conversations.find((x) => conversationPeer(x) === peer);
  if (!c) {{
    c = {{ peer_id: peer, conversation_type: 'C2C', source: 'local', unread_count: 0, unread_observed_at: 0, unread_authoritative: false, timestamp: 0 }};
    S.conversations.push(c);
  }}
  return c;
}}
function addImMessage(text, type, peer, entry) {{ S.imMessages.push({{ ...entry, text, type, peer }}); }}
function updateConversationPreviewFromMessages(peer) {{}}
function invalidateChatAssistSuggestion() {{}}
function scheduleChatAssistRefresh() {{}}
function recalculateUnreadTotal() {{}}
function refreshMessageConversationRegion() {{}}
function persistDismissedConversationPeers() {{}}

{read_storage_block}
{merge_helpers_block}
{live_apply_block}

// 1. Root Cause 1: JD unread_count=0 at T+2s must NOT be overwritten by TIM unreadCount=3 at T+7s
syncReadConversationAccount();
const jdConv = {{
  conversation_id: 'C2C717476',
  conversation_type: 'C2C',
  source: 'jd_chat',
  provider: 'jd-chat',
  peer_id: '717476',
  last_message: '你好',
  timestamp: 1765378030000,
  preview_timestamp: 1765378030000,
  unread_count: 0,
  unread_observed_at: 1000,
  unread_authoritative: true,
}};
S.conversations = mergeConversationSources([jdConv], []);
const lateTimConv = {{
  conversation_id: 'C2C717476',
  conversation_type: 'C2C',
  source: 'tim',
  peer_id: '717476',
  last_message: '你好',
  timestamp: 1765378030000,
  preview_timestamp: 1765378030000,
  unread_count: 3,
  unread_observed_at: 7000,
  unread_authoritative: true,
}};
S.conversations = mergeConversationSources(S.conversations, [lateTimConv]);
if (S.conversations[0].unread_count !== 0) {{
  throw new Error('Late TIM overwrote JD unread=0: ' + JSON.stringify(S.conversations[0]));
}}
if (S.conversations[0].provider !== 'jd-chat') {{
  throw new Error('JD provider authority was lost after TIM merge: ' + JSON.stringify(S.conversations[0]));
}}

// Second TIM update still cannot overwrite preserved JD authority
S.conversations = mergeConversationSources(S.conversations, [{{ ...lateTimConv, unread_observed_at: 12000 }}]);
if (S.conversations[0].unread_count !== 0) {{
  throw new Error('Second TIM update overwrote JD unread=0');
}}

// Reverse race: TIM arrives first with unread=3, then JD arrives with unread=0
const reversed = mergeConversationSources([jdConv], [{{ ...lateTimConv, unread_observed_at: 500 }}]);
if (reversed[0].unread_count !== 0) {{
  throw new Error('JD failed to clear earlier TIM unread');
}}

// Session-level JD primary flag suppresses normalizeTimConversation unread authority
S.conversationAuthorityProvider = 'jd-chat';
const normalizedTim = normalizeTimConversation({{
  conversationID: 'C2C11375',
  unreadCount: 5,
  userProfile: {{ userID: '11375', nick: 'User' }},
  lastMessage: {{ lastTime: 1765344293, messageForShow: 'hi' }},
}});
if (normalizedTim.unread_count !== 0 || normalizedTim.unread_authoritative !== false) {{
  throw new Error('Compatibility TIM unread was not suppressed when JD is primary');
}}

// 2. Root Cause 2a: readConversationPeers persists across logout & re-login
rememberConversationReadThrough('11375', 1765344293000);
// Simulate logout cleanup
S.readConversationAccount = '';
S.readConversationPeers.clear();
S.user = null;
syncReadConversationAccount();
if (S.readConversationPeers.size !== 0) throw new Error('Logout did not clear memory map');
// Re-login same user
S.user = {{ uid: '42' }};
syncReadConversationAccount();
if (S.readConversationPeers.get('11375') !== 1765344293000) {{
  throw new Error('Re-login lost persisted read watermark: ' + S.readConversationPeers.get('11375'));
}}

// 3. Root Cause 2b: applyJdLiveMessages blocks historical WS replay on fresh login
S.imMessages = [];
S.conversations = [{{ ...jdConv }}];
S.readConversationPeers.clear(); // Even on a brand-new browser with empty localStorage!
applyJdLiveMessages([{{
  id: 'hist-msg-1',
  from: '717476',
  to: '42',
  text: '你好',
  timestamp: 1765378030000,
}}]);
if (S.conversations[0].unread_count !== 0) {{
  throw new Error('Historical WS replay falsely incremented unread_count to ' + S.conversations[0].unread_count);
}}

// Genuine new message with timestamp > snapshot MUST still increment unread_count
applyJdLiveMessages([{{
  id: 'new-msg-2',
  from: '717476',
  to: '42',
  text: '新消息',
  timestamp: 1765378099000,
}}]);
if (S.conversations[0].unread_count !== 1) {{
  throw new Error('Genuine new live message failed to increment unread_count: ' + S.conversations[0].unread_count);
}}
console.log('FRONTEND_REGRESSION_TESTS_OK');
"""
        proc = subprocess.run(
            [node, "-"],
            input=script,
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("FRONTEND_REGRESSION_TESTS_OK", proc.stdout)

if __name__ == "__main__":
    unittest.main()
