"""Project authenticated visitor pages. No profile field identifies a visit."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import BigInteger, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from bbw_prod.models import ActivityEvent, ExternalAccount, Relationship
from bbw_web.social_notices import VISIT_TIMES, visit_time_ms

PATH = "/api/social/visitors"


def _clock_columns(profile):
    return [profile[name].astext.label(name) for name in VISIT_TIMES]


def archive_visitors(
    db, account: ExternalAccount, provider: str, direction: str,
    entries: list[tuple[str, dict[str, Any]]], now: datetime,
) -> dict[str, Any]:
    """Insert immutable arrival events and conditionally advance the latest profile."""
    if direction not in {"seen_me", "seen_by_me"}:
        raise ValueError("invalid visitor direction")
    outgoing = direction == "seen_by_me"
    kind = "profile_view" if outgoing else "visitor"
    event = "social.visit.sent" if outgoing else "social.visit.received"
    owner, own_uid = account.user_id, str(account.upstream_uid)
    latest: dict[str, tuple[int, dict]] = {}
    timed: dict[tuple[str, int], dict] = {}
    for peer, profile in entries:
        if not peer or peer == own_uid:
            continue
        stamp = visit_time_ms(profile, now=now)
        if stamp:
            timed[peer, stamp] = profile
        if peer not in latest or stamp >= latest[peer][0]:
            latest[peer] = stamp, profile

    if not latest:
        return {"ok": True, "items": len(entries), "relationships": 0, "events": 0}

    # Pre-upgrade snapshots hashed the whole card, so a changed presence or
    # avatar cannot be matched by digest. Read only clocks for this owner,
    # direction and page of peers. Leave the old events and their keys intact.
    actor = ActivityEvent.actor_upstream_uid
    subject = ActivityEvent.subject_upstream_uid
    own, other = (actor, subject) if outgoing else (subject, actor)
    legacy = select(other.label("peer"), *_clock_columns(ActivityEvent.details["profile"])).where(
        ActivityEvent.owner_user_id == owner, ActivityEvent.provider == provider,
        ActivityEvent.event_type == event, ActivityEvent.upstream_event_id.like("snapshot:%"),
        own == own_uid, other.in_(latest),
    )
    for row in db.execute(legacy).mappings():
        timed.pop((row["peer"], visit_time_ms(row, now=now)), None)

    # Older projections have an ingestion-time last_seen_at. Compare the
    # original clock rather than treating that value as a newer visit.
    previous = select(
        Relationship.subject_upstream_uid.label("peer"),
        *_clock_columns(Relationship.extra_data["profile"]),
    ).where(
        Relationship.owner_user_id == owner, Relationship.provider == provider,
        Relationship.kind == kind, Relationship.subject_upstream_uid.in_(latest),
        Relationship.extra_data["visit_ms"].astext.is_(None),
    )
    for row in db.execute(previous).mappings():
        peer = row["peer"]
        if visit_time_ms(row, now=now) > latest[peer][0]:
            del latest[peer]

    rows = []
    for peer, (stamp, profile) in sorted(latest.items()):
        metadata = {"source_path": PATH, "profile": profile, "visit_ms": stamp}
        observed = datetime.fromtimestamp(stamp / 1000, UTC) if stamp else None
        if observed:
            metadata["last_seen_at"] = observed.isoformat()
        rows.append(dict(
            owner_user_id=owner, provider=provider, subject_upstream_uid=peer,
            kind=kind, status="active", started_at=observed or now, extra_data=metadata,
        ))
    changed = 0
    if rows:
        stmt = insert(Relationship).values(rows)
        incoming = stmt.excluded
        old_stamp = Relationship.extra_data["visit_ms"].astext.cast(BigInteger)
        new_stamp = incoming.metadata["visit_ms"].astext.cast(BigInteger)
        # A slower worker may finish an older page after the new one.
        stmt = stmt.on_conflict_do_update(
            constraint="uq_relationships_owner_subject",
            set_={
                "status": "active", "ended_at": None, "updated_at": func.now(),
                "started_at": func.least(Relationship.started_at, incoming.started_at),
                "metadata": Relationship.extra_data.op("||")(incoming.metadata),
            },
            where=or_(old_stamp.is_(None), new_stamp > old_stamp),
        )
        changed = len(db.scalars(stmt.returning(Relationship.id)).all())

    events = []
    for (peer, stamp), profile in sorted(timed.items()):
        identity = json.dumps([str(account.id), direction, own_uid, peer, stamp], separators=(",", ":"))
        key = hashlib.sha256(identity.encode()).hexdigest()
        events.append(dict(
            owner_user_id=owner, provider=provider, upstream_event_id=f"visit:v2:{key}",
            event_type=event, actor_upstream_uid=own_uid if outgoing else peer,
            subject_upstream_uid=peer if outgoing else own_uid,
            occurred_at=datetime.fromtimestamp(stamp / 1000, UTC),
            details={"source_path": PATH, "profile": profile},
        ))
    created = 0
    if events:
        stmt = insert(ActivityEvent).values(events).on_conflict_do_nothing(
            constraint="uq_activity_events_owner_source"
        )
        created = len(db.scalars(stmt.returning(ActivityEvent.id)).all())
    return {"ok": True, "items": len(entries), "relationships": changed, "events": created}
