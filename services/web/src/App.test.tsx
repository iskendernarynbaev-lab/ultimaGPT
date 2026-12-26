import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { prepareGoogleSignIn } from "./api/google";
import type { Attachment } from "./api/types";
import { setLanguage } from "./i18n/language";
import {
  fakeDialogs,
  fakeServer,
  modelCatalog,
  stream,
  tokens,
} from "./testing";

const USER = { id: "u1", email: "anna@example.com" };
const CREATED = {
  id: "c1",
  title: "Привет",
  created_at: "2026-12-25T00:00:00Z",
};

const GOOGLE_OFF = {
  "GET /api/auth/google": () => Response.json({ client_id: null }),
};
const GOOGLE_ON = {
  "GET /api/auth/google": () => Response.json({ client_id: "my-app" }),
};
const SIGNED_IN = {
  "GET /api/users/me": () => Response.json(USER),
  "GET /api/models": () => Response.json(modelCatalog()),
  "GET /api/conversations": () => Response.json([]),
};

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  setLanguage("ru");
  fakeDialogs();
  // Только locks: остальной navigator нужен user-event.
  Object.defineProperty(navigator, "locks", {
    configurable: true,
    value: { request: (_: string, task: () => unknown) => task() },
  });
});

afterEach(cleanup);

function open(path = "/") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

test("user signs in, asks a question and sees the reply", async () => {
  const requests = fakeServer({
    ...GOOGLE_OFF,
    "POST /api/auth/login": () => tokens("1"),
    "GET /api/users/me": () => Response.json(USER),
    "GET /api/models": () => Response.json(modelCatalog()),
    "GET /api/conversations": () => Response.json([]),
    "POST /api/conversations": () => Response.json(CREATED, { status: 201 }),
    "POST /api/conversations/c1/messages": () =>
      stream([
        {
          type: "reply_started",
          user_message_id: "1",
          message_id: "2",
          attachments: [],
        },
        {
          type: "text_delta",
          text: "**Здравствуй**<img src=x onerror=alert(1)>",
        },
        { type: "run_finished", stop_reason: "end_turn" },
      ]),
  });
  const user = userEvent.setup();
  open();

  await user.type(await screen.findByLabelText("Email"), USER.email);
  await user.type(screen.getByLabelText("Пароль"), "long-password");
  await user.click(screen.getByRole("button", { name: "Войти" }));
  await user.type(await screen.findByLabelText("Сообщение"), "Привет{Enter}");

  const reply = await screen.findByText("Здравствуй");
  expect(reply.tagName).toBe("STRONG");
  expect(document.querySelector("img")).toBeNull();
  const sent = requests.find(({ url }) => url.endsWith("/messages"));
  expect(await sent?.json()).toEqual({
    content: "Привет",
    model: "qwen",
    attachments: [],
  });
});

test("wrong password is explained", async () => {
  fakeServer({
    ...GOOGLE_OFF,
    "POST /api/auth/login": () => new Response(null, { status: 401 }),
  });
  const user = userEvent.setup();
  open();

  await user.type(await screen.findByLabelText("Email"), USER.email);
  await user.type(screen.getByLabelText("Пароль"), "wrong");
  await user.click(screen.getByRole("button", { name: "Войти" }));

  expect((await screen.findByRole("alert")).textContent).toBe(
    "Неверный email или пароль.",
  );
});

test("conversation is deleted only after a separate confirmation", async () => {
  localStorage.setItem("ultima.refresh_token", "refresh-0");
  const requests = fakeServer({
    "POST /api/auth/refresh": () => tokens("1"),
    "GET /api/users/me": () => Response.json(USER),
    "GET /api/models": () => Response.json(modelCatalog()),
    "GET /api/conversations": () => Response.json([CREATED]),
    "DELETE /api/conversations/c1": () => new Response(null, { status: 204 }),
  });
  const deletions = () => requests.filter(({ method }) => method === "DELETE");
  const user = userEvent.setup();
  open();

  await user.dblClick(
    await screen.findByRole("button", { name: "Удалить диалог «Привет»" }),
  );
  const confirm = screen.getByRole("button", { name: "Удалить?" });
  expect(document.activeElement).toBe(confirm);
  await user.dblClick(confirm);

  expect(await screen.findByText("Здесь появятся твои диалоги")).toBeTruthy();
  expect(deletions()).toHaveLength(1);
});

test("second click of a double click does not confirm deletion", async () => {
  localStorage.setItem("ultima.refresh_token", "refresh-0");
  const requests = fakeServer({
    "POST /api/auth/refresh": () => tokens("1"),
    "GET /api/users/me": () => Response.json(USER),
    "GET /api/models": () => Response.json(modelCatalog()),
    "GET /api/conversations": () => Response.json([CREATED]),
  });
  open();

  fireEvent.click(
    await screen.findByRole("button", { name: "Удалить диалог «Привет»" }),
    { detail: 1 },
  );
  fireEvent.click(screen.getByRole("button", { name: "Удалить?" }), {
    detail: 2,
  });

  expect(screen.getByRole("link", { name: "Привет" })).toBeTruthy();
  expect(requests.some(({ method }) => method === "DELETE")).toBe(false);
});

/** Начать вход и вернуть state, с которым Google отправил бы обратно. */
async function startGoogle(): Promise<string> {
  const url = new URL(await prepareGoogleSignIn("my-app"));
  return url.searchParams.get("state") ?? "";
}

test("google button is hidden until google is configured", async () => {
  const requests = fakeServer(GOOGLE_OFF);
  open();

  await screen.findByLabelText("Email");
  await vi.waitFor(() => expect(requests).toHaveLength(1));

  expect(screen.queryByRole("button", { name: /Google/ })).toBeNull();
});

test("google button is shown when google is configured", async () => {
  fakeServer(GOOGLE_ON);
  open();

  expect(await screen.findByRole("button", { name: /Google/ })).toBeTruthy();
});

test("return from google signs the user in once", async () => {
  const state = await startGoogle();
  const requests = fakeServer({
    ...SIGNED_IN,
    "POST /api/auth/google": () => tokens("1"),
  });
  render(
    <StrictMode>
      <MemoryRouter initialEntries={[`/auth/google?code=abc&state=${state}`]}>
        <App />
      </MemoryRouter>
    </StrictMode>,
  );

  expect(
    await screen.findByRole("button", { name: `Аккаунт ${USER.email}` }),
  ).toBeTruthy();
  const exchanges = requests.filter(({ method }) => method === "POST");
  expect(exchanges).toHaveLength(1);
  expect(await exchanges[0]?.json()).toMatchObject({
    code: "abc",
    redirect_uri: `${window.location.origin}/auth/google`,
  });
});

test("code from someone else's link is not used", async () => {
  await startGoogle();
  const requests = fakeServer(GOOGLE_ON);
  open("/auth/google?code=abc&state=foreign");

  expect((await screen.findByRole("alert")).textContent).toContain("прервался");
  expect(requests.some(({ method }) => method === "POST")).toBe(false);
});

test("existing account is linked after its password is entered", async () => {
  const state = await startGoogle();
  const requests = fakeServer({
    ...SIGNED_IN,
    "POST /api/auth/google": () =>
      Response.json({ detail: "", link_token: "link" }, { status: 409 }),
    "POST /api/auth/google/link": () => tokens("1"),
  });
  const user = userEvent.setup();
  open(`/auth/google?code=abc&state=${state}`);

  await user.type(await screen.findByLabelText("Пароль"), "my-password{Enter}");

  expect(
    await screen.findByRole("button", { name: `Аккаунт ${USER.email}` }),
  ).toBeTruthy();
  const link = requests.find(({ url }) => url.endsWith("/link"));
  expect(await link?.json()).toEqual({
    link_token: "link",
    password: "my-password",
  });
});

test("switching language translates the page, including a shown error", async () => {
  fakeServer({
    ...GOOGLE_OFF,
    "POST /api/auth/login": () => new Response(null, { status: 401 }),
  });
  const user = userEvent.setup();
  open();
  await user.type(await screen.findByLabelText("Email"), USER.email);
  await user.type(screen.getByLabelText("Пароль"), "wrong{Enter}");
  await screen.findByRole("alert");

  await user.click(screen.getByRole("button", { name: "EN" }));

  expect(screen.getByRole("alert").textContent).toBe(
    "Incorrect email or password.",
  );
  // Введённое при смене языка не теряется.
  expect(screen.getByLabelText<HTMLInputElement>("Email").value).toBe(
    USER.email,
  );
  expect(document.documentElement.lang).toBe("en");
});

const KEY = "sk-ant-test-0123456789-7f3a";

/** Вошедший пользователь и сервер, который помнит подключённый ключ. */
function serveKeys(answer: (key: string) => Response, connected = false) {
  localStorage.setItem("ultima.refresh_token", "refresh-0");
  let lastFour = connected ? "7f3a" : null;
  return fakeServer({
    ...SIGNED_IN,
    "POST /api/auth/refresh": () => tokens("1"),
    "GET /api/models": () => Response.json(modelCatalog(lastFour)),
    "PUT /api/keys/anthropic": async (request) => {
      const { api_key: key } = await request.json();
      const response = answer(key);
      if (response.ok) lastFour = key.slice(-4);
      return response;
    },
    "DELETE /api/keys/anthropic": () => {
      lastFour = null;
      return new Response(null, { status: 204 });
    },
  });
}

test("model with a key can be used right after the key is accepted", async () => {
  const requests = serveKeys(() => Response.json({}));
  const user = userEvent.setup();
  open();

  await user.click(await screen.findByRole("button", { name: "Модель: Qwen" }));
  await user.click(screen.getByRole("button", { name: /Подключить ключ/ }));
  await user.type(screen.getByLabelText(/Ключ API/), KEY);
  await user.click(screen.getByRole("button", { name: /Проверить/ }));

  expect(
    await screen.findByRole("button", { name: "Модель: Claude" }),
  ).toBeTruthy();
  expect(screen.queryByRole("dialog")).toBeNull();
  const saved = requests.find(({ method }) => method === "PUT");
  expect(await saved?.json()).toEqual({ api_key: KEY });
  // В браузере ключ не остаётся.
  expect(JSON.stringify({ ...localStorage })).not.toContain(KEY);
});

test("rejected key is explained and the previous model stays", async () => {
  serveKeys(() => Response.json({ code: "key_rejected" }, { status: 422 }));
  const user = userEvent.setup();
  open();

  await user.click(await screen.findByRole("button", { name: "Модель: Qwen" }));
  await user.click(screen.getByRole("button", { name: /Подключить ключ/ }));
  await user.type(screen.getByLabelText(/Ключ API/), `${KEY}{Enter}`);

  expect((await screen.findByRole("alert")).textContent).toContain(
    "Ключ не подошёл",
  );
  await user.click(screen.getByRole("button", { name: "Отмена" }));
  expect(screen.getByRole("button", { name: "Модель: Qwen" })).toBeTruthy();
});

test("chosen model without a key can not be asked", async () => {
  localStorage.setItem("ultima.model", "claude");
  serveKeys(() => Response.json({}), true);
  const user = userEvent.setup();
  open();

  await user.type(await screen.findByLabelText("Сообщение"), "Привет");
  await user.click(
    await screen.findByRole("button", { name: "Модель: Claude" }),
  );
  await user.click(screen.getByRole("button", { name: /Изменить ключ/ }));
  await user.click(screen.getByRole("button", { name: "Удалить ключ" }));

  expect(await screen.findByText(/нужен твой ключ/)).toBeTruthy();
  const send = screen.getByRole<HTMLButtonElement>("button", {
    name: "Отправить",
  });
  expect(send.disabled).toBe(true);
});

function serveChat(...models: string[]) {
  localStorage.setItem("ultima.refresh_token", "refresh-0");
  return fakeServer({
    ...SIGNED_IN,
    "POST /api/auth/refresh": () => tokens("1"),
    "GET /api/conversations/c1/messages": () =>
      Response.json(
        models.map((model, index) => ({
          id: `m${index}`,
          position: index + 1,
          role: "assistant",
          status: "completed",
          content: "x".repeat(1500),
          attachments: [],
          model,
          tool_calls: [],
          stop_reason: "end_turn",
          created_at: CREATED.created_at,
        })),
      ),
  });
}

test("chat continues with its own model and shows where it changed", async () => {
  localStorage.setItem("ultima.model", "claude");
  serveChat("claude", "qwen", "qwen");
  open("/c/c1");

  expect(
    await screen.findByRole("button", { name: "Модель: Qwen" }),
  ).toBeTruthy();
  expect(document.querySelectorAll(".message-model")).toHaveLength(1);
  // 4500 символов для окна в 1000 токенов – много.
  expect(screen.getByText(/может не увидеть его начало/)).toBeTruthy();
});

test("removed model is not replaced silently", async () => {
  serveChat("retired");
  open("/c/c1");

  expect(await screen.findByText(/больше недоступна/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Выбрать модель" })).toBeTruthy();
});

/** Открыть новый диалог на сервере, который принимает вопросы. */
function serveQuestions(status = 200, attachments: Attachment[] = []) {
  localStorage.setItem("ultima.refresh_token", "refresh-0");
  return fakeServer({
    ...SIGNED_IN,
    "POST /api/auth/refresh": () => tokens("1"),
    "GET /api/conversations/c1/messages": () => Response.json([]),
    "GET /api/attachments/f1": () => new Response("x = 1"),
    "GET /api/attachments/lost": () => new Response(null, { status: 404 }),
    "POST /api/conversations/c1/messages": () =>
      status === 200
        ? stream([
            {
              type: "reply_started",
              user_message_id: "1",
              message_id: "2",
              attachments,
            },
            { type: "run_finished", stop_reason: "end_turn" },
          ])
        : new Response(null, { status }),
  });
}

test("attached file is sent with the question and shown in the chat", async () => {
  const requests = serveQuestions();
  const user = userEvent.setup();
  open("/c/c1");

  const file = new File(["x = 1"], "a.py");
  await user.upload(
    await screen.findByLabelText("Прикрепить файл", { selector: "input" }),
    file,
  );
  await screen.findByRole("button", { name: "Убрать файл a.py" });
  await user.type(screen.getByLabelText("Сообщение"), "Что тут?{Enter}");

  // В поле файла больше нет, он уже в сообщении.
  await vi.waitFor(() =>
    expect(document.querySelector(".message-user")?.textContent).toContain(
      "a.py",
    ),
  );
  expect(screen.queryByRole("button", { name: /Убрать/ })).toBeNull();
  const sent = requests.find(
    ({ url, method }) => method === "POST" && url.endsWith("/messages"),
  );
  expect(await sent?.json()).toEqual({
    content: "Что тут?",
    model: "qwen",
    attachments: [{ name: "a.py", content: "x = 1" }],
  });
});

test("file returns to the field when the message is not accepted", async () => {
  serveQuestions(422);
  const user = userEvent.setup();
  open("/c/c1");

  const file = new File(["x = 1"], "a.py");
  await user.upload(
    await screen.findByLabelText("Прикрепить файл", { selector: "input" }),
    file,
  );
  await user.type(screen.getByLabelText("Сообщение"), "Что тут?{Enter}");

  await screen.findByRole("alert");
  expect(screen.getByRole("button", { name: "Убрать файл a.py" })).toBeTruthy();
});

test.each([
  ["photo.png", new Uint8Array([0x89, 0x50, 0xff]), /не текст/],
  ["empty.txt", "", /пустой/],
  ["big.log", "x".repeat(1024 * 1024 + 1), /до 1 МБ/],
])(
  "unsuitable file %s is refused with a reason",
  async (name, data, reason) => {
    serveQuestions();
    const user = userEvent.setup();
    open("/c/c1");

    await user.upload(
      await screen.findByLabelText("Прикрепить файл", { selector: "input" }),
      new File([data], name),
    );

    expect((await screen.findByRole("alert")).textContent).toMatch(reason);
    expect(screen.queryByRole("button", { name: /Убрать/ })).toBeNull();
  },
);

test("file larger than the model's memory gives a warning", async () => {
  serveQuestions();
  const user = userEvent.setup();
  open("/c/c1");

  await user.upload(
    await screen.findByLabelText("Прикрепить файл", { selector: "input" }),
    new File(["x".repeat(4000)], "a.txt"),
  );

  expect(await screen.findByText(/увидеть его не целиком/)).toBeTruthy();
});

const SAVED_FILE = { id: "f1", name: "a.py", size: 5, deleted: false };

/** Отправить вопрос с файлом и сразу скачать этот файл. */
async function sendAndDownload() {
  const user = userEvent.setup();
  open("/c/c1");
  await user.upload(
    await screen.findByLabelText("Прикрепить файл", { selector: "input" }),
    new File(["x = 1"], "a.py"),
  );
  await screen.findByRole("button", { name: "Убрать файл a.py" });
  await user.type(screen.getByLabelText("Сообщение"), "Что тут?{Enter}");
  // Ищем каждый раз заново: с настоящим id файла кнопка создаётся другая.
  const download = await vi.waitFor(() => {
    const button = screen.getByRole<HTMLButtonElement>("button", {
      name: "Скачать a.py",
    });
    expect(button.disabled).toBe(false);
    return button;
  });
  await user.click(download);
}

test("sent file can be downloaded right away under its own name", async () => {
  const requests = serveQuestions(200, [SAVED_FILE]);
  const saved: string[] = [];
  URL.createObjectURL = () => "blob:file";
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    saved.push(`${this.download} ${this.href}`);
  });

  await sendAndDownload();

  await vi.waitFor(() => expect(saved).toEqual(["a.py blob:file"]));
  // Токен в заголовке, а не в адресе.
  const download = requests.find(({ url }) => url.endsWith("/attachments/f1"));
  expect(download?.headers.get("Authorization")).toMatch(/^Bearer /);
});

test("failed download is explained", async () => {
  serveQuestions(200, [{ ...SAVED_FILE, id: "lost" }]);

  await sendAndDownload();

  expect((await screen.findByRole("alert")).textContent).toBe(
    "Не удалось скачать a.py.",
  );
});
