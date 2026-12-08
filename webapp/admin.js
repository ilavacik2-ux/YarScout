const $ = (id) => document.getElementById(id);
let overviewData = null;
const auditLabels = {
  ADMIN_BALANCE: "Изменение баланса",
  ADMIN_CREATE_PROMO: "Создание промокода",
  ADMIN_DEL_PROMO: "Удаление промокода",
  ADMIN_DEL_RADAR: "Удаление радара",
  ADMIN_LOGIN_OK: "Вход в панель",
  ADMIN_LOGIN_FAIL: "Ошибка входа",
  ADMIN_LOCKOUT: "Ограничение входа",
  ADMIN_SET_PLAN: "Смена тарифа",
  ADMIN_USER_STATUS: "Изменение статуса",
  ADMIN_BROADCAST: "Рассылка в Telegram",
};

function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function tableRow(...values) {
  const row = document.createElement("tr");
  for (const value of values) row.insertCell().append(value);
  return row;
}

function fillTable(id, rows, columns, emptyMessage) {
  const body = $(id);
  body.replaceChildren(...rows);
  if (!rows.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = columns;
    cell.textContent = emptyMessage;
  }
}

function feedback(id, message, error = false) {
  $(id).textContent = message;
  $(id).dataset.error = String(error);
}

async function action(control, method, url, body) {
  control.disabled = true;
  feedback("adminStatus", "");
  try {
    await api(method, url, body);
    await loadOverview();
    return true;
  } catch (err) {
    feedback("adminStatus", err.message, true);
    if (err.status === 401) await loadOverview();
    return false;
  } finally {
    control.disabled = false;
  }
}

function button(label, type, callback) {
  const node = element("button", label, "btn btn-sm " + type);
  node.type = "button";
  node.addEventListener("click", () => callback(node));
  return node;
}

function fmtTime(ts) {
  if (!ts) return "—";
  return new Date(ts * 1000).toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

async function api(method, url, body) {
  const opts = {
    method,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
  };
  if (body !== undefined) opts.body = JSON.stringify(body);
  let res;
  try {
    res = await fetch(url, opts);
  } catch {
    throw new Error("Пропало соединение с сервером. Проверьте данные через «Обновить» перед повтором действия.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.ok === false) {
    const err = new Error(data.error || `HTTP ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return data;
}

async function loadOverview() {
  try {
    const overview = await api("GET", "/api/admin/overview");
    if (!overview.plans) overview.plans = (await api("GET", "/api/state")).plans;
    overviewData = overview;
    $("loginView").hidden = true;
    $("dashView").hidden = false;
    renderOverview();
  } catch (err) {
    if (err.status === 401 || err.status === 403 || !overviewData) {
      overviewData = null;
      $("loginView").hidden = false;
      $("dashView").hidden = true;
      for (const id of ["usersTbody", "radarsTbody", "promosTbody", "auditTbody"]) $(id).replaceChildren();
      if (err.status !== 401) $("loginErr").textContent = err.message;
    } else {
      feedback("adminStatus", "Не удалось обновить данные. " + err.message, true);
    }
  }
}

function userRow(user) {
  const path = "/api/admin/users/" + encodeURIComponent(user.user_id);
  const identity = element("div");
  identity.append(
    element("strong", user.username ? "@" + user.username : user.first_name || "Без username"),
    element("div", "ID " + user.user_id, "row-note tabular")
  );
  if (user.created_at) {
    const date = new Date(user.created_at * 1000).toLocaleString("ru-RU", {
      timeZone: "Europe/Moscow",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
    identity.append(element("div", "Регистрация · " + date + " МСК", "row-note tabular"));
  }

  const plans = element("select", "", "select-sm");
  plans.setAttribute("aria-label", "Тариф пользователя " + user.user_id);
  for (const [key, plan] of Object.entries(overviewData.plans)) plans.add(new Option(plan.label, key));
  plans.value = user.plan.name;
  plans.addEventListener("change", async () => {
    if (!(await action(plans, "POST", path + "/plan", { plan: plans.value }))) plans.value = user.plan.name;
  });

  const balance = element("div");
  const controls = element("span", "", "balance-actions");
  for (const amount of [500, -500]) {
    controls.append(
      button(amount > 0 ? "+500" : "−500", "btn-secondary", (btn) =>
        action(btn, "POST", path + "/balance", { amount })
      )
    );
  }
  balance.append(element("strong", Number(user.balance || 0).toLocaleString("ru-RU") + " ₽"), controls);

  const active = user.is_active !== false;
  const toggle = button(
    active ? "Заблокировать" : "Разблокировать",
    active ? "btn-danger" : "btn-secondary",
    (btn) => action(btn, "POST", path + "/toggle", { is_active: !active })
  );

  const tariff = element("div");
  tariff.append(plans);
  if (user.plan.status === "expired") tariff.append(element("div", "Пробный период завершён", "row-note"));

  return tableRow(
    identity,
    `${user.radars_active} / ${user.radars_total}`,
    tariff,
    balance,
    element("span", active ? "Активен" : "Заблокирован", active ? "pill ok" : "pill bad"),
    toggle
  );
}

function renderUsers() {
  if (!overviewData) return;
  const q = $("userSearch").value.trim().toLowerCase();
  const users = overviewData.users.filter(
    (u) => String(u.user_id).includes(q) || String(u.username || "").toLowerCase().includes(q)
  );
  fillTable("usersTbody", users.map(userRow), 6, q ? "Совпадений нет" : "Пользователей нет");
}

function renderOverview() {
  const { stats, radars, promos, plans, audit_logs } = overviewData;
  $("stUsers").textContent = stats.users_total;
  $("stRadars").textContent = `${stats.radars_active} / ${stats.radars_total}`;
  $("stAlerts").textContent = stats.alerts_total;
  $("stProxies").textContent = stats.proxies_count;
  renderUsers();

  fillTable(
    "radarsTbody",
    radars.map((r) => {
      const name = element("div");
      name.append(element("strong", r.name), element("div", r.url, "row-note url-note"));
      const active = r.is_active !== false;
      return tableRow(
        "#" + r.id,
        r.username ? "@" + r.username : "ID " + r.user_id,
        name,
        element("span", active ? "Активен" : "Пауза", active ? "pill ok" : "pill"),
        button("Удалить", "btn-danger", (btn) =>
          action(btn, "DELETE", "/api/admin/radars/" + encodeURIComponent(r.id))
        )
      );
    }),
    5,
    "Радаров нет"
  );

  const select = $("promoPlan");
  const selected = select.value;
  select.replaceChildren(
    ...Object.entries(plans)
      .filter(([key]) => key === "pro" || key === "team")
      .map(([key, plan]) => new Option(plan.label, key))
  );
  if ([...select.options].some((option) => option.value === selected)) select.value = selected;

  fillTable(
    "promosTbody",
    promos.map((promo) => {
      const reward =
        promo.type === "balance"
          ? `+${Number(promo.value).toLocaleString("ru-RU")} ₽`
          : "Тариф " + (plans[promo.value]?.label || promo.value);
      const exhausted = promo.used_count >= promo.max_uses;
      const uses = element("div", `${promo.used_count} / ${promo.max_uses}`, "tabular");
      if (exhausted) uses.append(element("div", "Лимит исчерпан", "row-note"));

      const actions = element("div", "", "promo-actions");
      actions.append(
        button("Копировать", "btn-secondary", async (btn) => {
          try {
            await navigator.clipboard.writeText(promo.code);
            btn.textContent = "Скопировано";
            setTimeout(() => {
              btn.textContent = "Копировать";
            }, 1500);
          } catch {
            feedback("promoStatus", `Код промокода: ${promo.code}`);
          }
        }),
        button("Удалить", "btn-danger", async (btn) => {
          if (!confirm(`Удалить промокод «${promo.code}»? Дальнейшие активации станут недоступны.`)) return;
          if (await action(btn, "DELETE", "/api/admin/promos/" + encodeURIComponent(promo.code))) {
            feedback("promoStatus", `Промокод «${promo.code}» удалён.`);
          }
        })
      );

      return tableRow(element("strong", promo.code), reward, uses, actions);
    }),
    4,
    "Промокодов пока нет"
  );

  fillTable(
    "auditTbody",
    audit_logs.map((entry) =>
      tableRow(
        fmtTime(entry.ts),
        element(
          "span",
          auditLabels[entry.event] || entry.event,
          /FAIL|LOCKOUT|DENIED/.test(entry.event) ? "pill bad" : "pill"
        ),
        String(entry.detail || "—"),
        String(entry.ip || "—")
      )
    ),
    4,
    "Событий пока нет"
  );
}

function syncRewardFields() {
  const isPlan = $("promoType").value === "plan";
  $("amountField").hidden = isPlan;
  $("promoAmount").disabled = isPlan;
  $("planField").hidden = !isPlan;
  $("promoPlan").disabled = !isPlan;
}

$("genPromoBtn").addEventListener("click", () => {
  const chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  let suffix = "";
  for (let i = 0; i < 6; i++) {
    suffix += chars[Math.floor(Math.random() * chars.length)];
  }
  const prefix = $("promoType").value === "plan" ? $("promoPlan").value.toUpperCase() : "YAR";
  $("promoCode").value = `${prefix}-${suffix}`;
});

$("promoType").addEventListener("change", syncRewardFields);
$("promoForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = $("promoSubmit");
  if (submit.disabled) return;
  const type = $("promoType").value;
  const code = $("promoCode").value.trim().toUpperCase();
  submit.disabled = true;
  feedback("promoStatus", "Сохраняем промокод…");
  try {
    await api("POST", "/api/admin/promos", {
      code,
      type,
      value: type === "plan" ? $("promoPlan").value : $("promoAmount").valueAsNumber,
      max_uses: $("promoMaxUses").valueAsNumber,
    });
    $("promoForm").reset();
    syncRewardFields();
    feedback("promoStatus", `Промокод «${code}» создан.`);
    await loadOverview();
  } catch (err) {
    feedback("promoStatus", err.message, true);
    if (err.status === 401) await loadOverview();
  } finally {
    submit.disabled = false;
  }
});

$("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("loginErr").textContent = "";
  try {
    await api("POST", "/api/admin/login", {
      credential: $("credInput").value,
      website: $("hpWebsite").value,
    });
    $("credInput").value = "";
    await loadOverview();
  } catch (err) {
    $("loginErr").textContent = err.message;
  }
});

$("logoutBtn").addEventListener("click", async () => {
  try {
    await api("POST", "/api/admin/logout");
    location.reload();
  } catch (err) {
    feedback("adminStatus", err.message, true);
  }
});

$("refreshBtn").addEventListener("click", loadOverview);
$("userSearch").addEventListener("input", renderUsers);

$("tplUpdateBtn").addEventListener("click", () => {
  $("broadcastText").value =
    "🚀 <b>Готовим ночное обновление:</b>\n" +
    "Сегодня ночью на серверах автоматически обновится пул RU-прокси и фильтры — никаких действий сейчас не требуется.\n\n" +
    "🔄 <b>Утром</b> рекомендуем проверить ваши радары в разделе «Мои радары».\n\n" +
    "⚡ Приятного и выгодного использования!";
  $("cardTitle").value = "ОБНОВЛЕНИЕ\nСЕРВЕРОВ";
  $("cardSubtitle").value = "НОВЫЕ RU-ПРОКСИ И ФИЛЬТРЫ";
  $("cardMetric").value = "24/7";
  $("cardAccent").value = "cyan";
});

$("tplSaleBtn").addEventListener("click", () => {
  $("broadcastText").value =
    "🔥 <b>Скидка 10% на тарифы Pro и Team весь месяц!</b>\n\n" +
    "Активируйте промокод <code>YAR10</code> прямо в разделе «🎟 Промокод» и забирайте выгодные лоты на Авито быстрее остальных.";
  $("cardTitle").value = "СКИДКА\nНА ПОДПИСКУ";
  $("cardSubtitle").value = "ТАРИФЫ PRO И TEAM";
  $("cardMetric").value = "-10%";
  $("cardAccent").value = "amber";
});

$("broadcastForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = $("broadcastSubmit");
  if (submit.disabled) return;
  const text = $("broadcastText").value.trim();
  if (!text) return;
  const payload = { text };
  const cardTitle = $("cardTitle").value.trim();
  const cardSubtitle = $("cardSubtitle").value.trim();
  const cardMetric = $("cardMetric").value.trim();
  const cardAccent = $("cardAccent").value;
  if (cardTitle || cardMetric) {
    if (cardTitle) payload.card_title = cardTitle;
    if (cardSubtitle) payload.card_subtitle = cardSubtitle;
    if (cardMetric) payload.card_metric = cardMetric;
    payload.card_caption = "YARSCOUT";
    payload.card_accent = cardAccent;
  }
  submit.disabled = true;
  feedback("broadcastStatus", "Отправляем уведомления в Telegram…");
  try {
    const res = await api("POST", "/api/admin/broadcast", payload);
    $("broadcastForm").reset();
    feedback("broadcastStatus", `Готово! Доставлено: ${res.sent}, ошибок: ${res.failed}.`);
    await loadOverview();
  } catch (err) {
    feedback("broadcastStatus", err.message, true);
    if (err.status === 401) await loadOverview();
  } finally {
    submit.disabled = false;
  }
});

function showSection() {
  const links = Array.from(document.querySelectorAll(".rail nav a"));
  const selected = links.find((link) => link.hash === location.hash) || links[0];
  $("sectionTitle").textContent = selected.textContent.trim();
  for (const link of links) {
    const current = link === selected;
    $(link.hash.slice(1)).hidden = !current;
    if (current) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

window.addEventListener("hashchange", showSection);
showSection();
loadOverview();
