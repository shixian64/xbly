"""Keep account-scoped, non-replayable write reservations across web workers.

A pending row is not a lease. A crash between dispatch and acknowledgement
requires reconciliation, not an automatic retry. No payee, amount, post text,
or raw provider acknowledgement belongs here.
"""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3
from typing import Any
import uuid


class ProviderJournal:
    def __init__(self, account_id: uuid.UUID, cipher: Any):
        self.account_id = account_id
        self.cipher = cipher

    def pending_withdrawal(self) -> bool:
        from sqlalchemy import select
        from bbw_prod.db import session_scope
        from bbw_prod.models import ProviderWriteReceipt as Receipt

        with session_scope() as db:
            return db.scalar(select(Receipt.id).filter_by(
                external_account_id=self.account_id, kind="withdrawal", state="pending",
            )) is not None

    def reserve(self, request_id: uuid.UUID, kind: str, keys: tuple[str, ...] = ()) -> bool:
        from sqlalchemy.dialects.postgresql import insert
        from bbw_prod.db import session_scope
        from bbw_prod.models import ProviderWriteReceipt as Receipt

        encrypted = self.cipher.encrypt_json(
            {"keys": list(keys)}, purpose="provider-write.objects",
            context=f"{self.account_id}:{request_id}",
        ) if keys else None
        with session_scope() as db:
            return db.scalar(insert(Receipt).values(
                external_account_id=self.account_id, request_id=request_id, kind=kind,
                objects_encrypted=encrypted,
            ).on_conflict_do_nothing().returning(Receipt.id)) is not None

    def complete(self, request_id: uuid.UUID, kind: str, state: str) -> bool:
        from sqlalchemy import delete, update
        from bbw_prod.db import session_scope
        from bbw_prod.models import ProviderWriteReceipt as Receipt

        if state not in {"accepted", "rejected"}:
            raise ValueError("terminal receipt required")
        # Only financial requests need a permanent, non-sensitive tombstone.
        stmt = update(Receipt).values(state=state) if kind == "withdrawal" else delete(Receipt)
        with session_scope() as db:
            return db.execute(stmt.filter_by(
                external_account_id=self.account_id, kind=kind, request_id=request_id, state="pending",
            )).rowcount == 1


class StandaloneWalletJournal:
    """Small local equivalent for the standalone, non-PostgreSQL BFF only."""

    def __init__(self, directory: Path, uid: str):
        self.directory = directory
        self.owner = uid

    def _connect(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.directory / "withdrawals.sqlite3")
        try:
            db.execute("CREATE TABLE IF NOT EXISTS receipts (owner TEXT NOT NULL, request TEXT NOT NULL, "
                       "state TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(owner, request))")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_pending ON receipts(owner) WHERE state='pending'")
            return db
        except Exception:
            db.close()
            raise

    def pending_withdrawal(self) -> bool:
        with closing(self._connect()) as db:
            return db.execute("SELECT 1 FROM receipts WHERE owner=? AND state='pending'",
                              (self.owner,)).fetchone() is not None

    def reserve(self, request_id: uuid.UUID, kind: str) -> bool:
        with closing(self._connect()) as db, db:
            return db.execute("INSERT OR IGNORE INTO receipts(owner, request, state) VALUES (?, ?, 'pending')",
                              (self.owner, str(request_id))).rowcount == 1

    def complete(self, request_id: uuid.UUID, kind: str, state: str) -> bool:
        if state not in {"accepted", "rejected"}:
            raise ValueError("terminal receipt required")
        with closing(self._connect()) as db, db:
            return db.execute("UPDATE receipts SET state=? WHERE owner=? AND request=? AND state='pending'",
                              (state, self.owner, str(request_id))).rowcount == 1


class UploadedObjects:
    """Track only keys minted by one upload, before dispatching moderation."""

    def __init__(self, journal: ProviderJournal | None, kind: str, im: Any):
        self.journal, self.kind, self.im = journal, kind, im
        self.keys: list[str] = []
        self.request_id = uuid.uuid4()

    def reserve(self) -> bool:
        if self.journal is None:
            return True
        try:
            return self.journal.reserve(self.request_id, self.kind, tuple(self.keys))
        except Exception:
            return False

    def accepted(self) -> None:
        if self.journal is not None:
            try:
                self.journal.complete(self.request_id, self.kind, "accepted")
            except Exception:
                # Keep the pending row for read-only reconciliation on failure.
                pass

    def discard(self) -> None:
        from .flash_photo import delete_image

        failed = [key for key in self.keys if not delete_image(self.im, key)]
        if self.journal is not None:
            try:
                if failed:
                    # Pre-dispatch interruption may precede the reservation.
                    self.journal.reserve(self.request_id, self.kind, tuple(failed))
                else:
                    self.journal.complete(self.request_id, self.kind, "rejected")
            except Exception:
                pass
