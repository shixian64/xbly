// One stable media element for the selected voice message. Message rows are
// projections: replacing the log, adding an older page or expanding a transcript
// must not remove the element that owns the browser's decoder.
function createChatVoicePlayer({ isCurrent, resolveSource, mayRenew, draw, heard, beforePlay }) {
  const positions = new Map();
  let selected = null;
  let rate = 1;
  const positive = (n) => Number.isFinite(n) && n > 0;
  const owns = (slot) => selected === slot && isCurrent(slot.info);

  function state(info) {
    return positions.get(info.key) || {
      key: info.key, duration: info.duration || 0, time: 0, phase: "idle",
      heard: false, note: "",
    };
  }

  function keep(info) {
    const value = state(info);
    if (!value.duration && positive(info.duration)) value.duration = info.duration;
    positions.delete(info.key);
    positions.set(info.key, value);
    if (positions.size > 120) {
      for (const key of positions.keys()) {
        if (key !== selected?.info.key) { positions.delete(key); break; }
      }
    }
    return value;
  }

  function render(slot) {
    if (owns(slot)) draw(slot.progress);
  }

  function stopClock(slot) {
    clearTimeout(slot.slow);
    clearTimeout(slot.deadline);
    slot.slow = slot.deadline = 0;
  }

  function armClock(slot) {
    clearTimeout(slot.deadline);
    // Direct providers occasionally leave play() pending forever, with no
    // media error. Use at most one private compatibility read per intent.
    const backup = slot.info.archiveId && !slot.renewed;
    slot.deadline = setTimeout(() => {
      if (!owns(slot) || !slot.wants) return;
      if (backup && slot.audio) onInterrupted(slot, slot.audio);
      else fail(slot, "等待语音超时，请重试");
    }, backup ? 6000 : 18000);
  }

  function buffering(slot) {
    if (!slot.wants || slot.slow || !owns(slot)) return;
    slot.slow = setTimeout(() => {
      slot.slow = 0;
      if (owns(slot) && slot.wants) {
        slot.progress.phase = "loading";
        render(slot);
      }
    }, 500);
  }

  function releaseAudio(slot) {
    const audio = slot.audio;
    if (!audio) return;
    slot.audio = null;
    audio.pause();
    audio.removeAttribute("src");
    audio.load();
    audio.remove();
    if (slot.objectUrl) URL.revokeObjectURL(slot.objectUrl);
    slot.objectUrl = "";
    slot.source = "";
  }

  function sample(slot) {
    const audio = slot.audio;
    if (!audio || slot.pendingSeek !== null || slot.dragging || audio.seeking) return;
    if (positive(audio.currentTime)) slot.progress.time = audio.currentTime;
  }

  function pause(slot, note = "") {
    stopClock(slot);
    sample(slot);
    slot.wants = false;
    slot.intent += 1;
    slot.request?.abort();
    slot.request = null;
    slot.dragging = false;
    slot.progress.phase = "paused";
    slot.progress.note = note;
    slot.audio?.pause();
    render(slot);
  }

  function leave() {
    const slot = selected;
    if (!slot) return;
    if (slot.wants) pause(slot);
    stopClock(slot);
    selected = null;
    releaseAudio(slot);
  }

  function fail(slot, message) {
    if (!owns(slot)) return;
    pause(slot, message);
    slot.progress.phase = "failed";
    releaseAudio(slot);
    render(slot);
  }

  function applySeek(slot) {
    const { audio, progress } = slot;
    if (!audio || slot.dragging || audio.readyState < 1 || slot.pendingSeek === null) return;
    const to = positive(audio.duration) ? Math.min(audio.duration, slot.pendingSeek) : slot.pendingSeek;
    try {
      audio.currentTime = to;
      progress.time = to;
      slot.pendingSeek = null;
    } catch {
      // Some engines only advertise seekable ranges once data arrives.
      if (audio.readyState >= 2) {
        slot.pendingSeek = null;
        progress.time = audio.currentTime || 0;
        progress.note = "这段语音暂时无法跳转";
      }
    }
  }

  function onInterrupted(slot, audio, error) {
    if (!owns(slot) || slot.audio !== audio || !slot.wants) return;
    if (error?.name === "NotAllowedError") {
      pause(slot, "浏览器已暂停，请点播放继续");
      return;
    }
    if (error?.name === "AbortError" || audio.error?.code === 1) {
      if (!audio.seeking) pause(slot);
      return;
    }
    if (!slot.renewed && mayRenew(slot.info, slot.source)) {
      sample(slot);
      releaseAudio(slot);
      void request(slot, true);
      return;
    }
    const unsupported = audio.error?.code === 4 || audio.error?.code === 3 || error?.name === "NotSupportedError";
    fail(slot, unsupported ? "语音无法解码或地址已失效" : "语音加载失败，请重试");
  }

  function attach(slot, source) {
    const audio = document.createElement("audio");
    slot.audio = audio;
    // Keep the selected Blob itself for local decoding. Fetching its blob:
    // playback URL as data would violate connect-src; do not relax the CSP.
    slot.source = source;
    slot.pendingSeek = slot.progress.time > 0 ? slot.progress.time : null;
    const value = slot.progress;
    audio.hidden = true;
    audio.preload = "none";
    audio.dataset.voiceTransport = "true";
    audio.dataset.audioMessageId = slot.info.id;
    // Listeners are attached directly. A detached or superseded player's
    // late ended/error event cannot affect whichever message now owns sound.
    const on = (type, fn) => audio.addEventListener(type, () => {
      if (owns(slot) && slot.audio === audio) fn();
    });
    const metadata = () => {
      if (positive(audio.duration)) value.duration = audio.duration;
      applySeek(slot);
      render(slot);
    };
    on("loadedmetadata", metadata);
    on("durationchange", metadata);
    on("canplay", metadata);
    on("playing", () => {
      if (!slot.wants) { audio.pause(); return; }
      if (audio.paused || audio.ended) return;
      clearTimeout(slot.slow);
      slot.slow = 0;
      value.phase = "playing";
      if (!value.heard) {
        value.heard = true;
        heard(slot.info);
      }
      armClock(slot);
      render(slot);
    });
    on("waiting", () => buffering(slot));
    on("stalled", () => {
      if (audio.readyState < 3) buffering(slot);
    });
    on("timeupdate", () => {
      if (audio.ended || slot.dragging) return;
      const time = value.time;
      sample(slot);
      if (slot.wants && time !== value.time) {
        armClock(slot);
        if (!audio.paused && audio.readyState >= 2) {
          clearTimeout(slot.slow);
          slot.slow = 0;
          value.phase = "playing";
        }
      }
      render(slot);
    });
    on("seeked", () => {
      if (slot.wants) armClock(slot);
      sample(slot);
      render(slot);
    });
    on("pause", () => {
      // A system interruption (phone call, headset disconnect, another
      // player) is never permission to start playing again.
      if (slot.wants && audio.paused && !audio.ended && !audio.error) pause(slot);
    });
    on("ended", () => {
      if (!audio.ended) return;
      stopClock(slot);
      slot.wants = false;
      slot.intent += 1;
      slot.pendingSeek = null;
      slot.dragging = false;
      value.phase = "ended";
      value.time = 0;
      value.note = "";
      render(slot);
    });
    on("error", () => onInterrupted(slot, audio, audio.error));
    document.body.append(audio);
    audio.src = slot.objectUrl || source;
    audio.playbackRate = rate;
    return audio;
  }

  async function request(slot, renew = false) {
    const intent = ++slot.intent;
    const wanted = () => owns(slot) && slot.wants && slot.intent === intent;
    slot.renewed = renew || Boolean(slot.objectUrl) || !slot.info.source || slot.info.needsRefresh;
    slot.wants = true;
    slot.progress.phase = "loading";
    slot.progress.note = "";
    armClock(slot);
    render(slot);
    let audio = slot.audio;
    try {
      if (!audio) {
        // Do not await in the normal path: Safari needs the tap's activation.
        slot.request = new AbortController();
        const pending = resolveSource(slot.info, renew, slot.request.signal);
        const source = typeof pending === "string" ? pending : await pending;
        if (!wanted()) return;
        slot.request = null;
        if (!source) { fail(slot, "暂时无法获取这条语音"); return; }
        if (source instanceof Blob) slot.objectUrl = URL.createObjectURL(source);
        audio = attach(slot, source);
      }
      if (audio.ended) slot.pendingSeek = slot.progress.time;
      applySeek(slot);
      beforePlay(audio);
      await audio.play();
      if (selected === slot && slot.audio === audio && !slot.wants) audio.pause();
    } catch (error) {
      if (!wanted()) return;
      if (audio) onInterrupted(slot, audio, error);
      else fail(slot, "暂时无法获取语音，请重试");
    }
  }

  function toggle(info) {
    if (!isCurrent(info)) return;
    if (selected?.info.key !== info.key) leave();
    if (!selected) {
      selected = {
        info, progress: keep(info), audio: null, wants: false, intent: 0,
        source: "", objectUrl: "", request: null, renewed: false, pendingSeek: null, dragging: false,
      };
    }
    const slot = selected;
    slot.info = info;
    if (slot.wants) {
      pause(slot);
      return;
    }
    const retry = slot.progress.phase === "failed";
    void request(slot, retry && !info.archiveId && mayRenew(info, slot.source));
  }

  function seek(info, time, preview = false) {
    if (!isCurrent(info)) return;
    const value = keep(info);
    if (!positive(value.duration)) return;
    // Keep a seek to the rightmost pixel playable instead of jumping to 0.
    value.time = Math.max(0, Math.min(value.duration - 0.05, Number(time) || 0));
    if (value.phase === "ended" || value.phase === "idle") value.phase = "paused";
    if (selected?.info.key === info.key) {
      selected.dragging = preview;
      selected.pendingSeek = value.time;
      if (!preview) {
        if (selected.wants) armClock(selected);
        applySeek(selected);
      }
    }
    draw(value);
  }

  function cycleSpeed() {
    rate = rate === 1 ? 1.5 : rate === 1.5 ? 2 : 1;
    if (selected?.audio) selected.audio.playbackRate = rate;
    return rate;
  }

  function reconcile(info) {
    if (!selected) return;
    if (!owns(selected)) { leave(); return; }
    // A confirmed echo can supply a canonical ID or a renewable source.
    // Keep the decoder, playback position and the original user's intent.
    if (info && info.key === selected.info.key) {
      selected.info = info;
      if (selected.audio) selected.audio.dataset.audioMessageId = info.id;
    }
    // Replacing the log can detach a range input mid-gesture, before change.
    if (selected.dragging) {
      selected.dragging = false;
      applySeek(selected);
    }
    render(selected);
  }

  return {
    state, toggle, seek, leave, reconcile, cycleSpeed,
    get speed() { return rate; },
    get current() { return selected?.info; },
    get source() { return selected?.source; },
    pause() { if (selected?.wants) pause(selected); },
    forget(key) {
      if (selected?.info.key === key) leave();
      positions.delete(key);
    },
    reset() { leave(); positions.clear(); rate = 1; },
  };
}
