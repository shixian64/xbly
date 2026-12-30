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
from bbw_prod.models import LegacySocialBinding, MediaObject, OperationOutbox, SocialPost, SystemStorageQuota, User
from bbw_prod.repositories import MediaObjectRepository
from bbw_protocol.client import _parse_result
from bbw_web import compatibility_outbox as worker, jobs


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

    def seed_media(self, count=1):
        with self.scope() as db:
            db.get(User, self.owner).media_used_bytes = count
            db.get(SystemStorageQuota, 1).used_bytes = count
            for index in range(count):
                db.add(MediaObject(
                    owner_user_id=self.owner, kind="audio", status="available",
                    r2_bucket="current" if index == count - 1 else "previous",
                    r2_object_key=f"test/{index}", content_type="audio/mpeg", size_bytes=1,
                    sha256="5" * 64, retention_expires_at=self.now - timedelta(days=2) + timedelta(minutes=index),
                ))
        self.enterContext(patch.object(jobs, "session_scope", self.scope))
        self.enterContext(patch.object(jobs, "utcnow", side_effect=lambda: self.now))

    def test_cleanup_quarantines_bad_prefix_and_recovers_when_bucket_returns(self):
        self.seed_media(201)
        storage = SimpleNamespace(bucket="current", delete=Mock())
        self.assertEqual(jobs._cleanup_expired_archives(storage, None), (1, 200))
        storage.delete.assert_called_once_with("test/200")
        with self.scope() as db:
            self.assertEqual(db.get(SystemStorageQuota, 1).used_bytes, 200)
            self.assertEqual(MediaObjectRepository(db).active_usage_for_user(self.owner), 200)
        self.assertEqual(jobs._cleanup_expired_archives(storage, None), (0, 0))
        storage.bucket = "previous"
        self.assertEqual(jobs._cleanup_expired_archives(storage, None), (200, 0))
        self.assertEqual(storage.delete.call_count, 201)
        with self.scope() as db:
            self.assertEqual(db.get(User, self.owner).media_used_bytes, 0)
            self.assertEqual(db.get(SystemStorageQuota, 1).used_bytes, 0)

    def test_delete_crash_recovery_and_late_completion_release_quota_once(self):
        self.seed_media()
        storage = SimpleNamespace(bucket="current", delete=Mock())

        def acquire():
            with self.scope() as db:
                row, = MediaObjectRepository(db).expired_batch(at=self.now)
                return jobs._claim_media_delete(row, bucket=storage.bucket, now=self.now)

        abandoned = acquire()
        self.assertEqual(jobs._cleanup_expired_archives(storage, None), (0, 0))
        self.now += timedelta(minutes=16)
        active = acquire()
        self.assertNotEqual(active.token, abandoned.token)
        self.assertFalse(jobs._delete_claimed_media(abandoned, storage=storage, settings=None))
        storage.delete.assert_not_called()
        with self.scope() as db:
            self.assertEqual(db.get(SystemStorageQuota, 1).used_bytes, 1)
            self.assertEqual(db.get(MediaObject, active.media_id).delete_lease_id, active.token)
        missing = RuntimeError()
        missing.response = {"Error": {"Code": "NoSuchKey"}}
        storage.delete.side_effect = missing
        self.assertTrue(jobs._delete_claimed_media(active, storage=storage, settings=None))
        self.assertFalse(jobs._delete_claimed_media(active, storage=storage, settings=None))
        with self.scope() as db:
            self.assertEqual(db.get(SystemStorageQuota, 1).used_bytes, 0)
            self.assertIsNotNone(db.get(MediaObject, active.media_id).deleted_at)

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
