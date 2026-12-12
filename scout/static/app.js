import {decorate, drawTerrain, icon} from "./graphics.js";
import {byId, button, display, el} from "./report.js";

const dialog = byId("dialog");
const body = byId("dialog-body");
const error = byId("form-error");
const storageKey = "scout.history";
let active;
let pending;
let busy = false;
let config = {mode: "demo", live_enabled: false};
let currency = "";
const profile = localStorage.getItem("scout.profile") || crypto.randomUUID();
localStorage.setItem("scout.profile", profile);

async function api(path, data, method = "POST") {
  const response = await fetch("/api/" + path, data === undefined ? {} : {
    method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(data),
  });
  const result = await response.json();
  if (response.ok) return result;
  if (typeof result.detail === "string") throw new Error(result.detail);
  throw new Error("Check the search values and try again.");
}
function openDialog(title) {
  byId("dialog-title").textContent = title;
  body.replaceChildren();
  error.hidden = true;
  if (!dialog.open) dialog.showModal();
}
function showError(reason) {
  const target = dialog.open ? error : byId("error");
  target.textContent = reason.message;
  target.hidden = false;
}
dialog.querySelector(".close").onclick = () => dialog.close();
dialog.oncancel = event => { if (busy) event.preventDefault(); };
dialog.onclick = event => {
  if (event.target !== dialog || busy) return;
  const rect = dialog.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) {
    dialog.close();
  }
};

function historyItems() {
  return JSON.parse(localStorage.getItem(storageKey) || "[]");
}
function render(result, request) {
  const {thread_id: thread, status, brief} = result;
  if (thread) {
    const previous = historyItems();
    const prior = previous.find(row => row.thread === thread);
    const market = brief?.market || request || prior || {};
    const item = {thread, status, mode: result.mode, role: market.role, location: market.location};
    localStorage.setItem(storageKey, JSON.stringify([item, ...previous.filter(row => row.thread !== thread)].slice(0, 20)));
    sessionStorage.setItem("scout.active", thread);
  } else sessionStorage.removeItem("scout.active");
  byId("error").hidden = true;
  if (status === "paused") {
    pending = result;
    continueSearch(result.pause);
    return;
  }
  if (status !== "complete") {
    openDialog("Search needs more detail");
    body.append(el("p", result.message || "The role or location is still unclear. Try a specific title and city."),
      button("Start a new search", newSearch, "primary"));
    return;
  }
  dialog.close();
  active = result;
  display(brief, result.snapshot);
  document.title = brief.market.role + " · " + brief.market.location + " | Scout";
  window.scrollTo(0, 0);
}

async function execute(action, request) {
  if (busy) return;
  busy = true;
  error.hidden = true;
  const controls = [...dialog.querySelectorAll("button:not(:disabled), input:not(:disabled), select, textarea")];
  const submit = body.querySelector("button[type=submit]");
  const original = submit ? [...submit.childNodes] : [];
  if (submit) submit.textContent = "Analysing postings…";
  controls.forEach(control => { control.disabled = true; });
  try {
    render(await action(), request);
  } catch (reason) {
    showError(reason);
  } finally {
    controls.forEach(control => { control.disabled = false; });
    if (submit) submit.replaceChildren(...original);
    busy = false;
  }
}
function newSearch() {
  openDialog("New market search");
  body.append(byId("new-search").content.cloneNode(true));
  decorate(body);
  const form = body.querySelector("form");
  const fields = form.elements;
  fields.mode.value = config.mode;
  fields.currency.value = currency;
  fields.remember.checked = Boolean(currency);
  const submit = form.querySelector("button[type=submit]");
  function syncMode() {
    const demo = fields.mode.value === "demo";
    byId("examples").hidden = !demo;
    submit.disabled = !demo && !config.live_enabled;
    byId("mode-note").textContent = demo ? "Explore two synthetic markets without API keys." :
      config.live_enabled ? `Use ${config.provider} with up to ${config.max_calls} Adzuna requests per search. Matching pages are cached for 6 hours.` :
      "Set the model and Adzuna credentials in .env and restart the server.";
  }
  form.querySelectorAll("[name=mode]").forEach(field => { field.onchange = syncMode; });
  syncMode();
  for (const preset of form.querySelectorAll("[data-role]")) {
    preset.onclick = () => {
      fields.role.value = preset.dataset.role;
      fields.location.value = preset.dataset.location;
      fields.role.focus();
    };
  }
  fields.role.focus();
  form.onsubmit = event => {
    event.preventDefault();
    const {mode, remember, ...request} = Object.fromEntries(new FormData(form));
    request.currency = request.currency.trim().toUpperCase();
    request.review_plan = fields.review_plan.checked;
    execute(async () => {
      const saved = remember ? request.currency : "";
      if (saved !== currency) {
        await api("preferences/" + profile, {currency: saved}, "PUT");
        currency = saved;
      }
      return api("runs", {mode, request});
    }, request);
  };
}
function continueSearch(pause) {
  const clarify = pause.kind === "clarify";
  openDialog(clarify ? "Clarify the market" : "Review the search plan");
  const form = el("form");
  body.append(el("p", clarify ? "The search is paused. Confirm the details below to continue." :
    "Searching " + pause.market.location + ". You can edit the titles and sampling limits.", "helper"), form);
  function field(title, name, value = "", min, max) {
    const label = el("label", title);
    const input = el("input");
    Object.assign(input, {name, value, required: true});
    if (min) Object.assign(input, {type: "number", min, max});
    else input.maxLength = name === "titles" ? 410 : name === "details" ? 500 : 100;
    label.append(input);
    form.append(label);
  }
  if (clarify) {
    for (const q of pause.questions) field(q.prompt, q.field);
  } else {
    field("Job titles, separated by commas", "titles", pause.plan.titles.join(", "));
    field("Lookback in days", "days", pause.plan.days, 7, 90);
    field("Maximum postings", "target", pause.plan.target, 5, 300);
    field("Minimum before broadening", "minimum", pause.plan.minimum, 5, 100);
  }
  const submit = el("button", clarify ? "Continue search" : "Approve and search", "primary");
  submit.type = "submit";
  form.append(submit);
  form.querySelector("input").focus();
  form.onsubmit = event => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(form));
    const data = {pause_id: pending.pause_id};
    if (clarify) data.answers = values;
    else {
      const plan = {
        titles: values.titles.split(",").map(title => title.trim()).filter(Boolean),
        days: Number(values.days), target: Number(values.target), minimum: Number(values.minimum),
      };
      if (plan.minimum > plan.target || plan.titles.length < 1 || plan.titles.length > 4) {
        showError(new Error("Use 1–4 titles and keep the minimum at or below the maximum."));
        return;
      }
      if (Object.keys(plan).some(key => JSON.stringify(plan[key]) !== JSON.stringify(pause.plan[key]))) data.plan = plan;
    }
    execute(() => api("runs/" + pending.thread_id + "/resume", data));
  };
}

function history() {
  openDialog("Search history");
  const rows = historyItems();
  if (!rows.length) body.append(el("p", "New searches will appear here on this browser.", "helper"));
  for (const item of rows) {
    const row = button("", () => execute(() => api("runs/" + item.thread)), "past");
    const info = el("div");
    info.append(el("strong", item.role || "Unspecified role"),
      el("small", (item.location || "Location needed") + " · " + (item.mode === "demo" ? "Demo" : "Live")));
    row.append(info, el("span", item.status === "paused" ? "Resume" : item.status), icon("arrow"));
    body.append(row);
  }
  body.append(el("p", "Saved Adzuna samples · No API requests", "helper"));
  for (const [id, title] of [["clear", "Data Analyst · Bangalore"], ["ambiguous", "Software Engineer · Austin"]]) {
    const row = button("", () => execute(() => api("example?case=" + id)), "past");
    row.append(el("strong", title), el("span", id === "clear" ? "Direct" : "Clarified"), icon("arrow"));
    body.append(row);
  }
}
function download(type) {
  const name = active.brief.market.role.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  const data = type === "json" ? JSON.stringify(active.brief, null, 2) : active.markdown;
  const url = URL.createObjectURL(new Blob([data], {type: type === "json" ? "application/json" : "text/markdown"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "scout-" + name + "." + type;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
decorate(document);
byId("new").onclick = newSearch;
byId("history").onclick = history;
byId("home").onclick = () => execute(() => api("example"));
byId("json").onclick = () => download("json");
byId("markdown").onclick = () => download("md");
byId("print").onclick = () => { byId("export").open = false; window.print(); };
document.addEventListener("click", event => {
  if (!event.target.closest("#export summary")) byId("export").open = false;
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape") byId("export").open = false;
});
const terrain = byId("terrain");
new ResizeObserver(() => drawTerrain(terrain)).observe(terrain);

async function initialize() {
  const thread = sessionStorage.getItem("scout.active");
  const [example, settings, preference] = await Promise.allSettled([
    api("example"), api("config"), api("preferences/" + profile),
  ]);
  if (settings.status === "fulfilled") config = settings.value;
  if (preference.status === "fulfilled") currency = preference.value.currency;
  if (example.status === "fulfilled") render(example.value);
  else showError(example.reason);
  if (thread) await execute(() => api("runs/" + thread));
}
initialize().catch(showError);
