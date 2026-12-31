// Lazy account tools. A closed dialog owns no cached files or DOM and cannot
// apply a response to a different browser session.
function accountDialog(id, title, { push, finish, current }, trigger) {
  if (document.getElementById(id) || !current() || !trigger.isConnected) return null;
  const dialog = document.createElement("dialog");
  dialog.id = id;
  dialog.className = "account-dialog";
  dialog.setAttribute("aria-labelledby", id + "-title");
  dialog.innerHTML = `<div class="account-dialog-head">
    <h2 id="${id}-title"></h2>
    <button type="button" class="btn secondary small" data-close>取消</button>
  </div><div class="account-dialog-body"></div>`;
  dialog.querySelector("h2").textContent = title;
  const close = dialog.querySelector("[data-close]");
  close.addEventListener("click", () => dialog.close());
  document.body.append(dialog);
  dialog.showModal();
  push(id, () => dialog.close());
  dialog.addEventListener("close", () => {
    finish(id);
    dialog.remove();
    if (current() && trigger.isConnected &&
        (!document.querySelector("dialog[open]") || trigger.closest("dialog[open]"))) {
      trigger.focus({ preventScroll: true });
    }
  }, { once: true });
  return {
    dialog, close, body: dialog.querySelector(".account-dialog-body"),
    active: () => dialog.open && current(),
  };
}

function validImage(file) {
  if (!file || !file.size || file.size > 8 * 1024 * 1024) throw new Error("请选择 8 MB 以内的图片");
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
    throw new Error("请选择 JPG、PNG 或 WebP 图片");
  }
}

async function loadImage(file) {
  validImage(file);
  const src = URL.createObjectURL(file);
  try {
    const image = new Image();
    await new Promise((resolve, reject) => {
      image.onload = resolve;
      image.onerror = () => reject(new Error("图片无法打开，请重新选择"));
      image.src = src;
    });
    const { naturalWidth: w, naturalHeight: h } = image;
    if (Math.min(w, h) < 32) throw new Error("图片太小，请选择更大的照片");
    if (w * h > 16000000 || Math.max(w, h) > 8192) throw new Error("图片尺寸过大，请先缩小");
    return image;
  } finally {
    URL.revokeObjectURL(src);
  }
}

function jpegBlob(canvas) {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob && blob.size) resolve(blob);
      else reject(new Error("图片处理失败，请换一张图片"));
    }, "image/jpeg", 0.94);
  });
}

// Keep offsets in output pixels. Clamp after every pan, rotation and scale
// so even an extreme aspect ratio cannot leave an uncovered edge.
function bindCropper(root) {
  const canvas = root.querySelector("canvas");
  const ctx = canvas.getContext("2d", { alpha: false });
  const zoom = root.querySelector('input[type="range"]');
  const edge = canvas.width;
  const points = new Map();
  const scaleText = document.createElement("span");
  scaleText.className = "crop-percentage";
  scaleText.setAttribute("aria-hidden", "true");
  zoom.after(scaleText);
  let photo, x = 0, y = 0, turn = 0, lastZoom = 1;
  let released = false;
  function redraw() {
    if (!photo) return;
    const width = photo.naturalWidth;
    const height = photo.naturalHeight;
    const scale = (edge / Math.min(width, height)) * Number(zoom.value);
    const limitX = ((turn % 2 ? height : width) * scale - edge) / 2;
    const limitY = ((turn % 2 ? width : height) * scale - edge) / 2;
    x = Math.max(-limitX, Math.min(limitX, x));
    y = Math.max(-limitY, Math.min(limitY, y));
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, edge, edge);
    ctx.translate(edge / 2 + x, edge / 2 + y);
    ctx.rotate(turn * Math.PI / 2);
    ctx.scale(scale, scale);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(photo, -width / 2, -height / 2);
    lastZoom = Number(zoom.value);
    scaleText.textContent = Math.round(100 * lastZoom) + "%";
    zoom.setAttribute("aria-valuetext", scaleText.textContent);
  }
  function reset() {
    points.clear();
    x = y = turn = 0;
    zoom.value = "1";
    redraw();
  }
  zoom.addEventListener("input", () => {
    // Keep the same subject at the centre while adjusting the slider.
    const scale = Number(zoom.value) / lastZoom;
    x *= scale;
    y *= scale;
    redraw();
  });
  root.querySelector("[data-rotate]").onclick = () => {
    turn = (turn + 1) % 4;
    [x, y] = [-y, x];
    redraw();
  };
  root.querySelector("[data-reset]").onclick = reset;
  canvas.addEventListener("pointerdown", (event) => {
    if (!photo || event.button !== 0 || points.size >= 2 || canvas.closest("[inert]")) return;
    try { canvas.setPointerCapture(event.pointerId); } catch { return; }
    points.set(event.pointerId, { x: event.clientX, y: event.clientY });
  });
  canvas.addEventListener("pointermove", (event) => {
    const point = points.get(event.pointerId);
    if (!point || !photo || canvas.closest("[inert]")) return;
    const rect = canvas.getBoundingClientRect();
    const ratio = edge / Math.max(1, rect.width);
    const dx = event.clientX - point.x;
    const dy = event.clientY - point.y;
    if (points.size === 2) {
      // Hold the photo under the fingers, not under the canvas centre.
      const other = [...points.values()].find((entry) => entry !== point);
      const before = Math.hypot(point.x - other.x, point.y - other.y);
      const after = Math.hypot(event.clientX - other.x, event.clientY - other.y);
      const cx = ((other.x + point.x) / 2 - rect.left) * ratio - edge / 2;
      const cy = ((other.y + point.y) / 2 - rect.top) * ratio - edge / 2;
      if (before > 4) zoom.value = String(lastZoom * after / before);
      const scale = Number(zoom.value) / lastZoom;
      x = (x - cx) * scale + cx + dx * ratio / 2;
      y = (y - cy) * scale + cy + dy * ratio / 2;
    } else {
      x += dx * ratio;
      y += dy * ratio;
    }
    point.x = event.clientX;
    point.y = event.clientY;
    redraw();
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    canvas.addEventListener(type, (event) => points.delete(event.pointerId));
  }
  canvas.addEventListener("keydown", (event) => {
    const delta = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
    if (!delta) return;
    event.preventDefault();
    x += delta[0] * 12;
    y += delta[1] * 12;
    redraw();
  });
  return {
    async set(file) {
      const selected = await loadImage(file);
      if (released) return;
      photo = selected;
      reset();
    },
    jpeg: () => jpegBlob(canvas),
    release() {
      released = true;
      points.clear();
      photo = null;
      canvas.width = canvas.height = 1;
    },
  };
}

export async function chooseRegion(trigger, field, ui, getOptions) {
  const sheet = accountDialog("region-dialog", "选择地区", ui, trigger);
  if (!sheet) return;
  const { body, active, dialog } = sheet;
  body.innerHTML = `<p role="status" class="account-status">正在读取地区…</p>`;
  const options = await getOptions();
  if (!active()) return;
  if (!options?.length) {
    body.querySelector("p").textContent = "地区列表暂不可用。可返回手动输入省份和城市。";
    return;
  }
  const regions = new Map();
  for (const option of options) {
    const [province, city] = option.value.split("-");
    if (!province || !city) continue;
    if (!regions.has(province)) regions.set(province, []);
    regions.get(province).push(city);
  }
  body.innerHTML = `<div class="region-picker">
    <label>省份或直辖市<select data-province><option value="" disabled selected>请选择</option></select></label>
    <label>城市<select data-city disabled></select></label>
    <button type="button" class="btn primary" data-use disabled>使用此地区</button>
  </div>`;
  const province = body.querySelector("[data-province]");
  const city = body.querySelector("[data-city]");
  const apply = body.querySelector("[data-use]");
  for (const name of regions.keys()) province.add(new Option(name, name));
  function updateCities(selected = "") {
    const available = regions.get(province.value) || [];
    city.disabled = !available.length;
    const placeholder = new Option("请选择", "", true, true);
    placeholder.disabled = true;
    city.replaceChildren(placeholder);
    for (const name of available) city.add(new Option(name, name));
    if (available.includes(selected)) city.value = selected;
    else if (available.length === 1) city.value = available[0];
    apply.disabled = !city.value;
  }
  const [initialProvince, initialCity] = field.value.trim().split("-");
  if (regions.has(initialProvince)) province.value = initialProvince;
  updateCities(initialCity);
  province.onchange = () => updateCities();
  city.onchange = () => { apply.disabled = !city.value; };
  apply.onclick = () => {
    if (!active() || !field.isConnected || field.disabled || field.readOnly || !regions.get(province.value)?.includes(city.value)) return;
    field.value = province.value + "-" + city.value;
    field.dispatchEvent(new Event("input", { bubbles: true }));
    dialog.close();
  };
}

export async function reportEditor() {
  try {
    const tools = await import("/static/report-editor.js?v=459a216cf4631874");
    return (form, target, ui) => tools.createReportEditor(form, target, ui, { loadImage, accountDialog });
  } catch {
    throw new Error("举报工具暂时无法加载，请刷新后再试");
  }
}

export async function editBlock(trigger, peer, name, ui, observe, removeOnly) {
  const sheet = accountDialog("block-dialog", "黑名单设置", ui, trigger);
  if (!sheet) return;
  const { dialog, body, close, active } = sheet;
  body.innerHTML = `<div class="block-person"><strong dir="auto"></strong><span></span></div>
    <p class="account-status" aria-live="polite" id="block-status"></p>
    <button type="button" class="btn full" aria-describedby="block-status" hidden></button>`;
  body.querySelector("strong").textContent = name || "对方";
  body.querySelector("span").textContent = "用户编号 " + peer;
  const status = body.querySelector("p");
  const action = body.querySelector("button");
  const reader = new AbortController();
  let blocked = null;
  let busy = false;
  let attempted = null;
  dialog.addEventListener("close", () => reader.abort(), { once: true });

  function pending(message) {
    busy = true;
    status.classList.remove("is-error");
    status.textContent = message;
    action.hidden = true;
    body.setAttribute("aria-busy", "true");
  }

  function retry(message) {
    busy = false;
    blocked = null;
    body.removeAttribute("aria-busy");
    status.classList.add("is-error");
    status.textContent = message;
    action.textContent = "重新核对";
    action.className = "btn secondary full";
    action.hidden = false;
  }

  async function read() {
    pending("正在核对黑名单…");
    try {
      const { ok, data } = await ui.api("/api/social/blacklist?peer=" + encodeURIComponent(peer), {
        cache: "no-store", timeout: 15000, signal: reader.signal,
      });
      if (!active()) return;
      if (!ok || data?.ok !== true || data.peer !== peer || typeof data.blocked !== "boolean") {
        return retry("暂时无法核对，请稍后再试");
      }
      blocked = data.blocked;
      busy = false;
      body.removeAttribute("aria-busy");
      // A failed/slow write is only followed by reads. A stale removal button
      // must never become an invitation to block someone again.
      if (attempted !== null || (removeOnly && !blocked)) {
        observe(blocked, { checked: true, confirmed: attempted === blocked });
        if (attempted === blocked || (removeOnly && !blocked)) return dialog.close();
        retry(blocked ? "目前仍在黑名单中" : "目前不在黑名单中");
        close.textContent = "关闭";
        return;
      }
      observe(blocked);
      status.textContent = blocked ? "移出后，能否私聊仍取决于双方设置。" : "加入后，双方将无法私聊。";
      action.textContent = blocked ? "移出黑名单" : "加入黑名单";
      action.className = "btn full " + (blocked ? "primary" : "danger");
      action.hidden = false;
    } catch {
      if (active()) retry("暂时无法核对，请稍后再试");
    }
  }

  action.addEventListener("click", async () => {
    if (!active() || busy) return;
    if (blocked === null) return read();
    attempted = !blocked;
    pending("正在更新…");
    close.textContent = "关闭";
    const path = attempted ? "/api/social/blacklist-add" : "/api/social/blacklist-del";
    let result;
    try {
      result = await ui.api(path, {
        method: "POST", body: JSON.stringify({ peer }), timeout: 34000,
      });
    } catch { /* A dropped response is not proof of failure. */ }
    if (!ui.current()) return;
    const data = result?.data;
    if (result?.ok && data?.ok === true && data.peer === peer && data.blocked === attempted) {
      observe(attempted, { checked: true, confirmed: true });
      if (active()) dialog.close();
      return;
    }
    // Keep the target restricted until the next complete policy read.
    observe(true, { uncertain: true });
    if (active()) retry(data?.error || "未收到明确结果，请重新核对");
  });
  await read();
}

export async function editContactName(trigger, peer, name, ui, onConfirmed) {
  const sheet = accountDialog("remark-dialog", "好友备注", ui, trigger);
  if (!sheet) return;
  const { dialog, body, close, active } = sheet;
  body.innerHTML = `<p class="remark-person"></p>
    <form data-remark hidden>
      <label>备注名<input type="text" maxlength="24" autocomplete="off" autocapitalize="off"
        enterkeyhint="done" aria-describedby="remark-status" placeholder="填写备注名" /></label>
      <div class="remark-actions" data-normal>
        <button class="btn secondary" type="button" data-clear>清除备注</button>
        <button class="btn primary" type="submit">保存</button>
      </div>
      <div class="remark-actions" data-ask hidden>
        <button class="btn secondary" type="button" data-keep>保留</button>
        <button class="btn danger" type="button" data-confirm>确认清除</button>
      </div>
    </form>
    <p class="account-status" role="status" id="remark-status"></p>
    <button class="btn secondary full" data-read type="button" hidden>重新读取</button>`;
  body.querySelector(".remark-person").textContent = "昵称：" + name;
  const form = body.querySelector("form");
  const input = form.querySelector("input");
  const normal = form.querySelector("[data-normal]");
  const clear = form.querySelector("[data-clear]");
  const save = form.querySelector("[type=submit]");
  const ask = form.querySelector("[data-ask]");
  const keep = ask.querySelector("[data-keep]");
  const retry = body.querySelector("[data-read]");
  const status = body.querySelector("[role=status]");
  const reader = new AbortController();
  let previous = "";
  let busy = false;
  dialog.addEventListener("close", () => reader.abort(), { once: true });

  function render(message = "", { error = false, verify = false, confirm = false } = {}) {
    status.textContent = message;
    status.classList.toggle("is-error", error);
    retry.hidden = !verify;
    input.readOnly = busy || verify || confirm;
    clear.hidden = !previous;
    save.disabled = busy || input.value.trim() === previous;
    normal.hidden = busy || verify || confirm;
    ask.hidden = !confirm;
    close.disabled = busy && !form.hidden;
    body.setAttribute("aria-busy", String(busy));
  }

  async function read() {
    if (busy || !active()) return;
    busy = true;
    form.hidden = true;
    render("正在读取…");
    try {
      const res = await ui.api("/api/profile/remarks?peer=" + encodeURIComponent(peer), {
        timeout: 20000, cache: "no-store", signal: reader.signal,
      });
      if (!active()) return;
      if (!res.ok || res.data?.ok !== true || res.data.peer !== peer || typeof res.data.remark !== "string") {
        throw new Error(res.data?.error || "暂时无法读取备注");
      }
      previous = res.data.remark;
      input.value = previous;
      form.hidden = false;
      busy = false;
      render();
      onConfirmed(previous);
      input.focus({ preventScroll: true });
    } catch (error) {
      busy = false;
      if (active()) render(error.message || "备注读取失败", { error: true, verify: true });
    }
  }

  async function submit(clearConfirmed) {
    if (!active() || busy || form.hidden || !retry.hidden) return;
    const remark = clearConfirmed ? "" : input.value.trim();
    if (remark === previous) return;
    if (!remark && !clearConfirmed) {
      render("清除后将显示原昵称", { confirm: true });
      keep.focus();
      return;
    }
    if (remark.length > 24 || /[;:\x00-\x1f\x7f]/.test(remark)) {
      render("备注最多 24 字，不能使用英文冒号、分号或换行", { error: true });
      input.focus();
      return;
    }
    busy = true;
    render("正在保存…");
    try {
      const res = await ui.api("/api/profile/remarks", {
        method: "POST", timeout: 45000,
        body: JSON.stringify({ peer, previous, remark, confirm_clear: clearConfirmed }),
      });
      if (!active()) return;
      if (!res.ok || res.data?.ok !== true || res.data.peer !== peer || res.data.remark !== remark) {
        busy = false;
        render(res.data?.error || "暂未确认保存结果，请重新读取", { error: true, verify: res.status !== 400 });
        return;
      }
      onConfirmed(remark);
      dialog.close();
    } catch {
      busy = false;
      if (active()) render("暂未确认保存结果，请重新读取", { error: true, verify: true });
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (ask.hidden) void submit(false);
  });
  input.addEventListener("input", () => { if (!input.readOnly) render(); });
  clear.addEventListener("click", () => {
    render("清除后将显示原昵称", { confirm: true });
    keep.focus();
  });
  keep.addEventListener("click", () => { render(); input.focus(); });
  ask.querySelector("[data-confirm]").addEventListener("click", () => void submit(true));
  retry.addEventListener("click", read);
  await read();
}

export async function viewLikes(trigger, ui, renderCard) {
  const sheet = accountDialog("likes-dialog", "喜欢记录", ui, trigger);
  if (!sheet) return;
  const { body, close, active, dialog } = sheet;
  close.textContent = "关闭";
  body.innerHTML = `<div class="likes-controls">
    <div role="group" aria-label="列表方向">
      <button type="button" class="btn small" data-likes="received">喜欢我的</button>
      <button type="button" class="btn small" data-likes="sent">我喜欢的</button>
    </div>
    <button type="button" class="btn secondary small" data-reload>刷新</button>
  </div>
  <div class="directory-list" data-results></div>
  <p role="status" class="account-status"></p>
  <button type="button" class="btn secondary full" data-more hidden>加载更多</button>`;
  const tabs = Array.from(body.querySelectorAll("[data-likes]"));
  const reload = body.querySelector("[data-reload]");
  const more = body.querySelector("[data-more]");
  const status = body.querySelector("[role=status]");
  const list = body.querySelector("[data-results]");
  let selected = "";
  let reader;
  let nextPage = null;
  let hidden = false;
  const seen = new Set();
  dialog.addEventListener("close", () => reader?.abort(), { once: true });

  async function read(direction, page = 0) {
    if (!active() || !Number.isInteger(page)) return;
    reader?.abort();
    const task = new AbortController();
    reader = task;
    const current = () => reader === task && active();
    if (!page) {
      selected = direction;
      list.replaceChildren();
      seen.clear();
      hidden = false;
      dialog.scrollTop = 0;
      for (const tab of tabs) {
        const on = tab.dataset.likes === direction;
        tab.setAttribute("aria-pressed", String(on));
        tab.classList.toggle("soft", on);
        tab.classList.toggle("secondary", !on);
      }
    }
    list.setAttribute("aria-busy", "true");
    reload.disabled = true;
    more.disabled = true;
    more.hidden = !page;
    status.classList.remove("is-error");
    status.textContent = "正在读取…";
    try {
      const result = await ui.api("/api/profile/likes?direction=" + direction + "&page=" + page, {
        timeout: 12000, signal: task.signal, cache: "no-store",
      });
      if (!current()) return;
      const data = result.data;
      if (!result.ok || !data?.ok || data.direction !== direction || data.page !== page || !Array.isArray(data.items)) {
        throw new Error(data?.error || "喜欢记录暂时无法读取");
      }
      let added = 0;
      for (const person of data.items) {
        if (!person.id || seen.has(person.id)) continue;
        seen.add(person.id);
        list.insertAdjacentHTML("beforeend", renderCard(person));
        added += 1;
      }
      hidden ||= data.hidden === true;
      const repeated = page && data.items.length && !added;
      nextPage = !repeated && data.next_page === page + 1 ? page + 1 : null;
      more.hidden = nextPage === null;
      status.textContent = hidden ? "部分记录当前不可见"
        : !seen.size ? (direction === "received" ? "还没有收到喜欢" : "还没有喜欢的人")
        : repeated ? "没有加载到新记录，请刷新核对" : nextPage === null ? "已显示全部" : "";
    } catch (error) {
      if (!current()) return;
      status.classList.add("is-error");
      status.textContent = error.message || "暂时无法读取，请稍后再试";
      more.hidden = !page;
    } finally {
      if (current()) {
        reload.disabled = false;
        more.disabled = false;
        list.setAttribute("aria-busy", "false");
      }
    }
  }

  for (const tab of tabs) {
    tab.onclick = () => {
      if (selected !== tab.dataset.likes) void read(tab.dataset.likes);
    };
  }
  reload.onclick = () => read(selected);
  more.onclick = () => read(selected, nextPage);
  await read("received");
}

export async function openPersonalPlan(trigger, ui) {
  let tools;
  try {
    tools = await import("/static/personal-plan.js?v=4392bc31e67c6ca8");
  } catch {
    throw new Error("计划工具暂时无法加载，请刷新后再试");
  }
  return tools.openPlanner(trigger, ui, accountDialog);
}

// Use taps, keys or a mouse without taking over mobile scrolling. The parent
// owns all blobs; Cancel / Escape / Back discards this permutation only.
export function sortPhotos(trigger, previews, ui, apply) {
  if (previews.length < 2 || previews.length > 9 || previews.some((url) => !url?.startsWith("blob:"))) return;
  const sheet = accountDialog("photo-order-dialog", "调整顺序", ui, trigger);
  if (!sheet) return;
  const { dialog, body, active } = sheet;
  body.innerHTML = `<p role="status" class="order-caption">点选两张照片交换位置</p>
    <div class="photo-order-grid" role="group" aria-label="照片顺序"></div>
    <div class="showcase-actions">
      <button type="button" class="btn secondary" data-original>还原顺序</button>
      <button type="button" class="btn primary" data-apply>完成排序</button>
    </div>`;
  const grid = body.querySelector(".photo-order-grid");
  const caption = body.querySelector(".order-caption");
  const original = body.querySelector("[data-original]");
  const confirm = body.querySelector("[data-apply]");
  const order = previews.map((_, i) => i);
  let picked = -1;
  for (const index of order) {
    const item = document.createElement("button");
    item.className = "btn secondary";
    item.type = "button";
    const image = new Image();
    image.alt = "原第 " + (index + 1) + " 张照片";
    image.draggable = false;
    item.append(image);
    item.addEventListener("click", () => {
      if (picked === -1) {
        picked = index;
        caption.textContent = "再点一张照片交换位置";
      } else {
        const from = picked;
        [order[from], order[index]] = [order[index], order[from]];
        picked = -1;
        caption.textContent = from === index ? "点选两张照片交换位置" :
          "已交换第 " + (from + 1) + " 张和第 " + (index + 1) + " 张";
      }
      render();
    });
    grid.append(item);
  }

  function render() {
    order.forEach((source, index) => {
      const tile = grid.children[index];
      const image = tile.firstElementChild;
      image.src = previews[source];
      image.alt = "原第 " + (source + 1) + " 张照片";
      tile.setAttribute("aria-label", "位置 " + (index + 1) + "，" + image.alt);
      tile.setAttribute("aria-pressed", String(index === picked));
    });
    const unchanged = order.every((source, index) => source === index);
    original.disabled = unchanged && picked === -1;
    confirm.disabled = unchanged || picked !== -1;
  }
  original.onclick = () => {
    order.forEach((_, index) => { order[index] = index; });
    picked = -1;
    caption.textContent = "已还原，点选两张照片交换位置";
    render();
    grid.firstElementChild.focus({ preventScroll: true });
  };
  confirm.onclick = () => {
    if (!active() || !trigger.isConnected || confirm.disabled) return;
    apply(order);
    dialog.close();
  };
  render();
}

export async function editShowcase(trigger, key, ui) {
  let tools;
  try {
    tools = await import("/static/profile-showcase.js?v=b05d488277821677");
  } catch {
    throw new Error("资料工具暂时无法加载，请刷新后再试");
  }
  return tools.openShowcase(trigger, key, ui, { accountDialog, bindCropper, jpegBlob, loadImage, sortPhotos });
}

export async function editPortrait(trigger, file, ui) {
  validImage(file);
  const sheet = accountDialog("portrait-dialog", "更换头像", ui, trigger);
  if (!sheet) return;
  const { dialog, body, active, close } = sheet;
  body.innerHTML = `<div class="portrait-stage">
      <canvas width="768" height="768" tabindex="0" aria-label="头像预览，拖动或用方向键调整位置"></canvas>
    </div>
    <div class="portrait-scale"><label for="portrait-zoom">缩放</label>
      <input type="range" id="portrait-zoom" min="1" max="4" step="0.01" value="1" /></div>
    <div class="portrait-buttons">
      <input type="file" accept="image/jpeg,image/png,image/webp" hidden />
      <button type="button" class="btn secondary" data-pick>重选</button>
      <button type="button" class="btn secondary" data-rotate>旋转</button>
      <button type="button" class="btn secondary" data-reset>还原</button>
    </div>
    <p class="account-status" role="status" aria-live="polite">正在准备图片…</p>
    <button type="button" class="btn primary full" data-confirm>保存头像</button>`;
  const crop = bindCropper(body);
  const picker = body.querySelector('[type="file"]');
  const confirm = body.querySelector("[data-confirm]");
  const status = body.querySelector(".account-status");
  const select = body.querySelector("[data-pick]");
  const stage = body.querySelector(".portrait-stage");
  let ready = false;
  let busy = false;
  function lock(value) {
    busy = value;
    body.setAttribute("aria-busy", String(value));
    for (const control of body.querySelectorAll("button,input")) {
      control.disabled = value || (!ready && control !== select && control !== picker);
    }
    stage.inert = value || !ready;
    stage.hidden = !ready;
  }
  function notify(message, failed = false) {
    status.textContent = message;
    status.classList.toggle("is-error", failed);
  }
  async function replace(file) {
    // Keep the last good crop visible until a replacement has decoded.
    lock(true);
    try {
      await crop.set(file);
      if (!active()) return;
      ready = true;
      notify("拖动调整位置，也可双指缩放");
    } catch (error) {
      if (active()) notify((error.message || "图片暂时无法预览") + (ready ? "，已保留原图" : ""), true);
    } finally { lock(false); }
  }
  select.onclick = () => picker.click();
  picker.onchange = () => {
    const next = picker.files[0];
    picker.value = "";
    if (next && !busy) void replace(next);
  };
  dialog.addEventListener("close", () => crop.release(), { once: true });
  confirm.onclick = async () => {
    if (busy || !ready || !active()) return;
    lock(true);
    close.disabled = true;
    notify("正在上传…");
    let sent = false;
    let uncertain = false;
    let saved;
    ui.uploadState(true);
    try {
      const data = new FormData();
      data.append("file", await crop.jpeg(), "portrait.jpg");
      if (!active()) return;
      sent = true;
      const result = await ui.api("/api/profile/avatar", {
        method: "POST", body: data, timeout: 35000,
      });
      if (!ui.current()) return;
      if (result.status === 200 && result.ok && result.data?.ok === true &&
          !result.data.pending && result.data.user?.avatar) {
        saved = result.data.user;
        return;
      }
      uncertain = result.status === 202 || result.status >= 500 || result.ok;
      const message = result.data?.error || (uncertain ? "暂未确认结果，请刷新资料核对" : "头像未能保存，请稍后再试");
      if (active()) notify(message, !uncertain);
      else ui.uploadNotice(message);
    } catch (error) {
      if (!ui.current()) return;
      uncertain = sent;
      const message = sent ? "暂未收到上传结果，请刷新资料核对" : error.message;
      if (active()) notify(message, true);
      else if (sent) ui.uploadNotice(message);
    } finally {
      ui.uploadState(false);
      close.disabled = false;
      lock(false);
      if (saved) {
        const returnFocus = active();
        if (returnFocus) dialog.close();
        ui.saved(saved, returnFocus);
      } else if (uncertain && active()) {
        // A second tap after a timeout must not re-upload the same file.
        ready = false;
        close.textContent = "关闭";
        confirm.textContent = "刷新资料";
        body.querySelectorAll(".portrait-buttons,.portrait-scale").forEach((node) => { node.hidden = true; });
        stage.inert = true;
        confirm.onclick = () => {
          dialog.close();
          ui.refresh();
        };
      }
    }
  };
  await replace(file);
}

// Protocol values are strings, not truthiness. In particular, the provider's
// allowlocation=0 means the distance is hidden.
const PRIVACY_GROUPS = [
  ["互动", [
    ["allowfriend", "允许谁添加好友", ["不允许", "不限", "男", "女"]],
    ["allowsvip", "允许超级会员和匹配对象直接聊天"],
    ["allowgroup", "允许查看群组"],
    ["allowstatus", "允许查看状态"],
  ]],
  ["可见范围", [
    ["hide_look_follow", "隐藏我的关注"],
    ["hide_look_fans", "隐藏我的粉丝"],
    ["hide_online", "隐藏在线状态"],
    ["allowlocation", "隐藏距离"],
    ["hide_saw_me", "隐身访问主页"],
    ["noti_content_hide", "隐藏 App 通知内容"],
    ["album_anonymity", "匿名展示相册"],
  ]],
];

export async function editPrivacy(trigger, ui) {
  const sheet = accountDialog("privacy-dialog", "隐私设置", ui, trigger);
  if (!sheet) return;
  const { dialog, active, close, body } = sheet;
  const reader = new AbortController();
  dialog.addEventListener("close", () => reader.abort(), { once: true });
  close.textContent = "完成";
  body.innerHTML = `<div class="privacy-groups"></div>
    <div class="privacy-feedback">
      <p class="account-status" role="status" aria-live="polite"></p>
      <button class="btn secondary" type="button" hidden>刷新设置</button>
    </div>`;
  const groups = body.querySelector(".privacy-groups");
  const reload = body.querySelector(".privacy-feedback button");
  const status = body.querySelector("[role=status]");
  let saving = false;
  let partial = false;
  function report(text, retry = false) {
    status.textContent = text;
    status.classList.toggle("is-error", retry);
    reload.hidden = !retry && !partial && !groups.querySelector("[data-unconfirmed]");
  }
  function lock(busy, writing = false) {
    saving = busy;
    close.disabled = busy && writing;
    reload.disabled = busy;
    groups.inert = busy;
    body.setAttribute("aria-busy", String(busy));
    groups.querySelectorAll("input,select").forEach((el) => {
      el.disabled = busy || el.dataset.locked === "true";
    });
  }
  async function save(control, key, label) {
    if (!active() || saving) return;
    const previous = control.dataset.value;
    const on = key === "allowlocation" ? "0" : "1";
    const next = control.tagName === "SELECT" ? control.value : control.checked ? on : (on === "1" ? "0" : "1");
    if (previous === next) return;
    lock(true, true);
    report("正在核对设置…");
    try {
      const result = await ui.api("/api/profile/privacy", {
        method: "POST", body: JSON.stringify({ field: key, previous, value: next }), timeout: 35000,
      });
      if (!active()) return;
      if (!result.ok || !result.data?.ok || result.data.field !== key || result.data.value !== next) {
        throw new Error(result.data?.error || "暂未确认修改，请刷新设置");
      }
      control.dataset.value = next;
      report(label + "已更新");
    } catch (error) {
      if (!active()) return;
      if (control.tagName === "SELECT") control.value = previous;
      else control.checked = previous === on;
      control.dataset.locked = "true";
      control.dataset.unconfirmed = "true";
      const badge = document.createElement("small");
      badge.textContent = "待核对";
      control.closest("label").querySelector("span").append(badge);
      report(error.message || "暂未确认修改，请刷新设置", true);
    } finally {
      lock(false);
      if (active()) (control.disabled ? reload : control).focus({ preventScroll: true });
    }
  }
  function render(settings, locked) {
    groups.replaceChildren();
    for (const [title, items] of PRIVACY_GROUPS) {
      const rows = items.filter(([key]) => settings[key] != null);
      if (!rows.length) continue;
      const section = document.createElement("section");
      const heading = document.createElement("h3");
      heading.textContent = title;
      section.append(heading);
      for (const [key, label, options] of rows) {
        const row = document.createElement("label");
        row.className = "privacy-row";
        const text = document.createElement("span");
        text.textContent = label;
        const control = document.createElement(options ? "select" : "input");
        control.name = key;
        control.dataset.value = settings[key];
        control.setAttribute("aria-label", label);
        if (options) {
          options.forEach((option, index) => control.add(new Option(option, String(index))));
          control.value = settings[key];
        } else {
          control.type = "checkbox";
          control.setAttribute("role", "switch");
          control.checked = settings[key] === (key === "allowlocation" ? "0" : "1");
        }
        if (locked.includes(key)) {
          const badge = document.createElement("small");
          badge.textContent = "仅会员";
        badge.id = "privacy-locked-" + key;
        control.setAttribute("aria-describedby", badge.id);
          text.append(badge);
          control.dataset.locked = "true";
          control.disabled = true;
        }
        control.addEventListener("change", () => void save(control, key, label));
        row.append(text, control);
        section.append(row);
      }
      groups.append(section);
    }
  }
  async function load() {
    if (saving || !active()) return;
    lock(true);
    report("正在读取隐私设置…");
    try {
      const { data, ok } = await ui.api("/api/profile/privacy", { cache: "no-store", signal: reader.signal, timeout: 26000 });
      if (!active()) return;
      if (!ok || !data?.ok || !data.settings || !Object.keys(data.settings).length) {
        throw new Error(data?.error || "暂时无法读取隐私设置");
      }
      render(data.settings, data.locked || []);
      partial = Boolean(data.partial);
      report(partial ? "部分设置暂未读取" : "", partial);
    } catch (error) {
      if (!active()) return;
      groups.replaceChildren();
      report(error.message || "暂时无法读取隐私设置", true);
    } finally { lock(false); }
  }
  reload.onclick = () => void load();
  await load();
}
