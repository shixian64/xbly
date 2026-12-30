"""Personal APK planner. No local substitute for an upstream plan or reward."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import re
import time
from typing import Any, Callable
import uuid

import httpx

from .account_response import provider_declined, write_issue

ZONE = timezone(timedelta(hours=8))
PREFIX = "/api/planner/"
READS = {PREFIX + name for name in ("day", "categories", "statistics")}
WRITES = {PREFIX + name for name in (
    "create", "update", "complete", "delete", "category", "focus/start", "focus/finish", "focus/cancel",
)}
Reply = tuple[dict[str, Any], int]
NONE = "无分类"


class PlanIssue(ValueError):
    def __init__(self, message: str = "暂时无法读取计划，请稍后刷新", status: int = 503):
        self.status = status
        super().__init__(message)


def _today() -> str:
    return datetime.now(ZONE).strftime("%Y%m%d")


def _date(value: Any) -> str:
    try:
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{8}", value):
            raise ValueError
        day = date(int(value[:4]), int(value[4:6]), int(value[6:]))
        if not 2000 <= day.year <= 2100:
            raise ValueError
    except ValueError as exc:
        raise PlanIssue("请选择有效的日期", 400) from exc
    return value


def _text(value: Any, limit: int, *, multiline: bool = False) -> str:
    if not isinstance(value, str) or len(value) > limit or re.search(r"[\x00-\x09\x0b-\x1f\x7f\ud800-\udfff]", value):
        return ""
    if ("\n" in value and not multiline) or len(value.encode("utf-16-le")) > 2 * limit:
        return ""
    return value.strip()


def _number(value: Any, *, digits: int = 12) -> int | None:
    return int(value) if type(value) in (str, int) and re.fullmatch(r"[0-9]{1," + str(digits) + "}", str(value)) else None


def _read(app: Any, call: Callable, *, allow_empty: bool = True) -> Any:
    uid = str(app.session.uid)
    try:
        result = call()
    except httpx.HTTPError as exc:
        raise PlanIssue() from exc
    if result.status != 200 or not uid or str(app.session.uid) != uid:
        raise PlanIssue()
    if allow_empty and result.data is False and result.raw.strip() == "false":
        return []
    if not result.ok or provider_declined(result.data):
        raise PlanIssue()
    data = result.data
    if isinstance(data, dict):
        if not _mine(data, uid):
            raise PlanIssue()
        data = data.get("json_obj", data.get("data", data))
    if provider_declined(data):
        raise PlanIssue()
    return data


def _mine(row: Any, uid: str, *, required: bool = False) -> bool:
    if not isinstance(row, dict) or provider_declined(row):
        return False
    owners = {str(row[k]) for k in ("uid", "userid", "userId", "userID", "user_id") if row.get(k) not in (None, "")}
    return owners == {uid} or (not owners and not required)


def _rows(data: Any, uid: str) -> list[dict]:
    if isinstance(data, dict) and _mine(data, uid):
        data = data.get("list", data.get("items"))
    if (not isinstance(data, list) or len(data) > 1000
            or not all(_mine(row, uid) for row in data)):
        raise PlanIssue()
    return data


def _revision(*fields: Any) -> str:
    return hashlib.sha256(json.dumps(fields, ensure_ascii=True).encode()).hexdigest()[:24]


def _plans(app: Any, day: str) -> list[dict]:
    uid = str(app.session.uid)
    rows = _rows(_read(app, lambda: app.planner.day(day)), uid)
    items = []
    seen = set()
    for row in rows:
        plan_id = str(row.get("id") or "")
        title = _text(row.get("title"), 200)
        end = str(row.get("end_time", ""))
        if (not title or not re.fullmatch(r"[1-9][0-9]{0,19}", plan_id) or plan_id in seen
                or str(row.get("date_ymd", day)) != day or _number(end, digits=13) is None):
            raise PlanIssue("部分计划信息不完整，请刷新后核对")
        seen.add(plan_id)
        category = _text(row.get("type"), 80) or NONE
        description = _text(row.get("description"), 2000, multiline=True)
        supervised = any(row.get(key) not in ("", "0", 0, None) for key in (
            "supervision_user", "supervisor_id", "supervision_id", "order_id",
        ))
        # This service does not edit supervised assignments or their evidence.
        personal = (_mine(row, uid, required=True) and not supervised and str(row.get("date_ymd")) == day)
        has_media = any(row.get(key) not in ("", None, [], "0") for key in ("pictures", "postpicture", "audio"))
        safe_text = bool(
            personal and not has_media and _text(row.get("title"), 48)
            and (row.get("type") in (None, "") or _text(row["type"], 24))
            and (row.get("description") in (None, "") or _text(row["description"], 300, multiline=True))
        )
        items.append({
            "id": plan_id, "title": title, "description": description, "category": category,
            "done": end != "0", "supervised": supervised, "personal": personal, "editable": safe_text,
            "revision": _revision(uid, day, plan_id, end, title, category, description, safe_text),
            "_end": end,
        })
    if str(app.session.uid) != uid:
        raise PlanIssue()
    return items


def _categories(app: Any) -> list[str]:
    uid = str(app.session.uid)
    rows = _rows(_read(app, app.planner.categories), uid)
    return list(dict.fromkeys([NONE] + [
        name for row in rows if (name := _text(row.get("type"), 24)) and name != "新建分类+"
    ]))


def _statistics(app: Any, day: str) -> dict:
    uid = str(app.session.uid)
    stats = None
    try:
        raw = _read(app, app.planner.statistics, allow_empty=False)
        if _mine(raw, uid):
            values = {name: _number(raw.get(name)) for name in (
                "plan_all", "plan_completed", "concentration_all", "concentration_total",
            )}
            if None not in values.values() and values["plan_completed"] <= values["plan_all"]:
                stats = values
    except PlanIssue:
        pass
    sessions = None
    try:
        rows = _rows(_read(app, lambda: app.planner.sessions(day)), uid)
        clean = []
        for row in rows:
            seconds = _number(row.get("during"))
            if not seconds or str(row.get("date_ymd", day)) != day:
                raise PlanIssue()
            clean.append({"title": _text(row.get("title"), 200) or "专注", "seconds": seconds})
        sessions = clean
    except PlanIssue:
        pass
    if (stats is None and sessions is None) or uid != str(app.session.uid):
        raise PlanIssue("统计暂时无法读取，请稍后再试")
    return {"ok": True, "date": day, "totals": stats, "sessions": sessions}


# Preserve the original 24-hour deadline across retries. The decision lock
# normally serializes writes; a late provider reply may outlive its lease.
_FOCUS_TRANSITION = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
if ARGV[2] == '' then return redis.call('DEL', KEYS[1]) end
redis.call('SET', KEYS[1], ARGV[2], 'KEEPTTL')
return 1
"""


class FocusClock:
    """A cross-tab, account-bound stopwatch. No client-supplied progress."""

    def __init__(self, persistence: Any, identity: Any):
        self.redis = persistence.redis
        self.key = f"{persistence.settings.redis_prefix}:personal-focus:{identity.user_id}"
        self.uid = str(identity.upstream_uid)

    def state(self, uid: str) -> dict | None:
        return self._decode(uid, self.redis.get(self.key))

    def _decode(self, uid: str, raw: Any) -> dict | None:
        if self.uid != uid:
            raise PlanIssue("登录状态已变化，请刷新", 409)
        if raw is None:
            return None
        try:
            info = json.loads(raw)
            if (info["uid"] != uid or not re.fullmatch("[a-f0-9]{32}", info["run"])
                    or not re.fullmatch(r"[1-9][0-9]{0,19}", info["id"])
                    or not 300 <= info["target"] <= 7200 or not isinstance(info["start"], int)):
                raise ValueError
            phase = info.get("state", "running")  # existing clocks predate the state field
            now = int(time.time())
            if phase == "running":
                elapsed = max(0, min(now - info["start"], info["target"]))
            elif phase in {"submitting", "pending", "recoverable"}:
                elapsed = info["elapsed"]
                if type(elapsed) is not int or not 300 <= elapsed <= info["target"]:
                    raise ValueError
                # A crashed worker cannot prove whether the request was sent.
                if phase == "submitting" and now - info["submitted_at"] >= 90:
                    phase = "pending"
            else:
                raise ValueError
            return {"run": info["run"], "id": info["id"], "date": _date(info["date"]),
                    "elapsed": elapsed, "target": info["target"], "state": phase}
        except (KeyError, TypeError, ValueError, RecursionError) as exc:
            raise PlanIssue("专注计时暂时无法核对") from exc

    def start(self, uid: str, plan: dict, day: str, minutes: Any) -> dict:
        if uid != self.uid or day != _today() or plan["done"] or not plan["personal"]:
            raise PlanIssue("请选择今日未完成的个人计划", 409)
        if type(minutes) is not int or minutes not in range(5, 121, 5):
            raise PlanIssue("专注时长请选择 5 至 120 分钟", 400)
        info = {"uid": uid, "date": day, "id": plan["id"], "run": uuid.uuid4().hex,
                "start": int(time.time()), "target": minutes * 60}
        if not self.redis.set(self.key, json.dumps(info), nx=True, ex=24 * 3600):
            raise PlanIssue("还有一次专注尚未结束，请先核对计时", 409)
        return {"ok": True, "focus": self.state(uid)}

    def transition(self, uid: str, previous: dict, phase: str | None) -> dict | None:
        raw = self.redis.get(self.key)
        current = self._decode(uid, raw)
        # Every actual transition changes the handle. Only a presentation
        # change (stale 'submitting' shown as 'pending') keeps the same run.
        if not current or current["run"] != previous["run"]:
            raise PlanIssue("本次计时已变化，请刷新核对", 409)
        updated = ""
        if phase:
            info = json.loads(raw)
            # Rotate the confirmation handle: a queued second click on the
            # initial finish button must never count as a manual retry.
            info.update(state=phase, elapsed=previous["elapsed"], run=uuid.uuid4().hex)
            if phase == "submitting":
                info["submitted_at"] = int(time.time())
            updated = json.dumps(info)
        if not self.redis.eval(_FOCUS_TRANSITION, 1, self.key, raw, updated):
            raise PlanIssue("本次计时已变化，请刷新核对", 409)
        return self._decode(uid, updated) if updated else None


def _result(state: str) -> Reply:
    if state == "ok":
        return {"ok": True}, 200
    if state == "declined":
        return {"ok": False, "error": "原服务未接受本次操作，请检查计划内容或状态", "retryable": False}, 409
    return {"ok": False, "pending": True, "error": "结果暂未确认，请刷新核对，不要重复提交",
            "retryable": False}, 202


def _write(call: Callable) -> str:
    try:
        result = call()
    except httpx.HTTPError:
        return "unknown"
    if result.status in {400, 401, 403, 409, 422, 429}:
        return "declined"
    if result.status != 200 or str(result.code) in {"500", "502", "503", "504"}:
        return "unknown"
    if provider_declined(result.data) or not result.ok:
        return "declined" if result.data is False or str(result.code) in {"400", "403", "700"} else "unknown"
    if write_issue(result):
        return "unknown"
    text = str(result.message or "").strip().rstrip("!！。")
    if text in {"保存成功", "记录已保存", "成功", "操作成功", "提交成功", "添加成功", "创建成功", "删除成功"}:
        return "ok"
    if result.data is True or (str(result.code) == "200" and not text):
        return "ok"
    return "unknown"


def _verified(call: Callable, check: Callable[[], bool]) -> Reply:
    state = _write(call)
    if state == "declined":
        return _result(state)
    try:
        confirmed = check()
    except PlanIssue:
        confirmed = False
    return _result("ok" if confirmed else "unknown")


def _validate(request: dict, required: set[str]) -> None:
    if set(request) != required:
        raise PlanIssue("请检查计划字段", 400)


def _item(plans: list[dict], plan_id: str) -> dict:
    plan = next((row for row in plans if row["id"] == plan_id), None)
    if not plan or not plan["personal"]:
        raise PlanIssue("仅可更改当前账号的个人计划，请刷新后再试", 409)
    return plan


def _category(app: Any, value: Any, existing: str = "") -> str:
    name = _text(value, 24)
    if not name or (name not in {NONE, existing} and name not in _categories(app)):
        raise PlanIssue("请选择已有分类", 400)
    return name


def _mutate(app: Any, action: str, data: dict, clock: FocusClock | None) -> Reply:
    uid = str(app.session.uid)
    provider = app.planner
    if action == "category":
        _validate(data, {"category"})
        name = _text(data["category"], 24)
        if not name or name in {NONE, "新建分类+"}:
            raise PlanIssue("请填写 1 至 24 字的分类名", 400)
        if name in _categories(app):
            return {"ok": True, "unchanged": True}, 200
        return _verified(lambda: provider.new_category(name), lambda: name in _categories(app))

    if action.startswith("focus/") and clock is None:
        raise PlanIssue("当前服务不支持专注计时")
    active = clock.state(uid) if clock else None
    if action in {"focus/cancel", "focus/finish"}:
        _validate(data, {"run", "confirm"})
        if not active or data["run"] != active["run"] or data["confirm"] is not True:
            raise PlanIssue("请先核对当前计时", 409)
        if active["state"] == "submitting":
            return _result("unknown")
        if action == "focus/cancel":
            clock.transition(uid, active, None)
            return {"ok": True, "discarded": True}, 200
        if active["state"] == "pending":
            return _result("unknown")
        if active["elapsed"] < 300:
            raise PlanIssue("专注不足 5 分钟，暂不能保存", 409)
        item = _item(_plans(app, active["date"]), active["id"])
        submitting = clock.transition(uid, active, "submitting")
        outcome = _write(lambda: provider.save_focus(item["id"], item["title"], active["elapsed"]))
        phase = {"ok": None, "declined": "recoverable", "unknown": "pending"}[outcome]
        try:
            saved = clock.transition(uid, submitting, phase)
        except PlanIssue:
            # The clock expired or changed while the write was in flight.
            return _result(outcome)
        if phase == "recoverable":
            return {"ok": False, "retryable": False, "focus": saved,
                    "error": "原服务未接受本次记录。计时已冻结，请稍后手动重试或放弃。"}, 409
        return _result(outcome)

    day = _date(data.get("date"))
    if action == "create":
        _validate(data, {"date", "title", "category"})
        title = _text(data["title"], 48)
        if not title:
            raise PlanIssue("请输入 1 至 48 字的计划标题", 400)
        category = _category(app, data["category"])
        def exists() -> bool:
            return any(p["title"] == title and p["category"] == category and p["personal"] for p in _plans(app, day))
        if exists():
            raise PlanIssue("当天已有相同标题和分类的计划", 409)
        return _verified(lambda: provider.create(day, category, title), exists)

    fields = {"complete": {"done"}, "update": {"title", "category", "description"},
              "delete": {"confirm"}, "focus/start": {"minutes"}}
    if action not in fields:
        raise PlanIssue("没有此操作", 404)
    _validate(data, {"date", "id", "revision"} | fields[action])
    plan_id = data["id"]
    if not isinstance(plan_id, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", plan_id):
        raise PlanIssue("请选择当前计划", 400)
    item = _item(_plans(app, day), plan_id)
    if item["revision"] != data["revision"]:
        raise PlanIssue("计划已在别处更改，请先刷新", 409)
    if action == "focus/start":
        return clock.start(uid, item, day, data["minutes"]), 200
    if active and active["id"] == plan_id:
        raise PlanIssue("请先结束这项计划的专注计时", 409)

    def current():
        return _item(_plans(app, day), plan_id)

    if action == "complete":
        done = data["done"]
        if not isinstance(done, bool):
            raise PlanIssue("请选择完成状态", 400)
        if item["done"] == done:
            return {"ok": True, "unchanged": True}, 200
        return _verified(
            lambda: provider.change_completion(plan_id, item["_end"]), lambda: current()["done"] == done,
        )

    if not item["editable"]:
        raise PlanIssue("请在 App 管理含附件或特殊内容的计划", 409)
    if action == "delete":
        if data["confirm"] is not True:
            raise PlanIssue("请先确认删除", 400)
        return _verified(
            lambda: provider.delete(plan_id), lambda: not any(row["id"] == plan_id for row in _plans(app, day)),
        )

    title, description = _text(data["title"], 48), _text(data["description"], 300, multiline=True)
    if not title or not isinstance(data["description"], str) or (data["description"].strip() and not description):
        raise PlanIssue("标题最多 48 字，描述最多 300 字", 400)
    category = _category(app, data["category"], item["category"])
    def matches(row):
        return row["title"] == title and row["category"] == category and row["description"] == description
    if matches(item):
        return {"ok": True, "unchanged": True}, 200
    return _verified(
        lambda: provider.edit_text(plan_id, day, category, title, description), lambda: matches(current()),
    )


def handle(user: Any, path: str, *, clock: FocusClock | None, date_arg: str = "", data: dict | None = None) -> Reply:
    app = user.app
    if not app.session.logged_in:
        return {"ok": False, "error": "请先登录"}, 401
    try:
        if clock and str(app.session.uid) != clock.uid:
            raise PlanIssue("登录状态已变化，请刷新", 409)
        if path in WRITES and data is not None:
            return _mutate(app, path[len(PREFIX):], data, clock)
        if path not in READS or data is not None:
            raise PlanIssue("没有此操作", 404)
        if path == PREFIX + "categories":
            return {"ok": True, "categories": _categories(app)}, 200
        today = _today()
        day = _date(date_arg or today)
        if path == PREFIX + "statistics":
            return _statistics(app, day), 200
        items = _plans(app, day)
        for row in items:
            row.pop("_end")
        return {
            "ok": True, "date": day, "today": today, "items": items,
            "timer_available": clock is not None, "focus": clock.state(str(app.session.uid)) if clock else None,
        }, 200
    except PlanIssue as exc:
        return {"ok": False, "error": str(exc), "retryable": False}, exc.status
