import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { analyticsUrl, initLimitAnalytics, refreshLimitAnalytics } from "../web/js/limit-analytics.js";
import { chartHtml, intervalsHtml, summaryHtml } from "../web/js/render/limit-analytics.js";

test("filters and cursor preserve literal values and omit empty parameters", () => {
  const url = analyticsUrl({ days: "7", model: "test+ &", mode: "mixed", origin: "history" }, 80, 999999000);
  const params = new URL(url, "http://localhost").searchParams;
  assert.deepEqual(Object.fromEntries(params), {
    limit: "25", start_ts: "395199", cursor: "80", model: "test+ &", mode: "mixed", origin: "history",
  });
  assert.equal(analyticsUrl({}, null), "/api/codex-limit-analytics?limit=25");
});

test("empty, zero and excluded counts stay distinct, weekly bars use numeric scale", () => {
  const html = summaryHtml({ average: null, median: 0, count: 6, eligible_count: 2,
    change_percent: null, change_reason: "Мало <данных>", points: 2, solo_count: 1 });
  assert.match(html, /Среднее на 1%<\/span><strong>—/);
  assert.match(html, /Медиана на 1%<\/span><strong>0/);
  assert.match(html, /2 из 6/);
  assert.match(html, /Мало &lt;данных&gt;/);
  assert.match(chartHtml([]), /нет подходящих/);
  const bars = chartHtml([{ reset_ts: 100, average: 8, count: 1 }, { reset_ts: 200, average: 16, count: 2 }]);
  assert.match(bars, /height:53px/);
  assert.match(bars, /height:106px/);
});

test("multiple models share a single drop, identical models with different efforts do not", () => {
  const model = { model: "A", reasoning_effort: "low", model_calls: 2, cached_input_tokens: 111 };
  const row = { start_ts: 100, end_ts: 130, before: 84, after: 82, points: 2, origin: "history",
    mode: "unknown", eligible: false, quality: ["<script>"], total_tokens: 600, tokens_per_point: 300,
    models: [model, { ...model, model: "<img>", model_calls: null, cached_input_tokens: 333 }] };
  const html = intervalsHtml([row], new Set(["interval-100-130"]));
  assert.match(html, /Несколько моделей/);
  assert.match(html, /84% → 82%/);
  assert.match(html, /Не входит в расчёт/);
  assert.match(html, /aria-expanded="true"/);
  assert.match(html, /&lt;img&gt;/);
  assert.match(html, /<td>111<\/td>/);
  assert.doesNotMatch(html, /<img>|<script>|<td>333<\/td>/);
  row.models[1] = { ...model, reasoning_effort: "high" };
  assert.doesNotMatch(intervalsHtml([row]), /Несколько моделей/);
  assert.match(intervalsHtml([{ ...row, models: [] }]), /нет локальных вызовов/);
});

test("visible tab polling, pagination and confirmed mode changes through the controller", async t => {
  const page = readFileSync(new URL("../web/index.html", import.meta.url), "utf8");
  const elements = {};
  for (const [, id] of page.matchAll(/ id="([^"]+)"/g)) {
    elements[id] = {
      classList: { add() {}, remove() {} },
      setAttribute(key, value) { this[key] = value; },
      getAttribute(key) { return this[key]; },
      addEventListener(event, callback) { this[event] = callback; },
      contains() { return false; },
    };
  }
  const filters = { mode: "" };
  elements.analyticsFilters.elements = { model: { value: "", add() {} } };
  const report = { solo: { enabled: false }, coverage: { status: "Активен" }, models: [],
    chart: [], intervals: [], summary: {}, next_cursor: 150 };
  const calls = [];
  let tick;
  let fail = false;
  const overrides = {
    document: { getElementById: id => elements[id], addEventListener() {} },
    FormData: class { constructor() { return Object.entries(filters); } },
    setInterval(fn, ms) { tick = fn; assert.equal(ms, 30000); },
    async fetch(url, options) {
      calls.push(url);
      if (options.method === "POST") {
        assert.equal(url, "/api/codex-solo-mode");
        assert.equal(options.headers["Content-Type"], "application/json");
        if (fail) return { ok: false, status: 500 };
        report.solo = JSON.parse(options.body);
        return Response.json(report.solo);
      }
      return Response.json(report);
    },
  };
  for (const [key, value] of Object.entries(overrides)) {
    const original = Object.getOwnPropertyDescriptor(globalThis, key);
    t.after(() => original ? Object.defineProperty(globalThis, key, original) : delete globalThis[key]);
    Object.defineProperty(globalThis, key, { value, configurable: true });
  }
  const settle = () => new Promise(resolve => setImmediate(resolve));
  initLimitAnalytics();
  elements.codexLimitsTab.hidden = true;
  tick();
  assert.equal(calls.length, 0);
  elements.codexLimitsTab.hidden = false;
  await Promise.all([refreshLimitAnalytics(), refreshLimitAnalytics()]);
  assert.equal(calls.length, 1);
  assert.equal(elements.analyticsResults.hidden, false);
  assert.equal(elements.soloMode["aria-checked"], "false");
  elements.analyticsNext.click();
  await settle();
  assert.match(calls.at(-1), /cursor=150/);
  filters.mode = "solo";
  elements.analyticsFilters.change();
  await settle();
  assert.match(calls.at(-1), /mode=solo/);
  assert.doesNotMatch(calls.at(-1), /cursor/);
  await elements.soloMode.click();
  await settle();
  assert.equal(elements.soloMode["aria-checked"], "true");
  fail = true;
  await elements.soloMode.click();
  await settle();
  assert.equal(elements.soloMode["aria-checked"], "true");
  assert.match(elements.soloError.textContent, /Нет подтверждения/);
});
