"""Request-scoped receipt protection for explicit claims and approved post views.

Only an acknowledged view can start automatic processing. Redis schedules no work:
it merely suppresses redundant reads and records an attempt before the one write.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from bbw_web import normalize
from bbw_web.dependency_health import RequestDeadline

LOGGER = logging.getLogger(__name__)
PROVIDER_ZONE = timezone(timedelta(hours=8))
ATTEMPT_TTL = 36 * 3600
# Do not lock a potentially repeatable activity for the whole day when
# the provider does not identify a daily cycle.
UNDATED_ATTEMPT_TTL = 15 * 60
CHECK_TTL = 90
# Avoid incidental matches such as "邀请好友观看动态" and "浏览动态并点赞".
BROWSE_TITLE = re.compile(
    r"(?:每日|每天|今日)?(?:累计)?(?:观看|浏览)"
    r"(?:动态(?:任务)?(?:(?:达到|满|累计)?[0-9]+[条次个篇]?)?|[0-9]+[条个篇]动态)"
)

# A remaining count is only a hint for when to READ again, never proof of
# eligibility. Each execution corresponds to one actual, successful view.
_CHECK_DUE = """
local hint = redis.call('GET', KEYS[1])
if hint == 'idle' then return 0 end
if hint and tonumber(hint) > 1 then
    redis.call('DECR', KEYS[1])
    return 0
end
return 1
"""


def provider_day() -> str:
    return datetime.now(PROVIDER_ZONE).date().isoformat()


def is_browse_task(task: dict[str, Any]) -> bool:
    title = "".join(str(task.get("title") or "").split())
    return bool(BROWSE_TITLE.fullmatch(title)) and not task.get("is_chat_task")


def view_declined(data: Any) -> bool:
    """Some otherwise successful view responses explicitly decline counting."""
    if not isinstance(data, dict):
        return data is False
    for row in (data, data.get("data"), data.get("json_obj")):
        if isinstance(row, dict) and any(
            str(row[key]).strip().lower() in {"false", "0", "no"}
            for key in ("counted", "ok", "success") if key in row
        ):
            return True
    return False


def _eligible(task: dict[str, Any], ids: Counter[str]) -> bool:
    key = task["id"]
    return (
        is_browse_task(task) and key not in ("", "0") and len(key) <= 128 and ids[key] == 1
        and not task["is_inactive"] and not task["is_claimed"] and not task.get("claim_pending")
        and task["progress_known"] and task["total"] > 0
    )


def read_task_list(app: Any, deadline: RequestDeadline | None = None) -> list[dict[str, Any]]:
    """The red-dot endpoint, local counters and browser payload are not evidence."""
    options = {"_deadline": deadline} if deadline is not None else {}
    response = app.call("createHotActivityList", uid=app.session.uid, **options)
    return normalize.normalize_tasks(response.data) if response.ok else []


class MomentRewards:
    def __init__(self, persistence: Any, identity: Any, current_identity: Callable[[], Any]):
        self.identity = identity
        self.current_identity = current_identity
        self.redis = persistence.redis
        self.day = provider_day()
        self.prefix = (
            f"{persistence.settings.redis_prefix}:moment-reward:"
            f"{identity.user_id}:{identity.external_account_id}:{self.day}"
        )

    def _same_account(self, app: Any, current: Any) -> bool:
        return (
            current is not None
            and current.auth_source == "provider"
            and current.user_id == self.identity.user_id
            and current.external_account_id == self.identity.external_account_id
            and current.upstream_uid == self.identity.upstream_uid
            and current.upstream_uid not in ("", "0")
            and str(app.session.uid) == current.upstream_uid
            and self.day == provider_day()
        )

    def _key(self, task: dict[str, Any]) -> str:
        # Retain the existing browse keys across rolling deployments.
        if is_browse_task(task):
            return f"{self.prefix}:claim:{task['id']}"
        return f"{self.prefix}:manual:{task['id']}"

    def annotate(self, tasks: list[dict[str, Any]], *, authoritative: bool = False) -> None:
        """Do not offer a second claim while a previous receipt is unresolved."""
        relevant = [
            task for task in tasks if task.get("id")
            and not task.get("is_claimed") and not task.get("is_inactive")
        ]
        if not relevant:
            return
        states = self.redis.mget([self._key(task) for task in relevant])
        ids = Counter(task["id"] for task in tasks) if authoritative else Counter()
        for task, state in zip(relevant, states):
            if state == b"claimed":
                task.update(is_claimed=True, can_receive=False, status_text="已领取")
            elif state is not None:
                task.update(claim_pending=True, can_receive=False, status_text="领取结果待确认")
                task.pop("can_check_chat_reward", None)
            elif authoritative and self.identity.moment_view_task_enabled and _eligible(task, ids):
                task["auto_receive"] = True

    def claim(
        self, app: Any, task: dict[str, Any], submit: Callable[[], dict[str, Any]],
        *, automatic: bool, deadline: RequestDeadline | None = None,
    ) -> dict[str, Any]:
        """Manual clicks and view-triggered claims compete for the same slot."""
        key = self._key(task)
        current = self.current_identity()
        if not self._same_account(app, current) or (
            automatic and not (
                is_browse_task(task) and self.identity.moment_view_task_enabled
                and current.moment_view_task_enabled
            )
        ):
            return {"ok": False, "code": "TASK_CHANGED", "error": "账号或权限已变化，请刷新"}
        if deadline is not None and deadline.remaining() < 0.5:
            # No provider write was started: leave manual collection available.
            return {"ok": False, "code": "TASK_UNAVAILABLE", "error": "任务核对超时，尚未提交领取"}
        ttl = ATTEMPT_TTL if is_browse_task(task) or task.get("is_daily_task") else UNDATED_ATTEMPT_TTL
        if not self.redis.set(key, b"pending", nx=True, ex=ttl):
            if self.redis.get(key) == b"claimed":
                return {"ok": True, "outcome": "claimed", "duplicate": True,
                        "message": "该奖励已领取", "task": {**task, "is_claimed": True, "can_receive": False}}
            return {"ok": False, "outcome": "unknown", "duplicate": True,
                    "code": "TASK_CLAIM_UNCONFIRMED", "message": "领取结果待确认"}
        # A timeout, disconnect or process crash must not free the reservation.
        result = submit()
        if result.get("outcome") == "claimed":
            try:
                self.redis.set(key, b"claimed", xx=True, keepttl=True)
            except Exception:
                LOGGER.warning("moment reward receipt cache unavailable", exc_info=True)
        return result

    def after_view(self, app: Any, submit: Callable[..., dict[str, Any]]) -> dict[str, str] | None:
        if not self.identity.moment_view_task_enabled or not self._same_account(app, self.identity):
            return None
        pace = f"{self.prefix}:next-read"
        if not self.redis.eval(_CHECK_DUE, 1, pace):
            return None
        deadline = RequestDeadline(6)
        tasks = read_task_list(app, deadline)
        ids = Counter(task["id"] for task in tasks)
        self.annotate(tasks)
        remaining = []
        ready = []
        for task in tasks:
            if not _eligible(task, ids):
                continue
            left = task["total"] - task["progress"]
            if left > 0:
                remaining.append(left)
            elif task["can_receive"]:
                ready.append(task)

        # At most one eligible task per real view. No polling, no catch-up loop.
        if len(ready) <= 1:
            self.redis.set(pace, min(remaining) if remaining else "idle", ex=CHECK_TTL)
        if not ready or deadline.expired:
            return None
        task = ready[0]
        result = self.claim(
            app, task, lambda: submit(app, task, deadline=deadline), automatic=True, deadline=deadline,
        )
        if result.get("duplicate") or result.get("outcome") not in ("claimed", "unknown"):
            return None
        LOGGER.info("moment reward outcome=%s", result["outcome"])
        return {"id": task["id"], "state": result["outcome"]}
