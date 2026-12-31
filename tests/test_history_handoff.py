"""History archive acknowledgments must survive the loss of a Web worker."""

import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

from rq.exceptions import InvalidJobOperation

from bbw_web.persistence import RuntimePersistence, UserIdentity, _history_response_digest


class _Receipts:
    def __init__(self):
        self.records = {}

    def mget(self, keys):
        return [self.records.get(key) for key in keys]

    def pipeline(self, *, transaction):
        return self

    def execute(self):
        pass

    def set(self, key, value, *, ex):
        assert ex == 600
        self.records[key] = value.encode()


class HistoryHandoffTests(unittest.TestCase):
    def setUp(self):
        self.identity = UserIdentity(uuid.uuid4(), uuid.uuid4(), "42")
        self.responses = {"ok": True, "items": [{"id": "m1", "from": "9", "text": "test"}]}
        self.redis = _Receipts()
        self.jobs = {}
        self.queue = SimpleNamespace(enqueue=Mock(side_effect=self.enqueue), fetch_job=self.jobs.get)
        self.runtime = self.bridge()

    def bridge(self, *, start=True):
        runtime = RuntimePersistence.__new__(RuntimePersistence)
        runtime.redis = self.redis
        runtime.settings = SimpleNamespace(redis_prefix="test")
        runtime.im_ingest_queue = self.queue
        runtime.HISTORY_RESPONSE_ACK_WAIT_SECONDS = 2
        runtime._init_history_response_queue()
        if start:
            runtime._start_history_response_worker()
        self.addCleanup(runtime._stop_history_response_worker)
        return runtime

    def enqueue(self, *args, job_id, **kwargs):
        job = SimpleNamespace(id=job_id, get_status=Mock(return_value="queued"))
        self.jobs[job_id] = job
        return job

    def capture(self, runtime=None, *, identity=None, **query):
        return (runtime or self.runtime).capture_product_response(
            sid="test", identity=identity or self.identity, method="GET", path="/api/im/messages",
            query={"peer": "9", **query}, request_data={}, response_data=self.responses,
            status=200, client_ip="127.0.0.1",
        )

    def test_bulk_export_does_not_requeue_history_or_suppress_the_normal_chat_read(self):
        self.assertFalse(self.capture(export="1"))
        self.queue.enqueue.assert_not_called()
        self.assertFalse(self.redis.records)
        self.assertTrue(self.capture())
        self.queue.enqueue.assert_called_once()

    def test_unverified_history_cannot_ack_an_empty_archive_or_mask_a_later_valid_page(self):
        self.responses = {"ok": True, "items": [], "history_verified": False}
        self.assertFalse(self.capture())
        self.queue.enqueue.assert_not_called()
        self.assertFalse(self.redis.records)
        self.responses = {"ok": True, "items": []}
        self.assertTrue(self.capture())
        self.queue.enqueue.assert_called_once()

    def test_memory_only_queue_cannot_suppress_fallback_or_block_another_process(self):
        frozen = self.bridge(start=False)
        frozen._history_response_thread = Mock(is_alive=Mock(return_value=True))
        frozen._history_response_accepting = True
        frozen.HISTORY_RESPONSE_ACK_WAIT_SECONDS = 0
        self.assertFalse(self.capture(frozen))
        self.assertEqual(frozen._history_response_queue.qsize(), 1)
        self.assertFalse(self.redis.records)
        self.assertTrue(self.capture())
        self.queue.enqueue.assert_called_once()

    def test_ready_backlog_is_batched_and_later_individual_replays_are_deduplicated(self):
        backlog = self.bridge(start=False)
        backlog._history_response_thread = Mock(is_alive=Mock(return_value=True))
        backlog._history_response_accepting = True
        backlog.HISTORY_RESPONSE_ACK_WAIT_SECONDS = 0
        rows = [{"ok": True, "items": [{"id": str(n), "from": "9"}]} for n in range(9)]
        for response in rows:
            self.responses = response
            self.assertFalse(self.capture(backlog))
        backlog._history_response_thread = None
        backlog._start_history_response_worker()
        backlog._stop_history_response_worker()
        self.assertEqual([len(call.args[3]) for call in self.queue.enqueue.call_args_list], [8, 1])
        self.assertEqual(backlog._history_response_enqueued, len(rows))
        self.assertEqual(backlog._history_response_ack_timeouts, len(rows))
        self.assertFalse(backlog._history_inflight)
        for response in reversed(rows):
            self.responses = response
            self.assertTrue(self.capture())
        self.assertEqual(self.queue.enqueue.call_count, 2)

    def test_pre_upgrade_claim_not_accepted_and_replay_checks_actual_job(self):
        digest = _history_response_digest("/api/im/messages", {"peer": "9"}, self.responses)
        legacy = self.runtime._response_digest_key("history", self.identity, digest)
        self.redis.records[legacy] = b"1"
        self.assertTrue(self.capture())
        job = next(iter(self.jobs.values()))
        job.get_status.return_value = "finished"
        self.assertTrue(self.capture())
        self.queue.enqueue.assert_called_once()
        job.get_status.return_value = "failed"
        self.assertTrue(self.capture())
        self.assertEqual(self.queue.enqueue.call_count, 2)
        self.jobs.clear()
        self.assertTrue(self.capture())
        self.assertEqual(self.queue.enqueue.call_count, 3)

    def test_receipts_and_jobs_are_scoped_to_the_account_not_just_the_owner(self):
        self.assertTrue(self.capture())
        other = UserIdentity(self.identity.user_id, uuid.uuid4(), "51")
        self.assertTrue(self.capture(identity=other))
        self.runtime._history_response_queue.join()
        self.assertEqual(len(self.jobs), 2)
        self.assertEqual(len(self.redis.records), 2)
        self.assertEqual(self.queue.enqueue.call_args.args[2], str(other.external_account_id))

    def test_queue_errors_and_unproven_duplicates_are_not_acknowledged(self):
        for error in (RuntimeError("offline"), InvalidJobOperation("duplicate"), ValueError("already exists")):
            with self.subTest(error=error):
                self.queue.enqueue.side_effect = error
                self.assertFalse(self.capture())
                self.assertFalse(self.redis.records)
        self.assertEqual(self.runtime._history_response_failed, 3)
        self.queue.enqueue.side_effect = self.enqueue
        self.assertTrue(self.capture())

    def test_lost_enqueue_response_is_verified_against_rq(self):
        def lose_reply(*args, **kwargs):
            self.enqueue(*args, **kwargs)
            raise TimeoutError("lost response after write")

        self.queue.enqueue.side_effect = lose_reply
        self.assertTrue(self.capture())
        self.assertTrue(self.capture())
        self.queue.enqueue.assert_called_once()

    def test_unowned_or_failed_enqueue_return_is_not_evidence(self):
        for status in ("failed", "canceled", "stopped", "created", ""):
            with self.subTest(status=status):
                def inactive(*args, job_id, **kwargs):
                    return SimpleNamespace(id=job_id, get_status=Mock(return_value=status))
                self.queue.enqueue.side_effect = inactive
                self.assertFalse(self.capture())
                self.assertFalse(self.redis.records)

    def test_index_failure_does_not_undo_rq_handoff_or_duplicate_a_replay(self):
        self.redis.pipeline = Mock(side_effect=RuntimeError("receipt write unavailable"))
        self.assertTrue(self.capture())
        self.assertTrue(self.capture())
        self.assertFalse(self.redis.records)
        self.queue.enqueue.assert_called_once()

    def test_receipt_for_old_batch_does_not_acknowledge_different_rows(self):
        self.assertTrue(self.capture())
        self.queue.enqueue.side_effect = RuntimeError("queue down")
        self.responses["items"] = [{"id": "different-message", "from": "9", "text": "other"}]
        self.assertFalse(self.capture())
        self.assertEqual(self.queue.enqueue.call_count, 2)

    def test_inflight_calls_share_one_handoff_and_expired_deadlines_fail_closed(self):
        started = threading.Event()
        resume = threading.Event()

        def blocked(*args, **kwargs):
            started.set()
            if not resume.wait(3):
                raise TimeoutError()
            return self.enqueue(*args, **kwargs)

        self.queue.enqueue.side_effect = blocked
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(self.capture)
            try:
                self.assertTrue(started.wait(1))
                self.runtime.HISTORY_RESPONSE_ACK_WAIT_SECONDS = 0
                self.assertFalse(self.capture())
                self.assertEqual(self.runtime._history_response_queue.qsize(), 0)
                self.assertFalse(self.redis.records)
            finally:
                resume.set()
            self.assertTrue(first.result(timeout=2))
        self.runtime.HISTORY_RESPONSE_ACK_WAIT_SECONDS = 2
        self.assertTrue(self.capture())
        self.queue.enqueue.assert_called_once()

    def test_stopped_worker_and_full_queue_fail_closed(self):
        inactive = self.bridge(start=False)
        self.assertFalse(self.capture(inactive))
        inactive._history_response_thread = Mock(is_alive=Mock(return_value=True))
        inactive._history_response_accepting = True
        for _ in range(inactive.HISTORY_RESPONSE_QUEUE_MAX):
            inactive._history_response_queue.put_nowait(None)
        self.assertFalse(self.capture(inactive))
        self.assertEqual(inactive._history_response_dropped, 2)
        self.assertFalse(self.redis.records)
        self.queue.enqueue.assert_not_called()
