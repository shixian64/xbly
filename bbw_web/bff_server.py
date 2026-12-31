#!/usr/bin/env python3
"""Product Web BFF — APK business surface with an opt-in research lab.

  python -m bbw_web --port 8765
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import inspect
import io
import json
import logging
import math
import re
import socket
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Set, Tuple
from urllib.parse import parse_qs, urlparse

import httpx

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bbw_prod.message_delivery import confirmed_send  # noqa: E402
from bbw_prod.telemetry import measure_upstream_call, measured_pool_map, record_gate_wait  # noqa: E402
from bbw_web import jd_conversations, jd_messages, withdrawal  # noqa: E402
from bbw_web import normalize as N  # noqa: E402
from bbw_web import flash_photo as F  # noqa: E402
from bbw_web.account_response import write_issue  # noqa: E402
from bbw_web import contact_remarks, moment_publish, personal_plan, profile_privacy, profile_service, profile_showcase, sms_auth, social_report  # noqa: E402
from bbw_web.conversation_state import (  # noqa: E402
    SYSTEM_CUSTOMER_SERVICE_UID,
    apply_read_watermarks as _apply_conversation_read_watermarks,
    attach_cached_summaries as _attach_cached_conversation_summaries,
    conversation_time,
    epoch_seconds,
    filter_dismissed_conversations as _filter_dismissed_conversation_items,
    merge_dismissed_watermarks,
    provider_sequence,
    read_sequences_for_peers,
)
from bbw_web.dependency_health import (  # noqa: E402
    DependencyCircuitOpen,
    DependencyDeadlineExceeded,
    RequestDeadline,
)
from bbw_web.jd_messages import message_envelope as _jd_message_envelope  # noqa: E402
from bbw_web.message_quote import normalize_message_quote  # noqa: E402
from bbw_web.social_notices import visit_time_ms  # noqa: E402
from bbw_web.moment_rewards import MomentRewards, is_browse_task, read_task_list, task_version, view_declined  # noqa: E402
from bbw_web.message_sender import (  # noqa: E402
    ChatSender,
    SendReply,
    jd_delivery_rejected as _jd_delivery_rejected,
    jd_result_message_id as _jd_result_message_id,
)
from bbw_web.providers import (  # noqa: E402
    ProviderAuthenticationRejected,
    ProviderUnavailable,
    ProviderUpstreamInterrupted,
)
from bbw_web.write_journal import StandaloneWalletJournal  # noqa: E402
from bbw_web.static_assets import asset_cache_control  # noqa: E402
from bbw_web.store import WEB_META_DIR, SessionStore, close_web_runtime  # noqa: E402
STATIC_DIR = Path(__file__).resolve().parent / "static"
COOKIE_NAME = "bbw_sid"
STORE: Optional[SessionStore] = None
PRESENCE_BACKEND: Any = None
LOGGER = logging.getLogger(__name__)

PRESENCE_LOCK_FREE_PATHS = frozenset(
    {
        "/api/frontback",
        "/api/heartbeat/start",
        "/api/heartbeat/stop",
        "/api/heartbeat/once",
        "/api/im/presence",
        "/api/match/voice/cancel",
        "/api/match/voice/finish",
    }
)
PEER_SCOPED_MUTATION_PATHS = frozenset({"/api/im/read", "/api/im/conversations/dismiss"})
CHAT_SEND_PATHS = frozenset({
    "/api/im/rest/send", "/api/im/image/send", "/api/im/media/send", "/api/im/sticker/send",
})


def _is_tim_rest_suspended() -> bool:
    backend = PRESENCE_BACKEND
    checker = getattr(backend, "is_tim_service_suspended", None)
    if not callable(checker):
        return False
    try:
        return bool(checker())
    except Exception:
        return False


def _note_tim_rest_result_failure(result: Any) -> None:
    if getattr(result, "ok", False):
        return
    try:
        code = int(getattr(result, "error_code", 0) or 0)
    except (TypeError, ValueError, OverflowError):
        code = 0
    if code not in {60020, 70009}:
        return
    backend = PRESENCE_BACKEND
    marker = getattr(backend, "mark_presence_rest_unavailable", None)
    if callable(marker):
        try:
            marker(code)
        except Exception:
            pass


class _InteractiveDependencyFailure(RuntimeError):
    pass


def _request_lock_mode(method: str, path: str) -> str:
    normalized_method = str(method or "GET").upper()
    normalized_path = str(path or "").split("?", 1)[0]
    if normalized_path in PRESENCE_LOCK_FREE_PATHS:
        return "none"
    if normalized_path in PEER_SCOPED_MUTATION_PATHS:
        return "peer"
    if normalized_method == "POST" and normalized_path in CHAT_SEND_PATHS:
        # All ChatSender writes use one FIFO lane. Slow attachment uploads must
        # not freeze list, history or live reads. Account changes, flash-photo
        # lifecycle operations and revocations still require an exclusive lease.
        return "send"
    if normalized_method in {"GET", "HEAD"}:
        return "read"
    # Unknown mutations stay account-exclusive during the gradual lock split.
    return "write"


def _budget_kwargs(timeout: Optional[float], deadline: Any) -> Dict[str, Any]:
    output: Dict[str, Any] = {}
    if timeout is not None:
        output["timeout"] = timeout
    if deadline is not None:
        output["deadline"] = deadline
    return output


def _dependency_retryable(result: Any) -> bool:
    if isinstance(result, Mapping):
        if bool(result.get("retryable")):
            return True
        try:
            mapped_status = int(result.get("status") or result.get("status_code") or 0)
        except (TypeError, ValueError, OverflowError):
            mapped_status = 0
        try:
            mapped_error_code = int(result.get("error_code") or 0)
        except (TypeError, ValueError, OverflowError):
            mapped_error_code = 0
        return (
            mapped_status in {-1, 408, 425, 429, 504}
            or mapped_status >= 500
            or mapped_error_code in {-1, 60020}
        )
    if bool(getattr(result, "retryable", False)):
        return True
    try:
        status = int(getattr(result, "status", 0) or getattr(result, "status_code", 0) or 0)
    except (TypeError, ValueError, OverflowError):
        status = 0
    try:
        error_code = int(getattr(result, "error_code", 0) or 0)
    except (TypeError, ValueError, OverflowError):
        error_code = 0
    return (
        status == -1
        or status in {408, 425, 429, 504}
        or status >= 500
        or error_code in {-1, 60020}
    )


def _dependency_call(
    method: Any,
    *args: Any,
    provider: str,
    domain: str,
    breakers: Any = None,
    timeout: Optional[float] = None,
    deadline: Any = None,
    request_id: str = "",
    invalid_response: Optional[Callable[[Any], bool]] = None,
    **kwargs: Any,
) -> Any:
    started_at = time.monotonic()
    outcome = "exception"
    failure_class = ""
    failure_http_status = 0
    try:
        if breakers is not None:
            breakers.before_call(provider, domain)
        with measure_upstream_call():
            result = method(
                *args,
                **kwargs,
                **_budget_kwargs(timeout, deadline),
            )
        ok = bool(
            result.get("ok", False)
            if isinstance(result, Mapping)
            else getattr(result, "ok", False)
        )
        malformed = invalid_response is not None and invalid_response(result)
        ok = ok and not malformed
        retryable = malformed or _dependency_retryable(result)
        outcome = "ok" if ok else "retryable_failure" if retryable else "rejected"
        if not ok and retryable:
            status = (
                result.get("status_code", result.get("status"))
                if isinstance(result, Mapping)
                else getattr(result, "status_code", getattr(result, "status", None))
            )
            # An HTTP error and an open circuit can both become a local 502.
            # Never log error strings, business codes, URLs or payloads.
            if malformed:
                failure_class = "invalid_format"
            elif type(status) is int and status == -1:
                failure_class = "transport"
            elif type(status) is int and status == 429:
                failure_class = "rate_limited"
            elif type(status) is int and 500 <= status < 600:
                failure_class = "server_error"
                if provider == "jd-chat":
                    failure_http_status = status
            else:
                failure_class = "other"
        if breakers is not None:
            if ok or not retryable:
                breakers.record_success(provider, domain)
            else:
                breakers.record_failure(provider, domain, retryable=True)
        return result
    except DependencyCircuitOpen:
        outcome = "short_circuit"
        raise
    except DependencyDeadlineExceeded:
        outcome = "deadline_exceeded"
        if breakers is not None:
            breakers.record_failure(provider, domain, retryable=True)
        raise
    except Exception:
        if breakers is not None:
            breakers.record_failure(provider, domain, retryable=True)
        raise
    finally:
        log = (
            LOGGER.warning
            if outcome in {"short_circuit", "deadline_exceeded", "exception", "retryable_failure"}
            else LOGGER.info
        )
        log(
            json.dumps(
                {
                    "event": "interactive_dependency_call",
                    "request_id": str(request_id or "")[:64],
                    "provider": provider,
                    "domain": domain,
                    "outcome": outcome,
                    **({"failure_class": failure_class} if failure_class else {}),
                    **({"failure_http_status": failure_http_status} if failure_http_status else {}),
                    "duration_ms": round((time.monotonic() - started_at) * 1000, 2),
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )


def _flash_reveal_backend(method: str, *args: Any, default: Any = None) -> Any:
    backend = PRESENCE_BACKEND
    callback = getattr(backend, method, None) if backend is not None else None
    if not callable(callback):
        return default
    try:
        return callback(*args)
    except Exception:
        # Flash viewing must remain available when the short-lived Redis cache
        # is unavailable; the upstream one-time status remains authoritative.
        return default


class ExclusiveThreadingHTTPServer(ThreadingHTTPServer):
    """Reject a second local server instead of sharing the same Windows port."""

    allow_reuse_address = False

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


LAB_ENABLED = False
INVITE_LOGIN_ENABLED = False
MOMENT_VIDEO_COMPAT_ENABLED = False
CORS_ALLOW_ORIGINS: Set[str] = set()
MAX_JSON_BODY_BYTES = 256 * 1024
COOKIE_SECURE = False
PROFILE_CACHE_TTL_SEC = 15 * 60.0
# A display name can remain cached much longer than a live status.
PRESENCE_CACHE_TTL_SEC = 120.0
PROFILE_CACHE_ERROR_TTL_SEC = 30.0
PROFILE_CACHE_REFRESH_MIN_AGE_SEC = 60.0
MESSAGE_BLOCK_SNAPSHOT_TTL_SEC = 60.0
MESSAGE_BLOCK_SNAPSHOT_RETRY_SEC = 10.0
FRIEND_APPLICATION_PAGE_SIZE = 15
FRIEND_APPLICATION_SCAN_PAGES = 5
RELATIONSHIP_SUMMARY_PAGES = 4
RELATIONSHIP_SUMMARY_BUDGET_SECONDS = 2.0
MOMENT_ID_CURSOR_TABS = frozenset({"推荐", "招募令", "关注"})
MOMENT_PAGE_CURSOR_TABS = frozenset({"附近", "最新"})
MOMENT_FEED_TABS = MOMENT_ID_CURSOR_TABS | MOMENT_PAGE_CURSOR_TABS
RATE_LIMIT_LOCK = threading.Lock()
RATE_LIMIT_BUCKETS: Dict[str, List[float]] = {}
MUTATION_LOCK = threading.Lock()
RECENT_MUTATIONS: Dict[str, float] = {}
FINANCIAL_PATHS = {
    "/api/wallet/withdraw",
}
VOICE_MATCH_ACTIVE_TTL_SEC = 10 * 60.0
VOICE_RONG_CREDENTIAL_TTL_SEC = 6 * 60 * 60.0
VOICE_WEB_SDK = {
    "imlib": "5.9.5",
    "rtc": "5.7.2",
    "call": "5.2.10",
}


class RequestBodyError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _login_service_error(status: int, *, interrupted: bool = False) -> Tuple[Dict[str, Any], int]:
    """Never expose provider details or classify a service fault as a bad password/code."""
    if status == 429:
        return {
            "ok": False, "code": "UPSTREAM_AUTH_THROTTLED",
            "error": "账号服务请求较频繁，请稍后重试", "retryable": True,
        }, 429
    LOGGER.warning("login provider unavailable: status=%d interrupted=%s", status, interrupted)
    return {
        "ok": False,
        "code": "UPSTREAM_AUTH_INTERRUPTED" if interrupted else "UPSTREAM_AUTH_UNAVAILABLE",
        "error": "账号服务连接中断，请稍后重试" if interrupted else "账号服务暂不可用，本次不计入登录失败",
        "retryable": True,
    }, 503


def _rate_allowed(key: str, limit: int, window_sec: float) -> Tuple[bool, int]:
    """Small in-memory limiter for login and SMS abuse protection."""
    now = time.monotonic()
    cutoff = now - window_sec
    with RATE_LIMIT_LOCK:
        if len(RATE_LIMIT_BUCKETS) > 2048:
            stale = [
                bucket_key
                for bucket_key, stamps in RATE_LIMIT_BUCKETS.items()
                if not stamps or stamps[-1] <= cutoff
            ]
            for bucket_key in stale:
                RATE_LIMIT_BUCKETS.pop(bucket_key, None)
        recent = [stamp for stamp in RATE_LIMIT_BUCKETS.get(key, []) if stamp > cutoff]
        if len(recent) >= limit:
            retry = max(1, int(window_sec - (now - recent[0])))
            RATE_LIMIT_BUCKETS[key] = recent
            return False, retry
        recent.append(now)
        RATE_LIMIT_BUCKETS[key] = recent
        return True, 0


def _wallet_journal(handler: Any, app: Any):
    journal = getattr(handler, "_request_write_journal", None)
    if journal is not None:
        return journal
    return StandaloneWalletJournal(WEB_META_DIR, str(app.session.uid))


def _mutation_allowed(sid: str, path: str, data: Dict[str, Any], window_sec: float = 8.0) -> bool:
    """Reject an identical financial mutation repeated in a short window."""
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(f"{sid}\n{path}\n{canonical}".encode("utf-8")).hexdigest()
    now = time.monotonic()
    with MUTATION_LOCK:
        if len(RECENT_MUTATIONS) > 1024:
            cutoff = now - window_sec
            for key in [key for key, stamp in RECENT_MUTATIONS.items() if stamp <= cutoff]:
                RECENT_MUTATIONS.pop(key, None)
        previous = RECENT_MUTATIONS.get(digest)
        if previous is not None and now - previous < window_sec:
            return False
        RECENT_MUTATIONS[digest] = now
        return True


def _voice_match_state(user: Any) -> Dict[str, Any]:
    value = getattr(user, "voice_match_state", None)
    if not isinstance(value, dict):
        value = {}
        setattr(user, "voice_match_state", value)
    state = str(value.get("state") or "idle")
    started_at = float(value.get("started_at") or 0.0)
    active = state in {"waiting", "matched", "calling"}
    stale = bool(active and started_at and time.time() - started_at >= VOICE_MATCH_ACTIVE_TTL_SEC)
    return {
        "state": "stale" if stale else state,
        "active": active and not stale,
        "stale": stale,
        "target": value.get("target") if isinstance(value.get("target"), dict) else None,
        "started_at": started_at,
        "updated_at": float(value.get("updated_at") or started_at or 0.0),
    }


def _set_voice_match_state(
    user: Any,
    state: str,
    *,
    target: Optional[Dict[str, Any]] = None,
    preserve_started: bool = False,
) -> Dict[str, Any]:
    previous = getattr(user, "voice_match_state", None)
    previous = previous if isinstance(previous, dict) else {}
    now = time.time()
    started_at = float(previous.get("started_at") or 0.0) if preserve_started else now
    if state == "idle":
        started_at = 0.0
    value = {
        "state": state,
        "target": dict(target) if isinstance(target, dict) else None,
        "started_at": started_at,
        "updated_at": now,
    }
    setattr(user, "voice_match_state", value)
    return _voice_match_state(user)


def _voice_rong_credentials(user: Any) -> Optional[Dict[str, str]]:
    value = getattr(user, "voice_rong_credentials", None)
    created_at = float(getattr(user, "voice_rong_credentials_at", 0.0) or 0.0)
    session = getattr(getattr(user, "app", None), "session", None)
    current_uid = str(getattr(session, "uid", "") or "").strip()
    if (
        not isinstance(value, dict)
        or not value.get("token")
        or str(value.get("user_id") or "") != current_uid
        or not created_at
        or time.time() - created_at >= VOICE_RONG_CREDENTIAL_TTL_SEC
    ):
        return None
    return {
        "app_key": str(value.get("app_key") or ""),
        "user_id": current_uid,
        "token": str(value.get("token") or ""),
        "nickname": str(value.get("nickname") or ""),
        "portrait": str(value.get("portrait") or ""),
    }


def _json_bytes(obj: Any, status: int = 200) -> Tuple[int, bytes, str]:
    return (
        status,
        json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8"),
        "application/json; charset=utf-8",
    )


def R(
    r: Any,
    *,
    lab: bool = False,
    include_value: bool = False,
    empty_ok: bool = False,
) -> Dict[str, Any]:
    """Protocol result. Product pages prefer RU/RG/RT/envelope helpers."""
    d = N.envelope(r, items=[], include_raw=lab)
    d["status"] = getattr(r, "status", 0)
    d["kind"] = str(getattr(r, "kind", "") or "")
    d["extra"] = str(getattr(r, "extra", "") or "")
    if empty_ok and d["kind"] == "empty" and 200 <= d["status"] < 300:
        d.update(ok=True, code="", message="请求已提交", error=None)
    if include_value:
        d.update(N.normalize_value(getattr(r, "data", None)))
    if lab:
        d["data"] = getattr(r, "data", None)
        d["raw_preview"] = (getattr(r, "raw", None) or "")[:1200]
    return d


def L(data: Any) -> Any:
    return N.extract_list(data)


def RL(r: Any) -> Dict[str, Any]:
    """List endpoint: normalized user cards when possible."""
    users = N.normalize_users(getattr(r, "data", None))
    items = users if users else []
    # fallback generic list of dicts as items with nickname guess
    if not items:
        for it in N.extract_list(getattr(r, "data", None)):
            u = N.normalize_user(it)
            if u:
                items.append(u)
    d = N.envelope(r, items=items)
    d["list"] = items  # back-compat
    d["status"] = getattr(r, "status", 0)
    return d


def _profile_for_uid(
    profiles: Any,
    uid: str,
) -> Optional[Dict[str, Any]]:
    """Select only the profile that belongs to the requested peer.

    A few upstream responses contain a list even for a single-user request.
    Falling back to the first row in that shape can attach another person's
    nickname/avatar to the current conversation.  An id-less singleton is
    still accepted because some legacy responses omit the id entirely.
    """

    target = str(uid or "").strip()
    rows = [
        item
        for item in (profiles if isinstance(profiles, list) else [])
        if isinstance(item, Mapping)
    ]
    if not target or not rows:
        return None
    exact = next(
        (
            item
            for item in rows
            if str(
                item.get("id")
                or item.get("uid")
                or item.get("userID")
                or item.get("userId")
                or ""
            ).strip()
            == target
        ),
        None,
    )
    if exact is not None:
        return dict(exact)
    if len(rows) == 1:
        identifier = str(
            rows[0].get("id")
            or rows[0].get("uid")
            or rows[0].get("userID")
            or rows[0].get("userId")
            or ""
        ).strip()
        if not identifier:
            return dict(rows[0])
    return None


def _fetch_social_profile(
    app: Any,
    uid: str,
    *,
    timeout: Optional[float] = None,
    deadline: Any = None,
    breakers: Any = None,
    request_id: str = "",
) -> Optional[Dict[str, Any]]:
    try:
        result = _dependency_call(
            app.profile.get_user,
            uid,
            provider="beibeiwu",
            domain="profile",
            breakers=breakers,
            timeout=timeout,
            deadline=deadline,
            request_id=request_id,
        )
        if (
            not getattr(result, "ok", False)
            and _dependency_retryable(result)
            and (breakers is not None or timeout is not None or deadline is not None)
        ):
            raise _InteractiveDependencyFailure(
                "profile provider temporarily unavailable"
            )
        if not getattr(result, "ok", False):
            return None
        profiles = N.normalize_users(result.data)
        return _profile_for_uid(profiles, uid)
    except (
        DependencyCircuitOpen,
        DependencyDeadlineExceeded,
        _InteractiveDependencyFailure,
    ):
        raise
    except Exception:
        return None


def _enrich_social_profiles(
    app: Any,
    items: List[Dict[str, Any]],
    profile_cache: Optional[
        Dict[str, tuple[float, Optional[Dict[str, Any]]]]
    ] = None,
) -> List[Dict[str, Any]]:
    cache = profile_cache if profile_cache is not None else {}
    targets: List[tuple[Dict[str, Any], str]] = []
    missing_uids: List[str] = []
    resolved: Dict[str, Optional[Mapping[str, Any]]] = {}
    now = time.monotonic()
    for index, item in enumerate(items):
        needs_profile = bool(item.pop("_needs_profile", False))
        uid = str(item.get("id") or "").strip()
        if not needs_profile or not uid:
            continue
        # The first-20 limit is a network budget, not a display limit.
        targets.append((item, uid))
        cached = cache.get(uid)
        profile = _profile_cache_hit(cached, now, PROFILE_CACHE_TTL_SEC)
        if profile:
            resolved[uid] = profile
        elif index < 20 and not _profile_recent_miss(cached, now):
            missing_uids.append(uid)

    missing_uids = list(dict.fromkeys(missing_uids))
    if missing_uids:
        workers = min(4, len(missing_uids))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="bbw-profile") as pool:
            profiles = measured_pool_map(pool, lambda uid: _fetch_social_profile(app, uid), missing_uids)
        cached_at = time.monotonic()
        for uid, profile in zip(missing_uids, profiles):
            resolved[uid] = profile
            cache[uid] = (cached_at, dict(profile) if profile else None)
        while len(cache) > 200:
            oldest = min(cache, key=lambda key: cache[key][0])
            cache.pop(oldest, None)

    for item, uid in targets:
        profile = resolved.get(uid)
        if not profile:
            continue
        item["nickname"] = profile.get("nickname") or item.get("nickname")
        item["avatar"] = profile.get("avatar") or item.get("avatar")
        item["avatar_fallback"] = profile.get("avatar_fallback") or item.get(
            "avatar_fallback"
        )
        item["city"] = profile.get("city") or item.get("city")
        item["signature"] = profile.get("signature") or item.get("signature")
        item["subtitle"] = profile.get("subtitle") or item.get("subtitle")
    return items


def RS(
    r: Any,
    current_uid: str = "",
    app: Any = None,
    profile_cache: Optional[
        Dict[str, tuple[float, Optional[Dict[str, Any]]]]
    ] = None,
) -> Dict[str, Any]:
    """Follow/fans endpoint normalized as the peer, never the logged-in user."""
    items = N.normalize_social_users(getattr(r, "data", None), current_uid)
    if app is not None:
        items = _enrich_social_profiles(app, items, profile_cache)
    else:
        for item in items:
            item.pop("_needs_profile", None)
    d = N.envelope(r, items=items)
    d["list"] = items
    d["status"] = getattr(r, "status", 0)
    return d


def _relationship_page_hints(data: Any) -> Tuple[Optional[int], Optional[bool]]:
    """Only trust collection-level metadata. 'count' often means this page."""
    if not isinstance(data, dict):
        return None, None
    total: Optional[int] = None
    more: Optional[bool] = None
    for parent in (data, data.get("data"), data.get("json_obj")):
        if not isinstance(parent, dict):
            continue
        for meta in (parent, parent.get("pagination"), parent.get("meta")):
            if not isinstance(meta, dict):
                continue
            for key in ("total", "total_count", "totalCount"):
                value = str(meta.get(key, "")).strip()
                if total is None and re.fullmatch(r"[0-9]{1,15}", value):
                    total = int(value)
            value = str(meta.get("has_more", meta.get("hasMore", ""))).lower()
            if more is None and value in ("0", "1", "true", "false"):
                more = value in ("1", "true")
    return total, more


def _visitor_page(result: Any, page: int) -> Dict[str, Any]:
    payload = empty_list_envelope(result, RL(result), "访客列表为空")
    if not payload["ok"]:
        return payload
    # ISawAndSawMe normally returns a bare array or HTTP-200 false. Its
    # page size is not a contract: a short nonempty page can have a successor.
    data = getattr(result, "data", None)
    if (
        not payload["items"]
        and not isinstance(data, (list, dict))
        and not _is_false_response(result, "false")
    ):
        return {"ok": False, "error": "访客记录格式异常"}
    users: Dict[str, Dict[str, Any]] = {}
    for index, item in enumerate(payload["items"]):
        key = str(item.get("id") or "").strip()
        if not key:
            # Do not merge different unidentified visitors by display name.
            row = json.dumps(item, sort_keys=True, ensure_ascii=False, default=str)
            key = f"row:{index}:" + hashlib.sha256(row.encode()).hexdigest()[:24]
            item["visitor_key"] = key
        # A repeated visitor can appear in either order; preserve the
        # person's position, but use the most recent dated card for notices.
        if key not in users or visit_time_ms(item) > visit_time_ms(users[key]):
            users[key] = item
    items = list(users.values())
    total, more = _relationship_page_hints(data)
    if total is not None and (total < len(items) or (more and total == len(items))):
        total = None
    if total is not None:
        payload["total"] = total
    if page == 0 and items:
        # Reuse a fresh summary for pagination only if the same people and
        # visit times still lead the list. Presence/portrait changes don't matter.
        head = [(key, visit_time_ms(row)) for key, row in users.items()]
        payload["head_key"] = hashlib.sha256(json.dumps(head).encode()).hexdigest()[:24]
    has_more = bool(items) and more is not False and not (page == 0 and total == len(items))
    payload.update(
        items=items, list=items, count=len(items), page=page,
        has_more=has_more, next_page=page + 1 if has_more else None,
    )
    return payload


def _follow_page(
    user: Any, fans: bool, uid: Optional[str], cursor: str, summary: bool
) -> Dict[str, Any]:
    """FollowOrFansFragment starts at 0, then sends the last raw subid."""
    app = user.app
    fetch = app.social.fans_users if fans else app.social.follow_users
    result = fetch(uid, page=cursor)
    message = "粉丝列表为空" if fans else "关注列表为空"
    owner = str(app.session.uid or "")
    cache = getattr(user, "profile_cache", None)

    def normalize(source: Any) -> Dict[str, Any]:
        return empty_list_envelope(
            source, RS(source, owner, None if summary else app, cache), message
        )

    payload = normalize(result)
    fallback = False
    if (
        not fans and cursor == "0" and payload["ok"]
        and not payload["items"] and payload.get("availability") != "empty"
        and _relationship_page_hints(getattr(result, "data", None)) == (None, None)
    ):
        # The legacy id list is not paginated. Falling back on a continuation
        # would replay page zero and mask both end-of-list and network errors.
        result = app.social.follow_list(uid)
        payload = normalize(result)
        fallback = True
    if not payload["ok"]:
        return payload

    data = getattr(result, "data", None)
    raw = N.extract_list(data)
    items = payload["items"]
    total, more = _relationship_page_hints(data)
    if total is not None and total >= len(items) and not (more and total == len(items)):
        payload["total"] = total
    if cursor == "0" and items:
        head = [row["id"] for row in items]
        payload["head_key"] = hashlib.sha256(json.dumps(head).encode()).hexdigest()[:24]
    next_cursor = None
    if raw and not fallback and more is not False and not (cursor == "0" and payload.get("total") == len(items)):
        last = raw[-1]
        if isinstance(last, str):
            try:
                last = json.loads(last)
            except ValueError:
                last = None
        if isinstance(last, dict):
            subid = str(last.get("subid") or last.get("subId") or "").strip()
            if subid and subid != "0":
                if subid == cursor or not re.fullmatch(r"[0-9]{1,32}", subid):
                    payload["stalled"] = True
                else:
                    next_cursor = subid
    if more and next_cursor is None:
        payload["stalled"] = True
    payload.update(page=cursor, has_more=next_cursor is not None, next_page=next_cursor)
    return payload


def _relationship_summary(
    read_page: Callable, start: int | str, *, key_field: str
) -> Dict[str, Any]:
    """Read a bounded window. Only a real total or the end completes the count."""
    deadline = time.monotonic() + RELATIONSHIP_SUMMARY_BUDGET_SECONDS
    seen: Set[str] = set()
    summary: Dict[str, Any] = {"ok": True}
    visited = set()
    next_page = start
    stalled = False
    for _ in range(RELATIONSHIP_SUMMARY_PAGES):
        visited.add(next_page)
        part = read_page(next_page)
        if not part["ok"]:
            return {"ok": False, "error": part.get("error") or "关系统计暂时不可用"}
        if part.get("head_key"):
            summary["head_key"] = part["head_key"]
        if part.get("notice"):
            summary["notice"] = part["notice"]
        before = len(seen)
        for item in part["items"]:
            seen.add(str(item.get("visitor_key") or item["id"]).strip())
        total = part.get("total")
        if total is not None and total >= len(seen) and (total or start in (0, "0")):
            summary.update(count=total, total=total, count_exact=True, has_more=False, next_page=None)
            return summary
        stalled = (
            bool(part.get("stalled")) or part["next_page"] in visited
            or (bool(part["items"]) and len(seen) == before)
        )
        next_page = None if stalled else part["next_page"]
        if next_page is None or time.monotonic() >= deadline:
            break
    summary.update(
        count=len(seen), count_exact=next_page is None and not stalled,
        has_more=next_page is not None, next_page=next_page,
    )
    if start not in (0, "0") or next_page is not None:
        # The browser only needs equality across windows, not user cards.
        summary[key_field] = sorted(
            hashlib.sha256(key.encode()).hexdigest()[:24] for key in seen
        )
    return summary


def _friend_write_ack(result: Any, *, empty_ok: bool = False) -> bool:
    if getattr(result, "status", None) != 200:
        return False
    if getattr(result, "kind", "") == "empty":
        return empty_ok
    data = getattr(result, "data", None)
    if not getattr(result, "ok", False) or not contact_remarks.valid_write(data) or write_issue(result):
        return False
    if isinstance(data, dict):
        return (str(data.get("code")) in ("0", "200") or any(
            str(data.get(key, "")).lower() in ("1", "true") for key in ("ok", "success")
        ))
    return data is True or str(data or "").strip().lower() in {
        "true", "1", "t", "ok", "success", "成功", "申请成功", "发送成功", "删除成功", "已发送",
    }


def _friend_mutation(result: Any, *, empty_ok: bool = False) -> Dict[str, Any]:
    payload = R(result, empty_ok=empty_ok)
    if payload["ok"] and not _friend_write_ack(result, empty_ok=empty_ok):
        return {"ok": False, "verified": False, "retryable": False,
                "error": "暂未确认处理结果，请刷新列表核对", "code": "FRIEND_REQUEST_UNCONFIRMED"}
    return payload


def _accepted_friend_ids(app: Any, current_uid: str) -> Set[str]:
    try:
        rows = contact_remarks.friend_rows(app.social.friends(), complete=True)
        return {item["id"] for item in contact_remarks.accepted_contacts(rows or [], current_uid)}
    except Exception:
        return set()


def _friend_applications(
    app: Any,
    current_uid: str,
    result: Any = None,
    *,
    start_page: int = 1,
    scan_pages: int = FRIEND_APPLICATION_SCAN_PAGES,
) -> Tuple[Any, List[Dict[str, Any]], Dict[str, Any]]:
    """Return a bounded window of friend-application history across upstream pages."""
    first_page = max(1, int(start_page))
    page_limit = max(1, min(int(scan_pages), FRIEND_APPLICATION_SCAN_PAGES))
    primary = result if result is not None else app.social.friend_apply_list(str(first_page))
    page_results: List[Tuple[int, Any]] = [(first_page, primary)]
    first_raw = contact_remarks.friend_rows(primary) or []
    if len(first_raw) >= FRIEND_APPLICATION_PAGE_SIZE and page_limit > 1:
        pages = list(range(first_page + 1, first_page + page_limit))
        with ThreadPoolExecutor(
            max_workers=min(4, len(pages)), thread_name_prefix="bbw-friend-apply"
        ) as pool:
            results = measured_pool_map(pool, lambda page: app.social.friend_apply_list(str(page)), pages)
        page_results.extend(zip(pages, results))

    normalized: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    status_unknown = False
    next_page = ""
    scanned_pages = 0
    for page, page_result in page_results:
        raw_items = contact_remarks.friend_rows(page_result)
        if raw_items is None:
            next_page = str(page)
            break
        scanned_pages += 1
        for item in N.normalize_friend_applications(raw_items, current_uid):
            key = str(item.get("apply_id") or item.get("id") or "").strip()
            if not key or key in seen:
                continue
            seen.add(key)
            if not item.get("request_status_known"):
                status_unknown = True
            item["source_page"] = str(page)
            normalized.append(item)
        if len(raw_items) < FRIEND_APPLICATION_PAGE_SIZE:
            next_page = ""
            break
        next_page = str(page + 1)

    if status_unknown and normalized:
        accepted = _accepted_friend_ids(app, current_uid)
        if accepted:
            for item in normalized:
                if str(item.get("id") or "") not in accepted:
                    continue
                item.update(
                    request_status="accepted",
                    request_status_known=True,
                    is_pending=False,
                    is_accepted=True,
                    status="accepted",
                    status_label="已成为好友",
                    can_accept=False,
                    can_reject=False,
                    is_friend=True,
                )
    metadata = {
        "page": str(first_page),
        "next_page": next_page,
        "has_more": bool(next_page),
        "scanned_pages": scanned_pages,
        "count": len(normalized),
        **_friend_application_counts(normalized),
    }
    return primary, normalized, metadata


def _decision_page(
    app: Any, owner: str, page: int, *, timeout: Optional[float] = None
) -> Optional[List[Dict[str, Any]]]:
    """A failed or unrecognizable list is never evidence of removal."""
    try:
        result = app.social.friend_apply_list(str(page), **_budget_kwargs(timeout, None))
    except Exception:
        LOGGER.warning("friend application list unavailable")
        return None
    raw = contact_remarks.friend_rows(result)
    if raw is None:
        return None
    rows = N.normalize_friend_applications(raw, owner)
    return rows if len(rows) == len(raw) else None


def _decide_friend_request(
    app: Any, data: Dict[str, Any], *, reject: bool
) -> Tuple[Dict[str, Any], int]:
    """Resolve exactly one current incoming request; never retry under a different id."""
    owner = str(app.session.uid or "").strip()
    peer = str(data.get("uid") or "").strip()
    request_id = str(data.get("apply_id") or data.get("id") or "").strip()
    page_text = str(data.get("page", "1")).strip()

    def failure(code: str, message: str, status: int = 409) -> Tuple[Dict[str, Any], int]:
        LOGGER.warning(json.dumps({
            "event": "friend_request_decision", "action": "reject" if reject else "accept",
            "code": code, "status": status,
        }, sort_keys=True))
        return {
            "ok": False, "verified": False, "code": code, "message": message, "error": message,
        }, status

    if (
        not owner or peer == owner or not peer or len(peer) > 128
        or not request_id or len(request_id) > 128
        or (data.get("id") and str(data["id"]).strip() != request_id)
        or not re.fullmatch(r"[0-9]{1,6}", page_text) or not 1 <= int(page_text) <= 100000
    ):
        return failure("INVALID_FRIEND_REQUEST", "好友申请信息不完整，请刷新列表", 400)

    page = int(page_text)
    rows = _decision_page(app, owner, page)
    if rows is None:
        return failure("FRIEND_REQUEST_UNAVAILABLE", "暂时无法核对申请，尚未提交，请稍后刷新", 503)
    matches = [row for row in rows if row["apply_id"] == request_id]
    capability = "can_reject" if reject else "can_accept"
    if (
        len(matches) != 1 or matches[0]["id"] != peer or not matches[0][capability]
        or any(
            row["id"] == peer and row["direction"] == "incoming"
            and row["apply_id"] != request_id and row["is_pending"]
            for row in rows
        )
    ):
        return failure("FRIEND_REQUEST_CHANGED", "申请信息已变更，请刷新列表后确认")

    try:
        # v162: agreefriend0(id=AddFriendList.id) addresses the application.
        # Only DeleteFriendsapply addresses the two users (myid, yourid).
        result = (
            app.social.reject_friend(peer) if reject
            else app.social.agree_friend(matches[0]["apply_id"])
        )
    except Exception:
        # A timed-out write can still have taken effect. Only check by reading.
        LOGGER.warning("friend application decision unconfirmed")
        result = None
    # Becoming a friend is a positive assertion. A vanished application
    # alone cannot authorize private messages (it may have been withdrawn).
    removed = False
    verified = not reject and peer in _accepted_friend_ids(app, owner)
    if not verified:
        remaining = _decision_page(app, owner, page)
        if remaining is not None:
            current = [row for row in remaining if row["apply_id"] == request_id]
            if (
                not reject and _friend_write_ack(result, empty_ok=True)
                and len(current) == 1 and current[0]["id"] == peer and current[0]["can_accept"]
            ):
                # A positive ACK can precede replication. Allow one bounded
                # read of the same page, never a second write or a UID fallback.
                time.sleep(0.2)
                refreshed = _decision_page(app, owner, page, timeout=1.25)
                current = [row for row in refreshed or [] if row["apply_id"] == request_id]
            expected = "rejected" if reject else "accepted"
            if current:
                verified = (
                    len(current) == 1 and current[0]["id"] == peer
                    and current[0]["to_uid"] == owner and current[0]["from_uid"] == peer
                    and current[0]["direction"] == "incoming" and current[0]["status"] == expected
                )
            elif reject and _friend_write_ack(result, empty_ok=True):
                removed = True
                # Deletion may shift the page boundary. Check both possible
                # neighbours before interpreting absence as a deletion.
                neighbours = [page - 1] if page > 1 else []
                if len(remaining) >= FRIEND_APPLICATION_PAGE_SIZE:
                    neighbours.append(page + 1)
                verified = not any(row["id"] == peer and row["is_pending"] for row in remaining)
                for adjacent in neighbours:
                    nearby = _decision_page(app, owner, adjacent)
                    if nearby is None or any(
                        row["apply_id"] == request_id or (row["id"] == peer and row["is_pending"])
                        for row in nearby
                    ):
                        verified = False
                        break
    if not verified:
        return failure("FRIEND_REQUEST_UNCONFIRMED", "暂未确认处理结果，请刷新申请列表后再试")
    return {
        "ok": True, "verified": True,
        "application_status": "rejected" if reject else "accepted",
        "application_removed": removed,
        "message": "已拒绝好友申请" if reject else "已同意好友申请",
    }, 200


def _friend_application_counts(items: List[Dict[str, Any]]) -> Dict[str, int]:
    incoming = [item for item in items if item.get("direction") == "incoming"]
    outgoing = [item for item in items if item.get("direction") == "outgoing"]
    pending = [item for item in items if item.get("status") == "pending"]
    pending_incoming = [
        item for item in incoming
        if item.get("status") == "pending" and item.get("can_accept") is not False
    ]
    accepted = [item for item in items if item.get("status") == "accepted"]
    return {
        "incoming_count": len(incoming),
        "outgoing_count": len(outgoing),
        "pending_count": len(pending),
        "pending_incoming_count": len(pending_incoming),
        "accepted_count": len(accepted),
    }


def _friend_application_summary(metadata: Dict[str, Any]) -> Dict[str, Any]:
    summary = dict(metadata)
    summary["total_count"] = int(metadata.get("count") or 0)
    summary["count"] = int(metadata.get("pending_incoming_count") or 0)
    return summary


def _observe_social_notice(notices: Any, kind: str, result: Any, rows: List[Dict[str, Any]]) -> Any:
    if notices is None:
        return None
    # Never interpret transport errors or malformed data as an empty inbox.
    data = getattr(result, "data", None)
    if _is_false_response(result, "false"):
        rows = []
    elif not getattr(result, "ok", False) or not (
        rows or data == [] or (
            isinstance(data, dict) and any(data.get(key) == [] for key in (
                "list", "data", "items", "rows", "applyList", "json_obj"
            ))
        )
    ):
        return None
    if kind == "apply":
        # Use the same leading page for both the full list and the light poll.
        rows = [row for row in rows if str(row.get("source_page", "1")) == "1"]
    return notices.observe(kind, rows)


def _social_notifications(app: Any, notices: Any) -> Dict[str, Any]:
    """Two independent first pages, no profile lookups, pagination or archive writes."""
    if notices is None:
        return {"ok": False}

    def read(kind: str) -> Any:
        try:
            cached = notices.recent(kind)
            if cached is not None:
                return cached
            if kind == "apply":
                result = app.social.friend_apply_list("1", timeout=2.5)
                raw = contact_remarks.friend_rows(result)
                if raw is None:
                    return None
                rows = N.normalize_friend_applications(raw, str(app.session.uid or ""))
            else:
                result = app.social.viewed_me("0", timeout=2.5)
                rows = _visitor_page(result, 0).get("items", [])
            return _observe_social_notice(notices, kind, result, rows)
        except Exception:
            LOGGER.warning("social notice temporarily unavailable: %s", kind, exc_info=True)
            return None

    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="bbw-notices") as pool:
        applications, visitors = measured_pool_map(pool, read, ("apply", "visitors"))
    return {"ok": True, "apply": applications, "visitors": visitors}


def _presence_uids(values: Any, limit: int = 100) -> List[str]:
    """Parse a bounded, de-duplicated TIM account list from query values."""
    raw_values = values if isinstance(values, (list, tuple)) else [values]
    out: List[str] = []
    seen: Set[str] = set()
    for raw in raw_values:
        for value in str(raw or "").replace("\n", ",").split(","):
            uid = value.strip()
            if not uid or uid in seen or len(uid) > 64:
                continue
            if any(ord(char) < 33 for char in uid):
                continue
            seen.add(uid)
            out.append(uid)
            if len(out) >= limit:
                return out
    return out


def _presence_status(value: Any) -> Tuple[str, str, Optional[bool]]:
    if isinstance(value, bool):
        return ("online", "在线", True) if value else ("offline", "离线", False)
    raw = ("" if value is None else str(value)).strip()
    lowered = raw.lower().replace("_", "").replace("-", "")
    if lowered in {"pushonline", "background", "away", "后台在线"}:
        return "away", "后台在线", True
    if lowered in {
        "offline",
        "unlogin",
        "unlogged",
        "logout",
        "0",
        "false",
        "离线",
        "下线",
        "不在线",
    } or "offline" in lowered:
        return "offline", "离线", False
    if lowered in {"online", "1", "true", "active", "在线"} or (
        "online" in lowered and "offline" not in lowered
    ):
        return "online", "在线", True
    return "unknown", "状态未知", None


def _normalize_presence_result(result: Any, requested: List[str]) -> Dict[str, Any]:
    """Expose only stable account/status fields from Tencent query_online_status."""
    data = getattr(result, "data", None)
    rows: List[Any] = []
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        for key in (
            "QueryResult",
            "queryResult",
            "UserStatusList",
            "userStatusList",
            "StatusList",
            "statusList",
            "items",
        ):
            candidate = data.get(key)
            if isinstance(candidate, list):
                rows = candidate
                break

    by_uid: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        uid = str(
            row.get("To_Account")
            or row.get("to_account")
            or row.get("UserID")
            or row.get("userID")
            or row.get("uid")
            or ""
        ).strip()
        if not uid:
            continue
        raw_status = row.get("Status")
        if raw_status is None:
            raw_status = row.get("status") or row.get("state")
        status, label, is_online = _presence_status(raw_status)
        by_uid[uid] = {
            "uid": uid,
            "status": status,
            "label": label,
            "is_online": is_online,
        }

    items = [
        by_uid.get(
            uid,
            {"uid": uid, "status": "unknown", "label": "状态未知", "is_online": None},
        )
        for uid in requested
    ]
    ok = bool(getattr(result, "ok", False))
    unknown_count = sum(1 for item in items if item.get("status") == "unknown")
    return {
        "ok": ok,
        "partial": unknown_count > 0,
        "unknown_count": unknown_count,
        "items": items,
        "list": items,
        "count": len(items),
        "message": "在线状态已更新" if ok else "在线状态暂时不可用",
    }


def RG(r: Any) -> Dict[str, Any]:
    gifts = N.normalize_gifts(getattr(r, "data", None))
    d = N.envelope(r, items=gifts)
    d["list"] = gifts
    return d


def RT(r: Any) -> Dict[str, Any]:
    tasks = N.normalize_tasks(getattr(r, "data", None))
    d = N.envelope(r, items=tasks)
    d["list"] = tasks
    return d


def _load_tasks(app: Any) -> Tuple[List[Dict[str, Any]], Any, Any]:
    """Read the authoritative task list with the APK's red-dot API as fallback."""
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="bbw-task") as pool:
        create_future = pool.submit(
            app.call, "createHotActivityList", uid=app.session.uid
        )
        have_future = pool.submit(
            app.call, "haveHotActivityList", uid=app.session.uid
        )
        create = create_future.result()
        have = have_future.result()
    items = N.normalize_tasks(create.data) if create.ok else []
    if not items and have.ok:
        items = N.normalize_tasks(have.data)
    return items, create, have


def _attach_chat_progress(
    items: List[Dict[str, Any]], load_sent: Optional[Callable[[], int]]
) -> None:
    """Keep the service counter separate from today's observed outbound messages."""
    candidates = [
        item for item in items
        if item.get("is_chat_task") and item.get("id") and item.get("total", 0) > 0
        and not (item.get("is_claimed") or item.get("is_inactive") or item.get("can_receive"))
    ]
    if not candidates or not callable(load_sent):
        return
    try:
        sent = load_sent()
    except Exception:
        LOGGER.warning("daily sent count unavailable", exc_info=True)
        return
    if type(sent) is not int or sent < 0:
        return
    for item in candidates:
        item["chat_sent_today"] = sent
        # This offers an explicit check, not a local award or progress override.
        item["can_check_chat_reward"] = sent >= item["total"]


def _moment_view_task_status(
    items: List[Dict[str, Any]], *, enabled: bool, task_id: str = ""
) -> Dict[str, Any]:
    """Return a single eligible task, or verify the same ID after a genuine view.

    Only the normalized provider list can establish eligibility. Missing targets,
    conflicting duplicates and unrelated rewards are not evidence of a task.
    This helper is deliberately pure: it never sends a view or claims a reward.
    """
    if not enabled:
        return {"state": "disabled"}
    candidates = {}
    seen = set()
    for item in items:
        key = str(item.get("id") or "").strip()
        if not key or key == "0" or (task_id and task_id != key):
            continue
        if key in seen:
            candidates.pop(key, None)
            continue
        seen.add(key)
        if not is_browse_task(item):
            continue
        try:
            total = float(item["total"])
            progress = float(item["progress"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if not (math.isfinite(total) and math.isfinite(progress) and total > 0 and progress >= 0):
            continue
        if item.get("is_claimed") or item.get("is_inactive") or item.get("claim_pending") or item.get("progress_known") is False:
            continue
        complete = item.get("can_receive") or progress >= total
        if complete and not task_id:
            continue
        candidates[key] = {
            "state": "completed" if complete else "active",
            "id": key,
            "remaining": 0 if complete else math.ceil(total - progress),
        }
    return next(iter(candidates.values()), {"state": "inactive"})


def _attach_task_snapshot(
    payload: Dict[str, Any],
    task_id: str,
    refreshed_items: Optional[List[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    items = list(refreshed_items or [])
    matches = [item for item in items if str(item.get("id") or "") == str(task_id)]
    task = matches[0] if len(matches) == 1 else None
    payload.update(
        items=items,
        list=items,
        count=len(items),
        task=task,
        verification="task_list_refreshed",
    )
    return task


def task_receive_envelope(
    result: Any,
    task_id: str,
    refreshed_items: Optional[List[Dict[str, Any]]] = None,
    *,
    submitted_task: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """A transport success, failed read or missing row is not a reward receipt."""
    payload = R(result)
    task = _attach_task_snapshot(payload, task_id, refreshed_items)
    raw = str(getattr(result, "raw", "") or "").strip().lower()
    message = str(getattr(result, "message", "") or "").strip()
    # A generic acknowledgement is not proof of credit, including when
    # the follow-up read timed out or the task disappeared.
    confirmations = {"领取成功", "奖励领取成功", "已领取"}
    receipt = payload["ok"] and (raw in confirmations or message in confirmations)
    if task and submitted_task:
        # A refreshed list can reuse the same numeric ID for another activity.
        # Do not render its status on the card that originated this request.
        if task_version(submitted_task) != task_version(task):
            task = payload["task"] = None
    if (task and task.get("is_claimed")) or receipt:
        payload.update(
            ok=True, code="", message="奖励已领取", error=None, outcome="claimed",
        )
        return payload

    detail = "请稍后更新进度，确认是否已领取。"
    if task and task.get("can_check_chat_reward"):
        detail = "发送记录已达标，任务进度尚未同步。请稍后更新进度。"
    payload.update(
        ok=False, outcome="unknown", code="TASK_CLAIM_UNCONFIRMED", message="领取结果待确认",
        error={"title": "领取结果待确认", "detail": detail, "action": "none"},
    )
    return payload


def _receive_task(
    app: Any, task_id: str, load_sent: Optional[Callable[[], int]],
    *, rewards: Optional[MomentRewards] = None,
) -> Dict[str, Any]:
    """Recheck the requested id. One explicit click can submit at most one claim."""
    payload: Dict[str, Any] = {"ok": False}
    try:
        current = read_task_list(app)
    except Exception:
        LOGGER.warning("pre-claim task list unavailable", exc_info=True)
        payload.update(code="TASK_UNAVAILABLE", error="暂时无法核对进度，尚未提交领取")
        return payload
    task = _attach_task_snapshot(payload, task_id, current)
    if not task or task["is_inactive"]:
        payload.update(code="TASK_CHANGED", error="任务已变化，请更新进度")
        return payload
    if task["is_claimed"]:
        payload.update(ok=True, message="该奖励已领取", outcome="claimed")
        return payload
    _attach_chat_progress([task], load_sent)
    if not (task["can_receive"] or task.get("can_check_chat_reward")):
        payload.update(code="TASK_NOT_READY", error="任务尚未达标，请更新进度")
        return payload

    if isinstance(rewards, MomentRewards):
        try:
            return rewards.claim(app, task, lambda: _submit_task(app, task), automatic=False)
        except Exception:
            LOGGER.warning("task reward decision unavailable", exc_info=True)
            return {"ok": False, "outcome": "unknown", "message": "请稍后更新进度，确认领取结果"}
    return _submit_task(app, task)


def _submit_task(
    app: Any, task: Dict[str, Any], *, deadline: Optional[RequestDeadline] = None
) -> Dict[str, Any]:
    # The provider alone decides and issues rewards. Never submit a count,
    # synthesize chat events or retry a write after an ambiguous response.
    task_id = task["id"]
    options = {"_deadline": deadline} if deadline is not None else {}
    try:
        result = app.call("receiveHotActivityList", id=task_id, **options)
    except Exception:
        LOGGER.warning("task claim unconfirmed", exc_info=True)
        result = None
    try:
        refreshed = read_task_list(app, deadline)
    except Exception:
        LOGGER.warning("post-claim task list unavailable", exc_info=True)
        refreshed = []
    if task.get("chat_sent_today") is not None:
        _attach_chat_progress(refreshed, lambda: task["chat_sent_today"])
    return task_receive_envelope(result, task_id, refreshed, submitted_task=task)


def _enrich_session_profile(web_user: Any, result: Any = None) -> Optional[Dict[str, Any]]:
    """Fill placeholder login names/avatars from the authoritative profile API."""
    try:
        current_uid = str(web_user.app.session.uid or "")
        if result is None:
            result = web_user.app.profile.get_me()
        row = profile_service.own_record(result, current_uid)
        profile = N.normalize_user(row) if row else None
        if (not profile or str(profile.get("id") or "") != current_uid
                or str(web_user.app.session.uid or "") != current_uid):
            return None
        nickname = str(profile.get("nickname") or "").strip()
        if nickname and nickname not in {current_uid, "用户", "游客"}:
            web_user.app.session.nickname = nickname
        if profile.get("avatar"):
            web_user.app.session.portrait = str(profile["avatar"])
        web_user.persist()
        return profile
    except Exception:
        return None


def _clean_profile_region(value: Any) -> str:
    region = str(value or "").strip()
    if region.lower() in {"", "0", "none", "null", "undefined"}:
        return ""
    if region in {"不限", "未知", "未设置", "暂未设置", "—", "-"}:
        return ""
    return region


def _profile_region(source: Any, current_uid: str = "") -> str:
    """Read the account's saved region without using browser geolocation.

    APK v154's 同城 tab uses ``UserInfoList.getRegion()``. Prefer the exact
    raw profile field, then fall back to the normalized current-user profile.
    """
    if isinstance(source, str):
        try:
            source = json.loads(source)
        except Exception:
            return ""
    if isinstance(source, dict):
        for key in ("region", "real_region", "realRegion", "user_region", "userRegion"):
            region = _clean_profile_region(source.get(key))
            if region:
                return region
        for key in ("user", "userinfo", "userInfo", "userInfoList", "profile", "data", "json_obj"):
            nested = source.get(key)
            if isinstance(nested, (dict, list, str)):
                region = _profile_region(nested, current_uid)
                if region:
                    return region
        province = _clean_profile_region(source.get("province") or source.get("real_province"))
        city = _clean_profile_region(source.get("city") or source.get("area"))
        if province and city:
            return city if province in city or "-" in city else f"{province}-{city}"
        if city or province:
            return city or province
        return _clean_profile_region(source.get("address"))
    if isinstance(source, list):
        current = str(current_uid or "")
        ordered = sorted(
            source,
            key=lambda item: 0
            if isinstance(item, dict)
            and current
            and str(item.get("id") or item.get("uid") or item.get("userId") or "") == current
            else 1,
        )
        for item in ordered:
            region = _profile_region(item, current)
            if region:
                return region
    normalized = N.normalize_user(source)
    return _clean_profile_region((normalized or {}).get("city"))


def _nearby_location_missing() -> Dict[str, Any]:
    title = "无法显示附近动态"
    detail = "当前用户资料中没有地区信息。请先在官方客户端完善所在地后再查看附近动态。"
    return {
        "ok": False,
        "code": "PROFILE_LOCATION_MISSING",
        "message": title,
        "error": {
            "title": title,
            "detail": detail,
            "action": "none",
            "code": "PROFILE_LOCATION_MISSING",
            "message": title,
        },
        "items": [],
        "list": [],
        "count": 0,
        "location_required": True,
    }


DISCOVERY_AGE_RANGES: Dict[str, Tuple[Optional[int], Optional[int]]] = {
    "不限": (None, None),
    "": (None, None),
    "18-24": (18, 24),
    "25-34": (25, 34),
    "35-44": (35, 44),
    "45+": (45, None),
}
NEARBY_RADIUS_KM = 100.0


def _discovery_gender(value: Any) -> str:
    gender = str(value or "不限").strip()
    return gender if gender in N.MATCH_GENDERS else ""


def _discovery_property(value: Any) -> str:
    property_ = str(value or "不限").strip()
    return property_ if property_ == "不限" or property_ in N.MATCH_PROPERTIES else ""


def _discovery_age_range(value: Any) -> Optional[Tuple[Optional[int], Optional[int]]]:
    return DISCOVERY_AGE_RANGES.get(str(value or "不限").strip())


def _numeric_age(value: Any) -> Optional[int]:
    digits = "".join(char for char in str(value or "") if char.isdigit())
    if not digits:
        return None
    age = int(digits)
    return age if 1 <= age <= 120 else None


def _normalized_gender(value: Any) -> str:
    raw = str(value or "").strip().casefold()
    if raw in {"男", "male", "m", "1"}:
        return "男"
    if raw in {"女", "female", "f", "2"}:
        return "女"
    return str(value or "").strip()


def _filter_discovery_users(
    items: List[Dict[str, Any]],
    *,
    current_uid: str,
    gender: str,
    property_: str,
    age_range: Tuple[Optional[int], Optional[int]],
) -> List[Dict[str, Any]]:
    minimum_age, maximum_age = age_range
    filtered: List[Dict[str, Any]] = []
    for item in items:
        if str(item.get("id") or "") == current_uid:
            continue
        if gender != "不限" and _normalized_gender(item.get("sex")) != gender:
            continue
        if property_ != "不限" and str(item.get("property") or "").strip() != property_:
            continue
        if minimum_age is not None or maximum_age is not None:
            age = _numeric_age(item.get("age"))
            if age is None:
                continue
            if minimum_age is not None and age < minimum_age:
                continue
            if maximum_age is not None and age > maximum_age:
                continue
        filtered.append(item)
    return filtered


def _city_key(value: Any) -> str:
    region = _clean_profile_region(value).casefold()
    for separator in ("/", "|", ",", "，", "-"):
        if separator in region:
            region = region.split(separator)[-1]
    region = "".join(region.split())
    for suffix in ("特别行政区", "自治州", "地区", "盟", "市"):
        if region.endswith(suffix) and len(region) > len(suffix):
            region = region[: -len(suffix)]
            break
    return region


def _same_city(left: Any, right: Any) -> bool:
    left_key = _city_key(left)
    right_key = _city_key(right)
    if not left_key or not right_key:
        return False
    return left_key == right_key or left_key in right_key or right_key in left_key


def _custom_city(value: Any) -> str:
    city = str(value or "").strip()
    if not city:
        return ""
    if len(city) > 40 or any(ord(char) < 32 for char in city):
        return ""
    return city


def _coordinate(value: Any, minimum: float, maximum: float) -> Optional[float]:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or not minimum <= number <= maximum:
        return None
    return number


def _profile_coordinates(source: Any) -> Optional[Tuple[float, float]]:
    if isinstance(source, str):
        try:
            source = json.loads(source)
        except Exception:
            return None
    if isinstance(source, dict):
        latitude = _coordinate(
            source.get("latitude") or source.get("lat") or source.get("poi_lat"),
            -90.0,
            90.0,
        )
        longitude = _coordinate(
            source.get("longitude")
            or source.get("lng")
            or source.get("lon")
            or source.get("poi_lng"),
            -180.0,
            180.0,
        )
        if latitude is not None and longitude is not None:
            return latitude, longitude
        for key in ("user", "userinfo", "userInfo", "userInfoList", "profile", "data", "json_obj"):
            nested = source.get(key)
            if isinstance(nested, (dict, list, str)):
                coordinates = _profile_coordinates(nested)
                if coordinates is not None:
                    return coordinates
    elif isinstance(source, list):
        for item in source:
            coordinates = _profile_coordinates(item)
            if coordinates is not None:
                return coordinates
    return None


def _raw_user_coordinates(data: Any) -> Dict[str, Tuple[float, float]]:
    coordinates: Dict[str, Tuple[float, float]] = {}
    for row in N.extract_list(data):
        user = N.normalize_user(row) or {}
        uid = str(user.get("id") or "")
        point = _profile_coordinates(row)
        if uid and point is not None:
            coordinates[uid] = point
    return coordinates


def _distance_km(left: Tuple[float, float], right: Tuple[float, float]) -> float:
    lat1, lon1 = (math.radians(value) for value in left)
    lat2, lon2 = (math.radians(value) for value in right)
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    value = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return 6371.0088 * 2 * math.asin(min(1.0, math.sqrt(value)))


def _with_discovery_distance(item: Dict[str, Any], distance_km: float) -> Dict[str, Any]:
    updated = dict(item)
    distance = f"{distance_km:.1f} 公里" if distance_km < 10 else f"{distance_km:.0f} 公里"
    updated["distance"] = distance
    parts = [
        f"UID {updated.get('id')}" if updated.get("id") else "",
        str(updated.get("role") or ""),
        str(updated.get("city") or ""),
        distance,
        str(updated.get("signature") or "")[:24],
    ]
    updated["subtitle"] = " · ".join(part for part in parts if part)
    return updated


def _current_profile_region(web_user: Any) -> str:
    app = web_user.app
    current_uid = str(app.session.uid or "")
    raw_user = getattr(app.session, "raw_user", {}) or {}
    region = _profile_region(raw_user, current_uid)
    if region:
        return region
    profile = _enrich_session_profile(web_user)
    raw_user = getattr(app.session, "raw_user", {}) or {}
    return _profile_region(raw_user, current_uid) or _profile_region(profile, current_uid)


def _nearby_people_location_missing(capabilities: Dict[str, bool]) -> Dict[str, Any]:
    return {
        "ok": False,
        "code": "NEARBY_LOCATION_REQUIRED",
        "message": "需要获取位置信息",
        "error": {
            "title": "需要获取位置信息",
            "detail": "资料中没有配置城市，请允许浏览器获取当前位置后继续。",
            "action": "request_location",
            "code": "NEARBY_LOCATION_REQUIRED",
            "message": "需要获取位置信息",
        },
        "items": [],
        "list": [],
        "count": 0,
        "location_required": True,
        "capabilities": capabilities,
    }


ENTITY_NORMALIZERS = {
    "slide": N.normalize_slides,
    "topic": N.normalize_topics,
    "post": N.normalize_posts,
    "comment": N.normalize_comments,
    "room": N.normalize_rooms,
    "song": N.normalize_songs,
    "bottle": N.normalize_bottles,
    "sticker": N.normalize_stickers,
    "conversation": N.normalize_conversations,
    "message": N.normalize_messages,
}


def RE(r: Any, entity: str) -> Dict[str, Any]:
    """Normalize one product entity type without coercing it into a user card."""
    normalizer = ENTITY_NORMALIZERS[entity]
    items = normalizer(getattr(r, "data", None))
    d = N.envelope(r, items=items)
    d["list"] = items
    d["entity"] = entity
    d["status"] = getattr(r, "status", 0)
    return d


def _is_html_protocol_result(result: Any) -> bool:
    headers = getattr(result, "headers", None)
    content_type = ""
    if isinstance(headers, dict):
        content_type = str(
            headers.get("content-type") or headers.get("Content-Type") or ""
        ).lower()
    prefix = str(getattr(result, "raw", "") or "").lstrip()[:256].lower()
    return "text/html" in content_type or prefix.startswith(("<!doctype html", "<html"))


def _profile_cache_hit(entry: Any, now: float, ttl: float) -> Optional[Mapping[str, Any]]:
    if not isinstance(entry, tuple) or len(entry) != 2:
        return None
    timestamp, profile = entry
    if not isinstance(timestamp, (int, float)) or not 0 <= now - timestamp < ttl:
        return None
    return profile if isinstance(profile, Mapping) else None


def _profile_recent_miss(entry: Any, now: float) -> bool:
    return (isinstance(entry, tuple) and len(entry) == 2 and entry[1] is None
            and isinstance(entry[0], (int, float))
            and 0 <= now - entry[0] < PROFILE_CACHE_ERROR_TTL_SEC)


def _profile_hides_presence(profile: Optional[Mapping[str, Any]]) -> bool:
    return bool(profile and any(_as_bool(profile.get(key)) for key in (
        "hideOnlineStatus", "hide_online", "hideOnline",
    )))


def _cached_profile(
    app: Any,
    uid: str,
    cache: Dict[str, tuple[float, Optional[Dict[str, Any]]]],
    *,
    fetch_on_miss: bool = True,
) -> Optional[Dict[str, Any]]:
    """Read one display profile through a short per-session cache."""
    target = str(uid or "").strip()
    if not target:
        return None
    now = time.monotonic()
    cached = cache.get(target)
    if (isinstance(cached, tuple) and len(cached) == 2
            and isinstance(cached[0], (int, float))
            and (cached[1] is None or isinstance(cached[1], Mapping))):
        cached_at, profile = cached
        ttl = PROFILE_CACHE_TTL_SEC if profile else PROFILE_CACHE_ERROR_TTL_SEC
        if 0 <= now - cached_at < ttl:
            return dict(profile) if profile else None
    if not fetch_on_miss:
        return None
    profile: Optional[Dict[str, Any]] = None
    try:
        result = app.profile.get_user(target)
        if getattr(result, "ok", False):
            profiles = N.normalize_users(getattr(result, "data", None))
            profile = _profile_for_uid(profiles, target)
    except Exception:
        profile = None
    cache[target] = (now, dict(profile) if profile else None)
    if len(cache) > 200:
        oldest = min(cache, key=lambda key: cache[key][0])
        if oldest != target:
            cache.pop(oldest, None)
    return dict(profile) if profile else None


def conversation_envelope(
    app: Any,
    result: Any,
    profile_cache: Optional[
        Dict[str, tuple[float, Optional[Dict[str, Any]]]]
    ] = None,
) -> Dict[str, Any]:
    """Attach cached peer display data without delaying the conversation summary."""
    payload = RE(result, "conversation")
    payload["source"] = "history"
    observed_at = time.time()
    for item in payload["items"]:
        item.setdefault("source", "history")
        item["unread_observed_at"] = observed_at
        item["unread_authoritative"] = True
        if item.get("last_message") and not item.get("preview_timestamp"):
            item["preview_source"] = item.get("source") or "history"
            item["preview_authoritative"] = False
            item["preview_timestamp_inferred"] = True
    cache = profile_cache if profile_cache is not None else {}
    _attach_cached_conversation_profiles(app, payload["items"], cache)
    payload["list"] = payload["items"]
    return payload


def _attach_cached_conversation_profiles(
    app: Any,
    items: List[Dict[str, Any]],
    cache: Dict[str, tuple[float, Optional[Dict[str, Any]]]],
) -> None:
    for item in items:
        peer = str(item.get("peer_id") or item.get("conversation_user") or "").strip()
        if not peer:
            continue
        profile = _cached_profile(app, peer, cache, fetch_on_miss=False)
        if not profile:
            continue
        avatar = str(profile.get("avatar") or profile.get("portrait") or "")
        avatar_fallback = str(
            profile.get("avatar_fallback")
            or profile.get("avatarFallback")
            or ""
        )
        if avatar:
            item["avatar"] = avatar
        if avatar_fallback:
            item["avatar_fallback"] = avatar_fallback
        current_name = str(item.get("nickname") or "").strip()
        profile_name = str(profile.get("nickname") or profile.get("name") or "").strip()
        profile_name_resolved = bool(
            profile_name
            and profile_name not in {"用户", "游客", peer, f"用户 {peer}"}
        )
        if profile_name_resolved:
            item["nickname"] = profile_name
        elif not current_name or current_name in {"用户", "游客", peer, f"用户 {peer}"}:
            item["nickname"] = peer
        existing_user = item.get("user") if isinstance(item.get("user"), dict) else {}
        user = {**existing_user, **profile}
        if _profile_hides_presence(user):
            user["hide_online"] = "1"
            for field in ("is_online", "isOnline", "online", "last_seen_at", "lastSeenAt"):
                user.pop(field, None)
        item["user"] = user
        item["profile_resolved"] = bool(
            (avatar or avatar_fallback) and profile_name_resolved
        )


def _jd_dependency_call(
    method: Any,
    *args: Any,
    provider: str,
    domain: str,
    breakers: Any = None,
    timeout: Optional[float] = None,
    deadline: Any = None,
    request_id: str = "",
    **kwargs: Any,
) -> Any:
    """Call a JD read method while tolerating older injected signatures.

    Production adapters accept the interactive ``timeout``/``deadline``
    budget, but small test doubles and pre-v162 adapters often expose a
    parameterless ``conversations()``.  Inspect the signature before passing
    budget keywords; this avoids a spurious fallback to TIM while retaining
    circuit-breaker accounting.
    """

    effective_timeout = timeout
    effective_deadline = deadline
    budget = _budget_kwargs(timeout, deadline)
    if budget:
        try:
            signature = inspect.signature(method)
            signature.bind(*args, **kwargs, **budget)
        except TypeError:
            effective_timeout = None
            effective_deadline = None
        except (ValueError, AttributeError):
            # Builtins/proxies with no inspectable signature: do not risk a
            # keyword mismatch; the adapter's own timeout remains in force.
            effective_timeout = None
            effective_deadline = None
    return _dependency_call(
        method,
        *args,
        provider=provider,
        domain=domain,
        breakers=breakers,
        timeout=effective_timeout,
        deadline=effective_deadline,
        request_id=request_id,
        **kwargs,
    )


_JD_STICKERS_CACHE: Tuple[float, Optional[Dict[str, Any]]] = (0.0, None)
_JD_STICKERS_CACHE_TTL_SEC = 600.0


def _warm_jd_conversation_profiles(
    client: Any,
    peers: List[str],
    cache: Dict[str, tuple[float, Optional[Dict[str, Any]]]],
    *,
    call_timeout: Optional[float],
    deadline: Any,
    breakers: Any,
    request_id: str,
) -> None:
    """One optional display-only call, scoped to already known conversation peers."""
    batch_method = getattr(client, "users_batch", None)
    if not callable(batch_method) or not peers or getattr(deadline, "expired", False):
        return
    started = time.monotonic()
    missing: List[str] = []
    for uid in dict.fromkeys(peers):
        if not uid.isdigit():
            continue
        previous = cache.get(uid)
        if _profile_cache_hit(previous, started, PROFILE_CACHE_TTL_SEC):
            continue
        if _profile_recent_miss(previous, started):
            continue
        missing.append(uid)
        if len(missing) >= 60:
            break
    if not missing:
        return
    try:
        timeout = min(float(call_timeout or 2.5), 2.5)
        if isinstance(deadline, RequestDeadline):
            timeout = deadline.remaining(timeout)
            if timeout <= 0:
                return
        result = _jd_dependency_call(
            batch_method,
            missing,
            provider="jd-chat",
            domain="profile",
            breakers=breakers,
            timeout=timeout,
            deadline=deadline,
            request_id=request_id,
        )
        if not jd_messages.result_ok(result):
            return
        raw = jd_messages.result_data(result)
        if isinstance(raw, Mapping):
            raw = raw.get("data") or raw.get("items") or raw.get("list") or raw
        rows = raw if isinstance(raw, (list, tuple)) else jd_messages.collection_rows(raw)
        received: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            uid = jd_messages.uid(jd_messages.first(row, ("id", "userId", "user_id", "uid")))
            if uid not in missing:
                continue
            nickname = jd_messages.message_text(jd_messages.first(row, ("nickname", "name", "userName"), ""))
            avatar = str(jd_messages.first(row, ("avatar", "portrait", "faceUrl"), "") or "").strip()
            hidden = _profile_hides_presence(row)
            if nickname or avatar or hidden:
                received[uid] = {"uid": uid, "id": uid, "nickname": nickname, "avatar": avatar}
                if hidden:
                    received[uid]["hide_online"] = "1"
        fetched = time.monotonic()
        for uid in missing:
            previous = cache.get(uid)
            if (isinstance(previous, tuple) and len(previous) == 2
                    and isinstance(previous[0], (int, float)) and previous[0] > started):
                continue  # A parallel profile/presence read supplied a newer row.
            profile = received.get(uid)
            cache[uid] = (fetched, profile)
        if len(cache) > 200:
            snapshots = list(cache.items())
            for key, value in sorted(snapshots, key=lambda pair: pair[1][0])[:len(snapshots) - 200]:
                if cache.get(key) is value:
                    cache.pop(key, None)
    except Exception:
        # Display data must never turn a successful IM snapshot into a failure.
        return


def _jd_recent_conversation_envelope(
    app: Any,
    client: Any,
    account_uid: str,
    profile_cache: Optional[
        Dict[str, tuple[float, Optional[Dict[str, Any]]]]
    ] = None,
    *,
    deadline: Any = None,
    call_timeout: Optional[float] = None,
    breakers: Any = None,
    request_id: str = "",
    activity_since: Optional[float] = None,
    fetch_profiles: bool = True,
) -> Dict[str, Any]:
    """Fetch JD conversations and enrich the normalized rows with cached profiles."""

    method = getattr(client, "conversations", None)
    if not callable(method):
        raise RuntimeError("JD conversations endpoint unavailable")
    # History fans out per peer. Its circuit must not block the single
    # recovery probe for the whole list (or be reset by a healthy list).
    result = _jd_dependency_call(
        method,
        provider="jd-chat",
        domain="im-list",
        breakers=breakers,
        timeout=call_timeout,
        deadline=deadline,
        request_id=request_id,
    )
    envelope = jd_conversations.conversation_envelope(
        result, account_uid, observed_at=time.time(), activity_since=activity_since,
    )
    items = envelope["items"]
    cache = profile_cache if profile_cache is not None else {}
    _attach_cached_conversation_profiles(app, items, cache)
    if fetch_profiles:
        missing = [
            str(item.get("peer_id") or "")
            for item in items[:60]
            if not item.get("avatar") or str(item.get("nickname") or "").strip() in {
                "", "用户", "游客", item.get("peer_id"), f"用户 {item.get('peer_id')}"
            }
        ]
        if missing:
            _warm_jd_conversation_profiles(
                client, missing, cache, call_timeout=call_timeout, deadline=deadline,
                breakers=breakers, request_id=request_id,
            )
            _attach_cached_conversation_profiles(app, items, cache)
    return envelope


# Short alias used by a few integrations/tests that call the provider
# normalizer directly.
_jd_conversation_envelope = _jd_recent_conversation_envelope


def _user_im_authority_provider(user: Any) -> str:
    if user is None:
        return ""
    if str(getattr(user, "authentication_source", "") or "").strip().lower() == "local":
        return ""
    jd_chat = getattr(getattr(user, "native", None), "jd_chat", None)
    if jd_chat is not None and callable(getattr(jd_chat, "conversations", None)):
        return "jd-chat"
    return ""


def _remember_jd_reads(user: Any, confirmed: Mapping[str, int]) -> None:
    """Keep the session monotonic even when list, send and read overlap."""
    if not confirmed:
        return
    with getattr(user, "lock", None) or nullcontext():
        positions = getattr(user, "jd_read_sequences", None)
        if not isinstance(positions, dict):
            positions = {}
            setattr(user, "jd_read_sequences", positions)
        for peer, seq in confirmed.items():
            if seq > provider_sequence(positions.get(peer)):
                positions[peer] = seq


def _remember_confirmed_send(user: Any, peer: str) -> None:
    """Never promote an upload, failed validation or a pending write to a conversation."""
    with getattr(user, "lock", None) or nullcontext():
        dismissed = getattr(user, "jd_dismissed_peers", None)
        if isinstance(dismissed, dict):
            dismissed.pop(peer, None)
        if getattr(user, "conversation_message_peers", None) is None:
            user.conversation_message_peers = set()
        user.conversation_message_peers.add(peer)


def _tim_c2c_unread_counts(
    client: Any,
    account_uid: str,
    peers: List[str],
    *,
    deadline: Any = None,
    call_timeout: Optional[float] = None,
    breakers: Any = None,
    request_id: str = "",
) -> Dict[str, int]:
    method = getattr(client, "c2c_unread_counts", None)
    normalized = list(
        dict.fromkeys(
            str(peer or "").strip()
            for peer in peers
            if str(peer or "").strip()
            and str(peer or "").strip() != account_uid
        )
    )[:500]
    if not callable(method) or not account_uid or not normalized:
        return {}
    counts: Dict[str, int] = {}
    for offset in range(0, len(normalized), 100):
        result = _dependency_call(
            method,
            account_uid,
            normalized[offset : offset + 100],
            provider="tim",
            domain="im-read",
            breakers=breakers,
            timeout=call_timeout,
            deadline=deadline,
            request_id=request_id,
        )
        if not getattr(result, "ok", False):
            continue
        data = getattr(result, "data", None)
        data = data if isinstance(data, Mapping) else {}
        rows = data.get("C2CUnreadMsgNumList")
        rows = rows if isinstance(rows, list) else []
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            peer = str(row.get("Peer_Account") or "").strip()
            if peer:
                try:
                    counts[peer] = max(0, int(row.get("C2CUnreadMsgNum") or 0))
                except (TypeError, ValueError, OverflowError):
                    counts[peer] = 0
    return counts


def _tim_apply_outgoing_read_state(
    items: List[Dict[str, Any]],
    *,
    account_uid: str,
    peer_uid: str,
    unread_count: Optional[int],
) -> None:
    if unread_count is None:
        return
    outgoing = [
        item
        for item in items
        if str(item.get("from") or item.get("from_user_id") or "") == account_uid
        and str(item.get("to") or item.get("to_user_id") or "") == peer_uid
    ]
    read_count = max(0, len(outgoing) - max(0, int(unread_count)))
    for index, item in enumerate(outgoing):
        is_read = index < read_count
        item["is_peer_read"] = is_read
        item["read_state"] = "read" if is_read else "unread"


def _tim_recent_conversation_envelope(
    app: Any,
    client: Any,
    account_uid: str,
    profile_cache: Optional[
        Dict[str, tuple[float, Optional[Dict[str, Any]]]]
    ] = None,
    *,
    max_pages: int = 5,
    deadline: Any = None,
    call_timeout: Optional[float] = None,
    breakers: Any = None,
    request_id: str = "",
    activity_since: Optional[float] = None,
) -> Dict[str, Any]:
    normalized_activity_since: Optional[float] = None
    if activity_since is not None:
        try:
            normalized_activity_since = float(activity_since)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("invalid conversation activity boundary") from None
        if (
            not math.isfinite(normalized_activity_since)
            or normalized_activity_since <= 0
        ):
            raise ValueError("invalid conversation activity boundary")
    timestamp = 0
    start_index = 0
    top_timestamp = 0
    top_start_index = 0
    rows: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    previous_cursor: Optional[Tuple[int, int, int, int]] = None
    if _is_tim_rest_suspended():
        raise RuntimeError("TIM service suspended")
    observed_at = time.time()
    snapshot_complete = False
    for _page in range(max(1, min(int(max_pages), 10))):
        result = _dependency_call(
            client.recent_contacts,
            account_uid,
            timestamp=timestamp,
            start_index=start_index,
            top_timestamp=top_timestamp,
            top_start_index=top_start_index,
            provider="tim",
            domain="im-list",
            breakers=breakers,
            timeout=call_timeout,
            deadline=deadline,
            request_id=request_id,
        )
        if not getattr(result, "ok", False):
            _note_tim_rest_result_failure(result)
            raise RuntimeError("TIM recent contacts unavailable")
        data = getattr(result, "data", None)
        data = data if isinstance(data, Mapping) else {}
        session_items = data.get("SessionItem")
        session_items = session_items if isinstance(session_items, list) else []
        page_activity_times: List[float] = []
        for raw in session_items:
            if not isinstance(raw, Mapping):
                continue
            if str(raw.get("Type") or "").strip().lower() not in {"1", "c2c"}:
                continue
            peer = str(raw.get("To_Account") or "").strip()
            activity_time = epoch_seconds(raw.get("MsgTime"))
            if activity_time:
                page_activity_times.append(activity_time)
            if (
                normalized_activity_since is not None
                and activity_time < normalized_activity_since
            ):
                continue
            if (
                not peer
                or peer == account_uid
                or peer in seen
                or len(peer) > 128
                or any(ord(char) < 33 for char in peer)
            ):
                continue
            seen.add(peer)
            rows.append(
                {
                    "id": f"C2C{peer}",
                    "peer_id": peer,
                    "conversation_user": peer,
                    "timestamp": raw.get("MsgTime"),
                    "activity_sequence": raw.get("MsgSeq"),
                    "unread_count": raw.get("UnreadMsgNum") or 0,
                    "unread_observed_at": observed_at,
                    "unread_authoritative": True,
                    "source": "tim_rest",
                }
            )
        if int(data.get("CompleteFlag") or 0) == 1:
            snapshot_complete = normalized_activity_since is None
            break
        if normalized_activity_since is not None and page_activity_times:
            # Pinned contacts can make the final row older than rows on the
            # following page. Stop only after the whole page is older than the
            # boundary; a mixed page cannot prove that later pages are stale.
            if max(page_activity_times) < normalized_activity_since:
                break
        cursor = (
            max(0, int(data.get("TimeStamp") or timestamp)),
            max(0, int(data.get("StartIndex") or start_index)),
            max(0, int(data.get("TopTimeStamp") or top_timestamp)),
            max(0, int(data.get("TopStartIndex") or top_start_index)),
        )
        if not session_items or cursor == previous_cursor:
            break
        previous_cursor = cursor
        timestamp, start_index, top_timestamp, top_start_index = cursor

    rows.sort(
        key=lambda item: epoch_seconds(item.get("timestamp")),
        reverse=True,
    )
    items = N.normalize_conversations(rows)
    unread_counts = _tim_c2c_unread_counts(
        client,
        account_uid,
        [str(item.get("peer_id") or "") for item in items],
        deadline=deadline,
        call_timeout=call_timeout,
        breakers=breakers,
        request_id=request_id,
    )
    for item in items:
        item["source"] = "tim_rest"
        peer = str(item.get("peer_id") or "")
        if peer in unread_counts:
            item["unread_count"] = unread_counts[peer]
        item["unread_observed_at"] = observed_at
        item["unread_authoritative"] = True
    cache = profile_cache if profile_cache is not None else {}
    _attach_cached_conversation_profiles(app, items, cache)
    return {
        "ok": True,
        "items": items,
        "list": items,
        "count": len(items),
        "entity": "conversation",
        "status": 200,
        "source": "tim_rest",
        # Only a server-side cursor that explicitly reached CompleteFlag=1 can
        # prove the account's existing-conversation snapshot is complete.  The
        # persistence layer uses this marker for the retirement readiness gate;
        # browser archives and truncated TIM pages never set it.
        "snapshot_complete": snapshot_complete,
    }


def _tim_message_sort_key(item: Mapping[str, Any]) -> Tuple[float, int, str]:
    return (
        epoch_seconds(item.get("timestamp") or item.get("time")),
        provider_sequence(
            item.get("sequence") or item.get("msg_sequence") or item.get("MsgSeq")
        ),
        str(item.get("msg_key") or item.get("id") or ""),
    )


def _tim_roaming_message_envelope(
    client: Any,
    account_uid: str,
    peer_uid: str,
    *,
    max_messages: int = 200,
    retention_days: int = 180,
    around_time: Optional[int] = None,
    before_time: Optional[int] = None,
    include_read_state: bool = True,
    deadline: Any = None,
    call_timeout: Optional[float] = None,
    breakers: Any = None,
    request_id: str = "",
) -> Dict[str, Any]:
    now_epoch = int(time.time())
    if around_time is not None and int(around_time) > 0:
        center = int(around_time)
        min_time = max(0, center - 5)
        max_time = center + 5
    else:
        min_time = now_epoch - max(1, int(retention_days)) * 86400
        max_time = (
            min(now_epoch + 60, max(0, int(before_time)))
            if before_time is not None and int(before_time) > 0
            else now_epoch + 60
        )
    if max_time < min_time:
        return {
            "ok": True,
            "items": [],
            "list": [],
            "count": 0,
            "entity": "message",
            "status": 200,
            "source": "tim_rest",
            "has_more": False,
            "next_before": "",
        }
    if _is_tim_rest_suspended():
        raise RuntimeError("TIM service suspended")
    page_limit = max(1, (max(1, int(max_messages)) + 99) // 100)
    raw_items: List[Dict[str, Any]] = []
    for sender, recipient in ((peer_uid, account_uid), (account_uid, peer_uid)):
        last_msg_key = ""
        for _page in range(page_limit):
            result = _dependency_call(
                client.roaming_messages,
                sender,
                recipient,
                min_time=min_time,
                max_time=max_time,
                max_count=min(100, max(1, int(max_messages))),
                last_msg_key=last_msg_key,
                provider="tim",
                domain="im-read",
                breakers=breakers,
                timeout=call_timeout,
                deadline=deadline,
                request_id=request_id,
            )
            if not getattr(result, "ok", False):
                _note_tim_rest_result_failure(result)
                raise RuntimeError("TIM roaming messages unavailable")
            data = getattr(result, "data", None)
            data = data if isinstance(data, Mapping) else {}
            page_items = data.get("MsgList")
            page_items = page_items if isinstance(page_items, list) else []
            raw_items.extend(dict(item) for item in page_items if isinstance(item, Mapping))
            next_key = str(data.get("LastMsgKey") or "").strip()[:256]
            if int(data.get("Complete") or 0) == 1 or not page_items or not next_key:
                break
            if next_key == last_msg_key:
                break
            last_msg_key = next_key

    by_identity: Dict[str, Dict[str, Any]] = {}
    for item in N.normalize_messages(raw_items):
        identity = str(item.get("msg_key") or item.get("id") or "").strip()
        if not identity:
            identity = hashlib.sha256(
                json.dumps(item, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest()
        by_identity[identity] = item
    items = sorted(by_identity.values(), key=_tim_message_sort_key)[
        -max(1, int(max_messages)):
    ]
    # The peer's unread count is global to the conversation.  Subtracting it
    # from an older, before-filtered page would falsely mark the tail of that
    # page unread even when the unread messages are on a newer page.
    if include_read_state and before_time is None and around_time is None:
        unread_counts = _tim_c2c_unread_counts(
            client,
            peer_uid,
            [account_uid],
            deadline=deadline,
            call_timeout=call_timeout,
            breakers=breakers,
            request_id=request_id,
        )
        _tim_apply_outgoing_read_state(
            items,
            account_uid=account_uid,
            peer_uid=peer_uid,
            unread_count=unread_counts.get(account_uid),
        )
    oldest_time = (
        int(
            epoch_seconds(
                items[0].get("timestamp") or items[0].get("time")
            )
        )
        if items
        else 0
    )
    return {
        "ok": True,
        "items": items,
        "list": items,
        "count": len(items),
        "entity": "message",
        "status": 200,
        "source": "tim_rest",
        "has_more": len(items) >= max(1, int(max_messages)),
        "next_before": str(oldest_time) if oldest_time > 0 else "",
    }


def _batch_cached_profiles(
    app: Any,
    uids: List[str],
    cache: Dict[str, tuple[float, Optional[Dict[str, Any]]]],
    *,
    coordinator: Any = None,
    account_key: str = "",
    budget_seconds: float = 0.0,
    call_timeout: Optional[float] = None,
    max_sync: int = 12,
    force_refresh: bool = False,
    breakers: Any = None,
    request_id: str = "",
    details: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    targets = list(
        dict.fromkeys(
            str(uid or "").strip() for uid in uids if str(uid or "").strip()
        )
    )
    resolved: Dict[str, Optional[Dict[str, Any]]] = {}
    missing: List[str] = []
    now = time.monotonic()
    for uid in targets:
        cached = cache.get(uid)
        if cached:
            cached_at, profile = cached
            ttl = PROFILE_CACHE_TTL_SEC if profile else PROFILE_CACHE_ERROR_TTL_SEC
            age = max(0.0, now - cached_at)
            refresh_allowed = bool(
                force_refresh and age >= PROFILE_CACHE_REFRESH_MIN_AGE_SEC
            )
            if age < ttl and not refresh_allowed:
                resolved[uid] = dict(profile) if profile else None
                continue
        missing.append(uid)
    pending: List[str] = []
    saturated: List[str] = []
    if missing and coordinator is not None and budget_seconds > 0:
        batch = coordinator.fetch_many(
            account_key=account_key or str(getattr(app.session, "uid", "") or ""),
            uids=missing,
            fetcher=lambda uid: _fetch_social_profile(
                app,
                uid,
                timeout=call_timeout,
                breakers=breakers,
                request_id=request_id,
            ),
            budget_seconds=budget_seconds,
            max_sync=max_sync,
        )
        cached_at = time.monotonic()
        for uid, profile in batch.completed.items():
            resolved[uid] = profile
            cache[uid] = (cached_at, dict(profile) if profile else None)
        pending = list(batch.pending)
        saturated = list(batch.saturated)
    elif missing:
        admitted = missing[: max(0, int(max_sync))]
        pending = list(missing[len(admitted) :])
        if admitted:
            with ThreadPoolExecutor(
                max_workers=min(4, len(admitted)),
                thread_name_prefix="bbw-profile-batch",
            ) as pool:
                profiles = measured_pool_map(pool, lambda uid: _fetch_social_profile(app, uid), admitted)
            cached_at = time.monotonic()
            for uid, profile in zip(admitted, profiles):
                resolved[uid] = profile
                cache[uid] = (cached_at, dict(profile) if profile else None)
        while len(cache) > 200:
            oldest = min(cache, key=lambda key: cache[key][0])
            cache.pop(oldest, None)
    if coordinator is not None:
        while len(cache) > 200:
            oldest = min(cache, key=lambda key: cache[key][0])
            cache.pop(oldest, None)
    if details is not None:
        details.update(
            pending_uids=pending,
            saturated_uids=saturated,
            requested_count=len(targets),
            resolved_count=sum(1 for uid in targets if resolved.get(uid)),
        )
    return [dict(resolved[uid]) for uid in targets if resolved.get(uid)]


def _is_false_response(r: Any, *accepted: str) -> bool:
    """Match explicit false/no business responses without weakening global parsing."""
    status = int(getattr(r, "status", 0) or 0)
    if not 200 <= status < 300:
        return False
    raw = str(getattr(r, "raw", "") or "").strip().lower()
    data = getattr(r, "data", None)
    values = {str(value).strip().lower() for value in accepted if str(value).strip()}
    return (data is False and "false" in values) or raw in values


def empty_list_envelope(
    result: Any,
    payload: Dict[str, Any],
    message: str = "列表为空",
) -> Dict[str, Any]:
    """Treat an explicit HTTP-200 false as an empty collection for list APIs."""
    if _is_false_response(result, "false"):
        payload.update(
            ok=True,
            code="",
            message=message,
            error=None,
            items=[],
            list=[],
            count=0,
            availability="empty",
        )
    return payload


def _valid_block_target(owner: str, peer: str) -> bool:
    return (
        peer not in {owner, "1"}
        and re.fullmatch(r"[1-9][0-9]{0,127}", owner) is not None
        and re.fullmatch(r"[1-9][0-9]{0,127}", peer) is not None
    )


def _block_snapshot_failure(path: str, reason: str) -> Tuple[bool, Dict[str, Any]]:
    # Only internal categories, never response text, peer IDs or exception details.
    LOGGER.warning(
        "message_block_snapshot direction=%s reason=%s",
        "incoming" if path == "/api/social/blacklist-me" else "own", reason,
    )
    if reason == "persistence_failed":
        return False, {
            "ok": False,
            "code": "MESSAGE_BLOCK_POLICY_PERSISTENCE_FAILED",
            "error": "黑名单已读取，但私聊阻断状态保存失败，请稍后重试",
        }
    return False, {
        "ok": False,
        "code": "MESSAGE_BLOCK_POLICY_SYNC_UNAVAILABLE",
        "error": "黑名单状态暂时无法确认，请稍后重试",
    }


def room_top_envelope(r: Any) -> Dict[str, Any]:
    """Mirror the APK: getRoomTop=false means no recommendation, not a page error."""
    payload = RE(r, "room")
    if _is_false_response(r, "false"):
        payload.update(
            ok=True,
            code="",
            message="当前没有推荐房间",
            error=None,
            items=[],
            list=[],
            count=0,
            availability="empty",
        )
    return payload


def room_create_envelope(r: Any) -> Dict[str, Any]:
    """Explain the legacy createRoom0 no/false response in room-specific terms."""
    payload = R(r, include_value=True)
    if _is_false_response(r, "false", "no"):
        message = "当前账号暂时无法创建语音房"
        payload.update(
            ok=False,
            code="ROOM_CREATE_UNAVAILABLE",
            message=message,
            availability="unavailable",
            outcome="rejected",
            upstream_code=str(getattr(r, "code", "") or ""),
            error={
                "title": "暂时无法创建语音房",
                "detail": "服务端未开放本次建房请求，可能受账号权限、房间资格或业务开关限制；服务端没有返回更具体原因。",
                "action": "none",
                "code": "ROOM_CREATE_UNAVAILABLE",
                "message": message,
            },
        )
    return payload


def roomkit_list_envelope(
    r: Any,
    session_status: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Expose RoomKit room metadata without leaking its Authorization or IM token."""
    payload = RE(r, "room")
    payload["source"] = "roomkit"
    payload["roomkit_session"] = dict(session_status or {})
    if payload.get("ok"):
        payload["availability"] = "active" if payload["items"] else "empty"
        payload["message"] = (
            f"已读取 {len(payload['items'])} 个客户端语音房"
            if payload["items"]
            else "客户端房间服务当前没有返回语音房"
        )
        return payload

    upstream_code = str(payload.get("code") or "")
    if upstream_code == "ROOMKIT_LOGIN_REQUIRED":
        title = "请先登录"
        detail = "登录乐园账号后才能建立独立的客户端房间服务会话。"
    elif upstream_code == "ROOMKIT_AUTH_MISSING":
        title = "客户端房间授权不可用"
        detail = "房间服务没有签发独立授权信息，暂时无法读取原生语音房列表。"
    else:
        title = "客户端房间服务暂时不可用"
        detail = "当前未能连接或登录客户端使用的独立房间服务，旧版房间榜单仍可继续使用。"
    payload.update(
        ok=False,
        code="ROOMKIT_UNAVAILABLE",
        message=title,
        availability="unavailable",
        upstream_code=upstream_code,
        error={
            "title": title,
            "detail": detail,
            "action": "none",
            "code": "ROOMKIT_UNAVAILABLE",
            "message": title,
        },
    )
    return payload


def RM(r: Any, entity: str, current_uid: str = "") -> Dict[str, Any]:
    """Dynamic-feed envelope with ownership flags and false-as-empty semantics."""
    d = RE(r, entity)
    uid = str(current_uid or "")
    for item in d["items"]:
        item["is_self"] = bool(uid and str(item.get("author_id") or "") == uid)
    if _is_false_response(r, "false"):
        d.update(ok=True, code="", message="", error=None, items=[], list=[], count=0)
    return d


COMMENT_PAGE_LIMIT = 100_000


def _comment_page_number(value: Any) -> Optional[int]:
    if not re.fullmatch(r"[1-9][0-9]{0,5}", str(value)):
        return None
    number = int(value)
    return number if number <= COMMENT_PAGE_LIMIT else None


def _comment_page(result: Any, uid: str, page: int) -> Dict[str, Any]:
    """Preserve only collection-level page hints, never comment counts or row fields."""
    payload = RM(result, "comment", uid)
    data = getattr(result, "data", None)
    if not payload["ok"] or not isinstance(data, dict):
        return payload

    flags, cursors = set(), set()
    invalid = False
    for parent in (data, data.get("data"), data.get("json_obj")):
        if not isinstance(parent, dict):
            continue
        for meta in (parent, parent.get("pagination"), parent.get("meta")):
            if not isinstance(meta, dict):
                continue
            for key in ("has_more", "hasMore"):
                if key in meta:
                    value = str(meta[key]).lower()
                    if value in ("0", "1", "true", "false"):
                        flags.add(value in ("1", "true"))
                    else:
                        invalid = True
            for key in ("next_page", "nextPage"):
                if key not in meta:
                    continue
                if meta[key] in (None, ""):
                    flags.add(False)
                    continue
                number = _comment_page_number(meta[key])
                if number is None or number <= page:
                    invalid = True
                else:
                    cursors.add(number)

    if False in flags:
        # A terminal flag always wins, even over a stale next-page hint.
        payload["has_more"] = False
    elif invalid or len(cursors) > 1:
        payload.update(has_more=False, pagination_invalid=True)
    elif cursors:
        payload.update(has_more=True, next_page=cursors.pop())
    elif True in flags:
        payload["has_more"] = page < COMMENT_PAGE_LIMIT
    return payload


class Handler(BaseHTTPRequestHandler):
    server_version = "bbw-app/3.0"

    def handle_one_request(self) -> None:
        """Release a per-user request lock after every HTTP request."""
        self._held_user_lock = None
        self._held_peer_lock = None
        try:
            super().handle_one_request()
        finally:
            peer_lock = self._held_peer_lock
            self._held_peer_lock = None
            if peer_lock is not None:
                peer_lock.release()
            lock = self._held_user_lock
            self._held_user_lock = None
            if lock is not None:
                lock.release()

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _allow_sensitive_action(
        self,
        scope: str,
        identity: str,
        *,
        limit: int,
        window_sec: float,
    ) -> bool:
        peer = str(self.client_address[0] if self.client_address else "unknown")
        normalized = str(identity or "-").strip().lower()[:80]
        allowed, retry = _rate_allowed(
            f"{scope}:{peer}:{normalized}", limit, window_sec
        )
        if allowed:
            return True
        self.ok(
            {
                "ok": False,
                "error": "请求过于频繁，请稍后再试",
                "retry_after": retry,
            },
            429,
        )
        return False

    def _cors(self) -> None:
        """Emit CORS headers only for an explicitly allowlisted Origin."""
        origin = _normalize_origin(self.headers.get("Origin") or "")
        if not origin or origin not in CORS_ALLOW_ORIGINS:
            return
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Credentials", "true")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Vary", "Origin")

    def _origin_allowed(self) -> bool:
        """Accept same-origin requests and an optional exact CORS allowlist."""
        raw_origin = self.headers.get("Origin") or ""
        origin = _normalize_origin(raw_origin)
        if raw_origin:
            if not origin:
                return False
            if origin in CORS_ALLOW_ORIGINS:
                return True
            host = (self.headers.get("Host") or "").strip().lower()
            parsed = urlparse(origin)
            return bool(host and parsed.scheme in ("http", "https") and parsed.netloc.lower() == host)
        # Modern browsers expose cross-site navigations even when an intermediary
        # strips Origin.  Non-browser clients normally omit Sec-Fetch-Site entirely.
        return (self.headers.get("Sec-Fetch-Site") or "").lower() != "cross-site"

    def _check_api_origin(self) -> bool:
        if self._origin_allowed():
            return True
        self.ok({"ok": False, "error": "cross-origin request rejected"}, 403)
        return False

    def _send(
        self,
        status: int,
        body: bytes,
        ct: str,
        *,
        set_cookie: Optional[str] = None,
        clear_cookie: bool = False,
        cache_control: Optional[str] = None,
        extra_headers: Optional[Mapping[str, Any]] = None,
    ) -> None:
        try:
            self.send_response(status)
            self._cors()
            self.send_header("Content-Type", ct)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header(
                "Permissions-Policy",
                "camera=(self), microphone=(self), geolocation=(self), payment=(), usb=()",
            )
            req_path = urlparse(self.path).path
            if cache_control is None:
                cache_control = "no-store" if req_path.startswith("/api/") else "no-cache"
            self.send_header("Cache-Control", cache_control)
            if req_path.startswith("/api/"):
                self.send_header("Pragma", "no-cache")
            if ct.startswith("text/html"):
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; script-src 'self'; "
                    "style-src 'self'; img-src 'self' data: blob: https:; "
                    "media-src 'self' data: blob: https:; "
                    "connect-src 'self' https: wss:; "
                    # tim-js-sdk@2.27.6 creates its WebSocket and timer workers
                    # from blob: URLs. Blocking them leaves login() pending even
                    # when a page-level WebSocket probe reports success.
                    "worker-src 'self' blob:; child-src 'self' blob:; "
                    "object-src 'none'; base-uri 'self'; "
                    "frame-ancestors 'none'; form-action 'self'",
                )
            for header_name, header_value in dict(extra_headers or {}).items():
                name = str(header_name or "").strip()
                value = str(header_value or "").strip()
                if name and value and "\r" not in name + value and "\n" not in name + value:
                    self.send_header(name, value)
            if set_cookie:
                secure = "; Secure" if COOKIE_SECURE else ""
                self.send_header(
                    "Set-Cookie",
                    f"{COOKIE_NAME}={set_cookie}; Path=/; HttpOnly; SameSite=Strict{secure}",
                )
            if clear_cookie:
                secure = "; Secure" if COOKIE_SECURE else ""
                self.send_header(
                    "Set-Cookie",
                    f"{COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict{secure}",
                )
            self.end_headers()
            # HEAD must not include a body (RFC 9110).
            if getattr(self, "command", "GET") == "HEAD":
                return
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            # Browser navigated away / aborted the request mid-response.
            return

    def ok(self, obj: Any, status: int = 200, **kw: Any) -> None:
        st, body, ct = _json_bytes(obj, status)
        self._send(st, body, ct, **kw)

    def body(self) -> Dict[str, Any]:
        raw_length = self.headers.get("Content-Length") or "0"
        try:
            n = int(raw_length)
        except (TypeError, ValueError) as e:
            raise RequestBodyError(400, "invalid Content-Length") from e
        if n < 0:
            raise RequestBodyError(400, "invalid Content-Length")
        if n > MAX_JSON_BODY_BYTES:
            raise RequestBodyError(413, f"JSON body exceeds {MAX_JSON_BODY_BYTES} bytes")
        if n <= 0:
            return {}
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise RequestBodyError(415, "Content-Type must be application/json")
        try:
            raw = self.rfile.read(n)
            if len(raw) != n:
                raise RequestBodyError(400, "incomplete request body")
            d = json.loads(raw.decode("utf-8"))
        except RequestBodyError:
            raise
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            raise RequestBodyError(400, "invalid JSON body") from e
        if not isinstance(d, dict):
            raise RequestBodyError(400, "JSON body must be an object")
        return d

    def product_multipart_body(self, path: str) -> Tuple[Dict[str, str], list[F.UploadPart]]:
        post = path == moment_publish.PATH
        if post:
            limits, field_count = moment_publish.UPLOAD, len(moment_publish.FIELDS)
        elif path in social_report.PATHS:
            limits, field_count = social_report.UPLOAD, len(social_report.FIELDS)
        else:
            limits, field_count = profile_showcase.UPLOADS[path], 0 if path == "/api/profile/avatar" else 1
        label, max_bytes, max_files = limits
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError as exc:
            raise RequestBodyError(400, "上传长度无效") from exc
        if length <= 0 or length > max_bytes:
            raise RequestBodyError(413, f"{label}过大或没有内容")
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise RequestBodyError(400, f"{label}上传不完整")
        try:
            return F.parse_multipart_files(
                self.headers.get("Content-Type") or "", raw, label=label,
                max_bytes=max_bytes, max_files=max_files,
                max_parts=max_files + field_count, max_field_bytes=8192 if post else 1024,
            )
        except F.FlashPhotoError as exc:
            raise RequestBodyError(exc.status, exc.message) from exc

    def flash_multipart_body(self) -> Tuple[Dict[str, str], F.UploadPart]:
        """Read the one bounded multipart route used by flash-photo upload."""
        raw_length = self.headers.get("Content-Length") or "0"
        try:
            length = int(raw_length)
        except (TypeError, ValueError) as exc:
            raise RequestBodyError(400, "invalid Content-Length") from exc
        if length <= 0:
            raise RequestBodyError(400, "请选择闪图图片")
        if length > F.MAX_FLASH_MULTIPART_BYTES:
            raise RequestBodyError(413, "闪图文件过大")
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise RequestBodyError(400, "incomplete request body")
        try:
            return F.parse_multipart(self.headers.get("Content-Type") or "", raw)
        except F.FlashPhotoError as exc:
            raise RequestBodyError(exc.status, exc.message) from exc

    def chat_image_multipart_body(self) -> Tuple[Dict[str, str], F.UploadPart]:
        """Read the bounded multipart route used by C2C chat image upload."""
        raw_length = self.headers.get("Content-Length") or "0"
        try:
            length = int(raw_length)
        except (TypeError, ValueError) as exc:
            raise RequestBodyError(400, "invalid Content-Length") from exc
        if length <= 0:
            raise RequestBodyError(400, "请选择图片")
        if length > F.MAX_FLASH_MULTIPART_BYTES:
            raise RequestBodyError(413, "图片文件过大")
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise RequestBodyError(400, "incomplete request body")
        try:
            return F.parse_multipart(
                self.headers.get("Content-Type") or "",
                raw,
                label="图片",
            )
        except F.FlashPhotoError as exc:
            raise RequestBodyError(exc.status, exc.message) from exc

    def chat_media_multipart_body(self) -> Tuple[Dict[str, str], F.UploadPart]:
        """Read the bounded multipart route used by C2C voice/video/file upload."""
        raw_length = self.headers.get("Content-Length") or "0"
        try:
            length = int(raw_length)
        except (TypeError, ValueError) as exc:
            raise RequestBodyError(400, "invalid Content-Length") from exc
        if length <= 0:
            raise RequestBodyError(400, "请选择要发送的文件")
        if length > F.MAX_CHAT_MEDIA_MULTIPART_BYTES:
            raise RequestBodyError(413, "媒体文件过大（上限 30MB）")
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise RequestBodyError(400, "incomplete request body")
        try:
            return F.parse_multipart(
                self.headers.get("Content-Type") or "",
                raw,
                label="媒体",
                max_bytes=F.MAX_CHAT_MEDIA_MULTIPART_BYTES,
                max_parts=14,
            )
        except F.FlashPhotoError as exc:
            raise RequestBodyError(exc.status, exc.message) from exc

    def sid(self) -> Optional[str]:
        """Read the browser credential from the HttpOnly cookie only."""
        raw = self.headers.get("Cookie") or ""
        if raw:
            c = SimpleCookie()
            try:
                c.load(raw)
                if COOKIE_NAME in c:
                    return c[COOKIE_NAME].value
            except Exception:
                pass
        return None

    def user(self, sid: Optional[str]):
        assert STORE is not None
        try:
            user = STORE.require(sid)
            if self._held_user_lock is None:
                method = str(getattr(self, "command", "GET") or "GET").upper()
                path = urlparse(str(getattr(self, "path", "") or "")).path
                mode = _request_lock_mode(method, path)
                started_at = time.monotonic()
                if mode == "read":
                    self._held_user_lock = user.request_gate.acquire_read()
                elif mode == "send":
                    self._held_user_lock = user.request_gate.acquire_send()
                elif mode == "write":
                    self._held_user_lock = user.request_gate.acquire_write()
                wait_ms = (time.monotonic() - started_at) * 1000
                if mode in {"read", "send", "write"}:
                    record_gate_wait(wait_ms)
                    log = LOGGER.warning if wait_ms >= 500 else LOGGER.info
                    log(
                        json.dumps(
                            {
                                "event": "request_gate_acquired",
                                "request_id": str(
                                    getattr(self, "_request_id", "") or ""
                                )[:64],
                                "path": path[:256],
                                "mode": mode,
                                "wait_ms": round(wait_ms, 2),
                            },
                            ensure_ascii=False,
                            sort_keys=True,
                        )
                    )
            return user
        except KeyError:
            self.ok({"ok": False, "error": "请先登录"}, 401)
            return None

    def acquire_peer_request_gate(self, user: Any, peers: List[str]) -> None:
        if getattr(self, "_held_peer_lock", None) is not None:
            return
        gate = getattr(user, "peer_request_gate", None)
        acquire = getattr(gate, "acquire", None)
        if not callable(acquire):
            return
        started_at = time.monotonic()
        self._held_peer_lock = acquire(peers)
        wait_ms = (time.monotonic() - started_at) * 1000
        record_gate_wait(wait_ms)
        log = LOGGER.warning if wait_ms >= 500 else LOGGER.info
        log(
            json.dumps(
                {
                    "event": "peer_gate_acquired",
                    "request_id": str(getattr(self, "_request_id", "") or "")[:64],
                    "path": urlparse(str(getattr(self, "path", "") or "")).path[:256],
                    "peer_count": len(peers),
                    "wait_ms": round(wait_ms, 2),
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )

    def web_user_capabilities(self, user: Any) -> Dict[str, bool]:
        return _web_user_capabilities(
            user,
            match_pool_online_list_enabled=getattr(
                self,
                "_request_match_pool_online_list_enabled",
                None,
            ),
            nearby_custom_city_enabled=getattr(
                self,
                "_request_nearby_custom_city_enabled",
                None,
            ),
            moment_view_task_enabled=getattr(self, "_request_moment_view_task_enabled", None),
            local_password_change_enabled=bool(
                getattr(
                    self,
                    "_request_local_password_change_enabled",
                    False,
                )
            ),
        )

    def _store_message_block_snapshot(
        self,
        user: Any,
        *,
        path: str,
        result: Any,
        peer_attribute: str,
        timestamp_attribute: str,
    ) -> Tuple[bool, Dict[str, Any]]:
        if getattr(result, "status", 0) != 200:
            return _block_snapshot_failure(path, "transport")
        data = getattr(result, "data", None)
        if data is False and str(getattr(result, "raw", "")).strip() == "false":
            # The native client treats the literal false as a complete empty list.
            data = []
        elif not getattr(result, "ok", False):
            reason = "empty_body" if not str(getattr(result, "raw", "") or "").strip() else "rejected"
            return _block_snapshot_failure(path, reason)
        session = getattr(getattr(user, "app", None), "session", None)
        cards = N.normalize_block_users(
            data, str(getattr(session, "uid", "") or ""),
            incoming=path == "/api/social/blacklist-me",
        )
        if cards is None:
            return _block_snapshot_failure(path, "malformed_list")
        payload = empty_list_envelope(result, N.envelope(result, items=cards), "黑名单为空")
        if not payload["ok"]:
            return _block_snapshot_failure(path, "rejected")
        payload.update(list=cards, status=200)
        peers = {card["id"] for card in cards}
        # Enforce a newly observed block in this process even when the durable
        # snapshot write fails.  Mark that direction incomplete so subsequent
        # policy reads cannot disagree with the durable authorizer.
        setattr(user, peer_attribute, peers)
        recorder = getattr(self, "_request_message_block_snapshot_recorder", None)
        if callable(recorder):
            try:
                recorder(path, peers)
            except Exception:
                setattr(user, timestamp_attribute, 0.0)
                if not hasattr(user, "message_block_write_failures"):
                    user.message_block_write_failures = set()
                user.message_block_write_failures.add(path)
                return _block_snapshot_failure(path, "persistence_failed")
            getattr(user, "message_block_write_failures", set()).discard(path)
        setattr(user, timestamp_attribute, time.monotonic())
        return True, payload

    def _load_message_block_snapshot(
        self,
        user: Any,
        *,
        path: str,
        fetcher: Any,
        peer_attribute: str,
        timestamp_attribute: str,
    ) -> Tuple[bool, Dict[str, Any]]:
        """Read and persist one block direction under the production guard."""

        guard_factory = getattr(
            self,
            "_request_message_block_snapshot_guard",
            None,
        )
        try:
            if callable(guard_factory):
                with guard_factory(path):
                    return Handler._store_message_block_snapshot(
                        self,
                        user,
                        path=path,
                        result=fetcher(),
                        peer_attribute=peer_attribute,
                        timestamp_attribute=timestamp_attribute,
                    )
            return Handler._store_message_block_snapshot(
                self,
                user,
                path=path,
                result=fetcher(),
                peer_attribute=peer_attribute,
                timestamp_attribute=timestamp_attribute,
            )
        except Exception:
            return _block_snapshot_failure(path, "guard_or_fetch_failed")

    def _set_own_message_block(
        self, user: Any, data: Mapping[str, Any], *, blocked: bool,
    ) -> Tuple[Dict[str, Any], int]:
        """Apply one explicit direction. Only a complete readback authorizes a change."""
        app = user.app
        owner = str(app.session.uid or "")
        # Older Web clients submitted the APK form; never pass through arbitrary parameters.
        if set(data) == {"peer"}:
            peer = str(data["peer"])
        elif set(data) in ({"yourid"}, {"myid", "yourid"}) and str(data.get("myid", owner)) == owner:
            peer = str(data["yourid"])
        else:
            peer = ""
        if not _valid_block_target(owner, peer):
            return {"ok": False, "error": "请选择其他用户"}, 400

        path = "/api/social/blacklist"
        guard = getattr(self, "_request_message_block_snapshot_guard", None)

        def same_owner() -> bool:
            return user.app is app and owner == str(app.session.uid or "")

        def refresh() -> Tuple[bool, Dict[str, Any]]:
            if not same_owner():
                return _block_snapshot_failure(path, "owner_changed")
            result = app.social.my_blacklist()
            if not same_owner():
                return _block_snapshot_failure(path, "owner_changed")
            return Handler._store_message_block_snapshot(
                self, user, path=path, result=result, peer_attribute="blocked_message_peers",
                timestamp_attribute="blocked_message_peers_snapshot_at",
            )

        sent = False
        response = {"ok": True, "peer": peer, "blocked": blocked}
        try:
            with guard(path) if callable(guard) else nullcontext():
                stored, payload = refresh()
                if not stored:
                    return payload, 503
                if (peer in user.blocked_message_peers) == blocked:
                    return {**response, "changed": False}, 200

                change = app.social.add_blacklist if blocked else app.social.delete_blacklist
                sent = True
                try:
                    change(yourid=peer)
                except Exception:
                    # A timeout may have occurred after the provider acted. Do not replay.
                    LOGGER.info("blacklist change needs readback")
                try:
                    stored, _payload = refresh()
                except Exception:
                    stored = False
                if stored and (peer in user.blocked_message_peers) == blocked:
                    return {**response, "changed": True}, 200
                if not stored and same_owner():
                    # Never restore an older durable allow-list after an uncertain mutation.
                    if blocked:
                        user.blocked_message_peers.add(peer)
                    user.blocked_message_peers_snapshot_at = 0.0
                    user.message_block_write_failures.add(path)
        except Exception:
            if not sent:
                return _block_snapshot_failure(path, "guard_or_fetch_failed")[1], 503
        return {
            "ok": False, "pending": True, "code": "BLACKLIST_UNCONFIRMED",
            "error": "尚未确认黑名单变化，请重新核对",
        }, 202

    def _restore_durable_message_block_snapshots(self, user: Any) -> bool:
        """Seed both in-memory block directions from one trusted DB snapshot."""

        # A failed write means the in-process decision is newer than the DB.
        # Wait for a successful refresh rather than restoring obsolete permissions.
        if getattr(user, "message_block_write_failures", None):
            return False
        loader = getattr(self, "_request_message_block_snapshot_loader", None)
        if not callable(loader):
            return False
        try:
            snapshot = loader()
        except Exception:
            return False
        if not isinstance(snapshot, Mapping):
            return False

        session = getattr(getattr(user, "app", None), "session", None)
        current_uid = str(getattr(session, "uid", "") or "").strip()

        def trusted_peers(key: str) -> Optional[Set[str]]:
            if key not in snapshot:
                return None
            values = snapshot.get(key)
            if not isinstance(values, (list, tuple, set, frozenset)):
                return None
            peers: Set[str] = set()
            for value in values:
                peer = str(value or "").strip()
                if (
                    not peer
                    or peer.lower() in {"0", "none", "null"}
                    or len(peer) > 128
                    or any(ord(char) < 33 for char in peer)
                    or peer == current_uid
                ):
                    return None
                peers.add(peer)
            return peers

        own_peers = trusted_peers("blacklist")
        incoming_peers = trusted_peers("blacklisted_by")
        if own_peers is None or incoming_peers is None:
            return False
        restored_at = time.monotonic()
        setattr(user, "blocked_message_peers", own_peers)
        setattr(user, "blocked_by_message_peers", incoming_peers)
        setattr(user, "blocked_message_peers_snapshot_at", restored_at)
        setattr(user, "blocked_by_message_peers_snapshot_at", restored_at)
        setattr(user, "message_blocks_retry_at", 0.0)
        return True

    def ensure_message_blocks_loaded(self, user: Any) -> bool:
        """Load both blacklist directions before authorizing any private message."""

        now = time.monotonic()
        own_snapshot_at = float(
            getattr(user, "blocked_message_peers_snapshot_at", 0.0) or 0.0
        )
        incoming_snapshot_at = float(
            getattr(user, "blocked_by_message_peers_snapshot_at", 0.0) or 0.0
        )
        if own_snapshot_at <= 0 or incoming_snapshot_at <= 0:
            if Handler._restore_durable_message_block_snapshots(self, user):
                now = time.monotonic()
                own_snapshot_at = float(
                    getattr(user, "blocked_message_peers_snapshot_at", 0.0) or 0.0
                )
                incoming_snapshot_at = float(
                    getattr(user, "blocked_by_message_peers_snapshot_at", 0.0) or 0.0
                )
        if str(getattr(user, "authentication_source", "") or "") == "local":
            # A local-password session exists specifically because the provider
            # is unavailable.  Reuse the last complete, account-bound snapshot
            # without introducing a synchronous network timeout.  Missing
            # snapshots still fail closed.
            return own_snapshot_at > 0 and incoming_snapshot_at > 0
        own_fresh = own_snapshot_at > 0 and now - own_snapshot_at < MESSAGE_BLOCK_SNAPSHOT_TTL_SEC
        incoming_fresh = (
            incoming_snapshot_at > 0
            and now - incoming_snapshot_at < MESSAGE_BLOCK_SNAPSHOT_TTL_SEC
        )
        if own_fresh and incoming_fresh:
            return True
        if now < float(getattr(user, "message_blocks_retry_at", 0.0) or 0.0):
            return own_snapshot_at > 0 and incoming_snapshot_at > 0

        app = getattr(user, "app", None)
        social = getattr(app, "social", None)
        refresh_failed = False
        if not own_fresh:
            loaded, _payload = Handler._load_message_block_snapshot(
                self,
                user,
                path="/api/social/blacklist",
                fetcher=social.my_blacklist,
                peer_attribute="blocked_message_peers",
                timestamp_attribute="blocked_message_peers_snapshot_at",
            )
            refresh_failed = refresh_failed or not loaded
        if not incoming_fresh:
            loaded, _payload = Handler._load_message_block_snapshot(
                self,
                user,
                path="/api/social/blacklist-me",
                fetcher=social.blacklist_me,
                peer_attribute="blocked_by_message_peers",
                timestamp_attribute="blocked_by_message_peers_snapshot_at",
            )
            refresh_failed = refresh_failed or not loaded
        if refresh_failed:
            setattr(
                user,
                "message_blocks_retry_at",
                time.monotonic() + MESSAGE_BLOCK_SNAPSHOT_RETRY_SEC,
            )
        else:
            setattr(user, "message_blocks_retry_at", 0.0)
        # Transport failures retain a previous good snapshot. Persistence
        # failures explicitly invalidate it, including during this request.
        return (
            float(getattr(user, "blocked_message_peers_snapshot_at", 0.0) or 0.0) > 0
            and float(getattr(user, "blocked_by_message_peers_snapshot_at", 0.0) or 0.0) > 0
        )

    def message_block_snapshots_fresh(self, user: Any) -> bool:
        now = time.monotonic()
        return all(
            timestamp > 0 and now - timestamp < MESSAGE_BLOCK_SNAPSHOT_TTL_SEC
            for timestamp in (
                float(getattr(user, "blocked_message_peers_snapshot_at", 0.0) or 0.0),
                float(
                    getattr(user, "blocked_by_message_peers_snapshot_at", 0.0)
                    or 0.0
                ),
            )
        )

    def can_message_peer(self, user: Any, peer: Any) -> bool:
        target = str(peer or "").strip()
        session = getattr(getattr(user, "app", None), "session", None)
        current_uid = str(getattr(session, "uid", "") or "").strip()
        if (
            not target
            or target.lower() in {"0", "none", "null"}
            or len(target) > 128
            or target == current_uid
            or target == SYSTEM_CUSTOMER_SERVICE_UID
        ):
            return False
        if not Handler.ensure_message_blocks_loaded(self, user):
            return False
        authorizer = getattr(self, "_request_message_peer_authorizer", None)
        if callable(authorizer) and bool(
            getattr(self, "_request_message_peer_authorizer_canonical", False)
        ):
            # PostgreSQL is the live authority after migration. The in-memory
            # sets only prove both directions were loaded; they must not keep a
            # later Web-local unblock denied for the lifetime of this session.
            # A zero timestamp means a newly observed block was not persisted,
            # in which case the safe behavior remains fail-closed.
            if any(
                float(getattr(user, attribute, 0.0) or 0.0) <= 0
                for attribute in (
                    "blocked_message_peers_snapshot_at",
                    "blocked_by_message_peers_snapshot_at",
                )
            ):
                return False
            try:
                return bool(authorizer(target))
            except Exception:
                return False
        if target in (
            set(getattr(user, "blocked_message_peers", set()) or set())
            | set(getattr(user, "blocked_by_message_peers", set()) or set())
        ):
            return False
        if callable(authorizer):
            try:
                return bool(authorizer(target))
            except Exception:
                return False
        if Handler.web_user_capabilities(self, user).get("proactive_private_message"):
            return True
        for attribute in (
            "friend_message_peers",
            "match_message_peers",
            "conversation_message_peers",
        ):
            if target in set(getattr(user, attribute, set()) or set()):
                return True
        return False

    def can_view_message_peer(self, user: Any, peer: Any) -> bool:
        target = str(peer or "").strip()
        session = getattr(getattr(user, "app", None), "session", None)
        current_uid = str(getattr(session, "uid", "") or "").strip()
        if target == SYSTEM_CUSTOMER_SERVICE_UID:
            return bool(current_uid and target != current_uid)
        return Handler.can_message_peer(self, user, target)

    def deny_private_message(self, capabilities: Dict[str, bool]) -> None:
        self.ok(
            {
                "ok": False,
                "code": "PRIVATE_MESSAGE_PERMISSION_REQUIRED",
                "error": "该私信入口仅向管理员授权的用户开放；好友、匹配成功的用户和已有会话不受影响",
                "capabilities": capabilities,
            },
            403,
        )

    def finish_chat_send(self, user: Any, sender: ChatSender, reply: SendReply) -> None:
        """Apply session effects only after the same positive receipt used by the archive."""
        payload, status = reply
        if confirmed_send(status, payload):
            if payload.get("provider") == "jd-chat":
                sequence = provider_sequence(payload.get("sequence"))
                if sequence:
                    _remember_jd_reads(user, {sender.peer: sequence})
            _remember_confirmed_send(user, sender.peer)
        return self.ok(payload, status)

    def broad_im_credentials_disabled_payload(
        self, capabilities: Dict[str, bool]
    ) -> Dict[str, Any]:
        return {
            "ok": False,
            "code": "IM_DIRECT_CREDENTIALS_DISABLED",
            "error": "网页版私信统一使用服务端受控消息通道",
            "capabilities": capabilities,
        }

    def deny_broad_im_credentials(self, capabilities: Dict[str, bool]) -> None:
        self.ok(
            Handler.broad_im_credentials_disabled_payload(self, capabilities),
            403,
        )

    def do_OPTIONS(self) -> None:  # noqa: N802
        if not self._origin_allowed():
            return self.ok({"ok": False, "error": "cross-origin request rejected"}, 403)
        self._send(204, b"", "text/plain; charset=utf-8", cache_control="no-store")

    def do_HEAD(self) -> None:  # noqa: N802
        """Browsers / probes sometimes HEAD static assets; BaseHTTPRequestHandler defaults to 501."""
        self.do_GET()

    def do_GET(self) -> None:  # noqa: N802
        assert STORE is not None
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query, keep_blank_values=path == "/api/social/blacklist")
        q = lambda k, d="": (qs.get(k) or [d])[0]  # noqa: E731

        if path in ("/", "/index.html"):
            return self.static("index.html")
        if path in ("/favicon.ico", "/favicon.svg"):
            return self.static("favicon.svg")
        if path.startswith("/static/"):
            return self.static(path[len("/static/") :])

        if path.startswith("/api/") and not self._check_api_origin():
            return

        if path == "/api/health":
            return self.ok(
                {
                    "ok": True,
                    "service": "bbw-app",
                    "version": 3,
                    **STORE.stats(),
                    "features": _features(),
                    "capabilities": {
                        "roomkit_list": True,
                        "invite_login": INVITE_LOGIN_ENABLED,
                        "moment_video_compat": MOMENT_VIDEO_COMPAT_ENABLED,
                    },
                    "lab_enabled": LAB_ENABLED,
                }
            )

        if path == "/api/features":
            return self.ok(
                {
                    "ok": True,
                    "features": _features(),
                    "capabilities": {
                        "roomkit_list": True,
                        "invite_login": INVITE_LOGIN_ENABLED,
                        "moment_video_compat": MOMENT_VIDEO_COMPAT_ENABLED,
                    },
                    "lab_enabled": LAB_ENABLED,
                    "auto_heartbeat": STORE.auto_heartbeat,
                }
            )

        if path == "/api/actions" and not LAB_ENABLED:
            return self.ok({"ok": False, "error": "lab endpoint disabled"}, 404)

        if path == "/api/sessions":
            if not LAB_ENABLED:
                return self.ok({"ok": False, "error": "lab endpoint disabled"}, 404)
            current = self.user(self.sid())
            if not current:
                return
            return self.ok({"ok": True, "sessions": STORE.list_public()})

        sid = self.sid()

        if path == "/api/me":
            u = STORE.get(sid)
            if not u:
                return self.ok({"ok": False, "logged_in": False}, 401)
            with u.lock:
                pub = u.public()
                user_dto = N.session_user_dto(u.app.whoami())
                authentication_source = str(
                    getattr(u, "authentication_source", "web-session")
                    or "web-session"
                )
                local_authentication = authentication_source == "local"
            return self.ok(
                {
                    "ok": True,
                    **pub,
                    "user": user_dto,
                    "auth_source": (
                        "web-local" if local_authentication else authentication_source
                    ),
                    "dependency_mode": (
                        "degraded" if local_authentication else "provider"
                    ),
                    "features": _features(),
                    "capabilities": {
                        "roomkit_list": True,
                        "invite_login": INVITE_LOGIN_ENABLED,
                        "moment_video_compat": MOMENT_VIDEO_COMPAT_ENABLED,
                        **Handler.web_user_capabilities(self, u),
                    },
                    "lab_enabled": LAB_ENABLED,
                    "auto_heartbeat": STORE.auto_heartbeat,
                }
            )

        u = self.user(sid)
        if not u:
            return
        app = u.app

        # ---- dashboard ----
        if path in ("/api/app/home", "/api/home"):
            who = N.session_user_dto(app.whoami())
            deferred = {
                "ok": True,
                "items": [],
                "list": [],
                "count": 0,
                "deferred": True,
            }
            return self.ok(
                {
                    "ok": True,
                    "user": who,
                    # The Web landing page fetches people and slides separately.
                    # Avoid two unused upstream calls on every route entry.
                    "gifts": deferred,
                    "recommend": {**deferred, "entity": "slide"},
                    "heartbeat": u.heartbeat.status() if u.heartbeat else {"running": False},
                    "capabilities": Handler.web_user_capabilities(self, u),
                }
            )

        if path == "/api/app/bootstrap":
            capabilities = Handler.web_user_capabilities(self, u)
            batch = {
                k: {"ok": v.ok, "code": v.code, "message": v.message}
                for k, v in app.bootstrap(include_im=False).items()
            }
            if capabilities.get("direct_im_credentials"):
                if not Handler.ensure_message_blocks_loaded(self, u):
                    tim = {
                        "ok": False,
                        "code": "MESSAGE_BLOCK_POLICY_UNAVAILABLE",
                        "error": "黑名单状态暂时无法确认，实时消息凭证已暂停下发",
                    }
                else:
                    try:
                        tim = {
                            "ok": True,
                            **u.native.im.tim_login_payload(
                                prefer="server",
                                allow_local_fallback=False,
                            ),
                        }
                    except Exception as exc:
                        tim = {
                            "ok": False,
                            "error": _safe_error(exc, "消息登录凭证获取失败"),
                        }
            else:
                tim = Handler.broad_im_credentials_disabled_payload(self, capabilities)
            u.persist()
            return self.ok(
                {
                    "ok": True,
                    "user": N.session_user_dto(app.whoami()),
                    "batch": batch,
                    "tim": tim,
                    "capabilities": capabilities,
                }
            )

        # ---- content / square ----
        if path == "/api/recommend":
            return self.ok(RE(app.content.recommend(q("type", "getSlide")), "slide"))
        if path == "/api/slide":
            return self.ok(RE(app.content.slide(q("slidesort", q("sort", "1"))), "slide"))
        if path == "/api/topics":
            return self.ok(RE(app.content.topic(q("q", "")), "topic"))
        if path == "/api/moments/posts":
            tab = q("tab", "推荐")
            cursor = q("cursor", q("page", "1"))
            current_uid = str(app.session.uid or "")
            target_uid = str(q("uid", "") or "").strip()
            if target_uid or tab == "我的":
                page = str(q("page", cursor) or "1").strip()
                if not page.isdigit() or not 1 <= int(page) <= 100000:
                    return self.ok({"ok": False, "error": "动态页码无效"}, 400)
                if target_uid:
                    if target_uid == "0" or not target_uid.isdigit() or len(target_uid) > 32:
                        return self.ok({"ok": False, "error": "用户 UID 无效"}, 400)
                    result = app.social.profile_posts(target_uid, page=page)
                else:
                    target_uid = current_uid
                    result = app.social.user_posts(current_uid, page=page)
                payload = RM(result, "post", current_uid)
                payload.update(
                    feed_type="user",
                    target_uid=target_uid,
                    page=page,
                    next_page=str(int(page) + 1) if payload.get("items") else "",
                )
                return self.ok(payload)
            else:
                if tab not in MOMENT_FEED_TABS:
                    return self.ok({"ok": False, "error": "不支持的动态分类"}, 400)
                if (
                    not cursor.isdigit()
                    or cursor == "0"
                    or len(cursor) > 32
                    or (tab in MOMENT_PAGE_CURSOR_TABS and int(cursor) > 100000)
                ):
                    return self.ok({"ok": False, "error": "动态游标无效"}, 400)
                region = "不限"
                if tab == "附近":
                    raw_user = getattr(app.session, "raw_user", {}) or {}
                    region = _profile_region(raw_user, current_uid)
                    if not region:
                        profile = _enrich_session_profile(u)
                        raw_user = getattr(app.session, "raw_user", {}) or {}
                        region = _profile_region(raw_user, current_uid) or _profile_region(profile, current_uid)
                    if not region:
                        return self.ok(_nearby_location_missing())
                result = app.social.posts(
                    tab,
                    cursor,
                    filter_gender=q("gender", "不限"),
                    filter_search=q("search", ""),
                    filter_property=q("property", "不限"),
                    filter_region=region,
                )
            payload = RM(result, "post", current_uid)
            # The paged feed uses a business 500 (not HTTP 500) at EOF.
            # Never interpret other errors, first pages or ID cursors as EOF.
            if (
                tab in MOMENT_PAGE_CURSOR_TABS and int(cursor) > 1
                and getattr(result, "status", None) == 200 and not payload["ok"]
                and str(payload.get("code")) == "500"
                and payload.get("message") == "没有更多内容了" and not payload["items"]
            ):
                payload.update(ok=True, code="", message="", error=None, has_more=False)
            payload["cursor"] = cursor
            feed_items = payload.get("items") if isinstance(payload.get("items"), list) else []
            if feed_items:
                if tab in MOMENT_PAGE_CURSOR_TABS:
                    payload["next_cursor"] = str(int(cursor) + 1)
                else:
                    payload["next_cursor"] = str(feed_items[-1].get("id") or "")
            else:
                payload["next_cursor"] = ""
            if tab == "附近":
                payload["location_region"] = region
            return self.ok(payload)
        if path == "/api/moments/comments":
            postid = q("postid", q("post_id", ""))
            author_id = q("author_id", q("authid", ""))
            if not postid or not author_id:
                return self.ok({"ok": False, "error": "缺少动态或作者编号"}, 400)
            page = _comment_page_number(q("page", "1"))
            if page is None:
                return self.ok({"ok": False, "error": "评论页码无效"}, 400)
            result = app.social.main_comments(
                postid,
                author_id,
                hide_comment=q("hide_comment", "0"),
                page=str(page),
            )
            return self.ok(_comment_page(result, str(app.session.uid or ""), page))
        if path == "/api/ads":
            return self.ok(R(app.content.is_show_ad(), include_value=True))
        if path == "/api/censor":
            return self.ok(R(app.content.chat_censorship(), include_value=True))
        if path == "/api/referral":
            return self.ok(R(app.content.referral(), include_value=True))
        if path == "/api/version":
            return self.ok(R(app.content.version(), include_value=True))

        # ---- profile ----
        if path in personal_plan.READS:
            return self.ok(*personal_plan.handle(
                u, path, date_arg=q("date", ""), clock=getattr(self, "_request_plan_clock", None),
            ))
        if path == "/api/profile/me":
            if q("verify_nickname") == "1":
                return self.ok(*profile_service.verify_nickname(u, inspect_only=q("inspect") == "1"))
            return self.ok(*profile_service.read_me(u))
        if path == "/api/profile/regions":
            return self.ok({"ok": True, "regions": profile_service.regions()})
        if path == "/api/profile/privacy":
            return self.ok(*profile_privacy.snapshot(u))
        if path == "/api/profile/album":
            return self.ok(*profile_showcase.album(u))
        if path == "/api/profile/tags":
            return self.ok(*profile_showcase.tags(u))
        if path == "/api/profile/intro":
            return self.ok(*profile_showcase.intro(u))
        if path == "/api/profile/remarks":
            if set(qs) - {"peer"} or len(qs.get("peer", [])) > 1:
                return self.ok({"ok": False, "error": "请检查好友编号"}, 400)
            return self.ok(*contact_remarks.read(u, q("peer")))
        if path == "/api/profile/likes":
            return self.ok(*profile_service.likes(u, qs))
        if path == "/api/profile/personality":
            return self.ok(*profile_showcase.personality(u))
        if path == "/api/profile/user":
            target = str(q("uid") or app.session.uid).strip()
            result = app.profile.get_user(
                target, lat=q("lat", q("latitude", "0")), lng=q("lng", q("longitude", "0")),
            )
            return self.ok(*profile_service.public_profile(result, target))
        if path == "/api/profile/users":
            requested = _presence_uids((qs.get("uids") or []) + (qs.get("uid") or []), limit=100)
            if not requested:
                return self.ok({"ok": False, "error": "缺少用户 UID"}, 400)
            budget_config = dict(
                getattr(self, "_request_budget_config", None) or {}
            )
            lookup_details: Dict[str, Any] = {}
            profile_budget = float(budget_config.get("profile_budget_seconds") or 0)
            profile_limit = int(budget_config.get("profile_sync_limit") or 12)
            force_refresh = _as_bool(q("refresh", "0"))
            if q("brief", "") == "1" and not force_refresh:
                # Keep the initial IM snapshot off the optional profile round
                # trip. Do not turn a display hint into a new directory lookup.
                peers = getattr(u, "conversation_message_peers", None) or set()
                known = [uid for uid in requested[:24] if uid in peers]
                deadline = RequestDeadline(profile_budget) if profile_budget > 0 else None
                _warm_jd_conversation_profiles(
                    getattr(getattr(u, "native", None), "jd_chat", None),
                    known, u.profile_cache,
                    call_timeout=budget_config.get("profile_timeout_seconds"),
                    deadline=deadline,
                    breakers=getattr(self, "_request_dependency_breakers", None),
                    request_id=str(getattr(self, "_request_id", "") or ""),
                )
                # Brief is deliberately cache + one JD batch only. A breaker,
                # partial response or timeout must not fan out to 12 separate
                # profile requests or arm a tight pending_uids retry loop.
                items = []
                now = time.monotonic()
                for uid in known:
                    profile = _profile_cache_hit(u.profile_cache.get(uid), now, PROFILE_CACHE_TTL_SEC)
                    if not profile:
                        continue
                    items.append({
                        "uid": uid, "id": uid,
                        "nickname": str(profile.get("nickname") or profile.get("name") or ""),
                        "avatar": str(profile.get("avatar") or profile.get("portrait") or ""),
                        "avatar_fallback": str(profile.get("avatar_fallback") or profile.get("avatarFallback") or ""),
                    })
                return self.ok({
                    "ok": True, "partial": len(items) < len(requested),
                    "items": items, "list": items, "count": len(items),
                    "requested_count": len(requested), "refresh_requested": False,
                    "pending_uids": [], "retry_after": 0,
                })
            items = _batch_cached_profiles(
                app,
                requested,
                u.profile_cache,
                coordinator=getattr(
                    self,
                    "_request_profile_lookup_coordinator",
                    None,
                ),
                account_key=str(app.session.uid or ""),
                budget_seconds=profile_budget,
                call_timeout=(
                    float(budget_config.get("profile_timeout_seconds"))
                    if budget_config.get("profile_timeout_seconds")
                    else None
                ),
                max_sync=profile_limit,
                force_refresh=force_refresh,
                breakers=getattr(
                    self,
                    "_request_dependency_breakers",
                    None,
                ),
                request_id=str(getattr(self, "_request_id", "") or ""),
                details=lookup_details,
            )
            pending_uids = list(lookup_details.get("pending_uids") or [])
            return self.ok(
                {
                    "ok": True,
                    "partial": bool(pending_uids),
                    "items": items,
                    "list": items,
                    "count": len(items),
                    "requested_count": len(requested),
                    "refresh_requested": _as_bool(q("refresh", "0")),
                    "pending_uids": pending_uids,
                    "retry_after": 2 if pending_uids else 0,
                }
            )
        if path == "/api/profile/reset-num":
            return self.ok(*profile_service.reset_history(u, q("type", "昵称")))
        if path == "/api/profile/etiquette":
            return self.ok(R(app.profile.etiquette(), include_value=True))

        # ---- social ----
        if path in {"/api/social/follows", "/api/social/fans"}:
            cursor = q("page", q("pageindex", "0"))
            if not re.fullmatch(r"[0-9]{1,32}", cursor):
                return self.ok({"ok": False, "error": "关系列表游标无效"}, 400)
            summary = q("summary", "0") == "1"
            target_uid = q("uid") or None

            def read_follow_page(value: str) -> Dict[str, Any]:
                return _follow_page(u, path == "/api/social/fans", target_uid, value, summary)

            if summary:
                return self.ok(_relationship_summary(read_follow_page, cursor, key_field="member_keys"))
            return self.ok(read_follow_page(cursor))
        if path == "/api/social/follow-list":
            result = app.social.follow_list(q("uid") or q("id") or None)
            return self.ok(empty_list_envelope(result, RL(result), "关注列表为空"))
        notices = getattr(self, "_request_social_notices", None)
        if path == "/api/social/notifications":
            return self.ok(_social_notifications(app, notices))
        if path == "/api/social/friend-apply":
            page = str(q("page", "1") or "1").strip()
            if not page.isdigit() or not 1 <= int(page) <= 100000:
                return self.ok({"ok": False, "error": "好友申请页码无效"}, 400)
            result = app.social.friend_apply_list(page)
            if contact_remarks.friend_rows(result) is None:
                return self.ok({"ok": False, "error": "暂时无法核对好友申请"}, 503)
            result, items, metadata = _friend_applications(
                app,
                str(app.session.uid or ""),
                result,
                start_page=int(page),
            )
            if int(page) == 1:
                notice = _observe_social_notice(notices, "apply", result, items)
                if notice:
                    metadata["notice"] = notice
            if _is_false_response(result, "false"):
                payload = empty_list_envelope(
                    result,
                    N.envelope(result, items=[]),
                    "好友申请列表为空",
                )
                payload["status"] = result.status
                payload.update(metadata)
                return self.ok(
                    {"ok": True, **_friend_application_summary(metadata)}
                    if q("summary", "0") == "1"
                    else payload
                )
            if q("summary", "0") == "1":
                return self.ok(
                    {"ok": bool(result.ok), **_friend_application_summary(metadata)}
                )
            payload = N.envelope(result, items=items)
            payload["list"] = items
            payload["status"] = result.status
            payload.update(metadata)
            return self.ok(payload)
        if path == "/api/social/friends":
            owner = str(app.session.uid or "")
            result = app.social.friends()
            rows = contact_remarks.friend_rows(result, complete=True)
            items = contact_remarks.accepted_contacts(rows or [], owner, directory=True)
            # Both the in-memory peers and the durable policy are full snapshots.
            # A partial or failed snapshot must replace neither.
            if not owner or owner != str(app.session.uid or "") or rows is None or len(items) != len(rows):
                LOGGER.warning(json.dumps({
                    "event": "friend_directory_unavailable",
                    "reason": "envelope" if rows is None else "row" if len(items) != len(rows) else "account",
                }))
                return self.ok({"ok": False, "error": "暂时无法核对好友列表"}, 503)
            setattr(u, "friend_message_peers", {item["id"] for item in items})
            payload = N.envelope(result, items=items)
            payload["list"] = items
            payload["status"] = result.status
            payload = empty_list_envelope(result, payload, "通讯录为空")
            if q("summary", "0") == "1":
                return self.ok(
                    {"ok": bool(payload.get("ok")), "count": int(payload.get("count") or 0)}
                )
            return self.ok(payload)
        if path == "/api/social/visitors":
            visit_type = q("type", "seen_me")
            raw_page = q("page", q("pageindex", "0"))
            if not re.fullmatch(r"[0-9]{1,10}", raw_page):
                return self.ok({"ok": False, "error": "访客页码无效"}, 400)
            page = int(raw_page)
            if visit_type == "seen_me":
                fetch = app.social.viewed_me
            elif visit_type == "seen_by_me":
                fetch = app.social.i_viewed
            else:
                return self.ok(
                    {"ok": False, "error": "type 仅支持 seen_me 或 seen_by_me"},
                    400,
                )
            def read_visitors(index: int) -> Dict[str, Any]:
                result = fetch(str(index))
                payload = _visitor_page(result, index)
                if index == 0 and visit_type == "seen_me" and payload.get("ok"):
                    notice = _observe_social_notice(notices, "visitors", result, payload["items"])
                    if notice:
                        payload["notice"] = notice
                return payload

            if q("summary", "0") == "1":
                return self.ok(_relationship_summary(read_visitors, page, key_field="visitor_keys"))
            return self.ok(read_visitors(page))
        if path == "/api/social/blacklist":
            peer = q("peer")
            if "peer" in qs and (len(qs["peer"]) != 1 or not _valid_block_target(str(app.session.uid or ""), peer)):
                return self.ok({"ok": False, "error": "请选择其他用户"}, 400)
            _stored, payload = Handler._load_message_block_snapshot(
                self,
                u,
                path=path,
                fetcher=app.social.my_blacklist,
                peer_attribute="blocked_message_peers",
                timestamp_attribute="blocked_message_peers_snapshot_at",
            )
            if _stored and peer:
                return self.ok({"ok": True, "peer": peer, "blocked": peer in u.blocked_message_peers})
            status = (
                503
                if payload.get("code")
                in {
                    "MESSAGE_BLOCK_POLICY_PERSISTENCE_FAILED",
                    "MESSAGE_BLOCK_POLICY_SYNC_UNAVAILABLE",
                }
                else 200
            )
            return self.ok(payload, status)
        if path == "/api/social/blacklist-me":
            _stored, payload = Handler._load_message_block_snapshot(
                self,
                u,
                path=path,
                fetcher=app.social.blacklist_me,
                peer_attribute="blocked_by_message_peers",
                timestamp_attribute="blocked_by_message_peers_snapshot_at",
            )
            status = (
                503
                if payload.get("code")
                in {
                    "MESSAGE_BLOCK_POLICY_PERSISTENCE_FAILED",
                    "MESSAGE_BLOCK_POLICY_SYNC_UNAVAILABLE",
                }
                else 200
            )
            return self.ok(payload, status)

        # ---- match ----
        if path == "/api/match/history":
            raw_page = str(q("page", "1") or "1").strip()
            if not raw_page.isdigit() or not 1 <= int(raw_page) <= 100_000:
                return self.ok({"ok": False, "error": "匹配历史页码无效"}, 400)
            loader = getattr(self, "_request_match_history_loader", None)
            if not callable(loader):
                lock = getattr(u, "lock", None)
                if lock is None:
                    history = list(getattr(u, "match_history", []) or [])
                else:
                    with lock:
                        history = list(getattr(u, "match_history", []) or [])
                page = int(raw_page)
                page_size = 10
                start = (page - 1) * page_size
                items = history[start : start + page_size]
                has_more = start + len(items) < len(history)
                return self.ok(
                    {
                        "ok": True,
                        "items": items,
                        "list": items,
                        "count": len(history),
                        "page": page,
                        "next_page": page + 1 if has_more else None,
                        "has_more": has_more,
                    }
                )
            try:
                return self.ok(loader(int(raw_page)))
            except Exception:
                return self.ok(
                    {"ok": False, "error": "匹配历史暂时无法加载，请稍后重试"},
                    503,
                )
        if path == "/api/match/status":
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="bbw-match") as pool:
                cards, nums = measured_pool_map(
                    pool, lambda call: app.call(call, uid=app.session.uid), ("getMyCard", "getMatchNum")
                )
            who = N.session_user_dto(app.whoami())
            status = N.normalize_match_status(cards.data, nums.data, who)
            raw_user = getattr(app.session, "raw_user", {}) or {}
            if not isinstance(raw_user, dict):
                raw_user = {}
            filters = N.normalize_match_filters(raw_user)
            filters["properties"] = _saved_match_properties(
                raw_user, filters["property"]
            )
            return self.ok(
                {
                    "ok": True,
                    "user": who,
                    "status": status,
                    "display": status["display"],
                    "filters": filters,
                    "capabilities": Handler.web_user_capabilities(self, u),
                    # keep raw only for lab debugging if needed
                    "cards_ok": cards.ok,
                    "nums_ok": nums.ok,
                }
            )
        if path == "/api/match/voice/status":
            return self.ok(
                {
                    "ok": True,
                    **_voice_match_state(u),
                    "credential_ready": _voice_rong_credentials(u) is not None,
                    "sdk": dict(VOICE_WEB_SDK),
                    "capabilities": Handler.web_user_capabilities(self, u),
                }
            )
        if path in {"/api/match/online-users", "/api/match/nearby-users"}:
            capabilities = Handler.web_user_capabilities(self, u)
            gender = _discovery_gender(q("gender", "不限"))
            property_ = _discovery_property(q("property", "不限"))
            age_value = str(q("age", "不限") or "不限").strip()
            age_range = _discovery_age_range(age_value)
            if not gender or not property_ or age_range is None:
                return self.ok({"ok": False, "error": "筛选条件无效"}, 400)

            custom_city_value = str(q("city", "") or "").strip()
            custom_city = _custom_city(custom_city_value)
            if custom_city_value and not custom_city:
                return self.ok({"ok": False, "error": "城市名称无效"}, 400)
            if custom_city and not capabilities.get("nearby_custom_city"):
                return self.ok(
                    {
                        "ok": False,
                        "code": "CUSTOM_CITY_PERMISSION_REQUIRED",
                        "error": "自定义城市筛选需要管理员授权",
                        "capabilities": capabilities,
                    },
                    403,
                )

            latitude_value = str(q("latitude", "") or "").strip()
            longitude_value = str(q("longitude", "") or "").strip()
            latitude = _coordinate(latitude_value, -90.0, 90.0) if latitude_value else None
            longitude = _coordinate(longitude_value, -180.0, 180.0) if longitude_value else None
            if bool(latitude_value) != bool(longitude_value) or (
                latitude_value and (latitude is None or longitude is None)
            ):
                return self.ok({"ok": False, "error": "位置信息无效"}, 400)

            result = app.match.online_users(
                id=app.session.uid,
                gender=gender,
                property=property_,
                pageIndex=q("page", q("pageIndex", "1")),
            )
            payload = RL(result)
            source_items = list(payload.get("items") or [])
            items = _filter_discovery_users(
                source_items,
                current_uid=str(app.session.uid or ""),
                gender=gender,
                property_=property_,
                age_range=age_range,
            )
            payload["source_count"] = len(source_items)
            payload["filters"] = {
                "gender": gender,
                "property": property_,
                "age": age_value,
            }

            if path == "/api/match/nearby-users":
                configured_city = _current_profile_region(u)
                target_city = custom_city or configured_city
                if target_city:
                    items = [item for item in items if _same_city(item.get("city"), target_city)]
                    payload["location"] = {
                        "mode": "custom_city" if custom_city else "profile_city",
                        "city": target_city,
                        "label": f"当前城市：{target_city}",
                    }
                elif latitude is not None and longitude is not None:
                    origin = (latitude, longitude)
                    coordinate_map = _raw_user_coordinates(getattr(result, "data", None))
                    nearby_items: List[Tuple[float, Dict[str, Any]]] = []
                    for item in items:
                        point = coordinate_map.get(str(item.get("id") or ""))
                        if point is None:
                            continue
                        distance = _distance_km(origin, point)
                        if distance <= NEARBY_RADIUS_KM:
                            nearby_items.append((distance, _with_discovery_distance(item, distance)))
                    nearby_items.sort(key=lambda value: value[0])
                    items = [item for _distance, item in nearby_items]
                    payload["location"] = {
                        "mode": "browser_location",
                        "city": "",
                        "label": f"当前位置附近 {int(NEARBY_RADIUS_KM)} 公里",
                        "radius_km": NEARBY_RADIUS_KM,
                    }
                else:
                    return self.ok(_nearby_people_location_missing(capabilities))

            payload["items"] = items[:50]
            payload["list"] = payload["items"]
            payload["count"] = len(payload["items"])
            payload["capabilities"] = capabilities
            return self.ok(payload)
        if path == "/api/match/bottles":
            return self.ok(RE(app.match.my_bottles(uid=app.session.uid), "bottle"))

        # ---- tasks ----
        if path == "/api/tasks":
            status_only = q("moment_view", "") == "1"
            enabled = Handler.web_user_capabilities(self, u)["moment_view_task"]
            if status_only and not enabled:
                return self.ok({"ok": True, "moment_view_task": {"state": "disabled"}})
            if status_only:
                # Do not double each check by fetching the red-dot endpoint.
                create = app.call("createHotActivityList", uid=app.session.uid)
            else:
                items, create, have = _load_tasks(app)
                if not items and not create.ok and not _is_false_response(create, "false"):
                    return self.ok({"ok": False, "error": "任务进度暂时无法更新"}, 503)
                authoritative = bool(create.ok and N.extract_list(create.data))
                if authoritative:
                    _attach_chat_progress(items, getattr(self, "_request_sent_messages_today", None))
                rewards = getattr(self, "_request_moment_rewards", None)
                if isinstance(rewards, MomentRewards):
                    try:
                        rewards.annotate(items, authoritative=authoritative)
                    except Exception:
                        LOGGER.warning("moment reward status unavailable", exc_info=True)
            # Only a successful task list establishes eligibility. The red-dot
            # fallback can still supply ordinary cards, but never task checks.
            eligible = []
            if enabled and getattr(create, "ok", False):
                eligible = N.normalize_tasks(getattr(create, "data", None))
            status = _moment_view_task_status(
                eligible,
                enabled=enabled,
                task_id=str(q("task_id", "") or "").strip() if status_only else "",
            )
            if status_only:
                return self.ok({"ok": True, "moment_view_task": status})
            return self.ok(
                {
                    "ok": True,
                    "moment_view_task": status,
                    "items": items,
                    "count": len(items),
                    "create": RT(create),
                    "have": RT(have),
                }
            )

        # ---- room ----
        if path == "/api/room/top":
            return self.ok(room_top_envelope(app.room.top()))
        if path == "/api/room/auth":
            return self.ok(R(app.room.auth(app.session.uid), include_value=True))
        if path == "/api/room/tips":
            return self.ok(R(app.room.tips(q("type", "1")), include_value=True))
        if path == "/api/room/songs":
            return self.ok(RE(app.room.song_list(q("room_id", "")), "song"))
        if path == "/api/room/user":
            return self.ok(R(app.room.get_user_room_info(q("uid") or None), include_value=True))

        # ---- wallet ----
        if path == "/api/wallet":
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="bbw-wallet") as pool:
                me, myg = measured_pool_map(pool, lambda read: read(), (app.profile.get_me, app.economy.my_gifts))
            u.persist()
            user = N.session_user_dto(app.whoami())
            return self.ok(
                {
                    "ok": True,
                    "user": user,
                    "me": R(me),
                    "my_gifts": RG(myg),
                    "withdrawal_pending": withdrawal.blocked(_wallet_journal(self, app)),
                    "membership": {
                        "vip": str(user.get("vip") or "0"),
                        "svip": str(user.get("svip") or "0"),
                        "source": "server",
                        "read_only": True,
                    },
                }
            )

        # ---- im ----
        if path == "/api/im/message-policy":
            if not Handler.ensure_message_blocks_loaded(self, u):
                # A partial block snapshot is never permission to enter. Tell
                # the client when this account can actually be checked again.
                retry_at = float(getattr(u, "message_blocks_retry_at", 0.0) or 0.0)
                retry_seconds = max(1, math.ceil(retry_at - time.monotonic()))
                return self.ok(
                    {
                        "ok": False,
                        "code": "MESSAGE_BLOCK_POLICY_UNAVAILABLE",
                        "error": "黑名单状态暂时无法确认，私聊功能已临时关闭",
                        "retryable": True,
                    },
                    503,
                    extra_headers={"Retry-After": str(retry_seconds)},
                )
            durable_blocked_peers = (
                ()
                if Handler.message_block_snapshots_fresh(self, u)
                else (
                    getattr(self, "_request_message_policy_blocked_peers", ())
                    or ()
                )
            )
            blocked_peers = {
                str(peer).strip()
                for peer in (
                    list(getattr(u, "blocked_message_peers", set()) or set())
                    + list(getattr(u, "blocked_by_message_peers", set()) or set())
                    + list(durable_blocked_peers)
                )
                if str(peer).strip()
                and str(peer).strip().lower() not in {"0", "none", "null"}
                and str(peer).strip() != str(app.session.uid or "")
            }
            match_peers = {
                str(peer).strip()
                for peer in (
                    list(getattr(u, "match_message_peers", set()) or set())
                    + list(
                        getattr(self, "_request_message_policy_match_peers", ())
                        or ()
                    )
                )
                if str(peer).strip()
                and str(peer).strip().lower() not in {"0", "none", "null"}
                and str(peer).strip() != str(app.session.uid or "")
            }
            allowed_peers = {
                str(peer).strip()
                for peer in (
                    list(getattr(u, "friend_message_peers", set()) or set())
                    + list(getattr(u, "match_message_peers", set()) or set())
                    + list(getattr(u, "conversation_message_peers", set()) or set())
                    + list(
                        getattr(self, "_request_message_policy_allowed_peers", ())
                        or ()
                    )
                )
                if str(peer).strip()
                and str(peer).strip().lower() not in {"0", "none", "null"}
                and str(peer).strip() != str(app.session.uid or "")
            }
            allowed_peers.update(match_peers)
            match_peers.difference_update(blocked_peers)
            allowed_peers.difference_update(blocked_peers)
            im_authority = _user_im_authority_provider(u)
            return self.ok(
                {
                    "ok": True,
                    "capabilities": Handler.web_user_capabilities(self, u),
                    **(
                        {"im_authority_provider": im_authority}
                        if im_authority
                        else {}
                    ),
                    "match_peers": sorted(match_peers)[:5000],
                    "allowed_peers": sorted(allowed_peers)[:5000],
                    **contact_remarks.cached(u, sorted(allowed_peers)[:5000]),
                    "blocked_peers": sorted(blocked_peers),
                }
            )
        if path == "/api/im/tim":
            capabilities = Handler.web_user_capabilities(self, u)
            if not capabilities.get("direct_im_credentials"):
                return Handler.deny_broad_im_credentials(self, capabilities)
            if not Handler.ensure_message_blocks_loaded(self, u):
                return self.ok(
                    {
                        "ok": False,
                        "code": "MESSAGE_BLOCK_POLICY_UNAVAILABLE",
                        "error": "黑名单状态暂时无法确认，实时消息凭证已暂停下发",
                    },
                    503,
                )
            try:
                payload = u.native.im.tim_login_payload(
                    prefer="server",
                    allow_local_fallback=False,
                )
                if not payload.get("userSig") or not payload.get("userID"):
                    return self.ok(
                        {
                            "ok": False,
                            "error": {
                                "title": "消息登录凭证不完整",
                                "detail": "缺少用户标识或登录签名，请重新登录后再试",
                            },
                        },
                        400,
                    )
                return self.ok(
                    {
                        "ok": True,
                        **payload,
                        "sig_len": len(str(payload.get("userSig") or "")),
                    }
                )
            except Exception as exc:
                return self.ok(
                    {"ok": False, "error": _safe_error(exc, "消息登录凭证获取失败")},
                    400,
                )
        if path == "/api/im/rong":
            capabilities = Handler.web_user_capabilities(self, u)
            return Handler.deny_broad_im_credentials(self, capabilities)
        if path == "/api/im/rest/health":
            # JD is the preferred conversation/send provider.  A healthy JD
            # service must not be reported as disconnected merely because the
            # legacy TIM compatibility API is suspended.
            breakers = getattr(self, "_request_dependency_breakers", None)
            budget_config = dict(getattr(self, "_request_budget_config", None) or {})
            health_timeout = max(
                4.0,
                float(budget_config.get("provider_timeout_seconds") or 0),
            )
            jd_chat = getattr(u.native, "jd_chat", None)
            jd_live_ok = getattr(jd_chat, "is_live_connected", None)
            if callable(jd_live_ok):
                try:
                    if jd_live_ok():
                        return self.ok({"ok": True, "source": "jd_chat", "provider": "jd-chat"})
                except Exception:
                    pass
            jd_health = getattr(jd_chat, "health", None)
            if callable(jd_health):
                try:
                    jd_result = _jd_dependency_call(
                        jd_health,
                        provider="jd-chat",
                        domain="im-health",
                        timeout=health_timeout,
                        breakers=breakers,
                        request_id=str(getattr(self, "_request_id", "") or ""),
                    )
                    if jd_messages.result_ok(jd_result):
                        return self.ok({"ok": True, "source": "jd_chat", "provider": "jd-chat"})
                except Exception:
                    pass
            # Compatibility fallback proves the APK-derived TIM secret works.
            if breakers is not None and breakers.retry_after("tim", "im-read") > 0:
                return self.ok(
                    {
                        "ok": False,
                        "error_code": 60020,
                        "error_info": "TIM service unavailable",
                        "retry_after": int(breakers.retry_after("tim", "im-read")),
                    }
                )
            sample = str(app.session.uid or "1")
            if breakers is not None:
                try:
                    tim_health = _dependency_call(
                        u.native.tim_rest.health,
                        sample_uid=sample,
                        provider="tim",
                        domain="im-read",
                        breakers=breakers,
                        request_id=str(getattr(self, "_request_id", "") or ""),
                    )
                    return self.ok(tim_health)
                except DependencyCircuitOpen as exc:
                    return self.ok(
                        {
                            "ok": False,
                            "error_code": 60020,
                            "error_info": "TIM service unavailable",
                            "retry_after": exc.retry_after,
                        }
                    )
            return self.ok(u.native.tim_rest.health(sample_uid=sample))
        if path == "/api/im/rest/online":
            uid = q("uid") or app.session.uid or ""
            r = u.native.tim_rest.query_online([uid] if uid else ["1"])
            return self.ok(r.to_dict(), 200 if r.ok else 400)
        if path == "/api/im/presence":
            requested = _presence_uids((qs.get("uids") or []) + (qs.get("uid") or []))
            if not requested:
                return self.ok({"ok": False, "error": "缺少用户 UID"}, 400)
            web_online: Set[str] = set()
            retry_after = 0
            if PRESENCE_BACKEND is not None:
                try:
                    web_online = set(PRESENCE_BACKEND.read_web_presence(requested))
                    retry_after = int(PRESENCE_BACKEND.presence_rest_retry_after())
                except Exception:
                    web_online = set()
                    retry_after = 0
            profile_cache = getattr(u, "profile_cache", None)
            hidden_presence_uids: Set[str] = set()
            if isinstance(profile_cache, dict):
                now_mono = time.monotonic()
                for uid in requested:
                    cached = _profile_cache_hit(profile_cache.get(uid), now_mono, PROFILE_CACHE_TTL_SEC)
                    if _profile_hides_presence(cached):
                        hidden_presence_uids.add(uid)
            # An explicit hide preference must also suppress a web heartbeat
            # and take precedence over a positive TIM fallback.
            web_online.difference_update(hidden_presence_uids)
            unresolved = [uid for uid in requested if uid not in web_online and uid not in hidden_presence_uids]
            normalized: Dict[str, Any] = {
                "ok": False,
                "items": [],
                "list": [],
                "count": 0,
                "message": "在线状态暂时不可用",
            }
            budget_config = dict(
                getattr(self, "_request_budget_config", None) or {}
            )
            presence_timeout = float(
                budget_config.get("presence_timeout_seconds") or 0
            )
            presence_deadline = (
                RequestDeadline(presence_timeout)
                if presence_timeout > 0
                else None
            )
            tim_suspended = _is_tim_rest_suspended()
            if tim_suspended and retry_after <= 0:
                retry_after = 300
            try:
                if unresolved and retry_after <= 0 and not tim_suspended:
                    result = _dependency_call(
                        u.native.tim_rest.query_online,
                        unresolved,
                        provider="tim",
                        domain="presence",
                        breakers=getattr(
                            self,
                            "_request_dependency_breakers",
                            None,
                        ),
                        timeout=presence_timeout or None,
                        deadline=presence_deadline,
                        request_id=str(
                            getattr(self, "_request_id", "") or ""
                        ),
                    )
                    normalized = _normalize_presence_result(result, unresolved)
                    if not result.ok and PRESENCE_BACKEND is not None:
                        PRESENCE_BACKEND.mark_presence_rest_unavailable(result.error_code)
                        retry_after = int(PRESENCE_BACKEND.presence_rest_retry_after())
                elif not unresolved:
                    normalized = {
                        "ok": True,
                        "items": [],
                        "list": [],
                        "count": 0,
                        "message": "在线状态已更新",
                    }
            except DependencyCircuitOpen as exc:
                retry_after = max(retry_after, exc.retry_after)
                if PRESENCE_BACKEND is not None:
                    try:
                        PRESENCE_BACKEND.mark_presence_rest_unavailable(0)
                    except Exception:
                        pass
            except Exception:
                if PRESENCE_BACKEND is not None:
                    try:
                        PRESENCE_BACKEND.mark_presence_rest_unavailable(0)
                        retry_after = int(PRESENCE_BACKEND.presence_rest_retry_after())
                    except Exception:
                        pass
            by_uid = {
                str(item.get("uid") or ""): item
                for item in normalized.get("items", [])
                if isinstance(item, dict) and item.get("uid")
            }
            if isinstance(profile_cache, dict):
                now_mono = time.monotonic()
                for uid in requested:
                    if uid in by_uid or uid in web_online or uid in hidden_presence_uids:
                        continue
                    cached_profile = _profile_cache_hit(profile_cache.get(uid), now_mono, PRESENCE_CACHE_TTL_SEC)
                    if not cached_profile:
                        continue
                    if _profile_hides_presence(cached_profile):
                        hidden_presence_uids.add(uid)
                        continue
                    raw_cached_online = (
                        cached_profile.get("online")
                        if cached_profile.get("online") not in (None, "")
                        else cached_profile.get("is_online")
                    )
                    p_status, p_label, p_online = _presence_status(raw_cached_online)
                    if p_status != "unknown":
                        by_uid[uid] = {
                            "uid": uid,
                            "status": p_status,
                            "label": p_label,
                            "is_online": p_online,
                            "source": "profile",
                        }
            jd_chat_presence = getattr(getattr(u, "native", None), "jd_chat", None)
            jd_user_profile = getattr(jd_chat_presence, "user_profile", None)
            jd_presence_targets = [
                uid
                for uid in requested
                if uid not in by_uid
                and uid not in web_online
                and uid not in hidden_presence_uids
                and uid.isdigit()
            ][:16]
            if (
                jd_presence_targets
                and callable(jd_user_profile)
                and not (presence_deadline is not None and getattr(presence_deadline, "expired", False))
            ):
                jd_breakers = getattr(self, "_request_dependency_breakers", None)
                jd_req_id = str(getattr(self, "_request_id", "") or "")
                jd_call_timeout = min(float(presence_timeout or 2.0), 2.5) if presence_timeout else 2.0

                def _fetch_jd_presence(target_uid: str) -> Tuple[str, Optional[Dict[str, Any]]]:
                    if presence_deadline is not None and getattr(presence_deadline, "expired", False):
                        return target_uid, None
                    try:
                        res = _jd_dependency_call(
                            jd_user_profile,
                            target_uid,
                            provider="jd-chat",
                            domain="presence",
                            breakers=jd_breakers,
                            timeout=jd_call_timeout,
                            deadline=presence_deadline,
                            request_id=jd_req_id,
                        )
                        if not jd_messages.result_ok(res):
                            return target_uid, None
                        raw_data = jd_messages.result_data(res)
                        if isinstance(raw_data, Mapping):
                            inner = raw_data.get("data")
                            if isinstance(inner, Mapping):
                                return target_uid, dict(inner)
                            if any(k in raw_data for k in ("isOnline", "is_online", "userId", "id", "nickname")):
                                return target_uid, dict(raw_data)
                    except Exception:
                        return target_uid, None
                    return target_uid, None

                with ThreadPoolExecutor(
                    max_workers=min(4, len(jd_presence_targets)),
                    thread_name_prefix="bbw-jd-presence",
                ) as pool:
                    jd_profiles = measured_pool_map(pool, _fetch_jd_presence, jd_presence_targets)

                fetched_mono = time.monotonic()
                jd_resolved_any = False
                for target_uid, p_data in jd_profiles:
                    if not isinstance(p_data, dict):
                        continue
                    returned_uid = jd_messages.uid(jd_messages.first(p_data, ("userId", "user_id", "uid", "id")))
                    if returned_uid and returned_uid != target_uid:
                        continue
                    hide_flag = _profile_hides_presence(p_data)
                    raw_is_online = (
                        p_data.get("isOnline")
                        if "isOnline" in p_data
                        else p_data.get("is_online")
                    )
                    if isinstance(profile_cache, dict):
                        prev_cached = profile_cache.get(target_uid)
                        hide_flag = hide_flag or _profile_hides_presence(
                            _profile_cache_hit(prev_cached, fetched_mono, PROFILE_CACHE_TTL_SEC)
                        )
                        merged_p: Dict[str, Any] = (
                            dict(prev_cached[1])
                            if isinstance(prev_cached, tuple) and len(prev_cached) == 2 and isinstance(prev_cached[1], Mapping)
                            else {"id": target_uid, "uid": target_uid}
                        )
                        if p_data.get("nickname"):
                            merged_p["nickname"] = str(p_data["nickname"]).strip()
                        if p_data.get("avatar"):
                            merged_p["avatar"] = str(p_data["avatar"]).strip()
                        merged_p.pop("hideOnlineStatus", None)
                        merged_p.pop("hideOnline", None)
                        merged_p["hide_online"] = "1" if hide_flag else "0"
                        if hide_flag:
                            for key in ("online", "is_online", "isOnline", "last_seen_at", "lastSeenAt"):
                                merged_p.pop(key, None)
                        elif isinstance(raw_is_online, bool):
                            merged_p["is_online"] = raw_is_online
                            merged_p["online"] = "在线" if raw_is_online else "离线"
                            if p_data.get("lastSeenAt"):
                                merged_p["last_seen_at"] = str(p_data["lastSeenAt"]).strip()
                        profile_cache[target_uid] = (fetched_mono, merged_p)
                    if hide_flag:
                        hidden_presence_uids.add(target_uid)
                        continue
                    p_status, p_label, p_online = _presence_status(raw_is_online)
                    if p_status != "unknown":
                        jd_resolved_any = True
                        by_uid[target_uid] = {
                            "uid": target_uid,
                            "status": p_status,
                            "label": p_label,
                            "is_online": p_online,
                            "source": "profile",
                        }
                if jd_resolved_any:
                    retry_after = 0
            if callable(jd_user_profile) and by_uid:
                retry_after = 0
            # A concurrent brief profile lookup may have completed while
            # presence was being fetched. Never replace that opt-out with a heartbeat.
            if isinstance(profile_cache, dict):
                now_mono = time.monotonic()
                hidden_presence_uids.update(
                    uid for uid in requested if _profile_hides_presence(
                        _profile_cache_hit(profile_cache.get(uid), now_mono, PROFILE_CACHE_TTL_SEC)
                    )
                )
                web_online.difference_update(hidden_presence_uids)
            for uid in web_online:
                by_uid[uid] = {
                    "uid": uid,
                    "status": "online",
                    "label": "在线",
                    "is_online": True,
                    "source": "web",
                }
            for uid in hidden_presence_uids:
                by_uid.pop(uid, None)
            items = [
                by_uid.get(
                    uid,
                    {
                        "uid": uid,
                        "status": "unknown",
                        "label": "状态未知",
                        "is_online": None,
                        **({"hide_online": True} if uid in hidden_presence_uids else {}),
                    },
                )
                for uid in requested
            ]
            available = bool(normalized.get("ok")) or bool(web_online) or bool(by_uid)
            unknown_count = sum(1 for item in items if item.get("status") == "unknown")
            payload = {
                "ok": available,
                "partial": bool(normalized.get("partial"))
                or (not bool(normalized.get("ok")) and bool(unresolved)),
                "unknown_count": unknown_count,
                "items": items,
                "list": items,
                "count": len(items),
                "message": "在线状态已更新" if available else "在线状态暂时不可用",
                "retry_after": max(0, retry_after),
            }
            return self.ok(payload)
        if path == "/api/im/bootstrap":
            capabilities = Handler.web_user_capabilities(self, u)
            return Handler.deny_broad_im_credentials(self, capabilities)
        if path == "/api/im/stickers":
            global _JD_STICKERS_CACHE
            jd_stickers_env: Optional[Dict[str, Any]] = None
            now_mono = time.monotonic()
            if _JD_STICKERS_CACHE[1] is not None and now_mono - _JD_STICKERS_CACHE[0] < _JD_STICKERS_CACHE_TTL_SEC:
                jd_stickers_env = dict(_JD_STICKERS_CACHE[1])
            else:
                jd_client_st = getattr(getattr(u, "native", None), "jd_chat", None)
                jd_stickers_fn = getattr(jd_client_st, "stickers", None)
                if callable(jd_stickers_fn):
                    try:
                        st_res = _jd_dependency_call(
                            jd_stickers_fn,
                            provider="jd-chat",
                            domain="im-stickers",
                            breakers=getattr(self, "_request_dependency_breakers", None),
                            timeout=3.5,
                            request_id=str(getattr(self, "_request_id", "") or ""),
                        )
                        jd_stickers_env = jd_messages.stickers_envelope(st_res)
                        if jd_stickers_env is not None:
                            _JD_STICKERS_CACHE = (time.monotonic(), dict(jd_stickers_env))
                    except Exception:
                        jd_stickers_env = None
            try:
                legacy_env = RE(app.im.stickers(), "sticker")
            except Exception:
                legacy_env = None
            if jd_stickers_env is not None:
                if isinstance(legacy_env, dict) and legacy_env.get("ok") and isinstance(legacy_env.get("groups"), list):
                    merged_groups = list(jd_stickers_env["groups"]) + [
                        g for g in legacy_env["groups"] if isinstance(g, Mapping)
                    ]
                    merged_env = dict(jd_stickers_env)
                    merged_env["groups"] = merged_groups
                    return self.ok(merged_env)
                return self.ok(jd_stickers_env)
            if legacy_env is not None:
                return self.ok(legacy_env)
            return self.ok({"ok": True, "groups": [], "items": [], "list": [], "count": 0})
        if path == "/api/im/conversations":
            budget_config = dict(
                getattr(self, "_request_budget_config", None) or {}
            )
            im_budget = float(budget_config.get("im_budget_seconds") or 0)
            tim_timeout = float(
                budget_config.get("tim_timeout_seconds") or 0
            )
            provider_timeout = float(
                budget_config.get("provider_timeout_seconds") or 0
            )
            deadline = RequestDeadline(im_budget) if im_budget > 0 else None
            breakers = getattr(self, "_request_dependency_breakers", None)
            request_id = str(getattr(self, "_request_id", "") or "")
            raw_activity_since = str(q("since", "") or "").strip()
            activity_since: Optional[float] = None
            if raw_activity_since:
                try:
                    activity_since = float(raw_activity_since)
                except (TypeError, ValueError, OverflowError):
                    try:
                        parsed_since = datetime.fromisoformat(
                            raw_activity_since.replace("Z", "+00:00")
                        )
                        activity_since = parsed_since.timestamp()
                    except (TypeError, ValueError, OverflowError, OSError):
                        return self.ok(
                            {"ok": False, "error": "会话时间范围无效"},
                            400,
                        )
                if activity_since is not None and abs(activity_since) >= 10**12:
                    activity_since /= 1000
                if (
                    activity_since is None
                    or not math.isfinite(activity_since)
                    or activity_since <= 0
                ):
                    return self.ok(
                        {"ok": False, "error": "会话时间范围无效"},
                        400,
                    )
            # APK v162 moved the conversation list to the independent JD Chat
            # service.  Prefer it whenever a valid session token is available;
            # retain TIM as a compatibility fallback for older accounts and
            # local test harnesses that do not expose ``jd_chat``.
            jd_payload: Optional[Dict[str, Any]] = None
            jd_chat = getattr(u.native, "jd_chat", None)
            if jd_chat is not None and callable(
                getattr(jd_chat, "conversations", None)
            ):
                try:
                    jd_payload = _jd_recent_conversation_envelope(
                        app,
                        jd_chat,
                        str(app.session.uid or ""),
                        u.profile_cache,
                        deadline=deadline,
                        call_timeout=provider_timeout or tim_timeout or None,
                        breakers=breakers,
                        request_id=request_id,
                        activity_since=activity_since,
                        fetch_profiles=q("profiles", "") != "cached",
                    )
                except Exception as exc:
                    # Do not turn a transient JD outage into a blank list when
                    # the legacy provider is still usable.
                    LOGGER.warning(
                        json.dumps(
                            {
                                "event": "jd_conversations_fallback",
                                "error_type": type(exc).__name__,
                                "request_id": request_id[:64],
                            },
                            ensure_ascii=False,
                            sort_keys=True,
                        )
                    )
                    jd_payload = None
            try:
                if jd_payload is not None:
                    payload = jd_payload
                else:
                    payload = _tim_recent_conversation_envelope(
                        app,
                        u.native.tim_rest,
                        str(app.session.uid or ""),
                        u.profile_cache,
                        deadline=deadline,
                        call_timeout=tim_timeout or None,
                        breakers=breakers,
                        request_id=request_id,
                        activity_since=activity_since,
                    )
            except Exception:
                if deadline is not None and deadline.expired:
                    return self.ok(
                        {
                            "ok": False,
                            "code": "IM_INTERACTIVE_BUDGET_EXHAUSTED",
                            "error": "聊天列表暂时不可用，请稍后重试",
                            "retryable": True,
                            "retry_after": 2,
                            "items": [],
                            "list": [],
                            "count": 0,
                        },
                        503,
                        extra_headers={"Retry-After": "2"},
                    )
                try:
                    result = _dependency_call(
                        app.im.history_conversations,
                        q("page", "1"),
                        invalid_response=_is_html_protocol_result,
                        provider="beibeiwu",
                        domain="im-list",
                        breakers=breakers,
                        timeout=provider_timeout or None,
                        deadline=deadline,
                        request_id=request_id,
                    )
                except DependencyCircuitOpen as exc:
                    return self.ok(
                        {
                            "ok": False,
                            "code": "UPSTREAM_CONVERSATIONS_UNAVAILABLE",
                            "error": "聊天列表暂时不可用，请稍后重试",
                            "retryable": True,
                            "retry_after": exc.retry_after,
                            "items": [],
                            "list": [],
                            "count": 0,
                        },
                        503,
                        extra_headers={"Retry-After": str(exc.retry_after)},
                    )
                except Exception:
                    return self.ok(
                        {
                            "ok": False,
                            "code": "UPSTREAM_CONVERSATIONS_UNAVAILABLE",
                            "error": "聊天列表暂时不可用，请稍后重试",
                            "retryable": True,
                            "items": [],
                            "list": [],
                            "count": 0,
                        },
                        502,
                    )
                if _is_html_protocol_result(result) or not getattr(result, "ok", False):
                    retry_after = (
                        max(
                            int(breakers.retry_after("beibeiwu", "im-list")),
                            int(breakers.retry_after("jd-chat", "im-list")),
                        )
                        if breakers is not None
                        else 0
                    )
                    return self.ok(
                        {
                            "ok": False,
                            "code": "UPSTREAM_CONVERSATIONS_UNAVAILABLE",
                            "error": "聊天列表暂时不可用，请稍后重试",
                            "retryable": True,
                            "retry_after": retry_after,
                            "items": [],
                            "list": [],
                            "count": 0,
                        },
                        502,
                        extra_headers=(
                            {"Retry-After": str(retry_after)}
                            if retry_after > 0
                            else None
                        ),
                    )
                payload = conversation_envelope(app, result, u.profile_cache)
                if activity_since is not None:
                    filtered_items = [
                        item
                        for item in payload.get("items", [])
                        if isinstance(item, Mapping)
                        and conversation_time(item.get("timestamp"))
                        >= activity_since
                    ]
                    payload.update(
                        items=filtered_items,
                        list=filtered_items,
                        count=len(filtered_items),
                        snapshot_complete=False,
                    )
            summary_loader = getattr(self, "_request_conversation_summary_loader", None)
            if callable(summary_loader):
                try:
                    peers = [
                        str(item.get("peer_id") or item.get("conversation_user") or "").strip()
                        for item in payload.get("items", [])
                        if isinstance(item, Mapping)
                    ]
                    _attach_cached_conversation_summaries(
                        payload.get("items", []),
                        summary_loader(peers),
                    )
                    payload["list"] = payload.get("items", [])
                except Exception:
                    pass
            if activity_since is not None:
                # Cached summaries only enrich previews; filtering again after
                # enrichment keeps the activity boundary authoritative.
                filtered_items = [
                    item
                    for item in payload.get("items", [])
                    if isinstance(item, Mapping)
                    and conversation_time(item.get("timestamp"))
                    >= activity_since
                ]
                payload.update(
                    items=filtered_items,
                    list=filtered_items,
                    count=len(filtered_items),
                    snapshot_complete=False,
                )
            session_read_seqs = getattr(u, "jd_read_sequences", None)
            if isinstance(session_read_seqs, Mapping) and session_read_seqs and isinstance(payload.get("items"), list):
                _apply_conversation_read_watermarks(
                    payload["items"],
                    {},
                    sequence_watermarks=dict(session_read_seqs),
                )
                payload["list"] = payload["items"]
            if isinstance(payload.get("items"), list):
                latest_seq_cache = getattr(u, "jd_latest_peer_sequences", None)
                confirmed_reads: Dict[str, int] = {}
                if not isinstance(latest_seq_cache, dict):
                    latest_seq_cache = {}
                    setattr(u, "jd_latest_peer_sequences", latest_seq_cache)
                for conv_item in payload["items"]:
                    if not isinstance(conv_item, Mapping):
                        continue
                    if not (
                        str(conv_item.get("source") or "").strip().lower() == "jd_chat"
                        or str(conv_item.get("provider") or "").strip().lower() == "jd-chat"
                    ):
                        continue
                    c_peer = str(conv_item.get("peer_id") or conv_item.get("conversation_user") or "").strip()
                    c_seq = provider_sequence(conv_item.get("activity_sequence"))
                    if c_peer and c_seq > 0:
                        latest_seq_cache[c_peer] = max(int(latest_seq_cache.get(c_peer) or 0), c_seq)
                        if (
                            conv_item.get("unread_authoritative") is True
                            and int(conv_item.get("unread_count") or 0) == 0
                        ):
                            confirmed_reads[c_peer] = max(confirmed_reads.get(c_peer, 0), c_seq)
                _remember_jd_reads(u, confirmed_reads)
            conversation_peers = getattr(u, "conversation_message_peers", None)
            if conversation_peers is None:
                conversation_peers = set()
                setattr(u, "conversation_message_peers", conversation_peers)
            conversation_peers.update(
                peer
                for peer in _message_peer_ids(payload)
                if peer != str(app.session.uid or "")
            )
            user_lock = getattr(u, "lock", None)
            if user_lock is not None:
                with user_lock:
                    raw_session_dismissed = getattr(u, "jd_dismissed_peers", None)
                    session_dismissed = (
                        dict(raw_session_dismissed)
                        if isinstance(raw_session_dismissed, Mapping)
                        else {}
                    )
            else:
                raw_session_dismissed = getattr(u, "jd_dismissed_peers", None)
                session_dismissed = (
                    dict(raw_session_dismissed)
                    if isinstance(raw_session_dismissed, Mapping)
                    else {}
                )
            if session_dismissed and isinstance(payload.get("items"), list):
                visible_items, dismiss_filtered = _filter_dismissed_conversation_items(
                    payload["items"],
                    session_dismissed,
                )
                if dismiss_filtered:
                    payload.update(
                        items=visible_items,
                        list=visible_items,
                        count=len(visible_items),
                        snapshot_complete=False,
                    )
            return self.ok(payload)
        if path == "/api/im/messages":
            peer = q("peer") or q("uid") or q("yourid")
            if not peer:
                return self.ok({"ok": False, "error": "缺少聊天对象 UID"}, 400)
            summary_only = q("summary", "0") == "1"
            exporting = q("export") == "1" and not summary_only
            tail_probe = exporting and q("export_probe") == "1"
            raw_around_time = str(q("at", "") or "").strip()
            around_time = int(raw_around_time) if raw_around_time.isdigit() else None
            raw_before_time = str(q("before", "") or "").strip()
            raw_before_int = int(raw_before_time) if raw_before_time.isdigit() else None
            before_time = (
                raw_before_int // 1000
                if raw_before_int is not None and raw_before_int > 1_000_000_000_000
                else raw_before_int
            )
            jd_before_ms = (
                raw_before_int * 1000
                if raw_before_int is not None and 0 < raw_before_int < 100_000_000_000
                else raw_before_int
            )
            raw_before_seq = str(q("before_seq", "") or q("beforeSeq", "") or "").strip()
            jd_before_seq = (
                int(raw_before_seq)
                if raw_before_seq.isdigit() and int(raw_before_seq) > 0
                else None
            )
            if summary_only and around_time is None:
                return self.ok({"ok": False, "error": "缺少会话消息时间"}, 400)
            capabilities = Handler.web_user_capabilities(self, u)
            if not Handler.can_view_message_peer(self, u, peer):
                return Handler.deny_private_message(self, capabilities)
            budget_config = dict(
                getattr(self, "_request_budget_config", None) or {}
            )
            im_budget = float(budget_config.get("im_budget_seconds") or 0)
            tim_timeout = float(
                budget_config.get("tim_timeout_seconds") or 0
            )
            provider_timeout = float(
                budget_config.get("provider_timeout_seconds") or 0
            )
            deadline = RequestDeadline(im_budget) if im_budget > 0 else None
            breakers = getattr(self, "_request_dependency_breakers", None)
            request_id = str(getattr(self, "_request_id", "") or "")
            jd_chat = getattr(u.native, "jd_chat", None)
            has_jd_history = callable(getattr(jd_chat, "history", None))

            def history_cooldown() -> int:
                # Only the shared JD history breaker covers other peers.
                # A missing page, TIM fallback or receipt failure does not.
                if not has_jd_history or breakers is None:
                    return 0
                return int(breakers.retry_after("jd-chat", "im-read"))

            def unavailable_history(
                status: int, detail: str, retry_after: int = 0, *, code: str = "UPSTREAM_HISTORY_UNAVAILABLE",
            ) -> None:
                shared = history_cooldown()
                retry_after = shared or retry_after
                return self.ok(
                    {
                        "ok": False, "code": code,
                        "error": {"title": "上游聊天记录暂时不可用", "detail": detail},
                        "retryable": True, "retry_after": retry_after,
                        **({"jd_history_retry_after": shared} if shared else {}),
                        "items": [], "list": [], "count": 0,
                    },
                    status,
                    extra_headers={"Retry-After": str(retry_after)} if retry_after > 0 else None,
                )

            try:
                if has_jd_history:
                    jd_hist_kwargs: Dict[str, Any] = {
                        "peer_id": str(peer),
                        "limit": jd_messages.NATIVE_HISTORY_LOOKAHEAD if tail_probe else (50 if summary_only else 200),
                        "before": jd_before_ms,
                    }
                    if jd_before_seq is not None:
                        try:
                            if "before_seq" in inspect.signature(jd_chat.history).parameters:
                                jd_hist_kwargs["before_seq"] = jd_before_seq
                        except (TypeError, ValueError):
                            pass
                    jd_result = _jd_dependency_call(
                        jd_chat.history,
                        **jd_hist_kwargs,
                        provider="jd-chat",
                        domain="im-read",
                        breakers=breakers,
                        timeout=provider_timeout or tim_timeout or None,
                        deadline=deadline,
                        request_id=request_id,
                    )
                    if jd_messages.result_ok(jd_result):
                        sender = str(app.session.uid or "")
                        envelope = _jd_message_envelope(
                            jd_result, sender, str(peer),
                            page_size=0 if summary_only else jd_hist_kwargs["limit"],
                            probe_short_pages=exporting, require_exact_pair=tail_probe,
                        )
                        if exporting:
                            # A probe is another authorized read, never an instruction
                            # from the client to treat an unverified page as complete.
                            envelope["export_lookahead"] = jd_messages.NATIVE_HISTORY_LOOKAHEAD
                            if tail_probe and jd_messages.verified_export_tail(
                                jd_result, sender, str(peer), envelope["items"],
                            ):
                                envelope["export_tail_verified"] = True
                                envelope["has_more"] = False
                            # Diagnose paging without query strings, identifiers or message bodies.
                            mode = "probe" if tail_probe else "sequence" if jd_before_seq else ("time" if jd_before_ms else "initial")
                            state = ("unverified" if envelope.get("history_verified") is False
                                     else "more" if envelope["has_more"] else "end")
                            if mode != "sequence" or state != "more":
                                logging.getLogger("uvicorn.error").info(json.dumps({
                                    "event": "chat_export_history", "mode": mode, "state": state,
                                }))
                        for item, local_id in jd_messages.pending_send_matches(
                            getattr(jd_chat, "message_id_for_client", None),
                            sender, str(peer), envelope["items"],
                            getattr(self, "headers", {}).get("X-XBLY-Pending-Sends", ""),
                        ):
                            if not item.get("client_message_id"):
                                item["client_message_id"] = local_id
                        return self.ok(envelope)
                    if exporting:
                        upstream_status = getattr(jd_result, "status_code", None)
                        payload = getattr(jd_result, "data", None)
                        if upstream_status == 200 and isinstance(payload, Mapping):
                            code = str(payload.get("code") or "")
                            if code in {"401", "403", "429"}:
                                upstream_status = int(code)
                        if upstream_status in (401, 403):
                            return self.ok({"ok": False, "error": "当前无权导出该会话"}, 403)
                        if upstream_status == 429:
                            return unavailable_history(429, "读取过于频繁，请稍后重试", 60)
                        return unavailable_history(502, "请稍后重新导出")
                payload = _tim_roaming_message_envelope(
                    u.native.tim_rest,
                    str(app.session.uid or ""),
                    str(peer),
                    max_messages=50 if summary_only else 200,
                    around_time=around_time if summary_only else None,
                    before_time=before_time if not summary_only else None,
                    include_read_state=not summary_only and not exporting,
                    deadline=deadline,
                    call_timeout=tim_timeout or None,
                    breakers=breakers,
                    request_id=request_id,
                )
            except Exception:
                if deadline is not None and deadline.expired:
                    return unavailable_history(
                        503, "请求预算已用尽，请稍后重试", 2, code="IM_INTERACTIVE_BUDGET_EXHAUSTED",
                    )
                # The compatibility endpoint has no history cursor. It must
                # never stand in for a missing page of an export.
                if exporting:
                    return unavailable_history(502, "请稍后重新导出")
                try:
                    result = _dependency_call(
                        app.im.history_messages,
                        peer,
                        invalid_response=_is_html_protocol_result,
                        provider="beibeiwu",
                        domain="im-read",
                        breakers=breakers,
                        timeout=provider_timeout or None,
                        deadline=deadline,
                        request_id=request_id,
                    )
                except DependencyCircuitOpen as exc:
                    return unavailable_history(503, "上游服务正在恢复，请稍后重试", exc.retry_after)
                except Exception:
                    return unavailable_history(502, "请稍后重试")
                if _is_html_protocol_result(result) or not getattr(result, "ok", False):
                    retry_after = int(breakers.retry_after("beibeiwu", "im-read")) if breakers is not None else 0
                    return unavailable_history(502, "已改用服务器归档的聊天记录", retry_after)
                payload = RE(result, "message")
                payload["source"] = "history"
            if shared := history_cooldown():
                payload["jd_history_retry_after"] = shared
            if summary_only:
                latest_items = sorted(
                    [item for item in payload.get("items", []) if isinstance(item, Mapping)],
                    key=_tim_message_sort_key,
                )[-1:]
                payload.update(
                    items=latest_items,
                    list=latest_items,
                    count=len(latest_items),
                    summary=True,
                )
            return self.ok(payload)

        if path == "/api/heartbeat":
            return self.ok(u.heartbeat.status() if u.heartbeat else {"running": False})
        if path == "/api/face/status":
            return self.ok(u.native.face.status_hint())
        if path == "/api/misc/online":
            return self.ok(R(app.misc.update_online()))

        # generic catalog peek
        if path == "/api/actions":
            if not LAB_ENABLED:
                return self.ok({"ok": False, "error": "lab endpoint disabled"}, 404)
            cat = q("cat") or None
            acts = app.list_actions(cat)
            return self.ok({"ok": True, "count": len(acts), "actions": acts[:500]})

        self.ok({"ok": False, "error": "not found", "path": path}, 404)

    def do_POST(self) -> None:  # noqa: N802
        assert STORE is not None
        path = urlparse(self.path).path
        if path.startswith("/api/") and not self._check_api_origin():
            return
        if path in {"/api/call", "/api/call-redis", "/api/face/manual"} and not LAB_ENABLED:
            return self.ok({"ok": False, "error": "lab endpoint disabled"}, 404)
        flash_upload: Optional[F.UploadPart] = None
        product_uploads: list[F.UploadPart] = []
        chat_image_upload: Optional[F.UploadPart] = None
        chat_media_upload: Optional[F.UploadPart] = None
        try:
            evidence = path in social_report.PATHS and str(
                self.headers.get("Content-Type") or ""
            ).lower().startswith("multipart/form-data")
            if path in profile_showcase.UPLOADS or path == moment_publish.PATH or evidence:
                data, product_uploads = self.product_multipart_body(path)
            elif path == "/api/im/flash/send":
                data, flash_upload = self.flash_multipart_body()
            elif path == "/api/im/image/send":
                data, chat_image_upload = self.chat_image_multipart_body()
            elif path == "/api/im/media/send":
                data, chat_media_upload = self.chat_media_multipart_body()
            else:
                data = self.body()
        except RequestBodyError as e:
            return self.ok({"ok": False, "error": e.message}, e.status)
        sid = self.sid()

        # ---- auth ----
        if path == "/api/auth/login":
            phone = str(data.get("phone") or "").strip()
            password = str(data.get("password") or "")
            mode = str(data.get("mode") or "password").strip().lower()
            if mode != "password":
                return self.ok({"ok": False, "error": "不支持的登录方式"}, 400)
            if not phone:
                return self.ok({"ok": False, "error": "请输入手机号"}, 400)
            if not self._allow_sensitive_action(
                "login", phone, limit=8, window_sec=300.0
            ):
                return
            try:
                if not password:
                    return self.ok({"ok": False, "error": "请输入密码"}, 400)
                budget = getattr(self, "_request_budget_config", None) or {}
                user = STORE.login_password(
                    None, phone, password, label=str(data.get("label") or ""),
                    deadline=budget.get("password_login_deadline"),
                )
            except ProviderUnavailable as e:
                return self.ok(*_login_service_error(e.upstream_status))
            except ProviderAuthenticationRejected as e:
                if 300 <= e.upstream_status < 400 or e.upstream_status == 408:
                    return self.ok(*_login_service_error(e.upstream_status, interrupted=True))
                if e.upstream_status == 429:
                    return self.ok(*_login_service_error(e.upstream_status))
                return self.ok(
                    {
                        "ok": False,
                        "code": "UPSTREAM_AUTH_REJECTED",
                        "error": _safe_error(e, "账号或密码验证失败"),
                        "retryable": False,
                    },
                    401,
                )
            except ProviderUpstreamInterrupted:
                return self.ok(*_login_service_error(-1, interrupted=True))
            except Exception as e:
                return self.ok({"ok": False, "error": _safe_error(e, "登录失败")}, 400)
            # Login response latency must depend only on authentication and
            # durable session persistence.  Home/profile/IM data is loaded by
            # the product routes after the browser enters the application.
            if sid and sid != user.web_sid and not getattr(self, "_defer_session_rotation", False):
                STORE.drop(sid)
            return self.ok({"ok": True, **user.public()}, set_cookie=user.web_sid)

        if path == "/api/auth/logout":
            if sid:
                user = STORE.get(sid)
                if user:
                    persisted_uid = user.app.session.uid
                    remote_ok = False
                    try:
                        with user.lock:
                            remote = user.app.auth.logout()
                            remote_ok = bool(getattr(remote, "ok", False))
                    except Exception:
                        remote_ok = False
                    finally:
                        STORE.drop(
                            sid,
                            delete_persisted=True,
                            persisted_uid=persisted_uid,
                        )
                    return self.ok(
                        {"ok": True, "remote_logout_ok": remote_ok}, clear_cookie=True
                    )
            return self.ok({"ok": True, "remote_logout_ok": False}, clear_cookie=True)

        if path in sms_auth.SMS_ROUTES:
            error = sms_auth.input_error(path, data)
            if error:
                return self.ok({"ok": False, "error": error}, 400)

        if path == "/api/auth/sms-send":
            phone = str(data.get("phone") or "").strip()
            if not self._allow_sensitive_action(
                "sms-send", phone, limit=3, window_sec=300.0
            ):
                return
            try:
                result = STORE.send_sms(phone)
            except httpx.TransportError:
                return self.ok(*sms_auth.pending_sms())
            except Exception:
                return self.ok({"ok": False, "error": "短信服务暂不可用，请稍后再试"}, 503)
            return self.ok(*sms_auth.send_response(result))

        if path == "/api/auth/sms-login":
            phone = str(data.get("phone") or "").strip()
            code = str(data.get("code") or "").strip()
            if not self._allow_sensitive_action(
                "sms-login", phone, limit=8, window_sec=300.0
            ):
                return
            # The old browser session must never contribute a UID, provider
            # token or credentials to a new verified-phone exchange.
            user = None
            authenticated = False
            try:
                user = STORE.create(label=phone)
                with user.lock:
                    user.app.set_device(seed=phone)
                    r = user.app.auth.sms_login(phone, code)
                    upstream_status = int(getattr(r, "status", 0) or 0)
                    if not r.ok or upstream_status != 200 or not user.app.session.logged_in:
                        if (upstream_status < 0 or upstream_status in (408, 429)
                                or 300 <= upstream_status < 400 or upstream_status >= 500
                                or (r.ok and not user.app.session.logged_in)):
                            return self.ok(*_login_service_error(upstream_status, interrupted=upstream_status == 408))
                        return self.ok(
                            {"ok": False, "code": "UPSTREAM_AUTH_REJECTED",
                             "error": "短信登录验证失败，请核对手机号和验证码", "retryable": False},
                            401,
                        )
                    user.app.session.password = ""
                    STORE.rotate_sid(user)
                    user.persist()
                    if STORE.auto_heartbeat:
                        user.start_heartbeat(STORE.heartbeat_interval)
                public = user.public()
                authenticated = True
                if sid and sid != user.web_sid and not getattr(self, "_defer_session_rotation", False):
                    STORE.drop(sid)
                return self.ok({"ok": True, **public}, set_cookie=user.web_sid)
            except httpx.TransportError:
                return self.ok(*_login_service_error(-1, interrupted=True))
            except Exception:
                return self.ok(*_login_service_error(-1))
            finally:
                if user is not None and not authenticated:
                    STORE.drop(user.web_sid)

        u = self.user(sid)
        if not u:
            return
        app = u.app

        # Compare only normalized business values, never arbitrary extra fields.
        # The short guard is supplemental to the durable account reservation.
        if path in FINANCIAL_PATHS:
            try:
                values = withdrawal.normalize(data)
            except ValueError as exc:
                return self.ok({"ok": False, "outcome": "not_submitted", "error": str(exc)}, 400)
            journal = _wallet_journal(self, app)
            if withdrawal.blocked(journal):
                return self.ok(*withdrawal.unknown())
            if not _mutation_allowed(str(app.session.uid), path, values):
                message = "检测到短时间内的重复提交，请先确认上一次结果"
                return self.ok({"ok": False, "code": "DUPLICATE_REQUEST", "outcome": "duplicate",
                                "retryable": False, "message": message, "error": message}, 409)
            request_id = getattr(self, "headers", {}).get("X-XBLY-Withdrawal-Id", "")
            return self.ok(*withdrawal.submit(app, journal, values, request_id))

        try:
            # heartbeat
            if path == "/api/heartbeat/start":
                interval = float(data.get("interval_sec") or STORE.heartbeat_interval)
                interval = max(15.0, min(300.0, interval))
                return self.ok(
                    {
                        "ok": True,
                        **u.start_heartbeat(interval),
                    }
                )
            if path == "/api/heartbeat/stop":
                u.stop_heartbeat()
                return self.ok({"ok": True, "running": False})
            if path == "/api/heartbeat/once":
                coordinator = getattr(
                    self,
                    "_request_presence_coordinator",
                    None,
                )
                if coordinator is not None:
                    budget_config = dict(
                        getattr(self, "_request_budget_config", None) or {}
                    )
                    timeout = float(
                        budget_config.get("presence_timeout_seconds") or 0
                    )

                    def heartbeat_once() -> Any:
                        deadline = RequestDeadline(timeout) if timeout > 0 else None
                        return _dependency_call(
                            u.heartbeat_once,
                            provider="beibeiwu",
                            domain="presence",
                            breakers=getattr(
                                self,
                                "_request_dependency_breakers",
                                None,
                            ),
                            timeout=timeout or None,
                            deadline=deadline,
                            request_id=str(
                                getattr(self, "_request_id", "") or ""
                            ),
                        )

                    accepted = coordinator.submit(
                        str(app.session.uid or sid or ""),
                        "heartbeat",
                        heartbeat_once,
                    )
                    if not accepted:
                        return self.ok(
                            {
                                "ok": False,
                                "code": "PRESENCE_QUEUE_UNAVAILABLE",
                                "error": "在线状态更新暂时繁忙",
                                "retryable": True,
                                "retry_after": 2,
                            },
                            503,
                            extra_headers={"Retry-After": "2"},
                        )
                    return self.ok(
                        {
                            "ok": True,
                            "accepted": True,
                            "queued": True,
                            "operation": "heartbeat",
                        },
                        202,
                    )
                return self.ok(u.heartbeat_once())

            if path == "/api/call":
                if not LAB_ENABLED:
                    return self.ok({"ok": False, "error": "lab endpoint disabled"}, 404)
                action = str(data.get("action") or "")
                params = data.get("params") if isinstance(data.get("params"), dict) else {}
                if not action:
                    return self.ok({"ok": False, "error": "action required"}, 400)
                return self.ok(R(app.call(action, **params), lab=True))

            if path == "/api/call-redis":
                if not LAB_ENABLED:
                    return self.ok({"ok": False, "error": "lab endpoint disabled"}, 404)
                action = str(data.get("action") or "")
                params = data.get("params") if isinstance(data.get("params"), dict) else {}
                return self.ok(R(app.call_redis(action, **params), lab=True))

            # social writes
            if path == "/api/social/follow":
                return self.ok(
                    R(
                        app.social.follow(
                            str(data.get("uid") or data.get("you") or ""),
                            quietly=str(data.get("quietly_follow") or data.get("quietly") or "1"),
                        )
                    )
                )
            if path == "/api/social/unfollow":
                return self.ok(R(app.social.unfollow(str(data.get("uid") or data.get("you") or ""))))
            if path == "/api/social/add-friend":
                current_uid = str(app.session.uid or "").strip()
                target_uid = str(data.get("uid") or data.get("target_uid") or "").strip()
                leave_word = str(
                    data.get("leave_word")
                    or data.get("yourwords")
                    or data.get("message")
                    or ""
                ).strip()
                if not target_uid or len(target_uid) > 128:
                    return self.ok({"ok": False, "error": "缺少有效的目标用户 UID"}, 400)
                if target_uid == current_uid:
                    return self.ok({"ok": False, "error": "不能申请添加自己为好友"}, 400)
                if len(leave_word) > 100:
                    return self.ok({"ok": False, "error": "好友申请留言不能超过 100 个字符"}, 400)
                if not self._allow_sensitive_action(
                    "friend-request",
                    current_uid or self.sid() or "-",
                    limit=10,
                    window_sec=60.0,
                ):
                    return
                return self.ok(
                    _friend_mutation(
                        app.social.add_friend(
                            target_uid,
                            leave_word or "你好，想和你成为好友",
                        ),
                        empty_ok=True,
                    )
                )
            if path in {"/api/social/agree-friend", "/api/social/reject-friend"}:
                payload, status = _decide_friend_request(
                    app, data, reject=path == "/api/social/reject-friend"
                )
                return self.ok(payload, status)
            if path == "/api/social/delete-friend":
                return self.ok(_friend_mutation(app.social.delete_friend(**_params(data))))
            if path == "/api/social/visit":
                target_uid = str(data.get("uid") or data.get("yourid") or "").strip()
                if not target_uid:
                    return self.ok({"ok": False, "error": "缺少对方 UID"}, 400)
                result = app.social.record_profile_view(target_uid)
                payload = R(result)
                if result.status == 200 and result.kind == "empty" and result.code == "EMPTY_RESPONSE":
                    # A later authoritative visitor page, not a blind retry, proves the visit.
                    payload.update(ok=False, outcome="unknown", retryable=False, message="访问记录待确认")
                return self.ok(payload)

            # Keep both the conversation unread counter and TUIKit's explicit
            # per-message read receipts in sync. The latter is required for the
            # sender's "已读/未读" indicator and is not covered by
            # openim/admin_set_msg_read.
            if path == "/api/im/read":
                raw_peers = data.get("peers")
                if isinstance(raw_peers, list):
                    peer_uids = list(
                        dict.fromkeys(
                            str(peer or "").strip()
                            for peer in raw_peers[:100]
                            if str(peer or "").strip()
                        )
                    )
                else:
                    peer_uid = str(
                        data.get("peer") or data.get("uid") or data.get("to") or ""
                    ).strip()
                    peer_uids = [peer_uid] if peer_uid else []
                account_uid = str(app.session.uid or "").strip()
                if not peer_uids or not account_uid:
                    return self.ok({"ok": False, "error": "缺少聊天对象 UID"}, 400)
                capabilities = Handler.web_user_capabilities(self, u)
                for peer_uid in peer_uids:
                    if not Handler.can_view_message_peer(self, u, peer_uid):
                        return Handler.deny_private_message(self, capabilities)
                Handler.acquire_peer_request_gate(self, u, peer_uids)
                supplied_read_sequences = read_sequences_for_peers(data, peer_uids)
                latest = getattr(u, "jd_latest_peer_sequences", None)
                supports_jd = callable(getattr(getattr(u.native, "jd_chat", None), "mark_conversation_read", None))
                for peer_uid in peer_uids:
                    seen = supplied_read_sequences.get(peer_uid, 0)
                    cached = provider_sequence(latest.get(peer_uid)) if isinstance(latest, Mapping) else 0
                    # The provider clears the whole peer, not a specific
                    # sequence. Reject a known-stale snapshot before writing
                    # either the local marker or a remote receipt.
                    if supports_jd and 0 < seen < cached:
                        return self.ok(
                            {
                                "ok": False, "code": "IM_READ_SNAPSHOT_STALE",
                                "error": "会话已有新消息，请同步记录后再标为已读",
                                "retryable": True,
                                # This is a lower bound for reloading history,
                                # never permission to acknowledge unseen rows.
                                **({"latest_sequence": str(cached)} if len(peer_uids) == 1 else {}),
                            },
                            409,
                        )
                supplied_receipts = data.get("receipt_messages")
                receipt_messages = (
                    [
                        dict(item)
                        for item in supplied_receipts[:300]
                        if isinstance(item, Mapping)
                    ]
                    if len(peer_uids) == 1 and isinstance(supplied_receipts, list)
                    else []
                )
                local_read_peers: List[str] = []
                local_read_counts: Dict[str, int] = {}
                local_only_mode = (
                    str(getattr(u, "authentication_source", "") or "")
                    == "local"
                )
                local_read_marker = getattr(
                    self, "_request_local_read_marker", None
                )
                if local_only_mode and not callable(local_read_marker):
                    return self.ok(
                        {
                            "ok": False,
                            "code": "LOCAL_READ_SERVICE_UNAVAILABLE",
                            "error": "Web 本地已读服务未就绪",
                            "retryable": True,
                        },
                        503,
                    )
                if callable(local_read_marker):
                    try:
                        for peer_uid in peer_uids:
                            local_count = local_read_marker(peer_uid)
                            if local_count is None:
                                continue
                            local_read_peers.append(peer_uid)
                            local_read_counts[peer_uid] = max(
                                0, int(local_count or 0)
                            )
                    except Exception:
                        return self.ok(
                            {
                                "ok": False,
                                "code": "LOCAL_READ_SERVICE_UNAVAILABLE",
                                "error": "Web 本地已读状态暂时无法保存",
                                "retryable": True,
                            },
                            503,
                        )
                local_unavailable_peers = [
                    peer_uid
                    for peer_uid in peer_uids
                    if peer_uid not in local_read_peers
                ]
                if local_only_mode and local_unavailable_peers:
                    # A Web-local session must never fall through to the TIM
                    # compatibility client.  The peer may only have a legacy
                    # archive and therefore has no canonical unread state to
                    # mutate locally.
                    return self.ok(
                        {
                            "ok": False,
                            "code": "PEER_NOT_MIGRATED",
                            "error": "部分聊天对象尚未完成 Web 消息迁移",
                            "retryable": False,
                            "read_peers": local_read_peers,
                            "failed_peers": local_unavailable_peers,
                            "local_read_peers": local_read_peers,
                            "local_read_counts": local_read_counts,
                            "compatibility_sync_skipped_peers": peer_uids,
                        },
                        409,
                    )
                read_peers: List[str] = []
                conversation_read_peers: List[str] = []
                receipt_synced_peers: List[str] = []
                failed_peers: List[str] = []
                conversation_failed_peers: List[str] = []
                receipt_failed_peers: List[str] = []
                receipt_counts: Dict[str, int] = {}
                skipped_compatibility_peers = (
                    list(local_read_peers) if local_only_mode else []
                )
                remote_read_peers = [
                    peer_uid
                    for peer_uid in peer_uids
                    if peer_uid not in skipped_compatibility_peers
                ]

                # JD owns the unread counters returned by the current
                # conversation endpoint.  TIM read reports are compatibility
                # work and cannot clear JD's authoritative badge.
                jd_read_peers: List[str] = []
                jd_receipt_peers: List[str] = []
                jd_chat = getattr(u.native, "jd_chat", None)
                jd_read_one = getattr(jd_chat, "mark_conversation_read", None)
                jd_read_all = getattr(jd_chat, "mark_all_conversations_read", None)
                jd_send_receipts = getattr(jd_chat, "send_read_receipt_ws", None)
                if remote_read_peers and callable(jd_read_one):
                    budget_config = dict(getattr(self, "_request_budget_config", None) or {})
                    jd_timeout = max(0.5, min(5.0, float(
                        budget_config.get("provider_timeout_seconds") or 4.0
                    )))
                    breakers = getattr(self, "_request_dependency_breakers", None)
                    request_id = str(getattr(self, "_request_id", "") or "")

                    def mark_jd_peer(peer_uid: str) -> Tuple[str, bool]:
                        try:
                            outcome = _jd_dependency_call(
                                jd_read_one,
                                peer_id=peer_uid,
                                provider="jd-chat",
                                domain="im-read-receipt",
                                breakers=breakers,
                                timeout=jd_timeout,
                                request_id=request_id,
                            )
                            return peer_uid, jd_messages.result_ok(outcome)
                        except Exception:
                            return peer_uid, False

                    if data.get("all") is True and callable(jd_read_all):
                        try:
                            all_result = _jd_dependency_call(
                                jd_read_all,
                                provider="jd-chat",
                                domain="im-read-receipt",
                                breakers=breakers,
                                timeout=jd_timeout,
                                request_id=request_id,
                            )
                            jd_results = [
                                (peer_uid, jd_messages.result_ok(all_result))
                                for peer_uid in remote_read_peers
                            ]
                        except Exception:
                            jd_results = [(peer_uid, False) for peer_uid in remote_read_peers]
                    elif len(remote_read_peers) == 1:
                        jd_results = [mark_jd_peer(remote_read_peers[0])]
                    else:
                        with ThreadPoolExecutor(max_workers=min(5, len(remote_read_peers))) as executor:
                            jd_results = measured_pool_map(executor, mark_jd_peer, remote_read_peers)
                    jd_read_peers = [peer_uid for peer_uid, ok in jd_results if ok]
                    jd_failed_peers = [peer_uid for peer_uid, ok in jd_results if not ok]
                    # Never expose an in-flight read to a concurrent refresh.
                    # Rolling it back on failure could also erase a newer receipt.
                    _remember_jd_reads(u, {
                        peer: supplied_read_sequences[peer]
                        for peer in jd_read_peers if peer in supplied_read_sequences
                    })
                    if jd_failed_peers:
                        return self.ok(
                            {
                                "ok": False,
                                "code": "JD_READ_REPORT_FAILED",
                                "error": "消息未读状态暂时无法同步",
                                "retryable": True,
                                "read_peers": list(dict.fromkeys(local_read_peers + jd_read_peers)),
                                "failed_peers": jd_failed_peers,
                                "jd_read_peers": jd_read_peers,
                                "local_read_peers": local_read_peers,
                                "local_read_counts": local_read_counts,
                            },
                            502,
                        )
                    if jd_read_peers and callable(jd_send_receipts):
                        try:
                            receipt_outcome = jd_send_receipts(
                                account_uid,
                                jd_read_peers,
                                timeout=min(jd_timeout, 2.5),
                            )
                            if jd_messages.result_ok(receipt_outcome):
                                receipt_data = jd_messages.result_data(receipt_outcome)
                                sent_list = (
                                    receipt_data.get("sent_peers")
                                    if isinstance(receipt_data, Mapping)
                                    else None
                                )
                                jd_receipt_peers = (
                                    [str(p) for p in sent_list if str(p).strip()]
                                    if isinstance(sent_list, list)
                                    else list(jd_read_peers)
                                )
                        except Exception:
                            jd_receipt_peers = []

                # A JD-only read has no TIM message to acknowledge. Replaying a
                # compatibility write hours later after a TIM suspension could
                # mark newer, unseen legacy messages as read. The hint alone is
                # never a receipt: require the authorized JD operation to have
                # succeeded for every peer and keep explicit TIM receipts.
                if (
                    data.get("read_provider") == "jd-chat" and not supplied_receipts
                    and jd_read_peers and set(jd_read_peers) == set(remote_read_peers)
                ):
                    confirmed = list(dict.fromkeys(local_read_peers + jd_read_peers))
                    return self.ok({
                        "ok": True, "read": True, "read_peers": confirmed, "count": len(confirmed),
                        "local_read_peers": local_read_peers, "local_read_counts": local_read_counts,
                        "jd_read_peers": jd_read_peers, "jd_receipt_peers": jd_receipt_peers,
                        "compatibility_sync": "not_required",
                        "compatibility_sync_skipped_peers": confirmed,
                    })

                read_sync_enqueuer = getattr(
                    self,
                    "_request_read_sync_enqueuer",
                    None,
                )
                if callable(read_sync_enqueuer) and remote_read_peers:
                    try:
                        queued = read_sync_enqueuer(
                            account_uid=account_uid,
                            peers=remote_read_peers,
                            receipt_messages=receipt_messages,
                        )
                    except Exception:
                        if set(remote_read_peers).issubset(set(local_read_peers + jd_read_peers)):
                            return self.ok(
                                {
                                    "ok": True,
                                    "read": True,
                                    "read_peers": list(dict.fromkeys(local_read_peers + jd_read_peers)),
                                    "count": len(set(local_read_peers + jd_read_peers)),
                                    "local_read_peers": local_read_peers,
                                    "local_read_counts": local_read_counts,
                                    "jd_read_peers": jd_read_peers,
                                    "jd_receipt_peers": jd_receipt_peers,
                                    "compatibility_sync": "failed",
                                    "compatibility_sync_skipped_peers": skipped_compatibility_peers,
                                }
                            )
                        return self.ok(
                            {
                                "ok": False,
                                "code": "IM_READ_QUEUE_UNAVAILABLE",
                                "error": "消息已读同步队列暂时不可用",
                                "retryable": True,
                                "retry_after": 2,
                                "read_peers": local_read_peers,
                                "failed_peers": remote_read_peers,
                                "local_read_peers": local_read_peers,
                                "local_read_counts": local_read_counts,
                            },
                            503,
                            extra_headers={"Retry-After": "2"},
                        )
                    if not isinstance(queued, Mapping) or queued.get("durable") is not True:
                        if set(remote_read_peers).issubset(set(local_read_peers + jd_read_peers)):
                            return self.ok(
                                {
                                    "ok": True,
                                    "read": True,
                                    "read_peers": list(dict.fromkeys(local_read_peers + jd_read_peers)),
                                    "count": len(set(local_read_peers + jd_read_peers)),
                                    "local_read_peers": local_read_peers,
                                    "local_read_counts": local_read_counts,
                                    "jd_read_peers": jd_read_peers,
                                    "jd_receipt_peers": jd_receipt_peers,
                                    "compatibility_sync": "failed",
                                }
                            )
                        return self.ok(
                            {
                                "ok": False,
                                "code": "IM_READ_QUEUE_UNAVAILABLE",
                                "error": "消息已读同步暂时不可用",
                                "retryable": True,
                                "retry_after": 2,
                                "read_peers": local_read_peers,
                                "failed_peers": remote_read_peers,
                                "local_read_peers": local_read_peers,
                                "local_read_counts": local_read_counts,
                            },
                            503,
                            extra_headers={"Retry-After": "2"},
                        )
                    queued_peers = list(
                        dict.fromkeys(
                            str(peer or "").strip()
                            for peer in (
                                queued.get("accepted_peers", remote_read_peers)
                                if isinstance(queued, Mapping)
                                else remote_read_peers
                            )
                            if str(peer or "").strip()
                        )
                    )
                    accepted_peers = list(
                        dict.fromkeys(local_read_peers + queued_peers)
                    )
                    return self.ok(
                        {
                            "ok": True,
                            "read": True,
                            "accepted": True,
                            "queued": True,
                            "durable": bool(
                                queued.get("durable", True)
                                if isinstance(queued, Mapping)
                                else True
                            ),
                            "read_peers": list(dict.fromkeys(local_read_peers + jd_read_peers)),
                            "accepted_peers": accepted_peers,
                            "queued_peers": queued_peers,
                            "count": len(accepted_peers),
                            "local_read_peers": local_read_peers,
                            "local_read_counts": local_read_counts,
                            "jd_read_peers": jd_read_peers,
                            "jd_receipt_peers": jd_receipt_peers,
                            "compatibility_sync": "queued",
                            "compatibility_sync_skipped_peers": skipped_compatibility_peers,
                        },
                        202,
                    )

                def mark_peer_read(peer_uid: str) -> Tuple[str, Any, Any]:
                    conversation_result = u.native.tim_rest.mark_c2c_read(
                        account_uid,
                        peer_uid,
                    )
                    receipt_result = u.native.tim_rest.sync_c2c_message_read_receipts(
                        account_uid,
                        peer_uid,
                        messages=receipt_messages if len(peer_uids) == 1 and receipt_messages else None,
                    )
                    return peer_uid, conversation_result, receipt_result

                if len(remote_read_peers) == 1:
                    read_results = [mark_peer_read(remote_read_peers[0])]
                elif not remote_read_peers:
                    read_results = []
                else:
                    with ThreadPoolExecutor(
                        max_workers=min(5, len(remote_read_peers))
                    ) as executor:
                        read_results = measured_pool_map(executor, mark_peer_read, remote_read_peers)
                read_peers.extend(skipped_compatibility_peers)
                for peer_uid, conversation_result, receipt_result in read_results:
                    conversation_ok = bool(getattr(conversation_result, "ok", False))
                    receipt_ok = bool(getattr(receipt_result, "ok", False))
                    if conversation_ok:
                        conversation_read_peers.append(peer_uid)
                    else:
                        conversation_failed_peers.append(peer_uid)
                    if receipt_ok:
                        receipt_synced_peers.append(peer_uid)
                    else:
                        receipt_failed_peers.append(peer_uid)
                    receipt_data = getattr(receipt_result, "data", None)
                    receipt_data = receipt_data if isinstance(receipt_data, Mapping) else {}
                    try:
                        receipt_counts[peer_uid] = max(
                            0,
                            int(receipt_data.get("receipt_count") or 0),
                        )
                    except (TypeError, ValueError, OverflowError):
                        receipt_counts[peer_uid] = 0
                    if (
                        conversation_ok and receipt_ok
                    ) or peer_uid in local_read_peers:
                        read_peers.append(peer_uid)
                    else:
                        failed_peers.append(peer_uid)
                if failed_peers:
                    return self.ok(
                        {
                            "ok": False,
                            "code": "IM_READ_REPORT_FAILED",
                            "error": "消息已读状态暂时无法同步",
                            "read_peers": read_peers,
                            "failed_peers": failed_peers,
                            "conversation_read_peers": conversation_read_peers,
                            "conversation_failed_peers": conversation_failed_peers,
                            "receipt_synced_peers": receipt_synced_peers,
                            "receipt_failed_peers": receipt_failed_peers,
                            "local_read_peers": local_read_peers,
                            "local_read_counts": local_read_counts,
                            "compatibility_sync_skipped_peers": skipped_compatibility_peers,
                            "receipt_counts": receipt_counts,
                            "receipt_count": sum(receipt_counts.values()),
                        },
                        502,
                    )
                return self.ok(
                    {
                        "ok": True,
                        "read": True,
                        "read_peers": read_peers,
                        "count": len(read_peers),
                        "conversation_read_peers": conversation_read_peers,
                        "local_read_peers": local_read_peers,
                        "local_read_counts": local_read_counts,
                        "compatibility_sync_skipped_peers": skipped_compatibility_peers,
                        "receipt_synced_peers": receipt_synced_peers,
                        "receipt_counts": receipt_counts,
                        "receipt_count": sum(receipt_counts.values()),
                    }
                )

            if path == "/api/im/conversations/dismiss":
                account_uid = str(app.session.uid or "").strip()
                if not account_uid:
                    return self.ok({"ok": False, "error": "当前会话无 uid"}, 400)
                restore_mode = bool(data.get("restore"))
                supplied_entries: Dict[str, Dict[str, Any]] = {}
                raw_items = data.get("items")
                if isinstance(raw_items, list):
                    for entry in raw_items[:100]:
                        if not isinstance(entry, Mapping):
                            continue
                        p_uid = str(
                            entry.get("peer")
                            or entry.get("peer_id")
                            or entry.get("uid")
                            or ""
                        ).strip()
                        if (
                            not p_uid
                            or len(p_uid) > 128
                            or p_uid == account_uid
                            or any(ord(ch) < 33 for ch in p_uid)
                        ):
                            continue
                        supplied_entries[p_uid] = {
                            "timestamp": entry.get("timestamp"),
                            "sequence": provider_sequence(entry.get("sequence")),
                            "message_id": str(entry.get("message_id") or "").strip()[:256],
                        }
                raw_peers = data.get("peers")
                if isinstance(raw_peers, list):
                    for raw_peer in raw_peers[:100]:
                        p_uid = str(raw_peer or "").strip()
                        if (
                            not p_uid
                            or len(p_uid) > 128
                            or p_uid == account_uid
                            or any(ord(ch) < 33 for ch in p_uid)
                        ):
                            continue
                        supplied_entries.setdefault(
                            p_uid,
                            {
                                "timestamp": data.get("timestamp"),
                                "sequence": provider_sequence(data.get("sequence")),
                                "message_id": str(data.get("message_id") or "").strip()[:256],
                            },
                        )
                single_peer = str(
                    data.get("peer") or data.get("uid") or data.get("to") or ""
                ).strip()
                if (
                    single_peer
                    and len(single_peer) <= 128
                    and single_peer != account_uid
                    and not any(ord(ch) < 33 for ch in single_peer)
                ):
                    supplied_entries.setdefault(
                        single_peer,
                        {
                            "timestamp": data.get("timestamp"),
                            "sequence": provider_sequence(data.get("sequence")),
                            "message_id": str(data.get("message_id") or "").strip()[:256],
                        },
                    )
                peer_uids = list(supplied_entries.keys())[:100]
                if not peer_uids:
                    return self.ok({"ok": False, "error": "缺少聊天对象 UID"}, 400)
                Handler.acquire_peer_request_gate(self, u, peer_uids)
                user_lock = getattr(u, "lock", None)
                if restore_mode:
                    if user_lock is not None:
                        with user_lock:
                            dismiss_store = getattr(u, "jd_dismissed_peers", None)
                            if isinstance(dismiss_store, dict):
                                for p_uid in peer_uids:
                                    dismiss_store.pop(p_uid, None)
                    else:
                        dismiss_store = getattr(u, "jd_dismissed_peers", None)
                        if isinstance(dismiss_store, dict):
                            for p_uid in peer_uids:
                                dismiss_store.pop(p_uid, None)
                    return self.ok(
                        {
                            "ok": True,
                            "action": "restore",
                            "restored_peers": peer_uids,
                            "count": len(peer_uids),
                        }
                    )

                now_epoch = time.time()
                resolved_out: Dict[str, Dict[str, Any]] = {}

                def _apply_session_dismiss() -> None:
                    dismiss_store = getattr(u, "jd_dismissed_peers", None)
                    if not isinstance(dismiss_store, dict):
                        dismiss_store = {}
                        setattr(u, "jd_dismissed_peers", dismiss_store)
                    seq_store = getattr(u, "jd_read_sequences", None)
                    if not isinstance(seq_store, dict):
                        seq_store = {}
                        setattr(u, "jd_read_sequences", seq_store)
                    latest_seq_cache = getattr(u, "jd_latest_peer_sequences", None)
                    latest_map = (
                        latest_seq_cache if isinstance(latest_seq_cache, Mapping) else {}
                    )
                    for p_uid in peer_uids:
                        raw_entry = supplied_entries[p_uid]
                        parsed_ts = conversation_time(raw_entry.get("timestamp"))
                        has_ts = parsed_ts > 0
                        eff_ts = parsed_ts if has_ts else now_epoch
                        eff_seq = provider_sequence(raw_entry.get("sequence"))
                        if eff_seq <= 0 and not has_ts:
                            eff_seq = provider_sequence(latest_map.get(p_uid))
                        candidate_wm = {
                            "timestamp": eff_ts,
                            "sequence": eff_seq,
                            "message_id": str(raw_entry.get("message_id") or "").strip()[:256],
                        }
                        merged_wm = merge_dismissed_watermarks(
                            dismiss_store.get(p_uid),
                            candidate_wm,
                        )
                        merged_ts = conversation_time(merged_wm.get("timestamp")) or eff_ts
                        merged_seq = provider_sequence(merged_wm.get("sequence"))
                        merged_mid = str(merged_wm.get("message_id") or "").strip()[:256]
                        stored_wm = {
                            "timestamp": merged_ts,
                            "sequence": merged_seq,
                            "message_id": merged_mid,
                        }
                        dismiss_store[p_uid] = stored_wm
                        if merged_seq > 0:
                            seq_store[p_uid] = max(int(seq_store.get(p_uid) or 0), merged_seq)
                        resolved_out[p_uid] = dict(stored_wm)

                if user_lock is not None:
                    with user_lock:
                        _apply_session_dismiss()
                else:
                    _apply_session_dismiss()
                return self.ok(
                    {
                        "ok": True,
                        "action": "dismiss",
                        "dismissed_peers": peer_uids,
                        "count": len(peer_uids),
                        "dismissed": resolved_out,
                    }
                )

            if path == "/api/im/rest/send":
                message_type = str(
                    data.get("message_type") or data.get("type") or "text"
                ).strip().lower()
                if message_type not in {"", "text", "timtextelem"}:
                    return self.ok(
                        {
                            "ok": False,
                            "code": "MEDIA_REQUIRES_TIM_SDK",
                            "message": "当前仅支持发送文字，请先连接消息服务",
                            "error": "当前仅支持发送文字，请先连接消息服务",
                        },
                        409,
                    )
                to_uid = str(data.get("to") or data.get("peer") or data.get("uid") or "").strip()
                text = str(data.get("text") or data.get("message") or "").strip()
                if not to_uid or not text:
                    return self.ok({"ok": False, "error": "需要对方 UID 与消息内容"}, 400)
                from_uid = str(app.session.uid or "").strip()
                if not from_uid:
                    return self.ok({"ok": False, "error": "当前会话无 uid"}, 400)
                capabilities = Handler.web_user_capabilities(self, u)
                if not Handler.can_message_peer(self, u, to_uid):
                    return Handler.deny_private_message(self, capabilities)
                quote = normalize_message_quote(data.get("quote"))
                client_message_id = str(
                    data.get("client_message_id")
                    or data.get("client_message_key")
                    or data.get("idempotency_key")
                    or ""
                ).strip()
                if not client_message_id:
                    entropy = (
                        f"{from_uid}\x00{to_uid}\x00{text}\x00{time.time_ns()}"
                    ).encode("utf-8")
                    client_message_id = (
                        "legacy-web-" + hashlib.sha256(entropy).hexdigest()[:48]
                    )

                def mirror_text() -> Dict[str, Any]:
                    return R(app.im.history_message_insert(
                        from_id=from_uid, to_id=to_uid, content=text, type="text",
                    ))

                sender = ChatSender(getattr(u, "native", None), from_uid, to_uid, client_message_id)
                reply = sender.send_text(
                    text, quote=quote,
                    local_only=getattr(u, "authentication_source", "") == "local",
                    local_sender=getattr(self, "_request_local_text_sender", None),
                    history_mirror=mirror_text,
                )
                return Handler.finish_chat_send(self, u, sender, reply)

            if path == "/api/im/rest/revoke":
                to_uid = str(data.get("to") or data.get("peer") or data.get("uid") or "").strip()
                canonical_message_id = str(
                    data.get("canonical_message_id") or ""
                ).strip()
                msg_key = str(
                    canonical_message_id
                    or data.get("msg_key")
                    or data.get("MsgKey")
                    or data.get("message_id")
                    or ""
                ).strip()
                from_uid = str(app.session.uid or "").strip()
                if not from_uid:
                    return self.ok({"ok": False, "error": "当前会话无 uid"}, 400)
                if not to_uid or not msg_key:
                    return self.ok({"ok": False, "error": "缺少对方 UID 或消息标识"}, 400)
                if len(to_uid) > 128 or len(msg_key) > 512:
                    return self.ok({"ok": False, "error": "消息标识不合法"}, 400)
                local_revoker = getattr(self, "_request_local_text_revoker", None)
                local_only_mode = (
                    str(getattr(u, "authentication_source", "") or "") == "local"
                )
                local_fallback_reason = ""
                if callable(local_revoker):
                    try:
                        local_outcome = local_revoker(to_uid, msg_key)
                    except Exception:
                        return self.ok(
                            {
                                "ok": False,
                                "code": "LOCAL_MESSAGE_REVOKE_UNAVAILABLE",
                                "error": "Web 本地消息撤回服务暂时不可用，请稍后重试",
                                "retryable": True,
                            },
                            503,
                        )
                    if isinstance(local_outcome, Mapping):
                        if local_outcome.get("handled") is True:
                            return self.ok(
                                dict(local_outcome.get("payload") or {}),
                                int(local_outcome.get("status") or 200),
                            )
                        local_fallback_reason = str(
                            local_outcome.get("reason") or ""
                        ).strip()

                if canonical_message_id:
                    return self.ok(
                        {
                            "ok": False,
                            "code": (
                                "LOCAL_MESSAGE_IDENTITY_NOT_READY"
                                if local_fallback_reason == "sender_not_migrated"
                                else "LOCAL_MESSAGE_NOT_FOUND"
                            ),
                            "error": (
                                "当前账号尚未完成 Web 消息迁移"
                                if local_fallback_reason == "sender_not_migrated"
                                else "Web 本地消息不存在"
                            ),
                            "retryable": False,
                        },
                        409 if local_fallback_reason == "sender_not_migrated" else 404,
                    )
                if local_only_mode:
                    return self.ok(
                        {
                            "ok": False,
                            "code": "LEGACY_MESSAGE_REVOKE_UNAVAILABLE",
                            "error": "当前消息没有 Web 本地记录，且外部消息通道已停用",
                            "retryable": False,
                        },
                        409,
                    )
                jd_chat_revoke = getattr(u.native, "jd_chat", None)
                jd_recall = getattr(jd_chat_revoke, "recall_message", None)
                if callable(jd_recall):
                    budget_cfg = dict(getattr(self, "_request_budget_config", None) or {})
                    jd_rev_timeout = max(1.0, min(5.0, float(budget_cfg.get("provider_timeout_seconds") or 4.0)))
                    jd_rev_res = _jd_dependency_call(
                        jd_recall,
                        msg_key,
                        provider="jd-chat",
                        domain="im-write",
                        breakers=getattr(self, "_request_dependency_breakers", None),
                        timeout=jd_rev_timeout,
                        request_id=str(getattr(self, "_request_id", "") or ""),
                    )
                    if jd_messages.result_ok(jd_rev_res):
                        return self.ok(
                            {
                                "ok": True,
                                "from": from_uid,
                                "to": to_uid,
                                "msg_key": msg_key,
                                "provider": "jd-chat",
                                "source": "jd_chat",
                                "revoked": True,
                                "already_revoked": False,
                                "message": "消息已撤回",
                            }
                        )
                    if _is_tim_rest_suspended() or "-" in msg_key:
                        err_msg = str(getattr(jd_rev_res, "error_info", "") or "消息无法撤回，可能已超过可撤回时间").strip()
                        return self.ok(
                            {
                                "ok": False,
                                "from": from_uid,
                                "to": to_uid,
                                "msg_key": msg_key,
                                "provider": "jd-chat",
                                "error": err_msg,
                            },
                            400 if int(getattr(jd_rev_res, "status_code", 0) or 0) in {400, 403, 404} else 502,
                        )
                result = u.native.tim_rest.revoke_c2c(from_uid, to_uid, msg_key)
                out = result.to_dict()
                out.update({"from": from_uid, "to": to_uid, "msg_key": msg_key})
                if result.ok or int(result.error_code or 0) == 20023:
                    out["ok"] = True
                    out["already_revoked"] = not result.ok
                    out["message"] = "消息已撤回"
                    return self.ok(out)
                if int(result.error_code or 0) == 20022:
                    out["error"] = {
                        "title": "消息无法撤回",
                        "detail": "消息不存在，或已经不在当前应用的漫游存储期内",
                    }
                return self.ok(out, 400)

            if path == "/api/im/flash/send":
                if flash_upload is None:
                    return self.ok({"ok": False, "error": "请选择闪图图片"}, 400)
                if not self._allow_sensitive_action(
                    "flash-send",
                    str(app.session.uid or sid or "-"),
                    limit=12,
                    window_sec=60.0,
                ):
                    return
                uploaded: Optional[Dict[str, Any]] = None
                try:
                    target_id = F.validate_peer(
                        data.get("peer")
                        or data.get("targetId")
                        or data.get("target_id")
                        or data.get("to")
                    )
                    capabilities = Handler.web_user_capabilities(self, u)
                    if not Handler.can_message_peer(self, u, target_id):
                        return Handler.deny_private_message(self, capabilities)
                    uploaded = F.upload_image(app.im, flash_upload.data)
                    try:
                        result = app.im.flash_photo_send(
                            target_id=target_id,
                            photo_url=str(uploaded["path"]),
                        )
                    except Exception as exc:
                        F.delete_image(app.im, str(uploaded["path"]))
                        raise F.FlashPhotoError("闪图发送失败", status=502) from exc
                    payload = R(result, empty_ok=True)
                    if not payload.get("ok"):
                        F.delete_image(app.im, str(uploaded["path"]))
                    payload["target_id"] = target_id
                    unique_id = F.result_value(result, "uniqueid", "uniqueId", "unique_id")
                    if unique_id:
                        payload["uniqueid"] = unique_id
                    if payload.get("ok"):
                        _remember_confirmed_send(u, target_id)
                        payload.update(
                            {
                                "path": uploaded["path"],
                                "url": uploaded["url"],
                                "photo_url": uploaded["url"],
                                "content_type": uploaded["content_type"],
                                "size": uploaded["size"],
                            }
                        )
                        payload["message"] = payload.get("message") or "闪图已发送"
                    return self.ok(payload, 200 if payload.get("ok") else 502)
                except F.FlashPhotoError as exc:
                    return self.ok({
                        "ok": False, "error": exc.message, "delivery_not_sent": uploaded is None,
                    }, exc.status)

            if path == "/api/im/image/send":
                if chat_image_upload is None:
                    return self.ok({"ok": False, "error": "请选择图片"}, 400)
                from_uid = str(app.session.uid or "").strip()
                if not from_uid:
                    return self.ok({"ok": False, "error": "当前会话无 uid"}, 400)
                if not self._allow_sensitive_action(
                    "im-image-send",
                    str(from_uid or sid or "-"),
                    limit=20,
                    window_sec=60.0,
                ):
                    return
                try:
                    to_uid = F.validate_peer(
                        data.get("to")
                        or data.get("peer")
                        or data.get("targetId")
                        or data.get("target_id")
                    )
                    capabilities = Handler.web_user_capabilities(self, u)
                    if not Handler.can_message_peer(self, u, to_uid):
                        return Handler.deny_private_message(self, capabilities)
                    if str(getattr(u, "authentication_source", "") or "") == "local":
                        return self.ok(
                            {
                                "ok": False,
                                "code": "LOCAL_MEDIA_CHANNEL_UNAVAILABLE",
                                "error": "当前登录模式暂不支持直接发送图片",
                                "retryable": False,
                            },
                            409,
                        )
                    prepared = F.prepare_chat_image_upload(chat_image_upload)
                except F.FlashPhotoError as exc:
                    return self.ok({"ok": False, "error": exc.message}, exc.status)

                client_message_id = str(
                    data.get("client_message_id")
                    or data.get("client_message_key")
                    or data.get("idempotency_key")
                    or ""
                ).strip()[:512]
                if not client_message_id:
                    entropy = (
                        f"{from_uid}\x00{to_uid}\x00{prepared.size}\x00{time.time_ns()}"
                    ).encode("utf-8")
                    client_message_id = (
                        "legacy-web-img-" + hashlib.sha256(entropy).hexdigest()[:44]
                    )

                jd_chat = getattr(u.native, "jd_chat", None)
                if jd_chat is None or not callable(getattr(jd_chat, "send_image", None)):
                    return self.ok(
                        {
                            "ok": False,
                            "code": "JD_IMAGE_CHANNEL_UNAVAILABLE",
                            "error": "图片消息通道暂时不可用，请稍后重试",
                            "retryable": True,
                        },
                        503,
                    )

                upload_meta: Optional[Dict[str, Any]] = None
                upload_error_msg = "图片上传失败，请稍后重试"
                upload_status = 502
                uploader = getattr(jd_chat, "upload_single_file", None)
                can_oss_fallback = True
                if callable(uploader):
                    try:
                        up_res = uploader(
                            prepared.data,
                            filename=prepared.filename,
                            content_type=prepared.content_type,
                            directory="chat/images",
                        )
                    except Exception:
                        up_res = None
                    if up_res is not None and jd_messages.result_ok(up_res):
                        up_dict = jd_messages.result_dict(up_res)
                        up_data = up_dict.get("data") if isinstance(up_dict.get("data"), Mapping) else up_dict
                        raw_url = jd_messages.safe_http_url(up_data.get("url"))
                        if raw_url:
                            raw_thumb = (
                                jd_messages.safe_http_url(up_data.get("thumbnailUrl") or up_data.get("thumbnail_url"))
                                or raw_url
                            )
                            raw_versions = up_data.get("versions")
                            clean_versions = (
                                {
                                    str(k): jd_messages.safe_http_url(v)
                                    for k, v in raw_versions.items()
                                    if isinstance(k, str) and jd_messages.safe_http_url(v)
                                }
                                if isinstance(raw_versions, Mapping)
                                else {}
                            )
                            upload_meta = {
                                "id": str(up_data.get("id") or "").strip()[:128],
                                "url": raw_url,
                                "thumbnail_url": raw_thumb,
                                "mime_type": str(up_data.get("mimeType") or prepared.content_type).strip()[:160] or prepared.content_type,
                                "file_name": str(up_data.get("fileName") or prepared.filename).strip()[:255] or prepared.filename,
                                "size": int(up_data.get("size") or prepared.size),
                                "width": int(up_data.get("width") or prepared.width),
                                "height": int(up_data.get("height") or prepared.height),
                                "versions": clean_versions,
                            }
                    elif up_res is not None:
                        try:
                            raw_code = int(
                                (up_res.get("status_code") or up_res.get("status") or 0)
                                if isinstance(up_res, Mapping)
                                else (getattr(up_res, "status_code", 0) or getattr(up_res, "status", 0) or 0)
                            )
                        except (TypeError, ValueError, OverflowError):
                            raw_code = 0
                        raw_err = str(
                            up_res.get("error") or up_res.get("error_info") or ""
                            if isinstance(up_res, Mapping)
                            else getattr(up_res, "error_info", "") or ""
                        ).strip()
                        if 400 <= raw_code < 500 and raw_code not in {408, 429}:
                            can_oss_fallback = False
                            upload_status = raw_code if raw_code in {400, 413, 415, 422} else 400
                            if raw_err:
                                upload_error_msg = _safe_error(raw_err, "图片未通过上传校验")
                            else:
                                upload_error_msg = "图片未通过上传校验"

                if upload_meta is None and can_oss_fallback:
                    try:
                        oss_uploaded = F.upload_chat_image_oss(app.im, prepared)
                        upload_meta = {
                            "id": "",
                            "url": str(oss_uploaded["url"]),
                            "thumbnail_url": str(oss_uploaded.get("thumbnail_url") or oss_uploaded["url"]),
                            "mime_type": str(oss_uploaded.get("content_type") or prepared.content_type),
                            "file_name": str(oss_uploaded.get("fileName") or prepared.filename),
                            "size": int(oss_uploaded.get("size") or prepared.size),
                            "width": int(oss_uploaded.get("width") or prepared.width),
                            "height": int(oss_uploaded.get("height") or prepared.height),
                            "versions": dict(oss_uploaded.get("versions") or {}),
                        }
                    except F.FlashPhotoError as exc:
                        upload_status = exc.status
                        upload_error_msg = exc.message
                    except Exception:
                        upload_status = 502
                        upload_error_msg = "图片上传失败，请稍后重试"

                if upload_meta is None:
                    return self.ok(
                        {
                            "ok": False,
                            "code": "IMAGE_UPLOAD_FAILED",
                            "error": upload_error_msg,
                            "retryable": upload_status >= 500,
                        },
                        upload_status,
                    )

                attachment_id = str(upload_meta.get("id") or "").strip() or str(uuid.uuid4())
                media_payload: Dict[str, Any] = {
                    "url": upload_meta["url"],
                    "original_url": upload_meta["url"],
                    "image_url": upload_meta["url"],
                    "thumbnail": upload_meta["thumbnail_url"],
                    "thumbnail_url": upload_meta["thumbnail_url"],
                    "width": int(upload_meta["width"] or prepared.width),
                    "height": int(upload_meta["height"] or prepared.height),
                    "size": int(upload_meta["size"] or prepared.size),
                    "duration": 0,
                    "mime": upload_meta["mime_type"],
                    "content_type": upload_meta["mime_type"],
                    "name": upload_meta["file_name"],
                    "file_name": upload_meta["file_name"],
                    "jd_attachment_id": attachment_id,
                }
                attachment_wire: Dict[str, Any] = {
                    "id": attachment_id,
                    "url": upload_meta["url"],
                    "thumbnailUrl": upload_meta["thumbnail_url"],
                    "mimeType": upload_meta["mime_type"],
                    "fileName": upload_meta["file_name"],
                    "size": media_payload["size"],
                }
                if media_payload["width"] > 0:
                    attachment_wire["width"] = media_payload["width"]
                if media_payload["height"] > 0:
                    attachment_wire["height"] = media_payload["height"]
                if upload_meta.get("versions"):
                    attachment_wire["versions"] = dict(upload_meta["versions"])

                sender = ChatSender(u.native, from_uid, to_uid, client_message_id)
                reply = sender.send_rich(
                    jd_chat.send_image, label="图片",
                    fields={
                        "kind": "image", "message_type": "image", "native_type": "IMAGE",
                        "object_name": "TIMImageElem", "media": media_payload, "attachments": [attachment_wire],
                    },
                    image_url=upload_meta["url"],
                    thumbnail_url=upload_meta["thumbnail_url"],
                    mime_type=upload_meta["mime_type"],
                    file_name=upload_meta["file_name"],
                    size=media_payload["size"],
                    width=media_payload["width"],
                    height=media_payload["height"],
                    versions=upload_meta.get("versions") or None,
                    attachment_id=attachment_id,
                )
                return Handler.finish_chat_send(self, u, sender, reply)

            if path == "/api/im/media/send":
                if chat_media_upload is None:
                    return self.ok({"ok": False, "error": "请选择要发送的文件"}, 400)
                from_uid = str(app.session.uid or "").strip()
                if not from_uid:
                    return self.ok({"ok": False, "error": "当前会话无 uid"}, 400)
                if not self._allow_sensitive_action(
                    "im-media-send",
                    str(from_uid or sid or "-"),
                    limit=20,
                    window_sec=60.0,
                ):
                    return
                try:
                    to_uid = F.validate_peer(
                        data.get("to")
                        or data.get("peer")
                        or data.get("targetId")
                        or data.get("target_id")
                    )
                except F.FlashPhotoError as exc:
                    return self.ok({"ok": False, "error": exc.message}, exc.status)
                capabilities = Handler.web_user_capabilities(self, u)
                if not Handler.can_message_peer(self, u, to_uid):
                    return Handler.deny_private_message(self, capabilities)
                if str(getattr(u, "authentication_source", "") or "") == "local":
                    return self.ok(
                        {
                            "ok": False,
                            "code": "LOCAL_MEDIA_CHANNEL_UNAVAILABLE",
                            "error": "当前登录模式暂不支持发送富媒体消息",
                            "retryable": False,
                        },
                        409,
                    )
                raw_bytes = bytes(chat_media_upload.data or b"")
                if not raw_bytes:
                    return self.ok({"ok": False, "error": "上传文件内容为空"}, 400)
                raw_mime = str(chat_media_upload.content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
                req_kind = str(data.get("kind") or "").strip().lower()
                if req_kind not in {"audio", "voice", "video", "file"}:
                    if raw_mime.startswith("audio/"):
                        req_kind = "audio"
                    elif raw_mime.startswith("video/"):
                        req_kind = "video"
                    else:
                        req_kind = "file"
                if req_kind == "voice":
                    req_kind = "audio"
                max_allowed = 20 * 1024 * 1024 if req_kind == "audio" else F.MAX_CHAT_MEDIA_BYTES
                if len(raw_bytes) > max_allowed:
                    return self.ok({"ok": False, "error": "文件体积超出发送上限"}, 413)
                jd_type_by_kind = {"audio": "VOICE", "video": "VIDEO", "file": "FILE"}
                dir_by_kind = {"audio": "chat/voice", "video": "chat/videos", "file": "chat/files"}
                obj_by_kind = {"audio": "TIMSoundElem", "video": "TIMVideoFileElem", "file": "TIMFileElem"}
                label_by_kind = {"audio": "语音", "video": "视频", "file": "文件"}
                default_ext = {"audio": ".m4a", "video": ".mp4", "file": ".bin"}[req_kind]
                orig_name = "".join(
                    ch for ch in str(chat_media_upload.filename or f"{req_kind}-{int(time.time())}{default_ext}").replace("\\", "/").rsplit("/", 1)[-1].strip()
                    if ord(ch) >= 32
                )[:200] or f"{req_kind}-{int(time.time())}{default_ext}"
                safe_mime = raw_mime if "/" in raw_mime and not any(ord(c) < 33 for c in raw_mime) else "application/octet-stream"
                try:
                    req_duration = max(0.0, min(3600.0, float(data.get("duration") or 0.0)))
                except (TypeError, ValueError):
                    req_duration = 0.0
                req_width = max(0, min(16384, jd_messages.number(data.get("width"), 0)))
                req_height = max(0, min(16384, jd_messages.number(data.get("height"), 0)))
                client_message_id = str(
                    data.get("client_message_id")
                    or data.get("client_message_key")
                    or data.get("idempotency_key")
                    or ""
                ).strip()[:512]
                if not client_message_id:
                    entropy = f"{from_uid}\x00{to_uid}\x00{len(raw_bytes)}\x00{time.time_ns()}".encode("utf-8")
                    client_message_id = f"legacy-web-{req_kind}-" + hashlib.sha256(entropy).hexdigest()[:40]
                jd_chat = getattr(u.native, "jd_chat", None)
                uploader = getattr(jd_chat, "upload_single_file", None)
                media_sender = getattr(jd_chat, "send_media", None)
                if jd_chat is None or not callable(uploader) or not callable(media_sender):
                    return self.ok(
                        {
                            "ok": False,
                            "code": "JD_MEDIA_CHANNEL_UNAVAILABLE",
                            "error": f"{label_by_kind[req_kind]}消息通道暂时不可用，请稍后重试",
                            "retryable": True,
                        },
                        503,
                    )
                budget_cfg = dict(getattr(self, "_request_budget_config", None) or {})
                up_timeout = max(8.0, float(budget_cfg.get("provider_timeout_seconds") or 0) * 3.0, 20.0)
                up_res = _jd_dependency_call(
                    uploader,
                    raw_bytes,
                    filename=orig_name,
                    content_type=safe_mime,
                    directory=dir_by_kind[req_kind],
                    provider="jd-chat",
                    domain="im-write",
                    breakers=getattr(self, "_request_dependency_breakers", None),
                    timeout=up_timeout,
                    request_id=str(getattr(self, "_request_id", "") or ""),
                )
                if not jd_messages.result_ok(up_res):
                    err_info = str(getattr(up_res, "error_info", "") or f"{label_by_kind[req_kind]}上传失败，请稍后重试").strip()
                    return self.ok({
                        "ok": False, "error": err_info, "retryable": True, "delivery_not_sent": True,
                    }, 502)
                vo_raw = jd_messages.result_data(up_res)
                vo = dict(vo_raw.get("data")) if isinstance(vo_raw, Mapping) and isinstance(vo_raw.get("data"), Mapping) else (dict(vo_raw) if isinstance(vo_raw, Mapping) else {})
                uploaded_url = jd_messages.safe_http_url(vo.get("url"))
                if not uploaded_url:
                    return self.ok({
                        "ok": False, "error": f"{label_by_kind[req_kind]}上传地址无效", "delivery_not_sent": True,
                    }, 502)
                versions_map = vo.get("versions") if isinstance(vo.get("versions"), Mapping) else {}
                thumb_url = jd_messages.safe_http_url(
                    vo.get("thumbnail_url")
                    or vo.get("thumbnailUrl")
                    or (versions_map.get("thumbnail") if isinstance(versions_map, Mapping) else "")
                )
                final_size = int(jd_messages.number(vo.get("size"), 0) or len(raw_bytes))
                try:
                    final_duration = float(vo.get("duration") or req_duration or 0.0)
                except (TypeError, ValueError):
                    final_duration = req_duration
                final_width = int(jd_messages.number(vo.get("width"), 0) or req_width)
                final_height = int(jd_messages.number(vo.get("height"), 0) or req_height)
                final_mime = str(vo.get("mimeType") or vo.get("mime_type") or safe_mime).strip()[:160] or safe_mime
                final_name = str(vo.get("originalName") or vo.get("file_name") or orig_name).strip()[:200] or orig_name
                attachment_id = str(uuid.uuid4())
                media_payload: Dict[str, Any] = {
                    "url": uploaded_url,
                    "thumbnail": thumb_url,
                    "thumbnail_url": thumb_url,
                    "size": final_size,
                    "duration": round(final_duration, 2) if final_duration > 0 else 0,
                    "width": final_width,
                    "height": final_height,
                    "mime": final_mime,
                    "content_type": final_mime,
                    "name": final_name,
                    "file_name": final_name,
                    "jd_attachment_id": attachment_id,
                }
                sender = ChatSender(u.native, from_uid, to_uid, client_message_id)
                reply = sender.send_rich(
                    media_sender, label=label_by_kind[req_kind],
                    fields={
                        "kind": req_kind, "message_type": req_kind, "native_type": jd_type_by_kind[req_kind],
                        "object_name": obj_by_kind[req_kind], "media": media_payload,
                    },
                    media_type=jd_type_by_kind[req_kind],
                    media_url=uploaded_url,
                    thumbnail_url=thumb_url,
                    mime_type=final_mime,
                    file_name=final_name,
                    size=final_size,
                    duration=final_duration,
                    width=final_width,
                    height=final_height,
                    versions=versions_map if isinstance(versions_map, Mapping) else None,
                    attachment_id=attachment_id,
                )
                return Handler.finish_chat_send(self, u, sender, reply)

            if path == "/api/im/sticker/send":
                from_uid = str(app.session.uid or "").strip()
                if not from_uid:
                    return self.ok({"ok": False, "error": "当前会话无 uid"}, 400)
                if not self._allow_sensitive_action(
                    "im-sticker-send",
                    str(from_uid or sid or "-"),
                    limit=30,
                    window_sec=60.0,
                ):
                    return
                try:
                    to_uid = F.validate_peer(
                        data.get("to")
                        or data.get("peer")
                        or data.get("targetId")
                        or data.get("target_id")
                    )
                except F.FlashPhotoError as exc:
                    return self.ok({"ok": False, "error": exc.message}, exc.status)
                capabilities = Handler.web_user_capabilities(self, u)
                if not Handler.can_message_peer(self, u, to_uid):
                    return Handler.deny_private_message(self, capabilities)
                raw_url = str(data.get("url") or data.get("data") or "").strip()
                if raw_url.startswith("/") and not raw_url.startswith("//") and not raw_url.startswith("/static/"):
                    raw_url = "https://oss.banghua.xin" + raw_url
                safe_sticker_url = jd_messages.safe_http_url(raw_url)
                if safe_sticker_url:
                    parsed_st = urlparse(safe_sticker_url)
                    st_host = (parsed_st.hostname or "").lower()
                    if not (st_host.endswith(".banghua.xin") or st_host == "banghua.xin" or st_host.endswith(".aliyuncs.com")):
                        return self.ok({"ok": False, "error": "不支持的表情资源域名"}, 400)
                sticker_name = jd_messages.message_text(data.get("name") or data.get("sticker_name") or "")[:80]
                sticker_id = str(data.get("sticker_id") or data.get("id") or "").strip()[:80]
                if not safe_sticker_url and not sticker_name:
                    return self.ok({"ok": False, "error": "表情包数据不完整"}, 400)
                client_message_id = str(data.get("client_message_id") or "").strip()[:512]
                if not client_message_id:
                    entropy = f"{from_uid}\x00{to_uid}\x00{safe_sticker_url}\x00{time.time_ns()}".encode("utf-8")
                    client_message_id = "legacy-web-stk-" + hashlib.sha256(entropy).hexdigest()[:40]
                jd_chat = getattr(u.native, "jd_chat", None)
                sticker_sender = getattr(jd_chat, "send_sticker", None)
                if jd_chat is None or not callable(sticker_sender):
                    return self.ok({
                        "ok": False, "error": "表情消息通道暂时不可用，请稍后重试",
                        "retryable": True, "delivery_not_sent": True,
                    }, 503)
                sender = ChatSender(u.native, from_uid, to_uid, client_message_id)
                reply = sender.send_rich(
                    sticker_sender, label="表情",
                    fields={
                        "kind": "face", "native_type": "STICKER", "object_name": "TIMFaceElem",
                        "media": {"url": safe_sticker_url, "thumbnail": safe_sticker_url, "data": safe_sticker_url},
                    },
                    sticker_url=safe_sticker_url,
                    sticker_name=sticker_name or "[表情]",
                    sticker_id=sticker_id,
                )
                return Handler.finish_chat_send(self, u, sender, reply)

            if path == "/api/im/flash/get":
                if not self._allow_sensitive_action(
                    "flash-get",
                    str(app.session.uid or sid or "-"),
                    limit=60,
                    window_sec=60.0,
                ):
                    return
                try:
                    unique_id = F.validate_unique_id(
                        data.get("uniqueid") or data.get("uniqueId") or data.get("unique_id")
                    )
                    account_uid = str(app.session.uid or "").strip()
                    if _flash_reveal_backend(
                        "flash_reveal_acknowledged",
                        account_uid,
                        unique_id,
                        default=False,
                    ):
                        expired_message = "闪图已查看、已失效或不存在"
                        return self.ok(
                            {
                                "ok": False,
                                "message": expired_message,
                                "error": expired_message,
                                "uniqueid": unique_id,
                                "photo_status": "acknowledged",
                            },
                            410,
                        )
                    cached_path = str(
                        _flash_reveal_backend(
                            "cached_flash_reveal",
                            account_uid,
                            unique_id,
                            default="",
                        )
                        or ""
                    )
                    cached_photo = F.photo_from_path(cached_path)
                    if cached_photo["url"]:
                        return self.ok(
                            {
                                "ok": True,
                                "uniqueid": unique_id,
                                "path": cached_photo["path"],
                                "url": cached_photo["url"],
                                "photo_url": cached_photo["url"],
                                "photo_status": "0",
                                "message": "闪图已获取",
                                "error": None,
                                "cached": True,
                            }
                        )
                    result = app.im.flash_photo_get(uniqueid=unique_id)
                    payload = R(result)
                    photo_status = F.result_value(
                        result,
                        "photostatus",
                        "photoStatus",
                        "photo_status",
                    )[:100]
                    if photo_status and photo_status != "0":
                        expired_message = "闪图已查看、已失效或不存在"
                        payload.update(
                            {
                                "ok": False,
                                "message": expired_message,
                                "error": expired_message,
                                "uniqueid": unique_id,
                                "photo_status": photo_status,
                            }
                        )
                        return self.ok(payload, 410)
                    photo = F.result_photo(result)
                    payload.update(
                        {
                            "uniqueid": unique_id,
                            "path": photo["path"],
                            "url": photo["url"],
                            "photo_url": photo["url"],
                        }
                    )
                    if photo_status:
                        payload["photo_status"] = photo_status
                    if payload.get("ok") and photo["url"]:
                        remembered = bool(
                            _flash_reveal_backend(
                                "remember_flash_reveal",
                                account_uid,
                                unique_id,
                                photo["path"],
                                default=False,
                            )
                        )
                        if not remembered and _flash_reveal_backend(
                            "flash_reveal_acknowledged",
                            account_uid,
                            unique_id,
                            default=False,
                        ):
                            expired_message = "闪图已查看、已失效或不存在"
                            return self.ok(
                                {
                                    "ok": False,
                                    "message": expired_message,
                                    "error": expired_message,
                                    "uniqueid": unique_id,
                                    "photo_status": "acknowledged",
                                },
                                410,
                            )
                        payload["message"] = "闪图已获取"
                        payload["error"] = None
                        return self.ok(payload)
                    if getattr(result, "status", -1) < 0:
                        payload.update(ok=False, error="闪图服务暂时不可用")
                        return self.ok(payload, 502)
                    payload.update(ok=False, error="闪图已查看、已失效或不存在")
                    return self.ok(payload, 410)
                except F.FlashPhotoError as exc:
                    return self.ok({"ok": False, "error": exc.message}, exc.status)

            if path == "/api/im/flash/ack":
                if not self._allow_sensitive_action(
                    "flash-ack",
                    str(app.session.uid or sid or "-"),
                    limit=120,
                    window_sec=60.0,
                ):
                    return
                try:
                    unique_id = F.validate_unique_id(
                        data.get("uniqueid") or data.get("uniqueId") or data.get("unique_id")
                    )
                    acknowledged = bool(
                        _flash_reveal_backend(
                            "acknowledge_flash_reveal",
                            str(app.session.uid or "").strip(),
                            unique_id,
                            default=False,
                        )
                    )
                    return self.ok(
                        {
                            "ok": True,
                            "uniqueid": unique_id,
                            "acknowledged": acknowledged,
                        }
                    )
                except F.FlashPhotoError as exc:
                    return self.ok({"ok": False, "error": exc.message}, exc.status)

            if path in {"/api/social/blacklist-add", "/api/social/blacklist-del"}:
                return self.ok(*Handler._set_own_message_block(
                    self, u, data, blocked=path == "/api/social/blacklist-add",
                ))
            if path == "/api/moments/view":
                postid = str(
                    data.get("postid") or data.get("post_id") or data.get("id") or ""
                ).strip()
                if (
                    not postid
                    or postid == "0"
                    or not postid.isdigit()
                    or len(postid) > 32
                ):
                    return self.ok({"ok": False, "error": "动态编号无效"}, 400)
                # One visible post, one provider event. Even a stale client
                # asking for assistance cannot trigger a batch or a retry.
                view = app.social.record_post_view(postid)
                payload = R(view, empty_ok=True)
                payload["post_id"] = postid
                if view_declined(getattr(view, "data", None)):
                    payload["counted"] = False
                rewards = getattr(self, "_request_moment_rewards", None)
                if (
                    isinstance(rewards, MomentRewards)
                    and payload["ok"] and payload.get("counted") is not False
                    and Handler.web_user_capabilities(self, u)["moment_view_task"]
                ):
                    # Only the confirmed view is the trigger. A receipt failure
                    # must not turn it into a failed (and replayable) view.
                    try:
                        outcome = rewards.after_view(app, _submit_task)
                        if outcome:
                            payload["moment_reward"] = outcome
                    except Exception:
                        LOGGER.warning("moment reward check unavailable", exc_info=True)
                if data.get("assist_task"):
                    payload["task_assist"] = {
                        "checked": True,
                        "task_found": False,
                        "completed": False,
                        "retryable": False,
                        "state": "single_view_only",
                        "requested_repeat_views": 0,
                        "successful_repeat_views": 0,
                    }
                return self.ok(payload)
            if path == "/api/social/like-post":
                return self.ok(
                    R(
                        app.social.luntan_like(
                            str(data.get("postid") or data.get("post_id") or data.get("id") or "")
                        )
                    )
                )
            if path == "/api/moments/comment":
                text = str(data.get("text") or data.get("comment_text") or "").strip()
                postid = str(data.get("postid") or data.get("post_id") or "").strip()
                post_owner = str(data.get("post_owner") or data.get("author_id") or "").strip()
                if not text or not postid or not post_owner:
                    return self.ok({"ok": False, "error": "评论内容、动态编号和作者编号不能为空"}, 400)
                if len(text) > 500:
                    return self.ok({"ok": False, "error": "评论不能超过 500 字"}, 400)
                return self.ok(
                    R(
                        app.social.send_comment(
                            text,
                            postid,
                            post_owner,
                            main_id=str(data.get("main_id") or "0"),
                            main_owner=str(data.get("main_owner") or "0"),
                            sub_id=str(data.get("sub_id") or "0"),
                            sub_comment=str(data.get("sub_comment") or "0"),
                            author_reply=str(data.get("author_reply") or "0"),
                        ),
                        empty_ok=True,
                    )
                )
            if path == "/api/moments/comment-like":
                comment_id = str(data.get("comment_id") or data.get("id") or "").strip()
                if not comment_id:
                    return self.ok({"ok": False, "error": "缺少评论编号"}, 400)
                return self.ok(
                    R(
                        app.social.comment_like(
                            comment_id,
                            str(data.get("liked") or data.get("ifauthlike") or "0"),
                        ),
                        empty_ok=True,
                    )
                )
            if path == "/api/moments/comment-delete":
                comment_id = str(data.get("comment_id") or data.get("id") or "").strip()
                if not comment_id:
                    return self.ok({"ok": False, "error": "缺少评论编号"}, 400)
                return self.ok(R(app.social.delete_comment(comment_id), empty_ok=True))
            if path == "/api/moments/comment-forbid":
                comment_id = str(data.get("comment_id") or data.get("id") or "").strip()
                if not comment_id:
                    return self.ok({"ok": False, "error": "缺少评论编号"}, 400)
                return self.ok(R(app.social.forbid_comment(comment_id), empty_ok=True))
            if path == "/api/moments/post-delete":
                postid = str(data.get("postid") or data.get("id") or "").strip()
                if not postid:
                    return self.ok({"ok": False, "error": "缺少动态编号"}, 400)
                return self.ok(R(app.social.delete_post(postid), empty_ok=True))
            if path == "/api/moments/post-visibility":
                postid = str(data.get("postid") or data.get("id") or "").strip()
                scope = str(data.get("scope") or data.get("visibility_scope") or "").strip()
                if not postid or scope not in {"公开", "仅好友可见", "好友及粉丝可见", "仅自己可见"}:
                    return self.ok({"ok": False, "error": "动态编号或可见范围无效"}, 400)
                return self.ok(R(app.social.change_post_visibility(postid, scope), empty_ok=True))
            if path == "/api/moments/post-pin":
                postid = str(data.get("postid") or data.get("id") or "").strip()
                if not postid:
                    return self.ok({"ok": False, "error": "缺少动态编号"}, 400)
                return self.ok(R(app.social.toggle_profile_pin(postid), empty_ok=True))
            if path in personal_plan.WRITES:
                return self.ok(*personal_plan.handle(
                    u, path, data=data, clock=getattr(self, "_request_plan_clock", None),
                ))
            if path == moment_publish.PATH:
                return self.ok(*moment_publish.publish(
                    u, data, product_uploads, journal=getattr(self, "_request_write_journal", None),
                ))
            if path == "/api/moments/publish":
                text = str(data.get("text") or data.get("posttext") or "").strip()
                if not text:
                    return self.ok({"ok": False, "error": "动态内容不能为空"}, 400)
                if len(text) > 2000:
                    return self.ok({"ok": False, "error": "动态内容不能超过 2000 字"}, 400)
                scope = str(data.get("visibility_scope") or "公开").strip()
                if scope not in {"公开", "仅好友可见", "好友及粉丝可见", "仅自己可见"}:
                    return self.ok({"ok": False, "error": "可见范围无效"}, 400)
                plate = str(data.get("plate") or "动态").strip()
                if plate not in {"动态", "招募令"}:
                    return self.ok({"ok": False, "error": "动态分类无效"}, 400)
                topic = str(data.get("topic") or "").strip()
                topics = json.dumps([{"topic": topic}], ensure_ascii=False) if topic else ""
                return self.ok(*moment_publish.publish_text(
                    u, text, title=str(data.get("title") or "").strip(), plate=plate,
                    visibility_scope=scope,
                    comment_forbid="1" if _as_bool(data.get("comment_forbid")) else "0",
                    hide_comment="1" if _as_bool(data.get("hide_comment")) else "0",
                    topics=topics,
                ))
            if path in social_report.PATHS:
                return self.ok(*social_report.submit(u, data, product_uploads))

            # APK 162 exposes ExportChatRecord for exporting one C2C
            # conversation.  Keep this as a deliberately narrow semantic
            # wrapper rather than forwarding arbitrary protocol parameters:
            # the browser may select a peer and optional paging/time filters,
            # while identity fields are always bound to the current session.
            if path == "/api/im/export":
                peer = str(
                    data.get("peer")
                    or data.get("uid")
                    or data.get("yourid")
                    or data.get("targetId")
                    or ""
                ).strip()
                if not peer or len(peer) > 128 or any(ord(ch) < 33 for ch in peer):
                    return self.ok({"ok": False, "error": "缺少有效的对方 UID"}, 400)
                if not Handler.can_view_message_peer(self, u, peer):
                    return self.ok({"ok": False, "error": "当前无权查看该会话"}, 403)
                # The web client requests individual pages, not a long-running
                # export job. JD history and its archive have stable message IDs;
                # the older APK CSV endpoint does not cover that transport.
                paged_export = data.get("format") == "csv-page"
                jd_chat = getattr(getattr(u, "native", None), "jd_chat", None)
                if paged_export and callable(getattr(jd_chat, "history", None)):
                    return self.ok({"ok": True, "format": "history", "peer": peer})
                # These names cover the v162 client request while keeping
                # unknown fields out of the upstream call.  Values are capped
                # to prevent oversized export/filter payloads.
                export_params: dict[str, str] = {
                    "to_account": peer,
                    "page": "1",
                    "page_size": "100",
                    "export": "1",
                }
                for key in (
                    "page", "page_size", "export",
                ):
                    value = data.get(key)
                    if value is None:
                        continue
                    text = str(value).strip()
                    if text and len(text) <= 128 and not any(ord(ch) < 32 for ch in text):
                        export_params[key] = text
                try:
                    export_params["page"] = str(max(1, min(int(export_params["page"]), 10000)))
                    export_params["page_size"] = str(max(1, min(int(export_params["page_size"]), 500)))
                    export_params["export"] = "1" if str(export_params["export"]).lower() in {"1", "true", "yes"} else "0"
                except (TypeError, ValueError):
                    return self.ok({"ok": False, "error": "分页参数无效"}, 400)
                try:
                    result = app.im.export_chat_record(**export_params)
                except Exception as exc:
                    return self.ok(
                        {"ok": False, "error": _safe_error(exc, "聊天记录导出失败")},
                        502,
                    )
                # ExportChatRecord returns a UTF-8 CSV body (often prefixed
                # with BOM), not the usual JSON envelope. Neutralize formulas
                # in untrusted message/nickname cells before serving a download.
                if paged_export and getattr(result, "status", None) in (401, 403):
                    return self.ok({"ok": False, "error": "当前无权导出该会话"}, 403)
                if paged_export and getattr(result, "status", None) == 429:
                    return self.ok({"ok": False, "error": "读取过于频繁，请稍后重试"}, 429)
                raw_export = str(getattr(result, "raw", "") or "")
                content_type = str(
                    (getattr(result, "headers", {}) or {}).get("content-type", "")
                ).lower()
                if getattr(result, "ok", False) and raw_export and (
                    "csv" in content_type
                    or str(getattr(result, "kind", "")) == "text"
                    or raw_export.lstrip("\ufeff").startswith(("时间,", '"时间"'))
                ):
                    if paged_export:
                        try:
                            rows = [row for row in _chat_csv_rows(raw_export) if row]
                        except csv.Error:
                            rows = []
                        if not rows or len(rows[0]) < 2 or any(len(row) != len(rows[0]) for row in rows):
                            return self.ok({"ok": False, "error": "聊天记录 CSV 格式无效"}, 502)
                        return self.ok({
                            "ok": True, "format": "csv-page", "peer": peer,
                            "page": int(export_params["page"]),
                            "columns": rows[0], "rows": rows[1:],
                            "has_more": len(rows) - 1 >= int(export_params["page_size"]),
                        })
                    filename_peer = "".join(
                        ch if (ch in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-") else "_"
                        for ch in peer
                    )
                    filename = f"chat_export_{filename_peer}_{int(time.time() * 1000)}.csv"
                    try:
                        body_bytes = _sanitize_chat_csv(raw_export)
                    except csv.Error:
                        return self.ok(
                            {"ok": False, "error": "聊天记录 CSV 格式无效，请稍后重试"},
                            502,
                        )
                    self._send(
                        200,
                        body_bytes,
                        "text/csv; charset=utf-8",
                        extra_headers={
                            "Content-Disposition": f'attachment; filename="{filename}"'
                        },
                    )
                    return
                if paged_export:
                    # A URL or a successful JSON envelope is not a CSV page.
                    # Let the client verify the history instead of following it.
                    if getattr(result, "ok", False):
                        return self.ok({"ok": True, "format": "history", "peer": peer})
                    return self.ok({"ok": False, "error": "聊天记录导出暂时不可用"}, 502)
                payload = R(result)
                if isinstance(payload, Mapping):
                    payload = dict(payload)
                    payload.setdefault("peer", peer)
                    payload.setdefault("format", "csv")
                return self.ok(payload)

            # profile
            if path == "/api/profile/avatar":
                return self.ok(*profile_service.change_portrait(u, product_uploads[0]))
            if path in profile_showcase.UPLOADS:
                return self.ok(*profile_showcase.submit(
                    u, path, data, product_uploads, journal=getattr(self, "_request_write_journal", None),
                ))
            if path in {"/api/profile/album/remove", "/api/profile/intro/remove"}:
                return self.ok(*profile_showcase.remove(u, data, audio=path == "/api/profile/intro/remove"))
            if path == "/api/profile/remarks":
                return self.ok(*contact_remarks.update(u, data))
            if path == "/api/profile/feedback":
                return self.ok(*profile_showcase.feedback(u, data))
            if path == "/api/profile/nick":
                return self.ok(*profile_service.edit(u, {
                    "type": "昵称设置", "value": data.get("name") or data.get("nickname"),
                }))
            if path == "/api/profile/reset":
                return self.ok(*profile_service.edit(u, data))
            if path == "/api/profile/privacy":
                return self.ok(*profile_privacy.update(u, data))

            # match
            if path == "/api/match/voice/bootstrap":
                credentials = _voice_rong_credentials(u)
                if credentials is None:
                    issued = u.native.im.rong_register()
                    token = str(getattr(issued, "token", "") or "").strip()
                    issued_uid = str(getattr(issued, "user_id", "") or app.session.uid or "").strip()
                    if not bool(getattr(issued, "ok", False)) or token in {
                        "",
                        "123",
                        "null",
                        "None",
                    }:
                        return self.ok(
                            {
                                "ok": False,
                                "code": "VOICE_RONG_TOKEN_UNAVAILABLE",
                                "error": "语音服务身份暂时不可用，请稍后重试",
                                "sdk": dict(VOICE_WEB_SDK),
                            },
                            503,
                        )
                    if issued_uid != str(app.session.uid or ""):
                        return self.ok(
                            {
                                "ok": False,
                                "code": "VOICE_RONG_USER_MISMATCH",
                                "error": "语音服务身份与当前账号不一致，请重新登录",
                            },
                            409,
                        )
                    credentials = {
                        "app_key": str(getattr(issued, "app_key", "") or ""),
                        "user_id": issued_uid,
                        "token": token,
                        "nickname": str(getattr(issued, "nickname", "") or ""),
                        "portrait": str(getattr(issued, "portrait", "") or ""),
                    }
                    setattr(u, "voice_rong_credentials", dict(credentials))
                    setattr(u, "voice_rong_credentials_at", time.time())
                return self.ok(
                    {
                        "ok": True,
                        "credentials": {
                            "appKey": credentials["app_key"],
                            "userId": credentials["user_id"],
                            "token": credentials["token"],
                            "nickname": credentials["nickname"],
                            "portrait": credentials["portrait"],
                        },
                        "sdk": dict(VOICE_WEB_SDK),
                    }
                )
            if path == "/api/match/voice/start":
                if _voice_rong_credentials(u) is None:
                    return self.ok(
                        {
                            "ok": False,
                            "code": "VOICE_SERVICE_NOT_READY",
                            "error": "请先连接语音服务，再开始匹配",
                        },
                        409,
                    )
                with u.lock:
                    current = _voice_match_state(u)
                    if current["stale"]:
                        return self.ok(
                            {
                                "ok": False,
                                "code": "VOICE_MATCH_STALE_REQUIRES_CANCEL",
                                "error": "上次语音匹配状态已超时，请先取消后再重新开始",
                                **current,
                            },
                            409,
                        )
                    if current["active"]:
                        return self.ok(
                            {
                                "ok": False,
                                "code": "VOICE_MATCH_ALREADY_ACTIVE",
                                "error": "当前已有进行中的语音匹配",
                                **current,
                            },
                            409,
                        )
                    _set_voice_match_state(u, "calling")
                try:
                    result = app.match.start_voice(id_=app.session.uid)
                except Exception:
                    with u.lock:
                        _set_voice_match_state(u, "idle")
                    raise
                normalized = app.match.normalize_voice_result(result)
                outcome = str(normalized.get("outcome") or "error")
                if outcome == "insufficient":
                    with u.lock:
                        state = _set_voice_match_state(u, "idle")
                    return self.ok(
                        {
                            "ok": False,
                            "code": "VOICE_MATCH_QUOTA_REQUIRED",
                            "error": "语音匹配次数或匹配卡不足",
                            "outcome": outcome,
                            **state,
                        },
                        409,
                    )
                if outcome == "waiting":
                    with u.lock:
                        state = _set_voice_match_state(u, "waiting")
                    return self.ok(
                        {
                            "ok": True,
                            "outcome": outcome,
                            "message": "正在等待另一位用户加入",
                            **state,
                        }
                    )
                if outcome == "matched":
                    target_raw = normalized.get("target")
                    target = N.normalize_user(target_raw) or {}
                    target_id = str(
                        target.get("id")
                        or (target_raw or {}).get("id")
                        or (target_raw or {}).get("uid")
                        or (target_raw or {}).get("userId")
                        or ""
                    ).strip()
                    if not target_id:
                        with u.lock:
                            _set_voice_match_state(u, "idle")
                        return self.ok(
                            {
                                "ok": False,
                                "code": "VOICE_MATCH_TARGET_INVALID",
                                "error": "匹配结果缺少用户信息，请稍后重试",
                            },
                            502,
                        )
                    target["id"] = target_id
                    target.setdefault("uid", target_id)
                    with u.lock:
                        state = _set_voice_match_state(u, "matched", target=target)
                        match_peers = getattr(u, "match_message_peers", None)
                        if match_peers is None:
                            match_peers = set()
                            setattr(u, "match_message_peers", match_peers)
                        match_peers.add(target_id)
                    payload = {
                        "ok": True,
                        "outcome": outcome,
                        "message": "已匹配到用户，正在发起语音通话",
                        "target": target,
                        "items": [target],
                        "message_peers": [target_id],
                        "count": 1,
                        **state,
                    }
                    recorded_peers = _remember_web_match_history(u, path, payload)
                    if recorded_peers:
                        payload["history_saved"] = True
                        recorder = getattr(self, "_request_match_history_recorder", None)
                        if callable(recorder):
                            try:
                                recorder(path, payload)
                            except Exception:
                                payload["history_saved"] = False
                                payload["history_warning"] = (
                                    "匹配成功，但历史记录暂时没有保存，请保留当前匹配结果"
                                )
                    return self.ok(payload)
                with u.lock:
                    _set_voice_match_state(u, "idle")
                return self.ok(
                    {
                        "ok": False,
                        "code": "VOICE_MATCH_RESPONSE_INVALID",
                        "error": "语音匹配返回了无法识别的结果，请稍后重试",
                    },
                    502,
                )
            if path == "/api/match/voice/cancel":
                # A returned match is no longer in the Redis waiting queue.
                # Clearing that local target must therefore not depend on
                # removeXiaobeiMatch returning success (the APK does not call
                # remove after receiving a user either).  Keeping it blocked
                # on a false remove response would prevent all later matches.
                force_remote = _as_bool(data.get("force_remote"))
                with u.lock:
                    stored = getattr(u, "voice_match_state", None)
                    stored_state = (
                        str(stored.get("state") or "idle")
                        if isinstance(stored, dict)
                        else "idle"
                    )
                    if stored_state == "matched" or (
                        stored_state == "idle" and not force_remote
                    ):
                        state = _set_voice_match_state(u, "idle")
                        return self.ok(
                            {
                                "ok": True,
                                "code": "",
                                "message": (
                                    "已放弃当前匹配用户"
                                    if stored_state == "matched"
                                    else "当前没有等待中的语音匹配"
                                ),
                                "error": None,
                                "remote_ok": True,
                                "remote_required": False,
                                "forced_remote": False,
                                **state,
                            }
                        )
                breakers = getattr(self, "_request_dependency_breakers", None)
                if breakers is not None:
                    try:
                        result = _dependency_call(
                            app.match.cancel_voice,
                            id_=app.session.uid,
                            provider="beibeiwu",
                            domain="voice-match",
                            breakers=breakers,
                            request_id=str(getattr(self, "_request_id", "") or ""),
                        )
                        remote = R(result, empty_ok=True)
                    except DependencyCircuitOpen:
                        remote = {"ok": False, "code": "DEPENDENCY_CIRCUIT_OPEN"}
                else:
                    result = app.match.cancel_voice(id_=app.session.uid)
                    remote = R(result, empty_ok=True)
                with u.lock:
                    state = (
                        _set_voice_match_state(u, "idle")
                        if remote.get("ok")
                        else _voice_match_state(u)
                    )
                return self.ok(
                    {
                        "ok": bool(remote.get("ok")),
                        "code": str(remote.get("code") or ""),
                        "message": "已取消语音匹配" if remote.get("ok") else "本地等待已结束，但服务端取消状态未确认",
                        "error": None if remote.get("ok") else "服务端取消状态未确认，请留意后续来电",
                        "remote_ok": bool(remote.get("ok")),
                        "remote_required": True,
                        "forced_remote": force_remote,
                        **state,
                    },
                    200 if remote.get("ok") else 502,
                )
            if path == "/api/match/voice/finish":
                with u.lock:
                    state = _set_voice_match_state(u, "idle")
                return self.ok({"ok": True, "message": "语音通话状态已结束", **state})
            if path in {"/api/match/online", "/api/match/local"}:
                raw_user = getattr(app.session, "raw_user", {}) or {}
                if not isinstance(raw_user, dict):
                    raw_user = {}
                    app.session.raw_user = raw_user
                current_filters = N.normalize_match_filters(raw_user)
                gender = str(data.get("gender") or current_filters["gender"]).strip()
                if gender not in N.MATCH_GENDERS:
                    return self.ok({"ok": False, "error": "匹配性别无效"}, 400)

                saved_properties = _saved_match_properties(
                    raw_user, current_filters["property"]
                )
                requested_properties = data.get("properties")
                if requested_properties is None:
                    requested_properties = data.get("property") or saved_properties
                property_values = _match_property_values(requested_properties)
                if not property_values or any(
                    value not in N.MATCH_PROPERTIES for value in property_values
                ):
                    return self.ok({"ok": False, "error": "匹配属性无效"}, 400)

                selected = set(property_values)
                properties = [
                    value for value in N.MATCH_PROPERTY_ORDER if value in selected
                ]

                try:
                    cursor = int(raw_user.get("_web_match_properties_cursor") or 0)
                except (TypeError, ValueError):
                    cursor = 0
                if properties != saved_properties:
                    cursor = 0
                active_property = properties[cursor % len(properties)]

                # The APK persists each radio selection through resetMatch(value),
                # then starts matching with the account's own gender/property. Web
                # multi-select therefore rotates one selected native value per click,
                # in 双 -> Z -> B order, without issuing extra match requests.
                for field, preference in (("gender", gender), ("property", active_property)):
                    if preference != current_filters[field]:
                        try:
                            saved = app.match.set_filter(preference)
                        except Exception:
                            saved = None
                        if not _match_preference_saved(saved):
                            # Never spend a match on a filter that was not saved.
                            return self.ok(
                                {
                                    "ok": False,
                                    "code": "MATCH_FILTER_NOT_SAVED",
                                    "error": "匹配条件未能保存，本次未发起匹配。请核对条件后重试。",
                                },
                                502,
                            )
                    raw_user["match_" + field] = preference
                raw_user["_web_match_properties"] = properties
                raw_user["_web_match_properties_cursor"] = (cursor + 1) % len(properties)
                profile = N.normalize_user(raw_user) or {}
                params = {
                    "id": app.session.uid,
                    "gender": str(profile.get("sex") or ""),
                    "property": str(profile.get("property") or ""),
                }
                result = (
                    app.match.online_one(**params)
                    if path == "/api/match/online"
                    else app.match.local_one(**params)
                )
                payload = N.normalize_match_result(result)
                payload["filters"] = {
                    "gender": gender,
                    "property": active_property,
                    "properties": properties,
                }
                payload["active_property"] = active_property
                if len(properties) > 1:
                    payload["filter_strategy"] = "round_robin"
                if payload.get("ok"):
                    match_peers = getattr(u, "match_message_peers", None)
                    if match_peers is None:
                        match_peers = set()
                        setattr(u, "match_message_peers", match_peers)
                    matched_peers = {
                        peer
                        for peer in _message_peer_ids(payload)
                        if peer != str(app.session.uid or "")
                    }
                    match_peers.update(matched_peers)
                    payload["message_peers"] = sorted(matched_peers)
                    recorded_peers = _remember_web_match_history(u, path, payload)
                    if recorded_peers:
                        payload["history_saved"] = True
                        recorder = getattr(self, "_request_match_history_recorder", None)
                        if callable(recorder):
                            try:
                                recorder(path, payload)
                            except Exception:
                                payload["history_saved"] = False
                                payload["history_warning"] = (
                                    "匹配成功，但历史记录暂时没有保存，请保留当前匹配结果"
                                )
                return self.ok(payload)
            if path == "/api/match/remove":
                return self.ok(
                    R(
                        app.match.remove(
                            str(data.get("type") or "1"),
                            id_=app.session.uid,
                        )
                    )
                )
            if path == "/api/match/bottle-throw":
                text = str(
                    data.get("leave_word")
                    or data.get("content")
                    or data.get("message")
                    or data.get("text")
                    or ""
                ).strip()
                if not text:
                    return self.ok({"ok": False, "error": "请输入漂流瓶内容"}, 400)
                if len(text) > 160:
                    return self.ok({"ok": False, "error": "漂流瓶内容不能超过 160 个字符"}, 400)
                # APK creates a new bottle by adding its first leave word.  The
                # ThrowADriftBottle action is reserved for returning a picked
                # bottle to the pool and is not the compose endpoint.
                return self.ok(R(app.match.bottle_leave_word(leave_word=text)))
            if path == "/api/match/bottle-pick":
                params = _params(data)
                params["uid"] = app.session.uid
                return self.ok(RE(app.match.pick_bottle(**params), "bottle"))
            if path == "/api/match/bottle-delete":
                params = _params(data)
                params["uid"] = app.session.uid
                return self.ok(R(app.match.delete_bottle(**params)))
            if path == "/api/match/dating-publish":
                params = _params(data)
                params["uid"] = app.session.uid
                return self.ok(R(app.match.publish_dating(**params)))
            if path == "/api/match/dating-apply":
                params = _params(data)
                params["uid"] = app.session.uid
                return self.ok(R(app.match.apply_dating(**params)))
            if path == "/api/match/dating-cancel":
                params = _params(data)
                params["uid"] = app.session.uid
                return self.ok(R(app.match.cancel_dating(**params)))

            # tasks
            if path == "/api/tasks/receive":
                tid = str(data.get("id") or data.get("task_id") or "").strip()
                if not tid or tid == "0" or len(tid) > 128:
                    return self.ok({"ok": False, "error": "缺少有效任务编号"}, 400)
                return self.ok(_receive_task(
                    app, tid, getattr(self, "_request_sent_messages_today", None),
                    rewards=getattr(self, "_request_moment_rewards", None),
                ))

            # room
            if path == "/api/room/native-list":
                if not self._allow_sensitive_action(
                    "roomkit-list",
                    str(app.session.uid or sid or "-"),
                    limit=8,
                    window_sec=60.0,
                ):
                    return
                try:
                    page = max(1, int(data.get("page") or 1))
                    size = max(1, min(50, int(data.get("size") or 10)))
                except (TypeError, ValueError):
                    return self.ok({"ok": False, "error": "房间列表分页参数无效"}, 400)
                result = u.native.roomkit.rooms(
                    page=page,
                    size=size,
                    force_login=_as_bool(data.get("force_login")),
                )
                payload = roomkit_list_envelope(
                    result,
                    u.native.roomkit.public_status(),
                )
                return self.ok(payload, 200 if payload.get("ok") else 502)
            if path == "/api/room/create":
                return self.ok(
                    room_create_envelope(
                        app.room.create(
                            str(data.get("type") or data.get("audioroomtype") or "处CP"),
                            my_id=app.session.uid,
                        )
                    )
                )
            if path == "/api/room/set":
                return self.ok(R(app.room.set(**_params(data))))
            if path == "/api/room/finish":
                return self.ok(R(app.room.finish(**_params(data))))
            if path == "/api/room/song-add":
                return self.ok(
                    R(
                        app.room.add_song(
                            str(data.get("room_id") or data.get("roomId") or ""),
                            str(data.get("music_id") or data.get("musicId") or ""),
                        )
                    )
                )
            if path == "/api/room/ktv-search":
                return self.ok(
                    RE(
                        app.room.ktv_search(
                            str(data.get("key_word") or data.get("keyword") or data.get("q") or ""),
                            page=str(data.get("page") or data.get("pageIndex") or "1"),
                        ),
                        "song",
                    )
                )
            if path == "/api/room/rtc-token":
                return self.ok(
                    R(
                        app.room.rtc_token(
                            str(data.get("channel") or data.get("channelName") or ""),
                            uid=app.session.uid,
                        ),
                        include_value=True,
                    )
                )

            # content
            if path == "/api/topics/create":
                return self.ok(R(app.content.create_topic(str(data.get("topic") or ""))))
            if path == "/api/referral/set":
                return self.ok(
                    R(
                        app.content.set_referral(
                            str(data.get("referral") or ""),
                            id_=app.session.uid,
                        )
                    )
                )

            # face
            if path == "/api/face/init":
                return self.ok(
                    u.native.face.start(
                        str(data.get("cert_name") or ""),
                        str(data.get("cert_no") or ""),
                        str(data.get("meta_info") or ""),
                    ).to_dict()
                )
            if path == "/api/face/describe":
                return self.ok(
                    u.native.face.describe(
                        certify_id=data.get("certify_id"),
                        cert_name=data.get("cert_name"),
                        cert_no=data.get("cert_no"),
                    ).to_dict()
                )
            if path == "/api/face/manual":
                if not LAB_ENABLED:
                    return self.ok({"ok": False, "error": "lab endpoint disabled"}, 404)
                return self.ok(
                    u.native.face.manual(
                        str(data.get("cert_name") or ""),
                        str(data.get("cert_no") or ""),
                        str(data.get("result") or "pending"),
                    )
                )

            if path == "/api/online":
                return self.ok(R(app.misc.update_online(first=_as_bool(data.get("first")))))
            if path == "/api/frontback":
                frontorback = str(data.get("frontorback") or "1")
                coordinator = getattr(
                    self,
                    "_request_presence_coordinator",
                    None,
                )
                if coordinator is not None:
                    budget_config = dict(
                        getattr(self, "_request_budget_config", None) or {}
                    )
                    timeout = float(
                        budget_config.get("presence_timeout_seconds") or 0
                    )

                    def update_frontback() -> Any:
                        deadline = RequestDeadline(timeout) if timeout > 0 else None
                        return _dependency_call(
                            app.misc.front_or_back,
                            frontorback,
                            provider="beibeiwu",
                            domain="presence",
                            breakers=getattr(
                                self,
                                "_request_dependency_breakers",
                                None,
                            ),
                            timeout=timeout or None,
                            deadline=deadline,
                            request_id=str(
                                getattr(self, "_request_id", "") or ""
                            ),
                        )

                    accepted = coordinator.submit(
                        str(app.session.uid or sid or ""),
                        "frontback",
                        update_frontback,
                    )
                    if not accepted:
                        return self.ok(
                            {
                                "ok": False,
                                "code": "PRESENCE_QUEUE_UNAVAILABLE",
                                "error": "在线状态更新暂时繁忙",
                                "retryable": True,
                                "retry_after": 2,
                            },
                            503,
                            extra_headers={"Retry-After": "2"},
                        )
                    return self.ok(
                        {
                            "ok": True,
                            "accepted": True,
                            "queued": True,
                            "operation": "frontback",
                            "active": frontorback == "1",
                        },
                        202,
                    )
                return self.ok(R(app.misc.front_or_back(frontorback)))

        except Exception as e:
            return self.ok({"ok": False, "error": _safe_error(e, "请求处理失败")}, 400)

        self.ok({"ok": False, "error": "not found", "path": path}, 404)

    def static(self, name: str) -> None:
        """Serve files under static/, including vendor/ subpaths (path-traversal safe)."""
        rel = Path(str(name or "").replace("\\", "/").lstrip("/"))
        if not rel.parts or ".." in rel.parts:
            self._send(404, b"missing", "text/plain")
            return
        path = (STATIC_DIR / rel).resolve()
        try:
            path.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self._send(404, b"missing", "text/plain")
            return
        if not path.is_file():
            self._send(404, b"missing", "text/plain")
            return
        data = path.read_bytes()
        ct = "text/html; charset=utf-8"
        if path.suffix == ".js":
            ct = "application/javascript; charset=utf-8"
        elif path.suffix == ".css":
            ct = "text/css; charset=utf-8"
        elif path.suffix == ".txt":
            ct = "text/plain; charset=utf-8"
        elif path.suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}:
            ct = {
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".gif": "image/gif",
                ".webp": "image/webp",
                ".svg": "image/svg+xml",
            }[path.suffix]
        versions = parse_qs(urlparse(self.path).query, keep_blank_values=True).get("v", [])
        cache = asset_cache_control(path, versions, data)
        if cache is None:
            self._send(410, b"asset version expired", "text/plain", cache_control="no-store")
            return
        self._send(200, data, ct, cache_control=cache)


def _chat_csv_rows(raw: str) -> Iterator[List[str]]:
    """Keep exported chat fields as text, never spreadsheet formulas."""
    source = io.StringIO(raw.removeprefix("\ufeff"), newline="")
    for row in csv.reader(source, strict=True):
        yield [
            "'" + value
            if re.match(r"^[\s\ufeff]*[=+\-@]|^[\t\r\n]", value)
            else value
            for value in row
        ]


def _sanitize_chat_csv(raw: str) -> bytes:
    output = io.StringIO(newline="")
    csv.writer(output).writerows(_chat_csv_rows(raw))
    return (("\ufeff" if raw.startswith("\ufeff") else "") + output.getvalue()).encode("utf-8")


def _params(data: Dict[str, Any]) -> Dict[str, Any]:
    skip = {"action", "mode", "params"}
    out: Dict[str, Any] = {}
    nested = data.get("params")
    if isinstance(nested, dict):
        out.update({k: v for k, v in nested.items() if v is not None})
    out.update({k: v for k, v in data.items() if k not in skip and v is not None})
    return out


def _match_property_values(value: Any) -> List[str]:
    values = value if isinstance(value, (list, tuple, set)) else [value]
    return [str(item or "").strip() for item in values]


def _match_preference_saved(result: Any) -> bool:
    # resetMatch historically returns an empty HTTP 200 on success. A transport
    # error, explicit negative result, or other business failure is different.
    status = int(getattr(result, "status", 0) or 0)
    if not 200 <= status < 300 or _is_false_response(result, "false", "no"):
        return False
    return bool(getattr(result, "ok", False)) or (
        getattr(result, "code", "") == "EMPTY_RESPONSE"
        and not str(getattr(result, "raw", "") or "").strip()
    )


def _saved_match_properties(raw_user: Dict[str, Any], fallback: str) -> List[str]:
    values = _match_property_values(raw_user.get("_web_match_properties"))
    selected = {value for value in values if value in N.MATCH_PROPERTIES}
    properties = [value for value in N.MATCH_PROPERTY_ORDER if value in selected]
    if properties:
        return properties
    return [fallback] if fallback in N.MATCH_PROPERTIES else ["双"]


def _message_peer_ids(payload: Any) -> Set[str]:
    if not isinstance(payload, Mapping):
        return set()
    rows = payload.get("items") or payload.get("list") or []
    if not isinstance(rows, list):
        return set()
    peers: Set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        value: Any = ""
        for key in (
            "peer_id",
            "conversation_user",
            "user_id",
            "uid",
            "id",
            "yourid",
            "target_uid",
            "userId",
            "targetId",
        ):
            value = row.get(key)
            if value:
                break
        if not value:
            for key in ("user", "target", "profile"):
                nested = row.get(key)
                if not isinstance(nested, Mapping):
                    continue
                nested_peers = _message_peer_ids({"items": [nested]})
                if nested_peers:
                    peers.update(nested_peers)
                    break
            continue
        peer = str(value or "").strip()
        if (
            peer
            and peer.lower() not in {"0", "none", "null"}
            and len(peer) <= 128
            and not any(ord(char) < 33 for char in peer)
        ):
            peers.add(peer)
    return peers


def _remember_web_match_history(user: Any, path: str, payload: Mapping[str, Any]) -> List[str]:
    """Keep a bounded session history for the documented memory-only BFF."""

    modes = {
        "/api/match/online": "online",
        "/api/match/local": "local",
        "/api/match/voice/start": "voice",
    }
    mode = modes.get(path)
    if mode is None:
        return []
    current_uid = str(getattr(getattr(user.app, "session", None), "uid", "") or "").strip()
    matched_at = int(time.time() * 1000)
    profiles = N.normalize_users(payload.get("items") or payload.get("list") or [])
    entries: List[Dict[str, Any]] = []
    peers: List[str] = []
    for index, profile in enumerate(profiles):
        peer = str(profile.get("id") or "").strip()
        if not peer or peer == current_uid:
            continue
        peers.append(peer)
        entries.append(
            {
                **profile,
                "id": peer,
                "uid": peer,
                "history_id": f"memory-{time.time_ns()}-{index}",
                "match_mode": mode,
                "matched_at": matched_at,
                "source_path": path,
                "filters": dict(payload.get("filters") or {}),
            }
        )
    if not entries:
        return []

    def update_history() -> None:
        history = getattr(user, "match_history", None)
        if not isinstance(history, list):
            history = []
            setattr(user, "match_history", history)
        history[0:0] = entries
        del history[500:]

    lock = getattr(user, "lock", None)
    if lock is None:
        update_history()
    else:
        with lock:
            update_history()
    return peers


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value or "").strip().lower() in {"1", "true", "yes", "on", "y"}


def _tim_preference(value: Any) -> str:
    """TIM UserSig source: server (tximsign.php) or local (BFF mint)."""
    requested = str(value or "server").strip().lower()
    if requested in {"local", "server"}:
        return requested
    return "server"


def _normalize_origin(value: str) -> str:
    value = str(value or "").strip()
    if not value or value == "null":
        return ""
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    if parsed.path not in ("", "/") or parsed.params or parsed.query or parsed.fragment:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def _safe_error(exc: Exception, fallback: str) -> str:
    if LAB_ENABLED:
        return str(exc)[:300] or fallback
    return fallback


def _web_user_capabilities(
    user: Any,
    *,
    match_pool_online_list_enabled: Optional[bool] = None,
    nearby_custom_city_enabled: Optional[bool] = None,
    moment_view_task_enabled: Optional[bool] = None,
    local_password_change_enabled: bool = False,
) -> Dict[str, bool]:
    enabled = (
        bool(getattr(user, "match_pool_online_list_enabled", False))
        if match_pool_online_list_enabled is None
        else bool(match_pool_online_list_enabled)
    )
    return {
        "match_pool_online_list": True,
        "voice_match": True,
        "proactive_private_message": enabled,
        # A TIM UserSig is account-wide and cannot be scoped to one peer. Only
        # accounts authorized for arbitrary proactive private messages receive
        # it; all other accounts use the per-peer checked BFF transport.
        "direct_im_credentials": enabled,
        "nearby_custom_city": (
            bool(getattr(user, "nearby_custom_city_enabled", False))
            if nearby_custom_city_enabled is None
            else bool(nearby_custom_city_enabled)
        ),
        "moment_view_task": (
            bool(getattr(user, "moment_view_task_enabled", False))
            if moment_view_task_enabled is None
            else bool(moment_view_task_enabled)
        ),
        "local_password_change": bool(local_password_change_enabled),
    }



def _features() -> List[Dict[str, str]]:
    return [dict(item) for item in FEATURES if LAB_ENABLED or item.get("id") != "lab"]


FEATURES: List[Dict[str, str]] = [
    {"id": "nearby", "name": "身边", "desc": "在线用户、资料与好友申请"},
    {"id": "msg", "name": "消息", "desc": "历史会话、未读数与受控实时聊天"},
    {"id": "match", "name": "匹配", "desc": "身边的在线匹配与同城匹配"},
    {"id": "moments", "name": "社区", "desc": "动态、点赞与评论"},
    {"id": "me", "name": "我的", "desc": "关系统计、资料、实名与设置"},
    {"id": "social", "name": "关系中心", "desc": "通讯录、申请、关注、粉丝、访客与黑名单"},
    {"id": "wallet", "name": "资产与权益", "desc": "余额、提现、礼物背包与服务端会员权益"},
    {"id": "tasks", "name": "任务与奖励", "desc": "任务列表与奖励领取"},
    {"id": "lab", "name": "协议台", "desc": "非商业 do= 调用"},
]


def main(argv=None) -> int:
    global COOKIE_SECURE, CORS_ALLOW_ORIGINS, LAB_ENABLED, MAX_JSON_BODY_BYTES, STORE
    ap = argparse.ArgumentParser(description="bbw product web app with optional lab mode")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument(
        "--auto-heartbeat",
        action="store_true",
        help="run a server-side heartbeat thread per logged-in session; default follows browser visibility",
    )
    ap.add_argument("--no-heartbeat", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--ttl-days", type=float, default=7.0)
    ap.add_argument(
        "--enable-lab",
        action="store_true",
        help="enable protocol console, generic calls, session listing and manual face endpoint",
    )
    ap.add_argument(
        "--persist-sessions",
        action="store_true",
        help="persist reduced sessions (never password/raw_user); default is memory-only",
    )
    ap.add_argument(
        "--cors-origin",
        action="append",
        default=[],
        metavar="ORIGIN",
        help="exact cross-origin allowlist entry; repeat as needed (CORS is off by default)",
    )
    ap.add_argument("--max-json-kb", type=int, default=256)
    ap.add_argument(
        "--secure-cookie",
        action="store_true",
        help="add Secure to the SID cookie (use behind HTTPS)",
    )
    args = ap.parse_args(argv)
    LAB_ENABLED = bool(args.enable_lab)
    COOKIE_SECURE = bool(args.secure_cookie)
    MAX_JSON_BODY_BYTES = max(1, int(args.max_json_kb)) * 1024
    CORS_ALLOW_ORIGINS = {
        origin
        for raw in args.cors_origin
        for origin in [_normalize_origin(raw)]
        if origin
    }
    STORE = SessionStore(
        ttl_sec=args.ttl_days * 86400,
        auto_heartbeat=bool(args.auto_heartbeat and not args.no_heartbeat),
        persist_sessions=args.persist_sessions,
        allow_weak_onekey=False,
    )
    try:
        httpd = ExclusiveThreadingHTTPServer((args.host, args.port), Handler)
    except OSError as exc:
        print(
            f"无法启动 Web 服务：{args.host}:{args.port} 已被其他进程占用（{exc}）",
            file=sys.stderr,
            flush=True,
        )
        return 2
    print(f"小贝 Web App  http://{args.host}:{args.port}/", flush=True)
    print("  主导航: 身边/消息/匹配/动态/我的", flush=True)
    print(
        f"  模式: {'LAB' if LAB_ENABLED else 'PRODUCT'} · "
        f"session={'disk(sanitized)' if args.persist_sessions else 'memory-only'} · "
        f"cors={','.join(sorted(CORS_ALLOW_ORIGINS)) or 'off'}",
        flush=True,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        STORE.close()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
