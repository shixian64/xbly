"""Profile / user attributes / reset personal info."""

from __future__ import annotations

from typing import Any, Optional

from .. import sign
from ..client import ApiResult, MultipartBytes, ProtocolClient


class ProfileAPI:
    def __init__(self, client: ProtocolClient):
        self.c = client

    def get_user(
        self,
        user_id: Optional[str] = None,
        lat: str = "0",
        lng: str = "0",
        *,
        timeout: Optional[float] = None,
        deadline: Any = None,
    ) -> ApiResult:
        target = str(user_id or self.c.session.uid or "").strip()
        action = "getUserAttributes0" if target and target != str(self.c.session.uid or "") else "getUserAttributes"
        call_options = {}
        if timeout is not None:
            call_options["timeout"] = timeout
        if deadline is not None:
            call_options["deadline"] = deadline
        return self.c.call(
            action,
            userId=target,
            latitude=lat,
            longitude=lng,
            **call_options,
        )

    def get_user0(self, user_id: Optional[str] = None, lat: str = "0", lng: str = "0") -> ApiResult:
        return self.c.call(
            "getUserAttributes0",
            userId=user_id or self.c.session.uid,
            latitude=lat,
            longitude=lng,
        )

    def get_me(
        self,
        phonebrand: str = "Android",
        pushregid: str = "bbw_protocol",
        version_code: str = sign.VERSION_CODE,
        *,
        timeout: Optional[float] = None,
    ) -> ApiResult:
        # This is a read, not a login. Only the caller can decide which
        # returned record represents this account; never refresh credentials.
        return self.c.call(
            "getUserAttributesMe1",
            userId=self.c.session.uid,
            timeout=timeout,
            phonebrand=phonebrand,
            pushregid=pushregid,
            version_code=version_code,
        )

    def reset_num(self, type_: str = "昵称") -> ApiResult:
        return self._account_request("resetNum", {"uid": self.c.session.uid, "type": type_}, timeout=6)

    def reset_nickname(self, nickname: str) -> ApiResult:
        r = self.reset_personal(nickname, type_="昵称设置")
        if r.status == 200 and r.ok and r.raw.strip().rstrip("!！。") == "设置成功":
            self.c.session.nickname = nickname
        return r

    def _reset_fields(self, title: str) -> dict[str, str]:
        # v162 OkHttpInstance.resetPersonalInfo: userID (capital D).
        uid = self.c.session.uid
        return {"sign": sign.sign_token(uid), "type": title, "userID": uid}

    def reset_portrait(self, jpeg: bytes) -> ApiResult:
        return self.c.request(
            self.c.url("resetNew"), multipart=self._reset_fields("头像设置"),
            files={"userPortrait": MultipartBytes("portrait.jpg", jpeg)},
            _allow_reauth=False, follow_redirects=False,
        )

    def reset_personal(
        self, value: str, type_: str = "昵称设置", as_form: bool = False
    ) -> ApiResult:
        if type_ == "头像设置":
            raise ValueError("头像需要图片文件")
        fields = {**self._reset_fields(type_), "value": value}
        return self.c.request(
            self.c.url("resetNew"), body=fields if as_form else None,
            multipart=None if as_form else fields, _allow_reauth=False, follow_redirects=False,
        )

    def reset_name(self, value: str) -> ApiResult:
        return self.c.call("resetName", uid=self.c.session.uid, value=value)

    def update_location_ip(self) -> ApiResult:
        return self.c.call("UpdatelocationWithIP")

    def update_location_tencent(self, **params: Any) -> ApiResult:
        return self.c.call("UpdatelocationTencent", params)

    def set_allow_call(self, **params: Any) -> ApiResult:
        return self.c.call("SetAllowCall", params)

    def set_privacy(self, **params: Any) -> ApiResult:
        return self.c.request(
            self.c.url("setprivatesetting"), {**params, "userid": self.c.session.uid},
            _allow_reauth=False, follow_redirects=False,
        )

    def get_privacy(self) -> ApiResult:
        return self._account_request("getprivatesetting", {"userid": self.c.session.uid}, timeout=7)

    def get_visibility(self) -> ApiResult:
        return self._account_request("getAllow", {"uid": self.c.session.uid}, timeout=7)

    def toggle_visibility(self, field: str) -> ApiResult:
        return self.c.request(
            self.c.url("setAllow"), {"uid": self.c.session.uid, "type": field},
            _allow_reauth=False, follow_redirects=False,
        )

    def _account_request(self, action: str, fields: dict[str, str], *, timeout: float = 12) -> ApiResult:
        # These v162 forms get the owner from the authenticated session.
        # A network retry of a write can submit a second application.
        return self.c.request(
            self.c.url(action), fields, timeout=timeout,
            _allow_reauth=False, follow_redirects=False,
        )

    def set_notification_privacy(self, hidden: str) -> ApiResult:
        return self._account_request("SetNotiContentHide", {"noti_content_hide": hidden})

    def get_album(self) -> ApiResult:
        return self._account_request("getUserAlbum", {})

    def submit_album(self, pictures: list[str]) -> ApiResult:
        return self._account_request("applyUserAlbum", {"album": ",".join(pictures)})

    def remove_album(self, album_id: str) -> ApiResult:
        return self._account_request("cancelUserAlbum", {"album_id": album_id})

    def set_album_anonymity(self, value: str) -> ApiResult:
        return self._account_request("setUserAlbumAnonymity", {"check": value})

    def get_audio_review(self) -> ApiResult:
        return self._account_request("getUserAudio", {"uid": self.c.session.uid})

    def set_audio(self, audio: str, seconds: str) -> ApiResult:
        return self._account_request("resetAudio", {"audio": audio, "audio_duration": seconds})

    def available_tags(self) -> ApiResult:
        return self._account_request("getAllUserTagList", {})

    def personal_tags(self) -> ApiResult:
        return self._account_request("getMyUserTagList", {})

    def apply_tag(self, tag: str, pictures: list[str]) -> ApiResult:
        return self._account_request("applyMyUserTag", {"tag": tag, "pictures": ",".join(pictures)})

    def personality(self) -> ApiResult:
        return self._account_request("getMBTIById", {})

    def feedback(self, content: str) -> ApiResult:
        owner = self.c.session
        return self._account_request("feedback", {
            "userID": owner.uid, "sign": sign.sign_token(owner.uid),
            "type": "意见反馈", "nickname": owner.nickname, "portrait": owner.portrait,
            "content": content,
        })

    def etiquette(self) -> ApiResult:
        return self.c.call("getEtiquetteScoreAndDescription")

    def same_identity_card(self) -> ApiResult:
        return self.c.call("GetSameIdentityCard")

    def raw(self, action: str, **params: Any) -> ApiResult:
        return self.c.call(action, params)
