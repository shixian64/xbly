// A local privacy barrier, not a credential or a substitute for server revocation.
// Keep the two cookie/session namespaces independent, including across tabs.
window.createLogoutGuard = function createLogoutGuard(scope, endpoint, onRemoteLogout) {
  const key = "xbly_logout_" + scope;
  const prefix = scope === "admin" ? "admin-" : "";
  const retry = document.getElementById(prefix + "logout-retry");
  const form = document.getElementById(prefix + "login-form");
  const message = document.getElementById(prefix + "login-message");
  let memory = "";
  let channel;
  let flight;

  function read() {
    try {
      const entry = document.cookie.split("; ").find(value => value.startsWith(key + "="));
      return entry ? entry.slice(key.length + 1) : memory;
    } catch {
      return memory;
    }
  }

  function mark(value) {
    memory = value;
    try {
      const secure = location.protocol === "https:" ? "; Secure" : "";
      document.cookie = key + "=" + value + "; Path=/; SameSite=Lax; Max-Age=34560000" + secure;
    } catch {
      // A browser with cookies blocked can still mask the current page.
    }
    try { channel?.postMessage(value); } catch { /* Check again on visibility change. */ }
  }

  // Keep a non-sensitive completion generation so a page restored from the
  // back/forward cache can drop its old DOM even if it missed both messages.
  let observed = read();
  const pending = () => read().startsWith("pending-");
  function refresh() {
    const current = read();
    if (current === observed) return;
    observed = current;
    onRemoteLogout();
  }

  try {
    channel = new BroadcastChannel(key);
    channel.onmessage = refresh;
  } catch { /* Some privacy modes do not allow cross-tab messaging. */ }
  window.addEventListener("pageshow", refresh);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });

  function render(confirmedMessage = "") {
    const blocked = pending() || Boolean(flight);
    for (const child of form.children) {
      if (child !== message && child !== retry) child.inert = blocked;
    }
    retry.hidden = !blocked;
    retry.disabled = Boolean(flight);
    message.textContent = flight ? "正在退出，尚未收到服务端确认…" :
      blocked ? "尚未确认退出，请重试。确认前请勿将设备交给他人。" : confirmedMessage;
    if (blocked && !flight) retry.focus({ preventScroll: true });
  }

  async function request(ticket) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 7000);
    try {
      // Independent of view controllers, SDK cleanup and any expired-session handler.
      const response = await fetch(endpoint, {
        method: "POST", credentials: "include", redirect: "error", cache: "no-store",
        headers: { Accept: "application/json", "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" },
        body: "{}", signal: controller.signal,
      });
      const confirmed = response.status === 401 ||
        (response.status === 200 && (await response.json())?.ok === true);
      if (confirmed && ticket === read()) {
        observed = "done-" + ticket.slice("pending-".length);
        mark(observed);
      }
    } catch {
      // Non-JSON, a lost response and a network failure all require explicit retry.
    } finally {
      clearTimeout(timer);
    }
  }

  function submit() {
    if (flight) return flight;
    observed = "pending-" + Date.now() + "-" + Math.random().toString(36).slice(2);
    mark(observed);
    flight = request(observed).finally(() => { flight = null; });
    return flight;
  }

  return { pending, submit, render, busy: () => Boolean(flight) };
};
