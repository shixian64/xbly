"""Login / register / password / SMS."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from .. import sign
from ..receipts import receipt_issue
from ..client import APPLET, SMS_URL, ApiResult, ProtocolClient


def _accepted_envelope(data: Any, *, verification: bool = False) -> bool:
    return (
        isinstance(data, dict)
        and str(data.get("code")) == "200"
        and not receipt_issue(data, otp=verification)
    )


class AuthAPI:
    def __init__(self, client: ProtocolClient):
        self.c = client

    def _device_fields(
        self,
        phonebrand: Optional[str] = None,
        pushregid: Optional[str] = None,
        version_code: Optional[str] = None,
    ) -> Dict[str, str]:
        s = self.c.session
        return {
            "phonebrand": phonebrand or getattr(s, "phonebrand", None) or "Android",
            "pushregid": pushregid or getattr(s, "pushregid", None) or "bbw_protocol",
            "version_code": version_code
            or getattr(s, "version_code", None)
            or sign.VERSION_CODE,
        }

    def login_password(
        self,
        phone: str,
        password: str,
        *,
        phonebrand: Optional[str] = None,
        pushregid: Optional[str] = None,
        version_code: Optional[str] = None,
        timeout: Optional[float] = None,
        deadline: Any = None,
        target_session: Any = None,
    ) -> ApiResult:
        dev = self._device_fields(phonebrand, pushregid, version_code)
        body = {
            "userAccount": phone,
            "userPassword": password,
            "uniquelogintoken": sign.unique_login_token(self.c.session.uid or "0"),
            **dev,
        }
        call_options: Dict[str, Any] = {}
        if timeout is not None:
            call_options["timeout"] = timeout
        if deadline is not None:
            call_options["deadline"] = deadline
        # A rejected login is not an expired session. Never resend the
        # password through the refresh hook or a 307/308 redirect.
        r = self.c.request(
            self.c.url("signin0"),
            body,
            uid="0",
            token="0",
            _allow_reauth=False,
            follow_redirects=False,
            **call_options,
        )
        remaining = ProtocolClient._deadline_remaining(deadline)
        if remaining is not None and remaining <= 0:
            # httpx read timeouts are per read; a late response must not
            # replace the caller's current authenticated identity.
            return ApiResult(False, -1, "", kind="error", message="password login deadline exceeded")
        applied = self._apply_login_result(r, phone=phone, password=password, target_session=target_session)
        if target_session is not None and r.ok and not applied:
            return ApiResult(False, r.status, "", kind="error", message="unconfirmed login response")
        return r

    def login_onekey(
        self,
        phone: str,
        *,
        version_code: Optional[str] = None,
        phonebrand: Optional[str] = None,
        pushregid: Optional[str] = None,
    ) -> ApiResult:
        """Provider session exchange. Browser sign-in must first verify the SMS code."""
        dev = self._device_fields(phonebrand, pushregid, version_code)
        body = {
            "userAccount": phone,
            "uniquelogintoken": sign.unique_login_token("0"),
            **dev,
        }
        r = self.c.request(
            self.c.url("SigninOneKeyLogin1"), body, uid="0", token="0",
            _allow_reauth=False, follow_redirects=False,
        )
        if r.status != 200 or not r.ok:
            return r
        if not _accepted_envelope(r.data):
            return ApiResult(False, 502, "", kind="error", code="SMS_SESSION_INVALID")
        record = r.data.get("json_obj", r.data)
        uid = str(record.get("id") or "") if isinstance(record, dict) else ""
        if (not uid.isascii() or not uid.isdecimal() or not uid.strip("0") or len(uid) > 20
                or not isinstance(record.get("token"), str)
                or record["token"].strip().lower() in {"", "0", "null", "false", "none"}
                or any(str(part[k]).strip() != uid for part in (record, r.data)
                       for k in ("id", "uid", "userID", "userId", "userid", "user_id") if part.get(k) not in (None, ""))
                or any(str(part.get(k) or "").strip().isdecimal() and str(part[k]).strip() != phone
                       for part in (record, r.data) for k in ("phone", "phoneNumber", "userAccount")
                       if part.get(k) not in ("0", 0))):
            return ApiResult(False, 502, "", kind="error", code="SMS_SESSION_INVALID")
        self._apply_login_result(r, phone=phone)
        return r

    def login_onekey_legacy(self, phone: str) -> ApiResult:
        body = {
            "userAccount": phone,
            "uniquelogintoken": sign.unique_login_token("0"),
        }
        return self.c.request(self.c.url("SigninOneKeyLogin"), body, uid="0", token="0")

    def send_sms(self, phone: str) -> ApiResult:
        return self.c.request(
            SMS_URL, {"phoneNumber": phone}, uid="0", token="0",
            _allow_reauth=False, follow_redirects=False,
        )

    def sms_verify(self, phone: str, code: str) -> ApiResult:
        return self.c.request(
            self.c.url("smsVerify0"), {"phone": phone, "code": code},
            uid="0", token="0", _allow_reauth=False, follow_redirects=False,
        )

    def sms_login(self, phone: str, code: str) -> ApiResult:
        """v162 registration and SMS login use the same verified-phone flow."""
        v = self.sms_verify(phone, code)
        # Never accept the generic transport parser's "ok" as proof of
        # ownership. Both the provider envelope and its HTTP status must match.
        data = v.data if isinstance(v.data, dict) else {}
        if v.status != 200 or not v.ok or not _accepted_envelope(data, verification=True):
            status = v.status
            if status == 200 and not str(data.get("code") or "").isdigit():
                status = 502
            if status == 200 and str(data.get("code")) in {"429", "500", "502", "503", "504"}:
                status = int(data["code"])
            return ApiResult(False, status, "", kind="error", code="SMS_VERIFICATION_FAILED")
        return self.login_onekey(phone)

    def find_password(self, phone: str, new_password: str) -> ApiResult:
        body = {
            "sign": sign.sign_token(phone),
            "userPhone": phone,
            "userPassword": new_password,
        }
        r = self.c.call("findpassword", body)
        if r.ok or "成功" in (r.raw or ""):
            self.c.session.password = new_password
            self.c.session.phone = phone
        return r

    def signup(self, **fields: Any) -> ApiResult:
        return self.c.call("signup", fields)

    def logout(self) -> ApiResult:
        try:
            return self.c.call("logout")
        finally:
            self.c.session.clear_account()

    def unique_login_check(self, myid: Optional[str] = None, token: Optional[str] = None) -> ApiResult:
        uid = myid or self.c.session.uid
        tok = token or sign.unique_login_token(uid)
        return self.c.call("uniquelogin", myid=uid, token=tok)

    def refresh_me(self) -> ApiResult:
        """Re-login with stored password if present, else getUserAttributesMe1."""
        if self.c.session.phone and self.c.session.password:
            return self.login_password(self.c.session.phone, self.c.session.password)
        dev = self._device_fields()
        return self.c.call(
            "getUserAttributesMe1",
            userId=self.c.session.uid,
            **dev,
        )

    def _apply_login_result(
        self, r: ApiResult, phone: str = "", password: str = "", *, target_session: Any = None,
    ) -> bool:
        if not r.ok or not r.data or not isinstance(r.data, dict):
            return False
        user = r.data.get("json_obj")
        if user is None and isinstance(r.data.get("json"), str):
            try:
                user = json.loads(r.data["json"])
            except Exception:
                user = None
        if not isinstance(user, dict):
            # maybe top-level user fields
            if "id" in r.data and "token" in r.data:
                user = r.data
            else:
                return False
        if target_session is not None and (
            str(user.get("id") or "") != str(target_session.uid) or not str(user.get("token") or "").strip()
        ):
            return False
        session = self.c.session if target_session is None else target_session
        session.update_from_user(user, authenticated=True)
        if phone:
            session.phone = phone
        if password and target_session is None:
            session.password = password
        if session.uid and session.uid != "0":
            session.raw_user["uniquelogintoken_local"] = sign.unique_login_token(session.uid)
        return True
