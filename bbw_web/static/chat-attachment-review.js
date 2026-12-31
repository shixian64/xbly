// Loaded after a local selection. The host owns the session and sending;
// this dialog can only return the ordered files, or an empty selection.
export function reviewAttachments({ kind, items, recipient, formatSize, signal }) {
  if (signal.aborted || !items.length) return Promise.resolve([]);
  const flash = kind === "flash";
  const label = { image: "图片", video: "视频", flash: "闪图", file: "文件" }[kind];
  const dialog = document.createElement("dialog");
  dialog.className = "chat-attachment-review";
  dialog.id = flash ? "chat-flash-confirm" : "chat-upload-review";
  dialog.setAttribute("aria-labelledby", "chat-review-title");
  dialog.setAttribute("aria-describedby", "chat-review-to chat-review-note");
  dialog.innerHTML = `
    <div class="chat-review-scroll" role="region" aria-label="附件预览" tabindex="0" autofocus>
      <div>
        <h2 id="chat-review-title"></h2>
        <p id="chat-review-to">发送给 <bdi></bdi></p>
      </div>
      <p id="chat-review-note" hidden></p>
      <p class="chat-review-error" role="alert" hidden></p>
      <div class="chat-review-stage" hidden></div>
      <div class="chat-review-caption" aria-live="polite" aria-atomic="true">
        <bdi></bdi><span></span>
      </div>
      <div class="chat-review-rail" role="group" aria-label="按发送顺序预览图片" hidden></div>
      <div class="chat-review-edit" hidden>
        <button type="button" class="btn quiet" data-move="-1">前移</button>
        <button type="button" class="btn quiet" data-move="1">后移</button>
        <button type="button" class="btn secondary" data-remove>移除</button>
      </div>
    </div>
    <footer>
      <button type="button" class="btn secondary" data-cancel>取消</button>
      <button type="button" class="btn primary" data-send></button>
    </footer>`;
  const find = (selector) => dialog.querySelector(selector);
  const stage = find(".chat-review-stage");
  const rail = find(".chat-review-rail");
  const cancel = find("[data-cancel]");
  const send = find("[data-send]");
  const note = find("#chat-review-note");
  const problem = find(".chat-review-error");
  find("h2").textContent = "确认发送" + label;
  find("#chat-review-to bdi").textContent = recipient;
  if (flash) {
    cancel.dataset.flashCancel = "";
    send.dataset.flashSend = "";
    note.textContent = "对方按住后仅显示 5 秒。松手或页面失焦时会隐藏，但无法阻止系统截图。";
    note.hidden = false;
  }

  let current = Math.max(0, items.findIndex((item) => item.error));
  function release(item) {
    if (item.url) URL.revokeObjectURL(item.url);
    item.url = "";
  }

  function renderPreview(item) {
    stage.replaceChildren();
    stage.hidden = kind === "file" || (items.length === 1 && !!item.error);
    if (stage.hidden) return;
    if (item.error) {
      stage.textContent = "这张图片不可用";
      return;
    }
    const video = kind === "video";
    const media = document.createElement(video ? "video" : "img");
    if (video) {
      media.preload = "metadata";
      media.controls = true;
      media.playsInline = true;
      media.disableRemotePlayback = true;
    } else {
      media.alt = "待发送" + label + "预览";
    }
    media.onerror = () => {
      if (media.parentNode === stage) stage.textContent = "当前浏览器无法预览，请核对文件名和大小。";
    };
    media.src = item.url;
    stage.append(media);
  }

  function render(focus = false) {
    const item = items[current];
    const count = items.length;
    renderPreview(item);
    find(".chat-review-caption bdi").textContent = item.file.name;
    const position = count > 1 ? "第 " + (current + 1) + " 张，共 " + count + " 张 · " : "";
    find(".chat-review-caption span").textContent = position + formatSize(item.file.size).replace(" ", "\u00a0");
    const invalid = items.findIndex((entry) => entry.error);
    problem.hidden = invalid < 0;
    problem.textContent = item.error || (invalid < 0 ? "" : "请先移除第 " + (invalid + 1) + " 张不支持的图片。");
    send.disabled = invalid >= 0;
    send.textContent = count > 1 ? "发送 " + count + " 张" : "发送" + label;
    send.setAttribute("aria-label", count > 1 ? send.textContent + "图片" : send.textContent);
    find(".chat-review-edit").hidden = rail.hidden = count === 1;
    if (count === 1) {
      rail.replaceChildren();
      if (focus) cancel.focus({ preventScroll: true });
      return;
    }
    find('[data-move="-1"]').disabled = current === 0;
    find('[data-move="1"]').disabled = current === count - 1;
    rail.replaceChildren(...items.map((entry, index) => {
      const button = entry.button;
      button.setAttribute("aria-pressed", String(index === current));
      button.setAttribute("aria-label", "第 " + (index + 1) + " 张，" + entry.file.name);
      return button;
    }));
    if (focus) {
      item.button.focus({ preventScroll: true });
      item.button.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }

  return new Promise((resolve, reject) => {
    let settled = false;
    function dismiss(confirmed) {
      if (settled) return;
      settled = true;
      signal.removeEventListener("abort", abort);
      if (dialog.open) dialog.close();
      dialog.remove();
      stage.replaceChildren();
      items.forEach(release);
      resolve(confirmed ? items.map((item) => item.file) : []);
    }
    const abort = () => dismiss(false);
    signal.addEventListener("abort", abort, { once: true });
    dialog.addEventListener("cancel", (event) => { event.preventDefault(); abort(); });
    dialog.addEventListener("close", abort, { once: true });
    cancel.onclick = abort;
    send.onclick = () => { if (!send.disabled) dismiss(true); };
    find("[data-remove]").onclick = () => {
      if (items.length <= 1) return;
      release(items.splice(current, 1)[0]);
      current = Math.min(current, items.length - 1);
      render(true);
    };
    dialog.querySelectorAll("[data-move]").forEach((button) => {
      button.onclick = () => {
        const target = current + Number(button.dataset.move);
        if (!items[target]) return;
        [items[target], items[current]] = [items[current], items[target]];
        current = target;
        render(true);
      };
    });
    try {
      for (const item of items) {
        if (!item.error && kind !== "file") item.url = URL.createObjectURL(item.file);
        if (items.length === 1) continue;
        const button = item.button = document.createElement("button");
        button.type = "button";
        if (item.error) {
          button.textContent = "不可用";
        } else {
          const thumb = document.createElement("img");
          thumb.alt = "";
          thumb.loading = "lazy";
          thumb.decoding = "async";
          thumb.src = item.url;
          thumb.onerror = () => { button.textContent = "无预览"; };
          button.append(thumb);
        }
        button.onfocus = () => {
          if (!button.matches(":focus-visible")) return;
          button.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "instant" });
        };
        button.onclick = () => {
          current = items.indexOf(item);
          render(true);
        };
      }
      document.body.appendChild(dialog);
      render();
      dialog.showModal();
      // Keep the recipient in view on entry, even if the first invalid file
      // is off-screen in a long horizontal strip.
      const thumb = items[current].button;
      if (thumb) rail.scrollLeft += Math.max(0, thumb.getBoundingClientRect().right - rail.getBoundingClientRect().right + 5);
      find(".chat-review-scroll").scrollTop = 0;
      dialog.scrollTop = 0;
    } catch (error) {
      reject(error);
      abort();
    }
  });
}
