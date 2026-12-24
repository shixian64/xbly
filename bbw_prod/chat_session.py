"""Encrypted, account-bound storage for the independent JD chat session."""

from __future__ import annotations

import uuid
from typing import Any, Mapping

from .crypto import CredentialCipher


def clean_chat_token(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if not value or value in {"0", "[REDACTED]"} or len(value) > 16384:
        return ""
    return value if value.isascii() and value.isprintable() and " " not in value else ""


def _context(account_id: uuid.UUID, uid: str) -> str:
    if not account_id or not uid or uid == "0":
        raise ValueError("missing chat account binding")
    return f"external-account:{account_id}:jd-chat:{uid}"


def encrypt_chat_session(
    cipher: CredentialCipher, account_id: uuid.UUID, uid: str, token: str | None,
) -> dict[str, Any] | None:
    value = clean_chat_token(token)
    if not value:
        return None
    return cipher.encrypt_text(
        value, purpose="external-account.jd-chat", context=_context(account_id, uid),
    )


def restore_chat_session(
    cipher: CredentialCipher, account_id: uuid.UUID, uid: str, envelope: Mapping[str, Any] | None,
) -> str:
    if envelope is None:
        return ""
    value = cipher.decrypt_text(
        envelope, purpose="external-account.jd-chat", context=_context(account_id, uid),
    )
    if not clean_chat_token(value):
        raise ValueError("invalid chat session")
    return value.strip()
