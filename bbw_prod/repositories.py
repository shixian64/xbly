"""同步 SQLAlchemy repositories。

业务对象查询默认要求 ``owner_user_id``。只有登录预检、管理员审计等明确的
系统边界允许不带 owner 查询。
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Generic, TypeVar

from sqlalchemy import Numeric, and_, case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .chat_retention import MANUAL_PREVIEW_DEADLINE
from .compatibility import (
    COMPATIBILITY_CANCELLED_REASON,
    new_compatibility_outbox_status,
)
from .models import (
    ActivityEvent,
    AdminSession,
    AdminUser,
    AuditLog,
    Conversation,
    ExternalAccount,
    InviteCode,
    InviteSystemSetting,
    MediaObject,
    Message,
    OperationOutbox,
    RawUpstreamResponse,
    Relationship,
    SyncCursor,
    SystemStorageQuota,
    User,
    UserCredential,
    WebSession,
    utcnow,
)


ModelT = TypeVar("ModelT")


def _message_search_index_pattern(value: str) -> str:
    """Match the database byte-token function, including for one-character terms."""

    normalized = str(value or "").strip().lower()
    encoded = "".join(f"x{byte:02x}" for byte in normalized.encode("utf-8"))
    return f"%{encoded}%"


class Repository(Generic[ModelT]):
    model: type[ModelT]

    def __init__(self, db: Session):
        self.db = db

    def add(self, item: ModelT, *, flush: bool = True) -> ModelT:
        self.db.add(item)
        if flush:
            self.db.flush()
        return item


class UserRepository(Repository[User]):
    model = User

    def get(self, user_id: uuid.UUID, *, for_update: bool = False) -> User | None:
        stmt = select(User).where(User.id == user_id)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def list(self, *, offset: int = 0, limit: int = 100, status: str | None = None) -> list[User]:
        stmt = select(User).order_by(User.created_at.desc()).offset(offset).limit(min(limit, 500))
        if status:
            stmt = stmt.where(User.status == status)
        return list(self.db.scalars(stmt))


class UserCredentialRepository(Repository[UserCredential]):
    model = UserCredential

    def get_for_user(
        self,
        user_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> UserCredential | None:
        stmt = select(UserCredential).where(UserCredential.user_id == user_id)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)


class ExternalAccountRepository(Repository[ExternalAccount]):
    model = ExternalAccount

    def get_user_binding(
        self,
        user_id: uuid.UUID,
        *,
        external_account_id: uuid.UUID | None = None,
        provider: str = "beibeiwu",
        for_update: bool = False,
    ) -> tuple[User, ExternalAccount] | None:
        stmt = (
            select(User, ExternalAccount)
            .join(ExternalAccount, ExternalAccount.user_id == User.id)
            .where(
                User.id == user_id,
                ExternalAccount.provider == provider,
            )
        )
        if external_account_id is not None:
            stmt = stmt.where(ExternalAccount.id == external_account_id)
        if for_update:
            stmt = stmt.with_for_update()
        row = self.db.execute(stmt).one_or_none()
        return (row[0], row[1]) if row is not None else None

    def get_for_user(
        self, user_id: uuid.UUID, *, provider: str = "beibeiwu", for_update: bool = False
    ) -> ExternalAccount | None:
        stmt = select(ExternalAccount).where(
            ExternalAccount.user_id == user_id, ExternalAccount.provider == provider
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def get_by_phone_hmac(
        self, phone_hmac: str, *, provider: str = "beibeiwu", for_update: bool = False
    ) -> ExternalAccount | None:
        stmt = select(ExternalAccount).where(
            ExternalAccount.provider == provider, ExternalAccount.phone_hmac == phone_hmac
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def get_by_upstream_uid(
        self, upstream_uid: str, *, provider: str = "beibeiwu", for_update: bool = False
    ) -> ExternalAccount | None:
        stmt = select(ExternalAccount).where(
            ExternalAccount.provider == provider, ExternalAccount.upstream_uid == upstream_uid
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)


class InviteCodeRepository(Repository[InviteCode]):
    model = InviteCode

    def get_by_hash(self, code_hash: str, *, for_update: bool = False) -> InviteCode | None:
        stmt = select(InviteCode).where(InviteCode.code_hash == code_hash)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def list(self, *, offset: int = 0, limit: int = 100) -> list[InviteCode]:
        stmt = (
            select(InviteCode)
            .order_by(InviteCode.created_at.desc())
            .offset(offset)
            .limit(min(limit, 500))
        )
        return list(self.db.scalars(stmt))


class InviteSystemSettingRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, *, for_update: bool = False) -> InviteSystemSetting | None:
        if not hasattr(self.db, "scalar"):
            return None
        stmt = select(InviteSystemSetting).where(InviteSystemSetting.id == 1)
        if for_update:
            stmt = stmt.with_for_update()
        row = self.db.scalar(stmt)
        return row if isinstance(row, InviteSystemSetting) else None

    def get_or_create(
        self,
        *,
        default_invite_required: bool = True,
        for_update: bool = False,
    ) -> InviteSystemSetting:
        row = self.get(for_update=for_update)
        if row is not None:
            return row
        row = InviteSystemSetting(
            id=1,
            invite_required=bool(default_invite_required),
        )
        self.db.add(row)
        self.db.flush()
        return row


class WebSessionRepository(Repository[WebSession]):
    model = WebSession

    def get_by_hash(self, sid_hash: str, *, for_update: bool = False) -> WebSession | None:
        stmt = select(WebSession).where(WebSession.sid_hash == sid_hash)
        if for_update:
            # A previous non-locking read may already have populated this
            # Session's identity map before a concurrent revocation committed.
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return self.db.scalar(stmt)

    def active_for_user(
        self,
        user_id: uuid.UUID,
        *,
        at: datetime | None = None,
        for_update: bool = False,
    ) -> list[WebSession]:
        now = at or utcnow()
        stmt = select(WebSession).where(
            WebSession.user_id == user_id,
            WebSession.revoked_at.is_(None),
            WebSession.idle_expires_at > now,
            WebSession.absolute_expires_at > now,
        )
        if for_update:
            # Concurrent bulk revocations acquire existing sessions in one
            # order; do not take user/account locks after these session locks.
            stmt = (
                stmt.order_by(WebSession.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        return list(self.db.scalars(stmt))


class AdminUserRepository(Repository[AdminUser]):
    model = AdminUser

    def get(self, admin_id: uuid.UUID, *, for_update: bool = False) -> AdminUser | None:
        stmt = select(AdminUser).where(AdminUser.id == admin_id)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def get_by_username(self, username: str, *, for_update: bool = False) -> AdminUser | None:
        stmt = select(AdminUser).where(AdminUser.username == username)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)


class AdminSessionRepository(Repository[AdminSession]):
    model = AdminSession

    def get_by_hash(self, sid_hash: str, *, for_update: bool = False) -> AdminSession | None:
        stmt = select(AdminSession).where(AdminSession.sid_hash == sid_hash)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)


class AuditLogRepository(Repository[AuditLog]):
    model = AuditLog

    def list_for_admin(
        self, admin_id: uuid.UUID, *, offset: int = 0, limit: int = 100
    ) -> list[AuditLog]:
        stmt = (
            select(AuditLog)
            .where(AuditLog.admin_user_id == admin_id)
            .order_by(AuditLog.created_at.desc())
            .offset(offset)
            .limit(min(limit, 500))
        )
        return list(self.db.scalars(stmt))

    def list_for_target_user(
        self, target_user_id: uuid.UUID, *, offset: int = 0, limit: int = 100
    ) -> list[AuditLog]:
        stmt = (
            select(AuditLog)
            .where(AuditLog.target_user_id == target_user_id)
            .order_by(AuditLog.created_at.desc())
            .offset(offset)
            .limit(min(limit, 500))
        )
        return list(self.db.scalars(stmt))

    def purge_expired(self, *, at: datetime | None = None) -> int:
        result = self.db.execute(delete(AuditLog).where(AuditLog.expires_at <= (at or utcnow())))
        return int(result.rowcount or 0)


class ConversationRepository(Repository[Conversation]):
    model = Conversation

    @staticmethod
    def _upsert_statement(values: dict[str, Any] | list[dict[str, Any]]):
        stmt = insert(Conversation).values(values)
        excluded = stmt.excluded
        # Multiple workers can commit snapshots in either order. Compare JD
        # positions inside the conflict update, not just before the INSERT.
        # Keep the activity time monotonic for the archive range/index.
        current = Conversation.extra_data
        incoming = excluded.metadata
        current_seq = current["preview_sequence"].astext
        incoming_seq = incoming["preview_sequence"].astext
        comparable = and_(
            current["preview_provider"].astext.in_(("jd-chat", "jd_chat")),
            incoming["preview_provider"].astext.in_(("jd-chat", "jd_chat")),
            current_seq.op("~")("^[1-9][0-9]{0,19}$"),
            incoming_seq.op("~")("^[1-9][0-9]{0,19}$"),
        )
        not_older = incoming_seq.cast(Numeric(20, 0)) >= current_seq.cast(Numeric(20, 0))
        unread_is_newer = and_(
            excluded.unread_observed_at.is_not(None),
            case((comparable, not_older), else_=True),
            or_(
                Conversation.unread_observed_at.is_(None),
                excluded.unread_observed_at >= Conversation.unread_observed_at,
            ),
        )
        last_message_is_newer = or_(
            Conversation.last_message_at.is_(None),
            and_(
                excluded.last_message_at.is_not(None),
                excluded.last_message_at >= Conversation.last_message_at,
            ),
        )
        same_channel = or_(
            current["preview_provider"].astext == incoming["preview_provider"].astext,
            current["preview_provider"].astext.in_(("jd_chat", "jd-chat"))
            & incoming["preview_provider"].astext.in_(("jd_chat", "jd-chat")),
        )
        same_message = and_(
            same_channel,
            or_(
                func.coalesce(current["preview_direction"].astext, "") == "",
                func.coalesce(incoming["preview_direction"].astext, "") == "",
                current["preview_direction"].astext == incoming["preview_direction"].astext,
            ),
            case(
                (and_(current["preview_message_id"].astext != "", incoming["preview_message_id"].astext != ""),
                 current["preview_message_id"].astext == incoming["preview_message_id"].astext),
                else_=and_(comparable, current_seq == incoming_seq),
            ),
        )
        use_incoming_preview = case(
            (and_(same_message, current["preview_revoked"].astext == "true"), False),
            (and_(same_message, incoming["preview_revoked"].astext == "true"), True),
            # Re-reading the same ordinary event after the original import
            # window cannot expire a held preview. A confirmed recall wins above.
            (and_(same_message, current["preview_expires_at"].astext == MANUAL_PREVIEW_DEADLINE,
                  incoming["preview_expires_at"].astext != MANUAL_PREVIEW_DEADLINE), False),
            (and_(same_message, current["preview_expires_at"].astext < incoming["preview_expires_at"].astext), False),
            (comparable, not_older),
            else_=last_message_is_newer,
        )
        metadata_without_preview = (
            excluded.metadata.op("-")("last_message")
            .op("-")("preview_timestamp")
            .op("-")("preview_expires_at")
            .op("-")("preview_origin")
            .op("-")("preview_direction")
            .op("-")("preview_sequence")
            .op("-")("preview_message_id")
            .op("-")("preview_provider")
            .op("-")("preview_revoked")
            .op("-")("preview_authoritative")
            .op("-")("preview_timestamp_inferred")
            .op("-")("last_source")
        )
        return stmt.on_conflict_do_update(
            constraint="uq_conversations_owner_source",
            set_={
                "peer_upstream_uid": excluded.peer_upstream_uid,
                "kind": excluded.kind,
                "title": func.coalesce(excluded.title, Conversation.title),
                "unread_count": case(
                    (unread_is_newer, excluded.unread_count),
                    else_=Conversation.unread_count,
                ),
                "unread_observed_at": case(
                    (unread_is_newer, excluded.unread_observed_at),
                    else_=Conversation.unread_observed_at,
                ),
                "last_message_at": case(
                    (last_message_is_newer, excluded.last_message_at),
                    else_=Conversation.last_message_at,
                ),
                "metadata": case(
                    (
                        use_incoming_preview,
                        Conversation.extra_data.op("||")(excluded.metadata),
                    ),
                    else_=Conversation.extra_data.op("||")(metadata_without_preview),
                ),
                "updated_at": func.now(),
            },
        ).returning(Conversation)

    def get_by_peer(
        self,
        owner_user_id: uuid.UUID,
        peer_upstream_uid: str,
        *,
        provider: str = "tim",
        kind: str = "direct",
    ) -> Conversation | None:
        return self.db.scalar(
            select(Conversation)
            .where(
                Conversation.owner_user_id == owner_user_id,
                Conversation.provider == provider,
                Conversation.peer_upstream_uid == peer_upstream_uid,
                Conversation.kind == kind,
            )
            .order_by(
                Conversation.last_message_at.desc().nullslast(),
                Conversation.updated_at.desc(),
            )
            .limit(1)
        )

    def exists_for_peer(
        self,
        owner_user_id: uuid.UUID,
        peer_upstream_uid: str,
        *,
        provider: str = "tim",
        kind: str = "direct",
    ) -> bool:
        return (
            self.db.scalar(
                select(Conversation.id)
                .where(
                    Conversation.owner_user_id == owner_user_id,
                    Conversation.provider == provider,
                    Conversation.peer_upstream_uid == peer_upstream_uid,
                    Conversation.kind == kind,
                )
                .limit(1)
            )
            is not None
        )

    def list_for_owner(
        self,
        owner_user_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        activity_since: datetime | None = None,
    ) -> list[Conversation]:
        stmt = (
            select(Conversation)
            .where(Conversation.owner_user_id == owner_user_id)
        )
        if activity_since is not None:
            stmt = stmt.where(Conversation.last_message_at >= activity_since)
        stmt = (
            stmt.order_by(
                Conversation.last_message_at.desc().nullslast(),
                Conversation.updated_at.desc(),
            )
            .offset(max(0, int(offset)))
            .limit(min(max(1, int(limit)), 500))
        )
        return list(self.db.scalars(stmt))

    def list_by_ids(
        self,
        owner_user_id: uuid.UUID,
        conversation_ids: list[uuid.UUID],
    ) -> list[Conversation]:
        ids = list(dict.fromkeys(conversation_ids))
        if not ids:
            return []
        return list(
            self.db.scalars(
                select(Conversation).where(
                    Conversation.owner_user_id == owner_user_id,
                    Conversation.id.in_(ids[:500]),
                )
            )
        )

    def list_for_peers(
        self,
        owner_user_id: uuid.UUID,
        peer_upstream_uids: list[str],
    ) -> list[Conversation]:
        peers = list(dict.fromkeys(str(peer or "").strip() for peer in peer_upstream_uids if str(peer or "").strip()))
        if not peers:
            return []
        stmt = (
            select(Conversation)
            .where(
                Conversation.owner_user_id == owner_user_id,
                Conversation.provider == "tim",
                Conversation.kind == "direct",
                Conversation.peer_upstream_uid.in_(peers[:500]),
            )
            .order_by(
                Conversation.last_message_at.desc().nullslast(),
                Conversation.updated_at.desc(),
            )
        )
        return list(self.db.scalars(stmt))

    def list_for_peers_with_latest(
        self,
        owner_user_id: uuid.UUID,
        peer_upstream_uids: list[str],
    ) -> list[tuple[Conversation, Message | None]]:
        peers = list(
            dict.fromkeys(
                str(peer or "").strip()
                for peer in peer_upstream_uids
                if str(peer or "").strip()
            )
        )
        if not peers:
            return []
        latest_message = Message.__table__.alias("latest_conversation_message")
        latest_message_id = (
            select(latest_message.c.id)
            .where(
                latest_message.c.owner_user_id == owner_user_id,
                latest_message.c.conversation_id == Conversation.id,
                latest_message.c.retention_expires_at > utcnow(),
            )
            .order_by(
                latest_message.c.occurred_at.desc(),
                latest_message.c.created_at.desc(),
            )
            .limit(1)
            .correlate(Conversation)
            .scalar_subquery()
        )
        stmt = (
            select(Conversation, Message)
            .outerjoin(
                Message,
                and_(
                    Message.id == latest_message_id,
                    Message.owner_user_id == owner_user_id,
                ),
            )
            .where(
                Conversation.owner_user_id == owner_user_id,
                Conversation.provider == "tim",
                Conversation.kind == "direct",
                Conversation.peer_upstream_uid.in_(peers[:500]),
            )
            .order_by(
                Conversation.last_message_at.desc().nullslast(),
                Conversation.updated_at.desc(),
            )
        )
        return [(row[0], row[1]) for row in self.db.execute(stmt)]

    def get(self, owner_user_id: uuid.UUID, conversation_id: uuid.UUID) -> Conversation | None:
        return self.db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id, Conversation.owner_user_id == owner_user_id
            )
        )

    def get_by_upstream(
        self, owner_user_id: uuid.UUID, provider: str, upstream_conversation_id: str
    ) -> Conversation | None:
        return self.db.scalar(
            select(Conversation).where(
                Conversation.owner_user_id == owner_user_id,
                Conversation.provider == provider,
                Conversation.upstream_conversation_id == upstream_conversation_id,
            )
        )

    def list_by_upstream_ids(
        self,
        owner_user_id: uuid.UUID,
        provider: str,
        upstream_conversation_ids: list[str],
    ) -> dict[str, Conversation]:
        ids = list(
            dict.fromkeys(
                str(item or "").strip()
                for item in upstream_conversation_ids
                if str(item or "").strip()
            )
        )
        if not ids:
            return {}
        rows = self.db.scalars(
            select(Conversation).where(
                Conversation.owner_user_id == owner_user_id,
                Conversation.provider == provider,
                Conversation.upstream_conversation_id.in_(ids[:500]),
            )
        )
        return {row.upstream_conversation_id: row for row in rows}

    def upsert(self, **values: Any) -> Conversation:
        return self.db.scalars(self._upsert_statement(values)).one()

    def upsert_many(self, values: list[dict[str, Any]]) -> list[Conversation]:
        if not values:
            return []
        return list(self.db.scalars(self._upsert_statement(values)))

    @staticmethod
    def _positive_sequence_int(value: Any) -> int:
        raw = str(value or "").strip()
        if not raw or not raw.isdigit() or len(raw) > 20:
            return 0
        try:
            parsed = int(raw)
        except (TypeError, ValueError):
            return 0
        return parsed if parsed > 0 else 0

    def mark_peers_read(
        self,
        owner_user_id: uuid.UUID,
        peer_upstream_uids: list[str],
        *,
        observed_at: datetime | None = None,
        read_through_at: datetime | None = None,
        read_sequences: Mapping[str, Any] | None = None,
    ) -> int:
        # The receipt is a snapshot, not permission to read everything that
        # happened to arrive by the time this transaction (or a retry) runs.
        peers = list(dict.fromkeys(
            str(peer or "").strip() for peer in peer_upstream_uids if str(peer or "").strip()
        ))[:100]
        if not peers:
            return 0
        now_ts = observed_at or utcnow()
        watermark_ts = read_through_at or now_ts
        requested = read_sequences if isinstance(read_sequences, Mapping) else {}
        positions = {
            peer: seq for peer in peers
            if (seq := self._positive_sequence_int(requested.get(peer)))
        }

        def locked_rows(targets: list[str]) -> list[Conversation]:
            # Serialize parallel tabs and the asynchronous copy of a receipt
            # in the same order as history ingestion. Never replace a newer
            # confirmed position with an older one.
            return list(self.db.scalars(
                select(Conversation).where(
                    Conversation.owner_user_id == owner_user_id,
                    Conversation.kind == "direct",
                    Conversation.peer_upstream_uid.in_(targets),
                ).order_by(Conversation.upstream_conversation_id, Conversation.id)
                .with_for_update().execution_options(populate_existing=True)
            ))

        rows = locked_rows(peers)
        missing = sorted(set(peers) - {row.peer_upstream_uid for row in rows})
        if missing:
            # Archive ingestion can win the insert race. Do not overwrite the
            # content or watermark of a row created by that transaction.
            self.db.execute(
                insert(Conversation).values([
                    {
                        "owner_user_id": owner_user_id, "provider": "tim",
                        "upstream_conversation_id": f"C2C{peer}",
                        "peer_upstream_uid": peer, "kind": "direct",
                    }
                    for peer in missing
                ]).on_conflict_do_nothing(constraint="uq_conversations_owner_source")
            )
            rows.extend(locked_rows(missing))

        for row in rows:
            peer = str(row.peer_upstream_uid or "").strip()
            meta = dict(row.extra_data or {})
            previous = self._positive_sequence_int(meta.get("read_through_sequence"))
            seen = positions.get(peer, 0)
            if seen and seen < previous:
                continue
            preview = self._positive_sequence_int(meta.get("preview_sequence"))
            newer = (
                preview > seen if preview and seen
                else row.last_message_at is not None and row.last_message_at > watermark_ts
            )
            if not newer and (row.unread_observed_at is None or row.unread_observed_at <= now_ts):
                row.unread_count = 0
                row.unread_observed_at = now_ts
            prior_time = self._parse_dismissal_datetime(meta.get("read_through_at"))
            if prior_time is None or (watermark_ts > prior_time and (not seen or seen > previous)):
                meta["read_through_at"] = watermark_ts.isoformat()
            if seen > previous:
                meta["read_through_sequence"] = str(seen)
            row.extra_data = meta

        covered = Message.occurred_at <= watermark_ts
        if positions:
            # Timestamps may be skewed. Prefer a peer-specific numeric
            # boundary when present; tolerate legacy rows with no sequence.
            raw = Message.extra_data["message_sequence"].astext
            seq = case(
                (raw.op("~")("^[0-9]{1,20}$"), raw.cast(Numeric(20, 0))),
                else_=0,
            )
            seen_seq = case(
                {peer: str(value) for peer, value in positions.items()},
                value=Message.sender_upstream_uid, else_="0",
            ).cast(Numeric(20, 0))
            covered = case(
                (and_(seen_seq > 0, seq > 0), seq <= seen_seq),
                else_=covered,
            )
        self.db.execute(
            update(Message)
            .where(
                Message.owner_user_id == owner_user_id,
                Message.direction == "incoming",
                Message.sender_upstream_uid.in_(peers),
                Message.status.in_(("sent", "received")),
                covered,
            )
            .values(status="read", updated_at=func.now())
            .execution_options(synchronize_session=False)
        )
        return len(rows)

    def read_watermarks_for_peers(
        self,
        owner_user_id: uuid.UUID,
        peer_upstream_uids: list[str],
    ) -> dict[str, str]:
        peers = list(dict.fromkeys(str(peer or "").strip() for peer in peer_upstream_uids if str(peer or "").strip()))
        if not peers:
            return {}
        rows = self.db.scalars(
            select(Conversation).where(
                Conversation.owner_user_id == owner_user_id,
                Conversation.kind == "direct",
                Conversation.peer_upstream_uid.in_(peers[:500]),
            )
        )
        watermarks: dict[str, tuple[float, str]] = {}
        for row in rows:
            peer = str(row.peer_upstream_uid or "").strip()
            if not peer:
                continue
            metadata = row.extra_data if isinstance(row.extra_data, dict) else {}
            raw = str(metadata.get("read_through_at") or "").strip()
            if not raw:
                continue
            try:
                parsed_ts = datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
            except Exception:
                continue
            prev = watermarks.get(peer)
            if prev is None or parsed_ts >= prev[0]:
                watermarks[peer] = (parsed_ts, raw)
        return {peer: value for peer, (_, value) in watermarks.items()}

    def read_sequence_watermarks_for_peers(
        self,
        owner_user_id: uuid.UUID,
        peer_upstream_uids: list[str],
    ) -> dict[str, int]:
        peers = list(dict.fromkeys(str(peer or "").strip() for peer in peer_upstream_uids if str(peer or "").strip()))
        if not peers:
            return {}
        rows = self.db.scalars(
            select(Conversation).where(
                Conversation.owner_user_id == owner_user_id,
                Conversation.kind == "direct",
                Conversation.peer_upstream_uid.in_(peers[:500]),
            )
        )
        seq_watermarks: dict[str, int] = {}
        for row in rows:
            peer = str(row.peer_upstream_uid or "").strip()
            if not peer:
                continue
            metadata = row.extra_data if isinstance(row.extra_data, dict) else {}
            seq_val = self._positive_sequence_int(metadata.get("read_through_sequence"))
            if seq_val > 0:
                seq_watermarks[peer] = max(seq_watermarks.get(peer, 0), seq_val)
        return seq_watermarks

    @staticmethod
    def _parse_dismissal_datetime(
        value: Any,
        fallback: datetime | None = None,
    ) -> datetime | None:
        if isinstance(value, datetime):
            return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
        raw = str(value or "").strip()
        if not raw:
            return fallback
        try:
            numeric = float(raw)
        except (TypeError, ValueError, OverflowError):
            try:
                parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
            except (TypeError, ValueError, OverflowError):
                return fallback
        if numeric <= 0:
            return fallback
        if abs(numeric) >= 10**15:
            numeric /= 1_000_000
        elif abs(numeric) >= 10**12:
            numeric /= 1_000
        try:
            return datetime.fromtimestamp(numeric, tz=UTC)
        except (OSError, OverflowError, ValueError):
            return fallback

    def mark_peers_dismissed(
        self,
        owner_user_id: uuid.UUID,
        dismissals: Mapping[str, Mapping[str, Any]],
        *,
        observed_at: datetime | None = None,
    ) -> dict[str, dict[str, Any]]:
        if not isinstance(dismissals, Mapping) or not dismissals:
            return {}
        normalized_inputs: dict[str, Mapping[str, Any]] = {}
        for raw_peer, raw_info in dismissals.items():
            peer = str(raw_peer or "").strip()[:128]
            if not peer or any(ord(ch) < 33 for ch in peer):
                continue
            normalized_inputs[peer] = raw_info if isinstance(raw_info, Mapping) else {}
            if len(normalized_inputs) >= 100:
                break
        if not normalized_inputs:
            return {}
        bounded_peers = list(normalized_inputs.keys())
        now_ts = observed_at or utcnow()
        if now_ts.tzinfo is None:
            now_ts = now_ts.replace(tzinfo=UTC)

        existing_by_peer: dict[str, list[Conversation]] = {}
        if hasattr(self.db, "scalars"):
            try:
                existing_rows = list(
                    self.db.scalars(
                        select(Conversation).where(
                            Conversation.owner_user_id == owner_user_id,
                            Conversation.kind == "direct",
                            Conversation.peer_upstream_uid.in_(bounded_peers),
                        )
                    )
                )
                for row in existing_rows:
                    peer_val = str(row.peer_upstream_uid or "").strip()
                    if peer_val:
                        existing_by_peer.setdefault(peer_val, []).append(row)
            except Exception:
                existing_by_peer = {}

        resolved: dict[str, dict[str, Any]] = {}
        for peer in bounded_peers:
            info = normalized_inputs[peer]
            supplied_seq = self._positive_sequence_int(info.get("sequence"))
            supplied_mid = str(info.get("message_id") or "").strip()[:256]
            raw_ts = info.get("timestamp")
            parsed_supplied_ts = self._parse_dismissal_datetime(raw_ts, None)
            has_supplied_ts = parsed_supplied_ts is not None
            eff_ts = parsed_supplied_ts or now_ts
            eff_seq = supplied_seq
            eff_mid = supplied_mid

            for row in existing_by_peer.get(peer, ()):
                meta = row.extra_data if isinstance(row.extra_data, dict) else {}
                prev_dismiss_seq = self._positive_sequence_int(
                    meta.get("dismissed_through_sequence")
                )
                prev_dismiss_ts = self._parse_dismissal_datetime(
                    meta.get("dismissed_through_at"), None
                )
                row_preview_seq = self._positive_sequence_int(meta.get("preview_sequence"))
                row_last_at = row.last_message_at
                if row_last_at is not None and row_last_at.tzinfo is None:
                    row_last_at = row_last_at.replace(tzinfo=UTC)

                if prev_dismiss_seq > eff_seq:
                    eff_seq = prev_dismiss_seq
                    if not eff_mid:
                        eff_mid = str(meta.get("dismissed_message_id") or "").strip()[:256]
                if (
                    supplied_seq == 0
                    and row_preview_seq > 0
                    and (
                        not has_supplied_ts
                        or row_last_at is None
                        or row_last_at <= eff_ts + timedelta(seconds=1)
                    )
                ):
                    eff_seq = max(eff_seq, row_preview_seq)
                if prev_dismiss_ts is not None and prev_dismiss_ts > eff_ts:
                    eff_ts = prev_dismiss_ts
                if not has_supplied_ts and row_last_at is not None and row_last_at > eff_ts:
                    eff_ts = row_last_at
                elif (
                    has_supplied_ts
                    and supplied_seq > 0
                    and row_preview_seq == supplied_seq
                    and row_last_at is not None
                    and row_last_at > eff_ts
                ):
                    eff_ts = row_last_at

            resolved[peer] = {
                "timestamp": eff_ts.isoformat(),
                "sequence": eff_seq,
                "message_id": eff_mid,
            }

        for peer, wm in resolved.items():
            patch_obj = func.jsonb_build_object(
                "dismissed_through_at",
                wm["timestamp"],
                "dismissed_through_sequence",
                str(wm["sequence"]) if wm["sequence"] > 0 else "",
                "dismissed_message_id",
                wm["message_id"],
            )
            self.db.execute(
                update(Conversation)
                .where(
                    Conversation.owner_user_id == owner_user_id,
                    Conversation.kind == "direct",
                    Conversation.peer_upstream_uid == peer,
                )
                .values(
                    unread_count=0,
                    unread_observed_at=now_ts,
                    extra_data=Conversation.extra_data.op("||")(patch_obj),
                    updated_at=func.now(),
                )
            )

        missing_peers = [peer for peer in bounded_peers if peer not in existing_by_peer]
        if missing_peers and hasattr(self.db, "scalars"):
            try:
                self.upsert_many(
                    [
                        {
                            "owner_user_id": owner_user_id,
                            "provider": "tim",
                            "upstream_conversation_id": f"C2C{peer}",
                            "peer_upstream_uid": peer,
                            "kind": "direct",
                            "title": None,
                            "unread_count": 0,
                            "unread_observed_at": now_ts,
                            "last_message_at": None,
                            "extra_data": {
                                "dismissed_through_at": resolved[peer]["timestamp"],
                                "dismissed_through_sequence": (
                                    str(resolved[peer]["sequence"])
                                    if resolved[peer]["sequence"] > 0
                                    else ""
                                ),
                                "dismissed_message_id": resolved[peer]["message_id"],
                            },
                        }
                        for peer in missing_peers
                    ]
                )
            except Exception:
                pass
        return resolved

    def clear_peers_dismissed(
        self,
        owner_user_id: uuid.UUID,
        peer_upstream_uids: list[str],
    ) -> int:
        peers = list(
            dict.fromkeys(
                str(peer or "").strip()[:128]
                for peer in peer_upstream_uids
                if str(peer or "").strip()
            )
        )[:100]
        if not peers:
            return 0
        result = self.db.execute(
            update(Conversation)
            .where(
                Conversation.owner_user_id == owner_user_id,
                Conversation.kind == "direct",
                Conversation.peer_upstream_uid.in_(peers),
            )
            .values(
                extra_data=Conversation.extra_data.op("||")(
                    func.jsonb_build_object(
                        "dismissed_through_at",
                        "",
                        "dismissed_through_sequence",
                        "",
                        "dismissed_message_id",
                        "",
                    )
                ),
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def dismissed_watermarks_for_peers(
        self,
        owner_user_id: uuid.UUID,
        peer_upstream_uids: list[str],
    ) -> dict[str, dict[str, Any]]:
        peers = list(
            dict.fromkeys(
                str(peer or "").strip()[:128]
                for peer in peer_upstream_uids
                if str(peer or "").strip()
            )
        )[:500]
        if not peers:
            return {}
        rows = self.db.scalars(
            select(Conversation).where(
                Conversation.owner_user_id == owner_user_id,
                Conversation.kind == "direct",
                Conversation.peer_upstream_uid.in_(peers),
            )
        )
        watermarks: dict[str, dict[str, Any]] = {}
        best_epochs: dict[str, float] = {}
        for row in rows:
            peer = str(row.peer_upstream_uid or "").strip()
            if not peer:
                continue
            metadata = row.extra_data if isinstance(row.extra_data, dict) else {}
            raw_ts = str(metadata.get("dismissed_through_at") or "").strip()
            parsed_dt = self._parse_dismissal_datetime(raw_ts, None)
            seq_val = self._positive_sequence_int(metadata.get("dismissed_through_sequence"))
            msg_id = str(metadata.get("dismissed_message_id") or "").strip()[:256]
            if parsed_dt is None and seq_val <= 0 and not msg_id:
                continue
            current = watermarks.get(peer)
            if current is None:
                watermarks[peer] = {
                    "timestamp": parsed_dt.isoformat() if parsed_dt is not None else "",
                    "sequence": seq_val,
                    "message_id": msg_id,
                }
                best_epochs[peer] = parsed_dt.timestamp() if parsed_dt is not None else 0.0
                continue
            if seq_val >= int(current.get("sequence") or 0):
                if msg_id:
                    current["message_id"] = msg_id
                current["sequence"] = max(int(current.get("sequence") or 0), seq_val)
            if parsed_dt is not None and parsed_dt.timestamp() >= best_epochs.get(peer, 0.0):
                best_epochs[peer] = parsed_dt.timestamp()
                current["timestamp"] = parsed_dt.isoformat()
        return watermarks


def archive_channel(metadata: Any) -> str:
    """Match the database channel rule also used by pre-cutover writers."""
    data = metadata or {}
    provider = str(data.get("message_provider") or "").lower()
    legacy_jd = data.get("source") == "rest" and str(data.get("idempotency_key") or "").startswith("jd-send:")
    return "jd-chat" if legacy_jd or provider in {"jd_chat", "jd-chat"} else "tim"


class MessageRepository(Repository[Message]):
    model = Message

    def get(self, owner_user_id: uuid.UUID, message_id: uuid.UUID) -> Message | None:
        return self.db.scalar(
            select(Message).where(Message.id == message_id, Message.owner_user_id == owner_user_id)
        )

    def get_by_upstream(
        self, owner_user_id: uuid.UUID, provider: str, upstream_message_id: str, *,
        conversation_id: uuid.UUID, direction: str, archive_channel: str,
    ) -> Message | None:
        return self.db.scalar(
            select(Message).where(
                Message.owner_user_id == owner_user_id,
                Message.conversation_id == conversation_id,
                Message.direction == direction,
                Message.provider == provider,
                Message.archive_channel == archive_channel,
                Message.upstream_message_id == upstream_message_id,
            ).with_for_update()
        )

    def insert_idempotent(self, **values: Any) -> tuple[Message, bool]:
        stmt = (
            insert(Message)
            .values(**values)
            .on_conflict_do_nothing(constraint="uq_messages_owner_source")
            .returning(Message)
        )
        created = self.db.scalars(stmt).first()
        if created is not None:
            return created, True
        existing = self.get_by_upstream(
            values["owner_user_id"], values.get("provider", "tim"), values["upstream_message_id"],
            conversation_id=values["conversation_id"], direction=values["direction"],
            archive_channel=archive_channel(values.get("extra_data")),
        )
        if existing is None:
            raise RuntimeError("message conflict occurred but existing row was not found")
        return existing, False

    def list_for_conversation(
        self,
        owner_user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        *,
        before: datetime | None = None,
        limit: int = 100,
    ) -> list[Message]:
        stmt = select(Message).where(
            Message.owner_user_id == owner_user_id, Message.conversation_id == conversation_id,
            Message.retention_expires_at > utcnow(),
        )
        if before:
            stmt = stmt.where(Message.occurred_at < before)
        stmt = stmt.order_by(Message.occurred_at.desc()).limit(min(limit, 500))
        return list(self.db.scalars(stmt))

    def list_around_conversation(
        self,
        owner_user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        *,
        around: datetime,
        limit: int = 60,
    ) -> list[Message]:
        bounded_limit = min(max(1, int(limit)), 200)
        before_limit = bounded_limit // 2 + bounded_limit % 2
        after_limit = bounded_limit // 2
        base_conditions = (
            Message.owner_user_id == owner_user_id,
            Message.conversation_id == conversation_id,
            Message.retention_expires_at > utcnow(),
        )
        before = list(
            self.db.scalars(
                select(Message)
                .where(*base_conditions, Message.occurred_at <= around)
                .order_by(Message.occurred_at.desc(), Message.created_at.desc())
                .limit(before_limit)
            )
        )
        after = (
            list(
                self.db.scalars(
                    select(Message)
                    .where(*base_conditions, Message.occurred_at > around)
                    .order_by(Message.occurred_at.asc(), Message.created_at.asc())
                    .limit(after_limit)
                )
            )
            if after_limit
            else []
        )
        return sorted(
            [*before, *after],
            key=lambda message: (message.occurred_at, message.created_at),
        )

    def search_for_owner(
        self,
        owner_user_id: uuid.UUID,
        *,
        conversation_id: uuid.UUID | None = None,
        conversation_ids: list[uuid.UUID] | tuple[uuid.UUID, ...] | None = None,
        query: str = "",
        kind: str = "all",
        occurred_from: datetime | None = None,
        occurred_to: datetime | None = None,
        limit: int = 200,
    ) -> tuple[list[Message], dict[uuid.UUID, int], bool]:
        conditions: list[Any] = [
            Message.owner_user_id == owner_user_id,
            Message.retention_expires_at > utcnow(),
            Message.status != "revoked",
            func.coalesce(Message.extra_data["revoked"].astext, "false").notin_(
                ("true", "1")
            ),
        ]
        if conversation_id is not None and conversation_ids is not None:
            raise ValueError("conversation_id and conversation_ids are mutually exclusive")
        if conversation_id is not None:
            conditions.append(Message.conversation_id == conversation_id)
        elif conversation_ids is not None:
            selected_conversation_ids = list(dict.fromkeys(conversation_ids))
            if not selected_conversation_ids:
                return [], {}, False
            conditions.append(Message.conversation_id.in_(selected_conversation_ids))

        normalized_query = str(query or "").strip()
        if normalized_query:
            pattern = _message_search_index_pattern(normalized_query)
            conditions.append(
                or_(
                    func.message_search_index_text(Message.body).like(pattern),
                    func.message_search_media_name(Message.extra_data).like(pattern),
                    func.message_search_quote_text(Message.extra_data).like(pattern),
                )
            )

        if kind == "media":
            conditions.append(Message.message_type.in_(("image", "video", "flash")))
        elif kind == "file":
            conditions.append(Message.message_type == "file")
        elif kind == "link":
            conditions.append(
                or_(
                    func.message_search_index_text(Message.body).like(
                        _message_search_index_pattern("https://")
                    ),
                    func.message_search_index_text(Message.body).like(
                        _message_search_index_pattern("http://")
                    ),
                )
            )

        if occurred_from is not None:
            conditions.append(Message.occurred_at >= occurred_from)
        if occurred_to is not None:
            conditions.append(Message.occurred_at < occurred_to)

        bounded_limit = min(max(1, int(limit)), 200)
        matched_rows = list(
            self.db.scalars(
                select(Message)
                .where(*conditions)
                .order_by(Message.occurred_at.desc(), Message.created_at.desc())
                .limit(bounded_limit + 1)
            )
        )
        has_more = len(matched_rows) > bounded_limit
        rows = matched_rows[:bounded_limit]
        group_counts: dict[uuid.UUID, int] = {}
        for message in rows:
            group_counts[message.conversation_id] = (
                group_counts.get(message.conversation_id, 0) + 1
            )
        return rows, group_counts, has_more

    def latest_for_conversations(
        self,
        owner_user_id: uuid.UUID,
        conversation_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, Message]:
        ids = list(dict.fromkeys(conversation_ids))
        if not ids:
            return {}
        stmt = (
            select(Message)
            .where(
                Message.owner_user_id == owner_user_id,
                Message.conversation_id.in_(ids),
                Message.retention_expires_at > utcnow(),
            )
            .distinct(Message.conversation_id)
            .order_by(Message.conversation_id, Message.occurred_at.desc(), Message.created_at.desc())
        )
        return {message.conversation_id: message for message in self.db.scalars(stmt)}


class MediaObjectRepository(Repository[MediaObject]):
    model = MediaObject

    def get(self, owner_user_id: uuid.UUID, media_id: uuid.UUID) -> MediaObject | None:
        return self.db.scalar(
            select(MediaObject).where(
                MediaObject.id == media_id, MediaObject.owner_user_id == owner_user_id
            )
        )

    def active_usage_for_user(self, owner_user_id: uuid.UUID) -> int:
        value = self.db.scalar(
            select(func.coalesce(func.sum(MediaObject.size_bytes), 0)).where(
                MediaObject.owner_user_id == owner_user_id,
                MediaObject.counts_toward_quota.is_(True),
                MediaObject.deleted_at.is_(None),
            )
        )
        return int(value or 0)

    def expired_batch(
        self, *, at: datetime | None = None, limit: int = 100, active_bucket: str = "",
    ) -> list[MediaObject]:
        now = at or utcnow()
        due = or_(MediaObject.delete_after.is_(None), MediaObject.delete_after <= now)
        if active_bucket:
            # A repaired bucket can be drained immediately, not after a full
            # quarantine interval. Do not bypass any in-flight deletion lease.
            due = or_(due, and_(
                MediaObject.status == "delete_blocked", MediaObject.r2_bucket == active_bucket,
                MediaObject.delete_lease_id.is_(None),
            ))
        stmt = (
            select(MediaObject)
            .where(
                MediaObject.deleted_at.is_(None), due,
                or_(
                    MediaObject.retention_expires_at <= now,
                    # Only archive reservations carrying an explicit upload
                    # deadline may be reclaimed after a crashed worker.
                    and_(MediaObject.status == "uploading", MediaObject.delete_after <= now),
                ),
            )
            .order_by(func.coalesce(MediaObject.delete_after, MediaObject.retention_expires_at), MediaObject.id)
            .with_for_update(skip_locked=True)
            .limit(max(1, min(limit, 500)))
            .execution_options(populate_existing=True)
        )
        return list(self.db.scalars(stmt))

    def get_system_quota_for_update(self) -> SystemStorageQuota:
        quota = self.db.scalar(
            select(SystemStorageQuota).where(SystemStorageQuota.id == 1).with_for_update()
        )
        if quota is None:
            quota = SystemStorageQuota(id=1)
            self.db.add(quota)
            self.db.flush()
        return quota


class RelationshipRepository(Repository[Relationship]):
    model = Relationship

    def upsert(self, **values: Any) -> Relationship:
        stmt = insert(Relationship).values(**values)
        excluded = stmt.excluded
        stmt = stmt.on_conflict_do_update(
            constraint="uq_relationships_owner_subject",
            set_={
                "status": excluded.status,
                "started_at": excluded.started_at,
                "ended_at": excluded.ended_at,
                "metadata": excluded.metadata,
                "updated_at": func.now(),
            },
        ).returning(Relationship)
        return self.db.scalars(stmt).one()

    def upsert_many(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        stmt = insert(Relationship).values(rows)
        excluded = stmt.excluded
        stmt = stmt.on_conflict_do_update(
            constraint="uq_relationships_owner_subject",
            set_={
                "status": excluded.status,
                "started_at": excluded.started_at,
                "ended_at": excluded.ended_at,
                "metadata": excluded.metadata,
                "updated_at": func.now(),
            },
        )
        self.db.execute(stmt)


class ActivityEventRepository(Repository[ActivityEvent]):
    model = ActivityEvent

    def insert_idempotent(self, **values: Any) -> ActivityEvent:
        if values.get("upstream_event_id") is None:
            return self.add(ActivityEvent(**values))
        stmt = (
            insert(ActivityEvent)
            .values(**values)
            .on_conflict_do_nothing(constraint="uq_activity_events_owner_source")
            .returning(ActivityEvent)
        )
        created = self.db.scalars(stmt).first()
        if created:
            return created
        existing = self.db.scalar(
            select(ActivityEvent).where(
                ActivityEvent.owner_user_id == values["owner_user_id"],
                ActivityEvent.provider == values.get("provider", "beibeiwu"),
                ActivityEvent.upstream_event_id == values["upstream_event_id"],
            )
        )
        if existing is None:
            raise RuntimeError("activity event conflict occurred but row was not found")
        return existing


class RawUpstreamResponseRepository(Repository[RawUpstreamResponse]):
    model = RawUpstreamResponse

    def purge_expired(self, *, at: datetime | None = None) -> int:
        result = self.db.execute(
            delete(RawUpstreamResponse).where(RawUpstreamResponse.expires_at <= (at or utcnow()))
        )
        return int(result.rowcount or 0)


class SyncCursorRepository(Repository[SyncCursor]):
    model = SyncCursor

    def get(
        self, owner_user_id: uuid.UUID, source: str, stream: str, *, for_update: bool = False
    ) -> SyncCursor | None:
        stmt = select(SyncCursor).where(
            SyncCursor.owner_user_id == owner_user_id,
            SyncCursor.source == source,
            SyncCursor.stream == stream,
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def upsert(self, **values: Any) -> SyncCursor:
        stmt = insert(SyncCursor).values(**values)
        excluded = stmt.excluded
        stmt = stmt.on_conflict_do_update(
            constraint="uq_sync_cursors_owner_stream",
            set_={
                "cursor": excluded.cursor,
                "watermark_at": excluded.watermark_at,
                "next_sync_at": excluded.next_sync_at,
                "last_attempted_at": excluded.last_attempted_at,
                "last_succeeded_at": excluded.last_succeeded_at,
                "last_error": excluded.last_error,
                "version": SyncCursor.version + 1,
                "updated_at": func.now(),
            },
        ).returning(SyncCursor)
        return self.db.scalars(stmt).one()


class OperationOutboxRepository(Repository[OperationOutbox]):
    model = OperationOutbox

    def enqueue(self, **values: Any) -> tuple[OperationOutbox, bool]:
        operation_type = str(values.get("operation_type") or "")
        if str(values.get("status") or "pending") == "pending" and (
            new_compatibility_outbox_status(operation_type) == "cancelled"
        ):
            # Keep a durable audit/idempotency record after permanent legacy
            # retirement without creating work that can never be dispatched.
            values = {
                **values,
                "status": "cancelled",
                "completed_at": values.get("completed_at") or utcnow(),
                "last_error": COMPATIBILITY_CANCELLED_REASON,
                "locked_by": None,
                "locked_until": None,
            }
        stmt = (
            insert(OperationOutbox)
            .values(**values)
            .on_conflict_do_nothing(constraint="uq_outbox_idempotency")
            .returning(OperationOutbox)
        )
        created = self.db.scalars(stmt).first()
        if created:
            return created, True
        existing = self.db.scalar(
            select(OperationOutbox).where(
                OperationOutbox.owner_user_id == values["owner_user_id"],
                OperationOutbox.operation_type == values["operation_type"],
                OperationOutbox.idempotency_key == values["idempotency_key"],
            )
        )
        if existing is None:
            raise RuntimeError("outbox conflict occurred but row was not found")
        return existing, False

    def claim(self, *, worker_id: str, limit: int = 20, lock_until: datetime) -> list[OperationOutbox]:
        now = utcnow()
        stmt = (
            select(OperationOutbox)
            .where(
                OperationOutbox.status.in_(("pending", "retry")),
                OperationOutbox.available_at <= now,
                or_(OperationOutbox.locked_until.is_(None), OperationOutbox.locked_until <= now),
                OperationOutbox.attempt_count < OperationOutbox.max_attempts,
            )
            .order_by(OperationOutbox.available_at, OperationOutbox.created_at)
            .with_for_update(skip_locked=True)
            .limit(min(limit, 100))
        )
        rows = list(self.db.scalars(stmt))
        for row in rows:
            row.status = "processing"
            row.locked_by = worker_id
            row.locked_until = lock_until
            row.attempt_count += 1
        self.db.flush()
        return rows
