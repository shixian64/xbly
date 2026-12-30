"""Multi-user web session store — isolated from ``bbw_protocol`` core.

Browser session ids are intentionally kept in HttpOnly cookies by the BFF.  Protocol
sessions stay in memory by default; opt-in persistence writes a reduced session file
which never contains the login password or ``raw_user`` response.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
from collections import deque
from concurrent.futures import Future
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

from bbw_web.providers import (
    ProviderApplication,
    ProviderAuthenticationRejected,
    ProviderHeartbeat,
    ProviderNativeBundle,
    ProviderRuntime,
    ProviderUnavailable,
    ProviderUpstreamInterrupted,
    RuntimeProvider,
)

# bbw_web owns multi-user paths; protocol core stays single-session oriented
REPO_ROOT = Path(__file__).resolve().parent.parent
SESSIONS_DIR = REPO_ROOT / "sessions"
WEB_META_DIR = Path(__file__).resolve().parent / "data"
_FILE_LOCK = threading.Lock()


def _default_runtime_provider() -> RuntimeProvider:
    """Resolve the legacy provider only when a store actually needs it."""
    from bbw_web.providers import LegacyBanghuaProvider

    return LegacyBanghuaProvider()


def close_web_runtime(app: Any, native: Any = None) -> None:
    """Close both persistent HTTP clients owned by one Web runtime."""

    try:
        app.client.close()
    except Exception:
        pass
    tim_rest = getattr(native, "tim_rest", None)
    close_tim = getattr(tim_rest, "close", None)
    if callable(close_tim):
        try:
            close_tim()
        except Exception:
            pass
    jd_chat = getattr(native, "jd_chat", None)
    close_jd = getattr(jd_chat, "close", None)
    if callable(close_jd):
        try:
            close_jd()
        except Exception:
            pass


class _RequestGateLease:
    """One idempotent reader/writer gate lease held by an HTTP request."""

    def __init__(self, gate: "RequestGate", *, write: bool, send: bool = False) -> None:
        self._gate = gate
        self._write = write
        self._send = send
        self._released = False

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        self._gate._release(write=self._write, send=self._send)


class RequestGate:
    """Reads and one chat sender can overlap; account mutations stay exclusive."""

    def __init__(self) -> None:
        self._condition = threading.Condition(threading.Lock())
        self._readers = 0
        self._sending = False
        self._send_queue: deque[object] = deque()
        self._writer = False
        self._waiting_writers = 0

    def acquire_read(self) -> _RequestGateLease:
        with self._condition:
            while self._writer or self._waiting_writers:
                self._condition.wait()
            self._readers += 1
        return _RequestGateLease(self, write=False)

    def acquire_send(self) -> _RequestGateLease:
        # Keep sends serialized, even to different peers: the JD socket uses
        # a shared device id. Do not let slow GETs hold up the sender or vice
        # versa. A queued account mutation has priority over every new send.
        # Condition.notify_all() does not preserve the submission order of
        # several waiting sends. Keep FIFO within this account's sender lane.
        ticket = object()
        with self._condition:
            self._send_queue.append(ticket)
            try:
                while self._writer or self._waiting_writers or self._sending or self._send_queue[0] is not ticket:
                    self._condition.wait()
            except BaseException:
                self._send_queue.remove(ticket)
                self._condition.notify_all()
                raise
            self._send_queue.popleft()
            self._sending = True
        return _RequestGateLease(self, write=False, send=True)

    def acquire_write(self) -> _RequestGateLease:
        with self._condition:
            self._waiting_writers += 1
            try:
                while self._writer or self._readers or self._sending:
                    self._condition.wait()
                self._writer = True
            finally:
                self._waiting_writers -= 1
        return _RequestGateLease(self, write=True)

    def _release(self, *, write: bool, send: bool = False) -> None:
        with self._condition:
            if write:
                self._writer = False
            elif send:
                self._sending = False
            else:
                self._readers = max(0, self._readers - 1)
            self._condition.notify_all()


class _PeerRequestGateLease:
    def __init__(
        self,
        gate: "PeerRequestGate",
        entries: list[tuple[str, threading.RLock]],
    ) -> None:
        self._gate = gate
        self._entries = entries
        self._released = False

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        for _peer, lock in reversed(self._entries):
            lock.release()
        self._gate._release_entries(self._entries)


class PeerRequestGate:
    """Serialize mutations for the same peer without blocking account reads."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._entries: dict[str, tuple[threading.RLock, int]] = {}

    @staticmethod
    def _peers(values: List[str]) -> list[str]:
        return sorted(
            dict.fromkeys(
                str(value or "").strip()[:128]
                for value in values[:100]
                if str(value or "").strip()
            )
        )

    def acquire(self, peers: List[str]) -> _PeerRequestGateLease:
        keys = self._peers(peers)
        entries: list[tuple[str, threading.RLock]] = []
        with self._guard:
            for peer in keys:
                lock, references = self._entries.get(
                    peer,
                    (threading.RLock(), 0),
                )
                self._entries[peer] = (lock, references + 1)
                entries.append((peer, lock))
        acquired: list[tuple[str, threading.RLock]] = []
        try:
            for entry in entries:
                entry[1].acquire()
                acquired.append(entry)
        except BaseException:
            for _peer, lock in reversed(acquired):
                lock.release()
            self._release_entries(entries)
            raise
        return _PeerRequestGateLease(self, entries)

    def _release_entries(
        self,
        entries: list[tuple[str, threading.RLock]],
    ) -> None:
        with self._guard:
            for peer, lock in entries:
                current = self._entries.get(peer)
                if current is None or current[0] is not lock:
                    continue
                references = current[1] - 1
                if references <= 0:
                    self._entries.pop(peer, None)
                else:
                    self._entries[peer] = (lock, references)


def _session_path(uid: Any) -> Optional[Path]:
    """Return a path confined to ``sessions/`` for a simple server uid."""
    value = str(uid or "").strip()
    if (
        not value
        or value == "0"
        or len(value) > 64
        or any(not (ch.isalnum() or ch in "_-") for ch in value)
    ):
        return None
    return SESSIONS_DIR / f"{value}.json"


@dataclass
class WebUser:
    """One authenticated (or pending) browser session."""

    web_sid: str
    app: ProviderApplication
    native: ProviderNativeBundle
    created_at: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    heartbeat: Optional[ProviderHeartbeat] = None
    label: str = ""  # optional display label
    persist_sessions: bool = False
    match_pool_online_list_enabled: bool = False
    nearby_custom_city_enabled: bool = False
    moment_view_task_enabled: bool = False
    private_remarks: Optional[tuple[str, dict[str, str]]] = field(default=None, repr=False)
    friend_message_peers: set[str] = field(default_factory=set, repr=False)
    match_message_peers: set[str] = field(default_factory=set, repr=False)
    match_history: list[Dict[str, Any]] = field(default_factory=list, repr=False)
    conversation_message_peers: set[str] = field(default_factory=set, repr=False)
    blocked_message_peers: set[str] = field(default_factory=set, repr=False)
    blocked_by_message_peers: set[str] = field(default_factory=set, repr=False)
    blocked_message_peers_snapshot_at: float = field(default=0.0, repr=False)
    blocked_by_message_peers_snapshot_at: float = field(default=0.0, repr=False)
    message_blocks_retry_at: float = field(default=0.0, repr=False)
    message_block_write_failures: set[str] = field(default_factory=set, repr=False)
    # Voice matching and Rong credentials are intentionally session-memory
    # only.  They must never be written into persisted browser sessions.
    voice_match_state: Dict[str, Any] = field(default_factory=dict, repr=False)
    voice_rong_credentials: Optional[Dict[str, str]] = field(default=None, repr=False)
    voice_rong_credentials_at: float = field(default=0.0, repr=False)
    pending_until: Optional[float] = field(default=None, repr=False)
    profile_cache: Dict[str, tuple[float, Optional[Dict[str, Any]]]] = field(
        default_factory=dict,
        repr=False,
    )
    request_gate: RequestGate = field(default_factory=RequestGate, repr=False)
    peer_request_gate: PeerRequestGate = field(
        default_factory=PeerRequestGate,
        repr=False,
    )
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    live_poll_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    runtime_retired: bool = field(default=False, init=False, repr=False)
    persisted_generation: str = field(default="", init=False, repr=False)
    display_revision: int = field(default=0, init=False, repr=False)
    save_display: Optional[Callable] = field(default=None, init=False, repr=False)

    def apply_display(self, revision: int, values: dict[str, str]) -> None:
        """Apply only public self-display fields, never tokens or another user's record."""
        with self.lock:
            if self.runtime_retired or revision < self.display_revision:
                return
            session = self.app.session
            for name, value in values.items():
                if name in {"nickname", "portrait", "user_role", "rp_verify_time", "vip", "svip"}:
                    setattr(session, name, value)
                    if name in session.raw_user:
                        session.raw_user[name] = value
                elif name == "region":
                    session.raw_user["region"] = value
            self.display_revision = revision
            self.profile_cache.pop(str(session.uid), None)

    def touch(self) -> None:
        self.last_seen = time.time()

    def mark_pending(self, ttl_seconds: float) -> None:
        self.pending_until = time.time() + max(1.0, float(ttl_seconds))
        if self.persist_sessions:
            try:
                self.delete_persisted()
            except OSError:
                pass

    def clear_pending(self) -> None:
        self.pending_until = None

    def start_heartbeat(self, interval_sec: float = 55.0) -> Dict[str, Any]:
        if self.heartbeat and self.heartbeat.running:
            return self.heartbeat.status()
        self.heartbeat = self.app.create_heartbeat(interval_sec=interval_sec)
        self.heartbeat.start()
        return self.heartbeat.status()

    def heartbeat_once(
        self,
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
    ) -> Dict[str, Any]:
        if self.heartbeat is None:
            self.heartbeat = self.app.create_heartbeat()
        call_options: Dict[str, Any] = {}
        if timeout is not None:
            call_options["timeout"] = timeout
        if deadline is not None:
            call_options["deadline"] = deadline
        return self.heartbeat.once(**call_options)

    def stop_heartbeat(self) -> None:
        if self.heartbeat:
            self.heartbeat.stop()
            self.heartbeat = None

    def persist(self) -> Optional[Path]:
        """Persist a reduced protocol session only while this runtime is active."""
        s = self.app.session
        if self.runtime_retired or not self.persist_sessions or not s.logged_in:
            return None
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        path = _session_path(s.uid)
        if path is None:
            return None
        data = asdict(s)
        data.pop("path", None)
        data.pop("password", None)
        data.pop("raw_user", None)
        data.pop("jd_chat_token", None)
        generation = secrets.token_hex(16)
        data["_generation"] = generation
        tmp = path.with_name(f".{path.name}.{generation}.tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            with _FILE_LOCK:
                if self.runtime_retired:
                    return None
                tmp.replace(path)
                self.persisted_generation = generation
                s.path = str(path)
        finally:
            tmp.unlink(missing_ok=True)
        return path

    def delete_persisted(self, uid: Optional[str] = None) -> bool:
        """A delayed logout cannot remove another browser's newer session."""
        path = _session_path(uid or self.app.session.uid)
        if not self.persist_sessions or path is None:
            return False
        with _FILE_LOCK:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(data, dict) or data.get("_generation", "") != self.persisted_generation:
                    return False
                path.unlink()
                return True
            except (FileNotFoundError, ValueError):
                return False

    def public(self) -> Dict[str, Any]:
        who = self.app.whoami()
        raw_phone = str(who.get("phone") or "")
        phone = raw_phone
        if len(phone) >= 7:
            phone = f"{phone[:3]}****{phone[-4:]}"
        label = str(self.label or "")
        if label == raw_phone or (label.isdigit() and len(label) >= 7):
            label = f"{label[:3]}****{label[-4:]}"
        local_session = str(
            getattr(self, "authentication_source", "") or ""
        ) == "local"
        jd_chat = getattr(getattr(self, "native", None), "jd_chat", None)
        im_authority_provider = (
            "jd-chat"
            if (
                not local_session
                and jd_chat is not None
                and callable(getattr(jd_chat, "conversations", None))
            )
            else ""
        )
        return {
            "label": label,
            "created_at": self.created_at,
            "last_seen": self.last_seen,
            "heartbeat": self.heartbeat.status() if self.heartbeat else {"running": False},
            "capabilities": self.capabilities(),
            **(
                {"im_authority_provider": im_authority_provider}
                if im_authority_provider
                else {}
            ),
            "user": {
                "logged_in": bool(who.get("logged_in")),
                "uid": str(who.get("uid") or ""),
                "nickname": str(who.get("nickname") or ""),
                "avatar": str(who.get("portrait") or who.get("avatar") or ""),
                "portrait": str(who.get("portrait") or who.get("avatar") or ""),
                "user_role": str(who.get("user_role") or ""),
                "rp_verify_time": str(who.get("rp_verify_time") or "0"),
                "is_realname": bool(who.get("is_realname")),
                "vip": str(who.get("vip") or "0"),
                "svip": str(who.get("svip") or "0"),
                "money": str(who.get("money") or "0"),
                "phone": phone,
            },
        }

    def capabilities(self) -> Dict[str, bool]:
        enabled = bool(self.match_pool_online_list_enabled)
        local_session = str(
            getattr(self, "authentication_source", "") or ""
        ) == "local"
        return {
            "match_pool_online_list": True,
            "proactive_private_message": enabled,
            "direct_im_credentials": enabled and not local_session,
            "nearby_custom_city": bool(self.nearby_custom_city_enabled),
            "moment_view_task": bool(self.moment_view_task_enabled),
        }


class SessionStore:
    """Thread-safe multi-tenant map: web_sid → WebUser."""

    def __init__(
        self,
        *,
        ttl_sec: float = 86400.0 * 7,
        auto_heartbeat: bool = True,
        heartbeat_interval: float = 55.0,
        upstream_auth_timeout_sec: float = 5.0,
        persist_sessions: bool = False,
        allow_weak_onekey: bool = False,
        pending_expire_callback: Optional[Callable[[WebUser], None]] = None,
        runtime_provider: Optional[RuntimeProvider] = None,
    ):
        self._lock = threading.RLock()
        self._closed = False
        self.users: Dict[str, WebUser] = {}
        self._restores: Dict[str, Future[Optional[WebUser]]] = {}
        self.ttl_sec = ttl_sec
        self.auto_heartbeat = auto_heartbeat
        self.heartbeat_interval = heartbeat_interval
        self.upstream_auth_timeout_sec = max(
            1.0, float(upstream_auth_timeout_sec)
        )
        self.persist_sessions = bool(persist_sessions)
        self.allow_weak_onekey = bool(allow_weak_onekey)
        self.pending_expire_callback = pending_expire_callback
        self.runtime_provider = (
            runtime_provider
            if runtime_provider is not None
            else _default_runtime_provider()
        )
        if self.persist_sessions:
            SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
            WEB_META_DIR.mkdir(parents=True, exist_ok=True)

    def _new_sid(self) -> str:
        return secrets.token_urlsafe(24)

    def create(self, label: str = "") -> WebUser:
        self.purge_expired()
        sid = self._new_sid()
        runtime = self.runtime_provider.create_runtime()
        try:
            runtime.app.set_device(seed=sid[:12])
            user = WebUser(
                web_sid=sid, app=runtime.app, native=runtime.native,
                label=label or "", persist_sessions=self.persist_sessions,
            )
            self.put(user)
            return user
        except Exception:
            close_web_runtime(runtime.app, runtime.native)
            raise

    def send_sms(self, phone: str) -> Any:
        """Send one SMS through an isolated provider runtime."""
        runtime = self.runtime_provider.create_runtime()
        try:
            return runtime.app.auth.send_sms(phone)
        finally:
            close_web_runtime(runtime.app, runtime.native)

    def rotate_sid(self, user: WebUser) -> WebUser:
        """Rotate the browser credential after authentication.

        The old map key is removed before the new key is published, preventing login
        fixation while preserving the already initialized app/session object.
        """
        with self._lock:
            old_sid = user.web_sid
            if self._closed or user.runtime_retired or self.users.get(old_sid) is not user:
                raise RuntimeError("session retired during authentication")
            self._finish_restore(old_sid, None)
            if self.users.get(old_sid) is user:
                self.users.pop(old_sid, None)
            sid = self._new_sid()
            while sid in self.users:
                sid = self._new_sid()
            user.web_sid = sid
            user.touch()
            self.users[sid] = user
            return user

    def _take_locked(self, sid: str) -> Optional[WebUser]:
        """Detach this generation and settle waiters, without doing any I/O."""
        self._finish_restore(sid, None)
        user = self.users.pop(sid, None)
        if user is not None:
            user.runtime_retired = True
        return user

    def _lookup_locked(self, sid: str) -> tuple[Optional[WebUser], Optional[WebUser]]:
        user = self.users.get(sid)
        if user is not None:
            now = time.time()
            if (now - user.last_seen > self.ttl_sec
                    or (user.pending_until is not None and now >= user.pending_until)):
                return None, self._take_locked(sid)
            user.touch()
        return user, None

    def get(self, web_sid: Optional[str]) -> Optional[WebUser]:
        if not web_sid:
            return None
        with self._lock:
            current, stale = self._lookup_locked(web_sid)
        if stale is not None:
            self._dispose(stale)
        return current

    def get_or_restore(
        self, web_sid: str, load: Callable[[str], Optional[WebUser]]
    ) -> Optional[WebUser]:
        """Share one cold restore per SID, without serializing other users' I/O."""
        if not web_sid:
            return None
        with self._lock:
            if self._closed:
                return None
            current, stale = self._lookup_locked(web_sid)
            if current is not None:
                return current
            flight = self._restores.get(web_sid)
            leader = flight is None
            if leader:
                flight = self._restores[web_sid] = Future()
        if stale is not None:
            self._dispose(stale)
        if not leader:
            return flight.result()

        try:
            candidate = load(web_sid)
        except BaseException as exc:
            with self._lock:
                if self._restores.get(web_sid) is flight:
                    del self._restores[web_sid]
                    flight.set_exception(exc)
            raise

        with self._lock:
            # A drop, explicit put or shutdown invalidates the original flight.
            # Never publish late clients over a newer runtime (or a logout).
            if self._restores.get(web_sid) is flight:
                if candidate is not None and getattr(candidate, "web_sid", None) == web_sid:
                    self.users[web_sid] = candidate
                self._finish_restore(web_sid, self.users.get(web_sid))
            winner = flight.result()
        if candidate is not None and candidate is not winner and not candidate.runtime_retired:
            candidate.runtime_retired = True
            self._dispose(candidate)
        return winner

    def _finish_restore(self, web_sid: str, user: Optional[WebUser]) -> None:
        """Resolve any waiters while holding the map lock."""
        flight = self._restores.pop(web_sid, None)
        if flight is not None:
            flight.set_result(user)

    def require(self, web_sid: Optional[str]) -> WebUser:
        u = self.get(web_sid)
        if not u:
            raise KeyError("invalid or expired web session")
        return u

    def drop(
        self,
        web_sid: str,
        *,
        delete_persisted: bool = False,
        persisted_uid: Optional[str] = None,
    ) -> bool:
        with self._lock:
            user = self._take_locked(web_sid)
        if user is None:
            return False
        self._dispose(user, delete_persisted=delete_persisted, persisted_uid=persisted_uid)
        return True

    def _dispose(
        self, user: WebUser, *, delete_persisted: bool = False, persisted_uid: Optional[str] = None,
    ) -> None:
        # May wait for an outstanding request, heartbeat thread, or socket.
        # Never hold the multi-account map lock, including an outer RLock.
        with user.lock:
            try:
                user.stop_heartbeat()
            except Exception:
                pass
            if delete_persisted:
                try:
                    user.delete_persisted(persisted_uid)
                except OSError:
                    pass
            if user.pending_until is not None and self.pending_expire_callback is not None:
                threading.Thread(
                    target=self.pending_expire_callback, args=(user,),
                    name="bbw-pending-login-cleanup", daemon=True,
                ).start()
                return
        close_web_runtime(user.app, user.native)

    def purge_expired(self) -> int:
        now = time.time()
        with self._lock:
            expired = [
                self._take_locked(sid)
                for sid, user in list(self.users.items())
                if now - user.last_seen > self.ttl_sec
                or (user.pending_until is not None and now >= user.pending_until)
            ]
        for user in expired:
            if user is not None:
                self._dispose(user)
        return len(expired)

    def list_public(self) -> List[Dict[str, Any]]:
        self.purge_expired()
        with self._lock:
            users = tuple(self.users.values())
        return [u.public() for u in users if not u.runtime_retired]

    def close(self) -> None:
        """Stop all background work without serializing credentials on shutdown."""
        with self._lock:
            self._closed = True
            for sid in list(self._restores):
                self._finish_restore(sid, None)
            users = [self._take_locked(sid) for sid in list(self.users)]
        for user in users:
            if user is not None:
                self._dispose(user)

    def login_password(
        self,
        web_sid: Optional[str],
        phone: str,
        password: str,
        *,
        label: str = "",
        start_hb: Optional[bool] = None,
        deadline: Optional[float] = None,
    ) -> WebUser:
        """Log in, then rotate the browser SID before returning it."""
        if deadline is not None and time.monotonic() >= deadline:
            raise ProviderUnavailable("password login deadline exceeded", upstream_status=-1)
        # Authentication always has an isolated runtime. The outer login
        # transaction owns revocation of the old SID after durable completion.
        user = self.create(label=label or phone)
        with user.lock:
            try:
                # stable device profile per phone
                user.app.set_device(seed=phone)
                client = getattr(user.app, "client", None)
                previous_timeout = getattr(client, "timeout", None)
                # Only the interactive password POST has a longer, absolute
                # deadline. Deduct prechecks and lock wait; never extend other
                # calls or leave the override on the per-user client.
                remaining = deadline - time.monotonic() if deadline is not None else None
                if remaining is not None and remaining <= 0:
                    raise ProviderUnavailable("password login deadline exceeded", upstream_status=-1)
                timeout_changed = False
                if previous_timeout is not None:
                    try:
                        client.timeout = (
                            remaining if remaining is not None
                            else min(float(previous_timeout), self.upstream_auth_timeout_sec)
                        )
                        timeout_changed = True
                    except (TypeError, ValueError, OverflowError, AttributeError):
                        timeout_changed = False
                try:
                    options = {"deadline": deadline} if deadline is not None else {}
                    r = user.app.auth.login_password(phone, password, **options)
                finally:
                    if timeout_changed:
                        client.timeout = previous_timeout
                if deadline is not None and time.monotonic() >= deadline:
                    raise ProviderUnavailable("password login deadline exceeded", upstream_status=-1)
                authenticated = bool(r.ok) and bool(user.app.session.logged_in)
            except httpx.TransportError as e:
                # 协议层已把超时/网络/代理故障折算为 status=-1（走
                # ProviderUnavailable → 允许本地密码回退）。能逃逸到这里
                # 的只剩未折算的传输异常——典型是 RemoteProtocolError：
                # 复用超过 keepalive_expiry 的陈旧 keep-alive 连接被上游
                # 或中间层先行关闭。这是可自愈的瞬态故障，包装为专用
                # 异常向 BFF 传递「可重试、但不触发本地密码回退」的信号，
                # 避免它落入泛化异常路径被呈现为形似密码错误的 400。
                try:
                    user.app.session.password = ""
                except Exception:
                    pass
                self.drop(user.web_sid)
                raise ProviderUpstreamInterrupted(
                    str(e) or "upstream connection interrupted"
                ) from e
            except Exception:
                # An arbitrary adapter exception is not evidence that the
                # upstream is unavailable.  Preserve its type for the BFF's
                # conservative generic-failure path and clean up a provisional
                # runtime before returning control to the caller.
                try:
                    user.app.session.password = ""
                except Exception:
                    pass
                self.drop(user.web_sid)
                raise
            if not authenticated:
                user.app.session.password = ""
                self.drop(user.web_sid)
                try:
                    upstream_status = int(getattr(r, "status", 0) or 0)
                except (TypeError, ValueError, OverflowError):
                    upstream_status = 0
                upstream_code = str(getattr(r, "code", "") or "")
                message = str(
                    getattr(r, "message", "")
                    or upstream_code
                    or str(getattr(r, "raw", "") or "")[:200]
                    or "login failed"
                )
                error_type = (
                    ProviderUnavailable
                    if upstream_status < 0 or 500 <= upstream_status < 600
                    else ProviderAuthenticationRejected
                )
                raise error_type(
                    message,
                    upstream_status=upstream_status,
                    upstream_code=upstream_code,
                )
            # The protocol helper keeps the submitted password for CLI refresh.  The
            # Web process never needs to retain it after the request completes.
            user.app.session.password = ""
            self.rotate_sid(user)
            user.persist()
            do_hb = self.auto_heartbeat if start_hb is None else start_hb
            if do_hb and user.app.session.logged_in:
                user.start_heartbeat(self.heartbeat_interval)
            user.touch()
            return user

    def login_onekey(
        self,
        web_sid: Optional[str],
        phone: str,
        *,
        label: str = "",
        start_hb: Optional[bool] = None,
        request_authorized: bool = False,
    ) -> WebUser:
        if not (self.allow_weak_onekey or request_authorized):
            raise PermissionError("weak one-key login is disabled")
        # Authentication always has an isolated runtime. The outer login
        # transaction owns revocation of the old SID after durable completion.
        user = self.create(label=label or phone)
        with user.lock:
            try:
                user.app.set_device(seed=phone)
                client = getattr(user.app, "client", None)
                previous_timeout = getattr(client, "timeout", None)
                timeout_changed = False
                if previous_timeout is not None:
                    try:
                        client.timeout = min(
                            float(previous_timeout),
                            self.upstream_auth_timeout_sec,
                        )
                        timeout_changed = True
                    except (TypeError, ValueError, OverflowError, AttributeError):
                        timeout_changed = False
                try:
                    r = user.app.auth.login_onekey(phone)
                finally:
                    if timeout_changed:
                        client.timeout = previous_timeout
                authenticated = bool(r.ok) and bool(user.app.session.logged_in)
            except httpx.TransportError as e:
                try:
                    user.app.session.password = ""
                except Exception:
                    pass
                self.drop(user.web_sid)
                raise ProviderUpstreamInterrupted(
                    str(e) or "upstream connection interrupted"
                ) from e
            except Exception:
                try:
                    user.app.session.password = ""
                except Exception:
                    pass
                self.drop(user.web_sid)
                raise
            if not authenticated:
                user.app.session.password = ""
                self.drop(user.web_sid)
                try:
                    upstream_status = int(getattr(r, "status", 0) or 0)
                except (TypeError, ValueError, OverflowError):
                    upstream_status = 0
                upstream_code = str(getattr(r, "code", "") or "")
                message = str(
                    getattr(r, "message", "")
                    or upstream_code
                    or str(getattr(r, "raw", "") or "")[:200]
                    or "onekey login failed"
                )
                error_type = (
                    ProviderUnavailable
                    if upstream_status < 0 or 500 <= upstream_status < 600
                    else ProviderAuthenticationRejected
                )
                raise error_type(
                    message,
                    upstream_status=upstream_status,
                    upstream_code=upstream_code,
                )
            user.app.session.password = ""
            self.rotate_sid(user)
            user.persist()
            do_hb = self.auto_heartbeat if start_hb is None else start_hb
            if do_hb and user.app.session.logged_in:
                user.start_heartbeat(self.heartbeat_interval)
            user.touch()
            return user

    def restore_from_disk(self, uid: str, web_sid: Optional[str] = None) -> Optional[WebUser]:
        """Attach a previously saved protocol session (uid.json) to a web session."""
        if not self.persist_sessions:
            return None
        path = _session_path(uid)
        if path is None:
            return None
        if not path.exists():
            return None
        self.purge_expired()
        with _FILE_LOCK:
            data = json.loads(path.read_text(encoding="utf-8"))
            runtime = self.runtime_provider.load_runtime(path)
        sess = runtime.app.session
        if not sess.logged_in:
            close_web_runtime(runtime.app, runtime.native)
            return None
        user = WebUser(
            web_sid=web_sid or self._new_sid(), app=runtime.app, native=runtime.native,
            label=str(getattr(sess, "nickname", "") or uid), persist_sessions=True,
        )
        user.persisted_generation = str(data.get("_generation", ""))
        try:
            if self.auto_heartbeat:
                user.start_heartbeat(self.heartbeat_interval)
            self.put(user)
        except Exception:
            self._dispose(user)
            raise
        return user

    def put(self, user: WebUser) -> None:
        """Publish a fresh generation before releasing the old clients."""
        with self._lock:
            if self._closed or user.runtime_retired:
                raise RuntimeError("cannot register a retired session")
            old = self.users.get(user.web_sid)
            if old is not None and old is not user:
                old.runtime_retired = True
            self.users[user.web_sid] = user
            self._finish_restore(user.web_sid, user)
        if old is not None and old is not user:
            self._dispose(old)

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            now = time.time()
            return {
                "active_web_sessions": len(self.users),
                "pending_logins": sum(
                    1
                    for user in self.users.values()
                    if user.pending_until is not None and user.pending_until > now
                ),
                "ttl_sec": self.ttl_sec,
                "auto_heartbeat": self.auto_heartbeat,
                "persist_sessions": self.persist_sessions,
            }
