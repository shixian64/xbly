"""HTTP protocol engine."""

from __future__ import annotations

import inspect
import json
import math
import mimetypes
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union
from urllib import parse

import httpx

from . import sign
from .receipts import receipt_issue
from .session import Session
from .telemetry import measure_upstream_call

APPLET = "https://applet.banghua.xin/app/index.php"
REDIS = os.getenv("BBW_PROTOCOL_REDIS_URL", APPLET).strip() or APPLET
SMS_URL = "https://applet.banghua.xin/sms_beibeiwu.php"

# Most reads also use POST. Never infer replay safety from a name prefix, a
# caller-provided flag, or a successful response containing user-written text.
_REPLAYABLE_READS = frozenset({
    "getUserAttributesMe1", "getUserAttributes0", "getUserAttributes", "getEtiquetteScoreAndDescription",
    "getMyGiftLists", "getHistoryConversation", "GetAllStickersWithFavorite", "getStickersByKeyWord",
    "getAddFriend", "getBlackListMe", "getMyBlackList", "getFansUser", "getFollowList", "getFollowUser",
    "friendsnewnew", "someonesluntannew", "getMainComment", "getRoomAuth", "getRoomTips", "getRoomTop",
    "getSongList", "getUserRoomInfo", "getKtvMusicList", "getChatCensorship", "getFilterWords",
    "getFilterWordsGroup", "getIllegalWord", "getIllegalWordGroup", "getReferral", "getSlide",
    "getTopic", "getVersion1", "getHotActivityList",
})


def _read_only_request(url: str, fields: dict, method: str) -> bool:
    if method.upper() not in {"GET", "POST"} or {"do", "action"} & fields.keys():
        return False
    query = parse.parse_qs(parse.urlsplit(url).query, keep_blank_values=True)
    actions = query.get("do", [])
    if len(actions) != 1:
        return False
    action = actions[0]
    if action in {"Luntan0", "luntannewnewnew"}:
        return fields.get("type") == "getPostlist"
    return action in _REPLAYABLE_READS


# The Web response hook normally archives raw replies. In particular the
# self-profile can contain a login token and unpublished media references.
_ACCOUNT_PRIVATE_ACTIONS = frozenset({
    "smsVerify0", "SigninOneKeyLogin1", "getUserAttributesMe1", "resetNew", "resetNum",
    "getprivatesetting", "setprivatesetting", "getAllow", "setAllow", "SetNotiContentHide",
    "getUserAlbum", "applyUserAlbum", "cancelUserAlbum", "setUserAlbumAnonymity",
    "getUserAudio", "resetAudio", "getMyUserTagList", "applyMyUserTag",
    "getMBTIById", "feedback", "getAliyunSignature", "fabutiezi1", "ILikeAndLikeMe",
    "getUserAttributes", "getUserAttributes0", "setfriendsremark", "getAddFriend",
    "ReportViolation", "ReportViolationWithMultiImage",
    "addblacklist", "deleteblacklist", "getMyBlackList", "getBlackListMe",
    "getDatePlan", "getPlanTypeByUid", "newPlanType", "drawUpAPlan", "updateAPlan",
    "completePlanById", "deletePlanById", "getAllStatisticsByUid",
    "getConcentrationByUid", "submitConcentration",
})
TXIM_SIGN = "https://applet.banghua.xin/tximsign.php"
RONG_REGISTER = (
    "https://applet.banghua.xin/otherinterface/rongyun/"
    "RongCloudNew/example/User/userregister.php"
)
AGORA_RTC = (
    "https://applet.banghua.xin/otherinterface/agora/sample/"
    "RtcTokenBuilderSampleXiaobei.php"
)
AGORA_RTM = (
    "https://applet.banghua.xin/otherinterface/agora/sample/"
    "RtmTokenBuilderSampleXiaobei.php"
)
FACE_INIT = "https://applet.banghua.xin/otherinterface/aliyun/InitFaceVerify0.php"
FACE_DESC = "https://applet.banghua.xin/otherinterface/aliyun/DescribeFaceVerify0.php"

# Purchase, recharge and client-side membership mutation actions are intentionally
# unavailable.  Read-only membership fields continue to arrive through profile and
# session payloads, so server-issued VIP/SVIP entitlements remain intact.
DISABLED_COMMERCE_ACTIONS = frozenset(
    {
        "addaicoin",
        "alipayaddorder2",
        "alipayaddorder2svipxbxx",
        "alipayaddorder2vipxbxx",
        "buycard",
        "buycoinalipayxbxx",
        "buycoinwechatxbxx",
        "buystoregoodsnew",
        "exchangegroup",
        "fanslevelorder",
        "getcouponlist",
        "getgiftlist",
        "getmysupervisionorder",
        "getnewestcoupon",
        "getstore",
        "getsupervisemeorder",
        "incomeexchangemoney",
        "moneyexchangevip",
        "paychatcall",
        "payunifiedorder2",
        "payunifiedorder2svipxbxx",
        "payunifiedorder2vipxbxx",
        "recommendlevelorder",
        "refundsvipandvip",
        "sendgift1",
        "sendgift2",
        "sendstoregoodsnew",
        "sendvip",
        "sorttovip",
        "supervisorlevelorder",
        "sviptry",
        "viplevelorder",
    }
)


def commerce_action_disabled(action: Any) -> bool:
    return str(action or "").strip().lower() in DISABLED_COMMERCE_ACTIONS


def disabled_commerce_target(url: str) -> str:
    parsed = parse.urlparse(str(url or ""))
    query = parse.parse_qs(parsed.query)
    action = str((query.get("do") or query.get("action") or [""])[0]).strip()
    if commerce_action_disabled(action):
        return action
    if parsed.path.lower().endswith("/alipaybeiyuan2.php"):
        return "alipaybeiyuan2.php"
    return ""


@dataclass(frozen=True)
class MultipartBytes:
    """A server-named, in-memory upload. Never accept client filesystem paths."""

    filename: str
    content: bytes = field(repr=False)

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}\.[A-Za-z0-9]{1,8}", self.filename):
            raise ValueError("invalid upload name")
        if not isinstance(self.content, bytes) or not self.content:
            raise ValueError("missing upload data")


UploadSource = Union[str, Path, MultipartBytes]


@dataclass
class ApiResult:
    ok: bool
    status: int
    raw: str
    data: Any = None
    code: str = ""
    message: str = ""
    extra: str = ""
    kind: str = "unknown"  # json_info / json_other / text / empty / error
    headers: Dict[str, str] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return self.ok

    def write_receipt_issue(self, *, otp: bool = False) -> str:
        """Optional provider-specific signal, distinct from transport success."""
        return receipt_issue(self.data, otp=otp)


def _parse_result(status: int, raw: str, headers: Dict[str, str]) -> ApiResult:
    text = raw if raw is not None else ""
    if status < 0:
        return ApiResult(False, status, text, kind="error", message=text, headers=headers)
    if not text.strip():
        # An empty HTTP 200 only proves that the transport completed.  Several
        # business APIs use an empty body for a rejected/no-op operation, so it
        # must not be promoted to a successful business result globally.
        return ApiResult(
            False,
            status,
            text,
            data=None,
            code="EMPTY_RESPONSE",
            message="empty response; business outcome is unknown",
            kind="empty",
            headers=headers,
        )

    # try JSON
    try:
        data = json.loads(text)
    except Exception:
        # plain text business result
        stripped = text.strip()
        lowered = stripped.lower()
        failure_code = ""
        if lowered in ("false", "no", "null", "none"):
            ok = False
            failure_code = "FALSE_RESPONSE" if lowered in ("false", "no") else "NULL_RESPONSE"
        elif lowered in ("true", "ok", "success", "t"):
            ok = True
        elif any(
            k in stripped
            for k in (
                "成功",
                "设置成功",
                "密码修改成功",
                "提交成功",
                "已关注",
            )
        ):
            ok = True
        elif any(
            k in stripped
            for k in (
                "不足",
                "失败",
                "错误",
                "失效",
                "不可",
                "登录失效",
                "未实名",
            )
        ):
            ok = False
        else:
            # long opaque payloads (word lists, tokens) treat as transport OK
            ok = 200 <= status < 300
        ok = ok and 200 <= status < 300
        return ApiResult(
            ok=ok,
            status=status,
            raw=text,
            data=text,
            code=failure_code,
            message=text[:200],
            kind="text",
            headers=headers,
        )

    transport_ok = 200 <= status < 300

    # JSON booleans/null need explicit handling.  json.loads("false") and
    # json.loads("null") succeed, so the plain-text failure branch above never
    # sees them.  Numeric values and lists, on the other hand, are legitimate
    # payloads used by endpoints such as getReferral and must be preserved.
    if data is None:
        return ApiResult(
            False,
            status,
            text,
            data=None,
            code="NULL_RESPONSE",
            message="null response; business outcome is unknown",
            kind="json_other",
            headers=headers,
        )
    if isinstance(data, bool):
        return ApiResult(
            ok=transport_ok and data,
            status=status,
            raw=text,
            data=data,
            code="" if data else "FALSE_RESPONSE",
            message="" if data else "service returned false",
            kind="json_other",
            headers=headers,
        )
    if isinstance(data, (list, int, float, str)):
        return ApiResult(
            transport_ok,
            status,
            text,
            data=data,
            message="" if transport_ok else f"HTTP {status}",
            kind="json_other",
            headers=headers,
        )

    if not isinstance(data, dict):
        return ApiResult(
            transport_ok,
            status,
            text,
            data=data,
            message="" if transport_ok else f"HTTP {status}",
            kind="json_other",
            headers=headers,
        )

    code = str(data.get("code", data.get("error", "")))
    message = str(data.get("message", data.get("info", "")))
    extra = str(data.get("extra", ""))
    # nested json string
    nested = data.get("json")
    if isinstance(nested, str) and nested.strip().startswith(("{", "[")):
        try:
            data = {**data, "json_obj": json.loads(nested)}
        except Exception:
            pass

    ok = transport_ok and (
        code in ("200", "0", "")
        or data.get("error") == "0"
        or data.get("error") == 0
    )
    if code in ("400", "403", "700", "300"):
        ok = False
    # some success only have message T
    if code == "200" and transport_ok:
        ok = True

    return ApiResult(
        ok=ok,
        status=status,
        raw=text,
        data=data,
        code=code,
        message=message,
        extra=extra,
        kind="json_info",
        headers=headers,
    )


class ProtocolClient:
    def __init__(self, session: Optional[Session] = None, timeout: int = 30):
        self.session = session or Session()
        self.timeout = timeout
        self.last: Optional[ApiResult] = None
        self._http = httpx.Client(
            follow_redirects=True,
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
                keepalive_expiry=45.0,
            ),
            timeout=httpx.Timeout(float(timeout)),
        )
        # Production BFF hooks.  The protocol package remains usable without
        # them by CLI/tests; the Web runtime attaches per-account callbacks.
        self.response_hook: Optional[
            Callable[[Dict[str, Any], ApiResult], None]
        ] = None
        self.reauth_callback: Optional[Callable[..., bool]] = None
        self._reauthing = False
        self._reauth_lock = threading.Lock()

    def close(self) -> None:
        self._http.close()

    @staticmethod
    def _deadline_remaining(deadline: Any) -> Optional[float]:
        if deadline is None:
            return None
        remaining = getattr(deadline, "remaining", None)
        try:
            value = float(remaining() if callable(remaining) else float(deadline) - time.monotonic())
        except (TypeError, ValueError, OverflowError):
            return None
        return value if math.isfinite(value) else None

    def _effective_timeout(self, timeout: Optional[float], deadline: Any) -> float:
        values = [float(self.timeout)]
        if timeout is not None:
            values.append(float(timeout))
        remaining = self._deadline_remaining(deadline)
        if remaining is not None:
            values.append(remaining)
        finite = [value for value in values if math.isfinite(value)]
        return min(finite) if finite else float(self.timeout)

    @staticmethod
    def _split_timeout(total: float) -> httpx.Timeout:
        normalized = max(0.05, float(total))
        return httpx.Timeout(
            connect=min(2.0, normalized),
            read=normalized,
            write=min(5.0, normalized),
            pool=min(1.0, normalized),
        )

    def _run_reauth_callback(
        self,
        *,
        timeout: Optional[float],
        deadline: Any,
    ) -> bool:
        callback = self.reauth_callback
        if callback is None:
            return False
        try:
            parameters = inspect.signature(callback).parameters
        except (TypeError, ValueError):
            return bool(callback())
        accepts_kwargs = any(
            parameter.kind is inspect.Parameter.VAR_KEYWORD
            for parameter in parameters.values()
        )
        kwargs: Dict[str, Any] = {}
        for name, value in (("timeout", timeout), ("deadline", deadline)):
            parameter = parameters.get(name)
            if accepts_kwargs or (
                parameter is not None
                and parameter.kind
                in {
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                    inspect.Parameter.KEYWORD_ONLY,
                }
            ):
                kwargs[name] = value
        return bool(callback(**kwargs))

    # ---- URL helpers ----
    def url(
        self,
        action: str,
        i: str = "999999",
        m: str = "socialchat",
        a: str = "webapp",
    ) -> str:
        if action.startswith("http"):
            return action
        return f"{APPLET}?i={i}&c=entry&a={a}&do={action}&m={m}"

    def redis_url(self, action: str, i: str = "888", m: str = "rediscache") -> str:
        return f"{REDIS}?i={i}&c=entry&a=webapp&do={action}&m={m}"

    # ---- core request ----
    def request(
        self,
        url: str,
        body: Optional[Dict[str, Any]] = None,
        *,
        method: str = "POST",
        multipart: Optional[Dict[str, Any]] = None,
        files: Optional[Dict[str, UploadSource]] = None,
        with_author_sig: bool = False,
        uid: Optional[str] = None,
        token: Optional[str] = None,
        timeout: Optional[float] = None,
        deadline: Any = None,
        _allow_reauth: bool = True,
        follow_redirects: Optional[bool] = None,
    ) -> ApiResult:
        blocked_target = disabled_commerce_target(url)
        candidate_fields = multipart if multipart is not None else body
        if not blocked_target and isinstance(candidate_fields, dict):
            for key in ("do", "action"):
                candidate = candidate_fields.get(key)
                if commerce_action_disabled(candidate):
                    blocked_target = str(candidate)
                    break
        if blocked_target:
            result = ApiResult(
                False,
                403,
                "",
                code="COMMERCE_DISABLED",
                message="购买、充值及会员开通操作已停用",
                kind="error",
            )
            self.last = result
            return result
        uid = uid if uid is not None else self.session.uid
        token = token if token is not None else self.session.token
        hdrs = sign.auth_headers(uid, token, with_author_sig=with_author_sig)
        # prefer session UA (APK-like); fall back to sign default
        ua = getattr(self.session, "user_agent", None)
        if ua:
            hdrs["User-Agent"] = ua

        data: Optional[bytes]
        if files or multipart is not None:
            fields = dict(multipart or body or {})
            data, ctype = self._encode_multipart(fields, files or {})
            hdrs["Content-Type"] = ctype
        else:
            payload = {
                k: "" if v is None else str(v) for k, v in (body or {}).items()
            }
            data = parse.urlencode(payload).encode("utf-8")
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"

        replayable = multipart is None and not files and _read_only_request(url, body or {}, method)
        if not replayable:
            follow_redirects = False
        effective_timeout = self._effective_timeout(timeout, deadline)
        if effective_timeout <= 0:
            result = ApiResult(
                False,
                -1,
                "EXC:interactive deadline exceeded",
                kind="error",
                message="interactive deadline exceeded",
            )
        else:
            try:
                with measure_upstream_call():
                    response = self._http.request(
                        method,
                        url,
                        content=data if method != "GET" else None,
                        headers=hdrs,
                        timeout=self._split_timeout(effective_timeout),
                        follow_redirects=(
                            httpx.USE_CLIENT_DEFAULT if follow_redirects is None else follow_redirects
                        ),
                    )
                raw = response.content.decode("utf-8", errors="replace")
                rh = {k: v for k, v in response.headers.items()}
                result = _parse_result(response.status_code, raw, rh)
            except (httpx.TimeoutException, httpx.NetworkError, httpx.ProxyError) as e:
                # 只有真正的连接/超时/代理层失败才能折算为 status=-1
                # （下游会把 -1 视为「上游不可用」并允许本地密码回退）。
                # 可达服务器返回的畸形响应（RemoteProtocolError 等）和其他
                # 未分类异常必须原样上抛，走不允许回退的通用失败路径。
                result = ApiResult(False, -1, f"EXC:{e}", kind="error", message=str(e))

        self.last = result
        request_meta = {
            "url": url,
            "method": method,
            # Hooks need field names for diagnostics, never local file bytes.
            "field_names": sorted(str(k) for k in (multipart or body or {}).keys()),
            "file_fields": sorted(str(k) for k in (files or {}).keys()),
            "status": result.status,
        }
        if self.response_hook is not None:
            try:
                action = parse.parse_qs(parse.urlsplit(url).query).get("do", [""])[0]
                # Other feeds can embed a full UserInfoList within a card. Do
                # not archive the private address book attached to those rows.
                if (url == SMS_URL or action in _ACCOUNT_PRIVATE_ACTIONS
                        or "friendsremark" in result.raw or "friendstag" in result.raw):
                    observed = ApiResult(
                        result.ok, result.status, "", kind=result.kind,
                        code=result.code if re.fullmatch(r"[0-9]{1,4}", result.code) else "",
                    )
                else:
                    observed = result
                self.response_hook(request_meta, observed)
            except Exception:
                # Archival/observability must not change protocol outcomes.
                pass

        if (
            _allow_reauth
            and replayable
            and not self._reauthing
            and self.reauth_callback is not None
            and self._looks_auth_expired(result)
        ):
            original_token = str(token or "")
            with self._reauth_lock:
                if original_token and str(self.session.token or "") != original_token:
                    refreshed = True
                else:
                    try:
                        self._reauthing = True
                        remaining = self._deadline_remaining(deadline)
                        refreshed = bool(
                            (remaining is None or remaining > 0)
                            and self._run_reauth_callback(
                                timeout=timeout,
                                deadline=deadline,
                            )
                        )
                    except Exception:
                        refreshed = False
                    finally:
                        self._reauthing = False
            if refreshed:
                return self.request(
                    url,
                    body,
                    method=method,
                    multipart=multipart,
                    files=files,
                    with_author_sig=with_author_sig,
                    uid=None,
                    token=None,
                    timeout=timeout,
                    deadline=deadline,
                    _allow_reauth=False,
                    follow_redirects=follow_redirects,
                )
        return result

    @staticmethod
    def _looks_auth_expired(result: ApiResult) -> bool:
        """Conservatively recognize an expired login without retrying business 403s."""
        if int(result.status or 0) == 401:
            return True
        if result.ok:
            return False
        if str(result.code) == "401":
            return True
        text = str(result.message or "").lower()
        return any(
            marker in text
            for marker in (
                "登录失效",
                "登录已失效",
                "请先登录",
                "尚未登录",
                "token失效",
                "token expired",
                "invalid token",
                "not logged in",
            )
        )

    def _encode_multipart(
        self, fields: Dict[str, Any], files: Dict[str, UploadSource]
    ) -> tuple[bytes, str]:
        boundary = f"----BBW{uuid.uuid4().hex}"
        lines: List[bytes] = []
        for k, v in fields.items():
            lines.append(f"--{boundary}\r\n".encode())
            lines.append(
                f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode()
            )
            lines.append(str(v).encode("utf-8"))
            lines.append(b"\r\n")
        for name, source in files.items():
            if isinstance(source, MultipartBytes):
                filename, content = source.filename, source.content
            else:
                p = Path(source)
                filename, content = p.name, p.read_bytes()
            mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            lines.append(f"--{boundary}\r\n".encode())
            lines.append(
                (
                    f'Content-Disposition: form-data; name="{name}"; '
                    f'filename="{filename}"\r\n'
                ).encode()
            )
            lines.append(f"Content-Type: {mime}\r\n\r\n".encode())
            lines.append(content)
            lines.append(b"\r\n")
        lines.append(f"--{boundary}--\r\n".encode())
        return b"".join(lines), f"multipart/form-data; boundary={boundary}"

    # ---- high level call styles ----
    def call(
        self,
        action: str,
        params: Optional[Dict[str, Any]] = None,
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
        **kwargs: Any,
    ) -> ApiResult:
        """Call a short action via socialchat module (startHttp style)."""
        body = dict(params or {})
        body.update(kwargs)
        if action == "receiveHotActivityList":
            # A redirect or a re-login must not re-submit a reward mutation.
            return self.request(
                self.url(action), body, timeout=timeout, deadline=deadline,
                _allow_reauth=False, follow_redirects=False,
            )
        return self.request(self.url(action), body, timeout=timeout, deadline=deadline)

    def call_i888(
        self,
        action: str,
        params: Optional[Dict[str, Any]] = None,
        m: str = "socialchat",
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
        **kwargs: Any,
    ) -> ApiResult:
        body = dict(params or {})
        body.update(kwargs)
        return self.request(
            self.url(action, i="888", m=m),
            body,
            timeout=timeout,
            deadline=deadline,
        )

    def call_redis(
        self,
        action: str,
        params: Optional[Dict[str, Any]] = None,
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
        **kwargs: Any,
    ) -> ApiResult:
        body = dict(params or {})
        body.update(kwargs)
        return self.request(
            self.redis_url(action),
            body,
            timeout=timeout,
            deadline=deadline,
        )

    def call_url(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
        **kwargs: Any,
    ) -> ApiResult:
        body = dict(params or {})
        body.update(kwargs)
        return self.request(url, body, timeout=timeout, deadline=deadline)

    def call_multipart(
        self,
        action: str,
        fields: Dict[str, Any],
        files: Optional[Dict[str, UploadSource]] = None,
        **url_kw: Any,
    ) -> ApiResult:
        return self.request(
            self.url(action, **url_kw) if not action.startswith("http") else action,
            multipart=fields,
            files=files,
        )
