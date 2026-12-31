// Loaded after file selection only. Draft files never enter storage, route
// URLs, the private asset library, or a remote service during preview.
const MIB = 1024 * 1024;
const TYPES = {
  image: ["image/jpeg", "image/png", "image/webp"],
  video: ["video/mp4", "video/quicktime"],
};

// Only these local, fixed validation messages belong in the composer.
export class AttachmentSelectionError extends Error {}

function readLocal(el, file, event) {
  const url = URL.createObjectURL(file);
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => finish(false), 12000);
    function finish(ok) {
      clearTimeout(timer);
      el.onload = el.onloadedmetadata = el.onerror = null;
      URL.revokeObjectURL(url);
      if (ok) resolve();
      else reject(new AttachmentSelectionError(el.tagName === "IMG" ? "图片无法预览，请换一张" : "视频无法预览，请换一个视频"));
    }
    el[event] = () => finish(true);
    el.onerror = () => finish(false);
    el.src = url;
  });
}

async function photoPreview(file) {
  if (file.size > 8 * MIB) throw new AttachmentSelectionError("每张照片不能超过 8 MB");
  const image = new Image();
  await readLocal(image, file, "onload");
  const w = image.naturalWidth, h = image.naturalHeight;
  if (Math.min(w, h) < 32 || Math.max(w, h) > 8192 || w * h > 16000000) {
    throw new AttachmentSelectionError("请选择每边 32 至 8192 像素、总计不超过 1600 万像素的照片");
  }
  // Keep a small preview, not nine full-size decoded images on a phone.
  const canvas = document.createElement("canvas");
  const ratio = Math.min(1, 360 / Math.max(w, h));
  canvas.width = Math.max(1, Math.round(w * ratio));
  canvas.height = Math.max(1, Math.round(h * ratio));
  const ctx = canvas.getContext("2d", { alpha: false });
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => canvas.toBlob((blob) => {
    if (blob) resolve(blob);
    else reject(new AttachmentSelectionError("照片处理失败，请重选"));
  }, "image/jpeg", 0.85));
}

async function moviePreview(file) {
  const header = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  if (file.size < 32 || String.fromCharCode(...header.slice(4, 8)) !== "ftyp") {
    throw new AttachmentSelectionError("视频文件无效，请换一个 MP4 或 MOV 视频");
  }
  const player = document.createElement("video");
  player.preload = "metadata";
  player.playsInline = true;
  try {
    try {
      await readLocal(player, file, "onloadedmetadata");
    } catch (error) {
      // A browser may accept MP4 files but not this device's video codec.
      // Do not upload to obtain a preview; require an explicit local check.
      if (player.error?.code === 4) return null;
      throw error;
    }
    if (!player.videoWidth || !player.videoHeight || !Number.isFinite(player.duration)
        || player.duration < 1 || player.duration > 60.05) {
      throw new AttachmentSelectionError("请选择 1 至 60 秒的短视频");
    }
    return file;
  } finally {
    player.removeAttribute("src");
    player.load();
  }
}

export function createAttachments(kind) {
  const files = [];
  let disposed = false;
  return {
    kind,
    get count() { return files.length; },
    get needsCheck() { return files.some((item) => !item.url && !item.checked); },
    get previews() { return files.map((file) => file.url); },
    reorder(indices, previews) {
      if (disposed || kind !== "image" || files.length !== previews.length ||
          files.some((file, i) => file.url !== previews[i]) || files.length !== indices.length ||
          new Set(indices).size !== files.length || !indices.every((i) => Number.isInteger(i) && files[i])) return;
      files.splice(0, files.length, ...indices.map((i) => files[i]));
    },
    async add(selection) {
      const next = [...files.map((item) => item.file), ...selection];
      if (kind === "image" && next.length > 9) throw new AttachmentSelectionError("最多选择 9 张照片");
      if (kind === "video" && next.length !== 1) throw new AttachmentSelectionError("一次只能选择一个视频");
      if (next.some((file) => !file.size || !TYPES[kind].includes(file.type))) {
        throw new AttachmentSelectionError(kind === "image" ? "请选择 JPG、PNG 或 WebP 照片" : "请选择 MP4 或 MOV 视频");
      }
      if (next.reduce((total, file) => total + file.size, 0) > 20 * MIB) {
        throw new AttachmentSelectionError("附件合计不能超过 20 MB");
      }
      const prepared = [];
      for (const file of selection) {
        if (disposed) return;
        const preview = await (kind === "image" ? photoPreview(file) : moviePreview(file));
        prepared.push({ file, preview });
      }
      // An invalid selection never silently removes earlier attachments.
      if (!disposed) {
        for (const { file, preview } of prepared) {
          files.push({ file, url: preview ? URL.createObjectURL(preview) : "", checked: false });
        }
      }
    },
    remove(index) {
      if (!Number.isInteger(index) || !files[index]) return;
      const [{ url }] = files.splice(index, 1);
      if (url) URL.revokeObjectURL(url);
    },
    dispose() {
      disposed = true;
      for (const item of files.splice(0)) if (item.url) URL.revokeObjectURL(item.url);
    },
    render(grid) {
      grid.querySelectorAll("video").forEach((video) => video.pause());
      grid.replaceChildren();
      grid.classList.toggle("has-video", kind === "video");
      files.forEach((item, index) => {
        const { url, file } = item;
        const tile = document.createElement("div");
        tile.className = "moment-compose-preview-item";
        const preview = document.createElement("div");
        preview.className = "moment-compose-preview-media";
        const label = (kind === "image" ? "照片 " : "视频 ") + (index + 1);
        if (!url) {
          preview.className = "moment-video-check";
          const filename = document.createElement("bdi");
          const size = file.size < MIB / 10 ? Math.ceil(file.size / 1024) + " KB" : (file.size / MIB).toFixed(1) + " MB";
          filename.textContent = file.name + " · " + size;
          const help = document.createElement("p");
          help.textContent = "此浏览器不能预览，请在相册中核对视频（1 至 60 秒）。";
          const check = document.createElement("label");
          const input = document.createElement("input");
          input.type = "checkbox";
          input.checked = item.checked;
          input.oninput = () => { item.checked = input.checked; };
          check.append(input, "我已核对视频");
          preview.append(filename, help, check);
        } else {
          const el = document.createElement(kind === "image" ? "img" : "video");
          if (kind === "image") el.alt = label;
          else {
            el.controls = el.playsInline = true;
            el.preload = "metadata";
            el.setAttribute("aria-label", label);
          }
          el.src = url;
          preview.append(el);
        }
        const remove = document.createElement("button");
        remove.className = "btn quiet small";
        remove.type = "button";
        remove.dataset.action = "remove-moment-attachment";
        remove.dataset.index = String(index);
        remove.textContent = "移除";
        remove.setAttribute("aria-label", "移除" + label);
        tile.append(preview, remove);
        grid.append(tile);
      });
    },
    payload(values) {
      if (!files.length || disposed || this.needsCheck || values.visibility_scope !== "公开") throw new Error("请确认附件和可见范围");
      const body = new FormData();
      body.set("kind", kind);
      body.set("confirm_public", "yes");
      for (const name of ["text", "topic", "visibility_scope", "comment_mode"]) {
        body.set(name, String(values[name] || "").trim());
      }
      files.forEach(({ file }, index) => body.append("file", file, kind === "image" ? "photo-" + index : "clip"));
      return body;
    },
  };
}
