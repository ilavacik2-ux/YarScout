const state = { data: null, mode: "builder", onlyPrivate: true };
const $ = (id) => document.getElementById(id);

function showToast(msg) {
  if ($("createModal").open) {
    $("createFeedback").textContent = msg;
    return;
  }
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.remove("show"), 3200);
}

function avitoUrl(raw, image = false) {
  if (
    typeof raw !== "string" ||
    raw.length > 2048 ||
    /[\s\\\u0000-\u001f]/.test(raw)
  )
    return "";
  try {
    const url = new URL(raw);
    const validHost = image
      ? ["avito.ru", "avito.st"].some(
          (host) => url.hostname === host || url.hostname.endsWith("." + host),
        )
      : ["avito.ru", "www.avito.ru", "m.avito.ru"].includes(url.hostname);
    if (
      validHost &&
      url.protocol === "https:" &&
      !url.username &&
      !url.password &&
      !url.port
    )
      return url.href;
  } catch {}
  return "";
}

function cloneTemplate(id) {
  return $(id).content.firstElementChild.cloneNode(true);
}

function emptyState(title, message) {
  const box = document.createElement("div");
  box.className = "empty-state";
  const heading = document.createElement("h3");
  heading.textContent = title;
  const detail = document.createElement("p");
  detail.textContent = message;
  box.append(heading, detail);
  return box;
}

function radarRow(radar) {
  const row = cloneTemplate("radarTemplate");
  const active = radar.is_active !== false;
  row.querySelector(".radar-name").textContent = radar.name;
  const status = row.querySelector(".radar-status");
  status.textContent = active ? "Активен" : "Пауза";
  status.classList.toggle("chip-live", active);
  row.querySelector(".radar-sellers").textContent = radar.filter_shops
    ? "Только частники"
    : "Все продавцы";
  const words = Array.isArray(radar.filter_words) ? radar.filter_words : [];
  row.querySelector(".radar-words").textContent = words.length
    ? "Минус-слова: " + words.join(", ")
    : "Без минус-слов";
  const health = row.querySelector(".radar-check-status");
  const statusText = {
    source_limited: "Avito временно ограничил запросы",
    source_error: "Не удалось получить выдачу Avito",
    telegram_error: "Telegram не принял уведомление · проверьте ленту",
    ok: "Поисковая выдача получена",
  };
  health.hidden = !active;
  health.dataset.error = String(Boolean(radar.scan_status && radar.scan_status !== "ok"));
  health.textContent = statusText[radar.scan_status] || "Ожидается первая проверка";
  if (radar.checked_at) health.textContent += " · " + formatTime(radar.checked_at);
  const link = row.querySelector(".radar-url");
  const url = avitoUrl(radar.url);
  link.textContent = url ? "Открыть поиск на Avito ↗" : radar.url;
  if (url) link.href = url;
  row
    .querySelector(".test-radar")
    .addEventListener("click", () => runTestScan(radar.id, radar.name));
  const toggle = row.querySelector(".toggle-radar");
  toggle.classList.toggle("on", active);
  toggle.setAttribute("aria-pressed", String(active));
  toggle.addEventListener("click", () => toggleRadar(radar.id));
  row
    .querySelector(".delete-radar")
    .addEventListener("click", () => deleteRadar(radar.id));
  return row;
}

function feedRow(item, subtitle) {
  const row = cloneTemplate("feedTemplate");
  row.querySelector(".feed-title").textContent = item.title;
  row.querySelector(".feed-sub").textContent = subtitle;
  row.querySelector(".feed-price").textContent = item.price_formatted;
  const url = avitoUrl(item.url);
  if (url) row.href = url;
  else row.querySelector(".feed-link-label").hidden = true;
  const photo = avitoUrl(item.photo_url, true);
  if (photo) {
    const img = document.createElement("img");
    img.className = "feed-thumb";
    img.alt = "";
    img.loading = "lazy";
    img.referrerPolicy = "no-referrer";
    img.src = photo;
    row.querySelector(".feed-thumb").replaceWith(img);
  }
  return row;
}

let planSignature;
function radarNoun(count) {
  const form = new Intl.PluralRules("ru").select(count);
  return {one: "радар", few: "радара"}[form] || "радаров";
}
function renderPlans(plans, current) {
  const term = $("planTerms").querySelector("input:checked");
  const months = Number(term.value);
  const discount = Number(term.dataset.discount);
  const signature = JSON.stringify([plans, current, months]);
  if (signature === planSignature) return;
  planSignature = signature;
  const money = value => value.toLocaleString("ru-RU", {maximumFractionDigits: 2}) + " ₽";
  const copy = {
    pro: {
      audience: "Для личных подборок и регулярных закупок.",
      scope: "Разделите модели по городу и бюджету. У каждой подборки будут свои фильтры.",
    },
    team: {
      audience: "Для закупок сразу в нескольких категориях и городах.",
      scope: "Отслеживайте ассортимент в разных регионах и выделяйте отдельный поиск для каждой категории.",
    },
  };
  $("trialOffer").hidden = Boolean(current);
  const cards = [];
  for (const [key, description] of Object.entries(copy)) {
    const plan = plans[key];
    if (!plan) continue;
    const card = cloneTemplate("rateSheet");
    const regularTotal = plan.price * months;
    const savings = regularTotal * discount / 100;
    const total = regularTotal - savings;
    const monthly = total / months;
    card.dataset.plan = key;
    card.querySelector("h2").textContent = plan.label;
    card.querySelector(".subscription-current").hidden = key !== current;
    card.querySelector(".subscription-audience").textContent = description.audience;
    card.querySelector(".subscription-price strong").textContent = money(total);
    card.querySelector(".subscription-price span").textContent = "за " + (months === 1 ? "месяц" : term.labels[0].textContent);
    if (savings > 0) {
      const saving = card.querySelector(".subscription-saving");
      saving.hidden = false;
      saving.textContent = "Экономия " + money(savings) + " (−" + discount + "%)";
    }
    card.querySelector("h3").textContent = plan.max_radars + " " + radarNoun(plan.max_radars);
    card.querySelector(".subscription-capacity p").textContent = description.scope;
    card.querySelector(".subscription-monthly").textContent = money(monthly);
    card.querySelector(".subscription-unit").textContent = "≈ " + money(monthly / plan.max_radars);
    cards.push(card);
  }
  $("plansGrid").replaceChildren(...cards);
  const {pro, team} = plans;
  $("tierComparison").hidden = !pro || !team;
  if (pro && team) {
    const extra = team.max_radars - pro.max_radars;
    const unitDiscount = Math.round(100 * (1 - (team.price / team.max_radars) / (pro.price / pro.max_radars)));
    $("comparisonText").textContent = "На " + extra + " " + radarNoun(extra) + " больше. При использовании всего лимита каждый радар обходится примерно на " + unitDiscount + "% дешевле.";
  }
}
$("planTerms").addEventListener("change", () => {
  const data = state.data;
  if (data) renderPlans(data.plans || {}, data.user?.is_linked ? data.plan?.name : null);
});

function formatTime(ts) {
  if (!ts) return "";
  return new Date(ts * 1000).toLocaleTimeString("ru-RU", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function buildAvitoUrl({ query, city, pmin, pmax }) {
  const slug = city || "rossiya";
  const params = new URLSearchParams();
  if (query) params.set("q", query);
  if (pmin) params.set("pmin", String(pmin));
  if (pmax) params.set("pmax", String(pmax));
  params.set("s", "104");
  return `https://www.avito.ru/${slug}?${params.toString()}`;
}

let stateRequest = 0;
async function loadState() {
  const currentRequest = ++stateRequest;
  try {
    const data = await YarScoutAPI.getState();
    if (currentRequest !== stateRequest) return;
    if (state.data?.user?.user_id !== data.user?.user_id) {
      $("testPreviewSection").style.display = "none";
      $("testPreviewList").replaceChildren();
      $("promoResult").textContent = "";
    }
    state.data = data;
    renderAll();
  } catch (err) {
    if (currentRequest === stateRequest)
      showToast("Ошибка загрузки: " + err.message);
  }
}

function renderAll() {
  const d = state.data;
  if (!d) return;

  const user = d.user || {};
  const plan = d.plan || d.plans?.free || {};
  const radars = d.radars || [];
  const alerts = d.alerts || [];
  const blocked = d.blocked_sellers || [];

  const username = d.bot_username || "yarscout_bot";
  document.querySelectorAll("[data-bot-link]").forEach(link => {
    link.hidden = !/^[a-zA-Z0-9_]{1,32}$/.test(username);
    if (!link.hidden) link.href = "https://t.me/" + username + (link.dataset.start ? "?start=" + encodeURIComponent(link.dataset.start) : "");
    else link.removeAttribute("href");
  });
  $("feedCount").textContent = alerts.length;

  const hasActive = d.active_count > 0;
  $("radarEngineDot").classList.toggle("online", hasActive);
  $("radarEngineText").textContent = hasActive
    ? `Мониторинг активен · в работе ${d.active_count}`
    : radars.length
      ? "Мониторинг на паузе"
      : "Нет активных поисков";
  $("masterSwitch").classList.toggle("on", hasActive);

  if (plan.status === "expired") $("radarEngineText").textContent = "Пробный доступ завершён · радары сохранены";
  $("masterSwitch").disabled = !radars.length || plan.status === "expired";
  $("masterSwitch").setAttribute("aria-pressed", String(hasActive));
  const interval = d.poll_interval ? `${d.poll_interval} с` : "—";
  $("statActive").textContent = user.is_linked
    ? `${d.active_count} / ${plan.max_radars}`
    : "—";
  $("statAlerts").textContent = user.is_linked ? String(alerts.length) : "—";
  $("statInterval").textContent = interval;
  $("statAvailable").textContent = user.is_linked
    ? String(Math.max(0, plan.max_radars - radars.length))
    : "—";

  const radarList = $("radarList");
  radarList.replaceChildren(...radars.map(radarRow));
  if (!radars.length) {
    radarList.append(
      emptyState(
        "Радаров пока нет",
        "Создайте радар или выберите шаблон поиска.",
      ),
    );
  }

  const feedList = $("feedList");
  feedList.replaceChildren(
    ...alerts.map((a) =>
      feedRow(
        a,
        [a.task_name || "Радар", a.location || "Россия", formatTime(a.ts)]
          .filter(Boolean)
          .join(" · "),
      ),
    ),
  );
  if (!alerts.length) {
    const empty = emptyState("Находок пока нет", "Здесь появятся объявления, которые совпадут с вашими фильтрами.");
    const link = document.createElement("a");
    link.className = "btn btn-primary";
    link.href = "#radars";
    link.textContent = "Мои радары →";
    empty.append(link);
    feedList.append(empty);
  }

  const name = user.is_linked && (user.first_name || user.username);
  const date = value => new Date(value * 1000).toLocaleString("ru-RU", {dateStyle:"medium", timeStyle:"short"});
  const status = plan.status === "trial" && plan.trial_ends_at ? "Пробный доступ до " + date(plan.trial_ends_at)
    : plan.status === "expired" ? "Пробный доступ завершён" : "Тариф " + plan.label;
  const registration = user.created_at ? "Регистрация " + date(user.created_at) + " · " : "";
  $("accessStatus").textContent = registration + status;
  $("registrationMeta").textContent = user.created_at ? date(user.created_at) : "";
  $("registrationRow").hidden = !user.is_linked || !user.created_at;
  $("profileSubscription").textContent = user.is_linked ? status : "Войдите в аккаунт";
  $("profileHandle").textContent = user.is_linked && user.username ? "@" + user.username : "Telegram";
  $("profileInitial").textContent = name ? Array.from(name)[0].toUpperCase() : "Y";
  $("monitoringSummary").textContent = !user.is_linked ? "Войдите, чтобы увидеть свои радары."
    : plan.status === "expired" ? "Пробный доступ завершён" : d.active_count ? "Мониторинг включён" : "Нет активных поисков";
  $("radarQuota").hidden = !user.is_linked || !plan.max_radars;
  $("quotaText").textContent = radars.length + " из " + plan.max_radars;
  $("quotaMeter").max = plan.max_radars || 1;
  $("quotaMeter").value = radars.length;
  $("accessGuest").hidden = !!user.is_linked;
  $("accessMember").hidden = !user.is_linked;
  $("headerAccess").textContent = user.is_linked ? "Мой аккаунт" : "Войти";
  $("headerAccess").href = user.is_linked ? "#profile" : "#registration";
  $("profileSignIn").hidden = !!user.is_linked;
  $("authBox").hidden = !!user.is_linked;
  $("logoutBtn").hidden =
    !user.is_linked || !!window.Telegram?.WebApp?.initData;
  $("promoHelp").textContent = user.is_linked
    ? "Промокод пополняет баланс или меняет тариф этого аккаунта."
    : "Сначала войдите по коду из бота, затем введите промокод.";
  if (user.is_linked) {
    $("profileUsername").textContent = name || `Пользователь #${user.user_id}`;
    $("profileUserIdText").textContent =
      `Telegram ID: ${user.user_id} · Синхронизировано с ботом`;
    $("profileLinkChip").textContent = "Подключено";
    $("profileLinkChip").className = "chip chip-live";
  } else {
    $("profileUsername").textContent = "Гость";
    $("profileUserIdText").textContent =
      "Подключите Telegram, чтобы сохранить радары и получать находки.";
    $("profileLinkChip").textContent = "Не подключено";
    $("profileLinkChip").className = "chip";
  }

  const rubles = (amount) => amount.toLocaleString("ru-RU") + " ₽";
  const hasBalance = user.is_linked && Number.isFinite(user.balance);
  const canEstimate = hasBalance && plan.status !== "expired" && plan.status !== "trial" && Number.isFinite(plan.price);
  const remainder = canEstimate ? user.balance - plan.price : 0;
  $("cardBalance").textContent = hasBalance ? rubles(user.balance) : "—";
  $("cardForecastLabel").textContent = remainder < 0
    ? "Не хватает на месяц" : "Остаток после оплаты";
  $("cardForecast").textContent = canEstimate ? rubles(Math.abs(remainder)) : "—";
  $("cardMonthlyFee").textContent = canEstimate
    ? `${plan.label} · ${rubles(plan.price)} в месяц` : (plan.status === "trial" || plan.status === "expired") ? status : "Стоимость тарифа —";
  $("cardPlan").textContent = user.is_linked ? plan.label : "—";
  $("cardBackLimit").textContent = user.is_linked
    ? String(plan.max_radars)
    : "—";
  $("cardBackSpeed").textContent = interval;
  const pluralDays = (n) => {
    const m10 = n % 10;
    const m100 = n % 100;
    if (m10 === 1 && m100 !== 11) return "день";
    if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return "дня";
    return "дней";
  };
  const subState = !user.is_linked ? "trial" : (plan.status || "trial");
  $("subStatusPill").dataset.state = subState;
  $("subDaysBig").dataset.state = subState;
  $("subStatusText").textContent = !user.is_linked
    ? "Гостевой режим"
    : subState === "paid" ? "Активна" : subState === "expired" ? "Истекла" : "Пробный период";
  $("subTierName").textContent = user.is_linked ? (plan.label || "Старт") : "YarScout";
  if (!user.is_linked) {
    $("subDaysBig").textContent = "—";
    $("subDaysUnit").textContent = "дней";
    $("subUntil").textContent = "Войдите через Telegram, чтобы увидеть срок";
    $("subRenewBtn").textContent = "Войти через Telegram";
  } else {
    const days = typeof plan.days_left === "number" ? plan.days_left : null;
    $("subDaysBig").textContent = days !== null ? String(days) : "∞";
    $("subDaysUnit").textContent = days !== null ? pluralDays(days) : "бессрочно";
    const expTs = plan.expires_at || plan.plan_expires_at || plan.trial_ends_at;
    $("subUntil").textContent = expTs
      ? "до " + new Date(expTs * 1000).toLocaleDateString("ru-RU", { day: "numeric", month: "long" })
      : subState === "expired" ? "Продлите доступ, чтобы продолжить мониторинг" : "Активная подписка";
    $("subRenewBtn").textContent = subState === "paid" ? "Продлить (+1 мес.)" : "Продлить подписку";
  }
  const devices = Array.isArray(d.devices) ? d.devices : [];
  const maxDevices = d.max_devices || 5;
  const devCount = typeof d.devices_count === "number" ? d.devices_count : devices.length;
  $("subDevicesSummary").textContent = `Подключено ${devCount} из ${maxDevices}`;
  $("subDevicesSummary").dataset.warn = devCount >= maxDevices ? "true" : "false";
  $("subDevicesToggle").hidden = !devices.length;
  $("subDevicesList").replaceChildren(
    ...devices.map((dev) => {
      const row = document.createElement("div");
      row.className = "device-row";
      const info = document.createElement("div");
      const title = document.createElement("strong");
      title.textContent = dev.device_name || "Устройство";
      const meta = document.createElement("small");
      const seen = dev.created_at ? new Date(dev.created_at * 1000).toLocaleDateString("ru-RU") : "";
      meta.textContent = [dev.ip, seen].filter(Boolean).join(" · ") || "Активная сессия";
      info.append(title, meta);
      const revoke = document.createElement("button");
      revoke.type = "button";
      revoke.className = "chip";
      revoke.textContent = "Отключить";
      revoke.addEventListener("click", async () => {
        revoke.disabled = true;
        try {
          await api.revokeDevice(dev.device_id);
          showToast("Устройство отключено");
          await loadState();
        } catch (err) {
          showToast(err.message || "Не удалось отключить устройство");
          revoke.disabled = false;
        }
      });
      row.append(info, revoke);
      return row;
    }),
  );
  const autoRenew = Boolean(user.is_linked && plan.auto_renew);
  const autoBtn = $("autoRenewSwitch");
  autoBtn.setAttribute("aria-checked", autoRenew ? "true" : "false");
  autoBtn.textContent = autoRenew ? "Вкл" : "Выкл";
  autoBtn.className = autoRenew ? "chip chip-live" : "chip";
  autoBtn.disabled = !user.is_linked;
  const blWrap = $("blacklistChips");
  $("clearBlacklistBtn").style.display = blocked.length
    ? "inline-flex"
    : "none";
  blWrap.replaceChildren(
    ...blocked.map((id) => {
      const chip = document.createElement("span");
      chip.className = "bl-chip tabular";
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = "×";
      button.setAttribute(
        "aria-label",
        `Удалить продавца ${id} из чёрного списка`,
      );
      button.addEventListener("click", () => unblockSeller(id));
      chip.append(`ID ${id}`, button);
      return chip;
    }),
  );
  if (!blocked.length) blWrap.textContent = "Список пуст";

  renderPlans(d.plans || {}, user.is_linked ? plan.name : null);
  $("planNote").textContent = "Интервал проверки — " + interval;
}

async function toggleRadar(id) {
  try {
    await YarScoutAPI.toggleRadar(id);
    await loadState();
  } catch (e) {
    showToast(e.message);
  }
}

async function deleteRadar(id) {
  try {
    await YarScoutAPI.deleteRadar(id);
    showToast("Радар удалён");
    await loadState();
  } catch (e) {
    showToast(e.message);
  }
}

async function runTestScan(id, name) {
  const sec = $("testPreviewSection");
  const list = $("testPreviewList");
  sec.style.display = "block";
  $("testPreviewTitle").textContent = `Проверка: ${name}`;
  $("testPreviewSub").textContent = "Запрашиваем выдачу Avito...";
  list.textContent = "Загрузка…";
  const owner = state.data?.user?.user_id;
  sec.scrollIntoView({ behavior: "smooth", block: "nearest" });

  try {
    const res = await YarScoutAPI.testRadar(id);
    if (owner !== state.data?.user?.user_id) return;
    $("testPreviewSub").textContent =
      `На странице: ${res.total_found} · прошло фильтры: ${res.matched_count}`;
    list.replaceChildren(
      ...res.items.map((item) =>
        feedRow(
          item,
          [item.location, item.is_shop ? "Магазин" : "Частное лицо"]
            .filter(Boolean)
            .join(" · "),
        ),
      ),
    );
    if (!res.items.length)
      list.append(
        emptyState(
          "Объявлений не найдено",
          "По этому запросу нет подходящих объявлений.",
        ),
      );
  } catch (e) {
    if (owner !== state.data?.user?.user_id) return;
    $("testPreviewSub").textContent = "Ошибка проверки";
    list.textContent = e.message;
  }
}

async function unblockSeller(id) {
  try {
    await YarScoutAPI.unblockSeller(id);
    await loadState();
  } catch (e) {
    showToast(e.message);
  }
}

function openCreateModal() {
  if (state.data?.plan?.status === "expired") {
    location.hash = "plans";
    showToast("Пробный доступ завершён");
    return false;
  }
  $("createFeedback").replaceChildren();
  $("createModal").showModal();
  return true;
}
function setBuilderMode(mode) {
  state.mode = mode;
  $("tabBuilder").classList.toggle("active", mode === "builder");
  $("tabLink").classList.toggle("active", mode === "link");
  $("builderFields")
    .querySelectorAll("input,select")
    .forEach((field) => (field.disabled = mode !== "builder"));
  $("linkFields")
    .querySelectorAll("input")
    .forEach((field) => (field.disabled = mode !== "link"));
  $("builderFields").style.display = mode === "builder" ? "grid" : "none";
  $("linkFields").style.display = mode === "link" ? "grid" : "none";
}

function resetRadarForm() {
  $("createRadarForm").reset();
  $("createModal").querySelector(".radar-options").open = false;
  state.onlyPrivate = true;
  $("onlyPrivateSwitch").classList.add("on");
  $("onlyPrivateSwitch").setAttribute("aria-pressed", "true");
  document.querySelectorAll(".tag-chip.active").forEach((tag) => tag.classList.remove("active"));
  setBuilderMode("builder");
}

$("quickRadarForm").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("quickRadarQuery");
  const query = input.value.trim();
  if (!query) {
    input.value = "";
    input.reportValidity();
    return;
  }
  if (!openCreateModal()) return;
  if ($("inputQuery").value.trim() !== query) resetRadarForm();
  else setBuilderMode("builder");
  $("inputQuery").value = query;
  $("inputCity").focus();
});
$("openLinkRadarBtn").addEventListener("click", () => {
  if (!openCreateModal()) return;
  setBuilderMode("link");
  $("inputRawUrl").focus();
});
$("closeModalBtn").addEventListener("click", () => $("createModal").close());
$("closeTestPreviewBtn").addEventListener(
  "click",
  () => ($("testPreviewSection").style.display = "none"),
);
$("refreshStateBtn").addEventListener("click", loadState);
$("tabBuilder").addEventListener("click", () => setBuilderMode("builder"));
$("tabLink").addEventListener("click", () => setBuilderMode("link"));

$("onlyPrivateSwitch").addEventListener("click", (e) => {
  state.onlyPrivate = !state.onlyPrivate;
  e.currentTarget.classList.toggle("on", state.onlyPrivate);
  e.currentTarget.setAttribute("aria-pressed", String(state.onlyPrivate));
});

$("stopTags").addEventListener("click", (e) => {
  const btn = e.target.closest(".tag-chip");
  if (!btn) return;
  const word = btn.dataset.word;
  const input = $("inputStopWords");
  const current = input.value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  if (current.includes(word)) {
    input.value = current.filter((w) => w !== word).join(", ");
    btn.classList.remove("active");
  } else {
    current.push(word);
    input.value = current.join(", ");
    btn.classList.add("active");
  }
});

$("createRadarForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  let name = "";
  let url = "";
  if (state.mode === "builder") {
    const query = $("inputQuery").value.trim();
    const city = $("inputCity").value;
    const pmin = $("inputPmin").value.trim();
    const pmax = $("inputPmax").value.trim();
    if (pmin && pmax && Number(pmin) > Number(pmax)) {
      showToast("Минимальная цена выше максимальной");
      return;
    }
    if (!query) {
      showToast("Введите, что нужно искать");
      return;
    }
    name = $("inputName").value.trim() || query;
    url = buildAvitoUrl({ query, city, pmin, pmax });
  } else {
    url = $("inputRawUrl").value.trim();
    name = $("inputLinkName").value.trim() || "Поиск по ссылке";
    if (!avitoUrl(url)) {
      showToast("Вставьте корректную ссылку Avito");
      return;
    }
  }
  if (!state.data?.user?.is_linked) {
    const link = document.createElement("a");
    link.className = "text-link";
    link.href = "#registration";
    link.textContent = "Подключить Telegram";
    link.addEventListener("click", () => $("createModal").close());
    $("createFeedback").replaceChildren(
      "Для запуска радара войдите через Telegram. ",
      link,
    );
    return;
  }
  const words = $("inputStopWords")
    .value.split(",")
    .map((w) => w.trim())
    .filter(Boolean);
  const button = $("submitRadarBtn");
  if (button.disabled) return;
  button.disabled = true;
  try {
    await YarScoutAPI.createRadar({
      name,
      url,
      filter_shops: state.onlyPrivate,
      filter_words: words,
      filter_mode: "exclude",
      ignore_vas: true,
    });
    $("createModal").close();
    $("quickRadarForm").reset();
    resetRadarForm();
    showToast("Радар сохранён. Результат первой проверки появится в списке.");
    await loadState();
  } catch (err) {
    $("createFeedback").textContent = err.message;
  } finally {
    button.disabled = false;
  }
});

document.querySelectorAll(".preset-pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (!openCreateModal()) return;
    resetRadarForm();
    $("inputQuery").value = btn.dataset.query;
    $("inputQuery").focus();
    $("inputName").value = btn.dataset.name;
    $("inputPmax").value = btn.dataset.pmax;
    $("inputStopWords").value = "копия, разбит, аренда, запчасти";
    const words = $("inputStopWords").value.split(", ");
    document
      .querySelectorAll(".tag-chip")
      .forEach((tag) =>
        tag.classList.toggle("active", words.includes(tag.dataset.word)),
      );
  });
});

$("masterSwitch").addEventListener("click", async () => {
  if (!state.data) return;
  const target = state.data.active_count === 0;
  try {
    await YarScoutAPI.toggleAll(target);
    await loadState();
  } catch (e) {
    showToast(e.message);
  }
});

$("authBox").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button");
  if (button.disabled) return;
  const input = $("authCodeInput");
  const feedback = $("authFeedback");
  button.disabled = true;
  feedback.textContent = "Проверяем код…";
  try {
    await YarScoutAPI.authWithCode(input.value.trim());
    input.value = "";
    feedback.textContent = "";
    await loadState();
    if (state.data?.user?.is_linked) location.hash = "radars";
  } catch (err) {
    feedback.textContent = err.message;
    input.select();
  } finally {
    button.disabled = false;
  }
});

$("logoutBtn").addEventListener("click", async () => {
  try {
    await YarScoutAPI.logout();
    window.location.reload();
  } catch (err) {
    showToast(err.message);
  }
});

function enableBalanceCard(card) {
  let angle = 0;
  let drag = null;
  let ignoreClick = false;
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

  function settle(nextAngle) {
    angle = nextAngle;
    const back = Math.abs(angle / 180) % 2 === 1;
    card.style.setProperty("--wallet-angle", angle + "deg");
    card.style.removeProperty("--wallet-tilt");
    card.classList.remove("dragging");
    card.setAttribute("aria-pressed", String(back));
    card.setAttribute("aria-describedby", (back ? "walletBack" : "walletFront") + " walletHint");
    $("walletFront").setAttribute("aria-hidden", String(back));
    $("walletBack").setAttribute("aria-hidden", String(!back));
  }

  card.addEventListener("click", event => {
    if (!ignoreClick || event.detail === 0) settle(angle + 180);
    ignoreClick = false;
  });
  card.addEventListener("keydown", event => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    settle(angle + (event.key === "ArrowRight" ? 180 : -180));
  });
  card.addEventListener("pointerdown", event => {
    if (!event.isPrimary || event.button !== 0) return;
    ignoreClick = false;
    drag = {id: event.pointerId, x: event.clientX, y: event.clientY, width: card.clientWidth};
    card.setPointerCapture(event.pointerId);
  });
  card.addEventListener("pointermove", event => {
    if (!drag || drag.id !== event.pointerId) return;
    const dx = event.clientX - drag.x;
    if (Math.abs(dx) < 6 && !ignoreClick) return;
    ignoreClick = true;
    if (!reducedMotion.matches) {
      card.classList.add("dragging");
      const turn = Math.max(-180, Math.min(180, dx / drag.width * 230));
      const tilt = Math.max(-9, Math.min(9, (drag.y - event.clientY) / 4));
      card.style.setProperty("--wallet-angle", angle + turn + "deg");
      card.style.setProperty("--wallet-tilt", tilt + "deg");
    }
  });
  function finishDrag(event) {
    if (!drag || drag.id !== event.pointerId) return;
    const dx = event.clientX - drag.x;
    const turned = event.type === "pointerup" && Math.abs(dx) >= drag.width * 0.18;
    drag = null;
    if (turned) ignoreClick = true;
    settle(turned ? angle + Math.sign(dx) * 180 : angle);
  }
  card.addEventListener("pointerup", finishDrag);
  card.addEventListener("pointercancel", finishDrag);
  card.addEventListener("lostpointercapture", finishDrag);
}
enableBalanceCard($("balanceCard"));

$("redeemPromoForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const result = $("promoResult");
  const button = $("redeemPromoBtn");
  if (button.disabled) return;
  if (!state.data?.user?.is_linked) {
    result.dataset.error = "true";
    result.textContent = "Войдите по шестизначному коду из бота.";
    location.hash = "registration";
    requestAnimationFrame(() => $("authCodeInput").focus());
    return;
  }
  button.disabled = true;
  result.textContent = "Проверяем промокод…";
  result.dataset.error = "false";
  try {
    const res = await YarScoutAPI.redeemPromo(
      $("promoCodeInput").value.trim().toUpperCase(),
    );
    $("promoCodeInput").value = "";
    result.textContent = res.message || "Промокод активирован.";
    await loadState();
  } catch (err) {
    result.dataset.error = "true";
    result.textContent = err.message;
  } finally {
    button.disabled = false;
  }
});

$("clearBlacklistBtn").addEventListener("click", async () => {
  try {
    await YarScoutAPI.clearBlacklist();
    showToast("Чёрный список очищен");
    await loadState();
  } catch (e) {
    showToast(e.message);
  }
});

function showView() {
  const section = document.getElementById(location.hash.slice(1));
  const view = section?.closest(".view") || $("radars");
  document
    .querySelectorAll(".view")
    .forEach((page) => (page.hidden = page !== view));
  document.querySelectorAll("nav a").forEach((link) => {
    if (link.dataset.page === view.id)
      link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  document.title =
    (view.id === "radars" ? "Мониторинг Avito" : view.querySelector("h1").textContent.replace(/\.$/, "")) + " — YarScout";
  window.scrollTo(0, 0);
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("themeSwitch").textContent = theme === "light" ? "☾" : "☀";
  $("themeSwitch").setAttribute("aria-label", theme === "light" ? "Включить тёмную тему" : "Включить светлую тему");
  document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#f6f4ef" : "#1c1c19";
}
let storedTheme;
try { storedTheme = localStorage.getItem("yarscout-theme"); } catch {}
const previewTheme = new URLSearchParams(location.search).get("theme");
applyTheme(previewTheme === "dark" || previewTheme === "light" ? previewTheme : storedTheme === "light" ? "light" : "dark");
$("themeSwitch").addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  applyTheme(theme);
  try { localStorage.setItem("yarscout-theme", theme); } catch {}
});
$("subDevicesToggle").addEventListener("click", () => {
  const list = $("subDevicesList");
  list.hidden = !list.hidden;
  $("subDevicesToggle").textContent = list.hidden ? "Показать" : "Скрыть";
});
$("autoRenewSwitch").addEventListener("click", async () => {
  if (!state?.user?.is_linked) return;
  const next = $("autoRenewSwitch").getAttribute("aria-checked") !== "true";
  $("autoRenewSwitch").disabled = true;
  try {
    await api.toggleAutoRenew(next);
    showToast(next ? "Автопродление включено" : "Автопродление выключено");
    await loadState();
  } catch (err) {
    showToast(err.message || "Не удалось обновить автопродление");
    $("autoRenewSwitch").disabled = false;
  }
});
$("subRenewBtn").addEventListener("click", async () => {
  if (!state?.user?.is_linked) {
    location.hash = "#registration";
    return;
  }
  const plan = state.plan || {};
  if (plan.name && plan.name !== "free" && Number(state.user.balance || 0) >= Number(plan.price || 0)) {
    $("subRenewBtn").disabled = true;
    try {
      await api.purchasePlan(plan.name, 1);
      showToast("Подписка продлена на 1 месяц");
      await loadState();
    } catch (err) {
      showToast(err.message || "Не удалось продлить подписку");
    } finally {
      $("subRenewBtn").disabled = false;
    }
  } else {
    location.hash = "#plans";
  }
});
document.addEventListener("click", event => {
  const link = event.target.closest("a[data-bot-link][href]");
  const app = window.Telegram?.WebApp;
  if (link && app?.initData && typeof app.openTelegramLink === "function") {
    event.preventDefault();
    app.openTelegramLink(link.href);
  }
});

setBuilderMode("builder");
showView();
window.addEventListener("hashchange", showView);
function startWorkspace() {
  window.Telegram?.WebApp?.ready();
  window.Telegram?.WebApp?.expand();
  loadState();
  setInterval(loadState, 15000);
}

function launchedInTelegram() {
  if (
    /(?:^#|&)tgWebAppData=/.test(location.hash) ||
    window.TelegramWebviewProxy ||
    window.external?.notify
  )
    return true;
  try {
    return Boolean(
      JSON.parse(sessionStorage.getItem("__telegram__initParams") || "{}")
        .tgWebAppData,
    );
  } catch {
    return false;
  }
}

if (launchedInTelegram() && !window.Telegram?.WebApp) {
  const script = document.createElement("script");
  script.src = "https://telegram.org/js/telegram-web-app.js";
  script.onload = startWorkspace;
  script.onerror = () => {
    startWorkspace();
    showToast("Не удалось загрузить Telegram. Войдите по коду из бота.");
  };
  document.head.append(script);
} else {
  startWorkspace();
}
