"use strict";

// Display only. No request interception, persistent chat data or push subscription.
self.addEventListener("message", (event) => {
  const key = event.data?.key;
  const clientId = event.source?.id;
  if (!clientId || typeof key !== "string" || !key || key.length > 64) return;
  if (event.data?.type === "close-message") {
    event.waitUntil(self.registration.getNotifications({ tag: "xbly-message" }).then((notices) => {
      notices.forEach((notice) => {
        if (notice.data?.clientId === clientId && notice.data?.key === key) notice.close();
      });
    }));
    return;
  }
  if (event.data?.type !== "show-message") return;
  event.waitUntil(self.registration.showNotification("XBLY 收到新消息", {
    body: "点击查看聊天",
    tag: "xbly-message",
    data: { key, clientId },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const { clientId, key } = event.notification.data || {};
  if (!clientId || !key) return;
  event.waitUntil(self.clients.get(clientId).then(async (client) => {
    if (client?.type !== "window") return;
    await client.focus();
    client.postMessage({ type: "open-message", key });
  }));
});
