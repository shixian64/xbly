"""Authenticated JD live polling: provider event -> durable archive -> browser."""
from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from contextlib import nullcontext

from bbw_web import jd_messages
from bbw_web.conversation_state import (
    SYSTEM_CUSTOMER_SERVICE_UID,
    is_conversation_dismissed,
    merge_dismissed_watermarks,
    provider_sequence,
)

LOGGER = logging.getLogger(__name__)


def _live_peer(frame, account, blocked_peers):
    sender = str(frame.get('fromUserId') or '')
    recipient = str(frame.get('toUserId') or '')
    if sender == recipient or account not in {sender, recipient}:
        return ''
    peer = recipient if sender == account else sender
    if peer == SYSTEM_CUSTOMER_SERVICE_UID or peer in blocked_peers:
        return ''
    return peer


def _authorized_peers(persistence, identity, peers):
    if not peers:
        return set()
    authorize = getattr(persistence, 'authorized_message_peers', None)
    if callable(authorize):
        # Never fall back to a different policy on a failed bulk lookup.
        return peers.intersection(authorize(identity, peers))
    # Lightweight providers predating the batch API still have to authorize.
    return {peer for peer in peers if persistence.can_message_peer(identity, peer)}


def _visible_committed_items(user, identity, persistence, items, peers):
    # If loading a durable dismissal fails, return no cursor rather than
    # revealing old hidden items and permanently consuming this live batch.
    lookup = getattr(persistence, 'conversation_dismissed_watermarks', None)
    durable = lookup(identity, peers) if callable(lookup) else {}
    dismissed = {str(peer): dict(wm) for peer, wm in durable.items() if isinstance(wm, dict)}
    with user.lock:
        # A whole-conversation read must also guard against deliveries newer
        # than the last HTTP conversation list, even when hidden by a watermark.
        latest = getattr(user, 'jd_latest_peer_sequences', None)
        if not isinstance(latest, dict):
            latest = user.jd_latest_peer_sequences = {}
        for item in items:
            peer = str(item['peer_id'])
            seq = provider_sequence(item.get('sequence'))
            if seq > provider_sequence(latest.get(peer)):
                latest[peer] = seq
        memory = getattr(user, 'jd_dismissed_peers', None) or {}
        for peer in peers:
            if isinstance(memory.get(peer), dict):
                dismissed[peer] = merge_dismissed_watermarks(dismissed.get(peer), memory[peer])

    if not dismissed:
        return items
    visible = []
    for item in items:
        wm = dismissed.get(str(item['peer_id']))
        if wm and is_conversation_dismissed(
            {
                'message_id': item.get('id') or item.get('message_id') or '',
                'activity_sequence': item.get('sequence') or item.get('msg_sequence') or '',
                'timestamp': item.get('time') or item.get('timestamp') or '',
            },
            wm,
        ):
            continue
        visible.append(item)
    return visible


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
    client = getattr(getattr(user, 'native', None), 'jd_chat', None)
    sid = getattr(user, 'web_sid', None)

    def current_runtime():
        return (
            not getattr(user, 'runtime_retired', False)
            and sid == getattr(user, 'web_sid', None)
            and account == str(getattr(user.app.session, 'uid', '') or '')
            and client is getattr(getattr(user, 'native', None), 'jd_chat', None)
        )

    if not account or not current_runtime():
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
        poll = getattr(client, 'poll_live', None)
        if not callable(poll):
            return failure('JD_LIVE_UNAVAILABLE', '实时消息接收暂不可用')
        # Serialize cursor processing, but don't monopolize the user's general
        # lock during database authorization, archive and watermark lookups.
        with getattr(user, 'live_poll_lock', nullcontext()):
            with user.lock:
                if not current_runtime():
                    return failure('JD_LIVE_IDENTITY_MISMATCH', '消息身份已变化，请重新登录', 401)
                batch = poll(cursor, limit=50)
                poll_controls = getattr(client, 'poll_live_controls', None)
                ctrl_batch = poll_controls(control_cursor, limit=50) if callable(poll_controls) else {}
            rows = batch.get('items', [])[:50]
            controls = ctrl_batch.get('items', [])[:50]
            message_peers = [_live_peer(row, account, blocked_peers) for row in rows]
            control_peers = [_live_peer(row, account, blocked_peers) for row in controls]
            targets = set(message_peers).union(control_peers) - {''}
            allowed = _authorized_peers(persistence, identity, targets)
            if not current_runtime():
                return failure('JD_LIVE_IDENTITY_MISMATCH', '消息身份已变化，请重新登录', 401)
            groups = defaultdict(list)
            positions = {}
            refresh_conversations = False
            last = str(batch.get('cursor') or '').partition(':')[2]
            offset = max(0, int(last) - len(rows)) if last.isdecimal() else 0
            for position, (raw, peer) in enumerate(zip(rows, message_peers), start=offset + 1):
                if not peer:
                    continue
                if peer not in allowed:
                    # A first-time incoming C2C frame from a non-blacklisted sender
                    # is never exposed directly before /api/im/conversations verifies
                    # and grants the upstream conversation, but hinting the browser
                    # to refresh its conversation summary immediately eliminates the
                    # 25-60s polling delay without leaking sender identity or text.
                    if str(raw.get('fromUserId') or '') == peer:
                        refresh_conversations = True
                    continue
                groups[peer].append(raw)
                positions[peer, str(raw.get('messageId') or '')] = position

            def position_of(item):
                peer = item.get('to') if item.get('from') == account else item.get('from')
                return positions.get((str(peer), str(item.get('id') or '')), 0)

            items = []
            for peer, rows in groups.items():
                payload = jd_messages.message_envelope(rows, account, peer, require_exact_pair=True)
                items.extend(payload['items'])
            if items:
                if len(groups) > 1:
                    # Normalizing by peer must not turn A1, B2, A3 into
                    # A1, A3, B2 and pick B2 as the newest notification.
                    items.sort(key=lambda item: (*jd_messages.message_order(item), position_of(item)))
            read_receipt_peers = []
            read_receipt_times = {}
            revoked_messages = []
            next_control_cursor = str(ctrl_batch.get('cursor') or '')
            if controls:
                seen_rcpt = set()
                for ctrl, c_peer in zip(controls, control_peers):
                    if c_peer not in allowed:
                        continue
                    c_sender = str(ctrl.get('fromUserId') or '')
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
                        if target_mid and len(target_mid) <= 512 and not any(ord(ch) < 32 for ch in target_mid):
                            revoked_messages.append({
                                'peer': c_peer,
                                'message_id': target_mid,
                                'from': c_sender,
                            })
            if items or revoked_messages:
                # Only authorized controls from the live adapter reach this
                # side channel, never a browser-supplied history envelope.
                envelope = {'path': '/api/im/messages', 'query': {}, 'response_data': {'ok': True, 'items': items}}
                if revoked_messages:
                    envelope['jd_recalls'] = revoked_messages
                result = persistence.archive_jd_live_messages(identity, [envelope])
                if result.get('ok') is not True:
                    raise RuntimeError('JD live archive did not commit')
                recalled = {tuple(key) for key in result.get('recalled_items', [])}
                for event in revoked_messages:
                    recipient = event['peer'] if event['from'] == account else account
                    recalled.add((event['from'], recipient, event['message_id']))
                for item in items:
                    if (item.get('from'), item.get('to'), item.get('id')) in recalled:
                        jd_messages.redact_recall(item)
                if items:
                    items = _visible_committed_items(user, identity, persistence, items, list(groups))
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
            with user.lock:
                if not current_runtime():
                    return failure('JD_LIVE_IDENTITY_MISMATCH', '消息身份已变化，请重新登录', 401)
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
