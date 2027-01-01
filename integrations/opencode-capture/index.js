import { randomUUID } from "node:crypto";
import { mkdir, rename, unlink, writeFile } from "node:fs/promises";
import { isAbsolute, join } from "node:path";

const eventId = /^evt_[A-Za-z0-9_-]{1,120}$/;
const stepStart = "session.step.started";
const stepEnd = "session.step.ended";
const stepFail = "session.step.failed";
const executionEnds = [
  "session.execution.succeeded",
  "session.execution.interrupted",
  "session.execution.failed",
  "session.deleted",
];

function readBody(message) {
  try {
    return message.clone().text().then((text) => text || null, () => null);
  } catch {
    return Promise.resolve(null);
  }
}

function isResponseCreate(frame) {
  try {
    return JSON.parse(frame)?.type === "response.create";
  } catch {
    return false;
  }
}

async function writeCapture(directory, event, attempts) {
  const finishedAt = new Date(event.created).toISOString();
  const folder = join(directory, finishedAt.slice(0, 7));
  const target = join(folder, `${event.id}.jsonl`);
  const temporary = join(folder, `${event.id}.${randomUUID()}.tmp`);
  const exchanges = await Promise.all(attempts.map(async (attempt) => ({
    transport: attempt.transport,
    request: await attempt.request,
    response: await attempt.response,
    status: attempt.status,
  })));
  const [first] = exchanges;
  const singleHttp = exchanges.length === 1 && first.transport === "http";
  const record = {
    version: 1,
    event_id: event.id,
    session_id: event.data.sessionID,
    assistant_message_id: event.data.assistantMessageID,
    finished_at: finishedAt,
    request: singleHttp ? first.request : exchanges.map(({ transport, request }) => ({ transport, request })),
    response: singleHttp ? first.response : exchanges.map(({ transport, status, response }) => ({
      transport, status, response,
    })),
  };
  await mkdir(folder, { recursive: true, mode: 0o700 });
  try {
    await writeFile(temporary, JSON.stringify(record) + "\n", { encoding: "utf8", mode: 0o600, flag: "wx" });
    await rename(temporary, target);
  } catch (error) {
    await unlink(temporary).catch(() => {});
    throw error;
  }
}

export default {
  id: "token-lens.opencode-capture",
  async setup(ctx) {
    const directory = ctx.options?.directory;
    if (typeof directory !== "string" || !isAbsolute(directory)) {
      throw new Error("Token Lens capture requires an absolute directory option");
    }

    const pending = new Map();
    const steps = new Map();
    const requests = new WeakMap();
    const socketAttempts = new Map();
    const stop = new AbortController();
    const writes = new Set();
    const report = () => console.warn("Token Lens OpenCode capture could not save an exchange");

    function addAttempt(sessionID, attempt) {
      const attempts = pending.get(sessionID) ?? [];
      pending.set(sessionID, attempts);
      attempts.push(attempt);
    }

    function takeAttempts(sessionID, startedAt, finishedAt, failed) {
      const attempts = pending.get(sessionID) ?? [];
      // Request hooks can run before the queued Step.Started event is delivered.
      // A transport already completed in this step anchors any preceding retries.
      const last = attempts.findLastIndex((attempt) =>
        attempt.startedAt >= startedAt && (attempt.observedAt ?? (failed ? attempt.startedAt : Infinity)) <= finishedAt,
      );
      if (last < 0) return [];
      const older = attempts.splice(0, last + 1);
      if (!attempts.length) pending.delete(sessionID);
      if (older.includes(socketAttempts.get(sessionID))) socketAttempts.delete(sessionID);
      return older.filter((attempt) => attempt.startedAt >= startedAt);
    }

    function receiveEvent(event) {
      const { sessionID, assistantMessageID } = event.data;
      if (event.type === stepStart) {
        const previous = steps.get(sessionID);
        const startedAt = previous?.assistantMessageID === assistantMessageID
          ? Math.min(previous.startedAt, event.data.started)
          : event.data.started;
        steps.set(sessionID, { assistantMessageID, startedAt });
        return;
      }
      if (executionEnds.includes(event.type)) {
        const remaining = (pending.get(sessionID) ?? []).filter((attempt) => attempt.startedAt > event.created);
        if (remaining.length) pending.set(sessionID, remaining);
        else pending.delete(sessionID);
        if (!remaining.includes(socketAttempts.get(sessionID))) socketAttempts.delete(sessionID);
        if (steps.get(sessionID)?.startedAt <= event.created) steps.delete(sessionID);
        return;
      }

      const step = steps.get(sessionID);
      if (!step || step.assistantMessageID !== assistantMessageID || !eventId.test(event.id)) return;
      steps.delete(sessionID);
      const attempts = takeAttempts(sessionID, step.startedAt, event.created, event.type === stepFail);
      if (!attempts.length) return;
      const work = writeCapture(directory, event, attempts).catch(report);
      writes.add(work);
      void work.finally(() => writes.delete(work));
    }

    const types = [stepStart, stepEnd, stepFail, ...executionEnds];
    const watch = (async () => {
      for await (const event of ctx.event.subscribe({ types, signal: stop.signal })) receiveEvent(event);
    })().catch(() => {
      if (!stop.signal.aborted) report();
    });

    await ctx.session.hook("http.request", (event) => {
      if (event.kind !== "primary") return;
      const attempt = { transport: "http", startedAt: Date.now(), request: readBody(event.request), response: null };
      requests.set(event.request, attempt);
      addAttempt(event.sessionID, attempt);
    });

    await ctx.session.hook("http.response", (event) => {
      if (event.kind !== "primary") return;
      // The response hook receives the final request, including replacements by other hooks.
      let attempt = requests.get(event.request);
      if (!attempt) {
        attempt = pending.get(event.sessionID)?.findLast((item) => item.transport === "http" && !item.observedAt);
        if (!attempt) return;
        attempt.request = readBody(event.request);
      }
      attempt.observedAt = Date.now();
      attempt.status = event.response.status;
      attempt.response = readBody(event.response);
    });

    await ctx.session.hook("experimental.ws.send", (event) => {
      if (event.kind !== "primary") return;
      if (isResponseCreate(event.frame)) {
        const attempt = { transport: "websocket", startedAt: Date.now(), request: [], response: [] };
        socketAttempts.set(event.sessionID, attempt);
        addAttempt(event.sessionID, attempt);
      }
      socketAttempts.get(event.sessionID)?.request.push(event.frame);
    });

    await ctx.session.hook("experimental.ws.receive", (event) => {
      if (event.kind !== "primary") return;
      const attempt = socketAttempts.get(event.sessionID);
      if (attempt) {
        attempt.observedAt = Date.now();
        attempt.response.push(event.frame);
      }
    });

    return async () => {
      stop.abort();
      await watch;
      await Promise.allSettled(writes);
    };
  },
};
