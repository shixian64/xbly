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
from bbw_prod.models import Conversation, ExternalAccount, Message, Relationship, SyncCursor, User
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
