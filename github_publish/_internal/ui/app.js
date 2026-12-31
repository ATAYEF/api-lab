"use strict";

/* apply the saved theme as early as possible (the page CSP forbids inline scripts) */
try {
  const savedTheme = localStorage.getItem("qb-theme");
  if (savedTheme) document.documentElement.dataset.theme = savedTheme;
} catch (_error) { /* storage unavailable */ }

const POLL_INTERVAL_MS = 1000;
const IDLE_STATUS = { status: "idle", stopping: false, can_download: false };

const ICONS = {
  eye: '<path d="M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6-10-6-10-6Z"/><circle cx="12" cy="12" r="2.5"/>',
  eyeOff: '<path d="m3 3 18 18M10.5 6.1A10 10 0 0 1 12 6c6.4 0 10 6 10 6a15 15 0 0 1-3 3.3M6.1 7.8A15 15 0 0 0 2 12s3.6 6 10 6a10 10 0 0 0 4.2-.9"/>',
  dots: '<circle cx="12" cy="5" r="1.8" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.8" fill="currentColor" stroke="none"/><circle cx="12" cy="19" r="1.8" fill="currentColor" stroke="none"/>',
  star: '<path d="M12 3.6l2.5 5.2 5.7.8-4.1 4 1 5.7L12 16.6l-5.1 2.7 1-5.7-4.1-4 5.7-.8z"/>',
  panel: '<rect x="3" y="4" width="18" height="16" rx="2"/><line x1="9" y1="4" x2="9" y2="20"/>',
  cloud: '<path d="M7 18a4.5 4.5 0 0 1-.9-8.9A6 6 0 0 1 17.7 8 4.5 4.5 0 0 1 18 18H7z"/><path d="M9.5 12.5 8 14l1.5 1.5M14.5 12.5 16 14l-1.5 1.5"/>',
  code: '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>',
  refresh: '<polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.5 9a9 9 0 0 1 14.9-3.4L23 10M1 14l4.6 4.4A9 9 0 0 0 20.5 15"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  info: '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
  book: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V2H6.5A2.5 2.5 0 0 0 4 4.5v15z"/>',
  share: '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 10.5l6.8-4M8.6 13.5l6.8 4"/>',
  send: '<line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>',
  play: '<polygon points="5 3 19 12 5 21 5 3"/>',
  eye: '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>',
  trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6M14 11v6"/>',
  plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  save: '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/>',
  copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  maximize: '<path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/>',
  sliders: '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
  zap: '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
  chart: '<line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>',
  chevron: '<polyline points="6 9 12 15 18 9"/>',
  check: '<polyline points="20 6 9 17 4 12"/>',
  trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>',
  x: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
  menu: '<line x1="4" y1="7" x2="20" y2="7"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17" x2="20" y2="17"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  power: '<path d="M18.4 6.6a9 9 0 1 1-12.8 0"/><line x1="12" y1="2" x2="12" y2="12"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  brain: '<path d="M12 5C10.7 3.4 7.7 3.1 6.6 4.9C4.4 5 3.2 6.8 3.7 8.8C2.3 9.9 2 12.5 3.5 13.6C3 15.8 4.4 18.1 6.7 18.2C7.7 19.8 10.3 20.2 12 18.9Z"/><path d="M12 5C13.3 3.4 16.3 3.1 17.4 4.9C19.6 5 20.8 6.8 20.3 8.8C21.7 9.9 22 12.5 20.5 13.6C21 15.8 19.6 18.1 17.3 18.2C16.3 19.8 13.7 20.2 12 18.9Z"/><path d="M8.2 9.2c1.1.6 1.1 2.4 0 3.2"/><path d="M15.8 9.2c-1.1.6-1.1 2.4 0 3.2"/>',
  python: '<path fill="currentColor" stroke="none" d="M7 3h5.5v8.2a1.4 1.4 0 0 1-1.4 1.4H3V7a4 4 0 0 1 4-4z"/><path fill="currentColor" stroke="none" d="M17 21h-5.5v-8.2a1.4 1.4 0 0 1 1.4-1.4H21V17a4 4 0 0 1-4 4z"/><circle fill="#ffffff" stroke="none" cx="8" cy="7.5" r="1.1"/><circle fill="#ffffff" stroke="none" cx="16" cy="16.5" r="1.1"/>',
  terminal: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M3 9h18"/><path d="M7.5 12.5l2.5 2.2-2.5 2.2"/><path d="M12.5 16.9h4"/>',
};

const INTEGER_XSD = new Set([
  "int", "integer", "long", "short", "byte",
  "unsignedInt", "unsignedLong", "unsignedShort", "unsignedByte",
]);

// numbers shown to the user use Persian digits; codes and identifiers keep their own digits
function faNum(value) {
  return String(value).replace(/[0-9]/g, (digit) => "۰۱۲۳۴۵۶۷۸۹"[Number(digit)]);
}

const OUTCOME_LABELS = { succeeded: "موفق", failed: "ناموفق", not_sent: "ارسال نشد" };
const state = {
  modeTab: "soap", // which world is open: "soap" or "rest" (kept across reloads in localStorage)
  operations: [],
  currentOp: null,
  fields: [],
  profile: null,
  profiles: new Map(),
  bundles: new Map(),
  bundleId: "",
  bundleDoc: null,
  serviceIndex: null,
  mode: "manual",
  uploadedProfileId: null,
  validRows: 0,
  highlight: 0,
  pendingOperation: null,
  profileDirty: false,
  runtimeHeaders: [],
  draftHeaders: [],
  filter: "all",
  resultSort: "",
  openIndexes: new Set(),  // several rows can show their details at the same time
  responseCache: new Map(),
  restOpenIndexes: new Set(),  // the REST batch rows whose details are open
  restResponseCache: new Map(),
  lastRestStatus: null,
  itemByIndex: new Map(),
  lastStatus: null,
  pollTimer: null,
  loaderTimer: null,
  pendingSaved: null,
  serviceName: "",
  discoveredEndpoint: "",
  services: [],
  sidebarOpen: new Map(),
  sidebarTab: "called", // "called" or "custom"
  groups: [],
  groupEditor: null, // null when closed; { id } while a group is being created ("") or edited
  groupPick: new Set(), // keys of the methods ticked in the open editor
  renaming: false,
  rest: {
    services: [],            // the REST sidebar: services that have REST methods
    editing: null,           // { endpoint, operation, title } while a saved method is open; null for a new request
    response: null,          // the last execute response, kept for the rules preview
    sidebarOpen: new Map(),  // open/closed state of the REST service blocks
  },
};

const el = (id) => document.getElementById(id);

/* ----- icons ----- */

function iconElement(name) {
  const span = document.createElement("span");
  span.className = "icon";
  span.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ""}</svg>`;
  return span;
}

function applyIcons() {
  for (const holder of document.querySelectorAll(".icon[data-icon]")) {
    holder.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[holder.dataset.icon] || ""}</svg>`;
  }
}

/* ----- small helpers ----- */

/* ----- messages: toasts ----- */

function dismissToast(toast) {
  if (toast.isConnected) toast.remove();
}

function showMessage(text, kind = "error") {
  const host = el("toasts");
  if (!text) {
    for (const toast of host.querySelectorAll(".toast.error")) dismissToast(toast);
    return;
  }
  // the same message arrives on every status poll; show it once
  if ([...host.children].some((toast) => toast.dataset.text === text)) return;
  const toast = document.createElement("div");
  toast.className = `toast ${kind}`;
  toast.dataset.text = text;
  toast.setAttribute("role", kind === "error" ? "alert" : "status");
  const body = document.createElement("div");
  body.className = "toast-text";
  body.textContent = text;
  const close = document.createElement("button");
  close.type = "button";
  close.className = "toast-close";
  close.setAttribute("aria-label", "بستن پیام");
  close.textContent = "×";
  close.addEventListener("click", () => dismissToast(toast));
  toast.append(body, close);
  host.append(toast);
  const temporary = [...host.children].filter((item) => item.dataset.text !== undefined);
  while (temporary.length > 4) temporary.shift().remove();
  setTimeout(() => dismissToast(toast), kind === "error" ? 12000 : 5000);
}

function notify(text) {
  showMessage(text, "ok");
}

/* ----- confirm dialog (replaces window.confirm) ----- */

function confirmDialog(message, { title = "تأیید", okText = "ادامه", danger = false } = {}) {
  const dialog = el("confirmDialog");
  if (typeof dialog.showModal !== "function") return Promise.resolve(window.confirm(message));
  el("confirmTitle").textContent = title;
  el("confirmBody").textContent = message;
  el("confirmOk").textContent = okText;
  dialog.classList.toggle("danger", danger);
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok"), { once: true });
    dialog.returnValue = "cancel";
    dialog.showModal();
    el("confirmCancel").focus();
  });
}

/* ----- stepper: follows the real state of the page ----- */

// the tabs of a page show how far the work has come: what is done, and the first one that is not
function markSteps(barId, done) {
  const current = done.indexOf(false);
  document.querySelectorAll(`#${barId} .step`).forEach((step, index) => {
    step.classList.toggle("is-done", done[index]);
    step.classList.toggle("is-current", index === current);
    if (index === current) step.setAttribute("aria-current", "step");
    else step.removeAttribute("aria-current");
  });
}

function updateStepper() {
  const status = state.lastStatus || IDLE_STATUS;
  const hasProfile = state.profile !== null;
  const inputReady = state.mode === "bulk"
    ? hasProfile && state.uploadedProfileId === state.profile.id
    : status.total > 0;
  markSteps("soapTabs", [
    state.operations.length > 0,
    state.currentOp !== null,
    inputReady || status.status === "running" || status.status === "finished",
    status.status === "finished" && status.total > 0,
  ]);
}

// a field that shows a part of the page below the window (a body type, an auth type, a rule) brings that part
// into view by itself. The reveals are watched while the change is handled; the lowest one that is out of view
// is scrolled to.
let revealWatch = { active: false, shown: [] };

function wireRevealOnChange() {
  const observer = new MutationObserver((records) => {
    if (!revealWatch.active) return;
    for (const record of records) {
      const shown = (record.attributeName === "hidden" && !record.target.hidden) || (record.attributeName === "open" && record.target.open);
      if (shown) revealWatch.shown.push(record.target);
    }
  });
  // a part shown by unhiding it, or by opening a disclosure (details), is a reveal
  observer.observe(document.body, { attributes: true, attributeFilter: ["hidden", "open"], subtree: true });
  // the capture phase runs before the field's own handlers, so their reveals are part of this change
  // a field of a work area, or one of the section tabs (SOAP and REST), starts the watch
  const startWatch = (event) => {
    // a section tab, or an advanced-settings summary (a disclosure), opens a part of the page
    const isTab = event.type === "click" && Boolean(event.target.closest(".stepper .step[data-tab], details > summary"));
    const isField = event.type === "change" && event.target.matches("input, select, textarea") && Boolean(event.target.closest(".view"));
    if (!isTab && !isField) return;
    revealWatch = { active: true, shown: [] };
    setTimeout(() => {
      const watch = revealWatch;
      revealWatch = { active: false, shown: [] };
      const lowest = watch.shown
        .filter((node) => node.offsetParent !== null)
        .map((node) => ({ node, bottom: node.getBoundingClientRect().bottom }))
        .filter((item) => item.bottom > window.innerHeight)
        .sort((a, b) => b.bottom - a.bottom)[0];
      if (lowest) lowest.node.scrollIntoView({ behavior: "smooth", block: "end" });
    }, 60);
  };
  document.addEventListener("change", startWatch, true);
  document.addEventListener("click", startWatch, true);
}

// the tabs of each world: the SOAP and the REST page share one tab bar; a world opens on its first tab
const TAB_WORLDS = {
  soap: { bar: "soapTabs", first: "connect" },
  rest: { bar: "restTabs", first: "request" },
  dash: { bar: "dashTabs", first: "report" },
};

function showTab(world, name) {
  const config = TAB_WORLDS[world];
  if (!config) return;
  if (world === "rest" && name === "request") showRestTab("auth");
  for (const button of document.querySelectorAll(`#${config.bar} .step`)) {
    const selected = button.dataset.tab === name;
    button.setAttribute("aria-selected", String(selected));
    button.tabIndex = selected ? 0 : -1;
  }
  for (const panel of document.querySelectorAll(`[data-world-panel="${world}"]`)) {
    panel.hidden = panel.dataset.tabPanel !== name;
  }
}

// the REST progress: a step is done when it has what it needs; the first step not done is the current one
function updateRestTabs() {
  const status = state.lastRestStatus;
  markSteps("restTabs", [
    Boolean(el("restUrl").value.trim()),
    Boolean(status && status.total > 0),
    restCollectRules().fields.length > 0,
    Boolean(state.rest.response || (status && status.status === "finished" && status.total > 0)),
  ]);
}

function applyTheme(theme) {
  if (theme) document.documentElement.dataset.theme = theme;
  else delete document.documentElement.dataset.theme;
  const dark = document.documentElement.dataset.theme === "dark";
  el("themeLabel").textContent = dark ? "پوسته روشن" : "پوسته تیره";
  const holder = el("themeToggle").querySelector(".icon");
  holder.dataset.icon = dark ? "sun" : "moon";
  holder.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[holder.dataset.icon]}</svg>`;
}

function toggleTheme() {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem("qb-theme", next); } catch (_error) { /* private mode: keep it for this page only */ }
  applyTheme(next);
}

function setDisabled(element, disabled) {
  if (element.classList.contains("is-loading")) return; // a running call-to-action keeps its state
  element.disabled = disabled;
}

async function busy(button, task) {
  if (button.classList.contains("is-loading")) return;
  const wasDisabled = button.disabled;
  button.classList.add("is-loading");
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  try {
    await task();
  } catch (error) {
    showMessage(error.message);
  } finally {
    // back to the state it had before the task, also after an error; refreshButtons then applies its own rules
    button.disabled = wasDisabled;
    button.classList.remove("is-loading");
    button.removeAttribute("aria-busy");
    refreshButtons(state.lastStatus || IDLE_STATUS);
  }
}

function cell(value, className) {
  const td = document.createElement("td");
  td.textContent = value === null || value === undefined ? "" : String(value);
  if (className) td.className = className;
  return td;
}

function tableRow(...cells) {
  const tr = document.createElement("tr");
  tr.append(...cells);
  return tr;
}

async function readJson(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(data.error || "خطای نامشخص از برنامه");
    error.field = data.field || "";  // the form field at fault, when the server knows it
    throw error;
  }
  return data;
}

async function postJson(url, payload, signal) {
  return readJson(await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  }));
}

async function loadProfileSummaries() {
  const data = await readJson(await fetch("/api/profiles", { cache: "no-store" }));
  state.bundles = new Map(data.bundles.map((bundle) => [bundle.id, bundle]));
  state.profiles = new Map();
  for (const bundle of data.bundles) {
    for (const service of bundle.services) {
      for (const method of service.methods) {
        state.profiles.set(method.id, { id: method.id, bundle: bundle.id, title: method.title, operation: method.operation });
      }
    }
  }
}

function transportPayload() {
  const basic = el("authType").value === "http_basic";
  return {
    transport_auth: basic,
    transport_username: basic ? el("transportUser").value.trim() : "",
    transport_password: basic ? el("transportPassword").value : "",
  };
}

const soapCredentialHistory = new Map();

function soapCredentialKey(endpoint) {
  return JSON.stringify([profileHub.activeId, endpoint]);
}

function rememberSoapCredentials(endpoint, credentials) {
  const { transport_auth, transport_username: username, transport_password: password } = credentials;
  if (!transport_auth || !username || !password) return;
  const key = soapCredentialKey(endpoint);
  const previous = soapCredentialHistory.get(key) || [];
  soapCredentialHistory.set(key, [
    { username, password },
    ...previous.filter((entry) => entry.username !== username || entry.password !== password),
  ].slice(0, 8));
}

function showSoapCredentialHistory(anchor) {
  const key = soapCredentialKey(el("endpoint").value.trim());
  const entries = soapCredentialHistory.get(key) || [];
  const edit = (entry) => {
    if (key !== soapCredentialKey(el("endpoint").value.trim())) return;
    el("transportUser").value = entry.username;
    el("transportPassword").type = "password";
    el("transportPassword").value = entry.password;
    el("transportPassword").dispatchEvent(new Event("input", { bubbles: true }));
    anchor.focus();
  };
  const items = entries.flatMap((entry, index) => {
    const label = `${index + 1}. ${entry.username}`;
    return [
      { label, icon: "user", onClick: () => edit(entry) },
      { label: `حذف از فهرست: ${label}`, icon: "trash", danger: true, onClick: () => {
        soapCredentialHistory.set(key, entries.filter((candidate) => candidate !== entry));
        showSoapCredentialHistory(anchor);
      } },
    ];
  });
  if (!items.length) {
    notify("برای این آدرس در این نشست نام کاربری و رمز عبوری ثبت نشده است.");
    anchor.focus();
    return;
  }
  toggleRowMenu(anchor, items);
}

function servicePayload() {
  return {
    endpoint: el("endpoint").value.trim(),
    run_settings: {},
    headers: collectRuntimeHeaders(),
    timeout: Number(el("timeout").value) || 30,
    ...transportPayload(),
  };
}

/* ----- settings: web service and method ----- */

async function discover(options = {}) {
  const endpoint = el("endpoint").value.trim();
  if (!endpoint) {
    showMessage("آدرس endpoint سرویس را وارد کنید");
    return;
  }
  showMessage("");
  const credentials = transportPayload();
  if (!options.quiet) rememberSoapCredentials(endpoint, credentials);
  const data = await postJson("/api/discover", {
    endpoint,
    headers: collectRuntimeHeaders(),
    ...credentials,
    cached: options.cached === true,  // only a saved method opened from the sidebar may reuse a recent read
  });
  state.operations = data.operations;
  state.serviceName = data.service || "";
  state.discoveredEndpoint = endpoint;
  if (data.schema_notes && data.schema_notes.length > 0) {
    // the WSDL refers to a schema that could not be read: the types inside it are missing from the list
    showMessage(`برخی فایل‌های XSD این WSDL خوانده نشدند: ${data.schema_notes.join(" | ")}`);
  }
  el("serviceInfo").lastElementChild.textContent =
    `سرویس: ${data.service || "—"} | فضای نام: ${data.target_namespace || "—"} | ` +
    `آدرس داخل WSDL: ${data.wsdl_endpoint || "—"} | تعداد متد: ${data.operations.length}`;
  await loadProfileSummaries();
  state.currentOp = null;
  state.profile = null;
  el("mappingCard").hidden = true;
  state.renaming = false;
  el("methodInput").value = "";
  renderMethods();
  showTab("soap", "params");  // the methods are read: the parameters tab is next
  if (state.pendingOperation) {
    const name = state.pendingOperation;
    state.pendingOperation = null;
    if (state.operations.some((item) => item.name === name)) await selectMethod(name);
  }
  updateStepper();
  refreshServices();
  if (state.operations.length && !options.quiet) notify(`${state.operations.length} متد دریافت شد`);
  return data;  // the refresh of a service reads what changed (data.changes) from it
}

function renderRuntimeHeaders(headers) {
  state.runtimeHeaders = headers.map((header) => ({ ...header }));
  el("runtimeHeaders").replaceChildren(
    ...headers.map((header, index) => {
      const label = document.createElement("label");
      const span = document.createElement("span");
      span.textContent = header.secret ? `${header.name} (پنهان)` : `هدر ${header.name}`;
      const input = document.createElement("input");
      input.id = `runtime-header-${index}`;
      input.dir = "ltr";
      input.autocomplete = "off";
      input.type = header.secret ? "password" : "text";
      input.value = header.value || "";
      input.placeholder = header.secret ? "مقدار را وارد کنید" : "";
      label.append(span, input);
      return label;
    }),
  );
  el("runtimeHeadersHint").hidden = headers.length === 0;
}

function collectRuntimeHeaders() {
  const values = {};
  state.runtimeHeaders.forEach((header, index) => {
    const value = el(`runtime-header-${index}`).value;
    if (value) values[header.name] = value;
  });
  return values;
}

function visibleOperations(query) {
  const text = (query || "").trim().toLowerCase();
  if (!text) return state.operations;
  return state.operations.filter(
    (operation) =>
      operation.display_name.toLowerCase().includes(text) ||
      operation.name.toLowerCase().includes(text),
  );
}

function renderMethods() {
  setDisabled(el("methodInput"), state.operations.length === 0);
  closeMethodList();
  if (state.currentOp === null && state.operations.length > 0 && !state.pendingOperation && !restoringSoapProfile) {
    selectMethod(state.operations[0].name);
  }
  setRenameMode(false);
}

function methodItem(operation) {
  const li = document.createElement("li");
  li.setAttribute("role", "option");
  li.dataset.name = operation.name;
  const title = document.createElement("span");
  title.textContent = operation.display_name + (operation.profile_id ? "  ✓" : "");
  const sub = document.createElement("span");
  sub.className = "sub";
  sub.textContent = operation.name;
  li.append(title, sub);
  return li;
}

function openMethodList(query) {
  if (state.renaming) return;
  el("methodToggle").classList.add("is-open");
  const list = el("methodList");
  const items = visibleOperations(query);
  state.highlight = 0;
  if (items.length === 0) {
    const empty = document.createElement("li");
    empty.className = "empty";
    empty.textContent = state.operations.length ? "موردی با این جستجو پیدا نشد" : "ابتدا متدها را دریافت کنید";
    list.replaceChildren(empty);
  } else {
    list.replaceChildren(...items.map(methodItem));
  }
  list.hidden = false;
  el("methodInput").setAttribute("aria-expanded", "true");
  updateHighlight();
}

function updateHighlight() {
  const items = [...el("methodList").querySelectorAll("li[data-name]")];
  items.forEach((item, index) => item.setAttribute("aria-selected", String(index === state.highlight)));
  if (items[state.highlight]) items[state.highlight].scrollIntoView({ block: "nearest" });
}

function closeMethodList() {
  el("methodToggle").classList.remove("is-open");
  el("methodList").hidden = true;
  el("methodInput").setAttribute("aria-expanded", "false");
}

function chooseMethod(name) {
  closeMethodList();
  selectMethod(name);
}

function onMethodKeydown(event) {
  const items = [...el("methodList").querySelectorAll("li[data-name]")];
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    if (el("methodList").hidden) openMethodList("");
    const delta = event.key === "ArrowDown" ? 1 : -1;
    state.highlight = Math.min(Math.max(state.highlight + delta, 0), Math.max(items.length - 1, 0));
    updateHighlight();
    event.preventDefault();
  } else if (event.key === "Enter") {
    if (!el("methodList").hidden && items[state.highlight]) {
      chooseMethod(items[state.highlight].dataset.name);
      event.preventDefault();
    }
  } else if (event.key === "Escape") {
    closeMethodList();
    el("methodInput").value = state.currentOp ? state.currentOp.display_name : "";
  }
}

/* renaming happens in the method field: the pencil opens it, the check saves, the cross cancels */
function setRenameMode(on) {
  state.renaming = on && Boolean(state.currentOp);
  const input = el("methodInput");
  closeMethodList();
  input.value = state.currentOp ? state.currentOp.display_name : "";
  input.classList.toggle("is-renaming", state.renaming);
  el("methodRename").hidden = state.renaming;
  el("methodToggle").hidden = state.renaming;
  el("methodSave").hidden = !state.renaming;
  el("methodCancel").hidden = !state.renaming;
  if (state.renaming) {
    input.focus();
    input.select();
  }
}

async function saveMethodName() {
  const operation = state.currentOp;
  if (!operation) return;
  const title = el("methodInput").value.trim();
  if (!title) {
    showMessage("نام نمایش نمی‌تواند خالی باشد");
    return;
  }
  try {
    const data = await postJson("/api/method-name", {
      endpoint: el("endpoint").value.trim(),
      operation: operation.name,
      title,
    });
    operation.display_name = data.display_name;
    if (data.saved) await loadProfileSummaries();
    if (state.profile && state.profile.id === operation.profile_id) state.profile.title = data.display_name;
    setRenameMode(false);
    notify(data.saved ? "نام متد در پروفایل ذخیره شد" : "نام متد برای این نشست ذخیره شد");
  } catch (error) {
    showMessage(error.message);
  }
}

async function selectMethod(name) {
  const operation = state.operations.find((item) => item.name === name);
  if (!operation) return;
  if (!Array.isArray(operation.fields) || operation.fields.length === 0) {
    try {
      const credentials = transportPayload();
      const fresh = await postJson("/api/discover", {
        endpoint: el("endpoint").value.trim(),
        headers: collectRuntimeHeaders(),
        ...credentials,
        cached: false,
      });
      const updated = (fresh.operations || []).find((item) => item.name === name);
      if (updated) Object.assign(operation, updated);
    } catch (error) {
      showMessage(error.message);
    }
  }
  if (state.currentOp) soapProfileState();  // keeps what the method being left holds
  const key = memoryKey(state.discoveredEndpoint, operation.name);
  const remembered = lastInputs.soap[key];
  state.soapMemoryKey = null;  // nothing is recorded while the table is being rebuilt
  state.currentOp = operation;
  state.profile = null;
  el("methodInfo").textContent =
    `عملیات: ${operation.name} | SOAP ${operation.soap_version}` +
    (operation.soap_action ? ` | SOAPAction: ${operation.soap_action}` : "");
  setRenameMode(false);
  // the values come from the active form profile only: the engine's saved copy of this method is not read here,
  // so two form profiles never share their values
  openMapping(operation, null);
  if (state.pendingSaved && state.pendingSaved.operation === name) {  // the saved method came back: its values too
    applySoapValues(state.pendingSaved);
    state.pendingSaved = null;
  } else if (remembered) {
    applySoapValues(remembered);
  }
  state.soapMemoryKey = key;
  refreshFormProfileDirty();
  refreshButtons(state.lastStatus || IDLE_STATUS);
}

/* ----- method help: Persian names and descriptions saved once, and a Word file that follows the sample layout ----- */

function helpQuery() {
  return new URLSearchParams({ endpoint: el("endpoint").value.trim(), operation: state.currentOp.name }).toString();
}

function refreshHelpCard() {
  el("helpCard").hidden = !state.currentOp;
  el("helpNoMethod").hidden = !!state.currentOp;
  el("helpEditor").hidden = true;
  if (!state.currentOp) return;
  // say whose help this is: the method and the service it belongs to
  const endpoint = el("endpoint").value.trim();
  const service = state.services.find((item) => item.endpoint === endpoint);
  const method = state.currentOp.name;
  el("helpTargetMethod").textContent = method;
  el("helpTargetService").textContent = service && service.name ? service.name : endpoint;
  el("helpTargetService").title = endpoint;
  el("helpEditLabel").textContent = `ویرایش راهنمای ${method}`;
  el("helpDownloadLabel").textContent = `دانلود راهنمای ${method} (Word)`;
}

function helpTextInput(value, className) {
  const input = document.createElement("input");
  input.type = "text";
  input.className = className;
  input.value = value || "";
  return input;
}

function helpTextArea(value, className) {
  const area = document.createElement("textarea");
  area.className = className;
  area.rows = 2;
  area.maxLength = 2000;
  area.value = value || "";
  return area;
}

// a cell that holds the field type: it is sized to its content, like the latin name
function typeCell(text) {
  const cell = helpCell(text);
  cell.classList.add("help-col-type");
  return cell;
}

function helpCell(content) {
  const cell = document.createElement("td");
  if (typeof content === "string") cell.textContent = content;
  else cell.append(content);
  return cell;
}

function helpInputRow(item) {
  const row = document.createElement("tr");
  row.dataset.name = item.name;
  const depth = item.depth || 0;
  const name = document.createElement("span");
  name.className = "help-latin";
  name.textContent = item.name;
  name.style.paddingInlineStart = `${depth * 14}px`;
  if (item.required && !item.parent) {
    const star = document.createElement("span");
    star.className = "help-required";
    star.textContent = " *";
    star.title = "اگر خالی بماند، null ارسال می‌شود";
    name.append(star);
  }
  if (item.parent) {
    // an object has no value of its own: its inputs are the rows below it
    row.classList.add("help-parent");
    row.append(
      helpCell(name),
      typeCell(item.type),
      helpCell(""),
      helpCell(""),
      helpCell(""),
    );
    return row;
  }
  const requiredBox = document.createElement("input");
  requiredBox.type = "checkbox";
  requiredBox.className = "help-required-check";
  requiredBox.checked = !!item.required;
  requiredBox.setAttribute("aria-label", `اجباری: ${item.name}`);
  row.append(
    helpCell(name),
    typeCell(item.type),
    helpCell(helpTextInput(item.label, "help-label")),
    helpCell(helpTextArea(item.description, "help-desc")),
    helpCell(requiredBox),
  );
  return row;
}

function helpOutputRow(item) {
  const row = document.createElement("tr");
  row.dataset.path = item.path;
  const name = document.createElement("span");
  name.className = "help-latin";
  name.textContent = item.name;
  name.style.paddingInlineStart = `${item.depth * 14}px`;
  row.append(helpCell(name), typeCell(item.type), helpCell(helpTextArea(item.description, "help-desc")));
  return row;
}

// the add-code button goes back under the table, so that rows can be rebuilt without losing it
function moveAddCodeButtonHome() {
  el("helpCodesActions").append(el("helpAddCode"));
}

// with no codes the button is under the table; with codes it sits beside the × of the last row
function placeAddCodeButton() {
  const button = el("helpAddCode");
  const rows = el("helpCodes").querySelectorAll("tr");
  const last = rows[rows.length - 1];
  if (last) {
    last.lastElementChild.classList.add("help-code-actions");
    last.lastElementChild.append(button);
  } else {
    el("helpCodesActions").append(button);
  }
}

function helpCodeRow(item) {
  const row = document.createElement("tr");
  const code = helpTextInput(item.code, "help-code");
  code.dir = "ltr";
  const message = helpTextInput(item.message, "help-message");
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "rename-icon help-code-remove";
  remove.title = "حذف این کد";
  remove.setAttribute("aria-label", "حذف این کد");
  remove.append(iconElement("x"));
  remove.addEventListener("click", () => {
    moveAddCodeButtonHome();  // the add button may be inside this row: it is kept before the row goes
    row.remove();
    placeAddCodeButton();
  });
  row.append(helpCell(code), helpCell(message), helpCell(remove));
  return row;
}

function renderHelpEditor(data) {
  el("helpServiceTitle").value = data.service.title;
  el("helpServiceDesc").value = data.service.description;
  el("helpTreeHint").hidden = data.tree_available;
  // the notes stay here, next to the output structure, for as long as the editor is open
  const notes = data.schema_notes || [];
  el("helpSchemaNotes").hidden = notes.length === 0;
  el("helpSchemaNotes").textContent = notes.length === 0 ? "" :
    `فایل‌های XSD زیر خوانده نشدند، پس فیلدهای داخلی بعضی ابجکت‌ها نمایش داده نمی‌شوند: ${notes.join(" | ")}`;
  el("helpInputs").replaceChildren(...data.inputs.map(helpInputRow));
  el("helpOutputs").replaceChildren(...data.outputs.map(helpOutputRow));
  moveAddCodeButtonHome();
  el("helpCodes").replaceChildren(...data.codes.map(helpCodeRow));
  placeAddCodeButton();
}

async function openHelpEditor() {
  if (!el("helpEditor").hidden) {
    el("helpEditor").hidden = true;
    return;
  }
  try {
    const data = await readJson(await fetch(`/api/help?${helpQuery()}`, { cache: "no-store" }));
    renderHelpEditor(data);
    el("helpEditor").hidden = false;
    el("helpEditor").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    showMessage(error.message);
  }
}

async function saveHelp() {
  const inputs = {};
  for (const row of el("helpInputs").querySelectorAll("tr")) {
    if (row.classList.contains("help-parent")) continue;  // an object row has nothing to save
    inputs[row.dataset.name] = {
      label: row.querySelector(".help-label").value,
      description: row.querySelector(".help-desc").value,
      required: row.querySelector(".help-required-check").checked,
    };
  }
  const outputs = {};
  for (const row of el("helpOutputs").querySelectorAll("tr")) {
    outputs[row.dataset.path] = row.querySelector(".help-desc").value;
  }
  const codes = [...el("helpCodes").querySelectorAll("tr")].map((row) => ({
    code: row.querySelector(".help-code").value,
    message: row.querySelector(".help-message").value,
  }));
  try {
    await postJson("/api/help/save", {
      endpoint: el("endpoint").value.trim(),
      operation: state.currentOp.name,
      service: { title: el("helpServiceTitle").value, description: el("helpServiceDesc").value },
      inputs,
      outputs,
      codes,
    });
    // the names the help has now (as the server kept them) are the ones the parameter table shows
    await loadParamLabels(state.currentOp);
    notify("راهنما ذخیره شد");
  } catch (error) {
    showMessage(error.message);
  }
}

function downloadHelp() {
  window.location.href = `/api/help/download?${helpQuery()}`;
}

/* ----- parameters card: the profile builder ----- */

function soapFields(operation, values) {
  return operation.fields.map(source => {
    const field = { ...source, name: source.element, constant: values[source.element] || "", children: [] };
    if (!field.complex) return field;
    const groups = new Map();
    for (const child of source.children || []) {
      const parent = child.name.slice(0, -child.element.length - 1);
      if (!groups.has(parent)) groups.set(parent, []);
      groups.get(parent).push(child);
    }
    function expand(group, schema) {
      const children = groups.get(schema) || [];
      group.hasInputs = children.some(child => !child.complex ||
        source.children.some(leaf => !leaf.complex && leaf.name.startsWith(child.name + ".")));
      const count = Number(values["@" + group.name]);
      group.count = group.array && group.hasInputs && Number.isInteger(count) && count > 0 && count <= 999 ? count : 1;
      for (let n = 1; n <= group.count; n++) {
        const prefix = group.name + (n === 1 ? "" : "." + n);
        for (const child of children) {
          const name = prefix + "." + child.element;
          const item = { ...child, name, schema: child.name, parent: group, number: n, constant: values[name] || "" };
          field.children.push(item);
          if (item.complex) expand(item, child.name);
        }
      }
    }
    expand(field, field.name);
    return field;
  });
}

function soapButton(text, title, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "soap-control";
  button.textContent = text;
  button.title = title;
  button.setAttribute("aria-label", title);
  button.addEventListener("click", action);
  return button;
}

function soapDeleteButton(label, action) {
  const button = soapButton("", label, action);
  button.classList.add("soap-delete");
  button.append(iconElement("trash"));
  return button;
}

function changeSoapRows(group, remove = 0) {
  const values = soapConstantValues();
  const key = group.name;
  if (remove) {
    const prefix = key + ".";
    function shifted(path) {
      if (!path.startsWith(prefix)) return path;
      const tail = path.slice(prefix.length);
      const match = tail.match(/^(\d+)\./);
      const n = match ? Number(match[1]) : 1;
      if (n < remove) return path;
      if (n === remove) return null;
      return prefix + (n === 2 ? "" : (n - 1) + ".") + tail.slice(match[0].length);
    }
    const folded = [...soapFolded].map(shifted);
    soapFolded.clear();
    folded.filter(Boolean).forEach(path => soapFolded.add(path));
    const original = Object.entries(values);
    for (const [name] of original) delete values[name];
    for (const [name, value] of original) {
      const marker = name.startsWith("@") ? "@" : "";
      const path = shifted(name.slice(marker.length));
      if (path) values[marker + path] = value;
    }
  }
  values["@" + key] = String(group.count + (remove ? -1 : 1));
  const labels = new Map();
  eachParam((name, item) => labels.set(name, item.label));
  state.fields = soapFields(state.currentOp, values);
  eachParam((name, item) => { item.label = labels.get(name); });
  soapFolded.delete(key);
  markMappingChanged();
  renderMapping();
  refreshFormProfileDirty();
  const target = remove ? key : key + "." + values["@" + key];
  const row = [...el("mappingBody").rows].find(row => row.dataset.group === target);
  const first = !remove && [...el("mappingBody").querySelectorAll("td.constant input")]
    .find(box => box.getAttribute("aria-label")?.replace(/^مقدار ثابت /, "").startsWith(target + ".") && box.getClientRects().length);
  const control = first || (remove ? row : row?.nextElementSibling)?.querySelector("button");
  control?.scrollIntoView({ block: "center", inline: "nearest" });
  control?.focus({ preventScroll: true });
}

const soapFolded = new Set();

function toggleSoapField(key, button, redraw) {
  const viewport = button.closest(".table-wrap");
  const top = button.getBoundingClientRect().top;
  if (!soapFolded.delete(key)) soapFolded.add(key);
  // Both renderers replace the button. Anchor its replacement below the sticky header.
  const next = redraw();
  if (!next) return;
  next.focus({ preventScroll: true });
  if (viewport) {
    const bounds = viewport.getBoundingClientRect();
    const header = next.closest("table").tHead?.offsetHeight || 0;
    const rect = next.getBoundingClientRect();
    const target = Math.max(bounds.top + header + 5,
      Math.min(top, bounds.top + viewport.clientHeight - rect.height - 5));
    viewport.scrollTop += rect.top - target;
  }
  next.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "instant" });
}

function simpleSoapList(field, input, td) {
  const parts = input.value.split(/[,;،]+|\n/).map(x => x.trim());
  input.hidden = true;
  const header = document.createElement("div");
  const body = document.createElement("div");
  header.className = "soap-tools";
  td.append(header, body);
  const key = field.name;
  function sync() {
    input.value = parts.join("\n");
    input.dispatchEvent(new Event("input", { bubbles: true }));
  }
  function draw() {
    body.hidden = soapFolded.has(key);
    const toggle = soapButton(parts.length.toLocaleString("fa") + " مقدار", field.element, () => {
      toggleSoapField(key, toggle, () => {
        draw();
        return header.querySelector("[aria-expanded]");
      });
    });
    toggle.prepend(iconElement("chevron"));
    toggle.setAttribute("aria-expanded", String(!body.hidden));
    const add = soapButton("＋ مقدار", "افزودن مقدار " + key, () => {
      parts.push("");
      sync();
      soapFolded.delete(key);
      draw();
      body.lastElementChild.firstChild.focus();
    });
    add.disabled = input.disabled;
    header.replaceChildren(toggle, add);
    body.replaceChildren();
    parts.forEach((value, i) => {
      const line = document.createElement("div");
      line.className = "soap-tools";
      const box = document.createElement("input");
      box.type = "text";
      box.dir = "ltr";
      box.disabled = input.disabled;
      box.placeholder = input.disabled ? input.placeholder : "مقدار " + (i + 1).toLocaleString("fa");
      box.setAttribute("aria-label", key + " " + (i + 1));
      box.value = value;
      box.oninput = () => { parts[i] = box.value; sync(); };
      box.onpaste = event => {
        const items = event.clipboardData.getData("text").split(/[,;،\n]+/).map(x => x.trim()).filter(Boolean);
        if (items.length < 2) return;
        event.preventDefault();
        parts.splice(i, 1, ...items);
        sync();
        draw();
      };
      line.append(box);
      if (parts.length > 1) line.append(soapDeleteButton("حذف مقدار " + (i + 1), () => {
        parts.splice(i, 1);
        sync();
        draw();
      }));
      body.append(line);
    });
  }
  input.addEventListener("listmode", draw);
  draw();
}

function openMapping(operation, prefill) {
  refreshHelpCard();
  state.profileDirty = false;
  const constants = prefill ? prefill.constants : {};
  state.draftHeaders = prefill && prefill.headers ? prefill.headers.map((item) => ({ ...item })) : [];
  renderDraftHeaders();
  soapFolded.clear();
  state.fields = soapFields(operation, constants);
  el("mappingCard").hidden = false;
  renderMapping();
  loadParamLabels(operation);  // the Persian names come from the method help; the table fills in when they arrive
  syncManualForm();
  renderServices();
}

/* a value typed in the table makes the parameter a constant; an empty value means the form or the Excel file gives it */
function isConstant(field) {
  return !field.complex && field.constant.trim() !== "";
}

function isChildConstant(child) {
  return !child.complex && child.constant.trim() !== "";
}

/* a change to the parameter table makes the saved draft stale: the next run builds it again */
function markMappingChanged() {
  state.profile = null;
  state.profileDirty = true;
  syncManualForm();
  refreshButtons(state.lastStatus || IDLE_STATUS);  // bulk mode depends on how many inputs come from the form
}

// a field that may repeat (a list) takes several values: one for each line, or separated by commas
function listLabel(field) {
  return field.array ? `${field.xsd_type} (لیست)` : field.xsd_type;
}

// "if there is no value": nothing is sent (the default), an empty element <Name></Name>, or a nil element
// <Name xsi:nil="true"/>. A service may treat a missing element differently from an empty one or a null one.
const EMPTY_MARK = "{{EMPTY}}";
const NULL_MARK = "{{NULL}}";
const EMPTY_CHOICES = [["", "ارسال نشود"], [EMPTY_MARK, "خالی (<Name></Name>)"], [NULL_MARK, "null (xsi:nil)"]];

function isMark(value) {
  return value === EMPTY_MARK || value === NULL_MARK;
}

// what the empty box says: by hand an empty field is not sent; with a file the Excel cell fills it
function valuePlaceholder(field) {
  const rest = state.mode === "bulk" ? "خالی: از فایل اکسل" : "خالی: ارسال نمی‌شود";
  return field.array ? `چند مقدار: هر مقدار در یک خط یا با ویرگول جدا شود؛ ${rest}` : rest;
}

function emptyChoiceCell(field, input) {
  const td = document.createElement("td");
  td.className = "empty-choice";
  const select = document.createElement("select");
  select.setAttribute("aria-label", `اگر ${field.element} مقدار ندارد`);
  select.title = "وقتی مقداری وارد نشده: فیلد ارسال نشود، یا خالی یا null ارسال شود. مقدار تایپ‌شده همیشه همان‌طور که هست ارسال می‌شود.";
  for (const [value, text] of EMPTY_CHOICES) select.append(new Option(text, value));
  const sync = () => {
    const mark = isMark(field.constant);
    select.value = mark ? field.constant : "";
    select.disabled = !mark && input.value.trim() !== "";
    input.disabled = mark;
    input.placeholder = !mark
      ? valuePlaceholder(field)
      : field.constant === NULL_MARK ? "null ارسال می‌شود" : "خالی ارسال می‌شود";
    if (mark) input.value = "";

  };
  select.addEventListener("change", () => {
    const wasConstant = field.constant.trim() !== "";
    field.constant = select.value;
    sync();
    if (field.array) input.dispatchEvent(new Event("listmode"));
    state.profile = null;
    state.profileDirty = true;
    if (wasConstant !== (field.constant.trim() !== "")) markMappingChanged();
    refreshFormProfileDirty();
  });
  input.addEventListener("input", sync);  // a typed value is sent as it is, so the choice is off while there is one
  sync();
  td.append(select);
  if (typeof HTMLElement.prototype.showPopover === "function") {
    buildSelectCombo(select, { floating: true });
  }
  return td;
}

function valueInput(field) {
  const input = document.createElement(field.array ? "textarea" : "input");
  if (field.array) {
    input.rows = 2;
  } else {
    input.type = "text";
  }
  input.placeholder = valuePlaceholder(field);
  input.dir = "ltr";
  return input;
}

/* the Persian name of a parameter: the same name the method help keeps, so a change here shows in the help and back */
function paramLabelCell(key, item) {
  const td = document.createElement("td");
  td.className = "param-label-cell";
  const input = document.createElement("input");
  input.type = "text";
  input.className = "param-label";
  input.dir = "auto";
  input.maxLength = 200;
  input.value = item.label || "";
  input.placeholder = "نام فارسی";
  input.dataset.helpLabel = key;
  input.setAttribute("aria-label", `نام فارسی ${key}`);
  td.append(input);
  return td;
}

const hiddenSoapParams = new Map();

function renderMapping() {
  const visibilityKey = `soaplab.hiddenParams:${JSON.stringify([el("endpoint").value.trim(), state.currentOp?.name])}`;
  if (!hiddenSoapParams.has(visibilityKey)) {
    let saved = [];
    try { saved = JSON.parse(localStorage.getItem(visibilityKey) || "[]"); } catch (_error) {}
    hiddenSoapParams.set(visibilityKey, new Set(Array.isArray(saved) ? saved : []));
  }
  const hidden = hiddenSoapParams.get(visibilityKey);
  const showHidden = el("showHiddenSoapParams").getAttribute("aria-pressed") === "true";
  function mappingRow(key, hiddenByParent, ...cells) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn soap-eye";
    const isHidden = hidden.has(key);
    button.title = isHidden ? "بازگردانی فیلد" : "مخفی کردن فیلد";
    button.setAttribute("aria-label", `${button.title}: ${key}`);
    button.append(iconElement(isHidden ? "eyeOff" : "eye"));
    button.addEventListener("click", () => {
      if (!hidden.delete(key)) hidden.add(key);
      try { localStorage.setItem(visibilityKey, JSON.stringify([...hidden])); } catch (_error) {}
      renderMapping();
    });
    const action = document.createElement("td");
    action.append(button);
    const row = tableRow(...cells, action);
    row.hidden = !showHidden && (hiddenByParent || hidden.has(key));
    return row;
  }
  el("mappingBody").replaceChildren(
    // Preserve the WSDL order regardless of labels and entered values.
    ...state.fields.flatMap((field, index) => {
      const name = cell(field.element, "name");
      const type = cell(field.complex ? (field.array ? "پیچیده/لیست" : "پیچیده") : listLabel(field), "type");
      if (field.complex) {
        const rows = [];
        // Frame only visible rows so collapsing or hiding the last field closes the border.
        let previous, previousList;
        function frame(row, group, number) {
          if (row.hidden) return;
          let list;
          // The nearest list sets the tint. The outermost list owns one continuous frame.
          for (let owner = group; owner; owner = owner.parent) {
            if (owner.array && number) {
              if (!list) row.dataset.item = number % 2 ? "odd" : "even";
              list = owner;
            }
            number = owner.number;
          }
          if (list !== previousList) {
            if (previousList) previous.classList.add("soap-item-end");
            if (list) row.classList.add("soap-item-start");
            previousList = list;
          }
          const depth = group.depth || 0;
          row.dataset.level = depth;
          if (previous && (row.classList.contains("soap-group") || previous.dataset.level !== row.dataset.level)) {
            previous.classList.add("soap-end");
          }
          previous = row;
        }
        const addButtons = new Map();
        function groupRow(group, title, kind, invisible, foldedParent = false) {
          const folded = soapFolded.has(group.name);
          const toggle = soapButton(group.element, group.name, () => {
            toggleSoapField(group.name, toggle, () => {
              renderMapping();
              const current = [...el("mappingBody").querySelectorAll("tr.soap-group")]
                .find(item => item.dataset.group === group.name);
              return current?.querySelector("[aria-expanded]");
            });
          });
          const caption = document.createElement("bdi");
          caption.className = "soap-group-caption";
          caption.textContent = group.element;
          toggle.replaceChildren(iconElement("chevron"), caption);
          toggle.setAttribute("aria-expanded", String(!folded));
          title.replaceChildren(toggle);
          const tools = cell("", "soap-actions");
          if (group.array && !group.hasInputs) {
            tools.textContent = "فیلد قابل ورود در ساختار دریافتی پیدا نشد";
            tools.classList.add("muted");
          } else if (group.array) {
            const add = soapButton("＋ افزودن ردیف", "افزودن ردیف " + group.name, () => changeSoapRows(group));
            add.disabled = group.count >= 999;
            add.classList.add("soap-add-row");
            addButtons.set(group, add);
            tools.append(add);
          }
          if (group.array && group.hasInputs) {
            const count = document.createElement("span");
            count.className = "soap-list-count";
            count.textContent = group.count.toLocaleString("fa") + " ردیف";
            toggle.append(count);
            toggle.setAttribute("aria-label", group.name + "، " + count.textContent);
          }
          const row = mappingRow(group.name, invisible, title, cell(""), kind, tools, cell(""));
          row.classList.add("soap-group");
          if (group.array) row.classList.add("soap-list");
          if (foldedParent) row.hidden = true;
          // Include the header in the frame even when its rows are collapsed.
          frame(row, group, group.array ? 1 : undefined);
          row.dataset.group = group.name;
          rows.push(row);
        }
        groupRow(field, name, type, false);
        const seen = new Set();
        field.children.forEach((child, childIndex) => {
          let hiddenByParent = false, foldedParent = false;
          for (let ancestor = child.parent; ancestor; ancestor = ancestor.parent) {
            if (soapFolded.has(ancestor.name)) foldedParent = true;
            if (hidden.has(ancestor.name)) hiddenByParent = true;
          }
          const group = child.parent;
          const n = child.number;
          const id = group.name + "." + n;
          if (group.array && group.hasInputs && !seen.has(id)) {
            seen.add(id);
            const bar = cell("", "soap-bar");

            bar.colSpan = 5;
            const label = "ردیف " + n.toLocaleString("fa");
            const badge = document.createElement("span");
            badge.className = "soap-item-number";
            badge.textContent = label;
            const fieldName = document.createElement("bdi");
            fieldName.className = "soap-item-field";
            fieldName.textContent = group.element;
            fieldName.title = group.name;
            const header = document.createElement("div");
            header.className = "soap-row-header";
            const identity = document.createElement("div");
            identity.className = "soap-row-identity";
            identity.append(badge, fieldName);
            header.append(identity);
            bar.append(header);
            const actions = cell("", "soap-row-actions");
            const row = tableRow(bar, actions);
            row.classList.add("soap-row-title");
            row.dataset.group = id;
            row.hidden = foldedParent || (hiddenByParent && !showHidden);
            if (!row.hidden && n > 1 && n === group.count) {
              header.append(addButtons.get(group));
            }
            if (group.count > 1) actions.append(soapDeleteButton("حذف " + label + " از " + group.element, () => changeSoapRows(group, n)));
            frame(row, group, n);
            rows.push(row);
          }
          const childName = cell(child.element, "name child-name");
          const childType = cell(child.complex ? (child.array ? "لیست" : "آبجکت") : listLabel(child), "type");
          if (child.complex) {
            groupRow(child, childName, childType, hiddenByParent, foldedParent);
            return;
          }
          const childValueCell = document.createElement("td");
          childValueCell.className = "constant";
          const childInput = valueInput(child);
          childInput.value = isMark(child.constant) ? "" : child.constant;
          childInput.dataset.child = `${index}:${childIndex}`;
          childInput.setAttribute("aria-label", `مقدار ثابت ${child.name}`);
          childInput.dataset.name = child.element;
          childInput.dataset.column = child.name;
          childValueCell.append(childInput);
          checkConstantInput(childInput, child.element);
          rows.push(mappingRow(child.name, hiddenByParent, childName, paramLabelCell(child.schema, child), childType, childValueCell, emptyChoiceCell(child, childInput)));
          if (foldedParent) rows.at(-1).hidden = true;
          frame(rows.at(-1), group, n);
          if (child.array) simpleSoapList(child, childInput, childValueCell);
        });
        previous?.classList.add("soap-end");
        if (previousList) previous.classList.add("soap-item-end");
        return rows.flatMap(row => {
          if (!row.classList.contains("soap-item-start")) return [row];
          const gap = cell("", "soap-gap");
          gap.colSpan = 6;
          const spacer = tableRow(gap);
          spacer.setAttribute("aria-hidden", "true");
          return [spacer, row];
        });
      }
      const valueCell = document.createElement("td");
      valueCell.className = "constant";
      const input = valueInput(field);
      input.value = isMark(field.constant) ? "" : field.constant;
      input.dataset.index = String(index);
      input.setAttribute("aria-label", `مقدار ثابت ${field.element}`);
      input.dataset.name = field.element;
      input.dataset.column = field.element;
      valueCell.append(input);
      checkConstantInput(input, field.element);
      const choice = emptyChoiceCell(field, input);
      if (field.array) simpleSoapList(field, input, valueCell);
      return [mappingRow(field.element, false, name, paramLabelCell(field.element, field), type, valueCell, choice)];
    }),
  );
}

/* every parameter that has a Persian name box: a field of the table, or a leaf inside an object (the rows are flat) */
function eachParam(callback) {
  for (const field of state.fields) {
    if (field.complex) {
      for (const child of field.children || []) {
        if (!child.complex) callback(child.schema, child);
      }
    } else {
      callback(field.element, field);
    }
  }
}

// the names of the method help, read when a method is opened: a name typed in the help shows here at once
async function loadParamLabels(operation) {
  let labels;
  try {
    const query = new URLSearchParams({ endpoint: el("endpoint").value.trim(), operation: operation.name }).toString();
    const data = await readJson(await fetch(`/api/help?${query}`, { cache: "no-store" }));
    labels = new Map(data.inputs.map((item) => [item.name, item.label || ""]));
  } catch (error) {
    return;  // the help has no source for this method yet: the names stay empty and can be typed here
  }
  if (state.currentOp !== operation) return;  // another method was opened while this one was read
  applyParamLabels(labels);
}

// labels: a Map from the parameter name to its Persian name; a name that is not in it keeps what it has
function applyParamLabels(labels) {
  eachParam((key, item) => {
    if (labels.has(key)) item.label = labels.get(key);
  });
  for (const input of el("mappingBody").querySelectorAll("input[data-help-label]")) {
    const key = input.dataset.helpLabel;
    // a box the user is typing in is left alone
    if (labels.has(key) && input !== document.activeElement) input.value = labels.get(key);
  }
}

// a name typed in the table is saved in the method help; the help editor, when it is open, shows the same name
async function onParamLabelChange(event) {
  const input = event.target;
  if (input.dataset.helpLabel === undefined || !state.currentOp) return;
  const key = input.dataset.helpLabel;
  const label = input.value.trim();
  const operation = state.currentOp;
  eachParam((name, item) => {
    if (name === key) item.label = label;
  });
  try {
    await postJson("/api/help/label", {
      endpoint: el("endpoint").value.trim(),
      operation: operation.name,
      name: key,
      label,
    });
    setHelpEditorLabel(key, label);
    notify("نام فارسی ذخیره شد");
  } catch (error) {
    showMessage(error.message);
  }
}

function setHelpEditorLabel(key, label) {
  for (const row of el("helpInputs").querySelectorAll("tr")) {
    if (row.dataset.name === key && !row.classList.contains("help-parent")) {
      row.querySelector(".help-label").value = label;
    }
  }
}

function onMappingInput(event) {
  const target = event.target;
  if (target.dataset.name !== undefined) checkConstantInput(target, target.dataset.name);
  if (target.dataset.child !== undefined) {
    const indexes = target.dataset.child.split(":").map(Number);
    const [parentIndex, rowIndex, childIndex] = indexes.length === 3 ? indexes : [indexes[0], null, indexes[1]];
    const child = state.fields[parentIndex].children[childIndex];
    const field = state.fields[parentIndex];
    const previous = child.constant;
    child.constant = target.value;
    state.profile = null;
    state.profileDirty = true;
    if ((previous.trim() !== "") !== (target.value.trim() !== "")) markMappingChanged();
    return;
  }
  if (target.dataset.index === undefined) return;
  const field = state.fields[Number(target.dataset.index)];
  const wasConstant = isConstant(field);
  field.constant = target.value;
  state.profile = null;
  state.profileDirty = true;
  // the form and the bulk button change only when a value appears or disappears
  if (wasConstant !== isConstant(field)) markMappingChanged();
}

function collectConstants() {
  const constants = {};
  for (const field of state.fields) {
    if (isConstant(field)) constants[field.element] = field.constant.trim();
    for (const child of field.children || []) {
      if (isChildConstant(child)) constants[child.name] = child.constant.trim();
    }
  }
  for (const field of state.fields) {
    for (const group of [field, ...field.children]) {
      if (group.count > 1) constants["@" + group.name] = String(group.count);
    }
  }
  return constants;
}

function renderDraftHeaders() {
  el("draftHeaderRows").replaceChildren(
    ...state.draftHeaders.map((header, index) => {
      const row = document.createElement("div");
      row.className = "header-row";

      const name = document.createElement("input");
      name.type = "text";
      name.dir = "ltr";
      name.placeholder = "نام هدر";
      name.value = header.name;
      name.addEventListener("input", () => { state.draftHeaders[index].name = name.value; state.profileDirty = true; });

      const value = document.createElement("input");
      value.type = "text";
      value.dir = "ltr";
      value.placeholder = "مقدار";
      value.value = header.value;
      value.addEventListener("input", () => { state.draftHeaders[index].value = value.value; state.profileDirty = true; });

      const secretLabel = document.createElement("label");
      secretLabel.className = "check";
      const secret = document.createElement("input");
      secret.type = "checkbox";
      secret.checked = header.secret;
      secret.addEventListener("change", () => { state.draftHeaders[index].secret = secret.checked; state.profileDirty = true; });
      secretLabel.append(secret, " مقدار پنهان");

      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "btn btn-outline btn-small";
      remove.textContent = "حذف";
      remove.addEventListener("click", () => {
        state.draftHeaders.splice(index, 1);
        renderDraftHeaders();
      });

      row.append(name, value, secretLabel, remove);
      return row;
    }),
  );
}

function collectDraftHeaders() {
  return state.draftHeaders
    .filter((header) => header.name.trim())
    .map((header) => ({ name: header.name.trim(), value: header.value, secret: header.secret }));
}

function requireDiscoveredEndpoint() {
  if (el("endpoint").value.trim() !== state.discoveredEndpoint) {
    throw new Error("آدرس سرویس تغییر کرده است. ابتدا «دریافت متدها» را بزنید.");
  }
}

async function ensureProfile(save = false) {
  requireDiscoveredEndpoint();
  if (state.profile && !state.profileDirty && !save) return state.profile;
  const operation = state.currentOp;
  const endpoint = el("endpoint").value.trim();
  if (!operation || !endpoint) {
    throw new Error("ابتدا آدرس سرویس را وارد کنید و متد را انتخاب کنید");
  }
  const title = operation.display_name;
  const summary = await postJson("/api/draft", {
    endpoint,
    operation: operation.name,
    title,
    constants: collectConstants(),
    save,
    transport: {
      type: el("authType").value === "http_basic" ? "http_basic" : "none",
      username: el("transportUser").value.trim(),
      password: el("transportPassword").value,
    },
    headers: collectDraftHeaders(),
    service_username: "",
    service_password: "",
    bundle_id: state.bundleId,
  });
  state.bundleId = summary.bundle_id;
  state.profiles.set(summary.id, summary);
  operation.profile_id = summary.id;
  operation.display_name = summary.title;
  el("methodInput").value = summary.title;
  setRenameMode(false);
  applyProfile(summary, collectDraftHeaders());
  return state.profile;
}

/* ----- run mode: manual or bulk ----- */

function applyProfile(profile, headers) {
  state.profile = profile;
  state.profileDirty = false;
  state.uploadedProfileId = null;
  state.validRows = 0;
  renderRuntimeHeaders(headers || profile.headers);
  el("previewSummary").textContent = "";
  el("previewBody").replaceChildren();
  showFileState("dropzone", "fileInput", "fileName");
  syncManualForm();
  refreshButtons(state.lastStatus || IDLE_STATUS);
}

// every parameter of the method, typed in the table or not: the sample file has a column for each
function parameterCount() {
  let count = 0;
  for (const field of state.fields) {
    count += field.complex ? (field.children || []).filter((child) => !child.complex).length : 1;
  }
  return count;
}

// the form asks for exactly what the table leaves open: a top-level field without a constant, or a simple field
// inside an object without a constant (its column name is the dotted name the table shows)
// an Excel run takes every parameter from the file, including the ones fixed in the table (those are not used there)
function fieldColumns() {
  const columns = [];
  for (const field of state.fields) {
    if (field.complex) {
      for (const child of field.children || []) {
        if (!child.complex) columns.push(columnOf(child.element, child.name, child.required, child.xsd_type, child.array));
      }
    } else {
      columns.push(columnOf(field.element, field.element, field.required, field.xsd_type, field.array));
    }
  }
  return columns;
}

function columnOf(element, name, required, xsdType, array = false) {
  return {
    name,
    required,
    type: array
      ? "text"  // several values in one cell are checked one by one when the request is made
      : element.toLowerCase().includes("national")
        ? "national_code"
        : INTEGER_XSD.has(xsdType) ? "positive_integer" : "text",
  };
}

function currentColumns() {
  return fieldColumns();
}

function syncManualForm() {
  const columns = currentColumns();
  const names = columns.map((column) => column.name);
  renderHead(el("previewHead"), names, ["ردیف فایل", ...names, "وضعیت", "توضیح"]);
}

function renderHead(thead, columns, labels) {
  const cells = labels.map((label) => {
    const th = document.createElement("th");
    th.textContent = label;
    return th;
  });
  thead.replaceChildren(tableRow(...cells));
}

function constantProblem(name, value) {
  if (!/national/i.test(name)) return "";
  // a list may hold several codes: each one is checked
  const parts = value.split(/[,;\u060c\n]+/).map((part) => part.trim()).filter((part) => part !== "");
  return parts.some((part) => !/^\d{10,11}$/.test(part)) ? "کدملی باید ۱۰ یا ۱۱ رقم باشد" : "";
}

function checkConstantInput(input, name) {
  clearManualFieldError(input);
  const problem = constantProblem(name, input.value);
  if (problem) markManualField(input, problem);
}

// a run is not sent while a constant in the table is marked as wrong
function hasInvalidConstant() {
  return el("mappingBody").querySelector(".field-error") !== null;
}

function markManualField(input, message) {
  input.classList.add("field-error");
  input.setAttribute("aria-invalid", "true");
  let note = input.parentElement.querySelector(".field-error-note");
  if (!note) {
    note = document.createElement("span");
    note.className = "field-error-note";
    input.parentElement.append(note);
  }
  note.textContent = message;
}

function clearManualFieldError(input) {
  input.classList.remove("field-error");
  input.removeAttribute("aria-invalid");
  const note = input.parentElement.querySelector(".field-error-note");
  if (note) note.remove();
}

// the server reported a bad row: the parameter table cell of that column is marked
function highlightManualError(error) {
  if (!error.field) return;
  const input = [...el("mappingBody").querySelectorAll("input[data-column]")]
    .find((item) => item.dataset.column === error.field);
  if (input) markManualField(input, error.message);
}

// waiting for a service: a card over the page with a ring, the time that has passed, and a thin bar on top of the
// window that stays while the card is hidden, so it is always clear that an answer is still awaited
function showLoader(title, options = {}) {
  el("loaderTitle").textContent = title;
  state.loaderStop = options.onStop || null;
  el("loaderStop").hidden = !state.loaderStop;
  const started = Date.now();
  const tick = () => {
    const seconds = Math.floor((Date.now() - started) / 1000);
    el("loaderTime").textContent = seconds < 60
      ? `${seconds} ثانیه`
      : `${Math.floor(seconds / 60)} دقیقه و ${seconds % 60} ثانیه`;
  };
  tick();
  el("callOverlay").hidden = false;
  el("callTopbar").hidden = false;
  document.body.classList.add("is-calling");
  clearInterval(state.loaderTimer);
  state.loaderTimer = setInterval(tick, 500);
}
function hideLoader() {
  clearInterval(state.loaderTimer);
  state.loaderTimer = null;
  state.loaderStop = null;
  el("callOverlay").hidden = true;
  el("callTopbar").hidden = true;
  document.body.classList.remove("is-calling");
}

/* waits until the service has answered every row, keeping the loader visible */
async function waitForRun(title) {
  showTab("soap", "result");
  showLoader(title, { onStop: stopRun });
  try {
    await refreshStatus();  // one read so the state is current; the single poll loop keeps it current after that
    // no time limit: the loader stays while the server reports the run as running (a long batch is still running)
    while (state.lastStatus && state.lastStatus.status === "running") {
      await new Promise((resolve) => setTimeout(resolve, 400));  // reads only the stored state: no extra request
      if (state.pollTimer === null) ensurePolling();  // a failed poll is restarted, not left to stall the wait
    }
  } finally {
    hideLoader();
  }
}

async function manualSubmit() {
  if (hasInvalidConstant()) {
    showMessage("مقدار نادرست در جدول پارامترها را اصلاح کنید");
    return;
  }
  const endpoint = el("endpoint").value.trim();
  if (!endpoint) {
    showMessage("آدرس endpoint سرویس را وارد کنید");
    return;
  }
  const profile = await ensureProfile(true);  // the table values are saved with the method, so a repeated test can send them
  const values = {};  // nothing else is typed for a manual call: the table holds every value
  showMessage("");
  state.responseCache.clear();
  state.openIndexes.clear();
  autosaveFormProfile();
  try {
    await postJson("/api/manual", {
      ...servicePayload(),
      profile: profile.id,
      values,
    });
  } catch (error) {
    highlightManualError(error);  // the field at fault is marked; the message still shows as before
    throw error;
  }
  refreshServices();
  state.uploadedProfileId = null;
  ensurePolling();
  await refreshStatus();
  await waitForRun("در حال فراخوانی سرویس");
}

async function upload() {
  const file = el("fileInput").files[0];
  if (!file) {
    showMessage("ابتدا یک فایل اکسل انتخاب کنید");
    return;
  }
  if (hasInvalidConstant()) {
    showMessage("مقدار نادرست در جدول پارامترها را اصلاح کنید");
    return;
  }
  const profile = await ensureProfile();
  showMessage("");
  const response = await fetch(`/api/upload?profile=${encodeURIComponent(profile.id)}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  });
  const data = await readJson(response);
  state.uploadedProfileId = profile.id;
  renderPreview(data);
  await refreshStatus();
  if (data.valid > 0) notify(`${data.valid} ردیف آماده‌ی ارسال است`);
  else showMessage("هیچ ردیف معتبری برای ارسال پیدا نشد. خطاها را در پیش‌نمایش ببینید.");
}

/* the file frame shows whether a file is only chosen, or uploaded and checked */
const DROP_EMPTY = "فایل اکسل (xlsx) را اینجا رها کنید یا انتخاب کنید";

function showFileState(zoneId, inputId, nameId, data = null) {
  const zone = el(zoneId);
  const file = el(inputId).files[0];
  const loaded = Boolean(file && data && data.valid > 0);
  const warn = Boolean(file && data && data.valid === 0);
  zone.classList.toggle("has-file", Boolean(file));
  zone.classList.toggle("is-loaded", loaded);
  zone.classList.toggle("is-warn", warn);
  zone.querySelector(".icon").dataset.icon = loaded ? "check" : "upload";
  applyIcons();
  let text = DROP_EMPTY;
  if (file && !data) text = `${file.name} — فایل انتخاب شد`;
  if (loaded) text = `${file.name} — بارگذاری شد، ${data.valid} ردیف آماده`;
  if (warn) text = `${file.name} — ردیف معتبری پیدا نشد`;
  el(nameId).textContent = text;
}

/* the call button beside the file follows the state of the main start button */
function mirrorStartButton(copyId, mainId, task) {
  const copy = el(copyId);
  const main = el(mainId);
  const sync = () => setDisabled(copy, main.disabled);
  new MutationObserver(sync).observe(main, { attributes: true, attributeFilter: ["disabled"] });
  copy.addEventListener("click", () => busy(copy, task).then(sync));
  sync();
}

function renderPreview(data) {
  showFileState("dropzone", "fileInput", "fileName", data);
  state.validRows = data.valid;
  let summary = `تعداد ردیف‌ها: ${data.total} | آماده ارسال: ${data.valid} | دارای خطا: ${data.invalid}`;
  if (data.truncated) summary += ` | نمایش ${data.rows.length} ردیف اول`;
  el("previewSummary").textContent = summary;
  renderHead(el("previewHead"), data.columns, ["ردیف فایل", ...data.columns, "وضعیت", "توضیح"]);
  el("previewBody").replaceChildren(
    ...data.rows.map((item) =>
      tableRow(
        cell(item.line),
        ...data.columns.map((name) => cell(item.values[name], "ltr")),
        cell(item.ok ? "آماده" : "خطا", item.ok ? "succeeded" : "failed"),
        cell(item.message),
      ),
    ),
  );
}

async function startBulk() {
  requireDiscoveredEndpoint();
  const profile = state.profile;
  if (!profile || state.uploadedProfileId !== profile.id) {
    showMessage("ابتدا فایل را برای این متد بارگذاری کنید");
    return;
  }
  if (!el("endpoint").value.trim()) {
    showMessage("آدرس endpoint سرویس را وارد کنید");
    return;
  }
  const confirmed = await confirmDialog(
    `${state.validRows} ردیف به متد «${profile.title}» ارسال می‌شود.\n\n` +
    "هر ردیف یک‌بار فراخوانی می‌شود. اگر سرویس با هر فراخوانی تغییری ایجاد می‌کند، " +
    "ارسال دوباره همین فایل آن تغییر را دوباره ایجاد می‌کند.",
    { title: "شروع ارسال دسته‌ای؟", okText: "شروع ارسال" },
  );
  if (!confirmed) return;

  showMessage("");
  state.responseCache.clear();
  state.openIndexes.clear();
  await postJson("/api/start", servicePayload());
  refreshServices();
  ensurePolling();
  await refreshStatus();
  await waitForRun("در حال ارسال دسته‌ای به سرویس");
}

function setMode(mode) {
  state.mode = mode;
  el("manualPanel").hidden = mode !== "manual";
  el("bulkPanel").hidden = mode !== "bulk";
  if (state.fields.length) renderMapping();  // the empty boxes say "not sent" by hand and "from the Excel file" with a file
  refreshButtons(state.lastStatus || IDLE_STATUS);
}

/* ----- results ----- */

/* ----- the section in view is marked with a coloured bar ----- */

const FOCUS_SECTIONS = ["settingsCard", "methodCard", "helpCard", "mappingCard", "modeBlock", "runCard"];
const FOCUS_GROUPS = {
  settingsCard: ["settingsCard"],
  methodCard: ["methodCard", "helpCard", "mappingCard"],
  helpCard: ["methodCard", "helpCard", "mappingCard"],
  mappingCard: ["methodCard", "helpCard", "mappingCard"],
  modeBlock: ["modeBlock"],
  runCard: ["runCard"],
};
let focusFrame = 0;

function scheduleSectionFocus() {
  if (focusFrame) return;
  focusFrame = requestAnimationFrame(() => {
    focusFrame = 0;
    updateSectionFocus();
  });
}

function updateSectionFocus() {
  const line = window.innerHeight * 0.4;
  const visible = FOCUS_SECTIONS.map((id) => el(id)).filter((node) => !node.hidden && node.getClientRects().length > 0);
  // the last visible section whose top has passed the line; before the first one, the first section
  let active = visible[0] || null;
  for (const node of visible) {
    if (node.getBoundingClientRect().top <= line) active = node;
  }
  // at the very bottom the last section cannot reach the line, so it is the one in view
  const atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
  if (atBottom && visible.length) active = visible[visible.length - 1];
  const focused = new Set(active ? FOCUS_GROUPS[active.id] : []);
  for (const id of FOCUS_SECTIONS) el(id).classList.toggle("is-focus", focused.has(id));
}

/* ----- sidebar tabs: called services and custom services; only the chosen tab is shown ----- */

function showSidebarTab(name) {
  state.sidebarTab = name;
  const tabs = { called: ["tabCalled", "panelCalled"], custom: ["tabCustom", "panelCustom"] };
  for (const [key, [tabId, panelId]] of Object.entries(tabs)) {
    const active = key === name;
    el(tabId).classList.toggle("is-active", active);
    el(tabId).setAttribute("aria-selected", String(active));
    el(panelId).hidden = !active;
  }
}

/* ----- sidebar: called services, with their settings and the latest inputs of each method (kept by the server) ----- */

async function refreshServices() {
  try {
    // both lists are needed for one redraw: request them together, not one after the other
    const [services, groups, restServices] = await Promise.all([
      fetch("/api/services?kind=soap", { cache: "no-store" }).then(readJson),
      fetch("/api/groups", { cache: "no-store" }).then(readJson),
      fetch("/api/rest/services", { cache: "no-store" }).then(readJson),
    ]);
    state.services = services.services;
    state.groups = groups.groups;
    state.rest.services = restServices.services;
  } catch (error) {
    showMessage(error.message);
  }
  renderServices();
  renderRestServices();
}

function hostOf(endpoint) {
  try {
    return new URL(endpoint).host || endpoint;
  } catch (_error) {
    return endpoint;
  }
}

/* open/closed state is kept in memory only, for this session */
function disclosure(key, defaultOpen, className, label, count) {
  const details = document.createElement("details");
  details.className = className;
  details.open = state.sidebarOpen.has(key) ? state.sidebarOpen.get(key) : defaultOpen;
  const summary = document.createElement("summary");
  const name = document.createElement("span");
  name.className = "group-name";
  name.textContent = label;
  name.title = label;
  const counter = document.createElement("span");
  counter.className = "group-count";
  counter.textContent = String(count);
  summary.append(iconElement("chevron"), name, counter);
  details.append(summary);
  details.addEventListener("toggle", () => state.sidebarOpen.set(key, details.open));
  return details;
}

function toggleSidebar() {
  setSidebarCollapsed(!document.querySelector(".app").classList.contains("sidebar-collapsed"));
}

// hides or shows the sidebar; the choice is remembered in this browser
function setSidebarCollapsed(collapsed) {
  document.querySelector(".app").classList.toggle("sidebar-collapsed", collapsed);
  const toggle = el("sidebarToggle");
  const label = collapsed ? "نمایش نوار کناری" : "بستن نوار کناری";
  toggle.setAttribute("aria-expanded", String(!collapsed));
  toggle.setAttribute("aria-label", label);
  toggle.title = label;
  try { localStorage.setItem("soaplab.sidebarCollapsed", collapsed ? "1" : "0"); } catch (_error) { /* storage can be blocked */ }
}

// the actions of the called services list, in the menu above the list
function sideToolbarItems() {
  const items = [{ label: "ایمپورت از فایل (فرمت برنامه و SoapUI)", icon: "download", onClick: () => el("importFile").click() }];
  if (state.services.length > 0) {
    items.push({ label: "پاک کردن همه سرویس‌ها", icon: "trash", danger: true, onClick: () => clearServices() });
  }
  return items;
}

// the sidebar of the SOAP page and of the REST page are one component with two settings: what a method row shows, what
// its menu holds, how it opens, and how it is deleted
const SIDEBAR_WORLDS = {
  soap: {
    key: "s",
    list: "servicesList",
    search: "sideSearch",
    collapseSingle: false,
    label: (service) => service.name,
    open: (service, method) => openSavedMethod(service, method),
    selectable: true,
    methodMenuLabel: "عملیات متد",
    methodMenu: (service, method, row) => [
      {
        label: isMethodSelected(service, method) ? "حذف از سرویس‌های منتخب" : "افزودن به سرویس‌های منتخب",
        icon: "star",
        onClick: () => toggleSelectedMethod(service, method),
      },
      { label: "ویرایش نام متد", icon: "edit", onClick: () => startMethodRename(row, service, method) },
      { label: "اکسپورت این متد (با رمزها)", icon: "upload", onClick: () => exportMethod(service, method) },
      { label: "حذف این متد از سرویس", icon: "trash", danger: true, onClick: () => deleteMethod("soap", service, method) },
    ],
    deleteUrl: "/api/services/method/delete",
    deleteTitle: "حذف متد",
    deleteText: (service, method) => `متد «${method.title}» از سرویس «${service.name}» حذف شود؟ پروفایل و فایل‌های پروفایل پاک نمی‌شوند.`,
    deleted: "متد از سرویس حذف شد",
    render: () => renderServices(),
  },
  rest: {
    key: "r",
    list: "restServicesList",
    search: "restSideSearch",
    collapseSingle: true,  // a service with one request is one row: the row is the request, with the verb
    label: (service) => restServiceDisplayName(service),
    open: (service, method) => openRestMethod(service, method),
    chip: (method) => method.verb || "GET",
    selectable: false,
    methodMenuLabel: "عملیات درخواست",
    methodMenu: (service, method) => [
      { label: "حذف این درخواست", icon: "trash", danger: true, onClick: () => deleteMethod("rest", service, method) },
    ],
    deleteUrl: "/api/rest/method/delete",
    deleteTitle: "حذف درخواست REST؟",
    deleteText: (service, method) => `درخواست «${method.title}» از سرویس «${service.name}» حذف شود؟`,
    deleted: "درخواست حذف شد.",
    render: () => renderRestServices(),
    afterDelete: (service, method) => {
      const editing = state.rest.editing;
      if (editing && editing.operation === method.operation && editing.endpoint === service.endpoint) restNewRequest();
    },
  },
};

function renderSidebars() {
  renderServices();
  renderRestServices();
}

function methodRow(world, service, method, currentName) {
  const config = SIDEBAR_WORLDS[world];
  const li = document.createElement("li");
  li.classList.add("with-action");
  const button = document.createElement("button");
  button.type = "button";
  button.className = config.chip ? "method-item rest-method-item" : "method-item";
  button.classList.toggle("is-current", method.operation === currentName);
  button.title = method.title;  // hover shows the full method name
  const title = document.createElement("span");
  title.className = "item-title";
  title.textContent = method.title;  // the row shows only the title; saved inputs are never previewed
  if (config.chip) {
    const verb = document.createElement("span");
    verb.className = "rest-verb-chip";
    verb.textContent = config.chip(method);
    button.append(verb);
  }
  button.append(title);
  button.addEventListener("click", () => config.open(service, method));
  li.append(button);
  attachMethodDrag(li, service, method, world);
  if (config.selectable && isMethodSelected(service, method)) {
    const mark = document.createElement("span");
    mark.className = "selected-mark";
    mark.textContent = "★";
    mark.title = "در سرویس‌های منتخب";
    title.before(mark);
  }
  li.append(menuButton(() => config.methodMenu(service, method, li), config.methodMenuLabel));
  return li;
}

function serviceBlock(world, service, currentName = null) {
  const config = SIDEBAR_WORLDS[world];
  const label = config.label(service);
  const single = config.collapseSingle && service.methods.length === 1;
  const block = disclosure(`${config.key}|${service.endpoint}`, true, "service-block", label, service.methods.length);
  block.dataset.endpoint = service.endpoint;  // the search box matches the address too
  block.title = label;  // hover shows the full name, never the address
  attachServiceDrop(block, service, world);

  const summary = block.querySelector("summary");
  const menu = [
    { label: "تغییر نام سرویس", icon: "edit", onClick: () => startRename(block, service) },
    ...(world === "soap"
      ? [{ label: "به‌روزرسانی سرویس", icon: "refresh", onClick: () => refreshService(service) }]
      : []),
    { label: "اکسپورت این سرویس", icon: "upload", onClick: () => exportService(service) },
    single
      ? { label: "حذف این درخواست", icon: "trash", danger: true, onClick: () => deleteMethod(world, service, service.methods[0]) }
      : { label: "حذف کل سرویس", icon: "trash", danger: true, onClick: () => deleteService(service, label) },
  ];
  summary.insertBefore(menuButton(() => menu, "عملیات سرویس"), summary.querySelector(".group-name"));

  if (single) {
    const method = service.methods[0];
    block.classList.add("is-single");
    summary.querySelector(".group-count").remove();
    const verb = document.createElement("span");
    verb.className = "rest-verb-chip";
    verb.textContent = config.chip(method);
    summary.querySelector(".group-name").after(verb);
    block.title = `${label} — ${method.title}`;
    summary.addEventListener("click", (event) => {
      if (event.target.closest(".row-menu-btn, input")) return;  // the menu and the rename field keep their own clicks
      event.preventDefault();
      config.open(service, method);
    });
    return block;
  }

  const list = document.createElement("ul");
  list.className = "method-list";
  for (const method of service.methods) list.append(methodRow(world, service, method, currentName));
  const body = document.createElement("div");
  body.className = "service-body";
  body.append(list);
  block.append(body);
  return block;
}

// the search box over a sidebar list hides the services and methods that do not match, and opens the ones that do
function applySideSearch(world) {
  const config = SIDEBAR_WORLDS[world];
  const query = el(config.search).value.trim().toLowerCase();
  for (const block of el(config.list).querySelectorAll(".service-block")) {
    const serviceMatches = !query
      || block.querySelector("summary").textContent.toLowerCase().includes(query)
      || (block.dataset.endpoint || "").toLowerCase().includes(query);
    let anyMethod = false;
    for (const row of block.querySelectorAll(".method-list li")) {
      const shown = !query || serviceMatches || row.textContent.toLowerCase().includes(query);
      row.hidden = !shown;
      anyMethod = anyMethod || shown;
    }
    block.hidden = !(serviceMatches || anyMethod);
    if (query && !block.hidden) block.open = true;
  }
}

async function renameService(endpoint, name) {
  try {
    await postJson("/api/services/rename", { endpoint, name });
    await refreshServices();
    notify("نام سرویس ذخیره شد");
  } catch (error) {
    showMessage(error.message);
    renderSidebars();
  }
}

// the name of a service becomes a field in its own row; Enter or leaving saves it, Escape keeps the old name
function startRename(block, service) {
  const name = block.querySelector(".group-name");
  block.querySelector("summary").querySelectorAll(".group-count, .row-menu-btn").forEach((node) => {
    node.style.display = "none";
  });
  const input = document.createElement("input");
  input.type = "text";
  input.className = "rename-input";
  input.value = service.name;
  input.maxLength = 100;
  input.setAttribute("aria-label", "نام سرویس");
  let finished = false;
  const finish = (save) => {
    if (finished) return;
    finished = true;
    const value = input.value.trim();
    if (save && value !== service.name) renameService(service.endpoint, value);
    else renderSidebars();
  };
  input.addEventListener("click", (event) => event.stopPropagation());
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      finish(true);
    } else if (event.key === "Escape") {
      event.preventDefault();
      finish(false);
    }
  });
  input.addEventListener("blur", () => finish(true));
  name.replaceWith(input);
  input.focus();
  input.select();
}

// the answer of a change in a sidebar holds both lists, so one world never shows the methods of the other
function applyServiceLists(data) {
  state.services = data.services;
  state.rest.services = data.rest_services;
}

async function deleteMethod(world, service, method) {
  const config = SIDEBAR_WORLDS[world];
  const ok = await confirmDialog(config.deleteText(service, method), { title: config.deleteTitle, okText: "حذف", danger: true });
  if (!ok) return;
  try {
    const data = await postJson(config.deleteUrl, { endpoint: service.endpoint, operation: method.operation });
    applyServiceLists(data);
    if (config.afterDelete) config.afterDelete(service, method);
  } catch (error) {
    showMessage(error.message);
    return;
  }
  config.render();
  notify(config.deleted);
}

function renderServices() {
  if (!el("viewDashboard").hidden) {
    renderDashboardPickers();
    renderSchedPicker();
  }
  el("servicesEmpty").hidden = state.services.length > 0;
  const currentEndpoint = el("endpoint").value.trim();
  const currentName = state.currentOp ? state.currentOp.name : "";
  el("servicesList").replaceChildren(
    ...state.services.map((service) =>
      serviceBlock("soap", service, service.endpoint === currentEndpoint ? currentName : null),
    ),
  );
  applySideSearch("soap");
  applyServiceAccents(el("servicesList"));
  renderGroups();
}

/* the name becomes a field in the same row; Enter or leaving the field saves, Escape cancels */
// the star puts a method into the selected services, which are kept as the group with this name
const SELECTED_GROUP_NAME = "منتخب";

function selectedGroup() {
  return state.groups.find((group) => group.name === SELECTED_GROUP_NAME) || null;
}

function isMethodSelected(service, method) {
  const group = selectedGroup();
  return !!group && group.items.some((item) => item.endpoint === service.endpoint && item.operation === method.operation);
}

async function toggleSelectedMethod(service, method) {
  const group = selectedGroup();
  const items = group ? group.items.map((item) => ({ endpoint: item.endpoint, operation: item.operation })) : [];
  const index = items.findIndex((item) => item.endpoint === service.endpoint && item.operation === method.operation);
  if (index >= 0) {
    items.splice(index, 1);
  } else {
    items.push({ endpoint: service.endpoint, operation: method.operation });
  }
  try {
    const data = await postJson("/api/groups/save", { id: group ? group.id : "", name: SELECTED_GROUP_NAME, items });
    state.groups = data.groups;
    renderServices();
    notify(index >= 0 ? "از سرویس‌های منتخب حذف شد" : "به سرویس‌های منتخب اضافه شد");
  } catch (error) {
    showMessage(error.message);
  }
}

// the name shown for the method becomes an input in its row: Enter saves, Escape cancels
function startMethodRename(row, service, method) {
  const button = row.querySelector(".method-item");
  if (!button) return;
  const input = document.createElement("input");
  input.type = "text";
  input.className = "method-rename-input";
  input.maxLength = 80;
  input.value = method.title;
  input.setAttribute("aria-label", "نام متد");
  button.replaceWith(input);
  input.focus();
  input.select();
  let finished = false;
  const finish = async (save) => {
    if (finished) return;
    finished = true;
    const title = input.value.trim();
    if (!save || !title || title === method.title) {
      renderServices();
      return;
    }
    try {
      const data = await postJson("/api/services/method/rename", { endpoint: service.endpoint, operation: method.operation, title });
      applyServiceLists(data);
      renderSidebars();
      notify("نام متد تغییر کرد");
    } catch (error) {
      showMessage(error.message);
      renderServices();
    }
  };
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") finish(true);
    if (event.key === "Escape") finish(false);
  });
  input.addEventListener("blur", () => finish(true));
}

async function deleteService(service, label) {
  const count = service.methods.length;
  const ok = await confirmDialog(
    `سرویس «${label}» با ${count} متدِ ذخیره‌شده‌اش حذف شود؟ پروفایل‌ها، تاریخچه‌ی تست و فایل‌های راهنما پاک نمی‌شوند.`,
    { title: "حذف کل سرویس", okText: "حذف سرویس", danger: true },
  );
  if (!ok) return;
  try {
    await postJson("/api/services/delete", { endpoint: service.endpoint });
    const editing = state.rest.editing;
    if (editing && editing.endpoint === service.endpoint) restNewRequest();
    await refreshServices();  // the selected services (groups) are read again too
    notify("سرویس حذف شد");
  } catch (error) {
    showMessage(error.message);
  }
}

/* ----- drag and drop of methods in the sidebar -----
   A method can be dropped before another method (same service or, for REST, another service) or on a service to
   go to its end. SOAP methods stay in their own service: their connection settings and profile belong to it. */

let sideDrag = null;  // { service, method, world } while a method is being dragged

function dropAllowed(target, world) {
  if (!sideDrag || sideDrag.world !== world) return false;
  return world === "rest" || sideDrag.service.endpoint === target.endpoint;
}

function clearDropMarks() {
  for (const node of document.querySelectorAll(".drop-before, .drop-after, .drop-target, .is-dragging")) {
    node.classList.remove("drop-before", "drop-after", "drop-target", "is-dragging");
  }
  for (const block of document.querySelectorAll(".service-block")) {
    if (block._openTimer) { clearTimeout(block._openTimer); block._openTimer = null; }
  }
}

function attachMethodDrag(row, service, method, world) {
  row.draggable = true;
  row.classList.add("is-draggable");
  row.dataset.operation = method.operation;
  row.addEventListener("dragstart", (event) => {
    sideDrag = { service, method, world };
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", method.title);
    row.classList.add("is-dragging");
  });
  row.addEventListener("dragend", () => {
    sideDrag = null;
    clearDropMarks();
  });
  row.addEventListener("dragover", (event) => {
    if (!dropAllowed(service, world)) return;
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = "move";
    const box = row.getBoundingClientRect();
    const after = event.clientY > box.top + box.height / 2;
    row.classList.toggle("drop-before", !after);
    row.classList.toggle("drop-after", after);
    const block = row.closest(".service-block");
    if (block) block.classList.toggle("drop-target", sideDrag.service.endpoint !== service.endpoint);
  });
  row.addEventListener("dragleave", () => row.classList.remove("drop-before", "drop-after"));
  row.addEventListener("drop", (event) => {
    if (!dropAllowed(service, world)) return;
    event.preventDefault();
    event.stopPropagation();
    const after = row.classList.contains("drop-after");
    const next = after ? row.nextElementSibling : row;
    moveDraggedMethod(service, next ? next.dataset.operation || "" : "");
  });
}

function attachServiceDrop(block, service, world) {
  block.addEventListener("dragover", (event) => {
    if (!dropAllowed(service, world)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    block.classList.add("drop-target");
    // a closed service opens when the method stays above it for a moment, so it can be dropped between its methods
    if (!block.open && !block._openTimer) block._openTimer = setTimeout(() => { block.open = true; }, 600);
  });
  block.addEventListener("dragleave", (event) => {
    if (block.contains(event.relatedTarget)) return;
    block.classList.remove("drop-target");
    if (block._openTimer) { clearTimeout(block._openTimer); block._openTimer = null; }
  });
  block.addEventListener("drop", (event) => {
    if (!dropAllowed(service, world)) return;
    event.preventDefault();
    moveDraggedMethod(service, "");
  });
}

async function moveDraggedMethod(target, before) {
  const drag = sideDrag;
  sideDrag = null;
  clearDropMarks();
  if (!drag) return;
  const { service, method } = drag;
  if (service.endpoint === target.endpoint && before === method.operation) return;  // dropped on its own place
  try {
    const data = await postJson("/api/services/method/move", {
      endpoint: service.endpoint, operation: method.operation, target_endpoint: target.endpoint, before,
    });
    const editing = state.rest.editing;
    if (editing && editing.endpoint === service.endpoint && editing.operation === method.operation) {
      state.rest.editing = { endpoint: target.endpoint, operation: data.operation };  // the editor follows the method
    }
    await refreshServices();  // the lists and the selected services are read again
    if (service.endpoint !== target.endpoint) notify("متد به سرویس دیگر منتقل شد");
  } catch (error) {
    showMessage(error.message);
  }
}

/* ----- custom groups: a name chosen by the user, holding references to saved methods of any service ----- */

function groupKey(endpoint, operation) {
  return JSON.stringify([endpoint, operation]);
}

function findSavedMethod(endpoint, operation) {
  const service = state.services.find((item) => item.endpoint === endpoint);
  const method = service ? service.methods.find((item) => item.operation === operation) : undefined;
  return service && method ? { service, method } : null;
}

function renderGroups() {
  el("groupsEmpty").hidden = state.groups.length > 0;
  el("groupsList").replaceChildren(...state.groups.map(groupBlock));
}

// one three-dot button per row: its actions are text items in a small menu
let openRowMenu = null;  // { button, menu } while a menu is open

function menuButton(items, label, icon = "dots") {
  const button = iconButton("row-menu-btn", icon, label, (self) => toggleRowMenu(self, typeof items === "function" ? items() : items));
  button.setAttribute("aria-haspopup", "menu");
  button.setAttribute("aria-expanded", "false");
  return button;
}

function closeRowMenu() {
  if (!openRowMenu) return;
  openRowMenu.menu.remove();
  openRowMenu.button.setAttribute("aria-expanded", "false");
  openRowMenu = null;
}

function toggleRowMenu(button, items) {
  const wasOpen = openRowMenu !== null && openRowMenu.button === button;
  closeRowMenu();
  if (wasOpen || items.length === 0) return;
  const menu = document.createElement("div");
  menu.className = "row-menu";
  menu.setAttribute("role", "menu");
  for (const item of items) {
    const entry = document.createElement("button");
    entry.type = "button";
    entry.className = item.danger ? "row-menu-item is-danger" : "row-menu-item";
    entry.setAttribute("role", "menuitem");
    if (item.icon) {
      const icon = iconElement(item.icon);
      icon.classList.add("row-menu-icon");
      entry.append(icon);
    }
    entry.append(document.createTextNode(item.label));
    entry.addEventListener("click", (event) => {
      event.stopPropagation();
      closeRowMenu();
      item.onClick();
    });
    menu.append(entry);
  }
  document.body.append(menu);
  // the menu opens below its button, aligned to the button's left edge in this right-to-left layout
  const anchor = button.getBoundingClientRect();
  const top = Math.min(anchor.bottom + 4, window.innerHeight - menu.offsetHeight - 8);
  menu.style.top = `${Math.max(8, top)}px`;
  menu.style.left = `${Math.max(8, anchor.right - menu.offsetWidth)}px`;
  openRowMenu = { button, menu };
  button.setAttribute("aria-expanded", "true");
  menu.querySelector("button").focus();
}

document.addEventListener("mousedown", (event) => {
  if (openRowMenu && !openRowMenu.menu.contains(event.target) && !openRowMenu.button.contains(event.target)) closeRowMenu();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeRowMenu();
});
window.addEventListener("resize", closeRowMenu);
document.addEventListener("scroll", closeRowMenu, true);

// a small button with an icon, a name for the mouse and for screen readers, and a click that stays on the button
function iconButton(className, icon, label, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = className;
  button.title = label;
  button.setAttribute("aria-label", label);
  button.append(iconElement(icon));
  button.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    onClick(button);
  });
  return button;
}

function iconAction(icon, label, onClick) {
  return iconButton("rename-icon", icon, label, onClick);
}

function groupBlock(group) {
  const block = disclosure(`g|${group.id}`, true, "service-block group-block", group.name, group.items.length);
  block.title = group.name;
  const summary = block.querySelector("summary");
  const count = summary.querySelector(".group-count");
  summary.insertBefore(menuButton(() => [
    { label: "ویرایش سرویس منتخب", icon: "edit", onClick: () => openGroupEditor(group) },
    { label: "حذف سرویس منتخب", icon: "trash", danger: true, onClick: () => deleteGroup(group) },
  ], "عملیات سرویس منتخب"), count);

  const body = document.createElement("div");
  body.className = "service-body";
  if (group.items.length === 0) {
    const empty = document.createElement("p");
    empty.className = "side-empty";
    empty.textContent = "این سرویس منتخب خالی است؛ با ویرایش، متد اضافه کنید.";
    body.append(empty);
  } else {
    const list = document.createElement("ul");
    list.className = "method-list";
    for (const item of group.items) {
      const li = document.createElement("li");
      li.append(groupItemButton(item));
      list.append(li);
    }
    body.append(list);
  }
  block.append(body);
  return block;
}

/* a method of the group runs exactly like the same method in the service list, with its own service settings */
function groupItemButton(item) {
  const found = findSavedMethod(item.endpoint, item.operation);
  const button = document.createElement("button");
  button.type = "button";
  button.className = "method-item";
  const title = document.createElement("span");
  title.className = "item-title";
  const preview = document.createElement("span");
  preview.className = "item-op";
  if (found) {
    title.textContent = found.method.title;
    preview.textContent = found.service.name;
    button.title = `${found.service.name}\n${found.method.title}`;
    const isCurrent = found.service.endpoint === el("endpoint").value.trim()
      && (state.currentOp ? state.currentOp.name : "") === found.method.operation;
    button.classList.toggle("is-current", isCurrent);
    button.addEventListener("click", () => openSavedMethod(found.service, found.method));
  } else {
    title.textContent = item.operation;
    preview.textContent = "سرویس یا متد ذخیره‌شده نیست";
    button.disabled = true;
  }
  button.append(title, preview);
  return button;
}

function openGroupEditor(group) {
  state.groupEditor = { id: group ? group.id : "" };
  state.groupPick = new Set(group ? group.items.map((item) => groupKey(item.endpoint, item.operation)) : []);
  el("groupName").value = group ? group.name : "";
  renderGroupPicker();
  el("groupEditor").hidden = false;
  el("groupName").focus();
}

function closeGroupEditor() {
  state.groupEditor = null;
  state.groupPick = new Set();
  el("groupEditor").hidden = true;
}

function pickRow(key, title) {
  const label = document.createElement("label");
  label.className = "group-pick";
  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = state.groupPick.has(key);
  box.addEventListener("change", () => {
    if (box.checked) state.groupPick.add(key);
    else state.groupPick.delete(key);
  });
  const text = document.createElement("span");
  text.textContent = title;
  label.append(box, text);
  return label;
}

function pickHeading(text) {
  const heading = document.createElement("div");
  heading.className = "group-pick-service";
  heading.textContent = text;
  return heading;
}

function renderGroupPicker() {
  const rows = [];
  const known = new Set();
  for (const service of state.services) {
    if (service.methods.length === 0) continue;
    rows.push(pickHeading(service.name));
    for (const method of service.methods) {
      const key = groupKey(service.endpoint, method.operation);
      known.add(key);
      rows.push(pickRow(key, method.title));
    }
  }
  // references whose service or method is no longer saved stay listed, so they are kept until they are unticked
  const missing = [...state.groupPick].filter((key) => !known.has(key));
  if (missing.length) {
    rows.push(pickHeading("ذخیره‌نشده"));
    for (const key of missing) {
      const [endpoint, operation] = JSON.parse(key);
      rows.push(pickRow(key, `${operation} (${hostOf(endpoint)})`));
    }
  }
  el("groupPicker").replaceChildren(...rows);
  el("groupPickerEmpty").hidden = rows.length > 0;
}

async function saveGroupEditor() {
  const editor = state.groupEditor;
  if (!editor) return;
  const items = [...state.groupPick].map((key) => {
    const [endpoint, operation] = JSON.parse(key);
    return { endpoint, operation };
  });
  try {
    const data = await postJson("/api/groups/save", { id: editor.id, name: el("groupName").value.trim(), items });
    state.groups = data.groups;
    closeGroupEditor();
    renderServices();
    notify("سرویس منتخب ذخیره شد");
  } catch (error) {
    showMessage(error.message);
  }
}

async function deleteGroup(group) {
  const ok = await confirmDialog(
    `سرویس منتخب «${group.name}» حذف شود؟ متدها و سرویس‌های فراخوانی‌شده حذف نمی‌شوند.`,
    { title: "حذف سرویس منتخب", okText: "حذف", danger: true },
  );
  if (!ok) return;
  try {
    const data = await postJson("/api/groups/delete", { id: group.id });
    state.groups = data.groups;
    if (state.groupEditor && state.groupEditor.id === group.id) closeGroupEditor();
    renderServices();
    notify("سرویس منتخب حذف شد");
  } catch (error) {
    showMessage(error.message);
  }
}


/* ----- dashboard: tests, schedules, statistics, runs and Bale reports ----- */

let testPollTimer = null;

function setDashboardView(open) {
  // the dashboard is shared by both worlds; closing it returns to whichever world is open
  el("viewTests").hidden = open || state.modeTab === "rest";
  el("viewRest").hidden = open || state.modeTab === "soap";
  el("viewDashboard").hidden = !open;
  el("dashboardNav").classList.toggle("is-active", open);
  // only one menu is selected at a time: while the dashboard is open, neither service tab is selected
  for (const [tabId, key] of [["tabCalled", "called"], ["tabCustom", "custom"]]) {
    const active = !open && (state.modeTab === "rest" ? key === "called" : state.sidebarTab === key);
    el(tabId).classList.toggle("is-active", active);
    el(tabId).setAttribute("aria-selected", String(active));
  }
}

function openDashboard() {
  setDashboardView(true);
  renderDashboardPickers();
  renderSchedPicker();
  loadDashboard();
  loadSchedules();
  loadBale();
}

function closeDashboard() {
  setDashboardView(false);
}

function formatMoment(text) {
  if (!text) return "-";
  const moment = new Date(text);
  return Number.isNaN(moment.getTime()) ? text : moment.toLocaleString("fa-IR");
}

function intervalLabel(minutes) {
  const labels = { 5: "۵ دقیقه", 15: "۱۵ دقیقه", 30: "۳۰ دقیقه", 60: "یک ساعت", 360: "۶ ساعت", 1440: "۲۴ ساعت" };
  return labels[minutes] || `${minutes} دقیقه`;
}

function emptyNote(text) {
  const note = document.createElement("p");
  note.className = "dash-empty";
  note.textContent = text;
  return note;
}

function emptyRow(columns, text) {
  const tr = document.createElement("tr");
  const td = document.createElement("td");
  td.colSpan = columns;
  td.className = "hint";
  td.textContent = text;
  tr.append(td);
  return tr;
}

function dashboardPeriod() {
  const range = el("dashRange").value;
  if (range === "custom") {
    const from = el("dashFrom").value;
    const to = el("dashTo").value;
    if (!from || !to) throw new Error("بازه‌ی دلخواه را کامل وارد کنید");
    return { from: new Date(from).toISOString(), to: new Date(to).toISOString() };
  }
  const days = { "30m": 1 / 48, "1h": 1 / 24, "24h": 1, "7d": 7, "30d": 30 }[range] || 1;
  const to = new Date();
  return { from: new Date(to.getTime() - days * 86400000).toISOString(), to: to.toISOString() };
}

function dashboardQuery(extra = {}) {
  const endpoint = el("dashEndpoint").value;
  const kind = el("dashKind") ? el("dashKind").value : "";
  return new URLSearchParams({ ...dashboardPeriod(), ...(endpoint ? { endpoint } : {}), ...(kind ? { kind } : {}), ...extra }).toString();
}

function renderDashboardPickers() {
  const select = el("dashEndpoint");
  const current = select.value;
  const options = [new Option("همه‌ی سرویس‌ها", "")];
  const seen = new Set();
  for (const service of [...state.services, ...state.rest.services]) {
    if (seen.has(service.endpoint)) continue;
    seen.add(service.endpoint);
    options.push(new Option(service.name, service.endpoint));
  }
  select.replaceChildren(...options);
  select.value = current;

  const rows = [];
  for (const service of state.services) {
    for (const method of service.methods) rows.push(testPickRow(service, method));
  }
  // the REST methods join the same test picker: a saved REST definition is always repeatable
  for (const service of state.rest.services) {
    for (const method of service.methods) rows.push(testPickRow(service, method));
  }
  el("dashMethods").replaceChildren(rows.length ? pickTable(["انتخاب", "نام متد", "سرویس", "نوع"], rows) : emptyNote("هنوز سرویسی فراخوانی نشده است. ابتدا یک متد را اجرا کنید."));
}

// Persian and Arabic forms of "ی" and "ک", and Latin letter case, do not matter in a search
const searchText = (text) => text.toLowerCase().replace(/ي/g, "ی").replace(/ك/g, "ک").trim();

// hides the rows that do not match; a hidden method stays ticked, so the count says how many are ticked in all
function filterPickList(listId) {
  const query = searchText(el(`${listId}Search`).value);
  const rows = [...el(listId).querySelectorAll("tbody tr")];
  for (const row of rows) {
    const text = searchText([1, 2, 3].map((index) => row.cells[index].textContent).join(" "));
    row.hidden = !text.includes(query);
  }
  const ticked = el(listId).querySelectorAll(".dash-pick:checked, .sched-pick:checked").length;
  const shown = rows.filter((row) => !row.hidden).length;
  const all = el(listId).querySelector(".pick-all");
  if (all) {
    const usable = rows.filter((row) => !row.hidden).map((row) => row.querySelector("input")).filter((box) => !box.disabled);
    const on = usable.filter((box) => box.checked).length;
    all.disabled = usable.length === 0;
    all.checked = usable.length > 0 && on === usable.length;
    all.indeterminate = on > 0 && on < usable.length;
  }
  el(`${listId}Count`).textContent = [
    query ? `${shown} از ${rows.length} متد` : "",
    ticked ? `${ticked} انتخاب‌شده` : "",
  ].filter(Boolean).join(" · ");
}

function setUpPickSearch(listId) {
  const apply = () => filterPickList(listId);
  el(`${listId}Search`).addEventListener("input", apply);
  el(listId).addEventListener("change", apply);
  new MutationObserver(apply).observe(el(listId), { childList: true });  // the list was drawn again
}

// ticks or clears every method the search shows
function selectAllBox(table) {
  const all = document.createElement("input");
  all.type = "checkbox";
  all.className = "pick-all";
  all.setAttribute("aria-label", "انتخاب همه‌ی متدهای آماده");
  all.addEventListener("change", () => {
    for (const box of table.querySelectorAll("tbody input")) {
      if (!box.disabled && !box.closest("tr").hidden) box.checked = all.checked;
    }
  });
  return all;
}

/* both method lists of the dashboard look like the input table of the method help */
function pickTable(labels, rows) {
  const table = document.createElement("table");
  table.className = "help-table help-table-input pick-table";
  const head = table.createTHead().insertRow();
  for (const label of labels) {
    const th = document.createElement("th");
    th.textContent = label;
    if (label === "انتخاب") th.prepend(selectAllBox(table));
    head.append(th);
  }
  table.createTBody().append(...rows);
  return table;
}

// a click anywhere on the row ticks its method, as the whole line did before
function pickMethodRow(service, method, box) {
  box.dataset.endpoint = service.endpoint;
  box.dataset.operation = method.operation;
  box.setAttribute("aria-label", `${method.title} — ${service.name}`);
  const row = document.createElement("tr");
  for (const content of [box, method.title, service.name, method.kind === "rest" ? "REST" : "SOAP"]) {
    row.insertCell().append(content);
  }
  row.addEventListener("click", (event) => {
    if (!event.target.closest("input, label")) box.click();
  });
  return row;
}

function testPickRow(service, method) {
  const box = document.createElement("input");
  box.type = "checkbox";
  box.className = "dash-pick";
  box.disabled = !method.can_test;
  const row = pickMethodRow(service, method, box);
  if (!method.can_test) {
    row.title = "ابتدا یک بار این متد را با ورودی‌ها اجرا کنید";
    row.className = "is-unready";
    row.cells[1].append(" (ورودی ذخیره‌نشده)");
  }
  return row;
}

function renderSchedPicker() {
  const rows = [];
  for (const service of [...state.services, ...state.rest.services]) {
    for (const method of service.methods) rows.push(schedPickRow(service, method));
  }
  el("schedMethods").replaceChildren(rows.length ? pickTable(["انتخاب", "نام متد", "سرویس", "نوع"], rows) : emptyNote("هنوز متدی ذخیره نشده است."));
}

function schedPickRow(service, method) {
  const box = document.createElement("input");
  box.type = "checkbox";
  box.className = "sched-pick";
  box.disabled = !method.can_test;
  const row = pickMethodRow(service, method, box);
  if (!method.can_test) {
    row.title = "ابتدا یک بار این متد را با ورودی‌ها اجرا کنید";
    row.className = "is-unready";
    row.cells[1].append(" (ورودی ذخیره‌نشده)");
  }
  return row;
}

// only methods confirmed as harmless to repeat may be scheduled; the answer is remembered per method
async function confirmScheduledMethods(picks) {
  const fresh = [];
  for (const service of [...state.services, ...state.rest.services]) {
    for (const method of service.methods) {
      const picked = picks.some((pick) => pick.endpoint === service.endpoint && pick.operation === method.operation);
      if (picked && !method.read_only) fresh.push({ service, method });
    }
  }
  if (fresh.length === 0) return true;
  const names = fresh.map((entry) => `«${entry.method.title}»`).join("، ");
  const ok = await confirmDialog(
    `این متدها به‌طور خودکار و تکراری اجرا می‌شوند: ${names}\nفقط اگر داده‌ای را ثبت یا تغییر نمی‌دهند ادامه دهید.`,
    { title: "تأیید زمان‌بندی", okText: "داده‌ای را تغییر نمی‌دهند", danger: true });
  if (!ok) return false;
  for (const { service, method } of fresh) {
    await postJson("/api/services/read-only", { endpoint: service.endpoint, operation: method.operation, read_only: true });
    method.read_only = true;
  }
  return true;
}

async function runSelectedTests() {
  const picks = [...el("dashMethods").querySelectorAll(".dash-pick:checked")].map((box) => ({
    endpoint: box.dataset.endpoint,
    operation: box.dataset.operation,
  }));
  if (picks.length === 0) {
    showMessage("حداقل یک متد را برای تست انتخاب کنید");
    return;
  }
  try {
    const data = await postJson("/api/tests/run", { methods: picks });
    const skipped = data.skipped.length ? ` (${data.skipped.length} متد آماده نبود)` : "";
    testSkippedNote = skipped.trim();
    showTestCards({ running: true, done: 0, total: data.started, ok: 0, failed: 0, current: "" });
    el("dashTestCancel").hidden = false;
    pollTests();
  } catch (error) {
    showMessage(error.message);
  }
}

let testSkippedNote = "";

function showTestCards(status) {
  const stopped = !status.running && status.done < status.total;
  el("dashTestCards").hidden = false;
  el("dashTestState").textContent = status.running ? "در حال اجرا" : stopped ? "متوقف شد" : "پایان یافت";
  el("dashTestDone").textContent = `${faNum(status.done)} از ${faNum(status.total)}`;
  el("dashTestOk").textContent = faNum(status.ok);
  el("dashTestFailed").textContent = faNum(status.failed);
  el("dashTestStatus").textContent = [status.running ? status.current : "", testSkippedNote].filter(Boolean).join(" · ");
}

function pollTests() {
  clearTimeout(testPollTimer);
  testPollTimer = setTimeout(async () => {
    try {
      const { status } = await readJson(await fetch("/api/tests/status", { cache: "no-store" }));
      if (status.running) {
        showTestCards(status);
        pollTests();
        return;
      }
      el("dashTestCancel").hidden = true;
      showTestCards(status);
      loadDashboard();
    } catch (error) {
      showMessage(error.message);
    }
  }, 600);
}

async function cancelTests() {
  try {
    await postJson("/api/tests/cancel", {});
    el("dashTestStatus").textContent = "توقف درخواست شد؛ تست بعدی اجرا نمی‌شود";
  } catch (error) {
    showMessage(error.message);
  }
}

async function loadDashboard() {
  let query;
  try {
    query = dashboardQuery();
  } catch (error) {
    showMessage(error.message);
    return;
  }
  try {
    const stats = await readJson(await fetch(`/api/dashboard/stats?${query}`, { cache: "no-store" }));
    renderStats(stats);
    const runs = await readJson(await fetch(`/api/dashboard/runs?${query}&limit=100`, { cache: "no-store" }));
    renderRuns(runs.runs);
  } catch (error) {
    showMessage(error.message);
  }
}

function renderStats(data) {
  const methods = data.methods;
  const total = methods.reduce((sum, item) => sum + item.total, 0);
  const success = methods.reduce((sum, item) => sum + item.success, 0);
  const timed = methods.filter((item) => item.avg_ms !== null);
  const timedTotal = timed.reduce((sum, item) => sum + item.total, 0);
  const avg = timedTotal ? Math.round(timed.reduce((sum, item) => sum + item.avg_ms * item.total, 0) / timedTotal) : null;
  el("dashSummary").replaceChildren(...[
    `تعداد تست‌ها: ${total}`,
    `پایداری کل: ${total ? ((success * 100) / total).toFixed(1) : "-"}٪`,
    `میانگین پاسخ: ${avg === null ? "-" : `${avg} ms`}`,
  ].map((text) => {
    const chip = document.createElement("span");
    chip.className = "dash-chip";
    chip.textContent = text;
    return chip;
  }));

  const rows = methods.map((item) => {
    const tr = document.createElement("tr");
    const add = (content) => {
      const td = document.createElement("td");
      if (content instanceof Node) td.append(content);
      else td.textContent = content;
      tr.append(td);
    };
    const bar = document.createElement("span");
    bar.className = "dash-bar";
    bar.style.width = `${item.stability}%`;
    const stability = document.createElement("span");
    stability.append(document.createTextNode(`${item.stability}٪ `), bar);
    const errors = item.errors.map((error) => `${error.text} (${error.count})`).join("، ");
    add(item.service);
    add(item.title);
    add(String(item.total));
    add(String(item.avg_ms ?? "-"));
    add(errors || "-");
    add(stability);
    return tr;
  });
  el("dashStats").replaceChildren(...(rows.length ? rows : [emptyRow(6, "در این بازه تستی ثبت نشده است.")]));

  lastTrend = data.trend;
  renderTrendChart();
}

// fixed name and colour per HTTP status; the order is the stacking order, 200 at the bottom
const TREND_CODES = {
  200: ["OK", "var(--primary)"], 202: ["Accepted", "#6c5a9e"], 401: ["Unauthorized", "#c98a1b"],
  502: ["Bad Gateway", "#3f6f8f"], 504: ["Gateway Timeout", "#9b6b8f"], timeout: ["Client Timeout", "var(--bad)"],
  error: ["خطای اتصال", "#d2694c"], 400: ["Bad Request", "#a89045"], 403: ["Forbidden", "#8a6d5c"],
  404: ["Not Found", "#7d8f99"], 500: ["Server Error", "#7f2a22"], 503: ["Unavailable", "#e2a08f"],
};
const trendHidden = new Set();
let lastTrend = null;

const trendName = (code) => (TREND_CODES[code] ? TREND_CODES[code][0] : "HTTP");
const trendColor = (code) => (TREND_CODES[code] ? TREND_CODES[code][1] : "#66757f");

// the filters above the chart are a second handle on the page filters: same choices, same value
function syncTrendFilters() {
  for (const [copyId, mainId] of [["trendEndpoint", "dashEndpoint"], ["trendRange", "dashRange"]]) {
    el(copyId).replaceChildren(...[...el(mainId).options].map((option) => new Option(option.text, option.value)));
    el(copyId).value = el(mainId).value;
  }
}

function setUpTrendFilters() {
  for (const [copyId, mainId] of [["trendEndpoint", "dashEndpoint"], ["trendRange", "dashRange"]]) {
    el(copyId).addEventListener("change", () => {
      el(mainId).value = el(copyId).value;
      el(mainId).dispatchEvent(new Event("change"));
      // a custom period is typed in the date fields of the page filter
      if (el(copyId).value === "custom") el("dashFromWrap").scrollIntoView({ behavior: "smooth", block: "center" });
    });
  }
}

// stacked columns by HTTP status, a clickable legend and the two totals; time runs left to right
function renderTrendChart() {
  const trend = lastTrend;
  syncTrendFilters();
  const node = (tag, className, text) => {
    const item = document.createElement(tag);
    item.className = className;
    if (text !== undefined) item.textContent = text;
    return item;
  };
  const slots = Array.from({ length: trend.slots }, () => ({}));
  const totals = {};
  for (const [index, code, count] of trend.counts) {
    if (!slots[index]) continue;
    slots[index][code] = count;
    totals[code] = (totals[code] || 0) + count;
  }
  const order = Object.keys(TREND_CODES).sort((a, b) => Number(b === "200") - Number(a === "200"));
  const codes = Object.keys(totals).sort((a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99));

  el("dashLegend").replaceChildren(...codes.map((code) => {
    const key = node("button", trendHidden.has(code) ? "trend-key is-off" : "trend-key");
    key.type = "button";
    key.setAttribute("aria-pressed", String(!trendHidden.has(code)));
    const dot = node("i", "");
    dot.style.background = trendColor(code);
    const badge = node("b", "trend-badge", String(totals[code]));
    badge.style.background = trendColor(code);
    const name = /^\d+$/.test(code) ? `${code} ${trendName(code)}` : trendName(code);
    key.append(dot, node("span", "", name), badge);
    key.addEventListener("click", () => {
      if (!trendHidden.delete(code)) trendHidden.add(code);
      renderTrendChart();
    });
    return key;
  }));
  const all = codes.reduce((sum, code) => sum + totals[code], 0);
  el("dashAll").textContent = all.toLocaleString("en-US");
  el("dashNotOk").textContent = (all - (totals["200"] || 0)).toLocaleString("en-US");

  const shown = codes.filter((code) => !trendHidden.has(code));
  const sums = slots.map((slot) => shown.reduce((sum, code) => sum + (slot[code] || 0), 0));
  const top = Math.ceil(Math.max(1, ...sums) / 4) * 4;
  const scale = node("div", "trend-scale");
  for (const value of [top, (top * 3) / 4, top / 2, top / 4, 0]) scale.append(node("span", "", String(value)));
  const every = Math.max(1, Math.ceil(trend.slots / 8));  // about eight time labels
  const clock = { hour: "2-digit", minute: "2-digit" };
  const columns = slots.map((slot, index) => {
    const moment = new Date((trend.start + index * trend.step) * 1000);
    const column = node("div", "trend-col");
    column.title = [formatMoment(moment.toISOString()), ...shown.filter((code) => slot[code])
      .map((code) => `${trendName(code)}: ${slot[code]}`)].join("\n");
    const area = node("div", "trend-area");
    const stack = node("div", "trend-stack");
    stack.style.height = `${(sums[index] / top) * 100}%`;
    for (const code of [...shown].reverse()) {
      if (!slot[code]) continue;
      const part = node("span", "");
      part.style.flexGrow = String(slot[code]);
      part.style.background = trendColor(code);
      stack.append(part);
    }
    if (sums[index]) area.append(stack);
    const label = node("div", "trend-label");
    if (index % every === 0) {
      label.append(node("span", "", trend.step >= 86400
        ? moment.toLocaleDateString("fa-IR", { month: "numeric", day: "numeric" })
        : moment.toLocaleTimeString("en-GB", clock)));
      if (trend.step < 86400) label.append(node("span", "", moment.toLocaleDateString("fa-IR", { month: "numeric", day: "numeric" })));
    }
    column.append(area, label);
    return column;
  });
  const plot = node("div", "trend-plot");
  plot.append(...columns);
  el("dashChart").replaceChildren(scale, plot);
  el("dashStep").textContent = `هر ستون: ${trend.step < 60 ? `${faNum(trend.step)} ثانیه` : trend.step < 3600 ? `${faNum(trend.step / 60)} دقیقه`
    : trend.step < 86400 ? `${faNum(trend.step / 3600)} ساعت` : `${faNum(trend.step / 86400)} روز`}`;
}

function renderRuns(runs) {
  const rows = runs.map((run) => {
    const tr = document.createElement("tr");
    const status = !run.sent ? "ارسال نشد" : run.success ? "موفق" : "ناموفق";
    const values = [formatMoment(run.at), run.service, run.title, status, run.duration_ms ? String(run.duration_ms) : "-"];
    values.forEach((value, index) => {
      const td = document.createElement("td");
      td.textContent = value;
      if (index === 3) td.className = run.success ? "status-ok" : "status-fail";
      tr.append(td);
    });
    const detail = document.createElement("td");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-outline btn-small";
    button.textContent = "جزئیات";
    button.setAttribute("aria-expanded", "false");
    button.addEventListener("click", () => busy(button, () => toggleRunDetail(run.id, tr, button)));
    detail.append(button);
    tr.append(detail);
    return tr;
  });
  el("dashRuns").replaceChildren(...(rows.length ? rows : [emptyRow(6, "اجرایی در این بازه نیست.")]));
}

// the details open right under their own run, as JSON in the same box the service responses use
async function toggleRunDetail(id, row, button) {
  const open = row.nextElementSibling;
  if (open && open.classList.contains("run-detail-row")) {
    open.remove();
    button.setAttribute("aria-expanded", "false");
    return;
  }
  try {
    const { run } = await readJson(await fetch(`/api/dashboard/run?id=${id}`, { cache: "no-store" }));
    let response = run.response || null;
    try {
      response = JSON.parse(String(run.response).replace(/^\uFEFF/, "").trim());
    } catch (_error) {
      // not JSON: it is shown as the text it is
    }
    const detail = {
      time: formatMoment(run.at),
      service: run.service,
      method: run.title,
      inputs: run.inputs,
      result: { http: run.http_status, resultCode: run.result_code, resultMessage: run.result_message },
      ...(run.problem ? { problem: run.problem } : {}),
      ...(run.result_detail ? { detail: run.result_detail } : {}),
      response,
    };
    const tr = document.createElement("tr");
    tr.className = "run-detail-row";
    const cell = tr.insertCell();
    cell.colSpan = row.cells.length;
    cell.append(codeBox(JSON.stringify(detail, null, 2), `run-${id}.json`));
    row.after(tr);
    button.setAttribute("aria-expanded", "true");
  } catch (error) {
    showMessage(error.message);
  }
}

async function loadSchedules() {
  try {
    const data = await readJson(await fetch("/api/schedules", { cache: "no-store" }));
    renderSchedules(data.schedules);
  } catch (error) {
    showMessage(error.message);
  }
}

function renderSchedules(list) {
  const rows = list.map((item) => {
    const card = document.createElement("div");
    card.className = "sched-card";
    const info = document.createElement("div");
    const head = document.createElement("div");
    head.className = "sched-head";
    const title = document.createElement("strong");
    title.textContent = item.name;
    const badge = document.createElement("span");
    badge.className = item.enabled ? "sched-badge is-on" : "sched-badge";
    badge.textContent = item.enabled ? "فعال" : "متوقف";
    head.append(title, badge);
    const facts = document.createElement("dl");
    facts.className = "sched-facts";
    for (const [label, value] of [
      ["بازه", `هر ${intervalLabel(item.interval_minutes)}`],
      ["تعداد متد", faNum(item.methods.length)],
      ["اجرای بعدی", item.enabled ? formatMoment(item.next_run_at) : "-"],
    ]) {
      const fact = document.createElement("div");
      const term = document.createElement("dt");
      term.textContent = label;
      const detail = document.createElement("dd");
      detail.textContent = value;
      fact.append(term, detail);
      facts.append(fact);
    }
    info.append(head, facts);

    const actions = document.createElement("div");
    actions.className = "sched-actions";
    for (const [text, extra, handler] of [
      ["نام سرویس‌ها", " is-names", () => showScheduleServices(item)],
      [item.enabled ? "توقف" : "فعال‌سازی", "", () => toggleSchedule(item)],
      ["حذف", " is-danger", () => deleteSchedule(item)],
    ]) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `btn btn-outline btn-small${extra}`;
      button.textContent = text;
      button.addEventListener("click", handler);
      actions.append(button);
    }
    card.append(info, actions);
    return card;
  });
  el("schedList").replaceChildren(...(rows.length ? rows : [emptyNote("زمان‌بندی‌ای ساخته نشده است.")]));
}

// the names come from the manual-test table, which lists every saved method
function showScheduleServices(item) {
  const known = [...el("dashMethods").querySelectorAll(".dash-pick")];
  const rows = item.methods.map((method, index) => {
    const box = known.find((entry) => entry.dataset.endpoint === method.endpoint && entry.dataset.operation === method.operation);
    const cells = box ? box.closest("tr").cells : null;
    const values = [
      faNum(index + 1),
      cells ? cells[1].firstChild.textContent : `${method.operation} (در دسترس نیست)`,
      cells ? cells[2].textContent : method.endpoint,
      cells ? cells[3].textContent : "-",
    ];
    const row = document.createElement("tr");
    for (const value of values) row.insertCell().textContent = value;
    return row;
  });
  const list = document.createElement("div");
  list.className = "dash-methods";
  list.append(pickTable(["ردیف", "نام متد", "سرویس", "نوع"], rows));
  el("schedDialogTitle").textContent = `سرویس‌های زمان‌بندی «${item.name}»`;
  el("schedDialogBody").replaceChildren(list);
  el("schedDialog").showModal();
}

async function saveSchedule() {
  const methods = [...el("schedMethods").querySelectorAll(".sched-pick:checked")].map((box) => ({
    endpoint: box.dataset.endpoint,
    operation: box.dataset.operation,
  }));
  try {
    if (!(await confirmScheduledMethods(methods))) return;
    const data = await postJson("/api/schedules/save", {
      name: el("schedName").value,
      interval_minutes: Number(el("schedInterval").value),
      methods,
      enabled: true,  // a new schedule starts at once; its card can stop it
    });
    renderSchedules(data.schedules);
    notify("زمان‌بندی ذخیره شد");
  } catch (error) {
    showMessage(error.message);
  }
}

async function toggleSchedule(item) {
  try {
    const data = await postJson("/api/schedules/save", {
      id: item.id,
      name: item.name,
      interval_minutes: item.interval_minutes,
      methods: item.methods,
      enabled: !item.enabled,
    });
    renderSchedules(data.schedules);
  } catch (error) {
    showMessage(error.message);
  }
}

async function deleteSchedule(item) {
  const ok = await confirmDialog(`زمان‌بندی «${item.name}» حذف شود؟`, { title: "حذف زمان‌بندی", okText: "حذف", danger: true });
  if (!ok) return;
  try {
    const data = await postJson("/api/schedules/delete", { id: item.id });
    renderSchedules(data.schedules);
  } catch (error) {
    showMessage(error.message);
  }
}

async function loadBale() {
  try {
    const { bale } = await readJson(await fetch("/api/bale", { cache: "no-store" }));
    el("baleHint").textContent = bale.token_set
      ? `توکن ذخیره شده است (${bale.token_hint}). برای تغییر، توکن جدید را وارد کنید.`
      : "توکنی ذخیره نشده است.";
    el("baleTime").value = bale.daily_time;
    el("baleRecipients").value = bale.recipients.join("\n");
    el("baleToken").value = "";
  } catch (error) {
    showMessage(error.message);
  }
}

async function saveBale() {
  try {
    await postJson("/api/bale/save", {
      token: el("baleToken").value,
      recipients: el("baleRecipients").value,
      daily_time: el("baleTime").value,
    });
    notify("تنظیمات بله ذخیره شد");
    loadBale();
  } catch (error) {
    showMessage(error.message);
  }
}

async function testBale() {
  try {
    const data = await postJson("/api/bale/test", {});
    const failed = data.failed.length ? `، ${data.failed.length} ناموفق` : "";
    notify(`پیام آزمایشی به ${data.sent} شناسه ارسال شد${failed}`);
  } catch (error) {
    showMessage(error.message);
  }
}

/* ----- export and import: JSON files of this application and SoapUI project files ----- */

function exportUrl(scope, endpoint, operation) {
  const params = new URLSearchParams({ scope, endpoint });
  if (operation) params.set("operation", operation);
  return `/api/export?${params.toString()}`;
}

// an export takes what is saved: an unsaved REST request is saved first, so no field is left out of the file
function exportBlockedByUnsavedRest() {
  if (!restEditorUnsaved()) return false;
  showMessage("درخواست REST در ویرایشگر ذخیره نشده است. ابتدا آن را ذخیره کنید، سپس اکسپورت بگیرید.");
  return true;
}

function exportService(service) {
  if (exportBlockedByUnsavedRest()) return;
  window.location.href = exportUrl("service", service.endpoint);
}

function exportMethod(service, method) {
  if (exportBlockedByUnsavedRest()) return;
  window.location.href = exportUrl("method", service.endpoint, method.operation);
}

function importSummary(data, soapui) {
  if (soapui) {
    const count = data.imported.length + (data.rest ? data.rest.length : 0);
    const skipped = data.warnings.length ? `، ${data.warnings.length} هشدار` : "";
    return `${count} متد از «${data.title}» وارد شد${skipped}`;
  }
  const skipped = data.skipped.length ? `، ${data.skipped.length} مورد رد شد` : "";
  return `${data.bundles} پروفایل، ${data.services} سرویس و ${data.methods} متد وارد شد${skipped}`;
}

async function importFromFile(file) {
  try {
    const text = await file.text();
    const soapui = /\.xml$/i.test(file.name) || text.trimStart().startsWith("<");
    let data;
    if (soapui) {
      data = await postJson("/api/import/soapui", { xml: text });
    } else {
      let document;
      try {
        document = JSON.parse(text);
      } catch (error) {
        // a YAML OpenAPI file is refused with an explanation instead of a cryptic JSON error
        if (/\.ya?ml$/i.test(file.name)) {
          data = await postJson("/api/rest/import/openapi", { text });
          await refreshServices();
          showModeTab("rest");
          notify(openapiSummary(data));
          return;
        }
        throw new Error("فایل JSON معتبر نیست");
      }
      if (openapi_rulesLike(document)) {
        // an OpenAPI document: the methods land in the REST world only
        data = await postJson("/api/rest/import/openapi", { text });
        await refreshServices();
        showModeTab("rest");
        notify(openapiSummary(data));
        return;
      }
      if (postmanCollectionLike(document)) {
        // a Postman collection: the methods land in the REST world only
        if (file.size > 10 * 1024 * 1024) throw new Error("حجم فایل Postman بیشتر از ۱۰ مگابایت است.");
        let response;
        try {
          response = await fetch("/api/rest/import/postman", {
            method: "POST",
            headers: { "Content-Type": "application/octet-stream" },
            body: file,
          });
        } catch (error) {
          if (!(error instanceof TypeError)) throw error;
          throw new Error("ارتباط با برنامه هنگام ارسال فایل Postman قطع شد. مطمئن شوید API Lab باز است و فهرست سرویس‌های REST را بررسی کنید.");
        }
        data = await readJson(response);
        await refreshServices();
        showModeTab("rest");
        notify(openapiSummary(data));
        return;
      }
      data = await postJson("/api/import/app", document);
    }
    await loadProfileSummaries();
    await refreshServices();
    notify(importSummary(data, soapui));
  } catch (error) {
    showMessage(error.message);
  }
}

/* detection of the two REST import formats, kept beside the importer that uses them */
function openapi_rulesLike(document) {
  return Boolean(document) && typeof document === "object"
    && (("openapi" in document) || ("swagger" in document)) && ("paths" in document);
}

function postmanCollectionLike(document) {
  const info = document && typeof document === "object" ? document.info : null;
  return Boolean(info && typeof info === "object" && typeof info.schema === "string"
    && info.schema.includes("v2.1") && Array.isArray(document.item));
}

function openapiSummary(data) {
  const skipped = data.warnings && data.warnings.length ? `، ${data.warnings.length} هشدار` : "";
  return `${data.imported} متد REST از «${data.title}» وارد شد${skipped}`;
}

/* ----- form profiles: a saved state of the whole SOAP or REST form, chosen from the dropdown beside the page's main button ----- */

const FORM_PROFILE_NEW = "__new__";
const FORM_PROFILE_MAX_NAME = 100;
// one profile serves SOAP, REST and the dashboard: the list, the open profile and the busy flag are shared by both
// bars (each form keeps only its own baseline, to know what changed since the last save)
const profileHub = { list: [], activeId: "", name: "", busy: false, serverActive: "" };
const formProfileBars = { soap: { baseline: "" }, rest: { baseline: "" } };
for (const bar of Object.values(formProfileBars)) {
  for (const key of ["list", "activeId", "name", "busy"]) {
    Object.defineProperty(bar, key, { get: () => profileHub[key], set: (value) => { profileHub[key] = value; } });
  }
}
let restoringSoapProfile = false;  // true while a saved SOAP profile reads its method list
let soapFormDefaults = null;       // the texts the SOAP form shows with no method chosen, kept from the first load

function profileParts(kind) {
  return {
    select: el(`${kind}ProfileSelect`),
    save: el(`${kind}ProfileSave`),
    rename: el(`${kind}ProfileRename`),
    remove: el(`${kind}ProfileDelete`),
    dirty: el(`${kind}ProfileDirty`),
    backupFull: el(`${kind}ProfileBackupFull`),
    restore: el(`${kind}ProfileRestore`),
  };
}

// what each form saves and restores: its collector, its applier, and its blank state
const FORM_PROFILE_FORMS = {
  soap: { collect: soapProfileState, apply: applySoapProfile, clear: clearSoapForm },
  rest: { collect: restProfileState, apply: applyRestProfile, clear: clearRestForm },
};

function formSnapshot(kind) {
  return JSON.stringify(FORM_PROFILE_FORMS[kind].collect());
}

// one of the forms differs from the state last saved (or from the blank form when no profile is open)
function formProfileDirty() {
  return Object.keys(FORM_PROFILE_FORMS).some((kind) => formSnapshot(kind) !== formProfileBars[kind].baseline);
}

function activeFormProfile() {
  return profileHub.list.find((item) => item.id === profileHub.activeId) || null;
}

function markFormsSaved() {
  for (const kind of Object.keys(FORM_PROFILE_FORMS)) formProfileBars[kind].baseline = formSnapshot(kind);
}

// the open profile saves itself a moment after the last change, so values typed in the forms (auth, body, headers...)
// are there the next time without pressing save; the save button stays for a save right now
let profileAutosaveTimer = null;
function scheduleProfileAutosave() {
  clearTimeout(profileAutosaveTimer);
  profileAutosaveTimer = setTimeout(autosaveFormProfile, 1500);
}

async function autosaveFormProfile() {
  if (profileHub.busy || !profileHub.activeId || !formProfileDirty()) return;
  try {
    await saveFormProfile({ quiet: true });
  } catch (error) {
    // the next change tries again, and the save button still shows that something is unsaved
  }
}

function refreshFormProfileDirty() {
  const dirty = !profileHub.busy && formProfileDirty();
  if (dirty && profileHub.activeId) scheduleProfileAutosave();
  for (const kind of Object.keys(FORM_PROFILE_FORMS)) {
    const parts = profileParts(kind);
    parts.dirty.hidden = !dirty;
    parts.dirty.title = profileHub.activeId
      ? "تغییرات ذخیره‌نشده"
      : "برای ذخیره تغییرات پروفایل ایجاد کنید";
    parts.save.classList.toggle("is-dirty", dirty);
  }
}

// the list: the profiles in the order they were made, then the "add" entry, which always stays last
function renderProfileBarFor(kind) {
  const parts = profileParts(kind);
  setProfileAvatar(kind);
  const options = [];
  if (!profileHub.activeId && profileHub.list.length === 0) {
    const placeholder = new Option("— پروفایلی انتخاب نشده —", "");
    placeholder.disabled = true;
    options.push(placeholder);
  }
  for (const item of profileHub.list) options.push(new Option(item.name, item.id));
  options.push(new Option("+ افزودن پروفایل جدید", FORM_PROFILE_NEW));
  parts.select.replaceChildren(...options);
  parts.select.value = profileHub.activeId || (profileHub.list[0] ? profileHub.list[0].id : "");
  parts.select.disabled = profileHub.busy;
  const hasActive = profileHub.activeId !== "";
  for (const button of [parts.save, parts.rename, parts.remove, parts.backupFull]) {
    button.disabled = !hasActive || profileHub.busy;
  }
  parts.restore.disabled = profileHub.busy;
}

function renderFormProfileBar() {
  for (const kind of Object.keys(FORM_PROFILE_FORMS)) renderProfileBarFor(kind);
  refreshFormProfileDirty();
}

async function reloadFormProfiles() {
  const data = await readJson(await fetch("/api/form-profiles", { cache: "no-store" }));
  profileHub.list = data.profiles;
  profileHub.serverActive = data.active || "";
  renderFormProfileBar();
}

// once a profile exists one of them is always open: the one that was open last time, else the first
async function openFirstFormProfileIfNone(kind) {
  if (profileHub.activeId || profileHub.list.length === 0) return;
  const known = profileHub.list.some((item) => item.id === profileHub.serverActive);
  const id = known ? profileHub.serverActive : profileHub.list[0].id;
  await withFormProfileLock(kind, () => openFormProfile(kind, id));
}

// one action at a time; both bars are redrawn when it ends, also after an error
async function withFormProfileLock(kind, task) {
  if (profileHub.busy) return undefined;
  profileHub.busy = true;
  renderFormProfileBar();
  try {
    return await task();
  } finally {
    profileHub.busy = false;
    renderFormProfileBar();
  }
}

// a change that is not saved is warned about before the forms move to another profile or a blank one
async function confirmLeaveFormProfile(kind) {
  if (!formProfileDirty()) return true;
  const active = activeFormProfile();
  const label = active ? `پروفایل «${active.name}»` : "فرم فعلی";
  return confirmDialog(
    `تغییرات ذخیره‌نشده‌ی ${label} از بین می‌رود. برای نگه داشتن آن‌ها، اول دکمه‌ی ذخیره را بزنید.`,
    { title: "تغییرات ذخیره‌نشده", okText: "ادامه بدون ذخیره", danger: true },
  );
}

async function onFormProfileSelect(kind) {
  const value = profileParts(kind).select.value;
  if (value === profileHub.activeId) return renderFormProfileBar();
  if (value === FORM_PROFILE_NEW) return createFormProfile(kind);
  if (!(await confirmLeaveFormProfile(kind))) return renderFormProfileBar();
  return withFormProfileLock(kind, () => openFormProfile(kind, value));
}

// the services, selected services, schedules and dashboard belong to the open profile: read them again after a switch
async function reloadWorkspaceViews() {
  await refreshServices();
  if (!el("viewDashboard").hidden) {
    renderDashboardPickers();
    renderSchedPicker();
    loadDashboard();
    loadSchedules();
    loadBale();
  }
}

function clearAllForms() {
  lastInputs.soap = {};  // another profile has its own remembered inputs
  lastInputs.rest = {};
  state.soapMemoryKey = null;
  for (const kind of Object.keys(FORM_PROFILE_FORMS)) FORM_PROFILE_FORMS[kind].clear();
  markFormsSaved();
}

// opening a profile switches the whole program: the server points its stores at the profile's workspace, and both
// the SOAP and the REST form take the state saved with the profile
async function openFormProfile(kind, id) {
  await postJson("/api/profiles/activate", { id });
  const data = await readJson(await fetch(`/api/form-profile?id=${encodeURIComponent(id)}`, { cache: "no-store" }));
  profileHub.activeId = id;
  profileHub.name = data.name;
  for (const form of Object.keys(FORM_PROFILE_FORMS)) {
    try {
      await FORM_PROFILE_FORMS[form].apply({ id: data.id, name: data.name, state: data.states[form] });
    } catch (error) {
      showMessage(error.message);
    }
  }
  markFormsSaved();
  if ((data.secrets_unavailable || []).length) {
    showMessage("رمزهای این پروفایل روی این رایانه باز نمی‌شوند (روی سیستم دیگری ذخیره شده‌اند). رمزها را دوباره وارد کنید.");
  }
  await reloadWorkspaceViews();
}

// "+ افزودن": only the name is asked; the new profile starts with blank forms and an empty workspace
async function createFormProfile(kind) {
  // a new profile has its own account fields: the dialog opens empty
  const name = await askProfileName("افزودن پروفایل جدید", "", profileHub.list.map((item) => item.name), { card: {}, avatar: "user" });
  if (name === null) return renderFormProfileBar();
  const account = dialogAccount();
  const avatar = selectedAvatarId();
  if (!(await confirmLeaveFormProfile(kind))) return renderFormProfileBar();
  return withFormProfileLock(kind, async () => {
    const created = await postJson("/api/form-profiles/create", { name, avatar, ...account });
    profileHub.list.push({ id: created.id, name: created.name, avatar });
    profileHub.activeId = created.id;
    profileHub.name = created.name;
    clearAllForms();
    renderFormProfileBar();
    await reloadWorkspaceViews();
    notify("پروفایل ساخته شد");
  });
}

// saving keeps both forms: the SOAP form and the REST form of the profile
async function saveFormProfile(options = {}) {
  const id = profileHub.activeId;
  if (!id) return;
  const snapshots = {};
  const states = {};
  for (const kind of Object.keys(FORM_PROFILE_FORMS)) {
    snapshots[kind] = formSnapshot(kind);
    states[kind] = JSON.parse(snapshots[kind]);
  }
  await postJson("/api/form-profiles/save", { id, states });
  if (profileHub.activeId === id) {  // what was typed while the request was running stays marked as unsaved
    for (const kind of Object.keys(FORM_PROFILE_FORMS)) formProfileBars[kind].baseline = snapshots[kind];
    refreshFormProfileDirty();
  }
  if (!options.quiet) notify("پروفایل ذخیره شد");
}

async function renameFormProfile(kind) {
  const active = activeFormProfile();
  if (!active) return;
  // editing opens the same dialog as adding: name, account fields and picture
  const data = await readJson(await fetch("/api/form-profiles", { cache: "no-store" }));
  let account = data.profiles.find((item) => item.id === active.id) || {};
  if (account.username === undefined) {  // made before accounts were per profile: the shared card is shown
    account = (await readJson(await fetch("/api/user-profile", { cache: "no-store" }))).profile;
  }
  const others = profileHub.list.filter((item) => item.id !== active.id).map((item) => item.name);
  const name = await askProfileName("ویرایش پروفایل", active.name, others, { card: account, avatar: active.avatar || "user" });
  if (name === null) return;
  const entered = dialogAccount();
  const avatar = selectedAvatarId();
  await withFormProfileLock(kind, async () => {
    const renamed = await postJson("/api/form-profiles/rename", { id: active.id, name, avatar, ...entered });
    active.name = renamed.name;
    active.avatar = renamed.avatar || avatar;
    profileHub.name = renamed.name;
    notify("پروفایل به‌روز شد");
  });
}

async function deleteFormProfile(kind) {
  const active = activeFormProfile();
  if (!active) return;
  const dirty = formProfileDirty();
  const ok = await confirmDialog(
    `پروفایل «${active.name}» با همه‌ی اطلاعاتش از برنامه حذف می‌شود: فرم‌های ذخیره‌شده، رمز و توکن‌ها، سرویس‌ها، سرویس‌های منتخب، زمان‌بندی‌ها و اطلاعات داشبورد.\n` +
      "اگر ممکن است بعداً لازم شود، اول از پروفایل پشتیبان بگیرید." +
      (dirty ? "\nتغییرات ذخیره‌نشده‌ی فرم‌ها هم از بین می‌رود." : ""),
    { title: "حذف پروفایل؟", okText: "حذف", danger: true },
  );
  if (!ok) return;
  await withFormProfileLock(kind, async () => {
    const result = await postJson("/api/form-profiles/delete", { id: active.id });
    profileHub.list = profileHub.list.filter((item) => item.id !== active.id);
    profileHub.activeId = "";
    profileHub.name = "";
    const next = profileHub.list.find((item) => item.id === result.active) || profileHub.list[0];
    if (next) {
      await openFormProfile(kind, next.id);
    } else {
      clearAllForms();
      await reloadWorkspaceViews();
    }
    notify("پروفایل حذف شد");
  });
}

/* ----- backup of a profile: one file with its forms, services, schedules, dashboard history and Bale settings ----- */

async function exportProfileBackup(kind, withSecrets) {
  const active = activeFormProfile();
  if (!active) return;
  if (formProfileDirty()) {
    const ok = await confirmDialog(
      "تغییرات ذخیره‌نشده‌ی فرم‌ها در فایل پشتیبان نمی‌آید. اول ذخیره شود؟",
      { title: "تغییرات ذخیره‌نشده", okText: "ذخیره و پشتیبان‌گیری" },
    );
    if (!ok) return;
    await withFormProfileLock(kind, () => saveFormProfile());
  }
  window.location.href = `/api/profile/backup?id=${encodeURIComponent(active.id)}&secrets=${withSecrets ? 1 : 0}`;
  notify(withSecrets ? "پشتیبان با رمزها ساخته شد؛ فایل را جای امنی نگه دارید" : "پشتیبان بدون رمزها ساخته شد");
}

async function restoreProfileBackup(kind, file) {
  if (!file) return;
  if (!(await confirmLeaveFormProfile(kind))) return;
  await withFormProfileLock(kind, async () => {
    const response = await fetch("/api/profile/restore", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: file,
    });
    const data = await readJson(response);
    await reloadFormProfiles();
    await openFormProfile(kind, data.id);
    const counts = data.imported || {};
    notify(`پروفایل «${data.name}» با ${counts.services || 0} سرویس بارگذاری شد` +
      (data.includes_secrets ? "" : "؛ رمزها در این پشتیبان نبود و باید دوباره وارد شوند"));
  });
}

/* a small dialog that asks only for the name: returns the name, or null when it is cancelled */
// the account fields in the profile dialog: the same rules as the server, so the person sees the reason at once
// the pictures a profile can show: round badges with a coloured background, a gloss, a soft shadow and a small
// multi-coloured illustration (gradients only, no images, so it works offline). "@@" in a picture is replaced by an id
// prefix that is new for every use, so several copies of one picture can share a page.
// the neural-network picture: three layers of nodes joined by lines, built from the node positions
const NEURAL_ART = (() => {
  const input = [[6.4, 8.2], [6.4, 12], [6.4, 15.8]];
  const hidden = [[12, 6.9], [12, 12], [12, 17.1]];
  const output = [[17.6, 9.6], [17.6, 14.4]];
  let lines = "";
  for (const a of input) for (const b of hidden) lines += `M${a[0]} ${a[1]}L${b[0]} ${b[1]}`;
  for (const a of hidden) for (const b of output) lines += `M${a[0]} ${a[1]}L${b[0]} ${b[1]}`;
  const dots = (points, r, fill) => points.map((pt) => `<circle cx="${pt[0]}" cy="${pt[1]}" r="${r}" fill="${fill}"/>`).join("");
  return `<defs><radialGradient id="@@nd" cx="0.35" cy="0.3" r="0.9"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#67e8f9"/></radialGradient></defs>`
    + `<path d="${lines}" fill="none" stroke="#ffffff" stroke-opacity=".4" stroke-width=".5"/>`
    + dots(hidden, 2.5, "#22d3ee").replace(/fill="#22d3ee"/g, 'fill="#22d3ee" fill-opacity=".28"')
    + dots(input, 1.5, "url(#@@nd)") + dots(hidden, 1.6, "url(#@@nd)") + dots(output, 1.5, "#f9a8d4");
})();

const PROFILE_AVATARS = [
  { id: "user", label: "کاربر", bg1: "#5eead4", bg2: "#0f766e", art:
    '<defs><linearGradient id="@@sk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe2c4"/><stop offset="1" stop-color="#f2b283"/></linearGradient>'
    + '<linearGradient id="@@sh" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#cfe6f5"/></linearGradient></defs>'
    + '<path d="M4.8 20.6c0-4 3.3-6.7 7.2-6.7s7.2 2.7 7.2 6.7z" fill="url(#@@sh)"/>'
    + '<path d="M10.2 14.1h3.6v1.4a1.8 1.8 0 0 1-3.6 0z" fill="#e9a878"/>'
    + '<circle cx="12" cy="9.4" r="3.8" fill="url(#@@sk)"/>'
    + '<path d="M8.1 9.6c-.2-3 1.8-4.8 4.1-4.8 2.4 0 4.1 1.6 3.8 4.6-.9-1.4-2.2-2.2-3.9-2.2-1.7 0-3 .9-4 2.4z" fill="#3b2a20"/>'
    + '<circle cx="10.7" cy="9.9" r=".5" fill="#3b2a20"/><circle cx="13.3" cy="9.9" r=".5" fill="#3b2a20"/>'
    + '<path d="M10.9 11.5q1.1.8 2.2 0" fill="none" stroke="#b8714a" stroke-width=".6" stroke-linecap="round"/>' },
  { id: "engineer_m", label: "مهندس کامپیوتر (مرد)", bg1: "#60a5fa", bg2: "#1e3a8a", art:
    '<defs><linearGradient id="@@sk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe2c4"/><stop offset="1" stop-color="#eeac7b"/></linearGradient>'
    + '<linearGradient id="@@sh" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#475569"/><stop offset="1" stop-color="#1e293b"/></linearGradient></defs>'
    + '<path d="M4.6 20.6c0-4 3.3-6.7 7.4-6.7s7.4 2.7 7.4 6.7z" fill="url(#@@sh)"/>'
    + '<path d="M10.3 14.1h3.4v1.3a1.7 1.7 0 0 1-3.4 0z" fill="#e0a272"/>'
    + '<path d="M10.3 17.2l-.9.9.9.9M13.7 17.2l.9.9-.9.9M12.6 16.9l-1.2 2.4" fill="none" stroke="#22d3ee" stroke-width=".7" stroke-linecap="round" stroke-linejoin="round"/>'
    + '<circle cx="12" cy="9.4" r="3.7" fill="url(#@@sk)"/>'
    + '<path d="M8.2 9.2c-.3-3 1.7-4.7 3.9-4.7 2.3 0 4.2 1.6 3.7 4.7-.8-1.5-2.1-2.3-3.7-2.3-1.7 0-2.9.8-3.9 2.3z" fill="#2b1d16"/>'
    + '<rect x="8.7" y="8.8" width="2.9" height="2.2" rx=".7" fill="#ffffff" fill-opacity=".3" stroke="#111827" stroke-width=".5"/><rect x="12.4" y="8.8" width="2.9" height="2.2" rx=".7" fill="#ffffff" fill-opacity=".3" stroke="#111827" stroke-width=".5"/><path d="M11.6 9.7h.8" fill="none" stroke="#111827" stroke-width=".5"/>'
    + '<path d="M10.9 11.9q1.1.7 2.2 0" fill="none" stroke="#b8714a" stroke-width=".55" stroke-linecap="round"/>' },
  { id: "engineer_f", label: "مهندس کامپیوتر (زن)", bg1: "#c4b5fd", bg2: "#5b21b6", art:
    '<defs><linearGradient id="@@sk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe2c4"/><stop offset="1" stop-color="#eeac7b"/></linearGradient>'
    + '<linearGradient id="@@hr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8b4a24"/><stop offset="1" stop-color="#4a2511"/></linearGradient>'
    + '<linearGradient id="@@bl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f9a8d4"/><stop offset="1" stop-color="#be185d"/></linearGradient></defs>'
    + '<path d="M7 9.8c0-3.7 2-5.8 5-5.8s5 2.1 5 5.8v5.7c0 1.1-.9 1.9-1.9 1.9H8.9c-1 0-1.9-.8-1.9-1.9z" fill="url(#@@hr)"/>'
    + '<path d="M4.8 20.6c0-3.9 3.2-6.4 7.2-6.4s7.2 2.5 7.2 6.4z" fill="url(#@@bl)"/>'
    + '<path d="M10.3 13.8h3.4v1.4a1.7 1.7 0 0 1-3.4 0z" fill="#e0a272"/>'
    + '<path d="M10.4 17.3l-.9.9.9.9M13.6 17.3l.9.9-.9.9M12.6 17l-1.2 2.4" fill="none" stroke="#ffffff" stroke-width=".7" stroke-linecap="round" stroke-linejoin="round"/>'
    + '<circle cx="12" cy="9.6" r="3.5" fill="url(#@@sk)"/>'
    + '<path d="M8.4 9.4c.2-2.6 1.6-4 3.6-4s3.4 1.4 3.6 4c-.9-1.2-2.2-1.8-3.6-1.8-1.5 0-2.7.6-3.6 1.8z" fill="url(#@@hr)"/>'
    + '<circle cx="10.5" cy="10" r="1.3" fill="#ffffff" fill-opacity=".3" stroke="#111827" stroke-width=".5"/><circle cx="13.5" cy="10" r="1.3" fill="#ffffff" fill-opacity=".3" stroke="#111827" stroke-width=".5"/><path d="M11.8 10h.4" fill="none" stroke="#111827" stroke-width=".5"/>'
    + '<path d="M10.9 11.9q1.1.7 2.2 0" fill="none" stroke="#c0555a" stroke-width=".55" stroke-linecap="round"/>' },
  { id: "engineer_h", label: "مهندس کامپیوتر (با روسری)", bg1: "#6ee7b7", bg2: "#065f46", art:
    '<defs><linearGradient id="@@sk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe2c4"/><stop offset="1" stop-color="#eeac7b"/></linearGradient>'
    + '<linearGradient id="@@hj" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d8b4fe"/><stop offset="1" stop-color="#7e22ce"/></linearGradient>'
    + '<linearGradient id="@@sh" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#d4e4f0"/></linearGradient></defs>'
    + '<path d="M4.8 20.6c0-3.9 3.2-6.4 7.2-6.4s7.2 2.5 7.2 6.4z" fill="url(#@@sh)"/>'
    + '<path d="M12 4.2c-3.5 0-5.8 2.5-5.8 6 0 2.3.8 4 1.8 5.2l-1.2 4.2c-.1.9.6 1.6 1.4 1.6h7.6c.8 0 1.5-.7 1.4-1.6L16 15.4c1-1.2 1.8-2.9 1.8-5.2 0-3.5-2.3-6-5.8-6z" fill="url(#@@hj)"/>'
    + '<path d="M10.6 17.8l-.9.9.9.9M13.4 17.8l.9.9-.9.9M12.5 17.5l-1 2.4" fill="none" stroke="#ffffff" stroke-width=".7" stroke-linecap="round" stroke-linejoin="round"/>'
    + '<ellipse cx="12" cy="10.7" rx="3.3" ry="3.8" fill="url(#@@sk)"/>'
    + '<circle cx="10.6" cy="10.3" r="1.2" fill="#ffffff" fill-opacity=".3" stroke="#111827" stroke-width=".5"/><circle cx="13.4" cy="10.3" r="1.2" fill="#ffffff" fill-opacity=".3" stroke="#111827" stroke-width=".5"/><path d="M11.8 10.3h.4" fill="none" stroke="#111827" stroke-width=".5"/>'
    + '<path d="M10.9 12.2q1.1.7 2.2 0" fill="none" stroke="#c0555a" stroke-width=".55" stroke-linecap="round"/>' },
  { id: "ai", label: "هوش مصنوعی (ربات)", bg1: "#22d3ee", bg2: "#155e75", art:
    '<defs><linearGradient id="@@mt" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f8fafc"/><stop offset="1" stop-color="#94a3b8"/></linearGradient></defs>'
    + '<path d="M12 7.2V4.8" fill="none" stroke="#64748b" stroke-width=".8" stroke-linecap="round"/><circle cx="12" cy="4.2" r="1.1" fill="#f43f5e"/><circle cx="12" cy="4.2" r="1.9" fill="#f43f5e" fill-opacity=".28"/>'
    + '<rect x="4.6" y="10" width="1.6" height="3.6" rx=".6" fill="#64748b"/><rect x="17.8" y="10" width="1.6" height="3.6" rx=".6" fill="#64748b"/>'
    + '<rect x="6.2" y="7.2" width="11.6" height="9.4" rx="3" fill="url(#@@mt)"/>'
    + '<rect x="7.8" y="9" width="8.4" height="5.6" rx="2" fill="#0f172a"/>'
    + '<circle cx="10.2" cy="11.4" r="1.7" fill="#22d3ee" fill-opacity=".3"/><circle cx="13.8" cy="11.4" r="1.7" fill="#22d3ee" fill-opacity=".3"/><circle cx="10.2" cy="11.4" r="1" fill="#67e8f9"/><circle cx="13.8" cy="11.4" r="1" fill="#67e8f9"/>'
    + '<path d="M10.6 13.4h2.8" fill="none" stroke="#22d3ee" stroke-width=".6" stroke-linecap="round"/>'
    + '<rect x="9.6" y="16.4" width="4.8" height="1.8" rx=".6" fill="#64748b"/><path d="M7.4 19.6c.6-1.1 2.3-1.6 4.6-1.6s4 .5 4.6 1.6z" fill="url(#@@mt)"/>' },
  { id: "neural", label: "شبکه‌ی عصبی", bg1: "#a78bfa", bg2: "#312e81", art: NEURAL_ART },
  { id: "chip", label: "پردازنده", bg1: "#34d399", bg2: "#064e3b", art:
    '<defs><linearGradient id="@@cb" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#334155"/><stop offset="1" stop-color="#0f172a"/></linearGradient>'
    + '<linearGradient id="@@cr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a5f3fc"/><stop offset="1" stop-color="#06b6d4"/></linearGradient></defs>'
    + '<path d="M9.2 5.2v1.8M12 5.2v1.8M14.8 5.2v1.8M9.2 17v1.8M12 17v1.8M14.8 17v1.8M5.2 9.2h1.8M5.2 12h1.8M5.2 14.8h1.8M17 9.2h1.8M17 12h1.8M17 14.8h1.8" fill="none" stroke="#fbbf24" stroke-width=".9" stroke-linecap="round"/>'
    + '<rect x="7" y="7" width="10" height="10" rx="1.8" fill="url(#@@cb)" stroke="#22d3ee" stroke-opacity=".6" stroke-width=".5"/>'
    + '<rect x="9.4" y="9.4" width="5.2" height="5.2" rx="1" fill="url(#@@cr)"/><rect x="10.6" y="10.6" width="2.8" height="2.8" rx=".5" fill="#ffffff" fill-opacity=".55"/>' },
  { id: "code", label: "کدنویس", bg1: "#64748b", bg2: "#0f172a", art:
    '<rect x="4.2" y="5.4" width="15.6" height="13.2" rx="2.2" fill="#0f172a" stroke="#475569" stroke-width=".6"/>'
    + '<path d="M4.2 7.6a2.2 2.2 0 0 1 2.2-2.2h11.2a2.2 2.2 0 0 1 2.2 2.2v.8H4.2z" fill="#1e293b"/>'
    + '<circle cx="6.5" cy="6.9" r=".6" fill="#f87171"/><circle cx="8.3" cy="6.9" r=".6" fill="#fbbf24"/><circle cx="10.1" cy="6.9" r=".6" fill="#4ade80"/>'
    + '<path d="M9.6 11.2l-2.6 2.4 2.6 2.4M14.4 11.2l2.6 2.4-2.6 2.4" fill="none" stroke="#38bdf8" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>'
    + '<path d="M12.9 10.6l-1.8 6" fill="none" stroke="#f472b6" stroke-width="1.1" stroke-linecap="round"/>' },
  { id: "database", label: "پایگاه داده", bg1: "#fcd34d", bg2: "#b45309", art:
    '<defs><linearGradient id="@@db" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#38bdf8"/><stop offset="1" stop-color="#1d4ed8"/></linearGradient></defs>'
    + '<path d="M6 7.4v9.2c0 1.3 2.7 2.4 6 2.4s6-1.1 6-2.4V7.4z" fill="url(#@@db)"/>'
    + '<path d="M6 11.2c0 1.3 2.7 2.4 6 2.4s6-1.1 6-2.4M6 14.8c0 1.3 2.7 2.4 6 2.4s6-1.1 6-2.4" fill="none" stroke="#ffffff" stroke-opacity=".55" stroke-width=".6"/>'
    + '<ellipse cx="12" cy="7.4" rx="6" ry="2.3" fill="#bae6fd"/><ellipse cx="12" cy="7.2" rx="4.2" ry="1.3" fill="#ffffff" fill-opacity=".6"/>' },
  { id: "cloud", label: "ابر", bg1: "#7dd3fc", bg2: "#0369a1", art:
    '<defs><linearGradient id="@@cl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#c7e2fb"/></linearGradient></defs>'
    + '<path d="M7.6 18a3.8 3.8 0 0 1-.4-7.6 5.2 5.2 0 0 1 10 .9 3.4 3.4 0 0 1 .2 6.7z" fill="url(#@@cl)"/>'
    + '<path d="M12 16V11.4M9.9 13.3l2.1-2.1 2.1 2.1" fill="none" stroke="#2563eb" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/>' },
  { id: "bug", label: "باگ‌یاب", bg1: "#bbf7d0", bg2: "#166534", art:
    '<defs><radialGradient id="@@bg2" cx="0.35" cy="0.3" r="0.9"><stop offset="0" stop-color="#fb7185"/><stop offset="1" stop-color="#be123c"/></radialGradient></defs>'
    + '<path d="M10.8 5.4L9.5 3.9M13.2 5.4l1.3-1.5M7.4 11l-2.4-1M7.2 13.6H4.6M7.6 16.2l-2.2 1.3M16.6 11l2.4-1M16.8 13.6h2.6M16.4 16.2l2.2 1.3" fill="none" stroke="#1f2937" stroke-width=".8" stroke-linecap="round"/>'
    + '<ellipse cx="12" cy="13.4" rx="5" ry="5.6" fill="url(#@@bg2)"/><path d="M12 8v10.8" fill="none" stroke="#7f1d1d" stroke-width=".7"/>'
    + '<circle cx="12" cy="7.6" r="2.3" fill="#1f2937"/>'
    + '<circle cx="9.7" cy="11.2" r="1" fill="#1f2937"/><circle cx="14.3" cy="11.2" r="1" fill="#1f2937"/><circle cx="9.7" cy="15.4" r="1" fill="#1f2937"/><circle cx="14.3" cy="15.4" r="1" fill="#1f2937"/>' },
  { id: "gear", label: "چرخ‌دنده", bg1: "#fdba74", bg2: "#9a3412", art:
    '<defs><radialGradient id="@@gr" cx="0.35" cy="0.3" r="0.9"><stop offset="0" stop-color="#f1f5f9"/><stop offset="1" stop-color="#64748b"/></radialGradient></defs>'
    + '<g fill="#94a3b8"><rect x="10.6" y="3.4" width="2.8" height="3.4" rx=".7"/><rect x="10.6" y="3.4" width="2.8" height="3.4" rx=".7" transform="rotate(45 12 12)"/><rect x="10.6" y="3.4" width="2.8" height="3.4" rx=".7" transform="rotate(90 12 12)"/><rect x="10.6" y="3.4" width="2.8" height="3.4" rx=".7" transform="rotate(135 12 12)"/><rect x="10.6" y="3.4" width="2.8" height="3.4" rx=".7" transform="rotate(180 12 12)"/><rect x="10.6" y="3.4" width="2.8" height="3.4" rx=".7" transform="rotate(225 12 12)"/><rect x="10.6" y="3.4" width="2.8" height="3.4" rx=".7" transform="rotate(270 12 12)"/><rect x="10.6" y="3.4" width="2.8" height="3.4" rx=".7" transform="rotate(315 12 12)"/></g>'
    + '<circle cx="12" cy="12" r="5.8" fill="url(#@@gr)"/><circle cx="12" cy="12" r="2.4" fill="#0f172a"/><circle cx="12" cy="12" r="1.1" fill="#94a3b8"/>' },
  { id: "lab", label: "آزمایشگاه", bg1: "#a5b4fc", bg2: "#3730a3", art:
    '<defs><linearGradient id="@@gl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ffffff" stop-opacity=".95"/><stop offset="1" stop-color="#bae6fd" stop-opacity=".9"/></linearGradient>'
    + '<linearGradient id="@@lq" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6ee7b7"/><stop offset="1" stop-color="#059669"/></linearGradient></defs>'
    + '<path d="M10 4.2h4v4.3l3.9 7.2a2 2 0 0 1-1.8 3H7.9a2 2 0 0 1-1.8-3L10 8.5z" fill="url(#@@gl)"/>'
    + '<path d="M8.4 14.2h7.2l1.9 3.5a1 1 0 0 1-.9 1.5H7.4a1 1 0 0 1-.9-1.5z" fill="url(#@@lq)"/>'
    + '<rect x="9.4" y="3.6" width="5.2" height="1.1" rx=".5" fill="#e0f2fe"/>'
    + '<circle cx="10.6" cy="16.4" r=".6" fill="#ffffff" fill-opacity=".8"/><circle cx="13.2" cy="15.6" r=".45" fill="#ffffff" fill-opacity=".8"/><circle cx="12.4" cy="17.6" r=".4" fill="#ffffff" fill-opacity=".8"/>'
    + '<circle cx="15.8" cy="3.2" r=".5" fill="#ffffff"/><circle cx="17.2" cy="5.4" r=".35" fill="#ffffff"/>' },
  { id: "planet", label: "سیاره", bg1: "#6d28d9", bg2: "#0f172a", art:
    '<defs><radialGradient id="@@pl" cx="0.35" cy="0.3" r="0.9"><stop offset="0" stop-color="#fdba74"/><stop offset="1" stop-color="#c2410c"/></radialGradient></defs>'
    + '<circle cx="12" cy="12" r="4.9" fill="url(#@@pl)"/>'
    + '<path d="M7.6 10.4c2.8.9 5.6.9 8.8 0M7.2 13.2c3 1 6.2 1 9.6 0" fill="none" stroke="#7c2d12" stroke-opacity=".35" stroke-width=".7"/>'
    + '<ellipse cx="12" cy="12" rx="8.6" ry="2.6" transform="rotate(-22 12 12)" fill="none" stroke="#fde68a" stroke-width="1.2" stroke-opacity=".9"/>'
    + '<circle cx="5.2" cy="6" r=".4" fill="#ffffff"/><circle cx="18.8" cy="17.6" r=".4" fill="#ffffff"/><circle cx="17.6" cy="5.6" r=".3" fill="#ffffff"/>' },
  { id: "rocket", label: "موشک", bg1: "#93c5fd", bg2: "#1d4ed8", art:
    '<defs><linearGradient id="@@fl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff3a0"/><stop offset="1" stop-color="#ff6b35"/></linearGradient>'
    + '<linearGradient id="@@bd" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#cbd5e1"/></linearGradient></defs>'
    + '<path d="M10.4 16.6c.3 1.7 1.1 2.8 1.6 3.7.5-.9 1.3-2 1.6-3.7z" fill="url(#@@fl)"/>'
    + '<path d="M8.7 12.8l-2.5 3.7 3.2-.5zM15.3 12.8l2.5 3.7-3.2-.5z" fill="#ef4444"/>'
    + '<path d="M12 3.2c2.6 1.8 3.9 4.4 3.9 8.2l-1.2 4.8H9.3l-1.2-4.8c0-3.8 1.3-6.4 3.9-8.2z" fill="url(#@@bd)"/>'
    + '<path d="M12 3.2c1.2.8 2.1 1.9 2.8 3.4H9.2c.7-1.5 1.6-2.6 2.8-3.4z" fill="#ef4444"/>'
    + '<circle cx="12" cy="10.2" r="1.9" fill="#1e3a8a"/><circle cx="11.4" cy="9.6" r=".6" fill="#93c5fd"/>' },
  { id: "shield", label: "سپر", bg1: "#6ee7b7", bg2: "#047857", art:
    '<defs><linearGradient id="@@go" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe9a3"/><stop offset="1" stop-color="#e8a317"/></linearGradient>'
    + '<linearGradient id="@@bl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7dd3fc"/><stop offset="1" stop-color="#1d4ed8"/></linearGradient></defs>'
    + '<path d="M12 3.5l6.8 2.6v5.2c0 4.5-2.9 7.6-6.8 9.4-3.9-1.8-6.8-4.9-6.8-9.4V6.1z" fill="url(#@@go)"/>'
    + '<path d="M12 5.5l5 1.9v3.9c0 3.3-2.1 5.7-5 7.1-2.9-1.4-5-3.8-5-7.1V7.4z" fill="url(#@@bl)"/>'
    + '<path d="M9.2 12l2 2 3.6-3.9" fill="none" stroke="#ffffff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>' },
  { id: "bolt", label: "برق", bg1: "#a78bfa", bg2: "#4c1d95", art:
    '<defs><linearGradient id="@@bo" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff7b0"/><stop offset="1" stop-color="#ffb703"/></linearGradient></defs>'
    + '<path d="M13.7 3L6 13.2h4.6L9.6 21l8.1-10.6h-4.8z" fill="url(#@@bo)" stroke="#c2410c" stroke-width=".6" stroke-linejoin="round"/>'
    + '<path d="M13.2 4.8L8.2 12h3.2z" fill="#ffffff" fill-opacity=".55"/>' },
  { id: "leaf", label: "برگ", bg1: "#86efac", bg2: "#15803d", art:
    '<defs><linearGradient id="@@lf" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#d9f99d"/><stop offset="1" stop-color="#22c55e"/></linearGradient></defs>'
    + '<path d="M5.5 18.2C5.5 10.8 10 6 18.6 5.4c-.6 8.4-5.2 13.2-13.1 12.8z" fill="url(#@@lf)" stroke="#14532d" stroke-opacity=".6" stroke-width=".6" stroke-linejoin="round"/>'
    + '<path d="M5.8 18l7.4-7.6M9.2 14.6l.2-3.2M11.6 12.2l2.6-.4" fill="none" stroke="#14532d" stroke-opacity=".55" stroke-width=".9" stroke-linecap="round"/>' },
  { id: "star", label: "ستاره", bg1: "#818cf8", bg2: "#312e81", art:
    '<defs><linearGradient id="@@st" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff2a8"/><stop offset="1" stop-color="#f59e0b"/></linearGradient></defs>'
    + '<path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8L12 16.8 6.8 19.6l1-5.8-4.2-4.1 5.8-.8z" fill="url(#@@st)" stroke="#b45309" stroke-width=".6" stroke-linejoin="round"/>'
    + '<path d="M17.4 5v2.8M16 6.4h2.8" fill="none" stroke="#ffffff" stroke-width=".9" stroke-linecap="round"/>' },
  { id: "cube", label: "مکعب", bg1: "#f9a8d4", bg2: "#9d174d", art:
    '<defs><linearGradient id="@@t" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ddd6fe"/><stop offset="1" stop-color="#a78bfa"/></linearGradient>'
    + '<linearGradient id="@@l" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8b5cf6"/><stop offset="1" stop-color="#5b21b6"/></linearGradient>'
    + '<linearGradient id="@@r" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7c3aed"/><stop offset="1" stop-color="#3b0764"/></linearGradient></defs>'
    + '<path d="M12 4.2l6.6 3.7L12 11.6 5.4 7.9z" fill="url(#@@t)"/><path d="M5.4 7.9L12 11.6v8.2l-6.6-3.7z" fill="url(#@@l)"/><path d="M12 11.6l6.6-3.7v8.2L12 19.8z" fill="url(#@@r)"/>'
    + '<path d="M12 4.2l6.6 3.7v8.2L12 19.8l-6.6-3.7V7.9zM5.4 7.9L12 11.6l6.6-3.7M12 11.6v8.2" fill="none" stroke="#ffffff" stroke-opacity=".35" stroke-width=".5" stroke-linejoin="round"/>' },
  { id: "compass", label: "قطب‌نما", bg1: "#7dd3fc", bg2: "#075985", art:
    '<defs><radialGradient id="@@dl" cx="0.35" cy="0.3" r="0.9"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#cbd5e1"/></radialGradient></defs>'
    + '<circle cx="12" cy="12" r="7.6" fill="url(#@@dl)" stroke="#475569" stroke-width="1"/>'
    + '<path d="M12 5.2v1.6M12 17.2v1.6M5.2 12h1.6M17.2 12h1.6" fill="none" stroke="#475569" stroke-width=".8" stroke-linecap="round"/>'
    + '<g transform="rotate(45 12 12)"><path d="M12 6l1.9 6h-3.8z" fill="#ef4444"/><path d="M12 18l-1.9-6h3.8z" fill="#94a3b8"/></g>'
    + '<circle cx="12" cy="12" r=".9" fill="#1e293b"/>' },
  { id: "globe", label: "کره", bg1: "#5eead4", bg2: "#115e59", art:
    '<defs><radialGradient id="@@oc" cx="0.35" cy="0.3" r="0.95"><stop offset="0" stop-color="#93c5fd"/><stop offset="1" stop-color="#1d4ed8"/></radialGradient></defs>'
    + '<circle cx="12" cy="12" r="7.7" fill="url(#@@oc)"/>'
    + '<path d="M8.4 8.2c1.4-.9 3.1-.5 3.7.7.4.9-.4 1.9-1.4 2.1-1.2.3-2.7-.2-3-1.2-.2-.7.1-1.3.7-1.6z" fill="#4ade80"/>'
    + '<path d="M13.2 13c1.2-.5 2.7 0 3 1.1.3 1.1-.5 2.1-1.6 2.3-1 .2-2.1-.4-2.3-1.3-.1-.8.3-1.7.9-2.1z" fill="#4ade80"/>'
    + '<path d="M7.2 9.4a5.6 5.6 0 0 1 4-3.7" fill="none" stroke="#ffffff" stroke-opacity=".55" stroke-width=".8" stroke-linecap="round"/>' },
  { id: "flame", label: "شعله", bg1: "#475569", bg2: "#0f172a", art:
    '<defs><linearGradient id="@@o" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffb347"/><stop offset="1" stop-color="#e11d48"/></linearGradient>'
    + '<linearGradient id="@@i" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff7b0"/><stop offset="1" stop-color="#ffb703"/></linearGradient></defs>'
    + '<path d="M12 20.8c-3.8 0-6-2.8-6-6.3 0-3.8 3-5.8 4-9.6 2 1.9 2.1 3.7 2.1 3.7 1-1 1.8-2.8 1.8-2.8 2.1 2.9 4.1 5.2 4.1 8.2 0 3.6-2.4 6.8-6 6.8z" fill="url(#@@o)"/>'
    + '<path d="M12 20.2c-2 0-3.3-1.5-3.3-3.4 0-2 1.7-3 2.3-5 1.2 1.1 1.4 2.2 1.4 2.2.6-.6 1-1.6 1-1.6 1.2 1.6 2.2 2.7 2.2 4.4 0 1.9-1.6 3.4-3.6 3.4z" fill="url(#@@i)"/>' },
  { id: "moon", label: "ماه", bg1: "#6366f1", bg2: "#1e1b4b", art:
    '<defs><linearGradient id="@@mo" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fffbe0"/><stop offset="1" stop-color="#ffcf5d"/></linearGradient></defs>'
    + '<path d="M18.2 14.9A7.2 7.2 0 0 1 9.1 5.7a7.2 7.2 0 1 0 9.1 9.2z" fill="url(#@@mo)"/>'
    + '<circle cx="9" cy="14.2" r="1" fill="#e6b84a" fill-opacity=".6"/><circle cx="12.2" cy="17" r=".7" fill="#e6b84a" fill-opacity=".6"/>'
    + '<circle cx="16.4" cy="6.2" r=".6" fill="#ffffff"/><circle cx="18.6" cy="9.4" r=".45" fill="#ffffff"/><circle cx="14.2" cy="4.4" r=".4" fill="#ffffff"/>' },
];

let avatarSeq = 0;

// the markup of one picture, with its own ids
function avatarSvg(id) {
  const item = PROFILE_AVATARS.find((entry) => entry.id === id) || PROFILE_AVATARS[0];
  const uid = `av${++avatarSeq}_`;
  const markup = `<defs><linearGradient id="@@bg" x1="0%" y1="0%" x2="85%" y2="100%"><stop stop-color="${item.bg1}"/><stop offset=".85" stop-color="${item.bg2}"/></linearGradient>`
    + '<linearGradient id="@@rim" x2="75%" y2="100%"><stop stop-color="#fff" stop-opacity=".8"/><stop offset=".55" stop-color="#fff" stop-opacity=".18"/><stop offset="1" stop-color="#fff" stop-opacity=".42"/></linearGradient>'
    + '<clipPath id="@@clip"><circle cx="12" cy="12" r="11.4"/></clipPath></defs>'
    + '<g clip-path="url(#@@clip)" stroke="none"><circle cx="12" cy="12" r="11.4" fill="url(#@@bg)"/>'
    + '<circle cx="4" cy="4" r="9" fill="#fff" opacity=".13"/><circle cx="21" cy="21" r="9" fill="#071023" opacity=".2"/>'
    + '<path d="M-2 16C5 15 11 6 26 7M-2 18C7 17 13 8 26 9" fill="none" stroke="#fff" stroke-width=".35" opacity=".23"/>'
    + '<path d="M5 6.5v2m-1-1h2m13.5 6v2m-1-1h2" stroke="#fff" stroke-width=".55" opacity=".75"/><circle cx="18.7" cy="5.9" r=".55" fill="#fff" opacity=".8"/><circle cx="4.4" cy="16.7" r=".45" fill="#fff" opacity=".55"/>'
    + `<g style="filter:drop-shadow(0 .65px .6px rgba(3,10,25,.45))">${item.art}</g></g>`
    + '<circle cx="12" cy="12" r="11.05" fill="none" stroke="url(#@@rim)" stroke-width=".65"/>';
  return markup.replace(/@@/g, uid);
}

// the choices in the profile dialog; the chosen one is marked
function renderAvatarChoices(selected) {
  const grid = el("nameDialogAvatars");
  grid.replaceChildren(...PROFILE_AVATARS.map((item) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "avatar-choice";
    button.dataset.avatar = item.id;
    button.title = item.label;
    button.setAttribute("aria-label", item.label);
    button.setAttribute("role", "radio");
    const isSelected = item.id === selected;
    button.setAttribute("aria-checked", String(isSelected));
    button.classList.toggle("is-selected", isSelected);
    const icon = document.createElement("span");
    icon.className = "icon";
    icon.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${avatarSvg(item.id)}</svg>`;
    button.append(icon);
    button.addEventListener("click", () => renderAvatarChoices(item.id));
    return button;
  }));
}

function selectedAvatarId() {
  const chosen = el("nameDialogAvatars").querySelector(".avatar-choice.is-selected");
  return chosen ? chosen.dataset.avatar : "user";
}

// the icon in the bar of a profile kind is the picture of the active profile
function setProfileAvatar(kind) {
  const active = activeFormProfile(kind);
  const icon = document.querySelector(`.profile-bar[data-profile-kind="${kind}"] .profile-avatar`);
  if (icon) icon.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${avatarSvg(active ? active.avatar : "user")}</svg>`;
}

// the account card is saved with the profile dialog; the server checks it again
function dialogAccount() {
  return { username: el("nameDialogUsername").value.trim(), email: el("nameDialogEmail").value.trim() };
}

// every field of the profile dialog with its message box: a wrong field shows its own reason under itself
const PROFILE_DIALOG_FIELDS = [
  { input: "nameDialogInput", note: "nameDialogError" },
  { input: "nameDialogUsername", note: "nameDialogUsernameError" },
  { input: "nameDialogEmail", note: "nameDialogEmailError" },
];

// the account problems, one per field; an empty string means the field is fine
function accountFieldsProblems() {
  const username = el("nameDialogUsername").value.trim();
  const email = el("nameDialogEmail").value.trim();
  return {
    username: !username ? "نام کاربری را وارد کنید"
      : !/^[A-Za-z0-9_.-]{3,32}$/.test(username) ? "نام کاربری باید ۳ تا ۳۲ نویسه از حروف انگلیسی، عدد، نقطه، خط تیره یا زیرخط باشد"
      : "",
    email: email && !/^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$/.test(email) ? "نشانی ایمیل معتبر نیست" : "",
  };
}

// the field gets a red border and its own red message under it
function showDialogFieldError(field, note, message) {
  field.classList.add("field-error");
  field.setAttribute("aria-invalid", "true");
  note.textContent = message;
  note.hidden = false;
}

function clearDialogFieldError(field, note) {
  field.classList.remove("field-error");
  field.removeAttribute("aria-invalid");
  note.textContent = "";
  note.hidden = true;
}

function clearAllDialogFieldErrors() {
  for (const { input, note } of PROFILE_DIALOG_FIELDS) clearDialogFieldError(el(input), el(note));
}

let profileDialogFieldsWired = false;

// typing in a field clears its own error at once
function wireProfileDialogFields() {
  if (profileDialogFieldsWired) return;
  profileDialogFieldsWired = true;
  for (const { input, note } of PROFILE_DIALOG_FIELDS) {
    el(input).addEventListener("input", () => clearDialogFieldError(el(input), el(note)));
  }
}

function askProfileName(title, initial, takenNames, options = null) {
  const dialog = el("nameDialog");
  const form = dialog.querySelector("form");
  const input = el("nameDialogInput");
  const error = el("nameDialogError");
  el("nameDialogTitle").textContent = title;
  // the account fields and the picture show for a profile; they are filled from the card and the profile
  el("nameDialogAccount").hidden = !options;
  if (options) {
    el("nameDialogUsername").value = options.card.username || "";
    el("nameDialogEmail").value = options.card.email || "";
    renderAvatarChoices(options.avatar || "user");
  }
  input.value = initial;
  wireProfileDialogFields();
  clearAllDialogFieldErrors();
  return new Promise((resolve) => {
    const onSubmit = (event) => {
      if (event.submitter && event.submitter.value === "cancel") return;
      clearAllDialogFieldErrors();
      const text = input.value.trim();
      const taken = takenNames.some((name) => name.toLowerCase() === text.toLowerCase());
      let nameProblem = "";
      if (!text) nameProblem = "نام پروفایل را وارد کنید";
      else if (text.length > FORM_PROFILE_MAX_NAME) nameProblem = "نام پروفایل حداکثر ۱۰۰ نویسه است";
      else if (taken) nameProblem = "پروفایلی با همین نام از قبل وجود دارد";
      const accountProblems = options ? accountFieldsProblems() : { username: "", email: "" };
      const username = el("nameDialogUsername");
      const email = el("nameDialogEmail");
      const invalid = [];
      // every wrong field is marked at once, so the user fixes them together
      if (nameProblem) { showDialogFieldError(input, error, nameProblem); invalid.push(input); }
      if (accountProblems.username) { showDialogFieldError(username, el("nameDialogUsernameError"), accountProblems.username); invalid.push(username); }
      if (accountProblems.email) { showDialogFieldError(email, el("nameDialogEmailError"), accountProblems.email); invalid.push(email); }
      if (invalid.length) {
        event.preventDefault();  // the dialog stays open with the reasons
        invalid[0].focus();
      }
    };
    const onClose = () => {
      form.removeEventListener("submit", onSubmit);
      resolve(dialog.returnValue === "ok" ? input.value.trim() : null);
    };
    form.addEventListener("submit", onSubmit);
    dialog.addEventListener("close", onClose, { once: true });
    dialog.returnValue = "";
    dialog.showModal();
    input.focus();
  });
}

function initFormProfiles() {
  soapFormDefaults = {
    methodInfo: el("methodInfo").textContent,
    serviceInfo: el("serviceInfo").lastElementChild.textContent,
  };
  for (const kind of Object.keys(FORM_PROFILE_FORMS)) {
    const parts = profileParts(kind);
    FORM_PROFILE_FORMS[kind].clear();
    formProfileBars[kind].baseline = formSnapshot(kind);
    const run = (task) => withFormProfileLock(kind, task).catch((error) => showMessage(error.message));
    parts.select.addEventListener("change", () => {
      onFormProfileSelect(kind).catch((error) => {
        showMessage(error.message);
        renderFormProfileBar(kind);
      });
    });
    parts.save.addEventListener("click", () => run(() => saveFormProfile()));
    parts.rename.addEventListener("click", () => renameFormProfile(kind).catch((error) => showMessage(error.message)));
    parts.remove.addEventListener("click", () => deleteFormProfile(kind).catch((error) => showMessage(error.message)));
    parts.backupFull.addEventListener("click", () => exportProfileBackup(kind, true).catch((error) => showMessage(error.message)));
    parts.restore.addEventListener("click", () => el("profileRestoreFile").click());
  }
  el("profileRestoreFile").addEventListener("change", (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    restoreProfileBackup("soap", file).catch((error) => showMessage(error.message));
  });
  // Enter in the name field is the same as pressing ذخیره (the first button in the dialog is انصراف)
  el("nameDialogInput").addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    el("nameDialogOk").click();
  });
  document.addEventListener("input", refreshFormProfileDirty);
  document.addEventListener("change", refreshFormProfileDirty);
}

/* ----- SOAP form: what it holds, how it is cleared and restored ----- */

function soapConstantValues() {
  const values = {};
  for (const field of state.fields) {
    values[field.element] = field.constant || "";
    for (const child of field.children || []) values[child.name] = child.constant || "";
  }
  for (const field of state.fields) {
    for (const group of [field, ...field.children]) {
      if (group.count > 1) values["@" + group.name] = String(group.count);
    }
  }
  return values;
}

/* the last inputs of each method, kept inside the open form profile: "endpoint | method" -> what was in the form */
const lastInputs = { soap: {}, rest: {} };

const memoryKey = (endpoint, operation) => `${endpoint} | ${operation}`;

// the newest entry goes last: when a profile gets too large the server drops from the front
function rememberInputs(kind, key, entry) {
  delete lastInputs[kind][key];
  lastInputs[kind][key] = entry;
}

function soapProfileState() {
  const current = soapFormState();
  if (state.currentOp && state.soapMemoryKey) rememberInputs("soap", state.soapMemoryKey, current);
  return { ...current, memory: { ...lastInputs.soap } };
}

function soapFormState() {
  // a saved method that could not be loaded yet (the service did not answer) keeps its saved values, so the next
  // automatic save does not replace them with an empty form
  const waiting = !state.currentOp && state.pendingSaved ? state.pendingSaved : null;
  return {
    endpoint: el("endpoint").value.trim(),
    authType: el("authType").value,
    transportUser: el("transportUser").value,
    transportPassword: el("transportPassword").value,
    timeout: el("timeout").value,
    runtimeHeaders: state.runtimeHeaders.map((header, index) => {
      const input = el(`runtime-header-${index}`);
      return { name: header.name, secret: Boolean(header.secret), value: input ? input.value : header.value || "" };
    }),
    operation: state.currentOp ? state.currentOp.name : waiting ? waiting.operation : "",
    constants: waiting ? { ...(waiting.constants || {}) } : soapConstantValues(),
    draftHeaders: waiting
      ? (waiting.draftHeaders || []).map((header) => ({ name: header.name, value: header.value, secret: Boolean(header.secret) }))
      : state.draftHeaders.map((header) => ({
        name: header.name,
        value: header.value,
        secret: Boolean(header.secret),
      })),
    mode: state.mode,
  };
}

function setModeChoice(mode) {
  const radio = document.querySelector(`input[name="mode"][value="${mode}"]`);
  if (radio) radio.checked = true;
  setMode(mode);
}

// the blank SOAP form: no endpoint, no method, no values
function clearSoapForm() {
  state.operations = [];
  state.currentOp = null;
  state.fields = [];
  state.draftHeaders = [];
  state.pendingOperation = null;
  state.pendingSaved = null;
  state.discoveredEndpoint = "";
  state.profile = null;
  state.profileDirty = false;
  el("endpoint").value = "";
  el("authType").value = "none";
  el("transportUser").value = "";
  el("transportPassword").value = "";
  el("timeout").value = "30";
  renderRuntimeHeaders([]);
  el("serviceInfo").lastElementChild.textContent = soapFormDefaults ? soapFormDefaults.serviceInfo : "";
  el("methodInput").value = "";
  el("methodInfo").textContent = soapFormDefaults ? soapFormDefaults.methodInfo : "";
  el("mappingCard").hidden = true;
  renderDraftHeaders();
  renderMapping();
  renderMethods();
  setModeChoice("manual");
  refreshHelpCard();
  refreshButtons(state.lastStatus || IDLE_STATUS);
}

async function applySoapProfile(data) {
  const saved = data.state || {};
  clearSoapForm();
  lastInputs.soap = { ...(saved.memory || {}) };
  state.pendingSaved = saved.operation ? saved : null;  // kept until the method is loaded and takes its values
  el("endpoint").value = saved.endpoint || "";
  el("authType").value = saved.authType === "http_basic" ? "http_basic" : "none";
  el("transportUser").value = saved.transportUser || "";
  el("transportPassword").value = saved.transportPassword || "";
  el("timeout").value = saved.timeout || "30";
  renderRuntimeHeaders((saved.runtimeHeaders || []).map((header) => ({
    name: header.name,
    secret: Boolean(header.secret),
    value: header.value || "",
  })));
  setModeChoice(saved.mode === "bulk" ? "bulk" : "manual");
  if (saved.endpoint) {
    // the method list is read again from the address; this read is quiet and does not pick a first method
    restoringSoapProfile = true;
    state.pendingOperation = saved.operation || null;
    try {
      await discover({ cached: true, quiet: true });
    } catch (error) {
      showMessage(error.message);
    } finally {
      restoringSoapProfile = false;
      state.pendingOperation = null;
    }
  }
  if (saved.operation && state.currentOp && state.currentOp.name === saved.operation) {
    applySoapValues(saved);
    state.pendingSaved = null;
  } else if (saved.operation) {
    showMessage(`متد «${saved.operation}» بارگذاری نشد؛ مقادیر ذخیره‌شده‌ی آن نگه داشته شده‌اند. آدرس سرویس را بررسی کنید و «دریافت متدها» را بزنید.`);
  }
}

// the parameter values and the header rows of the saved method go back into the table
function applySoapValues(saved) {
  const constants = saved.constants || {};
  state.fields = soapFields(state.currentOp, constants);
  state.draftHeaders = (saved.draftHeaders || []).map((header) => ({
    name: String(header.name || ""),
    value: String(header.value || ""),
    secret: Boolean(header.secret),
  }));
  state.profile = null;
  state.profileDirty = true;  // the next run saves the restored values with the method, as after a manual change
  renderMapping();
  renderDraftHeaders();
  syncManualForm();
  refreshButtons(state.lastStatus || IDLE_STATUS);
}

/* ----- REST form: what it holds, how it is cleared and restored ----- */

function restProfileState() {
  const current = { title: el("restTitle").value, definition: restCollectDefinition() };
  const editing = state.rest.editing;
  if (editing) rememberInputs("rest", memoryKey(editing.endpoint, editing.operation), current);
  return { ...current, memory: { ...lastInputs.rest } };
}

function clearRestForm() {
  state.rest.editing = null;
  state.rest.response = null;
  el("restEditingChip").hidden = true;
  el("restTitle").value = "";
  restFillEditor({ verb: "GET", path: "" });
  el("restResponseCard").hidden = true;
  restBatchVisible();
}

function applyRestProfile(data) {
  const saved = data.state || {};
  clearRestForm();
  lastInputs.rest = { ...(saved.memory || {}) };
  const definition = saved.definition || { verb: "GET", path: "" };
  el("restTitle").value = saved.title || "";
  restFillEditor(definition);
  restBatchVisible();
}

/* puts the saved connection (address, authentication, username, password, timeout) into the form */
function fillConnection(service) {
  const saved = service.settings || {};
  el("endpoint").value = service.endpoint;
  el("authType").value = saved.auth_type === "http_basic" ? "http_basic" : "none";
  el("transportUser").value = saved.username || "";
  el("transportPassword").value = saved.password || "";
  if (saved.timeout) el("timeout").value = saved.timeout;
}

/* "به‌روزرسانی سرویس": the WSDL is read again, never from the copy of a few minutes ago, so the methods and their
   fields are the latest ones. The saved methods and their values are kept; only what the WSDL describes is renewed. */
const refreshingServices = new Set();

/* ----- the report of a refresh ----- */

function reportPath(text) {
  const span = document.createElement("span");
  span.className = "report-path";  // a Latin name: shown left to right inside the Persian line
  span.textContent = text;
  return span;
}

function reportLine(tag, kind, ...parts) {
  const item = document.createElement("li");
  const badge = document.createElement("span");
  badge.className = `report-badge ${kind}`;
  badge.textContent = tag;
  item.append(badge, " ", ...parts);
  return item;
}

function reportSection(tag, title, lines) {
  const section = document.createElement(tag);
  const heading = document.createElement(tag === "section" ? "h3" : "h4");
  heading.textContent = title;
  const list = document.createElement("ul");
  list.append(...lines);
  section.append(heading, list);
  return section;
}

// the lines of the inputs or the outputs of one method: new, removed and changed fields
function reportFieldLines(part) {
  return [
    ...part.added.map((path) => reportLine("جدید", "report-new", reportPath(path))),
    ...part.removed.map((path) => reportLine("حذف‌شده", "report-gone", reportPath(path))),
    ...part.changed.map((item) => reportLine(
      "تغییر نوع", "report-type", reportPath(item.path), " — از ", reportPath(item.from), " به ", reportPath(item.to),
    )),
  ];
}

// report: what changed since the read kept before; first: there was none, so only the saved methods are checked;
// gone: the saved methods (operation names) that the WSDL does not have
function showRefreshReport(service, report, gone, first) {
  const saved = new Map(service.methods.filter((method) => method.kind !== "rest").map((method) => [method.operation, method]));
  const body = el("reportDialogBody");
  body.replaceChildren();
  const summary = document.createElement("p");
  summary.textContent = [
    report.added.length > 0 ? `${report.added.length} متد جدید` : "",
    report.removed.length > 0 ? `${report.removed.length} متد حذف‌شده` : "",
    report.changed.length > 0 ? `${report.changed.length} متد با ورودی یا خروجی تغییریافته` : "",
  ].filter(Boolean).join("، ")
    || (first ? "ساختار سرویس برای مقایسه‌های بعدی ثبت شد؛ تغییرات از این پس گزارش می‌شوند." : "تغییری در متدهای سرویس پیدا نشد.");
  body.append(summary);

  if (report.added.length > 0) {
    body.append(reportSection("section", "متدهای جدید", report.added.map((name) => reportLine("جدید", "report-new", reportPath(name)))));
  }
  const removed = report.removed.map((name) => reportLine(
    "حذف‌شده", "report-gone", reportPath(name),
    saved.has(name) ? " — متد ذخیره‌شده است؛ اطلاعات و مقدارهای آن حفظ شده است" : "",
  ));
  // a saved method that is not in the WSDL, and was not in the one read before either
  for (const name of gone.filter((item) => !report.removed.includes(item))) {
    removed.push(reportLine("در WSDL نیست", "report-gone", reportPath(name), " — متد ذخیره‌شده است؛ اطلاعات و مقدارهای آن حفظ شده است"));
  }
  if (removed.length > 0) body.append(reportSection("section", "متدهای حذف‌شده", removed));

  for (const method of report.changed) {
    const section = document.createElement("section");
    const heading = document.createElement("h3");
    heading.append("تغییر متد ", reportPath(method.operation));
    const title = saved.has(method.operation) ? saved.get(method.operation).title : "";
    if (title && title !== method.operation) heading.append(` (${title})`);
    section.append(heading);
    if (method.inputs) section.append(reportSection("div", "ورودی‌ها", reportFieldLines(method.inputs)));
    if (method.outputs) section.append(reportSection("div", "خروجی‌ها", reportFieldLines(method.outputs)));
    body.append(section);
  }
  el("reportDialogTitle").textContent = `گزارش به‌روزرسانی سرویس «${service.name}»`;
  el("reportDialog").showModal();
}

async function refreshService(service) {
  if (refreshingServices.has(service.endpoint)) return;  // a second click while the first one is reading
  refreshingServices.add(service.endpoint);
  const progress = document.createElement("div");
  progress.className = "toast info";
  progress.setAttribute("role", "status");
  const spinner = iconElement("refresh");
  spinner.classList.add("service-refresh-spinner");
  spinner.setAttribute("aria-hidden", "true");
  progress.append(spinner, `در حال دریافت آخرین تغییرات سرویس «${service.name}»…`);
  try {
    closeDashboard();
    el("toasts").append(progress);
    const shown = el("endpoint").value.trim() === service.endpoint && state.discoveredEndpoint === service.endpoint;
    let operations;
    let changes;  // what differs from the read kept before: null when there was none to compare with
    if (shown) {
      // the service on the page: the open method is opened again with the new fields and keeps the values typed in it
      if (state.currentOp) {
        soapProfileState();
        state.pendingOperation = state.currentOp.name;
      }
      const data = await discover({ cached: false, quiet: true });
      operations = state.operations;
      changes = data.changes;
    } else {
      // another service: the page is left as it is; the server keeps the new read, and the next opening of a method uses it
      const saved = service.settings || {};
      const basic = saved.auth_type === "http_basic";
      const data = await postJson("/api/discover", {
        endpoint: service.endpoint,
        headers: {},
        transport_auth: basic,
        transport_username: basic ? saved.username || "" : "",
        transport_password: basic ? saved.password || "" : "",
        ...(saved.timeout ? { timeout: saved.timeout } : {}),
        cached: false,
      });
      operations = data.operations;
      changes = data.changes;
      await refreshServices();
    }
    // a saved method the WSDL no longer has is kept with its values; the report names it
    const gone = service.methods
      .filter((method) => method.kind !== "rest" && !operations.some((item) => item.name === method.operation))
      .map((method) => method.operation);
    const report = changes || { added: [], removed: [], changed: [] };
    const same = report.added.length + report.removed.length + report.changed.length + gone.length === 0;
    if (same) {
      notify(changes === null
        ? `سرویس «${service.name}» به‌روزرسانی شد (${operations.length} متد). ساختار آن برای مقایسه‌های بعدی ثبت شد`
        : `سرویس «${service.name}» به‌روزرسانی شد (${operations.length} متد). تغییری پیدا نشد`);
    } else {
      notify(`سرویس «${service.name}» به‌روزرسانی شد (${operations.length} متد)`);
      showRefreshReport(service, report, gone, changes === null);
    }
  } catch (error) {
    showMessage(error.message);
  } finally {
    progress.remove();
    refreshingServices.delete(service.endpoint);
  }
}

/* opens a saved method; its latest manual inputs go back into the form */
async function openSavedMethod(service, method) {
  if (method.kind === "rest") {
    // a REST method lives in the REST world: the editor opens there instead of firing the call
    showModeTab("rest");
    await openRestMethod(service, method);
    return;
  }
  closeDashboard();
  try {
    if (el("endpoint").value.trim() !== service.endpoint) {
      fillConnection(service);
      state.pendingOperation = method.operation;
      await discover({ cached: true });
    } else {
      await selectMethod(method.operation);
    }
    if (method.manual_values) {
      document.querySelector('input[name="mode"][value="manual"]').checked = true;
      setMode("manual");
      fillTableFromSavedValues(method.manual_values);
    }
    el("methodCard").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    const kept = method.manual_values ? " ورودی‌های ذخیره‌شده‌ی این متد حفظ شده‌اند؛ پس از برقراری ارتباط دوباره روی متد کلیک کنید." : "";
    showMessage(`${error.message}${kept}`);
  }
}

/* a method saved before the form was removed kept its values as manual inputs: they go into the empty cells of the table */
function fillTableFromSavedValues(values) {
  let changed = false;
  for (const field of state.fields) {
    if (!field.complex && !isConstant(field) && values[field.element]) {
      field.constant = String(values[field.element]);
      changed = true;
    }
    for (const child of field.children || []) {
      const column = child.name;
      if (!child.complex && !isChildConstant(child) && values[column]) {
        child.constant = String(values[column]);
        changed = true;
      }
    }
  }
  if (changed) {
    markMappingChanged();
    renderMapping();
  }
}

async function clearServices() {
  const confirmed = await confirmDialog(
    "فهرست سرویس‌ها، تنظیمات و ورودی‌های ذخیره‌شده پاک می‌شود. پروفایل‌ها و فایل‌ها تغییری نمی‌کنند.",
    { title: "پاک کردن سرویس‌ها؟", okText: "پاک کردن", danger: true },
  );
  if (!confirmed) return;
  try {
    await postJson("/api/services/clear", {});
    state.services = [];
  } catch (error) {
    showMessage(error.message);
  }
  renderServices();
}

// every problem of a JSON text, one entry per problem with its line. The text is read as tokens first; the parser
// keeps going after an error, so a text with several broken lines reports all of them
function jsonIssues(text) {
  const issues = [];
  const tokens = [];
  const QUOTES = "\"“”„‟＂";
  const pattern = /-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|[^\s{}\[\]:,"“”„‟＂]+/y;
  let i = 0;
  let line = 1;
  let lineStart = 0;
  while (i < text.length) {
    const ch = text[i];
    if (ch === "\n") { line += 1; i += 1; lineStart = i; continue; }
    if (/\s/.test(ch)) { i += 1; continue; }
    const column = i - lineStart + 1;
    if ("{}[]:,".includes(ch)) { tokens.push({ type: ch, line, column }); i += 1; continue; }
    if (QUOTES.includes(ch)) {
      if (ch !== "\"") issues.push({ line, column, reason: "گیومه‌ی فارسی یا ویژه است؛ باید گیومه‌ی انگلیسی (\") باشد" });
      let j = i + 1;
      let closed = false;
      while (j < text.length && text[j] !== "\n") {
        if (text[j] === "\\" && j + 1 < text.length && text[j + 1] !== "\n") { j += 2; continue; }
        if (QUOTES.includes(text[j])) { closed = true; break; }
        j += 1;
      }
      if (!closed) issues.push({ line, column, reason: "گیومه‌ی پایانی ندارد" });
      tokens.push({ type: "string", line, column });
      i = closed ? j + 1 : j;
      continue;
    }
    pattern.lastIndex = i;
    const word = pattern.exec(text)[0];
    const type = /^-?\d/.test(word) ? "number" : /^(true|false|null)$/.test(word) ? "literal" : "word";
    tokens.push({ type, value: word, line, column });
    i += word.length;
  }

  let p = 0;
  const peek = () => tokens[p];
  const addAt = (token, reason) => issues.push({ line: token.line, column: token.column, reason });
  const last = () => tokens[tokens.length - 1] || { line: 1, column: 1 };
  const missing = (what) => issues.push({ line: last().line, column: last().column, reason: `متن ناقص است؛ ${what} بسته نشده است` });
  // after a broken member or item: move to the next comma or closer of the same level, or to the next key on a later line
  const skipToSeparator = (fromLine) => {
    let depth = 0;
    while (p < tokens.length) {
      const t = tokens[p];
      const startsRow = !tokens[p - 1] || tokens[p - 1].line !== t.line;
      if (depth === 0 && t.type === "string" && startsRow && t.line > fromLine) return;
      if (t.type === "{" || t.type === "[") depth += 1;
      else if (t.type === "}" || t.type === "]") { if (depth === 0) return; depth -= 1; }
      else if (t.type === "," && depth === 0) return;
      p += 1;
    }
  };

  const value = () => {
    const t = peek();
    if (!t) { missing("مقدار"); return; }
    if (t.type === "{") return object();
    if (t.type === "[") return array();
    if (t.type === "string" || t.type === "number" || t.type === "literal") { p += 1; return; }
    if (t.type === "word") { addAt(t, `مقدار «${t.value}» معتبر نیست؛ متن باید داخل گیومه باشد`); p += 1; return; }
    addAt(t, "مقدار لازم است");
  };

  const object = () => {
    p += 1;
    if (peek() && peek().type === "}") { p += 1; return; }
    while (true) {
      const t = peek();
      if (!t) { missing("آکولاد }"); return; }
      let broken = false;
      if (t.type === "string") {
        p += 1;
        const colon = peek();
        if (!colon) { missing("آکولاد }"); return; }
        if (colon.type === ":") { p += 1; value(); }
        else { broken = true; addAt(colon, "بعد از نام کلید باید دو نقطه (:) بیاید"); }
      } else {
        broken = true;
        addAt(t, "نام کلید باید داخل گیومه (\") باشد");
      }
      const sep = peek();
      if (!sep) { missing("آکولاد }"); return; }
      if (sep.type === ",") {
        p += 1;
        if (peek() && peek().type === "}") { addAt(sep, "کاما اضافه‌ی آخر آبجکت است؛ آن را حذف کنید"); p += 1; return; }
        continue;
      }
      if (sep.type === "}") { p += 1; return; }
      if (!broken) addAt(tokens[p - 1] || sep, "بعد از این مقدار کاما (,) یا بستن آکولاد (}) لازم است");
      skipToSeparator(sep.line);
      const next = peek();
      if (!next) { missing("آکولاد }"); return; }
      if (next.type === ",") { p += 1; continue; }
      if (next.type === "}") { p += 1; return; }
      if (next.type === "]") return;
      continue;
    }
  };

  const array = () => {
    p += 1;
    if (peek() && peek().type === "]") { p += 1; return; }
    while (true) {
      if (!peek()) { missing("کروشه ]"); return; }
      value();
      const sep = peek();
      if (!sep) { missing("کروشه ]"); return; }
      if (sep.type === ",") {
        p += 1;
        if (peek() && peek().type === "]") { addAt(sep, "کاما اضافه‌ی آخر لیست است؛ آن را حذف کنید"); p += 1; return; }
        continue;
      }
      if (sep.type === "]") { p += 1; return; }
      addAt(tokens[p - 1] || sep, "بعد از این مقدار کاما (,) یا بستن کروشه (]) لازم است");
      skipToSeparator(sep.line);
      const next = peek();
      if (!next) { missing("کروشه ]"); return; }
      if (next.type === ",") { p += 1; continue; }
      if (next.type === "]") { p += 1; return; }
      return;
    }
  };

  value();
  if (p < tokens.length) addAt(tokens[p], "متن اضافه بعد از پایان JSON وجود دارد");
  return issues.sort((a, b) => a.line - b.line || a.column - b.column);
}

// the lines that have a problem, for the numbers in the margin
function jsonErrorLines(text) {
  return new Set(jsonIssues(text).map((issue) => issue.line));
}

// the message for the user: every broken row once, with its number and the reason
function jsonProblemMessage(text) {
  if (!text || !text.trim()) return "بدنه خالی است؛ ابتدا JSON را وارد کنید.";
  const issues = jsonIssues(text);
  if (!issues.length) {
    try {
      JSON.parse(text);
      return "";
    } catch (error) {
      return `ساختار JSON نامعتبر است: ${error.message}`;
    }
  }
  const firstPerLine = [];
  for (const issue of issues) {
    if (!firstPerLine.some((item) => item.line === issue.line)) firstPerLine.push(issue);
  }
  const shown = firstPerLine.slice(0, 6).map((issue) => `ردیف ${issue.line}: ${issue.reason}`);
  const more = firstPerLine.length - shown.length;
  return `${shown.join("\n")}${more > 0 ? `\nو ${more} ردیف دیگر` : ""}`;
}

// the numbers beside the lines of the body, and the scroll that keeps them in step with the text
function renderBodyGutter() {
  renderCodeGutter("restBodyText", "restBodyGutter");
  el("restBodyError").hidden = !(el("restFormatBody").hidden === false && el("restBodyText").value.trim()
    && jsonErrorLines(el("restBodyText").value).size);
}

// the request body editor gets the same toolbar as the response boxes
function setUpBodyTools() {
  const box = el("restBodyBox");
  const field = el("restBodyText");
  const button = (text, title, action) => {
    const item = document.createElement("button");
    item.type = "button";
    item.textContent = text;
    item.title = title;
    item.addEventListener("click", action);
    return item;
  };
  const theme = document.createElement("select");
  theme.className = "code-theme-select";
  theme.setAttribute("aria-label", "رنگ متن و پس‌زمینه");
  for (const [id, label] of CODE_THEMES) theme.append(new Option(label, id));
  theme.value = codePrefs.theme;
  theme.addEventListener("change", () => setCodePrefs({ theme: theme.value }));
  const size = button(String(codePrefs.size), "اندازه‌ی متن (برگرداندن به پیش‌فرض)", () => setCodePrefs({ size: CODE_SIZE.fallback }));
  size.className = "code-size";
  const copy = button("کپی کد", "کپی متن ورودی", async () => {
    try {
      await navigator.clipboard.writeText(field.value);
      copy.textContent = "کپی شد";
      setTimeout(() => { copy.textContent = "کپی کد"; }, 1500);
    } catch (_error) {
      showMessage("کپی انجام نشد؛ متن را دستی انتخاب کنید.");
    }
  });
  const expand = button("", "تمام صفحه (Esc برای بستن)", () => box.classList.toggle("fullscreen"));
  expand.append(iconElement("maximize"));
  el("restBodyTools").prepend(theme,
    button("A−", "کوچک‌تر کردن متن", () => setCodePrefs({ size: codePrefs.size - 1 })), size,
    button("A+", "بزرگ‌تر کردن متن", () => setCodePrefs({ size: codePrefs.size + 1 })), copy,
    button("ذخیره فایل", "ذخیره‌ی ورودی در فایل", () => saveTextFile(field.value, "request.json")), expand);
  box.addEventListener("keydown", (event) => {
    if (event.key === "Escape") box.classList.remove("fullscreen");
  });
  // Enter selects the next match and wraps around
  el("restBodySearch").addEventListener("keydown", (event) => {
    const query = event.target.value.toLowerCase();
    if (event.key !== "Enter" || !query) return;
    event.preventDefault();
    const text = field.value.toLowerCase();
    let at = text.indexOf(query, field.selectionEnd);
    if (at < 0) at = text.indexOf(query);
    if (at < 0) return;
    field.focus();
    field.setSelectionRange(at, at + query.length);
    const line = text.slice(0, at).split("\n").length - 1;
    field.scrollTop = Math.max(0, line * parseFloat(getComputedStyle(field).lineHeight) - field.clientHeight / 2);
    el("restBodySearch").focus();
  });
}

function renderCodeGutter(fieldId, gutterId) {
  const field = el(fieldId);
  const text = field.value;
  const errors = jsonErrorLines(text);
  const count = Math.max(text.split("\n").length, 1);
  const rows = [];
  for (let n = 1; n <= count; n += 1) {
    const row = document.createElement("div");
    row.textContent = String(n);
    if (errors.has(n)) row.className = "is-error";
    rows.push(row);
  }
  const gutter = el(gutterId);
  gutter.replaceChildren(...rows);
  gutter.scrollTop = field.scrollTop;
}

// the JSON of the request is edited in the request tab and again under the result: one value, two fields
function syncResendBody() {
  const mode = restBodyMode();
  el("restResendWrap").hidden = !(mode === "json" || mode === "raw");
  (el("restResendWrap").hidden ? document.querySelector(".rest-response-tools") :
    el("restResendButton").parentElement).append(el("shareCall"));
  el("restResendFormat").hidden = mode !== "json";
  if (document.activeElement !== el("restResendText")) el("restResendText").value = el("restBodyText").value;
  renderCodeGutter("restResendText", "restResendGutter");
}

function formatJsonField(fieldId, after) {
  const text = el(fieldId).value;
  const problem = jsonProblemMessage(text);
  if (problem) {
    showMessage(`بدنه JSON معتبر نیست. ${problem}`);
    return;
  }
  el(fieldId).value = JSON.stringify(JSON.parse(text), null, 2);
  after();
}

function prettyJson(text) {
  if (!text) return "پاسخی ثبت نشده است";
  // a byte-order mark at the start is not JSON; it is dropped before reading, like Postman does
  const clean = String(text).replace(/^\uFEFF/, "").trim();
  try {
    return JSON.stringify(JSON.parse(clean), null, 2);
  } catch (_error) {
    return text;
  }
}

async function fetchRowDetail(url, cache, index) {
  if (!cache.has(index)) {
    const data = await readJson(await fetch(`${url}?index=${index}`, { cache: "no-store" }));
    cache.set(index, {
      line: data.line,
      text: prettyJson(data.payload),
      request: data.request || "",
      sentAt: data.sent_at || "",
      shareName: data.share_name,
      inputs: data.inputs || [],
    });
  }
}

async function loadResponse(index) {
  await fetchRowDetail("/api/response", state.responseCache, index);
}

async function toggleDetails(index) {
  if (state.openIndexes.has(index)) {
    state.openIndexes.delete(index);
  } else {
    await loadResponse(index);
    state.openIndexes.add(index);
  }
  if (state.lastStatus) renderStatus(state.lastStatus);
}

// two open responses side by side, to see where a failed call differs from a successful one
async function showCompare() {
  const [first, second] = [...state.openIndexes].slice(0, 2);
  await loadResponse(first);
  await loadResponse(second);
  const columns = [first, second].map((index) => {
    const item = state.itemByIndex.get(index);
    const column = document.createElement("div");
    column.className = "compare-col";
    const head = document.createElement("div");
    head.className = "compare-col-head";
    head.textContent = item ? `ردیف ${item.line} · ${OUTCOME_LABELS[item.outcome] || item.outcome}` : `ردیف ${index}`;
    const body = document.createElement("pre");
    body.className = "compare-body";
    body.textContent = state.responseCache.get(index)?.text || "";
    column.append(head, body);
    return column;
  });
  el("compareColumns").replaceChildren(...columns);
  el("comparePanel").hidden = false;
}

/* ----- how code boxes look: colours and size are chosen once and used by every box, and are remembered ----- */

const CODE_THEMES = [
  ["dark", "تیره (سفید روی سیاه)"],
  ["light", "روشن (مشکی روی سفید)"],
  ["yellow", "سیاه و زرد"],
  ["green", "سیاه و سبز"],
  ["blue", "آبی تیره و سفید"],
  ["paper", "کاغذی (قهوه‌ای روی کرم)"],
];
const CODE_SIZE = { min: 10, max: 30, fallback: 13 };
const codePrefs = { theme: "dark", size: CODE_SIZE.fallback };

function loadCodePrefs() {
  try {
    const saved = JSON.parse(localStorage.getItem("apilab.code") || "{}");
    if (CODE_THEMES.some(([id]) => id === saved.theme)) codePrefs.theme = saved.theme;
    if (Number.isFinite(saved.size)) codePrefs.size = Math.min(CODE_SIZE.max, Math.max(CODE_SIZE.min, saved.size));
  } catch (_error) {
    // storage may be unavailable: the defaults stay
  }
}

function applyCodePrefs() {
  document.documentElement.dataset.codeTheme = codePrefs.theme;
  document.documentElement.style.setProperty("--code-size", `${codePrefs.size}px`);
  for (const select of document.querySelectorAll(".code-theme-select")) select.value = codePrefs.theme;
  for (const label of document.querySelectorAll(".code-size")) label.textContent = String(codePrefs.size);
}

function setCodePrefs(change) {
  Object.assign(codePrefs, change);
  codePrefs.size = Math.min(CODE_SIZE.max, Math.max(CODE_SIZE.min, codePrefs.size));
  applyCodePrefs();
  try {
    localStorage.setItem("apilab.code", JSON.stringify(codePrefs));
  } catch (_error) {
    // not remembered, but it is applied now
  }
}

loadCodePrefs();
applyCodePrefs();

// the tabs of a page stick below the top bar, so they need its height
function trackTopbarHeight() {
  const bar = document.querySelector(".topbar");
  if (!bar) return;
  const set = () => document.documentElement.style.setProperty("--topbar-h", `${bar.offsetHeight}px`);
  set();
  if (window.ResizeObserver) new ResizeObserver(set).observe(bar);
  window.addEventListener("resize", set);
}
document.addEventListener("DOMContentLoaded", trackTopbarHeight);

function jsonFoldRanges(text, lines) {
  if (!/^\s*[\[{]/.test(text)) return new Map();
  try { JSON.parse(text); } catch (_error) { return new Map(); }
  const ranges = new Map();
  const stack = [];
  lines.forEach((line, index) => {
    for (const [token] of line.matchAll(/"(?:\\.|[^"\\])*"|[{}\[\]]/g)) {
      if (token === "{" || token === "[") stack.push({ index, token });
      else if (token === "}" || token === "]") {
        const start = stack.pop();
        if (start.index < index) ranges.set(start.index, { end: index, token: start.token });
      }
    }
  });
  return ranges;
}

function codeBox(text, fileName) {
  const box = document.createElement("div");
  box.className = "code-box";

  const tools = document.createElement("div");
  tools.className = "code-tools";
  const copy = document.createElement("button");
  copy.type = "button";
  copy.append(iconElement("copy"), document.createTextNode("کپی کد"));
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(text);
      copy.lastChild.textContent = "کپی شد";
      setTimeout(() => { copy.lastChild.textContent = "کپی کد"; }, 1500);
    } catch (_error) {
      showMessage("کپی انجام نشد؛ متن را دستی انتخاب کنید.");
    }
  });
  const expand = document.createElement("button");
  expand.type = "button";
  expand.append(iconElement("maximize"));
  expand.title = "تمام صفحه";
  expand.addEventListener("click", () => box.classList.toggle("fullscreen"));
  const save = document.createElement("button");
  save.type = "button";
  save.append(iconElement("download"), document.createTextNode("ذخیره فایل"));
  save.title = "ذخیره‌ی کامل پاسخ به صورت فایل متنی";
  save.disabled = !fileName;  // nothing to save while the response is still loading
  save.addEventListener("click", () => saveTextFile(text, fileName));
  const theme = document.createElement("select");
  theme.className = "code-theme-select";
  theme.title = "رنگ متن و پس‌زمینه";
  theme.setAttribute("aria-label", "رنگ متن و پس‌زمینه");
  for (const [id, label] of CODE_THEMES) theme.append(new Option(label, id));
  theme.value = codePrefs.theme;
  theme.addEventListener("change", () => setCodePrefs({ theme: theme.value }));
  const smaller = document.createElement("button");
  smaller.type = "button";
  smaller.textContent = "A−";
  smaller.title = "کوچک‌تر کردن متن";
  smaller.addEventListener("click", () => setCodePrefs({ size: codePrefs.size - 1 }));
  const size = document.createElement("button");
  size.type = "button";
  size.className = "code-size";
  size.title = "اندازه‌ی متن (برگرداندن به پیش‌فرض)";
  size.textContent = String(codePrefs.size);
  size.addEventListener("click", () => setCodePrefs({ size: CODE_SIZE.fallback }));
  const larger = document.createElement("button");
  larger.type = "button";
  larger.textContent = "A+";
  larger.title = "بزرگ‌تر کردن متن";
  larger.addEventListener("click", () => setCodePrefs({ size: codePrefs.size + 1 }));
  tools.append(theme, smaller, size, larger, copy, save, expand);

  const pre = document.createElement("div");
  pre.className = "code-lines";
  // Ctrl and the mouse wheel zoom the text, as in a browser
  pre.addEventListener("wheel", (event) => {
    if (!event.ctrlKey) return;
    event.preventDefault();
    setCodePrefs({ size: codePrefs.size + (event.deltaY < 0 ? 1 : -1) });
  }, { passive: false });
  const lines = text.split("\n");
  const ranges = jsonFoldRanges(text, lines);
  const collapsed = new Set();
  const foldButtons = new Map();
  if (ranges.size) pre.classList.add("has-folds");
  const contents = lines.map((line, index) => {
    const row = document.createElement("div");
    row.className = "code-line";
    const number = document.createElement("span");
    number.className = "ln";
    number.textContent = String(index + 1);
    const content = document.createElement("span");
    content.textContent = line;
    row.append(number);
    if (ranges.has(index)) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "code-fold";
      foldButtons.set(index, button);
      button.addEventListener("click", () => {
        if (!collapsed.delete(index)) collapsed.add(index);
        syncFolds();
      });
      row.append(button);
    }
    row.append(content);
    pre.append(row);
    return content;
  });

  function syncFolds() {
    let coveredThrough = -1;
    for (const [index, row] of Array.from(pre.children).entries()) {
      row.hidden = index <= coveredThrough;
      const button = foldButtons.get(index);
      if (!button) continue;
      const closed = collapsed.has(index);
      const { end, token } = ranges.get(index);
      if (closed) coveredThrough = Math.max(coveredThrough, end);
      button.textContent = closed ? "▸" : "▾";
      button.setAttribute("aria-expanded", String(!closed));
      button.title = closed ? "باز کردن" : "بستن";
      button.setAttribute("aria-label", button.title + "، خط " + (index + 1));
      const suffix = closed ? " … " + (token === "{" ? "}" : "]") + (lines[end].trimEnd().endsWith(",") ? "," : "") : "";
      row.dataset.foldSuffix = suffix;
    }
  }
  if (ranges.size) syncFolds();

  const search = codeSearch(lines, contents, pre, (line) => {
    let changed = false;
    for (const index of collapsed) {
      if (index < line && line <= ranges.get(index).end) changed = collapsed.delete(index) || changed;
    }
    if (changed) syncFolds();
  });
  const head = document.createElement("div");
  head.className = "code-head";
  head.append(tools, search.element);
  // Ctrl+F inside the box searches its text instead of the whole page
  box.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "f") {
      event.preventDefault();
      search.focus();
    }
  });

  box.append(head, pre);
  return box;
}

/* ----- search in a code box: every match is marked, and Enter / the arrows move between them ----- */

const SEARCH_MAX_HITS = 2000;

// the same letter in its Arabic and Persian shapes, and Persian digits, count as equal; the length never changes
function searchKey(text) {
  return text
    .replace(/ي/g, "ی").replace(/ك/g, "ک")
    .replace(/[۰-۹]/g, (digit) => String(digit.charCodeAt(0) - 0x06f0))
    .replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - 0x0660))
    .toLowerCase();
}

function codeSearch(lines, contents, scroller, revealLine) {
  const element = document.createElement("div");
  element.className = "code-search";
  const input = document.createElement("input");
  input.type = "search";
  input.placeholder = "جستجو در خروجی…";
  input.setAttribute("aria-label", "جستجو در خروجی سرویس");
  input.dir = "auto";
  const count = document.createElement("span");
  count.className = "code-search-count";
  count.setAttribute("aria-live", "polite");
  const previous = document.createElement("button");
  previous.type = "button";
  previous.textContent = "▲";
  previous.title = "نتیجه‌ی قبلی (Shift+Enter)";
  const next = document.createElement("button");
  next.type = "button";
  next.textContent = "▼";
  next.title = "نتیجه‌ی بعدی (Enter)";
  element.append(input, count, previous, next);

  const keys = lines.map(searchKey);
  let hits = [];
  let current = -1;
  let marked = [];

  const clear = () => {
    for (const index of marked) contents[index].textContent = lines[index];
    marked = [];
    hits = [];
    current = -1;
  };
  const show = (position) => {
    if (!hits.length) return;
    if (current >= 0) hits[current].classList.remove("current");
    current = (position + hits.length) % hits.length;
    revealLine(Number(hits[current].dataset.line));
    hits[current].classList.add("current");
    hits[current].scrollIntoView({ block: "center", inline: "nearest" });
    count.textContent = `${current + 1} / ${hits.length}${hits.length >= SEARCH_MAX_HITS ? "+" : ""}`;
  };
  const run = () => {
    clear();
    const term = searchKey(input.value.trim());
    if (!term) {
      count.textContent = "";
      return;
    }
    for (let index = 0; index < lines.length && hits.length < SEARCH_MAX_HITS; index += 1) {
      let from = keys[index].indexOf(term);
      if (from < 0) continue;
      const fragment = document.createDocumentFragment();
      let last = 0;
      while (from >= 0 && hits.length < SEARCH_MAX_HITS) {
        fragment.append(document.createTextNode(lines[index].slice(last, from)));
        const mark = document.createElement("mark");
        mark.className = "code-hit";
        mark.dataset.line = index;
        mark.textContent = lines[index].slice(from, from + term.length);
        fragment.append(mark);
        hits.push(mark);
        last = from + term.length;
        from = keys[index].indexOf(term, last);
      }
      fragment.append(document.createTextNode(lines[index].slice(last)));
      contents[index].replaceChildren(fragment);
      marked.push(index);
    }
    if (!hits.length) count.textContent = "یافت نشد";
    else show(0);
  };

  let timer = null;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(run, 150);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    if (hits.length) show(current + (event.shiftKey ? -1 : 1));
    else run();
  });
  next.addEventListener("click", () => show(current + 1));
  previous.addEventListener("click", () => show(current - 1));
  return { element, focus: () => { input.focus(); input.select(); } };
}

// the whole text is saved as a plain text file in the browser's download folder
function saveTextFile(text, fileName) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// one section of the details: a title and its content
function detailSection(title, content) {
  const section = document.createElement("div");
  section.className = "detail-section";
  const label = document.createElement("div");
  label.className = "detail-label";
  label.textContent = title;
  section.append(label, content);
  return section;
}

// the header section: the status, the send time, and the request's first line and headers as they were sent
function headerTable(item, entry) {
  const rows = [["کد HTTP", item.http_status === null || item.http_status === undefined || item.http_status === "" ? "—" : String(item.http_status)],
                ["زمان ارسال", entry?.sentAt || item.sent_at || "—"]];
  const lines = (entry?.request || "").split("\n");
  if (lines[0]) rows.push(["درخواست", lines[0]]);
  for (const line of lines.slice(1)) {
    if (!line) break;  // the headers end at the first empty line
    const cut = line.indexOf(": ");
    if (cut > 0) rows.push([line.slice(0, cut), line.slice(cut + 2)]);
  }
  return keyValueTable(rows, "detail-kv");
}

// one row per field of the input: the name and the value that was really sent
function inputsTable(entry) {
  const inputs = entry?.inputs || [];
  if (!inputs.length) {
    const none = document.createElement("div");
    none.className = "hint";
    none.textContent = entry ? "این ردیف ورودی ارسالی ندارد." : "در حال بارگذاری...";
    return none;
  }
  return keyValueTable(inputs.map((input) => [input.name, input.value]), "detail-kv");
}

function keyValueTable(rows, className) {
  const table = document.createElement("table");
  table.className = className;
  for (const [name, value] of rows) {
    const tr = document.createElement("tr");
    const key = document.createElement("td");
    key.className = "kv-name";
    key.textContent = name;
    const val = document.createElement("td");
    val.className = "kv-value";
    val.textContent = value;
    tr.append(key, val);
    table.append(tr);
  }
  return table;
}

// the details of one row, in one panel: the header, the inputs as they were sent, and the output
function detailPanel(item, entry) {
  const panel = document.createElement("div");
  panel.className = "detail-panel";

  // the output comes first: it is what the person came to read
  const output = entry
    ? codeBox(entry.text, `response-line-${item.line}.txt`)
    : codeBox("در حال بارگذاری...", "");
  output.classList.add("code-fill");
  panel.append(detailSection("خروجی", output));
  panel.append(detailSection("هدر", headerTable(item, entry)));
  panel.append(detailSection("ورودی", inputsTable(entry)));
  return panel;
}

function detailRow(item, columnCount) {
  const td = document.createElement("td");
  td.colSpan = columnCount;
  td.className = "response-cell-wide";
  td.dataset.detailFor = String(item.index);
  td.append(detailPanel(item, state.responseCache.get(item.index)));
  const tr = document.createElement("tr");
  tr.className = "response-row";
  tr.append(td);
  return tr;
}

function outcomeCell(item) {
  const td = document.createElement("td");
  const pill = document.createElement("span");
  pill.className = `pill ${item.outcome}`;
  pill.textContent = OUTCOME_LABELS[item.outcome] || item.outcome;
  td.append(pill);
  return td;
}

function renderStatus(data) {
  state.lastStatus = data;
  const progress = el("progress");
  progress.max = Math.max(data.total, 1);
  progress.value = data.done;

  let summary = `${data.done} از ${data.total} ردیف | موفق: ${data.succeeded} | ` +
    `ناموفق: ${data.failed} | ارسال‌نشده: ${data.not_sent}`;
  if (data.stopping) summary += " | در حال توقف...";
  el("runSummary").textContent = data.total > 0 ? summary : "";
  el("statTotal").textContent = faNum(data.total);
  el("statOk").textContent = faNum(data.succeeded);
  el("statFail").textContent = faNum(data.failed);
  el("statFail").closest(".stat").classList.toggle("zero", data.failed === 0);  // no failures: no warning colour
  el("statPending").textContent = faNum(data.not_sent);
  const percent = data.total > 0 ? Math.round((data.done / data.total) * 100) : 0;
  el("progressPct").textContent = `${faNum(percent)}٪`;
  renderChip(data);

  if (data.error) showMessage(data.error);

  const search = el("resultSearch").value.trim().toLowerCase();
  const rows = data.recent
    .filter((item) => {
      if (state.filter === "failed") return item.outcome === "failed" || item.outcome === "not_sent";
      if (state.filter === "success") return item.outcome === "succeeded";
      return true;
    })
    .filter((item) => {
      if (!search) return true;
      const text = [item.result_code, item.result_message, ...Object.values(item.values || {})].join(" ").toLowerCase();
      return text.includes(search);
    })
    .sort((a, b) => (state.resultSort === "slowest" ? (b.duration_ms || 0) - (a.duration_ms || 0) : 0));
  state.itemByIndex = new Map(data.recent.map((item) => [item.index, item]));

  const headers = ["ردیف فایل", "وضعیت", "کد نتیجه", "پیام سرویس", "زمان ارسال", "زمان پاسخ", "جزئیات"];
  renderHead(el("resultHead"), null, headers);

  const columnCount = headers.length;
  const body = [];
  for (const item of rows) {
    const detailsCell = document.createElement("td");
    detailsCell.className = "response-cell";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-outline btn-small";
    button.dataset.index = String(item.index);
    button.textContent = state.openIndexes.has(item.index) ? "بستن جزئیات" : "نمایش جزئیات";
    detailsCell.append(button, shareRowButton(item, false));
    body.push(tableRow(
      cell(item.line),
      outcomeCell(item),
      cell(item.result_code),
      cell(item.result_message),
      cell(item.sent_at || "—"),
      cell(item.duration_ms === null || item.duration_ms === undefined ? "—" : `${item.duration_ms} ms`, "num"),
      detailsCell,
    ));
    if (state.openIndexes.has(item.index) && state.itemByIndex.has(item.index)) {
      body.push(detailRow(item, columnCount));
    }
  }
  const scrolls = new Map();
  for (const cell of el("resultBody").querySelectorAll("td[data-detail-for]")) {
    const lines = cell.querySelector(".code-lines");
    if (lines) scrolls.set(cell.dataset.detailFor, lines.scrollTop);
  }
  el("resultBody").replaceChildren(...body);
  for (const cell of el("resultBody").querySelectorAll("td[data-detail-for]")) {
    const lines = cell.querySelector(".code-lines");
    const top = scrolls.get(cell.dataset.detailFor);
    if (lines && top) lines.scrollTop = top;
  }
  el("compareButton").disabled = state.openIndexes.size < 2;
  el("resultEmpty").hidden = rows.length > 0;
  el("resultTableWrap").hidden = rows.length === 0;

  refreshButtons(data);
}

function renderChip(data) {
  const chip = el("resultChip");
  if (data.status === "running") {
    chip.className = "status-chip running";
    chip.textContent = "در حال ارسال";
  } else if (data.status === "finished" && data.total > 0) {
    const clean = data.failed === 0 && data.not_sent === 0;
    chip.className = clean ? "status-chip ok" : "status-chip bad";
    chip.textContent = clean ? "عملیات با موفقیت انجام شد" : "برخی ردیف‌ها موفق نبودند";
  } else if (data.status === "failed") {
    chip.className = "status-chip bad";
    chip.textContent = "ارسال با خطای داخلی متوقف شد";
  } else {
    chip.className = "status-chip idle";
    chip.textContent = data.status === "loaded" ? "آماده ارسال" : "منتظر ارسال";
  }
}

async function stopRun() {
  try {
    await readJson(await fetch("/api/stop", { method: "POST" }));
  } catch (error) {
    showMessage(error.message);
  }
  await refreshStatus();
}

async function updateServerStatus() {
  return readJson(await fetch("/api/status", { cache: "no-store", signal: AbortSignal.timeout(3000) }));
}

/* restarts the server (the same port, fresh state) and reloads the page once the new server answers */
// clears the form and the open details in this page only; the server, the saved services and the running batch stay
async function resetForm() {
  const dirty = formProfileDirty("soap") || formProfileDirty("rest");
  const ok = await confirmDialog(
    "فرم‌ها پاک می‌شوند و نتیجه‌های باز بسته می‌شوند. پروفایل انتخاب‌شده همچنان انتخاب می‌ماند و ذخیره‌شده‌اش تغییر نمی‌کند." +
      (dirty ? "\nتغییرات ذخیره‌نشده‌ی فرم هم از بین می‌رود." : ""),
    { title: "درخواست جدید؟", okText: "ایجاد درخواست جدید", danger: false },
  );
  if (!ok) return;
  for (const kind of Object.keys(FORM_PROFILE_FORMS)) FORM_PROFILE_FORMS[kind].clear();
  state.responseCache.clear();
  state.openIndexes.clear();
  refreshFormProfileDirty();
}

async function updateApp() {
  const button = el("updateAppButton");
  if (button.disabled) return;
  button.disabled = true;
  const buttonIcon = button.querySelector(".icon");
  buttonIcon.classList.add("service-refresh-spinner");
  const progress = document.createElement("div");
  progress.className = "toast info";
  progress.setAttribute("role", "status");
  const spinner = iconElement("refresh");
  spinner.classList.add("service-refresh-spinner");
  const label = document.createElement("span");
  label.setAttribute("role", "status");
  progress.removeAttribute("role");
  label.textContent = "در حال بررسی نسخهٔ جدید در GitHub…";
  const content = document.createElement("div");
  content.className = "toast-text update-toast-content";
  const meter = document.createElement("div");
  meter.className = "update-toast-meter";
  meter.hidden = true;
  const bar = document.createElement("progress");
  bar.max = 100;
  bar.setAttribute("aria-label", "پیشرفت به‌روزرسانی");
  const percentage = document.createElement("span");
  percentage.setAttribute("aria-hidden", "true");
  const formatPercent = new Intl.NumberFormat("fa-IR", { style: "percent" });
  const setProgress = (value) => {
    bar.value = Math.max(bar.value, value);
    percentage.textContent = formatPercent.format(bar.value / 100);
  };
  meter.append(bar, percentage);
  content.append(label, meter);
  progress.append(spinner, content);
  el("toasts").append(progress);
  let progressTimer;
  try {
    const checkRelease = async () => readJson(await fetch("/api/app-update", { cache: "no-store" }));
    const release = await checkRelease().catch(async (error) => {
      if (!(error instanceof TypeError)) throw error;
      await new Promise((resolve) => setTimeout(resolve, 500));
      return checkRelease();
    });
    if (!release.available) {
      notify(`نسخهٔ ${release.current} به‌روز است.`);
      return;
    }
    if (release.managed) {
      showMessage(`نسخهٔ ${release.latest} منتشر شده است. برای ارتقا از بستهٔ تأییدشدهٔ Windows Installer استفاده کنید.`, "info");
      return;
    }
    if (!release.install_supported || !release.package_ready) {
      showMessage(`نسخهٔ ${release.latest} منتشر شده، اما نصب خودکار برای این بسته در دسترس نیست.`, "info");
      return;
    }
    progress.hidden = true;
    const confirmed = await confirmDialog(
      `نسخهٔ ${release.latest} دانلود و نصب می‌شود. برنامه بسته و دوباره باز می‌شود؛ ارسال‌های در حال انجام متوقف می‌شوند.`,
      { title: "به‌روزرسانی برنامه", okText: "دانلود و نصب" },
    );
    if (!confirmed) return;
    label.textContent = "در حال دانلود و بررسی بستهٔ به‌روزرسانی…";
    progress.hidden = false;
    setProgress(0);
    meter.hidden = false;
    await autosaveFormProfile();
    const before = await updateServerStatus();
    let disconnected = false;
    let checkingProgress = false;
    progressTimer = setInterval(async () => {
      if (checkingProgress) return;
      checkingProgress = true;
      try {
        const state = await readJson(await fetch("/api/app-update/progress", { cache: "no-store" }));
        if (progressTimer && Number.isFinite(state.percent)) {
          setProgress(state.percent);
          if (state.percent >= 92) label.textContent = "فایل‌ها تأیید شدند. در انتظار شروع نصب‌کننده…";
        }
      } catch {
      } finally {
        checkingProgress = false;
      }
    }, 500);
    try {
      const result = await postJson("/api/app-update", { version: release.latest, digest: release.digest });
      if (!result.installing) {
        notify(`نسخهٔ ${result.current} به‌روز است.`);
        return;
      }
      setProgress(95);
    } catch (error) {
      if (!(error instanceof TypeError)) throw error;
      disconnected = true;
    }
    clearInterval(progressTimer);
    progressTimer = null;
    stopPolling();
    if (disconnected) {
      bar.removeAttribute("value");
      percentage.textContent = "";
    }
    label.textContent = disconnected
      ? "ارتباط قطع شد. در انتظار تأیید نسخهٔ برنامه…"
      : "فایل‌های نسخهٔ جدید آماده‌اند. در انتظار راه‌اندازی نسخهٔ جدید…";
    const deadline = Date.now() + 200000;
    while (Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      const status = await updateServerStatus().catch(() => null);
      if (status?.instance && status.instance !== before.instance) {
        if (status.app_version !== release.latest.replace(/^v/, "")) {
          void refreshStatus();
          showMessage("نصب تأیید نشد. نسخهٔ " + status.app_version + " در حال اجراست. گزارش data/logs/update.log را بررسی کنید.");
          return;
        }
        setProgress(100);
        await new Promise((resolve) => setTimeout(resolve, 350));
        window.location.reload();
        return;
      }
    }
    showMessage("راه‌اندازی نسخهٔ جدید تأیید نشد. در پوشهٔ برنامه، فایل data/logs/update.log را بررسی کنید.");
  } catch (error) {
    showMessage(error instanceof TypeError
      ? "ارتباط با برنامه برقرار نشد. برنامه را باز کنید و دوباره برای به‌روزرسانی تلاش کنید."
      : error.message);
  } finally {
    clearInterval(progressTimer);
    progress.remove();
    buttonIcon.classList.remove("service-refresh-spinner");
    button.disabled = false;
  }
}

async function exitApp() {
  const confirmed = await confirmDialog(
    "اگر ارسالی در حال انجام است، پس از پایان ردیف جاری متوقف می‌شود.",
    { title: "برنامه بسته شود؟", okText: "بستن برنامه", danger: true },
  );
  if (!confirmed) return;
  stopPolling();
  await autosaveFormProfile();  // what was typed last is kept before the server goes away
  try {
    await fetch("/api/shutdown", { method: "POST" });
  } catch (_error) {
    // The server closes its connection while shutting down; that is expected.
  }
  const note = document.createElement("p");
  note.textContent = "برنامه بسته شد. می‌توانید این پنجره را ببندید.";
  document.body.replaceChildren(note);
  window.close();  // a browser may refuse this for a tab the user's system opened; the note then stays
}

async function refreshStatus() {
  try {
    const data = await readJson(await fetch("/api/status", { cache: "no-store" }));
    renderStatus(data);
    if (data.status === "running") {
      ensurePolling();
    } else {
      stopPolling();
    }
  } catch (error) {
    stopPolling();
    showMessage(error.message);
  }
}

function refreshButtons(data) {
  const running = data.status === "running";
  const bulk = state.mode === "bulk";
  const uploaded = state.profile !== null && state.uploadedProfileId === state.profile.id;
  const hasMethod = state.currentOp !== null;
  const columnCount = currentColumns().length;

  setDisabled(el("endpoint"), running);
  setDisabled(el("discoverButton"), running);
  setDisabled(el("settingsFields"), running);
  setDisabled(el("methodInput"), running || state.operations.length === 0);
  setDisabled(el("methodRename"), running || !state.currentOp);
  setDisabled(el("methodToggle"), state.operations.length === 0);
  setDisabled(el("methodSave"), running);
  setDisabled(el("mappingFields"), running);
  setDisabled(el("headersFields"), running);
  setDisabled(el("manualSubmit"), running || !hasMethod);
  setDisabled(el("uploadFields"), running);
  setDisabled(el("templateButton"), running || parameterCount() === 0);

  el("modeBlock").hidden = !hasMethod;
  el("runCard").hidden = !hasMethod;

  const bulkRadio = document.querySelector('input[name="mode"][value="bulk"]');
  bulkRadio.disabled = columnCount === 0;
  if (columnCount === 0 && state.mode === "bulk") {
    document.querySelector('input[name="mode"][value="manual"]').checked = true;
    setMode("manual");
  }

  el("startButton").hidden = !bulk;
  setDisabled(el("startButton"), running || !uploaded || data.status === "idle");
  setDisabled(el("stopButton"), !running || data.stopping);
  setDisabled(el("downloadButton"), !data.can_download);
  updateStepper();
  scheduleSectionFocus();
}

function ensurePolling() {
  if (state.pollTimer === null) {
    state.pollTimer = setInterval(refreshStatus, POLL_INTERVAL_MS);
  }
}

function stopPolling() {
  if (state.pollTimer !== null) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

/* ----- wiring ----- */


/* ----- every drop-down list uses the same searchable field as the method picker ----- */

const SELECT_LISTS = ["authType", "dashRange", "dashEndpoint", "schedInterval", "restVerb", "restAuthType"];
const selectCombos = [];

function enhanceSelects() {
  for (const id of SELECT_LISTS) {
    const select = document.getElementById(id);
    if (select) enhanceSelect(select);
  }
  document.addEventListener("mousedown", (event) => {
    for (const combo of selectCombos) {
      if (!combo.wrap.contains(event.target)) combo.close();
    }
  });
}

function enhanceSelect(select) {
  if (!select.dataset.combo) selectCombos.push(buildSelectCombo(select));
}

function buildSelectCombo(select, { floating = false } = {}) {
  select.dataset.combo = "1";
  select.classList.add("native-select");
  let wrap = select.parentElement;
  if (!wrap.classList.contains("select-wrap")) {
    wrap = document.createElement("div");
    select.before(wrap);
    wrap.append(select);
  }
  wrap.classList.add("combo", "select-combo");
  wrap.querySelectorAll(".select-chevron").forEach((node) => node.remove());

  const input = document.createElement("input");
  input.type = "text";
  if (select.id) input.id = `${select.id}Input`;
  if (select.hasAttribute("aria-label")) input.setAttribute("aria-label", select.getAttribute("aria-label"));
  input.title = select.title;
  input.className = "select-input";
  input.autocomplete = "off";
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-expanded", "false");
  input.setAttribute("aria-autocomplete", "list");

  const actions = document.createElement("div");
  actions.className = "combo-actions";
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "combo-btn";
  toggle.title = "فهرست";
  toggle.setAttribute("aria-label", "باز و بسته کردن فهرست");
  toggle.append(iconElement("chevron"));
  actions.append(toggle);

  const list = document.createElement("ul");
  list.className = "combo-list select-list";
  list.setAttribute("role", "listbox");
  list.hidden = true;
  if (floating) list.setAttribute("popover", "manual");

  select.before(input, actions, list);
  let highlight = 0;

  const labelOf = () => {
    const option = select.options[select.selectedIndex];
    return option ? option.text : "";
  };
  const items = () => [...list.querySelectorAll("li[data-value]")];
  const updateHighlight = () => {
    const options = items();
    options.forEach((item, index) => item.setAttribute("aria-selected", String(index === highlight)));
    const active = options[highlight];
    if (!active) return;
    if (!floating) {
      active.scrollIntoView({ block: "nearest" });
      return;
    }
    const itemBounds = active.getBoundingClientRect();
    const listBounds = list.getBoundingClientRect();
    if (itemBounds.top < listBounds.top) list.scrollTop += itemBounds.top - listBounds.top;
    else if (itemBounds.bottom > listBounds.bottom) list.scrollTop += itemBounds.bottom - listBounds.bottom;
  };

  const combo = {
    wrap,
    sync() {
      input.disabled = select.disabled;
      toggle.disabled = select.disabled;
      wrap.hidden = select.hidden;
      if (document.activeElement !== input) input.value = labelOf();
    },
    open(query = "") {
      if (select.disabled) return;
      const needle = query.trim().toLowerCase();
      const options = [...select.options].filter((option) => !needle || option.text.toLowerCase().includes(needle));
      if (options.length === 0) {
        const empty = document.createElement("li");
        empty.className = "empty";
        empty.textContent = "موردی پیدا نشد";
        list.replaceChildren(empty);
      } else {
        list.replaceChildren(...options.map((option) => {
          const item = document.createElement("li");
          item.setAttribute("role", "option");
          item.dataset.value = option.value;
          item.textContent = option.text;
          if (option.value === select.value) item.classList.add("is-current");
          // preventDefault: inside a <label> a click would also click the input and reopen the list
          item.addEventListener("click", (event) => {
            event.preventDefault();
            combo.choose(option.value);
          });
          return item;
        }));
      }
      highlight = Math.max(0, options.findIndex((option) => option.value === select.value));
      list.hidden = false;
      if (floating) {
        const bounds = wrap.getBoundingClientRect();
        const viewport = document.documentElement;
        const width = Math.min(Math.max(170, bounds.width), viewport.clientWidth - 16);
        const below = viewport.clientHeight - bounds.bottom - 8;
        const above = bounds.top - 8;
        const opensUp = below < 140 && above > below;
        list.style.width = `${width}px`;
        list.style.left = `${Math.max(8, Math.min(bounds.right - width, viewport.clientWidth - width - 8))}px`;
        list.style.maxHeight = `${Math.max(0, Math.min(300, opensUp ? above : below))}px`;
        list.style.top = opensUp ? "auto" : `${bounds.bottom + 4}px`;
        list.style.bottom = opensUp ? `${window.innerHeight - bounds.top + 4}px` : "auto";
        if (!list.matches(":popover-open")) list.showPopover();
      }
      toggle.classList.add("is-open");
      input.setAttribute("aria-expanded", "true");
      updateHighlight();
    },
    openAll() {
      combo.open(input.value === labelOf() ? "" : input.value);
    },
    close() {
      if (list.hidden) return;
      if (floating) list.hidePopover();
      list.hidden = true;
      toggle.classList.remove("is-open");
      input.setAttribute("aria-expanded", "false");
      combo.sync();
    },
    choose(value) {
      if (select.value !== value) {
        select.value = value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }
      combo.close();
      input.value = labelOf();
    },
  };

  // the native select stays the source of truth: code keeps reading and writing .value and .options
  const valueProperty = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
  Object.defineProperty(select, "value", {
    configurable: true,
    get() { return valueProperty.get.call(this); },
    set(next) { valueProperty.set.call(this, next); combo.sync(); },
  });
  new MutationObserver(() => {
    combo.sync();
    if (!list.hidden) combo.open(input.value === labelOf() ? "" : input.value);
  }).observe(select, { childList: true });
  new MutationObserver(() => combo.sync()).observe(select, { attributes: true, attributeFilter: ["disabled", "hidden"] });

  input.addEventListener("click", combo.openAll);
  input.addEventListener("focus", () => { if (!select.disabled) combo.openAll(); });
  input.addEventListener("input", () => combo.open(input.value));
  input.addEventListener("blur", () => combo.close());
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      if (list.hidden) combo.openAll();
      const delta = event.key === "ArrowDown" ? 1 : -1;
      highlight = Math.min(Math.max(highlight + delta, 0), Math.max(items().length - 1, 0));
      updateHighlight();
      event.preventDefault();
    } else if (event.key === "Enter") {
      if (!list.hidden && items()[highlight]) {
        combo.choose(items()[highlight].dataset.value);
        event.preventDefault();
      }
    } else if (event.key === "Escape" || event.key === "Tab") {
      combo.close();
    }
  });
  toggle.addEventListener("mousedown", (event) => event.preventDefault());
  toggle.addEventListener("click", (event) => {
    event.preventDefault();  // same reason as the options: the button is inside a <label>
    if (list.hidden) combo.openAll();
    else combo.close();
    input.focus();
  });
  list.addEventListener("mousedown", (event) => event.preventDefault());
  if (floating) {
    const closeOnMove = (event) => { if (!list.contains(event.target)) combo.close(); };
    list.addEventListener("toggle", () => {
      if (list.matches(":popover-open")) {
        document.addEventListener("scroll", closeOnMove, true);
        window.addEventListener("resize", closeOnMove);
      } else {
        document.removeEventListener("scroll", closeOnMove, true);
        window.removeEventListener("resize", closeOnMove);
      }
    });
  }

  combo.sync();
  return combo;
}

document.addEventListener("DOMContentLoaded", async () => {
  applyIcons();

  el("resetButton").addEventListener("click", resetForm);
  el("updateAppButton").addEventListener("click", updateApp);
  el("exitButton").addEventListener("click", exitApp);
  el("logoButton").addEventListener("click", () => el("aboutDialog").showModal());
  el("sidebarToggle").addEventListener("click", toggleSidebar);
  let storedCollapsed = false;
  try { storedCollapsed = localStorage.getItem("soaplab.sidebarCollapsed") === "1"; } catch (_error) { /* storage can be blocked */ }
  setSidebarCollapsed(storedCollapsed);
  el("aboutClose").addEventListener("click", () => el("aboutDialog").close());
  el("aboutDialog").addEventListener("click", (event) => {
    if (event.target === el("aboutDialog")) el("aboutDialog").close();
  });
  applyTheme(document.documentElement.dataset.theme);
  enhanceSelects();
  window.addEventListener("scroll", scheduleSectionFocus, { passive: true });
  window.addEventListener("resize", scheduleSectionFocus);
  scheduleSectionFocus();

  el("tabCalled").addEventListener("click", () => { closeDashboard(); showSidebarTab("called"); });
  el("tabCustom").addEventListener("click", () => { closeDashboard(); showSidebarTab("custom"); });
  el("modeTabSoap").addEventListener("click", () => showModeTab("soap"));
  el("modeTabRest").addEventListener("click", () => showModeTab("rest"));
  el("dashboardNav").addEventListener("click", openDashboard);
  setUpTrendFilters();
  el("dashBack").addEventListener("click", closeDashboard);
  el("dashKind").addEventListener("change", loadDashboard);
  el("dashRange").addEventListener("change", () => {
    const custom = el("dashRange").value === "custom";
    el("dashFromWrap").hidden = !custom;
    el("dashToWrap").hidden = !custom;
    if (!custom) loadDashboard();
  });
  el("dashFrom").addEventListener("change", loadDashboard);
  el("dashTo").addEventListener("change", loadDashboard);
  el("dashEndpoint").addEventListener("change", loadDashboard);
  el("dashRefresh").addEventListener("click", loadDashboard);
  el("dashTestRun").addEventListener("click", () => busy(el("dashTestRun"), runSelectedTests));
  el("compareButton").addEventListener("click", () => showCompare());
  el("compareClose").addEventListener("click", () => { el("comparePanel").hidden = true; });
  el("resultSortTime").addEventListener("click", () => {
    state.resultSort = state.resultSort === "slowest" ? "" : "slowest";
    el("resultSortTime").setAttribute("aria-pressed", String(state.resultSort === "slowest"));
    if (state.lastStatus) renderStatus(state.lastStatus);
  });
  el("sideSearch").addEventListener("input", () => applySideSearch("soap"));
  el("resultSearch").addEventListener("input", () => {
    if (state.lastStatus) renderStatus(state.lastStatus);
  });
  setUpPickSearch("dashMethods");
  setUpPickSearch("schedMethods");
  el("dashTestCancel").addEventListener("click", cancelTests);
  el("schedSave").addEventListener("click", () => busy(el("schedSave"), saveSchedule));
  el("baleSave").addEventListener("click", () => busy(el("baleSave"), saveBale));
  el("baleTest").addEventListener("click", () => busy(el("baleTest"), testBale));
  showSidebarTab(state.sidebarTab);
  // which world was open last time: SOAP by default, so the current user notices nothing
  let storedMode = "soap";
  try { storedMode = localStorage.getItem("soaplab.modeTab") === "rest" ? "rest" : "soap"; } catch (_error) { /* storage can be blocked */ }
  showModeTab(storedMode);

  /* ----- REST editor wiring ----- */
  el("restNewButton").addEventListener("click", restNewRequest);
  el("restSendButton").addEventListener("click", () => busy(el("restSendButton"), restExecute));
  // the copy beside the address presses the main send button and follows its disabled / loading look
  const sendTop = el("restSendTop");
  const sendMain = el("restSendButton");
  sendTop.addEventListener("click", () => sendMain.click());
  new MutationObserver(() => {
    sendTop.disabled = sendMain.disabled;
    sendTop.classList.toggle("is-loading", sendMain.classList.contains("is-loading"));
  }).observe(sendMain, { attributes: true, attributeFilter: ["disabled", "class"] });
  el("restSendStop").addEventListener("click", () => { if (restSendController) restSendController.abort(); });
  el("restSaveButton").addEventListener("click", () => busy(el("restSaveButton"), restSave));
  el("restUrl").addEventListener("keydown", (event) => {
    if (event.key === "Enter") busy(el("restSendButton"), restExecute);
  });
  el("restSideSearch").addEventListener("input", () => applySideSearch("rest"));
  el("restAddParam").addEventListener("click", () => el("restParamsRows").append(kvRow()));
  el("restAddHeader").addEventListener("click", () => el("restHeadersRows").append(kvRow()));
  el("restAddFormParam").addEventListener("click", () => el("restFormRows").append(kvRow()));
  for (const input of document.querySelectorAll('input[name="restBodyMode"]')) {
    input.addEventListener("change", () => setRestBodyMode(restBodyMode()));
  }
  setUpBodyTools();
  el("restBodyText").addEventListener("input", () => { renderBodyGutter(); syncResendBody(); });
  el("restBodyText").addEventListener("scroll", () => { el("restBodyGutter").scrollTop = el("restBodyText").scrollTop; });
  renderBodyGutter();
  el("restFormatBody").addEventListener("click", () => formatJsonField("restBodyText", () => { renderBodyGutter(); syncResendBody(); }));
  el("restResendText").addEventListener("input", () => {
    el("restBodyText").value = el("restResendText").value;
    renderBodyGutter();
    renderCodeGutter("restResendText", "restResendGutter");
  });
  el("restResendText").addEventListener("scroll", () => { el("restResendGutter").scrollTop = el("restResendText").scrollTop; });
  el("restResendFormat").addEventListener("click", () => formatJsonField("restResendText", () => {
    el("restBodyText").value = el("restResendText").value;
    renderBodyGutter();
    renderCodeGutter("restResendText", "restResendGutter");
  }));
  el("restResendButton").addEventListener("click", () => busy(el("restResendButton"), restExecute));
  el("shareCall").addEventListener("click", shareSingleCall);
  // the full-screen icon on the frame of a code field; Escape closes it
  for (const button of document.querySelectorAll(".code-expand")) {
    button.addEventListener("click", () => button.closest(".code-field").classList.toggle("fullscreen"));
  }
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    for (const field of document.querySelectorAll(".code-field.fullscreen, .code-box.fullscreen")) field.classList.remove("fullscreen");
  });
  el("restCallLogButton").addEventListener("click", downloadRestCallLog);
  el("restResponseXlsxButton").addEventListener("click", () => { window.location.href = "/api/rest/response-xlsx"; });

  el("restAuthType").addEventListener("change", () => setRestAuthType(el("restAuthType").value));
  for (const input of document.querySelectorAll('input[name="restTab"]')) {
    input.addEventListener("change", () => showRestTab(input.value));
  }
  for (const input of document.querySelectorAll('input[name="restBodyView"]')) {
    input.addEventListener("change", renderRestBodyView);
  }
  el("restAddRule").addEventListener("click", () => {
    el("restRulesBody").append(restRuleRow());
  });
  el("restTestRulesButton").addEventListener("click", () => busy(el("restTestRulesButton"), restTestRules));
  el("restTemplateButton").addEventListener("click", restDownloadTemplate);
  el("restUploadButton").addEventListener("click", () => busy(el("restUploadButton"), restUploadBatch));
  el("restBatchStart").addEventListener("click", restStartBatch);
  el("restBatchStop").addEventListener("click", restStopBatch);
  el("restBatchDownload").addEventListener("click", restDownloadResults);
  el("restFileInput").addEventListener("change", () => {
    el("restBatchStart").disabled = true;
    showFileState("restDropzone", "restFileInput", "restFileName");
  });
  for (const type of ["dragenter", "dragover"]) {
    el("restDropzone").addEventListener(type, () => el("restDropzone").classList.add("is-over"));
  }
  for (const type of ["dragleave", "drop"]) {
    el("restDropzone").addEventListener(type, () => el("restDropzone").classList.remove("is-over"));
  }
  restNewRequest();
  el("newGroup").addEventListener("click", () => openGroupEditor(null));
  el("helpEdit").addEventListener("click", openHelpEditor);
  el("sideMenuHost").replaceChildren(menuButton(() => sideToolbarItems(), "عملیات سرویس‌های فراخوانی‌شده", "settings"));
  // the REST sidebar's toolbar menu: one import entry, shared with the importFile input above
  el("restSideMenuHost").replaceChildren(menuButton(() => [
    { label: "ایمپورت از فایل (OpenAPI، Postman و SoapUI)", icon: "download", onClick: () => el("importFile").click() },
  ], "عملیات سرویس‌های REST", "settings"));
  el("importFile").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (file) await importFromFile(file);
  });
  el("helpDownload").addEventListener("click", downloadHelp);
el("helpDownloadCopy").addEventListener("click", downloadHelp);
  el("helpCancel").addEventListener("click", () => { el("helpEditor").hidden = true; });
  el("helpSave").addEventListener("click", () => busy(el("helpSave"), saveHelp));
  el("helpAddCode").addEventListener("click", () => {
    el("helpCodes").append(helpCodeRow({ code: "", message: "" }));
    placeAddCodeButton();
  });
  el("groupCancel").addEventListener("click", closeGroupEditor);
  el("groupSave").addEventListener("click", () => busy(el("groupSave"), saveGroupEditor));
  refreshServices();
  el("themeToggle").addEventListener("click", toggleTheme);
  for (const tab of document.querySelectorAll(".stepper .step[data-tab]")) {
    tab.addEventListener("click", () => showTab(tab.dataset.world, tab.dataset.tab));
  }
  document.addEventListener("input", updateRestTabs);
  document.addEventListener("change", updateRestTabs);
  wireRevealOnChange();
  // the profile menu: a click on its dots opens or closes it; any other click, or a choice, closes it
  document.addEventListener("click", (event) => {
    const toggle = event.target.closest(".profile-menu-toggle");
    for (const menu of document.querySelectorAll(".profile-menu")) {
      const list = menu.querySelector(".profile-menu-list");
      const button = menu.querySelector(".profile-menu-toggle");
      const open = Boolean(toggle) && menu.contains(toggle) && list.hidden;
      list.hidden = !open;
      button.setAttribute("aria-expanded", String(open));
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    for (const list of document.querySelectorAll(".profile-menu-list")) list.hidden = true;
  });

  const dropzone = el("dropzone");
  const showFileName = () => {
    // a newly chosen file must be uploaded before it can be sent
    state.uploadedProfileId = null;
    showFileState("dropzone", "fileInput", "fileName");
    refreshButtons(state.lastStatus || IDLE_STATUS);
  };
  el("fileInput").addEventListener("change", showFileName);
  for (const type of ["dragenter", "dragover"]) {
    dropzone.addEventListener(type, () => dropzone.classList.add("is-over"));
  }
  for (const type of ["dragleave", "drop"]) {
    dropzone.addEventListener(type, () => dropzone.classList.remove("is-over"));
  }

  el("discoverButton").addEventListener("click", () => busy(el("discoverButton"), discover));
  for (const id of ["transportUser", "transportPassword"]) {
    const input = el(id);
    input.setAttribute("aria-haspopup", "menu");
    input.setAttribute("aria-expanded", "false");
    input.title = "برای دیدن مقادیر این نشست دوبار کلیک کنید.";
    input.addEventListener("dblclick", () => showSoapCredentialHistory(input));
    input.addEventListener("keydown", (event) => {
      if (event.altKey && event.key === "ArrowDown") {
        event.preventDefault();
        showSoapCredentialHistory(input);
      }
    });
  }
  el("endpoint").addEventListener("keydown", (event) => {
    if (event.key === "Enter") busy(el("discoverButton"), discover);
  });
  el("endpoint").addEventListener("change", () => {
    // Only the picker is disabled here. Hiding or showing sections on this event would move the next button
    // under the pointer and swallow the click; the page is updated when the endpoint is discovered again.
    setDisabled(el("methodInput"), true);
    closeMethodList();
    el("serviceInfo").lastElementChild.textContent = "آدرس تغییر کرد. دوباره متدها را دریافت کنید.";
    // an address that is already saved brings back its connection settings (filling fields does not move the page)
    const known = state.services.find((service) => service.endpoint === el("endpoint").value.trim());
    if (known) fillConnection(known);
  });

  el("togglePassword").addEventListener("click", () => {
    const input = el("transportPassword");
    input.type = input.type === "password" ? "text" : "password";
  });

  el("methodInput").addEventListener("focus", () => openMethodList(""));
  el("methodInput").addEventListener("input", (event) => openMethodList(event.target.value));
  el("methodInput").addEventListener("keydown", onMethodKeydown);
  el("methodInput").addEventListener("blur", () => {
    setTimeout(() => {
      if (state.renaming) return;
      closeMethodList();
      el("methodInput").value = state.currentOp ? state.currentOp.display_name : "";
    }, 150);
  });
  el("methodList").addEventListener("mousedown", (event) => {
    const item = event.target.closest("li[data-name]");
    if (item) {
      event.preventDefault();
      chooseMethod(item.dataset.name);
    }
  });
  for (const control of ["methodToggle", "methodRename", "methodSave", "methodCancel"]) {
    el(control).addEventListener("mousedown", (event) => event.preventDefault());
  }
  el("methodToggle").addEventListener("click", () => {
    if (el("methodList").hidden) openMethodList("");
    else closeMethodList();
  });
  el("methodRename").addEventListener("click", () => setRenameMode(true));
  el("methodSave").addEventListener("click", () => busy(el("methodSave"), saveMethodName));
  el("methodCancel").addEventListener("click", () => setRenameMode(false));
  el("methodInput").addEventListener("keydown", (event) => {
    if (!state.renaming) return;
    if (event.key === "Enter") {
      event.preventDefault();
      busy(el("methodSave"), saveMethodName);
    } else if (event.key === "Escape") {
      event.preventDefault();
      setRenameMode(false);
    }
  });

  el("mappingBody").addEventListener("input", onMappingInput);
  el("showHiddenSoapParams").addEventListener("click", (event) => {
    const button = event.currentTarget;
    const show = button.getAttribute("aria-pressed") !== "true";
    button.setAttribute("aria-pressed", String(show));
    button.title = show ? "پنهان کردن دوبارهٔ فیلدهای مخفی" : "نمایش فیلدهای مخفی";
    button.replaceChildren(iconElement(show ? "eye" : "eyeOff"));
    renderMapping();
  });
  el("mappingBody").addEventListener("change", onParamLabelChange);
  el("addHeaderButton").addEventListener("click", () => {
    state.profileDirty = true;
    state.draftHeaders.push({ name: "", value: "", secret: false });
    renderDraftHeaders();
  });

  for (const radio of document.querySelectorAll('input[name="mode"]')) {
    radio.addEventListener("change", (event) => setMode(event.target.value));
  }
  el("manualSubmit").addEventListener("click", () => busy(el("manualSubmit"), manualSubmit));
  el("loaderStop").addEventListener("click", () => { if (state.loaderStop) state.loaderStop(); });
  el("loaderHide").addEventListener("click", () => { el("callOverlay").hidden = true; });  // the bar on top stays
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !el("callOverlay").hidden) el("callOverlay").hidden = true;
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden) autosaveFormProfile(); });
  el("uploadButton").addEventListener("click", () => busy(el("uploadButton"), upload));
  el("startButton").addEventListener("click", () => busy(el("startButton"), startBulk));
  mirrorStartButton("bulkCallButton", "startButton", startBulk);
  mirrorStartButton("restBulkCallButton", "restBatchStart", restStartBatch);
  el("stopButton").addEventListener("click", stopRun);
  el("templateButton").addEventListener("click", () => busy(el("templateButton"), async () => {
    const profile = await ensureProfile();
    if (parameterCount() === 0) {
      showMessage("این متد ورودی اکسل ندارد؛ فایل نمونه ساخته نمی‌شود.");
      return;
    }
    window.location.href = `/api/template?profile=${encodeURIComponent(profile.id)}`;
  }));
  el("downloadButton").addEventListener("click", () => {
    window.location.href = "/api/download";
  });

  for (const chip of document.querySelectorAll(".chip[data-filter]")) {
    chip.addEventListener("click", () => {
      state.filter = chip.dataset.filter;
      for (const other of document.querySelectorAll(".chip[data-filter]")) {
        other.classList.toggle("active", other === chip);
      }
      if (state.lastStatus) renderStatus(state.lastStatus);
    });
  }
  el("resultBody").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-index]");
    if (button) busy(button, () => toggleDetails(Number(button.dataset.index)));
  });

  setMode(state.mode);
  initFormProfiles();
  await loadProfileSummaries().catch(() => {});
  await reloadFormProfiles().catch((error) => showMessage(error.message));
  await openFirstFormProfileIfNone("soap").catch((error) => showMessage(error.message));
  await refreshStatus();
});

/* ================================================================================
   REST world: mode tabs, the REST sidebar, the request editor and the response view.
   Everything here talks only to /api/rest/* endpoints; the SOAP world above is untouched.
   ================================================================================ */

/* ----- the two world tabs ----- */

function showModeTab(mode) {
  state.modeTab = mode;
  document.querySelector(".app").classList.toggle("mode-rest", mode === "rest");
  el("modeTabSoap").classList.toggle("is-active", mode === "soap");
  el("modeTabRest").classList.toggle("is-active", mode === "rest");
  el("modeTabSoap").setAttribute("aria-selected", String(mode === "soap"));
  el("modeTabRest").setAttribute("aria-selected", String(mode === "rest"));
  // the sidebar shows the REST list only in the REST world; in that world its tab is the called-services tab
  el("panelRest").hidden = mode !== "rest";
  el("tabCalled").setAttribute("aria-controls", mode === "rest" ? "panelRest" : "panelCalled");
  // choosing a world leaves the dashboard, so the editor of that world is visible again
  setDashboardView(false);
  showTab(mode, TAB_WORLDS[mode].first);
  updateRestTabs();
  try { localStorage.setItem("soaplab.modeTab", mode); } catch (_error) { /* storage can be blocked */ }
}

/* ----- the REST sidebar ----- */

// every service frame gets its own colour for the border and the side bar; it comes from the address, so a service
// keeps its colour when the list changes, and two frames next to each other never share one
const SERVICE_HUES = [172, 210, 265, 320, 12, 32, 50, 95, 140];

function applyServiceAccents(list) {
  let previous = -1;
  for (const block of list.querySelectorAll(":scope > .service-block")) {
    let hash = 0;
    for (const char of block.dataset.endpoint || block.title || "") hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
    let slot = hash % SERVICE_HUES.length;
    if (slot === previous) slot = (slot + 1) % SERVICE_HUES.length;
    previous = slot;
    block.style.setProperty("--svc-h", String(SERVICE_HUES[slot]));
  }
}

function renderRestServices() {
  const services = state.rest.services;
  el("restServicesEmpty").hidden = services.length > 0;
  el("restServicesList").replaceChildren(...services.map((service) => serviceBlock("rest", service)));
  applySideSearch("rest");
  applyServiceAccents(el("restServicesList"));
}

// the last segment of an address or path ("/ITWSApi/V1/GetX?a=1" -> "GetX"); empty for a host-only address
function lastPathSegment(address) {
  let path = String(address || "");
  if (/^https?:\/\//i.test(path)) {
    try { path = new URL(path).pathname; } catch (error) { return ""; }
  }
  path = path.split(/[?#]/)[0].replace(/\/+$/, "");
  const segment = path.split("/").pop() || "";
  try { return decodeURIComponent(segment); } catch (error) { return segment; }
}

// a REST service without its own name is named after the end of its address; the host is the fallback
function restServiceDisplayName(service) {
  if (service.custom_name || !service.endpoint) return service.name;
  let host = "";
  try { host = new URL(service.endpoint).host; } catch (error) { host = ""; }
  if (service.name !== host) return service.name;
  const segments = new Set(service.methods.map((method) => lastPathSegment(method.path)).filter(Boolean));
  return segments.size === 1 ? [...segments][0] : service.name;
}

/* renaming a service from the REST sidebar: the same store, redrawn on this side only */
/* ----- the editor: filling and collecting ----- */

function kvRow(name = "", value = "", options = {}) {
  const row = document.createElement("div");
  row.className = "kv-row";
  const nameInput = document.createElement("input");
  nameInput.type = "text";
  nameInput.className = "kv-name";
  nameInput.value = name;
  nameInput.placeholder = options.namePlaceholder || "نام";
  nameInput.autocomplete = "off";
  nameInput.spellcheck = false;
  const valueInput = document.createElement("input");
  valueInput.type = options.secret ? "password" : "text";
  valueInput.className = "kv-value";
  valueInput.value = value;
  valueInput.placeholder = options.valuePlaceholder || "مقدار";
  valueInput.autocomplete = "off";
  valueInput.spellcheck = false;
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "kv-remove";
  remove.textContent = "×";
  remove.setAttribute("aria-label", "حذف ردیف");
  remove.addEventListener("click", () => row.remove());
  row.append(nameInput, valueInput, remove);
  return row;
}

function kvFill(container, pairs) {
  container.replaceChildren(...(pairs || []).map((pair) => kvRow(pair.name, pair.value)));
}

function kvCollect(container) {
  return [...container.querySelectorAll(".kv-row")].map((row) => ({
    name: row.querySelector(".kv-name").value.trim(),
    value: row.querySelector(".kv-value").value,
  }));
}

function restBodyMode() {
  const checked = document.querySelector('input[name="restBodyMode"]:checked');
  return checked ? checked.value : "none";
}

function setRestBodyMode(mode) {
  for (const input of document.querySelectorAll('input[name="restBodyMode"]')) {
    input.checked = input.value === mode;
  }
  el("restBodyTextWrap").hidden = !(mode === "json" || mode === "raw");
  el("restFormatBody").hidden = mode !== "json";
  el("restBodyFormWrap").hidden = mode !== "form";
  syncResendBody();
}

const REST_TAB_PANELS = { params: "restTabParams", headers: "restTabHeaders", body: "restTabBody", auth: "restTabAuth" };

function showRestTab(name) {
  for (const tab of document.querySelectorAll('input[name="restTab"]')) tab.checked = tab.value === name;
  for (const [key, id] of Object.entries(REST_TAB_PANELS)) el(id).hidden = key !== name;
}

function setRestAuthType(type) {
  el("restAuthType").value = type;
  el("restAuthBasic").hidden = type !== "basic";
  el("restAuthBearer").hidden = type !== "bearer";
  el("restAuthApikey").hidden = type !== "apikey";
}

function restCollectDefinition() {
  const mode = restBodyMode();
  const body = { mode, text: "", params: [] };
  if (mode === "json" || mode === "raw") body.text = el("restBodyText").value;
  if (mode === "form") body.params = kvCollect(el("restFormRows"));
  const type = el("restAuthType").value;
  const auth = { type };
  if (type === "basic") {
    auth.username = el("restAuthUser").value;
    auth.password = el("restAuthPassword").value;
  } else if (type === "bearer") {
    auth.token = el("restAuthToken").value;
  } else if (type === "apikey") {
    auth.header_name = el("restAuthKeyName").value.trim();
    auth.header_value = el("restAuthKeyValue").value;
  }
  return {
    verb: el("restVerb").value,
    path: el("restUrl").value.trim(),
    query_params: kvCollect(el("restParamsRows")),
    headers: kvCollect(el("restHeadersRows")),
    body,
    auth,
    result: restCollectRules(),
  };
}

function restFillEditor(definition) {
  showRestTab("auth");
  el("restVerb").value = definition.verb || "GET";
  el("restUrl").value = definition.path || "";
  kvFill(el("restParamsRows"), definition.query_params);
  kvFill(el("restHeadersRows"), definition.headers);
  const body = definition.body || {};
  setRestBodyMode(body.mode || "none");
  el("restBodyText").value = body.text || "";
  renderBodyGutter();
  syncResendBody();
  kvFill(el("restFormRows"), body.params);
  const auth = definition.auth || { type: "none" };
  setRestAuthType(auth.type || "none");
  el("restAuthUser").value = auth.username || "";
  el("restAuthPassword").value = auth.password || "";
  el("restAuthToken").value = auth.token || "";
  el("restAuthKeyName").value = auth.header_name || "";
  el("restAuthKeyValue").value = auth.header_value || "";
  restFillRules(definition.result || {});
}

function restNewRequest() {
  closeDashboard();
  restSavedSnapshot = null;
  clearRestForm();
}

async function openRestMethod(service, method) {
  if (state.rest.editing) restProfileState();  // keeps what the request being left holds
  closeDashboard();  // the editor is shown, not the dashboard
  try {
    const query = new URLSearchParams({ endpoint: service.endpoint, operation: method.operation }).toString();
    const data = await readJson(await fetch(`/api/rest/method?${query}`, { cache: "no-store" }));
    const remembered = lastInputs.rest[memoryKey(service.endpoint, method.operation)];
    state.rest.editing = { endpoint: service.endpoint, operation: method.operation };
    const chip = el("restEditingChip");
    chip.hidden = false;
    chip.textContent = "در حال ویرایش نسخه ذخیره‌شده";
    chip.className = "status-chip running";
    el("restTitle").value = method.title || data.definition.title || "";
    restFillEditor(data.definition);
    restSavedSnapshot = restEditorSnapshot();
    if (remembered) {  // the last inputs typed for this method; "save" still decides what the saved method holds
      el("restTitle").value = remembered.title;
      restFillEditor(remembered.definition);
    }
    refreshFormProfileDirty();
    el("restResponseCard").hidden = true;
    restBatchVisible();
    try { clearInterval(restBatchPollTimer); restPollStatus(); } catch (_error) { /* no batch state yet */ }
  } catch (error) {
    showMessage(error.message);
  }
}

/* ----- executing ----- */

function formatBytes(size) {
  if (!size && size !== 0) return "—";
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function privateShareField(name) {
  return /password|passwd|secret|token|apikey|authorization|cookie|nationalcode|^pass$/i.test(name.replace(/[-_]/g, ""));
}

function shareFields(fields) {
  return fields.map(({ name, value }) => {
    return name + ": " + (privateShareField(name) ? "••••" : value);
  }).join("\n");
}

function shareSingleCall() {
  const log = state.rest.callLog;
  if (!log) return showMessage("اطلاعات فراخوانی موجود نیست.");
  const query = Array.from(new URL(log.request.url).searchParams, ([name, value]) => ({ name, value }));
  const time = new Date(log.called_at).toLocaleString("sv-SE", { hour12: false });
  previewCall(time, [shareFields(query), log.request.body].filter(Boolean).join("\n"),
    log.response.body || log.response.problem, log.response, state.rest.response.share_name || log.request.verb);
}

function shareRowButton(item, rest) {
  return iconButton("btn btn-outline btn-small share-row", "share", "اشتراک‌گذاری ردیف " + item.line, async () => {
    const cache = rest ? state.restResponseCache : state.responseCache;
    try {
      await fetchRowDetail(rest ? "/api/rest/batch/response" : "/api/response", cache, item.index);
      const record = cache.get(item.index);
      if (record.line !== item.line || (item.sent_at && item.sent_at !== record.sentAt)) {
        return showMessage("نتایج تغییر کرده‌اند. ردیف را دوباره انتخاب کنید.");
      }
      previewCall(record.sentAt || item.sent_at, shareFields(record.inputs), record.text, item, record.shareName);
    } catch {
      showMessage("دریافت جزئیات ردیف برای اشتراک‌گذاری ممکن نشد.");
    }
  });
}

function callImage(time, input, output, info, name, logo) {
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  const code = '22px Consolas, Tahoma, monospace';
  ctx.font = code;
  function wrap(text) {
    const lines = [];
    for (const line of text.replace(/\r\n?/g, "\n").split("\n")) {
      let part = "";
      for (const character of line) {
        if (ctx.measureText(part + character).width > 1020) {
          lines.push(part);
          part = "";
        }
        part += character;
        if (lines.length >= 380) throw new Error("Image too tall");
      }
      lines.push(part);
      if (lines.length > 380) throw new Error("Image too tall");
    }
    return lines;
  }
  const request = wrap(input || "ورودی ثبت نشده است");
  let responseText = output || "پاسخی ثبت نشده است";
  try {
    responseText = JSON.stringify(JSON.parse(responseText), (key, value) =>
      privateShareField(key) ? "••••" : value, 2);
  } catch { /* Plain text and XML retain their original formatting. */ }
  const response = wrap(responseText);
  canvas.width = 1120;
  const titleFont = 'bold 25px Vazirmatn, Tahoma';
  ctx.font = titleFont;
  const badgeWidth = 280;
  const serviceLines = name ? wrap(name.trim()) : [];
  const extra = serviceLines.length * 38;
  canvas.height = 350 + extra + (request.length + response.length) * 34;
  function rect(y, height, color) {
    ctx.fillStyle = color;
    ctx.fillRect(0, y, canvas.width, height);
  }
  function label(text, y, rtl, color, width = 1020) {
    ctx.font = titleFont;
    ctx.fillStyle = color;
    ctx.direction = rtl ? "rtl" : "ltr";
    ctx.textAlign = rtl ? "right" : "left";
    ctx.fillText(text, rtl ? 1070 : 50, y, width);
  }
  rect(0, canvas.height, "#f2f7f6");
  rect(0, 84 + extra, "#0f766e");
  const center = 42;
  ctx.save();
  ctx.fillStyle = "#f0fdfa";
  ctx.beginPath();
  ctx.roundRect(50, center - 29, badgeWidth, 58, 29);
  ctx.fill();
  ctx.save();
  ctx.beginPath();
  ctx.arc(80, center, 23, 0, Math.PI * 2);
  ctx.clip();
  ctx.drawImage(logo, 57, center - 23, 46, 46);
  ctx.restore();
  ctx.textBaseline = "middle";
  ctx.direction = "ltr";
  ctx.textAlign = "left";
  ctx.font = "bold 23px Arial";
  ctx.fillStyle = "#095b55";
  ctx.fillText("API Lab", 112, center + 1, 90);
  ctx.direction = "rtl";
  ctx.textAlign = "right";
  ctx.font = "19px Vazirmatn, Tahoma";
  ctx.fillStyle = "#365956";
  ctx.fillText("فراخوانی شده با", 313, center + 1, 110);
  ctx.restore();
  label("گزارش فراخوانی سرویس", 52, true, "white");
  ctx.direction = /^[^a-zA-Z\u0600-\u06ff]*[\u0600-\u06ff]/.test(name) ? "rtl" : "ltr";
  serviceLines.forEach((line, i) => ctx.fillText(line, 1070, 96 + i * 38));
  ctx.translate(0, extra);
  label("زمان فراخوانی   " + (time ? "\u2066" + time + "\u2069" : "ثبت نشده"), 135, true, "#14212b");
  label([info.http_status && "HTTP " + info.http_status, info.duration_ms != null && info.duration_ms + " ms"]
    .filter(Boolean).join("    •    "), 135, false, "#0f766e");
  function section(title, lines, y, background, color) {
    const height = 84 + lines.length * 34;
    rect(y, height, background);
    label(title, y + 41, true, color);
    ctx.direction = "ltr";
    ctx.textAlign = "left";
    ctx.font = code;
    lines.forEach((line, index) => ctx.fillText(line, 50, y + 77 + index * 34));
    return y + height + 12;
  }
  const next = section("ورودی درخواست", request, 158, "#ffffff", "#14212b");
  section("پاسخ سرویس", response, next, "#101c29", "#eef6ff");
  return canvas;
}

async function previewCall(time, input, output, info, name) {
  const dialog = el("shareDialog");
  const help = el("shareHelp");
  const actions = el("shareActions");
  if (dialog.open) return;
  dialog.showModal();
  help.textContent = "در حال آماده‌سازی تصویر…";
  const cleanup = () => {
    actions.replaceChildren();
    el("sharePreview").replaceChildren();
  };
  dialog.onclose = cleanup;
  try {
    const logo = document.querySelector("#logoButton img");
    await Promise.all([document.fonts.ready, logo.decode()]);
    const canvas = callImage(time, input, output, info, name, logo);
    const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/png"));
    if (!dialog.open || dialog.onclose !== cleanup) return;
    if (!blob) throw new Error("PNG unavailable");
    el("sharePreview").replaceChildren(canvas);
    function action(name, icon, handler) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-small share-" + icon;
      button.append(iconElement(icon), name);
      button.onclick = async () => {
        try { await handler(); }
        catch (error) {
          if (error.name !== "AbortError") help.textContent = "انجام این عملیات ممکن نشد. دوباره تلاش کنید.";
        }
      };
      actions.append(button);
    }
    const copy = () => navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
    const canCopy = window.ClipboardItem && navigator.clipboard?.write;
    help.textContent = canCopy ? "" : "مرورگر از کپی تصویر پشتیبانی نمی‌کند. فایل PNG را دانلود کنید.";
    if (canCopy) action("کپی تصویر", "copy", async () => {
      await copy();
      help.textContent = "تصویر کپی شد. با Ctrl+V آن را در گفت‌وگو قرار دهید.";
    });
    action("دانلود PNG", "download", () => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "API-Lab-" + Date.now() + ".png";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    });
  } catch {
    help.textContent = "ساخت تصویر ممکن نشد. برای درخواست و پاسخ طولانی از دانلود لاگ یا فایل استفاده کنید.";
  }
}

function renderRestResponse(data) {
  state.rest.response = data;
  el("restResponseCard").hidden = false;
  syncResendBody();
  const chip = el("restStatusChip");
  if (!data.sent) {
    chip.textContent = data.problem === "invalid_url" ? "آدرس نامعتبر" : "ارسال نشد";
    chip.className = "status-chip bad";
  } else if (data.success) {
    chip.textContent = `HTTP ${data.http_status}`;
    chip.className = "status-chip ok";
  } else {
    chip.textContent = `HTTP ${data.http_status}`;
    chip.className = "status-chip bad";
  }
  el("restStatStatus").textContent = data.sent ? `HTTP ${data.http_status}` : "—";
  el("restStatTime").textContent = data.duration_ms ? `${data.duration_ms} ms` : "—";
  el("restStatSize").textContent = formatBytes(data.size_bytes);
  el("restStatResult").textContent = !data.sent ? "ارسال نشد" : (data.success ? "موفق" : "ناموفق");
  const note = el("restResultNote");
  if (data.sent && data.result_message && !data.success) {
    note.hidden = false;
    note.textContent = `علت: ${data.result_message}`;
  } else {
    note.hidden = true;
  }
  renderRestBodyView();
  const headerText = Object.entries(data.response_headers || {})
    .map(([name, value]) => `${name}: ${value}`).join("\n") || "—";
  el("restResponseHeaders").replaceChildren(codeBox(headerText, "rest-response-headers.txt"));
  // (7) the whole record of this call: input, output, time of the call and the response time
  state.rest.callLog = data.call_log || null;
  el("restCallLogButton").hidden = !state.rest.callLog;
}

function renderRestBodyView() {
  const data = state.rest.response;
  if (!data) return;
  const view = document.querySelector('input[name="restBodyView"]:checked');
  const raw = (view && view.value === "raw") || !data.response;
  const text = raw ? (data.response || "پاسخی دریافت نشد") : prettyJson(data.response);
  el("restResponseBody").replaceChildren(codeBox(text, raw ? "rest-response.txt" : "rest-response.json"));
}

// the full record of the last call as a JSON file: called at, the input, the output and the response time
function downloadRestCallLog() {
  const log = state.rest.callLog;
  if (!log) return;
  const stamp = String(log.called_at || "call").replace(/[:]/g, "-");
  saveTextFile(JSON.stringify(log, null, 2), `rest-call-log-${stamp}.json`);
}

// the saved method open in the editor (if any): a masked secret field then means the stored secret
function restEditingRef() {
  return state.rest.editing ? { endpoint: state.rest.editing.endpoint, operation: state.rest.editing.operation } : {};
}

// the single call in flight: the stop button aborts the wait in the page
let restSendController = null;

async function restExecute() {
  const definition = restCollectDefinition();
  if (!definition.path) {
    showMessage("آدرس کامل درخواست را وارد کنید.");
    return;
  }
  const controller = new AbortController();
  restSendController = controller;
  autosaveFormProfile();
  el("restSendStop").hidden = false;
  showLoader("در حال ارسال درخواست", { onStop: () => controller.abort() });
  try {
    const timeout = Number(el("restTimeout").value) || 30;
    const title = el("restTitle").value.trim();
    const data = await postJson("/api/rest/execute", { definition, title, timeout, ...restEditingRef() }, controller.signal);
    renderRestResponse(data);
    showTab("rest", "result");
    updateRestTabs();
    if (!data.sent) {
      showMessage(data.problem === "invalid_url"
        ? "آدرس درخواست معتبر نیست"
        : `ارتباط با سرویس برقرار نشد${data.detail ? `: ${data.detail}` : ""}`);
    } else {
      notify(`HTTP ${data.http_status} · ${data.duration_ms} ms${data.success ? "" : " (ناموفق)"}`);
    }
  } catch (error) {
    if (error.name === "AbortError") {
      showMessage("ارسال لغو شد. سرویس ممکن است هنوز در حال پاسخ باشد؛ نتیجه‌ی آن نمایش داده نمی‌شود.");
    } else {
      showMessage(error.message);
    }
  } finally {
    restSendController = null;
    el("restSendStop").hidden = true;
    hideLoader();
  }
}

/* ----- saving ----- */

// what the REST editor shows, as one text; compared with the saved text to see whether something is unsaved
let restSavedSnapshot = null;

function restEditorSnapshot() {
  return JSON.stringify({ title: el("restTitle").value.trim(), definition: restCollectDefinition() });
}

function restEditorUnsaved() {
  if (state.rest.editing) return restEditorSnapshot() !== restSavedSnapshot;
  return Boolean(el("restUrl").value.trim());  // a new request with an address is not saved yet
}

async function restSave() {
  const title = el("restTitle").value.trim();
  if (!title) {
    showMessage("برای ذخیره، نام نمایش درخواست را وارد کنید.");
    return;
  }
  const definition = restCollectDefinition();
  if (!definition.path) {
    showMessage("آدرس کامل درخواست را وارد کنید.");
    return;
  }
  const payload = { title, definition };
  if (state.rest.editing) {
    payload.endpoint = state.rest.editing.endpoint;
    payload.operation = state.rest.editing.operation;
  }
  try {
    const data = await postJson("/api/rest/save", payload);
    state.rest.editing = { endpoint: data.endpoint, operation: data.operation };
    restSavedSnapshot = restEditorSnapshot();
    const chip = el("restEditingChip");
    chip.hidden = false;
    chip.textContent = "ذخیره شد";
    chip.className = "status-chip ok";
    state.rest.services = data.services;
  } catch (error) {
    showMessage(error.message);
    return;
  }
  renderRestServices();
  restBatchVisible();
  notify("درخواست REST ذخیره شد.");
}

/* ----- success rules (phase 2 UI) ----- */

const REST_OPS = [
  { value: "eq", label: "برابر است با" },
  { value: "ne", label: "برابر نیست با" },
  { value: "contains", label: "شامل است" },
  { value: "exists", label: "موجود است" },
];

function restRuleRow(rule = {}) {
  const tr = document.createElement("tr");
  const pathCell = document.createElement("td");
  const pathInput = document.createElement("input");
  pathInput.type = "text";
  pathInput.dir = "ltr";
  pathInput.placeholder = "data.errorCode";
  pathInput.value = rule.path || "";
  pathInput.autocomplete = "off";
  pathInput.spellcheck = false;
  pathCell.append(pathInput);
  const opCell = document.createElement("td");
  const opWrap = document.createElement("span");
  opWrap.className = "select-wrap";
  const opSelect = document.createElement("select");
  for (const op of REST_OPS) opSelect.append(new Option(op.label, op.value));
  opSelect.value = rule.op || "eq";
  opWrap.append(opSelect);
  opCell.append(opWrap);
  enhanceSelect(opSelect);
  const valueCell = document.createElement("td");
  const valueInput = document.createElement("input");
  valueInput.type = "text";
  valueInput.dir = "ltr";
  valueInput.placeholder = "مقدار";
  valueInput.value = rule.value || "";
  valueInput.autocomplete = "off";
  valueInput.spellcheck = false;
  valueCell.append(valueInput);
  const actionCell = document.createElement("td");
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "kv-remove";
  remove.textContent = "×";
  remove.setAttribute("aria-label", "حذف قاعده");
  remove.addEventListener("click", () => tr.remove());
  actionCell.append(remove);
  tr.append(pathCell, opCell, valueCell, actionCell);
  return tr;
}

function restCollectRules() {
  return {
    status_min: Number(el("restStatusMin").value) || 200,
    status_max: Number(el("restStatusMax").value) || 299,
    fields: [...el("restRulesBody").querySelectorAll("tr")].map((row) => {
      const [pathInput, opSelect, valueInput] = row.querySelectorAll("input, select");
      return { path: pathInput.value.trim(), op: opSelect.value, value: valueInput.value };
    }).filter((rule) => rule.path),
  };
}

function restFillRules(rules) {
  el("restStatusMin").value = rules.status_min ?? 200;
  el("restStatusMax").value = rules.status_max ?? 299;
  el("restRulesBody").replaceChildren(...(rules.fields || []).map((rule) => restRuleRow(rule)));
}

async function restTestRules() {
  const data = state.rest.response;
  if (!data) {
    showMessage("ابتدا درخواست را اجرا کنید تا پاسخی برای پیش‌نمایش قواعد وجود داشته باشد.");
    return;
  }
  try {
    const result = await postJson("/api/rest/test-rules", {
      status: data.http_status, body: data.response, rules: restCollectRules(),
    });
    const preview = el("restRulesPreview");
    preview.hidden = false;
    preview.replaceChildren();
    const head = document.createElement("p");
    head.textContent = result.success ? "با این قواعد، آخرین پاسخ «موفق» ارزیابی می‌شود." : "با این قواعد، آخرین پاسخ «ناموفق» ارزیابی می‌شود.";
    head.style.fontWeight = "700";
    head.style.color = result.success ? "var(--ok)" : "var(--bad)";
    preview.append(head);
    for (const match of result.matches) {
      const row = document.createElement("div");
      row.className = "rest-match";
      const mark = document.createElement("span");
      mark.className = match.passed ? "ok" : "bad";
      mark.textContent = match.passed ? "✓" : "✗";
      const path = document.createElement("code");
      path.textContent = match.path;
      const actual = document.createElement("span");
      actual.textContent = `مقدار واقعی: «${match.actual}»`;
      row.append(mark, path, actual);
      preview.append(row);
    }
    if (!result.matches.length) {
      const note = document.createElement("p");
      note.textContent = "قاعده‌ای تعریف نشده؛ فقط بازه‌ی کد وضعیت ملاک است.";
      preview.append(note);
    }
  } catch (error) {
    showMessage(error.message);
  }
}

/* ----- the REST Excel batch: template, upload, start/stop, results ----- */

function restBatchQuery() {
  if (!state.rest.editing) {
    showMessage("ابتدا یک درخواست ذخیره‌شده را از فهرست باز کنید؛ ارسال دسته‌ای روی درخواست ذخیره‌شده انجام می‌شود.");
    return null;
  }
  return new URLSearchParams({
    endpoint: state.rest.editing.endpoint,
    operation: state.rest.editing.operation,
  }).toString();
}

function restBatchVisible() {
  // the batch and the guide work on a saved method: both cards appear once one is open in the editor
  el("restBatchCard").hidden = !state.rest.editing;
}

async function restDownloadTemplate() {
  const query = restBatchQuery();
  if (!query) return;
  window.location.href = `/api/rest/batch/template?${query}`;
}

async function restUploadBatch() {
  state.restOpenIndexes.clear();
  state.restResponseCache.clear();
  const query = restBatchQuery();
  if (!query) return;
  const file = el("restFileInput").files[0];
  if (!file) {
    showMessage("ابتدا یک فایل اکسل انتخاب کنید.");
    return;
  }
  try {
    const response = await fetch(`/api/rest/batch/upload?${query}`, {
      method: "POST",
      headers: { "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" },
      body: await file.arrayBuffer(),
    });
    const data = await readJson(response);
    renderRestBatchPreview(data);
  } catch (error) {
    showMessage(error.message);
  }
}

function renderRestBatchPreview(data) {
  showFileState("restDropzone", "restFileInput", "restFileName", data);
  const preview = el("restBatchPreview");
  preview.hidden = false;
  preview.textContent = `${data.total} ردیف خوانده شد: ${data.valid} معتبر، ${data.invalid} نامعتبر`
    + (data.truncated ? " (پیش‌نمایش فقط ردیف‌های اول)" : "");
  const wrap = el("restBatchTableWrap");
  wrap.hidden = !data.rows.length;
  el("restPreviewHead").replaceChildren(
    ...["ردیف", ...data.columns, "بررسی"].map((label) => {
      const th = document.createElement("th");
      th.textContent = label;
      return th;
    }),
  );
  el("restPreviewBody").replaceChildren(...data.rows.map((row) => {
    const tr = document.createElement("tr");
    const line = document.createElement("td");
    line.textContent = String(row.line);
    tr.append(line);
    for (const name of data.columns) {
      const td = document.createElement("td");
      td.textContent = row.values[name] ?? "";
      tr.append(td);
    }
    const note = document.createElement("td");
    note.textContent = row.ok ? "✓" : row.message;
    if (!row.ok) note.className = "hint";
    tr.append(note);
    return tr;
  }));
  el("restBatchStart").disabled = data.valid === 0;
}

async function restStartBatch() {
  const query = restBatchQuery();
  if (!query) return;
  try {
    await postJson("/api/rest/batch/start", { timeout: Number(el("restTimeout").value) || 30 });
  showTab("rest", "result");
    el("restBatchStart").disabled = true;
    el("restBatchStop").disabled = false;
    restPollStatus();
  } catch (error) {
    showMessage(error.message);
  }
}

let restBatchPollTimer = null;

function restPollStatus() {
  clearInterval(restBatchPollTimer);
  restBatchPollTimer = setInterval(async () => {
    try {
      const data = await readJson(await fetch("/api/rest/batch/status", { cache: "no-store" }));
      renderRestBatchStatus(data);
      if (data.status !== "running" && data.status !== "loaded") clearInterval(restBatchPollTimer);
    } catch (_error) {
      clearInterval(restBatchPollTimer);
    }
  }, 1000);
}

function renderRestBatchStatus(data) {
  state.lastRestStatus = data;
  updateRestTabs();
  el("restBatchStats").hidden = false;
  el("restStatTotal").textContent = String(data.total);
  el("restStatOk").textContent = String(data.succeeded);
  el("restStatFail").textContent = String(data.failed);
  el("restStatPending").textContent = String(data.not_sent);
  const row = el("restBatchProgressRow");
  row.hidden = data.status !== "running";
  if (data.status === "running") {
    const pct = data.total ? Math.round((data.done / data.total) * 100) : 0;
    el("restBatchProgress").value = data.done;
    el("restBatchProgress").max = data.total || 1;
    el("restBatchPct").textContent = `${pct}٪`;
  }
  el("restBatchStop").disabled = data.status !== "running";
  el("restBatchStart").disabled = data.status === "running";
  el("restBatchDownload").disabled = !data.can_download;
  const wrap = el("restBatchResultsWrap");
  wrap.hidden = !data.recent.length;
  if (data.recent.length) {
    const headLabels = ["ردیف", ...data.columns, "وضعیت", "کد", "پیام", "زمان ارسال", "زمان (ms)", "جزئیات"];
    el("restResultHead").replaceChildren(
      ...headLabels.map((label) => {
        const th = document.createElement("th");
        th.textContent = label;
        return th;
      }),
    );
    const rows = [];
    for (const item of data.recent) {
      const tr = document.createElement("tr");
      const line = document.createElement("td");
      line.textContent = String(item.line);
      tr.append(line);
      for (const name of data.columns) {
        const td = document.createElement("td");
        td.textContent = item.values ? (item.values[name] ?? "") : "";
        tr.append(td);
      }
      const status = document.createElement("td");
      status.textContent = item.outcome === "succeeded" ? "موفق" : item.outcome === "failed" ? "ناموفق" : "ارسال‌نشده";
      tr.append(status);
      const code = document.createElement("td");
      code.textContent = item.result_code || "";
      tr.append(code);
      const message = document.createElement("td");
      message.textContent = item.message || "";
      tr.append(message);
      const sent = document.createElement("td");
      sent.textContent = item.sent_at || "—";
      tr.append(sent);
      const time = document.createElement("td");
      time.textContent = String(item.duration_ms ?? "");
      tr.append(time);
      const details = document.createElement("td");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-outline btn-small";
      button.textContent = state.restOpenIndexes.has(item.index) ? "بستن جزئیات" : "نمایش جزئیات";
      button.addEventListener("click", () => toggleRestDetails(item.index));
      details.className = "response-cell";
      details.append(button, shareRowButton(item, true));
      tr.append(details);
      rows.push(tr);
      if (state.restOpenIndexes.has(item.index)) {
        const detailTr = document.createElement("tr");
        detailTr.className = "response-row";
        const td = document.createElement("td");
        td.colSpan = headLabels.length;
        td.className = "response-cell-wide";
        td.append(detailPanel(item, state.restResponseCache.get(item.index)));
        detailTr.append(td);
        rows.push(detailTr);
      }
    }
    el("restResultBody").replaceChildren(...rows);
  }
}

async function toggleRestDetails(index) {
  try {
    if (state.restOpenIndexes.has(index)) {
      state.restOpenIndexes.delete(index);
    } else {
      await fetchRowDetail("/api/rest/batch/response", state.restResponseCache, index);
      state.restOpenIndexes.add(index);
    }
    if (state.lastRestStatus) renderRestBatchStatus(state.lastRestStatus);
  } catch (error) {
    showMessage(error.message);
  }
}

async function restStopBatch() {
  try {
    await postJson("/api/rest/batch/stop", {});
  } catch (error) {
    showMessage(error.message);
  }
}

function restDownloadResults() {
  window.location.href = "/api/rest/batch/download";
}

/* ----- the first-run tour: five steps; the first picks SOAP or REST, the last says what this app does better than SoapUI and Postman ----- */

const TOUR_STEPS = [
  {
    title: "۱ — انتخاب نوع سرویس: SOAP یا REST",
    target: ".mode-tabs",
    body: "ابتدا نوع سرویس را انتخاب کنید. «سرویس‌های SOAP» برای سرویس‌های وب با WSDL است و «سرویس‌های REST» برای API‌های REST با OpenAPI یا مجموعه‌ی Postman. فرم‌ها و سرویس‌های ذخیره‌شده‌ی هر نوع جدا از هم نگه داشته می‌شوند.",
  },
  {
    title: "۲ — SOAP: شروع از آدرس سرویس",
    mode: "soap",
    tab: "connect",
    target: "#endpoint",
    body: "آدرس WSDL یا آدرس پایه‌ی سرویس را در این کادر وارد کنید. برنامه متدهای سرویس را می‌خواند و برای هر متد فرم ورودی می‌سازد.",
  },
  {
    title: "۳ — SOAP: انتخاب متد و وارد کردن ورودی‌ها",
    mode: "soap",
    tab: "params",
    target: "#methodCard",
    body: "یک متد را انتخاب کنید و مقادیر را در جدول وارد کنید. برای چند ردیف، فایل اکسل را بارگذاری کنید تا هر ردیف جداگانه فراخوانی شود.",
  },
  {
    title: "۴ — SOAP: نتیجه و خروجی",
    mode: "soap",
    tab: "result",
    target: "#soapTabs",
    body: "مراحل را به ترتیب دنبال کنید: اتصال، متد، ورودی و نتیجه. بعد از اجرا، نتیجه‌ی هر ردیف در همین بخش دیده می‌شود و با دکمه‌ی دانلود در فایل اکسل ذخیره می‌شود.",
  },
  {
    title: "۵ — REST: ساخت درخواست",
    mode: "rest",
    tab: "request",
    target: "#restEditorCard",
    body: "آدرس، فعل، پارامترها، هدرها و بدنه‌ی درخواست را بسازید یا از فایل OpenAPI یا مجموعه‌ی Postman وارد کنید. کلیک روی یک متد ذخیره‌شده، ویرایشگر آن را باز می‌کند.",
  },
  {
    title: "۶ — REST: ارسال و نتیجه",
    mode: "rest",
    tab: "request",
    target: "#restSendButton",
    body: "با «ارسال»، پاسخ، زمان پاسخ و نتیجه‌ی قواعد موفقیت نمایش داده می‌شوند. در بخش «تعیین موفقیت» مشخص کنید چه کد وضعیت یا چه مقداری در JSON یعنی موفقیت.",
  },
  {
    title: "۷ — پروفایل: ذخیره‌ی کارها و ادامه‌ی آن‌ها",
    mode: "rest",
    tab: "request",
    target: "#restProfileSelect",
    body: "با ساختن پروفایل، کارهایتان ذخیره می‌ماند و دفعه‌ی بعد از همان‌جا ادامه می‌دهید.",
    points: [
      "<b>ساخت:</b> از همین کادر «+ افزودن پروفایل جدید» را بزنید.",
      "<b>چه چیزی ذخیره می‌شود:</b> سرویس‌ها و فراخوانی‌ها، منتخب‌ها، زمان‌بندی‌ها، داشبورد و مقادیر فرم‌ها.",
      "<b>خودکار:</b> تغییرات بدون زدن دکمه ذخیره می‌شوند.",
      "<b>پشتیبان:</b> از منوی سه‌نقطه خروجی بگیرید و هر زمان دوباره بارگذاری کنید.",
      "<b>فقط روی رایانه‌ی شما:</b> همه‌ی اطلاعات روی همین سیستم می‌ماند، نه فضای ابری.",
    ],
  },
  {
    title: "۸ — چرا این برنامه؟",
    target: null,
    body: "مقایسه بر اساس امکاناتی است که در همین نسخه وجود دارد. نسخه‌های جدید SoapUI و Postman ممکن است تغییر کرده باشند.",
        points: [
      "<b>فارسی از ابتدا:</b> پیام‌های خطا و راهنما به فارسی سرراست‌اند. در SoapUI و Postman بیشتر متن‌ها و خطاها انگلیسی و فنی‌اند.",
      "<b>SOAP و REST در یک برنامه:</b> فرم هر متد از WSDL یا OpenAPI ساخته می‌شود. Postman برای SOAP پشتیبانی کامل ندارد و باید درخواست XML را دستی ساخت.",
      "<b>ارسال دسته‌ای با اکسل:</b> بدون نوشتن اسکریپت، هر ردیف فایل یک فراخوانی است و نتیجه‌ی همان ردیف در فایل خروجی ثبت می‌شود.",
      "<b>داده روی سیستم خودتان:</b> بدون حساب کاربری و بدون ارسال خودکار به ابر. رمزها در لاگ‌های خروجی ماسک می‌شوند.",
      "<b>تست دوره‌ای و گزارش بله:</b> تست زمان‌بندی‌شده و خلاصه‌ی نتیجه در بله، بدون ساختن پروژه‌ی تست پیچیده.",
      "<b>سبک و بدون نصب:</b> استفاده از این برنامه نیاز به نصب ندارد و با حجم بسیار کم امکان انتقال آن ساده است و با توجه به استفاده‌ی حداقلی از رم و پردازنده در مقایسه با سایر نرم‌افزارها کاملاً بهینه است.",
    ],
    credits: true,  // the same credits as the about dialog
  },
];

let tourIndex = 0;

function tourSeen() {
  try {
    return localStorage.getItem("apilab.tourDone") === "1";
  } catch (_error) {
    return true;
  }
}

function markTourSeen() {
  try {
    localStorage.setItem("apilab.tourDone", "1");
  } catch (_error) {
    // the tour may show again next time; nothing else depends on it
  }
}

function clearTourTarget() {
  document.querySelectorAll(".tour-target").forEach((node) => node.classList.remove("tour-target"));
}

function renderTour() {
  const step = TOUR_STEPS[tourIndex];
  clearTourTarget();
  // a step about SOAP or REST shows its own world: the tour moves to that tab, so the element it points at is visible
  if (step.mode && state.modeTab !== step.mode) showModeTab(step.mode);
  if (step.mode && step.tab) showTab(step.mode, step.tab);
  el("tourStep").textContent = `مرحله ${tourIndex + 1} از ${TOUR_STEPS.length}`;
  el("tourTitle").textContent = step.title;
  el("tourBody").textContent = step.body;
  // the credits of the last step are the same block as in the about dialog, copied so both show the same text
  const credits = el("aboutDialog").querySelector(".about-credits");
  const creditsCopy = step.credits && credits ? credits.cloneNode(true) : null;
  if (creditsCopy) creditsCopy.querySelectorAll(".about-extra").forEach((node) => node.remove());  // the version and the replay icon are for the About window only
  el("tourCredits").replaceChildren(...(creditsCopy ? [creditsCopy] : []));
  el("tourPoints").replaceChildren(...(step.points || []).map((html) => {
    const point = document.createElement("p");
    point.className = "tour-point";
    point.innerHTML = html;  // only the fixed texts above, never user input
    return point;
  }));
  el("tourDots").replaceChildren(...TOUR_STEPS.map((_, index) => {
    const dot = document.createElement("span");
    if (index === tourIndex) dot.className = "is-current";
    return dot;
  }));
  el("tourBack").disabled = tourIndex === 0;
  el("tourNext").textContent = tourIndex === TOUR_STEPS.length - 1 ? "پایان" : "بعدی";
  // the close cross is on the last step only, so the user can leave even when the card is taller than the window
  el("tourClose").hidden = tourIndex !== TOUR_STEPS.length - 1;
  const node = tourTargetNode();
  el("tour").classList.toggle("is-dim", !node);  // a step with an element dims the page around it instead
  if (node) {
    node.classList.add("tour-target");
    node.scrollIntoView({ block: "center" });
  }
  placeTourCard(node);
  el("tourNext").focus();
}

function tourTargetNode() {
  const step = TOUR_STEPS[tourIndex];
  return step && step.target ? document.querySelector(step.target) : null;
}

// the card sits beside the element it explains (below it, or above when there is no room), so it never covers that element
function placeTourCard(node) {
  const card = document.querySelector("#tour .tour-card");
  if (!node) {
    card.classList.remove("is-floating");
    card.removeAttribute("style");
    return;
  }
  card.classList.add("is-floating");
  // the width is set first, so the height is measured at the width the card will have
  const width = Math.min(480, window.innerWidth - 16);
  card.style.width = `${width}px`;
  const height = card.offsetHeight;
  const rect = node.getBoundingClientRect();
  const gap = 14;
  const edge = 8;
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const centredX = Math.min(Math.max(edge, rect.left + rect.width / 2 - width / 2), vw - width - edge);
  const centredY = Math.min(Math.max(edge, rect.top + rect.height / 2 - height / 2), vh - height - edge);
  let top;
  let left;
  if (rect.bottom + gap + height <= vh - edge) {            // below the element
    top = rect.bottom + gap;
    left = centredX;
  } else if (rect.top - gap - height >= edge) {              // above it
    top = rect.top - gap - height;
    left = centredX;
  } else if (rect.right + gap + width <= vw - edge) {        // to its right
    top = centredY;
    left = rect.right + gap;
  } else if (rect.left - gap - width >= edge) {              // to its left
    top = centredY;
    left = rect.left - gap - width;
  } else {                                                    // no side is free: the roomier vertical side, kept inside the window
    top = (vh - rect.bottom) >= rect.top ? vh - height - edge : edge;
    left = centredX;
  }
  card.style.top = `${Math.min(Math.max(edge, top), vh - height - edge)}px`;
  card.style.left = `${Math.min(Math.max(edge, left), vw - width - edge)}px`;
}

// while the tour is open the page does not scroll, so the card stays beside its element
let tourStartMode = "soap";

function startTour() {
  tourIndex = 0;
  tourStartMode = state.modeTab;  // the tour may move between the two worlds; the user's own tab comes back at the end
  el("tour").hidden = false;
  document.body.classList.add("tour-open");
  renderTour();
}

function closeTour() {
  el("tour").hidden = true;
  document.body.classList.remove("tour-open");
  clearTourTarget();
  if (state.modeTab !== tourStartMode) showModeTab(tourStartMode);
  markTourSeen();
}

window.addEventListener("load", () => {
  el("tourNext").addEventListener("click", () => {
    if (tourIndex >= TOUR_STEPS.length - 1) closeTour();
    else {
      tourIndex += 1;
      renderTour();
    }
  });
  el("tourBack").addEventListener("click", () => {
    if (tourIndex > 0) {
      tourIndex -= 1;
      renderTour();
    }
  });
  el("tourSkip").addEventListener("click", closeTour);
  el("tourClose").addEventListener("click", closeTour);
  el("tourReplay").addEventListener("click", () => {
    el("aboutDialog").close();
    startTour();
  });
  // the overlay takes the wheel and touch gestures, so nothing under it scrolls
  el("tour").addEventListener("wheel", (event) => event.preventDefault(), { passive: false });
  el("tour").addEventListener("touchmove", (event) => event.preventDefault(), { passive: false });
  document.addEventListener("keydown", (event) => {
    if (el("tour").hidden) return;
    if (event.key === "Escape") closeTour();
    if (["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End"].includes(event.key)) event.preventDefault();
  });
  window.addEventListener("resize", () => {
    if (!el("tour").hidden) placeTourCard(tourTargetNode());
  });
  if (!tourSeen()) startTour();
});

