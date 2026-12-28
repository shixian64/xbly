"""Compare bulk live authorizations with the real single-recipient query."""

import unittest
import uuid
from contextlib import nullcontext
from unittest.mock import patch

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from bbw_web.persistence import RuntimePersistence, UserIdentity


class LivePermissionBatchTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        self.db = Session(self.engine)
        self.addCleanup(self.db.close)
        scope = patch("bbw_web.persistence.session_scope", return_value=nullcontext(self.db))
        scope.start()
        self.addCleanup(scope.stop)
        sql = self.db.connection().exec_driver_sql
        sql("CREATE TABLE external_accounts (provider TEXT, upstream_uid TEXT, user_id TEXT)")
        sql("CREATE TABLE relationships (id INTEGER PRIMARY KEY, owner_user_id TEXT, provider TEXT, "
            "subject_upstream_uid TEXT, kind TEXT, status TEXT, ended_at TEXT)")
        sql("CREATE TABLE conversations (id INTEGER PRIMARY KEY, owner_user_id TEXT, provider TEXT, "
            "peer_upstream_uid TEXT, kind TEXT)")
        owner = uuid.uuid4()
        self.identity = UserIdentity(owner, uuid.uuid4(), "42")
        self.owners = {"42": owner.hex}
        for peer in ["10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20"]:
            self.owners[peer] = uuid.uuid4().hex
            sql("INSERT INTO external_accounts VALUES ('beibeiwu', ?, ?)", (peer, self.owners[peer]))

        def edge(actor, peer, kind, provider="beibeiwu", status="active", ended=None):
            sql("INSERT INTO relationships VALUES (NULL, ?, ?, ?, ?, ?, ?)",
                (self.owners[actor], provider, peer, kind, status, ended))

        edge("42", "10", "friend")
        edge("42", "11", "friend")
        edge("11", "42", "friend", "web-local", "inactive")
        edge("42", "12", "friend")
        edge("42", "12", "friend", "web-local", "inactive")
        edge("13", "42", "friend")
        edge("13", "42", "blacklist")
        edge("14", "42", "friend")
        edge("14", "42", "blacklist")
        edge("14", "42", "blacklist", "web-local", "inactive")
        edge("42", "15", "message_peer", "web-policy")
        edge("42", "15", "blacklist", "web-local")
        edge("42", "16", "match", "web-policy")
        edge("16", "42", "blacklisted_by")
        edge("42", "17", "match", "web-policy")
        edge("17", "42", "blacklisted_by")
        edge("42", "17", "blacklist", "web-local", ended="yesterday")
        edge("42", "18", "friend", "web-local")
        edge("18", "42", "blacklist", "web-local")
        edge("42", "19", "friend", "web-local")
        edge("42", "19", "blacklisted_by")
        edge("42", "21", "message_peer", "web-policy")  # no local binding
        sql("INSERT INTO conversations VALUES (NULL, ?, 'web-local', '22', 'direct')", (owner.hex,))
        self.calls = []
        event.listen(self.engine, "before_cursor_execute", lambda *args: self.calls.append(args[2]))

    def test_batch_matches_scalar_in_both_capability_modes_without_cross_peer_grants(self):
        peers = [str(n) for n in range(10, 24)]
        for proactive, expected in (
            (False, {"10", "14", "17", "21", "22"}),
            (True, {"10", "11", "12", "14", "17", "20", "21", "22", "23"}),
        ):
            identity = UserIdentity(self.identity.user_id, self.identity.external_account_id, "42", proactive)
            allowed = {uid for uid in peers if RuntimePersistence.can_message_peer(identity, uid)}
            self.assertEqual(allowed, expected)
            self.calls.clear()
            actual = RuntimePersistence.authorized_message_peers(
                identity, [*peers, " 10 ", "42", None, "0", "bad uid", "x" * 129],
            )
            self.assertEqual(actual, allowed)
            self.assertEqual(len(self.calls), 1)

    def test_empty_single_and_full_batches(self):
        read = RuntimePersistence.authorized_message_peers
        self.assertEqual(read(self.identity, ["42", "", None, "null"]), set())
        self.assertFalse(self.calls)
        self.assertEqual(read(self.identity, ["10", "10"]), {"10"})
        self.assertEqual(len(self.calls), 1)
        self.calls.clear()
        self.assertEqual(read(self.identity, range(10, 110)), {"10", "14", "17", "21", "22"})
        self.assertEqual(len(self.calls), 1)
