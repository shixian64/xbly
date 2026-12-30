// REST chat wire contract. No DOM, session state, network calls or automatic retries.
// Loaded before app.js as a classic deferred script (no bundler required).
const ChatDelivery = (() => {
  "use strict";

  const uncertainErrors = new Set(["timeout", "network", "offline", "invalid-response"]);
  const beforeSendErrors = new Set([
    "IMAGE_UPLOAD_FAILED", "JD_IMAGE_CHANNEL_UNAVAILABLE", "JD_MEDIA_CHANNEL_UNAVAILABLE",
    "JD_IMAGE_SEND_FAILED", "JD_MEDIA_SEND_FAILED",
  ]);
  const fileTypes = new Map([
    ["image", ["图片", "jpg"]],
    ["audio", ["语音", "m4a"]],
    ["video", ["视频", "mp4"]],
    ["file", ["文件", "bin"]],
  ]);

  function requestFor(pending) {
    const { id, peer, kind, payload, retryFile: file, retryMeta: meta } = pending;
    const clientId = pending.clientMessageId || id;
    if (!clientId || !peer) throw new Error("消息标识或接收人缺失");
    const target = { to: peer, client_message_id: clientId };
    if (kind === "text") {
      return {
        path: "/api/im/rest/send", label: "消息", timeout: 25000,
        body: JSON.stringify({ ...target, text: pending.text, quote: pending.quote }),
      };
    }
    if (kind === "face") {
      return {
        path: "/api/im/sticker/send", label: "表情", timeout: 25000,
        body: JSON.stringify({
          ...target, peer, target_id: peer, data: payload.data,
          url: pending.media.url, index: payload.index,
        }),
      };
    }
    if (!fileTypes.has(kind) || !file) throw new Error("消息附件不可用");
    const [label, extension] = fileTypes.get(kind);
    const body = new FormData();
    body.append("to", peer);
    body.append("peer", peer);
    body.append("target_id", peer);
    body.append("client_message_id", clientId);
    if (kind !== "image") {
      body.append("kind", kind);
      for (const field of ["duration", "width", "height"]) {
        if (Number(meta?.[field]) > 0) body.append(field, String(meta[field]));
      }
    }
    body.append("file", file, file.name || `${kind}-${Date.now()}.${extension}`);
    return {
      path: kind === "image" ? "/api/im/image/send" : "/api/im/media/send",
      label, body, timeout: kind === "image" ? 90000 : 60000,
    };
  }

  function classify(result) {
    // Only the same positive evidence as bbw_prod.message_delivery.confirmed_send
    // permits a browser archive. A 202 or a missing receipt is not a success.
    const { ok, status, data } = result || {};
    const delivery = data?.delivery;
    if (data?.delivery_rejected === true || ["rejected", "failed", "error"].includes(delivery)) {
      return "failed";
    }
    if (
      status === 202 || status === 408 || data?.delivery_uncertain ||
      ["pending", "accepted", "processing", "unknown"].includes(delivery)
    ) return "pending";
    // A proxy may serialize a dropped response as {ok:false} even when
    // the provider already committed the message. Offer a retry only for
    // an explicit rejection or a known pre-write failure.
    if (status >= 500 && status < 600) {
      return data?.ok === false && (data.delivery_not_sent === true || beforeSendErrors.has(data.code))
        ? "failed" : "pending";
    }
    if (data?.ok === false || (status >= 400 && status < 500)) return "failed";
    if (
      status === 200 && ok === true && data?.ok === true && !data.delivery_rejected &&
      (delivery == null || ["sent", "delivered", "confirmed"].includes(delivery))
    ) return "sent";
    return "pending";
  }

  function messageFields(pending, response, delivery) {
    const text = pending.kind === "text";
    // Text may have a separate compatibility mirror. Its canonical ID is
    // not the provider's message key and cannot replace the local send ID.
    const messageId = String(response.message_id || response.msg_uid || "").trim();
    const canonicalId = text ? "" : String(response.canonical_message_id || messageId || response.msg_key || "").trim();
    const remoteId = canonicalId || messageId;
    const local = delivery === "pending" && !remoteId;
    return {
      id: remoteId || pending.id,
      clientMessageId: String(pending.clientMessageId || pending.id),
      msgKey: local ? "" : String(response.msg_key || remoteId),
      ...(!text ? { canonicalMessageId: canonicalId } : {}),
      ...(response.sequence ? { sequence: String(response.sequence) } : {}),
      source: local ? "local" : String(response.source || (text ? "rest" : "jd_chat")),
      provider: local ? "" : String(response.provider || (text ? "tim-rest" : "jd-chat")),
      delivery,
      progress: delivery === "sent" ? 1 : 0,
      peerRead: false,
      retryError: "",
    };
  }

  function receiptFor(pending, result) {
    // Some legacy responses omit these fields. When present they must match
    // this exact write, even if a proxy returned an otherwise successful 200.
    const data = result?.data;
    const mismatches = (actual, expected) =>
      actual != null && actual !== "" && String(actual).trim() !== String(expected);
    if (
      mismatches(data?.client_message_id, pending.clientMessageId || pending.id) ||
      mismatches(data?.target_id, pending.peer) || mismatches(data?.to, pending.peer)
    ) result = null;

    const delivery = classify(result);
    const accepted = result?.ok === true && data?.ok === true;
    const response = accepted || delivery === "failed" ? result?.data || {} : {};
    return {
      response, accepted, archiveAccepted: result?.archiveAccepted === true,
      receipt: delivery === "failed" ? { delivery } : messageFields(pending, response, delivery),
    };
  }

  return Object.freeze({
    requestFor,
    receiptFor,
    isUncertainError: (kind) => uncertainErrors.has(kind),
  });
})();
