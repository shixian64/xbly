"""同步 SQLAlchemy repositories。

业务对象查询默认要求 ``owner_user_id``。只有登录预检、管理员审计等明确的
系统边界允许不带 owner 查询。
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Generic, TypeVar

from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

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
        unread_is_newer = and_(
            excluded.unread_observed_at.is_not(None),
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
        metadata_without_preview = (
            excluded.metadata.op("-")("last_message")
            .op("-")("preview_timestamp")
            .op("-")("preview_sequence")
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
                        last_message_is_newer,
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
        peers = list(dict.fromkeys(str(peer or "").strip() for peer in peer_upstream_uids if str(peer or "").strip()))
        if not peers:
            return 0
        bounded_peers = peers[:100]
        now_ts = observed_at or utcnow()
        watermark_ts = read_through_at or now_ts
        seq_by_peer: dict[str, int] = {}
        if isinstance(read_sequences, Mapping):
            for raw_peer, raw_seq in read_sequences.items():
                p_key = str(raw_peer or "").strip()
                seq_val = self._positive_sequence_int(raw_seq)
                if p_key and seq_val > 0:
                    seq_by_peer[p_key] = max(seq_by_peer.get(p_key, 0), seq_val)
        existing_peers: set[str] = set()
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
                        existing_peers.add(peer_val)
                        meta = row.extra_data if isinstance(row.extra_data, dict) else {}
                        row_seq = max(
                            self._positive_sequence_int(meta.get("read_through_sequence")),
                            self._positive_sequence_int(meta.get("preview_sequence")),
                        )
                        if row_seq > 0:
                            seq_by_peer[peer_val] = max(seq_by_peer.get(peer_val, 0), row_seq)
                    if row.last_message_at is not None and row.last_message_at > watermark_ts:
                        watermark_ts = row.last_message_at
            except Exception:
                existing_peers = set()
        watermark_iso = watermark_ts.isoformat()
        result = self.db.execute(
            update(Conversation)
            .where(
                Conversation.owner_user_id == owner_user_id,
                Conversation.kind == "direct",
                Conversation.peer_upstream_uid.in_(bounded_peers),
            )
            .values(
                unread_count=0,
                unread_observed_at=now_ts,
                extra_data=Conversation.extra_data.op("||")(
                    func.jsonb_build_object("read_through_at", watermark_iso)
                ),
                updated_at=func.now(),
            )
        )
        updated_count = int(result.rowcount or 0)
        for peer_val, seq_val in seq_by_peer.items():
            if seq_val <= 0 or peer_val not in existing_peers:
                continue
            try:
                self.db.execute(
                    update(Conversation)
                    .where(
                        Conversation.owner_user_id == owner_user_id,
                        Conversation.kind == "direct",
                        Conversation.peer_upstream_uid == peer_val,
                    )
                    .values(
                        extra_data=Conversation.extra_data.op("||")(
                            func.jsonb_build_object("read_through_sequence", str(seq_val))
                        ),
                    )
                )
            except Exception:
                pass
        missing_peers = [peer for peer in bounded_peers if peer not in existing_peers]
        if missing_peers and hasattr(self.db, "scalars"):
            try:
                upserted = self.upsert_many(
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
                            "extra_data": (
                                {
                                    "read_through_at": watermark_iso,
                                    "read_through_sequence": str(seq_by_peer[peer]),
                                }
                                if seq_by_peer.get(peer, 0) > 0
                                else {"read_through_at": watermark_iso}
                            ),
                        }
                        for peer in missing_peers
                    ]
                )
                updated_count += len(upserted)
            except Exception:
                pass
        try:
            self.db.execute(
                update(Message)
                .where(
                    Message.owner_user_id == owner_user_id,
                    Message.direction == "incoming",
                    Message.sender_upstream_uid.in_(bounded_peers),
                    Message.status.in_(("sent", "received")),
                    Message.occurred_at <= watermark_ts,
                )
                .values(
                    status="read",
                    updated_at=func.now(),
                )
            )
        except Exception:
            pass
        return updated_count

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


class MessageRepository(Repository[Message]):
    model = Message

    def get(self, owner_user_id: uuid.UUID, message_id: uuid.UUID) -> Message | None:
        return self.db.scalar(
            select(Message).where(Message.id == message_id, Message.owner_user_id == owner_user_id)
        )

    def get_by_upstream(
        self, owner_user_id: uuid.UUID, provider: str, upstream_message_id: str
    ) -> Message | None:
        return self.db.scalar(
            select(Message).where(
                Message.owner_user_id == owner_user_id,
                Message.provider == provider,
                Message.upstream_message_id == upstream_message_id,
            )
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
            values["owner_user_id"], values.get("provider", "tim"), values["upstream_message_id"]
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
            Message.owner_user_id == owner_user_id, Message.conversation_id == conversation_id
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
                MediaObject.status.in_(("pending", "uploading", "available")),
            )
        )
        return int(value or 0)

    def expired_batch(self, *, at: datetime | None = None, limit: int = 100) -> list[MediaObject]:
        stmt = (
            select(MediaObject)
            .where(MediaObject.retention_expires_at <= (at or utcnow()), MediaObject.deleted_at.is_(None))
            .order_by(MediaObject.retention_expires_at)
            .with_for_update(skip_locked=True)
            .limit(min(limit, 500))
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
