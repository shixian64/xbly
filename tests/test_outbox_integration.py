"""Fenced outbox effects on an isolated, migrated PostgreSQL database."""
from __future__ import annotations

from io import BytesIO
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
from bbw_prod.models import (LegacySocialBinding, MediaObject, Message, OperationOutbox, SocialPost,
                             SystemStorageQuota, User)
from bbw_prod.models import MediaUploadIntent
from bbw_prod.repositories import MediaObjectRepository
from bbw_prod.services import MediaQuotaService, QuotaExceeded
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

    def test_archive_respects_unexpired_native_upload_reservations(self):
        settings = SimpleNamespace(
            global_media_quota_bytes=100, media_max_image_bytes=1024, media_max_audio_bytes=1024,
            media_max_video_bytes=1024, media_max_attachment_bytes=1024,
        )
        intent = MediaUploadIntent(
            owner_user_id=self.owner, deployment="test", kind="audio", filename="test.mp3",
            expected_size_bytes=100, expected_sha256="5" * 64, declared_content_type="audio/mpeg",
            staging_bucket="mock", staging_namespace="test", staging_object_key="sample",
            created_at=self.now, expires_at=self.now + timedelta(hours=1),
        )
        with self.scope() as db:
            db.add(intent)
        with self.scope() as db:
            service = MediaQuotaService(db, settings)
            ledger = db.get(SystemStorageQuota, 1)
            self.assertEqual(service.storage_snapshot(ledger, at=self.now)["remaining_bytes"], 0)
            with self.assertRaises(QuotaExceeded):
                service.reserve(
                    owner_user_id=self.owner, kind="image", size_bytes=1,
                    r2_bucket="mock", r2_object_key="image", content_type="image/jpeg", sha256="7" * 64,
                )
            self.assertEqual(ledger.used_bytes, 0)
            later = self.now + timedelta(hours=1)
            self.assertEqual(service.storage_snapshot(ledger, at=later)["remaining_bytes"], 100)
            with patch("bbw_prod.services.utcnow", return_value=later):
                service.reserve(
                    owner_user_id=self.owner, kind="image", size_bytes=1,
                    r2_bucket="mock", r2_object_key="image", content_type="image/jpeg", sha256="7" * 64,
                )
            self.assertEqual(ledger.used_bytes, 1)

    def archive_fixture(self):
        settings = SimpleNamespace(
            media_max_image_bytes=1024, media_max_audio_bytes=1024, media_max_video_bytes=1024,
            media_max_attachment_bytes=1024, global_media_quota_bytes=4096, message_retention_days=180,
        )
        self.enterContext(patch.object(jobs, "get_settings", return_value=settings))
        self.enterContext(patch.object(jobs, "compatibility_mode", return_value=CompatibilityMode.ENABLED))
        self.enterContext(patch.object(jobs, "session_scope", self.scope))
        self.enterContext(patch.object(jobs, "utcnow", side_effect=lambda: self.now))
        cipher = self.enterContext(patch.object(jobs.CredentialCipher, "from_settings")).return_value
        cipher.decrypt_text.return_value = "https://media.invalid/sample.mp3"
        storage = self.enterContext(patch.object(jobs, "R2Storage")).return_value
        storage.bucket = "current"
        storage.object_key.side_effect = lambda scope, ext: f"media/{scope}/sample.{ext}"
        storage.upload_stream.return_value = SimpleNamespace(etag="fixture")
        media = SimpleNamespace(
            extension="mp3", size=4, content_type="audio/mpeg", sha256="6" * 64, original_name="test",
            path=SimpleNamespace(open=lambda mode: BytesIO(b"test")), cleanup=Mock(),
        )
        self.enterContext(patch.object(jobs, "download_and_prepare", return_value=media))
        with self.scope() as db:
            message, _, _ = jobs._ingest_message(
                db, user=db.get(User, self.owner), account=SimpleNamespace(upstream_uid="42"),
                settings=settings, occurred_at=self.now - timedelta(days=179),
                report={"message_type": "audio", "peer_uid": "55", "direction": "incoming",
                        "upstream_message_id": "mock-audio"}, enqueue_media_archive=False,
            )
        row_id = self.add_row(jobs.MEDIA_OPERATION, {
            "message_id": str(message.id), "kind": "audio", "source_url_hash": "9" * 64,
            "source_url_encrypted": {"payload": "synthetic"},
        })
        return row_id, message.id, storage

    @staticmethod
    def archive(claim):
        return jobs.archive_media_job(str(claim.outbox_id), claim.attempt, str(claim.token))

    def test_media_backoff_and_pause_are_fenced_by_queue_generation(self):
        row_id, _, storage = self.archive_fixture()
        first, = jobs._claim_media_outboxes()
        self.assertIsNotNone(jobs._outbox_payload(first))
        self.assertIsNone(jobs._outbox_payload(first))
        jobs._fail_outbox(first, TimeoutError(), permanent=False)
        self.assertTrue(self.archive(first)["ignored"])
        self.assertTrue(jobs.archive_media_job(str(row_id))["ignored"])
        self.assertEqual(jobs._claim_media_outboxes(), [])
        self.assertEqual(self.row(row_id).status, "retry")
        self.now += timedelta(minutes=2)
        second, = jobs._claim_media_outboxes()
        self.assertNotEqual(first.token, second.token)
        self.assertIsNone(jobs._outbox_payload(jobs._MediaClaim(row_id, second.attempt, first.token)))
        jobs._release_disabled_media_outbox(first, CompatibilityMode.PAUSED)
        jobs._defer_outbox_configuration_error(first, RuntimeError("old"))
        jobs._fail_outbox(first, TimeoutError(), permanent=True)
        self.assertEqual(self.row(row_id).locked_by, second.marker(queued=True))
        with patch.object(jobs, "compatibility_mode", return_value=CompatibilityMode.PAUSED):
            self.assertTrue(self.archive(second)["ignored"])
            self.assertTrue(self.archive(second)["ignored"])
        row = self.row(row_id)
        self.assertEqual((row.status, row.attempt_count, row.max_attempts), ("retry", 2, 9))
        storage.upload_stream.assert_not_called()

    def test_late_media_success_cannot_overwrite_new_attempt_or_its_quota(self):
        row_id, message_id, storage = self.archive_fixture()
        first, = jobs._claim_media_outboxes()
        later = []

        def slow_upload(**_):
            self.now += timedelta(minutes=11)
            later.extend(jobs._claim_media_outboxes())
            return SimpleNamespace(etag="old")

        storage.upload_stream.side_effect = slow_upload
        self.assertTrue(self.archive(first)["ignored"])
        second, = later
        self.assertEqual(self.row(row_id).locked_by, second.marker(queued=True))
        storage.upload_stream.side_effect = None
        result = self.archive(second)
        self.assertTrue(result["ok"])
        self.assertTrue(self.archive(second)["ignored"])
        jobs._fail_outbox(first, RuntimeError("old"), permanent=True)
        self.assertEqual(self.row(row_id).status, "completed")
        self.assertEqual(storage.upload_stream.call_count, 2)
        old, new = [call.kwargs["key"] for call in storage.upload_stream.call_args_list]
        self.assertNotEqual(old, new)
        storage.delete.assert_called_once_with(old)
        with self.scope() as db:
            obj = db.get(MediaObject, uuid.UUID(result["media_id"]))
            self.assertEqual((obj.r2_object_key, obj.status), (new, "available"))
            self.assertEqual(obj.retention_expires_at, db.get(Message, message_id).retention_expires_at)
            self.assertEqual(db.get(User, self.owner).media_used_bytes, 4)
            self.assertEqual(db.get(SystemStorageQuota, 1).used_bytes, 4)

    def test_recall_during_upload_never_activates_media(self):
        row_id, message_id, storage = self.archive_fixture()
        first, = jobs._claim_media_outboxes()

        def recall(**_):
            with self.scope() as db:
                jobs.redact_provider_message(db, db.get(Message, message_id), self.now)
            self.assertEqual(jobs._cleanup_expired_archives(storage, None), (0, 0))
            return SimpleNamespace(etag="revoked")

        storage.upload_stream.side_effect = recall
        self.assertTrue(self.archive(first)["permanent"])
        self.assertEqual(self.row(row_id).status, "failed")
        storage.delete.assert_called_once()
        with self.scope() as db:
            self.assertEqual(db.get(SystemStorageQuota, 1).used_bytes, 0)
            self.assertEqual(db.get(User, self.owner).media_used_bytes, 0)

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
