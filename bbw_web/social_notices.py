"""Account-scoped read markers for incoming visits and friend applications."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping


LOGGER = logging.getLogger("bbw_web.social_notices")
NOTICE_KINDS = ("apply", "visitors")
RETENTION_SECONDS = 180 * 86400
CACHE_SECONDS = 20
PROVIDER_ZONE = timezone(timedelta(hours=8))


def _event_ms(value: Any) -> int:
    raw = str(value or "").strip()
    if raw.isascii() and raw.isdecimal() and len(raw) in (10, 13):
        return int(raw) * (1000 if len(raw) == 10 else 1)
    try:
        dt = datetime.fromisoformat(raw.replace("/", "-").replace("Z", "+00:00"))
        return int((dt if dt.tzinfo else dt.replace(tzinfo=PROVIDER_ZONE)).timestamp() * 1000)
    except (ValueError, OverflowError, OSError):
        return 0


VISIT_TIMES = ("visit_time", "custom_time", "timestamp", "time", "created_at")


def visit_time_ms(row: Mapping[str, Any], *, now: datetime | None = None) -> int:
    """Use the provider clock for both dots and archives. Never invent a visit."""
    latest = int((now.timestamp() if now else time.time()) * 1000) + 300_000
    for name in VISIT_TIMES:
        stamp = _event_ms(row.get(name))
        if 946684800000 <= stamp <= latest:
            return stamp
    return 0


def _key(*fields: Any) -> str:
    return hashlib.sha256(json.dumps(fields, default=str).encode()).hexdigest()[:24]


def notice_snapshot(kind: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """Use event identities, never a total, card text, presence or avatar."""
    keys = set()
    latest = 0
    for row in items[:100]:
        peer = str(row.get("id") or "").strip()
        if kind == "apply":
            if (peer and row.get("direction") == "incoming" and row.get("status") == "pending"
                    and row.get("can_accept") and row.get("apply_id")):
                keys.add(_key(peer, row["apply_id"], _event_ms(row.get("request_time"))))
            continue
        stamp = visit_time_ms(row)
        if stamp < latest or (not stamp and not peer):
            continue
        if stamp > latest:
            latest, keys = stamp, set()
        # Several people can visit in the same second. When no visit time
        # is supplied, only genuinely different identities are detectable.
        keys.add(_key(peer))
    return {"at": latest, "keys": sorted(keys)}


def _unread(state: Mapping[str, Any]) -> bool:
    head, seen = state["head"], state["seen"]
    if head["at"] != seen["at"]:
        return head["at"] > seen["at"]
    return not set(head["keys"]).issubset(seen["keys"])


def _public(state: Mapping[str, Any]) -> dict[str, Any]:
    return {"revision": state["revision"], "unread": _unread(state)}


class SocialNotices:
    """One bounded, non-identifying snapshot per account and direction.

    GET only observes. A separate acknowledgement must match the revision
    actually rendered. WATCH prevents a delayed tab from clearing a newer dot.
    """

    def __init__(self, persistence: Any, identity: Any) -> None:
        self.redis = persistence.redis
        self.prefix = f"{persistence.settings.redis_prefix}:social-notices:{identity.user_id}:"
        self.started = time.time_ns() // 1000

    def recent(self, kind: str) -> dict[str, Any] | None:
        value = self.redis.get(self.prefix + kind)
        if value:
            state = json.loads(value)
            if self.started - state["checked"] < CACHE_SECONDS * 1_000_000:
                return _public(state)
        return None

    def observe(self, kind: str, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
        try:
            return self._update(kind, snapshot=notice_snapshot(kind, rows))
        except Exception:
            # Optional badges must not make the actual contact list unusable.
            LOGGER.warning("social notice observation failed: %s", kind, exc_info=True)
            return None

    def acknowledge(self, kind: str, revision: int) -> dict[str, Any] | None:
        return self._update(kind, revision=revision)

    def _update(
        self, kind: str, *, snapshot: dict[str, Any] | None = None, revision: int | None = None
    ) -> dict[str, Any] | None:
        from redis.exceptions import WatchError

        if kind not in NOTICE_KINDS:
            raise ValueError("invalid notice kind")
        key = self.prefix + kind
        for _ in range(4):
            with self.redis.pipeline() as pipe:
                try:
                    pipe.watch(key)
                    raw = pipe.get(key)
                    state = json.loads(raw) if raw else {}
                    if snapshot is not None:
                        if not state:
                            # Never label an entire existing visitor history as new.
                            # Pending incoming requests, however, still need attention.
                            state["seen"] = snapshot if kind == "visitors" else {"at": 0, "keys": []}
                        if self.started < state.get("checked", 0):
                            return _public(state) if state["head"] == snapshot else None
                        if (kind == "visitors" and state.get("head") and _unread(state)
                                and snapshot["at"] < state["head"]["at"]
                                and self.started - state["checked"] < CACHE_SECONDS * 1_000_000):
                            # Don't attach a newer dot to a lagging page. Bound
                            # the grace period in case the visit was removed.
                            return None
                        if snapshot != state.get("head"):
                            state["head"] = snapshot
                            state["revision"] = max(self.started, state.get("revision", 0) + 1)
                        state["checked"] = self.started
                    else:
                        if not state:
                            return None
                        if revision != state["revision"] or not _unread(state):
                            return _public(state)
                        head, seen = state["head"], state["seen"]
                        keys = seen["keys"] if head["at"] == seen["at"] else []
                        current = set(head["keys"])
                        state["seen"] = {
                            "at": head["at"],
                            "keys": ([k for k in keys if k not in current] + head["keys"])[-200:],
                        }
                        state["revision"] = max(self.started, state["revision"] + 1)
                    pipe.multi()
                    pipe.set(key, json.dumps(state, separators=(",", ":")), ex=RETENTION_SECONDS)
                    pipe.execute()
                    return _public(state)
                except WatchError:
                    continue
        raise RuntimeError("concurrent notice updates")
