function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[char]));
}

function dateLabel(value) {
  const date = new Date(value || "");
  return Number.isNaN(date.getTime()) ? "-" : date.toLocaleString("ru-RU");
}

function healthLabel(value) {
  return ({ healthy: "Стабильно", warning: "Есть предупреждения", critical: "Нужна проверка" })[value] || "Нет данных";
}

function severityLabel(value) {
  return ({ critical: "Критично", error: "Ошибка", warning: "Предупреждение", info: "Информация" })[value] || value || "-";
}

export function renderDiagnostics(payload) {
  const root = document.getElementById("diagnosticsContent");
  if (!root) return;
  if (!payload?.ok) {
    root.innerHTML = `<div class="diagnostics-empty">Диагностика недоступна: ${escapeHtml(payload?.error || "неизвестная ошибка")}</div>`;
    return;
  }
  const totals = payload.totals || {};
  const sourceRows = Array.isArray(payload.by_source) ? payload.by_source : [];
  const recent = Array.isArray(payload.recent) ? payload.recent : [];
  const health = payload.health || "unknown";
  root.innerHTML = `
    <div class="diagnostics-overview">
      <div class="diagnostics-health diagnostics-health-${escapeHtml(health)}">
        <span class="diagnostics-health-dot" aria-hidden="true"></span>
        <div><strong>${escapeHtml(healthLabel(health))}</strong><span>окно ${escapeHtml(payload.window_days || 7)} дней</span></div>
      </div>
      <div class="diagnostics-stat"><strong>${escapeHtml(totals.incidents || 0)}</strong><span>инцидентов</span></div>
      <div class="diagnostics-stat"><strong>${escapeHtml(totals.occurrences || 0)}</strong><span>повторений</span></div>
      <div class="diagnostics-stat"><strong>${escapeHtml(totals.errors || 0)}</strong><span>ошибок</span></div>
      <div class="diagnostics-stat"><strong>${escapeHtml(totals.warnings || 0)}</strong><span>предупреждений</span></div>
    </div>
    <div class="diagnostics-grid">
      <section class="panel">
        <div class="panel-head"><h2>Источники сбоев</h2><span class="diagnostics-meta">Обновлено ${escapeHtml(dateLabel(payload.generated_at))}</span></div>
        ${sourceRows.length ? `<div class="diagnostics-source-list">${sourceRows.map(row => `
          <div class="diagnostics-source-row">
            <div><strong>${escapeHtml(row.source)}</strong><span>${escapeHtml(row.severity)}</span></div>
            <b>${escapeHtml(row.occurrences || 0)}</b>
          </div>`).join("")}</div>` : `<div class="diagnostics-empty">За выбранный период сбоев не зафиксировано.</div>`}
      </section>
      <section class="panel">
        <div class="panel-head"><h2>Последние события</h2><span class="diagnostics-meta">Без содержимого запросов</span></div>
        ${recent.length ? `<div class="diagnostics-events">${recent.map(row => `
          <article class="diagnostics-event diagnostics-event-${escapeHtml(row.severity)}">
            <div class="diagnostics-event-head"><span class="diagnostics-badge">${escapeHtml(row.resolved ? "Закрыто" : severityLabel(row.severity))}</span><time>${escapeHtml(dateLabel(row.last_seen))}</time></div>
            <strong>${escapeHtml(row.source)} · ${escapeHtml(row.operation)}</strong>
            <p>${escapeHtml(row.message)}</p>
            <small>Повторений: ${escapeHtml(row.occurrence_count || 1)} · ${escapeHtml(row.code || "без кода")}</small>
            <div class="diagnostics-action">${escapeHtml(row.resolved ? `Устранено ${dateLabel(row.resolved_at)}` : (row.action || "Повторите операцию и проверьте подробности события."))}</div>
          </article>`).join("")}</div>` : `<div class="diagnostics-empty">История событий пока пуста.</div>`}
      </section>
    </div>
  `;
}
