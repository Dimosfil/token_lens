import { getJson } from "./api.js";
import { initLimitAnalytics, refreshLimitAnalytics } from "./limit-analytics.js";
import { renderUsageLimits } from "./render/limits.js";

let period = "today";
let pendingRefresh = null;
let currentSnapshot = null;

function showPeriod() {
  document.querySelectorAll("#codexLimitHistory [data-limit-period-panel]").forEach(panel => {
    panel.hidden = panel.dataset.limitPeriodPanel !== period;
  });
  document.querySelectorAll("#codexLimitPeriods [data-limit-period]").forEach(button => {
    const active = button.dataset.limitPeriod === period;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}

export function initCodexLimitHistory() {
  initLimitAnalytics();
  document.getElementById("codexLimitPeriods").addEventListener("click", event => {
    const button = event.target.closest("[data-limit-period]");
    if (!button) return;
    period = button.dataset.limitPeriod;
    showPeriod();
  });
}

async function refreshHistory() {
  const response = await fetch(window.location.pathname, {
    cache: "no-store",
    signal: AbortSignal.timeout(10000),
  });
  if (!response.ok) throw new Error("Could not reload the dashboard");

  const page = new DOMParser().parseFromString(await response.text(), "text/html");
  const next = page.getElementById("codexLimitHistory");
  if (!next?.querySelector("[data-limit-period-panel]")) throw new Error("History is unavailable");

  document.getElementById("codexLimitHistory").replaceChildren(...next.childNodes);
  showPeriod();
}

async function refreshCurrent() {
  const target = document.getElementById("codexLimitsCurrent");
  let snapshot;
  try {
    snapshot = await getJson("/api/usage-limits");
  } catch {
    snapshot = { ok: false, error: "Текущие лимиты недоступны." };
  }
  if (snapshot.ok) currentSnapshot = snapshot;
  else if (currentSnapshot) snapshot = { ...currentSnapshot, stale: true };
  renderUsageLimits(snapshot, "codex", {}, target);
}

export function refreshCodexLimits() {
  if (pendingRefresh) return pendingRefresh;
  const message = document.getElementById("codexLimitHistoryStatus");
  message.textContent = "Обновление истории…";
  message.classList.remove("limit-widget-error");
  pendingRefresh = Promise.allSettled([refreshHistory(), refreshCurrent(), refreshLimitAnalytics()])
    .then(([history]) => {
      const failed = history.status === "rejected";
      message.textContent = failed ? "Не удалось обновить историю лимитов." : "";
      message.classList.toggle("limit-widget-error", failed);
    })
    .finally(() => { pendingRefresh = null; });
  return pendingRefresh;
}
