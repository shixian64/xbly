"""Bounded, read-only JD fallback for server-owned conversation reconciliation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Mapping

from bbw_prod import db as database
from bbw_prod.chat_session import restore_chat_session
from bbw_prod.config import Settings
from bbw_prod.crypto import CredentialCipher
from bbw_prod.repositories import ExternalAccountRepository
from bbw_web import bff_server as bff
from bbw_web.persistence import RuntimePersistence, UserIdentity
from bbw_web.providers import ProviderSessionState
from bbw_web.store import close_web_runtime


_EARLIEST_MESSAGE = datetime(2000, 1, 1, tzinfo=UTC).timestamp()
_HISTORY_ROW_KEYS = bff._JD_ROW_KEYS | {
    "id", "messageKey", "message_key", "msgUID", "msg_uid", "from", "to",
}


class HistoryUnavailable(RuntimeError):
    """Only fixed, content-free reasons from this module may enter job diagnostics."""


def _empty_page(value: Any) -> bool:
    # A 200 HTML error or an unrelated JSON object is not an empty history.
    for _ in range(9):
        if isinstance(value, (list, tuple)):
            return not value
        if not isinstance(value, Mapping) or not _HISTORY_ROW_KEYS.isdisjoint(value):
            return False
        # A row with empty content, or two competing collections, is not
        # an authoritative empty page. Fall through to the strict parser.
        keys = [key for key in bff._JD_COLLECTION_KEYS if key in value]
        if len(keys) != 1:
            return False
        value = value[keys[0]]
    return False


def _unrelated_history_page(payload: Any, account: str, peer: str) -> bool:
    """Classify rejected pages only. Never use these fields to authorize a row."""
    rows = bff._jd_collection_rows(payload)
    for raw in rows:
        sender = bff._jd_uid(bff._jd_first(
            raw, ("fromUserId", "from_user_id", "senderId", "sender_id", "from"),
        ))
        receiver = bff._jd_uid(bff._jd_first(
            raw, ("toUserId", "to_user_id", "receiverId", "receiver_id", "to"),
        ))
        if not all(
            uid.isascii() and uid.isdecimal() and not uid.startswith("0")
            for uid in (sender, receiver)
        ):
            return False
        if {sender, receiver} == {account, peer}:
            return False
    return bool(rows)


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
        """None: not authorized; []: valid page without retained messages."""
        account = self.identity.upstream_uid
        if not account.isascii() or not account.isdecimal() or account.startswith("0"):
            raise HistoryUnavailable("jd_binding_unavailable")
        if (
            not peer.isascii() or not peer.isdecimal() or peer.startswith("0")
            or peer in {account, bff.SYSTEM_CUSTOMER_SERVICE_UID} or peer in self._blocked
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
            if _empty_page(result.data):
                return []
            items = bff._jd_message_envelope(
                result, account, peer, require_exact_pair=True,
            )["items"]
            mismatch = not items and _unrelated_history_page(result.data, account, peer)
        except Exception:
            raise HistoryUnavailable("jd_invalid_response") from None
        if mismatch:
            raise HistoryUnavailable("jd_pair_mismatch")
        # An all-invalid page is not evidence of a completed empty read.
        rows = []
        valid = False
        for item in items:
            value = item.get("timestamp")
            stamp = bff._tim_epoch_sort_value(value)
            if not stamp:
                # Same UTC convention as jobs._parse_time, without substituting
                # "now" for unparseable rows (which would revive old messages).
                try:
                    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                    stamp = (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).timestamp()
                except (ValueError, OverflowError, OSError):
                    continue
            if not _EARLIEST_MESSAGE <= stamp <= self.now.timestamp() + 60:
                continue
            valid = True
            if stamp >= self.retention_floor:
                rows.append(item)
        if not valid:
            raise HistoryUnavailable("jd_invalid_response")
        return rows[-self.limit:]
