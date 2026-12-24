"""Exercise the worker, credential boundary and archive on an isolated migrated DB."""

from __future__ import annotations

import json
import os
import unittest
import uuid
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from bbw_prod import db as database
from bbw_prod.compatibility import CompatibilityMode
from bbw_prod.crypto import CredentialCipher
from bbw_prod.models import Conversation, ExternalAccount, Message, Relationship, SyncCursor, User
from bbw_web import jobs, persistence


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
        cipher = CredentialCipher({1: key}, 1)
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
