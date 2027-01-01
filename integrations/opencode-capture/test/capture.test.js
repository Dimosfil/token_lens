import { expect, spyOn, test } from "bun:test";
import { mkdtemp, readFile, readdir, rmdir, unlink } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import plugin from "../index.js";

const sessionID = "ses_fixture";
const start = Date.UTC(2026, 11, 9);

async function fixture(run) {
  const directory = await mkdtemp(join(tmpdir(), "token-lens-capture-test-"));
  const hooks = new Map();
  let queue;
  const cleanup = await plugin.setup({
    options: { directory },
    session: { hook: async (name, handler) => hooks.set(name, handler) },
    event: {
      subscribe: ({ signal }) => new ReadableStream({
        start(controller) {
          queue = controller;
          signal.addEventListener("abort", () => controller.close(), { once: true });
        },
      }),
    },
  });
  let now = start;
  const clock = spyOn(Date, "now").mockImplementation(() => now);
  try {
    await run({
      at: (offset) => { now = start + offset; },
      hook: (name, event) => hooks.get(name)({ sessionID, kind: "primary", ...event }),
      event: (type, id, assistantMessageID, offset, started) => queue.enqueue({
        type: `session.step.${type}`,
        id: `evt_${id}`,
        created: start + offset,
        data: { sessionID, assistantMessageID, started: start + started },
      }),
    });
    await cleanup();
    const folder = join(directory, "2026-12");
    const files = await readdir(folder);
    return Object.fromEntries(await Promise.all(files.map(async (file) =>
      [file, JSON.parse(await readFile(join(folder, file), "utf8"))],
    )));
  } finally {
    clock.mockRestore();
    await cleanup();
    for (const month of await readdir(directory)) {
      const monthPath = join(directory, month);
      for (const file of await readdir(monthPath)) await unlink(join(monthPath, file));
      await rmdir(monthPath);
    }
    await rmdir(directory);
  }
}

function providerRequest(body) {
  return new Request("https://provider.test/v1/chat/completions", {
    method: "POST",
    headers: { authorization: "Bearer mock-secret" },
    body,
  });
}

test("keeps complete HTTP bodies with their call when step events arrive after transport", async () => {
  const largeBody = JSON.stringify({ messages: [{ content: "я" + "A".repeat(2_050_000) }] });
  const response = new Response(new ReadableStream({
    start(controller) {
      const encode = new TextEncoder();
      controller.enqueue(encode.encode('data: {"text":"Привет"}\n\n'));
      controller.enqueue(encode.encode("data: [DONE]\n\n"));
      controller.close();
    },
  }));
  const records = await fixture(async ({ at, hook, event }) => {
    const first = providerRequest(largeBody);
    at(1);
    hook("http.request", { request: first });
    at(2);
    hook("http.response", { request: first, response });
    const second = providerRequest('{"messages":[{"content":"second"}]}');
    at(7);
    hook("http.request", { request: second });
    at(8);
    hook("http.response", { request: second, response: new Response('{"ok":true}') });
    event("started", "start1", "msg_first", 2, 0);
    event("ended", "first", "msg_first", 5);
    event("started", "start2", "msg_second", 8, 6);
    event("ended", "second", "msg_second", 10);
    expect(await first.text()).toBe(largeBody);
    expect(await response.text()).toBe('data: {"text":"Привет"}\n\ndata: [DONE]\n\n');
  });
  expect(records["evt_first.jsonl"]).toMatchObject({
    assistant_message_id: "msg_first",
    request: largeBody,
    response: 'data: {"text":"Привет"}\n\ndata: [DONE]\n\n',
  });
  expect(records["evt_second.jsonl"].request).toBe('{"messages":[{"content":"second"}]}');
  expect(JSON.stringify(records)).not.toContain("mock-secret");
});

test("keeps HTTP retries and WebSocket frames for the matching steps", async () => {
  const wsRequest = '{"type":"response.create","input":"ws"}';
  const wsResponse = '{"type":"response.completed","response":{"id":"fixture"}}';
  const records = await fixture(async ({ at, hook, event }) => {
    at(1);
    hook("http.request", { request: providerRequest("first attempt") });
    at(2);
    const retry = providerRequest("second attempt");
    hook("http.request", { request: retry });
    at(3);
    hook("http.response", { request: providerRequest("second attempt as sent"), response: new Response("success") });
    event("started", "start1", "msg_http", 3, 0);
    event("ended", "retried", "msg_http", 4);
    at(6);
    hook("experimental.ws.send", { frame: wsRequest });
    hook("experimental.ws.send", { kind: "title", frame: '{"type":"response.create","input":"ignored"}' });
    at(7);
    hook("experimental.ws.receive", { frame: wsResponse });
    event("started", "start2", "msg_ws", 7, 5);
    event("ended", "socket", "msg_ws", 8);
  });
  expect(records["evt_retried.jsonl"].request.map(({ request }) => request)).toEqual([
    "first attempt", "second attempt as sent",
  ]);
  expect(records["evt_retried.jsonl"].response.map(({ response }) => response)).toEqual([null, "success"]);
  expect(records["evt_socket.jsonl"].request).toEqual([{ transport: "websocket", request: [wsRequest] }]);
  expect(records["evt_socket.jsonl"].response).toEqual([{ transport: "websocket", response: [wsResponse] }]);
});
