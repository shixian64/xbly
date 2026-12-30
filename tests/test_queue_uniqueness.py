"""RQ must use the atomic save-and-push path; job_id alone is not a lock."""
from contextlib import nullcontext
import os
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import uuid

from rq import Queue
from rq.exceptions import DuplicateJobError, InvalidJobOperation

from bbw_agent.repositories import AgentAutonomySettingRepository, AgentAutonomyTaskRepository
from bbw_web import jobs, scheduler


class QueueUniquenessTests(unittest.TestCase):
    def setUp(self):
        self.redis = MagicMock()
        self.queue = Queue(scheduler.AGENT_CONTROL_QUEUE, connection=self.redis)
        self.enterContext(patch.object(Queue, "get_redis_server_version", return_value=(7, 2, 0)))
        self.enterContext(patch.dict(os.environ, {"BBW_AI_AGENT_BACKGROUND_ENABLED": "true"}))
        self.registered = set()

        def save(_conn, queue_key, job, **_kwargs):
            if job.id in self.registered:
                raise DuplicateJobError(job.id)
            self.registered.add(job.id)
            return True

        self.save = self.enterContext(patch("rq.queue.save_unique_job", side_effect=save))

    def test_control_scan_and_periodic_slot_have_atomic_claims(self):
        with patch.object(scheduler.time, "time", return_value=60 * 30):
            for _ in range(2):
                scheduler._agent_tick(self.queue)
                scheduler._tick(self.queue)
        self.assertEqual(self.registered, {
            "agent-dispatch-due-v1", "schedule-syncs-30", "cleanup-expired-2",
        })
        self.assertEqual(self.save.call_count, 6)
        self.redis.pipeline.return_value.rpush.assert_not_called()
        self.save.side_effect = InvalidJobOperation("unrelated")
        with self.assertRaises(InvalidJobOperation):
            scheduler._agent_tick(self.queue)

    def test_pending_agent_does_not_count_twice_or_hide_a_queue_error(self):
        task_id = uuid.uuid4()
        with (
            patch.object(jobs, "get_settings", return_value=SimpleNamespace(ai_agent_background_enabled=True)),
            patch.object(jobs, "session_scope", return_value=nullcontext(MagicMock())),
            patch.object(AgentAutonomySettingRepository, "due", return_value=[]),
            patch.object(AgentAutonomyTaskRepository, "mark_expired_dispatching_unknown", return_value=0),
            patch.object(AgentAutonomyTaskRepository, "due_task_ids", return_value=[task_id]),
        ):
            self.assertEqual(jobs.schedule_due_agent_runs(connection=self.redis)["scheduled"], 1)
            duplicate = jobs.schedule_due_agent_runs(connection=self.redis)
            self.assertEqual((duplicate["scheduled"], duplicate["already_queued"]), (0, 1))
            self.assertEqual(self.registered, {f"autonomy-task-v1-{task_id}"})
            self.save.side_effect = RuntimeError("different object already exists")
            failed = jobs.schedule_due_agent_runs(connection=self.redis)
            self.assertEqual((failed["scheduled"], failed["queue_errors"]), (0, 1))
            self.assertFalse(failed["ok"])
