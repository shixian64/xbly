"""Bounded, read-only JD fallback for server-owned conversation reconciliation."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Mapping

from bbw_prod import db as database
from bbw_prod.chat_session import restore_chat_session
from bbw_prod.config import Settings
from bbw_prod.crypto import CredentialCipher
from bbw_prod.repositories import ExternalAccountRepository
from bbw_web import jd_messages
from bbw_web.conversation_state import SYSTEM_CUSTOMER_SERVICE_UID, epoch_seconds
from bbw_web.persistence import RuntimePersistence, UserIdentity
from bbw_web.providers import ProviderSessionState
from bbw_web.store import close_web_runtime


_EARLIEST_MESSAGE = datetime(2000, 1, 1, tzinfo=UTC).timestamp()


class HistoryUnavailable(RuntimeError):
    """Only fixed, content-free reasons from this module may enter job diagnostics."""

    def __init__(
        self, reason: str, *, validation: str = "", participant_classes: tuple[str, ...] = (),
    ):
        super().__init__(reason)
        self.validation = validation
        self.participant_classes = participant_classes


def _unrelated_history_page(payload: Any, account: str, peer: str) -> bool:
    """Classify rejected pages only. Never use these fields to authorize a row."""
    rows = jd_messages.collection_rows(payload)
    for raw in rows:
        sender, receiver = jd_messages.participants(raw)
        if not all(
            uid.isascii() and uid.isdecimal() and not uid.startswith("0")
            for uid in (sender, receiver)
        ):
            return False
        if {sender, receiver} == {account, peer}:
            return False
    return bool(rows)


def _notice_page_kind(payload: Any, account: str, now: datetime, *, peer: str = "") -> str:
    """Recognize the entire original notice page, never a filtered projection.

    A strictly mixed page is still rejected, never credited as private history
    or as a pure system page. The distinction only scopes its retry hold.
    """
    if not isinstance(payload, list) or not payload:
        return ""
    native = other = False
    ids = set()
    for row in payload:
        if not isinstance(row, Mapping) or row.get("type") not in ("SYSTEM", "OFFENSE_REVIEW"):
            return ""
        if row.keys() & {
            "senderId", "sender_id", "from_user_id", "from", "receiverId", "receiver_id",
            "to_user_id", "to", "partnerId", "partner_id", "peerId", "peer_id",
        }:
            return ""
        if str(row.get("toUserId")) != account:
            return ""
        sender = str(row.get("fromUserId"))
        if re.fullmatch(r"0|-[1-9][0-9]{0,18}", sender):
            native = True
        elif (peer and sender not in {account, peer, SYSTEM_CUSTOMER_SERVICE_UID}
              and re.fullmatch(r"[1-9][0-9]{0,18}", sender)):
            other = True
        else:
            return ""
        if not isinstance(row.get("messageId"), str) or not row["messageId"].strip():
            return ""
        ids.add(row["messageId"].strip())
        if not _EARLIEST_MESSAGE <= epoch_seconds(row.get("timestamp")) <= now.timestamp() + 60:
            return ""
    if not native:
        return ""
    if other:
        return "mixed" if len(ids) == len(payload) else ""
    return "native"


def _participant_issue(sender: str, receiver: str, account: str) -> str:
    if sender == receiver == "0":
        return "zero_pair"
    if sender == "0":
        return "zero_sender_to_owner" if receiver == account else "zero_sender"
    if receiver == "0":
        return "zero_receiver_from_owner" if sender == account else "zero_receiver"
    for role, value in (("sender", sender), ("receiver", receiver)):
        if value.startswith("-") and value[1:].isascii() and value[1:].isdecimal():
            return "negative_" + role
        if not value.isascii() or not value.isdecimal():
            return "non_numeric_" + role
        if value.startswith("0"):
            return "padded_" + role
    return ""


def _participant_classes(payload: Any, account: str, now: datetime) -> tuple[str, ...]:
    """Fixed labels for a wholly rejected mixed page, never used for admission."""
    groups = set()
    for row in jd_messages.collection_rows(payload):
        if _notice_page_kind([row], account, now) == "native":
            groups.add("native_notice")
            continue
        sender, receiver = jd_messages.participants(row)
        issue = _participant_issue(sender, receiver, account)
        if issue:
            groups.add(issue)
        elif account not in (sender, receiver):
            groups.add("foreign_pair")
        elif sender == receiver:
            groups.add("self_pair")
        elif receiver == account and sender == SYSTEM_CUSTOMER_SERVICE_UID:
            groups.add("service_sender")
        elif receiver == account and row.get("type") in ("SYSTEM", "OFFENSE_REVIEW"):
            groups.add("positive_sender_notice")
        else:
            groups.add("different_peer")
    return tuple(sorted(groups))


def _rejected_shape(payload: Any, account: str) -> str:
    """Classify in memory. Never interpolate arbitrary fields, response text or IDs."""
    if isinstance(payload, Mapping):
        if "raw" in payload:
            return "non_json" if str(payload["raw"] or "").strip() else "empty_body"
        if sum(key in payload for key in jd_messages.COLLECTION_KEYS) > 1:
            return "ambiguous_collections"
        if "timestamp" in payload and not jd_messages.timestamped_page(payload) and any(
            key != "content" and key in payload for key in jd_messages.COLLECTION_KEYS
        ):
            return "ambiguous_timestamp_envelope"
    rows = jd_messages.collection_rows(payload)
    if not rows:
        if payload is None:
            return "empty_envelope"
        if isinstance(payload, (list, tuple)):
            return "unrecognized_rows"
        if isinstance(payload, str):
            return "string_envelope"
        return "unrecognized_collection"
    issues = set()
    for row in rows:
        sender, receiver = jd_messages.participants(row)
        if not sender or not receiver:
            return "missing_participants"
        if not jd_messages.message_id(row):
            return "missing_message_id"
        issues.add(_participant_issue(sender, receiver, account))
    if len(issues) == 1:
        return issues.pop() or "invalid_participants"
    return "mixed_participants"


class JdHistoryReader:
    """One short-lived runtime per job. Never sign in, send or acknowledge messages."""

    def __init__(
        self, identity: UserIdentity, settings: Settings, *, now: datetime,
        retention_floor: int, max_messages: int,
    ) -> None:
        self.identity = identity
        self.settings = settings
        self.now = now
        self.retention_floor = retention_floor
        self.limit = min(100, max(1, max_messages))
        self.requests = 0
        self.system_pages = 0
        self._runtime = None
        self._blocked: set[str] = set()

    def __enter__(self) -> JdHistoryReader:
        try:
            snapshot = RuntimePersistence.trusted_message_block_snapshot(self.identity)
        except Exception:
            raise HistoryUnavailable("jd_policy_unavailable") from None
        if snapshot is None:
            raise HistoryUnavailable("jd_policy_not_ready")
        self._blocked = set(snapshot["blacklist"]) | set(snapshot["blacklisted_by"])
        return self

    def __exit__(self, *_exc: Any) -> None:
        if self._runtime is not None:
            close_web_runtime(self._runtime.app, self._runtime.native)
            self._runtime = None

    def _restore(self) -> Any:
        from bbw_web.providers import LegacyBanghuaProvider

        # Check the live account again after TIM and policy work. Only unseal
        # its own provider credentials; profiles are never an authentication source.
        identity = self.identity
        provider = LegacyBanghuaProvider()
        with database.session_scope() as db:
            binding = ExternalAccountRepository(db).get_user_binding(
                identity.user_id, external_account_id=identity.external_account_id,
                provider=provider.provider_id,
            )
            if binding is None:
                raise HistoryUnavailable("jd_binding_unavailable")
            user, account = binding
            if (
                user.status != "active" or user.disabled_at is not None
                or user.id != identity.user_id or account.user_id != identity.user_id
                or not account.sync_enabled or account.id != identity.external_account_id
                or str(account.upstream_uid or "").strip() != identity.upstream_uid
            ):
                raise HistoryUnavailable("jd_binding_unavailable")
            expiry = account.token_expires_at
            if expiry is not None and expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=UTC)
            if expiry is not None and expiry <= self.now:
                raise HistoryUnavailable("jd_session_expired")
            if not isinstance(account.token_encrypted, Mapping) or not account.token_encrypted:
                raise HistoryUnavailable("jd_session_missing")
            encrypted = dict(account.token_encrypted)
            chat_envelope = getattr(account, "jd_chat_token_encrypted", None)
        try:
            cipher = CredentialCipher.from_settings(self.settings)
            token = cipher.decrypt_text(
                encrypted, purpose="external-account.token",
                context=f"external-account:{identity.external_account_id}:token",
            )
            chat_token = restore_chat_session(
                cipher, identity.external_account_id, identity.upstream_uid, chat_envelope,
            )
        except Exception:
            raise HistoryUnavailable("jd_credential_unavailable") from None
        if not token or token.strip() in {"", "0"}:
            raise HistoryUnavailable("jd_session_missing")
        return provider.create_runtime_from_state(
            ProviderSessionState(
                uid=identity.upstream_uid, token=token.strip(), jd_chat_token=chat_token,
            )
        )

    def _allowed(self, peer: str) -> bool:
        try:
            return RuntimePersistence.can_message_peer(self.identity, peer)
        except Exception:
            raise HistoryUnavailable("jd_policy_unavailable") from None

    def read(self, peer: str) -> list[dict[str, Any]] | None:
        """None: no admissible private page; []: verified page without retained messages."""
        account = self.identity.upstream_uid
        if not account.isascii() or not account.isdecimal() or account.startswith("0"):
            raise HistoryUnavailable("jd_binding_unavailable")
        if (
            not peer.isascii() or not peer.isdecimal() or peer.startswith("0")
            or peer in {account, SYSTEM_CUSTOMER_SERVICE_UID} or peer in self._blocked
        ):
            return None
        if not self._allowed(peer):
            return None
        if self._runtime is None:
            try:
                self._runtime = self._restore()
            except HistoryUnavailable:
                raise
            except Exception:
                raise HistoryUnavailable("jd_restore_failed") from None
        client = getattr(self._runtime.native, "jd_chat", None)
        if (
            not callable(getattr(client, "history", None))
            or str(self._runtime.app.session.uid) != account
        ):
            raise HistoryUnavailable("jd_runtime_unavailable")

        self.requests += 1
        try:
            result = client.history(peer_id=peer, limit=self.limit, timeout=12.0)
        except Exception:
            raise HistoryUnavailable("jd_request_failed") from None
        if not getattr(result, "ok", False):
            status = getattr(result, "status_code", 0)
            data = getattr(result, "data", None)
            # The adapter also rejects HTTP 200 envelopes with a business code.
            if status == 200 and isinstance(data, Mapping):
                status = data.get("code")
            try:
                status = int(status)
            except (ValueError, TypeError, OverflowError):
                status = 0
            if status in {401, 403}:
                raise HistoryUnavailable("jd_access_denied")
            if status == 429:
                raise HistoryUnavailable("jd_rate_limited")
            if status in {-1, 408, 504} or status >= 500:
                raise HistoryUnavailable("jd_unavailable")
            raise HistoryUnavailable("jd_request_failed")

        if not self._allowed(peer):
            # Policy may have changed while the upstream read was in flight.
            raise HistoryUnavailable("jd_permission_changed")
        try:
            if jd_messages.verified_empty_history_page(result.data):
                return []
            notices = _notice_page_kind(result.data, account, self.now, peer=peer)
            if notices == "native":
                self.system_pages += 1
                return None
            if notices == "mixed" and len(result.data) <= self.limit:
                raise HistoryUnavailable(
                    "jd_notice_quarantined", validation="mixed_participants",
                    participant_classes=("native_notice", "positive_sender_notice"),
                )
            items = jd_messages.message_envelope(
                result, account, peer, require_exact_pair=True,
            )["items"]
            if not items:
                if _unrelated_history_page(result.data, account, peer):
                    raise HistoryUnavailable("jd_pair_mismatch")
                validation = _rejected_shape(result.data, account)
                raise HistoryUnavailable(
                    "jd_invalid_response", validation=validation,
                    participant_classes=(
                        _participant_classes(result.data, account, self.now)
                        if validation == "mixed_participants" else ()
                    ),
                )
        except HistoryUnavailable:
            raise
        except Exception:
            raise HistoryUnavailable("jd_invalid_response", validation="projection_error") from None
        # An all-invalid page is not evidence of a completed empty read.
        rows = []
        valid = False
        rejection = "invalid_timestamp"
        for item in items:
            value = item.get("timestamp")
            stamp = epoch_seconds(value)
            if not stamp:
                # Same UTC convention as jobs._parse_time, without substituting
                # "now" for unparseable rows (which would revive old messages).
                try:
                    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                    stamp = (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).timestamp()
                except (ValueError, OverflowError, OSError):
                    if value in (0, None, "", "0"):
                        rejection = "missing_timestamp"
                    continue
            if not _EARLIEST_MESSAGE <= stamp <= self.now.timestamp() + 60:
                rejection = "future_timestamp" if stamp > self.now.timestamp() + 60 else "old_timestamp"
                continue
            valid = True
            if stamp >= self.retention_floor:
                rows.append(item)
        if not valid:
            raise HistoryUnavailable("jd_invalid_response", validation=rejection)
        return rows[-self.limit:]
