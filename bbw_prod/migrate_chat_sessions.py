"""Explicit, server-local migration of the legacy, account-bound JD session.

Without --apply only aggregated counts are read. Never print row or exception data.
"""

from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import text, update
from sqlalchemy.orm import Session

from .chat_session import clean_chat_token, encrypt_chat_session, restore_chat_session
from .config import get_settings
from .crypto import CredentialCipher
from .db import create_database_engine
from .models import ExternalAccount


# Bound this one-off operation to the explicitly reviewed cohort.
_MAX_ROWS = 7
# Only the exact top-level field from the old provider login. Do not guess at
# other aliases, combine accounts, enable synchronization or revive credentials.
_CANDIDATES = """
    FROM external_accounts e
    JOIN users u ON u.id = e.user_id
    WHERE e.provider = 'beibeiwu'
      AND u.status = 'active' AND u.disabled_at IS NULL AND e.sync_enabled
      AND e.last_authenticated_at IS NOT NULL
      AND (e.token_expires_at IS NULL OR e.token_expires_at > now())
      AND jsonb_typeof(e.token_encrypted) = 'object' AND e.token_encrypted <> '{}'::jsonb
      AND e.jd_chat_token_encrypted IS NULL
      AND e.upstream_uid ~ '^[1-9][0-9]*$'
      AND u.profile->>'id' = e.upstream_uid
      AND NOT (u.profile ?| ARRAY['userToken','accessToken','access_token','jd_chat_token'])
      AND jsonb_typeof(u.profile->'user_token') = 'string'
      AND (u.profile->>'user_token') NOT IN ('0', '[REDACTED]')
      AND char_length(u.profile->>'user_token') BETWEEN 1 AND 16384
      AND (u.profile->>'user_token') !~ '[^!-~]'
"""


def preview(db: Session) -> dict[str, int]:
    eligible = db.scalar(text("SELECT count(*) " + _CANDIDATES))
    total = db.scalar(text("SELECT count(*) FROM users WHERE profile ? 'user_token'"))
    return {"eligible": eligible, "untouched": total - eligible}


def migrate(db: Session, cipher: CredentialCipher, *, expected_count: int) -> int:
    """The caller must own a single transaction and roll back on any failure."""
    if not 0 <= expected_count <= _MAX_ROWS:
        raise ValueError("batch size outside migration limit")
    if preview(db)["eligible"] != expected_count:
        raise RuntimeError("candidate count changed")
    rows = db.execute(text(
        "SELECT e.id, e.user_id, e.upstream_uid, u.profile->>'user_token' "
        + _CANDIDATES + " ORDER BY e.id LIMIT :limit FOR UPDATE OF e, u"
    ), {"limit": expected_count + 1}).all()
    if len(rows) != expected_count:
        raise RuntimeError("candidate count changed")
    for account_id, user_id, uid, value in rows:
        if not value or clean_chat_token(value) != value:
            raise RuntimeError("invalid legacy session")
        envelope = encrypt_chat_session(cipher, account_id, uid, value)
        stored = db.execute(
            update(ExternalAccount)
            .where(
                ExternalAccount.id == account_id, ExternalAccount.user_id == user_id,
                ExternalAccount.upstream_uid == uid, ExternalAccount.jd_chat_token_encrypted.is_(None),
            )
            .values(jd_chat_token_encrypted=envelope)
            .returning(ExternalAccount.jd_chat_token_encrypted)
        ).scalar_one()
        if restore_chat_session(cipher, account_id, uid, stored) != value:
            raise RuntimeError("chat session verification failed")
        # Strip in PostgreSQL, without sending this or any other profile value
        # back as a SQL bind parameter. Preserve every unrelated profile field.
        result = db.execute(text("""
            UPDATE users SET profile = profile - 'user_token', updated_at = now()
            WHERE id = :user_id AND profile->>'id' = :uid AND profile ? 'user_token'
        """), {"user_id": user_id, "uid": uid})
        if result.rowcount != 1:
            raise RuntimeError("legacy profile changed")
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-count", type=int)
    args = parser.parse_args()
    if args.apply != (args.expected_count is not None):
        parser.error("--apply and --expected-count must be used together")
    try:
        settings = get_settings()
        engine = create_database_engine(settings, echo=False, hide_parameters=True)
        try:
            with Session(engine) as db, db.begin():
                if not args.apply:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                db.execute(text("SET LOCAL lock_timeout = '2s'"))
                db.execute(text("SET LOCAL statement_timeout = '8s'"))
                changed = 0
                if args.apply:
                    changed = migrate(
                        db, CredentialCipher.from_settings(settings), expected_count=args.expected_count,
                    )
                counts = preview(db)
        finally:
            engine.dispose()
    except Exception:
        print("Chat session migration failed; check counts and transaction state.", file=sys.stderr)
        return 1
    print(json.dumps({"applied": changed, **counts}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
