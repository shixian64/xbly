// A controllable track-only recognizer. Never let the harness open a microphone,
// contact a speech vendor or ask the host browser to install a language pack.
() => {
  const trace = window.offline = {
    pack: "downloadable", installs: 0, mic: 0, speaker: 0, sdk: 0, starts: 0,
    stops: 0, closed: 0, aborts: 0, policies: [], duration: 3, hold: false,
  };
  if (navigator.mediaDevices) {
    navigator.mediaDevices.getUserMedia = async () => { trace.mic++; throw Error("no microphone"); };
  }

  class Recognizer {
    static async available(opts) {
      return opts.langs.join() === "zh-CN" && opts.processLocally === true ? trace.pack : "unavailable";
    }
    static async install(opts) {
      if (!opts.processLocally || opts.langs.join() !== "zh-CN") return false;
      trace.installs++;
      trace.pack = "available";
      return true;
    }
    start(track) {
      if (!track || track !== trace.track || !this.processLocally || this.lang !== "zh-CN") {
        throw Error("missing local track");
      }
      trace.starts++;
      trace.recognizer = this;
      this.onstart();
    }
    stop() {
      const result = text => Object.assign([{transcript: text}], {isFinal: true});
      this.onresult({resultIndex: 0, results: [result("今天"), result("有阳光")]});
      this.onend();
    }
    abort() { trace.aborts++; }
  }
  Recognizer.prototype.processLocally = false;
  window.SpeechRecognition = Recognizer;
  const append = document.body.append.bind(document.body);
  document.body.append = (...nodes) => {
    append(...nodes);
    for (const frame of nodes) {
      if (frame.tagName !== "IFRAME" || frame.title !== "本机语音识别") continue;
      const scope = frame.contentWindow;
      scope.SpeechRecognition = Recognizer;
      trace.policies.push(frame.allow);
      const doc = scope.document;
      // WebKit has no document.featurePolicy; use the actual policy on Chromium.
      if (trace.insecure || !(doc.permissionsPolicy || doc.featurePolicy)) {
        Object.defineProperty(doc, "permissionsPolicy", {value: {
          allowsFeature: name => Boolean(trace.insecure) || !frame.allow.includes(name + " 'none'"),
        }});
      }
    }
  };

  window.AudioContext = class {
    async decodeAudioData(data) {
      if (!data.byteLength || trace.badCodec) throw Error("bad file");
      return {duration: trace.duration};
    }
    createMediaStreamDestination() {
      trace.track = {kind: "audio", readyState: "live", stop() { trace.stops++; }};
      trace.destination = {stream: {getAudioTracks: () => [trace.track]}};
      return trace.destination;
    }
    createBufferSource() {
      return {
        connect(output) { if (output !== trace.destination) trace.speaker++; },
        stop() {}, disconnect() {},
        start() { if (!trace.hold) this.onended(); },
      };
    }
    async close() { trace.closed++; }
  };
}
