import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, test } from "vitest";
import { App } from "./App";
import type { Agent } from "./api/agents";
import { setLanguage } from "./i18n/language";
import {
  fakeCanvas,
  fakeDialogs,
  fakeServer,
  modelCatalog,
  stream,
  tokens,
} from "./testing";

const LAWYER: Agent = {
  id: "a1",
  name: "Юрист",
  color: "mint",
  instructions: "Указывай пункт",
  model: "claude",
  search_documents: true,
};

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem("ultima.refresh_token", "refresh-0");
  setLanguage("ru");
  fakeDialogs();
  fakeCanvas();
  Object.defineProperty(navigator, "locks", {
    configurable: true,
    value: { request: (_: string, task: () => unknown) => task() },
  });
});

afterEach(cleanup);

/** Сервер, который помнит агентов и диалог. */
function serve({ agents = [] as Agent[], agentsFailure = false } = {}) {
  let saved = agents;
  const conversation = {
    id: "c1",
    title: "Привет",
    agent_id: "a1",
    created_at: "2026-12-31T00:00:00Z",
  };
  return fakeServer({
    "POST /api/auth/refresh": () => tokens("1"),
    "GET /api/users/me": () => Response.json({ id: "u1", email: "a@b.c" }),
    "GET /api/models": () => Response.json(modelCatalog("1234")),
    "GET /api/conversations": () => Response.json([conversation]),
    "GET /api/agents": () =>
      agentsFailure
        ? new Response(null, { status: 503 })
        : Response.json(saved),
    "POST /api/agents": async (request) => {
      const agent = { ...(await request.json()), id: "a1" };
      saved = [...saved, agent];
      return Response.json(agent, { status: 201 });
    },
    "PUT /api/agents/a1": async (request) => {
      saved = [{ ...(await request.json()), id: "a1" }];
      return Response.json(saved[0]);
    },
    "DELETE /api/agents/a1": () => {
      saved = [];
      return new Response(null, { status: 204 });
    },
    "POST /api/conversations": () =>
      Response.json(conversation, { status: 201 }),
    "GET /api/conversations/c1/messages": () => Response.json([]),
    "POST /api/conversations/c1/messages": () =>
      stream([
        {
          type: "reply_started",
          user_message_id: "m1",
          message_id: "m2",
          attachments: [],
        },
        { type: "text_delta", text: "Пункт 3" },
        { type: "run_finished", stop_reason: "end_turn" },
      ]),
  });
}

function open(path: string) {
  render(
    <StrictMode>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </StrictMode>,
  );
}

async function sent(requests: Request[], method: string, path: string) {
  const found = requests.find(
    (item) => item.method === method && new URL(item.url).pathname === path,
  );
  return found?.json();
}

test("agent introduces itself as soon as it gets a name", async () => {
  serve();
  const user = userEvent.setup();
  open("/");
  await user.click(await screen.findByRole("link", { name: "Агенты" }));
  await user.click(await screen.findByRole("link", { name: "Создать агента" }));
  expect(screen.getByRole("heading", { name: "Кого создадим?" })).toBeDefined();

  await user.type(screen.getByLabelText("Имя агента"), "Юрист");

  expect(
    screen.getByRole("heading", { name: "Привет, я Юрист" }),
  ).toBeDefined();
});

test("agent without a name cannot be created", async () => {
  serve();
  const user = userEvent.setup();
  open("/agents/new");
  const create = await screen.findByRole("button", { name: "Создать" });

  await user.type(screen.getByLabelText("Имя агента"), "  ");

  expect(create).toHaveProperty("disabled", true);
});

test("created agent is saved and ready to talk", async () => {
  const requests = serve();
  const user = userEvent.setup();
  open("/agents/new");

  await user.type(await screen.findByLabelText("Имя агента"), " Юрист ");
  await user.click(screen.getByRole("radio", { name: "Мятный" }));
  await user.type(screen.getByLabelText("Инструкция"), "Указывай пункт");
  await user.click(screen.getByRole("button", { name: "Создать" }));

  expect(await screen.findByLabelText("Сообщение")).toBeDefined();
  expect(await sent(requests, "POST", "/api/agents")).toEqual({
    name: "Юрист",
    color: "mint",
    instructions: "Указывай пункт",
    model: "qwen",
    search_documents: true,
  });
});

test("model of an agent does not change the usual model of chats", async () => {
  serve();
  const user = userEvent.setup();
  open("/agents/new");

  await user.click(await screen.findByRole("button", { name: /Qwen/ }));
  await user.click(screen.getByRole("button", { name: /Claude.*Anthropic/ }));

  expect(screen.getByRole("button", { name: /Claude/ })).toBeDefined();
  expect(localStorage.getItem("ultima.model")).toBeNull();
});

test("conversation is started with the chosen agent and its model", async () => {
  const requests = serve({ agents: [LAWYER] });
  const user = userEvent.setup();
  open("/agents");
  await user.click(await screen.findByRole("link", { name: "Юрист" }));

  await user.type(await screen.findByLabelText("Сообщение"), "Привет{Enter}");

  expect(await screen.findByText("Пункт 3")).toBeDefined();
  expect(await sent(requests, "POST", "/api/conversations")).toEqual({
    title: "Привет",
    agent_id: "a1",
  });
  const message = await sent(
    requests,
    "POST",
    "/api/conversations/c1/messages",
  );
  expect(message.model).toBe("claude");
});

test("chat of an agent shows who answers and has no model choice", async () => {
  serve({ agents: [LAWYER] });
  open("/c/c1");

  const link = await screen.findByRole("link", { name: "Агент Юрист" });

  expect(link.getAttribute("href")).toBe("/agents/a1/edit");
  expect(screen.queryByRole("button", { name: /Модель/ })).toBeNull();
});

test("saved agent can be changed", async () => {
  const requests = serve({ agents: [LAWYER] });
  const user = userEvent.setup();
  open("/agents");
  await user.click(
    await screen.findByRole("link", { name: "Изменить агента Юрист" }),
  );
  const name = await screen.findByLabelText("Имя агента");
  expect(name).toHaveProperty("value", "Юрист");

  await user.clear(name);
  await user.type(name, "Кадровик");
  await user.click(screen.getByRole("button", { name: "Сохранить" }));

  expect(await screen.findByLabelText("Сообщение")).toBeDefined();
  const { id: _, ...settings } = LAWYER;
  expect(await sent(requests, "PUT", "/api/agents/a1")).toEqual({
    ...settings,
    name: "Кадровик",
  });
});

test("agent is deleted only after confirmation", async () => {
  const requests = serve({ agents: [LAWYER] });
  const user = userEvent.setup();
  open("/agents");
  await user.click(
    await screen.findByRole("button", { name: "Удалить агента Юрист" }),
  );
  const dialog = screen.getByRole("dialog");
  expect(within(dialog).getByText(/Диалоги с ним останутся/)).toBeDefined();
  expect(requests.some(({ method }) => method === "DELETE")).toBe(false);

  await user.click(within(dialog).getByRole("button", { name: "Удалить" }));

  expect(await screen.findByText(/Пока нет ни одного агента/)).toBeDefined();
});

test("failed list of agents can be loaded again", async () => {
  serve({ agentsFailure: true });
  open("/agents");

  expect((await screen.findByRole("alert")).textContent).toContain(
    "временно недоступен",
  );
  expect(screen.getByRole("button", { name: "Повторить" })).toBeDefined();
});

test("unknown agent is reported instead of an empty page", async () => {
  serve();
  open("/agents/gone");

  expect(await screen.findByText(/Агент не найден/)).toBeDefined();
});
