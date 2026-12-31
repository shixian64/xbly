// A report belongs to one opening, not the reusable relationship dialog.
// Files are only selected locally; no automatic profile lookups or uploads.
export function createReportEditor(form, target, ui, { loadImage, accountDialog }) {
  const { id, type, scene, name, owner } = target;
  const dialog = form.closest("dialog");
  const isPost = type === "post";
  const categories = ["恶意辱骂", "血腥暴力", "造谣传谣", "侮辱国家", "淫秽色情", "垃圾广告", "其它"];
  form.dataset.targetId = id;
  form.dataset.targetType = type;
  form.innerHTML = `
    <p class="report-target" ${id ? "" : "hidden"}><bdi></bdi><span></span></p>
    <div class="report-field" ${id ? "hidden" : ""}>
      <label for="report-id">用户编号</label>
      <input id="report-id" name="itemid" inputmode="numeric" maxlength="128" autocomplete="off"
        placeholder="输入对方的编号" ${id ? "disabled" : "required"} />
    </div>
    <div class="report-field" ${isPost || scene ? "hidden" : ""}>
      <label for="report-scene">涉及内容</label>
      <select id="report-scene" name="scene">
        <option value="">资料文字</option>
        <option>头像</option><option>聊天</option><option>好友申请</option>
      </select>
    </div>
    <div class="report-field">
      <label for="report-category">举报原因</label>
      <select id="report-category" name="category">
        <option value="">请选择</option>
        ${categories.map((item) => "<option>" + item + "</option>").join("")}
      </select>
    </div>
    <div class="report-field">
      <div class="report-reason-head">
        <label for="report-reason">具体情况</label>
        <span id="report-count">0 / 120</span>
      </div>
      <textarea id="report-reason" name="reason" rows="2" maxlength="120" autocomplete="off"
        aria-describedby="report-count${scene === "聊天" ? " report-scope" : ""}" aria-required="true" placeholder="选原因或说明"></textarea>
      ${scene === "聊天" ? '<p id="report-scope" class="report-feedback">不会自动附带聊天记录，可按需添加截图。</p>' : ""}
    </div>
    <div class="report-evidence" hidden>
      <div class="report-photos"></div>
      <div class="report-file-control">
        <input id="report-file" type="file" hidden multiple accept="image/jpeg,image/png,image/webp" />
        <button type="button" data-choose class="btn secondary small" aria-describedby="report-file-limit">添加图片</button>
        <span id="report-file-limit">可选，最多 9 张，共 16 MB</span>
      </div>
    </div>
    <p class="report-feedback" role="status"></p>
    <button type="submit" class="btn danger">提交举报</button>`;
  const person = form.querySelector(".report-target");
  person.querySelector("bdi").textContent = name;
  person.querySelector("span").textContent = (isPost ? "动态编号 " : "用户编号 ") + id;
  const number = form.querySelector("#report-id");
  const source = form.querySelector("#report-scene");
  const note = form.querySelector(".report-feedback[role=status]");
  const categoryField = form.querySelector("#report-category");
  const reasonField = form.querySelector("#report-reason");
  const photos = form.querySelector(".report-photos");
  const evidence = form.querySelector(".report-evidence");
  const pick = form.querySelector("#report-file");
  const choose = form.querySelector("[data-choose]");
  const save = form.querySelector("[type=submit]");
  const files = [];
  let revision = 0;
  let loading = false;
  let finished = false;
  let disposed = false;
  const active = () => !disposed && ui.current() && dialog.open && !form.hidden;

  function message(text, error = false) {
    note.textContent = text;
    note.classList.toggle("is-error", error);
  }

  const reasonDescription = reasonField.getAttribute("aria-describedby");
  const issue = document.createElement("p");
  issue.id = "report-field-error";
  issue.className = "report-feedback is-error";
  issue.setAttribute("role", "alert");
  function clearFieldIssue() {
    const field = form.querySelector('[aria-invalid="true"]');
    if (!field) return;
    field.removeAttribute("aria-invalid");
    if (field === reasonField) field.setAttribute("aria-describedby", reasonDescription);
    else field.removeAttribute("aria-describedby");
    issue.remove();
  }
  function flagField(field, text) {
    clearFieldIssue();
    message("");
    const group = field.closest(".report-field");
    issue.textContent = text;
    field.after(issue);
    field.setAttribute("aria-invalid", "true");
    field.setAttribute("aria-describedby", issue.id + (field === reasonField ? " " + reasonDescription : ""));
    // The shared submit lock re-enables fields after validation settles.
    requestAnimationFrame(() => {
      if (!active() || !group.contains(issue) || field.disabled) return;
      field.focus({ preventScroll: true });
      group.scrollIntoView({ block: "nearest" });
    });
  }
  reasonField.oninput = () => {
    form.querySelector("#report-count").textContent = reasonField.value.length + " / " + reasonField.maxLength;
    if (reasonField.value.trim() && reasonField.hasAttribute("aria-invalid")) clearFieldIssue();
  };
  categoryField.onchange = () => {
    const required = !categoryField.value || categoryField.value === "其它";
    reasonField.setAttribute("aria-required", String(required));
    reasonField.placeholder = !categoryField.value ? "选原因或说明" : required ? "请补充说明" : "可补充说明";
    if (!required && reasonField.hasAttribute("aria-invalid")) clearFieldIssue();
  };

  async function viewPhoto(trigger, file, index) {
    if (loading || !active() || form.dataset.pending === "true") return;
    const sheet = accountDialog("report-preview-dialog", "图片预览", ui, trigger);
    if (!sheet) return;
    sheet.close.textContent = "关闭";
    sheet.body.setAttribute("role", "status");
    sheet.body.textContent = "正在打开图片…";
    try {
      const image = await loadImage(file);
      if (!active() || !sheet.active()) return;
      image.alt = "待提交的第 " + (index + 1) + " 张图片";
      const viewport = document.createElement("div");
      viewport.tabIndex = 0;
      viewport.className = "report-viewport";
      viewport.setAttribute("role", "region");
      viewport.setAttribute("aria-label", image.alt);
      viewport.append(image);
      sheet.body.replaceChildren(viewport);
      const zoom = document.createElement("button");
      zoom.type = "button";
      zoom.className = "btn secondary small";
      zoom.textContent = "放大";
      zoom.onclick = () => {
        const enlarged = viewport.classList.toggle("is-enlarged");
        zoom.textContent = enlarged ? "适应宽度" : "放大";
        if (!enlarged) viewport.scrollLeft = 0;
      };
      sheet.close.before(zoom);
    } catch {
      if (sheet.active()) sheet.body.textContent = "暂时无法打开图片";
    }
  }

  function renderFiles() {
    photos.replaceChildren();
    files.forEach(({ file, preview }, index) => {
      const card = document.createElement("div");
      const view = document.createElement("button");
      view.type = "button";
      view.className = "report-view";
      view.setAttribute("aria-label", "查看第 " + (index + 1) + " 张图片");
      view.setAttribute("aria-haspopup", "dialog");
      view.disabled = loading;
      view.onclick = () => void viewPhoto(view, file, index);
      view.append(preview);
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "btn secondary small";
      remove.textContent = "移除";
      remove.setAttribute("aria-label", "移除第 " + (index + 1) + " 张图片");
      remove.disabled = loading;
      remove.onclick = () => {
        if (loading || !active() || form.dataset.pending === "true") return;
        files.splice(index, 1);
        renderFiles();
        message("");
        choose.focus({ preventScroll: true });
      };
      card.append(view, remove);
      photos.append(card);
    });
    choose.disabled = loading || files.length >= 9;
    choose.textContent = loading ? "正在检查…" : files.length >= 9 ? "已选满" : files.length ? "继续添加" : "添加图片";
    form.querySelector("#report-file-limit").textContent = files.length
      ? `已选 ${files.length} / 9 张，合计限 16 MB` : "可选，最多 9 张，共 16 MB";
    save.disabled = loading || finished;
  }

  function resetPictures() {
    revision += 1;
    if (files.length || loading) message("举报对象已更改，已移除原来的图片");
    files.length = 0;
    loading = false;
    pick.value = "";
    evidence.hidden = !scene && !source.value;
    renderFiles();
  }
  source.onchange = resetPictures;
  number.oninput = () => {
    if (number.hasAttribute("aria-invalid")) clearFieldIssue();
    resetPictures();
  };
  resetPictures();
  choose.onclick = () => {
    if (!id && !/^[1-9][0-9]{0,127}$/.test(number.value.trim())) {
      return flagField(number, "请先填写对方的用户编号");
    }
    pick.click();
  };
  pick.onchange = async () => {
    const selected = [...pick.files];
    pick.value = "";
    if (!active() || !selected.length || loading || evidence.hidden || form.dataset.pending === "true") return;
    const next = [...files.map(({ file }) => file), ...selected];
    if (next.length > 9 || next.reduce((bytes, f) => bytes + f.size, 0) > 16 * 1024 * 1024) {
      return message("最多 9 张图片，合计不超过 16 MB", true);
    }
    const version = ++revision;
    loading = true;
    renderFiles();
    message("");
    const batch = [];
    try {
      for (const file of selected) {
        const image = await loadImage(file);
        if (version !== revision || !active()) return;
        // Keep only a small preview, not nine full-resolution decoded images.
        const preview = document.createElement("canvas");
        const scale = 240 / Math.max(image.naturalWidth, image.naturalHeight);
        preview.width = Math.max(1, Math.round(image.naturalWidth * scale));
        preview.height = Math.max(1, Math.round(image.naturalHeight * scale));
        preview.getContext("2d").drawImage(image, 0, 0, preview.width, preview.height);
        preview.setAttribute("role", "img");
        preview.setAttribute("aria-label", "待提交的图片");
        batch.push({ file, preview });
      }
      files.push(...batch);
    } catch (error) {
      if (version === revision && active()) message(error.message || "图片无法打开", true);
    } finally {
      if (version === revision && active()) {
        loading = false;
        renderFiles();
      }
    }
  };

  async function submit(values) {
    if (!active() || loading || finished) return;
    clearFieldIssue();
    const itemid = id || String(values.itemid || "").trim();
    if (!/^[1-9][0-9]{0,127}$/.test(itemid) || (!isPost && [owner, "1"].includes(itemid))) {
      if (!id) return flagField(number, "请核对举报对象和编号");
      return message("请核对举报对象和编号", true);
    }
    const category = String(values.category || "");
    const reason = String(values.reason || "").trim();
    if (!reason && (!category || category === "其它")) return flagField(reasonField, "请说明需要核实的情况");
    const selectedScene = isPost ? "" : scene || values.scene || "";
    const fields = { type, itemid, category, reason, scene: selectedScene };
    let payload = JSON.stringify(fields);
    if (files.length) {
      if (!selectedScene) return message("请选择涉及内容", true);
      payload = new FormData();
      for (const [key, value] of Object.entries(fields)) payload.set(key, value);
      files.forEach(({ file }) => payload.append("file", file, "evidence"));
    }
    message("正在提交…");
    let response;
    try {
      response = await ui.api("/api/social/report", { method: "POST", body: payload, timeout: 38000 });
    } catch { /* uncertain; do not retry */ }
    if (!active()) return;
    const data = response?.data;
    if (response?.status === 200 && response.ok && data?.ok === true && !data.pending) {
      finished = true;
      dialog.close("reported");
    } else if (data?.outcome === "not_submitted" ||
        (response?.status >= 400 && response.status < 500 && response.status !== 409)) {
      message(data?.error || "请检查举报内容", true);
    } else {
      finished = true;
      message("暂未确认举报结果，请勿重复提交");
      form.replaceChildren(note);
      files.length = 0;
    }
  }

  function dispose() {
    revision += 1;
    disposed = true;
    document.getElementById("report-preview-dialog")?.close();
    files.length = 0;
    pick.value = "";
    form.replaceChildren();
    delete form.dataset.targetId;
    delete form.dataset.targetType;
    form.hidden = true;
  }
  return { submit, dispose };
}
