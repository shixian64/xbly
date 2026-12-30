"""Bounded, content-free latency counters for interactive product requests."""
from __future__ import annotations

from bisect import bisect_right
from threading import Lock
import time
from typing import Any, Callable


# Never key metrics on an arbitrary URL, query, identifier or response field.
EXPERIENCE_ROUTES = frozenset({
    "GET /api/me", "GET /api/im/conversations", "GET /api/im/messages",
    "GET /api/im/message-policy", "GET /api/im/live", "GET /api/im/presence",
    "GET /api/archive/conversations", "GET /api/archive/messages",
    "POST /api/media/voice/playback",
    "POST /api/im/rest/send", "POST /api/im/rest/revoke", "POST /api/im/read", "POST /api/archive/messages/batch",
    "POST /api/im/sticker/send", "POST /api/im/image/send", "POST /api/im/media/send",
    "GET /api/match/status", "GET /api/match/history", "GET /api/match/online-users",
    "GET /api/match/nearby-users", "POST /api/match/online", "POST /api/match/local",
    "GET /api/moments/posts", "POST /api/moments/view", "GET /api/moments/comments",
    "POST /api/moments/comment", "POST /api/moments/publish", "POST /api/profile/reset",
    "GET /api/profile/me", "GET /api/profile/user", "GET /api/profile/users",
    "GET /api/social/fans", "GET /api/social/friends", "GET /api/social/follows",
    "GET /api/social/visitors", "GET /api/social/friend-apply", "POST /api/social/visit",
    "POST /api/social/agree-friend", "POST /api/social/reject-friend",
})
BOUNDS_MS = (50, 100, 250, 500, 750, 1000, 1500, 2000, 3000, 5000, 8000, 15000)


class ExperienceWindow:
    """One process-local window. No background tasks or per-request samples."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._start = clock()
        self._rows: dict[str, dict[str, Any]] = {}
        self._lock = Lock()

    def observe(
        self, method: str, path: str, status: int, duration_ms: float, phase: dict[str, Any],
    ) -> dict[str, Any] | None:
        key = f"{method} {path}"
        window = None
        with self._lock:
            now = self._clock()
            # Health checks may flush the previous window but are never counted.
            if now - self._start >= 300:
                if self._rows:
                    window = {
                        "event": "web_experience_window",
                        "seconds": round(now - self._start, 1),
                        "bounds_ms": BOUNDS_MS,
                        "routes": self._rows,
                    }
                self._rows = {}
                self._start = now
            if key not in EXPERIENCE_ROUTES:
                return window
            if key not in self._rows:
                self._rows[key] = {
                    "count": 0, "4xx": 0, "5xx": 0, "429": 0, "499": 0,
                    "hist": [0] * (len(BOUNDS_MS) + 1), "statuses": {},
                    "total_ms": 0, "gate_wait_ms": 0, "upstream_ms": 0, "upstream_calls": 0,
                }
            row = self._rows[key]
            row["count"] += 1
            # Distinguish pending (202) from confirmed HTTP responses without
            # recording recipients, message identifiers or content.
            code = str(status) if type(status) is int and 100 <= status <= 599 else "other"
            row["statuses"][code] = row["statuses"].get(code, 0) + 1
            row["4xx"] += int(400 <= status < 500)
            row["5xx"] += int(status >= 500)
            row["429"] += int(status == 429)
            row["499"] += int(status == 499)
            row["hist"][bisect_right(BOUNDS_MS, duration_ms)] += 1
            row["total_ms"] += round(duration_ms)
            for field in ("gate_wait_ms", "upstream_ms", "upstream_calls"):
                row[field] += round(phase.get(field, 0))
        return window
