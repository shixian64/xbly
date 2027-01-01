"use strict";

const ADMIN_API_ROOT = "/api/admin";
const ADMIN_ENDPOINTS = Object.freeze({
  login: `${ADMIN_API_ROOT}/login`,
  logout: `${ADMIN_API_ROOT}/logout`,
  me: `${ADMIN_API_ROOT}/me`,
  overview: `${ADMIN_API_ROOT}/overview`,
  totpStart: `${ADMIN_API_ROOT}/totp/start`,
  totpConfirm: `${ADMIN_API_ROOT}/totp/confirm`,
  totpCancel: `${ADMIN_API_ROOT}/totp/cancel`,
  password: `${ADMIN_API_ROOT}/password`,
  credentialUnlock: `${ADMIN_API_ROOT}/credentials/unlock`,
  credentialLock: `${ADMIN_API_ROOT}/credentials/lock`,
  byokModelRunner: `${ADMIN_API_ROOT}/byok-model-runner`,
  byokAccountActions: `${ADMIN_API_ROOT}/byok-account-actions`,
  byokAutonomousAgent: `${ADMIN_API_ROOT}/byok-autonomous-agent`,
  invites: `${ADMIN_API_ROOT}/invites`,
  invitePolicy: `${ADMIN_API_ROOT}/invite-policy`,
  inviteDisable: (inviteId) => `${ADMIN_API_ROOT}/invites/${encodeURIComponent(inviteId)}/disable`,
  users: `${ADMIN_API_ROOT}/users`,
  user: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}`,
  userStatus: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/status`,
  userLogin: `${ADMIN_API_ROOT}/user-login`,
  userMediaQuota: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/media-quota`,
  userMatchPoolOnlineList: (userId) =>
    `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/match-pool-online-list`,
  userNearbyCustomCity: (userId) =>
    `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/nearby-custom-city`,
  userMomentViewTask: (userId) =>
    `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/moment-view-task`,
  userByokModelRunner: (userId) =>
    `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/byok-model-runner`,
  userByokAccountActions: (userId) =>
    `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/byok-account-actions`,
  userByokAutonomousAgent: (userId) =>
    `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/byok-autonomous-agent`,
  userCredentials: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/credentials`,
  userConversations: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/conversations`,
  userMessages: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/messages`,
  userMedia: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/media`,
  userMediaThumbnail: (userId, mediaId) =>
    `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/media/${encodeURIComponent(mediaId)}/thumbnail`,
  userMediaAccess: (userId, mediaId) =>
    `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/media/${encodeURIComponent(mediaId)}/access`,
  userRelationships: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/relationships`,
  userActivities: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/activities`,
  userAgentRuns: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/agent-runs`,
  userAgentActions: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/agent-actions`,
  userAutonomyTasks: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/autonomy-tasks`,
  userRawResponses: (userId) => `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/raw-responses`,
  userRawResponse: (userId, responseId) =>
    `${ADMIN_API_ROOT}/users/${encodeURIComponent(userId)}/raw-responses/${encodeURIComponent(responseId)}`,
  audits: `${ADMIN_API_ROOT}/audits`,
});

const ADMIN_PAGE_LIMIT = 25;
const ADMIN_DETAIL_LIMIT = 50;
const ADMIN_MEBIBYTE = 1024 * 1024;
const CREDENTIAL_DISPLAY_MS = 60 * 1000;
const ADMIN_COMPACT_NAV_QUERY = window.matchMedia("(max-width: 980px)");
const ADMIN_VIEW_META = Object.freeze({
  overview: { label: "运行概览", title: "运行概览" },
  users: { label: "用户管理", title: "用户管理" },
  invites: { label: "邀请码管理", title: "邀请码管理" },
  audit: { label: "审计日志", title: "审计日志" },
  security: { label: "安全与访问", title: "安全与访问" },
});
const ADMIN_USER_TAB_META = Object.freeze({
  profile: { label: "用户概况", countKey: "" },
  messages: { label: "会话与消息", countKey: "messages" },
  media: { label: "媒体资源", countKey: "media" },
  relationships: { label: "关系", countKey: "relationships" },
  activities: { label: "活动", countKey: "activities" },
  agent: { label: "AI 助手记录", countKey: "agent_runs" },
  raw: { label: "原始响应", countKey: "raw_responses" },
  credentials: { label: "登录凭据", countKey: "" },
});
const ADMIN_RELATIONSHIP_KIND_LABELS = Object.freeze({
  friend: "好友",
  friend_request: "好友申请",
  follow: "关注",
  follower: "粉丝",
  blacklist: "黑名单",
  blacklisted_by: "被加入黑名单",
  match: "匹配关系",
  message_peer: "会话联系人",
  profile_view: "我查看过",
  visitor: "访客",
});
const ADMIN_AGENT_RECORD_KIND_META = Object.freeze({
  runs: { label: "模型运行", countKey: "agent_runs" },
  actions: { label: "动作执行", countKey: "agent_actions" },
  tasks: { label: "自治任务", countKey: "autonomy_tasks" },
});
const ADMIN_AGENT_RUN_TYPE_LABELS = Object.freeze({
  connection_test: "连接测试",
  style_analysis: "风格分析",
  reply_draft: "回复草稿",
  reply_send: "生成并发送",
  autonomous_reply: "自治回复",
  autonomous_post: "自治动态",
  autonomous_plan: "自治规划",
});
const ADMIN_AGENT_ACTION_TYPE_LABELS = Object.freeze({
  send_private_message: "发送私信",
  publish_text_post: "发布文字动态",
  follow_user: "关注用户",
  unfollow_user: "取消关注",
});
const ADMIN_AGENT_STATUS_LABELS = Object.freeze({
  queued: "排队中",
  deferred: "已延期",
  leased: "已租约",
  generating: "生成中",
  dispatching: "派发中",
  running: "运行中",
  succeeded: "成功",
  failed: "失败",
  cancelled: "已取消",
  stale: "已失效",
  manual_review: "待人工检查",
});

function defaultDetailFilters() {
  return {
    mediaState: "all",
    relationshipKind: "",
    relationshipState: "",
    activityEventType: "",
    agentRecordKind: "runs",
    agentRecordStatus: "",
    agentRunType: "",
  };
}

const ADMIN_STATE = {
  authenticated: false,
  authGeneration: 0,
  me: null,
  currentView: "overview",
  viewGeneration: 0,
  listRequestGenerations: {},
  appliedFilters: {},
  requestControllers: new Set(),
  pageHidden: document.hidden,
  visibilityRefreshPending: false,
  needsRefresh: false,
  overviewSnapshot: null,
  invitePolicyControl: null,
  byokModelRunnerControl: null,
  byokAccountActionsControl: null,
  byokAutonomousAgentControl: null,
  sidebarCollapsed: false,
  sidebarOpen: false,
  invitePage: 1,
  userPage: 1,
  auditPage: 1,
  selectedUserId: "",
  selectedUser: null,
  selectedUserTab: "profile",
  userDetailGeneration: 0,
  selectedConversation: null,
  userListReturnFocus: null,
  detailPage: 1,
  detailFilters: defaultDetailFilters(),
  unlockUntil: 0,
  unlockReason: "",
  unlockTimer: null,
  pendingCredentialUserId: "",
  pendingRawResponse: null,
  rawDetailVisible: false,
  pendingUserStatus: null,
  pendingUserMediaQuota: null,
  pendingMatchPoolOnlineList: null,
  pendingUserFeature: null,
  pendingInvitePolicy: null,
  pendingByokModelRunnerGlobal: null,
  pendingUserByokModelRunner: null,
  pendingByokAccountActionsGlobal: null,
  pendingUserByokAccountActions: null,
  pendingByokAutonomousAgentGlobal: null,
  pendingUserByokAutonomousAgent: null,
  credentialDisplayTimer: null,
  oneTimeInvite: "",
  totpEnrollment: null,
  totpEnrollmentTimer: null,
};

const ADMIN_FIELD_LABELS = Object.freeze({
  id: "内部编号",
  user_id: "用户内部编号",
  display_name: "显示名称",
  nickname: "昵称",
  username: "管理员账号",
  status: "状态",
  provider: "数据来源",
  upstream_uid: "上游用户编号",
  peer_upstream_uid: "对方上游编号",
  created_at: "创建时间",
  updated_at: "更新时间",
  last_login_at: "最近登录时间",
  disabled_at: "停用时间",
  media_quota_bytes: "媒体额度",
  media_used_bytes: "媒体已用空间",
  media_pending_bytes: "有效上传预留",
  media_quota_limit_bytes: "单用户额度上限",
  chat_retention_days: "普通聊天保存方式",
  match_pool_online_list_enabled: "非匹配主动私信权限",
  nearby_custom_city_enabled: "自定义城市筛选权限",
  moment_view_task_enabled: "浏览任务自动领奖",
  byok_model_runner_enabled: "BYOK 模型运行器权限",
  byok_account_actions_enabled: "模型账号动作执行权限",
  byok_autonomous_agent_enabled: "无人值守运营 Agent 权限",
  invite_code_id: "邀请码记录编号",
  profile: "用户资料",
  device: "设备资料",
  counts: "数据数量",
  sync_enabled: "后台同步状态",
  last_authenticated_at: "最近上游验证时间",
  last_sync_at: "最近同步时间",
  last_message_at: "最近消息时间",
  unread_count: "未读数量",
  direction: "方向",
  message_type: "消息类型",
  body: "消息正文",
  occurred_at: "发生时间",
  retention_expires_at: "保留截止时间",
  original_filename: "原文件名",
  content_type: "内容类型",
  size_bytes: "文件大小",
  kind: "类型",
  started_at: "开始时间",
  ended_at: "结束时间",
  event_type: "事件类型",
  actor_upstream_uid: "行为发起用户编号",
  subject_upstream_uid: "关联用户编号",
  endpoint: "上游接口",
  request_correlation_id: "请求关联编号",
  http_status: "网络状态码",
  received_at: "接收时间",
  expires_at: "失效时间",
  action: "操作",
  actor_type: "操作者类型",
  target_user_id: "目标用户内部编号",
  resource_type: "资源类型",
  resource_id: "资源编号",
  reason: "备注",
  active_admin_sessions: "当前管理员会话",
  active_invites: "可用邀请码",
  invite_required: "需要邀请码登录",
  old_invite_required: "修改前需邀请码",
  new_invite_required: "修改后需邀请码",
  conversations: "已保存会话",
  messages: "已保存消息",
  media: "已保存媒体",
  relationships: "已保存关系",
  activities: "已保存活动",
  raw_responses_active: "保留期内原始响应",
  audit_logs_active: "保留期内审计日志",
  generated_at: "统计生成时间",
});

const HIDDEN_DATA_FIELD_PARTS = Object.freeze([
  "encrypted",
  "cipher",
  "ciphertext",
  "nonce",
  "authentication_tag",
  "password_hash",
  "code_hash",
  "sid_hash",
  "ip_hash",
  "object_key",
  "r2_bucket",
  "credential_key",
  "master_key",
  "private_key",
  "api_key",
  "apikey",
  "x_api_key",
  "client_secret",
  "authorization",
  "cookie",
  "user_sig",
  "usersig",
  "password",
  "token",
  "secret",
  "access_token",
  "refresh_token",
  "login_token",
  "token_encrypted",
  "secret_encrypted",
]);

const $ = (id) => document.getElementById(id);

class AdminApiError extends Error {
  constructor(message, status = 0, data = null) {
    super(message);
    this.name = "AdminApiError";
    this.status = status;
    this.data = data;
  }
}

class AdminAuthExpiredError extends AdminApiError {}

class AdminInputError extends AdminApiError {
  constructor(message, field) {
    super(message);
    this.field = field;
  }
}

function element(tagName, className = "", text = "") {
  const result = document.createElement(tagName);
  if (className) result.className = className;
  if (text !== "" && text !== null && text !== undefined) result.textContent = String(text);
  return result;
}

function adminIcon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "admin-icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#icon-" + name);
  svg.appendChild(use);
  return svg;
}

function isCompactNavigation() {
  return ADMIN_COMPACT_NAV_QUERY.matches;
}

function viewFromHash() {
  const value = String(window.location.hash || "")
    .replace(/^#\/?/, "")
    .split(/[/?]/, 1)[0];
  return Object.prototype.hasOwnProperty.call(ADMIN_VIEW_META, value) ? value : "overview";
}

function setViewHash(view, { replace = false } = {}) {
  const nextHash = `#/${Object.prototype.hasOwnProperty.call(ADMIN_VIEW_META, view) ? view : "overview"}`;
  if (window.location.hash === nextHash) return;
  const url = `${window.location.pathname}${window.location.search}${nextHash}`;
  if (replace) window.history.replaceState(null, "", url);
  else window.history.pushState(null, "", url);
}

function timestamp(value) {
  const date = parseAdminDate(value);
  if (!date) return null;
  const time = document.createElement("time");
  time.dateTime = date.toISOString();
  time.title = adminDateFormat.format(date);
  time.textContent = date.toDateString() === new Date().toDateString() ? adminTimeFormat.format(date) : time.title;
  return time;
}

function markPageUpdated(value = Date.now()) {
  const target = $("admin-page-updated");
  if (!target) return;
  const time = timestamp(value);
  if (time) target.replaceChildren("更新于 ", time);
  else target.textContent = "更新时间未提供";
}

function updateViewContext(view) {
  const meta = ADMIN_VIEW_META[view] || ADMIN_VIEW_META.overview;
  document.title = `${meta.title} - XBLY 管理工作台`;
  // Keep a single live region, beside the heading of the visible page.
  const heading = view === "users" && ADMIN_STATE.selectedUserId
    ? document.querySelector(".admin-detail-header")
    : $("admin-view-" + view).querySelector(".admin-section-header > div");
  const updated = $("admin-page-updated");
  if (updated.parentElement !== heading) heading.appendChild(updated);
}

function setCompactSearch(open) {
  const toggle = $("admin-search-toggle");
  toggle.setAttribute("aria-expanded", String(open));
  const label = open ? "收起用户搜索" : "搜索用户";
  toggle.title = label;
  toggle.setAttribute("aria-label", label);
}

function applyNavigationState() {
  const shell = $("admin-shell");
  const toggle = $("admin-sidebar-toggle");
  const backdrop = $("admin-sidebar-backdrop");
  if (!shell || !toggle || !backdrop) return;
  const compact = isCompactNavigation();
  const modal = compact && ADMIN_STATE.sidebarOpen;
  const sidebar = $("admin-sidebar");
  for (const node of [shell.querySelector(".admin-topbar"), $("admin-content"), document.querySelector(".admin-skip-link")]) {
    node.inert = modal;
  }
  if (modal) {
    sidebar.setAttribute("role", "dialog");
    sidebar.setAttribute("aria-modal", "true");
  } else {
    sidebar.removeAttribute("role");
    sidebar.removeAttribute("aria-modal");
  }
  if (compact) {
    shell.dataset.sidebarOpen = ADMIN_STATE.sidebarOpen ? "true" : "false";
    delete shell.dataset.sidebarCollapsed;
    toggle.title = ADMIN_STATE.sidebarOpen ? "关闭导航" : "打开导航";
    toggle.setAttribute("aria-expanded", ADMIN_STATE.sidebarOpen ? "true" : "false");
    backdrop.hidden = !ADMIN_STATE.sidebarOpen;
    document.body.classList.toggle("admin-navigation-open", ADMIN_STATE.sidebarOpen);
  } else {
    shell.dataset.sidebarCollapsed = ADMIN_STATE.sidebarCollapsed ? "true" : "false";
    delete shell.dataset.sidebarOpen;
    toggle.title = ADMIN_STATE.sidebarCollapsed ? "展开导航" : "收起导航";
    toggle.setAttribute("aria-expanded", ADMIN_STATE.sidebarCollapsed ? "false" : "true");
    backdrop.hidden = true;
    document.body.classList.remove("admin-navigation-open");
  }
  toggle.setAttribute("aria-label", toggle.title);
}

function toggleNavigation() {
  if (isCompactNavigation()) ADMIN_STATE.sidebarOpen = !ADMIN_STATE.sidebarOpen;
  else ADMIN_STATE.sidebarCollapsed = !ADMIN_STATE.sidebarCollapsed;
  applyNavigationState();
  if (ADMIN_STATE.sidebarOpen) {
    const current = $("admin-navigation").querySelector('[aria-current="page"]');
    (current || $("admin-sidebar-close")).focus();
  }
}

function closeCompactNavigation({ restoreFocus = true } = {}) {
  if (!isCompactNavigation() || !ADMIN_STATE.sidebarOpen) return;
  ADMIN_STATE.sidebarOpen = false;
  applyNavigationState();
  if (restoreFocus) $("admin-sidebar-toggle").focus({ preventScroll: true });
}

function primaryCell(primary, secondary = "") {
  const wrapper = element("div", "admin-cell-stack");
  wrapper.appendChild(element("span", "admin-table-primary", textOrDash(primary)));
  if (secondary) {
    const sub = element("span", "admin-table-secondary", secondary);
    sub.title = String(secondary);
    wrapper.appendChild(sub);
  }
  return wrapper;
}

function resultSummaryText(meta, visibleCount, filterDescription = "") {
  const totalText =
    meta.total === null
      ? `本页 ${formatNumber(visibleCount)} 条`
      : `共 ${formatNumber(meta.total)} 条`;
  const cleanFilter = String(filterDescription || "").replace(/^筛选条件：/, "").trim();
  return cleanFilter ? `${totalText} · ${cleanFilter}` : totalText;
}

function textOrDash(value) {
  if (value === null || value === undefined || value === "") return "未提供";
  return String(value);
}

function firstValue(source, keys, fallback = "") {
  if (!source || typeof source !== "object") return fallback;
  for (const key of keys) {
    const value = source[key];
    if (value !== null && value !== undefined && value !== "") return value;
  }
  return fallback;
}

function normalizedFieldName(key) {
  return String(key || "")
    .replace(/([a-z0-9])([A-Z])/g, "$1_$2")
    .replace(/[^a-zA-Z0-9]+/g, "_")
    .toLowerCase();
}

function shouldHideDataField(key) {
  const normalized = normalizedFieldName(key);
  return HIDDEN_DATA_FIELD_PARTS.some((part) => normalized === part || normalized.includes(`${part}_`) || normalized.includes(`_${part}`));
}

function safeDisplayValue(value, depth = 0, seen = new WeakSet()) {
  if (value === null || value === undefined) return value;
  if (typeof value === "string") return value.length > 20000 ? `${value.slice(0, 20000)}\n内容已截断` : value;
  if (typeof value === "number" || typeof value === "boolean") return value;
  if (typeof value !== "object") return String(value);
  if (depth >= 7) return "内容层级过深，已停止展开";
  if (seen.has(value)) return "循环引用已省略";
  seen.add(value);
  if (Array.isArray(value)) {
    return value.slice(0, 200).map((item) => safeDisplayValue(item, depth + 1, seen));
  }
  const result = {};
  Object.entries(value)
    .slice(0, 300)
    .forEach(([key, nested]) => {
      if (!shouldHideDataField(key)) result[key] = safeDisplayValue(nested, depth + 1, seen);
    });
  return result;
}

function safeJson(value) {
  try {
    return JSON.stringify(safeDisplayValue(value), null, 2);
  } catch {
    return "内容无法安全显示";
  }
}

function fieldLabel(key) {
  const normalized = normalizedFieldName(key);
  return ADMIN_FIELD_LABELS[normalized] || String(key || "字段");
}

const adminDateFormat = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
});
const adminTimeFormat = new Intl.DateTimeFormat("zh-CN", {
  hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
});
const adminNumberFormat = new Intl.NumberFormat("zh-CN");

function parseAdminDate(value) {
  if (value == null || value === "") return null;
  let date;
  if (typeof value === "number" || /^\d{10,13}$/.test(String(value))) {
    const numeric = Number(value);
    date = new Date(String(Math.trunc(numeric)).length === 10 ? numeric * 1000 : numeric);
  } else {
    date = new Date(String(value));
  }
  return Number.isNaN(date.getTime()) ? null : date;
}

function formatDate(value) {
  const date = parseAdminDate(value);
  return date ? adminDateFormat.format(date) : textOrDash(value);
}

function formatNumber(value) {
  if (value == null || value === "") return "未提供";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? adminNumberFormat.format(numeric) : textOrDash(value);
}

function formatBytes(value) {
  if (value == null || value === "") return "未提供";
  const bytes = Number(value);
  if (!Number.isFinite(bytes) || bytes < 0) return textOrDash(value);
  const units = ["字节", "千字节", "兆字节", "吉字节", "太字节"];
  let current = bytes;
  let index = 0;
  while (current >= 1024 && index < units.length - 1) {
    current /= 1024;
    index += 1;
  }
  const digits = index === 0 ? 0 : current >= 100 ? 0 : current >= 10 ? 1 : 2;
  return `${Number(current.toFixed(digits))} ${units[index]}`;
}

function formatStatus(value) {
  const raw = String(value || "").trim().toLowerCase();
  const labels = {
    active: "正常",
    enabled: "已启用",
    available: "可使用",
    unavailable: "不可用",
    pending: "等待处理",
    completed: "已完成",
    succeeded: "已成功",
    success: "已成功",
    archived: "已归档",
    disabled: "已停用",
    inactive: "未启用",
    expired: "已过期",
    exhausted: "已用尽",
    used: "已用尽",
    failed: "失败",
    uploading: "上传中",
    deleting: "正在删除",
    delete_failed: "删除失败",
    delete_blocked: "存储桶不匹配",
    error: "异常",
    deleted: "已删除",
    revoked: "已撤销",
    incoming: "接收",
    outgoing: "发送",
  };
  return labels[raw] || textOrDash(value);
}

function formatRelationshipKind(value) {
  const raw = String(value || "").trim().toLowerCase();
  return ADMIN_RELATIONSHIP_KIND_LABELS[raw] || "其他关系";
}

function statusTone(value) {
  const raw = String(value || "").toLowerCase();
  if (["active", "enabled", "available", "completed", "succeeded", "success", "archived"].includes(raw)) return "success";
  if (["pending", "used", "exhausted", "expired", "degraded"].includes(raw)) return "warning";
  if (["disabled", "failed", "error", "deleted", "revoked", "unavailable"].includes(raw)) return "danger";
  return "neutral";
}

function statusBadge(value) {
  const badge = element("span", "admin-status", formatStatus(value));
  badge.dataset.tone = statusTone(value);
  return badge;
}

function safeHttpUrl(value) {
  try {
    if (typeof value !== "string" || !value.trim()) return "";
    const url = new URL(value, window.location.origin);
    return url.protocol === "https:" && !url.username && !url.password ? url.href : "";
  } catch {
    return "";
  }
}

function clearToast() {
  clearTimeout(toast.timer);
  toast.errorLockUntil = 0;
  $("admin-toast").hidden = true;
  $("admin-toast").textContent = "";
}

function toast(message, type = "info", duration = 3200) {
  const target = $("admin-toast");
  if (!target) return;
  const now = Date.now();
  if (
    type !== "error" &&
    !target.hidden &&
    target.dataset.type === "error" &&
    Number(toast.errorLockUntil || 0) > now
  ) {
    return;
  }
  target.textContent = String(message || "操作完成");
  target.dataset.type = type;
  target.setAttribute("role", type === "error" ? "alert" : "status");
  target.hidden = false;
  toast.errorLockUntil = type === "error" ? now + Math.min(1800, duration) : 0;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(clearToast, duration);
}

function localizedAdminMessage(value, fallback = "请求未成功") {
  const message = String(value || "").trim();
  if (!message) return fallback;
  const translations = [
    ["invalid administrator credentials", "管理员账号或密码错误"],
    ["administrator authentication failed", "管理员验证失败"],
    ["administrator bootstrap is incomplete", "管理员初始化尚未完成"],
    ["administrator session is invalid", "管理员会话已失效"],
    ["current administrator password is invalid", "当前管理员密码错误"],
    ["administrator password is invalid", "管理员密码错误"],
    ["current authenticator code is required", "请输入当前身份验证器验证码"],
    ["current authenticator code is invalid", "当前身份验证器验证码错误"],
    ["invalid authenticator code", "身份验证器验证码错误"],
    ["authenticator code is invalid or was already used", "身份验证器验证码错误或已使用"],
    ["credential access is locked", "敏感凭据访问已锁定"],
    ["TOTP must be enabled before credentials can be unlocked", "请先绑定身份验证器"],
    ["TOTP enrollment must be completed or allowed to expire first", "请先完成当前身份验证器绑定，或等待绑定信息失效"],
    ["TOTP enrollment was not started", "身份验证器绑定信息不存在或已经失效"],
    ["TOTP enrollment belongs to another administrator session", "身份验证器绑定已由另一个管理会话接管"],
    ["too many administrator", "管理员验证失败次数过多，请稍后重试"],
    ["administrator login rate limit exceeded", "管理员登录请求过于频繁，请稍后重试"],
    ["administrator API rate limit exceeded", "管理请求过于频繁，请稍后重试"],
    ["another administrator password verification is in progress", "另一个管理员密码验证正在进行，请稍后重试"],
    ["invite expiry must be in the future", "失效时间必须晚于当前时间"],
    ["invitation code was not found", "邀请码不存在"],
    ["user was not found", "用户不存在"],
    ["media object is not available", "媒体当前不可访问"],
  ];
  const lowered = message.toLowerCase();
  const match = translations.find(([source]) => lowered.includes(source.toLowerCase()));
  return match ? match[1] : message;
}

function errorMessage(data, fallback = "请求未成功") {
  if (!data) return fallback;
  if (typeof data === "string") return localizedAdminMessage(data, fallback);
  const detail = data.detail;
  if (typeof detail === "string") return localizedAdminMessage(detail, fallback);
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => item?.msg || item?.message || "").filter(Boolean);
    if (messages.length) return messages.map((message) => localizedAdminMessage(message, fallback)).join("；");
  }
  if (typeof data.message === "string" && data.message) return localizedAdminMessage(data.message, fallback);
  if (typeof data.error === "string" && data.error) return localizedAdminMessage(data.error, fallback);
  if (data.error && typeof data.error === "object") {
    return localizedAdminMessage(data.error.message || data.error.detail, fallback);
  }
  return fallback;
}

async function adminApi(path, options = {}) {
  const authGeneration = ADMIN_STATE.authGeneration;
  const {
    timeout = 15000,
    authOptional = false,
    headers: customHeaders = {},
    ...fetchOptions
  } = options;
  const controller = new AbortController();
  ADMIN_STATE.requestControllers.add(controller);
  const timeoutId = setTimeout(() => controller.abort(), timeout);
  const headers = {
    Accept: "application/json",
    "X-Requested-With": "XMLHttpRequest",
    ...customHeaders,
  };
  const isFormData = typeof FormData !== "undefined" && fetchOptions.body instanceof FormData;
  if (fetchOptions.body !== undefined && fetchOptions.body !== null && !isFormData && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  try {
    const response = await fetch(path, {
      credentials: "include",
      cache: "no-store",
      ...fetchOptions,
      headers,
      signal: controller.signal,
    });
    if (authGeneration !== ADMIN_STATE.authGeneration) {
      throw new AdminAuthExpiredError("管理员会话已变更");
    }
    // Authentication is determined by the status, not the format of a proxy's
    // error page. Check it before reading or parsing the response body.
    if (response.status === 401) {
      if (authOptional) return null;
      handleAuthenticationExpired();
      throw new AdminAuthExpiredError("管理员登录已失效", 401);
    }
    const responseText = await response.text();
    if (authGeneration !== ADMIN_STATE.authGeneration) {
      throw new AdminAuthExpiredError("管理员会话已变更");
    }
    let data = {};
    if (responseText) {
      try {
        data = JSON.parse(responseText);
      } catch {
        throw new AdminApiError(`服务返回了无法识别的内容，状态码 ${response.status}`, response.status);
      }
    }
    if (!response.ok) throw new AdminApiError(errorMessage(data), response.status, data);
    return data;
  } catch (error) {
    if (!(error instanceof AdminAuthExpiredError) && authGeneration !== ADMIN_STATE.authGeneration) {
      throw new AdminAuthExpiredError("管理员会话已变更");
    }
    if (error instanceof AdminApiError) throw error;
    if (error?.name === "AbortError") throw new AdminApiError("请求超时，请稍后重试");
    if (error instanceof TypeError) {
      if (typeof navigator !== "undefined" && navigator.onLine === false) {
        throw new AdminApiError("当前处于离线状态，请检查网络连接后重试");
      }
      throw new AdminApiError("网络连接失败，请稍后重试");
    }
    throw error;
  } finally {
    clearTimeout(timeoutId);
    ADMIN_STATE.requestControllers.delete(controller);
  }
}

function clearFormFeedback(form) {
  const notice = form.querySelector(".admin-form-message");
  if (!notice) return;
  notice.textContent = "";
  delete notice.dataset.type;
  form.querySelectorAll("[aria-errormessage]").forEach((field) => {
    field.removeAttribute("aria-invalid");
    field.removeAttribute("aria-errormessage");
  });
}

// Native dialogs are in the browser's top layer. A toast outside them is inert
// and behind the backdrop regardless of z-index.
function showFormFeedback(form, message, field = null, type = "error") {
  let notice = form.querySelector(".admin-form-message");
  if (!notice) {
    notice = element("p", "admin-form-message");
    notice.id = `${form.id || form.closest("dialog").id}-feedback`;
    form.insertBefore(notice, form.querySelector(".admin-dialog-actions"));
  }
  notice.dataset.type = type;
  notice.setAttribute("role", type === "error" ? "alert" : "status");
  notice.textContent = message;
  if (field && field.form === form) {
    field.setAttribute("aria-invalid", "true");
    field.setAttribute("aria-errormessage", notice.id);
    field.focus();
  }
  notice.scrollIntoView({ block: "nearest" });
}

document.addEventListener("input", (event) => {
  if (event.target.form) clearFormFeedback(event.target.form);
});
document.addEventListener("close", (event) => {
  if (!event.target.matches("dialog") || event.target.open) return;
  clearFormFeedback(event.target);
  event.target.querySelector(".admin-dialog-target")?.remove();
  event.target.removeAttribute("aria-describedby");
}, true);

// Once a write has been sent, dismissing the confirmation cannot cancel it.
// Programmatic cleanup (expiry, page hide) still closes and clears the dialog.
document.addEventListener("cancel", (event) => {
  if (event.target.matches("dialog") && event.target.querySelector('form[method="post"] [data-pending="true"]')) {
    event.preventDefault();
    event.stopImmediatePropagation();
  }
}, true);

async function withPending(button, task) {
  if (!button || button.dataset.pending === "true") return undefined;
  const form = button.form;
  const dialog = form?.closest("dialog");
  const submitting = form?.method === "post" && button.type === "submit";
  const cancel = submitting && dialog ? form.querySelector('[id$="-cancel"]') : null;
  const original = button.textContent;
  if (form) clearFormFeedback(form);
  if (cancel) cancel.disabled = true;
  if (submitting) button.textContent = "正在提交…";
  button.dataset.pending = "true";
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  try {
    return await task();
  } catch (error) {
    if (!(error instanceof AdminAuthExpiredError) && !ADMIN_STATE.pageHidden) {
      const message = error?.message || "操作失败";
      if (form && form.isConnected && !form.closest("[hidden]") && (!dialog || dialog.open)) {
        showFormFeedback(form, message, error?.field);
      } else {
        toast(message, "error", 4200);
      }
    }
    return undefined;
  } finally {
    if (button.isConnected) {
      if (cancel) cancel.disabled = false;
      if (submitting) button.textContent = original;
      button.dataset.pending = "false";
      button.disabled = false;
      button.removeAttribute("aria-busy");
    }
  }
}

function abortAdminRequests() {
  ADMIN_STATE.requestControllers.forEach((controller) => controller.abort());
  ADMIN_STATE.requestControllers.clear();
}

// Pagination and retry must use what produced the visible results, not an
// unfinished edit. Only these three non-credential forms have filter snapshots.
const LIST_FILTERS = ["user", "invite", "audit"];

function readListFilters(scope) {
  const form = $(`admin-${scope}-filter-form`);
  return Object.fromEntries([...new FormData(form)].map(([key, value]) => [key, String(value).trim()]));
}

function applyListFilters(scope) {
  ADMIN_STATE.appliedFilters[scope] = readListFilters(scope);
  $(`admin-${scope}-draft`).hidden = true;
}

function updateFilterDraft(scope) {
  const applied = ADMIN_STATE.appliedFilters[scope] || {};
  $(`admin-${scope}-draft`).hidden = Object.entries(readListFilters(scope))
    .every(([key, value]) => value === (applied[key] || ""));
}

function beginAdminListRequest(list) {
  const generation = (ADMIN_STATE.listRequestGenerations[list] || 0) + 1;
  ADMIN_STATE.listRequestGenerations[list] = generation;
  return {
    list,
    generation,
    authGeneration: ADMIN_STATE.authGeneration,
    viewGeneration: ADMIN_STATE.viewGeneration,
  };
}

function isCurrentAdminListRequest(request) {
  return Boolean(
    ADMIN_STATE.authenticated && !ADMIN_STATE.pageHidden &&
    request.authGeneration === ADMIN_STATE.authGeneration &&
    request.viewGeneration === ADMIN_STATE.viewGeneration &&
    request.generation === ADMIN_STATE.listRequestGenerations[request.list]
  );
}

let mediaThumbnails = null;
let mediaAccessSequence = 0;
let mediaDialogTrigger = null;

function invalidateUserDetailRequests() {
  mediaThumbnails?.stop();
  mediaThumbnails = null;
  ADMIN_STATE.userDetailGeneration += 1;
  return ADMIN_STATE.userDetailGeneration;
}

function captureUserDetailRequest(tab = ADMIN_STATE.selectedUserTab) {
  return {
    generation: ADMIN_STATE.userDetailGeneration,
    userId: String(ADMIN_STATE.selectedUserId || ""),
    tab: String(tab || ""),
  };
}

function beginUserDetailRequest(tab = ADMIN_STATE.selectedUserTab) {
  invalidateUserDetailRequests();
  return captureUserDetailRequest(tab);
}

function isCurrentUserDetailRequest(requestState, { requireUnlocked = false } = {}) {
  return Boolean(
    requestState?.userId &&
      ADMIN_STATE.authenticated &&
      !ADMIN_STATE.pageHidden &&
      ADMIN_STATE.currentView === "users" &&
      requestState.generation === ADMIN_STATE.userDetailGeneration &&
      requestState.userId === ADMIN_STATE.selectedUserId &&
      requestState.tab === ADMIN_STATE.selectedUserTab &&
      (!requireUnlocked || credentialsUnlocked())
  );
}

function clearFieldValues(...ids) {
  ids.forEach((id) => {
    const field = $(id);
    if (field) field.value = "";
  });
}

function clearInputValues(scope = document) {
  scope.querySelectorAll("input, textarea").forEach((input) => {
    if (input instanceof HTMLInputElement && ["checkbox", "radio"].includes(input.type)) input.checked = false;
    else if (!(input instanceof HTMLInputElement && ["submit", "button"].includes(input.type))) input.value = "";
  });
}

function clearOneTimeInvite() {
  ADMIN_STATE.oneTimeInvite = "";
  const field = $("admin-created-invite-code");
  if (field) field.value = "";
  const dialog = $("admin-invite-result-dialog");
  if (dialog?.open) dialog.close();
}

function clearTotpEnrollment() {
  clearTimeout(ADMIN_STATE.totpEnrollmentTimer);
  ADMIN_STATE.totpEnrollmentTimer = null;
  ADMIN_STATE.totpEnrollment = null;
  $("admin-totp-secret").value = "";
  $("admin-totp-uri").value = "";
  $("admin-totp-confirm-code").value = "";
  $("admin-totp-enrollment").hidden = true;
}

function clearCredentialDisplay() {
  clearTimeout(ADMIN_STATE.credentialDisplayTimer);
  ADMIN_STATE.credentialDisplayTimer = null;
  $("admin-credentials-content").replaceChildren();
  const dialog = $("admin-credentials-dialog");
  if (dialog.open) dialog.close();
}

function mediaConversationName(media) {
  const title = String(firstValue(media, ["conversation_title", "conversation_name"], "")).trim();
  if (title) return title;
  const peerUid = String(firstValue(media, ["conversation_peer_upstream_uid", "peer_upstream_uid"], "")).trim();
  if (peerUid) return `与用户 ${peerUid} 的会话`;
  if (media?.conversation_id || media?.upstream_conversation_id) return "未命名会话";
  return "未关联会话";
}

function closeMediaDialog() {
  const preview = $("admin-media-preview");
  if (preview) {
    preview.querySelectorAll("video, audio").forEach((mediaElement) => mediaElement.pause());
    preview.querySelectorAll("img, video, audio").forEach((mediaElement) => {
      mediaElement.removeAttribute("src");
      if (typeof mediaElement.load === "function") mediaElement.load();
    });
    preview.replaceChildren();
    preview.classList.remove("is-full-size");
    preview.removeAttribute("tabindex");
  }
  const zoom = $("admin-media-zoom");
  zoom.hidden = true;
  zoom.onclick = null;
  const title = $("admin-media-title");
  const description = $("admin-media-description");
  if (title) title.textContent = "媒体预览";
  if (description) description.textContent = "";
  const dialog = $("admin-media-dialog");
  if (dialog?.open) dialog.close();
  if (mediaDialogTrigger?.isConnected) mediaDialogTrigger.focus({ preventScroll: true });
  mediaDialogTrigger = null;
}

function openMediaDialog(media, url, expiresIn = 0, trigger = null) {
  closeMediaDialog();
  mediaDialogTrigger = trigger;
  const dialog = $("admin-media-dialog");
  const preview = $("admin-media-preview");
  const title = $("admin-media-title");
  const description = $("admin-media-description");
  const filename = String(firstValue(media, ["original_filename", "filename"], "")).trim();
  const contentType = String(media?.content_type || "").trim().toLowerCase();
  const kind = String(media?.kind || "").trim().toLowerCase();
  const descriptionParts = [`所属会话：${mediaConversationName(media)}`];
  if (contentType) descriptionParts.push(`内容类型：${contentType}`);
  if (Number.isFinite(Number(media?.size_bytes))) {
    descriptionParts.push(`文件大小：${formatBytes(media.size_bytes)}`);
  }
  const ttlSeconds = Number(expiresIn);
  if (Number.isFinite(ttlSeconds) && ttlSeconds > 0) {
    descriptionParts.push(`临时地址约 ${Math.max(1, Math.ceil(ttlSeconds / 60))} 分钟后失效`);
  }
  title.textContent = filename || "媒体预览";
  description.textContent = descriptionParts.join("；");
  dialog.setAttribute("aria-describedby", description.id);

  let previewContent;
  if (contentType.startsWith("image/") || kind === "image") {
    previewContent = document.createElement("img");
    previewContent.alt = filename ? `${filename} 预览` : "媒体内容预览";
    previewContent.referrerPolicy = "no-referrer";
    previewContent.addEventListener("load", () => {
      if (!preview.contains(previewContent)) return;
      if (previewContent.naturalWidth <= previewContent.clientWidth &&
          previewContent.naturalHeight <= previewContent.clientHeight) return;
      const zoom = $("admin-media-zoom");
      zoom.hidden = false;
      zoom.textContent = "原始尺寸";
      zoom.onclick = () => {
        const full = preview.classList.toggle("is-full-size");
        zoom.textContent = full ? "适应窗口" : "原始尺寸";
        if (full) preview.tabIndex = 0;
        else preview.removeAttribute("tabindex");
        preview.scrollTo(0, 0);
      };
    });
  } else if (contentType.startsWith("video/") || kind === "video") {
    previewContent = document.createElement("video");
    previewContent.controls = true;
    previewContent.preload = "metadata";
    previewContent.setAttribute("aria-label", filename ? `${filename} 预览` : "视频内容预览");
  } else if (contentType.startsWith("audio/") || ["audio", "voice"].includes(kind)) {
    previewContent = document.createElement("audio");
    previewContent.controls = true;
    previewContent.preload = "metadata";
    previewContent.setAttribute("aria-label", filename ? `${filename} 预览` : "音频内容预览");
  }

  if (previewContent) {
    previewContent.addEventListener("error", () => {
      if (!previewContent.getAttribute("src") || !preview.contains(previewContent)) return;
      preview.replaceChildren(
        element("p", "admin-media-preview-message", "媒体加载失败，临时地址可能已经失效，请关闭后重试。")
      );
    });
    previewContent.src = url;
    preview.replaceChildren(previewContent);
  } else {
    const fallback = element("div", "admin-media-preview-message");
    fallback.appendChild(element("p", "", "该文件类型暂不支持直接预览。"));
    const link = element("a", "admin-button admin-button-secondary", "在新窗口打开文件");
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.referrerPolicy = "no-referrer";
    fallback.appendChild(link);
    preview.replaceChildren(fallback);
  }
  if (!dialog.open) dialog.showModal();
}

function closeUserStatusDialog() {
  ADMIN_STATE.pendingUserStatus = null;
  clearInputValues($("admin-user-status-form"));
  const dialog = $("admin-user-status-dialog");
  if (dialog.open) dialog.close();
}

function closeUserMediaQuotaDialog() {
  ADMIN_STATE.pendingUserMediaQuota = null;
  clearInputValues($("admin-user-media-quota-form"));
  const dialog = $("admin-user-media-quota-dialog");
  if (dialog.open) dialog.close();
}

function closeAdminUserLoginDialog() {
  clearInputValues($("admin-user-login-form"));
  const dialog = $("admin-user-login-dialog");
  if (dialog.open) dialog.close();
}

function closeMatchPoolOnlineListDialog() {
  ADMIN_STATE.pendingMatchPoolOnlineList = null;
  clearInputValues($("admin-match-pool-online-list-form"));
  const dialog = $("admin-match-pool-online-list-dialog");
  if (dialog.open) dialog.close();
}

function closeUserFeatureDialog() {
  ADMIN_STATE.pendingUserFeature = null;
  clearInputValues($("admin-user-feature-form"));
  const dialog = $("admin-user-feature-dialog");
  if (dialog.open) dialog.close();
}

function closeInvitePolicyDialog() {
  ADMIN_STATE.pendingInvitePolicy = null;
  clearInputValues($("admin-invite-policy-form"));
  const dialog = $("admin-invite-policy-dialog");
  if (dialog?.open) dialog.close();
}

function closeByokModelRunnerGlobalDialog() {
  ADMIN_STATE.pendingByokModelRunnerGlobal = null;
  clearInputValues($("admin-byok-model-runner-global-form"));
  const dialog = $("admin-byok-model-runner-global-dialog");
  if (dialog.open) dialog.close();
}

function closeUserByokModelRunnerDialog() {
  ADMIN_STATE.pendingUserByokModelRunner = null;
  clearInputValues($("admin-user-byok-model-runner-form"));
  const dialog = $("admin-user-byok-model-runner-dialog");
  if (dialog.open) dialog.close();
}

function closeByokAccountActionsGlobalDialog() {
  ADMIN_STATE.pendingByokAccountActionsGlobal = null;
  clearInputValues($("admin-byok-account-actions-global-form"));
  const dialog = $("admin-byok-account-actions-global-dialog");
  if (dialog.open) dialog.close();
}

function closeUserByokAccountActionsDialog() {
  ADMIN_STATE.pendingUserByokAccountActions = null;
  clearInputValues($("admin-user-byok-account-actions-form"));
  const dialog = $("admin-user-byok-account-actions-dialog");
  if (dialog.open) dialog.close();
}

function closeByokAutonomousAgentGlobalDialog() {
  ADMIN_STATE.pendingByokAutonomousAgentGlobal = null;
  clearInputValues($("admin-byok-autonomous-agent-global-form"));
  const dialog = $("admin-byok-autonomous-agent-global-dialog");
  if (dialog.open) dialog.close();
}

function closeUserByokAutonomousAgentDialog() {
  ADMIN_STATE.pendingUserByokAutonomousAgent = null;
  clearInputValues($("admin-user-byok-autonomous-agent-form"));
  const dialog = $("admin-user-byok-autonomous-agent-dialog");
  if (dialog.open) dialog.close();
}

function clearUnlockState() {
  clearInterval(ADMIN_STATE.unlockTimer);
  ADMIN_STATE.unlockTimer = null;
  ADMIN_STATE.unlockUntil = 0;
  ADMIN_STATE.unlockReason = "";
  ADMIN_STATE.pendingCredentialUserId = "";
  ADMIN_STATE.pendingRawResponse = null;
  clearCredentialDisplay();
  if (ADMIN_STATE.rawDetailVisible) {
    ADMIN_STATE.rawDetailVisible = false;
    const container = $("admin-user-detail-content");
    container.replaceChildren(
      element("p", "admin-empty-state", "敏感访问已锁定，请重新验证后查看原始响应内容。")
    );
    $("admin-user-detail-pagination").replaceChildren();
  }
  updateUnlockStatus();
}

function clearDataViewDom() {
  invalidateUserDetailRequests();
  [
    "admin-overview-alerts",
    "admin-overview-metrics",
    "admin-overview-storage",
    "admin-overview-health",
    "admin-overview-jobs",
    "admin-invite-policy-control",
    "admin-invite-table",
    "admin-invite-pagination",
    "admin-user-table",
    "admin-user-pagination",
    "admin-user-detail-content",
    "admin-user-detail-pagination",
    "admin-audit-table",
    "admin-audit-pagination",
    "admin-security-summary",
    "admin-byok-model-runner-control",
    "admin-byok-account-actions-control",
    "admin-byok-autonomous-agent-control",
  ].forEach((id) => $(id)?.replaceChildren());
  ADMIN_STATE.overviewSnapshot = null;
  ADMIN_STATE.invitePolicyControl = null;
  ADMIN_STATE.byokModelRunnerControl = null;
  ADMIN_STATE.byokAccountActionsControl = null;
  ADMIN_STATE.byokAutonomousAgentControl = null;
  ADMIN_STATE.selectedUserId = "";
  ADMIN_STATE.selectedUser = null;
  ADMIN_STATE.selectedConversation = null;
  ADMIN_STATE.userListReturnFocus = null;
  ADMIN_STATE.rawDetailVisible = false;
  clearFieldValues("admin-global-search");
  setCompactSearch(false);
  for (const id of ["admin-user-summary", "admin-invite-summary", "admin-audit-summary",
    "admin-user-detail-title", "admin-user-detail-status", "admin-user-detail-subtitle"]) $(id).textContent = "";
  ADMIN_STATE.selectedUserTab = "profile";
  $("admin-user-tabs").querySelectorAll(".admin-tab-count").forEach((count) => count.remove());
  $("admin-user-detail").hidden = true;
  $("admin-user-list-panel").hidden = false;
}

function clearSensitiveDom({ clearData = true } = {}) {
  document.querySelectorAll(".admin-form-message").forEach((notice) => clearFormFeedback(notice.closest("form")));
  document.querySelectorAll(".admin-dialog-target").forEach((target) => target.remove());
  clearToast();
  clearOneTimeInvite();
  clearTotpEnrollment();
  closeMediaDialog();
  closeUserStatusDialog();
  closeUserMediaQuotaDialog();
  closeAdminUserLoginDialog();
  closeMatchPoolOnlineListDialog();
  closeUserFeatureDialog();
  closeInvitePolicyDialog();
  closeByokModelRunnerGlobalDialog();
  closeUserByokModelRunnerDialog();
  closeByokAccountActionsGlobalDialog();
  closeUserByokAccountActionsDialog();
  closeByokAutonomousAgentGlobalDialog();
  closeUserByokAutonomousAgentDialog();
  clearUnlockState();
  ADMIN_STATE.pendingCredentialUserId = "";
  closeUnlockDialog();
  clearInputValues($("admin-password-form"));
  clearInputValues($("admin-totp-start-form"));
  if (clearData) {
    $("admin-invite-create-form")?.reset();
    setInviteComposer(false);
    ADMIN_STATE.appliedFilters = {};
    LIST_FILTERS.forEach((scope) => {
      $(`admin-${scope}-filter-form`).reset();
      $(`admin-${scope}-draft`).hidden = true;
    });
    clearDataViewDom();
  }
  ADMIN_STATE.pendingRawResponse = null;
}

function resetAdminState() {
  ADMIN_STATE.authGeneration += 1;
  abortAdminRequests();
  clearSensitiveDom({ clearData: true });
  ADMIN_STATE.authenticated = false;
  ADMIN_STATE.me = null;
  ADMIN_STATE.currentView = "overview";
  ADMIN_STATE.sidebarOpen = false;
  ADMIN_STATE.sidebarCollapsed = false;
  ADMIN_STATE.detailFilters = defaultDetailFilters();
  ADMIN_STATE.viewGeneration += 1;
  ADMIN_STATE.invitePage = 1;
  ADMIN_STATE.userPage = 1;
  ADMIN_STATE.auditPage = 1;
  ADMIN_STATE.detailPage = 1;
  ADMIN_STATE.visibilityRefreshPending = false;
  ADMIN_STATE.needsRefresh = false;
  $("admin-identity").textContent = "管理员";
  $("admin-session-status").textContent = "会话未验证";
  applyNavigationState();
}

// Do not expose the form while /me can still replace it or clear typed credentials.
function showAdminScreen(id) {
  $("admin-boot").hidden = true;
  $("admin-login-screen").hidden = id !== "admin-login-screen";
  $("admin-shell").hidden = id !== "admin-shell";
  // There is no navigation to skip on the sign-in and logout-recovery
  // screens. Their first available field or action is already the target.
  document.querySelector(".admin-skip-link").hidden = id !== "admin-shell";
}

function showLogin(message = "") {
  clearInputValues($("admin-login-form"));
  $("admin-login-message").textContent = message;
  showAdminScreen("admin-login-screen");
  if (!document.hidden && !window.matchMedia("(pointer: coarse)").matches) {
    $("admin-username").focus();
  }
}

function showApplication() {
  showAdminScreen("admin-shell");
  $("admin-login-message").textContent = "";
  applyNavigationState();
}

function handleAuthenticationExpired() {
  if (!ADMIN_STATE.authenticated && $("admin-shell").hidden) return;
  resetAdminState();
  showLogin("管理员登录已失效，请重新登录。");
  toast("管理员登录已失效", "error", 4200);
}

function extractAdmin(data) {
  if (!data || typeof data !== "object") return null;
  return data.admin || data.user || data.me || data.data?.admin || data.data?.user || data.data || data;
}

function applyAdminMe(data) {
  const admin = extractAdmin(data);
  if (
    !admin ||
    typeof admin !== "object" ||
    !firstValue(admin, ["username", "id", "admin_id", "admin_user_id"], "")
  ) {
    return false;
  }
  ADMIN_STATE.me = admin;
  ADMIN_STATE.authenticated = true;
  $("admin-identity").textContent = textOrDash(firstValue(admin, ["username", "name"], "管理员"));
  const session = data.session || data.data?.session || {};
  const idle = firstValue(
    admin,
    ["idle_expires_at", "session_idle_expires_at"],
    firstValue(session, ["idle_expires_at"], firstValue(data, ["idle_expires_at"], ""))
  );
  const absolute = firstValue(
    admin,
    ["absolute_expires_at", "session_expires_at"],
    firstValue(session, ["absolute_expires_at"], firstValue(data, ["absolute_expires_at"], ""))
  );
  $("admin-session-status").textContent = absolute
    ? `会话最晚于 ${formatDate(absolute)} 失效`
    : idle
      ? `空闲会话于 ${formatDate(idle)} 失效`
      : "会话已验证";
  const unlockedUntil = firstValue(admin, ["sensitive_unlocked_until", "credentials_unlocked_until"], firstValue(data, ["unlocked_until"], ""));
  if (unlockedUntil && new Date(unlockedUntil).getTime() > Date.now()) {
    setUnlockUntil(unlockedUntil, ADMIN_STATE.unlockReason);
  }
  renderSecurityStatus();
  renderSecuritySummary();
  return true;
}

async function loadAdminMe({
  optional = false,
  expectedAuthGeneration = ADMIN_STATE.authGeneration,
} = {}) {
  const data = await adminApi(ADMIN_ENDPOINTS.me, { authOptional: optional, timeout: 10000 });
  if (expectedAuthGeneration !== ADMIN_STATE.authGeneration) return false;
  if (!data) return false;
  return applyAdminMe(data);
}

function queryString(values) {
  const params = new URLSearchParams();
  Object.entries(values || {}).forEach(([key, value]) => {
    if (value !== "" && value !== null && value !== undefined) params.set(key, String(value));
  });
  const result = params.toString();
  return result ? `?${result}` : "";
}

function extractItems(data) {
  if (Array.isArray(data)) return data;
  if (!data || typeof data !== "object") return [];
  for (const key of ["items", "results", "rows", "records", "list"]) {
    if (Array.isArray(data[key])) return data[key];
  }
  if (Array.isArray(data.data)) return data.data;
  if (data.data && typeof data.data === "object") return extractItems(data.data);
  return [];
}

function paginationMeta(data, fallbackPage, fallbackLimit, itemCount) {
  const nested = data?.pagination || data?.meta || data?.data?.pagination || data?.data?.meta || {};
  const page = Math.max(1, Number(firstValue(data, ["page"], nested.page || fallbackPage)) || fallbackPage);
  const limit = Math.max(1, Number(firstValue(data, ["limit", "page_size"], nested.limit || nested.page_size || fallbackLimit)) || fallbackLimit);
  const totalValue = firstValue(data, ["total", "count"], firstValue(nested, ["total", "count"], ""));
  const total = totalValue === "" ? null : Math.max(0, Number(totalValue) || 0);
  const hasMoreValue = firstValue(data, ["has_more"], firstValue(nested, ["has_more"], ""));
  const hasMore = hasMoreValue === "" ? (total === null ? itemCount >= limit : page * limit < total) : Boolean(hasMoreValue);
  return { page, limit, total, hasMore };
}

async function readAdminListPage(requestState, endpoint, page, filters) {
  // A status change can remove the only record on the last filtered page.
  // Retry at most once, using the submitted filters, never the live form.
  const read = async (requested) => {
    const data = await adminApi(`${endpoint}${queryString({ page: requested, limit: ADMIN_PAGE_LIMIT, ...filters })}`);
    const rows = extractItems(data);
    const meta = paginationMeta(data, requested, ADMIN_PAGE_LIMIT, rows.length);
    if (!rows.length && meta.total === 0) meta.page = 1;
    return { data, rows, meta };
  };
  const result = await read(page);
  const { rows, meta } = result;
  if (!rows.length && meta.total > 0 && (meta.page - 1) * meta.limit >= meta.total &&
      isCurrentAdminListRequest(requestState)) {
    return read(Math.ceil(meta.total / meta.limit));
  }
  return result;
}

function renderLoading(container, text = "正在加载数据") {
  container.setAttribute("aria-busy", "true");
  const loading = element("div", "admin-loading", text);
  loading.setAttribute("role", "status");
  container.replaceChildren(loading);
}

function replaceLoaded(container, ...nodes) {
  container.replaceChildren(...nodes);
  container.removeAttribute("aria-busy");
}

function renderEmpty(container, text = "暂无数据") {
  container.removeAttribute("aria-busy");
  const empty = element("div", "admin-empty", text);
  empty.setAttribute("role", "status");
  container.replaceChildren(empty);
}

// An empty result may arrive after the operator has already edited another query.
// Return to the filters without resetting that draft or fetching a different page.
function offerFilterEdit(container, scope) {
  const empty = container.querySelector(".admin-empty");
  if (!empty) return;
  const edit = element("button", "admin-button admin-button-secondary", "调整筛选");
  edit.type = "button";
  edit.addEventListener("click", () => {
    const field = $(`admin-${scope}-filter-form`).querySelector("input, select");
    field?.focus();
  });
  empty.after(edit);
}

function renderError(container, error) {
  const panel = element("div", "admin-error-panel");
  const problem = element("p", "", error?.message || "数据加载失败");
  problem.setAttribute("role", "alert");
  panel.appendChild(problem);
  const retry = element("button", "admin-button admin-button-secondary admin-button-small", "重新加载");
  retry.type = "button";
  // Only the current view's read path may be retried. Never replay a submission.
  retry.addEventListener("click", () => $("admin-refresh").click());
  panel.appendChild(retry);
  replaceLoaded(container, panel);
  if (!container.closest("[hidden]")) $("admin-page-updated").textContent = "更新失败，请重试";
}

function appendCellValue(cell, value) {
  if (value instanceof Node) cell.appendChild(value);
  else cell.textContent = textOrDash(value);
}

function renderTable(container, columns, rows, emptyText = "暂无数据") {
  container.removeAttribute("aria-busy");
  container.replaceChildren();
  if (!rows.length) {
    renderEmpty(container, emptyText);
    return;
  }
  const table = element("table", "admin-table");
  const owner = container.closest("[aria-labelledby]");
  if (owner) table.setAttribute("aria-labelledby", owner.getAttribute("aria-labelledby"));
  table.setAttribute("aria-rowcount", String(rows.length + 1));
  const thead = document.createElement("thead");
  const headerRow = document.createElement("tr");
  columns.forEach((column) => {
    const th = document.createElement("th");
    if (column.className) th.className = column.className;
    th.scope = "col";
    th.textContent = column.label;
    headerRow.appendChild(th);
  });
  thead.appendChild(headerRow);
  const tbody = document.createElement("tbody");
  rows.forEach((row, rowIndex) => {
    const tr = document.createElement("tr");
    const compactDetails = [];
    columns.forEach((column, columnIndex) => {
      const td = document.createElement("td");
      td.dataset.label = column.label;
      if (column.className) td.className = column.className;
      appendCellValue(td, column.render(row, rowIndex));
      if (column.compactDetail?.(row, td)) {
        td.classList.add("admin-row-extra");
        td.id = `${container.id}-extra-${rowIndex}-${columnIndex}`;
        compactDetails.push(td.id);
      }
      tr.appendChild(td);
    });
    if (compactDetails.length) {
      const toggle = element("button", "admin-row-toggle", "展开字段");
      toggle.type = "button";
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-controls", compactDetails.join(" "));
      toggle.addEventListener("click", () => {
        const expanded = toggle.getAttribute("aria-expanded") !== "true";
        toggle.setAttribute("aria-expanded", String(expanded));
        toggle.textContent = expanded ? "收起字段" : "展开字段";
      });
      tr.lastElementChild.prepend(toggle);
    }
    tbody.appendChild(tr);
  });
  table.append(thead, tbody);
  container.appendChild(table);
}

function renderPagination(container, meta, onPage, subject = "") {
  container.replaceChildren();
  if (meta.total === 0 && !meta.hasMore && meta.page === 1) return;
  const changePage = (page) => {
    onPage(page);
    const results = container.previousElementSibling;
    if (!results) return;
    results.tabIndex = -1;
    results.focus({ preventScroll: true });
    results.scrollIntoView({ block: "start" });
  };
  const lastPage = meta.total === null ? null : Math.max(1, Math.ceil(meta.total / meta.limit));
  const actions = element("div", "admin-pagination-actions");
  const previous = element("button", "admin-button admin-button-secondary admin-button-small", "上一页");
  previous.type = "button";
  previous.disabled = meta.page <= 1;
  previous.addEventListener("click", () => changePage(meta.page - 1));
  const next = element("button", "admin-button admin-button-secondary admin-button-small", "下一页");
  next.type = "button";
  next.disabled = !meta.hasMore;
  next.addEventListener("click", () => changePage(meta.page + 1));
  actions.append(previous, next);
  const summary = element(
    "span",
    "admin-pagination-summary",
    meta.total === null
      ? `第 ${meta.page} 页`
      : `第 ${meta.page} / ${lastPage} 页，共 ${formatNumber(meta.total)} 条`
  );
  if (subject) summary.prepend(subject + " · ");
  container.append(summary, actions);
}

function renderDefinitionList(container, values, preferredKeys = []) {
  container.replaceChildren();
  const sanitized = safeDisplayValue(values || {});
  if (!sanitized || typeof sanitized !== "object" || Array.isArray(sanitized)) {
    renderEmpty(container, "没有可显示的资料");
    return;
  }
  const keys = [...new Set([...preferredKeys, ...Object.keys(sanitized)])].filter(
    (key) => Object.prototype.hasOwnProperty.call(sanitized, key) && !shouldHideDataField(key)
  );
  if (!keys.length) {
    renderEmpty(container, "没有可显示的资料");
    return;
  }
  const list = element("dl", "admin-definition-list");
  keys.forEach((key) => {
    const dt = element("dt", "", fieldLabel(key));
    const value = sanitized[key];
    const dd = document.createElement("dd");
    if (value && typeof value === "object") {
      const pre = element("pre", "admin-data-block");
      pre.textContent = safeJson(value);
      dd.appendChild(pre);
    } else if (/_at$|_time$|_until$|_expires$/.test(normalizedFieldName(key)) && value) {
      dd.textContent = formatDate(value);
    } else if (/_bytes$/.test(normalizedFieldName(key))) {
      dd.textContent = formatBytes(value);
    } else if (normalizedFieldName(key) === "status") {
      dd.appendChild(statusBadge(value));
    } else if (typeof value === "boolean") {
      dd.textContent = value ? "是" : "否";
    } else {
      dd.textContent = textOrDash(value);
    }
    list.append(dt, dd);
  });
  container.appendChild(list);
}

function metricCard(icon, label, value, note = "") {
  const card = element("article", "admin-metric");
  const title = element("span");
  title.append(adminIcon(icon), label);
  card.append(title, element("strong", value === "未提供" ? "admin-unknown" : "", value));
  if (note) card.appendChild(element("small", "", note));
  return card;
}

function overviewNotice(message, tone, action, onClick) {
  const notice = element("div", "admin-overview-notice");
  notice.dataset.tone = tone;
  const button = element("button", "admin-button admin-button-small", action);
  button.type = "button";
  button.addEventListener("click", onClick);
  notice.append(adminIcon("notice"), element("span", "", message), button);
  $("admin-overview-alerts").appendChild(notice);
}

function focusOverviewPanel(content) {
  const panel = content.closest(".admin-panel");
  panel.focus({ preventScroll: true });
  panel.scrollIntoView({ block: "start" });
}

function renderOverviewStorage(container, storage) {
  const used = knownMetric(storage, ["used_bytes", "media_used_bytes"]);
  const quota = knownMetric(storage, ["quota_bytes", "media_quota_bytes"]);
  const pending = knownMetric(storage, ["pending_bytes"]) ?? 0;
  const ratio = quota > 0 && used != null ? (used + pending) / quota : null;
  const remaining = ratio == null ? null : quota - used - pending;
  const tone = ratio == null ? "neutral" : ratio < 0.8 ? "normal" : ratio < 0.95 ? "warning" : "danger";
  container.replaceChildren();
  container.dataset.tone = tone;
  if (ratio != null) {
    // The ring saturates at 100%, but the number and overage remain exact.
    const ring = element("div", "admin-storage-ring");
    const percent = ratio * 100;
    const label = percent > 0 && percent < 0.1 ? "<0.1%"
      : percent < 100 && percent > 99.9 ? ">99.9%"
        : percent > 100 && percent < 100.1 ? ">100%"
          : formatNumber(Number(percent.toFixed(1))) + "%";
    ring.style.setProperty("--used", Math.min(100, percent) + "%");
    ring.append(element("strong", "", label), element("span", "", pending ? "已占用" : "已使用"));
    container.appendChild(ring);
    if (ratio >= 0.8) {
      const note = remaining < 0 ? "媒体存储已超出额度 " + formatBytes(-remaining)
        : remaining === 0 ? "媒体存储额度已用尽" : "媒体存储仅剩 " + formatBytes(remaining);
      overviewNotice(note, tone, "查看存储", () => focusOverviewPanel(container));
    }
  }
  const list = element("dl", "admin-storage-values");
  const add = (name, value) => list.append(element("dt", "", name), element("dd", "", formatBytes(value)));
  add("已使用", used);
  if (pending) add("上传预留", pending);
  add("总额度", quota);
  const configured = knownMetric(storage, ["configured_quota_bytes"]);
  const ledger = knownMetric(storage, ["ledger_quota_bytes"]);
  if (configured != null && ledger != null && configured !== ledger) {
    add("配置上限", configured);
    add("账本上限", ledger);
  }
  if (remaining != null) add("剩余可用", Math.max(0, remaining));
  if (remaining < 0) add("超出额度", -remaining);
  container.appendChild(list);
  if (ratio == null) {
    container.appendChild(element("p", "admin-field-note", quota === 0
      ? "总额度为零，无法计算使用比例。" : "存储数据不完整，暂时无法计算剩余额度。"));
  }
}

const DEPENDENCY_ISSUES = new Map([
  ["timeout", "请求超时"], ["connection", "连接失败"], ["rate_limited", "请求受限"],
  ["authentication", "认证失败"], ["authorization", "授权失败"], ["configuration", "配置异常"],
  ["contract", "接口格式变化"], ["upstream", "上游异常"], ["unknown", "原因未知"],
]);

function renderOverviewDependencies(container, dependencies) {
  container.replaceChildren();
  if (!Array.isArray(dependencies) || !dependencies.length) {
    container.appendChild(element("p", "admin-field-note", "尚无依赖采样，暂时无法判断服务状态。"));
    return;
  }
  // Group in severity order; only healthy rows may be collapsed.
  const labels = { unavailable: "不可用", degraded: "降级", unknown: "未知", available: "可用" };
  const groups = new Map(Object.keys(labels).map((key) => [key, []]));
  for (const item of dependencies) {
    const group = groups.get(item?.status) || groups.get("unknown");
    group.push(item);
  }
  const alerts = [];
  const list = element("ul", "admin-dependencies");
  list.setAttribute("aria-label", "外部依赖");
  const extra = [];
  for (const [status, entries] of groups) {
    if (entries.length && (status === "unavailable" || status === "degraded")) {
      alerts.push(formatNumber(entries.length) + " 项" + labels[status]);
    }
    for (const entry of entries) {
      const item = element("li");
      const name = element("span", "", `${entry?.provider || "外部服务"} / ${entry?.domain || "能力"}`);
      if (status !== "available") {
        // Only show the public category, never a provider's raw error message.
        const issue = DEPENDENCY_ISSUES.get(entry?.error?.kind);
        const checked = timestamp(entry?.checked_at);
        if (issue || checked) {
          const hint = element("small", "", issue || "");
          if (checked) hint.append(issue ? " · 检查于 " : "检查于 ", checked);
          name.appendChild(hint);
        }
      }
      const badge = element("span", "admin-status", labels[status]);
      badge.dataset.tone = statusTone(status);
      item.append(name, badge);
      if (status === "available" && list.childElementCount >= 4) {
        item.hidden = true;
        extra.push(item);
      }
      list.appendChild(item);
    }
  }
  if (alerts.length) {
    const tone = groups.get("unavailable").length ? "danger" : "warning";
    overviewNotice("外部依赖：" + alerts.join("、"), tone, "查看依赖", () => focusOverviewPanel(container));
  }
  container.appendChild(list);
  if (extra.length) {
    const toggle = element("button", "admin-button admin-button-quiet admin-button-small");
    const more = "展开其余 " + formatNumber(extra.length) + " 项可用依赖";
    toggle.type = "button";
    toggle.textContent = more;
    toggle.setAttribute("aria-expanded", "false");
    toggle.addEventListener("click", () => {
      const expand = toggle.getAttribute("aria-expanded") === "false";
      extra.forEach((item) => { item.hidden = !expand; });
      toggle.setAttribute("aria-expanded", String(expand));
      toggle.textContent = expand ? "收起其余依赖" : more;
    });
    container.appendChild(toggle);
  }
}

function dataMetric(label, value, className = "admin-data-metric") {
  const card = element("article", className);
  card.append(element("span", "", label), element("strong", value === "未提供" ? "admin-unknown" : "", value));
  return card;
}

function knownMetric(source, keys) {
  const value = firstValue(source, keys, null);
  if (typeof value !== "number" && !(typeof value === "string" && value.trim())) return null;
  const number = Number(value);
  return Number.isFinite(number) && number >= 0 ? number : null;
}

async function loadOverview() {
  const alerts = $("admin-overview-alerts");
  const metrics = $("admin-overview-metrics");
  const storage = $("admin-overview-storage");
  const health = $("admin-overview-health");
  const jobs = $("admin-overview-jobs");
  renderLoading(metrics);
  // One request supplies the whole overview. Do not repeat its loading/error state five times.
  const sections = [alerts, storage.closest(".admin-panel-grid"), jobs.closest(".admin-panel")];
  sections.forEach((section) => { section.hidden = true; });
  const requestState = beginAdminListRequest("overview");
  try {
    const data = await adminApi(ADMIN_ENDPOINTS.overview);
    if (!isCurrentAdminListRequest(requestState)) return;
    // "data" may contain archive counts on a flat snapshot, not the entire overview.
    const overview = data.overview || data.data?.overview ||
      (data.users || data.sessions || data.storage || data.dependencies || data.invites ? data : data.data || data);
    ADMIN_STATE.overviewSnapshot = overview;
    const users = overview.users || {};
    const archivedData = overview.data || {};
    const sessions = overview.sessions || {};
    const invites = overview.invites || {};
    const totalUsers = knownMetric(users, ["total"]);
    const activeUsers = knownMetric(users, ["active"]);
    const disabledUsers = knownMetric(users, ["disabled"]);
    const activeInvites = knownMetric(invites, ["active"]);
    const totalInvites = knownMetric(invites, ["total"]);
    const adminSessions = knownMetric(sessions, ["admin_active"]);
    const messageCount = knownMetric(archivedData, ["messages"]);
    const userSummary = [
      activeUsers == null ? "" : "正常 " + formatNumber(activeUsers),
      disabledUsers == null ? "" : "停用 " + formatNumber(disabledUsers),
    ].filter(Boolean).join(" · ");
    const inviteSummary = [
      typeof invites.invite_required !== "boolean" ? "" : invites.invite_required ? "需邀请码" : "免邀请码",
      totalInvites == null ? "" : "共 " + formatNumber(totalInvites) + " 个",
    ].filter(Boolean).join(" · ");
    alerts.replaceChildren();
    replaceLoaded(metrics,
      metricCard("users", "用户总数", formatNumber(totalUsers), userSummary),
      metricCard("sessions", "有效用户会话", formatNumber(knownMetric(sessions, ["web_active"])),
        adminSessions == null ? "" : "管理端 " + formatNumber(adminSessions)),
      metricCard("chat", "归档会话", formatNumber(knownMetric(archivedData, ["conversations"])),
        messageCount == null ? "" : "消息 " + formatNumber(messageCount) + " 条"),
      metricCard("ticket", "可用邀请码", formatNumber(activeInvites), inviteSummary)
    );
    renderOverviewDependencies(health, overview.dependencies);
    renderOverviewStorage(storage, overview.storage);
    if (ADMIN_STATE.me?.totp_enabled === false) {
      overviewNotice("当前管理员尚未绑定身份验证器", "warning", "安全设置", () => void activateView("security"));
    }
    const dataGrid = element("div", "admin-archive-grid");
    for (const [key, label] of [
      ["media", "媒体资源"], ["relationships", "关系"], ["activities", "活动"],
      ["raw_responses_active", "有效原始响应"], ["audit_logs_active", "有效审计日志"],
    ]) {
      dataGrid.appendChild(dataMetric(label, formatNumber(knownMetric(archivedData, [key]))));
    }
    jobs.replaceChildren(dataGrid);
    sections.forEach((section) => { section.hidden = false; });
    markPageUpdated(overview.generated_at || Date.now());
    return true;
  } catch (error) {
    if (!isCurrentAdminListRequest(requestState)) return;
    renderError(metrics, error);
  }
}

function inviteStatus(invite) {
  if (invite.disabled_at || invite.status === "disabled") return "disabled";
  if (invite.expires_at && new Date(invite.expires_at).getTime() <= Date.now()) return "expired";
  if (Number(invite.use_count || 0) >= Number(invite.max_uses || 1)) return "exhausted";
  return invite.status === "active" ? "available" : invite.status || "available";
}

// All access switches display the confirmed value until the server accepts a change.
function confirmationSwitch({ label, enabled, disabled = false, field, descriptionId, status, onChange }) {
  const toggle = element("label", "admin-feature-switch");
  const featureInput = document.createElement("input");
  featureInput.type = "checkbox";
  featureInput.checked = enabled;
  featureInput.disabled = disabled;
  featureInput.setAttribute("role", "switch");
  featureInput.setAttribute("aria-label", label);
  featureInput.setAttribute("aria-describedby", descriptionId);
  if (field) featureInput.dataset.userFeature = field;
  featureInput.addEventListener("change", () => {
    const requested = featureInput.checked;
    featureInput.checked = enabled;
    if (!featureInput.disabled && requested !== enabled) onChange(requested);
  });
  const track = element("span", "admin-feature-switch-track");
  track.setAttribute("aria-hidden", "true");
  toggle.append(featureInput, track);
  if (status) toggle.appendChild(element("span", "admin-feature-switch-label", status));
  return toggle;
}

function featurePanel({ title, summary, ...options }) {
  const panel = element("section", "admin-feature-panel");
  const copy = element("div", "admin-feature-panel-copy");
  const note = element("p", "", summary);
  note.id = "admin-feature-description-" + (options.field || "invite-policy");
  copy.append(element("h4", "", title), note);
  panel.append(copy, confirmationSwitch({ ...options, descriptionId: note.id }));
  return panel;
}

function prepareInvitePolicyLoading() {
  const target = $("admin-invite-policy-control");
  if (!target) return;
  target.setAttribute("aria-busy", "true");
  const previous = target.querySelector("input");
  if (previous) {
    previous.disabled = true;
    return;
  }
  target.replaceChildren(
    element("p", "admin-field-note", "正在读取邀请码设置…")
  );
}

function renderInvitePolicyControl() {
  const target = $("admin-invite-policy-control");
  if (!target) return;
  target.replaceChildren();
  target.removeAttribute("aria-busy");
  const policy = ADMIN_STATE.invitePolicyControl;
  if (typeof policy?.invite_required !== "boolean") {
    target.appendChild(
      element("p", "admin-field-note", "未获取到首次登录限制状态，请刷新后重试。")
    );
    return;
  }

  const enabled = policy.invite_required;
  target.appendChild(featurePanel({
    enabled,
    title: enabled ? "首次登录邀请码限制已开启" : "首次登录邀请码限制已关闭",
    summary: enabled
      ? "新手机号首次登录需校验邀请码，已绑定用户不受影响。"
      : "所有用户免邀请码直接登录，可随时重新开启限制。",
    label: "控制登录邀请码准入限制全局开关",
    onChange: openInvitePolicyDialog,
  }));
  const source = policy.source === "database" ? "管理端配置" : policy.source === "default" ? "系统默认" : "来源未提供";
  const updated = policy.updated_at ? "最近变更 " + formatDate(policy.updated_at) : "";
  target.appendChild(element("p", "admin-policy-source", [source, updated].filter(Boolean).join(" · ")));
}

function syncInvitePolicyFromListResponse(data) {
  const rawPolicy = data?.policy || data?.data?.policy;
  // A missing policy is not a confirmed default and must not offer a switch.
  ADMIN_STATE.invitePolicyControl = typeof rawPolicy?.invite_required === "boolean" ? { ...rawPolicy } : null;
  renderInvitePolicyControl();
}

function syncInvitePolicyLoadError() {
  const target = $("admin-invite-policy-control");
  if (!target) return;
  ADMIN_STATE.invitePolicyControl = null;
  target.removeAttribute("aria-busy");
  target.replaceChildren(
    element("p", "admin-field-note", "首次登录限制未更新，请重试或刷新。")
  );
}

function openInvitePolicyDialog(inviteRequired) {
  const nextRequired = Boolean(inviteRequired);
  ADMIN_STATE.pendingInvitePolicy = { inviteRequired: nextRequired };
  clearInputValues($("admin-invite-policy-form"));
  $("admin-invite-policy-dialog-title").textContent = nextRequired
    ? "开启登录邀请码限制"
    : "关闭登录邀请码限制";
  $("admin-invite-policy-dialog-description").textContent = nextRequired
    ? "开启后，未绑定过本站账号的新手机号首次登录必须输入有效邀请码；已绑定过的老用户不受影响。"
    : "关闭后，所有用户通过账号密码或短信验证码认证后即可直接登录并使用全部功能，不再要求输入邀请码。该设置实时生效，且可随时在当前页面重新开启。";
  $("admin-invite-policy-submit").textContent = nextRequired
    ? "确认开启邀请码限制"
    : "确认关闭邀请码限制";
  const dialog = $("admin-invite-policy-dialog");
  if (!dialog.open) dialog.showModal();
}

async function loadInvites(page = ADMIN_STATE.invitePage) {
  ADMIN_STATE.invitePage = Math.max(1, Number(page) || 1);
  if (typeof prepareInvitePolicyLoading === "function") prepareInvitePolicyLoading();
  const container = $("admin-invite-table");
  renderLoading(container);
  $("admin-invite-pagination").replaceChildren();
  const requestState = beginAdminListRequest("invites");
  const state = ADMIN_STATE.appliedFilters.invite?.status || "all";
  const summary = $("admin-invite-summary");
  summary.textContent = "正在统计邀请码结果";
  try {
    const { data, rows, meta } = await readAdminListPage(
      requestState, ADMIN_ENDPOINTS.invites, ADMIN_STATE.invitePage, { state }
    );
    if (!isCurrentAdminListRequest(requestState)) return;
    ADMIN_STATE.invitePage = meta.page;
    if (typeof syncInvitePolicyFromListResponse === "function") {
      syncInvitePolicyFromListResponse(data);
    }
    renderTable(
      container,
      [
        {
          label: "用途说明",
          render: (row) => primaryCell(row.label || "未命名", row.id || ""),
        },
        { label: "状态", render: (row) => statusBadge(inviteStatus(row)) },
        {
          label: "使用次数",
          render: (row) => {
            const used = Number(row.use_count || 0);
            const maximum = Number(row.max_uses || 1);
            return primaryCell(`${formatNumber(used)} / ${formatNumber(maximum)}`, `余 ${formatNumber(Math.max(0, maximum - used))} 次`);
          },
        },
        { label: "失效时间", render: (row) => (row.expires_at ? formatDate(row.expires_at) : "长期有效") },
        { label: "最近使用", render: (row) => (row.last_used_at ? formatDate(row.last_used_at) : "未使用"), compactDetail: () => true },
        { label: "创建时间", render: (row) => formatDate(row.created_at), compactDetail: () => true },
        {
          label: "操作",
          render: (row) => {
            const actions = element("div", "admin-table-actions");
            const button = element("button", "admin-button admin-button-danger admin-button-small", "禁用");
            button.type = "button";
            button.disabled = inviteStatus(row) === "disabled" || !row.id;
            button.setAttribute("aria-label", `禁用邀请码 ${row.label || row.id || "未填写用途"}`);
            button.addEventListener("click", () => void disableInvite(row, button));
            actions.appendChild(button);
            return actions;
          },
        },
      ],
      rows,
      state === "all" ? "暂无邀请码" : "没有符合条件的邀请码"
    );
    if (!rows.length && state !== "all") offerFilterEdit(container, "invite");
    const stateLabels = { all: "全部状态", active: "可使用", exhausted: "已用尽", expired: "已过期", disabled: "已禁用" };
    summary.textContent = resultSummaryText(meta, rows.length, `筛选条件：${stateLabels[state] || state}`);
    renderPagination($("admin-invite-pagination"), meta, (nextPage) => void loadInvites(nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentAdminListRequest(requestState)) {
      if (typeof syncInvitePolicyLoadError === "function") {
        syncInvitePolicyLoadError();
      }
      renderError(container, error);
      summary.textContent = "邀请码数据加载失败";
    }
  }
}

async function disableInvite(invite, button) {
  if (!invite?.id) return;
  if (!window.confirm(`确认禁用邀请码“${invite.label || "未填写用途"}”？\n记录编号：${invite.id}\n禁用后不能恢复使用。`)) return;
  await withPending(button, async () => {
    await adminApi(ADMIN_ENDPOINTS.inviteDisable(invite.id), { method: "POST", body: "{}" });
    toast("邀请码已禁用", "success");
    await loadInvites();
  });
}

function userDisplayName(user) {
  return String(
    firstValue(user, ["display_name", "nickname", "name"], firstValue(user?.profile, ["nickname", "name"], "未设置名称"))
  );
}

function userUpstreamUid(user) {
  return String(
    firstValue(user, ["upstream_uid", "uid", "external_uid"], firstValue(user?.external_account, ["upstream_uid", "uid"], ""))
  );
}

function userIdCopyButton(user, fullId) {
  const id = String(user.id);
  const button = element("button", "admin-copy-id");
  button.type = "button";
  button.title = "复制内部编号：" + id;
  button.setAttribute("aria-label", `复制 ${userDisplayName(user)} 的内部编号 ${id}`);
  button.appendChild(adminIcon("copy"));
  button.addEventListener("click", () => {
    void withPending(button, async () => {
      try {
        await copyText(id, "已复制内部编号");
      } catch (error) {
        // A blocked clipboard must not leave only an abbreviation to copy.
        if (!button.isConnected || button.closest("[hidden]")) return;
        button.closest(".admin-user-key")?.querySelector(".admin-id-short")?.remove();
        const selection = window.getSelection();
        if (!selection || fullId.textContent !== id) throw error;
        selection.selectAllChildren(fullId);
        throw new AdminApiError("无法自动复制，已选中完整内部编号，请手动复制。");
      }
    });
  });
  return button;
}

function userIdentityCell(user) {
  const cell = primaryCell(userDisplayName(user), user.id || "");
  if (!user.id) return cell;
  cell.classList.add("admin-user-key");
  // Keep both distinguishing ends in the desktop column. The full value
  // stays available on narrow screens, in the detail view and for copying.
  const id = String(user.id);
  if (id.length > 18) {
    const short = element("span", "admin-id-short", id.slice(0, 6) + "…" + id.slice(-6));
    short.title = id;
    short.setAttribute("aria-hidden", "true");
    cell.appendChild(short);
  }
  cell.appendChild(userIdCopyButton(user, cell.querySelector(".admin-table-secondary")));
  return cell;
}

function userPermissionCell(user) {
  const permissions = [];
  if (user?.match_pool_online_list_enabled) permissions.push("主动私信");
  if (user?.nearby_custom_city_enabled) permissions.push("自选城市");
  if (user?.moment_view_task_enabled) permissions.push("浏览任务自动领奖");
  if (user?.byok_model_runner_enabled) permissions.push("模型运行");
  if (user?.byok_account_actions_enabled) permissions.push("动作执行");
  if (user?.byok_autonomous_agent_enabled) permissions.push("无人值守");
  if (!permissions.length) return element("span", "admin-table-muted", "默认权限");
  return element("span", "admin-permissions-text", permissions.join(" · "));
}

function userMediaCell(row) {
  const used = knownMetric(row, ["media_used_bytes"]);
  const quota = knownMetric(row, ["media_quota_bytes"]);
  const reserved = knownMetric(row, ["media_pending_bytes"]);
  const cell = primaryCell(formatBytes(used), `额度 ${formatBytes(quota)}`);
  if (quota > 0 && used !== null && used + (reserved ?? 0) >= quota) {
    const warning = element("span", "admin-status", used >= quota ? "额度已用尽" : "含预留已满");
    warning.dataset.tone = "warning";
    cell.appendChild(warning);
  }
  return cell;
}

async function loadUsers(page = ADMIN_STATE.userPage, returnUser = "") {
  ADMIN_STATE.userPage = Math.max(1, Number(page) || 1);
  const container = $("admin-user-table");
  renderLoading(container);
  $("admin-user-pagination").replaceChildren();
  const requestState = beginAdminListRequest("users");
  const { q = "", status = "" } = ADMIN_STATE.appliedFilters.user || {};
  const summary = $("admin-user-summary");
  summary.textContent = "正在统计用户结果";
  try {
    const { rows, meta } = await readAdminListPage(
      requestState, ADMIN_ENDPOINTS.users, ADMIN_STATE.userPage, { search: q, status }
    );
    if (!isCurrentAdminListRequest(requestState)) return;
    ADMIN_STATE.userPage = meta.page;
    let returnButton = null;
    renderTable(
      container,
      [
        {
          label: "用户",
          render: userIdentityCell,
        },
        {
          label: "上游 UID",
          render: (row) => primaryCell(userUpstreamUid(row) || "未绑定", row.provider || ""),
        },
        { label: "状态", render: (row) => statusBadge(row.status || (row.disabled_at ? "disabled" : "active")) },
        {
          label: "附加权限",
          render: userPermissionCell,
          compactDetail: (_, cell) => cell.querySelector(".admin-table-muted"),
        },
        {
          label: "媒体空间",
          render: userMediaCell,
          compactDetail: (_, cell) => !cell.querySelector(".admin-status"),
        },
        {
          label: "最近登录",
          render: (row) => primaryCell(formatDate(row.last_login_at), row.created_at ? `注册 ${formatDate(row.created_at)}` : ""),
          compactDetail: () => true,
        },
        {
          label: "操作",
          render: (row) => {
            const button = element("button", "admin-button admin-button-secondary admin-button-small", "查看详情");
            button.type = "button";
            button.disabled = !row.id;
            button.setAttribute("aria-label", `查看用户 ${userDisplayName(row)} 的完整数据`);
            if (returnUser && String(row.id) === returnUser) returnButton = button;
            button.addEventListener("click", () => void openUserDetail(row.id, row, button));
            return button;
          },
        },
      ],
      rows,
      status || q ? "没有符合条件的用户" : "暂无用户"
    );
    if (!rows.length && (status || q)) offerFilterEdit(container, "user");
    const statusLabel = status === "active" ? "正常用户" : status === "disabled" ? "已停用用户" : "";
    summary.textContent = resultSummaryText(meta, rows.length, [statusLabel, q ? `“${q}”` : ""].filter(Boolean).join(" · "));
    renderPagination($("admin-user-pagination"), meta, (nextPage) => void loadUsers(nextPage));
    // WebKit focuses the enclosing main on a pointer click; don't displace
    // an input or button the admin has reached while the list was loading.
    const focus = returnUser && document.activeElement;
    if (returnUser && !ADMIN_STATE.selectedUserId &&
        (focus === document.body || focus === $("admin-content") || $("admin-user-detail").contains(focus))) {
      if (returnButton) {
        window.scrollTo({ top: ADMIN_STATE.userListScroll || 0, behavior: "instant" });
        returnButton.focus({ preventScroll: true });
        returnButton.scrollIntoView({ block: "nearest" });
      } else {
        // A status change can legitimately remove the selected row from the active filter.
        $("admin-user-query").focus();
      }
    }
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentAdminListRequest(requestState)) {
      renderError(container, error);
      summary.textContent = "用户数据加载失败";
    }
  }
}

// History has a panel marker only. Neither a user ID nor a sensitive sub-tab
// is persisted. Forward can return to the same profile only while its row exists.
const USER_DETAIL_HASH = "#/users/detail";

function pushUserDetailEntry() {
  window.history.pushState({ adminUserDetail: true }, "", USER_DETAIL_HASH);
}

function requestUserListReturn() {
  closeCompactNavigation({ restoreFocus: false });
  if (window.location.hash === USER_DETAIL_HASH && history.state?.adminUserDetail) {
    history.back();
  } else {
    returnToUserList();
  }
}

function returnToUserList() {
  const refresh = ADMIN_STATE.needsRefresh;
  const user = ADMIN_STATE.selectedUserId;
  closeUserDetail({ restoreFocus: !refresh });
  if (refresh) {
    ADMIN_STATE.needsRefresh = false;
    void loadUsers(ADMIN_STATE.userPage, user);
  }
}

async function openUserDetail(userId, seed = null, trigger = null) {
  const requestedUserId = String(userId || "");
  if (!requestedUserId) return;
  if (trigger?.isConnected) {
    $("admin-user-table").querySelector("[data-detail-origin]")?.removeAttribute("data-detail-origin");
    trigger.dataset.detailOrigin = "true";
    if (window.location.hash !== USER_DETAIL_HASH) pushUserDetailEntry();
  }
  ADMIN_STATE.selectedUserId = requestedUserId;
  ADMIN_STATE.detailFilters = defaultDetailFilters();
  ADMIN_STATE.selectedUser = seed;
  ADMIN_STATE.selectedUserTab = "profile";
  ADMIN_STATE.selectedConversation = null;
  ADMIN_STATE.userListReturnFocus = trigger instanceof HTMLElement ? trigger : null;
  ADMIN_STATE.userListScroll = window.scrollY;
  ADMIN_STATE.detailPage = 1;
  $("admin-user-list-panel").hidden = true;
  $("admin-user-detail").hidden = false;
  updateViewContext("users");
  updateUserTabButtons();
  renderUserDetailHeader();
  $("admin-user-detail-close").focus({ preventScroll: true });
  window.scrollTo({ top: 0, behavior: "instant" });
  await loadUserProfile();
}

async function loadUserProfile() {
  const requestState = beginUserDetailRequest("profile");
  if (!requestState.userId) return;
  const container = $("admin-user-detail-content");
  renderLoading(container, "正在加载用户资料");
  $("admin-user-detail-pagination").replaceChildren();
  try {
    const data = await adminApi(ADMIN_ENDPOINTS.user(requestState.userId));
    if (!isCurrentUserDetailRequest(requestState)) return;
    const profile = data.user || data.data?.user || data.data || data;
    if (String(profile?.id || "") !== requestState.userId) {
      throw new AdminApiError("返回的资料与所选用户不一致，请重新加载。");
    }
    ADMIN_STATE.selectedUser = profile;
    renderUserDetailHeader();
    updateUserTabButtons();
    renderUserProfile();
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(container, error);
  }
}

function closeUserDetail({ restoreFocus = false } = {}) {
  const returnFocus = ADMIN_STATE.userListReturnFocus;
  invalidateUserDetailRequests();
  clearCredentialDisplay();
  ADMIN_STATE.rawDetailVisible = false;
  ADMIN_STATE.selectedUserId = "";
  ADMIN_STATE.selectedUser = null;
  ADMIN_STATE.selectedConversation = null;
  ADMIN_STATE.userListReturnFocus = null;
  $("admin-user-detail-content").replaceChildren();
  $("admin-user-detail-title").textContent = "";
  $("admin-user-detail-status").textContent = "";
  $("admin-user-detail-subtitle").textContent = "";
  $("admin-user-detail-pagination").replaceChildren();
  $("admin-user-detail").hidden = true;
  $("admin-user-list-panel").hidden = false;
  if (ADMIN_STATE.currentView === "users") updateViewContext("users");
  if (restoreFocus && returnFocus?.isConnected) {
    window.scrollTo({ top: ADMIN_STATE.userListScroll || 0, behavior: "instant" });
    returnFocus.focus({ preventScroll: true });
  }
}

function renderUserDetailHeader() {
  const user = ADMIN_STATE.selectedUser || {};
  $("admin-user-detail-title").textContent = userDisplayName(user);
  const uid = userUpstreamUid(user);
  const subtitle = $("admin-user-detail-subtitle");
  $("admin-user-detail-status").replaceChildren(statusBadge(user.status || (user.disabled_at ? "disabled" : "active")));
  subtitle.replaceChildren();
  if (uid) subtitle.appendChild(element("span", "", "上游 UID " + uid));
  if (user.id) {
    const internal = element("span", "admin-detail-id");
    const value = element("span", "", user.id);
    const label = element("span", "", "内部编号 ");
    label.appendChild(value);
    internal.append(label, userIdCopyButton(user, value));
    subtitle.appendChild(internal);
  }
}

function updateUserTabButtons() {
  const counts = ADMIN_STATE.selectedUser?.counts || {};
  const sections = $("admin-user-section");
  const options = [];
  let selectedButton = null;
  const tabs = $("admin-user-tabs");
  tabs.querySelectorAll("[data-user-tab]")
    .forEach((button) => {
      const selected = button.dataset.userTab === ADMIN_STATE.selectedUserTab;
      const meta = ADMIN_USER_TAB_META[button.dataset.userTab] || { label: button.textContent, countKey: "" };
      const label = element("span", "admin-tab-label", meta.label);
      button.replaceChildren(label);
      const count = meta.countKey && counts[meta.countKey] != null ? formatNumber(counts[meta.countKey]) : "";
      if (count) label.appendChild(element("span", "admin-tab-count", count));
      const option = element("option", "", count ? `${meta.label}（${count}）` : meta.label);
      option.value = button.dataset.userTab;
      option.selected = selected;
      options.push(option);
      button.setAttribute("aria-selected", selected ? "true" : "false");
      button.tabIndex = selected ? 0 : -1;
      if (selected) {
        button.setAttribute("aria-current", "page");
        selectedButton = button;
      } else {
        button.removeAttribute("aria-current");
      }
    });
  sections.replaceChildren(...options);
  const panel = $("admin-user-detail-content");
  if (selectedButton) {
    panel.setAttribute("aria-labelledby", selectedButton.id);
    if (tabs.scrollWidth > tabs.clientWidth && tabs.contains(document.activeElement)) {
      selectedButton.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }
}

function renderUserProfile() {
  const container = $("admin-user-detail-content");
  const user = ADMIN_STATE.selectedUser || {};
  replaceLoaded(container);
  const currentStatus = user.status || (user.disabled_at ? "disabled" : "active");
  const profileHeader = element("header", "admin-user-profile-header");
  const counts = user.counts || {};
  const metricGrid = element("div", "admin-detail-metric-grid");
  const detailMetric = (label, value) => dataMetric(label, formatNumber(value), "admin-detail-metric");
  const relationships = knownMetric(counts, ["relationships"]);
  const activities = knownMetric(counts, ["activities"]);
  metricGrid.append(
    detailMetric("有效会话", knownMetric(counts, ["active_sessions"])),
    detailMetric("归档消息", knownMetric(counts, ["messages"])),
    detailMetric("媒体资源", knownMetric(counts, ["media"])),
    detailMetric("关系与活动", relationships == null || activities == null ? null : relationships + activities)
  );
  profileHeader.appendChild(metricGrid);
  container.appendChild(profileHeader);

  const overviewGrid = element("div", "admin-user-overview-grid");
  const leftColumn = element("div", "admin-user-overview-col");

  const accountSection = element("section", "admin-detail-section admin-detail-card");
  accountSection.appendChild(element("h3", "", "账号与同步"));
  const accountContent = element("div");
  renderDefinitionList(
    accountContent,
    {
      provider: user.provider,
      sync_enabled: typeof user.sync_enabled === "boolean" ? (user.sync_enabled ? "已开启" : "已关闭") : null,
      last_login_at: user.last_login_at,
      last_sync_at: user.last_sync_at,
      created_at: user.created_at,
    },
    ["provider", "sync_enabled", "last_login_at", "last_sync_at", "created_at"]
  );
  accountSection.appendChild(accountContent);
  leftColumn.appendChild(accountSection);

  const dataSection = element("section", "admin-detail-section admin-detail-card");
  const mediaUsedBytes = knownMetric(user, ["media_used_bytes"]);
  const mediaPendingBytes = knownMetric(user, ["media_pending_bytes"]);
  const mediaQuotaBytes = knownMetric(user, ["media_quota_bytes"]);
  const mediaRemainingBytes = [mediaUsedBytes, mediaPendingBytes, mediaQuotaBytes].includes(null)
    ? null : Math.max(0, mediaQuotaBytes - mediaUsedBytes - mediaPendingBytes);
  const quotaHeader = element("div", "admin-card-title-row");
  quotaHeader.appendChild(element("h3", "", "配额与数据保留"));
  const quotaButton = element("button", "admin-button admin-button-secondary admin-button-small", "调整媒体额度");
  quotaButton.dataset.userFeature = "media_quota_bytes";
  quotaButton.type = "button";
  quotaButton.disabled = !ADMIN_STATE.selectedUserId;
  quotaButton.addEventListener("click", openUserMediaQuotaDialog);
  quotaHeader.appendChild(quotaButton);
  dataSection.appendChild(quotaHeader);
  const dataContent = element("div");
  renderDefinitionList(
    dataContent,
    {
      media_used_bytes: mediaUsedBytes,
      media_quota_bytes: mediaQuotaBytes,
      media_pending_bytes: mediaPendingBytes,
      chat_retention_days: user.chat_retention_mode === "manual" ? "长期保留" :
        user.chat_retention_days ? `${user.chat_retention_days} 天` : "未提供",
      invite_code_id: user.invite_code_id,
    },
    [
      "media_used_bytes",
      "media_quota_bytes",
      "media_pending_bytes",
      "chat_retention_days",
      "invite_code_id",
    ]
  );
  dataSection.appendChild(dataContent);
  dataSection.appendChild(
    element("p", "admin-field-note", `当前剩余可用空间 ${formatBytes(mediaRemainingBytes)}`)
  );
  leftColumn.appendChild(dataSection);

  const permissionsSection = element("section", "admin-detail-section admin-detail-card admin-permission-section");
  permissionsSection.appendChild(element("h3", "", "功能授权"));
  const accountActive = user.status !== "disabled" && !user.disabled_at;

  const addPermission = ({ field, title, summary, label, blockedReason, onChange, authorization = true }) => {
    const enabled = user[field] === true;
    // Missing prerequisites block a new grant, not the revocation of an existing one.
    const blocked = !enabled && Boolean(blockedReason);
    const status = authorization ? (enabled ? "已授权" : "未授权") : (enabled ? "已开启" : "未开启");
    permissionsSection.appendChild(featurePanel({
      field, title, summary, label, enabled, onChange,
      disabled: !ADMIN_STATE.selectedUserId || blocked,
      status: blocked ? blockedReason : status,
    }));
  };
  addPermission({
    field: "match_pool_online_list_enabled",
    title: "非匹配主动私信",
    summary: "在线用户列表、资料、动态和好友申请始终可用；开启后可从非匹配入口主动私信。",
    label: "允许该用户从非匹配入口主动发起私信",
    onChange: openMatchPoolOnlineListDialog,
  });
  for (const feature of USER_FEATURES) {
    addPermission({
      ...feature,
      authorization: false,
      onChange: (enabled) => openUserFeatureDialog(feature, enabled),
    });
  }
  const hasRunner = user.byok_model_runner_enabled === true;
  const hasActions = user.byok_account_actions_enabled === true;
  addPermission({
    field: "byok_model_runner_enabled",
    title: "BYOK 模型运行器",
    summary: "允许配置个人兼容模型接口，使用风格分析与回复草稿。",
    label: "允许该用户使用 BYOK 模型运行器",
    onChange: openUserByokModelRunnerDialog,
  });
  addPermission({
    field: "byok_account_actions_enabled",
    title: "模型账号动作执行",
    summary: "经授权后，允许模型请求发私信、发动态或关注用户。",
    label: "允许该用户执行模型请求的社交账号动作",
    blockedReason: !accountActive ? "已停用" : hasRunner ? "" : "需先开运行器",
    onChange: openUserByokAccountActionsDialog,
  });
  addPermission({
    field: "byok_autonomous_agent_enabled",
    title: "无人值守运营 Agent",
    summary: "允许后台按个人自治策略处理自动回复、定时动态或关系动作。",
    label: "允许该用户使用无人值守运营 Agent",
    blockedReason: !accountActive ? "已停用" : hasRunner && hasActions ? "" : "需前置授权",
    onChange: openUserByokAutonomousAgentDialog,
  });
  overviewGrid.append(leftColumn, permissionsSection);
  container.appendChild(overviewGrid);

  const advancedSection = element("details", "admin-detail-section admin-detail-collapsible");
  advancedSection.appendChild(element("summary", "", "查看原始资料与设备信息"));
  const advancedContent = element("div", "admin-detail-advanced");
  renderDefinitionList(
    advancedContent,
    { profile: user.profile || {}, device: user.device || {} },
    ["profile", "device"]
  );
  advancedSection.appendChild(advancedContent);
  container.appendChild(advancedSection);

  const targetStatus = currentStatus === "disabled" ? "active" : "disabled";
  const actionPanel = element("div", "admin-sensitive-panel admin-sensitive-panel-bar");
  actionPanel.appendChild(
    element(
      "p",
      "",
      targetStatus === "disabled"
        ? "停用将立即撤销会话、暂停同步并停止该用户所有自动化任务。"
        : "重新启用后将恢复该用户的登录与同步能力。"
    )
  );
  const statusButton = element(
    "button",
    targetStatus === "disabled" ? "admin-button admin-button-danger" : "admin-button admin-button-primary",
    targetStatus === "disabled" ? "停用该用户" : "重新启用该用户"
  );
  statusButton.dataset.userFeature = "status";
  statusButton.type = "button";
  statusButton.addEventListener("click", () => openUserStatusDialog(targetStatus));
  actionPanel.appendChild(statusButton);
  const accountActionSection = element("section", "admin-detail-section admin-account-action-section");
  accountActionSection.appendChild(actionPanel);
  container.appendChild(accountActionSection);
  $("admin-user-detail-pagination").replaceChildren();
}

function captureUserAction(pending) {
  const request = captureUserDetailRequest("profile");
  if (!isCurrentUserDetailRequest(request) || pending?.userId !== request.userId ||
      String(ADMIN_STATE.selectedUser?.id || "") !== request.userId) {
    throw new AdminApiError("操作对象已更改，请重新打开用户详情");
  }
  return request;
}

function reflectUserAction(request, data, field, expected, closeDialog) {
  if (!isCurrentUserDetailRequest(request)) return false;
  ADMIN_STATE.needsRefresh = true;
  const updated = data.user || data.data?.user || data.data || {};
  if (String(updated.id) !== request.userId || updated[field] !== expected) {
    const action = typeof expected === "boolean" ? "授权" : "修改";
    throw new AdminApiError(`未确认${action}结果，请取消并刷新用户详情后核对。`);
  }
  closeDialog();
  ADMIN_STATE.selectedUser = { ...ADMIN_STATE.selectedUser, ...updated };
  renderUserDetailHeader();
  renderUserProfile();
  $("admin-user-detail-content").querySelector(`[data-user-feature="${field}"]`)?.focus({ preventScroll: true });
  return true;
}

function showUserActionDialog(dialog) {
  if (dialog.open || !ADMIN_STATE.selectedUserId) return;
  const header = dialog.querySelector("header");
  header.querySelector(".admin-dialog-target")?.remove();
  const description = header.querySelector("p");
  const target = element("div", "admin-dialog-target");
  target.id = `${dialog.id}-target`;
  target.append(
    element("strong", "", `操作对象：${userDisplayName(ADMIN_STATE.selectedUser)}`),
    element("span", "", `内部编号：${ADMIN_STATE.selectedUserId}`)
  );
  header.insertBefore(target, description);
  dialog.setAttribute("aria-describedby", [target.id, description?.id].filter(Boolean).join(" "));
  dialog.showModal();
}

function openUserStatusDialog(targetStatus) {
  if (!ADMIN_STATE.selectedUserId || !["active", "disabled"].includes(targetStatus)) return;
  ADMIN_STATE.pendingUserStatus = {
    userId: ADMIN_STATE.selectedUserId,
    status: targetStatus,
  };
  clearInputValues($("admin-user-status-form"));
  const disabling = targetStatus === "disabled";
  $("admin-user-status-title").textContent = disabling ? "停用用户" : "重新启用用户";
  $("admin-user-status-description").textContent = disabling
    ? "将撤销本站会话、暂停同步、关闭个人模型与自动执行设置，并取消相关未开始任务。已归档数据不会删除。"
    : "该用户将恢复登录和后台同步能力。";
  const submit = $("admin-user-status-submit");
  submit.textContent = disabling ? "确认停用用户" : "确认重新启用用户";
  submit.className = disabling
    ? "admin-button admin-button-danger"
    : "admin-button admin-button-primary";
  const dialog = $("admin-user-status-dialog");
  showUserActionDialog(dialog);
}

function openUserMediaQuotaDialog() {
  if (!ADMIN_STATE.selectedUserId) return;
  const user = ADMIN_STATE.selectedUser || {};
  const usedBytes = Math.max(0, Number(user.media_used_bytes) || 0);
  const pendingBytes = Math.max(0, Number(user.media_pending_bytes) || 0);
  const quotaBytes = Math.max(ADMIN_MEBIBYTE, Number(user.media_quota_bytes) || ADMIN_MEBIBYTE);
  const limitBytes = Math.max(0, Number(user.media_quota_limit_bytes) || 0);
  ADMIN_STATE.pendingUserMediaQuota = {
    userId: ADMIN_STATE.selectedUserId,
    reservedBytes: usedBytes + pendingBytes,
    limitBytes,
  };
  clearInputValues($("admin-user-media-quota-form"));
  $("admin-user-media-quota-description").textContent =
    `当前额度 ${formatBytes(quotaBytes)}，已用与有效上传预留合计 ${formatBytes(usedBytes + pendingBytes)}` +
    (limitBytes > 0 ? `，单用户最高可设置为 ${formatBytes(limitBytes)}。` : "。");
  const input = $("admin-user-media-quota-mib");
  input.min = String(Math.max(1, Math.ceil((usedBytes + pendingBytes) / ADMIN_MEBIBYTE)));
  if (limitBytes > 0) input.max = String(Math.floor(limitBytes / ADMIN_MEBIBYTE));
  else input.removeAttribute("max");
  input.value = String(Math.ceil(quotaBytes / ADMIN_MEBIBYTE));
  const dialog = $("admin-user-media-quota-dialog");
  showUserActionDialog(dialog);
  setTimeout(() => {
    input.focus();
    input.select();
  }, 0);
}

function openMatchPoolOnlineListDialog(enabled) {
  if (!ADMIN_STATE.selectedUserId) return;
  ADMIN_STATE.pendingMatchPoolOnlineList = {
    userId: ADMIN_STATE.selectedUserId,
    enabled: Boolean(enabled),
  };
  clearInputValues($("admin-match-pool-online-list-form"));
  $("admin-match-pool-online-list-title").textContent = enabled
    ? "授权非匹配主动私信"
    : "撤销非匹配主动私信授权";
  $("admin-match-pool-online-list-description").textContent = enabled
    ? "授权后，该用户可以从身边、资料、好友、访客和动态等非匹配入口主动发起私信。在线列表、资料和好友申请不受此开关影响。"
    : "撤销后，非匹配主动私信会在下一次权限检查时关闭；在线列表、资料、好友申请、匹配私信与已有会话仍可使用。";
  $("admin-match-pool-online-list-submit").textContent = enabled ? "确认授权" : "确认撤销授权";
  const dialog = $("admin-match-pool-online-list-dialog");
  showUserActionDialog(dialog);
}

const USER_FEATURES = [
  {
    field: "nearby_custom_city_enabled",
    title: "自选附近城市",
    summary: "可在「附近」查看其他城市，不改变在线列表。",
    label: "附近的人自定义城市",
    endpoint: ADMIN_ENDPOINTS.userNearbyCustomCity,
    enable: "允许此用户在附近的人中输入其他城市，不改变在线列表。",
    disable: "恢复使用资料城市。若资料中没有城市，需先完善资料再查看附近的人。",
  },
  {
    field: "moment_view_task_enabled",
    title: "浏览任务自动领奖",
    summary: "实际浏览动态后同步进度，确认达标才领取一次。结果不明时不重试。",
    label: "浏览动态任务进度同步与自动领奖",
    endpoint: ADMIN_ENDPOINTS.userMomentViewTask,
    enable: "此用户实际浏览动态后，系统核对任务进度。任务方确认达标后自动领取一次奖励。不重复上报浏览，领取结果不明时不重试。",
    disable: "停止自动核对浏览任务和自动领奖。正常浏览、手动更新进度和领取奖励不受影响。",
  },
];

function openUserFeatureDialog(feature, enabled) {
  if (!ADMIN_STATE.selectedUserId || !USER_FEATURES.includes(feature)) return;
  ADMIN_STATE.pendingUserFeature = { userId: ADMIN_STATE.selectedUserId, feature, enabled };
  const verb = enabled ? "开启" : "关闭";
  $("admin-user-feature-title").textContent = verb + feature.label;
  $("admin-user-feature-description").textContent = enabled ? feature.enable : feature.disable;
  $("admin-user-feature-submit").textContent = `确认${verb}`;
  showUserActionDialog($("admin-user-feature-dialog"));
}

function openAdminUserLoginDialog() {
  clearInputValues($("admin-user-login-form"));
  const dialog = $("admin-user-login-dialog");
  if (!dialog.open) dialog.showModal();
  setTimeout(() => $("admin-user-login-phone").focus(), 0);
}

function openByokModelRunnerGlobalDialog(enabled) {
  ADMIN_STATE.pendingByokModelRunnerGlobal = { enabled: Boolean(enabled) };
  clearInputValues($("admin-byok-model-runner-global-form"));
  $("admin-byok-model-runner-global-title").textContent = enabled
    ? "开启 BYOK 模型运行器"
    : "关闭 BYOK 模型运行器";
  $("admin-byok-model-runner-global-description").textContent = enabled
    ? "开启后，已获得逐用户授权的用户才能查看并使用个人模型运行器。正式环境还必须具备模型服务域名白名单。"
    : "关闭后，所有用户会立即失去模型运行器访问能力，账号动作执行和无人值守运营 Agent 全局开关也会关闭，个人自治设置及相关未开始任务会被停止；逐用户模型运行器授权和已保存的加密连接配置不会删除。";
  $("admin-byok-model-runner-global-submit").textContent = enabled
    ? "确认开启全局功能"
    : "确认关闭全局功能";
  const dialog = $("admin-byok-model-runner-global-dialog");
  if (!dialog.open) dialog.showModal();
}

function openUserByokModelRunnerDialog(enabled) {
  if (!ADMIN_STATE.selectedUserId) return;
  ADMIN_STATE.pendingUserByokModelRunner = {
    userId: ADMIN_STATE.selectedUserId,
    enabled: Boolean(enabled),
  };
  clearInputValues($("admin-user-byok-model-runner-form"));
  $("admin-user-byok-model-runner-title").textContent = enabled
    ? "授权 BYOK 模型运行器"
    : "撤销 BYOK 模型运行器授权";
  $("admin-user-byok-model-runner-description").textContent = enabled
    ? "授权后，该用户在全局功能开启时可以查看模型运行器，配置自己的模型接口与密钥，并使用风格分析和回复草稿功能。"
    : "撤销后，用户入口会隐藏，用户自己的运行开关会关闭，账号动作执行授权会被撤销，模型运行任务和尚未执行的排队动作会取消；已保存的加密连接配置不会在管理端展示。";
  $("admin-user-byok-model-runner-submit").textContent = enabled
    ? "确认授权"
    : "确认撤销授权";
  const dialog = $("admin-user-byok-model-runner-dialog");
  showUserActionDialog(dialog);
}

function openByokAccountActionsGlobalDialog(enabled) {
  ADMIN_STATE.pendingByokAccountActionsGlobal = { enabled: Boolean(enabled) };
  clearInputValues($("admin-byok-account-actions-global-form"));
  $("admin-byok-account-actions-global-title").textContent = enabled
    ? "开启模型账号动作执行"
    : "关闭模型账号动作执行";
  $("admin-byok-account-actions-global-description").textContent = enabled
    ? "开启后，只有同时获得模型运行器授权和账号动作执行授权的用户，才可以在个人执行设置开启后请求执行受支持的社交账号动作。"
    : "关闭后，新的账号动作执行请求会被服务端拒绝，无人值守运营 Agent 全局开关和个人自治设置会关闭，相关未开始任务会取消；逐用户账号动作授权记录仍会保留。";
  $("admin-byok-account-actions-global-submit").textContent = enabled
    ? "确认开启动作执行"
    : "确认关闭动作执行";
  const dialog = $("admin-byok-account-actions-global-dialog");
  if (!dialog.open) dialog.showModal();
}

function openUserByokAccountActionsDialog(enabled) {
  if (!ADMIN_STATE.selectedUserId) return;
  if (
    enabled &&
    (ADMIN_STATE.selectedUser?.status === "disabled" || ADMIN_STATE.selectedUser?.disabled_at)
  ) {
    toast("已停用用户不能获得模型账号动作执行授权", "error", 4200);
    return;
  }
  if (enabled && !ADMIN_STATE.selectedUser?.byok_model_runner_enabled) {
    toast("请先授权该用户使用 BYOK 模型运行器", "error", 4200);
    return;
  }
  ADMIN_STATE.pendingUserByokAccountActions = {
    userId: ADMIN_STATE.selectedUserId,
    enabled: Boolean(enabled),
  };
  clearInputValues($("admin-user-byok-account-actions-form"));
  $("admin-user-byok-account-actions-title").textContent = enabled
    ? "授权模型账号动作执行"
    : "撤销模型账号动作执行授权";
  $("admin-user-byok-account-actions-description").textContent = enabled
    ? "授权后，该用户在两个全局开关和个人执行设置均开启时，可以请求发送私信、发布文字动态、关注或取关。实际动作仍必须通过服务端动作白名单和执行前门禁。"
    : "撤销后，服务端会立即拒绝该用户新的账号动作执行请求，关闭个人执行设置并取消尚未执行的排队请求。";
  $("admin-user-byok-account-actions-submit").textContent = enabled
    ? "确认授权动作执行"
    : "确认撤销动作执行授权";
  const dialog = $("admin-user-byok-account-actions-dialog");
  showUserActionDialog(dialog);
}

function openByokAutonomousAgentGlobalDialog(enabled) {
  ADMIN_STATE.pendingByokAutonomousAgentGlobal = { enabled: Boolean(enabled) };
  clearInputValues($("admin-byok-autonomous-agent-global-form"));
  $("admin-byok-autonomous-agent-global-title").textContent = enabled
    ? "开启无人值守运营 Agent"
    : "关闭无人值守运营 Agent";
  $("admin-byok-autonomous-agent-global-description").textContent = enabled
    ? "开启后，只有同时获得模型运行器、账号动作执行和无人值守运营三项逐用户授权的用户，才可以在个人自治设置开启后运行受限自动化任务。"
    : "关闭后，新的无人值守任务会被拒绝，所有个人自治设置会关闭，尚未进入外部派发阶段的任务会取消；逐用户自治授权记录仍会保留。";
  $("admin-byok-autonomous-agent-global-submit").textContent = enabled
    ? "确认开启无人值守能力"
    : "确认关闭无人值守能力";
  const dialog = $("admin-byok-autonomous-agent-global-dialog");
  if (!dialog.open) dialog.showModal();
}

function openUserByokAutonomousAgentDialog(enabled) {
  if (!ADMIN_STATE.selectedUserId) return;
  const user = ADMIN_STATE.selectedUser || {};
  if (enabled && (user.status === "disabled" || user.disabled_at)) {
    toast("已停用用户不能获得无人值守运营 Agent 授权", "error", 4200);
    return;
  }
  if (enabled && !user.byok_model_runner_enabled) {
    toast("请先授权该用户使用 BYOK 模型运行器", "error", 4200);
    return;
  }
  if (enabled && !user.byok_account_actions_enabled) {
    toast("请先授权该用户使用模型账号动作执行", "error", 4200);
    return;
  }
  ADMIN_STATE.pendingUserByokAutonomousAgent = {
    userId: ADMIN_STATE.selectedUserId,
    enabled: Boolean(enabled),
  };
  clearInputValues($("admin-user-byok-autonomous-agent-form"));
  $("admin-user-byok-autonomous-agent-title").textContent = enabled
    ? "授权无人值守运营 Agent"
    : "撤销无人值守运营 Agent 授权";
  $("admin-user-byok-autonomous-agent-description").textContent = enabled
    ? "授权后，该用户仍需在三项全局功能开启时主动配置个人自治策略、目标范围、频率与限额，系统才会运行无人值守任务。"
    : "撤销后，服务端会立即拒绝该用户新的无人值守任务，关闭个人自治设置并取消尚未进入外部派发阶段的任务。";
  $("admin-user-byok-autonomous-agent-submit").textContent = enabled
    ? "确认授权无人值守能力"
    : "确认撤销无人值守授权";
  const dialog = $("admin-user-byok-autonomous-agent-dialog");
  showUserActionDialog(dialog);
}

async function selectUserTab(tab) {
  if (!ADMIN_STATE.selectedUserId) return;
  if (!Object.hasOwn(ADMIN_USER_TAB_META, tab)) return;
  clearCredentialDisplay();
  if (tab !== "raw") ADMIN_STATE.rawDetailVisible = false;
  ADMIN_STATE.selectedUserTab = tab;
  ADMIN_STATE.detailPage = 1;
  ADMIN_STATE.selectedConversation = null;
  invalidateUserDetailRequests();
  updateUserTabButtons();
  if (tab === "profile") {
    await loadUserProfile();
    return;
  }
  if (tab === "messages") await loadUserConversations();
  else if (tab === "media") await loadUserMedia();
  else if (tab === "relationships") await loadUserRelationships();
  else if (tab === "activities") await loadUserActivities();
  else if (tab === "agent") await loadUserAgentRecords();
  else if (tab === "raw") await loadUserRawResponses();
  else if (tab === "credentials") renderCredentialsTab();
}

function detailTableShell(container, title, description = "") {
  replaceLoaded(container);
  const toolbar = element("div", "admin-detail-toolbar");
  const copy = element("div", "admin-detail-toolbar-copy");
  const heading = element("h3", "", title);
  heading.id = "admin-detail-section-title";
  copy.appendChild(heading);
  if (description) copy.appendChild(element("p", "", description));
  toolbar.appendChild(copy);
  const region = element("div", "admin-table-region");
  region.setAttribute("role", "region");
  region.setAttribute("aria-labelledby", heading.id);
  container.append(toolbar, region);
  return { toolbar, region };
}

function detailFilterField(labelText, control) {
  const field = element("div", "admin-field admin-field-compact");
  const id = control.id || `admin-detail-filter-${Math.random().toString(36).slice(2)}`;
  control.id = id;
  const label = document.createElement("label");
  label.htmlFor = id;
  label.textContent = labelText;
  field.append(label, control);
  return field;
}

function detailFilterForm(onSubmit, onReset) {
  const form = element("form", "admin-detail-filter");
  form.noValidate = true;
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    onSubmit();
  });
  const submit = element("button", "admin-button admin-button-secondary admin-button-small", "应用筛选");
  submit.type = "submit";
  const reset = element("button", "admin-button admin-button-quiet admin-button-small", "重置");
  reset.type = "button";
  reset.addEventListener("click", onReset);
  form.append(submit, reset);
  return form;
}

function optionSelect(options, value = "") {
  const select = document.createElement("select");
  options.forEach(([optionValue, label]) => {
    const option = document.createElement("option");
    option.value = optionValue;
    option.textContent = label;
    option.selected = optionValue === value;
    select.appendChild(option);
  });
  return select;
}

async function readConversationPage(userId, page) {
  const data = await adminApi(
    `${ADMIN_ENDPOINTS.userConversations(userId)}${queryString({ page, limit: ADMIN_DETAIL_LIMIT })}`
  );
  // Retain just the displayed page, not the conversation metadata or message bodies.
  const rows = extractItems(data).map((row) => ({
    id: String(firstValue(row, ["id", "conversation_id", "upstream_conversation_id"])).trim(),
    title: row?.title || row?.peer_name || "未命名会话",
    peerUid: row?.peer_upstream_uid || row?.peer_uid || "未提供",
    sent: row?.sent_count,
    received: row?.received_count,
    unread: row?.unread_count,
    lastMessageAt: row?.last_message_at,
  }));
  return { rows, meta: paginationMeta(data, page, ADMIN_DETAIL_LIMIT, rows.length) };
}

async function loadUserConversations(page = 1, returnId = "") {
  const requestedPage = Math.max(1, Number(page) || 1);
  ADMIN_STATE.selectedConversation = null;
  ADMIN_STATE.detailPage = requestedPage;
  const requestState = beginUserDetailRequest("messages");
  if (!requestState.userId) return;
  const container = $("admin-user-detail-content");
  renderLoading(container, "正在加载聊天会话");
  $("admin-user-detail-pagination").replaceChildren();
  try {
    const { rows, meta } = await readConversationPage(requestState.userId, requestedPage);
    if (!isCurrentUserDetailRequest(requestState)) return;
    ADMIN_STATE.detailPage = meta.page;
    const shell = detailTableShell(container, "会话列表", resultSummaryText(meta, rows.length));
    shell.region.classList.add("admin-conversation-list");
    let returnButton;
    renderTable(
      shell.region,
      [
        { label: "会话名称", className: "admin-peer-name", render: (row) => row.title },
        { label: "对方用户编号", className: "admin-peer-uid", render: (row) => row.peerUid },
        { label: "发送数量", className: "admin-peer-sent", render: (row) => formatNumber(row.sent) },
        { label: "接收数量", className: "admin-peer-received", render: (row) => formatNumber(row.received) },
        {
          label: "未读数量", className: "admin-peer-unread",
          render: (row) => element("span", Number(row.unread) > 0 ? "admin-unread-count" : "", formatNumber(row.unread)),
        },
        { label: "最近消息时间", className: "admin-peer-time", render: (row) => formatDate(row.lastMessageAt) },
        {
          label: "操作", className: "admin-peer-open",
          render: (row) => {
            const button = element("button", "admin-button admin-button-secondary admin-button-small", "查看消息");
            button.setAttribute("aria-label", "查看消息，" + row.title);
            button.type = "button";
            button.disabled = !row.id;
            if (returnId && row.id === returnId) returnButton = button;
            button.addEventListener("click", () => void loadConversationMessages({ rows, meta, index: rows.indexOf(row) }));
            return button;
          },
        },
      ],
      rows,
      "该用户暂无聊天会话"
    );
    renderPagination($("admin-user-detail-pagination"), meta, (nextPage) => void loadUserConversations(nextPage), "会话");
    if (returnButton) {
      returnButton.focus({ preventScroll: true });
      returnButton.closest("tr").scrollIntoView({ block: "nearest" });
    }
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(container, error);
  }
}

function adjacentConversationIndex(rows, start, step) {
  for (let i = start + step; i >= 0 && i < rows.length; i += step) {
    if (rows[i].id && rows[i].id !== rows[start]?.id) return i;
  }
  return -1;
}

async function crossConversationPage(selection, step, controls) {
  const { rows, index, meta } = selection;
  const requestState = beginUserDetailRequest("messages");
  const position = controls.querySelector(".admin-conversation-position");
  const count = position.textContent;
  position.textContent = "切换中";
  controls.disabled = true;
  controls.setAttribute("aria-busy", "true");
  try {
    const page = meta.page + step;
    const next = await readConversationPage(requestState.userId, page);
    if (!isCurrentUserDetailRequest(requestState)) return;
    // New activity can push the current conversation across the page boundary.
    const anchor = next.rows.findIndex((row) => row.id === rows[index].id);
    const start = anchor >= 0 ? anchor : (step < 0 ? next.rows.length : -1);
    const target = adjacentConversationIndex(next.rows, start, step);
    if (target < 0 || next.meta.page !== page) {
      toast("会话列表已变化，请返回列表查看最新顺序。");
      return;
    }
    return loadConversationMessages({ ...next, index: target }, 1, step);
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) toast(error.message || "会话加载失败，请重试", "error");
  } finally {
    position.textContent = count;
    controls.removeAttribute("aria-busy");
    controls.disabled = false;
  }
}

// A wrapped name or large system font can make a pinned switcher cover the transcript.
const conversationSizeObserver = typeof ResizeObserver === "function" ? new ResizeObserver((entries) => {
  for (const { target } of entries) {
    if (!target.isConnected) conversationSizeObserver.unobserve(target);
    else target.classList.toggle("fits-sticky", target.offsetHeight <= 156);
  }
}) : null;

function conversationHeader(selection) {
  const { rows, index, meta } = selection;
  const current = rows[index];
  const toolbar = element("div", "admin-conversation-header");
  const identity = element("div", "admin-detail-toolbar-copy");
  const title = element("h3", "", current.title);
  title.id = "admin-conversation-title";
  title.title = current.title;
  title.tabIndex = -1;
  identity.append(title, element("p", "", `对方用户编号 ${current.peerUid} · 最新在前`));

  const controls = element("fieldset", "admin-conversation-nav");
  controls.setAttribute("aria-label", "切换会话");
  const position = formatNumber((meta.page - 1) * meta.limit + index + 1);
  const count = meta.total === null ? `第 ${position} 个` : `${position} / ${formatNumber(meta.total)}`;
  const stepButton = (step, label) => {
    const button = element("button", "admin-button admin-button-secondary", label);
    button.type = "button";
    const arrow = adminIcon("back");
    if (step < 0) button.prepend(arrow);
    else button.append(arrow);
    const target = adjacentConversationIndex(rows, index, step);
    const hasPage = step < 0 ? meta.page > 1 : meta.hasMore;
    button.disabled = target < 0 && !hasPage;
    button.addEventListener("click", () => {
      if (target >= 0) void loadConversationMessages({ ...selection, index: target }, 1, step);
      else if (hasPage) void crossConversationPage(selection, step, controls);
    });
    return button;
  };
  const previous = stepButton(-1, "上一个会话");
  const next = stepButton(1, "下一个会话");
  controls.append(previous, element("span", "admin-conversation-position", count), next);
  const back = element("button", "admin-button admin-button-quiet", "返回会话列表");
  back.type = "button";
  back.addEventListener("click", () => void loadUserConversations(meta.page, current.id));
  toolbar.append(identity, controls, back);
  return { toolbar, title, controls, previous, next };
}

const ADMIN_MESSAGE_KINDS = new Map([
  ["text", "文本"], ["image", "图片"], ["photo", "图片"], ["timimageelem", "图片"], ["video", "视频"],
  ["flash", "闪图"], ["flash_image", "闪图"], ["flash_photo", "闪图"],
  ["audio", "语音"], ["voice", "语音"], ["file", "文件"], ["location", "位置"],
  ["face", "表情"], ["timfaceelem", "表情"], ["sticker", "表情"], ["system", "系统"], ["custom", "自定义"],
]);

const ADMIN_MESSAGE_STATES = new Map([
  ["delivered", "已送达"], ["sent", "已发送"], ["received", "已接收"],
  ["read", "已读"], ["unread", "未读"], ["accepted", "已受理"],
  ["revoked", "已撤回"], ["cancelled", "已取消"],
]);

function archiveMessageStatus(row) {
  const state = String(row.status || "").trim().toLowerCase();
  return row.revoked === true || state === "recalled" ? "revoked" : state;
}

function archiveMessageBadge(row) {
  const status = archiveMessageStatus(row);
  const badge = statusBadge(status || "archived");
  if (ADMIN_MESSAGE_STATES.has(status)) badge.textContent = ADMIN_MESSAGE_STATES.get(status);
  if (status === "revoked") badge.dataset.tone = "neutral";
  return badge;
}

function archiveMessageType(row) {
  const type = String(row.message_type || row.kind || "").trim();
  return ADMIN_MESSAGE_KINDS.get(type.toLowerCase()) || type || "未提供";
}

function archiveMessageBody(row, index, requestState) {
  const status = archiveMessageStatus(row);
  const revoked = status === "revoked";
  const body = revoked ? "" : String(row.body || row.text || "").replace(/\r\n?/g, "\n");
  const type = String(row.message_type || "").toLowerCase();
  const photo = ["image", "photo", "timimageelem"].includes(type);
  const sticker = ["face", "timfaceelem", "sticker"].includes(type);
  const attachment = ["file", "attachment", "timfileelem"].includes(type);
  const visible = !revoked && !["deleted", "removed", "expired"].includes(status);
  let thumbnail = null;
  if (visible && (photo || sticker || attachment) && row.id && row.conversation_id && row.preview_media_id) {
    const media = { id: row.preview_media_id, message_id: row.id, conversation_id: row.conversation_id };
    thumbnail = mediaThumbnailButton(media, requestState, formatDate(row.occurred_at || row.created_at));
  }
  if (!body.trim() || (photo && /^\[(图片|image|photo)\]$/i.test(body.trim())) ||
      (sticker && thumbnail && /^\[(表情|动画表情|face|sticker)\]$/i.test(body.trim()))) {
    const hint = revoked ? "消息已撤回" : photo ? "图片暂无预览" : "无文字内容";
    return thumbnail || element("span", "admin-table-muted", hint);
  }
  const block = element("div", "admin-message-body");
  if (thumbnail) block.appendChild(thumbnail);
  const text = element("div", "admin-message-text");
  block.appendChild(text);
  // Only preview very long entries. Never insert markup or keep a second, hidden transcript.
  if (body.length > 220 || body.split("\n", 6).length > 5) {
    const preview = Array.from(body.split("\n", 3).join("\n")).slice(0, 100).join("").trimEnd() + "…";
    text.id = "admin-message-text-" + index;
    text.textContent = preview;
    const toggle = element("button", "admin-button admin-button-quiet admin-button-small", "展开正文");
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", text.id);
    toggle.addEventListener("click", () => {
      const expand = toggle.getAttribute("aria-expanded") !== "true";
      text.textContent = expand ? body : preview;
      toggle.textContent = expand ? "收起正文" : "展开正文";
      toggle.setAttribute("aria-expanded", String(expand));
      if (!expand) toggle.scrollIntoView({ block: "nearest" });
    });
    block.prepend(toggle);
  } else {
    text.textContent = body;
  }
  if (row.body_truncated === true) block.appendChild(element("span", "admin-table-muted", "服务端仅返回部分正文"));
  return block;
}

async function loadConversationMessages(selection, page = 1, step = 0) {
  const conversation = selection.rows[selection.index];
  if (!conversation?.id) return;
  const changing = ADMIN_STATE.selectedConversation !== selection;
  ADMIN_STATE.selectedConversation = selection;
  const requestedPage = Math.max(1, Number(page) || 1);
  ADMIN_STATE.detailPage = requestedPage;
  const requestState = beginUserDetailRequest("messages");
  if (!requestState.userId) return;
  const container = $("admin-user-detail-content");
  const { toolbar, title, controls, previous, next } = conversationHeader(selection);
  const tableRegion = element("div", "admin-table-region admin-message-list");
  tableRegion.setAttribute("role", "region");
  tableRegion.setAttribute("aria-labelledby", title.id);
  controls.disabled = true;
  renderLoading(tableRegion, "正在加载聊天消息");
  replaceLoaded(container, toolbar, tableRegion);
  conversationSizeObserver?.disconnect();
  conversationSizeObserver?.observe(toolbar);
  $("admin-user-detail-pagination").replaceChildren();
  if (changing) {
    title.focus({ preventScroll: true });
    if (step && container.getBoundingClientRect().top < document.querySelector(".admin-topbar").getBoundingClientRect().bottom) {
      container.scrollIntoView({ block: "start" });
    } else {
      toolbar.scrollIntoView({ block: "nearest" });
    }
  }
  try {
    const data = await adminApi(
      `${ADMIN_ENDPOINTS.userMessages(requestState.userId)}${queryString({
        conversation_id: conversation.id,
        page: requestedPage,
        limit: ADMIN_DETAIL_LIMIT,
      })}`
    );
    if (!isCurrentUserDetailRequest(requestState)) return;
    const rows = extractItems(data);
    if (rows.some((row) => row.conversation_id && String(row.conversation_id) !== conversation.id)) {
      throw new AdminApiError("返回的消息与所选会话不一致，请重新加载。");
    }
    renderTable(
      tableRegion,
      [
        { label: "时间", className: "admin-message-time", render: (row) => formatDate(row.occurred_at || row.sent_at || row.created_at) },
        { label: "方向", className: "admin-message-direction", render: (row) => formatStatus(row.direction) },
        { label: "类型", className: "admin-message-kind", render: archiveMessageType },
        { label: "消息正文", className: "admin-message-content", render: (row, index) => archiveMessageBody(row, index, requestState) },
        { label: "状态", className: "admin-message-state", render: archiveMessageBadge },
      ],
      rows,
      "该会话暂无已归档消息"
    );
    observeMediaThumbnails(tableRegion, requestState);
    const meta = paginationMeta(data, requestedPage, ADMIN_DETAIL_LIMIT, rows.length);
    renderPagination($("admin-user-detail-pagination"), meta, (nextPage) => void loadConversationMessages(selection, nextPage), "消息");
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(tableRegion, error);
  } finally {
    if (isCurrentUserDetailRequest(requestState)) {
      controls.disabled = false;
      if (step && document.activeElement === title) {
        (step < 0 ? previous : next).focus({ preventScroll: true });
      }
    }
  }
}

function mediaThumbnailButton(media, requestState, label) {
  const button = element("button", "admin-media-thumb");
  button.type = "button";
  button.setAttribute("aria-haspopup", "dialog");
  button.setAttribute("aria-label", "查看大图，" + label);
  const img = document.createElement("img");
  img.width = img.height = 80;
  img.alt = "";
  img.decoding = "async";
  img.referrerPolicy = "no-referrer";
  img.dataset.thumbnail = ADMIN_ENDPOINTS.userMediaThumbnail(requestState.userId, media.id);
  button.appendChild(img);
  button.addEventListener("click", () => void accessMedia(media, button, requestState));
  return button;
}

function mediaFileCell(row, requestState) {
  const cell = element("div", "admin-media-file");
  const name = row.original_filename || row.filename;
  const file = name || archiveMessageType(row);
  if (row.id && row.download_available && row.thumbnail_available) {
    cell.appendChild(mediaThumbnailButton(row, requestState, file));
  }
  const size = formatBytes(row.size_bytes ?? row.size);
  const meta = name ? [archiveMessageType(row), size].join(" · ") : size;
  const copy = primaryCell(file, meta);
  copy.firstElementChild.title = file;
  cell.appendChild(copy);
  return cell;
}

// Avoid downloading whole private originals or queueing 50 R2 reads on page load.
function observeMediaThumbnails(region, requestState) {
  const images = region.querySelectorAll("img[data-thumbnail]");
  if (!images.length) return;
  const waiting = new Set();
  let active = 0;
  let paused = true;
  function offerRetry(img) {
    const button = img.closest("button");
    const retry = element("button", "admin-button admin-button-secondary admin-button-small admin-thumbnail-retry", "重试预览");
    retry.type = "button";
    retry.title = "缩略图加载失败，点击重试";
    retry.addEventListener("click", () => {
      if (paused || !isCurrentUserDetailRequest(requestState)) return;
      const focused = document.activeElement === retry;
      img.removeAttribute("src");
      retry.replaceWith(button);
      if (focused) button.focus({ preventScroll: true });
      waiting.add(img);
      pump();
    });
    const focused = document.activeElement === button;
    button.replaceWith(retry);
    if (focused) retry.focus({ preventScroll: true });
  }
  function pump() {
    if (paused || !isCurrentUserDetailRequest(requestState)) return;
    for (const img of waiting) {
      if (active >= 2) break;
      waiting.delete(img);
      observer?.unobserve(img);
      if (!img.isConnected || img.hasAttribute("src")) continue;
      active += 1;
      const finish = (event) => {
        img.onload = img.onerror = null;
        active -= 1;
        if (event.type === "error" && img.isConnected && isCurrentUserDetailRequest(requestState)) offerRetry(img);
        pump();
      };
      img.onload = img.onerror = finish;
      img.src = img.dataset.thumbnail;
    }
  }
  const observer = typeof IntersectionObserver === "function" ? new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) waiting.add(entry.target);
      else waiting.delete(entry.target);
    }
    pump();
  }, { rootMargin: "120px 0px" }) : null;
  // Image requests don't pass through adminApi. Pause independently while hidden,
  // then revalidate visible rows without replacing the table or losing scroll.
  mediaThumbnails = {
    start() {
      if (!paused || !isCurrentUserDetailRequest(requestState)) return;
      paused = false;
      images.forEach((img) => {
        if (!img.isConnected) return;
        if (observer) observer.observe(img);
        else waiting.add(img);
      });
      pump();
    },
    stop() {
      paused = true;
      observer?.disconnect();
      observer?.takeRecords();
      waiting.clear();
      active = 0;
      images.forEach((img) => {
        img.onload = img.onerror = null;
        img.removeAttribute("src");
      });
    },
  };
  mediaThumbnails.start();
}

function mediaRetentionLabel(row) {
  if (row.deleted_at || row.status === "deleted") return "—";
  if (row.retention_mode === "manual") return "长期保留";
  return row.retention_expires_at ? "至 " + formatDate(row.retention_expires_at) : "—";
}

async function loadUserMedia(page = 1) {
  const requestedPage = Math.max(1, Number(page) || 1);
  ADMIN_STATE.detailPage = requestedPage;
  const requestState = beginUserDetailRequest("media");
  if (!requestState.userId) return;
  const container = $("admin-user-detail-content");
  renderLoading(container, "正在加载媒体记录");
  $("admin-user-detail-pagination").replaceChildren();
  const state = ADMIN_STATE.detailFilters.mediaState || "all";
  try {
    const data = await adminApi(
      `${ADMIN_ENDPOINTS.userMedia(requestState.userId)}${queryString({ page: requestedPage, limit: ADMIN_DETAIL_LIMIT, state })}`
    );
    if (!isCurrentUserDetailRequest(requestState)) return;
    const rows = extractItems(data);
    const meta = paginationMeta(data, requestedPage, ADMIN_DETAIL_LIMIT, rows.length);
    const shell = detailTableShell(container, "媒体资源", resultSummaryText(meta, rows.length));
    shell.toolbar.classList.add("admin-media-toolbar");
    shell.region.classList.add("admin-media-list");
    const stateSelect = optionSelect(
      [
        ["all", "全部状态"],
        ["available", "可访问"],
        ["pending", "等待处理"],
        ["uploading", "上传中"],
        ["failed", "处理失败"],
        ["deleting", "正在删除"],
        ["delete_failed", "删除失败"],
        ["delete_blocked", "存储桶不匹配"],
        ["deleted", "已删除"],
      ],
      state
    );
    stateSelect.id = "admin-user-media-state-filter";
    const filter = detailFilterForm(
      () => {
        ADMIN_STATE.detailFilters.mediaState = stateSelect.value || "all";
        void loadUserMedia(1);
      },
      () => {
        ADMIN_STATE.detailFilters.mediaState = "all";
        void loadUserMedia(1);
      }
    );
    filter.prepend(detailFilterField("归档状态", stateSelect));
    shell.toolbar.appendChild(filter);
    renderTable(
      shell.region,
      [
        { label: "文件与预览", className: "admin-file", render: (row) => mediaFileCell(row, requestState) },
        {
          label: "所属会话", className: "admin-file-peer",
          render: (row) => {
            const peerUid = String(firstValue(row, ["conversation_peer_upstream_uid", "peer_upstream_uid"], "")).trim();
            const conversationId = String(firstValue(row, ["upstream_conversation_id", "conversation_id"], "")).trim();
            return primaryCell(
              mediaConversationName(row),
              peerUid ? `对方用户编号 ${peerUid}` : conversationId ? `会话编号 ${conversationId}` : ""
            );
          },
        },
        {
          label: "状态", className: "admin-file-state",
          render: (row) => statusBadge(row.status === "available" && !row.download_available ? "unavailable" : row.status),
        },
        { label: "保存方式", className: "admin-file-retention", render: mediaRetentionLabel },
        {
          label: "操作", className: "admin-file-open",
          render: (row) => {
            const button = element("button", "admin-button admin-button-secondary admin-button-small",
              row.thumbnail_available ? "查看原图" : "查看媒体");
            button.type = "button";
            button.setAttribute("aria-haspopup", "dialog");
            button.disabled = !row.id || row.download_available !== true;
            button.addEventListener("click", () => void accessMedia(row, button, requestState));
            return button;
          },
        },
      ],
      rows,
      "该用户暂无已归档媒体"
    );
    observeMediaThumbnails(shell.region, requestState);
    renderPagination($("admin-user-detail-pagination"), meta, (nextPage) => void loadUserMedia(nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(container, error);
  }
}

async function accessMedia(media, button, requestState) {
  if (!isCurrentUserDetailRequest(requestState) || !button.isConnected || button.disabled) return;
  const sequence = ++mediaAccessSequence;
  const current = () => sequence === mediaAccessSequence && isCurrentUserDetailRequest(requestState);
  await withPending(button, async () => {
    let data;
    try {
      data = await adminApi(ADMIN_ENDPOINTS.userMediaAccess(requestState.userId, media.id), {
        method: "POST",
        body: "{}",
      });
    } catch (error) {
      if (!current()) return;
      throw error;
    }
    if (!current()) return;
    const url = safeHttpUrl(firstValue(data, ["url", "access_url", "signed_url", "view_url"], firstValue(data?.data, ["url", "access_url", "signed_url"], "")));
    if (!url) throw new AdminApiError("服务未返回可用的临时访问地址");
    const returnedMedia = data?.media || data?.data?.media || {};
    const wrongMessage = requestState.tab === "messages" && (
      returnedMedia.message_id !== media.message_id ||
      returnedMedia.conversation_id !== media.conversation_id ||
      returnedMedia.thumbnail_available !== true
    );
    if (String(returnedMedia.id || "") !== String(media.id) || wrongMessage) {
      throw new AdminApiError("返回的文件与所选媒体不一致，请刷新后重试。");
    }
    openMediaDialog(
      { ...media, ...(returnedMedia && typeof returnedMedia === "object" ? returnedMedia : {}) },
      url,
      firstValue(data, ["expires_in"], firstValue(data?.data, ["expires_in"], 0)),
      button
    );
  });
}

async function loadUserRelationships(page = 1) {
  const requestedPage = Math.max(1, Number(page) || 1);
  ADMIN_STATE.detailPage = requestedPage;
  const requestState = beginUserDetailRequest("relationships");
  if (!requestState.userId) return;
  const container = $("admin-user-detail-content");
  renderLoading(container, "正在加载关系数据");
  $("admin-user-detail-pagination").replaceChildren();
  const kind = ADMIN_STATE.detailFilters.relationshipKind || "";
  const state = ADMIN_STATE.detailFilters.relationshipState || "";
  try {
    const data = await adminApi(
      `${ADMIN_ENDPOINTS.userRelationships(requestState.userId)}${queryString({ page: requestedPage, limit: ADMIN_DETAIL_LIMIT, kind, state })}`
    );
    if (!isCurrentUserDetailRequest(requestState)) return;
    const rows = extractItems(data);
    const shell = detailTableShell(container, "关系数据");
    const kindOptions = [
      ["", "全部类型"],
      ...Object.entries(ADMIN_RELATIONSHIP_KIND_LABELS),
    ];
    if (kind && !ADMIN_RELATIONSHIP_KIND_LABELS[kind]) kindOptions.push([kind, "其他关系"]);
    const kindSelect = optionSelect(kindOptions, kind);
    kindSelect.id = "admin-user-relationship-kind-filter";
    const stateSelect = optionSelect(
      [
        ["", "全部状态"],
        ["active", "正常"],
        ["inactive", "已结束"],
      ],
      state
    );
    stateSelect.id = "admin-user-relationship-state-filter";
    const filter = detailFilterForm(
      () => {
        ADMIN_STATE.detailFilters.relationshipKind = kindSelect.value;
        ADMIN_STATE.detailFilters.relationshipState = stateSelect.value;
        void loadUserRelationships(1);
      },
      () => {
        ADMIN_STATE.detailFilters.relationshipKind = "";
        ADMIN_STATE.detailFilters.relationshipState = "";
        void loadUserRelationships(1);
      }
    );
    filter.prepend(detailFilterField("关系类型", kindSelect), detailFilterField("关系状态", stateSelect));
    shell.toolbar.appendChild(filter);
    renderTable(
      shell.region,
      [
        { label: "关系类型", render: (row) => formatRelationshipKind(row.kind) },
        {
          label: "关联用户",
          render: (row) => {
            const subjectUid = row.subject_upstream_uid || row.subject_uid || "";
            return primaryCell(
              row.subject_display_name || row.subject_nickname || "昵称未获取",
              subjectUid ? `用户编号 ${subjectUid}` : ""
            );
          },
        },
        { label: "状态", render: (row) => statusBadge(row.status) },
        { label: "开始时间", render: (row) => formatDate(row.started_at || row.created_at) },
        { label: "结束时间", render: (row) => formatDate(row.ended_at) },
      ],
      rows,
      "该用户暂无关系数据"
    );
    const meta = paginationMeta(data, requestedPage, ADMIN_DETAIL_LIMIT, rows.length);
    renderPagination($("admin-user-detail-pagination"), meta, (nextPage) => void loadUserRelationships(nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(container, error);
  }
}

function tableRowDetails(payload) {
  const details = document.createElement("details");
  const summary = element("summary", "admin-button admin-button-secondary admin-button-small", "查看详情");
  details.appendChild(summary);
  details.addEventListener("toggle", () => {
    summary.textContent = details.open ? "收起详情" : "查看详情";
    if (details.open && !details.querySelector("pre")) {
      details.appendChild(element("pre", "admin-data-block", safeJson(payload)));
    }
  });
  return details;
}

async function loadUserActivities(page = 1) {
  const requestedPage = Math.max(1, Number(page) || 1);
  ADMIN_STATE.detailPage = requestedPage;
  const requestState = beginUserDetailRequest("activities");
  if (!requestState.userId) return;
  const container = $("admin-user-detail-content");
  renderLoading(container, "正在加载活动数据");
  $("admin-user-detail-pagination").replaceChildren();
  const eventType = ADMIN_STATE.detailFilters.activityEventType || "";
  try {
    const data = await adminApi(
      `${ADMIN_ENDPOINTS.userActivities(requestState.userId)}${queryString({ page: requestedPage, limit: ADMIN_DETAIL_LIMIT, event_type: eventType })}`
    );
    if (!isCurrentUserDetailRequest(requestState)) return;
    const rows = extractItems(data);
    const shell = detailTableShell(container, "活动记录");
    const eventInput = document.createElement("input");
    eventInput.id = "admin-user-activity-event-filter";
    eventInput.type = "search";
    eventInput.maxLength = 64;
    eventInput.placeholder = "输入完整事件类型";
    eventInput.value = eventType;
    const filter = detailFilterForm(
      () => {
        ADMIN_STATE.detailFilters.activityEventType = eventInput.value.trim();
        void loadUserActivities(1);
      },
      () => {
        ADMIN_STATE.detailFilters.activityEventType = "";
        void loadUserActivities(1);
      }
    );
    filter.prepend(detailFilterField("事件类型", eventInput));
    shell.toolbar.appendChild(filter);
    renderTable(
      shell.region,
      [
        { label: "发生时间", render: (row) => formatDate(row.occurred_at || row.created_at) },
        { label: "活动类型", render: (row) => row.event_type || row.type || "未提供" },
        { label: "发起用户编号", render: (row) => row.actor_upstream_uid || "未提供" },
        { label: "关联用户编号", render: (row) => row.subject_upstream_uid || "未提供" },
        {
          label: "详细信息",
          render: (row) => tableRowDetails(row.details || row.metadata || {}),
        },
      ],
      rows,
      "该用户暂无活动数据"
    );
    const meta = paginationMeta(data, requestedPage, ADMIN_DETAIL_LIMIT, rows.length);
    renderPagination($("admin-user-detail-pagination"), meta, (nextPage) => void loadUserActivities(nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(container, error);
  }
}

function agentRecordStatusLabel(value) {
  const raw = String(value || "");
  return ADMIN_AGENT_STATUS_LABELS[raw] || raw || "未提供";
}

function agentRecordStatusOptions(kind) {
  const byKind = {
    runs: ["running", "succeeded", "failed", "cancelled"],
    actions: ["queued", "running", "succeeded", "failed", "cancelled", "manual_review"],
    tasks: [
      "queued",
      "deferred",
      "leased",
      "generating",
      "dispatching",
      "succeeded",
      "failed",
      "cancelled",
      "stale",
      "manual_review",
    ],
  };
  return [
    ["", "全部状态"],
    ...(byKind[kind] || []).map((status) => [status, agentRecordStatusLabel(status)]),
  ];
}

function agentRecordColumns(kind) {
  if (kind === "actions") {
    return [
      { label: "入队时间", render: (row) => formatDate(row.queued_at || row.created_at) },
      {
        label: "动作类型",
        render: (row) => ADMIN_AGENT_ACTION_TYPE_LABELS[row.action_type] || row.action_type || "未提供",
      },
      { label: "状态", render: (row) => agentRecordStatusLabel(row.status) },
      {
        label: "来源",
        render: (row) =>
          primaryCell(
            row.trigger_source === "model" ? "模型请求" : row.trigger_source === "schedule" ? "后台调度" : row.trigger_source === "system" ? "系统" : "用户",
            row.approval_source === "user_allowlist" ? "白名单授权" : "用户显式确认"
          ),
      },
      { label: "完成时间", render: (row) => formatDate(row.completed_at || row.cancelled_at) },
      { label: "错误码", render: (row) => row.stable_error_code || "—" },
    ];
  }
  if (kind === "tasks") {
    return [
      { label: "入队时间", render: (row) => formatDate(row.queued_at || row.created_at) },
      {
        label: "任务",
        render: (row) =>
          primaryCell(
            ADMIN_AGENT_ACTION_TYPE_LABELS[row.action_type] || row.action_type || "未提供",
            row.task_type || ""
          ),
      },
      {
        label: "状态",
        render: (row) =>
          primaryCell(
            agentRecordStatusLabel(row.status),
            row.outcome_unknown ? "结果未知，需人工检查" : ""
          ),
      },
      { label: "目标用户编号", render: (row) => row.target_upstream_uid || "—" },
      { label: "计划时间", render: (row) => formatDate(row.scheduled_for) },
      { label: "完成时间", render: (row) => formatDate(row.completed_at) },
      { label: "错误码", render: (row) => row.stable_error_code || "—" },
    ];
  }
  return [
    { label: "开始时间", render: (row) => formatDate(row.started_at || row.created_at) },
    {
      label: "运行类型",
      render: (row) => ADMIN_AGENT_RUN_TYPE_LABELS[row.run_type] || row.run_type || "未提供",
    },
    { label: "状态", render: (row) => agentRecordStatusLabel(row.status) },
    { label: "对方用户编号", render: (row) => row.peer_upstream_uid || "—" },
    {
      label: "用量",
      render: (row) =>
        primaryCell(
          `输入 ${formatNumber(row.input_tokens ?? 0)} / 输出 ${formatNumber(row.output_tokens ?? 0)} token`,
          row.latency_ms !== null && row.latency_ms !== undefined ? `耗时 ${formatNumber(row.latency_ms)} 毫秒` : ""
        ),
    },
    { label: "失败码", render: (row) => row.failure_code || "—" },
  ];
}

async function loadUserAgentRecords(page = 1) {
  const requestedPage = Math.max(1, Number(page) || 1);
  ADMIN_STATE.detailPage = requestedPage;
  const requestState = beginUserDetailRequest("agent");
  if (!requestState.userId) return;
  const container = $("admin-user-detail-content");
  renderLoading(container, "正在加载 AI 助手记录");
  $("admin-user-detail-pagination").replaceChildren();
  const kind = ADMIN_AGENT_RECORD_KIND_META[ADMIN_STATE.detailFilters.agentRecordKind]
    ? ADMIN_STATE.detailFilters.agentRecordKind
    : "runs";
  const status = ADMIN_STATE.detailFilters.agentRecordStatus || "";
  const runType = kind === "runs" ? ADMIN_STATE.detailFilters.agentRunType || "" : "";
  const endpoint =
    kind === "actions"
      ? ADMIN_ENDPOINTS.userAgentActions(requestState.userId)
      : kind === "tasks"
        ? ADMIN_ENDPOINTS.userAutonomyTasks(requestState.userId)
        : ADMIN_ENDPOINTS.userAgentRuns(requestState.userId);
  const query = { page: requestedPage, limit: ADMIN_DETAIL_LIMIT, status };
  if (runType) query.run_type = runType;
  try {
    const data = await adminApi(`${endpoint}${queryString(query)}`);
    if (!isCurrentUserDetailRequest(requestState)) return;
    const rows = extractItems(data);
    const shell = detailTableShell(container, "AI 助手记录", "只读记录，不含提示词、密钥或正文");
    const kindSelect = optionSelect(
      Object.entries(ADMIN_AGENT_RECORD_KIND_META).map(([value, meta]) => [value, meta.label]),
      kind
    );
    kindSelect.id = "admin-user-agent-kind-filter";
    kindSelect.addEventListener("change", () => {
      ADMIN_STATE.detailFilters.agentRecordKind = kindSelect.value;
      ADMIN_STATE.detailFilters.agentRecordStatus = "";
      ADMIN_STATE.detailFilters.agentRunType = "";
      void loadUserAgentRecords(1);
    });
    const statusSelect = optionSelect(agentRecordStatusOptions(kind), status);
    statusSelect.id = "admin-user-agent-status-filter";
    const filter = detailFilterForm(
      () => {
        ADMIN_STATE.detailFilters.agentRecordStatus = statusSelect.value;
        if (kind === "runs") {
          const runTypeSelect = $("admin-user-agent-run-type-filter");
          ADMIN_STATE.detailFilters.agentRunType = runTypeSelect ? runTypeSelect.value : "";
        }
        void loadUserAgentRecords(1);
      },
      () => {
        ADMIN_STATE.detailFilters.agentRecordStatus = "";
        ADMIN_STATE.detailFilters.agentRunType = "";
        void loadUserAgentRecords(1);
      }
    );
    const filterFields = [
      detailFilterField("记录类型", kindSelect),
      detailFilterField("状态", statusSelect),
    ];
    if (kind === "runs") {
      const runTypeSelect = optionSelect(
        [["", "全部运行类型"], ...Object.entries(ADMIN_AGENT_RUN_TYPE_LABELS)],
        runType
      );
      runTypeSelect.id = "admin-user-agent-run-type-filter";
      filterFields.push(detailFilterField("运行类型", runTypeSelect));
    }
    filter.prepend(...filterFields);
    shell.toolbar.appendChild(filter);
    renderTable(
      shell.region,
      agentRecordColumns(kind),
      rows,
      "该用户暂无对应的 AI 助手记录"
    );
    const meta = paginationMeta(data, requestedPage, ADMIN_DETAIL_LIMIT, rows.length);
    renderPagination($("admin-user-detail-pagination"), meta, (nextPage) => void loadUserAgentRecords(nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(container, error);
  }
}

async function loadUserRawResponses(page = 1) {
  ADMIN_STATE.rawDetailVisible = false;
  const requestedPage = Math.max(1, Number(page) || 1);
  ADMIN_STATE.detailPage = requestedPage;
  const requestState = beginUserDetailRequest("raw");
  if (!requestState.userId) return;
  const container = $("admin-user-detail-content");
  renderLoading(container, "正在加载原始响应记录");
  $("admin-user-detail-pagination").replaceChildren();
  try {
    const data = await adminApi(
      `${ADMIN_ENDPOINTS.userRawResponses(requestState.userId)}${queryString({ page: requestedPage, limit: ADMIN_DETAIL_LIMIT })}`
    );
    if (!isCurrentUserDetailRequest(requestState)) return;
    const rows = extractItems(data);
    const shell = detailTableShell(container, "原始响应索引", "查看正文需先解锁敏感访问");
    renderTable(
      shell.region,
      [
        { label: "接收时间", render: (row) => formatDate(row.received_at || row.created_at) },
        { label: "上游接口", render: (row) => row.endpoint || "未提供" },
        { label: "网络状态码", render: (row) => textOrDash(row.http_status) },
        { label: "失效时间", render: (row) => formatDate(row.expires_at) },
        {
          label: "操作",
          render: (row) => {
            const button = element("button", "admin-button admin-button-primary admin-button-small", "查看响应内容");
            button.type = "button";
            button.disabled = !row.id;
            button.addEventListener("click", () => void loadRawResponseDetail(row, button));
            return button;
          },
        },
      ],
      rows,
      "该用户暂无保留期内的原始响应"
    );
    const meta = paginationMeta(data, requestedPage, ADMIN_DETAIL_LIMIT, rows.length);
    renderPagination($("admin-user-detail-pagination"), meta, (nextPage) => void loadUserRawResponses(nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(container, error);
  }
}

async function loadRawResponseDetail(record, button) {
  if (!credentialsUnlocked()) {
    openUnlockDialog("", record);
    return;
  }
  const requestState = beginUserDetailRequest("raw");
  if (!requestState.userId) return;
  const task = async () => {
    let data;
    try {
      data = await adminApi(ADMIN_ENDPOINTS.userRawResponse(requestState.userId, record.id));
    } catch (error) {
      if (error instanceof AdminApiError && error.status === 403) {
        if (isCurrentUserDetailRequest(requestState)) {
          clearUnlockState();
          toast("敏感访问解锁已失效，请重新验证", "error", 4200);
        }
        return;
      }
      if (!isCurrentUserDetailRequest(requestState)) return;
      throw error;
    }
    if (!isCurrentUserDetailRequest(requestState, { requireUnlocked: true })) return;
    const container = $("admin-user-detail-content");
    container.replaceChildren();
    const heading = element("div", "admin-panel-heading");
    const copy = element("div");
    copy.append(
      element("h3", "", record.endpoint || "原始响应"),
      element("p", "admin-record-meta", `接收时间 ${formatDate(record.received_at || record.created_at)}`)
    );
    const back = element("button", "admin-button admin-button-secondary", "返回响应列表");
    back.type = "button";
    back.addEventListener("click", () => void loadUserRawResponses(ADMIN_STATE.detailPage));
    heading.append(copy, back);
    const payload = data.payload || data.response || data.raw_response?.payload || data.data?.raw_response?.payload || data.data?.payload || data.data || data;
    const pre = element("pre", "admin-data-block");
    pre.textContent = safeJson(payload);
    container.append(heading, pre);
    ADMIN_STATE.rawDetailVisible = true;
    $("admin-user-detail-pagination").replaceChildren();
    markPageUpdated();
  };
  if (button) await withPending(button, task);
  else await task();
}

function credentialsUnlocked() {
  return ADMIN_STATE.unlockUntil > Date.now();
}

function renderCredentialsTab() {
  const container = $("admin-user-detail-content");
  replaceLoaded(container);
  $("admin-user-detail-pagination").replaceChildren();
  const panel = element("div", "admin-sensitive-panel");
  panel.appendChild(
    element(
      "p",
      "",
      credentialsUnlocked()
        ? `敏感凭据已临时解锁，最晚于 ${formatDate(ADMIN_STATE.unlockUntil)} 自动锁定。`
        : "查看明文账号、手机号、密码和上游凭据前，需重新验证管理员密码与身份验证器。"
    )
  );
  const button = element(
    "button",
    credentialsUnlocked() ? "admin-button admin-button-danger" : "admin-button admin-button-primary",
    credentialsUnlocked() ? "查看该用户明文凭据" : "验证并解锁敏感凭据"
  );
  button.type = "button";
  button.addEventListener("click", () => {
    if (credentialsUnlocked()) void viewUserCredentials(ADMIN_STATE.selectedUserId);
    else openUnlockDialog(ADMIN_STATE.selectedUserId);
  });
  panel.appendChild(button);
  container.appendChild(panel);
}

function openUnlockDialog(userId = "", rawResponse = null) {
  if (!ADMIN_STATE.me?.totp_enabled) {
    toast("请先在安全设置中绑定身份验证器", "error", 4200);
    void activateView("security");
    return;
  }
  ADMIN_STATE.pendingCredentialUserId = String(userId || "");
  ADMIN_STATE.pendingRawResponse = rawResponse && typeof rawResponse === "object" ? rawResponse : null;
  clearInputValues($("admin-unlock-form"));
  $("admin-unlock-message").textContent = "";
  const dialog = $("admin-unlock-dialog");
  if (!dialog.open) dialog.showModal();
  setTimeout(() => $("admin-unlock-password").focus(), 0);
}

function closeUnlockDialog() {
  ADMIN_STATE.pendingCredentialUserId = "";
  ADMIN_STATE.pendingRawResponse = null;
  clearInputValues($("admin-unlock-form"));
  $("admin-unlock-message").textContent = "";
  const dialog = $("admin-unlock-dialog");
  if (dialog.open) dialog.close();
}

function setUnlockUntil(value, reason) {
  const parsed = new Date(value).getTime();
  ADMIN_STATE.unlockUntil = Number.isFinite(parsed) && parsed > Date.now() ? parsed : Date.now() + 15 * 60 * 1000;
  ADMIN_STATE.unlockReason = String(reason || "").trim();
  clearInterval(ADMIN_STATE.unlockTimer);
  ADMIN_STATE.unlockTimer = setInterval(() => {
    if (!credentialsUnlocked()) {
      clearUnlockState();
      if (ADMIN_STATE.selectedUserTab === "credentials") renderCredentialsTab();
    } else {
      updateUnlockStatus({ renderSummary: false });
    }
  }, 1000);
  updateUnlockStatus();
}

function updateUnlockStatus({ renderSummary = true } = {}) {
  const unlocked = credentialsUnlocked();
  const status = $("admin-unlock-status");
  const lockButton = $("admin-lock-sensitive");
  status.hidden = !unlocked;
  lockButton.hidden = !unlocked;
  if (unlocked) {
    const remaining = Math.max(0, Math.ceil((ADMIN_STATE.unlockUntil - Date.now()) / 1000));
    const minutes = Math.floor(remaining / 60);
    const seconds = remaining % 60;
    status.textContent = `敏感访问剩余 ${minutes} 分 ${String(seconds).padStart(2, "0")} 秒`;
  } else {
    status.textContent = "敏感访问已锁定";
  }
  if (renderSummary) renderSecuritySummary();
}

async function viewUserCredentials(userId) {
  if (!credentialsUnlocked()) {
    openUnlockDialog(userId);
    return;
  }
  const requestState = captureUserDetailRequest("credentials");
  if (!requestState.userId || requestState.userId !== String(userId || "")) return;
  try {
    const data = await adminApi(ADMIN_ENDPOINTS.userCredentials(requestState.userId), {
      method: "POST",
      body: JSON.stringify({}),
    });
    if (!isCurrentUserDetailRequest(requestState, { requireUnlocked: true })) return;
    const credentials = data.credentials || data.data?.credentials || data.data || data;
    showCredentialDialog(credentials);
  } catch (error) {
    if (error instanceof AdminApiError && error.status === 403) {
      if (isCurrentUserDetailRequest(requestState)) {
        clearUnlockState();
        renderCredentialsTab();
        toast("敏感凭据解锁已失效，请重新验证", "error", 4200);
      }
      return;
    }
    if (isCurrentUserDetailRequest(requestState) && !(error instanceof AdminAuthExpiredError)) {
      toast(error?.message || "凭据读取失败", "error", 4200);
    }
  }
}

function showCredentialDialog(credentials) {
  clearCredentialDisplay();
  const container = $("admin-credentials-content");
  const fields = [
    ["登录账号", credentials.login_account],
    ["手机号", credentials.phone],
    ["登录密码", credentials.password],
    ["上游凭据", credentials.token],
    ["上游凭据失效时间", credentials.token_expires_at ? formatDate(credentials.token_expires_at) : "未提供"],
  ];
  fields.forEach(([label, value]) => {
    const row = element("div", "admin-credential-row");
    row.append(element("strong", "", label));
    const pre = document.createElement("pre");
    pre.textContent = value === null || value === undefined || value === "" ? "未保存" : String(value);
    row.appendChild(pre);
    container.appendChild(row);
  });
  const dialog = $("admin-credentials-dialog");
  if (!dialog.open) dialog.showModal();
  ADMIN_STATE.credentialDisplayTimer = setTimeout(() => {
    clearCredentialDisplay();
    toast("明文凭据显示已自动清除", "info");
  }, CREDENTIAL_DISPLAY_MS);
}

const AUDIT_ACTION_LABELS = {
  "admin.login_succeeded": "管理员登录成功",
  "admin.login_failed": "管理员登录失败",
  "admin.logout": "管理员退出",
  "admin.overview_view": "查看运行概览",
  "admin.password_changed": "修改管理员密码",
  "admin.totp_enrollment_started": "开始绑定身份验证器",
  "admin.totp_enabled": "启用身份验证器",
  "credentials.unlock": "解锁敏感访问",
  "credentials.lock": "锁定敏感访问",
  "credentials.view": "查看用户明文凭据",
  "credentials.view_failed": "查看用户凭据失败",
  "invite.list": "查看邀请码列表",
  "invite.create": "创建邀请码",
  "invite.disable": "禁用邀请码",
  "invite.policy_view": "查看邀请码准入策略",
  "invite.policy_changed": "修改邀请码准入策略",
  "user.list": "查看用户列表",
  "user.view": "查看用户详情",
  "user.status_changed": "修改用户状态",
  "user.media_quota_changed": "调整用户媒体额度",
  "user.admin_phone_login": "管理员通过手机号登录用户端",
  "user.match_pool_online_list_changed": "修改主动私信授权",
  "user.nearby_custom_city_changed": "修改自定义城市授权",
  "user.moment_view_task_changed": "修改浏览任务同步与自动领奖权限",
  "user.byok_model_runner_changed": "修改用户 BYOK 模型运行器授权",
  "ai.model_runner_control_view": "查看 BYOK 模型运行器全局状态",
  "ai.model_runner_global_changed": "修改 BYOK 模型运行器全局开关",
  "ai.account_actions_control_view": "查看模型账号动作执行全局状态",
  "ai.account_actions_global_changed": "修改模型账号动作执行全局开关",
  "user.byok_account_actions_changed": "修改用户模型账号动作执行授权",
  "ai.autonomous_agent_control_view": "查看无人值守运营 Agent 全局状态",
  "ai.autonomous_agent_global_changed": "修改无人值守运营 Agent 全局开关",
  "user.byok_autonomous_agent_changed": "修改用户无人值守运营 Agent 授权",
  "ai.model_connection_saved": "保存个人模型连接",
  "ai.agent_settings_saved": "保存个人模型运行器设置",
  "ai.model_connection_tested": "测试个人模型连接",
  "ai.style_profile_analyzed": "分析个人语言风格",
  "ai.reply_draft_generated": "生成回复草稿",
  "ai.execution_settings_changed": "修改模型账号动作执行设置",
  "ai.autonomy_settings_changed": "修改无人值守自治设置",
  "ai.account_action_executed": "执行模型请求的账号动作",
  "ai.reply_generated_and_sent": "生成并发送模型回复",
  "conversation.list": "查看用户会话",
  "message.list": "查看归档消息",
  "media.list": "查看媒体列表",
  "media.access": "访问媒体资源",
  "media.thumbnail": "查看图片缩略图",
  "relationship.list": "查看关系数据",
  "activity.list": "查看活动记录",
  "agent_run.list": "查看模型运行记录",
  "agent_action.list": "查看动作执行记录",
  "autonomy_task.list": "查看自治任务记录",
  "raw_response.list": "查看原始响应索引",
  "raw_response.view": "查看原始响应内容",
  "audit.list": "查询审计日志",
};

function auditActionLabel(value) {
  const raw = String(value || "");
  return AUDIT_ACTION_LABELS[raw] || raw || "未提供";
}

function populateAuditActionOptions() {
  const datalist = $("admin-audit-action-options");
  if (!datalist) return;
  datalist.replaceChildren();
  Object.entries(AUDIT_ACTION_LABELS).forEach(([action, label]) => {
    const option = document.createElement("option");
    option.value = action;
    option.label = label;
    datalist.appendChild(option);
  });
}

function auditActionCell(value) {
  const raw = String(value || "");
  const wrapper = element("div", "admin-audit-action");
  const label = auditActionLabel(raw);
  wrapper.append(element("strong", "", label));
  if (raw && raw !== label) wrapper.appendChild(element("span", "", raw));
  return wrapper;
}

function auditActorLabel(value) {
  const labels = { admin: "管理员", system: "系统任务", user: "用户" };
  return labels[String(value || "").toLowerCase()] || textOrDash(value);
}

const AUDIT_RESOURCE_LABELS = new Map([
  ["user", "用户"], ["user_quota", "用户额度"], ["user_feature", "用户权限"],
  ["admin_user", "管理员"], ["admin_session", "管理会话"], ["external_account", "上游账号"],
  ["system_overview", "运行概览"], ["system_feature", "全局设置"], ["invite_code", "邀请码"],
  ["conversation", "会话"], ["message", "消息"], ["media_object", "媒体资源"],
  ["relationship", "关系"], ["activity_event", "活动"], ["audit_log", "审计日志"],
  ["raw_upstream_response", "原始响应"], ["ai_agent_run", "AI 助手运行记录"],
  ["ai_agent_action_execution", "AI 助手动作"], ["ai_agent_autonomy_task", "AI 助手自治任务"],
]);

async function loadAudits(page = ADMIN_STATE.auditPage) {
  ADMIN_STATE.auditPage = Math.max(1, Number(page) || 1);
  const container = $("admin-audit-table");
  renderLoading(container);
  $("admin-audit-pagination").replaceChildren();
  const requestState = beginAdminListRequest("audits");
  const { action = "", target_user_id: targetUserId = "", actor_type: actorType = "" } = ADMIN_STATE.appliedFilters.audit || {};
  const summary = $("admin-audit-summary");
  summary.textContent = "正在统计审计结果";
  try {
    const { rows, meta } = await readAdminListPage(
      requestState, ADMIN_ENDPOINTS.audits, ADMIN_STATE.auditPage, { action, target_user_id: targetUserId, actor_type: actorType }
    );
    if (!isCurrentAdminListRequest(requestState)) return;
    ADMIN_STATE.auditPage = meta.page;
    renderTable(
      container,
      [
        { label: "时间", render: (row) => formatDate(row.created_at) },
        {
          label: "操作者",
          render: (row) => {
            const actor = row.admin_username || row.username || row.admin_user_id;
            const type = auditActorLabel(row.actor_type);
            return primaryCell(actor || type, actor && row.actor_type ? type : "");
          },
        },
        { label: "操作", render: (row) => auditActionCell(row.action) },
        { label: "目标用户", render: (row) => row.target_display_name || row.target_user_id || "无" },
        {
          label: "资源",
          render: (row) => {
            const label = AUDIT_RESOURCE_LABELS.get(row.resource_type);
            const cell = primaryCell(label || row.resource_type || "无", row.resource_id || "");
            if (label) cell.firstElementChild.title = row.resource_type;
            return cell;
          },
        },
        {
          label: "详细信息",
          render: (row) => tableRowDetails(row.reason
            ? { reason: row.reason, ...(row.details || {}) }
            : (row.details || {})),
        },
      ],
      rows,
      action || targetUserId || actorType ? "没有符合条件的审计日志" : "暂无审计日志"
    );
    const filters = [action ? `操作 ${action}` : "", targetUserId ? `目标用户 ${targetUserId}` : "", actorType ? `操作者 ${auditActorLabel(actorType)}` : ""]
      .filter(Boolean)
      .join("，");
    if (!rows.length && filters) offerFilterEdit(container, "audit");
    summary.textContent = resultSummaryText(meta, rows.length, filters ? `筛选条件：${filters}` : "筛选条件：全部日志");
    renderPagination($("admin-audit-pagination"), meta, (nextPage) => void loadAudits(nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentAdminListRequest(requestState)) {
      renderError(container, error);
      summary.textContent = "审计数据加载失败";
    }
  }
}

function renderSecurityStatus() {
  const target = $("admin-totp-status");
  if (!target) return;
  target.replaceChildren();
  const enabled = Boolean(ADMIN_STATE.me?.totp_enabled);
  target.appendChild(
    element(
      "span",
      "admin-totp-status-copy",
      enabled ? "已绑定动态验证器，支持解锁敏感数据" : "未绑定动态验证器，无法解锁敏感数据"
    )
  );
  target.appendChild(statusBadge(enabled ? "enabled" : "inactive"));
}

function securityCard(label, value, description) {
  const card = element("article", "admin-security-card");
  card.append(element("span", "", label), element("strong", value === "未提供" ? "admin-unknown" : "", value));
  if (description) card.appendChild(element("small", "", description));
  return card;
}

function renderSecuritySummary() {
  const target = $("admin-security-summary");
  if (!target) return;
  const totpEnabled = Boolean(ADMIN_STATE.me?.totp_enabled);
  const unlocked = credentialsUnlocked();
  const lastLogin = ADMIN_STATE.me?.last_login_at;
  const passwordChanged = ADMIN_STATE.me?.password_changed_at;
  target.replaceChildren(
    securityCard(
      "身份验证器",
      totpEnabled ? "已启用" : "未启用",
      totpEnabled ? "可验证解锁敏感访问" : "绑定后方可查看敏感数据"
    ),
    securityCard(
      "敏感访问",
      unlocked ? "临时解锁" : "已锁定",
      unlocked ? `${formatDate(ADMIN_STATE.unlockUntil)} 自动锁定` : "默认锁定，切出页面自动失效"
    ),
    securityCard(
      "当前管理员",
      ADMIN_STATE.me?.username || "管理员",
      passwordChanged ? `改密于 ${formatDate(passwordChanged)}` : lastLogin ? `登录于 ${formatDate(lastLogin)}` : ""
    )
  );
}

function readGlobalFeature(data) {
  const feature = data.feature || data.data?.feature || data.data || data;
  if (typeof feature.enabled !== "boolean") throw new AdminApiError("未获取到全局开关状态，请重试");
  return feature;
}

function renderGlobalFeature(target, feature, { label, description, blocked, onChange, metrics }) {
  const note = element("p", "admin-global-description", description);
  note.id = target.id + "-description";
  const enabled = feature.enabled === true;
  const toggle = confirmationSwitch({
    label, enabled, disabled: blocked, onChange, descriptionId: note.id,
    status: enabled ? "已开启" : "已关闭",
  });
  const grid = element("dl", "admin-global-metrics");
  const entries = [
    ["已授权用户", formatNumber(feature.authorized_users)],
    ...metrics,
    ["最近变更", feature.updated_at ? formatDate(feature.updated_at) : "未变更"],
  ];
  for (const [name, value] of entries) {
    const pair = element("div");
    pair.append(element("dt", "", name), element("dd", "", value));
    grid.appendChild(pair);
  }
  target.replaceChildren(note, toggle, grid);
}

function renderByokModelRunnerControl() {
  const target = $("admin-byok-model-runner-control");
  const feature = ADMIN_STATE.byokModelRunnerControl;
  if (!feature) return renderLoading(target, "正在读取模型运行器状态");
  const allowlistBlocked = feature.enabled !== true &&
    feature.production_allowlist_required === true && feature.allowed_hosts_configured !== true;
  renderGlobalFeature(target, feature, {
    label: "控制 BYOK 模型运行器全局开关",
    description: feature.enabled === true
      ? "已授权用户可配置个人模型接口与草稿辅助。"
      : allowlistBlocked
        ? "需先在服务端配置正式环境模型域名白名单。"
        : "已隐藏所有用户入口，保留个人授权记录。",
    blocked: allowlistBlocked,
    onChange: openByokModelRunnerGlobalDialog,
    metrics: [
      ["启用中 / 连接", `${formatNumber(feature.user_enabled_runners)} / ${formatNumber(feature.configured_connections)}`],
      ["域名白名单", feature.allowed_hosts_configured ? `${formatNumber(feature.allowed_host_count)} 个` : "未配置"],
    ],
  });
}

async function loadByokModelRunnerControl({ showLoading = true } = {}) {
  const target = $("admin-byok-model-runner-control");
  const requestState = beginAdminListRequest("byokModelRunner");
  if (showLoading && target) renderLoading(target, "正在读取模型运行器状态");
  try {
    const data = await adminApi(ADMIN_ENDPOINTS.byokModelRunner);
    if (!isCurrentAdminListRequest(requestState) || ADMIN_STATE.currentView !== "security") return;
    ADMIN_STATE.byokModelRunnerControl = readGlobalFeature(data);
    renderByokModelRunnerControl();
    target.removeAttribute("aria-busy");
    return true;
  } catch (error) {
    if (isCurrentAdminListRequest(requestState) && ADMIN_STATE.currentView === "security" && target) {
      ADMIN_STATE.byokModelRunnerControl = null;
      renderError(target, error);
    }
  }
}

function renderByokAccountActionsControl() {
  const target = $("admin-byok-account-actions-control");
  const feature = ADMIN_STATE.byokAccountActionsControl;
  if (!feature) return renderLoading(target, "正在读取账号动作执行状态");
  const modelRunnerEnabled = feature.model_runner_enabled === true;
  const prerequisiteBlocked = feature.enabled !== true && !modelRunnerEnabled;
  renderGlobalFeature(target, feature, {
    label: "控制模型账号动作执行全局开关",
    description: feature.enabled === true
      ? "允许双重授权用户请求执行受控社交动作。"
      : prerequisiteBlocked
        ? "需先开启 BYOK 模型运行器全局开关。"
        : "已拦截新动作请求，保留个人授权记录。",
    blocked: prerequisiteBlocked,
    onChange: openByokAccountActionsGlobalDialog,
    metrics: [
      ["启用中用户", formatNumber(feature.user_enabled_executors)],
      ["前置运行器", modelRunnerEnabled ? "已开启" : "已关闭"],
    ],
  });
}

async function loadByokAccountActionsControl({ showLoading = true } = {}) {
  const target = $("admin-byok-account-actions-control");
  const requestState = beginAdminListRequest("byokAccountActions");
  if (showLoading && target) renderLoading(target, "正在读取账号动作执行状态");
  try {
    const data = await adminApi(ADMIN_ENDPOINTS.byokAccountActions);
    if (!isCurrentAdminListRequest(requestState) || ADMIN_STATE.currentView !== "security") return;
    ADMIN_STATE.byokAccountActionsControl = readGlobalFeature(data);
    renderByokAccountActionsControl();
    target.removeAttribute("aria-busy");
    return true;
  } catch (error) {
    if (isCurrentAdminListRequest(requestState) && ADMIN_STATE.currentView === "security" && target) {
      ADMIN_STATE.byokAccountActionsControl = null;
      renderError(target, error);
    }
  }
}

function renderByokAutonomousAgentControl() {
  const target = $("admin-byok-autonomous-agent-control");
  const feature = ADMIN_STATE.byokAutonomousAgentControl;
  if (!feature) return renderLoading(target, "正在读取无人值守运营 Agent 状态");
  const enabled = feature.enabled === true;
  const backgroundEnabled = feature.background_enabled === true;
  const prerequisiteBlocked = !enabled &&
    (feature.model_runner_enabled !== true || feature.account_actions_enabled !== true);
  renderGlobalFeature(target, feature, {
    label: "控制无人值守运营 Agent 全局开关",
    description: enabled
      ? backgroundEnabled
        ? "三重授权用户可由后台按策略执行自治任务。"
        : "全局已开启，但部署端后台调度未启用。"
      : prerequisiteBlocked
        ? "需同时开启模型运行器与账号动作执行。"
        : "已拦截新自治任务，保留个人授权记录。",
    blocked: prerequisiteBlocked,
    onChange: openByokAutonomousAgentGlobalDialog,
    metrics: [
      ["启用中用户", formatNumber(feature.user_enabled_agents)],
      ["后台调度", backgroundEnabled ? "已启用" : "未启用"],
    ],
  });
  if (enabled && !backgroundEnabled) {
    target.appendChild(element(
      "p",
      "admin-field-note",
      "需要在部署配置中显式开启 AI_AGENT_BACKGROUND_ENABLED，并重新加载 Scheduler 与 Agent Worker，后台任务才会实际运行。"
    ));
  }
}

async function loadByokAutonomousAgentControl({ showLoading = true } = {}) {
  const target = $("admin-byok-autonomous-agent-control");
  const requestState = beginAdminListRequest("byokAutonomousAgent");
  if (showLoading && target) renderLoading(target, "正在读取无人值守运营 Agent 状态");
  try {
    const data = await adminApi(ADMIN_ENDPOINTS.byokAutonomousAgent);
    if (!isCurrentAdminListRequest(requestState) || ADMIN_STATE.currentView !== "security") return;
    ADMIN_STATE.byokAutonomousAgentControl = readGlobalFeature(data);
    renderByokAutonomousAgentControl();
    target.removeAttribute("aria-busy");
    return true;
  } catch (error) {
    if (isCurrentAdminListRequest(requestState) && ADMIN_STATE.currentView === "security" && target) {
      ADMIN_STATE.byokAutonomousAgentControl = null;
      renderError(target, error);
    }
  }
}

async function loadSecurity() {
  const requestState = beginAdminListRequest("security");
  renderSecurityStatus();
  renderSecuritySummary();
  const results = await Promise.all([
    loadByokModelRunnerControl(),
    loadByokAccountActionsControl(),
    loadByokAutonomousAgentControl(),
  ]);
  if (!isCurrentAdminListRequest(requestState)) return;
  if (!results.every(Boolean)) {
    $("admin-page-updated").textContent = "部分状态未更新，请重试";
    return false;
  }
  markPageUpdated();
  return true;
}

async function refreshCurrentContext({ validateSession = true } = {}) {
  const view = ADMIN_STATE.viewGeneration;
  const detail = ADMIN_STATE.userDetailGeneration;
  if (validateSession && !(await loadAdminMe())) throw new AdminApiError("会话验证暂时失败，请稍后重试");
  if (view !== ADMIN_STATE.viewGeneration || detail !== ADMIN_STATE.userDetailGeneration ||
      !ADMIN_STATE.authenticated || ADMIN_STATE.pageHidden) return false;
  $("admin-page-updated").textContent = "正在更新当前区域";
  if (ADMIN_STATE.currentView !== "users" || !ADMIN_STATE.selectedUserId) {
    if (ADMIN_STATE.currentView === "overview") return loadOverview();
    if (ADMIN_STATE.currentView === "invites") return loadInvites(ADMIN_STATE.invitePage);
    if (ADMIN_STATE.currentView === "users") return loadUsers(ADMIN_STATE.userPage);
    if (ADMIN_STATE.currentView === "audit") return loadAudits(ADMIN_STATE.auditPage);
    if (ADMIN_STATE.currentView === "security") return loadSecurity();
    return false;
  }
  if (ADMIN_STATE.selectedUserTab === "profile") return loadUserProfile();
  if (ADMIN_STATE.selectedUserTab === "messages") {
    if (ADMIN_STATE.selectedConversation) {
      return loadConversationMessages(ADMIN_STATE.selectedConversation, ADMIN_STATE.detailPage);
    }
    return loadUserConversations(ADMIN_STATE.detailPage);
  }
  if (ADMIN_STATE.selectedUserTab === "media") return loadUserMedia(ADMIN_STATE.detailPage);
  if (ADMIN_STATE.selectedUserTab === "relationships") return loadUserRelationships(ADMIN_STATE.detailPage);
  if (ADMIN_STATE.selectedUserTab === "activities") return loadUserActivities(ADMIN_STATE.detailPage);
  if (ADMIN_STATE.selectedUserTab === "agent") return loadUserAgentRecords(ADMIN_STATE.detailPage);
  if (ADMIN_STATE.selectedUserTab === "raw") return loadUserRawResponses(ADMIN_STATE.detailPage);
  if (ADMIN_STATE.selectedUserTab === "credentials") {
    renderCredentialsTab();
    markPageUpdated();
    return true;
  }
  return false;
}

async function activateView(view, { force = false, updateHash = true, replaceHash = false } = {}) {
  if (!ADMIN_STATE.authenticated) return;
  const nextView = Object.prototype.hasOwnProperty.call(ADMIN_VIEW_META, view) ? view : "overview";
  if (!force && ADMIN_STATE.currentView === nextView) {
    closeCompactNavigation();
    return;
  }
  clearCredentialDisplay();
  if (nextView !== "security" && ADMIN_STATE.totpEnrollment) {
    await cancelPendingTotpEnrollment({ notifyFailure: true });
    if (!ADMIN_STATE.authenticated) return;
  } else if (nextView !== "security") {
    clearTotpEnrollment();
  }
  if (nextView !== "users" && ADMIN_STATE.rawDetailVisible) {
    ADMIN_STATE.rawDetailVisible = false;
    $("admin-user-detail-content").replaceChildren();
    $("admin-user-detail-pagination").replaceChildren();
  }
  ADMIN_STATE.currentView = nextView;
  // The list owns the only search box on Users. Other views keep quick search.
  $("admin-global-search-form").hidden = nextView === "users";
  $("admin-search-toggle").hidden = nextView === "users";
  setCompactSearch(false);
  ADMIN_STATE.viewGeneration += 1;
  ADMIN_STATE.needsRefresh = false;
  updateViewContext(nextView);
  $("admin-page-updated").textContent = "正在更新数据";
  if (updateHash) setViewHash(nextView, { replace: replaceHash || window.location.hash === USER_DETAIL_HASH });
  closeCompactNavigation({ restoreFocus: false });
  if (nextView !== "users") {
    if (ADMIN_STATE.selectedUserId) closeUserDetail();
    else invalidateUserDetailRequests();
  }
  document.querySelectorAll(".admin-view[data-view]").forEach((section) => {
    section.hidden = section.dataset.view !== nextView;
  });
  $("admin-navigation")
    .querySelectorAll("[data-admin-view]")
    .forEach((button) => {
      if (button.dataset.adminView === nextView) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });
  if (ADMIN_STATE.pageHidden) return;
  window.scrollTo(0, 0);
  $("admin-content").focus({ preventScroll: true });
  if (nextView === "overview") await loadOverview();
  else if (nextView === "invites") await loadInvites();
  else if (nextView === "users") {
    closeUserDetail();
    await loadUsers();
  } else if (nextView === "audit") await loadAudits();
  else if (nextView === "security") await loadSecurity();
}

async function copyText(value, successMessage, form = null) {
  if (!value) throw new AdminApiError("没有可复制的内容");
  if (!navigator.clipboard?.writeText || !window.isSecureContext) {
    throw new AdminApiError("当前浏览器环境不能安全访问剪贴板，请手动选择并复制");
  }
  try {
    await navigator.clipboard.writeText(String(value));
  } catch {
    throw new AdminApiError("浏览器未允许复制，请手动选择并复制");
  }
  if (form?.closest("dialog")?.open) showFormFeedback(form, successMessage, null, "success");
  else if (!form) toast(successMessage, "success");
}

const logoutGuard = window.createLogoutGuard("admin", ADMIN_ENDPOINTS.logout, () => {
  resetAdminState();
  showLogin();
  logoutGuard.render();
});

async function logoutAdmin(message = "") {
  if (logoutGuard.busy()) return;
  const confirmation = logoutGuard.submit();
  resetAdminState();
  showLogin();
  logoutGuard.render();
  await confirmation;
  logoutGuard.render(message);
}

$("admin-logout-retry").addEventListener("click", () => { void logoutAdmin(); });

function requestServerSensitiveLockOnHide() {
  if (!ADMIN_STATE.authenticated || !credentialsUnlocked()) return;
  try {
    void fetch(ADMIN_ENDPOINTS.credentialLock, {
      method: "POST",
      credentials: "include",
      cache: "no-store",
      keepalive: true,
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
      },
      body: "{}",
    }).catch(() => undefined);
  } catch {
    /* The local view is cleared even when the browser cannot send the lock. */
  }
}

function requestServerTotpCancelOnHide() {
  if (!ADMIN_STATE.authenticated || !ADMIN_STATE.totpEnrollment) return;
  try {
    void fetch(ADMIN_ENDPOINTS.totpCancel, {
      method: "POST",
      credentials: "include",
      cache: "no-store",
      keepalive: true,
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
      },
      body: "{}",
    }).catch(() => undefined);
  } catch {
    /* The encrypted pending secret also expires server-side after ten minutes. */
  }
}

async function cancelPendingTotpEnrollment({ notifyFailure = false } = {}) {
  if (!ADMIN_STATE.totpEnrollment) {
    clearTotpEnrollment();
    return true;
  }
  let confirmed = true;
  try {
    await adminApi(ADMIN_ENDPOINTS.totpCancel, { method: "POST", body: "{}" });
  } catch (error) {
    confirmed = false;
    if (error instanceof AdminAuthExpiredError) return false;
    if (notifyFailure) {
      toast("页面绑定信息已清除，但服务端未确认；敏感访问最多暂停十分钟", "error", 5000);
    }
  } finally {
    clearTotpEnrollment();
  }
  return confirmed;
}

function privacyClearForHiddenPage({ refreshCurrentView = false } = {}) {
  clearInputValues($("admin-login-form"));
  if (!ADMIN_STATE.authenticated) {
    clearSensitiveDom({ clearData: true });
    return;
  }
  if (refreshCurrentView) ADMIN_STATE.visibilityRefreshPending = true;
  if (ADMIN_STATE.pageHidden) return;
  const hadPendingRequests = ADMIN_STATE.requestControllers.size > 0;
  ADMIN_STATE.pageHidden = true;
  mediaThumbnails?.stop();
  if (hadPendingRequests) {
    ADMIN_STATE.visibilityRefreshPending = true;
    ADMIN_STATE.viewGeneration += 1;
    invalidateUserDetailRequests();
    abortAdminRequests();
  }
  requestServerSensitiveLockOnHide();
  requestServerTotpCancelOnHide();
  clearSensitiveDom({ clearData: false });
  $("admin-identity").textContent = "管理员";
  $("admin-session-status").textContent = "页面恢复后重新验证会话";
}

async function restoreVisiblePage() {
  ADMIN_STATE.pageHidden = false;
  if (!ADMIN_STATE.authenticated) return;
  const expectedAuthGeneration = ADMIN_STATE.authGeneration;
  try {
    const valid = await loadAdminMe({ expectedAuthGeneration });
    if (!valid) throw new AdminApiError("管理员会话不可用");
    if (
      ADMIN_STATE.pageHidden ||
      !ADMIN_STATE.authenticated ||
      expectedAuthGeneration !== ADMIN_STATE.authGeneration
    ) {
      return;
    }
    showApplication();
    if (ADMIN_STATE.visibilityRefreshPending) {
      ADMIN_STATE.visibilityRefreshPending = false;
      await refreshCurrentContext({ validateSession: false });
    } else {
      mediaThumbnails?.start();
    }
  } catch (error) {
    if (
      ADMIN_STATE.pageHidden ||
      !ADMIN_STATE.authenticated ||
      expectedAuthGeneration !== ADMIN_STATE.authGeneration
    ) {
      return;
    }
    if (error instanceof AdminAuthExpiredError) return;
    $("admin-session-status").textContent = "会话验证暂时失败";
    showApplication();
    toast("会话验证暂时失败，当前数据已保留，可手动刷新后重试", "error", 5000);
  }
}

$("admin-login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if ($("admin-login-screen").hidden || logoutGuard.pending() || logoutGuard.busy()) return;
  const button = $("admin-login-submit");
  void withPending(button, async () => {
    try {
      const username = $("admin-username").value.trim();
      const password = $("admin-password").value;
      $("admin-login-message").textContent = "";
      if (!username) throw new AdminInputError("请输入管理员账号", $("admin-username"));
      if (username.length < 3) throw new AdminInputError("管理员账号至少需要三个字符", $("admin-username"));
      if (!password) throw new AdminInputError("请输入管理员密码", $("admin-password"));
      const data = await adminApi(ADMIN_ENDPOINTS.login, {
        method: "POST",
        body: JSON.stringify({ username, password }),
        authOptional: true,
      });
      if (!data || data.ok === false) {
        showFormFeedback(button.form, errorMessage(data, "账号或密码错误，请重新输入"), $("admin-password"));
        return;
      }
      ADMIN_STATE.authGeneration += 1;
      ADMIN_STATE.pageHidden = false;
      ADMIN_STATE.authenticated = true;
      if (!applyAdminMe(data)) await loadAdminMe();
      showApplication();
      const requestedView = viewFromHash();
      setViewHash(requestedView, { replace: true });
      await activateView(requestedView, { force: true, updateHash: false });
      toast("管理员登录成功", "success");
    } finally {
      clearFieldValues("admin-password");
    }
  });
});

$("admin-logout").addEventListener("click", (event) => {
  void withPending(event.currentTarget, () => logoutAdmin());
});

$("admin-refresh").addEventListener("click", (event) => {
  void withPending(event.currentTarget, async () => {
    clearToast();
    if (await refreshCurrentContext()) toast("当前数据已刷新", "success");
  });
});

$("admin-sidebar-toggle").addEventListener("click", toggleNavigation);
$("admin-sidebar-close").addEventListener("click", closeCompactNavigation);
$("admin-sidebar-backdrop").addEventListener("click", closeCompactNavigation);

$("admin-search-toggle").addEventListener("click", (event) => {
  const open = event.currentTarget.getAttribute("aria-expanded") !== "true";
  setCompactSearch(open);
  if (open) $("admin-global-search").focus({ preventScroll: true });
});

$("admin-global-search-form").addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !isCompactNavigation() || event.isComposing || event.defaultPrevented) return;
  event.preventDefault();
  setCompactSearch(false);
  $("admin-search-toggle").focus({ preventScroll: true });
});

document.querySelector(".admin-skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  if (!ADMIN_STATE.authenticated || $("admin-shell").hidden) return;
  const target = $("admin-content");
  target.focus({ preventScroll: true });
  target.scrollIntoView({ block: "start" });
});

if (typeof ResizeObserver === "function") {
  const topbar = document.querySelector(".admin-topbar");
  new ResizeObserver(() => {
    const size = topbar.offsetHeight;
    if (size) document.documentElement.style.setProperty("--admin-topbar-size", `${size}px`);
  }).observe(topbar);
}

// iOS can pan the visual viewport over an unchanged layout viewport when
// the keyboard appears. Keep the native dialog centered in the visible area.
if (window.visualViewport) {
  const viewport = window.visualViewport;
  let frame = 0;
  let lastHeight = 0;
  const fitDialogs = () => {
    frame = 0;
    if (!viewport.height || Math.abs(viewport.scale - 1) > 0.01) return;
    const height = Math.round(viewport.height);
    const top = Math.max(0, Math.round(viewport.offsetTop));
    const covered = Math.max(0, window.innerHeight - top - height);
    const style = document.documentElement.style;
    style.setProperty("--admin-visible-height", `${height}px`);
    style.setProperty("--admin-visible-top", `${top}px`);
    style.setProperty("--admin-covered-bottom", `${covered}px`);
    const field = document.activeElement;
    if (height < lastHeight - 1 && field?.matches("input, textarea, select")) {
      const card = field.closest("dialog[open] .admin-dialog-card");
      if (card) {
        const bounds = card.getBoundingClientRect();
        const input = field.getBoundingClientRect();
        if (input.bottom > bounds.bottom) card.scrollTop += input.bottom - bounds.bottom + 8;
        else if (input.top < bounds.top) card.scrollTop -= bounds.top - input.top + 8;
      }
    }
    lastHeight = height;
  };
  const queueFit = () => {
    if (!frame) frame = window.requestAnimationFrame(fitDialogs);
  };
  viewport.addEventListener("resize", queueFit);
  viewport.addEventListener("scroll", queueFit);
  window.addEventListener("resize", queueFit);
  fitDialogs();
}

LIST_FILTERS.forEach((scope) => {
  const form = $(`admin-${scope}-filter-form`);
  const update = () => updateFilterDraft(scope);
  form.addEventListener("input", update);
  form.addEventListener("change", update);
});

$("admin-global-search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const query = $("admin-global-search").value.trim();
  $("admin-user-query").value = query;
  $("admin-user-status").value = "";
  applyListFilters("user");
  ADMIN_STATE.userPage = 1;
  void activateView("users", { force: true });
});

$("admin-lock-sensitive").addEventListener("click", (event) => {
  void withPending(event.currentTarget, async () => {
    let confirmed = true;
    try {
      await adminApi(ADMIN_ENDPOINTS.credentialLock, { method: "POST", body: "{}" });
    } catch (error) {
      confirmed = false;
      if (error instanceof AdminAuthExpiredError) return;
    } finally {
      clearUnlockState();
      if (ADMIN_STATE.selectedUserTab === "credentials") renderCredentialsTab();
    }
    toast(
      confirmed ? "敏感访问已锁定" : "当前页面已锁定，但服务端未确认，请退出管理端",
      confirmed ? "success" : "error",
      confirmed ? 3200 : 5000
    );
  });
});

$("admin-navigation").addEventListener("click", (event) => {
  const button = event.target.closest("[data-admin-view]");
  if (button?.dataset.adminView === "users" && ADMIN_STATE.currentView === "users" && ADMIN_STATE.selectedUserId) {
    requestUserListReturn();
  } else if (button) void activateView(button.dataset.adminView);
});

function setInviteComposer(open) {
  const toggle = $("admin-invite-compose-toggle");
  toggle.setAttribute("aria-expanded", String(open));
  toggle.textContent = open ? "收起表单" : "新建邀请码";
  $("admin-invite-composer").hidden = !open;
}

$("admin-invite-compose-toggle").addEventListener("click", (event) => {
  const open = event.currentTarget.getAttribute("aria-expanded") !== "true";
  setInviteComposer(open);
  if (open) $("admin-invite-label").focus();
});

$("admin-invite-create-form").addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || event.isComposing || event.defaultPrevented || $("admin-invite-create-submit").disabled) return;
  event.preventDefault();
  setInviteComposer(false);
  $("admin-invite-compose-toggle").focus();
});

$("admin-invite-create-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-invite-create-submit");
  void withPending(button, async () => {
    const label = $("admin-invite-label").value.trim();
    const maxUses = Number($("admin-invite-max-uses").value);
    const expiresInput = $("admin-invite-expires").value;
    if (!Number.isInteger(maxUses) || maxUses < 1 || maxUses > 10000) {
      throw new AdminInputError("最大使用次数必须是 1 到 10000 之间的整数", $("admin-invite-max-uses"));
    }
    if ($("admin-invite-expires").validity.badInput ||
        (expiresInput && !(new Date(expiresInput).getTime() > Date.now()))) {
      throw new AdminInputError("失效时间必须晚于当前时间", $("admin-invite-expires"));
    }
    const expiresAt = expiresInput ? new Date(expiresInput).toISOString() : null;
    const toggle = $("admin-invite-compose-toggle");
    toggle.disabled = true;
    let data;
    try {
      data = await adminApi(ADMIN_ENDPOINTS.invites, {
        method: "POST",
        body: JSON.stringify({ label, max_uses: maxUses, expires_at: expiresAt }),
      });
    } finally {
      toggle.disabled = false;
    }
    const rawCode = String(firstValue(data, ["raw_code", "code", "invite_code"], firstValue(data?.data, ["raw_code", "code", "invite_code"], "")));
    if (!rawCode) throw new AdminApiError("邀请码已创建，但服务未返回一次性原码，请检查服务端日志");
    ADMIN_STATE.oneTimeInvite = rawCode;
    $("admin-created-invite-code").value = rawCode;
    const dialog = $("admin-invite-result-dialog");
    setInviteComposer(false);
    toggle.focus({ preventScroll: true });
    if (!dialog.open) dialog.showModal();
    $("admin-invite-create-form").reset();
    $("admin-invite-max-uses").value = "1";
    await loadInvites(1);
  });
});

$("admin-invite-filter-form").addEventListener("submit", (event) => {
  event.preventDefault();
  applyListFilters("invite");
  void loadInvites(1);
});

$("admin-invite-filter-reset").addEventListener("click", () => {
  $("admin-invite-filter-form").reset();
  applyListFilters("invite");
  void loadInvites(1);
});

$("admin-copy-invite").addEventListener("click", (event) => {
  const button = event.currentTarget;
  void withPending(button, () => copyText(ADMIN_STATE.oneTimeInvite, "邀请码已复制，请立即安全保存", button.form));
});

$("admin-invite-result-dialog").addEventListener("close", clearOneTimeInvite);
$("admin-invite-result-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  clearOneTimeInvite();
});

$("admin-invite-policy-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-invite-policy-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingInvitePolicy;
    if (!pending || typeof pending.inviteRequired !== "boolean") {
      throw new AdminApiError("邀请码准入策略操作已经失效，请重新打开确认窗口");
    }
    const expected = pending.inviteRequired;
    const generation = ADMIN_STATE.authGeneration;
    const view = ADMIN_STATE.viewGeneration;
    const list = ADMIN_STATE.listRequestGenerations.invites;
    const data = await adminApi(ADMIN_ENDPOINTS.invitePolicy, {
      method: "POST",
      body: JSON.stringify({ invite_required: expected }),
    });
    if (generation !== ADMIN_STATE.authGeneration || view !== ADMIN_STATE.viewGeneration ||
        pending !== ADMIN_STATE.pendingInvitePolicy) return;
    const updatedPolicy = data?.policy || data?.data?.policy || data?.data;
    closeInvitePolicyDialog();
    if (data?.ok !== true || updatedPolicy?.invite_required !== expected ||
        list !== ADMIN_STATE.listRequestGenerations.invites) {
      toast("邀请码限制变更未确认，正在重新读取当前策略", "error", 4600);
      await loadInvites();
      return;
    }
    // An earlier list response must not revert the just-confirmed policy.
    ADMIN_STATE.listRequestGenerations.invites += 1;
    ADMIN_STATE.invitePolicyControl = { ...updatedPolicy };
    renderInvitePolicyControl();
    toast(
      expected
        ? "已开启登录邀请码限制，新用户首次登录需验证邀请码"
        : "已关闭登录邀请码限制，所有用户可直接登录",
      "success",
      4600
    );
  });
});

$("admin-invite-policy-cancel").addEventListener("click", closeInvitePolicyDialog);
$("admin-invite-policy-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeInvitePolicyDialog();
});

$("admin-user-filter-form").addEventListener("submit", (event) => {
  event.preventDefault();
  applyListFilters("user");
  $("admin-global-search").value = $("admin-user-query").value.trim();
  closeUserDetail();
  void loadUsers(1);
});

$("admin-user-filter-reset").addEventListener("click", () => {
  $("admin-user-filter-form").reset();
  applyListFilters("user");
  $("admin-global-search").value = "";
  closeUserDetail();
  void loadUsers(1);
});

$("admin-user-detail-close").addEventListener("click", requestUserListReturn);

$("admin-user-section").addEventListener("change", (event) => {
  void selectUserTab(event.currentTarget.value);
});

$("admin-user-tabs").addEventListener("click", (event) => {
  const button = event.target.closest("[data-user-tab]");
  if (button) void selectUserTab(button.dataset.userTab);
});

$("admin-user-tabs").addEventListener("keydown", (event) => {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  const tabs = [...$("admin-user-tabs").querySelectorAll("[data-user-tab]")];
  const current = event.target.closest("[data-user-tab]");
  const currentIndex = tabs.indexOf(current);
  if (currentIndex < 0) return;
  event.preventDefault();
  let nextIndex = currentIndex;
  if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % tabs.length;
  else if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + tabs.length) % tabs.length;
  else if (event.key === "Home") nextIndex = 0;
  else if (event.key === "End") nextIndex = tabs.length - 1;
  tabs[nextIndex].focus();
  void selectUserTab(tabs[nextIndex].dataset.userTab);
});

$("admin-user-status-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-user-status-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingUserStatus;
    const requestState = captureUserAction(pending);
    if (!["active", "disabled"].includes(pending.status)) {
      throw new AdminApiError("用户状态操作已经失效，请重新打开用户详情");
    }
    const data = await adminApi(ADMIN_ENDPOINTS.userStatus(pending.userId), {
      method: "POST",
      body: JSON.stringify({ status: pending.status }),
    });
    if (pending !== ADMIN_STATE.pendingUserStatus ||
        !reflectUserAction(requestState, data, "status", pending.status, closeUserStatusDialog)) return;
    const revokedSessions = Number(data.revoked_sessions || data.data?.revoked_sessions || 0);
    toast(
      pending.status === "disabled"
        ? `用户已停用，已撤销 ${revokedSessions} 个本站会话`
        : "用户已重新启用",
      "success",
      4200
    );
  });
});

$("admin-user-status-cancel").addEventListener("click", closeUserStatusDialog);
$("admin-user-status-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeUserStatusDialog();
});

$("admin-user-media-quota-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-user-media-quota-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingUserMediaQuota;
    const requestState = captureUserAction(pending);
    const quotaMib = Number($("admin-user-media-quota-mib").value);
    if (!Number.isSafeInteger(quotaMib) || quotaMib < 1) {
      throw new AdminInputError("请输入有效的整数兆字节额度", $("admin-user-media-quota-mib"));
    }
    const quotaBytes = quotaMib * ADMIN_MEBIBYTE;
    if (!Number.isSafeInteger(quotaBytes)) {
      throw new AdminInputError("媒体额度数值过大", $("admin-user-media-quota-mib"));
    }
    if (quotaBytes < pending.reservedBytes) {
      throw new AdminInputError("新额度不能低于当前已用空间与有效上传预留之和", $("admin-user-media-quota-mib"));
    }
    if (pending.limitBytes > 0 && quotaBytes > pending.limitBytes) {
      throw new AdminInputError("新额度不能超过系统媒体总额度", $("admin-user-media-quota-mib"));
    }
    const data = await adminApi(ADMIN_ENDPOINTS.userMediaQuota(pending.userId), {
      method: "POST",
      body: JSON.stringify({ quota_bytes: quotaBytes }),
    });
    if (pending !== ADMIN_STATE.pendingUserMediaQuota ||
        !reflectUserAction(requestState, data, "media_quota_bytes", quotaBytes, closeUserMediaQuotaDialog)) return;
    toast(`用户媒体额度已调整为 ${formatBytes(quotaBytes)}`, "success", 4200);
  });
});

$("admin-user-media-quota-cancel").addEventListener("click", closeUserMediaQuotaDialog);
$("admin-user-media-quota-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeUserMediaQuotaDialog();
});

$("admin-user-login-open").addEventListener("click", openAdminUserLoginDialog);

$("admin-user-login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-user-login-submit");
  void withPending(button, async () => {
    const phone = $("admin-user-login-phone").value.trim();
    if (!phone) throw new AdminInputError("请输入手机号", $("admin-user-login-phone"));
    if (phone.length < 6) throw new AdminInputError("请输入完整手机号", $("admin-user-login-phone"));
    const data = await adminApi(ADMIN_ENDPOINTS.userLogin, {
      method: "POST",
      body: JSON.stringify({ phone }),
    });
    if (!data?.ok) throw new AdminApiError("服务未能建立用户会话");
    closeAdminUserLoginDialog();
    window.location.assign("/");
  });
});

$("admin-user-login-cancel").addEventListener("click", closeAdminUserLoginDialog);
$("admin-user-login-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeAdminUserLoginDialog();
});

$("admin-match-pool-online-list-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-match-pool-online-list-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingMatchPoolOnlineList;
    const requestState = captureUserAction(pending);
    if (typeof pending.enabled !== "boolean") {
      throw new AdminApiError("非匹配主动私信授权操作已经失效，请重新打开用户详情");
    }
    const data = await adminApi(ADMIN_ENDPOINTS.userMatchPoolOnlineList(pending.userId), {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled }),
    });
    if (pending !== ADMIN_STATE.pendingMatchPoolOnlineList ||
        !reflectUserAction(requestState, data, "match_pool_online_list_enabled", pending.enabled, closeMatchPoolOnlineListDialog)) return;
    toast(pending.enabled ? "已授权非匹配主动私信" : "已撤销非匹配主动私信授权", "success", 4200);
  });
});

$("admin-match-pool-online-list-cancel").addEventListener("click", closeMatchPoolOnlineListDialog);
$("admin-match-pool-online-list-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeMatchPoolOnlineListDialog();
});

$("admin-user-feature-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-user-feature-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingUserFeature;
    const requestState = captureUserAction(pending);
    if (!USER_FEATURES.includes(pending.feature) || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("操作对象已更改，请重新打开用户详情");
    }
    const data = await adminApi(pending.feature.endpoint(pending.userId), {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled }),
    });
    if (pending !== ADMIN_STATE.pendingUserFeature ||
        !reflectUserAction(requestState, data, pending.feature.field, pending.enabled, closeUserFeatureDialog)) return;
    toast(`已${pending.enabled ? "开启" : "关闭"}${pending.feature.label}`, "success", 4200);
  });
});

$("admin-user-feature-cancel").addEventListener("click", closeUserFeatureDialog);
$("admin-user-feature-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeUserFeatureDialog();
});

$("admin-byok-model-runner-global-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-byok-model-runner-global-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingByokModelRunnerGlobal;
    if (!pending || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("BYOK 模型运行器全局开关操作已经失效，请重新打开确认窗口");
    }
    const data = await adminApi(ADMIN_ENDPOINTS.byokModelRunner, {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled }),
    });
    const updatedFeature = data.feature || data.data?.feature || data.data || {};
    const cancelledRuns = Number(data.cancelled_runs || data.data?.cancelled_runs || 0);
    closeByokModelRunnerGlobalDialog();
    ADMIN_STATE.byokModelRunnerControl = {
      ...(ADMIN_STATE.byokModelRunnerControl || {}),
      ...updatedFeature,
    };
    renderByokModelRunnerControl();
    toast(
      pending.enabled
        ? "BYOK 模型运行器全局功能已开启"
        : cancelledRuns > 0
          ? `BYOK 模型运行器全局功能已关闭，已取消 ${formatNumber(cancelledRuns)} 个运行任务`
          : "BYOK 模型运行器全局功能已关闭",
      "success",
      4600
    );
    await Promise.all([
      loadByokModelRunnerControl({ showLoading: false }),
      loadByokAccountActionsControl({ showLoading: false }),
      loadByokAutonomousAgentControl({ showLoading: false }),
    ]);
  });
});

$("admin-byok-model-runner-global-cancel").addEventListener(
  "click",
  closeByokModelRunnerGlobalDialog
);
$("admin-byok-model-runner-global-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeByokModelRunnerGlobalDialog();
});

$("admin-byok-account-actions-global-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-byok-account-actions-global-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingByokAccountActionsGlobal;
    if (!pending || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("模型账号动作执行全局开关操作已经失效，请重新打开确认窗口");
    }
    const data = await adminApi(ADMIN_ENDPOINTS.byokAccountActions, {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled }),
    });
    const updatedFeature = data.feature || data.data?.feature || data.data || {};
    const cancelledQueuedExecutions = Number(
      data.cancelled_queued_executions || data.data?.cancelled_queued_executions || 0
    );
    closeByokAccountActionsGlobalDialog();
    ADMIN_STATE.byokAccountActionsControl = {
      ...(ADMIN_STATE.byokAccountActionsControl || {}),
      ...updatedFeature,
    };
    renderByokAccountActionsControl();
    toast(
      pending.enabled
        ? "模型账号动作执行全局功能已开启"
        : cancelledQueuedExecutions > 0
          ? `模型账号动作执行全局功能已关闭，已取消 ${formatNumber(cancelledQueuedExecutions)} 个排队请求`
          : "模型账号动作执行全局功能已关闭",
      "success",
      4600
    );
    await Promise.all([
      loadByokAccountActionsControl({ showLoading: false }),
      loadByokAutonomousAgentControl({ showLoading: false }),
    ]);
  });
});

$("admin-byok-account-actions-global-cancel").addEventListener(
  "click",
  closeByokAccountActionsGlobalDialog
);
$("admin-byok-account-actions-global-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeByokAccountActionsGlobalDialog();
});

$("admin-byok-autonomous-agent-global-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-byok-autonomous-agent-global-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingByokAutonomousAgentGlobal;
    if (!pending || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("无人值守运营 Agent 全局开关操作已经失效，请重新打开确认窗口");
    }
    const data = await adminApi(ADMIN_ENDPOINTS.byokAutonomousAgent, {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled }),
    });
    const updatedFeature = data.feature || data.data?.feature || data.data || {};
    const cancelledTasks = Number(
      data.cancelled_autonomy_tasks || data.data?.cancelled_autonomy_tasks || 0
    );
    closeByokAutonomousAgentGlobalDialog();
    ADMIN_STATE.byokAutonomousAgentControl = {
      ...(ADMIN_STATE.byokAutonomousAgentControl || {}),
      ...updatedFeature,
    };
    renderByokAutonomousAgentControl();
    toast(
      pending.enabled
        ? "无人值守运营 Agent 全局功能已开启"
        : cancelledTasks > 0
          ? `无人值守运营 Agent 全局功能已关闭，已取消 ${formatNumber(cancelledTasks)} 个未开始任务`
          : "无人值守运营 Agent 全局功能已关闭",
      "success",
      4600
    );
    await loadByokAutonomousAgentControl({ showLoading: false });
  });
});

$("admin-byok-autonomous-agent-global-cancel").addEventListener(
  "click",
  closeByokAutonomousAgentGlobalDialog
);
$("admin-byok-autonomous-agent-global-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeByokAutonomousAgentGlobalDialog();
});

$("admin-user-byok-model-runner-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-user-byok-model-runner-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingUserByokModelRunner;
    const requestState = captureUserAction(pending);
    if (typeof pending.enabled !== "boolean") {
      throw new AdminApiError("BYOK 模型运行器授权操作已经失效，请重新打开用户详情");
    }
    const data = await adminApi(ADMIN_ENDPOINTS.userByokModelRunner(pending.userId), {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled }),
    });
    if (pending !== ADMIN_STATE.pendingUserByokModelRunner ||
        !reflectUserAction(requestState, data, "byok_model_runner_enabled", pending.enabled, closeUserByokModelRunnerDialog)) return;
    const cancelledRuns = Number(data.cancelled_runs || data.data?.cancelled_runs || 0);
    toast(
      pending.enabled
        ? "已授权用户使用 BYOK 模型运行器"
        : cancelledRuns > 0
          ? `已撤销 BYOK 模型运行器授权，并取消 ${formatNumber(cancelledRuns)} 个运行任务`
          : "已撤销用户的 BYOK 模型运行器授权",
      "success",
      4600
    );
  });
});

$("admin-user-byok-model-runner-cancel").addEventListener(
  "click",
  closeUserByokModelRunnerDialog
);
$("admin-user-byok-model-runner-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeUserByokModelRunnerDialog();
});

$("admin-user-byok-account-actions-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-user-byok-account-actions-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingUserByokAccountActions;
    const requestState = captureUserAction(pending);
    if (typeof pending.enabled !== "boolean") {
      throw new AdminApiError("模型账号动作执行授权操作已经失效，请重新打开用户详情");
    }
    const data = await adminApi(ADMIN_ENDPOINTS.userByokAccountActions(pending.userId), {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled }),
    });
    if (pending !== ADMIN_STATE.pendingUserByokAccountActions ||
        !reflectUserAction(requestState, data, "byok_account_actions_enabled", pending.enabled, closeUserByokAccountActionsDialog)) return;
    const cancelledQueuedExecutions = Number(
      data.cancelled_queued_executions || data.data?.cancelled_queued_executions || 0
    );
    toast(
      pending.enabled
        ? "已授权用户执行模型请求的社交账号动作"
        : cancelledQueuedExecutions > 0
          ? `已撤销模型账号动作执行授权，并取消 ${formatNumber(cancelledQueuedExecutions)} 个排队请求`
          : "已撤销用户的模型账号动作执行授权",
      "success",
      4600
    );
  });
});

$("admin-user-byok-account-actions-cancel").addEventListener(
  "click",
  closeUserByokAccountActionsDialog
);
$("admin-user-byok-account-actions-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeUserByokAccountActionsDialog();
});

$("admin-user-byok-autonomous-agent-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-user-byok-autonomous-agent-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingUserByokAutonomousAgent;
    const requestState = captureUserAction(pending);
    if (typeof pending.enabled !== "boolean") {
      throw new AdminApiError("无人值守运营 Agent 授权操作已经失效，请重新打开用户详情");
    }
    const data = await adminApi(ADMIN_ENDPOINTS.userByokAutonomousAgent(pending.userId), {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled }),
    });
    if (pending !== ADMIN_STATE.pendingUserByokAutonomousAgent ||
        !reflectUserAction(requestState, data, "byok_autonomous_agent_enabled", pending.enabled, closeUserByokAutonomousAgentDialog)) return;
    const cancelledTasks = Number(
      data.cancelled_autonomy_tasks || data.data?.cancelled_autonomy_tasks || 0
    );
    toast(
      pending.enabled
        ? "已授权用户使用无人值守运营 Agent"
        : cancelledTasks > 0
          ? `已撤销无人值守运营 Agent 授权，并取消 ${formatNumber(cancelledTasks)} 个未开始任务`
          : "已撤销用户的无人值守运营 Agent 授权",
      "success",
      4600
    );
  });
});

$("admin-user-byok-autonomous-agent-cancel").addEventListener(
  "click",
  closeUserByokAutonomousAgentDialog
);
$("admin-user-byok-autonomous-agent-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeUserByokAutonomousAgentDialog();
});

populateAuditActionOptions();

$("admin-audit-filter-form").addEventListener("submit", (event) => {
  event.preventDefault();
  applyListFilters("audit");
  void loadAudits(1);
});

$("admin-audit-filter-reset").addEventListener("click", () => {
  $("admin-audit-filter-form").reset();
  applyListFilters("audit");
  void loadAudits(1);
});

$("admin-totp-start-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-totp-start");
  void withPending(button, async () => {
    try {
      const password = $("admin-totp-start-password").value;
      const currentTotp = $("admin-totp-current-code").value.trim();
      if (!password) throw new AdminApiError("请输入管理员密码");
      if (ADMIN_STATE.me?.totp_enabled && !/^\d{6}$/.test(currentTotp)) {
        throw new AdminApiError("重新绑定时请输入当前身份验证器验证码");
      }
      if (ADMIN_STATE.me?.totp_enabled && !window.confirm("重新绑定会替换当前身份验证器设置。确认继续？")) return;
      const data = await adminApi(ADMIN_ENDPOINTS.totpStart, {
        method: "POST",
        body: JSON.stringify({ password, current_totp: currentTotp || null }),
      });
      const enrollment = data.enrollment || data.data?.enrollment || data.data || data;
      const secret = String(enrollment.secret || "");
      const provisioningUri = String(enrollment.provisioning_uri || enrollment.uri || "");
      if (!secret || !provisioningUri) throw new AdminApiError("服务未返回完整的身份验证器绑定信息");
      clearUnlockState();
      ADMIN_STATE.totpEnrollment = { secret, provisioningUri };
      ADMIN_STATE.totpEnrollmentTimer = setTimeout(() => {
        clearTotpEnrollment();
        toast("身份验证器绑定信息已失效，请重新开始绑定", "error", 4200);
      }, 10 * 60 * 1000);
      $("admin-totp-secret").value = secret;
      $("admin-totp-uri").value = provisioningUri;
      $("admin-totp-enrollment").hidden = false;
      toast("绑定信息已生成，请立即在身份验证器中添加", "success", 4200);
    } finally {
      clearFieldValues("admin-totp-start-password", "admin-totp-current-code");
    }
  });
});

$("admin-totp-copy-secret").addEventListener("click", (event) => {
  void withPending(event.currentTarget, () => copyText(ADMIN_STATE.totpEnrollment?.secret, "手动输入密钥已复制"));
});

$("admin-totp-copy-uri").addEventListener("click", (event) => {
  void withPending(event.currentTarget, () => copyText(ADMIN_STATE.totpEnrollment?.provisioningUri, "配置地址已复制"));
});

$("admin-totp-confirm-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = event.submitter || event.currentTarget.querySelector('button[type="submit"]');
  void withPending(button, async () => {
    try {
      const code = $("admin-totp-confirm-code").value.trim();
      if (!/^\d{6}$/.test(code)) throw new AdminApiError("请输入有效的身份验证器验证码");
      await adminApi(ADMIN_ENDPOINTS.totpConfirm, { method: "POST", body: JSON.stringify({ code }) });
      clearTotpEnrollment();
      await loadAdminMe();
      toast("身份验证器已成功绑定", "success");
    } finally {
      clearFieldValues("admin-totp-confirm-code");
    }
  });
});

$("admin-totp-cancel").addEventListener("click", (event) => {
  void withPending(event.currentTarget, async () => {
    const confirmed = await cancelPendingTotpEnrollment({ notifyFailure: true });
    if (!ADMIN_STATE.authenticated) return;
    try {
      await loadAdminMe();
    } catch {
      /* The next authenticated request will refresh the visible state. */
    }
    if (confirmed) toast("本次身份验证器绑定已取消");
  });
});

$("admin-password-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-password-submit");
  void withPending(button, async () => {
    try {
      const currentPassword = $("admin-current-password").value;
      const newPassword = $("admin-new-password").value;
      const confirmation = $("admin-new-password-confirm").value;
      if (!currentPassword) throw new AdminApiError("请输入当前密码");
      if (newPassword.length < 12) throw new AdminApiError("新密码至少需要十二个字符");
      if (newPassword !== confirmation) throw new AdminApiError("两次输入的新密码不一致");
      if (!window.confirm("修改密码后将退出管理端，确认继续？")) return;
      await adminApi(ADMIN_ENDPOINTS.password, {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      await logoutAdmin("管理员密码已修改，请使用新密码重新登录。");
    } finally {
      clearFieldValues("admin-current-password", "admin-new-password", "admin-new-password-confirm");
    }
  });
});

$("admin-unlock-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-unlock-submit");
  void withPending(button, async () => {
    try {
      const password = $("admin-unlock-password").value;
      const totpCode = $("admin-unlock-totp").value.trim();
      $("admin-unlock-message").textContent = "";
      if (!password) throw new AdminInputError("请输入管理员密码", $("admin-unlock-password"));
      if (!/^\d{6}$/.test(totpCode)) throw new AdminInputError("请输入六位身份验证器验证码", $("admin-unlock-totp"));
      const pendingUserId = ADMIN_STATE.pendingCredentialUserId;
      const pendingRawResponse = ADMIN_STATE.pendingRawResponse;
      const data = await adminApi(ADMIN_ENDPOINTS.credentialUnlock, {
        method: "POST",
        body: JSON.stringify({ password, totp_code: totpCode }),
      });
      const unlockedUntil = firstValue(data, ["unlocked_until", "expires_at"], firstValue(data?.data, ["unlocked_until", "expires_at"], ""));
      setUnlockUntil(unlockedUntil);
      closeUnlockDialog();
      toast("敏感访问已临时解锁", "success");
      if (ADMIN_STATE.selectedUserTab === "credentials") renderCredentialsTab();
      if (pendingUserId) await viewUserCredentials(pendingUserId);
      else if (pendingRawResponse && ADMIN_STATE.selectedUserTab === "raw") {
        await loadRawResponseDetail(pendingRawResponse, null);
      }
    } finally {
      clearFieldValues("admin-unlock-password", "admin-unlock-totp");
    }
  });
});

$("admin-unlock-cancel").addEventListener("click", closeUnlockDialog);
$("admin-unlock-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeUnlockDialog();
});

$("admin-credentials-close").addEventListener("click", clearCredentialDisplay);
$("admin-credentials-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  clearCredentialDisplay();
});

$("admin-media-close").addEventListener("click", closeMediaDialog);
$("admin-media-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeMediaDialog();
});

document.addEventListener("keydown", (event) => {
  if (!ADMIN_STATE.sidebarOpen) {
    if (event.key === "Escape" && !event.repeat && !event.isComposing && !event.defaultPrevented &&
        ADMIN_STATE.currentView === "users" && ADMIN_STATE.selectedUserId &&
        !document.querySelector("dialog[open]") && !event.target.closest?.("input,select,textarea,[contenteditable]")) {
      event.preventDefault();
      requestUserListReturn();
    }
    return;
  }
  if (event.key === "Escape") {
    event.preventDefault();
    closeCompactNavigation();
  } else if (event.key === "Tab") {
    const buttons = $("admin-sidebar").querySelectorAll("button");
    const first = buttons[0];
    const last = buttons[buttons.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }
});

const handleNavigationViewportChange = () => {
  const focusInDrawer = $("admin-sidebar").contains(document.activeElement);
  const search = $("admin-global-search-form");
  setCompactSearch(isCompactNavigation() && search.contains(document.activeElement));
  if (!isCompactNavigation() && document.activeElement === $("admin-search-toggle")) {
    $("admin-global-search").focus({ preventScroll: true });
  }
  ADMIN_STATE.sidebarOpen = false;
  applyNavigationState();
  if (focusInDrawer) $("admin-sidebar-toggle").focus({ preventScroll: true });
};
if (typeof ADMIN_COMPACT_NAV_QUERY.addEventListener === "function") {
  ADMIN_COMPACT_NAV_QUERY.addEventListener("change", handleNavigationViewportChange);
} else if (typeof ADMIN_COMPACT_NAV_QUERY.addListener === "function") {
  ADMIN_COMPACT_NAV_QUERY.addListener(handleNavigationViewportChange);
}

window.addEventListener("hashchange", () => {
  if (!ADMIN_STATE.authenticated) return;
  const view = viewFromHash();
  // On in-app history changes, close only the top layer. A confirmation
  // must never float over a different section, even on a slow write.
  const current = ADMIN_STATE.currentView;
  const detail = current === "users" && ADMIN_STATE.selectedUserId;
  const dialog = document.querySelector("dialog[open]");
  if ((dialog || ADMIN_STATE.sidebarOpen) && location.hash !== (detail ? USER_DETAIL_HASH : `#/${current}`)) {
    if (detail) pushUserDetailEntry();
    else setViewHash(current);
    if (dialog) dialog.dispatchEvent(new Event("cancel", { cancelable: true }));
    else closeCompactNavigation();
    return;
  }
  if (view === "users" && current === "users") {
    if (detail && location.hash !== USER_DETAIL_HASH) {
      returnToUserList();
      return;
    }
    if (location.hash === USER_DETAIL_HASH && !ADMIN_STATE.selectedUserId) {
      const origin = $("admin-user-table").querySelector("button[data-detail-origin]");
      if (history.state?.adminUserDetail && origin && !ADMIN_STATE.pageHidden && !document.querySelector("dialog[open]")) {
        origin.click();
      } else {
        setViewHash("users", { replace: true });
      }
      return;
    }
  }
  void activateView(view, { updateHash: false });
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) privacyClearForHiddenPage();
  else if (ADMIN_STATE.pageHidden) void restoreVisiblePage();
});

window.addEventListener("pagehide", () => {
  privacyClearForHiddenPage({ refreshCurrentView: true });
});

window.addEventListener("pageshow", (event) => {
  if (event.persisted && ADMIN_STATE.pageHidden) void restoreVisiblePage();
});

window.addEventListener("offline", () => {
  if (!ADMIN_STATE.authenticated || ADMIN_STATE.pageHidden) return;
  ADMIN_STATE.needsRefresh = true;
  toast("网络连接已断开，管理操作可能失败", "warn", 4200);
});

window.addEventListener("online", () => {
  if (!ADMIN_STATE.authenticated || ADMIN_STATE.pageHidden) return;
  toast("网络连接已恢复", "success", 2400);
});

(async function bootAdmin() {
  resetAdminState();
  if (logoutGuard.pending()) {
    showLogin();
    logoutGuard.render();
    return;
  }
  const generation = ADMIN_STATE.authGeneration;
  ADMIN_STATE.pageHidden = document.hidden;
  try {
    const authenticated = await loadAdminMe({ optional: true });
    if (generation !== ADMIN_STATE.authGeneration || logoutGuard.pending()) return;
    if (authenticated) {
      ADMIN_STATE.pageHidden = false;
      showApplication();
      const requestedView = viewFromHash();
      setViewHash(requestedView, { replace: true });
      await activateView(requestedView, { force: true, updateHash: false });
      return;
    }
  } catch (error) {
    if (generation !== ADMIN_STATE.authGeneration || logoutGuard.pending()) return;
    $("admin-login-message").textContent = error?.message || "管理服务暂时不可用";
  }
  showLogin($("admin-login-message").textContent);
})();
