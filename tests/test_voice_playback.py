"""Voice compatibility playback: only a current private archive, never a caller-supplied URL."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from bbw_web import media_api, voice_playback as playback
from bbw_web.media_archive import _sniff


VOICE = "9024eb0e-4951-45b9-a363-52913b5ea161"
BODY = {"account": "88001", "peer": "88002", "message_id": VOICE}
SOURCE = "https://oss.banghua.xin/test-not-fetched.aac"
ENDPOINT = "/api/media/voice/playback"


def silent_adts():
    return subprocess.run([
        shutil.which("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin",
        "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "3", "-c:a", "aac",
        "-b:a", "32k", "-f", "adts", "pipe:1",
    ], capture_output=True, check=True, timeout=10).stdout


class TestVoicePlayback(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        self.addCleanup(self.engine.dispose)
        identity = SimpleNamespace(user_id=uuid.uuid4(), upstream_uid="88001")
        self.storage = Mock(bucket="private")
        self.persistence = Mock()
        self.persistence.require_identity.return_value = identity
        self.persistence.rate_limit.return_value = True
        self.persistence.get_r2_storage.return_value = self.storage
        self.install_schema(identity.user_id.hex)
        self.set_audio(b"fake archive content")
        db = patch.object(playback, "session_scope", lambda: Session(self.engine))
        db.start()
        self.addCleanup(db.stop)
        app = FastAPI()
        app.state.persistence = self.persistence
        app.include_router(media_api.router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def sql(self, statement, *args):
        with self.engine.begin() as conn:
            conn.exec_driver_sql(statement, tuple(args))

    def install_schema(self, owner):
        # Exercise the actual joins, ownership and conditionals on a disposable
        # database. No production rows, credentials or remote cache are used.
        self.sql("CREATE TABLE messages (id, owner_user_id, conversation_id, provider, upstream_message_id, "
                 "metadata, message_type, status, retention_expires_at)")
        self.sql("CREATE TABLE conversations (id, owner_user_id, kind, peer_upstream_uid)")
        self.sql("CREATE TABLE media_objects (id, owner_user_id, message_id, kind, status, retention_expires_at, "
                 "deleted_at, size_bytes, sha256, source_url, created_at, r2_object_key, r2_bucket)")
        self.sql("INSERT INTO conversations VALUES ('peer', ?, 'direct', '88002')", owner)
        meta = json.dumps({"message_provider": "jd-chat", "media_report": {"url": SOURCE}})
        self.sql("INSERT INTO messages VALUES ('message', ?, 'peer', 'tim', ?, ?, 'audio', 'sent', '2099-01-01')",
                 owner, VOICE, meta)
        self.sql("INSERT INTO media_objects VALUES (?, ?, 'message', 'audio', 'available', '2099-01-01', "
                 "NULL, 1, '', ?, '2026-01-01', 'object-key', 'private')", uuid.uuid4().hex, owner, SOURCE)

    def set_audio(self, data):
        self.sql("UPDATE media_objects SET size_bytes=?, sha256=?", len(data), hashlib.sha256(data).hexdigest())
        self.storage.get_bytes.return_value = data

    def request(self, **override):
        return self.client.post(ENDPOINT, json={**BODY, **override})

    def test_authorized_copy_only(self):
        with patch.object(playback, "_compatible_mp3", return_value=b"converted") as decode:
            result = self.request()
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.content, b"converted")
        self.assertEqual(result.headers["content-type"], "audio/mpeg")
        self.assertIn("no-store", result.headers["cache-control"])
        self.storage.get_bytes.assert_called_once_with("object-key", max_bytes=len(b"fake archive content"))
        decode.assert_called_once_with(b"fake archive content")

    def test_identity_peer_message_and_storage_inputs(self):
        for field in ({"account": "88002"}, {"peer": "88003"}, {"message_id": str(uuid.uuid4())}):
            self.assertEqual(self.request(**field).status_code, 404)
        for field in ({"message_id": "other"}, {"url": SOURCE}, {"object_key": "object-key"}):
            self.assertEqual(self.request(**field).status_code, 422)
        self.persistence.rate_limit.return_value = False
        self.assertEqual(self.request().status_code, 429)
        self.persistence.require_identity.return_value = None
        self.assertEqual(self.request().status_code, 401)
        self.storage.get_bytes.assert_not_called()

    def test_stale_media_is_not_read(self):
        cases = [
            ("messages", "owner_user_id='other'"), ("conversations", "owner_user_id='other'"),
            ("media_objects", "owner_user_id='other'"), ("messages", "status='revoked'"),
            ("messages", "metadata=json_set(metadata,'$.revoked','true')"),
            ("messages", "message_type='flash'"), ("messages", "retention_expires_at='2000-01-01'"),
            ("media_objects", "deleted_at='2026-01-01'"), ("media_objects", "status='pending'"),
            ("media_objects", "size_bytes=9000000"), ("media_objects", "source_url='replaced'"),
            ("media_objects", "retention_expires_at='2000-01-01'"),
        ]
        for table, change in cases:
            with self.subTest(change=change):
                self.sql(f"CREATE TEMP TABLE saved_row AS SELECT * FROM {table}")
                self.sql(f"UPDATE {table} SET {change}")
                self.assertEqual(self.request().status_code, 404)
                self.sql(f"DELETE FROM {table}")
                self.sql(f"INSERT INTO {table} SELECT * FROM saved_row")
                self.sql("DROP TABLE saved_row")
        self.storage.get_bytes.assert_not_called()

    def test_bad_digest_storage_failure_and_revocation_in_flight(self):
        self.storage.get_bytes.return_value = b"other archive bytes!"
        self.assertEqual(self.request().status_code, 404)
        self.storage.get_bytes.side_effect = RuntimeError("private object details")
        result = self.request()
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("private object", result.text)
        self.storage.get_bytes.side_effect = None
        self.set_audio(b"fake archive content")

        def revoke(_):
            self.sql("UPDATE messages SET status='revoked'")
            return b"must not be sent"

        with patch.object(playback, "_compatible_mp3", side_effect=revoke):
            result = self.request()
        self.assertEqual(result.status_code, 404)
        self.assertNotIn("must not be sent", result.text)

    def test_reject_non_audio_before_decoder(self):
        self.set_audio(b"#EXTM3U\nnot audio")
        with patch.object(playback.subprocess, "run") as command:
            self.assertEqual(self.request().status_code, 415)
            command.assert_not_called()

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg for a real, silent ADTS sample")
    def test_adts_is_not_archived_as_mp3_and_existing_mislabelled_data_is_playable(self):
        data = silent_adts()
        self.set_audio(data)
        result = self.request()
        self.assertEqual(result.status_code, 200)
        with tempfile.TemporaryDirectory() as directory:
            clip = Path(directory) / "sample"
            clip.write_bytes(data)
            self.assertEqual(_sniff(clip), ("audio/aac", "aac"))
            clip.write_bytes(result.content)
            self.assertEqual(_sniff(clip), ("audio/mpeg", "mp3"))
        decoded = subprocess.run([
            shutil.which("ffmpeg"), "-nostdin", "-loglevel", "error", "-xerror",
            "-f", "mp3", "-i", "pipe:0", "-ar", "16000", "-ac", "1", "-f", "s16le", "pipe:1",
        ], input=result.content, capture_output=True, timeout=10, check=True)
        self.assertAlmostEqual(len(decoded.stdout) / 32000, 3, delta=0.25)
