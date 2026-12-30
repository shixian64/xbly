// Optional, on-device recognition for a single existing message. Never call
// start() without a track: that overload listens to the microphone.
const options = { langs: ["zh-CN"], processLocally: true };
const unsupported = "此浏览器暂不支持中文离线转写";
const failure = (voiceNote, offerInstall = false) => Object.assign(new Error(voiceNote), { voiceNote, offerInstall });

function bounded(promise, signal, ms, message) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => finish(reject, failure(message)), ms);
    const abort = () => finish(reject, new DOMException("Aborted", "AbortError"));
    function finish(fn, result) {
      clearTimeout(timer);
      signal.removeEventListener("abort", abort);
      fn(result);
    }
    signal.addEventListener("abort", abort, { once: true });
    Promise.resolve(promise).then(
      (value) => finish(resolve, value),
      (error) => finish(reject, error)
    );
    if (signal.aborted) abort();
  });
}

async function checkPack(Recognition, signal, install) {
  if (typeof Recognition?.available !== "function" ||
      !("processLocally" in Recognition.prototype)) throw failure(unsupported);
  if (install) {
    if (typeof Recognition.install !== "function") throw failure(unsupported);
    const installed = await bounded(Recognition.install(options), signal, 120000, "中文离线包还未就绪，稍后再试");
    if (!installed) throw failure("未安装中文离线包，可稍后重试", true);
  }
  const state = await bounded(Recognition.available(options), signal, 6000, unsupported);
  if (state === "available") return;
  if (state === "downloading") throw failure("正在下载中文离线包，请稍后再试");
  if (state === "downloadable" && typeof Recognition.install === "function") {
    throw failure("需要下载浏览器的中文离线包，语音仅在本机识别。", true);
  }
  throw failure(unsupported);
}

// The browser must already have access to the original recording. Do not
// proxy private media or use an external recognizer to work around CORS.
async function readAudio(source, signal) {
  const blocked = "原语音无法在本机读取，暂时不能转写";
  const limit = 8 * 1024 * 1024;
  const tooLarge = "语音过大，暂不支持本机转写";
  try {
    const raw = await source(signal);
    if (!raw || signal.aborted) throw failure(blocked);
    if (raw instanceof Blob) {
      if (!raw.size) throw failure(blocked);
      if (raw.size > limit) throw failure(tooLarge);
      return await raw.arrayBuffer();
    }
    const url = new URL(raw, location.href);
    if (url.protocol !== "https:" && url.origin !== location.origin) throw failure(blocked);
    if (!["https:", "http:", "blob:"].includes(url.protocol)) throw failure(blocked);
    const response = await fetch(url.href, {
      signal, credentials: "same-origin", mode: "cors", redirect: "error",
      cache: "no-store", referrerPolicy: "no-referrer",
    });
    if (!response.ok || !response.body?.getReader) throw failure(blocked);
    if (Number(response.headers.get("Content-Length")) > limit) {
      void response.body.cancel().catch(() => {});
      throw failure(tooLarge);
    }
    const reader = response.body.getReader();
    const parts = [];
    let size = 0;
    while (!signal.aborted) {
      const { value, done } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > limit) {
        void reader.cancel().catch(() => {});
        throw failure(tooLarge);
      }
      parts.push(value);
    }
    if (!size || signal.aborted) throw failure(blocked);
    return new Blob(parts).arrayBuffer();
  } catch (error) {
    if (error?.voiceNote === tooLarge) throw error;
    throw Object.assign(failure(blocked), { retrySource: true });
  }
}

function localRecognizer(frame) {
  // This isolated, empty same-origin frame has microphone access explicitly
  // disabled. Fail closed if a browser ignores the track overload or policy.
  frame.hidden = true;
  frame.title = "本机语音识别";
  frame.allow = "microphone 'none'; camera 'none'";
  document.body.append(frame);
  const scope = frame.contentWindow;
  const policy = scope.document.permissionsPolicy || scope.document.featurePolicy;
  const Recognition = scope.SpeechRecognition || scope.webkitSpeechRecognition;
  if (!policy || policy.allowsFeature("microphone") !== false || !Recognition ||
      !("processLocally" in Recognition.prototype)) throw failure(unsupported);
  const recognition = new Recognition();
  recognition.processLocally = true;
  if (recognition.processLocally !== true) throw failure(unsupported);
  recognition.lang = options.langs[0];
  recognition.continuous = true;
  recognition.interimResults = false;
  return recognition;
}

export async function recognizeVoice({ source, recover, status, signal, install = false }) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!window.isSecureContext || !Context) throw failure(unsupported);
  if (signal.aborted) throw new DOMException("Aborted", "AbortError");
  await checkPack(Recognition, signal, install);
  const timeout = "本机转写超时，请稍后再试";
  const frame = document.createElement("iframe");
  const transfer = new AbortController();
  let context, input, recognition, track, tail;
  try {
    if (signal.aborted) throw new DOMException("Aborted", "AbortError");
    recognition = localRecognizer(frame);
    status("正在读取这条语音…");
    context = new Context();
    if (context.state === "suspended") {
      await bounded(context.resume(), signal, 3500, "请再次点转文字，启用本机识别");
    }
    const decode = async (get) => {
      const bytes = await bounded(readAudio(get, transfer.signal), signal, 15000, timeout);
      try {
        return await bounded(context.decodeAudioData(bytes), signal, 10000, timeout);
      } catch (error) {
        if (error?.voiceNote || signal.aborted) throw error;
        throw Object.assign(failure("本机不支持这条语音的格式"), { retrySource: true });
      }
    };
    let buffer;
    try {
      buffer = await decode(source);
    } catch (error) {
      if (!recover || !error?.retrySource || signal.aborted) throw error;
      status("正在读取兼容语音…");
      buffer = await decode(recover);
    }
    if (!buffer?.duration || buffer.duration > 180) throw failure("本机转写支持 3 分钟以内的语音");

    const output = context.createMediaStreamDestination();
    track = output.stream.getAudioTracks()[0];
    if (!track || track.kind !== "audio" || track.readyState !== "live") throw failure(unsupported);
    input = context.createBufferSource();
    input.buffer = buffer;
    input.connect(output); // No connection to speakers and no microphone.
    const segments = [];
    let complete = false, speech = false;
    status("正在本机转写…");
    const work = new Promise((resolve, reject) => {
      input.onended = () => {
        complete = true;
        tail = setTimeout(() => {
          try { recognition.stop(); } catch { /* already ended */ }
        }, 450);
      };
      recognition.onstart = () => {
        if (!signal.aborted) input.start();
      };
      recognition.onspeechstart = () => { speech = true; };
      recognition.onresult = (event) => {
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const result = event.results[i];
          if (result.isFinal) segments[i] = String(result[0]?.transcript || "").trim();
        }
      };
      recognition.onerror = (event) => {
        const note = event.error === "no-speech" ? "没有识别到清晰的语音" :
          event.error === "language-not-supported" ? unsupported : "本机转写未完成，请稍后再试";
        reject(failure(note));
      };
      recognition.onend = () => {
        const text = segments.join("").trim();
        if (!complete) reject(failure("本机转写已中断"));
        else if (!text) reject(failure(speech ? "浏览器未返回文字，仍可播放语音" : "没有识别到清晰的语音"));
        else resolve(text);
      };
      recognition.start(track);
    });
    return await bounded(work, signal, buffer.duration * 1000 + 15000, timeout);
  } finally {
    clearTimeout(tail);
    transfer.abort();
    if (recognition) {
      recognition.onstart = recognition.onspeechstart = recognition.onresult = null;
      recognition.onend = recognition.onerror = null;
      try { recognition.abort(); } catch { /* not started */ }
    }
    if (input) {
      input.onended = null;
      try { input.stop(); } catch { /* not started */ }
      input.disconnect();
    }
    track?.stop();
    if (context && context.state !== "closed") void context.close().catch(() => {});
    frame.remove();
  }
}
