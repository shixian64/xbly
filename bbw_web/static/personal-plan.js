// This account tool never submits a completion or focus record on a timer.
// The visible countdown is only an estimate; the service measures elapsed time.
function el(tag, text = "", style = "") {
  const node = document.createElement(tag);
  node.className = style;
  node.textContent = String(text);
  return node;
}

function row(...items) {
  const group = el("div", "", "plan-actions");
  group.append(...items);
  return group;
}

function button(text, run, style = "secondary") {
  const node = el("button", text, "btn small " + style);
  node.type = "button";
  node.onclick = run;
  return node;
}

function field(label, type, max) {
  const group = el("label", label, "plan-field");
  const input = el(type);
  if (max) input.maxLength = max;
  group.append(input);
  return { group, input };
}

function secondsLabel(value) {
  return Math.floor(value / 60) + " 分 " + (value % 60) + " 秒";
}

function identity(day, item) {
  return { date: day.date, id: item.id, revision: item.revision };
}

export async function openPlanner(trigger, ui, accountDialog) {
  const sheet = accountDialog("plan-dialog", "自律计划", ui, trigger);
  if (!sheet) return;
  const { dialog, active, close, body } = sheet;
  close.textContent = "关闭";
  const panel = el("div", "", "plan-panel");
  const feedback = el("p", "", "account-status");
  feedback.setAttribute("role", "status");
  body.append(panel, feedback);
  const reader = new AbortController();
  let busy = false;
  let day = null;
  let started = 0;
  let ticker;
  let refreshAfterResume = false;
  function resumed() {
    if (!document.hidden && active() && !busy && refreshAfterResume) void load(day?.date);
  }
  document.addEventListener("visibilitychange", resumed);
  dialog.addEventListener("close", () => {
    reader.abort();
    clearInterval(ticker);
    document.removeEventListener("visibilitychange", resumed);
  }, { once: true });

  function report(text = "", failed = false) {
    feedback.textContent = text;
    feedback.classList.toggle("is-error", failed);
    if (failed) feedback.scrollIntoView({ block: "nearest" });
  }
  function reset(...nodes) {
    clearInterval(ticker);
    refreshAfterResume = false;
    panel.replaceChildren(...nodes);
    dialog.scrollTop = 0;
    report();
  }
  function lock(value, writing = false) {
    busy = value;
    close.disabled = writing && value;
    panel.inert = value;
    panel.setAttribute("aria-busy", String(value));
  }
  // Also guard browsers that do not implement inert.
  panel.addEventListener("click", (event) => {
    if (!busy) return;
    event.preventDefault();
    event.stopImmediatePropagation();
  }, true);
  const query = (path) => ui.api("/api/planner/" + path, {
    timeout: 21000, cache: "no-store", signal: reader.signal,
  });

  async function load(date = "", statistics = false, notice = "") {
    if (!active() || busy) return;
    lock(true);
    report("正在读取…");
    try {
      const route = statistics ? "statistics" : "day";
      const { data, ok } = await query(route + (date ? "?date=" + encodeURIComponent(date) : ""));
      if (!active()) return;
      if (!ok || !data?.ok || !data.date || (date && date !== data.date)) {
        throw new Error(data?.error || "暂时无法读取，请稍后再试");
      }
      if (statistics) renderStats(data);
      else {
        if (!Array.isArray(data.items)) throw new Error("未能核对计划列表");
        day = data;
        started = performance.now();
        renderDay();
      }
      report(notice);
    } catch (error) {
      if (!active()) return;
      const actions = row(button("刷新", () => load(date, statistics)));
      if (day) actions.prepend(button("返回计划", () => load(day.date)));
      reset(actions);
      report(error.message || "读取失败，请重试", true);
    } finally {
      lock(false);
    }
  }

  async function change(action, values, notice, onSuccess = null) {
    if (busy || !active()) return;
    lock(true, true);
    report("正在核对…");
    let result;
    try {
      result = await ui.api("/api/planner/" + action, {
        method: "POST", timeout: 40000, body: JSON.stringify(values),
      });
    } catch {
      result = null;
    } finally { lock(false); }
    if (!active()) return;
    if (!result || result.status === 202 || result.status >= 500 || result.data?.pending) {
      reset(action === "focus/finish"
        ? button("核对专注记录", () => load(day.focus.date, true))
        : button("刷新计划", () => load(day.date)));
      report(result?.data?.error || "结果暂未确认，请先刷新核对，不要重复提交", true);
      return;
    }
    if (!result.ok || result.data?.ok !== true) {
      if (action === "focus/finish" && result.data?.focus?.state === "recoverable") {
        day.focus = result.data.focus;
        renderDay();
      } else if (result.status === 409 && !["create", "category"].includes(action)) {
        reset(button("刷新计划", () => load(day.date)));
      }
      return report(result.data?.error || "本次操作未完成", true);
    }
    if (onSuccess) return onSuccess();
    return load(day.date, false, notice);
  }

  function navigation(info, statistics = false) {
    const date = el("input");
    date.type = "date";
    date.min = "2000-01-01";
    date.max = "2100-12-31";
    date.setAttribute("aria-label", "计划日期");
    date.value = info.date.slice(0, 4) + "-" + info.date.slice(4, 6) + "-" + info.date.slice(6);
    function selectDate() {
      const raw = date.value.trim();
      if (!/^\d{4}-\d{2}-\d{2}$/.test(raw) || !date.validity.valid) {
        return report("请按年-月-日填写日期，例如 2026-12-30", true);
      }
      void load(raw.split("-").join(""), statistics);
    }
    const controls = row(date);
    controls.classList.add("plan-date");
    if (date.type === "date") {
      date.onchange = selectDate;
    } else {
      // WebKit on Windows and some embedded browsers fall back to a text field.
      date.maxLength = 10;
      date.placeholder = "年-月-日";
      date.onkeydown = (event) => {
        if (event.key === "Enter" && !event.isComposing) {
          event.preventDefault();
          selectDate();
        }
      };
      controls.append(button("跳转", selectDate));
    }
    controls.append(button("今天", () => load("", statistics), "soft"),
      button(statistics ? "返回计划" : "统计", () => load(info.date, !statistics)));
    return controls;
  }

  function confirm(title, detail, label, accept, danger = false) {
    const back = button("取消", renderDay);
    reset(el("h3", title), el("p", detail, "plan-detail"),
      row(back, button(label, accept, danger ? "danger" : "primary")));
    back.focus({ preventScroll: true });
  }

  function focusPanel(focus) {
    const item = day.date === focus.date && day.items.find((p) => p.id === focus.id);
    const box = el("div", "", "plan-focus");
    const remaining = el("strong");
    remaining.setAttribute("role", "timer");
    const retry = focus.state === "recoverable";
    const uncertain = focus.state === "pending" || focus.state === "submitting";
    const end = button(retry ? "重试保存" : "结束并保存", () => confirm(
      retry ? "重新保存冻结的计时？" : "结束本次专注？", "只记录实际专注时间，不会把计划标为完成。", "确认保存",
      () => change("focus/finish", { run: focus.run, confirm: true }, "专注记录已保存"),
    ), "primary");
    const discard = button(uncertain ? "结束核对" : "放弃计时", () => confirm(
      uncertain ? "确定结束核对？" : "放弃本次专注？",
      uncertain ? "只移除本地计时，不会撤销或重新提交可能已保存的记录。" : "本次时间不会保存。", "确认放弃",
      () => change("focus/cancel", { run: focus.run, confirm: true }, "计时已取消"), true,
    ));
    const hint = el("p", "", "field-help");
    const actions = uncertain ? row(button("核对专注记录", () => load(focus.date, true))) : row(end);
    if (focus.state !== "submitting") actions.append(discard);
    if (day.date !== focus.date) actions.append(button("查看计划", () => load(focus.date), "soft"));
    box.append(el("span", item?.title || "专注计时"), remaining, hint, actions);
    if (retry || uncertain) {
      remaining.textContent = "已冻结 " + secondsLabel(focus.elapsed);
      hint.textContent = retry ? "请在开始后 24 小时内手动重试，不再累计时长。" :
        "保存结果尚未确认，请查看专注记录，不要重复提交。";
      return box;
    }
    function update() {
      const seconds = focus.elapsed + Math.floor((performance.now() - started) / 1000);
      const left = Math.max(0, focus.target - seconds);
      remaining.textContent = left ? "剩余 " + secondsLabel(left) : "专注时间已到";
      if (!left) clearInterval(ticker);
      end.disabled = seconds < 300;
      hint.textContent = end.disabled ? "满 5 分钟可保存，关闭面板不停止计时。" : "请在开始后 24 小时内手动保存。";
    }
    ticker = setInterval(update, 1000);
    refreshAfterResume = true;
    update();
    return box;
  }

  function renderDay() {
    reset(navigation(day));
    if (day.focus) panel.append(focusPanel(day.focus));
    const count = day.items.filter((item) => item.done).length;
    const heading = row(el("strong", "已完成 " + count + " / " + day.items.length),
      button("刷新", () => load(day.date), "soft"), button("新建计划", () => edit(), "primary"));
    heading.classList.add("plan-summary");
    panel.append(heading);
    if (!day.items.length) panel.append(el("p", "这一天还没有计划", "plan-empty"));
    for (const item of day.items) {
      const tile = el("section", "", item.done ? "plan-item done" : "plan-item");
      const title = el("h3", item.title);
      tile.setAttribute("aria-label", item.title);
      const status = [item.done ? "已完成" : "待完成", item.category,
        item.supervised ? "监督计划，请在 App 管理" : !item.editable ? "详情请在 App 管理" : ""];
      tile.append(title, el("span", status.filter(Boolean).join(" · "), "field-help"));
      if (item.description) tile.append(el("p", item.description, "plan-detail"));
      if (item.personal && item.id !== day.focus?.id) {
        const controls = row(button(item.done ? "取消完成" : "标为完成", () =>
          change("complete", { ...identity(day, item), done: !item.done }, item.done ? "已恢复待完成" : "计划已完成")
        ));
        if (!item.done && day.timer_available && !day.focus && day.date === day.today) {
          controls.append(button("专注", () => startFocus(item)));
        }
        if (item.editable) controls.append(button("编辑", () => edit(item), "soft"));
        tile.append(controls);
      }
      panel.append(tile);
    }
  }

  function startFocus(item) {
    const { group, input } = field("专注时长", "select");
    for (let minutes = 5; minutes <= 120; minutes += 5) {
      input.add(new Option(minutes + " 分钟", String(minutes), false, minutes === 25));
    }
    reset(el("h3", item.title), group, el("p", "满 5 分钟可保存。不会自动完成计划。", "field-help"),
      row(button("返回", renderDay), button("开始专注", () =>
        change("focus/start", { ...identity(day, item), minutes: Number(input.value) }, ""), "primary")));
  }

  async function edit(item = null) {
    if (busy) return;
    const title = field("计划标题", "input", 48);
    title.input.required = true;
    title.input.value = item?.title || "";
    title.input.placeholder = "例如：读完一个章节";
    const description = field("计划描述", "textarea", 300);
    description.input.value = item?.description || "";
    description.input.rows = 3;
    const category = field("分类", "select");
    function addOption(value) {
      if (value && !Array.from(category.input.options).some((o) => o.value === value)) {
        category.input.add(new Option(value, value));
      }
    }
    addOption("无分类");
    addOption(item?.category);
    category.input.value = item?.category || "无分类";

    const add = button("新建分类", () => {
      extra.hidden = false;
      add.hidden = true;
      name.input.focus();
    }, "soft");
    const name = field("新分类名称", "input", 24);
    const extra = el("div", "", "plan-item");
    function hideExtra() {
      name.input.value = "";
      extra.hidden = true;
      add.hidden = false;
      category.input.focus();
    }
    function saveCategory() {
      const value = name.input.value.trim();
      if (!value) return name.input.focus();
      change("category", { category: value }, "", () => {
        addOption(value);
        category.input.value = value;
        hideExtra();
        report("已选用新分类，计划尚未保存");
      });
    }
    extra.append(name.group, row(button("取消新建", hideExtra), button("保存分类", saveCategory, "primary")));
    extra.hidden = true;

    const save = button(item ? "保存修改" : "创建计划", () => {
      const values = { title: title.input.value.trim(), category: category.input.value };
      if (!values.title) {
        title.input.focus();
        return report("请填写计划标题", true);
      }
      if (!extra.hidden && name.input.value.trim()) {
        name.input.focus();
        return report("请先保存或取消新建分类", true);
      }
      if (item) {
        change("update", { ...identity(day, item), ...values, description: description.input.value.trim() }, "计划已更新");
      } else {
        change("create", { date: day.date, ...values }, "计划已创建");
      }
    }, "primary");
    const actions = row(button("取消", renderDay), save);
    const date = day.date.slice(0, 4) + " 年 " + Number(day.date.slice(4, 6)) + " 月 " + Number(day.date.slice(6)) + " 日";
    const fields = [el("h3", (item ? "编辑" : "新建") + " · " + date), title.group, row(category.group, add), extra];
    if (item) {
      fields.push(description.group);
      const deletion = el("div", "", "plan-item");
      const remove = button("删除计划", () => {
        deletion.hidden = false;
        actions.hidden = true;
        cancel.focus();
      }, "danger");
      const cancel = button("保留计划", () => {
        deletion.hidden = true;
        actions.hidden = false;
        remove.focus();
      });
      deletion.append(el("strong", "确认删除「" + item.title + "」？"), el("p", "删除后无法恢复。", "plan-detail"),
        row(cancel, button("确认删除", () => change("delete", { ...identity(day, item), confirm: true }, "计划已删除"), "danger")));
      deletion.hidden = true;
      fields.push(deletion);
      actions.prepend(remove);
    }
    reset(...fields, actions);
    // Title and description can be typed while the category list is loading.
    category.input.disabled = true;
    add.disabled = true;
    try {
      const { ok, data } = await query("categories");
      if (!ok || !data?.ok || !Array.isArray(data.categories)) throw new Error();
      if (active() && category.group.isConnected) data.categories.forEach(addOption);
    } catch {
      if (active() && category.group.isConnected && !busy) report("其他分类暂不可用，可保留当前分类");
    } finally {
      category.input.disabled = false;
      add.disabled = false;
    }
  }

  function renderStats(data) {
    const totals = data.totals;
    const stats = el("div", "", "plan-focus");
    stats.append(el("h3", "累计统计"));
    if (totals) {
      stats.append(el("strong", "完成 " + totals.plan_completed + " / " + totals.plan_all + " 项计划"),
        el("span", "专注 " + totals.concentration_all + " 次 · 共 " + totals.concentration_total + " 分钟"));
    } else {
      stats.append(el("span", "累计统计暂不可用"));
    }
    reset(navigation(data, true), stats, el("h3", "当日专注记录"));
    if (!Array.isArray(data.sessions) || !data.sessions.length) {
      const message = Array.isArray(data.sessions) ? "这一天还没有专注记录" : "当日记录暂不可用";
      panel.append(el("p", message, "plan-empty"));
    } else {
      for (const session of data.sessions) {
        const tile = row(el("strong", session.title), el("span", secondsLabel(session.seconds)));
        tile.classList.add("plan-session");
        panel.append(tile);
      }
    }
  }

  await load();
}
