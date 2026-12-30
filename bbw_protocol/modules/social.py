"""Social graph, posts, comments, friends."""

from __future__ import annotations

import re
import time
from typing import Any, Optional

from ..client import ApiResult, MultipartBytes, ProtocolClient


DYNAMIC_TAB_PLATENAMES = {
    "推荐": "精华",
    "附近": "同城",
    "最新": "首页",
    "招募令": "招募令",
    "关注": "关注",
}

MAIN4_FEED_TABS = {"附近", "最新"}


class SocialAPI:
    def __init__(self, client: ProtocolClient):
        self.c = client

    # ---- follow ----
    def follow(self, you: str, quietly: str = "1") -> ApiResult:
        return self.c.call(
            "follow",
            me=self.c.session.uid,
            you=you,
            quietly_follow=quietly,
        )

    def unfollow(self, you: str) -> ApiResult:
        return self.c.call("unfollow", me=self.c.session.uid, you=you)

    def follow_quietly(self, you: str) -> ApiResult:
        return self.c.call("followQuietly", me=self.c.session.uid, you=you)

    def follow_list(self, id_: Optional[str] = None) -> ApiResult:
        return self.c.call("getFollowList", id=id_ or self.c.session.uid)

    def follow_users(self, id_: Optional[str] = None, page: str = "0") -> ApiResult:
        """The first cursor is '0'; continue with the last raw row's subid."""
        return self.c.call(
            "getFollowUser", id=id_ or self.c.session.uid, pageindex=page
        )

    def fans_users(self, id_: Optional[str] = None, page: str = "0") -> ApiResult:
        """Fans and follows use the same subid cursor, not a page counter."""
        return self.c.call(
            "getFansUser", id=id_ or self.c.session.uid, pageindex=page
        )

    # ---- friends ----
    def friend_apply_list(self, page: str = "1", *, timeout: Optional[float] = None) -> ApiResult:
        return self.c.call(
            "Friendsapply0", uid=self.c.session.uid, pageIndex=page,
            **({"timeout": timeout} if timeout is not None else {}),
        )

    def friends(self, type_: str = "好友") -> ApiResult:
        """Return the current user's accepted friend/contact list.

        APK v154 uses ``getAddFriend`` for the address-book style friend tab.  The
        older ``friendsnewnew`` action still exists in the APK, but it is routed
        through a different ``i=99999`` tenant and is no longer the primary UI
        path.
        """
        return self.c.call(
            "getAddFriend",
            uid=self.c.session.uid,
            type=type_,
        )

    def set_friend_remark(self, peer: str, remark: str) -> ApiResult:
        return self.c.request(
            self.c.url("setfriendsremark"),
            {"myid": self.c.session.uid, "friendid": peer, "newRemark": remark},
            timeout=8, _allow_reauth=False, follow_redirects=False,
        )

    def legacy_friends(self) -> ApiResult:
        """Call the legacy v154 friend-list endpoint (``i=99999``)."""
        return self.c.request(
            self.c.url("friendsnewnew", i="99999"),
            {"myid": self.c.session.uid},
        )

    def agree_friend(self, id_: str) -> ApiResult:
        return self.c.call("agreefriend0", id=id_)

    def reject_friend(self, applicant_uid: str) -> ApiResult:
        """Remove the incoming request, never the friendship (Deletefriend0).

        The v162 single-argument deleteFriendNumber action addresses the
        recipient and applicant, not the application row id used by the UI.
        """
        return self.c.call(
            "DeleteFriendsapply", myid=self.c.session.uid, yourid=applicant_uid
        )

    def add_friend(self, target_uid: str, leave_word: str = "") -> ApiResult:
        """Send the standard v154 profile-page friend request.

        The APK names the target ``myid`` and the current account ``yourid``;
        keep that counter-intuitive wire format server-side so browsers only
        submit the target UID and optional application message.
        """

        return self.c.call(
            "addfriend0",
            type="好友",
            room_master_id="0",
            find_friend_id="0",
            audio_friend="",
            audio_during_friend="0",
            myid=target_uid,
            yourid=self.c.session.uid,
            yourwords=leave_word,
            gift_string="[]",
        )

    def delete_friend(self, **params: Any) -> ApiResult:
        return self.c.call("Deletefriend0", params)

    # ---- profile visits ----
    def album_likes(self, kind: str, page: str = "0") -> ApiResult:
        """Read my two v162 interest lists, without looking up any other user."""
        if kind not in {"我喜欢的", "喜欢我的"}:
            raise ValueError("请选择喜欢记录的方向")
        return self.c.request(
            self.c.url("ILikeAndLikeMe"), {"pageindex": page, "type": kind},
            timeout=8, _allow_reauth=False, follow_redirects=False,
        )

    def visits(self, type_: str, page: str = "0", *, timeout: Optional[float] = None) -> ApiResult:
        """Read either "谁看过我" or "我看过谁" from the shared APK action."""
        if type_ not in ("谁看过我", "我看过谁"):
            raise ValueError("type_ must be 谁看过我 or 我看过谁")
        return self.c.call(
            "ISawAndSawMe",
            pageindex=page,
            type=type_,
            **({"timeout": timeout} if timeout is not None else {}),
        )

    def viewed_me(self, page: str = "0", *, timeout: Optional[float] = None) -> ApiResult:
        return self.visits("谁看过我", page, timeout=timeout)

    def i_viewed(self, page: str = "0") -> ApiResult:
        return self.visits("我看过谁", page)

    def record_profile_view(self, yourid: str) -> ApiResult:
        """Record that the current user opened another user's profile.

        The active xbly v154 path posts ``myid=current`` and
        ``yourid=profile target``.  Older APK-derived implementations also sent
        visitor display fields, so retain those optional fields for compatibility
        without reversing the v154 ids.
        """
        params = {
            "myid": self.c.session.uid,
            "yourid": yourid,
        }
        nickname = getattr(self.c.session, "nickname", "") or ""
        portrait = getattr(self.c.session, "portrait", "") or ""
        if nickname:
            params["yournickname"] = nickname
        if portrait:
            params["yourportrait"] = portrait
        return self.c.call("addsawme", params)

    # ---- blacklist ----
    def my_blacklist(self) -> ApiResult:
        return self.c.call("getMyBlackList", uid=self.c.session.uid, timeout=8, deadline=time.monotonic() + 9)

    def blacklist_me(self) -> ApiResult:
        return self.c.call("getBlackListMe", uid=self.c.session.uid)

    def _set_blacklist(self, yourid: str, *, blocked: bool) -> ApiResult:
        owner, peer = str(self.c.session.uid or ""), str(yourid)
        if (not re.fullmatch(r"[1-9][0-9]{0,127}", owner)
                or not re.fullmatch(r"[1-9][0-9]{0,127}", peer) or peer in {owner, "1"}):
            raise ValueError("invalid blacklist user")
        return self.c.request(
            self.c.url("addblacklist" if blocked else "deleteblacklist"),
            {"myid": owner, "yourid": peer}, timeout=8,
            _allow_reauth=False, follow_redirects=False,
        )

    def add_blacklist(self, *, yourid: str) -> ApiResult:
        return self._set_blacklist(yourid, blocked=True)

    def delete_blacklist(self, *, yourid: str) -> ApiResult:
        return self._set_blacklist(yourid, blocked=False)

    # ---- like / post related common ----
    def posts(
        self,
        tab: str = "推荐",
        cursor: str = "1",
        *,
        filter_gender: str = "不限",
        filter_search: str = "",
        filter_property: str = "不限",
        filter_region: str = "不限",
    ) -> ApiResult:
        """Read the v154 Dynamic feed using the APK route for each Web tab.

        The normally reachable ``Main4Activity`` sends 附近/最新 through
        ``Luntan0`` with ``start=1`` on the first request. The APK also retains
        an unreferenced ``dongtai_graph`` whose other categories use
        ``luntannewnewnew``. Keep those categories on their existing route so
        fixing 附近/最新 does not regress the feeds that already return data.
        """
        tab_name = str(tab or "推荐")
        pageindex = str(cursor or "1")
        platename = DYNAMIC_TAB_PLATENAMES.get(tab_name, tab_name)
        body = {
            "type": "getPostlist",
            "myid": self.c.session.uid,
            "platename": platename,
            "pageindex": pageindex,
            "filter_gender": filter_gender,
            "filter_search": filter_search,
            "filter_property": filter_property,
            "filter_region": filter_region,
        }
        if tab_name in MAIN4_FEED_TABS:
            body = {"start": "1" if pageindex == "1" else "0", **body}
            return self.c.request(self.c.url("Luntan0", i="99999"), body)
        return self.c.request(
            self.c.url("luntannewnewnew", i="999999"),
            body,
        )

    def user_posts(self, authid: Optional[str] = None, page: str = "1") -> ApiResult:
        """Read posts from the v154 ``我的动态`` flow.

        This retained self-management entry uses tenant ``99999``. ``page`` is
        a one-based decimal page number (``1``, ``2``, ...).
        """
        return self.c.request(
            self.c.url("someonesluntannew", i="99999"),
            {
                "myid": self.c.session.uid,
                "authid": authid or self.c.session.uid,
                "pageindex": str(page or "1"),
            },
        )

    def profile_posts(self, authid: str, page: str = "1") -> ApiResult:
        """Read another user's posts from the active v154 profile page."""
        return self.c.request(
            self.c.url("someonesluntannew", i="999999"),
            {
                "myid": self.c.session.uid,
                "authid": authid,
                "pageindex": str(page or "1"),
            },
        )

    def record_post_view(self, postid: str) -> ApiResult:
        """Report the APK ``pv`` event for a visible Dynamic card.

        Loading ``Luntan0``/``luntannewnewnew`` only returns feed data. APK
        v154 separately posts each visible post id to the legacy ``i=99999``
        statistic route; that event is what the server can use to advance the
        "观看动态" task.
        """

        return self.c.request(
            self.c.url("luntanStatistic", i="99999"),
            {
                "uid": self.c.session.uid,
                "type": "pv",
                "postId": str(postid),
            },
            _allow_reauth=False,
            follow_redirects=False,
        )

    def luntan_like(self, postid: str) -> ApiResult:
        return self.c.call("luntanlike", postid=postid)

    def main_comments(
        self,
        postid: str,
        authid: str,
        *,
        hide_comment: str = "0",
        page: str = "1",
    ) -> ApiResult:
        return self.c.call(
            "getMainComment",
            myid=self.c.session.uid,
            authid=authid,
            hide_comment=hide_comment,
            postID=postid,
            pageIndex=page,
        )

    def send_comment(
        self,
        text: str,
        postid: str,
        post_owner: str,
        *,
        main_id: str = "0",
        main_owner: str = "0",
        sub_id: str = "0",
        sub_comment: str = "0",
        author_reply: str = "0",
    ) -> ApiResult:
        return self.c.call(
            "sendComment",
            myID=self.c.session.uid,
            comment_text=text,
            postID=postid,
            postid_user=post_owner,
            mainID=main_id,
            mainID_user=main_owner,
            subID=sub_id,
            subID_comment=sub_comment,
            ifauthreply=author_reply,
        )

    def comment_like(self, comment_id: str, liked: str = "0") -> ApiResult:
        return self.c.call(
            "sendCommentLike",
            myID=self.c.session.uid,
            commentID=comment_id,
            ifauthlike=liked,
        )

    def delete_comment(self, comment_id: str) -> ApiResult:
        return self.c.call("deleteComment", comment_id=comment_id)

    def forbid_comment(self, comment_id: str) -> ApiResult:
        return self.c.call("forbidComment", comment_id=comment_id)

    def delete_post(self, postid: str) -> ApiResult:
        return self.c.call("deletepost", postid=postid)

    def change_post_visibility(self, postid: str, scope: str) -> ApiResult:
        return self.c.call(
            "changeVisibilityScope",
            userid=self.c.session.uid,
            postid=postid,
            visibility_scope=scope,
        )

    def toggle_profile_pin(self, postid: str) -> ApiResult:
        return self.c.call("SetPostUTop", id=postid)

    def publish_post(
        self,
        text: str,
        *,
        title: str = "",
        plate: str = "动态",
        visibility_scope: str = "公开",
        comment_forbid: str = "0",
        hide_comment: str = "0",
        topics: str = "",
        pictures: tuple[str, ...] = (),
        video: Optional[tuple[str, str, int, int, int]] = None,
    ) -> ApiResult:
        params = {
            "authid": self.c.session.uid,
            "visibility_scope": visibility_scope,
            "hide_comment": hide_comment,
            "allow_download": "1",
            "allow_anonymity": "1",
            "posttitle": title,
            "posttext": text,
            "platename": plate,
            "comment_forbid": comment_forbid,
            "post_bg": "",
        }
        if topics:
            params["topicLists"] = topics
        if pictures:
            params["postpicture"] = ",".join(pictures)
        elif video:
            path, cover, width, height, seconds = video
            params.update(postvideo=path, cover=cover, width=str(width), height=str(height), duration=str(seconds))
        # A successful upstream write may still time out locally. Never replay
        # a submission by following a redirect or refreshing the login.
        return self.c.request(
            self.c.url("fabutiezi1"), params, _allow_reauth=False, follow_redirects=False,
        )

    def guangchang_like(self, id_: str) -> ApiResult:
        return self.c.call("guangchanglike", id=id_)

    def report(self, type_: str, itemid: str, reason: str) -> ApiResult:
        return self.c.request(
            self.c.url("ReportViolation", i="888"),
            {"type": type_, "myid": self.c.session.uid, "itemid": itemid, "reason": reason},
            timeout=12, _allow_reauth=False, follow_redirects=False,
        )

    def report_with_evidence(
        self, scene: str, itemid: str, reason: str, images: list[bytes],
    ) -> ApiResult:
        # v162 reportViolationWithImage numbers the multipart parts from zero.
        return self.c.request(
            self.c.url("ReportViolationWithMultiImage", i="888"),
            multipart={"type": scene, "myid": self.c.session.uid, "itemid": itemid, "reason": reason},
            files={f"postpicture{i}": MultipartBytes(f"evidence_{i}.jpg", jpeg)
                   for i, jpeg in enumerate(images)},
            timeout=25, _allow_reauth=False, follow_redirects=False,
        )

    def raw(self, action: str, **params: Any) -> ApiResult:
        return self.c.call(action, params)
