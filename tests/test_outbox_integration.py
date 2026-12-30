"""Fenced outbox effects on an isolated, migrated PostgreSQL database."""
from __future__ import annotations

import os
import unittest
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from bbw_prod.compatibility import CompatibilityMode
from bbw_prod.models import LegacySocialBinding, OperationOutbox, SocialPost, User
from bbw_protocol.client import _parse_result
from bbw_web import compatibility_outbox as worker


DATABASE_URL = os.getenv("BBW_TEST_DATABASE_URL", "")


@unittest.skipUnless(DATABASE_URL, "requires isolated BBW_TEST_DATABASE_URL")
class OutboxPostgresTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine(DATABASE_URL)
        self.addCleanup(engine.dispose)
        self.connection = self.enterContext(engine.connect())
        self.addCleanup(self.connection.begin().rollback)
        self.owner = uuid.uuid4()
        self.now = datetime.now(UTC)
        with self.scope() as db:
            db.add(User(id=self.owner, profile={}, status="active", display_name="test"))

    @contextmanager
    def scope(self):
        with Session(
            self.connection, join_transaction_mode="create_savepoint", expire_on_commit=False,
        ) as db, db.begin():
            yield db

    def add_row(self, operation, payload, **fields):
        with self.scope() as db:
            row = OperationOutbox(
                id=uuid.uuid4(), owner_user_id=self.owner, operation_type=operation, payload=payload,
                idempotency_key=uuid.uuid4().hex, available_at=self.now, **fields,
            )
            db.add(row)
        return row.id

    def row(self, row_id):
        with self.scope() as db:
            return db.get(OperationOutbox, row_id)

    def post(self, **fields):
        public_id = "pst_" + uuid.uuid4().hex
        with self.scope() as db:
            db.add(SocialPost(
                public_id=public_id, client_request_id=uuid.uuid4().hex, payload_digest="b" * 64,
                author_user_id=self.owner, author_upstream_uid="42", body="demo", published_at=self.now,
            ))
        return self.add_row("compatibility.social.post.publish", {
            "payload": {"post_public_id": public_id, "body": "demo"},
        }, **fields)

    def dispatch(self, invoke):
        with (
            patch.object(worker, "compatibility_mode", return_value=CompatibilityMode.ENABLED),
            patch.object(worker, "_load_runtime_account", return_value=SimpleNamespace(upstream_uid="42")),
            patch.object(worker, "_create_runtime", return_value=SimpleNamespace()),
            patch.object(worker, "_invoke", invoke),
        ):
            return worker.dispatch_due(
                worker_id="worker-1", cipher=object(), runtime_provider=object(),
                clock=lambda: self.now, db_scope=self.scope,
            )

    def test_gateway_timeout_parks_create_even_after_process_disappears(self):
        current = self.post()
        old = self.post(status="retry", attempt_count=1, last_error="provider_rejected.504.unknown")

        def timeout(*_):
            self.assertEqual(self.row(current).status, "dispatching")
            return _parse_result(504, '{"message":"timeout"}', {})

        invoke = Mock(side_effect=timeout)
        self.dispatch(invoke)
        for row_id in (current, old):
            row = self.row(row_id)
            self.assertEqual((row.status, row.attempt_count), ("failed", 1))
            self.assertIn("ambiguous", row.last_error)

        crashed = self.post()
        invoke.side_effect = SystemExit()
        with self.assertRaises(SystemExit):
            self.dispatch(invoke)
        self.assertEqual(self.row(crashed).status, "dispatching")
        self.now += timedelta(hours=1)
        self.dispatch(invoke)
        self.assertEqual(self.row(crashed).status, "failed")
        self.assertEqual(invoke.call_count, 2)

    def test_confirmed_rate_limit_may_retry_and_bind_once(self):
        row_id = self.post()
        invoke = Mock(side_effect=[
            _parse_result(429, '{"code":429}', {}),
            _parse_result(200, '{"code":200,"postid":"944"}', {}),
        ])
        self.dispatch(invoke)
        self.assertEqual(self.row(row_id).status, "retry")
        self.dispatch(invoke)
        self.assertEqual(invoke.call_count, 1)
        self.now += timedelta(hours=1)
        self.dispatch(invoke)
        self.dispatch(invoke)
        self.assertEqual(invoke.call_count, 2)
        self.assertEqual(self.row(row_id).status, "completed")
        with self.scope() as db:
            ids = db.scalars(select(LegacySocialBinding.upstream_id).where(
                LegacySocialBinding.imported_by_user_id == self.owner,
            )).all()
            self.assertEqual(ids, ["944"])

    def test_accepted_create_is_not_sent_again_if_binding_fails(self):
        row_id = self.post()
        invoke = Mock(return_value=_parse_result(200, '{"code":200,"postid":"945"}', {}))
        with patch.object(
            worker.CompatibilityResolver, "bind_upstream_id",
            side_effect=worker.RetryableCompatibilityError("local_binding_failed"),
        ):
            self.dispatch(invoke)
        self.now += timedelta(hours=1)
        self.dispatch(invoke)
        invoke.assert_called_once()
        row = self.row(row_id)
        self.assertEqual(row.status, "failed")
        self.assertEqual(row.last_error, "binding_persistence_failed_after_upstream_success")
