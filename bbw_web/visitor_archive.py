"""Project authenticated visitor pages. No profile field identifies a visit."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from bbw_prod.models import ActivityEvent, ExternalAccount, Relationship
from bbw_web.social_notices import VISIT_TIMES, visit_time_ms

PATH = "/api/social/visitors"
VISIT_RETENTION = timedelta(days=180)


def expired_visits(now: datetime):
    scope = or_(
        and_(ActivityEvent.provider == "beibeiwu", ActivityEvent.event_type.in_((
            "social.visit.received", "social.visit.sent", "api.api.social.visit", "api.api.social.visitors",
        ))),
        and_(ActivityEvent.provider == "web-local", ActivityEvent.event_type.in_((
            "social.profile.visit.incoming", "social.profile.visit.outgoing",
        ))),
    )
    # Old snapshot events have an ingestion timestamp in occurred_at.
    clock = func.coalesce(ActivityEvent.visit_observed_at, ActivityEvent.occurred_at)
    return and_(scope, clock <= now - VISIT_RETENTION)


def expired_visitor_profiles(now: datetime):
    return and_(
        Relationship.provider == "beibeiwu",
        Relationship.kind.in_(("visitor", "profile_view")),
        func.coalesce(Relationship.visit_observed_at, Relationship.updated_at) <= now - VISIT_RETENTION,
    )


def purge_visits(db, *, now: datetime, limit: int = 5000) -> tuple[int, int]:
    """Lock only expired visit rows; never touch friend, grant or block records."""
    def purge(model, predicate, clock):
        ids = (
            select(model.id).where(predicate).order_by(clock, model.id)
            .limit(max(1, min(limit, 5000))).with_for_update(skip_locked=True)
        )
        result = db.execute(
            delete(model).where(model.id.in_(ids)).execution_options(synchronize_session=False)
        )
        return int(result.rowcount or 0)

    return (
        purge(ActivityEvent, expired_visits(now), ActivityEvent.occurred_at),
        purge(Relationship, expired_visitor_profiles(now), Relationship.visit_observed_at),
    )


def _clock_columns(profile):
    return [profile[name].astext.label(name) for name in VISIT_TIMES]


def record_outgoing_visit(db, *, event: ActivityEvent, peer: str, now: datetime):
    """A confirmed view can advance, but never backdate, the latest projection."""
    observed = event.occurred_at
    if observed <= now - VISIT_RETENTION:
        return None
    stmt = insert(Relationship).values(
        owner_user_id=event.owner_user_id, provider=event.provider, kind="profile_view",
        subject_upstream_uid=peer, status="active", started_at=observed, visit_observed_at=observed,
        extra_data={
            "visit_ms": int(observed.timestamp() * 1000), "last_event_type": event.event_type,
            "last_event_at": observed.isoformat(),
        },
    )
    newer = stmt.excluded
    return db.scalar(stmt.on_conflict_do_update(
        constraint="uq_relationships_owner_subject",
        set_={"started_at": observed, "visit_observed_at": observed, "metadata": newer.metadata,
              "status": "active", "ended_at": None, "updated_at": func.now()},
        where=or_(Relationship.visit_observed_at.is_(None), Relationship.visit_observed_at < observed),
    ).returning(Relationship.id))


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
    cutoff_ms = int((now - VISIT_RETENTION).timestamp() * 1000)
    for peer, profile in entries:
        if not peer or peer == own_uid:
            continue
        stamp = visit_time_ms(profile, now=now)
        if stamp and stamp <= cutoff_ms:
            continue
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
        Relationship.extra_data["visit_ms"].astext.label("visit_ms"),
        *_clock_columns(Relationship.extra_data["profile"]),
    ).where(
        Relationship.owner_user_id == owner, Relationship.provider == provider,
        Relationship.kind == kind, Relationship.subject_upstream_uid.in_(latest),
        Relationship.visit_observed_at.is_(None),
    )
    for row in db.execute(previous).mappings():
        peer = row["peer"]
        old_ms = visit_time_ms({"visit_time": row["visit_ms"]}, now=now) or visit_time_ms(row, now=now)
        if old_ms > latest[peer][0]:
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
            visit_observed_at=observed or now,
        ))
    changed = 0
    if rows:
        stmt = insert(Relationship).values(rows)
        incoming = stmt.excluded
        # Use the typed clock under the conflict lock. An undated card can be
        # inserted, but re-importing it must not extend its retention forever.
        stmt = stmt.on_conflict_do_update(
            constraint="uq_relationships_owner_subject",
            set_={
                "status": "active", "ended_at": None, "updated_at": func.now(),
                "started_at": incoming.started_at,
                "visit_observed_at": incoming.visit_observed_at,
                "metadata": incoming.metadata,
            },
            where=and_(
                incoming.metadata["visit_ms"].astext != "0",
                or_(
                    Relationship.visit_observed_at.is_(None),
                    Relationship.extra_data["visit_ms"].astext == "0",
                    Relationship.visit_observed_at < incoming.visit_observed_at,
                ),
            ),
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
