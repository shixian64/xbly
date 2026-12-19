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

const ADMIN_STATE = {
  authenticated: false,
  authGeneration: 0,
  me: null,
  currentView: "overview",
  viewGeneration: 0,
  listRequestGenerations: {},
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
  conversationListPage: 1,
  userListReturnFocus: null,
  detailPage: 1,
  detailFilters: {
    mediaState: "all",
    relationshipKind: "",
    relationshipState: "",
    activityEventType: "",
    agentRecordKind: "runs",
    agentRecordStatus: "",
    agentRunType: "",
  },
  unlockUntil: 0,
  unlockReason: "",
  unlockTimer: null,
  pendingCredentialUserId: "",
  pendingRawResponse: null,
  rawDetailVisible: false,
  pendingUserStatus: null,
  pendingUserMediaQuota: null,
  pendingMatchPoolOnlineList: null,
  pendingNearbyCustomCity: null,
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
  chat_retention_days: "聊天保存天数",
  match_pool_online_list_enabled: "非匹配主动私信权限",
  nearby_custom_city_enabled: "自定义城市筛选权限",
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
  reason: "操作理由",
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

function markPageUpdated(value = Date.now()) {
  const target = $("admin-page-updated");
  if (!target) return;
  target.textContent = `最近更新 ${formatDate(value)}`;
}

function updateViewContext(view) {
  const meta = ADMIN_VIEW_META[view] || ADMIN_VIEW_META.overview;
  document.title = `${meta.title} - XBLY 管理工作台`;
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
    toggle.textContent = ADMIN_STATE.sidebarOpen ? "关闭导航" : "打开导航";
    toggle.setAttribute("aria-expanded", ADMIN_STATE.sidebarOpen ? "true" : "false");
    backdrop.hidden = !ADMIN_STATE.sidebarOpen;
    document.body.classList.toggle("admin-navigation-open", ADMIN_STATE.sidebarOpen);
  } else {
    shell.dataset.sidebarCollapsed = ADMIN_STATE.sidebarCollapsed ? "true" : "false";
    delete shell.dataset.sidebarOpen;
    toggle.textContent = ADMIN_STATE.sidebarCollapsed ? "展开导航" : "收起导航";
    toggle.setAttribute("aria-expanded", ADMIN_STATE.sidebarCollapsed ? "false" : "true");
    backdrop.hidden = true;
    document.body.classList.remove("admin-navigation-open");
  }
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
  const wrapper = element("div");
  wrapper.appendChild(element("span", "admin-table-primary", textOrDash(primary)));
  if (secondary) wrapper.appendChild(element("span", "admin-table-secondary", secondary));
  return wrapper;
}

function resultSummaryText(meta, visibleCount, filterDescription = "") {
  const rangeStart = visibleCount ? (meta.page - 1) * meta.limit + 1 : 0;
  const rangeEnd = visibleCount ? rangeStart + visibleCount - 1 : 0;
  const totalText = meta.total === null ? `当前页 ${formatNumber(visibleCount)} 条` : `共 ${formatNumber(meta.total)} 条`;
  const rangeText = visibleCount ? `，当前显示第 ${formatNumber(rangeStart)} 至 ${formatNumber(rangeEnd)} 条` : "，当前没有结果";
  return `${filterDescription ? `${filterDescription}，` : ""}${totalText}${rangeText}`;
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
const adminNumberFormat = new Intl.NumberFormat("zh-CN");

function formatDate(value) {
  if (value === null || value === undefined || value === "") return "未提供";
  let date;
  if (typeof value === "number" || /^\d{10,13}$/.test(String(value))) {
    const numeric = Number(value);
    date = new Date(String(Math.trunc(numeric)).length === 10 ? numeric * 1000 : numeric);
  } else {
    date = new Date(String(value));
  }
  if (Number.isNaN(date.getTime())) return String(value);
  return adminDateFormat.format(date);
}

function formatNumber(value) {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? adminNumberFormat.format(numeric) : textOrDash(value);
}

function formatBytes(value) {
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
  return `${current.toFixed(digits)} ${units[index]}`;
}

function formatStatus(value) {
  const raw = String(value || "").trim().toLowerCase();
  const labels = {
    active: "正常",
    enabled: "已启用",
    available: "可使用",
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
  if (["pending", "used", "exhausted", "expired"].includes(raw)) return "warning";
  if (["disabled", "failed", "error", "deleted", "revoked"].includes(raw)) return "danger";
  return "neutral";
}

function statusBadge(value) {
  const badge = element("span", "admin-status", formatStatus(value));
  badge.dataset.tone = statusTone(value);
  return badge;
}

function safeHttpUrl(value) {
  try {
    const url = new URL(String(value || ""), window.location.origin);
    return url.protocol === "https:" ? url.href : "";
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

function invalidateUserDetailRequests() {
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
  }
  const title = $("admin-media-title");
  const description = $("admin-media-description");
  if (title) title.textContent = "媒体预览";
  if (description) description.textContent = "";
  const dialog = $("admin-media-dialog");
  if (dialog?.open) dialog.close();
}

function openMediaDialog(media, url, expiresIn = 0) {
  closeMediaDialog();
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

  let previewContent;
  if (contentType.startsWith("image/") || kind === "image") {
    previewContent = document.createElement("img");
    previewContent.alt = filename ? `${filename} 预览` : "媒体内容预览";
    previewContent.referrerPolicy = "no-referrer";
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
      if (!previewContent.getAttribute("src")) return;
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

function closeNearbyCustomCityDialog() {
  ADMIN_STATE.pendingNearbyCustomCity = null;
  clearInputValues($("admin-nearby-custom-city-form"));
  const dialog = $("admin-nearby-custom-city-dialog");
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
  ADMIN_STATE.conversationListPage = 1;
  ADMIN_STATE.userListReturnFocus = null;
  ADMIN_STATE.rawDetailVisible = false;
  clearFieldValues("admin-global-search");
  for (const id of ["admin-user-summary", "admin-invite-summary", "admin-audit-summary",
    "admin-user-detail-title", "admin-user-detail-subtitle"]) $(id).textContent = "";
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
  closeNearbyCustomCityDialog();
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
    [
      "admin-invite-create-form",
      "admin-invite-filter-form",
      "admin-user-filter-form",
      "admin-audit-filter-form",
    ].forEach((id) => $(id)?.reset());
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
  ADMIN_STATE.detailFilters = {
    mediaState: "all",
    relationshipKind: "",
    relationshipState: "",
    activityEventType: "",
    agentRecordKind: "runs",
    agentRecordStatus: "",
    agentRunType: "",
  };
  ADMIN_STATE.viewGeneration += 1;
  ADMIN_STATE.invitePage = 1;
  ADMIN_STATE.userPage = 1;
  ADMIN_STATE.auditPage = 1;
  ADMIN_STATE.detailPage = 1;
  ADMIN_STATE.visibilityRefreshPending = false;
  ADMIN_STATE.needsRefresh = false;
  $("admin-identity").textContent = "管理员";
  $("admin-session-status").textContent = "会话未验证";
  $("admin-totp-indicator").textContent = "身份验证器状态待确认";
  applyNavigationState();
}

function showLogin(message = "") {
  $("admin-shell").hidden = true;
  $("admin-login-screen").hidden = false;
  clearInputValues($("admin-login-form"));
  $("admin-login-message").textContent = message;
  if (!window.matchMedia("(pointer: coarse)").matches) {
    setTimeout(() => {
      if (!$("admin-login-screen").hidden) $("admin-username").focus();
    }, 0);
  }
}

function showApplication() {
  $("admin-login-screen").hidden = true;
  $("admin-shell").hidden = false;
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
  $("admin-totp-indicator").textContent = admin.totp_enabled
    ? "身份验证器已启用"
    : "身份验证器未启用";
  const unlockedUntil = firstValue(admin, ["sensitive_unlocked_until", "credentials_unlocked_until"], firstValue(data, ["unlocked_until"], ""));
  if (unlockedUntil && new Date(unlockedUntil).getTime() > Date.now() && ADMIN_STATE.unlockReason) {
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

function renderLoading(container, text = "正在加载数据") {
  container.setAttribute("aria-busy", "true");
  container.replaceChildren(element("div", "admin-loading", text));
}

function replaceLoaded(container, ...nodes) {
  container.replaceChildren(...nodes);
  container.removeAttribute("aria-busy");
}

function renderEmpty(container, text = "暂无数据") {
  container.removeAttribute("aria-busy");
  container.replaceChildren(element("div", "admin-empty", text));
}

function renderError(container, error) {
  const panel = element("div", "admin-error-panel");
  panel.appendChild(element("p", "", error?.message || "数据加载失败"));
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
    th.scope = "col";
    th.textContent = column.label;
    headerRow.appendChild(th);
  });
  thead.appendChild(headerRow);
  const tbody = document.createElement("tbody");
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    columns.forEach((column) => {
      const td = document.createElement("td");
      td.dataset.label = column.label;
      appendCellValue(td, column.render(row));
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
  table.append(thead, tbody);
  container.appendChild(table);
}

function renderPagination(container, meta, onPage) {
  container.replaceChildren();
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

function metricCard(label, value, note = "") {
  const card = element("article", "admin-metric");
  card.append(element("span", "", label), element("strong", "", value));
  if (note) card.appendChild(element("small", "", note));
  return card;
}

function healthCard(title, description, state, tone = "neutral") {
  const card = element("article", "admin-health-card");
  card.dataset.tone = tone;
  const copy = element("div");
  copy.append(element("strong", "", title), element("span", "", description));
  card.append(copy, element("span", "admin-health-state", state));
  return card;
}

function dataMetric(label, value) {
  const card = element("article", "admin-data-metric");
  card.append(element("span", "", label), element("strong", "", value));
  return card;
}

function knownMetric(source, keys, fallback = 0) {
  return firstValue(source, keys, fallback);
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
    const overview = data.overview || data.data?.overview || data.data || data;
    ADMIN_STATE.overviewSnapshot = overview;
    const users = overview.users || {};
    const archivedData = overview.data || {};
    const sessions = overview.sessions || {};
    const invites = overview.invites || {};
    const totalUsers = Number(knownMetric(users, ["total"], 0)) || 0;
    const activeUsers = Number(knownMetric(users, ["active"], 0)) || 0;
    const disabledUsers = Number(knownMetric(users, ["disabled"], 0)) || 0;
    const activeInvites = Number(knownMetric(invites, ["active"], 0)) || 0;
    const totalInvites = Number(knownMetric(invites, ["total"], 0)) || 0;
    const storageData = overview.storage || {};
    const dependencies = Array.isArray(overview.dependencies) ? overview.dependencies : [];
    const unavailableDependencies = dependencies.filter((item) => item?.status === "unavailable");
    const degradedDependencies = dependencies.filter((item) => item?.status === "degraded");
    const dependencyTone = unavailableDependencies.length
      ? "danger"
      : degradedDependencies.length
        ? "warning"
        : dependencies.length
          ? "success"
          : "warning";
    const dependencySummary = unavailableDependencies.length
      ? `${formatNumber(unavailableDependencies.length)} 项不可用`
      : degradedDependencies.length
        ? `${formatNumber(degradedDependencies.length)} 项降级`
        : dependencies.length
          ? "已观测依赖均可用"
          : "尚未获得外部依赖状态";
    const used = Number(knownMetric(storageData, ["used_bytes", "media_used_bytes"], 0)) || 0;
    const quota = Number(knownMetric(storageData, ["quota_bytes", "media_quota_bytes"], 0)) || 0;
    const storagePercent = quota > 0 ? Math.min(999, (used / quota) * 100) : 0;
    const storageTone = quota <= 0 || storagePercent < 80 ? "success" : storagePercent < 95 ? "warning" : "danger";
    alerts.replaceChildren(
      healthCard(
        "用户可用性",
        `${formatNumber(activeUsers)} 名正常，${formatNumber(disabledUsers)} 名已停用`,
        totalUsers ? `${Math.round((activeUsers / totalUsers) * 100)}% 正常` : "暂无用户",
        disabledUsers > 0 ? "warning" : "success"
      ),
      healthCard(
        "存储容量",
        quota > 0 ? `已使用 ${formatBytes(used)}，剩余 ${formatBytes(Math.max(0, quota - used))}` : "系统未返回存储额度",
        quota > 0 ? `${storagePercent.toFixed(storagePercent >= 10 ? 0 : 1)}%` : "待配置",
        quota > 0 ? storageTone : "warning"
      ),
      healthCard(
        "敏感访问保护",
        ADMIN_STATE.me?.totp_enabled ? "身份验证器已启用，可按需解锁敏感数据" : "未绑定身份验证器，敏感数据保持锁定",
        ADMIN_STATE.me?.totp_enabled ? "保护已启用" : "需要配置",
        ADMIN_STATE.me?.totp_enabled ? "success" : "warning"
      ),
      healthCard(
        "外部依赖",
        dependencySummary,
        dependencies.length ? `${formatNumber(dependencies.length)} 项已观测` : "等待请求样本",
        dependencyTone
      )
    );
    replaceLoaded(metrics,
      metricCard("用户总数", formatNumber(totalUsers), `${formatNumber(disabledUsers)} 名已停用`),
      metricCard("当前用户会话", formatNumber(knownMetric(sessions, ["web_active"], 0)), "仍在有效期内的本站会话"),
      metricCard("已保存会话", formatNumber(knownMetric(archivedData, ["conversations"], 0)), `${formatNumber(knownMetric(archivedData, ["messages"], 0))} 条消息`),
      metricCard(
        "可用邀请码",
        formatNumber(activeInvites),
        typeof invites.invite_required === "boolean"
          ? invites.invite_required
            ? `需邀请码准入，共创建 ${formatNumber(totalInvites)} 个`
            : `已关闭邀请码限制，共创建 ${formatNumber(totalInvites)} 个`
          : `共创建 ${formatNumber(totalInvites)} 个`
      )
    );
    storage.replaceChildren();
    const storageSummary = element("div", "admin-storage-summary");
    storageSummary.append(
      element("strong", "", quota > 0 ? `${storagePercent.toFixed(storagePercent >= 10 ? 0 : 1)}%` : "待配置"),
      element("span", "", quota > 0 ? `已使用 ${formatBytes(used)}` : `当前使用 ${formatBytes(used)}`)
    );
    storage.appendChild(storageSummary);
    if (quota > 0) {
      const progress = element("progress", "admin-progress");
      progress.max = quota;
      progress.value = Math.min(used, quota);
      progress.setAttribute("aria-label", "媒体存储使用比例");
      storage.appendChild(progress);
      const storageMeta = element("p", "admin-storage-meta");
      storageMeta.append(
        element("span", "", `已使用 ${formatBytes(used)}`),
        element("span", "", `总额度 ${formatBytes(quota)}`)
      );
      storage.appendChild(storageMeta);
    } else {
      storage.appendChild(element("p", "admin-field-note", "未提供系统存储总额度，暂时无法计算使用比例。"));
    }
    health.replaceChildren();
    const healthGrid = element("div", "admin-data-metric-grid");
    healthGrid.append(
      dataMetric("有效用户会话", formatNumber(knownMetric(sessions, ["web_active"], 0))),
      dataMetric("有效管理会话", formatNumber(knownMetric(sessions, ["admin_active"], 0))),
      dataMetric("可用邀请码", formatNumber(activeInvites)),
      dataMetric("统计时间", overview.generated_at ? formatDate(overview.generated_at) : "未提供")
    );
    const dependencyStatusLabels = {
      available: "可用",
      degraded: "降级",
      unavailable: "不可用",
    };
    for (const dependency of dependencies.slice(0, 12)) {
      const provider = String(dependency?.provider || "外部服务");
      const domain = String(dependency?.domain || "能力");
      const status = dependencyStatusLabels[dependency?.status] || "未知";
      healthGrid.append(dataMetric(`${provider} / ${domain}`, status));
    }
    health.appendChild(healthGrid);
    jobs.replaceChildren();
    const dataGrid = element("div", "admin-data-metric-grid");
    dataGrid.append(
      dataMetric("会话", formatNumber(knownMetric(archivedData, ["conversations"], 0))),
      dataMetric("消息", formatNumber(knownMetric(archivedData, ["messages"], 0))),
      dataMetric("媒体", formatNumber(knownMetric(archivedData, ["media"], 0))),
      dataMetric("关系", formatNumber(knownMetric(archivedData, ["relationships"], 0))),
      dataMetric("活动", formatNumber(knownMetric(archivedData, ["activities"], 0))),
      dataMetric("有效原始响应", formatNumber(knownMetric(archivedData, ["raw_responses_active"], 0))),
      dataMetric("有效审计日志", formatNumber(knownMetric(archivedData, ["audit_logs_active"], 0))),
      dataMetric("媒体存储", formatBytes(used))
    );
    jobs.appendChild(dataGrid);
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

function prepareInvitePolicyLoading() {
  const target = $("admin-invite-policy-control");
  if (!target || ADMIN_STATE.invitePolicyControl) return;
  target.replaceChildren(
    element("p", "admin-field-note", "正在同步登录邀请码准入策略状态")
  );
}

function renderInvitePolicyControl() {
  const target = $("admin-invite-policy-control");
  if (!target) return;
  target.replaceChildren();
  target.removeAttribute("aria-busy");
  const policy = ADMIN_STATE.invitePolicyControl;
  if (!policy || typeof policy !== "object") {
    target.appendChild(
      element("p", "admin-field-note", "正在同步登录邀请码准入策略状态")
    );
    return;
  }

  const inviteRequired = policy.invite_required !== false;
  const featurePanel = element("section", "admin-feature-panel");
  const featureCopy = element("div", "admin-feature-panel-copy");
  featureCopy.appendChild(
    element("h4", "", inviteRequired ? "首次登录邀请码限制已开启" : "首次登录邀请码限制已关闭")
  );
  featureCopy.appendChild(
    element(
      "p",
      "",
      inviteRequired
        ? "新用户首次登录本站时必须验证有效邀请码；已绑定本站账号的老用户可直接登录。"
        : "所有用户验证账号密码或短信验证码后即可直接登录，不再要求输入邀请码；下方邀请码记录仍保留可查。"
    )
  );
  const featureToggle = element("label", "admin-feature-switch");
  const featureInput = document.createElement("input");
  featureInput.type = "checkbox";
  featureInput.checked = inviteRequired;
  featureInput.setAttribute("role", "switch");
  featureInput.setAttribute("aria-label", "控制登录邀请码准入限制全局开关");
  const featureTrack = element("span", "admin-feature-switch-track");
  featureTrack.setAttribute("aria-hidden", "true");
  const featureLabel = element(
    "span",
    "admin-feature-switch-label",
    inviteRequired ? "已开启" : "已关闭"
  );
  featureInput.addEventListener("change", () => {
    const targetRequired = featureInput.checked;
    featureInput.checked = !targetRequired;
    openInvitePolicyDialog(targetRequired);
  });
  featureToggle.append(featureInput, featureTrack, featureLabel);
  featurePanel.append(featureCopy, featureToggle);
  target.appendChild(featurePanel);

  const metrics = element("div", "admin-data-metric-grid");
  metrics.append(
    dataMetric("新用户准入要求", inviteRequired ? "必须验证邀请码" : "免邀请码直接登录"),
    dataMetric("策略来源", policy.source === "database" ? "管理端运行时配置" : "系统默认配置"),
    dataMetric("最近变更时间", policy.updated_at ? formatDate(policy.updated_at) : "未变更")
  );
  target.appendChild(metrics);
}

function syncInvitePolicyFromListResponse(data) {
  const rawPolicy = data?.policy || data?.data?.policy;
  if (rawPolicy && typeof rawPolicy === "object") {
    ADMIN_STATE.invitePolicyControl = { ...rawPolicy };
  } else if (!ADMIN_STATE.invitePolicyControl) {
    ADMIN_STATE.invitePolicyControl = { invite_required: true, source: "default" };
  }
  renderInvitePolicyControl();
}

function syncInvitePolicyLoadError() {
  const target = $("admin-invite-policy-control");
  if (!target || ADMIN_STATE.invitePolicyControl) return;
  target.removeAttribute("aria-busy");
  target.replaceChildren(
    element("p", "admin-field-note", "准入策略状态暂未加载，请点击下方重试或右上角刷新。")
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
  setTimeout(() => $("admin-invite-policy-reason").focus(), 0);
}

async function loadInvites(page = ADMIN_STATE.invitePage) {
  ADMIN_STATE.invitePage = Math.max(1, Number(page) || 1);
  if (typeof prepareInvitePolicyLoading === "function") prepareInvitePolicyLoading();
  const container = $("admin-invite-table");
  renderLoading(container);
  $("admin-invite-pagination").replaceChildren();
  const requestState = beginAdminListRequest("invites");
  const state = $("admin-invite-status").value || "all";
  const summary = $("admin-invite-summary");
  summary.textContent = "正在统计邀请码结果";
  try {
    const data = await adminApi(
      `${ADMIN_ENDPOINTS.invites}${queryString({ page: ADMIN_STATE.invitePage, limit: ADMIN_PAGE_LIMIT, state })}`
    );
    if (!isCurrentAdminListRequest(requestState)) return;
    if (typeof syncInvitePolicyFromListResponse === "function") {
      syncInvitePolicyFromListResponse(data);
    }
    const rows = extractItems(data);
    renderTable(
      container,
      [
        {
          label: "用途说明",
          render: (row) => primaryCell(row.label || "未填写用途", row.id ? `记录编号 ${row.id}` : ""),
        },
        { label: "状态", render: (row) => statusBadge(inviteStatus(row)) },
        {
          label: "使用情况",
          render: (row) => {
            const used = Number(row.use_count || 0);
            const maximum = Number(row.max_uses || 1);
            return primaryCell(`${formatNumber(used)} / ${formatNumber(maximum)}`, `剩余 ${formatNumber(Math.max(0, maximum - used))} 次`);
          },
        },
        { label: "失效时间", render: (row) => (row.expires_at ? formatDate(row.expires_at) : "长期有效") },
        { label: "最近使用", render: (row) => formatDate(row.last_used_at) },
        { label: "创建时间", render: (row) => formatDate(row.created_at) },
        {
          label: "操作",
          render: (row) => {
            const actions = element("div", "admin-table-actions");
            const button = element("button", "admin-button admin-button-danger admin-button-small", "禁用邀请码");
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
      "没有符合条件的邀请码"
    );
    const meta = paginationMeta(data, ADMIN_STATE.invitePage, ADMIN_PAGE_LIMIT, rows.length);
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

function userPermissionCell(user) {
  const permissions = [];
  if (user?.match_pool_online_list_enabled) permissions.push("非匹配主动私信");
  if (user?.nearby_custom_city_enabled) permissions.push("自定义城市筛选");
  if (user?.byok_model_runner_enabled) permissions.push("BYOK 模型运行器");
  if (user?.byok_account_actions_enabled) permissions.push("模型账号动作执行");
  if (user?.byok_autonomous_agent_enabled) permissions.push("无人值守运营 Agent");
  if (!permissions.length) return primaryCell("无额外授权", "使用默认功能范围");
  return primaryCell(permissions.join("、"), "已授权额外功能");
}

async function loadUsers(page = ADMIN_STATE.userPage) {
  ADMIN_STATE.userPage = Math.max(1, Number(page) || 1);
  const container = $("admin-user-table");
  renderLoading(container);
  $("admin-user-pagination").replaceChildren();
  const requestState = beginAdminListRequest("users");
  const q = $("admin-user-query").value.trim();
  const status = $("admin-user-status").value;
  const summary = $("admin-user-summary");
  summary.textContent = "正在统计用户结果";
  try {
    const data = await adminApi(
      `${ADMIN_ENDPOINTS.users}${queryString({ page: ADMIN_STATE.userPage, limit: ADMIN_PAGE_LIMIT, search: q, status })}`
    );
    if (!isCurrentAdminListRequest(requestState)) return;
    const rows = extractItems(data);
    renderTable(
      container,
      [
        {
          label: "用户",
          render: (row) => primaryCell(userDisplayName(row), row.id ? `内部编号 ${row.id}` : ""),
        },
        {
          label: "上游账号",
          render: (row) => primaryCell(userUpstreamUid(row) || "未提供", row.provider ? `来源 ${row.provider}` : ""),
        },
        { label: "状态", render: (row) => statusBadge(row.status || (row.disabled_at ? "disabled" : "active")) },
        {
          label: "功能权限",
          render: (row) => userPermissionCell(row),
        },
        {
          label: "媒体使用",
          render: (row) => primaryCell(formatBytes(row.media_used_bytes || 0), `额度 ${formatBytes(row.media_quota_bytes || 0)}`),
        },
        {
          label: "最近活动",
          render: (row) => primaryCell(formatDate(row.last_login_at), `创建于 ${formatDate(row.created_at)}`),
        },
        {
          label: "操作",
          render: (row) => {
            const button = element("button", "admin-button admin-button-primary admin-button-small", "查看详情");
            button.type = "button";
            button.disabled = !row.id;
            button.setAttribute("aria-label", `查看用户 ${userDisplayName(row)} 的完整数据`);
            button.addEventListener("click", () => void openUserDetail(row.id, row, button));
            return button;
          },
        },
      ],
      rows,
      "没有符合条件的用户"
    );
    const meta = paginationMeta(data, ADMIN_STATE.userPage, ADMIN_PAGE_LIMIT, rows.length);
    const statusLabel = status === "active" ? "正常用户" : status === "disabled" ? "已停用用户" : "全部状态";
    const queryLabel = q ? `，关键词“${q}”` : "";
    summary.textContent = resultSummaryText(meta, rows.length, `筛选条件：${statusLabel}${queryLabel}`);
    renderPagination($("admin-user-pagination"), meta, (nextPage) => void loadUsers(nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentAdminListRequest(requestState)) {
      renderError(container, error);
      summary.textContent = "用户数据加载失败";
    }
  }
}

async function openUserDetail(userId, seed = null, trigger = null) {
  const requestedUserId = String(userId || "");
  if (!requestedUserId) return;
  ADMIN_STATE.selectedUserId = requestedUserId;
  ADMIN_STATE.selectedUser = seed;
  ADMIN_STATE.selectedUserTab = "profile";
  ADMIN_STATE.selectedConversation = null;
  ADMIN_STATE.userListReturnFocus = trigger instanceof HTMLElement ? trigger : null;
  ADMIN_STATE.detailPage = 1;
  $("admin-user-list-panel").hidden = true;
  $("admin-user-detail").hidden = false;
  updateUserTabButtons();
  renderUserDetailHeader();
  $("admin-user-detail-close").focus({ preventScroll: true });
  $("admin-user-detail").scrollIntoView({ block: "start" });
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
    ADMIN_STATE.selectedUser = data.user || data.data?.user || data.data || data;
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
  $("admin-user-detail-pagination").replaceChildren();
  $("admin-user-detail").hidden = true;
  $("admin-user-list-panel").hidden = false;
  if (restoreFocus && returnFocus?.isConnected) setTimeout(() => returnFocus.focus(), 0);
}

function renderUserDetailHeader() {
  const user = ADMIN_STATE.selectedUser || {};
  $("admin-user-detail-title").textContent = userDisplayName(user);
  const uid = userUpstreamUid(user);
  const status = formatStatus(user.status || (user.disabled_at ? "disabled" : "active"));
  $("admin-user-detail-subtitle").textContent = [uid ? `上游用户编号 ${uid}` : "", `状态 ${status}`].filter(Boolean).join("，");
}

function updateUserTabButtons() {
  const counts = ADMIN_STATE.selectedUser?.counts || {};
  let selectedButton = null;
  $("admin-user-tabs")
    .querySelectorAll("[data-user-tab]")
    .forEach((button) => {
      const selected = button.dataset.userTab === ADMIN_STATE.selectedUserTab;
      const meta = ADMIN_USER_TAB_META[button.dataset.userTab] || { label: button.textContent, countKey: "" };
      const label = element("span", "admin-tab-label", meta.label);
      button.replaceChildren(label);
      if (meta.countKey && counts[meta.countKey] !== null && counts[meta.countKey] !== undefined) {
        label.appendChild(element("span", "admin-tab-count", formatNumber(counts[meta.countKey])));
      }
      button.setAttribute("aria-selected", selected ? "true" : "false");
      button.tabIndex = selected ? 0 : -1;
      if (selected) {
        button.setAttribute("aria-current", "page");
        selectedButton = button;
      } else {
        button.removeAttribute("aria-current");
      }
    });
  const panel = $("admin-user-detail-content");
  if (selectedButton) {
    panel.setAttribute("aria-labelledby", selectedButton.id);
    selectedButton.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
}

function renderUserProfile() {
  const container = $("admin-user-detail-content");
  const user = ADMIN_STATE.selectedUser || {};
  replaceLoaded(container);
  const profileHeader = element("header", "admin-user-profile-header");
  const profileCopy = element("div");
  profileCopy.append(
    element("h4", "", userDisplayName(user)),
    element(
      "p",
      "",
      [userUpstreamUid(user) ? `上游用户编号 ${userUpstreamUid(user)}` : "", user.id ? `内部编号 ${user.id}` : ""]
        .filter(Boolean)
        .join("，") || "用户身份信息未完整提供"
    )
  );
  profileHeader.append(profileCopy, statusBadge(user.status || (user.disabled_at ? "disabled" : "active")));
  container.appendChild(profileHeader);

  const counts = user.counts || {};
  const metricGrid = element("div", "admin-detail-metric-grid");
  metricGrid.append(
    dataMetric("有效登录会话", formatNumber(counts.active_sessions || 0)),
    dataMetric("归档消息", formatNumber(counts.messages || 0)),
    dataMetric("媒体资源", formatNumber(counts.media || 0)),
    dataMetric("关系与活动", formatNumber((Number(counts.relationships) || 0) + (Number(counts.activities) || 0)))
  );
  metricGrid.querySelectorAll(".admin-data-metric").forEach((item) => item.className = "admin-detail-metric");
  container.appendChild(metricGrid);

  const accountSection = element("section", "admin-detail-section");
  accountSection.appendChild(element("h4", "", "账号与同步"));
  const accountContent = element("div");
  renderDefinitionList(
    accountContent,
    {
      id: user.id,
      display_name: user.display_name,
      status: user.status,
      upstream_uid: user.upstream_uid,
      provider: user.provider,
      sync_enabled: user.sync_enabled,
      last_login_at: user.last_login_at,
      last_authenticated_at: user.last_authenticated_at,
      last_sync_at: user.last_sync_at,
      created_at: user.created_at,
      updated_at: user.updated_at,
    },
    ["id", "display_name", "status", "upstream_uid", "provider", "sync_enabled", "last_login_at", "last_authenticated_at", "last_sync_at", "created_at", "updated_at"]
  );
  accountSection.appendChild(accountContent);
  container.appendChild(accountSection);

  const dataSection = element("section", "admin-detail-section");
  dataSection.appendChild(element("h4", "", "配额与数据保留"));
  const dataContent = element("div");
  renderDefinitionList(
    dataContent,
    {
      media_used_bytes: user.media_used_bytes,
      media_pending_bytes: user.media_pending_bytes,
      media_quota_bytes: user.media_quota_bytes,
      media_quota_limit_bytes: user.media_quota_limit_bytes,
      chat_retention_days: user.chat_retention_days,
      invite_code_id: user.invite_code_id,
    },
    [
      "media_used_bytes",
      "media_pending_bytes",
      "media_quota_bytes",
      "media_quota_limit_bytes",
      "chat_retention_days",
      "invite_code_id",
    ]
  );
  dataSection.appendChild(dataContent);
  const quotaPanel = element("section", "admin-feature-panel");
  const quotaCopy = element("div", "admin-feature-panel-copy");
  const mediaUsedBytes = Math.max(0, Number(user.media_used_bytes) || 0);
  const mediaPendingBytes = Math.max(0, Number(user.media_pending_bytes) || 0);
  const mediaQuotaBytes = Math.max(0, Number(user.media_quota_bytes) || 0);
  const mediaRemainingBytes = Math.max(0, mediaQuotaBytes - mediaUsedBytes - mediaPendingBytes);
  quotaCopy.append(
    element("h4", "", "媒体存储额度"),
    element(
      "p",
      "",
      `已用 ${formatBytes(mediaUsedBytes)}，有效上传预留 ${formatBytes(mediaPendingBytes)}，当前可用 ${formatBytes(mediaRemainingBytes)}。`
    )
  );
  const quotaButton = element("button", "admin-button admin-button-secondary", "调整媒体额度");
  quotaButton.type = "button";
  quotaButton.disabled = !ADMIN_STATE.selectedUserId;
  quotaButton.addEventListener("click", openUserMediaQuotaDialog);
  quotaPanel.append(quotaCopy, quotaButton);
  dataSection.appendChild(quotaPanel);
  container.appendChild(dataSection);

  const advancedSection = element("details", "admin-detail-section");
  advancedSection.appendChild(element("summary", "", "查看用户资料与设备高级信息"));
  const advancedContent = element("div", "admin-detail-advanced");
  renderDefinitionList(
    advancedContent,
    { profile: user.profile || {}, device: user.device || {} },
    ["profile", "device"]
  );
  advancedSection.appendChild(advancedContent);
  container.appendChild(advancedSection);

  const permissionsSection = element("section", "admin-detail-section admin-permission-section");
  permissionsSection.appendChild(element("h4", "", "功能权限"));
  const accountActive = user.status !== "disabled" && !user.disabled_at;

  const onlineListEnabled = Boolean(user.match_pool_online_list_enabled);
  const featurePanel = element("section", "admin-feature-panel");
  const featureCopy = element("div", "admin-feature-panel-copy");
  featureCopy.appendChild(element("h4", "", "非匹配主动私信"));
  featureCopy.appendChild(
    element(
      "p",
      "",
      "在线用户列表、资料、动态和好友申请始终可用。开启后，该用户还可以从身边、资料、好友、访客和动态等非匹配入口主动发起私信；关闭后仅保留匹配私信和已有会话。"
    )
  );
  const featureToggle = element("label", "admin-feature-switch");
  const featureInput = document.createElement("input");
  featureInput.type = "checkbox";
  featureInput.checked = onlineListEnabled;
  featureInput.disabled = !ADMIN_STATE.selectedUserId;
  featureInput.setAttribute("role", "switch");
  featureInput.setAttribute("aria-label", "允许该用户从非匹配入口主动发起私信");
  const featureTrack = element("span", "admin-feature-switch-track");
  featureTrack.setAttribute("aria-hidden", "true");
  const featureLabel = element(
    "span",
    "admin-feature-switch-label",
    onlineListEnabled ? "已授权" : "未授权"
  );
  featureInput.addEventListener("change", () => {
    const targetEnabled = featureInput.checked;
    featureInput.checked = !targetEnabled;
    openMatchPoolOnlineListDialog(targetEnabled);
  });
  featureToggle.append(featureInput, featureTrack, featureLabel);
  featurePanel.append(featureCopy, featureToggle);
  permissionsSection.appendChild(featurePanel);

  const customCityEnabled = Boolean(user.nearby_custom_city_enabled);
  const cityPanel = element("section", "admin-feature-panel");
  const cityCopy = element("div", "admin-feature-panel-copy");
  cityCopy.appendChild(element("h4", "", "附近的人自定义城市"));
  cityCopy.appendChild(
    element(
      "p",
      "",
      "默认使用用户资料中配置的城市；资料没有城市时申请浏览器定位。开启后，该用户可以在附近的人中输入并筛选其他城市。"
    )
  );
  const cityToggle = element("label", "admin-feature-switch");
  const cityInput = document.createElement("input");
  cityInput.type = "checkbox";
  cityInput.checked = customCityEnabled;
  cityInput.disabled = !ADMIN_STATE.selectedUserId;
  cityInput.setAttribute("role", "switch");
  cityInput.setAttribute("aria-label", "允许该用户自定义附近的人城市");
  const cityTrack = element("span", "admin-feature-switch-track");
  cityTrack.setAttribute("aria-hidden", "true");
  const cityLabel = element(
    "span",
    "admin-feature-switch-label",
    customCityEnabled ? "已授权" : "未授权"
  );
  cityInput.addEventListener("change", () => {
    const targetEnabled = cityInput.checked;
    cityInput.checked = !targetEnabled;
    openNearbyCustomCityDialog(targetEnabled);
  });
  cityToggle.append(cityInput, cityTrack, cityLabel);
  cityPanel.append(cityCopy, cityToggle);
  permissionsSection.appendChild(cityPanel);

  const byokModelRunnerEnabled = Boolean(user.byok_model_runner_enabled);
  const byokModelRunnerPanel = element("section", "admin-feature-panel");
  const byokModelRunnerCopy = element("div", "admin-feature-panel-copy");
  byokModelRunnerCopy.appendChild(element("h4", "", "BYOK 模型运行器"));
  byokModelRunnerCopy.appendChild(
    element(
      "p",
      "",
      "授权后，该用户才能查看并使用个人模型运行器，配置自己的兼容模型接口和密钥，并进行语言风格分析与回复草稿生成。撤销授权会关闭用户运行开关、撤销账号动作执行与无人值守运营授权，并取消相关未开始任务。"
    )
  );
  const byokModelRunnerToggle = element("label", "admin-feature-switch");
  const byokModelRunnerInput = document.createElement("input");
  byokModelRunnerInput.type = "checkbox";
  byokModelRunnerInput.checked = byokModelRunnerEnabled;
  byokModelRunnerInput.disabled = !ADMIN_STATE.selectedUserId;
  byokModelRunnerInput.setAttribute("role", "switch");
  byokModelRunnerInput.setAttribute("aria-label", "允许该用户使用 BYOK 模型运行器");
  const byokModelRunnerTrack = element("span", "admin-feature-switch-track");
  byokModelRunnerTrack.setAttribute("aria-hidden", "true");
  const byokModelRunnerLabel = element(
    "span",
    "admin-feature-switch-label",
    byokModelRunnerEnabled ? "已授权" : "未授权"
  );
  byokModelRunnerInput.addEventListener("change", () => {
    const targetEnabled = byokModelRunnerInput.checked;
    byokModelRunnerInput.checked = !targetEnabled;
    openUserByokModelRunnerDialog(targetEnabled);
  });
  byokModelRunnerToggle.append(
    byokModelRunnerInput,
    byokModelRunnerTrack,
    byokModelRunnerLabel
  );
  byokModelRunnerPanel.append(byokModelRunnerCopy, byokModelRunnerToggle);
  permissionsSection.appendChild(byokModelRunnerPanel);

  const byokAccountActionsEnabled = Boolean(user.byok_account_actions_enabled);
  const byokAccountActionsPanel = element("section", "admin-feature-panel");
  const byokAccountActionsCopy = element("div", "admin-feature-panel-copy");
  byokAccountActionsCopy.appendChild(element("h4", "", "模型账号动作执行"));
  byokAccountActionsCopy.appendChild(
    element(
      "p",
      "",
      "这是独立的高风险授权。授权后，该用户仍需满足模型运行器全局开关、动作执行全局开关和个人执行设置，才能请求发送私信、发布文字动态、关注或取关。撤销授权会关闭个人执行设置、撤销无人值守运营授权并取消相关未开始任务。"
    )
  );
  const byokAccountActionsToggle = element("label", "admin-feature-switch");
  const byokAccountActionsInput = document.createElement("input");
  byokAccountActionsInput.type = "checkbox";
  byokAccountActionsInput.checked = byokAccountActionsEnabled;
  byokAccountActionsInput.disabled =
    !ADMIN_STATE.selectedUserId ||
    ((!byokModelRunnerEnabled || !accountActive) && !byokAccountActionsEnabled);
  byokAccountActionsInput.setAttribute("role", "switch");
  byokAccountActionsInput.setAttribute("aria-label", "允许该用户执行模型请求的社交账号动作");
  const byokAccountActionsTrack = element("span", "admin-feature-switch-track");
  byokAccountActionsTrack.setAttribute("aria-hidden", "true");
  const byokAccountActionsLabel = element(
    "span",
    "admin-feature-switch-label",
    byokAccountActionsEnabled
      ? "已授权"
      : !accountActive
        ? "用户已停用"
      : byokModelRunnerEnabled
        ? "未授权"
        : "等待模型运行器授权"
  );
  byokAccountActionsInput.addEventListener("change", () => {
    const targetEnabled = byokAccountActionsInput.checked;
    byokAccountActionsInput.checked = !targetEnabled;
    openUserByokAccountActionsDialog(targetEnabled);
  });
  byokAccountActionsToggle.append(
    byokAccountActionsInput,
    byokAccountActionsTrack,
    byokAccountActionsLabel
  );
  byokAccountActionsPanel.append(byokAccountActionsCopy, byokAccountActionsToggle);
  permissionsSection.appendChild(byokAccountActionsPanel);

  const byokAutonomousAgentEnabled = Boolean(user.byok_autonomous_agent_enabled);
  const byokAutonomousAgentPanel = element("section", "admin-feature-panel");
  const byokAutonomousAgentCopy = element("div", "admin-feature-panel-copy");
  byokAutonomousAgentCopy.appendChild(element("h4", "", "无人值守运营 Agent"));
  byokAutonomousAgentCopy.appendChild(
    element(
      "p",
      "",
      "这是独立的最高风险授权。授权后，该用户仍需满足模型运行器、账号动作执行、自治 Agent 三项全局开关，并主动配置个人自治策略，系统才可处理自动回复、定时文字动态或受限关系动作。撤销授权会关闭个人自治设置并取消尚未开始的任务。"
    )
  );
  const byokAutonomousAgentToggle = element("label", "admin-feature-switch");
  const byokAutonomousAgentInput = document.createElement("input");
  byokAutonomousAgentInput.type = "checkbox";
  byokAutonomousAgentInput.checked = byokAutonomousAgentEnabled;
  byokAutonomousAgentInput.disabled =
    !ADMIN_STATE.selectedUserId ||
    ((!byokModelRunnerEnabled || !byokAccountActionsEnabled || !accountActive) &&
      !byokAutonomousAgentEnabled);
  byokAutonomousAgentInput.setAttribute("role", "switch");
  byokAutonomousAgentInput.setAttribute("aria-label", "允许该用户使用无人值守运营 Agent");
  const byokAutonomousAgentTrack = element("span", "admin-feature-switch-track");
  byokAutonomousAgentTrack.setAttribute("aria-hidden", "true");
  const byokAutonomousAgentLabel = element(
    "span",
    "admin-feature-switch-label",
    byokAutonomousAgentEnabled
      ? "已授权"
      : !accountActive
        ? "用户已停用"
        : byokModelRunnerEnabled && byokAccountActionsEnabled
          ? "未授权"
          : "等待前置授权"
  );
  byokAutonomousAgentInput.addEventListener("change", () => {
    const targetEnabled = byokAutonomousAgentInput.checked;
    byokAutonomousAgentInput.checked = !targetEnabled;
    openUserByokAutonomousAgentDialog(targetEnabled);
  });
  byokAutonomousAgentToggle.append(
    byokAutonomousAgentInput,
    byokAutonomousAgentTrack,
    byokAutonomousAgentLabel
  );
  byokAutonomousAgentPanel.append(
    byokAutonomousAgentCopy,
    byokAutonomousAgentToggle
  );
  permissionsSection.appendChild(byokAutonomousAgentPanel);
  container.appendChild(permissionsSection);
  const currentStatus = user.status || (user.disabled_at ? "disabled" : "active");
  const targetStatus = currentStatus === "disabled" ? "active" : "disabled";
  const actionPanel = element("div", "admin-sensitive-panel");
  actionPanel.appendChild(
    element(
      "p",
      "",
      targetStatus === "disabled"
        ? "停用后会立即撤销该用户的本站会话并暂停后台同步，同时关闭个人模型、账号执行与无人值守设置，并取消相关未开始任务。"
        : "重新启用后，用户可以再次登录，后台同步也会恢复。"
    )
  );
  const statusButton = element(
    "button",
    targetStatus === "disabled" ? "admin-button admin-button-danger" : "admin-button admin-button-primary",
    targetStatus === "disabled" ? "停用该用户" : "重新启用该用户"
  );
  statusButton.type = "button";
  statusButton.addEventListener("click", () => openUserStatusDialog(targetStatus));
  actionPanel.appendChild(statusButton);
  const accountActionSection = element("section", "admin-detail-section admin-account-action-section");
  accountActionSection.appendChild(element("h4", "", "账号状态操作"));
  accountActionSection.appendChild(actionPanel);
  container.appendChild(accountActionSection);
  $("admin-user-detail-pagination").replaceChildren();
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
  setTimeout(() => $("admin-user-status-reason").focus(), 0);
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
  setTimeout(() => $("admin-match-pool-online-list-reason").focus(), 0);
}

function openNearbyCustomCityDialog(enabled) {
  if (!ADMIN_STATE.selectedUserId) return;
  ADMIN_STATE.pendingNearbyCustomCity = {
    userId: ADMIN_STATE.selectedUserId,
    enabled: Boolean(enabled),
  };
  clearInputValues($("admin-nearby-custom-city-form"));
  $("admin-nearby-custom-city-title").textContent = enabled
    ? "授权自定义城市筛选"
    : "撤销自定义城市筛选授权";
  $("admin-nearby-custom-city-description").textContent = enabled
    ? "授权后，该用户可以在附近的人中输入其他城市；在线列表和默认城市定位逻辑不受影响。"
    : "撤销后，附近的人将恢复使用资料城市；资料没有城市时申请浏览器定位。";
  $("admin-nearby-custom-city-submit").textContent = enabled ? "确认授权" : "确认撤销授权";
  const dialog = $("admin-nearby-custom-city-dialog");
  showUserActionDialog(dialog);
  setTimeout(() => $("admin-nearby-custom-city-reason").focus(), 0);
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
  setTimeout(() => $("admin-byok-model-runner-global-reason").focus(), 0);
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
  setTimeout(() => $("admin-user-byok-model-runner-reason").focus(), 0);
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
  setTimeout(() => $("admin-byok-account-actions-global-reason").focus(), 0);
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
  setTimeout(() => $("admin-user-byok-account-actions-reason").focus(), 0);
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
  setTimeout(() => $("admin-byok-autonomous-agent-global-reason").focus(), 0);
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
  setTimeout(() => $("admin-user-byok-autonomous-agent-reason").focus(), 0);
}

async function selectUserTab(tab) {
  if (!ADMIN_STATE.selectedUserId) return;
  const allowed = ["profile", "messages", "media", "relationships", "activities", "agent", "raw", "credentials"];
  if (!allowed.includes(tab)) return;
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
  copy.appendChild(element("h3", "", title));
  if (description) copy.appendChild(element("p", "", description));
  toolbar.appendChild(copy);
  const region = element("div", "admin-table-region");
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

async function loadUserConversations(page = 1) {
  const requestedPage = Math.max(1, Number(page) || 1);
  ADMIN_STATE.selectedConversation = null;
  ADMIN_STATE.conversationListPage = requestedPage;
  ADMIN_STATE.detailPage = requestedPage;
  const requestState = beginUserDetailRequest("messages");
  if (!requestState.userId) return;
  const container = $("admin-user-detail-content");
  renderLoading(container, "正在加载聊天会话");
  $("admin-user-detail-pagination").replaceChildren();
  try {
    const data = await adminApi(
      `${ADMIN_ENDPOINTS.userConversations(requestState.userId)}${queryString({
        page: requestedPage,
        limit: ADMIN_DETAIL_LIMIT,
      })}`
    );
    if (!isCurrentUserDetailRequest(requestState)) return;
    const rows = extractItems(data);
    const shell = detailTableShell(container, "会话列表", "选择会话后可继续查看已归档消息。" );
    renderTable(
      shell.region,
      [
        { label: "会话名称", render: (row) => row.title || row.peer_name || "未命名会话" },
        { label: "对方用户编号", render: (row) => row.peer_upstream_uid || row.peer_uid || "未提供" },
        { label: "未读数量", render: (row) => formatNumber(row.unread_count || 0) },
        { label: "最近消息时间", render: (row) => formatDate(row.last_message_at) },
        {
          label: "操作",
          render: (row) => {
            const button = element("button", "admin-button admin-button-primary admin-button-small", "查看消息");
            button.type = "button";
            const conversationId = row.id || row.conversation_id || row.upstream_conversation_id;
            button.disabled = !conversationId;
            button.addEventListener("click", () => void loadConversationMessages(row, 1));
            return button;
          },
        },
      ],
      rows,
      "该用户暂无聊天会话"
    );
    const meta = paginationMeta(data, requestedPage, ADMIN_DETAIL_LIMIT, rows.length);
    renderPagination($("admin-user-detail-pagination"), meta, (nextPage) => void loadUserConversations(nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(container, error);
  }
}

async function loadConversationMessages(conversation, page = 1) {
  ADMIN_STATE.selectedConversation = conversation;
  const requestedPage = Math.max(1, Number(page) || 1);
  ADMIN_STATE.detailPage = requestedPage;
  const requestState = beginUserDetailRequest("messages");
  if (!requestState.userId) return;
  const container = $("admin-user-detail-content");
  renderLoading(container, "正在加载聊天消息");
  $("admin-user-detail-pagination").replaceChildren();
  const conversationId = conversation.id || conversation.conversation_id || conversation.upstream_conversation_id;
  try {
    const data = await adminApi(
      `${ADMIN_ENDPOINTS.userMessages(requestState.userId)}${queryString({
        conversation_id: conversationId,
        page: requestedPage,
        limit: ADMIN_DETAIL_LIMIT,
      })}`
    );
    if (!isCurrentUserDetailRequest(requestState)) return;
    const rows = extractItems(data);
    replaceLoaded(container);
    const toolbar = element("div", "admin-panel-heading");
    const title = element("div");
    title.append(
      element("h3", "", conversation.title || conversation.peer_name || "聊天消息"),
      element("p", "admin-record-meta", `对方用户编号 ${conversation.peer_upstream_uid || conversation.peer_uid || "未提供"}`)
    );
    const back = element("button", "admin-button admin-button-secondary", "返回会话列表");
    back.type = "button";
    back.addEventListener("click", () => void loadUserConversations(ADMIN_STATE.conversationListPage));
    toolbar.append(title, back);
    container.appendChild(toolbar);
    const tableRegion = element("div", "admin-table-region");
    container.appendChild(tableRegion);
    renderTable(
      tableRegion,
      [
        { label: "时间", render: (row) => formatDate(row.occurred_at || row.sent_at || row.created_at) },
        { label: "方向", render: (row) => formatStatus(row.direction) },
        { label: "类型", render: (row) => row.message_type || row.kind || "text" },
        { label: "消息正文", render: (row) => row.body || row.text || (row.revoked ? "消息已撤回" : "无文字内容") },
        { label: "状态", render: (row) => statusBadge(row.status || (row.revoked ? "revoked" : "archived")) },
      ],
      rows,
      "该会话暂无已归档消息"
    );
    const meta = paginationMeta(data, requestedPage, ADMIN_DETAIL_LIMIT, rows.length);
    renderPagination($("admin-user-detail-pagination"), meta, (nextPage) => void loadConversationMessages(conversation, nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(container, error);
  }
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
    const shell = detailTableShell(container, "媒体资源", "按归档状态筛选文件，并在弹框内预览可访问的媒体。" );
    const stateSelect = optionSelect(
      [
        ["all", "全部状态"],
        ["available", "可访问"],
        ["pending", "等待处理"],
        ["uploading", "上传中"],
        ["failed", "处理失败"],
        ["delete_failed", "删除失败"],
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
        { label: "文件名", render: (row) => row.original_filename || row.filename || "未提供" },
        {
          label: "所属会话",
          render: (row) => {
            const peerUid = String(firstValue(row, ["conversation_peer_upstream_uid", "peer_upstream_uid"], "")).trim();
            const conversationId = String(firstValue(row, ["upstream_conversation_id", "conversation_id"], "")).trim();
            return primaryCell(
              mediaConversationName(row),
              peerUid ? `对方用户编号 ${peerUid}` : conversationId ? `会话编号 ${conversationId}` : ""
            );
          },
        },
        { label: "类型", render: (row) => row.kind || row.content_type || "未提供" },
        { label: "大小", render: (row) => formatBytes(row.size_bytes || row.size || 0) },
        { label: "状态", render: (row) => statusBadge(row.status) },
        { label: "保存截止时间", render: (row) => formatDate(row.retention_expires_at) },
        {
          label: "操作",
          render: (row) => {
            const button = element("button", "admin-button admin-button-primary admin-button-small", "查看媒体");
            button.type = "button";
            button.disabled = !row.id || row.download_available !== true;
            button.addEventListener("click", () => void accessMedia(row, button));
            return button;
          },
        },
      ],
      rows,
      "该用户暂无已归档媒体"
    );
    const meta = paginationMeta(data, requestedPage, ADMIN_DETAIL_LIMIT, rows.length);
    renderPagination($("admin-user-detail-pagination"), meta, (nextPage) => void loadUserMedia(nextPage));
    markPageUpdated();
    return true;
  } catch (error) {
    if (isCurrentUserDetailRequest(requestState)) renderError(container, error);
  }
}

async function accessMedia(media, button) {
  const requestState = captureUserDetailRequest("media");
  if (!requestState.userId) return;
  await withPending(button, async () => {
    let data;
    try {
      data = await adminApi(ADMIN_ENDPOINTS.userMediaAccess(requestState.userId, media.id), {
        method: "POST",
        body: "{}",
      });
    } catch (error) {
      if (!isCurrentUserDetailRequest(requestState)) return;
      throw error;
    }
    if (!isCurrentUserDetailRequest(requestState)) return;
    const url = safeHttpUrl(firstValue(data, ["url", "access_url", "signed_url", "view_url"], firstValue(data?.data, ["url", "access_url", "signed_url"], "")));
    if (!url) throw new AdminApiError("服务未返回可用的临时访问地址");
    const returnedMedia = data?.media || data?.data?.media || {};
    openMediaDialog(
      { ...media, ...(returnedMedia && typeof returnedMedia === "object" ? returnedMedia : {}) },
      url,
      firstValue(data, ["expires_in"], firstValue(data?.data, ["expires_in"], 0))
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
    const shell = detailTableShell(container, "关系数据", "可按关系类型和状态精确筛选当前用户的社交关系。" );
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
    const shell = detailTableShell(container, "活动记录", "按事件类型筛选用户活动，并展开查看结构化详情。" );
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
          render: (row) => {
            const details = document.createElement("details");
            details.appendChild(element("summary", "", "查看详细信息"));
            const pre = element("pre", "admin-data-block");
            pre.textContent = safeJson(row.details || row.metadata || {});
            details.appendChild(pre);
            return details;
          },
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
    const shell = detailTableShell(
      container,
      "AI 助手记录",
      "模型运行、账号动作与无人值守任务均为只读审计视图，不包含提示词、密钥或输出正文。"
    );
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
    const shell = detailTableShell(container, "原始响应索引", "响应正文受敏感访问保护，索引仅显示接口、状态和保留时间。" );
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
  return ADMIN_STATE.unlockUntil > Date.now() && Boolean(ADMIN_STATE.unlockReason);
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
        : "查看明文账号、手机号、密码和上游凭据前，必须重新验证管理员密码、身份验证器并填写理由。"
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
      body: JSON.stringify({ reason: ADMIN_STATE.unlockReason }),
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
  wrapper.append(element("strong", "", auditActionLabel(raw)));
  if (raw) wrapper.appendChild(element("span", "", raw));
  return wrapper;
}

function auditActorLabel(value) {
  const labels = { admin: "管理员", system: "系统任务", user: "用户" };
  return labels[String(value || "").toLowerCase()] || textOrDash(value);
}

async function loadAudits(page = ADMIN_STATE.auditPage) {
  ADMIN_STATE.auditPage = Math.max(1, Number(page) || 1);
  const container = $("admin-audit-table");
  renderLoading(container);
  $("admin-audit-pagination").replaceChildren();
  const requestState = beginAdminListRequest("audits");
  const form = new FormData($("admin-audit-filter-form"));
  const action = String(form.get("action") || "").trim();
  const targetUserId = String(form.get("target_user_id") || "").trim();
  const actorType = String(form.get("actor_type") || "").trim();
  const summary = $("admin-audit-summary");
  summary.textContent = "正在统计审计结果";
  try {
    const data = await adminApi(
      `${ADMIN_ENDPOINTS.audits}${queryString({
        page: ADMIN_STATE.auditPage,
        limit: ADMIN_PAGE_LIMIT,
        action,
        target_user_id: targetUserId,
        actor_type: actorType,
      })}`
    );
    if (!isCurrentAdminListRequest(requestState)) return;
    const rows = extractItems(data);
    renderTable(
      container,
      [
        { label: "时间", render: (row) => formatDate(row.created_at) },
        {
          label: "操作者",
          render: (row) => primaryCell(row.admin_username || row.username || row.admin_user_id || auditActorLabel(row.actor_type), `类型 ${auditActorLabel(row.actor_type)}`),
        },
        { label: "操作", render: (row) => auditActionCell(row.action) },
        { label: "目标用户", render: (row) => row.target_display_name || row.target_user_id || "无" },
        { label: "资源", render: (row) => primaryCell(row.resource_type || "无", row.resource_id ? `编号 ${row.resource_id}` : "") },
        { label: "理由", render: (row) => row.reason || "未填写" },
        {
          label: "详细信息",
          render: (row) => {
            const details = document.createElement("details");
            details.appendChild(element("summary", "", "查看详细信息"));
            const payload = row.details || {};
            details.addEventListener("toggle", () => {
              if (details.open && !details.querySelector("pre")) {
                details.appendChild(element("pre", "admin-data-block", safeJson(payload)));
              }
            });
            return details;
          },
        },
      ],
      rows,
      "没有符合条件的审计日志"
    );
    const meta = paginationMeta(data, ADMIN_STATE.auditPage, ADMIN_PAGE_LIMIT, rows.length);
    const filters = [action ? `操作 ${action}` : "", targetUserId ? `目标用户 ${targetUserId}` : "", actorType ? `操作者 ${auditActorLabel(actorType)}` : ""]
      .filter(Boolean)
      .join("，");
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
      "p",
      "",
      enabled
        ? "身份验证器已启用。重新绑定前需要当前验证码，重新绑定过程中请不要关闭页面。"
        : "身份验证器尚未启用。未绑定时不能解锁和查看用户明文登录凭据或原始响应内容。"
    )
  );
  target.appendChild(statusBadge(enabled ? "enabled" : "inactive"));
}

function securityCard(label, value, description) {
  const card = element("article", "admin-security-card");
  card.append(
    element("span", "", label),
    element("strong", "", value),
    element("small", "", description)
  );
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
      totpEnabled ? "敏感访问可通过密码与动态验证码临时解锁" : "未绑定时无法查看明文凭据和原始响应正文"
    ),
    securityCard(
      "敏感访问",
      unlocked ? "临时解锁" : "已锁定",
      unlocked ? `最晚于 ${formatDate(ADMIN_STATE.unlockUntil)} 自动锁定` : "默认锁定，解锁状态不会跨页面隐藏保留"
    ),
    securityCard(
      "管理员账号",
      ADMIN_STATE.me?.username || "管理员",
      passwordChanged ? `密码更新于 ${formatDate(passwordChanged)}` : lastLogin ? `最近登录 ${formatDate(lastLogin)}` : "会话已通过服务端验证"
    )
  );
}

function renderByokModelRunnerControl() {
  const target = $("admin-byok-model-runner-control");
  if (!target) return;
  target.replaceChildren();
  const feature = ADMIN_STATE.byokModelRunnerControl;
  if (!feature || typeof feature !== "object") {
    renderLoading(target, "正在读取模型运行器状态");
    return;
  }

  const enabled = feature.enabled === true;
  const allowlistBlocked = Boolean(
    !enabled &&
      feature.production_allowlist_required === true &&
      feature.allowed_hosts_configured !== true
  );
  const featurePanel = element("section", "admin-feature-panel");
  const featureCopy = element("div", "admin-feature-panel-copy");
  featureCopy.appendChild(element("h4", "", "全局访问状态"));
  featureCopy.appendChild(
    element(
      "p",
      "",
      enabled
        ? "全局功能已开启。只有在用户详情中获得单独授权的用户才能查看并使用模型运行器。"
        : allowlistBlocked
          ? "全局功能已关闭。正式环境尚未配置模型服务域名白名单，完成服务端配置后才能开启。"
          : "全局功能已关闭。逐用户授权会保留，但用户不能查看或使用模型运行器。"
    )
  );
  const featureToggle = element("label", "admin-feature-switch");
  const featureInput = document.createElement("input");
  featureInput.type = "checkbox";
  featureInput.checked = enabled;
  featureInput.disabled = allowlistBlocked;
  featureInput.setAttribute("role", "switch");
  featureInput.setAttribute("aria-label", "控制 BYOK 模型运行器全局开关");
  if (allowlistBlocked) {
    featureInput.setAttribute("aria-describedby", "admin-byok-model-runner-allowlist-note");
  }
  const featureTrack = element("span", "admin-feature-switch-track");
  featureTrack.setAttribute("aria-hidden", "true");
  const featureLabel = element(
    "span",
    "admin-feature-switch-label",
    allowlistBlocked ? "等待白名单" : enabled ? "已开启" : "已关闭"
  );
  featureInput.addEventListener("change", () => {
    const targetEnabled = featureInput.checked;
    featureInput.checked = !targetEnabled;
    openByokModelRunnerGlobalDialog(targetEnabled);
  });
  featureToggle.append(featureInput, featureTrack, featureLabel);
  featurePanel.append(featureCopy, featureToggle);
  target.appendChild(featurePanel);

  if (allowlistBlocked) {
    const note = element(
      "p",
      "admin-field-note",
      "请先通过服务端配置正式环境允许访问的模型服务域名。管理端不会接收或显示域名白名单明文。"
    );
    note.id = "admin-byok-model-runner-allowlist-note";
    target.appendChild(note);
  }

  const metrics = element("div", "admin-data-metric-grid");
  metrics.append(
    dataMetric("逐用户授权", formatNumber(Number(feature.authorized_users) || 0)),
    dataMetric("用户已启用", formatNumber(Number(feature.user_enabled_runners) || 0)),
    dataMetric("已配置连接", formatNumber(Number(feature.configured_connections) || 0)),
    dataMetric(
      "域名白名单",
      feature.allowed_hosts_configured
        ? `${formatNumber(Number(feature.allowed_host_count) || 0)} 个域名`
        : "未配置"
    ),
    dataMetric("最近修改", feature.updated_at ? formatDate(feature.updated_at) : "尚未修改")
  );
  target.appendChild(metrics);
}

async function loadByokModelRunnerControl({ showLoading = true } = {}) {
  const target = $("admin-byok-model-runner-control");
  const requestState = beginAdminListRequest("byokModelRunner");
  if (showLoading && target) renderLoading(target, "正在读取模型运行器状态");
  try {
    const data = await adminApi(ADMIN_ENDPOINTS.byokModelRunner);
    if (!isCurrentAdminListRequest(requestState) || ADMIN_STATE.currentView !== "security") return;
    ADMIN_STATE.byokModelRunnerControl =
      data.feature || data.data?.feature || data.data || data;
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
  if (!target) return;
  target.replaceChildren();
  const feature = ADMIN_STATE.byokAccountActionsControl;
  if (!feature || typeof feature !== "object") {
    renderLoading(target, "正在读取账号动作执行状态");
    return;
  }

  const enabled = feature.enabled === true;
  const modelRunnerEnabled = feature.model_runner_enabled === true;
  const prerequisiteBlocked = !enabled && !modelRunnerEnabled;
  const featurePanel = element("section", "admin-feature-panel");
  const featureCopy = element("div", "admin-feature-panel-copy");
  featureCopy.appendChild(element("h4", "", "全局执行状态"));
  featureCopy.appendChild(
    element(
      "p",
      "",
      enabled
        ? "全局账号动作执行已开启。用户仍需获得两项逐用户授权，并在个人页面开启执行设置；服务端会在每次动作前重新检查全部门禁。"
        : prerequisiteBlocked
          ? "全局账号动作执行已关闭。请先开启 BYOK 模型运行器全局功能，才能开启动作执行。"
          : "全局账号动作执行已关闭。新的执行请求会被拒绝，逐用户执行授权记录会保留。"
    )
  );
  const featureToggle = element("label", "admin-feature-switch");
  const featureInput = document.createElement("input");
  featureInput.type = "checkbox";
  featureInput.checked = enabled;
  featureInput.disabled = prerequisiteBlocked;
  featureInput.setAttribute("role", "switch");
  featureInput.setAttribute("aria-label", "控制模型账号动作执行全局开关");
  if (prerequisiteBlocked) {
    featureInput.setAttribute("aria-describedby", "admin-byok-account-actions-prerequisite-note");
  }
  const featureTrack = element("span", "admin-feature-switch-track");
  featureTrack.setAttribute("aria-hidden", "true");
  const featureLabel = element(
    "span",
    "admin-feature-switch-label",
    prerequisiteBlocked ? "等待模型运行器" : enabled ? "已开启" : "已关闭"
  );
  featureInput.addEventListener("change", () => {
    const targetEnabled = featureInput.checked;
    featureInput.checked = !targetEnabled;
    openByokAccountActionsGlobalDialog(targetEnabled);
  });
  featureToggle.append(featureInput, featureTrack, featureLabel);
  featurePanel.append(featureCopy, featureToggle);
  target.appendChild(featurePanel);

  if (prerequisiteBlocked) {
    const note = element(
      "p",
      "admin-field-note",
      "账号动作执行是模型运行器的附加高风险能力，不能在模型运行器全局关闭时单独开启。"
    );
    note.id = "admin-byok-account-actions-prerequisite-note";
    target.appendChild(note);
  }

  const metrics = element("div", "admin-data-metric-grid");
  metrics.append(
    dataMetric("逐用户执行授权", formatNumber(Number(feature.authorized_users) || 0)),
    dataMetric("用户已启用执行", formatNumber(Number(feature.user_enabled_executors) || 0)),
    dataMetric("依赖的模型运行器", modelRunnerEnabled ? "已开启" : "已关闭"),
    dataMetric("最近修改", feature.updated_at ? formatDate(feature.updated_at) : "尚未修改")
  );
  target.appendChild(metrics);
}

async function loadByokAccountActionsControl({ showLoading = true } = {}) {
  const target = $("admin-byok-account-actions-control");
  const requestState = beginAdminListRequest("byokAccountActions");
  if (showLoading && target) renderLoading(target, "正在读取账号动作执行状态");
  try {
    const data = await adminApi(ADMIN_ENDPOINTS.byokAccountActions);
    if (!isCurrentAdminListRequest(requestState) || ADMIN_STATE.currentView !== "security") return;
    ADMIN_STATE.byokAccountActionsControl =
      data.feature || data.data?.feature || data.data || data;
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
  if (!target) return;
  target.replaceChildren();
  const feature = ADMIN_STATE.byokAutonomousAgentControl;
  if (!feature || typeof feature !== "object") {
    renderLoading(target, "正在读取无人值守运营 Agent 状态");
    return;
  }

  const enabled = feature.enabled === true;
  const backgroundEnabled = feature.background_enabled === true;
  const modelRunnerEnabled = feature.model_runner_enabled === true;
  const accountActionsEnabled = feature.account_actions_enabled === true;
  const prerequisiteBlocked =
    !enabled && (!modelRunnerEnabled || !accountActionsEnabled);
  const featurePanel = element("section", "admin-feature-panel");
  const featureCopy = element("div", "admin-feature-panel-copy");
  featureCopy.appendChild(element("h4", "", "全局自治状态"));
  featureCopy.appendChild(
    element(
      "p",
      "",
      enabled
        ? backgroundEnabled
          ? "全局无人值守能力已开启，部署端后台调度也已启用。用户仍需获得三项逐用户授权并主动配置个人自治策略；任务在每次模型生成和派发前都会重新检查门禁。"
          : "全局无人值守能力已开启，但部署端后台调度尚未启用。用户可以保存策略，系统不会扫描或执行新的无人值守任务。"
        : prerequisiteBlocked
          ? "全局无人值守能力已关闭。请先开启 BYOK 模型运行器和模型账号动作执行，才能开启本功能。"
          : "全局无人值守能力已关闭。新的自治任务会被拒绝，逐用户授权记录会保留。"
    )
  );
  const featureToggle = element("label", "admin-feature-switch");
  const featureInput = document.createElement("input");
  featureInput.type = "checkbox";
  featureInput.checked = enabled;
  featureInput.disabled = prerequisiteBlocked;
  featureInput.setAttribute("role", "switch");
  featureInput.setAttribute("aria-label", "控制无人值守运营 Agent 全局开关");
  if (prerequisiteBlocked) {
    featureInput.setAttribute(
      "aria-describedby",
      "admin-byok-autonomous-agent-prerequisite-note"
    );
  }
  const featureTrack = element("span", "admin-feature-switch-track");
  featureTrack.setAttribute("aria-hidden", "true");
  const featureLabel = element(
    "span",
    "admin-feature-switch-label",
    prerequisiteBlocked ? "等待前置能力" : enabled ? "已开启" : "已关闭"
  );
  featureInput.addEventListener("change", () => {
    const targetEnabled = featureInput.checked;
    featureInput.checked = !targetEnabled;
    openByokAutonomousAgentGlobalDialog(targetEnabled);
  });
  featureToggle.append(featureInput, featureTrack, featureLabel);
  featurePanel.append(featureCopy, featureToggle);
  target.appendChild(featurePanel);

  if (prerequisiteBlocked) {
    const note = element(
      "p",
      "admin-field-note",
      "无人值守运营 Agent 会产生持续外部副作用，必须建立在模型运行器和固定账号动作两层门禁之上。"
    );
    note.id = "admin-byok-autonomous-agent-prerequisite-note";
    target.appendChild(note);
  }

  if (enabled && !backgroundEnabled) {
    target.appendChild(
      element(
        "p",
        "admin-field-note",
        "需要在部署配置中显式开启 AI_AGENT_BACKGROUND_ENABLED，并重新加载 Scheduler 与 Agent Worker，后台任务才会实际运行。"
      )
    );
  }

  const metrics = element("div", "admin-data-metric-grid");
  metrics.append(
    dataMetric("逐用户自治授权", formatNumber(Number(feature.authorized_users) || 0)),
    dataMetric("用户已启用自治", formatNumber(Number(feature.user_enabled_agents) || 0)),
    dataMetric("模型运行器", modelRunnerEnabled ? "已开启" : "已关闭"),
    dataMetric("账号动作执行", accountActionsEnabled ? "已开启" : "已关闭"),
    dataMetric("部署端后台调度", backgroundEnabled ? "已启用" : "未启用"),
    dataMetric("最近修改", feature.updated_at ? formatDate(feature.updated_at) : "尚未修改")
  );
  target.appendChild(metrics);
}

async function loadByokAutonomousAgentControl({ showLoading = true } = {}) {
  const target = $("admin-byok-autonomous-agent-control");
  const requestState = beginAdminListRequest("byokAutonomousAgent");
  if (showLoading && target) renderLoading(target, "正在读取无人值守运营 Agent 状态");
  try {
    const data = await adminApi(ADMIN_ENDPOINTS.byokAutonomousAgent);
    if (!isCurrentAdminListRequest(requestState) || ADMIN_STATE.currentView !== "security") return;
    ADMIN_STATE.byokAutonomousAgentControl =
      data.feature || data.data?.feature || data.data || data;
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
  ADMIN_STATE.viewGeneration += 1;
  ADMIN_STATE.needsRefresh = false;
  updateViewContext(nextView);
  $("admin-page-updated").textContent = "正在更新数据";
  if (updateHash) setViewHash(nextView, { replace: replaceHash });
  closeCompactNavigation({ restoreFocus: false });
  if (nextView !== "users") invalidateUserDetailRequests();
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

async function logoutAdmin(message = "") {
  try {
    await adminApi(ADMIN_ENDPOINTS.logout, { method: "POST", body: "{}", authOptional: true, timeout: 7000 });
  } catch {
    /* Local cleanup must continue even if the server cannot confirm logout. */
  }
  resetAdminState();
  showLogin(message);
}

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

document.querySelector(".admin-skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  const target = ADMIN_STATE.authenticated ? $("admin-content") : $("admin-username");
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

$("admin-global-search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const query = $("admin-global-search").value.trim();
  $("admin-user-query").value = query;
  $("admin-user-status").value = "";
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
  if (button) void activateView(button.dataset.adminView);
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
    const data = await adminApi(ADMIN_ENDPOINTS.invites, {
      method: "POST",
      body: JSON.stringify({ label, max_uses: maxUses, expires_at: expiresAt }),
    });
    const rawCode = String(firstValue(data, ["raw_code", "code", "invite_code"], firstValue(data?.data, ["raw_code", "code", "invite_code"], "")));
    if (!rawCode) throw new AdminApiError("邀请码已创建，但服务未返回一次性原码，请检查服务端日志");
    ADMIN_STATE.oneTimeInvite = rawCode;
    $("admin-created-invite-code").value = rawCode;
    const dialog = $("admin-invite-result-dialog");
    if (!dialog.open) dialog.showModal();
    $("admin-invite-create-form").reset();
    $("admin-invite-max-uses").value = "1";
    await loadInvites(1);
  });
});

$("admin-invite-filter-form").addEventListener("submit", (event) => {
  event.preventDefault();
  void loadInvites(1);
});

$("admin-invite-filter-reset").addEventListener("click", () => {
  $("admin-invite-filter-form").reset();
  void loadInvites(1);
});

$("admin-copy-invite").addEventListener("click", (event) => {
  const button = event.currentTarget;
  void withPending(button, () => copyText(ADMIN_STATE.oneTimeInvite, "邀请码已复制，请立即安全保存", button.form));
});

$("admin-invite-result-dialog").addEventListener("close", clearOneTimeInvite);
$("admin-invite-result-dialog").addEventListener("cancel", () => setTimeout(clearOneTimeInvite, 0));

$("admin-invite-policy-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-invite-policy-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingInvitePolicy;
    const reason = $("admin-invite-policy-reason").value.trim();
    if (!pending || typeof pending.inviteRequired !== "boolean") {
      throw new AdminApiError("邀请码准入策略操作已经失效，请重新打开确认窗口");
    }
    if (reason.length < 3) {
      throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    }
    const data = await adminApi(ADMIN_ENDPOINTS.invitePolicy, {
      method: "POST",
      body: JSON.stringify({ invite_required: pending.inviteRequired, reason }),
    });
    const updatedPolicy = data.policy || data.data?.policy || data.data || {};
    closeInvitePolicyDialog();
    ADMIN_STATE.invitePolicyControl = {
      ...(ADMIN_STATE.invitePolicyControl || {}),
      ...updatedPolicy,
      invite_required:
        typeof updatedPolicy.invite_required === "boolean"
          ? updatedPolicy.invite_required
          : pending.inviteRequired,
    };
    renderInvitePolicyControl();
    toast(
      pending.inviteRequired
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
  $("admin-global-search").value = $("admin-user-query").value.trim();
  closeUserDetail();
  void loadUsers(1);
});

$("admin-user-filter-reset").addEventListener("click", () => {
  $("admin-user-filter-form").reset();
  $("admin-global-search").value = "";
  closeUserDetail();
  void loadUsers(1);
});

$("admin-user-detail-close").addEventListener("click", () => {
  const refreshList = ADMIN_STATE.needsRefresh;
  closeUserDetail({ restoreFocus: !refreshList });
  if (refreshList) {
    ADMIN_STATE.needsRefresh = false;
    void loadUsers(ADMIN_STATE.userPage);
  }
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
    const requestState = captureUserDetailRequest("profile");
    const reason = $("admin-user-status-reason").value.trim();
    if (!pending?.userId || !["active", "disabled"].includes(pending.status)) {
      throw new AdminApiError("用户状态操作已经失效，请重新打开用户详情");
    }
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.userStatus(pending.userId), {
      method: "POST",
      body: JSON.stringify({ status: pending.status, reason }),
    });
    const updated = data.user || data.data?.user || data.data || {};
    const revokedSessions = Number(data.revoked_sessions || data.data?.revoked_sessions || 0);
    closeUserStatusDialog();
    if (isCurrentUserDetailRequest(requestState) && requestState.userId === pending.userId) {
      ADMIN_STATE.selectedUser = { ...(ADMIN_STATE.selectedUser || {}), ...updated };
      renderUserDetailHeader();
      renderUserProfile();
    }
    ADMIN_STATE.needsRefresh = true;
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
    const requestState = captureUserDetailRequest("profile");
    const quotaMib = Number($("admin-user-media-quota-mib").value);
    const reason = $("admin-user-media-quota-reason").value.trim();
    if (!pending?.userId) {
      throw new AdminApiError("媒体额度操作已经失效，请重新打开用户详情");
    }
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
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.userMediaQuota(pending.userId), {
      method: "POST",
      body: JSON.stringify({ quota_bytes: quotaBytes, reason }),
    });
    const updated = data.user || data.data?.user || data.data || {};
    closeUserMediaQuotaDialog();
    if (isCurrentUserDetailRequest(requestState) && requestState.userId === pending.userId) {
      ADMIN_STATE.selectedUser = { ...(ADMIN_STATE.selectedUser || {}), ...updated };
      renderUserProfile();
    }
    ADMIN_STATE.needsRefresh = true;
    toast(`用户媒体额度已调整为 ${formatBytes(updated.media_quota_bytes || quotaBytes)}`, "success", 4200);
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
    const reason = $("admin-user-login-reason").value.trim();
    if (!phone) throw new AdminInputError("请输入手机号", $("admin-user-login-phone"));
    if (phone.length < 6) throw new AdminInputError("请输入完整手机号", $("admin-user-login-phone"));
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.userLogin, {
      method: "POST",
      body: JSON.stringify({ phone, reason }),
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
    const requestState = captureUserDetailRequest("profile");
    const reason = $("admin-match-pool-online-list-reason").value.trim();
    if (!pending?.userId || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("非匹配主动私信授权操作已经失效，请重新打开用户详情");
    }
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.userMatchPoolOnlineList(pending.userId), {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled, reason }),
    });
    const updated = data.user || data.data?.user || data.data || {};
    closeMatchPoolOnlineListDialog();
    if (isCurrentUserDetailRequest(requestState) && requestState.userId === pending.userId) {
      ADMIN_STATE.selectedUser = { ...(ADMIN_STATE.selectedUser || {}), ...updated };
      renderUserProfile();
    }
    ADMIN_STATE.needsRefresh = true;
    toast(pending.enabled ? "已授权非匹配主动私信" : "已撤销非匹配主动私信授权", "success", 4200);
  });
});

$("admin-match-pool-online-list-cancel").addEventListener("click", closeMatchPoolOnlineListDialog);
$("admin-match-pool-online-list-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeMatchPoolOnlineListDialog();
});

$("admin-nearby-custom-city-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-nearby-custom-city-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingNearbyCustomCity;
    const requestState = captureUserDetailRequest("profile");
    const reason = $("admin-nearby-custom-city-reason").value.trim();
    if (!pending?.userId || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("自定义城市筛选授权操作已经失效，请重新打开用户详情");
    }
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.userNearbyCustomCity(pending.userId), {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled, reason }),
    });
    const updated = data.user || data.data?.user || data.data || {};
    closeNearbyCustomCityDialog();
    if (isCurrentUserDetailRequest(requestState) && requestState.userId === pending.userId) {
      ADMIN_STATE.selectedUser = { ...(ADMIN_STATE.selectedUser || {}), ...updated };
      renderUserProfile();
    }
    ADMIN_STATE.needsRefresh = true;
    toast(pending.enabled ? "已授权自定义城市筛选" : "已撤销自定义城市筛选授权", "success", 4200);
  });
});

$("admin-nearby-custom-city-cancel").addEventListener("click", closeNearbyCustomCityDialog);
$("admin-nearby-custom-city-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeNearbyCustomCityDialog();
});

$("admin-byok-model-runner-global-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = $("admin-byok-model-runner-global-submit");
  void withPending(button, async () => {
    const pending = ADMIN_STATE.pendingByokModelRunnerGlobal;
    const reason = $("admin-byok-model-runner-global-reason").value.trim();
    if (!pending || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("BYOK 模型运行器全局开关操作已经失效，请重新打开确认窗口");
    }
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.byokModelRunner, {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled, reason }),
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
    const reason = $("admin-byok-account-actions-global-reason").value.trim();
    if (!pending || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("模型账号动作执行全局开关操作已经失效，请重新打开确认窗口");
    }
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.byokAccountActions, {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled, reason }),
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
    const reason = $("admin-byok-autonomous-agent-global-reason").value.trim();
    if (!pending || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("无人值守运营 Agent 全局开关操作已经失效，请重新打开确认窗口");
    }
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.byokAutonomousAgent, {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled, reason }),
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
    const requestState = captureUserDetailRequest("profile");
    const reason = $("admin-user-byok-model-runner-reason").value.trim();
    if (!pending?.userId || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("BYOK 模型运行器授权操作已经失效，请重新打开用户详情");
    }
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.userByokModelRunner(pending.userId), {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled, reason }),
    });
    const updated = data.user || data.data?.user || data.data || {};
    const cancelledRuns = Number(data.cancelled_runs || data.data?.cancelled_runs || 0);
    closeUserByokModelRunnerDialog();
    if (isCurrentUserDetailRequest(requestState) && requestState.userId === pending.userId) {
      ADMIN_STATE.selectedUser = { ...(ADMIN_STATE.selectedUser || {}), ...updated };
      renderUserProfile();
    }
    ADMIN_STATE.needsRefresh = true;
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
    const requestState = captureUserDetailRequest("profile");
    const reason = $("admin-user-byok-account-actions-reason").value.trim();
    if (!pending?.userId || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("模型账号动作执行授权操作已经失效，请重新打开用户详情");
    }
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.userByokAccountActions(pending.userId), {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled, reason }),
    });
    const updated = data.user || data.data?.user || data.data || {};
    const cancelledQueuedExecutions = Number(
      data.cancelled_queued_executions || data.data?.cancelled_queued_executions || 0
    );
    closeUserByokAccountActionsDialog();
    if (isCurrentUserDetailRequest(requestState) && requestState.userId === pending.userId) {
      ADMIN_STATE.selectedUser = { ...(ADMIN_STATE.selectedUser || {}), ...updated };
      renderUserProfile();
    }
    ADMIN_STATE.needsRefresh = true;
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
    const requestState = captureUserDetailRequest("profile");
    const reason = $("admin-user-byok-autonomous-agent-reason").value.trim();
    if (!pending?.userId || typeof pending.enabled !== "boolean") {
      throw new AdminApiError("无人值守运营 Agent 授权操作已经失效，请重新打开用户详情");
    }
    if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的操作理由", button.form.elements.reason);
    const data = await adminApi(ADMIN_ENDPOINTS.userByokAutonomousAgent(pending.userId), {
      method: "POST",
      body: JSON.stringify({ enabled: pending.enabled, reason }),
    });
    const updated = data.user || data.data?.user || data.data || {};
    const cancelledTasks = Number(
      data.cancelled_autonomy_tasks || data.data?.cancelled_autonomy_tasks || 0
    );
    closeUserByokAutonomousAgentDialog();
    if (isCurrentUserDetailRequest(requestState) && requestState.userId === pending.userId) {
      ADMIN_STATE.selectedUser = { ...(ADMIN_STATE.selectedUser || {}), ...updated };
      renderUserProfile();
    }
    ADMIN_STATE.needsRefresh = true;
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
  void loadAudits(1);
});

$("admin-audit-filter-reset").addEventListener("click", () => {
  $("admin-audit-filter-form").reset();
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
      const reason = $("admin-unlock-reason").value.trim();
      $("admin-unlock-message").textContent = "";
      if (!password) throw new AdminInputError("请输入管理员密码", $("admin-unlock-password"));
      if (!/^\d{6}$/.test(totpCode)) throw new AdminInputError("请输入六位身份验证器验证码", $("admin-unlock-totp"));
      if (reason.length < 3) throw new AdminInputError("请填写至少三个字符的查看理由", $("admin-unlock-reason"));
      const pendingUserId = ADMIN_STATE.pendingCredentialUserId;
      const pendingRawResponse = ADMIN_STATE.pendingRawResponse;
      const data = await adminApi(ADMIN_ENDPOINTS.credentialUnlock, {
        method: "POST",
        body: JSON.stringify({ password, totp_code: totpCode, reason }),
      });
      const unlockedUntil = firstValue(data, ["unlocked_until", "expires_at"], firstValue(data?.data, ["unlocked_until", "expires_at"], ""));
      setUnlockUntil(unlockedUntil, reason);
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
  if (!ADMIN_STATE.sidebarOpen) return;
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
  if (ADMIN_STATE.authenticated) void activateView(viewFromHash(), { updateHash: false });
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
  ADMIN_STATE.pageHidden = document.hidden;
  try {
    const authenticated = await loadAdminMe({ optional: true });
    if (authenticated) {
      ADMIN_STATE.pageHidden = false;
      showApplication();
      const requestedView = viewFromHash();
      setViewHash(requestedView, { replace: true });
      await activateView(requestedView, { force: true, updateHash: false });
      return;
    }
  } catch (error) {
    $("admin-login-message").textContent = error?.message || "管理服务暂时不可用";
  }
  showLogin($("admin-login-message").textContent);
})();
