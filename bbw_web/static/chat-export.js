// Loaded only on explicit export. Never page through the visible log: it is
// bounded, may be a search window, and may contain drafts or failed sends.
const incomplete = () => new Error("未能读取全部聊天记录，没有下载文件。请稍后重试。");
const denied = () => new Error("当前无权导出这段聊天记录。");
const empty = () => new Error("这段聊天没有可导出的记录。");

function csvCell(value) {
  const raw = String(value ?? "");
  const text = /^[\s\uFEFF]*[=+\-@]/u.test(raw) || /^[\t\r\n]/.test(raw) ? "'" + raw : raw;
  return '"' + text.replace(/"/g, '""') + '"';
}

async function csvFile(columns, rows, check, cells = row => row) {
  const chunks = ["\uFEFF", columns.map(csvCell).join(",") + "\r\n"];
  let block = [];
  for (const row of rows) {
    block.push(cells(row).map(csvCell).join(",") + "\r\n");
    if (block.length === 1000) {
      chunks.push(block.join(""));
      block = [];
      await new Promise(resolve => setTimeout(resolve, 0));
      check();
    }
  }
  chunks.push(block.join(""));
  return { blob: new Blob(chunks, { type: "text/csv;charset=utf-8" }), count: rows.length };
}

function pause(ms, signal) {
  return new Promise(resolve => {
    const done = () => {
      clearTimeout(timer);
      signal.removeEventListener("abort", done);
      resolve();
    };
    const timer = setTimeout(done, ms);
    signal.addEventListener("abort", done, { once: true });
  });
}

// Retry the same boundary, never the next page. A permission failure must
// terminate the operation rather than authorize another source or the UI cache.
async function readPage(job, source, params) {
  for (let attempt = 0; ; attempt++) {
    job.check();
    try {
      const data = await job.read(source, params);
      job.check();
      return data;
    } catch (error) {
      job.check();
      if (error.status === 401 || error.status === 403) throw denied();
      // The standalone BFF has no archive route. Once this session has
      // used it, however, a 404 is a missing page, not an empty archive.
      if (error.status === 404 && source === "archive" && !params.cursor && !job.hasArchive) return null;
      // An explicitly unsupported legacy endpoint can be replaced before
      // reading any rows. A temporary failure is not proof of non-support.
      if (source === "legacy" && params.page === 1 && [404, 405, 501].includes(error.status)) return null;
      if (attempt || !error.retryable || error.retryAfterMs > 60000) throw incomplete();
      const delay = error.retryAfterMs || (error.status === 429 ? 60000 : 900);
      job.progress(delay >= 3000
        ? "读取暂时中断，" + Math.ceil(delay / 1000) + " 秒后自动继续…"
        : "读取暂时中断，正在重试…");
      await pause(delay, job.signal);
    }
  }
}

// The APK export has no stable message IDs. Do not collapse identical lines:
// two equal messages may be genuine. Reject a server that ignores the page.
async function legacyTranscript(job) {
  const rows = [];
  const seen = new Set();
  let columns;
  for (let page = 1; ; page++) {
    const data = await readPage(job, "legacy", { page });
    if (!data || (data.format === "history" && data.peer === job.peer)) {
      if (page === 1) return null;
      throw incomplete();
    }
    if (data.format !== "csv-page" || data.peer !== job.peer || data.page !== page ||
        !Array.isArray(data.columns) || data.columns.length < 2 || data.columns.some(c => typeof c !== "string") ||
        !Array.isArray(data.rows) ||
        typeof data.has_more !== "boolean") throw incomplete();
    columns ||= data.columns;
    if (JSON.stringify(columns) !== JSON.stringify(data.columns) ||
        data.rows.some(row => !Array.isArray(row) || row.length !== columns.length)) throw incomplete();
    const signature = JSON.stringify(data.rows);
    if (seen.has(signature) || (data.has_more && !data.rows.length)) throw incomplete();
    seen.add(signature);
    for (const row of data.rows) rows.push(row);
    job.progress("已读取 " + rows.length + " 条消息");
    if (!data.has_more) break;
  }
  if (!rows.length) return null;
  const time = columns.findIndex(c => /^(时间|发送时间|消息时间|time|timestamp)$/i.test(c.trim()));
  if (time >= 0) {
    const dates = new Map(rows.map(row => {
      const value = String(row[time]).trim();
      const date = /^\d{10}(?:\d{3})?$/.test(value) ? Number(value) * (value.length === 10 ? 1000 : 1)
        : Date.parse(value.replace(/^(\d{4}-\d{2}-\d{2}) /, "$1T"));
      return [row, date];
    }));
    if (rows.every(row => Number.isFinite(dates.get(row)))) rows.sort((a, b) => dates.get(a) - dates.get(b));
  }
  return csvFile(columns, rows, job.check);
}

function belongsToChat(row, peer, me) {
  const target = String(row.peer || row.peer_id || row.peerId || row.partnerId || row.partner_id || "").trim();
  const from = String(row.from || row.from_user_id || row.fromUserId || row.sender_id || row.senderId ||
    row.From_Account || row.from_account || "").trim();
  const to = String(row.to || row.to_user_id || row.toUserId || row.receiver_id || row.receiverId ||
    row.To_Account || row.to_account || "").trim();
  if (target && target !== peer) return false;
  if (row.conversationID && row.conversationID !== "C2C" + peer) return false;
  if (!target && !row.conversationID && from !== peer && to !== peer) return false;
  return (!from || from === peer || from === me) && (!to || to === peer || to === me) &&
    (!from || !to || from !== to);
}

async function readHistory(job, index, archive) {
  const seen = new Set();
  let boundary = {};
  let scanned = 0;
  for (;;) {
    const page = await readPage(job, archive ? "archive" : "provider", boundary);
    if (!page && archive && !boundary.cursor) return;
    const { data, rows } = page;
    if (data.history_verified === false || data.context || data.summary || data.source === "history" ||
        (data.peer && String(data.peer) !== job.peer) ||
        (data.has_more != null && typeof data.has_more !== "boolean")) {
      throw incomplete();
    }
    const entries = [];
    for (const row of rows) {
      if (!belongsToChat(row, job.peer, job.me)) continue;
      const entry = job.normalize(row, archive, data);
      entries.push(entry);
      if (entry.delivery === "sent" || entry.revoked) index.add(entry);
    }
    if (rows.length && !entries.length) throw incomplete();
    scanned += entries.length;
    // Archive pages can overlap the live history for a long time. Report
    // work actually done even while the unique-message count stays flat.
    job.progress(archive ? "已核对 " + scanned + " 条归档记录" : "已读取 " + index.size + " 条消息");
    if (archive) {
      const cursor = String(data.next_cursor || "").trim();
      if (!cursor && (data.has_more === false || (!rows.length && data.has_more !== true))) return;
      if (!cursor || seen.has(cursor) || !rows.length) throw incomplete();
      seen.add(cursor);
      boundary = { cursor };
    } else {
      if (data.has_more === false || (!rows.length && data.has_more !== true)) return;
      if (!entries.length) throw incomplete();
      const next = job.bounds(entries);
      const jd = job.jd || data.provider === "jd-chat" || data.source === "jd_chat";
      const before = jd ? next.timestamp : Math.floor(next.timestamp / 1000);
      // TIM sequence numbers are not a conversation-wide cursor.
      const seq = jd ? next.sequence : 0;
      if (!before || (boundary.before && (seq && boundary.before_seq
        ? seq >= boundary.before_seq : before >= boundary.before))) throw incomplete();
      boundary = { before, ...(seq > 0 ? { before_seq: seq } : {}) };
    }
  }
}

function localTime(ms) {
  if (!ms) return "";
  const date = new Date(ms);
  if (!Number.isFinite(date.getTime())) return "";
  const pad = n => String(n).padStart(2, "0");
  return [date.getFullYear(), pad(date.getMonth() + 1), pad(date.getDate())].join("-") + " " +
    [date.getHours(), date.getMinutes(), date.getSeconds()].map(pad).join(":");
}

export async function collectChatRecord(job) {
  if (!job.me || !job.peer || job.peer === job.me) throw denied();
  if (!job.jd) {
    const legacy = await legacyTranscript(job);
    if (legacy) return legacy;
  }
  const index = job.createIndex();
  await readHistory(job, index, false);
  await readHistory(job, index, true);
  job.check();
  if (!index.size) throw empty();
  job.progress("正在生成 CSV 文件…");
  return csvFile(["时间", "发送者", "消息类型", "内容"], index.ordered(), job.check, entry => [
    localTime(entry.timestamp),
    entry.direction === "out" ? "我（" + job.me + "）" : "对方（" + job.peer + "）",
    entry.revoked ? "revoked" : entry.kind,
    entry.revoked ? "[消息已撤回]" : job.content(entry),
  ]);
}

export function showExportProgress(recipient, cancel) {
  const dialog = document.createElement("dialog");
  dialog.className = "account-dialog";
  dialog.id = "chat-export-dialog";
  dialog.setAttribute("aria-labelledby", "chat-export-title");
  dialog.innerHTML = '<header class="account-dialog-head"><h2 id="chat-export-title">导出聊天记录</h2>' +
    '<button type="button" class="btn secondary" autofocus>取消</button></header>' +
    '<div class="account-dialog-body stack"><strong></strong><div role="status" aria-atomic="true">正在读取全部聊天记录…</div>' +
    '<div class="field-help">CSV 文件包含双方的消息。图片、语音等仅记录类型，不下载原文件。</div></div>';
  dialog.querySelector("strong").textContent = recipient;
  dialog.querySelector("button").addEventListener("click", cancel);
  dialog.addEventListener("cancel", event => { event.preventDefault(); cancel(); });
  document.body.appendChild(dialog);
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
  return {
    update(text) { dialog.querySelector('[role="status"]').textContent = text; },
    close() { dialog.close?.(); dialog.remove(); },
  };
}
