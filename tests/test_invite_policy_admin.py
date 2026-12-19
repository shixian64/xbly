from __future__ import annotations

import importlib.util
import types
import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError
import sqlalchemy as sa

from bbw_prod.crypto import CredentialCipher
from bbw_prod.models import Base, ExternalAccount, InviteSystemSetting, User
from bbw_prod.repositories import InviteSystemSettingRepository
from bbw_prod.services import InviteInvalid, InviteService, LoginAccountService
from bbw_web import admin_api


ROOT = Path(__file__).resolve().parents[1]


class FakeInvitePolicyDB:
    def __init__(self, row: InviteSystemSetting | None = None) -> None:
        self.policy_row = row
        self.added: list[object] = []
        self.flush_count = 0

    def scalar(self, stmt: object) -> object | None:
        sql = str(stmt)
        if "invite_system_settings" in sql:
            return self.policy_row
        return None

    def add(self, obj: object) -> None:
        self.added.append(obj)
        if isinstance(obj, InviteSystemSetting):
            self.policy_row = obj

    def flush(self) -> None:
        self.flush_count += 1


class InvitePolicyAdminTests(unittest.TestCase):
    def test_migration_0030_matches_invite_system_setting_model(self) -> None:
        path = ROOT / "migrations/versions/20261219_0030_invite_system_setting.py"
        self.assertTrue(path.is_file())
        spec = importlib.util.spec_from_file_location("migration_0030", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        self.assertEqual(module.revision, "20261219_0030")
        self.assertEqual(module.down_revision, "20260818_0029")

        created_tables: dict[str, sa.Table] = {}
        created_indexes: list[str] = []
        metadata = sa.MetaData()
        sa.Table("admin_users", metadata, sa.Column("id", sa.UUID(), primary_key=True))

        class OpRecorder:
            @staticmethod
            def f(name: str) -> str:
                return name

            @staticmethod
            def create_table(name: str, *items: object) -> None:
                created_tables[name] = sa.Table(name, metadata, *items)

            @staticmethod
            def create_index(name: str, *_args: object, **_kwargs: object) -> None:
                created_indexes.append(name)

            @staticmethod
            def drop_table(name: str) -> None:
                created_tables.pop(name, None)

        with patch.object(module, "op", OpRecorder):
            module.upgrade()
            self.assertIn("invite_system_settings", created_tables)
            mig_table = created_tables["invite_system_settings"]
            orm_table = Base.metadata.tables["invite_system_settings"]
            self.assertEqual(
                set(mig_table.columns.keys()),
                set(orm_table.columns.keys()),
            )
            self.assertIn(
                "ix_invite_system_settings_updated_by_admin_id",
                created_indexes,
            )
            module.downgrade()
            self.assertNotIn("invite_system_settings", created_tables)

    def _make_login_service(
        self,
        *,
        env_invite_required: bool,
        db_row: InviteSystemSetting | None,
        existing_user: User | None = None,
        existing_account: ExternalAccount | None = None,
    ) -> tuple[LoginAccountService, FakeInvitePolicyDB]:
        cipher = CredentialCipher({1: b"c" * 32}, 1)
        phone_hmac_key = b"p" * 32
        db = FakeInvitePolicyDB(db_row)
        settings = types.SimpleNamespace(
            invite_required=env_invite_required,
            per_user_media_quota_bytes=1024 * 1024,
            message_retention_days=180,
            local_password_auth_concurrency=2,
        )
        service = LoginAccountService(db, settings, cipher, phone_hmac_key)

        class FakeAccounts:
            def get_by_phone_hmac(
                self, _digest: str, *, provider: str = "beibeiwu", for_update: bool = False
            ):
                return existing_account

            def get_by_upstream_uid(
                self, _uid: str, *, provider: str = "beibeiwu", for_update: bool = False
            ):
                return existing_account

        class FakeUsers:
            def get(self, user_id: uuid.UUID):
                if existing_user is not None and existing_user.id == user_id:
                    return existing_user
                return None

        class FakeCredentials:
            def available_for_user(self, _user_id: uuid.UUID) -> bool:
                return False

            def enroll_verified_password(self, **_kwargs: object) -> None:
                return None

        service.accounts = FakeAccounts()  # type: ignore[assignment]
        service.users = FakeUsers()  # type: ignore[assignment]
        service.user_credentials = FakeCredentials()  # type: ignore[assignment]
        return service, db

    def test_runtime_db_policy_disables_invite_requirement_even_when_env_is_true(self) -> None:
        # 1. Without DB row, falls back to env_invite_required=True
        service_default, _ = self._make_login_service(
            env_invite_required=True,
            db_row=None,
        )
        precheck_default = service_default.precheck_credentials(phone="13800138000")
        self.assertTrue(precheck_default.requires_invite)

        # 2. With DB row invite_required=False, new user bypasses invite requirement completely
        service_disabled, db = self._make_login_service(
            env_invite_required=True,
            db_row=InviteSystemSetting(id=1, invite_required=False),
        )
        precheck_disabled = service_disabled.precheck_credentials(phone="13800138000")
        self.assertFalse(precheck_disabled.requires_invite)

        # Both direct completion (require_invite=False) and in-flight pending completion (require_invite=True) succeed without invite_code
        completion = service_disabled.complete_login(
            phone="13800138000",
            invite_code=None,
            upstream_uid="u-10001",
            login_account="13800138000",
            password="secret",
            password_verified=True,
            token="tok-1",
            display_name="免邀请码新用户",
            profile={"nickname": "免邀请码新用户"},
            device_data={},
            require_invite=True,
        )
        self.assertIsNone(completion.user.invite_code_id)
        self.assertEqual(completion.user.display_name, "免邀请码新用户")
        self.assertTrue(any(isinstance(x, User) for x in db.added))
        self.assertTrue(any(isinstance(x, ExternalAccount) for x in db.added))

    def test_runtime_db_policy_reenables_invite_requirement_even_when_env_is_false(self) -> None:
        service_enabled, _ = self._make_login_service(
            env_invite_required=False,
            db_row=InviteSystemSetting(id=1, invite_required=True),
        )
        precheck = service_enabled.precheck_credentials(phone="13900139000")
        self.assertTrue(precheck.requires_invite)
        with self.assertRaises(InviteInvalid):
            service_enabled.complete_login(
                phone="13900139000",
                invite_code=None,
                upstream_uid="u-10002",
                login_account="13900139000",
                password="secret",
                password_verified=True,
                token="tok-2",
                display_name="需邀请码用户",
                profile={},
                device_data={},
                require_invite=True,
            )

    def test_admin_invite_policy_endpoints_persist_and_audit_changes(self) -> None:
        with self.assertRaises(ValidationError):
            admin_api.InvitePolicyBody(invite_required="false", reason="合法理由")  # type: ignore[arg-type]
        self.assertIsNone(admin_api.InvitePolicyBody(invite_required=False).reason)
        self.assertIsNone(admin_api.InvitePolicyBody(invite_required=False, reason="   ").reason)
        self.assertEqual(admin_api.InvitePolicyBody(invite_required=False, reason="短").reason, "短")

        fake_db = FakeInvitePolicyDB(None)
        recorded_audits: list[dict[str, object]] = []

        class FakeAudit:
            def record(self, **kwargs: object) -> None:
                recorded_audits.append(dict(kwargs))

        @contextmanager
        def fake_session_scope():
            yield fake_db

        admin_id = uuid.uuid4()
        context = admin_api.AdminContext(
            sid="sid",
            session_id=uuid.uuid4(),
            admin_user_id=admin_id,
            username="admin",
            totp_enabled=True,
            client_ip="127.0.0.1",
            idle_expires_at=admin_api.utcnow(),
            absolute_expires_at=admin_api.utcnow(),
        )
        request = types.SimpleNamespace(
            app=types.SimpleNamespace(
                state=types.SimpleNamespace(
                    settings=types.SimpleNamespace(
                        invite_required=True,
                        audit_admin_reads=True,
                    )
                )
            )
        )

        with (
            patch.object(admin_api, "session_scope", fake_session_scope),
            patch.object(admin_api, "_audit_service", lambda _db, _req: FakeAudit()),
        ):
            initial = admin_api.get_invite_policy_control(request, context)
            self.assertEqual(initial["policy"]["invite_required"], True)
            self.assertEqual(initial["policy"]["source"], "default")

            disabled = admin_api.set_invite_policy_control(
                admin_api.InvitePolicyBody(
                    invite_required=False,
                    reason="关闭登录邀请码限制，开放用户直接登录",
                ),
                request,
                context,
            )
            self.assertEqual(disabled["ok"], True)
            self.assertEqual(disabled["policy"]["invite_required"], False)
            self.assertEqual(disabled["policy"]["source"], "database")
            self.assertEqual(disabled["policy"]["updated_by_admin_id"], str(admin_id))
            self.assertIsNotNone(fake_db.policy_row)
            assert fake_db.policy_row is not None
            self.assertFalse(fake_db.policy_row.invite_required)
            self.assertFalse(
                InviteService(
                    fake_db,  # type: ignore[arg-type]
                    types.SimpleNamespace(invite_required=True),  # type: ignore[arg-type]
                ).is_invite_required()
            )

            change_audits = [
                a for a in recorded_audits if a.get("action") == "invite.policy_changed"
            ]
            self.assertEqual(len(change_audits), 1)
            self.assertEqual(
                change_audits[0]["details"],
                {
                    "old_invite_required": True,
                    "new_invite_required": False,
                    "changed": True,
                },
            )
            self.assertEqual(
                change_audits[0]["reason"],
                "关闭登录邀请码限制，开放用户直接登录",
            )

    def test_all_admin_actions_and_ui_do_not_require_reason(self) -> None:
        bodies = [
            admin_api.CredentialUnlockBody(password="secret", totp_code="123456"),
            admin_api.CredentialViewBody(),
            admin_api.InvitePolicyBody(invite_required=False),
            admin_api.UserStatusBody(status="disabled"),
            admin_api.UserMediaQuotaBody(quota_bytes=1024 * 1024),
            admin_api.UserMatchPoolOnlineListBody(enabled=True),
            admin_api.UserNearbyCustomCityBody(enabled=True),
            admin_api.AdminUserLoginBody(phone="13800138000"),
            admin_api.UserByokModelRunnerBody(enabled=True),
            admin_api.SystemByokModelRunnerBody(enabled=True),
            admin_api.UserByokAccountActionsBody(enabled=True),
            admin_api.SystemByokAccountActionsBody(enabled=True),
            admin_api.UserByokAutonomousAgentBody(enabled=True),
            admin_api.SystemByokAutonomousAgentBody(enabled=True),
        ]
        for parsed in bodies:
            self.assertIsNone(parsed.reason)

        self.assertIsNone(admin_api.UserStatusBody(status="active", reason="   ").reason)
        self.assertEqual(admin_api.UserStatusBody(status="active", reason=" a ").reason, "a")
        with self.assertRaises(ValidationError):
            admin_api.UserStatusBody(status="active", reason="x" * 501)
        with self.assertRaises(ValidationError):
            admin_api.UserStatusBody(status="active", reason=123)  # type: ignore[arg-type]

        admin_html = (ROOT / "bbw_web/static/admin.html").read_text(encoding="utf-8")
        admin_js = (ROOT / "bbw_web/static/admin.js").read_text(encoding="utf-8")
        for forbidden in ('name="reason"', '-reason"', "操作理由", "查看理由"):
            self.assertNotIn(forbidden, admin_html)
        for forbidden in ("请填写至少三个字符", "reason.length < 3", "操作理由", "查看理由"):
            self.assertNotIn(forbidden, admin_js)


if __name__ == "__main__":
    unittest.main()
