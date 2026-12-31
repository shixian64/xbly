"""Exercise the worker, credential boundary and archive on an isolated migrated DB."""

from __future__ import annotations

import json
import os
import unittest
import uuid
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from bbw_prod import db as database
from bbw_prod import migrate_chat_sessions as migration
from bbw_prod.compatibility import CompatibilityMode
from bbw_prod.crypto import CredentialCipher, phone_lookup_hmac
from bbw_prod.models import (ActivityEvent, Conversation, ExternalAccount, Message, Relationship,
                             SyncCursor, User, WebSession)
from bbw_prod.services import LoginAccountService
from bbw_protocol.client import ApiResult
from bbw_web import jobs, persistence
from bbw_web.providers import LegacyBanghuaProvider
from bbw_web.store import WebUser, close_web_runtime


DATABASE_URL = os.getenv("BBW_TEST_DATABASE_URL", "")


@unittest.skipUnless(DATABASE_URL, "requires isolated BBW_TEST_DATABASE_URL")
class JdHistoryPostgresTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        engine = create_engine(DATABASE_URL)
        stack.callback(engine.dispose)
        connection = stack.enter_context(engine.connect())
        transaction = connection.begin()
        stack.callback(transaction.rollback)

        @contextmanager
        def scope():
            with Session(
                bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False,
            ) as session, session.begin():
                yield session

        self.scope = scope
        self.now = datetime.now(UTC).replace(microsecond=0)
        self.owner, self.account = uuid.uuid4(), uuid.uuid4()
        self.uid = str(uuid.uuid4().int % 10**12 + 1000)
        self.peer = str(int(self.uid) + 1)
        self.message_id = uuid.uuid4().hex
        key = os.urandom(32)
        cipher = self.cipher = CredentialCipher({1: key}, 1)
        fixture_token = uuid.uuid4().hex
        self.fixture_token = fixture_token
        settings = SimpleNamespace(
            active_sync_seconds=300, inactive_sync_seconds=3600, message_retention_days=180,
            redis_url="redis://never.invalid", redis_prefix="test",
            credential_key_version=1, load_credential_keyring=lambda: {1: key},
        )
        with scope() as db:
            db.add(User(id=self.owner, status="active", display_name="sync test", profile={}))
            db.flush()
            db.add(ExternalAccount(
                id=self.account, user_id=self.owner, upstream_uid=self.uid, provider="beibeiwu",
                phone_hmac=uuid.uuid4().hex, login_account_encrypted={"placeholder": True},
                token_encrypted=cipher.encrypt_text(
                    fixture_token, purpose="external-account.token",
                    context=f"external-account:{self.account}:token",
                ),
                sync_enabled=True,
            ))
            db.add(Relationship(
                owner_user_id=self.owner, subject_upstream_uid=self.peer,
                provider="web-policy", kind="message_peer", status="active",
            ))
            for kind, path in persistence.MESSAGE_BLOCK_SNAPSHOT_PATHS.items():
                db.add(SyncCursor(
                    owner_user_id=self.owner, source=persistence.MESSAGE_BLOCK_SNAPSHOT_SOURCE,
                    stream=persistence.MESSAGE_BLOCK_SNAPSHOT_STREAMS[kind],
                    cursor=json.dumps({
                        "complete": True, "schema": persistence.MESSAGE_BLOCK_SNAPSHOT_SCHEMA,
                        "external_account_id": str(self.account), "kind": kind,
                        "source_path": path, "upstream_uid": self.uid,
                    }),
                    watermark_at=self.now, last_succeeded_at=self.now,
                ))
        for module in (jobs, database, persistence):
            stack.enter_context(patch.object(module, "session_scope", scope))
        stack.enter_context(patch.object(jobs, "get_settings", return_value=settings))
        stack.enter_context(patch.object(jobs, "utcnow", side_effect=lambda: self.now))
        stack.enter_context(patch.object(jobs, "compatibility_mode", return_value=CompatibilityMode.ENABLED))
        redis = stack.enter_context(patch.object(jobs.Redis, "from_url")).return_value
        redis.get.return_value = b"60020"
        self.remote = stack.enter_context(patch.object(httpx.Client, "request"))
        self.remote.return_value = httpx.Response(200, json=[{
            "messageId": self.message_id, "fromUserId": self.peer, "toUserId": self.uid,
            "content": "offline synthetic row", "type": "TEXT", "sequence": 123,
            "timestamp": int(self.now.timestamp() * 1000),
        }])

    def sync(self):
        return jobs.sync_account_history(str(self.owner), str(self.account))

    def cursor(self, db):
        return db.scalar(select(SyncCursor).where(
            SyncCursor.owner_user_id == self.owner, SyncCursor.stream == "chat-history",
        ))

    def claim_history(self):
        return jobs._claim_due_history(
            now=self.now, active_seconds=300, inactive_seconds=3600, limit=20,
        )

    def test_history_filters_due_accounts_before_limiting_to_a_batch(self):
        with self.scope() as db:
            ids = [uuid.uuid4() for _ in range(500)]
            db.add_all(User(id=owner, status="active", profile={}) for owner in ids)
            db.flush()
            db.add_all(ExternalAccount(
                user_id=owner, provider="beibeiwu", upstream_uid=str(index),
                phone_hmac=uuid.uuid4().hex, login_account_encrypted={}, sync_enabled=True,
                last_sync_at=self.now - timedelta(minutes=10),
            ) for index, owner in enumerate(ids))
            account = db.get(ExternalAccount, self.account)
            account.last_sync_at = self.now - timedelta(minutes=6)
            db.add(WebSession(
                user_id=self.owner, external_account_id=self.account, sid_hash=uuid.uuid4().hex,
                last_seen_at=self.now, idle_expires_at=self.now + timedelta(hours=1),
                absolute_expires_at=self.now + timedelta(days=1),
            ))
        claim, = self.claim_history()
        self.assertEqual(claim[:2], (self.owner, self.account))
        self.now += timedelta(minutes=1)
        self.assertEqual(self.claim_history(), [])

    def test_history_claim_is_consumed_once_and_released_with_its_checkpoint(self):
        claim, = self.claim_history()
        self.assertEqual(self.claim_history(), [])
        with self.scope() as db:
            row = self.cursor(db)
            self.assertEqual(row.history_lease_id, claim[2])
            self.assertIsNone(row.last_attempted_at)
            self.assertIsNone(row.last_succeeded_at)
        args = tuple(map(str, claim))
        actual = jobs._sync_history

        def while_running(*params, **kwargs):
            self.assertTrue(jobs.sync_account_history(*args)["ignored"])
            jobs._release_history_lease(self.owner, claim[2])  # enqueue ACK was lost
            self.assertEqual(self.claim_history(), [])
            return actual(*params, **kwargs)

        with patch.object(jobs, "_sync_history", side_effect=while_running):
            self.assertTrue(jobs.sync_account_history(*args)["ok"])
        self.assertTrue(jobs.sync_account_history(*args)["ignored"])
        with self.scope() as db:
            row = self.cursor(db)
            self.assertIsNone(row.history_lease_id)
            self.assertIsNone(row.history_lease_until)
            self.assertEqual(row.last_succeeded_at, self.now)
        self.assertEqual(self.claim_history(), [])
        self.remote.assert_called_once()

    def test_history_lost_job_recovers_without_letting_a_stale_worker_complete(self):
        first, = self.claim_history()
        self.now += timedelta(minutes=16)
        second, = self.claim_history()
        self.assertNotEqual(first[2], second[2])
        self.assertTrue(jobs.sync_account_history(*map(str, first))["ignored"])
        jobs._save_sync_result(
            owner_user_id=self.owner, external_account_id=self.account,
            active_seconds=300, inactive_seconds=3600, succeeded=True, lease_id=first[2],
        )
        jobs._release_history_lease(self.owner, first[2])
        with self.scope() as db:
            row = self.cursor(db)
            self.assertEqual(row.history_lease_id, second[2])
            self.assertIsNone(row.last_succeeded_at)
            self.assertIsNone(db.get(ExternalAccount, self.account).last_sync_at)
        self.remote.assert_not_called()
        jobs._release_history_lease(self.owner, second[2])  # failure before queue acceptance
        third, = self.claim_history()
        self.assertNotEqual(third[2], second[2])

    def test_display_snapshot_cas_preserves_clears_and_rejects_a_late_reader(self):
        service = persistence.RuntimePersistence.__new__(persistence.RuntimePersistence)
        identity = persistence.UserIdentity(self.owner, self.account, self.uid)
        rev, display = service._save_display(identity, 0, {
            "nickname": "已更新", "region": "浙江-杭州", "portrait": "/images/1.jpg", "svip": "2100000000",
            "token": "excluded", "raw_user": "excluded",
        })
        self.assertEqual((display["nickname"], display["region"]), ("已更新", "浙江-杭州"))
        self.assertGreater(rev, 0)
        next_rev, latest = service._save_display(identity, rev, {"portrait": "", "svip": "0"})
        self.assertGreater(next_rev, rev)
        self.assertEqual((latest["portrait"], latest["svip"]), ("", "0"))
        self.assertIsNone(service._save_display(identity, rev, {"nickname": "过期", "portrait": "/old.jpg"}))
        with self.scope() as db:
            account, user = db.get(ExternalAccount, self.account), db.get(User, self.owner)
            self.assertNotIn("excluded", str((account.device_data, user.profile)))
            self.assertEqual(service._display_snapshot(user, account), (next_rev, latest))

    def test_pending_provider_writes_survive_session_and_worker_changes(self):
        from bbw_prod.models import ProviderWriteReceipt
        from bbw_web.write_journal import ProviderJournal

        first = ProviderJournal(self.account, self.cipher)
        other = ProviderJournal(self.account, self.cipher)
        request = uuid.uuid4()
        with patch.object(database, "session_scope", self.scope):
            self.assertTrue(first.reserve(request, "withdrawal"))
            self.assertTrue(other.pending_withdrawal())
            self.assertFalse(other.reserve(uuid.uuid4(), "withdrawal"))
            self.assertFalse(other.reserve(request, "withdrawal"))
            self.assertTrue(first.complete(request, "withdrawal", "accepted"))
            self.assertFalse(first.complete(request, "withdrawal", "rejected"))
            self.assertFalse(other.pending_withdrawal())
            self.assertFalse(other.reserve(request, "withdrawal"))
            media = uuid.uuid4()
            self.assertTrue(other.reserve(media, "moment", ("photos/private.jpg",)))
            with self.scope() as db:
                rows = db.scalars(select(ProviderWriteReceipt).filter_by(external_account_id=self.account)).all()
                self.assertEqual(len(rows), 2)
                blob = next(r for r in rows if r.kind == "moment").objects_encrypted
                self.assertNotIn("private.jpg", str(blob))
                decrypted = self.cipher.decrypt_json(blob, purpose="provider-write.objects",
                                                     context=f"{self.account}:{media}")
                self.assertEqual(decrypted, {"keys": ["photos/private.jpg"]})
            self.assertTrue(other.complete(media, "moment", "accepted"))
            self.assertFalse(other.complete(media, "moment", "accepted"))

    def test_system_page_alone_cannot_create_chats_or_write_a_success_checkpoint(self):
        self.remote.return_value = httpx.Response(200, json=[{
            "messageId": self.message_id, "fromUserId": 0, "toUserId": self.uid,
            "content": "offline synthetic notice", "type": "SYSTEM",
            "timestamp": int(self.now.timestamp() * 1000),
        }])
        result = self.sync()
        self.assertEqual((result["history_state"], result["history_reason"]), ("idle", "jd_system_only"))
        with self.scope() as db:
            cursor = self.cursor(db)
            snapshot = json.loads(cursor.cursor)
            self.assertEqual(snapshot["jd_system_pages"], 1)
            self.assertNotIn("jd_denied", snapshot)
            self.assertEqual(snapshot["peer_watermarks"], {})
            self.assertIsNone(cursor.last_succeeded_at)
            self.assertIsNone(cursor.watermark_at)
            self.assertIsNone(db.scalar(select(Message).where(Message.owner_user_id == self.owner)))
            self.assertIsNone(db.scalar(select(Conversation).where(Conversation.owner_user_id == self.owner)))

    def test_rejected_mixed_notices_leave_other_authorized_history_available(self):
        other = str(int(self.peer) + 1)
        sender = str(int(self.peer) + 2)
        base = dict(toUserId=self.uid, timestamp=int(self.now.timestamp() * 1000))
        self.remote.return_value = httpx.Response(200, json=[
            dict(base, fromUserId=0, type="SYSTEM", messageId="notice-a"),
            dict(base, fromUserId=sender, type="OFFENSE_REVIEW", messageId="notice-b"),
        ])
        first = self.sync()
        self.assertEqual(first["history_reason"], "jd_notice_quarantined")
        self.assertNotIn("jd_notice_holds", first)
        with self.scope() as db:
            cursor = self.cursor(db)
            checkpoint = json.loads(cursor.cursor)
            hold = checkpoint["jd_notice_holds"]
            self.assertEqual(len(hold), 1)
            self.assertNotIn("jd_denied", checkpoint)
            self.assertEqual(checkpoint["peer_watermarks"], {})
            self.assertIsNone(cursor.watermark_at)
            self.assertIsNone(cursor.last_succeeded_at)
            self.assertIsNone(db.scalar(select(Message).where(Message.owner_user_id == self.owner)))
            self.assertIsNone(db.scalar(select(Conversation).where(Conversation.owner_user_id == self.owner)))
            db.add(Relationship(
                owner_user_id=self.owner, subject_upstream_uid=other,
                provider="web-policy", kind="message_peer", status="active",
            ))
        self.now += timedelta(minutes=5)
        self.remote.reset_mock()
        self.remote.return_value = httpx.Response(200, json=[
            dict(base, fromUserId=other, type="TEXT", messageId=self.message_id, content="fixture"),
        ])
        result = self.sync()
        self.assertEqual((result["jd_notice_skipped"], result["messages_created"]), (1, 1))
        self.remote.assert_called_once()
        self.assertEqual(self.remote.call_args.kwargs["params"]["partnerId"], int(other))
        with self.scope() as db:
            checkpoint = json.loads(self.cursor(db).cursor)
            self.assertEqual(hold, checkpoint["jd_notice_holds"])
            self.assertEqual(set(checkpoint["peer_watermarks"]), {other})
            self.assertEqual(db.scalar(select(func.count()).select_from(Message).where(
                Message.owner_user_id == self.owner)), 1)

    def test_policy_recovery_only_wakes_the_blocked_owner_after_both_snapshots(self):
        later = self.now + timedelta(hours=2)
        identity = persistence.UserIdentity(self.owner, self.account, self.uid)
        service = persistence.RuntimePersistence.__new__(persistence.RuntimePersistence)
        with self.scope() as db:
            for row in db.scalars(select(SyncCursor).where(SyncCursor.owner_user_id == self.owner)):
                db.delete(row)
            db.add(SyncCursor(
                owner_user_id=self.owner, source=jobs.SYNC_SOURCE, stream=jobs.SYNC_STREAM,
                next_sync_at=later, last_error="jd_policy_not_ready",
            ))

        def refresh(kind):
            service.replace_social_message_relationships(
                identity=identity, peers=[], kind=kind,
                source_path=persistence.MESSAGE_BLOCK_SNAPSHOT_PATHS[kind],
            )
        refresh("blacklist")
        with self.scope() as db:
            self.assertEqual(self.cursor(db).next_sync_at, later)
        refresh("blacklisted_by")
        with self.scope() as db:
            cursor = self.cursor(db)
            self.assertLess(cursor.next_sync_at, later)
            self.assertIsNone(cursor.last_succeeded_at)
            cursor.next_sync_at = later
            cursor.last_error = "jd_invalid_cooldown"
        refresh("blacklist")
        with self.scope() as db:
            self.assertEqual(self.cursor(db).next_sync_at, later)
        self.remote.assert_not_called()

    def test_full_block_snapshots_apply_each_direction_without_trusting_malformed_rows(self):
        from bbw_web.bff_server import Handler

        identity = persistence.UserIdentity(self.owner, self.account, self.uid)
        service = persistence.RuntimePersistence.__new__(persistence.RuntimePersistence)
        user = SimpleNamespace(app=SimpleNamespace(session=SimpleNamespace(uid=self.uid)))

        def store(kind, rows):
            path = persistence.MESSAGE_BLOCK_SNAPSHOT_PATHS[kind]
            attr = "blocked_message_peers" if kind == "blacklist" else "blocked_by_message_peers"
            harness = SimpleNamespace(
                _request_message_block_snapshot_recorder=lambda source, peers: (
                    service.replace_social_message_relationships(
                        identity=identity, peers=peers, kind=kind, source_path=source,
                        deactivate_missing=True,
                    )
                ),
            )
            result = ApiResult(True, 200, json.dumps(rows), data=rows)
            return Handler._store_message_block_snapshot(
                harness, user, path=path, result=result, peer_attribute=attr,
                timestamp_attribute=attr + "_snapshot_at",
            )[0]

        for kind, sender, target in (("blacklist", self.uid, self.peer),
                                     ("blacklisted_by", self.peer, self.uid)):
            self.assertTrue(store(kind, [{"myid": sender, "yourid": target, "id": "91"}]))
            self.assertFalse(store(kind, [{"myid": target, "yourid": sender, "id": "91"}]))
            self.assertFalse(store(kind, {"items": [], "has_more": True}))
            self.assertEqual(service.trusted_message_block_snapshot(identity)[kind], [self.peer])
            self.assertFalse(service.can_message_peer(identity, self.peer))
            self.assertEqual(self.sync()["jd_requests"], 0)
            self.remote.assert_not_called()
            self.assertTrue(store(kind, []))
            self.assertTrue(service.can_message_peer(identity, self.peer))
            self.assertEqual(service.trusted_message_block_snapshot(identity)[kind], [])
        self.assertEqual(self.sync()["messages_created"], 1)
        self.remote.assert_called_once()

    def test_delayed_block_list_and_action_events_never_overwrite_live_policy(self):
        identity = persistence.UserIdentity(self.owner, self.account, self.uid)
        service = persistence.RuntimePersistence.__new__(persistence.RuntimePersistence)
        own = "/api/social/blacklist"

        def action(active):
            path = own + ("-add" if active else "-del")
            request = {"myid": self.uid, "yourid": self.peer}
            service.remember_message_policy_response(
                identity=identity, method="POST", path=path, request_data=request,
                response_data={"ok": True}, status=200,
            )
            return {"method": "POST", "path": path, "status": 200,
                    "request": request, "response": {"ok": True}}

        added = action(True)
        removed = action(False)
        self.assertTrue(service.can_message_peer(identity, self.peer))
        # A previous GET or delayed audit of the old add arrives after the unblock.
        jobs.ingest_social_snapshot(
            str(self.owner), str(self.account), own, {}, {"ok": True, "items": [{"id": self.peer}]},
        )
        self.assertTrue(service.can_message_peer(identity, self.peer))
        jobs.record_product_event(str(self.owner), added)
        self.assertTrue(service.can_message_peer(identity, self.peer))
        action(True)
        # An older removal must not override a newer successful block.
        jobs.record_product_events_batch(str(self.owner), [removed])
        self.assertFalse(service.can_message_peer(identity, self.peer))
        self.assertEqual(service.trusted_message_block_snapshot(identity)["blacklist"], [self.peer])
        self.assertEqual(self.sync()["jd_requests"], 0)
        self.remote.assert_not_called()
        with self.scope() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(ActivityEvent).where(
                ActivityEvent.owner_user_id == self.owner,
                ActivityEvent.event_type.in_(("api.api.social.blacklist-add", "api.api.social.blacklist-del")),
            )), 2)

    def test_invalid_checkpoint_yields_after_expiry_without_archiving_or_advancing_bad_peer(self):
        other = str(int(self.peer) + 1)
        with self.scope() as db:
            db.add(Relationship(
                owner_user_id=self.owner, subject_upstream_uid=other, provider="web-policy",
                kind="message_peer", status="active", updated_at=self.now + timedelta(seconds=5),
            ))
        good = self.remote.return_value
        self.remote.return_value = httpx.Response(200, json=[
            {"messageId": "notice", "fromUserId": 0, "toUserId": self.uid, "type": "SYSTEM"},
            {"messageId": "malformed", "fromUserId": "invalid", "toUserId": self.uid},
        ])
        rejected = self.sync()
        self.assertEqual((rejected["jd_validation"], rejected["jd_requests"]), ("mixed_participants", 1))
        self.now += timedelta(seconds=3599)
        self.assertEqual(self.sync()["history_reason"], "jd_invalid_cooldown")
        self.remote.assert_called_once()
        self.remote.return_value = good
        self.now += timedelta(seconds=1)
        resumed = self.sync()
        self.assertTrue(resumed["jd_rotation_resumed"])
        self.assertEqual((resumed["jd_requests"], resumed["messages_created"]), (1, 1))
        with self.scope() as db:
            state = json.loads(self.cursor(db).cursor)
            self.assertNotIn("jd_denied", state)
            self.assertEqual(set(state["peer_watermarks"]), {self.peer})
            self.assertEqual(db.scalar(select(func.count()).select_from(Message).where(
                Message.owner_user_id == self.owner,
            )), 1)
            self.assertEqual(db.scalar(select(Conversation.peer_upstream_uid).where(
                Conversation.owner_user_id == self.owner,
            )), self.peer)

    def test_visitor_snapshot_keeps_event_clock_and_deduplicates_presence_not_visits(self):
        def ingest(stamp, direction="seen_me", online="1"):
            return jobs.ingest_social_snapshot(
                str(self.owner), str(self.account), "/api/social/visitors", {"type": direction},
                {"items": [{"id": self.peer, "custom_time": str(stamp), "online": online}]},
            )
        old = self.now - timedelta(hours=7)
        second = int(old.timestamp())
        self.assertEqual(ingest(second)["events"], 1)
        self.assertEqual(ingest(second * 1000, online="0")["events"], 0)
        self.assertEqual(ingest(second + 10)["events"], 1)
        self.assertEqual(ingest(second, online="0")["events"], 0)
        self.assertEqual(ingest("not-a-time")["events"], 0)
        self.assertEqual(ingest(second, "seen_by_me")["events"], 1)
        with self.scope() as db:
            visits = list(db.scalars(select(ActivityEvent).where(ActivityEvent.owner_user_id == self.owner)))
            self.assertEqual(len(visits), 3)
            self.assertCountEqual([v.occurred_at for v in visits], [old, old, old + timedelta(seconds=10)])
            self.assertEqual(sum(v.event_type == "social.visit.sent" for v in visits), 1)
            relation = db.scalar(select(Relationship).where(
                Relationship.owner_user_id == self.owner, Relationship.kind == "visitor",
            ))
            self.assertEqual(datetime.fromisoformat(relation.extra_data["last_seen_at"]), old + timedelta(seconds=10))

    def test_visit_retention_filters_old_imports_and_protects_recent_profiles(self):
        from bbw_web import admin_api, visitor_archive

        now = self.now
        boundary = now - timedelta(days=180)

        def ingest(direction, stamp, at):
            with self.scope() as db:
                return visitor_archive.archive_visitors(
                    db, db.get(ExternalAccount, self.account), jobs.SYNC_SOURCE, direction,
                    [(self.peer, {"visit_time": int(stamp.timestamp()), "nickname": "fixture"})], at,
                )

        for direction in ("seen_me", "seen_by_me"):
            self.assertEqual(ingest(direction, boundary, now)["relationships"], 0)
            self.assertEqual(ingest(direction, boundary, boundary)["events"], 1)
            self.assertEqual(ingest(direction, boundary - timedelta(days=1), now)["events"], 0)
        recent = boundary + timedelta(days=1)
        self.assertEqual(ingest("seen_me", recent, now)["events"], 1)
        with self.scope() as db:
            for event_type in ("social.profile.visit.incoming", "social.profile.visit.outgoing"):
                db.add(ActivityEvent(
                    owner_user_id=self.owner, provider="web-local", event_type=event_type, occurred_at=boundary,
                ))
            db.add(ActivityEvent(
                owner_user_id=self.owner, provider=jobs.SYNC_SOURCE, event_type="social.visit.sent",
                upstream_event_id="snapshot:before-upgrade", occurred_at=now, visit_observed_at=boundary,
            ))
            db.add(ActivityEvent(
                owner_user_id=self.owner, provider="different", event_type="social.visit.sent", occurred_at=boundary,
            ))
            db.add(Relationship(
                owner_user_id=self.owner, provider=jobs.SYNC_SOURCE, kind="blacklist",
                subject_upstream_uid=self.peer, started_at=boundary, updated_at=boundary,
            ))

        with (
            patch.object(admin_api, "session_scope", self.scope),
            patch.object(admin_api, "utcnow", return_value=now),
            patch.object(admin_api, "_record_read"), patch.object(admin_api, "_audit_service"),
        ):
            page = admin_api.list_user_activities(
                self.owner, Mock(), page=1, limit=50, event_type="", context=Mock(),
            )
            self.assertEqual(page["total"], 2)
            relationships = admin_api.list_user_relationships(
                self.owner, Mock(), page=1, limit=50, kind="profile_view", state="", context=Mock(),
            )
            self.assertEqual(relationships["total"], 0)
        with self.scope() as db:
            self.assertEqual(visitor_archive.purge_visits(db, now=now), (5, 1))
        with self.scope() as db:
            self.assertEqual(visitor_archive.purge_visits(db, now=now), (0, 0))
            kinds = db.scalars(select(Relationship.kind).where(Relationship.owner_user_id == self.owner)).all()
            self.assertCountEqual(kinds, ["visitor", "blacklist", "message_peer"])
        self.assertEqual(ingest("seen_by_me", boundary, now)["events"], 0)

    def test_visitor_projection_uses_the_newest_clock_even_for_legacy_metadata(self):
        from bbw_web import visitor_archive

        now = self.now
        old = now - timedelta(days=1)
        with self.scope() as db:
            db.add(Relationship(
                owner_user_id=self.owner, provider=jobs.SYNC_SOURCE, kind="profile_view",
                subject_upstream_uid=self.peer, visit_observed_at=now,
                extra_data={"visit_ms": "broken", "last_event_at": now.isoformat()},
            ))
        with self.scope() as db:
            account = db.get(ExternalAccount, self.account)
            for stamp in (None, int(old.timestamp())):
                result = visitor_archive.archive_visitors(
                    db, account, jobs.SYNC_SOURCE, "seen_by_me", [(self.peer, {"visit_time": stamp})], now,
                )
                self.assertEqual(result["relationships"], 0)
            event = ActivityEvent(owner_user_id=self.owner, provider=jobs.SYNC_SOURCE,
                                  event_type="api.api.social.visit", occurred_at=old)
            self.assertIsNone(visitor_archive.record_outgoing_visit(db, event=event, peer=self.peer, now=now))
            event.occurred_at = now + timedelta(seconds=1)
            self.assertIsNotNone(visitor_archive.record_outgoing_visit(
                db, event=event, peer=self.peer, now=event.occurred_at,
            ))
        with self.scope() as db:
            profile = db.scalar(select(Relationship).where(
                Relationship.owner_user_id == self.owner, Relationship.kind == "profile_view",
            ))
            self.assertEqual(profile.visit_observed_at, now + timedelta(seconds=1))

    def test_legacy_visitor_is_not_recreated_after_the_key_change(self):
        old = self.now - timedelta(hours=1)
        stamp = str(int(old.timestamp()))
        with self.scope() as db:
            db.add(ActivityEvent(
                owner_user_id=self.owner, provider=jobs.SYNC_SOURCE, upstream_event_id="snapshot:oldkey",
                actor_upstream_uid=self.peer, subject_upstream_uid=self.uid, occurred_at=self.now,
                event_type="social.visit.received", details={"profile": {"custom_time": stamp, "online": 1}},
            ))
        result = jobs.ingest_social_snapshot(
            str(self.owner), str(self.account), "/api/social/visitors", {"type": "seen_me"},
            {"items": [{"id": self.peer, "custom_time": stamp, "online": 0}]},
        )
        self.assertEqual(result["events"], 0)
        with self.scope() as db:
            visits = list(db.scalars(select(ActivityEvent).where(ActivityEvent.owner_user_id == self.owner)))
            self.assertEqual(len(visits), 1)
            self.assertEqual(visits[0].upstream_event_id, "snapshot:oldkey")
            self.assertEqual(visits[0].occurred_at, self.now)

    def test_login_web_restore_and_scheduled_read_share_one_trusted_chat_session(self):
        secret = os.urandom(32)
        phone = "13800000000"
        with self.scope() as db:
            db.get(ExternalAccount, self.account).phone_hmac = phone_lookup_hmac(phone, secret)

        provider = LegacyBanghuaProvider()
        runtime = provider.create_runtime()
        self.addCleanup(close_web_runtime, runtime.app, runtime.native)
        web_user = WebUser("fixture", runtime.app, runtime.native)
        chat = "synthetic-" + uuid.uuid4().hex
        runtime.app.auth._apply_login_result(ApiResult(True, 200, "", {"json_obj": {
            "id": self.uid, "token": self.fixture_token, "user_token": chat, "nickname": "test",
        }}))
        bridge = persistence.RuntimePersistence.__new__(persistence.RuntimePersistence)
        bridge.cipher, bridge.phone_hmac_key = self.cipher, secret
        bridge.settings = SimpleNamespace(invite_required=False)
        bridge.redis, bridge.session_hmac_key = Mock(), os.urandom(32)
        bridge.runtime_provider, bridge.dependency_status = provider, Mock()
        with patch.object(persistence, "UserSessionService") as sessions:
            identity = bridge.complete_login(
                web_user=web_user, phone=phone, invite_code=None, password="",
                login_context=None, old_sid=None, client_ip="", user_agent="fixture",
                clear_login_failures=False,
            )
            self.assertEqual(identity.external_account_id, self.account)
            sessions.return_value.recover.return_value = SimpleNamespace(
                user_id=self.owner, external_account_id=self.account, auth_source="provider",
                created_at=self.now, last_seen_at=self.now,
            )
            restored = bridge.restore_web_user("fixture")
        self.assertIsNotNone(restored)
        self.addCleanup(close_web_runtime, restored.app, restored.native)
        agent = bridge.restore_agent_web_user(self.owner, self.account, expected_upstream_uid=self.uid)
        self.assertIsNotNone(agent)
        self.addCleanup(close_web_runtime, agent.app, agent.native)
        self.assertIsNone(agent.app.client.reauth_callback)
        self.assertIsNone(bridge.restore_agent_web_user(
            self.owner, self.account, expected_upstream_uid=self.peer,
        ))
        for active in (web_user, restored, agent):
            self.assertEqual(active.app.session.token, self.fixture_token)
            self.assertEqual(active.native.jd_chat._access_token(), chat)
            self.assertNotIn(chat, json.dumps(active.app.session.raw_user))
        with self.scope() as db:
            self.assertNotIn(chat, json.dumps(db.get(User, self.owner).profile))
        self.remote.assert_not_called()
        result = self.sync()
        self.assertEqual(result["history_state"], "synced")
        self.remote.assert_called_once()
        self.assertEqual(self.remote.call_args.kwargs["headers"]["Authorization"], f"Bearer {chat}")
        self.assertNotIn(chat, json.dumps(result))

    def seed_legacy(self, **overrides):
        value = "synthetic-" + uuid.uuid4().hex
        profile = {"id": self.uid, "user_token": value, "nested": {"keep": "ok"}, **overrides}
        with self.scope() as db:
            user = db.get(User, self.owner)
            user.profile = profile
            db.get(ExternalAccount, self.account).last_authenticated_at = self.now
        return value

    def test_one_time_migration_changes_only_the_chat_binding_and_replays_idempotently(self):
        value = self.seed_legacy()
        signed_in_at = self.now
        with self.scope() as db:
            self.assertEqual(migration.preview(db), {"eligible": 1, "untouched": 0})
            account = db.get(ExternalAccount, self.account)
            self.assertIsNone(account.jd_chat_token_encrypted)
            original = account.token_encrypted
            self.assertIn("user_token", db.get(User, self.owner).profile)
        accepted = self.remote.return_value
        self.remote.side_effect = lambda *a, **kw: (
            accepted if kw["headers"]["Authorization"] == f"Bearer {value}"
            else httpx.Response(401, json={})
        )
        self.assertEqual(self.sync()["history_reason"], "jd_access_denied")
        self.now += timedelta(minutes=5)
        self.assertEqual(self.sync()["history_reason"], "jd_access_cooldown")
        self.remote.assert_called_once()
        with self.scope() as db:
            self.assertEqual(migration.migrate(db, self.cipher, expected_count=1), 1)
        with self.scope() as db:
            self.assertEqual(migration.preview(db), {"eligible": 0, "untouched": 0})
            self.assertEqual(migration.migrate(db, self.cipher, expected_count=0), 0)
            self.assertEqual(db.get(User, self.owner).profile, {"id": self.uid, "nested": {"keep": "ok"}})
            account = db.get(ExternalAccount, self.account)
            self.assertEqual(account.token_encrypted, original)
            self.assertIsNone(account.password_encrypted)
            self.assertEqual(account.last_authenticated_at, signed_in_at)
            self.assertNotIn(value, json.dumps(account.jd_chat_token_encrypted))
        self.now += timedelta(minutes=5)
        result = self.sync()
        self.assertEqual((result["history_state"], result["messages_created"]), ("synced", 1))
        self.assertEqual(self.remote.call_count, 2)
        with self.scope() as db:
            self.assertNotIn(value, self.cursor(db).cursor)
            self.assertEqual(self.cursor(db).last_succeeded_at, self.now)

    def test_migration_rejects_unverified_ambiguous_or_occupied_bindings(self):
        for override in (
            {"id": self.peer}, {"id": None}, {"user_token": None}, {"user_token": "[REDACTED]"},
            {"user_token": "wrong format"}, {"accessToken": "ambiguous"}, {"userToken": "ambiguous"},
        ):
            self.seed_legacy(**override)
            with self.scope() as db:
                self.assertEqual(migration.preview(db), {"eligible": 0, "untouched": 1})
                self.assertEqual(migration.migrate(db, self.cipher, expected_count=0), 0)
                self.assertIn("user_token", db.get(User, self.owner).profile)
        self.seed_legacy()
        for field, value in (
            ("sync_enabled", False), ("last_authenticated_at", None),
            ("provider", "other"), ("token_expires_at", self.now - timedelta(hours=1)),
            ("token_encrypted", None), ("jd_chat_token_encrypted", {"occupied": True}),
        ):
            with self.scope() as db:
                account = db.get(ExternalAccount, self.account)
                old = getattr(account, field)
                setattr(account, field, value)
                db.flush()
                self.assertEqual(migration.preview(db)["eligible"], 0)
                setattr(account, field, old)

    def test_migration_rolls_back_on_count_or_verification_failure(self):
        value = self.seed_legacy()
        with self.assertRaises(ValueError), self.scope() as db:
            migration.migrate(db, self.cipher, expected_count=8)
        with self.assertRaises(RuntimeError), self.scope() as db:
            migration.migrate(db, self.cipher, expected_count=0)
        with self.assertRaises(RuntimeError), self.scope() as db, patch.object(
            migration, "restore_chat_session", return_value="verification-failed",
        ):
            migration.migrate(db, self.cipher, expected_count=1)
        with self.scope() as db:
            self.assertIsNone(db.get(ExternalAccount, self.account).jd_chat_token_encrypted)
            self.assertEqual(db.get(User, self.owner).profile["user_token"], value)

    def test_successful_provider_login_persists_independent_session_and_clears_on_rotation(self):
        secret = os.urandom(32)
        settings = SimpleNamespace(per_user_media_quota_bytes=123456, message_retention_days=180)
        args = dict(
            phone="13800000000", login_account="13800000000", invite_code=None,
            upstream_uid=self.peer, password="", token="general", require_invite=False,
            profile={"id": self.peer, "nickname": "synthetic", "user_token": "not-from-profile"},
        )
        with self.scope() as db:
            service = LoginAccountService(db, settings, self.cipher, secret)
            completed = service.complete_login(**args, jd_chat_token="independent")
            account = completed.external_account
            self.assertNotIn("user_token", completed.user.profile)
            self.assertEqual(migration.restore_chat_session(
                self.cipher, account.id, self.peer, account.jd_chat_token_encrypted,
            ), "independent")
        with self.scope() as db:
            service = LoginAccountService(db, settings, self.cipher, secret)
            completed = service.complete_login(**args)
            self.assertIsNone(completed.external_account.jd_chat_token_encrypted)
            self.assertNotIn("user_token", completed.user.profile)

    def test_unrelated_history_never_archives_or_moves_success_across_scheduler_ticks(self):
        # Start with a committed page so stagnation of both watermarks is observable.
        good = self.remote.return_value
        self.assertEqual(self.sync()["history_state"], "synced")
        succeeded_at = self.now
        with self.scope() as db:
            row = self.cursor(db)
            watermark = row.watermark_at
            peer_watermarks = json.loads(row.cursor)["peer_watermarks"]
        self.now += timedelta(minutes=6)
        rejected_at = self.now
        self.remote.return_value = httpx.Response(200, json=[{
            "messageId": "unrelated-id", "fromUserId": self.uid,
            "toUserId": str(int(self.peer) + 1), "partnerId": self.peer,
            "content": "unrelated text", "type": "TEXT", "timestamp": int(self.now.timestamp() * 1000),
        }])
        result = self.sync()
        self.assertEqual((result["history_reason"], result["jd_requests"]), ("jd_pair_mismatch", 1))
        self.now += timedelta(minutes=6)
        held = self.sync()
        self.assertEqual((held["history_reason"], held["jd_requests"]), ("jd_pair_cooldown", 0))
        self.assertEqual(self.remote.call_count, 2)
        with self.scope() as db:
            row = self.cursor(db)
            state = json.loads(row.cursor)
            self.assertEqual(row.last_attempted_at, self.now)
            self.assertEqual(row.last_succeeded_at, succeeded_at)
            self.assertEqual(row.watermark_at, watermark)
            self.assertEqual(state["peer_watermarks"], peer_watermarks)
            self.assertEqual(state["jd_denied"]["at"], rejected_at.isoformat())
            self.assertEqual(state["jd_denied"]["cause"], "jd_pair_mismatch")
            self.assertEqual(db.get(ExternalAccount, self.account).last_sync_at, succeeded_at)
            self.assertEqual(db.scalar(select(func.count()).select_from(Message).where(
                Message.owner_user_id == self.owner,
            )), 1)
            for value in ("unrelated-id", "unrelated text", self.fixture_token):
                self.assertNotIn(value, row.cursor)
        self.now = rejected_at + timedelta(hours=1)
        self.remote.return_value = good
        resumed = self.sync()
        self.assertEqual((resumed["history_state"], resumed["messages_existing"]), ("synced", 1))
        self.assertEqual(self.remote.call_count, 3)
        with self.scope() as db:
            self.assertNotIn("jd_denied", json.loads(self.cursor(db).cursor))

    def test_denied_session_waits_without_advancing_success_or_repeating_the_request(self):
        self.remote.return_value = httpx.Response(401, json={})
        self.assertEqual(self.sync()["history_reason"], "jd_access_denied")
        refused_at = self.now
        self.now += timedelta(minutes=6)
        held = self.sync()
        self.assertEqual((held["history_reason"], held["jd_requests"]), ("jd_access_cooldown", 0))
        self.remote.assert_called_once()
        with self.scope() as db:
            row = self.cursor(db)
            self.assertIsNone(row.last_succeeded_at)
            self.assertEqual(row.last_attempted_at, self.now)
            self.assertIsNone(db.get(ExternalAccount, self.account).last_sync_at)
            self.assertEqual(json.loads(row.cursor)["jd_denied"]["at"], refused_at.isoformat())
            self.assertNotIn(self.fixture_token, row.cursor)
        self.now = refused_at + timedelta(hours=1)
        self.remote.return_value = httpx.Response(200, json=[])
        self.assertEqual(self.sync()["history_state"], "synced")
        self.assertEqual(self.remote.call_count, 2)
        with self.scope() as db:
            self.assertNotIn("jd_denied", json.loads(self.cursor(db).cursor))
            self.assertEqual(self.cursor(db).last_succeeded_at, self.now)

    def test_real_provider_read_replay_is_idempotent_and_failures_are_not_successes(self):
        res = self.sync()
        self.assertEqual(res["history_state"], "synced", res)
        self.assertEqual(res["messages_created"], 1)
        self.remote.assert_called_once()
        args, kw = self.remote.call_args
        self.assertEqual(args[0], "GET")
        self.assertTrue(args[1].endswith("/api/messages/history"))
        self.assertEqual(kw["params"]["partnerId"], int(self.peer))
        self.assertEqual(kw["headers"]["Authorization"], f"Bearer {self.fixture_token}")
        self.now += timedelta(minutes=5)
        replay = self.sync()
        self.assertEqual((replay["messages_created"], replay["messages_existing"]), (0, 1))
        last_success = self.now
        self.now += timedelta(minutes=5)
        self.remote.return_value = httpx.Response(401, json={"message": "private failure detail"})
        rejected = self.sync()
        self.assertFalse(rejected["ok"])
        with self.scope() as db:
            row = self.cursor(db)
            self.assertEqual(row.last_succeeded_at, last_success)
            self.assertEqual(row.last_attempted_at, self.now)
            self.assertEqual(row.next_sync_at, self.now + timedelta(hours=1))
            self.assertEqual(row.last_error, "jd_access_denied")
            self.assertEqual(json.loads(row.cursor)["history_state"], "blocked")
            self.assertNotIn(self.fixture_token, row.cursor)
            self.assertNotIn("private failure", row.cursor)
            self.assertEqual(db.get(ExternalAccount, self.account).last_sync_at, last_success)
            self.assertEqual(db.scalar(select(func.count()).select_from(Message).where(
                Message.owner_user_id == self.owner,
            )), 1)
            message = db.scalar(select(Message).where(Message.owner_user_id == self.owner))
            self.assertEqual((message.direction, message.body), ("incoming", "offline synthetic row"))
            conversation = db.get(Conversation, message.conversation_id)
            self.assertEqual(conversation.peer_upstream_uid, self.peer)
        self.assertEqual(self.remote.call_count, 3)

    def test_read_before_ingestion_and_delayed_legacy_event_do_not_invent_a_position(self):
        from bbw_prod.repositories import ConversationRepository
        other = str(int(self.peer) + 1)
        with self.scope() as db:
            self.assertEqual(ConversationRepository(db).mark_peers_read(
                self.owner, [self.peer, other], observed_at=self.now,
                read_sequences={self.peer: 18, "not-confirmed": 55},
            ), 2)
        with self.scope() as db:
            rows = list(db.scalars(select(Conversation).where(Conversation.owner_user_id == self.owner)))
            self.assertEqual(len(rows), 2)
            for row in rows:
                row.unread_count = 1
                row.last_message_at = self.now + timedelta(seconds=1)
                row.extra_data = {**row.extra_data, "preview_sequence": "4096"}
        received_at = self.now
        self.now += timedelta(minutes=5)
        jobs.record_product_event(str(self.owner), {
            "path": "/api/im/read", "status": 200, "read_observed_at": received_at.isoformat(),
            "request": {"peers": [self.peer, other]}, "response": {"ok": True, "read_peers": [other]},
        })
        with self.scope() as db:
            repo = ConversationRepository(db)
            self.assertEqual(repo.read_sequence_watermarks_for_peers(
                self.owner, [self.peer, other, "not-confirmed"]
            ), {self.peer: 18})
            rows = list(db.scalars(select(Conversation).where(Conversation.owner_user_id == self.owner)))
            self.assertEqual([r.unread_count for r in rows], [1, 1])
            self.assertEqual({r.extra_data["read_through_at"] for r in rows}, {received_at.isoformat()})

    def test_newer_jd_position_beats_clock_skew_and_a_late_archive_write(self):
        for position, clock, count in ((24, 0, 0), (25, -120, 1), (24, 0, 0)):
            self.now += timedelta(seconds=1)
            stamp = int(self.now.timestamp()) + clock
            jobs.ingest_history_response(
                str(self.owner), str(self.account), "/api/im/conversations", {},
                {"ok": True, "items": [{
                    "source": "jd_chat", "provider": "jd-chat", "peer_id": self.peer,
                    "message_id": f"jd-{position}", "preview_sequence": str(position),
                    "timestamp": stamp, "preview_timestamp": stamp, "last_message": f"preview {position}",
                    "unread_count": count, "unread_observed_at": self.now.isoformat(),
                }]},
            )
        with self.scope() as db:
            row = db.scalar(select(Conversation).where(Conversation.owner_user_id == self.owner))
            self.assertEqual(row.extra_data["preview_sequence"], "25")
            self.assertEqual(row.extra_data["preview_message_id"], "jd-25")
            self.assertEqual(row.extra_data["last_message"], "preview 25")
            self.assertEqual(row.unread_count, 1)

    def test_archived_recall_survives_an_older_copy_of_the_same_message(self):
        def snapshot(position, revoked):
            return {
                "source": "jd_chat", "provider": "jd-chat", "peer_id": self.peer,
                "message_id": f"jd-{position}", "preview_sequence": str(position),
                "timestamp": self.now.isoformat(), "preview_revoked": revoked,
                "last_message": "消息已撤回" if revoked else f"preview {position}",
            }

        def ingest(items, expected):
            jobs.ingest_history_response(
                str(self.owner), str(self.account), "/api/im/conversations", {},
                {"ok": True, "items": items},
            )
            with self.scope() as db:
                row = db.scalar(select(Conversation).where(Conversation.owner_user_id == self.owner))
                self.assertEqual(row.extra_data["last_message"], expected)

        ingest([snapshot(25, True)], "消息已撤回")
        self.now += timedelta(seconds=1)
        ingest([snapshot(25, False)], "消息已撤回")
        ingest([snapshot(26, True), snapshot(26, False)], "消息已撤回")
        ingest([snapshot(27, False)], "preview 27")

    def test_delayed_read_and_worker_replay_stop_at_the_seen_message(self):
        from bbw_prod.repositories import ConversationRepository
        from bbw_web import bff_server

        # Both messages have already arrived in storage when the read of 81
        # commits. A slow sender clock puts even 82 before the receipt time.
        jobs.ingest_history_response(
            str(self.owner), str(self.account), "/api/im/messages", {"peer": self.peer},
            {"ok": True, "items": [
                {"id": str(uuid.uuid4()), "from": self.peer, "to": self.uid,
                 "provider": "jd-chat", "sequence": str(seq), "text": f"event {seq}",
                 "timestamp": int(self.now.timestamp()) - 100 + seq, "message_type": "text"}
                for seq in (81, 82)
            ]},
        )
        with self.scope() as db:
            conv = db.scalar(select(Conversation).where(Conversation.owner_user_id == self.owner))
            self.assertEqual(conv.extra_data["preview_sequence"], "82")
            conv.unread_count = 1

        def check(seen):
            with self.scope() as db:
                repo = ConversationRepository(db)
                marks = repo.read_sequence_watermarks_for_peers(self.owner, [self.peer])
                self.assertEqual(marks, {self.peer: seen})
                rows = [{"source": "jd_chat", "peer_id": self.peer, "activity_sequence": "82",
                         "unread_authoritative": True, "unread_count": 1}]
                bff_server._apply_conversation_read_watermarks(rows, {}, marks)
                self.assertEqual(rows[0]["unread_count"], int(seen < 82))
                conv = db.scalar(select(Conversation).where(Conversation.owner_user_id == self.owner))
                self.assertEqual(conv.unread_count, int(seen < 82))
                states = {m.extra_data["message_sequence"]: m.status for m in db.scalars(
                    select(Message).where(Message.owner_user_id == self.owner)
                )}
                self.assertEqual(states, {"81": "read", "82": "received" if seen < 82 else "read"})

        with self.scope() as db:
            ConversationRepository(db).mark_peers_read(
                self.owner, [self.peer], observed_at=self.now, read_sequences={self.peer: 81}
            )
        check(81)
        self.now += timedelta(minutes=2)
        for req, seen in [
            ({"peer": self.peer, "read_sequence": 81}, 81),
            ({"peers": [self.peer], "read_sequences": {self.peer: 82}}, 82),
            ({"peer": self.peer, "read_sequence": 81}, 82),
        ]:
            jobs.record_product_event(str(self.owner), {
                "path": "/api/im/read", "status": 200, "request": req,
                "response": {"ok": True, "read_peers": [self.peer]},
            })
            check(seen)

    def test_history_only_send_confirmation_is_exact_and_does_not_mutate_the_archive(self):
        from bbw_protocol.adapters.jd_chat import JdChatClient
        from bbw_web import archive_api

        keys = ["local-text-lost-response", "local-text-second-send"]
        mids = [JdChatClient.message_id_for_client(self.uid, self.peer, key) for key in keys]
        self.remote.return_value = httpx.Response(200, json=[{
            "messageId": mid, "fromUserId": self.uid, "toUserId": self.peer,
            "content": "identical synthetic text", "type": "TEXT", "sequence": 120 + i,
            "timestamp": int(self.now.timestamp() * 1000), "status": "SENT",
        } for i, mid in enumerate(mids)])
        self.assertEqual(self.sync()["messages_created"], 2)
        self.remote.reset_mock()
        stub = Mock(runtime_provider=LegacyBanghuaProvider())
        stub.require_identity.return_value = SimpleNamespace(user_id=self.owner, upstream_uid=self.uid)
        request = SimpleNamespace(
            cookies={archive_api.legacy.COOKIE_NAME: "fixture"},
            app=SimpleNamespace(state=SimpleNamespace(persistence=stub)),
        )
        with patch.object(archive_api, "session_scope", self.scope):
            for hint in ("", keys[0], keys[1], ""):
                request.headers = {"X-XBLY-Pending-Sends": hint}
                result = archive_api.archived_messages(request, peer=self.peer)
                self.assertEqual(result["count"], 2)
                self.assertEqual(
                    {item["id"]: item["client_message_id"] for item in result["items"]},
                    {mid: key if hint == key else "" for mid, key in zip(mids, keys)},
                )
        self.remote.assert_not_called()

    def test_late_archive_and_preview_expire_before_physical_cleanup(self):
        from bbw_prod.repositories import MessageRepository
        from bbw_prod.services import RetentionService
        from bbw_web.conversation_state import archived_preview

        then = self.now - timedelta(days=181)
        with self.scope() as db:
            row, new, _ = jobs._ingest_message(
                db, settings=jobs.get_settings(), user=db.get(User, self.owner),
                account=db.get(ExternalAccount, self.account),
                report={"source": "history", "message_provider": "jd-chat", "peer_uid": self.peer,
                        "direction": "incoming", "upstream_message_id": self.message_id, "text": "expired preview",
                        "message_type": "text", "sent_at": then.isoformat()},
            )
            self.assertTrue(new)
            self.assertLessEqual(row.retention_expires_at, self.now)
            conversation = db.get(Conversation, row.conversation_id)
            conversation.extra_data = {**conversation.extra_data, "read_through_sequence": "17"}
            db.flush()
            repo = MessageRepository(db)
            self.assertFalse(repo.list_for_conversation(self.owner, conversation.id))
            self.assertFalse(repo.list_around_conversation(self.owner, conversation.id, around=then))
            self.assertFalse(repo.search_for_owner(self.owner, query="expired preview")[0])
            self.assertFalse(archived_preview(conversation.extra_data, then, row)["last_message"])
            self.assertEqual(RetentionService(db, jobs.get_settings()).purge_expired_messages(at=self.now), 1)
            db.flush()
            db.refresh(conversation)
            self.assertNotIn("last_message", conversation.extra_data)
            self.assertEqual(conversation.extra_data["read_through_sequence"], "17")

    def test_control_only_recall_precedes_history_and_replay_is_pair_scoped(self):
        from bbw_prod.models import JdMessageRecall

        event = {"from": self.peer, "peer": self.peer, "message_id": self.message_id}
        empty = [{"path": "/api/im/messages", "response_data": {"ok": True, "items": []}}]
        for _ in range(2):
            jobs.ingest_history_responses_batch(
                str(self.owner), str(self.account), empty, jd_recalls=[event], expected_uid=self.uid,
            )
        with self.scope() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(JdMessageRecall)), 1)
            self.assertIsNone(db.scalar(select(Message).where(Message.owner_user_id == self.owner)))
        self.sync()
        with self.scope() as db:
            row = db.scalar(select(Message).where(Message.owner_user_id == self.owner))
            self.assertEqual((row.status, row.body), ("revoked", None))
            self.assertFalse(row.extra_data.get("quote"))
            other = str(int(self.peer) + 1)
            sibling, created, _ = jobs._ingest_message(
                db, settings=jobs.get_settings(), user=db.get(User, self.owner),
                account=db.get(ExternalAccount, self.account),
                report={"message_provider": "jd-chat", "peer_uid": other, "direction": "incoming",
                        "upstream_message_id": self.message_id, "text": "unrelated", "message_type": "text",
                        "sent_at": self.now.isoformat()},
            )
            self.assertTrue(created)
            self.assertEqual(sibling.body, "unrelated")

    def test_voice_archive_jd_key_only_obeys_prior_recall_and_direction(self):
        mid = str(uuid.uuid4())
        control = {"from": self.peer, "peer": self.peer, "message_id": mid}
        jobs.ingest_history_responses_batch(
            str(self.owner), str(self.account),
            [{"path": "/api/im/messages", "response_data": {"ok": True, "items": []}}],
            jd_recalls=[control], expected_uid=self.uid,
        )
        with self.scope() as db:
            for direction in ("incoming", "outgoing"):
                for raw in ("", "0", mid):
                    row, created, _ = jobs._ingest_message(
                        db, settings=jobs.get_settings(), user=db.get(User, self.owner),
                        account=db.get(ExternalAccount, self.account), enqueue_media_archive=False,
                        report={"source": "history", "message_provider": "jd-chat", "peer_uid": self.peer,
                                "direction": direction, "upstream_message_id": raw, "message_key": mid,
                                "message_type": "audio", "media": {"name": "fixture.wav"},
                                "sent_at": self.now.isoformat()},
                    )
                    self.assertEqual(row.upstream_message_id, mid)
                    self.assertEqual(created, not raw)
                    self.assertEqual(row.status == "revoked", direction == "incoming")
                    self.assertEqual(bool(row.extra_data.get("media_report")), direction == "outgoing")

    def _voice_batch(self, *reports):
        from bbw_web.archive_api import MessageReport

        payloads = []
        for report in reports:
            values = {
                "source": "tim_sdk", "message_type": "audio", "message_provider": "tim",
                "peer_uid": self.peer, "direction": "incoming", "message_random": "44783465",
                "sent_at": self.now.isoformat(), "idempotency_key": "fixture:" + uuid.uuid4().hex,
                "message_key": "web-message:derived", **report,
            }
            payloads.append(MessageReport.model_validate(values).browser_payload())
        result = jobs.archive_message_batch_job(str(self.owner), str(self.account), payloads)
        self.assertEqual(result["media_dispatched"], 0)
        return result

    def test_voice_archive_same_second_siblings_and_other_messages_survive_batch_replay(self):
        sdk = [{"upstream_message_id": f"14411524451535792{n}-1784548811-44783465",
                "message_sequence": str(1100 + n)} for n in range(3)]
        history = [{"upstream_message_id": f"{1100+n}_44783465_1784548811",
                    "message_sequence": str(1100 + n), "source": "history"} for n in range(3)]
        ordinary = {"message_type": "text", "text": "ordinary", "upstream_message_id": "text-sibling"}
        for direction, first, second in (("incoming", sdk, history), ("outgoing", history, sdk)):
            def send(*reports):
                return self._voice_batch(*[{**item, "direction": direction} for item in reports])

            initial = send(ordinary, *first)
            self.assertEqual(initial["created"], 4)
            ids = initial["message_ids"]
            self.assertEqual(len(set(ids)), 4)
            # The second and third recordings have the same pair as the first.
            # They must find their own exact-ID rows in either wire format.
            mirrored = send(second[2], second[1], second[0], ordinary)
            self.assertEqual(mirrored["message_ids"], ids[::-1])
            self.assertEqual(send(*first)["message_ids"], ids[1:])
            recalled = send({"upstream_message_id": "1101", "message_sequence": "1101",
                             "message_random": "", "revoked": True})
            self.assertEqual(recalled["message_ids"], [ids[2]])
            self.assertEqual(send(*second)["created"], 0)
            with self.scope() as db:
                rows = list(db.scalars(select(Message).where(
                    Message.owner_user_id == self.owner, Message.direction == direction,
                )))
                self.assertEqual(len(rows), 4)
                self.assertEqual([str(row.id) for row in rows if row.status == "revoked"], [ids[2]])
                self.assertEqual(next(row.body for row in rows if str(row.id) == ids[0]), "ordinary")

    def test_voice_archive_late_sequence_and_recall_are_order_independent(self):
        from itertools import permutations, product
        from bbw_web import archive_api

        controls = (("audio", ""), ("text", "0"), ("text", "314159"))
        for n, (order, (kind, token)) in enumerate(product(permutations(range(3)), controls)):
            seq = str(2200 + n)
            mid = f"clip-late-{n}"
            first = {"upstream_message_id": mid, "media": {"name": mid + ".wav", "duration": 7}}
            revision = {**first, "message_sequence": seq}
            recall = {"upstream_message_id": seq, "message_sequence": seq, "message_random": token,
                      "message_type": kind, "revoked": True}
            events = [first, revision, recall]
            with self.subTest(order=order, kind=kind, token=token):
                for index in order:
                    self._voice_batch(events[index])
                self._voice_batch(first, revision)
                with self.scope() as db:
                    rows = list(db.scalars(select(Message).where(
                        Message.owner_user_id == self.owner, Message.upstream_message_id.in_([mid, seq]),
                    )))
                    self.assertTrue(any(row.upstream_message_id == mid for row in rows))
                    self.assertTrue(all(row.status == "revoked" and not row.extra_data.get("media_report")
                                        and not row.body for row in rows))
                    projected = archive_api._deduplicate_archived_message_items([
                        archive_api._archived_message_item(row) for row in rows
                    ])
                    self.assertEqual(len(projected), 1)
                    self.assertTrue(projected[0]["revoked"])
                    self.assertFalse(projected[0]["media"])

    def test_voice_archive_tombstone_never_rekeys_a_same_second_sibling(self):
        from bbw_web import archive_api

        first = {"upstream_message_id": "144115244515357923-1784548811-44783465",
                 "message_sequence": "1100", "media": {"name": "first.wav"}}
        second = {"upstream_message_id": "144115244515357924-1784548811-44783465",
                  "media": {"name": "second.wav"}}
        recall = {"upstream_message_id": "1101", "message_sequence": "1101",
                  "message_random": "", "revoked": True}
        for direction, early in [("incoming", [second]), ("outgoing", [])]:
            reports = [first, *early, recall, {**second, "message_sequence": "1101"}, first, second]
            self._voice_batch(*[{**row, "direction": direction} for row in reports])
            with self.scope() as db:
                rows = list(db.scalars(select(Message).where(
                    Message.owner_user_id == self.owner, Message.direction == direction,
                )))
                items = archive_api._deduplicate_archived_message_items([
                    archive_api._archived_message_item(row) for row in rows
                ])
                self.assertEqual(len(items), 2)
                self.assertEqual({item["sequence"]: item["revoked"] for item in items},
                                 {"1100": False, "1101": True})
                self.assertEqual([row.extra_data["media_report"]["name"] for row in rows
                                  if row.status != "revoked"], ["first.wav"])

    def test_voice_archive_recalled_fallback_cannot_return_in_the_other_wire_format(self):
        from bbw_web import archive_api

        for n, order in enumerate(("012", "021", "102", "120", "201", "210")):
            stamp = str(1784548811 + n)
            seq = str(5000 + n)
            neighbour = {"upstream_message_id": f"144115244515357923-{stamp}-44783465",
                         "message_sequence": str(6000 + n), "media": {"name": "keep.wav"}}
            first = {"upstream_message_id": f"144115244515357924-{stamp}-44783465",
                     "media": {"name": "target.wav"}}
            updates = [
                {**first, "message_sequence": seq},
                {**first, "message_sequence": seq, "upstream_message_id": f"{seq}_44783465_{stamp}",
                 "source": "history"},
                {"upstream_message_id": seq, "message_sequence": seq, "message_random": "", "revoked": True},
            ]
            with self.subTest(order=order):
                peer = str(int(self.peer) + n)
                timeline = [neighbour, first, *(updates[int(i)] for i in order), first, *updates[:2]]
                self._voice_batch(*[{**item, "peer_uid": peer} for item in timeline])
                with self.scope() as db:
                    rows = list(db.scalars(select(Message).where(
                        Message.owner_user_id == self.owner, Message.sender_upstream_uid == peer,
                    )))
                    active = [r for r in rows if r.status != "revoked"]
                    self.assertEqual([r.extra_data["media_report"]["name"] for r in active], ["keep.wav"])
                    items = archive_api._deduplicate_archived_message_items([
                        archive_api._archived_message_item(row) for row in rows
                    ])
                    self.assertEqual(len(items), 2)
                    self.assertEqual([item["sequence"] for item in items if item["revoked"]], [seq])

    def test_voice_archive_unnamed_original_cannot_reappear_after_sequence_only_recall(self):
        # No time-only, media-only or random-only match. Require the complete
        # original observation before upgrading an otherwise anonymous row.
        first = {"upstream_message_id": "", "media": {"url": "https://audio.invalid/a.wav", "duration": 3}}
        second = {**first, "media": {"url": "https://audio.invalid/b.wav", "duration": 3}}
        newer = {**first, "message_sequence": "840", "upstream_message_id": "840"}
        renewed = {**newer, "media": {"url": "https://audio.invalid/a.wav?new", "duration": 3}}
        recall = {"upstream_message_id": "840", "message_sequence": "840", "revoked": True}
        with patch.object(jobs, "_dispatch_media_outboxes", return_value=0):
            result = self._voice_batch(first, second, newer, renewed, recall, first, newer)
        a, b, *revisions = result["message_ids"]
        self.assertEqual(revisions, [a] * 5)
        self.assertNotEqual(a, b)
        with self.scope() as db:
            self.assertEqual(db.get(Message, uuid.UUID(a)).status, "revoked")
            self.assertFalse(db.get(Message, uuid.UUID(b)).extra_data.get("revoked"))

    def test_voice_archive_reused_random_is_not_an_identifier_or_a_recall_target(self):
        original = {"upstream_message_id": "first", "media": {"name": "A.wav"}}
        fallback = {"upstream_message_id": "", "message_sequence": "102", "media": {"name": "B.wav"}}
        recall = {"upstream_message_id": "102", "message_sequence": "102", "revoked": True}
        result = self._voice_batch(original, fallback, recall, original, fallback)
        first, second, revoked, a, b = result["message_ids"]
        self.assertEqual((first, second, revoked), (a, b, b))
        self.assertNotEqual(a, b)
        with self.scope() as db:
            row = db.get(Message, uuid.UUID(first))
            self.assertFalse(row.extra_data["revoked"])
            self.assertEqual(row.extra_data["media_report"]["name"], "A.wav")
            self.assertEqual(db.get(Message, uuid.UUID(second)).status, "revoked")

    def test_voice_archive_zero_random_is_not_enough_to_bridge_two_formats(self):
        for n, (seq, history_seq, expected) in enumerate([
            ("771", "771", 1), ("", "772", 2), ("773", "774", 2),
        ]):
            stamp = str(1784548811 + n)
            sdk = {"upstream_message_id": f"144115244515357923-{stamp}-0",
                   "message_sequence": seq, "message_random": "0"}
            history = {"upstream_message_id": f"{history_seq}_0_{stamp}",
                       "message_sequence": history_seq, "source": "history", "message_random": "0"}
            result = self._voice_batch(sdk, history, history, sdk)
            self.assertEqual(result["created"], expected)
            self.assertEqual(result["message_ids"], result["message_ids"][::-1])

    def test_tim_alias_cannot_collapse_two_different_native_ids_in_the_same_format(self):
        from bbw_web import archive_api

        sdk = [f"14411524451535792{n}-1784548811-44783465" for n in range(3)]
        history = [f"200011000{n}_44783465_1784548811" for n in range(3)]

        def ingest(mid, direction):
            with self.scope() as db:
                row, created, _ = jobs._ingest_message(
                    db, settings=jobs.get_settings(), user=db.get(User, self.owner),
                    account=db.get(ExternalAccount, self.account),
                    report={"source": "history" if "_" in mid else "tim_sdk", "message_provider": "tim",
                            "peer_uid": self.peer, "direction": direction, "upstream_message_id": mid,
                            "message_key": mid, "text": mid, "message_type": "text", "sent_at": self.now.isoformat()},
                )
                return row.id, created

        for first, second, direction in ((sdk, history, "incoming"), (history, sdk, "outgoing")):
            with self.subTest(direction=direction):
                original, created = ingest(first[0], direction)
                self.assertTrue(created)
                self.assertEqual(ingest(second[0], direction), (original, False))
                distinct = [first[1], first[2], second[1], second[2]]
                ids = {key: ingest(key, direction)[0] for key in distinct}
                self.assertEqual(len({original, *ids.values()}), 5)
                for key in reversed(distinct):
                    self.assertEqual(ingest(key, direction), (ids[key], False))
                self.assertEqual(ingest(first[0], direction), (original, False))
                with self.scope() as db:
                    row = db.get(Message, original)
                    self.assertEqual(set(row.extra_data["raw_upstream_message_ids"]), {first[0], second[0]})
                    item = archive_api._archived_message_item(row)
                    self.assertEqual((item["tim_sdk_id"], item["tim_history_id"]), (sdk[0], history[0]))

    def test_scoped_collision_and_replay_never_move_a_message_between_channels_or_contacts(self):
        def ingest(peer, channel, mid, direction, *, recalled=False):
            with self.scope() as db:
                row, created, _ = jobs._ingest_message(
                    db, settings=jobs.get_settings(), user=db.get(User, self.owner),
                    account=db.get(ExternalAccount, self.account),
                    report={"source": "history", "message_provider": channel, "peer_uid": peer,
                            "direction": direction, "upstream_message_id": mid, "message_sequence": "99",
                            "message_random": "123", "text": channel + " " + mid, "message_type": "text",
                            "revoked": recalled, "sent_at": self.now.isoformat()},
                )
                return row.id, created

        inputs = [
            (self.peer, "tim", "native", "incoming"),
            (self.peer, "jd-chat", "native", "incoming"),
            (self.peer, "jd-chat", "other", "incoming"),
            (self.peer, "tim", "another", "incoming"),
            (str(int(self.peer) + 1), "tim", "native", "incoming"),
            (self.peer, "tim", "native", "outgoing"),
        ]
        ids = {item: ingest(*item)[0] for item in inputs}
        self.assertEqual(len(set(ids.values())), len(inputs))
        for item in reversed(inputs):
            self.assertEqual(ingest(*item), (ids[item], False))
        target = inputs[1]
        self.assertEqual(ingest(*target, recalled=True), (ids[target], False))
        with self.scope() as db:
            rows = list(db.scalars(select(Message).where(Message.owner_user_id == self.owner)))
            self.assertEqual(len(rows), len(inputs))
            self.assertEqual([m.id for m in rows if m.status == "revoked"], [ids[target]])
            for row in rows:
                self.assertEqual(row.archive_channel, row.extra_data["message_provider"])

    def test_old_tim_and_imported_jd_history_keep_both_rows_but_show_one_receipt(self):
        from bbw_web import archive_api

        when = self.now - timedelta(days=6)
        epoch = int(when.timestamp())
        tim_key = f"812345678_987654321_{epoch}"
        initial = jobs.ingest_history_response(
            str(self.owner), str(self.account), "/api/im/messages", {"peer": self.peer},
            {"ok": True, "items": [{
                "id": tim_key, "msg_key": tim_key, "sequence": "812345678",
                "message_random": "987654321", "from": self.uid, "to": self.peer,
                "text": "offline mirror", "timestamp": epoch, "message_type": "text",
                "is_peer_read": True,
            }]},
        )
        self.assertEqual(initial["messages_created"], 1)
        with self.scope() as db:
            original = db.scalar(select(Message).where(Message.owner_user_id == self.owner))
            original.created_at = when + timedelta(seconds=1)
            original_id = original.upstream_message_id

        jd_id = str(uuid.uuid4())
        self.remote.return_value = httpx.Response(200, json=[{
            "messageId": jd_id, "fromUserId": self.uid, "toUserId": self.peer,
            "content": "offline mirror", "type": "TEXT", "sequence": 1234567,
            "timestamp": epoch * 1000, "status": "SENT",
        }])
        self.assertEqual(self.sync()["messages_created"], 1)
        self.now += timedelta(minutes=5)
        replay = self.sync()
        self.assertEqual((replay["messages_created"], replay["messages_existing"]), (0, 1))

        persistence_stub = Mock()
        persistence_stub.require_identity.return_value = SimpleNamespace(
            user_id=self.owner, upstream_uid=self.uid,
        )
        request = SimpleNamespace(
            cookies={archive_api.legacy.COOKIE_NAME: "fixture"},
            app=SimpleNamespace(state=SimpleNamespace(persistence=persistence_stub)),
        )
        with patch.object(archive_api, "session_scope", self.scope):
            result = archive_api.archived_messages(request, peer=self.peer)
            search = archive_api.archived_message_search(
                request, q="offline mirror", peer=self.peer, kind="all", search_date="", limit=20,
            )
            for page in (result, search):
                item, = page["items"]
                self.assertEqual(item["id"], jd_id)
                self.assertEqual(item["sequence"], "1234567")
                self.assertEqual(item["status"], "read")
                self.assertTrue(item["is_peer_read"])
        with self.scope() as db:
            records = dict(db.execute(select(Message.upstream_message_id, Message.status).where(
                Message.owner_user_id == self.owner,
            )).all())
            self.assertEqual(records, {original_id: "read", jd_id: "sent"})

    def test_block_override_or_missing_snapshot_never_fetches_a_message(self):
        with self.scope() as db:
            db.add(Relationship(
                owner_user_id=self.owner, subject_upstream_uid=self.peer,
                provider="web-local", kind="blacklist", status="active",
            ))
        res = self.sync()
        self.assertEqual(res["history_state"], "idle", res)
        with self.scope() as db:
            self.assertIsNone(self.cursor(db).last_succeeded_at)
            db.delete(db.scalar(select(SyncCursor).where(
                SyncCursor.owner_user_id == self.owner,
                SyncCursor.stream == "message-block-snapshot:blacklist",
            )))
        self.now += timedelta(minutes=5)
        res = self.sync()
        self.assertEqual(res["history_reason"], "jd_policy_not_ready")
        self.remote.assert_not_called()
        with self.scope() as db:
            self.assertIsNone(self.cursor(db).last_succeeded_at)
            self.assertIsNone(db.get(ExternalAccount, self.account).last_sync_at)
            self.assertIsNone(db.scalar(select(Message.id).where(Message.owner_user_id == self.owner)))
            self.assertIsNone(db.scalar(select(Conversation.id).where(Conversation.owner_user_id == self.owner)))
