"""Only synthetic sessions; no real provider, cookies, accounts or stored secrets."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx

from bbw_prod.chat_session import clean_chat_token, encrypt_chat_session, restore_chat_session
from bbw_prod.crypto import CredentialCipher, EncryptionError
from bbw_prod.models import ExternalAccount
from bbw_prod.services import LoginAccountService, sanitize_provider_profile
from bbw_protocol.adapters.jd_chat import JdChatClient
from bbw_protocol.client import ApiResult
from bbw_protocol.modules.auth import AuthAPI
from bbw_protocol.session import Session
from bbw_web.persistence import RuntimePersistence, _redact_request
from bbw_web.providers import LegacyBanghuaProvider, ProviderSessionState
from bbw_web.store import WebUser, close_web_runtime


class ChatSessionTests(unittest.TestCase):
    def setUp(self):
        self.cipher = CredentialCipher({1: os.urandom(32)}, 1)
        self.account_id = uuid.uuid4()
        self.session = Session()
        self.auth = AuthAPI(SimpleNamespace(session=self.session, call=Mock()))
        self.chat = "fixture-chat-" + uuid.uuid4().hex
        self.general = "fixture-general-" + uuid.uuid4().hex

    def login(self, **kw):
        user = {"id": 42, "token": self.general, "nickname": "fixture", **kw}
        self.auth._apply_login_result(ApiResult(True, 200, "", {"json_obj": user}))

    def test_authenticated_login_extracts_aliases_and_does_not_serialize_chat_secret(self):
        for key in ("user_token", "accessToken", "access_token", "userToken"):
            with self.subTest(key=key):
                self.login(**{key: self.chat})
                self.assertEqual(self.session.jd_chat_token, self.chat)
                self.assertNotIn(key, self.session.raw_user)
                self.assertNotIn(self.chat, repr(self.session))
                self.assertNotIn(self.chat, json.dumps(self.session.summary()))
                self.assertNotIn(self.chat, json.dumps(self.session.device_dict()))
                self.assertEqual(self.session.token, self.general)
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "fixture.json"
            self.session.save(str(path))
            self.assertNotIn(self.chat, path.read_text("utf-8"))
            self.assertEqual(Session.load(str(path)).jd_chat_token, "")

    def test_cli_cleans_legacy_session_even_when_logout_is_interrupted(self):
        from bbw_protocol import cli

        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "sample.json"
            for response in (ApiResult(True, 200, "true"), ApiResult(False, 403, "false"), OSError("offline")):
                with self.subTest(response=response):
                    path.write_text(json.dumps({
                        "uid": "42", "token": "synthetic", "phone": "test", "password": "should-not-persist",
                        "raw_user": {"token": "synthetic"}, "device_id": "fixture-device",
                    }), encoding="utf-8")
                    s = Session.load(str(path))
                    self.assertTrue(s.logged_in)
                    self.assertFalse(s.password or s.raw_user)
                    client = SimpleNamespace(session=s, call=Mock(side_effect=[response]))
                    app = SimpleNamespace(session=s, auth=AuthAPI(client), save=s.save)
                    with patch.object(cli.BeibeiwuApp, "load", return_value=app), patch("builtins.print"):
                        code = cli.main(["--session", str(path), "logout"])
                    self.assertEqual(code, 0 if getattr(response, "ok", False) else 1)
                    self.assertFalse(s.logged_in or s.phone)
                    self.assertEqual(s.device_id, "fixture-device")
                    self.assertEqual(json.loads(path.read_text("utf-8")), s.device_dict())
                    self.assertFalse(Session.load(str(path)).logged_in)

    def test_optional_web_session_file_and_public_payload_do_not_contain_chat_secrets(self):
        self.login(user_token=self.chat)
        runtime = LegacyBanghuaProvider().create_runtime(self.session)
        self.addCleanup(close_web_runtime, runtime.app, runtime.native)
        web_user = WebUser("synthetic-sid", runtime.app, runtime.native, persist_sessions=True)
        with tempfile.TemporaryDirectory() as directory, patch("bbw_web.store.SESSIONS_DIR", Path(directory)):
            data = web_user.persist().read_text("utf-8")
            self.assertNotIn(self.chat, data)
            self.assertNotIn("jd_chat_token", data)
        self.assertNotIn(self.chat, json.dumps(web_user.public()))

    def test_same_owner_partial_refresh_differs_from_downgrade_and_account_switch(self):
        self.login(portrait="photo.jpg", vip="2100000000", rp_verify_time="1")
        self.session.update_from_user({"id": "42", "token": "new"}, authenticated=True)
        self.assertEqual((self.session.portrait, self.session.vip), ("photo.jpg", "2100000000"))
        self.assertTrue(self.session.is_realname)
        self.session.update_from_user({"id": "42", "portrait": "", "vip": 0, "rp_verify_time": "0"})
        self.assertEqual((self.session.portrait, self.session.vip), ("", "0"))
        self.assertFalse(self.session.is_realname)
        self.session.update_from_user({"id": "43", "token": "other"}, authenticated=True)
        self.assertFalse(self.session.nickname)

    def test_profile_refresh_does_not_supply_or_overwrite_a_chat_session(self):
        self.login(user_token=self.chat)
        self.session.update_from_user({"id": "42", "nickname": "new", "user_token": "profile"})
        self.assertEqual(self.session.jd_chat_token, self.chat)
        self.assertNotIn("user_token", self.session.raw_user)
        self.session.update_from_user({"id": "43", "user_token": "other"})
        self.assertEqual(self.session.jd_chat_token, "")
        self.login(user_token=self.chat)
        self.session.update_from_user({"id": "42", "token": "rotated"})
        self.assertEqual(self.session.jd_chat_token, "")

    def test_failed_login_cannot_inject_a_session_and_rotation_clears_previous_value(self):
        self.auth._apply_login_result(ApiResult(False, 403, "", {
            "id": "42", "token": self.general, "user_token": self.chat,
        }))
        self.assertFalse(self.session.logged_in)
        self.assertEqual(self.session.jd_chat_token, "")
        self.login(user_token=self.chat)
        self.login()
        self.assertEqual(self.session.jd_chat_token, "")
        self.login(user_token=self.chat)
        bound = JdChatClient(self.general, session=self.session)
        self.addCleanup(bound.close)
        self.auth.logout()
        with patch.object(httpx.Client, "request") as network:
            self.assertFalse(bound.history(peer_id="51").ok)
            network.assert_not_called()
        self.assertFalse(self.session.logged_in)
        self.assertEqual(self.session.jd_chat_token, "")

    def test_request_and_profile_redaction_cover_nested_aliases(self):
        for key in ("user_token", "USER-TOKEN", "UserToken", "jd_chat_token", "accessToken"):
            value = {"nested": [{key: self.chat, "nickname": "ok"}]}
            self.assertEqual(sanitize_provider_profile(value), {"nested": [{"nickname": "ok"}]})
            self.assertEqual(_redact_request(value)["nested"][0][key], "[REDACTED]")

    def test_invalid_or_missing_session_is_not_persisted(self):
        for value in (None, "", 7, "0", "  ", "[REDACTED]", "a b", "a\nb", "a" * 16385):
            self.assertEqual(clean_chat_token(value), "")
            self.assertIsNone(encrypt_chat_session(self.cipher, self.account_id, "42", value))
        self.assertEqual(restore_chat_session(self.cipher, self.account_id, "42", None), "")

    def test_envelope_is_bound_to_account_and_uid_not_a_public_account_attribute(self):
        sealed = encrypt_chat_session(self.cipher, self.account_id, "42", self.chat)
        self.assertEqual(restore_chat_session(self.cipher, self.account_id, "42", sealed), self.chat)
        self.assertNotIn(self.chat, json.dumps(sealed))
        self.assertNotIn("jd_chat_token_encrypted", ExternalAccount(jd_chat_token_encrypted=sealed).to_dict())
        for account, uid in ((uuid.uuid4(), "42"), (self.account_id, "43")):
            with self.assertRaises(EncryptionError):
                restore_chat_session(self.cipher, account, uid, sealed)

    def test_account_rotation_restores_the_same_session_in_web_and_jd(self):
        self.login(user_token=self.chat)
        account = ExternalAccount(
            id=self.account_id, upstream_uid="42", provider="beibeiwu", device_data={},
        )
        service = LoginAccountService(Mock(), SimpleNamespace(), self.cipher, os.urandom(32))
        kwargs = dict(
            normalized_phone="fixture", login_account="fixture", password="", password_verified=False,
            token=self.session.token, token_expires_at=None,
        )
        service._set_credentials(account, jd_chat_token=self.session.jd_chat_token, **kwargs)
        web = RuntimePersistence.__new__(RuntimePersistence)
        web.cipher = self.cipher
        user = SimpleNamespace(display_name="fixture", profile={"nickname": "ok", "user_token": "profile"})
        state = web._provider_session_state(user, account)
        self.assertNotIn(self.chat, repr(state))
        self.assertEqual(state.raw_user, {"nickname": "ok"})
        self.assertEqual(state.token, self.general)
        runtime = LegacyBanghuaProvider().create_runtime_from_state(state)
        self.addCleanup(close_web_runtime, runtime.app, runtime.native)
        with patch.object(httpx.Client, "request", return_value=httpx.Response(200, json=[])) as fetch:
            self.assertTrue(runtime.native.jd_chat.history(peer_id="51").ok)
        self.assertEqual(fetch.call_args.kwargs["headers"]["Authorization"], f"Bearer {self.chat}")
        service._set_credentials(account, **kwargs)
        self.assertIsNone(account.jd_chat_token_encrypted)
        self.assertEqual(web._provider_session_state(user, account).jd_chat_token, "")

    def test_profile_or_device_value_never_supplies_a_bearer(self):
        state = ProviderSessionState(
            uid="42", token=self.general, raw_user={"user_token": self.chat},
            device_data={"jd_chat_token": "device"},
        )
        runtime = LegacyBanghuaProvider().create_runtime_from_state(state)
        self.addCleanup(close_web_runtime, runtime.app, runtime.native)
        self.assertEqual(runtime.native.jd_chat._access_token(), self.general)
        client = JdChatClient(session=SimpleNamespace(raw_user={"accessToken": self.chat}))
        self.addCleanup(client.close)
        self.assertFalse(client._access_token())
