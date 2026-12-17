"use strict";

const PRIMARY_NAV = [
  { id: "nearby", name: "身边", desc: "看看此刻谁也在这里" },
  { id: "msg", name: "消息", desc: "和心动的人继续聊聊" },
  {
    id: "match",
    name: "匹配",
    desc: "开启一次新的相遇",
  },
  { id: "moments", name: "动态", desc: "浏览推荐、附近与关注动态" },
  {
    id: "me",
    name: "我的",
    desc: "资料、礼仪与个人服务",
    children: [
      { id: "social", name: "关系中心", desc: "好友、关注、访客与黑名单" },
      { id: "wallet", name: "资产与权益", desc: "余额、提现、礼物背包与会员权益" },
      { id: "tasks", name: "任务与奖励", desc: "完成任务领取奖励" },
      { id: "settings", name: "设置", desc: "聊天列表与使用偏好" },
    ],
  },
];

const MINE_NAV = [
  { id: "me", name: "我的主页" },
  ...(PRIMARY_NAV.find((item) => item.id === "me")?.children || []),
];

const AI_AGENT_NAV = { id: "agent", name: "社交 Agent", desc: "授权后自动发现、匹配和维护聊天" };
const AI_AGENT_EXECUTION_ACTIONS = Object.freeze({
  send_private_message: Object.freeze({ label: "发送私信", needsTarget: true, needsContent: true }),
  publish_text_post: Object.freeze({ label: "发布公开文字动态", needsTarget: false, needsContent: true }),
  follow_user: Object.freeze({ label: "关注用户", needsTarget: true, needsContent: false }),
  unfollow_user: Object.freeze({ label: "取消关注用户", needsTarget: true, needsContent: false }),
  browse_online_users: Object.freeze({ label: "浏览在线用户", needsTarget: false, needsContent: false }),
  request_text_match: Object.freeze({ label: "发起在线匹配", needsTarget: false, needsContent: false }),
  request_friend: Object.freeze({ label: "发送好友申请", needsTarget: true, needsContent: true }),
});
const LAB_NAV = { id: "lab", name: "协议台", desc: "仅限已启用的调试环境" };
const LEGACY_RELATION_ROUTES = { friends: "friends", visitors: "visitors" };
const SOCIAL_TABS = ["friends", "apply", "follows", "fans", "visitors", "black"];
// Keep the voice matching implementation and vendor files for later reuse, but
// do not expose or initialize the feature while this switch is disabled.
const VOICE_MATCH_ENABLED = false;
const MATCH_HUB_TAB_ITEMS = [
  ["match", "匹配"],
  ...(VOICE_MATCH_ENABLED ? [["voice", "语音匹配"]] : []),
  ["bottle", "漂流瓶"],
];
const MATCH_HUB_TABS = MATCH_HUB_TAB_ITEMS.map(([id]) => id);
const RONG_IM_SDK_SRC = "/static/vendor/rong/rong-imlib-5.9.5.js";
const RONG_RTC_SDK_SRC = "/static/vendor/rong/rong-rtc-5.7.2.js";
const RONG_CALL_SDK_SRC = "/static/vendor/rong/rong-call-5.2.10.js";
const RONG_CALL_SUCCESS = 10000;
const SYSTEM_CUSTOMER_SERVICE_UID = "1";
const MESSAGE_SYNC_TICK_MS = 3000;
const MESSAGE_SUMMARY_CHAT_MS = 25 * 1000;
const MESSAGE_SUMMARY_BACKGROUND_MS = 60 * 1000;
const MESSAGE_POLICY_SYNC_MS = 60 * 1000;
const MESSAGE_PEER_SYNC_REALTIME_MS = 90 * 1000;
const MESSAGE_PEER_SYNC_FALLBACK_MS = 12 * 1000;
// The provider history and the browser archive can describe the same message
// with different ids (for example the JD message id vs. the legacy mirror
// id).  A short compatibility window lets us reconcile those projections
// without coalescing two unrelated messages sent much later.
const MESSAGE_COMPATIBILITY_DEDUPE_WINDOW_MS = 15 * 1000;
const MESSAGE_COMPATIBILITY_BUCKET_MS = 5 * 1000;
// JD history can briefly expose the same frame twice with different UUIDs
// (for example while a websocket echo and a database read overlap).  Only
// coalesce a same-provider pair when the server's ordering metadata agrees;
// repeated text sent later remains two distinct messages.
const JD_SAME_SOURCE_DEDUPE_WINDOW_MS = 1000;
const CONVERSATION_REFRESH_MIN_MS = 8 * 1000;
const CONVERSATION_REFRESH_ERROR_MS = 30 * 1000;
const ARCHIVED_CONVERSATION_TTL_MS = 30 * 1000;
const CONVERSATION_PROFILE_TTL_MS = 15 * 60 * 1000;
const CONVERSATION_PROFILE_ERROR_TTL_MS = 60 * 1000;
const AVATAR_FAILURE_COOLDOWN_MS = 5 * 60 * 1000;
const AVATAR_FAILURE_CACHE_LIMIT = 512;
const AVATAR_RETRY_QUERY_PARAM = "__bbw_avatar_retry";
const CONVERSATION_PROFILE_SDK_WAIT_MS = 1200;
const CONVERSATION_PROFILE_REST_BATCH_SIZE = 12;
const CONVERSATION_PROFILE_CACHE_LIMIT = 200;
const CONVERSATION_PROFILE_CACHE_VERSION = 3;
const CONVERSATION_PREVIEW_REFRESH_MS = 10 * 1000;
const CONVERSATION_RECENT_WINDOW_MS = 7 * 24 * 60 * 60 * 1000;
const CONVERSATION_SHOW_ALL_STORAGE_PREFIX = "bbw:im:show-all-conversations:";
const CONVERSATION_SWIPE_THRESHOLD_PX = 42;
const CONVERSATION_SWIPE_LOCK_PX = 8;
const CONVERSATION_DELETE_CONFIRM_DELAY_MS = 500;
const CONVERSATION_DISMISS_LIMIT = 500;
const BOOT_SESSION_TIMEOUT_MS = 5000;
const BOOT_SESSION_RETRY_DELAYS_MS = [2000, 5000, 15000, 30000];
const PERFORMANCE_METRIC_LIMIT = 120;
const DEFERRED_FEATURES_IDLE_TIMEOUT_MS = 1000;
const MESSAGE_ARCHIVE_RETRY_DELAYS_MS = [1500, 5000];
const MESSAGE_ARCHIVE_BATCH_SIZE = 16;
const MESSAGE_ARCHIVE_BATCH_DELAY_MS = 75;
const MESSAGE_ARCHIVE_MAX_IN_FLIGHT = 2;
const MESSAGE_ARCHIVE_KEEPALIVE_MAX_BYTES = 48 * 1024;
const FLASH_ACK_RETRY_DELAYS_MS = [1000, 2500, 5000, 10000, 30000];
const FLASH_ACK_RETRY_WINDOW_MS = 5 * 60 * 1000;
const FLASH_ACK_LOCAL_RETENTION_MS = 10 * 60 * 1000;
const FLASH_ACK_STORAGE_PREFIX = "bbw:im:flash-acks:";
const TAB_COORDINATION_ID = window.crypto?.randomUUID?.() || `tab-${Date.now()}-${Math.random().toString(36).slice(2)}`;
const TAB_OPERATION_STORAGE_PREFIX = "bbw:tab-operation:";
const PRESENCE_TAB_STORAGE_PREFIX = "bbw:presence-tab:";
const PRESENCE_TAB_LEASE_MS = 70 * 1000;
const PAGE_CACHE_TTL_MS = 2 * 60 * 1000;
const PAGE_CACHE_MAX_AGE_MS = 15 * 60 * 1000;
const FAST_VIEW_CACHE_TTL_MS = 15 * 1000;
const MATCH_STATUS_POLL_INTERVAL_MS = 2000;
const FEED_VIEW_CACHE_TTL_MS = 45 * 1000;
const RELATION_VIEW_CACHE_TTL_MS = 60 * 1000;
const ME_STATS_TTL_MS = 60 * 1000;
const PAGE_CACHE_LIMIT = 32;
const PANEL_CACHE_LIMIT = 40;
const ROUTE_DOM_CACHE_LIMIT = 12;
const PANEL_DOM_CACHE_LIMIT = 24;
// Tencent Chat Web SDK defaults to a 2-minute client recall window. The
// application console may extend it; the admin REST recall route has no fixed
// time limit while the message is still inside its roaming-storage lifetime.
const MESSAGE_REVOKE_DEFAULT_WINDOW_MS = 2 * 60 * 1000;
const MESSAGE_PENDING_REVOKE_LIMIT = 50;
const MESSAGE_SEARCH_DEBOUNCE_MS = 500;
const CHAT_LOG_AUTO_SCROLL_GENERATIONS = new WeakMap();
const CHAT_LOG_BOTTOM_FOLLOW = new WeakMap();
const CHAT_LOG_USER_SCROLL_INTENT_UNTIL = new WeakMap();
const CHAT_LOG_LAST_SCROLL_TOP = new WeakMap();
const CHAT_LOG_MESSAGE_NODES = new WeakMap();
const CHAT_LOG_NODE_ALIASES = new WeakMap();
const CHAT_LOG_SCROLL_FRAMES = new WeakMap();
const CHAT_LOG_SCROLL_TIMERS = new WeakMap();
const CHAT_LOG_MAINTENANCE_FRAMES = new WeakMap();
const CHAT_LOG_MESSAGE_COUNTS = new WeakMap();
const CONVERSATION_LIST_RENDER_HTML = new WeakMap();
const CHAT_LOG_BOTTOM_SETTLE_DELAYS_MS = [80, 240, 600];
const CHAT_MESSAGE_RENDER_WINDOW = 400;
const CHAT_MESSAGE_RENDER_PAGE = 200;
let bootSessionRecoveryToken = 0;
let bootSessionRecoveryWake = null;
const MESSAGE_SEARCH_FILTERS = [
  { id: "all", label: "全部" },
  { id: "media", label: "图片与视频" },
  { id: "file", label: "文件" },
  { id: "link", label: "链接" },
];
const MEDIA_RECONCILE_DELAYS_MS = [1200, 3500, 8000];
const CHAT_MEDIA_RETRY_DELAYS_MS = [700, 1800, 4000];
const CHAT_AUDIO_REFRESH_PAGE_SIZE = 15;
const CHAT_AUDIO_REFRESH_MAX_PAGES = 8;
const CHAT_AUDIO_REFRESH_MAX_MS = 20 * 1000;
const VOICE_TRANSCRIPT_STORAGE_KEY = "bbw:im:voice-transcripts";
const VOICE_TRANSCRIPT_STORAGE_LIMIT = 300;
const MOMENT_VIDEO_FRAME_CHECK_MS = 2500;
const MOMENT_VIDEO_INITIAL_FRAME_WAIT_MS = 15000;
const MOMENT_VIDEO_COMPAT_TIMEOUT_MS = 32 * 60 * 1000;
const MOMENT_VIDEO_COMPAT_POLL_DELAYS_MS = [2000, 3000, 5000];
const MOMENT_VIEW_TASK_ASSIST_MAX_RETRIES = 2;
const MATCH_GENDERS = ["不限", "男", "女"];
const MATCH_PROPERTIES = ["双", "Z", "B"];
const DISCOVERY_TABS = ["online", "nearby"];
const DISCOVERY_AGES = ["不限", "18-24", "25-34", "35-44", "45+"];
const AI_AGENT_TABS = Object.freeze([
  Object.freeze({ id: "overview", label: "运行概览", detail: "状态、统计与最近动作" }),
  Object.freeze({ id: "capabilities", label: "能力与节奏", detail: "探索、互动与运行频率" }),
  Object.freeze({ id: "model", label: "模型与表达", detail: "模型连接与语言风格" }),
]);

const S = {
  user: null,
  authenticated: false,
  authenticationSource: "",
  dependencyMode: "provider",
  sessionGeneration: 0,
  route: "nearby",
  loginMode: "password",
  loginStage: "credentials",
  inviteLoginAvailable: null,
  labEnabled: false,
  aiAgentAccessEnabled: false,
  aiAgentChatSuggestionsEnabled: false,
  aiAgentAccessRefreshSeq: 0,
  aiAgentModelReady: false,
  aiAgentExecutionAccessEnabled: false,
  aiAgentExecutionStatus: null,
  aiAgentAutonomyStatus: null,
  aiAgentTab: "overview",
  aiAgentPendingExecution: null,
  aiAgentExecutionGeneration: 0,
  proactivePrivateMessageEnabled: false,
  directImCredentialsEnabled: false,
  messagePolicyReady: false,
  messagePolicyGeneration: 0,
  messagePolicyFingerprint: "",
  messagePolicyCleanupPromise: null,
  messagePolicyCleanupGeneration: 0,
  nearbyCustomCityEnabled: false,
  momentVideoCompatEnabled: false,
  localPasswordChangeEnabled: false,
  privateMessagePeers: new Set(),
  matchMessagePeers: new Set(),
  blockedPrivateMessagePeers: new Set(),
  routeController: null,
  routeSeq: 0,
  pageCache: new Map(),
  panelCache: new Map(),
  routeDomCache: new Map(),
  panelDomCache: new Map(),
  routeDomKey: "",
  meStats: null,
  meStatsAt: 0,
  matchTab: "match",
  matchPollTimer: null,
  matchPollGeneration: 0,
  matchPollRequestId: "",
  matchPollExpiresAt: 0,
  matchResultRevision: 0,
  voiceMatchServerState: { state: "idle", active: false, target: null },
  voiceMatchQuota: { free: null, cards: null },
  voiceMatchSdkLoading: null,
  voiceMatchConnecting: null,
  voiceMatchConnected: false,
  voiceMatchInitialized: false,
  voiceMatchUserId: "",
  voiceMatchRtcClient: null,
  voiceMatchCaller: null,
  voiceMatchSession: null,
  voiceMatchPeer: null,
  voiceMatchPhase: "idle",
  voiceMatchMuted: false,
  voiceMatchCallStartedAt: 0,
  voiceMatchTimer: null,
  voiceMatchFinalizing: false,
  voiceMatchDisabledCleanupPromise: null,
  voiceMatchDisabledCleanupGeneration: -1,
  voiceMatchDisabledCleanupRetryAfter: 0,
  nearbyTab: "online",
  nearbyFilters: {
    online: { gender: "不限", property: "不限", age: "不限", city: "" },
    nearby: { gender: "不限", property: "不限", age: "不限", city: "" },
  },
  nearbyLoadSeq: 0,
  nearbyController: null,
  momentsTab: "推荐",
  momentsSearch: "",
  momentsFeedSeq: 0,
  momentViewObserver: null,
  momentViewRetryTimers: new Set(),
  momentViewScanScheduled: false,
  momentViewTaskAssistState: "idle",
  momentViewTaskAssistSeq: 0,
  momentViewTaskAssistRetries: 0,
  momentVideoCompatControllers: new Map(),
  momentVideoCompatActive: null,
  socialTab: "friends",
  visitorTab: "seen_me",
  activePeer: "",
  activePeerName: "",
  conversationListCollapsed: false,
  showAllConversations: false,
  conversationPreferenceAccount: "",
  conversations: [],
  conversationRefreshPromise: null,
  conversationLastRefreshAt: 0,
  conversationNextRefreshAt: 0,
  conversationArchivePromise: null,
  conversationArchiveLoadedAt: 0,
  conversationProfilesByUid: new Map(),
  conversationProfileFetchedAt: new Map(),
  conversationProfileLoadingUids: new Set(),
  failedAvatarUrls: new Map(),
  conversationFailedAvatarSources: new Map(),
  conversationAvatarRetryAt: new Map(),
  conversationAvatarRetryTimers: new Map(),
  conversationAvatarRetryTokens: new Map(),
  conversationProfileForceRefreshUids: new Set(),
  conversationProfileCacheAccount: "",
  conversationPreviewFetchedAt: new Map(),
  conversationPreviewLoadingPeers: new Set(),
  conversationPreviewHydrationPromise: null,
  dismissedConversationPeers: new Map(),
  dismissedConversationAccount: "",
  conversationDeleteTimers: new Map(),
  conversationSwipeGesture: null,
  conversationBatchMode: false,
  selectedConversationPeers: new Set(),
  conversationBatchDeleteTimer: null,
  conversationBatchDeleteStage: "idle",
  readConversationPeers: new Map(),
  readConversationSequences: new Map(),
  readConversationAccount: "",
  conversationAuthorityProvider: "",
  conversationReadReportTimers: new Map(),
  conversationReadReportVersions: new Map(),
  sdkMessageReadReceiptTimers: new Map(),
  sdkMessageReadReceiptPending: new Set(),
  sdkMessageReadReceiptReported: new Set(),
  unreadTotal: 0,
  pendingChatScrollUnread: new Map(),
  incomingNoticePeer: "",
  incomingNoticeTimer: null,
  incomingNotifiedWatermarks: new Map(),
  incomingNotifiedSequences: new Map(),
  networkWasOffline: false,
  profileSeq: 0,
  profileController: null,
  chat: null,
  imHandler: null,
  imConversationHandler: null,
  imReadHandler: null,
  imReceiptHandler: null,
  imPresenceHandler: null,
  imModifiedHandler: null,
  imRevokedHandler: null,
  imNetworkHandler: null,
  imNotReadyHandler: null,
  imKickedHandler: null,
  jdLiveCursor: "",
  jdLiveControlCursor: "",
  backgroundMessageKeepaliveTimer: null,
  jdLivePollPromise: null,
  jdLiveNextPollAt: 0,
  jdLiveConnected: false,
  jdLiveGap: false,
  jdLiveGeneration: 0,
  jdLivePolicyRefreshAt: 0,
  imConnected: false,
  imMode: "", // "sdk" | "rest" | ""
  imConnecting: false,
  _imConnecting: null,
  imConnectingGeneration: -1,
  imNextReconnectAt: 0,
  imLastError: "",
  imMessages: [],
  imPendingRevocations: new Map(),
  imMessageLoadingPeers: new Set(),
  imMessageLoadingPromises: new Map(),
  imMessagePendingForcePeers: new Set(),
  imMessageLoadedPeers: new Set(),
  imMessageUnavailablePeers: new Set(),
  imHistoryGapPeers: new Set(),
  imArchiveLoadedPeers: new Set(),
  imMessageOlderLoadingPeers: new Set(),
  imMessageHistoryExhaustedPeers: new Set(),
  imMessageArchiveCursors: new Map(),
  imMessageRenderLimits: new Map(),
  messageSearchOpen: false,
  messageSearchRootScope: "global",
  messageSearchScope: "global",
  messageSearchPeer: "",
  messageSearchPeerName: "",
  messageSearchPeerAvatar: "",
  messageSearchQuery: "",
  messageSearchKind: "all",
  messageSearchDate: "",
  messageSearchResults: [],
  messageSearchTotal: 0,
  messageSearchHasMore: false,
  messageSearchLoading: false,
  messageSearchError: "",
  messageSearchSeq: 0,
  messageSearchTimer: null,
  messageSearchController: null,
  imComposerPanel: "",
  imComposerDraft: "",
  imComposerDraftRevision: 0,
  imComposerDrafts: new Map(),
  imComposerDraftRevisions: new Map(),
  imQuote: null,
  imQuoteDrafts: new Map(),
  chatAssistByPeer: new Map(),
  chatAssistLoadingPeers: new Set(),
  chatAssistGeneratingPeers: new Set(),
  chatAssistRequestTokens: new Map(),
  chatAssistRefreshTimers: new Map(),
  chatAssistSuggestions: new Map(),
  imVoiceMode: false,
  imStickers: [],
  imStickerGroups: [],
  imStickerActiveGroup: "",
  imStickersLoading: false,
  imStickersLoaded: false,
  imRecorder: null,
  imRecordingState: null,
  imFlashHold: null,
  imLocalObjectUrls: new Set(),
  imMediaReconcileTimers: new Map(),
  imMediaRetryState: new Map(),
  imAudioSourceRefreshes: new Map(),
  imVoiceTranscriptLoading: new Set(),
  presenceByUid: new Map(),
  presenceLoadingUids: new Set(),
  subscribedPresenceUids: new Set(),
  presenceWarningShown: false,
  messageSyncTimer: null,
  messageSyncChannel: null,
  authenticatedServicesTimer: null,
  authenticatedServicesPending: false,
  messagePolicyRefreshPromise: null,
  messageLastPolicySyncAt: 0,
  messageLastSummarySyncAt: 0,
  messageLastPeerSyncAt: 0,
  messageLastPeerSyncPeer: "",
  archiveQueue: new Map(),
  archivePersistedKeys: new Set(),
  archiveInFlight: 0,
  archiveDrainTimer: null,
  archiveDrainAt: 0,
  archiveGeneration: 0,
  flashAckAccount: "",
  flashAckPending: new Map(),
  flashAckDrainTimer: null,
  friendFilterFrame: 0,
  smsTimer: null,
  turnstileRequired: false,
  turnstileSiteKey: "",
  turnstileToken: "",
  turnstileWidgetId: null,
  turnstileScriptPromise: null,
  presenceTimer: null,
  serverHeartbeat: false,
  performanceMetrics: [],
  performanceObservers: [],
  featuresLoadScheduled: false,
};

const $ = (id) => document.getElementById(id);
const root = () => $("page-root");

function performanceClockNow() {
  return typeof performance !== "undefined" && typeof performance.now === "function"
    ? performance.now()
    : Date.now();
}

function roundedPerformanceMs(value) {
  const number = Number(value);
  return Number.isFinite(number) && number >= 0 ? Math.round(number * 100) / 100 : 0;
}

function performanceMetricPath(path) {
  try {
    return new URL(String(path || ""), window.location.href).pathname.slice(0, 256);
  } catch {
    return String(path || "").split(/[?#]/, 1)[0].slice(0, 256);
  }
}

function serverTimingAppDuration(value) {
  for (const metric of String(value || "").split(",")) {
    if (!/^\s*app(?:\s*;|\s*$)/i.test(metric)) continue;
    const match = metric.match(/(?:^|;)\s*dur=([0-9]+(?:\.[0-9]+)?)/i);
    const duration = Number(match?.[1]);
    if (Number.isFinite(duration) && duration >= 0) return roundedPerformanceMs(duration);
  }
  return null;
}

function recordPerformanceMetric(metric, { replaceType = false } = {}) {
  if (!metric || typeof metric !== "object") return;
  const entry = Object.freeze({ ...metric, recordedAt: Date.now() });
  if (replaceType && entry.type) {
    const previousIndex = S.performanceMetrics.findIndex((item) => item.type === entry.type);
    if (previousIndex >= 0) S.performanceMetrics.splice(previousIndex, 1);
  }
  S.performanceMetrics.push(entry);
  if (S.performanceMetrics.length > PERFORMANCE_METRIC_LIMIT) {
    S.performanceMetrics.splice(0, S.performanceMetrics.length - PERFORMANCE_METRIC_LIMIT);
  }
}

if (typeof window.getXBLYPerformanceMetrics !== "function") {
  Object.defineProperty(window, "getXBLYPerformanceMetrics", {
    configurable: false,
    enumerable: false,
    writable: false,
    value: () => S.performanceMetrics.map((metric) => ({ ...metric })),
  });
}

function captureNavigationPerformanceMetric() {
  const navigation = performance?.getEntriesByType?.("navigation")?.[0];
  if (!navigation) return;
  recordPerformanceMetric(
    {
      type: "navigation",
      durationMs: roundedPerformanceMs(navigation.duration),
      responseStartMs: roundedPerformanceMs(navigation.responseStart),
      domInteractiveMs: roundedPerformanceMs(navigation.domInteractive),
      domContentLoadedMs: roundedPerformanceMs(navigation.domContentLoadedEventEnd),
      loadCompleteMs: roundedPerformanceMs(navigation.loadEventEnd),
    },
    { replaceType: true }
  );
}

function initLocalPerformanceMetrics() {
  if (typeof PerformanceObserver === "function") {
    const supported = new Set(PerformanceObserver.supportedEntryTypes || []);
    if (supported.has("longtask")) {
      try {
        const observer = new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            recordPerformanceMetric({
              type: "long-task",
              startTimeMs: roundedPerformanceMs(entry.startTime),
              durationMs: roundedPerformanceMs(entry.duration),
            });
          }
        });
        observer.observe({ type: "longtask", buffered: true });
        S.performanceObservers.push(observer);
      } catch {
        /* Performance metrics are diagnostic only. */
      }
    }
    if (supported.has("largest-contentful-paint")) {
      try {
        const observer = new PerformanceObserver((list) => {
          const entries = list.getEntries();
          const entry = entries[entries.length - 1];
          if (!entry) return;
          recordPerformanceMetric(
            {
              type: "largest-contentful-paint",
              startTimeMs: roundedPerformanceMs(entry.startTime),
              size: Math.max(0, Number(entry.size || 0)),
            },
            { replaceType: true }
          );
        });
        observer.observe({ type: "largest-contentful-paint", buffered: true });
        S.performanceObservers.push(observer);
      } catch {
        /* Performance metrics are diagnostic only. */
      }
    }
  }
  const captureNavigation = () => setTimeout(captureNavigationPerformanceMetric, 0);
  if (document.readyState === "complete") captureNavigation();
  else window.addEventListener("load", captureNavigation, { once: true });
}

function usesCoarsePointer() {
  return Boolean(
    (typeof window.matchMedia === "function" && window.matchMedia("(any-pointer: coarse)").matches) ||
      Number(navigator.maxTouchPoints || 0) > 0
  );
}

function voiceRecordingAvailability() {
  if (!S.messagePolicyReady) {
    return { available: false, reason: "私聊安全策略尚未就绪，请稍后重试" };
  }
  if (!window.isSecureContext) {
    return { available: false, reason: "录音需要安全网页环境或本机访问" };
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    return { available: false, reason: "当前浏览器无法访问麦克风" };
  }
  if (typeof MediaRecorder === "undefined") {
    return { available: false, reason: "当前浏览器不支持录音编码" };
  }
  return { available: true, reason: "按住“按住说话”录音，最长 60 秒" };
}

function voiceCallAvailability() {
  if (!window.isSecureContext) {
    return { available: false, reason: "语音通话需要 HTTPS 安全环境或本机访问" };
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    return { available: false, reason: "当前浏览器无法访问麦克风" };
  }
  if (typeof window.RTCPeerConnection === "undefined") {
    return { available: false, reason: "当前浏览器不支持实时语音通话" };
  }
  return { available: true, reason: "首次使用时浏览器会请求麦克风权限" };
}

let visualViewportSyncFrame = 0;
let chatKeyboardViewportChecks = [];
let chatKeyboardWasVisible = false;
const CHAT_LOG_KEYBOARD_SETTLING_UNTIL = new WeakMap();
let lastViewportHeight = 0;
let lastViewportOffsetTop = 0;
let lastViewportPageTop = 0;
let stableVisualViewportHeight = Math.max(
  0,
  Number(window.visualViewport?.height || window.innerHeight || 0)
);
let stableVisualViewportWidth = Math.max(
  0,
  Number(window.visualViewport?.width || window.innerWidth || 0)
);

function resetMobileChatDocumentScroll() {
  if (!usesCoarsePointer() || S.route !== "msg" || !S.activePeer || S.messageSearchOpen) return false;
  if ((window.scrollY || 0) <= 0 && (document.documentElement.scrollTop || 0) <= 0) return false;
  window.scrollTo({ top: 0, left: 0, behavior: "auto" });
  return true;
}

function syncVisualViewport() {
  if (visualViewportSyncFrame) return;
  visualViewportSyncFrame = requestAnimationFrame(() => {
    visualViewportSyncFrame = 0;
    const viewport = window.visualViewport;
    // A pinch also resizes the visual viewport. Let the browser pan without reflowing the app.
    if (viewport && Math.abs(viewport.scale - 1) > 0.01) return;
    const viewportHeight = Number(viewport ? viewport.height : window.innerHeight);
    // A transient zero rect is not an open viewport. Keep the last usable geometry.
    if (!Number.isFinite(viewportHeight) || viewportHeight <= 0) return;
    const viewportWidth = Math.max(0, Number(viewport?.width || window.innerWidth || 0));
    const composerFocused = document.activeElement?.matches?.("#im-text") === true;
    const typing = composerFocused || document.activeElement?.matches?.("#message-search-input, #message-search-date");
    const viewportOffsetTop = Math.max(0, Number(viewport?.offsetTop || 0));
    const layoutViewportInset = Math.max(
      0,
      Number(window.innerHeight || 0) - viewportHeight - viewportOffsetTop
    );
    const viewportWidthChanged = Math.abs(viewportWidth - stableVisualViewportWidth) > 40;

    if (viewportWidthChanged || !typing) {
      stableVisualViewportHeight = viewportHeight;
      stableVisualViewportWidth = viewportWidth;
    } else {
      stableVisualViewportHeight = Math.max(stableVisualViewportHeight, viewportHeight);
    }

    const stableViewportInset = Math.max(0, stableVisualViewportHeight - viewportHeight);
    const keyboardVisible =
      usesCoarsePointer() && Boolean(typing) && Math.max(layoutViewportInset, stableViewportInset) > 120;
    if (keyboardVisible) {
      chatKeyboardWasVisible = true;
    } else if (chatKeyboardWasVisible) {
      chatKeyboardWasVisible = false;
      if (!typing) resetMobileChatDocumentScroll();
    }

    const viewportPageTop = Math.max(0, Number.isFinite(viewport?.pageTop)
      ? viewport.pageTop
      : (window.scrollY || 0) + viewportOffsetTop);
    const chatLog = $("im-log");
    const shouldMaintainChatBottom = Boolean(
      chatLog && !S.messageSearchOpen && CHAT_LOG_BOTTOM_FOLLOW.get(chatLog) !== false &&
        (composerFocused || chatLogShouldFollowBottom(chatLog))
    );

    const heightChanged = viewportHeight !== lastViewportHeight;
    const geometryChanged = heightChanged || viewportOffsetTop !== lastViewportOffsetTop ||
      viewportPageTop !== lastViewportPageTop;
    if (geometryChanged) {
      lastViewportHeight = viewportHeight;
      lastViewportOffsetTop = viewportOffsetTop;
      lastViewportPageTop = viewportPageTop;
      const style = document.documentElement.style;
      style.setProperty("--app-viewport-height", `${viewportHeight}px`);
      style.setProperty("--app-viewport-offset-top", `${viewportOffsetTop}px`);
      style.setProperty("--app-viewport-page-top", `${viewportPageTop}px`);
    }

    const rootClasses = document.documentElement.classList;
    const keyboardChanged = keyboardVisible !== rootClasses.contains("keyboard-visible");
    if (chatLog && heightChanged && (keyboardVisible || rootClasses.contains("keyboard-visible"))) {
      const settlingUntil = CHAT_LOG_KEYBOARD_SETTLING_UNTIL.get(chatLog) || 0;
      CHAT_LOG_KEYBOARD_SETTLING_UNTIL.set(chatLog, Math.max(settlingUntil, Date.now() + 200));
    }
    rootClasses.toggle("keyboard-visible", keyboardVisible);
    if (!geometryChanged && !viewportWidthChanged && !keyboardChanged) return;

    if (composerFocused && (keyboardChanged || viewportWidthChanged || (keyboardVisible && heightChanged))) {
      syncChatComposerInput();
    }
    if (shouldMaintainChatBottom && S.route === "msg" && S.activePeer) {
      scheduleChatLogBottomMaintenance(chatLog);
    }
  });
}

function syncChatKeyboardTransition({ closing = false } = {}) {
  chatKeyboardViewportChecks.forEach(clearTimeout);
  const log = $("im-log");
  if (log) CHAT_LOG_KEYBOARD_SETTLING_UNTIL.set(log, Date.now() + 1150);
  if (closing && !document.activeElement?.matches?.("#im-text, #message-search-input, #message-search-date")) {
    resetMobileChatDocumentScroll();
  }
  syncVisualViewport();
  // WKWebView (especially iOS Edge/Chrome) can deliver viewport geometry well after focus/blur,
  // sometimes with a delayed toolbar animation or missing resize event.
  chatKeyboardViewportChecks = [70, 170, 320, 500, 760, 1100, 1500].map((delay) =>
    setTimeout(() => {
      if (document.hidden || S.route !== "msg") return;
      if (closing && !document.activeElement?.matches?.("#im-text, #message-search-input, #message-search-date")) {
        resetMobileChatDocumentScroll();
      }
      if (S.activePeer || S.messageSearchOpen) syncVisualViewport();
    }, delay)
  );
}

function waitForVisualViewportRecovery(targetHeight, timeout = 650) {
  const viewport = window.visualViewport;
  const expectedHeight = Math.max(0, Number(targetHeight || 0));
  const currentHeight = () => Number(viewport?.height || window.innerHeight || 0);
  if (!expectedHeight || currentHeight() >= expectedHeight - 80) {
    resetMobileChatDocumentScroll();
    syncVisualViewport();
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    let timer = null;
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      viewport?.removeEventListener("resize", check);
      window.removeEventListener("resize", check);
      if (timer) clearTimeout(timer);
      resetMobileChatDocumentScroll();
      syncVisualViewport();
      resolve();
    };
    const check = () => {
      if (currentHeight() >= expectedHeight - 80) finish();
    };
    viewport?.addEventListener("resize", check, { passive: true });
    window.addEventListener("resize", check, { passive: true });
    timer = setTimeout(finish, timeout);
  });
}

const esc = (value) =>
  String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

const UI_TERM_REPLACEMENTS = [
  [/\bTIM SDK\b/gi, "实时消息组件"],
  [/\bTIM\b/g, "实时消息"],
  // Provider names are implementation details; keep them out of user-facing
  // status/error text so compatibility transports are not presented as a
  // separate message channel.
  [/\bREST\b/g, "消息服务"],
  [/\bBFF\b/g, "网页服务"],
  [/\bRoomKit\b/gi, "房间服务"],
  [/\bUserSig\b/gi, "登录签名"],
  [/\bSDKAppID\b/g, "应用编号"],
  [/\bSDK\b/g, "组件"],
  [/\bWebSocket\b/gi, "实时网络通道"],
  [/\bWeb Worker\b/gi, "后台消息组件"],
  [/\bBlob URL\b/gi, "临时资源地址"],
  [/\bWSS\b/g, "安全实时网络通道"],
  [/\bHTTPS\b/g, "安全连接"],
  [/\bHTTP\b/g, "网络请求"],
  [/\blocalhost\b/gi, "本机地址"],
  [/\bCSP\b/g, "页面安全策略"],
  [/\bRTC\b/g, "实时音频"],
  [/\bAuthorization\b/gi, "授权信息"],
  [/\btoken\b/gi, "凭证"],
  [/\bSVIP\b/g, "高级会员"],
  [/\bVIP\b/g, "普通会员"],
  [/\bAPK\b/g, "官方客户端"],
  [/\bWeb\b/g, "网页版"],
  [/\bApp\b/g, "客户端"],
];

function localizedUiText(value) {
  let text = String(value ?? "");
  UI_TERM_REPLACEMENTS.forEach(([pattern, replacement]) => {
    text = text.replace(pattern, replacement);
  });
  return text;
}

function localizedSystemText(value, fallback = "操作未成功") {
  const text = localizedUiText(value).trim();
  if (!text) return "";
  const remaining = text
    .replace(/\b(?:UID|XBLY|JSON|CP|Ctrl|KB|MB|GB)\b/gi, "")
    .replace(/\.(?:jpg|jpeg|png|gif|bmp|webp|mp4|mov)\b/gi, "");
  return /[A-Za-z]{2,}/.test(remaining) ? fallback : text;
}

/** Official OSS host used by APK for /images/... relative paths. */
const MEDIA_BASE = "https://oss.banghua.xin";
// The APK rewrites these retired OSS origins before loading media. Older
// dynamic posts can still contain them, while the old buckets now return
// 403/404 in browsers.
const APK_MEDIA_ORIGIN_RE = /^(?:https?:)?\/\/(?:oss\.banghua\.xin|moyuanoss\.oss-cn-shanghai\.aliyuncs\.com|appletattachment\.oss-cn-beijing\.aliyuncs\.com)(?=[/?#]|$)/i;
const INVALID_AVATAR_VALUES = new Set([
  "0",
  "false",
  "nil",
  "none",
  "null",
  "undefined",
  "[]",
  "{}",
  "[object object]",
]);
const LOCAL_PRIVATE_MEDIA_PATH_RE =
  /^\/api\/media\/(?:native\/)?[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\/content(?:[?#].*)?$/i;

function mediaUrl(value) {
  const raw = String(value || "").trim();
  if (!raw || raw === "null" || raw === "undefined") return "";
  if (/^(?:blob:|data:(?:image|audio|video)\/)/i.test(raw)) return raw;
  if (LOCAL_PRIVATE_MEDIA_PATH_RE.test(raw)) return raw;
  const canonical = raw.replace(APK_MEDIA_ORIGIN_RE, MEDIA_BASE);
  if (canonical !== raw) return canonical;
  if (raw.startsWith("//")) return `https:${raw}`;
  if (/^https?:\/\//i.test(raw)) return raw;
  // API often returns site-relative paths like /images/999999/...
  // Must NOT resolve against location.origin (would 404 on the BFF).
  if (raw.startsWith("/")) return `${MEDIA_BASE}${raw}`;
  if (/^(images|attachment|upload|uploads)\//i.test(raw)) return `${MEDIA_BASE}/${raw}`;
  if (!raw.includes("://") && !raw.startsWith("{")) {
    return `${MEDIA_BASE}/${raw.replace(/^\.\//, "")}`;
  }
  return "";
}

function stripAvatarRetryQuery(value) {
  const source = String(value || "");
  const hashIndex = source.indexOf("#");
  const hash = hashIndex >= 0 ? source.slice(hashIndex) : "";
  const withoutHash = hashIndex >= 0 ? source.slice(0, hashIndex) : source;
  const queryIndex = withoutHash.indexOf("?");
  if (queryIndex < 0) return source;
  const path = withoutHash.slice(0, queryIndex);
  const query = withoutHash.slice(queryIndex + 1);
  const parts = query.split("&");
  let changed = false;
  const kept = parts.filter((part) => {
    if (!part) return true;
    const rawKey = part.split("=", 1)[0].replace(/\+/g, " ");
    let key = rawKey;
    try {
      key = decodeURIComponent(rawKey);
    } catch {
      // Keep malformed third-party query keys untouched.
    }
    if (key !== AVATAR_RETRY_QUERY_PARAM) return true;
    changed = true;
    return false;
  });
  return changed
    ? `${path}${kept.length ? `?${kept.join("&")}` : ""}${hash}`
    : source;
}

function avatarFailureSource(value) {
  return stripAvatarRetryQuery(mediaUrl(value));
}

function avatarRetryUrlIsSafe(source) {
  const value = String(source || "");
  if (LOCAL_PRIVATE_MEDIA_PATH_RE.test(value)) return true;
  if (!value.toLowerCase().startsWith(`${MEDIA_BASE}/`.toLowerCase())) return false;
  const query = value.split("?", 2)[1]?.split("#", 1)[0] || "";
  // Adding a query parameter to a signed URL can invalidate its signature.
  return !/(?:^|&)(?:signature|sig|sign|token|auth|auth_key|authorization|expires|policy|credential|x-oss-signature|x-oss-credential|x-oss-security-token|x-oss-expires|x-oss-date)=/i.test(
    query
  );
}

function armConversationAvatarRetry(peer) {
  const target = String(peer || "").trim();
  const source = S.conversationFailedAvatarSources.get(target) || "";
  if (!target || !source) return;
  const previous = S.conversationAvatarRetryTokens.get(target);
  const sequence = Number(previous?.sequence || 0) + 1;
  S.conversationAvatarRetryTokens.set(target, {
    source,
    sequence,
    token: `${Date.now()}-${sequence}`,
  });
}

function conversationAvatarDisplaySource(url, peer = "") {
  const source = mediaUrl(url);
  const target = String(peer || "").trim();
  if (!source || !target) return source;
  const retry = S.conversationAvatarRetryTokens.get(target);
  if (!retry || avatarFailureSource(source) !== String(retry.source || "")) {
    return source;
  }
  if (!avatarRetryUrlIsSafe(source) || stripAvatarRetryQuery(source) !== source) {
    return source;
  }
  const hashIndex = source.indexOf("#");
  const hash = hashIndex >= 0 ? source.slice(hashIndex) : "";
  const withoutHash = hashIndex >= 0 ? source.slice(0, hashIndex) : source;
  const separator = withoutHash.includes("?") ? "&" : "?";
  return `${withoutHash}${separator}${AVATAR_RETRY_QUERY_PARAM}=${encodeURIComponent(
    String(retry.token || Date.now())
  )}${hash}`;
}

function pruneFailedAvatarUrls(now = Date.now()) {
  for (const [source, expiresAt] of S.failedAvatarUrls.entries()) {
    if (Number(expiresAt || 0) <= now) S.failedAvatarUrls.delete(source);
  }
  while (S.failedAvatarUrls.size > AVATAR_FAILURE_CACHE_LIMIT) {
    const oldest = S.failedAvatarUrls.keys().next().value;
    if (!oldest) break;
    S.failedAvatarUrls.delete(oldest);
  }
}

function avatarUrlCoolingDown(value, now = Date.now()) {
  const source = avatarFailureSource(value);
  if (!source) return false;
  const expiresAt = Number(S.failedAvatarUrls.get(source) || 0);
  if (!expiresAt) return false;
  if (expiresAt <= now) {
    S.failedAvatarUrls.delete(source);
    return false;
  }
  return true;
}

function rememberFailedAvatarUrl(value, now = Date.now()) {
  const source = avatarFailureSource(value);
  if (!source || /^(?:blob:|data:)/i.test(source)) return "";
  S.failedAvatarUrls.delete(source);
  S.failedAvatarUrls.set(source, now + AVATAR_FAILURE_COOLDOWN_MS);
  pruneFailedAvatarUrls(now);
  return source;
}

function validAvatarValue(...values) {
  for (const value of values) {
    const raw = String(value || "").trim();
    if (!raw || INVALID_AVATAR_VALUES.has(raw.toLowerCase())) continue;
    const src = mediaUrl(raw);
    if (
      !src ||
      avatarUrlCoolingDown(src) ||
      (/^data:/i.test(src) && !/^data:image\//i.test(src))
    ) {
      continue;
    }
    return raw;
  }
  return "";
}

function resolveTimApi() {
  if (window.TencentCloudChat && typeof window.TencentCloudChat.create === "function") {
    return window.TencentCloudChat;
  }
  if (window.TIM && typeof window.TIM.create === "function") return window.TIM;
  return null;
}

const TIM_SDK_SRC = "/static/vendor/tencent-cloud-chat-3.6.6.js";
const TIM_SDK_VERSION = "3.6.6";
const TIM_UPLOAD_PLUGIN_SRC = "/static/vendor/tim-upload-plugin.js";
let _timSdkLoading = null;
let _timUploadPluginLoading = null;

function loadVoiceVendorScript(src, globalName) {
  if (window[globalName]) return Promise.resolve(window[globalName]);
  return new Promise((resolve, reject) => {
    const selector = `script[data-rong-sdk="${globalName}"]`;
    let script = document.querySelector(selector);
    const finish = () => {
      if (window[globalName]) resolve(window[globalName]);
      else reject(new Error(`语音组件 ${globalName} 加载失败`));
    };
    if (script) {
      if (script.dataset.loaded === "1") return finish();
      script.addEventListener("load", finish, { once: true });
      script.addEventListener("error", () => reject(new Error(`语音组件 ${globalName} 加载失败`)), { once: true });
      return;
    }
    script = document.createElement("script");
    script.src = src;
    script.async = true;
    script.dataset.rongSdk = globalName;
    script.addEventListener(
      "load",
      () => {
        script.dataset.loaded = "1";
        finish();
      },
      { once: true }
    );
    script.addEventListener("error", () => reject(new Error(`语音组件 ${globalName} 加载失败`)), { once: true });
    document.head.appendChild(script);
  });
}

function ensureVoiceMatchSdk() {
  if (!VOICE_MATCH_ENABLED) return Promise.reject(new Error("语音匹配已停用"));
  if (window.RongIMLib && window.RCRTC && window.RCCall) {
    return Promise.resolve({ RongIMLib: window.RongIMLib, RCRTC: window.RCRTC, RCCall: window.RCCall });
  }
  if (S.voiceMatchSdkLoading) return S.voiceMatchSdkLoading;
  S.voiceMatchSdkLoading = (async () => {
    await loadVoiceVendorScript(RONG_IM_SDK_SRC, "RongIMLib");
    await loadVoiceVendorScript(RONG_RTC_SDK_SRC, "RCRTC");
    await loadVoiceVendorScript(RONG_CALL_SDK_SRC, "RCCall");
    if (!window.RongIMLib || !window.RCRTC || !window.RCCall) {
      throw new Error("语音通话组件没有正确初始化");
    }
    return { RongIMLib: window.RongIMLib, RCRTC: window.RCRTC, RCCall: window.RCCall };
  })().finally(() => {
    S.voiceMatchSdkLoading = null;
  });
  return S.voiceMatchSdkLoading;
}

function withTimeout(promise, ms, label = "操作") {
  let timer = null;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`${label}超时（${Math.round(ms / 1000)} 秒）`)), ms);
  });
  return Promise.race([promise, timeout]).finally(() => {
    if (timer) clearTimeout(timer);
  });
}

/**
 * Ensure the vendored Tencent Cloud Chat Web SDK is available.
 * Handles: slow network, script tag race, or index.html without the vendor tag.
 */
function ensureTimSdkLoaded() {
  if (resolveTimApi()) return Promise.resolve(resolveTimApi());
  if (_timSdkLoading) return _timSdkLoading;
  _timSdkLoading = new Promise((resolve, reject) => {
    const finish = (err) => {
      _timSdkLoading = null;
      const api = resolveTimApi();
      if (api) resolve(api);
      else reject(err || new Error("实时消息组件已请求但未正确加载"));
    };
    const existing = document.querySelector(
      "script[data-bbw-tim],script[src*='tencent-cloud-chat-3.6.6.js'],script[src*='tim-js.js']"
    );
    if (existing) {
      // Script tag present but not ready yet — poll briefly, then hard-reload once.
      let n = 0;
      const timer = setInterval(() => {
        n += 1;
        if (resolveTimApi()) {
          clearInterval(timer);
          finish();
        } else if (n > 60) {
          clearInterval(timer);
          // Force a fresh inject (handles failed first load / wrong path).
          const script = document.createElement("script");
          script.src = `${TIM_SDK_SRC}?v=${TIM_SDK_VERSION}`;
          script.dataset.bbwTim = "1";
          script.onload = () => finish();
          script.onerror = () => finish(new Error("实时消息组件加载失败"));
          document.head.appendChild(script);
        }
      }, 50);
      return;
    }
    const script = document.createElement("script");
    script.src = `${TIM_SDK_SRC}?v=${TIM_SDK_VERSION}`;
    script.async = false;
    script.dataset.bbwTim = "1";
    script.onload = () => finish();
    script.onerror = () => finish(new Error("实时消息组件加载失败，请检查网络后重试"));
    document.head.appendChild(script);
  });
  return _timSdkLoading;
}

/** Media messages require tim-upload-plugin; the text SDK works without it. */
function ensureTimUploadPluginLoaded() {
  if (window.TIMUploadPlugin) return Promise.resolve(window.TIMUploadPlugin);
  if (_timUploadPluginLoading) return _timUploadPluginLoading;
  _timUploadPluginLoading = new Promise((resolve, reject) => {
    const finish = (error) => {
      _timUploadPluginLoading = null;
      if (window.TIMUploadPlugin) resolve(window.TIMUploadPlugin);
      else reject(error || new Error("媒体上传组件未正确加载"));
    };
    const existing = document.querySelector("script[data-bbw-tim-upload],script[src*='tim-upload-plugin.js']");
    if (existing) {
      let attempts = 0;
      const timer = setInterval(() => {
        attempts += 1;
        if (window.TIMUploadPlugin || attempts > 80) {
          clearInterval(timer);
          finish(window.TIMUploadPlugin ? null : new Error("媒体上传组件加载超时"));
        }
      }, 50);
      return;
    }
    const script = document.createElement("script");
    script.src = `${TIM_UPLOAD_PLUGIN_SRC}?v=1.4.3`;
    script.async = false;
    script.dataset.bbwTimUpload = "1";
    script.onload = () => finish();
    script.onerror = () => finish(new Error("媒体上传组件加载失败"));
    document.head.appendChild(script);
  });
  return _timUploadPluginLoading;
}

function imConnectionStatusText() {
  if (S.jdLiveConnected) return S.jdLiveGap
    ? "实时消息已连接；断线期间的历史可能不完整"
    : "实时消息已连接；历史消息单独同步";
  if (S.imConnecting) return "正在连接消息服务…";
  if (S.imConnected && S.imMode === "sdk") return "实时消息已连接";
  if (S.imConnected && S.imMode === "rest") return "消息服务已连接";
  return localizedUiText(S.imLastError || "消息服务尚未连接");
}

function chatStatusBannerState() {
  if (!S.authenticated || S.route !== "msg" || !S.activePeer) return null;
  if (typeof navigator !== "undefined" && navigator.onLine === false) {
    return {
      text: "网络连接已断开，恢复后将自动同步消息",
      actionLabel: "",
      warn: true,
    };
  }
  if (!S.imConnected && !S.jdLiveConnected && S.imLastError && !S.imConnecting) {
    return {
      text: localizedUiText(S.imLastError),
      actionLabel: "重新同步",
      warn: true,
    };
  }
  const activePeer = String(S.activePeer || "");
  if (
    activePeer &&
    S.imHistoryGapPeers?.has?.(activePeer) &&
    peerChatMessageEntries(activePeer).length > 0 &&
    !S.imMessageLoadingPeers.has(activePeer)
  ) {
    return {
      text: "断线期间可能遗漏部分消息，可手动刷新补齐记录",
      actionLabel: "刷新记录",
      warn: true,
    };
  }
  const active = activeConversation();
  if (
    S.imMessageLoadingPeers.has(String(S.activePeer || "")) &&
    peerChatMessageEntries(S.activePeer).length > 0 &&
    conversationUnreadCount(active) > 0
  ) {
    return {
      text: "正在同步最新消息…",
      actionLabel: "",
      warn: false,
    };
  }
  return null;
}

function chatStatusBannerHtml() {
  const state = chatStatusBannerState();
  return `<div class="chat-status-banner${state?.warn ? " is-warn" : ""}" data-chat-status-banner role="status"${
    state ? "" : " hidden"
  }><span>${esc(state?.text || "")}</span>${
    state?.actionLabel
      ? `<button type="button" data-action="reconnect-im">${esc(state.actionLabel)}</button>`
      : `<button type="button" data-action="reconnect-im" hidden>重新同步</button>`
  }</div>`;
}

function updateImConnectionStatus() {
  const status = document.getElementById("im-conn-status");
  if (status) status.textContent = imConnectionStatusText();
  const banner = document.querySelector("[data-chat-status-banner]");
  if (!banner) return;
  const state = chatStatusBannerState();
  banner.hidden = !state;
  banner.classList.toggle("is-warn", Boolean(state?.warn));
  const label = banner.querySelector("span");
  if (label) label.textContent = state?.text || "";
  const button = banner.querySelector("button");
  if (button) {
    button.hidden = !state?.actionLabel;
    if (state?.actionLabel) button.textContent = state.actionLabel;
  }
}

function setImConnectingUi(active, detail = "") {
  S.imConnecting = Boolean(active);
  S.imLastError = active ? "" : S.imLastError;
  if (detail) S.imLastError = detail;
  updateImConnectionStatus();
  const sendButton = document.querySelector(".chat-send-button");
  if (sendButton && sendButton.dataset.pending !== "true") sendButton.disabled = S.imConnecting;
}

function hideToast() {
  clearTimeout(toast._timer);
  toast._timer = null;
  toast._type = "";
  const el = $("toast");
  if (el) {
    el.classList.add("hide");
    el.classList.remove("error", "warn");
  }
  document.body?.classList?.remove("has-toast");
  document.querySelectorAll(".dialog-toast").forEach((node) => node.remove());
}

function syncDialogToast(text, type) {
  document.querySelectorAll(".dialog-toast").forEach((node) => node.remove());
  const openDialogs = [...(document.querySelectorAll?.("dialog[open]") || [])];
  const topDialog = openDialogs.at(-1);
  if (!topDialog) return;
  const layer = document.createElement("div");
  layer.className = `dialog-toast${type === "error" ? " error" : type === "warn" ? " warn" : ""}`;
  layer.setAttribute("role", type === "error" ? "alert" : "status");
  layer.textContent = text;
  layer.addEventListener("click", hideToast, { once: true });
  topDialog.appendChild(layer);
}

function toast(message, type = "info", ms = 2600) {
  const el = $("toast");
  if (!el) return;
  const now = Date.now();
  if (
    type === "info" &&
    toast._type === "error" &&
    !el.classList.contains("hide") &&
    now - Number(toast._errorShownAt || 0) < 1800
  ) {
    return;
  }
  const fallback = type === "error" ? "操作失败，请稍后重试" : "操作完成";
  const resolvedText = localizedSystemText(message || fallback, fallback);
  el.textContent = resolvedText;
  el.setAttribute("role", type === "error" ? "alert" : "status");
  el.classList.toggle("error", type === "error");
  el.classList.toggle("warn", type === "warn");
  el.classList.remove("hide");
  document.body?.classList?.add("has-toast");
  toast._type = type;
  if (type === "error") toast._errorShownAt = now;
  syncDialogToast(resolvedText, type);
  clearTimeout(toast._timer);
  toast._timer = setTimeout(hideToast, ms);
}

function dismissIncomingMessageNotice({ peer = "" } = {}) {
  const target = String(peer || "").trim();
  if (target && S.incomingNoticePeer && S.incomingNoticePeer !== target) return false;
  clearTimeout(S.incomingNoticeTimer);
  S.incomingNoticeTimer = null;
  S.incomingNoticePeer = "";
  const notice = $("message-notice");
  if (notice) {
    notice.classList.add("hide");
    notice.replaceChildren();
  }
  return true;
}

function notifyIncomingMessage({ peer, name = "", preview = "", timestamp = 0, sequence = 0 } = {}) {
  const target = String(peer || "").trim();
  if (!S.authenticated || !target || isVisibleActiveConversation(target)) return false;
  const notice = $("message-notice");
  if (!notice) return false;
  const prevWatermark = Number(S.incomingNotifiedWatermarks?.get?.(target) || 0);
  const nextWatermark = Math.max(prevWatermark, Number(timestamp || 0) || Date.now());
  S.incomingNotifiedWatermarks?.set?.(target, nextWatermark);
  const seqNum = Number(sequence || 0);
  if (Number.isFinite(seqNum) && seqNum > 0) {
    const prevSeq = Number(S.incomingNotifiedSequences?.get?.(target) || 0);
    S.incomingNotifiedSequences?.set?.(target, Math.max(prevSeq, seqNum));
  }
  const conversation = S.conversations.find((item) => conversationPeer(item) === target) || {};
  const cachedDisplay = conversationDisplayName(applyCachedConversationProfile(conversation));
  const cleanName =
    (!conversationNameIsPlaceholder(name, target) && String(name || "").trim()) ||
    (!conversationNameIsPlaceholder(cachedDisplay, target) && cachedDisplay) ||
    "对方";
  const cleanPreview = localizedUiText(String(preview || "发来一条新消息").replace(/\s+/g, " ").trim()).slice(0, 64) || "发来一条新消息";
  S.incomingNoticePeer = target;
  notice.innerHTML = `<div class="message-notice-copy"><strong>收到 ${esc(
    cleanName
  )} 的新消息</strong><span>${esc(
    cleanPreview
  )}</span></div><div class="message-notice-actions"><button type="button" class="btn primary small" data-action="open-message-notice" data-uid="${esc(
    target
  )}" data-name="${esc(
    cleanName === "对方" ? "" : cleanName
  )}">查看</button><button type="button" class="utility-btn" data-action="dismiss-message-notice" aria-label="关闭新消息提示">关闭</button></div>`;
  notice.classList.remove("hide");
  clearTimeout(S.incomingNoticeTimer);
  S.incomingNoticeTimer = setTimeout(() => {
    dismissIncomingMessageNotice({ peer: target });
  }, 5200);
  if (
    typeof document !== "undefined" &&
    document.hidden &&
    typeof Notification === "function" &&
    Notification.permission === "granted"
  ) {
    try {
      new Notification(`收到 ${cleanName} 的新消息`, {
        body: cleanPreview,
        tag: `xbly-im-${target}`,
      });
    } catch {
      // Ignore environments where the Notification constructor is restricted.
    }
  }
  return true;
}

function updateDocumentUnreadTitle() {
  if (typeof document === "undefined") return;
  const unread = S.authenticated ? Math.max(0, Number(S.unreadTotal || 0)) : 0;
  document.title = unread > 0 ? `(${unread > 99 ? "99+" : unread}) XBLY` : "XBLY";
}

function errorInfo(data, fallback = "请求未成功") {
  if (!data) return { title: localizedSystemText(fallback, "请求未成功"), detail: "请稍后重试" };
  const fastApiDetail = data.detail;
  if (fastApiDetail && typeof fastApiDetail === "object" && !Array.isArray(fastApiDetail)) {
    const message = String(fastApiDetail.message || fastApiDetail.title || fastApiDetail.detail || "").trim();
    return {
      title: localizedSystemText(message || fallback, localizedSystemText(fallback, "请求未成功")),
      detail: message ? "" : "请稍后重试",
      action: String(fastApiDetail.action || ""),
      code: String(fastApiDetail.code || ""),
      retryable: fastApiDetail.retryable === true,
    };
  }
  if (Array.isArray(fastApiDetail)) {
    const detail = fastApiDetail
      .map((item) => String(item?.msg || item?.message || item || "").trim())
      .filter(Boolean)
      .slice(0, 3)
      .join("；");
    return {
      title: localizedSystemText(fallback, "请求未成功"),
      detail: localizedSystemText(detail, "请求参数不正确"),
      action: "",
      code: "validation_error",
    };
  }
  if (typeof data.error === "string") {
    return {
      title: localizedSystemText(data.error || fallback, localizedSystemText(fallback, "请求未成功")),
      detail: localizedSystemText(data.message || "", "请稍后重试"),
    };
  }
  if (data.error && typeof data.error === "object") {
    return {
      title: localizedSystemText(
        data.error.title || data.error.message || data.message || fallback,
        localizedSystemText(fallback, "请求未成功")
      ),
      detail: localizedSystemText(data.error.detail || data.error.message || data.message || "", "请稍后重试"),
      action: data.error.action || "",
    };
  }
  return {
    title: localizedSystemText(data.message || fallback, localizedSystemText(fallback, "请求未成功")),
    detail: localizedSystemText(data.detail || "", "请稍后重试"),
    action: "",
  };
}

function toastEnv(data, success = "操作完成") {
  if (data && data.ok) {
    toast(data.message || success);
    return true;
  }
  const info = errorInfo(data);
  if (data && data.outcome === "unknown") {
    toast(info.title, "info", 4000);
    return false;
  }
  toast(info.title, "error", 3400);
  return false;
}

class AuthExpiredError extends Error {}

class ApiRequestError extends Error {
  constructor(
    message,
    {
      kind = "request",
      status = 0,
      retryAfterMs = 0,
      requestId = "",
      retryable = false,
    } = {}
  ) {
    super(message);
    this.name = "ApiRequestError";
    this.kind = String(kind || "request");
    this.status = Math.max(0, Number(status || 0));
    this.retryAfterMs = Math.max(0, Number(retryAfterMs || 0));
    this.requestId = String(requestId || "");
    this.retryable = Boolean(retryable);
  }
}

function responseRetryAfterMs(response) {
  const raw = String(response?.headers?.get?.("Retry-After") || "").trim();
  if (!raw) return 0;
  if (/^\d+(?:\.\d+)?$/.test(raw)) {
    return Math.min(5 * 60 * 1000, Math.max(0, Number(raw) * 1000));
  }
  const retryAt = Date.parse(raw);
  if (!Number.isFinite(retryAt)) return 0;
  return Math.min(5 * 60 * 1000, Math.max(0, retryAt - Date.now()));
}

function requireApiSuccess(result, fallback = "请求未成功") {
  const response = result && typeof result === "object" ? result : {};
  const data = response.data && typeof response.data === "object" ? response.data : {};
  if (response.ok && data.ok !== false) return response;
  const info = errorInfo(data, fallback);
  throw new ApiRequestError(info.title || fallback, {
    kind: "http-error",
    status: response.status,
    retryAfterMs: Math.max(
      Number(response.retryAfterMs || 0),
      Number(data.retry_after || 0) * 1000
    ),
    requestId: response.requestId,
    retryable: data.retryable === true || response.status === 429 || response.status >= 500,
  });
}

async function api(path, options = {}) {
  const sessionGeneration = S.sessionGeneration;
  const requestStartedAt = performanceClockNow();
  const requestPath = performanceMetricPath(path);
  let requestStatus = 0;
  let requestServerDurationMs = null;
  let requestOutcome = "pending";
  const {
    timeout = 12000,
    authOptional = false,
    signal: outerSignal,
    headers: customHeaders = {},
    ...fetchOptions
  } = options;
  const controller = new AbortController();
  let timedOut = false;
  const onOuterAbort = () => controller.abort(outerSignal && outerSignal.reason);
  if (outerSignal) {
    if (outerSignal.aborted) controller.abort(outerSignal.reason);
    else outerSignal.addEventListener("abort", onOuterAbort, { once: true });
  }
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeout);

  const headers = { Accept: "application/json", ...customHeaders };
  const isFormData = typeof FormData !== "undefined" && fetchOptions.body instanceof FormData;
  if (fetchOptions.body != null && !isFormData && !headers["Content-Type"] && !headers["content-type"]) {
    headers["Content-Type"] = "application/json";
  }

  try {
    const response = await fetch(path, {
      credentials: "include",
      ...fetchOptions,
      headers,
      signal: controller.signal,
    });
    // A request belongs to the account that started it, including while its
    // response body is still arriving. Never publish it into a newer session.
    if (sessionGeneration !== S.sessionGeneration) throw new DOMException("Aborted", "AbortError");
    requestStatus = Number(response.status || 0);
    requestServerDurationMs = serverTimingAppDuration(response.headers.get("Server-Timing"));
    requestOutcome = response.ok ? "ok" : "http-error";
    const retryAfterMs = responseRetryAfterMs(response);
    const requestId = String(response.headers.get("X-Request-ID") || "").trim();
    if (response.status === 401 && !authOptional && !path.includes("/api/auth/")) {
      S.authenticated = false;
      S.sessionGeneration += 1;
      stopMatchStatusPolling();
      setAiAgentAccess(false, null, { redirect: false });
      rememberVisiblePresenceTab(false);
      S.user = null;
      S.meStats = null;
      S.meStatsAt = 0;
      clearAllViewCaches();
      resetMessageSearchState();
      clearTimeout(S.authenticatedServicesTimer);
      S.authenticatedServicesTimer = null;
      S.authenticatedServicesPending = false;
      stopPresenceTimer();
      stopMessageSyncTimer();
      closeMessageSyncChannel();
      disconnectMomentViewTracking();
      clearPeerMediaReconcile();
      clearMessageArchiveDeliveryState();
      persistPendingFlashAcknowledgements();
      clearFlashAckDeliveryState();
      S._imConnecting = null;
      S.imConnectingGeneration = -1;
      scrubAuthenticatedDom();
      applyUser(null);
      if (VOICE_MATCH_ENABLED) void cleanupVoiceMatch({ disconnect: true });
      const expiredGeneration = S.sessionGeneration;
      void cleanupIM().finally(() => {
        if (!S.authenticated && expiredGeneration === S.sessionGeneration) {
          return clearSensitiveBrowserStorage();
        }
      });
      showLogin(true, true);
      if (typeof dismissIncomingMessageNotice === "function") dismissIncomingMessageNotice();
      if (typeof updateDocumentUnreadTitle === "function") updateDocumentUnreadTitle();
      toast("登录已失效，请重新登录", "error");
      throw new AuthExpiredError("登录已失效");
    }
    const text = await response.text();
    if (sessionGeneration !== S.sessionGeneration) throw new DOMException("Aborted", "AbortError");
    let data = {};
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        throw new ApiRequestError(`服务返回了无法识别的内容（状态码 ${response.status}）`, {
          kind: "invalid-response",
          status: response.status,
          retryAfterMs,
          requestId,
          retryable:
            response.status === 408 ||
            response.status === 425 ||
            response.status === 429 ||
            response.status >= 500,
        });
      }
    }

    return {
      status: response.status,
      data,
      ok: response.ok,
      retryAfterMs,
      requestId,
    };
  } catch (error) {
    if (error instanceof AuthExpiredError) {
      requestOutcome = "auth-expired";
      throw error;
    }
    if (sessionGeneration !== S.sessionGeneration) {
      requestOutcome = "aborted";
      throw new DOMException("Aborted", "AbortError");
    }
    if (error instanceof ApiRequestError) {
      requestOutcome = error.kind || "request-error";
      throw error;
    }
    if (controller.signal.aborted) {
      if (outerSignal && outerSignal.aborted) {
        requestOutcome = "aborted";
        throw new DOMException("Aborted", "AbortError");
      }
      if (timedOut) {
        requestOutcome = "timeout";
        throw new ApiRequestError("请求超时，请检查网络后重试", {
          kind: "timeout",
          retryable: true,
        });
      }
      requestOutcome = "aborted";
      throw new DOMException("Aborted", "AbortError");
    }
    if (error?.name === "AbortError") {
      requestOutcome = "aborted";
      throw error;
    }
    if (error instanceof TypeError || error?.name === "NetworkError") {
      requestOutcome = navigator.onLine === false ? "offline" : "network";
      throw new ApiRequestError("网络连接失败，请稍后重试", {
        kind: requestOutcome,
        retryable: true,
      });
    }
    requestOutcome = "unexpected-error";
    throw error;
  } finally {
    clearTimeout(timer);
    if (outerSignal) outerSignal.removeEventListener("abort", onOuterAbort);
    recordPerformanceMetric({
      type: "api",
      path: requestPath,
      method: String(fetchOptions.method || "GET").toUpperCase().slice(0, 16),
      status: requestStatus,
      outcome: requestOutcome,
      durationMs: roundedPerformanceMs(performanceClockNow() - requestStartedAt),
      ...(requestServerDurationMs === null ? {} : { serverDurationMs: requestServerDurationMs }),
    });
  }
}

function archiveHash(value) {
  const input = String(value || "");
  let first = 0xdeadbeef ^ input.length;
  let second = 0x41c6ce57 ^ input.length;
  for (let index = 0; index < input.length; index += 1) {
    const code = input.charCodeAt(index);
    first = Math.imul(first ^ code, 2654435761);
    second = Math.imul(second ^ code, 1597334677);
  }
  first = Math.imul(first ^ (first >>> 16), 2246822507) ^ Math.imul(second ^ (second >>> 13), 3266489909);
  second = Math.imul(second ^ (second >>> 16), 2246822507) ^ Math.imul(first ^ (first >>> 13), 3266489909);
  return `${(second >>> 0).toString(36)}${(first >>> 0).toString(36)}`;
}

function tabCoordinationAccount() {
  return archiveHash(String(S.user?.uid || S.user?.id || "anonymous"));
}

async function runCrossTabOperation(
  scope,
  task,
  { leaseMs = 4000, retainLease = false } = {}
) {
  const operation = `${String(scope || "operation")}-${tabCoordinationAccount()}`;
  if (navigator.locks?.request) {
    return navigator.locks.request(
      `bbw-${operation}`,
      { ifAvailable: true, mode: "exclusive" },
      (lock) => (lock ? task() : null)
    );
  }
  const key = `${TAB_OPERATION_STORAGE_PREFIX}${archiveHash(operation)}`;
  const now = Date.now();
  try {
    const existing = JSON.parse(localStorage.getItem(key) || "{}");
    if (Number(existing.expiresAt || 0) > now) return null;
    localStorage.setItem(
      key,
      JSON.stringify({ owner: TAB_COORDINATION_ID, expiresAt: now + Math.max(1000, Number(leaseMs || 0)) })
    );
  } catch {
    return task();
  }
  try {
    return await task();
  } finally {
    if (!retainLease) {
      try {
        const current = JSON.parse(localStorage.getItem(key) || "{}");
        if (current.owner === TAB_COORDINATION_ID) localStorage.removeItem(key);
      } catch {
        // The lease naturally expires if storage cannot be updated.
      }
    }
  }
}

function visiblePresenceTabKey() {
  return `${PRESENCE_TAB_STORAGE_PREFIX}${tabCoordinationAccount()}:${TAB_COORDINATION_ID}`;
}

function rememberVisiblePresenceTab(active) {
  const key = visiblePresenceTabKey();
  try {
    if (active) {
      localStorage.setItem(key, JSON.stringify({ expiresAt: Date.now() + PRESENCE_TAB_LEASE_MS }));
    } else {
      localStorage.removeItem(key);
    }
  } catch {
    // Storage may be unavailable; server-side coalescing remains authoritative.
  }
}

function hasOtherVisiblePresenceTab() {
  const prefix = `${PRESENCE_TAB_STORAGE_PREFIX}${tabCoordinationAccount()}:`;
  const ownKey = visiblePresenceTabKey();
  const now = Date.now();
  try {
    for (let index = localStorage.length - 1; index >= 0; index -= 1) {
      const key = localStorage.key(index);
      if (!key?.startsWith(prefix) || key === ownKey) continue;
      const value = JSON.parse(localStorage.getItem(key) || "{}");
      if (Number(value.expiresAt || 0) > now) return true;
      localStorage.removeItem(key);
    }
  } catch {
    return false;
  }
  return false;
}

function archiveTimestamp(value) {
  let timestamp = Number(value || 0);
  if (Number.isFinite(timestamp) && timestamp > 0 && timestamp < 1e12) timestamp *= 1000;
  if (!Number.isFinite(timestamp) || timestamp <= 0) timestamp = Date.now();
  const date = new Date(timestamp);
  return Number.isNaN(date.getTime()) ? Date.now() / 1000 : date.getTime() / 1000;
}

function archiveRemoteUrl(value) {
  const resolved = mediaUrl(value);
  return /^https?:\/\//i.test(resolved) ? resolved.slice(0, 4096) : "";
}

function archiveMediaPayload(entry) {
  const media = entry?.media && typeof entry.media === "object" ? entry.media : {};
  const result = {
    url: archiveRemoteUrl(media.url),
    thumbnail: archiveRemoteUrl(media.thumbnail),
    poster: archiveRemoteUrl(media.poster),
    name: String(media.name || "").slice(0, 255),
    mime: String(media.mime || media.type || "").slice(0, 128),
    size: Math.max(0, Number(media.size || media.fileSize || 0) || 0),
    duration: Math.max(0, Number(media.duration || 0) || 0),
    width: Math.max(0, Number(media.width || 0) || 0),
    height: Math.max(0, Number(media.height || 0) || 0),
    uuid: String(media.uuid || "").slice(0, 256),
    face_index: Math.max(0, Math.trunc(Number(media.index || entry?.payload?.index || 0) || 0)),
    face_url: archiveRemoteUrl(media.data),
  };
  return Object.fromEntries(
    Object.entries(result).filter(([, value]) => value !== "" && value !== 0 && value !== null && value !== undefined)
  );
}

function messageArchivePayload(entry, direction = "") {
  if (!entry || typeof entry !== "object") return null;
  const peer = String(entry.peer || "").trim();
  if (!peer || entry.type === "system") return null;
  const entryDirection = timMessageDirection(entry);
  const normalizedDirection =
    direction || (entryDirection === "out" ? "outgoing" : entryDirection === "in" ? "incoming" : "unknown");
  const rawSource = String(entry.source || "tim").trim().toLowerCase();
  const source = ["tim", "sdk", "tim_sdk"].includes(rawSource)
    ? "tim_sdk"
    : ["http", "history"].includes(rawSource)
      ? "history"
      : rawSource === "rest"
        ? "rest"
        : "browser";
  const upstreamMessageId = String(entry.id || "").trim().slice(0, 512);
  const upstreamMessageKey = String(entry.msgKey || "").trim().slice(0, 512);
  const messageRandom = String(entry.messageRandom || timMessageRandom(entry) || "").slice(0, 80);
  const sentAt = archiveTimestamp(entry.timestamp);
  const media = archiveMediaPayload(entry);
  const quote = normalizeMessageQuote(entry.quote);
  const identity = messageRandom
    ? `${peer}|${normalizedDirection}|${messageRandom}`
    : upstreamMessageId || upstreamMessageKey || [peer, sentAt, entry.kind, entry.text, media.url || media.uuid || ""].join("|");
  const clientMessageKey = `web-message:${archiveHash(`${normalizedDirection}|${identity}`)}`;
  const revision = archiveHash(
    JSON.stringify({
      revoked: Boolean(entry.revoked),
      delivery: String(entry.delivery || ""),
      text: String(entry.text || ""),
      media,
      quote,
      flash_id: String(entry.flashId || ""),
    })
  );
  return {
    schema_version: 1,
    idempotency_key: `${clientMessageKey}:${revision}`,
    client_message_key: clientMessageKey,
    source,
    direction: normalizedDirection,
    upstream_message_id: upstreamMessageId,
    upstream_message_key: upstreamMessageKey,
    message_key: upstreamMessageKey || clientMessageKey,
    message_sequence: String(entry.sequence || "").slice(0, 80),
    message_random: messageRandom,
    peer_uid: peer,
    conversation_id: `C2C${peer}`,
    message_type: String(entry.kind || "text").slice(0, 64),
    object_name: String(entry.objectName || "").slice(0, 128),
    text: String(entry.text || "").slice(0, 20000),
    sent_at: sentAt,
    observed_at: new Date().toISOString(),
    delivery: String(entry.delivery || "").slice(0, 64),
    revoked: Boolean(entry.revoked),
    flash_id: String(entry.flashId || "").slice(0, 512),
    media,
    quote,
  };
}

function rememberArchivedMessageKey(key) {
  S.archivePersistedKeys.add(key);
  if (S.archivePersistedKeys.size > 1500) {
    const oldest = S.archivePersistedKeys.values().next().value;
    S.archivePersistedKeys.delete(oldest);
  }
}

function scheduleMessageArchiveDrain(delay = 0) {
  if (!S.authenticated) return;
  const normalizedDelay = Math.max(0, Number(delay) || 0);
  const dueAt = Date.now() + normalizedDelay;
  if (S.archiveDrainTimer) {
    if (S.archiveDrainAt && S.archiveDrainAt <= dueAt) return;
    clearTimeout(S.archiveDrainTimer);
    S.archiveDrainTimer = null;
  }
  S.archiveDrainAt = dueAt;
  S.archiveDrainTimer = setTimeout(() => {
    S.archiveDrainTimer = null;
    S.archiveDrainAt = 0;
    drainMessageArchiveQueue();
  }, Math.max(0, dueAt - Date.now()));
}

function messageArchiveRequestByteLength(body) {
  try {
    return typeof TextEncoder === "function"
      ? new TextEncoder().encode(body).byteLength
      : String(body || "").length * 3;
  } catch {
    return Number.POSITIVE_INFINITY;
  }
}

function messageArchiveRequestCanKeepAlive(body) {
  return messageArchiveRequestByteLength(body) <= MESSAGE_ARCHIVE_KEEPALIVE_MAX_BYTES;
}

function messageArchiveBatchBody(items) {
  return JSON.stringify({ items: items.map((item) => item.payload) });
}

function settleArchivedMessageBatch(items, { persisted = false } = {}) {
  items.forEach((item) => {
    const key = item.payload.idempotency_key;
    if (S.archiveQueue.get(key) !== item) return;
    S.archiveQueue.delete(key);
    if (persisted) rememberArchivedMessageKey(key);
  });
}

function deferArchivedMessageBatch(items, delay) {
  const now = Date.now();
  items.forEach((item) => {
    const key = item.payload.idempotency_key;
    if (S.archiveQueue.get(key) !== item) return;
    item.attempt += 1;
    if (item.attempt > MESSAGE_ARCHIVE_RETRY_DELAYS_MS.length || !S.authenticated) {
      S.archiveQueue.delete(key);
      return;
    }
    const requestedDelay = typeof delay === "function" ? delay(item.attempt) : delay;
    item.availableAt = now + Math.max(50, Number(requestedDelay) || 0);
  });
}

async function sendArchivedMessageBatch(items, generation) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);
  const body = messageArchiveBatchBody(items);
  try {
    const response = await fetch("/api/archive/messages/batch", {
      method: "POST",
      credentials: "include",
      keepalive: messageArchiveRequestCanKeepAlive(body),
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
      },
      body,
      signal: controller.signal,
    });
    if (generation !== S.archiveGeneration) return;
    if (response.ok || response.status === 409) {
      settleArchivedMessageBatch(items, { persisted: true });
      return;
    }
    if (response.status === 422) {
      if (items.length === 1) {
        settleArchivedMessageBatch(items);
        return;
      }
      const midpoint = Math.ceil(items.length / 2);
      await sendArchivedMessageBatch(items.slice(0, midpoint), generation);
      if (generation !== S.archiveGeneration) return;
      await sendArchivedMessageBatch(items.slice(midpoint), generation);
      return;
    }
    if ([400, 401, 403, 404, 405, 413].includes(response.status)) {
      settleArchivedMessageBatch(items);
      return;
    }
    if (response.status === 429) {
      deferArchivedMessageBatch(items, responseRetryAfterMs(response) || 30000);
      return;
    }
    throw new Error(`消息归档接口返回状态码 ${response.status}`);
  } catch {
    if (generation !== S.archiveGeneration) return;
    deferArchivedMessageBatch(
      items,
      (attempt) => MESSAGE_ARCHIVE_RETRY_DELAYS_MS[attempt - 1]
    );
  } finally {
    clearTimeout(timeout);
  }
}

async function dispatchArchivedMessageBatch(items, generation) {
  S.archiveInFlight += 1;
  try {
    await sendArchivedMessageBatch(items, generation);
  } finally {
    if (generation === S.archiveGeneration) {
      S.archiveInFlight = Math.max(0, S.archiveInFlight - 1);
      scheduleMessageArchiveDrain();
    }
  }
}

function nextMessageArchiveBatch(now = Date.now()) {
  const items = [];
  let nextAvailableAt = Number.POSITIVE_INFINITY;
  for (const item of S.archiveQueue.values()) {
    if (item.inFlight) continue;
    if (item.availableAt > now) {
      nextAvailableAt = Math.min(nextAvailableAt, item.availableAt);
      continue;
    }
    if (items.length >= MESSAGE_ARCHIVE_BATCH_SIZE) break;
    if (
      items.length > 0 &&
      !messageArchiveRequestCanKeepAlive(messageArchiveBatchBody([...items, item]))
    ) {
      break;
    }
    // Always send at least one item. If a future schema increase makes one
    // request exceed this budget, fetch runs without keepalive instead of
    // starving the queue entry forever.
    items.push(item);
  }
  return { items, nextAvailableAt };
}

function drainMessageArchiveQueue() {
  if (!S.authenticated) return;
  const generation = S.archiveGeneration;
  const now = Date.now();
  let nextAvailableAt = Number.POSITIVE_INFINITY;
  while (S.archiveInFlight < MESSAGE_ARCHIVE_MAX_IN_FLIGHT) {
    const selection = nextMessageArchiveBatch(now);
    nextAvailableAt = Math.min(nextAvailableAt, selection.nextAvailableAt);
    if (!selection.items.length) break;
    selection.items.forEach((item) => {
      item.inFlight = true;
    });
    void dispatchArchivedMessageBatch(selection.items, generation).finally(() => {
      if (generation !== S.archiveGeneration) return;
      selection.items.forEach((item) => {
        item.inFlight = false;
      });
    });
  }
  if (Number.isFinite(nextAvailableAt)) scheduleMessageArchiveDrain(Math.max(50, nextAvailableAt - now));
}

function archiveMessageBestEffort(entry, direction = "") {
  if (!S.authenticated) return;
  const payload = messageArchivePayload(entry, direction);
  if (!payload || S.archivePersistedKeys.has(payload.idempotency_key) || S.archiveQueue.has(payload.idempotency_key)) return;
  S.archiveQueue.set(payload.idempotency_key, { payload, attempt: 0, availableAt: Date.now(), inFlight: false });
  scheduleMessageArchiveDrain(MESSAGE_ARCHIVE_BATCH_DELAY_MS);
}

function clearMessageArchiveDeliveryState() {
  S.archiveGeneration += 1;
  clearTimeout(S.archiveDrainTimer);
  S.archiveDrainTimer = null;
  S.archiveDrainAt = 0;
  S.archiveQueue.clear();
  S.archivePersistedKeys.clear();
  S.archiveInFlight = 0;
}

async function withPending(button, task) {
  if (!button || button.dataset.pending === "true") return;
  button.dataset.pending = "true";
  button.disabled = true;
  button.classList.add("pending");
  button.setAttribute("aria-busy", "true");
  try {
    return await task();
  } catch (error) {
    if (error && error.name === "AbortError") return;
    if (!(error instanceof AuthExpiredError)) toast(error.message || String(error), "error", 3600);
  } finally {
    if (button.isConnected) {
      button.dataset.pending = "false";
      button.classList.remove("pending");
      button.removeAttribute("aria-busy");
      button.disabled = button.dataset.locked === "true";
    }
  }
}

function withFormPending(form, button, task) {
  if (!form || form.dataset.pending === "true") return Promise.resolve();
  const controls = [...form.querySelectorAll("input, select, textarea, button")];
  const disabledStates = controls.map((control) => [control, control.disabled]);
  form.dataset.pending = "true";
  form.setAttribute("aria-busy", "true");
  controls.forEach((control) => {
    control.disabled = true;
  });
  return Promise.resolve(withPending(button, task)).finally(() => {
    if (!form.isConnected) return;
    form.dataset.pending = "false";
    form.removeAttribute("aria-busy");
    disabledStates.forEach(([control, wasDisabled]) => {
      if (!control.isConnected) return;
      control.disabled = wasDisabled || control.dataset.locked === "true";
    });
  });
}

function reportAsyncError(error, timeout = 3600) {
  if (!error || error.name === "AbortError" || error instanceof AuthExpiredError) return;
  toast(error.message || String(error), "error", timeout);
}

function withLoginPending(button, task) {
  const form = $("login-form");
  if (!form || form.dataset.pending === "true") return Promise.resolve();
  form.dataset.pending = "true";
  form.setAttribute("aria-busy", "true");
  const buttons = [$("login-submit"), $("login-back")].filter(Boolean);
  buttons.forEach((item) => {
    if (item !== button) item.disabled = true;
  });
  return withPending(button, task).finally(() => {
    form.dataset.pending = "false";
    form.removeAttribute("aria-busy");
    buttons.forEach((item) => {
      if (item.dataset.pending !== "true") {
        item.disabled = item.dataset.locked === "true";
      }
    });
  });
}

function resetLoginInputs() {
  clearInterval(S.smsTimer);
  S.smsTimer = null;
  ["phone", "password", "sms-code", "invite-code"].forEach((id) => {
    const input = $(id);
    if (input) input.value = "";
  });
  const message = $("login-message");
  if (message) message.textContent = "";
  const smsButton = $("send-sms");
  if (smsButton) {
    smsButton.dataset.locked = "false";
    smsButton.dataset.pending = "false";
    smsButton.disabled = false;
    smsButton.classList.remove("pending");
    smsButton.removeAttribute("aria-busy");
    smsButton.textContent = "获取验证码";
  }
  resetTurnstileChallenge({ hide: true });
  setLoginStage("credentials");
  setLoginMode("password");
}

function resetTurnstileChallenge({ hide = false } = {}) {
  S.turnstileToken = "";
  if (S.turnstileWidgetId != null && window.turnstile?.reset) {
    try {
      window.turnstile.reset(S.turnstileWidgetId);
    } catch {
      /* The widget may already have been removed by navigation. */
    }
  }
  if (hide) {
    S.turnstileRequired = false;
    const field = $("turnstile-field");
    if (field) field.classList.add("hide");
  }
}

function loadTurnstileScript() {
  if (window.turnstile?.render) return Promise.resolve(window.turnstile);
  if (S.turnstileScriptPromise) return S.turnstileScriptPromise;
  S.turnstileScriptPromise = new Promise((resolve, reject) => {
    const existing = document.getElementById("cf-turnstile-script");
    const script = existing || document.createElement("script");
    const onLoad = () => {
      if (window.turnstile?.render) resolve(window.turnstile);
      else reject(new Error("安全验证组件加载失败"));
    };
    const onError = () => reject(new Error("安全验证组件加载失败"));
    script.addEventListener("load", onLoad, { once: true });
    script.addEventListener("error", onError, { once: true });
    if (!existing) {
      script.id = "cf-turnstile-script";
      script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }
  }).catch((error) => {
    S.turnstileScriptPromise = null;
    throw error;
  });
  return S.turnstileScriptPromise;
}

async function refreshLoginSecurity(phone) {
  const normalizedPhone = String(phone || "").trim();
  if (!/^\d{6,18}$/.test(normalizedPhone)) {
    resetTurnstileChallenge({ hide: true });
    return { required: false, token: "" };
  }
  const { data } = await api(`/api/auth/security?phone=${encodeURIComponent(normalizedPhone)}`, {
    authOptional: true,
    timeout: 6000,
  });
  const required = Boolean(data?.ok && data?.enabled && data?.required && data?.site_key);
  S.turnstileRequired = required;
  const field = $("turnstile-field");
  if (!required) {
    resetTurnstileChallenge({ hide: true });
    return { required: false, token: "" };
  }

  if (field) field.classList.remove("hide");
  const siteKey = String(data.site_key || "");
  const turnstile = await loadTurnstileScript();
  const container = $("turnstile-widget");
  if (!container) throw new Error("安全验证区域不可用");
  if (S.turnstileWidgetId == null || S.turnstileSiteKey !== siteKey) {
    if (S.turnstileWidgetId != null && turnstile.remove) {
      try {
        turnstile.remove(S.turnstileWidgetId);
      } catch {
        /* Replace the container below if the old widget is already gone. */
      }
    }
    container.replaceChildren();
    S.turnstileSiteKey = siteKey;
    S.turnstileToken = "";
    S.turnstileWidgetId = turnstile.render(container, {
      sitekey: siteKey,
      theme: "light",
      callback: (token) => {
        S.turnstileToken = String(token || "");
        $("login-message").textContent = "";
      },
      "expired-callback": () => {
        S.turnstileToken = "";
      },
      "error-callback": () => {
        S.turnstileToken = "";
        $("login-message").textContent = "安全验证暂时不可用，请稍后重试";
      },
    });
  }
  return { required: true, token: S.turnstileToken };
}

function scrubAuthenticatedDom() {
  document.querySelectorAll("#screen-app input, #screen-app textarea, #screen-app select").forEach((element) => {
    if (element instanceof HTMLInputElement && ["checkbox", "radio"].includes(element.type)) element.checked = false;
    else element.value = "";
  });
  document.querySelectorAll("audio, video").forEach((media) => {
    try {
      media.pause();
      media.removeAttribute("src");
      media.load();
    } catch {
      /* Continue clearing the remaining media elements. */
    }
  });
  const page = root();
  if (page) page.replaceChildren();
  ["primary-nav", "secondary-nav", "bottom-nav"].forEach((id) => {
    const element = $(id);
    if (element) element.replaceChildren();
  });
  const tools = $("tools-nav-section");
  if (tools) tools.classList.add("hide");
  const profileBody = $("profile-dialog-body");
  if (profileBody) profileBody.replaceChildren();
  const toastElement = $("toast");
  if (toastElement) {
    toastElement.textContent = "";
    toastElement.classList.add("hide");
  }
  if ($("friend-request-dialog")?.open) $("friend-request-dialog").close();
  ["chat-media-viewer", "chat-flash-confirm"].forEach((id) => {
    const dialog = $(id);
    if (!dialog) return;
    if (dialog.open) dialog.close();
    if (id === "chat-media-viewer") {
      dialog.remove();
      return;
    }
    dialog.replaceChildren();
  });
}

function deleteOriginDatabase(name) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve();
    };
    const timer = setTimeout(finish, 1200);
    try {
      const request = indexedDB.deleteDatabase(name);
      request.onsuccess = finish;
      request.onerror = finish;
      request.onblocked = finish;
    } catch {
      finish();
    }
  });
}

function clearLocalStoragePreservingFlashAcknowledgements() {
  // Pending flash ACKs are one-time-consumption tombstones, not reusable
  // media credentials. The conversation visibility flag is a non-sensitive
  // account preference and remains available after logout.
  const keys = [];
  for (let index = 0; index < localStorage.length; index += 1) {
    const key = localStorage.key(index);
    if (key) keys.push(key);
  }
  const now = Date.now();
  keys.forEach((key) => {
    if (key.startsWith(CONVERSATION_SHOW_ALL_STORAGE_PREFIX)) return;
    if (!key.startsWith(FLASH_ACK_STORAGE_PREFIX)) {
      localStorage.removeItem(key);
      return;
    }
    try {
      const stored = JSON.parse(localStorage.getItem(key) || "{}");
      const items = normalizeStoredFlashAcknowledgements(stored, now);
      if (items.length) {
        localStorage.setItem(key, JSON.stringify({ version: 1, items }));
      } else {
        localStorage.removeItem(key);
      }
    } catch {
      localStorage.removeItem(key);
    }
  });
}

async function clearSensitiveBrowserStorage() {
  try {
    clearLocalStoragePreservingFlashAcknowledgements();
  } catch {
    /* Storage can be unavailable in private browsing. */
  }
  try {
    sessionStorage.clear();
  } catch {
    /* Storage can be unavailable in private browsing. */
  }
  const tasks = [];
  try {
    if (window.caches?.keys) {
      tasks.push(
        caches.keys().then((names) => Promise.allSettled(names.map((name) => caches.delete(name))))
      );
    }
  } catch {
    /* Cache Storage is optional. */
  }
  try {
    if (window.indexedDB?.databases) {
      tasks.push(
        indexedDB
          .databases()
          .then((databases) =>
            Promise.allSettled(
              databases
                .map((database) => String(database?.name || ""))
                .filter(Boolean)
                .map(deleteOriginDatabase)
            )
          )
      );
    }
  } catch {
    /* IndexedDB enumeration is not supported by every browser. */
  }
  if (tasks.length) {
    await Promise.race([
      Promise.allSettled(tasks),
      new Promise((resolve) => setTimeout(resolve, 1800)),
    ]);
  }
}

function showLogin(show, clearSecrets = false) {
  const bootScreen = $("screen-boot");
  if (bootScreen) {
    bootScreen.classList.add("hide");
    bootScreen.setAttribute("aria-busy", "false");
  }
  $("screen-login").classList.toggle("hide", !show);
  $("screen-app").classList.toggle("hide", show);
  if (show) document.body.classList.remove("chat-conversation-open");
  if (show) closeDrawer();
  if (clearSecrets) resetLoginInputs();
  if (show) {
    setTimeout(() => {
      const target = S.loginStage === "invite" ? $("invite-code") : $("phone");
      target?.focus();
    }, 0);
  }
}

function applyDependencyMode(data) {
  S.authenticationSource = String(data?.auth_source || "").trim().toLowerCase();
  S.dependencyMode = "provider";
  return false;
}

function applyUser(user) {
  S.user = user || null;
  syncConversationPreferenceAccount();
  syncDismissedConversationAccount();
  syncReadConversationAccount();
  syncConversationProfileAccount();
  const avatar = $("side-avatar");
  if (!user) {
    S.conversationAuthorityProvider = "";
    S.authenticationSource = "";
    S.dependencyMode = "provider";
    avatar.replaceChildren();
    avatar.hidden = true;
    S.proactivePrivateMessageEnabled = false;
    S.directImCredentialsEnabled = false;
    S.messagePolicyReady = false;
    S.messagePolicyGeneration += 1;
    S.messagePolicyFingerprint = "";
    S.messagePolicyRefreshPromise = null;
    S.privateMessagePeers.clear();
    S.matchMessagePeers.clear();
    S.blockedPrivateMessagePeers.clear();
    $("side-name").textContent = "游客";
    $("side-meta").textContent = "尚未登录";
    return;
  }
  const name = user.nickname || user.name || "乐园用户";
  const uid = user.uid || user.id || "—";
  $("side-name").textContent = name;
  $("side-meta").textContent = `UID ${uid} · ${user.is_realname ? "已实名" : "未实名"}`;
  // The raw profile source remains normalized through the same mediaUrl path
  // used by the original sidebar renderer: mediaUrl(user.avatar || user.portrait).
  const src = mediaUrl(validAvatarValue(user.avatar, user.portrait));
  const fallback = mediaUrl(
    validAvatarValue(user.avatar_fallback, user.avatarFallback)
  );
  const currentImage = avatar.querySelector("img");
  if (
    (src || fallback) &&
    currentImage?.getAttribute("src") === (src || fallback) &&
    String(currentImage?.dataset?.avatarFallback || "") === fallback
  ) {
    if (currentImage.complete && currentImage.naturalWidth > 0) avatar.hidden = false;
    return;
  }
  avatar.replaceChildren();
  avatar.hidden = true;
  if (src || fallback) {
    const image = document.createElement("img");
    image.alt = "";
    image.decoding = "async";
    image.referrerPolicy = "no-referrer";
    image.dataset.media = "";
    if (fallback && fallback !== src) image.dataset.avatarFallback = fallback;
    image.addEventListener(
      "error",
      () => {
        rememberFailedAvatarUrl(image.currentSrc || image.src || "");
        const nextFallback = String(image.dataset.avatarFallback || "").trim();
        if (nextFallback && image.dataset.avatarFallbackUsed !== "1") {
          image.dataset.avatarFallbackUsed = "1";
          image.removeAttribute("data-avatar-fallback");
          image.src = nextFallback;
          return;
        }
        avatar.replaceChildren();
        avatar.hidden = true;
      }
    );
    image.addEventListener(
      "load",
      () => {
        avatar.hidden = false;
      },
      { once: true }
    );
    avatar.appendChild(image);
    image.src = src || fallback;
  }
}

function applyCapabilities(
  capabilities,
  { deferMessageReconnect = false } = {}
) {
  if (!capabilities || typeof capabilities !== "object") return false;
  const previousProactive = S.proactivePrivateMessageEnabled;
  const previousDirectCredentials = S.directImCredentialsEnabled;
  const previousNearbyCustomCity = S.nearbyCustomCityEnabled;
  const previousMomentVideoCompat = S.momentVideoCompatEnabled;
  const previousLocalPasswordChange = S.localPasswordChangeEnabled;
  if (Object.prototype.hasOwnProperty.call(capabilities, "proactive_private_message")) {
    S.proactivePrivateMessageEnabled = capabilities.proactive_private_message === true;
  }
  if (Object.prototype.hasOwnProperty.call(capabilities, "direct_im_credentials")) {
    S.directImCredentialsEnabled = capabilities.direct_im_credentials === true;
  }
  if (Object.prototype.hasOwnProperty.call(capabilities, "nearby_custom_city")) {
    S.nearbyCustomCityEnabled = capabilities.nearby_custom_city === true;
  }
  if (Object.prototype.hasOwnProperty.call(capabilities, "moment_video_compat")) {
    S.momentVideoCompatEnabled = capabilities.moment_video_compat === true;
  }
  if (Object.prototype.hasOwnProperty.call(capabilities, "local_password_change")) {
    S.localPasswordChangeEnabled = capabilities.local_password_change === true;
  }
  const proactiveChanged = previousProactive !== S.proactivePrivateMessageEnabled;
  const directCredentialsChanged =
    previousDirectCredentials !== S.directImCredentialsEnabled;
  const nearbyCustomCityChanged = previousNearbyCustomCity !== S.nearbyCustomCityEnabled;
  const momentVideoCompatChanged = previousMomentVideoCompat !== S.momentVideoCompatEnabled;
  const localPasswordChangeChanged =
    previousLocalPasswordChange !== S.localPasswordChangeEnabled;
  if (!proactiveChanged && !directCredentialsChanged && !nearbyCustomCityChanged && !momentVideoCompatChanged && !localPasswordChangeChanged) {
    return false;
  }
  const messageCapabilitiesChanged = proactiveChanged || directCredentialsChanged;
  if (proactiveChanged) {
    clearAllViewCaches();
    syncPrivateMessageControls();
  }
  if (nearbyCustomCityChanged) {
    clearViewCacheKey("nearby");
    clearViewCachePrefix("nearby:");
  }
  if (momentVideoCompatChanged && !S.momentVideoCompatEnabled) {
    cancelMomentVideoCompatibilityWork(document, {
      message: "当前运行模式不支持视频兼容转换",
    });
  }
  if (localPasswordChangeChanged) clearViewCacheKey("me");
  if (messageCapabilitiesChanged) {
    S.messagePolicyGeneration += 1;
  }
  if (
    messageCapabilitiesChanged &&
    S.authenticated &&
    (S.imMode ||
      S.chat ||
      S.imConnecting ||
      S._imConnecting ||
      S.messagePolicyCleanupPromise)
  ) {
    const cleanup = queueMessagePolicyCleanup();
    void cleanup.then(() => {
      if (
        !S.authenticated ||
        deferMessageReconnect ||
        S.messagePolicyCleanupPromise
      ) {
        return;
      }
      resumeMessageChannelAfterPolicyReady();
    });
  }
  return messageCapabilitiesChanged;
}

function clearAgentApiKeyInputs(scope = document) {
  if (!scope || typeof scope.querySelectorAll !== "function") return;
  scope
    .querySelectorAll('form[data-form="agent-connection"] input[name="api_key"]')
    .forEach((input) => {
      input.value = "";
    });
}

function updateAiAgentStatusItem(page, name, tone, label, detail) {
  const item = page?.querySelector?.(`[data-agent-status="${name}"]`);
  if (!item) return;
  item.dataset.tone = tone;
  const strong = item.querySelector("strong");
  const small = item.querySelector("small");
  if (strong) strong.textContent = label;
  if (small) small.textContent = detail;
}

function syncAiAgentReadyControls(page, ready) {
  if (!page) return;
  page.querySelectorAll("[data-agent-ready-control]").forEach((control) => {
    const baseDisabled = control.dataset.agentReadyBaseDisabled === "true";
    control.disabled = !ready || baseDisabled;
  });
}

function aiAgentAutonomyPresentation(autonomy) {
  const title = autonomy.halted
    ? "自动社交 Agent 已安全暂停"
    : autonomy.effective_enabled
      ? "自动社交 Agent 正在运行"
      : autonomy.user_enabled && !autonomy.background_enabled
        ? "已保存，后台服务尚未开启调度"
        : autonomy.user_enabled
          ? "已开启，正在等待运行条件"
          : "由你决定何时开始";
  const missing = [];
  if (!autonomy.system_enabled) missing.push("系统能力未开启");
  if (!autonomy.user_authorized) missing.push("尚未获得管理授权");
  if (!autonomy.background_enabled) missing.push("后台调度未开启");
  if (!S.aiAgentModelReady) missing.push("模型连接未就绪");
  const detail = autonomy.effective_enabled
    ? autonomy.auto_reply_effective
      ? "低风险私聊自动回复已全局生效；新消息优先于发现和主动私信。"
      : "会按已开启能力运行，每次实际操作都会写入对应记录。"
    : missing.length
      ? missing.join("；")
      : "开启后会在安全间隔内自动发现用户并处理互动。";
  const state = autonomy.halted
    ? "已自动停机"
    : autonomy.effective_enabled
      ? "正在运行"
      : autonomy.user_enabled
        ? "等待运行"
        : "未开启";
  return { title, detail, state, warning: autonomy.halted || !autonomy.effective_enabled };
}

function syncAiAgentAutonomyStatusUi(page, autonomy = S.aiAgentAutonomyStatus) {
  const section = page?.querySelector?.("#agent-autonomy-section");
  if (!section || !autonomy) return;
  const presentation = aiAgentAutonomyPresentation(autonomy);
  const state = section.querySelector("[data-agent-autonomy-state]");
  const notice = section.querySelector("[data-agent-autonomy-notice]");
  const title = section.querySelector("[data-agent-autonomy-title]");
  const detail = section.querySelector("[data-agent-autonomy-detail]");
  if (state) state.textContent = presentation.state;
  if (title) title.textContent = presentation.title;
  if (detail) detail.textContent = presentation.detail;
  notice?.classList.toggle("is-warning", presentation.warning);
}

function syncAiAgentAutonomyModelReadiness(page, ready) {
  const current = S.aiAgentAutonomyStatus;
  if (!current) return;
  const execution = S.aiAgentExecutionStatus;
  const executionReady = Boolean(
    execution?.user_enabled === true && execution.selected_actions.length
  );
  const available = Boolean(
    ready &&
      current.system_enabled &&
      current.user_authorized &&
      current.background_enabled &&
      executionReady
  );
  const effectiveEnabled = Boolean(
    current.user_enabled && !current.halted && available && current.allowed_actions.length
  );
  setAiAgentAutonomyStatus({
    autonomy: { ...current, available, effective_enabled: effectiveEnabled },
  });
  syncAiAgentAutonomyStatusUi(page);
}

function aiAgentRunnerEnabledFromPage(page) {
  const input = page?.querySelector?.(
    'form[data-form="agent-settings"] input[name="user_enabled"]'
  );
  return input?.defaultChecked === true;
}

function markAiAgentConnectionReady(form) {
  const page = form?.closest?.(".agent-page");
  const runnerEnabled = aiAgentRunnerEnabledFromPage(page);
  const ready = runnerEnabled;
  S.aiAgentModelReady = ready;
  syncAiAgentReadyControls(page, ready);
  syncAiAgentAutonomyModelReadiness(page, ready);
  updateAiAgentStatusItem(
    page,
    "connection",
    "success",
    "连接可用",
    String(form?.elements?.namedItem("model")?.value || "模型连接已通过测试").trim()
  );
  updateAiAgentStatusItem(
    page,
    "runner",
    ready ? "success" : "neutral",
    ready ? "文字生成已就绪" : "个人运行器未开启",
    ready ? "可用于上下文回复和自然开场白" : "连接已通过测试，可按需开启个人运行器"
  );
}

function markAiAgentConnectionPending(form, { testing = false } = {}) {
  S.aiAgentModelReady = false;
  clearAiAgentPendingExecution();
  const page = form?.closest?.(".agent-page");
  if (!page) return;
  syncAiAgentReadyControls(page, false);
  syncAiAgentAutonomyModelReadiness(page, false);
  form.querySelectorAll('button[type="submit"]').forEach((button) => {
    button.disabled = true;
  });
  updateAiAgentStatusItem(
    page,
    "connection",
    "warning",
    testing ? "正在测试" : "等待测试",
    testing ? "连接已保存，测试完成前相关功能暂不可用" : "连接信息已更新，请完成连接测试"
  );
  updateAiAgentStatusItem(page, "runner", "warning", "暂不可用", "模型连接需要重新确认");
}

function markAiAgentConnectionFailed(form) {
  const page = form?.closest?.(".agent-page");
  S.aiAgentModelReady = false;
  clearAiAgentPendingExecution();
  syncAiAgentReadyControls(page, false);
  syncAiAgentAutonomyModelReadiness(page, false);
  updateAiAgentStatusItem(page, "connection", "danger", "测试失败", "请检查服务地址、模型名称和 API Key");
  const runnerEnabled = aiAgentRunnerEnabledFromPage(page);
  updateAiAgentStatusItem(
    page,
    "runner",
    runnerEnabled ? "warning" : "neutral",
    runnerEnabled ? "等待连接通过" : "个人运行器未开启",
    runnerEnabled ? "个人运行器已开启，但模型连接尚未就绪" : "连接测试成功后再主动开启"
  );
}

function aiAgentConnectionFormChanged(form, values) {
  const valueChanged = (name, fallback = "") => {
    const input = form?.elements?.namedItem(name);
    const next = String(values[name] ?? fallback).trim();
    const initial = String(input?.defaultValue ?? fallback).trim();
    return next !== initial;
  };
  const enabled = form?.elements?.namedItem("enabled");
  return Boolean(
    String(values.api_key || "") ||
      valueChanged("label", "默认连接") ||
      valueChanged("base_url") ||
      valueChanged("model") ||
      Boolean(enabled?.checked) !== Boolean(enabled?.defaultChecked)
  );
}

function commitAiAgentConnectionFormDefaults(form, connection) {
  if (!form || !connection) return;
  [
    ["label", connection.label || "默认连接"],
    ["base_url", connection.base_url || ""],
    ["model", connection.model || ""],
  ].forEach(([name, value]) => {
    const input = form.elements.namedItem(name);
    if (!input) return;
    input.value = String(value);
    input.defaultValue = String(value);
  });
  const enabled = form.elements.namedItem("enabled");
  if (enabled) {
    enabled.checked = connection.enabled === true;
    enabled.defaultChecked = connection.enabled === true;
  }
  const apiKey = form.elements.namedItem("api_key");
  if (apiKey) {
    apiKey.value = "";
    apiKey.defaultValue = "";
    apiKey.required = connection.key_configured !== true;
    apiKey.placeholder = connection.key_configured
      ? "留空表示保留已保存的密钥"
      : "首次配置必须填写";
  }
}

async function refreshAiAgentPageAfterConnection(form) {
  const status = await agentApi("/api/agent/status", { timeout: 7000 });
  setAiAgentAccess(true, status, { redirect: false });
  if (!form?.isConnected || S.route !== "agent" || !$("mine-tab-panel")) return status;
  clearViewCacheKey("agent");
  await switchMineTab("agent", { force: true, pageData: status });
  return status;
}

let aiAgentConfirmationCountdownTimer = 0;

function stopAiAgentConfirmationCountdown() {
  if (aiAgentConfirmationCountdownTimer) {
    clearInterval(aiAgentConfirmationCountdownTimer);
    aiAgentConfirmationCountdownTimer = 0;
  }
}

function clearAiAgentPendingExecution({ clearPanel = true } = {}) {
  stopAiAgentConfirmationCountdown();
  S.aiAgentExecutionGeneration += 1;
  S.aiAgentPendingExecution = null;
  if (!clearPanel) return;
  const panel = $("agent-execution-confirmation");
  if (panel) panel.replaceChildren();
}

function normalizedAiAgentExecutionStatus(status) {
  const source = status?.execution;
  if (
    !source ||
    typeof source !== "object" ||
    source.available !== true ||
    source.admin_granted !== true ||
    source.system_enabled !== true
  ) {
    return null;
  }
  const allowedActions = [...new Set(Array.isArray(source.allowed_actions) ? source.allowed_actions : [])]
    .map((action) => String(action || "").trim())
    .filter((action) => Object.prototype.hasOwnProperty.call(AI_AGENT_EXECUTION_ACTIONS, action));
  const allowedSet = new Set(allowedActions);
  const selectedActions = [...new Set(Array.isArray(source.selected_actions) ? source.selected_actions : [])]
    .map((action) => String(action || "").trim())
    .filter((action) => allowedSet.has(action));
  return Object.freeze({
    available: true,
    admin_granted: true,
    system_enabled: true,
    user_enabled: source.user_enabled === true,
    auto_send_enabled: source.auto_send_enabled === true,
    allowed_actions: Object.freeze(allowedActions),
    selected_actions: Object.freeze(selectedActions),
  });
}

function setAiAgentExecutionStatus(status) {
  const previous = S.aiAgentExecutionStatus;
  const next = normalizedAiAgentExecutionStatus(status);
  const statusChanged =
    previous?.user_enabled !== next?.user_enabled ||
    previous?.auto_send_enabled !== next?.auto_send_enabled ||
    previous?.allowed_actions?.join("\u0000") !== next?.allowed_actions?.join("\u0000") ||
    previous?.selected_actions?.join("\u0000") !== next?.selected_actions?.join("\u0000");
  S.aiAgentExecutionAccessEnabled = Boolean(next);
  S.aiAgentExecutionStatus = next;
  const pending = S.aiAgentPendingExecution;
  const pendingAllowed =
    next?.user_enabled === true &&
    S.aiAgentModelReady &&
    pending?.sessionGeneration === S.sessionGeneration &&
    pending?.executionGeneration === S.aiAgentExecutionGeneration &&
    (pending.kind === "reply_send"
      ? S.aiAgentModelReady &&
        next.auto_send_enabled === true &&
        next.selected_actions.includes("send_private_message")
      : next.selected_actions.includes(pending.action));
  if (statusChanged || (pending && !pendingAllowed)) clearAiAgentPendingExecution();
  if (!next) $("agent-execution-section")?.remove();
}

function normalizedAiAgentAutonomyStatus(status) {
  const source = status?.autonomy;
  if (!source || typeof source !== "object" || source.visible !== true) return null;
  const boundedInteger = (value, fallback, minimum, maximum) => {
    const parsed = Number(value);
    if (!Number.isInteger(parsed)) return fallback;
    return Math.min(maximum, Math.max(minimum, parsed));
  };
  const allowedActions = [...new Set(Array.isArray(source.allowed_actions) ? source.allowed_actions : [])]
    .map((action) => String(action || "").trim())
    .filter((action) => Object.prototype.hasOwnProperty.call(AI_AGENT_EXECUTION_ACTIONS, action));
  const managedTargets = [...new Set(Array.isArray(source.managed_target_uids) ? source.managed_target_uids : [])]
    .map((uid) => String(uid || "").trim())
    .filter((uid) => uid && uid.length <= 128)
    .slice(0, 100);
  const recentTasks = Array.isArray(source.recent_tasks)
    ? source.recent_tasks
        .filter((task) => task && typeof task === "object")
        .slice(0, 12)
        .map((task) => Object.freeze({ ...task }))
    : [];
  const usageSource =
    source.usage_today && typeof source.usage_today === "object" ? source.usage_today : null;
  const usageToday = usageSource
    ? Object.freeze({
        total_actions: boundedInteger(usageSource.total_actions, 0, 0, 1000000),
        reply_actions: boundedInteger(usageSource.reply_actions, 0, 0, 1000000),
        outreach_actions: boundedInteger(usageSource.outreach_actions, 0, 0, 1000000),
        post_actions: boundedInteger(usageSource.post_actions, 0, 0, 1000000),
        relationship_actions: boundedInteger(usageSource.relationship_actions, 0, 0, 1000000),
        browse_actions: boundedInteger(usageSource.browse_actions, 0, 0, 1000000),
        match_actions: boundedInteger(usageSource.match_actions, 0, 0, 1000000),
        failed_actions: boundedInteger(usageSource.failed_actions, 0, 0, 1000000),
        outcome_unknown_actions: boundedInteger(usageSource.outcome_unknown_actions, 0, 0, 1000000),
      })
    : null;
  const legacyDiscoveryIntervalMinutes = boundedInteger(
    source.discovery_interval_minutes,
    30,
    5,
    1440
  );
  const discoveryIntervalSeconds = boundedInteger(
    source.discovery_interval_seconds == null
      ? legacyDiscoveryIntervalMinutes === 30
        ? 10
        : legacyDiscoveryIntervalMinutes * 60
      : source.discovery_interval_seconds,
    10,
    10,
    86400
  );
  return Object.freeze({
    visible: true,
    available: source.available === true,
    system_enabled: source.system_enabled === true,
    user_authorized: source.user_authorized === true,
    background_enabled: source.background_enabled === true,
    user_enabled: source.user_enabled === true,
    effective_enabled: source.effective_enabled === true,
    auto_reply_effective: source.auto_reply_effective === true,
    halted: source.halted === true,
    halted_reason: String(source.halted_reason || "").trim().slice(0, 500),
    auto_reply_enabled: source.auto_reply_enabled === true,
    scheduled_post_enabled: source.scheduled_post_enabled === true,
    managed_relationships_enabled: source.managed_relationships_enabled === true,
    discovery_enabled: source.discovery_enabled === true,
    text_match_enabled: source.text_match_enabled === true,
    proactive_message_enabled: source.proactive_message_enabled === true,
    follow_discovered_enabled: source.follow_discovered_enabled === true,
    friend_request_enabled: source.friend_request_enabled === true,
    allowed_actions: Object.freeze(allowedActions),
    operation_brief: String(source.operation_brief || "").slice(0, 4000),
    managed_target_uids: Object.freeze(managedTargets),
    timezone: String(source.timezone || "UTC").trim().slice(0, 64) || "UTC",
    active_start_minute: boundedInteger(source.active_start_minute, 0, 0, 1439),
    active_end_minute: boundedInteger(source.active_end_minute, 0, 0, 1439),
    minimum_action_interval_seconds: boundedInteger(
      source.minimum_action_interval_seconds,
      30,
      10,
      86400
    ),
    daily_total_limit: boundedInteger(source.daily_total_limit, 20, 1, 200),
    daily_reply_limit: boundedInteger(source.daily_reply_limit, 10, 0, 200),
    daily_post_limit: boundedInteger(source.daily_post_limit, 1, 0, 20),
    daily_relationship_limit: boundedInteger(source.daily_relationship_limit, 5, 0, 100),
    post_interval_minutes: boundedInteger(source.post_interval_minutes, 1440, 60, 10080),
    discovery_interval_seconds: discoveryIntervalSeconds,
    consecutive_failure_limit: boundedInteger(source.consecutive_failure_limit, 3, 1, 20),
    last_discovery_at: String(source.last_discovery_at || ""),
    last_match_at: String(source.last_match_at || ""),
    last_outreach_at: String(source.last_outreach_at || ""),
    recent_tasks: Object.freeze(recentTasks),
    usage_today: usageToday,
  });
}

function setAiAgentAutonomyStatus(status) {
  const next = normalizedAiAgentAutonomyStatus(status);
  S.aiAgentAutonomyStatus = next;
  if (!next) $("agent-autonomy-section")?.remove();
}

function setAiAgentAccess(enabled, status = null, { redirect = true } = {}) {
  S.aiAgentAccessRefreshSeq += 1;
  const nextEnabled = enabled === true;
  const nextChatSuggestionsEnabled =
    nextEnabled && status?.settings?.chat_suggestions_enabled === true;
  const changed = S.aiAgentAccessEnabled !== nextEnabled;
  const chatSuggestionsChanged =
    S.aiAgentChatSuggestionsEnabled !== nextChatSuggestionsEnabled;
  S.aiAgentAccessEnabled = nextEnabled;
  S.aiAgentChatSuggestionsEnabled = nextChatSuggestionsEnabled;
  S.aiAgentModelReady = nextEnabled && status?.settings?.ready === true;
  setAiAgentExecutionStatus(nextEnabled ? status : null);
  setAiAgentAutonomyStatus(nextEnabled ? status : null);
  if (!nextEnabled) {
    S.chatAssistRefreshTimers.forEach((timer) => clearTimeout(timer));
    S.chatAssistRefreshTimers.clear();
    S.chatAssistByPeer.clear();
    S.chatAssistLoadingPeers.clear();
    S.chatAssistGeneratingPeers.clear();
    S.chatAssistRequestTokens.clear();
    S.chatAssistSuggestions.clear();
    document.querySelector("[data-chat-agent-assist]")?.remove();
    clearAgentApiKeyInputs(document);
    clearViewCacheKey("agent");
  } else {
    if (!nextChatSuggestionsEnabled) {
      S.chatAssistGeneratingPeers.clear();
      S.chatAssistSuggestions.clear();
      document.querySelector("[data-chat-agent-assist]")?.remove();
    }
    if ((changed || chatSuggestionsChanged) && S.activePeer) {
      void loadChatAssistStatus(S.activePeer, { force: true });
    }
  }
  if (changed) buildNav();
  if (!nextEnabled && redirect && S.authenticated && S.route === "agent") {
    go("me", { replace: true, force: true });
  }
  return changed;
}

function agentErrorMessage(data, fallback = "模型助手请求未成功") {
  const detail = data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail.trim();
  if (detail && typeof detail === "object") {
    const nested = detail.message || detail.error || detail.detail;
    if (typeof nested === "string" && nested.trim()) return nested.trim();
  }
  if (typeof data?.message === "string" && data.message.trim()) return data.message.trim();
  if (typeof data?.error === "string" && data.error.trim()) return data.error.trim();
  return fallback;
}

async function refreshAiAgentAccess({ redirect = true, signal = null } = {}) {
  const generation = S.sessionGeneration;
  const requestSeq = ++S.aiAgentAccessRefreshSeq;
  if (!S.authenticated) {
    setAiAgentAccess(false, null, { redirect: false });
    return null;
  }
  const responseIsCurrent = () =>
    S.authenticated &&
    generation === S.sessionGeneration &&
    requestSeq === S.aiAgentAccessRefreshSeq;
  try {
    const result = await api("/api/agent/status", {
      authOptional: true,
      timeout: 5000,
      priority: "low",
      signal,
    });
    if (!responseIsCurrent()) return null;
    if (result.status === 200 && result.data?.ok && result.data?.available === true) {
      setAiAgentAccess(true, result.data, { redirect: false });
      return result.data;
    }
    if ([401, 403, 404].includes(result.status)) {
      setAiAgentAccess(false, null, { redirect });
    }
  } catch (error) {
    if (error?.name === "AbortError") throw error;
  }
  return null;
}

async function agentApi(path, options = {}) {
  const result = await api(path, options);
  if (!result.ok || result.data?.ok === false) {
    if ([403, 404].includes(result.status)) {
      setAiAgentAccess(false, null, { redirect: true });
    }
    throw new Error(agentErrorMessage(result.data));
  }
  return result.data;
}

async function agentExecutionApi(path, options = {}) {
  if (!S.aiAgentExecutionAccessEnabled) throw new Error("账号执行功能当前不可用");
  const result = await api(path, options);
  if (!result.ok || result.data?.ok === false) {
    if ([403, 404].includes(result.status)) {
      setAiAgentExecutionStatus(null);
      void refreshAiAgentAccess({ redirect: true }).catch(() => {});
    }
    const requestError = new Error(agentErrorMessage(result.data, "账号执行请求未成功"));
    requestError.status = Number(result.status || 0);
    throw requestError;
  }
  if (result.data?.execution && typeof result.data.execution === "object") {
    setAiAgentExecutionStatus({ execution: result.data.execution });
  }
  return result.data;
}

async function agentAutonomyApi(path, options = {}) {
  if (!S.aiAgentAutonomyStatus?.visible) throw new Error("自动社交 Agent 当前不可用");
  const result = await api(path, options);
  if (!result.ok || result.data?.ok === false) {
    if ([403, 404].includes(result.status)) {
      setAiAgentAutonomyStatus(null);
      void refreshAiAgentAccess({ redirect: false }).catch(() => {});
    }
    const requestError = new Error(agentErrorMessage(result.data, "自动社交 Agent 设置未保存"));
    requestError.status = Number(result.status || 0);
    throw requestError;
  }
  if (result.data?.autonomy && typeof result.data.autonomy === "object") {
    setAiAgentAutonomyStatus({ autonomy: result.data.autonomy });
  }
  return result.data;
}

function newAgentIdempotencyKey() {
  if (typeof window.crypto?.randomUUID === "function") return window.crypto.randomUUID();
  return `agent-${Date.now()}-${Math.random().toString(36).slice(2, 14)}`;
}

function setLoginMode(mode) {
  S.loginMode = mode === "sms" ? "sms" : "password";
  $("password-field").classList.toggle("hide", S.loginMode !== "password");
  $("sms-field").classList.toggle("hide", S.loginMode !== "sms");
  $("login-tabs").querySelectorAll("[data-mode]").forEach((button) => {
    const on = button.dataset.mode === S.loginMode;
    button.classList.toggle("on", on);
    button.setAttribute("aria-selected", String(on));
    button.tabIndex = on ? 0 : -1;
  });
}

function setLoginStage(stage) {
  const inviteStage = stage === "invite";
  S.loginStage = inviteStage ? "invite" : "credentials";
  $("login-credentials-step").classList.toggle("hide", inviteStage);
  $("login-invite-step").classList.toggle("hide", !inviteStage);
  $("login-form").classList.toggle("invite-step", inviteStage);
  $("login-back").classList.toggle("hide", !inviteStage);
  $("login-submit").textContent = inviteStage ? "验证并进入" : "登录";
  $("login-eyebrow").textContent = inviteStage ? "最后一步" : "欢迎回来";
  $("login-title").textContent = inviteStage ? "输入邀请码" : "回到XBLY";
  $("login-subtitle").textContent = inviteStage
    ? "账号验证已完成，通过邀请验证后即可进入。"
    : "发现新朋友，分享此刻的快乐。";
  if (inviteStage) {
    $("invite-code").value = "";
    resetTurnstileChallenge({ hide: true });
    setTimeout(() => $("invite-code").focus(), 0);
  }
}

function mineNavItems() {
  return S.aiAgentAccessEnabled ? [...MINE_NAV, AI_AGENT_NAV] : MINE_NAV;
}

function visiblePrimaryNav() {
  return PRIMARY_NAV.map((item) =>
    item.id === "me" && S.aiAgentAccessEnabled
      ? { ...item, children: [...(item.children || []), AI_AGENT_NAV] }
      : item
  );
}

function navItems() {
  return [
    ...visiblePrimaryNav().flatMap((item) => [item, ...(item.children || [])]),
    ...(S.labEnabled ? [LAB_NAV] : []),
  ];
}

function isRouteAllowed(id) {
  return navItems().some((item) => item.id === id) || Object.prototype.hasOwnProperty.call(LEGACY_RELATION_ROUTES, id);
}

function navParentRoute(id) {
  if (id === "lab" && S.labEnabled) return "me";
  const parent = visiblePrimaryNav().find(
    (item) => item.id === id || (item.children || []).some((child) => child.id === id)
  );
  return parent?.id || id;
}

function navButton(item, bottom = false) {
  const current = item.id === S.route;
  const branchOn = visiblePrimaryNav().some((nav) => nav.id === item.id) && navParentRoute(S.route) === item.id;
  const on = current || branchOn;
  const unread = item.id === "msg" ? `<small class="nav-unread${S.unreadTotal ? "" : " hide"}" data-unread-badge>${esc(
    S.unreadTotal > 99 ? "99+" : S.unreadTotal
  )}</small>` : "";
  if (bottom) {
    return `<button type="button" class="bottom-item${on ? " on" : ""}" data-route="${item.id}" aria-label="${esc(
      item.name
    )}" ${on ? 'aria-current="page"' : ""}>
      <span>${item.name}</span>${unread}
    </button>`;
  }
  return `<button type="button" class="nav-item${item.child ? " child" : ""}${current ? " on" : branchOn ? " branch-on" : ""}" data-route="${item.id}" ${
    current ? 'aria-current="page"' : ""
  }>
    <span>${item.name}</span>${unread}
  </button>`;
}

function navGroup(item) {
  const children = item.children || [];
  return `<div class="nav-group">${navButton(item)}${
    children.length
      ? `<div class="nav-children">${children.map((child) => navButton({ ...child, child: true })).join("")}</div>`
      : ""
  }</div>`;
}

function isMineRoute(id) {
  return mineNavItems().some((item) => item.id === id) || (id === "lab" && S.labEnabled);
}

function mineSubnavHtml(activeRoute = S.route) {
  const visibleMine = mineNavItems();
  const items = S.labEnabled ? [...visibleMine, LAB_NAV] : visibleMine;
  return `<nav class="mine-subnav tab-row ui-scrollbar ui-scrollbar--compact" role="tablist" aria-label="我的功能">${items
    .map((item) => {
      const active = item.id === activeRoute;
      return `<button type="button" id="mine-tab-${item.id}" role="tab" class="tab-chip${active ? " on" : ""}" data-action="mine-tab" data-tab="${item.id}" aria-selected="${String(
        active
      )}" aria-controls="mine-tab-panel" tabindex="${active ? "0" : "-1"}">${esc(item.name)}</button>`;
    })
    .join("")}<button type="button" class="tab-chip mine-subnav-logout" data-action="logout">退出</button></nav>`;
}

function withMineSubnav(route, html) {
  return isMineRoute(route)
    ? `<div class="mine-hub">${mineSubnavHtml(route)}<div id="mine-tab-panel" class="mine-tab-panel" role="tabpanel" aria-labelledby="mine-tab-${esc(
        route
      )}">${html}</div></div>`
    : html;
}

function updateUnreadBadges() {
  document.querySelectorAll("[data-unread-badge]").forEach((badge) => {
    badge.textContent = S.unreadTotal > 99 ? "99+" : String(S.unreadTotal || 0);
    badge.classList.toggle("hide", !S.unreadTotal);
  });
}

function currentMessagePolicyFingerprint() {
  return JSON.stringify({
    proactive: S.proactivePrivateMessageEnabled,
    direct: S.directImCredentialsEnabled,
    allowed: [...S.privateMessagePeers].sort(),
    match: [...S.matchMessagePeers].sort(),
    blocked: [...S.blockedPrivateMessagePeers].sort(),
  });
}

function queueMessagePolicyCleanup() {
  S.messagePolicyCleanupGeneration += 1;
  const previous = S.messagePolicyCleanupPromise;
  const cleanup = Promise.resolve(previous)
    .catch(() => {})
    .then(() => cleanupIM())
    .catch(() => {});
  let tracked;
  tracked = cleanup.finally(() => {
    if (S.messagePolicyCleanupPromise === tracked) {
      S.messagePolicyCleanupPromise = null;
    }
    updateImConnectionStatus();
  });
  S.messagePolicyCleanupPromise = tracked;
  return tracked;
}

function setMessagePolicyReady(ready, fingerprint = "") {
  const next = ready === true;
  const nextFingerprint = next ? String(fingerprint || "") : "";
  const readyChanged = S.messagePolicyReady !== next;
  const policyChanged = next && S.messagePolicyFingerprint !== nextFingerprint;
  if (!readyChanged && !policyChanged) {
    return { readyChanged: false, policyChanged: false };
  }
  S.messagePolicyReady = next;
  S.messagePolicyFingerprint = nextFingerprint;
  S.messagePolicyGeneration += 1;
  syncPrivateMessageControls();
  if (next || !(S.imMode || S.chat || S.imConnecting || S._imConnecting || S.jdLiveConnected || S.jdLivePollPromise)) {
    return { readyChanged, policyChanged };
  }
  S.imLastError = "私聊安全策略暂时不可用，消息通道已暂停";
  queueMessagePolicyCleanup();
  return { readyChanged, policyChanged };
}

function resumeMessageChannelAfterPolicyReady() {
  const sessionGeneration = S.sessionGeneration;
  const policyGeneration = S.messagePolicyGeneration;
  void (async () => {
    while (true) {
      const pending = [S.messagePolicyCleanupPromise, S._imConnecting].filter(
        Boolean
      );
      if (pending.length) await Promise.allSettled(pending);
      if (
        !isCurrentAuthenticatedSession(sessionGeneration) ||
        !S.messagePolicyReady ||
        S.messagePolicyGeneration !== policyGeneration
      ) {
        return;
      }
      if (S.messagePolicyCleanupPromise || S._imConnecting) continue;
      if (S.imConnected || S.imConnecting) return;
      S.imNextReconnectAt = 0;
      void ensureTimConnected({ force: true, background: true });
      return;
    }
  })();
}

function refreshMessagePolicy() {
  if (!S.authenticated) return Promise.resolve({});
  if (S.messagePolicyRefreshPromise) return S.messagePolicyRefreshPromise;
  const sessionGeneration = S.sessionGeneration;
  const task = api("/api/im/message-policy", { timeout: 6000 })
    .then(({ data }) => {
      if (!isCurrentAuthenticatedSession(sessionGeneration)) return {};
      if (data?.ok !== true) {
        if (!S.messagePolicyReady) setMessagePolicyReady(false);
        return {};
      }
      const messageCapabilitiesChanged = applyCapabilities(data.capabilities, {
        deferMessageReconnect: true,
      });
      replaceMessagePolicyAllowedPeers(data.allowed_peers);
      replaceMessagePolicyMatchPeers(data.match_peers);
      replaceBlockedPrivateMessagePeers(data.blocked_peers);
      const transition = setMessagePolicyReady(
        true,
        currentMessagePolicyFingerprint()
      );
      if (
        messageCapabilitiesChanged ||
        transition.readyChanged ||
        transition.policyChanged
      ) {
        resumeMessageChannelAfterPolicyReady();
      }
      return data.capabilities || {};
    })
    .catch(() => {
      if (
        isCurrentAuthenticatedSession(sessionGeneration) &&
        !S.messagePolicyReady
      ) {
        setMessagePolicyReady(false);
      }
      return {};
    })
    .finally(() => {
      if (S.messagePolicyRefreshPromise === task) {
        S.messagePolicyRefreshPromise = null;
      }
    });
  S.messagePolicyRefreshPromise = task;
  return task;
}

function messageSyncAccountId() {
  return String(S.user?.uid || S.user?.id || "").trim();
}

function conversationPreferenceStorageKey(account = messageSyncAccountId()) {
  const normalized = String(account || "").trim();
  return normalized ? `${CONVERSATION_SHOW_ALL_STORAGE_PREFIX}${normalized}` : "";
}

function syncConversationPreferenceAccount() {
  const account = messageSyncAccountId();
  if (account && account === S.conversationPreferenceAccount) return;
  S.conversationPreferenceAccount = account;
  S.showAllConversations = false;
  const key = conversationPreferenceStorageKey(account);
  if (!key) return;
  try {
    S.showAllConversations = localStorage.getItem(key) === "true";
  } catch {
    // Storage can be unavailable; the documented default remains disabled.
  }
}

function persistConversationPreference() {
  const key = conversationPreferenceStorageKey(S.conversationPreferenceAccount);
  if (!key) return;
  try {
    localStorage.setItem(key, S.showAllConversations ? "true" : "false");
  } catch {
    // Keep the in-memory preference for this session when storage is unavailable.
  }
}

async function loadConversationPreference() {
  const account = messageSyncAccountId();
  const sessionGeneration = S.sessionGeneration;
  if (!S.authenticated || !account) return S.showAllConversations;
  try {
    const { status, data } = await api("/api/preferences/conversations", {
      timeout: 5000,
    });
    if (
      sessionGeneration !== S.sessionGeneration ||
      account !== messageSyncAccountId()
    ) {
      return S.showAllConversations;
    }
    if (
      status === 200 &&
      data?.ok === true &&
      typeof data.show_all_conversations === "boolean"
    ) {
      S.showAllConversations = data.show_all_conversations;
      persistConversationPreference();
    }
  } catch {
    // The account-scoped local value is only a fallback while the server is unavailable.
  }
  return S.showAllConversations;
}

function conversationActivityCutoff(now = Date.now()) {
  return Math.max(0, Number(now || Date.now()) - CONVERSATION_RECENT_WINDOW_MS);
}

function conversationSummaryQuery(prefix = "&") {
  if (S.showAllConversations) return "";
  return `${prefix}since=${encodeURIComponent(new Date(conversationActivityCutoff()).toISOString())}`;
}

function conversationInSelectedRange(item) {
  if (S.showAllConversations) return true;
  const timestamp = conversationTimestamp(item);
  return timestamp > 0 && timestamp >= conversationActivityCutoff();
}

function conversationProfileStorageKey(account = messageSyncAccountId()) {
  const normalized = String(account || "").trim();
  return normalized ? `bbw:im:conversation-profiles:${normalized}` : "";
}

function persistConversationProfiles() {
  const key = conversationProfileStorageKey(S.conversationProfileCacheAccount);
  if (!key) return;
  const items = [...S.conversationProfilesByUid.entries()]
    .map(([peer, profile]) => ({
      peer,
      nickname: String(profile?.nickname || profile?.name || "").trim(),
      avatar: validAvatarValue(profile?.avatar, profile?.portrait),
      avatar_fallback: validAvatarValue(
        profile?.avatar_fallback,
        profile?.avatarFallback
      ),
      fetchedAt: Number(S.conversationProfileFetchedAt.get(peer) || 0),
    }))
    .filter((item) => item.peer && item.fetchedAt && conversationProfileResolved(item, item.peer))
    .sort((left, right) => left.fetchedAt - right.fetchedAt)
    .slice(-CONVERSATION_PROFILE_CACHE_LIMIT);
  try {
    const payload = { version: CONVERSATION_PROFILE_CACHE_VERSION, items };
    sessionStorage.setItem(key, JSON.stringify(payload));
  } catch {
    // Private browsing can disable sessionStorage; memory caching still works.
  }
}

function syncConversationProfileAccount() {
  const account = messageSyncAccountId();
  if (account === S.conversationProfileCacheAccount) return;
  resetConversationAvatarFailures();
  S.conversationProfilesByUid.clear();
  S.conversationProfileFetchedAt.clear();
  S.conversationProfileLoadingUids.clear();
  S.conversationProfileCacheAccount = account;
  const key = conversationProfileStorageKey(account);
  if (!key) return;
  try {
    const payload = JSON.parse(sessionStorage.getItem(key) || "{}");
    if (Number(payload?.version || 0) !== CONVERSATION_PROFILE_CACHE_VERSION) return;
    const items = Array.isArray(payload?.items) ? payload.items : [];
    const now = Date.now();
    items.slice(-CONVERSATION_PROFILE_CACHE_LIMIT).forEach((item) => {
      const peer = String(item?.peer || "").trim();
      const fetchedAt = Number(item?.fetchedAt || 0);
      if (!peer || !fetchedAt || now - fetchedAt >= CONVERSATION_PROFILE_TTL_MS) return;
      const profile = normalizedConversationProfile(item, peer);
      if (!profile) return;
      S.conversationProfilesByUid.set(peer, profile);
      S.conversationProfileFetchedAt.set(peer, fetchedAt);
    });
  } catch {
    // Ignore malformed or unavailable browser storage.
  }
}

function dismissedConversationStorageKey(account = messageSyncAccountId()) {
  const normalized = String(account || "").trim();
  return normalized ? `bbw:im:dismissed-conversations:${normalized}` : "";
}

function persistDismissedConversationPeers() {
  const key = dismissedConversationStorageKey(S.dismissedConversationAccount);
  if (!key) return;
  try {
    localStorage.setItem(
      key,
      JSON.stringify([...S.dismissedConversationPeers.entries()].slice(-CONVERSATION_DISMISS_LIMIT))
    );
  } catch {
    // Private browsing can disable localStorage; the in-memory dismissal still works.
  }
}

function syncDismissedConversationAccount() {
  const account = messageSyncAccountId();
  if (account === S.dismissedConversationAccount) return;
  S.conversationDeleteTimers.forEach((timer) => clearTimeout(timer));
  S.conversationDeleteTimers.clear();
  S.conversationSwipeGesture = null;
  clearConversationBatchDeleteConfirmation();
  S.conversationBatchMode = false;
  S.selectedConversationPeers.clear();
  S.dismissedConversationPeers.clear();
  S.dismissedConversationAccount = account;
  const key = dismissedConversationStorageKey(account);
  if (!key) return;
  try {
    const stored = JSON.parse(localStorage.getItem(key) || "[]");
    if (!Array.isArray(stored)) return;
    stored.slice(-CONVERSATION_DISMISS_LIMIT).forEach((entry) => {
      if (!Array.isArray(entry) || entry.length < 2) return;
      const peer = String(entry[0] || "").trim();
      const hiddenThrough = Number(entry[1]);
      if (peer && Number.isFinite(hiddenThrough) && hiddenThrough >= 0) {
        S.dismissedConversationPeers.set(peer, hiddenThrough);
      }
    });
  } catch {
    // Ignore malformed or unavailable browser storage.
  }
}

function dismissConversationPeers(items) {
  let changed = false;
  (Array.isArray(items) ? items : []).forEach((item) => {
    const peer = conversationPeer(item);
    if (!peer) return;
    const latest = conversationTimestamp(item);
    S.dismissedConversationPeers.set(peer, latest > 0 ? latest : Date.now());
    changed = true;
  });
  if (changed) persistDismissedConversationPeers();
  return changed;
}

function restoreDismissedConversationPeer(peer) {
  const target = String(peer || "").trim();
  if (!target || !S.dismissedConversationPeers.delete(target)) return false;
  persistDismissedConversationPeers();
  return true;
}

const CONVERSATION_READ_LIMIT = 1000;

function readConversationStorageKey(account = messageSyncAccountId()) {
  const normalized = String(account || "").trim();
  return normalized ? `bbw:im:read-conversations:${normalized}` : "";
}

function persistReadConversationPeers() {
  const account = S.readConversationAccount || messageSyncAccountId();
  const key = readConversationStorageKey(account);
  if (!key) return;
  if (!S.readConversationAccount) S.readConversationAccount = account;
  try {
    const seqMap = S.readConversationSequences;
    const rows = [...S.readConversationPeers.entries()].slice(-CONVERSATION_READ_LIMIT).map(([peer, ts]) => {
      const seq = Number(seqMap?.get?.(peer) || 0);
      return seq > 0 ? [peer, ts, seq] : [peer, ts];
    });
    localStorage.setItem(key, JSON.stringify(rows));
  } catch {
    // Private browsing can disable localStorage; the in-memory watermark still works.
  }
}

function syncReadConversationAccount() {
  const account = messageSyncAccountId();
  if (account === S.readConversationAccount) return;
  S.readConversationPeers.clear();
  S.readConversationSequences?.clear?.();
  S.readConversationAccount = account;
  const key = readConversationStorageKey(account);
  if (!key) return;
  try {
    const stored = JSON.parse(localStorage.getItem(key) || "[]");
    if (!Array.isArray(stored)) return;
    stored.slice(-CONVERSATION_READ_LIMIT).forEach((entry) => {
      if (!Array.isArray(entry) || entry.length < 2) return;
      const peer = String(entry[0] || "").trim();
      const readThrough = Number(entry[1]);
      if (peer && Number.isFinite(readThrough) && readThrough > 0) {
        S.readConversationPeers.set(peer, readThrough);
      }
      if (entry.length >= 3) {
        const readSeq = Number(entry[2]);
        if (peer && Number.isFinite(readSeq) && readSeq > 0) {
          (S.readConversationSequences || (S.readConversationSequences = new Map())).set(peer, readSeq);
        }
      }
    });
  } catch {
    // Ignore malformed or unavailable browser storage.
  }
}

function conversationReadThroughTimestamp(item) {
  const raw = item?.read_through_at ?? item?.readThroughAt ?? 0;
  const numeric = Number(raw);
  if (Number.isFinite(numeric) && numeric > 0) {
    return String(Math.trunc(numeric)).length === 10 ? numeric * 1000 : numeric;
  }
  const parsed = Date.parse(String(raw || ""));
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
}

function rememberConversationReadThrough(peer, timestamp) {
  const target = String(peer || "").trim();
  if (!target) return 0;
  const candidate = Math.max(0, Number(timestamp) || 0);
  const previous = Number(S.readConversationPeers.get(target) || 0);
  const next = Math.max(previous, candidate);
  if (next <= 0) return previous;
  if (next !== previous || !S.readConversationPeers.has(target)) {
    S.readConversationPeers.set(target, next);
    persistReadConversationPeers();
  }
  return next;
}

function forgetConversationReadThrough(peer) {
  const target = String(peer || "").trim();
  if (!target) return false;
  const removedTs = S.readConversationPeers.delete(target);
  const removedSeq = Boolean(S.readConversationSequences?.delete?.(target));
  if (!removedTs && !removedSeq) return false;
  persistReadConversationPeers();
  return true;
}

function latestLoadedPeerMessageSequence(peer) {
  const target = String(peer || "").trim();
  if (!target || !Array.isArray(S.imMessages)) return 0;
  let latest = 0;
  for (let i = 0; i < S.imMessages.length; i += 1) {
    const msg = S.imMessages[i];
    if (String(msg?.peer || "") !== target) continue;
    const seq =
      typeof conversationSequenceValue === "function"
        ? conversationSequenceValue(msg?.sequence)
        : Number(msg?.sequence || 0) || 0;
    if (Number.isFinite(seq) && seq > latest) latest = seq;
  }
  return latest;
}

function latestLoadedPeerMessageTimestamp(peer) {
  const target = String(peer || "").trim();
  if (!target || !Array.isArray(S.imMessages)) return 0;
  let latest = 0;
  for (let i = 0; i < S.imMessages.length; i += 1) {
    const msg = S.imMessages[i];
    if (String(msg?.peer || "") !== target) continue;
    const ts = Number(msg?.timestamp || 0);
    if (Number.isFinite(ts) && ts > latest) latest = ts;
  }
  return latest;
}

function ensureMessageSyncChannel() {
  if (S.messageSyncChannel || typeof BroadcastChannel === "undefined") return S.messageSyncChannel;
  const channel = new BroadcastChannel("bbw-message-summary");
  channel.onmessage = (event) => {
    const payload = event?.data;
    if (
      !S.authenticated ||
      !payload ||
      payload.type !== "conversations" ||
      String(payload.account || "") !== messageSyncAccountId() ||
      Boolean(payload.showAll) !== S.showAllConversations ||
      !Array.isArray(payload.items)
    ) {
      return;
    }
    S.messageLastSummarySyncAt = Math.max(
      S.messageLastSummarySyncAt,
      Number(payload.updatedAt || Date.now())
    );
    applyConversationSummaries(payload.items, { broadcast: false });
  };
  S.messageSyncChannel = channel;
  return channel;
}

function closeMessageSyncChannel() {
  try {
    S.messageSyncChannel?.close();
  } catch {
    // Best-effort cross-tab cleanup.
  }
  S.messageSyncChannel = null;
}

function conversationMessageRevision(item) {
  if (!item) return "";
  return [
    conversationTimestamp(item),
    item.activity_sequence ?? item.activitySequence ?? item.msg_sequence ?? item.msgSeq ?? item.MsgSeq,
    item.preview_sequence ?? item.previewSequence ?? item.last_message_sequence,
  ]
    .map((value) => String(value ?? ""))
    .join("\u001f");
}

function applyConversationSummaries(
  items,
  { broadcast = false, authority = "live", observedAt = Date.now() } = {}
) {
  const activePeer = S.route === "msg" ? String(S.activePeer || "").trim() : "";
  const previousActive = activePeer
    ? S.conversations.find((item) => conversationPeer(item) === activePeer)
    : null;
  const previousRevision = conversationMessageRevision(previousActive);
  const prepared = (Array.isArray(items) ? items : [])
    .map((item) => normalizeConversationSummary(item, { authority, observedAt }))
    .filter(conversationInSelectedRange);
  S.conversations = mergeConversationSources(prepared, S.conversations);
  const nextActive = activePeer
    ? S.conversations.find((item) => conversationPeer(item) === activePeer)
    : null;
  const nextRevision = conversationMessageRevision(nextActive);
  recalculateUnreadTotal();
  refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
  void hydrateConversationProfiles();
  if (authority === "live") void hydrateStaleConversationPreviews();
  if (
    authority === "live" &&
    activePeer &&
    nextRevision &&
    nextRevision !== previousRevision
  ) {
    S.messageLastPeerSyncAt = Date.now();
    S.messageLastPeerSyncPeer = activePeer;
    void loadConversationMessages(activePeer, { force: true });
  }
  if (broadcast) {
    const channel = ensureMessageSyncChannel();
    try {
      channel?.postMessage({
        type: "conversations",
        account: messageSyncAccountId(),
        showAll: S.showAllConversations,
        updatedAt: Date.now(),
        items: S.conversations.slice(0, 200),
      });
    } catch {
      // This tab still has the authoritative result.
    }
  }
  return S.conversations;
}

async function loadConversationPreview(peer, activityTimestamp, { refreshList = true } = {}) {
  const target = String(peer || "").trim();
  const activity = Math.max(0, Number(activityTimestamp || 0));
  const generation = S.sessionGeneration;
  if (!target || !activity || S.conversationPreviewLoadingPeers.has(target)) return false;
  S.conversationPreviewLoadingPeers.add(target);
  try {
    const around = Math.floor(activity / 1000);
    const { data } = await api(
      `/api/im/messages?peer=${encodeURIComponent(target)}&summary=1&at=${encodeURIComponent(around)}`,
      { timeout: 8000 }
    );
    const me = String(S.user?.uid || S.user?.id || "");
    const latest = itemsOf(data)
      .map((item) => timMessageEntry({ ...item, source: item?.source || "http" }, target, me))
      .sort(compareMessageOrder)
      .at(-1);
    if (!S.authenticated || generation !== S.sessionGeneration) return false;
    S.conversationPreviewFetchedAt.set(target, Date.now());
    if (!latest) return false;
    const previewTimestamp = Number(latest.timestamp || 0);
    const index = S.conversations.findIndex((item) => conversationPeer(item) === target);
    const current = S.conversations[index];
    if (
      index < 0 ||
      compareConversationPreviewRevision(
        {
          preview_timestamp: previewTimestamp,
          preview_sequence: latest.sequence,
          source: latest.source,
          provider: latest.provider,
          message_id: latest.id,
        },
        current
      ) < 0
    ) {
      return false;
    }
    const preview = messagePreview(latest);
    const updated = {
      ...current,
      last_message: preview,
      content: preview,
      preview_timestamp: previewTimestamp,
      preview_sequence: latest.sequence || "",
      preview_source: "tim_rest",
      preview_authoritative: true,
      preview_timestamp_inferred: false,
    };
    updated.preview_stale = conversationPreviewNeedsRefresh(updated, updated);
    S.conversations[index] = updated;
    if (refreshList) {
      refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
    }
    return true;
  } catch {
    if (generation === S.sessionGeneration) {
      S.conversationPreviewFetchedAt.set(target, Date.now());
    }
    return false;
  } finally {
    if (generation === S.sessionGeneration) {
      S.conversationPreviewLoadingPeers.delete(target);
    }
  }
}

async function hydrateStaleConversationPreviews() {
  if (!S.authenticated || document.hidden) return [];
  if (S.conversationPreviewHydrationPromise) return S.conversationPreviewHydrationPromise;
  const generation = S.sessionGeneration;
  const task = (async () => {
    const results = [];
    let changed = false;
    while (
      S.authenticated &&
      generation === S.sessionGeneration &&
      !document.hidden
    ) {
      const now = Date.now();
      const available = Math.max(0, 2 - S.conversationPreviewLoadingPeers.size);
      if (!available) break;
      const candidates = S.conversations
        .filter(conversationInSelectedRange)
        .filter((item) => {
          const peer = conversationPeer(item);
          return (
            peer &&
            item.preview_stale === true &&
            !S.conversationPreviewLoadingPeers.has(peer) &&
            now - Number(S.conversationPreviewFetchedAt.get(peer) || 0) >= CONVERSATION_PREVIEW_REFRESH_MS
          );
        })
        .slice(0, available);
      if (!candidates.length) break;
      const batch = await Promise.allSettled(
        candidates.map((item) =>
          loadConversationPreview(conversationPeer(item), conversationTimestamp(item), {
            refreshList: false,
          })
        )
      );
      changed ||= batch.some((result) => result.status === "fulfilled" && result.value === true);
      results.push(...batch);
    }
    if (changed && S.route === "msg" && generation === S.sessionGeneration) {
      refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
    }
    return results;
  })().finally(() => {
    if (S.conversationPreviewHydrationPromise === task) {
      S.conversationPreviewHydrationPromise = null;
    }
  });
  S.conversationPreviewHydrationPromise = task;
  return task;
}

function refreshEmptyConversationState() {
  if (S.route !== "msg" || !S.authenticated || S.conversations.length) return;
  const list = $("conversation-list");
  if (list) renderConversationList(list);
}

function loadArchivedConversationSummary({ force = false } = {}) {
  const now = Date.now();
  if (S.conversationArchivePromise) return S.conversationArchivePromise;
  if (!force && now - S.conversationArchiveLoadedAt < ARCHIVED_CONVERSATION_TTL_MS) {
    return Promise.resolve(S.conversations);
  }
  const showAllAtRequest = S.showAllConversations;
  const task = api(`/api/archive/conversations?limit=100${conversationSummaryQuery("&")}`, { timeout: 5000 })
    .then((result) => {
      if (showAllAtRequest !== S.showAllConversations) return S.conversations;
      const { data } = requireApiSuccess(result, "归档列表暂时不可用");
      S.conversationArchiveLoadedAt = Date.now();
      return applyConversationSummaries(itemsOf(data), { authority: "archive" });
    })
    .catch(() => S.conversations)
    .finally(() => {
      if (S.conversationArchivePromise !== task) return;
      S.conversationArchivePromise = null;
      refreshEmptyConversationState();
    });
  S.conversationArchivePromise = task;
  refreshEmptyConversationState();
  return task;
}

function refreshConversationSummary({ force = false } = {}) {
  const now = Date.now();
  if (S.conversationRefreshPromise) return S.conversationRefreshPromise;
  if (now < S.conversationNextRefreshAt) return Promise.resolve(S.conversations);
  if (!force && now - S.conversationLastRefreshAt < CONVERSATION_REFRESH_MIN_MS) {
    return Promise.resolve(S.conversations);
  }
  const showAllAtRequest = S.showAllConversations;
  const task = api(`/api/im/conversations?page=1${conversationSummaryQuery("&")}`, { timeout: 8000 })
    .then((result) => {
      if (showAllAtRequest !== S.showAllConversations) return S.conversations;
      const { data } = requireApiSuccess(result, "聊天列表暂时不可用");
      const rows = itemsOf(data);
      const providerTag = `${String(data?.provider || "").toLowerCase()}|${String(data?.source || "").toLowerCase()}`;
      if (
        providerTag.includes("jd-chat") ||
        providerTag.includes("jd_chat") ||
        rows.some((row) => {
          const tag = `${String(row?.provider || "").toLowerCase()}|${String(row?.source || "").toLowerCase()}`;
          return tag.includes("jd-chat") || tag.includes("jd_chat");
        })
      ) {
        S.conversationAuthorityProvider = "jd-chat";
      }
      const hadPriorRefresh = S.conversationLastRefreshAt > 0;
      const prevUnreadByPeer = new Map();
      const prevTimestampByPeer = new Map();
      const prevSequenceByPeer = new Map();
      S.conversations.forEach((item) => {
        const peer = conversationPeer(item);
        if (!peer) return;
        prevUnreadByPeer.set(peer, conversationUnreadCount(item));
        prevTimestampByPeer.set(peer, conversationTimestamp(item));
        prevSequenceByPeer.set(
          peer,
          typeof conversationActivitySequence === "function" ? conversationActivitySequence(item) : 0
        );
      });
      S.conversationLastRefreshAt = Date.now();
      S.conversationNextRefreshAt = 0;
      const merged = applyConversationSummaries(rows, {
        authority: "live",
        observedAt: Date.now(),
        broadcast: true,
      });
      if (!hadPriorRefresh) {
        merged.forEach((item) => {
          const peer = conversationPeer(item);
          if (peer && conversationUnreadCount(item) > 0) {
            S.incomingNotifiedWatermarks?.set?.(peer, Math.max(
              Number(S.incomingNotifiedWatermarks?.get?.(peer) || 0),
              conversationTimestamp(item) || Date.now()
            ));
            const initSeq = typeof conversationActivitySequence === "function"
              ? conversationActivitySequence(item)
              : 0;
            if (initSeq > 0) {
              S.incomingNotifiedSequences?.set?.(
                peer,
                Math.max(Number(S.incomingNotifiedSequences?.get?.(peer) || 0), initSeq)
              );
            }
          }
        });
      } else {
        let newestCandidate = null;
        merged.forEach((item) => {
          const peer = conversationPeer(item);
          const unread = conversationUnreadCount(item);
          const ts = conversationTimestamp(item);
          const seq = typeof conversationActivitySequence === "function"
            ? conversationActivitySequence(item)
            : 0;
          const prevUnread = Number(prevUnreadByPeer.get(peer) || 0);
          const prevWatermark = Math.max(
            Number(prevTimestampByPeer.get(peer) || 0),
            Number(S.incomingNotifiedWatermarks?.get?.(peer) || 0)
          );
          const prevSeqWatermark = Math.max(
            Number(prevSequenceByPeer.get(peer) || 0),
            Number(S.incomingNotifiedSequences?.get?.(peer) || 0)
          );
          const newerBySeq = seq > 0 && seq > prevSeqWatermark;
          if (
            !peer ||
            unread <= prevUnread ||
            isVisibleActiveConversation(peer) ||
            (!newerBySeq && prevWatermark > 0 && ts > 0 && ts <= prevWatermark) ||
            (!newerBySeq && prevWatermark > 0 && ts <= 0)
          ) {
            return;
          }
          if (
            !newestCandidate ||
            (seq > 0 && newestCandidate.seq > 0 ? seq >= newestCandidate.seq : ts >= newestCandidate.ts)
          ) {
            const display = applyCachedConversationProfile(item);
            newestCandidate = {
              peer,
              name: conversationDisplayName(display),
              preview: conversationPreview(display),
              ts,
              seq,
            };
          }
        });
        if (newestCandidate) {
          notifyIncomingMessage({
            peer: newestCandidate.peer,
            name: newestCandidate.name,
            preview: newestCandidate.preview,
            timestamp: newestCandidate.ts,
            sequence: newestCandidate.seq,
          });
        }
      }
      return merged;
    })
    .catch((error) => {
      if (S.conversationRefreshPromise !== task || error?.name === "AbortError" ||
          !S.authenticated || showAllAtRequest !== S.showAllConversations) return S.conversations;
      S.conversationNextRefreshAt = Date.now() + Math.max(
        CONVERSATION_REFRESH_ERROR_MS,
        Number(error?.retryAfterMs || 0)
      );
      // The sync cycle already requested the archive in parallel. Reuse that request or its TTL.
      return S.conversations.length ? S.conversations : loadArchivedConversationSummary();
    })
    .finally(() => {
      if (S.conversationRefreshPromise !== task) return;
      S.conversationRefreshPromise = null;
      refreshEmptyConversationState();
    });
  S.conversationRefreshPromise = task;
  refreshEmptyConversationState();
  return task;
}

function resetJdLiveMessages() {
  S.jdLiveGeneration += 1;
  S.jdLiveCursor = "";
  S.jdLiveControlCursor = "";
  S.jdLivePollPromise = null;
  S.jdLiveNextPollAt = 0;
  S.jdLiveConnected = false;
  S.jdLiveGap = false;
  S.jdLivePolicyRefreshAt = 0;
  S.imHistoryGapPeers?.clear?.();
  S.incomingNotifiedWatermarks?.clear?.();
  S.incomingNotifiedSequences?.clear?.();
}

function applyJdLiveMessages(rows) {
  const me = String(S.user?.uid || S.user?.id || "");
  const hadLiveCursor = Boolean(S.jdLiveCursor);
  const changedPeers = new Set();
  const activeReadPeers = new Set();
  let latestIncomingNotice = null;
  (Array.isArray(rows) ? rows : []).slice(0, 50).forEach((message) => {
    const sender = String(message?.from || "");
    const recipient = String(message?.to || "");
    if (!me || (sender !== me && recipient !== me) || sender === recipient) return;
    const peer = sender === me ? recipient : sender;
    if (!canStartPrivateChat(peer)) return;
    const entry = timMessageEntry(message, peer, me);
    const duplicate = S.imMessages.some((previous) =>
      String(previous.peer || "") === peer && messagesReferToSameMessage(previous, entry)
    );
    const active = isVisibleActiveConversation(peer);
    const conversation = ensureConversationForPeer(peer);
    const priorTimestamp = conversation ? conversationTimestamp(conversation) : 0;
    const priorUnread = conversation ? conversationUnreadCount(conversation) : 0;
    const priorAuthoritativeZero = Boolean(
      conversation &&
      conversationUnreadAuthoritative(conversation) &&
      priorUnread === 0 &&
      priorTimestamp > 0
    );
    addImMessage(entry.text, entry.type, peer, entry);
    if (conversation) {
      const readThrough = Math.max(
        Number(S.readConversationPeers.get(peer) || 0),
        typeof conversationReadThroughTimestamp === "function"
          ? conversationReadThroughTimestamp(conversation)
          : 0,
        priorAuthoritativeZero ? priorTimestamp : 0
      );
      const entryTimestamp = Number(entry.timestamp || 0);
      const priorSequence =
        typeof conversationActivitySequence === "function"
          ? conversationActivitySequence(conversation)
          : 0;
      const entrySequence =
        typeof conversationSequenceValue === "function"
          ? conversationSequenceValue(entry.sequence)
          : Number(entry.sequence || 0) || 0;
      conversation.source = "jd_chat";
      conversation.provider = "jd-chat";
      conversation.jd_unread_authoritative = true;
      conversation.timestamp = Math.max(priorTimestamp, entryTimestamp);
      if (entrySequence >= priorSequence && entrySequence > 0) {
        conversation.activity_sequence = String(entrySequence);
      }
      const newerByJdSequence = priorSequence > 0 && entrySequence > priorSequence;
      if (!duplicate && entry.type !== "mine") {
        if (active) {
          conversation.unread_count = 0;
          conversation.unread = 0;
          conversation.unread_observed_at = Date.now();
          conversation.unread_authoritative = true;
          activeReadPeers.add(peer);
        } else if (entryTimestamp > readThrough || newerByJdSequence) {
          if (typeof forgetConversationReadThrough === "function") {
            forgetConversationReadThrough(peer);
          } else {
            S.readConversationPeers.delete(peer);
            S.readConversationSequences?.delete?.(peer);
          }
          conversation.read_through_at = "";
          conversation.unread_count = priorUnread + 1;
          conversation.unread = conversation.unread_count;
          conversation.unread_observed_at = Date.now();
          conversation.unread_authoritative = true;
          if (hadLiveCursor) {
            latestIncomingNotice = {
              peer,
              name: String(conversation.nickname || ""),
              preview: String(entry.preview || entry.text || "发来一条新消息"),
              timestamp: entryTimestamp,
              sequence: entrySequence,
            };
          }
        }
      }
      updateConversationPreviewFromMessages(peer);
    }
    // The server committed this event before releasing the polling cursor.
    // Do not issue an additional browser archive write for the same JD event.
    if (!duplicate) {
      changedPeers.add(peer);
      invalidateChatAssistSuggestion(peer);
      scheduleChatAssistRefresh(peer, 800);
    }
  });
  activeReadPeers.forEach((peer) => {
    if (typeof markConversationRead === "function") {
      markConversationRead(peer);
    } else {
      const current = S.conversations.find((item) => String(item?.peer_id || item?.conversation_user || "") === peer);
      rememberConversationReadThrough(peer, Math.max(conversationTimestamp(current), latestLoadedPeerMessageTimestamp(peer)));
    }
  });
  if (changedPeers.size) {
    S.conversations.sort((a, b) => {
      if (
        typeof isJdConversationRevisionItem === "function" &&
        typeof conversationActivitySequence === "function"
      ) {
        const aSeq = isJdConversationRevisionItem(a) ? conversationActivitySequence(a) : 0;
        const bSeq = isJdConversationRevisionItem(b) ? conversationActivitySequence(b) : 0;
        if (aSeq > 0 && bSeq > 0 && aSeq !== bSeq) return bSeq - aSeq;
      }
      return conversationTimestamp(b) - conversationTimestamp(a);
    });
    recalculateUnreadTotal();
    refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
    if (latestIncomingNotice && typeof notifyIncomingMessage === "function") {
      notifyIncomingMessage(latestIncomingNotice);
    }
  }
}

function applyJdLiveControls(data) {
  const receiptPeers = Array.isArray(data?.read_receipt_peers) ? data.read_receipt_peers : [];
  const revokedRows = Array.isArray(data?.revoked_messages) ? data.revoked_messages : [];
  if (receiptPeers.length && Array.isArray(S.imMessages)) {
    const peerSet = new Set(
      receiptPeers.map((item) => String(item || "").trim()).filter(Boolean)
    );
    if (peerSet.size) {
      const observedAt = Date.now();
      const changedEntries = [];
      S.imMessages = S.imMessages.map((entry) => {
        if (entry?.type !== "mine" || !peerSet.has(String(entry?.peer || ""))) return entry;
        if (entry.peerRead === true) return entry;
        const next = {
          ...entry,
          peerRead: true,
          readState: "read",
          readAt: Number(entry.readAt || 0) || observedAt,
        };
        changedEntries.push(next);
        return next;
      });
      if (changedEntries.length) {
        if (typeof refreshChatMessageEntries !== "function" || !refreshChatMessageEntries(changedEntries)) {
          if (typeof refreshChatLog === "function") refreshChatLog();
        }
      }
    }
  }
  if (revokedRows.length && Array.isArray(S.imMessages)) {
    revokedRows.slice(0, 50).forEach((row) => {
      const peer = String(row?.peer || "").trim();
      const targetId = String(row?.message_id || row?.id || "").trim();
      if (!peer || !targetId) return;
      const existing = S.imMessages.find(
        (entry) =>
          String(entry?.peer || "") === peer &&
          (String(entry?.id || "") === targetId || String(entry?.msgKey || "") === targetId)
      );
      if (existing) {
        if (!existing.revoked && typeof markLocalMessageRevoked === "function") {
          markLocalMessageRevoked(existing);
        }
      } else if (!S.imMessageLoadedPeers?.has?.(peer) && typeof queuePendingMessageRevocation === "function") {
        queuePendingMessageRevocation({
          id: targetId,
          msgKey: targetId,
          peer,
          type: String(row?.from || "") === String(S.user?.uid || S.user?.id || "") ? "mine" : "other",
          kind: "text",
          text: "",
          recalledText: "",
          media: {},
          flashId: "",
          revoked: true,
          source: "jd_chat",
          provider: "jd-chat",
          preview: "[消息已撤回]",
          timestamp: Date.now(),
        });
      }
    });
  }
}

function pollJdLiveMessages({ force = false, allowHidden = false } = {}) {
  if (!S.authenticated || !S.messagePolicyReady || (document.hidden && !allowHidden)) return Promise.resolve(false);
  if (S.jdLivePollPromise) return S.jdLivePollPromise;
  if (!force && Date.now() < S.jdLiveNextPollAt) return Promise.resolve(false);
  const session = S.sessionGeneration;
  const policy = S.messagePolicyGeneration;
  const generation = S.jdLiveGeneration;
  const account = messageSyncAccountId();
  const current = () => isCurrentAuthenticatedSession(session) && S.messagePolicyReady &&
    S.messagePolicyGeneration === policy && S.jdLiveGeneration === generation &&
    messageSyncAccountId() === account;
  S.jdLiveNextPollAt = Date.now() + 5000;
  const controlParam = S.jdLiveControlCursor
    ? `&control_cursor=${encodeURIComponent(S.jdLiveControlCursor)}`
    : "";
  let task;
  task = api(`/api/im/live?cursor=${encodeURIComponent(S.jdLiveCursor)}${controlParam}`, { timeout: 8000 })
    .then(({ data, ok }) => {
      if (!current()) return false;
      if (!ok || data?.ok !== true) {
        S.jdLiveConnected = false;
        S.jdLiveNextPollAt = Date.now() + 15000;
        updateImConnectionStatus();
        return false;
      }
      const previousCursor = String(S.jdLiveCursor || "");
      const previousEpoch = previousCursor.split(":", 1)[0];
      const wasConnected = S.jdLiveConnected === true;
      applyJdLiveMessages(data.items);
      if (typeof applyJdLiveControls === "function") {
        applyJdLiveControls(data);
      } else if (data && (Array.isArray(data.read_receipt_peers) || Array.isArray(data.revoked_messages))) {
        const rcptPeers = Array.isArray(data.read_receipt_peers) ? data.read_receipt_peers : [];
        if (rcptPeers.length && Array.isArray(S.imMessages)) {
          const peerSet = new Set(rcptPeers.map((p) => String(p || "").trim()).filter(Boolean));
          const nowTs = Date.now();
          S.imMessages = S.imMessages.map((entry) =>
            entry?.type === "mine" && peerSet.has(String(entry?.peer || "")) && entry.peerRead !== true
              ? { ...entry, peerRead: true, readState: "read", readAt: Number(entry.readAt || 0) || nowTs }
              : entry
          );
        }
        const revRows = Array.isArray(data.revoked_messages) ? data.revoked_messages : [];
        if (revRows.length && Array.isArray(S.imMessages)) {
          revRows.slice(0, 50).forEach((row) => {
            const peer = String(row?.peer || "").trim();
            const targetId = String(row?.message_id || row?.id || "").trim();
            if (!peer || !targetId) return;
            const idx = S.imMessages.findIndex(
              (entry) =>
                String(entry?.peer || "") === peer &&
                (String(entry?.id || "") === targetId || String(entry?.msgKey || "") === targetId)
            );
            if (idx >= 0 && !S.imMessages[idx].revoked) {
              if (typeof markLocalMessageRevoked === "function") {
                markLocalMessageRevoked(S.imMessages[idx]);
              } else {
                const prev = S.imMessages[idx];
                S.imMessages[idx] = {
                  ...prev,
                  recalledText: prev.recalledText || (prev.kind === "text" ? String(prev.text || "") : ""),
                  text: "",
                  media: {},
                  revoked: true,
                  preview: "[消息已撤回]",
                };
              }
            }
          });
        }
      }
      // Commit the browser cursor only after merging the whole response.
      const nextCursor = String(data.cursor || S.jdLiveCursor);
      const nextEpoch = nextCursor.split(":", 1)[0];
      const nextConnected = data.connected === true;
      S.jdLiveCursor = nextCursor;
      if (data.control_cursor) {
        S.jdLiveControlCursor = String(data.control_cursor);
      }
      S.jdLiveConnected = nextConnected;
      S.jdLiveGap = data.gap === true;
      // Server JdRealtimeReceiver._interrupted stays true across the lifetime of
      // a receiver after any idle timeout. Only trigger automatic HTTP history
      // reconciliation on an actual reconnect or receiver-epoch rotation.
      const freshLiveInterruption =
        Boolean(previousCursor) &&
        data.gap === true &&
        ((!wasConnected && nextConnected) ||
          (Boolean(previousEpoch) && Boolean(nextEpoch) && previousEpoch !== nextEpoch));
      if (freshLiveInterruption) {
        S.messageLastPeerSyncAt = 0;
        if (S.route === "msg" && S.activePeer && typeof loadConversationMessages === "function") {
          void loadConversationMessages(S.activePeer, { force: true });
        }
      }
      if (
        data.refresh_conversations === true &&
        Date.now() - Number(S.jdLivePolicyRefreshAt || 0) >= 8000
      ) {
        S.jdLivePolicyRefreshAt = Date.now();
        S.messageLastSummarySyncAt = 0;
        if (typeof refreshConversationSummary === "function") {
          void Promise.resolve(refreshConversationSummary({ force: true })).then(() => {
            if (typeof refreshMessagePolicy === "function") void refreshMessagePolicy();
          });
        } else if (typeof refreshMessagePolicy === "function") {
          void refreshMessagePolicy();
        }
      }
      S.jdLiveNextPollAt = Date.now() + (data.has_more ? 1000 : 5000);
      updateImConnectionStatus();
      return true;
    })
    .catch((error) => {
      if (!current()) return false;
      S.jdLiveConnected = false;
      S.jdLiveNextPollAt = Date.now() + Math.max(15000, Number(error?.retryAfterMs || 0));
      updateImConnectionStatus();
      return false;
    })
    .finally(() => {
      if (S.jdLivePollPromise === task) S.jdLivePollPromise = null;
    });
  S.jdLivePollPromise = task;
  return task;
}

const BACKGROUND_JD_LIVE_KEEPALIVE_MS = 25000;

function stopBackgroundMessageKeepaliveTimer() {
  clearInterval(S.backgroundMessageKeepaliveTimer);
  S.backgroundMessageKeepaliveTimer = null;
}

function startBackgroundMessageKeepaliveTimer() {
  stopBackgroundMessageKeepaliveTimer();
  if (!S.authenticated || typeof document === "undefined" || !document.hidden) return;
  S.backgroundMessageKeepaliveTimer = setInterval(() => {
    if (!S.authenticated || typeof document === "undefined" || !document.hidden) {
      stopBackgroundMessageKeepaliveTimer();
      return;
    }
    void pollJdLiveMessages({ allowHidden: true });
  }, BACKGROUND_JD_LIVE_KEEPALIVE_MS);
}

function stopMessageSyncTimer() {
  clearInterval(S.messageSyncTimer);
  S.messageSyncTimer = null;
  stopBackgroundMessageKeepaliveTimer();
}

function conversationSummarySyncInterval() {
  return S.route === "msg" ? MESSAGE_SUMMARY_CHAT_MS : MESSAGE_SUMMARY_BACKGROUND_MS;
}

function syncConversationSummaryInBackground({ force = false } = {}) {
  if (!S.authenticated || document.hidden) return Promise.resolve([]);
  const now = Date.now();
  if (force || now - S.messageLastSummarySyncAt >= conversationSummarySyncInterval()) {
    S.messageLastSummarySyncAt = now;
    return Promise.allSettled([
      refreshConversationSummary({ force }),
      loadArchivedConversationSummary({ force: true }),
      refreshVisiblePeerPresence(),
    ]);
  }
  return Promise.resolve([]);
}

function syncMessagesInBackground({ force = false } = {}) {
  if (!S.authenticated || document.hidden) return Promise.resolve([]);
  const now = Date.now();
  const tasks = [];
  tasks.push(pollJdLiveMessages({ force }));
  if (S.imConnected && S.imMode === "sdk" && S.chat && typeof S.chat.isReady === "function") {
    try {
      if (!S.chat.isReady()) {
        S.imConnected = false;
        S.imLastError = "实时连接状态异常，已启用定时消息同步";
        S.imNextReconnectAt = 0;
        S.messageLastPeerSyncAt = 0;
        updateImConnectionStatus();
      }
    } catch {
      S.imConnected = false;
      S.imNextReconnectAt = 0;
      S.messageLastPeerSyncAt = 0;
      updateImConnectionStatus();
    }
  }
  if (force || now - S.messageLastPolicySyncAt >= MESSAGE_POLICY_SYNC_MS) {
    S.messageLastPolicySyncAt = now;
    tasks.push(refreshMessagePolicy());
  }
  if (S.route === "msg" && S.activePeer) {
    const peerInterval = S.imConnected && S.imMode === "sdk"
      ? MESSAGE_PEER_SYNC_REALTIME_MS
      : MESSAGE_PEER_SYNC_FALLBACK_MS;
    const peerChanged = S.messageLastPeerSyncPeer !== S.activePeer;
    if (force || peerChanged || now - S.messageLastPeerSyncAt >= peerInterval) {
      S.messageLastPeerSyncAt = now;
      S.messageLastPeerSyncPeer = S.activePeer;
      tasks.push(loadConversationMessages(S.activePeer, { force: true }));
    }
  }
  if (!S.imConnected && !S.jdLiveConnected && !S.imConnecting && Date.now() >= S.imNextReconnectAt) {
    tasks.push(ensureTimConnected({ background: true }));
  }
  return Promise.allSettled(tasks);
}

function runMessageSyncCycle({ force = false } = {}) {
  if (!S.authenticated || document.hidden) return Promise.resolve([]);
  const common = syncMessagesInBackground({ force });
  const runSummary = () => syncConversationSummaryInBackground({ force });
  const account = messageSyncAccountId() || "anonymous";
  const summary = navigator.locks?.request
    ? navigator.locks.request(
        `bbw-message-summary-${account}`,
        { ifAvailable: true, mode: "exclusive" },
        (lock) => (lock ? runSummary() : [])
      )
    : runSummary();
  return Promise.allSettled([common, summary]);
}

function startMessageSyncTimer() {
  stopMessageSyncTimer();
  if (!S.authenticated || document.hidden) return;
  ensureMessageSyncChannel();
  S.messageSyncTimer = setInterval(() => {
    void runMessageSyncCycle();
  }, MESSAGE_SYNC_TICK_MS);
}

function startMessageServices() {
  startMessageSyncTimer();
  restorePendingFlashAcknowledgements();
  const tasks = [
    runMessageSyncCycle({ force: true }),
    loadArchivedConversationSummary(),
  ];
  if (!VOICE_MATCH_ENABLED) tasks.push(cleanupDisabledVoiceMatchQueue());
  return Promise.allSettled(tasks);
}

function scheduleAuthenticatedServices(delay = 250) {
  clearTimeout(S.authenticatedServicesTimer);
  S.authenticatedServicesPending = false;
  S.authenticatedServicesTimer = setTimeout(() => {
    S.authenticatedServicesTimer = null;
    if (!S.authenticated) return;
    updatePresence(!document.hidden);
    void startMessageServices();
  }, delay);
}

function buildNav() {
  const primaryItems = visiblePrimaryNav();
  $("primary-nav").innerHTML = primaryItems.map(navGroup).join("");
  $("secondary-nav").innerHTML = S.labEnabled ? navButton(LAB_NAV) : "";
  $("tools-nav-section").classList.toggle("hide", !S.labEnabled);
  $("bottom-nav").innerHTML = primaryItems.map((item) => navButton(item, true)).join("");
}

function syncMessageReadAction() {
  const markAllRead = $("mark-all-read-list");
  if (markAllRead) markAllRead.disabled = !S.conversations.length;
  const batchManage = document.querySelector('[data-action="start-conversation-batch"]');
  if (batchManage) batchManage.disabled = !S.conversations.length;
  const batchDelete = document.querySelector('[data-action="delete-selected-conversations"]');
  if (batchDelete) {
    const selected = selectedConversationCount();
    batchDelete.disabled = !selected || S.conversationBatchDeleteStage === "waiting";
  }
}

function syncNav() {
  document.querySelectorAll("#primary-nav [data-route], #secondary-nav [data-route], #bottom-nav [data-route]").forEach((button) => {
    const route = button.dataset.route;
    const current = route === S.route;
    const branchOn = visiblePrimaryNav().some((item) => item.id === route) && navParentRoute(S.route) === route;
    const bottomBranchOn = button.classList.contains("bottom-item") && branchOn;
    button.classList.toggle("on", current || bottomBranchOn);
    button.classList.toggle("branch-on", !button.classList.contains("bottom-item") && !current && branchOn);
    if (current || bottomBranchOn) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  syncMessageReadAction();
}

function syncMineTabUI(route = S.route) {
  root().querySelectorAll('.mine-subnav [data-action="mine-tab"]').forEach((button) => {
    const active = button.dataset.tab === route;
    button.classList.toggle("on", active);
    button.setAttribute("aria-selected", String(active));
    button.tabIndex = active ? 0 : -1;
  });
  const panel = $("mine-tab-panel");
  if (panel) panel.setAttribute("aria-labelledby", `mine-tab-${route}`);
}

// Keep the active tab in its own scroller, without scrolling the document or stealing focus.
function revealTab(tab) {
  const tabs = tab?.closest('[role="tablist"]');
  if (!tabs?.clientWidth || tabs.scrollWidth <= tabs.clientWidth) return;
  const bounds = tabs.getBoundingClientRect();
  const box = tab.getBoundingClientRect();
  if (box.left < bounds.left + 3 || box.right > bounds.right - 3) {
    tabs.scrollLeft += box.left - bounds.left - (tabs.clientWidth - box.width) / 2;
  }
}

let tabLayoutFrame = 0;
function syncVisibleTabs() {
  if (tabLayoutFrame) return;
  tabLayoutFrame = requestAnimationFrame(() => {
    tabLayoutFrame = 0;
    root().querySelectorAll('[role="tablist"]').forEach((list) => {
      const selected = list.querySelector('[role="tab"][aria-selected="true"]');
      if (!selected) return;
      list.querySelectorAll('[role="tab"]').forEach((item) => {
        const index = item === selected ? 0 : -1;
        if (item.tabIndex !== index) item.tabIndex = index;
      });
      revealTab(selected);
    });
  });
}

// Manual activation: arrow keys move focus, Enter/Space use the existing action.
document.addEventListener("keydown", (event) => {
  if (event.defaultPrevented || event.isComposing || event.ctrlKey || event.metaKey || event.altKey) return;
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  const current = event.target.closest?.('[role="tab"]');
  const list = current?.closest('[role="tablist"]');
  if (!list) return;
  const tabs = [...list.querySelectorAll('[role="tab"]:not(:disabled)')].filter((tab) => tab.getClientRects().length);
  const index = tabs.indexOf(current);
  if (index < 0) return;
  const direction = event.key === "ArrowRight" ? 1 : -1;
  const next = event.key === "Home" ? tabs[0]
    : event.key === "End" ? tabs[tabs.length - 1] : tabs[(index + direction + tabs.length) % tabs.length];
  event.preventDefault();
  next.focus({ preventScroll: true });
  revealTab(next);
});

function navigationMode() {
  if (!window.matchMedia("(max-width: 960px)").matches) return "side";
  return window.matchMedia("(max-height: 560px) and (max-width: 960px) and (min-aspect-ratio: 4/3)").matches
    ? "drawer"
    : "bottom";
}

function applyNavigationAccessibility(mode = navigationMode()) {
  const sidebar = $("sidebar");
  const bottomNav = $("bottom-nav");
  const openMenu = $("open-menu");
  const drawerOpen = mode === "drawer" && sidebar.classList.contains("open");
  const sidebarHidden = mode === "bottom" || (mode === "drawer" && !drawerOpen);

  document.documentElement.dataset.navigationMode = mode;
  sidebar.inert = sidebarHidden;
  sidebar.setAttribute("aria-hidden", String(sidebarHidden));
  bottomNav.inert = mode !== "bottom";
  bottomNav.setAttribute("aria-hidden", String(mode !== "bottom"));
  openMenu.inert = mode !== "drawer";
  $("drawer-mask").setAttribute("aria-hidden", String(!drawerOpen));
}

function syncNavigationMode() {
  syncVisibleTabs();
  const mode = navigationMode();
  if (mode !== "drawer") {
    $("sidebar").classList.remove("open");
    $("drawer-mask").classList.add("hide");
    $("open-menu").setAttribute("aria-expanded", "false");
    document.body.classList.remove("drawer-open");
  }
  applyNavigationAccessibility(mode);
}

function openDrawer() {
  if (navigationMode() !== "drawer") return;
  $("sidebar").classList.add("open");
  $("drawer-mask").classList.remove("hide");
  $("open-menu").setAttribute("aria-expanded", "true");
  document.body.classList.add("drawer-open");
  applyNavigationAccessibility("drawer");
  setTimeout(() => $("close-menu").focus(), 0);
}

function closeDrawer(returnFocus = false) {
  const mode = navigationMode();
  const wasOpen = $("sidebar").classList.contains("open");
  $("sidebar").classList.remove("open");
  $("drawer-mask").classList.add("hide");
  $("open-menu").setAttribute("aria-expanded", "false");
  document.body.classList.remove("drawer-open");
  applyNavigationAccessibility(mode);
  if (returnFocus && wasOpen && mode === "drawer") $("open-menu").focus();
}

function hashRoute() {
  const value = location.hash.replace(/^#\/?/, "").split(/[?&]/)[0];
  return value || "nearby";
}

function hashParams() {
  const raw = location.hash.replace(/^#\/?/, "");
  const query = raw.includes("?") ? raw.split("?").slice(1).join("?") : "";
  return new URLSearchParams(query);
}

function normalizeSocialTab(tab) {
  return SOCIAL_TABS.includes(tab) ? tab : "friends";
}

function normalizeMatchTab(tab) {
  return MATCH_HUB_TABS.includes(tab) ? tab : "match";
}

function matchRouteHash(tab = S.matchTab) {
  return `#/match?${new URLSearchParams({ tab: normalizeMatchTab(tab) }).toString()}`;
}

function socialRouteHash(tab = S.socialTab, visitorTab = S.visitorTab) {
  const params = new URLSearchParams({ tab: normalizeSocialTab(tab) });
  if (normalizeSocialTab(tab) === "visitors") {
    params.set("view", visitorTab === "seen_by_me" ? "seen_by_me" : "seen_me");
  }
  return `#/social?${params.toString()}`;
}

function routeHash(route) {
  if (route === "social") return socialRouteHash();
  if (route === "match") return matchRouteHash();
  return `#/${route}`;
}

function go(id, options = {}) {
  const target = isRouteAllowed(id) ? id : "nearby";
  closeDrawer();
  closeProfileDialog();
  if (target === "match") {
    const currentParams = hashRoute() === "match" ? hashParams() : new URLSearchParams();
    S.matchTab = normalizeMatchTab(options.matchTab || currentParams.get("tab") || S.matchTab);
  }
  if (target === "social") {
    const currentParams = hashRoute() === "social" ? hashParams() : new URLSearchParams();
    const requestedTab = options.tab || currentParams.get("tab") || (hashRoute() === "social" ? "follows" : S.socialTab);
    S.socialTab = normalizeSocialTab(requestedTab);
    if (S.socialTab === "visitors") {
      S.visitorTab =
        (options.visitorTab || currentParams.get("view")) === "seen_by_me" ? "seen_by_me" : "seen_me";
    }
  }
  const hash = routeHash(target);
  if (options.replace) {
    history.replaceState(null, "", hash);
    void activateRoute(target, { force: Boolean(options.force) });
  } else if (location.hash !== hash) {
    location.hash = hash;
  } else if (options.force) {
    void activateRoute(target, { force: true });
  }
}

async function switchMineTab(id, { force = false, replace = false, pageData = null } = {}) {
  const target = isMineRoute(id) ? id : "me";
  const panel = $("mine-tab-panel");
  if (!isMineRoute(S.route) || !panel) {
    go(target, { force, replace });
    return;
  }
  if (target !== "nearby" && S.nearbyController) {
    S.nearbyController.abort();
    S.nearbyController = null;
  }
  if (target === S.route && !force) return;
  if (S.route === "agent" && target !== "agent") {
    clearAgentApiKeyInputs(panel);
    clearAiAgentPendingExecution();
  }

  const previousRoute = S.route;
  const previousRouteKey = routeCacheKey(previousRoute);
  const previousPanelKey = minePanelCacheKey(previousRoute);
  const previousPanelDom = tabPanelReady(panel) ? {
    nodes: [...panel.childNodes],
    scrollTop: Number(panel.scrollTop || 0),
  } : null;
  leaveTabPanel(previousPanelKey, panel);
  discardCurrentRouteDomSnapshot();
  if (S.routeController) S.routeController.abort();
  const controller = new AbortController();
  const seq = ++S.routeSeq;
  S.routeController = controller;
  S.route = target;
  root().classList.remove("message-route");
  document.body.classList.remove("message-route-active", "chat-conversation-open");
  syncNav();
  syncMineTabUI(target);
  syncVisibleTabs();
  closeDrawer();
  closeProfileDialog();

  const hash = routeHash(target);
  if (replace) history.replaceState(null, "", hash);
  else if (location.hash !== hash) history.pushState(null, "", hash);

  const routeKey = routeCacheKey(target);
  const panelKey = minePanelCacheKey(target);
  const cached = reusableCacheEntry(S.panelCache, panelKey);
  const panelDom = reusablePanelDomEntry(panelKey, cached);
  const panelDomRestored = panelDom
    ? previousPanelKey === panelKey
      ? true
      : restorePanelDomSnapshot(panel, panelDom)
    : false;
  if (cached) {
    if (!panelDomRestored) panel.innerHTML = cached.html;
    hydrateRenderedRoute(target, controller.signal, seq);
    void refreshVisiblePeerPresence();
    if (!force && cached.fresh) {
      rememberPanelDomSnapshot(panelKey, panel);
      rememberCurrentPageSnapshot(routeKey);
      if (!document.activeElement?.matches?.('[role="tab"]')) root().focus({ preventScroll: true });
      return;
    }
  } else {
    panel.innerHTML = loadingState("正在准备页面…");
  }
  panel.setAttribute("aria-busy", "true");
  if (cached) panel.classList.add("is-refreshing");
  else panel.classList.add("is-loading");

  try {
    const page = PAGE_RENDERERS[target] || pageMe;
    const html = await page(controller.signal, { force, data: pageData });
    if (controller.signal.aborted || seq !== S.routeSeq || S.route !== target) return;
    if (!panelDomRestored || cached?.html !== html) panel.innerHTML = html;
    clearViewProgress(panel);
    rememberPanelSnapshot(panelKey, html);
    rememberPanelDomSnapshot(panelKey, panel);
    rememberCurrentPageSnapshot(routeKey);
    hydrateRenderedRoute(target, controller.signal, seq);
    void refreshVisiblePeerPresence();
  } catch (error) {
    if (error?.name === "AbortError" || seq !== S.routeSeq || S.route !== target) return;
    if (error instanceof AuthExpiredError) return;
    clearViewProgress(panel);
    if (cached) {
      rememberPanelDomSnapshot(panelKey, panel);
      rememberCurrentPageSnapshot(routeKey);
      toast("页面已显示缓存内容，后台更新失败", "error", 3600);
      return;
    }
    if (!previousPanelDom) {
      // The interrupted tab had only a loading placeholder. Keep the current route retryable.
      panel.innerHTML = errorState(error?.message || String(error), target);
      return;
    }
    S.route = previousRoute;
    restorePanelDomSnapshot(panel, previousPanelDom);
    rememberPanelDomSnapshot(previousPanelKey, panel);
    rememberCurrentPageSnapshot(previousRouteKey);
    syncNav();
    syncMineTabUI(previousRoute);
    syncVisibleTabs();
    history.replaceState(null, "", routeHash(previousRoute));
    toast(error?.message || "页面加载失败，请稍后重试", "error", 4200);
  } finally {
    if (seq === S.routeSeq) {
      clearViewProgress(panel);
    }
  }
}

function routeCacheKey(route) {
  if (route === "match") return `${route}:${S.matchTab}`;
  if (route === "social") {
    return `${route}:${S.socialTab}${S.socialTab === "visitors" ? `:${S.visitorTab}` : ""}`;
  }
  if (route === "moments") return `${route}:${S.momentsTab}:${S.momentsSearch}`;
  return route;
}

function minePanelCacheKey(route) {
  return `mine:${routeCacheKey(route)}`;
}

function isSensitiveRouteCacheKey(key) {
  const normalized = String(key || "");
  return normalized === "agent" || normalized === "mine:agent";
}

function viewCacheTtl(key) {
  const normalized = String(key || "");
  if (
    normalized === "nearby" ||
    normalized.startsWith("nearby:") ||
    normalized.startsWith("match:") ||
    normalized === "wallet"
  ) {
    return FAST_VIEW_CACHE_TTL_MS;
  }
  if (normalized.startsWith("moments:")) return FEED_VIEW_CACHE_TTL_MS;
  if (normalized.startsWith("social:")) return RELATION_VIEW_CACHE_TTL_MS;
  if (normalized === "tasks") return FEED_VIEW_CACHE_TTL_MS;
  return PAGE_CACHE_TTL_MS;
}

function reusableCacheEntry(cache, key) {
  if (isSensitiveRouteCacheKey(key)) {
    cache.delete(key);
    return null;
  }
  const entry = cache.get(key);
  if (!entry) return null;
  const age = Date.now() - Number(entry.time || 0);
  if (!Number.isFinite(age) || age >= PAGE_CACHE_MAX_AGE_MS) {
    cache.delete(key);
    return null;
  }
  cache.delete(key);
  cache.set(key, entry);
  return { ...entry, age, fresh: age < viewCacheTtl(key) };
}

function trimDomCache(cache, limit) {
  while (cache.size > limit) {
    const oldest = cache.keys().next().value;
    if (oldest == null) break;
    cache.delete(oldest);
  }
}

function rememberRouteDomSnapshot(key = S.routeDomKey) {
  const page = root();
  const target = String(key || "");
  if (isSensitiveRouteCacheKey(target)) {
    clearViewCacheKey("agent");
    return;
  }
  if (!page || !target || !page.childNodes.length) return;
  S.routeDomCache.delete(target);
  if (page.querySelector('[role="tabpanel"][aria-busy="true"]')) return;
  S.routeDomCache.set(target, {
    nodes: [...page.childNodes],
    time: Date.now(),
    scrollY: window.scrollY,
  });
  S.routeDomKey = target;
  trimDomCache(S.routeDomCache, ROUTE_DOM_CACHE_LIMIT);
}

function reusableRouteDomEntry(key, { allowWithoutPageCache = false, cacheEntry = null } = {}) {
  const target = String(key || "");
  const entry = S.routeDomCache.get(target);
  if (!entry) return null;
  const age = Date.now() - Number(entry.time || 0);
  if (
    !Array.isArray(entry.nodes) ||
    !entry.nodes.length ||
    !Number.isFinite(age) ||
    age >= PAGE_CACHE_MAX_AGE_MS ||
    (!allowWithoutPageCache && !cacheEntry)
  ) {
    S.routeDomCache.delete(target);
    return null;
  }
  S.routeDomCache.delete(target);
  S.routeDomCache.set(target, entry);
  return {
    ...entry,
    age,
    fresh: allowWithoutPageCache || Boolean(cacheEntry?.fresh),
  };
}

function restoreRouteDomSnapshot(key, entry) {
  if (!entry?.nodes?.length) return false;
  root().replaceChildren(...entry.nodes);
  S.routeDomKey = String(key || "");
  requestAnimationFrame(() => {
    window.scrollTo({ top: Math.max(0, Number(entry.scrollY || 0)), behavior: "auto" });
  });
  return true;
}

function clearViewProgress(panel) {
  panel?.classList.remove("is-loading", "is-refreshing");
  panel?.removeAttribute("aria-busy");
}

function tabPanelReady(panel) {
  return !panel.hasAttribute("aria-busy") && !panel.querySelector('[role="tabpanel"][aria-busy="true"]') &&
    !panel.firstElementChild?.matches(".loading-state, .tab-panel-loading");
}

function leaveTabPanel(key, panel) {
  // A fast return to a cached view must clear the previous request's progress
  // immediately: its stale finally block is deliberately ignored.
  if (tabPanelReady(panel)) rememberPanelDomSnapshot(key, panel);
  clearViewProgress(panel);
}

function rememberPanelDomSnapshot(key, panel) {
  const target = String(key || "");
  if (isSensitiveRouteCacheKey(target)) {
    S.panelDomCache.delete(target);
    return;
  }
  if (!target || !panel || !panel.childNodes.length) return;
  S.panelDomCache.delete(target);
  S.panelDomCache.set(target, {
    nodes: [...panel.childNodes],
    time: Date.now(),
    scrollTop: Number(panel.scrollTop || 0),
  });
  trimDomCache(S.panelDomCache, PANEL_DOM_CACHE_LIMIT);
}

function reusablePanelDomEntry(key, cacheEntry = null) {
  const target = String(key || "");
  const entry = S.panelDomCache.get(target);
  const age = Date.now() - Number(entry?.time || 0);
  if (
    !entry ||
    !Array.isArray(entry.nodes) ||
    !entry.nodes.length ||
    !cacheEntry ||
    !Number.isFinite(age) ||
    age >= PAGE_CACHE_MAX_AGE_MS
  ) {
    S.panelDomCache.delete(target);
    return null;
  }
  S.panelDomCache.delete(target);
  S.panelDomCache.set(target, entry);
  return { ...entry, age, fresh: Boolean(cacheEntry.fresh) };
}

function restorePanelDomSnapshot(panel, entry) {
  if (!panel || !entry?.nodes?.length) return false;
  panel.replaceChildren(...entry.nodes);
  panel.scrollTop = Math.max(0, Number(entry.scrollTop || 0));
  return true;
}

function discardCurrentRouteDomSnapshot() {
  if (S.routeDomKey) S.routeDomCache.delete(S.routeDomKey);
  S.routeDomKey = "";
}

function discardCurrentMinePanelDomSnapshot() {
  if (!isMineRoute(S.route)) return;
  S.panelDomCache.delete(minePanelCacheKey(S.route));
}

function rememberPanelSnapshot(key, html, metadata = {}) {
  if (isSensitiveRouteCacheKey(key)) {
    S.panelCache.delete(key);
    S.panelDomCache.delete(key);
    return;
  }
  S.panelCache.set(key, { html, metadata, time: Date.now() });
  S.panelDomCache.delete(key);
  while (S.panelCache.size > PANEL_CACHE_LIMIT) {
    const oldest = S.panelCache.keys().next().value;
    if (oldest == null) break;
    S.panelCache.delete(oldest);
    S.panelDomCache.delete(oldest);
  }
}

function rememberCurrentPageSnapshot(key = routeCacheKey(S.route)) {
  if (!root()) return;
  if (S.route === "agent" || isSensitiveRouteCacheKey(key)) {
    clearViewCacheKey("agent");
    return;
  }
  syncVisibleTabs();
  if (S.route !== "msg") {
    S.pageCache.set(key, { html: root().innerHTML, time: Date.now() });
    trimDomCache(S.pageCache, PAGE_CACHE_LIMIT);
  }
  rememberRouteDomSnapshot(key);
}

function clearViewCacheKey(key) {
  S.pageCache.delete(key);
  S.panelCache.delete(key);
  S.panelCache.delete(`mine:${key}`);
  S.routeDomCache.delete(key);
  S.panelDomCache.delete(key);
  S.panelDomCache.delete(`mine:${key}`);
  if (S.routeDomKey === key) S.routeDomKey = "";
}

function clearViewCachePrefix(prefix) {
  const prefixes = [String(prefix || ""), `mine:${String(prefix || "")}`];
  [S.pageCache, S.panelCache, S.routeDomCache, S.panelDomCache].forEach((cache) => {
    [...cache.keys()].forEach((key) => {
      if (prefixes.some((value) => String(key).startsWith(value))) cache.delete(key);
    });
  });
  if (prefixes.some((value) => S.routeDomKey.startsWith(value))) S.routeDomKey = "";
}

function clearAllViewCaches() {
  S.pageCache.clear();
  S.panelCache.clear();
  S.routeDomCache.clear();
  S.panelDomCache.clear();
  S.routeDomKey = "";
}

function rememberPanelElementSnapshot(key, panel) {
  if (!panel) return;
  const previous = S.panelCache.get(key);
  rememberPanelSnapshot(key, panel.innerHTML, previous?.metadata || {});
  rememberPanelDomSnapshot(key, panel);
}

function updateMeStatsDom() {
  if (S.route !== "me") return;
  ["friends", "follows", "fans", "visitors"].forEach((key) => {
    const element = root().querySelector(`[data-me-stat="${key}"]`);
    if (!element) return;
    const value = Number(S.meStats?.[key]);
    element.textContent = Number.isFinite(value) && value >= 0 ? String(value) : "—";
  });
}

async function hydrateMeStats(signal, { force = false } = {}) {
  updateMeStatsDom();
  if (!force && S.meStats && Date.now() - S.meStatsAt < ME_STATS_TTL_MS) return;
  const results = await Promise.allSettled([
    api("/api/social/friends?summary=1", { signal }),
    api("/api/social/follows?summary=1", { signal }),
    api("/api/social/fans?summary=1", { signal }),
    api("/api/social/visitors?type=seen_me&page=0&summary=1", { signal }),
  ]);
  if (signal?.aborted || S.route !== "me") return;
  const previous = S.meStats || {};
  const keys = ["friends", "follows", "fans", "visitors"];
  S.meStats = Object.fromEntries(
    keys.map((key, index) => {
      const result = results[index];
      const payload = result.status === "fulfilled" ? result.value.data : null;
      const count = payload?.ok !== false ? Number(payload?.count) : NaN;
      return [key, Number.isFinite(count) && count >= 0 ? count : previous[key]];
    })
  );
  S.meStatsAt = Date.now();
  updateMeStatsDom();
}

function hydrateRenderedRoute(route, signal, seq) {
  if (route === "me") {
    void hydrateMeStats(signal).catch((error) => {
      if (error?.name !== "AbortError" && seq === S.routeSeq && S.route === "me") {
        console.info("[me-stats]", error?.message || error);
      }
    });
  }
  if (VOICE_MATCH_ENABLED && route === "match" && S.matchTab === "voice") {
    void hydrateVoiceMatchPanel().catch((error) => {
      if (error?.name !== "AbortError" && seq === S.routeSeq && S.route === "match" && S.matchTab === "voice") {
        console.info("[voice-match]", error?.message || error);
      }
    });
  }
  if (route === "match" && S.matchTab === "match") hydrateMatchStatusPolling();
  if (route === "moments") {
    observeMomentCards();
  }
  if (route === "agent") {
    document
      .querySelectorAll('form[data-form="agent-action-review"]')
      .forEach((form) => syncAgentExecutionActionForm(form));
    document
      .querySelectorAll('form[data-form="agent-execution-settings"]')
      .forEach((form) => syncAgentExecutionSettingsForm(form));
    document
      .querySelectorAll('form[data-form="agent-autonomy-settings"]')
      .forEach((form) => syncAgentAutonomySettingsForm(form));
    renderAiAgentExecutionConfirmation();
  }
  if (S.authenticatedServicesPending) scheduleAuthenticatedServices(1000);
}

async function activateRoute(id, { force = false } = {}) {
  if (!S.authenticated) return;
  const legacyTab = LEGACY_RELATION_ROUTES[id];
  if (legacyTab) {
    S.socialTab = legacyTab;
    go("social", { replace: true, force: true, tab: legacyTab });
    return;
  }
  const target = isRouteAllowed(id) ? id : "nearby";
  if (target !== id) {
    go(target, { replace: true });
    return;
  }
  if (target !== "msg" && S.messageSearchOpen) closeMessageSearch();
  if (target === "social") {
    const params = hashParams();
    if (!params.has("tab")) {
      go("social", { replace: true, force: true, tab: "follows" });
      return;
    }
    S.socialTab = normalizeSocialTab(params.get("tab") || S.socialTab);
    if (S.socialTab === "visitors") {
      S.visitorTab = params.get("view") === "seen_by_me" ? "seen_by_me" : "seen_me";
    }
  }
  if (target === "match") {
    const params = hashParams();
    if (!params.has("tab")) {
      go("match", { replace: true, force: true, matchTab: S.matchTab });
      return;
    }
    const requestedMatchTab = params.get("tab");
    S.matchTab = normalizeMatchTab(requestedMatchTab);
    if (requestedMatchTab !== S.matchTab) {
      history.replaceState(null, "", matchRouteHash(S.matchTab));
    }
  }
  const cacheKey = routeCacheKey(target);
  const previousDomKey = S.routeDomKey;
  if (S.route === "agent" && target !== "agent") {
    clearAgentApiKeyInputs(root());
    clearAiAgentPendingExecution();
  }
  if (previousDomKey && (previousDomKey !== cacheKey || force)) {
    suspendMomentVideos(root(), { cancelCompat: true });
  }
  if (previousDomKey) rememberRouteDomSnapshot(previousDomKey);
  disconnectMomentViewTracking();
  if (S.routeController) S.routeController.abort();
  const controller = new AbortController();
  const seq = ++S.routeSeq;
  const matchResultRevision = S.matchResultRevision;
  S.routeController = controller;
  S.route = target;
  clearViewProgress(root());
  if (target !== "match" || S.matchTab !== "match") stopMatchStatusPolling();
  root().classList.toggle("message-route", target === "msg");
  document.body.classList.toggle("message-route-active", target === "msg");
  document.body.classList.toggle("chat-conversation-open", target === "msg" && Boolean(S.activePeer));
  syncNav();
  closeDrawer();
  const cached = target === "msg" ? null : reusableCacheEntry(S.pageCache, cacheKey);
  const routeDom = reusableRouteDomEntry(cacheKey, {
    allowWithoutPageCache: target === "msg",
    cacheEntry: cached,
  });
  const routeDomRestored = routeDom
    ? previousDomKey === cacheKey
      ? true
      : restoreRouteDomSnapshot(cacheKey, routeDom)
    : false;
  if (routeDomRestored) {
    S.routeDomKey = cacheKey;
    root().focus({ preventScroll: true });
    syncVisibleTabs();
    hydrateRenderedRoute(target, controller.signal, seq);
    void refreshVisiblePeerPresence();
    if (target === "msg") {
      recalculateUnreadTotal();
      const active = activeConversation();
      if (active && !S.activePeerName) {
        S.activePeerName = active.nickname || active.peer_name || active.user?.nickname || `用户 ${S.activePeer}`;
      }
      if (S.activePeer) void loadConversationMessages(S.activePeer, {
        force: conversationUnreadCount(active) > 0,
      });
      // The cached message DOM may contain the empty placeholder from a
      // previous visit. Rebuild the pane from the current activePeer so a
      // contact/profile chat action opens the selected conversation.
      refreshMessageConversationRegion({ refreshList: true, refreshPane: true });
      void loadArchivedConversationSummary();
      void runMessageSyncCycle();
      if (!S.imConnected) {
        void ensureTimConnected().then((ok) => {
          if (ok && S.route === "msg" && seq === S.routeSeq) {
            refreshMessageConversationRegion({
              refreshPane: document.activeElement?.matches?.("#im-text") !== true,
            });
          }
        });
      }
      return;
    }
    if (!force && cached?.fresh) return;
    root().setAttribute("aria-busy", "true");
    root().classList.add("is-refreshing");
  }
  if (cached && !routeDomRestored) {
    root().innerHTML = cached.html;
    S.routeDomKey = cacheKey;
    root().focus({ preventScroll: true });
    syncVisibleTabs();
    hydrateRenderedRoute(target, controller.signal, seq);
    void refreshVisiblePeerPresence();
    if (!force && cached.fresh) {
      rememberRouteDomSnapshot(cacheKey);
      return;
    }
    root().setAttribute("aria-busy", "true");
    root().classList.add("is-refreshing");
  } else if (!routeDomRestored) {
    root().innerHTML = withMineSubnav(target, loadingState("正在准备页面…"));
    S.routeDomKey = cacheKey;
    window.scrollTo({ top: 0, behavior: "auto" });
  }
  try {
    const page = PAGE_RENDERERS[target] || pageNearby;
    const html = await page(controller.signal, { force });
    if (controller.signal.aborted || seq !== S.routeSeq) return;
    if (target === "match" && matchResultRevision !== S.matchResultRevision) return;
    const rendered = `<div class="page-enter">${withMineSubnav(target, html)}</div>`;
    if (!routeDomRestored || cached?.html !== rendered) root().innerHTML = rendered;
    S.routeDomKey = cacheKey;
    if (target !== "msg" && target !== "agent") {
      S.pageCache.set(cacheKey, { html: rendered, time: Date.now() });
      trimDomCache(S.pageCache, PAGE_CACHE_LIMIT);
      if (isMineRoute(target)) {
        const panelKey = minePanelCacheKey(target);
        rememberPanelSnapshot(panelKey, html);
        rememberPanelDomSnapshot(panelKey, $("mine-tab-panel"));
      }
    }
    root().focus({ preventScroll: true });
    syncVisibleTabs();
    hydrateRenderedRoute(target, controller.signal, seq);
    if (target === "msg") {
      syncChatComposerInput();
      scrollChatLogToBottom();
    }
    void refreshVisiblePeerPresence();
    if (target === "msg" && !S.imConnected) {
      // Load vendor SDK if needed, then login with BFF UserSig.
      void ensureTimConnected().then((ok) => {
        if (ok && S.route === "msg" && seq === S.routeSeq) {
          refreshMessageConversationRegion({
            refreshPane: document.activeElement?.matches?.("#im-text") !== true,
          });
        }
      });
    }
    if (target !== "agent") rememberRouteDomSnapshot(cacheKey);
  } catch (error) {
    if (error && error.name === "AbortError") return;
    if (error instanceof AuthExpiredError) return;
    if (seq !== S.routeSeq) return;
    if (cached) {
      toast("已显示缓存内容，最新数据暂时无法更新", "error", 3600);
      return;
    }
    root().innerHTML = withMineSubnav(
      target,
      errorState(error.message || String(error), target)
    );
    S.routeDomKey = cacheKey;
    syncVisibleTabs();
    if (target !== "agent") rememberRouteDomSnapshot(cacheKey);
    if (S.authenticatedServicesPending) scheduleAuthenticatedServices(1000);
  } finally {
    if (seq === S.routeSeq) {
      root().classList.remove("is-refreshing");
      root().removeAttribute("aria-busy");
    }
  }
}

function loadingState(text = "加载中…") {
  return `<div class="loading-state"><span>${esc(text)}</span></div>`;
}

function emptyState(title, detail = "", route = "") {
  return `<div class="empty-state"><div><strong>${esc(title || "暂无内容")}</strong><span>${esc(detail)}</span>${
    route ? `<button type="button" class="btn soft small" data-route="${esc(route)}">去看看</button>` : ""
  }</div></div>`;
}

function errorState(message, route = "") {
  return `<div class="error-state"><div><strong>页面暂时没有加载成功</strong><span>${esc(localizedSystemText(message, "请稍后重试"))}</span>${
    route ? `<button type="button" class="btn secondary small" data-action="refresh-route">重新加载</button>` : ""
  }</div></div>`;
}

function itemsOf(value) {
  if (Array.isArray(value)) return value;
  if (!value || typeof value !== "object") return [];
  if (Array.isArray(value.items)) return value.items;
  if (Array.isArray(value.list)) return value.list;
  // JD Chat deployments have returned both ``conversations`` and a nested
  // ``data`` envelope.  Accept those shapes here so all message/list callers
  // share the same tolerant parser instead of silently rendering an empty
  // list when the provider changes its envelope.
  if (Array.isArray(value.conversations)) return value.conversations;
  if (value.data && value.data !== value) return itemsOf(value.data);
  return [];
}

function envelopeHtml(envelope, renderer, emptyTitle = "暂无内容", emptyDetail = "稍后再来看看") {
  if (envelope && envelope.ok === false) {
    const info = errorInfo(envelope);
    return emptyState(info.title, info.detail || emptyDetail, actionRoute(info.action));
  }
  const items = itemsOf(envelope);
  if (!items.length) return emptyState(emptyTitle, emptyDetail);
  return `<div class="stack">${items.map((item, index) => renderer(item, index)).join("")}</div>`;
}

function actionRoute(action) {
  if (action === "relogin") return "me";
  return "";
}

function avatarHtml(url) {
  const fallbackUrl = arguments[1] || "";
  const primarySrc = mediaUrl(validAvatarValue(url));
  const fallback = mediaUrl(validAvatarValue(fallbackUrl));
  const src = primarySrc || fallback;
  if (!src) return "";
  const fallbackMarkup =
    fallback && fallback !== src
      ? ` data-avatar-fallback="${esc(fallback)}"`
      : "";
  // Reserve the real avatar's dimensions while it loads so a list refresh does
  // not collapse every row and then expand it again as images decode.
  return `<span class="avatar avatar-loading" aria-hidden="true"><img src="${esc(
    src
  )}" alt="" loading="lazy" decoding="async" fetchpriority="low" referrerpolicy="no-referrer" data-avatar-image${fallbackMarkup} /></span>`;
}

function conversationAvatarHtml(url) {
  const target = String(arguments[1] || "").trim();
  const fallbackUrl = arguments[2] || "";
  const primarySrc = mediaUrl(validAvatarValue(url));
  const fallback = mediaUrl(validAvatarValue(fallbackUrl));
  const src = conversationAvatarDisplaySource(primarySrc || fallback, target);
  if (!src) return '<span class="avatar avatar-empty" aria-hidden="true"></span>';
  const fallbackMarkup =
    fallback && fallback !== src
      ? ` data-avatar-fallback="${esc(fallback)}"`
      : "";
  // Conversation avatars are visible immediately and load eagerly. A full
  // browser refresh has no previous DOM node to reuse, so hiding these images
  // until a lazy-load event would make the entire list blink into view.
  return `<span class="avatar" aria-hidden="true"><img src="${esc(
    src
  )}" alt="" loading="eager" decoding="async" fetchpriority="high" referrerpolicy="no-referrer" data-avatar-image${fallbackMarkup} /></span>`;
}

function revealLoadedAvatar(image) {
  const avatar = image?.closest?.(".avatar");
  if (avatar) {
    avatar.classList.remove("avatar-loading");
    avatar.classList.remove("avatar-empty");
  }
  const conversationItem = image?.closest?.("[data-conversation-item][data-uid]");
  const peer = String(conversationItem?.dataset?.uid || "").trim();
  const source = avatarFailureSource(image?.currentSrc || image?.src || "");
  confirmConversationAvatar(peer, source);
}

const CONVERSATION_AVATAR_FIELDS = [
  "avatar",
  "portrait",
  "faceUrl",
  "face_url",
  "avatarUrl",
  "avatar_url",
  "portraitUri",
  "avatar_fallback",
  "avatarFallback",
];
const CONVERSATION_AVATAR_CONTAINERS = [
  "user",
  "user_info",
  "userInfo",
  "userProfile",
  "groupProfile",
  "profile",
  "peer_profile",
  "peerProfile",
];

function avatarSourcesFromObject(value) {
  if (!value || typeof value !== "object") return [];
  return CONVERSATION_AVATAR_FIELDS.map((key) => avatarFailureSource(value[key])).filter(Boolean);
}

function clearConversationAvatarSource(value, source) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return value;
  const next = { ...value };
  CONVERSATION_AVATAR_FIELDS.forEach((key) => {
    if (avatarSourcesMatch(next[key], source)) next[key] = "";
  });
  return next;
}

function confirmConversationAvatar(peer, source) {
  const target = String(peer || "").trim();
  const normalizedSource = avatarFailureSource(source);
  if (!target || !normalizedSource) return;
  const conversation = S.conversations.find((item) => conversationPeer(item) === target);
  const profile = S.conversationProfilesByUid.get(target);
  const sources = [
    ...avatarSourcesFromObject(profile),
    ...avatarSourcesFromObject(conversation),
    ...CONVERSATION_AVATAR_CONTAINERS.flatMap((key) =>
      avatarSourcesFromObject(conversation?.[key])
    ),
  ];
  if (!sources.includes(normalizedSource)) return;
  const failedSource = S.conversationFailedAvatarSources.get(target) || "";
  // A public fallback can load successfully while the primary portrait is
  // still unavailable. Keep the primary failure state so a later list refresh
  // does not immediately put the same broken URL back in front of the
  // fallback. A newly supplied primary URL clears this state in
  // rememberConversationProfile instead.
  if (failedSource && normalizedSource !== failedSource) {
    S.failedAvatarUrls.delete(normalizedSource);
    return;
  }
  S.failedAvatarUrls.delete(normalizedSource);
  S.conversationFailedAvatarSources.delete(target);
  S.conversationProfileForceRefreshUids.delete(target);
  S.conversationAvatarRetryAt.delete(target);
  S.conversationAvatarRetryTokens.delete(target);
  const timer = S.conversationAvatarRetryTimers.get(target);
  if (timer) clearTimeout(timer);
  S.conversationAvatarRetryTimers.delete(target);
}

function avatarSourcesMatch(value, source) {
  const candidate = avatarFailureSource(value);
  return Boolean(candidate && source && candidate === source);
}

function resetConversationAvatarFailures() {
  S.conversationAvatarRetryTimers.forEach((timer) => clearTimeout(timer));
  S.failedAvatarUrls.clear();
  S.conversationFailedAvatarSources.clear();
  S.conversationAvatarRetryAt.clear();
  S.conversationAvatarRetryTimers.clear();
  S.conversationAvatarRetryTokens.clear();
  S.conversationProfileForceRefreshUids.clear();
}

function scheduleConversationAvatarRetry(peer, retryAt) {
  const target = String(peer || "").trim();
  if (!target) return;
  const previous = S.conversationAvatarRetryTimers.get(target);
  if (previous) clearTimeout(previous);
  const delay = Math.max(0, Number(retryAt || 0) - Date.now());
  const timer = setTimeout(() => {
    S.conversationAvatarRetryTimers.delete(target);
    if (Number(S.conversationAvatarRetryAt.get(target) || 0) > Date.now()) return;
    S.conversationAvatarRetryAt.delete(target);
    armConversationAvatarRetry(target);
    S.conversationProfileFetchedAt.delete(target);
    void hydrateConversationProfiles();
  }, delay);
  S.conversationAvatarRetryTimers.set(target, timer);
}

function invalidateConversationAvatar(peer, failedSource) {
  const target = String(peer || "").trim();
  const source = avatarFailureSource(failedSource);
  if (!target || !source) return;
  const avatarFields = [
    "avatar",
    "portrait",
    "faceUrl",
    "face_url",
    "avatarUrl",
    "avatar_url",
    "portraitUri",
    "avatar_fallback",
    "avatarFallback",
  ];
  const avatarContainers = [
    "user",
    "user_info",
    "userInfo",
    "userProfile",
    "groupProfile",
    "profile",
    "peer_profile",
    "peerProfile",
  ];
  const clearSource = (value) => {
    if (!value || typeof value !== "object" || Array.isArray(value)) return value;
    const next = { ...value };
    avatarFields.forEach((key) => {
      if (avatarSourcesMatch(next[key], source)) next[key] = "";
    });
    return next;
  };
  const retryAt = Date.now() + AVATAR_FAILURE_COOLDOWN_MS;
  S.conversationFailedAvatarSources.set(target, source);
  S.conversationAvatarRetryTokens?.delete?.(target);
  S.conversationAvatarRetryAt.set(target, retryAt);
  S.conversationProfileForceRefreshUids.add(target);
  S.conversationProfileFetchedAt.set(target, Date.now());

  const profile = S.conversationProfilesByUid.get(target);
  if (profile) {
    S.conversationProfilesByUid.set(target, {
      ...profile,
      ...clearSource(profile),
      _resolved: false,
    });
  }

  S.conversations = S.conversations.map((item) => {
    if (conversationPeer(item) !== target) return item;
    const next = clearSource(item);
    avatarContainers.forEach((key) => {
      if (next[key] && typeof next[key] === "object" && !Array.isArray(next[key])) {
        next[key] = clearSource(next[key]);
      }
    });
    return { ...next, profile_resolved: false, _avatar_from_fallback: false };
  });
  persistConversationProfiles();
  scheduleConversationAvatarRetry(target, retryAt);
}

function discardFailedAvatar(image) {
  const retainBlankSlot = Boolean(
    image?.closest?.(".conversation-card, .message-search-group")
  );
  if (typeof navigator !== "undefined" && navigator.onLine === false) {
    const conversationList = image?.closest?.(".conversation-list");
    if (conversationList) CONVERSATION_LIST_RENDER_HTML.delete(conversationList);
    const avatar = image?.closest?.(".avatar");
    const card = avatar?.parentElement?.classList?.contains("user-card") ? avatar.parentElement : null;
    if (retainBlankSlot && avatar) {
      delete avatar.dataset.pendingAvatarSrc;
      avatar.classList.remove("avatar-loading");
      avatar.classList.add("avatar-empty");
      image?.remove?.();
      return;
    }
    avatar?.remove();
    if (card && !card.querySelector(".avatar")) card.classList.remove("has-avatar");
    return;
  }
  const source = rememberFailedAvatarUrl(image?.currentSrc || image?.src || "");
  const conversationItem = image?.closest?.("[data-conversation-item][data-uid]");
  const peer = String(conversationItem?.dataset?.uid || "").trim();
  if (peer && source) invalidateConversationAvatar(peer, source);
  const fallback = String(image?.dataset?.avatarFallback || "").trim();
  if (fallback && image?.dataset?.avatarFallbackUsed !== "1") {
    image.dataset.avatarFallbackUsed = "1";
    image.removeAttribute("data-avatar-fallback");
    image.src = fallback;
    return;
  }
  const avatar = image?.closest?.(".avatar");
  const card = avatar?.parentElement?.classList?.contains("user-card") ? avatar.parentElement : null;
  if (retainBlankSlot && avatar) {
    delete avatar.dataset.pendingAvatarSrc;
    avatar.classList.remove("avatar-loading");
    avatar.classList.add("avatar-empty");
    image?.remove?.();
    return;
  }
  avatar?.remove();
  if (card && !card.querySelector(".avatar")) card.classList.remove("has-avatar");
}

const PEER_PRESENCE_TTL_MS = 60 * 1000;

function flagEnabled(value) {
  if (value === true || value === 1) return true;
  return ["1", "true", "yes", "on"].includes(String(value ?? "").trim().toLowerCase());
}

function normalizePeerPresence(value, hidden = false) {
  if (hidden) return { status: "hidden", label: "状态隐藏", isOnline: null };
  if (value === true || value === 1) return { status: "online", label: "在线", isOnline: true };
  if (value === false || value === 0) return { status: "offline", label: "离线", isOnline: false };
  const raw = String(value ?? "").trim();
  const normalized = raw.toLowerCase().replace(/[_-]/g, "");
  if (["pushonline", "background", "away", "后台在线"].includes(normalized)) {
    return { status: "away", label: "后台在线", isOnline: true };
  }
  if (
    ["offline", "unlogin", "unlogged", "logout", "0", "false", "离线", "下线", "不在线"].includes(normalized) ||
    normalized.includes("offline")
  ) {
    return { status: "offline", label: "离线", isOnline: false };
  }
  if (
    ["online", "1", "true", "active", "在线"].includes(normalized) ||
    (normalized.includes("online") && !normalized.includes("offline"))
  ) {
    return { status: "online", label: "在线", isOnline: true };
  }
  if (normalized === "hidden" || normalized === "状态隐藏") {
    return { status: "hidden", label: "状态隐藏", isOnline: null };
  }
  return { status: "unknown", label: "状态未知", isOnline: null };
}

function presenceFromEntity(entity) {
  const item = entity && typeof entity === "object" ? entity : {};
  const hidden = flagEnabled(item.hide_online ?? item.hideOnline);
  if (hidden) return normalizePeerPresence("", true);
  if (Object.prototype.hasOwnProperty.call(item, "is_online") && item.is_online != null) {
    return normalizePeerPresence(item.is_online);
  }
  return normalizePeerPresence(
    item.presence_status ?? item.online_status ?? item.onlineStatus ?? item.online
  );
}

function peerPresence(uid, entity = {}) {
  const target = String(uid || "").trim();
  const fromEntity = presenceFromEntity(entity);
  if (fromEntity.status === "hidden") return fromEntity;
  const cached = S.presenceByUid.get(target);
  if (cached && cached.status !== "unknown") return cached;
  if (fromEntity.status !== "unknown") return fromEntity;
  return cached || fromEntity;
}

function presenceBadgeHtml(uid, entity = {}, extraClass = "", unknownVisible = false) {
  const target = String(uid || "").trim();
  if (!target) return "";
  const presence = peerPresence(target, entity);
  if (presence.status === "hidden") return "";
  const unknown = presence.status === "unknown";
  const concealed = unknown && !unknownVisible;
  return `<span class="presence-badge presence-${esc(presence.status)}${extraClass ? ` ${esc(extraClass)}` : ""}" data-presence-uid="${esc(
    target
  )}"${unknownVisible ? ' data-presence-unknown-visible="true"' : ""}${
    concealed ? " hidden" : ` aria-label="在线状态：${esc(presence.label)}"`
  }>${concealed ? "" : esc(presence.label)}</span>`;
}

function updatePeerPresenceDom() {
  document.querySelectorAll("[data-presence-uid]").forEach((element) => {
    const presence = S.presenceByUid.get(String(element.dataset.presenceUid || ""));
    if (!presence) return;
    const hideUnknown = presence.status === "unknown" && element.dataset.presenceUnknownVisible !== "true";
    const concealed = presence.status === "hidden" || hideUnknown;
    element.hidden = concealed;
    element.textContent = concealed ? "" : presence.label;
    if (concealed) element.removeAttribute("aria-label");
    else element.setAttribute("aria-label", `在线状态：${presence.label}`);
    ["online", "offline", "away", "hidden", "unknown"].forEach((status) => {
      element.classList.toggle(`presence-${status}`, presence.status === status);
    });
  });
}

function presenceUidFromRow(item) {
  return String(
    item?.uid || item?.userID || item?.userId || item?.UserID || item?.To_Account || item?.to_account || ""
  ).trim();
}

function presenceFromRow(item) {
  const rawStatus = item?.status ?? item?.Status ?? item?.state ?? item?.online;
  let presence = normalizePeerPresence(rawStatus);
  if (presence.status === "unknown" && Object.prototype.hasOwnProperty.call(item || {}, "statusType")) {
    const statusType = Number(item.statusType);
    if (statusType === 1) presence = normalizePeerPresence(true);
    else if (statusType === 2 || statusType === 3) presence = normalizePeerPresence(false);
  }
  if (
    presence.status === "unknown" &&
    Object.prototype.hasOwnProperty.call(item || {}, "is_online") &&
    item.is_online != null
  ) {
    presence = normalizePeerPresence(item.is_online);
  }
  return presence;
}

function rememberPeerPresence(items, source = "rest", retryAfterMs = 0) {
  const resolvedUids = new Set();
  const now = Date.now();
  (Array.isArray(items) ? items : []).forEach((item) => {
    if (!item || typeof item !== "object") return;
    const uid = presenceUidFromRow(item);
    if (!uid) return;
    const presence = presenceFromRow(item);
    const existing = S.presenceByUid.get(uid);
    if (
      presence.status === "unknown" &&
      source !== "tim-event" &&
      existing &&
      existing.status !== "unknown" &&
      now - Number(existing.updatedAt || 0) < 180_000
    ) {
      resolvedUids.add(uid);
      return;
    }
    const extraBackoff =
      presence.status === "unknown" && retryAfterMs > 0
        ? Math.max(0, retryAfterMs - 45_000)
        : 0;
    S.presenceByUid.set(uid, { ...presence, source, updatedAt: now + extraBackoff });
    if (presence.status !== "unknown") resolvedUids.add(uid);
  });
  updatePeerPresenceDom();
  return resolvedUids;
}

function timPresenceRows(result) {
  const data = result?.data ?? result;
  if (Array.isArray(data)) return data;
  if (!data || typeof data !== "object") return [];
  for (const key of [
    "successUserList",
    "SuccessUserList",
    "userStatusList",
    "statusList",
    "QueryResult",
    "items",
    "list",
  ]) {
    if (Array.isArray(data[key])) return data[key];
  }
  return [];
}

function handlePeerPresenceEvent(event) {
  const rows = timPresenceRows(event);
  const resolvedUids = rememberPeerPresence(rows, "tim-event");
  const unknownUids = new Set(
    rows.map((item) => presenceUidFromRow(item)).filter((uid) => uid && !resolvedUids.has(uid))
  );
  unknownUids.forEach((uid) => {
    const cached = S.presenceByUid.get(uid);
    if (cached?.status === "unknown") S.presenceByUid.set(uid, { ...cached, updatedAt: 0 });
  });
  if (unknownUids.size) void refreshVisiblePeerPresence();
}

async function subscribePeerPresence(uids) {
  if (S.imMode !== "sdk" || !S.chat || typeof S.chat.subscribeUserStatus !== "function") return;
  const additions = [...new Set(uids.filter((uid) => uid && !S.subscribedPresenceUids.has(uid)))];
  if (!additions.length) return;
  const chunks = [];
  for (let index = 0; index < additions.length; index += 100) chunks.push(additions.slice(index, index + 100));
  const results = await Promise.allSettled(
    chunks.map((chunk) => S.chat.subscribeUserStatus({ userIDList: chunk }))
  );
  results.forEach((result, index) => {
    if (result.status !== "fulfilled") return;
    chunks[index].forEach((uid) => S.subscribedPresenceUids.add(uid));
  });
}

async function refreshVisiblePeerPresence({ force = false } = {}) {
  updatePeerPresenceDom();
  const now = Date.now();
  const uids = [...new Set(
    [...document.querySelectorAll("[data-presence-uid]")]
      .filter((element) => element.dataset.presenceHidden !== "true")
      .map((element) => String(element.dataset.presenceUid || "").trim())
      .filter(Boolean)
  )];
  const stale = uids.filter((uid) => {
    if (S.presenceLoadingUids.has(uid)) return false;
    const cached = S.presenceByUid.get(uid);
    return force || !cached || now - Number(cached.updatedAt || 0) >= PEER_PRESENCE_TTL_MS;
  });
  if (!stale.length) {
    void subscribePeerPresence(uids);
    return;
  }
  stale.forEach((uid) => S.presenceLoadingUids.add(uid));
  try {
    let remaining = stale;
    if (S.imMode === "sdk" && S.chat && typeof S.chat.getUserStatus === "function") {
      try {
        const sdkChunks = [];
        for (let index = 0; index < stale.length; index += 100) sdkChunks.push(stale.slice(index, index + 100));
        const sdkResults = await Promise.allSettled(
          sdkChunks.map((chunk) =>
            withTimeout(S.chat.getUserStatus({ userIDList: chunk }), 6000, "获取在线状态")
          )
        );
        const rows = sdkResults.flatMap((result) =>
          result.status === "fulfilled" ? timPresenceRows(result.value) : []
        );
        if (rows.length) {
          const resolvedUids = rememberPeerPresence(rows, "tim");
          remaining = stale.filter((uid) => !resolvedUids.has(uid));
        }
      } catch {
        // Fall through to the BFF batch query.
      }
    }
    if (remaining.length) {
      const chunks = [];
      for (let index = 0; index < remaining.length; index += 100) chunks.push(remaining.slice(index, index + 100));
      const results = await Promise.allSettled(
        chunks.map((chunk) =>
          api(`/api/im/presence?uids=${encodeURIComponent(chunk.join(","))}`, { timeout: 9000 })
        )
      );
      results.forEach((result) => {
        if (result.status !== "fulfilled") return;
        const payload = result.value.data;
        const retryAfterSec = Math.max(0, Number(payload?.retry_after || 0));
        rememberPeerPresence(itemsOf(payload), "rest", retryAfterSec * 1000);
        if (payload?.ok === false && retryAfterSec <= 0 && !S.presenceWarningShown) {
          S.presenceWarningShown = true;
          toast("部分用户的在线状态暂时不可用", "info", 4200);
        }
      });
    }
    void subscribePeerPresence(uids);
  } finally {
    stale.forEach((uid) => S.presenceLoadingUids.delete(uid));
  }
}

function seedEntityPresence(items, { assumeOnline = false } = {}) {
  const now = Date.now();
  let changed = false;
  (Array.isArray(items) ? items : []).forEach((item) => {
    if (!item || typeof item !== "object") return;
    const uid = String(item.user_id || item.uid || item.id || "").trim();
    if (!uid) return;
    let presence = presenceFromEntity(item);
    if (presence.status === "unknown" && assumeOnline) {
      presence = normalizePeerPresence("online");
    }
    if (presence.status === "unknown") return;
    const cached = S.presenceByUid.get(uid);
    if (cached && cached.source === "web" && cached.status === "online") return;
    S.presenceByUid.set(uid, { ...presence, source: "entity", updatedAt: now });
    changed = true;
  });
  if (changed) updatePeerPresenceDom();
}

function hasExistingConversation(uid) {
  const target = String(uid || "").trim();
  if (!target) return false;
  return S.conversations.some((item) => {
    if (conversationPeer(item) !== target) return false;
    if (String(item?.source || "").toLowerCase() !== "local") return true;
    return Boolean(item?.last_message || item?.message || item?.content || item?.text);
  });
}

function canStartPrivateChat(uid) {
  const target = String(uid || "").trim();
  const currentUid = String(S.user?.uid || S.user?.id || "").trim();
  if (
    !S.messagePolicyReady ||
    !target ||
    ["0", "none", "null"].includes(target.toLowerCase()) ||
    target === currentUid ||
    isSystemCustomerServicePeer(target) ||
    S.blockedPrivateMessagePeers.has(target)
  ) {
    return false;
  }
  return (
    S.proactivePrivateMessageEnabled ||
    S.privateMessagePeers.has(target) ||
    S.matchMessagePeers.has(target) ||
    hasExistingConversation(target)
  );
}

async function ensurePrivateChatPermission(uid) {
  if (canStartPrivateChat(uid)) return true;
  await refreshMessagePolicy();
  return canStartPrivateChat(uid);
}

function canOpenPrivateChatEntry(uid, origin = "") {
  const target = String(uid || "").trim();
  if (!target) return false;
  void origin;
  // 系统客服面向所有登录用户开放查看，发送入口仍由 canStartPrivateChat 拒绝。
  if (isSystemCustomerServicePeer(target)) return true;
  return canStartPrivateChat(target);
}

async function ensurePrivateChatEntryPermission(uid, origin = "") {
  if (canOpenPrivateChatEntry(uid, origin)) return true;
  await refreshMessagePolicy();
  return canOpenPrivateChatEntry(uid, origin);
}

function privateMessagePeerId(value) {
  if (value == null) return "";
  if (typeof value !== "object") return String(value || "").trim();
  for (const key of [
    "peer_id",
    "conversation_user",
    "user_id",
    "uid",
    "id",
    "yourid",
    "target_uid",
    "userId",
    "targetId",
  ]) {
    const peer = String(value[key] || "").trim();
    if (peer) return peer;
  }
  for (const key of ["user", "target", "profile"]) {
    const peer = privateMessagePeerId(value[key]);
    if (peer) return peer;
  }
  return "";
}

function rememberMatchMessagePeers(data) {
  if (!data || data.ok !== true) return;
  const peers = [
    ...(Array.isArray(data.message_peers) ? data.message_peers : []),
    ...itemsOf(data),
    data.target,
  ];
  rememberMessagePolicyMatchPeers(peers);
  rememberMessagePolicyAllowedPeers(peers);
}

function rememberPrivateMessagePeers(values, targetSet) {
  (Array.isArray(values) ? values : []).forEach((value) => {
    const uid = privateMessagePeerId(value);
    if (
      uid &&
      !["0", "none", "null"].includes(uid.toLowerCase()) &&
      uid !== String(S.user?.uid || S.user?.id || "")
    ) {
      targetSet.add(uid);
    }
  });
}

function replacePrivateMessagePeers(values, targetSet) {
  const next = new Set();
  rememberPrivateMessagePeers(values, next);
  targetSet.clear();
  next.forEach((uid) => targetSet.add(uid));
}

function rememberMessagePolicyAllowedPeers(values) {
  rememberPrivateMessagePeers(values, S.privateMessagePeers);
}

function replaceMessagePolicyAllowedPeers(values) {
  replacePrivateMessagePeers(values, S.privateMessagePeers);
}

function rememberMessagePolicyMatchPeers(values) {
  rememberPrivateMessagePeers(values, S.matchMessagePeers);
}

function replaceMessagePolicyMatchPeers(values) {
  replacePrivateMessagePeers(values, S.matchMessagePeers);
}

function replaceBlockedPrivateMessagePeers(values) {
  replacePrivateMessagePeers(values, S.blockedPrivateMessagePeers);
  S.blockedPrivateMessagePeers.forEach((uid) => {
    S.privateMessagePeers.delete(uid);
    S.matchMessagePeers.delete(uid);
  });
}

function syncPrivateMessageControls({ refreshChat = true } = {}) {
  document.querySelectorAll('[data-action="open-chat"]').forEach((button) => {
    const allowed = canOpenPrivateChatEntry(button.dataset.uid, button.dataset.chatOrigin);
    button.hidden = !allowed;
    button.classList.toggle("hide", !allowed);
    button.setAttribute("aria-disabled", String(!allowed));
  });
  document.querySelectorAll('[data-action="select-conversation"]').forEach((button) => {
    const allowed = canOpenPrivateChatEntry(button.dataset.uid, "conversation");
    button.disabled = !S.conversationBatchMode && !allowed;
    button.setAttribute("aria-disabled", String(!allowed));
  });
  if (refreshChat && S.route === "msg") {
    refreshMessageConversationRegion({
      refreshList: false,
      refreshPane: document.activeElement?.matches?.("#im-text") !== true,
    });
  }
}

function userCard(item, options = {}) {
  const user = item && typeof item === "object" ? item : { nickname: String(item || "用户") };
  const id = String(user.user_id || user.uid || user.id || "");
  const name = user.nickname || user.name || "乐园用户";
  const subtitle = user.subtitle || [id && `UID ${id}`, user.city, user.signature].filter(Boolean).join(" · ") || "等待一次友好的相遇";
  const metaItems = Array.isArray(options.metaItems)
    ? options.metaItems.map((value) => String(value || "").trim()).filter(Boolean)
    : [];
  const description = String(options.description || "").trim();
  const actions = [];
  if (options.accept && id) {
    const applyId = String(user.apply_id || user.relation_id || id);
    actions.push(`<button type="button" class="btn primary small" data-action="agree-friend" data-id="${esc(
      applyId
    )}" data-uid="${esc(id)}">同意</button>`);
  }
  if (options.addFriend && id) {
    const isFriend = user.is_friend === true || String(user.is_friend || "") === "1";
    const isApplied = user.is_friend_apply === true || String(user.is_friend_apply || "") === "1";
    if (isFriend) {
      actions.push('<button type="button" class="btn soft small" disabled>已是好友</button>');
    } else if (isApplied) {
      actions.push('<button type="button" class="btn soft small" disabled>已申请</button>');
    } else {
      actions.push(`<button type="button" class="btn soft small" data-action="add-friend" data-uid="${esc(
        id
      )}">申请好友</button>`);
    }
  }
  const chatOrigin = String(options.chatOrigin || "").trim();
  const renderChatAction = options.chat !== false && options.profile !== false;
  if (renderChatAction && id) {
    const chatAllowed = canOpenPrivateChatEntry(id, chatOrigin);
    actions.push(`<button type="button" class="btn primary small${chatAllowed ? "" : " hide"}" data-action="open-chat" data-uid="${esc(id)}" data-name="${esc(
      name
    )}" data-avatar="${esc(user.avatar || user.portrait || "")}" data-avatar-fallback="${esc(
      user.avatar_fallback || user.avatarFallback || ""
    )}"${
      chatOrigin ? ` data-chat-origin="${esc(chatOrigin)}"` : ""
    } aria-disabled="${String(!chatAllowed)}"${chatAllowed ? "" : " hidden"}>聊天</button>`);
  }
  if (options.follow && id) {
    actions.push(`<button type="button" class="btn soft small" data-action="follow-user" data-uid="${esc(id)}">关注</button>`);
  }
  if (options.unfollow && id) {
    actions.push(`<button type="button" class="btn secondary small" data-action="unfollow-user" data-uid="${esc(id)}">取消关注</button>`);
  }
  if (options.unblock && id) {
    actions.push(`<button type="button" class="btn secondary small" data-action="unblock-user" data-uid="${esc(id)}">移出黑名单</button>`);
  }
  if (options.profile !== false && id) {
    actions.push(`<button type="button" class="btn soft small" data-action="open-profile" data-uid="${esc(id)}"${
      chatOrigin ? ` data-chat-origin="${esc(chatOrigin)}"` : ""
    }>资料</button>`);
  }
  const titleMetaHtml = String(options.titleMetaHtml || "");
  const presence = options.presence && id ? presenceBadgeHtml(id, user, "", true) : "";
  const avatar = avatarHtml(
    user.avatar || user.portrait,
    user.avatar_fallback || user.avatarFallback
  );
  const cardClass = ["user-card", avatar ? "has-avatar" : "", String(options.className || "").trim()]
    .filter(Boolean)
    .join(" ");
  const detailsHtml =
    metaItems.length || description
      ? `${
          metaItems.length
            ? `<div class="card-meta-list">${metaItems
                .map((value) => `<span class="card-meta-item">${esc(value)}</span>`)
                .join("")}</div>`
            : ""
        }${description ? `<p class="card-description">${esc(description)}</p>` : ""}`
      : `<span>${esc(subtitle)}</span>`;
  return `<article class="${esc(cardClass)}">
    ${avatar}
    <div class="card-copy"><div class="card-title-line"><strong>${esc(name)}</strong>${titleMetaHtml}</div>${detailsHtml}</div>
    ${actions.length || presence ? `<div class="card-actions">${presence}${actions.join("")}</div>` : ""}
  </article>`;
}

function formatSocialTime(value) {
  if (value == null || value === "") return "";
  const raw = String(value).trim();
  let date;
  if (/^\d{10,13}$/.test(raw)) {
    const numeric = Number(raw);
    date = new Date(raw.length === 10 ? numeric * 1000 : numeric);
  } else {
    date = new Date(raw);
    if (Number.isNaN(date.getTime())) date = new Date(raw.replace(/-/g, "/"));
  }
  if (Number.isNaN(date.getTime())) return raw;
  const now = new Date();
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
  }
  return date.toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" });
}

function formatVisitorTime(value) {
  if (value == null || value === "") return "";
  const raw = String(value).trim();
  let date;
  if (/^\d{10,13}$/.test(raw)) {
    const numeric = Number(raw);
    date = new Date(raw.length === 10 ? numeric * 1000 : numeric);
  } else {
    date = new Date(raw);
    if (Number.isNaN(date.getTime())) date = new Date(raw.replace(/-/g, "/"));
  }
  if (Number.isNaN(date.getTime())) return raw;
  const pad = (part) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(
    date.getMinutes()
  )}`;
}

function formatBottleTime(value) {
  if (value == null || value === "") return "";
  const raw = String(value).trim();
  let date;
  if (/^\d{10,13}$/.test(raw)) {
    const numeric = Number(raw);
    date = new Date(raw.length === 10 ? numeric * 1000 : numeric);
  } else {
    date = new Date(raw);
    if (Number.isNaN(date.getTime())) date = new Date(raw.replace(/-/g, "/"));
  }
  if (Number.isNaN(date.getTime())) return raw;
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function conversationPeer(item) {
  const conversation = item && typeof item === "object" ? item : {};
  const me = String(S.user?.uid || S.user?.id || "");
  const nestedLast = conversation.lastMessage && typeof conversation.lastMessage === "object"
    ? conversation.lastMessage
    : conversation.last_message && typeof conversation.last_message === "object"
      ? conversation.last_message
      : {};
  const nestedUser = conversation.user || conversation.user_info || conversation.userProfile || {};
  const from = String(
    conversation.from_user_id ||
      conversation.fromUserId ||
      conversation.sender_id ||
      conversation.senderId ||
      nestedLast.fromUserId ||
      nestedLast.from_user_id ||
      ""
  );
  const to = String(
    conversation.to_user_id ||
      conversation.toUserId ||
      conversation.receiver_id ||
      conversation.receiverId ||
      nestedLast.toUserId ||
      nestedLast.to_user_id ||
      ""
  );
  const candidates = [
    conversation.peer_id,
    conversation.conversation_user,
    conversation.peerId,
    conversation.partner_id,
    conversation.partnerId,
    conversation.target_uid,
    conversation.targetUid,
    from && from !== me ? from : "",
    to && to !== me ? to : "",
    conversation.user_id,
    conversation.userId,
    nestedUser.user_id,
    nestedUser.userId,
    nestedUser.uid,
    nestedUser.id,
  ];
  return String(candidates.find((value) => value != null && String(value) && String(value) !== me) || "");
}

function conversationAvatar(item) {
  const conversation = item && typeof item === "object" ? item : {};
  const candidates = [...CONVERSATION_AVATAR_FIELDS.map((key) => conversation[key])];
  CONVERSATION_AVATAR_CONTAINERS.forEach((container) => {
    const nested = conversation[container];
    if (!nested || typeof nested !== "object" || Array.isArray(nested)) return;
    CONVERSATION_AVATAR_FIELDS.forEach((key) => candidates.push(nested[key]));
  });
  const avatar = validAvatarValue(...candidates);
  const failedSource = S.conversationFailedAvatarSources.get(conversationPeer(conversation));
  return avatarSourcesMatch(avatar, failedSource) ? "" : avatar;
}

function conversationAvatarFallback(item) {
  const conversation = item && typeof item === "object" ? item : {};
  const nestedCandidates = CONVERSATION_AVATAR_CONTAINERS.flatMap((container) => {
    const nested = conversation[container];
    if (!nested || typeof nested !== "object" || Array.isArray(nested)) return [];
    return [nested.avatar_fallback, nested.avatarFallback];
  });
  return validAvatarValue(
    conversation.avatar_fallback,
    conversation.avatarFallback,
    ...nestedCandidates
  );
}

function conversationDisplayName(item) {
  const conversation = item && typeof item === "object" ? item : {};
  const nestedUser =
    conversation.user && typeof conversation.user === "object"
      ? conversation.user
      : conversation.user_info && typeof conversation.user_info === "object"
        ? conversation.user_info
        : {};
  return String(
    conversation.nickname || conversation.peer_name || nestedUser.nickname || nestedUser.name || ""
  ).trim();
}

function incomingMessageSenderInfo(message, conversation, peer) {
  const sender = message?.sender && typeof message.sender === "object" ? message.sender : {};
  const target = String(peer || "").trim();
  const cachedProfile = target ? S.conversationProfilesByUid.get(target) : null;
  const explicitCandidates = [
    message?.nick,
    message?.nickname,
    message?.senderName,
    message?.sender_name,
    sender.nick,
    sender.nickname,
    sender.name,
  ];
  const explicitName = String(
    explicitCandidates.find((value) => !conversationNameIsPlaceholder(value, target)) || ""
  ).trim();
  const fallbackCandidates = [
    conversationDisplayName(conversation),
    cachedProfile?.nickname,
    cachedProfile?.name,
  ];
  const fallbackName = String(
    fallbackCandidates.find((value) => !conversationNameIsPlaceholder(value, target)) || ""
  ).trim();
  return { name: explicitName || fallbackName, authoritative: Boolean(explicitName) };
}

function conversationNameIsPlaceholder(name, peer) {
  const value = String(name || "").trim();
  const target = String(peer || "").trim();
  return (
    !value ||
    value === "用户" ||
    value === "游客" ||
    value === "乐园用户" ||
    value === target ||
    value === `用户 ${target}`
  );
}

function conversationEntryDisplayName(conversation, requestedName, peer) {
  const target = String(peer || "").trim();
  const currentName = conversationDisplayName(conversation);
  if (!conversationNameIsPlaceholder(currentName, target)) return currentName;
  const candidate = String(requestedName || "").trim();
  if (!conversationNameIsPlaceholder(candidate, target)) return candidate;
  return target ? `用户 ${target}` : "用户";
}

function conversationProfileNeedsHydration(item) {
  const peer = conversationPeer(item);
  const display = applyCachedConversationProfile(item);
  return Boolean(
    peer &&
      (!conversationAvatar(display) ||
        conversationNameIsPlaceholder(conversationDisplayName(display), peer) ||
        display.profile_resolved !== true)
  );
}

function conversationProfileResolved(profile, peer) {
  if (!profile || typeof profile !== "object") return false;
  if (profile._resolved === false) return false;
  const avatar = validAvatarValue(
    profile.avatar,
    profile.portrait,
    profile.avatar_fallback,
    profile.avatarFallback
  );
  const name = String(profile.nickname || profile.name || "").trim();
  return Boolean(avatar && !conversationNameIsPlaceholder(name, peer));
}

function normalizedConversationProfile(profile, peer) {
  const item = profile && typeof profile === "object" ? profile : {};
  const target = String(peer || item.id || item.uid || item.userID || item.userId || "").trim();
  if (!target) return null;
  const rawName = String(item.nick || item.nickname || item.name || "").trim();
  const nickname = conversationNameIsPlaceholder(rawName, target) ? "" : rawName;
  const avatar = validAvatarValue(item.avatar, item.portrait, item.faceUrl, item.face_url);
  const avatarFallback = validAvatarValue(
    item.avatar_fallback,
    item.avatarFallback,
    item.thumbnail_portrait,
    item.thumbnailPortrait
  );
  if (!nickname && !avatar && !avatarFallback) return null;
  return {
    id: target,
    nickname,
    name: nickname,
    avatar,
    portrait: avatar,
    avatar_fallback: avatarFallback,
    _resolved: Boolean(nickname && avatar) || Boolean(nickname && avatarFallback),
  };
}

function rememberConversationProfile(
  peer,
  profile,
  { allowPreviouslyFailedAvatar = false } = {}
) {
  const target = String(peer || "").trim();
  let incoming = normalizedConversationProfile(profile, target);
  if (!target || !incoming) return false;
  const normalizeAvatarSource = (value) =>
    typeof avatarFailureSource === "function"
      ? avatarFailureSource(value)
      : String(value || "").trim();
  const reportedAvatarSource = normalizeAvatarSource(
    profile?.avatar || profile?.portrait || profile?.faceUrl || profile?.face_url || ""
  );
  const failedAvatarSource = S.conversationFailedAvatarSources?.get?.(target) || "";
  if (
    reportedAvatarSource &&
    reportedAvatarSource === failedAvatarSource &&
    !allowPreviouslyFailedAvatar
  ) {
    incoming = { ...incoming, avatar: "", portrait: "", _resolved: false };
    if (Number(S.conversationAvatarRetryAt?.get?.(target) || 0) <= Date.now()) {
      const retryAt = Date.now() + AVATAR_FAILURE_COOLDOWN_MS;
      S.conversationAvatarRetryAt?.set?.(target, retryAt);
      if (typeof scheduleConversationAvatarRetry === "function") {
        scheduleConversationAvatarRetry(target, retryAt);
      }
    }
  }
  const previous = S.conversationProfilesByUid.get(target) || {};
  const nickname = incoming.nickname || previous.nickname || previous.name || "";
  const avatar = validAvatarValue(
    incoming.avatar,
    incoming.portrait,
    previous.avatar,
    previous.portrait
  );
  const avatarFallback = validAvatarValue(
    incoming.avatar_fallback,
    incoming.avatarFallback,
    previous.avatar_fallback,
    previous.avatarFallback
  );
  const previousAvatarSource = normalizeAvatarSource(previous.avatar || previous.portrait || "");
  const incomingAvatarSource = normalizeAvatarSource(avatar);
  const isRetryingFailedAvatar = Boolean(
    incomingAvatarSource &&
      failedAvatarSource &&
      incomingAvatarSource === failedAvatarSource
  );
  if (
    incomingAvatarSource &&
    incomingAvatarSource !== previousAvatarSource &&
    !isRetryingFailedAvatar
  ) {
    S.conversationFailedAvatarSources?.delete?.(target);
    S.conversationProfileForceRefreshUids?.delete?.(target);
    S.conversationAvatarRetryAt?.delete?.(target);
    S.conversationAvatarRetryTokens?.delete?.(target);
    const timer = S.conversationAvatarRetryTimers?.get?.(target);
    if (timer) clearTimeout(timer);
    S.conversationAvatarRetryTimers?.delete?.(target);
  }
  S.conversationProfilesByUid.set(target, {
    ...previous,
    ...incoming,
    nickname,
    name: nickname,
    avatar,
    portrait: avatar,
    avatar_fallback: avatarFallback,
    _resolved: incoming._resolved === true,
  });
  S.conversationProfileFetchedAt.set(target, Date.now());
  return true;
}

function preserveConversationDisplayName(preferred, fallback) {
  const conversation = preferred && typeof preferred === "object" ? preferred : {};
  const peer = conversationPeer(conversation) || conversationPeer(fallback);
  const currentName = conversationDisplayName(conversation);
  const fallbackName = conversationDisplayName(fallback);
  const currentResolved = conversation.profile_resolved === true;
  const fallbackResolved = fallback?.profile_resolved === true;
  if (
    !peer ||
    (!conversationNameIsPlaceholder(currentName, peer) && !(fallbackResolved && !currentResolved)) ||
    conversationNameIsPlaceholder(fallbackName, peer)
  ) {
    return conversation;
  }
  const currentUser = conversation.user && typeof conversation.user === "object" ? conversation.user : {};
  const fallbackUser = fallback?.user && typeof fallback.user === "object" ? fallback.user : {};
  return {
    ...conversation,
    nickname: fallbackName,
    user: { ...fallbackUser, ...currentUser, nickname: fallbackName },
  };
}

function preserveConversationAvatar(preferred, fallback) {
  const conversation = preferred && typeof preferred === "object" ? preferred : {};
  const currentAvatar = conversationAvatar(conversation);
  const fallbackAvatar = conversationAvatar(fallback);
  const currentAvatarFallback =
    typeof conversationAvatarFallback === "function"
      ? conversationAvatarFallback(conversation)
      : String(conversation.avatar_fallback || conversation.avatarFallback || "").trim();
  const fallbackAvatarFallback =
    typeof conversationAvatarFallback === "function"
      ? conversationAvatarFallback(fallback)
      : String(fallback?.avatar_fallback || fallback?.avatarFallback || "").trim();
  const avatarFallback = currentAvatarFallback || fallbackAvatarFallback;
  let avatar = currentAvatar;
  let inherited = Boolean(conversation._avatar_from_fallback);
  const currentResolved = conversation.profile_resolved === true;
  const fallbackResolved = fallback?.profile_resolved === true;
  if ((!currentAvatar || inherited || (fallbackResolved && !currentResolved)) && fallbackAvatar) {
    avatar = fallbackAvatar;
    inherited = !fallbackResolved;
  }
  if (!avatar && !avatarFallback) return conversation;
  if (
    conversation.avatar === avatar &&
    conversation.avatar_fallback === avatarFallback &&
    Boolean(conversation._avatar_from_fallback) === inherited
  ) {
    return conversation;
  }
  const currentUser = conversation.user && typeof conversation.user === "object" ? conversation.user : {};
  const fallbackUser = fallback?.user && typeof fallback.user === "object" ? fallback.user : {};
  return {
    ...conversation,
    avatar,
    avatar_fallback: avatarFallback,
    _avatar_from_fallback: inherited,
    user: {
      ...fallbackUser,
      ...currentUser,
      avatar,
      avatar_fallback: avatarFallback,
    },
  };
}

function finalizeConversationProfileResolution(conversation, fallback) {
  const current = conversation && typeof conversation === "object" ? conversation : {};
  if (current.profile_resolved === true || fallback?.profile_resolved !== true) return current;
  const peer = conversationPeer(current) || conversationPeer(fallback);
  const fallbackName = conversationDisplayName(fallback);
  const fallbackAvatar = conversationAvatar(fallback);
  const inheritedCompleteProfile = Boolean(
    peer &&
      fallbackAvatar &&
      !conversationNameIsPlaceholder(fallbackName, peer) &&
      conversationDisplayName(current) === fallbackName &&
      conversationAvatar(current) === fallbackAvatar
  );
  if (!inheritedCompleteProfile) return current;
  return { ...current, profile_resolved: true };
}

function normalizeTimConversation(item) {
  const conversation = item && typeof item === "object" ? item : {};
  const profile = conversation.userProfile || conversation.groupProfile || {};
  const conversationID = String(conversation.conversationID || "");
  const peer = String(
    profile.userID ||
      profile.groupID ||
      conversation.peer_id ||
      conversation.peerId ||
      conversation.partnerId ||
      conversation.partner_id ||
      conversationID.replace(/^(C2C|GROUP)/, "")
  );
  const conversationType = profile.groupID || conversationID.startsWith("GROUP") ? "GROUP" : "C2C";
  const last = conversation.lastMessage || conversation.last_message_obj || {};
  const lastEntry = timMessageEntry(last, peer);
  const sdkPreview = String(last.messageForShow || last.message_for_show || last.content || last.text || "").trim();
  const observedAt = Date.now();
  const timestamp =
    last.lastTime ||
    last.last_time ||
    last.time ||
    last.timestamp ||
    conversation.lastMessage?.lastTime ||
    conversation.lastMessage?.timestamp ||
    conversation.updated_at ||
    conversation.updatedAt ||
    "";
  const sequence = timMessageSequence(last);
  return {
    conversation_id: conversationID,
    conversation_type: conversationType,
    source: "tim",
    peer_id: peer,
    nickname: profile.nick || profile.name || profile.userID || peer,
    avatar: validAvatarValue(profile.avatar, profile.portrait, profile.faceUrl, profile.face_url),
    avatar_fallback: validAvatarValue(
      profile.avatar_fallback,
      profile.avatarFallback,
      profile.thumbnail_portrait,
      profile.thumbnailPortrait
    ),
    profile_resolved: conversationProfileResolved(profile, peer),
    last_message:
      !sdkPreview || sdkPreview === "自定义消息" || sdkPreview === "[自定义消息]"
        ? messagePreview(lastEntry)
        : tuiEmojiPreviewText(sdkPreview),
    timestamp,
    activity_sequence: sequence,
    preview_timestamp: timestamp,
    preview_sequence: sequence,
    preview_source: "tim",
    preview_authoritative: true,
    preview_timestamp_inferred: false,
    unread_count: S.conversationAuthorityProvider === "jd-chat" ? 0 : conversationUnreadCount(conversation),
    unread_observed_at: S.conversationAuthorityProvider === "jd-chat" ? 0 : observedAt,
    unread_authoritative: S.conversationAuthorityProvider !== "jd-chat",
  };
}

function isC2CConversation(item) {
  const type = String(item?.conversation_type || item?.channel_type || item?.channelType || "").toUpperCase();
  const id = String(item?.conversation_id || item?.conversationID || "").toUpperCase();
  return !type.includes("GROUP") && !id.startsWith("GROUP");
}

function conversationTimestamp(item) {
  const nestedLast = item?.lastMessage && typeof item.lastMessage === "object"
    ? item.lastMessage
    : item?.last_message && typeof item.last_message === "object"
      ? item.last_message
      : {};
  const raw =
    item?.updated_at ||
    item?.updatedAt ||
    item?.timestamp ||
    item?.msg_timestamp ||
    item?.msgTimestamp ||
    item?.time ||
    item?.created_at ||
    item?.createdAt ||
    nestedLast.timestamp ||
    nestedLast.time ||
    nestedLast.createdAt ||
    0;
  const numeric = Number(raw);
  if (Number.isFinite(numeric) && numeric > 0) return String(Math.trunc(numeric)).length === 10 ? numeric * 1000 : numeric;
  const parsed = Date.parse(String(raw || ""));
  return Number.isFinite(parsed) ? parsed : 0;
}

function conversationPreview(item) {
  const nested = item?.lastMessage && typeof item.lastMessage === "object"
    ? item.lastMessage
    : item?.last_message && typeof item.last_message === "object"
      ? item.last_message
      : {};
  return String(
    (typeof item?.last_message === "string" ? item.last_message : "") ||
      item?.content ||
      item?.message ||
      item?.text ||
      nested.messageForShow ||
      nested.message_for_show ||
      nested.content ||
      nested.text ||
      ""
  );
}

function conversationUnreadCount(item) {
  const raw =
    item?.unread_count ??
    item?.unreadCount ??
    item?.unread ??
    item?.UnreadCount ??
    item?.unread_num ??
    item?.unreadNum ??
    0;
  const value = Number(raw);
  return Number.isFinite(value) && value > 0 ? Math.floor(value) : 0;
}

function conversationPreviewTimestamp(item) {
  const raw =
    item?.preview_timestamp ||
    item?.last_message_timestamp ||
    item?.preview_at ||
    item?.message_timestamp ||
    0;
  return conversationTimestamp({ timestamp: raw });
}

function conversationSequenceValue(value) {
  const raw = String(value ?? "").trim();
  if (!raw) return 0;
  const numeric = Number(raw);
  return Number.isFinite(numeric) && numeric > 0 ? numeric : 0;
}

function conversationActivitySequence(item) {
  return conversationSequenceValue(
    item?.activity_sequence ?? item?.activitySequence ?? item?.msg_sequence ?? item?.msgSeq ?? item?.MsgSeq
  );
}

function conversationActivitySourceRank(item) {
  const source = String(item?.source || "").toLowerCase();
  if (["tim", "tim_rest", "live", "jd_chat", "jd-chat", "local"].includes(source)) return 3;
  if (source === "archive") return 2;
  if (source === "history") return 1;
  return 0;
}

function isJdConversationRevisionItem(item) {
  if (!item || typeof item !== "object") return false;
  const tag = `${String(item.source || "").toLowerCase()}|${String(item.provider || "").toLowerCase()}|${String(item.preview_source || "").toLowerCase()}`;
  if (tag.includes("jd_chat") || tag.includes("jd-chat") || item.jd_unread_authoritative === true) {
    return true;
  }
  const mid = String(item.message_id || item.msg_key || item.msg_uid || "").trim();
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(mid);
}

function compareConversationActivityRevision(left, right) {
  const leftSeq = conversationActivitySequence(left);
  const rightSeq = conversationActivitySequence(right);
  if (
    leftSeq > 0 &&
    rightSeq > 0 &&
    leftSeq !== rightSeq &&
    (isJdConversationRevisionItem(left) || isJdConversationRevisionItem(right))
  ) {
    return leftSeq - rightSeq;
  }
  const byTime = conversationTimestamp(left) - conversationTimestamp(right);
  if (byTime) return byTime;
  const bySequence = leftSeq - rightSeq;
  if (bySequence) return bySequence;
  const byObservation = conversationUnreadObservedAt(left) - conversationUnreadObservedAt(right);
  if (byObservation) return byObservation;
  return conversationActivitySourceRank(left) - conversationActivitySourceRank(right);
}

function conversationPreviewSequence(item) {
  return conversationSequenceValue(
    item?.preview_sequence ?? item?.previewSequence ?? item?.last_message_sequence
  );
}

function compareConversationPreviewRevision(left, right) {
  const leftSeq = conversationPreviewSequence(left);
  const rightSeq = conversationPreviewSequence(right);
  if (
    leftSeq > 0 &&
    rightSeq > 0 &&
    leftSeq !== rightSeq &&
    (isJdConversationRevisionItem(left) || isJdConversationRevisionItem(right))
  ) {
    return leftSeq - rightSeq;
  }
  const byTime = conversationPreviewTimestamp(left) - conversationPreviewTimestamp(right);
  if (byTime) return byTime;
  return leftSeq - rightSeq;
}

function conversationPreviewAuthoritative(item) {
  if (item?.preview_authoritative === true) return true;
  if (item?.preview_authoritative === false || item?.preview_timestamp_inferred === true) return false;
  return ["tim", "tim_rest", "http", "jd_chat", "jd-chat", "local", "message"].includes(
    String(item?.preview_source || item?.source || "").toLowerCase()
  );
}

function conversationPreviewSourceRank(item) {
  const source = String(item?.preview_source || item?.source || "").toLowerCase();
  if (["tim", "tim_rest", "http", "jd_chat", "jd-chat", "local", "message"].includes(source)) return 3;
  if (source === "archive") return 2;
  if (source === "history") return 1;
  return 0;
}

function conversationPreviewNeedsRefresh(activityItem, previewItem) {
  const activityTimestamp = conversationTimestamp(activityItem);
  if (!activityTimestamp) return false;
  if (!conversationPreview(previewItem)) return true;
  const previewTimestamp = conversationPreviewTimestamp(previewItem);
  if (!previewTimestamp || activityTimestamp > previewTimestamp) return true;
  if (activityTimestamp < previewTimestamp) return false;
  const activitySequence = conversationActivitySequence(activityItem);
  const previewSequence = conversationPreviewSequence(previewItem);
  if (activitySequence && (!previewSequence || activitySequence > previewSequence)) return true;
  return !conversationPreviewAuthoritative(previewItem);
}

function conversationUnreadObservedAt(item) {
  const raw = item?.unread_observed_at || item?.summary_observed_at || item?.observed_at || 0;
  return conversationTimestamp({ timestamp: raw });
}

function conversationUnreadAuthoritative(item) {
  if (item?.unread_authoritative === true) return true;
  if (item?.unread_authoritative === false) return false;
  return ["tim", "tim_rest", "live", "jd_chat", "jd-chat", "local"].includes(
    String(item?.source || "").toLowerCase()
  );
}

function normalizeConversationSummary(item, { authority = "live", observedAt = Date.now() } = {}) {
  const conversation = item && typeof item === "object" ? { ...item } : {};
  const source = String(conversation.source || authority || "").toLowerCase();
  const preview = conversationPreview(conversation);
  const previewTimestamp = conversationPreviewTimestamp(conversation);
  const archive = authority === "archive" || source === "archive";
  const observedUnreadCount = conversationUnreadCount(conversation);
  const unreadAuthoritative = archive
    ? false
    : conversation.unread_authoritative == null
      ? true
      : conversation.unread_authoritative === true;
  return {
    ...conversation,
    source: conversation.source || authority,
    last_message: preview,
    content: preview,
    preview_timestamp: preview ? previewTimestamp : 0,
    preview_sequence: preview ? conversation.preview_sequence || conversation.previewSequence || "" : "",
    preview_source: conversation.preview_source || (preview ? source || authority : ""),
    preview_authoritative:
      Boolean(preview) && conversation.preview_authoritative == null
        ? conversationPreviewAuthoritative(conversation)
        : Boolean(preview) && conversation.preview_authoritative === true,
    preview_timestamp_inferred: conversation.preview_timestamp_inferred === true,
    unread_count: unreadAuthoritative ? observedUnreadCount : 0,
    unread: unreadAuthoritative ? observedUnreadCount : 0,
    unread_observed_at: unreadAuthoritative
      ? conversation.unread_observed_at || observedAt
      : conversation.unread_observed_at || 0,
    unread_authoritative: unreadAuthoritative,
  };
}

function filterDismissedConversations(items) {
  let storageChanged = false;
  const visible = items.filter((item) => {
    const peer = conversationPeer(item);
    if (!peer || !S.dismissedConversationPeers.has(peer)) return true;
    const hiddenThrough = Number(S.dismissedConversationPeers.get(peer) || 0);
    if (conversationTimestamp(item) <= hiddenThrough) return false;
    S.dismissedConversationPeers.delete(peer);
    storageChanged = true;
    return true;
  });
  if (storageChanged) persistDismissedConversationPeers();
  return visible;
}

function applyConversationReadOverride(peer, item) {
  const isJdItem =
    typeof isJdConversationRevisionItem === "function" && isJdConversationRevisionItem(item);
  const itemSeq =
    isJdItem && typeof conversationActivitySequence === "function"
      ? conversationActivitySequence(item)
      : 0;
  const localReadSeq = Number(S.readConversationSequences?.get?.(peer) || 0);
  if (isJdItem && itemSeq > 0) {
    if (localReadSeq > 0) {
      if (itemSeq > localReadSeq) {
        S.readConversationPeers.delete(peer);
        S.readConversationSequences?.delete?.(peer);
        if (typeof persistReadConversationPeers === "function") {
          persistReadConversationPeers();
        }
        return item.read_through_at ? { ...item, read_through_at: "" } : item;
      }
      return { ...item, unread_count: 0, unread: 0 };
    }
    if (!S.readConversationPeers.has(peer) && item?.unread_authoritative === true) {
      return item;
    }
  }
  const serverReadThrough =
    typeof conversationReadThroughTimestamp === "function"
      ? conversationReadThroughTimestamp(item)
      : 0;
  const latest = conversationTimestamp(item);
  if (serverReadThrough > 0 && (latest === 0 || latest <= serverReadThrough)) {
    if (typeof rememberConversationReadThrough === "function") {
      rememberConversationReadThrough(peer, serverReadThrough);
    } else {
      S.readConversationPeers.set(
        peer,
        Math.max(Number(S.readConversationPeers.get(peer) || 0), serverReadThrough)
      );
    }
  }
  const hasLocalOverride = S.readConversationPeers.has(peer);
  if (!hasLocalOverride && !(serverReadThrough > 0)) return item;
  const readThrough = Math.max(
    hasLocalOverride ? Number(S.readConversationPeers.get(peer) || 0) : 0,
    serverReadThrough
  );
  if (latest > readThrough) {
    S.readConversationPeers.delete(peer);
    S.readConversationSequences?.delete?.(peer);
    if (typeof persistReadConversationPeers === "function") {
      persistReadConversationPeers();
    }
    return item.read_through_at ? { ...item, read_through_at: "" } : item;
  }
  return { ...item, unread_count: 0, unread: 0 };
}

function mergeConversationPair(preferred, fallback) {
  const primary = normalizeConversationSummary(preferred, {
    authority: String(preferred?.source || "live").toLowerCase() === "archive" ? "archive" : "live",
  });
  const secondary = normalizeConversationSummary(fallback, {
    authority: String(fallback?.source || "live").toLowerCase() === "archive" ? "archive" : "live",
  });
  const primaryActivity = conversationTimestamp(primary);
  const secondaryActivity = conversationTimestamp(secondary);
  const activityWinner = compareConversationActivityRevision(primary, secondary) >= 0
    ? primary
    : secondary;
  const activityFallback = activityWinner === primary ? secondary : primary;
  const previewWinner = [primary, secondary]
    .filter((item) => conversationPreview(item))
    .sort((a, b) => {
      const byRevision = compareConversationPreviewRevision(b, a);
      if (byRevision) return byRevision;
      return conversationPreviewSourceRank(b) - conversationPreviewSourceRank(a);
    })[0];
  const isJdCandidate = (candidate) => {
    const tag = `${String(candidate?.source || "").toLowerCase()}|${String(candidate?.provider || "").toLowerCase()}`;
    return (
      tag.includes("jd_chat") ||
      tag.includes("jd-chat") ||
      candidate?.jd_unread_authoritative === true
    );
  };
  const isCompatTimCandidate = (candidate) => {
    if (isJdCandidate(candidate)) return false;
    const src = String(candidate?.source || "").toLowerCase();
    const prv = String(candidate?.provider || "").toLowerCase();
    return src === "tim" || src === "tim_rest" || prv === "tim" || prv === "tim_rest";
  };
  const hasJdAuthority = isJdCandidate(primary) || isJdCandidate(secondary);
  const unreadCandidates = [primary, secondary].filter(conversationUnreadAuthoritative);
  const unreadWinner = unreadCandidates
    .sort((a, b) => {
      const aJd = isJdCandidate(a);
      const bJd = isJdCandidate(b);
      const aTim = isCompatTimCandidate(a);
      const bTim = isCompatTimCandidate(b);
      // JD Chat owns authoritative unread counters in APK v162; legacy TIM SDK
      // arrivals cannot clear suspended TIM REST state (60020) and must never
      // overwrite a JD unread snapshot (including unread_count === 0).
      if ((aJd && bTim) || (bJd && aTim)) {
        return aJd ? -1 : 1;
      }
      const aCount = conversationUnreadCount(a);
      const bCount = conversationUnreadCount(b);
      // A fresh provider/JD summary carrying unread messages must not be
      // hidden by a newer local ``unread=0`` optimistic snapshot.  Explicit
      // read state is applied below by applyConversationReadOverride, so a
      // real message newer than the read watermark still surfaces a badge.
      if (aCount !== bCount && (aCount === 0 || bCount === 0)) {
        const aSource = String(a?.source || a?.provider || "").toLowerCase();
        const bSource = String(b?.source || b?.provider || "").toLowerCase();
        const liveSources = new Set(["tim", "tim_rest", "live", "http", "jd_chat", "jd-chat"]);
        const aLive = liveSources.has(aSource);
        const bLive = liveSources.has(bSource);
        if (aLive !== bLive) return aLive ? -1 : 1;
      }
      const byObserved = conversationUnreadObservedAt(b) - conversationUnreadObservedAt(a);
      if (byObserved) return byObserved;
      return conversationActivitySourceRank(b) - conversationActivitySourceRank(a);
    })[0];
  const primaryReadThrough =
    typeof conversationReadThroughTimestamp === "function"
      ? conversationReadThroughTimestamp(primary)
      : 0;
  const secondaryReadThrough =
    typeof conversationReadThroughTimestamp === "function"
      ? conversationReadThroughTimestamp(secondary)
      : 0;
  const mergedReadThrough =
    primaryReadThrough >= secondaryReadThrough
      ? primary.read_through_at || secondary.read_through_at || ""
      : secondary.read_through_at || primary.read_through_at || "";
  const mergedBase = {
    ...activityFallback,
    ...activityWinner,
    ...(hasJdAuthority
      ? {
          source: "jd_chat",
          provider: "jd-chat",
          jd_unread_authoritative: true,
        }
      : {}),
    ...(mergedReadThrough ? { read_through_at: mergedReadThrough } : {}),
    timestamp: Math.max(primaryActivity, secondaryActivity),
    last_message: previewWinner ? conversationPreview(previewWinner) : "",
    content: previewWinner ? conversationPreview(previewWinner) : "",
    preview_timestamp: previewWinner ? conversationPreviewTimestamp(previewWinner) : 0,
    preview_sequence: previewWinner?.preview_sequence || previewWinner?.previewSequence || "",
    preview_source: previewWinner?.preview_source || previewWinner?.source || "",
    preview_authoritative: previewWinner ? conversationPreviewAuthoritative(previewWinner) : false,
    preview_timestamp_inferred: previewWinner?.preview_timestamp_inferred === true,
    preview_stale: conversationPreviewNeedsRefresh(activityWinner, previewWinner),
    unread_count: unreadWinner ? conversationUnreadCount(unreadWinner) : 0,
    unread: unreadWinner ? conversationUnreadCount(unreadWinner) : 0,
    unread_observed_at: unreadWinner?.unread_observed_at || 0,
    unread_authoritative: Boolean(unreadWinner),
  };
  let merged = preserveConversationDisplayName(mergedBase, activityFallback);
  merged = preserveConversationAvatar(merged, activityFallback);
  merged = finalizeConversationProfileResolution(merged, activityFallback);
  const peer = conversationPeer(merged);
  if (peer) merged = applyConversationReadOverride(peer, merged);
  return merged;
}

function mergeConversationSources(history, cached) {
  const byPeer = new Map();
  history.filter(isC2CConversation).filter(conversationInSelectedRange).forEach((item) => {
    const peer = conversationPeer(item);
    if (peer) {
      const normalized = normalizeConversationSummary(item, {
        authority: String(item?.source || "").toLowerCase() === "archive" ? "archive" : "live",
      });
      const current = byPeer.get(peer);
      byPeer.set(peer, current ? mergeConversationPair(normalized, current) : applyConversationReadOverride(peer, normalized));
    }
  });
  cached.filter(isC2CConversation).filter(conversationInSelectedRange).forEach((item) => {
    const peer = conversationPeer(item);
    if (!peer) return;
    const normalized = normalizeConversationSummary(item, {
      authority: String(item?.source || "").toLowerCase() === "archive" ? "archive" : "live",
    });
    const current = byPeer.get(peer);
    byPeer.set(peer, current ? mergeConversationPair(current, normalized) : applyConversationReadOverride(peer, normalized));
  });
  return filterDismissedConversations(
    [...byPeer.values()]
      .sort((a, b) => {
        const aSeq = isJdConversationRevisionItem(a) ? conversationActivitySequence(a) : 0;
        const bSeq = isJdConversationRevisionItem(b) ? conversationActivitySequence(b) : 0;
        if (aSeq > 0 && bSeq > 0 && aSeq !== bSeq) return bSeq - aSeq;
        return conversationTimestamp(b) - conversationTimestamp(a);
      })
      .map(applyCachedConversationProfile)
  );
}

function applyCachedConversationProfile(item) {
  const conversation = item && typeof item === "object" ? item : {};
  const peer = conversationPeer(conversation);
  if (!peer || !S.conversationProfilesByUid.has(peer)) return conversation;
  const profile = S.conversationProfilesByUid.get(peer);
  if (!profile) return conversation;
  const nestedUser = conversation.user && typeof conversation.user === "object" ? conversation.user : {};
  const currentAvatar = conversationAvatar(conversation);
  const profileAvatar = validAvatarValue(profile.avatar, profile.portrait);
  const currentAvatarFallback =
    typeof conversationAvatarFallback === "function"
      ? conversationAvatarFallback(conversation)
      : String(conversation.avatar_fallback || conversation.avatarFallback || "").trim();
  const profileAvatarFallback = validAvatarValue(
    profile.avatar_fallback,
    profile.avatarFallback
  );
  const avatarFallback = profileAvatarFallback || currentAvatarFallback;
  const currentName = conversationDisplayName(conversation);
  const profileName = String(profile.nickname || profile.name || "").trim();
  const preferCachedProfile = conversation.profile_resolved !== true;
  const useProfileAvatar = Boolean(
    profileAvatar &&
      (preferCachedProfile || !currentAvatar || Boolean(conversation._avatar_from_fallback))
  );
  const avatar = useProfileAvatar ? profileAvatar : currentAvatar || profileAvatar;
  const inherited = useProfileAvatar
    ? false
    : currentAvatar
      ? Boolean(conversation._avatar_from_fallback)
      : Boolean(profileAvatar);
  const useProfileName = Boolean(
    profileName &&
      !conversationNameIsPlaceholder(profileName, peer) &&
      (preferCachedProfile || conversationNameIsPlaceholder(currentName, peer))
  );
  const name = useProfileName ? profileName : currentName || profileName || `用户 ${peer}`;
  const profileResolved = conversationProfileResolved(profile, peer);
  if (
    conversation.avatar === avatar &&
    conversation.avatar_fallback === avatarFallback &&
    conversation.nickname === name &&
    Boolean(conversation._avatar_from_fallback) === inherited &&
    conversation.profile_resolved === profileResolved
  ) {
    return conversation;
  }
  return {
    ...conversation,
    nickname: name,
    avatar,
    avatar_fallback: avatarFallback,
    _avatar_from_fallback: inherited,
    profile_resolved: profileResolved,
    user: {
      ...nestedUser,
      ...profile,
      nickname: name,
      avatar,
      avatar_fallback: avatarFallback,
    },
  };
}

function timUserProfileRows(result) {
  const data = result?.data ?? result;
  if (Array.isArray(data)) return data;
  if (!data || typeof data !== "object") return [];
  for (const key of ["userProfileList", "profileList", "users", "items", "list"]) {
    if (Array.isArray(data[key])) return data[key];
  }
  return [];
}

function rememberTimConversationProfiles(rows) {
  let changed = false;
  (Array.isArray(rows) ? rows : []).forEach((item) => {
    if (!item || typeof item !== "object") return;
    const peer = String(item.userID || item.userId || item.uid || item.id || "").trim();
    if (rememberConversationProfile(peer, item)) changed = true;
  });
  if (changed) persistConversationProfiles();
}

function renderHydratedConversationProfiles() {
  const previous = S.conversations;
  const next = previous.map(applyCachedConversationProfile);
  const changed = next.some((item, index) => item !== previous[index]);
  S.conversations = next;
  if (changed && S.route === "msg") {
    const active = next.find((item) => conversationPeer(item) === S.activePeer);
    const activeName = conversationDisplayName(active);
    if (activeName && !conversationNameIsPlaceholder(activeName, S.activePeer)) {
      S.activePeerName = activeName;
      const heading = document.querySelector(".chat-head h2");
      if (heading) {
        heading.textContent = activeName;
        heading.title = activeName;
      }
    }
    refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
  }
  return changed;
}

function conversationProfileForPeer(rows, peer) {
  const profiles = Array.isArray(rows) ? rows : [];
  const exact = profiles.find((item) => String(item?.id || item?.uid || "") === peer);
  if (exact) return exact;
  const idless = profiles.filter((item) => !String(item?.id || item?.uid || "").trim());
  return profiles.length === 1 && idless.length === 1 ? idless[0] : null;
}

function conversationProfileSdkAvailable() {
  return Boolean(
    S.imConnected &&
      S.imMode === "sdk" &&
      S.chat &&
      typeof S.chat.getUserProfile === "function"
  );
}

async function waitForConversationProfileSdk() {
  if (conversationProfileSdkAvailable()) return true;
  if (!(S.directImCredentialsEnabled && S.proactivePrivateMessageEnabled)) return false;
  const deadline = Date.now() + CONVERSATION_PROFILE_SDK_WAIT_MS;
  while (Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, 50));
    if (conversationProfileSdkAvailable()) return true;
  }
  return conversationProfileSdkAvailable();
}

function conversationPeerNeedsHydration(peer) {
  return S.conversations.some(
    (item) => conversationPeer(item) === peer && conversationProfileNeedsHydration(item)
  );
}

async function hydrateConversationProfiles() {
  const now = Date.now();
  const peers = [...new Set(
    S.conversations
      .filter(isC2CConversation)
      .filter(conversationProfileNeedsHydration)
      .map(conversationPeer)
      .filter(
        (peer) => {
          const avatarRetryAt = Number(S.conversationAvatarRetryAt.get(peer) || 0);
          if (avatarRetryAt > now) return false;
          const fetchedAt = Number(S.conversationProfileFetchedAt.get(peer) || 0);
          const ttl = conversationPeerNeedsHydration(peer)
            ? CONVERSATION_PROFILE_ERROR_TTL_MS
            : CONVERSATION_PROFILE_TTL_MS;
          return (
            peer &&
            now - fetchedAt >= ttl &&
            !S.conversationProfileLoadingUids.has(peer)
          );
        }
      )
  )];
  if (!peers.length) return;
  peers.forEach((peer) => S.conversationProfileLoadingUids.add(peer));
  try {
    if (await waitForConversationProfileSdk()) {
      const chunks = [];
      for (let index = 0; index < peers.length; index += 100) chunks.push(peers.slice(index, index + 100));
      const results = await Promise.allSettled(
        chunks.map((userIDList) =>
          withTimeout(S.chat.getUserProfile({ userIDList }), 9000, "获取会话头像")
        )
      );
      results.forEach((result) => {
        if (result.status === "fulfilled") rememberTimConversationProfiles(timUserProfileRows(result.value));
      });
      renderHydratedConversationProfiles();
    }

    const unresolved = peers.filter(conversationPeerNeedsHydration);
    const restBatches = [];
    for (const forceRefresh of [true, false]) {
      const group = unresolved.filter(
        (peer) => S.conversationProfileForceRefreshUids.has(peer) === forceRefresh
      );
      for (let index = 0; index < group.length; index += CONVERSATION_PROFILE_REST_BATCH_SIZE) {
        restBatches.push({
          batch: group.slice(index, index + CONVERSATION_PROFILE_REST_BATCH_SIZE),
          forceRefresh,
        });
      }
    }
    for (const { batch, forceRefresh } of restBatches) {
      try {
        const { data } = await api(
          `/api/profile/users?uids=${encodeURIComponent(batch.join(","))}${
            forceRefresh ? "&refresh=1" : ""
          }`,
          { timeout: 8000 }
        );
        const profiles = itemsOf(data);
        const pending = new Set(
          (Array.isArray(data?.pending_uids) ? data.pending_uids : [])
            .map((peer) => String(peer || "").trim())
            .filter(Boolean)
        );
        batch.forEach((peer) => {
          const profile = conversationProfileForPeer(profiles, peer);
          const allowPreviouslyFailedAvatar =
            S.conversationProfileForceRefreshUids.has(peer);
          if (
            !rememberConversationProfile(peer, profile, {
              allowPreviouslyFailedAvatar,
            })
          ) {
            S.conversationProfileFetchedAt.set(
              peer,
              pending.has(peer)
                ? Date.now() - CONVERSATION_PROFILE_ERROR_TTL_MS + Math.max(1000, Number(data?.retry_after || 2) * 1000)
                : Date.now()
            );
          }
        });
        if (pending.size) {
          setTimeout(
            () => void hydrateConversationProfiles(),
            Math.max(1000, Number(data?.retry_after || 2) * 1000)
          );
        }
      } catch {
        batch.forEach((peer) => S.conversationProfileFetchedAt.set(peer, Date.now()));
      }
      persistConversationProfiles();
      renderHydratedConversationProfiles();
    }
  } finally {
    peers.forEach((peer) => S.conversationProfileLoadingUids.delete(peer));
  }
}

async function setShowAllConversations(
  enabled,
  { persistRemote = true, notify = true } = {}
) {
  const next = Boolean(enabled);
  if (next === S.showAllConversations) return;
  if (persistRemote) {
    const account = messageSyncAccountId();
    const sessionGeneration = S.sessionGeneration;
    if (!S.authenticated || !account) throw new Error("登录状态已失效，请重新登录");
    const { status, data } = await api("/api/preferences/conversations", {
      method: "PUT",
      body: JSON.stringify({ show_all_conversations: next }),
      timeout: 7000,
    });
    if (
      sessionGeneration !== S.sessionGeneration ||
      account !== messageSyncAccountId()
    ) {
      return;
    }
    if (
      status !== 200 ||
      data?.ok !== true ||
      data.show_all_conversations !== next
    ) {
      throw new Error(errorInfo(data, "聊天列表设置未保存").title);
    }
  }
  S.showAllConversations = next;
  persistConversationPreference();
  clearViewCacheKey("settings");
  if (S.route === "settings") {
    const checkbox = document.querySelector('input[data-setting="show-all-conversations"]');
    if (checkbox) checkbox.checked = next;
  }
  S.conversationLastRefreshAt = 0;
  S.conversationNextRefreshAt = 0;
  S.conversationArchiveLoadedAt = 0;
  S.messageLastSummarySyncAt = 0;
  if (!next) {
    S.conversations = S.conversations.filter(conversationInSelectedRange);
    if (S.activePeer && !S.conversations.some((item) => conversationPeer(item) === S.activePeer)) {
      closeActiveConversationForRemoval();
    }
    recalculateUnreadTotal();
    refreshMessageConversationRegion({ refreshList: true, refreshPane: true });
  }
  const pendingRequests = [
    S.conversationRefreshPromise,
    S.conversationArchivePromise,
  ].filter(Boolean);
  if (pendingRequests.length) await Promise.allSettled(pendingRequests);
  if (S.showAllConversations !== next) return;
  await Promise.allSettled([
    refreshConversationSummary({ force: true }),
    loadArchivedConversationSummary({ force: true }),
  ]);
  if (S.showAllConversations !== next) return;
  const checkbox = document.querySelector('input[data-setting="show-all-conversations"]');
  if (checkbox) checkbox.checked = S.showAllConversations;
  if (notify) toast(next ? "已显示全部会话" : "已隐藏一周前未联系的会话");
}

function conversationCard(item) {
  const conversation = item && typeof item === "object" ? item : {};
  const peer = conversationPeer(conversation);
  const nestedUser = conversation.user || conversation.user_info || {};
  const name =
    conversation.nickname ||
    conversation.peer_name ||
    nestedUser.nickname ||
    nestedUser.name ||
    (peer ? `用户 ${peer}` : "聊天");
  const avatar = conversationAvatar(conversation);
  const avatarFallback = conversationAvatarFallback(conversation);
  const avatarMarkup = peer
    ? conversationAvatarHtml(avatar, peer, avatarFallback)
    : avatarFallback
      ? conversationAvatarHtml(avatar, "", avatarFallback)
      : conversationAvatarHtml(avatar);
  const preview = tuiEmojiPreviewText(
    conversation.last_message ||
    conversation.message ||
    conversation.content ||
    conversation.text ||
    "打开对话继续聊聊"
  );
  const time = formatSocialTime(
    conversation.updated_at ||
      conversation.timestamp ||
      conversation.msg_timestamp ||
      conversation.msgTimestamp ||
      conversation.time ||
      conversation.created_at
  );
  const unread = conversationUnreadCount(conversation);
  const active = peer && peer === S.activePeer;
  const chatAllowed = canOpenPrivateChatEntry(peer, "conversation");
  const chatDisabled = !S.conversationBatchMode && !chatAllowed;
  const batchSelected = S.conversationBatchMode && S.selectedConversationPeers.has(peer);
  const selectionLabel = `${batchSelected ? "取消选择" : "选择"}与 ${name} 的聊天`;
  const cardLabel = S.conversationBatchMode
    ? selectionLabel
    : chatAllowed
      ? `打开与 ${name} 的聊天`
      : `当前无法打开与 ${name} 的聊天`;
  const presence = peer
    ? presenceBadgeHtml(peer, { ...nestedUser, ...conversation }, "presence-compact", true)
    : "";
  const selectionControl = S.conversationBatchMode
    ? `<label class="conversation-select-control"><input type="checkbox" data-action="toggle-conversation-selection" data-uid="${esc(
        peer
      )}" aria-label="${esc(selectionLabel)}" ${batchSelected ? "checked" : ""} /></label>`
    : "";
  const deleteAction = S.conversationBatchMode
    ? ""
    : `<button type="button" class="btn danger small conversation-delete-action" data-action="delete-conversation" data-uid="${esc(
        peer
      )}" data-name="${esc(name)}" aria-label="从聊天列表删除与 ${esc(
        name
      )} 的聊天" aria-hidden="true" tabindex="-1">删除</button>`;
  return `<div class="conversation-item${S.conversationBatchMode ? " is-batch-selecting" : ""}${
    batchSelected ? " is-selected" : ""
  }" data-conversation-item data-uid="${esc(peer)}">
    ${selectionControl}
    <button type="button" class="conversation-card${active ? " on" : ""}" data-action="select-conversation" data-uid="${esc(
      peer
    )}" data-name="${esc(name)}" data-avatar="${esc(avatar || "")}" data-avatar-fallback="${esc(
      avatarFallback || ""
    )}" data-chat-origin="conversation" aria-label="${esc(cardLabel)}" ${
      S.conversationBatchMode ? `aria-pressed="${String(batchSelected)}"` : ""
    } aria-disabled="${String(!chatAllowed)}"${chatDisabled ? " disabled" : ""} title="${esc(
      chatAllowed ? name : "当前私聊权限不可用"
    )}">
      ${avatarMarkup}
      <span class="conversation-copy"><span class="conversation-title-line"><strong>${esc(name)}</strong>${presence}</span><span class="conversation-preview">${esc(
        preview
      )}</span></span>
      <span class="conversation-meta">${time ? `<time>${esc(time)}</time>` : ""}${
      unread > 0 ? `<span class="unread-badge" aria-label="${esc(unread)} 条未读">${esc(unread > 99 ? "99+" : unread)}</span>` : ""
    }</span>
    </button>
    ${deleteAction}
  </div>`;
}

function visitorCard(item, visitType = "seen_me") {
  const user = item && typeof item === "object" ? item : {};
  const visitTime = formatVisitorTime(
    user.visit_time ||
      user.visitTime ||
      user.visited_at ||
      user.visitedAt ||
      user.view_time ||
      user.viewTime ||
      user.time ||
      user.created_at ||
      user.createdAt ||
      user.custom_time ||
      user.customTime
  );
  const copy = { ...user };
  const timeLabel = visitType === "seen_by_me" ? "访问时间" : "来访时间";
  if (visitTime) copy.subtitle = [user.subtitle, `${timeLabel} ${visitTime}`].filter(Boolean).join(" · ");
  return userCard(copy, { chat: true, profile: true, presence: true, chatOrigin: "visitors" });
}

function friendListHtml(items) {
  if (!items.length) {
    return `<div class="empty-state"><div><strong>通讯录还是空的</strong><span>同意好友申请后，对方会出现在这里</span><button type="button" class="btn soft small" data-action="social-open-tab" data-tab="apply">查看好友申请</button></div></div>`;
  }
  const groups = new Map();
  items.forEach((item) => {
    const rawLetter = String(item.letter || item.letters || "").trim().toUpperCase();
    const letter = /^[A-Z]$/.test(rawLetter) ? rawLetter : "其他";
    if (!groups.has(letter)) groups.set(letter, []);
    groups.get(letter).push(item);
  });
  const letters = [...groups.keys()].sort((a, b) =>
    a === "其他" ? 1 : b === "其他" ? -1 : a.localeCompare(b)
  );
  return `<div class="contact-book">${letters
    .map(
      (letter) => `<section class="contact-group"><h3>${esc(letter)}</h3><div class="stack">${groups
        .get(letter)
        .map((item) => {
          const searchText = [item.nickname, item.name, item.id, item.uid, item.city].filter(Boolean).join(" ").toLowerCase();
          return `<div data-friend-row data-search-text="${esc(searchText)}">${userCard(item, {
            chat: true,
            profile: true,
            presence: true,
            chatOrigin: "friends",
          })}</div>`;
        })
        .join("")}</div></section>`
    )
    .join("")}</div><div id="friend-search-empty" class="empty-state compact-empty hide"><div><strong>没有找到好友</strong><span>换一个昵称或 UID 试试</span></div></div>`;
}

function friendApplicationDirection(item) {
  const direction = String(item?.direction || "").toLowerCase();
  return ["incoming", "outgoing"].includes(direction) ? direction : "unknown";
}

function friendApplicationStatus(item) {
  const status = String(item?.status || "").toLowerCase();
  return ["pending", "accepted", "rejected", "cancelled", "expired"].includes(status)
    ? status
    : item?.is_friend === true || String(item?.agree || "") === "1"
      ? "accepted"
      : "pending";
}

function friendApplicationCard(item) {
  const direction = friendApplicationDirection(item);
  const status = friendApplicationStatus(item);
  const directionLabel =
    item?.direction_label ||
    (direction === "incoming" ? "对方向我申请" : direction === "outgoing" ? "我向对方申请" : "申请方向待确认");
  const statusLabel =
    item?.status_label ||
    (status === "accepted"
      ? "已成为好友"
      : status === "rejected"
        ? direction === "outgoing"
          ? "对方已拒绝"
          : "已拒绝"
        : status === "cancelled"
          ? "申请已取消"
          : status === "expired"
            ? "申请已失效"
            : direction === "incoming"
              ? "等待你处理"
              : direction === "outgoing"
                ? "等待对方同意"
                : "等待确认");
  const leaveWords = String(item?.leave_words || item?.yourleavewords || "").trim();
  const requestTime = formatSocialTime(item?.request_time || item?.time || item?.created_at);
  const relationshipCopy =
    direction === "incoming"
      ? "对方向你发起好友申请"
      : direction === "outgoing"
        ? "你向对方发起好友申请"
        : "好友申请记录";
  const subtitle = [relationshipCopy, leaveWords && `留言：${leaveWords}`, requestTime && `申请时间 ${requestTime}`]
    .filter(Boolean)
    .join(" · ");
  const titleMetaHtml = `<span class="friend-application-direction friend-application-direction--${direction}">${esc(
    directionLabel
  )}</span><span class="friend-application-status friend-application-status--${status}">${esc(statusLabel)}</span>`;
  const canAccept = direction === "incoming" && status === "pending" && item?.can_accept !== false;
  const applicationKey = String(item?.apply_id || `${direction}:${item?.id || item?.uid || ""}`);
  return `<div class="friend-application-card friend-application-card--${direction}" data-friend-application-key="${esc(
    applicationKey
  )}">${userCard(
    { ...item, subtitle },
    { profile: true, accept: canAccept, titleMetaHtml }
  )}</div>`;
}

function friendApplicationGroupHtml(direction, items) {
  const incoming = direction === "incoming";
  const title = incoming ? "收到的申请" : direction === "outgoing" ? "发出的申请" : "其他申请记录";
  const detail = incoming
    ? "其他用户申请添加当前账号为好友"
    : direction === "outgoing"
      ? "当前账号主动申请添加的用户"
      : "服务端没有提供明确的申请方向";
  return `<section class="friend-application-group friend-application-group--${direction}" data-friend-application-group="${direction}"><div class="friend-application-group-head"><div><h3>${title}</h3><p>${detail}</p></div><span data-friend-application-count>${items.length} 条</span></div><div class="stack" data-friend-application-stack>${items
    .map(friendApplicationCard)
    .join("")}</div><div class="friend-application-empty" data-friend-application-empty${
    items.length ? " hidden" : ""
  }>${incoming ? "暂无收到的申请" : direction === "outgoing" ? "暂无发出的申请" : "暂无其他申请记录"}</div></section>`;
}

function friendApplicationGroupsHtml(items) {
  const incoming = items.filter((item) => friendApplicationDirection(item) === "incoming");
  const outgoing = items.filter((item) => friendApplicationDirection(item) === "outgoing");
  const unknown = items.filter((item) => friendApplicationDirection(item) === "unknown");
  return `<div class="friend-application-groups">${friendApplicationGroupHtml(
    "incoming",
    incoming
  )}${friendApplicationGroupHtml("outgoing", outgoing)}${
    unknown.length ? friendApplicationGroupHtml("unknown", unknown) : ""
  }</div>`;
}

function friendApplicationsHtml(envelope) {
  if (envelope && envelope.ok === false) {
    const info = errorInfo(envelope);
    return emptyState(info.title, info.detail || "好友申请暂时无法加载", actionRoute(info.action));
  }
  const items = itemsOf(envelope);
  const nextPage = String(envelope?.next_page || "").trim();
  const content = items.length
    ? friendApplicationGroupsHtml(items)
    : emptyState("暂无好友申请", "收到或发出的申请会显示在这里");
  return `<div data-friend-application-items>${content}</div>${
    nextPage
      ? `<div class="moment-load-more" data-friend-application-more><button type="button" class="btn secondary" data-action="friend-apply-load-more" data-page="${esc(
          nextPage
        )}">加载更多申请</button></div>`
      : ""
  }`;
}

function appendFriendApplicationItems(container, items) {
  if (!container || !items.length) return;
  if (!container.querySelector(".friend-application-groups")) {
    container.innerHTML = friendApplicationGroupsHtml([]);
  }
  const groups = container.querySelector(".friend-application-groups");
  const existing = new Set(
    [...container.querySelectorAll("[data-friend-application-key]")].map((item) => item.dataset.friendApplicationKey)
  );
  items.forEach((item) => {
    const direction = friendApplicationDirection(item);
    const key = String(item?.apply_id || `${direction}:${item?.id || item?.uid || ""}`);
    if (existing.has(key)) return;
    existing.add(key);
    let group = groups?.querySelector(`[data-friend-application-group="${direction}"]`);
    if (!group && groups) {
      groups.insertAdjacentHTML("beforeend", friendApplicationGroupHtml(direction, []));
      group = groups.querySelector(`[data-friend-application-group="${direction}"]`);
    }
    group?.querySelector("[data-friend-application-stack]")?.insertAdjacentHTML(
      "beforeend",
      friendApplicationCard(item)
    );
    const count = group?.querySelectorAll("[data-friend-application-key]").length || 0;
    const countLabel = group?.querySelector("[data-friend-application-count]");
    if (countLabel) countLabel.textContent = `${count} 条`;
    const empty = group?.querySelector("[data-friend-application-empty]");
    if (empty) empty.hidden = count > 0;
  });
}

function markFriendApplicationAccepted(button) {
  const uid = String(button?.dataset?.uid || "").trim();
  const card = button?.closest?.("[data-friend-application-key]");
  const status = card?.querySelector(".friend-application-status");
  if (status) {
    [...status.classList]
      .filter((name) => name.startsWith("friend-application-status--"))
      .forEach((name) => status.classList.remove(name));
    status.classList.add("friend-application-status--accepted");
    status.textContent = "已成为好友";
  }
  if (uid) {
    S.privateMessagePeers.add(uid);
    syncPrivateMessageControls({ refreshChat: false });
    const chatBtn = card?.querySelector('[data-action="open-chat"]');
    if (chatBtn) {
      chatBtn.classList.remove("hide");
      chatBtn.hidden = false;
      chatBtn.setAttribute("aria-disabled", "false");
    }
  }
  button?.remove();
}

function socialCardForTab(item, tab) {
  if (tab === "follows") {
    return userCard(item, {
      chat: true,
      profile: true,
      presence: true,
      unfollow: true,
      chatOrigin: "follows",
    });
  }
  if (tab === "fans") {
    const mutual = Boolean(item?.is_follower);
    return userCard(item, {
      chat: true,
      profile: true,
      presence: true,
      follow: !mutual,
      chatOrigin: "fans",
      titleMetaHtml: mutual ? '<span class="badge">互相关注</span>' : "",
    });
  }
  if (tab === "apply") return friendApplicationCard(item);
  if (tab === "black") return userCard(item, { chat: false, profile: true, unblock: true });
  return userCard(item, { profile: true, presence: true });
}

function friendApplicationCountText(count, hasMore = false) {
  const value = Math.max(0, Number(count || 0));
  if (!value) return hasMore ? "待处理" : "";
  return `${value}${hasMore ? "+" : ""}`;
}

function syncFriendApplicationCount(count, hasMore = false) {
  const tab = root().querySelector('.relationship-tabs [data-tab="apply"]');
  if (!tab) return;
  const suffix = friendApplicationCountText(count, hasMore);
  tab.textContent = suffix ? `好友申请 ${suffix}` : "好友申请";
}

function giftCard(item) {
  const gift = item && typeof item === "object" ? item : { name: String(item || "礼物") };
  return `<article class="gift-card">
    <div><strong>${esc(gift.name || gift.giftname || "心意礼物")}</strong><span>${esc(
      gift.price === 0 || gift.price ? `${gift.price} 乐园币` : "人气礼物"
    )}</span></div>
  </article>`;
}

function slideCard(item) {
  const slide = item && typeof item === "object" ? item : { title: String(item || "发现") };
  const title = slide.title || slide.name || slide.nickname || "今日发现";
  const sub = slide.subtitle || slide.desc || slide.description || "打开一段新鲜故事";
  const image = mediaUrl(slide.image || slide.img || slide.avatar || slide.picture);
  return `<article class="slide-card">${
    image ? `<img src="${esc(image)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-media />` : ""
  }<div class="slide-copy"><strong>${esc(title)}</strong><span>${esc(sub)}</span></div></article>`;
}

function topicCard(item) {
  const topic = item && typeof item === "object" ? item : { title: String(item || "话题") };
  const title = topic.title || topic.topic || topic.name || topic.nickname || "热门话题";
  const sub = topic.subtitle || topic.desc || topic.description || topic.content || "来分享你的此刻";
  return `<article class="topic-card"><div class="card-copy"><strong>${esc(title)}</strong><span>${esc(sub)}</span></div>
    <span class="badge">话题</span></article>`;
}

const MOMENT_TABS = ["推荐", "附近", "最新", "招募令", "关注"];
const MOMENT_PAGE_CURSOR_TABS = new Set(["附近", "最新"]);

function clearMomentCache() {
  clearViewCachePrefix("moments");
  clearViewCacheKey("me");
}

function newProfileOperationId(field) {
  const prefix = `profile-${String(field || "details")}`;
  if (typeof window.crypto?.randomUUID === "function") return `${prefix}-${window.crypto.randomUUID()}`;
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 14)}`;
}

function resetMomentViewTaskAssist() {
  S.momentViewTaskAssistState = "idle";
  S.momentViewTaskAssistSeq += 1;
  S.momentViewTaskAssistRetries = 0;
}

function resetMomentCardViewTracking(card) {
  if (!card) return;
  const requestSeq = Number.parseInt(String(card.dataset.momentViewRequestSeq || "0"), 10) || 0;
  card.dataset.momentViewRequestSeq = String(requestSeq + 1);
  card.dataset.momentViewVisible = "0";
  card.dataset.momentViewQueuedEntries = "0";
  card.dataset.momentViewAttempts = "0";
  delete card.dataset.momentViewState;
}

function disconnectMomentViewTracking() {
  if (S.momentViewObserver) S.momentViewObserver.disconnect();
  S.momentViewObserver = null;
  S.momentViewRetryTimers.forEach((timer) => clearTimeout(timer));
  S.momentViewRetryTimers.clear();
  root()
    ?.querySelectorAll?.("[data-post-card][data-post-id]")
    .forEach(resetMomentCardViewTracking);
}

function momentCardIsVisible(card) {
  if (
    !card?.isConnected ||
    document.hidden ||
    S.route !== "moments" ||
    S.momentsTab === "我的" ||
    !card.closest("#moment-feed")
  ) {
    return false;
  }
  const rect = card.getBoundingClientRect();
  const viewportHeight = Math.max(document.documentElement.clientHeight || 0, window.innerHeight || 0);
  const viewportWidth = Math.max(document.documentElement.clientWidth || 0, window.innerWidth || 0);
  return rect.bottom > 0 && rect.top < viewportHeight && rect.right > 0 && rect.left < viewportWidth;
}

function retryMomentViewReport(card) {
  const attempts = Number(card?.dataset.momentViewAttempts || 0);
  if (!card?.isConnected || attempts >= 2) return;
  card.dataset.momentViewAttempts = String(attempts + 1);
  const timer = setTimeout(() => {
    S.momentViewRetryTimers.delete(timer);
    drainMomentViewReports(card);
  }, 1500 * (attempts + 1));
  S.momentViewRetryTimers.add(timer);
}

function retryMomentViewTaskAssist(assistToken) {
  if (
    assistToken !== S.momentViewTaskAssistSeq ||
    S.momentViewTaskAssistState !== "idle"
  ) {
    return;
  }
  S.momentViewTaskAssistRetries += 1;
  if (S.momentViewTaskAssistRetries > MOMENT_VIEW_TASK_ASSIST_MAX_RETRIES) {
    S.momentViewTaskAssistState = "disabled";
    drainQueuedMomentViews();
    return;
  }
  const attempt = S.momentViewTaskAssistRetries;
  const timer = setTimeout(() => {
    S.momentViewRetryTimers.delete(timer);
    if (
      assistToken !== S.momentViewTaskAssistSeq ||
      S.momentViewTaskAssistState !== "idle"
    ) {
      return;
    }
    drainQueuedMomentViews();
  }, 1500 * attempt);
  S.momentViewRetryTimers.add(timer);
}

function queuedMomentViewEntries(card) {
  return Math.max(0, Number.parseInt(String(card?.dataset.momentViewQueuedEntries || "0"), 10) || 0);
}

function drainMomentViewReports(card) {
  if (!card?.isConnected || card.dataset.momentViewState === "pending") return;
  if (queuedMomentViewEntries(card) <= 0) return;
  void reportMomentView(card);
}

function drainQueuedMomentViews(container = root()) {
  const feed = container?.matches?.("#moment-feed") ? container : container?.querySelector?.("#moment-feed");
  feed?.querySelectorAll?.("[data-post-card][data-post-id]").forEach(drainMomentViewReports);
}

function updateMomentCardVisibility(card, visible) {
  if (!card?.isConnected) return;
  const wasVisible = card.dataset.momentViewVisible === "1";
  if (!visible) {
    card.dataset.momentViewVisible = "0";
    suspendMomentVideos(card, { cancelCompat: true });
    return;
  }
  card.dataset.momentViewVisible = "1";
  if (wasVisible) return;
  card.dataset.momentViewQueuedEntries = String(queuedMomentViewEntries(card) + 1);
  drainMomentViewReports(card);
}

async function reportMomentView(card) {
  const postId = String(card?.dataset.postId || "").trim();
  const validPostId = /^\d{1,32}$/.test(postId) || /^pst_[0-9a-f]{32}$/.test(postId);
  if (
    !validPostId ||
    postId === "0" ||
    !card?.isConnected ||
    S.route !== "moments" ||
    S.momentsTab === "我的" ||
    !card.closest("#moment-feed") ||
    queuedMomentViewEntries(card) <= 0
  ) {
    return;
  }
  if (card.dataset.momentViewState === "pending") return;
  const assistTask = S.momentViewTaskAssistState === "idle";
  const assistToken = assistTask ? S.momentViewTaskAssistSeq + 1 : S.momentViewTaskAssistSeq;
  if (assistTask) {
    S.momentViewTaskAssistSeq = assistToken;
    S.momentViewTaskAssistState = "pending";
  }
  const requestSeq = String(
    (Number.parseInt(String(card.dataset.momentViewRequestSeq || "0"), 10) || 0) + 1
  );
  card.dataset.momentViewRequestSeq = requestSeq;
  card.dataset.momentViewState = "pending";
  const generation = S.sessionGeneration;
  const ownsCardRequest = () => card.dataset.momentViewRequestSeq === requestSeq;
  try {
    const result = await api("/api/moments/view", {
      method: "POST",
      body: JSON.stringify({ post_id: postId, assist_task: assistTask }),
      timeout: assistTask ? 90000 : 12000,
    });
    if (generation !== S.sessionGeneration) {
      if (ownsCardRequest()) delete card.dataset.momentViewState;
      return;
    }
    if (!result.ok || !result.data?.ok) throw new Error("动态观看记录未提交");
    const taskAssist = assistTask ? result.data?.task_assist : null;
    const assistRetryable =
      assistTask &&
      (!taskAssist || taskAssist.retryable === true || taskAssist.checked === false);
    if (assistTask && assistToken === S.momentViewTaskAssistSeq) {
      S.momentViewTaskAssistState = assistRetryable ? "idle" : "done";
      if (!assistRetryable) S.momentViewTaskAssistRetries = 0;
      if (taskAssist?.task_found && taskAssist?.completed) {
        toast("已完成浏览动态任务，可前往任务页领取奖励", "success", 4200);
      }
    }
    clearViewCacheKey("tasks");
    if (ownsCardRequest()) {
      card.dataset.momentViewQueuedEntries = String(Math.max(0, queuedMomentViewEntries(card) - 1));
      delete card.dataset.momentViewState;
      card.dataset.momentViewAttempts = "0";
    }
    if (assistTask) {
      if (assistRetryable) retryMomentViewTaskAssist(assistToken);
      else drainQueuedMomentViews();
    } else if (ownsCardRequest() && card.isConnected) {
      drainMomentViewReports(card);
    }
  } catch (error) {
    if (
      assistTask &&
      generation === S.sessionGeneration &&
      assistToken === S.momentViewTaskAssistSeq
    ) {
      S.momentViewTaskAssistState = "idle";
    }
    if (ownsCardRequest() && card.isConnected && generation === S.sessionGeneration) {
      delete card.dataset.momentViewState;
      if (!assistTask) retryMomentViewReport(card);
    }
    if (assistTask && generation === S.sessionGeneration) {
      retryMomentViewTaskAssist(assistToken);
    }
    if (error?.name !== "AbortError") console.info("[moment-view]", error?.message || error);
  }
}

function scanVisibleMomentCards(container = root(), { force = false } = {}) {
  if (S.momentViewObserver && !force) return;
  const feed = container?.matches?.("#moment-feed") ? container : container?.querySelector?.("#moment-feed");
  feed?.querySelectorAll?.("[data-post-card][data-post-id]").forEach((card) => {
    updateMomentCardVisibility(card, momentCardIsVisible(card));
  });
}

function scheduleMomentViewScan(container = root()) {
  if (S.momentViewScanScheduled) return;
  S.momentViewScanScheduled = true;
  requestAnimationFrame(() => {
    S.momentViewScanScheduled = false;
    scanVisibleMomentCards(container);
  });
}

function observeMomentCards(container = root()) {
  if (S.route !== "moments" || S.momentsTab === "我的") {
    disconnectMomentViewTracking();
    return;
  }
  if (!S.momentViewObserver && typeof IntersectionObserver !== "undefined") {
    S.momentViewObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          updateMomentCardVisibility(entry.target, momentCardIsVisible(entry.target));
        });
      },
      { threshold: 0.01 }
    );
  }
  const feed = container?.matches?.("#moment-feed") ? container : container?.querySelector?.("#moment-feed");
  feed?.querySelectorAll?.("[data-post-card][data-post-id]").forEach((card) => {
    S.momentViewObserver?.observe(card);
  });
  scanVisibleMomentCards(container, { force: true });
}

function clearRelationshipCache(tabs = SOCIAL_TABS) {
  const selected = new Set(Array.isArray(tabs) ? tabs : [tabs]);
  const matchesSelectedRoute = (value) =>
    (value.startsWith("social:") || value.startsWith("mine:social:")) &&
    [...selected].some(
      (tab) =>
        value === `social:${tab}` ||
        value.startsWith(`social:${tab}:`) ||
        value === `mine:social:${tab}` ||
        value.startsWith(`mine:social:${tab}:`)
    );
  [S.pageCache, S.panelCache, S.routeDomCache, S.panelDomCache].forEach((cache) => {
    [...cache.keys()].forEach((key) => {
      const value = String(key);
      if (matchesSelectedRoute(value)) cache.delete(key);
    });
  });
  if (matchesSelectedRoute(S.routeDomKey)) S.routeDomKey = "";
  clearViewCacheKey("me");
}

function momentMediaHtml(post) {
  const pictures = Array.isArray(post.pictures) ? post.pictures.filter(Boolean).slice(0, 9) : [];
  const pictureHtml = pictures.length
    ? `<div class="moment-media-grid media-count-${pictures.length}">${pictures
        .map(
          (url, index) =>
            `<img src="${esc(mediaUrl(url))}" alt="动态图片 ${index + 1}" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-media data-moment-gallery-index="${index}" />`
        )
        .join("")}</div>`
    : "";
  const video = pictures.length ? "" : mediaUrl(post.video);
  const cover = mediaUrl(post.cover);
  const videoHtml = video
    ? `<div class="moment-video-wrap" data-playback-wrap data-video-wrap-state="poster"><video class="moment-video" controls controlslist="nodownload noremoteplayback" disablepictureinpicture disableremoteplayback draggable="false" preload="none" playsinline referrerpolicy="no-referrer" data-media-playback data-moment-video="true" data-post-id="${esc(
        post.id || ""
      )}" data-media-mode="original" data-original-source="${esc(video)}" data-media-source="${esc(
        video
      )}" data-video-state="poster" data-video-frame-required="true" ${cover ? `poster="${esc(cover)}"` : ""}></video><button type="button" class="moment-video-start" data-action="play-moment-video">播放视频</button><div class="chat-playback-fallback moment-playback-fallback" data-playback-fallback hidden><span>视频加载失败</span><button type="button" data-action="retry-chat-playback">重试</button></div></div>`
    : "";
  return pictureHtml || videoHtml ? `<div class="moment-media">${pictureHtml || videoHtml}</div>` : "";
}

function momentOwnershipMenu(post) {
  const id = esc(post.id || "");
  if (!post.is_self) {
    return `<details class="moment-menu"><summary>更多</summary><div class="moment-menu-panel"><button type="button" data-action="moment-report" data-id="${id}">举报动态</button></div></details>`;
  }
  return `<details class="moment-menu"><summary>管理</summary><div class="moment-menu-panel">
      <strong>谁可以看</strong>
      ${["公开", "仅好友可见", "好友及粉丝可见", "仅自己可见"]
        .map(
          (scope) =>
            `<button type="button" data-action="moment-visibility" data-id="${id}" data-scope="${esc(scope)}">${esc(scope)}</button>`
        )
        .join("")}
      <button type="button" data-action="moment-pin" data-id="${id}" data-pinned="${post.is_pinned ? "1" : "0"}">${
        post.is_pinned ? "取消个人主页置顶" : "置顶到个人主页"
      }</button>
      <button type="button" class="danger-text" data-action="moment-delete" data-id="${id}">删除动态</button>
    </div></details>`;
}

function renderMomentCard(item, { showAuthor = true } = {}) {
  const post = item && typeof item === "object" ? item : {};
  const id = String(post.id || "");
  const authorId = String(post.author_id || "");
  const name = post.nickname || (authorId ? `用户 ${authorId}` : "用户");
  const meta = [post.age && `${post.age} 岁`, post.gender, post.region, post.property].filter(Boolean).join(" · ");
  const topics = Array.isArray(post.topics) ? post.topics.filter(Boolean) : [];
  const plate = String(post.plate || "").trim();
  const visibilityScope = String(post.visibility_scope || "").trim();
  const flags = [
    post.is_pinned ? `<span class="badge green" data-pin-badge>个人主页置顶</span>` : "",
    String(post.posttip || "").includes("置顶") ? `<span class="badge green">置顶</span>` : "",
    String(post.posttip || "").includes("加精") ? `<span class="badge">精华</span>` : "",
    plate && plate !== "动态" ? `<span class="badge orange">${esc(plate)}</span>` : "",
    visibilityScope && visibilityScope !== "公开"
      ? `<span class="badge" data-visibility-badge>${esc(visibilityScope)}</span>`
      : "",
  ]
    .filter(Boolean)
    .join("");
  const canComment = !post.comment_forbid;
  return `<article class="moment-card" data-post-card data-post-id="${esc(id)}" data-author-id="${esc(authorId)}" data-hide-comment="${
    post.hide_comment ? "1" : "0"
  }" data-comment-forbid="${post.comment_forbid ? "1" : "0"}">
    <header class="moment-card-head">
      ${
        showAuthor
          ? `<button type="button" class="moment-author" data-action="open-profile" data-uid="${esc(authorId)}">
        ${avatarHtml(post.avatar, post.avatar_fallback || post.avatarFallback)}
        <span><strong>${esc(name)}</strong><small>${esc([post.time, meta].filter(Boolean).join(" · ") || "刚刚")}</small></span>
      </button>`
          : `<time class="profile-moment-time">${esc(post.time || "刚刚")}</time>`
      }
      ${momentOwnershipMenu(post)}
    </header>
    ${flags ? `<div class="moment-flags">${flags}</div>` : ""}
    ${post.title ? `<h3 class="moment-title">${esc(post.title)}</h3>` : ""}
    ${String(post.content || "").trim() ? `<p class="moment-content">${esc(post.content)}</p>` : ""}
    ${topics.length ? `<div class="moment-topics">${topics.map((topic) => `<span>话题 ${esc(topic)}</span>`).join("")}</div>` : ""}
    ${momentMediaHtml(post)}
    <footer class="moment-actions">
      <button type="button" data-action="moment-like" data-id="${esc(id)}" class="${post.is_liked ? "on" : ""}">点赞 <span data-like-count>${esc(
        post.like_count || 0
      )}</span></button>
      <button type="button" data-action="moment-toggle-comments" data-id="${esc(id)}" data-author-id="${esc(authorId)}" data-hide-comment="${
    post.hide_comment ? "1" : "0"
  }" data-comment-forbid="${post.comment_forbid ? "1" : "0"}">${canComment ? "评论" : "查看评论"} <span data-comment-count>${esc(
    post.comment_count || 0
  )}</span></button>
    </footer>
    <section class="moment-comments hide" data-comment-panel aria-label="评论区"></section>
  </article>`;
}

function momentCard(item) {
  return renderMomentCard(item);
}

function profileMomentCard(item) {
  return renderMomentCard(item, { showAuthor: false });
}

function momentCommentCard(item, postOwnerId, options = {}) {
  const comment = item && typeof item === "object" ? item : {};
  const currentUid = String(S.user?.uid || S.user?.id || "");
  const ownerId = String(postOwnerId || "");
  const canModerate = currentUid && currentUid === ownerId && !comment.is_self;
  const authorId = String(comment.author_id || "");
  const commentId = String(comment.id || "");
  const name = comment.nickname || (authorId ? `用户 ${authorId}` : "用户");
  const isPostAuthor = Boolean(authorId && ownerId && authorId === ownerId);
  const isReply = Boolean(options.isReply);
  const rootId = String(options.rootId || commentId);
  const rootOwner = String(options.rootOwner || authorId || "0");
  const replyToName = String(options.replyToName || comment.reply_to_name || "").trim();
  const canReply = !options.commentForbid && !comment.is_forbidden && Boolean(commentId);
  const excerpt = String(comment.content || "").replace(/\s+/g, " ").trim().slice(0, 80);
  const avatar = avatarHtml(
    comment.avatar,
    comment.avatar_fallback || comment.avatarFallback
  );
  const avatarControl =
    avatar && authorId
      ? `<button type="button" class="moment-comment-avatar" data-action="open-profile" data-uid="${esc(
          authorId
        )}" aria-label="查看${esc(name)}的资料">${avatar}</button>`
      : avatar;
  const repliesHtml = Array.isArray(options.replies) && options.replies.length
    ? `<div class="moment-comment-replies">${options.replies.join("")}</div>`
    : "";
  return `<article class="moment-comment${isReply ? " moment-comment--reply" : ""}" data-comment-row data-comment-id="${esc(commentId)}">
    ${avatarControl}
    <div class="moment-comment-body"><div class="moment-comment-head"><div class="moment-comment-title"><button type="button" data-action="open-profile" data-uid="${esc(
      authorId
    )}">${esc(name)}</button>${isPostAuthor ? '<span class="comment-author-tag">作者</span>' : ""}${
      replyToName ? `<span class="moment-comment-reply-to">回复 <strong>${esc(replyToName)}</strong></span>` : ""
    }</div><time>${esc(comment.time || "")}</time></div>
      <p>${esc(comment.content || (comment.is_forbidden ? "该评论已隐藏" : ""))}</p>
      <div class="moment-comment-actions"><button type="button" class="${comment.is_liked ? "on" : ""}" data-action="moment-comment-like" data-id="${esc(commentId)}" data-liked="${
    comment.is_liked ? "1" : "0"
  }">点赞 <span>${esc(comment.like_count || 0)}</span></button>
      ${
        canReply
          ? `<button type="button" data-action="moment-comment-reply" data-id="${esc(commentId)}" data-main-id="${esc(
              rootId
            )}" data-main-owner="${esc(rootOwner)}" data-sub-id="${esc(
              isReply ? commentId : "0"
            )}" data-author-id="${esc(authorId)}" data-author-name="${esc(name)}" data-excerpt="${esc(
              excerpt
            )}">回复</button>`
          : ""
      }
      ${comment.is_self ? `<button type="button" data-action="moment-comment-delete" data-id="${esc(commentId)}">删除</button>` : ""}
      ${canModerate ? `<button type="button" data-action="moment-comment-forbid" data-id="${esc(commentId)}">隐藏评论</button>` : ""}</div>
      ${repliesHtml}
    </div>
  </article>`;
}

function momentCommentsHtml(data, card, commentForbid = false) {
  const items = itemsOf(data);
  const postId = card?.dataset.postId || "";
  const authorId = card?.dataset.authorId || "";
  const byId = new Map();
  items.forEach((item) => {
    const cid = String(item?.id || "").trim();
    if (cid) byId.set(cid, item);
  });
  const resolveRootId = (item) => {
    let cursor = item;
    const visited = new Set();
    while (cursor) {
      const cid = String(cursor.id || "").trim();
      const rawParent = String(cursor.main_id || cursor.parent_comment_id || "").trim();
      if (!rawParent || rawParent === "0" || rawParent === cid || visited.has(rawParent) || !byId.has(rawParent)) {
        return cid;
      }
      visited.add(cid);
      cursor = byId.get(rawParent);
    }
    return String(item?.id || "").trim();
  };
  const roots = [];
  const repliesByRoot = new Map();
  items.forEach((item) => {
    const cid = String(item?.id || "").trim();
    const rawParent = String(item?.main_id || item?.parent_comment_id || "").trim();
    const rootId = resolveRootId(item);
    if (cid && rootId && rootId !== cid && byId.has(rootId)) {
      if (!repliesByRoot.has(rootId)) repliesByRoot.set(rootId, []);
      const subTarget = String(item?.sub_id || "").trim();
      const directParent = (subTarget && subTarget !== "0" && byId.get(subTarget)) || byId.get(rawParent);
      const replyToName =
        String(item?.reply_to_name || "").trim() ||
        (directParent && String(directParent.id || "") !== rootId
          ? String(directParent.nickname || "").trim()
          : "");
      repliesByRoot.get(rootId).push({ item, rootId, replyToName });
    } else {
      roots.push(item);
    }
  });
  const list = items.length
    ? `<div class="moment-comments-head"><strong>全部评论 (${items.length})</strong></div><div class="moment-comment-list">${roots
        .map((rootItem) => {
          const rootId = String(rootItem?.id || "").trim();
          const rootOwner = String(rootItem?.author_id || "0");
          const childEntries = repliesByRoot.get(rootId) || [];
          const childHtml = childEntries.map(({ item: replyItem, replyToName }) =>
            momentCommentCard(replyItem, authorId, {
              isReply: true,
              rootId,
              rootOwner,
              replyToName,
              commentForbid,
            })
          );
          return momentCommentCard(rootItem, authorId, {
            isReply: false,
            rootId,
            rootOwner,
            replies: childHtml,
            commentForbid,
          });
        })
        .join("")}</div>`
    : emptyState("还没有评论", commentForbid ? "作者已关闭新评论" : "来留下第一条友善评论");
  const composer = commentForbid
    ? `<div class="notice compact-notice">作者已关闭新评论</div>`
    : `<form class="moment-comment-form" data-form="moment-comment"><input type="hidden" name="postid" value="${esc(
        postId
      )}" /><input type="hidden" name="author_id" value="${esc(
        authorId
      )}" /><input type="hidden" name="main_id" value="0" /><input type="hidden" name="main_owner" value="0" /><input type="hidden" name="sub_id" value="0" /><input type="hidden" name="sub_comment" value="0" /><input type="hidden" name="parent_comment_id" value="" /><div class="moment-reply-banner" data-reply-banner hidden><span data-reply-label></span><button type="button" data-action="moment-cancel-reply">取消回复</button></div><div class="moment-comment-compose-row"><input name="text" maxlength="500" placeholder="友善评论，尊重彼此" autocomplete="off" required /><button type="submit" class="btn primary small">发送</button></div></form>`;
  return `${list}${composer}`;
}

function bottleCard(item) {
  const bottle = item && typeof item === "object" ? item : { content: String(item || "") };
  const name = bottle.nickname || "匿名留言";
  const content = String(bottle.content || "").trim();
  const createdAt = formatBottleTime(bottle.created_at || bottle.time);
  const pickedAt = formatBottleTime(bottle.picked_at || bottle.pick_time);
  const status = pickedAt || bottle.picker_id ? "已捡到" : "漂流中";
  const replyCount = Math.max(0, Number(bottle.reply_count) || 0);
  const pickedTimes = Math.max(0, Number(bottle.picked_times) || 0);
  const meta = [
    createdAt
      ? `<span class="bottle-meta-item"><span>投递时间</span><time>${esc(createdAt)}</time></span>`
      : "",
    pickedAt
      ? `<span class="bottle-meta-item"><span>拾取时间</span><time>${esc(pickedAt)}</time></span>`
      : "",
    replyCount ? `<span class="bottle-meta-item">${esc(replyCount)} 条回应</span>` : "",
    pickedTimes ? `<span class="bottle-meta-item">被拾取 ${esc(pickedTimes)} 次</span>` : "",
  ].filter(Boolean);
  return `<article class="bottle-card">
    <div class="card-copy bottle-card-body">
      <div class="bottle-card-head"><div class="bottle-title-group"><span class="bottle-kicker">漂流瓶</span><strong>${esc(
        name
      )}</strong></div><span class="badge orange">${status}</span></div>
      <p class="bottle-message${content ? "" : " is-empty"}">${esc(
        content || "瓶中暂时没有可显示的文字"
      )}</p>
      ${meta.length ? `<div class="bottle-meta">${meta.join("")}</div>` : ""}
    </div>
  </article>`;
}

function taskCard(item) {
  const task = item && typeof item === "object" ? item : {};
  const id = String(task.id || task.task_id || "");
  const statusText = String(task.status_text || "");
  const claimedByStatus = /(已领取|已领|完成领取|领取成功|claimed|received)/i.test(statusText);
  const done = task.is_claimed === true || claimedByStatus;
  const progress = Number(task.progress);
  const total = Number(task.total);
  const completedByProgress = Number.isFinite(progress) && Number.isFinite(total) && total > 0 && progress >= total;
  const canReceive = !done && (Boolean(task.can_receive) || completedByProgress);
  const displayStatus = done ? "已领取" : canReceive ? "已完成，待领取" : statusText || "进行中";
  // 服务端偶尔会在已领取任务上返回重置后的 0/N 进度；领取状态更权威，避免并排展示矛盾信息。
  const meta = [
    done ? "" : task.progress_text,
    displayStatus,
    task.reward && `奖励 ${task.reward}`,
  ]
    .filter(Boolean)
    .join(" · ");
  return `<article class="task-card${done ? " done" : ""}"><div class="card-copy"><strong>${esc(task.title || task.name || "成长任务")}</strong><span>${esc(
      meta || "完成后领取奖励"
    )}</span></div>
    <div class="card-actions"><button type="button" class="btn ${canReceive ? "primary" : "secondary"} small" data-action="receive-task" data-id="${esc(
    id
  )}" ${!id || done || !canReceive ? "disabled" : ""}>${done ? "已领取" : canReceive ? "领取奖励" : "未完成"}</button></div></article>`;
}

function applyTaskClaimSuccess(button, data) {
  clearViewCacheKey("tasks");
  const card = button.closest(".task-card");
  const task = data && data.task && typeof data.task === "object" ? data.task : null;
  if (card && task) {
    card.outerHTML = taskCard({
      ...task,
      is_claimed: true,
      can_receive: false,
      status_text: "已领取",
    });
  } else {
    card?.classList.add("done");
    const meta = card?.querySelector(".card-copy span");
    if (meta) {
      const updated = meta.textContent.replace(/已完成，待领取|可领取|待领取|领取奖励/g, "已领取");
      meta.textContent = updated.includes("已领取") ? updated : `${updated} · 已领取`;
    }
    button.dataset.locked = "true";
    button.disabled = true;
    button.classList.remove("primary");
    button.classList.add("secondary");
    button.textContent = "已领取";
  }
  setPanel("task-result", "");
}

function valueCard(item) {
  if (item == null || typeof item !== "object") {
    return `<article class="value-card"><div class="card-copy"><strong>${esc(
      item ?? "—"
    )}</strong><span>信息</span></div></article>`;
  }
  const title = item.title || item.name || item.nickname || item.id || "信息";
  const detail = item.subtitle || item.message || item.detail || briefObject(item);
  return `<article class="value-card"><div class="card-copy"><strong>${esc(
    title
  )}</strong><span>${esc(detail)}</span></div></article>`;
}

const SENSITIVE_KEY = /(password|token|api[-_]?key|x[-_]?api[-_]?key|client[-_]?secret|user_?sig|secret|web_?sid|cert_?no|raw|sign(?:ature)?|prepay|order_?(?:string|params))/i;

const DISPLAY_FIELD_LABELS = Object.freeze({
  uid: "UID",
  id: "编号",
  user_id: "用户编号",
  userid: "用户编号",
  user: "用户信息",
  nickname: "昵称",
  name: "名称",
  age: "年龄",
  gender: "性别",
  sex: "性别",
  property: "属性",
  city: "城市",
  region: "地区",
  online: "最近在线",
  online_status: "在线状态",
  is_online: "在线状态",
  presence_status: "在线状态",
  is_realname: "实名认证",
  money: "乐园币",
  vip: "普通会员",
  svip: "高级会员",
  user_role: "账号角色",
  role: "账号角色",
  signature: "个人介绍",
  distance: "距离",
  visit_time: "访问时间",
  created_at: "创建时间",
  updated_at: "更新时间",
  count: "数量",
  total: "总数",
  page: "页码",
  status: "状态",
  label: "状态说明",
  ok: "处理结果",
  success: "处理结果",
  outcome: "处理结果",
  availability: "可用状态",
  verification: "验证结果",
  message: "提示信息",
  detail: "详细说明",
  error: "错误信息",
  error_code: "错误码",
  error_info: "错误说明",
  code: "状态码",
  upstream_code: "服务端状态码",
  action: "后续操作",
  value: "返回值",
  source: "数据来源",
  entity: "数据类型",
  product_notice: "业务说明",
  channel: "渠道",
  amount: "金额",
  referral: "推荐码",
  task: "任务信息",
  task_id: "任务编号",
  room_id: "房间编号",
  room_name: "房间名称",
  room_type: "房间类型",
  author_id: "作者编号",
  post_id: "动态编号",
  comment_id: "评论编号",
  message_id: "消息编号",
  msg_uid: "消息编号",
  type: "类型",
  title: "标题",
  description: "说明",
  content: "内容",
  frontorback: "在线状态",
  logged_in: "登录状态",
  is_claimed: "领取状态",
  can_receive: "可领取",
  is_friend: "好友关系",
  is_follower: "关注状态",
  is_fans: "粉丝关系",
});

const DISPLAY_VALUE_LABELS = Object.freeze({
  true: "是",
  false: "否",
  yes: "是",
  no: "否",
  online: "在线",
  offline: "离线",
  active: "可用",
  inactive: "未启用",
  enabled: "已启用",
  disabled: "未启用",
  available: "可用",
  unavailable: "不可用",
  hidden: "已隐藏",
  unknown: "未知",
  pending: "处理中",
  success: "成功",
  succeeded: "成功",
  failed: "失败",
  error: "失败",
  accepted: "已接受",
  rejected: "已拒绝",
  claimed: "已领取",
  unconfirmed: "待确认",
  user: "普通用户",
  admin: "管理员",
  male: "男",
  female: "女",
  vip: "普通会员",
  svip: "高级会员",
  server: "服务端",
  local: "本地",
  sdk: "实时模式",
  rest: "定时同步模式",
  none: "无",
});

function displayFieldLabel(path) {
  return String(path || "")
    .split(".")
    .filter(Boolean)
    .map((part) => {
      const key = part.replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase();
      if (DISPLAY_FIELD_LABELS[key]) return DISPLAY_FIELD_LABELS[key];
      if (/^[\u3400-\u9fff]/.test(part)) return part;
      if (/^\d+$/.test(part)) return `第 ${Number(part) + 1} 项`;
      return "扩展信息";
    })
    .join(" / ") || "信息";
}

function displayFieldValue(key, value) {
  if (value == null || value === "") return "—";
  const path = String(key || "");
  const leaf = path.split(".").pop().replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase();
  if (leaf === "is_realname") return flagEnabled(value) ? "已实名" : "未实名";
  if (["vip", "svip"].includes(leaf)) return membershipText(value);
  if (["online", "visit_time", "created_at", "updated_at"].includes(leaf) && /^\d{10,13}$/.test(String(value).trim())) {
    return formatBottleTime(value) || "—";
  }
  if (typeof value === "boolean") return value ? "是" : "否";
  const raw = String(value).trim();
  const normalized = raw.toLowerCase();
  const booleanLike = /^(?:is_|has_|can_|logged_|frontorback)/.test(leaf);
  if (booleanLike && normalized === "1") return "是";
  if (booleanLike && normalized === "0") return "否";
  if (DISPLAY_VALUE_LABELS[normalized]) return DISPLAY_VALUE_LABELS[normalized];
  if (["message", "detail", "error", "error_info", "product_notice", "label"].includes(leaf)) {
    return localizedSystemText(raw, "请查看操作结果");
  }
  return raw;
}

function briefObject(object) {
  if (!object || typeof object !== "object") return String(object ?? "—");
  const parts = [];
  for (const [key, value] of Object.entries(object)) {
    if (SENSITIVE_KEY.test(key) || value == null || typeof value === "object") continue;
    parts.push(`${displayFieldLabel(key)}：${displayFieldValue(key, value)}`);
    if (parts.length >= 3) break;
  }
  return parts.join(" · ") || "查看详情";
}

function flattenSafe(value, prefix = "", depth = 0, output = []) {
  if (output.length >= 18 || value == null) return output;
  if (typeof value !== "object") {
    output.push([prefix || "值", String(value)]);
    return output;
  }
  if (Array.isArray(value)) {
    output.push([prefix || "列表", `${value.length} 项`]);
    return output;
  }
  for (const [key, item] of Object.entries(value)) {
    if (output.length >= 18 || SENSITIVE_KEY.test(key) || key === "items" || key === "list") continue;
    const label = prefix ? `${prefix}.${key}` : key;
    if (item == null || typeof item !== "object") output.push([label, String(item ?? "—")]);
    else if (depth < 1) flattenSafe(item, label, depth + 1, output);
  }
  return output;
}

function keyValueView(value) {
  const rows = flattenSafe(value);
  if (!rows.length) return `<div class="notice">暂无可展示的结构化信息</div>`;
  return `<dl class="kv-grid">${rows
    .map(([key, val]) => `<div class="kv-item"><dt>${esc(displayFieldLabel(key))}</dt><dd>${esc(displayFieldValue(key, val))}</dd></div>`)
    .join("")}</dl>`;
}

function detailsView(value, title = "更多信息") {
  return `<details class="details-card"><summary>${esc(title)}</summary><div class="details-body">${keyValueView(value)}</div></details>`;
}

function operationView(data, successTitle = "操作已提交") {
  if (data && data.outcome === "unknown") {
    const info = errorInfo(data, "结果待确认");
    return `<div class="notice warn"><strong>${esc(info.title)}</strong>${
      info.detail ? `<div>${esc(info.detail)}</div>` : ""
    }<div class="button-row mt-sm"><button type="button" class="btn secondary small" data-action="refresh-route">更新任务状态</button></div></div>`;
  }
  if (!data || data.ok === false) {
    const info = errorInfo(data);
    return `<div class="notice error"><strong>${esc(info.title)}</strong>${info.detail ? `<div>${esc(info.detail)}</div>` : ""}</div>${detailsView(
      data || {},
      "错误信息"
    )}`;
  }
  const notice = localizedSystemText(data.product_notice || data.message || successTitle, successTitle);
  return `<div class="notice"><strong>${esc(localizedSystemText(successTitle, "操作已提交"))}</strong><div>${esc(notice)}</div></div>${detailsView(data, "操作信息")}`;
}

function resultPayload(data) {
  if (data && Object.prototype.hasOwnProperty.call(data, "value")) return data.value;
  return data;
}

function findResultField(value, aliases) {
  const expected = new Set(aliases.map((key) => String(key).replace(/[^a-z0-9]/gi, "").toLowerCase()));
  const visited = new Set();
  const visit = (item, depth) => {
    if (!item || typeof item !== "object" || depth > 3 || visited.has(item)) return undefined;
    visited.add(item);
    for (const [key, fieldValue] of Object.entries(item)) {
      const normalized = String(key).replace(/[^a-z0-9]/gi, "").toLowerCase();
      if (expected.has(normalized) && fieldValue != null && fieldValue !== "") return fieldValue;
    }
    for (const fieldValue of Object.values(item)) {
      const found = visit(fieldValue, depth + 1);
      if (found !== undefined) return found;
    }
    return undefined;
  };
  return visit(value, 0);
}

function profileQueryCard({ title, value, unit = "", summary = "", tone = "neutral", code = false }) {
  return `<section class="profile-query-result is-${esc(tone)}" aria-label="${esc(title)}查询结果">
    <h3>${esc(title)}</h3>
    <div class="profile-query-result-highlight${code ? " is-code" : ""}"><strong>${esc(value || "—")}</strong>${unit ? `<span>${esc(unit)}</span>` : ""}</div>
    ${summary ? `<p class="profile-query-result-summary">${esc(summary)}</p>` : ""}
  </section>`;
}

function profileQueryErrorView(data, title) {
  const info = errorInfo(data, `${title}查询失败`);
  return profileQueryCard({
    title,
    value: "暂时无法查询",
    summary: info.detail && info.detail !== info.title ? `${info.title}，${info.detail}` : info.title,
    tone: "error",
  });
}

function faceStatusView(data) {
  const session = data?.session && typeof data.session === "object" ? data.session : {};
  const rawStatus = session.is_realname;
  const verifyTime = data?.rp_verify_time ?? session.rp_verify_time;
  const hasExplicitStatus = rawStatus !== undefined && rawStatus !== null && rawStatus !== "";
  const hasVerifyRecord = verifyTime !== undefined && verifyTime !== null && !["", "0", "false", "null"].includes(String(verifyTime).trim().toLowerCase());
  const known = hasExplicitStatus || verifyTime !== undefined;
  const verified = hasExplicitStatus ? flagEnabled(rawStatus) : hasVerifyRecord;
  return profileQueryCard({
    title: "实名认证",
    value: known ? (verified ? "已完成" : "未完成") : "暂时无法确认",
    summary: verified ? "你已完成实名认证。" : known ? "请在官方客户端完成刷脸认证。" : "请稍后重新查询。",
    tone: verified ? "success" : known ? "warning" : "neutral",
  });
}

function etiquetteStatusView(data) {
  if (!data || data.ok === false) return profileQueryErrorView(data, "礼仪分");
  const payload = resultPayload(data);
  const scalarPayload = payload == null || typeof payload !== "object" ? payload : undefined;
  const rawScore =
    findResultField(payload, ["etiquetteScore", "score", "totalScore", "fraction", "point", "points"]) ?? scalarPayload;
  const scoreMatch = String(rawScore ?? "").match(/-?\d+(?:\.\d+)?/);
  const score = scoreMatch ? Number(scoreMatch[0]) : null;
  const descriptionValue = findResultField(payload, [
    "description",
    "desc",
    "etiquetteDescription",
    "etiquetteScoreDescription",
    "scoreDescription",
    "scoreDesc",
    "remark",
    "tips",
    "label",
  ]);
  const description =
    descriptionValue != null && typeof descriptionValue !== "object"
      ? localizedSystemText(String(descriptionValue), String(descriptionValue))
      : "";
  const requirement = Number.isFinite(score)
    ? score >= 80
      ? "当前礼仪分可以正常使用聊天功能。"
      : "礼仪分达到 80 分后可使用聊天功能。"
    : "暂时没有查询到礼仪分，请稍后重试。";
  return profileQueryCard({
    title: "礼仪分",
    value: Number.isFinite(score) ? String(score) : "暂无",
    unit: Number.isFinite(score) ? "分" : "",
    summary: description || requirement,
    tone: Number.isFinite(score) ? (score >= 80 ? "success" : "warning") : "neutral",
  });
}

function referralStatusView(data) {
  if (!data || data.ok === false) return profileQueryErrorView(data, "推荐码");
  const payload = resultPayload(data);
  const scalarPayload = payload == null || typeof payload !== "object" ? payload : undefined;
  const rawReferral =
    findResultField(payload, ["referral", "referralCode", "inviteCode", "recommendCode", "code"]) ?? scalarPayload;
  const referral = rawReferral != null && typeof rawReferral !== "object" ? String(rawReferral).trim() : "";
  return profileQueryCard({
    title: "推荐码",
    value: referral || "暂无",
    summary: referral ? "填写时请核对完整字符。" : "暂时没有可用的推荐码。",
    tone: referral ? "success" : "neutral",
    code: Boolean(referral),
  });
}

function referralSaveView(data) {
  if (!data || data.ok === false) return profileQueryErrorView(data, "推荐码保存");
  return profileQueryCard({
    title: "推荐码",
    value: "保存成功",
    summary: "可以点击查看推荐码确认。",
    tone: "success",
  });
}

function setActiveProfileQuery(action) {
  root().querySelectorAll(".profile-query-actions [data-action]").forEach((button) => {
    const active = button.dataset.action === action;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}

async function loadProfileQuery(action, title, path, renderer) {
  setActiveProfileQuery(action);
  setPanel("me-result", `<div class="profile-query-loading" role="status">正在查询${esc(title)}…</div>`);
  try {
    const { data } = await api(path);
    setPanel("me-result", renderer(data));
  } catch (error) {
    setPanel("me-result", profileQueryErrorView({ ok: false, message: error?.message || "请求失败" }, title));
    throw error;
  }
}

function statCard(value, label) {
  return `<div class="stat-card"><div class="stat-value">${esc(value ?? "—")}</div><div class="stat-label">${esc(label)}</div></div>`;
}

function matchQuotaCard(value, mode) {
  const number = Number(value);
  const known = value !== "" && value !== null && value !== undefined && Number.isFinite(number);
  if (!known) return statCard("—", `${mode}匹配次数`);
  if (number > 0) return statCard(`${number} 次`, `${mode}免费次数`);
  return statCard(mode === "在线" ? "1 张卡" : "2 张卡", `${mode}匹配消耗`);
}

function matchStatsHtml(display = {}, user = {}) {
  return `${matchQuotaCard(display.online, "在线")}${matchQuotaCard(display.local, "同城")}${statCard(
    display.card ?? "—",
    "匹配卡"
  )}${statCard(display.money ?? user?.money ?? "0", "乐园币")}`;
}

function voiceMatchStatsHtml(status = {}, display = {}) {
  const free = Number(status.voice_free);
  const cards = Number(status.match_card);
  S.voiceMatchQuota = {
    free: Number.isFinite(free) ? free : null,
    cards: Number.isFinite(cards) ? cards : null,
  };
  const freeLabel = Number.isFinite(free) ? String(Math.max(0, free)) : String(display.voice ?? "—");
  const cardLabel = Number.isFinite(cards) ? String(Math.max(0, cards)) : String(display.card ?? "—");
  const cost = Number.isFinite(free) && free > 0 ? "使用免费次数" : "消耗 3 张匹配卡";
  return `${matchQuotaCard(freeLabel, "语音免费")}${statCard(cardLabel, "匹配卡")}${statCard(cost, "本次消耗")}`;
}

function voiceMatchServerState(value = S.voiceMatchServerState) {
  const state = value && typeof value === "object" ? value : {};
  return {
    state: String(state.state || "idle"),
    active: state.active === true,
    stale: state.stale === true,
    target: state.target && typeof state.target === "object" ? state.target : null,
    started_at: Number(state.started_at || 0),
  };
}

function voiceMatchStateHtml() {
  const server = voiceMatchServerState();
  const peer = S.voiceMatchPeer || server.target;
  const peerName = String(peer?.nickname || peer?.name || (peer?.id ? `用户 ${peer.id}` : ""));
  let title = "准备开始语音匹配";
  let detail = "连接语音服务后即可开始，匹配成功会直接发起一对一语音通话。";
  if (S.voiceMatchPhase === "connecting") {
    title = "正在连接语音服务";
    detail = "连接完成前不会消耗语音匹配次数或匹配卡。";
  } else if (S.voiceMatchPhase === "matching") {
    title = "正在提交语音匹配";
    detail = "请不要重复点击，正在等待服务端返回匹配结果。";
  } else if (S.voiceMatchPhase === "error") {
    title = "语音服务暂时不可用";
    detail = "请检查网络、麦克风权限后重试。";
  } else if (S.voiceMatchPhase === "incoming") {
    title = peerName ? `${peerName}正在呼叫你` : "收到语音来电";
    detail = "请在通话窗口中选择接听或拒绝。";
  } else if (S.voiceMatchPhase === "calling" || S.voiceMatchPhase === "ringing") {
    title = peerName ? `正在呼叫${peerName}` : "正在发起语音通话";
    detail = S.voiceMatchPhase === "ringing" ? "对方已收到呼叫，正在等待接听。" : "正在等待对方接听。";
  } else if (S.voiceMatchPhase === "connected") {
    title = peerName ? `正在与${peerName}通话` : "语音通话中";
    detail = "可以在通话窗口中静音或挂断。";
  } else if (server.state === "waiting") {
    title = "正在等待另一位用户";
    detail = "请保持页面在线。匹配成功后会显示语音来电。";
  } else if (server.state === "matched") {
    title = peerName ? `已匹配到${peerName}` : "已匹配到用户";
    detail = "可以继续呼叫该用户，不需要再次发起匹配。";
  } else if (server.state === "calling") {
    title = peerName ? `正在呼叫${peerName}` : "正在发起语音通话";
    detail = "等待对方接听。";
  } else if (server.state === "stale") {
    title = "上次等待已超时";
    detail = "请先取消旧的等待状态，再重新开始语音匹配。";
  } else if (S.voiceMatchConnected) {
    title = "语音服务已连接";
    detail = "开始匹配后请避免重复点击，服务端接受请求时即可能消耗一次机会。";
  }
  const callBusy = Boolean(S.voiceMatchSession) || ["incoming", "calling", "ringing", "connected", "ending"].includes(S.voiceMatchPhase);
  const retryCall = !callBusy && server.state === "matched" && peer?.id
    ? `<button type="button" class="btn secondary" data-action="voice-match-call-target" data-uid="${esc(peer.id)}">呼叫已匹配用户</button>`
    : "";
  const cancel = !callBusy && (server.state === "waiting" || server.state === "matched" || server.state === "calling" || server.state === "stale")
    ? '<button type="button" class="btn soft" data-action="voice-match-cancel">取消当前匹配</button>'
    : "";
  return `<div class="voice-match-state-copy"><strong>${esc(title)}</strong><span>${esc(detail)}</span></div>${
    retryCall || cancel ? `<div class="voice-match-state-actions">${retryCall}${cancel}</div>` : ""
  }`;
}

function normalizedMatchProperties(value) {
  const values = Array.isArray(value) ? value : [value];
  return MATCH_PROPERTIES.filter((item) => values.includes(item));
}

function selectedMatchProperties(form) {
  return MATCH_PROPERTIES.filter((value) => form.querySelector(`input[name="property"][value="${value}"]`)?.checked);
}

function matchFilterOption(name, value, selected, type = "radio") {
  const checked = Array.isArray(selected) ? selected.includes(value) : value === selected;
  return `<label class="match-filter-option"><input type="${esc(type)}" name="${esc(name)}" value="${esc(value)}" ${
    checked ? "checked" : ""
  } /><span>${esc(value)}</span></label>`;
}

function membershipText(value) {
  const raw = String(value ?? "0").trim();
  if (!raw || raw === "0") return "未开通";
  const number = Number(raw);
  if (!Number.isFinite(number) || number <= 0) return raw;
  const millis = number > 1e12 ? number : number > 1e9 ? number * 1000 : 0;
  if (!millis) return raw;
  const date = new Date(millis);
  if (Number.isNaN(date.getTime())) return raw;
  return date.getTime() > Date.now()
    ? `至 ${date.toLocaleDateString("zh-CN")}`
    : "已到期";
}

const TIM_KIND_BY_OBJECT = {
  timtextelem: "text",
  timcustomelem: "custom",
  timimageelem: "image",
  timsoundelem: "audio",
  timvideofileelem: "video",
  timfileelem: "file",
  timlocationelem: "location",
  timfaceelem: "face",
  timgrouptipelem: "tip",
  timrelayelem: "relay",
};

const TIM_KIND_BY_ELEMENT = {
  1: "text",
  2: "custom",
  3: "image",
  4: "audio",
  5: "video",
  6: "file",
  7: "location",
  8: "face",
  9: "tip",
  10: "relay",
};

// TUIEmoji encodes built-in small expressions as text tokens. Keep this order
// aligned with the APK's assets/chatbuildinemojis/emoji_0.png ... emoji_61.png.
const TUI_EMOJI_DEFINITIONS = [
  ["Smile", "微笑"],
  ["Expect", "期待"],
  ["Blink", "眨眼"],
  ["Guffaw", "大笑"],
  ["KindSmile", "亲切微笑"],
  ["Haha", "哈哈"],
  ["Cheerful", "开心"],
  ["Speechless", "无语"],
  ["Amazed", "惊讶"],
  ["Sorrow", "难过"],
  ["Complacent", "得意"],
  ["Silly", "呆住"],
  ["Lustful", "花痴"],
  ["Giggle", "偷笑"],
  ["Kiss", "亲亲"],
  ["Wail", "大哭"],
  ["TearsLaugh", "笑哭"],
  ["Trapped", "困"],
  ["Mask", "口罩"],
  ["Fear", "害怕"],
  ["BareTeeth", "咬牙"],
  ["FlareUp", "生气"],
  ["Yawn", "哈欠"],
  ["Tact", "机智"],
  ["Stareyes", "星星眼"],
  ["ShutUp", "闭嘴"],
  ["Sigh", "叹气"],
  ["Hehe", "呵呵"],
  ["Silent", "沉默"],
  ["Surprised", "意外"],
  ["Askance", "斜眼"],
  ["Ok", "好的"],
  ["Shit", "便便"],
  ["Monster", "怪物"],
  ["Daemon", "恶魔"],
  ["Rage", "暴怒"],
  ["Fool", "小黑"],
  ["Pig", "小猪"],
  ["Cow", "小牛"],
  ["Ai", "智能助手"],
  ["Skull", "骷髅"],
  ["Bombs", "炸弹"],
  ["Coffee", "咖啡"],
  ["Cake", "蛋糕"],
  ["Beer", "啤酒"],
  ["Flower", "鲜花"],
  ["Watermelon", "西瓜"],
  ["Rich", "土豪"],
  ["Heart", "爱心"],
  ["Moon", "月亮"],
  ["Sun", "太阳"],
  ["Star", "星星"],
  ["RedPacket", "红包"],
  ["Celebrate", "庆祝"],
  ["Bless", "福"],
  ["Fortune", "发财"],
  ["Convinced", "服"],
  ["Prohibit", "禁止"],
  ["666", "六六六"],
  ["857", "八五七"],
  ["Knife", "刀"],
  ["Like", "赞"],
];

const TUI_EMOJI_BY_NAME = Object.fromEntries(
  TUI_EMOJI_DEFINITIONS.map(([name, label], index) => [name, { index, label }])
);
const TUI_EMOJI_TOKEN_RE = /\[TUIEmoji_([A-Za-z0-9]+)\]/g;
const TUI_EMOJI_STICKER_GROUP_ID = "built-in-tuiemoji";

const CHAT_MEDIA_LIMITS = {
  image: 20 * 1024 * 1024,
  gif: 20 * 1024 * 1024,
  audio: 20 * 1024 * 1024,
  video: 100 * 1024 * 1024,
  file: 40 * 1024 * 1024,
  flash: 20 * 1024 * 1024,
};
const TIM_VIDEO_MIME_TYPES = new Set(["video/mp4", "video/quicktime", "video/webm"]);
const TIM_VIDEO_FILE_EXTENSION_RE = /\.(?:mp4|mov|webm)$/i;
const TIM_IMAGE_MIME_TYPES = new Set(["image/avif", "image/jpeg", "image/png", "image/gif", "image/webp"]);
const TIM_IMAGE_FILE_EXTENSION_RE = /\.(?:avif|jpe?g|png|gif|webp)$/i;
const FLASH_IMAGE_MIME_TYPES = new Set(["image/avif", "image/jpeg", "image/png", "image/gif", "image/webp"]);
const FLASH_IMAGE_FILE_EXTENSION_RE = /\.(?:avif|jpe?g|png|gif|webp)$/i;
const GENERIC_PICKER_MIME_TYPES = new Set(["", "application/octet-stream"]);
const CHAT_FILE_MIME_BY_EXTENSION = {
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
  gif: "image/gif",
  webp: "image/webp",
  mp4: "video/mp4",
  mov: "video/quicktime",
  webm: "video/webm",
  avif: "image/avif",
};

function parseJsonValue(value) {
  if (value && typeof value === "object") return value;
  const raw = String(value || "").trim();
  if (!raw || !/^[{[]/.test(raw)) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

const NATIVE_QUOTE_KIND_BY_TYPE = Object.freeze({
  1: "text",
  2: "custom",
  3: "image",
  4: "audio",
  5: "video",
  6: "file",
  7: "location",
  8: "face",
  10: "relay",
});

const NATIVE_QUOTE_TYPE_BY_KIND = Object.freeze({
  text: 1,
  custom: 2,
  flash: 2,
  image: 3,
  audio: 4,
  video: 5,
  file: 6,
  location: 7,
  face: 8,
  relay: 10,
});

function nativeMessageQuoteKind(value) {
  const raw = String(value ?? "").trim().toLowerCase();
  const numeric = Number(raw);
  if (Number.isInteger(numeric) && numeric > 0) return NATIVE_QUOTE_KIND_BY_TYPE[numeric] || "custom";
  if (["sound", "voice"].includes(raw)) return "audio";
  if (["merge", "merger"].includes(raw)) return "relay";
  if (raw === "emoji") return "face";
  return raw || "text";
}

function nativeMessageQuoteInteger(value) {
  const numeric = Number(value);
  return Number.isSafeInteger(numeric) && numeric > 0 ? numeric : 0;
}

function nativeMessageQuoteTimestamp(value) {
  const numeric = Number(value);
  if (Number.isFinite(numeric) && numeric > 0) {
    return Math.trunc(numeric >= 10_000_000_000 ? numeric / 1000 : numeric);
  }
  const parsed = Date.parse(String(value || ""));
  return Number.isFinite(parsed) ? Math.max(0, Math.trunc(parsed / 1000)) : 0;
}

function nativeMessageQuoteAbstract(quote) {
  const kind = String(quote?.kind || "");
  if (["image", "audio", "video", "location", "face"].includes(kind)) return "";
  const text = String(quote?.text || "");
  if (kind === "file") return text.replace(/^\[文件\]\s*/, "");
  if (kind === "relay") return text.replace(/^\[聊天记录\]\s*/, "");
  return text;
}

function normalizeMessageQuote(value) {
  let payload = value && typeof value === "object" && !Array.isArray(value) ? value : parseJsonValue(value);
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return null;
  if (payload.messageReply && typeof payload.messageReply === "object") {
    if (String(payload.messageReply.messageRootID || "").trim()) return null;
    if (nativeMessageQuoteInteger(payload.messageReply.version) > 1) return null;
    payload = payload.messageReply;
  } else if (payload.bbw_message && typeof payload.bbw_message === "object") {
    payload = payload.bbw_message.quote;
  } else if (payload.quote && typeof payload.quote === "object") {
    payload = payload.quote;
  }
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return null;
  const bounded = (candidate, limit) => String(candidate ?? "").trim().slice(0, limit);
  const quote = {
    message_id: bounded(payload.message_id ?? payload.messageId ?? payload.messageID ?? payload.id, 512),
    message_random: bounded(payload.message_random ?? payload.messageRandom ?? payload.msg_random, 80),
    message_sequence: bounded(
      payload.message_sequence ?? payload.messageSequence ?? payload.sequence ?? payload.msg_sequence,
      80
    ),
    sender_uid: bounded(payload.sender_uid ?? payload.senderUid ?? payload.fromUserId ?? payload.from_user_id ?? payload.from, 128),
    sender_name: bounded(payload.sender_name ?? payload.senderName ?? payload.fromUserNickname ?? payload.from_user_nickname ?? payload.messageSender ?? payload.author, 120),
    text: bounded(payload.text ?? payload.preview ?? payload.webAbstract ?? payload.messageAbstract ?? payload.content, 500),
    kind: bounded(nativeMessageQuoteKind(payload.kind ?? payload.message_type ?? payload.messageType ?? payload.type), 40),
    sent_at: bounded(payload.sent_at ?? payload.sentAt ?? payload.messageTime ?? payload.timestamp ?? payload.time, 80),
  };
  return [quote.message_id, quote.message_random, quote.sender_uid, quote.text].some(Boolean) ? quote : null;
}

function messageQuoteCloudCustomData(quote) {
  const normalized = normalizeMessageQuote(quote);
  if (!normalized) return "";
  const messageReply = {
    messageAbstract: nativeMessageQuoteAbstract(normalized),
    messageID: normalized.message_id,
    messageSender: normalized.sender_name || normalized.sender_uid,
    messageSequence: nativeMessageQuoteInteger(normalized.message_sequence),
    messageTime: nativeMessageQuoteTimestamp(normalized.sent_at),
    messageType: NATIVE_QUOTE_TYPE_BY_KIND[normalized.kind] || 2,
    version: 1,
  };
  if (normalized.message_random) messageReply.messageRandom = normalized.message_random;
  if (normalized.sender_uid) messageReply.senderUid = normalized.sender_uid;
  if (normalized.kind) messageReply.kind = normalized.kind;
  return JSON.stringify({
    messageReply,
  });
}

function messageQuoteFrom(message, payload, cloud) {
  return (
    normalizeMessageQuote(message?.quote) ||
    normalizeMessageQuote(payload?.quote) ||
    normalizeMessageQuote(cloud?.parsed) ||
    normalizeMessageQuote(cloud?.raw)
  );
}

function messageQuotePreviewText(entry) {
  if (!entry) return "";
  const kind = String(entry.kind || "text");
  if (kind === "text") return String(entry.text || "").trim().slice(0, 500);
  if (kind === "file") {
    return String(
      entry.media?.name ||
        firstMessageValue([entry.payload, entry], ["fileName", "file_name", "name"], "")
    )
      .trim()
      .slice(0, 500);
  }
  if (kind === "relay") {
    return String(firstMessageValue([entry.payload, entry], ["title", "Title", "text", "content"], ""))
      .trim()
      .slice(0, 500);
  }
  if (["custom", "flash"].includes(kind)) {
    return String(entry.text || customMessageText(entry.payload || {}) || "").trim().slice(0, 500);
  }
  return "";
}

function messageQuoteSnapshot(entry) {
  if (!entry || typeof entry !== "object") return null;
  const peer = String(entry.peer || S.activePeer || "").trim();
  const me = String(S.user?.uid || S.user?.id || "").trim();
  const senderUid = String(
    entry.senderUid ||
      entry.sender_uid ||
      entry.rawMessage?.from ||
      entry.rawMessage?.from_user_id ||
      (entry.type === "mine" ? me : peer)
  ).trim();
  const conversation = S.conversations.find((item) => conversationPeer(item) === peer) || {};
  const senderName = String(
    entry.senderName ||
      entry.sender_name ||
      (entry.type === "mine"
        ? S.user?.nickname || S.user?.name || "我"
        : conversationDisplayName(conversation) || (peer === S.activePeer ? S.activePeerName : "") || `用户 ${peer}`)
  ).trim();
  return normalizeMessageQuote({
    message_id: entry.id,
    message_random: entry.messageRandom || timMessageRandom(entry),
    message_sequence: entry.sequence || timMessageSequence(entry),
    sender_uid: senderUid,
    sender_name: senderName,
    text: messageQuotePreviewText(entry),
    kind: entry.kind || "text",
    sent_at: entry.timestamp,
  });
}

function messageQuoteAuthorLabel(quote) {
  const normalized = normalizeMessageQuote(quote);
  if (!normalized) return "未知用户";
  if (normalized.sender_name) return normalized.sender_name;
  const me = String(S.user?.uid || S.user?.id || "");
  if (normalized.sender_uid && normalized.sender_uid === me) return "我";
  if (normalized.sender_uid && normalized.sender_uid === String(S.activePeer || "")) {
    return S.activePeerName || `用户 ${normalized.sender_uid}`;
  }
  return normalized.sender_uid ? `用户 ${normalized.sender_uid}` : "未知用户";
}

function messageQuoteDisplayText(quote) {
  const normalized = normalizeMessageQuote(quote);
  if (!normalized) return "[消息]";
  if (normalized.kind === "file") {
    const name = normalized.text.replace(/^\[文件\]\s*/, "");
    return name ? `[文件] ${name}` : "[文件]";
  }
  if (normalized.kind === "text" && normalized.text) return tuiEmojiPreviewText(normalized.text);
  if (normalized.text) return normalized.text;
  const labels = {
    image: "[图片]",
    audio: "[语音]",
    video: "[视频]",
    file: "[文件]",
    face: "[动画表情]",
    location: "[地理位置]",
    relay: "[聊天记录]",
    custom: "[自定义消息]",
  };
  return labels[normalized.kind] || "[消息]";
}

function decodeMessageData(value) {
  if (value == null) return "";
  if (typeof value === "string") return value;
  let bytes = null;
  if (value instanceof ArrayBuffer) bytes = new Uint8Array(value);
  else if (ArrayBuffer.isView(value)) bytes = new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
  else if (Array.isArray(value)) bytes = new Uint8Array(value);
  else if (Array.isArray(value?.data)) bytes = new Uint8Array(value.data);
  if (bytes) {
    try {
      return new TextDecoder("utf-8").decode(bytes).replace(/\0+$/g, "");
    } catch {
      return "";
    }
  }
  return String(value?.url || value?.value || "");
}

function tuiEmojiPreviewText(value) {
  return String(value || "").replace(TUI_EMOJI_TOKEN_RE, (token, name) => {
    const emoji = TUI_EMOJI_BY_NAME[name];
    return emoji ? `[${emoji.label}]` : token;
  });
}

function messageTextHtml(value) {
  const text = String(value || "");
  let html = "";
  let offset = 0;
  for (const match of text.matchAll(TUI_EMOJI_TOKEN_RE)) {
    const emoji = TUI_EMOJI_BY_NAME[match[1]];
    if (!emoji) continue;
    html += esc(text.slice(offset, match.index));
    html += `<img class="chat-inline-emoji" src="/static/tuiemoji/emoji_${emoji.index}.png" alt="[${esc(
      emoji.label
    )}]" title="${esc(emoji.label)}" loading="lazy" decoding="async" />`;
    offset = Number(match.index) + match[0].length;
  }
  return html + esc(text.slice(offset));
}

function customMessageText(payload) {
  const decoded = decodeMessageData(payload?.data);
  const parsed = parseJsonValue(decoded);
  if (parsed && typeof parsed === "object") {
    const nested = firstMessageValue([parsed], ["text", "content", "message", "title"], "");
    if (nested) return String(nested);
  }
  if (decoded && !parseJsonValue(decoded)) return decoded;
  return String(firstMessageValue([payload], ["description", "Desc", "extension", "Ext"], ""));
}

function messageBodyElement(message) {
  const rows = message?.MsgBody || message?.msg_body || message?.message_body;
  if (!Array.isArray(rows) || !rows.length) return null;
  return rows.find((item) => item && typeof item === "object") || null;
}

function messagePayload(message) {
  const body = messageBodyElement(message);
  const candidates = [
    message?.payload,
    message?.msg_content,
    message?.msgContent,
    body?.MsgContent,
    body?.msg_content,
    message?.media,
  ];
  for (const value of candidates) {
    if (value && typeof value === "object" && !Array.isArray(value)) return value;
    const parsed = parseJsonValue(value);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) return parsed;
  }
  return {};
}

function messageObjectName(message) {
  const body = messageBodyElement(message);
  const rawType = String(message?.type || "").trim();
  const sdkType = /^TIM[A-Za-z0-9]+Elem$/.test(rawType) ? rawType : "";
  return String(
    message?.object_name ||
      message?.objectName ||
      message?.message_object_name ||
      sdkType ||
      message?.messageType ||
      message?.msg_type ||
      message?.MsgType ||
      body?.MsgType ||
      body?.msg_type ||
      ""
  );
}

function messageCloudCustomData(message, payload = messagePayload(message)) {
  const raw =
    message?.cloudCustomData ??
    message?.cloud_custom_data ??
    message?.CloudCustomData ??
    payload?.cloudCustomData ??
    payload?.cloud_custom_data ??
    "";
  return { raw, parsed: parseJsonValue(raw) };
}

function firstMessageValue(objects, keys, fallback = "") {
  for (const object of objects) {
    if (!object || typeof object !== "object") continue;
    for (const key of keys) {
      const value = object[key];
      if (value !== undefined && value !== null && value !== "") return value;
    }
  }
  return fallback;
}

function canonicalMessageID(message, payload = messagePayload(message), cloud = messageCloudCustomData(message, payload)) {
  const parsedCloud =
    message?.cloudCustomDataParsed && typeof message.cloudCustomDataParsed === "object"
      ? message.cloudCustomDataParsed
      : cloud?.parsed;
  const nestedMessage =
    message?.message && typeof message.message === "object" && !Array.isArray(message.message)
      ? message.message
      : null;
  const namespaces = [
    message?.bbw_message,
    message?.bbwMessage,
    payload?.bbw_message,
    payload?.bbwMessage,
    parsedCloud?.bbw_message,
    parsedCloud?.bbwMessage,
  ];
  const direct = firstMessageValue(
    [message, nestedMessage, payload],
    ["canonicalMessageId", "canonical_message_id"],
    ""
  );
  if (direct) return String(direct).trim();
  return String(firstMessageValue(namespaces, ["message_id", "messageId"], "")).trim();
}

function isWebLocalCanonicalMessage(entry) {
  const provider = String(entry?.provider || "").trim().toLowerCase();
  const source = String(entry?.source || "").trim().toLowerCase();
  return provider === "web-local" || source === "web-local";
}

function isTimAuthoritativeMessage(entry) {
  if (!entry || isWebLocalCanonicalMessage(entry)) return false;
  const provider = String(entry.provider || "").trim().toLowerCase();
  const source = String(entry.source || "").trim().toLowerCase();
  return (
    ["tim", "tim-rest", "tim_rest", "rest", "http", "jd-chat", "jd_chat", "jd"].includes(provider) ||
    ["tim", "tim-rest", "tim_rest", "rest", "http", "jd-chat", "jd_chat", "jd"].includes(source) ||
    Boolean(entry.rawMessage) ||
    Boolean(entry.msgKey)
  );
}

function preferredCanonicalMessageAuthority(previous, incoming) {
  if (isTimAuthoritativeMessage(incoming)) return incoming;
  if (isTimAuthoritativeMessage(previous)) return previous;
  if (isWebLocalCanonicalMessage(incoming)) return incoming;
  if (isWebLocalCanonicalMessage(previous)) return previous;
  return null;
}

function mergedMessageRevoked(previous, incoming) {
  if (isTimAuthoritativeMessage(previous) || isTimAuthoritativeMessage(incoming)) {
    return Boolean(
      (isTimAuthoritativeMessage(previous) && previous?.revoked) ||
        (isTimAuthoritativeMessage(incoming) && incoming?.revoked)
    );
  }
  const authority = preferredCanonicalMessageAuthority(previous, incoming);
  return authority ? Boolean(authority.revoked) : Boolean(previous?.revoked || incoming?.revoked);
}

function shouldApplyCompatibilityRevocation(previous, revoked) {
  return !isTimAuthoritativeMessage(previous) || isTimAuthoritativeMessage(revoked);
}

function numericMessageValue(value, fallback = 0) {
  const number = Number(value);
  return Number.isFinite(number) && number >= 0 ? number : fallback;
}

function isRemoteMessageMediaUrl(url) {
  return /^https?:\/\//i.test(String(url || ""));
}

function messageMediaUrlCandidates(objects, keys) {
  const values = [];
  for (const object of objects) {
    if (!object || typeof object !== "object") continue;
    for (const key of keys) {
      const url = mediaUrl(object[key]);
      if (url && !values.includes(url)) values.push(url);
    }
  }
  return values;
}

function preferredMessageMediaUrl(objects, preferredKeys, fallbackKeys = []) {
  const preferred = messageMediaUrlCandidates(objects, preferredKeys);
  const fallback = messageMediaUrlCandidates(objects, fallbackKeys);
  return (
    preferred.find(isRemoteMessageMediaUrl) ||
    fallback.find(isRemoteMessageMediaUrl) ||
    preferred[0] ||
    fallback[0] ||
    ""
  );
}

function isTencentRichMediaUrl(value) {
  const url = mediaUrl(value);
  if (!isRemoteMessageMediaUrl(url)) return false;
  try {
    const parsed = new URL(url);
    return /(?:^|\.)(?:imrich\.qcloud\.com|rich\.my-imcloud\.com)$/i.test(parsed.hostname);
  } catch {
    return /^(?:https?:)?\/\/(?:[^./?#]+\.)*(?:imrich\.qcloud\.com|rich\.my-imcloud\.com)(?=[:/?#]|$)/i.test(url);
  }
}

function isUnauthenticatedTencentRichMediaUrl(value) {
  const url = mediaUrl(value);
  if (!isTencentRichMediaUrl(url)) return false;
  try {
    const parsed = new URL(url);
    const authKey = [...parsed.searchParams.entries()].find(
      ([key]) => String(key).toLowerCase() === "authkey"
    );
    return !String(authKey?.[1] || "").trim();
  } catch {
    return !/[?&]authKey=[^&#]+/i.test(url);
  }
}

function preferredAudioMessageUrl(objects) {
  const candidates = messageMediaUrlCandidates(objects, [
    "url",
    "audioUrl",
    "audio_url",
    "soundUrl",
    "sound_url",
    "fileUrl",
    "file_url",
    "remoteAudioUrl",
    "remote_audio_url",
  ]);
  return (
    candidates.find((url) => isRemoteMessageMediaUrl(url) && !isUnauthenticatedTencentRichMediaUrl(url)) ||
    candidates.find((url) => !isUnauthenticatedTencentRichMediaUrl(url)) ||
    candidates[0] ||
    ""
  );
}

function normalizeMessageKind(message, payload, text, cloud) {
  const supportedKinds = ["text", "image", "audio", "video", "file", "face", "flash", "location", "relay", "custom"];
  const explicit = [message?.kind, message?.message_type, message?.media_type, message?.type]
    .map((value) => String(value || "").trim().toLowerCase())
    .find((value) => supportedKinds.includes(value));
  if (explicit) return explicit;
  const objectName = messageObjectName(message).trim().toLowerCase();
  let kind = TIM_KIND_BY_OBJECT[objectName] || "";
  if (!kind) {
    const elementType = Number(message?.elem_type ?? message?.element_type ?? message?.getElemType);
    if (Number.isInteger(elementType)) kind = TIM_KIND_BY_ELEMENT[elementType] || "";
  }
  if (!kind) {
    if (payload.imageInfoArray || payload.image_info_array || payload.imageUrl || payload.image_url) kind = "image";
    else if (payload.videoUrl || payload.video_url || payload.snapshotUrl || payload.snapshot_url) kind = "video";
    else if (payload.fileUrl || payload.file_url || payload.fileName || payload.file_name) kind = "file";
    else if (payload.audioUrl || payload.audio_url || payload.second || payload.duration) kind = "audio";
    else if (payload.index != null && payload.data != null) kind = "face";
    else kind = "text";
  }
  const custom = parseJsonValue(decodeMessageData(payload.data)) || {};
  const cloudData = cloud.parsed || {};
  const flashMarker = `${text} ${payload.description || ""} ${custom.text || ""} ${custom.link || ""} ${custom.type || custom.businessID || custom.business_id || ""}`;
  const flashID = firstMessageValue(
    [message, payload, custom, cloudData],
    ["uniqueid", "unique_id", "flash_unique_id", "flash_id", "flashId", "id"],
    ""
  );
  if (
    explicit === "flash" ||
    /flash[_ -]?photo/i.test(flashMarker) ||
    (/点击查看\s*5\s*秒闪图|闪图/.test(flashMarker) && (flashID || cloud.raw))
  ) {
    return "flash";
  }
  return kind;
}

function normalizeImageMedia(payload, message) {
  let rows =
    payload.imageInfoArray ||
    payload.image_info_array ||
    payload.images ||
    payload.image_list ||
    payload.attachments ||
    message?.attachments ||
    [];
  const parsedRows = parseJsonValue(rows);
  if (Array.isArray(parsedRows)) rows = parsedRows;
  if (!Array.isArray(rows)) rows = [];
  const images = rows
    .map((item) => {
      const image = item && typeof item === "object" ? item : {};
      return {
        url: preferredMessageMediaUrl(
          [image],
          ["imageUrl", "image_url", "originalUrl", "original_url"],
          ["url", "URL", "thumbnail_url"]
        ),
        thumbnail: preferredMessageMediaUrl(
          [image],
          ["thumbnailUrl", "thumbnail_url", "thumbUrl", "thumb_url"],
          ["thumbnail"]
        ),
        type: numericMessageValue(firstMessageValue([image], ["type", "imageType", "image_type"], -1), -1),
        width: numericMessageValue(firstMessageValue([image], ["width", "imageWidth", "image_width"], 0)),
        height: numericMessageValue(firstMessageValue([image], ["height", "imageHeight", "image_height"], 0)),
        size: numericMessageValue(firstMessageValue([image], ["size", "imageSize", "image_size"], 0)),
      };
    })
    .filter((item) => item.url);
  const direct = preferredMessageMediaUrl(
    [payload, message, message?.media],
    ["imageUrl", "image_url", "originalUrl", "original_url"],
    ["url", "URL", "fileUrl", "file_url"]
  );
  const directThumbnail = preferredMessageMediaUrl(
    [payload, message, message?.media],
    ["thumbnailUrl", "thumbnail_url", "thumbUrl", "thumb_url"],
    ["thumbnail"]
  );
  // TIM Web SDK 2.27.6: 0 original, 1 large, 2 thumbnail.
  const original = images.find((item) => item.type === 0) || images.find((item) => item.type === 1) || images[0];
  const thumbnail = images.find((item) => item.type === 2) || images.find((item) => item.type === 1) || original;
  const timThumb = images.find((item) => item.type === 2);
  const urlChoices = [original?.url, direct, thumbnail?.url].filter(Boolean);
  const thumbnailChoices = [
    timThumb?.url,
    thumbnail?.thumbnail,
    original?.thumbnail,
    directThumbnail,
    thumbnail?.url,
    original?.url,
    direct,
  ].filter(Boolean);
  return {
    url: urlChoices.find(isRemoteMessageMediaUrl) || urlChoices[0] || "",
    thumbnail: thumbnailChoices.find(isRemoteMessageMediaUrl) || thumbnailChoices[0] || "",
    width:
      original?.width ||
      thumbnail?.width ||
      numericMessageValue(firstMessageValue([message?.media, payload, message], ["width", "imageWidth", "image_width"], 0)),
    height:
      original?.height ||
      thumbnail?.height ||
      numericMessageValue(firstMessageValue([message?.media, payload, message], ["height", "imageHeight", "image_height"], 0)),
    size:
      original?.size ||
      numericMessageValue(firstMessageValue([message?.media, payload, message], ["size", "imageSize", "image_size"], 0)),
    uuid: String(firstMessageValue([payload, message], ["UUID", "uuid"], "")),
    ...normalizeNativeMediaIdentity([message?.media, payload, message]),
  };
}

function normalizeNativeMediaIdentity(objects) {
  const attachmentId = String(
    firstMessageValue(objects, ["attachment_id", "attachmentId", "flash_id", "flashId"], "")
  ).trim();
  const assetId = String(firstMessageValue(objects, ["asset_id", "assetId"], "")).trim();
  const contentType = String(
    firstMessageValue(objects, ["content_type", "contentType", "mime"], "")
  ).trim();
  const sha256 = String(firstMessageValue(objects, ["sha256"], "")).trim();
  return {
    attachmentId,
    assetId,
    contentType,
    sha256,
    native: Boolean(attachmentId && assetId),
  };
}

function normalizeEntryMedia(kind, payload, message) {
  const objects = [message?.media, payload, message];
  if (kind === "image") return normalizeImageMedia(payload, message);
  if (kind === "flash") {
    return {
      ...(message?.media && typeof message.media === "object" ? message.media : {}),
      ...normalizeNativeMediaIdentity(objects),
    };
  }
  if (kind === "audio") {
    const sdkObjects = [payload, message, message?.media];
    return {
      // preferredAudioMessageUrl checks SDK "url" before "remoteAudioUrl" so
      // an authenticated/proxied source wins over Tencent's bare media URL.
      url: preferredAudioMessageUrl(sdkObjects),
      duration: numericMessageValue(firstMessageValue(sdkObjects, ["second", "duration", "audioSecond", "audio_second"], 0)),
      size: numericMessageValue(firstMessageValue(sdkObjects, ["size", "fileSize", "file_size"], 0)),
      uuid: String(firstMessageValue(sdkObjects, ["UUID", "uuid"], "")),
      name: String(firstMessageValue(sdkObjects, ["name", "filename", "fileName", "file_name"], "语音")),
      ...normalizeNativeMediaIdentity(sdkObjects),
    };
  }
  if (kind === "video") {
    const sdkObjects = [payload, message, message?.media];
    return {
      url: preferredMessageMediaUrl(
        sdkObjects,
        ["remoteVideoUrl", "remote_video_url"],
        ["videoUrl", "video_url", "url", "fileUrl", "file_url"]
      ),
      poster: preferredMessageMediaUrl(
        sdkObjects,
        ["snapshotUrl", "snapshot_url", "thumbUrl", "thumb_url", "thumbnail_url"],
        ["poster", "cover"]
      ),
      duration: numericMessageValue(firstMessageValue(sdkObjects, ["videoSecond", "video_second", "second", "duration"], 0)),
      size: numericMessageValue(firstMessageValue(sdkObjects, ["videoSize", "video_size", "size", "fileSize"], 0)),
      width: numericMessageValue(firstMessageValue(sdkObjects, ["snapshotWidth", "snapshot_width", "thumbWidth", "width"], 0)),
      height: numericMessageValue(firstMessageValue(sdkObjects, ["snapshotHeight", "snapshot_height", "thumbHeight", "height"], 0)),
      uuid: String(firstMessageValue(sdkObjects, ["videoUUID", "video_uuid", "UUID", "uuid"], "")),
      name: String(firstMessageValue(sdkObjects, ["name", "filename", "fileName", "file_name"], "视频")),
      ...normalizeNativeMediaIdentity(sdkObjects),
    };
  }
  if (kind === "file") {
    return {
      url: mediaUrl(firstMessageValue(objects, ["fileUrl", "file_url", "url"], "")),
      name: String(firstMessageValue(objects, ["fileName", "file_name", "name"], "文件")),
      size: numericMessageValue(firstMessageValue(objects, ["fileSize", "file_size", "size"], 0)),
      uuid: String(firstMessageValue(objects, ["UUID", "uuid"], "")),
      ...normalizeNativeMediaIdentity(objects),
    };
  }
  if (kind === "face") {
    const raw = decodeMessageData(firstMessageValue(objects, ["data", "faceKey", "face_key", "url"], ""));
    const parsed = parseJsonValue(raw);
    const url = mediaUrl(
      typeof parsed === "object" && parsed
        ? firstMessageValue([parsed], ["url", "image", "faceUrl", "face_url"], "")
        : raw
    );
    return {
      url,
      data: raw,
      index: numericMessageValue(firstMessageValue(objects, ["index", "groupID", "group_id"], 0)),
      width: numericMessageValue(firstMessageValue(objects, ["width"], 0)),
      height: numericMessageValue(firstMessageValue(objects, ["height"], 0)),
    };
  }
  if (kind === "location") {
    return {
      description: String(firstMessageValue(objects, ["description", "desc", "address"], "位置消息")),
      latitude: firstMessageValue(objects, ["latitude", "lat"], ""),
      longitude: firstMessageValue(objects, ["longitude", "lng", "lon"], ""),
    };
  }
  return message?.media && typeof message.media === "object" ? message.media : {};
}

function messageFlashID(message, payload, cloud) {
  const custom = parseJsonValue(decodeMessageData(payload.data)) || {};
  const parsed = cloud.parsed || {};
  const direct = firstMessageValue(
    [message, payload, custom, parsed],
    ["uniqueid", "unique_id", "flash_unique_id", "flash_id", "flashId", "cloud_custom_data"],
    ""
  );
  if (direct && typeof direct !== "object") return String(direct);
  const raw = String(cloud.raw || "").trim();
  return parseJsonValue(raw) ? "" : raw;
}

function messagePreview(entry) {
  if (!entry) return "[消息]";
  if (entry.revoked) return "[消息已撤回]";
  if (entry.kind === "text") return tuiEmojiPreviewText(entry.text) || "[文本]";
  if (entry.kind === "image") return "[图片]";
  if (entry.kind === "audio") return "[语音]";
  if (entry.kind === "video") return "[视频]";
  if (entry.kind === "file") return entry.media?.name ? `[文件] ${entry.media.name}` : "[文件]";
  if (entry.kind === "face") return "[表情包]";
  if (entry.kind === "flash") return "[闪图]";
  if (entry.kind === "location") return "[位置]";
  if (entry.kind === "relay") return "[聊天记录]";
  return tuiEmojiPreviewText(entry.text) || "[自定义消息]";
}

function formatFileSize(value) {
  const bytes = Number(value);
  if (!Number.isFinite(bytes) || bytes <= 0) return "大小未知";
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(bytes < 10240 ? 1 : 0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(bytes < 10 * 1024 * 1024 ? 1 : 0)} MB`;
}

function formatMediaDuration(value) {
  const seconds = Math.max(0, Math.round(Number(value) || 0));
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}

function audioPlayedStorage() {
  try {
    const value = JSON.parse(localStorage.getItem("bbw:im:audio-played") || "[]");
    return new Set(Array.isArray(value) ? value.map(String) : []);
  } catch {
    return new Set();
  }
}

function isAudioPlayed(id) {
  return Boolean(id) && audioPlayedStorage().has(String(id));
}

function rememberAudioPlayed(id) {
  if (!id) return;
  try {
    const played = audioPlayedStorage();
    played.add(String(id));
    localStorage.setItem("bbw:im:audio-played", JSON.stringify([...played].slice(-300)));
  } catch {
    /* Private browsing can disable localStorage. */
  }
}

function voiceTranscriptStorage() {
  try {
    const value = JSON.parse(localStorage.getItem(VOICE_TRANSCRIPT_STORAGE_KEY) || "{}");
    return value && typeof value === "object" && !Array.isArray(value) ? value : {};
  } catch {
    return {};
  }
}

function voiceTranscriptEntryKey(entry) {
  const account = String(S.user?.uid || S.user?.id || "anonymous");
  return `${account}|${messageIdentityKey(entry)}`;
}

function storedVoiceTranscript(entry) {
  const key = voiceTranscriptEntryKey(entry);
  const stored = voiceTranscriptStorage()[key];
  if (!stored || typeof stored !== "object") return { text: "", status: 0 };
  const text = String(stored.text || "").trim().slice(0, 5000);
  const status = Number(stored.status) === 1 ? 1 : text ? 3 : 0;
  return { text, status };
}

function persistVoiceTranscript(entry, text, status) {
  const normalizedText = String(text || "").trim().slice(0, 5000);
  if (!normalizedText) return;
  try {
    const stored = voiceTranscriptStorage();
    stored[voiceTranscriptEntryKey(entry)] = {
      text: normalizedText,
      status: Number(status) === 1 ? 1 : 3,
      at: Date.now(),
    };
    const limited = Object.fromEntries(
      Object.entries(stored)
        .sort((a, b) => Number(b[1]?.at || 0) - Number(a[1]?.at || 0))
        .slice(0, VOICE_TRANSCRIPT_STORAGE_LIMIT)
    );
    localStorage.setItem(VOICE_TRANSCRIPT_STORAGE_KEY, JSON.stringify(limited));
  } catch {
    /* Voice text remains available for the current page when storage is unavailable. */
  }
}

function messageVoiceTranscript(message, payload = messagePayload(message)) {
  const localCustomRaw = firstMessageValue(
    [message, payload],
    ["localCustomData", "local_custom_data", "LocalCustomData"],
    ""
  );
  const localCustom = parseJsonValue(localCustomRaw) || {};
  const text = String(
    firstMessageValue(
      [localCustom, message, payload],
      ["voice_to_text", "voiceToText", "convertedText", "speechText", "recognitionText"],
      ""
    ) || ""
  )
    .trim()
    .slice(0, 5000);
  const rawStatus = Number(
    firstMessageValue(
      [localCustom, message, payload],
      ["voice_to_text_view_status", "voiceToTextViewStatus", "voiceTextStatus"],
      0
    )
  );
  return {
    text,
    status: rawStatus === 1 ? 1 : text ? 3 : rawStatus === 2 ? 2 : 0,
  };
}

function hydrateVoiceTranscript(entry, message, payload) {
  if (entry?.kind !== "audio") return entry;
  const embedded = messageVoiceTranscript(message, payload);
  const stored = storedVoiceTranscript(entry);
  entry.voiceText = embedded.text || stored.text;
  entry.voiceTextStatus = embedded.text ? embedded.status : stored.status;
  if (S.imVoiceTranscriptLoading.has(voiceTranscriptEntryKey(entry))) entry.voiceTextStatus = 2;
  return entry;
}

function voiceTranscriptActionInfo(entry) {
  if (!entry || entry.kind !== "audio" || entry.revoked || entry.delivery === "sending" || entry.delivery === "failed") {
    return null;
  }
  const text = String(entry.voiceText || "").trim();
  const status = Number(entry.voiceTextStatus || 0);
  if (status === 2 || S.imVoiceTranscriptLoading.has(voiceTranscriptEntryKey(entry))) {
    return { label: "转换中", title: "正在将语音转换为文字", disabled: true };
  }
  if (text) {
    return status === 1
      ? { label: "显示文字", title: "显示这条语音的文字内容", disabled: false }
      : { label: "收起文字", title: "收起这条语音的文字内容", disabled: false };
  }
  if (entry.rawMessage && S.imMode === "sdk" && typeof S.chat?.convertVoiceToText === "function") {
    return { label: "转文字", title: "将这条语音转换为文字", disabled: false };
  }
  return null;
}

function updateVoiceTranscriptEntry(entry, text, status, { persist = true } = {}) {
  const key = messageIdentityKey(entry);
  const index = S.imMessages.findIndex((item) => messageIdentityKey(item) === key);
  if (index < 0) return null;
  const next = {
    ...S.imMessages[index],
    voiceText: String(text || "").trim().slice(0, 5000),
    voiceTextStatus: Number(status) || 0,
  };
  S.imMessages[index] = next;
  if (persist && next.voiceText) persistVoiceTranscript(next, next.voiceText, next.voiceTextStatus);
  if (!refreshChatMessageEntry(next)) refreshChatLog();
  return next;
}

function voiceTranscriptResultText(result) {
  const candidates = [
    result?.data?.result,
    result?.result,
    result?.data?.text,
    result?.text,
    result?.data?.voiceText,
  ];
  return String(candidates.find((value) => typeof value === "string" && value.trim()) || "")
    .trim()
    .slice(0, 5000);
}

async function convertChatVoiceToText(id, messageRandom = "") {
  let entry = findChatMessageByIdentity(id, messageRandom);
  if (!entry || entry.kind !== "audio" || entry.revoked) throw new Error("这条语音当前无法转文字");
  const existingText = String(entry.voiceText || "").trim();
  if (existingText) {
    const nextStatus = Number(entry.voiceTextStatus) === 1 ? 3 : 1;
    updateVoiceTranscriptEntry(entry, existingText, nextStatus);
    return;
  }
  if (!entry.rawMessage || S.imMode !== "sdk" || typeof S.chat?.convertVoiceToText !== "function") {
    throw new Error("当前消息通道暂不支持语音转文字");
  }
  const storageKey = voiceTranscriptEntryKey(entry);
  if (S.imVoiceTranscriptLoading.has(storageKey)) return;
  S.imVoiceTranscriptLoading.add(storageKey);
  updateVoiceTranscriptEntry(entry, "", 2, { persist: false });
  try {
    const result = await withTimeout(
      Promise.resolve(
        S.chat.convertVoiceToText({
          message: entry.rawMessage,
          language: "zh (cmn-Hans-CN)",
        })
      ),
      30000,
      "语音转文字"
    );
    const text = voiceTranscriptResultText(result);
    if (!text) throw new Error("没有识别到可显示的文字");
    S.imVoiceTranscriptLoading.delete(storageKey);
    entry = findChatMessageByIdentity(id, messageRandom) || entry;
    updateVoiceTranscriptEntry(entry, text, 3);
    toast("语音已转换为文字");
  } catch (error) {
    S.imVoiceTranscriptLoading.delete(storageKey);
    entry = findChatMessageByIdentity(id, messageRandom) || entry;
    updateVoiceTranscriptEntry(entry, "", 0, { persist: false });
    const detail = String(error?.message || error || "语音转文字失败");
    if (/unsupported|voice format|format/i.test(detail)) {
      throw new Error("这条语音的格式暂不支持转文字");
    }
    throw error;
  } finally {
    S.imVoiceTranscriptLoading.delete(storageKey);
  }
}

function optionalReadState(value) {
  if (value === true || value === 1) return true;
  if (value === false || value === 0) return false;
  const normalized = String(value ?? "").trim().toLowerCase();
  if (["read", "1", "true", "yes", "已读"].includes(normalized)) return true;
  if (["unread", "0", "false", "no", "未读"].includes(normalized)) return false;
  return null;
}

function timMessageTimestamp(message) {
  const raw = message?.time ?? message?.timestamp ?? message?.clientTime ?? 0;
  const numeric = Number(raw);
  if (Number.isFinite(numeric) && numeric > 0) return String(Math.trunc(numeric)).length === 10 ? numeric * 1000 : numeric;
  const parsed = Date.parse(String(raw || ""));
  return Number.isFinite(parsed) ? parsed : Date.now();
}

function timMessageSequence(message) {
  const explicit = String(
    message?.sequence ??
      message?.MsgSeq ??
      message?.msgSeq ??
      message?.msg_seq ??
      message?.seq ??
      ""
  ).trim();
  if (explicit) return explicit;
  if (!timMessageRevoked(message)) return "";
  const candidates = [
    message?.ID,
    message?.id,
    message?.messageID,
    message?.messageId,
    message?.upstream_message_id,
  ];
  for (const value of candidates) {
    const raw = String(value || "").trim();
    if (/^\d{1,20}$/.test(raw)) return raw;
  }
  return "";
}

function timMessageRandom(message) {
  const explicit = String(
    message?.messageRandom ??
      message?.message_random ??
      message?.msgRandom ??
      message?.msg_random ??
      message?.MsgRandom ??
      ""
  ).trim();
  if (/^\d{1,20}$/.test(explicit)) return explicit;
  const candidates = [
    message?.ID,
    message?.id,
    message?.messageID,
    message?.messageId,
    message?.MsgKey,
    message?.msg_key,
    message?.messageKey,
    message?.message_key,
  ];
  for (const value of candidates) {
    const raw = String(value || "").trim();
    const sdkMatch = raw.match(/^\d{12,}-\d{9,13}-(\d{1,20})$/);
    if (sdkMatch) return sdkMatch[1];
    const historyMatch = raw.match(/^\d{1,20}_(\d{1,20})_\d{9,13}$/);
    if (historyMatch) return historyMatch[1];
  }
  return "";
}

function timMessageDirection(message, me = String(S.user?.uid || S.user?.id || "")) {
  const explicit = String(message?.direction || message?.flow || "").trim().toLowerCase();
  if (["out", "outgoing", "sent", "send"].includes(explicit)) return "out";
  if (["in", "incoming", "received", "receive"].includes(explicit)) return "in";
  if (message?.type === "mine") return "out";

  const sender = String(
    message?.from ||
      message?.from_user_id ||
      message?.fromUserId ||
      message?.sender_id ||
      message?.senderId ||
      message?.From_Account ||
      ""
  );
  if (me && sender) return sender === me ? "out" : "in";
  const recipient = String(
    message?.to ||
      message?.to_user_id ||
      message?.toUserId ||
      message?.receiver_id ||
      message?.receiverId ||
      message?.To_Account ||
      ""
  );
  if (me && recipient) return recipient === me ? "in" : "out";
  const revoker = String(
    message?.revoker ??
      message?.revokerID ??
      message?.revokerId ??
      message?.revokeUserID ??
      message?.revokeUserId ??
      message?.revoke_user_id ??
      message?.operatorID ??
      message?.operatorId ??
      message?.operator_id ??
      ""
  );
  if (me && revoker) return revoker === me ? "out" : "in";
  return "";
}

function messageIdentityKey(entry) {
  const peer = String(entry?.peer || "");
  const direction = timMessageDirection(entry) || "unknown";
  const canonicalID = canonicalMessageID(entry);
  if (canonicalID) return `canonical|${canonicalID}`;
  const messageRandom = String(entry?.messageRandom || timMessageRandom(entry) || "");
  if (peer && messageRandom) return `tim|${peer}|${direction}|${messageRandom}`;
  const messageKey = String(entry?.msgKey || "");
  if (messageKey && !messageKey.startsWith("web-message:")) {
    return `key|${peer}|${direction}|${messageKey}`;
  }
  const id = String(entry?.id || "");
  if (id) return `id|${id}`;
  const mediaIdentity =
    entry?.attachmentId ||
    entry?.media?.attachmentId ||
    entry?.media?.url ||
    entry?.media?.uuid ||
    entry?.media?.data ||
    entry?.flashId ||
    "";
  return `fallback|${peer}|${direction}|${entry?.kind || "text"}|${entry?.timestamp || ""}|${entry?.text || ""}|${mediaIdentity}`;
}

function messageIsArchiveProjection(entry) {
  const source = String(entry?.source || "").trim().toLowerCase();
  const provider = String(entry?.provider || "").trim().toLowerCase();
  return (
    ["archive", "history", "local", "browser"].includes(source) ||
    ["archive", "history", "web-local", "local", "browser"].includes(provider)
  );
}

function messageIsProviderProjection(entry) {
  if (messageIsArchiveProjection(entry)) return false;
  const source = String(entry?.source || "").trim().toLowerCase();
  const provider = String(entry?.provider || "").trim().toLowerCase();
  return Boolean(
    [
      "tim",
      "tim-rest",
      "tim_rest",
      "rest",
      "http",
      "sdk",
      "tim_sdk",
      "jd-chat",
      "jd_chat",
      "jd",
    ].includes(source) ||
      [
        "tim",
        "tim-rest",
        "tim_rest",
        "rest",
        "http",
        "sdk",
        "tim_sdk",
        "jd-chat",
        "jd_chat",
        "jd",
      ].includes(provider)
  );
}

function messageComparableText(entry) {
  const kind = String(entry?.kind || "text").trim().toLowerCase();
  if (kind !== "text") return "";
  return String(entry?.text ?? entry?.content ?? entry?.message ?? entry?.recalledText ?? "")
    .replace(/\s+/g, " ")
    .trim();
}

function messageComparableMedia(entry) {
  const media = entry?.media && typeof entry.media === "object" ? entry.media : {};
  return [
    entry?.attachmentId,
    media.attachmentId,
    entry?.assetId,
    media.assetId,
    entry?.flashId,
    media.uuid,
    media.url,
    media.thumbnail,
  ]
    .map((value) => String(value || "").trim())
    .find(Boolean) || "";
}

function messageCompatibilityFingerprint(entry) {
  if (!entry || !messageIsArchiveProjection(entry) && !messageIsProviderProjection(entry)) return "";
  const kind = String(entry?.kind || "text").trim().toLowerCase() || "text";
  const text = messageComparableText(entry);
  const media = messageComparableMedia(entry);
  if (kind === "text" && !text) return "";
  if (kind !== "text" && !media) return "";
  const peer = String(entry?.peer || "").trim();
  const direction = timMessageDirection(entry) || "unknown";
  if (!peer) return "";
  const raw = [peer, direction, kind, text, media].join("\u001f");
  return typeof archiveHash === "function" ? archiveHash(raw) : raw.slice(0, 512);
}

function messageCompatibilityTimestamp(entry) {
  // messageTimestampMs is declared below; function declarations are hoisted.
  // Keep a numeric fallback for isolated contract tests and older cached
  // bundles that may evaluate this helper without the later declaration.
  let value =
    typeof messageTimestampMs === "function"
      ? messageTimestampMs(entry)
      : Number(entry?.timestamp || entry?.time || 0);
  if ((!Number.isFinite(value) || value <= 0) && entry) {
    const parsed = Date.parse(String(entry.timestamp || entry.time || ""));
    if (Number.isFinite(parsed)) value = parsed;
  }
  return Number.isFinite(value) && value > 0 ? value : 0;
}

function messagesShareCompatibilityProjection(left, right) {
  if (!left || !right) return false;
  const leftArchive = messageIsArchiveProjection(left);
  const rightArchive = messageIsArchiveProjection(right);
  if (leftArchive === rightArchive) return false;
  if (!messageIsProviderProjection(left) && !messageIsProviderProjection(right)) return false;
  const leftPeer = String(left.peer || "").trim();
  const rightPeer = String(right.peer || "").trim();
  if (leftPeer && rightPeer && leftPeer !== rightPeer) return false;
  const leftDirection = timMessageDirection(left);
  const rightDirection = timMessageDirection(right);
  if (leftDirection && rightDirection && leftDirection !== rightDirection) return false;
  const leftKind = String(left.kind || "text").trim().toLowerCase();
  const rightKind = String(right.kind || "text").trim().toLowerCase();
  if (leftKind !== rightKind) return false;
  const leftText = messageComparableText(left);
  const rightText = messageComparableText(right);
  if (leftKind === "text" && (!leftText || leftText !== rightText)) return false;
  if (leftKind !== "text") {
    const leftMedia = messageComparableMedia(left);
    const rightMedia = messageComparableMedia(right);
    if (!leftMedia || !rightMedia || leftMedia !== rightMedia) return false;
  }
  const leftTime = messageCompatibilityTimestamp(left);
  const rightTime = messageCompatibilityTimestamp(right);
  if (!leftTime || !rightTime) return false;
  const pendingProjection = [left, right].some((entry) =>
    ["pending", "unconfirmed"].includes(String(entry?.delivery || ""))
  );
  return Math.abs(leftTime - rightTime) <=
    (pendingProjection ? 3000 : MESSAGE_COMPATIBILITY_DEDUPE_WINDOW_MS);
}

function messagesShareSameJdProviderDuplicate(left, right) {
  if (!left || !right) return false;
  if (messageIsArchiveProjection(left) || messageIsArchiveProjection(right)) return false;
  const leftProvider = String(left.provider || left.source || "").trim().toLowerCase();
  const rightProvider = String(right.provider || right.source || "").trim().toLowerCase();
  const jdProviders = new Set(["jd-chat", "jd_chat", "jd"]);
  if (!jdProviders.has(leftProvider) || !jdProviders.has(rightProvider)) return false;
  const leftPeer = String(left.peer || "").trim();
  const rightPeer = String(right.peer || "").trim();
  if (!leftPeer || leftPeer !== rightPeer) return false;
  if (timMessageDirection(left) !== timMessageDirection(right)) return false;
  const leftKind = String(left.kind || "text").trim().toLowerCase() || "text";
  const rightKind = String(right.kind || "text").trim().toLowerCase() || "text";
  if (leftKind !== "text" || rightKind !== "text") return false;
  if (messageComparableText(left) !== messageComparableText(right)) return false;
  const leftTime = messageCompatibilityTimestamp(left);
  const rightTime = messageCompatibilityTimestamp(right);
  if (!leftTime || !rightTime || Math.abs(leftTime - rightTime) > JD_SAME_SOURCE_DEDUPE_WINDOW_MS) {
    return false;
  }
  const leftSequence = conversationSequenceValue(left.sequence || timMessageSequence(left));
  const rightSequence = conversationSequenceValue(right.sequence || timMessageSequence(right));
  // Sequence is decisive: without it two legitimate quick messages with the
  // same text must remain visible.
  return Boolean(leftSequence && rightSequence && Math.abs(leftSequence - rightSequence) <= 1);
}

function messageCompatibilityLookupKeys(entry) {
  const fingerprint = messageCompatibilityFingerprint(entry);
  const timestamp = messageCompatibilityTimestamp(entry);
  if (!fingerprint || !timestamp) return [];
  const bucket = Math.floor(timestamp / MESSAGE_COMPATIBILITY_BUCKET_MS);
  // Include neighbouring buckets because the archive timestamp and the JD
  // provider timestamp are generated by different requests.
  return [-3, -2, -1, 0, 1, 2, 3].map(
    (offset) => `compat|${fingerprint}|${bucket + offset}`
  );
}

function messagesReferToSameMessage(left, right) {
  if (!left || !right) return false;
  const leftPeer = String(left.peer || "");
  const rightPeer = String(right.peer || "");
  if (leftPeer && rightPeer && leftPeer !== rightPeer) return false;
  const leftDirection = timMessageDirection(left);
  const rightDirection = timMessageDirection(right);
  if (leftDirection && rightDirection && leftDirection !== rightDirection) return false;
  const leftCanonicalID = canonicalMessageID(left);
  const rightCanonicalID = canonicalMessageID(right);
  if (leftCanonicalID && rightCanonicalID && leftCanonicalID === rightCanonicalID) return true;
  if (leftCanonicalID && rightCanonicalID) return false;
  const leftIdentity = messageIdentityKey(left);
  if (leftIdentity === messageIdentityKey(right) && !leftIdentity.startsWith("fallback|")) return true;
  const identities = [
    [left.clientMessageId || left.client_message_id, right.clientMessageId || right.client_message_id],
    [left.messageRandom || timMessageRandom(left), right.messageRandom || timMessageRandom(right)],
    [left.msgKey, right.msgKey],
    [left.id, right.id],
    [left.sequence || timMessageSequence(left), right.sequence || timMessageSequence(right)],
    [left.id, right.sequence || timMessageSequence(right)],
    [left.sequence || timMessageSequence(left), right.id],
  ];
  return identities.some(([leftValue, rightValue]) => {
    const first = String(leftValue || "").trim();
    const second = String(rightValue || "").trim();
    return Boolean(first && second && first === second);
  }) ||
    messagesShareSameJdProviderDuplicate(left, right) ||
    messagesShareCompatibilityProjection(left, right);
}

function compareMessageOrder(a, b) {
  const aJdSeq = effectiveJdMessageSequence(a);
  const bJdSeq = effectiveJdMessageSequence(b);
  const aTier = aJdSeq > 0 ? 1 : 0;
  const bTier = bJdSeq > 0 ? 1 : 0;
  if (aTier !== bTier) return aTier - bTier;
  if (aTier && aJdSeq !== bJdSeq) return aJdSeq - bJdSeq;
  const byTime = Number(a?.timestamp || 0) - Number(b?.timestamp || 0);
  if (byTime) return byTime;
  const bySequence = conversationSequenceValue(a?.sequence) - conversationSequenceValue(b?.sequence);
  if (bySequence) return bySequence;
  return String(a?.msgKey || a?.id || "").localeCompare(String(b?.msgKey || b?.id || ""));
}

const JD_UUID_MESSAGE_KEY_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function isJdSequenceAuthoritativeMessage(entry) {
  if (!entry || typeof entry !== "object") return false;
  const provider = String(entry.provider || "").trim().toLowerCase();
  const source = String(entry.source || "").trim().toLowerCase();
  if (provider === "web-local" || source === "web-local") return false;
  if (
    provider === "jd-chat" ||
    provider === "jd_chat" ||
    source === "jd_chat" ||
    source === "jd-chat" ||
    source === "jd_live"
  ) {
    return true;
  }
  const candidates = [entry.canonicalMessageId, entry.msgKey, entry.id];
  return candidates.some((val) => JD_UUID_MESSAGE_KEY_RE.test(String(val || "").trim()));
}

function effectiveJdMessageSequence(entry) {
  if (!entry || typeof entry !== "object") return 0;
  const explicitOrder = Number(entry.orderSequence || 0);
  if (Number.isFinite(explicitOrder) && explicitOrder > 0) return explicitOrder;
  const seq = conversationSequenceValue(entry.sequence || timMessageSequence(entry));
  if (seq > 0 && isJdSequenceAuthoritativeMessage(entry)) return seq;
  const localFloor = Number(entry.localSequenceFloor || 0);
  if (Number.isFinite(localFloor) && localFloor > 0) return localFloor;
  return 0;
}

function nextLocalPeerSequenceFloor(peer) {
  const target = String(peer || "").trim();
  if (!target) return 0;
  let maxJdSeq = 0;
  const list = Array.isArray(S.imMessages) ? S.imMessages : [];
  for (const entry of list) {
    if (!entry || entry.type === "system" || String(entry.peer || "") !== target) continue;
    const seq = effectiveJdMessageSequence(entry);
    if (seq > maxJdSeq) maxJdSeq = Math.floor(seq);
  }
  if (maxJdSeq <= 0 && Array.isArray(S.conversations)) {
    const conv = S.conversations.find((item) => conversationPeer(item) === target);
    if (conv && isJdConversationRevisionItem(conv)) {
      maxJdSeq = Math.max(conversationActivitySequence(conv), conversationPreviewSequence(conv));
    }
  }
  if (maxJdSeq <= 0) return 0;
  S.imLocalSequenceSubcounter = (Number(S.imLocalSequenceSubcounter || 0) % 900000) + 1;
  return maxJdSeq + S.imLocalSequenceSubcounter * 1e-6;
}

function timMessagePeer(message, me = String(S.user?.uid || S.user?.id || "")) {
  const conversationID = String(message?.conversationID || "");
  const conversationPeer = conversationID.replace(/^C2C/, "");
  const from = String(
    message?.from ||
      message?.from_user_id ||
      message?.fromUserId ||
      message?.sender_id ||
      message?.senderId ||
      message?.From_Account ||
      ""
  );
  const to = String(
    message?.to ||
      message?.to_user_id ||
      message?.toUserId ||
      message?.receiver_id ||
      message?.receiverId ||
      message?.To_Account ||
      ""
  );
  const directPeer = String(
    message?.peerID ||
      message?.peer_id ||
      message?.peerId ||
      message?.userID ||
      message?.userId ||
      message?.partnerId ||
      message?.To_Account ||
      ""
  );
  const direction = timMessageDirection(message, me);
  if (direction === "out") return String(to || conversationPeer || directPeer || "");
  if (direction === "in") return String(from || conversationPeer || directPeer || "");
  return String(
    conversationPeer || directPeer || (from && from !== me ? from : "") || (to && to !== me ? to : "") || from || to || ""
  );
}

function timPeerReadState(message, outgoing = false) {
  const explicit = optionalReadState(
    message?.isPeerRead ?? message?.is_peer_read ?? message?.readReceiptInfo?.isPeerRead ?? message?.read_state
  );
  if (explicit !== null) return explicit;
  if (outgoing) {
    const status = String(message?.status || message?.send_status || "").trim().toLowerCase();
    if (status === "read") return true;
    const provider = String(message?.provider || message?.source || "").trim().toLowerCase();
    if ((provider === "jd-chat" || provider === "jd_chat") && ["sent", "delivered", "unread"].includes(status)) {
      return false;
    }
  }
  return null;
}

function timMessageReadTimestamp(message) {
  const receipt = message?.readReceiptInfo ?? message?.read_receipt_info ?? {};
  const raw =
    message?.readTime ??
    message?.read_time ??
    message?.lastReadTime ??
    message?.last_read_time ??
    message?.readAt ??
    message?.read_at ??
    message?.peerReadTime ??
    message?.peer_read_time ??
    receipt?.readTime ??
    receipt?.read_time ??
    receipt?.lastReadTime ??
    receipt?.last_read_time ??
    receipt?.readAt ??
    receipt?.read_at ??
    0;
  if (raw == null || raw === "") return 0;
  const numeric = Number(raw);
  if (Number.isFinite(numeric) && numeric > 0) {
    return String(Math.trunc(numeric)).length === 10 ? numeric * 1000 : numeric;
  }
  const parsed = Date.parse(String(raw));
  return Number.isFinite(parsed) ? parsed : 0;
}

function timMessageRevoked(message) {
  const value =
    message?.isRevoked ??
    message?.is_revoked ??
    message?.revoked ??
    message?.isWithdrawn ??
    message?.is_withdrawn ??
    false;
  if (value === true || value === 1) return true;
  return ["1", "true", "yes", "revoked", "withdrawn"].includes(String(value || "").trim().toLowerCase());
}

function timMessageEntry(message, peer = "", me = String(S.user?.uid || S.user?.id || "")) {
  const target = String(peer || timMessagePeer(message, me));
  const direction = timMessageDirection(message, me);
  const outgoing = direction === "out";
  const status = String(message?.status || message?.send_status || "").toLowerCase();
  const payload = messagePayload(message);
  const cloud = messageCloudCustomData(message, payload);
  const canonicalID = canonicalMessageID(message, payload, cloud);
  const source = String(message?.source || "tim");
  const provider = String(message?.provider || "");
  const canonicalAuthority = Boolean(
    canonicalID &&
      (message?.canonicalAuthority === true ||
        provider.trim().toLowerCase() === "web-local" ||
        source.trim().toLowerCase() === "web-local")
  );
  const rawText = firstMessageValue(
    [payload, message],
    ["text", "Text", "content", "message", "body"],
    ""
  );
  const text = String(rawText || "");
  const kind = normalizeMessageKind(message, payload, text, cloud);
  const customText = kind === "custom" ? customMessageText(payload) : "";
  const revoked = timMessageRevoked(message);
  const displayText = text || customText || (kind === "custom" ? "自定义消息" : "");
  const media = normalizeEntryMedia(kind, payload, message);
  const entry = {
    id: String(
      canonicalID ||
        message?.ID ||
        message?.id ||
        message?.messageID ||
        message?.messageId ||
        message?.message_id ||
        message?.sequence ||
        message?.MsgKey ||
        message?.msg_key ||
        message?.msg_uid ||
        ""
    ),
    canonicalMessageId: canonicalID,
    clientMessageId: String(
      message?.clientMessageId ||
        message?.client_message_id ||
        message?.clientMessageID ||
        message?.client_message_key ||
        ""
    ),
    msgKey: String(
      message?.MsgKey ||
        message?.msg_key ||
        message?.messageKey ||
        message?.message_key ||
        message?.message_id ||
        message?.messageId ||
        ""
    ),
    sequence: timMessageSequence(message),
    messageRandom: timMessageRandom(message),
    text: displayText,
    kind,
    objectName: messageObjectName(message),
    payload,
    cloudCustomData: cloud.raw,
    cloudCustomDataParsed: cloud.parsed,
    quote: messageQuoteFrom(message, payload, cloud),
    media,
    attachmentId: String(media.attachmentId || message?.attachment_id || message?.attachmentId || ""),
    assetId: String(media.assetId || message?.asset_id || message?.assetId || ""),
    flashId: kind === "flash" ? messageFlashID(message, payload, cloud) : "",
    nativeFlashClaimed: Boolean(
      message?.native_flash_claimed ||
        message?.nativeFlashClaimed ||
        message?.flash_claimed ||
        message?.flashClaimed
    ),
    type: outgoing ? "mine" : "",
    direction,
    peer: target,
    timestamp: timMessageTimestamp(message),
    source,
    provider,
    canonicalAuthority,
    rawMessage: ["http", "archive"].includes(String(message?.source || "")) ? null : message,
    recalledText: revoked && kind === "text" ? displayText : "",
    revoked,
    peerRead: timPeerReadState(message, outgoing),
    readAt: timMessageReadTimestamp(message),
    delivery: status.includes("fail") ? "failed" : status.includes("sending") || status.includes("unsend") ? "sending" : "sent",
    progress: numericMessageValue(message?.progress, status.includes("sending") ? 0 : 1),
    compatibility_sync: message?.compatibility_sync ?? message?.compatibilitySync ?? null,
    tim_mirror_status: String(message?.tim_mirror_status || message?.timMirrorStatus || ""),
  };
  hydrateVoiceTranscript(entry, message, payload);
  entry.preview = String(message?.preview || messagePreview(entry));
  return entry;
}

function chatMessageReadState(entry) {
  return optionalReadState(entry.peerRead ?? entry.is_peer_read ?? entry.readState);
}

function chatMessageTimeInfo(value) {
  if (value == null || value === "") return null;
  const raw = String(value).trim();
  let date;
  if (/^\d{10,13}$/.test(raw)) {
    const numeric = Number(raw);
    date = new Date(raw.length === 10 ? numeric * 1000 : numeric);
  } else {
    date = new Date(raw);
    if (Number.isNaN(date.getTime())) date = new Date(raw.replace(/-/g, "/"));
  }
  if (Number.isNaN(date.getTime())) return { label: raw, title: raw, datetime: "" };
  const now = new Date();
  const clock = date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
  const label =
    date.toDateString() === now.toDateString()
      ? clock
      : date.getFullYear() === now.getFullYear()
        ? `${date.toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" })} ${clock}`
        : `${date.toLocaleDateString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit" })} ${clock}`;
  return {
    label,
    clock,
    title: date.toLocaleString("zh-CN", { hour12: false }),
    datetime: date.toISOString(),
    timestamp: date.getTime(),
  };
}

function chatMessageReadTimeInfo(entry, sentTime = null) {
  if (chatMessageReadState(entry) !== true) return null;
  const info = chatMessageTimeInfo(entry?.readAt);
  if (!info || !Number.isFinite(info.timestamp)) return null;
  const sentAt = Number(sentTime?.timestamp || messageTimestampMs(entry) || 0);
  const now = Date.now();
  // 部分历史接口会返回 2000-01-01 一类占位时间。已读时间必须晚于
  // 消息发出时间，且不能明显位于未来；不满足时只保留实心已读圆点。
  if ((sentAt && info.timestamp < sentAt - 60_000) || info.timestamp > now + 5 * 60_000) return null;
  if (sentAt && new Date(sentAt).toDateString() === new Date(info.timestamp).toDateString()) {
    return { ...info, label: info.clock };
  }
  return info;
}

function chatMessageState(entry) {
  if (entry.type !== "mine") return "";
  if (entry.revoked) return "";
  if (entry.delivery === "failed") return { label: "发送失败", className: "is-failed", persistent: true };
  if (entry.delivery === "pending") return { label: "等待确认", className: "is-pending", persistent: true };
  if (entry.delivery === "unconfirmed") return { label: "未确认，请勿重发", className: "is-pending", persistent: true };
  if (entry.delivery === "sending") {
    const progress = Number(entry.progress);
    return {
      label: Number.isFinite(progress) && progress > 0 ? `上传 ${Math.min(100, Math.round(progress * 100))}%` : "发送中",
      className: "is-sending",
      persistent: true,
    };
  }
  const readState = chatMessageReadState(entry);
  if (readState === true) return { label: "已读", className: "is-read", indicator: true };
  if (readState === false) return { label: "未读", className: "is-unread", indicator: true };
  return { label: "已发送", className: "is-sent", indicator: false };
}

function canRetryFailedChatMessage(entry) {
  if (!entry || entry.type !== "mine" || entry.delivery !== "failed" || entry.revoked) return false;
  if (entry.kind === "text") return Boolean(String(entry.text || "").trim());
  if (entry.kind === "face") return Boolean(entry.payload?.data);
  return Boolean(
    ["image", "audio", "video", "file", "flash"].includes(entry.kind) &&
      typeof File !== "undefined" &&
      entry.retryFile instanceof File
  );
}

function canQuoteChatMessage(entry) {
  return Boolean(
    entry &&
      entry.type !== "system" &&
      !entry.revoked &&
      entry.delivery !== "sending" &&
      entry.delivery !== "pending" &&
      entry.delivery !== "unconfirmed" &&
      entry.delivery !== "failed" &&
      String(entry.peer || "") === String(S.activePeer || "") &&
      !isSystemCustomerServicePeer(entry.peer) &&
      canStartPrivateChat(entry.peer) &&
      (String(entry.id || "").trim() || String(entry.messageRandom || timMessageRandom(entry) || "").trim())
  );
}

function chatMessageQuoteHtml(entry) {
  const quote = normalizeMessageQuote(entry?.quote);
  if (!quote || entry?.revoked) return "";
  return `<button type="button" class="chat-message-quote" data-action="jump-to-quoted-message" data-quote-message-id="${esc(
    quote.message_id
  )}" data-quote-message-random="${esc(quote.message_random)}" data-quote-message-sequence="${esc(
    quote.message_sequence
  )}" aria-label="跳转到被引用的消息"><strong>${esc(
    messageQuoteAuthorLabel(quote)
  )}</strong><span>${esc(messageQuoteDisplayText(quote))}</span></button>`;
}

function voiceBubbleWidth(duration) {
  const seconds = Math.max(1, Math.min(60, Math.round(Number(duration) || 1)));
  return Math.round((9.5 + (seconds / 60) * 8.5) * 10) / 10;
}

function chatVoiceTranscriptHtml(entry) {
  const text = String(entry?.voiceText || "").trim();
  const status = Number(entry?.voiceTextStatus || 0);
  if (status === 2) {
    return '<div class="chat-voice-transcript is-loading" role="status">正在转换为文字，请稍候</div>';
  }
  if (!text || status === 1) return "";
  return `<div class="chat-voice-transcript"><span>${esc(text)}</span></div>`;
}

function chatImageDimensionAttributes(media) {
  const width = Math.min(100000, Math.max(0, Math.round(Number(media?.width || 0))));
  const height = Math.min(100000, Math.max(0, Math.round(Number(media?.height || 0))));
  return width && height ? ` width="${width}" height="${height}"` : "";
}

function nativeMediaAttachmentId(entry) {
  return String(entry?.attachmentId || entry?.media?.attachmentId || "").trim();
}

function nativeMediaLoadButton(entry, label, kind = entry?.kind || "file") {
  const attachmentId = nativeMediaAttachmentId(entry);
  if (!attachmentId) return "";
  return `<button type="button" class="chat-file" data-action="open-native-media" data-message-id="${esc(
    entry.id
  )}" data-attachment-id="${esc(attachmentId)}" data-media-kind="${esc(kind)}"><strong>${esc(
    label
  )}</strong><span>点击安全加载</span></button>`;
}

function chatMessageBodyHtml(entry) {
  if (entry.revoked) {
    if (canEditRevokedMessage(entry)) {
      return `<button type="button" class="chat-revoked-edit" data-action="edit-revoked-message" data-message-id="${esc(
        entry.id
      )}" title="将撤回的文字放回输入框"><span>你撤回了一条消息</span><strong>重新编辑</strong></button>`;
    }
    return `<span class="chat-message-text chat-message-revoked">${
      entry.type === "mine" ? "你撤回了一条消息" : "对方撤回了一条消息"
    }</span>`;
  }
  const media = entry.media || {};
  if (entry.kind === "image") {
    const url = media.url || media.thumbnail;
    const thumbnail = media.thumbnail || media.url;
    if (!url) return nativeMediaLoadButton(entry, "图片", "image") || `<span class="chat-message-text">图片暂不可用</span>`;
    return `<button type="button" class="chat-image-button" data-action="open-chat-media" data-media-kind="image" data-url="${esc(
      url
    )}" data-native-attachment-id="${esc(nativeMediaAttachmentId(entry))}" data-message-id="${esc(
      entry.id
    )}" aria-label="查看原图"><img src="${esc(thumbnail)}"${chatImageDimensionAttributes(
      media
    )} alt="聊天图片" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-media data-media-source="${esc(
      thumbnail
    )}" /><span class="chat-media-fallback" data-media-fallback hidden>图片加载失败，点击重试</span></button>`;
  }
  if (entry.kind === "audio") {
    const played = entry.type === "mine" || isAudioPlayed(entry.id);
    if (!media.url) {
      return `${nativeMediaLoadButton(
        entry,
        `语音消息 · ${Math.max(1, Math.round(Number(media.duration) || 1))} 秒`,
        "audio"
      ) || `<span class="chat-message-text">语音暂不可用</span>`}${chatVoiceTranscriptHtml(entry)}`;
    }
    const duration = Math.max(1, Math.round(Number(media.duration) || 1));
    const sourceNeedsRefresh = isUnauthenticatedTencentRichMediaUrl(media.url);
    return `<div class="chat-audio${played ? " is-played" : ""}" data-playback-wrap style="--chat-audio-width:${voiceBubbleWidth(
      duration
    )}rem"><button type="button" class="chat-audio-button" data-action="toggle-chat-audio" aria-label="播放语音，${esc(
      duration
    )} 秒" aria-pressed="false"><span class="chat-audio-status" data-audio-status>播放语音</span><span class="chat-audio-duration" data-audio-duration>${esc(
      duration
    )} 秒</span>${played ? "" : '<span class="chat-audio-unplayed">未听</span>'}<span class="chat-audio-progress" aria-hidden="true"><span data-audio-progress></span></span></button><audio preload="metadata" data-audio-message-id="${esc(
      entry.id
    )}" data-audio-message-random="${esc(
      entry.messageRandom || timMessageRandom(entry)
    )}" data-audio-message-sequence="${esc(
      entry.sequence || timMessageSequence(entry)
    )}" data-audio-message-time="${esc(entry.timestamp)}" data-audio-peer="${esc(entry.peer)}" data-audio-source-needs-refresh="${sourceNeedsRefresh ? "1" : "0"}" data-media-playback data-media-source="${esc(
      media.url
    )}" data-native-attachment-id="${esc(nativeMediaAttachmentId(entry))}"${sourceNeedsRefresh ? "" : ` src="${esc(media.url)}"`}></audio><div class="chat-playback-fallback" data-playback-fallback hidden><span>语音加载失败</span><button type="button" data-action="retry-chat-playback">重试</button></div>${chatVoiceTranscriptHtml(
      entry
    )}</div>`;
  }
  if (entry.kind === "video") {
    if (!media.url) return nativeMediaLoadButton(entry, "视频", "video") || `<span class="chat-message-text">视频暂不可用</span>`;
    return `<div class="chat-video" data-playback-wrap><video controls preload="metadata" playsinline data-media-playback data-media-source="${esc(
      media.url
    )}" data-native-attachment-id="${esc(nativeMediaAttachmentId(entry))}" data-message-id="${esc(entry.id)}" ${
      media.poster ? `poster="${esc(media.poster)}"` : ""
    } src="${esc(media.url)}"></video>${media.duration ? `<span>${esc(formatMediaDuration(media.duration))}</span>` : ""}<div class="chat-playback-fallback" data-playback-fallback hidden><span>视频加载失败</span><button type="button" data-action="retry-chat-playback">重试</button></div></div>`;
  }
  if (entry.kind === "file") {
    const body = `<strong>${esc(media.name || "文件")}</strong><span>${esc(formatFileSize(media.size))}${media.url ? " · 下载或打开" : " · 暂不可下载"}</span>`;
    if (nativeMediaAttachmentId(entry)) {
      return `<button type="button" class="chat-file" data-action="open-native-media" data-message-id="${esc(
        entry.id
      )}" data-attachment-id="${esc(nativeMediaAttachmentId(entry))}" data-media-kind="file">${body}</button>`;
    }
    return media.url
      ? `<a class="chat-file" href="${esc(media.url)}" target="_blank" rel="noopener noreferrer" download="${esc(media.name || "")}">${body}</a>`
      : `<span class="chat-file is-disabled">${body}</span>`;
  }
  if (entry.kind === "face") {
    if (media.url) {
      return `<button type="button" class="chat-face-button" data-action="open-chat-media" data-media-kind="image" data-url="${esc(
        media.url
      )}" aria-label="查看表情包"><img src="${esc(media.url)}" alt="表情包" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-media data-media-source="${esc(
        media.url
      )}" /><span class="chat-media-fallback" data-media-fallback hidden>图片加载失败，点击重试</span></button>`;
    }
    return `<span class="chat-message-text">${esc(media.data || "[表情包]")}</span>`;
  }
  if (entry.kind === "flash") {
    const nativeFlash = Boolean(
      nativeMediaAttachmentId(entry) &&
        [entry.source, entry.provider].some((value) => String(value || "").toLowerCase() === "web-local")
    );
    const canView = Boolean(entry.flashId && (!nativeFlash || entry.type !== "mine") && !entry.nativeFlashClaimed);
    return `<div class="chat-flash"><strong>5 秒闪图</strong><span>${
      canView ? "按住下方按钮查看，松手立即隐藏" : entry.type === "mine" ? "闪图已发送" : "闪图凭证不可用"
    }</span><button type="button" class="chat-flash-button" data-action="flash-hold" data-flash-id="${esc(
      entry.flashId
    )}" ${canView ? "" : "disabled"}>${canView ? "按住查看" : "不可查看"}</button></div>`;
  }
  if (entry.kind === "location") {
    const detail = [media.description, media.latitude && media.longitude ? `${media.latitude}, ${media.longitude}` : ""]
      .filter(Boolean)
      .join(" · ");
    return `<span class="chat-message-text">${esc(detail || "位置消息")}</span>`;
  }
  if (entry.kind === "relay") {
    return `<span class="chat-message-text">${messageTextHtml(entry.text || "合并聊天记录")}</span>`;
  }
  return `<span class="chat-message-text">${messageTextHtml(entry.text || "[暂不支持的消息]")}</span>`;
}

function chatMessageContentHtml(entry) {
  return `${chatMessageQuoteHtml(entry)}${chatMessageBodyHtml(entry)}`;
}

function peerChatMessageEntries(peer = S.activePeer) {
  const target = String(peer || "");
  if (!target) return [];
  return S.imMessages
    .filter(
      (entry) => entry.type !== "system" && String(entry.peer || "") === target
    )
    .sort(compareMessageOrder);
}

function chatMessageRenderLimit(peer = S.activePeer) {
  const target = String(peer || "");
  const configured = Number(S.imMessageRenderLimits.get(target) || 0);
  return Math.max(
    CHAT_MESSAGE_RENDER_WINDOW,
    Math.min(2000, Number.isFinite(configured) ? configured : 0)
  );
}

function expandChatMessageRenderLimit(peer, count = CHAT_MESSAGE_RENDER_PAGE) {
  const target = String(peer || "");
  if (!target) return CHAT_MESSAGE_RENDER_WINDOW;
  const current = chatMessageRenderLimit(target);
  const next = Math.min(2000, current + Math.max(0, Number(count) || 0));
  S.imMessageRenderLimits.set(target, next);
  return next;
}

function hiddenChatMessageCount(peer = S.activePeer) {
  const entries = peerChatMessageEntries(peer);
  return Math.max(0, entries.length - chatMessageRenderLimit(peer));
}

function ensureChatMessageRenderWindowIncludes(entry) {
  const peer = String(entry?.peer || S.activePeer || "");
  if (!peer) return false;
  const entries = peerChatMessageEntries(peer);
  const index = entries.findIndex((candidate) =>
    messagesReferToSameMessage(candidate, entry)
  );
  if (index < 0) return false;
  const required = entries.length - index;
  if (required <= chatMessageRenderLimit(peer)) return false;
  S.imMessageRenderLimits.set(peer, Math.min(2000, required));
  return true;
}

function chatHistoryStatusHtml(hiddenCount = hiddenChatMessageCount()) {
  const peer = String(S.activePeer || "");
  if (!peer) return "";
  if (S.imMessageOlderLoadingPeers.has(peer)) {
    return '<div class="chat-history-status is-loading" role="status">正在加载更早消息…</div>';
  }
  if (hiddenCount > 0) {
    return `<div class="chat-history-status" data-chat-window-hidden="${hiddenCount}">继续向上滚动查看更早消息</div>`;
  }
  if (S.imMessageHistoryExhaustedPeers.has(peer)) {
    return '<div class="chat-history-status">没有更早的消息</div>';
  }
  return "";
}

function chatMessageRowHtml(entry) {
  const state = chatMessageState(entry);
  const mineClass = entry.type === "mine" ? " mine" : "";
  const revokeAction = revokeActionInfo(entry);
  const canRetry = canRetryFailedChatMessage(entry);
  const canEditRevoked = canEditRevokedMessage(entry);
  const canQuote = canQuoteChatMessage(entry);
  const voiceTranscriptAction = voiceTranscriptActionInfo(entry);
  const sentTime = chatMessageTimeInfo(entry.timestamp);
  const readTime = chatMessageReadTimeInfo(entry, sentTime);
  const stateIndicator =
    state?.indicator
      ? `<span class="chat-read-indicator ${esc(state.className)}" role="img" aria-label="消息${esc(
          state.label
        )}" title="${esc(state.label)}"></span>`
      : "";
  const contextualActionsHtml = `${
    voiceTranscriptAction
      ? `<button type="button" class="chat-message-action voice-text" data-action="voice-to-text" data-message-id="${esc(
          entry.id
        )}" data-message-random="${esc(
          entry.messageRandom || timMessageRandom(entry)
        )}" aria-label="${esc(voiceTranscriptAction.title)}" title="${esc(voiceTranscriptAction.title)}" ${
          voiceTranscriptAction.disabled ? "disabled" : ""
        }>${esc(voiceTranscriptAction.label)}</button>`
      : ""
  }${
    canQuote
      ? `<button type="button" class="chat-message-action quote" data-action="quote-chat-message" data-message-id="${esc(
          entry.id
        )}" data-message-random="${esc(
          entry.messageRandom || timMessageRandom(entry)
        )}" aria-label="引用消息" title="引用这条消息">引用</button>`
      : ""
  }${
    revokeAction
      ? `<button type="button" class="chat-message-action${
          revokeAction.outsideDefaultWindow ? " is-outside-default-window" : ""
        }" data-action="revoke-chat-message" data-message-id="${esc(entry.id)}" aria-label="${esc(
          revokeAction.title
        )}" title="${esc(revokeAction.title)}">${esc(revokeAction.label)}</button>`
      : ""
  }`;
  const retryReasonText =
    entry.delivery === "failed" && entry.retryError
      ? localizedSystemText(entry.retryError, "")
      : "";
  const showRetryReason = Boolean(
    retryReasonText && !["发送失败", "消息发送失败", "媒体发送失败"].includes(retryReasonText)
  );
  const showStateText = Boolean(state && !(state.className === "is-read" && readTime));
  const metaHtml = `${
    sentTime
      ? `<time class="chat-message-time"${sentTime.datetime ? ` datetime="${esc(sentTime.datetime)}"` : ""} title="${esc(
          `消息发出时间：${sentTime.title}`
        )}">${esc(sentTime.label)}</time>`
      : ""
  }${
    readTime
      ? `<time class="chat-message-time is-read-time"${readTime.datetime ? ` datetime="${esc(readTime.datetime)}"` : ""} title="${esc(
          `消息已读时间：${readTime.title}`
        )}">已读 ${esc(readTime.label)}</time>`
      : ""
  }${showStateText ? `<span class="chat-message-state ${esc(state.className)}"${retryReasonText ? ` title="${esc(retryReasonText)}"` : ""}>${esc(state.label)}</span>` : ""}${
    showRetryReason ? `<span class="chat-retry-reason" title="${esc(retryReasonText)}">${esc(retryReasonText)}</span>` : ""
  }${
    canRetry
      ? `<button type="button" class="chat-message-action retry" data-action="retry-chat-message" data-message-id="${esc(
          entry.id
        )}" aria-label="重试发送" title="重新发送这条消息">重试</button>`
      : ""
  }${
    contextualActionsHtml
      ? `<span class="chat-message-actions contextual" role="group" aria-label="消息操作">${contextualActionsHtml}</span>`
      : ""
  }`;
  const hasContextActions = Boolean(contextualActionsHtml);
  return `<div class="chat-message-row${mineClass}${hasContextActions ? " has-context-actions" : ""}" data-message-id="${esc(
    entry.id
  )}" data-message-random="${esc(
    entry.messageRandom || timMessageRandom(entry)
  )}" data-message-sequence="${esc(entry.sequence || timMessageSequence(entry))}" data-message-order-seq="${esc(
    effectiveJdMessageSequence(entry) || ""
  )}" data-message-timestamp="${esc(
    entry.timestamp
  )}" data-message-key="${esc(entry.msgKey || "")}" data-message-identity="${esc(
    messageIdentityKey(entry)
  )}"><div class="chat-message-main${mineClass}">${stateIndicator}<div class="chat-line${mineClass}${
    entry.revoked ? ` is-revoked${canEditRevoked ? " can-edit" : ""}` : ""
  } chat-kind-${esc(entry.kind || "text")}" data-message-id="${esc(entry.id)}" data-chat-message-bubble${
    hasContextActions ? ' tabindex="0" aria-label="显示消息操作" aria-expanded="false"' : ""
  }>${chatMessageContentHtml(entry)}${
    entry.delivery === "sending" && entry.kind !== "text"
      ? `<progress class="chat-upload-track" max="100" value="${Math.min(
          100,
          Math.max(2, Math.round(Number(entry.progress || 0) * 100))
        )}" aria-label="上传进度"></progress>`
      : ""
  }</div></div>${metaHtml ? `<div class="chat-message-meta">${metaHtml}</div>` : ""}</div>`;
}

function chatLogHtml() {
  const activePeer = String(S.activePeer || "");
  const allEntries = peerChatMessageEntries(activePeer);
  if (
    allEntries.length &&
    S.activePeer &&
    S.imMessageLoadingPeers.has(S.activePeer) &&
    !S.imMessageLoadedPeers.has(S.activePeer) &&
    allEntries.every((entry) => entry.revoked)
  ) {
    return `<div class="chat-line system is-loading" role="status">正在加载聊天记录…</div>`;
  }
  if (!allEntries.length) {
    if (S.activePeer && S.imMessageLoadingPeers.has(S.activePeer)) {
      return `<div class="chat-line system is-loading" role="status">正在加载聊天记录…</div>`;
    }
    if (S.imMessageUnavailablePeers.has(activePeer)) {
      return `<div class="chat-line system"><span>聊天记录暂时无法加载</span><button type="button" class="btn secondary small" data-action="retry-chat-history">重新加载</button></div>`;
    }
    if (S.activePeer && S.imMessageLoadedPeers.has(S.activePeer)) {
      return `<div class="chat-line system">暂无历史消息</div>`;
    }
    return `<div class="chat-line system">还没有消息，礼貌地打个招呼吧</div>`;
  }
  const renderLimit = chatMessageRenderLimit(activePeer);
  const hiddenCount = Math.max(0, allEntries.length - renderLimit);
  const visibleEntries = hiddenCount ? allEntries.slice(hiddenCount) : allEntries;
  return `${chatHistoryStatusHtml(hiddenCount)}${visibleEntries.map(chatMessageRowHtml).join("")}`;
}

/* APK 162 parity: export the currently loaded conversation as CSV. */
async function exportActiveChatRecord() {
  const peer = String(S.activePeer || "").trim();
  const generation = S.sessionGeneration;
  if (!peer) throw new Error("请先选择聊天");
  // Prefer the APK 162 server export so records beyond the rendered window
  // are included; retain the local exporter as an offline/provider fallback.
  const exportController = new AbortController();
  const exportTimeout = setTimeout(() => exportController.abort(), 15000);
  try {
    const response = await fetch("/api/im/export", {
      method: "POST",
      credentials: "include",
      headers: { Accept: "text/csv, application/json", "Content-Type": "application/json" },
      body: JSON.stringify({ peer }),
      signal: exportController.signal,
    });
    if (!isCurrentAuthenticatedSession(generation)) throw new DOMException("Aborted", "AbortError");
    if (response.status === 401 || response.status === 403) {
      const denied = new Error("当前无权导出聊天记录");
      denied.permission = true;
      throw denied;
    }
    const contentType = String(response.headers.get("content-type") || "").toLowerCase();
    if (response.ok && contentType.includes("text/csv")) {
      const blob = await response.blob();
      if (!isCurrentAuthenticatedSession(generation)) throw new DOMException("Aborted", "AbortError");
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `chat_export_${peer.replace(/[^a-zA-Z0-9._-]/g, "_")}_${Date.now()}.csv`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 0);
      toast("已导出聊天记录（最多100条）");
      return;
    }
  } catch (error) {
    // Fall through to the locally cached transcript below.
    if (error?.permission || !isCurrentAuthenticatedSession(generation)) throw error;
  } finally {
    clearTimeout(exportTimeout);
  }
  const entries = peerChatMessageEntries(peer);
  if (!entries.length) throw new Error("当前聊天没有可导出的消息");
  const csvCell = (value) => {
    // Quotes protect CSV structure, not spreadsheet formula evaluation.
    // These columns are text even when a nickname/message starts like a formula.
    const raw = String(value ?? "");
    const safe = /^[\s\uFEFF]*[=+\-@]/u.test(raw) || /^[\t\r\n]/.test(raw) ? `'${raw}` : raw;
    const text = safe.replace(/\r\n|\r|\n/g, "\\n");
    return `"${text.replace(/"/g, '""')}"`;
  };
  const rows = [
    ["时间", "发送者", "消息类型", "内容"],
    ...entries.map((entry) => [
      chatMessageTimeInfo(entry.timestamp || entry.sentTime)?.datetime || "",
      entry.sender_name || entry.senderName || entry.sender_uid || entry.senderUid ||
        (entry.type === "mine" ? String(S.user?.uid || S.user?.id || "我") : peer),
      entry.kind || entry.type || "text",
      entry.text || entry.content || entry.message || "",
    ]),
  ];
  const csv = "\ufeff" + rows.map((row) => row.map(csvCell).join(",")).join("\r\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `chat-${peer}-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
  toast(`已导出 ${entries.length} 条聊天记录`);
}

function chatMediaNodeIdentity(image) {
  if (!image) return "";
  const row = image.closest?.(".chat-message-row");
  const messageIdentity =
    row?.dataset.messageRandom || row?.dataset.messageSequence || row?.dataset.messageId || "";
  const source = String(image.dataset.mediaSource || "").trim();
  return messageIdentity && source ? `${messageIdentity}\u001f${source}` : "";
}

function captureReusableChatMedia(root) {
  if (!root) return [];
  return [...root.querySelectorAll("img[data-media-source]")].map((image) => {
    const fallback = image.parentElement?.querySelector("[data-media-fallback]");
    return {
      image,
      identity: chatMediaNodeIdentity(image),
      source: String(image.dataset.mediaSource || "").trim(),
      fallbackHidden: fallback ? fallback.hidden : true,
      fallbackText: String(fallback?.textContent || ""),
    };
  });
}

function restoreReusableChatMedia(root, captured) {
  if (!root || !captured?.length) return;
  const used = new Set();
  const byIdentity = new Map();
  const bySource = new Map();
  captured.forEach((item) => {
    const sourceKey = `${item.source}\u001f${item.image.getAttribute("src") || ""}`;
    if (!bySource.has(sourceKey)) bySource.set(sourceKey, []);
    bySource.get(sourceKey).push(item);
    if (item.identity) {
      const identityKey = `${item.identity}\u001e${sourceKey}`;
      if (!byIdentity.has(identityKey)) byIdentity.set(identityKey, []);
      byIdentity.get(identityKey).push(item);
    }
  });
  const takeAvailable = (pool, key) => {
    const queue = pool.get(key) || [];
    while (queue.length && used.has(queue[0])) queue.shift();
    return queue.shift() || null;
  };
  root.querySelectorAll("img[data-media-source]").forEach((nextImage) => {
    const source = String(nextImage.dataset.mediaSource || "").trim();
    const identity = chatMediaNodeIdentity(nextImage);
    const sourceKey = `${source}\u001f${nextImage.getAttribute("src") || ""}`;
    const reusable =
      (identity ? takeAvailable(byIdentity, `${identity}\u001e${sourceKey}`) : null) ||
      takeAvailable(bySource, sourceKey);
    if (!reusable) return;
    used.add(reusable);
    const previousImage = reusable.image;
    for (const attribute of ["width", "height", "style"]) {
      if (nextImage.hasAttribute(attribute)) previousImage.setAttribute(attribute, nextImage.getAttribute(attribute));
      else previousImage.removeAttribute(attribute);
    }
    previousImage.alt = nextImage.alt;
    previousImage.className = nextImage.className;
    previousImage.loading = nextImage.loading;
    previousImage.decoding = nextImage.decoding;
    previousImage.referrerPolicy = nextImage.referrerPolicy;
    const fallback = nextImage.parentElement?.querySelector("[data-media-fallback]");
    if (fallback) {
      fallback.hidden = reusable.fallbackHidden;
      if (reusable.fallbackText) fallback.textContent = reusable.fallbackText;
    }
    nextImage.replaceWith(previousImage);
  });
}

function chatMessageNodeAliases(entry) {
  const aliases = new Set();
  const identity = String(entry?.identity || (entry ? messageIdentityKey(entry) : "")).trim();
  const id = String(entry?.id || "").trim();
  const messageRandom = String(entry?.messageRandom || timMessageRandom(entry) || "").trim();
  const sequence = String(entry?.sequence || timMessageSequence(entry) || "").trim();
  const messageKey = String(entry?.msgKey || "").trim();
  if (identity) aliases.add(`identity|${identity}`);
  if (messageRandom) aliases.add(`random|${messageRandom}`);
  if (messageKey) aliases.add(`message-key|${messageKey}`);
  if (id) aliases.add(`id-sequence|${id}`);
  if (sequence) aliases.add(`id-sequence|${sequence}`);
  return [...aliases];
}

function chatMessageRowAliases(row) {
  if (!row) return [];
  return chatMessageNodeAliases({
    id: row.dataset.messageId,
    messageRandom: row.dataset.messageRandom,
    sequence: row.dataset.messageSequence,
    msgKey: row.dataset.messageKey,
    identity: row.dataset.messageIdentity,
  });
}

function registerChatMessageNode(log, row) {
  if (!log || !row) return;
  let index = CHAT_LOG_MESSAGE_NODES.get(log);
  if (!index) {
    index = new Map();
    CHAT_LOG_MESSAGE_NODES.set(log, index);
  }
  const aliases = chatMessageRowAliases(row);
  CHAT_LOG_NODE_ALIASES.set(row, aliases);
  aliases.forEach((alias) => index.set(alias, row));
}

function unregisterChatMessageNode(log, row) {
  const index = log && CHAT_LOG_MESSAGE_NODES.get(log);
  if (!index || !row) return;
  (CHAT_LOG_NODE_ALIASES.get(row) || []).forEach((alias) => {
    if (index.get(alias) === row) index.delete(alias);
  });
  CHAT_LOG_NODE_ALIASES.delete(row);
}

function rebuildChatMessageNodeIndex(log) {
  if (!log) return;
  CHAT_LOG_MESSAGE_NODES.set(log, new Map());
  const rows = log.querySelectorAll(".chat-message-row");
  rows.forEach((row) => registerChatMessageNode(log, row));
  CHAT_LOG_MESSAGE_COUNTS.set(log, rows.length);
}

function findRenderedChatMessageNode(log, entry) {
  const index = log && CHAT_LOG_MESSAGE_NODES.get(log);
  if (!index) return null;
  for (const alias of chatMessageNodeAliases(entry)) {
    const row = index.get(alias);
    if (row?.isConnected) return row;
  }
  return null;
}

function createChatMessageNode(entry) {
  const template = document.createElement("template");
  template.innerHTML = chatMessageRowHtml(entry);
  return template.content.firstElementChild;
}

function renderedChatMessageOrderEntry(row) {
  return {
    id: row?.dataset.messageId || "",
    msgKey: row?.dataset.messageKey || "",
    sequence: row?.dataset.messageSequence || "",
    orderSequence: Number(row?.dataset.messageOrderSeq || 0),
    timestamp: Number(row?.dataset.messageTimestamp || 0),
  };
}

function adjacentRenderedChatMessageRow(row, property) {
  let candidate = row?.[property] || null;
  while (candidate && !candidate.classList?.contains("chat-message-row")) {
    candidate = candidate[property] || null;
  }
  return candidate;
}

function lastRenderedChatMessageRow(log) {
  let candidate = log?.lastElementChild || null;
  while (candidate && !candidate.classList?.contains("chat-message-row")) {
    candidate = candidate.previousElementSibling;
  }
  return candidate;
}

function firstRenderedChatMessageRow(log) {
  let candidate = log?.firstElementChild || null;
  while (candidate && !candidate.classList?.contains("chat-message-row")) {
    candidate = candidate.nextElementSibling;
  }
  return candidate;
}

function syncChatHistoryStatusNode(log) {
  if (!log) return;
  log.querySelector(".chat-history-status")?.remove();
  const statusHtml = chatHistoryStatusHtml();
  if (statusHtml) log.insertAdjacentHTML("afterbegin", statusHtml);
}

function enforceChatMessageRenderWindow(log, peer = S.activePeer) {
  if (!log) return false;
  const limit = chatMessageRenderLimit(peer);
  let count = Number(CHAT_LOG_MESSAGE_COUNTS.get(log) || 0);
  let changed = false;
  while (count > limit) {
    const row = firstRenderedChatMessageRow(log);
    if (!row) break;
    unregisterChatMessageNode(log, row);
    row.remove();
    count -= 1;
    changed = true;
  }
  CHAT_LOG_MESSAGE_COUNTS.set(log, count);
  if (changed) syncChatHistoryStatusNode(log);
  return changed;
}

function chatMessageFitsRenderedOrder(entry, row) {
  if (!row) return true;
  const previousRow = adjacentRenderedChatMessageRow(row, "previousElementSibling");
  if (previousRow && compareMessageOrder(entry, renderedChatMessageOrderEntry(previousRow)) < 0) {
    return false;
  }
  const nextRow = adjacentRenderedChatMessageRow(row, "nextElementSibling");
  return !nextRow || compareMessageOrder(entry, renderedChatMessageOrderEntry(nextRow)) <= 0;
}

function renderChatMessageIncrementally(log, entry, previousEntry = null) {
  if (
    !log ||
    !entry ||
    entry.type === "system" ||
    String(entry.peer || "") !== String(S.activePeer || "")
  ) {
    return false;
  }
  if (
    entry.revoked &&
    S.imMessageLoadingPeers.has(String(entry.peer || "")) &&
    !S.imMessageLoadedPeers.has(String(entry.peer || ""))
  ) {
    return false;
  }
  if (!CHAT_LOG_MESSAGE_NODES.has(log)) rebuildChatMessageNodeIndex(log);
  const entryRow = findRenderedChatMessageNode(log, entry);
  const previousEntryRow = previousEntry
    ? findRenderedChatMessageNode(log, previousEntry)
    : null;
  // A send acknowledgement can change the optimistic local identity while a
  // realtime echo has already rendered the authoritative identity. Let the
  // caller fall back to a full render so the two DOM rows collapse to the one
  // merged state entry instead of leaving the local "sending" row behind.
  if (entryRow && previousEntryRow && entryRow !== previousEntryRow) return false;
  const previousRow = entryRow || previousEntryRow;
  if (previousRow && !chatMessageFitsRenderedOrder(entry, previousRow)) return false;
  const nextRow = createChatMessageNode(entry);
  if (!nextRow) return false;
  if (previousRow) {
    const reusableMedia = captureReusableChatMedia(previousRow);
    unregisterChatMessageNode(log, previousRow);
    previousRow.replaceWith(nextRow);
    restoreReusableChatMedia(nextRow, reusableMedia);
    registerChatMessageNode(log, nextRow);
    return true;
  }

  const lastRow = lastRenderedChatMessageRow(log);
  if (lastRow && compareMessageOrder(entry, renderedChatMessageOrderEntry(lastRow)) < 0) {
    return false;
  }
  [...log.children].forEach((child) => {
    if (child.classList.contains("chat-line") && child.classList.contains("system")) child.remove();
  });
  log.append(nextRow);
  registerChatMessageNode(log, nextRow);
  CHAT_LOG_MESSAGE_COUNTS.set(
    log,
    Number(CHAT_LOG_MESSAGE_COUNTS.get(log) || 0) + 1
  );
  enforceChatMessageRenderWindow(log, entry.peer);
  return true;
}

function renderChatLog(log, html = chatLogHtml(), captured = captureReusableChatMedia(log)) {
  if (!log) return;
  log.innerHTML = html;
  restoreReusableChatMedia(log, captured);
  rebuildChatMessageNodeIndex(log);
}

function cancelChatLogScheduledScroll(log) {
  if (!log) return;
  (CHAT_LOG_SCROLL_FRAMES.get(log) || []).forEach((frame) =>
    cancelAnimationFrame(frame)
  );
  (CHAT_LOG_SCROLL_TIMERS.get(log) || []).forEach((timer) =>
    clearTimeout(timer)
  );
  const maintenanceFrame = CHAT_LOG_MAINTENANCE_FRAMES.get(log);
  if (maintenanceFrame !== undefined) cancelAnimationFrame(maintenanceFrame);
  CHAT_LOG_SCROLL_FRAMES.delete(log);
  CHAT_LOG_SCROLL_TIMERS.delete(log);
  CHAT_LOG_MAINTENANCE_FRAMES.delete(log);
}

function cancelChatLogAutoScroll(log = $("im-log"), { preserveUserIntent = false } = {}) {
  if (!log) return false;
  cancelChatLogScheduledScroll(log);
  const generation = Number(CHAT_LOG_AUTO_SCROLL_GENERATIONS.get(log) || 0) + 1;
  CHAT_LOG_AUTO_SCROLL_GENERATIONS.set(log, generation);
  CHAT_LOG_BOTTOM_FOLLOW.set(log, false);
  if (!preserveUserIntent) CHAT_LOG_USER_SCROLL_INTENT_UNTIL.delete(log);
  return true;
}

function syncChatJumpLatestUi(log = $("im-log")) {
  const button = document.querySelector("[data-chat-jump-latest]");
  if (!button) return;
  const peer = String(S.activePeer || "");
  if (!peer || !log || chatLogIsNearBottom(log, 120)) {
    if (peer) S.pendingChatScrollUnread.delete(peer);
    button.hidden = true;
    button.classList.remove("has-unread");
    return;
  }
  const unread = Math.max(0, Number(S.pendingChatScrollUnread.get(peer) || 0));
  button.hidden = false;
  button.classList.toggle("has-unread", unread > 0);
  button.textContent =
    unread > 0 ? `有 ${unread > 99 ? "99+" : unread} 条新消息 · 查看最新` : "回到底部";
}

function scrollChatLogToBottom(log = $("im-log")) {
  if (!log) return;
  cancelChatLogScheduledScroll(log);
  const peer = String(S.activePeer || "");
  if (peer) S.pendingChatScrollUnread.delete(peer);
  const generation = Number(CHAT_LOG_AUTO_SCROLL_GENERATIONS.get(log) || 0) + 1;
  CHAT_LOG_AUTO_SCROLL_GENERATIONS.set(log, generation);
  CHAT_LOG_BOTTOM_FOLLOW.set(log, true);
  const scroll = () => {
    if (
      !log.isConnected ||
      CHAT_LOG_AUTO_SCROLL_GENERATIONS.get(log) !== generation
    ) {
      return false;
    }
    log.scrollTop = log.scrollHeight;
    CHAT_LOG_LAST_SCROLL_TOP.set(log, Number(log.scrollTop || 0));
    syncChatJumpLatestUi(log);
    return true;
  };
  scroll();
  const frames = [];
  const firstFrame = requestAnimationFrame(() => {
    if (!scroll()) return;
    const secondFrame = requestAnimationFrame(scroll);
    frames.push(secondFrame);
  });
  frames.push(firstFrame);
  CHAT_LOG_SCROLL_FRAMES.set(log, frames);
  const timers = [];
  CHAT_LOG_BOTTOM_SETTLE_DELAYS_MS.forEach((delay) => {
    timers.push(setTimeout(scroll, delay));
  });
  CHAT_LOG_SCROLL_TIMERS.set(log, timers);
}

function chatLogIsNearBottom(log = $("im-log"), threshold = 96) {
  if (!log) return true;
  return log.scrollHeight - log.scrollTop - log.clientHeight <= threshold;
}

function chatLogShouldFollowBottom(log = $("im-log")) {
  if (!log) return false;
  const tracked = CHAT_LOG_BOTTOM_FOLLOW.get(log);
  return tracked === undefined ? chatLogIsNearBottom(log) : tracked;
}

function noteChatLogUserScrollIntent(log = $("im-log"), duration = 1200) {
  if (!log) return false;
  CHAT_LOG_USER_SCROLL_INTENT_UNTIL.set(log, Date.now() + Math.max(0, Number(duration) || 0));
  return true;
}

function chatLogHasRecentUserScrollIntent(log = $("im-log")) {
  return Boolean(log && Number(CHAT_LOG_USER_SCROLL_INTENT_UNTIL.get(log) || 0) >= Date.now());
}

function scheduleChatLogBottomMaintenance(node = $("im-log")) {
  const log = node?.id === "im-log" ? node : node?.closest?.("#im-log");
  if (!log || !chatLogShouldFollowBottom(log)) return false;
  const previousFrame = CHAT_LOG_MAINTENANCE_FRAMES.get(log);
  if (previousFrame !== undefined) cancelAnimationFrame(previousFrame);
  const frame = requestAnimationFrame(() => {
    CHAT_LOG_MAINTENANCE_FRAMES.delete(log);
    if (log.isConnected && chatLogShouldFollowBottom(log)) scrollChatLogToBottom(log);
  });
  CHAT_LOG_MAINTENANCE_FRAMES.set(log, frame);
  return true;
}

function addImMessage(text, type = "system", peer = "", meta = {}) {
  if (type === "system") {
    console.info("[TIM]", String(text));
    return;
  }
  const entry = {
    text: String(text),
    kind: "text",
    objectName: "TIMTextElem",
    payload: { text: String(text) },
    media: {},
    type: type === "mine" ? "mine" : "",
    direction: type === "mine" ? "out" : "in",
    peer: String(peer || ""),
    timestamp: Date.now(),
    delivery: type === "mine" ? "sent" : "",
    peerRead: type === "mine" ? false : null,
    ...meta,
  };
  entry.preview = entry.preview || messagePreview(entry);
  let changed = true;
  let renderedEntry = entry;
  if (entry.peer) {
    changed = mergePeerMessages(entry.peer, [entry]);
    renderedEntry =
      findChatMessageByIdentity(
        entry.id,
        entry.messageRandom || timMessageRandom(entry),
        entry.sequence || timMessageSequence(entry),
        entry.peer
      ) || entry;
  } else {
    S.imMessages.push(entry);
    trimChatMessages(100);
  }
  const log = $("im-log");
  if (log && changed) {
    const shouldStickToBottom = type === "mine" || chatLogShouldFollowBottom(log);
    if (!renderChatMessageIncrementally(log, renderedEntry)) renderChatLog(log);
    if (shouldStickToBottom) {
      scrollChatLogToBottom(log);
    } else if (type !== "mine" && entry.peer && entry.peer === String(S.activePeer || "")) {
      S.pendingChatScrollUnread.set(
        entry.peer,
        Number(S.pendingChatScrollUnread.get(entry.peer) || 0) + 1
      );
      syncChatJumpLatestUi(log);
    }
  }
  return renderedEntry;
}

function trimChatMessages(limit = 500) {
  const overflow = Math.max(0, S.imMessages.length - Math.max(1, Number(limit) || 1));
  if (!overflow) return;
  const removed = S.imMessages.splice(0, overflow);
  const retainedBlobUrls = new Set();
  S.imMessages.forEach((entry) => collectBlobObjectUrls(entry.media, retainedBlobUrls));
  removed.forEach((entry) => {
    const removedUrls = collectBlobObjectUrls(entry.media);
    removedUrls.forEach((url) => {
      if (!retainedBlobUrls.has(url)) revokeChatObjectUrl(url);
    });
  });
}

function refreshChatLog({ forceBottom = false, suppressBottom = false } = {}) {
  const log = $("im-log");
  if (!log) return;
  if (suppressBottom) cancelChatLogAutoScroll(log);
  const shouldStickToBottom = forceBottom || chatLogShouldFollowBottom(log);
  renderChatLog(log);
  if (!suppressBottom && shouldStickToBottom) scrollChatLogToBottom(log);
}

function refreshChatMessageEntries(
  entries,
  { forceBottom = false, incrementalLimit = 24, previousEntries = [] } = {}
) {
  const log = $("im-log");
  if (!log) return false;
  const activePeer = String(S.activePeer || "");
  const activeEntries = (Array.isArray(entries) ? entries : [entries])
    .map((entry, index) => ({ entry, previousEntry: previousEntries[index] || null }))
    .filter(({ entry }) => entry && String(entry.peer || "") === activePeer);
  if (!activeEntries.length) return false;
  const shouldStickToBottom = forceBottom || chatLogShouldFollowBottom(log);
  const incrementallyRendered =
    activeEntries.length <= incrementalLimit &&
    activeEntries.every(({ entry, previousEntry }) =>
      renderChatMessageIncrementally(log, entry, previousEntry)
    );
  if (!incrementallyRendered) renderChatLog(log);
  if (shouldStickToBottom) scrollChatLogToBottom(log);
  return true;
}

function refreshChatMessageEntry(entry, options = {}) {
  return refreshChatMessageEntries([entry], {
    ...options,
    previousEntries: [options.previousEntry || null],
  });
}

function closeChatMessageActions() {
  document.querySelectorAll(".chat-message-row.is-actions-open").forEach((row) => {
    row.classList.remove("is-actions-open");
    const bubble = row.querySelector("[data-chat-message-bubble]");
    bubble?.setAttribute("aria-label", "显示消息操作");
    bubble?.setAttribute("aria-expanded", "false");
  });
}

function toggleChatMessageActions(row) {
  if (!row?.classList.contains("has-context-actions")) return false;
  const shouldOpen = !row.classList.contains("is-actions-open");
  closeChatMessageActions();
  if (shouldOpen) {
    row.classList.add("is-actions-open");
    const bubble = row.querySelector("[data-chat-message-bubble]");
    bubble?.setAttribute("aria-label", "隐藏消息操作");
    bubble?.setAttribute("aria-expanded", "true");
  }
  return shouldOpen;
}

function clearPeerMediaReconcile(peer = "") {
  const target = String(peer || "").trim();
  const entries = target
    ? [[target, S.imMediaReconcileTimers.get(target) || []]]
    : [...S.imMediaReconcileTimers.entries()];
  entries.forEach(([uid, timers]) => {
    timers.forEach((timer) => clearTimeout(timer));
    S.imMediaReconcileTimers.delete(uid);
  });
}

function schedulePeerMediaReconcile(peer) {
  const target = String(peer || "").trim();
  if (!target) return;
  if (S.imMediaReconcileTimers.has(target)) return;
  const timers = MEDIA_RECONCILE_DELAYS_MS.map((delay, index) =>
    setTimeout(() => {
      if (index === MEDIA_RECONCILE_DELAYS_MS.length - 1) S.imMediaReconcileTimers.delete(target);
      if (!S.authenticated || S.route !== "msg" || String(S.activePeer) !== target) return;
      void loadConversationMessages(target, { force: true });
    }, delay)
  );
  S.imMediaReconcileTimers.set(target, timers);
}

function messageIdentityLookupKeys(entry) {
  const keys = new Set();
  const primary = messageIdentityKey(entry);
  if (primary && !primary.startsWith("fallback|")) keys.add(`primary|${primary}`);
  const canonicalID = canonicalMessageID(entry);
  const clientMessageID = String(entry?.clientMessageId || entry?.client_message_id || "").trim();
  const messageRandom = String(entry?.messageRandom || timMessageRandom(entry) || "").trim();
  const messageKey = String(entry?.msgKey || "").trim();
  const id = String(entry?.id || "").trim();
  const sequence = String(entry?.sequence || timMessageSequence(entry) || "").trim();
  if (canonicalID) keys.add(`canonical|${canonicalID}`);
  if (clientMessageID) keys.add(`client-message|${clientMessageID}`);
  if (messageRandom) keys.add(`random|${messageRandom}`);
  if (messageKey) keys.add(`message-key|${messageKey}`);
  if (id) keys.add(`id-sequence|${id}`);
  if (sequence) keys.add(`id-sequence|${sequence}`);
  messageCompatibilityLookupKeys(entry).forEach((alias) => keys.add(alias));
  return [...keys];
}

function addIndexedMessage(identityIndex, aliasesByKey, orderByKey, key, entry) {
  const aliases = messageIdentityLookupKeys(entry);
  aliasesByKey.set(key, aliases);
  if (!orderByKey.has(key)) orderByKey.set(key, orderByKey.size);
  aliases.forEach((alias) => {
    if (!identityIndex.has(alias)) identityIndex.set(alias, new Set());
    identityIndex.get(alias).add(key);
  });
}

function removeIndexedMessage(identityIndex, aliasesByKey, orderByKey, key) {
  (aliasesByKey.get(key) || []).forEach((alias) => {
    const matches = identityIndex.get(alias);
    if (!matches) return;
    matches.delete(key);
    if (!matches.size) identityIndex.delete(alias);
  });
  aliasesByKey.delete(key);
  orderByKey.delete(key);
}

function findIndexedMessage(identityIndex, byKey, orderByKey, entry, key) {
  if (byKey.has(key)) return [key, byKey.get(key)];
  const candidates = new Set();
  messageIdentityLookupKeys(entry).forEach((alias) => {
    (identityIndex.get(alias) || []).forEach((candidateKey) => candidates.add(candidateKey));
  });
  // A provider/archive projection may not share any explicit id.  The
  // compatibility aliases above normally find it; retain a bounded fallback
  // scan for older rows that have no usable timestamp/media identity.
  if (!candidates.size && byKey.size <= 2500) {
    byKey.forEach((_value, candidateKey) => candidates.add(candidateKey));
  }
  return [...candidates]
    .map((candidateKey) => [candidateKey, byKey.get(candidateKey)])
    .filter(([, previous]) => previous && messagesReferToSameMessage(previous, entry))
    .sort((left, right) => {
      const leftDistance = messageCompatibilityDistance(left[1], entry);
      const rightDistance = messageCompatibilityDistance(right[1], entry);
      if (leftDistance !== rightDistance) return leftDistance - rightDistance;
      return Number(orderByKey.get(left[0]) || 0) - Number(orderByKey.get(right[0]) || 0);
    })[0];
}

function messageCompatibilityDistance(left, right) {
  const leftTime = messageCompatibilityTimestamp(left);
  const rightTime = messageCompatibilityTimestamp(right);
  if (!leftTime || !rightTime) return Number.POSITIVE_INFINITY;
  return Math.abs(leftTime - rightTime);
}

function peerMessageRevision(peer, entries = S.imMessages) {
  const target = String(peer || "");
  const revision = new Map();
  entries.forEach((entry) => {
    if (String(entry.peer || "") !== target) return;
    const value = [
      entry.id,
      canonicalMessageID(entry),
      entry.clientMessageId || entry.client_message_id,
      entry.msgKey,
      entry.sequence,
      entry.messageRandom,
      entry.timestamp,
      entry.type,
      entry.kind,
      entry.text,
      entry.delivery,
      entry.progress,
      entry.revoked,
      entry.recalledText,
      entry.peerRead,
      entry.readAt,
      entry.flashId,
      entry.voiceText,
      entry.voiceTextStatus,
      entry.tim_mirror_status || entry.timMirrorStatus,
      JSON.stringify(entry.compatibility_sync ?? entry.compatibilitySync ?? null),
      JSON.stringify(normalizeMessageQuote(entry.quote) || null),
      entry.media?.url,
      entry.media?.thumbnail,
      entry.media?.uuid,
    ]
      .map((item) => String(item ?? ""))
      .join("\u001f");
    revision.set(value, Number(revision.get(value) || 0) + 1);
  });
  return revision;
}

function peerMessageRevisionEquals(left, right) {
  if (left.size !== right.size) return false;
  for (const [key, count] of left.entries()) {
    if (right.get(key) !== count) return false;
  }
  return true;
}

function mergePeerMessages(peer, incoming) {
  const target = String(peer || "");
  const targetMessages = [];
  const otherPeers = [];
  const previousBlobUrls = new Set();
  S.imMessages.forEach((entry) => {
    if (String(entry.peer || "") === target) {
      targetMessages.push(entry);
      collectBlobObjectUrls(entry.media, previousBlobUrls);
    } else {
      otherPeers.push(entry);
    }
  });
  const previousRevision = peerMessageRevision(target, targetMessages);
  const byKey = new Map();
  const identityIndex = new Map();
  const aliasesByKey = new Map();
  const orderByKey = new Map();
  [...targetMessages, ...incoming].forEach((entry) => {
    const key = messageIdentityKey(entry);
    const matched = findIndexedMessage(identityIndex, byKey, orderByKey, entry, key);
    const previousKey = matched?.[0] || "";
    const previous = matched?.[1];
    const canonicalID = canonicalMessageID(entry) || canonicalMessageID(previous);
    const authority = preferredCanonicalMessageAuthority(previous, entry);
    const supplement = authority === entry ? previous : entry;
    const authoritativeID = isTimAuthoritativeMessage(authority)
      ? String(authority.id || authority.msgKey || "")
      : "";
    const authorityOwnsRevocationState = Boolean(
      authority && Boolean(previous?.revoked) !== Boolean(entry?.revoked)
    );
    const merged = previous
      ? {
            ...previous,
            ...entry,
            id:
              authoritativeID ||
              canonicalID ||
              (entry.messageRandom || timMessageRandom(entry) || !(previous.messageRandom || timMessageRandom(previous))
                ? entry.id || previous.id || ""
                : previous.id || entry.id || ""),
            canonicalMessageId: canonicalID,
            clientMessageId:
              entry.clientMessageId ||
              entry.client_message_id ||
              previous.clientMessageId ||
              previous.client_message_id ||
              "",
            rawMessage: authority?.rawMessage || entry.rawMessage || previous.rawMessage || null,
            msgKey: authority?.msgKey || entry.msgKey || previous.msgKey || "",
            sequence: authority?.sequence || entry.sequence || previous.sequence || "",
            localSequenceFloor:
              conversationSequenceValue(authority?.sequence || entry.sequence || previous.sequence) > 0
                ? 0
                : Math.max(Number(entry.localSequenceFloor || 0), Number(previous.localSequenceFloor || 0)),
            messageRandom: authority?.messageRandom || entry.messageRandom || previous.messageRandom || "",
            direction: timMessageDirection(authority) || timMessageDirection(entry) || timMessageDirection(previous),
            kind: authority?.kind || supplement?.kind || entry.kind || previous.kind,
            objectName: authority?.objectName || supplement?.objectName || entry.objectName || previous.objectName,
            timestamp: authority?.timestamp || entry.timestamp || previous.timestamp,
            source: authority
              ? String(authority.source || (isTimAuthoritativeMessage(authority) ? "tim" : "web-local"))
              : String(entry.source || previous.source || ""),
            provider: authority
              ? String(authority.provider || (isTimAuthoritativeMessage(authority) ? "" : "web-local"))
              : String(entry.provider || previous.provider || ""),
            canonicalAuthority: Boolean(authority),
            revoked: mergedMessageRevoked(previous, entry),
            text: authority
              ? String(authority.text ?? supplement?.text ?? "")
              : String(entry.text ?? previous.text ?? ""),
            payload: authority
              ? authority.payload ?? supplement?.payload ?? {}
              : entry.payload ?? previous.payload ?? {},
            media: authority
              ? { ...(supplement?.media || {}), ...(authority.media || {}) }
              : entry.media ?? previous.media ?? {},
            attachmentId: authority
              ? String(authority.attachmentId || authority.media?.attachmentId || "")
              : String(entry.attachmentId || previous.attachmentId || ""),
            assetId: authority
              ? String(authority.assetId || authority.media?.assetId || "")
              : String(entry.assetId || previous.assetId || ""),
            flashId: authority
              ? String(authority.flashId || "")
              : String(entry.flashId ?? previous.flashId ?? ""),
            preview: authority
              ? String(authority.preview ?? messagePreview(authority))
              : String(entry.preview ?? previous.preview ?? ""),
            recalledText: authorityOwnsRevocationState
              ? String(authority.recalledText || "")
              : authority?.recalledText ||
                entry.recalledText ||
                previous.recalledText ||
                (previous.revoked && previous.kind === "text" ? String(previous.text || "") : "") ||
                (entry.revoked && entry.kind === "text" ? String(entry.text || "") : ""),
            peerRead: previous.peerRead === true || entry.peerRead === true ? true : entry.peerRead ?? previous.peerRead,
            readAt: Math.max(Number(previous.readAt || 0), Number(entry.readAt || 0)),
            retryFile: entry.delivery === "sent" ? null : entry.retryFile ?? previous.retryFile ?? null,
            retryMeta: entry.delivery === "sent" ? null : entry.retryMeta ?? previous.retryMeta ?? null,
            retryError: entry.delivery === "sent" ? "" : entry.retryError ?? previous.retryError ?? "",
            compatibility_sync:
              entry.compatibility_sync ??
              entry.compatibilitySync ??
              previous.compatibility_sync ??
              previous.compatibilitySync ??
              null,
            tim_mirror_status: String(
              entry.tim_mirror_status ||
                entry.timMirrorStatus ||
                previous.tim_mirror_status ||
                previous.timMirrorStatus ||
                ""
            ),
            quote: authority
              ? normalizeMessageQuote(authority.quote) || normalizeMessageQuote(supplement?.quote)
              : normalizeMessageQuote(entry.quote) || normalizeMessageQuote(previous.quote),
            voiceText: entry.voiceText || previous.voiceText || "",
            voiceTextStatus:
              entry.voiceText || Number(entry.voiceTextStatus)
                ? Number(entry.voiceTextStatus || 0)
                : Number(previous.voiceTextStatus || 0),
          }
        : entry;
    if (previousKey) {
      removeIndexedMessage(identityIndex, aliasesByKey, orderByKey, previousKey);
      byKey.delete(previousKey);
    }
    const mergedKey = messageIdentityKey(merged);
    if (byKey.has(mergedKey)) {
      removeIndexedMessage(identityIndex, aliasesByKey, orderByKey, mergedKey);
    }
    byKey.set(mergedKey, merged);
    addIndexedMessage(identityIndex, aliasesByKey, orderByKey, mergedKey, merged);
  });
  S.imMessages = [...otherPeers, ...byKey.values()];
  trimChatMessages(2000);
  const retainedBlobUrls = new Set();
  S.imMessages.forEach((entry) => collectBlobObjectUrls(entry.media, retainedBlobUrls));
  previousBlobUrls.forEach((url) => {
    if (!retainedBlobUrls.has(url)) revokeChatObjectUrl(url);
  });
  return !peerMessageRevisionEquals(previousRevision, peerMessageRevision(target));
}

async function loadConversationMessages(peer, { force = false } = {}) {
  const target = String(peer || "").trim();
  if (!target) return false;
  if (S.imMessageLoadingPeers.has(target)) {
    if (force) {
      (S.imMessagePendingForcePeers || (S.imMessagePendingForcePeers = new Set())).add(target);
    }
    const inflight = S.imMessageLoadingPromises?.get?.(target);
    return inflight || false;
  }
  const targetConversation = S.conversations.find((item) => conversationPeer(item) === target);
  if (!force && S.imMessageLoadedPeers.has(target) && conversationUnreadCount(targetConversation) <= 0) return true;
  const sessionGeneration = S.sessionGeneration;
  const wasLoaded = S.imMessageLoadedPeers.has(target);
  const shouldLoadArchive = force || !S.imArchiveLoadedPeers.has(target);
  const archiveLoadedAtMap = S.imArchiveLoadedAt || (S.imArchiveLoadedAt = new Map());
  const archiveFresh =
    S.imArchiveLoadedPeers.has(target) &&
    Date.now() - Number(archiveLoadedAtMap.get(target) || 0) < 45000;
  S.imMessageLoadingPeers.add(target);
  if (S.activePeer === target) {
    if (!wasLoaded) refreshChatLog();
    updateImConnectionStatus();
  }
  const me = String(S.user?.uid || S.user?.id || "");
  const runPromise = (async () => {
    const tasks = [
      api(`/api/im/messages?peer=${encodeURIComponent(target)}`, { timeout: 8000 }).then(({ data, ok }) => {
        if (!ok || data?.ok === false) throw new Error("服务器聊天记录暂时不可用");
        const entries = itemsOf(data).map((item) =>
          timMessageEntry({ ...item, source: item?.source || "http" }, target, me)
        );
        if (
          shouldLoadArchive &&
          !archiveFresh &&
          sessionGeneration === S.sessionGeneration &&
          !(S.imPendingRevocations?.get?.(target)?.length)
        ) {
          const earlyChanged = mergePeerMessages(target, entries);
          S.imMessageLoadedPeers.add(target);
          S.imMessageUnavailablePeers.delete(target);
          if (S.activePeer === target && (earlyChanged || !wasLoaded)) {
            refreshChatLog();
          }
        }
        return entries;
      }),
    ];
    if (shouldLoadArchive) {
      if (!archiveFresh) {
        tasks.push(
          api(`/api/archive/messages?peer=${encodeURIComponent(target)}&limit=200`, { timeout: 6000 }).then(
            ({ data, ok }) => {
              if (!ok || data?.ok === false) throw new Error("归档聊天记录暂时不可用");
              S.imArchiveLoadedPeers.add(target);
              archiveLoadedAtMap.set(target, Date.now());
              if (!S.imMessageArchiveCursors.has(target)) {
                const nextCursor = String(data?.next_cursor || "").trim();
                if (nextCursor) S.imMessageArchiveCursors.set(target, nextCursor);
              }
              return itemsOf(data).map((item) =>
                timMessageEntry({ ...item, source: "archive" }, target, me)
              );
            }
          )
        );
      }
    }
    let sdkTaskIndex = -1;
    if (
      S.imMode === "sdk" &&
      S.conversationAuthorityProvider !== "jd-chat" &&
      !S.jdLiveConnected &&
      S.chat &&
      typeof S.chat.getMessageList === "function"
    ) {
      sdkTaskIndex = tasks.length;
      tasks.push(
        withTimeout(
          S.chat.getMessageList({ conversationID: `C2C${target}`, count: 30 }),
          8000,
          "拉取聊天消息"
        ).then((result) => {
          const list = result?.data?.messageList || result?.messageList || [];
          return (Array.isArray(list) ? list : []).map((message) => timMessageEntry(message, target, me));
        })
      );
    }
    try {
      const results = await Promise.allSettled(tasks);
      if (sessionGeneration !== S.sessionGeneration) return false;
      const liveLoaded = results[0]?.status === "fulfilled" ||
        (sdkTaskIndex >= 0 && results[sdkTaskIndex]?.status === "fulfilled");
      const fulfilled = results
        .filter((result) => result.status === "fulfilled")
        .map((result) => result.value);
      if (liveLoaded) {
        S.imMessageUnavailablePeers.delete(target);
        S.imHistoryGapPeers?.delete?.(target);
      } else {
        if (!wasLoaded) S.imMessageUnavailablePeers.add(target);
        S.imHistoryGapPeers?.add?.(target);
      }
      if (!fulfilled.length) return false;
      const incoming = mergePendingMessageRevocations(
        target,
        fulfilled.flat()
      );
      const changed = mergePeerMessages(target, incoming);
      const archiveCandidates = new Map();
      incoming.forEach((entry) => {
        if (["archive", "http", "history"].includes(String(entry.source || "").toLowerCase())) return;
        const identity = messageIdentityKey(entry);
        const remoteMedia = archiveRemoteUrl(entry.media?.url) || archiveRemoteUrl(entry.media?.thumbnail);
        const score = (remoteMedia ? 4 : 0) + (entry.rawMessage ? 2 : 0) + (entry.text ? 1 : 0);
        const previous = archiveCandidates.get(identity);
        if (!previous || score > previous.score) archiveCandidates.set(identity, { entry, score });
      });
      archiveCandidates.forEach(({ entry }) =>
        archiveMessageBestEffort(entry, entry.type === "mine" ? "outgoing" : "incoming")
      );
      if (liveLoaded) S.imMessageLoadedPeers.add(target);
      if (S.activePeer === target) {
        if (changed) refreshChatLog();
        scheduleSdkMessageReadReceipts(target);
        scheduleChatAssistRefresh(target, 250);
        if (liveLoaded && isVisibleActiveConversation(target) &&
            conversationUnreadCount(activeConversation()) > 0) {
          markConversationRead(target);
        } else if (!liveLoaded && !wasLoaded) {
          toast(S.jdLiveConnected
            ? "历史消息暂不可用，实时新消息仍可接收"
            : "最新消息暂不可用，当前仅显示已归档记录", "error", 4000);
        }
      }
      return liveLoaded;
    } finally {
      if (sessionGeneration === S.sessionGeneration) {
        S.imMessageLoadingPeers.delete(target);
        S.imMessageLoadingPromises?.delete?.(target);
        if (!wasLoaded && S.activePeer === target) refreshChatLog();
        if (S.activePeer === target) updateImConnectionStatus();
        if (S.imMessagePendingForcePeers?.delete?.(target) && S.activePeer === target) {
          void loadConversationMessages(target, { force: true });
        }
      }
    }
  })();
  (S.imMessageLoadingPromises || (S.imMessageLoadingPromises = new Map())).set(target, runPromise);
  return runPromise;
}

function oldestPeerMessageSequence(peer) {
  const target = String(peer || "").trim();
  if (!target || !Array.isArray(S.imMessages)) return 0;
  let oldest = 0;
  for (let i = 0; i < S.imMessages.length; i += 1) {
    const entry = S.imMessages[i];
    if (String(entry?.peer || "") !== target || entry?.source === "local") continue;
    const seq =
      typeof conversationSequenceValue === "function"
        ? conversationSequenceValue(entry?.sequence)
        : Number(entry?.sequence || 0) || 0;
    if (Number.isFinite(seq) && seq > 0 && (oldest === 0 || seq < oldest)) {
      oldest = seq;
    }
  }
  return oldest;
}

function oldestPeerMessageTimestamp(peer) {
  const target = String(peer || "");
  const timestamps = S.imMessages
    .filter((entry) => entry.type !== "system" && String(entry.peer || "") === target)
    .map((entry) => messageTimestampMs(entry))
    .filter((value) => Number.isFinite(value) && value > 0);
  return timestamps.length ? Math.min(...timestamps) : 0;
}

function revealOlderRenderedMessages(
  peer,
  log = $("im-log"),
  count = CHAT_MESSAGE_RENDER_PAGE
) {
  const target = String(peer || "").trim();
  if (!target || !log || String(S.activePeer || "") !== target) return false;
  const hiddenCount = hiddenChatMessageCount(target);
  if (!hiddenCount) return false;
  const previousHeight = log.scrollHeight;
  const previousTop = log.scrollTop;
  expandChatMessageRenderLimit(target, Math.min(hiddenCount, count));
  renderChatLog(log);
  const restorePosition = () => {
    if (!log.isConnected || String(S.activePeer || "") !== target) return;
    log.scrollTop = Math.max(
      0,
      previousTop + log.scrollHeight - previousHeight
    );
  };
  restorePosition();
  requestAnimationFrame(restorePosition);
  return true;
}

async function loadOlderConversationMessages(peer, log = $("im-log")) {
  const target = String(peer || "").trim();
  if (
    !target ||
    !log ||
    String(S.activePeer || "") !== target ||
    !S.imMessageLoadedPeers.has(target) ||
    S.imMessageLoadingPeers.has(target) ||
    S.imMessageOlderLoadingPeers.has(target)
  ) {
    return false;
  }
  if (revealOlderRenderedMessages(target, log)) return true;
  if (S.imMessageHistoryExhaustedPeers.has(target)) return false;
  const oldestTimestamp = oldestPeerMessageTimestamp(target);
  if (!oldestTimestamp) return false;

  const previousHeight = log.scrollHeight;
  const previousTop = log.scrollTop;
  const me = String(S.user?.uid || S.user?.id || "");
  const beforeSeconds = Math.max(1, Math.floor(oldestTimestamp / 1000));
  const oldestSequence = typeof oldestPeerMessageSequence === "function" ? oldestPeerMessageSequence(target) : 0;
  const beforeSeqQuery = oldestSequence > 0 ? `&before_seq=${encodeURIComponent(oldestSequence)}` : "";
  const beforeIso = new Date(oldestTimestamp).toISOString();
  const previousKeys = new Set(
    S.imMessages
      .filter((entry) => String(entry.peer || "") === target)
      .map((entry) => messageIdentityKey(entry))
  );
  S.imMessageOlderLoadingPeers.add(target);
  log.querySelector(".chat-history-status")?.remove();
  log.insertAdjacentHTML("afterbegin", chatHistoryStatusHtml());

  const pageSize = 200;
  const tasks = [
    api(
      `/api/im/messages?peer=${encodeURIComponent(target)}&before=${encodeURIComponent(beforeSeconds)}${beforeSeqQuery}`,
      { timeout: 8000 }
    ).then(({ data, ok }) => {
      if (!ok || data?.ok === false) throw new Error("服务器聊天记录暂时不可用");
      const items = itemsOf(data);
      return {
        entries: items.map((item) =>
          timMessageEntry({ ...item, source: item?.source || "http" }, target, me)
        ),
        hasMore: data?.has_more === true || items.length >= pageSize,
      };
    }),
  ];
  const archiveParams = new URLSearchParams({
    peer: target,
    limit: String(pageSize),
  });
  const archiveCursor = String(S.imMessageArchiveCursors.get(target) || "").trim();
  if (archiveCursor) archiveParams.set("cursor", archiveCursor);
  else archiveParams.set("before", beforeIso);
  tasks.push(
    api(
      `/api/archive/messages?${archiveParams.toString()}`,
      { timeout: 8000 }
    ).then(({ data, ok }) => {
      if (!ok || data?.ok === false) throw new Error("归档聊天记录暂时不可用");
      const items = itemsOf(data);
      const nextCursor = String(data?.next_cursor || "").trim();
      if (nextCursor) S.imMessageArchiveCursors.set(target, nextCursor);
      else S.imMessageArchiveCursors.delete(target);
      return {
        entries: items.map((item) => timMessageEntry({ ...item, source: "archive" }, target, me)),
        hasMore:
          data?.has_more === true ||
          (typeof data?.has_more !== "boolean" && items.length >= pageSize),
      };
    })
  );

  try {
    const results = await Promise.allSettled(tasks);
    const fulfilled = results
      .filter((result) => result.status === "fulfilled")
      .map((result) => result.value);
    if (!fulfilled.length) throw new Error("更早的聊天记录暂时无法加载");
    const incoming = fulfilled.flatMap((result) => result.entries);
    mergePeerMessages(target, incoming);
    const newCount = S.imMessages.filter(
      (entry) =>
        String(entry.peer || "") === target &&
        !previousKeys.has(messageIdentityKey(entry))
    ).length;
    const failedSourceCount = results.filter((result) => result.status === "rejected").length;
    if (!newCount && failedSourceCount) {
      throw new Error("部分聊天记录来源暂时不可用，请稍后重试");
    }
    const allSourcesCompleted = results.every((result) => result.status === "fulfilled");
    const mayHaveMore = fulfilled.some((result) => result.hasMore);
    if (allSourcesCompleted && (!newCount || !mayHaveMore)) {
      S.imMessageHistoryExhaustedPeers.add(target);
    } else {
      S.imMessageHistoryExhaustedPeers.delete(target);
    }
    if (String(S.activePeer || "") === target && log.isConnected) {
      expandChatMessageRenderLimit(target, newCount);
      renderChatLog(log);
      const restorePosition = () => {
        if (!log.isConnected || String(S.activePeer || "") !== target) return;
        if (chatLogShouldFollowBottom(log)) {
          scrollChatLogToBottom(log);
          return;
        }
        log.scrollTop = Math.max(0, previousTop + log.scrollHeight - previousHeight);
      };
      restorePosition();
      requestAnimationFrame(restorePosition);
    }
    return newCount > 0;
  } catch (error) {
    if (String(S.activePeer || "") === target) {
      toast(error?.message || "更早的聊天记录暂时无法加载", "error", 3600);
    }
    return false;
  } finally {
    S.imMessageOlderLoadingPeers.delete(target);
    if (String(S.activePeer || "") === target && log.isConnected) {
      const status = log.querySelector(".chat-history-status.is-loading");
      if (status) {
        const nextStatus = chatHistoryStatusHtml();
        if (nextStatus) status.outerHTML = nextStatus;
        else status.remove();
      }
    }
  }
}

function recalculateUnreadTotal() {
  S.unreadTotal = S.conversations.reduce(
    (sum, item) => sum + conversationUnreadCount(item),
    0
  );
  updateUnreadBadges();
  syncMessageReadAction();
  updateDocumentUnreadTitle();
}

function activeConversation() {
  return S.conversations.find((item) => conversationPeer(item) === S.activePeer) || null;
}

function ensureConversationForPeer(peer, { name = "", avatar = "", avatarFallback = "", replaceName = false } = {}) {
  const target = String(peer || "").trim();
  if (!target) return null;
  restoreDismissedConversationPeer(target);
  const index = S.conversations.findIndex((item) => conversationPeer(item) === target);
  const resolvedName = conversationNameIsPlaceholder(name, target) ? "" : String(name).trim();
  if (index >= 0) {
    const current = S.conversations[index];
    const currentName = conversationDisplayName(current);
    const shouldReplaceName = Boolean(
      resolvedName && (replaceName || conversationNameIsPlaceholder(currentName, target))
    );
    const explicitAvatar = validAvatarValue(avatar);
    const explicitAvatarFallback = validAvatarValue(avatarFallback);
    const incomingProfileResolved = Boolean(
      (explicitAvatar || explicitAvatarFallback) &&
        resolvedName &&
        (shouldReplaceName || currentName === resolvedName)
    );
    const next = {
      ...current,
      nickname: shouldReplaceName ? resolvedName : current.nickname,
      avatar: explicitAvatar || conversationAvatar(current),
      avatar_fallback:
        explicitAvatarFallback || conversationAvatarFallback(current),
      _avatar_from_fallback: explicitAvatar ? false : Boolean(current._avatar_from_fallback),
      profile_resolved:
        current.profile_resolved === true ||
        incomingProfileResolved,
    };
    S.conversations[index] = next;
    return next;
  }
  const created = {
    conversation_id: `C2C${target}`,
    conversation_type: "C2C",
    source: "local",
    peer_id: target,
    nickname: resolvedName || `用户 ${target}`,
    avatar: validAvatarValue(avatar),
    avatar_fallback: validAvatarValue(avatarFallback),
    _avatar_from_fallback: false,
    profile_resolved: Boolean(
      resolvedName &&
        (validAvatarValue(avatar) || validAvatarValue(avatarFallback))
    ),
    last_message: "",
    timestamp: Date.now(),
    activity_sequence: "",
    preview_timestamp: 0,
    preview_sequence: "",
    preview_source: "",
    preview_authoritative: false,
    preview_timestamp_inferred: false,
    unread_count: 0,
    // A locally-created placeholder has not observed the provider's unread
    // state yet. Marking zero as authoritative can beat an SDK unread update
    // emitted in the same millisecond and hide the new-message badge.
    unread_observed_at: 0,
    unread_authoritative: false,
  };
  S.conversations.unshift(created);
  recalculateUnreadTotal();
  return created;
}

function updateConversationActivity(
  peer,
  {
    name = "",
    avatar = "",
    avatarFallback = "",
    lastMessage = "",
    unreadCount,
    replaceName = false,
  } = {}
) {
  const target = String(peer || "").trim();
  const conversation = ensureConversationForPeer(target, {
    name,
    avatar,
    avatarFallback,
    replaceName,
  });
  if (!conversation) return null;
  conversation.last_message = String(lastMessage || "");
  conversation.content = conversation.last_message;
  const nowActivityMs = Date.now();
  const priorActivityMs = conversationTimestamp(conversation);
  const skewFloorMs =
    priorActivityMs > nowActivityMs && priorActivityMs <= nowActivityMs + 10 * 60 * 1000
      ? priorActivityMs + 1
      : 0;
  conversation.timestamp = Math.max(nowActivityMs, skewFloorMs);
  if (conversation.last_message) {
    conversation.activity_sequence = "";
    conversation.preview_timestamp = conversation.timestamp;
    conversation.preview_sequence = "";
    conversation.preview_source = "local";
    conversation.preview_authoritative = true;
    conversation.preview_timestamp_inferred = false;
    conversation.preview_stale = false;
  }
  if (unreadCount != null) {
    const priorUnread = conversationUnreadCount(conversation);
    const nextUnread = Math.max(0, Number(unreadCount) || 0);
    conversation.unread_count = nextUnread;
    conversation.unread = nextUnread;
    conversation.unread_observed_at = Date.now();
    conversation.unread_authoritative = true;
    if (nextUnread === 0 && priorUnread > 0 && typeof scheduleConversationReadReport === "function") {
      const watermark = Math.max(Date.now(), conversationTimestamp(conversation));
      if (typeof rememberConversationReadThrough === "function") {
        rememberConversationReadThrough(target, watermark);
      } else {
        S.readConversationPeers.set(target, watermark);
      }
      scheduleConversationReadReport(target, 200, priorUnread);
    }
  }
  S.conversations = [conversation, ...S.conversations.filter((item) => conversationPeer(item) !== target)];
  recalculateUnreadTotal();
  return conversation;
}

function isSystemCustomerServicePeer(peer) {
  return String(peer || "").trim() === SYSTEM_CUSTOMER_SERVICE_UID;
}

function conversationListHtml() {
  if (S.conversations.length) return S.conversations.map(conversationCard).join("");
  if (S.conversationNextRefreshAt) {
    return `<div class="empty-state" role="status"><div><strong>聊天列表暂时无法加载</strong><span>稍后会自动重试，也可以立即重新请求</span><button type="button" class="btn secondary small" data-action="retry-conversation-list">立即重试</button></div></div>`;
  }
  if (!S.conversationLastRefreshAt && (S.conversationRefreshPromise || S.conversationArchivePromise)) {
    return `<div class="loading-state" role="status"><span>正在加载聊天列表…</span></div>`;
  }
  return `<div class="empty-state"><div><strong>还没有聊天记录</strong><span>可以从通讯录或身边的人开始一段对话</span><button type="button" class="btn soft small" data-action="social-open-tab" data-tab="friends">打开通讯录</button></div></div>`;
}

function conversationSelectionPeers() {
  return S.conversations.map(conversationPeer).filter(Boolean);
}

function pruneConversationSelection() {
  const available = new Set(conversationSelectionPeers());
  let changed = false;
  S.selectedConversationPeers.forEach((peer) => {
    if (available.has(peer)) return;
    S.selectedConversationPeers.delete(peer);
    changed = true;
  });
  return changed;
}

function selectedConversationCount() {
  pruneConversationSelection();
  return S.selectedConversationPeers.size;
}

function conversationCollapseButtonHtml() {
  return `<button type="button" class="utility-btn conversation-collapse-toggle" data-action="toggle-conversation-list" aria-controls="conversation-list" aria-expanded="${String(
    !S.conversationListCollapsed
  )}" aria-label="${S.conversationListCollapsed ? "横向展开聊天列表" : "横向收起聊天列表"}" title="${
    S.conversationListCollapsed ? "横向展开聊天列表" : "横向收起聊天列表"
  }">${S.conversationListCollapsed ? "展开" : "收起"}</button>`;
}

function conversationListControlsHtml() {
  const total = S.conversations.length;
  const selected = selectedConversationCount();
  const allSelected = total > 0 && selected === total;
  const summary = S.conversationBatchMode
    ? total
      ? `已选择 ${selected} 项，共 ${total} 项`
      : "当前没有可选择的会话"
    : total
      ? `${total} 个最近会话`
      : "最近联系的人会显示在这里";
  const actions = S.conversationBatchMode
    ? `<button type="button" class="btn secondary small" data-action="finish-conversation-batch">完成</button>${conversationCollapseButtonHtml()}`
    : `<button type="button" class="btn secondary small" id="mark-all-read-list" data-action="mark-all-read" aria-label="将所有会话标记为已读" ${
        total ? "" : "disabled"
      }>全部已读</button><button type="button" class="btn secondary small" data-action="start-conversation-batch" ${
        total ? "" : "disabled"
      }>批量管理</button>${conversationCollapseButtonHtml()}`;
  const batchDeleteLabel =
    S.conversationBatchDeleteStage === "confirm"
      ? `确认删除 ${selected} 项`
      : S.conversationBatchDeleteStage === "waiting"
        ? "请稍候"
        : selected
          ? `删除已选 (${selected})`
          : "删除已选";
  const batchToolbar = S.conversationBatchMode
    ? `<div class="conversation-batch-toolbar" role="toolbar" aria-label="批量管理聊天列表"><button type="button" class="btn secondary small" data-action="toggle-conversation-select-all" ${
        total ? "" : "disabled"
      }>${allSelected ? "取消全选" : "全选"}</button><button type="button" class="btn danger small" data-action="delete-selected-conversations" data-delete-stage="${esc(
        S.conversationBatchDeleteStage
      )}" ${selected && S.conversationBatchDeleteStage !== "waiting" ? "" : "disabled"}>${esc(
        batchDeleteLabel
      )}</button></div>`
    : "";
  const searchTrigger = S.conversationBatchMode
    ? ""
    : '<div class="conversation-search-row"><button type="button" class="message-search-trigger" data-action="open-global-message-search">搜索聊天记录</button></div>';
  return `<div class="pane-head"><div class="pane-head-copy"><h2>${
    S.conversationBatchMode ? "批量管理" : "聊天列表"
  }</h2><p data-conversation-count aria-live="polite">${esc(
    summary
  )}</p></div><div class="pane-head-actions">${actions}</div></div>${searchTrigger}${batchToolbar}`;
}

function stopMessageSearchRequest({ invalidate = true } = {}) {
  if (S.messageSearchTimer) clearTimeout(S.messageSearchTimer);
  S.messageSearchTimer = null;
  if (S.messageSearchController) S.messageSearchController.abort();
  S.messageSearchController = null;
  if (invalidate) S.messageSearchSeq += 1;
  S.messageSearchLoading = false;
}

function setMessageSearchBackgroundInactive(inactive = S.messageSearchOpen) {
  document.body.classList.toggle("message-search-open", Boolean(inactive));
  const layout = document.querySelector(".message-page > .conversation-layout");
  if (!layout) return false;
  const disabled = Boolean(inactive);
  layout.inert = disabled;
  if (disabled) layout.setAttribute("aria-hidden", "true");
  else layout.removeAttribute("aria-hidden");
  return true;
}

function resetMessageSearchState() {
  document.body.classList.remove("message-search-open");
  stopMessageSearchRequest();
  S.messageSearchOpen = false;
  S.messageSearchRootScope = "global";
  S.messageSearchScope = "global";
  S.messageSearchPeer = "";
  S.messageSearchPeerName = "";
  S.messageSearchPeerAvatar = "";
  S.messageSearchQuery = "";
  S.messageSearchKind = "all";
  S.messageSearchDate = "";
  S.messageSearchResults = [];
  S.messageSearchTotal = 0;
  S.messageSearchHasMore = false;
  S.messageSearchError = "";
}

function closeMessageSearch({ remove = true } = {}) {
  const wasOpen = S.messageSearchOpen;
  resetMessageSearchState();
  if (remove) document.querySelector(".message-search-view")?.remove();
  setMessageSearchBackgroundInactive(false);
  return wasOpen;
}

function messageSearchCriteriaPresent() {
  return Boolean(
    String(S.messageSearchQuery || "").trim() ||
      S.messageSearchKind !== "all" ||
      String(S.messageSearchDate || "").trim()
  );
}

function messageSearchConversation(peer) {
  const target = String(peer || "").trim();
  return S.conversations.find((item) => conversationPeer(item) === target) || null;
}

function messageSearchConversationName(peer, preferred = "") {
  const target = String(peer || "").trim();
  const requested = String(preferred || "").trim();
  if (!conversationNameIsPlaceholder(requested, target)) return requested;
  const conversation = messageSearchConversation(target);
  return conversationEntryDisplayName(conversation, requested, target);
}

function messageSearchConversationAvatar(peer, preferred = "") {
  return validAvatarValue(preferred) || conversationAvatar(messageSearchConversation(peer) || {});
}

function messageSearchConversationAvatarFallback(peer, preferred = "") {
  return (
    validAvatarValue(preferred) ||
    conversationAvatarFallback(messageSearchConversation(peer) || {})
  );
}

function openMessageSearch(scope = "global") {
  const normalizedScope = scope === "conversation" ? "conversation" : "global";
  if (normalizedScope === "conversation" && !S.activePeer) {
    throw new Error("请先打开一个聊天");
  }
  stopMessageSearchRequest();
  S.messageSearchOpen = true;
  S.messageSearchRootScope = normalizedScope;
  S.messageSearchScope = normalizedScope;
  S.messageSearchPeer = normalizedScope === "conversation" ? String(S.activePeer || "") : "";
  S.messageSearchPeerName =
    normalizedScope === "conversation"
      ? messageSearchConversationName(S.activePeer, S.activePeerName)
      : "";
  S.messageSearchPeerAvatar =
    normalizedScope === "conversation" ? messageSearchConversationAvatar(S.activePeer) : "";
  S.messageSearchQuery = "";
  S.messageSearchKind = "all";
  S.messageSearchDate = "";
  S.messageSearchResults = [];
  S.messageSearchTotal = 0;
  S.messageSearchHasMore = false;
  S.messageSearchLoading = false;
  S.messageSearchError = "";
  mountMessageSearchView({ focus: true });
  if (S.messageSearchPeer) void loadConversationMessages(S.messageSearchPeer);
}

function messageSearchBack() {
  if (
    S.messageSearchOpen &&
    S.messageSearchRootScope === "global" &&
    S.messageSearchScope === "conversation"
  ) {
    stopMessageSearchRequest();
    S.messageSearchScope = "global";
    S.messageSearchPeer = "";
    S.messageSearchPeerName = "";
    S.messageSearchPeerAvatar = "";
    S.messageSearchResults = [];
    S.messageSearchTotal = 0;
    S.messageSearchHasMore = false;
    S.messageSearchError = "";
    mountMessageSearchView({ focus: false });
    if (messageSearchCriteriaPresent()) scheduleMessageSearch(0);
    return true;
  }
  const opener = S.messageSearchRootScope === "global"
    ? "open-global-message-search"
    : "open-conversation-message-search";
  const closed = closeMessageSearch();
  if (closed) document.querySelector(`[data-action="${opener}"]`)?.focus({ preventScroll: true });
  return closed;
}

function messageSearchTitle() {
  if (S.messageSearchScope === "global") return "搜索全部聊天记录";
  return `查找与 ${messageSearchConversationName(
    S.messageSearchPeer,
    S.messageSearchPeerName
  )} 的聊天记录`;
}

function messageSearchFilterHtml() {
  const filters = MESSAGE_SEARCH_FILTERS.map((filter) => {
    const active = filter.id === S.messageSearchKind;
    return `<button type="button" class="message-search-filter${active ? " on" : ""}" data-action="set-message-search-kind" data-kind="${esc(
      filter.id
    )}" aria-pressed="${String(active)}">${esc(filter.label)}</button>`;
  }).join("");
  const canClear = messageSearchCriteriaPresent();
  return `<div class="message-search-filters"><div class="message-search-kind-list" role="group" aria-label="按消息类型筛选">${filters}</div><label class="message-search-date"><span>日期</span><input type="date" id="message-search-date" name="date" value="${esc(
    S.messageSearchDate
  )}" aria-label="按日期筛选聊天记录" /></label><button type="button" class="utility-btn message-search-clear" data-action="clear-message-search" ${
    canClear ? "" : "disabled"
  }>清空条件</button></div>`;
}

function messageSearchViewHtml() {
  const drilldown =
    S.messageSearchRootScope === "global" && S.messageSearchScope === "conversation";
  return `<section class="message-search-view" role="dialog" aria-modal="true" aria-label="${esc(
    messageSearchTitle()
  )}"><header class="message-search-head"><button type="button" class="utility-btn" data-action="message-search-back">${
    drilldown ? "返回全部结果" : "返回"
  }</button><div class="message-search-heading"><h2>${esc(
    messageSearchTitle()
  )}</h2><p>${
    S.messageSearchScope === "global"
      ? "结果会先按聊天对象归类"
      : "点击结果可回到原消息并查看上下文"
  }</p></div></header><form class="message-search-form" data-form="message-search"><label class="sr-only" for="message-search-input">搜索聊天记录</label><input id="message-search-input" name="query" type="search" maxlength="120" autocomplete="off" enterkeyhint="search" placeholder="输入消息关键词" value="${esc(
    S.messageSearchQuery
  )}" /><button type="submit" class="btn primary">搜索</button></form>${messageSearchFilterHtml()}<div class="message-search-results ui-scrollbar" id="message-search-results" aria-live="polite" aria-busy="${String(
    S.messageSearchLoading
  )}">${messageSearchResultsHtml()}</div></section>`;
}

function mountMessageSearchView({ focus = false } = {}) {
  if (!S.messageSearchOpen || S.route !== "msg") return false;
  const page = document.querySelector(".message-page");
  if (!page) return false;
  const template = document.createElement("template");
  template.innerHTML = messageSearchViewHtml();
  const next = template.content.firstElementChild;
  const current = page.querySelector(":scope > .message-search-view");
  if (current) current.replaceWith(next);
  else page.querySelector(":scope > .conversation-layout")?.insertAdjacentElement("afterend", next);
  if (focus) {
    const input = $("message-search-input");
    input?.focus({ preventScroll: true });
    if (input) input.setSelectionRange(input.value.length, input.value.length);
  }
  setMessageSearchBackgroundInactive(true);
  return true;
}

function refreshMessageSearchResults() {
  const panel = $("message-search-results");
  if (!panel || !S.messageSearchOpen) return false;
  panel.setAttribute("aria-busy", String(S.messageSearchLoading));
  panel.innerHTML = messageSearchResultsHtml();
  const clear = document.querySelector(".message-search-clear");
  if (clear) clear.disabled = !messageSearchCriteriaPresent();
  return true;
}

function messageSearchEntryText(entry) {
  const quote = normalizeMessageQuote(entry?.quote);
  return [
    entry?.text,
    entry?.voiceText,
    entry?.media?.name,
    quote?.text,
  ]
    .map((value) => String(value || "").trim())
    .filter(Boolean)
    .join(" ");
}

function messageSearchKindLabel(kind) {
  return {
    image: "图片",
    video: "视频",
    flash: "闪图",
    file: "文件",
    audio: "语音",
    face: "表情包",
    location: "位置",
    relay: "聊天记录",
    custom: "自定义消息",
    text: "文字",
  }[String(kind || "text").toLowerCase()] || "消息";
}

function messageSearchEntryPreview(entry, query = S.messageSearchQuery) {
  const text = String(entry?.text || "").trim();
  const mediaName = String(entry?.media?.name || "").trim();
  const quoteText = String(normalizeMessageQuote(entry?.quote)?.text || "").trim();
  const voiceText = String(entry?.voiceText || "").trim();
  const candidates = [
    { searchable: text, preview: text },
    { searchable: mediaName, preview: mediaName },
    { searchable: quoteText, preview: quoteText ? `引用：${quoteText}` : "" },
    { searchable: voiceText, preview: voiceText },
  ].filter((candidate) => candidate.searchable);
  const normalizedQuery = String(query || "").trim().toLocaleLowerCase("zh-CN");
  if (normalizedQuery) {
    const matched = candidates.find((candidate) =>
      candidate.searchable.toLocaleLowerCase("zh-CN").includes(normalizedQuery)
    );
    if (matched) return matched.preview;
  }
  if (text) return text;
  if (voiceText) return voiceText;
  if (mediaName) return mediaName;
  if (quoteText) return `引用：${quoteText}`;
  return messageSearchKindLabel(entry?.kind);
}

function messageSearchDateValue(entry) {
  const timestamp = messageTimestampMs(entry);
  if (!timestamp) return "";
  const parts = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date(timestamp));
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));
  return values.year && values.month && values.day
    ? `${values.year}-${values.month}-${values.day}`
    : "";
}

function messageMatchesSearch(entry, peer = "") {
  if (!entry || entry.type === "system" || entry.revoked) return false;
  const target = String(peer || "").trim();
  if (target && String(entry.peer || "") !== target) return false;
  const kind = String(entry.kind || "text").toLowerCase();
  if (S.messageSearchKind === "media" && !["image", "video", "flash"].includes(kind)) {
    return false;
  }
  if (S.messageSearchKind === "file" && kind !== "file") return false;
  const searchable = messageSearchEntryText(entry);
  if (S.messageSearchKind === "link" && !/https?:\/\//i.test(String(entry?.text || ""))) {
    return false;
  }
  if (S.messageSearchDate && messageSearchDateValue(entry) !== S.messageSearchDate) return false;
  const query = String(S.messageSearchQuery || "").trim().toLocaleLowerCase("zh-CN");
  return !query || searchable.toLocaleLowerCase("zh-CN").includes(query);
}

function messageSearchEntryFromPayload(item) {
  const peer = String(item?.peer_id || item?.conversation_user || timMessagePeer(item) || "").trim();
  if (!peer) return null;
  const entry = timMessageEntry(
    { ...item, source: item?.source || "archive" },
    peer,
    String(S.user?.uid || S.user?.id || "")
  );
  const mediaName = String(item?.media?.name || "").trim();
  if (mediaName) entry.media = { ...(entry.media || {}), name: mediaName };
  const conversation = messageSearchConversation(peer) || {};
  entry.peerName = messageSearchConversationName(
    peer,
    item?.conversation_name || item?.nickname || conversationDisplayName(conversation)
  );
  entry.peerAvatar = messageSearchConversationAvatar(
    peer,
    item?.conversation_avatar || item?.avatar
  );
  entry.peerAvatarFallback = messageSearchConversationAvatarFallback(
    peer,
    item?.conversation_avatar_fallback || item?.avatar_fallback
  );
  entry.matchCount = Math.max(0, Number(item?.match_count || 0));
  return entry;
}

function localMessageSearchResults(peer = "") {
  const target = String(peer || "").trim();
  return S.imMessages
    .filter((entry) => messageMatchesSearch(entry, target))
    .map((entry) => {
      const conversation = messageSearchConversation(entry.peer) || {};
      return {
        ...entry,
        peerName: messageSearchConversationName(
          entry.peer,
          conversationDisplayName(conversation)
        ),
        peerAvatar: messageSearchConversationAvatar(entry.peer),
        peerAvatarFallback: messageSearchConversationAvatarFallback(entry.peer),
        matchCount: 0,
      };
    });
}

function mergeMessageSearchResults(remote, local) {
  const merged = [];
  [...remote, ...local].forEach((candidate) => {
    if (!candidate) return;
    const index = merged.findIndex((previous) => messagesReferToSameMessage(previous, candidate));
    if (index < 0) {
      merged.push(candidate);
      return;
    }
    const previous = merged[index];
    merged[index] = {
      ...previous,
      ...candidate,
      peerName: candidate.peerName || previous.peerName,
      peerAvatar: candidate.peerAvatar || previous.peerAvatar,
      peerAvatarFallback:
        candidate.peerAvatarFallback || previous.peerAvatarFallback,
      matchCount: Math.max(Number(previous.matchCount || 0), Number(candidate.matchCount || 0)),
    };
  });
  return merged.sort((left, right) => compareMessageOrder(right, left));
}

function scheduleMessageSearch(delay = MESSAGE_SEARCH_DEBOUNCE_MS) {
  stopMessageSearchRequest();
  S.messageSearchResults = [];
  S.messageSearchTotal = 0;
  S.messageSearchHasMore = false;
  S.messageSearchError = "";
  if (!messageSearchCriteriaPresent()) {
    refreshMessageSearchResults();
    return;
  }
  S.messageSearchLoading = true;
  refreshMessageSearchResults();
  S.messageSearchTimer = setTimeout(() => {
    S.messageSearchTimer = null;
    void runMessageSearch();
  }, Math.max(0, Number(delay) || 0));
}

async function runMessageSearch() {
  if (!S.messageSearchOpen || !messageSearchCriteriaPresent()) {
    S.messageSearchLoading = false;
    refreshMessageSearchResults();
    return [];
  }
  if (S.messageSearchController) S.messageSearchController.abort();
  const controller = new AbortController();
  const seq = ++S.messageSearchSeq;
  S.messageSearchController = controller;
  const peer = S.messageSearchScope === "conversation" ? S.messageSearchPeer : "";
  const local = localMessageSearchResults(peer);
  S.messageSearchResults = local;
  S.messageSearchTotal = local.length;
  S.messageSearchHasMore = false;
  S.messageSearchLoading = true;
  S.messageSearchError = "";
  refreshMessageSearchResults();

  const params = new URLSearchParams({
    q: String(S.messageSearchQuery || "").trim(),
    kind: S.messageSearchKind,
    date: S.messageSearchDate,
    limit: "200",
  });
  if (peer) params.set("peer", peer);
  try {
    const { data, ok } = await api(`/api/archive/search?${params.toString()}`, {
      signal: controller.signal,
      timeout: 12000,
    });
    if (!ok || data?.ok === false) {
      const info = errorInfo(data, "聊天记录搜索失败");
      throw new Error(info.title || "聊天记录搜索失败");
    }
    if (
      controller.signal.aborted ||
      seq !== S.messageSearchSeq ||
      !S.messageSearchOpen
    ) {
      return [];
    }
    const remote = itemsOf(data)
      .map(messageSearchEntryFromPayload)
      .filter((entry) => entry && messageMatchesSearch(entry, peer));
    S.messageSearchResults = mergeMessageSearchResults(remote, local);
    S.messageSearchTotal = Math.max(
      Number(data?.total || 0),
      S.messageSearchResults.length
    );
    S.messageSearchHasMore = data?.has_more === true;
    S.messageSearchError = "";
    return S.messageSearchResults;
  } catch (error) {
    if (error?.name === "AbortError" || seq !== S.messageSearchSeq) return [];
    S.messageSearchResults = local;
    S.messageSearchTotal = local.length;
    S.messageSearchHasMore = false;
    S.messageSearchError = error?.message || "聊天记录搜索失败";
    return local;
  } finally {
    if (seq === S.messageSearchSeq) {
      S.messageSearchController = null;
      S.messageSearchLoading = false;
      refreshMessageSearchResults();
    }
  }
}

function messageSearchSnippet(value, query = S.messageSearchQuery, maxLength = 180) {
  const text = String(value || "").replace(/\s+/g, " ").trim();
  if (!text || text.length <= maxLength) return text;
  const normalizedQuery = String(query || "").trim().toLocaleLowerCase("zh-CN");
  const matchAt = normalizedQuery
    ? text.toLocaleLowerCase("zh-CN").indexOf(normalizedQuery)
    : -1;
  const start = matchAt >= 0 ? Math.max(0, matchAt - 55) : 0;
  const end = Math.min(text.length, start + maxLength);
  return `${start > 0 ? "…" : ""}${text.slice(start, end)}${end < text.length ? "…" : ""}`;
}

function messageSearchHighlightedHtml(value) {
  const text = messageSearchSnippet(value);
  const query = String(S.messageSearchQuery || "").trim();
  if (!text || !query) return esc(text);
  const loweredText = text.toLocaleLowerCase("zh-CN");
  const loweredQuery = query.toLocaleLowerCase("zh-CN");
  let cursor = 0;
  let html = "";
  while (cursor < text.length) {
    const index = loweredText.indexOf(loweredQuery, cursor);
    if (index < 0) {
      html += esc(text.slice(cursor));
      break;
    }
    html += `${esc(text.slice(cursor, index))}<mark>${esc(
      text.slice(index, index + query.length)
    )}</mark>`;
    cursor = index + query.length;
  }
  return html;
}

function messageSearchGroups() {
  const groups = new Map();
  S.messageSearchResults.forEach((entry, index) => {
    const peer = String(entry.peer || "").trim();
    if (!peer) return;
    if (!groups.has(peer)) {
      groups.set(peer, {
        peer,
        name: messageSearchConversationName(peer, entry.peerName),
        avatar: messageSearchConversationAvatar(peer, entry.peerAvatar),
        avatarFallback: messageSearchConversationAvatarFallback(
          peer,
          entry.peerAvatarFallback
        ),
        latest: entry,
        latestIndex: index,
        items: [],
        count: 0,
      });
    }
    const group = groups.get(peer);
    group.items.push(entry);
    group.count = Math.max(
      group.items.length,
      Number(group.count || 0),
      Number(entry.matchCount || 0)
    );
    if (compareMessageOrder(entry, group.latest) > 0) {
      group.latest = entry;
      group.latestIndex = index;
    }
  });
  return [...groups.values()].sort((left, right) =>
    compareMessageOrder(right.latest, left.latest)
  );
}

function messageSearchGroupHtml(group) {
  const preview = messageSearchEntryPreview(group.latest);
  const timeInfo = chatMessageTimeInfo(group.latest?.timestamp);
  return `<button type="button" class="message-search-group" data-action="open-message-search-group" data-uid="${esc(
    group.peer
  )}" data-name="${esc(group.name)}" data-avatar="${esc(
    group.avatar || ""
  )}" data-avatar-fallback="${esc(group.avatarFallback || "")}">${conversationAvatarHtml(
    group.avatar,
    group.peer,
    group.avatarFallback
  )}<span class="message-search-group-copy"><span class="message-search-result-head"><strong>${esc(
    group.name
  )}</strong>${timeInfo ? `<time datetime="${esc(timeInfo.datetime || "")}">${esc(timeInfo.label)}</time>` : ""}</span><span class="message-search-result-preview">${messageSearchHighlightedHtml(
    preview
  )}</span></span><span class="message-search-group-count">${esc(
    group.count
  )} 条相关聊天记录</span></button>`;
}

function messageSearchResultHtml(entry, index) {
  const timeInfo = chatMessageTimeInfo(entry.timestamp);
  const peerName = messageSearchConversationName(entry.peer, entry.peerName);
  const author = entry.type === "mine" ? "我" : peerName;
  return `<button type="button" class="message-search-result" data-action="jump-to-message-search-result" data-result-index="${esc(
    index
  )}"><span class="message-search-result-head"><strong>${esc(author)}</strong>${
    timeInfo
      ? `<time datetime="${esc(timeInfo.datetime || "")}" title="${esc(
          timeInfo.title
        )}">${esc(timeInfo.label)}</time>`
      : ""
  }</span><span class="message-search-result-preview">${messageSearchHighlightedHtml(
    messageSearchEntryPreview(entry)
  )}</span><span class="message-search-result-kind">${esc(
    messageSearchKindLabel(entry.kind)
  )}</span></button>`;
}

function messageSearchResultsHtml() {
  if (!messageSearchCriteriaPresent()) {
    return `<div class="message-search-intro"><strong>查找聊天记录</strong><span>输入关键词，或选择消息类型和日期进行筛选。</span></div>`;
  }
  const warning = S.messageSearchError
    ? `<div class="message-search-warning"><strong>已同步记录暂时无法完整搜索</strong><span>${esc(
        S.messageSearchError
      )}${S.messageSearchResults.length ? "，以下显示当前已加载的结果。" : ""}</span></div>`
    : "";
  if (S.messageSearchLoading && !S.messageSearchResults.length) {
    return `${warning}<div class="message-search-loading" role="status">正在搜索聊天记录…</div>`;
  }
  if (!S.messageSearchResults.length) {
    return `${warning}<div class="message-search-empty"><strong>没有找到相关聊天记录</strong><span>可以更换关键词、日期或消息类型。</span></div>`;
  }
  const loading = S.messageSearchLoading
    ? '<div class="message-search-progress" role="status">正在继续搜索已同步记录…</div>'
    : "";
  const more = S.messageSearchHasMore
    ? '<div class="message-search-limit">结果较多，当前只展示最近的匹配消息。</div>'
    : "";
  if (S.messageSearchScope === "global") {
    const groups = messageSearchGroups();
    const groupedTotal = groups.reduce((sum, group) => sum + group.count, 0);
    const total = Math.max(S.messageSearchTotal, groupedTotal);
    return `${warning}${loading}<div class="message-search-summary">${
      S.messageSearchHasMore ? "已显示最近" : "找到"
    } ${esc(
      total
    )} 条相关记录，当前按 ${esc(groups.length)} 个聊天展示</div><div class="message-search-group-list">${groups
      .map(messageSearchGroupHtml)
      .join("")}</div>${more}`;
  }
  const total = Math.max(S.messageSearchTotal, S.messageSearchResults.length);
  return `${warning}${loading}<div class="message-search-summary">${
    S.messageSearchHasMore ? "已显示最近" : "找到"
  } ${esc(
    total
  )} 条相关记录</div><div class="message-search-result-list">${S.messageSearchResults
    .map(messageSearchResultHtml)
    .join("")}</div>${more}`;
}

function setMessageSearchKind(kind) {
  const target = MESSAGE_SEARCH_FILTERS.some((filter) => filter.id === kind) ? kind : "all";
  if (target === S.messageSearchKind) return;
  S.messageSearchKind = target;
  mountMessageSearchView({ focus: true });
  scheduleMessageSearch(0);
}

function clearMessageSearchFilters() {
  stopMessageSearchRequest();
  S.messageSearchQuery = "";
  S.messageSearchKind = "all";
  S.messageSearchDate = "";
  S.messageSearchResults = [];
  S.messageSearchTotal = 0;
  S.messageSearchHasMore = false;
  S.messageSearchError = "";
  mountMessageSearchView({ focus: true });
}

function openMessageSearchGroup(peer, name = "", avatar = "", avatarFallback = "") {
  const target = String(peer || "").trim();
  if (!target || S.messageSearchRootScope !== "global") return false;
  stopMessageSearchRequest();
  S.messageSearchScope = "conversation";
  S.messageSearchPeer = target;
  S.messageSearchPeerName = messageSearchConversationName(target, name);
  S.messageSearchPeerAvatar = messageSearchConversationAvatar(target, avatar);
  S.messageSearchResults = [];
  S.messageSearchTotal = 0;
  S.messageSearchHasMore = false;
  S.messageSearchError = "";
  mountMessageSearchView({ focus: false });
  scheduleMessageSearch(0);
  return true;
}

async function openPrivateConversation(
  uid,
  {
    name = "",
    avatar = "",
    avatarFallback = "",
    chatOrigin = "",
    replaceName = false,
    focusComposer = false,
    refreshList = true,
    seedMessages = [],
  } = {}
) {
  const target = String(uid || "").trim();
  if (!target) throw new Error("缺少对方 UID");
  if (!(await ensurePrivateChatEntryPermission(target, chatOrigin))) {
    toast("当前无法打开与该用户的私聊", "error", 4200);
    return false;
  }
  if (target !== S.activePeer) {
    S.imComposerPanel = "";
    setChatComposerDraft($("im-text")?.value ?? S.imComposerDraft);
    S.imVoiceMode = false;
    finishVoiceRecording(null, true);
    closeFlashViewer();
  }
  S.activePeer = target;
  restoreChatComposerDraft(target);
  restoreChatMessageQuote(target);
  const conversation = ensureConversationForPeer(target, {
    name,
    avatar,
    avatarFallback,
    replaceName,
  });
  S.activePeerName = conversationEntryDisplayName(conversation, name, target);
  void loadChatAssistStatus(target);
  if (Array.isArray(seedMessages) && seedMessages.length) {
    mergePeerMessages(target, seedMessages.map((entry) => ({ ...entry, peer: target })));
  }
  closeProfileDialog();
  if (S.route !== "msg") {
    go("msg", { force: true });
  } else {
    if (conversationUnreadCount(conversation) > 0 && isVisibleActiveConversation(target)) {
      markConversationRead(target);
    }
    void loadConversationMessages(target, { force: true });
    refreshMessageConversationRegion({ focusComposer, refreshList });
  }
  return true;
}

function chatMessageRowByIdentity({ id = "", messageRandom = "", sequence = "" } = {}) {
  const targetId = String(id || "");
  const targetRandom = String(messageRandom || "");
  const targetSequence = String(sequence || "");
  const rows = [...document.querySelectorAll("#im-log .chat-message-row")];
  return (
    (targetId && rows.find((row) => row.dataset.messageId === targetId)) ||
    (targetSequence && rows.find((row) => row.dataset.messageSequence === targetSequence)) ||
    (targetRandom && rows.find((row) => row.dataset.messageRandom === targetRandom)) ||
    null
  );
}

function highlightSearchTargetMessage(
  identity,
  { scroll = true, behavior = "smooth" } = {}
) {
  const target = chatMessageRowByIdentity(identity);
  if (!target) return false;
  document.querySelectorAll("#im-log .chat-message-row.is-search-target").forEach((row) =>
    row.classList.remove("is-search-target")
  );
  target.classList.remove("is-search-target");
  void target.offsetWidth;
  target.classList.add("is-search-target");
  if (scroll) target.scrollIntoView({ behavior, block: "center" });
  setTimeout(() => target.classList.remove("is-search-target"), 2400);
  return true;
}

async function loadMessageSearchContext(entry, { suppressBottom = false } = {}) {
  const peer = String(entry?.peer || "").trim();
  const timestamp = messageTimestampMs(entry);
  if (!peer || !timestamp) return false;
  const params = new URLSearchParams({
    peer,
    around: new Date(timestamp).toISOString(),
    limit: "60",
  });
  const { data, ok } = await api(`/api/archive/messages?${params.toString()}`, {
    timeout: 8000,
  });
  if (!ok || data?.ok === false) return false;
  const context = itemsOf(data).map((item) =>
    timMessageEntry(
      { ...item, source: "archive" },
      peer,
      String(S.user?.uid || S.user?.id || "")
    )
  );
  if (!context.length) return false;
  const changed = mergePeerMessages(peer, context);
  if (changed && String(S.activePeer || "") === peer) {
    refreshChatLog({ suppressBottom });
  }
  return changed;
}

async function jumpToMessageSearchResult(index) {
  const position = Number(index);
  const entry = Number.isInteger(position) ? S.messageSearchResults[position] : null;
  if (!entry) throw new Error("搜索结果已失效，请重新搜索");
  const peer = String(entry.peer || "").trim();
  if (!peer) throw new Error("搜索结果缺少聊天对象");
  const identity = {
    id: String(entry.id || ""),
    messageRandom: String(entry.messageRandom || timMessageRandom(entry) || ""),
    sequence: String(entry.sequence || timMessageSequence(entry) || ""),
  };
  const opened = await openPrivateConversation(peer, {
    name: entry.peerName,
    avatar: entry.peerAvatar,
    avatarFallback: entry.peerAvatarFallback,
    chatOrigin: "conversation",
    replaceName: !conversationNameIsPlaceholder(entry.peerName, peer),
    focusComposer: false,
    refreshList: true,
    seedMessages: [entry],
  });
  if (!opened) return false;
  closeMessageSearch();
  cancelChatLogAutoScroll();
  await loadMessageSearchContext(entry, { suppressBottom: true }).catch(() => false);
  if (String(S.activePeer || "") !== peer) return false;
  ensureChatMessageRenderWindowIncludes(entry);
  refreshChatLog({ suppressBottom: true });
  await new Promise((resolve) => requestAnimationFrame(resolve));
  cancelChatLogAutoScroll();
  const found = highlightSearchTargetMessage(identity, { behavior: "auto" });
  if (!found) {
    toast("已打开对应聊天，但原消息暂时无法定位", "error", 3600);
    return false;
  }
  setTimeout(() => {
    if (String(S.activePeer || "") === peer) {
      highlightSearchTargetMessage(identity, { scroll: false });
    }
  }, 500);
  return true;
}

function clearConversationBatchDeleteConfirmation() {
  if (S.conversationBatchDeleteTimer) clearTimeout(S.conversationBatchDeleteTimer);
  S.conversationBatchDeleteTimer = null;
  S.conversationBatchDeleteStage = "idle";
  const button = document.querySelector('[data-action="delete-selected-conversations"]');
  if (!button) return;
  const selected = selectedConversationCount();
  button.dataset.deleteStage = "idle";
  button.dataset.locked = "false";
  button.disabled = selected === 0;
  button.textContent = selected ? `删除已选 (${selected})` : "删除已选";
}

function setConversationBatchMode(enabled) {
  const next = Boolean(enabled) && S.conversations.length > 0;
  clearConversationBatchDeleteConfirmation();
  S.conversationBatchMode = next;
  S.selectedConversationPeers.clear();
  S.conversationSwipeGesture = null;
  document.querySelectorAll("[data-conversation-item].is-delete-revealed").forEach((item) =>
    setConversationDeleteRevealed(item, false)
  );
  refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
}

function toggleConversationSelection(peer) {
  const target = String(peer || "").trim();
  if (!S.conversationBatchMode || !target || !S.conversations.some((item) => conversationPeer(item) === target)) {
    return;
  }
  clearConversationBatchDeleteConfirmation();
  if (S.selectedConversationPeers.has(target)) S.selectedConversationPeers.delete(target);
  else S.selectedConversationPeers.add(target);
  refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
}

function toggleAllConversationSelections() {
  if (!S.conversationBatchMode) return;
  clearConversationBatchDeleteConfirmation();
  const peers = conversationSelectionPeers();
  const allSelected = peers.length > 0 && peers.every((peer) => S.selectedConversationPeers.has(peer));
  S.selectedConversationPeers.clear();
  if (!allSelected) peers.forEach((peer) => S.selectedConversationPeers.add(peer));
  refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
}

function startConversationBatchDeleteConfirmation(button) {
  const selected = selectedConversationCount();
  if (!S.conversationBatchMode || !selected) return;
  clearConversationBatchDeleteConfirmation();
  S.conversationBatchDeleteStage = "waiting";
  button.dataset.deleteStage = "waiting";
  button.dataset.locked = "true";
  button.disabled = true;
  button.textContent = "请稍候";
  S.conversationBatchDeleteTimer = setTimeout(() => {
    S.conversationBatchDeleteTimer = null;
    const currentSelected = selectedConversationCount();
    if (!button.isConnected || !S.conversationBatchMode || !currentSelected) {
      clearConversationBatchDeleteConfirmation();
      return;
    }
    S.conversationBatchDeleteStage = "confirm";
    button.dataset.deleteStage = "confirm";
    button.dataset.locked = "false";
    button.disabled = false;
    button.textContent = `确认删除 ${currentSelected} 项`;
  }, CONVERSATION_DELETE_CONFIRM_DELAY_MS);
}

function clearConversationDeleteTimer(peer) {
  const target = String(peer || "").trim();
  const timer = S.conversationDeleteTimers.get(target);
  if (timer) clearTimeout(timer);
  S.conversationDeleteTimers.delete(target);
}

function resetConversationDeleteConfirmation(item) {
  if (!item) return;
  const peer = String(item.dataset.uid || "").trim();
  clearConversationDeleteTimer(peer);
  item.classList.remove("is-delete-confirming");
  const button = item.querySelector('[data-action="delete-conversation"]');
  if (!button) return;
  button.dataset.deleteStage = "idle";
  button.dataset.locked = "false";
  button.disabled = false;
  button.textContent = "删除";
}

function setConversationDeleteRevealed(item, revealed) {
  if (!item) return;
  if (revealed) {
    document.querySelectorAll("[data-conversation-item].is-delete-revealed").forEach((other) => {
      if (other !== item) setConversationDeleteRevealed(other, false);
    });
  } else {
    resetConversationDeleteConfirmation(item);
  }
  item.classList.toggle("is-delete-revealed", revealed);
  const button = item.querySelector('[data-action="delete-conversation"]');
  if (button) {
    button.setAttribute("aria-hidden", String(!revealed));
    button.tabIndex = revealed ? 0 : -1;
  }
}

function beginConversationSwipe(event) {
  const item = event.target.closest && event.target.closest("[data-conversation-item]");
  if (
    S.conversationBatchMode ||
    !item ||
    event.target.closest('[data-action="delete-conversation"]') ||
    (event.pointerType === "mouse" && event.button !== 0)
  ) {
    return;
  }
  S.conversationSwipeGesture = {
    pointerId: event.pointerId,
    item,
    startX: event.clientX,
    startY: event.clientY,
    dx: 0,
    dy: 0,
    axis: "",
  };
}

function moveConversationSwipe(event) {
  const gesture = S.conversationSwipeGesture;
  if (!gesture || gesture.pointerId !== event.pointerId) return;
  gesture.dx = event.clientX - gesture.startX;
  gesture.dy = event.clientY - gesture.startY;
  if (!gesture.axis) {
    if (Math.max(Math.abs(gesture.dx), Math.abs(gesture.dy)) < CONVERSATION_SWIPE_LOCK_PX) return;
    gesture.axis = Math.abs(gesture.dx) > Math.abs(gesture.dy) ? "horizontal" : "vertical";
  }
  if (gesture.axis === "horizontal") event.preventDefault();
}

function finishConversationSwipe(event, cancelled = false) {
  const gesture = S.conversationSwipeGesture;
  if (!gesture || gesture.pointerId !== event.pointerId) return;
  S.conversationSwipeGesture = null;
  if (cancelled || gesture.axis !== "horizontal") return;
  const item = gesture.item;
  if (!item.isConnected) return;
  if (gesture.dx <= -CONVERSATION_SWIPE_THRESHOLD_PX) {
    setConversationDeleteRevealed(item, true);
  } else if (gesture.dx >= CONVERSATION_SWIPE_THRESHOLD_PX) {
    setConversationDeleteRevealed(item, false);
  } else {
    return;
  }
  item.dataset.suppressConversationClick = "true";
  setTimeout(() => {
    if (item.isConnected) delete item.dataset.suppressConversationClick;
  }, 350);
}

function startConversationDeleteConfirmation(button) {
  const item = button.closest("[data-conversation-item]");
  const peer = String(button.dataset.uid || item?.dataset.uid || "").trim();
  if (!item?.classList.contains("is-delete-revealed") || !peer) return;
  clearConversationDeleteTimer(peer);
  item.classList.remove("is-delete-confirming");
  button.dataset.deleteStage = "waiting";
  button.dataset.locked = "true";
  button.disabled = true;
  button.textContent = "请稍候";
  const timer = setTimeout(() => {
    S.conversationDeleteTimers.delete(peer);
    if (!button.isConnected || !item.classList.contains("is-delete-revealed")) return;
    item.classList.add("is-delete-confirming");
    button.dataset.deleteStage = "confirm";
    button.dataset.locked = "false";
    button.disabled = false;
    button.textContent = "确认删除";
  }, CONVERSATION_DELETE_CONFIRM_DELAY_MS);
  S.conversationDeleteTimers.set(peer, timer);
}

function closeActiveConversationForRemoval() {
  if (!S.activePeer) return;
  const previousPeer = String(S.activePeer || "");
  S.pendingChatScrollUnread.delete(previousPeer);
  finishVoiceRecording(null, true);
  closeFlashViewer();
  closeChatMediaViewer();
  S.imComposerPanel = "";
  setChatComposerDraft($("im-text")?.value ?? S.imComposerDraft);
  S.imVoiceMode = false;
  S.activePeer = "";
  restoreChatComposerDraft("");
  restoreChatMessageQuote("");
  S.activePeerName = "";
  resetMobileChatDocumentScroll();
}

function closeActiveMessageConversation() {
  const fromHistory = Boolean(arguments[0]?.fromHistory);
  if (!S.activePeer) return false;
  S.conversationListCollapsed = false;
  closeActiveConversationForRemoval();
  if (!fromHistory && S.route === "msg" && history.state?.bbwChatSubstate === "peer") {
    history.replaceState({ ...history.state, bbwChatSubstate: "list", peer: "" }, "", location.hash);
  }
  refreshMessageConversationRegion({ refreshList: false });
  return true;
}

function messageConversationUsesSinglePane() {
  if (S.route !== "msg" || !S.activePeer) return false;
  const responsiveSinglePane = window.matchMedia(
    "(max-width: 640px), (max-height: 560px) and (max-width: 960px) and (any-pointer: coarse)"
  ).matches;
  if (!responsiveSinglePane) return false;
  const layout = document.querySelector(".conversation-layout.has-active");
  const listPane = layout?.querySelector(".conversation-list-pane");
  const chatPane = layout?.querySelector(".chat-pane");
  if (!listPane || !chatPane) return false;
  return window.getComputedStyle(listPane).display === "none" && window.getComputedStyle(chatPane).display !== "none";
}

function hasOpenDialogSurface() {
  return Boolean(document.querySelector('dialog[open], dialog.is-open, [role="dialog"].is-open'));
}

function removeConversationListItems(peers) {
  const targets = new Set(
    (Array.isArray(peers) ? peers : []).map((peer) => String(peer || "").trim()).filter(Boolean)
  );
  const conversations = S.conversations.filter((item) => targets.has(conversationPeer(item)));
  if (!conversations.length) return { count: 0, wasActive: false };
  dismissConversationPeers(conversations);
  targets.forEach((peer) => {
    clearConversationDeleteTimer(peer);
    S.imQuoteDrafts.delete(peer);
    S.imMessageOlderLoadingPeers.delete(peer);
    S.imMessageHistoryExhaustedPeers.delete(peer);
    S.imMessageArchiveCursors.delete(peer);
    S.imMessageRenderLimits.delete(peer);
    clearChatAssistRefreshTimer(peer);
    S.chatAssistByPeer.delete(peer);
    S.chatAssistLoadingPeers.delete(peer);
    S.chatAssistGeneratingPeers.delete(peer);
    S.chatAssistRequestTokens.delete(peer);
    S.chatAssistSuggestions.delete(peer);
  });
  const wasActive = targets.has(String(S.activePeer || ""));
  if (wasActive) {
    closeActiveConversationForRemoval();
  }
  S.conversations = S.conversations.filter((item) => !targets.has(conversationPeer(item)));
  recalculateUnreadTotal();
  return { count: conversations.length, wasActive };
}

function removeConversationListItem(peer) {
  const result = removeConversationListItems([peer]);
  if (!result.count) return;
  refreshMessageConversationRegion({ refreshList: true, refreshPane: result.wasActive });
  toast("聊天已从列表移除，消息仍然保留");
}

function removeSelectedConversationListItems() {
  if (!S.conversationBatchMode || S.conversationBatchDeleteStage !== "confirm") return;
  const selected = [...S.selectedConversationPeers];
  const result = removeConversationListItems(selected);
  clearConversationBatchDeleteConfirmation();
  S.conversationBatchMode = false;
  S.selectedConversationPeers.clear();
  refreshMessageConversationRegion({ refreshList: true, refreshPane: result.wasActive });
  if (result.count) toast(`已从列表移除 ${result.count} 个聊天，消息仍然保留`);
}

function stickerGroupsFromEnvelope(envelope) {
  const directGroups = Array.isArray(envelope?.groups) ? envelope.groups : [];
  const roots = directGroups.length ? directGroups : itemsOf(envelope);
  const groups = [];
  const flat = [];
  roots.forEach((rawGroup, groupIndex) => {
    const group = rawGroup && typeof rawGroup === "object" ? rawGroup : {};
    const groupID = Math.max(
      0,
      Math.trunc(
        numericMessageValue(
          firstMessageValue([group], ["group_id", "groupID", "index", "package_id", "packageId", "id"], groupIndex)
        )
      )
    );
    const urls = Array.isArray(group.urls_array)
      ? group.urls_array
      : Array.isArray(group.urls)
        ? group.urls
        : Array.isArray(group.stickers)
          ? group.stickers
          : Array.isArray(group.faces)
            ? group.faces
            : Array.isArray(group.items)
              ? group.items
              : null;
    if (!urls) {
      const rawData = decodeMessageData(
        firstMessageValue([group], ["data", "faceKey", "face_key"], "")
      );
      const url = mediaUrl(
        firstMessageValue(
          [group],
          ["thumbnail", "thumbnailUrl", "thumbnail_url", "image", "imageUrl", "image_url", "url", "stickerUrl", "sticker_url"],
          rawData
        )
      );
      if (rawData || url) {
        const rawGroupID = String(
          firstMessageValue([group], ["group_id", "groupId", "packageId", "package_id", "index"], groupID)
        );
        flat.push({
          id: String(group.id || groupIndex),
          name: String(group.name || group.title || `表情 ${groupIndex + 1}`),
          index: groupID,
          groupId: rawGroupID,
          groupName: String(
            firstMessageValue([group], ["group_name", "groupName", "packageName", "package_name"], "")
          ),
          groupIcon: mediaUrl(
            firstMessageValue([group], ["group_icon", "groupIcon", "packageIcon", "package_icon"], "")
          ),
          data: rawData || url,
          url,
          width: numericMessageValue(group.width),
          height: numericMessageValue(group.height),
        });
      }
      return;
    }
    const dimensions = Array.isArray(group.wh_array) ? group.wh_array : [];
    const stickers = urls
      .map((rawSticker, stickerIndex) => {
        const sticker = rawSticker && typeof rawSticker === "object" ? rawSticker : { url: rawSticker };
        const dimension = dimensions[stickerIndex] && typeof dimensions[stickerIndex] === "object" ? dimensions[stickerIndex] : {};
        const rawData = firstMessageValue(
          [sticker],
          ["data", "faceKey", "face_key", "imageUrl", "image_url", "url", "image", "stickerUrl", "sticker_url"],
          ""
        );
        const data = decodeMessageData(rawData);
        const thumb = mediaUrl(sticker.thumbnailUrl || sticker.thumbnail_url || sticker.thumbnail || "");
        const url = thumb || mediaUrl(data || sticker.imageUrl || sticker.url || sticker.image);
        if (!data && !url) return null;
        return {
          id: String(sticker.id || sticker.stickerId || `${groupID}-${stickerIndex}`),
          name: String(sticker.name || sticker.title || sticker.stickerName || `表情 ${stickerIndex + 1}`),
          index: groupID,
          data: data || url,
          url,
          width: numericMessageValue(sticker.width ?? dimension.width),
          height: numericMessageValue(sticker.height ?? dimension.height),
        };
      })
      .filter(Boolean);
    if (stickers.length) {
      groups.push({
        id: groupID,
        name: String(group.name || group.group_name || group.groupName || group.package_name || `表情包 ${groupIndex + 1}`),
        icon: mediaUrl(group.icon || group.groupIcon || ""),
        stickers,
      });
    }
  });
  if (flat.length) {
    const byIndex = new Map();
    flat.forEach((sticker) => {
      const key = String(sticker.groupId || sticker.index || "favorite");
      if (!byIndex.has(key)) byIndex.set(key, []);
      byIndex.get(key).push(sticker);
    });
    byIndex.forEach((stickers, key) => {
      const first = stickers[0] || {};
      groups.push({
        id: key,
        name: first.groupName || (key === "favorite" || key === "0" ? "收藏表情" : `表情包 ${key}`),
        icon: first.groupIcon || "",
        stickers,
      });
    });
  }
  return groups;
}

async function loadChatStickers({ force = false } = {}) {
  if (S.imStickersLoading || (S.imStickersLoaded && !force)) return;
  S.imStickersLoading = true;
  if (S.route === "msg" && S.activePeer) refreshMessageConversationRegion({ refreshList: false, refreshPane: true });
  try {
    const { data } = await api("/api/im/stickers", { timeout: 12000 });
    if (data?.ok === false) throw new Error(errorInfo(data, "表情包加载失败").title);
    S.imStickerGroups = stickerGroupsFromEnvelope(data);
    S.imStickers = S.imStickerGroups.flatMap((group) => group.stickers);
    const activeStillExists = chatStickerGroups().some(
      (group) => String(group.id) === String(S.imStickerActiveGroup)
    );
    if (!activeStillExists) S.imStickerActiveGroup = TUI_EMOJI_STICKER_GROUP_ID;
    S.imStickersLoaded = true;
  } catch (error) {
    S.imStickersLoaded = true;
    S.imStickerGroups = [];
    S.imStickers = [];
    S.imStickerActiveGroup = TUI_EMOJI_STICKER_GROUP_ID;
    toast(error?.message || "表情包加载失败", "error");
  } finally {
    S.imStickersLoading = false;
    if (S.route === "msg" && S.activePeer) refreshMessageConversationRegion({ refreshList: false, refreshPane: true });
  }
}

function builtInTuiEmojiGroup() {
  return {
    id: TUI_EMOJI_STICKER_GROUP_ID,
    name: "内置表情",
    kind: "emoji",
    stickers: TUI_EMOJI_DEFINITIONS.map(([name, label], index) => ({
      id: name,
      name: label,
      token: `[TUIEmoji_${name}]`,
      url: `/static/tuiemoji/emoji_${index}.png`,
    })),
  };
}

function chatStickerGroups() {
  return [
    builtInTuiEmojiGroup(),
    ...S.imStickerGroups.map((group) => ({ ...group, kind: "sticker" })),
  ];
}

function activeStickerGroup() {
  const groups = chatStickerGroups();
  return (
    groups.find(
      (group) => String(group.id) === String(S.imStickerActiveGroup)
    ) || groups[0]
  );
}

function chatStickerItemHtml(sticker) {
  const preview = mediaUrl(sticker?.url || sticker?.thumbnail || "");
  const name = String(sticker?.name || "表情包");
  return `<button type="button" class="chat-sticker-item" data-action="send-chat-sticker" data-index="${esc(
    sticker?.index
  )}" data-value="${esc(sticker?.data)}" title="${esc(name)}" aria-label="发送表情包：${esc(name)}">${
    preview
      ? `<img src="${esc(preview)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-sticker-image /><span class="chat-sticker-fallback" data-sticker-fallback hidden>${esc(
          "预览不可用"
        )}</span>`
      : `<span class="chat-sticker-fallback" data-sticker-fallback>预览不可用</span>`
  }<span class="chat-sticker-item-name">${esc(name)}</span></button>`;
}

function chatTuiEmojiItemHtml(emoji) {
  const name = String(emoji?.name || "内置表情");
  return `<button type="button" class="chat-sticker-item chat-tui-emoji-item" data-action="insert-chat-tui-emoji" data-value="${esc(
    emoji?.token
  )}" title="${esc(name)}" aria-label="插入内置表情：${esc(name)}"><img src="${esc(
    emoji?.url
  )}" alt="" loading="lazy" decoding="async" /><span class="chat-sticker-item-name">${esc(name)}</span></button>`;
}

function chatComposerPanelHtml() {
  if (S.imComposerPanel === "sticker") {
    const groups = chatStickerGroups();
    const activeGroup = activeStickerGroup();
    const body = activeGroup
      ? `<div class="chat-sticker-tabs ui-scrollbar ui-scrollbar--compact" role="tablist" aria-label="表情包分组">${groups.map(
            (group) => {
              const active = String(group.id) === String(activeGroup.id);
              return `<button type="button" role="tab" class="chat-sticker-tab${active ? " on" : ""}" aria-selected="${
                active ? "true" : "false"
              }" data-action="select-sticker-group" data-group-id="${esc(group.id)}" title="${esc(
                group.name
              )}"><span>${esc(group.name)}</span><small>${group.stickers.length}</small></button>`;
            }
          ).join("")}</div><section class="chat-sticker-group ui-scrollbar" role="tabpanel" aria-label="${esc(
            activeGroup.name
          )}"><div class="chat-sticker-grid">${activeGroup.stickers
            .map(activeGroup.kind === "emoji" ? chatTuiEmojiItemHtml : chatStickerItemHtml)
            .join("")}</div></section>`
      : `<div class="chat-panel-empty">暂无可用表情包</div>`;
    return `<section class="chat-composer-panel chat-sticker-panel ui-scrollbar" aria-label="表情包"><div class="chat-panel-head"><strong>表情包</strong><button type="button" data-action="reload-chat-stickers" ${
      S.imStickersLoading ? "disabled" : ""
    }>${S.imStickersLoading ? "正在加载" : "重新加载"}</button></div>${body}</section>`;
  }
  if (S.imComposerPanel === "more") {
    const directMediaActions = S.messagePolicyReady
      ? `<button type="button" class="chat-more-action" data-action="pick-chat-file" data-kind="image"><strong>图片与动图</strong><span>从相册或文件中选择</span></button>
      <button type="button" class="chat-more-action" data-action="pick-chat-file" data-kind="video"><strong>视频</strong><span>发送短视频文件</span></button>
      <button type="button" class="chat-more-action" data-action="pick-chat-file" data-kind="file"><strong>文件</strong><span>发送其他类型文件</span></button>`
      : "";
    const flashAction = S.messagePolicyReady
      ? '<button type="button" class="chat-more-action" data-action="pick-chat-file" data-kind="flash"><strong>闪图</strong><span>阅后失效的图片</span></button>'
      : "";
    const stickerAction = S.directImCredentialsEnabled && S.messagePolicyReady
      ? '<button type="button" class="chat-more-action" data-action="toggle-chat-panel" data-panel="sticker"><strong>表情包</strong><span>内置表情与收藏表情</span></button>'
      : "";
    return `<section class="chat-composer-panel chat-more-panel ui-scrollbar" aria-label="更多消息功能"><div class="chat-panel-head"><strong>更多功能</strong><span>选择要发送的内容</span></div><div class="chat-more-grid">
      ${directMediaActions}
      ${flashAction}
      ${stickerAction}
    </div></section>`;
  }
  return "";
}

function chatComposerQuoteHtml() {
  const quote = normalizeMessageQuote(S.imQuote);
  if (!quote) return "";
  return `<div class="chat-compose-quote"><div class="chat-compose-quote-content"><strong>正在引用 ${esc(
    messageQuoteAuthorLabel(quote)
  )}</strong><span>${esc(messageQuoteDisplayText(quote))}</span></div><button type="button" data-action="cancel-chat-quote">取消引用</button></div>`;
}

const CHAT_ASSIST_STAGE_LABELS = Object.freeze({
  new: "陌生",
  engaged: "初步互动",
  established: "稳定关系",
  close: "深关系",
  manual_only: "始终人工",
  inactive: "暂停触达",
});
const CHAT_ASSIST_RISK_LABELS = Object.freeze({
  credentials: "账号或凭据",
  financial: "资金或交易",
  contact_details: "联系方式",
  precise_location_or_meeting: "精确位置或线下见面",
  health_or_self_harm: "健康或人身安全",
  legal_or_conflict: "法律、举报或冲突",
  identity_or_commitment: "身份或关系承诺",
  explicit_or_consent: "露骨内容或边界同意",
  unsupported_media: "需要人工查看的媒体",
  empty_message: "空消息",
});

function chatAssistEntry(peer = S.activePeer) {
  return S.chatAssistByPeer.get(String(peer || "").trim()) || null;
}

function chatAssistSuggestion(peer = S.activePeer) {
  return S.chatAssistSuggestions.get(String(peer || "").trim()) || null;
}

function invalidateChatAssistSuggestion(peer) {
  const target = String(peer || "").trim();
  if (!target) return false;
  const removed = S.chatAssistSuggestions.delete(target);
  if (removed && target === String(S.activePeer || "")) {
    refreshChatAgentAssistRegion();
  }
  return removed;
}

function chatAssistLatestSignature(status) {
  const latest = status?.latest_message;
  if (!latest || typeof latest !== "object") return "";
  return [
    latest.fingerprint,
    latest.direction,
    latest.message_type,
    latest.occurred_at,
    latest.needs_reply,
  ]
    .map((value) => String(value || ""))
    .join("|");
}

function chatSuggestionEditDistance(generatedText, finalText) {
  let left = Array.from(String(generatedText || "")).slice(0, 4000);
  let right = Array.from(String(finalText || "")).slice(0, 4000);
  if (left.length > right.length) [left, right] = [right, left];
  if (!left.length) return right.length;
  const previous = new Uint16Array(left.length + 1);
  const current = new Uint16Array(left.length + 1);
  for (let index = 0; index <= left.length; index += 1) previous[index] = index;
  for (let row = 1; row <= right.length; row += 1) {
    current[0] = row;
    for (let column = 1; column <= left.length; column += 1) {
      current[column] = Math.min(
        current[column - 1] + 1,
        previous[column] + 1,
        previous[column - 1] + (left[column - 1] === right[row - 1] ? 0 : 1)
      );
    }
    previous.set(current);
  }
  return previous[left.length];
}

async function reportChatAgentSuggestionFeedback(peer, suggestion, event, finalText = "") {
  const target = String(peer || "").trim();
  const runId = String(suggestion?.runId || "").trim();
  if (!target || !runId) return false;
  const finalValue = String(finalText || "");
  const finalCharCount = Array.from(finalValue).length;
  const editDistance = event === "sent"
    ? chatSuggestionEditDistance(suggestion?.text, finalValue)
    : 0;
  try {
    const { data, ok } = await api(
      `/api/agent/conversations/${encodeURIComponent(target)}/suggestion-feedback`,
      {
        method: "POST",
        body: JSON.stringify({
          run_id: runId,
          event,
          final_char_count: Math.min(4000, finalCharCount),
          edit_distance: Math.min(4000, editDistance),
        }),
        timeout: 12000,
      }
    );
    return Boolean(ok && data?.ok !== false);
  } catch {
    return false;
  }
}

function clearChatAssistRefreshTimer(peer) {
  const target = String(peer || "").trim();
  const timer = S.chatAssistRefreshTimers.get(target);
  if (timer) clearTimeout(timer);
  S.chatAssistRefreshTimers.delete(target);
}

function refreshChatAgentAssistRegion() {
  const region = document.querySelector("[data-chat-agent-assist]");
  if (!region || String(region.dataset.peer || "") !== String(S.activePeer || "")) {
    return false;
  }
  if (!S.aiAgentChatSuggestionsEnabled) {
    region.remove();
    return true;
  }
  region.innerHTML = chatAgentAssistContentHtml();
  return true;
}

function scheduleChatAssistRefresh(peer, delay = 500) {
  const target = String(peer || "").trim();
  if (
    !target ||
    !S.aiAgentAccessEnabled ||
    isSystemCustomerServicePeer(target)
  ) return;
  clearChatAssistRefreshTimer(target);
  const timer = setTimeout(() => {
    S.chatAssistRefreshTimers.delete(target);
    void loadChatAssistStatus(target, { force: true });
  }, Math.max(0, Number(delay) || 0));
  S.chatAssistRefreshTimers.set(target, timer);
}

async function loadChatAssistStatus(peer, { force = false } = {}) {
  const target = String(peer || "").trim();
  if (
    !target ||
    !S.aiAgentAccessEnabled ||
    isSystemCustomerServicePeer(target)
  ) return null;
  if (S.chatAssistLoadingPeers.has(target) && !force) return chatAssistEntry(target);
  const token = `${Date.now()}:${Math.random()}`;
  S.chatAssistRequestTokens.set(target, token);
  S.chatAssistLoadingPeers.add(target);
  if (target === String(S.activePeer || "")) refreshChatAgentAssistRegion();
  try {
    const { data, ok } = await api(
      `/api/agent/conversations/${encodeURIComponent(target)}/assist-status`,
      { timeout: 12000 }
    );
    if (!ok || data?.ok === false) {
      throw new Error(errorInfo(data, "联系人 Agent 状态加载失败").title);
    }
    if (S.chatAssistRequestTokens.get(target) !== token) return null;
    const status = data?.assist_status && typeof data.assist_status === "object" ? data.assist_status : null;
    const previousStatus = chatAssistEntry(target);
    if (
      status &&
      previousStatus &&
      chatAssistLatestSignature(previousStatus) !== chatAssistLatestSignature(status)
    ) {
      invalidateChatAssistSuggestion(target);
    }
    S.chatAssistByPeer.set(target, status || { error: "联系人 Agent 状态不可用" });
    return status;
  } catch (error) {
    if (S.chatAssistRequestTokens.get(target) !== token) return null;
    S.chatAssistByPeer.set(target, {
      error: error?.message || "联系人 Agent 状态加载失败",
    });
    return null;
  } finally {
    if (S.chatAssistRequestTokens.get(target) === token) {
      S.chatAssistLoadingPeers.delete(target);
      if (target === String(S.activePeer || "")) refreshChatAgentAssistRegion();
    }
  }
}

function chatAgentAssistContentHtml() {
  const peer = String(S.activePeer || "");
  const loading = S.chatAssistLoadingPeers.has(peer);
  const generating = S.chatAssistGeneratingPeers.has(peer);
  const busy = loading || generating;
  const status = chatAssistEntry(peer);
  const suggestion = chatAssistSuggestion(peer);
  if (!status) {
    return `<div class="chat-agent-assist-loading">${loading ? "正在读取聊天建议状态" : "聊天建议状态尚未加载"}<button type="button" data-action="reload-chat-agent-assist">重新加载</button></div>`;
  }
  if (status.error) {
    return `<div class="chat-agent-assist-loading is-error"><span>${esc(status.error)}</span><button type="button" data-action="reload-chat-agent-assist">重试</button></div>`;
  }
  const policy = status.policy || {};
  const capabilities = status.capabilities || {};
  const stage = String(status.relationship_stage || "new");
  const risk = String(status.risk_boundary || "");
  const addressTerms = Array.isArray(policy.allow_address_terms) ? policy.allow_address_terms : [];
  const canSuggest = capabilities.can_suggest === true && !busy;
  const suggestionReady = Boolean(suggestion?.text);
  const suggestionState = suggestionReady
    ? suggestion.accepted
      ? "建议已采用，可继续修改后发送"
      : suggestion.applied
        ? "建议已写入输入框，请检查或修改后再发送"
        : "建议已生成，点击采用后写入输入框"
    : risk
      ? `当前消息涉及${CHAT_ASSIST_RISK_LABELS[risk] || "人工处理边界"}，不会自动发送`
      : capabilities.runner_ready
        ? "建议只会写入输入框，不会直接发送"
        : "请先在社交 Agent 中启用并测试模型连接";
  return `<div class="chat-agent-assist-head"><div><strong>聊天建议</strong><span>关系阶段：${esc(
    CHAT_ASSIST_STAGE_LABELS[stage] || stage
  )} · 上下文 ${Math.max(0, Number(status.context_message_count || 0))} 条</span></div></div>
    <div class="chat-agent-assist-meta"><span>称呼白名单：${esc(addressTerms.join("、") || "无")}</span><span>${esc(suggestionState)}</span></div>
    <div class="chat-agent-assist-actions" role="group" aria-label="聊天建议操作">
      <button type="button" data-action="generate-chat-agent-suggestion" ${canSuggest ? "" : "disabled"}>${generating ? "正在生成" : "生成建议"}</button>
      <button type="button" data-action="rewrite-chat-agent-suggestion" ${canSuggest && suggestionReady ? "" : "disabled"}>换一种表达</button>
      <button type="button" data-action="adopt-chat-agent-suggestion" ${suggestionReady && !suggestion.accepted ? "" : "disabled"}>采用</button>
      <button type="button" data-action="dismiss-chat-agent-suggestion" ${suggestionReady ? "" : "disabled"}>不回复</button>
    </div>`;
}

function chatAgentAssistHtml() {
  if (
    !S.aiAgentAccessEnabled ||
    !S.aiAgentChatSuggestionsEnabled ||
    !S.activePeer ||
    isSystemCustomerServicePeer(S.activePeer)
  ) return "";
  return `<section class="chat-agent-assist" data-chat-agent-assist data-peer="${esc(
    S.activePeer
  )}" aria-label="聊天建议">${chatAgentAssistContentHtml()}</section>`;
}

async function generateChatAgentSuggestion(peer, { rewrite = false } = {}) {
  const target = String(peer || "").trim();
  if (!target) throw new Error("当前会话不可用");
  if (!S.aiAgentChatSuggestionsEnabled) throw new Error("聊天建议已关闭");
  const previous = chatAssistSuggestion(target);
  const activeAtStart = target === String(S.activePeer || "");
  const inputAtStart = activeAtStart ? $("im-text") : null;
  const sourceDraft = activeAtStart
    ? String(inputAtStart?.value ?? S.imComposerDraft)
    : String(S.imComposerDrafts.get(target) || "");
  if (activeAtStart) setChatComposerDraft(sourceDraft);
  const sourceDraftRevision = Number(S.imComposerDraftRevisions.get(target) || 0);
  const previousDraft = rewrite
    ? String(previous?.previousDraft ?? sourceDraft)
    : sourceDraft;
  S.chatAssistGeneratingPeers.add(target);
  if (target === String(S.activePeer || "")) refreshChatAgentAssistRegion();
  try {
    const { data, ok } = await api(
      `/api/agent/conversations/${encodeURIComponent(target)}/suggest`,
      {
        method: "POST",
        body: JSON.stringify({
          idempotency_key: newAgentIdempotencyKey(),
          objective: rewrite
            ? "换一种更自然、简洁的表达，仍然直接承接对方最新消息"
            : "直接承接对方最新消息，生成一条自然、简洁的回复建议",
        }),
        timeout: 90000,
      }
    );
    if (!ok || data?.ok === false) {
      throw new Error(errorInfo(data, "回复建议生成失败").title);
    }
    if (!S.aiAgentChatSuggestionsEnabled) return "";
    const draft = String(data?.draft || "").trim();
    if (!draft) throw new Error("模型没有生成可用建议");
    if (data?.assist_status && typeof data.assist_status === "object") {
      S.chatAssistByPeer.set(target, data.assist_status);
    }
    const generatedSuggestion = {
      text: draft,
      runId: String(data?.run_id || ""),
      accepted: false,
      applied: false,
      previousDraft,
    };
    S.chatAssistSuggestions.set(target, generatedSuggestion);
    const visibleInput = $("im-text");
    const sourceDraftUnchanged =
      target === String(S.activePeer || "") &&
      Number(S.imComposerDraftRevisions.get(target) || 0) === sourceDraftRevision &&
      String(S.imComposerDrafts.get(target) || "") === sourceDraft &&
      String(visibleInput?.value ?? S.imComposerDraft) === sourceDraft;
    if (sourceDraftUnchanged) {
      setChatComposerDraft(draft);
      S.chatAssistSuggestions.set(target, {
        ...generatedSuggestion,
        applied: true,
      });
      if (visibleInput) {
        visibleInput.value = draft;
        syncChatComposerInput(visibleInput);
        if (!S.imVoiceMode) visibleInput.focus({ preventScroll: true });
      }
    }
    if (rewrite && previous?.runId) {
      void reportChatAgentSuggestionFeedback(target, previous, "rewritten");
    }
    return draft;
  } finally {
    S.chatAssistGeneratingPeers.delete(target);
    if (target === String(S.activePeer || "")) refreshChatAgentAssistRegion();
  }
}

function chatComposerHtml() {
  const recording = S.imRecordingState;
  const recordingAvailability = voiceRecordingAvailability();
  const voiceMode = S.imVoiceMode && recordingAvailability.available;
  const richMessageActionsAvailable = S.messagePolicyReady;
  return `<form class="chat-composer${voiceMode ? " voice-mode" : ""}${recording?.active ? " is-recording" : ""}${
    S.imComposerPanel ? " panel-open" : ""
  }" data-form="im-send"><input type="hidden" name="peer" value="${esc(
    S.activePeer
  )}" />${chatAgentAssistHtml()}${chatComposerQuoteHtml()}<div class="chat-compose-main">
      <button type="button" class="chat-tool-button chat-voice-toggle${voiceMode ? " on" : ""}" data-action="toggle-chat-voice" ${
        recordingAvailability.available ? "" : "disabled"
      } title="${esc(recordingAvailability.reason)}" aria-pressed="${voiceMode ? "true" : "false"}">${
        voiceMode ? "键盘" : "语音"
      }</button>
      <div class="chat-compose-field">
        <label class="sr-only" for="im-text">消息</label>
        <textarea class="ui-scrollbar" id="im-text" name="text" rows="1" autocomplete="off" enterkeyhint="enter" placeholder="输入消息" aria-keyshortcuts="Control+Enter" required>${esc(
          S.imComposerDraft
        )}</textarea>
        <button type="button" class="chat-record-button${recording?.active ? " is-recording" : ""}${
          recording?.cancel ? " is-canceling" : ""
        }" data-action="record-voice" ${recordingAvailability.available ? "" : "disabled"} title="${esc(
          recordingAvailability.reason
        )}">${recording?.active ? (recording.cancel ? "松手取消" : "松手发送") : "按住说话"}</button>
      </div>
      ${
        richMessageActionsAvailable
          ? `<button type="button" class="chat-tool-button chat-more-toggle${S.imComposerPanel === "more" ? " on" : ""}" data-action="toggle-chat-panel" data-panel="more" aria-expanded="${
              S.imComposerPanel === "more" ? "true" : "false"
            }">更多</button>`
          : ""
      }
      <button type="submit" class="btn primary chat-send-button" title="按 Ctrl+回车 或 Cmd+回车 发送" ${
        S.imConnecting ? "disabled" : ""
      }>发送</button>
    </div>
    <div class="chat-record-status${recording?.active ? " is-active" : ""}" id="im-record-status" aria-live="polite" ${
      recording?.active ? "" : "hidden"
    }>${
      recording?.active
        ? recording.cancel
          ? "松手取消"
          : `正在录音 ${Math.floor(recording.elapsed || 0)} 秒，上滑取消`
        : ""
    }</div>
    ${chatComposerPanelHtml()}
    <input class="sr-only" type="file" id="im-file-image" data-chat-upload="image" accept=".jpg,.jpeg,.png,.gif,.webp,.avif,image/jpeg,image/png,image/gif,image/webp,image/avif" multiple />
    <input class="sr-only" type="file" id="im-file-video" data-chat-upload="video" accept=".mp4,.mov,.webm,video/mp4,video/quicktime,video/webm" />
    <input class="sr-only" type="file" id="im-file-file" data-chat-upload="file" />
    <input class="sr-only" type="file" id="im-file-flash" data-chat-upload="flash" accept=".jpg,.jpeg,.png,.gif,.webp,.avif,image/jpeg,image/png,image/gif,image/webp,image/avif" />
  </form>`;
}

function chatPaneHtml() {
  const expandListButton = S.conversationListCollapsed
    ? '<button type="button" class="utility-btn conversation-expand-toggle" data-action="toggle-conversation-list" aria-expanded="false" aria-label="横向展开聊天列表" title="横向展开聊天列表">展开聊天列表</button>'
    : "";
  if (!S.activePeer) {
    const startHint = S.proactivePrivateMessageEnabled
      ? "也可以从通讯录、访客或资料页主动发起私信。"
      : "也可以从好友列表打开聊天，或先完成一次在线或同城匹配。";
    const startAction = S.proactivePrivateMessageEnabled
      ? '<button type="button" class="btn primary small" data-action="social-open-tab" data-tab="friends">打开通讯录</button>'
      : '<button type="button" class="btn primary small" data-route="match">开始匹配</button>';
    return `<div class="chat-placeholder"><div><strong>选择一段聊天</strong><span>${
      S.conversationListCollapsed ? "展开聊天列表后选择最近会话。" : "在左侧打开最近会话。"
    }${startHint}</span><div class="chat-placeholder-actions">${expandListButton}${startAction}</div></div></div>`;
  }
  const conversation = activeConversation() || {};
  const canSendPrivateMessage = canStartPrivateChat(S.activePeer);
  const displayName = esc(S.activePeerName || `用户 ${S.activePeer}`);
  return `<div class="chat-head"><button type="button" class="utility-btn mobile-only" data-action="close-conversation">返回</button>${expandListButton}<div class="chat-head-copy"><h2 title="${displayName}">${displayName}</h2><p class="chat-peer-presence">${presenceBadgeHtml(
    S.activePeer,
    { ...(conversation.user || {}), ...conversation },
    "presence-compact",
    true
  )}</p></div><div class="chat-head-actions"><button type="button" class="utility-btn" data-action="open-conversation-message-search" aria-label="查找聊天记录" title="查找聊天记录"><span>查找<span class="chat-action-detail">聊天记录</span></span></button><button type="button" class="utility-btn" data-action="export-chat-record" aria-label="导出聊天记录" title="导出聊天记录"><span>导出<span class="chat-action-detail">聊天记录</span></span></button><button type="button" class="utility-btn chat-profile" data-action="open-profile" data-uid="${esc(
    S.activePeer
  )}">资料</button></div></div>
    ${chatStatusBannerHtml()}
    <div class="chat-log ui-scrollbar" id="im-log" aria-live="polite">${chatLogHtml()}</div>
    <button type="button" class="chat-jump-latest" data-chat-jump-latest data-action="scroll-chat-bottom" hidden>回到底部</button>
    ${
      isSystemCustomerServicePeer(S.activePeer)
        ? '<div class="chat-readonly-notice">系统客服消息无需回复</div>'
        : canSendPrivateMessage
          ? chatComposerHtml()
          : '<div class="chat-readonly-notice">该私信入口需要管理员授权；成为好友或匹配成功后可以继续聊天</div>'
    }`;
}

function renderConversationList(list) {
  const nextHtml = conversationListHtml();
  if (CONVERSATION_LIST_RENDER_HTML.get(list) === nextHtml) return false;
  const previousAvatars = new Map();
  const pendingAvatarSwaps = [];
  list.querySelectorAll("[data-conversation-item][data-uid]").forEach((item) => {
    const peer = String(item.dataset.uid || "");
    const avatar = item.querySelector(".conversation-card > .avatar");
    const image = avatar?.querySelector("img[data-avatar-image]");
    const src = image?.getAttribute("src") || "";
    if (!peer || !avatar || !src) return;
    if (image.complete && image.naturalWidth > 0) avatar.classList.remove("avatar-loading");
    previousAvatars.set(peer, { avatar, src });
  });

  const template = document.createElement("template");
  template.innerHTML = nextHtml;

  template.content.querySelectorAll("[data-conversation-item][data-uid]").forEach((item) => {
    const previous = previousAvatars.get(String(item.dataset.uid || ""));
    const nextAvatar = item.querySelector(".conversation-card > .avatar");
    const nextImage = nextAvatar?.querySelector("img[data-avatar-image]");
    const nextSrc = nextImage?.getAttribute("src") || "";
    if (!previous || !nextAvatar || !nextSrc) return;
    if (previous.src === nextSrc) {
      const nextImage = nextAvatar.querySelector("img[data-avatar-image]");
      const nextFallback = String(nextImage?.dataset?.avatarFallback || "").trim();
      const previousImage = previous.avatar.querySelector("img[data-avatar-image]");
      if (previousImage) {
        if (nextFallback) previousImage.dataset.avatarFallback = nextFallback;
        else previousImage.removeAttribute("data-avatar-fallback");
      }
      delete previous.avatar.dataset.pendingAvatarSrc;
      nextAvatar.replaceWith(previous.avatar);
      return;
    }
    previous.avatar.dataset.pendingAvatarSrc = nextSrc;
    nextAvatar.replaceWith(previous.avatar);
    pendingAvatarSwaps.push({ currentAvatar: previous.avatar, nextAvatar, nextImage, nextSrc });
  });
  list.replaceChildren(template.content);
  CONVERSATION_LIST_RENDER_HTML.set(list, nextHtml);
  pendingAvatarSwaps.forEach(scheduleConversationAvatarSwap);
  return true;
}

function scheduleConversationAvatarSwap({ currentAvatar, nextAvatar, nextImage, nextSrc }) {
  const loader = new Image();
  const peer = String(
    currentAvatar.closest?.("[data-conversation-item][data-uid]")?.dataset?.uid || ""
  ).trim();
  let settled = false;
  const finish = () => {
    if (settled) return;
    settled = true;
    const reveal = () => {
      if (
        !currentAvatar.isConnected ||
        currentAvatar.dataset.pendingAvatarSrc !== nextSrc
      ) {
        return;
      }
      loader.dataset.avatarImage = "";
      const fallback = String(nextImage?.dataset?.avatarFallback || "").trim();
      if (fallback) loader.dataset.avatarFallback = fallback;
      nextImage.replaceWith(loader);
      delete currentAvatar.dataset.pendingAvatarSrc;
      currentAvatar.replaceWith(nextAvatar);
      confirmConversationAvatar(peer, nextSrc);
    };
    if (typeof loader.decode === "function") {
      void loader.decode().catch(() => {}).then(reveal);
    } else {
      reveal();
    }
  };
  const fail = () => {
    if (settled) return;
    settled = true;
    if (currentAvatar.dataset.pendingAvatarSrc === nextSrc) {
      delete currentAvatar.dataset.pendingAvatarSrc;
    }
    const source = rememberFailedAvatarUrl(nextSrc);
    if (peer && source) invalidateConversationAvatar(peer, source);
    const fallback = mediaUrl(
      validAvatarValue(nextImage?.dataset?.avatarFallback || "")
    );
    if (fallback && currentAvatar.isConnected) {
      const currentImage = currentAvatar.querySelector("img[data-avatar-image]");
      if (currentImage) {
        currentImage.dataset.avatarFallbackUsed = "1";
        currentImage.removeAttribute("data-avatar-fallback");
        currentImage.src = fallback;
      }
    }
  };
  loader.alt = "";
  loader.loading = "eager";
  loader.decoding = "async";
  loader.fetchPriority = "high";
  loader.referrerPolicy = "no-referrer";
  loader.addEventListener("load", finish, { once: true });
  loader.addEventListener("error", fail, { once: true });
  loader.src = nextSrc;
  if (loader.complete) {
    if (loader.naturalWidth > 0) finish();
    else fail();
  }
}

function refreshMessageConversationRegion({
  focusComposer = false,
  refreshList = true,
  refreshPane = true,
} = {}) {
  if (S.route !== "msg") return false;
  const page = document.querySelector(".message-page");
  const layout = document.querySelector(".conversation-layout");
  const controls = document.querySelector("[data-conversation-list-controls]");
  const list = document.querySelector(".conversation-list");
  const pane = document.querySelector(".chat-pane");
  if (!page || !layout || !controls || !list || !pane) return false;
  const previousInput = refreshPane ? pane.querySelector("#im-text") : null;
  const previousPeer = String(previousInput?.closest('form[data-form="im-send"]')?.elements?.peer?.value || "");
  const preserveComposer = Boolean(previousInput && previousPeer === String(S.activePeer || ""));
  const previousSelectionStart = preserveComposer && Number.isInteger(previousInput.selectionStart)
    ? previousInput.selectionStart
    : null;
  const previousSelectionEnd = preserveComposer && Number.isInteger(previousInput.selectionEnd)
    ? previousInput.selectionEnd
    : previousSelectionStart;
  const restoreComposerFocus = preserveComposer && document.activeElement === previousInput;
  const reusableChatMedia = refreshPane ? captureReusableChatMedia(pane.querySelector("#im-log")) : [];
  if (preserveComposer) setChatComposerDraft(previousInput.value);
  page.classList.toggle("conversation-open", Boolean(S.activePeer));
  layout.classList.toggle("has-active", Boolean(S.activePeer));
  layout.classList.toggle("is-list-collapsed", S.conversationListCollapsed);
  document.body.classList.toggle("chat-conversation-open", Boolean(S.activePeer));
  if (refreshList) {
    const nextControlsHtml = conversationListControlsHtml();
    if (controls.innerHTML !== nextControlsHtml) controls.innerHTML = nextControlsHtml;
    renderConversationList(list);
  } else {
    list.querySelectorAll(".conversation-card").forEach((card) => {
      const active = String(card.dataset.uid || "") === String(S.activePeer || "");
      card.classList.toggle("on", active);
      if (active) card.querySelector(".unread-badge")?.remove();
    });
  }
  if (refreshPane) {
    pane.innerHTML = chatPaneHtml();
    restoreReusableChatMedia(pane.querySelector("#im-log"), reusableChatMedia);
    const nextInput = $("im-text");
    syncChatComposerInput(nextInput);
    if (nextInput && preserveComposer && previousSelectionStart !== null) {
      nextInput.setSelectionRange(
        Math.min(previousSelectionStart, nextInput.value.length),
        Math.min(previousSelectionEnd ?? previousSelectionStart, nextInput.value.length)
      );
      if (restoreComposerFocus && !S.imVoiceMode) nextInput.focus({ preventScroll: true });
    }
    scrollChatLogToBottom(pane.querySelector("#im-log"));
  }
  const count = document.querySelector("[data-conversation-count]");
  if (count) {
    const total = S.conversations.length;
    count.textContent = S.conversationBatchMode
      ? total
        ? `已选择 ${selectedConversationCount()} 项，共 ${total} 项`
        : "当前没有可选择的会话"
      : total
        ? `${total} 个最近会话`
        : "最近联系的人会显示在这里";
  }
  const collapseToggle = document.querySelector('[data-action="toggle-conversation-list"]');
  if (collapseToggle) {
    const expanded = !S.conversationListCollapsed;
    collapseToggle.textContent = expanded ? "收起" : "展开";
    collapseToggle.setAttribute("aria-expanded", String(expanded));
    collapseToggle.setAttribute("aria-label", expanded ? "横向收起聊天列表" : "横向展开聊天列表");
    collapseToggle.title = expanded ? "横向收起聊天列表" : "横向展开聊天列表";
  }
  if (focusComposer) $("im-text")?.focus({ preventScroll: true });
  void refreshVisiblePeerPresence();
  return true;
}

function syncChatComposerInput(input = $("im-text")) {
  if (!input) return false;
  const composer = input.closest(".chat-composer");
  const hasText = Boolean(String(input.value || "").trim());
  composer?.classList.toggle("has-text", hasText);
  const previousHeight = input.getBoundingClientRect().height;
  input.style.height = "auto";
  const computedMaxHeight = Number.parseFloat(window.getComputedStyle(input).maxHeight);
  const maxHeight = Number.isFinite(computedMaxHeight) ? computedMaxHeight : 120;
  const nextHeight = Math.min(Math.max(input.scrollHeight, 40), maxHeight);
  input.style.height = `${nextHeight}px`;
  input.style.overflowY = input.scrollHeight > maxHeight ? "auto" : "hidden";
  return Math.abs(previousHeight - nextHeight) > 1;
}

function setChatComposerDraft(value) {
  const next = String(value ?? "");
  if (next !== S.imComposerDraft) {
    S.imComposerDraft = next;
    S.imComposerDraftRevision += 1;
  }
  const peer = String(S.activePeer || "");
  if (peer) {
    const previousPeerDraft = String(S.imComposerDrafts.get(peer) || "");
    if (next) S.imComposerDrafts.set(peer, next);
    else S.imComposerDrafts.delete(peer);
    if (next !== previousPeerDraft) {
      S.imComposerDraftRevisions.set(peer, Number(S.imComposerDraftRevisions.get(peer) || 0) + 1);
    }
  }
  return next;
}

function consumeSubmittedChatDraft(
  peer,
  submittedDraft,
  submittedDraftRevision,
  submittedPeerDraftRevision,
  { keepFocus = true } = {}
) {
  const input = $("im-text");
  const draftUnchanged =
    String(S.activePeer || "") === peer &&
    S.imComposerDraftRevision === submittedDraftRevision &&
    String(input?.value ?? S.imComposerDraft) === submittedDraft;
  const storedPeerDraftUnchanged =
    Number(S.imComposerDraftRevisions.get(peer) || 0) === submittedPeerDraftRevision &&
    String(S.imComposerDrafts.get(peer) || "") === submittedDraft;
  const visiblePeerDraftUnchanged =
    storedPeerDraftUnchanged &&
    String(S.activePeer || "") === peer &&
    String(input?.value ?? S.imComposerDraft) === submittedDraft;
  const clearVisibleDraft = draftUnchanged || visiblePeerDraftUnchanged;
  if (clearVisibleDraft) {
    setChatComposerDraft("");
  } else if (storedPeerDraftUnchanged) {
    S.imComposerDrafts.delete(peer);
    S.imComposerDraftRevisions.set(peer, submittedPeerDraftRevision + 1);
  }
  if (input && clearVisibleDraft) {
    input.value = "";
    syncChatComposerInput(input);
    if (keepFocus) input.focus({ preventScroll: true });
  }
  return clearVisibleDraft;
}

function restoreChatComposerDraft(peer) {
  const target = String(peer || "");
  const next = target ? String(S.imComposerDrafts.get(target) || "") : "";
  if (next !== S.imComposerDraft) {
    S.imComposerDraft = next;
    S.imComposerDraftRevision += 1;
  }
  return next;
}

function setChatMessageQuote(value, peer = S.activePeer) {
  const target = String(peer || "").trim();
  const quote = normalizeMessageQuote(value);
  if (!target || !quote) return clearChatMessageQuote(target);
  S.imQuoteDrafts.set(target, quote);
  if (target === String(S.activePeer || "")) S.imQuote = quote;
  return quote;
}

function clearChatMessageQuote(peer = S.activePeer) {
  const target = String(peer || "").trim();
  if (target) S.imQuoteDrafts.delete(target);
  if (!target || target === String(S.activePeer || "")) S.imQuote = null;
  return null;
}

function restoreChatMessageQuote(peer) {
  const target = String(peer || "").trim();
  S.imQuote = target ? normalizeMessageQuote(S.imQuoteDrafts.get(target)) : null;
  if (target && !S.imQuote) S.imQuoteDrafts.delete(target);
  return S.imQuote;
}

function sdkMessageNeedsReadReceipt(entry) {
  const message = entry?.rawMessage;
  if (!message || entry?.type === "mine" || entry?.revoked) return false;
  return optionalReadState(
    message.needReadReceipt ??
      message.need_read_receipt ??
      message.isNeedReadReceipt ??
      message.readReceiptInfo?.needReadReceipt ??
      message.read_receipt_info?.need_read_receipt
  ) === true;
}

function sdkMessageReadReceiptReport(entry) {
  if (!sdkMessageNeedsReadReceipt(entry)) return null;
  const message = entry.rawMessage;
  const from = String(
    message.from ?? message.from_user_id ?? message.fromUserId ?? message.From_Account ?? ""
  ).trim();
  const to = String(
    message.to ?? message.to_user_id ?? message.toUserId ?? message.To_Account ?? ""
  ).trim();
  const sequence = Number(message.sequence ?? message.MsgSeq ?? message.msgSeq ?? entry.sequence ?? 0);
  const random = Number(
    message.random ??
      message.MsgRandom ??
      message.msgRandom ??
      message.messageRandom ??
      entry.messageRandom ??
      timMessageRandom(message) ??
      0
  );
  const receiptEpoch = (value) => {
    const numeric = Number(value || 0);
    if (!Number.isFinite(numeric) || numeric <= 0) return 0;
    return numeric >= 1e12 ? Math.trunc(numeric / 1000) : Math.trunc(numeric);
  };
  const time = receiptEpoch(message.time ?? message.MsgTime ?? message.MsgTimeStamp ?? entry.timestamp);
  const clientTime = receiptEpoch(
    message.clientTime ?? message.MsgClientTime ?? message.client_time ?? time
  );
  if (!from || !to || !Number.isInteger(sequence) || sequence <= 0 || !Number.isInteger(random) || random <= 0 || !time) {
    return null;
  }
  return {
    from,
    to,
    sequence,
    random,
    time,
    client_time: clientTime || time,
  };
}

function conversationReadReceiptReports(peer) {
  const target = String(peer || "").trim();
  if (!target) return [];
  return S.imMessages
    .filter((entry) => String(entry?.peer || "") === target)
    .map(sdkMessageReadReceiptReport)
    .filter(Boolean)
    .slice(-300);
}

async function reportSdkMessageReadReceipts(peer) {
  // Android TUIKit enables explicit per-message receipts by default. Clearing
  // the conversation unread count alone only emits the legacy C2C read report,
  // which does not update TUIKit's per-message "已读/未读" indicator.
  const target = String(peer || "").trim();
  const generation = S.sessionGeneration;
  const chat = S.chat;
  const requestIsCurrent = () => isCurrentAuthenticatedSession(generation) && S.chat === chat;
  if (
    !target ||
    !requestIsCurrent() ||
    !isVisibleActiveConversation(target) ||
    S.imMode !== "sdk" ||
    !S.chat ||
    typeof S.chat.sendMessageReadReceipt !== "function"
  ) {
    return false;
  }
  const candidates = S.imMessages.filter((entry) => {
    if (String(entry?.peer || "") !== target || !sdkMessageNeedsReadReceipt(entry)) return false;
    const key = messageIdentityKey(entry);
    return !S.sdkMessageReadReceiptPending.has(key) && !S.sdkMessageReadReceiptReported.has(key);
  });
  if (!candidates.length) return true;

  let synced = true;
  for (let offset = 0; offset < candidates.length; offset += 30) {
    if (!requestIsCurrent() || !isVisibleActiveConversation(target)) return false;
    const entries = candidates.slice(offset, offset + 30);
    const keys = entries.map(messageIdentityKey);
    keys.forEach((key) => S.sdkMessageReadReceiptPending.add(key));
    try {
      await withTimeout(
        Promise.resolve(chat.sendMessageReadReceipt(entries.map((entry) => entry.rawMessage))),
        8000,
        "同步逐条消息已读回执"
      );
      if (!requestIsCurrent()) return false;
      keys.forEach((key) => S.sdkMessageReadReceiptReported.add(key));
    } catch (error) {
      synced = false;
      console.info("[TIM read receipt]", error?.message || error);
    } finally {
      if (isCurrentAuthenticatedSession(generation)) {
        keys.forEach((key) => S.sdkMessageReadReceiptPending.delete(key));
      }
    }
  }
  return synced;
}

function scheduleSdkMessageReadReceipts(peer, delay = 80) {
  const target = String(peer || "").trim();
  if (!target) return;
  const previous = S.sdkMessageReadReceiptTimers.get(target);
  if (previous) clearTimeout(previous);
  const timer = setTimeout(() => {
    S.sdkMessageReadReceiptTimers.delete(target);
    void reportSdkMessageReadReceipts(target);
  }, Math.max(0, Number(delay) || 0));
  S.sdkMessageReadReceiptTimers.set(target, timer);
}

function reportConversationRead(peer) {
  const target = String(peer || "").trim();
  if (!target) return Promise.resolve(false);
  return runCrossTabOperation(
    `im-read-${archiveHash(target)}`,
    () => api("/api/im/read", {
      method: "POST",
      body: JSON.stringify({
        peer: target,
        receipt_messages: conversationReadReceiptReports(target),
      }),
      timeout: 7000,
    }).then((result) => requireApiSuccess(result, "消息已读状态暂时无法保存").data?.ok === true),
    { leaseMs: 3000 }
  );
}

async function reportConversationsRead(peers) {
  const targets = [
    ...new Set(
      (Array.isArray(peers) ? peers : [])
        .map((peer) => String(peer || "").trim())
        .filter(Boolean)
    ),
  ];
  if (!targets.length) return true;
  for (let offset = 0; offset < targets.length; offset += 100) {
    const batch = targets.slice(offset, offset + 100);
    const handled = await runCrossTabOperation(
      `im-read-batch-${archiveHash(batch.join("\u001f"))}`,
      async () => {
        const result = await api("/api/im/read", {
          method: "POST",
          body: JSON.stringify({ peers: batch, all: true }),
          timeout: 7000,
        });
        const { data } = requireApiSuccess(result, "消息已读状态暂时无法保存");
        return data?.ok === true;
      },
      { leaseMs: 3000 }
    );
    // Another tab owns this lease; its result is unknown to this tab. Do not
    // erase local unread badges until a durable read result is observed here.
    if (handled === null) return false;
    if (handled !== true) return false;
  }
  return true;
}

function isVisibleActiveConversation(peer) {
  const target = String(peer || "").trim();
  return Boolean(
    target && S.route === "msg" && String(S.activePeer || "") === target &&
    !document.hidden && !S.messageSearchOpen && !document.querySelector?.("dialog[open]") &&
    (typeof document.hasFocus !== "function" || document.hasFocus())
  );
}

function scheduleConversationReadReport(peer, delay = 400, fallbackUnread = 1) {
  const target = String(peer || "").trim();
  if (!target) return;
  const generation = S.sessionGeneration;
  const previous = S.conversationReadReportTimers.get(target);
  if (previous) clearTimeout(previous);
  const version = Number(S.conversationReadReportVersions.get(target) || 0) + 1;
  S.conversationReadReportVersions.set(target, version);
  const timer = setTimeout(async () => {
    if (!isCurrentAuthenticatedSession(generation)) return;
    S.conversationReadReportTimers.delete(target);
    const reported = await reportConversationRead(target).catch(() => false);
    if (
      !isCurrentAuthenticatedSession(generation) ||
      reported === true || S.conversationReadReportVersions.get(target) !== version
    ) return;
    // Do not leave an optimistic zero badge in place after a failed or
    // non-durable report. A later explicit open can retry the read operation.
    S.readConversationPeers.delete(target);
    S.readConversationSequences?.delete?.(target);
    if (typeof persistReadConversationPeers === "function") {
      persistReadConversationPeers();
    }
    S.conversations = S.conversations.map((item) => {
      if (conversationPeer(item) !== target) return item;
      const unread = Math.max(conversationUnreadCount(item), fallbackUnread);
      return { ...item, unread_count: unread, unread, unread_observed_at: Date.now() };
    });
    recalculateUnreadTotal();
    if (isVisibleActiveConversation(target)) toast("已读状态同步失败，请稍后重试", "error", 3600);
  }, Math.max(0, Number(delay) || 0));
  S.conversationReadReportTimers.set(target, timer);
}

function markConversationRead(peer) {
  const target = String(peer || "").trim();
  if (!isVisibleActiveConversation(target)) return false;
  const current = S.conversations.find((item) => conversationPeer(item) === target);
  const fallbackUnread = Math.max(1, conversationUnreadCount(current));
  const readWatermark =
    Math.max(
      conversationTimestamp(current),
      typeof latestLoadedPeerMessageTimestamp === "function"
        ? latestLoadedPeerMessageTimestamp(target)
        : 0,
      typeof conversationReadThroughTimestamp === "function"
        ? conversationReadThroughTimestamp(current)
        : 0
    ) || Date.now();
  const readSequence = Math.max(
    typeof conversationActivitySequence === "function" ? conversationActivitySequence(current) : 0,
    typeof latestLoadedPeerMessageSequence === "function" ? latestLoadedPeerMessageSequence(target) : 0
  );
  let seqUpdated = false;
  if (readSequence > 0) {
    const seqMap = S.readConversationSequences || (S.readConversationSequences = new Map());
    const prevSeq = Number(seqMap.get(target) || 0);
    if (readSequence > prevSeq) {
      seqMap.set(target, readSequence);
      seqUpdated = true;
    }
  }
  if (typeof rememberConversationReadThrough === "function") {
    const prevTs = Number(S.readConversationPeers.get(target) || 0);
    rememberConversationReadThrough(target, readWatermark);
    if (seqUpdated && readWatermark <= prevTs && typeof persistReadConversationPeers === "function") {
      persistReadConversationPeers();
    }
  } else {
    S.readConversationPeers.set(target, readWatermark);
  }
  S.conversations = S.conversations.map((item) =>
    conversationPeer(item) === target
      ? {
          ...item,
          unread_count: 0,
          unread: 0,
          unread_observed_at: Date.now(),
          unread_authoritative: true,
        }
      : item
  );
  recalculateUnreadTotal();
  if (S.imMode === "sdk" && S.chat && typeof S.chat.setMessageRead === "function") {
    const conversationID = current?.conversation_id || `C2C${target}`;
    // TIM's SDK receipt is a compatibility side effect, not proof that JD's
    // authoritative unread counter was cleared.
    void Promise.resolve().then(() => S.chat.setMessageRead({ conversationID })).catch(() => {});
  }
  scheduleSdkMessageReadReceipts(target);
  scheduleConversationReadReport(target, 400, fallbackUnread);
  return true;
}

function refreshChatComposerKeepingText({ focus = false } = {}) {
  const previousInput = $("im-text");
  const value = previousInput?.value ?? S.imComposerDraft;
  setChatComposerDraft(value);
  const selectionStart = Number.isInteger(previousInput?.selectionStart) ? previousInput.selectionStart : value.length;
  const selectionEnd = Number.isInteger(previousInput?.selectionEnd) ? previousInput.selectionEnd : selectionStart;
  refreshMessageConversationRegion({ refreshList: false, refreshPane: true });
  const input = $("im-text");
  if (input) {
    input.value = value;
    input.setSelectionRange(Math.min(selectionStart, value.length), Math.min(selectionEnd, value.length));
    syncChatComposerInput(input);
    if (focus) input.focus({ preventScroll: true });
  }
}

function refreshChatComposerQuote({ focus = false } = {}) {
  const composer = document.querySelector(".chat-composer");
  if (!composer) return false;
  composer.querySelector(".chat-compose-quote")?.remove();
  const main = composer.querySelector(".chat-compose-main");
  const quoteHtml = chatComposerQuoteHtml();
  if (main && quoteHtml) main.insertAdjacentHTML("beforebegin", quoteHtml);
  if (focus && !S.imVoiceMode) $("im-text")?.focus({ preventScroll: true });
  return true;
}

function closeChatComposerPanelForKeyboard() {
  if (!S.imComposerPanel) return false;
  S.imComposerPanel = "";
  document.querySelector(".chat-composer-panel")?.remove();
  document.querySelectorAll('[data-action="toggle-chat-panel"]').forEach((button) => {
    button.classList.remove("on");
    button.setAttribute("aria-expanded", "false");
  });
  return true;
}

function updateLocalMessage(id, patch) {
  const requestedId = String(id || "").trim();
  const requestedClientId =
    typeof patch === "object" && patch
      ? String(patch.clientMessageId || patch.client_message_id || "").trim()
      : "";
  const index = S.imMessages.findIndex((entry) => {
    if (requestedId && String(entry.id || "") === requestedId) return true;
    return Boolean(
      requestedClientId &&
        String(entry.clientMessageId || entry.client_message_id || "") === requestedClientId
    );
  });
  if (index < 0) return null;
  const current = S.imMessages[index];
  const next = typeof patch === "function" ? patch(current) : { ...current, ...patch };
  S.imMessages[index] = next;
  if (next.peer) mergePeerMessages(next.peer, []);
  const merged =
    findChatMessageByIdentity(
      next.id,
      next.messageRandom || timMessageRandom(next),
      next.sequence || timMessageSequence(next),
      next.peer
    ) ||
    findChatMessageByClientMessageId(next.clientMessageId || next.client_message_id, next.peer) ||
    next;
  if (!refreshChatMessageEntry(merged, { previousEntry: current })) refreshChatLog();
  return merged;
}

function appendLocalMessage(entry) {
  if (entry?.peer) mergePeerMessages(entry.peer, [entry]);
  else {
    S.imMessages.push(entry);
    trimChatMessages(500);
  }
  const merged = entry?.peer
    ? findChatMessageByIdentity(
        entry.id,
        entry.messageRandom || timMessageRandom(entry),
        entry.sequence || timMessageSequence(entry),
        entry.peer
      ) ||
      findChatMessageByClientMessageId(entry.clientMessageId || entry.client_message_id, entry.peer) ||
      entry
    : entry;
  if (!refreshChatMessageEntry(merged, { forceBottom: true })) refreshChatLog({ forceBottom: true });
  return merged;
}

function messageTimestampMs(entry) {
  const numeric = Number(entry?.timestamp || 0);
  if (!Number.isFinite(numeric) || numeric <= 0) return 0;
  return String(Math.trunc(numeric)).length === 10 ? numeric * 1000 : numeric;
}

function revokeActionInfo(entry) {
  if (isWebLocalCanonicalMessage(entry)) return null;
  const eligible =
    entry &&
    entry.type === "mine" &&
    entry.id &&
    !entry.revoked &&
    entry.delivery !== "sending" &&
    entry.delivery !== "pending" &&
    entry.delivery !== "unconfirmed" &&
    entry.delivery !== "failed";
  if (!eligible) return null;
  const hasSdkMessage = Boolean(entry.rawMessage);
  const hasRestKey = Boolean(entry.msgKey);
  if (!hasSdkMessage && !hasRestKey) return null;
  const timestamp = messageTimestampMs(entry);
  const age = timestamp ? Math.max(0, Date.now() - timestamp) : 0;
  const outsideDefaultWindow = Boolean(timestamp && age > MESSAGE_REVOKE_DEFAULT_WINDOW_MS);
  if (!outsideDefaultWindow) {
    const remaining = timestamp
      ? Math.max(0, Math.ceil((MESSAGE_REVOKE_DEFAULT_WINDOW_MS - age) / 1000))
      : 0;
    return {
      label: "撤回",
      title: remaining
        ? `客户端默认撤回时限还剩约 ${remaining} 秒；实际时限以服务端配置为准`
        : "实际撤回时限以服务端配置为准",
      outsideDefaultWindow,
      hasRestKey,
    };
  }
  if (hasRestKey) {
    return {
      label: "服务端撤回",
      title: "已超过客户端默认 2 分钟，将通过服务端尝试撤回；消息需仍在漫游存储期内",
      outsideDefaultWindow,
      hasRestKey,
    };
  }
  return {
    label: "尝试撤回",
    title: "已超过客户端默认 2 分钟；若服务端延长了时限，仍可能撤回成功",
    outsideDefaultWindow,
    hasRestKey,
  };
}

function recalledMessageText(entry) {
  if (!entry || entry.kind !== "text") return "";
  return String(entry.recalledText || entry.text || "");
}

function canEditRevokedMessage(entry) {
  return Boolean(
    entry &&
      entry.type === "mine" &&
      entry.revoked &&
      recalledMessageText(entry).trim() &&
      !isSystemCustomerServicePeer(entry.peer)
  );
}

function releaseMessageLocalMedia(entry) {
  const media = entry?.media || {};
  [media.url, media.thumbnail, media.poster].forEach((url) => revokeChatObjectUrl(url));
}

function updateConversationPreviewFromMessages(peer) {
  const target = String(peer || "");
  const conversation = S.conversations.find((item) => conversationPeer(item) === target);
  if (!conversation) return;
  const messages = S.imMessages
    .filter((entry) => String(entry.peer || "") === target && entry.type !== "system")
    .sort(compareMessageOrder);
  const latest = messages[messages.length - 1];
  if (!latest) return;
  conversation.last_message = messagePreview(latest);
  conversation.content = conversation.last_message;
  conversation.preview_timestamp = Number(latest.timestamp || 0);
  conversation.preview_sequence = latest.sequence || "";
  conversation.preview_source = latest.source || "message";
  conversation.preview_authoritative = true;
  conversation.preview_timestamp_inferred = false;
  conversation.preview_stale = false;
}

function markLocalMessageRevoked(entry, serverEntry = null) {
  if (!entry) return null;
  releaseMessageLocalMedia(entry);
  const next = {
    ...entry,
    ...(serverEntry || {}),
    id: serverEntry?.id || entry.id,
    msgKey: serverEntry?.msgKey || entry.msgKey || "",
    rawMessage: serverEntry?.rawMessage || entry.rawMessage || null,
    recalledText:
      serverEntry?.recalledText ||
      entry.recalledText ||
      (entry.kind === "text" ? String(entry.text || "") : ""),
    text: "",
    media: {},
    flashId: "",
    revoked: true,
    delivery: "sent",
    progress: 1,
    preview: "[消息已撤回]",
  };
  const index = S.imMessages.indexOf(entry);
  if (index >= 0) S.imMessages[index] = next;
  updateConversationPreviewFromMessages(next.peer);
  if (!refreshChatMessageEntry(next)) refreshChatLog();
  refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
  return next;
}

function findRevocableMessage(id, peer = S.activePeer) {
  const messageID = String(id || "");
  const target = String(peer || "");
  return (
    S.imMessages.find(
      (entry) =>
        entry.type === "mine" &&
        String(entry.peer || "") === target &&
        String(entry.id || "") === messageID
    ) || null
  );
}

function findChatMessage(id, peer = S.activePeer) {
  const messageID = String(id || "");
  const target = String(peer || "");
  return (
    S.imMessages.find(
      (entry) => String(entry.peer || "") === target && String(entry.id || "") === messageID
    ) || null
  );
}

function findChatMessageByIdentity(id, messageRandom, messageSequence = "", peer = S.activePeer) {
  const messageID = String(id || "").trim();
  const random = String(messageRandom || "").trim();
  const sequence = String(messageSequence || "").trim();
  const target = String(peer || "");
  return (
    S.imMessages.find((entry) => {
      if (String(entry.peer || "") !== target) return false;
      if (messageID && String(entry.id || "") === messageID) return true;
      if (random && String(entry.messageRandom || timMessageRandom(entry) || "") === random) return true;
      return Boolean(sequence && String(entry.sequence || timMessageSequence(entry) || "") === sequence);
    }) || null
  );
}

function findChatMessageByClientMessageId(clientMessageId, peer = S.activePeer) {
  const clientID = String(clientMessageId || "").trim();
  const target = String(peer || "");
  if (!clientID) return null;
  return (
    S.imMessages.find(
      (entry) =>
        String(entry.peer || "") === target &&
        String(entry.clientMessageId || entry.client_message_id || "") === clientID
    ) || null
  );
}

function quoteChatMessage(id, messageRandom = "") {
  const entry = findChatMessageByIdentity(id, messageRandom);
  if (!canQuoteChatMessage(entry)) throw new Error("这条消息当前无法引用");
  const quote = messageQuoteSnapshot(entry);
  if (!quote) throw new Error("无法生成这条消息的引用摘要");
  setChatMessageQuote(quote, entry.peer);
  S.imComposerPanel = "";
  S.imVoiceMode = false;
  const composer = document.querySelector(".chat-composer");
  composer?.classList.remove("voice-mode", "panel-open");
  composer?.querySelector(".chat-composer-panel")?.remove();
  composer?.querySelectorAll('[data-action="toggle-chat-panel"]').forEach((button) => {
    button.classList.remove("on");
    button.setAttribute("aria-expanded", "false");
  });
  const voiceToggle = composer?.querySelector('[data-action="toggle-chat-voice"]');
  if (voiceToggle) {
    voiceToggle.classList.remove("on");
    voiceToggle.setAttribute("aria-pressed", "false");
    voiceToggle.textContent = "语音";
  }
  refreshChatComposerQuote({ focus: true });
  return quote;
}

function findQuotedMessage(quote, peer = S.activePeer) {
  const normalized = normalizeMessageQuote(quote);
  if (!normalized) return null;
  return findChatMessageByIdentity(
    normalized.message_id,
    normalized.message_random,
    normalized.message_sequence,
    peer
  );
}

async function jumpToQuotedMessage(quote) {
  const normalized = normalizeMessageQuote(quote);
  if (!normalized) throw new Error("引用信息不完整");
  let entry = findQuotedMessage(normalized);
  if (!entry && S.activePeer) {
    await loadConversationMessages(S.activePeer, { force: true });
    entry = findQuotedMessage(normalized);
  }
  if (!entry) {
    toast("原消息不在当前已加载的记录中", "error", 3200);
    return false;
  }
  if (ensureChatMessageRenderWindowIncludes(entry)) {
    refreshChatLog({ suppressBottom: true });
  }
  const rows = [...document.querySelectorAll("#im-log .chat-message-row")];
  const target = rows.find((row) => {
    if (normalized.message_id && row.dataset.messageId === normalized.message_id) return true;
    if (normalized.message_random && row.dataset.messageRandom === normalized.message_random) return true;
    return Boolean(normalized.message_sequence && row.dataset.messageSequence === normalized.message_sequence);
  });
  if (!target) return false;
  cancelChatLogAutoScroll(target.closest("#im-log"));
  target.classList.remove("is-quote-target");
  void target.offsetWidth;
  target.classList.add("is-quote-target");
  target.scrollIntoView({ behavior: "smooth", block: "center" });
  setTimeout(() => target.classList.remove("is-quote-target"), 1800);
  return true;
}

async function retryFailedChatMessage(id) {
  const entry = findChatMessage(id);
  if (!canRetryFailedChatMessage(entry)) throw new Error("这条消息没有可用的重试数据");
  if (entry.kind === "text") {
    const conversation = S.conversations.find((item) => conversationPeer(item) === entry.peer) || {};
    return sendTextMessage(entry.peer, entry.text, {
      retryMessageId: entry.id,
      peerName: conversation.nickname || conversation.peer_name || conversation.user?.nickname || `用户 ${entry.peer}`,
      quote: entry.quote,
    });
  }
  if (entry.kind === "flash") {
    return sendFlashPhoto(entry.retryFile, { retryMessageId: entry.id, peer: entry.peer });
  }
  if (entry.kind === "face") {
    return sendChatSticker(entry.payload?.index, entry.payload?.data, { retryMessageId: entry.id });
  }
  return sendTimMediaFile(entry.kind, entry.retryFile, {
    ...(entry.retryMeta || {}),
    peer: entry.peer,
    retryMessageId: entry.id,
    localUrl: entry.media?.url || entry.retryMeta?.localUrl || "",
  });
}

async function revokeChatMessage(id) {
  const entry = findRevocableMessage(id);
  const actionInfo = revokeActionInfo(entry);
  if (!entry || !actionInfo) throw new Error("这条消息当前无法撤回");
  if (!window.confirm("确认撤回这条消息？")) return false;

  const attempts = actionInfo.outsideDefaultWindow && entry.msgKey ? ["rest", "sdk"] : ["sdk", "rest"];
  const errors = [];
  for (const mode of attempts) {
    if (mode === "sdk") {
      if (!(entry.rawMessage && S.imMode === "sdk" && S.chat && typeof S.chat.revokeMessage === "function")) {
        continue;
      }
      try {
        await withTimeout(Promise.resolve(S.chat.revokeMessage(entry.rawMessage)), 12000, "撤回消息");
        const revoked = markLocalMessageRevoked(entry);
        archiveMessageBestEffort(revoked, "outgoing");
        toast("消息已撤回");
        return true;
      } catch (error) {
        errors.push(error);
      }
      continue;
    }
    if (!entry.msgKey) continue;
    try {
      const { data } = await api("/api/im/rest/revoke", {
        method: "POST",
        body: JSON.stringify({ to: entry.peer, msg_key: entry.msgKey }),
        timeout: 15000,
      });
      if (!data?.ok) {
        const info = errorInfo(data, "撤回失败");
        const errorCode = Number(data?.error_code || data?.code || 0);
        const detail =
          errorCode === 20022
            ? "消息不存在或已不在漫游存储期内"
            : info.detail || data?.error_info;
        throw new Error([info.title, detail].filter(Boolean).join(" · "));
      }
      const revoked = markLocalMessageRevoked(entry);
      archiveMessageBestEffort(revoked, "outgoing");
      toast("消息已撤回");
      return true;
    } catch (error) {
      errors.push(error);
    }
  }
  const lastError = errors[errors.length - 1];
  throw new Error(lastError?.message || "消息撤回通道不可用，请稍后重试");
}

function editRevokedMessage(id) {
  const entry = findRevocableMessage(id);
  const text = recalledMessageText(entry);
  if (!entry || !entry.revoked || !text.trim()) throw new Error("这条撤回消息没有可重新编辑的文字");
  const currentInput = $("im-text");
  if (!currentInput) throw new Error("消息输入框当前不可用");
  const draft = String(currentInput.value || "");
  if (draft.trim() && draft !== text && !window.confirm("输入框已有未发送内容，确认替换为撤回的消息？")) {
    return false;
  }
  if (S.imComposerPanel || S.imVoiceMode) {
    S.imComposerPanel = "";
    S.imVoiceMode = false;
    refreshMessageConversationRegion({ refreshList: false, refreshPane: true });
  }
  const input = $("im-text");
  if (!input) throw new Error("消息输入框当前不可用");
  setChatComposerDraft(text);
  input.value = text;
  syncChatComposerInput(input);
  input.focus({ preventScroll: true });
  input.setSelectionRange(input.value.length, input.value.length);
  input.scrollIntoView({ block: "nearest", behavior: "smooth" });
  toast("已放回输入框，可修改后重新发送");
  return true;
}

function localMessageID(prefix = "message") {
  if (window.crypto?.randomUUID) return `local-${prefix}-${window.crypto.randomUUID()}`;
  return `local-${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function schedulePendingMessageReconciliation(peer, messageId) {
  const generation = S.sessionGeneration;
  const delays = [1500, 6000, 15000, 45000];
  delays.forEach((delay, index) => {
    setTimeout(async () => {
      if (generation !== S.sessionGeneration || !S.authenticated) return;
      await loadConversationMessages(peer, { force: true }).catch(() => false);
      if (index !== delays.length - 1) return;
      const unresolved = findChatMessage(messageId, peer);
      if (!unresolved || unresolved.delivery !== "pending") return;
      updateLocalMessage(messageId, {
        ...unresolved,
        delivery: "unconfirmed",
        retryError: "发送结果未确认；请先核对对方是否收到，不要直接重发",
      });
      if (String(S.activePeer || "") === String(peer)) refreshChatLog();
    }, delay);
  });
}

async function sendTextMessage(peer, text, { retryMessageId = "", peerName = "", quote = null } = {}) {
  const target = String(peer || "").trim();
  const content = String(text || "").trim();
  if (!(await ensurePrivateChatPermission(target))) {
    throw new Error("该私信入口仅向管理员授权的用户开放");
  }
  const policyGeneration = S.messagePolicyGeneration;
  const previous = retryMessageId ? findChatMessage(retryMessageId, target) : null;
  const messageQuote = normalizeMessageQuote(quote || previous?.quote);
  const pendingID = previous?.id || localMessageID("text");
  const pending = {
    ...(previous || {}),
    id: pendingID,
    clientMessageId: pendingID,
    localSequenceFloor: previous?.localSequenceFloor || nextLocalPeerSequenceFloor(target),
    msgKey: "",
    text: content,
    kind: "text",
    objectName: "TIMTextElem",
    payload: { text: content },
    media: {},
    type: "mine",
    peer: target,
    timestamp: previous?.timestamp || Date.now(),
    source: "local",
    rawMessage: null,
    peerRead: false,
    delivery: "sending",
    progress: 0,
    retryError: "",
    preview: content,
    quote: messageQuote,
  };
  if (previous) updateLocalMessage(pendingID, pending);
  else appendLocalMessage(pending);
  updateConversationActivity(target, {
    name: peerName || S.activePeerName || `用户 ${target}`,
    lastMessage: content,
    unreadCount: 0,
  });
  refreshMessageConversationRegion({ refreshList: true, refreshPane: false });

  let restSendAttempted = false;
  try {
    let sentEntry;
    let pendingConfirmation = false;
    if (S.imConnected && S.imMode === "sdk" && S.chat && resolveTimApi()) {
      if (!S.messagePolicyReady || S.messagePolicyGeneration !== policyGeneration) {
        throw new Error("私聊安全策略已更新，请重试");
      }
      const TIM = resolveTimApi();
      const cloudCustomData = messageQuoteCloudCustomData(messageQuote);
      const options = {
        to: target,
        conversationType: TIM.TYPES.CONV_C2C,
        payload: { text: content },
      };
      if (cloudCustomData) options.cloudCustomData = cloudCustomData;
      const message = S.chat.createTextMessage(options);
      const result = await S.chat.sendMessage(message);
      const sentMessage = result?.data?.message || result?.message || message;
      sentEntry = timMessageEntry(sentMessage, target);
      sentEntry.text = content;
      sentEntry.type = "mine";
      sentEntry.peerRead = timPeerReadState(sentMessage) ?? false;
      sentEntry.delivery = "sent";
    } else if (S.imMode === "rest" || !S.imConnected) {
      const wasDisconnected = !S.imConnected;
      restSendAttempted = true;
      const { data, ok } = await api("/api/im/rest/send", {
        method: "POST",
        body: JSON.stringify({
          to: target,
          text: content,
          client_message_id: pendingID,
          quote: messageQuote,
        }),
        timeout: 15000,
      });
      restSendAttempted = false;
      const response = data && typeof data === "object" ? data : {};
      if (!ok || response.ok === false) {
        const info = errorInfo(response, "发送失败");
        throw new Error([info.title, info.detail || response.error_info].filter(Boolean).join(" · "));
      }
      pendingConfirmation = response.delivery_uncertain === true || response.delivery === "pending";
      if (wasDisconnected) {
        S.imConnected = true;
        S.imMode = "rest";
        S.imLastError = "";
        S.messageLastPeerSyncAt = 0;
        updateImConnectionStatus();
      }
      sentEntry = {
        id: String(response.message_id || response.msg_uid || pendingID),
        clientMessageId: String(response.client_message_id || pendingID),
        msgKey: String(response.msg_key || response.message_id || response.msg_uid || ""),
        text: content,
        type: "mine",
        direction: "out",
        peer: target,
        timestamp: timMessageTimestamp({ timestamp: response.timestamp || Date.now() }),
        // Keep the provider returned by the BFF.  JD sends otherwise look
        // like TIM/rest rows, which prevents the history echo from being
        // reconciled with the optimistic local message and can render it
        // twice after the next refresh.
        source: pendingConfirmation && !response.message_id && !response.msg_uid
          ? "local" : String(response.source || "rest"),
        provider: pendingConfirmation && !response.message_id && !response.msg_uid
          ? "" : String(response.provider || "tim-rest"),
        rawMessage: null,
        peerRead: false,
        delivery: pendingConfirmation ? "pending" : "sent",
        quote: messageQuote,
      };
    } else {
      throw new Error("消息通道尚未连接");
    }

    const replacement = {
      ...pending,
      ...(sentEntry || {}),
      id: sentEntry?.id || pendingID,
      text: content,
      kind: "text",
      objectName: "TIMTextElem",
      payload: { text: content },
      media: {},
      type: "mine",
      peer: target,
      peerRead: sentEntry?.peerRead ?? false,
      delivery: pendingConfirmation ? "pending" : "sent",
      progress: pendingConfirmation ? 0 : 1,
      retryError: "",
      preview: content,
      quote: messageQuote,
    };
    updateLocalMessage(pendingID, replacement);
    updateConversationActivity(target, {
      name: peerName || S.activePeerName || `用户 ${target}`,
      lastMessage: content,
      unreadCount: 0,
    });
    refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
    if (pendingConfirmation) schedulePendingMessageReconciliation(target, replacement.id);
    else archiveMessageBestEffort(replacement, "outgoing");
    return replacement;
  } catch (error) {
    if (
      restSendAttempted &&
      error instanceof ApiRequestError &&
      ["timeout", "network", "offline", "invalid-response"].includes(error.kind)
    ) {
      const unresolved = {
        ...pending,
        delivery: "pending",
        progress: 0,
        retryError: "发送结果待确认，请勿重复发送",
      };
      updateLocalMessage(pendingID, unresolved);
      refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
      schedulePendingMessageReconciliation(target, pendingID);
      toast("消息发送结果待确认，请勿重复发送", "info", 4200);
      return unresolved;
    }
    updateLocalMessage(pendingID, {
      ...pending,
      delivery: "failed",
      progress: 0,
      retryError: String(error?.message || error || "消息发送失败"),
    });
    throw error;
  }
}

function progressRatio(event) {
  const value = event?.data ?? event;
  if (typeof value === "number") return Math.max(0, Math.min(1, value > 1 ? value / 100 : value));
  const loaded = Number(value?.loaded ?? value?.current ?? value?.uploadedSize);
  const total = Number(value?.total ?? value?.size ?? value?.totalSize);
  if (Number.isFinite(loaded) && Number.isFinite(total) && total > 0) return Math.max(0, Math.min(1, loaded / total));
  const percent = Number(value?.percent ?? value?.progress);
  return Number.isFinite(percent) ? Math.max(0, Math.min(1, percent > 1 ? percent / 100 : percent)) : 0;
}

function trackChatObjectUrl(value) {
  const url = String(value || "");
  if (url.startsWith("blob:")) S.imLocalObjectUrls.add(url);
  return url;
}

function createChatObjectUrl(blob) {
  return trackChatObjectUrl(URL.createObjectURL(blob));
}

function revokeChatObjectUrl(value) {
  const url = String(value || "");
  if (!url.startsWith("blob:") || !S.imLocalObjectUrls.has(url)) return;
  S.imLocalObjectUrls.delete(url);
  URL.revokeObjectURL(url);
}

function revokeAllChatObjectUrls() {
  [...S.imLocalObjectUrls].forEach(revokeChatObjectUrl);
}

function collectBlobObjectUrls(value, urls = new Set(), seen = new Set(), depth = 0) {
  if (depth > 6 || value == null) return urls;
  if (typeof value === "string") {
    if (value.startsWith("blob:")) urls.add(value);
    return urls;
  }
  if (typeof value !== "object" || seen.has(value)) return urls;
  seen.add(value);
  Object.keys(value).forEach((key) => {
    try {
      collectBlobObjectUrls(value[key], urls, seen, depth + 1);
    } catch {
      /* Some SDK message properties are lazy getters. */
    }
  });
  return urls;
}

function revokeSdkTemporaryObjectUrls(urls) {
  urls.forEach((url) => {
    if (!S.imLocalObjectUrls.has(url)) URL.revokeObjectURL(url);
  });
}

function mediaReferencesUrl(media, url) {
  return Boolean(url) && Object.values(media || {}).some((value) => String(value || "") === url);
}

function replaceUploadedLocalMediaUrl(localUrl, mergedMedia, remoteMedia) {
  if (!String(localUrl || "").startsWith("blob:")) return mergedMedia;
  const remoteUrl = mediaUrl(remoteMedia?.url);
  const remoteThumbnail = mediaUrl(remoteMedia?.thumbnail);
  const next = { ...(mergedMedia || {}) };
  if (next.url === localUrl && remoteUrl && remoteUrl !== localUrl) next.url = remoteUrl;
  if (next.thumbnail === localUrl) {
    const replacement = remoteThumbnail || remoteUrl;
    if (replacement && replacement !== localUrl) next.thumbnail = replacement;
  }
  return next;
}

async function ensureTimMediaReady() {
  if (!S.messagePolicyReady) {
    throw new Error("私聊安全策略尚未就绪，请稍后重试");
  }
  try {
    await ensureTimUploadPluginLoaded();
  } catch (error) {
    throw new Error(error?.message || "媒体上传组件不可用");
  }
  if (!(S.imConnected && S.imMode === "sdk" && S.chat)) {
    const connected = await ensureTimConnected({ force: true });
    if (!connected || S.imMode !== "sdk" || !S.chat) {
      throw new Error("图片、语音、视频、文件和表情包需要实时消息通道，当前仅可发送文本");
    }
  }
  if (typeof S.chat.registerPlugin === "function" && window.TIMUploadPlugin) {
    try {
      S.chat.registerPlugin({ "tim-upload-plugin": window.TIMUploadPlugin });
    } catch {
      /* It was already registered while connecting. */
    }
  }
  return { chat: S.chat, TIM: resolveTimApi() };
}

function mergeMediaResult(localMedia, remoteMedia) {
  const merged = { ...(localMedia || {}) };
  Object.entries(remoteMedia || {}).forEach(([key, value]) => {
    if (value !== "" && value !== null && value !== undefined && value !== 0) merged[key] = value;
  });
  return merged;
}

function createLocalMedia(file, kind, meta = {}) {
  const url = meta.localUrl ? trackChatObjectUrl(meta.localUrl) : createChatObjectUrl(file);
  if (kind === "image") {
    return {
      url,
      thumbnail: url,
      size: file.size,
      name: file.name,
      width: Number(meta.width || 0),
      height: Number(meta.height || 0),
    };
  }
  if (kind === "audio") return { url, duration: meta.duration || Number(file.duration || 0) / 1000, size: file.size, name: file.name };
  if (kind === "video") {
    return {
      url,
      poster: meta.poster || "",
      duration: meta.duration || Number(file.duration || 0),
      size: file.size,
      name: file.name,
      width: meta.width || 0,
      height: meta.height || 0,
    };
  }
  return { url, name: file.name || "文件", size: file.size };
}

const MIME_DEFAULT_IMAGE_EXTENSION = Object.freeze({
  "image/jpeg": "jpg",
  "image/jpg": "jpg",
  "image/png": "png",
  "image/gif": "gif",
  "image/webp": "webp",
  "image/avif": "avif",
});

function normalizePastedChatImageFile(rawFile, index = 0) {
  if (!(rawFile instanceof Blob) || !rawFile.size) return null;
  const mime = String(rawFile.type || "").trim().toLowerCase().split(";", 1)[0];
  const ext = MIME_DEFAULT_IMAGE_EXTENSION[mime] || "";
  const rawName = rawFile instanceof File ? String(rawFile.name || "").trim() : "";
  const hasAllowedExt = rawName && TIM_IMAGE_FILE_EXTENSION_RE.test(rawName);
  if (rawFile instanceof File && hasAllowedExt && TIM_IMAGE_MIME_TYPES.has(mime)) {
    return rawFile;
  }
  const fallbackExt = ext || (hasAllowedExt ? rawName.split(".").pop().toLowerCase() : "png");
  const fallbackMime = TIM_IMAGE_MIME_TYPES.has(mime)
    ? mime
    : CHAT_FILE_MIME_BY_EXTENSION[fallbackExt] || "image/png";
  const finalName = hasAllowedExt ? rawName : `paste-${Date.now()}-${index + 1}.${fallbackExt}`;
  try {
    return new File([rawFile], finalName, {
      type: fallbackMime,
      lastModified: Date.now(),
    });
  } catch {
    return rawFile instanceof File ? rawFile : null;
  }
}

async function handleChatComposerPaste(event) {
  const input = event?.target?.closest ? event.target.closest("#im-text") : null;
  if (!input) return false;
  const clipboard = event.clipboardData;
  if (!clipboard) return false;
  const plainText = typeof clipboard.getData === "function" ? String(clipboard.getData("text/plain") || "") : "";
  if (plainText.trim()) return false;
  const candidateBlobs = [];
  if (clipboard.items && clipboard.items.length) {
    Array.from(clipboard.items).forEach((item) => {
      if (item && item.kind === "file" && String(item.type || "").toLowerCase().startsWith("image/")) {
        const blob = typeof item.getAsFile === "function" ? item.getAsFile() : null;
        if (blob) candidateBlobs.push(blob);
      }
    });
  }
  if (!candidateBlobs.length && clipboard.files && clipboard.files.length) {
    Array.from(clipboard.files).forEach((file) => {
      if (file && String(file.type || "").toLowerCase().startsWith("image/")) {
        candidateBlobs.push(file);
      }
    });
  }
  const files = candidateBlobs
    .map((blob, idx) => normalizePastedChatImageFile(blob, idx))
    .filter(Boolean);
  if (!files.length) return false;
  event.preventDefault();
  const peer = String(S.activePeer || "").trim();
  if (!peer) {
    toast("请先选择聊天对象", "error", 3600);
    return true;
  }
  const promptText =
    files.length > 1
      ? `确认向当前会话发送剪贴板中的 ${files.length} 张图片？`
      : "确认向当前会话发送剪贴板中的图片？";
  if (typeof window.confirm === "function" && !window.confirm(promptText)) {
    return true;
  }
  for (const selected of files) {
    const file = normalizeChatPickerFile("image", selected);
    validateChatFile("image", file);
    const meta = await readImageMetadata(file);
    if (meta.metadataWarning) toast(meta.metadataWarning, "info", 4200);
    await sendTimMediaFile("image", file, { ...meta, peer });
  }
  return true;
}

async function sendServerChatMediaFile(options = {}) {
  const { kind, peer, file, pendingID, pending, localMedia, reusableMeta, policyGeneration } = options;
  if (!S.messagePolicyReady || S.messagePolicyGeneration !== policyGeneration) {
    throw new Error("私聊安全策略已更新，请重试");
  }
  const label = kind === "audio" ? "语音" : kind === "video" ? "视频" : "文件";
  const ext = kind === "audio" ? "m4a" : kind === "video" ? "mp4" : "bin";
  const form = new FormData();
  form.append("to", peer);
  form.append("peer", peer);
  form.append("target_id", peer);
  form.append("kind", kind);
  form.append("client_message_id", pendingID);
  if (Number(reusableMeta?.duration || 0) > 0) form.append("duration", String(reusableMeta.duration));
  if (Number(reusableMeta?.width || 0) > 0) form.append("width", String(reusableMeta.width));
  if (Number(reusableMeta?.height || 0) > 0) form.append("height", String(reusableMeta.height));
  form.append("file", file, file.name || `${kind}-${Date.now()}.${ext}`);

  let restSendAttempted = false;
  try {
    updateLocalMessage(pendingID, (entry) => ({ ...entry, progress: 0.25 }));
    restSendAttempted = true;
    const { data, ok } = await api("/api/im/media/send", {
      method: "POST",
      body: form,
      timeout: 60000,
    });
    const response = data && typeof data === "object" ? data : {};
    if (!ok || response.ok !== true) {
      const info = errorInfo(response, `${label}发送失败`);
      throw new Error(info.detail ? `${info.title}：${info.detail}` : info.title);
    }
    const pendingConfirmation = response.delivery === "pending" || response.delivery_uncertain === true;
    const serverMedia = response.media && typeof response.media === "object" ? response.media : {};
    const mergedMedia = replaceUploadedLocalMediaUrl(
      localMedia.url,
      mergeMediaResult(localMedia, serverMedia),
      serverMedia
    );
    const canonicalId = String(response.canonical_message_id || response.message_id || response.msg_key || "").trim();
    const replacement = {
      ...pending,
      id: canonicalId || pendingID,
      canonicalMessageId: canonicalId,
      clientMessageId: String(response.client_message_id || pending.clientMessageId || pendingID),
      msgKey: String(response.msg_key || canonicalId || ""),
      kind,
      media: mergedMedia,
      timestamp: Number(response.timestamp || pending.timestamp || Date.now()),
      source: pendingConfirmation && !canonicalId ? "local" : String(response.source || "jd_chat"),
      provider: pendingConfirmation && !canonicalId ? "" : String(response.provider || "jd-chat"),
      peerRead: false,
      delivery: pendingConfirmation ? "pending" : "sent",
      progress: pendingConfirmation ? 0 : 1,
      retryFile: null,
      retryMeta: null,
      retryError: "",
    };
    replacement.preview = messagePreview(replacement);
    updateLocalMessage(pendingID, replacement);
    if (!mediaReferencesUrl(replacement.media, localMedia.url)) revokeChatObjectUrl(localMedia.url);
    updateConversationActivity(peer, {
      name: S.activePeerName || `用户 ${peer}`,
      lastMessage: replacement.preview,
      unreadCount: 0,
    });
    refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
    if (pendingConfirmation) schedulePendingMessageReconciliation(peer, replacement.id);
    else archiveMessageBestEffort(replacement, "outgoing");
    return replacement;
  } catch (error) {
    if (
      restSendAttempted &&
      error instanceof ApiRequestError &&
      ["timeout", "network", "offline", "invalid-response"].includes(error.kind)
    ) {
      const unresolved = {
        ...pending,
        delivery: "pending",
        progress: 0,
        retryError: "发送结果待确认，请勿重复发送",
      };
      updateLocalMessage(pendingID, unresolved);
      refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
      schedulePendingMessageReconciliation(peer, pendingID);
      toast(`${label}发送结果待确认，请勿重复发送`, "info", 4200);
      return unresolved;
    }
    throw error;
  }
}

async function sendServerChatImageFile(options = {}) {
  const { peer, file, pendingID, pending, localMedia, policyGeneration } = options;
  if (!S.messagePolicyReady || S.messagePolicyGeneration !== policyGeneration) {
    throw new Error("私聊安全策略已更新，请重试");
  }
  const wasDisconnected = !S.imConnected;
  const form = new FormData();
  form.append("to", peer);
  form.append("peer", peer);
  form.append("target_id", peer);
  form.append("client_message_id", pendingID);
  form.append("file", file, file.name || `image-${Date.now()}.jpg`);

  let restSendAttempted = false;
  try {
    updateLocalMessage(pendingID, (entry) => ({ ...entry, progress: 0.2 }));
    restSendAttempted = true;
    const { data, ok } = await api("/api/im/image/send", {
      method: "POST",
      body: form,
      timeout: 90000,
    });
    restSendAttempted = false;
    const response = data && typeof data === "object" ? data : {};
    if (!ok || response.ok === false) {
      const info = errorInfo(response, "图片发送失败");
      throw new Error([info.title, info.detail || response.error_info].filter(Boolean).join(" · "));
    }
    const pendingConfirmation = response.delivery_uncertain === true || response.delivery === "pending";
    if (wasDisconnected) {
      S.imConnected = true;
      S.imMode = "rest";
      S.imLastError = "";
      S.messageLastPeerSyncAt = 0;
      updateImConnectionStatus();
    }
    const rawMedia = response.media && typeof response.media === "object" ? response.media : {};
    const normalizedRemote = {
      ...normalizeEntryMedia("image", rawMedia, response),
      name: String(rawMedia.name || rawMedia.file_name || file.name || "").slice(0, 255),
      mime: String(rawMedia.mime || rawMedia.content_type || file.type || "").slice(0, 128),
    };
    const mergedMedia = replaceUploadedLocalMediaUrl(
      localMedia.url,
      mergeMediaResult(localMedia, normalizedRemote),
      normalizedRemote
    );
    const resolvedId = String(response.message_id || response.msg_uid || pendingID);
    const replacement = {
      ...pending,
      id: resolvedId,
      canonicalMessageId: String(response.canonical_message_id || response.message_id || ""),
      clientMessageId: String(response.client_message_id || pendingID),
      msgKey: String(response.msg_key || response.message_id || response.msg_uid || ""),
      text: "",
      kind: "image",
      objectName: "TIMImageElem",
      payload: { ...rawMedia },
      attachments: Array.isArray(response.attachments) ? response.attachments : [],
      media: mergedMedia,
      type: "mine",
      direction: "out",
      peer,
      timestamp: timMessageTimestamp({ timestamp: response.timestamp || pending.timestamp || Date.now() }),
      source:
        pendingConfirmation && !response.message_id && !response.msg_uid
          ? "local"
          : String(response.source || "jd_chat"),
      provider:
        pendingConfirmation && !response.message_id && !response.msg_uid
          ? ""
          : String(response.provider || "jd-chat"),
      rawMessage: null,
      peerRead: false,
      delivery: pendingConfirmation ? "pending" : "sent",
      progress: pendingConfirmation ? 0 : 1,
      retryFile: null,
      retryMeta: null,
      retryError: "",
    };
    replacement.preview = messagePreview(replacement);
    updateLocalMessage(pendingID, replacement);
    if (!mediaReferencesUrl(replacement.media, localMedia.url)) revokeChatObjectUrl(localMedia.url);
    updateConversationActivity(peer, {
      name: S.activePeerName || `用户 ${peer}`,
      lastMessage: replacement.preview,
      unreadCount: 0,
    });
    refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
    if (pendingConfirmation) schedulePendingMessageReconciliation(peer, replacement.id);
    else archiveMessageBestEffort(replacement, "outgoing");
    return replacement;
  } catch (error) {
    if (
      restSendAttempted &&
      error instanceof ApiRequestError &&
      ["timeout", "network", "offline", "invalid-response"].includes(error.kind)
    ) {
      const unresolved = {
        ...pending,
        delivery: "pending",
        progress: 0,
        retryError: "发送结果待确认，请勿重复发送",
      };
      updateLocalMessage(pendingID, unresolved);
      refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
      schedulePendingMessageReconciliation(peer, pendingID);
      toast("图片发送结果待确认，请勿重复发送", "info", 4200);
      return unresolved;
    }
    throw error;
  }
}

async function sendTimMediaFile(kind, file, meta = {}) {
  const peer = String(meta.peer || S.activePeer || "").trim();
  if (!peer) {
    revokeChatObjectUrl(meta.localUrl);
    throw new Error("请先选择聊天对象");
  }
  if (isSystemCustomerServicePeer(peer)) {
    revokeChatObjectUrl(meta.localUrl);
    throw new Error("系统客服消息无需回复");
  }
  if (!(await ensurePrivateChatPermission(peer))) {
    revokeChatObjectUrl(meta.localUrl);
    throw new Error("该私信入口仅向管理员授权的用户开放");
  }
  const policyGeneration = S.messagePolicyGeneration;
  const retryMessageID = String(meta.retryMessageId || "");
  const previous = retryMessageID ? findChatMessage(retryMessageID, peer) : null;
  const pendingID = previous?.id || localMessageID(kind);
  const localMedia = previous?.media || createLocalMedia(file, kind, meta);
  const reusableMeta = {
    peer,
    duration: Number(meta.duration || localMedia.duration || 0),
    width: Number(meta.width || localMedia.width || 0),
    height: Number(meta.height || localMedia.height || 0),
    poster: String(meta.poster || localMedia.poster || ""),
    localUrl: String(localMedia.url || meta.localUrl || ""),
  };
  const pending = {
    ...(previous || {}),
    id: pendingID,
    clientMessageId: previous?.clientMessageId || pendingID,
    localSequenceFloor:
      previous?.localSequenceFloor ||
      (typeof nextLocalPeerSequenceFloor === "function" ? nextLocalPeerSequenceFloor(peer) : 0),
    text: "",
    kind,
    objectName:
      kind === "image" ? "TIMImageElem" : kind === "audio" ? "TIMSoundElem" : kind === "video" ? "TIMVideoFileElem" : "TIMFileElem",
    payload: {},
    media: localMedia,
    type: "mine",
    peer,
    timestamp: previous?.timestamp || Date.now(),
    source: "local",
    peerRead: false,
    delivery: "sending",
    progress: 0,
    retryFile: file,
    retryMeta: reusableMeta,
    retryError: "",
  };
  pending.preview = messagePreview(pending);
  if (previous) updateLocalMessage(pendingID, pending);
  else appendLocalMessage(pending);
  updateConversationActivity(peer, {
    name: S.activePeerName || `用户 ${peer}`,
    lastMessage: pending.preview,
    unreadCount: 0,
  });
  refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
  try {
    if (!(S.imConnected && S.imMode === "sdk" && S.chat && resolveTimApi())) {
      if (kind === "image") {
        return await sendServerChatImageFile({
          peer,
          file,
          pendingID,
          pending,
          localMedia,
          policyGeneration,
        });
      }
      if (["audio", "video", "file"].includes(kind)) {
        return await sendServerChatMediaFile({
          kind,
          peer,
          file,
          pendingID,
          pending,
          localMedia,
          reusableMeta,
          policyGeneration,
        });
      }
    }
    const { chat, TIM } = await ensureTimMediaReady();
    if (!S.messagePolicyReady || S.messagePolicyGeneration !== policyGeneration) {
      throw new Error("私聊安全策略已更新，请重试");
    }
    if (!TIM?.TYPES?.CONV_C2C) throw new Error("实时消息类型不可用");
    const options = {
      to: peer,
      conversationType: TIM.TYPES.CONV_C2C,
      payload: { file },
      onProgress: (event) =>
        updateLocalMessage(pendingID, (entry) => ({ ...entry, progress: progressRatio(event) })),
    };
    let message;
    if (kind === "image") message = chat.createImageMessage(options);
    else if (kind === "audio") message = chat.createAudioMessage(options);
    else if (kind === "video") message = chat.createVideoMessage(options);
    else message = chat.createFileMessage(options);
    if (!message) throw new Error("未能创建媒体消息");
    const sdkObjectUrls = collectBlobObjectUrls(message);
    let result;
    try {
      result = await chat.sendMessage(message);
    } finally {
      revokeSdkTemporaryObjectUrls(sdkObjectUrls);
    }
    const sentMessage = result?.data?.message || result?.message || message;
    const sent = timMessageEntry(sentMessage, peer);
    const mergedMedia = replaceUploadedLocalMediaUrl(
      localMedia.url,
      mergeMediaResult(localMedia, sent.media),
      sent.media
    );
    const replacement = {
      ...pending,
      ...sent,
      id: sent.id || pendingID,
      kind,
      media: mergedMedia,
      type: "mine",
      peer,
      peerRead: timPeerReadState(sentMessage) ?? false,
      delivery: "sent",
      progress: 1,
      retryFile: null,
      retryMeta: null,
      retryError: "",
    };
    replacement.preview = messagePreview(replacement);
    updateLocalMessage(pendingID, replacement);
    if (!mediaReferencesUrl(replacement.media, localMedia.url)) revokeChatObjectUrl(localMedia.url);
    updateConversationActivity(peer, {
      name: S.activePeerName || `用户 ${peer}`,
      lastMessage: replacement.preview,
      unreadCount: 0,
    });
    refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
    archiveMessageBestEffort(replacement, "outgoing");
    return replacement;
  } catch (error) {
    updateLocalMessage(pendingID, {
      ...pending,
      delivery: "failed",
      progress: 0,
      retryError: String(error?.message || error || "媒体发送失败"),
    });
    throw error;
  }
}

function defineFileMetadata(file, key, value) {
  try {
    Object.defineProperty(file, key, { value, configurable: true });
  } catch {
    try {
      file[key] = value;
    } catch {
      /* Ignore immutable File implementations. */
    }
  }
}

async function readImageMetadata(file) {
  const url = createChatObjectUrl(file);
  try {
    return await new Promise((resolve) => {
      const image = new Image();
      let timer = null;
      let settled = false;
      const finish = (value) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        image.onload = null;
        image.onerror = null;
        image.removeAttribute("src");
        resolve(value);
      };
      image.decoding = "async";
      image.onload = () =>
        finish({
          width: image.naturalWidth || 0,
          height: image.naturalHeight || 0,
          localUrl: url,
        });
      image.onerror = () =>
        finish({
          width: 0,
          height: 0,
          localUrl: url,
          metadataWarning: "当前浏览器无法读取图片尺寸，仍将上传并由服务端校验格式",
        });
      timer = setTimeout(
        () =>
          finish({
            width: 0,
            height: 0,
            localUrl: url,
            metadataWarning: "读取图片信息超时，仍将上传并由服务端校验格式",
          }),
        10000
      );
      image.src = url;
    });
  } catch (error) {
    revokeChatObjectUrl(url);
    throw error;
  }
}

async function readVideoMetadata(file) {
  const url = createChatObjectUrl(file);
  try {
    return await new Promise((resolve) => {
      const video = document.createElement("video");
      let timer = null;
      let settled = false;
      const finish = (callback, value) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        video.onloadedmetadata = null;
        video.onerror = null;
        video.removeAttribute("src");
        try {
          video.load();
        } catch {
          /* The metadata element has already served its purpose. */
        }
        callback(value);
      };
      video.preload = "metadata";
      video.onloadedmetadata = () =>
        finish(resolve, {
          duration: Number.isFinite(video.duration) ? video.duration : 0,
          width: video.videoWidth || 0,
          height: video.videoHeight || 0,
          localUrl: url,
        });
      video.onerror = () =>
        finish(resolve, {
          duration: 0,
          width: 0,
          height: 0,
          localUrl: url,
          metadataWarning: "当前浏览器无法预览该视频，仍将上传并由服务端校验格式",
        });
      timer = setTimeout(
        () =>
          finish(resolve, {
            duration: 0,
            width: 0,
            height: 0,
            localUrl: url,
            metadataWarning: "读取视频信息超时，仍将上传并由服务端校验格式",
          }),
        10000
      );
      video.src = url;
    });
  } catch (error) {
    revokeChatObjectUrl(url);
    throw error;
  }
}

function normalizeChatPickerFile(kind, file) {
  if (!(file instanceof File)) return file;
  const currentType = String(file.type || "").trim().toLowerCase().split(";", 1)[0];
  if (!GENERIC_PICKER_MIME_TYPES.has(currentType)) return file;
  const extension = String(file.name || "").match(/\.([a-z0-9]+)$/i)?.[1]?.toLowerCase() || "";
  const inferredType = CHAT_FILE_MIME_BY_EXTENSION[extension] || "";
  const allowed =
    kind === "video"
      ? TIM_VIDEO_MIME_TYPES.has(inferredType)
      : kind === "flash"
        ? FLASH_IMAGE_MIME_TYPES.has(inferredType)
        : kind === "image"
          ? TIM_IMAGE_MIME_TYPES.has(inferredType)
          : false;
  if (!allowed) return file;
  try {
    return new File([file], file.name, {
      type: inferredType,
      lastModified: Number(file.lastModified || Date.now()),
    });
  } catch {
    return file;
  }
}

function validateChatFile(kind, file) {
  if (!(file instanceof File) || !file.size) throw new Error("所选文件为空或不可读取");
  if (kind === "image" || kind === "flash") {
    const name = String(file.name || "");
    const mime = String(file.type || "").trim().toLowerCase().split(";", 1)[0];
    const isFlash = kind === "flash";
    const extensionAllowed = (isFlash ? FLASH_IMAGE_FILE_EXTENSION_RE : TIM_IMAGE_FILE_EXTENSION_RE).test(name);
    const mimeAllowed = (isFlash ? FLASH_IMAGE_MIME_TYPES : TIM_IMAGE_MIME_TYPES).has(mime);
    if (!extensionAllowed) {
      throw new Error(
        isFlash
          ? "闪图仅支持扩展名为 .jpg、.jpeg、.png、.gif、.webp 或 .avif 的图片"
          : "图片仅支持 .jpg、.jpeg、.png、.gif、.webp 或 .avif"
      );
    }
    if (!mimeAllowed) {
      throw new Error(isFlash ? "闪图格式不受支持，请选择常见图片或动图文件" : "图片格式不受支持，请选择常见图片或动图文件");
    }
    const isGif = mime === "image/gif" || /\.gif$/i.test(name);
    const limit = isGif ? CHAT_MEDIA_LIMITS.gif : CHAT_MEDIA_LIMITS[kind];
    if (file.size > limit) throw new Error(isGif ? "动图不能超过 20 MB" : "图片不能超过 20 MB");
  } else if (kind === "audio") {
    if (file.size > CHAT_MEDIA_LIMITS.audio) throw new Error("语音不能超过 20 MB");
  } else if (kind === "video") {
    const name = String(file.name || "");
    const mime = String(file.type || "").trim().toLowerCase().split(";", 1)[0];
    if (!TIM_VIDEO_FILE_EXTENSION_RE.test(name)) {
      throw new Error("视频仅支持扩展名为 .mp4、.mov 或 .webm 的文件");
    }
    if (!TIM_VIDEO_MIME_TYPES.has(mime)) {
      throw new Error("视频格式不受支持，请选择 .mp4、.mov 或 .webm 文件");
    }
    if (file.size > CHAT_MEDIA_LIMITS.video) throw new Error("视频不能超过 100 MB");
  } else if (kind === "file" && file.size > CHAT_MEDIA_LIMITS.file) {
    throw new Error("文件不能超过 40 MB");
  }
}

async function sendFlashPhoto(file, { retryMessageId = "", peer: requestedPeer = "" } = {}) {
  validateChatFile("flash", file);
  const peer = String(requestedPeer || S.activePeer || "").trim();
  if (!peer) throw new Error("请先选择聊天对象");
  if (!(await ensurePrivateChatPermission(peer))) throw new Error("该私信入口仅向管理员授权的用户开放");
  const previous = retryMessageId ? findChatMessage(retryMessageId, peer) : null;
  const pendingID = previous?.id || localMessageID("flash");
  const pending = {
    ...(previous || {}),
    id: pendingID,
    localSequenceFloor: previous?.localSequenceFloor || nextLocalPeerSequenceFloor(peer),
    text: "点击查看5秒闪图",
    kind: "flash",
    objectName: "TIMTextElem",
    payload: { text: "点击查看5秒闪图" },
    media: {},
    flashId: "",
    type: "mine",
    peer,
    timestamp: previous?.timestamp || Date.now(),
    source: "local",
    peerRead: false,
    delivery: "sending",
    progress: 0,
    preview: "[闪图]",
    retryFile: file,
    retryMeta: { peer, kind: "flash" },
    retryError: "",
  };
  if (previous) updateLocalMessage(pendingID, pending);
  else appendLocalMessage(pending);
  updateConversationActivity(peer, { name: S.activePeerName || `用户 ${peer}`, lastMessage: "[闪图]", unreadCount: 0 });
  refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
  const form = new FormData();
  form.append("peer", peer);
  form.append("targetId", peer);
  form.append("target_id", peer);
  form.append("file", file, file.name || `flash-${Date.now()}.jpg`);
  try {
    const { data } = await api("/api/im/flash/send", { method: "POST", body: form, timeout: 90000 });
    if (!data?.ok) {
      const info = errorInfo(data, "闪图发送失败");
      throw new Error([info.title, info.detail].filter(Boolean).join(" · "));
    }
    const flashId = String(data.uniqueid || data.unique_id || data.flash_id || data.flashId || "");
    const archived = {
      ...pending,
      id: String(data.message_id || data.msg_uid || pendingID),
      flashId,
      cloudCustomData: flashId,
      media: {
        url: String(data.url || data.photo_url || ""),
        name: String(file.name || "").slice(0, 255),
        mime: String(data.content_type || file.type || "").slice(0, 128),
        size: Math.max(0, Number(data.size || file.size || 0) || 0),
      },
      delivery: "sent",
      progress: 1,
      retryFile: null,
      retryMeta: null,
      retryError: "",
    };
    updateLocalMessage(pendingID, archived);
    archiveMessageBestEffort(archived, "outgoing");
    toast("闪图已发送");
  } catch (error) {
    updateLocalMessage(pendingID, {
      ...pending,
      delivery: "failed",
      progress: 0,
      retryError: String(error?.message || error || "闪图发送失败"),
    });
    throw error;
  }
}

async function handleChatUploadInput(input) {
  const kind = String(input.dataset.chatUpload || "file");
  const files = Array.from(input.files || []);
  const peer = String(S.activePeer || "").trim();
  input.value = "";
  if (!files.length) return;
  if (!peer) throw new Error("请先选择聊天对象");
  if (kind === "flash") {
    const file = normalizeChatPickerFile("flash", files[0]);
    validateChatFile("flash", file);
    const confirmed = await confirmFlashPhoto(file);
    if (!confirmed) return;
    await sendFlashPhoto(file, { peer });
    return;
  }
  for (const selectedFile of files) {
    const file = normalizeChatPickerFile(kind, selectedFile);
    validateChatFile(kind, file);
    let meta = {};
    if (kind === "image") {
      meta = await readImageMetadata(file);
      if (meta.metadataWarning) toast(meta.metadataWarning, "info", 4200);
    } else if (kind === "video") {
      meta = await readVideoMetadata(file);
      defineFileMetadata(file, "duration", meta.duration);
      if (meta.metadataWarning) toast(meta.metadataWarning, "info", 4200);
    }
    await sendTimMediaFile(kind, file, { ...meta, peer });
  }
}

async function sendChatSticker(index, data, { retryMessageId = "" } = {}) {
  const peer = String(S.activePeer || "").trim();
  const faceData = String(data || "").trim();
  if (!peer || !faceData) throw new Error("表情包数据不完整");
  if (!(await ensurePrivateChatPermission(peer))) throw new Error("该私信入口仅向管理员授权的用户开放");
  const policyGeneration = S.messagePolicyGeneration;
  const previous = retryMessageId ? findChatMessage(retryMessageId, peer) : null;
  const pendingID = previous?.id || localMessageID("face");
  const numericIndex = Math.max(0, Math.trunc(Number(index) || 0));
  const pending = {
    ...(previous || {}),
    id: pendingID,
    localSequenceFloor: previous?.localSequenceFloor || nextLocalPeerSequenceFloor(peer),
    text: "",
    kind: "face",
    objectName: "TIMFaceElem",
    payload: { index: numericIndex, data: faceData },
    media: { index: numericIndex, data: faceData, url: mediaUrl(faceData) },
    type: "mine",
    peer,
    timestamp: previous?.timestamp || Date.now(),
    source: "local",
    peerRead: false,
    delivery: "sending",
    progress: 0,
    preview: "[表情包]",
    retryMeta: { peer, index: numericIndex, data: faceData, kind: "face" },
    retryError: "",
  };
  if (previous) updateLocalMessage(pendingID, pending);
  else appendLocalMessage(pending);
  try {
    if (!S.imConnected || S.imMode !== "sdk" || !S.chat || !resolveTimApi()) {
      if (!S.messagePolicyReady || S.messagePolicyGeneration !== policyGeneration) {
        throw new Error("私聊安全策略已更新，请重试");
      }
      let restStickerAttempted = false;
      let resp = null;
      let ok = false;
      try {
        restStickerAttempted = true;
        const apiRes = await api("/api/im/sticker/send", {
          method: "POST",
          body: {
            to: peer,
            peer,
            target_id: peer,
            data: faceData,
            url: mediaUrl(faceData),
            index: numericIndex,
            client_message_id: pendingID,
          },
          timeout: 15000,
        });
        resp = apiRes.data;
        ok = apiRes.ok;
      } catch (stickerErr) {
        if (
          restStickerAttempted &&
          stickerErr instanceof ApiRequestError &&
          ["timeout", "network", "offline", "invalid-response"].includes(stickerErr.kind)
        ) {
          updateLocalMessage(pendingID, {
            ...pending,
            delivery: "pending",
            progress: 0,
            retryError: "发送结果待确认，请勿重复发送",
          });
          refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
          schedulePendingMessageReconciliation(peer, pendingID);
          toast("表情发送结果待确认，请勿重复发送", "info", 4200);
          return;
        }
        throw stickerErr;
      }
      if (!ok || resp?.ok !== true) {
        const info = errorInfo(resp, "表情包发送失败");
        throw new Error(info.detail ? `${info.title}：${info.detail}` : info.title);
      }
      const canonicalId = String(resp.canonical_message_id || resp.message_id || resp.msg_key || "").trim();
      const pendingConfirm = resp.delivery === "pending" || resp.delivery_uncertain === true;
      const archived = {
        ...pending,
        id: canonicalId || pendingID,
        canonicalMessageId: canonicalId,
        clientMessageId: pendingID,
        msgKey: String(resp.msg_key || canonicalId || ""),
        kind: "face",
        media: mergeMediaResult(pending.media, resp.media || {}),
        type: "mine",
        peer,
        source: pendingConfirm && !canonicalId ? "local" : String(resp.source || "jd_chat"),
        provider: pendingConfirm && !canonicalId ? "" : String(resp.provider || "jd-chat"),
        timestamp: Number(resp.timestamp || pending.timestamp || Date.now()),
        peerRead: false,
        delivery: pendingConfirm ? "pending" : "sent",
        progress: pendingConfirm ? 0 : 1,
        retryMeta: null,
        retryError: "",
      };
      updateLocalMessage(pendingID, archived);
      if (pendingConfirm) schedulePendingMessageReconciliation(peer, archived.id);
      else archiveMessageBestEffort(archived, "outgoing");
      updateConversationActivity(peer, {
        name: S.activePeerName || `用户 ${peer}`,
        lastMessage: "[表情包]",
        unreadCount: 0,
      });
      refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
      return;
    }
    const { chat, TIM } = await ensureTimMediaReady();
    if (!S.messagePolicyReady || S.messagePolicyGeneration !== policyGeneration) {
      throw new Error("私聊安全策略已更新，请重试");
    }
    const message = chat.createFaceMessage({
      to: peer,
      conversationType: TIM.TYPES.CONV_C2C,
      payload: { index: numericIndex, data: faceData },
    });
    const result = await chat.sendMessage(message);
    const sentMessage = result?.data?.message || result?.message || message;
    const sent = timMessageEntry(sentMessage, peer);
    const archived = {
      ...pending,
      ...sent,
      id: sent.id || pendingID,
      kind: "face",
      media: mergeMediaResult(pending.media, sent.media),
      type: "mine",
      peer,
      peerRead: timPeerReadState(sentMessage) ?? false,
      delivery: "sent",
      progress: 1,
      retryMeta: null,
      retryError: "",
    };
    updateLocalMessage(pendingID, archived);
    archiveMessageBestEffort(archived, "outgoing");
    updateConversationActivity(peer, { name: S.activePeerName || `用户 ${peer}`, lastMessage: "[表情包]", unreadCount: 0 });
    refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
  } catch (error) {
    updateLocalMessage(pendingID, {
      ...pending,
      delivery: "failed",
      retryError: String(error?.message || error || "表情包发送失败"),
    });
    throw error;
  }
}

function recorderMimeTypes() {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") return [];
  return [
    "audio/mp4;codecs=mp4a.40.2",
    "audio/mp4",
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
  ].filter((type) => MediaRecorder.isTypeSupported(type));
}

function recorderMimeType() {
  return recorderMimeTypes()[0] || "";
}

function updateVoiceRecordingUi() {
  const state = S.imRecordingState;
  const availability = voiceRecordingAvailability();
  const button = document.querySelector('[data-action="record-voice"]');
  const status = $("im-record-status");
  const composer = button?.closest(".chat-composer");
  composer?.classList.toggle("is-recording", Boolean(state?.active));
  if (button) {
    button.classList.toggle("is-recording", Boolean(state?.active));
    button.classList.toggle("is-canceling", Boolean(state?.cancel));
    button.disabled = !availability.available;
    button.title = availability.reason;
    button.textContent = state?.active
      ? state.cancel
        ? "松手取消"
        : "松手发送"
      : availability.available
        ? "按住说话"
        : "录音不可用";
  }
  if (status) {
    status.hidden = !state?.active;
    status.classList.toggle("is-active", Boolean(state?.active));
    status.classList.toggle("is-canceling", Boolean(state?.cancel));
    status.textContent = state?.active
      ? state.cancel
        ? "已进入取消区域，松手取消"
        : `正在录音 ${Math.floor(state.elapsed || 0)} 秒，上滑取消`
      : "";
  }
}

function resetFailedVoiceRecording(state) {
  clearInterval(state?.timer);
  if (state) {
    state.timer = null;
    state.active = false;
    state.released = true;
    const recorder = state.recorder;
    if (recorder) {
      recorder.ondataavailable = null;
      recorder.onstop = null;
      recorder.onerror = null;
      try {
        if (recorder.state !== "inactive") recorder.stop();
      } catch {
        /* Tracks are stopped below even if MediaRecorder cannot stop cleanly. */
      }
    }
    try {
      state.stream?.getTracks().forEach((track) => {
        try {
          track.stop();
        } catch {
          /* Continue stopping the remaining tracks. */
        }
      });
    } catch {
      /* Ignore unusual MediaStream implementations without readable tracks. */
    }
    state.recorder = null;
    state.stream = null;
  }
  if (S.imRecordingState === state) S.imRecordingState = null;
  updateVoiceRecordingUi();
}

async function startVoiceRecording(button, pointer = {}) {
  if (S.imRecordingState?.active) return;
  const availability = voiceRecordingAvailability();
  if (!availability.available) throw new Error(availability.reason);
  const state = {
    active: true,
    cancel: false,
    released: false,
    startY: Number(pointer.clientY || 0),
    pointerId: pointer.pointerId,
    startedAt: 0,
    elapsed: 0,
    chunks: [],
    stream: null,
    recorder: null,
    timer: null,
    autoStop: false,
    error: "",
  };
  S.imRecordingState = state;
  updateVoiceRecordingUi();
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
  } catch (error) {
    S.imRecordingState = null;
    updateVoiceRecordingUi();
    throw new Error(error?.name === "NotAllowedError" ? "录音权限被拒绝" : "无法打开麦克风");
  }
  state.stream = stream;
  if (state.released || S.imRecordingState !== state) {
    stream.getTracks().forEach((track) => track.stop());
    if (S.imRecordingState === state) S.imRecordingState = null;
    updateVoiceRecordingUi();
    return;
  }
  const supportedMimeTypes = recorderMimeTypes();
  let mimeType = "";
  let recorder;
  let recorderError = null;
  for (const candidate of [...supportedMimeTypes, ""]) {
    try {
      recorder = candidate ? new MediaRecorder(stream, { mimeType: candidate }) : new MediaRecorder(stream);
      mimeType = candidate;
      recorderError = null;
      break;
    } catch (error) {
      recorderError = error;
    }
  }
  if (!recorder) {
    resetFailedVoiceRecording(state);
    throw new Error(recorderError?.name === "NotSupportedError" ? "当前浏览器不支持可用的录音格式" : "无法初始化录音器");
  }
  state.recorder = recorder;
  state.startedAt = performance.now();
  recorder.ondataavailable = (event) => {
    if (event.data?.size) state.chunks.push(event.data);
  };
  recorder.onstop = () => {
    clearInterval(state.timer);
    stream.getTracks().forEach((track) => track.stop());
    const durationMs = Math.max(0, performance.now() - state.startedAt);
    const canceled = state.cancel || !state.autoStop && state.released && durationMs < 1000;
    if (S.imRecordingState === state) S.imRecordingState = null;
    updateVoiceRecordingUi();
    if (state.error) {
      toast(`录音异常：${state.error}`, "error", 4200);
      return;
    }
    if (state.cancel) {
      toast("已取消录音");
      return;
    }
    if (canceled || durationMs < 1000 || !state.chunks.length) {
      toast("录音时间至少 1 秒", "error");
      return;
    }
    const type = state.chunks[0]?.type || recorder.mimeType || mimeType || "audio/webm";
    const extension = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
    const file = new File(state.chunks, `voice-${Date.now()}.${extension}`, { type });
    const localUrl = createChatObjectUrl(file);
    defineFileMetadata(file, "duration", durationMs);
    defineFileMetadata(file, "fileSize", file.size);
    defineFileMetadata(file, "tempFilePath", localUrl);
    void sendTimMediaFile("audio", file, { duration: Math.max(1, Math.round(durationMs / 1000)), localUrl }).catch((error) =>
      toast(error?.message || "语音发送失败", "error", 4200)
    );
  };
  recorder.onerror = (event) => {
    state.error = String(event?.error?.message || event?.error?.name || "录音器发生错误");
    state.cancel = true;
    if (recorder.state !== "inactive") {
      try {
        recorder.stop();
      } catch {
        resetFailedVoiceRecording(state);
        toast(`录音异常：${state.error}`, "error", 4200);
      }
    } else {
      resetFailedVoiceRecording(state);
      toast(`录音异常：${state.error}`, "error", 4200);
    }
  };
  try {
    recorder.start(250);
  } catch (error) {
    resetFailedVoiceRecording(state);
    throw new Error(error?.name === "NotSupportedError" ? "当前浏览器不支持可用的录音格式" : "录音器启动失败");
  }
  state.timer = setInterval(() => {
    state.elapsed = (performance.now() - state.startedAt) / 1000;
    updateVoiceRecordingUi();
    if (state.elapsed >= 60 && recorder.state === "recording") {
      state.autoStop = true;
      state.released = true;
      recorder.stop();
    }
  }, 200);
  try {
    if (pointer.pointerId != null) button?.setPointerCapture(pointer.pointerId);
  } catch {
    /* Pointer may already be released while permission prompt was open. */
  }
}

function moveVoiceRecording(pointer) {
  const state = S.imRecordingState;
  if (!state?.active || (state.pointerId != null && pointer.pointerId !== state.pointerId)) return;
  state.cancel = state.startY > 0 && state.startY - Number(pointer.clientY || 0) > 100;
  updateVoiceRecordingUi();
}

function finishVoiceRecording(pointer, cancel = false) {
  const state = S.imRecordingState;
  if (!state?.active || (state.pointerId != null && pointer?.pointerId != null && pointer.pointerId !== state.pointerId)) return;
  state.released = true;
  state.cancel = state.cancel || cancel;
  if (state.recorder && state.recorder.state !== "inactive") state.recorder.stop();
  else if (state.stream) state.stream.getTracks().forEach((track) => track.stop());
}

function chatAudioIdentity(audio) {
  return {
    id: String(audio?.dataset?.audioMessageId || "").trim(),
    messageRandom: String(audio?.dataset?.audioMessageRandom || "").trim(),
    messageSequence: String(audio?.dataset?.audioMessageSequence || "").trim(),
    timestamp: Number(audio?.dataset?.audioMessageTime || 0),
    source: String(audio?.dataset?.mediaSource || "").trim(),
    peer: String(audio?.dataset?.audioPeer || S.activePeer || "").trim(),
  };
}

function chatAudioRefreshKey(identity) {
  return [identity.peer, identity.messageRandom, identity.messageSequence, identity.id].join("|");
}

function chatAudioEntryMatchesIdentity(entry, identity) {
  if (!entry || entry.kind !== "audio" || String(entry.peer || "") !== identity.peer) return false;
  if (identity.id && String(entry.id || "") === identity.id) return true;
  if (
    identity.messageRandom &&
    String(entry.messageRandom || timMessageRandom(entry) || "") === identity.messageRandom
  ) {
    return true;
  }
  return Boolean(
    identity.messageSequence &&
      String(entry.sequence || timMessageSequence(entry) || "") === identity.messageSequence
  );
}

function chatAudioEntryHasRefreshedSource(entry, identity) {
  const candidateUrl = mediaUrl(entry?.media?.url);
  const currentUrl = mediaUrl(identity?.source);
  const sourceRequiresRenewal = isTencentRichMediaUrl(currentUrl);
  return Boolean(
    isRemoteMessageMediaUrl(candidateUrl) &&
      !isUnauthenticatedTencentRichMediaUrl(candidateUrl) &&
      (!currentUrl || !sourceRequiresRenewal || candidateUrl !== currentUrl)
  );
}

async function findSdkAudioMessage(identity) {
  const conversationID = `C2C${identity.peer}`;
  const me = String(S.user?.uid || S.user?.id || "");
  const deadline = Date.now() + CHAT_AUDIO_REFRESH_MAX_MS;
  const matchingMessage = (message) => {
    if (!message) return null;
    const entry = timMessageEntry(message, identity.peer, me);
    return chatAudioEntryMatchesIdentity(entry, identity) && chatAudioEntryHasRefreshedSource(entry, identity)
      ? { message, entry }
      : null;
  };
  if (identity.id && typeof S.chat.findMessage === "function") {
    try {
      const localMatch = matchingMessage(S.chat.findMessage(identity.id));
      if (localMatch) return localMatch;
    } catch {
      /* Continue with bounded remote lookup when the local cache is unavailable. */
    }
  }
  if (
    Number.isFinite(identity.timestamp) &&
    identity.timestamp > 0 &&
    typeof S.chat.getMessageListHopping === "function"
  ) {
    try {
      const hoppingResult = await withTimeout(
        S.chat.getMessageListHopping({
          conversationID,
          time: Math.floor(identity.timestamp / 1000),
          count: CHAT_AUDIO_REFRESH_PAGE_SIZE,
          direction: 0,
        }),
        6000,
        "定位语音消息"
      );
      const hoppingData =
        hoppingResult?.data && typeof hoppingResult.data === "object" ? hoppingResult.data : hoppingResult || {};
      const hoppingMessages = Array.isArray(hoppingData.messageList) ? hoppingData.messageList : [];
      for (const message of hoppingMessages) {
        const match = matchingMessage(message);
        if (match) return match;
      }
    } catch {
      /* Fall back to a small bounded history scan. */
    }
  }
  const seenCursors = new Set();
  let nextReqMessageID = "";
  for (let page = 0; page < CHAT_AUDIO_REFRESH_MAX_PAGES; page += 1) {
    const remainingMs = deadline - Date.now();
    if (remainingMs <= 0) return null;
    const options = { conversationID, count: CHAT_AUDIO_REFRESH_PAGE_SIZE };
    if (nextReqMessageID) options.nextReqMessageID = nextReqMessageID;
    const result = await withTimeout(
      S.chat.getMessageList(options),
      Math.min(6000, remainingMs),
      "刷新语音播放地址"
    );
    const data = result?.data && typeof result.data === "object" ? result.data : result || {};
    const messages = Array.isArray(data.messageList) ? data.messageList : [];
    for (const message of messages) {
      const match = matchingMessage(message);
      if (match) return match;
    }
    const completed = data.isCompleted === true || String(data.isCompleted || "").toLowerCase() === "true";
    const cursor = String(data.nextReqMessageID || "").trim();
    if (completed || !cursor || seenCursors.has(cursor)) return null;
    seenCursors.add(cursor);
    nextReqMessageID = cursor;
  }
  return null;
}

function updateRefreshedChatAudioEntry(identity, sdkMessage, sdkEntry) {
  const current = findChatMessageByIdentity(
    identity.id,
    identity.messageRandom,
    identity.messageSequence,
    identity.peer
  );
  if (!current) throw new Error("这条语音已不在当前聊天记录中");
  const refreshedUrl = mediaUrl(sdkEntry?.media?.url);
  if (!chatAudioEntryHasRefreshedSource(sdkEntry, identity)) {
    throw new Error("语音播放地址仍未更新，请稍后重试");
  }
  const next = {
    ...current,
    ...sdkEntry,
    id: sdkEntry.id || current.id,
    msgKey: sdkEntry.msgKey || current.msgKey || "",
    sequence: sdkEntry.sequence || current.sequence || "",
    messageRandom: sdkEntry.messageRandom || current.messageRandom || "",
    peer: identity.peer,
    media: { ...(current.media || {}), ...(sdkEntry.media || {}), url: refreshedUrl },
    rawMessage: sdkMessage,
    voiceText: sdkEntry.voiceText || current.voiceText || "",
    voiceTextStatus:
      sdkEntry.voiceText || Number(sdkEntry.voiceTextStatus)
        ? Number(sdkEntry.voiceTextStatus || 0)
        : Number(current.voiceTextStatus || 0),
  };
  const index = S.imMessages.indexOf(current);
  if (index < 0) throw new Error("这条语音已不在当前聊天记录中");
  S.imMessages[index] = next;
  archiveMessageBestEffort(next, next.type === "mine" ? "outgoing" : "incoming");
  return next;
}

function applyRefreshedChatAudioSource(audio, entry) {
  if (!audio?.isConnected) return;
  const source = mediaUrl(entry?.media?.url);
  if (!source) return;
  clearChatMediaRetryState(audio.dataset.mediaSource);
  audio.dataset.audioMessageId = String(entry.id || audio.dataset.audioMessageId || "");
  audio.dataset.audioMessageRandom = String(
    entry.messageRandom || timMessageRandom(entry) || audio.dataset.audioMessageRandom || ""
  );
  audio.dataset.audioMessageSequence = String(
    entry.sequence || timMessageSequence(entry) || audio.dataset.audioMessageSequence || ""
  );
  audio.dataset.audioMessageTime = String(entry.timestamp || audio.dataset.audioMessageTime || "");
  audio.dataset.audioPeer = String(entry.peer || audio.dataset.audioPeer || "");
  audio.dataset.audioSourceNeedsRefresh = "0";
  audio.dataset.audioSourceRefreshAttempted = source;
  audio.dataset.mediaSource = source;
  audio.dataset.mediaRetryCount = "0";
  audio.dataset.mediaFailed = "0";
  audio.dataset.mediaRetryPending = "1";
  audio.hidden = false;
  setChatPlaybackFallback(audio, "", false);
  audio.src = source;
  try {
    audio.load();
  } finally {
    audio.dataset.mediaRetryPending = "0";
  }
}

function setChatAudioRefreshFailure(audio, error) {
  if (!audio?.isConnected) return;
  const detail = localizedSystemText(error?.message || error, "语音播放地址刷新失败，请稍后重试");
  audio.dataset.mediaRetryPending = "0";
  audio.dataset.mediaFailed = "1";
  audio.hidden = true;
  setChatPlaybackFallback(audio, detail || "语音播放地址刷新失败，请稍后重试", true);
}

function canRefreshChatAudioSourceFromSdk() {
  if (!(S.imConnected && S.imMode === "sdk" && S.chat && typeof S.chat.getMessageList === "function")) {
    return false;
  }
  try {
    return typeof S.chat.isReady !== "function" || S.chat.isReady();
  } catch {
    return false;
  }
}

async function refreshChatAudioSource(audio, { resumePlayback = false } = {}) {
  const identity = chatAudioIdentity(audio);
  if (!identity.peer || (!identity.id && !identity.messageRandom && !identity.messageSequence)) {
    const error = new Error("无法定位这条语音消息");
    setChatAudioRefreshFailure(audio, error);
    throw error;
  }
  if (!canRefreshChatAudioSourceFromSdk()) {
    const error = new Error("语音播放地址已失效，请等待实时消息连接后重试");
    setChatAudioRefreshFailure(audio, error);
    throw error;
  }

  const key = chatAudioRefreshKey(identity);
  let pending = S.imAudioSourceRefreshes.get(key);
  if (!pending) {
    const generation = S.sessionGeneration;
    const chat = S.chat;
    pending = (async () => {
      let found;
      try {
        found = await findSdkAudioMessage(identity);
      } catch (error) {
        if (error instanceof AuthExpiredError) throw error;
        throw new Error("语音播放地址刷新失败，请稍后重试");
      }
      if (generation !== S.sessionGeneration || chat !== S.chat) {
        throw new Error("实时消息连接已变化，请重新尝试播放");
      }
      if (!found) throw new Error("未能从实时消息记录中找到这条语音，请稍后重试");
      return updateRefreshedChatAudioEntry(identity, found.message, found.entry);
    })().finally(() => {
      if (S.imAudioSourceRefreshes.get(key) === pending) S.imAudioSourceRefreshes.delete(key);
    });
    S.imAudioSourceRefreshes.set(key, pending);
  }

  let entry;
  try {
    entry = await pending;
    applyRefreshedChatAudioSource(audio, entry);
  } catch (error) {
    setChatAudioRefreshFailure(audio, error);
    throw error;
  }
  if (resumePlayback && audio.isConnected) {
    audio.dataset.playbackRequested = "1";
    try {
      await audio.play();
      syncChatAudioPlaybackUi(audio);
    } catch (error) {
      audio.dataset.playbackRequested = "0";
      if (error?.name === "NotAllowedError") {
        throw new Error("语音地址已刷新，请再次点击播放");
      }
      throw error;
    }
  }
  return entry;
}

async function recoverChatAudioPlayback(audio, { resumePlayback = true, manual = true } = {}) {
  const source = String(audio?.dataset?.mediaSource || "").trim();
  const mustRefresh =
    audio?.dataset?.audioSourceNeedsRefresh === "1" || isUnauthenticatedTencentRichMediaUrl(source);
  const shouldRefresh = mustRefresh || isTencentRichMediaUrl(source);
  if (!shouldRefresh || (!mustRefresh && !canRefreshChatAudioSourceFromSdk())) {
    reloadChatPlayback(audio, { manual });
    return false;
  }
  try {
    await refreshChatAudioSource(audio, { resumePlayback });
    return true;
  } catch (error) {
    if (error instanceof AuthExpiredError || mustRefresh) throw error;
    reloadChatPlayback(audio, { manual });
    return false;
  }
}

function syncChatAudioPlaybackUi(audio) {
  const wrap = audio?.closest?.(".chat-audio");
  const button = wrap?.querySelector("[data-audio-control], .chat-audio-button");
  if (!wrap || !button) return;
  const duration = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
  const current = Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
  const ratio = duration > 0 ? Math.max(0, Math.min(1, current / duration)) : 0;
  const playing = !audio.paused && !audio.ended;
  const completed = Boolean(audio.ended || (duration > 0 && ratio >= 0.999));
  wrap.classList.toggle("is-playing", playing);
  wrap.classList.toggle("is-complete", completed);
  button.setAttribute("aria-pressed", playing ? "true" : "false");
  const status = button.querySelector("[data-audio-status]");
  if (status) status.textContent = playing ? "暂停语音" : completed ? "重新播放" : current > 0 ? "继续播放" : "播放语音";
  const durationLabel = button.querySelector("[data-audio-duration]");
  if (durationLabel && duration > 0) durationLabel.textContent = `${Math.max(1, Math.round(duration))} 秒`;
  const progress = button.querySelector("[data-audio-progress]");
  if (progress) progress.style.transform = `scaleX(${ratio})`;
}

async function toggleChatAudioPlayback(button) {
  const audio = button?.closest("[data-playback-wrap]")?.querySelector("audio[data-audio-message-id]");
  if (!audio) throw new Error("语音播放控件不可用");
  const source = String(audio.dataset.mediaSource || "").trim();
  if (
    audio.dataset.mediaFailed === "1" ||
    audio.dataset.audioSourceNeedsRefresh === "1" ||
    isUnauthenticatedTencentRichMediaUrl(source)
  ) {
    await recoverChatAudioPlayback(audio, { resumePlayback: true, manual: true });
    return;
  }
  if (!audio.paused) {
    audio.dataset.playbackRequested = "0";
    audio.pause();
    syncChatAudioPlaybackUi(audio);
    return;
  }
  audio.dataset.playbackRequested = "1";
  await audio.play();
  syncChatAudioPlaybackUi(audio);
}

let activeMediaGallery = null;

function ensureChatMediaViewer() {
  let dialog = $("chat-media-viewer");
  if (dialog) return dialog;
  dialog = document.createElement("dialog");
  dialog.id = "chat-media-viewer";
  dialog.className = "chat-media-viewer";
  dialog.innerHTML = `<div class="chat-viewer-bar"><strong data-viewer-title>媒体预览</strong><div class="chat-viewer-actions"><button type="button" data-action="prev-viewer-media" hidden>上一张</button><button type="button" data-action="next-viewer-media" hidden>下一张</button><button type="button" data-action="close-chat-media">关闭</button></div></div><div class="chat-viewer-body ui-scrollbar ui-scrollbar--dark" data-viewer-body></div>`;
  document.body.appendChild(dialog);
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    closeChatMediaViewer();
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog || event.target?.matches?.("[data-viewer-body]")) {
      closeChatMediaViewer();
    }
  });
  dialog.addEventListener("keydown", (event) => {
    if (!activeMediaGallery || activeMediaGallery.urls.length <= 1) return;
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      stepMediaGalleryViewer(-1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      stepMediaGalleryViewer(1);
    }
  });
  let touchStartX = 0;
  let touchStartY = 0;
  dialog.addEventListener(
    "touchstart",
    (event) => {
      const touch = event.touches?.[0];
      if (!touch) return;
      touchStartX = touch.clientX;
      touchStartY = touch.clientY;
    },
    { passive: true }
  );
  dialog.addEventListener(
    "touchend",
    (event) => {
      if (!activeMediaGallery || activeMediaGallery.urls.length <= 1) return;
      const touch = event.changedTouches?.[0];
      if (!touch) return;
      const dx = touch.clientX - touchStartX;
      const dy = touch.clientY - touchStartY;
      if (Math.abs(dx) >= 42 && Math.abs(dx) > Math.abs(dy) * 1.2) {
        stepMediaGalleryViewer(dx < 0 ? 1 : -1);
      }
    },
    { passive: true }
  );
  return dialog;
}

function chatMediaRetryState(source, { reset = false } = {}) {
  const key = String(source || "").trim();
  if (!key) return { attempt: 0, failed: false };
  if (reset || !S.imMediaRetryState.has(key)) {
    if (!S.imMediaRetryState.has(key) && S.imMediaRetryState.size >= 200) {
      S.imMediaRetryState.delete(S.imMediaRetryState.keys().next().value);
    }
    S.imMediaRetryState.set(key, { attempt: 0, failed: false });
  }
  return S.imMediaRetryState.get(key);
}

function clearChatMediaRetryState(source) {
  const key = String(source || "").trim();
  if (key) S.imMediaRetryState.delete(key);
}

function setChatMediaFallback(image, text = "", visible = false) {
  const fallback = image?.parentElement?.querySelector("[data-media-fallback]");
  if (!fallback) return;
  if (text) fallback.textContent = text;
  fallback.hidden = !visible;
}

function reloadChatMediaImage(image, { manual = false } = {}) {
  if (!image?.isConnected) return;
  const source = String(image.dataset.mediaSource || "").trim();
  if (!source) return;
  chatMediaRetryState(source, { reset: manual });
  if (manual) image.dataset.mediaRetryCount = "0";
  image.dataset.mediaFailed = "0";
  image.dataset.mediaRetryPending = "0";
  image.hidden = true;
  setChatMediaFallback(image, manual ? "正在重新加载图片…" : "图片加载中，正在重试…", true);
  image.removeAttribute("src");
  requestAnimationFrame(() => {
    if (!image.isConnected) return;
    image.hidden = false;
    image.src = source;
  });
}

function handleChatMediaLoad(image) {
  clearChatMediaRetryState(image.dataset.mediaSource);
  image.dataset.mediaRetryCount = "0";
  image.dataset.mediaRetryPending = "0";
  image.dataset.mediaFailed = "0";
  image.hidden = false;
  setChatMediaFallback(image, "", false);
  scheduleChatLogBottomMaintenance(image);
}

function handleChatMediaError(image) {
  if (!image?.isConnected || image.dataset.mediaRetryPending === "1") return;
  const source = String(image.dataset.mediaSource || "").trim();
  if (!source) return;
  const retryState = chatMediaRetryState(source);
  const attempt = Math.max(0, Number(retryState.attempt || 0));
  image.hidden = true;
  if (attempt >= CHAT_MEDIA_RETRY_DELAYS_MS.length) {
    retryState.failed = true;
    image.dataset.mediaFailed = "1";
    setChatMediaFallback(image, "图片加载失败，点击重试", true);
    return;
  }
  image.dataset.mediaRetryPending = "1";
  retryState.attempt = attempt + 1;
  retryState.failed = false;
  image.dataset.mediaRetryCount = String(attempt + 1);
  setChatMediaFallback(image, `图片加载中，正在重试（${attempt + 1}/${CHAT_MEDIA_RETRY_DELAYS_MS.length}）`, true);
  if (attempt === 0 && S.activePeer) schedulePeerMediaReconcile(S.activePeer);
  setTimeout(() => {
    if (!image.isConnected) return;
    image.dataset.mediaRetryPending = "0";
    reloadChatMediaImage(image);
  }, CHAT_MEDIA_RETRY_DELAYS_MS[attempt]);
}

function setChatPlaybackFallback(media, text = "", visible = false) {
  const wrap = media?.closest?.("[data-playback-wrap]");
  const fallback = wrap?.querySelector("[data-playback-fallback]");
  if (!fallback) return;
  wrap.classList.toggle("is-media-failed", visible);
  const label = fallback.querySelector("span");
  if (label && text) label.textContent = text;
  fallback.hidden = !visible;
}

function reloadChatPlayback(media, { manual = false } = {}) {
  if (!media?.isConnected) return;
  const source = String(media.dataset.mediaSource || "").trim();
  if (!source) return;
  chatMediaRetryState(source, { reset: manual });
  if (manual) media.dataset.mediaRetryCount = "0";
  media.dataset.mediaFailed = "0";
  media.dataset.mediaRetryPending = "1";
  media.hidden = true;
  setChatPlaybackFallback(media, manual ? "正在重新加载媒体…" : "媒体加载中，正在重试…", true);
  if (isMomentVideo(media)) {
    const retryButton = media.closest("[data-playback-wrap]")?.querySelector('[data-action="retry-chat-playback"]');
    if (retryButton) retryButton.hidden = true;
  }
  media.removeAttribute("src");
  try {
    media.load();
  } catch {
    /* Resetting the media element is best effort. */
  }
  requestAnimationFrame(() => {
    if (!media.isConnected) return;
    media.dataset.mediaRetryPending = "0";
    media.hidden = false;
    media.src = source;
    try {
      media.load();
    } catch {
      /* The next media error event will expose the manual retry state. */
    }
  });
}

function handleChatPlaybackLoaded(media) {
  if (isMomentVideo(media) && media.dataset.compatPending === "1") return;
  clearChatMediaRetryState(media.dataset.mediaSource);
  media.dataset.mediaRetryCount = "0";
  media.dataset.mediaRetryPending = "0";
  media.dataset.mediaFailed = "0";
  media.hidden = false;
  setChatPlaybackFallback(media, "", false);
  if (isMomentVideo(media)) {
    setMomentVideoStartVisible(media, false);
    setMomentVideoState(media, media.dataset.mediaMode === "compat" ? "compat-ready" : "original-ready");
  }
  if (media.matches?.("audio[data-audio-message-id]")) {
    media.dataset.audioSourceNeedsRefresh = "0";
    media.dataset.audioSourceRefreshAttempted = "";
  }
  scheduleChatLogBottomMaintenance(media);
}

function isMomentVideo(media) {
  return Boolean(media?.matches?.('video[data-moment-video="true"]'));
}

function setMomentVideoState(video, state) {
  const next = String(state || "poster");
  if (video?.dataset) video.dataset.videoState = next;
  const wrap = video?.closest?.("[data-playback-wrap]");
  if (wrap?.dataset) wrap.dataset.videoWrapState = next;
}

function setMomentVideoStartVisible(video, visible) {
  const button = video?.closest?.("[data-playback-wrap]")?.querySelector?.('[data-action="play-moment-video"]');
  if (button) button.hidden = !visible;
}

function cancelMomentVideoCompatibility(video, { message = "" } = {}) {
  if (!isMomentVideo(video)) return;
  const controller = S.momentVideoCompatControllers.get(video);
  if (controller) controller.abort();
  S.momentVideoCompatControllers.delete(video);
  if (S.momentVideoCompatActive === video) S.momentVideoCompatActive = null;
  if (video.dataset.compatPending !== "1") return;
  video.dataset.compatSequence = String((Number(video.dataset.compatSequence || 0) + 1) % 1000000);
  video.dataset.compatPending = "0";
  video.dataset.mediaRetryPending = "0";
  if (message && video.isConnected) {
    video.dataset.mediaFailed = "1";
    setMomentVideoState(video, "failed");
    setMomentVideoFallback(video, message, { retry: true });
  }
}

function cancelMomentVideoCompatibilityWork(container = document, { message = "" } = {}) {
  container?.querySelectorAll?.('video[data-moment-video="true"]').forEach((video) => {
    cancelMomentVideoCompatibility(video, { message });
  });
}

function suspendMomentVideos(container = document, { cancelCompat = false } = {}) {
  container?.querySelectorAll?.('video[data-moment-video="true"]').forEach((video) => {
    try {
      video.pause();
    } catch {
      /* Pausing detached media is best effort. */
    }
    if (cancelCompat) {
      cancelMomentVideoCompatibility(video, {
        message: "兼容版本仍在后台准备，点击后继续查询",
      });
    }
  });
}

async function startMomentVideoPlayback(video) {
  if (!isMomentVideo(video) || !video.isConnected) return;
  const source = String(video.dataset.originalSource || "").trim();
  if (!source) {
    failMomentVideoCompatibility(video, "视频地址不可用", { retry: false });
    return;
  }
  cancelMomentVideoCompatibility(video);
  video.dataset.playbackRequested = "1";
  video.dataset.mediaMode = "original";
  video.dataset.mediaSource = source;
  video.dataset.compatUnavailable = "0";
  video.dataset.mediaFailed = "0";
  video.dataset.mediaRetryCount = "0";
  video.dataset.mediaRetryPending = "1";
  video.dataset.videoFrameUnsupported = "0";
  video.dataset.videoFramePresented = "0";
  video.dataset.videoFrameCheckStartedAt = String(Date.now());
  setMomentVideoState(video, "original-loading");
  setMomentVideoStartVisible(video, false);
  setChatPlaybackFallback(video, "", false);
  video.hidden = false;
  video.removeAttribute("src");
  try {
    video.load();
  } catch {
    /* Reset the poster-only element before attaching the source. */
  }
  video.dataset.mediaRetryPending = "0";
  video.src = source;
  try {
    video.load();
    await video.play();
  } catch {
    if (!video.error && video.isConnected) {
      const button = video.closest?.("[data-playback-wrap]")?.querySelector?.('[data-action="play-moment-video"]');
      if (button) button.textContent = "再次播放";
      setMomentVideoStartVisible(video, true);
      setChatPlaybackFallback(video, "", false);
    }
  }
}

function momentVideoCompatUrl(value, action) {
  const path = String(value || "").trim();
  const suffix = action === "play" ? "play" : "status";
  return new RegExp(`^/api/media/compat-video/[0-9a-f]{64}/${suffix}$`).test(path) ? path : "";
}

function setMomentVideoFallback(video, text, { retry = false } = {}) {
  setChatPlaybackFallback(video, text, true);
  const retryButton = video?.closest?.("[data-playback-wrap]")?.querySelector('[data-action="retry-chat-playback"]');
  if (retryButton) {
    retryButton.hidden = !retry;
    retryButton.disabled = !retry;
  }
}

function cancelPendingVideoFrameCallback(video) {
  const callbackId = Number(video?.dataset?.videoFrameCallbackId || NaN);
  if (Number.isFinite(callbackId) && typeof video.cancelVideoFrameCallback === "function") {
    try {
      video.cancelVideoFrameCallback(callbackId);
    } catch {
      /* The callback may already have fired or been canceled by a source reset. */
    }
  }
  if (video?.dataset) {
    video.dataset.videoFrameCallbackId = "";
    video.dataset.videoFrameCallbackPending = "0";
  }
}

function failMomentVideoCompatibility(
  video,
  text = "视频暂时无法播放",
  { retry = true, retryOnOnline = false } = {}
) {
  if (!video?.isConnected) return;
  cancelMomentVideoCompatibility(video);
  cancelPendingVideoFrameCallback(video);
  video.pause();
  video.hidden = true;
  video.dataset.compatPending = "0";
  video.dataset.compatUnavailable = "1";
  video.dataset.mediaRetryPending = "0";
  video.dataset.mediaFailed = "1";
  video.dataset.videoFrameUnsupported = "1";
  video.dataset.compatRetryOnOnline = retryOnOnline ? "1" : "0";
  setMomentVideoState(video, "failed");
  setMomentVideoStartVisible(video, false);
  setMomentVideoFallback(video, text, { retry });
}

function applyMomentVideoCompatibility(video, data, { resumePlayback = false } = {}) {
  if (!video?.isConnected) return false;
  const playbackUrl = momentVideoCompatUrl(data?.playback_url, "play");
  if (!playbackUrl) return false;
  clearChatMediaRetryState(video.dataset.mediaSource);
  video.dataset.mediaMode = "compat";
  video.dataset.mediaSource = playbackUrl;
  video.dataset.compatPending = "0";
  video.dataset.compatUnavailable = "0";
  video.dataset.compatRetryOnOnline = "0";
  video.dataset.mediaFailed = "0";
  video.dataset.mediaRetryCount = "0";
  video.dataset.mediaRetryPending = "1";
  video.dataset.videoFramePresented = "0";
  video.dataset.videoFrameCheckStartedAt = "0";
  video.dataset.videoFrameUnsupported = "0";
  setMomentVideoState(video, "compat-loading");
  setMomentVideoStartVisible(video, false);
  video.hidden = false;
  setMomentVideoFallback(video, "兼容版本已就绪，正在加载…");
  cancelPendingVideoFrameCallback(video);
  video.removeAttribute("src");
  try {
    video.load();
  } catch {
    /* Resetting before the compatibility source is best effort. */
  }
  requestAnimationFrame(() => {
    if (!video.isConnected || video.dataset.mediaMode !== "compat") return;
    video.dataset.mediaRetryPending = "0";
    video.src = playbackUrl;
    try {
      video.load();
    } catch {
      failMomentVideoCompatibility(video);
      return;
    }
    if (resumePlayback) {
      const resume = () => {
        if (!video.isConnected || video.dataset.mediaMode !== "compat") return;
        video.play().catch(() => {
          // Mobile browsers may require another user gesture after async source replacement.
        });
      };
      video.addEventListener("canplay", resume, { once: true });
    }
  });
  return true;
}

function momentVideoFailureText(data, fallback = "视频暂时无法播放") {
  const detail = data?.detail;
  const detailText =
    detail && typeof detail === "object"
      ? detail.message || detail.error || ""
      : detail;
  return localizedSystemText(data?.message || detailText || fallback, fallback);
}

function isTransientMomentVideoRequest(value) {
  const status = Number(value?.status || 0);
  if (value instanceof ApiRequestError) return value.retryable;
  return status === 408 || status === 425 || status === 429 || status >= 500;
}

function momentVideoRequestFailure(value, data = {}) {
  const status = Number(value?.status || 0);
  const kind = value instanceof ApiRequestError ? value.kind : "";
  if (kind === "offline") {
    return {
      text: "网络连接不可用，联网后将自动重试兼容处理",
      retry: true,
      retryOnOnline: true,
    };
  }
  if (kind === "network") {
    return {
      text: "网络连接失败，联网后将自动重试兼容处理",
      retry: true,
      retryOnOnline: true,
    };
  }
  if (kind === "timeout") {
    return { text: "视频兼容服务响应超时，请稍后重试", retry: true, retryOnOnline: false };
  }
  if (kind === "invalid-response") {
    return { text: "视频兼容服务返回异常，请稍后重试", retry: true, retryOnOnline: false };
  }
  if (status === 429) {
    return {
      text: momentVideoFailureText(data, "视频兼容请求过于频繁，请稍后重试"),
      retry: data?.retryable !== false,
      retryOnOnline: false,
    };
  }
  if (status >= 500) {
    return {
      text: momentVideoFailureText(data, "视频兼容服务暂时不可用，请稍后重试"),
      retry: data?.retryable !== false,
      retryOnOnline: false,
    };
  }
  const explicitRetryable = typeof data?.retryable === "boolean" ? data.retryable : null;
  return {
    text: momentVideoFailureText(data),
    retry: explicitRetryable ?? (status > 0 ? isTransientMomentVideoRequest(value) : true),
    retryOnOnline: false,
  };
}

function waitForMomentVideoPoll(delay, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const cleanup = () => {
      signal?.removeEventListener("abort", onAbort);
      window.removeEventListener("online", onOnline);
    };
    const onAbort = () => {
      clearTimeout(timer);
      cleanup();
      reject(new DOMException("Aborted", "AbortError"));
    };
    const onOnline = () => {
      clearTimeout(timer);
      cleanup();
      resolve();
    };
    const timer = setTimeout(() => {
      cleanup();
      resolve();
    }, delay);
    signal?.addEventListener("abort", onAbort, { once: true });
    window.addEventListener("online", onOnline, { once: true });
  });
}

function retryMomentVideoCompatibilityAfterOnline() {
  if (!S.authenticated || document.hidden || S.momentVideoCompatActive) return;
  const video = [...document.querySelectorAll('video[data-moment-video="true"]')].find(
    (candidate) =>
      candidate.isConnected &&
      candidate.dataset.compatRetryOnOnline === "1" &&
      candidate.dataset.playbackRequested === "1"
  );
  if (!video) return;
  video.dataset.compatRetryOnOnline = "0";
  void prepareMomentVideoCompatibility(video);
}

async function prepareMomentVideoCompatibility(video, { retry = false } = {}) {
  if (!isMomentVideo(video) || !video.isConnected || video.dataset.mediaMode === "compat") return;
  if (video.dataset.compatPending === "1") return;
  if (!S.momentVideoCompatEnabled) {
    failMomentVideoCompatibility(video, "当前运行模式不支持该视频格式转换");
    return;
  }
  if (S.momentVideoCompatActive && S.momentVideoCompatActive !== video) {
    failMomentVideoCompatibility(video, "另一个视频正在准备兼容版本，请稍后重试");
    return;
  }
  const sourceUrl = String(video.dataset.originalSource || "").trim();
  const postId = String(video.dataset.postId || "").trim();
  if (!sourceUrl || !postId) {
    failMomentVideoCompatibility(video);
    return;
  }
  const sequence = String((Number(video.dataset.compatSequence || 0) + 1) % 1000000);
  const resumePlayback = video.dataset.playbackRequested === "1";
  const startedAt = Date.now();
  const controller = new AbortController();
  S.momentVideoCompatActive = video;
  S.momentVideoCompatControllers.set(video, controller);
  video.dataset.compatSequence = sequence;
  video.dataset.compatPending = "1";
  video.dataset.compatUnavailable = "0";
  video.dataset.mediaRetryPending = "1";
  video.pause();
  video.hidden = true;
  setMomentVideoState(video, "compat-processing");
  setMomentVideoStartVisible(video, false);
  setMomentVideoFallback(video, "正在准备兼容版本…");
  cancelPendingVideoFrameCallback(video);
  video.removeAttribute("src");
  try {
    video.load();
  } catch {
    /* Stop the incompatible source while the worker prepares the derivative. */
  }

  try {
    const prepared = await api("/api/media/compat-video/prepare", {
      method: "POST",
      body: JSON.stringify({ source_url: sourceUrl, post_id: postId, retry: Boolean(retry) }),
      timeout: 15000,
      signal: controller.signal,
    });
    if (!video.isConnected || video.dataset.compatSequence !== sequence) return;
    let data = prepared.data || {};
    if (!prepared.ok || data.status === "failed") {
      const failure = momentVideoRequestFailure(prepared, data);
      failMomentVideoCompatibility(video, failure.text, failure);
      return;
    }
    if (data.status === "ready") {
      if (!applyMomentVideoCompatibility(video, data, { resumePlayback })) {
        failMomentVideoCompatibility(video);
      }
      return;
    }
    let statusUrl = momentVideoCompatUrl(data.status_url, "status");
    if (data.status !== "processing" || !statusUrl) {
      failMomentVideoCompatibility(video);
      return;
    }

    let pollAttempt = 0;
    let suggestedPollDelay = 0;
    while (
      video.isConnected &&
      video.dataset.compatSequence === sequence &&
      Date.now() - startedAt < MOMENT_VIDEO_COMPAT_TIMEOUT_MS
    ) {
      const retryAfter = Math.max(
        suggestedPollDelay,
        MOMENT_VIDEO_COMPAT_POLL_DELAYS_MS[
          Math.min(pollAttempt, MOMENT_VIDEO_COMPAT_POLL_DELAYS_MS.length - 1)
        ]
      );
      suggestedPollDelay = 0;
      pollAttempt += 1;
      await waitForMomentVideoPoll(retryAfter, controller.signal);
      if (!video.isConnected || video.dataset.compatSequence !== sequence) return;
      let status = null;
      try {
        status = await api(statusUrl, { timeout: 12000, signal: controller.signal });
      } catch (error) {
        if (error instanceof ApiRequestError && error.retryable) {
          suggestedPollDelay = error.retryAfterMs;
          const failure = momentVideoRequestFailure(error);
          setMomentVideoFallback(
            video,
            failure.retryOnOnline
              ? "网络连接已中断，联网后继续查询兼容版本…"
              : "视频兼容服务暂时不可用，正在继续查询…"
          );
          continue;
        }
        throw error;
      }
      if (!video.isConnected || video.dataset.compatSequence !== sequence) return;
      data = status.data || {};
      if (!status.ok && isTransientMomentVideoRequest(status)) {
        suggestedPollDelay = status.retryAfterMs;
        setMomentVideoFallback(video, "视频兼容服务暂时不可用，正在继续查询…");
        continue;
      }
      if (!status.ok || data.status === "failed") {
        const failure = momentVideoRequestFailure(status, data);
        failMomentVideoCompatibility(video, failure.text, failure);
        return;
      }
      if (data.status === "ready") {
        if (!applyMomentVideoCompatibility(video, data, { resumePlayback })) {
          failMomentVideoCompatibility(video);
        }
        return;
      }
      statusUrl = momentVideoCompatUrl(data.status_url || statusUrl, "status");
      if (data.status !== "processing" || !statusUrl) {
        failMomentVideoCompatibility(video);
        return;
      }
      setMomentVideoFallback(video, "正在准备兼容版本…");
    }
    if (video.isConnected && video.dataset.compatSequence === sequence) {
      failMomentVideoCompatibility(video, "兼容版本准备超时，请稍后重试");
    }
  } catch (error) {
    if (!video.isConnected || video.dataset.compatSequence !== sequence) return;
    if (error instanceof AuthExpiredError) return;
    if (error?.name === "AbortError") return;
    const failure = momentVideoRequestFailure(error);
    failMomentVideoCompatibility(video, failure.text, failure);
  } finally {
    if (S.momentVideoCompatControllers.get(video) === controller) {
      S.momentVideoCompatControllers.delete(video);
    }
    if (S.momentVideoCompatActive === video) S.momentVideoCompatActive = null;
  }
}

function scheduleVideoFrameCompatibilityCheck(video) {
  if (!video?.isConnected || video.dataset.videoFrameCheckPending === "1") return;
  if (
    isMomentVideo(video) &&
    video.dataset.mediaMode !== "compat" &&
    video.dataset.playbackRequested !== "1" &&
    video.paused
  ) {
    return;
  }
  const source = String(video.dataset.mediaSource || video.currentSrc || "");
  const startedAt = Number(video.dataset.videoFrameCheckStartedAt || 0) || Date.now();
  video.dataset.videoFrameCheckStartedAt = String(startedAt);
  const canObserveFrame = !video.paused && typeof video.requestVideoFrameCallback === "function";
  if (canObserveFrame && video.dataset.videoFrameCallbackPending !== "1") {
    video.dataset.videoFrameCallbackPending = "1";
    const callbackId = video.requestVideoFrameCallback(() => {
      if (video.dataset.videoFrameCallbackId !== String(callbackId)) return;
      video.dataset.videoFrameCallbackId = "";
      video.dataset.videoFrameCallbackPending = "0";
      if (!video.isConnected || String(video.dataset.mediaSource || video.currentSrc || "") !== source) return;
      video.dataset.videoFramePresented = "1";
      video.dataset.videoFrameUnsupported = "0";
      video.dataset.videoFrameCheckStartedAt = "0";
    });
    video.dataset.videoFrameCallbackId = String(callbackId);
  }
  if (
    video.videoWidth > 0 &&
    video.videoHeight > 0 &&
    (!canObserveFrame || video.dataset.videoFramePresented === "1")
  ) {
    video.dataset.videoFrameUnsupported = "0";
    video.dataset.videoFrameCheckStartedAt = "0";
    return;
  }
  video.dataset.videoFrameCheckPending = "1";
  setTimeout(() => {
    if (!video.isConnected) return;
    video.dataset.videoFrameCheckPending = "0";
    if (String(video.dataset.mediaSource || video.currentSrc || "") !== source) return;
    if (
      video.videoWidth > 0 &&
      video.videoHeight > 0 &&
      (!canObserveFrame || video.dataset.videoFramePresented === "1")
    ) {
      video.dataset.videoFrameUnsupported = "0";
      video.dataset.videoFrameCheckStartedAt = "0";
      return;
    }
    const compatMoment = isMomentVideo(video) && video.dataset.mediaMode === "compat";
    if (
      Date.now() - startedAt < MOMENT_VIDEO_INITIAL_FRAME_WAIT_MS &&
      (compatMoment || !video.paused)
    ) {
      scheduleVideoFrameCompatibilityCheck(video);
      return;
    }
    if (video.paused && !compatMoment) return;
    if (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) {
      if (isMomentVideo(video)) {
        if (video.dataset.mediaMode !== "compat") {
          void prepareMomentVideoCompatibility(video);
        } else {
          failMomentVideoCompatibility(video);
        }
      }
      return;
    }
    video.dataset.videoFrameUnsupported = "1";
    if (isMomentVideo(video) && video.dataset.mediaMode !== "compat") {
      void prepareMomentVideoCompatibility(video);
      return;
    }
    video.pause();
    video.hidden = true;
    video.dataset.mediaFailed = "1";
    if (isMomentVideo(video)) {
      failMomentVideoCompatibility(video, "当前浏览器暂时无法播放此视频");
    } else {
      setChatPlaybackFallback(video, "当前浏览器暂时无法播放此视频", true);
    }
  }, MOMENT_VIDEO_FRAME_CHECK_MS);
}

function handleChatPlaybackError(media) {
  if (
    !media?.isConnected ||
    media.dataset.mediaRetryPending === "1" ||
    (isMomentVideo(media) && media.dataset.compatPending === "1")
  ) {
    return;
  }
  const source = String(media.dataset.mediaSource || "").trim();
  if (!source) return;
  if (isMomentVideo(media) && media.dataset.playbackRequested !== "1") {
    media.removeAttribute("src");
    media.dataset.mediaRetryPending = "0";
    media.dataset.mediaFailed = "0";
    setMomentVideoState(media, "poster");
    setMomentVideoStartVisible(media, true);
    setChatPlaybackFallback(media, "", false);
    return;
  }
  if (media.matches?.("audio[data-audio-message-id]")) {
    const mustRefresh =
      media.dataset.audioSourceNeedsRefresh === "1" || isUnauthenticatedTencentRichMediaUrl(source);
    const shouldRefresh = mustRefresh || isTencentRichMediaUrl(source);
    if (
      shouldRefresh &&
      media.dataset.playbackRequested === "1" &&
      media.dataset.audioSourceRefreshAttempted !== source &&
      canRefreshChatAudioSourceFromSdk()
    ) {
      media.dataset.audioSourceRefreshAttempted = source;
      media.dataset.mediaRetryPending = "1";
      media.hidden = true;
      setChatPlaybackFallback(media, "正在刷新语音播放地址…", true);
      void refreshChatAudioSource(media, {
        resumePlayback: media.dataset.playbackRequested === "1",
      }).catch((error) => {
        if (!mustRefresh && !(error instanceof AuthExpiredError) && media.isConnected) {
          reloadChatPlayback(media);
        }
      });
      return;
    }
    if (mustRefresh) {
      setChatAudioRefreshFailure(media, new Error("语音播放地址已失效，请等待实时消息连接后重试"));
      return;
    }
  }
  const mediaErrorCode = Number(media.error?.code || 0);
  if (
    isMomentVideo(media) &&
    media.dataset.mediaMode !== "compat" &&
    (mediaErrorCode === 3 || mediaErrorCode === 4)
  ) {
    media.dataset.videoFrameUnsupported = "1";
    if (!S.momentVideoCompatEnabled) {
      failMomentVideoCompatibility(media, "当前运行模式不支持该视频格式转换");
      return;
    }
    void prepareMomentVideoCompatibility(media);
    return;
  }
  const retryState = chatMediaRetryState(source);
  const attempt = Math.max(0, Number(retryState.attempt || 0));
  media.hidden = true;
  if (attempt >= CHAT_MEDIA_RETRY_DELAYS_MS.length) {
    retryState.failed = true;
    if (isMomentVideo(media) && media.dataset.mediaMode !== "compat") {
      if (!S.momentVideoCompatEnabled) {
        failMomentVideoCompatibility(media, "视频加载失败，当前运行模式不支持兼容转换");
        return;
      }
      void prepareMomentVideoCompatibility(media);
      return;
    }
    if (isMomentVideo(media)) {
      failMomentVideoCompatibility(media, "视频加载失败");
      return;
    }
    media.dataset.mediaFailed = "1";
    setChatPlaybackFallback(media, `${media.matches("audio") ? "语音" : "视频"}加载失败`, true);
    return;
  }
  media.dataset.mediaRetryPending = "1";
  retryState.attempt = attempt + 1;
  retryState.failed = false;
  media.dataset.mediaRetryCount = String(attempt + 1);
  setChatPlaybackFallback(media, `媒体加载中，正在重试（${attempt + 1}/${CHAT_MEDIA_RETRY_DELAYS_MS.length}）`, true);
  if (isMomentVideo(media)) {
    const retryButton = media.closest("[data-playback-wrap]")?.querySelector('[data-action="retry-chat-playback"]');
    if (retryButton) retryButton.hidden = true;
  }
  if (attempt === 0 && S.activePeer) schedulePeerMediaReconcile(S.activePeer);
  setTimeout(() => {
    if (!media.isConnected) return;
    media.dataset.mediaRetryPending = "0";
    reloadChatPlayback(media);
  }, CHAT_MEDIA_RETRY_DELAYS_MS[attempt]);
}

function openChatMediaViewer(kind, url) {
  const safeUrl = mediaUrl(url);
  if (!safeUrl) throw new Error("媒体地址不可用");
  activeMediaGallery = null;
  const dialog = ensureChatMediaViewer();
  const titleEl = dialog.querySelector("[data-viewer-title]");
  if (titleEl) titleEl.textContent = kind === "video" ? "视频预览" : "媒体预览";
  dialog.querySelectorAll('[data-action="prev-viewer-media"],[data-action="next-viewer-media"]').forEach((btn) => {
    btn.hidden = true;
  });
  const body = dialog.querySelector("[data-viewer-body]");
  body.innerHTML = kind === "video"
    ? `<video controls autoplay playsinline src="${esc(safeUrl)}"></video>`
    : `<img src="${esc(safeUrl)}" alt="聊天媒体预览" referrerpolicy="no-referrer" data-media />`;
  if (!dialog.open) dialog.showModal();
}

function renderActiveMediaGallery() {
  const dialog = $("chat-media-viewer");
  if (!dialog || !activeMediaGallery) return;
  const { urls, index, title } = activeMediaGallery;
  const total = urls.length;
  const currentUrl = urls[index] || "";
  const titleEl = dialog.querySelector("[data-viewer-title]");
  if (titleEl) titleEl.textContent = total > 1 ? `${title} (${index + 1} / ${total})` : title;
  const prevBtn = dialog.querySelector('[data-action="prev-viewer-media"]');
  const nextBtn = dialog.querySelector('[data-action="next-viewer-media"]');
  if (prevBtn) prevBtn.hidden = total <= 1;
  if (nextBtn) nextBtn.hidden = total <= 1;
  const body = dialog.querySelector("[data-viewer-body]");
  if (body) {
    body.innerHTML = `<img src="${esc(currentUrl)}" alt="${esc(title)} ${index + 1}" referrerpolicy="no-referrer" data-media />`;
  }
}

function openMediaGalleryViewer(urls, startIndex = 0, title = "动态图片") {
  const safeUrls = (Array.isArray(urls) ? urls : []).map((u) => mediaUrl(u)).filter(Boolean);
  if (!safeUrls.length) throw new Error("图片地址不可用");
  const clamped = Math.min(Math.max(0, Number(startIndex) || 0), safeUrls.length - 1);
  activeMediaGallery = { urls: safeUrls, index: clamped, title };
  const dialog = ensureChatMediaViewer();
  renderActiveMediaGallery();
  if (!dialog.open) dialog.showModal();
}

function stepMediaGalleryViewer(delta) {
  if (!activeMediaGallery || activeMediaGallery.urls.length <= 1) return;
  const total = activeMediaGallery.urls.length;
  activeMediaGallery.index = (activeMediaGallery.index + delta + total) % total;
  renderActiveMediaGallery();
}

function nativeMediaMessageEntry(messageId, attachmentId = "") {
  const id = String(messageId || "").trim();
  const attachment = String(attachmentId || "").trim();
  return (
    S.imMessages.find(
      (entry) =>
        String(entry.peer || "") === String(S.activePeer || "") &&
        ((id && String(entry.id || "") === id) ||
          (attachment && nativeMediaAttachmentId(entry) === attachment))
    ) || null
  );
}

async function requestNativeMediaAccess(attachmentId) {
  const id = String(attachmentId || "").trim();
  if (!id) throw new Error("媒体附件标识不可用");
  const { data, ok } = await api(`/api/im/media/attachments/${encodeURIComponent(id)}/access`, {
    timeout: 15000,
  });
  if (!ok || data?.ok === false) {
    const info = errorInfo(data, "媒体暂不可用");
    throw new Error([info.title, info.detail].filter(Boolean).join(" · "));
  }
  const url = mediaUrl(data?.url);
  if (!url) throw new Error("媒体读取地址不可用");
  return { ...data, url };
}

async function openNativeMedia(messageId, attachmentId, kind) {
  const entry = nativeMediaMessageEntry(messageId, attachmentId);
  if (!entry) throw new Error("未找到对应媒体消息");
  const attachment = nativeMediaAttachmentId(entry) || String(attachmentId || "").trim();
  const grant = await requestNativeMediaAccess(attachment);
  const nextMedia = {
    ...(entry.media || {}),
    attachmentId: attachment,
    assetId: String(grant.asset_id || entry.media?.assetId || ""),
    contentType: String(grant.content_type || entry.media?.contentType || ""),
    size: Number(grant.size_bytes || entry.media?.size || 0),
    url: grant.url,
    native: true,
    nativeAccessExpiresAt: String(grant.expires_at || ""),
  };
  if (kind === "image") nextMedia.thumbnail = grant.url;
  const updated = updateLocalMessage(entry.id, { ...entry, media: nextMedia });
  if (kind === "file") {
    const anchor = document.createElement("a");
    anchor.href = grant.url;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    anchor.download = String(nextMedia.name || "");
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    return updated;
  }
  if (kind === "audio") {
    const audio = [...document.querySelectorAll("audio[data-audio-message-id]")].find(
      (item) => String(item.dataset.audioMessageId || "") === String(updated?.id || entry.id)
    );
    if (audio) {
      audio.src = grant.url;
      audio.dataset.mediaSource = grant.url;
      await audio.play();
    }
    return updated;
  }
  openChatMediaViewer(kind === "video" ? "video" : "image", grant.url);
  return updated;
}

function closeChatMediaViewer() {
  activeMediaGallery = null;
  const dialog = $("chat-media-viewer");
  if (!dialog) return;
  dialog.querySelectorAll("video,audio").forEach((media) => media.pause());
  const body = dialog.querySelector("[data-viewer-body]");
  if (body) body.replaceChildren();
  if (dialog.open) dialog.close();
}

function confirmFlashPhoto(file) {
  const url = URL.createObjectURL(file);
  return new Promise((resolve) => {
    let dialog = $("chat-flash-confirm");
    if (!dialog) {
      dialog = document.createElement("dialog");
      dialog.id = "chat-flash-confirm";
      dialog.className = "chat-flash-confirm";
      document.body.appendChild(dialog);
    }
    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      URL.revokeObjectURL(url);
      dialog.removeEventListener("cancel", onCancel);
      if (dialog.open) dialog.close();
      dialog.innerHTML = "";
      resolve(value);
    };
    const onCancel = (event) => {
      event.preventDefault();
      finish(false);
    };
    dialog.innerHTML = `<div class="chat-flash-confirm-body"><div><strong>确认发送闪图</strong><span>对方按住后仅显示 5 秒。网页版会在页面失焦或松手时立即隐藏，但无法阻止系统级截图。</span></div><img src="${esc(
      url
    )}" alt="待发送闪图预览" /><div class="chat-flash-confirm-actions"><button type="button" class="btn secondary" data-flash-cancel>取消</button><button type="button" class="btn primary" data-flash-send>发送闪图</button></div></div>`;
    dialog.querySelector("[data-flash-cancel]").addEventListener("click", () => finish(false), { once: true });
    dialog.querySelector("[data-flash-send]").addEventListener("click", () => finish(true), { once: true });
    dialog.addEventListener("cancel", onCancel);
    dialog.showModal();
  });
}

function ensureFlashViewer() {
  let viewer = $("chat-flash-viewer");
  if (viewer) return viewer;
  viewer = document.createElement("div");
  viewer.id = "chat-flash-viewer";
  viewer.className = "chat-flash-viewer hide";
  viewer.setAttribute("role", "dialog");
  viewer.setAttribute("aria-modal", "true");
  viewer.innerHTML = `<div class="chat-flash-viewer-inner"><strong data-flash-title>正在读取闪图…</strong><img alt="5 秒闪图" hidden referrerpolicy="no-referrer" data-media /><span data-flash-countdown>请保持按住，松手立即关闭</span></div>`;
  viewer.addEventListener("contextmenu", (event) => event.preventDefault());
  document.body.appendChild(viewer);
  return viewer;
}

function closeFlashViewer() {
  const hold = S.imFlashHold;
  if (hold) {
    hold.active = false;
    clearTimeout(hold.timer);
    clearInterval(hold.countdownTimer);
    if (hold.image) {
      hold.image.onload = null;
      hold.image.onerror = null;
      hold.image.hidden = true;
      hold.image.removeAttribute("src");
    }
  }
  S.imFlashHold = null;
  const viewer = $("chat-flash-viewer");
  if (viewer) {
    viewer.classList.add("hide");
    const image = viewer.querySelector("img");
    if (image) {
      image.hidden = true;
      image.removeAttribute("src");
    }
  }
  document.documentElement.classList.remove("flash-viewing");
}

function archiveRevealedFlashPhoto(uniqueid, url) {
  const id = String(uniqueid || "").trim();
  const remoteUrl = String(url || "").trim();
  if (!id || !remoteUrl) return null;
  const entry = S.imMessages.find(
    (item) => item?.kind === "flash" && String(item.flashId || "").trim() === id
  );
  if (!entry) return null;
  if (String(entry.media?.url || "") === remoteUrl) return entry;
  const archived = {
    ...entry,
    media: { ...(entry.media || {}), url: remoteUrl },
  };
  const index = S.imMessages.indexOf(entry);
  if (index >= 0) S.imMessages[index] = archived;
  archiveMessageBestEffort(archived, archived.type === "mine" ? "outgoing" : "incoming");
  return archived;
}

function acknowledgeFlashReveal(uniqueid) {
  const id = String(uniqueid || "").trim();
  if (!id) return Promise.resolve(false);
  return api("/api/im/flash/ack", {
    method: "POST",
    body: JSON.stringify({ uniqueid: id }),
    timeout: 5000,
    keepalive: true,
  })
    .then(({ data }) => data?.ok === true && data?.acknowledged === true)
    .catch(() => false);
}

function flashAckStorageKey(account = messageSyncAccountId()) {
  const normalized = String(account || "").trim();
  return normalized ? `${FLASH_ACK_STORAGE_PREFIX}${archiveHash(normalized)}` : "";
}

function normalizeStoredFlashAcknowledgements(stored, now = Date.now()) {
  const items = Array.isArray(stored?.items) ? stored.items : [];
  const normalized = new Map();
  items.slice(-50).forEach((value) => {
    const id = String(value?.id || "").trim();
    const viewedAt = Number(value?.viewedAt || 0);
    if (
      !id ||
      id.length > 512 ||
      [...id].some((character) => character.charCodeAt(0) < 33) ||
      !Number.isFinite(viewedAt) ||
      viewedAt <= 0 ||
      viewedAt > now + 60 * 1000 ||
      now - viewedAt >= FLASH_ACK_LOCAL_RETENTION_MS
    ) {
      return;
    }
    normalized.set(id, { id, viewedAt });
  });
  return [...normalized.values()]
    .sort((left, right) => left.viewedAt - right.viewedAt)
    .slice(-50);
}

function persistPendingFlashAcknowledgements() {
  const key = flashAckStorageKey(S.flashAckAccount);
  if (!key) return;
  const now = Date.now();
  const items = [...S.flashAckPending.values()]
    .filter((item) => item.id && now - item.viewedAt < FLASH_ACK_LOCAL_RETENTION_MS)
    .sort((left, right) => left.viewedAt - right.viewedAt)
    .slice(-50)
    .map((item) => ({ id: item.id, viewedAt: item.viewedAt }));
  try {
    if (items.length) localStorage.setItem(key, JSON.stringify({ version: 1, items }));
    else localStorage.removeItem(key);
  } catch {
    // Private browsing can disable localStorage; memory retries remain active.
  }
}

function syncFlashAckAccount({ forceReload = false } = {}) {
  const account = messageSyncAccountId();
  const accountChanged = account !== S.flashAckAccount;
  if (!accountChanged && !forceReload) return;
  if (accountChanged) {
    clearTimeout(S.flashAckDrainTimer);
    S.flashAckDrainTimer = null;
    S.flashAckPending.clear();
    S.flashAckAccount = account;
  }
  const key = flashAckStorageKey(account);
  if (!key) return;
  const now = Date.now();
  try {
    const stored = JSON.parse(localStorage.getItem(key) || "{}");
    const normalized = normalizeStoredFlashAcknowledgements(stored, now);
    // Storage is an additional cross-tab source, not an authoritative snapshot:
    // private browsing or quota failures can leave valid in-memory retries absent.
    normalized.forEach((item) => {
      const existing = S.flashAckPending.get(item.id);
      if (existing) {
        existing.viewedAt = Math.min(existing.viewedAt, item.viewedAt);
        return;
      }
      S.flashAckPending.set(item.id, {
        id: item.id,
        viewedAt: item.viewedAt,
        attempt: 0,
        availableAt: now,
        inFlight: false,
      });
    });
  } catch {
    // Invalid or unavailable storage must not prevent the viewer from closing.
  }
  persistPendingFlashAcknowledgements();
}

function clearFlashAckDeliveryState() {
  clearTimeout(S.flashAckDrainTimer);
  S.flashAckDrainTimer = null;
  S.flashAckPending.clear();
  S.flashAckAccount = "";
}

function scheduleFlashAckDrain(delay = 0) {
  if (!S.authenticated) return;
  syncFlashAckAccount();
  if (!S.flashAckAccount || !S.flashAckPending.size) return;
  const normalizedDelay = Math.max(0, Number(delay) || 0);
  if (S.flashAckDrainTimer) {
    if (normalizedDelay > 0) return;
    clearTimeout(S.flashAckDrainTimer);
  }
  S.flashAckDrainTimer = setTimeout(() => {
    S.flashAckDrainTimer = null;
    drainFlashAckQueue();
  }, normalizedDelay);
}

async function dispatchFlashAcknowledgement(item, account) {
  item.inFlight = true;
  const acknowledged = await acknowledgeFlashReveal(item.id);
  if (account !== S.flashAckAccount || S.flashAckPending.get(item.id) !== item) return;
  if (acknowledged) {
    S.flashAckPending.delete(item.id);
    const hold = S.imFlashHold;
    if (hold?.id === item.id) hold.acknowledged = true;
    persistPendingFlashAcknowledgements();
    return;
  }
  item.attempt += 1;
  const delay = FLASH_ACK_RETRY_DELAYS_MS[
    Math.min(item.attempt - 1, FLASH_ACK_RETRY_DELAYS_MS.length - 1)
  ];
  item.availableAt = Date.now() + delay;
}

function drainFlashAckQueue() {
  if (!S.authenticated) return;
  syncFlashAckAccount();
  const account = S.flashAckAccount;
  const now = Date.now();
  let nextAvailableAt = Number.POSITIVE_INFINITY;
  for (const item of S.flashAckPending.values()) {
    if (now - item.viewedAt >= FLASH_ACK_RETRY_WINDOW_MS || item.inFlight) continue;
    if (item.availableAt > now) {
      nextAvailableAt = Math.min(nextAvailableAt, item.availableAt);
      continue;
    }
    void dispatchFlashAcknowledgement(item, account).finally(() => {
      if (account !== S.flashAckAccount || S.flashAckPending.get(item.id) !== item) return;
      item.inFlight = false;
      scheduleFlashAckDrain();
    });
  }
  if (Number.isFinite(nextAvailableAt)) {
    scheduleFlashAckDrain(Math.max(50, nextAvailableAt - now));
  }
}

function queueFlashRevealAcknowledgement(uniqueid) {
  const id = String(uniqueid || "").trim();
  if (!id || !S.authenticated) return;
  syncFlashAckAccount();
  if (!S.flashAckPending.has(id)) {
    S.flashAckPending.set(id, {
      id,
      viewedAt: Date.now(),
      attempt: 0,
      availableAt: Date.now(),
      inFlight: false,
    });
    persistPendingFlashAcknowledgements();
  }
  scheduleFlashAckDrain();
}

function flashRevealAwaitingAcknowledgement(uniqueid) {
  const id = String(uniqueid || "").trim();
  if (!id) return false;
  syncFlashAckAccount();
  const item = S.flashAckPending.get(id);
  if (!item) return false;
  if (Date.now() - item.viewedAt >= FLASH_ACK_LOCAL_RETENTION_MS) {
    S.flashAckPending.delete(id);
    persistPendingFlashAcknowledgements();
    return false;
  }
  scheduleFlashAckDrain();
  return true;
}

function restorePendingFlashAcknowledgements() {
  if (!S.authenticated) return;
  syncFlashAckAccount({ forceReload: true });
  scheduleFlashAckDrain();
}

function flushPendingFlashAcknowledgements() {
  if (!S.authenticated) return;
  syncFlashAckAccount();
  for (const item of S.flashAckPending.values()) {
    if (Date.now() - item.viewedAt >= FLASH_ACK_RETRY_WINDOW_MS) continue;
    void fetch("/api/im/flash/ack", {
      method: "POST",
      credentials: "include",
      keepalive: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ uniqueid: item.id }),
    }).catch(() => {});
  }
}

async function openFlashViewer(uniqueid) {
  const id = String(uniqueid || "").trim();
  if (!id) throw new Error("闪图凭证不可用");
  const entry = S.imMessages.find(
    (item) => item?.kind === "flash" && String(item.flashId || "").trim() === id
  );
  const nativeFlash = Boolean(
    entry &&
      nativeMediaAttachmentId(entry) &&
      [entry.source, entry.provider].some((value) => String(value || "").toLowerCase() === "web-local")
  );
  if (nativeFlash && entry.nativeFlashClaimed) {
    throw new Error("闪图已经查看，不能再次领取");
  }
  if (!nativeFlash && flashRevealAwaitingAcknowledgement(id)) {
    throw new Error("闪图已查看，状态正在确认");
  }
  if (S.imFlashHold?.active) return;
  closeFlashViewer();
  const viewer = ensureFlashViewer();
  const title = viewer.querySelector("[data-flash-title]");
  const countdown = viewer.querySelector("[data-flash-countdown]");
  const previousImage = viewer.querySelector("img");
  const image = previousImage.cloneNode(false);
  image.hidden = true;
  previousImage.replaceWith(image);
  const hold = { id, active: true, image, timer: null, countdownTimer: null, acknowledged: false, native: nativeFlash };
  S.imFlashHold = hold;
  title.textContent = "正在读取闪图…";
  countdown.textContent = "画面保持隐藏，加载完成后开始 5 秒计时；松手立即关闭";
  viewer.classList.remove("hide");
  document.documentElement.classList.add("flash-viewing");
  try {
    const { data, ok } = nativeFlash
      ? await api(`/api/im/media/attachments/${encodeURIComponent(id)}/claim`, {
          method: "POST",
          body: JSON.stringify({}),
          timeout: 15000,
        })
      : await api("/api/im/flash/get", {
          method: "POST",
          body: JSON.stringify({ uniqueid: id }),
          timeout: 15000,
        });
    if (!ok || !data?.ok) {
      if (!hold.active || S.imFlashHold !== hold) return;
      const info = errorInfo(data, "闪图不可查看");
      if (nativeFlash && info.code === "flash_already_claimed" && entry) {
        updateLocalMessage(entry.id, { ...entry, nativeFlashClaimed: true });
      }
      throw new Error([info.title, info.detail].filter(Boolean).join(" · "));
    }
    const rawUrl = firstMessageValue(
      [data, data.info, data.data, data.message],
      ["url", "photo_url", "photourl", "path", "message"],
      ""
    );
    const url = mediaUrl(rawUrl);
    if (!url) {
      if (!hold.active || S.imFlashHold !== hold) return;
      throw new Error("闪图地址不可用或已失效");
    }
    if (nativeFlash && entry) {
      updateLocalMessage(entry.id, { ...entry, nativeFlashClaimed: true });
    } else {
      archiveRevealedFlashPhoto(id, url);
    }
    if (!hold.active || S.imFlashHold !== hold) return;
    title.textContent = "正在安全加载闪图…";
    countdown.textContent = "画面保持隐藏，加载完成后开始 5 秒计时；松手立即关闭";
    image.onload = () => {
      if (!hold.active || S.imFlashHold !== hold) return;
      image.onload = null;
      image.onerror = null;
      if (!nativeFlash) queueFlashRevealAcknowledgement(id);
      image.hidden = false;
      title.textContent = "5 秒闪图";
      const started = Date.now();
      const update = () => {
        if (!hold.active || S.imFlashHold !== hold) return;
        const remain = Math.max(0, 5 - Math.floor((Date.now() - started) / 1000));
        countdown.textContent = `剩余 ${remain} 秒，松手立即关闭`;
      };
      update();
      hold.countdownTimer = setInterval(update, 200);
      hold.timer = setTimeout(() => {
        if (hold.active && S.imFlashHold === hold) closeFlashViewer();
      }, 5000);
    };
    image.onerror = () => {
      if (!hold.active || S.imFlashHold !== hold) return;
      closeFlashViewer();
      toast("闪图加载失败或已失效", "error", 4200);
    };
    image.src = url;
  } catch (error) {
    if (error?.name === "AbortError" || !hold.active) return;
    closeFlashViewer();
    throw error;
  }
}

function normalizeDiscoveryTab(value) {
  return DISCOVERY_TABS.includes(value) ? value : "online";
}

function discoveryFilterState(tab) {
  const activeTab = normalizeDiscoveryTab(tab);
  const filters = S.nearbyFilters[activeTab] || {};
  return {
    gender: MATCH_GENDERS.includes(filters.gender) ? filters.gender : "不限",
    property: filters.property === "不限" || MATCH_PROPERTIES.includes(filters.property) ? filters.property : "不限",
    age: DISCOVERY_AGES.includes(filters.age) ? filters.age : "不限",
    city: String(filters.city || "").trim(),
  };
}

function discoverySelectOptions(values, selected) {
  return values
    .map((value) => `<option value="${esc(value)}"${value === selected ? " selected" : ""}>${esc(value)}</option>`)
    .join("");
}

function discoveryTabsHtml(tab) {
  const activeTab = normalizeDiscoveryTab(tab);
  const tabs = [
    ["online", "在线列表"],
    ["nearby", "附近的人"],
  ];
  return `<nav class="discovery-tabs" role="tablist" aria-label="身边的人">${tabs
    .map(
      ([id, label]) => `<button type="button" id="discovery-tab-${id}" class="discovery-tab${activeTab === id ? " on" : ""}" role="tab" aria-selected="${String(
        activeTab === id
      )}" aria-controls="discovery-panel" data-action="nearby-tab" data-tab="${id}">${label}</button>`
    )
    .join("")}</nav>`;
}

function discoveryUserCard(item, tab) {
  const user = item && typeof item === "object" ? { ...item } : { nickname: String(item || "用户") };
  const id = String(user.user_id || user.uid || user.id || "");
  const metaItems = [
    id && `UID ${id}`,
    user.sex || user.gender,
    user.property,
    user.age && `${user.age} 岁`,
    user.city,
    user.distance,
  ]
    .filter(Boolean)
    .map((value) => String(value));
  const description = String(user.signature || "").trim().slice(0, 48);
  user.subtitle = [...metaItems, description].filter(Boolean).join(" · ");
  if (tab === "online" && !user.online && user.is_online == null) {
    user.online = "在线";
  }
  return userCard(user, {
    chat: true,
    profile: true,
    presence: true,
    addFriend: true,
    chatOrigin: tab === "nearby" ? "nearby" : "online_list",
    className: "discovery-user-card",
    metaItems,
    description,
  });
}

function discoveryPanelHtml(data, tab) {
  const activeTab = normalizeDiscoveryTab(tab);
  const filters = discoveryFilterState(activeTab);
  const isNearby = activeTab === "nearby";
  const title = isNearby ? "附近的人" : "在线列表";
  const people = itemsOf(data);
  seedEntityPresence(people, { assumeOnline: activeTab === "online" });
  const locationLabel = String(data?.location?.label || "").trim();
  const filterSummary = [
    `性别 ${filters.gender}`,
    `属性 ${filters.property}`,
    `年龄 ${filters.age}`,
    locationLabel,
  ]
    .filter(Boolean)
    .join(" · ");
  const customCityField =
    isNearby && S.nearbyCustomCityEnabled
      ? `<label class="discovery-filter-field discovery-city-field"><span>城市</span><input name="city" value="${esc(
          filters.city
        )}" maxlength="40" placeholder="留空使用资料城市" autocomplete="address-level2" /></label>`
      : "";
  let content;
  if (data?.location_required) {
    content = `<div class="empty-state discovery-location-state"><div><strong>需要城市信息</strong><span>${esc(
      data?.error?.detail ||
        (S.nearbyCustomCityEnabled
          ? "资料中没有配置城市，请在上方填写城市后应用筛选，或先完善个人资料。"
          : "资料中没有配置城市，请先完善个人资料中的城市信息。")
    )}</span></div></div>`;
  } else if (data && data.ok === false) {
    const info = errorInfo(data, `${title}加载失败`);
    content = `<div class="error-state"><div><strong>${esc(info.title)}</strong><span>${esc(
      info.detail || "请稍后重试"
    )}</span><button type="button" class="btn secondary small" data-action="nearby-refresh">重新加载</button></div></div>`;
  } else if (people.length) {
    content = `<div class="people-grid">${people
      .slice(0, 50)
      .map((item) => discoveryUserCard(item, activeTab))
      .join("")}</div>`;
  } else {
    content = emptyState(
      isNearby ? "当前条件下没有附近用户" : "当前条件下没有在线用户",
      "可以调整筛选条件或稍后再试"
    );
  }
  return `<section class="discovery-content"><form class="surface-card discovery-filter-form" data-form="nearby-filter" data-tab="${activeTab}">
      <label class="discovery-filter-field"><span>性别</span><select name="gender">${discoverySelectOptions(
        MATCH_GENDERS,
        filters.gender
      )}</select></label>
      <label class="discovery-filter-field"><span>属性</span><select name="property">${discoverySelectOptions(
        ["不限", ...MATCH_PROPERTIES],
        filters.property
      )}</select></label>
      <label class="discovery-filter-field"><span>年龄</span><select name="age">${discoverySelectOptions(
        DISCOVERY_AGES,
        filters.age
      )}</select></label>
      ${customCityField}
      <div class="discovery-filter-actions"><button type="submit" class="btn primary small">应用筛选</button><button type="button" class="btn secondary small" data-action="nearby-refresh">刷新列表</button></div>
    </form>
    <div class="section-head discovery-result-head"><div><h2>${title}</h2><p>${esc(filterSummary)}${data?.count != null ? ` · ${esc(
      data.count
    )} 人` : ""}</p></div></div>
    <div class="discovery-results">${content}</div>
  </section>`;
}

function discoveryRequestPath(tab, filters) {
  const activeTab = normalizeDiscoveryTab(tab);
  const params = new URLSearchParams({
    page: "1",
    gender: filters.gender,
    property: filters.property,
    age: filters.age,
  });
  if (activeTab === "nearby") {
    if (S.nearbyCustomCityEnabled && filters.city) params.set("city", filters.city);
  }
  const endpoint = activeTab === "nearby" ? "/api/match/nearby-users" : "/api/match/online-users";
  return `${endpoint}?${params.toString()}`;
}

async function fetchDiscoveryPeople(tab, { signal } = {}) {
  const activeTab = normalizeDiscoveryTab(tab);
  const filters = discoveryFilterState(activeTab);
  const { data } = await api(discoveryRequestPath(activeTab, filters), { signal });
  applyCapabilities(data?.capabilities);
  return data;
}

function syncDiscoveryTabs(tab) {
  const activeTab = normalizeDiscoveryTab(tab);
  root().querySelectorAll(".discovery-tab[data-tab]").forEach((button) => {
    const selected = button.dataset.tab === activeTab;
    button.classList.toggle("on", selected);
    button.setAttribute("aria-selected", String(selected));
  });
  const panel = $("discovery-panel");
  if (panel) panel.setAttribute("aria-labelledby", `discovery-tab-${activeTab}`);
}

function discoveryPanelCacheKey(tab) {
  const activeTab = normalizeDiscoveryTab(tab);
  const filters = discoveryFilterState(activeTab);
  return `nearby:${activeTab}:${[filters.gender, filters.property, filters.age, filters.city]
    .map((value) => encodeURIComponent(String(value || "")))
    .join(":")}`;
}

async function loadDiscoveryPanel(tab, { force = false } = {}) {
  const activeTab = normalizeDiscoveryTab(tab);
  const previousCacheKey = discoveryPanelCacheKey(S.nearbyTab);
  const panel = $("discovery-panel");
  if (!panel || S.route !== "nearby") return;
  leaveTabPanel(previousCacheKey, panel);
  discardCurrentRouteDomSnapshot();
  S.nearbyTab = activeTab;
  S.nearbyLoadSeq += 1;
  const seq = S.nearbyLoadSeq;
  S.nearbyController?.abort();
  const controller = new AbortController();
  S.nearbyController = controller;
  syncDiscoveryTabs(activeTab);
  let cacheKey = discoveryPanelCacheKey(activeTab);
  let cached = reusableCacheEntry(S.panelCache, cacheKey);
  let panelDom = reusablePanelDomEntry(cacheKey, cached);
  let panelDomRestored = panelDom
    ? previousCacheKey === cacheKey
      ? true
      : restorePanelDomSnapshot(panel, panelDom)
    : false;
  if (cached) {
    if (!panelDomRestored) panel.innerHTML = cached.html;
    if (!force && cached.fresh) {
      rememberPanelDomSnapshot(cacheKey, panel);
      rememberCurrentPageSnapshot(routeCacheKey("nearby"));
      if (S.nearbyController === controller) S.nearbyController = null;
      return;
    }
  } else {
    panel.innerHTML = `<div class="tab-panel-loading">正在加载${activeTab === "nearby" ? "附近的人" : "在线列表"}…</div>`;
  }
  panel.setAttribute("aria-busy", "true");
  if (cached) panel.classList.add("is-refreshing");
  else panel.classList.add("is-loading");
  try {
    const data = await fetchDiscoveryPeople(activeTab, { signal: controller.signal });
    if (seq !== S.nearbyLoadSeq || controller.signal.aborted || S.route !== "nearby") return;
    const nextHtml = discoveryPanelHtml(data, activeTab);
    if (!panelDomRestored || cached?.html !== nextHtml) panel.innerHTML = nextHtml;
    const html = panel.innerHTML;
    clearViewProgress(panel);
    rememberPanelSnapshot(cacheKey, html);
    rememberPanelDomSnapshot(cacheKey, panel);
    rememberCurrentPageSnapshot(routeCacheKey("nearby"));
  } catch (error) {
    if (error?.name === "AbortError" || seq !== S.nearbyLoadSeq || S.route !== "nearby") return;
    clearViewProgress(panel);
    if (cached) {
      rememberPanelDomSnapshot(cacheKey, panel);
      rememberCurrentPageSnapshot(routeCacheKey("nearby"));
      toast("已显示缓存列表，最新数据暂时无法更新", "error", 3600);
      return;
    }
    panel.innerHTML = `<div class="error-state"><div><strong>列表加载失败</strong><span>${esc(
      error.message || String(error)
    )}</span><button type="button" class="btn secondary small" data-action="nearby-refresh">重新加载</button></div></div>`;
  } finally {
    if (S.nearbyController === controller) S.nearbyController = null;
    if (seq === S.nearbyLoadSeq && panel.isConnected) {
      clearViewProgress(panel);
    }
  }
}

async function pageNearby(signal, { force = false } = {}) {
  const activeTab = normalizeDiscoveryTab(S.nearbyTab);
  const cacheKey = discoveryPanelCacheKey(activeTab);
  const cached = reusableCacheEntry(S.panelCache, cacheKey);
  if (cached && !force) {
    if (!cached.fresh) {
      setTimeout(() => {
        if (S.route === "nearby" && S.nearbyTab === activeTab) void loadDiscoveryPanel(activeTab);
      }, 0);
    }
    return `<div class="discovery-page">${discoveryTabsHtml(activeTab)}<div id="discovery-panel" class="discovery-panel" role="tabpanel" aria-labelledby="discovery-tab-${activeTab}">${cached.html}</div></div>`;
  }
  let peopleData;
  try {
    peopleData = await fetchDiscoveryPeople(activeTab, { signal });
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    peopleData = { ok: false, error: error.message || String(error), items: [], count: 0 };
  }
  const html = discoveryPanelHtml(peopleData, activeTab);
  rememberPanelSnapshot(cacheKey, html);
  return `<div class="discovery-page">${discoveryTabsHtml(activeTab)}<div id="discovery-panel" class="discovery-panel" role="tabpanel" aria-labelledby="discovery-tab-${activeTab}">${html}</div></div>`;
}

async function pageMessages(signal) {
  void signal;
  // Render cached summaries immediately; refresh in the background so entering
  // the message page never waits on the upstream history service.
  void loadArchivedConversationSummary();
  void runMessageSyncCycle();
  recalculateUnreadTotal();
  const active = activeConversation();
  if (active && !S.activePeerName) {
    S.activePeerName = active.nickname || active.peer_name || active.user?.nickname || `用户 ${S.activePeer}`;
  }
  if (S.activePeer) {
    void loadConversationMessages(S.activePeer, {
      force: conversationUnreadCount(active) > 0,
    });
    void loadChatAssistStatus(S.activePeer);
  }
  return `<div class="message-page${S.activePeer ? " conversation-open" : ""}"><section class="conversation-layout${S.activePeer ? " has-active" : ""}${S.conversationListCollapsed ? " is-list-collapsed" : ""}"${S.messageSearchOpen ? ' inert aria-hidden="true"' : ""}>
      <aside class="conversation-list-pane" aria-label="聊天列表">
        <div data-conversation-list-controls>${conversationListControlsHtml()}</div>
        <div class="conversation-list ui-scrollbar" id="conversation-list">${conversationListHtml()}</div>
      </aside>
      <div class="chat-pane">${chatPaneHtml()}</div>
    </section>${S.messageSearchOpen ? messageSearchViewHtml() : ""}<div id="im-info" class="result-panel"></div></div>`;
}

function matchHistoryModeLabel(mode) {
  if (mode === "local") return "同城匹配";
  if (mode === "voice") return "语音匹配";
  return "在线匹配";
}

function matchHistoryCard(item) {
  const profile = item && typeof item === "object" ? { ...item } : {};
  const uid = String(profile.user_id || profile.uid || profile.id || "").trim();
  const matchedAt = formatBottleTime(profile.matched_at || profile.occurred_at || "");
  const originalSubtitle = String(profile.subtitle || "").trim();
  const basicSubtitle =
    originalSubtitle || [uid && `UID ${uid}`, profile.city || profile.region, profile.signature].filter(Boolean).join(" · ");
  profile.subtitle = [basicSubtitle, matchedAt && `匹配于 ${matchedAt}`].filter(Boolean).join(" · ");
  return userCard(profile, {
    chat: true,
    profile: true,
    chatOrigin: "match",
    className: "match-history-card",
    titleMetaHtml: `<span class="match-history-mode">${esc(matchHistoryModeLabel(profile.match_mode))}</span>`,
  });
}

function matchHistoryMoreHtml(data) {
  const nextPage = String(data?.next_page || "").trim();
  if (!nextPage || data?.has_more !== true) return "";
  return `<div class="match-history-more" data-match-history-more><button type="button" class="btn secondary" data-action="match-history-load-more" data-page="${esc(
    nextPage
  )}">加载更多记录</button></div>`;
}

function matchHistoryHtml(data) {
  if (data?.ok === false) {
    const info = errorInfo(data, "匹配历史加载失败");
    return errorState(info.title || "匹配历史加载失败", "match");
  }
  const items = itemsOf(data);
  if (!items.length) return emptyState("还没有匹配记录", "成功匹配到用户后会保存在这里");
  return `<div class="match-history-list"><div class="stack" data-match-history-items>${items
    .map(matchHistoryCard)
    .join("")}</div>${matchHistoryMoreHtml(data)}</div>`;
}

async function loadMatchHistory(page = 1, { append = false } = {}) {
  const panel = $("match-history");
  if (!panel) return;
  const normalizedPage = Number(page);
  if (!Number.isInteger(normalizedPage) || normalizedPage < 1) throw new Error("匹配历史页码无效");
  if (!append) panel.innerHTML = loadingState("正在读取匹配历史…");
  try {
    const { data } = await api(`/api/match/history?page=${encodeURIComponent(String(normalizedPage))}`);
    if (data?.ok === false) throw new Error(errorInfo(data, "匹配历史加载失败").title);
    rememberMatchMessagePeers(data);
    syncPrivateMessageControls({ refreshChat: false });
    if (!append) {
      panel.innerHTML = matchHistoryHtml(data);
      void refreshVisiblePeerPresence();
      return;
    }

    const items = itemsOf(data);
    const list = panel.querySelector("[data-match-history-items]");
    const more = panel.querySelector("[data-match-history-more]");
    if (list && items.length) list.insertAdjacentHTML("beforeend", items.map(matchHistoryCard).join(""));
    if (more) more.outerHTML = matchHistoryMoreHtml(data);
    void refreshVisiblePeerPresence();
  } catch (error) {
    if (!append && panel.isConnected) panel.innerHTML = errorState(error?.message || "匹配历史加载失败", "match");
    throw error;
  }
}

function matchWaitingQueue(data) {
  return [data?.waiting, data?.status?.waiting, data?.queue].find(
    (candidate) => candidate && typeof candidate === "object" && candidate.status === "waiting"
  ) || null;
}

function matchLatestResult(data) {
  const candidate = data?.latest_match || data?.status?.latest_match;
  if (!candidate || typeof candidate !== "object" || !candidate.peer) return null;
  return candidate;
}

function matchResultUserCard(item) {
  return userCard(item, { chat: true, profile: true, chatOrigin: "match" });
}

function matchWaitingHtml(queue, message = "") {
  const requestId = String(queue?.request_id || "").trim();
  const expiresAt = String(queue?.expires_at || "").trim();
  const expiresLabel = expiresAt ? formatBottleTime(expiresAt) : "";
  const detail = [
    String(message || "匹配请求处理中，请保持页面在线").trim(),
    expiresLabel ? `等待有效期至 ${expiresLabel}` : "匹配完成后会自动显示对方资料",
  ]
    .filter(Boolean)
    .join(" · ");
  return `<div class="empty-state match-waiting-state" data-match-waiting data-request-id="${esc(
    requestId
  )}" data-expires-at="${esc(expiresAt)}"><div><strong>正在等待匹配</strong><span>${esc(detail)}</span></div></div>`;
}

function matchLatestResultHtml(latest) {
  const peer = latest?.peer && typeof latest.peer === "object" ? { ...latest.peer } : null;
  if (!peer) return emptyState("暂时没有匹配结果", "稍后再试，或检查匹配次数");
  if (latest.matched_at && !peer.matched_at) peer.matched_at = latest.matched_at;
  return envelopeHtml(
    { ok: true, items: [peer] },
    matchResultUserCard,
    "暂时没有匹配结果",
    "稍后再试，或检查匹配次数"
  );
}

function matchStatusResultHtml(data) {
  const waiting = matchWaitingQueue(data);
  if (waiting) return matchWaitingHtml(waiting, data?.message);
  const latest = matchLatestResult(data);
  if (latest) return matchLatestResultHtml(latest);
  return emptyState("准备好后开始匹配", "设置条件并选择匹配方式，结果会显示在这里");
}

async function pageMatching(signal) {
  const [statusResult, historyResult] = await Promise.allSettled([
    api("/api/match/status", { signal }),
    api("/api/match/history?page=1", { signal }),
  ]);
  if (statusResult.status !== "fulfilled") throw statusResult.reason;
  const { data } = requireApiSuccess(statusResult.value, "匹配状态暂时无法加载");
  const historyData =
    historyResult.status === "fulfilled"
      ? historyResult.value.data
      : { ok: false, error: historyResult.reason?.message || "匹配历史加载失败" };
  applyCapabilities(data.capabilities);
  if (data.user) applyUser(data.user);
  rememberMatchMessagePeers(historyData);
  const display = data.display || (data.status && data.status.display) || {};
  const filters = data.filters || data.status?.filters || {};
  const gender = MATCH_GENDERS.includes(filters.gender) ? filters.gender : "不限";
  const savedProperties = normalizedMatchProperties(filters.properties || filters.property);
  const properties = savedProperties.length ? savedProperties : ["双"];
  const latest = matchLatestResult(data);
  if (latest) rememberMatchMessagePeers({ ok: true, items: [latest.peer], target: latest.peer });
  const resultHtml = matchStatusResultHtml(data);
  return `<div class="match-page">
    <section class="match-overview">
      <div class="match-overview-copy"><span class="match-kicker">匹配中心</span><h2>按你的偏好，发现合适的人</h2><p>单项条件按官方客户端的方式保存，多选属性由网页端依次轮换。你可以先设置偏好，再选择在线或同城匹配。</p><div class="match-current-filter"><span>当前条件</span><strong data-match-filter-summary>性别 ${esc(
        gender
      )} · 属性 ${esc(properties.join(" / "))}</strong></div></div>
      <div id="match-stats" class="stats-grid match-stats-grid">${matchStatsHtml(display, data.user)}</div>
    </section>

    <section class="section match-workbench"><div class="section-head match-section-head"><div><h2>设置匹配条件</h2><p>确认后立即使用当前条件开始匹配</p></div></div>
      <form class="surface-card match-filter-form" data-form="match-filter">
        <fieldset class="match-filter-group"><legend><strong>匹配性别</strong><span>选择你想认识的人</span></legend><div class="match-filter-options">${MATCH_GENDERS.map((value) =>
          matchFilterOption("gender", value, gender)
        ).join("")}</div></fieldset>
        <fieldset class="match-filter-group"><legend><strong>匹配属性</strong><span>支持多选；系统按双、Z、B的顺序轮换，每次只消耗一次匹配机会</span></legend><div class="match-filter-options">${MATCH_PROPERTIES.map((value) =>
          matchFilterOption("property", value, properties, "checkbox")
        ).join("")}</div></fieldset>
        <div class="match-filter-actions"><button type="submit" class="match-submit primary" name="intent" value="online"><strong>在线匹配</strong><span>优先使用免费次数</span></button><button type="submit" class="match-submit secondary" name="intent" value="local"><strong>同城匹配</strong><span>发现附近合适的人</span></button></div>
      </form>
    </section>

    <section class="section match-result-section"><div class="section-head match-section-head"><div><h2>匹配结果</h2><p>新的相遇会集中显示在这里</p></div></div><div id="match-result" class="match-result-surface" aria-live="polite">${resultHtml}</div></section>

    <section class="section match-history-section"><div class="section-head match-section-head"><div><h2>匹配历史</h2><p>记录在线、同城和语音匹配成功的用户</p></div><button type="button" class="btn secondary small" data-action="match-history-refresh">刷新</button></div><div id="match-history" class="match-history-surface">${matchHistoryHtml(
      historyData
    )}</div></section>
  </div>`;
}

async function pageVoiceMatch(signal) {
  const [{ data: matchData }, { data: voiceData }] = await Promise.all([
    api("/api/match/status", { signal }),
    api("/api/match/voice/status", { signal }),
  ]);
  applyCapabilities(matchData.capabilities || voiceData.capabilities);
  if (matchData.user) applyUser(matchData.user);
  S.voiceMatchServerState = voiceMatchServerState(voiceData);
  if (S.voiceMatchServerState.target) S.voiceMatchPeer = S.voiceMatchServerState.target;
  const status = matchData.status || {};
  const display = matchData.display || status.display || {};
  const availability = voiceCallAvailability();
  const free = Number(status.voice_free);
  const cards = Number(status.match_card);
  const quotaKnown = Number.isFinite(free) && Number.isFinite(cards);
  const hasQuota = !quotaKnown || free > 0 || cards >= 3;
  const server = voiceMatchServerState();
  const canStart = availability.available && hasQuota && !server.active && !server.stale && server.state !== "matched";
  const startHint = !availability.available
    ? availability.reason
    : !hasQuota
      ? "当前没有免费次数，且匹配卡不足 3 张"
      : server.active || server.stale || server.state === "matched"
        ? "请先处理当前语音匹配状态"
        : availability.reason;
  return `<div class="match-page voice-match-page">
    <section class="match-overview voice-match-overview">
      <div class="match-overview-copy"><span class="match-kicker">语音匹配</span><h2>和新朋友实时聊一会儿</h2><p>网页会使用融云通话服务与官方客户端互通。开始匹配前先建立连接，服务端返回等待或用户后才进入通话流程。</p><div class="match-current-filter"><span>使用要求</span><strong>安全网页环境与麦克风权限</strong></div></div>
      <div id="voice-match-stats" class="stats-grid voice-match-stats">${voiceMatchStatsHtml(status, display)}</div>
    </section>
    <section class="section voice-match-workbench">
      <div class="surface-card voice-match-control-card">
        <div id="voice-match-state" class="voice-match-state" aria-live="polite">${voiceMatchStateHtml()}</div>
        <div class="voice-match-start-row"><button type="button" class="btn primary voice-match-start" data-action="voice-match-start" ${
          canStart ? "" : "disabled"
        }>开始语音匹配</button><span id="voice-match-start-hint">${esc(startHint)}</span></div>
      </div>
    </section>
    <section class="section"><div class="surface-card voice-match-notes"><div><strong>匹配消耗</strong><span>有免费次数时扣除一次；没有免费次数时消耗 3 张匹配卡。</span></div><div><strong>等待方式</strong><span>进入等待后请保持网页在线。离开当前标签不会自动取消，取消时请点击页面中的取消按钮。</span></div><div><strong>通话控制</strong><span>来电后可以接听或拒绝；通话中可以静音或挂断。</span></div></div></section>
  </div>`;
}

async function pageBottle(signal) {
  void signal;
  return `<div class="match-page bottle-page">
    <section class="match-overview bottle-overview"><div class="match-overview-copy"><span class="match-kicker">漂流瓶</span><h2>遇见一段陌生人的心情</h2><p>可以捡起一个漂流瓶，也可以留下此刻想说的话。</p></div><button type="button" class="btn primary" data-action="match-pick">捡一个漂流瓶</button></section>
    <section class="section"><form class="surface-card match-compose-card" data-form="bottle-throw"><div class="match-compose-head"><span>投入漂流瓶</span><h3>留下一句想说的话</h3><p>把此刻的心情交给一个未知的人。</p></div><div class="field"><label for="bottle-text">漂流瓶内容</label><textarea class="ui-scrollbar" id="bottle-text" name="text" rows="4" maxlength="160" placeholder="例如：今天遇到了一件开心的小事" required></textarea><small class="field-note">最多 160 字，支持换行</small></div><button type="submit" class="btn secondary full">投入海中</button></form></section>
    <section class="section match-result-section"><div class="section-head match-section-head"><div><h2>漂流瓶</h2><p>捡到或投递的结果会显示在这里</p></div></div><div id="match-result" class="match-result-surface">${emptyState(
      "还没有捡起漂流瓶",
      "点击捡一个漂流瓶，看看陌生人留下的话"
    )}</div></section>
  </div>`;
}

function matchHubHeader(tab) {
  const activeTab = normalizeMatchTab(tab);
  const choiceLabel = VOICE_MATCH_ENABLED ? "选择匹配、语音匹配或漂流瓶" : "选择匹配或漂流瓶";
  return `<section class="match-hub-header"><div class="match-hub-copy"><span>相遇方式</span><strong>${choiceLabel}</strong><p>切换标签，只更新下方内容。</p></div><nav class="match-hub-tabs${
    VOICE_MATCH_ENABLED ? " voice-enabled" : ""
  }" role="tablist" aria-label="相遇方式">${MATCH_HUB_TAB_ITEMS
    .map(
      ([id, label]) => `<button type="button" id="match-hub-tab-${id}" role="tab" class="match-hub-tab${activeTab === id ? " on" : ""}" aria-selected="${
        activeTab === id
      }" aria-controls="match-hub-panel" data-action="match-tab" data-tab="${id}">${label}</button>`
    )
    .join("")}</nav></section>`;
}

function normalizeMomentsTab(tab) {
  return tab === "我的" || MOMENT_TABS.includes(tab) ? tab : "推荐";
}

function momentsTabDescription(tab, data = null) {
  if (tab === "我的") return "管理已发布内容、可见范围和个人主页置顶";
  if (tab === "附近") {
    const region = String(data?.location_region || "").trim();
    return region ? `正在显示资料地区“${region}”的动态` : "使用当前用户资料中的地区查找附近动态";
  }
  if (tab === "最新") return "按发布时间查看最近发布的动态";
  if (tab === "招募令") return "查看其他用户发布的活动与同行招募";
  if (tab === "关注") return "查看你所关注用户发布的动态";
  return "看看其他用户正在分享的新鲜故事";
}

async function loadMomentsTab(tab, signal) {
  const activeTab = normalizeMomentsTab(tab);
  const params = new URLSearchParams(activeTab === "我的" ? { tab: activeTab, page: "1" } : { tab: activeTab, cursor: "1" });
  if (S.momentsSearch && activeTab !== "我的") params.set("search", S.momentsSearch);
  const { data } = await api(`/api/moments/posts?${params.toString()}`, { signal });
  const posts = itemsOf(data);
  const nextCursor = nextMomentsCursor(activeTab, "1", posts, data);
  return { tab: activeTab, data, posts, nextCursor };
}

function nextMomentsCursor(tab, currentCursor, posts, data = null) {
  if (tab === "我的") return String(data?.next_page || "");
  const serverCursor = String(data?.next_cursor || "").trim();
  if (serverCursor) return serverCursor;
  if (!posts.length) return "";
  if (!MOMENT_PAGE_CURSOR_TABS.has(tab)) return String(posts.at(-1)?.id || "");
  const page = Number.parseInt(String(currentCursor || ""), 10);
  return Number.isSafeInteger(page) && page > 0 ? String(page + 1) : "";
}

function momentsTabPanelHtml({ tab, data, posts, nextCursor }) {
  return `${
    tab === "我的"
      ? `<section class="moment-personal-mode"><span>当前正在管理我的动态</span><button type="button" class="btn soft small" data-action="moment-tab" data-tab="推荐">返回推荐</button></section>`
      : ""
  }
    <form class="moment-search" data-form="moment-search"><input name="query" value="${esc(
      S.momentsSearch
    )}" placeholder="搜索动态内容" ${tab === "我的" ? "disabled" : ""} /><button type="submit" class="btn secondary small" ${
    tab === "我的" ? "disabled" : ""
  }>搜索</button>${S.momentsSearch ? `<button type="button" class="btn soft small" data-action="moment-clear-search">清除</button>` : ""}</form>
    <section class="moment-feed" id="moment-feed" aria-live="polite">${envelopeHtml(
      data,
      momentCard,
      tab === "我的" ? "还没有发布过动态" : "暂时没有动态",
      tab === "我的" ? "发布后可以在这里管理" : "切换分类或稍后再来看看"
    )}</section>
    ${
      posts.length && nextCursor
        ? `<div class="moment-load-more"><button type="button" class="btn secondary" data-action="moment-load-more" data-tab="${esc(
            tab
          )}" data-cursor="${esc(nextCursor)}">加载更多</button></div>`
        : ""
    }`;
}

function momentsTabsHtml(tab) {
  return [...MOMENT_TABS, "我的"]
    .map(
      (item) => `<button type="button" role="tab" aria-selected="${item === tab}" class="${item === tab ? "on" : ""}" data-action="moment-tab" data-tab="${esc(
        item
      )}">${esc(item)}</button>`
    )
    .join("");
}

async function pageMoments(signal, { force = false } = {}) {
  S.momentsFeedSeq += 1;
  const cacheKey = routeCacheKey("moments");
  const cached = reusableCacheEntry(S.panelCache, cacheKey);
  let view;
  if (cached && !force) {
    view = cached.metadata?.view;
    if (!view) {
      view = await loadMomentsTab(S.momentsTab, signal);
    } else if (!cached.fresh) {
      setTimeout(() => {
        if (S.route === "moments") void switchMomentsTab(S.momentsTab, { force: true });
      }, 0);
    }
  } else {
    view = await loadMomentsTab(S.momentsTab, signal);
  }
  S.momentsTab = view.tab;
  const panelHtml = cached && !force && cached.metadata?.view === view ? cached.html : momentsTabPanelHtml(view);
  rememberPanelSnapshot(cacheKey, panelHtml, { view });
  return `<div class="moments-page">
    <section class="moments-toolbar">
      <div><h2>动态</h2><p id="moment-page-subtitle">${esc(momentsTabDescription(view.tab, view.data))}</p></div>
      <details class="moment-compose"><summary class="btn primary">发布动态</summary><form data-form="moment-publish">
        <textarea class="ui-scrollbar" name="text" rows="4" maxlength="2000" placeholder="分享此刻的想法" required></textarea>
        <div class="moment-compose-options"><label>可见范围<select name="visibility_scope"><option>公开</option><option>仅好友可见</option><option>好友及粉丝可见</option><option>仅自己可见</option></select></label><label>话题<input name="topic" maxlength="40" placeholder="可选" /></label></div>
        <div class="moment-compose-switches"><label><input type="checkbox" name="comment_forbid" value="1" />关闭评论</label><label><input type="checkbox" name="hide_comment" value="1" />评论仅双方可见</label></div>
        <button type="submit" class="btn primary full">发布</button>
      </form></details>
    </section>
    <nav class="moment-tabs ui-scrollbar ui-scrollbar--compact" role="tablist" aria-label="动态分类">${momentsTabsHtml(view.tab)}</nav>
    <div id="moments-tab-panel" class="moments-tab-panel" role="tabpanel">${panelHtml}</div>
  </div>`;
}

function syncMomentsTabUI(tab, data = null) {
  const activeTab = normalizeMomentsTab(tab);
  root().querySelectorAll('.moment-tabs [data-action="moment-tab"]').forEach((item) => {
    const active = item.dataset.tab === activeTab;
    item.classList.toggle("on", active);
    item.setAttribute("aria-selected", String(active));
  });
  const subtitle = $("moment-page-subtitle");
  if (subtitle) subtitle.textContent = momentsTabDescription(activeTab, data);
}

async function switchMomentsTab(tab, { force = false } = {}) {
  const activeTab = normalizeMomentsTab(tab);
  const panel = $("moments-tab-panel");
  if (S.route !== "moments" || !panel) {
    S.momentsTab = activeTab;
    go("moments", { force: true });
    return;
  }
  if (S.momentsTab === activeTab && !force) return;

  const previousTab = tabPanelReady(panel) ? S.momentsTab : null;
  const previousCacheKey = routeCacheKey("moments");
  suspendMomentVideos(panel, { cancelCompat: true });
  leaveTabPanel(previousCacheKey, panel);
  discardCurrentRouteDomSnapshot();
  const seq = ++S.momentsFeedSeq;
  S.routeController?.abort();
  const controller = new AbortController();
  S.routeController = controller;
  disconnectMomentViewTracking();
  S.momentsTab = activeTab;
  syncMomentsTabUI(activeTab);
  const cacheKey = routeCacheKey("moments");
  const cached = reusableCacheEntry(S.panelCache, cacheKey);
  const panelDom = reusablePanelDomEntry(cacheKey, cached);
  const panelDomRestored = panelDom
    ? previousCacheKey === cacheKey
      ? true
      : restorePanelDomSnapshot(panel, panelDom)
    : false;
  if (cached) {
    if (!panelDomRestored) panel.innerHTML = cached.html;
    syncMomentsTabUI(activeTab, cached.metadata?.view?.data);
    observeMomentCards(panel);
    if (!force && cached.fresh) {
      rememberPanelDomSnapshot(cacheKey, panel);
      rememberCurrentPageSnapshot(cacheKey);
      return;
    }
  }
  panel.setAttribute("aria-busy", "true");
  if (cached) panel.classList.add("is-refreshing");
  else panel.classList.add("is-loading");

  try {
    const view = await loadMomentsTab(activeTab, controller.signal);
    if (controller.signal.aborted || seq !== S.momentsFeedSeq || S.route !== "moments" || S.momentsTab !== activeTab) return;
    const nextHtml = momentsTabPanelHtml(view);
    if (!panelDomRestored || cached?.html !== nextHtml) panel.innerHTML = nextHtml;
    const html = panel.innerHTML;
    clearViewProgress(panel);
    rememberPanelSnapshot(cacheKey, html, { view });
    rememberPanelDomSnapshot(cacheKey, panel);
    syncMomentsTabUI(activeTab, view.data);
    observeMomentCards(panel);
    rememberCurrentPageSnapshot(cacheKey);
  } catch (error) {
    if (controller.signal.aborted || seq !== S.momentsFeedSeq || S.route !== "moments") return;
    if (error instanceof AuthExpiredError) return;
    clearViewProgress(panel);
    if (cached) {
      observeMomentCards(panel);
      rememberPanelDomSnapshot(cacheKey, panel);
      rememberCurrentPageSnapshot(cacheKey);
      toast("已显示缓存动态，最新内容暂时无法更新", "error", 3600);
      return;
    }
    if (!previousTab) {
      panel.innerHTML = errorState(error?.message || String(error), "moments");
      return;
    }
    S.momentsTab = previousTab;
    syncMomentsTabUI(previousTab);
    syncVisibleTabs();
    observeMomentCards(panel);
    toast(error?.message || "动态加载失败，请稍后重试", "error", 4200);
  } finally {
    if (seq === S.momentsFeedSeq && S.route === "moments") {
      clearViewProgress(panel);
    }
  }
}

function relationshipToolsHtml() {
  return `<section class="relationship-tools" aria-label="关系工具">
    <details class="relationship-tool" name="relationship-tool">
      <summary><span class="relationship-tool-copy"><strong>查找用户</strong><span>通过 UID 快速查看资料或管理关注</span></span><span class="relationship-tool-state" aria-hidden="true"><span class="expand-label">展开</span><span class="collapse-label">收起</span></span></summary>
      <div class="relationship-tool-panel"><form class="relationship-tool-form" data-form="social-user"><div class="field"><label for="social-uid">对方 UID</label><input id="social-uid" name="uid" placeholder="输入用户 UID" required /></div><div class="relationship-tool-actions"><button type="submit" class="btn primary" name="intent" value="view">查看资料</button><button type="submit" class="btn secondary" name="intent" value="follow">关注</button><button type="submit" class="btn secondary" name="intent" value="unfollow">取关</button></div></form><div id="social-user-result" class="result-panel"></div></div>
    </details>
    <details class="relationship-tool relationship-tool--report" name="relationship-tool">
      <summary><span class="relationship-tool-copy"><strong>举报不友善行为</strong><span>按需填写用户或内容信息并提交</span></span><span class="relationship-tool-state" aria-hidden="true"><span class="expand-label">展开</span><span class="collapse-label">收起</span></span></summary>
      <div class="relationship-tool-panel"><form class="relationship-tool-form" data-form="social-report"><div class="field"><label for="report-id">用户或内容编号</label><input id="report-id" name="itemid" required /></div><div class="field"><label for="report-reason">原因</label><input id="report-reason" name="reason" maxlength="120" placeholder="简要说明原因" required /></div><div class="relationship-tool-actions relationship-tool-actions--single"><button type="submit" class="btn danger">提交举报</button></div></form></div>
    </details>
  </section>`;
}

async function loadSocialTab(tab, signal) {
  const activeTab = normalizeSocialTab(tab);
  let body = "";
  let applyCount = 0;
  let applyHasMore = false;

  const wrapFilterRow = (item, cardMarkup) => {
    const searchText = [item?.nickname, item?.name, item?.id, item?.uid, item?.city, item?.signature]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    return `<div data-friend-row data-search-text="${esc(searchText)}">${cardMarkup}</div>`;
  };
  if (activeTab === "friends") {
    const [friendResult, applyResult] = await Promise.allSettled([
      api("/api/social/friends", { signal }),
      api("/api/social/friend-apply?page=1&summary=1", { signal }),
    ]);
    if (friendResult.status !== "fulfilled") throw friendResult.reason;
    const friends = itemsOf(requireApiSuccess(friendResult.value, "通讯录暂时无法加载").data);
    seedEntityPresence(friends);
    rememberMessagePolicyAllowedPeers(friends);
    syncPrivateMessageControls({ refreshChat: false });
    applyCount = applyResult.status === "fulfilled" ? Number(applyResult.value.data?.count || 0) : 0;
    applyHasMore = applyResult.status === "fulfilled" && applyResult.value.data?.has_more === true;
    const friendPlaceholder = friends.length
      ? `搜索昵称、城市或 UID（共 ${friends.length} 位好友）`
      : "搜索昵称或 UID";
    body = `<section class="section contact-surface"><div class="contact-search"><label class="sr-only" for="friend-filter">搜索好友</label><input id="friend-filter" type="search" placeholder="${esc(
      friendPlaceholder
    )}" autocomplete="off" /></div>${friendListHtml(friends)}</section>`;
  } else if (activeTab === "apply") {
    const { data } = requireApiSuccess(await api("/api/social/friend-apply", { signal }), "好友申请暂时无法加载");
    seedEntityPresence(itemsOf(data));
    applyCount = Number(data?.pending_incoming_count || 0);
    applyHasMore = data?.has_more === true;
    body = `<section class="section friend-application-section"><div class="section-head"><div><h2>好友申请</h2><p>分别查看收到和发出的申请，状态会随服务端结果更新</p></div><button type="button" class="btn secondary small" data-action="refresh-route">刷新</button></div>${friendApplicationsHtml(
      data
    )}</section>`;
  } else if (activeTab === "visitors") {
    const type = S.visitorTab === "seen_by_me" ? "seen_by_me" : "seen_me";
    const { data } = await api(`/api/social/visitors?type=${encodeURIComponent(type)}&page=0`, { signal });
    const visitorItems = itemsOf(data);
    seedEntityPresence(visitorItems);
    const visitorTabs = [
      ["seen_me", "谁看过我"],
      ["seen_by_me", "我看过谁"],
    ];
    const title = type === "seen_me" ? "最近看过你的人" : "你最近看过的人";
    const detail = type === "seen_me" ? "对方访问你的资料后会显示在这里" : "在网页版查看他人资料也会记录到这里";
    const renderVisitor = (item) => visitorCard(item, type);
    const filterBar = visitorItems.length > 3
      ? `<div class="social-list-search"><input type="search" data-social-filter placeholder="筛选访客昵称、城市或 UID" autocomplete="off" /></div>`
      : "";
    body = `<section class="section contact-surface social-filter-surface"><div class="tab-row visitor-tabs ui-scrollbar ui-scrollbar--compact" role="tablist" aria-label="访客记录">${visitorTabs
      .map(
        ([id, label]) => `<button type="button" class="tab-chip${S.visitorTab === id ? " on" : ""}" data-action="visitor-tab" data-tab="${id}" role="tab" aria-selected="${
          S.visitorTab === id
        }">${label}</button>`
      )
      .join("")}</div><div class="section-head visitor-heading"><div><div class="section-title-row"><h2>${title}</h2>${
      visitorItems.length ? `<span class="section-count-pill" data-social-count>共 ${visitorItems.length} 人</span>` : ""
    }</div><p>${detail}</p></div><button type="button" class="btn secondary small" data-action="refresh-route">刷新</button></div>${filterBar}${envelopeHtml(
      data,
      (item) => wrapFilterRow(item, renderVisitor(item)),
      type === "seen_me" ? "暂时还没有访客" : "还没有浏览记录",
      detail
    )}<div class="empty-state compact-empty hide" data-social-search-empty><div><strong>没有找到匹配的访客</strong><span>换一个昵称或 UID 试试</span></div></div></section>`;
  } else {
    const paths = {
      follows: "/api/social/follows",
      fans: "/api/social/fans",
      black: "/api/social/blacklist",
    };
    const copy = {
      follows: ["我的关注", "你主动关注的人会显示在这里"],
      fans: ["我的粉丝", "关注你的人会显示在这里"],
      black: ["黑名单", "可以在这里解除屏蔽"],
    };
    const { data } = requireApiSuccess(await api(paths[activeTab], { signal }), "关系列表暂时无法加载");
    const tabItems = itemsOf(data);
    if (activeTab === "black") replaceBlockedPrivateMessagePeers(tabItems);
    else seedEntityPresence(tabItems);
    const [title, detail] = copy[activeTab];
    const renderSocial = (item) => socialCardForTab(item, activeTab);
    const filterBar = tabItems.length > 3
      ? `<div class="social-list-search"><input type="search" data-social-filter placeholder="筛选昵称、城市或 UID" autocomplete="off" /></div>`
      : "";
    body = `<section class="section contact-surface social-filter-surface"><div class="section-head"><div><div class="section-title-row"><h2>${title}</h2>${
      tabItems.length ? `<span class="section-count-pill" data-social-count>共 ${tabItems.length} 人</span>` : ""
    }</div><p>${detail}</p></div><button type="button" class="btn secondary small" data-action="refresh-route">刷新</button></div>${filterBar}${envelopeHtml(
      data,
      (item) => wrapFilterRow(item, renderSocial(item)),
      "列表还是空的",
      detail
    )}<div class="empty-state compact-empty hide" data-social-search-empty><div><strong>没有找到匹配的用户</strong><span>换一个昵称或 UID 试试</span></div></div></section>`;
  }

  return { tab: activeTab, body, applyCount, applyHasMore };
}

function socialTabsHtml(tab, applyCount = 0, applyHasMore = false) {
  const tabMeta = [
    ["friends", "通讯录"],
    ["apply", "好友申请"],
    ["follows", "关注"],
    ["fans", "粉丝"],
    ["visitors", "访客"],
    ["black", "黑名单"],
  ];
  return tabMeta
      .map(([id, label]) => {
        const countText = id === "apply" ? friendApplicationCountText(applyCount, applyHasMore) : "";
        const count = countText ? ` ${countText}` : "";
        return `<button type="button" class="tab-chip${tab === id ? " on" : ""}" data-action="social-tab" data-tab="${id}" role="tab" aria-selected="${
          tab === id
        }">${label}${count}</button>`;
      })
      .join("");
}

async function pageSocial(signal, { force = false } = {}) {
  S.socialTab = normalizeSocialTab(S.socialTab);
  const cacheKey = routeCacheKey("social");
  const cached = reusableCacheEntry(S.panelCache, cacheKey);
  if (cached && !force) {
    if (!cached.fresh) {
      setTimeout(() => {
        if (S.route === "social") void switchSocialTab(S.socialTab, { visitorTab: S.visitorTab, force: true });
      }, 0);
    }
    const metadata = cached.metadata || {};
    return `<nav class="tab-row relationship-tabs ui-scrollbar ui-scrollbar--compact" role="tablist" aria-label="关系中心分类">${socialTabsHtml(
      S.socialTab,
      metadata.applyCount,
      metadata.applyHasMore
    )}</nav>${relationshipToolsHtml()}<div id="social-tab-panel" class="social-tab-panel" role="tabpanel">${cached.html}</div>`;
  }
  const view = await loadSocialTab(S.socialTab, signal);
  rememberPanelSnapshot(cacheKey, view.body, {
    applyCount: view.applyCount,
    applyHasMore: view.applyHasMore,
  });
  return `<nav class="tab-row relationship-tabs ui-scrollbar ui-scrollbar--compact" role="tablist" aria-label="关系中心分类">${socialTabsHtml(
      view.tab,
      view.applyCount,
      view.applyHasMore
    )}</nav>${relationshipToolsHtml()}<div id="social-tab-panel" class="social-tab-panel" role="tabpanel">${view.body}</div>`;
}

function syncSocialTabUI(tab) {
  const activeTab = normalizeSocialTab(tab);
  root().querySelectorAll('.relationship-tabs [data-action="social-tab"]').forEach((item) => {
    const active = item.dataset.tab === activeTab;
    item.classList.toggle("on", active);
    item.setAttribute("aria-selected", String(active));
  });
}

async function switchSocialTab(tab, { visitorTab = S.visitorTab, force = false } = {}) {
  const activeTab = normalizeSocialTab(tab);
  const activeVisitorTab = visitorTab === "seen_by_me" ? "seen_by_me" : "seen_me";
  const sameView =
    S.socialTab === activeTab && (activeTab !== "visitors" || S.visitorTab === activeVisitorTab);
  const panel = $("social-tab-panel");
  if (S.route !== "social" || !panel) {
    S.socialTab = activeTab;
    S.visitorTab = activeVisitorTab;
    if (isMineRoute(S.route) && $("mine-tab-panel")) {
      await switchMineTab("social", { force: true });
      return;
    }
    go("social", { force: true, tab: activeTab, visitorTab: activeVisitorTab });
    return;
  }
  if (sameView && !force) return;

  const previousCacheKey = routeCacheKey("social");
  leaveTabPanel(previousCacheKey, panel);
  discardCurrentMinePanelDomSnapshot();
  discardCurrentRouteDomSnapshot();
  if (S.routeController) S.routeController.abort();
  const controller = new AbortController();
  const seq = ++S.routeSeq;
  S.routeController = controller;
  S.socialTab = activeTab;
  if (activeTab === "visitors") S.visitorTab = activeVisitorTab;
  syncSocialTabUI(activeTab);
  if (location.hash !== socialRouteHash(activeTab, S.visitorTab)) {
    history.pushState(null, "", socialRouteHash(activeTab, S.visitorTab));
  }
  const cacheKey = routeCacheKey("social");
  const cached = reusableCacheEntry(S.panelCache, cacheKey);
  const panelDom = reusablePanelDomEntry(cacheKey, cached);
  const panelDomRestored = panelDom
    ? previousCacheKey === cacheKey
      ? true
      : restorePanelDomSnapshot(panel, panelDom)
    : false;
  if (cached) {
    if (!panelDomRestored) panel.innerHTML = cached.html;
    syncFriendApplicationCount(cached.metadata?.applyCount, cached.metadata?.applyHasMore);
    void refreshVisiblePeerPresence();
    if (!force && cached.fresh) {
      rememberPanelDomSnapshot(cacheKey, panel);
      rememberPanelElementSnapshot(minePanelCacheKey("social"), $("mine-tab-panel"));
      rememberCurrentPageSnapshot(cacheKey);
      return;
    }
  } else {
    panel.innerHTML = `<div class="tab-panel-loading"><span>正在切换内容…</span></div>`;
  }
  panel.setAttribute("aria-busy", "true");
  if (cached) panel.classList.add("is-refreshing");
  else panel.classList.add("is-loading");

  try {
    const view = await loadSocialTab(activeTab, controller.signal);
    if (controller.signal.aborted || seq !== S.routeSeq || S.route !== "social" || S.socialTab !== activeTab) return;
    if (!panelDomRestored || cached?.html !== view.body) panel.innerHTML = view.body;
    clearViewProgress(panel);
    rememberPanelSnapshot(cacheKey, view.body, {
      applyCount: view.applyCount,
      applyHasMore: view.applyHasMore,
    });
    rememberPanelDomSnapshot(cacheKey, panel);
    syncFriendApplicationCount(view.applyCount, view.applyHasMore);
    rememberPanelElementSnapshot(minePanelCacheKey("social"), $("mine-tab-panel"));
    rememberCurrentPageSnapshot(cacheKey);
    void refreshVisiblePeerPresence();
  } catch (error) {
    if (error?.name === "AbortError" || seq !== S.routeSeq || S.route !== "social") return;
    if (error instanceof AuthExpiredError) return;
    clearViewProgress(panel);
    if (cached) {
      rememberPanelDomSnapshot(cacheKey, panel);
      rememberPanelElementSnapshot(minePanelCacheKey("social"), $("mine-tab-panel"));
      rememberCurrentPageSnapshot(cacheKey);
      toast("已显示缓存列表，最新数据暂时无法更新", "error", 3600);
      return;
    }
    panel.innerHTML = errorState(error?.message || String(error), "social");
  } finally {
    if (seq === S.routeSeq && S.route === "social") {
      clearViewProgress(panel);
    }
  }
}

async function loadMatchHubTab(tab, signal) {
  const activeTab = normalizeMatchTab(tab);
  if (VOICE_MATCH_ENABLED && activeTab === "voice") return pageVoiceMatch(signal);
  if (activeTab === "bottle") return pageBottle(signal);
  return pageMatching(signal);
}

function matchTabLoadingLabel(tab) {
  if (tab === "voice") return "语音匹配";
  if (tab === "bottle") return "漂流瓶";
  return "匹配";
}

async function pageMatch(signal, { force = false } = {}) {
  const tab = normalizeMatchTab(S.matchTab);
  S.matchTab = tab;
  const cacheKey = routeCacheKey("match");
  const cached = reusableCacheEntry(S.panelCache, cacheKey);
  let content;
  if (cached && !force) {
    content = cached.html;
    if (!cached.fresh) {
      setTimeout(() => {
        if (S.route === "match" && S.matchTab === tab) void switchMatchHubTab(tab, { force: true });
      }, 0);
    }
  } else {
    content = await loadMatchHubTab(tab, signal);
    rememberPanelSnapshot(cacheKey, content);
  }
  return `<div class="match-hub">${matchHubHeader(tab)}<div id="match-hub-panel" class="match-hub-panel" role="tabpanel" aria-labelledby="match-hub-tab-${tab}">${content}</div></div>`;
}

function syncMatchHubTabUI(tab) {
  const activeTab = normalizeMatchTab(tab);
  root().querySelectorAll(".match-hub-tab[data-tab]").forEach((item) => {
    const active = item.dataset.tab === activeTab;
    item.classList.toggle("on", active);
    item.setAttribute("aria-selected", String(active));
  });
  const panel = $("match-hub-panel");
  if (panel) panel.setAttribute("aria-labelledby", `match-hub-tab-${activeTab}`);
}

async function switchMatchHubTab(tab) {
  const { force = false } = arguments[1] || {};
  const activeTab = normalizeMatchTab(tab);
  if (activeTab !== "match") stopMatchStatusPolling();
  const panel = $("match-hub-panel");
  if (S.route !== "match" || !panel) {
    S.matchTab = activeTab;
    go("match", { matchTab: activeTab });
    return;
  }
  if (S.matchTab === activeTab && !force) return;

  const previousCacheKey = routeCacheKey("match");
  leaveTabPanel(previousCacheKey, panel);
  discardCurrentRouteDomSnapshot();
  if (S.routeController) S.routeController.abort();
  const controller = new AbortController();
  const seq = ++S.routeSeq;
  const resultRevision = S.matchResultRevision;
  S.routeController = controller;
  S.matchTab = activeTab;
  syncMatchHubTabUI(activeTab);
  if (location.hash !== matchRouteHash(activeTab)) {
    history.pushState(null, "", matchRouteHash(activeTab));
  }
  const cacheKey = routeCacheKey("match");
  const cached = reusableCacheEntry(S.panelCache, cacheKey);
  const panelDom = reusablePanelDomEntry(cacheKey, cached);
  const panelDomRestored = panelDom
    ? previousCacheKey === cacheKey
      ? true
      : restorePanelDomSnapshot(panel, panelDom)
    : false;
  if (cached) {
    if (!panelDomRestored) panel.innerHTML = cached.html;
    if (VOICE_MATCH_ENABLED && activeTab === "voice") void hydrateVoiceMatchPanel();
    if (!force && cached.fresh) {
      if (activeTab === "match") hydrateMatchStatusPolling();
      rememberPanelDomSnapshot(cacheKey, panel);
      rememberCurrentPageSnapshot(cacheKey);
      return;
    }
  } else {
    panel.innerHTML = `<div class="match-panel-loading"><span>正在切换到${matchTabLoadingLabel(activeTab)}…</span></div>`;
  }
  panel.setAttribute("aria-busy", "true");
  if (cached) panel.classList.add("is-refreshing");
  else panel.classList.add("is-loading");

  try {
    const content = await loadMatchHubTab(activeTab, controller.signal);
    if (controller.signal.aborted || seq !== S.routeSeq || S.route !== "match" || S.matchTab !== activeTab) return;
    if (activeTab === "match" && resultRevision !== S.matchResultRevision) return;
    if (!panelDomRestored || cached?.html !== content) panel.innerHTML = content;
    clearViewProgress(panel);
    rememberPanelSnapshot(cacheKey, content);
    rememberPanelDomSnapshot(cacheKey, panel);
    rememberCurrentPageSnapshot(cacheKey);
    if (VOICE_MATCH_ENABLED && activeTab === "voice") void hydrateVoiceMatchPanel();
    if (activeTab === "match") hydrateMatchStatusPolling();
  } catch (error) {
    if (error?.name === "AbortError" || seq !== S.routeSeq || S.route !== "match") return;
    if (error instanceof AuthExpiredError) return;
    clearViewProgress(panel);
    if (cached) {
      rememberPanelDomSnapshot(cacheKey, panel);
      rememberCurrentPageSnapshot(cacheKey);
      toast("已显示缓存状态，最新数据暂时无法更新", "error", 3600);
      return;
    }
    panel.innerHTML = errorState(error?.message || String(error), "match");
  } finally {
    if (seq === S.routeSeq && S.route === "match") {
      clearViewProgress(panel);
    }
  }
}

async function pageWallet(signal) {
  const { data } = requireApiSuccess(await api("/api/wallet", { signal }), "资产信息暂时无法加载");
  if (data.user) applyUser(data.user);
  const user = data.user || S.user || {};
  const membership = data.membership || user;
  const gifts = itemsOf(data.my_gifts);
  return `<div class="stats-grid">${statCard(user.money ?? "0", "乐园币余额")}${statCard(membershipText(membership.vip), "普通会员")}${statCard(
    membershipText(membership.svip),
    "高级会员"
  )}${statCard(user.is_realname ? "已完成" : "未完成", "实名认证")}</div>
    <section class="section"><div class="surface-card"><div class="section-head"><div><h2>会员权益</h2><p>会员状态由服务端资料下发并自动刷新</p></div></div><div class="notice"><strong>服务端权益已保留</strong><div>当前页面只展示服务端返回的普通会员和高级会员状态，不在本项目内修改会员有效期。</div></div></div></section>
    <section class="section"><div class="surface-card"><div class="section-head"><div><h2>提现</h2><p>需要完成实名；请仔细确认账户和金额</p></div></div><form class="inline-form" data-form="wallet-withdraw"><div class="field"><label for="withdraw-account">支付宝账号</label><input id="withdraw-account" name="alipay" autocomplete="off" required /></div><div class="field"><label for="withdraw-name">真实姓名</label><input id="withdraw-name" name="name" autocomplete="off" required /></div><div class="field"><label for="withdraw-amount">金额</label><input id="withdraw-amount" name="amount" type="number" min="0.01" step="0.01" inputmode="decimal" required /></div><button type="submit" class="btn danger">确认提现</button></form></div></section>
    <section class="section"><div class="section-head"><div><h2>我的礼物</h2><p>背包中的礼物会独立展示，不再混作用户</p></div></div>${
      gifts.length
        ? `<div class="gift-scroll ui-scrollbar ui-scrollbar--compact">${gifts.map(giftCard).join("")}</div>`
        : emptyState("背包还没有礼物", "收到或由服务端发放的礼物会出现在这里")
    }</section><div id="wallet-result" class="result-panel"></div>`;
}

async function pageTasks(signal) {
  const { data } = requireApiSuccess(await api("/api/tasks", { signal }), "任务列表暂时无法加载");
  const tasks = itemsOf(data);
  resetMomentViewTaskAssist();
  return `<section class="hero-card"><div class="hero-copy"><p class="eyebrow">成长任务</p><h2>每一次认真参与，都值得一点奖励</h2><p>任务进度由服务端统计，领取结果以服务端为准。</p></div></section>
    <section class="section"><div class="section-head"><div><h2>成长任务</h2><p>${tasks.length ? `共 ${tasks.length} 个任务；更新只会读取最新进度，不会重置任务` : "今日任务列表；更新不会重置任务"}</p></div><button type="button" class="btn secondary small" data-action="refresh-route" title="重新读取服务端任务进度，不会重置任务">更新进度</button></div>${
      tasks.length ? `<div class="stack">${tasks.map(taskCard).join("")}</div>` : emptyState("暂无任务", "稍后再来看看新的成长目标")
    }</section><div id="task-result" class="result-panel"></div>`;
}

function normalizedProfileGender(value) {
  const normalized = String(value || "").trim().toLowerCase();
  if (["male", "男"].includes(normalized)) return "male";
  if (["female", "女"].includes(normalized)) return "female";
  if (["other", "其他"].includes(normalized)) return "other";
  return "unspecified";
}

function profileGenderOptions(value) {
  const current = normalizedProfileGender(value);
  return [
    ["unspecified", "保密"],
    ["male", "男"],
    ["female", "女"],
    ["other", "其他"],
  ]
    .map(([key, label]) => `<option value="${key}" ${key === current ? "selected" : ""}>${label}</option>`)
    .join("");
}

async function pageMe(signal) {
  const { data } = requireApiSuccess(await api("/api/profile/me", { signal }), "个人资料暂时无法加载");
  const user = { ...(S.user || {}), ...(data.user || {}) };
  if (data.user) applyUser(user);
  const name = user.nickname || "乐园用户";
  const countAt = (key) => {
    const value = Number(S.meStats?.[key]);
    return Number.isFinite(value) && value >= 0 ? String(value) : "—";
  };
  return `<section class="profile-summary-card"><div class="profile-head">${avatarHtml(
    user.avatar || user.portrait,
    user.avatar_fallback || user.avatarFallback
  )}<div><h2>${esc(
    name
  )}</h2><p>UID ${esc(user.uid || user.id || "—")} · ${user.is_realname ? "已实名" : "未实名"} · 乐园币 ${esc(
    user.money ?? "0"
  )}</p></div><button type="button" class="btn secondary small profile-edit-button" data-action="focus-profile-editor">编辑资料</button></div>
    <div class="profile-stats ui-scrollbar ui-scrollbar--compact">
      <button type="button" data-action="social-open-tab" data-tab="friends"><strong data-me-stat="friends">${esc(countAt("friends"))}</strong><span>好友</span></button>
      <button type="button" data-action="social-open-tab" data-tab="follows"><strong data-me-stat="follows">${esc(countAt("follows"))}</strong><span>关注</span></button>
      <button type="button" data-action="social-open-tab" data-tab="fans"><strong data-me-stat="fans">${esc(countAt("fans"))}</strong><span>粉丝</span></button>
      <button type="button" data-action="social-open-tab" data-tab="visitors" data-visitor-tab="seen_me"><strong data-me-stat="visitors">${esc(countAt("visitors"))}</strong><span>谁看过我</span></button>
    </div></section>
    <section class="section" id="profile-editor"><div class="form-grid">
      <form class="surface-card profile-details-editor" data-form="profile-details"><div class="section-head"><div><h2>基本资料</h2><p>资料以原账号服务为准，保存结果会直接提交到原 APK 接口</p></div></div><div class="field"><label for="profile-nickname">昵称</label><input id="profile-nickname" name="nickname" value="${esc(
        user.nickname || user.name || ""
      )}" minlength="2" maxlength="32" autocomplete="nickname" required /></div><div class="field"><label for="profile-signature">个性签名</label><textarea id="profile-signature" name="signature" rows="3" maxlength="280" placeholder="可选">${esc(
        user.signature || ""
      )}</textarea></div><div class="field"><label for="profile-city">城市</label><input id="profile-city" name="city" value="${esc(
        user.city || ""
      )}" maxlength="64" autocomplete="address-level2" placeholder="可选" /></div><div class="field"><label for="profile-gender">性别</label><select id="profile-gender" name="gender">${profileGenderOptions(
        user.gender || user.sex
      )}</select></div><button type="submit" class="btn primary full mt-sm">保存基本资料</button></form>
      <div class="surface-card"><div class="section-head"><div><h2>账户信息</h2><p>仅展示必要的非敏感字段</p></div></div>${keyValueView({
        uid: user.uid || user.id,
        nickname: name,
        is_realname: Boolean(user.is_realname),
        money: user.money,
        vip: user.vip,
        svip: user.svip,
        user_role: user.user_role,
      })}</div>
    </div></section>
    <section class="section"><div class="surface-card profile-service-card"><div class="section-head"><div><h2>资料与礼仪</h2><p>查看账号认证、礼仪分和推荐码</p></div></div><div class="button-row profile-query-actions"><button type="button" class="btn secondary" data-action="face-status" aria-controls="me-result" aria-pressed="false">查看实名状态</button><button type="button" class="btn secondary" data-action="etiquette" aria-controls="me-result" aria-pressed="false">查看礼仪分</button><button type="button" class="btn secondary" data-action="referral-get" aria-controls="me-result" aria-pressed="false">查看推荐码</button></div><div id="me-result" class="result-panel profile-query-result-panel" aria-live="polite"></div><form class="inline-form profile-referral-form" data-form="referral-set"><div class="field"><label for="referral-value">设置推荐码</label><input id="referral-value" name="referral" placeholder="输入推荐码" required /></div><button type="submit" class="btn secondary">保存</button></form></div></section>`;
}

async function pageSettings() {
  return `<section class="section"><div class="surface-card"><div class="section-head"><div><h2>聊天列表</h2><p>控制联系人会话的加载范围</p></div></div>
    <label class="check-line"><input type="checkbox" data-setting="show-all-conversations" ${
      S.showAllConversations ? "checked" : ""
    } /><span><strong>显示全部会话</strong><small class="field-help">默认关闭；开启后请求并显示全部会话，关闭时只显示最近一周内发送或接收过消息的会话</small></span></label>
  </div></section>`;
}

function agentConnectionStatusText(connection) {
  if (!connection) return "尚未配置";
  if (connection.last_test_status === "ok") return "连接测试通过";
  if (connection.last_test_status === "failed") return "最近一次连接测试失败";
  return "尚未测试连接";
}

function agentStyleProfileHtml(profile) {
  if (!profile) {
    return `<div class="notice"><strong>尚未形成语言风格</strong><div>启用运行器后，可从本人已归档的历史文字消息中提炼稳定表达习惯。模型生成的内容不会重新进入风格学习。</div></div>`;
  }
  const traits = profile.traits && typeof profile.traits === "object" ? profile.traits : {};
  const traitLabels = {
    tone: "语气",
    sentence_pattern: "句式",
    vocabulary: "用词",
    punctuation: "标点",
    expressions: "常用表达",
    do: "建议保持",
    avoid: "建议避免",
  };
  const rows = Object.entries(traitLabels)
    .filter(([key]) => traits[key] !== undefined && traits[key] !== null && traits[key] !== "")
    .map(([key, label]) => {
      const value = Array.isArray(traits[key]) ? traits[key].join("；") : String(traits[key]);
      return `<div class="kv-row"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`;
    })
    .join("");
  return `<div class="notice"><strong>${esc(profile.summary || "已生成语言风格")}</strong><div>基于 ${esc(
    profile.source_message_count || 0
  )} 条本人历史消息，生成于 ${esc(formatBottleTime(profile.generated_at))}</div></div>${
    rows ? `<div class="kv-list">${rows}</div>` : ""
  }`;
}

function aiAgentExecutionActionLabel(action) {
  return AI_AGENT_EXECUTION_ACTIONS[action]?.label || "账号动作";
}

function requireAiAgentExecutionAction(action, { requireAutoSend = false } = {}) {
  const normalized = String(action || "").trim();
  const execution = S.aiAgentExecutionStatus;
  if (!S.aiAgentExecutionAccessEnabled || !execution) throw new Error("账号执行功能当前不可用");
  if (!execution.user_enabled) throw new Error("请先主动开启账号执行功能");
  if (!S.aiAgentModelReady) throw new Error("请先完成模型连接和运行设置");
  if (!execution.allowed_actions.includes(normalized) || !execution.selected_actions.includes(normalized)) {
    throw new Error("该动作未加入你的执行白名单");
  }
  if (requireAutoSend && !execution.auto_send_enabled) {
    throw new Error("请先开启生成后直接发送权限");
  }
  return execution;
}

function agentExecutionActionReview(action, target, content) {
  const spec = AI_AGENT_EXECUTION_ACTIONS[action];
  if (!spec) throw new Error("请选择有效的账号动作");
  const normalizedTarget = String(target || "").trim();
  const normalizedContent = String(content || "").trim();
  if (spec.needsTarget && !normalizedTarget) throw new Error("请输入目标用户编号");
  if (normalizedTarget.length > 128) throw new Error("目标用户编号过长");
  if (spec.needsContent && !normalizedContent) throw new Error("请输入要执行的文字内容");
  if (normalizedContent.length > 2000) throw new Error("执行内容不能超过 2000 个字符");
  return {
    target: spec.needsTarget ? normalizedTarget : "",
    content: spec.needsContent ? normalizedContent : "",
  };
}

function renderAiAgentExecutionConfirmation() {
  const panel = $("agent-execution-confirmation");
  const pending = S.aiAgentPendingExecution;
  stopAiAgentConfirmationCountdown();
  if (!panel) return;
  if (
    !pending ||
    pending.sessionGeneration !== S.sessionGeneration ||
    pending.executionGeneration !== S.aiAgentExecutionGeneration
  ) {
    panel.replaceChildren();
    return;
  }
  const directReply = pending.kind === "reply_send";
  const title = directReply ? "确认生成并立即发送" : `确认执行：${aiAgentExecutionActionLabel(pending.action)}`;
  const contentReview = pending.content
    ? `<div class="field"><label for="agent-execution-review-content">将要执行的文字内容</label><textarea id="agent-execution-review-content" rows="6" readonly>${esc(
        pending.content
      )}</textarea></div>`
    : "";
  const objectiveReview = pending.objective
    ? `<div class="field"><label for="agent-execution-review-objective">生成目标</label><textarea id="agent-execution-review-objective" rows="4" readonly>${esc(
        pending.objective
      )}</textarea></div>`
    : "";
  panel.innerHTML = `<div class="notice"><strong>${esc(title)}</strong><div>${
    directReply
      ? "确认后服务端会生成新回复并立即发送，最终发送文本不会先以草稿形式返回。"
      : "这是实际账号操作，不是草稿生成。服务端一次性确认凭证有效期为 5 分钟，请再次核对目标和内容。"
  }</div>${directReply ? "" : '<div id="agent-execution-countdown"></div>'}</div>
    ${
      !directReply && pending.serverSummary
        ? `<div class="kv-list"><div class="kv-row"><span>服务端确认摘要</span><strong>${esc(pending.serverSummary)}</strong></div></div>`
        : ""
    }
    ${pending.target ? `<div class="kv-list"><div class="kv-row"><span>目标用户编号</span><strong>${esc(pending.target)}</strong></div></div>` : ""}
    ${contentReview}${objectiveReview}
    <div class="button-row"><button type="button" class="btn primary" data-action="agent-confirm-execution">${esc(
      directReply ? "确认生成并发送" : `确认${aiAgentExecutionActionLabel(pending.action)}`
    )}</button><button type="button" class="btn secondary" data-action="agent-cancel-execution">取消本次执行</button></div>`;
  if (!directReply && Number(pending.expiresAt) > 0) {
    const updateCountdown = () => {
      const el = $("agent-execution-countdown");
      if (!el || S.aiAgentPendingExecution !== pending) {
        stopAiAgentConfirmationCountdown();
        return;
      }
      const remaining = Math.max(0, Math.ceil((Number(pending.expiresAt) - Date.now()) / 1000));
      if (remaining <= 0) {
        clearAiAgentPendingExecution();
        toast("一次性确认凭证已过期，请重新检查执行内容");
        return;
      }
      el.textContent = `确认凭证剩余有效时间 ${Math.floor(remaining / 60)} 分 ${String(remaining % 60).padStart(2, "0")} 秒`;
    };
    updateCountdown();
    if (S.aiAgentPendingExecution === pending) {
      aiAgentConfirmationCountdownTimer = setInterval(updateCountdown, 1000);
    }
  }
}

async function stageAiAgentExecution({ kind, action, target = "", content = "", objective = "" }) {
  const directReply = kind === "reply_send";
  requireAiAgentExecutionAction(action, { requireAutoSend: directReply });
  if (directReply && !S.aiAgentModelReady) throw new Error("请先完成模型连接和运行设置");
  const reviewed = directReply
    ? { target: String(target || "").trim(), content: "" }
    : agentExecutionActionReview(action, target, content);
  if (directReply && !reviewed.target) throw new Error("请输入目标用户编号");
  if (reviewed.target.length > 128) throw new Error("目标用户编号过长");
  const normalizedObjective = String(objective || "").trim();
  if (directReply && !normalizedObjective) throw new Error("请填写本次回复目标");
  if (normalizedObjective.length > 2000) throw new Error("回复目标不能超过 2000 个字符");
  clearAiAgentPendingExecution();
  const generation = S.sessionGeneration;
  const executionGeneration = S.aiAgentExecutionGeneration;
  const idempotencyKey = newAgentIdempotencyKey();
  let confirmationToken = "";
  let expiresAt = 0;
  let serverSummary = "";
  if (!directReply) {
    const body = { action, idempotency_key: idempotencyKey };
    if (reviewed.target) body.target_upstream_uid = reviewed.target;
    if (reviewed.content) body.content = reviewed.content;
    const prepared = await agentExecutionApi("/api/agent/actions/prepare", {
      method: "POST",
      body: JSON.stringify(body),
      timeout: 30000,
    });
    if (
      generation !== S.sessionGeneration ||
      executionGeneration !== S.aiAgentExecutionGeneration
    ) {
      return;
    }
    requireAiAgentExecutionAction(action);
    confirmationToken = String(prepared.confirmation_token || "").trim();
    const hasExpiresIn = Object.prototype.hasOwnProperty.call(prepared, "expires_in");
    const rawExpiresIn = Number(prepared.expires_in);
    if (hasExpiresIn && (!Number.isFinite(rawExpiresIn) || rawExpiresIn <= 0)) {
      throw new Error("服务端返回的一次性确认凭证已失效");
    }
    const expiresIn = hasExpiresIn ? Math.min(300, rawExpiresIn) : 300;
    if (!confirmationToken || confirmationToken.length > 4096) {
      throw new Error("服务端未返回有效的一次性确认凭证");
    }
    expiresAt = Date.now() + expiresIn * 1000;
    serverSummary = String(prepared.summary || "").trim().slice(0, 500);
  }
  S.aiAgentPendingExecution = Object.freeze({
    sessionGeneration: generation,
    executionGeneration,
    kind: directReply ? "reply_send" : "action",
    action,
    target: reviewed.target,
    content: reviewed.content,
    objective: normalizedObjective,
    idempotencyKey,
    confirmationToken,
    expiresAt,
    serverSummary,
  });
  renderAiAgentExecutionConfirmation();
  $("agent-execution-confirmation")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function executeAiAgentPendingExecution() {
  const pending = S.aiAgentPendingExecution;
  if (
    !pending ||
    pending.sessionGeneration !== S.sessionGeneration ||
    pending.executionGeneration !== S.aiAgentExecutionGeneration
  ) {
    clearAiAgentPendingExecution();
    throw new Error("待确认内容已失效，请重新检查执行内容");
  }
  const directReply = pending.kind === "reply_send";
  requireAiAgentExecutionAction(pending.action, { requireAutoSend: directReply });
  if (directReply && !S.aiAgentModelReady) throw new Error("模型运行状态已变化，请重新检查");
  if (!directReply) {
    if (!pending.confirmationToken || Date.now() >= Number(pending.expiresAt || 0)) {
      clearAiAgentPendingExecution();
      throw new Error("一次性确认凭证已过期，请重新检查执行内容");
    }
  }
  const confirmed = window.confirm(
    directReply
      ? `确认让模型生成新回复并立即发送给用户 ${pending.target}？最终文本不会先返回审核。`
      : `确认实际执行“${aiAgentExecutionActionLabel(pending.action)}”？该操作会立即影响你的社交账号。`
  );
  if (!confirmed) return null;
  const generation = S.sessionGeneration;
  let data;
  try {
    if (directReply) {
      data = await agentExecutionApi("/api/agent/replies/send", {
        method: "POST",
        body: JSON.stringify({
          peer_upstream_uid: pending.target,
          objective: pending.objective,
          idempotency_key: pending.idempotencyKey,
        }),
        timeout: 120000,
      });
    } else {
      const body = {
        action: pending.action,
        idempotency_key: pending.idempotencyKey,
        confirmation_token: pending.confirmationToken,
      };
      if (pending.target) body.target_upstream_uid = pending.target;
      if (pending.content) body.content = pending.content;
      data = await agentExecutionApi("/api/agent/actions/execute", {
        method: "POST",
        body: JSON.stringify(body),
        timeout: 30000,
      });
    }
  } catch (error) {
    if (!directReply && [400, 409, 410, 422].includes(Number(error?.status || 0))) {
      clearAiAgentPendingExecution();
    }
    throw error;
  }
  if (S.aiAgentPendingExecution === pending) clearAiAgentPendingExecution();
  if (pending.action === "publish_text_post") clearMomentCache();
  if (["follow_user", "unfollow_user"].includes(pending.action)) {
    clearRelationshipCache(["follows", "fans"]);
  }
  if (pending.action === "send_private_message") clearViewCacheKey("msg");
  const successMessage = data.message || `${aiAgentExecutionActionLabel(pending.action)}已执行`;
  toast(successMessage);
  clearViewCacheKey("agent");
  if (generation === S.sessionGeneration && S.route === "agent") {
    const panel = $("agent-execution-confirmation");
    const executedText = directReply ? String(data.draft || "").trim() : pending.content;
    if (panel) {
      panel.innerHTML = `<div class="notice"><strong>${esc(successMessage)}</strong><div>服务端已确认本次操作完成。再次执行需要重新检查并确认。</div></div>${
        executedText
          ? `<div class="field"><label for="agent-execution-result-content">本次已执行文字</label><textarea id="agent-execution-result-content" rows="6" readonly>${esc(
              executedText
            )}</textarea></div>`
          : ""
      }`;
    }
  }
  return data;
}

function syncAgentExecutionActionForm(form) {
  if (!form) return;
  const action = String(form.elements.namedItem("action")?.value || "");
  const spec = AI_AGENT_EXECUTION_ACTIONS[action] || null;
  const targetField = form.querySelector("[data-agent-execution-target-field]");
  const contentField = form.querySelector("[data-agent-execution-content-field]");
  const targetInput = form.elements.namedItem("target_upstream_uid");
  const contentInput = form.elements.namedItem("content");
  if (targetField) targetField.hidden = !spec?.needsTarget;
  if (contentField) contentField.hidden = !spec?.needsContent;
  if (targetInput) {
    targetInput.required = Boolean(spec?.needsTarget);
    if (!spec?.needsTarget) targetInput.value = "";
  }
  if (contentInput) {
    contentInput.required = Boolean(spec?.needsContent);
    if (!spec?.needsContent) contentInput.value = "";
  }
}

function syncAgentExecutionSettingsForm(form) {
  if (!form) return;
  const userEnabled = Boolean(form.elements.namedItem("user_enabled")?.checked);
  const sendSelected = Boolean(
    form.querySelector('input[name="selected_actions"][value="send_private_message"]:checked')
  );
  const autoSendInput = form.elements.namedItem("auto_send_enabled");
  if (!autoSendInput) return;
  autoSendInput.disabled = !userEnabled || !sendSelected;
  if (autoSendInput.disabled) autoSendInput.checked = false;
}

function aiAgentAutonomyTimeValue(value) {
  const minute = Number(value);
  const normalized = Number.isInteger(minute) ? Math.min(1439, Math.max(0, minute)) : 0;
  return `${String(Math.floor(normalized / 60)).padStart(2, "0")}:${String(normalized % 60).padStart(2, "0")}`;
}

function aiAgentAutonomyMinuteValue(value, label) {
  const normalized = String(value || "").trim();
  const match = /^(\d{2}):(\d{2})$/.exec(normalized);
  if (!match) throw new Error(`请选择有效的${label}`);
  const hour = Number(match[1]);
  const minute = Number(match[2]);
  if (hour > 23 || minute > 59) throw new Error(`请选择有效的${label}`);
  return hour * 60 + minute;
}

function aiAgentAutonomyInteger(values, name, label, minimum, maximum) {
  const value = Number(values[name]);
  if (!Number.isInteger(value) || value < minimum || value > maximum) {
    throw new Error(`${label}必须是 ${minimum} 到 ${maximum} 之间的整数`);
  }
  return value;
}

function aiAgentAutonomyTaskTypeLabel(task) {
  const type = String(task?.task_type || task?.type || task?.action_type || "").trim();
  return (
    {
      reply_to_message: "自动回复",
      scheduled_post: "定时文字动态",
      follow_target: "白名单关注",
      unfollow_target: "白名单取消关注",
      browse_online: "浏览在线用户",
      request_match: "在线匹配",
      proactive_message: "主动私信",
      follow_discovered: "关注候选用户",
      request_friend: "好友申请",
      send_private_message: "自动回复",
      publish_text_post: "定时文字动态",
      follow_user: "白名单关注",
      unfollow_user: "白名单取消关注",
      browse_online_users: "浏览在线用户",
      request_text_match: "在线匹配",
    }[type] || "Agent 任务"
  );
}

function aiAgentAutonomyTaskStatusLabel(task) {
  const status = String(task?.status || "").trim();
  return (
    {
      queued: "排队中",
      deferred: "等待运行",
      leased: "已领取",
      generating: "正在生成",
      dispatching: "正在执行",
      succeeded: "已完成",
      failed: "执行失败",
      cancelled: "已取消",
      stale: "已失效",
      manual_review: "结果待核对",
    }[status] || status || "状态未知"
  );
}

function agentAutonomyRecentTasksHtml(tasks) {
  if (!tasks.length) {
    return `<div class="notice"><strong>暂无最近任务</strong><div>只有满足全部门禁并进入队列的任务才会显示在这里。</div></div>`;
  }
  return `<div class="stack agent-autonomy-task-list">${tasks
    .map((task) => {
      const status = String(task.status || "").trim();
      const outcomeUnknown = task.outcome_unknown === true || status === "manual_review";
      const timestamp = task.finished_at || task.updated_at || task.scheduled_for || task.created_at;
      const detail = [
        timestamp ? formatSocialTime(timestamp) : "",
        task.target_upstream_uid ? `目标 ${String(task.target_upstream_uid).slice(0, 128)}` : "",
        task.stable_error_code ? `原因 ${String(task.stable_error_code).slice(0, 160)}` : "",
      ]
        .filter(Boolean)
        .join(" · ");
      return `<div class="notice${outcomeUnknown || status === "failed" ? " warn" : ""}"><strong>${esc(
        aiAgentAutonomyTaskTypeLabel(task)
      )} · ${esc(aiAgentAutonomyTaskStatusLabel(task))}</strong>${
        detail ? `<div>${esc(detail)}</div>` : ""
      }${
        outcomeUnknown
          ? `<div>结果暂无法确认，系统已停止重试并保留记录。</div>`
          : ""
      }</div>`;
    })
    .join("")}</div>`;
}

function normalizeAiAgentTab(value) {
  const normalized = String(value || "").trim();
  return AI_AGENT_TABS.some((item) => item.id === normalized) ? normalized : "overview";
}

function aiAgentTabsHtml(activeTab) {
  return AI_AGENT_TABS.map(
    (item) => `<button type="button" id="agent-menu-${item.id}" class="agent-menu-item${
      item.id === activeTab ? " on" : ""
    }" role="tab" aria-selected="${String(item.id === activeTab)}" tabindex="${
      item.id === activeTab ? "0" : "-1"
    }" aria-controls="agent-tab-panel-${
      item.id
    }" data-action="agent-tab" data-tab="${item.id}"><strong>${esc(
      item.label
    )}</strong><small>${esc(item.detail)}</small></button>`
  ).join("");
}

function aiAgentPanelHidden(tab) {
  return normalizeAiAgentTab(S.aiAgentTab) === tab ? "" : "hidden";
}

function switchAiAgentTab(tab) {
  const activeTab = normalizeAiAgentTab(tab);
  S.aiAgentTab = activeTab;
  root().querySelectorAll('[data-action="agent-tab"]').forEach((button) => {
    const active = button.dataset.tab === activeTab;
    button.classList.toggle("on", active);
    button.setAttribute("aria-selected", String(active));
    button.tabIndex = active ? 0 : -1;
  });
  root().querySelectorAll("[data-agent-tab-panel]").forEach((panel) => {
    panel.hidden = panel.dataset.agentTabPanel !== activeTab;
  });
}

function syncAgentAutonomySettingsForm(form) {
  if (!form) return;
  const autonomy = S.aiAgentAutonomyStatus;
  const configurable =
    autonomy?.user_authorized === true && S.aiAgentExecutionStatus?.available === true;
  form.querySelectorAll("input, textarea, select, button").forEach((control) => {
    control.disabled = !configurable;
  });
  const submit = form.querySelector('button[type="submit"]');
  if (submit) {
    const enabled = Boolean(form.elements.namedItem("user_enabled")?.checked);
    submit.textContent = enabled
      ? autonomy?.user_enabled
        ? "保存运行设置"
        : "开始运行"
      : autonomy?.user_enabled
        ? "暂停 Agent"
        : "保存设置";
  }
}

function agentAutonomySectionHtml(autonomy) {
  if (!autonomy?.visible) return "";
  const presentation = aiAgentAutonomyPresentation(autonomy);
  const configurable =
    autonomy.user_authorized === true && S.aiAgentExecutionStatus?.available === true;
  const controlDisabled = configurable ? "" : "disabled";
  const haltedReason = autonomy.halted_reason
    ? `<div>暂停原因：${esc(autonomy.halted_reason)}</div>`
    : "";
  const usage = autonomy.usage_today || {};
  const stats = [
    ["浏览", usage.browse_actions || 0],
    ["匹配", usage.match_actions || 0],
    ["上下文回复", usage.reply_actions || 0],
    ["主动私信", usage.outreach_actions || 0],
    ["关系操作", usage.relationship_actions || 0],
  ]
    .map(
      ([label, value]) =>
        `<div class="agent-social-stat"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`
    )
    .join("");
  const capabilityControl = ([name, label, detail]) =>
    `<label class="agent-social-capability"><input name="${name}" type="checkbox" ${
      autonomy[name] ? "checked" : ""
    } ${controlDisabled} /><span><strong>${esc(label)}</strong><small>${esc(detail)}</small></span></label>`;
  const capabilityGroups = [
    [
      "发现新用户",
      "从在线列表和文字匹配中寻找新的聊天对象",
      [
        ["discovery_enabled", "浏览在线用户", "定期查看在线列表并保存可继续了解的用户"],
        ["text_match_enabled", "在线匹配", "按设定节奏发起文字匹配并保留匹配结果"],
      ],
    ],
    [
      "推进关系",
      "只对已发现且符合条件的用户逐步建立关系",
      [
        ["follow_discovered_enabled", "关注合适用户", "从最近发现的候选中选择合适用户关注"],
        ["friend_request_enabled", "发送好友申请", "在关系自然推进后发送简短、克制的申请"],
      ],
    ],
    [
      "维护对话",
      "消息会像正常聊天一样进入会话记录",
      [
        ["proactive_message_enabled", "主动发起私信", "没有未回复外发消息时才发送一次自然开场"],
        ["auto_reply_enabled", "根据上下文回复", "全局处理当前连续会话中仍未回复的低风险文字消息"],
      ],
    ],
  ]
    .map(
      ([title, detail, options]) =>
        `<fieldset class="agent-capability-group"><legend>${esc(title)}</legend><p>${esc(
          detail
        )}</p><div class="agent-social-capability-grid">${options
          .map(capabilityControl)
          .join("")}</div></fieldset>`
    )
    .join("");
  const errorStats = [
    usage.failed_actions ? `失败 ${usage.failed_actions}` : "",
    usage.outcome_unknown_actions ? `待核对 ${usage.outcome_unknown_actions}` : "",
  ]
    .filter(Boolean)
    .join(" · ");
  return `<section class="agent-social-shell" id="agent-autonomy-section">
    <div id="agent-tab-panel-overview" class="agent-tab-panel" data-agent-tab-panel="overview" role="tabpanel" aria-labelledby="agent-menu-overview" ${aiAgentPanelHidden(
      "overview"
    )}>
      <div class="agent-social-status${presentation.warning ? " is-warning" : ""}" data-agent-autonomy-notice>
        <div><p class="eyebrow">自动社交 Agent</p><h2 data-agent-autonomy-title>${esc(
          presentation.title
        )}</h2><p data-agent-autonomy-detail>${esc(presentation.detail)}</p>${haltedReason}</div>
        <span class="agent-capability-state" data-agent-autonomy-state>${esc(
          presentation.state
        )}</span>
      </div>
      <div class="agent-social-overview-grid">
        <section class="surface-card agent-social-summary"><div class="section-head"><div><p class="eyebrow">运行概览</p><h2>今日统计</h2><p>仅展示已完成动作，不提供预算设置</p></div></div><div class="agent-social-stats" aria-label="今日动作统计">${stats}</div>${
          errorStats ? `<div class="agent-social-stat-note">今日异常：${esc(errorStats)}</div>` : ""
        }</section>
        <section class="surface-card agent-social-activity"><div class="section-head"><div><h2>最近动作</h2><p>消息、匹配和关系变化会同时进入对应记录</p></div><button type="button" class="btn secondary small" data-action="agent-refresh-autonomy-tasks">刷新</button></div><div id="agent-autonomy-tasks">${agentAutonomyRecentTasksHtml(
          autonomy.recent_tasks
        )}</div></section>
      </div>
      <div class="notice agent-social-boundary"><strong>运行边界</strong><div>Agent 每次只执行已授权的固定动作，不会获取 Cookie、Token 或任意网址访问能力。相同用户会按发现、关注、好友申请、私信的顺序逐步互动；存在未回复外发消息时不会重复触达。外部结果无法确认时会自动停止重试并保留记录。</div></div>
    </div>
    <div id="agent-tab-panel-capabilities" class="agent-tab-panel" data-agent-tab-panel="capabilities" role="tabpanel" aria-labelledby="agent-menu-capabilities" ${aiAgentPanelHidden(
      "capabilities"
    )}>
      <form class="surface-card agent-social-form" data-form="agent-autonomy-settings" autocomplete="off">
        <div class="section-head"><div><p class="eyebrow">能力与节奏</p><h2>自动社交能力</h2><p>按发现、关系推进、对话维护分组配置，运行频率在本页下方统一控制</p></div></div>
        <label class="check-line agent-primary-toggle"><input name="user_enabled" type="checkbox" ${
          autonomy.user_enabled ? "checked" : ""
        } ${controlDisabled} /><span>运行自动社交 Agent</span></label>
        <div class="agent-capability-groups">${capabilityGroups}</div>
        <div class="agent-form-section agent-communication-section"><div class="section-head"><div><h3>交流原则</h3><p>只控制聊天目标和表达边界，不会替代发送前安全检查</p></div></div><div class="field agent-communication-field"><label for="agent-autonomy-brief">表达要求</label><textarea id="agent-autonomy-brief" name="operation_brief" rows="4" maxlength="4000" placeholder="例如：表达自然直接，少用语气词，不连续使用哈哈，不乱用称呼；不要索取联系方式" ${controlDisabled}>${esc(
          autonomy.operation_brief
        )}</textarea><p class="field-help">首次触达不得声称看过对方主页、动态或资料；上下文不足时只能使用中性开场。</p></div></div>
        <fieldset class="agent-cadence-group"><legend>运行时间与节奏</legend><p>动作间隔推荐采用更自然的节奏；发现间隔默认 10 秒。</p><div class="form-grid">
          <div class="field"><label for="agent-autonomy-timezone">时区</label><input id="agent-autonomy-timezone" name="timezone" maxlength="64" value="${esc(
            autonomy.timezone
          )}" ${controlDisabled} required /></div>
          <div class="field"><label for="agent-autonomy-start">开始时间</label><input id="agent-autonomy-start" name="active_start_minute" type="time" value="${esc(
            aiAgentAutonomyTimeValue(autonomy.active_start_minute)
          )}" ${controlDisabled} required /></div>
          <div class="field"><label for="agent-autonomy-end">结束时间</label><input id="agent-autonomy-end" name="active_end_minute" type="time" value="${esc(
            aiAgentAutonomyTimeValue(autonomy.active_end_minute)
          )}" ${controlDisabled} required /><p class="field-help">开始与结束相同表示全天。</p></div>
          <div class="field"><label for="agent-autonomy-action-interval">动作间隔（秒）</label><input id="agent-autonomy-action-interval" name="minimum_action_interval_seconds" type="number" min="10" max="86400" step="1" value="${esc(
            autonomy.minimum_action_interval_seconds
          )}" ${controlDisabled} required /><p class="field-help">推荐至少 30 秒；10 秒只是技术下限，持续使用会显得机械。</p></div>
          <div class="field"><label for="agent-autonomy-discovery-interval">发现间隔（秒）</label><input id="agent-autonomy-discovery-interval" name="discovery_interval_seconds" type="number" min="10" max="86400" step="1" value="${esc(
            autonomy.discovery_interval_seconds
          )}" ${controlDisabled} required /><p class="field-help">默认每 10 秒重新浏览在线列表和寻找新候选，不表示每次都会发消息。</p></div>
        </div></fieldset>
        <button type="submit" class="btn primary full mt-sm" ${controlDisabled}>${
          autonomy.user_enabled ? "保存运行设置" : "开始运行"
        }</button>
        ${
          configurable
            ? ""
            : `<p class="field-help">当前账号尚未获得完整的 Agent 与账号动作授权。</p>`
        }
      </form>
    </div>
  </section>`;
}

function agentExecutionSectionHtml(execution) {
  if (!execution) return "";
  const selected = new Set(execution.selected_actions);
  const actionsHtml = execution.allowed_actions.length
    ? execution.allowed_actions
        .map(
          (action) =>
            `<label class="check-line"><input name="selected_actions" type="checkbox" value="${esc(action)}" ${
              selected.has(action) ? "checked" : ""
            } /><span>${esc(aiAgentExecutionActionLabel(action))}</span></label>`
        )
        .join("")
    : `<div class="notice"><strong>管理员尚未开放具体动作</strong><div>账号执行保持关闭，模型仍只能生成草稿。</div></div>`;
  const sendAllowed = execution.allowed_actions.includes("send_private_message");
  const enabledActions = execution.selected_actions.filter((action) => execution.allowed_actions.includes(action));
  const initialAction = enabledActions[0] || "";
  const initialSpec = AI_AGENT_EXECUTION_ACTIONS[initialAction] || null;
  const executionBaseReady = execution.user_enabled === true && enabledActions.length > 0;
  const directSendBaseReady =
    execution.user_enabled === true &&
    execution.auto_send_enabled === true &&
    selected.has("send_private_message");
  const executionReady = executionBaseReady && S.aiAgentModelReady;
  const directSendReady = directSendBaseReady && S.aiAgentModelReady;
  const actionOptions = enabledActions.length
    ? enabledActions
        .map((action) => `<option value="${esc(action)}">${esc(aiAgentExecutionActionLabel(action))}</option>`)
        .join("")
    : '<option value="">请先保存动作白名单</option>';
  return `<details class="agent-capability" id="agent-execution-section" ${
    execution.user_enabled ? "open" : ""
  }><summary class="agent-capability-summary"><span><strong>账号执行</strong><small>手动发送、发布文字动态或变更关注关系</small></span><span class="agent-capability-state">${
    execution.user_enabled ? "已开启" : "未开启"
  }</span></summary><div class="agent-capability-body">
    <div class="notice"><strong>本区域的每次实际执行都需要二次确认</strong><div>本区域开启后不会自动监听或接管账号，只处理你在本页发起、核对并再次确认的单次请求。自动社交需在上方单独配置和开启。</div></div>
    <div class="agent-action-grid mt-md">
      <form class="surface-card" data-form="agent-execution-settings"><div class="section-head"><div><h2>执行权限设置</h2><p>默认不选择任何动作，可随时关闭</p></div></div>
        <label class="check-line"><input name="user_enabled" type="checkbox" ${execution.user_enabled ? "checked" : ""} /><span>主动开启账号执行</span></label>
        <div class="field"><label>动作白名单</label><div class="stack">${actionsHtml}</div></div>
        ${
          sendAllowed
            ? `<label class="check-line"><input name="auto_send_enabled" type="checkbox" ${
                execution.auto_send_enabled ? "checked" : ""
              } /><span>允许模型生成的私信直接发送</span></label><p class="field-help">手动直发仍需二次确认；自动回复还必须在自动社交设置中单独开启。</p>`
            : ""
        }
        <button type="submit" class="btn primary full mt-sm">保存执行权限</button>
      </form>
      ${
        sendAllowed
          ? `<form class="surface-card" data-form="agent-reply-send-review" autocomplete="off"><div class="section-head"><div><h2>生成后直接发送</h2><p>最终文本不会先作为草稿返回，请仅在明确接受该风险时使用</p></div></div>
            <div class="field"><label for="agent-reply-send-peer">目标用户编号</label><input id="agent-reply-send-peer" name="peer_upstream_uid" maxlength="128" required /></div>
            <div class="field"><label for="agent-reply-send-objective">本次回复目标</label><textarea id="agent-reply-send-objective" name="objective" rows="4" maxlength="2000" required></textarea></div>
            <button type="submit" class="btn primary full" data-agent-ready-control data-agent-ready-base-disabled="${
              directSendBaseReady ? "false" : "true"
            }" ${directSendReady ? "" : "disabled"}>检查并进入二次确认</button>
          </form>`
          : ""
      }
      <form class="surface-card" data-form="agent-action-review" autocomplete="off"><div class="section-head"><div><h2>执行白名单动作</h2><p>可发送已审核文字、发布文字动态或变更关注关系</p></div></div>
        <div class="field"><label for="agent-execution-action">动作</label><select id="agent-execution-action" name="action" data-agent-ready-control data-agent-ready-base-disabled="${
          executionBaseReady ? "false" : "true"
        }" ${
          executionReady && enabledActions.length ? "" : "disabled"
        }>${actionOptions}</select></div>
        <div class="field" data-agent-execution-target-field ${initialSpec?.needsTarget ? "" : "hidden"}><label for="agent-execution-target">目标用户编号</label><input id="agent-execution-target" name="target_upstream_uid" maxlength="128" ${
          initialSpec?.needsTarget ? "required" : ""
        } /></div>
        <div class="field" data-agent-execution-content-field ${initialSpec?.needsContent ? "" : "hidden"}><label for="agent-execution-content">文字内容</label><textarea id="agent-execution-content" name="content" rows="5" maxlength="2000" ${
          initialSpec?.needsContent ? "required" : ""
        }></textarea></div>
        <button type="submit" class="btn primary full" data-agent-ready-control data-agent-ready-base-disabled="${
          executionBaseReady ? "false" : "true"
        }" ${executionReady && enabledActions.length ? "" : "disabled"}>检查并进入二次确认</button>
      </form>
    </div>
    <div id="agent-execution-confirmation" class="result-panel" aria-live="polite"></div>
  </div></details>`;
}

async function pageAgent(signal, { data: prefetchedData = null } = {}) {
  const data = prefetchedData || (await agentApi("/api/agent/status", { signal, timeout: 7000 }));
  setAiAgentAccess(true, data, { redirect: false });
  const connection = data.connection || null;
  const settings = data.settings || {};
  const ready = settings.ready === true;
  const autonomy = S.aiAgentAutonomyStatus;
  const connectionState = !connection
    ? { label: "尚未配置", tone: "neutral", detail: "填写模型服务地址、模型名称和 API Key" }
    : connection.enabled === false
      ? { label: "连接已停用", tone: "neutral", detail: "在其他连接设置中重新启用后才能调用" }
      : connection.last_test_status === "ok"
        ? { label: "连接可用", tone: "success", detail: connection.model || "模型连接已通过测试" }
        : connection.last_test_status === "failed"
          ? { label: "测试失败", tone: "danger", detail: "更新密钥或连接信息后重新测试" }
          : { label: "等待测试", tone: "warning", detail: connection.model || "保存后完成一次连接测试" };
  const runnerState = ready
    ? { label: "文字生成已就绪", tone: "success", detail: "可用于上下文回复和自然开场白" }
    : settings.user_enabled
      ? { label: "等待连接通过", tone: "warning", detail: "个人运行器已开启，但模型连接尚未就绪" }
      : { label: "个人运行器未开启", tone: "neutral", detail: "连接测试成功后再主动开启" };
  const connectionFailure = connection?.last_test_status === "failed"
    ? `<div class="notice error agent-inline-notice"><strong>最近一次连接测试失败</strong><div>请重新填写该模型服务签发的 API Key，并确认模型名称可用。留空会继续使用已保存的旧密钥。</div></div>`
    : "";
  const styleContent = data.style_profile
    ? `<details class="agent-inline-details agent-style-details"><summary>查看已分析的语言风格</summary><div class="agent-details-body">${agentStyleProfileHtml(
        data.style_profile
      )}</div></details>`
    : `<div class="agent-style-empty">尚未分析语言风格。该功能只读取本人已归档的历史文字消息。</div>`;
  const activeTab = normalizeAiAgentTab(S.aiAgentTab);
  S.aiAgentTab = activeTab;
  const autonomySection = agentAutonomySectionHtml(autonomy);
  return `<div class="agent-page">
    <section class="agent-overview">
      <div class="agent-overview-copy"><p class="eyebrow">社交 Agent</p><h2>自动探索新用户，持续维护真实对话</h2><p>授权后，Agent 会逐步浏览在线列表、匹配、关注、申请好友和聊天。每次实际操作都会进入消息、匹配、关系或任务记录。</p></div>
      <div class="agent-status-grid" aria-label="社交 Agent 状态">
        <div class="agent-status-item" data-agent-status="connection" data-tone="${connectionState.tone}"><span>模型连接</span><strong>${esc(
          connectionState.label
        )}</strong><small>${esc(connectionState.detail)}</small></div>
        <div class="agent-status-item" data-agent-status="runner" data-tone="${runnerState.tone}"><span>文字生成</span><strong>${esc(
          runnerState.label
        )}</strong><small>${esc(runnerState.detail)}</small></div>
      </div>
    </section>

    <div class="agent-menu-layout">
      <nav class="agent-menu" role="tablist" aria-label="Agent 功能菜单">${aiAgentTabsHtml(
        activeTab
      )}</nav>
      <div class="agent-menu-content">
        ${autonomySection}
        <section id="agent-tab-panel-model" class="agent-tab-panel agent-tools" data-agent-tab-panel="model" role="tabpanel" aria-labelledby="agent-menu-model" ${aiAgentPanelHidden(
          "model"
        )}>
          <div class="agent-panel-heading"><div><p class="eyebrow">模型与表达</p><h2>模型连接与语言风格</h2><p>这些设置通常只需配置一次，自动社交能力和运行节奏在单独菜单中管理。</p></div><span class="agent-capability-state">${
            ready ? "已就绪" : "需要设置"
          }</span></div>
          <div class="agent-tools-body">
    <section class="agent-settings-grid" aria-label="模型与表达设置">
        <form class="surface-card agent-card" data-form="agent-connection" autocomplete="off">
          <div class="section-head"><div><h2>模型连接</h2><p>${esc(
            agentConnectionStatusText(connection)
          )}；密钥加密保存且不会回显</p></div></div>
          ${connectionFailure}
          <div class="field"><label for="agent-base-url">服务地址</label><input id="agent-base-url" name="base_url" type="url" inputmode="url" maxlength="512" value="${esc(
            connection?.base_url || ""
          )}" placeholder="https://provider.example.com/v1" required /><p class="field-help">填写 OpenAI-compatible 服务的基础地址，通常以 /v1 结尾。</p></div>
          <div class="field"><label for="agent-model">模型名称</label><input id="agent-model" name="model" maxlength="160" value="${esc(
            connection?.model || ""
          )}" placeholder="填写服务商提供的准确模型名称" required /></div>
          <div class="field"><label for="agent-api-key">API Key</label><input id="agent-api-key" name="api_key" type="password" autocomplete="off" maxlength="8192" placeholder="${
            connection?.key_configured ? "留空表示保留已保存的密钥" : "首次配置必须填写"
          }" ${connection?.key_configured ? "" : "required"} /><p class="field-help">更换密钥时请重新填写；留空不会清除已有密钥。</p></div>
          <details class="agent-inline-details" ${connection?.enabled === false ? "open" : ""}><summary>其他连接设置</summary><div class="agent-details-body">
            <div class="field"><label for="agent-connection-label">连接名称</label><input id="agent-connection-label" name="label" maxlength="120" value="${esc(
              connection?.label || "默认连接"
            )}" required /></div>
            <label class="check-line"><input name="enabled" type="checkbox" ${
              connection?.enabled !== false ? "checked" : ""
            } /><span>启用此模型连接</span></label>
          </div></details>
          <div class="agent-form-actions"><button type="submit" class="btn primary" name="intent" value="save_test">保存并测试</button><button type="submit" class="btn secondary" name="intent" value="save">仅保存</button></div>
        </form>

        <div class="agent-settings-side">
          <form class="surface-card agent-card agent-runner-card" data-form="agent-settings">
            <div class="section-head"><div><h2>个人运行器</h2><p>连接测试通过后，主动开启才会调用模型</p></div></div>
            <label class="check-line agent-primary-toggle"><input name="user_enabled" type="checkbox" ${
              settings.user_enabled ? "checked" : ""
            } /><span>启用个人模型运行器</span></label>
            <label class="check-line"><input name="chat_suggestions_enabled" type="checkbox" ${
              settings.chat_suggestions_enabled ? "checked" : ""
            } /><span>在聊天界面显示聊天建议</span></label>
            <p class="field-help">默认关闭；开启后可在当前会话中生成、换写和采用建议，建议不会直接发送。自动回复由“能力与节奏”中的全局开关独立控制。</p>
            <details class="agent-inline-details"><summary>写作偏好与生成参数</summary><div class="agent-details-body">
              <div class="field"><label for="agent-custom-instructions">个人写作要求</label><textarea id="agent-custom-instructions" name="custom_instructions" rows="4" maxlength="4000" placeholder="例如表达自然直接，少用语气词，不连续使用哈哈；不要填写账号密码或其他密钥">${esc(
                settings.custom_instructions || ""
              )}</textarea></div>
              <div class="agent-parameter-grid">
                <div class="field"><label for="agent-temperature">随机度</label><input id="agent-temperature" name="temperature" type="number" min="0" max="2" step="0.1" value="${esc(
                  settings.temperature ?? 0.7
                )}" required /></div>
                <div class="field"><label for="agent-context-limit">上下文条数</label><input id="agent-context-limit" name="context_message_limit" type="number" min="1" max="100" step="1" value="${esc(
                  settings.context_message_limit ?? 30
                )}" required /></div>
                <div class="field"><label for="agent-output-tokens">最大输出长度</label><input id="agent-output-tokens" name="max_output_tokens" type="number" min="64" max="4096" step="1" value="${esc(
                  settings.max_output_tokens ?? 512
                )}" required /></div>
              </div>
            </div></details>
            <button type="submit" class="btn primary full">保存运行设置</button>
          </form>

          <section class="surface-card agent-card agent-style-card">
            <div class="agent-style-head"><div><h2>语言风格</h2><p>仅分析本人发出的历史文字，并过滤重复笑声、语气词和联系人专属称呼</p></div><button type="button" class="btn secondary small" data-action="agent-analyze-style" ${
              ready ? "" : "disabled"
            } data-agent-ready-control>${data.style_profile ? "重新分析" : "开始分析"}</button></div>${styleContent}
          </section>
        </div>
    </section>
          </div>
        </section>
      </div>
    </div>
  </div>`;
}

async function pageLab() {
  if (!S.labEnabled) return emptyState("协议台未启用", "当前环境没有开启调试功能");
  return `<section class="surface-card"><div class="section-head"><div><h2>协议调用台</h2><p>仅在后端明确开启调试功能时显示</p></div></div><form data-form="lab-call"><div class="field"><label for="lab-action">操作名</label><input id="lab-action" name="action" placeholder="输入协议操作名" required /></div><div class="field"><label for="lab-params">参数（JSON）</label><textarea class="ui-scrollbar" id="lab-params" name="params" rows="5">{}</textarea></div><div class="button-row"><button type="submit" class="btn primary" name="intent" value="call">调用</button><button type="submit" class="btn secondary" name="intent" value="redis">缓存调用</button><button type="button" class="btn secondary" data-action="lab-actions">列出操作</button></div></form><pre class="lab-code mt-md ui-scrollbar ui-scrollbar--dark" id="lab-output">等待调用…</pre></section>`;
}

const PAGE_RENDERERS = {
  nearby: pageNearby,
  msg: pageMessages,
  match: pageMatch,
  moments: pageMoments,
  me: pageMe,
  social: pageSocial,
  wallet: pageWallet,
  tasks: pageTasks,
  settings: pageSettings,
  agent: pageAgent,
  lab: pageLab,
};

function setPanel(id, html) {
  const panel = $(id);
  if (panel) panel.innerHTML = html;
}

function profileMomentsHtml(data, uid, displayName) {
  const posts = itemsOf(data);
  const nextPage = String(data?.next_page || "");
  return `<div class="profile-dialog-section-head"><div><h3>动态</h3><p>${esc(
    displayName || `用户 ${uid}`
  )}的公开动态</p></div></div>
    <div id="profile-moment-feed" class="moment-feed profile-moment-feed" aria-live="polite">${envelopeHtml(
      data,
      profileMomentCard,
      "还没有可见动态",
      "对方暂未发布动态，或当前没有你可以查看的内容"
    )}</div>
    ${
      posts.length && nextPage
        ? `<div class="moment-load-more"><button type="button" class="btn secondary" data-action="profile-moment-load-more" data-uid="${esc(
            uid
          )}" data-page="${esc(nextPage)}">加载更多</button></div>`
        : ""
    }`;
}

function requireProfileMomentsEnvelope(data, uid) {
  if (data?.feed_type !== "user" || String(data?.target_uid || "") !== String(uid || "")) {
    throw new Error("动态服务尚未更新，请重启 Web 服务后重试");
  }
  return data;
}

async function toggleProfileMoments(button) {
  const section = $("profile-moments");
  const uid = String(button.dataset.uid || "").trim();
  if (!section || !uid) return;
  if (section.dataset.loaded === "1" && !section.hidden) {
    section.hidden = true;
    button.textContent = "查看动态";
    button.setAttribute("aria-expanded", "false");
    return;
  }
  section.hidden = false;
  button.textContent = "收起动态";
  button.setAttribute("aria-expanded", "true");
  if (section.dataset.loaded === "1") {
    section.scrollIntoView({ behavior: "smooth", block: "nearest" });
    return;
  }
  section.innerHTML = loadingState("正在读取动态…");
  section.dataset.uid = uid;
  try {
    const params = new URLSearchParams({ uid, page: "1" });
    const { data } = await api(`/api/moments/posts?${params.toString()}`);
    if (!button.isConnected || section.dataset.uid !== uid) return;
    section.innerHTML = profileMomentsHtml(requireProfileMomentsEnvelope(data, uid), uid, button.dataset.name || "");
    section.dataset.loaded = "1";
    section.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) {
    if (!button.isConnected || section.dataset.uid !== uid) return;
    section.innerHTML = errorState(error?.message || "动态读取失败");
    button.textContent = "重新加载动态";
    throw error;
  }
}

async function loadMoreProfileMoments(button) {
  const uid = String(button.dataset.uid || "").trim();
  const page = String(button.dataset.page || "").trim();
  const section = $("profile-moments");
  const feed = $("profile-moment-feed");
  if (!uid || !/^\d+$/.test(page) || !section || !feed || section.dataset.uid !== uid) return;
  const params = new URLSearchParams({ uid, page });
  const { data } = requireApiSuccess(
    await api(`/api/moments/posts?${params.toString()}`),
    "更多动态暂时无法加载"
  );
  if (!button.isConnected || section.dataset.uid !== uid) return;
  requireProfileMomentsEnvelope(data, uid);
  const posts = itemsOf(data);
  if (!posts.length) {
    button.textContent = "没有更多动态";
    button.dataset.locked = "true";
    return;
  }
  feed.insertAdjacentHTML("beforeend", posts.map(profileMomentCard).join(""));
  button.dataset.page = String(data?.next_page || Number(page) + 1);
}

function closeProfileDialog() {
  S.profileSeq += 1;
  if (S.profileController) S.profileController.abort();
  S.profileController = null;
  const dialog = $("profile-dialog");
  if (!dialog) return;
  suspendMomentVideos(dialog, { cancelCompat: true });
  if (typeof dialog.close === "function" && dialog.open) dialog.close();
  dialog.classList.remove("is-open");
}

async function openProfile(uid, { chatOrigin = "" } = {}) {
  const target = String(uid || "").trim();
  if (!target) throw new Error("缺少用户 UID");
  const dialog = $("profile-dialog");
  const body = $("profile-dialog-body");
  if (!dialog || !body) return;
  if (S.profileController) S.profileController.abort();
  const controller = new AbortController();
  const seq = ++S.profileSeq;
  S.profileController = controller;
  body.innerHTML = loadingState("正在读取用户资料…");
  if (typeof dialog.showModal === "function") {
    if (!dialog.open) dialog.showModal();
  } else {
    dialog.classList.add("is-open");
  }
  const currentUid = String(S.user?.uid || S.user?.id || "");
  const tasks = [api(`/api/profile/user?uid=${encodeURIComponent(target)}`, { signal: controller.signal })];
  if (!canStartPrivateChat(target)) tasks.push(refreshMessagePolicy());
  if (target !== currentUid) {
    clearRelationshipCache("visitors");
    tasks.push(api("/api/social/visit", { method: "POST", body: JSON.stringify({ uid: target }), signal: controller.signal }));
  }
  const [profileResult] = await Promise.allSettled(tasks);
  if (controller.signal.aborted || seq !== S.profileSeq) return;
  S.profileController = null;
  const renderProfileRetryError = (reason) => {
    const message = localizedSystemText(reason, "用户资料暂时无法加载");
    body.innerHTML = `<div class="error-state"><div><strong>用户资料暂时没有加载成功</strong><span>${esc(
      message
    )}</span><button type="button" class="btn secondary small" data-action="retry-profile" data-uid="${esc(
      target
    )}"${chatOrigin ? ` data-chat-origin="${esc(chatOrigin)}"` : ""}>重新加载</button></div></div>`;
  };
  if (profileResult.status !== "fulfilled") {
    if (profileResult.reason instanceof AuthExpiredError || profileResult.reason?.name === "AbortError") return;
    renderProfileRetryError(profileResult.reason?.message || "资料读取失败");
    return;
  }
  let data;
  try {
    data = requireApiSuccess(profileResult.value, "用户资料暂时无法加载").data;
  } catch (error) {
    renderProfileRetryError(error?.message || "用户资料暂时无法加载");
    return;
  }
  const user = itemsOf(data)[0];
  if (!user) {
    const info = errorInfo(data, "未找到用户");
    body.innerHTML = emptyState(info.title, info.detail || "请稍后重试");
    return;
  }
  const name = user.nickname || user.name || `用户 ${target}`;
  const profileUid = String(user.id || user.uid || target);
  if (profileUid === target && rememberConversationProfile(profileUid, user)) {
    persistConversationProfiles();
    renderHydratedConversationProfiles();
    const rememberedName = String(
      S.conversationProfilesByUid.get(profileUid)?.nickname || ""
    ).trim();
    if (S.activePeer === profileUid && rememberedName) S.activePeerName = rememberedName;
  }
  const isSelf = profileUid === currentUid;
  const normalizedChatOrigin = String(chatOrigin || "").trim();
  const chatAllowed = !isSelf && canOpenPrivateChatEntry(profileUid, normalizedChatOrigin);
  const profileIsFriend = user.is_friend === true || String(user.is_friend || "") === "1";
  const profileFriendApplied =
    user.is_friend_apply === true || String(user.is_friend_apply || "") === "1";
  const chatAction =
    !isSelf
      ? `<button type="button" class="btn primary${chatAllowed ? "" : " hide"}" data-action="open-chat" data-uid="${esc(
          profileUid
        )}" data-name="${esc(name)}" data-avatar="${esc(user.avatar || user.portrait || "")}" data-avatar-fallback="${esc(
          user.avatar_fallback || user.avatarFallback || ""
        )}"${
          normalizedChatOrigin ? ` data-chat-origin="${esc(normalizedChatOrigin)}"` : ""
        } aria-disabled="${String(!chatAllowed)}"${chatAllowed ? "" : " hidden"}>聊天</button>`
      : "";
  const friendAction = isSelf
    ? ""
    : profileIsFriend
      ? '<button type="button" class="btn soft" disabled>已是好友</button>'
      : profileFriendApplied
        ? '<button type="button" class="btn soft" disabled>已申请</button>'
        : `<button type="button" class="btn soft" data-action="add-friend" data-uid="${esc(
            profileUid
          )}">申请好友</button>`;
  const details = [
    user.age && `${user.age} 岁`,
    user.sex || user.gender,
    user.property,
    user.city || user.region,
    user.distance,
  ].filter(Boolean);
  seedEntityPresence([user]);
  const resolvedPresence = peerPresence(profileUid, user);
  const onlineDisplay =
    resolvedPresence.status === "unknown" || resolvedPresence.status === "hidden"
      ? "暂未公开"
      : resolvedPresence.label;
  body.innerHTML = `<section class="profile-dialog-hero">${avatarHtml(
    user.avatar || user.portrait,
    user.avatar_fallback || user.avatarFallback
  )}<div><div class="profile-hero-title"><h2>${esc(
    name
  )}</h2>${presenceBadgeHtml(profileUid, user)}</div><p>UID ${esc(user.id || user.uid || target)}</p>${details.length ? `<span>${esc(details.join(" · "))}</span>` : ""}</div></section>
    <section class="profile-dialog-actions">${
      isSelf
        ? `<button type="button" class="btn primary" data-route="me">返回我的页面</button>`
        : `${chatAction}${friendAction}<button type="button" class="btn secondary" data-action="follow-user" data-uid="${esc(
            profileUid
          )}">关注</button>`
    }<button type="button" class="btn soft profile-moments-button" data-action="profile-moments-toggle" data-uid="${esc(
      profileUid
    )}" data-name="${esc(name)}" aria-controls="profile-moments" aria-expanded="false">查看动态</button></section>
    <section class="profile-dialog-section"><h3>个人介绍</h3><p>${esc(user.signature || "对方还没有填写个人介绍")}</p></section>
    <section class="profile-dialog-section"><h3>基本资料</h3>${keyValueView({
      uid: profileUid,
      age: user.age || "—",
      gender: user.sex || user.gender || "—",
      property: user.property || "—",
      city: user.city || user.region || "—",
      online: onlineDisplay,
    })}</section>
    <section class="profile-dialog-section profile-moments-section" id="profile-moments" data-uid="${esc(profileUid)}" hidden></section>`;
  void refreshVisiblePeerPresence();
}

function stopMatchStatusPolling() {
  clearTimeout(S.matchPollTimer);
  S.matchPollTimer = null;
  S.matchPollGeneration += 1;
  S.matchPollRequestId = "";
  S.matchPollExpiresAt = 0;
}

function rememberMatchPanelSnapshot() {
  clearViewCachePrefix("match:");
  const cacheKey = routeCacheKey("match");
  rememberPanelElementSnapshot(cacheKey, $("match-hub-panel"));
  rememberCurrentPageSnapshot(cacheKey);
}

function hydrateMatchStatusPolling() {
  const waiting = $("match-result")?.querySelector("[data-match-waiting]");
  if (!waiting) {
    stopMatchStatusPolling();
    return;
  }
  startMatchStatusPolling({
    status: "waiting",
    request_id: waiting.dataset.requestId,
    expires_at: waiting.dataset.expiresAt,
  });
}

function startMatchStatusPolling(queue) {
  const requestId = String(queue?.request_id || "").trim();
  if (!requestId) {
    stopMatchStatusPolling();
    return;
  }
  const parsedExpiry = Date.parse(String(queue?.expires_at || ""));
  const expiresAt = Number.isFinite(parsedExpiry) ? parsedExpiry : Date.now() + 2 * 60 * 1000;
  if (
    S.matchPollRequestId === requestId &&
    S.matchPollExpiresAt === expiresAt
  ) {
    return;
  }

  stopMatchStatusPolling();
  S.matchPollRequestId = requestId;
  S.matchPollExpiresAt = expiresAt;
  const pollGeneration = S.matchPollGeneration;
  const sessionGeneration = S.sessionGeneration;

  const isCurrent = () =>
    S.authenticated &&
    S.sessionGeneration === sessionGeneration &&
    S.matchPollGeneration === pollGeneration &&
    S.matchPollRequestId === requestId;

  const schedule = () => {
    if (!isCurrent()) return;
    const delay = document.hidden ? 5000 : MATCH_STATUS_POLL_INTERVAL_MS;
    S.matchPollTimer = setTimeout(() => void poll(), delay);
  };

  const finishWithoutMatch = () => {
    if (S.route === "match" && S.matchTab === "match") {
      S.matchResultRevision += 1;
      setPanel(
        "match-result",
        emptyState("本次匹配等待已结束", "暂时没有匹配到合适的人，可以重新发起匹配")
      );
    }
    stopMatchStatusPolling();
    rememberMatchPanelSnapshot();
  };

  const poll = async () => {
    S.matchPollTimer = null;
    if (!isCurrent()) return;
    if (S.route !== "match" || S.matchTab !== "match") {
      stopMatchStatusPolling();
      return;
    }
    if (Date.now() >= S.matchPollExpiresAt) {
      finishWithoutMatch();
      return;
    }
    try {
      const { data } = await api("/api/match/status", { timeout: 8000 });
      if (!isCurrent()) return;
      applyCapabilities(data?.capabilities);
      if (data?.user) applyUser(data.user);
      const latest = matchLatestResult(data);
      if (latest && String(latest.request_id || "").trim() === requestId) {
        const peer = latest.peer;
        rememberMatchMessagePeers({ ok: true, items: [peer], target: peer });
        syncPrivateMessageControls({ refreshChat: false });
        S.matchResultRevision += 1;
        setPanel("match-result", matchLatestResultHtml(latest));
        stopMatchStatusPolling();
        toast("匹配成功");
        await Promise.allSettled([refreshMatchStats(), loadMatchHistory(1)]);
        rememberMatchPanelSnapshot();
        return;
      }

      const waiting = matchWaitingQueue(data);
      if (waiting && String(waiting.request_id || "").trim() === requestId) {
        setPanel("match-result", matchWaitingHtml(waiting));
        schedule();
        return;
      }
      finishWithoutMatch();
    } catch (error) {
      if (!isCurrent() || error instanceof AuthExpiredError) return;
      if (Date.now() >= S.matchPollExpiresAt) {
        finishWithoutMatch();
        return;
      }
      schedule();
    }
  };

  schedule();
}

async function refreshMatchStats() {
  try {
    const { data } = await api("/api/match/status", { timeout: 8000 });
    const display = data.display || data.status?.display || {};
    setPanel(
      "match-stats",
      matchStatsHtml(display, data.user)
    );
  } catch {
    // The primary operation result is more important than a soft counter refresh.
  }
}

async function runMatch(path, body = {}) {
  const isBottle = path.includes("bottle");
  if (!isBottle) S.matchResultRevision += 1;
  setPanel("match-result", loadingState(isBottle ? "正在捡漂流瓶…" : "正在寻找合适的人…"));
  const { data } = await api(path, { method: "POST", body: JSON.stringify(body) });
  if (!isBottle) rememberMatchMessagePeers(data);
  const success = data.active_property && Array.isArray(data.filters?.properties) && data.filters.properties.length > 1
    ? `本次按属性 ${data.active_property} 匹配`
    : "请求已完成";
  const historyWarning = data.matched === true && data.history_saved === false
    ? String(data.history_warning || "匹配成功，但历史记录暂时没有保存")
    : "";
  if (historyWarning) toast(historyWarning, "error", 5200);
  else toastEnv(data, success);
  const renderer = isBottle
    ? bottleCard
    : matchResultUserCard;
  const waiting = !isBottle && data.matched !== true ? matchWaitingQueue(data) : null;
  setPanel(
    "match-result",
    waiting
      ? matchWaitingHtml(waiting, data.message)
      : `${historyWarning ? `<div class="notice warn match-history-warning"><strong>匹配结果已保留在当前页面</strong><div>${esc(
          historyWarning
        )}</div></div>` : ""}${envelopeHtml(
          data,
          renderer,
          isBottle ? "暂时没有捡到漂流瓶" : "暂时没有匹配结果",
          isBottle ? "稍后再来捡一个" : "稍后再试，或检查匹配次数"
        )}`
  );
  if (waiting) startMatchStatusPolling(waiting);
  else if (!isBottle) stopMatchStatusPolling();
  if (!isBottle) {
    await Promise.allSettled([refreshMatchStats(), loadMatchHistory(1)]);
  }
  rememberMatchPanelSnapshot();
}

function voiceMatchPeerId(peer = S.voiceMatchPeer) {
  return String(peer?.id || peer?.uid || peer?.userId || "").trim();
}

function voiceMatchPeerName(peer = S.voiceMatchPeer) {
  const id = voiceMatchPeerId(peer);
  return String(peer?.nickname || peer?.name || (id ? `用户 ${id}` : "对方"));
}

function rongCallSucceeded(resultOrCode) {
  const code = typeof resultOrCode === "object" ? resultOrCode?.code : resultOrCode;
  const expected = Number(window.RCCall?.RCCallErrorCode?.SUCCESS ?? RONG_CALL_SUCCESS);
  return Number(code) === expected;
}

function updateVoiceMatchPanel() {
  setPanel("voice-match-state", voiceMatchStateHtml());
  const button = root().querySelector('[data-action="voice-match-start"]');
  const hint = $("voice-match-start-hint");
  if (!button) return;
  const availability = voiceCallAvailability();
  const server = voiceMatchServerState();
  const free = Number(S.voiceMatchQuota.free);
  const cards = Number(S.voiceMatchQuota.cards);
  const quotaKnown = S.voiceMatchQuota.free != null && S.voiceMatchQuota.cards != null;
  const hasQuota = !quotaKnown || free > 0 || cards >= 3;
  const busy = server.active || server.stale || server.state === "matched" || Boolean(S.voiceMatchSession);
  button.disabled = !availability.available || !hasQuota || busy || S.voiceMatchPhase === "connecting" || !S.voiceMatchConnected;
  if (!hint) return;
  hint.textContent = !availability.available
    ? availability.reason
    : !hasQuota
      ? "当前没有免费次数，且匹配卡不足 3 张"
      : busy
        ? "请先处理当前语音匹配或通话"
        : !S.voiceMatchConnected
          ? S.voiceMatchPhase === "error" ? "语音服务连接失败，请稍后重试" : "正在连接语音服务"
          : availability.reason;
}

function formatVoiceCallDuration(startedAt = S.voiceMatchCallStartedAt) {
  if (!startedAt) return "00:00";
  const seconds = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
  const minutes = Math.floor(seconds / 60);
  const remain = seconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(remain).padStart(2, "0")}`;
}

function stopVoiceCallTimer() {
  clearInterval(S.voiceMatchTimer);
  S.voiceMatchTimer = null;
}

function startVoiceCallTimer() {
  if (!S.voiceMatchCallStartedAt) S.voiceMatchCallStartedAt = Date.now();
  stopVoiceCallTimer();
  const update = () => {
    const element = $("voice-call-duration");
    if (element) element.textContent = formatVoiceCallDuration();
  };
  update();
  S.voiceMatchTimer = setInterval(update, 1000);
}

function voiceCallDialogCopy() {
  const phase = S.voiceMatchPhase;
  const name = voiceMatchPeerName();
  if (phase === "incoming") return { title: "语音来电", status: `${name}正在呼叫你` };
  if (phase === "ringing") return { title: "正在呼叫", status: `${name}已收到呼叫` };
  if (phase === "calling") return { title: "正在呼叫", status: `正在等待${name}接听` };
  if (phase === "connected") return { title: "语音通话中", status: `正在与${name}通话` };
  if (phase === "ending") return { title: "正在结束通话", status: "请稍候" };
  if (phase === "ended") return { title: "语音通话已结束", status: "通话连接已关闭" };
  return { title: "语音通话", status: "等待通话状态" };
}

function syncVoiceCallDialog({ open = true } = {}) {
  const dialog = $("voice-call-dialog");
  if (!dialog) return;
  const copy = voiceCallDialogCopy();
  const title = $("voice-call-title");
  const status = $("voice-call-status");
  const peer = $("voice-call-peer");
  const duration = $("voice-call-duration");
  if (title) title.textContent = copy.title;
  if (status) status.textContent = copy.status;
  if (peer) peer.textContent = voiceMatchPeerName();
  if (duration) duration.textContent = formatVoiceCallDuration();
  const incoming = S.voiceMatchPhase === "incoming";
  const connected = S.voiceMatchPhase === "connected";
  const pending = ["calling", "ringing"].includes(S.voiceMatchPhase);
  const ending = ["ending", "ended"].includes(S.voiceMatchPhase);
  const accept = dialog.querySelector('[data-action="voice-call-accept"]');
  const reject = dialog.querySelector('[data-action="voice-call-reject"]');
  const mute = dialog.querySelector('[data-action="voice-call-mute"]');
  const hangup = dialog.querySelector('[data-action="voice-call-hangup"]');
  if (accept) accept.hidden = !incoming;
  if (reject) reject.hidden = !incoming;
  if (mute) {
    mute.hidden = !connected;
    mute.textContent = S.voiceMatchMuted ? "取消静音" : "静音";
    mute.setAttribute("aria-pressed", String(S.voiceMatchMuted));
  }
  if (hangup) {
    hangup.hidden = incoming || ending || (!connected && !pending);
    hangup.disabled = ending;
  }
  if (open && !dialog.open) {
    try {
      dialog.showModal();
    } catch {
      dialog.classList.add("is-open");
    }
  }
}

function closeVoiceCallDialog() {
  const dialog = $("voice-call-dialog");
  if (!dialog) return;
  try {
    if (dialog.open) dialog.close();
  } catch {
    // Fallback display class is cleared below.
  }
  dialog.classList.remove("is-open");
}

function playVoiceRemoteTrack(track) {
  try {
    if (!track || typeof track.isAudioTrack !== "function" || !track.isAudioTrack()) return;
    if (typeof track.isLocalTrack === "function" && track.isLocalTrack()) return;
    const result = track.play?.();
    if (result && typeof result.catch === "function") {
      result.catch(() => toast("浏览器阻止了语音播放，请点击通话窗口后重试", "error", 4200));
    }
  } catch {
    toast("远端语音暂时无法播放", "error", 4200);
  }
}

function setVoiceMatchConnectedPhase(session = S.voiceMatchSession) {
  if (session && S.voiceMatchSession && session !== S.voiceMatchSession) return;
  S.voiceMatchPhase = "connected";
  if (!S.voiceMatchCallStartedAt) S.voiceMatchCallStartedAt = Date.now();
  startVoiceCallTimer();
  syncVoiceCallDialog();
  updateVoiceMatchPanel();
}

function voiceSessionListener() {
  return {
    onRinging(sender, session) {
      if (session && S.voiceMatchSession && session !== S.voiceMatchSession) return;
      const userId = String(sender?.userId || "").trim();
      if (userId && !voiceMatchPeerId()) S.voiceMatchPeer = { id: userId };
      S.voiceMatchPhase = "ringing";
      syncVoiceCallDialog();
      updateVoiceMatchPanel();
    },
    onAccept(sender, session) {
      const userId = String(sender?.userId || "").trim();
      if (userId && !voiceMatchPeerId()) S.voiceMatchPeer = { id: userId };
      setVoiceMatchConnectedPhase(session);
    },
    onHungup(_sender, _reason, session) {
      void finalizeVoiceMatchSession(session, "对方已结束语音通话");
    },
    onTrackReady(track) {
      playVoiceRemoteTrack(track);
    },
    onMemberModify() {},
    onMediaModify() {},
    onAudioMuteChange() {},
    onVideoMuteChange() {},
    onTrackSubscribeFail() {
      toast("远端语音订阅失败，请稍后重试", "error", 4200);
    },
    onTrackPublishFail() {
      toast("本地语音发送失败，请检查麦克风权限", "error", 4200);
    },
    onConnected(session) {
      setVoiceMatchConnectedPhase(session);
    },
  };
}

function handleIncomingVoiceSession(session) {
  if (!session) return;
  if (S.voiceMatchSession && S.voiceMatchSession !== session) {
    try {
      void Promise.resolve(session.hungup?.());
    } catch {
      // Reject a second simultaneous session best-effort.
    }
    return;
  }
  const mediaType = Number(session.getMediaType?.() ?? 1);
  if (mediaType !== 1) {
    try {
      void Promise.resolve(session.hungup?.());
    } catch {
      // Only one-to-one audio is supported by this product surface.
    }
    return;
  }
  S.voiceMatchSession = session;
  const callerId = String(session.getCallerId?.() || session.getInviterId?.() || session.getTargetId?.() || "").trim();
  const remoteUsers = session.getRemoteUsers?.();
  const remoteUser = Array.isArray(remoteUsers)
    ? remoteUsers.find((item) => String(item?.userId || "") === callerId) || remoteUsers[0]
    : null;
  if (callerId) {
    S.voiceMatchPeer = {
      id: callerId,
      nickname: String(remoteUser?.name || "").trim(),
      avatar: String(remoteUser?.portraitUri || "").trim(),
    };
  }
  S.voiceMatchPhase = "incoming";
  S.voiceMatchMuted = false;
  S.voiceMatchCallStartedAt = 0;
  session.registerSessionListener?.(voiceSessionListener());
  syncVoiceCallDialog();
  updateVoiceMatchPanel();
}

async function ensureVoiceCallReady({ force = false } = {}) {
  if (!VOICE_MATCH_ENABLED) throw new Error("语音匹配已停用");
  const availability = voiceCallAvailability();
  if (!availability.available) throw new Error(availability.reason);
  if (!force && S.voiceMatchConnected && S.voiceMatchCaller) return true;
  if (S.voiceMatchConnecting) return S.voiceMatchConnecting;
  S.voiceMatchPhase = "connecting";
  updateVoiceMatchPanel();
  const generation = S.sessionGeneration;
  S.voiceMatchConnecting = (async () => {
    const { RongIMLib, RCRTC, RCCall } = await ensureVoiceMatchSdk();
    const { data } = await api("/api/match/voice/bootstrap", {
      method: "POST",
      body: "{}",
      timeout: 20000,
    });
    if (!isCurrentAuthenticatedSession(generation)) return false;
    if (!data?.ok) throw new Error(localizedSystemText(data?.error || data?.message, "语音服务身份获取失败"));
    const credentials = data.credentials || {};
    const appKey = String(credentials.appKey || "").trim();
    const userId = String(credentials.userId || "").trim();
    const token = String(credentials.token || "").trim();
    const nickname = String(credentials.nickname || "").trim();
    const portrait = mediaUrl(credentials.portrait || "");
    if (!appKey || !userId || !token || token === "123") throw new Error("语音服务身份无效，请重新登录后重试");

    if (force && S.voiceMatchInitialized) {
      try {
        await RongIMLib.disconnect?.();
        await RongIMLib.destroy?.();
      } catch {
        // Re-initialization below is still allowed to report the real error.
      }
      S.voiceMatchInitialized = false;
    }
    if (!S.voiceMatchInitialized) {
      RongIMLib.init({ appkey: appKey });
      const rtcClient = RongIMLib.installPlugin(RCRTC.installer, {});
      const caller = RongIMLib.installPlugin(RCCall.installer, {
        rtcClient,
        onSession: handleIncomingVoiceSession,
        onSessionClose(session) {
          void finalizeVoiceMatchSession(session, "语音通话已结束");
        },
        onOfflineRecord() {},
      });
      S.voiceMatchRtcClient = rtcClient;
      S.voiceMatchCaller = caller;
      S.voiceMatchInitialized = true;
    }
    S.voiceMatchCaller?.registerUserInfo?.({
      ...(nickname ? { name: nickname } : {}),
      ...(portrait ? { portraitUri: portrait } : {}),
    });
    const connected = await withTimeout(Promise.resolve(RongIMLib.connect(token)), 20000, "语音服务连接");
    if (!isCurrentAuthenticatedSession(generation)) return false;
    if (Number(connected?.code) !== 0) throw new Error(`语音服务连接失败（${connected?.code ?? "unknown"}）`);
    const connectedUserId = String(connected?.data?.userId || userId);
    if (connectedUserId !== userId) throw new Error("语音服务连接到了错误的用户身份");
    S.voiceMatchConnected = true;
    S.voiceMatchUserId = userId;
    S.voiceMatchPhase = S.voiceMatchSession ? S.voiceMatchPhase : "idle";
    updateVoiceMatchPanel();
    return true;
  })()
    .catch((error) => {
      S.voiceMatchConnected = false;
      S.voiceMatchPhase = "error";
      updateVoiceMatchPanel();
      throw error;
    })
    .finally(() => {
      S.voiceMatchConnecting = null;
    });
  return S.voiceMatchConnecting;
}

async function refreshVoiceMatchStats() {
  try {
    const { data } = await api("/api/match/status", { timeout: 8000 });
    const status = data.status || {};
    const display = data.display || status.display || {};
    const free = Number(status.voice_free);
    const cards = Number(status.match_card);
    S.voiceMatchQuota = {
      free: Number.isFinite(free) ? free : null,
      cards: Number.isFinite(cards) ? cards : null,
    };
    setPanel("voice-match-stats", voiceMatchStatsHtml(status, display));
    updateVoiceMatchPanel();
  } catch {
    // Voice state remains usable even when the soft quota refresh fails.
  }
}

async function hydrateVoiceMatchPanel() {
  if (!VOICE_MATCH_ENABLED) return;
  if (S.route !== "match" || S.matchTab !== "voice") return;
  updateVoiceMatchPanel();
  try {
    await ensureVoiceCallReady();
  } catch (error) {
    if (S.route === "match" && S.matchTab === "voice") {
      toast(error?.message || "语音服务连接失败", "error", 4200);
    }
  }
}

async function startRongVoiceCall(targetId, target = null) {
  const uid = String(targetId || "").trim();
  if (!uid) throw new Error("匹配结果缺少用户编号");
  await ensureVoiceCallReady();
  if (!S.voiceMatchCaller) throw new Error("语音通话组件尚未就绪");
  if (S.voiceMatchSession) throw new Error("当前已有进行中的语音通话");
  S.voiceMatchPeer = target && typeof target === "object" ? target : { id: uid };
  S.voiceMatchPhase = "calling";
  syncVoiceCallDialog();
  updateVoiceMatchPanel();
  const result = await S.voiceMatchCaller.call({
    targetId: uid,
    mediaType: window.RCCall?.RCCallMediaType?.AUDIO ?? 1,
    listener: voiceSessionListener(),
    constraints: {
      audio: {
        sampleRate: 48000,
      },
    },
  });
  if (!rongCallSucceeded(result)) {
    S.voiceMatchPhase = "error";
    closeVoiceCallDialog();
    updateVoiceMatchPanel();
    throw new Error(`无法发起语音通话（${result?.code ?? "unknown"}）`);
  }
  S.voiceMatchSession = result.session;
  if (S.voiceMatchPhase !== "connected") S.voiceMatchPhase = "calling";
  syncVoiceCallDialog();
  updateVoiceMatchPanel();
  return true;
}

async function startVoiceMatch() {
  await ensureVoiceCallReady();
  const server = voiceMatchServerState();
  if (server.active || server.stale || server.state === "matched") throw new Error("请先处理当前语音匹配状态");
  S.voiceMatchPhase = "matching";
  updateVoiceMatchPanel();
  const { data } = await api("/api/match/voice/start", {
    method: "POST",
    body: "{}",
    timeout: 30000,
  });
  if (!data?.ok) {
    S.voiceMatchServerState = voiceMatchServerState(data);
    S.voiceMatchPhase = "idle";
    updateVoiceMatchPanel();
    toastEnv(data, "语音匹配未开始");
    await refreshVoiceMatchStats();
    return;
  }
  rememberMatchMessagePeers(data);
  S.voiceMatchServerState = voiceMatchServerState(data);
  if (data.target) S.voiceMatchPeer = data.target;
  updateVoiceMatchPanel();
  await refreshVoiceMatchStats();
  if (data.outcome === "waiting") {
    toast("正在等待另一位用户加入");
    return;
  }
  if (data.outcome === "matched") {
    try {
      await startRongVoiceCall(voiceMatchPeerId(data.target), data.target);
    } catch (error) {
      toast(`${error?.message || "语音呼叫失败"}，可以使用“呼叫已匹配用户”重试`, "error", 5200);
      updateVoiceMatchPanel();
    }
  }
}

async function cancelVoiceMatch({ quiet = false, refresh = true } = {}) {
  if (S.voiceMatchSession) {
    try {
      await Promise.resolve(S.voiceMatchSession.hungup?.());
    } catch {
      // Queue cancellation below remains useful even if hangup was not confirmed.
    }
  }
  const { data } = await api("/api/match/voice/cancel", {
    method: "POST",
    body: "{}",
    timeout: 12000,
  });
  S.voiceMatchServerState = voiceMatchServerState(data?.remote_ok ? { state: "idle", active: false } : data);
  S.voiceMatchSession = null;
  if (data?.remote_ok) S.voiceMatchPeer = null;
  S.voiceMatchPhase = S.voiceMatchConnected ? "idle" : "error";
  S.voiceMatchMuted = false;
  S.voiceMatchCallStartedAt = 0;
  stopVoiceCallTimer();
  closeVoiceCallDialog();
  updateVoiceMatchPanel();
  if (!quiet) toastEnv(data, data?.remote_ok ? "已取消语音匹配" : "已结束当前等待");
  if (refresh) await refreshVoiceMatchStats();
}

const VOICE_MATCH_DISABLED_CLEANUP_RETRY_MS = 120000;

function cleanupDisabledVoiceMatchQueue() {
  if (VOICE_MATCH_ENABLED || !S.authenticated) return Promise.resolve(false);
  if (S.voiceMatchDisabledCleanupGeneration === S.sessionGeneration) return Promise.resolve(true);
  if (Date.now() < (S.voiceMatchDisabledCleanupRetryAfter || 0)) return Promise.resolve(false);
  if (S.voiceMatchDisabledCleanupPromise) return S.voiceMatchDisabledCleanupPromise;
  const generation = S.sessionGeneration;
  const request = api("/api/match/voice/cancel", {
    method: "POST",
    body: JSON.stringify({ force_remote: true }),
    timeout: 6000,
    authOptional: true,
  })
    .then(({ data, ok }) => {
      const cleaned = Boolean(ok && data?.ok !== false && data?.remote_ok !== false);
      if (generation === S.sessionGeneration && S.authenticated) {
        if (cleaned) {
          S.voiceMatchDisabledCleanupGeneration = generation;
          S.voiceMatchDisabledCleanupRetryAfter = 0;
          S.voiceMatchServerState = voiceMatchServerState({ state: "idle", active: false });
          S.voiceMatchPeer = null;
          S.voiceMatchPhase = "idle";
        } else {
          S.voiceMatchDisabledCleanupRetryAfter = Date.now() + VOICE_MATCH_DISABLED_CLEANUP_RETRY_MS;
        }
      }
      return cleaned;
    })
    .catch(() => {
      if (generation === S.sessionGeneration && S.authenticated) {
        S.voiceMatchDisabledCleanupRetryAfter = Date.now() + VOICE_MATCH_DISABLED_CLEANUP_RETRY_MS;
      }
      return false;
    })
    .finally(() => {
      if (S.voiceMatchDisabledCleanupPromise === request) {
        S.voiceMatchDisabledCleanupPromise = null;
      }
    });
  S.voiceMatchDisabledCleanupPromise = request;
  return request;
}

async function finishVoiceMatchServerState() {
  try {
    await api("/api/match/voice/finish", { method: "POST", body: "{}", timeout: 6000, authOptional: true });
  } catch {
    // Local media/session cleanup must not depend on this bookkeeping request.
  }
}

async function finalizeVoiceMatchSession(session, message = "语音通话已结束") {
  if (session && S.voiceMatchSession && session !== S.voiceMatchSession) return;
  if (S.voiceMatchFinalizing) return;
  S.voiceMatchFinalizing = true;
  S.voiceMatchPhase = "ended";
  stopVoiceCallTimer();
  syncVoiceCallDialog();
  await finishVoiceMatchServerState();
  S.voiceMatchServerState = voiceMatchServerState({ state: "idle", active: false });
  S.voiceMatchSession = null;
  S.voiceMatchPeer = null;
  S.voiceMatchMuted = false;
  S.voiceMatchCallStartedAt = 0;
  updateVoiceMatchPanel();
  toast(message);
  setTimeout(() => {
    closeVoiceCallDialog();
    S.voiceMatchPhase = S.voiceMatchConnected ? "idle" : "error";
    S.voiceMatchFinalizing = false;
    updateVoiceMatchPanel();
  }, 900);
}

async function acceptVoiceCall() {
  const session = S.voiceMatchSession;
  if (!session) throw new Error("当前没有可接听的语音来电");
  const result = await Promise.resolve(session.accept?.());
  if (!rongCallSucceeded(result)) throw new Error(`无法接听语音来电（${result?.code ?? "unknown"}）`);
  setVoiceMatchConnectedPhase(session);
}

async function hangupVoiceCall(message = "语音通话已结束") {
  const session = S.voiceMatchSession;
  if (!session) {
    await finalizeVoiceMatchSession(null, message);
    return;
  }
  S.voiceMatchPhase = "ending";
  syncVoiceCallDialog();
  const result = await Promise.resolve(session.hungup?.());
  if (result && !rongCallSucceeded(result)) {
    S.voiceMatchPhase = "connected";
    syncVoiceCallDialog();
    throw new Error(`暂时无法结束语音通话（${result?.code ?? "unknown"}）`);
  }
  await finalizeVoiceMatchSession(session, message);
}

async function toggleVoiceCallMute() {
  const session = S.voiceMatchSession;
  if (!session || S.voiceMatchPhase !== "connected") throw new Error("当前没有进行中的语音通话");
  const result = S.voiceMatchMuted
    ? await Promise.resolve(session.enableAudioTrack?.())
    : await Promise.resolve(session.disableAudioTrack?.());
  if (!rongCallSucceeded(result)) throw new Error(`静音设置失败（${result?.code ?? "unknown"}）`);
  S.voiceMatchMuted = !S.voiceMatchMuted;
  syncVoiceCallDialog();
}

async function cleanupVoiceMatch({ cancelQueue = false, disconnect = true } = {}) {
  stopVoiceCallTimer();
  if (cancelQueue && voiceMatchServerState().state !== "idle") {
    try {
      await cancelVoiceMatch({ quiet: true, refresh: false });
    } catch {
      // Continue with local logout cleanup.
    }
  } else if (S.voiceMatchSession) {
    try {
      await Promise.resolve(S.voiceMatchSession.hungup?.());
    } catch {
      // Best-effort local cleanup.
    }
  }
  if (disconnect && window.RongIMLib) {
    try {
      await withTimeout(Promise.resolve(window.RongIMLib.disconnect?.()), 3000, "语音服务退出");
      await withTimeout(Promise.resolve(window.RongIMLib.destroy?.()), 3000, "语音服务清理");
    } catch {
      // Logout must not be blocked by an SDK cleanup timeout.
    }
  }
  S.voiceMatchConnected = false;
  S.voiceMatchInitialized = false;
  S.voiceMatchUserId = "";
  S.voiceMatchRtcClient = null;
  S.voiceMatchCaller = null;
  S.voiceMatchSession = null;
  S.voiceMatchPeer = null;
  S.voiceMatchPhase = "idle";
  S.voiceMatchMuted = false;
  S.voiceMatchCallStartedAt = 0;
  S.voiceMatchFinalizing = false;
  S.voiceMatchServerState = voiceMatchServerState({ state: "idle", active: false });
  closeVoiceCallDialog();
  updateVoiceMatchPanel();
}

function formatTimLoginError(error, source = "") {
  const raw = String(error?.message || error || "实时消息登录失败");
  const lower = raw.toLowerCase();
  if (raw.includes("超时") || lower.includes("timeout") || raw.includes("WebSocket")) {
    void source;
    return "实时消息连接超时，请检查网络或代理设置后重试；历史会话仍可使用。";
  }
  if (/70001|70003|70009|usersig|user.?sig|签名|校验/i.test(raw)) {
    return "消息登录身份校验失败，请重新登录后重试。";
  }
  return "实时消息连接失败，请稍后重试；历史会话仍可使用。";
}

/** Browser-side WSS probe — login hangs when the proxy blocks TIM websockets. */
function probeTimWebsocket(timeoutMs = 5000) {
  const urls = ["wss://wss.im.qcloud.com/ws", "wss://wss.tim.qq.com/v4/ws"];
  return new Promise((resolve) => {
    let left = urls.length;
    let opened = false;
    const done = (ok, detail) => {
      if (opened && ok) return;
      if (ok) {
        opened = true;
        resolve({ ok: true, detail });
        return;
      }
      left -= 1;
      if (left <= 0 && !opened) resolve({ ok: false, detail: detail || "实时网络通道均无法连通" });
    };
    urls.forEach((url) => {
      let settled = false;
      let ws;
      const finish = (ok, detail) => {
        if (settled) return;
        settled = true;
        try {
          if (ws && ws.readyState <= 1) ws.close();
        } catch {
          /* ignore */
        }
        done(ok, detail);
      };
      try {
        ws = new WebSocket(url);
      } catch (error) {
        finish(false, `${url}: ${error?.message || error}`);
        return;
      }
      const timer = setTimeout(() => finish(false, `${url}: 超时`), timeoutMs);
      ws.onopen = () => {
        clearTimeout(timer);
        finish(true, url);
      };
      ws.onerror = () => {
        clearTimeout(timer);
        finish(false, `${url}: error`);
      };
      ws.onclose = () => {
        clearTimeout(timer);
        // close without open counts as failure for that url
        finish(false, `${url}: closed`);
      };
    });
  });
}

/** TIM 2.x opens its real transport from a blob: Web Worker. */
function probeTimWorker(timeoutMs = 2500) {
  return new Promise((resolve) => {
    if (typeof Worker !== "function" || typeof Blob !== "function" || !window.URL?.createObjectURL) {
      resolve({ ok: false, detail: "当前浏览器不支持后台消息组件" });
      return;
    }
    let worker = null;
    let objectUrl = "";
    let timer = null;
    let settled = false;
    const finish = (ok, detail) => {
      if (settled) return;
      settled = true;
      if (timer) clearTimeout(timer);
      try {
        worker?.terminate();
      } catch {
        /* ignore */
      }
      try {
        if (objectUrl) window.URL.revokeObjectURL(objectUrl);
      } catch {
        /* ignore */
      }
      resolve({ ok, detail });
    };
    try {
      objectUrl = window.URL.createObjectURL(
        new Blob(["self.onmessage=()=>self.postMessage('ok')"], {
          type: "application/javascript",
        })
      );
      worker = new Worker(objectUrl);
      worker.onmessage = () => finish(true, "后台消息组件可用");
      worker.onerror = (event) =>
        finish(false, localizedUiText(event?.message || "后台消息组件启动失败，可能被页面安全策略或安全软件拦截"));
      timer = setTimeout(() => finish(false, "后台消息组件无响应，可能被页面安全策略拦截"), timeoutMs);
      worker.postMessage("ping");
    } catch (error) {
      finish(false, error?.message || String(error));
    }
  });
}

async function fetchTimCredential(prefer) {
  const { data } = await api(`/api/im/tim?prefer=${encodeURIComponent(prefer)}`, { timeout: 12000 });
  if (!data.ok || !data.userSig || !data.userID || !data.SDKAppID) {
    const info = errorInfo(data, "消息登录凭证不可用");
    const detail = [info.title, info.detail].filter(Boolean).join(" · ") || "消息登录凭证不完整";
    const err = new Error(detail);
    err.credential = data;
    throw err;
  }
  return data;
}

/**
 * TIM Web SDK keeps ONE instance per SDKAppID (internal cache).
 * If login() is still pending when our timeout fires, the next create/login
 * reuses that stuck instance and will hang forever. Always destroy first,
 * and never chain server→local login without a full destroy settle.
 */
async function destroyTimInstance(chat, TIM) {
  if (!chat) return;
  try {
    if (typeof chat.logout === "function") {
      await withTimeout(Promise.resolve(chat.logout()), 2500, "消息服务退出");
    }
  } catch {
    /* ignore */
  }
  try {
    if (typeof chat.destroy === "function") {
      await withTimeout(Promise.resolve(chat.destroy()), 2500, "消息服务清理");
    }
  } catch {
    /* ignore */
  }
  // Give the singleton map a beat to drop SDKAppID before next create().
  await new Promise((r) => setTimeout(r, 200));
  void TIM;
}

function timEventRows(event) {
  const data = event?.data ?? event;
  if (Array.isArray(data)) return data;
  if (!data || typeof data !== "object") return [];
  for (const key of ["messageList", "messages", "receiptList", "readReceiptList", "items", "list"]) {
    if (Array.isArray(data[key])) return data[key];
  }
  return [data];
}

function applyPeerReadEvent(event, { conversationLevel = false } = {}) {
  const ids = new Set();
  const readThroughByPeer = new Map();
  const readAtByPeer = new Map();
  const readAtByID = new Map();
  const observedAt = Date.now();
  timEventRows(event).forEach((item) => {
    if (!item || typeof item !== "object") return;
    const id = String(item.ID || item.id || item.msg_uid || item.messageID || item.messageId || "");
    const explicitReadAt = timMessageReadTimestamp(item);
    if (id) {
      ids.add(id);
      readAtByID.set(id, explicitReadAt || observedAt);
    }
    const peer = timMessagePeer(item);
    if (!peer) return;
    // A per-message receipt can carry a peer but no conversation watermark.
    // It must never turn every outgoing message in that peer's chat to read.
    if (conversationLevel) {
      const rawTime = item.readTime ?? item.lastReadTime ?? item.timestamp ?? item.time;
      const numeric = Number(rawTime);
      const readThrough = Number.isFinite(numeric) && numeric > 0
        ? String(Math.trunc(numeric)).length === 10
          ? numeric * 1000
          : numeric
        : 0;
      if (readThrough) {
        readThroughByPeer.set(peer, Math.max(readThroughByPeer.get(peer) || 0, readThrough));
        readAtByPeer.set(peer, Math.max(readAtByPeer.get(peer) || 0, explicitReadAt || observedAt));
      }
    }
  });
  const changedEntries = [];
  S.imMessages = S.imMessages.map((entry) => {
    if (entry.type !== "mine") return entry;
    const idMatches = entry.id && ids.has(String(entry.id));
    const readThrough = readThroughByPeer.get(String(entry.peer || ""));
    const timeMatches = readThrough != null && Number(entry.timestamp || 0) <= readThrough;
    if (!idMatches && !timeMatches) return entry;
    const sentAt = messageTimestampMs(entry);
    const readAtCandidates = [
      Number(entry.readAt || 0),
      Number(readAtByID.get(String(entry.id || "")) || 0),
      Number(readAtByPeer.get(String(entry.peer || "")) || 0),
    ].filter(
      (value) =>
        Number.isFinite(value) &&
        value > 0 &&
        (!sentAt || value >= sentAt - 60_000) &&
        value <= observedAt + 5 * 60_000
    );
    const readAt = readAtCandidates.length ? Math.max(...readAtCandidates) : observedAt;
    if (entry.peerRead === true && Number(entry.readAt || 0) === readAt) return entry;
    const next = { ...entry, peerRead: true, readState: "read", readAt };
    changedEntries.push(next);
    return next;
  });
  if (changedEntries.length && !refreshChatMessageEntries(changedEntries)) refreshChatLog();
}

function mergeRevokedMessage(previous, revoked) {
  if (!shouldApplyCompatibilityRevocation(previous, revoked)) return previous;
  const authority = preferredCanonicalMessageAuthority(previous, revoked);
  return {
    ...previous,
    ...revoked,
    id: revoked.id || previous.id || "",
    msgKey: revoked.msgKey || previous.msgKey || "",
    sequence: revoked.sequence || previous.sequence || "",
    messageRandom: revoked.messageRandom || previous.messageRandom || "",
    type: previous.type || revoked.type,
    direction: timMessageDirection(previous) || timMessageDirection(revoked),
    peer: previous.peer || revoked.peer,
    kind: previous.kind || revoked.kind,
    objectName: previous.objectName || revoked.objectName || "",
    timestamp: previous.timestamp || revoked.timestamp,
    source: authority
      ? String(authority.source || (isTimAuthoritativeMessage(authority) ? "tim" : "web-local"))
      : String(revoked.source || previous.source || ""),
    provider: authority
      ? String(authority.provider || (isTimAuthoritativeMessage(authority) ? "" : "web-local"))
      : String(revoked.provider || previous.provider || ""),
    canonicalAuthority: Boolean(authority),
    rawMessage: revoked.rawMessage || previous.rawMessage || null,
    recalledText:
      previous.recalledText ||
      (previous.kind === "text" ? String(previous.text || "") : "") ||
      revoked.recalledText,
    text: "",
    media: {},
    flashId: "",
    revoked: mergedMessageRevoked(previous, revoked),
    preview: "[消息已撤回]",
  };
}

function queuePendingMessageRevocation(revoked) {
  const peer = String(revoked?.peer || "").trim();
  if (!peer) return false;
  const pending = [...(S.imPendingRevocations.get(peer) || [])];
  const index = pending.findIndex((entry) => messagesReferToSameMessage(entry, revoked));
  if (index >= 0) pending[index] = mergeRevokedMessage(pending[index], revoked);
  else pending.push(revoked);
  S.imPendingRevocations.set(peer, pending.slice(-MESSAGE_PENDING_REVOKE_LIMIT));
  return true;
}

function mergePendingMessageRevocations(peer, incoming) {
  const target = String(peer || "").trim();
  const pending = [...(S.imPendingRevocations.get(target) || [])];
  if (!pending.length) return Array.isArray(incoming) ? incoming : [];
  S.imPendingRevocations.delete(target);
  const merged = [...(Array.isArray(incoming) ? incoming : [])];
  pending.forEach((revoked) => {
    const incomingIndex = merged.findIndex((entry) => messagesReferToSameMessage(entry, revoked));
    if (incomingIndex >= 0) {
      const previous = merged[incomingIndex];
      if (!shouldApplyCompatibilityRevocation(previous, revoked)) return;
      releaseMessageLocalMedia(previous);
      merged[incomingIndex] = mergeRevokedMessage(previous, revoked);
      return;
    }
    const existingIndex = S.imMessages.findIndex(
      (entry) => String(entry.peer || "") === target && messagesReferToSameMessage(entry, revoked)
    );
    if (existingIndex >= 0) {
      const previous = S.imMessages[existingIndex];
      if (!shouldApplyCompatibilityRevocation(previous, revoked)) return;
      releaseMessageLocalMedia(previous);
      S.imMessages[existingIndex] = mergeRevokedMessage(previous, revoked);
      return;
    }
    merged.push(revoked);
  });
  return merged;
}

function deferReplayedMessageRevocation(entry) {
  const peer = String(entry?.peer || "").trim();
  if (!peer || !entry?.revoked || S.imMessageLoadedPeers.has(peer)) return false;
  const revoked = mergeRevokedMessage(entry, entry);
  queuePendingMessageRevocation(revoked);
  archiveMessageBestEffort(revoked);
  return true;
}

function applyMessageRevokedEvent(event, me = String(S.user?.uid || S.user?.id || "")) {
  const changedPeers = new Set();
  const changedEntries = [];
  timEventRows(event).forEach((message) => {
    if (!message || typeof message !== "object") return;
    const peer = timMessagePeer(message, me);
    const revoked = timMessageEntry(message, peer, me);
    revoked.recalledText = revoked.kind === "text" ? String(revoked.text || "") : "";
    revoked.revoked = true;
    revoked.text = "";
    revoked.media = {};
    revoked.flashId = "";
    revoked.preview = "[消息已撤回]";
    let archived = revoked;
    const index = S.imMessages.findIndex(
      (entry) =>
        String(entry.peer || "") === String(peer || "") &&
        messagesReferToSameMessage(entry, revoked)
    );
    if (index >= 0) {
      const previous = S.imMessages[index];
      if (!shouldApplyCompatibilityRevocation(previous, revoked)) return;
      releaseMessageLocalMedia(previous);
      archived = mergeRevokedMessage(previous, revoked);
      S.imMessages[index] = archived;
      changedEntries.push(archived);
      if (peer) changedPeers.add(String(peer));
    } else if (peer && !S.imMessageLoadedPeers.has(String(peer))) {
      // TIM can replay revoke events during login before this conversation's
      // messages arrive. Defer the orphan notice so it never becomes the only
      // visible chat content while the real history is still loading.
      queuePendingMessageRevocation(revoked);
    } else if (peer && (revoked.id || revoked.msgKey)) {
      S.imMessages.push(revoked);
      changedEntries.push(revoked);
      if (peer) changedPeers.add(String(peer));
    }
    archiveMessageBestEffort(archived);
  });
  if (!changedPeers.size) return;
  changedPeers.forEach((peer) => {
    updateConversationPreviewFromMessages(peer);
    invalidateChatAssistSuggestion(peer);
    scheduleChatAssistRefresh(peer, 250);
  });
  const activeEntries = changedEntries.filter(
    (entry) => String(entry.peer || "") === String(S.activePeer || "")
  );
  if (activeEntries.length && !refreshChatMessageEntries(activeEntries)) refreshChatLog();
  refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
}

function attachTimHandlers(chat, TIM, credential) {
  S.imHandler = (event) => {
    (event.data || []).forEach((message) => {
      const peer = timMessagePeer(message, String(credential.userID));
      if (!peer) return;
      const active = isVisibleActiveConversation(peer);
      const current = S.conversations.find((item) => conversationPeer(item) === peer);
      const entry = timMessageEntry(message, peer, String(credential.userID));
      if (deferReplayedMessageRevocation(entry)) return;
      const preview = messagePreview(entry);
      const sender =
        entry.type !== "mine"
          ? incomingMessageSenderInfo(message, current, peer)
          : { name: "", authoritative: false };
      const conversation = updateConversationActivity(peer, {
        name: sender.name,
        replaceName: sender.authoritative,
        lastMessage: preview,
        // Tencent Cloud Chat updates unreadCount through
        // CONVERSATION_LIST_UPDATED for the same message. Incrementing here
        // races that authoritative event and turns one unread message into two.
        unreadCount: entry.type !== "mine" && active ? 0 : undefined,
      });
      if (active && sender.authoritative) S.activePeerName = sender.name;
      addImMessage(entry.text, entry.type, peer, entry);
      archiveMessageBestEffort(entry, entry.type === "mine" ? "outgoing" : "incoming");
      invalidateChatAssistSuggestion(peer);
      scheduleChatAssistRefresh(peer, 800);
      if (["image", "audio", "video", "file", "face"].includes(entry.kind)) schedulePeerMediaReconcile(peer);
      if (active && entry.type !== "mine") {
        markConversationRead(peer);
      } else if (peer && entry.type !== "mine") {
        if (S.conversationAuthorityProvider !== "jd-chat") {
          if (typeof forgetConversationReadThrough === "function") {
            forgetConversationReadThrough(peer);
          } else {
            S.readConversationPeers.delete(peer);
          }
        }
        const displayName = conversationDisplayName(applyCachedConversationProfile(conversation));
        const notificationName = sender.name || (conversationNameIsPlaceholder(displayName, peer) ? "对方" : displayName);
        if (!notifyIncomingMessage({ peer, name: notificationName, preview, timestamp: messageTimestampMs(entry) })) {
          toast(`收到 ${notificationName} 的新消息`);
        }
      }
      refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
    });
  };
  if (TIM.EVENT?.MESSAGE_RECEIVED) chat.on(TIM.EVENT.MESSAGE_RECEIVED, S.imHandler);

  if (TIM.EVENT?.MESSAGE_MODIFIED) {
    S.imModifiedHandler = (event) => {
      (event.data || []).forEach((message) => {
        const peer = timMessagePeer(message, String(credential.userID));
        if (!peer) return;
        const entry = timMessageEntry(message, peer, String(credential.userID));
        if (deferReplayedMessageRevocation(entry)) return;
        mergePeerMessages(peer, [entry]);
        archiveMessageBestEffort(entry, entry.type === "mine" ? "outgoing" : "incoming");
        invalidateChatAssistSuggestion(peer);
        scheduleChatAssistRefresh(peer, 250);
        if (entry.revoked) updateConversationPreviewFromMessages(peer);
        else updateConversationActivity(peer, { lastMessage: messagePreview(entry) });
        if (peer === String(S.activePeer)) {
          const merged =
            findChatMessageByIdentity(
              entry.id,
              entry.messageRandom || timMessageRandom(entry),
              entry.sequence || timMessageSequence(entry),
              peer
            ) || entry;
          refreshChatMessageEntry(merged);
        }
      });
      refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
    };
    chat.on(TIM.EVENT.MESSAGE_MODIFIED, S.imModifiedHandler);
  }

  if (TIM.EVENT?.MESSAGE_REVOKED) {
    S.imRevokedHandler = (event) => applyMessageRevokedEvent(event, String(credential.userID));
    chat.on(TIM.EVENT.MESSAGE_REVOKED, S.imRevokedHandler);
  }

  S.imReadHandler = (event) => applyPeerReadEvent(event, { conversationLevel: true });
  if (TIM.EVENT?.MESSAGE_READ_BY_PEER) chat.on(TIM.EVENT.MESSAGE_READ_BY_PEER, S.imReadHandler);
  if (TIM.EVENT?.MESSAGE_READ_RECEIPT_RECEIVED) {
    S.imReceiptHandler = (event) => applyPeerReadEvent(event);
    chat.on(TIM.EVENT.MESSAGE_READ_RECEIPT_RECEIVED, S.imReceiptHandler);
  }

  S.imPresenceHandler = handlePeerPresenceEvent;
  if (TIM.EVENT?.USER_STATUS_UPDATED) chat.on(TIM.EVENT.USER_STATUS_UPDATED, S.imPresenceHandler);

  const markRealtimeDisconnected = (message, reconnectDelay = 5000) => {
    if (S.chat !== chat || !S.authenticated) return;
    S.imConnected = false;
    S.imLastError = message;
    S.imNextReconnectAt = Date.now() + reconnectDelay;
    S.messageLastPeerSyncAt = 0;
    updateImConnectionStatus();
    if (S.route === "msg" && S.activePeer) void loadConversationMessages(S.activePeer, { force: true });
  };

  if (TIM.EVENT?.NET_STATE_CHANGE) {
    S.imNetworkHandler = (event) => {
      const raw = event?.data?.state ?? event?.data?.status ?? event?.data?.networkType ?? event?.data ?? "";
      const state = String(raw).trim().toLowerCase();
      if (state.includes("disconnect")) {
        markRealtimeDisconnected("实时连接已断开，正在恢复；消息将继续定时同步");
      } else if (state.includes("connect") && !state.includes("connecting")) {
        if (S.chat !== chat) return;
        S.imConnected = true;
        S.imMode = "sdk";
        S.imLastError = "";
        S.imNextReconnectAt = 0;
        updateImConnectionStatus();
        void runMessageSyncCycle({ force: true });
      }
    };
    chat.on(TIM.EVENT.NET_STATE_CHANGE, S.imNetworkHandler);
  }

  if (TIM.EVENT?.SDK_NOT_READY) {
    S.imNotReadyHandler = () => markRealtimeDisconnected("实时消息暂不可用，正在重新连接");
    chat.on(TIM.EVENT.SDK_NOT_READY, S.imNotReadyHandler);
  }

  if (TIM.EVENT?.KICKED_OUT) {
    S.imKickedHandler = () => {
      markRealtimeDisconnected("实时连接已退出，正在重新登录", 1500);
      toast("实时消息连接已退出，正在重新登录", "error", 4200);
    };
    chat.on(TIM.EVENT.KICKED_OUT, S.imKickedHandler);
  }

  if (TIM.EVENT?.CONVERSATION_LIST_UPDATED) {
    S.imConversationHandler = (event) => {
      const updated = (event.data || [])
        .map(normalizeTimConversation)
        .filter((item) => item.peer_id && isC2CConversation(item))
        .filter(conversationInSelectedRange);
      S.conversations = mergeConversationSources(S.conversations, updated);
      recalculateUnreadTotal();
      refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
      void hydrateConversationProfiles();
    };
    try {
      chat.on(TIM.EVENT.CONVERSATION_LIST_UPDATED, S.imConversationHandler);
    } catch {
      /* ignore */
    }
  }
}

function isCurrentAuthenticatedSession(generation) {
  return Boolean(S.authenticated && Number(generation) === Number(S.sessionGeneration));
}

async function connectTIM(
  credential,
  sessionGeneration = S.sessionGeneration,
  connectionIsCurrent = null
) {
  const connectionCurrent = () =>
    isCurrentAuthenticatedSession(sessionGeneration) &&
    (!connectionIsCurrent || connectionIsCurrent());
  if (!connectionCurrent()) return false;
  const TIM = resolveTimApi();
  if (!TIM) {
    const msg = "实时消息组件未加载，请刷新页面后重试。";
    addImMessage(msg, "system");
    S.imLastError = msg;
    return false;
  }
  if (!credential?.userID || !credential?.userSig || !credential?.SDKAppID) {
    const msg = "消息登录凭证不完整，无法连接消息服务。";
    addImMessage(msg, "system");
    S.imLastError = msg;
    return false;
  }

  // Always tear down previous singleton before a new login attempt.
  await cleanupIM();
  if (!connectionCurrent()) return false;
  await destroyTimInstance(S.chat, TIM);
  if (!connectionCurrent()) return false;

  const sdkAppId = Number(credential.SDKAppID) || credential.SDKAppID;
  let chat;
  try {
    chat = TIM.create({ SDKAppID: sdkAppId });
  } catch (error) {
    console.info("[TIM]", String(error?.message || error));
    const msg = "实时消息组件初始化失败，请刷新页面后重试。";
    addImMessage(msg, "system");
    S.imLastError = msg;
    return false;
  }
  if (!chat) {
    const msg = "实时消息组件初始化失败，请重新登录后重试。";
    addImMessage(msg, "system");
    S.imLastError = msg;
    return false;
  }
  if (!connectionCurrent()) {
    await destroyTimInstance(chat, TIM);
    return false;
  }
  // Hold reference early so cleanupIM can destroy even if login times out.
  S.chat = chat;
  if (typeof chat.registerPlugin === "function" && window.TIMUploadPlugin) {
    try {
      chat.registerPlugin({ "tim-upload-plugin": window.TIMUploadPlugin });
    } catch (error) {
      addImMessage(`TIM 媒体上传插件注册失败：${error?.message || error}`, "system");
    }
  }
  if (typeof chat.setLogLevel === "function") chat.setLogLevel(1);

  let sdkErrorText = "";
  let readyPollTimer = null;
  let resolveSdkReady = null;
  const sdkReadySignal = new Promise((resolve) => {
    resolveSdkReady = resolve;
  });
  const stopReadyPoll = () => {
    if (readyPollTimer != null) {
      clearInterval(readyPollTimer);
      readyPollTimer = null;
    }
  };
  const markSdkReady = (via) => {
    if (!resolveSdkReady) return;
    const resolve = resolveSdkReady;
    resolveSdkReady = null;
    stopReadyPoll();
    resolve({ via });
  };
  const onSdkError = (event) => {
    try {
      const d = event?.data;
      const code = d?.code ?? d?.errorCode;
      const message = d?.message || d?.errorInfo || d?.msg || "";
      sdkErrorText = [code != null ? `code=${code}` : "", message].filter(Boolean).join(" ");
      if (sdkErrorText) addImMessage(`TIM SDK 事件：${sdkErrorText}`, "system");
    } catch {
      /* ignore */
    }
  };
  const onReady = () => {
    markSdkReady("sdk_ready");
  };
  if (TIM.EVENT?.ERROR && typeof chat.on === "function") chat.on(TIM.EVENT.ERROR, onSdkError);
  if (TIM.EVENT?.SDK_READY && typeof chat.on === "function") chat.on(TIM.EVENT.SDK_READY, onReady);

  attachTimHandlers(chat, TIM, credential);

  // Race: login promise vs SDK_READY vs hard timeout.
  // Some environments never settle login() even after the socket is up.
  const loginPromise = Promise.resolve(
    chat.login({
      userID: String(credential.userID),
      userSig: String(credential.userSig),
    })
  ).then((loginResult) => {
    const code = loginResult?.code ?? loginResult?.data?.code;
    if (code != null && Number(code) !== 0) {
      const message =
        loginResult?.message ||
        loginResult?.data?.message ||
        `实时消息登录失败（状态码 ${code}）`;
      throw new Error(message);
    }
    return { via: "login", loginResult };
  });

  // Poll is only a compatibility fallback. The resolver is initialized before
  // listeners are attached, so no Promise can reference itself during creation.
  const checkSdkReady = () => {
    try {
      if (typeof chat.isReady === "function" && chat.isReady()) markSdkReady("isReady");
    } catch {
      /* ignore */
    }
  };
  readyPollTimer = setInterval(checkSdkReady, 200);
  checkSdkReady();

  let raceTimer = null;
  const timeoutPromise = new Promise((_, reject) => {
    raceTimer = setTimeout(() => {
      reject(new Error("实时消息登录超时（15 秒）"));
    }, 15000);
  });

  try {
    const result = await Promise.race([loginPromise, sdkReadySignal, timeoutPromise]);
    if (raceTimer) clearTimeout(raceTimer);
    stopReadyPoll();

    if (!connectionCurrent()) {
      await destroyTimInstance(chat, TIM);
      if (S.chat === chat) S.chat = null;
      return false;
    }

    S.imConnected = true;
    S.imMode = "sdk";
    S.imLastError = "";
    S.messageLastPeerSyncAt = 0;
    addImMessage(
      `消息服务已连接（via=${result?.via || "ok"} uid=${credential.userID} sig=${credential.source || "?"}）。`,
      "system"
    );
    void hydrateConversationProfiles();

    // Background conversation sync — never block connected UI.
    void (async () => {
      if (!S.showAllConversations) return;
      if (typeof chat.getConversationList !== "function") return;
      try {
        const listResult = await withTimeout(chat.getConversationList(), 8000, "拉取会话列表");
        const list = listResult?.data?.conversationList || listResult?.conversationList || [];
        if (Array.isArray(list) && list.length) {
          const updated = list
            .map(normalizeTimConversation)
            .filter((item) => item.peer_id && isC2CConversation(item));
          S.conversations = mergeConversationSources(S.conversations, updated);
          recalculateUnreadTotal();
          refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
          void hydrateConversationProfiles();
        }
      } catch {
        /* HTTP history remains available */
      }
    })();
    void refreshVisiblePeerPresence({ force: true });
    return true;
  } catch (error) {
    if (raceTimer) clearTimeout(raceTimer);
    stopReadyPoll();
    if (!connectionCurrent()) {
      await destroyTimInstance(chat, TIM);
      if (S.chat === chat) S.chat = null;
      return false;
    }
    let msg = formatTimLoginError(error, credential.source || "");
    if (sdkErrorText) console.info("[TIM]", sdkErrorText);
    if (String(error?.message || "").includes("超时") && !sdkErrorText) {
      msg +=
        " · 若确认未开系统代理仍超时，请看是否有浏览器扩展/安全软件拦截；" +
        "也可在无痕窗口重试。历史会话仍可用。";
    }
    addImMessage(msg, "system");
    S.imLastError = msg;
    S.imConnected = false;
    try {
      if (TIM.EVENT?.ERROR && typeof chat.off === "function") chat.off(TIM.EVENT.ERROR, onSdkError);
    } catch {
      /* ignore */
    }
    await destroyTimInstance(chat, TIM);
    S.chat = null;
    return false;
  }
}

async function diagnoseTimConnectionFailure() {
  const [workerResult, websocketResult] = await Promise.allSettled([
    probeTimWorker(),
    probeTimWebsocket(5000),
  ]);
  const worker = workerResult.status === "fulfilled" ? workerResult.value : null;
  const websocket = websocketResult.status === "fulfilled" ? websocketResult.value : null;
  addImMessage(
    worker?.ok
      ? `后台消息组件诊断正常：${worker.detail}`
      : `后台消息组件诊断失败：${localizedUiText(worker?.detail || workerResult.reason?.message || "未知原因")}`,
    "system"
  );
  addImMessage(
    websocket?.ok
      ? `实时网络通道诊断正常：${websocket.detail}`
      : `实时网络通道诊断失败：${localizedUiText(websocket?.detail || websocketResult.reason?.message || "未知原因")}`,
    "system"
  );
}

/** Fetch BFF UserSig and login TIM (idempotent when already connected). */
async function ensureTimConnected({ force = false, background = false } = {}) {
  const sessionGeneration = S.sessionGeneration;
  const policyGeneration = S.messagePolicyGeneration;
  const basePolicyIsCurrent = () =>
    isCurrentAuthenticatedSession(sessionGeneration) &&
    S.messagePolicyReady &&
    S.messagePolicyGeneration === policyGeneration;
  if (!basePolicyIsCurrent()) return false;
  while (S.messagePolicyCleanupPromise) {
    const cleanup = S.messagePolicyCleanupPromise;
    await Promise.resolve(cleanup).catch(() => {});
    if (!basePolicyIsCurrent()) return false;
  }
  const cleanupGeneration = S.messagePolicyCleanupGeneration;
  const policyIsCurrent = () =>
    basePolicyIsCurrent() &&
    S.messagePolicyCleanupGeneration === cleanupGeneration &&
    !S.messagePolicyCleanupPromise;
  if (!policyIsCurrent()) return false;
  if (S.imConnected && S.chat && !force) return true;
  if (S._imConnecting && S.imConnectingGeneration === sessionGeneration) return S._imConnecting;
  if (S._imConnecting && S.imConnectingGeneration !== sessionGeneration) S._imConnecting = null;
  const notifyConnection = (...args) => {
    if (!background) toast(...args);
  };
  setImConnectingUi(true);
  S.imConnectingGeneration = sessionGeneration;
  S._imConnecting = (async () => {
    try {
      if (!S.directImCredentialsEnabled) {
        try {
          setImConnectingUi(true, "正在启用受控消息通道…");
          const { data: health } = await api("/api/im/rest/health", { timeout: 12000 });
          if (!policyIsCurrent()) return false;
          if (health && (health.ok === true || Number(health.error_code) === 0)) {
            S.imConnected = true;
            S.imMode = "rest";
            S.imLastError = "";
            S.messageLastPeerSyncAt = 0;
            addImMessage("已启用受控文本消息通道。匹配私信和已有会话可以继续使用。", "system");
            return true;
          }
          S.imLastError = "受控消息通道暂时不可用；历史会话仍可查看。";
          addImMessage(S.imLastError, "system");
          return false;
        } catch (error) {
          if (error instanceof AuthExpiredError) throw error;
          S.imLastError = error?.message || "受控消息通道连接失败";
          addImMessage(S.imLastError, "system");
          return false;
        }
      }
      try {
        await withTimeout(ensureTimSdkLoaded(), 10000, "加载实时消息组件");
      } catch (sdkErr) {
        const msg = localizedUiText(sdkErr?.message || "实时消息组件未加载");
        S.imLastError = msg;
        addImMessage(msg, "system");
        notifyConnection(msg, "error", 4200);
        return false;
      }
      if (!policyIsCurrent()) return false;

      const uploadPluginReady = withTimeout(
        ensureTimUploadPluginLoaded(),
        8000,
        "加载媒体上传组件"
      )
        .then(() => true)
        .catch((pluginError) => {
          // Text messaging connects first; media actions can retry the plugin later.
          addImMessage(`TIM 媒体上传插件暂不可用：${pluginError?.message || pluginError}`, "system");
          return false;
        });

      // Product mode only accepts the official server signature. Repeating the
      // same unavailable credential source delays every authenticated route.
      const order = ["server"];
      let lastErr = "";
      for (const prefer of order) {
        if (!policyIsCurrent()) return false;
        try {
          setImConnectingUi(true, "正在验证消息登录凭证…");
          addImMessage(`获取 TIM 凭证（${prefer}）…`, "system");
          const cred = await fetchTimCredential(prefer);
          if (!policyIsCurrent()) return false;
          addImMessage(
            `凭证就绪 source=${cred.source || prefer} uid=${cred.userID} sig_len=${cred.sig_len || String(cred.userSig).length}`,
            "system"
          );
          const ok = await connectTIM(
            cred,
            sessionGeneration,
            policyIsCurrent
          );
          if (!policyIsCurrent()) {
            await cleanupIM();
            return false;
          }
          if (ok) {
            void uploadPluginReady.then((ready) => {
              if (!ready || !S.chat || typeof S.chat.registerPlugin !== "function" || !window.TIMUploadPlugin) return;
              try {
                S.chat.registerPlugin({ "tim-upload-plugin": window.TIMUploadPlugin });
              } catch {
                // The SDK may already have registered the plugin during connectTIM.
              }
            });
            notifyConnection("消息通道已连接", "info", 3200);
            return true;
          }
          lastErr = S.imLastError || "消息登录失败";
          // Wait after failed attempt so destroy settles before next source.
          await new Promise((r) => setTimeout(r, 400));
        } catch (error) {
          if (error instanceof AuthExpiredError) throw error;
          if (!policyIsCurrent()) return false;
          lastErr = error?.message || String(error);
          addImMessage(`凭证 ${prefer} 失败：${lastErr}`, "system");
        }
      }

      // Connectivity probes are diagnostics only. Running them before login
      // delayed or blocked valid SDK sessions on production networks.
      void diagnoseTimConnectionFailure();

      // Degraded mode: keep HTTP conversation history usable without realtime TIM.
      // Enables send without browser TIM.login; receive still via history refresh.
      try {
        const { data: h } = await api("/api/im/rest/health", { timeout: 12000 });
        if (!policyIsCurrent()) return false;
        if (h && (h.ok === true || Number(h.error_code) === 0)) {
          S.imConnected = true;
          S.imMode = "rest";
          S.imLastError = "";
          S.messageLastPeerSyncAt = 0;
          // Keep the compatibility transport invisible to the user.  The
          // connection indicator remains a provider-neutral status.
          updateImConnectionStatus();
          return true;
        }
      } catch (restErr) {
        // Diagnostics are intentionally kept in the console only; showing a
        // fallback-channel notice confuses users about message delivery.
        console.debug("message service health check failed", restErr);
      }

      S.imLastError = localizedUiText(lastErr || "实时消息暂不可用");
      addImMessage(S.imLastError, "system");
      notifyConnection("实时消息暂不可用，历史会话仍可用", "error", 5200);
      return false;
    } catch (error) {
      if (error instanceof AuthExpiredError) throw error;
      const msg = error?.message || "消息服务连接失败";
      S.imLastError = msg;
      addImMessage(msg, "system");
      notifyConnection(msg, "error", 4200);
      return false;
    } finally {
      if (S.imConnectingGeneration === sessionGeneration) {
        S._imConnecting = null;
        S.imConnectingGeneration = -1;
        S.imNextReconnectAt = S.imConnected ? 0 : Date.now() + 30000;
        setImConnectingUi(false);
      }
    }
  })();
  return S._imConnecting;
}

async function cleanupIM() {
  resetJdLiveMessages();
  const chat = S.chat;
  const TIM = resolveTimApi();
  S.imAudioSourceRefreshes.clear();
  S.chat = null;
  S.imConnected = false;
  S.imMode = "";
  if (!chat) {
    S.imHandler = null;
    S.imConversationHandler = null;
    S.imReadHandler = null;
    S.imReceiptHandler = null;
    S.imPresenceHandler = null;
    S.imModifiedHandler = null;
    S.imRevokedHandler = null;
    S.imNetworkHandler = null;
    S.imNotReadyHandler = null;
    S.imKickedHandler = null;
    S.subscribedPresenceUids.clear();
    return;
  }
  try {
    if (TIM && S.imHandler && typeof chat.off === "function" && TIM.EVENT?.MESSAGE_RECEIVED) {
      chat.off(TIM.EVENT.MESSAGE_RECEIVED, S.imHandler);
    }
    if (TIM?.EVENT?.CONVERSATION_LIST_UPDATED && S.imConversationHandler && typeof chat.off === "function") {
      chat.off(TIM.EVENT.CONVERSATION_LIST_UPDATED, S.imConversationHandler);
    }
    if (TIM?.EVENT?.MESSAGE_READ_BY_PEER && S.imReadHandler && typeof chat.off === "function") {
      chat.off(TIM.EVENT.MESSAGE_READ_BY_PEER, S.imReadHandler);
    }
    if (TIM?.EVENT?.MESSAGE_READ_RECEIPT_RECEIVED && S.imReceiptHandler && typeof chat.off === "function") {
      chat.off(TIM.EVENT.MESSAGE_READ_RECEIPT_RECEIVED, S.imReceiptHandler);
    }
    if (TIM?.EVENT?.USER_STATUS_UPDATED && S.imPresenceHandler && typeof chat.off === "function") {
      chat.off(TIM.EVENT.USER_STATUS_UPDATED, S.imPresenceHandler);
    }
    if (TIM?.EVENT?.MESSAGE_MODIFIED && S.imModifiedHandler && typeof chat.off === "function") {
      chat.off(TIM.EVENT.MESSAGE_MODIFIED, S.imModifiedHandler);
    }
    if (TIM?.EVENT?.MESSAGE_REVOKED && S.imRevokedHandler && typeof chat.off === "function") {
      chat.off(TIM.EVENT.MESSAGE_REVOKED, S.imRevokedHandler);
    }
    if (TIM?.EVENT?.NET_STATE_CHANGE && S.imNetworkHandler && typeof chat.off === "function") {
      chat.off(TIM.EVENT.NET_STATE_CHANGE, S.imNetworkHandler);
    }
    if (TIM?.EVENT?.SDK_NOT_READY && S.imNotReadyHandler && typeof chat.off === "function") {
      chat.off(TIM.EVENT.SDK_NOT_READY, S.imNotReadyHandler);
    }
    if (TIM?.EVENT?.KICKED_OUT && S.imKickedHandler && typeof chat.off === "function") {
      chat.off(TIM.EVENT.KICKED_OUT, S.imKickedHandler);
    }
  } catch {
    // Best-effort cleanup.
  }
  S.imHandler = null;
  S.imConversationHandler = null;
  S.imReadHandler = null;
  S.imReceiptHandler = null;
  S.imPresenceHandler = null;
  S.imModifiedHandler = null;
  S.imRevokedHandler = null;
  S.imNetworkHandler = null;
  S.imNotReadyHandler = null;
  S.imKickedHandler = null;
  S.subscribedPresenceUids.clear();
  try {
    if (typeof chat.logout === "function") {
      await withTimeout(Promise.resolve(chat.logout()), 3000, "消息服务退出");
    }
  } catch {
    // Best-effort cleanup — never block UI on hung logout.
  }
  try {
    if (typeof chat.destroy === "function") {
      await withTimeout(Promise.resolve(chat.destroy()), 3000, "消息服务清理");
    }
  } catch {
    // Best-effort cleanup.
  }
}

function stopPresenceTimer() {
  clearInterval(S.presenceTimer);
  S.presenceTimer = null;
}

function updatePresence(active) {
  stopPresenceTimer();
  if (!S.authenticated) return;
  rememberVisiblePresenceTab(active);
  if (!active && hasOtherVisiblePresenceTab()) return;
  const post = (path, body = {}) =>
    api(path, {
      method: "POST",
      body: JSON.stringify(body),
      timeout: 3500,
      authOptional: true,
    }).catch(() => {});
  void post("/api/frontback", { frontorback: active ? "1" : "0" });
  if (!active) {
    if (S.serverHeartbeat) {
      void runCrossTabOperation(
        "presence-heartbeat-stop",
        () => post("/api/heartbeat/stop"),
        { leaseMs: 2500, retainLease: true }
      );
    }
    return;
  }
  if (S.serverHeartbeat) {
    void runCrossTabOperation(
      "presence-heartbeat-start",
      () => post("/api/heartbeat/start", { interval_sec: 55 }),
      { leaseMs: 2500, retainLease: true }
    );
    S.presenceTimer = setInterval(
      () => rememberVisiblePresenceTab(true),
      45000
    );
    return;
  }
  const once = () => {
    rememberVisiblePresenceTab(true);
    void runCrossTabOperation(
      "presence-heartbeat",
      () => post("/api/heartbeat/once"),
      { leaseMs: 5000, retainLease: true }
    );
  };
  once();
  S.presenceTimer = setInterval(once, 45000);
}

async function logout({ notifyServer = true } = {}) {
  try {
    if (VOICE_MATCH_ENABLED) await cleanupVoiceMatch({ cancelQueue: true, disconnect: true });
    else await cleanupDisabledVoiceMatchQueue();
    if (notifyServer) {
      await api("/api/auth/logout", { method: "POST", body: "{}", timeout: 7000, authOptional: true });
    }
  } catch (error) {
    if (notifyServer) {
      toast(`服务端退出未确认：${error.message || error}`, "error", 3600);
    }
  } finally {
    if (S.routeController) S.routeController.abort();
    S.routeController = null;
    if (S.profileController) S.profileController.abort();
    S.profileController = null;
    if (S.nearbyController) S.nearbyController.abort();
    S.nearbyController = null;
    S.authenticated = false;
    S.sessionGeneration += 1;
    stopMatchStatusPolling();
    setAiAgentAccess(false, null, { redirect: false });
    rememberVisiblePresenceTab(false);
    S.user = null;
    finishVoiceRecording(null, true);
    closeFlashViewer();
    closeChatMediaViewer();
    stopPresenceTimer();
    stopMessageSyncTimer();
    closeMessageSyncChannel();
    clearTimeout(S.authenticatedServicesTimer);
    S.authenticatedServicesTimer = null;
    S.authenticatedServicesPending = false;
    S.messagePolicyRefreshPromise = null;
    clearPeerMediaReconcile();
    clearMessageArchiveDeliveryState();
    persistPendingFlashAcknowledgements();
    clearFlashAckDeliveryState();
    await cleanupIM();
    await clearSensitiveBrowserStorage();
    revokeAllChatObjectUrls();
    S.routeSeq += 1;
    S.profileSeq += 1;
    S.route = "nearby";
    S.matchTab = "match";
    S.nearbyTab = "online";
    S.nearbyFilters = {
      online: { gender: "不限", property: "不限", age: "不限", city: "" },
      nearby: { gender: "不限", property: "不限", age: "不限", city: "" },
    };
    S.nearbyLoadSeq += 1;
    S.nearbyCustomCityEnabled = false;
    S.localPasswordChangeEnabled = false;
    S.momentsTab = "推荐";
    S.momentsSearch = "";
    S.momentsFeedSeq = 0;
    resetMomentViewTaskAssist();
    S.socialTab = "friends";
    S.visitorTab = "seen_me";
    clearAllViewCaches();
    S.meStats = null;
    S.meStatsAt = 0;
    resetJdLiveMessages();
    S.imMessages = [];
    S.imPendingRevocations.clear();
    S.imMessageLoadingPeers.clear();
    S.imMessageLoadingPromises.clear();
    S.imMessagePendingForcePeers.clear();
    S.imMessageLoadedPeers.clear();
    S.imMessageUnavailablePeers.clear();
    S.imArchiveLoadedPeers.clear();
    S.imArchiveLoadedAt?.clear?.();
    S.imMessageOlderLoadingPeers.clear();
    S.imMessageHistoryExhaustedPeers.clear();
    S.imMessageArchiveCursors.clear();
    S.imMessageRenderLimits.clear();
    resetMessageSearchState();
    S.imComposerPanel = "";
    setChatComposerDraft("");
    S.imComposerDrafts.clear();
    S.imComposerDraftRevisions.clear();
    S.imQuote = null;
    S.imQuoteDrafts.clear();
    S.imVoiceMode = false;
    S.imStickers = [];
    S.imStickerGroups = [];
    S.imStickerActiveGroup = "";
    S.imStickersLoading = false;
    S.imStickersLoaded = false;
    S.imRecordingState = null;
    S.imMediaRetryState.clear();
    S.imAudioSourceRefreshes.clear();
    S.imVoiceTranscriptLoading.clear();
    S.imConnecting = false;
    S._imConnecting = null;
    S.imConnectingGeneration = -1;
    S.imNextReconnectAt = 0;
    S.imLastError = "";
    S.presenceByUid.clear();
    S.presenceLoadingUids.clear();
    S.subscribedPresenceUids.clear();
    S.presenceWarningShown = false;
    S.conversations = [];
    S.conversationRefreshPromise = null;
    S.conversationLastRefreshAt = 0;
    S.conversationNextRefreshAt = 0;
    S.conversationArchivePromise = null;
    S.conversationArchiveLoadedAt = 0;
    S.conversationProfilesByUid.clear();
    S.conversationProfileFetchedAt.clear();
    S.conversationProfileLoadingUids.clear();
    resetConversationAvatarFailures();
    S.conversationPreviewFetchedAt.clear();
    S.conversationPreviewLoadingPeers.clear();
    S.conversationPreviewHydrationPromise = null;
    S.readConversationAccount = "";
    S.conversationAuthorityProvider = "";
    S.readConversationPeers.clear();
    S.conversationReadReportTimers.forEach((timer) => clearTimeout(timer));
    S.conversationReadReportTimers.clear();
    S.conversationReadReportVersions.clear();
    S.sdkMessageReadReceiptTimers.forEach((timer) => clearTimeout(timer));
    S.sdkMessageReadReceiptTimers.clear();
    S.sdkMessageReadReceiptPending.clear();
    S.sdkMessageReadReceiptReported.clear();
    S.unreadTotal = 0;
    S.pendingChatScrollUnread.clear();
    dismissIncomingMessageNotice();
    updateDocumentUnreadTitle();
    S.messageLastPolicySyncAt = 0;
    S.messageLastSummarySyncAt = 0;
    S.messageLastPeerSyncAt = 0;
    S.messageLastPeerSyncPeer = "";
    S.activePeer = "";
    S.activePeerName = "";
    S.conversationListCollapsed = false;
    S.serverHeartbeat = false;
    disconnectMomentViewTracking();
    closeProfileDialog();
    scrubAuthenticatedDom();
    applyUser(null);
    showLogin(true, true);
    history.replaceState(null, "", "#/nearby");
  }
}

async function loadMomentComments(card, { force = false } = {}) {
  if (!card) return;
  const panel = card.querySelector("[data-comment-panel]");
  if (!panel) return;
  const toggleBtn = card.querySelector('[data-action="moment-toggle-comments"]');
  panel.classList.remove("hide");
  toggleBtn?.setAttribute("aria-expanded", "true");
  if (panel.dataset.loaded === "1" && !force) return;
  const seq = String(Number(panel.dataset.loadSeq || 0) + 1);
  panel.dataset.loadSeq = seq;
  panel.innerHTML = loadingState("正在读取评论…");
  const params = new URLSearchParams({
    postid: card.dataset.postId || "",
    author_id: card.dataset.authorId || "",
    hide_comment: card.dataset.hideComment || "0",
    page: "1",
  });
  try {
    const { data } = requireApiSuccess(
      await api(`/api/moments/comments?${params.toString()}`),
      "评论暂时无法加载"
    );
    if (!panel.isConnected || panel.dataset.loadSeq !== seq) return;
    panel.innerHTML = momentCommentsHtml(data, card, card.dataset.commentForbid === "1");
    panel.dataset.loaded = "1";
  } catch (error) {
    if (!panel.isConnected || panel.dataset.loadSeq !== seq) return;
    if (error instanceof AuthExpiredError || error?.name === "AbortError") return;
    delete panel.dataset.loaded;
    const detail = localizedSystemText(error?.message || String(error), "请稍后重试");
    panel.innerHTML = `<div class="error-state"><div><strong>评论暂时无法加载</strong><span>${esc(
      detail
    )}</span><button type="button" class="btn secondary small" data-action="moment-reload-comments">重新加载评论</button></div></div>`;
  }
}

function momentCardForButton(button) {
  return button.closest("[data-post-card]");
}

const INLINE_CONFIRM_TIMERS = new WeakMap();

function confirmInlineAction(button, confirmLabel) {
  if (!button) return false;
  if (button.dataset.confirmArmed === "1") {
    const prevTimer = INLINE_CONFIRM_TIMERS.get(button);
    if (prevTimer) clearTimeout(prevTimer);
    INLINE_CONFIRM_TIMERS.delete(button);
    delete button.dataset.confirmArmed;
    button.classList.remove("is-confirm-armed");
    if (button.dataset.originalLabel) {
      button.textContent = button.dataset.originalLabel;
      delete button.dataset.originalLabel;
    }
    return true;
  }
  button.dataset.originalLabel = button.textContent || "";
  button.dataset.confirmArmed = "1";
  button.classList.add("is-confirm-armed");
  button.textContent = confirmLabel;
  const timer = setTimeout(() => {
    INLINE_CONFIRM_TIMERS.delete(button);
    if (!button.isConnected) return;
    delete button.dataset.confirmArmed;
    button.classList.remove("is-confirm-armed");
    if (button.dataset.originalLabel) {
      button.textContent = button.dataset.originalLabel;
      delete button.dataset.originalLabel;
    }
  }, 3500);
  INLINE_CONFIRM_TIMERS.set(button, timer);
  return false;
}

function clearMomentReplyTarget(form) {
  if (!form) return;
  const setField = (name, val) => {
    const el = form.querySelector(`input[name="${name}"]`);
    if (el) el.value = val;
  };
  setField("main_id", "0");
  setField("main_owner", "0");
  setField("sub_id", "0");
  setField("sub_comment", "0");
  setField("parent_comment_id", "");
  const banner = form.querySelector("[data-reply-banner]");
  if (banner) banner.hidden = true;
  const label = form.querySelector("[data-reply-label]");
  if (label) label.textContent = "";
  const input = form.querySelector('input[name="text"]');
  if (input) input.placeholder = "友善评论，尊重彼此";
  form.closest("[data-comment-panel]")?.querySelectorAll(".moment-comment.is-reply-target").forEach((row) => {
    row.classList.remove("is-reply-target");
  });
}

function activateMomentReplyTarget(button) {
  const card = momentCardForButton(button);
  const panel = card?.querySelector("[data-comment-panel]");
  const form = panel?.querySelector('form[data-form="moment-comment"]');
  if (!form) return;
  const commentId = String(button.dataset.id || "").trim();
  const mainId = String(button.dataset.mainId || commentId || "0").trim() || "0";
  const mainOwner = String(button.dataset.mainOwner || button.dataset.authorId || "0").trim() || "0";
  const subId = String(button.dataset.subId || "0").trim() || "0";
  const authorName = String(button.dataset.authorName || "对方").trim();
  const excerpt = String(button.dataset.excerpt || "").trim();
  const setField = (name, val) => {
    const el = form.querySelector(`input[name="${name}"]`);
    if (el) el.value = val;
  };
  setField("main_id", mainId);
  setField("main_owner", mainOwner);
  setField("sub_id", subId);
  setField("sub_comment", subId !== "0" ? excerpt || "0" : "0");
  setField("parent_comment_id", commentId);
  panel.querySelectorAll(".moment-comment.is-reply-target").forEach((row) => {
    row.classList.remove("is-reply-target");
  });
  button.closest("[data-comment-row]")?.classList.add("is-reply-target");
  const banner = form.querySelector("[data-reply-banner]");
  const label = form.querySelector("[data-reply-label]");
  if (label) label.textContent = `正在回复 ${authorName}`;
  if (banner) banner.hidden = false;
  const input = form.querySelector('input[name="text"]');
  if (input) {
    input.placeholder = `回复 ${authorName}…`;
    input.focus();
  }
}

function requestFriendMessage() {
  const dialog = $("friend-request-dialog");
  const form = $("friend-request-form");
  const input = $("friend-request-message");
  const counter = $("friend-request-count");
  const cancel = $("friend-request-cancel");
  if (!dialog || !form || !input || !counter || !cancel) {
    throw new Error("好友申请窗口暂不可用");
  }
  input.value = "你好，想和你成为好友";
  const updateCount = () => {
    counter.textContent = input.value.length + " / 100";
  };
  updateCount();
  return new Promise((resolve) => {
    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      form.removeEventListener("submit", onSubmit);
      input.removeEventListener("input", updateCount);
      cancel.removeEventListener("click", onCancel);
      dialog.removeEventListener("cancel", onCancel);
      dialog.removeEventListener("click", onBackdrop);
      dialog.removeEventListener("close", onClose);
      if (dialog.open) dialog.close();
      resolve(value);
    };
    const onSubmit = (event) => {
      event.preventDefault();
      finish(input.value.trim());
    };
    const onCancel = (event) => {
      event.preventDefault();
      finish(null);
    };
    const onBackdrop = (event) => {
      if (event.target === dialog) finish(null);
    };
    const onClose = () => finish(null);
    form.addEventListener("submit", onSubmit);
    input.addEventListener("input", updateCount);
    cancel.addEventListener("click", onCancel);
    dialog.addEventListener("cancel", onCancel);
    dialog.addEventListener("click", onBackdrop);
    dialog.addEventListener("close", onClose);
    dialog.showModal();
    input.focus({ preventScroll: true });
    input.setSelectionRange(input.value.length, input.value.length);
  });
}

async function handleAction(action, button) {
  if (action === "refresh-route") {
    return isMineRoute(S.route) ? switchMineTab(S.route, { force: true }) : go(S.route, { force: true });
  }
  if (action === "mine-tab") return switchMineTab(button.dataset.tab);
  if (action === "agent-tab") return switchAiAgentTab(button.dataset.tab);
  if (action === "logout") return logout();
  if (action === "agent-test-connection") {
    const data = await agentApi("/api/agent/connection/test", {
      method: "POST",
      body: "{}",
      timeout: 90000,
    });
    toast(data.message || "模型连接测试成功");
    clearViewCacheKey("agent");
    return switchMineTab("agent", { force: true });
  }
  if (action === "agent-analyze-style") {
    await agentApi("/api/agent/style/analyze", {
      method: "POST",
      body: JSON.stringify({ idempotency_key: newAgentIdempotencyKey() }),
      timeout: 120000,
    });
    toast("个人语言风格已更新");
    clearViewCacheKey("agent");
    return switchMineTab("agent", { force: true });
  }
  if (action === "agent-copy-draft") {
    const draft = String($("agent-draft-output")?.value || "");
    if (!draft) throw new Error("当前没有可复制的草稿");
    await navigator.clipboard.writeText(draft);
    toast("草稿已复制");
    return;
  }
  if (action === "agent-review-draft-send") {
    const draft = String($("agent-draft-output")?.value || "").trim();
    const peer = String(button.dataset.peerUpstreamUid || "").trim();
    if (!draft || !peer) throw new Error("当前没有可执行的私信草稿");
    return stageAiAgentExecution({
      kind: "action",
      action: "send_private_message",
      target: peer,
      content: draft,
    });
  }
  if (action === "agent-confirm-execution") return executeAiAgentPendingExecution();
  if (action === "agent-cancel-execution") {
    clearAiAgentPendingExecution();
    toast("已取消本次账号执行", "info");
    return;
  }
  if (action === "agent-refresh-autonomy-tasks") {
    const container = $("agent-autonomy-tasks");
    if (!container || !S.aiAgentAutonomyStatus) return;
    const previous = container.innerHTML;
    container.innerHTML = loadingState("正在读取最近任务…");
    let data;
    try {
      data = await agentAutonomyApi("/api/agent/autonomy/tasks?limit=50", { timeout: 30000 });
    } catch (error) {
      if ($("agent-autonomy-tasks") === container) container.innerHTML = previous;
      throw error;
    }
    const tasks = Array.isArray(data.items)
      ? data.items
          .filter((task) => task && typeof task === "object")
          .slice(0, 50)
          .map((task) => Object.freeze({ ...task }))
      : [];
    const refreshed = $("agent-autonomy-tasks");
    if (refreshed !== container) return;
    container.innerHTML = agentAutonomyRecentTasksHtml(tasks);
    return;
  }
  if (action === "match-tab") {
    const tab = normalizeMatchTab(button.dataset.tab);
    return switchMatchHubTab(tab);
  }
  if (action === "nearby-tab") {
    if (button.dataset.tab !== S.nearbyTab) return loadDiscoveryPanel(button.dataset.tab);
    return;
  }
  if (action === "nearby-refresh") return loadDiscoveryPanel(S.nearbyTab, { force: true });
  if (action === "moment-tab") {
    const tab = normalizeMomentsTab(button.dataset.tab);
    const hadSearch = Boolean(S.momentsSearch);
    S.momentsSearch = "";
    return switchMomentsTab(tab, { force: hadSearch });
  }
  if (action === "moment-clear-search") {
    S.momentsSearch = "";
    return switchMomentsTab(S.momentsTab, { force: true });
  }
  if (action === "play-moment-video") {
    const video = button.closest?.("[data-playback-wrap]")?.querySelector?.('video[data-moment-video="true"]');
    await startMomentVideoPlayback(video);
    return;
  }
  if (action === "profile-moments-toggle") return toggleProfileMoments(button);
  if (action === "profile-moment-load-more") return loadMoreProfileMoments(button);
  if (action === "moment-toggle-comments") {
    const card = momentCardForButton(button);
    const panel = card?.querySelector("[data-comment-panel]");
    if (panel && panel.dataset.loaded === "1" && !panel.classList.contains("hide")) {
      panel.classList.add("hide");
      button.setAttribute("aria-expanded", "false");
      return;
    }
    await loadMomentComments(card);
    return;
  }
  if (action === "moment-reload-comments") {
    await loadMomentComments(momentCardForButton(button), { force: true });
    return;
  }
  if (action === "moment-like") {
    const { data } = await api("/api/social/like-post", {
      method: "POST",
      body: JSON.stringify({ postid: button.dataset.id }),
    });
    if (toastEnv(data, "点赞成功")) {
      const count = button.querySelector("[data-like-count]");
      if (count) count.textContent = String(Math.max(0, Number(count.textContent || 0) + (button.classList.contains("on") ? -1 : 1)));
      button.classList.toggle("on");
      clearMomentCache();
    }
    return;
  }
  if (action === "moment-load-more") {
    const tab = button.dataset.tab || S.momentsTab;
    const cursor = button.dataset.cursor || "";
    const params = new URLSearchParams(tab === "我的" ? { tab, page: cursor } : { tab, cursor });
    if (S.momentsSearch && tab !== "我的") params.set("search", S.momentsSearch);
    const { data } = requireApiSuccess(
      await api(`/api/moments/posts?${params.toString()}`),
      "更多动态暂时无法加载"
    );
    const fetchedPosts = itemsOf(data);
    const feed = $("moment-feed");
    if (!fetchedPosts.length) {
      button.textContent = "没有更多动态";
      button.dataset.locked = "true";
      return;
    }
    const existingIds = new Set(
      [...(feed?.querySelectorAll("[data-post-card][data-post-id]") || [])].map((card) => String(card.dataset.postId || ""))
    );
    const posts = fetchedPosts.filter((post) => {
      const id = String(post?.id || "");
      if (!id || existingIds.has(id)) return false;
      existingIds.add(id);
      return true;
    });
    feed?.insertAdjacentHTML("beforeend", posts.map(momentCard).join(""));
    observeMomentCards(feed);
    button.dataset.cursor = nextMomentsCursor(tab, cursor, fetchedPosts, data);
    if (!button.dataset.cursor) {
      button.textContent = "没有更多动态";
      button.dataset.locked = "true";
    }
    return;
  }
  if (action === "moment-delete") {
    if (!confirmInlineAction(button, "再次点击确认删除")) return;
    const { data } = await api("/api/moments/post-delete", {
      method: "POST",
      body: JSON.stringify({ postid: button.dataset.id }),
    });
    if (toastEnv(data, "动态已删除")) {
      momentCardForButton(button)?.remove();
      clearMomentCache();
    }
    return;
  }
  if (action === "moment-visibility") {
    const { data } = await api("/api/moments/post-visibility", {
      method: "POST",
      body: JSON.stringify({ postid: button.dataset.id, scope: button.dataset.scope }),
    });
    if (toastEnv(data, `已设为${button.dataset.scope}`)) {
      const card = momentCardForButton(button);
      const scope = String(button.dataset.scope || "");
      let badge = card?.querySelector("[data-visibility-badge]");
      if (scope === "公开") {
        badge?.remove();
        const flags = card?.querySelector(".moment-flags");
        if (flags && !flags.children.length) flags.remove();
      } else if (!badge && card) {
        let flags = card.querySelector(".moment-flags");
        if (!flags) {
          card.querySelector(".moment-card-head")?.insertAdjacentHTML("afterend", '<div class="moment-flags"></div>');
          flags = card.querySelector(".moment-flags");
        }
        flags?.insertAdjacentHTML("beforeend", '<span class="badge" data-visibility-badge></span>');
        badge = card.querySelector("[data-visibility-badge]");
      }
      if (badge) badge.textContent = scope;
      button.closest("details")?.removeAttribute("open");
      clearMomentCache();
    }
    return;
  }
  if (action === "moment-pin") {
    const { data } = await api("/api/moments/post-pin", {
      method: "POST",
      body: JSON.stringify({ postid: button.dataset.id }),
    });
    if (toastEnv(data, button.dataset.pinned === "1" ? "已取消置顶" : "已置顶到个人主页")) {
      const pinned = button.dataset.pinned !== "1";
      button.dataset.pinned = pinned ? "1" : "0";
      button.textContent = pinned ? "取消个人主页置顶" : "置顶到个人主页";
      const card = momentCardForButton(button);
      const existing = card?.querySelector("[data-pin-badge]");
      if (pinned && !existing) {
        let flags = card?.querySelector(".moment-flags");
        if (!flags && card) {
          card.querySelector(".moment-card-head")?.insertAdjacentHTML("afterend", '<div class="moment-flags"></div>');
          flags = card.querySelector(".moment-flags");
        }
        flags?.insertAdjacentHTML("afterbegin", '<span class="badge green" data-pin-badge>个人主页置顶</span>');
      } else if (!pinned) {
        existing?.remove();
      }
      button.closest("details")?.removeAttribute("open");
      clearMomentCache();
    }
    return;
  }
  if (action === "moment-report") {
    if (!confirmInlineAction(button, "确认举报动态")) return;
    const { data } = await api("/api/social/report", {
      method: "POST",
      body: JSON.stringify({ type: "post", itemid: button.dataset.id, reason: "动态内容举报" }),
    });
    button.closest("details")?.removeAttribute("open");
    toastEnv(data, "举报已提交");
    return;
  }
  if (action === "moment-comment-reply") {
    activateMomentReplyTarget(button);
    return;
  }
  if (action === "moment-cancel-reply") {
    clearMomentReplyTarget(button.closest('form[data-form="moment-comment"]'));
    return;
  }
  if (action === "moment-comment-like") {
    const { data } = await api("/api/moments/comment-like", {
      method: "POST",
      body: JSON.stringify({ comment_id: button.dataset.id, liked: button.dataset.liked || "0" }),
    });
    if (toastEnv(data, "评论点赞成功")) {
      const count = button.querySelector("span");
      const wasLiked = button.dataset.liked === "1";
      button.dataset.liked = wasLiked ? "0" : "1";
      button.classList.toggle("on", !wasLiked);
      if (count) count.textContent = String(Math.max(0, Number(count.textContent || 0) + (wasLiked ? -1 : 1)));
    }
    return;
  }
  if (action === "moment-comment-delete" || action === "moment-comment-forbid") {
    const isDelete = action === "moment-comment-delete";
    if (!confirmInlineAction(button, isDelete ? "确认删除" : "确认隐藏")) return;
    const { data } = await api(isDelete ? "/api/moments/comment-delete" : "/api/moments/comment-forbid", {
      method: "POST",
      body: JSON.stringify({ comment_id: button.dataset.id }),
    });
    if (toastEnv(data, isDelete ? "评论已删除" : "评论已隐藏")) {
      const card = momentCardForButton(button);
      const count = card?.querySelector("[data-comment-count]");
      if (count) count.textContent = String(Math.max(0, Number(count.textContent || 0) - 1));
      button.closest("[data-comment-row]")?.remove();
      clearMomentCache();
    }
    return;
  }
  if (action === "open-profile" || action === "retry-profile") {
    return openProfile(button.dataset.uid, {
      chatOrigin: button.dataset.chatOrigin || "",
    });
  }
  if (action === "reload-chat-agent-assist") {
    await loadChatAssistStatus(S.activePeer, { force: true });
    return;
  }
  if (action === "generate-chat-agent-suggestion") {
    await generateChatAgentSuggestion(S.activePeer);
    return;
  }
  if (action === "rewrite-chat-agent-suggestion") {
    await generateChatAgentSuggestion(S.activePeer, { rewrite: true });
    return;
  }
  if (action === "adopt-chat-agent-suggestion") {
    const peer = String(S.activePeer || "");
    const suggestion = chatAssistSuggestion(peer);
    if (!suggestion?.text) return;
    setChatComposerDraft(suggestion.text);
    const input = $("im-text");
    if (input) {
      input.value = suggestion.text;
      syncChatComposerInput(input);
      if (!S.imVoiceMode) input.focus({ preventScroll: true });
    }
    S.chatAssistSuggestions.set(peer, {
      ...suggestion,
      accepted: true,
      applied: true,
    });
    void reportChatAgentSuggestionFeedback(peer, suggestion, "adopted");
    refreshChatAgentAssistRegion();
    return;
  }
  if (action === "dismiss-chat-agent-suggestion") {
    const peer = String(S.activePeer || "");
    const suggestion = chatAssistSuggestion(peer);
    const input = $("im-text");
    if (suggestion?.text && String(input?.value ?? S.imComposerDraft) === suggestion.text) {
      const restoredDraft = String(suggestion.previousDraft || "");
      setChatComposerDraft(restoredDraft);
      if (input) {
        input.value = restoredDraft;
        syncChatComposerInput(input);
      }
    }
    void reportChatAgentSuggestionFeedback(peer, suggestion, "dismissed");
    S.chatAssistSuggestions.delete(peer);
    refreshChatAgentAssistRegion();
    return;
  }
  if (action === "revoke-chat-message") {
    await revokeChatMessage(button.dataset.messageId);
    return;
  }
  if (action === "quote-chat-message") {
    quoteChatMessage(button.dataset.messageId, button.dataset.messageRandom);
    return;
  }
  if (action === "voice-to-text") {
    await convertChatVoiceToText(button.dataset.messageId, button.dataset.messageRandom);
    return;
  }
  if (action === "cancel-chat-quote") {
    clearChatMessageQuote();
    refreshChatComposerQuote({ focus: true });
    return;
  }
  if (action === "jump-to-quoted-message") {
    await jumpToQuotedMessage({
      message_id: button.dataset.quoteMessageId,
      message_random: button.dataset.quoteMessageRandom,
      message_sequence: button.dataset.quoteMessageSequence,
    });
    return;
  }
  if (action === "edit-revoked-message") {
    editRevokedMessage(button.dataset.messageId);
    return;
  }
  if (action === "retry-chat-history") {
    if (S.route === "msg" && S.activePeer && S.imMessageUnavailablePeers.has(S.activePeer)) {
      await loadConversationMessages(S.activePeer, { force: true });
    }
    return;
  }
  if (action === "retry-conversation-list") {
    S.conversationNextRefreshAt = 0;
    refreshEmptyConversationState();
    await Promise.allSettled([
      refreshConversationSummary({ force: true }),
      loadArchivedConversationSummary({ force: true }),
    ]);
    return;
  }
  if (action === "reconnect-im") {
    const peer = String(S.activePeer || "").trim();
    S.imNextReconnectAt = 0;
    S.messageLastPeerSyncAt = 0;
    updateImConnectionStatus();
    await runMessageSyncCycle({ force: true });
    if (peer && (S.imHistoryGapPeers?.has?.(peer) || !S.imMessageLoadedPeers.has(peer))) {
      await loadConversationMessages(peer, { force: true });
    }
    updateImConnectionStatus();
    const historyOk = !peer || (!S.imHistoryGapPeers?.has?.(peer) && !S.imMessageUnavailablePeers.has(peer));
    if (historyOk && (S.imConnected || S.jdLiveConnected)) {
      toast("聊天记录已同步");
    } else if (!historyOk) {
      toast("历史消息同步未成功，请稍后重试", "error", 3600);
    } else if (S.imLastError) {
      toast(S.imLastError, "error", 3600);
    }
    return;
  }
  if (action === "scroll-chat-bottom") {
    const peer = String(S.activePeer || "");
    if (peer) S.pendingChatScrollUnread.delete(peer);
    scrollChatLogToBottom($("im-log"));
    syncChatJumpLatestUi($("im-log"));
    return;
  }
  if (action === "dismiss-message-notice") {
    dismissIncomingMessageNotice();
    return;
  }
  if (action === "retry-chat-message") {
    await retryFailedChatMessage(button.dataset.messageId);
    toast("已重新发送");
    return;
  }
  if (action === "export-chat-record") {
    await exportActiveChatRecord();
    return;
  }
  if (action === "pick-chat-file") {
    const kind = String(button.dataset.kind || "file");
    const input = $(`im-file-${kind}`);
    if (!input) throw new Error("文件选择器不可用");
    input.click();
    return;
  }
  if (action === "toggle-chat-voice") {
    if (!voiceRecordingAvailability().available) throw new Error(voiceRecordingAvailability().reason);
    S.imVoiceMode = !S.imVoiceMode;
    S.imComposerPanel = "";
    if (S.imVoiceMode) $("im-text")?.blur();
    refreshChatComposerKeepingText({ focus: !S.imVoiceMode });
    return;
  }
  if (action === "toggle-chat-panel") {
    const panel = String(button.dataset.panel || "");
    const nextPanel = S.imComposerPanel === panel ? "" : panel;
    const openingOnTouch = Boolean(nextPanel) && usesCoarsePointer();
    const viewportHeight = Number(window.visualViewport?.height || window.innerHeight || 0);
    const viewportLooksCompressed = stableVisualViewportHeight - viewportHeight > 120;
    const pointerKeyboardWasOpen = button.dataset.keyboardWasOpen === "1";
    const pointerTargetHeight = Number(button.dataset.keyboardTargetHeight || 0);
    delete button.dataset.keyboardWasOpen;
    delete button.dataset.keyboardTargetHeight;
    const keyboardWasOpen =
      openingOnTouch &&
      (pointerKeyboardWasOpen ||
        document.activeElement?.matches?.("#im-text") === true ||
        document.documentElement.classList.contains("keyboard-visible") ||
        viewportLooksCompressed);
    const peer = String(S.activePeer || "");
    if (keyboardWasOpen) {
      const targetHeight = Math.max(stableVisualViewportHeight, viewportHeight, pointerTargetHeight);
      $("im-text")?.blur();
      await waitForVisualViewportRecovery(targetHeight);
      if (S.route !== "msg" || String(S.activePeer || "") !== peer) return;
    }
    S.imComposerPanel = nextPanel;
    if (S.imComposerPanel === "sticker") S.imVoiceMode = false;
    if (openingOnTouch && !keyboardWasOpen) $("im-text")?.blur();
    refreshChatComposerKeepingText();
    if (S.imComposerPanel === "sticker") {
      if (!S.imStickerActiveGroup) S.imStickerActiveGroup = TUI_EMOJI_STICKER_GROUP_ID;
      if (!S.imStickersLoaded) void loadChatStickers();
    }
    return;
  }
  if (action === "insert-chat-tui-emoji") {
    const input = $("im-text");
    if (!input) return;
    const value = String(button.dataset.value || "");
    const start = Number.isInteger(input.selectionStart) ? input.selectionStart : input.value.length;
    const end = Number.isInteger(input.selectionEnd) ? input.selectionEnd : start;
    input.setRangeText(value, start, end, "end");
    setChatComposerDraft(input.value);
    syncChatComposerInput(input);
    if (!usesCoarsePointer()) input.focus({ preventScroll: true });
    return;
  }
  if (action === "reload-chat-stickers") {
    await loadChatStickers({ force: true });
    return;
  }
  if (action === "select-sticker-group") {
    const groupID = String(button.dataset.groupId || "");
    if (!chatStickerGroups().some((group) => String(group.id) === groupID)) return;
    const tabScrollLeft = button.closest(".chat-sticker-tabs")?.scrollLeft || 0;
    S.imStickerActiveGroup = groupID;
    refreshChatComposerKeepingText();
    const tabs = document.querySelector(".chat-sticker-tabs");
    if (tabs) {
      tabs.scrollLeft = tabScrollLeft;
      tabs.querySelector(".chat-sticker-tab.on")?.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
    return;
  }
  if (action === "send-chat-sticker") {
    await sendChatSticker(button.dataset.index, button.dataset.value);
    return;
  }
  if (action === "open-native-media") {
    await openNativeMedia(
      button.dataset.messageId,
      button.dataset.attachmentId,
      button.dataset.mediaKind || "file"
    );
    return;
  }
  if (action === "open-chat-media") {
    if (button.dataset.nativeAttachmentId) {
      await openNativeMedia(
        button.dataset.messageId,
        button.dataset.nativeAttachmentId,
        button.dataset.mediaKind || "image"
      );
      return;
    }
    const image = button.querySelector("img[data-media-source]");
    if (image && (image.dataset.mediaFailed === "1" || image.hidden)) {
      reloadChatMediaImage(image, { manual: true });
      return;
    }
    openChatMediaViewer(button.dataset.mediaKind || "image", button.dataset.url);
    return;
  }
  if (action === "toggle-chat-audio") {
    await toggleChatAudioPlayback(button);
    return;
  }
  if (action === "prev-viewer-media") {
    stepMediaGalleryViewer(-1);
    return;
  }
  if (action === "next-viewer-media") {
    stepMediaGalleryViewer(1);
    return;
  }
  if (action === "close-chat-media") {
    closeChatMediaViewer();
    return;
  }
  if (action === "retry-chat-playback") {
    const media = button.closest("[data-playback-wrap]")?.querySelector("[data-media-playback]");
    if (!media) throw new Error("媒体重试控件不可用");
    if (media.dataset.nativeAttachmentId) {
      await openNativeMedia(
        media.dataset.audioMessageId || media.dataset.messageId,
        media.dataset.nativeAttachmentId,
        media.matches("audio") ? "audio" : "video"
      );
      return;
    }
    if (media.matches?.("audio[data-audio-message-id]")) {
      await recoverChatAudioPlayback(media, { resumePlayback: true, manual: true });
      return;
    }
    if (isMomentVideo(media) && !S.momentVideoCompatEnabled) {
      await startMomentVideoPlayback(media);
      return;
    }
    if (
      isMomentVideo(media) &&
      media.dataset.mediaMode === "compat" &&
      media.dataset.compatUnavailable === "1"
    ) {
      media.dataset.mediaMode = "original";
      media.dataset.mediaSource = String(media.dataset.originalSource || "");
      media.dataset.playbackRequested = "1";
      await prepareMomentVideoCompatibility(media, { retry: true });
      return;
    }
    if (
      isMomentVideo(media) &&
      media.dataset.mediaMode !== "compat" &&
      (media.dataset.videoFrameUnsupported === "1" ||
        media.dataset.compatUnavailable === "1" ||
        media.dataset.mediaFailed === "1")
    ) {
      media.dataset.playbackRequested = "1";
      await prepareMomentVideoCompatibility(media, {
        retry: media.dataset.compatUnavailable === "1",
      });
      return;
    }
    reloadChatPlayback(media, { manual: true });
    return;
  }
  if (action === "record-voice" || action === "flash-hold") return;
  if (action === "start-conversation-batch") {
    setConversationBatchMode(true);
    return;
  }
  if (action === "finish-conversation-batch") {
    setConversationBatchMode(false);
    return;
  }
  if (action === "toggle-conversation-selection") {
    toggleConversationSelection(button.dataset.uid);
    return;
  }
  if (action === "toggle-conversation-select-all") {
    toggleAllConversationSelections();
    return;
  }
  if (action === "delete-selected-conversations") {
    if (button.dataset.deleteStage === "confirm") {
      removeSelectedConversationListItems();
    } else {
      startConversationBatchDeleteConfirmation(button);
    }
    return;
  }
  if (action === "delete-conversation") {
    if (button.dataset.deleteStage === "confirm") {
      removeConversationListItem(button.dataset.uid);
    } else {
      startConversationDeleteConfirmation(button);
    }
    return;
  }
  if (action === "toggle-conversation-list") {
    S.conversationListCollapsed = !S.conversationListCollapsed;
    refreshChatComposerKeepingText();
    return;
  }
  if (action === "open-global-message-search") {
    openMessageSearch("global");
    return;
  }
  if (action === "open-conversation-message-search") {
    openMessageSearch("conversation");
    return;
  }
  if (action === "message-search-back") {
    messageSearchBack();
    return;
  }
  if (action === "clear-message-search") {
    clearMessageSearchFilters();
    return;
  }
  if (action === "set-message-search-kind") {
    setMessageSearchKind(String(button.dataset.kind || "all"));
    return;
  }
  if (action === "open-message-search-group") {
    openMessageSearchGroup(
      button.dataset.uid,
      button.dataset.name,
      button.dataset.avatar,
      button.dataset.avatarFallback
    );
    return;
  }
  if (action === "jump-to-message-search-result") {
    await jumpToMessageSearchResult(button.dataset.resultIndex);
    return;
  }
  if (action === "open-message-notice") {
    dismissIncomingMessageNotice();
    button.dataset.chatOrigin = "conversation";
    action = "open-chat";
  }
  if (action === "open-chat" || action === "select-conversation") {
    const uid = String(button.dataset.uid || "").trim();
    if (!uid) throw new Error("缺少对方 UID");
    if (action === "select-conversation" && S.conversationBatchMode) {
      toggleConversationSelection(uid);
      return;
    }
    if (!(await ensurePrivateChatEntryPermission(uid, button.dataset.chatOrigin))) {
      toast("当前无法打开与该用户的私聊", "error", 4200);
      return;
    }
    const hadActivePeer = Boolean(S.activePeer);
    if (uid !== S.activePeer) {
      S.imComposerPanel = "";
      setChatComposerDraft($("im-text")?.value ?? S.imComposerDraft);
      S.imVoiceMode = false;
      finishVoiceRecording(null, true);
      closeFlashViewer();
    }
    dismissIncomingMessageNotice({ peer: uid });
    S.pendingChatScrollUnread.delete(uid);
    S.activePeer = uid;
    restoreChatComposerDraft(uid);
    restoreChatMessageQuote(uid);
    const requestedName = String(button.dataset.name || "").trim();
    const conversation = ensureConversationForPeer(uid, {
      name: requestedName,
      avatar: button.dataset.avatar || "",
      avatarFallback: button.dataset.avatarFallback || "",
      replaceName:
        action === "open-chat" && !conversationNameIsPlaceholder(requestedName, uid),
    });
    S.activePeerName = conversationEntryDisplayName(conversation, requestedName, uid);
    void loadChatAssistStatus(uid);
    closeProfileDialog();
    if (S.route !== "msg") {
      go("msg", { force: true });
    } else {
      const usesMobileSinglePane = window.matchMedia(
        "(max-width: 640px), (max-height: 560px) and (max-width: 960px) and (any-pointer: coarse)"
      ).matches;
      if (usesMobileSinglePane && !hadActivePeer && history.state?.bbwChatSubstate !== "peer") {
        history.pushState({ ...(history.state || {}), bbwChatSubstate: "peer", peer: uid }, "", location.hash);
      }
      resetMobileChatDocumentScroll();
      if (conversationUnreadCount(conversation) > 0 && isVisibleActiveConversation(uid)) {
        markConversationRead(uid);
      }
      void loadConversationMessages(uid, { force: true });
      refreshMessageConversationRegion({
        focusComposer: action === "select-conversation" && !usesCoarsePointer(),
        // Selecting an existing card only changes its active/read state. Keep
        // the list nodes (and loaded avatars/scroll position) to avoid a full
        // list reflow on every click; open-chat may still add a new card.
        refreshList: action !== "select-conversation",
      });
    }
    return;
  }
  if (action === "close-conversation") {
    closeActiveMessageConversation();
    return;
  }
  if (action === "visitor-tab") {
    const visitorTab = button.dataset.tab === "seen_by_me" ? "seen_by_me" : "seen_me";
    return switchSocialTab("visitors", { visitorTab });
  }
  if (action === "social-open-tab") {
    const tab = normalizeSocialTab(button.dataset.tab);
    const visitorTab = button.dataset.visitorTab === "seen_by_me" ? "seen_by_me" : "seen_me";
    return switchSocialTab(tab, { visitorTab });
  }
  if (action === "follow-user") {
    const uid = button.dataset.uid;
    const { data } = await api("/api/social/follow", { method: "POST", body: JSON.stringify({ uid }) });
    if (toastEnv(data, "已关注")) {
      clearRelationshipCache(["follows", "fans"]);
      button.textContent = S.route === "social" && S.socialTab === "fans" ? "已互关" : "已关注";
      button.disabled = true;
      button.dataset.locked = "true";
    }
    return;
  }
  if (action === "unfollow-user") {
    const uid = button.dataset.uid;
    const { data } = await api("/api/social/unfollow", { method: "POST", body: JSON.stringify({ uid }) });
    if (toastEnv(data, "已取消关注")) {
      clearRelationshipCache(["follows", "fans"]);
      const row = button.closest("[data-friend-row]");
      const surface = button.closest(".social-filter-surface");
      if (row && surface && surface.querySelectorAll("[data-friend-row]").length > 1) {
        row.remove();
        const remaining = surface.querySelectorAll("[data-friend-row]").length;
        const countEl = surface.querySelector("[data-social-count]");
        if (countEl) countEl.textContent = `共 ${remaining} 人`;
      } else {
        await switchSocialTab(S.socialTab, { force: true });
      }
    }
    return;
  }
  if (action === "unblock-user") {
    const uid = String(button.dataset.uid || "");
    const { data } = await api("/api/social/blacklist-del", {
      method: "POST",
      body: JSON.stringify({ myid: S.user?.uid || S.user?.id || "", yourid: uid }),
    });
    if (toastEnv(data, "已移出黑名单")) {
      S.blockedPrivateMessagePeers.delete(uid);
      clearRelationshipCache("black");
      await refreshMessagePolicy();
      const row = button.closest("[data-friend-row]");
      const surface = button.closest(".social-filter-surface");
      if (row && surface && surface.querySelectorAll("[data-friend-row]").length > 1) {
        row.remove();
        const remaining = surface.querySelectorAll("[data-friend-row]").length;
        const countEl = surface.querySelector("[data-social-count]");
        if (countEl) countEl.textContent = `共 ${remaining} 人`;
      } else {
        await switchSocialTab("black", { force: true });
      }
    }
    return;
  }
  if (action === "add-friend") {
    const uid = String(button.dataset.uid || "").trim();
    if (!uid) throw new Error("缺少对方 UID");
    const normalizedLeaveWord = await requestFriendMessage();
    if (normalizedLeaveWord == null) return;
    const { data } = await api("/api/social/add-friend", {
      method: "POST",
      body: JSON.stringify({ uid, leave_word: normalizedLeaveWord }),
    });
    if (toastEnv(data, "好友申请已发送")) {
      clearRelationshipCache(["friends", "apply"]);
      button.textContent = "已申请";
      button.disabled = true;
      button.dataset.locked = "true";
    }
    return;
  }
  if (action === "friend-apply-load-more") {
    const page = String(button.dataset.page || "").trim();
    if (!/^\d+$/.test(page)) throw new Error("好友申请页码无效");
    const section = button.closest(".section");
    const container = section?.querySelector("[data-friend-application-items]");
    const more = button.closest("[data-friend-application-more]");
    const { data } = await api(`/api/social/friend-apply?page=${encodeURIComponent(page)}`);
    if (data?.ok === false) throw new Error(errorInfo(data, "好友申请加载失败").title);
    const items = itemsOf(data);
    appendFriendApplicationItems(container, items);
    const nextPage = String(data?.next_page || "").trim();
    if (nextPage) {
      button.dataset.page = nextPage;
      button.disabled = false;
      button.textContent = "加载更多申请";
    } else {
      more?.remove();
    }
    const pendingIncoming =
      container?.querySelectorAll(
        ".friend-application-card--incoming .friend-application-status--pending"
      ).length || 0;
    syncFriendApplicationCount(pendingIncoming, Boolean(nextPage));
    return;
  }
  if (action === "agree-friend") {
    const { data } = await api("/api/social/agree-friend", {
      method: "POST",
      body: JSON.stringify({
        id: button.dataset.id,
        apply_id: button.dataset.id,
        uid: button.dataset.uid,
      }),
    });
    if (toastEnv(data, "已同意好友申请")) {
      clearRelationshipCache(["friends", "apply"]);
      const section = button.closest(".friend-application-section");
      const container = section?.querySelector("[data-friend-application-items]");
      markFriendApplicationAccepted(button);
      const pendingIncoming =
        container?.querySelectorAll(
          ".friend-application-card--incoming .friend-application-status--pending"
        ).length || 0;
      syncFriendApplicationCount(
        pendingIncoming,
        Boolean(section?.querySelector("[data-friend-application-more]"))
      );
    }
    return;
  }
  if (action === "social-tab") {
    return switchSocialTab(normalizeSocialTab(button.dataset.tab));
  }
  if (action === "mark-all-read") {
    const sdkCanSyncRead = S.imMode === "sdk" && S.chat && typeof S.chat.setMessageRead === "function";
    const unreadPeers = S.conversations
      .filter((item) => conversationUnreadCount(item) > 0)
      .map(conversationPeer)
      .filter(Boolean);
    if (sdkCanSyncRead) {
      await Promise.all(
        S.conversations.map((item) => {
          const peer = conversationPeer(item);
          if (!peer) return Promise.resolve();
          return S.chat.setMessageRead({ conversationID: item.conversation_id || `C2C${peer}` }).catch(() => {});
        })
      );
    }
    const syncedRead =
      unreadPeers.length === 0 || (await reportConversationsRead(unreadPeers).catch(() => false));
    if (!syncedRead) {
      toast("部分消息已读状态同步失败，请稍后重试", "error", 3600);
      void refreshConversationSummary({ force: true });
      return;
    }
    const readObservedAt = Date.now();
    S.conversations = S.conversations.map((item) => ({
      ...item,
      unread_count: 0,
      unread: 0,
      unread_observed_at: readObservedAt,
      unread_authoritative: true,
    }));
    S.conversations.forEach((item) => {
      const peer = conversationPeer(item);
      if (peer) {
        rememberConversationReadThrough(
          peer,
          conversationTimestamp(item) || readObservedAt
        );
      }
    });
    S.unreadTotal = 0;
    updateUnreadBadges();
    toast("全部消息已标为已读");
    refreshMessageConversationRegion({ refreshList: true, refreshPane: false });
    return;
  }
  if (action === "focus-profile-editor") {
    const editor = $("profile-editor");
    if (editor) {
      editor.scrollIntoView({ behavior: "smooth", block: "start" });
      $("profile-nickname")?.focus({ preventScroll: true });
    }
    return;
  }
  if (action === "match-online") return runMatch("/api/match/online");
  if (action === "match-local") return runMatch("/api/match/local");
  if (action === "match-pick") return runMatch("/api/match/bottle-pick");
  if (action === "match-history-refresh") return loadMatchHistory(1);
  if (action === "match-history-load-more") {
    return loadMatchHistory(button.dataset.page, { append: true });
  }
  if (VOICE_MATCH_ENABLED && action === "voice-match-start") return startVoiceMatch();
  if (VOICE_MATCH_ENABLED && action === "voice-match-cancel") return cancelVoiceMatch();
  if (VOICE_MATCH_ENABLED && action === "voice-match-call-target") {
    const target = S.voiceMatchPeer || voiceMatchServerState().target;
    return startRongVoiceCall(button.dataset.uid || voiceMatchPeerId(target), target);
  }
  if (VOICE_MATCH_ENABLED && action === "voice-call-accept") return acceptVoiceCall();
  if (VOICE_MATCH_ENABLED && action === "voice-call-reject") return hangupVoiceCall("已拒绝语音来电");
  if (VOICE_MATCH_ENABLED && action === "voice-call-hangup") return hangupVoiceCall();
  if (VOICE_MATCH_ENABLED && action === "voice-call-mute") return toggleVoiceCallMute();
  if (action === "receive-task") {
    const id = button.dataset.id;
    if (!id) throw new Error("缺少任务编号");
    const { data } = await api("/api/tasks/receive", { method: "POST", body: JSON.stringify({ id }) });
    if (toastEnv(data, "领取请求已提交")) {
      applyTaskClaimSuccess(button, data);
    } else {
      setPanel("task-result", operationView(data, "任务领取结果"));
      if (data && data.outcome === "unknown") {
        button.dataset.locked = "true";
        button.textContent = "待确认";
      }
    }
    return;
  }
  if (action === "face-status") {
    return loadProfileQuery(action, "实名状态", "/api/face/status", faceStatusView);
  }
  if (action === "etiquette") {
    return loadProfileQuery(action, "礼仪分", "/api/profile/etiquette", etiquetteStatusView);
  }
  if (action === "referral-get") {
    return loadProfileQuery(action, "推荐码", "/api/referral", referralStatusView);
  }
  if (action === "im-rong") {
    const { data } = await api("/api/im/rong");
    setPanel("im-info", `<div class="notice">${esc(data.ok ? "融云凭证接口已响应，敏感凭证不在页面展示。" : errorInfo(data).title)}</div>${detailsView(
      data,
      "非敏感状态"
    )}`);
    toastEnv(data, "融云凭证接口已响应");
    return;
  }
  if (action === "lab-actions") {
    const { data } = await api("/api/actions");
    const output = $("lab-output");
    if (output) output.textContent = JSON.stringify(data, null, 2).slice(0, 18000);
  }
}

function formValues(form) {
  return Object.fromEntries(new FormData(form).entries());
}

async function handleProductForm(form, submitter, submittedValues = null) {
  const kind = form.dataset.form;
  const values = submittedValues || formValues(form);
  if (kind === "agent-connection") {
    const apiKey = String(values.api_key || "");
    const testAfterSave = submitter?.value === "save_test";
    const connectionChanged = aiAgentConnectionFormChanged(form, values);
    clearAgentApiKeyInputs(form);
    if (connectionChanged) {
      const saved = await agentApi("/api/agent/connection", {
        method: "PUT",
        body: JSON.stringify({
          label: String(values.label || "默认连接").trim(),
          base_url: String(values.base_url || "").trim(),
          model: String(values.model || "").trim(),
          api_key: apiKey || null,
          enabled: Boolean(form.elements.namedItem("enabled")?.checked),
        }),
        timeout: 30000,
      });
      const savedConnection = saved?.connection;
      commitAiAgentConnectionFormDefaults(form, savedConnection);
      const savedConnectionReady = Boolean(
        savedConnection?.enabled === true && savedConnection?.last_test_status === "ok"
      );
      if (savedConnectionReady) markAiAgentConnectionReady(form);
      else markAiAgentConnectionPending(form, { testing: testAfterSave });
    } else if (!testAfterSave) {
      toast("模型连接信息未变化");
      return;
    }
    if (testAfterSave) {
      try {
        const tested = await agentApi("/api/agent/connection/test", {
          method: "POST",
          body: "{}",
          timeout: 90000,
        });
        markAiAgentConnectionReady(form);
        toast(tested.message || "模型连接测试成功");
      } catch (error) {
        markAiAgentConnectionFailed(form);
        try {
          await refreshAiAgentPageAfterConnection(form);
        } catch {
          /* Keep the conservative local failure state when status refresh is unavailable. */
        }
        throw error;
      }
    } else {
      toast("模型连接已保存");
    }
    try {
      await refreshAiAgentPageAfterConnection(form);
    } catch {
      toast(
        testAfterSave
          ? "连接测试已成功，但状态刷新失败；当前页面已按测试结果恢复"
          : "连接已保存，但状态刷新失败；请稍后刷新页面确认",
        "error",
        4200
      );
    }
    return;
  }
  if (kind === "agent-settings") {
    await agentApi("/api/agent/settings", {
      method: "PUT",
      body: JSON.stringify({
        user_enabled: Boolean(form.elements.namedItem("user_enabled")?.checked),
        chat_suggestions_enabled: Boolean(
          form.elements.namedItem("chat_suggestions_enabled")?.checked
        ),
        custom_instructions: String(values.custom_instructions || ""),
        temperature: Number(values.temperature || 0.7),
        max_output_tokens: Number(values.max_output_tokens || 512),
        context_message_limit: Number(values.context_message_limit || 30),
      }),
      timeout: 30000,
    });
    toast("模型运行设置已保存");
    clearViewCacheKey("agent");
    return switchMineTab("agent", { force: true });
  }
  if (kind === "agent-execution-settings") {
    const execution = S.aiAgentExecutionStatus;
    if (!S.aiAgentExecutionAccessEnabled || !execution) throw new Error("账号执行功能当前不可用");
    const allowed = new Set(execution.allowed_actions);
    const selectedActions = [
      ...form.querySelectorAll('input[name="selected_actions"]:checked'),
    ]
      .map((input) => String(input.value || "").trim())
      .filter((action) => allowed.has(action));
    const userEnabled = Boolean(form.elements.namedItem("user_enabled")?.checked);
    const autoSendEnabled =
      userEnabled && Boolean(form.elements.namedItem("auto_send_enabled")?.checked);
    if (userEnabled && !selectedActions.length) throw new Error("请至少选择一个账号执行动作");
    if (autoSendEnabled && !selectedActions.includes("send_private_message")) {
      throw new Error("开启生成后直接发送前，请先选择发送私信动作");
    }
    clearAiAgentPendingExecution();
    await agentExecutionApi("/api/agent/execution-settings", {
      method: "PUT",
      body: JSON.stringify({
        user_enabled: userEnabled,
        auto_send_enabled: autoSendEnabled,
        selected_actions: selectedActions,
      }),
      timeout: 30000,
    });
    toast("账号执行权限已保存");
    clearViewCacheKey("agent");
    return switchMineTab("agent", { force: true });
  }
  if (kind === "agent-autonomy-settings") {
    const autonomy = S.aiAgentAutonomyStatus;
    if (!autonomy?.visible || autonomy.user_authorized !== true) {
      throw new Error("自动社交 Agent 尚未获得管理员授权");
    }
    const execution = S.aiAgentExecutionStatus;
    if (!execution?.available) throw new Error("账号动作能力当前不可用");
    const userEnabled = Boolean(form.elements.namedItem("user_enabled")?.checked);
    const autoReplyEnabled =
      userEnabled && Boolean(form.elements.namedItem("auto_reply_enabled")?.checked);
    const discoveryEnabled =
      userEnabled && Boolean(form.elements.namedItem("discovery_enabled")?.checked);
    const textMatchEnabled =
      userEnabled && Boolean(form.elements.namedItem("text_match_enabled")?.checked);
    const proactiveMessageEnabled =
      userEnabled && Boolean(form.elements.namedItem("proactive_message_enabled")?.checked);
    const followDiscoveredEnabled =
      userEnabled && Boolean(form.elements.namedItem("follow_discovered_enabled")?.checked);
    const friendRequestEnabled =
      userEnabled && Boolean(form.elements.namedItem("friend_request_enabled")?.checked);
    if (
      userEnabled &&
      !autoReplyEnabled &&
      !discoveryEnabled &&
      !textMatchEnabled &&
      !proactiveMessageEnabled &&
      !followDiscoveredEnabled &&
      !friendRequestEnabled
    ) {
      throw new Error("开始运行前，请至少选择一种自动社交能力");
    }
    if (userEnabled && !S.aiAgentModelReady) {
      throw new Error("请先在“模型与表达”菜单完成模型连接测试并开启个人运行器");
    }
    const operationBrief = String(values.operation_brief || "").trim();
    if (operationBrief.length > 4000) throw new Error("聊天目标与表达边界不能超过 4000 个字符");
    const timezone = String(values.timezone || "").trim();
    if (!timezone || timezone.length > 64) throw new Error("时区不能为空且不能超过 64 个字符");
    const activeStartMinute = aiAgentAutonomyMinuteValue(
      values.active_start_minute,
      "每日开始时间"
    );
    const activeEndMinute = aiAgentAutonomyMinuteValue(values.active_end_minute, "每日结束时间");
    const minimumActionIntervalSeconds = aiAgentAutonomyInteger(
      values,
      "minimum_action_interval_seconds",
      "动作间隔",
      10,
      86400
    );
    const discoveryIntervalSeconds = aiAgentAutonomyInteger(
      values,
      "discovery_interval_seconds",
      "发现间隔",
      10,
      86400
    );
    const requiredActions = [];
    if (discoveryEnabled) requiredActions.push("browse_online_users");
    if (textMatchEnabled) requiredActions.push("request_text_match");
    if (autoReplyEnabled || proactiveMessageEnabled) requiredActions.push("send_private_message");
    if (followDiscoveredEnabled) requiredActions.push("follow_user");
    if (friendRequestEnabled) requiredActions.push("request_friend");
    const allowedActions = [...new Set(requiredActions)];
    const unsupported = allowedActions.filter(
      (action) => !execution.allowed_actions.includes(action)
    );
    if (unsupported.length) {
      throw new Error("管理员尚未开放所选能力需要的账号动作");
    }
    const selectedExecutionActions = [
      ...new Set([...(execution.selected_actions || []), ...allowedActions]),
    ];
    const nextExecutionEnabled = userEnabled || execution.user_enabled;
    const nextAutoSend =
      execution.auto_send_enabled || (userEnabled && (autoReplyEnabled || proactiveMessageEnabled));
    const executionChanged =
      nextExecutionEnabled !== execution.user_enabled ||
      nextAutoSend !== execution.auto_send_enabled ||
      selectedExecutionActions.join("\u0000") !== execution.selected_actions.join("\u0000");
    if (executionChanged) {
      await agentExecutionApi("/api/agent/execution-settings", {
        method: "PUT",
        body: JSON.stringify({
          user_enabled: nextExecutionEnabled,
          auto_send_enabled: nextAutoSend,
          selected_actions: selectedExecutionActions,
        }),
        timeout: 30000,
      });
    }

    await agentAutonomyApi("/api/agent/autonomy-settings", {
      method: "PUT",
      body: JSON.stringify({
        user_enabled: userEnabled,
        auto_reply_enabled: autoReplyEnabled,
        scheduled_post_enabled: false,
        managed_relationships_enabled: false,
        discovery_enabled: discoveryEnabled,
        text_match_enabled: textMatchEnabled,
        proactive_message_enabled: proactiveMessageEnabled,
        follow_discovered_enabled: followDiscoveredEnabled,
        friend_request_enabled: friendRequestEnabled,
        allowed_actions: allowedActions,
        operation_brief: operationBrief,
        managed_target_uids: [],
        timezone,
        active_start_minute: activeStartMinute,
        active_end_minute: activeEndMinute,
        minimum_action_interval_seconds: minimumActionIntervalSeconds,
        daily_total_limit: autonomy.daily_total_limit,
        daily_reply_limit: Math.max(
          autoReplyEnabled || proactiveMessageEnabled ? 1 : 0,
          autonomy.daily_reply_limit
        ),
        daily_post_limit: autonomy.daily_post_limit,
        daily_relationship_limit: Math.max(
          followDiscoveredEnabled || friendRequestEnabled ? 1 : 0,
          autonomy.daily_relationship_limit
        ),
        post_interval_minutes: autonomy.post_interval_minutes,
        discovery_interval_seconds: discoveryIntervalSeconds,
        consecutive_failure_limit: autonomy.consecutive_failure_limit,
      }),
      timeout: 30000,
    });
    toast(userEnabled ? "自动社交 Agent 设置已保存" : "自动社交 Agent 已暂停");
    clearViewCacheKey("agent");
    return switchMineTab("agent", { force: true });
  }
  if (kind === "agent-reply-send-review") {
    return stageAiAgentExecution({
      kind: "reply_send",
      action: "send_private_message",
      target: String(values.peer_upstream_uid || "").trim(),
      objective: String(values.objective || "").trim(),
    });
  }
  if (kind === "agent-action-review") {
    return stageAiAgentExecution({
      kind: "action",
      action: String(values.action || "").trim(),
      target: String(values.target_upstream_uid || "").trim(),
      content: String(values.content || "").trim(),
    });
  }
  if (kind === "agent-draft") {
    const peer = String(values.peer_upstream_uid || "").trim();
    if (!peer) throw new Error("请输入对方用户编号");
    const data = await agentApi("/api/agent/drafts", {
      method: "POST",
      body: JSON.stringify({
        peer_upstream_uid: peer,
        objective: String(values.objective || "").trim(),
        idempotency_key: newAgentIdempotencyKey(),
      }),
      timeout: 120000,
    });
    const draft = String(data.draft || "").trim();
    if (!draft) throw new Error("模型没有返回可用草稿");
    const draftCanExecute =
      S.aiAgentExecutionAccessEnabled &&
      S.aiAgentModelReady &&
      S.aiAgentExecutionStatus?.user_enabled === true &&
      S.aiAgentExecutionStatus.selected_actions.includes("send_private_message");
    setPanel(
      "agent-result",
      `<div class="notice"><strong>草稿已生成，尚未发送</strong><div>请检查事实、语气和隐私信息后再手动使用。</div></div><div class="field"><label for="agent-draft-output">审核草稿</label><textarea id="agent-draft-output" rows="7" readonly>${esc(
        draft
      )}</textarea></div><div class="button-row"><button type="button" class="btn secondary" data-action="agent-copy-draft">复制草稿</button>${
        draftCanExecute
          ? `<button type="button" class="btn primary" data-action="agent-review-draft-send" data-agent-ready-control data-peer-upstream-uid="${esc(
              peer
            )}">检查并进入发送确认</button>`
          : ""
      }</div>`
    );
    return;
  }
  if (kind === "message-search") {
    S.messageSearchQuery = String(values.query || "");
    S.messageSearchDate = String(values.date || S.messageSearchDate || "");
    stopMessageSearchRequest();
    return runMessageSearch();
  }
  if (kind === "moment-search") {
    S.momentsSearch = String(values.query || "").trim();
    return switchMomentsTab(S.momentsTab, { force: true });
  }
  if (kind === "moment-publish") {
    const text = String(values.text || "").trim();
    if (!text) throw new Error("请输入动态内容");
    const { data, ok } = await api("/api/moments/publish", {
      method: "POST",
      body: JSON.stringify({
        text,
        visibility_scope: values.visibility_scope || "公开",
        topic: String(values.topic || "").trim(),
        plate: "动态",
        comment_forbid: values.comment_forbid === "1",
        hide_comment: values.hide_comment === "1",
      }),
      timeout: 20000,
    });
    if (!ok || data?.ok === false) {
      toastEnv(data, "动态发布失败");
      return;
    }
    if (toastEnv(data, "动态已发布")) {
      form.reset();
      form.closest("details")?.removeAttribute("open");
      clearMomentCache();
      S.momentsSearch = "";
      await switchMomentsTab("我的", { force: true });
    }
    return;
  }
  if (kind === "moment-comment") {
    const text = String(values.text || "").trim();
    if (!text) throw new Error("请输入评论内容");
    const currentUid = String(S.user?.uid || S.user?.id || "");
    const mainId = String(values.main_id || "0").trim() || "0";
    const subId = String(values.sub_id || "0").trim() || "0";
    const parentCommentId = String(
      values.parent_comment_id || (subId !== "0" ? subId : mainId !== "0" ? mainId : "")
    ).trim();
    const commentBody = {
      text,
      postid: values.postid,
      author_id: values.author_id,
      main_id: mainId,
      main_owner: String(values.main_owner || "0").trim() || "0",
      sub_id: subId,
      sub_comment: String(values.sub_comment || "0").trim() || "0",
      author_reply: currentUid && currentUid === String(values.author_id || "") ? "1" : "0",
    };
    if (parentCommentId && parentCommentId !== "0") {
      commentBody.parent_comment_id = parentCommentId;
    }
    const isReplySubmit = mainId !== "0" || Boolean(parentCommentId && parentCommentId !== "0");
    const { data } = await api("/api/moments/comment", {
      method: "POST",
      body: JSON.stringify(commentBody),
    });
    if (toastEnv(data, isReplySubmit ? "回复已发送" : "评论已发送")) {
      clearMomentReplyTarget(form);
      form.reset();
      const card = form.closest("[data-post-card]");
      const count = card?.querySelector("[data-comment-count]");
      if (count) count.textContent = String(Number(count.textContent || 0) + 1);
      clearMomentCache();
      await loadMomentComments(card, { force: true });
    }
    return;
  }
  if (kind === "topic-search") {
    const { data } = await api(`/api/topics?q=${encodeURIComponent(String(values.query || "").trim())}`);
    setPanel("topic-result", envelopeHtml(data, topicCard, "没有找到相关话题", "换一个关键词试试"));
    return;
  }
  if (kind === "topic-create") {
    const topic = String(values.topic || "").trim();
    if (!topic) throw new Error("请输入话题名");
    const { data } = await api("/api/topics/create", { method: "POST", body: JSON.stringify({ topic }) });
    toastEnv(data, "话题创建请求已提交");
    setPanel("topic-create-result", operationView(data, "话题创建请求已提交"));
    return;
  }
  if (kind === "nearby-filter") {
    const tab = normalizeDiscoveryTab(form.dataset.tab || S.nearbyTab);
    const gender = String(values.gender || "不限");
    const property = String(values.property || "不限");
    const age = String(values.age || "不限");
    const city = String(values.city || "").trim();
    if (!MATCH_GENDERS.includes(gender)) throw new Error("请选择有效的性别条件");
    if (property !== "不限" && !MATCH_PROPERTIES.includes(property)) throw new Error("请选择有效的属性条件");
    if (!DISCOVERY_AGES.includes(age)) throw new Error("请选择有效的年龄条件");
    if (city && (!S.nearbyCustomCityEnabled || tab !== "nearby")) throw new Error("自定义城市筛选需要管理员授权");
    if (city.length > 40) throw new Error("城市名称不能超过 40 个字符");
    S.nearbyFilters[tab] = { gender, property, age, city };
    return loadDiscoveryPanel(tab);
  }
  if (kind === "match-filter") {
    const gender = String(values.gender || "不限");
    const properties = selectedMatchProperties(form);
    if (!MATCH_GENDERS.includes(gender)) throw new Error("请选择有效的匹配性别");
    if (!properties.length) throw new Error("请至少选择一个匹配属性");
    const path = submitter?.value === "local" ? "/api/match/local" : "/api/match/online";
    await runMatch(path, { gender, properties });
    return;
  }
  if (kind === "bottle-throw") {
    const text = String(values.text || "").trim();
    if (!text) throw new Error("请输入漂流瓶内容");
    const { data } = await api("/api/match/bottle-throw", {
      method: "POST",
      body: JSON.stringify({ leave_word: text }),
    });
    toastEnv(data, "漂流瓶已投入海中");
    setPanel("match-result", operationView(data, "漂流瓶已投入海中"));
    if (data.ok) form.reset();
    clearViewCachePrefix("match:");
    const cacheKey = routeCacheKey("match");
    rememberPanelElementSnapshot(cacheKey, $("match-hub-panel"));
    rememberCurrentPageSnapshot(cacheKey);
    return;
  }
  if (kind === "dating-publish") {
    const text = String(values.text || "").trim();
    if (!text) throw new Error("请输入约会说明");
    const { data } = await api("/api/match/dating-publish", {
      method: "POST",
      body: JSON.stringify({ content: text, message: text, text }),
    });
    toastEnv(data, "约会发布请求已提交");
    setPanel("match-result", operationView(data, "约会发布请求已提交"));
    if (data.ok) form.reset();
    return;
  }
  if (kind === "social-user") {
    const uid = String(values.uid || "").trim();
    const intent = submitter?.value || "view";
    if (!uid) throw new Error("请输入用户 UID");
    if (intent === "view") {
      return openProfile(uid);
    }
    const path = intent === "unfollow" ? "/api/social/unfollow" : "/api/social/follow";
    const { data } = await api(path, { method: "POST", body: JSON.stringify({ uid }) });
    if (toastEnv(data, intent === "unfollow" ? "已取关" : "已关注")) {
      clearRelationshipCache(["follows", "fans"]);
    }
    setPanel("social-user-result", operationView(data, intent === "unfollow" ? "取关请求已提交" : "关注请求已提交"));
    return;
  }
  if (kind === "social-report") {
    if (!window.confirm("确认提交这条举报？请确保内容真实、准确。")) return;
    const { data } = await api("/api/social/report", {
      method: "POST",
      body: JSON.stringify({ type: "user", itemid: values.itemid, reason: values.reason }),
    });
    toastEnv(data, "举报已提交");
    if (data.ok) form.reset();
    return;
  }
  if (kind === "wallet-withdraw") {
    const amount = Number(values.amount);
    if (!Number.isFinite(amount) || amount <= 0) throw new Error("请输入有效的提现金额");
    if (!window.confirm(`确认向支付宝账号 ${values.alipay} 提现 ${amount.toFixed(2)}？`)) return;
    const { data } = await api("/api/wallet/withdraw", {
      method: "POST",
      body: JSON.stringify({ alipay: values.alipay, name: values.name, amount: values.amount }),
    });
    toastEnv(data, "提现请求已提交");
    setPanel("wallet-result", operationView(data, "提现请求结果"));
    return;
  }
  if (kind === "profile-details") {
    const current = S.user || {};
    const requested = [
      {
        field: "nickname",
        type: "昵称设置",
        value: String(values.nickname || "").trim(),
        current: String(current.nickname || current.name || "").trim(),
      },
      {
        field: "signature",
        type: "个性签名设置",
        value: String(values.signature || "").trim(),
        current: String(current.signature || "").trim(),
      },
      {
        field: "city",
        type: "城市设置",
        value: String(values.city || "").trim(),
        current: String(current.city || "").trim(),
      },
      {
        field: "gender",
        type: "性别设置",
        value: normalizedProfileGender(values.gender),
        current: normalizedProfileGender(current.gender || current.sex),
      },
    ].filter((item) => item.value !== item.current);
    if (!String(values.nickname || "").trim()) throw new Error("请输入昵称");
    if (!requested.length) {
      toast("资料没有变化", "info");
      return;
    }
    let saved = 0;
    try {
      for (const item of requested) {
        const { data, ok } = await api("/api/profile/reset", {
          method: "POST",
          body: JSON.stringify({
            type: item.type,
            value: item.value,
            operation_id: newProfileOperationId(item.field),
          }),
        });
        if (!ok || data?.ok === false) {
          const info = errorInfo(data, `${item.type}失败`);
          throw new Error([info.title, info.detail].filter(Boolean).join(" · "));
        }
        if (data.user) applyUser({ ...(S.user || {}), ...data.user });
        saved += 1;
      }
    } catch (error) {
      clearMomentCache();
      if (saved) throw new Error(`已保存 ${saved} 项资料；其余项目未保存：${error?.message || error}`);
      throw error;
    }
    clearMomentCache();
    toast("基本资料已保存");
    go("me", { force: true });
    return;
  }
  if (kind === "referral-set") {
    const { data } = await api("/api/referral/set", {
      method: "POST",
      body: JSON.stringify({ referral: String(values.referral || "").trim() }),
    });
    toastEnv(data, "推荐码已保存");
    setActiveProfileQuery("");
    setPanel("me-result", referralSaveView(data));
    return;
  }
  if (kind === "im-send") {
    const peer = String(values.peer || S.activePeer || "").trim();
    const composerWasFocused = document.activeElement?.matches?.("#im-text") === true;
    const submittedDraft = String(values.text || "");
    setChatComposerDraft(submittedDraft);
    const submittedDraftRevision = S.imComposerDraftRevision;
    const submittedPeerDraftRevision = Number(S.imComposerDraftRevisions.get(peer) || 0);
    const submittedQuote = normalizeMessageQuote(
      peer === String(S.activePeer || "") ? S.imQuote : S.imQuoteDrafts.get(peer)
    );
    const text = submittedDraft.trim();
    if (!peer) throw new Error("请先选择聊天对象");
    if (!text) {
      $("im-text")?.focus({ preventScroll: true });
      toast("请输入消息内容", "info", 2000);
      return;
    }
    if (isSystemCustomerServicePeer(peer)) throw new Error("系统客服消息无需回复");
    const submittedConversation = S.conversations.find((item) => conversationPeer(item) === peer) || {};
    const submittedPeerName =
      (peer === String(S.activePeer || "") ? S.activePeerName : "") ||
      submittedConversation.nickname ||
      submittedConversation.peer_name ||
      submittedConversation.user?.nickname ||
      `用户 ${peer}`;
    if (!(await ensurePrivateChatPermission(peer))) throw new Error("该私信入口仅向管理员授权的用户开放");

    const suggestion = chatAssistSuggestion(peer);
    const sendTask = sendTextMessage(peer, text, { peerName: submittedPeerName, quote: submittedQuote });
    if (suggestion?.runId) {
      void Promise.resolve(sendTask)
        .then(() => reportChatAgentSuggestionFeedback(peer, suggestion, "sent", text))
        .catch(() => false);
    }
    scheduleChatAssistRefresh(peer, 900);
    S.chatAssistSuggestions.delete(peer);
    if (peer === String(S.activePeer || "")) refreshChatAgentAssistRegion();
    consumeSubmittedChatDraft(peer, submittedDraft, submittedDraftRevision, submittedPeerDraftRevision, {
      keepFocus: !usesCoarsePointer() || composerWasFocused,
    });
    clearChatMessageQuote(peer);
    if (peer === String(S.activePeer || "")) document.querySelector(".chat-compose-quote")?.remove();
    return sendTask;
  }
  if (kind === "lab-call") {
    if (!S.labEnabled) throw new Error("协议台未启用");
    let params;
    try {
      params = JSON.parse(String(values.params || "{}"));
    } catch {
      throw new Error("参数的 JSON 格式无效");
    }
    const path = submitter?.value === "redis" ? "/api/call-redis" : "/api/call";
    const { data } = await api(path, {
      method: "POST",
      body: JSON.stringify({ action: String(values.action || "").trim(), params }),
    });
    const output = $("lab-output");
    if (output) output.textContent = JSON.stringify(data, null, 2).slice(0, 18000);
  }
}

function applyFeatureEnvelope(data) {
  const features = data && data.features;
  applyDependencyMode(data);
  applyCapabilities(data?.capabilities);
  S.serverHeartbeat = Boolean(data?.auto_heartbeat);
  S.inviteLoginAvailable = Boolean(data?.capabilities?.invite_login);
  S.labEnabled = Boolean(
    data?.lab_enabled === true ||
      (!Array.isArray(features) && features && features.lab_enabled === true) ||
      (Array.isArray(features) && features.some((item) => item && item.id === "lab" && item.lab_enabled === true))
  );
  buildNav();
}

async function loadFeatures() {
  try {
    const { data } = await api("/api/features", { authOptional: true, timeout: 6000, priority: "low" });
    applyFeatureEnvelope(data);
  } catch {
    S.labEnabled = false;
    S.inviteLoginAvailable = null;
    buildNav();
  }
}

function scheduleDeferredFeatureLoad() {
  if (S.featuresLoadScheduled) return;
  S.featuresLoadScheduled = true;
  const run = () => {
    void loadFeatures().catch(() => {});
  };
  if (typeof window.requestIdleCallback === "function") {
    window.requestIdleCallback(run, { timeout: DEFERRED_FEATURES_IDLE_TIMEOUT_MS });
  } else {
    setTimeout(run, 0);
  }
}

function startSmsCountdown(button, seconds = 60) {
  clearInterval(S.smsTimer);
  let remain = seconds;
  button.dataset.locked = "true";
  button.disabled = true;
  const original = "获取验证码";
  button.textContent = `${remain} 秒后重试`;
  S.smsTimer = setInterval(() => {
    remain -= 1;
    if (remain <= 0) {
      clearInterval(S.smsTimer);
      S.smsTimer = null;
      button.dataset.locked = "false";
      button.disabled = false;
      button.textContent = original;
      return;
    }
    button.textContent = `${remain} 秒后重试`;
  }, 1000);
}

$("login-tabs").addEventListener("click", (event) => {
  const button = event.target.closest("[data-mode]");
  if (button) setLoginMode(button.dataset.mode);
});

$("phone").addEventListener("blur", () => {
  void refreshLoginSecurity($("phone").value).catch(() => {
    /* Login submission performs the same check and will show a useful error. */
  });
});

$("send-sms").addEventListener("click", (event) => {
  const button = event.currentTarget;
  void withPending(button, async () => {
    if (S.inviteLoginAvailable === false) {
      throw new Error("当前启动方式不支持邀请码验证，请启动完整 Web 服务");
    }
    const phone = $("phone").value.trim();
    if (!/^\d{6,18}$/.test(phone)) throw new Error("请输入有效手机号");
    const security = await refreshLoginSecurity(phone);
    if (security.required && !security.token) throw new Error("请先完成人机验证");
    const { data } = await api("/api/auth/sms-send", {
      method: "POST",
      body: JSON.stringify({ phone, turnstile_token: security.token || "" }),
      authOptional: true,
    });
    if (toastEnv(data, "验证码已发送")) startSmsCountdown(button);
  });
});

async function completeBrowserLogin(data) {
  resetTurnstileChallenge({ hide: true });
  S.sessionGeneration += 1;
  const sessionGeneration = S.sessionGeneration;
  S.authenticated = true;
  S.messagePolicyReady = false;
  S.messagePolicyGeneration += 1;
  S.messagePolicyFingerprint = "";
  S.messagePolicyRefreshPromise = null;
  clearAllViewCaches();
  resetMomentViewTaskAssist();
  closeMessageSyncChannel();
  resetJdLiveMessages();
  S.imMessages = [];
  S.imPendingRevocations.clear();
  S.imMessageLoadingPeers.clear();
  S.imMessageLoadedPeers.clear();
  S.imMessageUnavailablePeers.clear();
  S.imArchiveLoadedPeers.clear();
  S.imMessageOlderLoadingPeers.clear();
  S.imMessageHistoryExhaustedPeers.clear();
  S.imMessageArchiveCursors.clear();
  S.pendingChatScrollUnread.clear();
  dismissIncomingMessageNotice();
  resetMessageSearchState();
  S.imAudioSourceRefreshes.clear();
  S.imVoiceTranscriptLoading.clear();
  S.conversations = [];
  S.conversationRefreshPromise = null;
  S.conversationLastRefreshAt = 0;
  S.conversationNextRefreshAt = 0;
  S.conversationArchivePromise = null;
  S.conversationArchiveLoadedAt = 0;
  S.conversationProfilesByUid.clear();
  S.conversationProfileFetchedAt.clear();
  resetConversationAvatarFailures();
  S.presenceByUid.clear();
  S.presenceWarningShown = false;
  S.meStats = null;
  S.meStatsAt = 0;
  applyDependencyMode(data);
  applyCapabilities(data.capabilities);
  applyUser(data.user);
  await loadConversationPreference();
  if (!isCurrentAuthenticatedSession(sessionGeneration)) return;
  if (!VOICE_MATCH_ENABLED) void cleanupDisabledVoiceMatchQueue();
  showLogin(false, true);
  await refreshAiAgentAccess({ redirect: false });
  buildNav();
  S.authenticatedServicesPending = true;
  const desired = hashRoute();
  go(isRouteAllowed(desired) ? desired : "nearby", { replace: !isRouteAllowed(desired), force: true });
  toast("登录成功");
}

function clearPendingCredentialInputs() {
  $("password").value = "";
  $("sms-code").value = "";
  $("invite-code").value = "";
}

async function submitLoginCredentials() {
  if (S.inviteLoginAvailable === false) {
    throw new Error("当前启动方式不支持邀请码验证，请启动完整 Web 服务");
  }
  const phone = $("phone").value.trim();
  const password = $("password").value;
  const code = $("sms-code").value.trim();
  $("login-message").textContent = "";
  if (!/^\d{6,18}$/.test(phone)) throw new Error("请输入有效手机号");
  const security = await refreshLoginSecurity(phone);
  if (security.required && !security.token) throw new Error("请先完成人机验证");
  const turnstileToken = security.token || "";
  let result;
  if (S.loginMode === "sms") {
    if (!code) throw new Error("请输入短信验证码");
    result = await api("/api/auth/sms-login", {
      method: "POST",
      body: JSON.stringify({ phone, code, turnstile_token: turnstileToken }),
      authOptional: true,
    });
  } else {
    if (!password) throw new Error("请输入密码");
    result = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ phone, password, mode: "password", turnstile_token: turnstileToken }),
      authOptional: true,
    });
  }
  if (!result.data.ok) {
    const info = errorInfo(result.data, "登录失败");
    $("login-message").textContent = info.title;
    resetTurnstileChallenge();
    void refreshLoginSecurity(phone).catch(() => {});
    return;
  }
  if (result.data.requires_invite) {
    $("password").value = "";
    $("sms-code").value = "";
    $("login-message").textContent = "";
    setLoginStage("invite");
    return;
  }
  await completeBrowserLogin(result.data);
}

async function submitLoginInvite() {
  const inviteCode = $("invite-code").value.trim();
  $("login-message").textContent = "";
  if (!inviteCode) throw new Error("请输入有效邀请码");
  const result = await api("/api/auth/invite", {
    method: "POST",
    body: JSON.stringify({ invite_code: inviteCode }),
    authOptional: true,
  });
  if (!result.data.ok) {
    const info = errorInfo(result.data, "邀请码验证失败");
    $("login-message").textContent = info.title;
    if (
      result.data.pending_cleared ||
      [401, 409].includes(result.status) ||
      (result.status === 503 && !result.data.retryable)
    ) {
      clearPendingCredentialInputs();
      setLoginStage("credentials");
      setTimeout(() => $("phone").focus(), 0);
    } else {
      $("invite-code").focus();
      $("invite-code").select();
    }
    return;
  }
  await completeBrowserLogin(result.data);
}

async function cancelPendingLogin() {
  await api("/api/auth/invite/cancel", {
    method: "POST",
    body: "{}",
    authOptional: true,
    timeout: 7000,
  });
  clearPendingCredentialInputs();
  $("login-message").textContent = "";
  setLoginStage("credentials");
  setTimeout(() => $("phone").focus(), 0);
}

$("login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  cancelBootSessionRecovery();
  const button = $("login-submit");
  void withLoginPending(button, () =>
    S.loginStage === "invite" ? submitLoginInvite() : submitLoginCredentials()
  );
});

$("login-back").addEventListener("click", (event) => {
  void withLoginPending(event.currentTarget, cancelPendingLogin);
});

function scheduleFriendFilter(input) {
  if (S.friendFilterFrame) cancelAnimationFrame(S.friendFilterFrame);
  const query = String(input?.value || "").trim().toLowerCase();
  const surface = input?.closest?.(".contact-surface");
  S.friendFilterFrame = requestAnimationFrame(() => {
    S.friendFilterFrame = 0;
    if (!surface?.isConnected) return;
    const rows = surface.querySelectorAll("[data-friend-row]");
    if (!rows.length) return;
    let visible = 0;
    rows.forEach((row) => {
      const match = !query || String(row.dataset.searchText || "").includes(query);
      const hidden = !match;
      if (row.hidden !== hidden) row.hidden = hidden;
      if (match) visible += 1;
    });
    surface.querySelectorAll(".contact-group").forEach((group) => {
      const hidden = !group.querySelector("[data-friend-row]:not([hidden])");
      if (group.hidden !== hidden) group.hidden = hidden;
    });
    surface.querySelector("#friend-search-empty")?.classList.toggle("hide", visible > 0);
    surface.querySelector("[data-social-search-empty]")?.classList.toggle("hide", visible > 0);
  });
}

document.addEventListener("input", (event) => {
  const agentExecutionForm =
    event.target.closest &&
    event.target.closest('form[data-form="agent-action-review"], form[data-form="agent-reply-send-review"]');
  if (agentExecutionForm) {
    clearAiAgentPendingExecution();
    return;
  }
  const composerInput = event.target.closest && event.target.closest("#im-text");
  if (composerInput) {
    setChatComposerDraft(composerInput.value);
    const resized = syncChatComposerInput(composerInput);
    if (usesCoarsePointer()) syncVisualViewport();
    if (resized && S.route === "msg" && S.activePeer) requestAnimationFrame(() => scrollChatLogToBottom());
    return;
  }
  const messageSearchInput = event.target.closest && event.target.closest("#message-search-input");
  if (messageSearchInput) {
    S.messageSearchQuery = String(messageSearchInput.value || "");
    scheduleMessageSearch();
    return;
  }
  const input = event.target.closest && event.target.closest("#friend-filter, [data-social-filter]");
  if (!input) return;
  scheduleFriendFilter(input);
});

document.addEventListener(
  "keydown",
  (event) => {
    if (
      event.defaultPrevented ||
      event.isComposing ||
      event.altKey ||
      event.ctrlKey ||
      event.metaKey ||
      !["PageUp", "PageDown", "Home", "End", "ArrowUp", "ArrowDown", " "].includes(event.key)
    ) {
      return;
    }
    const chatLog = event.target.closest && event.target.closest("#im-log");
    if (chatLog) noteChatLogUserScrollIntent(chatLog);
  },
  true
);

document.addEventListener(
  "scroll",
  (event) => {
    const log = event.target;
    if (log?.id !== "im-log") return;
    const currentTop = Number(log.scrollTop || 0);
    const previousTop = Number(CHAT_LOG_LAST_SCROLL_TOP.get(log));
    const hasPreviousTop = Number.isFinite(previousTop);
    const hasUserIntent = chatLogHasRecentUserScrollIntent(log);
    const movedUp = hasPreviousTop && currentTop < previousTop - 1;
    CHAT_LOG_LAST_SCROLL_TOP.set(log, currentTop);
    if (hasUserIntent && movedUp) {
      cancelChatLogAutoScroll(log, { preserveUserIntent: true });
    } else if (chatLogIsNearBottom(log)) {
      CHAT_LOG_BOTTOM_FOLLOW.set(log, true);
      CHAT_LOG_USER_SCROLL_INTENT_UNTIL.delete(log);
    } else if (hasUserIntent || (movedUp && Date.now() > (CHAT_LOG_KEYBOARD_SETTLING_UNTIL.get(log) || 0))) {
      cancelChatLogAutoScroll(log, { preserveUserIntent: hasUserIntent });
    } else if (movedUp) {
      // The keyboard can clamp scrollTop without a user gesture.
      scheduleChatLogBottomMaintenance(log);
    }
    if (currentTop <= 72) {
      void loadOlderConversationMessages(S.activePeer, log);
    }
    syncChatJumpLatestUi(log);
  },
  { passive: true, capture: true }
);

document.addEventListener("focusin", (event) => {
  if (event.target?.matches?.("#message-search-input, #message-search-date")) syncVisualViewport();
  if (usesCoarsePointer() && event.target?.matches?.("#im-text")) {
    S.imVoiceMode = false;
    closeChatComposerPanelForKeyboard();
    syncChatComposerInput(event.target);
    syncChatKeyboardTransition();
    requestAnimationFrame(() => scrollChatLogToBottom());
  }
});

document.addEventListener("focusout", (event) => {
  if (event.target?.matches?.("#im-text") && usesCoarsePointer()) {
    syncChatKeyboardTransition({ closing: true });
    setTimeout(() => {
      if (!document.activeElement?.matches?.("#im-text, #message-search-input, #message-search-date")) {
        resetMobileChatDocumentScroll();
        syncVisualViewport();
      }
    }, 60);
  } else if (event.target?.matches?.("#message-search-input, #message-search-date")) {
    setTimeout(() => {
      resetMobileChatDocumentScroll();
      syncVisualViewport();
    }, 0);
  }
});

document.addEventListener("change", (event) => {
  const conversationSetting =
    event.target.closest && event.target.closest('input[data-setting="show-all-conversations"]');
  if (conversationSetting) {
    conversationSetting.disabled = true;
    void setShowAllConversations(conversationSetting.checked)
      .catch((error) => {
        toast(error?.message || "聊天列表设置未保存", "error", 4200);
      })
      .finally(() => {
        if (conversationSetting.isConnected) {
          conversationSetting.checked = S.showAllConversations;
          conversationSetting.disabled = false;
        }
      });
    return;
  }
  const agentAutonomySetting =
    event.target.closest &&
    event.target.closest('form[data-form="agent-autonomy-settings"] input[type="checkbox"]');
  if (agentAutonomySetting) {
    syncAgentAutonomySettingsForm(agentAutonomySetting.form);
    return;
  }
  const agentExecutionSetting =
    event.target.closest && event.target.closest('form[data-form="agent-execution-settings"] input');
  if (agentExecutionSetting) {
    syncAgentExecutionSettingsForm(agentExecutionSetting.form);
    clearAiAgentPendingExecution();
    return;
  }
  const agentExecutionAction =
    event.target.closest && event.target.closest('form[data-form="agent-action-review"] select[name="action"]');
  if (agentExecutionAction) {
    syncAgentExecutionActionForm(agentExecutionAction.form);
    clearAiAgentPendingExecution();
    return;
  }
  const messageSearchDate = event.target.closest && event.target.closest("#message-search-date");
  if (messageSearchDate) {
    S.messageSearchDate = String(messageSearchDate.value || "");
    scheduleMessageSearch(0);
    return;
  }
  const matchInput = event.target.closest && event.target.closest(".match-filter-form input");
  if (matchInput) {
    const form = matchInput.closest("form");
    const values = formValues(form);
    const properties = selectedMatchProperties(form);
    const summary = document.querySelector("[data-match-filter-summary]");
    if (summary) summary.textContent = `性别 ${values.gender || "不限"} · 属性 ${properties.join(" / ") || "未选择"}`;
    return;
  }
  const input = event.target.closest && event.target.closest("input[data-chat-upload]");
  if (!input) return;
  input.disabled = true;
  void handleChatUploadInput(input)
    .catch((error) => {
      if (error?.name !== "AbortError") toast(error?.message || "媒体发送失败", "error", 4200);
    })
    .finally(() => {
      if (input.isConnected) input.disabled = false;
    });
});

document.addEventListener("paste", (event) => {
  void handleChatComposerPaste(event).catch((error) => {
    if (error?.name !== "AbortError") toast(error?.message || "图片粘贴发送失败", "error", 4200);
  });
});

document.addEventListener(
  "play",
  (event) => {
    const audio = event.target.closest && event.target.closest("audio[data-audio-message-id]");
    if (!audio) return;
    document.querySelectorAll("audio[data-audio-message-id]").forEach((other) => {
      if (other !== audio && !other.paused) other.pause();
    });
    const id = audio.dataset.audioMessageId;
    rememberAudioPlayed(id);
    const wrap = audio.closest(".chat-audio");
    wrap?.classList.add("is-played");
    wrap?.querySelector(".chat-audio-unplayed")?.remove();
    syncChatAudioPlaybackUi(audio);
  },
  true
);

for (const eventName of ["pause", "ended", "timeupdate", "durationchange"]) {
  document.addEventListener(
    eventName,
    (event) => {
      const audio = event.target.closest && event.target.closest("audio[data-audio-message-id]");
      if (audio) syncChatAudioPlaybackUi(audio);
    },
    true
  );
}

document.addEventListener("pointerdown", (event) => {
  beginConversationSwipe(event);
  const panelToggle = event.target.closest && event.target.closest('[data-action="toggle-chat-panel"]');
  if (panelToggle && usesCoarsePointer()) {
    const viewportHeight = Number(window.visualViewport?.height || window.innerHeight || 0);
    const keyboardVisible =
      document.activeElement?.matches?.("#im-text") === true ||
      document.documentElement.classList.contains("keyboard-visible") ||
      stableVisualViewportHeight - viewportHeight > 120;
    panelToggle.dataset.keyboardWasOpen = keyboardVisible ? "1" : "0";
    panelToggle.dataset.keyboardTargetHeight = String(Math.max(stableVisualViewportHeight, viewportHeight));
  }
  const voice = event.target.closest && event.target.closest('[data-action="record-voice"]');
  if (voice && !voice.disabled) {
    event.preventDefault();
    void startVoiceRecording(voice, event).catch((error) => toast(error?.message || "录音失败", "error", 4200));
    return;
  }
  const flash = event.target.closest && event.target.closest('[data-action="flash-hold"]');
  if (flash && !flash.disabled) {
    event.preventDefault();
    try {
      flash.setPointerCapture(event.pointerId);
    } catch {
      /* Pointer capture is an enhancement only. */
    }
    void openFlashViewer(flash.dataset.flashId).catch((error) =>
      toast(error?.message || "闪图不可查看", "error", 4200)
    );
  }
});

document.addEventListener(
  "pointermove",
  (event) => {
    const chatLog = event.target.closest && event.target.closest("#im-log");
    if (chatLog && event.buttons) noteChatLogUserScrollIntent(chatLog);
    moveConversationSwipe(event);
    moveVoiceRecording(event);
  },
  { passive: false }
);
document.addEventListener(
  "wheel",
  (event) => {
    const chatLog = event.target.closest && event.target.closest("#im-log");
    if (chatLog) noteChatLogUserScrollIntent(chatLog);
  },
  { passive: true, capture: true }
);
document.addEventListener("touchmove", (event) => {
  const chatLog = event.target.closest?.("#im-log");
  if (chatLog) noteChatLogUserScrollIntent(chatLog);
}, { passive: true, capture: true });
document.addEventListener("pointerup", (event) => {
  if (event.pointerType === "touch" && event.target?.matches?.("#im-text") &&
      document.activeElement === event.target) {
    // Reopening the system keyboard on an already-focused editor need not fire focusin.
    syncChatKeyboardTransition();
  }
  finishConversationSwipe(event);
  finishVoiceRecording(event);
  if (S.imFlashHold) closeFlashViewer();
});
document.addEventListener("pointercancel", (event) => {
  finishConversationSwipe(event, true);
  finishVoiceRecording(event, true);
  if (S.imFlashHold) closeFlashViewer();
});

document.addEventListener("keydown", (event) => {
  if (event.repeat || ![" ", "Enter"].includes(event.key)) return;
  const button = event.target.closest && event.target.closest('[data-action="record-voice"],[data-action="flash-hold"]');
  if (!button || button.disabled) return;
  event.preventDefault();
  if (button.dataset.action === "record-voice") {
    void startVoiceRecording(button).catch((error) => toast(error?.message || "录音失败", "error", 4200));
  } else {
    void openFlashViewer(button.dataset.flashId).catch((error) => toast(error?.message || "闪图不可查看", "error", 4200));
  }
});

document.addEventListener("keyup", (event) => {
  if (![" ", "Enter"].includes(event.key)) return;
  const button = event.target.closest && event.target.closest('[data-action="record-voice"],[data-action="flash-hold"]');
  if (!button) return;
  event.preventDefault();
  if (button.dataset.action === "record-voice") finishVoiceRecording(null);
  else closeFlashViewer();
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    if (event.repeat || event.isComposing) return;
    const commentForm = event.target?.closest?.('form[data-form="moment-comment"]');
    const replyBanner = commentForm?.querySelector("[data-reply-banner]");
    if (commentForm && replyBanner && !replyBanner.hidden) {
      event.preventDefault();
      clearMomentReplyTarget(commentForm);
      return;
    }
    if (S.messageSearchOpen && document.querySelector(".message-search-view")) {
      event.preventDefault();
      messageSearchBack();
      return;
    }
    if (hasOpenDialogSurface()) return;
    const hadOpenMessageActions = Boolean(document.querySelector(".chat-message-row.is-actions-open"));
    closeChatMessageActions();
    if (hadOpenMessageActions) {
      event.preventDefault();
      return;
    }
    const flashViewer = $("chat-flash-viewer");
    if (
      event.defaultPrevented ||
      $("sidebar").classList.contains("open") ||
      (flashViewer && !flashViewer.classList.contains("hide"))
    ) {
      return;
    }
    if (S.imComposerPanel) {
      event.preventDefault();
      closeChatComposerPanelForKeyboard();
      return;
    }
    if (messageConversationUsesSinglePane()) {
      event.preventDefault();
      closeActiveMessageConversation();
    }
    return;
  }
  if (event.repeat || ![" ", "Enter"].includes(event.key)) return;
  const bubble = event.target.closest && event.target.closest("[data-chat-message-bubble]");
  if (!bubble || event.target !== bubble) return;
  const row = bubble.closest(".chat-message-row");
  if (!row?.classList.contains("has-context-actions")) return;
  event.preventDefault();
  toggleChatMessageActions(row);
});

document.addEventListener("click", (event) => {
  const actionButton = event.target.closest && event.target.closest("[data-action]");
  const messageBubble = event.target.closest && event.target.closest("[data-chat-message-bubble]");
  const nativeInteractive = event.target.closest && event.target.closest("button, a, input, textarea, select, audio, video");
  if (messageBubble && !actionButton && !nativeInteractive) {
    event.preventDefault();
    toggleChatMessageActions(messageBubble.closest(".chat-message-row"));
    return;
  }
  closeChatMessageActions();
  const swipedCard = event.target.closest && event.target.closest(".conversation-card");
  if (swipedCard?.closest("[data-conversation-item]")?.dataset.suppressConversationClick === "true") {
    event.preventDefault();
    return;
  }
  const routeButton = event.target.closest("[data-route]");
  if (routeButton) {
    event.preventDefault();
    const target = routeButton.dataset.route;
    if (isMineRoute(S.route) && isMineRoute(target) && $("mine-tab-panel")) void switchMineTab(target);
    else go(target);
    return;
  }
  if (!actionButton) {
    const galleryImg = event.target.closest && event.target.closest(".moment-media-grid img[data-moment-gallery-index]");
    if (galleryImg) {
      const grid = galleryImg.closest(".moment-media-grid");
      const urls = [...(grid?.querySelectorAll("img[data-moment-gallery-index]") || [])]
        .map((img) => img.getAttribute("src") || "")
        .filter(Boolean);
      if (urls.length) {
        event.preventDefault();
        openMediaGalleryViewer(urls, Number(galleryImg.dataset.momentGalleryIndex || 0), "动态图片");
        return;
      }
    }
    const posterVideo = event.target.closest && event.target.closest('video[data-moment-video="true"]');
    if (posterVideo && !posterVideo.getAttribute("src") && posterVideo.dataset.videoState === "poster") {
      event.preventDefault();
      void startMomentVideoPlayback(posterVideo);
      return;
    }
    return;
  }
  event.preventDefault();
  // Tab panels already show progress. Disabling the tab drops keyboard focus and
  // can persist a disabled control in the next cached page.
  if (actionButton.matches('[role="tab"]')) {
    void handleAction(actionButton.dataset.action, actionButton).catch((error) => reportAsyncError(error));
    syncVisibleTabs();
    return;
  }
  void withPending(actionButton, () => handleAction(actionButton.dataset.action, actionButton));
});

document.addEventListener("submit", (event) => {
  const form = event.target.closest("form[data-form]");
  if (!form) return;
  event.preventDefault();
  const submitter = event.submitter || form.querySelector('button[type="submit"]');
  if (form.dataset.form === "agent-connection") {
    const submittedValues = formValues(form);
    void withFormPending(form, submitter, () =>
      handleProductForm(form, submitter, submittedValues)
    );
    return;
  }
  if (form.dataset.form === "im-send") {
    void handleProductForm(form, submitter).catch((error) => reportAsyncError(error));
    return;
  }
  void withPending(submitter, () => handleProductForm(form, submitter));
});

document.addEventListener("keydown", (event) => {
  if (
    event.key !== "Enter" ||
    !(event.ctrlKey || event.metaKey) ||
    event.shiftKey ||
    event.altKey ||
    event.repeat ||
    event.isComposing
  ) {
    return;
  }
  const commentInput = event.target.closest && event.target.closest('form[data-form="moment-comment"] input[name="text"]');
  const commentForm = commentInput?.closest('form[data-form="moment-comment"]');
  const commentSubmit = commentForm?.querySelector('button[type="submit"]');
  if (!commentForm || !commentSubmit || commentSubmit.disabled) return;
  event.preventDefault();
  commentForm.requestSubmit(commentSubmit);
});

document.addEventListener("keydown", (event) => {
  if (
    event.key !== "Enter" ||
    (!event.ctrlKey && !event.metaKey) ||
    event.shiftKey ||
    event.altKey ||
    event.repeat ||
    event.isComposing
  ) {
    return;
  }
  const input = event.target.closest && event.target.closest("#im-text");
  const form = input?.closest('form[data-form="im-send"]');
  const submitter = form?.querySelector('button[type="submit"]');
  if (!form || !submitter || submitter.disabled) return;
  event.preventDefault();
  form.requestSubmit(submitter);
});

document.addEventListener(
  "error",
  (event) => {
    if (event.target && event.target.matches && event.target.matches("img[data-avatar-image]")) {
      discardFailedAvatar(event.target);
      return;
    }
    if (event.target && event.target.matches && event.target.matches("img[data-media-source]")) {
      handleChatMediaError(event.target);
      return;
    }
    if (event.target && event.target.matches && event.target.matches("img[data-sticker-image]")) {
      event.target.hidden = true;
      const fallback = event.target.parentElement?.querySelector("[data-sticker-fallback]");
      if (fallback) fallback.hidden = false;
      return;
    }
    if (event.target && event.target.matches && event.target.matches("audio[data-media-playback],video[data-media-playback]")) {
      handleChatPlaybackError(event.target);
    }
  },
  true
);

document.addEventListener(
  "load",
  (event) => {
    if (event.target && event.target.matches && event.target.matches("img[data-avatar-image]")) {
      revealLoadedAvatar(event.target);
      return;
    }
    if (event.target && event.target.matches && event.target.matches("img[data-media-source]")) {
      handleChatMediaLoad(event.target);
      return;
    }
    if (event.target && event.target.matches && event.target.matches("img[data-sticker-image]")) {
      event.target.hidden = false;
      const fallback = event.target.parentElement?.querySelector("[data-sticker-fallback]");
      if (fallback) fallback.hidden = true;
    }
  },
  true
);

document.addEventListener(
  "contextmenu",
  (event) => {
    if (event.target?.closest?.('video[data-moment-video="true"]')) event.preventDefault();
  },
  true
);

document.addEventListener(
  "loadedmetadata",
  (event) => {
    if (event.target && event.target.matches && event.target.matches("audio[data-media-playback],video[data-media-playback]")) {
      handleChatPlaybackLoaded(event.target);
    }
  },
  true
);

document.addEventListener(
  "loadeddata",
  (event) => {
    if (event.target && event.target.matches && event.target.matches('video[data-video-frame-required="true"]')) {
      scheduleVideoFrameCompatibilityCheck(event.target);
    }
  },
  true
);

function pauseOtherPlayingMedia(activeMedia) {
  document.querySelectorAll("video, audio").forEach((other) => {
    if (other !== activeMedia && !other.paused) {
      try {
        other.pause();
      } catch {
        /* Best-effort media mutual exclusion. */
      }
    }
  });
}

function pauseOffscreenMomentVideos() {
  const viewportH = window.innerHeight || document.documentElement.clientHeight || 0;
  if (!viewportH) return;
  document.querySelectorAll('video[data-moment-video="true"]').forEach((video) => {
    if (video.paused) return;
    const rect = video.getBoundingClientRect();
    if (rect.bottom < -48 || rect.top > viewportH + 48) {
      try {
        video.pause();
      } catch {
        /* Ignore detached video elements. */
      }
    }
  });
}

document.addEventListener(
  "play",
  (event) => {
    if (event.target && event.target.matches && event.target.matches("video, audio")) {
      pauseOtherPlayingMedia(event.target);
    }
    if (event.target && event.target.matches && event.target.matches('video[data-video-frame-required="true"]')) {
      event.target.dataset.playbackRequested = "1";
      setMomentVideoState(
        event.target,
        event.target.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA ? "playing" : "original-loading"
      );
      setMomentVideoStartVisible(event.target, false);
      cancelPendingVideoFrameCallback(event.target);
      event.target.dataset.videoFramePresented = "0";
      event.target.dataset.videoFrameCheckStartedAt = String(Date.now());
      scheduleVideoFrameCompatibilityCheck(event.target);
    }
  },
  true
);

document.addEventListener(
  "playing",
  (event) => {
    if (event.target && event.target.matches && event.target.matches('video[data-moment-video="true"]')) {
      setMomentVideoState(event.target, "playing");
      setMomentVideoStartVisible(event.target, false);
    }
  },
  true
);

document.addEventListener(
  "pointerdown",
  (event) => {
    if (event.target && event.target.matches && event.target.matches('video[data-moment-video="true"]')) {
      event.target.dataset.playbackRequested = "1";
    }
  },
  true
);

$("open-menu").addEventListener("click", openDrawer);
$("close-menu").addEventListener("click", () => closeDrawer(true));
$("drawer-mask").addEventListener("click", () => closeDrawer(true));
$("logout-side").addEventListener("click", (event) => {
  void withPending(event.currentTarget, logout);
});
$("close-profile").addEventListener("click", closeProfileDialog);
$("profile-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeProfileDialog();
});
$("profile-dialog").addEventListener("click", (event) => {
  if (event.target === event.currentTarget) closeProfileDialog();
});
if (VOICE_MATCH_ENABLED) {
  $("voice-call-dialog").addEventListener("cancel", (event) => {
    event.preventDefault();
    if (S.voiceMatchPhase === "incoming") void hangupVoiceCall("已拒绝语音来电");
    else if (S.voiceMatchSession) void hangupVoiceCall();
  });
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && $("sidebar").classList.contains("open")) closeDrawer(true);
});

$("toast")?.addEventListener("click", hideToast);
document.addEventListener(
  "close",
  (event) => {
    if (event.target?.matches?.("dialog")) {
      event.target.querySelectorAll(".dialog-toast").forEach((node) => node.remove());
    }
  },
  true
);

window.addEventListener("popstate", (event) => {
  if (
    S.authenticated &&
    S.route === "msg" &&
    hashRoute() === "msg" &&
    S.activePeer &&
    messageConversationUsesSinglePane() &&
    event.state?.bbwChatSubstate !== "peer"
  ) {
    closeActiveMessageConversation({ fromHistory: true });
  }
});

window.addEventListener("hashchange", () => {
  if (S.authenticated) void activateRoute(hashRoute());
});

window.addEventListener("resize", syncVisualViewport, { passive: true });
window.addEventListener("resize", syncNavigationMode, { passive: true });
window.addEventListener("resize", () => scheduleMomentViewScan(), { passive: true });
window.addEventListener(
  "scroll",
  () => {
    if (S.route === "msg" && S.activePeer) syncVisualViewport();
    scheduleMomentViewScan();
    pauseOffscreenMomentVideos();
  },
  { passive: true }
);
window.visualViewport?.addEventListener("resize", syncVisualViewport, { passive: true });
window.visualViewport?.addEventListener("scroll", syncVisualViewport, { passive: true });

window.addEventListener("offline", () => {
  S.networkWasOffline = true;
  updateImConnectionStatus();
  if (S.authenticated && !document.hidden) {
    toast("网络连接已断开，恢复后将自动同步", "warn", 3800);
  }
});

window.addEventListener("online", () => {
  const recoveredFromOffline = S.networkWasOffline;
  S.networkWasOffline = false;
  updateImConnectionStatus();
  if (S.authenticated) restorePendingFlashAcknowledgements();
  if (!S.authenticated || document.hidden) return;
  if (recoveredFromOffline) {
    toast("网络已恢复，正在同步最新消息", "info", 2400);
  }
  S.failedAvatarUrls.clear();
  S.conversationAvatarRetryAt.clear();
  S.conversationFailedAvatarSources.forEach((_source, peer) => {
    armConversationAvatarRetry(peer);
  });
  S.conversationProfileFetchedAt.clear();
  void hydrateConversationProfiles();
  retryMomentVideoCompatibilityAfterOnline();
  if (!VOICE_MATCH_ENABLED) void cleanupDisabledVoiceMatchQueue();
  S.imNextReconnectAt = 0;
  S.messageLastPeerSyncAt = 0;
  startMessageSyncTimer();
  void runMessageSyncCycle({ force: true });
});

window.addEventListener("storage", (event) => {
  if (!S.authenticated || !event.key) return;
  const preferenceKey = conversationPreferenceStorageKey();
  if (preferenceKey && event.key === preferenceKey) {
    const enabled = event.newValue === "true";
    if (enabled !== S.showAllConversations) {
      void setShowAllConversations(enabled, {
        persistRemote: false,
        notify: false,
      }).catch(() => {});
    }
    return;
  }
  if (!event.key.startsWith(FLASH_ACK_STORAGE_PREFIX)) return;
  const key = flashAckStorageKey();
  if (!key || event.key !== key) return;
  syncFlashAckAccount({ forceReload: true });
  scheduleFlashAckDrain();
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    finishVoiceRecording(null, true);
    closeFlashViewer();
    suspendMomentVideos(document, { cancelCompat: true });
  }
  if (!S.authenticated) return;
  updatePresence(!document.hidden);
  if (!document.hidden) {
    void refreshAiAgentAccess({ redirect: true }).catch((error) => {
      if (error?.name !== "AbortError") console.info("[agent-access]", error?.message || error);
    });
    startMessageSyncTimer();
    void runMessageSyncCycle({ force: true });
    scanVisibleMomentCards(root(), { force: true });
  } else {
    scanVisibleMomentCards(root(), { force: true });
    stopMessageSyncTimer();
    startBackgroundMessageKeepaliveTimer();
  }
});

window.addEventListener("blur", () => {
  finishVoiceRecording(null, true);
  closeFlashViewer();
});

window.addEventListener("focus", () => {
  if (!S.authenticated || document.hidden) return;
  if (S.activePeer && isVisibleActiveConversation(S.activePeer) && conversationUnreadCount(activeConversation()) > 0) {
    markConversationRead(S.activePeer);
  }
  void runMessageSyncCycle({ force: true });
});

window.addEventListener("pageshow", (event) => {
  if (event.persisted) {
    resetMobileChatDocumentScroll();
    syncVisualViewport();
  }
  if (!event.persisted || !S.authenticated) return;
  try {
    if (S.imMode === "sdk" && S.chat && typeof S.chat.isReady === "function" && !S.chat.isReady()) {
      S.imConnected = false;
      S.imLastError = "实时连接正在恢复，消息将继续定时同步";
      S.imNextReconnectAt = 0;
      updateImConnectionStatus();
    }
  } catch {
    S.imConnected = false;
    S.imNextReconnectAt = 0;
  }
  void startMessageServices();
  if (S.route === "match" && S.matchTab === "match") hydrateMatchStatusPolling();
  void refreshAiAgentAccess({ redirect: true })
    .then(() => {
      if (S.route === "agent" && S.aiAgentAccessEnabled) return switchMineTab("agent", { force: true });
      return null;
    })
    .catch(() => {});
});

window.addEventListener("pagehide", (event) => {
  rememberVisiblePresenceTab(false);
  clearAgentApiKeyInputs(document);
  clearAiAgentPendingExecution();
  setAiAgentExecutionStatus(null);
  finishVoiceRecording(null, true);
  closeFlashViewer();
  flushPendingFlashAcknowledgements();
  closeChatMediaViewer();
  stopPresenceTimer();
  stopMessageSyncTimer();
  clearPeerMediaReconcile();
  if (!event.persisted) {
    stopMatchStatusPolling();
    closeMessageSyncChannel();
    revokeAllChatObjectUrls();
    S.imMediaRetryState.clear();
    S.imAudioSourceRefreshes.clear();
    S.imVoiceTranscriptLoading.clear();
    if (S.loginStage === "invite") {
      void fetch("/api/auth/invite/cancel", {
        method: "POST",
        credentials: "include",
        keepalive: true,
        headers: { "Content-Type": "application/json" },
        body: "{}",
      }).catch(() => {});
    }
  }
  if (S.authenticated) {
    const options = {
      method: "POST",
      credentials: "include",
      keepalive: true,
      headers: { "Content-Type": "application/json" },
    };
    if (!hasOtherVisiblePresenceTab()) {
      void fetch("/api/frontback", {
        ...options,
        body: JSON.stringify({ frontorback: "0" }),
      }).catch(() => {});
      if (S.serverHeartbeat) {
        void fetch("/api/heartbeat/stop", { ...options, body: "{}" }).catch(() => {});
      }
    }
    if (!event.persisted && !VOICE_MATCH_ENABLED && S.voiceMatchDisabledCleanupGeneration !== S.sessionGeneration) {
      void fetch("/api/match/voice/cancel", {
        ...options,
        body: JSON.stringify({ force_remote: true }),
      }).catch(() => {});
    } else if (VOICE_MATCH_ENABLED) {
      const voiceState = voiceMatchServerState();
      if (!event.persisted && !S.voiceMatchSession && voiceState.state !== "idle") {
        void fetch("/api/match/voice/cancel", { ...options, body: "{}" }).catch(() => {});
      } else if (!event.persisted && S.voiceMatchSession) {
        void fetch("/api/match/voice/finish", { ...options, body: "{}" }).catch(() => {});
      }
    }
  }
  if (VOICE_MATCH_ENABLED && !event.persisted && S.voiceMatchSession) {
    try {
      void S.voiceMatchSession.hungup?.();
    } catch {
      // Page is leaving; the SDK will also close its media tracks.
    }
  }
  if (VOICE_MATCH_ENABLED && !event.persisted && window.RongIMLib?.disconnect) {
    try {
      void window.RongIMLib.disconnect();
    } catch {
      // Page is leaving; no additional recovery is possible here.
    }
  }
  if (!event.persisted && S.chat && typeof S.chat.logout === "function") {
    try {
      void S.chat.logout();
    } catch {
      // Page is leaving; nothing else to do.
    }
  }
});

syncVisualViewport();
syncNavigationMode();

function setBootStatusText(text) {
  const status = $("boot-status-text");
  if (status) status.textContent = String(text || "正在恢复登录状态…");
}

function setSessionRecoveryMessage(text, { retryVisible = false } = {}) {
  const message = $("login-message");
  if (message) message.textContent = String(text || "");
  const retry = $("session-recovery-retry");
  if (retry) retry.classList.toggle("hide", !retryVisible);
}

function cancelBootSessionRecovery() {
  bootSessionRecoveryToken += 1;
  if (bootSessionRecoveryWake) bootSessionRecoveryWake();
  bootSessionRecoveryWake = null;
  const retry = $("session-recovery-retry");
  if (retry) retry.classList.add("hide");
}

function waitForBootSessionRecovery(delayMs, { retryOnOnline = true } = {}) {
  return new Promise((resolve) => {
    let settled = false;
    let timer = null;
    const finish = () => {
      if (settled) return;
      settled = true;
      if (timer !== null) clearTimeout(timer);
      if (retryOnOnline) window.removeEventListener("online", finish);
      if (bootSessionRecoveryWake === finish) bootSessionRecoveryWake = null;
      resolve();
    };
    bootSessionRecoveryWake = finish;
    if (Number.isFinite(delayMs) && delayMs >= 0) timer = setTimeout(finish, delayMs);
    if (retryOnOnline) window.addEventListener("online", finish, { once: true });
  });
}

function classifyBootSessionAttempt(result, error, transientFailures = 0) {
  const status = Number(result?.status || error?.status || 0);
  if (status === 401) return { resolved: true, transient: false };
  if (status === 200 && result?.data?.ok === true) {
    return { resolved: true, transient: false };
  }

  const backoff = BOOT_SESSION_RETRY_DELAYS_MS[
    Math.min(transientFailures, BOOT_SESSION_RETRY_DELAYS_MS.length - 1)
  ];
  const retryAfterMs = Math.max(0, Number(result?.retryAfterMs || error?.retryAfterMs || 0));
  if (status === 429) {
    const delayMs = Math.max(backoff, retryAfterMs || 10000);
    const seconds = Math.max(1, Math.ceil(delayMs / 1000));
    return {
      resolved: false,
      transient: true,
      retryOnOnline: true,
      delayMs,
      bootText: `登录状态恢复请求较频繁，将在 ${seconds} 秒后重试…`,
      loginText: `登录状态恢复请求较频繁，将在 ${seconds} 秒后自动重试。`,
    };
  }
  if (status === 408 || status === 425 || status >= 500) {
    return {
      resolved: false,
      transient: true,
      retryOnOnline: true,
      delayMs: Math.max(backoff, retryAfterMs),
      bootText: "服务暂时不可用，您可以先使用登录页面…",
      loginText:
        transientFailures >= 2
          ? "服务仍不可用，系统会继续在后台恢复登录状态。"
          : "服务暂时不可用，登录页面已先显示，系统会在后台恢复登录状态。",
    };
  }
  if (error instanceof ApiRequestError && ["offline", "network", "timeout"].includes(error.kind)) {
    const offline = error.kind === "offline";
    return {
      resolved: false,
      transient: true,
      retryOnOnline: true,
      delayMs: backoff,
      bootText: offline ? "网络连接不可用，您可以先使用登录页面…" : "网络连接不稳定，您可以先使用登录页面…",
      loginText: offline
        ? "网络连接不可用，联网后将自动恢复登录状态。"
        : "网络连接不稳定，系统会在后台恢复登录状态。",
    };
  }
  return {
    resolved: false,
    transient: false,
    retryOnOnline: false,
    delayMs: null,
    bootText: "服务响应异常，您可以先使用登录页面…",
    loginText: "服务响应异常，无法确认登录状态。请重新检查或联系管理员。",
  };
}

async function completeRestoredSession(data) {
  cancelBootSessionRecovery();
  S.sessionGeneration += 1;
  const sessionGeneration = S.sessionGeneration;
  S.authenticated = true;
  S.messagePolicyRefreshPromise = null;
  S.conversations = [];
  S.conversationRefreshPromise = null;
  S.conversationLastRefreshAt = 0;
  S.conversationNextRefreshAt = 0;
  S.conversationArchivePromise = null;
  S.conversationArchiveLoadedAt = 0;
  applyFeatureEnvelope(data);
  applyUser(data.user);
  await loadConversationPreference();
  if (!isCurrentAuthenticatedSession(sessionGeneration)) return;
  if (!VOICE_MATCH_ENABLED) void cleanupDisabledVoiceMatchQueue();
  showLogin(false);
  await refreshAiAgentAccess({ redirect: false });
  S.authenticatedServicesPending = true;
  const desired = hashRoute();
  go(isRouteAllowed(desired) ? desired : "nearby", { replace: !isRouteAllowed(desired), force: true });
}

async function restoreSessionAtBoot() {
  let result = null;
  let error = null;
  try {
    result = await api("/api/me", { authOptional: true, timeout: BOOT_SESSION_TIMEOUT_MS });
  } catch (caught) {
    error = caught;
  }
  const recovery = classifyBootSessionAttempt(result, error);
  if (recovery.resolved) return { ...result, recovery: null };
  setBootStatusText(recovery.bootText);
  return {
    status: Number(result?.status || error?.status || 0),
    data: result?.data || {},
    ok: false,
    recovery,
  };
}

async function recoverSessionAfterBoot(token, initialRecovery) {
  let transientFailures = 0;
  let recovery = initialRecovery;
  while (token === bootSessionRecoveryToken && !S.authenticated) {
    setSessionRecoveryMessage(recovery.loginText, { retryVisible: true });
    await waitForBootSessionRecovery(recovery.delayMs, {
      retryOnOnline: recovery.retryOnOnline,
    });
    if (token !== bootSessionRecoveryToken || S.authenticated) return;
    setSessionRecoveryMessage("正在重新检查登录状态…");
    let result = null;
    let error = null;
    try {
      result = await api("/api/me", { authOptional: true, timeout: BOOT_SESSION_TIMEOUT_MS });
    } catch (caught) {
      error = caught;
    }
    if (token !== bootSessionRecoveryToken || S.authenticated) return;
    const next = classifyBootSessionAttempt(result, error, transientFailures);
    if (next.resolved) {
      if (result?.status === 200 && result.data?.ok && result.data?.user?.logged_in) {
        await completeRestoredSession(result.data);
      } else {
        setSessionRecoveryMessage("");
      }
      return;
    }
    transientFailures += 1;
    recovery = next;
  }
}

$("session-recovery-retry")?.addEventListener("click", () => {
  setSessionRecoveryMessage("正在重新检查登录状态…");
  if (bootSessionRecoveryWake) bootSessionRecoveryWake();
});

(async function boot() {
  initLocalPerformanceMetrics();
  setLoginMode("password");
  buildNav();
  const { status, data, recovery } = await restoreSessionAtBoot();
  if (status === 200 && data.ok && data.user?.logged_in) {
    await completeRestoredSession(data);
    return;
  }
  scheduleDeferredFeatureLoad();
  S.authenticated = false;
  applyUser(null);
  showLogin(true, !recovery);
  if (recovery) {
    setSessionRecoveryMessage(recovery.loginText, { retryVisible: true });
    const recoveryToken = ++bootSessionRecoveryToken;
    void recoverSessionAfterBoot(recoveryToken, recovery);
  }
  if (!isRouteAllowed(hashRoute())) history.replaceState(null, "", "#/nearby");
})();
