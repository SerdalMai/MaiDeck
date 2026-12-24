"use strict";

const $ = (selector) => document.querySelector(selector);
const connection = $("#connection");
const connect = $("#connect");
const controls = $("#controls");
const profileButtons = [...controls.querySelectorAll("[data-profile]")];
const broadcastSections = [".studio", ".media", ".tools", ".telemetry", ".games", ".shortcuts"].map($);
const gamingSections = [".games", ".tools", ".telemetry", ".media", ".shortcuts", ".studio"].map($);
const desktopPanel = $("#desktop-panel");
const backupPanel = $("#layout-backup-panel");
const desktopRows = $("#desktop-rows");
const desktopNotice = $("#desktop-notice");
const slotView = $("#slots");
const shortcutClosePanel = $("#shortcut-close-panel");
const edit = $("#edit");
const editor = $("#assign");
const homeGuide = $("#home-guide");
const pin = $("#pair-pin");
const pinError = $("#pair-error");
const search = $("#app-search");
const appList = $("#app-list");
const errorText = $("#assignment-error");
const toast = $("#toast");
const iconLabels = { music: ["♪", "Müzik"], files: ["▰", "Klasör"], settings: ["⚙︎", "Ayarlar"],
  tasks: ["▥", "Görev"], notes: ["▤", "Not"], browser: ["◎", "Tarayıcı"], app: ["▦", "Uygulama"],
  game: ["🎮", "Oyun"], chat: ["□", "Sohbet"], film: ["▶", "Video"], star: ["★", "Yıldız"],
  headphones: ["🎧", "Kulaklık"], bolt: ["ϟ", "Şimşek"], heart: ["♥", "Kalp"],
  spotify: ["≋", "Spotify"], obs: ["◉", "OBS Studio"] };
const studioStatus = $("#studio-status");
const studioScene = $("#studio-scene");
const obsNotice = $("#obs-notice");
const obsButtons = Array.from(document.querySelectorAll("[data-obs]"));
const performanceControls = $("#performance-controls");
const performanceButtons = [...performanceControls.querySelectorAll("button")];
const gamePicker = $("#game-picker");
const gameSearch = $("#game-search");
let code = new URLSearchParams(location.hash.slice(1)).get("pair");
let deck;
let editing = false;
let selectedSlot;
let saving = false;
let toastTimer;
let drag;
let ignoreClickUntil = 0;
let obsState;
let obsPending = false;
let obsPolling = false;
let obsTicket = 0;
let games = [];
let connectionMode = "waiting";
let checking = false;
let connectionTimer;
let retryDelay = 2000;
let lastUpdateCheck = 0;
let metricsTimer;
let metricsPending = false;
let desktopMode;
let desktopPending = false;
let shortcutActivity = {};
let activityVersion = 0;
let performancePending = false;
let performanceRevision = 0;
let heartRevision = 0;
let heartPending = false;
const heartAction = $("#heart-action");
const heartDevice = $("#heart-device");
const trackArt = $("#track-art");
const pulsoidFrame = $("#pulsoid-widget");
const pulsePanel = $("#pulsoid-panel");
const pulseSize = $("#pulse-size");
const themePicker = $("#theme-picker");
const themeChoices = [...themePicker.querySelectorAll("[data-theme-choice]")];
const themeBackground = $("#theme-background");
const themeButtons = $("#theme-buttons");
const themePhotoInput = $("#theme-photo");
const removeThemePhoto = $("#remove-theme-photo");
const themePhotoStatus = $("#theme-photo-status");
const themePhotoKey = "maideck-theme-photo";

function showThemePhoto(data) {
  const root = document.documentElement;
  const valid = /^data:image\/jpeg;base64,[a-z0-9+/=]+$/i.test(data || "");
  root.toggleAttribute("data-theme-photo", valid);
  if (valid) root.style.setProperty("--theme-photo", `url("${data}")`);
  else root.style.removeProperty("--theme-photo");
  removeThemePhoto.hidden = !valid;
}

function showThemePhotoStatus(message) {
  themePhotoStatus.textContent = message;
  themePhotoStatus.hidden = false;
}

async function chooseThemePhoto() {
  const photo = themePhotoInput.files?.[0];
  themePhotoInput.value = "";
  if (!photo || themePhotoInput.disabled) return;
  themePhotoInput.disabled = removeThemePhoto.disabled = true;
  let url;
  try {
    if (photo.size > 25 * 1024 * 1024 || photo.type === "image/svg+xml") throw new Error();
    url = URL.createObjectURL(photo);
    const image = new Image();
    image.src = url;
    await image.decode();
    const scale = Math.min(1, 1600 / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    const context = canvas.getContext("2d", { alpha: false });
    context.fillStyle = themeBackground.value;
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const data = canvas.toDataURL("image/jpeg", 0.76);
    if (!data.startsWith("data:image/jpeg;base64,")) throw new Error();
    try {
      localStorage.setItem(themePhotoKey, data);
    } catch {
      showThemePhotoStatus("Fotoğraf cihazda kaydedilemedi. Daha küçük bir fotoğraf deneyebilirsin.");
      return;
    }
    showThemePhoto(data);
    showThemePhotoStatus("Fotoğraf kaydedildi.");
  } catch {
    showThemePhotoStatus("Fotoğraf açılamadı. 25 MB’den küçük bir JPEG, PNG veya WebP seç.");
  } finally {
    if (url) URL.revokeObjectURL(url);
    themePhotoInput.disabled = removeThemePhoto.disabled = false;
  }
}

themePhotoInput.addEventListener("change", chooseThemePhoto);
removeThemePhoto.addEventListener("click", () => {
  try {
    localStorage.removeItem(themePhotoKey);
    showThemePhoto(null);
    showThemePhotoStatus("Fotoğraf kaldırıldı.");
  } catch {
    showThemePhotoStatus("Fotoğraf cihazdan kaldırılamadı.");
  }
});

function contrastColor(hex) {
  const rgb = hex.slice(1).match(/../g).map(component => {
    const srgb = parseInt(component, 16) / 255;
    return srgb <= 0.04045 ? srgb / 12.92 : ((srgb + 0.055) / 1.055) ** 2.4;
  });
  const luminance = rgb[0] * 0.2126 + rgb[1] * 0.7152 + rgb[2] * 0.0722;
  return luminance > 0.179 ? "#000000" : "#ffffff";
}

function applyCustomColors() {
  const colors = document.documentElement.style;
  colors.setProperty("--custom-background", themeBackground.value);
  colors.setProperty("--custom-text", contrastColor(themeBackground.value));
  colors.setProperty("--custom-buttons", themeButtons.value);
  colors.setProperty("--custom-button-text", contrastColor(themeButtons.value));
}

function applyTheme(value) {
  const theme = themeChoices.some(choice => choice.dataset.themeChoice === value) ? value : "original";
  document.documentElement.dataset.theme = theme;
  $("#custom-theme-colors").hidden = theme !== "custom";
  for (const choice of themeChoices) {
    choice.setAttribute("aria-pressed", String(choice.dataset.themeChoice === theme));
  }
}

try {
  for (const input of [themeBackground, themeButtons]) {
    const saved = localStorage.getItem("maideck-" + input.id);
    if (/^#[0-9a-f]{6}$/i.test(saved || "")) input.value = saved;
  }
  applyTheme(localStorage.getItem("maideck-theme"));
} catch {
  applyTheme("original");
}
applyCustomColors();
try {
  showThemePhoto(localStorage.getItem(themePhotoKey));
} catch {
  // The custom background color is still available when storage is disabled.
}

for (const input of [themeBackground, themeButtons]) {
  input.addEventListener("input", () => {
    applyCustomColors();
    try {
      localStorage.setItem("maideck-" + input.id, input.value);
    } catch {
      // The picked color still applies for this session.
    }
  });
}

$("#open-theme").addEventListener("click", () => themePicker.showModal());
for (const choice of themeChoices) {
  choice.addEventListener("click", () => {
    applyTheme(choice.dataset.themeChoice);
    try {
      localStorage.setItem("maideck-theme", choice.dataset.themeChoice);
    } catch {
      // The theme still applies for this session when storage is disabled.
    }
  });
}

pulseSize.addEventListener("click", () => {
  pulseSize.setAttribute("aria-expanded", String(pulsePanel.classList.toggle("expanded")));
});

function showPulsoid(available) {
  pulsePanel.hidden = !available;
  $("#bluetooth-heart-panel").hidden = available;
  const uri = "/api/pulsoid";
  if (available && !document.hidden) {
    if (pulsoidFrame.getAttribute("src") !== uri) pulsoidFrame.setAttribute("src", uri);
  } else {
    pulsoidFrame.removeAttribute("src");
  }
}

function showTrackArt(visible) {
  trackArt.hidden = !visible;
  $("#track-note").hidden = visible;
}

trackArt.addEventListener("load", () => showTrackArt(true));
trackArt.addEventListener("error", () => showTrackArt(false));

function showHeartRate(data = {}) {
  const { state, bpm, name, devices = [] } = data;
  const active = ["scanning", "choose", "connecting", "connected"].includes(state);
  const messages = {
    scanning: "Bluetooth nabız cihazları aranıyor…",
    choose: "HeartCast cihazını seç.",
    empty: "Cihaz bulunamadı. iPhone’da HeartCast yayını açıkken tekrar dene.",
    connecting: "Bağlanıyor…",
    connected: Number.isFinite(bpm) ? name : "Bağlı. Saatten ölçüm bekleniyor.",
    disconnected: "Bağlantı kesildi. Yeniden bağlanabilirsin.",
    error: "Bağlantı kurulamadı. PC Bluetooth’unu ve HeartCast’i kontrol et.",
    busy: "Başka bir MAİ DECK cihazı nabız bağlantısını kullanıyor.",
  };
  const status = $("#heart-status");
  const message = messages[state] || "";
  if (status.textContent !== message) status.textContent = message;
  status.hidden = !message;
  $("#heart-bpm").textContent = Number.isFinite(bpm) ? reading(bpm, " BPM") : "";
  heartAction.textContent = active ? "Durdur" : "Bağla";
  heartAction.dataset.action = active ? "stop" : "scan";
  heartAction.disabled = state === "busy";
  $("#heart-devices").hidden = state !== "choose";
  const options = JSON.stringify(devices);
  if (heartDevice.dataset.options !== options) {
    heartDevice.dataset.options = options;
    heartDevice.replaceChildren(...devices.map(device => new Option(device.name, device.id)));
  }
}

async function heartCommand(action, device) {
  if (heartPending) return;
  heartRevision += 1;
  heartPending = true;
  try {
    showHeartRate(await request("/api/heart-rate", { action, device }));
  } catch (error) {
    notify(error.message);
  } finally {
    heartPending = false;
  }
}

async function request(path, data, timeout) {
  const options = data === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
  const controller = timeout ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), timeout) : null;
  if (controller) options.signal = controller.signal;
  let reply;
  let payload;
  try {
    reply = await fetch(path, options);
    payload = await reply.json();
  } catch {
    const error = new Error("Bilgisayara ulaşılamıyor. MAİ DECK’in açık ve tabletin aynı ağda olduğundan emin ol.");
    error.unreachable = true;
    throw error;
  } finally {
    clearTimeout(timer);
  }
  if (!reply.ok) {
    const error = new Error(payload.error);
    error.status = reply.status;
    error.refresh = payload.refresh === true;
    throw error;
  }
  return payload;
}

function scheduleConnection(delay) {
  clearTimeout(connectionTimer);
  if (!document.hidden && connectionMode !== "pairing") {
    connectionTimer = setTimeout(checkConnection, delay);
  }
}

function connectionNeeded(message, waiting = false) {
  const rediscover = waiting && connectionMode === "online" && nativeDiscovery;
  connectionMode = waiting ? "waiting" : "pairing";
  if (editor.open) editor.close();
  if (themePicker.open) themePicker.close();
  if (homeGuide.open) homeGuide.close();
  if (gamePicker.open) gamePicker.close();
  if (desktopPanel.open) desktopPanel.close();
  if (backupPanel.open) backupPanel.close();
  if (shortcutClosePanel.open) shortcutClosePanel.close();
  controls.hidden = true;
  showPulsoid(false);
  clearTimeout(metricsTimer);
  $("#android-update").hidden = true;
  connect.hidden = false;
  connection.classList.remove("online");
  connection.textContent = waiting ? "PC bekleniyor" : "Bağlı değil";
  $("#connect-title").textContent = waiting ? "Bilgisayar bekleniyor" : "Telefonu bağla";
  $("#manual-pair").hidden = waiting;
  $("#connect-message").textContent = message;
  scheduleConnection(retryDelay);
  if (waiting) retryDelay = Math.min(retryDelay * 2, 15000);
  if (rediscover) location.assign("maideck://reconnect");
}

function connected(value) {
  connectionMode = "online";
  retryDelay = 2000;
  deck = value;
  if (code) {
    code = null;
    history.replaceState(null, "", "/");
  }
  connection.classList.add("online");
  connection.textContent = "PC bağlı";
  pin.value = "";
  pinError.hidden = true;
  connect.hidden = true;
  controls.hidden = false;
  showPulsoid(Boolean(deck.pulsoid));
  if (androidVersion) $("#android-update").hidden = false;
  renderSlots();
  refreshStudio();
  loadGames();
  refreshUpdate();
  refreshMetrics();
  scheduleConnection(15000);
}

const localNumber = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 });
const reading = (value, suffix = "") => Number.isFinite(value) ? localNumber.format(value) + suffix : "—";

function showPerformanceMode(name) {
  const mode = $("#performance-mode");
  mode.hidden = performanceControls.hidden = !name;
  mode.textContent = name ? name + " Modu" : "";
  for (const button of performanceButtons) {
    button.setAttribute("aria-pressed", String(button.textContent === name));
  }
}

function showMetrics(metrics, updateMode) {
  const track = metrics.nowPlaying;
  const title = track ? (track.title || "Parça adı paylaşılmıyor") : "Şu an çalan parça yok";
  const source = track ? [track.app, track.playing ? "" : "Duraklatıldı", track.artist].filter(Boolean).join(" · ") : "";
  const titleNode = $("#track-title");
  const sourceNode = $("#track-source");
  if (titleNode.textContent !== title) titleNode.textContent = title;
  if (sourceNode.textContent !== source) sourceNode.textContent = source;
  sourceNode.hidden = !source;
  const art = track?.artwork ? "/api/media-artwork/" + track.artwork : null;
  if (trackArt.getAttribute("src") !== art) {
    showTrackArt(false);
    if (art) trackArt.setAttribute("src", art);
    else trackArt.removeAttribute("src");
  }

  const gpu = metrics.gpu || {};
  const fans = metrics.fans || [];
  if (updateMode) showPerformanceMode(metrics.performanceMode);
  $("#cpu-thermal").textContent = reading(metrics.cpuTemperature, " °C");
  $("#cpu-load").textContent = [Number.isFinite(metrics.cpuLoad) ? "Kullanım %" + reading(metrics.cpuLoad) : "",
    Number.isFinite(metrics.cpuTemperature) ? "" : "Sıcaklık verisi yok"].filter(Boolean).join(" · ");
  $("#gpu-thermal").textContent = reading(gpu.temperature, " °C");
  $("#gpu-name").textContent = gpu.name || "";
  $("#gpu-load").textContent = [Number.isFinite(gpu.load) ? "Kullanım %" + reading(gpu.load) : "",
    Number.isFinite(gpu.watts) ? reading(gpu.watts, " W") : ""].filter(Boolean).join(" · ");
  $("#fan-speeds").textContent = fans.length ? fans.map(fan => reading(fan.rpm)).join(" / ") + " RPM"
    : Number.isFinite(gpu.fanPercent) ? "%" + reading(gpu.fanPercent) : "—";
  $("#fan-note").textContent = fans.length ? fans.map(fan => fan.name).join(" / ")
    : Number.isFinite(gpu.fanPercent) ? "Ekran kartı" : "Sensör verisi yok";
  $("#ram-use").textContent = metrics.ram ? metrics.ram.map(value => reading(value)).join(" / ") + " GB" : "—";
  const streams = metrics.streams || {};
  for (const platform of ["youtube", "kick"]) {
    const data = streams[platform] || {};
    const count = $("#" + platform + "-viewers");
    const status = $("#" + platform + "-live");
    count.textContent = reading(data.viewers);
    count.title = Number.isFinite(data.ageSeconds) ? "Son değişiklik " + Math.floor(data.ageSeconds / 60) + " dk önce" : "";
    status.dataset.state = data.status || "";
    status.textContent = data.status === "live" ? "Canlı" : data.status === "waiting" ? "Bağlanıyor"
      : data.status === "error" ? data.detail : data.status === "offline" ? "Yayın bekleniyor"
      : data.live === true ? "Canlı" : data.live === false
      ? "Yayın kapalı" : Number.isFinite(data.viewers) ? "Son bildirilen" : "Veri bekleniyor";
  }
}

async function refreshMetrics() {
  clearTimeout(metricsTimer);
  if (document.hidden || controls.hidden || metricsPending) return;
  metricsPending = true;
  const requestedHeartRevision = heartRevision;
  const revision = performanceRevision;
  const activityRequest = activityVersion;
  try {
    const metrics = await request("/api/metrics", undefined, 5500);
    if (!controls.hidden) showMetrics(metrics, revision === performanceRevision && !performancePending);
    if (!controls.hidden && !heartPending && requestedHeartRevision === heartRevision) showHeartRate(metrics.heartRate);
    if (activityRequest === activityVersion) showShortcutActivity(metrics.shortcutWindows);
  } catch {
    if (!controls.hidden) showMetrics({}, revision === performanceRevision && !performancePending);
  } finally {
    metricsPending = false;
    if (!document.hidden && !controls.hidden) metricsTimer = setTimeout(refreshMetrics, 6500);
  }
}

async function changePerformanceMode(button) {
  if (performancePending || button.getAttribute("aria-pressed") === "true") return;
  performancePending = true;
  performanceRevision++;
  for (const option of performanceButtons) option.disabled = true;
  try {
    const result = await request("/api/performance-mode", { mode: button.dataset.performanceMode }, 11000);
    showPerformanceMode(result.performanceMode);
    notify(result.performanceMode + " modu etkin");
  } catch (error) {
    if (error.status === 401) connectionNeeded(error.message);
    else notify(error.message);
  } finally {
    performancePending = false;
    performanceRevision++;
    for (const option of performanceButtons) option.disabled = false;
  }
}

async function loadDeck() {
  connection.textContent = "Bağlanıyor";
  pinError.hidden = true;
  try {
    // If the previous QR request succeeded before its response was lost, the
    // saved session still takes precedence over reusing that one-time code.
    let value;
    try {
      value = await request("/api/deck", undefined, 4500);
    } catch (error) {
      if (error.status !== 401 || !code) throw error;
      value = await request("/api/pair", { code }, 4500);
    }
    connected(value);
  } catch (error) {
    if (error.status === 403 && code) {
      code = null;
      history.replaceState(null, "", "/");
    }
    connectionNeeded(error.message, error.unreachable || error.status >= 500);
  }
}

async function checkConnection() {
  clearTimeout(connectionTimer);
  if (document.hidden || checking || connectionMode === "pairing") return;
  checking = true;
  try {
    if (connectionMode === "online") {
      const result = await request("/api/session", undefined, 4500);
      if (result.paired !== true) throw new Error("Kayıtlı bilgisayara ulaşılamıyor.");
      refreshUpdate();
      if (!obsState) refreshStudio();
      scheduleConnection(15000);
    } else {
      await loadDeck();
    }
  } catch (error) {
    connectionNeeded(error.status === 401 ? "Telefonu Windows ekranındaki QR ile bağla." : error.message,
      error.status !== 401);
  } finally {
    checking = false;
  }
}

async function refreshUpdate() {
  const now = Date.now();
  if (!androidVersion || now - lastUpdateCheck < 15 * 60 * 1000) return;
  lastUpdateCheck = now;
  try {
    const info = await request("/api/android-update", undefined, 4500);
    const available = info.release?.version_code > androidVersion;
    const button = $("#android-update");
    button.classList.toggle("available", available);
    const label = available ? "MAİ DECK güncellemesi hazır" : "Güncellemeleri denetle";
    button.title = label;
    button.setAttribute("aria-label", label);
  } catch {
    // The control still opens a manual check if the last background check failed.
  }
}

async function pairByCode(event) {
  event.preventDefault();
  if (checking) return;
  checking = true;
  const button = $("#pair-submit");
  pinError.hidden = true;
  button.disabled = true;
  try {
    connected(await request("/api/pair", { pin: pin.value.trim() }));
  } catch (error) {
    pinError.textContent = error.message;
    pinError.hidden = false;
  } finally {
    checking = false;
    button.disabled = false;
  }
}

function icon(kind) {
  const mark = document.createElement("span");
  mark.classList.add("icon");
  mark.setAttribute("aria-hidden", "true");
  if (kind.startsWith("data:image/png;base64,")) {
    const picture = document.createElement("img");
    picture.src = kind;
    picture.alt = "";
    picture.draggable = false;
    mark.classList.add("picture");
    mark.append(picture);
  } else {
    mark.classList.add(kind);
    mark.textContent = kind === "empty" ? "+" : iconLabels[kind][0];
  }
  return mark;
}

function renderSlots() {
  const gaming = deck.profile === "gaming";
  if (controls.dataset.profile !== (gaming ? "gaming" : "broadcast")) {
    controls.dataset.profile = gaming ? "gaming" : "broadcast";
    controls.classList.toggle("gaming", gaming);
    for (const section of gaming ? gamingSections : broadcastSections) controls.insertBefore(section, homeHelp);
  }
  for (const button of profileButtons) {
    button.setAttribute("aria-pressed", String(button.dataset.profile === (deck.profile || "broadcast")));
  }
  slotView.replaceChildren();
  shortcutActivity = {};
  deck.slots.forEach((app, slot) => {
    const cell = document.createElement("div");
    cell.className = "slot-cell";
    const tile = document.createElement("button");
    const title = document.createElement("span");
    tile.type = "button";
    tile.dataset.slot = String(slot);
    tile.className = app.id ? "slot" : "slot empty";
    title.className = "name";
    title.textContent = app.id ? app.name : "Uygulama ata";
    tile.append(icon(app.customIcon || app.icon), title);
    tile.setAttribute("aria-label", app.id && !editing ? "Aç: " + app.name : "Tuş " + (slot + 1) + ": " + title.textContent);
    tile.addEventListener("pointerdown", startDrag);
    tile.addEventListener("click", async () => {
      if (saving || performance.now() < ignoreClickUntil) return;
      if (editing || !app.id) {
        await editSlot(slot);
      } else {
        await sendAction(tile, "/api/trigger", { slot, revision: deck.revision }, (value) => value.opened + " açılıyor");
        setTimeout(refreshShortcutActivity, 400);
      }
    });
    const close = document.createElement("button");
    close.type = "button";
    close.className = "shortcut-close";
    close.textContent = "×";
    close.hidden = true;
    close.setAttribute("aria-label", app.name + " penceresini kapat");
    close.addEventListener("click", () => chooseShortcutWindow(slot));
    cell.append(tile, close);
    slotView.append(cell);
  });
  if (!editing) refreshShortcutActivity();
}

function showShortcutActivity(activity) {
  if (controls.hidden || !activity || activity.revision !== deck?.revision) return;
  shortcutActivity = activity.slots;
  for (const [slot, cell] of [...slotView.children].entries()) {
    const count = shortcutActivity[slot]?.length || 0;
    const tile = cell.firstElementChild;
    cell.classList.toggle("running", count > 0);
    cell.lastElementChild.hidden = !count || editing;
    if (!editing && deck.slots[slot].id) {
      const status = count ? `, ${count} açık pencere` : "";
      tile.setAttribute("aria-label", "Aç: " + deck.slots[slot].name + status);
    }
  }
}

async function refreshShortcutActivity() {
  if (document.hidden || controls.hidden) return;
  const version = ++activityVersion;
  try {
    const activity = await request("/api/shortcut-windows", undefined, 3000);
    if (version === activityVersion) showShortcutActivity(activity);
  } catch (error) {
    if (error.status === 401) connectionNeeded(error.message);
  }
}

function chooseShortcutWindow(slot) {
  const windows = shortcutActivity[slot] || [];
  const revision = deck.revision;
  if (windows.length === 1) {
    closeShortcutWindow(slot, revision, windows[0].id);
    return;
  }
  if (!windows.length) return;
  const rows = $("#shortcut-close-rows");
  rows.replaceChildren();
  for (const window of windows) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "secondary shortcut-window-choice";
    button.textContent = window.title;
    button.addEventListener("click", () => {
      shortcutClosePanel.close();
      closeShortcutWindow(slot, revision, window.id);
    });
    rows.append(button);
  }
  shortcutClosePanel.showModal();
}

async function closeShortcutWindow(slot, revision, window) {
  const button = slotView.children[slot]?.lastElementChild;
  if (!button || button.disabled) return;
  await sendAction(button, "/api/shortcut-window-close", { slot, revision, window }, () => "Kapatma isteği gönderildi");
  setTimeout(refreshShortcutActivity, 350);
}


function renderDesktop(data) {
  const audio = desktopMode === "audio";
  const items = audio ? data.apps : data.windows;
  desktopRows.replaceChildren();
  if (!items.length) {
    desktopNotice.textContent = audio ? "Ses oturumu yok. Uygulamada ses çalınca Yenile’ye dokun."
      : "Açık uygulama penceresi yok.";
    desktopNotice.hidden = false;
  }
  for (const item of items) {
    const row = document.createElement("div");
    row.className = "desktop-row";
    const name = document.createElement("strong");
    name.textContent = audio ? item.name : item.title;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "secondary";
    if (audio) {
      const level = document.createElement("div");
      level.className = "sound-level";
      const label = document.createElement("label");
      const slider = document.createElement("input");
      slider.type = "range";
      slider.id = "app-volume-" + item.id;
      slider.min = "0";
      slider.max = "100";
      slider.value = item.volume;
      label.htmlFor = slider.id;
      label.textContent = item.volume + "%";
      slider.setAttribute("aria-label", item.name + " ses düzeyi");
      slider.addEventListener("input", () => { label.textContent = slider.value + "%"; });
      slider.addEventListener("change", () =>
        refreshDesktop({ app: item.id, volume: Number(slider.value) }, slider.id));
      button.id = "app-mute-" + item.id;
      button.textContent = item.muted ? "Sesi aç" : "Sessize al";
      button.setAttribute("aria-label", item.name + " " + button.textContent.toLocaleLowerCase("tr"));
      button.addEventListener("click", () => refreshDesktop({ app: item.id, muted: !item.muted }, button.id));
      level.append(name, label, slider);
      row.append(level);
    } else {
      const actions = document.createElement("div");
      actions.className = "window-actions";
      const positions = [["left", "Sola yasla"], ["right", "Sağa yasla"]];
      if (data.monitorCount > 1) positions.push(["monitor", "Diğer ekran"]);
      for (const [position, label] of positions) {
        const move = document.createElement("button");
        move.type = "button";
        move.className = "secondary";
        move.textContent = label;
        move.setAttribute("aria-label", item.title + " · " + label);
        move.addEventListener("click", () => refreshDesktop({ window: item.id, position }));
        actions.append(move);
      }
      button.textContent = "Kapat";
      button.setAttribute("aria-label", item.title + " penceresini kapat");
      button.addEventListener("click", () => refreshDesktop({ window: item.id }));
      actions.append(button);
      row.append(name, actions);
      desktopRows.append(row);
      continue;
    }
    row.append(button);
    desktopRows.append(row);
  }
}

async function refreshDesktop(change, focusId) {
  if (desktopPending || !desktopPanel.open) return;
  desktopPending = true;
  desktopRows.inert = true;
  desktopNotice.hidden = true;
  const audio = desktopMode === "audio";
  try {
    if (!audio && change) {
      await request(change.position ? "/api/window-move" : "/api/window-close", change, 5000);
      await new Promise(resolve => setTimeout(resolve, 325));
    }
    if (!desktopPanel.open) return;
    const result = await request(audio ? "/api/audio-mixer" : "/api/windows", audio ? change : undefined, 6000);
    if (!desktopPanel.open) return;
    renderDesktop(result);
    if (change && !audio) {
      desktopNotice.textContent = change.position ? "Pencere taşıma isteği gönderildi." : "Kapatma isteği gönderildi.";
      desktopNotice.hidden = false;
    }
  } catch (error) {
    if (error.status === 401) connectionNeeded(error.message);
    else {
      desktopNotice.textContent = error.message;
      desktopNotice.hidden = false;
    }
  } finally {
    desktopPending = false;
    desktopRows.inert = false;
    if (desktopPanel.open && focusId) document.getElementById(focusId)?.focus();
  }
}

function openDesktop(mode) {
  if (desktopPending) return;
  desktopMode = mode;
  $("#desktop-panel-title").textContent = mode === "audio" ? "Uygulama sesleri" : "Açık pencereler";
  desktopRows.replaceChildren();
  desktopPanel.showModal();
  refreshDesktop();
}

function startDrag(event) {
  if (!editing || saving || drag || event.button !== 0 || !event.isPrimary) return;
  const tile = event.currentTarget;
  const frame = tile.getBoundingClientRect();
  drag = { tile, frame, pointer: event.pointerId, x: event.clientX, y: event.clientY };
  tile.setPointerCapture(event.pointerId);
}

function trackDrag(event) {
  if (!drag || event.pointerId !== drag.pointer) return;
  const dx = event.clientX - drag.x;
  const dy = event.clientY - drag.y;
  if (!drag.preview) {
    if (Math.hypot(dx, dy) < 8) return;
    const preview = drag.tile.cloneNode(true);
    preview.classList.add("drag-preview");
    preview.tabIndex = -1;
    preview.setAttribute("aria-hidden", "true");
    Object.assign(preview.style, {
      width: drag.frame.width + "px", height: drag.frame.height + "px",
      left: drag.frame.left + "px", top: drag.frame.top + "px",
    });
    document.body.append(preview);
    drag.preview = preview;
    drag.tile.classList.add("drag-source");
  }
  drag.preview.style.transform = "translate(" + dx + "px," + dy + "px)";
  const under = document.elementFromPoint(event.clientX, event.clientY)?.closest("#slots .slot");
  if (under === drag.target) return;
  drag.target?.classList.remove("drop-target");
  drag.target = under;
  drag.target?.classList.add("drop-target");
}

async function endDrag(event) {
  if (!drag || drag.pointer !== event.pointerId) return;
  const current = drag;
  drag = null;
  if (!current.preview) return;
  ignoreClickUntil = performance.now() + 180;
  current.preview.remove();
  current.tile.classList.remove("drag-source");
  current.target?.classList.remove("drop-target");
  if (event.type !== "pointerup" || !current.target || current.tile === current.target) return;
  await saveLayout("/api/move", {
    from: Number(current.tile.dataset.slot), to: Number(current.target.dataset.slot),
  }, "Tuş sırası kaydedildi");
}

function notify(message) {
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 2400);
}

const sceneGrid = $(".scene-grid");
let renderedScenes = [];
function renderScenes(data) {
  const names = data?.sceneList || [];
  if (names.length !== renderedScenes.length || names.some((name, i) => name !== renderedScenes[i])) {
    renderedScenes = names;
    sceneGrid.replaceChildren(...names.map(name => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "deck-key scene-key";
      button.textContent = name;
      button.addEventListener("click", () => refreshStudio("scene:" + name));
      return button;
    }));
  }
  for (const button of sceneGrid.children) {
    const selected = button.textContent === data.scene;
    button.classList.toggle("selected", selected);
    button.setAttribute("aria-pressed", String(selected));
    button.disabled = obsPending;
  }
}

setInterval(() => {
  if (!document.hidden && !controls.hidden && obsState) refreshStudio();
}, 5000);

function setStudio(data) {
  renderScenes(data);
  obsState = data;
  studioStatus.className = "studio-status" + (data?.live ? " live" : data ? " ready" : "");
  studioStatus.textContent = data?.reconnecting ? "OBS bağlanıyor" : data?.live ? "OBS gönderiyor" : data ? "OBS yayını kapalı" : "OBS bağlı değil";
  studioScene.textContent = data?.scene || "";
  for (const button of obsButtons) {
    const action = button.dataset.obs;
    const active = data?.live || data?.reconnecting;
    button.disabled = !data || obsPending || (action === "start" && active) || (action === "stop" && !active)
      || (action === "mic" && data.micMuted === null) || (action === "camera" && data.cameraOn === null);
    if (action === "mic") {
      button.setAttribute("aria-pressed", String(data?.micMuted === false));
      button.textContent = data?.micMuted === true ? "Mikrofon kapalı" : data?.micMuted === false ? "Mikrofon açık" : "Mikrofon";
    } else if (action === "camera") {
      button.setAttribute("aria-pressed", String(data?.cameraOn === true));
      button.textContent = data?.cameraOn === true ? "Kamera açık" : data?.cameraOn === false ? "Kamera kapalı" : "Kamera";
    } else if (action === "record") {
      button.setAttribute("aria-pressed", String(data?.recording === true));
      button.textContent = data?.recording ? "Kaydı durdur" : "Kayıt başlat";
    }
  }
}

async function refreshStudio(action) {
  // A background refresh never locks the buttons; a command replaces a refresh in flight.
  if (obsPending || (!action && obsPolling)) return;
  const ticket = ++obsTicket;
  obsPolling = !action;
  if (action) {
    obsPending = true;
    setStudio(obsState);
  }
  let followUp = false;
  try {
    const data = await request("/api/obs", action ? { action } : undefined);
    if (ticket !== obsTicket) return;
    obsState = data;
    obsNotice.hidden = true;
    if (obsState.message) notify(obsState.message);
    followUp = ["start", "stop", "record"].includes(action);
  } catch (error) {
    if (ticket !== obsTicket) return;
    if (error.status === 401) connectionNeeded(error.message);
    else {
      if (!action) obsState = null;
      obsNotice.textContent = error.message;
      obsNotice.hidden = false;
    }
  } finally {
    if (ticket === obsTicket) {
      obsPending = obsPolling = false;
      setStudio(obsState);
      if (action === "start" || action === "stop") refreshMetrics();
    }
  }
  if (followUp) setTimeout(() => {
    if (!controls.hidden) refreshStudio();
  }, 1300);
}

function gameTile(game, compact = false) {
  const button = document.createElement("button");
  button.type = "button";
  button.setAttribute("aria-label", game.name);
  button.className = compact ? "deck-key" : "";
  const mark = icon("game");
  const title = game.name;
  const branding = title.startsWith("EA SPORTS FC") ? ["FC", "football"] :
    title.startsWith("Football Manager") ? ["FM", "manager"] :
    title === "Counter-Strike 2" ? ["CS", "shooting"] :
    title.startsWith("PUBG") ? ["P", "shooting"] :
    title === "VALORANT" ? ["V", "valorant"] : [title.trim().charAt(0).toLocaleUpperCase("tr"), "other"];
  mark.textContent = branding[0];
  mark.classList.add(branding[1]);
  const label = document.createElement("span");
  label.className = "game-name";
  label.textContent = compact && title === "PUBG BATTLEGROUNDS" ? "PUBG" : title;
  button.append(mark, label);
  button.addEventListener("click", () => sendAction(button, "/api/game", { game: game.id },
    (result) => result.opened + " açılıyor"));
  return button;
}

async function loadGames() {
  const panel = $("#games");
  const note = $("#games-notice");
  try {
    games = (await request("/api/games")).games;
    panel.replaceChildren(...games.slice(0, 6).map((game) => gameTile(game, true)));
    $("#game-all").hidden = games.length <= 6;
    $("#game-all").textContent = "Tümü · " + games.length;
    note.textContent = games.length ? "" : "Sağdaki oyun dock’una eklediğin oyunlar burada görünür.";
    note.hidden = games.length > 0;
  } catch (error) {
    note.textContent = error.message;
    note.hidden = false;
  }
}

function renderGameSearch() {
  const list = $("#game-list");
  const filter = normalized(gameSearch.value.trim());
  const matches = games.filter((game) => normalized(game.name).includes(filter));
  list.replaceChildren(...matches.map((game) => gameTile(game)));
  if (!matches.length) list.textContent = "Eşleşen oyun yok.";
}

async function sendAction(button, path, data, message) {
  button.disabled = true;
  try {
    const result = await request(path, data);
    if (message) notify(message(result));
  } catch (error) {
    if (error.status === 401) connectionNeeded(error.message);
    else {
      if (error.refresh) await loadDeck();
      notify(error.message);
    }
  } finally {
    button.disabled = false;
  }
}

async function editSlot(slot) {
  if (editor.open) return;
  selectedSlot = slot;
  errorText.hidden = true;
  search.value = "";
  showTab("apps");
  renderApps();
  renderIcons();
  editor.showModal();
  try {
    deck = await request("/api/deck");
    if (editor.open && selectedSlot === slot) {
      renderApps();
      renderIcons();
    }
  } catch (error) {
    if (error.status === 401) connectionNeeded(error.message);
    else notify(error.message);
  }
}

function showTab(tab) {
  const apps = tab === "apps";
  $("#apps-pane").hidden = !apps;
  $("#icons-pane").hidden = apps;
  $("#show-apps").setAttribute("aria-pressed", String(apps));
  $("#show-icons").setAttribute("aria-pressed", String(!apps));
  errorText.hidden = true;
}

function renderIcons() {
  const palette = $("#icon-choices");
  const active = deck.slots[selectedSlot].customIcon;
  palette.replaceChildren();
  for (const [key, [, label]] of Object.entries(iconLabels)) {
    const choice = document.createElement("button");
    choice.type = "button";
    choice.setAttribute("aria-label", label);
    choice.setAttribute("aria-pressed", String(active === key));
    choice.append(icon(key));
    choice.addEventListener("click", () => saveIcon(key));
    palette.append(choice);
  }
  $("#reset-icon").disabled = !active;
}

async function choosePhoto(event) {
  const file = event.target.files?.[0];
  event.target.value = "";
  if (!file || saving) return;
  const initialSlot = selectedSlot;
  const initialRevision = deck.revision;
  let url;
  try {
    if (file.size > 12 * 1024 * 1024 || file.type === "image/svg+xml") throw new Error();
    url = URL.createObjectURL(file);
    const image = new Image();
    image.src = url;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 72;
    const side = Math.min(image.naturalWidth, image.naturalHeight);
    if (!side) throw new Error();
    canvas.getContext("2d").drawImage(image,
      (image.naturalWidth - side) / 2, (image.naturalHeight - side) / 2, side, side, 0, 0, 72, 72);
    if (editor.open && selectedSlot === initialSlot && deck.revision === initialRevision) {
      await saveIcon(canvas.toDataURL("image/png"));
    }
  } catch {
    errorText.textContent = "Fotoğraf açılamadı. PNG, JPEG veya 12 MB’den küçük bir fotoğraf seç.";
    errorText.hidden = false;
  } finally {
    if (url) URL.revokeObjectURL(url);
  }
}

function saveIcon(value) {
  return saveLayout("/api/icon", { slot: selectedSlot, icon: value }, value ? "Simge kaydedildi" : "Varsayılan simge geri geldi");
}

function normalized(text) {
  return text.toLocaleLowerCase("tr").replace(/ı/g, "i").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

function renderApps() {
  const terms = normalized(search.value).trim().split(/\s+/).filter(Boolean);
  const selection = deck.slots[selectedSlot]?.id;
  appList.replaceChildren();
  for (const app of deck.apps) {
    if (!terms.every((term) => normalized(app.name).includes(term))) continue;
    const option = document.createElement("button");
    option.type = "button";
    if (selection === app.id) option.setAttribute("aria-current", "true");
    option.append(icon(app.icon), document.createTextNode(app.name));
    option.addEventListener("click", () => saveSlot(app.id));
    appList.append(option);
  }
  if (!appList.childElementCount) {
    const empty = document.createElement("p");
    empty.textContent = "Eşleşen uygulama yok.";
    appList.append(empty);
  }
  $("#clear-slot").hidden = !selection;
}

async function saveSlot(app) {
  await saveLayout("/api/assign", { slot: selectedSlot, app }, app ? "Kısayol kaydedildi" : "Uygulama kaldırıldı");
}

async function saveLayout(path, data, message) {
  if (saving) return;
  saving = true;
  try {
    deck = await request(path, { ...data, revision: deck.revision }, path === "/api/workflow" ? 25000 : undefined);
    if (editor.open) editor.close();
    if (path === "/api/layout-backup" && backupPanel.open) backupPanel.close();
    if (deck.obs) setStudio(deck.obs);
    renderSlots();
    notify(deck.message || message);
  } catch (error) {
    if (error.status === 401) {
      connectionNeeded(error.message);
    } else if (error.refresh) {
      if (editor.open) editor.close();
      await loadDeck();
      notify(error.message);
    } else if (path === "/api/workflow") {
      await loadDeck();
      notify(error.message);
    } else if (path === "/api/layout-backup" && backupPanel.open) {
      const backupError = $("#backup-error");
      backupError.textContent = error.message;
      backupError.hidden = false;
    } else if (!editor.open) {
      notify(error.message);
    } else {
      errorText.textContent = error.message;
      errorText.hidden = false;
    }
  } finally {
    saving = false;
  }
}

$("#reconnect").addEventListener("click", () => {
  if (checking) return;
  connectionMode = "waiting";
  checkConnection();
});
document.addEventListener("visibilitychange", () => {
  if (!controls.hidden) showPulsoid(Boolean(deck?.pulsoid));
  if (document.hidden) {
    clearTimeout(connectionTimer);
    clearTimeout(metricsTimer);
  } else {
    checkConnection();
    refreshMetrics();
  }
});
window.addEventListener("pageshow", (event) => {
  if (event.persisted) checkConnection();
});
window.addEventListener("online", checkConnection);
$("#manual-pair").addEventListener("submit", pairByCode);
for (const button of profileButtons) {
  button.addEventListener("click", () => {
    if (button.getAttribute("aria-pressed") === "true") return;
    saveLayout("/api/profile", { profile: button.dataset.profile }, button.textContent + " profili seçildi");
  });
}
$("#open-mixer").addEventListener("click", () => openDesktop("audio"));
heartAction.addEventListener("click", () => heartCommand(heartAction.dataset.action || "scan"));
$("#heart-connect").addEventListener("click", () => heartCommand("connect", Number(heartDevice.value)));
$("#open-windows").addEventListener("click", () => openDesktop("windows"));
$("#desktop-refresh").addEventListener("click", () => refreshDesktop());
$("#open-backup").addEventListener("click", () => {
  $("#backup-error").hidden = true;
  backupPanel.showModal();
});
for (const button of document.querySelectorAll("[data-backup], [data-workflow]")) {
  button.addEventListener("click", async () => {
    if (saving) return;
    const backup = button.dataset.backup;
    button.disabled = true;
    try {
      await saveLayout(backup ? "/api/layout-backup" : "/api/workflow",
        { action: backup || button.dataset.workflow });
    } finally {
      button.disabled = false;
    }
  });
}
const homeHelp = $("#home-help");
const nativeApp = navigator.userAgent.includes("MAIDeckNative/");
const nativeDiscovery = /MAIDeck(?:Native\/1\.3|Discovery\/1)(?:\s|$)/.test(navigator.userAgent);
const androidVersion = Number(navigator.userAgent.match(/\bMAIDeckVersion\/(\d+)\b/)?.[1] || 0);
$("#android-update").addEventListener("click", () => location.assign("maideck://updates"));
document.documentElement.classList.toggle("native-app", nativeApp);
homeHelp.hidden = navigator.standalone === true || nativeApp || window.matchMedia("(display-mode: standalone)").matches;
homeHelp.addEventListener("click", () => homeGuide.showModal());
edit.addEventListener("click", () => {
  editing = !editing;
  edit.setAttribute("aria-pressed", String(editing));
  edit.textContent = editing ? "Bitir" : "Düzenle";
  $("#edit-hint").hidden = !editing;
  slotView.classList.toggle("editing", editing);
  renderSlots();
});
$("#close-editor").addEventListener("click", () => editor.close());
$("#clear-slot").addEventListener("click", () => saveSlot(""));
$("#show-apps").addEventListener("click", () => showTab("apps"));
$("#show-icons").addEventListener("click", () => showTab("icons"));
$("#reset-icon").addEventListener("click", () => saveIcon(""));
$("#icon-file").addEventListener("change", choosePhoto);
$("#assign-form").addEventListener("submit", (event) => event.preventDefault());
search.addEventListener("input", renderApps);
window.addEventListener("pointermove", trackDrag);
window.addEventListener("pointerup", endDrag);
window.addEventListener("pointercancel", endDrag);
document.querySelectorAll("[data-media]").forEach((button) => {
  button.addEventListener("click", () => sendAction(button, "/api/media", { action: button.dataset.media },
    () => "Medya komutu gönderildi"));
});
for (const button of obsButtons) {
  button.addEventListener("click", () => refreshStudio(button.dataset.obs));
}
for (const button of performanceButtons) {
  button.addEventListener("click", () => changePerformanceMode(button));
}
$("#obs-refresh").addEventListener("click", () => refreshStudio());
for (const button of document.querySelectorAll("[data-open-app]")) {
  button.addEventListener("click", async () => {
    await sendAction(button, "/api/open", { app: button.dataset.openApp }, (result) => result.opened + " açılıyor");
    if (button.dataset.openApp === "obs") setTimeout(() => refreshStudio(), 1400);
  });
}
$("#youtube-music").addEventListener("click", (event) =>
  sendAction(event.currentTarget, "/api/open", { app: "music" }, (result) => result.opened + " açılıyor"));
for (const button of document.querySelectorAll("[data-tool]")) {
  button.addEventListener("click", () => sendAction(button, "/api/tool", { action: button.dataset.tool }, () =>
    button.dataset.tool === "screenshot" ? "Ekran görüntüsü komutu gönderildi" : "Xbox Game Bar açılıyor"));
}
$("#game-all").addEventListener("click", () => {
  gameSearch.value = "";
  renderGameSearch();
  gamePicker.showModal();
  loadGames().then(renderGameSearch);
});
gameSearch.addEventListener("input", renderGameSearch);
checkConnection();
