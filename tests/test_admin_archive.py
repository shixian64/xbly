"""Administrator archive policy and image access using synthetic data only."""
from __future__ import annotations

import hashlib
import importlib
import os
import unittest
import uuid
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from bbw_prod.chat_retention import MANUAL_RETENTION_AT as HOLD, chat_deadline
from bbw_prod.message_visibility import redact_provider_message
from bbw_prod.models import ChatMessage, Conversation, ExternalAccount, MediaObject, Message, Relationship, User
from bbw_prod.repositories import MediaObjectRepository
from bbw_prod.services import MediaQuotaService, RetentionService
from bbw_web import admin_api as api
from bbw_web.admin_thumbnails import ThumbnailSource, can_thumbnail, render_thumbnail
from bbw_web.messaging.contracts import LocalAccount
from bbw_web.messaging.repository import SqlAlchemyCanonicalMessageStore


DATABASE_URL = os.getenv("BBW_TEST_DATABASE_URL", "")
migration = importlib.import_module("migrations.versions.20270101_0040_manual_chat_retention")


def image_bytes():
    output = BytesIO()
    exif = Image.Exif()
    exif[274] = 6  # Rotate clockwise.
    exif[270] = "private fixture description"
    Image.new("RGB", (640, 320), "#3478ac").save(output, "JPEG", exif=exif)
    return output.getvalue()


class ArchivePolicyTests(unittest.TestCase):
    def test_only_live_ordinary_chat_is_held(self):
        now = datetime.now(UTC)
        self.assertEqual(chat_deadline(now, 3, now=now), HOLD)
        self.assertEqual(chat_deadline(now - timedelta(days=3), 3, now=now), now)
        for kind in ("flash", "flash_photo", "FLASH_IMAGE"):
            self.assertEqual(chat_deadline(now, 3, now=now, message_type=kind), now + timedelta(days=3))
        self.assertEqual(chat_deadline(now, 3, now=now, revoked=True), now + timedelta(days=3))

    def test_preview_requires_an_admin_and_is_not_a_public_image_route(self):
        app = FastAPI()
        app.state.settings = SimpleNamespace(admin_cookie_name="__Host-admin", environment="test")
        app.include_router(api.router)
        path = f"/api/admin/users/{uuid.uuid4()}/media/{uuid.uuid4()}/thumbnail"
        with TestClient(app) as client:
            self.assertEqual(client.get(path).status_code, 401)
            app.dependency_overrides[api._admin_context] = lambda: object()
            self.assertEqual(client.get(path, headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)

    def test_preview_integrity_limits_and_unsupported_formats(self):
        storage = Mock(bucket="private")
        persistence = Mock()
        persistence.get_r2_storage.return_value = storage
        data = b"<svg>not a raster image</svg>"
        digest = hashlib.sha256(data).hexdigest()
        storage.get_bytes.return_value = data
        for bucket, size, sha, status in (
            ("wrong", len(data), digest, 503), ("private", len(data), "0" * 64, 404),
            ("private", len(data) + 1, digest, 404), ("private", len(data), digest, 415),
        ):
            with self.assertRaises(HTTPException) as error:
                render_thumbnail(persistence, ThumbnailSource(bucket, "fixture", size, sha))
            self.assertEqual(error.exception.status_code, status)
        media = SimpleNamespace(kind="image", content_type="image/jpeg", size_bytes=1024, extra_data={})
        self.assertTrue(can_thumbnail(media))
        self.assertFalse(can_thumbnail(media, "flash"))
        media.extra_data = {"reported_kind": "flash_photo"}
        self.assertFalse(can_thumbnail(media))
        media.extra_data = {}
        media.size_bytes = 21 * 1024**2
        self.assertFalse(can_thumbnail(media))
        media.size_bytes = 1024
        media.content_type = "image/svg+xml"
        self.assertFalse(can_thumbnail(media))


@unittest.skipUnless(DATABASE_URL, "requires isolated migrated BBW_TEST_DATABASE_URL")
class ArchivePostgresTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine(DATABASE_URL)
        self.addCleanup(engine.dispose)
        self.conn = self.enterContext(engine.connect())
        self.addCleanup(self.conn.begin().rollback)
        self.db = self.enterContext(Session(self.conn, join_transaction_mode="create_savepoint"))
        self.now = datetime.now(UTC)
        self.later = self.now + timedelta(days=1)
        self.past = self.now - timedelta(days=1)
        self.owner, self.other = uuid.uuid4(), uuid.uuid4()
        self.db.add_all(User(id=uid, status="active") for uid in (self.owner, self.other))
        self.db.flush()
        self.conv = self.conversation(self.owner)
        self.content = image_bytes()
        self.storage = Mock(bucket="private")
        self.storage.get_bytes.return_value = self.content
        self.audit = Mock()
        self.context = SimpleNamespace(admin_user_id=uuid.uuid4(), client_ip="127.0.0.1")
        provider = SimpleNamespace(get_r2_storage=lambda: self.storage)
        state = SimpleNamespace(persistence=provider, settings=SimpleNamespace(r2_presign_ttl_seconds=900))
        self.request = SimpleNamespace(headers={}, app=SimpleNamespace(state=state))
        self.enterContext(patch.object(api, "session_scope", side_effect=lambda: nullcontext(self.db)))
        self.enterContext(patch.object(api, "_audit_service", return_value=self.audit))

    def add(self, row):
        self.db.add(row)
        self.db.flush()
        return row

    def conversation(self, owner):
        return self.add(Conversation(
            owner_user_id=owner, upstream_conversation_id=uuid.uuid4().hex,
            last_message_at=self.now, unread_count=42,
        ))

    def message(self, direction="incoming", *, conversation=None, kind="image", status="received",
                expires=None, metadata=None):
        conversation = conversation or self.conv
        return self.add(Message(
            owner_user_id=conversation.owner_user_id, conversation_id=conversation.id,
            upstream_message_id=uuid.uuid4().hex, direction=direction, message_type=kind,
            status=status, occurred_at=self.now, retention_expires_at=expires or self.later,
            extra_data=metadata or {},
        ))

    def media(self, message, **overrides):
        values = dict(
            owner_user_id=message.owner_user_id if message else self.owner,
            message_id=message.id if message else None, kind="image", status="available",
            r2_bucket="private", r2_object_key=uuid.uuid4().hex, content_type="image/jpeg",
            size_bytes=len(self.content), sha256=hashlib.sha256(self.content).hexdigest(),
            retention_expires_at=self.later,
        )
        return self.add(MediaObject(**{**values, **overrides}))

    def test_counts_use_one_grouped_read_and_preserve_zeroes_and_owner_scope(self):
        empty = self.conversation(self.owner)
        self.message("outgoing", status="sent")
        self.message("outgoing", status="read")
        self.message("outgoing", status="failed")
        self.message("outgoing", status="pending")
        self.message("outgoing", status="deleted")
        self.message("unknown")
        self.message(expires=self.past)
        self.message()
        self.message(conversation=self.conversation(self.other))
        statements = []
        event.listen(self.conn, "before_cursor_execute", lambda c, cur, sql, *a: statements.append(sql))
        result = api.list_user_conversations(self.owner, self.request, page=1, limit=50, context=self.context)
        grouped = [sql for sql in statements if "FROM messages" in sql]
        self.assertEqual(len(grouped), 1)
        self.assertIn("GROUP BY", grouped[0])
        self.assertNotIn("messages.body", grouped[0])
        self.assertEqual(result["total"], 2)
        counts = {i["id"]: (i["sent_count"], i["received_count"], i["unread_count"]) for i in result["items"]}
        self.assertEqual(counts, {str(self.conv.id): (2, 1, 42), str(empty.id): (0, 0, 42)})
        self.assertEqual(api._conversation_message_counts(self.db, self.owner, []), {})

    def test_migration_keeps_live_data_without_reviving_expired_or_unlinked_media(self):
        self.conn.exec_driver_sql("SET LOCAL TIME ZONE 'Asia/Shanghai'")
        message = self.message()
        other = self.message(conversation=self.conversation(self.other))
        self.conv.extra_data = {"last_message": "photo", "preview_message_id": message.upstream_message_id,
                                "preview_expires_at": self.later.isoformat(), "read_through_sequence": "17"}
        self.db.flush()
        held = [self.media(message), self.media(other)]
        upload = self.media(message, status="uploading", delete_after=self.later)
        finite = [
            self.message(expires=self.past), self.message(kind="flash"), self.message(status="revoked"),
            self.message(metadata={"revoked": True}), self.message(metadata={"flash_id": "synthetic"}),
            self.message(status="deleted"), self.message(status="recalled"),
            self.message(metadata={"flash_unique_id": "synthetic"}),
        ]
        excluded = [
            *(self.media(m) for m in finite), self.media(None), self.media(message, status="failed"),
            self.media(message, retention_expires_at=self.past),
            self.media(message, status="deleted", deleted_at=self.now),
            self.media(message, delete_lease_id=uuid.uuid4()),
            self.media(message, extra_data={"reported_kind": "flash"}),
            self.media(message, extra_data={"flash_unique_id": "synthetic"}),
        ]
        old_deadlines = [m.retention_expires_at for m in finite + excluded]
        for clock in (self.past.isoformat(), "2035-13-32T00:00:00.000000+00:00"):
            c = self.conversation(self.owner)
            m = self.message(conversation=c)
            c.extra_data = {"last_message": "text", "preview_message_id": m.upstream_message_id,
                            "preview_expires_at": clock}
            self.db.flush()
        stats = migration.reconcile(self.conn)
        self.assertEqual(stats["conversations"], 1)
        self.assertEqual(stats["media_objects"], 3)
        self.assertFalse(any(migration.reconcile(self.conn).values()))
        self.db.expire_all()
        self.assertTrue(all(m.retention_expires_at == HOLD for m in held + [message, other]))
        self.assertEqual(old_deadlines, [m.retention_expires_at for m in finite + excluded])
        self.assertEqual(self.conv.extra_data["preview_expires_at"], HOLD.isoformat(timespec="microseconds"))
        self.assertEqual(self.conv.extra_data["read_through_sequence"], "17")
        self.assertNotIn("9999-01", str(api._conversation_public(self.conv, (0, 1))))
        self.assertIsNone(api._message_public(message)["retention_expires_at"])
        self.assertEqual(api._message_public(message)["retention_mode"], "manual")
        far = self.now + timedelta(days=900)
        RetentionService(self.db, None).purge_expired_messages(at=far)
        self.db.flush()
        self.db.refresh(self.conv)
        self.assertEqual(self.conv.extra_data["last_message"], "photo")
        due = MediaObjectRepository(self.db).expired_batch(at=far)
        self.assertFalse(set(held).intersection(due))
        self.assertIn(excluded[0], due)
        self.assertEqual(upload.delete_after, self.later)
        self.assertIn(upload, due)  # An interrupted upload is not a completed archive.
        redact_provider_message(self.db, message, self.now)
        self.db.flush()
        self.db.refresh(held[0])
        self.assertLessEqual(held[0].retention_expires_at, self.now)
        self.assertLess(message.retention_expires_at, HOLD)

    def test_new_media_inherits_only_its_own_held_message(self):
        settings = SimpleNamespace(
            media_max_image_bytes=2048, media_max_audio_bytes=2048, media_max_video_bytes=2048,
            media_max_attachment_bytes=2048, global_media_quota_bytes=8 * 1024**3,
        )
        quota = MediaQuotaService(self.db, settings)
        held = self.message(expires=HOLD)
        for item, reported, manual in (
            (held, "image", True), (held, "flash", False),
            (self.message(kind="flash"), "image", False), (None, "image", False),
        ):
            row = quota.reserve(
                owner_user_id=self.owner, message_id=item.id if item else None, kind="image",
                r2_bucket="private", r2_object_key=uuid.uuid4().hex, content_type="image/jpeg",
                size_bytes=1024, sha256="ab" * 32, metadata={"reported_kind": reported},
            ).media
            self.assertEqual(row.retention_expires_at == HOLD, manual)

    def test_message_images_are_resolved_once_for_visible_page_and_owner_only(self):
        first = self.message("outgoing", status="sent")
        original = self.media(first, original_filename="private-filename.jpg")
        self.media(first, size_bytes=64)  # A smaller rendition must not replace the original.
        second = self.message(kind="TIMImageElem")
        photo = self.media(second)
        animated = self.message(kind="face")
        gif = self.media(animated, kind="attachment", content_type="image/gif")
        self.media(self.message(kind="face"), kind="attachment", content_type="application/octet-stream")
        other = self.media(self.message(conversation=self.conversation(self.other)))
        self.media(self.message(conversation=self.conversation(self.owner)))
        self.media(self.message(kind="flash_image"))
        self.media(self.message(metadata={"flash_unique_id": "one-time"}))
        self.media(self.message(metadata={"flash": True}))
        self.media(self.message(), extra_data={"reported_kind": "flash_photo"})
        self.media(self.message(), status="deleted", deleted_at=self.now)
        self.media(self.message(), delete_lease_id=uuid.uuid4())
        self.media(self.message(), retention_expires_at=self.past)
        self.media(self.message(), content_type="image/svg+xml")
        self.media(self.message(status="revoked"))
        self.media(self.message(status="recalled"))
        self.media(self.message(status="deleted"))
        self.media(self.message(metadata={"revoked": True}))
        self.media(self.message(kind="text"))
        self.message(metadata={"media_report": {"url": "https://example.invalid/never-used"}})
        plain = self.conversation(self.owner)
        self.message(conversation=plain, kind="text")

        statements = []
        event.listen(self.conn, "before_cursor_execute", lambda c, cur, sql, *a: statements.append(sql))

        def read(conversation, page=1, limit=50):
            statements.clear()
            listing = api.list_user_messages(
                self.owner, self.request, conversation.id, page, limit, self.context,
            )
            self.assertLessEqual(sum("media_objects" in sql for sql in statements), 1)
            self.assertNotIn(str(other.id), str(listing))
            self.assertNotIn(original.r2_object_key, str(listing))
            self.assertNotIn(original.original_filename, str(listing))
            return {item["id"]: item["preview_media_id"] for item in listing["items"]
                    if item.get("preview_media_id")}

        expected = {str(first.id): str(original.id), str(second.id): str(photo.id), str(animated.id): str(gif.id)}
        self.assertEqual(read(self.conv), expected)
        first.occurred_at = self.now + timedelta(minutes=1)
        self.db.flush()
        self.assertEqual(read(self.conv, limit=1), {str(first.id): str(original.id)})
        self.assertEqual(read(plain), {})
        self.assertFalse(any("media_objects" in sql for sql in statements))
        self.storage.get_bytes.assert_not_called()
        self.storage.presigned_get.assert_not_called()

    def test_preview_is_private_resized_audited_and_checked_again_after_read(self):
        message = self.message(expires=HOLD)
        photo = self.media(message, retention_expires_at=HOLD)
        blocked = [
            self.media(self.message(status="revoked")), self.media(self.message(expires=self.past)),
            self.media(self.message(kind="flash")), self.media(self.message(metadata={"flash_id": "id"})),
            self.media(self.message(metadata={"revoked": "TRUE"})), self.media(message, delete_lease_id=uuid.uuid4()),
            self.media(message, status="deleted", deleted_at=self.now), self.media(message, retention_expires_at=self.past),
        ]
        listing = api.list_user_media(self.owner, self.request, page=1, limit=50, context=self.context)
        self.assertEqual([r["id"] for r in listing["items"] if r["thumbnail_available"]], [str(photo.id)])
        self.assertNotIn(photo.r2_object_key, str(listing))
        self.assertNotIn("9999-01", str(listing))

        def preview(row, owner=self.owner):
            return api.user_media_thumbnail(owner, row.id, self.request, self.context)

        for row in blocked + [self.media(self.message(conversation=self.conversation(self.other)))]:
            with self.assertRaises(HTTPException) as error:
                preview(row)
            self.assertEqual(error.exception.status_code, 404)
        self.storage.get_bytes.assert_not_called()
        response = preview(photo)
        self.storage.get_bytes.assert_called_once_with(photo.r2_object_key, max_bytes=len(self.content))
        self.assertEqual(self.audit.record.call_args.kwargs["action"], "media.thumbnail")
        self.assertEqual(response.media_type, "image/jpeg")
        self.assertIn("no-store", response.headers["cache-control"])
        self.assertEqual(response.headers["cross-origin-resource-policy"], "same-origin")
        with Image.open(BytesIO(response.body)) as thumb:
            self.assertEqual(thumb.size, (80, 160))
            self.assertFalse(thumb.getexif())

        self.storage.presigned_get.assert_not_called()
        self.storage.presigned_get.return_value = "https://media.invalid/fixture"
        original = api.access_user_media(self.owner, photo.id, self.request, self.context)
        self.storage.presigned_get.assert_called_once_with(photo.r2_object_key, expires_seconds=300)
        self.assertEqual(original["media"]["id"], str(photo.id))
        self.assertEqual(original["expires_in"], 300)
        self.assertEqual(self.audit.record.call_args.kwargs["action"], "media.access")

        def recall(*args, **kwargs):
            message.status = "revoked"
            self.db.flush()
            return self.content

        self.storage.get_bytes.side_effect = recall
        with self.assertRaises(HTTPException) as error:
            preview(photo)
        self.assertEqual(error.exception.status_code, 404)
        with self.assertRaises(HTTPException) as error:
            api.access_user_media(self.owner, photo.id, self.request, self.context)
        self.assertEqual(error.exception.status_code, 404)
        self.storage.presigned_get.assert_called_once()

    def test_local_history_survives_old_window_only_for_the_held_owner(self):
        sender, peer = [LocalAccount(uid, uuid.uuid4(), uuid.uuid4().hex, "fixture", 180)
                        for uid in (self.owner, self.other)]
        for user, other in ((sender, peer), (peer, sender)):
            self.add(ExternalAccount(
                user_id=user.user_id, id=user.external_account_id, upstream_uid=user.upstream_uid,
                provider="beibeiwu", phone_hmac=uuid.uuid4().hex, login_account_encrypted={},
            ))
            self.add(Relationship(
                owner_user_id=user.user_id, subject_upstream_uid=other.upstream_uid,
                provider="web-local", kind="friend", status="active",
            ))
        store = SqlAlchemyCanonicalMessageStore(self.db, compatibility_mode="enabled")
        accepted = store.store_text(
            sender=sender, recipient=peer, text="offline", client_message_id=uuid.uuid4().hex,
            quote={}, occurred_at=self.now,
        )
        canonical = self.db.get(ChatMessage, accepted.message.id)
        outgoing = self.db.get(Message, accepted.sender_projection_id)
        incoming = self.db.get(Message, accepted.recipient_projection_id)
        self.assertEqual([row.retention_expires_at for row in (canonical, outgoing, incoming)], [HOLD] * 3)
        canonical.retention_expires_at = outgoing.retention_expires_at = self.later
        incoming.retention_expires_at = self.past
        self.db.flush()
        migration.reconcile(self.conn)
        self.db.expire_all()
        self.assertEqual(canonical.retention_expires_at, HOLD)
        self.assertEqual(outgoing.retention_expires_at, HOLD)
        self.assertEqual(incoming.retention_expires_at, self.past)
        far = self.now + timedelta(days=730)
        with patch("bbw_web.messaging.repository.utcnow", return_value=far):
            for owner, other, expected in ((sender, peer, ["offline"]), (peer, sender, [])):
                history = store.list_direct_messages(
                    owner=owner, peer_upstream_uid=other.upstream_uid, before_message_id=None, limit=20,
                )
                self.assertEqual([row.body for row in history], expected)
        self.assertEqual(RetentionService(self.db, None).purge_expired_canonical_messages(at=far), 0)
