// Deterministic events for races that real decoders do not allow a test to
// schedule. Leave all unrelated audio, recording previews and videos alone.
(() => {
  const events = window.voiceEvents = [];
  const proto = HTMLMediaElement.prototype;
  const isVoice = el => el.dataset.voiceTransport === "true";
  const states = new WeakMap();
  const state = el => {
    if (!states.has(el)) {
      states.set(el, { paused: true, ended: false, readyState: 0, currentTime: 0, duration: 18, error: null, src: "" });
    }
    return states.get(el);
  };
  for (const name of ["paused", "ended", "readyState", "currentTime", "duration", "error", "src"]) {
    const base = Object.getOwnPropertyDescriptor(proto, name);
    Object.defineProperty(proto, name, {
      configurable: true,
      get() { return isVoice(this) ? state(this)[name] : base.get.call(this); },
      set(value) { if (isVoice(this)) state(this)[name] = value; else base.set?.call(this, value); },
    });
  }

  const { play, pause, load } = proto;
  proto.load = function () { if (!isVoice(this)) return load.call(this); };
  proto.pause = function () {
    if (!isVoice(this)) return pause.call(this);
    if (this.paused) return;
    this.paused = true;
    events.push("pause:" + this.dataset.audioMessageId);
    this.dispatchEvent(new Event("pause"));
  };
  window.transport = () => document.querySelector("audio[data-voice-transport]");
  window.advance = (event, updates = {}, el = transport()) => {
    Object.assign(state(el), updates);
    el.dispatchEvent(new Event(event));
  };
  proto.play = function () {
    if (!isVoice(this)) return play.call(this);
    events.push("play:" + this.dataset.audioMessageId);
    this.ended = false;
    this.paused = false;
    this.dispatchEvent(new Event("play"));
    if (window.forbidOnce) {
      window.forbidOnce = false;
      this.paused = true;
      return Promise.reject(new DOMException("needs tap", "NotAllowedError"));
    }
    if (window.deferPlayback) {
      return new Promise(resolve => {
        window.settlePlayback = () => {
          if (!this.paused) advance("playing", { readyState: 4 }, this);
          resolve();
        };
      });
    }
    advance("loadedmetadata", { readyState: 1 }, this);
    advance("playing", { readyState: 4 }, this);
    return Promise.resolve();
  };
})();
