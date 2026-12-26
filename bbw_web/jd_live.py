"""Authenticated JD live polling: provider event -> durable archive -> browser."""
from __future__ import annotations

import json
import logging
import re
from collections import defaultdict

from bbw_web import bff_server as legacy

LOGGER = logging.getLogger(__name__)


def live_messages(*, user, identity, persistence, cursor: str = '', control_cursor: str = '') -> tuple[int, dict]:
    """Called after the normal durable-session and API-rate-limit checks.

    The cursor is session-buffer-local, never a user selector. Only an existing
    authorized C2C relationship is exposed; all payloads are server-normalized.
    Archive failure returns no cursor so the same buffered batch can be retried.
    """
    def failure(code, message, status=503):
        return status, {'ok': False, 'code': code, 'error': message, 'retryable': status == 503}

    if identity is None or user is None:
        return failure('AUTH_REQUIRED', '请先登录', 401)
    account = str(identity.upstream_uid or '')
    if account != str(getattr(user.app.session, 'uid', '') or ''):
        return failure('JD_LIVE_IDENTITY_MISMATCH', '消息身份已变化，请重新登录', 401)
    if cursor and not re.fullmatch(r'[0-9a-f]{32}:[0-9]{1,18}', cursor):
        return failure('INVALID_LIVE_CURSOR', '实时消息游标无效', 400)
    if control_cursor and not re.fullmatch(r'[0-9a-f]{32}:[0-9]{1,18}', control_cursor):
        return failure('INVALID_LIVE_CURSOR', '实时控制游标无效', 400)
    try:
        # Do not widen messaging permission when the provider is degraded.
        # Complete owner-bound block snapshots must already exist.
        block_snapshot = persistence.trusted_message_block_snapshot(identity)
        if block_snapshot is None:
            return failure('MESSAGE_POLICY_NOT_READY', '私聊安全策略尚未就绪')
        blocked_peers = {
            str(uid or '').strip()
            for key in ('blacklist', 'blacklisted_by')
            for uid in (block_snapshot.get(key) or ())
            if str(uid or '').strip()
        }
        client = getattr(user.native, 'jd_chat', None)
        poll = getattr(client, 'poll_live', None)
        if not callable(poll):
            return failure('JD_LIVE_UNAVAILABLE', '实时消息接收暂不可用')
        with user.lock:
            batch = poll(cursor, limit=50)
            groups = defaultdict(list)
            positions = {}
            allowed = {}
            refresh_conversations = False
            rows = batch.get('items', [])[:50]
            last = str(batch.get('cursor') or '').partition(':')[2]
            offset = max(0, int(last) - len(rows)) if last.isdecimal() else 0
            for position, raw in enumerate(rows, start=offset + 1):
                sender = str(raw.get('fromUserId') or '')
                recipient = str(raw.get('toUserId') or '')
                if account not in {sender, recipient} or sender == recipient:
                    continue
                peer = recipient if sender == account else sender
                if not peer or peer == legacy.SYSTEM_CUSTOMER_SERVICE_UID or peer in blocked_peers:
                    continue
                if peer not in allowed:
                    allowed[peer] = persistence.can_message_peer(identity, peer)
                if not allowed[peer]:
                    # A first-time incoming C2C frame from a non-blacklisted sender
                    # is never exposed directly before /api/im/conversations verifies
                    # and grants the upstream conversation, but hinting the browser
                    # to refresh its conversation summary immediately eliminates the
                    # 25-60s polling delay without leaking sender identity or text.
                    if sender == peer:
                        refresh_conversations = True
                    continue
                groups[peer].append(raw)
                positions[peer, str(raw.get('messageId') or '')] = position

            def position_of(item):
                peer = item.get('to') if item.get('from') == account else item.get('from')
                return positions.get((str(peer), str(item.get('id') or '')), 0)

            items = []
            for peer, rows in groups.items():
                payload = legacy._jd_message_envelope({'ok': True, 'data': rows}, account, peer)
                items.extend(payload['items'])
            if items:
                if len(groups) > 1:
                    # Normalizing by peer must not turn A1, B2, A3 into
                    # A1, A3, B2 and pick B2 as the newest notification.
                    items.sort(key=lambda item: (*legacy._jd_message_sort_key(item)[:3], position_of(item)))
                envelopes = [{'path': '/api/im/messages', 'query': {}, 'response_data': {'ok': True, 'items': items}}]
                # Synchronous DB commit, not an in-memory/best-effort queue.
                # Replay is safe because archive ingestion is idempotent.
                result = persistence.archive_jd_live_messages(identity, envelopes)
                if result.get('ok') is not True:
                    raise RuntimeError('JD live archive did not commit')
                # The read endpoint clears a whole conversation upstream.
                # Its existing stale-snapshot guard must also know about
                # deliveries newer than the last HTTP conversation list.
                latest = getattr(user, 'jd_latest_peer_sequences', None)
                if not isinstance(latest, dict):
                    latest = user.jd_latest_peer_sequences = {}
                for item in items:
                    peer = str(item['peer_id'])
                    seq = legacy._conversation_sequence_value(item.get('sequence'))
                    if seq > legacy._conversation_sequence_value(latest.get(peer)):
                        latest[peer] = seq
                try:
                    live_peers = list(groups.keys())
                    merged_dismissed = {}
                    if hasattr(type(persistence), 'conversation_dismissed_watermarks'):
                        db_dismissed = persistence.conversation_dismissed_watermarks(
                            identity,
                            live_peers,
                        )
                        if isinstance(db_dismissed, dict):
                            for d_peer, d_wm in db_dismissed.items():
                                if isinstance(d_wm, dict):
                                    merged_dismissed[str(d_peer)] = dict(d_wm)
                    mem_dismissed = getattr(user, 'jd_dismissed_peers', None)
                    if isinstance(mem_dismissed, dict):
                        for d_peer, d_wm in mem_dismissed.items():
                            if isinstance(d_wm, dict):
                                merged_dismissed[str(d_peer)] = legacy._merge_dismissed_watermark_dicts(
                                    merged_dismissed.get(str(d_peer)),
                                    d_wm,
                                )
                    if merged_dismissed:
                        visible_live_items = []
                        for item in items:
                            i_sender = str(item.get('from') or '')
                            i_recipient = str(item.get('to') or '')
                            i_peer = i_recipient if i_sender == account else i_sender
                            wm = merged_dismissed.get(i_peer)
                            if wm and legacy._is_conversation_item_dismissed(
                                {
                                    'message_id': item.get('id') or item.get('message_id') or '',
                                    'activity_sequence': item.get('sequence') or item.get('msg_sequence') or '',
                                    'timestamp': item.get('time') or item.get('timestamp') or '',
                                },
                                wm,
                            ):
                                continue
                            visible_live_items.append(item)
                        items = visible_live_items
                except Exception:
                    LOGGER.warning('jd live dismiss filter skipped', exc_info=True)
            read_receipt_peers = []
            read_receipt_times = {}
            revoked_messages = []
            next_control_cursor = ''
            ctrl_batch = {}
            poll_controls = getattr(client, 'poll_live_controls', None)
            if callable(poll_controls):
                ctrl_batch = poll_controls(control_cursor, limit=50)
                next_control_cursor = str(ctrl_batch.get('cursor') or '')
                seen_rcpt = set()
                for ctrl in ctrl_batch.get('items', [])[:50]:
                    c_sender = str(ctrl.get('fromUserId') or '')
                    c_recipient = str(ctrl.get('toUserId') or '')
                    if account not in {c_sender, c_recipient} or c_sender == c_recipient:
                        continue
                    c_peer = c_recipient if c_sender == account else c_sender
                    if not c_peer or c_peer == legacy.SYSTEM_CUSTOMER_SERVICE_UID or c_peer in blocked_peers:
                        continue
                    if c_peer not in allowed:
                        allowed[c_peer] = persistence.can_message_peer(identity, c_peer)
                    if not allowed[c_peer]:
                        continue
                    c_type = str(ctrl.get('type') or '').upper()
                    if c_type == 'READ_RECEIPT' and c_sender == c_peer:
                        if c_peer not in seen_rcpt:
                            seen_rcpt.add(c_peer)
                            read_receipt_peers.append(c_peer)
                        stamp = ctrl.get('timestamp')
                        if type(stamp) in (int, float) and 0 < stamp < 10**14:
                            stamp_ms = int(stamp * 1000 if stamp < 10**11 else stamp)
                            read_receipt_times[c_peer] = max(stamp_ms, read_receipt_times.get(c_peer, 0))
                    elif c_type == 'RECALL_MESSAGE':
                        target_mid = str(ctrl.get('targetMessageId') or '').strip()
                        if target_mid:
                            revoked_messages.append({
                                'peer': c_peer,
                                'message_id': target_mid,
                                'from': c_sender,
                            })
            response_payload = {
                'ok': True, 'items': items, 'count': len(items), 'provider': 'jd-chat',
                'cursor': str(batch.get('cursor') or ''),
                'connected': batch.get('connected') is True,
                'gap': batch.get('gap') is True,
                'cursor_gap': batch.get('cursor_gap') is True or ctrl_batch.get('cursor_gap') is True,
                'has_more': batch.get('has_more') is True or ctrl_batch.get('has_more') is True,
                'message_has_more': batch.get('has_more') is True,
                'refresh_conversations': bool(refresh_conversations or revoked_messages),
                'history_complete': False,
            }
            if isinstance(batch.get('tail'), int):
                # Positions are receiver-local, not provider message IDs.
                # Expose only positions of authorized, non-dismissed messages.
                response_payload['tail'] = batch['tail']
                response_payload['live_positions'] = [position_of(item) for item in items]
            if next_control_cursor:
                response_payload['control_cursor'] = next_control_cursor
            if read_receipt_peers:
                response_payload['read_receipt_peers'] = read_receipt_peers
            if read_receipt_times:
                response_payload['read_receipt_times'] = read_receipt_times
            if revoked_messages:
                response_payload['revoked_messages'] = revoked_messages
            return 200, response_payload
    except Exception as exc:
        # Raw errors may contain provider URLs/tokens; log only the safe class name.
        LOGGER.warning(
            json.dumps(
                {
                    "event": "jd_live_unavailable",
                    "error_type": type(exc).__name__,
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return failure('JD_LIVE_UNAVAILABLE', '实时消息接收或归档暂不可用，请稍后重试')
