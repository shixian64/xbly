// The content of these dialogs lives only for the current account and route.
// No file is uploaded by selection, recording, preview, or navigation.
const TITLES = {
  album: "个人相册", intro: "语音介绍", tags: "个人标签",
  feedback: "意见反馈", personality: "性格测试结果",
};

function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  node.className = className;
  return node;
}

function button(text, onClick, kind = "secondary") {
  const node = element("button", text, "btn " + kind);
  node.type = "button";
  node.onclick = onClick;
  return node;
}

function row(...children) {
  const group = element("div", "", "showcase-actions");
  group.append(...children);
  return group;
}

function audioPlayer(src) {
  const audio = element("audio");
  audio.controls = true;
  audio.preload = "none";
  if (src) audio.src = src;
  return audio;
}

export async function openShowcase(trigger, key, ui, tools) {
  if (!Object.prototype.hasOwnProperty.call(TITLES, key)) return;
  const sheet = tools.accountDialog("showcase-dialog", TITLES[key], ui, trigger);
  if (!sheet) return;
  const { dialog, body, close, active } = sheet;
  const path = "/api/profile/" + key;
  const content = element("div", "", "showcase-content");
  const notice = element("p", "", "account-status");
  notice.setAttribute("role", "status");
  const refresh = button("重新加载", load, "secondary full");
  body.append(content, notice, refresh);
  close.textContent = "关闭";
  const controller = new AbortController();
  let cleanup = () => {};
  let busy = false;
  function clear() {
    cleanup();
    cleanup = () => {};
    content.querySelectorAll("audio").forEach((player) => player.pause());
    content.replaceChildren();
    report("");
  }
  dialog.addEventListener("close", () => {
    controller.abort();
    clear();
  }, { once: true });
  function report(message, failed = false, retry = false) {
    notice.textContent = message;
    notice.classList.toggle("is-error", failed);
    refresh.hidden = !retry;
    if (message) notice.scrollIntoView({ block: "nearest" });
  }
  function lock(value) {
    busy = value;
    body.setAttribute("aria-busy", String(value));
    content.inert = value;
    refresh.disabled = value;
  }
  async function submit(payload, { remove = false } = {}) {
    if (!active() || busy) return;
    lock(true);
    close.disabled = true;
    report(remove ? "正在核对…" : "正在提交…");
    try {
      const result = await ui.api(path + (remove ? "/remove" : ""), {
        method: "POST", timeout: payload instanceof FormData ? 95000 : 35000,
        body: payload instanceof FormData ? payload : JSON.stringify(payload),
      });
      if (!active()) return;
      if (!result.ok || !result.data?.ok) {
        // These explicit refusals leave the draft editable. An uncertain
        // write, stale revision or pending review must not offer resubmit.
        if (["PROFILE_MEDIA_INVALID", "PROFILE_UPLOAD_FAILED", "PROFILE_REJECTED", "FEEDBACK_REJECTED"]
          .includes(result.data?.code) && !remove) {
          return report(result.data.error || "提交失败，请检查后再试", true);
        }
        if (result.status === 202 || result.status >= 500 || result.status === 409) {
          return awaiting(result.data?.error || "暂未收到结果，请稍后刷新核对");
        }
        return report(result.data?.error || "提交失败，请检查后再试", true);
      }
      clear();
      const label = key === "feedback" ? "感谢反馈，意见已送达" : remove ? "已移除" : "已提交，等待审核";
      content.append(element("h3", label));
      close.textContent = "完成";
      if (key !== "feedback") {
        ui.invalidate();
        content.append(button("查看当前状态", load));
      }
    } catch {
      if (active()) awaiting("暂未收到结果，请勿重复提交");
    } finally {
      lock(false);
      close.disabled = false;
    }
  }
  function awaiting(message) {
    clear();
    report(message, true, key !== "feedback");
    close.textContent = "关闭";
  }
  function removal(data) {
    if (!data.can_remove) return;
    const action = button("移除" + TITLES[key], () => {
      const cancel = button("取消", () => {
        confirmation.replaceWith(action);
        action.focus();
      });
      const accept = button("确认移除", () => submit(
        { revision: data.revision, confirm: true }, { remove: true }
      ), "danger");
      const confirmation = row(cancel, accept);
      action.replaceWith(confirmation);
      cancel.focus();
    });
    content.append(action);
  }
  function feedback() {
    const field = element("textarea");
    field.maxLength = 500;
    field.rows = 6;
    const heading = element("div", "", "profile-field-heading");
    const title = element("label", "反馈内容");
    title.htmlFor = field.id = "showcase-feedback";
    const length = element("span", "0 / " + field.maxLength);
    length.id = "showcase-feedback-count";
    const privacy = element("p", "请勿填写密码、验证码或他人的个人信息。", "field-help");
    privacy.id = "showcase-feedback-privacy";
    heading.append(title, length);
    field.placeholder = "遇到了什么问题？可以说说当时的操作。";
    field.setAttribute("aria-describedby", privacy.id + " " + length.id);
    const send = button("提交反馈", () => submit({ content: field.value.trim() }), "primary");
    send.disabled = true;
    field.oninput = () => {
      send.disabled = !field.value.trim();
      length.textContent = field.value.length + " / " + field.maxLength;
    };
    const group = element("div", "", "showcase-feedback");
    group.append(heading, field);
    content.append(group, privacy, send);
  }
  function showTags(data) {
    const items = data.items || [];
    if (!items.length) {
      content.append(element("p", "暂无可申请的标签", "field-help"));
      return;
    }
    const list = element("div", "", "tag-catalog");
    function draw(query) {
      list.replaceChildren();
      for (const item of items) {
        if (!item.tag.toLowerCase().includes(query)) continue;
        const detail = element("div");
        detail.append(element("strong", item.tag));
        if (item.award && item.award !== "0") detail.append(element("small", "奖励：" + item.award));
        const line = element("div", "", "showcase-tag");
        const apply = () => {
          clear();
          content.append(button("返回标签列表", () => {
            clear();
            showTags(data);
          }), element("h3", item.tag));
          if (item.description) content.append(element("p", item.description, "field-help"));
          content.append(element("p", "请只提交申请所需的图片，避免泄露个人隐私。", "field-help"));
          pickPhotos({ tag: item.tag });
          dialog.scrollTop = 0;
        };
        line.append(detail, item.can_apply
          ? button(item.status === "已拒绝" ? "重新申请" : "申请", apply)
          : element("span", item.status || "暂不可申请"));
        list.append(line);
      }
      if (!list.childNodes.length) list.append(element("p", "没有匹配的标签", "field-help"));
    }
    if (items.length > 6) {
      const search = element("input");
      search.type = "search";
      search.placeholder = "搜索标签";
      search.setAttribute("aria-label", "搜索标签");
      search.oninput = () => draw(search.value.trim().toLowerCase());
      content.append(search);
    }
    content.append(list);
    draw("");
  }

  function showAlbum(data) {
    if (data.status) content.append(element("h3", data.status));
    if (data.photos?.length) {
      const gallery = element("div", "", "showcase-grid");
      for (const [index, src] of data.photos.entries()) {
        const preview = element("img");
        preview.alt = "相册照片 " + (index + 1);
        preview.referrerPolicy = "no-referrer";
        preview.src = src;
        const enlarge = button("", () => {
          const next = !enlarge.classList.contains("expanded");
          gallery.querySelectorAll(".expanded").forEach((node) => {
            node.classList.remove("expanded");
            node.setAttribute("aria-expanded", "false");
          });
          enlarge.classList.toggle("expanded", next);
          enlarge.setAttribute("aria-expanded", String(next));
          enlarge.scrollIntoView({ block: "nearest" });
        });
        enlarge.setAttribute("aria-expanded", "false");
        enlarge.append(preview);
        gallery.append(enlarge);
      }
      content.append(gallery);
    }
    if (data.can_apply) {
      content.append(element("p", "审核通过后照片会向其他用户展示。可选 1 至 9 张。", "field-help"));
      pickPhotos({ revision: data.revision });
    }
    removal(data);
  }
  function pickPhotos(fields) {
    const selector = element("input");
    selector.type = "file";
    selector.accept = "image/jpeg,image/png,image/webp";
    selector.multiple = true;
    selector.hidden = true;
    const selection = element("div", "", "showcase-grid");
    const pick = button("选择照片", () => selector.click());
    const send = button("提交审核", () => {
      if (!photos.length || preparing || crop || released) return;
      const payload = new FormData();
      for (const [name, value] of Object.entries(fields)) payload.append(name, value);
      for (const photo of photos) payload.append("file", photo.blob, "photo.jpg");
      submit(payload);
    }, "primary");
    const order = button("调整顺序", () => {
      if (preparing || busy || released || crop || photos.length < 2) return;
      const current = photos.slice();
      tools.sortPhotos(order, current.map((photo) => photo.preview), ui, (indices) => {
        if (!active() || released || busy || preparing || photos.length !== current.length ||
            photos.some((photo, index) => photo !== current[index])) return;
        photos.splice(0, photos.length, ...indices.map((index) => current[index]));
        render();
      });
    });
    order.setAttribute("aria-haspopup", "dialog");
    const controls = row(pick, order, send);
    const edit = element("div", "", "showcase-crop");
    const photos = [];
    let preparing = false;
    let crop;
    let released = false;
    edit.hidden = true;
    content.append(selector, selection, controls, edit);
    cleanup = () => {
      released = true;
      for (const photo of photos) URL.revokeObjectURL(photo.preview);
      crop?.release();
    };
    async function cropPhoto(photo) {
      if (preparing || busy || released) return;
      edit.innerHTML = '<div class="portrait-stage"><canvas width="768" height="768" tabindex="0" aria-label="拖动或用方向键调整照片"></canvas></div>' +
        '<div class="portrait-scale"><label for="album-scale">缩放</label><input id="album-scale" type="range" min="1" max="4" step="0.01" value="1" /></div>' +
        '<div class="showcase-actions"><button type="button" class="btn secondary" data-rotate>旋转</button>' +
        '<button type="button" class="btn secondary" data-reset>还原</button></div>';
      crop = tools.bindCropper(edit);
      function done() {
        crop.release();
        crop = null;
        edit.hidden = true;
        selection.hidden = controls.hidden = false;
        render();
        selection.children[photos.indexOf(photo)]?.querySelector("button")?.focus({ preventScroll: true });
      }
      edit.append(row(button("取消", done), button("完成裁剪", async () => {
        if (preparing) return;
        preparing = true;
        edit.inert = true;
        try {
          const blob = await crop.jpeg();
          if (!active() || released) return;
          URL.revokeObjectURL(photo.preview);
          photo.blob = blob;
          photo.preview = URL.createObjectURL(blob);
          done();
        } catch { report("图片暂时无法裁剪", true); }
        finally { preparing = false; edit.inert = false; }
      }, "primary")));
      preparing = true;
      try {
        await crop.set(photo.file);
        if (released || !active()) return;
        selection.hidden = controls.hidden = true;
        edit.hidden = false;
        edit.scrollIntoView({ block: "nearest" });
      } catch (error) {
        if (active() && !released) { done(); report(error.message, true); }
      } finally { preparing = false; }
    }
    function render() {
      selection.replaceChildren();
      pick.textContent = photos.length ? "继续添加" : key === "tags" ? "选择图片" : "选择照片";
      pick.disabled = photos.length >= 9;
      order.hidden = key !== "album" || photos.length < 2;
      send.disabled = !photos.length;
      for (const [index, photo] of photos.entries()) {
        const cell = element("div", "", "showcase-tile");
        const preview = element("img");
        preview.alt = "待提交照片 " + (index + 1);
        preview.src = photo.preview;
        if (key === "album") {
          const editImage = button("", () => cropPhoto(photo));
          editImage.append(preview, element("span", "裁剪"));
          cell.append(editImage);
        } else cell.append(preview);
        const remove = button("移除", () => {
          if (preparing || busy || released) return;
          photos.splice(index, 1);
          URL.revokeObjectURL(photo.preview);
          render();
          const next = selection.children[Math.min(index, photos.length - 1)];
          (next?.lastElementChild || pick).focus({ preventScroll: true });
        });
        remove.setAttribute("aria-label", "移除第 " + (index + 1) + " 张照片");
        cell.append(remove);
        selection.append(cell);
      }
    }
    render();
    selector.onchange = async () => {
      const files = [...selector.files];
      selector.value = "";
      if (preparing || busy || !files.length || released) return;
      if (files.length + photos.length > 9) return report("最多可选 9 张图片", true);
      preparing = true;
      controls.inert = selection.inert = true;
      try {
        for (const file of files) {
          if (!active() || released) return;
          if (photos.some((p) => p.file.name === file.name && p.file.size === file.size && p.file.lastModified === file.lastModified)) {
            throw new Error("已选过这张图片");
          }
          report("正在准备图片…");
          const image = await tools.loadImage(file);
          const canvas = document.createElement("canvas");
          const w = image.naturalWidth, h = image.naturalHeight;
          const factor = key === "album" ? 768 / Math.min(w, h) : Math.min(1, 1920 / Math.max(w, h));
          canvas.width = key === "album" ? 768 : Math.max(1, Math.round(w * factor));
          canvas.height = key === "album" ? 768 : Math.max(1, Math.round(h * factor));
          const ctx = canvas.getContext("2d", { alpha: false });
          ctx.fillStyle = "#fff";
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(image, (canvas.width - w * factor) / 2, (canvas.height - h * factor) / 2, w * factor, h * factor);
          const blob = await tools.jpegBlob(canvas);
          canvas.width = canvas.height = 1;
          if (!active() || released) return;
          if (photos.reduce((n, p) => n + p.blob.size, blob.size) > 18 * 1024 * 1024) {
            throw new Error("处理后的图片合计超过 18 MB，请减少数量");
          }
          photos.push({ file, blob, preview: URL.createObjectURL(blob) });
        }
        report("");
      } catch (error) {
        if (active() && !released) report(error.message || "图片处理失败", true);
      } finally {
        preparing = false;
        controls.inert = selection.inert = false;
        if (!released) render();
      }
    };
  }

  function showVoice(data) {
    if (data.audio) {
      content.append(element("h3", data.status + " · " + data.duration + " 秒"), audioPlayer(data.audio));
      removal(data);
      return;
    }
    if (!data.can_apply) return;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      report("当前浏览器无法录音，请在支持麦克风的安全网页使用", true);
      return;
    }
    const preview = audioPlayer("");
    preview.hidden = true;
    const timer = element("p", "录制 5 至 60 秒。试听后再提交，审核通过后展示。", "field-help");
    const discard = button("删除录音", resetTake);
    const record = button("开始录音", toggleRecording);
    const send = button("提交审核", () => {
      if (take && !recorder) {
        const payload = new FormData();
        payload.append("revision", data.revision);
        payload.append("file", take, "recording");
        submit(payload);
      }
    }, "primary");
    send.disabled = true;
    discard.hidden = true;
    content.append(timer, preview, row(record, discard), send);
    let take, stream, recorder, interval, source, starting = false, released = false;
    function resetTake() {
      preview.pause();
      preview.removeAttribute("src");
      preview.load();
      if (source) URL.revokeObjectURL(source);
      source = take = null;
      preview.hidden = discard.hidden = true;
      send.disabled = true;
      record.textContent = "开始录音";
      timer.textContent = "录制 5 至 60 秒。试听后再提交，审核通过后展示。";
    }
    function stopMic() {
      clearInterval(interval);
      if (recorder && recorder.state !== "inactive") recorder.stop();
      stream?.getTracks().forEach((track) => track.stop());
      stream = null;
    }
    function hide() {
      if (document.hidden) stopMic();
    }
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("pagehide", stopMic);
    cleanup = () => {
      released = true;
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("pagehide", stopMic);
      stopMic();
      resetTake();
    };
    async function toggleRecording() {
      if (starting || busy || released) return;
      if (recorder) {
        record.disabled = true;
        stopMic();
        return;
      }
      starting = true;
      record.disabled = true;
      send.disabled = true;
      discard.hidden = true;
      preview.pause();
      report("正在请求麦克风权限…");
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        if (released || !active() || document.hidden) {
          stopMic();
          if (active()) report("请回到页面后重新录制");
          return;
        }
        const chunks = [];
        let failed = false;
        for (const mimeType of [...ui.recorderMimeTypes(), ""]) {
          try {
            recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
            break;
          } catch { /* Try the browser's next supported format. */ }
        }
        if (!recorder) throw new Error("unsupported");
        const start = performance.now();
        recorder.ondataavailable = (event) => {
          if (!released && event.data?.size) chunks.push(event.data);
        };
        recorder.onerror = () => { failed = true; stopMic(); };
        recorder.onstop = () => {
          const type = recorder.mimeType || chunks[0]?.type || "audio/webm";
          recorder = null;
          stopMic();
          if (!active() || released) return;
          record.disabled = false;
          record.textContent = "开始录音";
          const seconds = Math.min(60, Math.floor((performance.now() - start) / 1000));
          if (failed || !chunks.length || seconds < 5) {
            timer.textContent = "请录制 5 至 60 秒";
            return report(failed || !chunks.length ? "没有收到录音，请重新录制" : "录音不足 5 秒，请重新录制", true);
          }
          take = new Blob(chunks, { type });
          if (take.size > 4 * 1024 * 1024) {
            resetTake();
            return report("录音过大，请缩短后重新录制", true);
          }
          source = URL.createObjectURL(take);
          preview.src = source;
          timer.textContent = "试听录音 · " + seconds + " 秒";
          record.textContent = "重新录制";
          preview.hidden = discard.hidden = send.disabled = false;
        };
        recorder.start();
        resetTake();
        record.textContent = "完成录音";
        timer.textContent = "录音中 · 0 秒";
        report("");
        interval = setInterval(() => {
          const elapsed = Math.floor((performance.now() - start) / 1000);
          timer.textContent = "录音中 · " + elapsed + " 秒";
          if (elapsed >= 60) stopMic();
        }, 200);
      } catch {
        stopMic();
        recorder = null;
        if (active()) report("录音未开始，请检查麦克风权限和设备占用", true);
      } finally {
        starting = false;
        record.disabled = false;
        if (!recorder && take) discard.hidden = send.disabled = false;
      }
    }
  }
  async function load() {
    if (busy || !active()) return;
    clear();
    close.textContent = "关闭";
    if (key === "feedback") return feedback();
    lock(true);
    report("加载中…");
    try {
      const { data, ok } = await ui.api(path, { cache: "no-store", signal: controller.signal, timeout: 30000 });
      if (!active()) return;
      if (!ok || !data?.ok) return report(data?.error || "未能读取当前资料", true, true);
      report("");
      if (key === "tags") showTags(data);
      if (key === "album") showAlbum(data);
      if (key === "intro") showVoice(data);
      if (key === "personality") {
        content.append(element("h3", data.type || "还没有测试结果"));
        content.append(element("p", data.description || "可在小贝乐园 App 完成性格测试。", "field-help"));
      }
    } catch {
      if (active()) report("未能读取当前资料，请稍后再试", true, true);
    } finally { lock(false); }
  }
  await load();
}
