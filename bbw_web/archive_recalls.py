"""Owner-scoped archive serialization and transactional JD recall tombstones."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Iterable

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from bbw_prod.message_visibility import recalled_preview, redact_provider_message
from bbw_prod.models import Conversation, JdMessageRecall, Message


RecallKey = tuple[str, str, str]  # sender, recipient, stored native id


def _lock(db: Any, owner: Any) -> None:
    # Row locks alone cannot serialize 'message absent' with 'marker absent'.
    # Take the same transaction lock *before* touching any conversation.
    db.scalar(select(func.pg_advisory_xact_lock(func.hashtextextended("jd-archive:" + str(owner), 0))))


def lookup(db: Any, owner: Any, account: Any, native_ids: Iterable[str], now: datetime) -> set[RecallKey]:
    # TIM sequences and full IDs also use different keys. Serialize their
    # absence checks before touching conversations, including TIM-only batches
    # with no JD IDs. Keep the existing lock key during rolling upgrades.
    _lock(db, owner)
    ids = set(filter(None, native_ids))
    if not ids:
        return set()
    rows = db.execute(select(
        JdMessageRecall.sender_uid, JdMessageRecall.recipient_uid, JdMessageRecall.upstream_message_id,
    ).where(
        JdMessageRecall.owner_user_id == owner,
        JdMessageRecall.external_account_id == account.id,
        JdMessageRecall.upstream_message_id.in_(ids),
        JdMessageRecall.expires_at > now,
    ))
    return {(sender, recipient, mid) for sender, recipient, mid in rows}


def record(db: Any, owner: Any, account: Any, events: list[dict], now: datetime, days: int) -> None:
    if not events:
        return
    if len(events) > 50:
        raise ValueError("too many recall events")
    me = str(account.upstream_uid)
    keys: set[RecallKey] = set()
    for event in events:
        sender, peer, mid = event["from"], event["peer"], event["message_id"]
        if not peer or len(peer) > 128 or peer == me or sender not in (me, peer) or not mid or len(mid) > 256:
            raise ValueError("invalid recall identity")
        recipient = peer if sender == me else me
        keys.add((sender, recipient, mid))
    _lock(db, owner)
    markers = insert(JdMessageRecall).values([
        {"owner_user_id": owner, "external_account_id": account.id, "upstream_message_id": mid,
         "sender_uid": sender, "recipient_uid": recipient, "expires_at": now + timedelta(days=days)}
        for sender, recipient, mid in sorted(keys)
    ])
    # Once a marker has expired, receiving the same control must behave
    # identically before and after the retention worker deletes that row.
    # Replays within its lifetime must not turn the deadline into a sliding TTL.
    db.execute(markers.on_conflict_do_update(
        index_elements=list(JdMessageRecall.__table__.primary_key.columns),
        set_={"expires_at": markers.excluded.expires_at},
        where=JdMessageRecall.expires_at <= now,
    ))
    # No synthetic conversation or message when a control arrives first.
    peers = {recipient if sender == me else sender for sender, recipient, _ in keys}
    conversations = db.scalars(select(Conversation).where(
        Conversation.owner_user_id == owner, Conversation.provider == "tim",
        Conversation.peer_upstream_uid.in_(peers),
    ).order_by(Conversation.id).with_for_update())
    by_peer = {row.peer_upstream_uid: row for row in conversations}
    for sender, recipient, mid in keys:
        peer = recipient if sender == me else sender
        conversation = by_peer.get(peer)
        if conversation is None:
            continue
        meta = conversation.extra_data or {}
        direction = "outgoing" if sender == me else "incoming"
        if (meta.get("preview_provider") in ("jd_chat", "jd-chat")
                and meta.get("preview_message_id") == mid
                and meta.get("preview_direction") in (None, "", direction)):
            conversation.extra_data = recalled_preview(
                meta, min(conversation.last_message_at or now, now) + timedelta(days=days),
            )
    if not by_peer:
        return
    rows = db.scalars(select(Message).where(
        Message.owner_user_id == owner, Message.provider == "tim", Message.archive_channel == "jd-chat",
        Message.conversation_id.in_([row.id for row in by_peer.values()]),
        Message.upstream_message_id.in_({key[2] for key in keys}),
    ).order_by(Message.id).with_for_update())
    for row in rows:
        key = (row.sender_upstream_uid, row.recipient_upstream_uid, row.upstream_message_id)
        if key in keys:
            redact_provider_message(db, row, now, days=days)
    db.flush()
