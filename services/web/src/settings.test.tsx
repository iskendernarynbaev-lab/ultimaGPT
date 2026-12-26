import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { toCodeBlock } from "./chat/files";
import { setLanguage } from "./i18n/language";
import { fakeDialogs, fakeServer, modelCatalog, tokens } from "./testing";

const CHATS = ["Первый", "Второй", "Третий"].map((title, index) => ({
  id: `c${index}`,
  title,
  created_at: "2026-12-25T00:00:00Z",
  file_count: index,
}));
const FILES = ["a.py", "b.html"].map((name, index) => ({
  id: `f${index}`,
  name,
  size: 5,
  created_at: "2026-12-25T00:00:00Z",
  conversation_id: "c0",
  conversation_title: "Первый",
}));

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem("ultima.refresh_token", "refresh-0");
  setLanguage("ru");
  fakeDialogs();
  Object.defineProperty(navigator, "locks", {
    configurable: true,
    value: { request: (_: string, task: () => unknown) => task() },
  });
});

afterEach(cleanup);

/** Сервер, который помнит удалённое. */
function serve({ failDeletion = false } = {}) {
  let chats = CHATS;
  let files = FILES;
  const remove = (action: () => void) => {
    if (failDeletion) return new Response(null, { status: 503 });
    action();
    return Response.json({ deleted: 1 });
  };
  return fakeServer({
    "POST /api/auth/refresh": () => tokens("1"),
    "GET /api/users/me": () => Response.json({ id: "u1", email: "a@b.c" }),
    "GET /api/models": () => Response.json(modelCatalog()),
    "GET /api/usage": () =>
      Response.json({
        conversations: chats.length,
        files: files.length,
        files_size: 2048,
      }),
    "GET /api/conversations": () => Response.json(chats),
    "GET /api/attachments": () => Response.json(files),
    "GET /api/attachments/f1": () => new Response("<b>привет</b>"),
    "POST /api/conversations/delete": async (request) => {
      const { ids } = await request.json();
      return remove(() => {
        chats = chats.filter(({ id }) => !ids.includes(id));
      });
    },
    "DELETE /api/conversations": () =>
      remove(() => {
        chats = [];
      }),
    "POST /api/attachments/delete": async (request) => {
      const { ids } = await request.json();
      return remove(() => {
        files = files.filter(({ id }) => !ids.includes(id));
      });
    },
  });
}

function open(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  return userEvent.setup();
}

const button = (name: string) => screen.findByRole("button", { name });
const deletions = (requests: Request[]) =>
  requests.filter(
    ({ url, method }) => /delete$/.test(url) || method === "DELETE",
  );

test("settings are opened from the account", async () => {
  serve();
  const user = open("/");

  await user.click(await button("Аккаунт a@b.c"));
  await user.click(screen.getByRole("link", { name: "Настройки" }));
  await user.click(await screen.findByRole("link", { name: "Файлы" }));

  expect(await screen.findByText("2 файла, 2 КБ")).toBeTruthy();
});

test("file is shown as text, not as a page", async () => {
  serve();
  const user = open("/settings/files");

  await user.click(await button("b.html"));

  const viewer = screen.getByRole("dialog");
  await vi.waitFor(() =>
    expect(viewer.querySelector("pre")?.textContent).toContain("<b>привет</b>"),
  );
  await user.click(within(viewer).getByRole("button", { name: "Закрыть" }));
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("file is deleted only after confirmation", async () => {
  const requests = serve();
  const user = open("/settings/files");

  await user.click(await button("Удалить «a.py»"));
  const dialog = await screen.findByRole("dialog");
  expect(dialog.textContent).toContain("Будет удалено: 1 файл.");
  expect(deletions(requests)).toHaveLength(0);
  await user.click(within(dialog).getByRole("button", { name: "Удалить" }));

  await vi.waitFor(() => expect(screen.queryByText("a.py")).toBeNull());
  expect(screen.getByText("b.html")).toBeTruthy();
  expect(await deletions(requests)[0]?.json()).toEqual({ ids: ["f0"] });
});

test("failed deletion is explained and keeps the list", async () => {
  serve({ failDeletion: true });
  const user = open("/settings/files");

  await user.click(await button("Удалить «a.py»"));
  await user.click(await button("Удалить"));

  expect((await screen.findByRole("alert")).textContent).toBe(
    "Сервис временно недоступен. Попробуй ещё раз.",
  );
  expect(screen.getByText("a.py")).toBeTruthy();
});

test("selected conversations also leave the sidebar", async () => {
  const requests = serve();
  const user = open("/settings/conversations");

  await user.click(await screen.findByLabelText("Выбрать «Второй»"));
  await user.click(screen.getByLabelText("Выбрать «Третий»"));
  await user.click(await button("Удалить выбранные: 2"));
  const dialog = await screen.findByRole("dialog");
  expect(dialog.textContent).toContain("2 диалога и 3 файла");
  await user.click(within(dialog).getByRole("button", { name: "Удалить" }));

  await vi.waitFor(() => expect(screen.queryAllByText("Второй")).toEqual([]));
  // В списке настроек и в боковом.
  expect(screen.getAllByText("Первый")).toHaveLength(2);
  expect(await deletions(requests)[0]?.json()).toEqual({ ids: ["c1", "c2"] });
});

test("everything is deleted by the server, not by the shown ids", async () => {
  const requests = serve();
  const user = open("/settings/conversations");

  await user.click(await button("Удалить все"));
  await user.click(await button("Удалить"));

  await vi.waitFor(() => expect(screen.queryAllByText("Первый")).toEqual([]));
  expect(deletions(requests).map(({ method }) => method)).toEqual(["DELETE"]);
});

test("file can not close its own code block", () => {
  expect(toCodeBlock("a.MD", "```\n<b>")).toBe("````md\n```\n<b>\n````");
});

test("older conversation opened by link shows its title", async () => {
  const many = Array.from({ length: 50 }, (_, index) => ({
    id: `n${index}`,
    title: `Новый ${index}`,
    created_at: "2026-12-25T00:00:00Z",
    file_count: 0,
  }));
  fakeServer({
    "POST /api/auth/refresh": () => tokens("1"),
    "GET /api/users/me": () => Response.json({ id: "u1", email: "a@b.c" }),
    "GET /api/models": () => Response.json(modelCatalog()),
    "GET /api/conversations": () => Response.json(many),
    "GET /api/conversations/c0": () => Response.json(CHATS[0]),
    "GET /api/conversations/c0/messages": () => Response.json([]),
  });
  open("/c/c0");

  expect(await screen.findByRole("heading", { name: "Первый" })).toBeTruthy();
});
