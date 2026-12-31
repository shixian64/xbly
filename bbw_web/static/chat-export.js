// Loaded only on explicit export. Never page through the visible log: it is
// bounded, may be a search window, and may contain drafts or failed sends.
const incomplete = () => new Error("未能读取全部聊天记录，没有下载文件。请稍后重试。");
const denied = () => new Error("当前无权导出这段聊天记录。");
const empty = () => new Error("这段聊天没有可导出的记录。");
const interrupted = reason => Object.assign(incomplete(), { reason });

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
      // History and archive GETs can ride out a short provider outage. Never
      // apply this policy to a write, or turn a denial into an archive export.
      const delays = source === "legacy" || error.status === 429 ? [900] : [1200, 3000, 7000];
      if (error.retryAfterMs > 60000) throw incomplete();
      if (!error.retryable || attempt >= delays.length) {
        if (error.retryable && error.status !== 429 && !(error.retryAfterMs > 1000)) {
          throw interrupted("network");
        }
        throw incomplete();
      }
      const delay = error.retryAfterMs || (error.status === 429 ? 60000 : delays[attempt]);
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

function nextProviderPage(job, data, entries, boundary, timeOnly = false) {
  if (data.has_more === false || (!entries.length && data.has_more !== true)) return null;
  if (!entries.length) throw interrupted("page");
  const next = job.bounds(entries);
  const jd = job.jd || data.provider === "jd-chat" || data.source === "jd_chat";
  // TIM sequences are per sender. JD's native OldestCursor instead orders by
  // sequence, then timestamp. Never combine minima from two different rows.
  // Once JD falls back to time, a later sequence on an older row is
  // normal. Keep the timestamp cursor monotonic instead of replaying it.
  const seq = jd && !timeOnly ? next.sequence : 0;
  const anchor = seq && entries.find(entry => Number(entry.sequence) === seq);
  const before = jd ? Number(anchor?.timestamp || next.timestamp) : Math.floor(next.timestamp / 1000);
  if (!Number.isSafeInteger(before) || before <= 0 || !Number.isSafeInteger(seq)) throw interrupted("page");
  if (boundary.before && (seq && boundary.before_seq
    ? seq >= boundary.before_seq : before >= boundary.before)) throw interrupted("cursor");
  return { before, ...(seq > 0 ? { before_seq: seq } : {}) };
}

// The native client requests 21 rows and consumes 20. On a broken next
// page, reread a small *overlapping* window, not a page after a made-up
// cursor. A short list is terminal only with the server's raw-page proof
// and the exact oldest message already seen in this conversation.
function overlapProbe(data, entries, boundary) {
  if (data.provider !== "jd-chat" || data.export_lookahead !== 21) return null;
  const ordered = entries.filter(e => e.id && Number.isSafeInteger(Number(e.sequence)) && Number(e.sequence) > 0 &&
    Number.isSafeInteger(e.timestamp) && e.timestamp > 0).sort((a, b) => Number(a.sequence) - Number(b.sequence));
  const oldest = ordered[0];
  if (!oldest) return null;
  const previous = ordered.find(e => Number(e.sequence) > Number(oldest.sequence));
  const start = previous ? { before: previous.timestamp, before_seq: Number(previous.sequence) } : boundary;
  return { params: { ...start, export_probe: 1 }, id: oldest.id, sequence: Number(oldest.sequence) };
}

async function verifyOverlap(job, probe, boundary) {
  const { data, rows } = await readPage(job, "provider", probe.params);
  if (data.provider !== "jd-chat" || data.export_lookahead !== 21 || data.context || data.summary ||
      data.history_verified === false || (data.peer && String(data.peer) !== job.peer) ||
      !rows.length || rows.length > 21 || !rows.every(row => belongsToChat(row, job.peer, job.me))) return null;
  const entries = rows.map(row => job.normalize(row, false, data));
  if (!entries.some(e => e.id === probe.id && Number(e.sequence) === probe.sequence)) return null;
  if (data.export_tail_verified === true && data.has_more === false && rows.length < 21) {
    return { entries, next: null };
  }
  // A full overlap can reveal a previously missing page. It must progress
  // beyond the OLD cursor before it may replace the interrupted page.
  if (data.has_more !== true || !boundary.before_seq) return null;
  const next = nextProviderPage(job, data, entries, boundary, false);
  if (!next?.before_seq || next.before_seq >= boundary.before_seq) return null;
  return { entries, next, probe: overlapProbe(data, entries, probe.params) };
}

async function historyPage(job, archive, boundary, seen, timeOnly) {
  // Retry an unusable JD sequence cursor with the same timestamp, as the
  // native client does. Subtracting 1ms here can skip a whole group of rows.
  const params = timeOnly ? { before: boundary.before } : boundary;
  const page = await readPage(job, archive ? "archive" : "provider", params);
  if (!page && archive && !boundary.cursor) return { entries: [], next: null };
  const { data, rows } = page;
  if (data.context || data.summary || data.source === "history" ||
      (data.peer && String(data.peer) !== job.peer) ||
      (data.has_more != null && typeof data.has_more !== "boolean")) throw incomplete();
  if (data.history_verified === false) throw interrupted("page");
  const entries = rows.filter(row => belongsToChat(row, job.peer, job.me))
    .map(row => job.normalize(row, archive, data));
  if (rows.length && !entries.length) throw incomplete();
  if (!archive) {
    const clock = timeOnly || Boolean(boundary.before && !boundary.before_seq);
    const next = nextProviderPage(job, data, entries, boundary, clock);
    return { entries, next, probe: next && overlapProbe(data, entries, params) };
  }
  const cursor = String(data.next_cursor || "").trim();
  if (!cursor && (data.has_more === false || (!rows.length && data.has_more !== true))) {
    return { entries, next: null };
  }
  if (!cursor || seen.has(cursor) || !rows.length) throw interrupted("cursor");
  return { entries, next: { cursor } };
}

async function readHistory(job, index, archive, revocations = null) {
  const seen = new Set();
  let boundary = {};
  let scanned = 0;
  let timeOnly = false;
  let probe = null;
  let previousIds;
  while (boundary) {
    let page;
    try {
      try {
        page = await historyPage(job, archive, boundary, seen, timeOnly);
        // A clock-skewed duplicate can have a smaller timestamp without
        // supplying a single older row. Never advance past a replay.
        if (timeOnly && page.next && previousIds && page.entries.every(e => previousIds.has(e.id))) {
          throw interrupted("cursor");
        }
      } catch (error) {
        if (!probe || timeOnly || !["cursor", "page"].includes(error.reason)) throw error;
        job.check();
        job.progress("正在核对聊天记录起点…");
        page = await verifyOverlap(job, probe, boundary);
        if (!page) throw error;
      }
    } catch (error) {
      job.check();
      if (!error.reason) throw error;
      if (boundary.before_seq && !timeOnly && ["cursor", "page"].includes(error.reason)) {
        timeOnly = true;
        job.progress("正在按消息时间核对这一页…");
        continue;
      }
      if (!job.recover) throw error;
      const canArchive = !archive && job.hasArchive && (scanned > 0 || job.peerArchived);
      const choice = await job.recover({
        archive, canArchive, reason: error.reason, count: archive ? scanned : index.size,
      });
      job.check();
      if (canArchive && choice === "archive") return false;
      if (choice !== "retry") throw error;
      timeOnly = false;
      continue;
    }
    job.check();
    for (const entry of page.entries) {
      if (revocations?.isRevoked(entry)) entry.revoked = true;
      if (entry.delivery === "sent" || entry.revoked) index.add(entry);
    }
    scanned += page.entries.length;
    job.progress(archive ? "已核对 " + scanned + " 条归档记录" : "已读取 " + index.size + " 条消息");
    boundary = page.next;
    probe = page.probe;
    previousIds = boundary?.before_seq ? new Set(page.entries.map(e => e.id)) : null;
    if (boundary?.cursor) seen.add(boundary.cursor);
    timeOnly = false;
  }
  return true;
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
  const cloud = job.createIndex();
  const archiveOnly = !(await readHistory(job, cloud, false));
  // An archive-only download requires a separate explicit choice. Do not
  // carry a partial cloud page into it, but still respect newer tombstones.
  const index = archiveOnly ? job.createIndex() : cloud;
  await readHistory(job, index, true, archiveOnly ? cloud : null);
  job.check();
  if (!index.size) throw empty();
  job.progress("正在生成 CSV 文件…");
  const file = await csvFile(["时间", "发送者", "消息类型", "内容"], index.ordered(), job.check, entry => [
    localTime(entry.timestamp),
    entry.direction === "out" ? "我（" + job.me + "）" : "对方（" + job.peer + "）",
    entry.revoked ? "revoked" : entry.kind,
    entry.revoked ? "[消息已撤回]" : job.content(entry),
  ]);
  return { ...file, archiveOnly };
}

export function showExportProgress(recipient, cancel) {
  const dialog = document.createElement("dialog");
  dialog.className = "account-dialog";
  dialog.id = "chat-export-dialog";
  dialog.setAttribute("aria-labelledby", "chat-export-title");
  dialog.innerHTML = '<header class="account-dialog-head"><h2 id="chat-export-title">导出聊天记录</h2>' +
    '<button type="button" class="btn secondary" autofocus>取消</button></header>' +
    '<div class="account-dialog-body stack"><strong></strong><div role="status" aria-atomic="true">正在读取全部聊天记录…</div>' +
    '<div class="field-help">CSV 文件包含双方的消息。图片、语音等仅记录类型，不下载原文件。</div>' +
    '<div class="stack" hidden data-export-actions>' +
    '<button type="button" class="btn primary">继续读取</button>' +
    '<button type="button" class="btn secondary">仅导出已归档记录</button></div></div>';
  dialog.querySelector("strong").textContent = recipient;
  dialog.querySelector("button").addEventListener("click", cancel);
  dialog.addEventListener("cancel", event => { event.preventDefault(); cancel(); });
  document.body.appendChild(dialog);
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
  const actions = dialog.querySelector("[data-export-actions]");
  const help = dialog.querySelector(".field-help");
  const initialHelp = help.textContent;
  const [retry, archiveButton] = actions.querySelectorAll("button");
  const update = text => { dialog.querySelector('[role="status"]').textContent = text; };
  let respond;
  return {
    update,
    recover({ archive, canArchive, reason, count }) {
      const place = archive ? "归档" : "云端";
      const message = reason === "network" ? "暂时无法连接" : "有一页未能核对";
      update(place + message + "。" + (count ? "已保留本次进度：" + count + " 条。" : ""));
      help.textContent = canArchive
        ? "继续读取会从中断处重试。仅导出已归档记录可能缺少云端消息。"
        : "继续读取会从中断处重试，不会下载缺页的文件。";
      archiveButton.hidden = !canArchive;
      actions.hidden = false;
      retry.focus({ preventScroll: true });
      return new Promise(resolve => {
        respond = choice => {
          respond = retry.onclick = archiveButton.onclick = null;
          actions.hidden = true;
          help.textContent = initialHelp;
          update(choice === "archive" ? "正在读取已归档记录…" : "正在继续读取…");
          resolve(choice);
        };
        retry.onclick = () => respond("retry");
        archiveButton.onclick = () => respond("archive");
      });
    },
    close() { respond?.("cancel"); dialog.close?.(); dialog.remove(); },
  };
}
