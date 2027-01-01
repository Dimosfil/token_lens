import { getJson } from "./api.js";
import { chartHtml, intervalsHtml, localTime, summaryHtml } from "./render/limit-analytics.js";

const el = id => document.getElementById(id);
const refreshMs = 30_000;
const pages = [null];
const expanded = new Set();
let next = null;
let loading = false;
let saving = false;
let revision = 0;
let lastRows = "";
let lastModels = "";

export function analyticsUrl({ days, model, mode, origin }, cursor, now = Date.now()) {
  const params = new URLSearchParams({ limit: 25 });
  if (days) params.set("start_ts", Math.floor(now / 1000) - Number(days) * 86400);
  if (cursor != null) params.set("cursor", cursor);
  for (const [key, value] of Object.entries({ model, mode, origin })) {
    if (value) params.set(key, value);
  }
  return `/api/codex-limit-analytics?${params}`;
}

function displaySolo({ enabled, changed_at }) {
  const button = el("soloMode");
  button.setAttribute("aria-checked", String(enabled));
  button.disabled = false;
  const since = changed_at ? ` с ${localTime(changed_at)}` : "";
  el("soloState").textContent = (enabled ? "Включено" : "Выключено") + since;
}

async function toggleSolo() {
  const button = el("soloMode");
  const enabled = button.getAttribute("aria-checked") !== "true";
  saving = true;
  revision++;
  button.disabled = true;
  el("soloError").textContent = "";
  try {
    displaySolo(await getJson("/api/codex-solo-mode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    }));
  } catch {
    el("soloError").textContent = "Нет подтверждения смены режима. Проверьте соединение и текущее состояние.";
  } finally {
    button.disabled = false;
    saving = false;
    refreshLimitAnalytics();
  }
}

function updateModels(models) {
  const signature = JSON.stringify(models);
  if (lastModels === signature) return;
  const select = el("analyticsFilters").elements.model;
  const selected = select.value;
  select.length = 2;
  for (const model of models) select.add(new Option(model, model));
  if (selected && ![...select.options].some(option => option.value === selected)) {
    select.add(new Option(selected, selected));
  }
  select.value = selected;
  lastModels = signature;
}

function display({ solo, coverage, summary, chart, intervals, models, next_cursor }) {
  displaySolo(solo);
  const scope = coverage.start_ts != null
    ? ` · История с ${localTime(coverage.start_ts, true)} по ${localTime(coverage.end_ts)}` : "";
  el("analyticsCoverage").textContent = `${coverage.status}${scope} · Восстановлено ${coverage.history_count} · С пропусками ${coverage.gaps}`;
  updateModels(models);
  el("analyticsSummary").innerHTML = summaryHtml(summary);
  const graph = el("analyticsChart");
  const followLatest = graph.scrollWidth - graph.clientWidth - graph.scrollLeft < 2;
  graph.innerHTML = chartHtml(chart);
  const signature = JSON.stringify(intervals);
  if (signature !== lastRows) {
    const rows = el("analyticsIntervals");
    const focus = rows.contains(document.activeElement) && document.activeElement.getAttribute("aria-controls");
    rows.innerHTML = intervalsHtml(intervals, expanded);
    if (focus) rows.querySelector(`[aria-controls="${focus}"]`)?.focus({ preventScroll: true });
    lastRows = signature;
  }
  next = next_cursor;
  el("analyticsPage").textContent = `Страница ${pages.length}`;
  el("analyticsResults").hidden = false;
  if (followLatest) graph.scrollLeft = graph.scrollWidth;
}

function setBusy(value) {
  loading = value;
  el("analyticsResults").setAttribute("aria-busy", String(value));
  el("analyticsPrev").disabled = loading || pages.length === 1;
  el("analyticsNext").disabled = loading || next == null;
}

export async function refreshLimitAnalytics() {
  if (saving || loading) return;
  const requested = revision;
  const filters = Object.fromEntries(new FormData(el("analyticsFilters")));
  const status = el("analyticsStatus");
  setBusy(true);
  try {
    const data = await getJson(analyticsUrl(filters, pages.at(-1)));
    if (requested !== revision) return;
    display(data);
    status.classList.remove("analytics-error");
    status.textContent = "";
  } catch {
    if (requested !== revision) return;
    status.classList.add("analytics-error");
    status.textContent = "Не удалось обновить статистику. Данные могут быть устаревшими.";
  } finally {
    setBusy(false);
    if (requested !== revision) refreshLimitAnalytics();
  }
}

function changeSelection() {
  revision++;
  expanded.clear();
  lastRows = "";
  el("analyticsResults").hidden = true;
  el("analyticsStatus").textContent = "Загрузка статистики…";
  el("analyticsStatus").classList.remove("analytics-error");
  refreshLimitAnalytics();
}

export function initLimitAnalytics() {
  el("soloMode").addEventListener("click", toggleSolo);
  el("analyticsFilters").addEventListener("change", () => {
    pages.length = 1;
    changeSelection();
  });
  el("analyticsPrev").addEventListener("click", () => {
    pages.pop();
    changeSelection();
  });
  el("analyticsNext").addEventListener("click", () => {
    pages.push(next);
    changeSelection();
  });
  el("analyticsIntervals").addEventListener("click", event => {
    const button = event.target.closest("button[aria-controls]");
    if (!button) return;
    const id = button.getAttribute("aria-controls");
    const open = !expanded.has(id);
    if (open) expanded.add(id);
    else expanded.delete(id);
    button.setAttribute("aria-expanded", String(open));
    el(id).hidden = !open;
  });
  function refreshVisible() {
    if (!document.hidden && !el("codexLimitsTab").hidden) refreshLimitAnalytics();
  }
  document.addEventListener("visibilitychange", refreshVisible);
  setInterval(refreshVisible, refreshMs);
}
