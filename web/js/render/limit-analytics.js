import { duration } from "../format.js";
import { escapeHtml } from "./html.js";

const integer = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const compact = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("ru-RU", { signDisplay: "exceptZero", maximumFractionDigits: 1 });
const modes = { solo: "Один", shared: "Общий", mixed: "Смена режима", unknown: "Неизвестен" };

function tokens(value, formatter = integer) {
  return Number.isFinite(value) ? formatter.format(value) : "—";
}

export function localTime(ts, dateOnly = false) {
  if (!Number.isFinite(ts)) return "—";
  const date = new Date(ts * 1000);
  return dateOnly ? date.toLocaleDateString("ru-RU") : date.toLocaleString("ru-RU");
}

function stat(label, value, note) {
  return `<div><span>${label}</span><strong>${value}</strong><small>${escapeHtml(note)}</small></div>`;
}

export function summaryHtml(summary) {
  const change = Number.isFinite(summary.change_percent)
    ? `${percent.format(summary.change_percent)}%` : "—";
  return [
    stat("Среднее на 1%", tokens(summary.average), `Потрачено ${tokens(summary.points)} п. п.`),
    stat("Медиана на 1%", tokens(summary.median), "По отдельным интервалам"),
    stat("Динамика за 30 дней", change, summary.change_reason || "К предыдущим 30 дням"),
    stat("Учтено замеров", `${tokens(summary.eligible_count)} из ${tokens(summary.count)}`,
      `Из них в одиночку — ${tokens(summary.solo_count)}`),
  ].join("");
}

export function chartHtml(chart) {
  if (!chart.length) return "<p>Для графика пока нет подходящих замеров.</p>";
  const peak = Math.max(1, ...chart.map(point => point.average));
  return chart.map(({ reset_ts, average, count }) => {
    const date = localTime(reset_ts, true);
    const title = `Сброс ${localTime(reset_ts)} · ${tokens(average)} токенов на 1% · Замеров ${tokens(count)}`;
    const height = Number.isFinite(average) ? 106 * average / peak : 0;
    return `<div class="analytics-week" title="${title}" aria-label="${title}" role="img">
      <b>${tokens(average, compact)}</b>
      <span style="height:${height}px"></span>
      <time>${date}</time>
    </div>`;
  }).join("");
}

function modelDetails(models) {
  if (!models.length) return "<p>За этот интервал нет локальных вызовов Codex.</p>";
  return `<table aria-label="Токены по моделям и уровням рассуждения">
    <thead><tr><th>Модель</th><th>Усилие</th><th>Вызовы</th><th>Новый ввод</th>
      <th>Из кеша</th><th>Вывод</th><th>Из него рассуждения</th><th>Всего</th></tr></thead>
    <tbody>${models.map(m => `<tr>
      <td>${escapeHtml(m.model)}</td><td>${escapeHtml(m.reasoning_effort || "—")}</td>
      <td>${tokens(m.model_calls)}</td>
      ${[m.non_cached_input_tokens, m.cached_input_tokens, m.output_tokens, m.reasoning_output_tokens]
        .map(n => `<td>${m.model_calls == null ? "—" : tokens(n)}</td>`).join("")}
      <td>${tokens(m.total_tokens)}</td>
    </tr>`).join("")}</tbody>
  </table>`;
}

export function intervalsHtml(intervals, expanded = new Set()) {
  if (!intervals.length) return `<tr><td colspan="8">Нет замеров для выбранных фильтров.</td></tr>`;
  return intervals.map(row => {
    const names = new Set(row.models.map(m => m.model));
    const label = names.size > 1 ? "Несколько моделей" : row.models[0]?.model ?? "—";
    const id = `interval-${Number(row.start_ts)}-${Number(row.end_ts)}`;
    const open = expanded.has(id);
    const quality = escapeHtml(row.quality.join(" · "));
    return `<tr>
      <td>
        <button type="button" aria-expanded="${open}" aria-controls="${id}">${localTime(row.end_ts)}</button>
        ${row.eligible ? "" : `<small title="${quality}">Не входит в расчёт</small>`}
      </td>
      <td>${escapeHtml(label)}</td>
      <td>${escapeHtml(modes[row.mode] || "—")}</td>
      <td>${duration(row.end_ts - row.start_ts)}</td>
      <td>${tokens(row.before)}% → ${tokens(row.after)}%</td>
      <td>${tokens(row.total_tokens)}</td><td><b>${tokens(row.tokens_per_point)}</b></td>
      <td>${row.origin === "history" ? "Восстановлен" : "Новый"}</td>
    </tr>
    <tr id="${id}" class="analytics-detail" ${open ? "" : "hidden"}>
      <td colspan="8">
        <p>${localTime(row.start_ts)} — ${localTime(row.end_ts)} · ${tokens(row.points)} п. п.${quality ? " · " + quality : ""}</p>
        ${modelDetails(row.models)}
      </td>
    </tr>`;
  }).join("");
}
