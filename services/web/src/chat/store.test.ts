import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { ReplyEvent } from "../api/types";
import { fakeLocks, fakeServer, stream, tokens } from "../testing";
import { ChatStore } from "./store";

const ID = "c1";
const PATH = `/api/conversations/${ID}/messages`;
const STARTED: ReplyEvent = {
  type: "reply_started",
  user_message_id: "m1",
  message_id: "m2",
  attachments: [],
};
const FINISHED: ReplyEvent = { type: "run_finished", stop_reason: "end_turn" };
const text = (value: string): ReplyEvent => ({
  type: "text_delta",
  text: value,
});

let store: ChatStore;

beforeEach(() => {
  localStorage.setItem("ultima.refresh_token", "refresh-0");
  fakeLocks();
  store = new ChatStore();
  store.addEmpty(ID);
});

afterEach(() => store.dispose());

function serve(...replies: (() => Response)[]) {
  return fakeServer({
    "POST /api/auth/refresh": () => tokens("1"),
    [`POST ${PATH}`]: () => {
      const reply = replies.shift();
      if (!reply) throw new Error("Unexpected message");
      return reply();
    },
  });
}

function summary() {
  return store
    .get(ID)
    .messages.map(({ role, status, content }) => [role, status, content]);
}

test("reply is assembled from events", async () => {
  serve(() =>
    stream([
      STARTED,
      text("Смотрю."),
      { type: "tool_started", tool_call_id: "t", name: "clock", input: {} },
      {
        type: "tool_finished",
        tool_call_id: "t",
        output: "12",
        is_error: false,
      },
      text("Полдень"),
      FINISHED,
    ]),
  );

  expect(await store.send(ID, "Который час?", "qwen")).toBe(true);

  expect(summary()).toEqual([
    ["user", "completed", "Который час?"],
    ["assistant", "completed", "Смотрю.\n\nПолдень"],
  ]);
  expect(store.get(ID).messages[1]?.tool_calls).toEqual([
    {
      id: "t",
      name: "clock",
      input: {},
      output: "12",
      is_error: false,
      preview: null,
    },
  ]);
  expect(store.get(ID).streaming).toBe(false);
});

test("stopped reply keeps the received part", async () => {
  serve(() => stream([STARTED, text("Нача")], { open: true }));

  const sending = store.send(ID, "Привет", "qwen");
  await vi.waitFor(() => expect(summary()[1]?.[2]).toBe("Нача"));
  store.stop(ID);
  await sending;

  expect(summary()[1]).toEqual(["assistant", "cancelled", "Нача"]);
});

test("message sent right after stop waits until the server is free", async () => {
  vi.useFakeTimers();
  serve(
    () => new Response(null, { status: 409 }),
    () => stream([STARTED, text("Да"), FINISHED]),
  );

  const sending = store.send(ID, "Привет", "qwen");
  await vi.runAllTimersAsync();
  vi.useRealTimers();

  expect(await sending).toBe(true);
  expect(summary()[1]).toEqual(["assistant", "completed", "Да"]);
});

test("rejected message disappears and leaves an error", async () => {
  serve(() => new Response(null, { status: 422 }));

  expect(await store.send(ID, "Привет", "qwen")).toBe(false);

  expect(store.get(ID).messages).toEqual([]);
  expect(store.get(ID).error).toBe("rejected");
});

test("stream without a final event is shown as failed", async () => {
  serve(() => stream([STARTED, text("Нача")]));

  await store.send(ID, "Привет", "qwen");

  expect(summary()[1]).toEqual(["assistant", "failed", "Нача"]);
});

test("deleted conversation does not come back while its reply is stopping", async () => {
  serve(() => stream([STARTED, text("Нача")], { open: true }));

  const sending = store.send(ID, "Привет", "qwen");
  await vi.waitFor(() => expect(summary()[1]?.[2]).toBe("Нача"));
  store.remove(ID);
  await sending;

  expect(store.get(ID).messages).toEqual([]);
});

test("reply remembers its model and the reason of a failure", async () => {
  const requests = serve(() =>
    stream([
      STARTED,
      { type: "run_failed", code: "model_access", message: "Key is revoked" },
    ]),
  );

  await store.send(ID, "Привет", "claude");

  const sent = requests.find(({ url }) => url.endsWith("/messages"));
  expect(await sent?.json()).toEqual({
    content: "Привет",
    model: "claude",
    attachments: [],
  });
  expect(store.get(ID).messages[1]).toMatchObject({
    status: "failed",
    model: "claude",
    failure: "model_access",
  });
});
