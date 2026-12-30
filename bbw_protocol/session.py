"""Persistent login session for the protocol core (single file / in-memory).

Multi-user web session storage lives in ``bbw_web``, not here.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from tempfile import NamedTemporaryFile
from pathlib import Path
from typing import Any, Dict, Optional

from . import sign


DEFAULT_PATH = Path(__file__).resolve().parent.parent / "session.json"
_SAVED_ACCOUNT_FIELDS = (
    "uid", "token", "phone", "nickname", "user_role", "rp_verify_time", "vip", "svip", "money", "portrait",
)
_CHAT_LOGIN_FIELDS = ("accessToken", "access_token", "user_token", "userToken")


@dataclass
class Session:
    uid: str = "0"
    token: str = field(default="0", repr=False)
    phone: str = ""
    password: str = field(default="", repr=False)
    nickname: str = ""
    user_role: str = ""
    rp_verify_time: str = "0"
    vip: str = "0"
    svip: str = "0"
    money: str = "0"
    portrait: str = ""
    user_sign: str = ""
    login_id: str = ""
    # optional APK-like device fields (protocol fidelity; filled by device helpers)
    phonebrand: str = "Android"
    pushregid: str = "bbw_protocol"
    device_id: str = ""
    version_code: str = sign.VERSION_CODE
    package_name: str = sign.PACKAGE_NAME
    user_agent: str = f"okhttp/4.9.3 beibeiwu/{sign.VERSION_CODE}"
    raw_user: Dict[str, Any] = field(default_factory=dict, repr=False)
    path: str = str(DEFAULT_PATH)
    # Supplied by a successful login or the server's encrypted account store.
    jd_chat_token: str = field(default="", repr=False)

    @property
    def logged_in(self) -> bool:
        return bool(self.uid and self.uid != "0" and self.token and self.token != "0")

    @property
    def is_realname(self) -> bool:
        return bool(self.rp_verify_time and self.rp_verify_time != "0")

    def apply_device(self, profile: Dict[str, str]) -> None:
        """Apply a device profile dict (from ``device.build_device_profile``)."""
        for k in (
            "phonebrand",
            "pushregid",
            "device_id",
            "version_code",
            "package_name",
            "user_agent",
        ):
            if k in profile and profile[k]:
                setattr(self, k, str(profile[k]))

    def device_dict(self) -> Dict[str, str]:
        return {
            "phonebrand": self.phonebrand,
            "pushregid": self.pushregid,
            "device_id": self.device_id,
            "version_code": self.version_code,
            "package_name": self.package_name,
            "user_agent": self.user_agent,
        }

    def update_from_user(self, user: Dict[str, Any], *, authenticated: bool = False) -> None:
        uid = str(user.get("id") or self.uid or "0")
        token = str(user.get("token") or self.token or "0")
        same_owner = self.logged_in and uid == self.uid
        if authenticated or uid != self.uid or token != self.token:
            self.jd_chat_token = ""
        self.uid, self.token = uid, token
        self.raw_user = dict(user)
        for key in _CHAT_LOGIN_FIELDS:
            value = self.raw_user.pop(key, None)
            if (
                authenticated and user.get("id") and user.get("token") and self.logged_in
                and not self.jd_chat_token and isinstance(value, str)
                and value.strip() not in {"", "0", "[REDACTED]"}
            ):
                self.jd_chat_token = value.strip()
        # A partial refresh is not a downgrade. A supplied zero/empty value
        # is authoritative; an absent field can survive only for this owner.
        for name in ("nickname", "user_role", "rp_verify_time", "vip", "svip", "money"):
            if not same_owner or name in user:
                default = "" if name in {"nickname", "user_role"} else "0"
                value = user.get(name)
                setattr(self, name, default if value is None or value == "" else str(value))
        images = ("portrait", "avatar", "headimg", "head_img", "userPortrait")
        if not same_owner or any(key in user for key in images):
            image = next((user[key] for key in images if key in user), None)
            self.portrait = "" if str(image or "") in {"", "0"} else str(image)
        self.user_sign = str(user.get("userSign") or user.get("user_sign") or "")
        self.login_id = str(user.get("login_id") or "")
        phone = user.get("phone")
        if phone and "*" not in str(phone):
            self.phone = str(phone)

    def clear_account(self) -> None:
        """Clear all owner state in place: adapters retain this exact object."""
        fresh = Session(path=self.path, **self.device_dict())
        self.__dict__.clear()
        self.__dict__.update(vars(fresh))

    def save(self, path: Optional[str] = None) -> Path:
        p = Path(path or self.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        data = self.device_dict()
        if self.logged_in:
            data.update({key: getattr(self, key) for key in _SAVED_ACCOUNT_FIELDS})
        tmp = NamedTemporaryFile(mode="w", encoding="utf-8", dir=p.parent, delete=False)
        temporary = Path(tmp.name)
        try:
            with tmp:
                json.dump(data, tmp, ensure_ascii=False, indent=2)
            temporary.replace(p)
        finally:
            temporary.unlink(missing_ok=True)
        self.path = str(p)
        return p

    @classmethod
    def load(cls, path: Optional[str] = None) -> "Session":
        p = Path(path or DEFAULT_PATH)
        if not p.exists():
            return cls(path=str(p))
        data = json.loads(p.read_text(encoding="utf-8"))
        # Old files may contain a password, the entire login response, or
        # even a path. None of those are inputs to a new CLI session.
        allowed = set(cls().device_dict()) | set(_SAVED_ACCOUNT_FIELDS)
        sess = cls(path=str(p), **{k: v for k, v in data.items() if k in allowed})
        if not sess.logged_in:
            sess.clear_account()
        return sess

    def summary(self) -> Dict[str, Any]:
        return {
            "logged_in": self.logged_in,
            "uid": self.uid,
            "nickname": self.nickname,
            "portrait": self.portrait,
            "user_role": self.user_role,
            "rp_verify_time": self.rp_verify_time,
            "is_realname": self.is_realname,
            "vip": self.vip,
            "svip": self.svip,
            "money": self.money,
            "phone": self.phone,
            "token_prefix": (self.token or "")[:24],
            "device": {
                "phonebrand": self.phonebrand,
                "pushregid": (self.pushregid or "")[:12] + "…",
                "device_id": self.device_id,
                "version_code": self.version_code,
            },
        }
