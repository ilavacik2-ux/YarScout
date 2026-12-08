/**
 * Клиент для работы с Backend API YarScout (/api/*).
 * Поддерживает Telegram WebApp initData и сессию по 6-значному коду из бота.
 */
(function (global) {
  // Clear credentials saved by the previous web client.
  try { global.localStorage.removeItem("yarscout_session_token"); } catch {}

  function getHeaders(extra) {
    const headers = Object.assign({ "Content-Type": "application/json" }, extra || {});
    const tg = global.Telegram && global.Telegram.WebApp;
    if (tg && tg.initData) {
      headers["X-Telegram-Init-Data"] = tg.initData;
    }
    return headers;
  }

  async function request(method, url, body) {
    const opts = {
      method,
      credentials: "same-origin",
      headers: getHeaders(),
    };
    if (body !== undefined) {
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.ok === false) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    return data;
  }

  global.YarScoutAPI = {
    getState() {
      return request("GET", "/api/state");
    },
    authWithCode(code) {
      return request("POST", "/api/auth/code", { code });
    },
    logout() {
      return request("POST", "/api/auth/logout");
    },
    createRadar(payload) {
      return request("POST", "/api/radars", payload);
    },
    toggleRadar(taskId) {
      return request("POST", `/api/radars/${taskId}/toggle`);
    },
    testRadar(taskId) {
      return request("POST", `/api/radars/${taskId}/test`);
    },
    deleteRadar(taskId) {
      return request("DELETE", `/api/radars/${taskId}`);
    },
    toggleAll(active) {
      return request("POST", "/api/radar/toggle", { active: Boolean(active) });
    },
    unblockSeller(sellerId) {
      return request("DELETE", `/api/blacklist/${encodeURIComponent(sellerId)}`);
    },
    clearBlacklist() {
      return request("DELETE", "/api/blacklist");
    },
    redeemPromo(code) {
      return request("POST", "/api/promo/redeem", { code });
    },
    toggleAutoRenew(enabled) {
      return request("POST", "/api/subscription/autorenew", { enabled: Boolean(enabled) });
    },
    purchasePlan(plan, months) {
      return request("POST", "/api/subscription/purchase", { plan, months: Number(months || 1) });
    },
    revokeDevice(deviceId) {
      return request("DELETE", `/api/devices/${encodeURIComponent(deviceId)}`);
    },
  };
})(window);
