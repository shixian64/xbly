const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

// Execute the real browser functions with deterministic network/DOM boundaries.
// No browser, credentials, upstream traffic, build step or third-party modules.
const root = path.resolve(__dirname, '..');
const app = fs.readFileSync(path.join(root, 'bbw_web/static/app.js'), 'utf8');
const delivery = fs.readFileSync(path.join(root, 'bbw_web/static/message-delivery.js'), 'utf8');
const admin = fs.readFileSync(path.join(root, 'bbw_web/static/admin.js'), 'utf8');
const iconSource = app.slice(app.indexOf("const UI_ICONS ="), app.indexOf("function navButton("));
const userCardSource = app.slice(app.indexOf("function userCard(item, options = {})"), app.indexOf("function formatSocialTime"));
const discoverySource = iconSource + "\n" + app.slice(app.indexOf("function normalizeDiscoveryTab(value)"), app.indexOf("async function pageMessages"));
function fn(source, name) {
  const match = new RegExp(`^(?:async )?function ${name}\\(`, 'm').exec(source);
  assert.ok(match, `Missing function ${name}`);
  const tail = source.slice(match.index);
  const end = /^}/m.exec(tail);
  assert.ok(end, `Missing closing brace for ${name}`);
  return tail.slice(0, end.index + 1);
}
function loadChatDelivery(ctx) {
  vm.runInContext(delivery, ctx);
  vm.runInContext([
    'isCurrentAuthenticatedSession', 'findChatMessageByClientMessageId',
    'applyChatSendMedia', 'handleChatSendFailure', 'sendRestChatMessage', 'usesTimMediaSdk',
    'chatWriteTransportResult', 'chatWriteRejection', 'canEditRejectedText',
  ].map((name) => fn(app, name)).join('\n'), ctx);
}
function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}
function response(status, body = '{}') {
  return { status, ok: status >= 200 && status < 300, headers: new Headers(), text: async () => body };
}
function appContext(fetch) {
  const state = { authenticated: true, sessionGeneration: 1, user: { uid: 'current-user' } };
  const context = {
    S: state, fetch, AbortController, DOMException, FormData, navigator: { onLine: true },
    setTimeout, clearTimeout, performanceClockNow: () => 0,
    performanceMetricPath: (value) => value, serverTimingAppDuration: () => null,
    roundedPerformanceMs: (value) => value, recordPerformanceMetric: () => {},
    VOICE_MATCH_ENABLED: false, cleanupIM: async () => {}, clearSensitiveBrowserStorage: async () => {},
  };
  for (const name of [
    'stopMatchStatusPolling', 'setAiAgentAccess', 'rememberVisiblePresenceTab', 'clearAllViewCaches',
    'finishVoiceRecording', 'resetMessageSession', 'revokeAllChatObjectUrls',
    'stopPresenceTimer', 'stopMessageSyncTimer', 'closeMessageSyncChannel',
    'disconnectMomentViewTracking', 'clearPeerMediaReconcile', 'clearMessageArchiveDeliveryState',
    'persistPendingFlashAcknowledgements', 'clearFlashAckDeliveryState', 'scrubAuthenticatedDom',
    'applyUser', 'showLogin', 'toast',
  ]) context[name] = () => {};
  vm.createContext(context);
  vm.runInContext(app.slice(app.indexOf('class AuthExpiredError'), app.indexOf('function archiveHash')), context);
  return context;
}
function adminContext(fetch) {
  const state = { authenticated: true, authGeneration: 1, requestControllers: new Set() };
  const context = {
    ADMIN_STATE: state, fetch, AbortController, FormData, setTimeout, clearTimeout,
    errorMessage: () => 'Request failed',
    handleAuthenticationExpired: () => { state.authenticated = false; state.authGeneration++; },
  };
  vm.createContext(context);
  vm.runInContext(admin.slice(admin.indexOf('class AdminApiError'), admin.indexOf('function element(')) + '\n' + fn(admin, 'adminApi'), context);
  return context;
}

for (const [label, create, call, generation] of [
  ['app', appContext, 'api', 'sessionGeneration'],
  ['admin', adminContext, 'adminApi', 'authGeneration'],
]) {
  test(`${label}: non-JSON 401 expires the current session`, async () => {
    const context = create(async () => response(401, '<html>Unauthorized</html>'));
    const state = context.S || context.ADMIN_STATE;
    await assert.rejects(context[call]('/api/private'), (error) => {
      assert.match(error.message, /登录已失效/);
      return true;
    });
    assert.equal(state.authenticated, false);
  });
  test(`${label}: late 401 cannot log out a newer session`, async () => {
    const pending = deferred();
    const context = create(() => pending.promise);
    const state = context.S || context.ADMIN_STATE;
    const request = context[call]('/api/private');
    state[generation]++;
    pending.resolve(response(401));
    await assert.rejects(request);
    assert.equal(state.authenticated, true);
    assert.equal(state[generation], 2);
  });
  test(`${label}: successful old-account body is rejected after account switch`, async () => {
    const body = deferred();
    const entered = deferred();
    const context = create(async () => ({ ...response(200), text: () => { entered.resolve(); return body.promise; } }));
    const state = context.S || context.ADMIN_STATE;
    const request = context[call]('/api/private');
    await entered.promise;
    state[generation]++;
    body.resolve('{"secret":"old-account-data"}');
    await assert.rejects(request);
    assert.equal(state.authenticated, true);
  });
  test(`${label}: valid success remains usable and malformed 200 remains an error`, async () => {
    const context = create(async () => response(200, '{"ok":true,"value":7}'));
    const result = await context[call]('/api/private');
    assert.equal((result.data || result).value, 7);
    context.fetch = async () => response(200, '<html>broken</html>');
    await assert.rejects(context[call]('/api/private'), /无法识别/);
  });
}

test('admin: optional unauthorized bootstrap returns null even for an HTML body', async () => {
  const context = adminContext(async () => response(401, '<html>Unauthorized</html>'));
  assert.equal(await context.adminApi('/api/admin/me', { authOptional: true }), null);
});

function listContext() {
  const pending = [];
  const nodes = new Map();
  const state = { authenticated: true, pageHidden: false, viewGeneration: 1, listRequestGenerations: {}, appliedFilters: {}, userPage: 1, invitePage: 1, auditPage: 1 };
  const context = {
    ADMIN_STATE: state, ADMIN_PAGE_LIMIT: 25,
    ADMIN_ENDPOINTS: { users: '/users', invites: '/invites', audits: '/audits' },
    URLSearchParams,
    FormData: class { constructor(form) { this.form = form; } get(key) { return this.form[key] || ''; } },
    $: (id) => {
      if (!nodes.has(id)) nodes.set(id, { value: '', textContent: '', replaceChildren() {}, rendered: null });
      return nodes.get(id);
    },
    adminApi: (url) => { const item = deferred(); pending.push({ ...item, url }); return item.promise; },
    renderLoading: (node) => { node.rendered = 'loading'; },
    renderTable: (node, columns, rows) => { node.rendered = rows; },
    renderError: (node, error) => { node.rendered = error.message; },
    renderPagination: (node, meta) => { node.rendered = meta; },
    resultSummaryText: (meta, count, filters) => filters,
    extractItems: (data) => data.items,
    markPageUpdated: () => {},
  };
  vm.createContext(context);
  const helpers = [
    'beginAdminListRequest', 'isCurrentAdminListRequest', 'firstValue', 'paginationMeta',
    'readAdminListPage', 'userIdentityCell', 'userPermissionCell', 'userMediaCell',
  ];
  const code = helpers.filter((name) => admin.includes(`function ${name}(`)).map((name) => fn(admin, name));
  vm.runInContext([...code, ...['queryString', 'loadUsers', 'loadInvites', 'loadAudits'].map((name) => fn(admin, name))].join('\n'), context);
  return { context, state, pending, nodes };
}
for (const [method, tableId, paginationId] of [
  ['loadUsers', 'admin-user-table', 'admin-user-pagination'],
  ['loadInvites', 'admin-invite-table', 'admin-invite-pagination'],
  ['loadAudits', 'admin-audit-table', 'admin-audit-pagination'],
]) {
  test(`admin ${method}: removing the last item returns to the last valid page without looping`, async () => {
    const { context, pending, nodes } = listContext();
    const refresh = context[method](5);
    pending[0].resolve({ items: [], total: 63, page: 5, limit: 25 });
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(pending.length, 2);
    assert.match(pending[1].url, /[?&]page=3(?:&|$)/);
    pending[1].resolve({ items: [{ id: 'restored' }], total: 63, page: 3, limit: 25 });
    await refresh;
    assert.equal(nodes.get(tableId).rendered[0].id, 'restored');
    assert.equal(nodes.get(paginationId).rendered.page, 3);
    const empty = context[method]();
    assert.match(pending[2].url, /[?&]page=3(?:&|$)/);
    pending[2].resolve({ items: [], total: 0, page: 3, limit: 25 });
    await empty;
    assert.equal(pending.length, 3);
    assert.equal(nodes.get(paginationId).rendered.page, 1);
  });
  for (const lateFailure of [false, true]) {
    test(`admin ${method}: old ${lateFailure ? 'error' : 'result'} cannot overwrite newer page`, async () => {
      const { context, pending, nodes } = listContext();
      const old = context[method](1);
      const current = context[method](2);
      pending[1].resolve({ items: [{ id: 'current' }] });
      await current;
      if (lateFailure) pending[0].reject(new Error('stale error'));
      else pending[0].resolve({ items: [{ id: 'old' }] });
      await old;
      assert.equal(nodes.get(tableId).rendered[0].id, 'current');
      assert.equal(nodes.get(paginationId).rendered.page, 2);
    });
  }
}

test('SDK receipts: switching account stops subsequent batches and cannot contaminate new receipt state', async () => {
  const firstBatch = deferred();
  let newSdkCalls = 0;
  const state = {
    authenticated: true, sessionGeneration: 1, imMode: 'sdk',
    chat: { sendMessageReadReceipt: () => firstBatch.promise },
    imMessages: Array.from({ length: 35 }, (_, index) => ({ id: `m${index}`, peer: 'peer', rawMessage: { id: index } })),
    sdkMessageReadReceiptPending: new Set(), sdkMessageReadReceiptReported: new Set(),
  };
  const context = {
    S: state, console, isVisibleActiveConversation: () => true,
    sdkMessageNeedsReadReceipt: () => true, messageIdentityKey: (entry) => entry.id,
    withTimeout: (promise) => promise,
  };
  vm.createContext(context);
  vm.runInContext(fn(app, 'isCurrentAuthenticatedSession') + '\n' + fn(app, 'reportSdkMessageReadReceipts'), context);
  const request = context.reportSdkMessageReadReceipts('peer');
  assert.equal(state.sdkMessageReadReceiptPending.size, 30);
  state.sessionGeneration++;
  state.chat = { sendMessageReadReceipt: async () => { newSdkCalls++; } };
  state.sdkMessageReadReceiptPending.clear();
  state.sdkMessageReadReceiptPending.add('m0');
  firstBatch.resolve();
  assert.equal(await request, false);
  assert.equal(newSdkCalls, 0);
  assert.equal(state.sdkMessageReadReceiptReported.size, 0);
  assert.equal(state.sdkMessageReadReceiptPending.has('m0'), true);
});

test('app: optional/credential 401 and permission 403 do not erase a valid session', async () => {
  const context = appContext(async () => response(401, '{"ok":false,"error":"bad credentials"}'));
  const optional = await context.api('/api/me', { authOptional: true });
  const credential = await context.api('/api/auth/login');
  assert.equal(optional.status, 401);
  assert.equal(credential.data.error, 'bad credentials');
  context.fetch = async () => response(403, '{"ok":false,"error":"access denied"}');
  assert.equal((await context.api('/api/private')).status, 403);
  assert.equal(context.S.authenticated, true);
  assert.equal(context.S.sessionGeneration, 1);
});

test('app: delayed expired-session cleanup must not erase a newly logged-in account', async () => {
  const cleanup = deferred();
  const context = appContext(async () => response(401));
  let storageClears = 0;
  context.cleanupIM = () => cleanup.promise;
  context.clearSensitiveBrowserStorage = async () => { storageClears++; };
  await assert.rejects(context.api('/api/private'));
  context.S.authenticated = true;
  context.S.sessionGeneration++;
  cleanup.resolve();
  await cleanup.promise;
  await Promise.resolve();
  assert.equal(storageClears, 0);
});

for (const switchSession of [false, true]) {
  test(`conversation read rollback ${switchSession ? 'does not affect a newer account with reused version' : 'restores unread on a current-session failure'}`, async () => {
    const report = deferred();
    let timerCallback;
    let recalculated = 0;
    const state = {
      authenticated: true, sessionGeneration: 1, conversationReadReportTimers: new Map(),
      conversationReadReportVersions: new Map(), readConversationPeers: new Map([['peer', 0]]),
      conversations: [{ peer: 'peer', unread_count: 0 }],
    };
    const context = {
      S: state, setTimeout: (callback) => { timerCallback = callback; return 1; }, clearTimeout: () => {},
      conversationReadSnapshot: peer => ({ peer }), reportConversationRead: () => report.promise,
      conversationPeer: (value) => value.peer, conversationUnreadCount: (value) => value.unread_count,
      recalculateUnreadTotal: () => { recalculated++; }, isVisibleActiveConversation: () => false,
    };
    vm.createContext(context);
    vm.runInContext(fn(app, 'isCurrentAuthenticatedSession') + '\n' + fn(app, 'scheduleConversationReadReport'), context);
    context.scheduleConversationReadReport('peer', 400, 3);
    const inflight = timerCallback();
    if (switchSession) {
      state.sessionGeneration++;
      state.conversationReadReportVersions.clear();
      state.conversationReadReportVersions.set('peer', 1);
      state.conversations = [{ peer: 'peer', unread_count: 0 }];
    }
    report.resolve(false);
    await inflight;
    assert.equal(state.conversations[0].unread_count, switchSession ? 0 : 3);
    assert.equal(recalculated, switchSession ? 0 : 1);
  });
}

const transcriptModule = import('data:text/javascript;base64,' +
  fs.readFileSync(path.join(root, 'bbw_web/static/chat-export.js')).toString('base64'));

function exportJob(read) {
  return {
    me: 'self', peer: 'peer', signal: new AbortController().signal,
    check() {}, progress() {}, read,
    createIndex: () => ({ size: 0, add() {}, ordered() { return []; } }),
  };
}

function csvPage(page, rows, has_more) {
  return { format: 'csv-page', peer: 'peer', page, columns: ['发送者', '内容'], rows, has_more };
}

test('chat export: protect formulas while preserving quotes, actual newlines and repeated messages', async () => {
  const { collectChatRecord } = await transcriptModule;
  const values = ['=1+1', '+SUM(1,2)', '-1+2', '@SUM(1,2)', '  =1+1', '\t=1+1', '\r=1+1', '正常, "内容"', 'line1\r\nline2', '收到', '收到'];
  const { blob, count } = await collectChatRecord(exportJob(async () =>
    csvPage(1, values.map(text => [text, text]), false)));
  assert.equal(count, values.length);
  assert.deepEqual([...new Uint8Array(await blob.slice(0, 3).arrayBuffer())], [239, 187, 191]);
  const text = await blob.text();
  for (const value of values.slice(0, 7)) assert.ok(text.includes('"\'' + value + '","\'' + value + '"'));
  assert.ok(text.includes('"正常, ""内容"""'));
  assert.ok(text.includes('"line1\r\nline2"'));
  assert.equal(text.match(/"收到","收到"/g).length, 2);
});

test('chat export: retry exactly the interrupted page and accept an empty terminal page', async () => {
  const { collectChatRecord } = await transcriptModule;
  const calls = [];
  const result = await collectChatRecord(exportJob(async (source, {page}) => {
    calls.push([source, page]);
    if (calls.length === 2) throw { status: 503, retryable: true, retryAfterMs: 1 };
    return csvPage(page, page < 3 ? [['人', '消息' + page]] : [], page < 3);
  }));
  assert.deepEqual(calls, [1, 2, 2, 3].map(n => ['legacy', n]));
  assert.equal(result.count, 2);
  assert.equal((await result.blob.text()).split('发送者').length, 2);
});

test('chat export: a temporary first-page outage cannot silently switch to a shorter source', async () => {
  const { collectChatRecord } = await transcriptModule;
  const calls = [];
  const job = exportJob(async (source, params) => {
    calls.push([source, params]);
    throw { status: 503, retryable: true, retryAfterMs: 1 };
  });
  await assert.rejects(collectChatRecord(job), /没有下载文件/);
  assert.deepEqual(calls, [['legacy', { page: 1 }], ['legacy', { page: 1 }]]);
});

test('chat export: cancelling a rate-limit wait stops the retry immediately', async () => {
  const { collectChatRecord } = await transcriptModule;
  const controller = new AbortController();
  const waiting = deferred();
  let calls = 0;
  const job = exportJob(async () => {
    calls++;
    throw { status: 429, retryable: true, retryAfterMs: 60000 };
  });
  job.signal = controller.signal;
  job.check = () => controller.signal.throwIfAborted();
  job.progress = text => waiting.resolve(text);
  const request = collectChatRecord(job);
  assert.match(await waiting.promise, /60 秒/);
  controller.abort();
  await assert.rejects(request, { name: 'AbortError' });
  assert.equal(calls, 1);
});

test('chat export: restore chronological order across descending legacy pages', async () => {
  const { collectChatRecord } = await transcriptModule;
  const job = exportJob(async (source, { page }) => ({
    ...csvPage(page, page === 1 ? [['1798691519123', '最新'], ['1798691519', '中间']] : [['1798691518', '最早']], page === 1),
    columns: ['时间', '内容'],
  }));
  const csv = await (await collectChatRecord(job)).blob.text();
  assert.ok(csv.indexOf('最早') < csv.indexOf('中间') && csv.indexOf('中间') < csv.indexOf('最新'));
});

test('chat export: TIM uses time, not incompatible per-sender sequences, to page the pair', async () => {
  const { collectChatRecord } = await transcriptModule;
  const calls = [], rows = [];
  const job = exportJob(async (source, params) => {
    calls.push([source, params]);
    if (source === 'legacy') return { format: 'history', peer: 'peer' };
    if (source === 'archive') return { data: { has_more: false }, rows: [] };
    const i = calls.length;
    return { data: { source: 'tim_rest', has_more: i < 4 }, rows: [{
      from: 'self', to: 'peer', direction: 'out', delivery: 'sent', kind: 'text',
      timestamp: 1798691520000 - 1000 * i, sequence: 100 * i,
    }] };
  });
  Object.assign(job, {
    createIndex: () => ({ get size() { return rows.length; }, add: r => rows.push(r), ordered: () => rows }),
    normalize: row => row, content: () => '测试', bounds: ([entry]) => entry,
  });
  assert.equal((await collectChatRecord(job)).count, 3);
  assert.deepEqual(calls.slice(1), [
    ['provider', {}], ['provider', { before: 1798691518 }], ['provider', { before: 1798691517 }], ['archive', {}],
  ]);
});

function jdExportJob(read) {
  return {
    ...exportJob(read), jd: true, hasArchive: true, normalize: row => ({ ...row }), content: row => row.text,
    bounds: entries => ({ sequence: Math.min(...entries.map(e => e.sequence)),
      timestamp: Math.min(...entries.map(e => e.timestamp)) }),
    createIndex() {
      const entries = new Map();
      return {
        get size() { return entries.size; },
        add(row) { if (!entries.has(row.id) || row.revoked) entries.set(row.id, row); },
        isRevoked(row) { return entries.get(row.id)?.revoked === true; },
        ordered: () => [...entries.values()].sort((a, b) => a.sequence - b.sequence),
      };
    },
  };
}
function jdExportPage(items, more, archive = false) {
  return { data: { has_more: more, ...(archive ? {} : { provider: 'jd-chat' }) },
    rows: items.map(([seq, ms, extra]) => ({ id: String(seq), sequence: seq, timestamp: 1800000000000 + ms,
      from: 'peer', to: 'self', delivery: 'sent', kind: 'text', text: '消息' + seq, ...extra })) };
}

test('chat export: a JD boundary must come from one message, not two clock-skewed rows', async () => {
  const { collectChatRecord } = await transcriptModule;
  const calls = [];
  const job = jdExportJob(async (source, params) => {
    if (source === 'archive') return jdExportPage([], false, true);
    calls.push(params);
    return !params.before ? jdExportPage([[9, 79], [8, 98], [10, 100]], true)
      : jdExportPage([[7, 70]], false);
  });
  assert.equal((await collectChatRecord(job)).count, 4);
  assert.deepEqual(calls, [{}, { before: 1800000000098, before_seq: 8 }]);
});

test('chat export: JD can retry a stalled sequence boundary by timestamp, never by skipping a millisecond', async () => {
  const { collectChatRecord } = await transcriptModule;
  const calls = [];
  const job = jdExportJob(async (source, params) => {
    if (source === 'archive') return jdExportPage([], false, true);
    calls.push(params);
    if (calls.length > 3) throw Error('cursor loop');
    return calls.length < 3 ? jdExportPage([[6, 80], [7, 80]], true) : jdExportPage([[5, 72]], false);
  });
  const file = await collectChatRecord(job);
  assert.equal(file.count, 3);
  assert.deepEqual(calls, [{}, { before: 1800000000080, before_seq: 6 }, { before: 1800000000080 }]);
});

test('chat export: 2830 rows plus a filtered next page resolve only by a matching short native lookahead', async () => {
  const { collectChatRecord } = await transcriptModule;
  const paths = [];
  const job = jdExportJob(async (source, params) => {
    if (source === 'archive') return jdExportPage([[1, 1], [2, 2]], false, true);
    paths.push(params);
    assert.ok(paths.length < 20);
    if (params.export_probe) {
      assert.equal(params.before_seq, 3);
      assert.equal(params.before, 1800000000003);
      const tail = jdExportPage([[2, 2], [1, 1]], false);
      return { ...tail, data: { ...tail.data, export_tail_verified: true, export_lookahead: 21 } };
    }
    const upper = params.before_seq || 2832;
    if (upper === 2) return { data: { history_verified: false, has_more: false }, rows: [] };
    const page = jdExportPage(Array.from({ length: Math.min(200, upper - 2) }, (_, i) =>
      [upper - 1 - i, upper - 1 - i]), true);
    page.data.export_lookahead = 21;
    return page;
  });
  const file = await collectChatRecord(job);
  assert.equal(file.count, 2831);
  assert.equal(file.archiveOnly, false);
  assert.equal(paths.length, 17);
});

test('chat export: fallback keeps a monotonic time cursor even when the next sequence is newer', async () => {
  const { collectChatRecord } = await transcriptModule;
  const paths = [];
  const job = jdExportJob(async (source, params) => {
    if (source === 'archive') return jdExportPage([], false, true);
    paths.push(params);
    if (paths.length === 1) return jdExportPage([[2, 90], [3, 95]], true);
    if (params.before_seq) return { data: { history_verified: false }, rows: [] };
    if (paths.length === 3) return jdExportPage([[5, 89], [6, 70]], true);
    assert.deepEqual(params, { before: 1800000000070 });
    return jdExportPage([[1, 66]], false);
  });
  assert.equal((await collectChatRecord(job)).count, 5);
  assert.equal(paths.length, 4);
});

test('chat export: a short overlap cannot close the history on another message, subject or missing proof', async () => {
  const { collectChatRecord } = await transcriptModule;
  for (const fault of ['id', 'peer', 'missing-proof', 'denied', 'empty']) {
    let calls = 0;
    const job = jdExportJob(async (source, params) => {
      assert.equal(source, 'provider');
      assert.ok(++calls < 5);
      if (!params.before) {
        const page = jdExportPage([[7, 70], [6, 60]], true);
        page.data.export_lookahead = 21;
        return page;
      }
      if (!params.export_probe) return { data: { history_verified: false }, rows: [] };
      if (fault === 'denied') throw Object.assign(new Error('denied'), { status: 403 });
      const tail = jdExportPage(fault === 'empty' ? [] : [[6, 60]], false);
      if (fault === 'id') tail.rows[0].id = 'other';
      if (fault === 'peer') tail.rows[0].from = 'foreign';
      tail.data.export_tail_verified = fault !== 'missing-proof';
      tail.data.export_lookahead = 21;
      return tail;
    });
    await assert.rejects(collectChatRecord(job), /没有下载文件|无权导出/);
    if (fault === 'denied') assert.equal(calls, 3);
  }
});

test('chat export: recover the interrupted page without starting over or mixing a partial file', async () => {
  const { collectChatRecord } = await transcriptModule;
  for (const action of ['retry', 'archive']) {
    const calls = [];
    const job = jdExportJob(async (source, params) => {
      calls.push([source, params]);
      if (source === 'archive') return jdExportPage([[1, 1], [4, 4, { text: '不可恢复' }]], false, true);
      if (!params.before) return jdExportPage([[4, 4, { revoked: true }], [5, 5]], true);
      if (calls.length < 6) throw { status: 502, retryable: true, retryAfterMs: 1 };
      return jdExportPage([[2, 2], [3, 3]], false);
    });
    let attempts = 0;
    job.recover = async info => {
      assert.equal(info.count, 2);
      assert.equal(info.canArchive, true);
      assert.equal(++attempts, 1);
      return action;
    };
    const file = await collectChatRecord(job);
    assert.equal(file.count, action === 'retry' ? 5 : 2);
    assert.equal(Boolean(file.archiveOnly), action === 'archive');
    assert.doesNotMatch(await file.blob.text(), /不可恢复/);
    assert.equal(calls.filter(([s, p]) => s === 'provider' && !p.before).length, 1);
    assert.equal(calls.at(-1)[0], 'archive');
  }
});

test('chat export: an authorization failure, repeated page or invalid boundary never yields a partial CSV', async () => {
  const { collectChatRecord } = await transcriptModule;
  for (const invalid of [
    { status: 403 }, { status: 401 }, { status: 502 }, csvPage(2, [['a', 'b']], true),
    csvPage(2, [], true), csvPage(3, [['a', 'z']], false),
    { ...csvPage(2, [['a', 'z']], false), peer: 'other' },
    { ...csvPage(2, [['a', 'z']], false), columns: ['不同', '列'] },
  ]) {
    const calls = [];
    const job = exportJob(async (source, { page }) => {
      calls.push([source, page]);
      if (page === 1) return csvPage(1, [['a', 'b']], true);
      if (invalid.status) throw invalid;
      if (page > 2) throw Error('unexpected loop');
      return invalid;
    });
    await assert.rejects(collectChatRecord(job), /没有下载文件|无权导出/);
    assert.deepEqual(calls, [['legacy', 1], ['legacy', 2]]);
  }
});

test('chat export: never trust an unverified provider page, a search window or a looping archive', async () => {
  const { collectChatRecord } = await transcriptModule;
  for (const broken of ['unverified', 'context', 'provider-loop', 'archive-loop', 'missing-cursor', 'missing-archive', 'denied']) {
    let calls = 0;
    const job = exportJob(async source => {
      if (++calls > 3) throw Error('unexpected loop');
      if (broken === 'denied') throw { status: 403 };
      if (broken === 'missing-archive' && source === 'archive') throw { status: 404 };
      const data = { provider: 'jd-chat', has_more: false };
      if (broken === 'unverified') data.history_verified = false;
      if (broken === 'context') data.context = true;
      if (broken === 'provider-loop' || source === 'archive') data.has_more = true;
      if (source === 'archive' && broken === 'archive-loop') data.next_cursor = 'same';
      return { data, rows: [{ from: 'self', to: 'peer', delivery: 'sent' }] };
    });
    Object.assign(job, { jd: true, hasArchive: true, normalize: row => row, bounds: () => ({ sequence: 10, timestamp: 1000 }) });
    await assert.rejects(collectChatRecord(job), /没有下载文件|无权导出/);
    // One timestamp probe after a stuck sequence; a second stall is fatal.
    assert.equal(calls, { 'archive-loop': 3, 'missing-cursor': 2, 'missing-archive': 2, 'provider-loop': 3 }[broken] || 1);
  }
});

for (const [label, create, call, generation] of [
  ['app', appContext, 'api', 'sessionGeneration'],
  ['admin', adminContext, 'adminApi', 'authGeneration'],
]) {
  test(`${label}: stale network failure is classified as session cancellation, not a new-account error`, async () => {
    const pending = deferred();
    const context = create(() => pending.promise);
    const state = context.S || context.ADMIN_STATE;
    const request = context[call]('/api/private');
    state[generation]++;
    pending.reject(new Error('stale network failure'));
    await assert.rejects(request, (error) => {
      if (label === 'app') assert.equal(error.name, 'AbortError');
      else assert.match(error.message, /会话已变更/);
      return true;
    });
    assert.equal(state.authenticated, true);
  });
}

test('SDK receipts: a current visible conversation sends every batch once', async () => {
  const batches = [];
  const state = {
    authenticated: true, sessionGeneration: 1, imMode: 'sdk',
    chat: { sendMessageReadReceipt: async (batch) => { batches.push(batch); } },
    imMessages: Array.from({ length: 35 }, (_, index) => ({ id: `m${index}`, peer: 'peer', rawMessage: { id: index } })),
    sdkMessageReadReceiptPending: new Set(), sdkMessageReadReceiptReported: new Set(),
  };
  const context = {
    S: state, console, isVisibleActiveConversation: () => true,
    sdkMessageNeedsReadReceipt: () => true, messageIdentityKey: (entry) => entry.id,
    withTimeout: (promise) => promise,
  };
  vm.createContext(context);
  vm.runInContext(fn(app, 'isCurrentAuthenticatedSession') + '\n' + fn(app, 'reportSdkMessageReadReceipts'), context);
  assert.equal(await context.reportSdkMessageReadReceipts('peer'), true);
  assert.equal(batches.length, 2);
  assert.equal(batches[0].length, 30);
  assert.equal(batches[1].length, 5);
  assert.equal(state.sdkMessageReadReceiptPending.size, 0);
  assert.equal(state.sdkMessageReadReceiptReported.size, 35);
  assert.equal(await context.reportSdkMessageReadReceipts('peer'), true);
  assert.equal(batches.length, 2);
});

function flashStorageContext() {
  const values = new Map();
  const preferences = [];
  let handler;
  let drainCalls = 0;
  const context = {
    S: {
      authenticated: true, user: { uid: 'account-a' }, showAllConversations: false,
      flashAckAccount: 'account-a', flashAckPending: new Map(), flashAckDrainTimer: null,
    },
    FLASH_ACK_STORAGE_PREFIX: 'bbw:im:flash-acks:',
    CONVERSATION_SHOW_ALL_STORAGE_PREFIX: 'bbw:im:show-all-conversations:',
    FLASH_ACK_LOCAL_RETENTION_MS: 10 * 60 * 1000,
    clearTimeout,
    localStorage: {
      getItem: (key) => values.get(key) || null,
      setItem: (key, value) => values.set(key, value),
      removeItem: (key) => values.delete(key),
    },
    window: { addEventListener: (event, callback) => { assert.equal(event, 'storage'); handler = callback; } },
    scheduleFlashAckDrain: () => { drainCalls++; },
    setShowAllConversations: async (enabled, options) => { preferences.push({ enabled, options }); },
  };
  vm.createContext(context);
  const functions = [
    'archiveHash', 'messageSyncAccountId', 'conversationPreferenceStorageKey', 'noticePreferenceKey',
    'systemNoticeEnabled', 'clearSystemNotice', 'flashAckStorageKey',
    'normalizeStoredFlashAcknowledgements', 'persistPendingFlashAcknowledgements', 'syncFlashAckAccount',
  ].map((name) => fn(app, name));
  const start = app.indexOf('window.addEventListener("storage",');
  assert.ok(start >= 0);
  const end = app.indexOf('\ndocument.addEventListener("visibilitychange",', start);
  assert.ok(end > start);
  vm.runInContext(functions.join('\n') + '\n' + app.slice(start, end), context);
  return { context, values, preferences, emit: (event) => handler(event), drains: () => drainCalls };
}

test('flash storage event: same-account acknowledgement merges without discarding memory-only retries', () => {
  const { context, values, emit, drains } = flashStorageContext();
  const now = Date.now();
  context.S.flashAckPending.set('memory-only', { id: 'memory-only', viewedAt: now });
  const key = context.flashAckStorageKey();
  values.set(key, JSON.stringify({ items: [{ id: 'other-tab-photo', viewedAt: now }] }));
  emit({ key });
  assert.equal(context.S.flashAckPending.has('other-tab-photo'), true);
  assert.equal(context.S.flashAckPending.has('memory-only'), true);
  assert.equal(drains(), 1);
  const persisted = JSON.parse(values.get(key)).items.map((item) => item.id).sort();
  assert.deepEqual(persisted, ['memory-only', 'other-tab-photo']);
});

test('flash storage event: other accounts and unrelated keys cannot enqueue acknowledgements', () => {
  const { context, values, emit, drains } = flashStorageContext();
  const otherKey = context.flashAckStorageKey('account-b');
  values.set(otherKey, JSON.stringify({ items: [{ id: 'private-other-account', viewedAt: Date.now() }] }));
  emit({ key: otherKey });
  emit({ key: 'unrelated-key' });
  assert.equal(context.S.flashAckPending.size, 0);
  assert.equal(drains(), 0);
});

test('flash storage event: storage clear and logged-out events are ignored safely', () => {
  const { context, emit, drains } = flashStorageContext();
  assert.doesNotThrow(() => emit({ key: null }));
  context.S.authenticated = false;
  emit({ key: context.flashAckStorageKey() });
  assert.equal(drains(), 0);
});

test('flash storage event: account switch ignores prior account then restores only the current account', () => {
  const { context, values, emit, drains } = flashStorageContext();
  const oldKey = context.flashAckStorageKey();
  context.S.flashAckPending.set('old-account', { id: 'old-account', viewedAt: Date.now() });
  context.S.user = { uid: 'account-b' };
  emit({ key: oldKey });
  assert.equal(drains(), 0);
  const currentKey = context.flashAckStorageKey();
  values.set(currentKey, JSON.stringify({ items: [{ id: 'new-account', viewedAt: Date.now() }] }));
  emit({ key: currentKey });
  assert.equal(context.S.flashAckAccount, 'account-b');
  assert.deepEqual([...context.S.flashAckPending.keys()], ['new-account']);
  assert.equal(drains(), 1);
});

test('storage event: switching off reminders in another tab clears only the current account notice', () => {
  const { context, emit, preferences, drains } = flashStorageContext();
  let closed = 0, refreshes = 0, rescheduled = 0;
  context.document = { hidden: true };
  context.S.route = "settings";
  context.S.systemNotice = { popup: {close: () => { closed++; }} };
  context.refreshMessageReminderSetting = () => { refreshes++; };
  context.startBackgroundMessageKeepaliveTimer = () => { rescheduled++; };
  emit({key: context.noticePreferenceKey() + "-other", newValue: "false"});
  assert.equal(closed, 0);
  emit({key: context.noticePreferenceKey(), newValue: "false"});
  assert.equal(closed, 1);
  assert.equal(context.S.systemNotice, null);
  assert.equal(refreshes, 1);
  assert.equal(rescheduled, 1);
  assert.equal(preferences.length, 0);
  assert.equal(drains(), 0);
});

test('storage event: conversation preference uses its separate account key without flashing an ACK', () => {
  const { context, preferences, emit, drains } = flashStorageContext();
  emit({ key: context.conversationPreferenceStorageKey(), newValue: 'true' });
  emit({ key: context.conversationPreferenceStorageKey('account-b'), newValue: 'true' });
  assert.equal(preferences.length, 1);
  assert.equal(preferences[0].enabled, true);
  assert.equal(preferences[0].options.persistRemote, false);
  assert.equal(preferences[0].options.notify, false);
  assert.equal(drains(), 0);
});

function jdLiveContext(call) {
  const rendered = new Map();
  let refreshes = 0;
  const state = {
    authenticated: true, sessionGeneration: 1, messagePolicyReady: true, messagePolicyGeneration: 1,
    jdLiveCursor: '', jdLivePollPromise: null, jdLiveNextPollAt: 0, jdLiveConnected: false,
    jdLiveGap: false, jdLiveGeneration: 0, user: { uid: '42' },
    imHistoryGapPeers: new Map(), imHistoryRepairs: new Map(), imMessageLoadingPeers: new Set(),
    imMessageLoadedPeers: new Set(), imMessagePendingForcePeers: new Set(),
    imPeerReceiptTimes: new Map(),
    imMessages: [], conversations: [], readConversationPeers: new Map(), activePeer: '9',
  };
  const allowed = new Set(['9']);
  const context = {
    S: state, document: { hidden: false }, Date, Promise, setTimeout, clearTimeout,
    latestLoadedPeerMessageSequence: peer => Math.max(0, ...state.imMessages.filter(m => m.peer === peer).map(m => Number(m.sequence || 0))),
    refreshConversationSummary: async () => [],
    markLocalMessageRevoked: entry => Object.assign(entry, {revoked: true, recalledText: entry.text, text: ''}),
    dismissIncomingMessageNotice: () => {},
    api: call, isCurrentAuthenticatedSession: generation => state.authenticated && state.sessionGeneration === generation,
    messageSyncAccountId: () => state.user.uid,
    canStartPrivateChat: peer => allowed.has(peer),
    timMessageEntry: (raw, peer, me) => ({ ...raw, peer, id: raw.message_id || raw.id,
      text: raw.text, type: raw.from === me ? 'mine' : '', timestamp: raw.timestamp }),
    messagesReferToSameMessage: (a, b) => a.id === b.id || Boolean(a.client_message_id && a.client_message_id === b.client_message_id),
    isVisibleActiveConversation: peer => peer === state.activePeer,
    announceChatUpdate: () => {},
    markConversationRead: peer => state.readConversationPeers.set(peer, Date.now()),
    ensureConversationForPeer: peer => {
      let conversation = state.conversations.find(item => item.peer_id === peer);
      if (!conversation) { conversation = { peer_id: peer, unread_count: 0 }; state.conversations.push(conversation); }
      return conversation;
    },
    mergeJdLiveBatch: (peer, entries) => {
      const inserted = new Set();
      for (const entry of entries) {
        const index = state.imMessages.findIndex(item => item.peer === peer && context.messagesReferToSameMessage(item, entry));
        if (index < 0) {
          state.imMessages.push(entry);
          inserted.add(entry);
        } else state.imMessages[index] = entry;
        if (peer === state.activePeer) rendered.set(entry.id, entry.text);
      }
      return inserted;
    },
    conversationUnreadCount: conversation => Number(conversation.unread_count || 0),
    updateConversationPreviewFromMessages: peer => {
      const conversation = state.conversations.find(item => item.peer_id === peer);
      const latest = state.imMessages.filter(item => item.peer === peer).at(-1);
      if (latest) conversation.last_message = latest.text;
    },
    invalidateChatAssistSuggestion: () => {}, scheduleChatAssistRefresh: () => {},
    conversationTimestamp: item => Number(item.timestamp || 0), recalculateUnreadTotal: () => {},
    refreshMessageConversationRegion: () => { refreshes++; }, updateImConnectionStatus: () => {},
  };
  vm.createContext(context);
  vm.runInContext(['conversationDisplaySequence', 'compareConversationListOrder', 'conversationPreviewTimestamp',
    'conversationSequenceValue', 'conversationActivitySequence', 'isJdConversationRevisionItem', 'conversationPreviewSequence',
    'conversationUnreadAuthoritative', 'noteHistoryGap', 'resetJdLiveMessages', 'applyJdLiveMessages', 'applyJdLiveControls',
    'cancelWithdrawnNotice', 'messageTimestampMs', 'chatMessageAwaitingDelivery', 'pollJdLiveMessages'].map(name => fn(app, name)).join('\n'), context);
  return { context, state, allowed, rendered, refreshes: () => refreshes };
}
function liveMessage(overrides = {}) {
  return { id: 'jd-1', message_id: 'jd-1', from: '9', to: '42', text: 'Live message', timestamp: Date.now(), ...overrides };
}

function summaryHarness(storage = new Map()) {
  const { state, context } = jdLiveContext();
  Object.assign(state, {
    activePeer: '', readConversationAccount: '', readConversationSequences: new Map(),
    conversationAuthorityProvider: 'jd-chat', dismissedConversationPeers: new Map(),
  });
  Object.assign(context, {
    CONVERSATION_READ_LIMIT: 1000, conversationInSelectedRange: () => true,
    conversationPeer: item => item?.peer_id || '',
    localStorage: { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value) },
    preserveConversationDisplayName: item => item, preserveConversationAvatar: item => item,
    finalizeConversationProfileResolution: item => item, applyCachedConversationProfile: item => item,
    compareMessageOrder: (a, b) => a.sequence - b.sequence || a.timestamp - b.timestamp,
    messagePreview: entry => entry.revoked ? '[消息已撤回]' : entry.text,
    conversationReadReceiptReports: () => [],
  });
  vm.runInContext([
    app.slice(app.indexOf('function isC2CConversation('), app.indexOf('function applyCachedConversationProfile(')),
    app.slice(app.indexOf('function readConversationStorageKey('), app.indexOf('const INCOMING_NOTIFIED_PEER_LIMIT')),
    app.slice(app.indexOf('const JD_UUID_MESSAGE_KEY_RE'), app.indexOf('function effectiveJdMessageSequence(')),
    fn(app, 'isJdOnlyRead'), fn(app, 'conversationReadSnapshot'), fn(app, 'updateConversationPreviewFromMessages'),
    fn(app, 'applyJdLiveControls'),
  ].join('\n'), context);
  context.syncReadConversationAccount();
  const row = (n, count, extra = {}) => ({
    source: 'jd_chat', provider: 'jd-chat', peer_id: '9', message_id: 'msg-' + n,
    activity_sequence: n, preview_sequence: n, timestamp: 1800000000000 + n,
    preview_timestamp: 1800000000000 + n, last_message: 'message ' + n,
    preview_authoritative: true, unread_authoritative: true, unread_count: count,
    unread_observed_at: 1800000000500, ...extra,
  });
  const deliver = (...seqs) => context.applyJdLiveMessages(seqs.map(n => liveMessage({
    id: 'msg-' + n, message_id: 'msg-' + n, sequence: n, text: 'message ' + n,
    timestamp: 1800000000000 + n, source: 'jd_chat', provider: 'jd-chat',
  })));
  const receive = (...items) => {
    state.conversations = context.mergeConversationSources(items, state.conversations);
    return state.conversations[0];
  };
  return { state, context, receive, deliver, row };
}

test('conversation refresh: rebase only distinct live deliveries beyond the summary', () => {
  for (const first of [true, false]) {
    const { row, receive, deliver, state } = summaryHarness();
    if (first) receive(row(81, 2));
    deliver(81, 82, 82, 83);
    if (!first) receive(row(81, 2));
    assert.equal(state.conversations[0].unread_count, 4);
    assert.equal(receive(row(82, 3)).unread_count, 4);
    assert.equal(receive(row(81, 6, { unread_observed_at: 1800000099999 })).unread_count, 4);
    assert.equal(receive(row(83, 0)).unread_count, 0);
    assert.equal(receive(row(82, 2, { timestamp: 1800000030000 })).unread_count, 0);
    assert.equal(state.readConversationSequences.get('9'), 83);
    deliver(83, 84);
    assert.equal(state.conversations[0].unread_count, 1);
    assert.equal(receive(row(83, 3)).unread_count, 1);
  }
});

test('conversation refresh: a cache may fill a verified newer preview but cannot advance a read', () => {
  const { row, receive, deliver, state, context } = summaryHarness();
  receive(row(80, 0));
  const legacy = { source: 'archive', provider: 'tim', unread_authoritative: false };
  const stale = row(950001, 0, { ...legacy, timestamp: 1800000000001, preview_timestamp: 1800000000001 });
  assert.equal(receive(stale).last_message, 'message 80');
  assert.equal(receive(row(79, 0, { ...legacy, preview_sequence: '', preview_timestamp: 1800000900000 })).last_message, 'message 80');
  const recent = receive(row(81, 0, { ...legacy, preview_provider: 'jd-chat' }));
  assert.equal(recent.last_message, 'message 81');
  assert.equal(state.readConversationSequences.get('9'), 80);
  deliver(81);
  assert.equal(state.conversations[0].unread_count, 1);
  state.imMessages.push({ source: 'archive', peer: '9', provider: 'tim', id: 'compat', sequence: 950001 });
  assert.equal(context.conversationReadSnapshot('9').read_sequence, 81);
});

test('conversation refresh: confirmed sequence-only reads survive reload, missing counters do not become reads', () => {
  const storage = new Map();
  const { row, receive, state } = summaryHarness(storage);
  receive(row(81, 0));
  receive(row(82, 0, { unread_authoritative: false }));
  assert.equal(state.readConversationSequences.get('9'), 81);
  const restored = summaryHarness(storage);
  assert.equal(restored.state.readConversationSequences.get('9'), 81);
  assert.equal(restored.receive(row(81, 3)).unread_count, 0);
  assert.equal(restored.receive(row(82, 1, { timestamp: 1799999800000 })).unread_count, 1);
});

test('conversation refresh: a missing count cannot consume a delivery or erase earlier unread messages', () => {
  for (const previous of [0, 2]) {
    const { row, receive, deliver, state } = summaryHarness();
    receive(row(81, previous));
    if (!previous) state.readConversationPeers.set('9', 1800000100000);
    receive(row(82, 0, { unread_authoritative: false }));
    assert.equal(state.conversations[0].unread_count, previous);
    deliver(82, 82);
    assert.equal(state.conversations[0].unread_count, previous + 1);
    assert.equal(receive(row(82, previous + 1)).unread_count, previous + 1);
  }
});

test('conversation refresh: a recall control can correct an unopened row without touching a newer preview', () => {
  const { row, receive, state, context } = summaryHarness();
  const control = { revoked_messages: [{ peer: '9', message_id: 'msg-82' }] };
  receive(row(82, 0));
  context.applyJdLiveControls(control);
  assert.equal(state.conversations[0].last_message, '消息已撤回');
  assert.equal(receive(row(82, 0)).last_message, '消息已撤回');
  receive(row(83, 1));
  context.applyJdLiveControls(control);
  assert.equal(state.conversations[0].last_message, 'message 83');
});

test('conversation refresh: an old replay or delayed history cannot undo a recall or a later reply', () => {
  const { row, receive, state, context, deliver } = summaryHarness();
  receive(row(82, 0, { preview_revoked: true, last_message: '对方撤回了一条消息' }));
  deliver(82);
  assert.equal(receive(row(82, 0)).last_message, '对方撤回了一条消息');
  state.imMessageLoadedPeers = new Set(['9']);
  context.updateConversationPreviewFromMessages('9');
  assert.equal(state.conversations[0].last_message, '对方撤回了一条消息');
  receive(row(83, 0, { activity_sequence: '', preview_sequence: '' }));
  context.updateConversationPreviewFromMessages('9');
  assert.equal(state.conversations[0].last_message, 'message 83');
});

test('JD live: an incoming message renders and creates a conversation without HTTP history or TIM', async () => {
  const calls = [];
  const h = jdLiveContext(async url => {
    calls.push(url);
    return { ok: true, data: { ok: true, connected: true, cursor: 'epoch:1', items: [liveMessage()] } };
  });
  assert.equal(await h.context.pollJdLiveMessages(), true);
  assert.equal(h.rendered.get('jd-1'), 'Live message');
  assert.equal(h.state.conversations[0].last_message, 'Live message');
  assert.equal(h.state.jdLiveCursor, 'epoch:1');
  assert.equal(h.state.jdLiveConnected, true);
  assert.equal(h.refreshes(), 1);
  assert.equal(calls.length, 1);
  assert.match(calls[0], /^\/api\/im\/live\?/);
});

test('JD live: replay merges once and cannot double-increment unread', () => {
  const h = jdLiveContext();
  h.state.activePeer = '';
  h.context.applyJdLiveMessages([liveMessage()]);
  h.context.applyJdLiveMessages([liveMessage()]);
  assert.equal(h.state.imMessages.length, 1);
  assert.equal(h.state.conversations[0].unread_count, 1);
});

test('JD live: blocked/unauthorized peers and foreign account pairs cannot render', () => {
  const h = jdLiveContext();
  h.allowed.clear();
  h.context.applyJdLiveMessages([liveMessage(), liveMessage({ from: '7', to: '8' })]);
  assert.equal(h.state.imMessages.length, 0);
  assert.equal(h.state.conversations.length, 0);
  assert.equal(h.rendered.size, 0);
});

test('JD live: an outgoing echo reconciles the optimistic client identity', () => {
  const h = jdLiveContext();
  h.state.imMessages.push({ id: 'local-1', client_message_id: 'client-1', peer: '9', text: 'Live message' });
  h.context.applyJdLiveMessages([liveMessage({ from: '42', to: '9', client_message_id: 'client-1' })]);
  assert.equal(h.state.imMessages.length, 1);
  assert.equal(h.state.imMessages[0].id, 'jd-1');
  assert.equal(h.state.conversations[0].unread_count, 0);
});

for (const change of ['account', 'policy', 'logout']) {
  test(`JD live: a late response after ${change} cannot show messages or advance the cursor`, async () => {
    const pending = deferred();
    const h = jdLiveContext(() => pending.promise);
    const poll = h.context.pollJdLiveMessages();
    if (change === 'account') { h.state.user.uid = '7'; h.state.sessionGeneration++; }
    if (change === 'policy') h.state.messagePolicyGeneration++;
    if (change === 'logout') h.context.resetJdLiveMessages();
    pending.resolve({ ok: true, data: { ok: true, connected: true, cursor: 'private-old-cursor', items: [liveMessage()] } });
    assert.equal(await poll, false);
    assert.equal(h.state.imMessages.length, 0);
    assert.equal(h.state.jdLiveCursor, '');
    assert.equal(h.state.jdLiveConnected, false);
  });
}

test('JD live: archive/network failure retains cursor and backs off', async () => {
  const h = jdLiveContext(async () => ({ ok: false, data: { ok: false, code: 'JD_LIVE_UNAVAILABLE' } }));
  h.state.jdLiveCursor = 'previous';
  assert.equal(await h.context.pollJdLiveMessages(), false);
  assert.equal(h.state.jdLiveCursor, 'previous');
  assert.equal(h.state.imMessages.length, 0);
  assert.ok(h.state.jdLiveNextPollAt > Date.now() + 10000);
});

test('JD live: concurrent cycles share one request; hidden/policy-unready pages do not poll', async () => {
  const pending = deferred();
  let calls = 0;
  const h = jdLiveContext(() => { calls++; return pending.promise; });
  const first = h.context.pollJdLiveMessages();
  const second = h.context.pollJdLiveMessages({ force: true });
  assert.equal(first, second);
  assert.equal(calls, 1);
  pending.resolve({ ok: true, data: { ok: true, cursor: '', items: [] } });
  await first;
  h.context.document.hidden = true;
  await h.context.pollJdLiveMessages({ force: true });
  h.context.document.hidden = false;
  h.state.messagePolicyReady = false;
  await h.context.pollJdLiveMessages({ force: true });
  assert.equal(calls, 1);
});


test('JD live: active conversation marks incoming live message read', () => {
  const h = jdLiveContext();
  const markedPeers = [];
  h.context.markConversationRead = peer => {
    markedPeers.push(peer);
    h.state.readConversationPeers.set(peer, Date.now());
  };
  h.state.activePeer = '9';
  h.context.applyJdLiveMessages([liveMessage({ id: 'jd-active-1', message_id: 'jd-active-1', timestamp: 1795585300000 })]);
  assert.deepEqual(markedPeers, ['9']);
  assert.equal(h.state.conversations[0].unread_count, 0);

  // Inactive peer clears stale read watermark and increments unread
  h.state.activePeer = '';
  h.state.readConversationPeers.set('9', 1795585300000);
  h.context.applyJdLiveMessages([liveMessage({ id: 'jd-inactive-2', message_id: 'jd-inactive-2', timestamp: 1795585310000 })]);
  assert.equal(h.state.readConversationPeers.has('9'), false);
  assert.equal(h.state.conversations[0].unread_count, 1);
});

test('JD live: incoming message notifies only after initial live cursor is established', () => {
  const h = jdLiveContext();
  const notices = [];
  h.context.notifyIncomingMessage = payload => {
    notices.push(payload);
    return true;
  };
  h.state.activePeer = '';
  h.state.jdLiveCursor = '';
  h.context.applyJdLiveMessages([liveMessage({ id: 'jd-cold-1', message_id: 'jd-cold-1', text: 'Cold replay' })]);
  assert.equal(notices.length, 0);

  h.state.jdLiveCursor = 'cursor-1';
  h.context.applyJdLiveMessages([liveMessage({ id: 'jd-live-2', message_id: 'jd-live-2', text: 'Realtime hello' })]);
  assert.equal(notices.length, 1);
  assert.equal(notices[0].peer, '9');
  assert.equal(notices[0].preview, 'Realtime hello');

  // Replaying the same message or receiving on the visible active conversation must not re-notify
  h.context.applyJdLiveMessages([liveMessage({ id: 'jd-live-2', message_id: 'jd-live-2', text: 'Realtime hello' })]);
  h.state.activePeer = '9';
  h.state.route = 'msg';
  const spoken = [];
  h.context.announceChatUpdate = (peer, label) => spoken.push({peer, label});
  const batch = [3, 4].map(sequence => liveMessage({
    id: 'jd-live-' + sequence, message_id: 'jd-live-' + sequence, text: 'In active chat',
    sequence, timestamp: Date.now() + sequence,
  }));
  h.context.applyJdLiveMessages(batch);
  h.context.applyJdLiveMessages(batch);
  assert.equal(notices.length, 1);
  assert.deepEqual(spoken, [{peer: '9', label: '收到 2 条新消息'}]);
});

test('JD live: drain a cold backlog without silencing genuinely new arrivals on its last page', async () => {
  const events = [1, 2, 3].map(sequence => liveMessage({
    sequence, id: "jd-" + sequence, message_id: "jd-" + sequence, timestamp: 1800000000000 + sequence,
  }));
  const pages = [
    { cursor: "epoch:1", tail: 2, live_positions: [1], has_more: true, items: events.slice(0, 1) },
    { cursor: "epoch:3", tail: 3, live_positions: [2, 3], has_more: false, items: events.slice(1) },
  ];
  const notices = [];
  const h = jdLiveContext(async () => ({ok: true, data: {ok: true, connected: true, ...pages.shift()}}));
  h.state.activePeer = '';
  h.context.notifyIncomingMessage = row => notices.push(row.sequence);
  let drain;
  h.context.setTimeout = callback => { drain = callback; return 1; };
  assert.equal(await h.context.pollJdLiveMessages(), true);
  assert.deepEqual(notices, []);
  h.state.jdLiveNextPollAt = 0;
  drain();
  assert.equal(await h.state.jdLivePollPromise, true);
  assert.deepEqual(notices, [3]);
  assert.equal(h.state.conversations[0].unread_count, 3);
  assert.equal(h.state.jdLiveDrainTimer, null);
  assert.equal(h.state.jdLiveReplayThrough, 0);
});

test('JD live: bounded continuation requires cursor progress, a current session and a visible tab', async () => {
  for (const mode of ['unchanged', 'hidden', 'session', 'steady']) {
    let calls = 0;
    const queue = [];
    const h = jdLiveContext(async () => {
      calls++;
      return {ok: true, data: {ok: true, connected: true, has_more: true, cursor: 'e:1',
        control_cursor: 'e:' + (mode === 'unchanged' ? 1 : calls + 1), items: []}};
    });
    h.state.jdLiveCursor = h.state.jdLiveControlCursor = 'e:1';
    h.context.setTimeout = cb => queue.push(cb);
    await h.context.pollJdLiveMessages();
    assert.equal(queue.length, mode === 'unchanged' ? 0 : 1);
    if (mode === 'session') h.state.sessionGeneration++;
    if (mode === 'hidden') h.context.document.hidden = true;
    for (let n = 0; n < 6 && queue.length; n++) {
      h.state.jdLiveNextPollAt = 0;
      queue.shift()();
      await h.state.jdLivePollPromise;
    }
    assert.equal(calls, mode === 'steady' ? 4 : 1, mode);
    assert.equal(queue.length, 0);
  }
});

test('JD live: Retry-After survives forced resume and expires normally', async () => {
  let now = 100000, calls = 0;
  const h = jdLiveContext(async () => {
    calls++;
    return {ok: false, status: 429, data: {ok: false}, retryAfterMs: 30000};
  });
  h.context.Date = {now: () => now};
  await h.context.pollJdLiveMessages();
  now += 29000;
  await h.context.pollJdLiveMessages({force: true});
  assert.equal(calls, 1);
  now += 1000;
  await h.context.pollJdLiveMessages({force: true});
  assert.equal(calls, 2);
});

test('JD live: same-epoch overflow fences reads before merging and queues repair behind in-flight history', async () => {
  const h = jdLiveContext(async () => ({ok: true, data: {
    ok: true, gap: true, cursor_gap: true, cursor: 'epoch:60', connected: true,
    items: [liveMessage({sequence: 60})],
  }}));
  Object.assign(h.state, {route: 'msg', jdLiveConnected: true, jdLiveGap: true, jdLiveCursor: 'epoch:1'});
  h.state.imMessageLoadingPeers.add('9');
  assert.equal(await h.context.pollJdLiveMessages(), true);
  assert.equal(h.state.imHistoryGapPeers.has('9'), true);
  assert.equal(h.state.imHistoryRepairs.get('9').sequence, 60);
  assert.equal(h.state.imMessagePendingForcePeers.has('9'), true);
  assert.equal(h.state.readConversationPeers.has('9'), false);
  assert.equal(h.state.conversations[0].unread_count, 1);
});

test('JD live: delayed receipts do not read newer or unsent messages or redraw an unrelated conversation', () => {
  const h = jdLiveContext();
  h.context.Date = {now: () => 1800000010000};
  let redraws = 0;
  h.context.refreshChatLog = () => { redraws++; };
  h.state.activePeer = '8';
  h.state.imMessages = ['sent', 'sent', 'sending', 'failed', 'unconfirmed', 'pending'].map((delivery, i) => ({
    id: 'out-' + i, peer: '9', type: 'mine', delivery, peerRead: false, timestamp: 1800000000000 + (i === 1 ? 5000 : 0),
  }));
  h.context.applyJdLiveControls({read_receipt_peers: ['9'], read_receipt_times: {'9': 1800000002000}});
  assert.deepEqual(Array.from(h.state.imMessages, m => m.peerRead), [true, false, false, false, false, false]);
  assert.equal(h.state.imMessages[0].readAt, 1800000002000);
  assert.equal(redraws, 0);
});

test('JD live: a recall in the same response never enters the notice or unread path', async () => {
  const h = jdLiveContext(async () => ({ok: true, data: {
    ok: true, cursor: 'e:2', items: [liveMessage()], revoked_messages: [{peer: '9', message_id: 'jd-1'}],
  }}));
  h.state.activePeer = '';
  h.state.jdLiveCursor = 'e:1';
  let notices = 0;
  h.context.notifyIncomingMessage = () => { notices++; };
  assert.equal(await h.context.pollJdLiveMessages(), true);
  assert.equal(h.state.imMessages[0].revoked, true);
  assert.equal(h.state.conversations[0].unread_count, 0);
  assert.equal(notices, 0);
});

test('JD live: sticky gap flag only triggers history backfill on reconnect or epoch rotation', async () => {
  let cursor = '11111111111111111111111111111111:1';
  let connected = true;
  const h = jdLiveContext(async () => ({
    ok: true,
    data: { ok: true, connected, cursor, gap: true, items: [] },
  }));
  const backfills = [];
  h.state.route = 'msg';
  h.state.activePeer = '9';
  h.context.loadConversationMessages = (peer, opts) => {
    backfills.push({ peer, opts });
    return Promise.resolve(true);
  };

  // Cold initial poll does not trigger extra backfill (route open already loads history)
  await h.context.pollJdLiveMessages({ force: true });
  assert.equal(backfills.length, 0);

  // Steady-state poll with sticky gap=true and same epoch must NOT re-trigger backfill
  cursor = '11111111111111111111111111111111:2';
  await h.context.pollJdLiveMessages({ force: true });
  assert.equal(backfills.length, 0);

  // Server receiver epoch rotation triggers automatic history backfill once
  cursor = '22222222222222222222222222222222:0';
  await h.context.pollJdLiveMessages({ force: true });
  assert.equal(backfills.length, 1);
  assert.equal(backfills[0].peer, '9');

  // Reconnecting after disconnect triggers automatic history backfill once
  connected = false;
  await h.context.pollJdLiveMessages({ force: true });
  assert.equal(backfills.length, 1);
  connected = true;
  await h.context.pollJdLiveMessages({ force: true });
  assert.equal(backfills.length, 2);
});

test('JD live: refresh_conversations hint immediately reconciles summary and message policy with throttle', async () => {
  const h = jdLiveContext(async () => ({
    ok: true,
    data: {
      ok: true,
      connected: true,
      cursor: '33333333333333333333333333333333:1',
      refresh_conversations: true,
      items: [],
    },
  }));
  const steps = [];
  h.context.refreshConversationSummary = (opts) => {
    steps.push(['summary', Boolean(opts?.force)]);
    return Promise.resolve([]);
  };
  h.context.refreshMessagePolicy = () => {
    steps.push(['policy']);
    return Promise.resolve(true);
  };

  await h.context.pollJdLiveMessages({ force: true });
  await Promise.resolve();
  assert.deepEqual(steps, [['summary', true], ['policy']]);

  // Immediate follow-up poll within 8s cooldown does not spam summary/policy
  await h.context.pollJdLiveMessages({ force: true });
  await Promise.resolve();
  assert.equal(steps.length, 2);
});

test('JD media and outgoing read state helpers normalize attachments and READ/SENT status', () => {
  const ctx = {
    parseJsonValue: value => {
      if (typeof value !== 'string') return value;
      try { return JSON.parse(value); } catch { return value; }
    },
    firstMessageValue: (objects, keys, fallback = '') => {
      for (const obj of objects) {
        if (!obj || typeof obj !== 'object') continue;
        for (const key of keys) {
          if (obj[key] !== undefined && obj[key] !== null && obj[key] !== '') return obj[key];
        }
      }
      return fallback;
    },
    numericMessageValue: (val, fallback = 0) => {
      const n = Number(val);
      return Number.isFinite(n) ? n : fallback;
    },
    mediaUrl: val => (typeof val === 'string' && /^https?:\/\//i.test(val.trim()) ? val.trim() : ''),
    isRemoteMessageMediaUrl: val => typeof val === 'string' && /^https?:\/\//i.test(val),
    preferredMessageMediaUrl: (objects, primaryKeys, fallbackKeys) => {
      for (const keys of [primaryKeys, fallbackKeys]) {
        for (const obj of objects) {
          if (!obj || typeof obj !== 'object') continue;
          for (const key of keys) {
            const u = typeof obj[key] === 'string' ? obj[key].trim() : '';
            if (/^https?:\/\//i.test(u)) return u;
          }
        }
      }
      return '';
    },
    optionalReadState: value => {
      if (value === true || value === 1) return true;
      if (value === false || value === 0) return false;
      const text = String(value ?? '').trim().toLowerCase();
      if (['true', '1', 'read'].includes(text)) return true;
      if (['false', '0', 'unread'].includes(text)) return false;
      return null;
    },
  };
  vm.createContext(ctx);
  vm.runInContext(
    ['normalizeNativeMediaIdentity', 'normalizeImageMedia', 'timPeerReadState']
      .map(name => fn(app, name))
      .join('\n'),
    ctx
  );

  const media = ctx.normalizeImageMedia(
    {},
    {
      attachments: [{
        id: 'att-1',
        url: 'https://oss.banghua.xin/uploads/chat/images/a.jpg',
        thumbnailUrl: 'https://oss.banghua.xin/uploads/chat/images/a_q30.webp',
        width: 1080,
        height: 1920,
        size: 99999,
      }],
    }
  );
  assert.equal(media.url, 'https://oss.banghua.xin/uploads/chat/images/a.jpg');
  assert.equal(media.thumbnail, 'https://oss.banghua.xin/uploads/chat/images/a_q30.webp');
  assert.equal(media.width, 1080);
  assert.equal(media.height, 1920);

  const archivedMedia = ctx.normalizeImageMedia({}, {
    media: {
      url: 'https://oss.banghua.xin/uploads/chat/images/b.jpg',
      thumbnail: 'https://oss.banghua.xin/uploads/chat/images/b_q30.webp',
      width: 640,
      height: 480,
      size: 12345,
    },
  });
  assert.equal(archivedMedia.url, 'https://oss.banghua.xin/uploads/chat/images/b.jpg');
  assert.equal(archivedMedia.width, 640);

  assert.equal(ctx.timPeerReadState({ status: 'READ', provider: 'jd-chat' }, true), true);
  assert.equal(ctx.timPeerReadState({ status: 'SENT', provider: 'jd-chat' }, true), false);
  assert.equal(ctx.timPeerReadState({ status: 'sent', provider: 'tim' }, true), null);
  assert.equal(ctx.timPeerReadState({ status: 'READ', provider: 'jd-chat' }, false), null);
});
test('all REST chat kinds share the server confirmation contract and stable identities', () => {
  const ctx = vm.createContext({ FormData });
  vm.runInContext(delivery, ctx);
  const contract = vm.runInContext('ChatDelivery', ctx);
  const cases = JSON.parse(fs.readFileSync(path.join(root, 'tests/fixtures/chat_delivery.json'), 'utf8'));
  for (const kind of ['text', 'image', 'audio', 'video', 'file', 'face']) {
    const pending = Object.freeze({ id: 'local', clientMessageId: 'stable', kind });
    for (const [status, data, expected] of cases) {
      const result = { status, data, ok: status >= 200 && status < 300 };
      const { receipt } = contract.receiptFor(pending, result);
      assert.equal(receipt.delivery, expected, JSON.stringify({ kind, status, data }));
      if (expected === 'failed') continue;
      assert.equal(receipt.progress, expected === 'sent' ? 1 : 0);
      assert.equal(receipt.id, 'local');
      assert.equal(receipt.clientMessageId, 'stable');
      if (expected === 'pending') {
        assert.equal(receipt.source, 'local');
        assert.equal(receipt.provider, '');
        assert.equal(receipt.msgKey, '');
      }
    }
    const { receipt } = contract.receiptFor(pending, {
      ok: true, status: 202, data: {
        ok: true, message_id: 'provider-id', source: 'jd_chat', provider: 'jd-chat',
        sequence: '9007199254740993',
      },
    });
    assert.equal(receipt.delivery, 'pending');
    assert.equal(receipt.id, 'provider-id');
    assert.equal(receipt.source, 'jd_chat');
    assert.equal(receipt.provider, 'jd-chat');
    assert.equal(receipt.sequence, '9007199254740993');
  }
});

function textSendRuntime(write) {
  const state = {
    authenticated: true, sessionGeneration: 1, messagePolicyReady: true, messagePolicyGeneration: 3,
    activePeer: '9', imConnected: false, imMode: '', imMessages: [],
  };
  const requests = [], archived = [], reconciled = [], notices = [];
  class ApiRequestError extends Error {
    constructor(kind) { super(kind); this.kind = kind; }
  }
  const ctx = vm.createContext({
    S: state, DOMException, ApiRequestError,
    api: async (url, options) => {
      requests.push({ url, options });
      return write({ state, ApiRequestError });
    },
    ensurePrivateChatPermission: async () => true,
    normalizeMessageQuote: (q) => q || null,
    localMessageID: () => 'local-text', nextLocalPeerSequenceFloor: () => 7,
    appendLocalMessage: (entry) => state.imMessages.push(entry),
    updateLocalMessage: (id, entry) => {
      const index = state.imMessages.findIndex((row) => row.id === id);
      assert.notEqual(index, -1);
      state.imMessages[index] = entry;
    },
    updateConversationActivity: () => {}, refreshMessageConversationRegion: () => {},
    updateImConnectionStatus: () => {}, toast: (text) => notices.push(text),
    errorInfo: (resp, fallback) => ({ title: resp.error || fallback }),
    archiveMessageBestEffort: (row) => archived.push(row),
    schedulePendingMessageReconciliation: (peer, id) => reconciled.push([peer, id]),
  });
  loadChatDelivery(ctx);
  vm.runInContext(['timMessageTimestamp', 'findChatMessage', 'sendTextMessage', 'canRetryFailedChatMessage']
    .map((name) => fn(app, name)).join('\n'), ctx);
  return { ctx, state, requests, archived, reconciled, notices };
}

test('text sends the optimistic client ID and quote once, preserving the actual provider over any mirror', async () => {
  const quote = { message_id: 'original', text: 'quoted' };
  for (const archiveAccepted of [true, false]) {
    const h = textSendRuntime(({ state }) => {
      assert.equal(state.imMessages[0].delivery, 'sending');
      return {
        ok: true, status: 200, archiveAccepted,
        data: {
          ok: true, msg_uid: 'jd-message', canonical_message_id: 'different-mirror',
          source: 'jd_chat', provider: 'jd-chat', sequence: '987654321012345678',
          timestamp: 1800000000,
        },
      };
    });
    const sent = await h.ctx.sendTextMessage('9', '  hello  ', { quote });
    assert.equal(h.requests.length, 1);
    const { url, options } = h.requests[0];
    assert.equal(url, '/api/im/rest/send');
    assert.equal(options.method, 'POST');
    assert.deepEqual(JSON.parse(options.body), { to: '9', client_message_id: 'local-text', text: 'hello', quote });
    assert.equal(sent.id, 'jd-message');
    assert.equal(sent.msgKey, 'jd-message');
    assert.equal(sent.provider, 'jd-chat');
    assert.equal(sent.source, 'jd_chat');
    assert.equal(sent.sequence, '987654321012345678');
    assert.equal(sent.timestamp, 1800000000000);
    assert.equal(sent.delivery, 'sent');
    assert.equal(h.archived.length, archiveAccepted ? 0 : 1);
    assert.equal(h.reconciled.length, 0);
  }
});

test('timeout, lost or malformed REST receipts never create a second write or an archive', async () => {
  for (const kind of ['timeout', 'offline', 'network', 'invalid-response', 'empty', 'accepted']) {
    const h = textSendRuntime(({ ApiRequestError }) => {
      if (kind === 'empty') return { ok: true, status: 200, data: {} };
      if (kind === 'accepted') return { ok: true, status: 202, data: { ok: true, message_id: 'jd-id' } };
      throw new ApiRequestError(kind);
    });
    const row = await h.ctx.sendTextMessage('9', 'hello');
    assert.equal(row.delivery, 'pending');
    assert.equal(h.ctx.canRetryFailedChatMessage(row), false);
    assert.equal(h.requests.length, 1);
    assert.equal(h.archived.length, 0);
    assert.deepEqual(h.reconciled, [['9', kind === 'accepted' ? 'jd-id' : 'local-text']]);
    assert.equal(h.state.imConnected, kind === 'accepted');
    assert.equal(h.notices.length, kind === 'accepted' ? 0 : 1);
  }
});

test('a mismatched receipt cannot replace the optimistic row or attach a different recipient', async () => {
  for (const mismatch of [{ client_message_id: 'another-send' }, { to: '8' }, { target_id: '8', to: '9' }]) {
    const h = textSendRuntime(() => ({
      status: 200, ok: true,
      data: { ok: true, message_id: 'unrelated', timestamp: 1800000000, sequence: 42, ...mismatch },
    }));
    const row = await h.ctx.sendTextMessage('9', 'hello');
    assert.equal(row.delivery, 'pending');
    assert.equal(row.id, 'local-text');
    assert.equal(row.clientMessageId, 'local-text');
    assert.equal(row.peer, '9');
    assert.equal(row.sequence, undefined);
    assert.notEqual(row.timestamp, 1800000000000);
    assert.equal(h.archived.length, 0);
    assert.deepEqual(h.reconciled, [['9', 'local-text']]);
  }
});

test('a definite refusal is retryable with the same ID, not archived as an accepted write', async () => {
  let attempts = 0;
  const h = textSendRuntime(() => ++attempts === 1
    ? { status: 409, ok: false, data: { ok: false, error: 'refused' } }
    : { status: 200, ok: true, data: { ok: true, message_id: 'tim-id' } });
  await assert.rejects(h.ctx.sendTextMessage('9', 'hello'), /refused/);
  assert.equal(h.ctx.canRetryFailedChatMessage(h.state.imMessages[0]), true);
  assert.equal(h.archived.length, 0);
  const sent = await h.ctx.sendTextMessage('9', 'hello', { retryMessageId: 'local-text' });
  assert.equal(sent.provider, 'tim-rest');
  assert.equal(sent.source, 'rest');
  assert.equal(h.state.imMessages.length, 1);
  assert.deepEqual(h.requests.map((r) => JSON.parse(r.options.body).client_message_id), ['local-text', 'local-text']);
  assert.equal(h.archived.length, 1);
});

test('late HTTP results cannot demote a live echo, restore a recall or mutate another session', async () => {
  for (const outcome of ['echo', 'recall', 'logout']) {
    const h = textSendRuntime(({ state }) => {
      if (outcome === 'logout') {
        state.sessionGeneration++;
        state.imMessages = [];
      } else {
        state.imMessages[0] = {
          ...state.imMessages[0], id: 'live', delivery: 'sent', peerRead: true, revoked: outcome === 'recall',
        };
      }
      return { status: 202, ok: true, data: { ok: true, delivery: 'pending' } };
    });
    const action = h.ctx.sendTextMessage('9', 'hello');
    if (outcome === 'logout') {
      await assert.rejects(action, { name: 'AbortError' });
      assert.equal(h.state.imMessages.length, 0);
    } else {
      assert.equal((await action).id, 'live');
      assert.equal(h.state.imMessages[0].peerRead, true);
      assert.equal(h.state.imMessages[0].revoked, outcome === 'recall');
    }
    assert.equal(h.archived.length + h.reconciled.length + h.notices.length, 0);
  }
});

test('sendTimMediaFile routes chat images through /api/im/image/send in non-SDK mode and revokes blob URLs', async () => {
  const revokedUrls = [];
  const archived = [];
  const reconciled = [];
  const requests = [];
  const localObjectUrls = new Set();
  const state = {
    authenticated: true,
    sessionGeneration: 1,
    messagePolicyReady: true,
    messagePolicyGeneration: 3,
    activePeer: '5279',
    activePeerName: '测试好友',
    imConnected: false,
    imMode: '',
    imLastError: '',
    messageLastPeerSyncAt: 99,
    imLocalObjectUrls: localObjectUrls,
    imMessages: [],
  };
  let ensureTimMediaCalled = 0;
  let nextResponse = {
    ok: true,
    status: 200,
    data: {
      ok: true,
      message_id: 'jd-img-uuid-1',
      msg_key: 'jd-img-uuid-1',
      canonical_message_id: 'jd-img-uuid-1',
      client_message_id: '',
      source: 'jd_chat',
      provider: 'jd-chat',
      timestamp: 1797488000000,
      media: {
        url: 'https://oss.banghua.xin/uploads/chat/images/2026/12/17/sample.jpg',
        thumbnail: 'https://oss.banghua.xin/uploads/chat/images/2026/12/17/sample_q30.webp',
        width: 1280,
        height: 960,
        size: 65536,
        mime: 'image/jpeg',
        name: 'photo.jpg',
      },
      attachments: [{
        id: 'att-uuid-1',
        url: 'https://oss.banghua.xin/uploads/chat/images/2026/12/17/sample.jpg',
        thumbnailUrl: 'https://oss.banghua.xin/uploads/chat/images/2026/12/17/sample_q30.webp',
        mimeType: 'image/jpeg',
        width: 1280,
        height: 960,
        size: 65536,
      }],
    },
  };

  class FakeApiRequestError extends Error {
    constructor(msg, opts = {}) {
      super(msg);
      this.kind = opts.kind || '';
    }
  }

  const ctx = {
    S: state,
    Blob,
    File,
    FormData,
    ApiRequestError: FakeApiRequestError,
    URL: {
      createObjectURL: () => 'blob:https://xbly.shixinn.com/local-img-1',
      revokeObjectURL: (u) => revokedUrls.push(u),
    },
    api: async (url, opts) => {
      requests.push({ url, opts });
      const clientId = opts.body.get('client_message_id');
      const data = { ...nextResponse.data, client_message_id: nextResponse.data.client_message_id || clientId };
      return { ok: nextResponse.ok, status: nextResponse.status, data };
    },
    ensureTimMediaReady: async () => {
      ensureTimMediaCalled += 1;
      throw new Error('TIM SDK unavailable');
    },
    resolveTimApi: () => null,
    isSystemCustomerServicePeer: () => false,
    ensurePrivateChatPermission: async () => true,
    findChatMessage: (id, peer) => state.imMessages.find((m) => m.id === id && m.peer === peer) || null,
    localMessageID: (kind) => `local-${kind}-fixed-1`,
    messagePreview: (entry) => (entry.kind === 'image' ? '[图片]' : entry.text || ''),
    appendLocalMessage: (entry) => { state.imMessages.push(entry); return entry; },
    updateLocalMessage: (id, patch) => {
      const idx = state.imMessages.findIndex((m) => m.id === id || m.clientMessageId === id);
      if (idx < 0) return null;
      state.imMessages[idx] = typeof patch === 'function' ? patch(state.imMessages[idx]) : { ...state.imMessages[idx], ...patch };
      return state.imMessages[idx];
    },
    updateConversationActivity: () => {},
    refreshMessageConversationRegion: () => {},
    updateImConnectionStatus: () => {},
    archiveMessageBestEffort: (entry, dir) => archived.push({ entry, dir }),
    schedulePendingMessageReconciliation: (peer, id) => reconciled.push({ peer, id }),
    timMessageTimestamp: ({ timestamp }) => timestamp,
    errorInfo: (resp, fallback) => ({ title: resp?.error || fallback, detail: '' }),
    mediaUrl: (v) => (typeof v === 'string' && /^(?:https?:|blob:)/i.test(v.trim()) ? v.trim() : ''),
    isRemoteMessageMediaUrl: (v) => typeof v === 'string' && /^https?:\/\//i.test(v),
    parseJsonValue: (v) => v,
    firstMessageValue: (objs, keys, fb = '') => {
      for (const o of objs) {
        if (!o || typeof o !== 'object') continue;
        for (const k of keys) {
          if (o[k] !== undefined && o[k] !== null && o[k] !== '') return o[k];
        }
      }
      return fb;
    },
    numericMessageValue: (v, fb = 0) => (Number.isFinite(Number(v)) ? Number(v) : fb),
    preferredMessageMediaUrl: (objs, pri, sec) => {
      for (const keys of [pri, sec]) {
        for (const o of objs) {
          if (!o || typeof o !== 'object') continue;
          for (const k of keys) {
            const u = typeof o[k] === 'string' ? o[k].trim() : '';
            if (/^https?:\/\//i.test(u)) return u;
          }
        }
      }
      return '';
    },
    toast: () => {},
  };
  vm.createContext(ctx);
  loadChatDelivery(ctx);
  vm.runInContext(
    [
      'trackChatObjectUrl',
      'createChatObjectUrl',
      'revokeChatObjectUrl',
      'mediaReferencesUrl',
      'replaceUploadedLocalMediaUrl',
      'mergeMediaResult',
      'createLocalMedia',
      'normalizeNativeMediaIdentity',
      'normalizeImageMedia',
      'normalizeEntryMedia',
      'sendTimMediaFile',
    ]
      .map((name) => fn(app, name))
      .join('\n'),
    ctx
  );

  const file = new File([new Uint8Array([0xff, 0xd8, 0xff, 0xd9])], 'photo.jpg', { type: 'image/jpeg' });
  const sent = await ctx.sendTimMediaFile('image', file, { peer: '5279', width: 1280, height: 960 });

  assert.equal(ensureTimMediaCalled, 0);
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url, '/api/im/image/send');
  assert.equal(requests[0].opts.body.get('to'), '5279');
  assert.equal(requests[0].opts.body.get('client_message_id'), 'local-image-fixed-1');
  assert.equal(state.imConnected, true);
  assert.equal(state.imMode, 'rest');
  assert.equal(sent.id, 'jd-img-uuid-1');
  assert.equal(sent.clientMessageId, 'local-image-fixed-1');
  assert.equal(sent.provider, 'jd-chat');
  assert.equal(sent.source, 'jd_chat');
  assert.equal(sent.delivery, 'sent');
  assert.equal(sent.media.url, 'https://oss.banghua.xin/uploads/chat/images/2026/12/17/sample.jpg');
  assert.equal(sent.media.thumbnail, 'https://oss.banghua.xin/uploads/chat/images/2026/12/17/sample_q30.webp');
  assert.deepEqual(revokedUrls, ['blob:https://xbly.shixinn.com/local-img-1']);
  assert.equal(archived.length, 1);
  assert.equal(reconciled.length, 0);

  // Uncertain 202 delivery marks pending and schedules reconciliation instead of archiving
  state.imMessages = [];
  nextResponse = {
    ok: true,
    status: 202,
    data: {
      ok: true,
      accepted: true,
      delivery: 'pending',
      delivery_uncertain: true,
      message_id: 'jd-img-uuid-2',
      msg_key: 'jd-img-uuid-2',
      source: 'jd_chat',
      provider: 'jd-chat',
      media: {
        url: 'https://oss.banghua.xin/uploads/chat/images/2026/12/17/pending.jpg',
        thumbnail: 'https://oss.banghua.xin/uploads/chat/images/2026/12/17/pending_q30.webp',
      },
    },
  };
  const pendingSent = await ctx.sendTimMediaFile('image', file, { peer: '5279' });
  assert.equal(pendingSent.delivery, 'pending');
  assert.equal(archived.length, 1);
  assert.equal(reconciled.length, 1);
  assert.equal(reconciled[0].id, 'jd-img-uuid-2');
});

test('handleChatComposerPaste sends clipboard screenshot only when plain text is absent and confirmed', async () => {
  const sentFiles = [];
  let prevented = 0;
  const ctx = {
    S: { activePeer: '5279', authenticated: true, sessionGeneration: 1 },
    Blob,
    File,
    TIM_IMAGE_FILE_EXTENSION_RE: /\.(?:jpe?g|png|gif|webp|avif)$/i,
    TIM_IMAGE_MIME_TYPES: new Set(['image/jpeg', 'image/png', 'image/gif', 'image/webp', 'image/avif']),
    CHAT_FILE_MIME_BY_EXTENSION: { png: 'image/png', jpg: 'image/jpeg', webp: 'image/webp' },
    MIME_DEFAULT_IMAGE_EXTENSION: { 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp' },
    window: { confirm: () => true },
    normalizeChatPickerFile: (_k, f) => f,
    validateChatFile: () => {},
    readImageMetadata: async () => ({ width: 800, height: 600, localUrl: 'blob:test' }),
    sendTimMediaFile: async (kind, file, meta) => sentFiles.push({ kind, name: file.name, type: file.type, peer: meta.peer }),
    toast: () => {},
  };
  vm.createContext(ctx);
  vm.runInContext(
    ['isCurrentAuthenticatedSession', 'sendChatUploadBatch', 'normalizePastedChatImageFile',
      'reviewChatUploads', 'handleChatComposerPaste'].map((name) => fn(app, name)).join('\n'),
    ctx
  );

  const rawBlob = new Blob([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], { type: 'image/png' });
  // When plain text is present (e.g. rich text copy), do not intercept paste
  const textPasteHandled = await ctx.handleChatComposerPaste({
    target: { closest: (sel) => (sel === '#im-text' ? {} : null) },
    preventDefault: () => { prevented += 1; },
    clipboardData: {
      getData: () => 'copied text',
      items: [{ kind: 'file', type: 'image/png', getAsFile: () => rawBlob }],
    },
  });
  assert.equal(textPasteHandled, false);
  assert.equal(prevented, 0);
  assert.equal(sentFiles.length, 0);

  // Screenshot-only clipboard paste synthesizes filename and sends image
  const imgPasteHandled = await ctx.handleChatComposerPaste({
    target: { closest: (sel) => (sel === '#im-text' ? {} : null) },
    preventDefault: () => { prevented += 1; },
    clipboardData: {
      getData: () => '',
      items: [{ kind: 'file', type: 'image/png', getAsFile: () => rawBlob }],
    },
  });
  assert.equal(imgPasteHandled, true);
  assert.equal(prevented, 1);
  assert.equal(sentFiles.length, 1);
  assert.equal(sentFiles[0].kind, 'image');
  assert.match(sentFiles[0].name, /^paste-\d+-1\.png$/);
  assert.equal(sentFiles[0].peer, '5279');
});
test('compareMessageOrder orders clock-skewed JD and optimistic messages by sequence while keeping TIM by timestamp', () => {
  const state = { imMessages: [], conversations: [], imLocalSequenceSubcounter: 0 };
  const ctx = {
    S: state,
    conversationPeer: (item) => String(item?.peer_id || ''),
    timMessageSequence: (msg) => String(msg?.sequence || ''),
  };
  vm.createContext(ctx);
  vm.runInContext(
    [
      'conversationSequenceValue',
      'conversationActivitySequence',
      'conversationPreviewSequence',
      'isJdConversationRevisionItem',
      'compareMessageOrder',
      'isJdSequenceAuthoritativeMessage',
      'effectiveJdMessageSequence',
      'nextLocalPeerSequenceFloor',
      'rebaseChatDisplayOrder',
    ]
      .map((name) => fn(app, name))
      .join('\n') + '\nconst JD_UUID_MESSAGE_KEY_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;',
    ctx
  );

  // 1. Real +37s fast peer clock skew: incoming has future timestamp, outgoing replies have smaller timestamp but higher JD sequence
  const peerFast1 = {
    id: '11111111-5973-4f8a-9d7e-111111111111',
    peer: '5279',
    provider: 'tim', // even when loaded from /api/archive/messages with DB provider "tim"!
    source: 'archive',
    sequence: '36385675',
    timestamp: 1797487849818,
  };
  const peerFast2 = {
    id: '22222222-2ce6-469c-b529-222222222222',
    peer: '5279',
    provider: 'jd-chat',
    source: 'jd_chat',
    sequence: '36385690',
    timestamp: 1797487863688, // +37s ahead!
  };
  state.imMessages.push(peerFast1, peerFast2);

  // Optimistic local reply sent at 14:10:39 (24s earlier than peerFast2.timestamp!) before server sequence arrives
  const optimisticReply = {
    id: 'local-text-1',
    localSendOrder: 1,
    peer: '5279',
    source: 'local',
    sequence: '',
    localSequenceFloor: ctx.nextLocalPeerSequenceFloor('5279'),
    timestamp: 1797487839450,
  };
  const optimisticReply2 = {
    id: 'local-image-2',
    localSendOrder: 2,
    peer: '5279',
    source: 'jd_chat',
    provider: 'jd-chat',
    sequence: '',
    localSequenceFloor: ctx.nextLocalPeerSequenceFloor('5279'),
    timestamp: 1797487840100,
  };
  // Persisted reply from slow-clock peer (-166s behind!) with higher JD sequence
  const peerSlowIncoming = {
    id: '33333333-65e5-4c14-990d-333333333333',
    peer: '5279',
    provider: 'jd-chat',
    source: 'jd_chat',
    sequence: '36385897',
    timestamp: 1797487700000, // 2.5 minutes behind!
  };

  const rows = [peerSlowIncoming, optimisticReply2, peerFast2, optimisticReply, peerFast1];
  ctx.rebaseChatDisplayOrder(rows);
  const sortedJd = rows.sort(ctx.compareMessageOrder);
  assert.deepEqual(
    sortedJd.map((m) => m.id),
    [
      '11111111-5973-4f8a-9d7e-111111111111',
      '22222222-2ce6-469c-b529-222222222222',
      'local-text-1',
      'local-image-2',
      '33333333-65e5-4c14-990d-333333333333',
    ]
  );

  // No floating point offsets, even when a sequence is too large to add 1e-6.
  const base = 2 ** 45;
  const issued = [1, 2, 3].map(i => ({
    id: 'issued-' + i, provider: 'jd-chat', timestamp: 100 - i, localSendOrder: i, localSequenceFloor: base,
  }));
  const reorder = () => {
    ctx.rebaseChatDisplayOrder(issued);
    return [...issued].reverse().sort(ctx.compareMessageOrder).map(row => row.localSendOrder);
  };
  assert.deepEqual(reorder(), [1, 2, 3]);
  issued[0].sequence = String(base + 1);
  assert.deepEqual(reorder(), [1, 2, 3]);
  assert.equal(issued[1].sequence, undefined);
  issued[2].sequence = String(base + 2);
  assert.deepEqual(reorder(), [1, 2, 3]);
  issued[1].sequence = String(base + 3);
  assert.deepEqual(reorder(), [1, 3, 2], 'the final provider positions always win');

  // Cold open: a newer peer reply is seen before either outgoing sequence.
  // A later sibling's position must also correct the earlier provisional one.
  const cold = [1, 2].map(i => ({
    id: 'cold-' + i, provider: 'jd-chat', timestamp: 200 - i, localSendOrder: i,
  }));
  const latePeer = { id: 'late-peer', provider: 'jd-chat', sequence: '103', timestamp: 300 };
  const batch = [...cold, latePeer];
  ctx.rebaseChatDisplayOrder(batch);
  cold[1].sequence = '102';
  ctx.rebaseChatDisplayOrder(batch);
  assert.deepEqual([...batch].sort(ctx.compareMessageOrder).map(row => row.id), ['cold-1', 'cold-2', 'late-peer']);
  assert.equal(cold[0].sequence, undefined);

  // 2. Historical TIM messages (per-sender non-monotonic MsgSeq) still sort strictly by server timestamp
  const timIn = { id: '42_111_1754910000', provider: 'tim', source: 'archive', sequence: '2704240911', timestamp: 1754910000000 };
  const timOut = { id: '42_222_1754910060', provider: 'tim', source: 'archive', sequence: '1743490002', timestamp: 1754910060000 };
  const sortedTim = [timOut, timIn].sort(ctx.compareMessageOrder);
  assert.deepEqual(sortedTim.map((m) => m.id), ['42_111_1754910000', '42_222_1754910060']);
});

test("missing and failed avatars keep one visual slot; only real URLs participate in retries", () => {
  const vm = require("node:vm");
  const context = vm.createContext({
    MEDIA_BASE: "https://oss.banghua.xin",
    APK_MEDIA_ORIGIN_RE: /^(?:https?:)?\/\/(?:oss\.banghua\.xin)(?=[/?#]|$)/i,
    LOCAL_PRIVATE_MEDIA_PATH_RE: /^\/api\/media\/(?:native\/)?[0-9a-f-]+\/content(?:[?#].*)?$/i,
    INVALID_AVATAR_VALUES: new Set(["0", "false", "nil", "none", "null", "undefined", "[]", "{}", "[object object]"]),
    AVATAR_FAILURE_COOLDOWN_MS: 300000,
    AVATAR_FAILURE_CACHE_LIMIT: 512,
    AVATAR_RETRY_QUERY_PARAM: "__bbw_avatar_retry",
    CONVERSATION_LIST_RENDER_HTML: new WeakMap(),
    navigator: { onLine: true },
    Date,
    S: {
      failedAvatarUrls: new Map(),
      conversationFailedAvatarSources: new Map(),
      conversationAvatarRetryTokens: new Map(),
    },
    esc: (v) => String(v ?? ""),
    stripAvatarRetryQuery: (v) => String(v ?? ""),
    mediaUrl: (v) => String(v ?? "").trim(),
    invalidateConversationAvatar: () => {},
  });
  for (const name of [
    "avatarFailureSource",
    "avatarRetryUrlIsSafe",
    "conversationAvatarDisplaySource",
    "pruneFailedAvatarUrls",
    "avatarUrlCoolingDown",
    "rememberFailedAvatarUrl",
    "validAvatarValue",
    "avatarSources",
    "avatarHtml",
    "conversationAvatarHtml",
    "discardFailedAvatar",
  ]) {
    vm.runInContext(fn(app, name), context);
  }
  const empty = '<span class="avatar avatar-empty" aria-hidden="true"></span>';
  for (const url of ["", "null", "undefined", "0", "data:audio/ogg;base64,abc"]) {
    assert.equal(context.avatarHtml(url), empty);
    assert.equal(context.conversationAvatarHtml(url, "10086"), empty);
  }
  const source = "https://oss.banghua.xin/a.jpg";
  const backup = "https://oss.banghua.xin/backup.jpg";
  assert.match(context.avatarHtml(source), /loading="lazy" fetchpriority="low"/);
  assert.match(context.conversationAvatarHtml(source, "10086"), /loading="eager" fetchpriority="high"/);
  assert.match(context.avatarHtml("", backup), /src="https:.*backup.jpg"/);
  assert.doesNotMatch(context.avatarHtml(source, source), /data-avatar-fallback/);
  assert.equal(context.S.failedAvatarUrls.size, 0);

  let convAvatarRemoved = false;
  let convImgRemoved = false;
  const convClasses = new Set(["avatar"]);
  const convAvatar = {
    dataset: { pendingAvatarSrc: "https://oss.banghua.xin/a.jpg" },
    parentElement: { classList: { contains: () => false } },
    classList: {
      add: (c) => convClasses.add(c),
      remove: (c) => convClasses.delete(c),
    },
    remove: () => {
      convAvatarRemoved = true;
    },
  };
  const convImg = {
    src: "https://oss.banghua.xin/a.jpg",
    dataset: {},
    closest: (sel) => {
      if (sel === ".avatar") return convAvatar;
      if (sel.includes(".conversation-card")) return {};
      if (sel.includes("[data-conversation-item]")) return { dataset: { uid: "10086" } };
      return null;
    },
    remove: () => {
      convImgRemoved = true;
    },
  };
  context.discardFailedAvatar(convImg);
  assert.equal(convAvatarRemoved, false);
  assert.equal(convImgRemoved, true);
  assert.equal(convClasses.has("avatar-empty"), true);

  assert.equal(context.avatarHtml(source), empty);
  assert.equal(convAvatar.dataset.pendingAvatarSrc, undefined);

  const classes = new Set(["avatar", "avatar-loading"]);
  const slot = { dataset: {}, classList: { add: c => classes.add(c), remove: c => classes.delete(c) } };
  const img = {
    src: "https://oss.banghua.xin/b.jpg",
    dataset: { avatarFallback: backup },
    closest: sel => sel === ".avatar" ? slot : null,
    removeAttribute: () => delete img.dataset.avatarFallback,
    remove: () => { img.removed = true; },
  };
  context.discardFailedAvatar(img);
  assert.equal(img.src, backup);
  assert.ok(!img.removed);
  context.discardFailedAvatar(img);
  assert.ok(img.removed);
  assert.ok(classes.has("avatar-empty"));
  assert.ok(!classes.has("avatar-loading"));
  assert.equal(context.avatarHtml(source, backup), empty);

  context.navigator.onLine = false;
  const offlineUrl = "https://oss.banghua.xin/offline.jpg";
  context.discardFailedAvatar({ ...img, src: offlineUrl });
  assert.ok(!context.S.failedAvatarUrls.has(offlineUrl));
  assert.notEqual(context.avatarHtml(offlineUrl), empty);
});
test("JD live: allowHidden polls in background tabs and applies control_cursor receipts and revocations", async () => {
  const calls = [];
  const h = jdLiveContext(async (url) => {
    calls.push(url);
    if (calls.length === 1) {
      return {
        ok: true,
        data: {
          ok: true,
          connected: true,
          cursor: "epoch1:1",
          control_cursor: "epoch1:2",
          items: [],
          read_receipt_peers: ["9"],
          revoked_messages: [{ peer: "9", message_id: "m-out-2", from: "42" }],
        },
      };
    }
    return {
      ok: true,
      data: {
        ok: true,
        connected: true,
        cursor: "epoch1:1",
        control_cursor: "epoch1:2",
        items: [],
      },
    };
  });
  h.context.document.hidden = true;
  h.state.imMessages.push(
    { id: "m-out-1", peer: "9", type: "mine", kind: "text", text: "你好", peerRead: false },
    { id: "m-out-2", peer: "9", type: "mine", kind: "text", text: "撤回前文本", revoked: false }
  );
  // Default foreground poll skips hidden tab
  assert.equal(await h.context.pollJdLiveMessages({ force: true }), false);
  assert.equal(calls.length, 0);

  // Background keepalive poll with allowHidden=true succeeds and updates receipts/revocations
  assert.equal(await h.context.pollJdLiveMessages({ allowHidden: true }), true);
  assert.equal(calls.length, 1);
  assert.equal(calls[0], "/api/im/live?cursor=");
  assert.equal(h.state.jdLiveControlCursor, "epoch1:2");
  assert.equal(h.state.imMessages[0].peerRead, true);
  assert.equal(h.state.imMessages[1].revoked, true);
  assert.equal(h.state.imMessages[1].recalledText, "撤回前文本");

  // Next poll forwards control_cursor
  assert.equal(await h.context.pollJdLiveMessages({ force: true, allowHidden: true }), true);
  assert.equal(calls.length, 2);
  assert.equal(calls[1], "/api/im/live?cursor=epoch1%3A1&control_cursor=epoch1%3A2");
});

test("applyConversationReadOverride uses JD sequence first under slow and fast peer clocks", () => {
  const state = {
    readConversationPeers: new Map(),
    readConversationSequences: new Map(),
  };
  const ctx = vm.createContext({
    S: state,
    Number,
    String,
    Math,
    Date,
    persistReadConversationPeers: () => {},
    rememberConversationReadThrough: (peer, ts) => {
      state.readConversationPeers.set(peer, ts);
      return ts;
    },
  });
  for (const name of [
    "conversationSequenceValue",
    "conversationActivitySequence",
    "isJdConversationRevisionItem",
    "conversationTimestamp",
    "conversationReadThroughTimestamp",
    "applyConversationReadOverride",
  ]) {
    vm.runInContext(fn(app, name), ctx);
  }

  // 1. Slow-clock JD unread message (-165s behind server read_through_at) without local click override preserves unread
  const slowUnread = {
    peer_id: "99",
    source: "jd_chat",
    provider: "jd-chat",
    timestamp: 1800000000000 - 165000,
    activity_sequence: "305",
    read_through_at: 1800000000000,
    unread_count: 2,
    unread: 2,
    unread_authoritative: true,
  };
  const preserved = ctx.applyConversationReadOverride("99", slowUnread);
  assert.equal(preserved.unread_count, 2);

  // 2. After local click marks sequence 305 read, fast-clock stale summary (+37s) at sequence 305 stays 0
  state.readConversationPeers.set("99", 1800000000000);
  state.readConversationSequences.set("99", 305);
  const fastStale = {
    ...slowUnread,
    timestamp: 1800000000000 + 37000,
    activity_sequence: "305",
  };
  const clamped = ctx.applyConversationReadOverride("99", fastStale);
  assert.equal(clamped.unread_count, 0);

  // 3. Genuine newer JD message at sequence 306 with slow clock (-165s) clears local override and shows unread
  const newerSlow = {
    ...slowUnread,
    timestamp: 1800000000000 - 160000,
    activity_sequence: "306",
    unread_count: 1,
    unread: 1,
  };
  const reopened = ctx.applyConversationReadOverride("99", newerSlow);
  assert.equal(reopened.unread_count, 1);
  assert.equal(state.readConversationSequences.has("99"), false);
});

test("sendTimMediaFile routes audio, video, and file through /api/im/media/send and sendChatSticker routes through /api/im/sticker/send in non-SDK mode", async () => {
  const revokedUrls = [];
  const archived = [];
  const requests = [];
  const localObjectUrls = new Set();
  const state = {
    authenticated: true,
    sessionGeneration: 1,
    messagePolicyReady: true,
    messagePolicyGeneration: 7,
    activePeer: "5279",
    activePeerName: "测试好友",
    imConnected: false,
    imMode: "",
    imLastError: "",
    imLocalObjectUrls: localObjectUrls,
    imMessages: [],
  };
  let ensureTimMediaCalled = 0;

  class FakeApiRequestError extends Error {
    constructor(msg, opts = {}) {
      super(msg);
      this.kind = opts.kind || "";
    }
  }

  const ctx = {
    S: state,
    Blob,
    File,
    FormData,
    ApiRequestError: FakeApiRequestError,
    URL: {
      createObjectURL: () => `blob:https://xbly.shixinn.com/local-${requests.length + 1}`,
      revokeObjectURL: (u) => revokedUrls.push(u),
    },
    api: async (url, opts) => {
      requests.push({ url, opts });
      if (url === "/api/im/media/send") {
        const kind = opts.body.get("kind");
        const clientId = opts.body.get("client_message_id");
        return {
          ok: true,
          status: 200,
          data: {
            ok: true,
            kind,
            message_id: `jd-${kind}-uuid-1`,
            msg_key: `jd-${kind}-uuid-1`,
            canonical_message_id: `jd-${kind}-uuid-1`,
            client_message_id: clientId,
            source: "jd_chat",
            provider: "jd-chat",
            timestamp: 1797498000000,
            media: {
              url: `https://oss.banghua.xin/uploads/chat/${kind}/sample.${kind === "audio" ? "m4a" : kind === "video" ? "mp4" : "pdf"}`,
              size: 4096,
              duration: kind === "file" ? 0 : 8.5,
              name: opts.body.get("file")?.name || "sample",
            },
          },
        };
      }
      if (url === "/api/im/sticker/send") {
        const sticker = JSON.parse(opts.body);
        return {
          ok: true,
          status: 200,
          data: {
            ok: true,
            kind: "face",
            native_type: "STICKER",
            message_id: "jd-stk-uuid-1",
            msg_key: "jd-stk-uuid-1",
            canonical_message_id: "jd-stk-uuid-1",
            client_message_id: sticker.client_message_id,
            source: "jd_chat",
            provider: "jd-chat",
            timestamp: 1797498005000,
            media: {
              url: sticker.url,
              thumbnail: sticker.url,
              data: sticker.data,
            },
          },
        };
      }
      throw new Error(`unexpected url ${url}`);
    },
    ensureTimMediaReady: async () => {
      ensureTimMediaCalled += 1;
      throw new Error("TIM SDK should not be required in non-SDK mode");
    },
    resolveTimApi: () => null,
    isSystemCustomerServicePeer: () => false,
    ensurePrivateChatPermission: async () => true,
    findChatMessage: (id, peer) => state.imMessages.find((m) => m.id === id && m.peer === peer) || null,
    localMessageID: (kind) => `local-${kind}-${requests.length + 1}`,
    nextLocalPeerSequenceFloor: () => 101,
    messagePreview: (entry) => `[${entry.kind}]`,
    appendLocalMessage: (entry) => {
      state.imMessages.push(entry);
      return entry;
    },
    updateLocalMessage: (id, patch) => {
      const idx = state.imMessages.findIndex((m) => m.id === id || m.clientMessageId === id);
      if (idx < 0) return null;
      state.imMessages[idx] = typeof patch === "function" ? patch(state.imMessages[idx]) : { ...state.imMessages[idx], ...patch };
      return state.imMessages[idx];
    },
    updateConversationActivity: () => {},
    refreshMessageConversationRegion: () => {},
    archiveMessageBestEffort: (entry, dir) => archived.push({ entry, dir }),
    schedulePendingMessageReconciliation: () => {},
    timMessageTimestamp: ({ timestamp }) => timestamp,
    errorInfo: (resp, fallback) => ({ title: resp?.error || fallback, detail: "" }),
    mediaUrl: (v) => (typeof v === "string" && /^(?:https?:|blob:)/i.test(v.trim()) ? v.trim() : ""),
    isRemoteMessageMediaUrl: (v) => typeof v === "string" && /^https?:\/\//i.test(v),
    parseJsonValue: (v) => v,
    preferredAudioMessageUrl: (objs) => {
      for (const o of objs) {
        if (o && typeof o.url === "string" && o.url) return o.url;
      }
      return "";
    },
    firstMessageValue: (objs, keys, fb = "") => {
      for (const o of objs) {
        if (!o || typeof o !== "object") continue;
        for (const k of keys) {
          if (o[k] !== undefined && o[k] !== null && o[k] !== "") return o[k];
        }
      }
      return fb;
    },
    numericMessageValue: (v, fb = 0) => (Number.isFinite(Number(v)) ? Number(v) : fb),
    preferredMessageMediaUrl: (objs, pri, sec) => {
      for (const keys of [pri, sec]) {
        for (const o of objs) {
          if (!o || typeof o !== "object") continue;
          for (const k of keys) {
            const u = typeof o[k] === "string" ? o[k].trim() : "";
            if (/^https?:\/\//i.test(u)) return u;
          }
        }
      }
      return "";
    },
    toast: () => {},
  };
  vm.createContext(ctx);
  loadChatDelivery(ctx);
  vm.runInContext(
    [
      "trackChatObjectUrl",
      "createChatObjectUrl",
      "revokeChatObjectUrl",
      "mediaReferencesUrl",
      "replaceUploadedLocalMediaUrl",
      "mergeMediaResult",
      "createLocalMedia",
      "normalizeNativeMediaIdentity",
      "normalizeImageMedia",
      "normalizeEntryMedia",
      "sendTimMediaFile",
      "sendChatSticker",
    ]
      .map((name) => fn(app, name))
      .join("\n"),
    ctx
  );

  const voiceFile = new File([new Uint8Array([0x00, 0x01, 0x02])], "voice.m4a", { type: "audio/mp4" });
  const sentVoice = await ctx.sendTimMediaFile("audio", voiceFile, { peer: "5279", duration: 6.4 });
  assert.equal(sentVoice.id, "jd-audio-uuid-1");
  assert.equal(sentVoice.delivery, "sent");
  assert.equal(requests[0].url, "/api/im/media/send");
  assert.equal(requests[0].opts.body.get("kind"), "audio");
  assert.equal(requests[0].opts.body.get("duration"), "6.4");

  const videoFile = new File([new Uint8Array([0x00, 0x00, 0x00, 0x18])], "clip.mp4", { type: "video/mp4" });
  const sentVideo = await ctx.sendTimMediaFile("video", videoFile, { peer: "5279", duration: 12, width: 720, height: 1280 });
  assert.equal(sentVideo.id, "jd-video-uuid-1");
  assert.equal(requests[1].opts.body.get("kind"), "video");
  assert.equal(requests[1].opts.body.get("width"), "720");
  assert.equal(requests[1].opts.body.get("height"), "1280");

  const docFile = new File([new Uint8Array([0x25, 0x50, 0x44, 0x46])], "guide.pdf", { type: "application/pdf" });
  const sentDoc = await ctx.sendTimMediaFile("file", docFile, { peer: "5279" });
  assert.equal(sentDoc.id, "jd-file-uuid-1");
  assert.equal(requests[2].opts.body.get("kind"), "file");

  await ctx.sendChatSticker(3, "https://oss.banghua.xin/stickers/cat_wave.webp");
  assert.equal(requests[3].url, "/api/im/sticker/send");
  assert.equal(JSON.parse(requests[3].opts.body).url, "https://oss.banghua.xin/stickers/cat_wave.webp");
  assert.equal(state.imMessages[3].id, "jd-stk-uuid-1");
  assert.equal(state.imMessages[3].delivery, "sent");
  assert.equal(ensureTimMediaCalled, 0);
  assert.equal(revokedUrls.length, 3);
  assert.equal(archived.length, 4);
});

test("oldestPeerMessageSequence, stickerGroupsFromEnvelope, and normalizeMessageQuote support APK v162 fields", () => {
  const state = {
    imMessages: [
      { id: "m-local", peer: "9", source: "local", sequence: 10 },
      { id: "m-1", peer: "9", source: "jd_chat", sequence: "405" },
      { id: "m-2", peer: "9", source: "jd_chat", sequence: 312 },
      { id: "m-other", peer: "8", source: "jd_chat", sequence: 100 },
    ],
  };
  const ctx = vm.createContext({
    S: state,
    String,
    Number,
    Math,
    Array,
    parseJsonValue: (v) => v,
    itemsOf: (env) => (Array.isArray(env?.items) ? env.items : []),
    decodeMessageData: (v) => String(v || ""),
    mediaUrl: (v) => (typeof v === "string" && /^https?:\/\//i.test(v.trim()) ? v.trim() : ""),
    numericMessageValue: (v, fb = 0) => (Number.isFinite(Number(v)) ? Number(v) : fb),
    firstMessageValue: (objs, keys, fb = "") => {
      for (const o of objs) {
        if (!o || typeof o !== "object") continue;
        for (const k of keys) {
          if (o[k] !== undefined && o[k] !== null && o[k] !== "") return o[k];
        }
      }
      return fb;
    },
  });
  for (const name of [
    "conversationSequenceValue",
    "oldestPeerMessageSequence",
    "nativeMessageQuoteInteger",
    "nativeMessageQuoteKind",
    "normalizeMessageQuote",
    "stickerGroupsFromEnvelope",
  ]) {
    vm.runInContext(fn(app, name), ctx);
  }

  assert.equal(ctx.oldestPeerMessageSequence("9"), 312);
  assert.equal(ctx.oldestPeerMessageSequence("999"), 0);

  const quote = ctx.normalizeMessageQuote({
    messageId: "550e8400-e29b-41d4-a716-446655440000",
    fromUserId: 5279,
    fromUserNickname: "小贝好友",
    content: "引用的原消息",
    type: "VOICE",
  });
  assert.equal(quote.message_id, "550e8400-e29b-41d4-a716-446655440000");
  assert.equal(quote.sender_uid, "5279");
  assert.equal(quote.sender_name, "小贝好友");
  assert.equal(quote.text, "引用的原消息");

  const parsedStickers = ctx.stickerGroupsFromEnvelope({
    ok: true,
    groups: [
      {
        group_id: 1,
        group_name: "萌宠表情",
        stickers: [
          {
            id: "11",
            name: "挥手",
            imageUrl: "https://oss.banghua.xin/stickers/wave.webp",
            thumbnailUrl: "https://oss.banghua.xin/stickers/wave_thumb.webp",
          },
        ],
      },
    ],
  });
  assert.equal(parsedStickers.length, 1);
  assert.equal(parsedStickers[0].name, "萌宠表情");
  assert.equal(parsedStickers[0].stickers.length, 1);
  assert.equal(parsedStickers[0].stickers[0].url, "https://oss.banghua.xin/stickers/wave_thumb.webp");
  assert.equal(parsedStickers[0].stickers[0].data, "https://oss.banghua.xin/stickers/wave.webp");
});


test("setConversationAuthorityProvider strips stale TIM unread red dots and blocks subsequent TIM unread resurrection", () => {
  let cleanups = 0;
  let recalcs = 0;
  let refreshes = 0;
  const state = {
    authenticated: true,
    sessionGeneration: 1,
    conversationAuthorityProvider: "",
    imMode: "sdk",
    imConnected: true,
    chat: { logout: () => {} },
    readConversationPeers: new Map(),
    readConversationSequences: new Map(),
    conversations: [
      {
        peer_id: "1001",
        source: "tim",
        provider: "tim",
        unread_count: 5,
        unread: 5,
        unread_observed_at: 1800000000000,
        unread_authoritative: true,
      },
      {
        peer_id: "1002",
        source: "jd_chat",
        provider: "jd-chat",
        activity_sequence: "410",
        unread_count: 2,
        unread: 2,
        unread_observed_at: 1800000001000,
        unread_authoritative: true,
      },
    ],
  };
  const ctx = vm.createContext({
    S: state,
    String,
    Number,
    Boolean,
    Math,
    Array,
    Promise,
    isCurrentAuthenticatedSession: (gen) => state.authenticated && gen === state.sessionGeneration,
    cleanupIM: async () => {
      cleanups += 1;
      state.chat = null;
      state.imMode = "";
      state.imConnected = false;
    },
    recalculateUnreadTotal: () => { recalcs += 1; },
    refreshMessageConversationRegion: () => { refreshes += 1; },
    updateImConnectionStatus: () => {},
    conversationUnreadCount: (item) => Math.max(0, Number(item?.unread_count ?? item?.unread ?? 0) || 0),
  });
  for (const name of [
    "conversationSequenceValue",
    "conversationActivitySequence",
    "isJdConversationRevisionItem",
    "conversationUnreadAuthoritative",
    "setConversationAuthorityProvider",
  ]) {
    vm.runInContext(fn(app, name), ctx);
  }

  assert.equal(ctx.setConversationAuthorityProvider("jd-chat"), true);
  assert.equal(state.conversationAuthorityProvider, "jd-chat");
  assert.equal(state.conversations[0].unread_count, 0);
  assert.equal(state.conversations[0].unread_authoritative, false);
  assert.equal(state.conversations[1].unread_count, 2);
  assert.equal(state.conversations[1].unread_authoritative, true);
  assert.equal(ctx.conversationUnreadAuthoritative({ source: "tim", unread_authoritative: true }), false);
  assert.equal(ctx.conversationUnreadAuthoritative({ source: "jd_chat", unread_authoritative: true }), true);
  assert.equal(cleanups, 1);
  assert.equal(recalcs, 1);
  assert.equal(refreshes, 1);
});

test("notification worker only displays generic content and routes clicks back to the originating tab", async () => {
  const handlers = {};
  const events = [];
  let displayed;
  const self = {
    addEventListener: (name, handler) => { handlers[name] = handler; },
    registration: {
      showNotification: async (title, options) => { displayed = { title, ...options }; },
      getNotifications: async ({ tag }) => {
        assert.equal(tag, "xbly-message");
        return [{ ...displayed, close: () => events.push("closed") }];
      },
    },
    clients: {
      get: async (id) => id !== "original" ? undefined : {
        type: "window", focus: async () => { events.push("focused"); },
        postMessage: (data) => events.push(JSON.parse(JSON.stringify(data))),
      },
    },
  };
  vm.runInNewContext(fs.readFileSync(path.join(root, "bbw_web/static/notify/worker.js"), "utf8"), { self });
  assert.deepEqual(Object.keys(handlers).sort(), ["message", "notificationclick"]);
  async function fire(event, payload) {
    let done;
    handlers[event]({ ...payload, waitUntil: (promise) => { done = promise; } });
    await done;
  }
  const original = { id: "original" };
  const key = "opaque-key";
  await fire("message", { source: original, data: { type: "show-message", key: "x".repeat(65) } });
  assert.equal(displayed, undefined);
  await fire("message", { source: original, data: { type: "show-message", key, peer: "private", body: "private" } });
  assert.deepEqual(JSON.parse(JSON.stringify(displayed)), {
    title: "XBLY 收到新消息", body: "点击查看聊天", tag: "xbly-message", data: { key, clientId: "original" },
  });
  await fire("message", { source: { id: "other" }, data: { type: "close-message", key } });
  await fire("message", { source: original, data: { type: "close-message", key: "old" } });
  assert.deepEqual(events, []);
  await fire("message", { source: original, data: { type: "close-message", key } });
  await fire("notificationclick", { notification: { ...displayed, close: () => events.push("click") } });
  assert.deepEqual(events, ["closed", "click", "focused", { type: "open-message", key }]);
});

test("only opted-in hidden windows increase live cadence without duplicating a visible receiver", async () => {
  let enabled = false, otherVisible = false, interval, tick, probes = 0, now = 100000;
  const context = {
    S: { authenticated: true, sessionGeneration: 5 },
    document: { hidden: true },
    Date: { now: () => now },
    isCurrentAuthenticatedSession: (g) => g === 5,
    clearInterval: () => { tick = null; },
    setInterval: (callback, ms) => { tick = callback; interval = ms; return 1; },
    hasOtherVisiblePresenceTab: () => otherVisible,
    systemNoticeEnabled: () => enabled,
    runCrossTabOperation: async (_scope, action) => action(),
    pollJdLiveMessages: ({ allowHidden }) => { assert.equal(allowHidden, true); probes++; },
  };
  vm.runInNewContext(app.slice(app.indexOf("const BACKGROUND_JD_LIVE_KEEPALIVE_MS"), app.indexOf("function stopMessageSyncTimer")), context);
  context.startBackgroundMessageKeepaliveTimer();
  assert.equal(interval, 25000);
  enabled = true;
  context.startBackgroundMessageKeepaliveTimer();
  assert.equal(interval, 8000);
  now += 8000;
  tick();
  assert.equal(probes, 1);
  otherVisible = true;
  now += 8000;
  tick();
  assert.equal(probes, 1);
  now += 25000;
  tick();
  assert.equal(probes, 2);
  context.document.hidden = false;
  tick();
  assert.equal(tick, null);
  assert.equal(probes, 2);
});

test("stale notification callbacks never switch the new account to an old chat", () => {
  const opened = [];
  const context = {
    S: { systemNotice: { generation: 7, key: "test-key", peer: "test-peer" } },
    isCurrentAuthenticatedSession: (generation) => generation === 8,
    systemNoticeEnabled: () => true, window: { focus() {} },
    clearSystemNotice: () => { context.S.systemNotice = null; },
    dismissIncomingMessageNotice() {}, reportAsyncError() {},
    openPrivateConversation: async (peer) => opened.push(peer),
  };
  vm.runInNewContext(fn(app, "openSystemNotice"), context);
  context.openSystemNotice("test-key");
  assert.deepEqual(opened, []);
  context.S.systemNotice.generation = 8;
  context.openSystemNotice("wrong-key");
  assert.deepEqual(opened, []);
  context.openSystemNotice("test-key");
  context.openSystemNotice("test-key");
  assert.deepEqual(opened, ["test-peer"]);
});

test("notifyIncomingMessage deduplicates by messageId, sequence, and read watermark and persists across reload", () => {
  const storage = new Map();
  const localStorage = {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
  };
  const noticeEl = {
    innerHTML: "",
    classes: new Set(["hide"]),
    classList: {
      add: (c) => noticeEl.classes.add(c),
      remove: (c) => noticeEl.classes.delete(c),
    },
    replaceChildren: () => { noticeEl.innerHTML = ""; },
  };
  const makeState = () => ({
    authenticated: true,
    user: { uid: "42" },
    route: "nearby",
    activePeer: "",
    incomingNoticePeer: "",
    incomingNoticeTimer: null,
    incomingNotifiedAccount: "",
    incomingNotifiedWatermarks: new Map(),
    incomingNotifiedSequences: new Map(),
    incomingNotifiedMessageIds: new Set(),
    readConversationPeers: new Map(),
    readConversationSequences: new Map(),
    readConversationAccount: "42",
    conversations: [{ peer_id: "88", nickname: "测试好友" }],
  });

  const state = makeState();
  const makeCtx = (s) => {
    const ctx = vm.createContext({
      S: s,
      localStorage,
      JSON,
      String,
      Number,
      Boolean,
      Math,
      Array,
      Set,
      Map,
      Date,
      INCOMING_NOTIFIED_PEER_LIMIT: 500,
      INCOMING_NOTIFIED_MESSAGE_ID_LIMIT: 300,
      CONVERSATION_READ_LIMIT: 1000,
      setTimeout: () => 1,
      clearTimeout: () => {},
      $: (id) => (id === "message-notice" ? noticeEl : null),
      esc: (v) => String(v || ""),
      localizedUiText: (v) => String(v || ""),
      messageSyncAccountId: () => String(s.user?.uid || ""),
      isVisibleActiveConversation: (peer) => s.route === "msg" && s.activePeer === String(peer || ""),
      conversationPeer: (item) => String(item?.peer_id || ""),
      applyCachedConversationProfile: (item) => item,
      conversationDisplayName: (item) => String(item?.nickname || "对方"),
      conversationNameIsPlaceholder: (name, peer) => !name || name === peer,
    });
    for (const name of [
      "conversationSequenceValue",
      "readConversationStorageKey",
      "persistReadConversationPeers",
      "incomingNotifiedStorageKey",
      "persistIncomingNotifiedState",
      "syncIncomingNotifiedAccount",
      "rememberIncomingMessageNotified",
      "advanceConversationReadWatermark",
      "dismissIncomingMessageNotice",
      "notifyIncomingMessage",
    ]) {
      vm.runInContext(fn(app, name), ctx);
    }
    return ctx;
  };

  const ctx = makeCtx(state);
  ctx.syncIncomingNotifiedAccount();

  // First genuine notification at sequence 501 displays banner
  assert.equal(
    ctx.notifyIncomingMessage({
      peer: "88",
      name: "测试好友",
      preview: "第一条新消息",
      timestamp: 1800000100000,
      sequence: 501,
      messageId: "msg-501",
    }),
    true
  );
  assert.equal(noticeEl.classes.has("hide"), false);

  // Duplicate by messageId or equal/older sequence is suppressed
  assert.equal(
    ctx.notifyIncomingMessage({
      peer: "88",
      name: "测试好友",
      preview: "第一条新消息",
      timestamp: 1800000100000,
      sequence: 501,
      messageId: "msg-501",
    }),
    false
  );
  assert.equal(
    ctx.notifyIncomingMessage({
      peer: "88",
      name: "测试好友",
      preview: "旧消息重放",
      timestamp: 1800000150000,
      sequence: 500,
      messageId: "msg-500",
    }),
    false
  );

  // Message viewed while chat is active advances notified watermark so leaving chat never re-pops it
  state.route = "msg";
  state.activePeer = "88";
  assert.equal(
    ctx.notifyIncomingMessage({
      peer: "88",
      name: "测试好友",
      preview: "聊天窗口内已看消息",
      timestamp: 1800000200000,
      sequence: 502,
      messageId: "msg-502",
    }),
    false
  );
  ctx.advanceConversationReadWatermark("88", { timestamp: 1800000200000, sequence: 502 });
  state.route = "nearby";
  state.activePeer = "";
  assert.equal(
    ctx.notifyIncomingMessage({
      peer: "88",
      name: "测试好友",
      preview: "聊天窗口内已看消息",
      timestamp: 1800000200000,
      sequence: 502,
      messageId: "msg-502-summary",
    }),
    false
  );

  // Reloading browser restores persisted notified & read watermarks and blocks stale re-notification
  const reloadedState = makeState();
  reloadedState.readConversationAccount = "";
  const reloadedCtx = makeCtx(reloadedState);
  vm.runInContext(fn(app, "syncReadConversationAccount"), reloadedCtx);
  reloadedCtx.syncReadConversationAccount();
  reloadedCtx.syncIncomingNotifiedAccount();
  assert.equal(
    reloadedCtx.notifyIncomingMessage({
      peer: "88",
      name: "测试好友",
      preview: "刷新后重放已看消息",
      timestamp: 1800000200000,
      sequence: 502,
      messageId: "msg-502",
    }),
    false
  );
  // Genuinely newer message at sequence 503 still notifies
  assert.equal(
    reloadedCtx.notifyIncomingMessage({
      peer: "88",
      name: "测试好友",
      preview: "真正的后续新消息",
      timestamp: 1800000210000,
      sequence: 503,
      messageId: "msg-503",
    }),
    true
  );
});

test("JD live: upstream status=READ frames and receiver epoch rotations do not increment unread or re-pop banner", async () => {
  const notices = [];
  let pollSeq = 0;
  const responses = [
    {
      ok: true,
      data: {
        ok: true,
        provider: "jd-chat",
        connected: true,
        cursor: "epochA:1",
        items: [liveMessage({ id: "m-1", message_id: "m-1", sequence: 700, status: "READ", text: "手机已读" })],
      },
    },
    {
      ok: true,
      data: {
        ok: true,
        provider: "jd-chat",
        connected: true,
        cursor: "epochA:2",
        items: [liveMessage({ id: "m-2", message_id: "m-2", sequence: 701, status: "READ", text: "手机刚看过的消息" })],
      },
    },
    {
      ok: true,
      data: {
        ok: true,
        provider: "jd-chat",
        connected: true,
        cursor: "epochB:1",
        items: [liveMessage({ id: "m-3", message_id: "m-3", sequence: 702, status: "DELIVERED", text: "重连换代缓冲帧" })],
      },
    },
    {
      ok: true,
      data: {
        ok: true,
        provider: "jd-chat",
        connected: true,
        cursor: "epochB:2",
        items: [liveMessage({ id: "m-4", message_id: "m-4", sequence: 703, status: "DELIVERED", text: "换代后实时新消息" })],
      },
    },
  ];
  const h = jdLiveContext(async () => responses[pollSeq++]);
  h.context.notifyIncomingMessage = (payload) => {
    notices.push(payload);
    return true;
  };
  h.state.activePeer = "";

  // Poll 1: initial cursor + status=READ -> unread stays 0, no banner
  await h.context.pollJdLiveMessages({ force: true });
  assert.equal(h.state.conversations[0].unread_count, 0);
  assert.equal(notices.length, 0);

  // Poll 2: established cursor + status=READ -> unread stays 0, no banner
  await h.context.pollJdLiveMessages({ force: true });
  assert.equal(h.state.conversations[0].unread_count, 0);
  assert.equal(notices.length, 0);

  // Poll 3: server receiver rotated epochA -> epochB -> updates unread count without popping stale replay banner
  await h.context.pollJdLiveMessages({ force: true });
  assert.equal(h.state.conversations[0].unread_count, 1);
  assert.equal(notices.length, 0);

  // Poll 4: steady-state live message on epochB -> increments unread and pops banner once
  await h.context.pollJdLiveMessages({ force: true });
  assert.equal(h.state.conversations[0].unread_count, 2);
  assert.equal(notices.length, 1);
  assert.equal(notices[0].messageId, "m-4");
});


function dismissalRuntimeHarness({ storage = new Map(), apiCalls = [], channelHub = null } = {}) {
  const localStorageMock = {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
  };
  class FakeBroadcastChannel {
    constructor(name) {
      this.name = name;
      this.onmessage = null;
      if (channelHub) channelHub.add(this);
    }
    postMessage(data) {
      if (!channelHub) return;
      for (const peerChannel of channelHub) {
        if (peerChannel !== this && peerChannel.name === this.name && typeof peerChannel.onmessage === "function") {
          peerChannel.onmessage({ data: JSON.parse(JSON.stringify(data)) });
        }
      }
    }
    close() {
      if (channelHub) channelHub.delete(this);
    }
  }
  const state = {
    authenticated: true,
    sessionGeneration: 1,
    user: { uid: "42" },
    route: "msg",
    activePeer: "",
    showAllConversations: false,
    jdLiveCursor: "",
    jdLiveEpochRotated: false,
    conversations: [],
    imMessages: [],
    imMessageLoadedPeers: new Set(),
    dismissedConversationPeers: new Map(),
    dismissedConversationMeta: new Map(),
    dismissedConversationAccount: "",
    conversationDeleteTimers: new Map(),
    conversationSwipeGesture: null,
    conversationBatchMode: false,
    selectedConversationPeers: new Set(),
    readConversationPeers: new Map(),
    readConversationSequences: new Map(),
    messageSyncChannel: null,
    messageLastSummarySyncAt: 0,
  };
  const context = {
    S: state,
    CONVERSATION_DISMISS_LIMIT: 500,
    localStorage: localStorageMock,
    BroadcastChannel: FakeBroadcastChannel,
    Date,
    Math,
    Number,
    String,
    Boolean,
    Array,
    Object,
    Set,
    Map,
    JSON,
    Promise,
    clearTimeout,
    setTimeout,
    api: async (url, opts = {}) => {
      const body = opts.body ? JSON.parse(opts.body) : null;
      apiCalls.push({ url, method: opts.method || "GET", body });
      return { ok: true, data: { ok: true } };
    },
    isCurrentAuthenticatedSession: (gen) => state.authenticated && state.sessionGeneration === gen,
    messageSyncAccountId: () => String(state.user?.uid || ""),
    clearConversationBatchDeleteConfirmation: () => {},
    conversationPeer: (item) => String(item?.peer_id || item?.conversation_user || "").trim(),
    conversationTimestamp: (item) => {
      const raw = item?.timestamp ?? 0;
      const num = Number(raw);
      if (Number.isFinite(num) && num > 0) return num >= 1e12 ? num : num * 1000;
      const parsed = Date.parse(String(raw || ""));
      return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
    },
    conversationPreviewTimestamp: (item) => Number(item?.preview_timestamp || 0) || 0,
    latestLoadedPeerMessageTimestamp: () => 0,
    latestLoadedPeerMessageSequence: () => 0,
    conversationUnreadCount: (item) => Number(item?.unread_count ?? item?.unread ?? 0) || 0,
    conversationNameIsPlaceholder: (val, peer) => !val || val === `用户 ${peer}`,
    conversationDisplayName: (item) => String(item?.nickname || ""),
    validAvatarValue: (val) => String(val || ""),
    conversationAvatar: (item) => String(item?.avatar || ""),
    conversationAvatarFallback: (item) => String(item?.avatar_fallback || ""),
    recalculateUnreadTotal: () => {},
    refreshMessageConversationRegion: () => {},
    canStartPrivateChat: () => true,
    timMessageEntry: (raw, peer, me) => ({
      ...raw,
      peer,
      id: String(raw.message_id || raw.id || ""),
      text: String(raw.text || ""),
      preview: String(raw.text || ""),
      type: String(raw.from || "") === me ? "mine" : "other",
      timestamp: Number(raw.timestamp || 0),
      sequence: raw.sequence,
    }),
    messagesReferToSameMessage: (a, b) => Boolean(a.id && a.id === b.id),
    isVisibleActiveConversation: (peer) => peer === state.activePeer,
    announceChatUpdate: () => {},
    mergeJdLiveBatch: (peer, entries) => {
      state.imMessages.push(...entries.map(entry => ({ ...entry, peer })));
      return new Set(entries);
    },
    updateConversationPreviewFromMessages: (peer) => {
      const conv = state.conversations.find((c) => String(c.peer_id || "") === peer);
      const latest = state.imMessages.filter((m) => m.peer === peer).at(-1);
      if (conv && latest) conv.last_message = latest.text;
    },
    invalidateChatAssistSuggestion: () => {},
    scheduleChatAssistRefresh: () => {},
    rememberIncomingMessageNotified: () => {},
    advanceConversationReadWatermark: () => {},
    forgetConversationReadThrough: () => {},
    notifyIncomingMessage: () => true,
    applyConversationSummaries: () => {},
  };
  vm.createContext(context);
  const fnNames = [
    "dismissedConversationStorageKey",
    "ensureDismissedConversationMetaMap",
    "persistDismissedConversationPeers",
    "syncDismissedConversationAccount",
    "conversationSequenceValue",
    "conversationActivitySequence",
    "conversationPreviewSequence",
    "isConversationDismissedForActivity",
    "reportConversationsDismissedRemote",
    "reportConversationRestoredRemote",
    "applyDismissedConversationEntries",
    "dismissConversationPeers",
    "restoreDismissedConversationPeer",
    "filterDismissedConversations",
    "ensureConversationForPeer",
    "conversationUnreadAuthoritative",
    "isJdConversationRevisionItem",
    "conversationDisplaySequence", "compareConversationListOrder",
    "applyJdLiveMessages",
    "includesOlderConversations", "isCompatibilityChatPage", "ensureMessageSyncChannel",
  ];
  vm.runInContext(fnNames.map((name) => fn(app, name)).join("\n"), context);
  context.syncDismissedConversationAccount();
  return { context, state, storage, apiCalls };
}

test("dismissed conversations: JD live replay, millisecond precision mismatch, and peer clock skew do not resurrect deleted items while newer sequence resurfaces", async () => {
  const sharedStorage = new Map();
  const apiCalls = [];
  const h1 = dismissalRuntimeHarness({ storage: sharedStorage, apiCalls });

  // Dismiss peer 9 from an archive summary with second-truncated timestamp & sequence 42
  h1.context.dismissConversationPeers([
    {
      peer_id: "9",
      timestamp: 1800000500000,
      activity_sequence: "42",
      preview_sequence: "42",
      message_id: "msg-42",
    },
  ]);
  assert.equal(apiCalls.length, 1);
  assert.equal(apiCalls[0].url, "/api/im/conversations/dismiss");
  assert.deepEqual(apiCalls[0].body, {
    items: [{ peer: "9", timestamp: 1800000500000, sequence: 42, message_id: "msg-42" }],
  });

  // Reload into a fresh browser context reading persisted localStorage
  const h2 = dismissalRuntimeHarness({ storage: sharedStorage, apiCalls });
  assert.equal(h2.state.dismissedConversationPeers.has("9"), true);
  assert.equal(h2.state.dismissedConversationMeta.get("9").seq, 42);

  // 1) Slow JD /api/im/conversations returns +417ms precision AND +165s fast peer clock skew for SAME sequence 42
  const filteredSameSeq = h2.context.filterDismissedConversations([
    {
      peer_id: "9",
      source: "jd_chat",
      provider: "jd-chat",
      timestamp: 1800000665417,
      activity_sequence: "42",
      message_id: "msg-42",
    },
  ]);
  assert.equal(filteredSameSeq.length, 0);
  assert.equal(h2.state.dismissedConversationPeers.has("9"), true);

  // 2) /api/im/live cold buffered replay on reload (cursor === "") replays sequence 42
  h2.context.applyJdLiveMessages([
    {
      id: "msg-42",
      message_id: "msg-42",
      from: "9",
      to: "42",
      text: "历史缓冲重放消息",
      timestamp: 1800000665417,
      sequence: 42,
      status: "DELIVERED",
    },
  ]);
  assert.equal(h2.state.conversations.length, 0);
  assert.equal(h2.state.dismissedConversationPeers.has("9"), true);

  // 3) Archive stub dismissed without sequence (second-truncated .000) stays dismissed when JD arrives at +723ms
  h2.context.dismissConversationPeers([
    {
      peer_id: "10",
      timestamp: 1800000800000,
      activity_sequence: "",
      message_id: "",
    },
  ]);
  const filteredSubsecond = h2.context.filterDismissedConversations([
    {
      peer_id: "10",
      source: "jd_chat",
      provider: "jd-chat",
      timestamp: 1800000800723,
      activity_sequence: "15",
      message_id: "msg-15",
    },
  ]);
  assert.equal(filteredSubsecond.length, 0);
  assert.equal(h2.state.dismissedConversationMeta.get("10").seq, 15);

  // 4) Genuinely newer live message (sequence 43) resurrects peer 9 cleanly
  h2.state.jdLiveCursor = "epochA:1";
  h2.context.applyJdLiveMessages([
    {
      id: "msg-43",
      message_id: "msg-43",
      from: "9",
      to: "42",
      text: "删除后真正发来的新消息",
      timestamp: 1800000900000,
      sequence: 43,
      status: "DELIVERED",
    },
  ]);
  assert.equal(h2.state.conversations.length, 1);
  assert.equal(h2.state.conversations[0].peer_id, "9");
  assert.equal(h2.state.conversations[0].unread_count, 1);
  assert.equal(h2.state.dismissedConversationPeers.has("9"), false);
});

test("dismissed conversations: BroadcastChannel multi-tab sync removes dismissed peer across open tabs immediately", () => {
  const sharedStorage = new Map();
  const channelHub = new Set();
  const tabA = dismissalRuntimeHarness({ storage: sharedStorage, channelHub });
  const tabB = dismissalRuntimeHarness({ storage: sharedStorage, channelHub });
  tabA.context.ensureMessageSyncChannel();
  tabB.context.ensureMessageSyncChannel();

  const conv9 = {
    peer_id: "9",
    timestamp: 1800000500417,
    activity_sequence: "88",
    message_id: "m-88",
    unread_count: 0,
  };
  const conv11 = {
    peer_id: "11",
    timestamp: 1800000400000,
    activity_sequence: "12",
    message_id: "m-12",
    unread_count: 0,
  };
  tabA.state.conversations = [{ ...conv9 }, { ...conv11 }];
  tabB.state.conversations = [{ ...conv9 }, { ...conv11 }];

  tabA.context.dismissConversationPeers([conv9]);
  assert.deepEqual(
    tabB.state.conversations.map((item) => item.peer_id),
    ["11"]
  );
  assert.equal(tabB.state.dismissedConversationPeers.has("9"), true);
  assert.equal(tabB.state.dismissedConversationMeta.get("9").seq, 88);
});


test("refresh & incognito cold live replay: older buffered incoming frame does not overwrite newer outgoing conversation preview, while genuine newer message updates it", () => {
  const h = dismissalRuntimeHarness();
  vm.runInContext(
    [
      "function messagePreview(entry) { return String(entry?.preview || entry?.text || ''); }",
      "function compareMessageOrder(a, b) { return (Number(a?.sequence || 0) - Number(b?.sequence || 0)) || (Number(a?.timestamp || 0) - Number(b?.timestamp || 0)); }",
      fn(app, "updateConversationPreviewFromMessages"),
    ].join("\n"),
    h.context
  );

  // Simulate conversation summary right after browser refresh: latest message is user's own reply at t=900s (JD conversations omits sequence)
  h.state.conversations = [
    {
      peer_id: "9",
      source: "jd_chat",
      provider: "jd-chat",
      last_message: "我刚发的最新回复",
      content: "我刚发的最新回复",
      timestamp: 1800000900000,
      preview_timestamp: 1800000900000,
      activity_sequence: "",
      preview_sequence: "",
      unread_count: 0,
      unread_authoritative: true,
    },
  ];
  h.state.jdLiveCursor = "";

  // Cold /api/im/live?cursor= replays peer's older incoming frame from t=850s (seq=36475056)
  h.context.applyJdLiveMessages([
    {
      id: "msg-in-old",
      message_id: "msg-in-old",
      from: "9",
      to: "42",
      text: "对方50秒前发的老消息",
      timestamp: 1800000850000,
      sequence: 36475056,
      status: "READ",
    },
  ]);

  // Conversation preview and activity_sequence MUST NOT regress to the older incoming frame
  assert.equal(h.state.conversations[0].last_message, "我刚发的最新回复");
  assert.equal(h.state.conversations[0].activity_sequence, "");
  assert.equal(h.state.imMessages.length, 1);
  assert.equal(h.state.imMessages[0]._unloadedLiveBuffer, true);

  // Genuine newer live message at t=950s (seq=36475090) DOES advance preview immediately
  h.state.jdLiveCursor = "epochA:1";
  h.context.applyJdLiveMessages([
    {
      id: "msg-in-new",
      message_id: "msg-in-new",
      from: "9",
      to: "42",
      text: "对方刚发来的真正新消息",
      timestamp: 1800000950000,
      sequence: 36475090,
      status: "DELIVERED",
    },
  ]);
  assert.equal(h.state.conversations[0].last_message, "对方刚发来的真正新消息");
  assert.equal(h.state.conversations[0].activity_sequence, "36475090");
  assert.equal(h.state.conversations[0].unread_count, 1);
});

test("clicking into conversation after cold live replay: holds partial peer-only buffer while loading and renders full two-sided archive immediately before slow upstream finishes", async () => {
  const slowUpstream = deferred();
  const fastArchive = deferred();
  let renderedLogs = [];

  const state = {
    authenticated: true,
    sessionGeneration: 1,
    user: { uid: "42" },
    activePeer: "9",
    imMode: "rest",
    conversationAuthorityProvider: "jd-chat",
    jdLiveConnected: true,
    conversations: [{ peer_id: "9", last_message: "我的回复", unread_count: 0 }],
    imMessages: [
      {
        id: "m-peer-1",
        peer: "9",
        type: "other",
        direction: "in",
        text: "对方的缓冲消息",
        timestamp: 1800000850000,
        sequence: "100",
        _unloadedLiveBuffer: true,
      },
    ],
    imMessageLoadingPeers: new Set(),
    imMessageLoadingPromises: new Map(),
    imMessageLoadedPeers: new Set(),
    imArchiveLoadedPeers: new Set(),
    imArchiveLoadedAt: new Map(),
    imArchiveLoadingPromises: new Map(),
    imHistoryPages: new Map(),
    imHistoryRepairs: new Map(),
    imMessageHistoryExhaustedPeers: new Set(),
    imMessageArchiveCursors: new Map(),
    imMessageUnavailablePeers: new Set(),
    imHistoryGapPeers: new Map(),
    imPendingRevocations: new Map(),
    readConversationSequences: new Map(),
    conversationReadReportTimers: new Map(),
  };

  const context = {
    S: state,
    Date,
    Math,
    Number,
    String,
    Boolean,
    Array,
    Object,
    Set,
    Map,
    Promise,
    api: (url) => {
      if (url.startsWith("/api/im/messages?")) return slowUpstream.promise;
      if (url.startsWith("/api/archive/messages?")) return fastArchive.promise;
      throw new Error(`Unexpected url: ${url}`);
    },
    acknowledgeVisibleChat: () => {},
    document: { querySelector: () => null },
    itemsOf: (d) => (Array.isArray(d?.items) ? d.items : []),
    conversationPeer: (item) => String(item?.peer_id || ""),
    conversationUnreadCount: (item) => Number(item?.unread_count || 0),
    timMessageEntry: (item, peer, me) => ({
      id: String(item.id || ""),
      peer,
      type: String(item.from || "") === me ? "mine" : "other",
      direction: String(item.from || "") === me ? "out" : "in",
      text: String(item.text || ""),
      preview: String(item.text || ""),
      timestamp: Number(item.timestamp || 0),
      sequence: String(item.sequence || ""),
      source: String(item.source || "http"),
    }),
    peerChatMessageEntries: (peer) =>
      state.imMessages
        .filter((e) => e.peer === peer)
        .sort((a, b) => Number(a.sequence || 0) - Number(b.sequence || 0)),
    chatMessageRenderLimit: () => 50,
    chatHistoryStatusHtml: () => "",
    chatMessageRowHtml: (e) => `<div data-type="${e.type}">${e.text}</div>`,
    mergePendingMessageRevocations: (_peer, list) => list,
    mergePeerMessages: (peer, incoming) => {
      if (incoming.some((item) => item && !item._unloadedLiveBuffer)) {
        state.imMessages.forEach((item) => {
          if (item.peer === peer) delete item._unloadedLiveBuffer;
        });
      }
      const byId = new Map();
      state.imMessages.filter((m) => m.peer === peer).forEach((m) => byId.set(m.id, m));
      incoming.forEach((m) => byId.set(m.id, { ...(byId.get(m.id) || {}), ...m }));
      const others = state.imMessages.filter((m) => m.peer !== peer);
      state.imMessages = [...others, ...byId.values()];
      return true;
    },
    messageIdentityKey: (e) => e.id,
    archiveRemoteUrl: () => "",
    archiveMessageBestEffort: () => {},
    refreshChatLog: () => {
      renderedLogs.push(context.chatLogHtml());
    },
    refreshMessageConversationRegion: () => {},
    updateImConnectionStatus: () => {},
    scheduleSdkMessageReadReceipts: () => {},
    scheduleChatAssistRefresh: () => {},
    latestLoadedPeerMessageSequence: () => 101,
    latestLoadedPeerMessageTimestamp: () => 1800000900000,
    syncConversationCardFromHistory: () => {},
    isJdConversationRevisionItem: () => false,
    messageTimestampMs: (entry) => entry.timestamp,
    isVisibleActiveConversation: () => true,
    activeConversation: () => state.conversations[0],
    markConversationRead: () => {},
    advanceConversationReadWatermark: () => {},
  };

  vm.createContext(context);
  vm.runInContext(["requireApiSuccess", "requireChatPage", "isCompatibilityChatPage", "requestChatHistory", "waitingForChatTranscript", "chatLogHtml", "conversationSequenceValue", "chatHistoryPages",
    "chatPageBounds", "seedChatHistoryPage", "pendingSendHeaders", "noteHistoryGap", "reconcileChatHistoryGap",
    "requestPeerArchive", "loadConversationMessages"].map((name) => fn(app, name)).join("\n"), context);

  const loadTask = context.loadConversationMessages("9", { force: true });

  // 1) Immediately on click (0ms): shows loading placeholder instead of partial peer-only bubble!
  assert.equal(renderedLogs.length, 1);
  assert.match(renderedLogs[0], /正在加载聊天记录/);
  assert.doesNotMatch(renderedLogs[0], /对方的缓冲消息/);

  // 2) At 25ms: fast local PostgreSQL archive resolves with BOTH peer's message AND user's own message while upstream is still pending!
  fastArchive.resolve({
    ok: true,
    data: {
      ok: true,
      items: [
        { id: "m-peer-1", from: "9", to: "42", text: "对方的缓冲消息", timestamp: 1800000850000, sequence: "100" },
        { id: "m-mine-2", from: "42", to: "9", text: "我自己的回复消息", timestamp: 1800000900000, sequence: "101" },
      ],
    },
  });
  await Promise.resolve();
  await Promise.resolve();

  // Both peer's message AND user's own message render together BEFORE slowUpstream resolves!
  assert.equal(renderedLogs.length, 2);
  assert.match(renderedLogs[1], /对方的缓冲消息/);
  assert.match(renderedLogs[1], /我自己的回复消息/);

  // 3) At 1200ms: slow upstream resolves cleanly
  slowUpstream.resolve({
    ok: true,
    data: {
      ok: true,
      items: [
        { id: "m-peer-1", from: "9", to: "42", text: "对方的缓冲消息", timestamp: 1800000850000, sequence: "100" },
        { id: "m-mine-2", from: "42", to: "9", text: "我自己的回复消息", timestamp: 1800000900000, sequence: "101" },
      ],
    },
  });
  assert.equal(await loadTask, true);
  assert.equal(state.imMessageLoadedPeers.has("9"), true);
});


test("admin invite policy switch renders state and defers checkbox toggle until dialog confirmation", () => {
  const nodes = new Map();
  const makeNode = (tag = "div", className = "", text = "") => {
    const listeners = new Map();
    const attrs = new Map();
    const node = {
      tagName: String(tag).toUpperCase(),
      className,
      textContent: text,
      value: "",
      checked: false,
      disabled: false,
      open: false,
      children: [],
      appendChild(child) {
        this.children.push(child);
        return child;
      },
      append(...items) {
        for (const item of items) this.children.push(item);
      },
      replaceChildren(...items) {
        this.children = [...items];
      },
      setAttribute(name, val) {
        attrs.set(name, String(val));
      },
      getAttribute(name) {
        return attrs.get(name) ?? null;
      },
      removeAttribute(name) {
        attrs.delete(name);
      },
      addEventListener(type, cb) {
        listeners.set(type, cb);
      },
      dispatch(type) {
        const cb = listeners.get(type);
        if (cb) cb();
      },
      showModal() {
        this.open = true;
      },
      close() {
        this.open = false;
      },
      focus() {},
    };
    return node;
  };

  const collectText = (node) =>
    [node.textContent || "", ...(node.children || []).map(collectText)].join(" ").trim();
  const findSwitchInput = (node) => {
    if (node.tagName === "INPUT" && node.getAttribute("role") === "switch") return node;
    for (const child of node.children || []) {
      const found = findSwitchInput(child);
      if (found) return found;
    }
    return null;
  };

  const state = { invitePolicyControl: null, pendingInvitePolicy: null };
  const context = {
    ADMIN_STATE: state,
    document: { createElement: (tag) => makeNode(tag) },
    setTimeout: (cb) => { cb(); return 1; },
    $: (id) => {
      if (!nodes.has(id)) nodes.set(id, makeNode("div"));
      return nodes.get(id);
    },
    element: (tag, cls, text = "") => makeNode(tag, cls, text),
    formatDate: (v) => String(v),
    clearInputValues: () => {},
  };
  vm.createContext(context);
  vm.runInContext(
    [
      fn(admin, "confirmationSwitch"),
      fn(admin, "featurePanel"),
      fn(admin, "renderInvitePolicyControl"),
      fn(admin, "syncInvitePolicyFromListResponse"),
      fn(admin, "openInvitePolicyDialog"),
    ].join("\n"),
    context
  );

  // Enabled initially
  context.syncInvitePolicyFromListResponse({
    policy: { invite_required: true, source: "default", updated_at: null },
  });
  const controlNode = nodes.get("admin-invite-policy-control");
  assert.match(collectText(controlNode), /首次登录邀请码限制已开启/);
  let switchInput = findSwitchInput(controlNode);
  assert.ok(switchInput);
  assert.equal(switchInput.checked, true);

  // User clicks switch to turn OFF invite requirement -> opens confirmation dialog, checkbox stays true until confirmed
  switchInput.checked = false;
  switchInput.dispatch("change");
  assert.equal(switchInput.checked, true);
  assert.deepEqual(JSON.parse(JSON.stringify(state.pendingInvitePolicy)), { inviteRequired: false });
  assert.equal(nodes.get("admin-invite-policy-dialog").open, true);
  assert.match(nodes.get("admin-invite-policy-dialog-title").textContent, /关闭登录邀请码限制/);

  // Server confirms disabled
  context.syncInvitePolicyFromListResponse({
    policy: {
      invite_required: false,
      source: "database",
      updated_at: "2026-12-19T01:30:00Z",
    },
  });
  assert.match(collectText(controlNode), /首次登录邀请码限制已关闭/);
  assert.match(collectText(controlNode), /免邀请码直接登录/);
  switchInput = findSwitchInput(controlNode);
  assert.equal(switchInput.checked, false);

  context.syncInvitePolicyFromListResponse({ items: [] });
  assert.match(collectText(controlNode), /未获取到首次登录限制状态/);
  assert.ok(!findSwitchInput(controlNode));
});

test("discovery nearby UI: human-first tag hierarchy, semantic meta kinds, and cross-tab friend-apply persistence", () => {
  const state = {
    route: "nearby",
    nearbyTab: "nearby",
    nearbyCustomCityEnabled: true,
    nearbyFilters: {
      online: { gender: "不限", property: "不限", age: "不限", city: "" },
      nearby: { gender: "不限", property: "不限", age: "不限", city: "" },
    },
    friendAppliedPeers: new Set(),
    panelCache: new Map([["nearby:online:%E4%B8%8D%E9%99%90:%E4%B8%8D%E9%99%90:%E4%B8%8D%E9%99%90:", { html: "stale" }]]),
    panelDomCache: new Map(),
  };
  let savedPanelKey = "";
  let savedPanelHtml = "";
  let savedPageKey = "";
  const applyButtons = [
    {
      dataset: { action: "add-friend", uid: "7001", pending: "true" },
      closest: () => null,
      textContent: "申请好友",
      disabled: true,
      classList: {
        items: new Set(["btn", "soft", "small", "pending"]),
        remove(cls) {
          this.items.delete(cls);
        },
      },
      attrs: new Map([["aria-busy", "true"]]),
      removeAttribute(attr) {
        this.attrs.delete(attr);
        if (attr === "data-action") delete this.dataset.action;
      },
    },
  ];
  const panelNode = {
    innerHTML: "<section>live-panel</section>",
    getAttribute: () => null,
  };
  const context = {
    S: state,
    MATCH_GENDERS: ["不限", "男", "女"],
    MATCH_PROPERTIES: ["双", "Z", "B"],
    DISCOVERY_TABS: ["online", "nearby"],
    DISCOVERY_AGES: ["不限", "18-24", "25-34", "35-44", "45+"],
    esc: (v) => String(v ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])),
    itemsOf: (d) => (Array.isArray(d?.items) ? d.items : []),
    seedEntityPresence: () => {},
    canOpenPrivateChatEntry: () => true,
    presenceBadgeHtml: (_id, u) => `<span class="presence-badge presence-online">${u.online || "在线"}</span>`,
    avatarHtml: (src) => (src ? `<span class="avatar"><img src="${src}" alt="" /></span>` : '<span class="avatar avatar-empty" aria-hidden="true"></span>'),
    errorInfo: (d, fallback) => ({ title: d?.error || fallback, detail: "" }),
    $: (id) => (id === "discovery-panel" ? panelNode : null),
    root: () => ({
      querySelectorAll: (sel) => (sel === "button[data-uid]" ? applyButtons : []),
    }),
    rememberPanelSnapshot: (k, h) => {
      savedPanelKey = k;
      savedPanelHtml = h;
    },
    rememberPanelDomSnapshot: () => {},
    rememberCurrentPageSnapshot: (k) => {
      savedPageKey = k;
    },
    routeCacheKey: (r) => `route:${r}`,
  };
  vm.createContext(context);
  vm.runInContext(
    userCardSource + "\n" + discoverySource,
    context
  );

  // Nearby card prioritizes distance and city. The ID belongs in the profile, not in this summary.
  const nearbyCardHtml = context.discoveryUserCard(
    {
      uid: "7001",
      nickname: "海风旅人",
      gender: "男",
      age: 28,
      property: "双",
      city: "上海",
      distance: "1.8km",
      signature: "周末喜欢骑行和咖啡",
      avatar: "",
    },
    "nearby"
  );
  assert.match(nearbyCardHtml, /has-avatar/);
  assert.match(nearbyCardHtml, /avatar-empty/);
  assert.match(nearbyCardHtml, /data-uid="7001"/);
  assert.match(nearbyCardHtml, /data-chat-origin="nearby"/);
  const idxDistance = nearbyCardHtml.indexOf('data-meta-kind="distance">1.8km<');
  const idxCity = nearbyCardHtml.indexOf('data-meta-kind="location">上海<');
  const idxGender = nearbyCardHtml.indexOf('data-meta-kind="trait">男<');
  const idxAge = nearbyCardHtml.indexOf('data-meta-kind="trait">28 岁<');
  const idxProp = nearbyCardHtml.indexOf('data-meta-kind="trait">双<');
  const idxUid = nearbyCardHtml.indexOf('data-meta-kind="uid">UID 7001<');
  assert.ok(idxDistance > 0 && idxDistance < idxCity && idxCity < idxGender && idxGender < idxAge && idxAge < idxProp);
  assert.equal(idxUid, -1);
  assert.match(nearbyCardHtml, /data-action="add-friend"/);

  // Applying friend marks live button locked/disabled without transient pending state, invalidates stale nearby caches, and persists across tabs
  context.markFriendAppliedInDiscoveryDom("7001");
  assert.equal(state.friendAppliedPeers.has("7001"), true);
  assert.equal(state.panelCache.has("nearby:online:%E4%B8%8D%E9%99%90:%E4%B8%8D%E9%99%90:%E4%B8%8D%E9%99%90:"), false);
  assert.equal(applyButtons[0].textContent, "已申请");
  assert.equal(applyButtons[0].disabled, true);
  assert.equal(applyButtons[0].dataset.pending, "false");
  assert.equal(applyButtons[0].classList.items.has("pending"), false);
  assert.equal(applyButtons[0].attrs.has("aria-busy"), false);
  assert.match(savedPanelKey, /^nearby:nearby:/);
  assert.equal(savedPanelHtml, "<section>live-panel</section>");
  assert.equal(savedPageKey, "route:nearby");

  const onlineCardAfterApply = context.discoveryUserCard({ uid: "7001", nickname: "海风旅人" }, "online");
  assert.doesNotMatch(onlineCardAfterApply, /data-action="add-friend"/);
  assert.match(onlineCardAfterApply, /class="relationship-label"[^>]*>已申请<\/span>/);
});

test("discovery nearby UI: active filter highlights, reset action, actionable location state, and deduplicated load-more pagination", async () => {
  const apiCalls = [];
  const state = {
    route: "nearby",
    nearbyTab: "online",
    nearbyCustomCityEnabled: false,
    nearbyFilters: {
      online: { gender: "不限", property: "不限", age: "不限", city: "" },
      nearby: { gender: "不限", property: "不限", age: "不限", city: "" },
    },
    friendAppliedPeers: new Set(),
    panelCache: new Map(),
    panelDomCache: new Map(),
  };

  let appendedHtml = "";
  let totalCardCount = 10;
  const countBadge = { textContent: "10 人" };
  let moreWrapHtml = null;
  const moreWrap = {
    set innerHTML(val) {
      moreWrapHtml = val;
    },
    get innerHTML() {
      return moreWrapHtml;
    },
  };
  const gridNode = {
    isConnected: true,
    querySelectorAll(sel) {
      if (sel === ".discovery-user-card[data-uid]") {
        return Array.from({ length: 10 }, (_, idx) => ({ dataset: { uid: String(100 + idx) } }));
      }
      if (sel === ".discovery-user-card") {
        return Array.from({ length: totalCardCount }, () => ({}));
      }
      return [];
    },
    insertAdjacentHTML(_pos, html) {
      appendedHtml += html;
      const matches = html.match(/discovery-user-card/g) || [];
      totalCardCount += matches.length;
    },
  };
  const panelNode = {
    innerHTML: "<section>updated</section>",
    getAttribute: () => null,
    querySelector(sel) {
      if (sel === ".people-grid") return gridNode;
      if (sel === "[data-discovery-count]") return countBadge;
      return null;
    },
  };

  const context = {
    S: state,
    URLSearchParams,
    MATCH_GENDERS: ["不限", "男", "女"],
    MATCH_PROPERTIES: ["双", "Z", "B"],
    DISCOVERY_TABS: ["online", "nearby"],
    DISCOVERY_AGES: ["不限", "18-24", "25-34", "35-44", "45+"],
    esc: (v) => String(v ?? ""),
    itemsOf: (d) => (Array.isArray(d?.items) ? d.items : []),
    seedEntityPresence: () => {},
    applyCapabilities: () => {},
    canOpenPrivateChatEntry: () => false,
    presenceBadgeHtml: () => '<span class="presence-badge presence-online">在线</span>',
    avatarHtml: () => "",
    errorInfo: (d, fallback) => ({ title: d?.error || fallback, detail: "" }),
    requireApiSuccess: (res) => res,
    $: (id) => (id === "discovery-panel" ? panelNode : null),
    root: () => ({ querySelectorAll: () => [] }),
    rememberPanelSnapshot: () => {},
    rememberPanelDomSnapshot: () => {},
    rememberCurrentPageSnapshot: () => {},
    routeCacheKey: (r) => `route:${r}`,
    api: async (url) => {
      apiCalls.push(url);
      if (url.includes("page=2")) {
        return {
          data: {
            ok: true,
            source_count: 12,
            items: [
              { uid: "102", nickname: "重复用户" },
              { uid: "201", nickname: "新增用户甲" },
              { uid: "202", nickname: "新增用户乙" },
            ],
          },
        };
      }
      return {
        data: {
          ok: true,
          source_count: 4,
          items: [{ uid: "203", nickname: "尾页用户丙" }],
        },
      };
    },
  };
  vm.createContext(context);
  vm.runInContext(
    userCardSource + "\n" + discoverySource,
    context
  );

  // Default panel has no reset button clutter and renders load-more when source_count >= 10
  const page1Items = Array.from({ length: 10 }, (_, idx) => ({ uid: String(100 + idx), nickname: `用户${idx}` }));
  const defaultHtml = context.discoveryPanelHtml({ ok: true, items: page1Items, source_count: 10, count: 10 }, "online");
  assert.doesNotMatch(defaultHtml, /nearby-reset-filters/);
  assert.match(defaultHtml, /<details class="discovery-filters">/);
  assert.doesNotMatch(defaultHtml, /class="filter-summary"/);
  assert.match(defaultHtml, /data-action="nearby-load-more" data-tab="online" data-page="2"/);

  // The badge reflects rendered people, not a raw total, and the previous 50-person cap is gone.
  const longList = Array.from({ length: 61 }, (_, uid) => ({ uid: String(301 + uid), nickname: `访客${uid}` }));
  const large = context.discoveryPanelHtml({ ok: true, items: [...longList, longList[0]], has_more: false }, "online");
  assert.equal((large.match(/discovery-user-card/g) || []).length, 61);
  assert.match(large, /data-discovery-count>61 人/);
  assert.doesNotMatch(large, /nearby-load-more/);

  // Applying non-default filters highlights active fields, exposes reset button, and empty result provides quick reset
  context.applyDiscoveryFilterValues("online", { gender: "女", property: "不限", age: "25-34" });
  const filteredEmptyHtml = context.discoveryPanelHtml({ ok: true, items: [], source_count: 0, count: 0 }, "online");
  assert.match(filteredEmptyHtml, /class="filter-summary"/);
  assert.match(filteredEmptyHtml, /性别 女 · 年龄 25-34/);
  assert.match(filteredEmptyHtml, /重置筛选条件/);
  const filtered = context.discoveryPanelHtml({ ok: true, items: [], count: 10, source_count: 10 }, "online");
  assert.match(filtered, /data-discovery-count>0 人/);
  assert.match(filtered, /这一页没有符合条件的人/);
  assert.match(filtered, /data-discovery-grid/);
  assert.match(filtered, /nearby-load-more/);
  assert.equal(context.discoveryHasMorePages({ has_more: true, source_count: 2 }, 0), true);

  // Location-required state offers direct navigation to profile settings and online fallback
  const locationMissingHtml = context.discoveryPanelHtml({ ok: true, location_required: true, items: [] }, "nearby");
  assert.match(locationMissingHtml, /data-route="me">前往完善资料<\/button>/);
  assert.match(locationMissingHtml, /data-action="nearby-tab" data-tab="online">查看在线列表<\/button>/);

  // Load more page 2 deduplicates uid 102, appends 201 & 202, updates count to 12, advances page to 3, and clears pending state
  const moreBtn = {
    dataset: { tab: "online", page: "2", pending: "true" },
    disabled: true,
    textContent: "加载更多",
    classList: { remove() {} },
    removeAttribute() {},
    closest: (sel) => (sel === "[data-discovery-more]" ? moreWrap : null),
  };
  await context.loadMoreDiscoveryPeople(moreBtn);
  assert.equal(apiCalls.length, 1);
  assert.match(apiCalls[0], /^\/api\/match\/online-users\?page=2&gender=%E5%A5%B3/);
  assert.doesNotMatch(appendedHtml, /重复用户/);
  assert.match(appendedHtml, /新增用户甲/);
  assert.match(appendedHtml, /新增用户乙/);
  assert.equal(countBadge.textContent, "12 人");
  assert.equal(moreBtn.dataset.page, "3");
  assert.equal(moreBtn.disabled, false);
  assert.equal(moreBtn.dataset.pending, "false");

  // Load more page 3 with source_count=4 (<10) appends final user and transitions footer to end note
  await context.loadMoreDiscoveryPeople(moreBtn);
  assert.equal(apiCalls.length, 2);
  assert.match(apiCalls[1], /page=3/);
  assert.equal(countBadge.textContent, "13 人");
  assert.match(moreWrapHtml, /已显示全部用户/);

  // Two entirely filtered pages are not proof of exhaustion. Advancing is always user-triggered.
  moreWrapHtml = null;
  state.nearbyTab = moreBtn.dataset.tab = "nearby";
  moreBtn.dataset.page = "2";
  context.api = async (url) => {
    apiCalls.push(url);
    return { data: { ok: true, source_count: 12, items: [] } };
  };
  await context.loadMoreDiscoveryPeople(moreBtn);
  assert.equal(apiCalls.length, 4);
  assert.equal(moreBtn.dataset.page, "4");
  assert.equal(moreBtn.textContent, "继续查找");
  assert.equal(moreWrapHtml, null);

  // Switching filters or tabs before the old page arrives must not mix results or counters.
  state.nearbyLoadSeq = 4;
  const applied = [];
  context.applyCapabilities = (data) => applied.push(data);
  context.api = async () => {
    state.nearbyLoadSeq += 1;
    return { data: { ok: true, capabilities: { nearby_custom_city: false }, items: [{ uid: "290", nickname: "上轮筛选" }] } };
  };
  await context.loadMoreDiscoveryPeople(moreBtn);
  assert.equal(moreBtn.dataset.page, "4");
  assert.doesNotMatch(appendedHtml, /上轮筛选/);
  assert.deepEqual(applied, []);
  assert.equal(countBadge.textContent, "13 人");

  // Reset restores default filters
  context.resetDiscoveryFilters("online");
  assert.deepEqual(JSON.parse(JSON.stringify(context.discoveryFilterState("online"))), {
    gender: "不限",
    property: "不限",
    age: "不限",
    city: "",
  });
});
test("moments UI: collapsible long content, interactive topics, active visibility scope, and optimistic like with error rollback", async () => {
  let cacheCleared = 0;
  let pendingLike = null;
  let pendingCommentLike = null;
  const toasts = [];
  const context = {
    S: { user: { uid: "42" } },
    MOMENT_CONTENT_COLLAPSE_CHARS: 180,
    MOMENT_CONTENT_COLLAPSE_LINES: 6,
    esc: (v) =>
      String(v ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;"),
    mediaUrl: (v) => String(v || ""),
    avatarHtml: (u) => (u ? `<span class="avatar"><img src="${u}" /></span>` : ""),
    clearMomentCache: () => {
      cacheCleared += 1;
    },
    toastEnv: (data, fallback) => {
      toasts.push(data?.message || fallback);
      return Boolean(data?.ok);
    },
    api: (url) => {
      if (url === "/api/social/like-post") return pendingLike.promise;
      if (url === "/api/moments/comment-like") return pendingCommentLike.promise;
      throw new Error(`Unexpected url ${url}`);
    },
  };
  vm.createContext(context);
  vm.runInContext(
    [
      fn(app, "momentMediaHtml"),
      iconSource,
      fn(app, "momentOwnershipMenu"),
      fn(app, "momentReactionContent"),
      fn(app, "renderMomentCard"),
      fn(app, "toggleMomentPostLike"),
      fn(app, "toggleMomentCommentLike"),
    ].join("\n"),
    context
  );

  // Short post does not render collapse wrapper
  const shortHtml = context.renderMomentCard({
    id: "p-short",
    author_id: "42",
    is_self: true,
    visibility_scope: "仅好友可见",
    content: "今天天气真好",
    topics: ["周末出游"],
    like_count: 3,
    is_liked: false,
  });
  assert.doesNotMatch(shortHtml, /data-moment-content-wrap/);
  assert.match(shortHtml, /class="is-active-scope" aria-checked="true" data-action="moment-visibility" data-id="p-short" data-scope="仅好友可见"/);
  assert.match(shortHtml, /data-action="moment-topic-search" data-topic="周末出游">\s*<svg [^>]*aria-hidden="true">.*<\/svg><span class="sr-only">话题<\/span><span>周末出游<\/span>\s*<\/button>/);
  assert.match(shortHtml, /<summary [^>]*aria-label="管理动态"[^>]*><svg /);
  assert.equal(shortHtml.match(/<svg class="moment-reaction-icon"/g)?.length, 2);
  assert.match(shortHtml, /data-like-count>3<\/span>/);
  assert.match(shortHtml, /data-comment-count>0<\/span>/);
  const readOnly = context.renderMomentCard({ id: "locked", comment_forbid: true });
  assert.match(readOnly, /class="sr-only">查看评论<\/span>/);

  // Long post (>6 lines) renders collapsed wrapper with 展开全文 button
  const longText = Array.from({ length: 8 }, (_, i) => `第 ${i + 1} 行动态长文内容分享`).join("\n");
  const longHtml = context.renderMomentCard({
    id: "p-long",
    author_id: "88",
    content: longText,
    pictures: ["https://oss.banghua.xin/images/p1.jpg"],
  });
  assert.match(longHtml, /class="moment-content-wrap is-collapsed" data-moment-content-wrap/);
  assert.match(longHtml, /data-action="moment-toggle-content" aria-expanded="false">展开全文<\/button>/);
  assert.match(longHtml, /class="moment-media-item is-loading" data-moment-media-item/);
  assert.doesNotMatch(
    context.renderMomentCard({ id: "p-vid", video: "https://oss.banghua.xin/video/202607/1784275489034.mp4" }),
    /<video[^>]*\scontrols[\s>]/
  );

  // Optimistic post like updates immediately before network finishes, then commits on ok
  function makeLikeBtn(initialLiked, initialCount) {
    const classes = new Set(initialLiked ? ["on"] : []);
    const attrs = new Map([["aria-pressed", initialLiked ? "true" : "false"]]);
    const countNode = { textContent: String(initialCount) };
    return {
      dataset: { id: "p-100", liked: initialLiked ? "1" : "0" },
      offsetWidth: 48,
      countNode,
      classes,
      attrs,
      querySelector: (sel) => (sel === "[data-like-count]" ? countNode : null),
      setAttribute: (k, v) => attrs.set(k, String(v)),
      classList: {
        contains: (c) => classes.has(c),
        add: (c) => classes.add(c),
        remove: (c) => classes.delete(c),
        toggle: (c, force) => {
          const next = force === undefined ? !classes.has(c) : Boolean(force);
          if (next) classes.add(c);
          else classes.delete(c);
          return next;
        },
      },
    };
  }

  pendingLike = deferred();
  const likeBtn = makeLikeBtn(false, 5);
  const likeTask = context.toggleMomentPostLike(likeBtn);
  assert.equal(likeBtn.classes.has("on"), true);
  assert.equal(likeBtn.countNode.textContent, "6");
  assert.equal(likeBtn.attrs.get("aria-pressed"), "true");
  pendingLike.resolve({ ok: true, data: { ok: true } });
  await likeTask;
  assert.equal(cacheCleared, 1);

  // Server rejection cleanly rolls back optimistic like state and count
  pendingLike = deferred();
  const rollbackTask = context.toggleMomentPostLike(likeBtn);
  assert.equal(likeBtn.classes.has("on"), false);
  assert.equal(likeBtn.countNode.textContent, "5");
  pendingLike.resolve({ ok: false, data: { ok: false, message: "操作受限" } });
  await rollbackTask;
  assert.equal(likeBtn.classes.has("on"), true);
  assert.equal(likeBtn.countNode.textContent, "6");
  assert.equal(likeBtn.attrs.get("aria-pressed"), "true");

  // Comment like optimistic update and network error rollback
  pendingCommentLike = deferred();
  const commentBtn = makeLikeBtn(false, 1);
  const commentLikeTask = context.toggleMomentCommentLike(commentBtn);
  assert.equal(commentBtn.classes.has("on"), true);
  assert.equal(commentBtn.countNode.textContent, "2");
  pendingCommentLike.reject(new Error("网络断开"));
  await assert.rejects(commentLikeTask, /网络断开/);
  assert.equal(commentBtn.classes.has("on"), false);
  assert.equal(commentBtn.countNode.textContent, "1");
});

test("moment video playback: poster controls gating, flicker-free preload=auto startup, superseding compat lock, and scroll-host offscreen auto-pause", async () => {
  const pausedMedia = [];
  const apiCalls = [];
  const state = {
    momentVideoCompatEnabled: true,
    momentVideoCompatControllers: new Map(),
    momentVideoCompatActive: null,
    imMediaRetryState: new Map(),
  };

  function makeFakeVideo(postId, source, rectTop = 100, rectBottom = 320, scrollHost = null) {
    const attrs = new Map();
    const startLabelNode = { textContent: "播放视频" };
    const startButton = {
      hidden: false,
      textContent: "播放视频",
      querySelector: (sel) => (sel === "[data-moment-video-start-label]" ? startLabelNode : null),
    };
    const fallbackSpan = { textContent: "" };
    const retryButton = { hidden: true, disabled: true };
    const fallbackBox = {
      hidden: true,
      querySelector: (sel) => (sel === "span" ? fallbackSpan : null),
    };
    const wrap = {
      dataset: { videoWrapState: "poster" },
      classes: new Set(),
      classList: {
        toggle: (c, force) => {
          if (force) wrap.classes.add(c);
          else wrap.classes.delete(c);
        },
      },
      querySelector: (sel) => {
        if (sel === '[data-action="play-moment-video"]') return startButton;
        if (sel === "[data-playback-fallback]") return fallbackBox;
        if (sel === '[data-action="retry-chat-playback"]') return retryButton;
        if (sel === 'video[data-moment-video="true"]') return video;
        return null;
      },
    };
    const video = {
      isConnected: true,
      hidden: false,
      paused: true,
      controls: false,
      preload: "none",
      readyState: 0,
      currentSrc: "",
      src: "",
      error: null,
      loadCalls: 0,
      playCalls: 0,
      dataset: {
        postId,
        originalSource: source,
        mediaSource: source,
        mediaMode: "original",
        videoState: "poster",
      },
      wrap,
      startButton,
      startLabelNode,
      fallbackSpan,
      fallbackBox,
      matches: (sel) => sel.includes("data-moment-video") || sel === "video" || sel.includes("video"),
      closest: (sel) => {
        if (sel === "[data-playback-wrap]") return wrap;
        if (sel === "#profile-dialog-body, #im-log") return scrollHost;
        return null;
      },
      getAttribute: (k) => (k === "src" ? video.src || null : attrs.get(k) ?? null),
      setAttribute: (k, v) => attrs.set(k, String(v)),
      removeAttribute: (k) => {
        if (k === "src") video.src = "";
        attrs.delete(k);
      },
      load: () => {
        video.loadCalls += 1;
      },
      play: async () => {
        video.playCalls += 1;
        video.paused = false;
      },
      pause: () => {
        if (!video.paused) pausedMedia.push(postId);
        video.paused = true;
      },
      getBoundingClientRect: () => ({ top: rectTop, bottom: rectBottom }),
      addEventListener: () => {},
    };
    return video;
  }

  const otherPlaying = makeFakeVideo("other-playing", "https://oss.banghua.xin/video/202607/10000000001.mp4");
  otherPlaying.paused = false;
  const freshPosterVideo = makeFakeVideo("fresh-1", "https://oss.banghua.xin/video/202607/10000000002.mp4");
  const scrollHost = { getBoundingClientRect: () => ({ top: 80, bottom: 420 }) };
  const clippedInProfileDialog = makeFakeVideo("clipped-dialog", "https://oss.banghua.xin/video/202607/10000000003.mp4", 470, 620, scrollHost);
  clippedInProfileDialog.paused = false;
  const fullscreenVideo = makeFakeVideo("fullscreen-vid", "https://oss.banghua.xin/video/202607/10000000004.mp4", -400, -200, null);
  fullscreenVideo.paused = false;

  const allVideos = [otherPlaying, freshPosterVideo, clippedInProfileDialog, fullscreenVideo];
  const pollHoldA = deferred();

  const context = {
    S: state,
    AbortController,
    DOMException,
    HTMLMediaElement: { HAVE_CURRENT_DATA: 2, HAVE_FUTURE_DATA: 3 },
    MOMENT_VIDEO_COMPAT_TIMEOUT_MS: 60000,
    MOMENT_VIDEO_COMPAT_POLL_DELAYS_MS: [50, 100],
    ApiRequestError: class ApiRequestError extends Error {},
    AuthExpiredError: class AuthExpiredError extends Error {},
    window: { innerHeight: 800, addEventListener: () => {}, removeEventListener: () => {} },
    document: {
      documentElement: { clientHeight: 800 },
      fullscreenElement: fullscreenVideo,
      querySelectorAll: (sel) => {
        if (sel === "video, audio" || sel.includes('video[data-moment-video="true"]')) return allVideos;
        return [];
      },
    },
    requestAnimationFrame: (cb) => cb(),
    setTimeout,
    clearTimeout,
    localizedSystemText: (v, fb) => String(v || fb),
    clearChatMediaRetryState: () => {},
    api: async (url, opts = {}) => {
      apiCalls.push(url);
      if (url === "/api/media/compat-video/prepare") {
        const payload = JSON.parse(opts.body);
        if (payload.post_id === "compat-A") {
          return {
            ok: true,
            data: {
              status: "processing",
              status_url: `/api/media/compat-video/${"a".repeat(64)}/status`,
            },
          };
        }
        return {
          ok: true,
          data: {
            status: "ready",
            playback_url: `/api/media/compat-video/${"b".repeat(64)}/play`,
          },
        };
      }
      if (url.endsWith("/status")) {
        return pollHoldA.promise;
      }
      throw new Error(`Unexpected url ${url}`);
    },
  };
  vm.createContext(context);
  vm.runInContext(
    [
      fn(app, "setChatPlaybackFallback"),
      fn(app, "isMomentVideo"),
      fn(app, "setMomentVideoState"),
      fn(app, "setMomentVideoStartLabel"),
      fn(app, "setMomentVideoStartVisible"),
      fn(app, "cancelMomentVideoCompatibility"),
      fn(app, "startMomentVideoPlayback"),
      fn(app, "momentVideoCompatUrl"),
      fn(app, "setMomentVideoFallback"),
      fn(app, "cancelPendingVideoFrameCallback"),
      fn(app, "failMomentVideoCompatibility"),
      fn(app, "applyMomentVideoCompatibility"),
      fn(app, "momentVideoFailureText"),
      fn(app, "isTransientMomentVideoRequest"),
      fn(app, "momentVideoRequestFailure"),
      fn(app, "waitForMomentVideoPoll"),
      fn(app, "prepareMomentVideoCompatibility"),
      fn(app, "pauseOtherPlayingMedia"),
      fn(app, "pauseOffscreenMomentVideos"),
    ].join("\n"),
    context
  );

  // 1. Controls remain hidden in poster state, then enable when starting playback without double load()
  context.setMomentVideoState(freshPosterVideo, "poster");
  assert.equal(freshPosterVideo.controls, false);
  await context.startMomentVideoPlayback(freshPosterVideo);
  assert.equal(otherPlaying.paused, true);
  assert.equal(freshPosterVideo.preload, "auto");
  assert.equal(freshPosterVideo.controls, true);
  assert.equal(freshPosterVideo.loadCalls, 0);
  assert.equal(freshPosterVideo.playCalls, 1);

  // 2. Scroll-host offscreen auto-pause pauses video scrolled below #profile-dialog-body even if still inside window.innerHeight, while sparing fullscreen video
  clippedInProfileDialog.paused = false;
  fullscreenVideo.paused = false;
  context.pauseOffscreenMomentVideos();
  assert.equal(clippedInProfileDialog.paused, true);
  assert.equal(fullscreenVideo.paused, false);

  // 3. Superseding compat lock: starting compat on video B cancels video A's background polling cleanly instead of failing video B
  const videoA = makeFakeVideo("compat-A", "https://oss.banghua.xin/video/202607/10000000010.mov");
  videoA.dataset.playbackRequested = "1";
  const videoB = makeFakeVideo("compat-B", "https://oss.banghua.xin/video/202607/10000000011.mov");
  videoB.dataset.playbackRequested = "1";
  const taskA = context.prepareMomentVideoCompatibility(videoA);
  await new Promise((r) => setTimeout(r, 15));
  assert.equal(state.momentVideoCompatActive, videoA);

  await context.prepareMomentVideoCompatibility(videoB);
  await taskA;
  assert.equal(videoA.dataset.videoState, "failed");
  assert.match(videoA.fallbackSpan.textContent, /兼容版本仍在后台准备/);
  assert.equal(videoB.dataset.mediaMode, "compat");
  assert.equal(videoB.preload, "auto");
  assert.match(videoB.src, /^\/api\/media\/compat-video\/b{64}\/play$/);
});

test("moment image loading & gallery viewer: progressive skeleton, orientation tagging, retry fallback, adjacent preloading, and viewer zoom/pan reset", () => {
  const preloaded = [];
  function FakeImage() {
    const img = {
      decoding: "",
      referrerPolicy: "",
      _src: "",
      set src(v) {
        this._src = v;
        preloaded.push(v);
      },
      get src() {
        return this._src;
      },
    };
    return img;
  }

  const scheduledTimers = [];
  const viewerImg = {
    style: { transform: "" },
    offsetWidth: 300, offsetHeight: 100,
    parentElement: { clientWidth: 300, clientHeight: 480 },
    classes: new Set(),
    classList: {
      remove: (c) => viewerImg.classes.delete(c),
      toggle: (c, force) => {
        if (force) viewerImg.classes.add(c);
        else viewerImg.classes.delete(c);
      },
    },
  };
  const zoomBtn = {
    hidden: false,
    textContent: "放大",
    querySelector: (sel) => sel === "span" ? zoomBtn : null,
    classList: { toggle: () => {} },
    attrs: new Map(),
    hasAttribute: (k) => zoomBtn.attrs.has(k),
    setAttribute: (k, v) => zoomBtn.attrs.set(k, String(v)),
  };
  const fakeDialog = {
    open: true,
    querySelector: (sel) => {
      if (sel === "[data-viewer-image]") return viewerImg;
      if (sel === '[data-action="zoom-viewer-media"]') return zoomBtn;
      return null;
    },
  };

  const context = {
    S: { momentImageRetryState: new Map() },
    MOMENT_IMAGE_RETRY_DELAYS_MS: [900, 2200],
    Image: FakeImage,
    $: (id) => (id === "chat-media-viewer" ? fakeDialog : null),
    mediaUrl: (v) => String(v || ""),
    avatarRetryUrlIsSafe: () => true,
    requestAnimationFrame: (cb) => cb(),
    setTimeout: (cb, ms) => {
      scheduledTimers.push({ cb, ms });
      return scheduledTimers.length;
    },
  };
  vm.createContext(context);
  vm.runInContext(
    "const mediaGalleryPreloadCache = new Map();\n" +
      "const mediaViewerZoomState = { scale: 1, tx: 0, ty: 0, pointers: new Map(), pinch: null };\n" +
      [
        fn(app, "annotateMomentSingleImageOrientation"),
        fn(app, "hydrateMomentMediaItems"),
        fn(app, "momentImageRetryState"),
        fn(app, "setMomentImageFallback"),
        fn(app, "handleMomentImageLoad"),
        fn(app, "reloadMomentMediaImage"),
        fn(app, "handleMomentImageError"),
        fn(app, "applyMediaViewerZoomDom"),
        fn(app, "resetMediaViewerZoom"),
        fn(app, "setMediaViewerZoom"),
        fn(app, "toggleMediaViewerZoom"),
        fn(app, "preloadMediaGalleryUrl"),
        fn(app, "preloadAdjacentGalleryImages"),
      ].join("\n"),
    context
  );

  // 1. Single-image orientation tagging & loading skeleton transition
  const singleGrid = {};
  const fallbackButton = { hidden: true, textContent: "" };
  const itemClasses = new Set(["is-loading"]);
  const mediaItem = {
    dataset: {},
    style: { setProperty(key, value) { this[key] = value; } },
    classList: {
      add: (...cs) => cs.forEach((c) => itemClasses.add(c)),
      remove: (...cs) => cs.forEach((c) => itemClasses.delete(c)),
      toggle: (c, force) => {
        if (force) itemClasses.add(c);
        else itemClasses.delete(c);
      },
    },
    closest: (sel) => (sel === ".moment-media-grid.media-count-1" ? singleGrid : null),
    querySelector: (sel) => (sel === '[data-action="retry-moment-image"]' ? fallbackButton : null),
  };
  const momentImg = {
    isConnected: true,
    complete: false,
    loading: "lazy",
    fetchPriority: "auto",
    naturalWidth: 400,
    naturalHeight: 1200,
    hidden: false,
    src: "https://oss.banghua.xin/images/tall.jpg",
    dataset: { momentImageSource: "https://oss.banghua.xin/images/tall.jpg" },
    closest: (sel) => (sel === "[data-moment-media-item]" ? mediaItem : null),
    removeAttribute: () => {
      momentImg.src = "";
    },
  };
  const firstCard = { querySelectorAll: () => [momentImg] };
  context.hydrateMomentMediaItems({ querySelectorAll: (sel) => (sel === "[data-post-card]" ? [firstCard] : []) });
  assert.equal(momentImg.loading, "eager");
  assert.equal(momentImg.fetchPriority, "high");

  context.handleMomentImageLoad(momentImg);
  assert.equal(itemClasses.has("is-loading"), false);
  assert.equal(itemClasses.has("is-loaded"), true);
  assert.equal(mediaItem.dataset.orientation, "ultra-tall");
  assert.equal(mediaItem.style["--photo-ratio"], String(400 / 1200));
  assert.equal(mediaItem.style["--photo-limit"], "600px");

  // 2. Transient errors retry automatically twice before exposing retry button
  context.handleMomentImageError(momentImg);
  assert.equal(scheduledTimers.length, 1);
  assert.equal(scheduledTimers[0].ms, 900);
  assert.equal(fallbackButton.hidden, true);
  scheduledTimers[0].cb();

  context.handleMomentImageError(momentImg);
  assert.equal(scheduledTimers.length, 2);
  assert.equal(scheduledTimers[1].ms, 2200);
  scheduledTimers[1].cb();

  context.handleMomentImageError(momentImg);
  assert.equal(momentImg.hidden, true);
  assert.equal(fallbackButton.hidden, false);
  assert.equal(fallbackButton.textContent, "图片加载失败，点击重试");

  // 3. Gallery adjacent preloading & viewer zoom toggle/reset
  context.preloadAdjacentGalleryImages(
    ["https://oss.banghua.xin/1.jpg", "https://oss.banghua.xin/2.jpg", "https://oss.banghua.xin/3.jpg"],
    0
  );
  assert.deepEqual(preloaded, ["https://oss.banghua.xin/2.jpg", "https://oss.banghua.xin/3.jpg"]);

  context.toggleMediaViewerZoom(fakeDialog);
  assert.equal(zoomBtn.textContent, "还原");
  assert.equal(zoomBtn.attrs.get("aria-pressed"), "true");
  assert.match(viewerImg.style.transform, /scale\(2\.00\)/);

  vm.runInContext("mediaViewerZoomState.tx = 310; mediaViewerZoomState.ty = -150;", context);
  context.applyMediaViewerZoomDom(fakeDialog);
  assert.match(viewerImg.style.transform, /translate3d\(150px, 0px, 0\)/);
  assert.equal(zoomBtn.attrs.get("aria-label"), "还原");

  context.resetMediaViewerZoom(fakeDialog);
  assert.equal(zoomBtn.textContent, "放大");
  assert.equal(zoomBtn.attrs.get("aria-pressed"), "false");
  assert.equal(viewerImg.style.transform, "");
});

test("native discovery filters commit together, preserve other tabs and enforce city permissions", () => {
  const state = { nearbyTab: "online", nearbyCustomCityEnabled: false, nearbyFilters: {} };
  const c = vm.createContext({
    S: state, esc: String, DISCOVERY_TABS: ["online", "nearby"],
    MATCH_GENDERS: ["不限", "男", "女"], MATCH_PROPERTIES: ["双"], DISCOVERY_AGES: ["不限", "25-34"],
  });
  vm.runInContext(discoverySource, c);
  const filters = c.applyDiscoveryFilterValues("online", { gender: "女", property: "双", age: "25-34" });
  const form = c.discoveryFilterFormHtml("online", filters);
  assert.equal((form.match(/<select name=/g) || []).length, 3);
  assert.match(form, /<option value="女" selected>/);
  assert.match(form, /性别 女 · 属性 双 · 年龄 25-34/);
  assert.match(form, /type="submit" class="btn primary">应用筛选/);
  assert.doesNotMatch(form, /name="city"|nearby-select-option/);
  assert.throws(() => c.applyDiscoveryFilterValues("nearby", { city: "上海" }), /管理员授权/);
  assert.throws(() => c.applyDiscoveryFilterValues("online", { age: "bad" }), /年龄/);
  state.nearbyCustomCityEnabled = true;
  const nearby = c.applyDiscoveryFilterValues("nearby", { city: " 上海 " });
  assert.match(c.discoveryFilterFormHtml("nearby", nearby), /name="city" value="上海"/);
  assert.equal(c.discoveryFilterState("online").age, "25-34");
  assert.equal(c.resetDiscoveryFilters("nearby").city, "");
});

function momentViewContext({ enabled = false, view } = {}) {
  const calls = [], messages = [], timers = new Set(), invalidations = [];
  const state = {
    route: "moments", momentsTab: "推荐", sessionGeneration: 1,
    momentViewTaskEnabled: enabled, momentViewPending: null,
    momentViewedIds: new Set(),
  };
  const card = (id, profile = false) => ({
    isConnected: true, dataset: { postId: id },
    closest: (selector) => selector === (profile ? "#profile-moment-feed" : "#moment-feed") ? {} : null,
    contains: (target) => target === "visible",
    getBoundingClientRect: () => ({ top: 40, bottom: 260, height: 220, left: 20, right: 320 }),
  });
  const c = vm.createContext({
    S: state, MOMENT_VIEW_DWELL_MS: 650, esc: String, console: { info() {} },
    document: { hidden: false, elementFromPoint: () => "visible" },
    window: { innerHeight: 800, innerWidth: 400 },
    isCurrentAuthenticatedSession: (generation) => generation === state.sessionGeneration,
    clearViewCacheKey: (key) => invalidations.push(key), suspendMomentVideos: () => {},
    toast: (msg) => messages.push(msg),
    setTimeout: (run) => { timers.add(run); return run; }, clearTimeout: (run) => timers.delete(run),
    api: async (url, options) => {
      calls.push([url, options.body && JSON.parse(options.body)]);
      if (url === "/api/moments/view") return view ? view() : { ok: true, data: { ok: true } };
      throw new Error("The browser must not query or claim a reward while reporting a view");
    },
  });
  const parts = [
    "resetMomentViewSession", "showMomentReward",
    "validMomentTrackPostId", "momentCardInTrackableFeed", "momentCardIsVisible", "resetMomentCardViewTracking",
    "scanVisibleMomentCards", "reportMomentView", "isBrowseMomentsTaskTitle", "knownCount", "taskCard",
  ];
  vm.runInContext(parts.map((name) => fn(app, name)).join("\n"), c);
  return { c, card, state, calls, messages, timers, invalidations };
}

test("short, covered and personal views do not start a task or send a view", async () => {
  const h = momentViewContext({ enabled: true });
  const item = h.card("8801");
  h.c.momentAtReadingPoint = () => item;
  h.c.scanVisibleMomentCards();
  h.c.scanVisibleMomentCards();
  assert.equal(h.timers.size, 1);
  h.c.momentAtReadingPoint = () => null;
  h.c.scanVisibleMomentCards();
  assert.equal(h.timers.size, 0);
  h.c.document.elementFromPoint = () => "dialog";
  await h.c.reportMomentView(item);
  h.c.document.elementFromPoint = () => "visible";
  h.state.momentsTab = "我的";
  await h.c.reportMomentView(item);
  await h.c.reportMomentView(h.card("0", true));
  assert.deepEqual(h.calls, []);
});

test("one view per post even when profile and cached feed overlap or the response is lost", async () => {
  for (const view of [undefined, () => { throw new Error("lost reply"); }, () => ({ ok: true, data: { ok: true, counted: false } })]) {
    const h = momentViewContext({ view });
    h.state.route = "nearby";
    const request = h.c.reportMomentView(h.card("8801", true));
    h.state.route = "moments";
    await h.c.reportMomentView(h.card("8801"));
    await request;
    h.c.momentAtReadingPoint = () => h.card("8801");
    h.c.scanVisibleMomentCards();
    assert.equal(h.timers.size, 0);
    assert.deepEqual(h.calls, [["/api/moments/view", { post_id: "8801" }]]);
    assert.deepEqual(h.invalidations, view ? [] : ["tasks"]);
  }
});

test("a real view consumes only its server receipt, never a second browser write", async () => {
  for (const [state, expected] of [["claimed", "浏览动态任务奖励已自动领取"],
      ["unknown", "浏览动态奖励领取结果待确认，请在任务奖励中更新进度"], ["active", ""]]) {
    const view = () => ({ ok: true, data: { ok: true, moment_reward: { id: "v", state } } });
    const h = momentViewContext({ enabled: true, view });
    await Promise.all([h.c.reportMomentView(h.card("8801")), h.c.reportMomentView(h.card("8801", true))]);
    assert.deepEqual(h.calls, [["/api/moments/view", { post_id: "8801" }]]);
    assert.deepEqual(h.messages, expected ? [expected] : []);
    assert.deepEqual(h.invalidations, state === "claimed" ? ["tasks", "wallet", "me"] : ["tasks"]);
  }
});

test("failed views, revoked permission and previous sessions cannot show a reward", async () => {
  for (const revoke of [false, true]) {
    const pending = deferred();
    const h = momentViewContext({ enabled: true, view: () => pending.promise });
    const request = h.c.reportMomentView(h.card("8801"));
    if (revoke) h.state.momentViewTaskEnabled = false;
    else h.state.sessionGeneration++;
    pending.resolve({ ok: true, data: { ok: true, moment_reward: { id: "v", state: "claimed" } } });
    await request;
    assert.equal(h.calls.length, 1);
    assert.equal(h.messages.length, 0);
  }
  for (const view of [() => ({ ok: false }), () => ({ ok: true, data: {
    ok: true, counted: false, moment_reward: { id: "v", state: "claimed" },
  } })]) {
    const failed = momentViewContext({ enabled: true, view });
    await failed.c.reportMomentView(failed.card("8803"));
    assert.deepEqual(failed.calls, [["/api/moments/view", { post_id: "8803" }]]);
    assert.deepEqual(failed.messages, []);
  }
});

test("task cards only link to the feed or explicitly claim a reward; no automated browsing", () => {
  const { c } = momentViewContext();
  const task = { id: "v", title: "浏览动态", progress: 5, total: 10, reward: "匹配卡一张" };
  assert.match(c.taskCard(task), /data-route="moments">查看动态/);
  assert.match(c.taskCard(task), /<progress [^>]*value="5" max="10"/);
  for (const info of [
    { progress_known: false }, { progress: null }, { progress: "" }, { total: 0 },
    { progress: -1 }, { is_inactive: true }, { is_claimed: true }, { claim_pending: true },
    { is_chat_task: true, chat_sent_today: 8 },
  ]) assert.doesNotMatch(c.taskCard({ ...task, ...info }), /<progress|NaN/);
  assert.doesNotMatch(c.taskCard(task), /receive-task|assist-moment-task/);
  assert.match(c.taskCard({ ...task, progress: 10 }), /data-action="receive-task"/);
  assert.match(c.taskCard({ ...task, auto_receive: true }), /浏览达标后自动领取/);
  assert.doesNotMatch(c.taskCard(task), /自动领取/);
  const pending = c.taskCard({ ...task, claim_pending: true, progress: 10, can_receive: true });
  assert.match(pending, /领取结果待确认/);
  assert.doesNotMatch(pending, /<button|receive-task|已领取/);
  const pendingChat = c.taskCard({ ...task, title: "每日聊天", is_chat_task: true,
    can_check_chat_reward: true, chat_sent_today: 12, claim_pending: true });
  assert.match(pendingChat, /领取结果待确认/);
  assert.doesNotMatch(pendingChat, /receive-task|核对并领取/);
  assert.doesNotMatch(c.taskCard({ ...task, is_claimed: true }), /<button/);
  assert.match(c.taskCard({ ...task, status_text: "unclaimed" }), /data-route="moments"/);
  for (const progress of [5, 10]) {
    const expired = c.taskCard({ ...task, progress, is_inactive: true, status_text: "已过期" });
    assert.match(expired, /已过期/);
    assert.doesNotMatch(expired, /<button|待领取/);
  }
  assert.doesNotMatch(c.taskCard({ ...task, title: "发布动态" }), /<button/);
  assert.match(c.taskCard({ ...task, title: "每日聊天" }), /奖励 匹配卡一张/);
});
