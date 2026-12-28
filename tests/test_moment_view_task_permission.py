"""Offline checks for the per-account, opt-in progress check. No live database."""

import importlib.util
import unittest
import uuid
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient

from bbw_prod.models import User
from bbw_web import admin_api


class MomentViewTaskPermissionTests(unittest.TestCase):
    def test_column_is_opt_in_for_new_and_existing_users(self):
        model = User.__table__.c.moment_view_task_enabled
        self.assertFalse(model.nullable)
        self.assertIs(model.default.arg, False)
        self.assertEqual(str(model.server_default.arg), "false")
        path = Path(__file__).resolve().parents[1] / "migrations/versions/20261224_0032_moment_view_task_permission.py"
        spec = importlib.util.spec_from_file_location("migration_0032", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(migration.down_revision, "20261224_0031")
        self.assertEqual(migration.revision, "20261224_0032")
        migration.op = Mock()
        migration.upgrade()
        table, column = migration.op.add_column.call_args.args
        self.assertEqual(table, User.__tablename__)
        self.assertEqual(column.name, model.name)
        self.assertFalse(column.nullable)
        self.assertEqual(str(column.server_default.arg), "false")
        migration.downgrade()
        migration.op.drop_column.assert_called_once_with(table, model.name)

        # Exercise the actual DDL against a disposable, in-memory table. A Python
        # default alone would not protect existing rows or inserts outside the ORM.
        engine = sa.create_engine("sqlite+pysqlite:///:memory:")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY)")
            conn.exec_driver_sql("INSERT INTO users (id) VALUES (1)")
            migration.op = Operations(MigrationContext.configure(conn))
            migration.upgrade()
            conn.exec_driver_sql("INSERT INTO users (id) VALUES (2)")
            query = sa.text("SELECT moment_view_task_enabled FROM users ORDER BY id")
            self.assertEqual(conn.execute(query).scalars().all(), [0, 0])
            conn.exec_driver_sql("UPDATE users SET moment_view_task_enabled = 1 WHERE id = 2")
            self.assertEqual(conn.execute(query).scalars().all(), [0, 1])

    def setUp(self):
        self.app = FastAPI()
        self.app.state.settings = SimpleNamespace(
            environment="production", admin_cookie_name="__Host-bbw_admin_sid",
            cookie_secure=True, trust_proxy_headers=False,
        )
        self.app.state.persistence = Mock()
        self.app.include_router(admin_api.router)
        self.target = uuid.uuid4()
        self.endpoint = f"/api/admin/users/{self.target}/moment-view-task"
        self.admin = SimpleNamespace(admin_user_id=uuid.uuid4(), client_ip="127.0.0.1")
        self.client = self.enterContext(TestClient(
            self.app, base_url="https://admin.test", headers={"origin": "https://admin.test"}
        ))

    def test_without_admin_and_invalid_bodies_never_write(self):
        with patch.object(admin_api, "session_scope", side_effect=AssertionError("unexpected database access")):
            response = self.client.post(self.endpoint, json={"enabled": True})
            self.assertEqual(response.status_code, 401)
            self.app.dependency_overrides[admin_api._admin_context] = lambda: self.admin
            for body in ({}, {"enabled": "false"}, {"enabled": 1}, {"enabled": True, "user_id": "other"}):
                with self.subTest(body=body):
                    self.assertEqual(self.client.post(self.endpoint, json=body).status_code, 422)

    def test_setting_is_locked_to_target_and_audited_in_both_directions(self):
        self.app.dependency_overrides[admin_api._admin_context] = lambda: self.admin
        user = User(
            id=self.target, status="active", display_name="测试账号",
            media_used_bytes=0, media_quota_bytes=1024, chat_retention_days=180,
            nearby_custom_city_enabled=True, moment_view_task_enabled=False,
        )
        db, audit = Mock(), Mock()
        with (
            patch.object(admin_api, "session_scope", side_effect=lambda: nullcontext(db)),
            patch.object(admin_api.UserRepository, "get", return_value=user) as lookup,
            patch.object(admin_api.ExternalAccountRepository, "get_for_user", return_value=None),
            patch.object(admin_api, "_audit_service", return_value=audit),
        ):
            for old, new in ((False, True), (True, True), (True, False)):
                response = self.client.post(self.endpoint, json={"enabled": new, "reason": "  核对进度  "})
                self.assertEqual(response.status_code, 200)
                lookup.assert_called_with(self.target, for_update=True)
                payload = response.json()
                self.assertEqual(payload["changed"], old != new)
                self.assertEqual(payload["user"]["id"], str(self.target))
                self.assertIs(payload["user"]["moment_view_task_enabled"], new)
                self.assertTrue(payload["user"]["nearby_custom_city_enabled"])
                event = audit.record.call_args.kwargs
                self.assertEqual(event["action"], "user.moment_view_task_changed")
                self.assertEqual(event["admin_user_id"], self.admin.admin_user_id)
                self.assertEqual(event["target_user_id"], self.target)
                self.assertEqual(event["reason"], "核对进度")
                self.assertEqual(event["details"], {
                    "old_enabled": old, "new_enabled": new,
                    "changed": old != new, "scope": ["moment_view_task_progress", "moment_view_task_auto_claim"],
                })
            self.assertEqual(audit.record.call_count, 3)
