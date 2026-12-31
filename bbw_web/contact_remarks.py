"""Owner-only APK contact names. Never feed them into public profile models."""
from __future__ import annotations

import json
import re
from typing import Any, Iterable, Mapping

import httpx

from . import normalize as N
from .account_response import interim_flags, provider_declined
from .profile_service import Reply, account_row, fail, uncertain

PEER = re.compile(r"[1-9][0-9]{0,19}")
INVALID = re.compile(r"[;:\x00-\x1f\x7f\ud800-\udfff\u202a-\u202e\u2066-\u2069]")
MAX_NAME = 24  # Web entry limit; existing longer names are never truncated on write.
RELATION_FLAGS = ("agree", "accepted", "is_agree", "apply_status", "is_friend",
                  "state", "status", "request_state", "request_status")
ACCEPTED = {"1", "true", "accepted", "agreed", "已同意", "好友", "已添加", "已加", "已成为好友"}


def _parse(raw: Any) -> dict[str, str] | None:
    # LaunchActivity splits the account field at semicolons, then colons.
    # Missing/ambiguous data is NOT proof that no previous name exists.
    if raw is None or raw in ("null", ""):
        return {}
    if not isinstance(raw, str) or len(raw) > 200000:
        return None
    names = {}
    for entry in raw.split(";"):
        if not entry:
            continue
        peer, sep, value = entry.partition(":")
        if (not sep or not PEER.fullmatch(peer) or not value.strip() or len(value) > 120
                or INVALID.search(value) or (peer in names and names[peer] != value)):
            return None
        names[peer] = value
    return names


def cached(user: Any, peers: Iterable[str]) -> dict:
    """Display names only; no extra upstream request on the conversation path."""
    session = user.app.session
    owner = str(session.uid)
    memo = getattr(user, "private_remarks", None)
    if isinstance(memo, tuple) and memo[0] == owner:
        names = memo[1]
    else:
        raw = getattr(session, "raw_user", None)
        if not isinstance(raw, dict) or str(raw.get("id")) != owner or "friendsremark" not in raw:
            return {}
        if any(str(raw[key]) != owner for key in ("uid", "userId", "userID", "user_id") if raw.get(key)):
            return {}
        names = _parse(raw["friendsremark"])
    if not names:
        return {}
    visible = {peer: names[peer] for peer in peers if peer in names and peer != owner}
    return {"friend_remarks": visible} if visible else {}


def _current(user: Any, owner: str) -> dict[str, str] | None:
    row = account_row(user.app)
    if owner != str(user.app.session.uid) or "friendsremark" not in row:
        return None
    names = _parse(row["friendsremark"])
    if names is not None:
        user.private_remarks = (owner, names)
    return names


_WRAPPERS = (
    "list", "items", "data", "rows", "records", "result", "json", "json_obj", "users", "userlist",
    "userInfoList", "user_info_list", "applyList", "apply_list", "friendList", "friendsList",
    "friend_list", "friends_list",
)


def valid_envelope(data: Any) -> bool:
    """Validate only envelope decisions. An application row's status may be pending."""
    if provider_declined(data):
        return False
    if not isinstance(data, dict):
        return True
    if interim_flags(data) or any(str(data[key]).strip().lower() not in {"true", "1"}
                                  for key in ("accepted", "submitted") if key in data):
        return False
    return "status" not in data or str(data["status"]).strip().lower() in {"0", "1", "200", "ok", "success"}


def valid_write(data: Any, depth: int = 0) -> bool:
    if depth > 4 or not valid_envelope(data):
        return False
    if isinstance(data, str) and data.strip().startswith(("{", "[")):
        try:
            return valid_write(json.loads(data), depth + 1)
        except (ValueError, RecursionError):
            return False
    if not isinstance(data, dict):
        return not depth or str(data).strip().lower() in {"1", "true", "ok", "success", "t"}
    return all(valid_write(data[key], depth + 1) for key in _WRAPPERS if key in data)


def _collection(data: Any, *, complete: bool, depth: int = 0) -> list[dict[str, Any]] | None:
    """Decode and validate the same wrappers. Never fall back to an unrelated list."""
    if depth > 4:
        return None
    if isinstance(data, str) and data.strip().startswith(("{", "[")):
        try:
            data = json.loads(data)
        except (ValueError, RecursionError):
            return None
    if isinstance(data, list):
        return data
    if not isinstance(data, dict) or not data or not valid_envelope(data):
        return None
    if all(str(key).isascii() and str(key).isdigit() for key in data):
        return list(data.values())
    if complete:
        if any(str(data[key]).strip().lower() not in {"false", "0"}
               for key in ("has_more", "hasMore") if key in data):
            return None
        if any(data.get(key) not in (None, False, "", "0") for key in ("next_page", "nextPage")):
            return None
    # The client may provide both json and its already decoded json_obj.
    rows = None
    for key in _WRAPPERS:
        if key not in data:
            continue
        values = _collection(data[key], complete=complete, depth=depth + 1)
        if values is None or (rows is not None and rows != values):
            return None
        rows = values
    if complete and rows is not None and any(str(data[key]) != str(len(rows))
                                               for key in ("total", "total_count", "totalCount") if key in data):
        return None
    return rows


def friend_rows(result: Any, *, complete: bool = False) -> list[dict[str, Any]] | None:
    """A failed collection is not an empty page or evidence of a relationship."""
    if getattr(result, "status", None) != 200:
        return None
    data = getattr(result, "data", None)
    if data is False and str(result.raw).strip().lower() == "false":
        return []  # Friendsapply0 and getAddFriend's explicit end-of-list sentinel.
    if not getattr(result, "ok", False):
        return None
    rows = _collection(data, complete=complete)
    if rows is None or any(not isinstance(row, dict) or provider_declined(row) for row in rows):
        return None
    return rows


def _friends(app: Any, owner: str) -> set[str] | None:
    """Require the actual accepted relationship. A chat, a pending application,
    a local display name or a public profile alone is never permission to edit.
    """
    try:
        result = app.social.friends()
    except httpx.HTTPError:
        return None
    rows = friend_rows(result, complete=True)
    if rows is None or str(app.session.uid) != owner:
        return None
    return {item["id"] for item in accepted_contacts(rows, owner)}


def _directory_profile(row: dict[str, Any], owner: str) -> dict[str, Any] | None:
    """Native FriendsFragment reads the owner's getAddFriend as UserInfoList[].

    A relationship's id is *not* a user id. Never recover a partial application,
    an identity wrapper or an arbitrary id-only row as a profile.
    """
    peer = str(row.get("id", ""))
    if not PEER.fullmatch(peer) or peer == owner or not PEER.fullmatch(owner):
        return None
    if any(row.get(k) not in (None, "", 0, "0") for k in (
        "apply_id", "applyId", "friend_apply_id", "friendsapply_id", "subid", "relation_id",
        "relationId", "friend_relation_id", "recipient_id", "recipientId", "target_id", "targetId",
        "applicant_id", "apply_uid", "sender_id", "fromUserId", "from_user_id", "toUserId", "to_user_id",
        "from_uid", "to_uid", "owner_id", "ownerId", "direction", "fromid", "from_id",
    )):
        return None
    if row.keys() & {
        "myid", "myId", "yourid", "yourId", "your_id", "friendid", "friendId", "friendsid", "youid",
        "userInfoList", "user", "userInfo", "userinfo", "json_obj", "friend", "applicant", "applyUser",
    }:
        return None
    if any(str(row[k]) != peer for k in ("uid", "userId", "userID", "user_id", "userid", "ID", "Uuid") if k in row):
        return None
    if (interim_flags(row) or
            any(str(row[k]).strip().lower() not in {"0", "false"} for k in
                ("isFriendApply", "is_friend_apply", "is_pending") if row.get(k) not in (None, "")) or
            (row.get("isFriend") not in (None, "") and str(row["isFriend"]).strip().lower() not in ACCEPTED)):
        return None
    # Contacts without a portrait or display name are still real contacts.
    fields = ("nickname", "portrait", "avatar", "age", "gender", "sex", "region", "letters")
    if sum(type(row.get(k)) in (str, int) for k in fields) < 2:
        return None
    profile = N.normalize_user(row)
    if not profile or profile["id"] != peer:
        return None
    return {**profile, "is_friend": True}


def accepted_contacts(rows: Iterable[Any], owner: str, *, directory: bool = False) -> list[dict[str, Any]]:
    """Only a complete directory read accepts direct cards. Writes still require a pair."""
    contacts = []
    for row in rows:
        if not isinstance(row, dict) or provider_declined(row):
            continue
        if row.get("type") not in (None, "", "好友"):
            continue
        # getAddFriend(type=好友) may omit flags. When present ALL of them
        # must agree: a pending or refused row can also contain an old agree=1.
        if any(str(row[key]).strip().lower() not in ACCEPTED
               for key in RELATION_FLAGS if row.get(key) not in (None, "")):
            continue
        if directory and not row.keys() & {"myid", "yourid", "friendid"}:
            profile = _directory_profile(row, owner)
            if profile is not None:
                contacts.append(profile)
            continue
        # v162 myid/yourid and the direct uid/friendid form both identify two
        # parties; never treat the relationship's id as the contact's UID.
        ids = {str(row[key]) for key in ("myid", "yourid", "uid", "friendid") if row.get(key) not in (None, "")}
        if (owner not in ids or len(ids) != 2
                or not any({str(row.get(a)), str(row.get(b))} == ids
                           for a, b in (("myid", "yourid"), ("uid", "friendid")))):
            continue
        peer = next(iter(ids - {owner}))
        if not PEER.fullmatch(peer):
            continue
        if any(str(card[key]) != peer for card in (row.get("userInfoList"), row.get("user"))
               if isinstance(card, dict) for key in ("id", "uid", "userId", "userID", "user_id")
               if card.get(key) not in (None, "")):
            continue
        parsed = N.normalize_friends([row], owner)
        if len(parsed) == 1 and parsed[0].get("id") == peer:
            contacts.append(parsed[0])
    return contacts


def _unavailable() -> Reply:
    return fail("暂时无法核对好友备注，请稍后刷新", 503, "REMARK_UNAVAILABLE")


def read(user: Any, peer: str = "") -> Reply:
    app = user.app
    owner = str(app.session.uid)
    if not app.session.logged_in:
        return fail("请先登录", 401)
    if peer and (not PEER.fullmatch(peer) or peer == owner):
        return fail("请选择一位好友")
    # A freshly opened address book already loaded this list. The write
    # always re-checks the live relationship independently.
    peers = getattr(user, "friend_message_peers", None)
    if not peers or (peer and peer not in peers):
        peers = _friends(app, owner)
    if peers is None:
        return _unavailable()
    if peer and peer not in peers:
        return fail("仅支持已添加的好友，请刷新通讯录", 409, "REMARK_NOT_FRIEND")
    names = _current(user, owner)
    if names is None:
        return _unavailable()
    if peer:
        return {"ok": True, "peer": peer, "remark": names.get(peer, "")}, 200
    return {"ok": True, "friend_remarks": {p: names[p] for p in peers if p in names and p != owner}}, 200


def update(user: Any, data: Mapping[str, Any]) -> Reply:
    app = user.app
    owner = str(app.session.uid)
    if not app.session.logged_in:
        return fail("请先登录", 401)
    peer, old, value = (data.get(k) for k in ("peer", "previous", "remark"))
    if (set(data) != {"peer", "previous", "remark", "confirm_clear"}
            or not isinstance(peer, str) or not PEER.fullmatch(peer) or peer == owner
            or not isinstance(old, str) or len(old) > 120 or not isinstance(value, str)):
        return fail("请检查好友和备注")
    value = value.strip()
    if INVALID.search(value) or len(value.encode("utf-16-le")) > MAX_NAME * 2:
        return fail("备注最多 24 字，不能使用英文冒号、分号或换行")
    if data["confirm_clear"] is not (not value):
        return fail("请确认是否清除备注")
    peers = _friends(app, owner)
    if peers is None:
        return _unavailable()
    if peer not in peers:
        return fail("好友关系已变化，请刷新通讯录", 409, "REMARK_NOT_FRIEND")
    before = _current(user, owner)
    if before is None:
        return _unavailable()
    success = {"ok": True, "peer": peer, "remark": value}
    if before.get(peer, "") == value:
        return {**success, "unchanged": True}, 200
    if before.get(peer, "") != old:
        return fail("备注已在别处修改，请重新读取", 409, "REMARK_CHANGED")
    try:
        result = app.social.set_friend_remark(peer, value)
    except httpx.HTTPError:
        result = None
    if str(app.session.uid) != owner:
        return uncertain("登录状态已变化，请刷新后核对备注")
    # The Android form does not require a structured success body. Read the
    # owner record rather than trusting text or issuing another write.
    after = _current(user, owner)
    if after is not None and after.get(peer, "") == value:
        return success, 200
    if result is not None and (result.status in {400, 403, 409, 422} or str(result.code) in {"400", "403"}):
        return fail("账号服务未允许修改此备注", 409, "REMARK_DENIED")
    return uncertain("暂未确认修改结果，请重新读取备注，不要重复提交")
